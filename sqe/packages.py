"""Objective -> package. Threat-sized, joint only when sound, real callsigns, flights of 2 or 4."""
from __future__ import annotations
import copy
import math
import random
from dataclasses import dataclass, field, asdict
from . import f117
from . import runways, threat, works
from . import threatmap as tm
from .loadouts import CBU_JETS, JSOW_FLIGHT_KITS, ENEMY_FIGHTERS, ENEMY_RADIUS_NM, EWR_KIT_ORDER, JSOW_PER_JET, PEN_PER_JET, PEN_REACH, SLAM_PER_JET
from .aircraft import AIRCRAFT, AWACS_FOR, TANKER_FOR, RECOVERY_TANKER, STRIKE_CONDITIONAL, HOG_KEYS
from .models import AssetKind, Objective, ObjectiveType, Role, BaseKind, RefuelMethod
from .routes import AVOID_NM, JSOW_LAUNCH_NM, SLAM_LAUNCH_NM, routed_nm
from .state import CampaignState

NM = 1852.0
MAX_FLIGHT = 4
CLUSTER_NM, SALVO_4_NEIGHBOURS, SALVO_8_NEIGHBOURS = 25, 2, 4     # judgment calls (v0.41.82): radius, neighbours for a 4-ship first / both HARM flights
CARRIER_PLAYER_FLIGHT_MAX = 2        # catapult spots are limited; keep the player's cat-start flight small
PLAYER_ROLE_PREFERENCE = {Role.STRIKE: 5, Role.SEAD: 4, Role.TARCAP: 3, Role.ESCORT: 2, Role.SWEEP: 2, Role.CAP: 1, Role.CAS: 0}
JTAC_OBJECTIVES = {ObjectiveType.CAS}
TANKER_CAP_JETS = frozenset({"A-10C", "A-10A", "A-10C2"})      # S96: the jets whose refuelling profile (aar_alt_ft / aar_kts) caps the tanker's orbit height and speed (judgment call: the A-10C's own 15,000 ft / 270 kt)


class NoPlayerSlot(Exception):
    pass


@dataclass
class Slot:
    role: Role
    size: int
    required: bool = True
    only_if_defended: bool = False
    kit: str = ""                      # "" | JSOW | SLAM | PEN (a strike slot that only JSOW- / SLAM-ER- / JSOW-C-capable jets fill, see loadouts.JSOW_PER_JET, SLAM_PER_JET, PEN_PER_JET)
    only: str = ""                     # S60: "" | an airframe name: only that airframe fills the slot (the F-16 in the JSOW slot of an EWR strike; the Hornet flies SLAM-ER there)
    land: bool = False                 # v0.41.256: a land-based squadron fills it when one reaches (the fleet raid's USAF share), long-range fighters first; any squadron when none does


TEMPLATES = {
    ObjectiveType.STRIKE: [Slot(Role.STRIKE, 4), Slot(Role.TARCAP, 2), Slot(Role.SEAD, 2, False, True)],
    # SEAD only blinds the radars; the DEAD flight (the strikers) kills the site right behind it. Both fly in the same package.
    ObjectiveType.DEAD: [Slot(Role.SEAD, 2), Slot(Role.STRIKE, 4), Slot(Role.TARCAP, 2)],
    ObjectiveType.COUNTER_AIR: [Slot(Role.SWEEP, 4), Slot(Role.STRIKE, 2)],       # v0.41.313 (XO 2026-11-06): the strikers are the point of the job (the ramp), so the pair is required; the Fighter Sweep has its own path (is_sweep)
    ObjectiveType.BARCAP: [Slot(Role.CAP, 2), Slot(Role.CAP, 2, False)],
    ObjectiveType.CAS: [Slot(Role.CAS, 4), Slot(Role.TARCAP, 2, False), Slot(Role.SEAD, 2, False, True)],
    ObjectiveType.FLEET_DEFENSE: [Slot(Role.CAP, 4), Slot(Role.CAP, 2, False), Slot(Role.SWEEP, 2, False)],
}
_FLEET = (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE)
# v0.41.27: AI-only job types (XO). They are planned, listed under "All squadrons" and played out by the war sim, but never offered to you
# and never folded into your mission (fleet / raid packages never were): their routes and fight circles don't follow the SAM rules yet
# (BARCAP jets wandered inland over red without a single scramble). They come back one at a time, the bomber intercept first.
AI_ONLY = (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE)


def carrier_raid(st, obj) -> bool:
    """v0.41.107: the bomber raid on the carrier (target is the carrier itself): the one fleet job that is a flyable SETPIECE (XO 2026-10-22)."""
    b = st.bases.get(obj.target_id)
    return obj.type == ObjectiveType.FLEET_DEFENSE and b is not None and b.kind == BaseKind.CARRIER


def ai_only(st, obj) -> bool:
    """Is this job AI-only? BARCAP is. Raid intercepts (the carrier raid and, since v0.41.303, raids on fields, supply sites and garrisons) are player-flyable."""
    if obj.type == ObjectiveType.FLEET_DEFENSE:                  # v0.41.303 (XO 2026-11-05): a raid on a field, a supply site or a garrison is player-flyable like the carrier raid
        return False
    return obj.type in AI_ONLY and not carrier_raid(st, obj)


SETPIECE_LAND_SHARE = 0.5   # v0.41.256: the part of the fleet raid's optional CAP flights that land-based squadrons fill first (judgment call; XO: the USAF wing should dispatch what it can)
SETPIECE_RATIO = 0.75       # blue CAP flights of 4 per bomber: 3 flights for 4 bombers + 8 escorts, i.e. about one blue fighter per raider (judgment call, XO: "overwhelming")
_SETPIECE_TASK = {Role.CAP: "Intercept: kill the Backfires before they reach launch range, then the escorts",
                  Role.SWEEP: "Sweep ahead of the fleet: engage the raid's escorts so the interceptors get at the bombers",
                  Role.SEAD: "Suppress the SAMs covering the raid's launch point before the interceptors go in"}
_TASK = {Role.STRIKE: "Strike target", Role.SEAD: "Suppress/destroy SAM",
         Role.TARCAP: "TARCAP: on station short of the target before the package, shoot what comes in range, do not chase; stay at least 15 minutes and until the last strike flight is off target plus 5 minutes, then home",
         Role.SWEEP: "Fighter sweep", Role.CAP: "Combat air patrol", Role.CAS: "Close air support"}
_DEAD_TASK = {Role.SEAD: "SEAD: suppress the radars ahead of the DEAD flight", Role.STRIKE: "Close DEAD: destroy the SAM site with GBUs (the SEAD package goes in ahead of you; call it off if the radars are up)"}
KIT_JETS = {"JSOW": JSOW_PER_JET, "SLAM": SLAM_PER_JET, "PEN": PEN_PER_JET}      # v0.41.298: the airframes that can fill each kit slot (S51: PEN = the F-15E's runway crater; the F-15E is in no other table, so no Standoff DEAD / counter-air slot can take it)
_KIT_TASK = {"CBU": "Counter-air strike: CBU-103 on the jets parked on the ramp", "SLAM": "Standoff Strike: AGM-84H SLAM-ER on the target from far out, released outside the fighters' reach; then home", "JSOW": "Standoff DEAD: AGM-154A on the site's radars, launchers and covering Tors, on the HARM salvo's time; stand-off release, then home",
             "PEN": "OCA: Standoff Runway Strike: AGM-154C JSOW on the middle of the runway from stand-off range, released outside the fighters' reach; then home"}
_EWR_KIT_TASK = {"PEN": "EWR strike: AGM-154C JSOW on the radar from stand-off range, released outside the fighters' reach; then home",         # S60: the kit texts of an EWR strike (not a SAM site, not a runway)
                 "JSOW": "EWR strike: AGM-154A JSOW on the radar from stand-off range, released outside the fighters' reach; then home",
                 "SLAM": "EWR strike: AGM-84H SLAM-ER on the radar from far out, released outside the fighters' reach; then home"}
_ARTY_KIT_TASK = {"JSOW": "Standoff Strike: AGM-154A JSOW on the enemy guns from stand-off range, released outside their air defence; then home"}      # S233d
_CA_JSOW_TASK = "Standoff Counter-Air: AGM-154A JSOW on the jets parked on the ramp, released from stand-off range; then home"
_SO_SEAD_TASK = "SEAD: HARMs on the site's radars and its Tors, in the same salvo as the Standoff DEAD JSOWs"
_ESC_TASK = "Escort: hold your station with the package, shoot what comes in range, do not chase; leave when the strikers are off target"
_TASK[Role.ESCORT] = _ESC_TASK
_TAG_TASK = {"HVAACAP": "HVAACAP (guards the AWACS)", "TKR_HVAACAP": "HVAACAP (guards the tanker)", "BASE_BARCAP": "BARCAP", "CARRIER_BARCAP": "BARCAP (guards the carrier group)",
             "FLEET_ALERT": "BARCAP (up the raid's way in)"}      # RAIDALERT: FLEET_ALERT, the carrier raid's extra fleet pairs


@dataclass
class FlightPlan:
    id: str
    callsign: str                      # "Springfield 1"; aircraft are Springfield 1-1, 1-2, ...
    role: Role
    squadron_id: str
    aircraft: str
    count: int
    base_id: str
    task: str
    is_player: bool = False
    tag: str = ""
    kit: str = ""                      # "JSOW": a JSOW slinger in a SEAD package (its loadout, route and attack differ from a plain strike)
    guard: str = ""                    # v0.41.10: a base BARCAP's guarded field (base id), when it is not the squadron's own base
    element: int = 0                   # FOURSHIP: 2 = the second element of a strike on a supply site (its own buildings; pushes ELEMENT_GAP_S later); 0 = any other flight


