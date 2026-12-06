"""The abstracted war: objective planning, AI-resolved packages (percentile roll with shown odds),
daily replenishment, and victory/defeat. Nothing here touches DCS."""
from __future__ import annotations
import math
import random
from . import threatmap as tm
from . import samtier
from . import ground, theatres, tempo, story, detection, works
from . import raids, runways, sams, ecm, airwings, clock, refit, air_fight
from .raids import hit as raids_hit
from .aircraft import HOG_KEYS
from .words import strength_word
from .difficulty import Difficulty
from .models import SEAD_AIMS, Objective, ObjectiveType, AssetKind, Role
from .packages import Package
from .state import CampaignState
from .loadouts import ENEMY_FIGHTERS, red_fighter, EWR_KIT_ORDER, JSOW_PER_JET, SLAM_PER_JET
from . import threat

JET_CAS_FACTOR = 0.7       # v0.41.188: an AI-flown F-16C / F/A-18C CAS sortie counts 0.7 of an A-10C one (judgment call: Mavericks only, no gun or CBU, one pass; no public source). A player's own sortie is scored from the debrief.
ROLE_WEIGHT = {Role.STRIKE: 1.0, Role.SEAD: 0.9, Role.TARCAP: 0.6, Role.ESCORT: 0.7, Role.SWEEP: 0.7, Role.CAP: 0.6, Role.CAS: 1.0}


# S150: the sort keys this module uses (they were lambdas)
def _first_item(row):
    return row[0]


def _wing_available(wing):
    return wing.available


def _suppressor(f, pkg=None) -> bool:
    """A flight that works on the radars: a SEAD flight. A JSOW flight is the DEAD strike of a Standoff DEAD package (radars, launchers and
    Tors); in any other package (older saves: the SEAD package's JSOW slingers) it works on the radars."""
    if getattr(f, "kit", "") == "JSOW":
        return pkg is None or pkg.objective.aim != "STANDOFF"
    return f.role == Role.SEAD


GATE_VARIANTS = samtier.GATE_VARIANTS    # v0.41.19: medium / long-range SAMs: they get a Standoff DEAD, and they gate strikes. S90 P4: a theatre pack's `sam_tier` names them (samtier.py)


def long_range_site(state, site) -> bool:
    """A site that gets a Standoff DEAD package (HARMs and JSOWs), not the SEAD then Close DEAD pair. v0.41.19: every medium / long-range site
    (GATE_VARIANTS): a Close DEAD sends GBU jets over the site, and a radar or launcher that survives the SEAD meets them close in (the Gudauta
    SA-6 in the v0.41.14 run). Before: only a site that is, or sits under, a live SA-10."""
    import math
    from . import threatmap as tm
    if site.variant in GATE_VARIANTS and not site.destroyed:
        return True
    def live(a):
        return a.variant in tm.UMBRELLA_VARIANTS and not a.destroyed and not a.suppressed
    # a suppressed SA-10 has no radars to shoot with
    return live(site) or any(live(a) and a.id != site.id and math.hypot(a.x - site.x, a.y - site.y) <= samtier.get(a.variant, "reach_km") * 1000 for a in state.assets.values())


def covering_sams(state, a, short: bool = False) -> list:
    """v0.41.19: the strike gate. Live medium / long-range SAM sites (GATE_VARIANTS, its own cluster included) whose reach covers the target and
    that are not suppressed. While any is up, a strike on the target is not planned; the site gets a DEAD first (the SAM belt is rolled back,
    then the targets behind it). The v0.41.14 fuel-farm strike went in under a live SA-6 and lost all four jets.
    v0.41.175: `short=True` (a CAS target) also counts the fixed Tor sites (SHORT_GATE) whose 8 nm ring covers it; the Tors that travel with a column (fsam_) never count."""
    from . import threatmap as tm
    out = []
    for x in state.assets.values():
        if x.kind != AssetKind.SAM or x.destroyed or x.health <= ground.DOWN_HEALTH or getattr(x, "suppressed", False):
            continue
        if x.variant not in GATE_VARIANTS and not (short and x.variant in SHORT_GATE and not x.id.startswith("fsam_")):
            continue
        if ((x.x - a.x) ** 2 + (x.y - a.y) ** 2) ** 0.5 <= GATE_REACH_NM.get(x.variant, tm.RANGE_NM.get(x.variant, 0)) * 1852:
            out.append(x)
    return out


GATE_REACH_NM = samtier.GATE_REACH_NM    # v0.41.20: the SA-10's measured reach (54-57 km in the runs), not the 48 nm ring table, as everywhere else since v0.41.14 (S90 P4: one entry per umbrella system, samtier.SYSTEMS)


SHORT_GATE = ("SA-15",)     # v0.41.175: a fixed Tor site covers a CAS target with its own 8 nm ring; CAS only (a strike has no business that low), see covering_sams(short=True)
ESCORTABLE = ("SA-2", "SA-3", "SA-6") + SHORT_GATE   # v0.41.20: a HARM escort can keep these quiet over a CAS target; an SA-11 / SA-10 needs a DEAD first. v0.41.175: a Tor site too (judgment call: no SEAD / DEAD job exists for a site under 10 nm, so the escort is all the planner can send; the Tor can shoot HARMs down, so the flight is not safe, only better off)


def cas_cover(state, a) -> tuple:
    """v0.41.20: (gate SAMs covering a CAS target, the ones among them a SEAD escort cannot handle). `a` needs only x and y."""
    cov = covering_sams(state, a, short=True)
    return cov, [x for x in cov if x.variant not in ESCORTABLE]


STANDOFF_MIN_DEF_FLIGHTS = 4   # v0.41.298 (XO 2026-11-05, Standoff Strike): a supply strike (fuel / depot / plant) with no SAM complication becomes a Standoff Strike (SLAM-ER Hornets) when this many red 2-ship fighter flights can reach the target (threat.defender_flights, the planner's own count). 0 = never. Judgment call: probe of fresh campaigns, 4 flights = nearly every supply site at L3, none at L1 / L2; it falls away as red's fighters are shot down. 1 would make every supply strike a standoff one at every level
STANDOFF_AIR_FACTOR = 0.5      # v0.41.298: a Standoff Strike's odds count red's fighter cover at this share (released far out, outside the fighters' reach). Judgment call, no source
EWR_STRIKE_BASE = 48.0      # v0.41.347 (XO 2026-11-10): an EWR strike scores (base + weight x gap_share) x health: just above a supply strike, under the belt-clearing SEAD (judgment calls)
EWR_GAP_WEIGHT = 60.0       # a radar whose loss uncovers a share of red's targets scores higher (Mozdok about 63, a redundant radar 48)
SUPPLY_FIRST_BONUS = 45.0   # v0.41.273 (XO 2026-11-04, fox 3 medium): added to the score of a supply strike (fuel / depot / plant, not a runway strike) so it outranks an ordinary DEAD job (SAM scores 25-42, 60-100 when it blocks something: the belt-clearing SEAD keeps its place; supply strikes score 1.5-7 on their own). Judgment call; 0 = the old order
FOLLOW_MAX_SITES = 2    # v0.41.158: a strike / CAS target under at most this many SA-11 / SA-10 sites goes in behind their SEAD; under more it stays DEAD-first (judgment call: two is what one gate sequence and one day's package limit can carry)
SUPPRESS_TURNS = 2      # S25: was 3 (6 hours); 2 four-hour turns = 8 hours, the nearest. v0.41.338 (campaign rules plan Phase 4): blinded radars stay blind this many turns (8 hours) after the SEAD, then they come back; they used to come back overnight (judgment call: no public figure, the plan's value)
# v0.41.367 (S20 Phase 2, XO 2026-11-11): SAM / EWR / RUNWAY waves. Quotas per planned (day) turn as (sea SAM sites, mountain SAM sites + EWR strikes, northern runway craters),
# picked BEFORE the variety pass and on top of `limit`. Numbers: Phase 1 probe 2026-11-11 (`.claude/tier removal plan.md`): L2 (2, 2, 1) took 15 of 16 northern sites down by day 5, L3 (2, 1, 1) 9.5 of 16 (Q_mtn 2
# buys no more there, the belts gate); a sea quota of 3 buys nothing over 2; without the runway quota the runway job is never planned. L1 (1, 0, 0) is a judgment call (not probed; XO: Insurgent is not the focus).
SAM_WAVE = {1: (1, 0, 0), 2: (2, 2, 1), 3: (2, 1, 1)}
# S207a (XO 2026-11-25: "letting go of variety"): troops in contact get their air support before the score order fills the list: the best CAS job of each engaged ground sector,
# the hardest pressed first, at most this many a turn. Judgment call (no public figure; the share of CAS against interdiction is the commander's apportionment decision, JP 3-30).
CAS_FLOOR_MAX = 2
ARTY_FLOOR_MAX = 1      # S233d: strikes on red's guns taken ahead of the score order a turn (judgment call: one, the hardest-pressed sector's)
ARTY_FLOOR_PRESSURE = 0.5   # S233d: ...only where red presses at least as hard as blue (`ground.info` pressure = red / (red + blue)): our troops pinned. Elsewhere the job waits in the score order. Simulated wars: a floor in every engaged sector cost blue Syria L3 (wins 48 -> 33 of 60)
RUNWAY_BELT_FACTOR = 1.5   # v0.41.375 (S20 Phase 5, XO 2026-11-11): a mountain SAM-DEAD job whose site blocks a northern runway crater ranks x1.5 in the mountain quota, so the single L3 slot goes to the belt guarding a runway first (judgment call; only reorders, the quota numbers stay)
WAVE_NEAR_NM = 150.0       # a wave target scores up to x3 when it sits next to blue's airfields or an already dead / blind site (Phase 1 probe 2026-11-11, S20 probe 1's "B" formula; judgment call)
# XO's list of the northern (MOUNTAIN front) fields, 2026-11-11: NOT `field_tier` (that puts Sochi, tier 3, with the north; Krymsk, Gelendzhik and Maykop are on the Kuban side, kept as XO listed them: judgment call).
MOUNTAIN_FIELDS = ("mozdok", "beslan", "nalchik", "maykop", "minvody", "krymsk", "gelen")
FOLLOW_GAP_MIN = 10     # a follow job starts this long after the SEAD / standoff package of its site (same gap as the Close DEAD stage)
# S212: a strike or CAS that goes in behind a SEAD, as measured on the dedicated server (2026-11-26, all AI, Level 2 and 3): 9 of 10 damaged their target
# (the sim's own odds said about 1 in 3), and the 9 took 0.44 of the target's health on average. Level 1 was not measured: the same figures (judgment call).
FOLLOW_ATTACK_P = 0.8         # (S212's least odds; S251 stage 4 replaced it with FOLLOW_ATTACK_HIT, kept for old probes)
FOLLOW_ATTACK_DAMAGE = 0.48   # the health a successful one takes off its target, at every level (S251 stage 4: 26 packages, 0.48 a hit; S212 had 0.45 on 9)
# S251 stage 4 (2026-11-30, the 56 whole-turn all-AI runs of batches A / B, `probes/s251/repredict.py`): the share of such packages that damaged their target in DCS.
# The roll gives exactly this share at every level (`measured_p`), so the sim's own odds no longer decide it (the target's defence is already in the measured mix)
FOLLOW_ATTACK_HIT = 0.69      # strike / CAS behind a SEAD: 18 of 26 hit (the sim's odds gave 9 in 10)
# S215c: a bombing strike on a supply site with no SAM job in front of it, as measured on the dedicated server (2026-11-27, all AI, Caucasus Level 1 to 3 and Syria Level 2): all 18 with a good aim
# burned buildings, and on the 12 against sites at 65% health or more they took 0.79 of a site's health on average (the sim expected 0.27, odds included). XO chose these figures. The Lutorin
# works (2 packages only) keep the old rule. Blue only: red's raids on blue supply were not measured.
PLAIN_STRIKE_P = 0.8          # (S215c's least odds; S251 stage 4 replaced it with PLAIN_STRIKE_HIT, kept for old probes)
PLAIN_STRIKE_DAMAGE = 0.52    # S251 stage 4: 12 packages, 0.52 of a site a hit (S215c had 0.79 on 12, before S224 made a supply site its buildings)
PLAIN_STRIKE_HIT = 0.83       # S251 stage 4: 10 of 12 hit (S215c: 18 of 18 with a good aim)
# S251 stage 4: two kinds the war resolved by its odds formula until now
SEAD_ESCORT_STRIKE_HIT = 0.45     # a strike with a SEAD escort on a site under SAM cover (aim SEAD): 5 of 11 hit (the sim's odds gave 0.87); n 11, thin
SEAD_ESCORT_STRIKE_DAMAGE = 0.64  # ...and 0.64 a hit
STANDOFF_STRIKE_HIT = 0.67        # a Standoff Strike (aim STANDOFF, not a Lutorin works): 6 of 9 hit (sim 0.80); n 9, thin
STANDOFF_STRIKE_DAMAGE = 0.71     # ...and 0.71 a hit (sim about 0.43)
# S230 (Crew Chief under XO's autonomy, 2026-11-27): blue jets lost per package, flown in DCS against the war sim's figure for the same packages (S215c table, `test-runs/S215c/REPORT.md`;
# server runs 2026-11-26 / 27, all AI). Each factor multiplies the sim's loss chance for that kind, so the defence still matters as before.
PLAIN_STRIKE_LOSS_FACTOR = 0.39      # plain supply strike, n 18: DCS 0.17 a package, sim 0.44 (S251 stage 4: 0 of 12 lost to SAMs / ground; kept, S215c + S251 pooled 0.10 vs sim 0.06)
# S251 stage 4: blue jets lost to SAMs and ground fire (the air fight is apart since v0.41.741), 56 runs, DCS against the sim's roll for the same packages; the full measured
# ratio (XO 2026-11-29: "as close as to how it would've come up if actually done inside DCS"; S230's halfway choice predates it)
FOLLOW_ATTACK_LOSS_FACTOR = 2.99     # strike / CAS behind a SEAD, n 26: DCS 1.23 a package, sim 0.58 at 1.41 (S230 n 8: halfway 1.41)
SEAD_ESCORT_STRIKE_LOSS_FACTOR = 3.46    # strike with a SEAD escort, n 11: DCS 0.45, sim 0.13 (thin)
STANDOFF_STRIKE_LOSS_FACTOR = 1.74   # Standoff Strike, n 9: DCS 0.33, sim 0.19 (thin)
CAS_LOSS_FACTOR = 2.6                # close air support (not behind a SEAD), n 20: DCS 0.65, sim 0.25 (the halves of the runs disagree, 0 vs 8.8: few losses decide it; the pooled ratio is the best estimate)
STANDOFF_DEAD_LOSS_FACTOR = 0.98     # S251 stage 4: Standoff DEAD, n 74: DCS 0.18 a package to SAMs / ground, sim 0.32 at 1.75 (S230: 1.75, XO's halfway of 3.07 on n 17 when the air losses were in the same roll; halves 0.88 / 0.10: few losses, the pooled ratio)


