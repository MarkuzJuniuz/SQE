"""Red raids on our airfields (ground war, phase 2).

Red plans a raid the way we plan a strike: it looks for one of OUR airfields that its bombers (Su-24M; at Level 3 the Su-30, S250) can reach, preferring the ones nearest
its own fields and the least defended. Raids are drawn TURN by turn (v0.41.341, campaign rules plan Phase 5b): S37: by JET BUDGET: each turn red earns raid credit, `RAID_SHARE` of its free attack jets (half of it on a night turn, RED_RAID_NIGHT),
and builds raids while the credit lasts; a share of them are surprises (raid_surprise):

* Every raid red plans is an ordinary "<Base/Depot/Garrison/Troop> Defense: Intercept" package in the tasking order (v0.41.304: no dice, no
  hidden emergencies); a surprise one is marked "(no warning)". If you do not take it, the war simulation settles it by odds.
* Troops in contact are the planned CAS on the sector red presses hardest (`hot_sector`).

A raid is BOOKED the turn it is drawn: its raiders, SEAD / DEAD group and escorts come off the red jets still free that turn (`redair.take_ready`: ready now, less the patrols and, for fighters, the
reaction reserve), the plan is kept in `state.raids["booked"]` (the intercept package reads it, `PackageBuilder._land_raid_plan`) and the jets go to refit at the end of the turn (`Session._red_sorties`).
Everything here is seeded from the campaign and the turn, so reopening a dialog never re-rolls anything.
"""
from __future__ import annotations
import math
import random
from .models import Objective, ObjectiveType, BaseKind, Role, AssetKind
from .words import strength_word
from . import battery_parts
from . import clock, fraction, redair, runways, theatres
from .loadouts import BOMBER_TYPES

NM = 1852.0
BASE_LOSS = 0.06              # airfield defence lost per bomber that gets through
RAID_PRIORITY = 8.0
ATTACK_TYPES = ("Su_25",)      # S90 J5c: the cheap attack type(s) that lead raids on troops, garrisons and supply sites: the Caucasus value, replaced by a pack's `raid_attack_types` (`attack_types()`)


# S150: the sort keys this module uses (they were lambdas)
def _asset_id(asset):
    return asset.id


def _first_two(row):
    return row[:2]


def _first_three(row):
    return row[:3]


def _most_available_first(squadron):
    return -squadron.available


def attack_types() -> tuple:
    """S90 J5c: the red attack types that lead raids on troops, garrisons and supply sites (the Su-25's role): the active pack's `raid_attack_types`, else ATTACK_TYPES (the Caucasus)."""
    return tuple(theatres.hook("raid_attack_types", ATTACK_TYPES))


def bomber_types() -> tuple:
    """S90 J5c: the red bomber types that fly field raids and are the ONLY ones that fly the SEAD (Kh-31P) and Kh-59M raids: the active pack's `raid_bomber_types`, else loadouts.BOMBER_TYPES (the Su-24M, and at Level 3 the Su-30: S250). A type with no
    such store (the Su-17M4) must not be listed here: the pack loader refuses a type in both lists, and these jobs draw from this list only."""
    return tuple(theatres.hook("raid_bomber_types", BOMBER_TYPES))


def sead_types() -> tuple:
    """B2 (XO 2026-11-21), S167 (XO 2026-11-22: "Su24m only. Just let the su17s do the CAS and bombing work"): the red types that fly SEAD packages: the pack's bomber types only (S250: at Level 3 the Su-30, Kh-31P with no pod; the Su-24M: Kh-31P or Kh-58U, each with the L-081 pod,
    `loadouts.ARM_POD`). The Su-17M4 carried a Kh-58U but never fired it in the server runs (T3b / T3c: no ELINT pod exists for it, XO checked in the Mission Editor), so it no longer flies SEAD; it keeps its land-strike, runway, troops and CAS kits."""
    return bomber_types()


SU25_SUPPLY = True            # v0.41.359 (campaign rules plan Phase 10c): a Su-25 pair is the first pick for a raid on an uncovered supply site; the Su-24M keeps the fields (they need its SEAD group) and is the fallback
                              # when no Su-25 wing reaches (Su-25 radius 160 nm against the Su-24M's 300). The Su-25 raid goes UNESCORTED when no blue fighter squadron can reach the site's field (`plan_raid`). Judgment call.
POOL_RAIDS = True             # S46 (XO 2026-11-12, "pool two nearby wings, even if they're not fully identical, as long as they come in bigger numbers"): a supply / garrison / field / troop raid whose lead wing cannot fill the size drawn takes a second wing's jets too (`_pool_partners`), and so do the escorts (`_pool_escorts`); False = single-wing raids as before
POOL_NM = 150                 # ...the partner wing lies within this many nm of the lead wing (and in reach of the target); judgment call, measured (`.private/probes/s43`, L3 seeds 1 to 10, days 1 to 10, supply raids red >= blue: 60 nm 37%, 100 nm 39%, 150 nm 48%; the wings lie in a west cluster Gudauta / Sochi / Maykop / Krymsk and an east one Nalchik / Beslan / Minvody)
POOL_KINDS = ("supply", "garrison", "field", "sector")   # ...for these kinds of aim (a SEAD raid is pooled by its own switch, SEAD_POOL)
POOL_ESCORTS = True           # ...and the escorts are pooled the same way
ESC_POOL_NM = 300             # ...the partner escort wing lies within this many nm of the lead escort wing (judgment call, measured: the escort pool is what lifts supply raids from 24% to 40 to 50% red >= blue; 100 nm leaves most raids short of escorts because the Mozdok escort squadron is a lone wing) S195 PR 2 (XO 2026-11-25, "frag BCD"): 300 (was 200): a Su-27's reach is 400 nm x 0.85 = 340 nm (`loadouts.ENEMY_RADIUS_NM`), a MiG-29S 270 x 0.85 = 230 nm still limits by type; so the far Su-27 wings can top up the escorts and the sweep of a raid on a front field
POOL_PARTNERS = 1             # ...one partner wing for the raiders, one for the escorts (judgment call; the plan's `pool` / `esc_pool` lists leave room for more)
ESC_POOL_PARTNERS = 2         # S195 PR 2: the escorts and the sweep may take up to two partner wings (the raiders keep POOL_PARTNERS = 1: more raiders per raid than the S59b rules intend)
POOL_MAX_RAIDERS = 16         # ...a raid never flies more raiders than this (the mission builder's mass cap; DCS AI count)
TEMPO_STOP_SHARE = 0.5        # v0.41.171 (XO 2026-10-28): half of the AIR tempo is added to the chance a surprise raider is stopped (+20 points at the +40 cap; judgment call)
SEAD_JETS = {1: 4, 2: 4, 3: 8}   # B2 (XO 2026-11-21): Level 3 is 8, was 6 (JUDGMENT CALL: it restores part of the salvo the Su-34 carried before S106 removed it, 2 Kh-58U / Kh-31P a jet instead of 4; B4's balance sim checks it; the mass cap POOL_MAX_RAIDERS 16 still limits a whole raid). S36b (XO 2026-11-11): the SEAD package red sends at a blue SAM site: this many Su-24M with Kh-31P or Kh-58U (by level, B2: Syria's Su-17M4 with Kh-58U too), escorted by SEAD_ESCORT_RATIO fighters a jet; the only way red opens a covered target. S43 (XO 2026-11-11, "red is almost always outnumbered"): Level 3 only, 4 to 6 jets, judgment call (measured: SEAD raids were 58 to 74% of all raids and 19% of them had red at least equal to blue's jets; with 6 jets and 1:1 escorts 58%)
SEAD_ESCORT_RATIO = {1: 0.5, 2: 0.5, 3: 0.5}   # S43: escorts per SEAD jet (S36b: half as many, so a 4-jet HAWK package was 6 jets against blue's 10 to 12); Level 3 a fighter for every Kh-31P jet (judgment call). S66 (XO 2026-11-13): Level 2 the same 1:1 (it was 0.5) S195 (XO 2026-11-25): Levels 2 and 3 are 0.5 too: the doctrine figure for red's mass raids, one escort per two strikers (archive/red-mass-doctrine-plan.md item 2; the carrier raid flies it, bombers.ESCORT_PER_BOMBER); the fighter sweep makes up the difference (SEAD_SWEEP_*, `sweep_target`)
SEAD_SWEEP_MAX = {1: 0, 2: 16, 3: 16}   # S66 (XO 2026-11-13): the fighter sweep that flies ahead of a SEAD raid: two 4-ships when red has the jets, one 4-ship when it has four, none below that; Level 1 none. Its only job is to take the attention of blue's intercepts so the escorts are not swamped; blue's response is not changed. JUDGMENT CALL (no source says a red-style force sweeps ahead of its SEAD by name): Western COMAO practice puts the fighter sweep first, then SEAD / jammers, then the strikers (secondary source migflug.com, firmness MEDIUM; the primary USAF texts AFDD 3-01 / AFTTP 3-3 not reached), and the Soviet first wave cleared corridors with fighters ahead of the bombers (the 1972 CIA paper cia.gov/readingroom/docs/1972-10-01d.pdf could NOT be read on 2026-11-13, firmness unverified, not quoted as a source) S195: up to 16 at Levels 2 and 3 (four 4-ships): with the escorts halved the sweep takes the fighters up to what the raid flew before (`sweep_target`)
SEAD_SWEEP_MIN = 4            # ...fewer spare fighters than this and there is no sweep (the raid still flies: the sweep is never a reason not to plan one; it takes only the jets left after the escorts are booked)
SEAD_SWEEP_BASE = 8           # S195: the sweep a SEAD raid always had (two 4-ships) ...
SEAD_FIGHTERS_PER_JET = 1.0   # ... and the escorts it had before S195, one per SEAD jet; the sweep now makes up what the escorts lost: jets x (this - the level's SEAD_ESCORT_RATIO) + SEAD_SWEEP_BASE (judgment call, XO 2026-11-25: "evened out by fighter sweepers")
SEAD_RAID_AC_MAX = 40         # ...a SEAD raid (SEAD jets + escorts + sweep) never flies more aircraft than this: the sweep is cut first (judgment call: a full Patriot raid at Level 3 is 16 + 16 + 8)
SEAD_PATRIOT_PACKAGES = 3     # ...a full-strength Patriot gets three such packages in one raid, anything else one. S59b (XO 2026-11-12), judgment call: a Patriot site has 8 launchers x 4 missiles and fires about two at each ARM, so one coordinated salvo of three packages is meant to exhaust it; the HAWK fell to two packages in run 14-45-46, the Patriot did not. B2 (XO 2026-11-21): the comment was tuned for 64 Kh-31P at Level 3 from Su-34s with 4 a jet; S106 removed the Su-34, and a Su-24M or Su-17M4 carries 2 a jet (`loadouts.ARM_PER_JET`, `ARM58_PER_JET`), so three packages of 8 jets (SEAD_JETS, Level 3) are 24 jets and 48 missiles on paper, but a raid never flies more than POOL_MAX_RAIDERS 16 jets: a full Patriot is 16 jets in two packages and 32 missiles (half Kh-58U, half Kh-31P), Level 2 three packages of 4 are 12 jets and 24 missiles (Level 1 has no SEAD, `raid_arm` 0)
SEAD_PATRIOT_MIN_PACKAGES = 2  # S59b (XO 2026-11-12, "at least 2 but ideally 3 per patriot"): a full-strength Patriot raid that cannot field this many packages (after pooling a second wing) is not planned that turn, red keeps the jets (judgment call: one package, 8 Kh-31P at L2, is shot down and wastes a third of what red could send)
SEAD_POOL = True              # S59b: a SEAD raid whose lead wing is short takes a partner wing too (`_pool_partners`, bomber types only: the types that carry the Kh-31P, Su-24M); the escorts pool as other raids do (`POOL_ESCORTS`)
SEAD_OUTSIDE_IN = True        # S183 (XO 2026-11-24: "red should focus on plinking patriots one by one and not cross a patriot coverage to hit something deeper"): a SEAD raid goes only for the blue SAM sites
                              # whose attack point the fewest OTHER live Patriots reach (the outermost ones). Evidence: server run S179c-strip: the raid on Paphos, with its attack point 10 km from the
                              # Larnaca Patriot, fired nothing and lost 3 bombers to the Larnaca and Akrotiri Patriots. The switch is for comparison runs
SEAD_LAYERS = True            # S183 rule 2 (XO 2026-11-24: red may cross a Patriot's coverage only "like some wave of 5 minute stripping of layers"; "Level 3 only"): at Level 3 a SEAD raid on an outer
                              # Patriot is followed by a second wave on the Patriot behind it (the site whose attack point only that outer Patriot covers). The switch is for comparison runs
SEAD_LAYERS_MIN_LEVEL = 3     # ...Levels 1 and 2 keep rule 1 alone
SEAD_LAYER_GAP_S = 300        # ...wave 2's missiles are due this long after wave 1's land (XO's "5 minute"; judgment call, no source)
SEAD_FLANK = True             # S186 (XO 2026-11-24, option B: "flank raid at Level 3"): behind a SEAD raid on a field's Patriot, red may book ONE bomber raid on that field from another axis. In a mission a Patriot
                              # keeps the facing it took for the first raid (`MissionBuilder._patriot_faced`), so the second raid comes in on its blind side; the other defences (HAWK, AAA, Stinger, fighters) still shoot. The switch is for comparison runs