@dataclass
class SupportPlan:
    slot: str
    dcs_class: str
    label: str
    altitude_ft: int
    speed_kts: int
    refuel: str | None = None
    from_carrier: bool = False


@dataclass
class Package:
    id: str
    number: int
    objective: Objective
    flights: list = field(default_factory=list)
    support: list = field(default_factory=list)
    jtac: bool = False
    jtac_laser_code: int = 1688
    start: str = "09:00"               # mission start (local time of day)
    n_def: int = 0                     # expected enemy fighters at the target
    extra: dict = field(default_factory=dict)   # mission-type extras (raid bearing, bomber count, escorts...)

    @property
    def kind(self) -> str:
        """v0.41.281 (XO 2026-11-04): the type the player sees. Every raid intercept is FLEET_DEFENSE inside (the carrier raid came first), but a raid on a field, a supply site or a
        garrison (`extra["land"]`) reads RAID_DEFENSE; only the carrier raid stays FLEET_DEFENSE."""
        t = self.objective.type.value
        return "RAID_DEFENSE" if (t == "FLEET_DEFENSE" and (self.extra or {}).get("land")) else t

    @property
    def title(self) -> str:
        """v0.41.304 (XO 2026-11-05): the name the player reads in the list: what is being defended, then the job ("Fleet Defense: Intercept"). The other jobs read as their type."""
        if (self.extra or {}).get("raid_prep"):                   # v0.41.305: a SEAD / Standoff DEAD package that opens the carrier raid's lane
            return "Fleet Defense: " + ("Standoff DEAD" if self.objective.aim == "STANDOFF" else "SEAD")
        if self.objective.type != ObjectiveType.FLEET_DEFENSE:
            return self._job_name()
        ex = self.extra or {}
        if not ex.get("land"):
            return "Fleet Defense: Intercept"
        aim = self.objective.aim or ""
        # S58 (XO 2026-11-12): no "Supply Defense". The field, its SAM site and its fuel farm are Base; the two supply depots out on the line are Depot; anything else (an old save) is Base.
        what = "Troop" if aim.startswith("sector:") else ("Garrison" if aim.startswith(("bgar_", "bfwd_")) else ("Depot" if aim.startswith("bdepot_") else "Base"))
        return f"{what} Defense: Intercept"

    def _job_name(self) -> str:
        """v0.41.306 (XO 2026-11-05: uniform Title Case names): the job's name for the list, from its type and aim."""
        o = self.objective; aim = o.aim or ""; ty = o.type
        if ty == ObjectiveType.DEAD:
            return {"SEAD": "SEAD", "STANDOFF": "Standoff DEAD", "DEAD": "Close DEAD"}.get(aim, "DEAD")
        if ty == ObjectiveType.STRIKE:
            if (o.description or "").startswith("EWR Strike"):                    # S60: before the STANDOFF test, an EWR strike is a stand-off job that keeps its name
                return "EWR Strike"
            return "Standoff Strike" if aim == "STANDOFF" else ("OCA: Runway Strike" if aim == "RUNWAY" else "Strike")
        if ty == ObjectiveType.CAS:
            return "Close Air Support: Troops in Contact" if (self.extra or {}).get("tic") else "Close Air Support"
        if ty == ObjectiveType.COUNTER_AIR:
            return "Fighter Sweep" if aim == "SWEEP" else ("Standoff Counter-Air" if aim == "STANDOFF" else "Counter-Air")
        if ty == ObjectiveType.BARCAP:
            return "Combat Air Patrol"
        return self.kind.replace("_", " ").title()

    @property
    def urgent(self) -> bool:
        """Red's raids and troops in contact are what red is doing to you now: the list draws them with a red border (v0.41.304, XO 2026-11-05: "no more hidden ones")."""
        return self.objective.type == ObjectiveType.FLEET_DEFENSE or bool((self.extra or {}).get("tic")) or bool((self.extra or {}).get("raid_prep"))

    @property
    def player_flight(self):
        return next((f for f in self.flights if f.is_player), None)

    def player_options(self, aircraft_key: str) -> list:
        spec = AIRCRAFT[aircraft_key]
        return [f for f in self.flights if f.aircraft == aircraft_key and f.role in spec.roles and not f.tag]

    def services(self) -> set:
        return {AIRCRAFT[f.aircraft].service for f in self.flights}

    @property
    def joint(self) -> bool:
        return len(self.services()) > 1

    def to_dict(self) -> dict:
        return {"id": self.id, "number": self.number, "objective": self.objective.to_dict(),
                "flights": [{**asdict(f), "role": f.role.value} for f in self.flights],
                "support": [asdict(s) for s in self.support], "jtac": self.jtac,
                "jtac_laser_code": self.jtac_laser_code, "start": self.start, "n_def": self.n_def, "extra": self.extra}

    @classmethod
    def from_dict(cls, d: dict) -> "Package":
        o = d["objective"]
        obj = Objective(o["id"], ObjectiveType(o["type"]), o["target_id"], o["priority"], o.get("description", ""), o.get("aim", ""), o.get("after", ""))
        return cls(d["id"], d["number"], obj, [FlightPlan(**{**f, "role": Role(f["role"])}) for f in d["flights"]],
                   [SupportPlan(**s) for s in d["support"]], d.get("jtac", False), d.get("jtac_laser_code", 1688),
                   d.get("start", "09:00"), d.get("n_def", 0), d.get("extra", {}))


def _next_callsign(st, sq, used: dict) -> str:
    """The squadron's next free flight name today: Viper 1 ... Viper 9. DCS flight numbers stop at 9, so a squadron that flies more
    than nine flights in a day carries on under a spare callsign of its type that no squadron owns (Python 1, Python 2 ...)."""
    from .callsigns import table
    owned = {q.callsign for q in st.squadrons.values()}
    for nm in [sq.callsign] + [c for c in table(sq.aircraft) if c not in owned]:
        if used.get(nm, 0) < 9:
            used[nm] = used.get(nm, 0) + 1
            return f"{nm} {used[nm]}"
    used[sq.callsign] = used.get(sq.callsign, 0) + 1                  # every name taken nine times over: not reachable with real unit counts
    return f"{sq.callsign} {used[sq.callsign]}"


LONG_RANGE_A2A = {"F-15C", "F-14BU", "F-14B"}
# S45 (XO 2026-11-11): the F-14B(U) is not lumped with the F-15C. Its AIM-54C is a long, heavy missile (a bomber-killer, fleet defence): it earns its keep on range, not in a close
# fighter fight like the Eagle's AIM-120 (public sources, firmness low: the Phoenix's published reach is about 100+ nm, the longest test shot 110 nm at a Mach 1.5 drone, 1973;
# the AIM-120's quoted reach is about 60 to 70% of that; DCS's Mk47 does not loft inside about 21 nm). It stays on the sweep list but behind every F-15C squadron (`_pick_squadron`).
SWEEP_LAST = {"F-14BU", "F-14B"}
CAS_JET_MIN_DEF_FLIGHTS = 99     # v0.41.214 (XO 2026-10-30): was 3. 99 = never "hot": the A-10C is the CAS master on every job and the jets only fly it when no A-10C squadron is free and in range (the Vipers were engaged at their wait point; the cure is the gate hold, below, not the airframe). v0.41.189 (was 3): jets take CAS first only when this many red defender flights can reach the target (judgment call; 2026-10-29 sim: with 1 nearly every L1 / L2 job counted as hot and the A-10Cs flew none)
CAS_JET_SWAY_NM = 400            # v0.41.188: the CAS squadron of the other kind is picked only when none of the preferred kind is free within this much of it (judgment call)
A2A_SECONDARY_NM = 400          # an F-16 / F/A-18 squadron is picked for TARCAP or escort only when no long-range shooter is within this much of it
TOR_ESCORT_JETS = 4             # S136 (XO 2026-11-20: a Tor chews 4 HARMs, so 8; a 2-ship when only 2 are free): the SEAD escort of a plain-bomb strike under a live fixed Tor, jets (a slot of 4: `build` fills 2 when only 2 are free)
TOR_ESCORT_RUNIN_NM = 5        # S136: a fixed Tor covers a strike target within its 8 nm ring plus this run-in (judgment call: the jet is inside the ring from the release point on)
A10_RUNIN_NM = 8                # v0.41.360 (Phase 10c part 2): an A-10C supply strike needs the site clear of every live SAM ring (>= 5 nm range) by this much, the run-in leg (the same margin `threatmap.blockers` keeps off the route). Judgment call


def is_sweep(obj) -> bool:
    """A Fighter Sweep package: offensive counterair over a target area, planned when intel expects more enemy fighters there than the
    packages' own TARCAP and escort can take (AFDP 3-01: sweeps are flown for local air superiority, as the air threat requires)."""
    return obj.type == ObjectiveType.COUNTER_AIR and obj.aim == "SWEEP"


def sweep_4ships(n_def_flights: int) -> int:
    """4-ships of sweep needed for this many enemy 2-ship flights: the fighters required beyond a 4-ship TARCAP, 4 per sweep flight."""
    return int(math.ceil(max(0, threat.fighters_required(n_def_flights) - 4) / 4))