def is_sead_escort_strike(obj) -> bool:
    """S251 stage 4: a strike flown with a SEAD escort (aim SEAD), not a follow job behind a SEAD package."""
    return obj.type == ObjectiveType.STRIKE and obj.aim == "SEAD" and not obj.after


def is_standoff_strike(state, obj) -> bool:
    """S251 stage 4: a Standoff Strike (aim STANDOFF) on anything but a Lutorin works (the works keep their own rule)."""
    if obj.type != ObjectiveType.STRIKE or obj.aim != "STANDOFF":
        return False
    target = state.assets.get(obj.target_id)
    return target is not None and not works.is_works(target)


def is_follow_attack(obj) -> bool:
    """A bombing job behind a SEAD (no runway or standoff aim): the case the S212 server runs measured."""
    if obj.type not in (ObjectiveType.STRIKE, ObjectiveType.CAS):
        return False
    if obj.aim in ("RUNWAY", "STANDOFF"):
        return False
    return len(after_sites(obj)) > 0


def after_sites(obj) -> list:
    """The long-reach SAM sites a follow job (a STRIKE / CAS with `after` set) waits on."""
    return [x for x in (getattr(obj, "after", "") or "").split(",") if x]


def is_plain_supply_strike(state, obj) -> bool:
    """S215c: a bombing strike on a depot or fuel farm: no stand-off or runway aim, no SEAD in the package or in front of it. The Lutorin works are not supply sites here."""
    if obj.type != ObjectiveType.STRIKE:
        return False
    if obj.aim or after_sites(obj):
        return False
    target = state.assets[obj.target_id]
    if target.kind == AssetKind.ARTILLERY:
        return True              # S233d: a plain bombing strike on red's guns is the same kind of job (server run 2026-11-28, `test-runs/S233d-plain`: 4 F-16C GBU-31s killed 6 of 6, no jet lost; n 1, judgment call)
    return ground.is_supply(target)


def follow_split(cov: list) -> tuple:
    """(the follow sites, the escortable ones) for a target's covering SAMs: the sites a SEAD / standoff package must hit first, and the SA-2/3/6 a
    HARM escort handles in the package itself. Follow sites are [] when there are none or more than FOLLOW_MAX_SITES (the target stays blocked)."""
    hard = [x for x in cov if x.variant not in ESCORTABLE]
    soft = [x for x in cov if x.variant in ESCORTABLE]
    return (hard if len(hard) <= FOLLOW_MAX_SITES else []), soft


NM = 1852.0


def field_of(a) -> str:
    """The red field an asset id belongs to: `sam_<field>_N`, `ewr_<field>`, `ab_<field>`; "" for anything else (road sites, columns...)."""
    i = a.id
    if i.startswith("sam_") and "_" in i[4:]:
        return i[4:i.rindex("_")]
    if i.startswith(("ewr_", "ab_")):
        return i.split("_", 1)[1]
    return ""


def mountain_fields() -> tuple:
    """The fields whose belts count as the MOUNTAIN front: the active pack's `front.air_fields` (S90 J5), else MOUNTAIN_FIELDS (the Caucasus list)."""
    v = (theatres.active().get("front") or {}).get("air_fields")
    return MOUNTAIN_FIELDS if v is None else tuple(v)


def axis_of(a) -> str:
    """The two fronts (S20, XO 2026-11-11): "MOUNTAIN" = the air-superiority target in the north (the fields in `mountain_fields()`, their belts, radars and runways); "SEA" = everything else (the ground war on the Black Sea side)."""
    return "MOUNTAIN" if field_of(a) in mountain_fields() else "SEA"


def wave_factor(state, a) -> float:
    """1 to 3: the nearer an asset is to a blue airfield or to a dead / blind SAM site (the belt is rolled back from our side), the higher a wave ranks it (Phase 1 probe 2026-11-11)."""
    anchors = [(b.x, b.y) for b in state.bases.values() if b.kind.value == "AIRFIELD"]
    anchors += [(x.x, x.y) for x in state.assets.values() if x.kind == AssetKind.SAM and (x.destroyed or x.suppressed)]
    if not anchors:
        return 1.0
    d = min(math.hypot(a.x - ax, a.y - ay) for ax, ay in anchors) / NM
    return 1 + 2 * max(0.0, 1 - d / WAVE_NEAR_NM)


AIR_COVER_PER_FIGHTER = 0.0765      # v0.41.136: was 0.05 per aircraft of ANY kind; red's fighters are about 65% of its jets today, so this keeps today's defence term (judgment call)


def _air_cover(state: CampaignState, iads: float) -> float:
    """The red air cover that makes a strike or a DEAD harder: its serviceable FIGHTERS only (v0.41.136, Bug B). Bombers and strike jets on the ramp
    defend nothing, so adding them to the red order of battle (the striker zerg) no longer makes the whole war harder."""
    return AIR_COVER_PER_FIGHTER * red_fighter_power(state.enemy_air) * (0.6 + 0.6 * iads)


# S248 (XO 2026-11-28: the war sim by DCS performance): fighters count by their type's air-to-air power (`a2a_power`; S249: fitted on High-skill DCS duels),
# not one each. Both scales keep a Level 3 starting fleet as strong as before S248 (the mean power per fighter of a Level 3 starting fleet, seed 7, measured by
# `probes/s249/scales.py`: blue 1.086 over Caucasus and Syria; red per theatre, its own fleet: Caucasus 0.298, Syria 0.261; S248's hand table gave 1.10, 0.921,
# 0.617): the types shape each fight, each theatre's overall air strength stays where the earlier tuning put it. One scale for both theatres made Syria L3
# 55 wins / 3 defeats of 60 under S248 (was 40 / 13): so a scale per theatre. Other packs: the mean over both theatres' fighters (0.278).
RED_POWER_SCALE = {"caucasus": 1.0 / 0.298, "syria": 1.0 / 0.261}
RED_POWER_SCALE_DEFAULT = 1.0 / 0.278
BLUE_POWER_SCALE = 1.0 / 1.086
BLUE_FIGHTER_ROLES = (Role.TARCAP, Role.ESCORT, Role.SWEEP, Role.CAP)


def red_fighter_power(wings) -> float:
    """The serviceable red fighters of `wings`, each counted by its type's power (`a2a_power.red_power`) and the theatre's RED_POWER_SCALE."""
    from . import a2a_power
    total = 0.0
    for wing in wings:
        # S250: the squadrons that fly fighter jobs first; a strikers-first Su-30 squadron is not air cover (it counts with the attack jets, as the Su-24M did)
        for squadron in wing.sqns:
            if red_fighter(squadron):
                total += squadron.available * a2a_power.red_power(squadron.aircraft)
    theatre_id = theatres.active().get("id")
    scale = RED_POWER_SCALE.get(theatre_id, RED_POWER_SCALE_DEFAULT)
    return total * scale