SEAD_FLANK_MIN_LEVEL = 3      # ...Levels 1 and 2 never get one (XO: Level 2 is played for fun; Level 1 already goes in under the cover)
SEAD_FLANK_OFF_DEG = 100      # ...its way in is at least this far round from the SEAD raid's (the measured Patriot arc is 44 deg either side, S179c: 100 is beyond twice the arc, judgment call)
SEAD_FLANK_WAY_IN_NM = 120     # ...the way in is checked this far out (the under-way start of a raid can lie that far: the S186 run's bombers died 30 to 60 s into the mission); another live Patriot's ring over it rules the axis out
SEAD_FLANK_GAP_S = 300        # ...it reaches its IP (the intercept station point before the bomb run) this long after the SEAD raid's missiles are due (XO 2026-11-24: "plan TOT of the red flank to be at IP 5 mins" after the ARMs kill the Patriot; the planned impact runs 18 to 42 s before the first Patriot kill in the S183 server run: 12:16 against 12:34, 17:16 against 17:53)
SEAD_FLANK_AD_SHARE = 0.5     # ...in the war sim the field's air defence counts this share against it (the Patriot cannot face both axes; the rest of the layer still fires; judgment call, no source)
SEAD_PATRIOT_WEIGHT = 2.0     # S64 (XO 2026-11-12, run 21-39-54: a raid went at a HAWK while its full-strength Patriot stood beside it): a full-strength Patriot weighs this much more than a HAWK in red's draw of a SEAD target (judgment call; a Patriot below full strength keeps weight 1). The draw only offers a full Patriot red can field (`_sead_fieldable`)
SEAD_HAWK_PACKAGES = 2          # S44 (XO 2026-11-12): a HAWK gets two packages too (a Patriot below full strength, or whatever is left of one, still one)
SEAD_SITE_HIT = 0.15          # ...and a blue SAM site loses this much health per SEAD jet that gets through (a launch of 3 jets takes 0.45 off a HAWK, 6 take 0.9 off a Patriot; judgment call, tuned with the probe `.private/probes/s36`: 0.08 never opened a field, 0.25 wiped the SAMs by day 10, 0.15 sags them and reopens fields)
KH59_RAIDS = True             # S48 (XO musing 2026-11-12, probe flown 2026-11-12): red's raids fire the Kh-59M from standoff and turn for home (`plan_raid` books it, `raid_spawns` builds it, `war._resolve_raid` resolves it). False = every raid as S46 left it. Both the plan and the spawner read this module attribute at call time
KH59_BY_LEVEL = {1: True, 2: True, 3: True}   # S209 (XO 2026-11-25: "Let them use it however it can be used", "Let level 1 have it too, for fun"): every level. Level 1 is a rule XO chose for fun, not doctrine (an insurgent force would have no crews for a TV-guided missile). A raid is a Kh-59M raid whenever a wing that carries it can field it (S208: no dice)
KH59_KINDS = ("supply", "garrison", "field", "sam")   # the kinds of aim a Kh-59M raid flies at (S209: under blue's Patriot / HAWK cover too; "field" = the missiles are aimed along the runway). Not troops in contact (S211: 12 missiles arrived in the S209 server tests and did no damage; a TV-guided missile for fixed targets) and never the carrier (the AI fires this land missile only at a fixed point, and a ship moves)
KH59_FLY_S = 340              # launch to impact (probe 2026-11-12: 335 to 355 s from 55 to 58 nm; S208 server test 334 s): a mission left earlier than this after the launch has not seen the hits
KH59_LAUNCH_NM = 50           # the Kh-59M raid's launch point, this far from the aim (the Su-24M fires before it, 51 to 62 nm; inside the 115 km, 62 nm, Wikipedia gives, low firmness). NOT farther: S211 server test (2026-11-25) with 58: the jets fired at 62 nm and every missile not shot down flew into the mountains about 50 nm short of Senaki (1,400 to 1,600 m ground), because it descends after launch. The price: a late shooter can be inside a Patriot's 54 nm ring
KH59_ALT_FT = 20000           # the altitude a Kh-59M raid flies (`raid_spawns`: a land raid without attack types), for the Patriot ring its way in is measured against
KH59_BEARING_MAX_DEG = 90     # the way in may swing this far from the wing's own bearing to avoid blue's batteries (judgment call: farther is flying round the back of the target)
# S211: the war sim's Kh-59M figures, measured in the S209 server tests (2026-11-25, 14 raids, 79 missiles; `test-runs/S209-kh59/REPORT.md`). Small sample: low firmness.
KH59_PRELAUNCH_SHARE = 0.5    # of the raids the sim's own roll would stop, only this share are stopped before they launch (DCS: 4 of 14 raids, the roll alone stops about 55 % at Level 3)
KH59_SALVO_STOP = 0.7         # a salvo that was launched is shot down whole by blue's fighters (DCS: 7 of 10 salvos lost every missile; no Patriot or HAWK ever fired at one). One roll for the raid
KH59_RUNWAY_HIT = 0.9         # each missile of a salvo that arrives hits the runway it was aimed along (DCS: 8 of 9)
KH59_HIT_EQUIV = 1.0          # ...a Kh-59M jet that launches counts as this many free-fall-bomber jets in `hit()` on a supply site or garrison (judgment call: two 320 kg precision missiles are worth about one jet's load of unguided bombs; red's gain is the missing losses and the safe launch point, not a bigger hit)
ASSET_HIT = 0.20              # health a supply site or garrison loses per aircraft that gets through
SECTOR_HIT = 4.0              # friendly sector strength lost per aircraft that gets through
GARRISON_SHIELD = 0.25        # a field's garrison takes this share off the damage its defences would suffer
RED_RAID_NIGHT = 0.5          # v0.41.341 (plan Phase 5b): a night turn draws half the raid chance of a day turn (judgment call: red's bombers and their escorts fly less at night; XO tunes it in Phase 13)
# v0.41.345 (scaled tasking, Phase C): the raid chance follows red's free attack pairs. Source: Phase A probe 2026-11-10 (free attack pairs per turn in red_air["free"]), judgment calls
# S37: the share of red's free ATTACK jets (`free_attack_jets`) a turn adds to its raid credit. L1 and L3 as tuned then and in S42 (L3: cadence follows the wings, not the credit).
# S207b: L2 0.0045 -> 0.018. S206 measured L2 red in debt 80 to 100 % of turns (0.1 to 0.8 raids a day): its only target is a blue SAM site (every other one is under cover) and the share was set for 2-jet raids.
# Judgment calls, tuned with `probes/s206/red_l2_sweep.py` (about 3 to 5 raids a day early, under 1 late; blue still wins every skip-only war).
RAID_SHARE = {1: 0.0045, 2: 0.018, 3: 0.12}
RAID_CREDIT_TURNS = 2.0                        # S37: unspent credit is kept for the next turns but never beyond this many turns' income
RAID_MAX_PER_TURN = 4                          # S37: the most raids red builds in one turn
TURNS_PER_DAY = clock.DAY_MIN // clock.TURN_MIN      # 12: the level's raid_rate (raids a day) is spread over the day's turns
# v0.41.355 (campaign rules plan Phase 10a): the Tu-22M3 LAND STRIKE (2 Tu-22M3 + 2 Mozdok Su-27 on a blue supply site; TUSTRIKE: or an open garrison). All judgment calls (no public figure), tuned on the 40-day cadence runs.
TU22 = "Tu_22M3"
TU_STRIKE_TEMPO = 1.5         # the per-turn chance is the level's land-strike cap a day x this / 12, so most days reach the cap (`bombers.LAND_STRIKES_PER_DAY`)
TU_HIT_EQUIV = 2.0            # aircraft-equivalents one Tu-22M3 that gets through puts on a supply site: it drops four racks of nine OFAB-250 (about 9 t) against a Su-24M's two or three tonnes, but the bombs beyond the first
                              # few fall on rubble (`eff` already halves them past four); two Tu-22M3 through = 4 = 80% of a site (a second strike finishes it)


def wanted_size(d, credit: float) -> int:
    """The jets a raid asks for. S208 (XO 2026-11-25: no dice): red masses a raid (`raid_wave_mult` x the typical size) when it has saved up the jets for it, that is when its raid
    credit covers the massed size; levels whose `raid_wave` is 0 never mass. Red does not hold smaller raids back to save for a big one (judgment call: S207b had only just stopped
    red sitting idle). The wing still limits what flies (`plan_raid`). Before: a massed-wave day drawn with chance `raid_wave`."""
    typical = typical_size(d)
    massed = typical * float(getattr(d, "raid_wave_mult", 1.5))
    if float(getattr(d, "raid_wave", 0.0)) > 0.0 and credit >= massed:
        return int(round(massed))
    return int(round(typical))


def eff(k: int) -> float:
    """v0.41.155: damage counts aircraft up to four in full, then half each (a big raid hurts more but the rest of the bombs fall on rubble; judgment call)."""
    return float(k) if k <= 4 else 4.0 + 0.5 * (k - 4)


def raider_wings(state, kind: str = "field", budget: bool = True, pref=None) -> list:
    """[(wing, type)] of the enemy wings that can send a raid now: a pair of that type free this turn (`redair.ready_of`: ready and not in a patrol; the serviceable jets when the turn has no plan), field not
    cratered, sorties left in the day's cap (`budget`). Bombers (Su-24M) are preferred against fields, Su-25s against troops and garrisons (and, `_reach`, supply sites: `pref`
    overrides the order)."""
    pref = pref or ((attack_types() + bomber_types()) if kind in ("garrison", "sector") else (bomber_types() + attack_types()))      # v0.41.361 (Phase 10d): the Su-34 is a bomber type like the Su-24M (a wing with both flies the Su-24M first)
    out = []
    for w in state.enemy_air:
        a = state.assets.get(w.base_asset_id)
        if a is None or a.destroyed or runways.is_closed(state, w.base_asset_id) or (budget and not redair.can(state, w.base_asset_id, 2)):
            continue
        t = next((t for t in pref if redair.ready_of(state, w, (t,)) >= 2), None)        # v0.41.53: a squadron of that type with a pair serviceable (v0.41.341: and free this turn)
        if t:
            out.append((w, t))
    return out


def aim_xy(state, aim: str, base):
    """Where the raiders are going: the airfield, a friendly supply site or garrison, or the middle of a contested sector."""
    if aim.startswith("sector:"):
        c = state.ground["centers"][int(aim.split(":")[1])]
        return float(c[0]), float(c[1])
    a = (state.blue_assets.get(aim) or (getattr(state, "blue_sams", None) or {}).get(aim)) if aim else None
    return (a.x, a.y) if a is not None else (base.x, base.y)


def aim_kind(aim: str) -> str:
    return "field" if not aim else "sector" if aim.startswith("sector:") else "garrison" if aim.startswith(("bgar_", "bfwd_")) else "sam" if aim.startswith("bsam_") else "supply"


def kh59_types() -> tuple:
    """S209: the bomber types that can carry the Kh-59M (their standoff loadout is not empty). Only these fly or pool into a Kh-59M raid, so a jet without the missile (a Su-25) never turns it into a bomb raid."""
    from .loadouts import enemy_standoff_loadout
    carriers = []
    for aircraft in bomber_types():
        if enemy_standoff_loadout(aircraft):
            carriers.append(aircraft)
    return tuple(carriers)


def kh59_reach(state, d, base, aim: str, x: float, y: float, budget: bool = True, want: int = 0):
    """S209: (distance nm, wing, type) of the wing that would fly a Kh-59M raid on this aim, or None (switch off, level, a kind it does not fly, or no wing with a carrying type in reach). Cover does not matter:
    the missiles are fired from outside it."""
    if not KH59_RAIDS or not KH59_BY_LEVEL.get(max(1, min(3, int(getattr(d, "level", 3)))), False):
        return None
    if aim_kind(aim) not in KH59_KINDS:
        return None
    if aim_kind(aim) == "field" and base is not None and runways.is_closed(state, base.id):
        return None                                               # S209: a closed runway is not worth the missiles (a second hit does not extend the repair)
    types = kh59_types()
    if not types:
        return None
    return _reach(state, aim_kind(aim), x, y, budget, only=types, want=want)


def kh59_exposure(state, aim_x: float, aim_y: float, brg: float) -> int:
    """S209: how many live blue Patriot / HAWK batteries reach a Kh-59M raid's way in on bearing `brg`: points every 10 nm from the launch point (`KH59_LAUNCH_NM`) out to `SEAD_FLANK_WAY_IN_NM`."""
    from . import samtier
    from .sams import blue_battery
    sample_points = []
    for step_nm in range(KH59_LAUNCH_NM, SEAD_FLANK_WAY_IN_NM + 1, 10):
        north = aim_x + step_nm * NM * math.cos(math.radians(brg))
        east = aim_y + step_nm * NM * math.sin(math.radians(brg))
        sample_points.append((north, east))
    sites = getattr(state, "blue_sams", None) or {}
    count = 0
    for field in state.bases.values():
        if field.kind != BaseKind.AIRFIELD:
            continue
        battery = blue_battery(field, state)
        batteries = []
        if battery.get("patriot_ln"):
            batteries.append(("pat", samtier.ring_nm("Patriot", KH59_ALT_FT)))
        if battery.get("hawk"):
            batteries.append(("hawk", HAWK_NM))
        for key, ring_nm in batteries:
            position = sites.get(f"bsam_{field.id}_{key}") or field
            for point_x, point_y in sample_points:
                if math.hypot(position.x - point_x, position.y - point_y) <= ring_nm * NM:
                    count += 1
                    break
    return count


def kh59_bearing(state, aim_x: float, aim_y: float, start_brg: float) -> float:
    """S209: the bearing a Kh-59M raid comes in on: the one with the fewest batteries over its way in (`kh59_exposure`), the one nearest `start_brg` (the wing's own bearing) among equals, within
    `KH59_BEARING_MAX_DEG` of it. When every way in is covered the least covered one is flown. The plan stores it as `brg`, which the mission builder and blue's intercept both follow."""
    offsets = [0]
    for step_deg in range(10, KH59_BEARING_MAX_DEG + 1, 10):
        offsets.append(step_deg)
        offsets.append(-step_deg)
    best_brg = start_brg % 360
    best_count = None
    for offset_deg in offsets:
        brg = (start_brg + offset_deg) % 360
        count = kh59_exposure(state, aim_x, aim_y, brg)
        if best_count is None or count < best_count:
            best_brg = brg
            best_count = count
        if best_count == 0:
            break
    return best_brg


def describe(state, base, aim: str = "") -> str:
    k = aim_kind(aim)
    if k == "field":
        return f"Intercept a raid on {base.name}"
    if k == "sector":
        return f"Intercept an air attack on friendly troops: {state.ground['names'][int(aim.split(':')[1])]}"
    if k == "sam":
        return f"Intercept an air attack on the {state.blue_sams[aim].name}"
    a = state.blue_assets[aim]
    return f"Intercept an air attack on the {a.name}" if k == "garrison" else f"Intercept a raid on the {a.name}"


def _reach(state, kind: str, x: float, y: float, budget: bool = True, only=None, fits=None, want: int = 0):
    """(distance nm, wing, type) of the nearest wing that can reach (x, y) with a raid of this kind, or None. v0.41.125: `only` restricts the aircraft type. v0.41.359 (Phase 10c, `SU25_SUPPLY`):
    a raid on a supply site is tried with the Su-25 wings first (`raider_wings` `pref`), then as before (Su-24M first)."""
    if kind == "supply" and SU25_SUPPLY and only is None and fits is None:
        r = _reach_by(state, kind, x, y, budget, attack_types(), only, fits, want)
        if r is not None:
            return r
    return _reach_by(state, kind, x, y, budget, None, only, fits, want)


def _reach_by(state, kind: str, x: float, y: float, budget: bool, pref, only, fits, want: int = 0):
    """The nearest wing in reach. S43: with `want` (the raid size the draw asked for) the nearest wing that has that many jets free; when none has, the nearest as before (the nearest wing often had only a pair
    left, so `raid_size` never bit: 11 of 12 raids on supply sites and garrisons were 2-ships)."""
    from .loadouts import ENEMY_RADIUS_NM
    best = None
    full = None
    only = (only,) if isinstance(only, str) else only                          # v0.41.361 (Phase 10d): a type or a tuple of types
    if pref is None and only:                                                  # S48: a wing's type is the first of `pref` it has a pair of: with `only` the wing's allowed type must be considered, not skipped behind another (a garrison raid tries the Su-25 first)
        pref = tuple(t for t in bomber_types() + attack_types() if t in only)
    for w, t in raider_wings(state, kind, budget, pref):
        if only and t not in only:
            continue
        if fits is not None and not fits(w, t):
            continue
        a = state.assets[w.base_asset_id]
        nm = math.hypot(a.x - x, a.y - y) / NM
        if nm <= ENEMY_RADIUS_NM[t] * 0.85:
            if best is None or nm < best[0]:
                best = (nm, w, t)
            if want > 2 and redair.ready_of(state, w, (t,)) >= want and (full is None or nm < full[0]):
                full = (nm, w, t)
    return full or best