def _tier_room(free: dict, tier: dict, sid: str, wave: int) -> int:
    """Jets of one squadron a sortie of `wave` can draw from one pool: the ready ones plus the tiers of waves 2 to `wave`."""
    return free.get(sid, 0) + sum((tier.get(sid) or [])[:max(0, int(wave) - 1)])


def _tier_spend(free: dict, tier: dict, sid: str, n: int, wave: int) -> None:
    """Spend n jets of one squadron for a sortie of `wave`: the LATEST tier it may use first (wave, wave - 1 ... 2), then the ready jets, so the earlier waves keep the jets they can use."""
    ts = tier.get(sid) or []
    left = n
    for k in range(min(int(wave) - 1, len(ts)) - 1, -1, -1):
        t = min(ts[k], left)
        ts[k] -= t
        left -= t
        if left <= 0:
            break
    free[sid] = free.get(sid, 0) - max(0, left)


class Ledger:
    """The jets each squadron can still be asked for. `free` is what the builder reads and spends (`ledger.free[sid] -= n`).

    v0.41.338 (campaign rules plan Phase 4): one Ledger serves a whole TURN with launch waves. `free` = the jets ready now (wave 1). S110 (v0.41.521): the turn has four waves, an hour apart
    (`timeofday.WAVE_OFFSETS_MIN`), and the jets that are not ready yet come in TIERS, one per later wave: `tier[sid][w - 2]` = the jets whose refit ends after wave w - 1 opens and by wave w opens
    (`refit.ready_by`; tier 2 counts against `available`). A sortie of wave w draws `free` and the tiers 2 to w (`room`) and spends the LATEST tier first (w, then w - 1 ... then `free`), so the earlier
    waves keep the jets they can use. `late` = the tiers added up per squadron, read-only. `view(wave)` hands the builder a throw-away Ledger for one wave, and `settle` books what the builder spent in it.
    `t_abs=None` (the plain `Ledger(state)`) means no later tiers."""
    hfree = None                 # v0.41.353 (Phase 9b): the jets of the HVAACAP squadrons (`Squadron.role`), kept apart: only the AWACS / tanker guards draw them (`hroom` / `htake`); every other reader sees 0 in `free` / `tier`
    htier = None

    def __init__(self, state: CampaignState, t_abs: int | None = None):
        self.free = {sid: (0 if runways.is_closed(state, s.base_id) else s.available) for sid, s in state.squadrons.items()}      # v0.41.254: a cratered field flies nothing
        self.tier = {sid: self.no_tiers() for sid in self.free}
        if t_abs is not None:
            for sid, s in state.squadrons.items():
                if not runways.is_closed(state, s.base_id) and s.reserve <= 0:         # a resting squadron's jets go to its reserve, not to the line
                    self.tier[sid] = self.tiers_of(s, t_abs)
        self.hfree, self.htier = {}, {}
        for sid, s in state.squadrons.items():
            if s.role == "hvaacap":                                                     # guards only: out of the pools the packages, patrols and scrambles read
                self.hfree[sid], self.htier[sid] = self.free[sid], self.tier[sid]
                self.free[sid], self.tier[sid] = 0, self.no_tiers()

    @staticmethod
    def no_tiers() -> list:
        from .timeofday import NWAVES
        return [0] * (NWAVES - 1)

    @staticmethod
    def tiers_of(q, t_abs: int) -> list:
        """The tiers of one squadron (blue Squadron or RedSquadron) for a turn that opens at `t_abs`: [jets ready by wave 2 beyond `available`, by wave 3 beyond wave 2, ...]."""
        from . import refit
        from .timeofday import WAVE_OFFSETS_MIN
        out, prev = [], q.available
        for off in WAVE_OFFSETS_MIN[1:]:
            r = refit.ready_by(q, t_abs + off)
            out.append(max(0, r - prev))
            prev = max(prev, r)
        return out

    @classmethod
    def blank(cls) -> "Ledger":
        """An empty ledger to fill (`free[sid]` and `tier[sid]`): red's, `redair.red_ledger`."""
        c = cls.__new__(cls)
        c.free, c.tier, c.hfree, c.htier = {}, {}, {}, {}
        return c

    @property
    def late(self) -> dict:
        """READ ONLY: the jets that come ready after the turn opens (every later tier added up) per squadron. Never write it: spend through `take` / `settle`."""
        return {sid: sum(ts) for sid, ts in self.tier.items()}

    def adds(self, wave: int) -> bool:
        """True when some squadron still has jets in the tier of this wave (a wave with none adds nothing to the room of the one before)."""
        return any(len(ts) >= wave - 1 > 0 and ts[wave - 2] > 0 for ts in self.tier.values())

    def scale(self, sids, f: float) -> None:
        """A damaged carrier deck launches fewer of its jets (carrier_hit.deck_factor): every pool shrinks for these squadrons."""
        for sid in sids:
            self.free[sid] = int(self.free[sid] * f)
            self.tier[sid] = [int(t * f) for t in self.tier[sid]]

    def room(self, sid: str, wave: int) -> int:
        """Jets of a squadron a sortie of this wave can still draw: the ready ones, and the jets of every tier up to this wave."""
        return _tier_room(self.free, self.tier, sid, wave)

    def take(self, sid: str, n: int, wave: int) -> bool:
        """Spend n jets of a squadron on a standing patrol or guard of this wave (v0.41.339, Phase 4b: they are planned from the turn's ledger, before the packages). The latest tier goes first, so the
        earlier waves keep the jets they can use, as `settle` does. False (and nothing spent) when the squadron has not got them."""
        if self.room(sid, wave) < n:
            return False
        _tier_spend(self.free, self.tier, sid, n, wave)
        return True

    def hroom(self, sid: str, wave: int) -> int:
        """Jets of an HVAACAP squadron a guard of this wave can still draw (0 for any other squadron)."""
        return _tier_room(self.hfree or {}, self.htier or {}, sid, wave)

    def htake(self, sid: str, n: int, wave: int) -> bool:
        """`take` for an HVAACAP squadron's guard pair: the latest tier goes first."""
        if self.hroom(sid, wave) < n:
            return False
        _tier_spend(self.hfree, self.htier, sid, n, wave)
        return True

    def copy(self) -> "Ledger":
        c = Ledger.blank()
        c.free, c.tier = dict(self.free), {sid: list(ts) for sid, ts in self.tier.items()}
        c.hfree, c.htier = dict(self.hfree or {}), {sid: list(ts) for sid, ts in (self.htier or {}).items()}
        return c

    def view(self, wave: int) -> "Ledger":
        v = Ledger.blank()
        v.free = {sid: self.room(sid, wave) for sid in self.free}
        v.tier = {sid: self.no_tiers() for sid in self.free}
        return v

    def settle(self, view: "Ledger", wave: int) -> None:
        """Book what the builder spent in `view`: the latest tier of the wave first."""
        for sid, left in view.free.items():
            used = self.room(sid, wave) - left
            if used > 0:
                _tier_spend(self.free, self.tier, sid, used, wave)