class ObjectivePlanner:
    """Looks at the war and decides what matters today, with the FLOT rule: a target is only offered when the route to it
    does not cross an intact SAM belt in front of it; the blocking sites become DEAD objectives instead."""
    def __init__(self, d=None):
        self.d = d

    def _garrison_cover(self, state, a) -> list:
        """The long-range SAM sites (the kind a SEAD / DEAD package is sent to) whose ring covers a dug-in garrison and that can be tasked now. While any is
        alive the garrison is not offered as a CAS job: the A-10s would fly into the whole cluster (and the site's Tors and Shilkas, which are never DEAD
        targets themselves, are why only the long-range sites count)."""
        out = []
        for x in state.assets.values():
            if x.kind != AssetKind.SAM or x.destroyed or x.id.startswith("fsam_") or x.value < 5:      # v0.41.371 (S20 Phase 3): every covering long-range site counts, deep or not
                continue
            r = tm.RANGE_NM.get(x.variant, 0)
            if r >= 10 and ((x.x - a.x) ** 2 + (x.y - a.y) ** 2) ** 0.5 <= r * 1852:
                out.append(x)
        return out

    def _blockers(self, state, a) -> list:
        best = None
        for b in state.bases.values():
            bl = tm.blockers(state, (b.x, b.y), (a.x, a.y), a)
            if best is None or len(bl) < len(best):
                best = bl
        return best or []

    def plan(self, state: CampaignState, rng: random.Random, limit: int = 6, bomber: bool = True, skip: frozenset | set = frozenset(), waves: bool = True, fit=None, exclude: frozenset | set = frozenset()) -> list:
        """The order of what blue tasks (S207a), which is the order of its doctrine, not a variety rule:
        1. the SAM wave (`_wave_pass`): control of the air comes first (AFDP 3-01 Counterair: air superiority "to enable ... strategic attack, interdiction" and close air support);
        2. the CAS floor (`_cas_floor`): the ground fight's call on the air (how air is split between interdiction and CAS is the commander's apportionment decision, JP 3-30 / JP 3-56.1);
        3. every other job in score order, which already puts the belt first (DEAD on a site in front of something x1.8), then radars, then supply and works, then the rest.
        The order itself is a judgment call built on those sources. No job type is capped and none is given a place for variety's sake; the one spread rule is that a ground sector with a job
        already waits behind a sector with none (concentration is per sector). A job the turn cannot crew or reach (`fit`) is passed over for the next.

        `exclude`: (objective type, target id) of jobs already named this turn: not offered again, and a follow job may wait on an excluded DEAD job's site.

        `fit` (`jobfit.TurnFit`): what the turn can crew; a job it cannot is passed over and the slot goes to the next candidate (None: every candidate may be named).

        The jobs of ONE turn (v0.41.338, Phase 4; `limit` = how many). `bomber`: look at the carrier raid this turn (the day's raid turn only: `Session._begin_day` picks it, so the
        raid is offered once a day and not every turn). `skip`: target ids not to plan this turn (the re-tasking rule, `Session._retask_skip`). `waves` (v0.41.367): take the SAM / EWR / runway wave of SAM_WAVE for the level (not for the player's extra-jobs call)."""
        cand = []                                  # (priority, objective, blockers); v0.41.371: no depth gate, the belt rule and covering_sams are the only blockers
        def alive(aid):
            return not state.assets[aid].destroyed
        for a in state.assets.values():
            if a.destroyed or a.id in skip:
                continue
            if a.health <= ground.DOWN_HEALTH and a.kind in (AssetKind.C2, AssetKind.FUEL, AssetKind.DEPOT, AssetKind.SAM, AssetKind.EWR) and ground.active(state) and not works.is_works(a):
                continue                                   # v0.41.145: down for planning (a threshold, not the last vehicle): not hunted, it mends on its own
            defenders = [x for x in a.defended_by if alive(x)]
            if a.kind in (AssetKind.C2, AssetKind.FUEL, AssetKind.DEPOT, AssetKind.EWR):
                pr = a.value * a.health / (1 + 0.5 * len(defenders))
                if works.is_works(a) and any(q.aircraft in SLAM_PER_JET and q.available >= 2 for q in state.squadrons.values()):
                    # S111: Lutorin's works are fixed plants: the coalition hits them with stand-off weapons (SLAM-ER Hornets, released far out and low, under the long-range umbrella: the SA-5 cannot touch a low flight, see
                    # docs/CAMPAIGN.md "Long-range air defence"), so no SEAD / DEAD gate in front of them while such a squadron has 2 jets. With none, the usual gate below applies. Judgment call, XO 2026-11-19 (fox 3 high).
                    o_ = Objective("", ObjectiveType.STRIKE, a.id, pr, f"Standoff Strike: {a.name}")
                    o_.aim = "STANDOFF"
                    cand.append((pr, o_, []))
                    continue
                cov = covering_sams(state, a)
                o_ = Objective("", ObjectiveType.STRIKE, a.id, pr, f"EWR Strike: {a.name}" if a.kind == AssetKind.EWR else f"Strike {a.name}")
                if a.kind == AssetKind.EWR:
                    # S60 (XO 2026-11-12: "no EWR strikes until SAMs suppressed ... always send standoff EWR strikes. No more GPS guided EWR strikes"): an EWR is struck only once no live SAM covers it
                    # (a covered one is no job: its covering sites get their own SEAD / DEAD, and as blockers they rank higher for it), and then always from stand-off range (F-15E JSOW-C, F-16 JSOW-A, Hornet
                    # SLAM-ER, `EWR_KIT_ORDER`), with no fighter-count test. No such squadron with 2 jets: not planned, it waits.
                    if not cov:
                        if not any(q.aircraft in {ac_ for ac_, _ in EWR_KIT_ORDER} and q.available >= 2 for q in state.squadrons.values()):
                            continue
                        o_.aim = "STANDOFF"
                    cand.append((pr, o_, self._blockers(state, a) + cov))
                    continue
                fol, soft = follow_split(cov)
                if cov and all(x.variant in ESCORTABLE for x in cov):
                    # v0.41.144: a supply site under live SA-2/3/6 goes out with a HARM escort (as CAS does, v0.41.20)
                    o_.aim = "SEAD"
                    o_.description += " (with a SEAD escort)"
                    cov = []
                elif fol and (a.kind in (AssetKind.FUEL, AssetKind.DEPOT) or not soft):
                    # v0.41.158: under one or two SA-11 / SA-10 sites it goes in behind their SEAD (offered only when the day's plan has that SEAD / standoff job, see _add_followers)
                    o_.after = ",".join(x.id for x in fol)
                    if soft:
                        o_.aim = "SEAD"                                  # and the SA-2/3/6 round it get the HARM escort, as above
                    o_.description += f" (after the SEAD on {' and '.join(x.name for x in fol)}" + (", with a SEAD escort)" if soft else ")")
                    cov = []
                if (o_.aim == "" and not o_.after and not cov and a.kind in ground.SUPPLY_KINDS and STANDOFF_MIN_DEF_FLIGHTS > 0
                        and any(q.aircraft in SLAM_PER_JET and q.available >= 2 for q in state.squadrons.values())
                        and threat.defender_flights(threat.expected_defenders(state, a.x, a.y, self.d.iads if self.d else 0.5)) >= STANDOFF_MIN_DEF_FLIGHTS):
                    o_.aim = "STANDOFF"                                  # v0.41.298: red fighters are the trouble here, not SAMs: SLAM-ER Hornets, released far out
                    o_.description = f"Standoff Strike: {a.name}"
                cand.append((pr, o_, self._blockers(state, a) + cov))
            elif a.kind == AssetKind.SAM and a.value >= 5 and tm.RANGE_NM.get(a.variant, 0) >= 10:      # short-range SAMs are CAS's problem, not a SEAD/DEAD package's
                covered = sum(x.value for x in state.assets.values() if a.id in x.defended_by and not x.destroyed) / 3.0
                pr = a.value * a.health + covered
                if a.health < 0.85:                                    # SEAD blinded it or CAS thinned it, but it still stands: mop up
                    pr *= 1.5
                    desc = f"Finish off {a.name}"
                else:
                    desc = f"SEAD and DEAD: {a.name}"
                cand.append((pr, Objective("", ObjectiveType.DEAD, a.id, pr, desc), self._blockers(state, a)))
            elif a.kind == AssetKind.ARMOR:
                if a.variant == "GARRISON" and not a.id.startswith(("rfwd_", "bfwd_")) and not ground.near_front(state, a.x, a.y):
                    continue                                         # v0.41.218 (XO): no friendly ground troops, no JTAC beyond the mountains: a rear site's garrison is no CAS job
                pr = a.value * a.health * 1.4
                what = f"Close air support: dislodge the {a.name}" if a.variant == "GARRISON" else f"Close air support against {a.name}"
                z = ground.zone_of(state, a.id)
                if z is not None:                                    # a front-line column: only where the sector is actually being fought over
                    zi = ground.info(state, z)
                    if not zi["engaged"]:                            # v0.41.143: also a column our force stands facing across the line
                        continue
                    pr *= 0.7 + 0.6 * zi["pressure"]                 # the harder Red is pressing, the more urgent
                    what = f"Close air support: {zi['name']} (enemy {zi['red']:.0f}, friendly {zi['blue']:.0f})"
                    n_air = sum(1 for s_ in ((getattr(state, "ground", None) or {}).get("air_today") or []) if s_.get("sector") == z and s_.get("side") == "red")
                    if n_air:                                        # S84: red's jets are over this front today (ground._record_strike): the job matters more, and the briefing says so
                        pr *= 1.0 + 0.15 * min(2, n_air)
                        what += "; enemy air strikes expected"
                sz = ground.sector_of(state, a.id)
                if sz is not None:                                   # v0.41.102: a red forward garrison: the harder Red presses in its sector, the more it matters
                    zi = ground.info(state, sz)
                    if zi["blue"] < ground.MIN_FORCE or zi["red"] < ground.MIN_FORCE:      # nothing of ours near it, or red does not hold the sector: not a job for today
                        continue
                    pr *= 0.7 + 0.6 * zi["pressure"]
                    what = f"Close air support: dislodge the enemy forward position, {zi['name']}"
                bl = self._garrison_cover(state, a) if a.variant == "GARRISON" else []        # a dug-in garrison sits under its sites' umbrella: SEAD / DEAD goes first
                # v0.41.20: no needless banzai. A CAS target under a live SA-2/3/6 goes out only with a SEAD escort (aim "SEAD": packages.py
                # requires the HARM flight or postpones the job); under a live SA-11 / SA-10 it is blocked and that site gets a DEAD first.
                cov, hard = cas_cover(state, a)
                fol, soft = follow_split(cov)
                if bl and (fol or (soft and not hard and len(soft) <= FOLLOW_MAX_SITES)):
                    # v0.41.204 (XO 2026-10-30): a garrison under one or two SA-11 / SA-10 sites (or under SA-2/3/6 only) is no longer blocked
                    # until they are dead: it goes in behind their SEAD / standoff like any CAS (the follow job, gated on the radars), or with a
                    # HARM escort (at most FOLLOW_MAX_SITES SA-2/3/6: the three-SAM Sukhumi cluster stays DEAD-first, a judgment call). Sites that are not in `cov`
                    # (outside the gate reach) keep blocking it, as before.
                    done_ = {x.id for x in cov}
                    bl = [x for x in bl if x.id not in done_]
                if not fol:
                    bl = bl + [x for x in hard if x not in bl]
                o_ = Objective("", ObjectiveType.CAS, a.id, pr, what)
                if fol:                                              # v0.41.158: under one or two SA-11 / SA-10 sites: behind their SEAD (offered only when the day's plan has it)
                    o_.after = ",".join(x.id for x in fol)
                    o_.description += f" (after the SEAD on {' and '.join(x.name for x in fol)}" + (", with a SEAD escort)" if soft else ")")
                    if soft:
                        o_.aim = "SEAD"
                elif soft and not hard:
                    o_.aim = "SEAD"
                    o_.description += " (with a SEAD escort)"
                cand.append((pr, o_, bl))
            elif a.kind == AssetKind.ARTILLERY:
                row = arty_candidate(state, a)
                if row is not None:
                    cand.append(row)
            elif a.kind == AssetKind.AIRFIELD:
                w = state.enemy_air_at(a.id)
                # v0.41.333 (XO 2026-11-07, "remove all counter-air / standoff versions of it"): no Counter-Air strike (CBU on the ramp) and no Standoff Counter-Air (JSOW)
                # is offered any more; the runway crater below is the airfield attack. The Fighter Sweep (also a COUNTER_AIR objective) is untouched. The builder, packages and
                # briefing code for the strike versions stays in place, unreachable for new plans, for a later cleanup.
                if w is not None and not runways.is_closed(state, a.id):         # S90 J5: a field with no wing (a pack whose bomber base has `bomber_wing` 0 at a level) has no aircraft to catch: no runway job. v0.41.254: crater the runway (a STRIKE with aim RUNWAY); 3 bomb hits close the field for 2-5 days
                    prr = a.value * 0.9 * (w.available / max(1, w.authorized))
                    o_ = Objective("", ObjectiveType.STRIKE, a.id, prr, f"OCA: Runway Strike, {a.name} ({w.available} aircraft)")
                    o_.aim = "RUNWAY"
                    cand.append((prr, o_, self._blockers(state, a) + covering_sams(state, a)))
        blocking = {x.id for c in cand for x in c[2]} | {sid for c in cand for sid in after_sites(c[1])}      # sites that stand in front of something else
        pool, follows = [], []
        fsites = {sid for c in cand if not c[2] for sid in after_sites(c[1])}
        for pr, o, bl in cand:
            if bl or (o.type, o.target_id) in exclude:
                continue
            if o.type == ObjectiveType.DEAD and o.target_id in blocking:
                pr *= 1.8                                              # clear the belt first
                if o.target_id in fsites:
                    pr *= 1.4                                          # v0.41.158: and a site with a strike or CAS job waiting behind its SEAD (judgment call)
            if o.type == ObjectiveType.STRIKE and o.aim != "RUNWAY" and state.assets[o.target_id].kind in (AssetKind.FUEL, AssetKind.DEPOT):
                pr += SUPPLY_FIRST_BONUS                           # v0.41.273: supplies before the ordinary DEAD jobs, behind the belt-clearing SEAD
                if works.is_works(state.assets[o.target_id]):
                    pr += works.PLAN_BONUS                         # S111: Lutorin's works come before the ordinary supply strikes
            if o.type == ObjectiveType.STRIKE and state.assets[o.target_id].kind == AssetKind.EWR:
                e = state.assets[o.target_id]
                pr = (EWR_STRIKE_BASE + EWR_GAP_WEIGHT * detection.gap_share(state, e)) * e.health      # v0.41.347: right after the SEAD, ahead of DEAD and supply strikes
            (follows if o.after else pool).append((pr, o))
        from . import fleet as _fl
        fleet = _fl.carrier(state)                                    # v0.41.257: None while the carrier is sunk
        if fleet and self.d is not None and self.d.bomber_policy != "none" and bomber:
            from . import bombers                                    # v0.41.105: the bomber wing is a trump card: safe window or desperation, never fewer than 4, 2 escorts each
            dec = bombers.decide(state, self.d)
            if dec["mode"] != "hold":
                pr = (12.0 if dec["mode"] == "desperate" else 7.0) + 0.3 * dec["n"]
                bombers.note_launch(state)
                pool.append((pr, Objective("", ObjectiveType.FLEET_DEFENSE, fleet.id, pr, f"Intercept a bomber raid on {fleet.name}")))
            else:
                bombers.note_stage(state, dec)                       # v0.41.109: the warning day before the raid
        if fleet:
            tot = sum(x.available for x in state.enemy_air)
            auth = sum(x.authorized for x in state.enemy_air) or 1
            pr = 3.0 + 4.0 * tot / auth
            pool.append((pr, Objective("", ObjectiveType.BARCAP, fleet.id, pr, f"Combat air patrol over {fleet.name}")))
        def score_then_tie(row):
            return (row[0], rng.random())              # S207e: no jitter on the scores; equal scores are broken by the seeded draw
        scored = sorted(pool, key=score_then_tie, reverse=True)
        picked, taken = [], set()
        used = set()                                           # v0.41.345 (scaled tasking, Phase B): ground sectors that already have a job: a second job in one comes only when no unused sector has a candidate
        sec = {id(o): job_sector(state, o) for _, o in scored}
        def take(k: int) -> bool:
            # Name the candidate, unless the turn has no jets left for it.
            objective = scored[k][1]
            if fit is not None:
                if not fit.fits(objective):
                    return False
                fit.spend(objective)
            taken.add(k); picked.append(scored[k])
            if sec[id(scored[k][1])] is not None:
                used.add(sec[id(scored[k][1])])
            return True
        def best():                                            # the best-scored candidate of an unused sector, else of any
            c = [k for k in range(len(scored)) if k not in taken]
            def used_sector_then_rank(k):
                return (sec[id(scored[k][1])] in used, k)
            c.sort(key=used_sector_then_rank)                          # scored is sorted best first, so the index is the score rank
            for k in c:
                if fit is None or fit.fits(scored[k][1]):
                    return k
            return None
        if waves and self.d is not None:
            rwy_belt = {x.id for _, o_, bl_ in cand if o_.type == ObjectiveType.STRIKE and o_.aim == "RUNWAY"
                        and axis_of(state.assets[o_.target_id]) == "MOUNTAIN" for x in bl_}      # v0.41.375: the sites that stand in front of a northern runway job
            limit += self._wave_pass(state, scored, take, rwy_belt)
        floor = self._cas_floor(state, scored, take, picked, limit)       # S207a: the engaged sectors' CAS first
        floor |= self._arty_floor(state, scored, take, picked, limit)     # S233d: then the guns shelling the hardest-pressed sector
        while len(picked) < limit:                             # then the score order, which is the doctrine order
            k = best()
            if k is None:
                break
            take(k)
        picked.sort(key=_first_item, reverse=True)
        named_dead = set()
        for kind, target_id in exclude:
            if kind == ObjectiveType.DEAD:
                named_dead.add(target_id)
        picked = self._add_followers(state, picked, sorted(follows, key=score_then_tie, reverse=True), limit, fit, named_dead, floor)
        picked = self._stage_dead(state, picked, limit, floor)
        out = []
        for i, (_, o) in enumerate(picked, 1):
            o.id = f"obj-t{state.turn}-{i}"                              # v0.41.338: by the turn (a day has 12 plans now)
            out.append(o)
        if waves:                                                        # S104: the F-117A's night jobs, on top of the turn's list (none without an F-117A squadron, by day, or with night ops off)
            from . import f117
            for k, o in enumerate(f117.objectives(state, skip | {x.target_id for x in out}), 1):
                o.id = f"obj-t{state.turn}-f{k}"
                out.append(o)
        return out

    def _arty_floor(self, state, scored: list, take, picked: list, limit: int) -> set:
        """S233d: after the CAS floor, the strike on the guns behind the hardest-pressed engaged sector, at most ARTY_FLOOR_MAX a turn, inside `limit` (troops under
        bombardment get air support against the guns: Warsaw Pact and NATO practice alike, `queue/next.md` doctrine notes; the share is a judgment call)."""
        taken_here: set = set()
        if not ground.active(state):
            return taken_here
        sectors = []
        for index in range(ground.n_zones(state.ground)):
            info = ground.info(state, index)
            if info["engaged"] and info["pressure"] >= ARTY_FLOOR_PRESSURE:
                sectors.append((-info["pressure"], index))
        for _pressure, sector in sorted(sectors):
            if len(taken_here) >= ARTY_FLOOR_MAX or len(picked) >= limit:
                break
            for k, (_score, objective) in enumerate(scored):
                target = state.assets.get(objective.target_id)
                if target is None or target.kind != AssetKind.ARTILLERY or arty_sector(target) != sector:
                    continue
                already = False
                for _s, other in picked:
                    if other is objective:
                        already = True
                if already:
                    break
                if take(k):
                    taken_here.add(id(objective))
                    break
        return taken_here

    def _cas_floor(self, state, scored: list, take, picked: list, limit: int) -> set:
        """S207a: the best CAS job of each engaged ground sector (`ground.info`: troops in contact), the sector red presses hardest first, at most
        `CAS_FLOOR_MAX`, inside `limit`. -> the objects (by id()) taken here, which the later passes must not push out of the list."""
        taken_here: set = set()
        if not ground.active(state):
            return taken_here
        sectors = []
        for index in range(ground.n_zones(state.ground)):
            info = ground.info(state, index)
            if info["engaged"]:
                sectors.append((-info["pressure"], index))
        for _pressure, sector in sorted(sectors):
            if len(taken_here) >= CAS_FLOOR_MAX or len(picked) >= limit:
                break
            for k, (_score, objective) in enumerate(scored):
                if objective.type != ObjectiveType.CAS or cas_sector(state, objective) != sector:
                    continue
                already = False
                for _s, other in picked:
                    if other is objective:
                        already = True
                if already:
                    break
                if take(k):
                    taken_here.add(id(objective))
                    break
        return taken_here

    def _wave_pass(self, state, scored: list, take, rwy_belt: frozenset | set = frozenset()) -> int:
        """v0.41.367 (S20 Phase 2): take the turn's wave out of the pool BEFORE the score order, so the SAM work is not crowded out by it. Three quotas (SAM_WAVE): sea SAM-DEAD jobs, mountain SAM-DEAD and EWR
        strikes, northern runway craters (a cratered field flies nothing; without a quota the runway job is never planned). Ordered by score x wave_factor (mountain: x the field's ready / authorized jets).
        -> how many were taken (the caller raises `limit` by that, so the wave is on top of the turn's jobs)."""
        q_sea, q_mtn, q_rwy = SAM_WAVE.get(int(getattr(self.d, "level", 2)), SAM_WAVE[2])
        lists = {"SEA": [], "MOUNTAIN": [], "RUNWAY": []}
        for k, (s, o) in enumerate(scored):
            a = state.assets.get(o.target_id)
            if a is None or field_of(a) == "":
                continue
            if o.type == ObjectiveType.DEAD and not o.aim and a.kind == AssetKind.SAM:
                ax = axis_of(a)
            elif o.type == ObjectiveType.STRIKE and a.kind == AssetKind.EWR and axis_of(a) == "MOUNTAIN":
                ax = "MOUNTAIN"
            elif o.type == ObjectiveType.STRIKE and o.aim == "RUNWAY" and axis_of(a) == "MOUNTAIN":
                ax = "RUNWAY"
            else:
                continue
            key = s * wave_factor(state, a)
            if ax == "MOUNTAIN":
                if o.type == ObjectiveType.DEAD and o.target_id in rwy_belt:
                    key *= RUNWAY_BELT_FACTOR                         # v0.41.375: this site guards a northern runway
                w = state.enemy_air_at("ab_" + field_of(a))
                if w is not None:
                    key *= 1 + w.available / max(1, w.authorized)
            lists[ax].append((-key, k))
        n = 0
        for ax, q in (("SEA", q_sea), ("MOUNTAIN", q_mtn), ("RUNWAY", q_rwy)):
            taken_here = 0
            for _, k in sorted(lists[ax]):
                if taken_here >= q:
                    break
                if take(k):                                        # (False: no jets left for it; the next of the same kind is tried)
                    taken_here += 1
                    n += 1
        return n

    def _add_followers(self, state, picked: list, follows: list, limit: int, fit=None, named_dead: set | None = None, floor: set | None = None) -> list:
        """v0.41.158: a STRIKE / CAS under one or two SA-11 / SA-10 sites goes in behind their SEAD: it is offered only when today's list already has
        the DEAD job of every one of those sites (which _stage_dead turns into a SEAD / standoff package), so those sites have their radars busy
        (or blind) when it arrives. It takes a free slot, or the place of a lower-ranked job of a type that has another one. Judgment call: the
        public SEAD sources describe suppression as temporary and partial, so the job is held (turned back) when the SEAD verdict fails."""
        valve = int(getattr(self.d, 'sead_valve', SEAD_FAIL_VALVE))
        dead_sites = {o.target_id for _, o in picked if o.type == ObjectiveType.DEAD and not o.aim}
        dead_sites |= named_dead or set()                          # (sites whose DEAD job the turn named earlier: the refill's call)
        for s, o in follows:
            sites = after_sites(o)
            if not sites or any(sid not in dead_sites or sid not in state.assets
                                or not (long_range_site(state, state.assets[sid]) or sead_fail(state, sid) < valve) for sid in sites):
                continue
            if fit is not None and not fit.fits(o):
                continue                                   # nobody can get there (or no jets left for it)
            if len(picked) >= limit:
                per = {}
                for _, p in picked:
                    per[p.type] = per.get(p.type, 0) + 1
                weak = [(t, p) for t, p in picked if p.type != ObjectiveType.DEAD and not p.after and per[p.type] > 1 and t < s and id(p) not in (floor or set())]
                if not weak:
                    continue
                picked.remove(min(weak, key=_first_item))
            picked.append((s, o))
        picked.sort(key=_first_item, reverse=True)
        return picked

    def _stage_dead(self, state, picked: list, limit: int, floor: set | None = None) -> list:
        """SEAD first. Each SEAD / DEAD job becomes two packages for the same site: a SEAD package that blinds the radars, and a DEAD package that
        goes in 25 minutes later and only if the radars are blind (see blinded_today). After SEAD_FAIL_VALVE failed days on the same site the
        combined package is offered again. The pair counts against the day's package limit: the lowest-priority other jobs make room."""
        out, extra = [], 0
        for s_, o in picked:
            if o.type == ObjectiveType.DEAD and not o.aim and long_range_site(state, state.assets[o.target_id]):
                a = state.assets[o.target_id]
                out.append((s_, Objective("", ObjectiveType.DEAD, o.target_id, o.priority, f"Standoff DEAD: destroy {a.name}", "STANDOFF")))
            elif o.type == ObjectiveType.DEAD and not o.aim and sead_fail(state, o.target_id) < int(getattr(self.d, 'sead_valve', SEAD_FAIL_VALVE)):
                a = state.assets[o.target_id]
                out.append((s_, Objective("", ObjectiveType.DEAD, o.target_id, o.priority, f"SEAD: suppress {a.name}", "SEAD")))
                out.append((s_, Objective("", ObjectiveType.DEAD, o.target_id, o.priority, f"Close DEAD: destroy {a.name}, once its radars are down", "DEAD")))
                extra += 1
            else:
                out.append((s_, o))
        while extra > 0 and len(out) > limit:
            for k in range(len(out) - 1, -1, -1):
                if out[k][1].type != ObjectiveType.DEAD and id(out[k][1]) not in (floor or set()):
                    del out[k]
                    break
            else:
                break
            extra -= 1
        return out