def _tu_reach(state, x: float, y: float):
    """(distance nm, wing, type) when a bomber wing (Mozdok; B1: the nearest of the bomber fields that are up) can reach (x, y) with a Tu-22M3 land strike (radius x 0.85), else None. The wings and their fields are checked by `bombers.bomber_wings`."""
    from . import bombers
    from .loadouts import ENEMY_RADIUS_NM
    best = None
    for bw in bombers.bomber_wings(state):
        a = state.assets[bw.base_asset_id]
        nm = math.hypot(a.x - x, a.y - y) / NM
        if nm <= ENEMY_RADIUS_NM[TU22] * 0.85 and (best is None or nm < best[0]):
            best = (nm, bw, TU22)
    return best


def _nearest_field(state, x: float, y: float):
    fallen = set((state.ground or {}).get("fallen", []))
    fs = [b for b in state.bases.values() if b.kind == BaseKind.AIRFIELD and b.id not in fallen and not b.divert] or [b for b in state.bases.values() if b.kind == BaseKind.AIRFIELD]          # Phase 9a: a divert field is nobody's home
    nearest_field = None
    nearest_field_m = None
    for candidate_field in fs:
        candidate_field_m = math.hypot(candidate_field.x - x, candidate_field.y - y)
        if nearest_field_m is None or candidate_field_m < nearest_field_m:
            nearest_field = candidate_field
            nearest_field_m = candidate_field_m
    return nearest_field


def patriots_over_attack_point(state, site, wing) -> int:
    """S183: how many OTHER live blue Patriots reach the point a SEAD raid on `site` attacks from (the count of `patriot_ids_over_attack_point`)."""
    return len(patriot_ids_over_attack_point(state, site, wing))


def patriot_ids_over_attack_point(state, site, wing) -> set:
    """S183: the ids of the OTHER live blue Patriots that reach the point a SEAD raid on `site` attacks from. The attack point lies on the line from the site toward the raiding wing's field,
    the launch distance plus the IP run before it (`raid_spawns.ARM_LAUNCH_NM` + `ARM_IP_NM`). A Patriot reaches it within its ring against a high target (`samtier.ring_nm`,
    63 nm above 8 km, measured S171). A Patriot turns to face a raid in reach (S179c), so its arc gives the raid no shelter: reach alone counts. A live Patriot = the field's
    battery still has launchers (`sams.blue_battery`), the same test `covering_fields` uses."""
    from . import samtier
    from .raid_spawns import ARM_IP_NM, ARM_LAUNCH_NM
    from .sams import blue_battery
    wing_field = state.assets.get(wing.base_asset_id)
    if wing_field is None:
        return set()
    leg_x = wing_field.x - site.x
    leg_y = wing_field.y - site.y
    leg_m = math.hypot(leg_x, leg_y)
    if leg_m < 1.0:
        return set()
    out_m = (ARM_LAUNCH_NM + ARM_IP_NM) * NM
    point_x = site.x + leg_x / leg_m * out_m
    point_y = site.y + leg_y / leg_m * out_m
    reach_m = samtier.ring_nm("Patriot", 30000) * NM
    found = set()
    for base in state.bases.values():
        if base.kind != BaseKind.AIRFIELD or base.id == site.guards:
            continue
        if not blue_battery(base, state)["patriot_ln"]:
            continue
        patriot = (getattr(state, "blue_sams", None) or {}).get("bsam_%s_pat" % base.id)
        patriot_x = base.x
        patriot_y = base.y
        if patriot is not None:
            patriot_x = patriot.x
            patriot_y = patriot.y
        if math.hypot(patriot_x - point_x, patriot_y - point_y) <= reach_m:
            found.add("bsam_%s_pat" % base.id)
    return found


def candidates(state, kind: str, tu: bool = False, d_=None) -> list:
    """[(base, aim, weight)] for one kind of raid ("field" | "supply" | "garrison" | "sector"). The base is the friendly field the package is flown for. `tu` (v0.41.355, Phase 10a; "supply" and, since
    TUSTRIKE, "garrison"): the Tu-22M3 land strike's targets: the supply sites / garrisons the bomber wing reaches that no live Patriot / HAWK covers (no SEAD is built for it, as for every raid on a covered supply site). S36b: kind "sam" (with the
    level `d_`): the blue Patriot / HAWK sites a SEAD package can reach."""
    out = []
    fallen = set((state.ground or {}).get("fallen", []))
    if kind == "field":
        from .loadouts import ENEMY_RADIUS_NM
        for b in state.bases.values():
            if b.kind == BaseKind.CARRIER or not any(s.base_id == b.id and s.available > 0 for s in state.squadrons.values()) or b.id in fallen:
                continue
            r = _reach(state, "field", b.x, b.y)
            if r is None:
                continue
            out.append((b, "", max(0.15, 1.0 - r[0] / 330.0) * (0.6 + 0.8 * (1.0 - getattr(b, "defense", 0.5)))))
    elif kind in ("supply", "garrison"):
        for a in sorted(getattr(state, "blue_assets", {}).values(), key=_asset_id):
            if a.destroyed:
                continue
            if (kind == "garrison") != (a.id.startswith(("bgar_", "bfwd_"))):
                continue
            wt_ = 1.0
            if a.id.startswith("bfwd_"):                                  # v0.41.102: a forward garrison is raided where friendly troops still hold the sector, more where the pressure is
                from . import ground
                i_ = ground.sector_of(state, a.id)
                if i_ is None or ground.blue_strength(state, i_) < ground.MIN_FORCE:
                    continue
                wt_ = 0.5 + ground.info(state, i_)["pressure"]
            home = state.bases.get(a.id.split("_", 1)[1]) if a.id.split("_", 1)[1] in state.bases else _nearest_field(state, a.x, a.y)
            if home is None or home.id in fallen:
                continue
            r = _tu_reach(state, a.x, a.y) if tu else _reach(state, kind, a.x, a.y)
            if r is None or (tu and cover_field(state, a.x, a.y) is not None):
                continue
            out.append((home, a.id, max(0.15, 1.0 - r[0] / 330.0) * (0.5 + 0.5 * a.health) * (a.value / 5.0) * wt_))
    elif kind == "sam":
        sam_cover = []                  # S183: per candidate, how many other live Patriots reach its attack point
        for a in sorted((getattr(state, "blue_sams", None) or {}).values(), key=_asset_id):          # S36b: a blue Patriot or HAWK site a SEAD package can fire on (the AAA is not a target)
            if a.destroyed or a.id.rsplit("_", 1)[1] not in ("pat", "hawk"):
                continue
            if not battery_parts.can_fire(a):          # S216: a battery that cannot fire shows red no radar: not a SEAD target
                continue
            home = state.bases.get(a.guards)
            if home is None or home.id in fallen:
                continue
            r = sam_reach(state, d_, a.x, a.y)
            if r is None:
                r = kh59_reach(state, d_, home, a.id, a.x, a.y)          # S209: no SEAD package for it (Level 1, or too few jets): a Kh-59M raid can still go
            if r is None:
                continue
            out.append((home, a.id, max(0.15, 1.0 - r[0] / 330.0) * (0.5 + a.health) * (SEAD_PATRIOT_WEIGHT if _full_patriot(a) else 1.0)))
            sam_cover.append(patriots_over_attack_point(state, a, r[1]))
        if SEAD_OUTSIDE_IN and out:
            # S183: only the outermost sites: the ones whose attack point the fewest other live Patriots reach (0 where red can get at a site without crossing another)
            fewest = min(sam_cover)
            outermost = []
            for index in range(len(out)):
                if sam_cover[index] == fewest:
                    outermost.append(out[index])
            out = outermost
    elif kind == "sector":
        from . import ground
        if ground.active(state):
            for i in range(ground.n_zones(state.ground)):
                zi = ground.info(state, i)
                if not zi["contested"]:
                    continue
                c = state.ground["centers"][i]
                r = _reach(state, "sector", c[0], c[1])
                home = _nearest_field(state, c[0], c[1])
                if r is None or home is None:
                    continue
                out.append((home, f"sector:{i}", max(0.15, 1.0 - r[0] / 330.0) * (0.3 + zi["pressure"])))
    return out


def target_weights(state) -> list:
    """[(base, weight)] for our airfields a raid could go for: within reach of a raider wing, with something to bomb, nearer and softer = likelier."""
    return [(b, w) for b, _, w in candidates(state, "field")]


def _best(rng: random.Random, ws: list):
    """S207e: the highest-weighted item (the last field of each row); equal weights are broken by the seeded draw. No weighted lottery."""
    top = ws[0][-1]
    for item in ws:
        if item[-1] > top:
            top = item[-1]
    tied = []
    for item in ws:
        if item[-1] >= top - 1e-9:
            tied.append(item)
    return tied[rng.randrange(len(tied))]


def typical_size(d) -> float:
    """S207e: the raid size red asks for: the middle of the level's `raid_size` (the same mean as the old draw)."""
    low, high = d.raid_size
    return (low + high) / 2.0


def _most_ready(rng: random.Random, state, wing, types: list) -> str:
    """S207e: the escort type with the most jets free (ties: the seeded draw)."""
    rows = []
    for aircraft in types:
        rows.append((aircraft, redair.ready_of(state, wing, (aircraft,))))
    return _best(rng, rows)[0]


# S207d (XO 2026-11-25: "No more dice for decisions. Both sides makes tasks to win the war, not entertain the player."): the kind of raid follows the war's phase,
# not odds. Soviet writing puts air supremacy first: massed strikes on air defences and airfields open the air operation, and only "after defeating enemy
# aviation and winning air supremacy can the efforts of our air forces ... be directed to combined combat actions with ground forces" (Military Thought,
# CIA translation 1973, https://www.cia.gov/readingroom/docs/1973-10-12-A.pdf; CIA assessment 1972, .../1972-10-01d.pdf). Cold War sources; the order of the
# ground-support kinds (troops in contact, garrisons, supply) is a judgment call. Level 1 has no SEAD doctrine (insurgents): ground support first, airfields
# last (judgment call).
# S209: "sam" is a SEAD raid (with its Kh-59M follow-up); "sam_alone" a SAM site only a Kh-59M raid can go at (no SEAD package to be had). Airfields rank above that: a lone missile raid on a site is nearly always
# possible and would otherwise keep red off the runways altogether (measured: Level 2 field raids 0.30 a day to none; judgment call).
KINDS_WHILE_COVERED = ("sam", "field", "sam_alone", "sector", "garrison", "supply")     # blue's Patriot / HAWK stands over something red would raid: win the air first
KINDS_AFTER_COVER = ("sector", "garrison", "supply", "field")              # the air defences are down over red's targets: support the ground fight


def cover_stands(state, d) -> bool:
    """Does a live blue Patriot / HAWK (or the fleet) cover any target red would raid? Level 1's insurgents run no air-superiority campaign: False."""
    if getattr(d, "raid_arm", 0) <= 0:
        return False
    for kind in ("field", "sector", "garrison", "supply"):
        for base, aim, _weight in candidates(state, kind):
            x, y = aim_xy(state, aim, base)
            if cover_field(state, x, y) is not None:
                return True
    return False


def _raidable(state, d, kind: str, taken) -> list:
    """The candidates of one kind red could actually book now: not already booked this turn, a wing in reach with the jets, not under cover (S36b: bombers wait
    until the SAMs over a target are down; red's SEAD goes at the SAM itself, kind "sam")."""
    alone = kind == "sam_alone"
    if alone:
        kind = "sam"
    if kind == "sam":
        found = candidates(state, "sam", d_=d)
    else:
        found = candidates(state, kind)
    out = []
    missiles_only = []                    # S209: SAM sites only a Kh-59M raid can go at (no SEAD package)
    for base, aim, weight in found:
        if (base.id, aim) in taken:
            continue
        x, y = aim_xy(state, aim, base)
        standoff = kh59_reach(state, d, base, aim, x, y)
        if standoff is not None and kind != "sam":                         # S209: a Kh-59M raid goes in whatever covers the target
            out.append((base, aim, weight))
            continue
        reach = reach_for(state, aim_kind(aim), x, y, d=d)
        if reach is not None and sead_plan(state, d, base, aim, reach[1], reach[2])[0] and _sead_fieldable(state, d, base, aim, reach[1], reach[2]):
            out.append((base, aim, weight))
        elif standoff is not None:
            missiles_only.append((base, aim, weight))
    if alone:
        return missiles_only
    return out


def pick_aim(state, d, rng: random.Random, taken=frozenset()):
    """-> (base, aim) for one raid, or None. The kinds are tried in the order of the war's phase (see above); the first kind with a target red can raid gives it.
    `taken`: (base id, aim) already booked this turn."""
    order = KINDS_AFTER_COVER
    if cover_stands(state, d):
        order = KINDS_WHILE_COVERED
    elif getattr(d, "raid_arm", 0) <= 0:
        order = KINDS_AFTER_COVER + ("sam_alone",)    # S209: Level 1 (no SEAD doctrine) still has the Kh-59M: a SAM site only when nothing on the ground is left (judgment call)
    for kind in order:
        found = _raidable(state, d, kind, taken)
        if not found:
            continue
        if kind not in ("sam", "sam_alone"):
            found = shy(state, d, found)
        if kind == "field":
            found = awacs_field_first(state, d, found)
        base, aim, _weight = _best(rng, found)
        return base, aim
    return None


# S181 P3 (XO 2026-11-24: "red has to prioritize shooting the runway where the awacs come from"): at Levels 2 and 3 a raid on blue's fields goes for the E-3's
# home field first while an E-3 can still fly from it: cutting that runway grounds the AWACS (S181 P1) and blinds blue to raids the E-2C does not reach (P2).
# Soviet writing puts the enemy's air control and warning first in the air operation (see KINDS_WHILE_COVERED above); the weight is a judgment call, large
# enough to outrank every other field after `shy`.
AWACS_FIELD_WEIGHT = 10.0


def awacs_field_first(state, d, found: list) -> list:
    """The field candidates with the E-3's home field weighted AWACS_FIELD_WEIGHT times, while an E-3 airframe is in service and its runway is open. Level 1 (no SEAD doctrine): unchanged."""
    from . import runways, support_assets
    if getattr(d, "raid_arm", 0) <= 0:
        return found
    e3 = support_assets.ensure(state).get("bl_e3")
    if e3 is None or int(e3.get("available", 0)) <= 0:
        return found
    home_id = e3.get("base_id", "")
    if runways.is_closed(state, home_id):
        return found
    out = []
    for base, aim, weight in found:
        if base.id == home_id and not aim:
            weight = weight * AWACS_FIELD_WEIGHT
        out.append((base, aim, weight))
    return out