class PackageBuilder:
    def __init__(self, state: CampaignState, d=None):
        self.state, self.d = state, d
        self._tk, self._ctx = {}, (None, None)
        self._rt, self._rings = {}, None                  # S140d1: routed reach per (base, target), and the live rings it goes round
        self.short = []                                  # v0.41.247: (role, x, y) of every slot of the day that no squadron could fill (ground.note_shortfall)
        self._stock_loadouts = None                      # FOURSHIP: SQE's own loadout tables, read once (`_strike_kit_bombs`)
        self.missing = 0                                 # v0.41.338: the jets the REQUIRED slots of the last `build` are short of (the turn planner moves a package with some to a later wave)

    def target_xy(self, obj: Objective):
        if obj.type in _FLEET:
            b = self.state.bases[obj.target_id]
            if obj.aim:
                from . import raids
                return raids.aim_xy(self.state, obj.aim, b)
            return b.x, b.y
        a = self.state.assets[obj.target_id]
        return a.x, a.y

    def _dist_nm(self, sq_id, tx, ty) -> float:
        b = self.state.bases[self.state.squadrons[sq_id].base_id]
        return math.hypot(tx - b.x, ty - b.y) / NM

    def _tanker_ok(self, base_xy, target_xy) -> bool:
        key = (round(base_xy[0]), round(base_xy[1]), round(target_xy[0]), round(target_xy[1]))
        if key not in self._tk:
            self._tk[key] = tm.tanker_station(self.state, base_xy, target_xy) is not None
        return self._tk[key]

    def _routed_nm(self, base_xy, target_xy, end_nm: float = 0.0):
        """S140d1: the length in nm of the safe path base -> target round every live SAM ring (`routes.routed_nm`) except the rings that hold the target (the attack leg goes in by design); a base inside a ring leaves it by
        the ring's edge. The path ends `end_nm` short of the target, on the line from the base (the IP, or the launch point of a stand-off job: the attack leg after it goes in as it is, so a target behind a wall of
        overlapping rings is not "out of reach" for the part of the route the rules cover; the first run without it dropped 13 % of the Syrian stand-off pairs), then straight on to the target.
        Cached per (base, target, end) for this planning pass; None = no way round (not in range)."""
        key = (round(base_xy[0]), round(base_xy[1]), round(target_xy[0]), round(target_xy[1]), round(end_nm))
        if key not in self._rt:
            if self._rings is None:
                self._rings = [(a.x, a.y, AVOID_NM[a.variant]) for a in self.state.assets.values()
                               if a.kind == AssetKind.SAM and a.variant in AVOID_NM and not a.sam_out and not getattr(a, "suppressed", False)]
            rings = [r for r in self._rings if math.hypot(target_xy[0] - r[0], target_xy[1] - r[1]) >= r[2] * NM]
            d = math.hypot(base_xy[0] - target_xy[0], base_xy[1] - target_xy[1])
            if 0 < end_nm * NM < d:
                e = (target_xy[0] + (base_xy[0] - target_xy[0]) * end_nm * NM / d, target_xy[1] + (base_xy[1] - target_xy[1]) * end_nm * NM / d)
                n = routed_nm(base_xy, e, rings)
                self._rt[key] = None if n is None else n + end_nm
            else:
                self._rt[key] = routed_nm(base_xy, target_xy, rings)
        return self._rt[key]

    def _in_range(self, sq_id, tx, ty, kit: str = "") -> bool:
        """Reach counts tanker support (x1.5) only when a safe tanker track exists, and the route must not cross a SAM belt
        in front of the target (the FLOT rule). S51: the PEN kit (no wing tanks) reaches `PEN_REACH` of the jet's combat radius."""
        sq = self.state.squadrons[sq_id]
        b = self.state.bases[sq.base_id]
        spec = AIRCRAFT[sq.aircraft]
        reach = spec.combat_radius_nm * (PEN_REACH if kit == "PEN" else 1.0) * (1.5 if self._tanker_ok((b.x, b.y), (tx, ty)) else 1.0)
        if math.hypot(tx - b.x, ty - b.y) / NM > reach:
            return False
        obj_, _a = self._ctx
        end_ = (SLAM_LAUNCH_NM if (kit == "SLAM" or (obj_ is not None and obj_.aim == "STANDOFF" and kit not in JSOW_FLIGHT_KITS)) else JSOW_LAUNCH_NM if kit in JSOW_FLIGHT_KITS else spec.profile.ip_nm)
        rn = self._routed_nm((b.x, b.y), (tx, ty), end_)          # S140d1: the reach is the SAFE path's length to the IP / launch point, not the straight line (a flight never goes straight through SAM cover)
        if rn is None or rn > reach:
            return False
        obj, asset = self._ctx
        if obj is not None and obj.type not in _FLEET and not f117.is_job(obj) and not (obj.aim == "STANDOFF" and works.is_works(asset)) and tm.blockers(self.state, (b.x, b.y), (tx, ty), asset):      # S111: a standoff strike on a works flies low under the umbrella and is not stopped by the belt in front of it (judgment call)
            return False
        return True

    def _cluster_sites(self, obj) -> int:
        """Live SAM sites other than the target within CLUSTER_NM of it (v0.41.82)."""
        a = self.state.assets.get(obj.target_id)
        if a is None:
            return 0
        return sum(1 for o, _ in tm.rings(self.state) if o.id != a.id and math.hypot(o.x - a.x, o.y - a.y) / NM <= CLUSTER_NM)

    def _defended(self, obj) -> bool:
        if obj.type in _FLEET:
            return False
        a = self.state.assets[obj.target_id]
        for defender_id in a.defended_by:
            defender = self.state.assets[defender_id]
            if not defender.destroyed and not defender.sam_out:
                return True
        return False

    def _a10_supply_strike(self, obj, n_fl: int) -> bool:
        """v0.41.360 (campaign rules plan Phase 10c part 2): may an A-10C squadron fly the STRIKE slot of this job? Only a plain supply strike (fuel / depot; no aim, no follow-after: not a runway
        crater, EWR strike, Standoff Strike, strike under SEAD, Close DEAD or counter-air) where no red fighter flight can reach the target (`n_fl` = `threat.defender_flights`, the planner's own
        count, 0) and no live SAM site covers the target or its run-in: any live site of 5 nm reach or more (`threatmap.rings`, a site SEAD only blinded still counts, it comes back) within
        its ring + A10_RUNIN_NM of the target. The route to the target is checked by `_in_range` (`threatmap.blockers`) as for every strike."""
        from . import ground
        if obj.type != ObjectiveType.STRIKE or obj.aim or obj.after or n_fl != 0:
            return False
        a = self.state.assets.get(obj.target_id)
        if a is None or a.destroyed or a.kind not in ground.SUPPLY_KINDS:
            return False
        return not any(math.hypot(s_.x - a.x, s_.y - a.y) <= r_ + A10_RUNIN_NM * NM for s_, r_ in tm.rings(self.state, min_range=5))

    def _tor_cover(self, obj) -> list:
        """S136: the live fixed Tor sites (SA-15, not a column's `fsam_`, not already suppressed) whose 8 nm ring plus TOR_ESCORT_RUNIN_NM covers the objective's target."""
        from . import ground
        a = self.state.assets.get(obj.target_id)
        if a is None:
            return []
        r = (tm.RANGE_NM.get("SA-15", 8) + TOR_ESCORT_RUNIN_NM) * NM
        return [x for x in self.state.assets.values()
                if x.kind == AssetKind.SAM and x.variant == "SA-15" and not x.id.startswith("fsam_") and not x.sam_out and not getattr(x, "suppressed", False)
                and math.hypot(x.x - a.x, x.y - a.y) <= r]

    def _is_arty(self, obj) -> bool:
        """S233d: the objective's target is red's guns behind a sector."""
        a_ = self.state.assets.get(obj.target_id) if obj.type != ObjectiveType.FLEET_DEFENSE else None
        return a_ is not None and a_.kind == AssetKind.ARTILLERY

    def _is_ewr(self, obj) -> bool:
        """S60: the objective's target is an early-warning radar."""
        a_ = self.state.assets.get(obj.target_id) if obj.type != ObjectiveType.FLEET_DEFENSE else None
        return a_ is not None and a_.kind == AssetKind.EWR

    def _slot_ok(self, aircraft: str, slot) -> bool:
        """v0.41.360: the airframes with a conditional STRIKE role (A-10C) fly a STRIKE slot only on a job `_a10_supply_strike` passed; every other slot is as before."""
        if aircraft == "F-117A":                                             # S104: the F-117A flies only the slot built for it (`only`, the night job of f117.py), never an ordinary STRIKE slot
            return slot.only == "F-117A"
        return not (slot.role == Role.STRIKE and aircraft in STRIKE_CONDITIONAL and not getattr(self, "_a10_strike", False))

    def _raid_threat_count(self, obj, extra) -> int:
        """v0.41.287 (XO 2026-11-04: "every SAM threatening the intercept line"): how many live red SAM sites threaten the carrier raid's
        intercept line (`tm.raid_inbound_sites`) -- one SEAD/DEAD 4-ship goes to each, not a fixed two (the old RAID_BLOCK_MAX). At least 1,
        so the setpiece always carries a SEAD flight even when the geometry can't be read yet (no bearing or bomber wing decided)."""
        b = self.state.bases.get(obj.target_id)
        if b is None or extra.get("bomber_wing") not in self.state.assets or extra.get("brg") is None:
            return 1
        dx, dy = extra.get("dest") or (b.x, b.y)
        return max(1, len(tm.raid_inbound_sites(self.state, (dx, dy), extra["brg"], extra["bomber_wing"])))

    # ---- slot list sized to the threat ---------------------------------------------------------------------
    def _slots(self, obj, defended, n_fl, extra=None) -> list:
        extra = extra or {}
        tmpl = TEMPLATES[obj.type]
        if obj.type == ObjectiveType.DEAD and obj.aim == "SEAD":            # SEAD first: a package that only suppresses the radars...
            tmpl = [Slot(Role.SEAD, 2), Slot(Role.SEAD, 2, False)]
        elif obj.type == ObjectiveType.DEAD and obj.aim == "DEAD":          # ...and the Close DEAD package (GBUs) that follows once they are down
            tmpl = [Slot(Role.STRIKE, 4), Slot(Role.TARCAP, 2)]
        elif obj.type == ObjectiveType.DEAD and obj.aim == "STANDOFF":      # under a long-range SAM: one package, HARMs and JSOWs together
            # Two HARM flights, both required: one on the long-range radars, one on the Tors, from the same salvo (equal weight, so the Tors are
            # busy with HARMs when the JSOWs arrive). The Standoff DEAD flight is JSOW-capable only (Hornet, Viper): no Tomcats on DEAD here.
            # v0.41.82: the HARM flights grow with the live SAM sites around the target (judgment call, no source: a bigger cluster needs a bigger salvo)
            nb = self._cluster_sites(obj)
            tmpl = [Slot(Role.SEAD, 4 if nb >= SALVO_4_NEIGHBOURS else 2), Slot(Role.STRIKE, 4, kit="JSOW"),
                    Slot(Role.SEAD, 4 if nb >= SALVO_8_NEIGHBOURS else 2)]     # the JSOW flight is picked before the second HARM flight: without it nothing is destroyed
        elif obj.type == ObjectiveType.COUNTER_AIR and obj.aim == "STANDOFF":   # v0.41.313: counter-air under air cover: the sweep flight as cover, JSOW-A Vipers or Hornets on the ramp from far out
            tmpl = [Slot(Role.SWEEP, 4), Slot(Role.STRIKE, 4, kit="JSOW")]
        elif obj.type == ObjectiveType.STRIKE and obj.aim == "STANDOFF" and (self._is_ewr(obj) or self._is_arty(obj)):      # S60: an EWR strike: the kit is chosen in `build` (EWR_KIT_ORDER; a player's own airframe first, S68)
            tmpl = [Slot(Role.STRIKE, 4), Slot(Role.TARCAP, 2)]
        elif obj.type == ObjectiveType.STRIKE and obj.aim == "STANDOFF":    # v0.41.298: a supply strike under heavy fighter cover: SLAM-ER Hornets, the TARCAP / escort added below
            tmpl = [Slot(Role.STRIKE, 4, kit="SLAM"), Slot(Role.TARCAP, 2)]
        elif obj.type == ObjectiveType.CAS and obj.aim == "SEAD":           # v0.41.20: CAS under a live SA-2/3/6: the HARM escort is not optional
            tmpl = [Slot(Role.CAS, 4), Slot(Role.SEAD, 2), Slot(Role.TARCAP, 2, False)]
        elif obj.type == ObjectiveType.STRIKE and obj.aim == "SEAD":        # v0.41.144: a supply strike under a live SA-2/3/6: same, the HARM escort is required
            tmpl = [Slot(Role.STRIKE, 4), Slot(Role.SEAD, 2), Slot(Role.TARCAP, 2, False)]
        from . import f117
        if f117.is_job(obj):                                                # S104 (and the night runway strike): the F-117A job: one STRIKE slot only the F-117A fills, no TARCAP / escort / SEAD (it goes where no red air reaches, see f117.py)
            return [Slot(Role.STRIKE, 4, only="F-117A")]
        if carrier_raid(self.state, obj):                                    # v0.41.107: the setpiece: every fighter flight in reach, about one blue fighter per raider
            k = max(2, math.ceil(SETPIECE_RATIO * n_fl))              # n_fl = raiders / 3 (set in build) -> k flights of 4, about one blue fighter per raider
            n_land = SETPIECE_LAND_SHARE * (k - 2)                    # v0.41.256 (XO 2026-11-03: the USAF wing gave no help): a share of the optional flights is land-based (F-15C first)
            n_land = int(n_land)
            n_sead = 0 if extra.get("prep_rec") else self._raid_threat_count(obj, extra)              # v0.41.287: one 4-ship per site that threatens the intercept line, not a fixed two (v0.41.357: none when the prep of the turn before is on record, its own packages did that job; a save with no record keeps the seats)
            return [Slot(Role.CAP, 4), Slot(Role.CAP, 4)] + [Slot(Role.CAP, 4, False, land=i < n_land) for i in range(k - 2)] + [Slot(Role.SWEEP, 2, False)] + [Slot(Role.SEAD, 4, False) for _ in range(n_sead)]
        if is_sweep(obj):                                                    # Fighter Sweep: 4-ships only, one per 4 bandits beyond the packages' own cover
            n4 = max(1, sweep_4ships(n_fl))
            return [Slot(Role.SWEEP, 4)] + [Slot(Role.SWEEP, 4, False) for _ in range(n4 - 1)]
        slots = [copy.copy(s) for s in tmpl if not (s.only_if_defended and not defended)]
        if obj.type in (ObjectiveType.STRIKE, ObjectiveType.DEAD, ObjectiveType.CAS):
            req = threat.fighters_required(n_fl)
            slots = [s for s in slots if s.role != Role.TARCAP]
            if req:
                slots.append(Slot(Role.TARCAP, min(4, req), True))            # the TARCAP. More bandits than it can take: a Fighter Sweep package (v0.40.2)
                slots.append(Slot(Role.ESCORT, 2, False))                      # v0.41.1: the escort, back (v0.40.2 dropped it with the old sweep slot)
        return slots

    def build(self, obj: Objective, number: int, ledger: Ledger, *, for_player: bool, names: dict | None = None) -> Package:
        st = self.state
        tx, ty = self.target_xy(obj)
        self._ctx = (obj, None if obj.type in _FLEET else self.state.assets[obj.target_id])
        iads = self.d.iads if self.d else 0.5
        extra = {}
        if obj.type == ObjectiveType.FLEET_DEFENSE:
            extra = self._raid_plan(number, obj) or {}
            if not extra:
                raise NoPlayerSlot("no raid is planned for this job")        # v0.41.341: a raid with no booked plan is no package (it was one with empty extras: the KeyError in raid_spawns._raid_axis)
            n_fl = extra.get("escorts", 0) // 2
            if extra and carrier_raid(st, obj):
                extra = {**extra, "setpiece": True}                          # v0.41.107: flown from the Missions page like any job, every flight listed (v0.41.270: it folds into no other mission)
                if ((st.raids or {}).get("raid_prep") or {}).get("turn") == st.turn:      # v0.41.357 (Phase 10b part 2): the SEAD prep of the turn before is on record: the raid carries no SEAD seats of its own and the mission builds the SAM picture the prep left (`MissionBuilder._raid_prep_standing`)
                    extra["prep_rec"] = True
                n_fl = math.ceil((extra["bombers"] + extra["escorts"]) / 3)  # v0.41.250: _slots sizes the blue CAP as raiders / 3 (the old 4 + 8 raid gave 4); with 1 escort per 2 bombers, bombers / 2 is no longer that
        elif obj.type == ObjectiveType.BARCAP:       # a fleet patrol meets a probing enemy flight if the enemy still has fighters
            n_fl = 1 if any(w.available > 0 for w in st.enemy_air) else 0
        else:
            n_fl = threat.defender_flights(threat.expected_defenders(st, tx, ty, iads))
            # S234: what the last packages of this kind met there (red fighters bled them): blue expects more, so the cover grows, then a sweep
            from . import cover_learn
            learned = cover_learn.extra_flights(st, obj)
            if learned and n_fl >= 1:
                n_fl = min(4, n_fl + learned)
        self._hot = n_fl >= CAS_JET_MIN_DEF_FLIGHTS                                 # v0.41.188: red fighters can reach the target: CAS jets first
        self._a10_strike = self._a10_supply_strike(obj, n_fl)                        # v0.41.360 (Phase 10c part 2): a clean supply strike may take A-10C squadrons
        pkg = Package(id=f"pkg{number}", number=number, objective=obj, n_def=2 * n_fl, extra=extra)
        slots = self._slots(obj, self._defended(obj), n_fl, extra)
        if obj.type == ObjectiveType.STRIKE and obj.aim == "RUNWAY" and not for_player and not f117.is_job(obj):
            # S51 (XO 2026-11-12): the runway crater goes out as F-15E standoff JSOW-Cs when an F-15E squadron reaches the field (with the PEN kit's shorter reach) and has jets free; none: the
            # plain strike as before (unlike the Standoff DEAD the kit is NOT required, no waiting for another day). Not for the player's own build: no player airframe can fly the kit, so his job and
            # route stay exactly as they were (a Viper / Hornet pilot is never moved to another slot).
            if any(s_.role == Role.STRIKE and not s_.kit for s_ in slots) and any(
                    sq_.aircraft in PEN_PER_JET and ledger.free[sq_.id] >= 2 and self._in_range(sq_.id, tx, ty, "PEN") for sq_ in st.squadrons.values()):
                next(s_ for s_ in slots if s_.role == Role.STRIKE and not s_.kit).kit = "PEN"
        arty_so_ = obj.type == ObjectiveType.STRIKE and obj.aim == "STANDOFF" and self._is_arty(obj)          # S233d: a Standoff Strike on red's guns picks its kit the same way (ARTY_KIT_ORDER)
        ewr_so_ = obj.type == ObjectiveType.STRIKE and obj.aim == "STANDOFF" and (self._is_ewr(obj) or arty_so_)
        if ewr_so_:
            # S60 (XO 2026-11-12: EWR strikes are stand-off only): the strike slot takes the kit of the first airframe in EWR_KIT_ORDER that has a squadron with 2+ free jets in range for it (the PEN kit's
            # reach is shorter). None: the package cannot be built, the EWR waits (no GBU fallback). S68: a player's build gets the kit of his own airframe (F-16C JSOW-A, Hornet SLAM-ER); an airframe with no kit gets no EWR strike (NoPlayerSlot below).
            pac_ = st.squadrons[st.player.squadron_id].aircraft if (for_player and st.player) else None        # S68 (XO 2026-11-12: the mission is the same for a person): a player's own airframe is tried first, so he flies the kit slot too
            # The player's own airframe is tried first; the others keep the EWR_KIT_ORDER order.
            def not_players_airframe(entry):
                return entry[0] != pac_

            kit_order_ = EWR_KIT_ORDER
            if arty_so_:
                from .war import ARTY_KIT_ORDER
                kit_order_ = ARTY_KIT_ORDER
            for ac_, kit_ in sorted(kit_order_, key=not_players_airframe):
                if any(sq_.aircraft == ac_ and ledger.free[sq_.id] >= 2 and self._in_range(sq_.id, tx, ty, kit_) for sq_ in st.squadrons.values()):
                    s_ = next(s_ for s_ in slots if s_.role == Role.STRIKE)
                    s_.kit, s_.only = kit_, ac_
                    break
            else:
                if arty_so_:
                    raise NoPlayerSlot("no JSOW-capable squadron (F-16C, F/A-18C) free for the stand-off strike on the guns today")
                raise NoPlayerSlot("no stand-off-capable squadron (F-15E, F-16C, F/A-18C) free for the EWR strike today")
        tor_esc_ = False
        if (obj.type == ObjectiveType.STRIKE and obj.aim in ("", "RUNWAY", "SEAD") and not f117.is_job(obj)
                and not any(s_.kit for s_ in slots if s_.role == Role.STRIKE) and self._tor_cover(obj)):
            # S136 (XO 2026-11-20, run 2026-11-20_15-57-12: two F-16Cs with GBU-31s ran in alone on a Tor-covered runway and turned away): a plain-bomb strike (no stand-off kit: not the EWR strike, the SLAM
            # Standoff Strike, the F-15E's JSOW-C runway crater, the F-117A) under a live fixed Tor goes with a 4-jet SEAD escort, a 2-ship when only 2 jets are free, and waits when none is free
            slots = [s_ for s_ in slots if s_.role != Role.SEAD] + [Slot(Role.SEAD, TOR_ESCORT_JETS)]
            tor_esc_ = True
            pkg.extra["tor_escort"] = True
        pp = st.player

        player_idx, lead_service, psq = None, None, None
        if for_player and pp:
            psq = st.squadrons[pp.squadron_id]
            spec = AIRCRAFT[psq.aircraft]
            ok = [i for i, s in enumerate(slots) if s.role in spec.roles and self._slot_ok(psq.aircraft, s) and (not s.kit or psq.aircraft in KIT_JETS.get(s.kit, ())) and (not s.only or psq.aircraft == s.only)
                  and (not is_sweep(obj) or psq.aircraft in LONG_RANGE_A2A)                    # v0.41.15: no BVR sweep in an F-16 / F/A-18
                  and self._in_range(psq.id, tx, ty) and ledger.free[psq.id] >= 2]
            if obj.type == ObjectiveType.CAS and psq.aircraft not in HOG_KEYS and not self._hot:
                # v0.41.189 (XO): a quiet CAS job is the A-10Cs' job; a Viper / Hornet pilot is offered the CAS slot only when no A-10C squadron can fly it today
                hog_ = any(sq_.aircraft in HOG_KEYS and ledger.free[sq_.id] >= 2 and self._in_range(sq_.id, tx, ty) for sq_ in st.squadrons.values())
                if hog_:
                    ok = [i for i in ok if slots[i].role != Role.CAS]
            if not ok:
                raise NoPlayerSlot(f"{psq.name} cannot fly any role in: {obj.description}")
            def slot_preference(slot_index):
                return PLAYER_ROLE_PREFERENCE[slots[slot_index].role]

            player_idx = max(ok, key=slot_preference)
            if obj.type == ObjectiveType.CAS and psq.aircraft not in HOG_KEYS:      # v0.41.188: a Hornet / Viper pilot picking a CAS job flies the Maverick slot, not the escort
                cas_ = [i for i in ok if slots[i].role == Role.CAS]
                player_idx = cas_[0] if cas_ else player_idx
            lead_service = spec.service

        chosen = []                      # (slot, squadron, count, is_player)
        self.missing = 0
        for i, slot in enumerate(slots):
            sq = psq if i == player_idx else self._pick_squadron(slot, tx, ty, ledger, lead_service)
            want = min(slot.size, MAX_FLIGHT)
            if sq is None:
                self.short.append((slot.role.value, tx, ty))
                self.missing += want if slot.required else 0
                continue
            count = min(slot.size, MAX_FLIGHT, ledger.free[sq.id])
            count -= count % 2
            if slot.required:
                self.missing += max(0, want - count)                          # jets a required slot is short of (before the carrier's own cap on the player's flight)
            if i == player_idx and st.bases[sq.base_id].kind == BaseKind.CARRIER:
                count = min(count, CARRIER_PLAYER_FLIGHT_MAX)
            if count < 2:
                self.short.append((slot.role.value, tx, ty))
                continue
            ledger.free[sq.id] -= count
            lead_service = lead_service or AIRCRAFT[sq.aircraft].service
            chosen.append((slot, sq, count, i == player_idx))
        if not chosen:
            raise NoPlayerSlot("no squadron could fly this objective")
        if ewr_so_ and not any(sl_.kit for sl_, *_ in chosen):
            # S60: the slot's squadron was there when the kit was chosen; if its jets went to another slot, the EWR strike waits for another day (never a plain strike)
            for sl_, sq_, n_, _ in chosen:
                ledger.free[sq_.id] += n_
            raise NoPlayerSlot("no stand-off-capable squadron free for the EWR strike today")
        if obj.aim == "STANDOFF" and obj.type == ObjectiveType.STRIKE and not ewr_so_ and not any(sl_.kit == "SLAM" for sl_, *_ in chosen):
            # v0.41.298: no SLAM-ER Hornets free: the Standoff Strike waits for another day (a plain strike under that fighter cover is the loss it exists to avoid)
            for sl_, sq_, n_, _ in chosen:
                ledger.free[sq_.id] += n_
            raise NoPlayerSlot("no SLAM-ER-capable squadron free for the Standoff Strike today")
        if obj.aim == "STANDOFF" and obj.type in (ObjectiveType.DEAD, ObjectiveType.COUNTER_AIR) and not any(sl_.kit == "JSOW" for sl_, *_ in chosen):
            # v0.41.19: no JSOW jets free today: the Standoff DEAD waits for another day (the planner offers it again) rather than going without them
            for sl_, sq_, n_, _ in chosen:
                ledger.free[sq_.id] += n_
            raise NoPlayerSlot("no JSOW-capable squadron free for the Standoff DEAD today")
        if obj.type in (ObjectiveType.CAS, ObjectiveType.STRIKE) and (obj.aim == "SEAD" or tor_esc_) and not any(sl_.role == Role.SEAD for sl_, *_ in chosen):
            # v0.41.20: no HARM jets free: the CAS under a live SAM waits for another day rather than going in unescorted (no needless banzai)
            for sl_, sq_, n_, _ in chosen:
                ledger.free[sq_.id] += n_
            raise NoPlayerSlot("no SEAD flight free to escort the " + ("CAS" if obj.type == ObjectiveType.CAS else "strike") + " today")

        # support CAP: all four kinds (TKR_HVAACAP, HVAACAP, BASE_BARCAP, CARRIER_BARCAP) are planned in blue_barcap.py (per turn, per asset / area) and attached once the start times are known

        used, n = (names if names is not None else {}), 0     # names: the day's callsign counter, shared by every package that day
        for slot, sq, count, is_pl in chosen:
            n += 1
            cs = _next_callsign(st, sq, used)
            kit_ = slot.kit or ("CBU" if (obj.type == ObjectiveType.COUNTER_AIR and obj.aim not in ("SWEEP", "STANDOFF") and slot.role == Role.STRIKE and sq.aircraft in CBU_JETS) else "")
            pkg.flights.append(FlightPlan(f"{pkg.id}-f{n}", cs, slot.role, sq.id,
                                          sq.aircraft, count, sq.base_id,
                                          (_CA_JSOW_TASK if (kit_ == "JSOW" and obj.type == ObjectiveType.COUNTER_AIR) else None) or (_ARTY_KIT_TASK.get(kit_) if arty_so_ and slot.role == Role.STRIKE else None) or (_EWR_KIT_TASK.get(kit_) if ewr_so_ and slot.role == Role.STRIKE else None) or _KIT_TASK.get(kit_) or (_SO_SEAD_TASK if (obj.aim == "STANDOFF" and slot.role == Role.SEAD) else None) or (_ESC_TASK if slot.role == Role.ESCORT else None) or (_DEAD_TASK.get(slot.role) if obj.type == ObjectiveType.DEAD else None) or (_SETPIECE_TASK.get(slot.role) if pkg.extra.get("setpiece") else None) or _TASK[slot.role],
                                          is_pl, "", kit_, ""))
        n = self._strike_elements(pkg, obj, ledger, used, n, tx, ty, chosen, for_player)      # FOURSHIP: a second element when one group cannot cover the site
        if extra.get("setpiece"):
            self._raid_alert_flights(pkg, ledger, used, n)                 # RAIDALERT: the extra fleet pairs, after every slot of the setpiece
        pkg.support = self._support(pkg)
        pkg.jtac = obj.type in JTAC_OBJECTIVES
        return pkg

    def _strike_kit_bombs(self, aircraft):
        """FOURSHIP: (warhead, bombs per jet, label) of the airframe's stock STRIKE kit, `bomb_needs.kit_bombs`; None without bombs. The planner reads SQE's own
        tables: the mission reads XO's captured loadouts when there are some (judgment call: the planner's guess may then be off by a bomb or two)."""
        from . import bomb_needs
        from .loadouts import LoadoutLibrary
        if self._stock_loadouts is None:
            self._stock_loadouts = LoadoutLibrary()
        return bomb_needs.kit_bombs(self._stock_loadouts.for_role(aircraft, Role.STRIKE, ""))

    def _elements_destroy(self, lives, elements, spots=None, kinds=None) -> int:
        """FOURSHIP: how many buildings these strike flights destroy by the mission's plan (`bomb_needs.plan_element`, the person's flight first, as
        `StrikeTasks._package_bomb_plans` plans it). `elements` = [(aircraft, jets, person)]. TANKPAIR: `spots` / `kinds` (the site's layout) give the pair aims."""
        from . import bomb_needs
        left = list(lives)
        for aircraft, jets, person in elements:
            kit = self._strike_kit_bombs(aircraft)
            if kit is None:
                continue
            warhead, per_jet, _label = kit
            attackers = jets
            if person:
                attackers = jets - 1
            pairs = []
            if spots is not None:
                pairs = bomb_needs.pair_aims(spots, kinds, warhead)
            _ai_rows, _you_rows, left = bomb_needs.plan_element(left, warhead, per_jet, attackers, person, True, pairs)
        return bomb_needs.destroyed(left)

    def _strike_elements(self, pkg, obj, ledger, used, n, tx, ty, chosen, for_player) -> int:
        """FOURSHIP (XO 2026-12-06: "For cases where there are too many targets to be destroyed by aiming at clumps make a four-ship"; Q1/1: "Second AI element").
        Box probe CLUMP4: DCS cannot send the jets of ONE group at different buildings (group attack on: every jet bombs each task's building), so a site with more
        buildings than one group's plan destroys needs a second group with buildings of its own. Only a plain supply strike (aim "" or "SEAD", not the F-117A job)
        flown by JDAM jets (their AI bombs spread by need, `StrikeTasks._gbu_spread_tasks`):
        * the person's strike flight: when the plan leaves buildings standing, an AI pair of a JDAM squadron in range (his own squadron first, then the nearest)
          joins as the second element, when it destroys more. None free: nothing is added (the card shows what is not planned). Charged off the ledger.
        * an AI strike four-ship: split into two pairs (the second under the next callsign) when two groups destroy more than one. A tie keeps the four-ship.
        The second element is marked `element` 2 (it pushes `ELEMENT_GAP_S` after the first, mission_builder). -> the package's flight counter."""
        from .raid_spawns import SUPPLY_BUILDINGS, supply_parts
        from .loadouts import JDAM_JETS
        from . import bomb_needs
        if obj.type != ObjectiveType.STRIKE or obj.aim not in ("", "SEAD") or f117.is_job(obj):
            return n
        asset = self.state.assets.get(obj.target_id)
        if asset is None or asset.kind not in SUPPLY_BUILDINGS:
            return n
        parts = supply_parts(asset.kind, asset.variant)
        standing = 0
        if parts:
            standing = max(1, round(len(parts) * asset.health))       # as `_place_buildings` places them: the first ones of the list
        if standing < 2:
            return n
        kinds = []
        for part in parts[:standing]:
            kinds.append(part.id)
        lives = bomb_needs.site_lives(kinds)
        # TANKPAIR: where the buildings stand relative to each other (the site's layout; None when the layout has too few spots and the mission falls back to a ring)
        from .raid_spawns import SITE_LAYOUT
        layout = SITE_LAYOUT.get(asset.variant) or SITE_LAYOUT.get(asset.kind) or []
        spots = None
        if len(layout) >= standing:
            spots = layout[:standing]
        # the package's strike flights that spread their bombs, with their slots (chosen is in the same order as the flights made from it)
        strikers = []
        for position, (slot, _sq, _count, _is_pl) in enumerate(chosen):
            f = pkg.flights[position]
            if f.role != Role.STRIKE or f.tag or f.kit or f.aircraft not in JDAM_JETS:
                continue
            if self._strike_kit_bombs(f.aircraft) is None:
                continue
            strikers.append((f, slot))
        if not strikers:
            return n
        # the person's flight first, as the mission plans it
        ordered = []
        for f, slot in strikers:
            if f.is_player and for_player:
                ordered.insert(0, (f, slot))
            else:
                ordered.append((f, slot))
        elements = []
        for f, _slot in ordered:
            elements.append((f.aircraft, f.count, f.is_player and for_player))
        # the AI four-ships: two pairs when they destroy more than one group of four
        for position, (f, slot) in enumerate(ordered):
            if f.is_player or f.count != 4:
                continue
            split = elements[:position] + [(f.aircraft, 2, False), (f.aircraft, 2, False)] + elements[position + 1:]
            if self._elements_destroy(lives, split, spots, kinds) <= self._elements_destroy(lives, elements, spots, kinds):
                continue
            f.count = 2
            n += 1
            sq = self.state.squadrons[f.squadron_id]
            callsign = _next_callsign(self.state, sq, used)
            pkg.flights.append(FlightPlan(f"{pkg.id}-f{n}", callsign, Role.STRIKE, sq.id, sq.aircraft, 2, sq.base_id, f.task, False, "", "", "", 2))
            elements = split
        # the person's flight: an AI pair as the second element when buildings stay standing
        person = None
        for f, slot in ordered:
            if f.is_player and for_player:
                person = (f, slot)
        if person is None:
            return n
        pf, pslot = person
        before = self._elements_destroy(lives, elements, spots, kinds)
        if before >= standing:
            return n

        def own_squadron_then_nearest(sq):
            return (sq.id != pf.squadron_id, self._dist_nm(sq.id, tx, ty), sq.id)

        candidates = []
        for sq in self.state.squadrons.values():
            if sq.aircraft not in JDAM_JETS or Role.STRIKE not in AIRCRAFT[sq.aircraft].roles or not self._slot_ok(sq.aircraft, pslot):
                continue
            if ledger.free[sq.id] < 2 or not self._in_range(sq.id, tx, ty):
                continue
            candidates.append(sq)
        candidates.sort(key=own_squadron_then_nearest)
        for sq in candidates:
            if self._elements_destroy(lives, elements + [(sq.aircraft, 2, False)], spots, kinds) <= before:
                continue
            ledger.free[sq.id] -= 2
            n += 1
            callsign = _next_callsign(self.state, sq, used)
            pkg.flights.append(FlightPlan(f"{pkg.id}-f{n}", callsign, Role.STRIKE, sq.id, sq.aircraft, 2, sq.base_id, pf.task, False, "", "", "", 2))
            break
        return n

    def _raid_alert_flights(self, pkg: Package, ledger: Ledger, used: dict, n: int) -> None:
        """RAIDALERT (XO 2026-12-05 player rule, "for fun"): the carrier-raid setpiece gets `bombers.RAID_ALERT_BLUE_PAIRS` extra pairs (tag FLEET_ALERT), airborne from the start on stations
        between the carrier and the intercept point (`support_caps`). Crewed after every slot of the setpiece from what the ledger has left: the carrier's fighter squadrons first, then land squadrons
        that reach the station guess (`RAID_ALERT_BLUE_SHARE` of `RAID_IP_NEAR_NM` out on the raid's bearing); long-range fighters first, then the most free jets. Charged off the ledger like the
        package's own flights; the war sim counts them with the rest of the package (`war._resolve_raid`). Fewer jets: fewer pairs (the mission warns). Never the player's flight (tagged)."""
        from . import bombers
        from .routes import NM, RAID_IP_NEAR_NM, offset
        st = self.state
        level = max(1, min(3, int(getattr(self.d, "level", 1)))) if self.d is not None else 1
        want = bombers.RAID_ALERT_BLUE_PAIRS.get(level, 0)
        carrier = st.bases.get(pkg.objective.target_id)
        brg = (pkg.extra or {}).get("brg")
        if want <= 0 or carrier is None or brg is None:
            return
        sx, sy = offset(carrier.x, carrier.y, float(brg), bombers.RAID_ALERT_BLUE_SHARE * RAID_IP_NEAR_NM * NM)

        def long_range_then_free_then_id(sq):
            return (sq.aircraft not in LONG_RANGE_A2A, -ledger.free[sq.id], sq.id)

        carrier_squadrons, land_squadrons = [], []
        for sq in st.squadrons.values():
            if Role.CAP not in AIRCRAFT[sq.aircraft].roles or ledger.free[sq.id] < 2:
                continue
            if st.bases[sq.base_id].kind == BaseKind.CARRIER:
                carrier_squadrons.append(sq)
            elif self._in_range(sq.id, sx, sy):
                land_squadrons.append(sq)
        carrier_squadrons.sort(key=long_range_then_free_then_id)
        land_squadrons.sort(key=long_range_then_free_then_id)
        made = 0
        for sq in carrier_squadrons + land_squadrons:
            while made < want and ledger.free[sq.id] >= 2:
                ledger.free[sq.id] -= 2
                n += 1
                made += 1
                callsign = _next_callsign(st, sq, used)
                pkg.flights.append(FlightPlan(f"{pkg.id}-f{n}", callsign, Role.CAP, sq.id, sq.aircraft, 2, sq.base_id, _TAG_TASK["FLEET_ALERT"], False, "FLEET_ALERT", "", ""))

    def _land_raid_plan(self, number: int, obj):
        """Air raid on one of our airfields, a supply site, a garrison or friendly troops (raids.py): the raiders' field and type, how many, where they are going, the bearing they arrive on, and the escorts.
        v0.41.341 (Phase 5b): the plan was made when the raid was drawn and booked (`raids.plan_raid`, kept in `state.raids["booked"]` under the objective's id); this only hands it over, so the package is built
        from the very jets that were booked. No booking, no raid (None)."""
        bk = ((self.state.raids or {}).get("booked") or {}).get(obj.id)
        return None if bk is None else {k: v for k, v in bk.items() if k not in ("jets", "start", "turn")}

    def _raid_plan(self, number: int, obj=None):
        """Bomber raid on the fleet: bearing it arrives on, how many bombers, and escorts that can really reach (range-limited)."""
        st = self.state
        if obj is not None and obj.target_id in st.bases and st.bases[obj.target_id].kind != BaseKind.CARRIER:
            return self._land_raid_plan(number, obj)
        from . import bombers
        from . import fleet as _fleet
        cv = _fleet.carrier(st)
        dec = bombers.decide(st, self.d) if self.d is not None else {"mode": "hold"}
        if cv is None or dec["mode"] == "hold":
            return None
        rnd = random.Random(f"{st.campaign_id}:{st.day}:{number}:raid")
        stg_ = (st.raids or {}).get("bomber_stage") or {}
        brg_ = round(float(stg_["brg"]), 1) if (stg_.get("launch") == st.day and stg_.get("brg") is not None) else None      # v0.41.356 (Phase 10b part 1): the bearing is fixed when the raid is staged (the prep of the turn before needs it); an older stage keeps the seed by the raid's index
        bw_id = dec.get("tu_wing") or next(w.base_asset_id for w in st.enemy_air if "Tu_22M3" in w.types)      # B1: the lead bomber field of the raid (`bombers.decide`); a raid drawn from several fields names the partners in `pool` / `esc_pool`
        # v0.41.279 (XO 2026-11-04): back to a random 8 to 40 degrees. v0.41.275 pointed it at the bombers' field, but Mozdok lies ~213 nm from the carrier, just outside the
        # X-22's 208 nm reach: on the straight line only 30 to 50 nm of way in is left outside the ring, the SAM circles cover it, and the interceptors find no intercept point.
        # The dogleg is what gives blue the room. Probed (seed 3, L3): bearing 20 gives a lane for every interceptor, bearing 60 none.
        plan = {"brg": brg_ if brg_ is not None else bombers.raid_bearing(st, rnd), "bombers": dec["n"], "bomber_wing": bw_id,
                "escort_wing": dec["wing"], "escort_type": dec["type"], "escorts": dec["escorts"], "mode": dec["mode"]}
        for k_ in ("pool", "esc_pool", "first_leg"):                     # B1 (S46 keys): only when the raid is drawn from more than one bomber field; HANDOVER: "first_leg" = the own escorts out to the handover
            if dec.get(k_):
                plan[k_] = dec[k_]
        return plan

    def _pick_squadron(self, slot: Slot, tx, ty, ledger: Ledger, lead_service):
        """Prefer the lead's service; cross over only when sound (same-service option missing, or the other base is >=30% closer)."""
        obj0_ = self._ctx[0] if self._ctx else None
        sweep_ = obj0_ is not None and is_sweep(obj0_)            # v0.41.15: a Fighter Sweep flies long-range fighters only (F-15C, F-14)
        cands = [sq for sq in self.state.squadrons.values()
                 if slot.role in AIRCRAFT[sq.aircraft].roles and self._slot_ok(sq.aircraft, slot) and ledger.free[sq.id] >= 2 and self._in_range(sq.id, tx, ty, slot.kit)
                 and (not slot.kit or sq.aircraft in KIT_JETS.get(slot.kit, ())) and (not slot.only or sq.aircraft == slot.only) and (not sweep_ or sq.aircraft in LONG_RANGE_A2A)]
        if not cands:
            return None
        if slot.land:                                            # v0.41.256: the fleet raid's USAF share: land-based squadrons only, the lead's service does not matter; none reach = the usual pick
            land_ = [c for c in cands if self.state.bases[c.base_id].kind != BaseKind.CARRIER]
            if land_:
                cands, lead_service = land_, None
        # TARCAP and sweep: the long-range shooters (F-15C, F-14) first, F-16 / F/A-18 behind them. The package escort (v0.41.1) the other
        # way round: F-16 / F/A-18 first (it stays with the package and fights close), an F-15C / F-14 only when none is free.
        obj_ = self._ctx[0] if self._ctx else None
        escort = slot.role in (Role.ESCORT, Role.SWEEP) and obj_ is not None and not is_sweep(obj_)
        long_first = (slot.role in (Role.TARCAP, Role.ESCORT, Role.SWEEP) and not escort) or slot.land
        def key(sq):
            k = self._dist_nm(sq.id, tx, ty) - 40 * (ledger.free[sq.id] / max(1, sq.authorized))
            if long_first and sq.aircraft not in LONG_RANGE_A2A:
                k += A2A_SECONDARY_NM
            if escort and sq.aircraft in LONG_RANGE_A2A:
                k += A2A_SECONDARY_NM
            if sweep_ and sq.aircraft in SWEEP_LAST:
                k += A2A_SECONDARY_NM         # S45: a Fighter Sweep goes into red's fighters: an F-15C first, the Tomcat only when no Eagle squadron can fly it
            if slot.role == Role.CAS and (sq.aircraft not in HOG_KEYS) == (not getattr(self, "_hot", False)):
                k += CAS_JET_SWAY_NM         # v0.41.188: A-10Cs where the air is clear, F-16C / F/A-18C when red fighters reach the target
            return k
        if lead_service is None:
            return min(cands, key=key)
        same = [c for c in cands if AIRCRAFT[c.aircraft].service == lead_service]
        cross = [c for c in cands if AIRCRAFT[c.aircraft].service != lead_service]
        bs = min(same, key=key) if same else None
        bc = min(cross, key=key) if cross else None
        if bs and (not bc or self._dist_nm(bc.id, tx, ty) > 0.7 * self._dist_nm(bs.id, tx, ty)):
            return bs
        return bc or bs

    def _support(self, pkg: Package) -> list:
        lead = pkg.player_flight or next((f for f in pkg.flights if not f.tag), pkg.flights[0])
        lead_home = AIRCRAFT[lead.aircraft].home
        _sq = self.state.squadrons.get(getattr(lead, "squadron_id", ""))
        if _sq is not None and _sq.base_id in self.state.bases:           # v0.41.257: a carrier squadron moved to a land field (its ship sunk) recovers there
            lead_home = self.state.bases[_sq.base_id].kind
        awacs = AWACS_FOR[lead_home]          # E-2C for Navy leads (F-14 Link-4), E-3 for USAF leads
        from . import support_assets as sa_
        out = [SupportPlan("AWACS", awacs.dcs_class, awacs.label, awacs.altitude_ft, awacs.speed_kts)]
        methods: list = []
        # The lead flight first, the others keep their order.
        def not_lead(flight):
            return flight is not lead

        for f in sorted((f for f in pkg.flights if not f.tag), key=not_lead):
            m = AIRCRAFT[f.aircraft].refuel
            if m not in methods:
                methods.append(m)
        def _orbit(m):                       # S96: a tanker serving a Hog flies the Hog's own refuelling height and speed (it sat at 22,000 ft / 350 kt while the A-10C's profile says 15,000 / 270: the S93 run)
            sp = TANKER_FOR[m]
            alt, kts = sp.altitude_ft, sp.speed_kts
            for f in pkg.flights:
                if not f.tag and f.aircraft in TANKER_CAP_JETS and AIRCRAFT[f.aircraft].refuel == m:
                    pr = AIRCRAFT[f.aircraft].profile
                    alt, kts = min(alt, pr.aar_alt_ft), min(kts, pr.aar_kts)
            return sp, alt, kts
        t1, alt1, kts1 = _orbit(methods[0])
        out.append(SupportPlan("TANKER1", t1.dcs_class, t1.label, alt1, kts1, methods[0].value))
        if len(methods) > 1:
            t2, alt2, kts2 = _orbit(methods[1])
            out.append(SupportPlan("TANKER2", t2.dcs_class, "Arco" if t2.label == t1.label else t2.label,
                                   alt2, kts2, methods[1].value))
        elif lead_home == BaseKind.CARRIER and t1.dcs_class != RECOVERY_TANKER.dcs_class:      # v0.41.335: a probe jet's TANKER1 is already the S-3B
            r = RECOVERY_TANKER
            out.append(SupportPlan("TANKER2", r.dcs_class, r.label, r.altitude_ft, r.speed_kts,
                                   RefuelMethod.BASKET.value, from_carrier=True))
        return [x for x in out if sa_.up_for(self.state, x.dcs_class, pkg.start)]      # v0.41.87: only what has an aircraft on orbit while the package flies

    def assign_player(self, pkg: Package, flight_id: str | None = None):
        pp = self.state.player
        opts = pkg.player_options(pp.aircraft)
        if not opts:
            raise NoPlayerSlot("package has no flight your aircraft can fly")
        def flight_preference(flight):
            return PLAYER_ROLE_PREFERENCE[flight.role]

        chosen = (max(opts, key=flight_preference) if flight_id is None
                  else next((f for f in opts if f.id == flight_id), None))
        if chosen is None:
            raise NoPlayerSlot(f"{flight_id} is not a flight you can fly in this package")
        for f in pkg.flights:
            f.is_player = f is chosen
        _sq = self.state.squadrons.get(getattr(chosen, "squadron_id", ""))
        if (self.state.bases[_sq.base_id].kind if _sq is not None else AIRCRAFT[chosen.aircraft].home) == BaseKind.CARRIER:
            chosen.count = min(chosen.count, CARRIER_PLAYER_FLIGHT_MAX)
        pkg.support = self._support(pkg)
        return chosen


def target_point(state: CampaignState, obj: Objective):
    if obj.type in _FLEET:
        b = state.bases[obj.target_id]
        return b.x, b.y
    a = state.assets[obj.target_id]
    return a.x, a.y


def packages_linked(state: CampaignState, p1: "Package", p2: "Package", km: float = 45.0) -> bool:
    """Same general area: targets within ~45 km of each other, or covered by the same SAM cluster (asset.defended_by), or one is the
    SAM site that defends the other's target. Fleet objectives are never linked."""
    if p1.objective.type in _FLEET or p2.objective.type in _FLEET:
        return False
    a, b = state.assets[p1.objective.target_id], state.assets[p2.objective.target_id]
    if math.hypot(a.x - b.x, a.y - b.y) <= km * 1000:
        return True
    if a.id in b.defended_by or b.id in a.defended_by:
        return True
    return bool(set(a.defended_by) & set(b.defended_by))


def folded_n_def(package, extras, pct: int = 100) -> int:
    """Enemy fighters for a mission with folded packages: the biggest package's need plus pct% of every other package's need."""
    needs = sorted([package.n_def] + [x.n_def for x in extras], reverse=True)
    return needs[0] + int(round(sum(needs[1:]) * max(0, pct) / 100.0))