# S233d: the radar SAMs that make a strike on red's guns a stand-off job (queue/next.md 3b, "rule by THREAT, not by jet"): the short-range radar systems that travel with
# the army (SA-8, SA-15, SA-19) within their own ring, besides the gate sites of `covering_sams`. Without one, the guns get a plain strike from medium altitude, above MANPADS and guns.
ARTY_RADAR_SHORT = ("SA-8", "SA-15", "SA-19")
ARTY_KIT_ORDER = (("F-16C", "JSOW"), ("FA-18C", "JSOW"))      # S233d: JSOW-A (BLU-97 bomblets) on guns that stand still to fire; the F-15E's AGM-154A kit is a later step


def arty_sector(a):
    """S233d: the sector index of an `arty_N` asset, or None."""
    if not a.id.startswith("arty_"):
        return None
    try:
        return int(a.id[5:]) - 1
    except ValueError:
        return None


def arty_radar_cover(state, a) -> list:
    """S233d: live short-range radar SAM sites whose own ring covers red's guns at `a`."""
    from . import threatmap as tm
    out = []
    for x in state.assets.values():
        if x.kind != AssetKind.SAM or x.variant not in ARTY_RADAR_SHORT or x.destroyed or x.health <= ground.DOWN_HEALTH or getattr(x, "suppressed", False):
            continue
        if math.hypot(x.x - a.x, x.y - a.y) <= tm.RANGE_NM.get(x.variant, 0) * 1852:
            out.append(x)
    return out