PATRIOT_NM = 40          # v0.41.20: a full-strength field's Patriot covers its own field and what lies this close to it
FLEET_NM = 78            # S168: was 70 (the measured SM-2ER launches: p90 77.5, max 78.2 nm, `barcap.FLEET_REACH_NM`). v0.41.31: ...and the carrier group's SM-2 reach (measured: CAP pairs killed 51-67 nm out; mission_builder.FLEET_RAID_AVOID_NM)
HAWK_NM = 25             # ...and a field's HAWK battery (v0.41.30: every full-strength field has one, not only yours)


def covering_fields(state, x: float, y: float) -> list:
    """v0.41.129: every airfield whose live Patriot (PATRIOT_NM) or HAWK (HAWK_NM) covers (x, y), nearest first. In Georgia the fields are about 20 nm apart, so a
    target is usually covered by its neighbours' batteries too."""
    from .sams import blue_battery
    out = []
    for b in state.bases.values():
        if b.kind != BaseKind.AIRFIELD:
            continue
        bt = blue_battery(b, state)
        dn = math.hypot(b.x - x, b.y - y) / NM
        if (bt["patriot_ln"] and dn <= PATRIOT_NM) or (bt["hawk"] and dn <= HAWK_NM):
            out.append((dn, b.id, b))
    return [b for _, _, b in sorted(out, key=_first_two)]


def cover_field(state, x: float, y: float):
    """v0.41.125: the nearest airfield whose live Patriot (PATRIOT_NM) or HAWK (HAWK_NM) covers (x, y), or None."""
    fs = covering_fields(state, x, y)
    return fs[0] if fs else None


def sead_n(d) -> int:
    return SEAD_JETS[max(1, min(3, int(getattr(d, "level", 3))))]


def sam_reach(state, d, x: float, y: float, budget: bool = True):
    """S36b (XO 2026-11-11): (distance nm, wing, type) of the nearest red wing that can send a SEAD package (`SEAD_JETS` Su-24M with Kh-31P, `SEAD_ESCORT_RATIO` fighters a jet) at the SAM site at (x, y), or None. Level 1
    (`raid_arm` 0) has no SEAD doctrine. The wing must have the package's jets free (`redair.ready_of`)."""
    if getattr(d, "raid_arm", 0) <= 0:
        return None
    def has_a_package_free(wing, aircraft_type):
        return redair.ready_of(state, wing, (aircraft_type,)) >= sead_n(d)
    return _reach(state, "sam", x, y, budget, only=sead_types(), fits=has_a_package_free)


def reach_for(state, kind: str, x: float, y: float, budget: bool = True, d=None, want: int = 0, only=None):
    """v0.41.125: like `_reach`, but a target under live Patriot / HAWK cover is not raided by bombers (S36b, XO 2026-11-11: no SEAD and DEAD groups in front of the bombers any more; red's SEAD package goes at the SAM
    site itself, `kind` "sam", and the bombers wait until the cover is down). Level 1's insurgents (`raid_banzai`) go in under the cover as before."""
    if kind == "sam":
        return sam_reach(state, d, x, y, budget)
    if cover_field(state, x, y) is None or getattr(d, "raid_banzai", False):
        return _reach(state, kind, x, y, budget, only=only, want=want)           # S48: `only` = the raider types a Kh-59M raid allows (BOMBER_TYPES)
    return None


def _full_patriot(sa) -> bool:
    """S64: True for a blue Patriot site at full strength (the one that wants `SEAD_PATRIOT_MIN_PACKAGES` packages)."""
    from .sams import BLUE_FULL_DEF
    return sa is not None and sa.id.rsplit("_", 1)[-1] == "pat" and sa.health >= BLUE_FULL_DEF


def _sead_fieldable(state, d, base, aim: str, wing, ac: str) -> bool:
    """S64: can red field the SEAD raid on `aim` at all? Always True except for a full-strength Patriot, which `_plan_sead` books only with `SEAD_PATRIOT_MIN_PACKAGES` packages of jets (the lead wing's free jets plus
    what a pooled partner wing adds, the same sum `_plan_sead` forms). Otherwise the draw would pick it, `_plan_sead` would book nothing and red would raid nothing that turn. Nothing is booked here."""
    if aim_kind(aim) != "sam" or not _full_patriot(state.blue_sams.get(aim)):
        return True
    need = sead_n(d) * SEAD_PATRIOT_MIN_PACKAGES
    have = redair.ready_of(state, wing, (ac,))
    have -= have % 2
    if have >= need:
        return True
    if not (SEAD_POOL and POOL_RAIDS):
        return False
    ax, ay = aim_xy(state, aim, base)
    return have + sum(p["n"] for p in _pool_partners(state, "sam", wing, ax, ay, need - have, only=sead_types())) >= need


def sead_plan(state, d, base, aim: str, wing, ac: str):
    """-> (ok, 0). A target under live Patriot / HAWK cover is not raided by bombers (S36b: red first sends a SEAD package at the SAM site, `plan_raid`); an uncovered target, a SAM site (the SEAD package's own aim)
    and Level 1's banzai raids are. The second item is kept for the callers' tuple (it was the size of the SEAD group, v0.41.94 to v0.41.396)."""
    if aim_kind(aim) == "sam":
        return True, 0
    x, y = aim_xy(state, aim, base)
    return (cover_field(state, x, y) is None or bool(getattr(d, "raid_banzai", False))), 0


def shy(state, d, ws: list) -> list:
    """v0.41.20: no needless banzai for red's raids. On Normal and Hard a raid's pick shies from targets under a full Patriot (Hard: also under
    your home field's HAWK); the weights drop by the level's "soft" factor. Easy's red does not care. Nothing is ruled out outright."""
    from . import redair
    doc = redair.doctrine(d)
    if doc["soft"] >= 1.0:
        return ws
    fields = [b for b in state.bases.values() if b.kind == BaseKind.AIRFIELD and getattr(b, "defense", 0.0) >= 0.6]
    from .sams import blue_battery
    hawks = [b for b in fields if blue_battery(b, state)["hawk"]] if doc["hawk"] else []
    fleets = [b for b in state.bases.values() if b.kind == BaseKind.CARRIER]     # v0.41.30: every field's HAWK, not only your home field's
    out = []
    for base, aim, w in ws:
        x, y = aim_xy(state, aim, base)
        hot = any(math.hypot(b.x - x, b.y - y) <= PATRIOT_NM * NM for b in fields)
        if any(math.hypot(h.x - x, h.y - y) <= HAWK_NM * NM for h in hawks):
            hot = True
        if any(math.hypot(c.x - x, c.y - y) <= FLEET_NM * NM for c in fleets):      # v0.41.31: the carrier group's SM-2s count too
            hot = True
        out.append((base, aim, w * (doc["soft"] if hot else 1.0)))
    return out


def raid_objective(base, aim: str = "", desc: str | None = None) -> Objective:
    return Objective("", ObjectiveType.FLEET_DEFENSE, base.id, RAID_PRIORITY, desc or f"Intercept a raid on {base.name}", aim)


def free_attack_jets(state, turn: int) -> int:
    """S37: red's free ATTACK jets this turn (every squadron whose aircraft is not a fighter: Su-24M, Su-25, Tu-22M3). Once `redair.plan_turn` has filled `red_air["free"]` for THIS turn it is that pool; for an
    unplanned turn (night with night ops off, tools) it is the ready jets of the attack squadrons of the wings that can still fly."""
    from .loadouts import red_fighter
    # S250: an attack squadron is any that does not fly fighter jobs first (`red_fighter`): the strikers-first Su-30s count here as the Su-24Ms they replaced did, the fighters-first ones do not
    ra = getattr(state, "red_air", None) or {}
    free = ra.get("free")
    if free and ra.get("turn") == turn:
        attack_ids = set()
        for w in state.enemy_air:
            for q in w.sqns:
                if not red_fighter(q):
                    attack_ids.add(q.id)
        total = 0
        for sid, n in free.items():
            if sid in attack_ids:
                total += int(n)
        return total
    n = 0
    for w in state.enemy_air:
        a = state.assets.get(w.base_asset_id)
        if a is None or a.destroyed:
            continue
        for q in w.sqns:
            if not red_fighter(q) and q.reserve <= 0:
                n += int(q.available)
    return n


def raid_income(state, d, turn: int) -> float:
    """S37 (replaces the per-turn dice `turn_rate`): the jets of raid credit red earns this turn = `RAID_SHARE` of its free attack jets, times the idle surge (v0.41.155: red raids more while your
    squadron stands down) and `RED_RAID_NIGHT` on a night turn. A worn-down red (fewer free attack jets) earns less by itself. (The massed-wave day, `wanted_size`, makes the raids themselves bigger, in `plan_raid`.)"""
    from . import ground as _gr
    lvl = max(1, min(3, int(getattr(d, "level", 1))))
    return RAID_SHARE[lvl] * free_attack_jets(state, turn) * _gr.push_factor(state, d) * (RED_RAID_NIGHT if clock.is_night_turn(turn) else 1.0)


def _credit_start(state, d, turn: int) -> tuple:
    """S37: -> (the turn's raid credit before any raid, this turn's income). Credit is carried turn to turn (`raids["credit"]`); `raids["credit_in"]` keeps the value each turn started with, so a replan of
    the turn gives the same answer."""
    r = state.raids
    inc = raid_income(state, d, turn)
    if r is None:
        return inc, inc
    cin = r.setdefault("credit_in", {})
    k = str(turn)
    if k not in cin:
        cin[k] = float(r.get("credit", 0.0))
    for old in [t for t in cin if int(t) < turn - 1]:
        del cin[old]
    return min(cin[k] + inc, RAID_CREDIT_TURNS * inc), inc


def _escort_for(state, bw, ax: float, ay: float, rnd: random.Random, alone: bool = False, want: int = 0):
    """The escort wing and type for a raid on (ax, ay): the nearest other wing with a fighter type that has a pair free and the reach (radius x 0.85), the type drawn from `rnd` -> ((wing, type) | None, jets free of that type).
    `alone`: no escort (the Su-25s on a supply site no blue patrol can reach). S43: `want` = the escorts the raid asks for: the nearest wing that has that many of one type free, else the nearest wing with a pair as before."""
    from .loadouts import ENEMY_FIGHTERS, ENEMY_RADIUS_NM
    from . import bombers
    held_ = bombers.escorts_held(state)                                             # v0.41.355 (Phase 10a): the Mozdok escort squadron escorts land raids too, unless a carrier raid is staged
    first = None
    def wing_distance_to_aim(wing):
        wing_field = state.assets[wing.base_asset_id]
        return math.hypot(wing_field.x - ax, wing_field.y - ay)
    for w in ([] if alone else sorted(state.enemy_air, key=wing_distance_to_aim)):
        a = state.assets[w.base_asset_id]
        if w is bw or a.destroyed:
            continue
        d_nm = math.hypot(a.x - ax, a.y - ay) / NM
        types = [t for t in dict.fromkeys(q.aircraft for q in w.sqns if q.role != "escort" or not held_)
                 if t in ENEMY_FIGHTERS and redair.ready_of(state, w, (t,)) >= 2 and ENEMY_RADIUS_NM.get(t, 0) * 0.85 >= d_nm]
        if types:
            if first is None:
                first = (w, types)
            big_ = [t for t in types if redair.ready_of(state, w, (t,)) >= want]
            if want > 2 and big_:
                esc = (w, _most_ready(rnd, state, w, big_))
                return esc, redair.ready_of(state, w, (esc[1],))
            if want <= 2:
                break
    if first is not None:
        esc = (first[0], _most_ready(rnd, state, first[0], first[1]))
        return esc, redair.ready_of(state, first[0], (esc[1],))
    return None, 0


def _pool_partners(state, kind: str, lead, ax: float, ay: float, need: int, taken=(), only=None) -> list:
    """S46: partner raider wings for a raid whose lead wing is `need` jets short: wings within `POOL_NM` of the lead wing that reach (ax, ay) with a pair free (`raider_wings`), the one with most jets free first, up
    to `POOL_PARTNERS`; each gives `need` or what it has free, in pairs (at least a pair, or it is left out). The partner's type may differ from the lead's (a Su-25 wing with a Su-34 wing). Nothing is booked here.
    -> [{"wing": base asset id, "raider": type, "n": jets}]."""
    from .loadouts import ENEMY_RADIUS_NM
    out = []
    la = state.assets[lead.base_asset_id]
    skip = {lead.base_asset_id, *taken}
    cands = []
    for w, t in raider_wings(state, kind, pref=(tuple(t_ for t_ in bomber_types() + attack_types() if t_ in only) or None) if only else None):          # S48: a Kh-59M raid pools bomber types only (a Su-25 cannot carry one); B2: a SEAD raid also the attack types that carry the Kh-58U (`sead_types`), the bomber types first
        if w.base_asset_id in skip or (only and t not in only):
            continue
        a = state.assets[w.base_asset_id]
        if math.hypot(a.x - la.x, a.y - la.y) / NM > POOL_NM or math.hypot(a.x - ax, a.y - ay) / NM > ENEMY_RADIUS_NM[t] * 0.85:
            continue
        cands.append((-redair.ready_of(state, w, (t,)), w.base_asset_id, w, t))
    for _neg, _id, w, t in sorted(cands, key=_first_two):
        if len(out) >= POOL_PARTNERS or need < 2:
            break
        n = min(need, -_neg)
        n -= n % 2
        if n >= 2:
            out.append({"wing": w.base_asset_id, "raider": t, "n": n})
            need -= n
    return out


def _pool_escorts(state, taken, lead_wing, ax: float, ay: float, need: int) -> list:
    """S46: partner escort wings for a raid whose lead escort wing (`lead_wing`) is `need` fighters short: other wings within `ESC_POOL_NM` of it, not one of the `taken` (raider and lead escort) wings, with a fighter type that
    has a pair free and the reach (radius x 0.85); the most jets free first, up to `ESC_POOL_PARTNERS`; any type (an Su-27 wing with a MiG-29 wing). -> [{"wing": base asset id, "type": type, "n": fighters}]."""
    from .loadouts import ENEMY_FIGHTERS, ENEMY_RADIUS_NM
    from . import bombers
    held_ = bombers.escorts_held(state)
    la = state.assets[lead_wing.base_asset_id]
    cands = []
    for w in state.enemy_air:
        a = state.assets[w.base_asset_id]
        if w.base_asset_id in taken or a.destroyed or math.hypot(a.x - la.x, a.y - la.y) / NM > ESC_POOL_NM:
            continue
        d_nm = math.hypot(a.x - ax, a.y - ay) / NM
        for t in dict.fromkeys(q.aircraft for q in w.sqns if q.role != "escort" or not held_):
            if t in ENEMY_FIGHTERS and ENEMY_RADIUS_NM.get(t, 0) * 0.85 >= d_nm and redair.ready_of(state, w, (t,)) >= 2:
                cands.append((-redair.ready_of(state, w, (t,)), w.base_asset_id, t, w))
    out, seen = [], set()
    for _neg, _id, t, w in sorted(cands, key=_first_three):
        if len(out) >= ESC_POOL_PARTNERS or need < 2:
            break
        if _id in seen:
            continue
        n = min(need, -_neg)
        n -= n % 2
        if n >= 2:
            out.append({"wing": _id, "type": t, "n": n})
            seen.add(_id)
            need -= n
    return out