def arty_candidate(state, a):
    """S233d: (score, objective, blockers) for a strike on red's guns behind an engaged sector (troops in contact are under their fire), or None. Scored like that sector's
    CAS (value x health x pressure). Under an SA-11 / SA-10 it is blocked as a CAS target is (DEAD first); under SA-2/3/6 or a short-range radar SAM it is a Standoff Strike
    (JSOW-A from F-16C / F/A-18C, ARTY_KIT_ORDER) when such a squadron has two jets; else a plain strike."""
    i = arty_sector(a)
    if i is None or not ground.active(state) or a.health <= ground.DOWN_HEALTH:
        return None
    info = ground.info(state, i)
    if not info["engaged"] or ground.red_strength(state, i) < ground.MIN_FORCE:
        return None
    pr = a.value * a.health * (0.7 + 0.6 * info["pressure"])
    cov, hard = cas_cover(state, a)
    radar = arty_radar_cover(state, a)
    o_ = Objective("", ObjectiveType.STRIKE, a.id, pr, f"Strike: artillery behind {info['name']} (its guns shell our line)")
    if hard:
        return (pr, o_, list(hard))
    if cov or radar:
        has_kit = False
        for aircraft, _kit in ARTY_KIT_ORDER:
            for q in state.squadrons.values():
                if q.aircraft == aircraft and q.available >= 2:
                    has_kit = True
        if not has_kit:
            return None                                  # under a radar SAM with no stand-off jets: no job today (the rule is by threat; no low bombing run under it)
        o_.aim = "STANDOFF"
        o_.description = f"Standoff Strike: artillery behind {info['name']} (its guns shell our line)"
    return (pr, o_, [])


def cas_sector(state, o):
    """The ground sector a CAS job supports: its front column's (`ground.zone_of`) or its forward garrison's (`ground.sector_of`); None for neither."""
    sector = ground.zone_of(state, o.target_id)
    if sector is None:
        sector = ground.sector_of(state, o.target_id)
    return sector


def job_sector(state, o):
    """v0.41.345 (scaled tasking, Phase B): the ground sector a job belongs to, the sector centre (`state.ground["centers"]`) nearest its target, or None: a fleet job (BARCAP, FLEET_DEFENSE) or a
    campaign with no ground war has no sector and is never held back by the front-spread rule (`ObjectivePlanner.plan`). Judgment call: the nearest centre of the target, for every job type."""
    if o.type in (ObjectiveType.FLEET_DEFENSE, ObjectiveType.BARCAP):
        return None
    cs = (getattr(state, "ground", None) or {}).get("centers")
    a = state.assets.get(o.target_id)
    if not cs or a is None:
        return None
    if a.kind == AssetKind.ARTILLERY:
        return arty_sector(a)                         # S233d: the guns belong to the sector they shell (they stand 10 km behind it, often nearer the next sector's centre)
    def distance_to_centre(i):
        return math.hypot(a.x - cs[i][0], a.y - cs[i][1])
    return min(range(len(cs)), key=distance_to_centre)


def chance(rng: random.Random, p: float, variance: float) -> bool:
    """Percentile roll. variance 1 = a straight d100 against p; 0 = deterministic (succeeds if p >= 50%)."""
    u = variance * rng.random() + (1 - variance) * 0.5
    return u < p


def measured_p(share: float, variance: float) -> float:
    """S251 stage 4: the odds that make `chance` succeed exactly `share` of the time at this variance (the roll is variance x U + (1 - variance) x 0.5 < p)."""
    return share * variance + (1.0 - variance) * 0.5


def count_roll(rng, n: int, p: float, variance: float) -> int:
    if variance <= 0.001:
        return int(round(n * p))
    return sum(1 for _ in range(n) if rng.random() < p)


SEAD_LEARN = 0.10             # each failed SEAD day on a site adds this to the next SEAD package's odds (the defence is being worn down and located)...
SEAD_LEARN_MAX = 0.40         # ...up to this much
SEAD_WEAR = 0.04              # health a failed SEAD still takes off the site
SEAD_FAIL_VALVE = 3           # days of failed SEAD on the same site before the combined SEAD + DEAD package is offered again
DEAD_STAGE_GAP_MIN = 10       # the DEAD package starts this long after the SEAD package of the same site (a radar hold covers the SEAD running late)


def sead_fail(state, site: str) -> int:
    return int(((state.raids or {}).get("sead_fail") or {}).get(site, 0))


def note_sead(state, site: str, blinded: bool) -> None:
    """Record a SEAD result for a site: today's verdict (the DEAD stage reads it) and the running count of failed days (the valve)."""
    if state.raids is None:
        state.raids = {}
    state.raids.setdefault("sead", {})[site] = bool(blinded)
    ff = state.raids.setdefault("sead_fail", {})
    ff[site] = 0 if blinded else int(ff.get(site, 0)) + 1


def sead_stage_in_plan(state, site: str, aims: tuple = ("SEAD",)) -> bool:
    """Is there a SEAD package (not scrubbed) for this site in today's plan? (`aims`: which kinds count; a follow job accepts a standoff package too.)"""
    return any(p["objective"].get("type") == "DEAD" and p["objective"].get("aim") in aims and p["objective"].get("target_id") == site
               and not (p.get("extra") or {}).get("scrub") for p in (state.plan or []))


def blinded_today(state, site: str) -> bool:
    """Are the site's radars out for the DEAD stage: blinded by a SEAD package that already went in, or by one that is in today's plan and has a
    verdict of success (the dice are cast when the day is planned, so every part of the program reads the same answer)."""
    a = state.assets.get(site)
    if a is None:
        return False
    return bool(a.suppressed or (((state.raids or {}).get("sead") or {}).get(site) and sead_stage_in_plan(state, site)))


def follow_ready(state, obj) -> bool:
    """v0.41.158: may a follow job (STRIKE / CAS with `after`) go in? Every site it waits on is gone, already blinded, or has a SEAD / standoff
    package in today's plan whose cast verdict is success (the dice are cast at planning, so the sim, the briefing and the mission builder agree)."""
    return all(site_blind_today(state, sid) for sid in after_sites(obj))


def site_blind_today(state, sid: str) -> bool:
    """For a follow job: is this long-reach site gone, already blinded, or hit today by a SEAD / standoff package with a verdict of success?"""
    a = state.assets.get(sid)
    if a is None or a.destroyed or a.suppressed:
        return True
    return bool(((state.raids or {}).get("sead") or {}).get(sid) and sead_stage_in_plan(state, sid, SEAD_AIMS))


def raid_alert_members(state, pkg) -> list:
    """RAIDALERT: [(base asset id, type, 2)] of red's sea patrols over a carrier raid's way in (`redair.raid_alert_flights`), one pair a station: the pair up at the package's start, else the
    station's first. [] for any other package."""
    if not (pkg.extra or {}).get("setpiece"):
        return []
    from . import redair
    start_min = None
    if pkg.start:
        start_min = int(pkg.start[:2]) * 60 + int(pkg.start[3:5])
    out = []
    for entries in redair.raid_alert_flights(state):
        up = entries[0]
        for entry in entries:
            if start_min is not None and entry["start"] <= start_min <= entry["end"]:
                up = entry
                break
        out.append((up["wing"], up["type"], int(up["size"])))
    return out


def flight_weight(f) -> float:
    w = ROLE_WEIGHT[f.role]
    if f.role == Role.CAS and f.aircraft not in HOG_KEYS and not f.is_player:
        w *= JET_CAS_FACTOR
    if f.role in BLUE_FIGHTER_ROLES:
        from . import a2a_power
        w *= a2a_power.blue_power(f.aircraft) * BLUE_POWER_SCALE        # S248: a fighter flight counts by its type's air-to-air power
    return w


RAID_SAM_PRESSURE = 0.12     # v0.41.305: blue's intercept strength lost per live SAM site that still threatens the carrier raid's lane (judgment call, no source: three live sites cost about a third)
RAID_SAM_FLOOR = 0.4         # ...never below this share
# S215b: what the fighters lose in an intercept of an escorted raid the player did not fly, stopped or not. Measured in 15 intercepts on the dedicated server (2026-11-26, all AI, Caucasus and
# Syria, many packages at once, which may overstate them); XO chose the measured figures. The raiders' own losses already matched DCS and are unchanged.
INTERCEPT_BLUE_LOSS_P = 0.14     # each intercepting jet: S251 stage 4, 42 intercepts, 40 of 278 lost (S215b: 28 of 120, 0.23)
INTERCEPT_ESCORT_LOSS_P = 0.58   # each red escort and sweep fighter: S251 stage 4, 100 of 174 lost (S215b: 84 of 142, 0.59)
AWACS_DASH_KILL_P = 0.15         # S181 P3b: each interceptor of the AWACS dash that gets past the guard kills the E-3 with this chance (it retreats from fighters, S176b; judgment call, to be measured on the server)
AWACS_DASH_KILL_P_ALONE = 0.35   # ...when no guard flew that turn (judgment call)


class WarSimulator:
    def __init__(self, d: Difficulty, rng: random.Random | None = None, skills: dict | None = None):
        self.d, self.rng = d, rng or random.Random()
        # S257: the DCS AI skill each side flies ({"red": "Good", "blue": "High"}): the Settings choice, else the level's (red `d.enemy_skill`, blue High)
        self.skills = skills or {"red": getattr(d, "enemy_skill", "High"), "blue": "High"}

    def _air_term(self, state: CampaignState, pkg: Package) -> float:
        """The red air part of a package's defence, exactly as `odds` counts it. S251: the loss rolls take it out (the air fight, `air_fight.fight`,
        decides the losses to red fighters); the odds of hitting the target still count it."""
        obj = pkg.objective
        air = _air_cover(state, self.d.iads)
        if detection.unseen(pkg):
            air *= detection.BARCAP_ONLY_AIR
        if obj.type in (ObjectiveType.STRIKE, ObjectiveType.COUNTER_AIR) and obj.aim == "STANDOFF":
            air *= STANDOFF_AIR_FACTOR
        return air

    def odds(self, state: CampaignState, pkg: Package) -> tuple:
        obj = pkg.objective
        strength = sum(f.count * flight_weight(f) for f in pkg.flights)
        has_sead = any(f.role == Role.SEAD for f in pkg.flights)
        sam = 0.0
        if obj.type not in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE):
            t = state.assets[obj.target_id]
            sam = sum(1.5 * state.assets[x].health * (0.4 if state.assets[x].suppressed else 1.0)
                      for x in t.defended_by if not state.assets[x].destroyed)
            if t.kind == AssetKind.SAM and not t.destroyed:
                sam += 1.5 * t.health
                sam += 0.8 * sum(g.health for g in state.assets.values() if g.guards == t.id)     # a dug-in garrison makes the site harder
            elif t.kind in (AssetKind.FUEL, AssetKind.DEPOT) and not t.destroyed:
                sam += 0.8 * sum(g.health for g in state.assets.values() if g.guards == t.id and not g.destroyed)     # v0.41.241: a road site's battalion makes the strike harder
            for sid in after_sites(obj):                  # v0.41.158: a follow job: the SA-11 / SA-10 sites it waits on are blinded (follow_ready), but still there
                x_ = state.assets.get(sid)
                if x_ is not None and not x_.destroyed and sid not in t.defended_by:
                    sam += 1.5 * x_.health * 0.4
            sam *= 0.6 + 0.8 * self.d.iads
            if obj.aim == "STANDOFF" and works.is_works(state.assets[obj.target_id]):
                sam *= works.STANDOFF_SAM                  # S111: released outside the rings: the sites near a works barely count
            if has_sead:
                sam *= 0.5
        air = _air_cover(state, self.d.iads)
        if detection.unseen(pkg):
            air *= detection.BARCAP_ONLY_AIR              # v0.41.346 (Phase 7a): red did not see this package (the verdict cast at plan time): only its planned patrols answer
        if obj.type in (ObjectiveType.STRIKE, ObjectiveType.COUNTER_AIR) and obj.aim == "STANDOFF":
            air *= STANDOFF_AIR_FACTOR                    # v0.41.298: released outside the fighters' reach
        defense = sam + air
        if obj.type == ObjectiveType.STRIKE and obj.aim == "SEAD":
            # v0.41.144: a supply strike under escortable SAM cover goes in at the SEAD flight's own chance (the salvo-size rule of sead_p: the HARMs
            # against the covering sites' weight), not worse than the plain strike odds (judgment call; the roll rates are unchanged)
            t = state.assets[obj.target_id]
            cov = covering_sams(state, t)
            s_sead = sum(f.count * ROLE_WEIGHT[Role.SEAD] for f in pkg.flights if f.role == Role.SEAD)
            site = sum((1.0 + 0.8 * self.d.iads) * x.health for x in cov)
            p_s = min(0.95, s_sead / (s_sead + site)) if (s_sead and site) else (0.95 if s_sead else 0.0)
            p_e = max(p_s, strength / (strength + defense) if strength + defense else 0.0) if cov else (strength / (strength + defense) if strength + defense else 0.0)
            if not is_follow_attack(obj):
                return measured_p(SEAD_ESCORT_STRIKE_HIT, self.d.variance), strength, defense       # S251 stage 4: measured
            return max(0.02, min(0.98, p_e + tempo.get(state, "STRIKE"))), strength, defense
        p0 = strength / (strength + defense) if strength + defense else 0.0
        p = max(0.02, min(0.98, p0 + tempo.get(state, tempo.kind_of(obj.type))))
        if is_follow_attack(obj):
            p = measured_p(FOLLOW_ATTACK_HIT, self.d.variance)       # S251 stage 4: measured (S212 was a floor of 0.8); the losses still come from strength against defense
        if is_plain_supply_strike(state, obj):
            p = measured_p(PLAIN_STRIKE_HIT, self.d.variance)        # S251 stage 4: measured (S215c was a floor of 0.8)
        if is_standoff_strike(state, obj):
            p = measured_p(STANDOFF_STRIKE_HIT, self.d.variance)     # S251 stage 4: measured
        return p, strength, defense

    def _resolve_sweep(self, state: CampaignState, pkg: Package, force: dict | None = None) -> dict:
        """A Fighter Sweep fights the enemy fighters near its area; the target itself is not attacked. Kills come off the nearest wings, which
        lowers the enemy air term (and so the losses) of the packages resolved after it."""
        import math
        d, rng = self.d, self.rng
        t = state.assets[pkg.objective.target_id]
        def wing_distance_to_target(w):
            return math.hypot(state.assets[w.base_asset_id].x - t.x, state.assets[w.base_asset_id].y - t.y)
        wings = sorted([w for w in state.enemy_air if w.available > 0 and w.base_asset_id in state.assets],
                       key=wing_distance_to_target)[:3]
        strength = sum(f.count * flight_weight(f) for f in pkg.flights)
        red = red_fighter_power(wings) * (0.6 + 0.6 * d.iads) * 0.25        # S248: the wings' fighters by type power (was every aircraft of the wing, bombers included)
        p = max(0.02, min(0.98, (strength / (strength + red) if strength + red else 0.0) + tempo.get(state, "AIR")))
        ok = force["success"] if force and "success" in force else chance(rng, p, d.variance)
        lines = [f"{pkg.objective.description}: {'AIR CLEARED' if ok else 'CONTESTED'}"]
        # S251: the kills and the losses come from the air fight as DCS showed it (a sweep met few red fighters there: MEET_SHARE)
        lost_by = {}
        air_fight.apply(state, pkg, air_fight.fight(state, pkg, t.x, t.y, skills=self.skills), lines, lost_by)
        for ln in lines:
            state.note(ln.strip())
        return {"success": ok, "odds": p, "lines": lines, "objective": pkg.objective.description, "roll": {"success": ok}, "lost_by": lost_by}

    def _resolve_raid(self, state: CampaignState, pkg: Package, force: dict | None = None) -> dict:
        d, rng = self.d, self.rng
        bw = state.enemy_air_at(pkg.extra.get("bomber_wing", "")) if pkg.extra else None
        strength = sum(f.count * flight_weight(f) for f in pkg.flights)
        esc = pkg.extra.get("escorts", 0)
        for _wing, _type, alert_jets in raid_alert_members(state, pkg):     # RAIDALERT: red's sea patrols over the raid's way in weigh like its escorts (blue's FLEET_ALERT pairs are package flights, in `strength`)
            esc += alert_jets
        kh59_ = raids.is_kh59(pkg.extra)                                    # S48: a Kh-59M raid is a standoff raid like the SEAD package. S211: stopped before launch, salvo shot down, or arrived (`raids.KH59_*`)
        fighter_part = strength                                             # S234b: blue's fighters' part of what meets the raid (red learns from it), the field's air defence apart
        ad_part = 0.0
        if pkg.extra.get("land") and not pkg.extra.get("sead") and not kh59_:           # v0.41.30: the batteries round the raid's target fight it too (sams.covering_ad, AD_RAID_WEIGHT); S36b: not a SEAD raid, which fires its Kh-31P from standoff, outside the site's reach; S48: nor a Kh-59M raid, which launches from about 50 nm, outside the point defences
            from .sams import covering_ad, AD_RAID_WEIGHT
            from .raids import aim_xy
            ad_share = raids.SEAD_FLANK_AD_SHARE if pkg.extra.get("flank_of") else 1.0          # S186: a flank raid came in on the Patriot's blind side: the field's air defence counts less
            ad_part = AD_RAID_WEIGHT * ad_share * covering_ad(state, *aim_xy(state, pkg.objective.aim, state.bases[pkg.objective.target_id]))
            strength += ad_part
        up_, psq_ = False, None
        from . import blue_barcap
        if pkg.extra.get("land") and pkg.extra.get("bomber_wing"):        # v0.41.86: a base patrol on station on the side the raid comes from adds a pair
            wa_ = state.assets.get(pkg.extra["bomber_wing"])
            fb_ = state.bases.get(pkg.objective.target_id)
            if wa_ is not None and fb_ is not None and fb_.kind.value != "CARRIER":
                s0_ = int(pkg.start[:2]) * 60 + int(pkg.start[3:5]) if pkg.start else None        # v0.41.339: the planned pairs are known by turn: is one up while the raid package is out?
                up_, psq_ = blue_barcap.patrol_up(state, rng, fb_, (wa_.x, wa_.y), window=(s0_ - blue_barcap.LEAD_MIN, s0_ + blue_barcap.PACKAGE_WINDOW_MIN) if s0_ is not None else None)
                if up_:
                    strength += blue_barcap.PATROL_RAID_WEIGHT * ROLE_WEIGHT[Role.CAP]
                    fighter_part += blue_barcap.PATROL_RAID_WEIGHT * ROLE_WEIGHT[Role.CAP]
        live_ = [state.assets[x] for x in (pkg.extra.get("prep_sites") or []) if x in state.assets
                 and not state.assets[x].destroyed and state.assets[x].health > 0.25 and not getattr(state.assets[x], "suppressed", False)]
        if live_:                                                          # v0.41.305 (XO 2026-11-05: "the war planner takes into account what happened on those packages"): each SAM site still threatening the lane (the SEAD / DEAD packages ahead of the raid did not take it down) costs blue's fighters reach
            strength *= max(RAID_SAM_FLOOR, 1.0 - RAID_SAM_PRESSURE * len(live_))
        layer_live = 0                                                     # S183 rule 2: wave 2 of a layered SEAD raid meets the outer Patriot too when wave 1 did not bring it down (the same pressure per live site as the prep sites)
        for layer_id in (pkg.extra.get("layer_sites") or []):
            layer_site = (getattr(state, "blue_sams", None) or {}).get(layer_id)
            if layer_site is not None and not layer_site.destroyed and layer_site.health > 0.25:
                layer_live += 1
        if layer_live:
            strength *= max(RAID_SAM_FLOOR, 1.0 - RAID_SAM_PRESSURE * layer_live)
        nb_ = int(pkg.extra.get("bombers", 4)) if pkg.extra else 4
        p = strength / (strength + 2.5 + 2.0 * d.iads + 0.4 * esc + 0.25 * max(0, nb_ - 4))     # v0.41.155 (red zerg): a mass raid is harder to stop (judgment call)
        # `ok` = the raid was stopped before it could strike. S211, a Kh-59M raid: it can also launch and have its salvo shot down (`shot_down`); the roll keeps both, the war sim replays rolls
        shot_down = False
        if force and "success" in force:
            shot_down = bool(force.get("shot_down"))
            ok = bool(force["success"]) and not shot_down
        else:
            ok = chance(rng, p, d.variance)
            if kh59_:
                ok = ok and rng.random() < raids.KH59_PRELAUNCH_SHARE          # the roll's result, kept this share of the time: halving the odds would cut far more through the compressed dice
                shot_down = not ok and rng.random() < raids.KH59_SALVO_STOP
        header = "RAID STOPPED" if ok else ("MISSILES SHOT DOWN" if shot_down else "RAID GOT THROUGH")
        lines = [f"{pkg.objective.description}: {header}"]
        lines += self._awacs_dash(state, pkg)
        if pkg.extra.get("unseen_raid"):                                    # v0.41.348 (Phase 7b): no AWACS was up, blue's planned patrols alone met it
            lines.append("   not detected: no AWACS was on orbit, only the planned patrols met it")
            ra_ = state.raids if state.raids is not None else {}
            ra_["unseen_n"] = int(ra_.get("unseen_n", 0)) + 1
        tu_ = bool(pkg.extra.get("land")) and pkg.extra.get("raider") == raids.TU22              # v0.41.355 (Phase 10a): the Tu-22M3 land strike: a 2-ship, its own losses and hit size
        raiders_lost = 0                                                    # S234b: for red's memory (`red_cover_learn`)
        if bw is not None and ok and tu_:
            k_ = rng.randint(1, max(1, nb_))
            k = raids.lose_raiders(state, pkg.extra, k_, rng) if pkg.extra.get("pool") else bw.lose(raids.TU22, k_)        # stopped: 1 or both bombers shot down (the Su-24M raid rule would take 2 to 4); B1: a strike pooled over two bomber fields loses them over both
            raiders_lost = k
            lines.append(f"   {k} Tu-22M3 shot down before dropping their bombs")
            if up_ and (ln_ := blue_barcap.patrol_fight(state, rng, psq_)):
                lines.append(ln_)
        elif bw is not None and not ok and tu_:
            lines += raids.tu_hit(state, pkg.objective.target_id, bw, rng, pkg.objective.aim, nb_)
        elif bw is not None and ok:
            k = raids.lose_raiders(state, pkg.extra, (rng.randint(2, 4) if nb_ <= 4 else max(2, round(nb_ * rng.uniform(0.4, 0.7)))) if pkg.extra.get("land") else max(1, round(pkg.extra.get("bombers", 4) * rng.uniform(0.4, 0.8))), rng)          # S46: a pooled raid loses them over its wings
            raiders_lost = k
            lines.append(f"   {k} attack aircraft shot down before " + ("dropping their bombs" if pkg.extra.get("land") and not kh59_ else "launching their missiles"))
            if up_ and (ln_ := blue_barcap.patrol_fight(state, rng, psq_)):
                lines.append(ln_)
        elif bw is not None and shot_down:
            lines.append("   the bombers launched from stand-off range; our fighters shot the missiles down")
        elif bw is not None and kh59_:                  # S211: the salvo got through: every jet that launched fired its missiles
            lines += raids_hit(state, pkg.objective.target_id, None, rng, nb_, pkg.objective.aim, pkg.extra.get("raider"), kh59=True)
        elif bw is not None and (pkg.extra.get("sead")):                  # S36b: a SEAD package that was not stopped fires its Kh-31P (B2: or Kh-58U) from standoff: most of its jets launch (judgment call: 60 to 100 %), and the site takes SEAD_SITE_HIT for each. S48: a Kh-59M raid the same: the jets go home, the hit is `raids.KH59_HIT_EQUIV` per jet
            thr_ = max(2, round(nb_ * rng.uniform(0.6, 1.0)))
            lines += raids_hit(state, pkg.objective.target_id, None, rng, thr_, pkg.objective.aim, pkg.extra.get("raider"), kh59=kh59_)
        elif bw is not None and pkg.extra.get("land"):
            if nb_ <= 4:
                lines += raids_hit(state, pkg.objective.target_id, bw, rng, None, pkg.objective.aim, pkg.extra.get("raider"))
            else:                                                                  # v0.41.155: a mass raid that got through puts most of its bombers on target
                thr_ = max(2, round(nb_ * rng.uniform(0.4, 0.8)))
                raiders_lost = raids.lose_raiders(state, pkg.extra, max(1, thr_ // 3), rng)
                lines += raids_hit(state, pkg.objective.target_id, None, rng, thr_, pkg.objective.aim, pkg.extra.get("raider"))
        elif bw is not None:
            bw.lose(raids.lose_type(pkg.extra, bw), 1)                                  # B1: a bomber field that is also a normal red wing loses a Tu-22M3 (Mozdok's wing: `lose(None)` as before)
            from . import carrier_hit
            carriers = [s for s in state.squadrons.values() if state.bases[s.base_id].kind.value == "CARRIER"]
            big_ = carrier_hit.big(state, d, rng)                        # v0.41.109: Level 3, the raid nobody flew: usually a very big deal
            if big_:
                lines += big_
            elif carriers:
                sq = rng.choice(carriers); lost = rng.randint(1, 3); sq.available = max(0, sq.available - lost)
                lines.append(f"   missiles hit the fleet: {lost} aircraft lost on deck ({sq.name})")
        lost_by = {}
        if bw is not None:
            lost_by = self._escort_fight(state, pkg, lines)
        for ln in lines:
            state.note(ln.strip())
        prevented = ok or shot_down                      # for blue it is a success either way: nothing was hit
        roll = {"success": prevented}
        if shot_down:
            roll["shot_down"] = True
        odds = p
        if kh59_:
            stopped_odds = p * raids.KH59_PRELAUNCH_SHARE
            odds = stopped_odds + (1.0 - stopped_odds) * raids.KH59_SALVO_STOP
        # S234b: what red learns from this raid: blue's fighters' share of what met it and the raiders it lost
        fighter_share = 0.0
        if fighter_part + ad_part > 0:
            fighter_share = fighter_part / (fighter_part + ad_part)
        red_learn = {"share": round(fighter_share, 3), "raiders_lost": int(raiders_lost), "stopped": bool(ok)}
        return {"success": prevented, "odds": odds, "lines": lines, "objective": pkg.objective.description, "roll": roll, "lost_by": lost_by, "red_learn": red_learn}

    def _awacs_dash(self, state: CampaignState, pkg: Package) -> list:
        """S181 P3b: the MiG-31 / MiG-25PD dash at the E-3 that rides with this raid (`raids.plan_awacs_dash`), settled on its own seeded dice (campaign, turn, raid) so no other
        result moves. The E-3's guard (an HVAACAP pair or four-ship this turn) shoots some down (INTERCEPT_ESCORT_LOSS_P each, as the interceptors do against escorts); every survivor
        then gets one shot at the E-3, which is lost with AWACS_DASH_KILL_P (guarded) or AWACS_DASH_KILL_P_ALONE. Blue's own losses to the dash are not modelled (judgment call). -> log lines."""
        dash = (pkg.extra or {}).get("awacs_dash")
        if not dash:
            return []
        from . import support_assets
        rng = random.Random(f"{state.campaign_id}:{state.turn}:{pkg.objective.id}:dash")
        guards = (getattr(state, "barcap", None) or {}).get("blue_flights") or []
        guarded = False
        for flight in guards:
            if flight.get("turn") == state.turn and flight.get("kind") == "HVAACAP" and flight.get("asset") == "bl_e3":
                guarded = True
        wing = state.enemy_air_at(dash.get("wing", ""))
        n = int(dash.get("n", 0))
        lost = 0
        if guarded and wing is not None:
            lost = wing.lose(dash.get("type", ""), count_roll(rng, n, INTERCEPT_ESCORT_LOSS_P, self.d.variance))
        survivors = max(0, n - lost)
        lines = []
        if lost:
            lines.append(f"   the E-3's guard shot down {lost} of the {n} interceptors that went for it")
        kill_p = AWACS_DASH_KILL_P if guarded else AWACS_DASH_KILL_P_ALONE
        e3 = support_assets.ensure(state).get("bl_e3")
        if survivors > 0 and e3 is not None and int(e3.get("available", 0)) > 0:
            if rng.random() < 1.0 - (1.0 - kill_p) ** survivors:
                line = support_assets.lose(state, e3["label"])
                if line:
                    lines.append("   " + line.replace("shot down", "shot down by red interceptors"))
            else:
                lines.append("   red interceptors went for the E-3 and missed")
        return lines

    def _escort_fight(self, state: CampaignState, pkg: Package, lines: list) -> dict:
        """S215b: the interceptors and the raid's escorts and sweep fight each other. Nothing happens without red fighters, or with no blue flight to meet them.
        Adds its log lines to `lines`. -> {flight id: jets blue lost} (the sortie book counts them)."""
        fighters = raids.escort_members(pkg.extra) + raids.sweep_members(pkg.extra) + raid_alert_members(state, pkg)      # RAIDALERT: the sea patrols fight too
        if not fighters or not pkg.flights:
            return {}
        red_lost = 0
        for wing_id, aircraft_type, count in fighters:
            wing = state.enemy_air_at(wing_id)
            if wing is not None:
                red_lost += wing.lose(aircraft_type, count_roll(self.rng, count, INTERCEPT_ESCORT_LOSS_P, self.d.variance))
        if red_lost:
            lines.append(f"   {red_lost} escorting fighters shot down")
        lost_by = {}
        for flight in pkg.flights:
            lost = count_roll(self.rng, flight.count, INTERCEPT_BLUE_LOSS_P, self.d.variance)
            squadron = state.squadrons.get(flight.squadron_id)
            if lost and squadron is not None:
                squadron.available = max(0, squadron.available - lost)
                lost_by[flight.id] = lost
                lines.append(f"   {flight.callsign} lost {lost} aircraft")
        return lost_by

    def sead_p(self, state: CampaignState, pkg: Package) -> float:
        """Odds that this package's SEAD flights blind the site's radars."""
        t = state.assets[pkg.objective.target_id]
        garrison = sum(g.health for g in state.assets.values() if g.guards == t.id and not g.destroyed)
        site = ((1.0 + 0.8 * self.d.iads) * t.health + 0.4 * garrison) * (1.0 - ecm.SITE_CUT * ecm.package_cover(pkg))
        s_sead = sum(f.count * ROLE_WEIGHT[Role.SEAD] for f in pkg.flights if _suppressor(f, pkg))        # JSOW slingers add to the overwhelm
        if not s_sead:
            return 0.0
        return min(0.95, s_sead / (s_sead + site) + min(SEAD_LEARN_MAX, SEAD_LEARN * sead_fail(state, t.id)) + tempo.get(state, "DEAD"))

    def _resolve_dead(self, state: CampaignState, pkg: Package, force: dict | None = None) -> dict:
        """SEAD and DEAD are two different jobs. The SEAD flight blinds the radars (the site is 'suppressed', not dead). The DEAD flight
        then goes in: against a blinded site it usually destroys it; against an active one it takes losses and rarely finishes it."""
        d, rng = self.d, self.rng
        t = state.assets[pkg.objective.target_id]
        sead = [f for f in pkg.flights if _suppressor(f, pkg) and f.count > 0]
        dead = [f for f in pkg.flights if f.role == Role.STRIKE and not _suppressor(f, pkg) and f.count > 0]
        garrison = sum(g.health for g in state.assets.values() if g.guards == t.id and not g.destroyed)
        site = (1.0 + 0.8 * d.iads) * t.health + 0.4 * garrison
        s_sead = sum(f.count * ROLE_WEIGHT[Role.SEAD] for f in sead)
        p_sead = self.sead_p(state, pkg)
        if pkg.objective.aim == "DEAD" and not blinded_today(state, t.id) and not (force and force.get("blinded")):
            line = f"{pkg.objective.description}: HELD - the radars were not suppressed, so the DEAD flight did not go in"
            state.note(line)
            return {"success": False, "held": True, "odds": 0.0, "lines": [line], "objective": pkg.objective.description, "roll": {"success": False, "held": True}}
        if sead:
            verdict = ((state.raids or {}).get("sead") or {}).get(t.id) if pkg.objective.aim in SEAD_AIMS else None
            blinded = force["blinded"] if force and "blinded" in force else (bool(verdict) if verdict is not None else chance(rng, p_sead, d.variance))
            note_sead(state, t.id, blinded)
        else:
            blinded = bool(t.suppressed) or blinded_today(state, t.id)               # the DEAD stage: the SEAD package already went in
        lines = [f"{pkg.objective.description}:"]
        if sead:
            lines.append(f"   SEAD: {'radars suppressed' if blinded else 'radars still emitting'}")
        if sead and not blinded:
            t.health = max(0.05, t.health - SEAD_WEAR)      # a failed attempt still wears the site down
        if blinded and sead:
            t.suppressed = True
            t.health = max(0.05, t.health - 0.2)            # the radars and a launcher or two; the battery survives
        s_dead = sum(f.count * ROLE_WEIGHT[Role.STRIKE] for f in dead)
        air = _air_cover(state, d.iads)
        if detection.unseen(pkg):
            air *= detection.BARCAP_ONLY_AIR              # v0.41.346 (Phase 7a): as in `odds`
        defense = (site * (0.35 if blinded else 1.4)) + garrison * 0.3 + air
        p_dead = s_dead / (s_dead + defense) if s_dead else 0.0
        killed = force["killed"] if force and "killed" in force else chance(rng, p_dead, d.variance)
        if dead:
            if killed:
                before = t.health
                t.health = max(0.0, t.health - (1.0 if blinded else 0.45))
                lines.append(f"   DEAD: {t.name} {'destroyed' if t.destroyed else 'damaged, not neutralised'}")
            else:
                t.health = max(0.0, t.health - 0.05)
                lines.append("   DEAD: no effect observed")
        success = (killed if dead else blinded)
        loss_base = d.loss_rate * 2
        if pkg.objective.aim == "STANDOFF":
            loss_base = loss_base * STANDOFF_DEAD_LOSS_FACTOR      # S230: as flown in DCS
        lost_by = {}                                            # v0.41.337: losses by flight id, for Session's refit commit (refit.commit_turn)
        for f in pkg.flights:
            if f.tag:
                continue
            exposure = 1.0
            if getattr(f, "kit", "") == "JSOW" and not _suppressor(f, pkg):
                exposure = 0.6 if blinded else 1.0          # Standoff DEAD: released outside the long-range SAM's reach
            elif f.role == Role.STRIKE and not _suppressor(f, pkg):
                exposure = 0.5 if blinded else 1.8          # an unsuppressed site shoots at the DEAD flight
            elif _suppressor(f, pkg):
                exposure = 1.0 if blinded else 1.3
            # S251: the SAM / ground part of the defence only (the air fight below decides the losses to red fighters)
            sam_defense = max(0.0, defense - air)
            lp = min(0.9, loss_base * exposure * (1.0 - ecm.LOSS_CUT * ecm.package_cover(pkg)) * (sam_defense / (s_dead + s_sead + sam_defense) if (s_dead + s_sead + sam_defense) else 0.0))
            n_lost = count_roll(rng, f.count, lp, d.variance)
            if n_lost:
                sq = state.squadrons[f.squadron_id]
                sq.available = max(0, sq.available - n_lost)
                lost_by[f.id] = n_lost
                lines.append(f"   {f.callsign} lost {n_lost} aircraft")
        air_fight.apply(state, pkg, air_fight.fight(state, pkg, t.x, t.y, skills=self.skills), lines, lost_by)        # S251: the air fight (replaces the reaction pair)
        for ln in lines:
            state.note(ln.strip())
        return {"success": success, "odds": p_dead if dead else p_sead, "lines": lines, "objective": pkg.objective.description,
                "roll": {"success": success, "blinded": blinded, "killed": killed, "dead": bool(dead)}, "lost_by": lost_by}

    def _red_reaction(self, state: CampaignState, pkg: Package, lines: list, blue_lost: int) -> int:
        """Phase 6b (v0.41.344): the red pair a package's reaction draws from the hold (reserve.reaction_draw) shoots down round(RED_LOSS_PER_BLUE x the package's blue losses) of its own jets at most
        (judgment call: never more than the drawn jets). The losses come off the squadron; the survivors go to refit (commit_turn, launch = the package's start) and come off `red_air["avail0"]` with
        the losses, so Session._red_sorties does not count them again. No hold near the target: no draw, no losses. Own seeded Random (campaign, day, turn, package), so the war sim's rng stream is
        untouched and the pre-roll agrees with the real roll. -> red fighters shot down."""
        import random as _random
        from . import reserve as _res
        _refit, _clock = refit, clock
        ra = state.red_air if state.red_air is not None else {}
        if detection.unseen(pkg):                                                        # v0.41.346 (Phase 7a): red did not see it: no reaction pair
            ra["react_unseen"] = int(ra.get("react_unseen", 0)) + 1
            return 0
        draws = _res.reaction_draw(state, "red", pkg)
        if not draws:
            ra["react_nohold"] = int(ra.get("react_nohold", 0)) + 1                      # kept for the probe
            return 0
        ra["react_n"] = int(ra.get("react_n", 0)) + 1
        rng = _random.Random(f"{state.campaign_id}:{state.day}:{state.turn}:{pkg.number}:react")
        target = round(_res.RED_LOSS_PER_BLUE * blue_lost)
        down = 0
        launch = _clock.day_start_minute(state.day) + (int(pkg.start[:2]) * 60 + int(pkg.start[3:5]) if pkg.start else 0)
        for q, jets in draws:
            k = min(jets, max(0, target - down), int(q.available))
            q.available -= k
            down += k
            n_srv, _lp = _refit.commit_flight(q, launch, jets, k, _refit.fi_of(state, "red"), rng, None, _refit.SORTIE_MIN)
            a0 = ra.get("avail0")
            if ra.get("turn") == state.turn and isinstance(a0, dict) and q.id in a0:
                a0[q.id] = max(0, int(a0[q.id]) - k - n_srv)
        if down:
            lines.append(f"   {down} enemy fighters shot down")
        return down

    def resolve_abstract(self, state: CampaignState, pkg: Package, force: dict | None = None) -> dict:
        d, rng = self.d, self.rng
        if pkg.extra.get("scrub"):                       # scrubbed for weather: it never flew, so nothing happens to the target
            state.note(f"Package #{pkg.number} ({pkg.objective.description}) was scrubbed: {pkg.extra['scrub']}")
            return {"success": False, "scrubbed": True, "odds": 0.0, "lines": [f"{pkg.objective.description}: SCRUBBED - {pkg.extra['scrub']}"],
                    "objective": pkg.objective.description, "roll": {"success": False}}
        if pkg.objective.after and not follow_ready(state, pkg.objective) and not (force and force.get("blinded")):
            line = f"{pkg.objective.description}: HELD - the SAM radars were not suppressed, so the flight turned back"
            state.note(line)
            return {"success": False, "held": True, "odds": 0.0, "lines": [line], "objective": pkg.objective.description, "roll": {"success": False, "held": True}}
        if pkg.objective.type == ObjectiveType.FLEET_DEFENSE:
            return self._resolve_raid(state, pkg, force)
        from . import f117
        if f117.is_job(pkg.objective):                                                               # S104: the F-117A's own roll (f117.resolve): its EWR / SAM strike and its night runway strike
            return f117.resolve(self, state, pkg, force)
        if pkg.objective.type == ObjectiveType.COUNTER_AIR and pkg.objective.aim == "SWEEP":
            return self._resolve_sweep(state, pkg, force)
        if pkg.objective.type == ObjectiveType.DEAD and (any(f.role == Role.STRIKE and not _suppressor(f, pkg) for f in pkg.flights) or pkg.objective.aim in SEAD_AIMS):
            return self._resolve_dead(state, pkg, force)
        p, strength, defense = self.odds(state, pkg)
        success = force["success"] if force and "success" in force else chance(rng, p, d.variance)
        obj = pkg.objective
        lines = [f"{obj.description}: {'objective achieved' if success else 'no effect observed'}"]
        if obj.type != ObjectiveType.BARCAP:
            t = state.assets[obj.target_id]
            z = ground.zone_of(state, t.id) if obj.type == ObjectiveType.CAS else None
            if obj.type == ObjectiveType.CAS and not success:
                if z is not None:
                    ground.blue_losses(state, t.id, 1, 4)
                    state.note("   the friendly position was hard pressed")
                else:
                    state.note("   the friendly position was overrun; the column advances")
            if success and obj.aim == "RUNWAY":
                lines.append("   " + runways.crater(state, t.id))             # v0.41.254: an AI-flown runway strike that succeeds craters the field
            elif success:
                hit = d.base_damage * (0.5 + p)
                if is_follow_attack(obj):
                    hit = FOLLOW_ATTACK_DAMAGE            # S212 / S251 stage 4: measured
                if is_plain_supply_strike(state, obj):
                    hit = PLAIN_STRIKE_DAMAGE             # S251 stage 4: measured
                if is_sead_escort_strike(obj):
                    hit = SEAD_ESCORT_STRIKE_DAMAGE       # S251 stage 4: measured
                if is_standoff_strike(state, obj):
                    hit = STANDOFF_STRIKE_DAMAGE          # S251 stage 4: measured
                if z is not None:
                    hit = hit * ground.AIR_EFFECT
                t.health = max(0.0, t.health - hit * works.damage_factor(state, t))
                lines.append(f"   {t.name}: {strength_word(t.health)}")
                if obj.type == ObjectiveType.COUNTER_AIR:
                    w = state.enemy_air_at(t.id)
                    if w:
                        k = min(w.available, max(1, round(w.available * 0.3 * p)))
                        w.available -= k
                        lines.append(f"   {k} enemy aircraft destroyed at {t.name}")
            elif obj.aim != "RUNWAY":
                t.health = max(0.0, t.health - 0.1 * d.base_damage * works.damage_factor(state, t))
        elif success:
            w = max(state.enemy_air, key=_wing_available, default=None)
            if w and w.available:
                k = min(w.available, 1 + int(rng.random() < 0.5))
                w.available -= k
                lines.append(f"   {k} enemy fighters shot down by the patrol")
        # S251: the roll covers the SAM / ground part of the defence only; the losses to red fighters come from the air fight below
        sam_defense = max(0.0, defense - self._air_term(state, pkg))
        loss_p = d.loss_rate * 2 * (sam_defense / (strength + sam_defense) if strength + sam_defense else 0.0)
        # S230: the two kinds of strike measured in DCS lose jets as they did there
        if is_plain_supply_strike(state, obj):
            loss_p = loss_p * PLAIN_STRIKE_LOSS_FACTOR
        elif is_follow_attack(obj):
            loss_p = loss_p * FOLLOW_ATTACK_LOSS_FACTOR
        elif is_sead_escort_strike(obj):
            loss_p = loss_p * SEAD_ESCORT_STRIKE_LOSS_FACTOR       # S251 stage 4
        elif is_standoff_strike(state, obj):
            loss_p = loss_p * STANDOFF_STRIKE_LOSS_FACTOR          # S251 stage 4
        elif obj.type == ObjectiveType.CAS:
            loss_p = loss_p * CAS_LOSS_FACTOR                      # S251 stage 4
        loss_p = min(0.9, loss_p)
        lost_by = {}
        for f in pkg.flights:
            lost = count_roll(rng, f.count, loss_p, d.variance)
            if lost:
                sq = state.squadrons[f.squadron_id]
                sq.available = max(0, sq.available - lost)
                lost_by[f.id] = lost
                lines.append(f"   {f.callsign} lost {lost} aircraft")
        if obj.type != ObjectiveType.BARCAP:                       # a patrol's own kills are rolled above; the sweep and raid branches fight the fighters / bombers themselves
            # S251: the air fight as DCS showed it (who meets whom from n_def, the exchange from S249's duels); it replaces the reaction pair (Phase 6b)
            t = state.assets[obj.target_id]
            air_fight.apply(state, pkg, air_fight.fight(state, pkg, t.x, t.y, skills=self.skills), lines, lost_by)
        for ln in lines:
            state.note(ln.strip())
        return {"success": success, "odds": p, "lines": lines, "objective": obj.description, "roll": {"success": success}, "lost_by": lost_by}

    def end_day(self, state: CampaignState) -> None:
        """The overnight block. Session._tick runs it when the clock crosses midnight (v0.41.337, Phase 3), with `state.turn` already at the new day's 00:00 turn; it no longer
        moves the clock, and the refit step and the replacements run every turn there, not here."""
        d = self.d
        sams.track(state)                                           # the day each SAM site went down (it can be rebuilt later)
        for w in state.enemy_air:
            if state.assets[w.base_asset_id].destroyed:             # a cratered field cannot operate or rearm: the survivors scatter or are lost
                w.scatter(0.75)
        for ln in airwings.step(state, d, self.rng):
            state.note("Overnight: " + ln)
        from . import support_assets
        for ln in support_assets.step(state, self.rng):                  # v0.41.87: missing AWACS / tanker airframes come back
            state.note("Overnight: " + ln)
        for a in state.assets.values():
            if 0 < a.health < 1.0 and ground.zone_of(state, a.id) is None and not (ground.active(state) and a.kind in ground.SUPPLY_KINDS) and not sams.travelling(state, a.id):        # v0.41.143: a front column is a sector's strength: the ground war reinforces it, it does not repair itself
                a.health = min(1.0, a.health + (d.sam_repair if a.kind == AssetKind.SAM else d.asset_repair))
        if tempo.decay_on(state) and not (state.ground or {}).get("stand_down"):      # v0.41.164: not on a stand-down day (nothing to fly: the edge is kept); v0.41.208: only when the campaign has Tactical Edge Decay on
            tempo.decay(state)                                       # v0.41.147: the squadrons' edge fades a little each night
        # v0.41.338 (Phase 4): blinded radars no longer come back overnight: they come back SUPPRESS_TURNS turns after the SEAD (Session._tick)
        for ln in self.counterstrike(state):
            state.note("Overnight: " + ln)
        for ln in sams.red_asks(state, d, self.rng) + sams.rebuild(state, d, self.rng) + sams.relocate(state, d, self.rng) + sams.retreat(state, d, self.rng):
            state.note("Overnight: " + ln)
        for ln in raids.overnight(state, d, self.rng):               # surprise raids nobody flew: alert aircraft against the bombers
            state.note("Overnight: " + ln)
        if ground.active(state):
            for ln in ground.resolve_day(state, d, self.rng):
                state.note("Overnight: " + ln)
            ground.repair_blue(state, d)
            for ln in ground.supply_repair(state):                 # v0.41.144: both sides' supply sites mend on their own timer
                state.note("Overnight: " + ln)
            for ln in ground.rebuild_blue(state, d, self.rng):
                state.note("Overnight: " + ln)
            for ln in works.rebuild(state, self.rng):              # S111: Lutorin's works: the new losses are logged, one team rebuilds one works at a time
                state.note("Overnight: " + ln)
            for ln in ground.update_supply_win(state):             # S90: a pack's Force Index win, judged on the morning's figure (none in the Caucasus)
                state.note("Overnight: " + ln)
            for ln in ground.update_supply_loss(state):            # S213: the mirror: a pack's Force Index defeat
                state.note("Overnight: " + ln)
            for bid in state.ground.get("fallen", []):
                if bid in state.bases:
                    sams.set_field(state, state.bases[bid], 0.0)
        state.day += 1
        update_status(state)

    def counterstrike(self, state: CampaignState) -> list:
        """Our airfield air defences repair (by supply; see sams.blue_defence) destroyed sites are ordered or rebuilt (sams.blue_asks). (The old random
        overnight air strike is gone: Red raids are planned now, see raids.py.) Returns log lines."""
        return sams.blue_defence(state, self.d) + sams.blue_asks(state, self.d, self.rng) + sams.rebuild_blue_sites(state, self.d, self.rng)


def totals(state: CampaignState) -> dict:
    fa = sum(s.available + s.reserve for s in state.squadrons.values()); fz = sum(s.authorized for s in state.squadrons.values()) or 1
    ea = sum(w.available + w.reserve for w in state.enemy_air); ez = sum(w.authorized for w in state.enemy_air) or 1
    ad = [a for a in state.assets.values() if a.kind in (AssetKind.SAM, AssetKind.EWR)]
    iads = sum(a.health for a in ad) / len(ad) if ad else 0.0
    arm = [a for a in state.assets.values() if a.kind == AssetKind.ARMOR and a.variant != "GARRISON"]
    armor = sum(a.health for a in arm) / len(arm) if arm else 0.0
    c2 = [a for a in state.assets.values() if a.kind == AssetKind.C2]
    pend = ground.pending_fields(state)                         # v0.41.244: a taken field still being built does not drag blue's mean down
    fields = [b for b in state.bases.values() if b.kind.value == "AIRFIELD" and b.id not in pend]
    return {"base_defense": (sum(b.defense for b in fields) / len(fields)) if fields else 1.0, "friendly_air": fa / fz, "enemy_air": ea / ez, "iads": iads, "armor": armor,
            "c2": sum(a.health for a in c2) / len(c2) if c2 else 0.0,
            "fa": fa, "fz": fz, "ea": ea, "ez": ez}


def update_status(state: CampaignState) -> str:
    t = totals(state)
    if state.status == "ACTIVE":
        by_ground = ground.active(state) and bool(state.ground.get("victory_ids"))      # v0.41.143: victory is by ground only (jet counts no longer decide the war)
        if by_ground and ground.victory(state):
            state.status = "VICTORY"; state.note("VICTORY: the objectives are ours and the enemy has nothing left to throw at us.")
        elif works.gone(state):                                         # S111: every one of Lutorin's works destroyed (a pack with `works`): the coalition's win that is not a conquest
            state.status = "VICTORY"; state.note("VICTORY: Lutorin Works is gone and the enemy's patron has lost what he came for.")
            for ln in story.beat(state, "works_win"):
                state.note(ln)
        elif (state.ground or {}).get("supply_won"):                    # S90: a pack's Force Index win (`ground.update_supply_win`; the old air / command win below stays an alternative)
            state.status = "VICTORY"; state.note("VICTORY: the enemy's supply has collapsed and its forces cannot go on.")
        elif not by_ground and t["c2"] <= 0.05 and t["enemy_air"] < 0.15:
            state.status = "VICTORY"; state.note("VICTORY: the enemy command structure and air arm are broken.")
        elif t["friendly_air"] < 0.15:
            state.status = "DEFEAT"; state.note("DEFEAT: the coalition air component can no longer sustain operations.")
        elif ground.fallen_count(state) >= ground.defeat_bases():
            state.status = "DEFEAT"; state.note(f"DEFEAT: the front has collapsed; {ground.defeat_bases()} of our airfields are lost.")
            for ln in story.beat(state, "lose"):
                state.note(ln)
        elif (state.ground or {}).get("supply_lost"):                   # S213: a pack's Force Index defeat (`ground.update_supply_loss`)
            state.ground["pulled_out"] = True                           # the ending's text is the pull-out's, not the fallen front's
            state.status = "DEFEAT"; state.note("DEFEAT: the coalition's supply has collapsed and Washington has called the war off.")
    return state.status