def is_kh59(ex) -> bool:
    """S48: this raid plan is a Kh-59M standoff raid: the plan drew it (`plan["kh59"]`) and the switch `KH59_RAIDS` is on (a save planned with it on still flies and resolves as a plain raid once it is off)."""
    return bool(KH59_RAIDS and ex and ex.get("kh59") and ex.get("land") and not ex.get("sead"))


def raid_members(ex: dict) -> list:
    """S46: [(base asset id of the wing, type, jets)] of a raid plan's raiders, the lead wing first then the `pool` partners (a plan without `pool` is its one wing). `bombers` is the total, the lead flies what the partners do not."""
    pool = ex.get("pool") or []
    out = [(ex.get("bomber_wing", ""), ex.get("raider") or TU22, int(ex.get("bombers", 0)) - sum(int(p["n"]) for p in pool))]      # B1: the carrier raid's plan has no `raider` (it is always the Tu-22M3) and may be pooled over the bomber fields
    out += [(p["wing"], p["raider"], int(p["n"])) for p in pool]
    return [m for m in out if m[2] > 0]


def escort_members(ex: dict) -> list:
    """S46: [(base asset id, type, fighters)] of a raid plan's escorts, the lead escort wing first then the `esc_pool` partners. `escorts` is the total."""
    pool = ex.get("esc_pool") or []
    out = [(ex.get("escort_wing", ""), ex.get("escort_type"), int(ex.get("escorts", 0)) - sum(int(p["n"]) for p in pool))]
    out += [(p["wing"], p["type"], int(p["n"])) for p in pool]
    return [m for m in out if m[2] > 0 and m[0]]


def sweep_members(ex: dict) -> list:
    """S66: [(base asset id, type, fighters)] of the fighter sweep that flies ahead of a SEAD raid, the lead wing first then the `sweep_pool` partner (empty when the plan has none). The sweep is NOT part of
    `escorts`: it is its own count, `sweeps` (the total)."""
    n = int(ex.get("sweeps", 0) or 0)
    if n <= 0 or not ex.get("sweep_wing"):
        return []
    pool = ex.get("sweep_pool") or []
    out = [(ex["sweep_wing"], ex.get("sweep_type"), n - sum(int(p["n"]) for p in pool))] + [(p["wing"], p["type"], int(p["n"])) for p in pool]
    return [m for m in out if m[2] > 0]


def sweep_target(sead_jets: int, level: int) -> int:
    """S195 (XO 2026-11-25): the fighters the sweep ahead of a SEAD raid should hold. The escorts are one per two jets now (doctrine), so the sweep makes up the fighters the one-per-jet escorts used to
    add: `SEAD_SWEEP_BASE` + jets x (`SEAD_FIGHTERS_PER_JET` - the level's escort ratio), cut down to whole 4-ships. 16 jets -> 16, 12 -> 12, 8 -> 12 (Level 2's package of 4 -> 8)."""
    ratio = SEAD_ESCORT_RATIO[max(1, min(3, int(level)))]
    target = SEAD_SWEEP_BASE + int(round(sead_jets * (SEAD_FIGHTERS_PER_JET - ratio)))
    return target - target % 4


def _book_sweep(state, bw, ax: float, ay: float, key: str, level: int, room: int, target: int = 8):
    """S66: the fighters for the sweep ahead of a SEAD raid on (ax, ay), looked for AFTER the escorts are booked (it sees only the jets they left): `target` (S195: `sweep_target`, up to `SEAD_SWEEP_MAX`) if the jets
    are there, then each smaller 4-ship size down to `SEAD_SWEEP_MIN`, else None. The lead wing is `_escort_for`'s (the nearest with that many of one type free, else the nearest with a pair) and one partner wing tops
    it up (`_pool_escorts`, as the escorts do: red's free fighters lie in lots of one to three a type). `room` = the aircraft the raid may still add (`SEAD_RAID_AC_MAX`). Own random stream, so the escort draw is
    what it was. Nothing is booked here. -> (lead wing, lead type, lead n, [{"wing", "type", "n"} partners], total) | None."""
    cap = min(SEAD_SWEEP_MAX.get(level, 0), room, target)
    n = cap - cap % 4
    while n >= SEAD_SWEEP_MIN:
        sw, avail = _escort_for(state, bw, ax, ay, random.Random(key), want=n)
        if sw is not None:
            n0 = min(n, avail - avail % 2)
            part = _pool_escorts(state, {bw.base_asset_id, sw[0].base_asset_id}, sw[0], ax, ay, n - n0) if n0 < n else []
            if n0 + sum(p["n"] for p in part) >= n:
                return sw[0], sw[1], n0, part, n
        n -= 4
    return None


def lose_raiders(state, ex: dict, k: int, rng: random.Random) -> int:
    """S46: `k` raiders shot down, taken off the lead wing and the pool partners in proportion to the jets each flew (no member loses more than it flew) -> how many were removed. A plan without `pool` is
    `wing.lose(raider, k)` as before and draws nothing from `rng`."""
    if not ex.get("pool"):
        bw = state.enemy_air_at(ex.get("bomber_wing", ""))
        return bw.lose(lose_type(ex, bw), k) if bw is not None else 0
    mem = [(state.enemy_air_at(a), t, n) for a, t, n in raid_members(ex)]
    mem = [m for m in mem if m[0] is not None]
    left = [m[2] for m in mem]
    cnt = [0] * len(mem)
    for _ in range(max(0, int(k))):
        if sum(left) <= 0:
            break
        i = rng.choices(range(len(mem)), weights=left)[0]
        left[i] -= 1
        cnt[i] += 1
    return sum(m[0].lose(m[1], c) for m, c in zip(mem, cnt) if c)


def lose_type(ex: dict, wing):
    """B1: the aircraft type a raid's losses come off first: the plan's `raider`. The carrier raid has none and `wing.lose(None, k)` takes from the strongest squadron, which is the Tu-22M3 squadron of a wing made for it (Mozdok: what it
    always did); a bomber field that is also a normal red field (Syria: Damascus, Bassel Al-Assad) has other squadrons, so the loss is the Tu-22M3's."""
    if ex.get("raider") or wing is None:
        return ex.get("raider")
    return TU22 if any(q.aircraft != TU22 and q.role != "escort" for q in wing.sqns) else None


def sead_jets(state, aim: str, d=None) -> int:
    """S36b (XO 2026-11-11): the jets red sends at the blue SAM site `aim`: `SEAD_HAWK_PACKAGES` x `SEAD_JETS` for a HAWK, `SEAD_JETS` for a Patriot below full strength or whatever is left of one, `SEAD_PATRIOT_PACKAGES` x that for a full-strength Patriot."""
    from .sams import BLUE_FULL_DEF
    a = (getattr(state, "blue_sams", None) or {}).get(aim)
    kind = aim.rsplit("_", 1)[1]
    full_pat = a is not None and kind == "pat" and a.health >= BLUE_FULL_DEF
    return sead_n(d) * (SEAD_PATRIOT_PACKAGES if full_pat else SEAD_HAWK_PACKAGES if kind == "hawk" else 1)


def _plan_sead(state, d, base, aim: str, oid: str, turn: int):
    """S36b (XO 2026-11-11: red's SEAD, escorted, scaled to the SAM, no DEAD): book a SEAD raid on the blue SAM site `aim` out of the turn's free red jets. The raid's "bombers" ARE the SEAD jets (`sead_jets`: four
    Su-24M with Kh-31P (`SEAD_JETS` for a HAWK, twice that for a full-strength Patriot; a wing short of that sends `SEAD_JETS`) and they fire from standoff (the mission builder); the escorts are `SEAD_ESCORT_RATIO` fighters a jet, and a raid with
    none to send is not planned. Same plan dict as `plan_raid`, with `sead` True. None when no wing can field it."""
    ax, ay = aim_xy(state, aim, base)
    r = sam_reach(state, d, ax, ay)
    if r is None or state.blue_sams.get(aim) is None:
        return None
    bw, raider = r[1], r[2]
    rnd = random.Random(f"{state.campaign_id}:{turn}:{oid}:{base.id}:{aim}:raid")
    rdy = redair.ready_of(state, bw, (raider,))
    # S234b: what red learned from its last SEAD raids on this site (blue's fighters stopped them): more escorts, then a bigger wave and sweep
    from . import red_cover_learn
    learned_step = red_cover_learn.step(state, base.id, aim, True)
    sead_wanted = sead_jets(state, aim, d)
    if learned_step >= red_cover_learn.SEAD_WAVE_STEP:
        sead_wanted += sead_n(d)
    want = min(sead_wanted, POOL_MAX_RAIDERS)
    want -= want % 2                                                                # S59b: never more raiders than the mass cap (L3: three packages of six are 18, they fly 16)
    nb = min(want, rdy)
    nb -= nb % 2
    pool = []
    if SEAD_POOL and POOL_RAIDS and nb < want:                                       # S59b: the lead wing is short: a nearby wing that carries the Kh-31P joins it
        pool = _pool_partners(state, "sam", bw, ax, ay, want - nb, only=sead_types())
    nb_lead = nb
    nb += sum(p["n"] for p in pool)
    from .sams import BLUE_FULL_DEF
    sa_ = state.blue_sams.get(aim)
    full_ = aim.rsplit("_", 1)[1] == "pat" and sa_.health >= BLUE_FULL_DEF          # a full-strength Patriot
    if nb < (sead_n(d) * SEAD_PATRIOT_MIN_PACKAGES if full_ else sead_n(d)):
        return None                                                                  # too few: nothing is booked, red keeps the jets
    want_e = int(round(nb * SEAD_ESCORT_RATIO[max(1, min(3, int(getattr(d, "level", 3))))]))
    want_e += red_cover_learn.ESCORTS_PER_STEP * learned_step
    esc, esc_avail = _escort_for(state, bw, ax, ay, rnd, want=want_e)
    esc_even = esc_avail - esc_avail % 2
    escorts = min(want_e - want_e % 2, esc_even) if esc else 0
    esc_pool = []
    if POOL_ESCORTS and esc and escorts < want_e - want_e % 2:                       # S59b: the escort wing is short too: the next wing's fighters fly with it
        esc_pool = _pool_escorts(state, {bw.base_asset_id, esc[0].base_asset_id, *(p["wing"] for p in pool)}, esc[0], ax, ay, want_e - want_e % 2 - escorts)
    if escorts + sum(p["n"] for p in esc_pool) < 2:
        return None                                                                  # no SEAD without its escort
    ba = state.assets[bw.base_asset_id]
    brg = math.degrees(math.atan2(ba.y - ay, ba.x - ax)) % 360
    jets = [[sid, n, "raid"] for sid, n in redair.take_ready(state, bw, (raider,), nb_lead, ground=True)]
    for p in pool:
        jets += [[sid, n, "raid"] for sid, n in redair.take_ready(state, state.enemy_air_at(p["wing"]), (p["raider"],), p["n"], ground=True)]
    if escorts:
        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(state, esc[0], (esc[1],), escorts)]
    for p in esc_pool:
        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(state, state.enemy_air_at(p["wing"]), (p["type"],), p["n"])]
    redair.spend(state, bw.base_asset_id, nb_lead)
    for p in pool:
        redair.spend(state, p["wing"], p["n"])
    if escorts:
        redair.spend(state, esc[0].base_asset_id, escorts)
    for p in esc_pool:
        redair.spend(state, p["wing"], p["n"])
    escorts += sum(p["n"] for p in esc_pool)
    lvl_ = max(1, min(3, int(getattr(d, "level", 3))))
    sweep_wanted = sweep_target(nb, lvl_)
    if learned_step >= red_cover_learn.SEAD_WAVE_STEP:
        sweep_wanted += red_cover_learn.SWEEP_PER_WAVE_STEP          # S234b: a bigger sweep ahead (still within SEAD_SWEEP_MAX and SEAD_RAID_AC_MAX)
    swp = _book_sweep(state, bw, ax, ay, f"{state.campaign_id}:{turn}:{oid}:{base.id}:{aim}:sweep", lvl_, SEAD_RAID_AC_MAX - nb - escorts, sweep_wanted)          # S66: what is left after the escorts
    if swp is not None:
        sw_w, sw_t, sw_n0, sw_pool, sw_n = swp
        jets += [[sid, n, "swp"] for sid, n in redair.take_ready(state, sw_w, (sw_t,), sw_n0)]
        redair.spend(state, sw_w.base_asset_id, sw_n0)
        for p in sw_pool:
            jets += [[sid, n, "swp"] for sid, n in redair.take_ready(state, state.enemy_air_at(p["wing"]), (p["type"],), p["n"])]
            redair.spend(state, p["wing"], p["n"])
    plan = {"sead": True, "land": True, "raider": raider, "brg": round((brg + rnd.uniform(-12, 12)) % 360, 1), "bombers": nb, "bomber_wing": bw.base_asset_id, "escort_wing": esc[0].base_asset_id,
            "escort_type": esc[1], "escorts": escorts, "mass": False, "aim": aim, "dest": [ax, ay], "jets": jets}
    if pool:
        plan["pool"] = pool
    if esc_pool:
        plan["esc_pool"] = esc_pool
    if swp is not None:
        plan.update({"sweeps": sw_n, "sweep_wing": sw_w.base_asset_id, "sweep_type": sw_t})          # S66: its own count and wings, not in `escorts` (blue's reaction counts the escorts only); `sweeps` is the total, the lead flies what `sweep_pool` does not
        if sw_pool:
            plan["sweep_pool"] = sw_pool
    return plan


def plan_raid(state, d, base, aim: str, oid: str, turn: int, ignore_cover: bool = False, credit: float = 0.0, kh59_only: bool = False):
    """Book one raid out of the turn's free red jets and plan it: the wing and type that fly it, the raiders (`bombers`), the escort wing and type with the escorts, the bearing it arrives on. v0.41.341 (Phase 5b): this was done
    at build time (`PackageBuilder._land_raid_plan`) from the wings' serviceable jets, and a wing that could not reach any more by then left the package with no plan (the KeyError in `raid_spawns._raid_axis`); now the draw,
    the booking and the package agree. -> {extras of the package, "jets": [[squadron id, jets, "raid" | "esc"]]}, or None when no wing can field it (then nothing is booked and there is no raid). S36b (XO 2026-11-11):
    a target under live cover is not raided (`sead_plan`; the bombers carry no SEAD and DEAD groups any more): red's SEAD package goes at the SAM site (`_plan_sead`); Level 1 goes in under the cover."""
    if aim_kind(aim) == "sam" and not kh59_only:
        sead_booking = _plan_sead(state, d, base, aim, oid, turn)
        if sead_booking is not None:
            return sead_booking
        kh59_only = True                                          # S209: no SEAD package can be fielded: the Kh-59M raid goes at the site alone
    ax, ay = aim_xy(state, aim, base)
    rnd = random.Random(f"{state.campaign_id}:{turn}:{oid}:{base.id}:{aim}:raid")
    want = wanted_size(d, credit)                                                          # S208: massed when red has saved up the jets
    r = kh59_reach(state, d, base, aim, ax, ay, want=want)                                 # S209: a Kh-59M raid whenever a carrying wing can field it, covered target or not
    kh59 = r is not None
    if kh59_only and not kh59:
        return None
    if r is None and ignore_cover:
        r = _reach(state, aim_kind(aim), ax, ay, True, want=want)                          # S186: a flank raid goes in under cover on purpose (the cover test is skipped)
    elif r is None:
        r = reach_for(state, aim_kind(aim), ax, ay, d=d, want=want)                         # S43: the wing that can field the size drawn, the nearest otherwise
    if r is None:
        return None
    bw, raider = r[1], r[2]
    if not ignore_cover and not kh59 and not sead_plan(state, d, base, aim, bw, raider)[0]:
        return None
    ba = state.assets[bw.base_asset_id]
    rdy = redair.ready_of(state, bw, (raider,))
    nb = max(2, min(want, rdy))
    nb -= nb % 2
    if nb < 2 or rdy < nb:
        return None
    from . import blue_barcap
    pool = []
    if POOL_RAIDS and nb < want and aim_kind(aim) in POOL_KINDS:                                      # S46: the lead wing cannot fill the size drawn: a nearby wing joins it
        pool = _pool_partners(state, aim_kind(aim), bw, ax, ay, min(want, POOL_MAX_RAIDERS) - nb, only=kh59_types() if kh59 else None)
    nb_lead = nb
    nb += sum(p["n"] for p in pool)
    alone_ = (raider in attack_types() and all(p["raider"] in attack_types() for p in pool) and aim_kind(aim) == "supply" and SU25_SUPPLY                          # v0.41.359 (Phase 10c): no blue fighter squadron can reach the site's field (blue's own patrol rule, `blue_barcap._cap_squadrons`): the Su-25s go alone
              and not blue_barcap._cap_squadrons(state, base))
    want_e = 0 if alone_ else max(4 if nb >= 4 else 2, nb // 2 + (2 if nb >= 8 else 0))
    # S234b: red's last raids on this target were stopped by blue's fighters: more escorts this time
    if not alone_:
        from . import red_cover_learn
        want_e += red_cover_learn.extra_escorts(state, base.id, aim, False)
    esc, esc_avail = _escort_for(state, bw, ax, ay, rnd, alone_, want_e)
    brg = math.degrees(math.atan2(ba.y - ay, ba.x - ax)) % 360                      # they come from where they took off
    esc_even = esc_avail - esc_avail % 2
    escorts = min(want_e if want_e else max(4 if nb >= 4 else 2, nb // 2 + (2 if nb >= 8 else 0)), esc_even) if esc else 0      # v0.41.341: never more than the wing has free (the floor of four used to ignore it)
    esc_pool = []
    if POOL_ESCORTS and esc and escorts < want_e:                                                    # S46: the escort wing is short too: the next wing's fighters fly with it
        esc_pool = _pool_escorts(state, {bw.base_asset_id, esc[0].base_asset_id, *(p["wing"] for p in pool)}, esc[0], ax, ay, want_e - escorts)
    jets = [[sid, n, "raid"] for sid, n in redair.take_ready(state, bw, (raider,), nb_lead, ground=True)]
    for p in pool:
        jets += [[sid, n, "raid"] for sid, n in redair.take_ready(state, state.enemy_air_at(p["wing"]), (p["raider"],), p["n"], ground=True)]
    if esc:
        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(state, esc[0], (esc[1],), escorts)]
    for p in esc_pool:
        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(state, state.enemy_air_at(p["wing"]), (p["type"],), p["n"])]
    redair.spend(state, bw.base_asset_id, nb_lead)                                   # the day's sortie cap: the overnight raids and the abstract strikes draw on it too
    for p in pool:
        redair.spend(state, p["wing"], p["n"])
    if esc:
        redair.spend(state, esc[0].base_asset_id, escorts)
    for p in esc_pool:
        redair.spend(state, p["wing"], p["n"])
    escorts += sum(p["n"] for p in esc_pool)
    brg = (brg + rnd.uniform(-12, 12)) % 360
    if kh59 and not ignore_cover:
        brg = kh59_bearing(state, ax, ay, brg)                                        # S209: swing round blue's batteries where there is a way
    plan = {"land": True, "raider": raider, "brg": round(brg, 1), "bombers": nb,
            "bomber_wing": bw.base_asset_id, "escort_wing": esc[0].base_asset_id if esc else "", "escort_type": esc[1] if esc else "", "escorts": escorts, "mass": nb >= 8, "aim": aim, "dest": [ax, ay], "jets": jets}
    if kh59:
        plan["kh59"] = True                                                          # S48: the spawner flies it with Kh-59M, the war sim resolves it as a standoff raid
    if pool:
        plan["pool"] = pool                                                          # S46: `bombers` / `escorts` are the totals (lead + partners); the lead's own share is bombers - sum(pool n), see `raid_members`
    if esc_pool:
        plan["esc_pool"] = esc_pool
    return plan


def plan_second_layer(state, d, first_aim: str, first_oid: str, second_oid: str, turn: int):
    """S183 rule 2 (XO 2026-11-24, "Level 3 only"): the second wave of a layered SEAD raid. Wave 1 (`first_aim`, the outer Patriot rule 1 picked) is already booked. Wave 2 goes for a live Patriot
    whose attack point ONLY that outer Patriot covers (the next layer), booked out of the jets wave 1 left. -> (base, aim, plan) or None: Level below `SEAD_LAYERS_MIN_LEVEL`, wave 1 not a Patriot, no such
    deeper site, or no wing with the jets for it (then nothing is booked and the raid is wave 1 alone). The plan is the ordinary SEAD plan (`_plan_sead`) plus `layer_of` (wave 1's objective id),
    `layer_sites` (the outer Patriot: the war sim counts it live while it stands) and `layer_gap_s`. Wave 1 is not changed."""
    if not SEAD_LAYERS:
        return None
    if int(getattr(d, "level", 3)) < SEAD_LAYERS_MIN_LEVEL:
        return None
    sam_sites = getattr(state, "blue_sams", None) or {}
    first_site = sam_sites.get(first_aim)
    if first_site is None or first_aim.rsplit("_", 1)[1] != "pat":
        return None
    fallen = set((state.ground or {}).get("fallen", []))
    for site_id in sorted(sam_sites):
        site = sam_sites[site_id]
        if site_id == first_aim or site.destroyed or site_id.rsplit("_", 1)[1] != "pat":
            continue
        home = state.bases.get(site.guards)
        if home is None or home.id in fallen:
            continue
        reach = sam_reach(state, d, site.x, site.y)
        if reach is None:
            continue
        if patriot_ids_over_attack_point(state, site, reach[1]) != {first_aim}:
            continue
        plan = _plan_sead(state, d, home, site_id, second_oid, turn)
        if plan is None:
            continue
        plan["layer_of"] = first_oid
        plan["layer_sites"] = [first_aim]
        plan["layer_gap_s"] = SEAD_LAYER_GAP_S
        return home, site_id, plan
    return None


def plan_flank_raid(state, d, first_aim: str, first_plan: dict, oid: str, turn: int, first_oid: str = ""):
    """S186 (XO 2026-11-24, option B): the flank raid behind a SEAD raid. `first_aim` is the Patriot site the SEAD raid (`first_plan`) goes for; the flank raid is an ordinary bomber raid on that site's field (the runway),
    booked from the jets the SEAD raid left, whose way in is `SEAD_FLANK_OFF_DEG` (100) to 180 degrees round from the SEAD raid's: in 10 degree steps, a seeded random side tried first, the first way in that crosses no other live Patriot's ring.
    -> (base, plan) or None: switch off, Level below `SEAD_FLANK_MIN_LEVEL`, not a Patriot site, or no wing can field a bomber raid. The plan carries `flank_of` (the SEAD raid's objective id)
    and an explicit `brg`; the war sim counts the field's air defence at `SEAD_FLANK_AD_SHARE` against it. Nothing is booked when None."""
    if not SEAD_FLANK:
        return None
    if int(getattr(d, "level", 3)) < SEAD_FLANK_MIN_LEVEL:
        return None
    site = (getattr(state, "blue_sams", None) or {}).get(first_aim)
    if site is None or first_aim.rsplit("_", 1)[1] != "pat":
        return None
    base = state.bases.get(site.guards)
    if base is None or base.kind != BaseKind.AIRFIELD:
        return None
    first_brg = float(first_plan.get("brg", 0.0))
    rnd = random.Random(f"{state.campaign_id}:{turn}:{oid}:{base.id}:flank")
    first_side = 1.0
    if rnd.random() < 0.5:
        first_side = -1.0
    chosen_brg = None
    for extra_deg in range(0, 81, 10):
        for side in (first_side, -first_side):
            candidate_brg = (first_brg + side * (SEAD_FLANK_OFF_DEG + extra_deg)) % 360
            if patriots_over_way_in(state, base, candidate_brg) == 0:
                chosen_brg = candidate_brg
                break
        if chosen_brg is not None:
            break
    if chosen_brg is None:
        return None                                      # every way in at least SEAD_FLANK_OFF_DEG round crosses another live Patriot's ring: no flank raid
    plan = plan_raid(state, d, base, "", oid, turn, ignore_cover=True)
    if plan is None:
        return None
    plan["brg"] = round(chosen_brg, 1)
    plan["flank_of"] = first_aim
    if first_oid:
        plan["flank_after"] = first_oid                  # the SEAD raid's objective id: the engine starts this raid just after it, the builder times its bombs `layer_gap_s` after the SEAD missiles land
        plan["layer_gap_s"] = SEAD_FLANK_GAP_S
    return base, plan


def plan_kh59_followup(state, d, base, aim: str, first_oid: str, oid: str, turn: int):
    """S209: the Kh-59M raid behind a SEAD raid on the blue SAM site `aim`: booked from the jets the SEAD raid left, timed `SEAD_FLANK_GAP_S` after the SEAD missiles are due (`flank_after`, the S186 layer
    machinery: the builder and the engine read it). -> plan or None (no carrying wing has a pair free). Nothing is booked when None."""
    plan = plan_raid(state, d, base, aim, oid, turn, kh59_only=True)
    if plan is None:
        return None
    plan["flank_after"] = first_oid
    plan["layer_gap_s"] = SEAD_FLANK_GAP_S
    return plan


def patriots_over_way_in(state, base, brg: float) -> int:
    """S186: how many OTHER live blue Patriots reach a raid's way in to the field `base` on bearing `brg`: points every 10 nm from the field out to `SEAD_FLANK_WAY_IN_NM`, a Patriot reaching one within its ring
    against a bomber at 20,000 ft (`samtier.ring_nm`). The field's own Patriot is not counted (the flank raid goes in over it on purpose). The first flight of the S186 server run (Caucasus L3 seed 9) lost six
    bombers in the first minute to the Batumi and Kobuleti Patriots: its way in ran over them."""
    from . import samtier
    from .sams import blue_battery
    reach_m = samtier.ring_nm("Patriot", 20000) * NM
    sample_points = []
    for step_nm in range(10, SEAD_FLANK_WAY_IN_NM + 1, 10):
        sample_points.append((base.x + step_nm * NM * math.cos(math.radians(brg)), base.y + step_nm * NM * math.sin(math.radians(brg))))
    count = 0
    for other in state.bases.values():
        if other.kind != BaseKind.AIRFIELD or other.id == base.id:
            continue
        if not blue_battery(other, state)["patriot_ln"]:
            continue
        patriot = (getattr(state, "blue_sams", None) or {}).get("bsam_%s_pat" % other.id)
        patriot_x = other.x
        patriot_y = other.y
        if patriot is not None:
            patriot_x = patriot.x
            patriot_y = patriot.y
        for point_x, point_y in sample_points:
            if math.hypot(patriot_x - point_x, patriot_y - point_y) <= reach_m:
                count += 1
                break
    return count


def plan_tu_strike(state, d, base, aim: str, oid: str, turn: int):
    """v0.41.355 (Phase 10a): book a Tu-22M3 LAND STRIKE out of the turn's free red jets: `bombers.land_tu(d)` Tu-22M3 and `bombers.land_escorts(d)` Su-27 of the bomber fields' escort squadrons, on the supply site or garrison `aim`. The same
    plan dict as `plan_raid` (`land`, `raider` Tu_22M3, `jets` ...), so the package, the war sim and the builder treat it as one more land raid. The jets the carrier raid still needs today are left alone
    (`bombers.carrier_claim`). None when the wings cannot field it. B1 (XO 2026-11-21): the jets come from every bomber field that is up (the S46 pool, `pool` / `esc_pool`: the first field gives what it has, the next the rest);
    each field's day cap (`redair.can`) holds for its own share. With one bomber field it is the booking it was."""
    from . import bombers
    from .loadouts import ENEMY_FIGHTERS
    bws = bombers.bomber_wings(state)
    if not bws:
        return None
    ax, ay = aim_xy(state, aim, base)
    et = next((q.aircraft for bw in bws for q in bw.sqns if q.role == "escort" and q.aircraft in ENEMY_FIGHTERS), None)
    n_tu, n_es = bombers.land_tu(d), bombers.land_escorts(d)
    if et is None:
        return None
    c_tu, c_es = bombers.carrier_claim(state, d, turn)
    if sum(redair.ready_of(state, bw, (TU22,)) for bw in bws) - c_tu < n_tu or sum(redair.ready_of(state, bw, (et,)) for bw in bws) - c_es < n_es:
        return None
    room = {bw.base_asset_id: redair.budget(state, bw.base_asset_id) - redair.used(state, bw.base_asset_id) for bw in bws}          # the day's sorties each field has left
    tu_ = bombers._fill([(bw, min(redair.ready_of(state, bw, (TU22,)), room[bw.base_asset_id])) for bw in bws], n_tu)
    if sum(k for _w, k in tu_) < n_tu:
        return None
    for w, k in tu_:
        room[w.base_asset_id] -= k
    es_ = bombers._fill([(bw, min(redair.ready_of(state, bw, (et,)), room[bw.base_asset_id])) for bw in bws], n_es)
    if sum(k for _w, k in es_) < n_es:
        return None
    rnd = random.Random(f"{state.campaign_id}:{turn}:{oid}:{base.id}:{aim}:tu")
    lead, lead_es = tu_[0][0], es_[0][0]
    ba = state.assets[lead.base_asset_id]
    brg = math.degrees(math.atan2(ba.y - ay, ba.x - ax)) % 360
    jets = []
    for w, k in tu_:
        jets += [[sid, n, "raid"] for sid, n in redair.take_ready(state, w, (TU22,), k)]
        redair.spend(state, w.base_asset_id, k)
    for w, k in es_:
        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(state, w, (et,), k)]
        redair.spend(state, w.base_asset_id, k)
    plan = {"land": True, "raider": TU22, "brg": round((brg + rnd.uniform(-12, 12)) % 360, 1), "bombers": n_tu,
            "bomber_wing": lead.base_asset_id, "escort_wing": lead_es.base_asset_id, "escort_type": et, "escorts": n_es, "mass": False, "aim": aim, "dest": [ax, ay], "jets": jets, "tu_strike": True}
    if len(tu_) > 1:
        plan["pool"] = [{"wing": w.base_asset_id, "raider": TU22, "n": k} for w, k in tu_[1:]]
    if len(es_) > 1:
        plan["esc_pool"] = [{"wing": w.base_asset_id, "type": et, "n": k} for w, k in es_[1:]]
    return plan


def tu_strike(state, d, rng: random.Random, turn: int):
    """v0.41.355 (Phase 10a, cadence (c)): this turn's Tu-22M3 land strike, drawn BEFORE the ordinary raids so it takes its jets first. -> (objective, booking) or None. Never when the wing never raids
    (`bomber_policy` "none"), when today's cap (`bombers.land_cap`) is reached, or when no supply site or garrison that no live battery covers lies within reach (TUSTRIKE: garrisons too). Each turn accrues `TU_STRIKE_TEMPO` x the cap / 12
    of a strike (half of it at night, `RED_RAID_NIGHT`, S207e: carried, not rolled). The strike is counted in `raids["tu_land"]` (turn -> 1)."""
    from . import bombers
    cap = bombers.land_cap(d)
    p = cap * TU_STRIKE_TEMPO / TURNS_PER_DAY * (RED_RAID_NIGHT if clock.is_night_turn(turn) else 1.0)
    hit_ = fraction.whole_units(state, "red_tu", turn, p) >= 1  # S207e: the strikes a day come round by the carried fraction, not by chance
    pick_ = random.Random(f"{state.campaign_id}:{turn}:tu-aim")
    if cap <= 0 or not hit_ or bombers.land_done(state, turn) >= cap:
        return None
    # TUSTRIKE (XO 2026-12-05: "Add open garrisons"): the open garrisons and forward positions are targets too, beside the open supply sites. Both weights come from the same
    # formula and asset value (5, the forward depot 6), so one list is fair; a forward garrison is weighed by the pressure on its sector as in the ordinary raids (judgment call)
    ws = candidates(state, "supply", tu=True)
    garrisons = candidates(state, "garrison", tu=True)
    for row in garrisons:
        ws.append(row)
    # TUSTRIKE section 2: a strike that came round but cannot fly this turn (no open target, or the jets are not free) waits for the next turn instead of being lost
    # (v0.41.787 probe `tu_use.py`: 2,543 of the 2,715 strikes that came round in 60 wars were lost this way, 167 flew). The day's cap is not touched: what passes it is meant to drop.
    if not ws:
        fraction.keep_one(state, "red_tu", turn)
        return None
    base, aim, _ = _best(pick_, ws)
    o = raid_objective(base, aim, describe(state, base, aim))
    o.id = f"obj-t{turn}-t1"
    bk = plan_tu_strike(state, d, base, aim, o.id, turn)
    if bk is None:
        fraction.keep_one(state, "red_tu", turn)
        return None
    if state.raids is not None:
        state.raids.setdefault("tu_land", {})[str(turn)] = 1
    return o, bk


def raid_cost(plan: dict, d) -> int:
    """What a booked raid takes off red's raid credit: its bombers; at Level 2 a SEAD raid only ONE package of jets (S207b: a SEAD raid books 8 to 12 jets and
    left red in debt for days, so it never got blue's SAMs down and its bombers never flew). Level 3 pays in full: its raids moved by up to a third per phase
    when it did not (measured), and its limit is blue's SAM cover, not credit."""
    if plan.get("sead") and int(getattr(d, "level", 2)) == 2:
        return min(plan["bombers"], sead_n(d))
    return plan["bombers"]


def turn_raids(state, d, rng: random.Random, turn: int, planned: bool = True) -> tuple:
    """-> (objectives of the raids red plans THIS turn; number of unwarned raids that could not be built, settled overnight). S37: by JET BUDGET, not by dice: the turn earns raid credit (`raid_income`,
    `RAID_SHARE` of red's free attack jets) and red builds raids (`pick_aim`, `plan_raid`) while the credit is above zero, at most `RAID_MAX_PER_TURN`; each raid costs the jets it books (the raiders, or the SEAD jets of a SAM raid)
    and the rest is carried to the next turn (`raids["credit"]`). It stops when there is no aim left, or after three aims no wing could field. The same seed gives the same answer. Each raid is booked as it is planned and its plan
    is kept in `state.raids["booked"]`. Ids are obj-t<turn>-r<n>, and obj-t<turn>-s<n> for an unwarned one (`Session.plan_turn` reads "-s<n>" as "no warning"). A raid no wing can field is a surprise with the
    level's `raid_surprise` chance (settled overnight). On top, outside RAID_MAX_PER_TURN: the Tu-22M3 land strike, the Kh-59M, second-layer and flank raids behind a warned SEAD raid, and the AWACS dash. `planned` False (a night turn with night ops off: nothing is planned in it and nothing is booked): the credit buys surprises at the level's mean raid size,
    settled overnight."""
    # TUSTRIKE (XO 2026-12-05: "no more quiet days"): red raids on the warning day before a carrier raid too (v0.41.109 to .787 returned nothing that day)
    credit, _inc = _credit_start(state, d, turn)
    warned, surprise = [], 0
    booked = state.raids.setdefault("booked", {}) if state.raids is not None else {}
    if state.raids is not None:
        state.raids.setdefault("tu_land", {}).pop(str(turn), None)      # v0.41.355: this turn's land strike is drawn again (a replan of the turn)
    if planned:
        tu_ = tu_strike(state, d, random.Random(f"{state.campaign_id}:{turn}:tu"), turn)       # v0.41.355 (Phase 10a): the Tu-22M3 land strike first, before the ordinary raids take the jets
        if tu_ is not None:
            booked[tu_[0].id] = tu_[1]
            warned.append(tu_[0])
    mean_jets = max(2.0, sum(d.raid_size) / 2.0)
    n_made, misses = 0, 0
    refused = set()                                       # targets no wing could field this turn
    while credit > 0 and n_made < RAID_MAX_PER_TURN and misses < 3:
        unwarned = rng.random() < d.raid_surprise
        if not planned:
            surprise += 1
            n_made += 1
            credit -= mean_jets
            continue
        booked_aims = set()
        for objective_ in warned:
            booked_aims.add((objective_.target_id, objective_.aim))
        pa = pick_aim(state, d, rng, booked_aims | refused)
        if pa is None:
            break                                            # nothing red can raid: no raid, nothing to settle overnight
        base, aim = pa
        o = raid_objective(base, aim, describe(state, base, aim))
        # v0.41.304 (XO 2026-11-05: "no more hidden ones"): an unwarned raid is listed like the others (id ...-s<n>, the package reads "no warning"); it used to be only a count settled overnight
        o.id = f"obj-t{turn}-{'s' if unwarned else 'r'}{len(warned) + 1}"
        bk = plan_raid(state, d, base, aim, o.id, turn, credit=credit)
        if bk is None:
            if unwarned:
                surprise += 1                                # no wing can field it: it still happens, settled overnight as before
            refused.add((base.id, aim))                       # S207d: the next target in line, not the same one again (three tries)
            misses += 1
            continue
        booked[o.id] = bk
        warned.append(o)
        n_made += 1
        credit -= raid_cost(bk, d)
        if bk.get("sead") and not unwarned and state.raids is not None:
            # S209: the Kh-59M raid on the same site behind the SEAD raid, before the layer and the flank raid take the bombers. At Level 2 its jets are not charged to the credit (judgment call: it is part of the one
            # SEAD operation, and the Level 2 credit rule, `raid_cost`, already charges a single package)
            follow_oid = f"obj-t{turn}-r{len(warned) + 1}"
            follow_plan = plan_kh59_followup(state, d, base, aim, o.id, follow_oid, turn)
            if follow_plan is not None:
                follow_obj = raid_objective(base, aim, describe(state, base, aim))
                follow_obj.id = follow_oid
                booked[follow_obj.id] = follow_plan
                warned.append(follow_obj)
                if int(getattr(d, "level", 2)) != 2:
                    credit -= follow_plan["bombers"]
            # S183 rule 2: at Level 3 the raid strips a second layer: wave 2 is its own booked raid, planned from the jets wave 1 left (it does not count against RAID_MAX_PER_TURN)
            second_oid = f"obj-t{turn}-r{len(warned) + 1}"
            layer = plan_second_layer(state, d, aim, o.id, second_oid, turn)
            if layer is not None:
                layer_base, layer_aim, layer_plan = layer
                layer_obj = raid_objective(layer_base, layer_aim, describe(state, layer_base, layer_aim))
                layer_obj.id = second_oid
                booked[layer_obj.id] = layer_plan
                warned.append(layer_obj)
                credit -= layer_plan["bombers"]
            # S186 option B: the flank bomber raid behind the SEAD raid (Level 3, a field's Patriot)
            flank_oid = f"obj-t{turn}-r{len(warned) + 1}"
            flank = plan_flank_raid(state, d, aim, bk, flank_oid, turn, o.id)
            if flank is not None:
                flank_base, flank_plan = flank
                flank_obj = raid_objective(flank_base, "", describe(state, flank_base, ""))
                flank_obj.id = flank_oid
                booked[flank_obj.id] = flank_plan
                warned.append(flank_obj)
                credit -= flank_plan["bombers"]
    if planned:
        plan_awacs_dash(state, d, turn, warned, booked)
    if state.raids is not None:
        state.raids["credit"] = credit
    return warned, surprise


# S181 P3b (XO 2026-11-24, red goes after blue's AWACS; Crew Chief's option 1 under XO's autonomy 2026-11-27): ahead of a big raid, at Levels 2 and 3, a pair (L2) or a four-ship (L3) of
# MiG-31s / MiG-25PDs dashes high and fast at the E-3 on orbit, fires its long-range missiles (R-33 / R-40) and turns home. Soviet planning of the 1980s had MiG-25 / MiG-31 dashes against AWACS
# (ausairpower.net "Counter ISR Programs"; secondary, firmness low to medium). At most one a day; it rides with the biggest raid of the turn (its intercept mission), so no new kind of job.
AWACS_DASH_TYPES = ("MiG_31", "MiG_25PD", "Su_27", "Su_30")    # in this order: the first type a wing can field flies (the Caucasus Level 3 roster has no MiG-31: its Su-27s go, as the Su-27 sweeps at high-value air assets of the plan doc)
AWACS_DASH_JETS = {2: 2, 3: 4}           # judgment call (plan doc `s181-red-awacs-shot-plan.md`)
AWACS_DASH_MIN_BOMBERS = 4               # the SEAD raid it rides with must have at least this many bombers (a big raid; judgment call)
AWACS_DASH_SEAD_NM = 150                 # ...and its target must be this close to the E-3's station: the blue fighters drawn to that fight are the ones on the AWACS's side (judgment call, XO 2026-11-27)
AWACS_DASH_MIN_JETS = 2                  # a pair at least; fewer free than AWACS_DASH_JETS: it flies with what is free
# XO 2026-11-27: red dashes only when it thinks it can get through: the line from its field to the launch point must be clear of blue's long-range SAMs.
# Server runs 2026-11-27 (`test-runs/S181e/REPORT.md`): every dash whose line crossed them died before its launch point (6 of 10 jets to SM-2ER and Patriots, 0 shots at the E-3).
AWACS_DASH_LAUNCH_NM = 60                # the launch point, this far from the E-3's station toward the field (the same figure as `raid_spawns.AWACS_DASH_LAUNCH_NM`)
AWACS_DASH_ALT_FT = 40000                # the height it flies (the Patriot ring is read at this height: 63 nm)
AWACS_DASH_SHIP_SAM_NM = 70              # the carrier group's SM-2ER reach against it (measured 2026-11-27: Ticonderoga / Arleigh Burke shots at 122 to 130 km)
AWACS_DASH_SAMPLE_NM = 10                # the line is tested at a point every this many nm
# ...out to where the type can fire at the E-3 (the line is tested from the field to this far from the station). MiG-31 R-33 and MiG-25PD R-40: from memory (public data sheets), firmness low;
# Su-27 R-27ER: measured (server run 2026-11-27: first shot at the E-3 at 36 km). Round 4 of that run: a Su-27 pair whose launch point was clear died to the Tbilisi Patriots closing in.
AWACS_DASH_SHOT_NM = {"MiG_31": 60, "MiG_25PD": 25, "Su_27": 20, "Su_30": 17}      # S241: the Su-30's R-77 at 20,000 ft, 16.9 nm (S236c duels; it dashes in the Caucasus Level 3 roster, which is all Su-30)


def dash_way_defended(state, field_x: float, field_y: float, launch_x: float, launch_y: float) -> bool:
    """Does a live blue Patriot (its ring at AWACS_DASH_ALT_FT) or the carrier group (AWACS_DASH_SHIP_SAM_NM) reach the straight line from the field to the launch point?"""
    from . import fleet, samtier
    from .sams import blue_battery
    length_nm = math.hypot(launch_x - field_x, launch_y - field_y) / NM
    steps = max(1, int(length_nm // AWACS_DASH_SAMPLE_NM))
    sample_points = []
    for step in range(steps + 1):
        share = step / steps
        sample_points.append((field_x + (launch_x - field_x) * share, field_y + (launch_y - field_y) * share))
    # the Patriots at blue's fields (the site itself when it has moved, else the field)
    patriot_reach_m = samtier.ring_nm("Patriot", AWACS_DASH_ALT_FT) * NM
    for base in state.bases.values():
        if base.kind != BaseKind.AIRFIELD:
            continue
        if not blue_battery(base, state)["patriot_ln"]:
            continue
        patriot = (getattr(state, "blue_sams", None) or {}).get("bsam_%s_pat" % base.id)
        patriot_x = base.x
        patriot_y = base.y
        if patriot is not None:
            patriot_x = patriot.x
            patriot_y = patriot.y
        for point_x, point_y in sample_points:
            if math.hypot(patriot_x - point_x, patriot_y - point_y) <= patriot_reach_m:
                return True
    # the carrier group, while it is afloat
    boat = fleet.carrier(state)
    if boat is not None:
        for point_x, point_y in sample_points:
            if math.hypot(boat.x - point_x, boat.y - point_y) <= AWACS_DASH_SHIP_SAM_NM * NM:
                return True
    return False


def dash_launch_point(station: tuple, field_x: float, field_y: float, out_nm: float = AWACS_DASH_LAUNCH_NM) -> tuple:
    """The point `out_nm` from the E-3's station on the line toward the field (the default: the dash's launch point)."""
    distance = math.hypot(field_x - station[0], field_y - station[1])
    if distance <= 0:
        return (station[0], station[1])
    share = min(1.0, out_nm * NM / distance)
    return (station[0] + (field_x - station[0]) * share, station[1] + (field_y - station[1]) * share)


def plan_awacs_dash(state, d, turn: int, warned: list, booked: dict) -> None:
    """Attach the AWACS dash to the biggest raid booked this turn: when an E-3 is on orbit, the level has a dash, none flew today and a wing has the jets in reach of the E-3's station.
    Books the jets off the wing like any raid (`redair.take_ready`, `spend`) and adds plan["awacs_dash"] = {wing, type, n, station}. No dice: it follows from the state."""
    from . import detection, redair, threatmap
    from .loadouts import ENEMY_RADIUS_NM
    n_wanted = AWACS_DASH_JETS.get(int(getattr(d, "level", 1)), 0)
    if n_wanted <= 0 or state.raids is None:
        return
    if int(state.raids.get("dash_day", -1)) == state.day:
        return
    from . import support_assets
    support_assets.plan(state, turn)                     # this turn's AWACS windows (the planner plans them right after the raids; planning a turn twice replaces its windows)
    if not detection._on_orbit(state, "bl_e3", turn):
        return
    station = threatmap.awacs_station(state)
    if station is None:
        return
    # XO 2026-11-27: it goes with a big SEAD raid near the AWACS, while blue's fighters are busy there; the biggest such raid this turn
    biggest = None
    for objective in warned:
        plan = booked.get(objective.id) or {}
        if not plan.get("sead"):
            continue
        if int(plan.get("bombers", 0)) < AWACS_DASH_MIN_BOMBERS:
            continue
        dest = plan.get("dest")
        if not dest:
            continue
        if math.hypot(float(dest[0]) - station[0], float(dest[1]) - station[1]) / NM > AWACS_DASH_SEAD_NM:
            continue
        if biggest is None or int(plan["bombers"]) > int(booked[biggest.id]["bombers"]):
            biggest = objective
    if biggest is None:
        return
    best = None
    for aircraft in AWACS_DASH_TYPES:
        for wing in state.enemy_air:
            field = state.assets.get(wing.base_asset_id)
            if field is None or field.destroyed or runways.is_closed(state, wing.base_asset_id, turn):
                continue
            ready = redair.ready_of(state, wing, (aircraft,))
            reach_nm = ENEMY_RADIUS_NM.get(aircraft, 0)
            distance_nm = math.hypot(station[0] - field.x, station[1] - field.y) / NM
            if ready < AWACS_DASH_MIN_JETS or distance_nm > reach_nm:
                continue
            # red goes only where it thinks it can get through (XO 2026-11-27): no blue Patriot or carrier SAM over its way in
            shot_nm = AWACS_DASH_SHOT_NM.get(aircraft, 20)
            shot_x, shot_y = dash_launch_point(station, field.x, field.y, shot_nm)
            if dash_way_defended(state, field.x, field.y, shot_x, shot_y):
                continue
            if best is None or ready > best[0]:
                best = (ready, wing, aircraft)
        if best is not None:
            break                                          # the first type in the list that a wing can field
    if best is None:
        return
    ready, wing, aircraft = best
    n_wanted = min(n_wanted, ready - ready % 2)             # a pair at least; what the wing has free, in pairs
    taken = redair.take_ready(state, wing, (aircraft,), n_wanted)
    plan = booked[biggest.id]
    for sid, n in taken:
        plan.setdefault("jets", []).append([sid, n, "dash"])
    redair.spend(state, wing.base_asset_id, n_wanted)
    plan["awacs_dash"] = {"wing": wing.base_asset_id, "type": aircraft, "n": n_wanted, "station": [round(station[0]), round(station[1])]}
    state.raids["dash_day"] = state.day


def hit(state, base_id: str, wing, rng: random.Random, through: int | None = None, aim: str = "", ac: str | None = None, kh59: bool = False, defences: bool = True) -> list:
    """Bombs fall on one of our airfields, a supply site, a garrison or on friendly troops. In an unflown raid the raiders lose a jet to the defences. Log lines. S48: `kh59` = the jets fired Kh-59M from standoff: each counts `KH59_HIT_EQUIV` bomber jets on a supply site or garrison.
    S215a: `defences` False = a flown raid on a field whose air-defence units were in the mission: their losses are read from the mission, only the parked jets are taken here."""
    b = state.bases[base_id]
    k = through if through is not None else rng.randint(1, 3)
    if kh59 and aim_kind(aim) == "field":
        return kh59_runway_hit(state, b, k, ac, rng)
    ke = eff(k * KH59_HIT_EQUIV if (kh59 and aim_kind(aim) in KH59_KINDS) else k)
    from .sams import covering_ad
    ad = covering_ad(state, *aim_xy(state, aim, b))
    # v0.41.30: a full Patriot + HAWK takes a second jet. S221: only in a raid nobody flew (`through` not given). A flown raid's dead jets are counted by the debrief, so taking one here too killed a jet that landed.
    if wing is not None and through is None:
        wing.lose(ac, 1 + round(ad))
    kind = aim_kind(aim)
    if kind == "sector":
        g, i = state.ground, int(aim.split(":")[1])
        g["blue"][i] = max(0.0, g["blue"][i] - SECTOR_HIT * ke)
        return [f"   {g['names'][i]}: friendly strength down to {g['blue'][i]:.0f} after the air attack"]
    if kind == "sam":                                   # S36b: Kh-31P from a SEAD package that got through: the site's health, the field's defence follows
        from .sams import _sync
        from . import battery_parts
        a = state.blue_sams[aim]
        if battery_parts.key_of(a):                    # S216: the missiles that get through take parts, the radars first
            battery_parts.set_share(a, battery_parts.share(a) - SEAD_SITE_HIT * k, state.day, battery_parts.ARM_ORDER)
        else:
            a.health = max(0.0, a.health - SEAD_SITE_HIT * k)
        _sync(state, b)
        word = strength_word(a.health)
        if a.destroyed:
            word = "destroyed"
        elif not battery_parts.can_fire(a):
            word = "cannot fire"
        return [f"   {a.name} {word}"]
    if kind in ("supply", "garrison"):
        a = state.blue_assets[aim]
        a.health = max(0.0, a.health - ASSET_HIT * ke)
        return [f"   {a.name} {'destroyed' if a.destroyed else strength_word(a.health)}"]
    gar = state.blue_assets.get(f"bgar_{base_id}") if getattr(state, "blue_assets", None) else None
    shield = 1.0 - GARRISON_SHIELD * (gar.health if gar is not None and not gar.destroyed else 0.0)
    gone = []
    if b.kind != BaseKind.CARRIER and defences:
        from .sams import hit_field
        gone = hit_field(state, b, BASE_LOSS * ke * shield * (1.0 - 0.4 * ad))     # v0.41.30: batteries soak part of the damage (judgment call)
    sqs = sorted((s for s in state.squadrons.values() if s.base_id == base_id and s.available > 0), key=_most_available_first)
    if b.kind == BaseKind.CARRIER:
        lines = [f"   missiles hit {b.name}"]
    elif defences:
        lines = [f"   bombs fell on {b.name}: its defences are {strength_word(b.defense)}{' (' + ', '.join(gone) + ' destroyed)' if gone else ''}"]
    else:
        lines = [f"   bombs fell on {b.name}"]
    if sqs:
        sq = sqs[0]
        lost = min(sq.available, rng.randint(1, 1 + int(ke)))
        sq.available -= lost
        lines.append(f"   {lost} parked aircraft lost ({sq.name}: {sq.available}/{sq.authorized} left)")
    return lines


def kh59_runway_hit(state, b, jets: int, ac: str | None, rng: random.Random) -> list:
    """S209: the war sim's Kh-59M runway raid, once its salvo has got through (the missiles of the `jets` that launched are aimed along the runway of `b`): each hits it with `KH59_RUNWAY_HIT` (S211);
    `runways.HITS_TO_CLOSE` or more hits close the field, fewer are repaired overnight. No damage to the defences or parked jets, and the raiders lose nothing to the batteries (they fire from outside them).
    -> log lines."""
    from .loadouts import KH59_PER_JET
    missiles = int(jets) * KH59_PER_JET.get(ac or "Su_24M", 2)
    hits = 0
    for _ in range(missiles):
        if rng.random() < KH59_RUNWAY_HIT:
            hits += 1
    lines = [f"   {hits} Kh-59M missiles came down on the runway of {b.name}"]
    if hits >= runways.HITS_TO_CLOSE:
        lines.append("   " + runways.crater(state, b.id, hits))
    else:
        lines.append("   too few to close it; the repair crews fixed it overnight")
    return lines


def tu_hit(state, base_id: str, wing, rng: random.Random, aim: str, nb: int) -> list:
    """v0.41.355 (Phase 10a): a Tu-22M3 land strike that got through. 1 to `nb` of the Tu-22M3 drop (random), each worth `TU_HIT_EQUIV` aircraft on the supply site or garrison (`hit`, judgment call); the wing loses a jet
    only to the batteries round the target (`round(covering_ad)`: none for the uncovered sites the strike picks), where the Su-24M raids always lose one."""
    from .sams import covering_ad
    n_thr = rng.randint(1, max(1, int(nb)))
    ad = covering_ad(state, *aim_xy(state, aim, state.bases[base_id]))
    lost = wing.lose(TU22, round(ad)) if (wing is not None and round(ad) > 0) else 0
    lines = hit(state, base_id, None, rng, int(round(TU_HIT_EQUIV * n_thr)), aim, TU22)
    if lost:
        lines.append(f"   {lost} Tu-22M3 lost to the defences")
    return lines


def overnight(state, d, rng: random.Random) -> list:
    """Surprise raids nobody flew: our alert aircraft and the field's defences against the bombers. Returns the log lines."""
    n = int((state.raids or {}).get("surprise", 0))
    lines = []
    struck = set()                                         # S207d: one overnight raid a target
    for _ in range(n):
        pa = pick_aim(state, d, rng, struck)
        if pa is None:
            continue
        b, aim = pa
        struck.add((b.id, aim))
        x, y = aim_xy(state, aim, b)
        standoff = kh59_reach(state, d, b, aim, x, y)              # S209: an unwarned Kh-59M raid, fired from outside the batteries
        if aim_kind(aim) == "sam" and sam_reach(state, d, x, y) is not None:
            standoff = None                                       # a SAM site stays a SEAD raid when red can field one
        r = standoff
        if r is None:
            r = reach_for(state, aim_kind(aim), x, y, d=d)
        if r is None:
            continue
        wing = r[1]
        redair.spend(state, wing.base_asset_id, int(d.raid_size[1]))
        alert = sum(s.available for s in state.squadrons.values() if s.base_id == b.id) / max(1, sum(s.authorized for s in state.squadrons.values() if s.base_id == b.id))
        from .sams import covering_ad
        ad_ = covering_ad(state, x, y)
        if standoff is not None:
            ad_ = 0.0                                             # the batteries do not fight a standoff raid (as in `war._resolve_raid`)
        elif not sead_plan(state, d, b, aim, wing, r[2])[0]:      # v0.41.125: no dice: a covered target is not raided by bombers (S36b)
            continue
        p_stop = min(0.95, 0.2 + 0.45 * ad_ + 0.3 * alert)       # v0.41.30: the batteries that cover the target (was the field's defense number)
        what = {"field": b.name, "sam": state.blue_sams[aim].name if aim in state.blue_sams else "", "supply": state.blue_assets[aim].name if aim in state.blue_assets else "", "garrison": state.blue_assets[aim].name if aim in state.blue_assets else "",
                "sector": "friendly troops in " + state.ground["names"][int(aim.split(":")[1])] if aim.startswith("sector:") else ""}[aim_kind(aim)]
        from . import blue_barcap
        wa_ = state.assets.get(wing.base_asset_id)
        up_, psq_ = blue_barcap.patrol_up(state, rng, b, (wa_.x, wa_.y)) if (wa_ is not None and b.kind != BaseKind.CARRIER) else (False, None)       # v0.41.86: a pair on station
        if up_:
            p_stop = min(0.95, p_stop + blue_barcap.PATROL_STOP)
        from . import tempo as _tp
        p_stop = min(0.95, p_stop + TEMPO_STOP_SHARE * _tp.get(state, "AIR"))      # v0.41.171: the player's air work taught the alert pairs (Tactical Edge off: 0)
        n_ = sead_jets(state, aim, d) if aim_kind(aim) == "sam" and standoff is None else wanted_size(d, 0.0)
        if n_ <= 4:                                              # a small raid is settled as one lump (all stopped or all through), as before v0.41.155
            if rng.random() < p_stop:
                k = wing.lose(r[2], rng.randint(1, 3 + round(ad_)))
                lines.append(f"Surprise raid on {what}: " + ("the base patrol and " if up_ else "") + f"alert aircraft got up in time; {k} attack aircraft shot down")
                if up_ and (ln_ := blue_barcap.patrol_fight(state, rng, psq_)):
                    lines.append(ln_)
            elif standoff is not None and rng.random() < KH59_SALVO_STOP:
                lines.append(f"Surprise raid on {what}: the bombers launched unwarned, but our fighters shot the missiles down")
            else:
                lines.append(f"Surprise raid on {what}: nobody was warned and the aircraft got through")
                if standoff is not None:
                    lines += [x_.strip() for x_ in hit(state, b.id, None, rng, n_, aim, r[2], kh59=True)]          # S211: every jet fires; a standoff raid loses nothing to the defences over the target
                else:
                    lines += [x_.strip() for x_ in hit(state, b.id, wing, rng, None, aim, r[2])]
        else:                                                    # v0.41.155 (red zerg): a mass raid is settled aircraft by aircraft
            stopped_ = sum(1 for _ in range(n_) if rng.random() < p_stop)
            through_ = n_ - stopped_
            k = wing.lose(r[2], stopped_ + (1 if through_ else 0))
            lines.append(f"Surprise raid on {what}: {n_} attack aircraft; " + ("the base patrol and " if up_ else "") + f"alert aircraft stopped {stopped_}, {through_} got through")
            if up_ and (ln_ := blue_barcap.patrol_fight(state, rng, psq_)):
                lines.append(ln_)
            if through_ and standoff is not None and rng.random() < KH59_SALVO_STOP:
                lines.append("   our fighters shot the missiles down")
            elif through_:
                lines += [x_.strip() for x_ in hit(state, b.id, None, rng, through_, aim, r[2], kh59=standoff is not None)]
    if state.raids is not None:
        state.raids["surprise"] = 0
        state.raids["surprise_by"] = {}
    return lines


def hot_sector(state):
    """The contested sector Red is pressing hardest (an index into ground.zones), or None."""
    from . import ground
    if not ground.active(state):
        return None
    best, bi = 0.0, None
    for i in range(ground.n_zones(state.ground)):
        zi = ground.info(state, i)
        if zi["contested"] and zi["pressure"] > best:
            best, bi = zi["pressure"], i
    return bi


