"""Session: the single API the GUI (and the smoke test) talk to. No Qt in here."""
from __future__ import annotations
import copy
import json
import math
import re
import random
import time
from datetime import datetime
from pathlib import Path

from . import CAMPAIGN_EXT, campaign_files, narrative
from .aircraft import AIRCRAFT, STRIKE_CONDITIONAL
from .debrief import Manifest, apply_debrief, read_state_file, tally
from .difficulty import get as get_difficulty
from .jobfit import TurnFit
from .loadouts import LoadoutLibrary
from .merging import Merging
from .models import SEAD_AIMS, AssetKind, BaseKind, Objective, ObjectiveType, Role
from . import airwings, barcap as barcap_, clock, companion_program, fraction, detection, raids, redair, refit, sams, ground, support_assets, tempo, war_facts
from . import timeofday as _tod
from .mission_builder import MissionBuilder, MissionOptions
from .options import options_from_settings
from .sead_timing import SeadTiming
from .packages import AI_ONLY, ai_only, carrier_raid, Ledger, NoPlayerSlot, Package, PackageBuilder

from .scenario import new_campaign
from . import theatres
from .settings import AppSettings
from .state import CampaignState, SaveIncompatible, content_mark, file_mark, file_stamp, log_parts
from .war import ObjectivePlanner, SUPPRESS_TURNS, WarSimulator, after_sites, update_status



SAM_WAVE_GAP_MIN = 5         # v0.41.367 (S20 Phase 2, XO 2026-11-11, Falcon BMS style): the SEAD-stage groups of a turn go in at least this many minutes apart, nearest first. Judgment call: no public figure (long enough that each group's HARM shots and SAM reactions are separate, short enough that the turn's waves stay one fight)
SEAD_SYNC_KM = 60            # SEAD packages whose targets are this close together are synchronised (the same ground, the same defence)
SEAD_SYNC_ON = True          # off only in tests that need an unsynchronised day (the merge-underway case)
SWEEP_AREA_KM = 60           # packages whose targets are this close together share one Fighter Sweep
RAID_PREP_LEAD_MIN = 20      # v0.41.305 (XO 2026-11-05): the SEAD / Standoff DEAD packages that open the fleet-defence lane start this long before the raid package (the plan doc measured about 20 min from launch to homebound HARMs; judgment call, tune)
SWEEP_LEAD_MIN = 10          # the sweep starts this much ahead of the first package it covers
PACKAGES_PER_TURN = {1: (2.0, 0.5), 2: (3.0, 1.0), 3: (3.0, 1.0)}      # S25: doubled for 4-hour turns (was {1: (1.0, 0.25), 2: (1.5, 0.5), 3: (1.5, 0.5)}) # v0.41.338 (campaign rules plan Phase 4; it replaces PACKAGES_PER_DAY 14): packages planned per TURN by level, (day turn, night turn). A fraction is a seeded
                             # chance of one more. Judgment calls: the plan's section 6 starting points (toy-model tempo, L3 about 50:50); L1 is demand-limited anyway; tune in Phase 13
DAY1_EXTRA = 2               # S25: was 1 (Day 1 has half the turns now) # every day turn of Day 1 plans this many more packages ("day 1 is brutal", XO's notes; the plan's value, judgment call)

# v0.41.345 (scaled tasking, Phase B): the day turn's package count follows the free strike pairs (`Session._turn_rate`); PACKAGES_PER_TURN stays the fallback for a caller with no ledger. Source for all four: Phase A probe 2026-11-10, judgment calls
PAIRS_PER_PACKAGE = 5.7      # pairs a strike / DEAD / CAS package uses, escorts, TARCAP and SEAD included (Phase A: STRIKE 4.5 to 6.0, DEAD 6.4 to 7.0, CAS 5.3 to 5.8)
TASK_SHARE = {1: 0.6, 2: 0.6, 3: 0.9}      # the share of the free strike pairs a turn commits (the rest waits for refit). S25 doubled it for 4-hour turns (was {1: 0.3, 2: 0.3, 3: 0.45}); L3 0.9 is far above Phase A's guard of 0.5 (above it short slots rose): watch the short slots
N_MIN = 1                    # a day turn plans at least one package, so the player always has something to fly
N_MAX = {1: 4, 2: 8, 3: 8}   # S25: doubled for 4-hour turns (was {1: 2, 2: 4, 3: 4}) # safety cap (Phase A: at 5 folded packages one mission reached 44 to 50 jets); L1 is pool-limited anyway
NIGHT_FACTOR = {1: 0.25, 2: 0.33, 3: 0.33}      # a night turn (night ops on) plans this share of a day turn's count: the old night_r / day_r of PACKAGES_PER_TURN (not measured in Phase A, probed in B+C)
STRIKE_ROLES = frozenset({Role.STRIKE, Role.SEAD, Role.CAS})      # squadrons whose pairs the package count is made from
RETASK_TURNS = 1             # S25: was 2 (same 4 hours) # a target hit in the last this-many turns is not planned again unless its health has dropped since (the plan's value, judgment call)
REFILL_EXTRA = 16            # S16a (XO 2026-11-23): when the turn's named jobs cannot all be crewed, the planner is asked for this many more candidates than the rate. Judgment call: the probe (`probes/s16/why_drop.py`) shows 3 to 5 named jobs dropped a turn
REFILL_MAX_TRIES = 12        # ...and at most this many of them are tried per build pass (a try that fails costs one failed build, no jets); judgment call, the same size as the drops the probe measured
PLAYER_EXTRA_JOBS = 4        # a day turn with no job for your squadron (while it has a ready pair) may add up to this many of the planner's next-best jobs, one at a time, until one fits (judgment call)
RETASK_KEEP_TURNS = 4        # S25: was 8 (same 16 hours) # ...and the hit record is kept this long (bookkeeping only)
MAX_NIGHT_TURNS = 6          # S25: was 12; a loop bound for the night auto-resolution (a night is three turns), never a game rule
LATE_SEAD_MIN = 15           # launch option --late-sead: SEAD-stage packages go in this much later, so the DEAD stage (10 min behind) arrives
                             # about 5 min ahead of them and reaches its gate with the radars still up: it holds (HOLD_S = 12 min) and goes in once
                             # the late SEAD blinds the site. A test of the hold; it changes that day's plan in the save.

# S150: the sort keys this module uses (they were lambdas)
def _modified_time(path):
    return path.stat().st_mtime


def _first_two(row):
    return (row[0], row[1])


def _largest_group_first(group):
    return (-len(group), group[0])


def _package_number(package):
    return package.number


def _largest_second_first(row):
    return -row[1]


def _hm(start: str) -> int:
    """A package's "HH:MM" start as minutes since midnight."""
    return int(start[:2]) * 60 + int(start[3:5])


def _fmt_hm(m: int) -> str:
    """Minutes since midnight as "HH:MM" (clamped to the day)."""
    m = max(0, min(23 * 60 + 59, int(m)))
    return f"{m // 60:02d}:{m % 60:02d}"


class Session(Merging, SeadTiming):
    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.state: CampaignState | None = None
        self.path: Path | None = None
        # what happened to the campaign file, for whoever shows it (the window; Session itself shows nothing)
        self.unsaved = ""                                     # why the last save failed; "" = the disk has what is in memory
        self.save_failures = 0                                # one more for every failed save
        self.moved_to: Path | None = None                     # a save went to a new file: another program had changed ours
        self.copied_from = None                               # (kept file, the copy that was opened in its place)
        self._on_disk = None                                  # (path, `file_mark`) of the file as this session last read or wrote it
        self._announce_results = False                        # accepted results that no save holds yet: the companion program waits for one
        self.last_build = None
        self.options = MissionOptions()
        self.full_map = False                                 # launch option --full-map: no restrictions, every site, garrison, column and planned patrol is built (a stress test)
        self.ai_test = False                                  # launch option --ai-test: your own flight is built as an AI flight (see run() in gui/app.py)
        self.late_sead_min = 0                                # launch option --late-sead: SEAD-stage packages go in LATE_SEAD_MIN later (forces the DEAD hold; a test)
        self.loadouts = LoadoutLibrary(Path(settings.sqe_dir) / "loadouts.json" if settings.dcs_saves else None)

    # ---- persistence ---------------------------------------------------------------------------
    @property
    def d(self):
        return get_difficulty(self.state.level)

    def campaigns_dir(self) -> Path:
        return self.settings.sqe_dir

    def list_campaigns(self) -> list:
        d = self.campaigns_dir()
        return sorted(d.glob(f"*{CAMPAIGN_EXT}"), key=_modified_time, reverse=True) if d.exists() else []

    def new(self, name: str, aircraft: str, level: int, seed: int | None = None, start_date: str | None = None, night_ops: bool = True,
            squadron: str | None = None, theatre: str = "caucasus", tactical_edge: bool = False, tactical_edge_decay: bool = False,
            a10_variant: str | None = None, f14_variant: str | None = None, link16: bool | None = None, supercarrier: bool = False) -> None:
        previous = self._hold()
        try:
            theatres.use(theatre)
            # CAMPAIGNPAGE: the file is `<safe name>_<campaign id>.sqe`; a path that is taken means another campaign (and so another id), never a write over it
            for _attempt in range(20):
                state = new_campaign(name, aircraft, level, theatre=theatre, seed=seed, start_date=start_date, night_ops=night_ops, player_squadron=squadron,
                                     a10_variant=a10_variant, f14_variant=f14_variant, link16=link16, supercarrier=supercarrier)          # S103a: Era Equipment (None = the theatre's era values)
                path = campaign_files.new_campaign_path(self.campaigns_dir(), name, state.campaign_id)
                if not path.exists():
                    break
            else:
                raise FileExistsError(f"No free file name for the campaign in {self.campaigns_dir()}")
            state.created = datetime.now().isoformat(timespec="seconds")
            self.state, self.path = state, path
            self._begin_campaign(tactical_edge, tactical_edge_decay)
        except BaseException:
            self._put_back(previous)                  # the campaign that was open stays open
            raise
        companion_program.start(self.settings, companion_program.CAMPAIGN_CREATED, self.path)

    def _begin_campaign(self, tactical_edge: bool, tactical_edge_decay: bool) -> None:
        """The first planning of a new campaign and its first save."""
        self.state.ground["tactical_edge"] = bool(tactical_edge)                                          # S88 R3: the two Tactical Edge switches belong to the campaign (they were app settings copied in on every open)
        self.state.ground["tactical_edge_decay"] = bool(tactical_edge and tactical_edge_decay)            # v0.41.208: the decay needs the edge
        clock.use(self.state.start_hour)
        self.plan_day()
        if self.state.status == "ACTIVE" and not self.state.night_ops and clock.is_night_turn(self.state.turn):       # S90 J5b: a campaign that starts at night (Syria 00:00) with night ops off: the night turns are resolved without you, as they are every other night
            sim = self._sim(self._rng(46 + 1000 * self.state.turn))
            for _ in range(MAX_NIGHT_TURNS):
                if self.state.status != "ACTIVE" or not clock.is_night_turn(self.state.turn):
                    break
                _res, nbook = self._resolve_turn(sim)
                self._tick(self._sorties(nbook), sim)
        self.save(new=True)

    def _hold(self) -> tuple:
        """What belongs to the open campaign, set aside while another takes its place."""
        held = (self.state, self.path, self.unsaved, self._on_disk, self._announce_results)
        self.unsaved, self._on_disk, self._announce_results = "", None, False
        return held

    def _put_back(self, previous) -> None:
        """A new campaign or an open failed: the campaign from before is the open one again, with its theatre and clock."""
        self.state, self.path, self.unsaved, self._on_disk, self._announce_results = previous
        if self.state is not None:
            theatres.use(self.state.theatre)
            clock.use(self.state.start_hour)

    def open(self, path) -> None:
        """Open a campaign. Raises SaveIncompatible (never a raw traceback) when it cannot be read; the campaign that was open stays open.
        A file in `backups` or `deleted` is never played in: a copy of it in the campaign folder is opened (`copied_from`)."""
        if not (self.settings.dcs_saves and campaign_files.is_kept_copy(path, self.campaigns_dir())):
            self._open_file(path)
            return
        copy = campaign_files.copy_out(path, self.campaigns_dir())
        try:
            self._open_file(copy)
        except BaseException:
            copy.unlink(missing_ok=True)              # our own copy; the file it was made from is untouched
            raise
        self.copied_from = (Path(path), copy)

    def _open_file(self, path) -> None:
        try:
            mark = file_mark(path)                    # before the load: a change in between is then seen at the next save
        except OSError:
            mark = None                               # the load says what is wrong with it
        loaded = CampaignState.load(path)
        last_campaign = self.settings.last_campaign
        prev = self._hold()
        if mark is not None:
            self._on_disk = (str(Path(path)), mark)
        try:
            self._open_loaded(loaded, path)
        except (SaveIncompatible, OSError):           # a file that cannot be written is not an old format: it is shown as what it is
            self._put_back(prev)
            self.settings.last_campaign = last_campaign
            raise
        except Exception as e:
            self._put_back(prev)
            self.settings.last_campaign = last_campaign
            raise SaveIncompatible(loaded.to_dict() if loaded is not None else {}, "older", f"{type(e).__name__}: {e}") from e

    def backup_incompatible(self, path) -> Path:
        """Copy a save this build cannot open into the backups folder (the original is not touched). -> the copy's path."""
        import re as _re, shutil as _sh, time as _t
        src = Path(path)
        b = self.settings.backups_dir
        b.mkdir(parents=True, exist_ok=True)
        dst = campaign_files.free_path(b, f"{_re.sub(r'[^A-Za-z0-9_-]+', '_', src.stem)}_old_{_t.strftime('%Y%m%d_%H%M')}{CAMPAIGN_EXT}")
        _sh.copy2(src, dst)
        return dst

    def _open_loaded(self, loaded, path) -> None:
        self.state = loaded
        theatres.use(self.state.theatre)
        clock.use(self.state.start_hour)                 # S90 J5b: this campaign's Day 1 hour (an old save: 8)
        self.path = Path(path)
        self.settings.last_campaign = str(path)
        try:
            self.settings.save()
        except OSError:
            pass
        from .scenario import snap_assets_to_land
        moved = snap_assets_to_land(self.state)          # older campaigns generated some sites in the sea
        if moved:
            self.state.note(f"{moved} enemy sites that were placed in the water have been moved onto land.")
        before = set(self.state.blue_sams or {})
        sams_added = sams.ensure_blue_sams(self.state)   # S146: an opened save gets its missing blue sites at once (a finished or mid-day save too)
        if sams_added:
            for sid in sorted(set(self.state.blue_sams) - before):
                self.state.note(f"{self.state.blue_sams[sid].name} has been added.")
        st_ = self.state
        if st_.status == "ACTIVE" and (st_.raids or {}).get("day") != st_.day:                 # the day was never begun (a new save, or one from before the day counter): begin it and plan this turn
            self.plan_day()
        elif st_.status == "ACTIVE" and (st_.raids or {}).get("planned_turn") != st_.turn:      # v0.41.338: a save from before per-turn planning holds a whole-day plan: this turn is planned again (it is the only one that is kept)
            self.plan_turn()
        else:
            self.refresh_weather()                       # old saves, or the weather setting changed since
        if moved or sams_added:
            self.save()

    def save(self, path=None, new: bool = False) -> None:
        """Save the open campaign (`new`: the first save of a new one, which never writes over a file). A file that another program changed since
        this session last read or wrote it is not written over: the campaign goes to a new file beside it (`moved_to`). Raises OSError when nothing
        could be written; `unsaved` then says why until a save succeeds."""
        if path:
            self.path = Path(path)
        try:
            target = self.path
            beside = False
            if not new and self._changed_on_disk():
                wanted = campaign_files.new_campaign_path(self.path.parent, self.state.name, self.state.campaign_id)
                target = campaign_files.free_path(self.path.parent, wanted.name)
                beside = True
            mark = self.state.save(target, backups_dir=self.settings.backups_dir, new=new or beside)
        except OSError as error:
            self.save_failures += 1
            self.unsaved = error.strerror or str(error)
            raise
        if beside:
            self.path = target
            self.moved_to = target
        self.unsaved = ""
        self._on_disk = (str(self.path), mark)
        self.settings.last_campaign = str(self.path)
        try:
            self.settings.save()
        except OSError:
            pass
        if self._announce_results:
            self._announce_results = False
            companion_program.start(self.settings, companion_program.RESULTS_ACCEPTED, self.path)

    def _changed_on_disk(self) -> bool:
        """Is the file at `path` another one than this session last read or wrote? A file that is gone is simply written again."""
        if self._on_disk is None or self._on_disk[0] != str(self.path):
            return False
        stamp, content = self._on_disk[1]
        try:
            now = file_stamp(self.path)
            if now == stamp:
                return False                          # untouched: the file is not even read
            if content_mark(self.path) != content:
                return True
        except FileNotFoundError:
            return False
        self._on_disk = (str(self.path), (now, content))          # only its time was touched
        return False

    def _keep_saved(self) -> None:
        """The save at the end of an action. A file that cannot be written must not lose the action: it stays in memory, `unsaved` says why."""
        try:
            self.save()
        except OSError:
            pass

    # ---- planning --------------------------------------------------------------------------------
    def _rng(self, salt: int = 0) -> random.Random:
        return random.Random(int(self.state.campaign_id, 16) % 10_000_019 + self.state.turn * 101 + salt)      # v0.41.338 (Phase 4): by the turn, a day plans 12 times

    def plan_day(self) -> list:
        """Plan from scratch: the day's start (`_begin_day`) and this turn's tasking (`plan_turn`). A new campaign and tools call this; `Session._tick` calls the two halves itself."""
        self._begin_day()
        return self.plan_turn()

    def _day_turns(self) -> list:
        """The turns of today from now on in which something can be planned: every turn with night ops on, the day turns with them off (a night turn is resolved without you, `advance_turn`)."""
        st = self.state
        return [t for t in range(st.turn, clock.first_turn(st.day + 1)) if st.night_ops or not clock.is_night_turn(t)]

    def _begin_day(self) -> None:
        """What is decided once a day (v0.41.338, Phase 4; it was the first half of `plan_day`): the garrisons and sites a day needs, the fleet and carrier, red's air tasking shell, the carrier
        raid (it gets a turn of its own here: `plan_turn` offers it then; the land raids are drawn turn by turn, v0.41.341). Blue's standing patrols, the guards and the AWACS / tanker windows start the day empty and are planned turn by turn (`plan_turn`, Phase 4b)."""
        st = self.state
        from . import threatmap as _tm
        _tm.set_ramp_lead(bool(getattr(self.settings, "hot_ramp_scrambles", False)))      # v0.41.92: planning keep-outs use the same scramble circles as the build
        from . import ground
        ground.ensure_blue_garrisons(st)                # older saves: a friendly garrison at every airfield
        ground.ensure_forward_garrisons(st)             # v0.41.102: a forward garrison for each side in every sector (older saves too)
        ground.ensure_artillery(st)                     # S233d: red's guns behind each sector (older saves too)
        sams.ensure_blue_sams(st)                       # v0.41.62: blue's three air-defence sites at every airfield (older saves: from the field's `defense`)
        from . import carrier_pos, fleet as _fleet
        for _ln in _fleet.step(st):                     # v0.41.257: a sunk carrier comes back as new on its day; sunk escorts are replaced
            st.note(_ln)
        from . import bombers as _bmb
        _lapsed = _bmb.call_off_lapsed(st)              # RAIDLAPSE backstop: yesterday's staged raid neither flew nor was called off: called off now, never silent
        if _lapsed:
            st.note(_lapsed)
        _off = _bmb.cancel_if_cut(st)                   # S116: a staged raid whose bomber field is cut or destroyed is called off (the fleet then sails back below)
        if _off:
            st.note(_off)
        _cv = None if _fleet.sunk(st) else carrier_pos.update(st)      # v0.41.159: the fleet repositions once a day, along the front and clear of the red airfields
        if _cv:
            st.note(_cv)
        redair.begin_day(st)                            # the enemy's air tasking: the day's shell (v0.41.340, Phase 5a: its patrols and sweeps are planned per turn, `plan_turn`)
        turns = self._day_turns()
        pick = self._rng(72)                            # which turn the carrier raid goes in (seeded: the same campaign gives the same day)
        # the carrier raid (bombers.decide is pure, so the planner and the raid plan agree): a staged raid is noted the day red decides it (and makes today the warning day,
        # when only the guards change); a raid that launches today gets one turn of the day, the only turn `ObjectivePlanner.plan` looks at it
        bomber_turn = None
        fleet_ = _fleet.carrier(st)
        if fleet_ and self.d.bomber_policy != "none":
            from . import bombers
            # S232: the runway crews repair a cut field by a set turn; red decides for the first turn of the day a bomber field is open, and flies only in open turns
            open_turns = []
            for turn_ in turns:
                if bombers.bomber_wings(st, turn_):
                    open_turns.append(turn_)
            decide_turn = None
            if open_turns:
                decide_turn = open_turns[0]
            relief_old = bombers.pick_relief(st)        # HANDOVER: a stage from an older save gets its relief before today's call
            if relief_old:
                st.note(relief_old)
            dec = bombers.decide(st, self.d, decide_turn)
            short_ = bombers.call_off_short(st, dec)     # RAIDLAPSE: the staged raid is off today for want of bombers or escorts: called off out loud now
            if short_:
                st.note(short_)
            elif dec["mode"] == "hold":
                had_ = (st.raids or {}).get("bomber_stage")
                bombers.note_stage(st, dec)
                now_ = (st.raids or {}).get("bomber_stage")
                if now_ is not None and now_ is not had_ and int(now_.get("launch", -1)) >= st.day:      # S115: the raid was staged just now: the intelligence pickup, and the fleet runs out of the bombers' reach
                    st.note(bombers.intel(st)["log"])
                    _run = carrier_pos.evade(st)
                    if _run:
                        st.note(_run)
            else:
                stg_t = ((st.raids or {}).get("bomber_stage") or {})
                stg_t = stg_t.get("turn") if stg_t.get("launch") == st.day else None      # v0.41.356 (Phase 10b part 1): the launch turn was drawn when the raid was staged (the turn before it plans the prep); an older stage has none: drawn now
                bomber_turn = stg_t if stg_t in open_turns else (pick.choice(open_turns) if open_turns else st.turn)
            relief_line = bombers.pick_relief(st)       # HANDOVER: a raid staged just now, the fleet has sailed: if the bomber fields' own escorts cannot reach it, fighters of a field that can are held to take over (once per stage)
            if relief_line:
                st.note(relief_line)
        keep = {k: v for k, v in (st.raids or {}).items() if k in ("carry", "sead_fail", "bomber_days", "bomber_stage", "bomber_off", "deck_out_to", "retask", "credit", "credit_in", "f117_last", "opening_strike", "carry_frac", "cover_learn", "red_cover_learn")}      # S104c: + the F-117A cooldown clock (`f117.cooling`); S104d: + the opening strike's record (`f117.returning`)
        st.raids = {**keep, "day": st.day, "surprise": 0, "surprise_by": {}, "carry": [], "bomber_turn": bomber_turn, "booked": {}}      # v0.41.341 (Phase 5b): the day's raids are drawn turn by turn in `plan_turn` (`raids.turn_raids`); "surprise" adds up the unwarned ones nobody flew, settled overnight
        bc = barcap_.ensure(st)                          # the day's BARCAP areas (made once a day); the standing patrols, guards and the AWACS / tanker windows are planned turn by turn (`plan_turn`, Phase 4b)
        bc["blue_flights"], bc["blue_cover"], bc["support_flights"], bc["blue_committed"] = [], {}, {}, []

    def _turn_rate(self, turn: int, ledger=None) -> float:
        """How many packages this turn plans (a fraction is a seeded chance of one more). With the turn's ledger (v0.41.345, scaled tasking Phase B): the free strike / SEAD / CAS pairs
        (`room(sid, NWAVES) // 2`, after the hold, the support windows and the standing patrols) x TASK_SHARE / PAIRS_PER_PACKAGE, kept between N_MIN and N_MAX, plus DAY1_EXTRA on Day 1; a night
        turn (night ops on) plans NIGHT_FACTOR of that, no N_MIN. With no ledger (old callers, tools): PACKAGES_PER_TURN by level and day / night, as before."""
        st = self.state
        lvl = max(1, min(3, int(st.level)))
        night = clock.is_night_turn(turn)
        if ledger is None:
            day_r, night_r = PACKAGES_PER_TURN[lvl]
            return night_r if night else day_r + (DAY1_EXTRA if st.day == 1 else 0)
        pairs = sum(ledger.room(sid, _tod.NWAVES) // 2 for sid, q in st.squadrons.items() if AIRCRAFT[q.aircraft].roles & STRIKE_ROLES)
        r = pairs * TASK_SHARE[lvl] / PAIRS_PER_PACKAGE
        if night:
            return max(0.0, min(N_MAX[lvl], r) * NIGHT_FACTOR[lvl])
        return max(float(N_MIN), min(float(N_MAX[lvl]), r)) + (DAY1_EXTRA if st.day == 1 else 0)

    def _retask_skip(self) -> set:
        """The re-tasking rule: a target hit within the last RETASK_TURNS turns is not planned again unless its health has dropped below what it was after that hit
        (`st.raids["retask"]`: target id -> [turn, health after], written by `_retire`)."""
        st = self.state
        out = set()
        for tid, (t, h) in ((st.raids or {}).get("retask") or {}).items():
            a = st.assets.get(tid)
            if a is not None and st.turn - t <= RETASK_TURNS and a.health >= h - 1e-6:
                out.add(tid)
        return out

    def _day_names(self) -> dict:
        """The day's callsign counter, seeded from every flight of the packages already resolved today, so a later turn never reuses 'Viper 1' (a returning flight shown as a ruin keeps its name)."""
        names = {}
        for d in self.state.plan_done or []:
            for f in d.get("flights", []):
                nm, _, no = (f.get("callsign") or "").rpartition(" ")
                if no.isdigit():
                    names[nm] = max(names.get(nm, 0), int(no))
        return names

    def _build_wave(self, pb, o, i: int, ledger, fps: tuple, names: dict, waves: tuple | None = None) -> tuple:
        """Build one objective's package in the first wave that crews it (Phase 4; S110: four waves): wave 1 draws on the jets that are ready now, a later wave on those plus the jets whose refit
        ends by its opening (`Ledger` tiers). `waves` = the waves to try in order (default all, from wave 1; a job meant for a later wave starts there). A package with a required slot short in
        a wave is tried in the next one and goes there when that is better; ties keep the earlier wave. A wave after the first try that adds no jets (an empty tier) is skipped: nothing new to crew with.
        -> (package, wave) or (None, 0). The ledger, the shortfall list and the callsign counter are touched only by the attempt that is kept."""
        tries = []
        waves = tuple(range(1, _tod.NWAVES + 1)) if waves is None else tuple(waves)
        waves = tuple(w for k, w in enumerate(waves) if k == 0 or ledger.adds(w))          # nothing comes ready for that wave: no better attempt there
        n0, names0 = len(pb.short), dict(names)
        for w in waves:
            view = ledger.view(w)
            pkg = None
            for fp in fps:
                try:
                    pkg = pb.build(o, i, view, for_player=fp, names=names)
                    break
                except NoPlayerSlot:
                    continue
            sh = pb.short[n0:]
            del pb.short[n0:]
            after = dict(names)
            names.clear()
            names.update(names0)
            if pkg is None:
                continue
            tries.append((pb.missing, w, pkg, view, sh, after))
            if pb.missing == 0:
                break
        if not tries:
            return None, 0
        miss, w, pkg, view, sh, after = min(tries, key=_first_two)
        ledger.settle(view, w)
        pb.short.extend(sh)
        names.clear()
        names.update(after)
        pkg.extra["wave"] = w
        return pkg, w

    def _follow_wave(self, objective, built: list) -> int:
        """The earliest wave the refill may build this job in. A follow job (a strike or CAS behind the SEAD of long-reach sites) needs the SEAD or
        standoff package of every site it waits on, as `_drop_orphan_followers` does: it may start in the latest of their waves; 0 = one is
        missing. Any other job: 1."""
        wave = 1
        for site in after_sites(objective):
            asset = self.state.assets.get(site)
            if asset is None or asset.destroyed:
                continue
            site_wave = 0
            for package in built:
                if package.objective.type == ObjectiveType.DEAD and package.objective.aim in SEAD_AIMS and package.objective.target_id == site:
                    site_wave = package.extra.get("wave", 1)
            if site_wave == 0:
                return 0
            wave = max(wave, site_wave)
        return wave

    def plan_turn(self) -> list:
        """The tasking order of THIS TURN (v0.41.338, Phase 4; the second half of the old `plan_day`): a few jobs from `ObjectivePlanner` (PACKAGES_PER_TURN), the day's raids that
        belong to this turn, crewed from the squadrons' ready jets in four launch waves, an hour apart (`Ledger`, `turn_times`; S110). `state.plan` holds only this turn's packages. -> the packages."""
        st = self.state
        turn = st.turn
        t0 = clock.minute(turn) - clock.day_start_minute(st.day)             # the turn's first minute of today
        st.raids["planned_turn"] = turn
        if self.d.bomber_policy != "none":
            from . import bombers as _bmb
            called_off = _bmb.raid_turn_check(st, self.d, turn, self._day_turns())      # RAIDLAPSE: the carrier raid's turn with its runway cut again: it waits for the next open turn of the day, or is called off out loud
            if called_off:
                st.note(called_off)
        st.raids["sead"] = {}                                                # the SEAD dice are cast per turn (`_cast_sead`)
        st.raids["booked"] = {}                                              # v0.41.341 (Phase 5b): this turn's raids and the red jets they book (`raids.plan_raid`), filled below
        st.plan = []
        if st.barcap is not None:
            st.barcap["blue_committed"] = []                                 # per turn (Phase 4b): the standing patrols already sent to refit this turn, by `squadron:callsign`
        if clock.is_night_turn(turn) and not st.night_ops:                   # a night turn with night ops off is resolved without you: nothing is planned in it
            self._set_surprise(turn, raids.turn_raids(st, self.d, self._rng(71), turn, planned=False)[1])      # ...but red still draws its raids: each is a surprise, settled overnight
            self.refresh_weather()
            return []
        from . import threatmap as _tm
        _tm.set_ramp_lead(bool(getattr(self.settings, "hot_ramp_scrambles", False)))
        redair.plan_turn(st, self.d, turn, t0, self._rng(91))            # v0.41.340 (Phase 5a): red plans this turn's patrols and sweeps FIRST, from its own ready fighters (blue's sweeps and the mission read its flights)
        warned, n_unbuilt = raids.turn_raids(st, self.d, self._rng(71), turn)      # v0.41.341 (Phase 5b): then this turn's raids, booked from the jets the patrols and the reserve left (a raid is a package of the turn)
        psq = st.player.squadron_id if st.player else None
        from . import blue_barcap
        t_abs = clock.minute(turn)

        from . import carrier_hit
        base_L = Ledger(st, t_abs=t_abs)                                   # the turn's jets: wave 1 = ready now, each later wave adds what finishes its refit by its opening (a tier)
        from . import reserve as _res                                       # v0.41.340 (Phase 5a): the reaction reserve comes off the fighter / multirole squadrons BEFORE the patrols and packages draw on the ledger
        if st.barcap is not None:
            st.barcap["react_hold"] = _res.apply(base_L, [q for q in st.squadrons.values() if Role.CAP in AIRCRAFT[q.aircraft].roles], int(st.level))
        _df = carrier_hit.deck_factor(st)                                   # v0.41.109: a carrier deck torn up by a raid launches less (0 the day after, half the day after that)
        if _df < 1.0:
            base_L.scale([sid for sid, q in st.squadrons.items() if st.bases[q.base_id].kind == BaseKind.CARRIER], _df)
        # v0.41.339 (Phase 4b): the AWACS / tanker windows of this turn, then the standing patrols and guards, planned from the same ledger BEFORE the packages: their jets come off it
        # (the packages are built from what is left, so nothing is booked twice and the 4a `hold` is gone)
        wins = support_assets.plan(st, turn)
        blue_barcap.plan_turn(st, self.d, turn, t0, base_L, self._rng(81), wins)
        # v0.41.345 (scaled tasking, Phase B): the packages of the turn follow the free strike pairs the ledger has left AFTER the hold, the support windows and the standing patrols, so the job list is planned last
        rate = self._turn_rate(turn, base_L)
        n = fraction.whole_units(st, "blue_jobs", turn, rate)          # S207e: the fraction of the rate is carried to the next turn, not rolled
        is_bomber = st.raids.get("bomber_turn") == turn
        pb = PackageBuilder(st, self.d)
        objs = ObjectivePlanner(self.d).plan(st, self._rng(), limit=n + (1 if is_bomber else 0), bomber=is_bomber, skip=self._retask_skip(),
                                             fit=TurnFit(st, base_L, pb)) if (n > 0 or is_bomber) else []      # S204: only jobs a squadron can reach, and no more stand-off jobs than their jets can fly
        redair.assign_guards(st, self.d, objs)          # v0.41.10: red's patrols take stations over the SAM sites it expects to be attacked
        carry = self._carried(objs)
        job_ids = {o.id for o in carry} | {o.id for o in objs}       # S16a: the jobs the turn aims at (yesterday's postponed ones and the planner's list); raids, supply fillers and prep packages are not counted
        refill_pool = []                                               # S16a: the planner's next candidates, asked for once, only when a job was dropped
        # v0.41.241: the supply strikes and road-battalion CAS are the day's filler (with the road sites there are always some): they are built AFTER the announced raids, so a full job list
        # does not use up the fighters a raid intercept needs (it did: on a fresh L3 campaign no raid intercept was offered for ten days running)
        _late = [o for o in objs if (o.type == ObjectiveType.STRIKE and getattr(st.assets.get(o.target_id), "kind", None) in ground.SUPPLY_KINDS)
                 or (o.type == ObjectiveType.CAS and o.target_id.startswith("rgar_sup_"))]          # ...and the CAS jobs on a road site's battalion
        objs = carry + [o for o in objs if o not in _late] + warned + _late        # postponed from yesterday first, then the turn's job list, then the announced raids, then the supply strikes and road battalions
        prep_ids = self._raid_prep_objectives(pb, objs)          # v0.41.305: the carrier raid's blocking SAM sites get their own SEAD / Standoff DEAD packages, appended AFTER the turn's jobs (the raid keeps its index, so its bearing is the one planned here)
        objs = objs + prep_ids[0]
        prep_obj_ids = {o.id for o in prep_ids[0]}                # built right after the raid itself, before the turn's other jobs take the squadrons' jets

        def make_ledger():
            return base_L.copy()

        sweeps = {}                                     # id(sweep package) -> the packages it goes in ahead of

        def preferred_waves() -> dict:
            """Which wave each job is meant for (S110): the jobs spread over the four waves as evenly as they go, the earlier waves first (`timeofday.split_waves`), whole areas together so packages
            that fold into one mission stay in one wave. The carrier raid and its prep go in wave 1. A job moves to a later wave only when its jets are not ready (`_build_wave`)."""
            from types import SimpleNamespace
            from .packages import packages_linked
            fake = [SimpleNamespace(objective=o) for o in objs]
            comp = list(range(len(objs)))
            def root(i):
                while comp[i] != i:
                    comp[i] = comp[comp[i]]; i = comp[i]
                return i
            for i in range(len(objs)):
                for j in range(i + 1, len(objs)):
                    if packages_linked(st, fake[i], fake[j]):
                        comp[root(j)] = root(i)
            groups: dict = {}
            for i in range(len(objs)):
                groups.setdefault(root(i), []).append(i)
            quota = _tod.split_waves(len(objs))               # the wave of the k-th job in the order below: the first quota, the next ...
            seen, out = 0, {}
            for g in sorted(groups.values(), key=_largest_group_first):
                w_g = quota[min(seen, len(quota) - 1)] if quota else 1       # the whole group goes where its first job falls (a group may overshoot a wave's share, as before)
                for i in g:
                    out[i] = 1 if (carrier_raid(st, objs[i]) or objs[i].id in prep_obj_ids) else w_g
                seen += len(g)
            return out

        def build_all(forced: set | None) -> list:
            # S208 (pick C): `forced` None = your squadron is offered a seat on the best-ranked jobs it can fly, about half of them (the planner's order);
            # a set of job indexes = a seat is tried on exactly those (the fallbacks below).
            seats_wanted = max(1, (len(objs) + 1) // 2)
            seats = 0
            sweeps.clear()
            pb.short = []
            ledger = make_ledger()
            hold_left = {sid: int(n) for sid, n in ((st.barcap or {}).get("react_hold") or {}).items() if sid in st.squadrons}      # v0.41.344 (Phase 6b): blue's hold of this turn, as THIS build sees it (a rebuild starts over)
            used_hold = {}
            pref = preferred_waves()
            out, names = [], self._day_names()          # callsign counter for the whole day: Enfield 1, Enfield 2 ... never two Enfield 1s
            def setpiece_first_then_prep(t):
                return (0 if carrier_raid(st, t[1]) else (1 if t[1].id in prep_obj_ids else 2))
            for i, o in sorted(enumerate(objs, 1), key=setpiece_first_then_prep):      # v0.41.107: the setpiece is built FIRST (it is rare and needs the carrier squadrons), numbers unchanged
                if forced is None:
                    offer_seat = seats < seats_wanted
                else:
                    offer_seat = (i - 1) in forced
                fps = (True, False) if ((offer_seat or carrier_raid(st, o) or o.type == ObjectiveType.FLEET_DEFENSE) and not ai_only(st, o)) else (False,)
                if o.type == ObjectiveType.FLEET_DEFENSE and any(hold_left.values()):           # a raid intercept is crewed from the hold first, then the ordinary free jets; ordinary packages never see the hold
                    before = {sid: ledger.free.get(sid, 0) for sid in hold_left}
                    for sid, h in hold_left.items():
                        ledger.free[sid] = before[sid] + h
                    pkg, _w = self._build_wave(pb, o, i, ledger, fps, names, waves=tuple(range(pref[i - 1], _tod.NWAVES + 1)))
                    for sid, h in list(hold_left.items()):
                        used = before[sid] + h - ledger.free.get(sid, 0)
                        from_hold = max(0, min(used, h))
                        ledger.free[sid] = before[sid] - (max(0, used) - from_hold)           # what the hold did not cover comes off the ordinary jets; the hold is not handed back to the others
                        hold_left[sid] -= from_hold
                        if from_hold:
                            used_hold[sid] = used_hold.get(sid, 0) + from_hold
                else:
                    pkg, _w = self._build_wave(pb, o, i, ledger, fps, names, waves=tuple(range(pref[i - 1], _tod.NWAVES + 1)))
                if pkg is not None:
                    out.append(pkg)
                    if pkg.player_flight is not None:
                        seats += 1
            # S16a (XO 2026-11-23, lever A of the S16 probe): a named job that could not be crewed (a stand-off job with no kit jets free, a target out of reach, no SEAD seat) used to leave the turn one
            # package short of its rate. The turn now tries the planner's next candidates, a few at a time, until it has built as many of its jobs as it named (or the tries run out).
            pass_ids = set(job_ids)                                      # (this pass only: a second build pass of the turn starts from the planner's jobs again)
            wanted = len(pass_ids)
            built_jobs = sum(1 for p in out if p.objective.id in pass_ids)
            if built_jobs < wanted and n > 0:
                if not refill_pool:
                    pool_limit = n + REFILL_EXTRA
                    # S204: REFILL_EXTRA NEW candidates (not the turn's own jobs again), only ones the jets left over can still crew and reach.
                    named = set()
                    for o in objs:
                        named.add((o.type, o.target_id))
                    refill_pool.extend(ObjectivePlanner(self.d).plan(st, self._rng(), limit=pool_limit, bomber=False, skip=self._retask_skip(), waves=False,
                                                                     fit=TurnFit(st, ledger, pb), exclude=named))
                tried_keys = {(o.type, o.target_id, o.aim) for o in objs}
                refused_kits = set()
                tries = 0
                wave_count = {w: 0 for w in range(1, _tod.NWAVES + 1)}
                for p in out:
                    wave_count[p.extra.get("wave", 1)] = wave_count.get(p.extra.get("wave", 1), 0) + 1
                for cand in refill_pool:
                    if built_jobs >= wanted or tries >= REFILL_MAX_TRIES:
                        break
                    key = (cand.type, cand.target_id, cand.aim)
                    if cand.type in (ObjectiveType.FLEET_DEFENSE, ObjectiveType.BARCAP):
                        continue                                # (raid intercepts and fleet patrols are the raids' own packages, not the turn's strike-class jobs)
                    if key in tried_keys or cand.aim == "DEAD" or ai_only(st, cand) or (cand.type, cand.aim) in refused_kits:
                        continue                                # (a Close DEAD needs its partner package in the same list; a kit job whose kit just ran out fails the same way)
                    sead_wave = self._follow_wave(cand, out)
                    if sead_wave == 0:
                        continue                                # (a follow job whose SEAD / standoff package is not built)
                    tried_keys.add(key)
                    tries += 1
                    cand_copy = copy.copy(cand)
                    cand_copy.id = f"obj-t{turn}-refill{tries}"
                    def least_crowded_then_wave(w):
                        return (wave_count[w], w)
                    start_wave = max(sead_wave, min(wave_count, key=least_crowded_then_wave))        # the least crowded wave first (a follow job: not before its SEAD), later waves after it
                    refill_pkg, refill_wave = self._build_wave(pb, cand_copy, len(objs) + 50 + tries, ledger, (False,), names, waves=tuple(range(start_wave, _tod.NWAVES + 1)))
                    if refill_pkg is None:
                        if cand.aim == "STANDOFF":
                            refused_kits.add((cand.type, cand.aim))
                        continue
                    out.append(refill_pkg)
                    wave_count[refill_wave] = wave_count.get(refill_wave, 0) + 1
                    pass_ids.add(cand_copy.id)
                    built_jobs += 1
            if st.barcap is not None:
                st.barcap["react_used"] = used_hold                                          # blue hold jets this turn's raid intercepts crewed from (probe / Overview)
            out.sort(key=_package_number)
            # Fighter Sweep (v0.40.2): where intel expects more enemy fighters there than the packages' own TARCAP and escort can take, a sweep
            # package of 4-ships goes in ahead of them. One per area (targets within SWEEP_AREA_KM), sized to the worst package there.
            from .packages import is_sweep, sweep_4ships
            need = [(p, sweep_4ships(p.n_def // 2)) for p in out if p.objective.type in (ObjectiveType.STRIKE, ObjectiveType.DEAD, ObjectiveType.CAS)
                    and p.objective.target_id in st.assets]
            areas = []
            for p, n4 in sorted(need, key=_largest_second_first):
                if n4 <= 0:
                    continue
                t = st.assets[p.objective.target_id]
                a = next((a for a in areas if math.hypot(a[0].x - t.x, a[0].y - t.y) <= SWEEP_AREA_KM * 1000), None)
                if a is None:
                    areas.append((t, [p]))
                else:
                    a[1].append(p)
            sp_spec = AIRCRAFT[st.squadrons[psq].aircraft] if psq else None
            from . import sweep as sweep_
            # v0.41.33 (XO 2026-10-16): no sweep to bait red. Only where red's own plan has a flight near the area OUT IN THE OPEN (not under
            # SAM cover) with a SAM-clear station short of it; otherwise the packages' TARCAP and escorts carry the fight
            areas = [a for a in areas if sweep_.candidates(st, a[0].x, a[0].y)]
            for k, (t, covered) in enumerate(areas):
                o = Objective(f"obj-t{turn}-sw{k + 1}", ObjectiveType.COUNTER_AIR, t.id, max(p.objective.priority for p in covered),
                              f"Fighter Sweep: clear the air over {t.name} ahead of the strikes", "SWEEP")
                w_ = min(p.extra.get("wave", 1) for p in covered)       # the sweep flies in the wave of the first package it covers
                fps = (True, False) if (sp_spec and Role.SWEEP in sp_spec.roles) else (False,)
                pkg, _w = self._build_wave(pb, o, len(objs) + k + 1, ledger, fps, names, waves=(w_,))
                if pkg is None or not pkg.flights:
                    continue
                sweeps[id(pkg)] = covered
                out.append(pkg)
            return out

        def mine(pk):
            return sum(1 for p in pk if any(f.squadron_id == psq and not f.tag for f in p.flights))
        pkgs = build_all(None)                              # S208: your squadron is tasked on the best-ranked jobs it can fly, about half of them (no dice)
        _L0 = make_ledger()
        if psq and not clock.is_night_turn(turn) and mine(pkgs) < 1 and _L0.room(psq, _tod.NWAVES) >= 2:      # a day turn offers your squadron a slot when it has a ready pair
            pkgs = build_all(set(range(len(objs))))
            if mine(pkgs) < 1:                                  # still none (a short list is often one AI-only job, a fleet patrol): the planner's next-best jobs are offered until one fits your squadron
                have = {(o.type, o.target_id, o.aim) for o in objs}
                more = ObjectivePlanner(self.d).plan(st, self._rng(), limit=n + PLAYER_EXTRA_JOBS, bomber=False, skip=self._retask_skip(), waves=False)
                tried = 0
                for k, c in enumerate(more):
                    if (c.type, c.target_id, c.aim) in have or c.after or c.aim == "DEAD" or ai_only(st, c) or tried >= PLAYER_EXTRA_JOBS:
                        continue                                # (a Close DEAD or a follow job needs its partner package in the same list)
                    tried += 1
                    c.id = f"obj-t{turn}-x{k + 1}"
                    objs.append(c)
                    pkgs = build_all(set(range(len(objs))))
                    if mine(pkgs) >= 1:
                        break
                    objs.pop()
                if mine(pkgs) < 1:
                    pkgs = build_all(set(range(len(objs))))
        ground.note_shortfall(st, pb.short)                  # v0.41.247: the slots nobody could fill (a taken field's new squadron follows the need)
        pkgs = self._drop_orphan_followers(pkgs)             # v0.41.158: a strike behind a SEAD whose package could not be crewed has nothing to go in behind
        # same-area packages are launched in the same wave (so they can be folded together): they take consecutive times
        from .packages import packages_linked
        comp = list(range(len(pkgs)))
        def root(i):
            while comp[i] != i:
                comp[i] = comp[comp[i]]; i = comp[i]
            return i
        use_radius = self.settings.merge_mode == "area"
        R = self.area_radius_m()
        for i in range(len(pkgs)):
            for j in range(i + 1, len(pkgs)):
                if packages_linked(st, pkgs[i], pkgs[j]) or (use_radius and self._near(pkgs[i], pkgs[j], R)):
                    comp[root(j)] = root(i)
        groups: dict = {}
        for i in range(len(pkgs)):
            groups.setdefault(root(i), []).append(i)
        order = [i for g in sorted(groups.values(), key=_largest_group_first) for i in g]
        for i, (m, _w) in zip(order, _tod.turn_times(len(pkgs), t0, self._rng(5), [pkgs[i].extra.get("wave", 1) for i in order])):
            pkgs[i].start = _fmt_hm(m)
        self._sync_sead(pkgs)                                        # SEAD flights on the same ground (within SEAD_SYNC_KM) arrive together, not one after another
        self._wave_times(pkgs)                                       # v0.41.367 (S20 Phase 2): and the groups go in one after another, nearest first, SAM_WAVE_GAP_MIN apart
        self._stage_times(pkgs)                                      # a DEAD stage goes in DEAD_STAGE_GAP_MIN after the SEAD stage of the same site
        self._late_sead(pkgs)                                        # test option --late-sead: the SEAD stage goes in late, so the DEAD stage holds
        self._time_layers(pkgs)                                      # S183 rule 2: wave 2 of a layered SEAD raid starts SEAD_LAYER_GAP_S after wave 1 (the mission then trims the exact missile time)
        # no package starts before its wave opens (its jets are not ready earlier)
        def floor(p):
            return t0 + _tod.wave_open(p.extra.get("wave", 1))
        self._time_raid_prep(pkgs, prep_ids, floor)                  # v0.41.305: the carrier raid's SEAD / Standoff DEAD packages go in RAID_PREP_LEAD_MIN ahead of it (before the sweeps are timed from their packages)
        from . import sweep as sweep_
        dropped = set()
        for p in pkgs:                                               # a Fighter Sweep starts SWEEP_LEAD_MIN ahead of the first package it covers (after every other timing step)
            cov = sweeps.get(id(p))
            if cov:
                first_ = min(_hm(c.start) for c in cov)
                m = max(floor(p), first_ - SWEEP_LEAD_MIN)
                p.start = _fmt_hm(m)
                # v0.41.33: the red flight it goes after must be up in its window; none: no sweep (TARCAP and escorts carry the fight)
                t_ = st.assets.get(p.objective.target_id)
                vs_ = sweep_.pick(st, t_.x, t_.y, first_) if t_ is not None else None
                if vs_ is None:
                    dropped.add(id(p))
                else:
                    p.extra["sweep_vs"] = {"id": vs_["id"], "x": float(vs_["x"]), "y": float(vs_["y"]), "kind": vs_["kind"]}
                    # v0.41.34: the station the planner checked (toward the nearest friendly field); the builder falls back to it when its own
                    # search from the flight's PUSH point finds none (the v0.41.33 smoke run: a sweep fell back to backing out, 108 nm short)
                    sst_ = sweep_.station_for(st, (vs_["x"], vs_["y"]), sweep_._home_guess(st, vs_["x"], vs_["y"]), t_.x, t_.y)
                    if sst_ is not None:
                        p.extra["sweep_vs"].update(sx=float(sst_[0]), sy=float(sst_[1]))
        if dropped:
            pkgs = [p for p in pkgs if id(p) not in dropped]
        for p in pkgs:                                               # the safety net: every package starts inside its wave of this turn (and nothing before the campaign does: Day 1 turn 0 opens at 08:00)
            p.start = _fmt_hm(max(floor(p), min(t0 + clock.TURN_MIN - 5, _hm(p.start))))
        for p in pkgs:
            p.support = pb._support(p)                                   # v0.41.87: with the start times known, only the AWACS / tankers that are on orbit while it flies
        blue_barcap.attach(st, pkgs, until=t0 + clock.TURN_MIN, since=t0)      # v0.41.85: the planned base CAP / carrier CAP sortie that faces each package and is up while it flies (those that start in this turn)
        # v0.41.348 (Phase 7b): blue's verdict on each raid red plans this turn. An unseen raid stays booked and is resolved by the war sim against blue's planned patrols only, but it is NOT listed as an
        # Intercept package (XO 2026-11-10: "that is the point of not seeing a red attack"). It is numbered after the listed packages so the numbers show no gap.
        un_ = st.raids.get("unseen") or []
        st.raids["unseen"] = [r for r in un_ if r.get("turn") != turn]
        for p in pkgs:
            if detection.is_raid(st, p) and detection.blue_cast(st, p, turn) == "unseen":
                p.extra["unseen_raid"] = True
                st.raids["unseen"].append({"turn": turn, "id": p.objective.id, "text": p.objective.description})
        def seen_first_then_start(p):
            return (bool(p.extra.get("unseen_raid")), p.start)
        pkgs.sort(key=seen_first_then_start)
        base = 1 + max([d["number"] for d in st.plan_done] + [0])    # the day's packages are numbered on: turn 2 carries on after turn 1 (the resolved ones are in `plan_done`)
        for n_, p in enumerate(pkgs, base):                          # numbers follow the clock
            p.number, p.id = n_, f"pkg{n_}"
            for k, f in enumerate(p.flights, 1):
                f.id = f"{p.id}-f{k}"
        for p in pkgs:
            if sweeps.get(id(p)):
                p.extra["covers"] = sorted(c.number for c in sweeps[id(p)])           # the packages this Fighter Sweep goes in ahead of
        # v0.41.304 (XO 2026-11-05: no dice, "only what red actually tries", no hidden ones): every raid red plans is a listed, flyable package; an unwarned one says so, and the
        # contested sector under the hardest pressure marks its planned CAS as troops in contact. An unwarned raid that could not be built is still settled overnight.
        def _unw(o):
            return bool(re.search(r"-s\d+$", o.id or ""))
        built_ = {p.objective.id for p in pkgs}
        self._set_surprise(turn, n_unbuilt + sum(1 for o in objs if _unw(o) and o.id not in built_))      # the turn's unwarned raids nobody could build (counted once per turn: a replan replaces it)
        self._keep_bookings(pkgs, turn)                                                                   # the red jets of the raids that are packages go to refit at the end of the turn (`_red_sorties`)
        _hot = raids.hot_sector(st)
        for p in pkgs:
            if p.objective.type == ObjectiveType.FLEET_DEFENSE and _unw(p.objective):
                p.extra["unwarned"] = True
            if _hot is not None and p.objective.type == ObjectiveType.CAS and p.objective.target_id == f"armor_{_hot + 1}":
                p.extra["tic"] = True
        for p in pkgs:
            v_ = detection.cast(st, p)                                                                    # v0.41.346 (Phase 7a): red's detection verdict, cast once (seeded: a replan of the turn gives the same answer); the sim and the mission both read it
            if v_ is None:
                p.extra.pop("detect", None)
            else:
                p.extra["detect"] = v_
        st.plan = [p.to_dict() for p in pkgs]
        self._cast_sead(pkgs)
        refit.step(st, t_abs + _tod.WAVE_OFFSETS_MIN[-1])       # the jets the last wave counted on are ready by its opening: they join `available` now, so the turn's losses and its commit come out of the same pool
        st.red_air["avail0"] = {q.id: int(q.available) for w in st.enemy_air for q in w.sqns}      # red's ready jets per squadron as the turn starts: what the turn lost is the drop from here (`_red_sorties`)
        self.refresh_weather()
        return self.packages()

    def _set_surprise(self, turn: int, n: int) -> None:
        """The turn's number of unwarned raids nobody flew (`raids["surprise"]` adds up the day's, `raids.overnight` settles them). Kept per turn so planning a turn twice does not count it twice."""
        r = self.state.raids
        by = r.setdefault("surprise_by", {})
        by[str(turn)] = int(n)
        r["surprise"] = sum(int(v) for v in by.values())

    def _keep_bookings(self, pkgs: list, turn: int) -> None:
        """Keep, for the raids that became packages, the red jets they booked and the minute of the day they start (`raids["booked"]`, read by `_red_sorties`); a booking whose raid was not built flies nothing
        and is dropped. The carrier raid books its bombers and escorts the same way, from its package (its own call is `bombers.decide`, daily)."""
        st = self.state
        old, keep = st.raids.get("booked") or {}, {}
        for p in pkgs:
            ex, oid = p.extra or {}, p.objective.id
            if oid in old:
                keep[oid] = {**old[oid], "start": _hm(p.start), "turn": turn}
            elif carrier_raid(st, p.objective) and ex.get("bomber_wing"):
                from .raids import raid_members, escort_members
                from . import bombers
                jets = []
                for aid_, t_, n_ in raid_members(ex):                         # B1: a carrier raid drawn from several bomber fields books each field's share (one field: the one call it was)
                    jets += [[sid, n, "raid"] for sid, n in redair.take_ready(st, st.enemy_air_at(aid_), (t_,), n_)]
                if ex.get("escort_wing") and ex.get("escorts"):
                    # HANDOVER: the relief squadron's held jets were kept off the turn's patrols and raids for this raid: they are free for its own booking
                    ra_free = (st.red_air or {}).get("free")
                    if (st.red_air or {}).get("turn") == st.turn and isinstance(ra_free, dict):
                        owner_ = {q.id: q for w in st.enemy_air for q in w.sqns}
                        for sid, n in bombers.relief_hold(st, turn).items():
                            if sid in ra_free and sid in owner_:
                                ra_free[sid] = min(int(owner_[sid].available), int(ra_free[sid]) + int(n))
                    for aid_, t_, n_ in escort_members(ex):
                        jets += [[sid, n, "esc"] for sid, n in redair.take_ready(st, st.enemy_air_at(aid_), (t_,), n_)]
                for leg in ex.get("first_leg") or []:                          # HANDOVER: the own escorts fly the bombers out to the handover (a sortie each; not in the fight)
                    jets += [[sid, n, "leg"] for sid, n in redair.take_ready(st, st.enemy_air_at(leg["wing"]), (leg["type"],), int(leg["n"]))]
                keep[oid] = {"jets": jets, "start": _hm(p.start), "turn": turn}
        st.raids["booked"] = keep

    def idle_reasons(self) -> list:
        """Why your squadron has nothing to fly this turn, from the facts at hand (shown when the Missions list has no flight for you)."""
        st = self.state
        sq = st.squadrons[st.player.squadron_id]
        spec = AIRCRAFT[sq.aircraft]
        pk = self.packages()
        out = []
        if sq.available < 2:
            out.append(f"{sq.name} has {sq.available} of {sq.authorized} aircraft serviceable, not enough for a pair.")
        if not pk:
            out.append("No jobs are open on this turn's tasking order.")
        elif not any(f.role in spec.roles and not (f.role == Role.STRIKE and sq.aircraft in STRIKE_CONDITIONAL and f.aircraft != sq.aircraft) for p in pk for f in p.flights if not f.tag):      # v0.41.360: a conditional-STRIKE airframe (A-10C) is not offered the jets' strikes
            out.append(f"Nothing on this turn's tasking order is a job for {spec.display} ({', '.join(sorted(r.value for r in spec.roles))}).")
        elif sq.available >= 2:
            out.append("This turn's jobs were given to other squadrons, or are out of reach of your base.")
        return out

    def _turn_of(self, pd) -> int:
        """The turn a package's start time falls in, on the day it is planned in (tools; the plan holds only this turn's packages since v0.41.338, so nothing in the engine filters by it)."""
        st = self.state
        start = pd["start"] if isinstance(pd, dict) else pd.start
        t = (clock.day_start_minute(st.day) + _hm(start) - clock.START_MIN) // clock.TURN_MIN
        return max(clock.first_turn(st.day), min(clock.first_turn(st.day + 1) - 1, t))

    def turn_label(self, turn: int | None = None) -> str:
        """"Day 2, 08:00": the clock's day and the hour the turn starts."""
        t = self.state.turn if turn is None else turn
        m = clock.minute(t) % clock.DAY_MIN
        return f"Day {clock.day_of(t)}, {m // 60:02d}:{m % 60:02d}"

    def packages(self) -> list:
        """The tasking order of THIS TURN (v0.41.338: `state.plan` holds this turn's packages only). Emergency packages (flown, folded in or settled by odds) are in the plan but are not listed."""
        return [p for p in (Package.from_dict(d) for d in self.state.plan) if not p.extra.get("past") and not p.extra.get("unseen_raid")]      # v0.41.348: an unseen raid is not offered (the war sim resolves it)

    def _raid_prep_objectives(self, pb, objs: list) -> tuple:
        """v0.41.305 (XO 2026-11-05: "just offer them as SEAD / SO DEAD packages that go before the fleet defense ... they're tuned already"): for the carrier raid, one SEAD or
        Standoff DEAD job per live SAM site that threatens its intercept line (`tm.raid_inbound_sites`, the same list the raid's own scripted SEAD uses), skipping a site that
        already has a DEAD job in the day's list. -> (new objectives, {site id: objective id of the raid's own job it serves}, the raid's objective id). Appended after the day's
        jobs so the raid's index (and so its planned bearing) does not move. The raid package keeps its own SEAD seats: they are the scripted result for a Tomcat / Eagle seat."""
        from . import threatmap as tm
        from .war import long_range_site
        st = self.state
        rec = (st.raids or {}).get("raid_prep") or {}
        i = next((n for n, o in enumerate(objs, 1) if carrier_raid(st, o)), None)
        ahead = None                                                 # v0.41.356 (Phase 10b part 1): the turn BEFORE the raid plans the prep for the raid of the next turn (the raid itself is not in this list)
        if i is None:
            ahead = self._raid_prep_ahead(st.turn)
            from . import fleet as _fl
            fl_ = _fl.carrier(st)
            if ahead is None or fl_ is None:
                return [], {}, ""
            o_r = Objective("", ObjectiveType.FLEET_DEFENSE, fl_.id, 7.0, "")
            i = 1
        else:
            o_r = objs[i - 1]
            if rec.get("turn") == st.turn:                           # the raid's turn and its prep was planned the turn before: the packages exist, only the site list is handed on (`_time_raid_prep`)
                return [], {s: o_r.id for s in rec.get("sites", [])}, o_r.id
        ex = pb._raid_plan(i, o_r) or {}
        b = st.bases.get(o_r.target_id)
        if b is None or ex.get("bomber_wing") not in st.assets or ex.get("brg") is None:
            return [], {}, o_r.id
        if ahead is not None:                                        # the priority the planner gives the raid (`ObjectivePlanner.plan`), so the prep ranks with it
            o_r.priority = (12.0 if ex.get("mode") == "desperate" else 7.0) + 0.3 * int(ex.get("bombers", 0))
        dest = ex.get("dest") or (b.x, b.y)
        have = {o.target_id for o in objs if o.type == ObjectiveType.DEAD}
        new, sites = [], {}
        def pid_by_turn(n):
            return f"obj-t{st.turn}-p{n}"
        def pid_by_day(n):
            return f"obj-d{st.day}-p{n}"
        pid = pid_by_day
        if ahead is not None:
            pid = pid_by_turn
        lapsing = [a for a in st.assets.values() if ahead is not None and a.suppressed and a.suppressed_turn >= 0 and ahead - a.suppressed_turn >= SUPPRESS_TURNS]
        for a in lapsing:                                            # v0.41.356: a radar blinded now whose blindness runs out before the raid's turn is back up when the raid flies: it counts as a live site (probe: seed 7, two such sites were missing from the record)
            a.suppressed = False
        try:
            inbound = tm.raid_inbound_sites(st, (dest[0], dest[1]), ex["brg"], ex["bomber_wing"])
        finally:
            for a in lapsing:
                a.suppressed = True
        for a, _r in inbound:
            sites[a.id] = o_r.id
            if a.id in have:
                continue
            if long_range_site(st, a):
                o = Objective(pid(len(new) + 1), ObjectiveType.DEAD, a.id, o_r.priority, f"Standoff DEAD: destroy {a.name}", "STANDOFF")
            else:
                o = Objective(pid(len(new) + 1), ObjectiveType.DEAD, a.id, o_r.priority, f"SEAD: suppress {a.name}", "SEAD")
            new.append(o)
        if ahead is not None:                                        # the record the raid of turn `ahead` reads (a replan of this turn writes it again: it is one record, not a list that grows)
            st.raids["raid_prep"] = {"turn": ahead, "sites": sorted(sites)}
        return new, sites, o_r.id if ahead is None else ""

    def _raid_prep_ahead(self, turn: int):
        """v0.41.356 (Phase 10b part 1): the turn of the carrier raid when `turn` is the turn right before it and its prep is planned now, else None. Only a raid staged by this version qualifies (its stage holds the
        launch turn and the bearing); an older save, or a raid with no planned turn before it, keeps the same-turn prep (`_time_raid_prep`, RAID_PREP_LEAD_MIN)."""
        st = self.state
        ra = st.raids or {}
        bt, stg = ra.get("bomber_turn"), ra.get("bomber_stage") or {}
        if bt is None or turn != bt - 1 or stg.get("turn") != bt or stg.get("brg") is None or stg.get("launch") != st.day:
            return None
        if bt - 1 < clock.first_turn(st.day) or (clock.is_night_turn(bt - 1) and not st.night_ops):
            return None
        return bt

    def _time_raid_prep(self, pkgs: list, prep, floor=None) -> None:
        """Start the raid prep packages RAID_PREP_LEAD_MIN before the carrier raid (and pull a Standoff DEAD of the day that would fall after it ahead of it); the raid package remembers its sites (`prep_sites`) for the war sim.
        `floor(package)` (v0.41.338): the earliest minute of the package's wave; the prep never goes in before its own, and the raid then moves back so the lead stays."""
        new, sites, raid_oid = prep
        if not sites:
            return
        rec = (self.state.raids or {}).get("raid_prep") or {}
        if rec.get("turn") is not None and rec["turn"] != self.state.turn:       # v0.41.356 (Phase 10b part 1): the turn before the raid: these packages are the raid's prep, named for it; they keep the turn's own start times (wave 1 is over before the raid's turn opens)
            ids_ = {o.id for o in new}
            for p in pkgs:
                if p.objective.id in ids_:
                    p.extra["raid_prep"] = f"t{rec['turn']}"
            return
        raid = next((p for p in pkgs if p.objective.id == raid_oid), None)
        if raid is None:
            return
        raid.extra["prep_sites"] = sorted(sites)
        if rec.get("turn") == self.state.turn:                                  # v0.41.356: the prep was flown (or resolved) in the turn before: no lead time, no day Standoff DEAD pulled ahead
            return
        hm = int(raid.start[:2]) * 60 + int(raid.start[3:5])
        m = max(0, hm - RAID_PREP_LEAD_MIN)
        ids = {o.id for o in new}
        if floor is not None:
            m = max([m] + [floor(p) for p in pkgs if p.objective.id in ids])
            raid.start = _fmt_hm(max(hm, m + RAID_PREP_LEAD_MIN))
        for p in pkgs:
            if p.objective.id in ids:                                      # a package made for the raid: named for it, and ahead of it
                p.extra["raid_prep"] = raid_oid
                p.start = f"{m // 60:02d}:{m % 60:02d}"
            elif (p.objective.type == ObjectiveType.DEAD and p.objective.target_id in sites and p.objective.aim == "STANDOFF"
                  and int(p.start[:2]) * 60 + int(p.start[3:5]) > m):          # the day's own Standoff DEAD on a blocking site that would go in after the raid: it goes in ahead of it (a SEAD / Close DEAD pair keeps its own staging)
                p.start = f"{m // 60:02d}:{m % 60:02d}"

    def _time_layers(self, pkgs: list) -> None:
        """S183 rule 2: a layered SEAD raid's second wave (`extra["layer_of"]` = wave 1's objective id) starts `layer_gap_s` after wave 1 starts (so its blue intercept is timed behind wave 1's). The
        mission builder then moves its arrival so that its missiles land `layer_gap_s` after wave 1's (`raid_spawns._spawn_raid`)."""
        by_objective = {}
        for package in pkgs:
            by_objective[package.objective.id] = package
        for package in pkgs:
            first_id = (package.extra or {}).get("layer_of") or (package.extra or {}).get("flank_after")          # S186: the flank raid is timed behind its SEAD raid the same way
            if not first_id:
                continue
            first = by_objective.get(first_id)
            if first is None:
                continue
            gap_min = int(math.ceil(float(package.extra.get("layer_gap_s", raids.SEAD_LAYER_GAP_S)) / 60.0))
            package.start = _fmt_hm(_hm(first.start) + gap_min)

    def _carried(self, objs: list) -> list:
        """Objectives postponed yesterday (no aircraft left for them after an emergency scramble), if they are still worth flying and not already in the list."""
        st, out = self.state, []
        for od in (st.raids or {}).get("carry", []):
            if (od["type"] == "DEAD" and od.get("aim")) or od.get("after"):
                continue                                        # a SEAD / DEAD stage, or a strike behind a SEAD, is planned fresh with its partner, never carried alone
            o = Objective(od["id"], ObjectiveType(od["type"]), od["target_id"], od["priority"] + 2.0, od.get("description", ""), od.get("aim", ""))
            tgt = st.assets.get(o.target_id) or st.bases.get(o.target_id)
            if tgt is None or getattr(tgt, "destroyed", False) or any(x.type == o.type and x.target_id == o.target_id for x in objs + out):
                continue
            out.append(o)
        return out

    # ---- weather: what the sky does to each package of the day ------------------------------------------------------
    def weather_mode(self) -> str:
        return str(getattr(self.settings, "weather_mode", "clear") or "clear")

    def refresh_weather(self) -> None:
        """Work out the weather at every package's start time, which packages it scrubs and which loadouts it changes. Stored in the plan so
        the Missions page, the war simulation and the mission builder all see the same thing. Safe to call any time (mode changes, old saves)."""
        from . import weather as W, theatres
        st, mode, pack = self.state, self.weather_mode(), theatres.active()
        for pd in st.plan:
            ex = pd.setdefault("extra", {})
            for k in ("wx", "wx_notes", "scrub"):
                ex.pop(k, None)
            if mode == "clear":
                continue
            pkg = Package.from_dict(pd)
            wx = W.for_package(st, mode, pack, pkg, bool(getattr(self.settings, 'ils_low_vis', True)))
            res = W.assess(wx, pkg.objective.type.value, pkg.flights, self.loadouts, AIRCRAFT)
            ex["wx"] = wx.to_dict()
            if res["notes"]:
                ex["wx_notes"] = res["notes"]
            if res["scrub"]:
                ex["scrub"] = res["scrub"]

    def wx_of(self, pkg: Package):
        """The Wx stored for a package (None in clear mode)."""
        from . import weather as W
        return W.Wx.from_dict(pkg.extra.get("wx"))

    def flyable(self, pkg: Package, squadron_only: bool | None = None) -> list:
        """Flights you could fly. 'My squadron' (the default filter) = flights of YOUR squadron; 'all' = any flight of your aircraft type."""
        if squadron_only is None:
            squadron_only = self.settings.flight_filter != "all"
        if pkg.extra.get("scrub"):                                       # scrubbed for weather: nobody flies it, the war sim ignores it
            return []
        if pkg.objective.type == ObjectiveType.BARCAP:                       # v0.41.27: BARCAP is AI-only; v0.41.107: the carrier raid is a flyable setpiece; v0.41.303 (XO 2026-11-05): so are the land raids
            return []
        opts = pkg.player_options(self.state.player.aircraft)
        if pkg.extra.get("setpiece"):                    # v0.41.293 (XO 2026-11-04: "make the SEAD/DEAD seats not flyable by the player", for now, until the SEAD teams are their own packages): the carrier raid's SEAD is AI-only (v0.41.284: only offered while a SAM was alive)
            opts = [f for f in opts if f.role != Role.SEAD]
        return [f for f in opts if f.squadron_id == self.state.player.squadron_id] if squadron_only else opts

    def _preroll(self, pkgs: list) -> dict:
        """The war sim's verdict on these packages, rolled NOW on a throwaway copy of the state. The mission shows it as ruins, and the same
        verdict is applied for real at the debrief, so what you saw burning is what happened."""
        import copy
        out = {}
        for p in pkgs:
            sim = self._sim(self._rng(55 + p.number))
            try:
                out[p.id] = sim.resolve_abstract(copy.deepcopy(self.state), Package.from_dict(p.to_dict()))["roll"]
            except Exception:
                continue
        return out

    # ---- fly ---------------------------------------------------------------------------------------
    def fly(self, package_number: int, flight_id: str | None):
        """Build the sortie for the package (and the packages the merge rules fold into it)."""
        st = self.state
        problems = self.settings.problems()
        if problems:
            raise RuntimeError("; ".join(problems))
        pkg = next(p for p in self.packages() if p.number == package_number)
        PackageBuilder(st, self.d).assign_player(pkg, flight_id)
        options_from_settings(self.options, self.settings, ai_test=self.ai_test, full_map=self.full_map)
        import contextlib, io, logging
        logging.getLogger("pydcs").setLevel(logging.CRITICAL)
        cands = list(self.fly_candidates(pkg, unseen=True))                  # S139a: every package in the time window, nearest first; the unit limit is the only cap
        ruins = self.ruin_candidates(pkg, cands)
        pre = {}
        if (ruins or cands) and getattr(self.settings, "ruins", True):
            pre = self._preroll([p for p in list(cands) + ruins if not p.extra.get("done_roll") and p.objective.type != ObjectiveType.FLEET_DEFENSE])      # a raid shows no ruins: nothing to roll
            pre.update({p.id: p.extra["done_roll"] for p in ruins if p.extra.get("done_roll")})          # v0.41.337: an earlier turn's package was resolved already: its verdict is what burns
        cap = 10 ** 6 if self.full_map else int(self.settings.max_units)          # v0.41.131: the unit limit counts the whole mission, merged packages included
        secs = []

        def build(ext, rui):
            t0 = time.time()
            with contextlib.redirect_stdout(io.StringIO()):      # pydcs prints noisy 'Failed to parse Lua' lines for unrelated DCS files
                r = MissionBuilder(st, self.d, self.options, self.loadouts, self._rng(9)).build(pkg, self.settings.sortie_miz, ext, rui, pre)
            secs.append(round(time.time() - t0, 1))
            return r

        # S139a (XO 2026-11-20): the unit budget. Build 1 takes everything in the time window. If it fits and nothing was left out for the unit limit, that is the mission (the common
        # small-map case). Otherwise build 2 is your package alone (+ its ruins): its units are what your target area keeps, and the packages are taken nearest first while they fit
        # in what is left (their sizes come from build 1); build 3 is that list. The safety loop then drops the last ruin, then the furthest package, until it fits.
        # what the unit limit cut out of the mission (the wrecks are decor and fit last)
        def trims(r):
            return sorted(w for w in r.warnings if "left out to stay under" in w and "wrecks" not in w)
        extras, n_all, left_out, cut, base_trims = list(cands), len(cands), [], False, None
        res = build(extras, ruins)
        if extras and (res.counts["units"] > cap or res.trimmed):
            base = build([], ruins)
            base_trims = trims(base)
            room, picked = cap - base.base_units, []
            for x in extras:
                need = res.pkg_units.get(x.id)
                if need is None:
                    need = sum(f.count for f in x.flights if not f.tag)
                if need > room:
                    break                                          # a prefix of the nearest-first list: the furthest are the ones left out
                room -= need
                picked.append(x)
            if len(picked) < len(extras):                          # the same list as build 1 is build 1 again: no third build
                res = build(picked, ruins) if picked else base
            left_out, extras = extras[len(picked):], picked
        while extras or ruins:
            over = res.counts["units"] > cap
            if not (over or (base_trims is not None and trims(res) != base_trims)):         # the target area keeps its budget: the same cuts as your package alone, no more
                break
            if over and ruins:
                ruins = ruins[:-1]                               # returning flights first
            elif not extras:
                break
            else:
                nxt = self.drop_furthest(extras, pkg)               # too heavy: drop the furthest package (a Fighter Sweep stays while a package it covers stays) and rebuild
                left_out += [x for x in extras if x.number not in {y.number for y in nxt}]
                extras = nxt
            cut = True
            res = build(extras, ruins)
        if left_out or cut:
            res.warnings.append(f"merged mission trimmed to fit the {cap}-unit limit")
        if left_out:
            res.warnings.append(f"{len(left_out)} of {n_all} packages in the time window left out (furthest first): " + ", ".join(f"#{x.number}" for x in left_out[:8]) + (", ..." if len(left_out) > 8 else ""))
        if len(secs) > 1:
            res.warnings.append(f"built in {len(secs)} passes ({', '.join(f'{s} s' for s in secs)}) to fit the unit limit")
        self.last_fly_stats = {"cands": [x.number for x in cands], "picked": [x.number for x in extras], "left_out": [x.number for x in left_out], "builds": len(secs), "secs": secs,
                               "base_units": res.base_units, "units": res.counts["units"], "cap": cap}
        st.sortie_counter += 1
        st.pending = {"package": package_number, "flight": pkg.player_flight.id, "manifest": res.manifest.to_dict(),
                      "built_at": time.time(), "miz": str(res.miz), "timeline": res.timeline,
                      "objective": pkg.objective.description, "objective_type": pkg.objective.type.value, "counts": res.counts, "warnings": res.warnings, "seed": res.seed,
                      "package_dict": pkg.to_dict(), "merged": res.manifest.merged,
                      "ruins": {str(r["number"]): pre[r["id"]] for r in res.manifest.ruins if r["id"] in pre}}
        self.last_build = res
        # a stale results file from a previous sortie must never be mistaken for this one
        try:
            self.settings.state_file.unlink(missing_ok=True)
        except OSError:
            pass
        self._keep_saved()
        return res

    # ---- skip the day ---------------------------------------------------------------------------------
    def _sim(self, rng=None):
        """The war simulator."""
        from .war import WarSimulator
        from .difficulty import ai_skill
        # S257: the skill each side's AI flies in DCS (Settings, else the level's), for the air fight's power offsets
        skills = {"red": ai_skill(self.settings, "red", self.d) or "High", "blue": ai_skill(self.settings, "blue", self.d) or "High"}
        return WarSimulator(self.d, rng, skills)

    # ---- the clock: Skip and Fly take one turn (v0.41.337, campaign rules plan Phase 3) --------------------------------------
    def skip_turn(self) -> dict:
        """Skip Turn: any pending sortie is discarded and every package of THIS TURN (even ones you could fly) is resolved by the war simulation; then the clock moves on one turn (four hours, `clock.TURN_MIN`)
        (`advance_turn`), and with night ops off the night that follows is resolved too. -> {"results": this turn's results, "turns": [{"label", "turn", "results"}] for this turn and
        any night turns, "status", "text"}."""
        st = self.state
        stand_down = not any(self.flyable(p) for p in self.packages())      # XO 2026-10-27: nothing to fly is out of the pilot's hands
        st.pending = None
        if st.ground and not stand_down:
            st.ground["idle_turns"] = int(st.ground.get("idle_turns", 0)) + 1      # a flyable turn skipped: red's idle surge clock (ground.surge); a stand-down turn does not count (XO 2026-11-09)
            st.ground["flyable_today"] = True                                       # ...and the day is not a stand-down day (the Tactical Edge decay at midnight, `_midnight`)
        sim = self._sim(self._rng(44 + 1000 * st.turn))
        label, turn0 = self.turn_label(), st.turn
        results, book = self._resolve_turn(sim)
        if results:
            scr = sum(1 for r in results if r.get("scrubbed"))
            st.note(f"You stood down this turn. The war went on without you ({sum(1 for r in results if r['success'])} of {len(results) - scr} packages succeeded"
                    f"{'; ' + str(scr) + ' scrubbed for weather' if scr else ''}).")
        turns = [{"label": label, "turn": turn0, "results": results}] + self.advance_turn(book, sim)
        self._keep_saved()
        return {"results": results, "turns": turns, "status": st.status, "text": st.status}

    def skip_day(self) -> dict:
        """A helper for tools and tests: skip turns until the day changes (Skip Turn is one turn now). Same keys as `skip_turn`, results and turns of every turn skipped."""
        st = self.state
        day0, res, turns = st.day, [], []
        for _ in range(7):                                                   # a day is 6 turns (S25; was 12 / range(13)); the bound is a safety net
            if st.status != "ACTIVE" or st.day != day0:
                break
            r = self.skip_turn()
            res += r["results"]
            turns += r["turns"]
        return {"results": res, "turns": turns, "status": st.status, "text": st.status}

    def advance_turn(self, book: dict | None = None, sim=None) -> list:
        """Close the turn and move the clock on: the turn's sorties (`book`, from `_resolve_turn` / `_flown_book`) go into refit, the turn counter moves, the refit step and the
        replacements run, and when the clock crosses midnight the day's end block runs and tomorrow is planned (`_tick`). With night ops OFF the night turns that follow (20:00 to 08:00) are
        resolved by the war simulation without you, until the clock reaches 08:00. -> the night turns resolved: [{"label", "turn", "results"}] (empty by day)."""
        st = self.state
        sim = sim or self._sim(self._rng(46 + 1000 * st.turn))
        self._tick(self._sorties(book or {}), sim)
        nights = []
        for _ in range(MAX_NIGHT_TURNS):
            if st.status != "ACTIVE" or st.night_ops or not clock.is_night_turn(st.turn):
                break
            label, turn0 = self.turn_label(), st.turn
            results, nbook = self._resolve_turn(sim)
            nights.append({"label": label, "turn": turn0, "results": results})
            self._tick(self._sorties(nbook), sim)
        return nights

    def _tick(self, sorties: list, sim) -> None:
        """One turn forward. The commit comes FIRST (the losses are already off `available`), then the clock, then what the new turn's start brings: jets whose refit is over, replacements,
        squadrons that finished a move. At midnight the day's end block runs (`_midnight`)."""
        st = self.state
        for a in st.assets.values():                                         # the turn a blinded radar was first seen blind (it stays blind SUPPRESS_TURNS turns, then it comes back)
            if a.suppressed and a.suppressed_turn < 0:
                a.suppressed_turn = st.turn
            elif not a.suppressed:
                a.suppressed_turn = -1
        self.last_commit = refit.commit_turn(st, sorties, sim.rng) if sorties else []       # kept for tools: [(unit, survivors, limped, short)]
        flown_aw, self._awacs_flown = getattr(self, "_awacs_flown", False), False
        if not flown_aw:                                                     # v0.41.348 (Phase 7b): the war sim's AWACS loss roll (a flown mission keeps its own result)
            for ln in support_assets.attrition(st, st.turn):
                st.note(ln)
        st.turn += 1
        for a in st.assets.values():
            if a.suppressed and st.turn - a.suppressed_turn >= SUPPRESS_TURNS:
                a.suppressed, a.suppressed_turn = False, -1
        now = clock.minute(st.turn)
        for ln in refit.step(st, now):
            st.note(ln)
        for ln in refit.replacements(st, now):
            st.note(ln)
        for ln in airwings.step_moves(st):
            st.note(ln)
        for ln in support_assets.replace_e3(st):                             # the E-3's 48 h replacement clock runs by the turn
            st.note(ln)
        if clock.day_of(st.turn) != st.day:
            self._midnight(sim)
        else:
            update_status(st)
        if st.status == "ACTIVE":
            self.plan_turn()                                                  # the new turn's tasking (v0.41.338: every turn plans on its own)

    def _midnight(self, sim) -> None:
        """The clock crossed 24:00: yesterday's end block (it used to be the end of every Skip or Fly), then tomorrow's plan."""
        st = self.state
        g = st.ground
        if not (g or {}).get("flew_today"):                                  # a day you did not fly at all: both sides still bomb each other's depots and fuel in the background (v0.41.144)
            for ln in ground.supply_round(st, self.d, sim.rng):
                st.note("Overnight: " + ln)
        if g:
            g["stand_down"] = not g.get("flyable_today")                     # nothing to fly all day: the Tactical Edge does not decay tonight (war.end_day, v0.41.164)
        sim.end_day(st)
        if st.ground:
            st.ground.pop("stand_down", None)
            st.ground["flew_today"] = st.ground["flyable_today"] = False
        st.plan_done = []
        if st.status == "ACTIVE":
            self._begin_day()                                                 # tomorrow's day-level plan; the turn's own tasking follows in `_tick`

    def _book(self, book: dict, pkg, lost_by: dict, limped_by: dict | None = None, flew_by: dict | None = None, only: set | None = None) -> None:
        """Add a package's flights to the turn's sortie book. A planned CAP sortie (`f.tag`) appears in every package it covers, so it is keyed by squadron and callsign and counted
        once; any other flight is its own sortie. `lost_by` / `limped_by` / `flew_by`: flight id -> jets; `only`: just these flight ids (a flown mission built only some)."""
        st = self.state
        launch = clock.day_start_minute(st.day) + _hm(pkg.start)
        for f in pkg.flights:
            if f.squadron_id not in st.squadrons or (only is not None and f.id not in only):
                continue
            key = f"{f.squadron_id}:{f.callsign}" if f.tag else f.id
            e = book.setdefault(key, {"unit": st.squadrons[f.squadron_id], "side": "blue", "launch_min": launch, "flew": 0, "lost": 0, "limped": None, "tag": bool(f.tag), "key": key})
            n = int(flew_by.get(f.id, f.count)) if flew_by is not None else f.count
            e["flew"] = max(e["flew"], n) if f.tag else e["flew"] + n
            e["lost"] += int(lost_by.get(f.id, 0))
            if limped_by is not None:
                e["limped"] = (e["limped"] or 0) + int(limped_by.get(f.id, 0))
            e["launch_min"] = min(e["launch_min"], launch)

    def _sorties(self, book: dict) -> list:
        """The book as `refit.commit_turn` wants it, plus the standing patrols (Phase 4b). A planned CAP sortie (`f.tag`) that rode in several packages is committed once (`barcap["blue_committed"]`, by
        `squadron:callsign`, reset every turn); it is committed with the launch time and stay of its own plan, not the package's. Every pair the turn planned that no package booked (it covered none, or the
        package that carried it was scrubbed or not flown) is committed here by its callsign or, with none, its flight id: a planned patrol takes its jets out of the ready pool whether or not a package met it."""
        st = self.state
        bc = st.barcap if st.barcap is not None else {}
        done = set(bc.get("blue_committed", []))
        day0 = clock.day_start_minute(st.day)
        planned = {}                                                                 # this turn's planned flights, by the key a package books them under
        for f in bc.get("blue_flights") or []:
            if f.get("turn") == st.turn and f["squadron"] in st.squadrons:
                planned[f"{f['squadron']}:{f['callsign']}" if f.get("callsign") else f["id"]] = f
        out = []
        for key, e in book.items():
            if e["tag"]:
                if key in done:
                    continue
                done.add(key)
                pf = planned.get(key)
                if pf is not None:
                    e["launch_min"], e["sortie_min"] = day0 + pf["start"], max(refit.SORTIE_MIN, pf["end"] - pf["start"])
                    e["lost"] = max(e["lost"], int(pf.get("lost", 0)))
            out.append(e)
        for key, f in planned.items():
            if key in done:
                continue
            done.add(key)
            out.append({"unit": st.squadrons[f["squadron"]], "side": "blue", "launch_min": day0 + f["start"], "flew": int(f["size"]), "lost": int(f.get("lost", 0)), "limped": None, "tag": True, "key": key,
                        "sortie_min": max(refit.SORTIE_MIN, f["end"] - f["start"])})
        if st.barcap is not None:
            st.barcap["blue_committed"] = sorted(done)
        return out + self._red_sorties()

    def _red_sorties(self) -> list:
        """The red sorties this turn planned, as `refit.commit_turn` wants them: the patrol and sweep pairs (v0.41.340, Phase 5a) and the raids' jets (v0.41.341, Phase 5b: the raiders, SEAD / DEAD group and
        escorts each raid booked, `raids["booked"]`, from the minute its package starts). Unit = the RedSquadron the jets came from, its own launch time and stay (`sortie_min` = max(`refit.SORTIE_MIN`,
        end - start); a raid's is the plain sortie). One commit per pair or booking, flown or resolved by the war sim. Red keeps no per-flight record of what the war sim or a flown mission took from a
        sortie, so the squadron's losses of the turn are read off its jets: `red_air["avail0"]` (ready jets as the turn began) less `available` now, handed to its sorties in launch order (`lost`); those
        jets are already off `available` (`commit_flight` never moves more than `available`, so a lost jet is not put into refit, and a jet that did not fly is not either)."""
        st = self.state
        day0 = clock.day_start_minute(st.day)
        owner = {q.id: q for w in st.enemy_air for q in w.sqns}
        out = [{"unit": owner[f["squadron"]], "side": "red", "launch_min": day0 + f["start"], "flew": int(f["size"]), "lost": 0, "limped": None, "tag": True, "key": f["id"],
                "sortie_min": max(refit.SORTIE_MIN, f["end"] - f["start"])}
               for f in (st.red_air or {}).get("flights", []) if f.get("turn") == st.turn and f.get("squadron") in owner]
        for oid, bk in sorted(((st.raids or {}).get("booked") or {}).items()):
            if bk.get("turn") != st.turn or bk.get("start") is None:
                continue
            for sid, n, kind in bk.get("jets", []):
                if sid in owner and n > 0:
                    out.append({"unit": owner[sid], "side": "red", "launch_min": day0 + int(bk["start"]), "flew": int(n), "lost": 0, "limped": None, "tag": True, "key": f"{oid}:{sid}:{kind}"})
        avail0 = (st.red_air or {}).get("avail0") if (st.red_air or {}).get("turn") == st.turn else None
        if avail0:
            left = {sid: max(0, int(avail0.get(sid, 0)) - owner[sid].available) for sid in owner}
            def launch_then_key(e):
                return (e["launch_min"], e["key"])
            for e in sorted(out, key=launch_then_key):
                k = min(e["flew"], left.get(e["unit"].id, 0))
                e["lost"] = k
                left[e["unit"].id] = left.get(e["unit"].id, 0) - k
        return out

    def _retire(self, done: list) -> None:
        """Packages that were resolved (flown or by the war simulation) leave the plan and join `state.plan_done` with their verdict, so a later turn's mission can show them as ruins."""
        st = self.state
        nums = {pd["number"] for pd, _roll in done}
        for pd, roll in done:
            d = copy.deepcopy(pd)
            d.setdefault("extra", {})["done_roll"] = roll
            st.plan_done.append(d)
        st.plan = [d for d in st.plan if d["number"] not in nums]
        rt = {k: v for k, v in ((st.raids or {}).get("retask") or {}).items() if st.turn - v[0] <= RETASK_KEEP_TURNS}
        for pd, _roll in done:                                       # the re-tasking rule (`_retask_skip`): a target that was attacked is left alone for RETASK_TURNS turns
            o_ = pd.get("objective") or {}
            a_ = st.assets.get(o_.get("target_id", ""))
            if a_ is not None and o_.get("type") in ("STRIKE", "DEAD", "CAS") and not (pd.get("extra") or {}).get("scrub"):
                rt[a_.id] = [st.turn, a_.health]
        if st.raids is not None:
            st.raids["retask"] = rt

    def _resolve_turn(self, sim, skip=(), forces: dict | None = None, book: dict | None = None) -> tuple:
        """Resolve this turn's packages by the war simulation, except the numbers in `skip` (the ones flown). `forces`: package number (as text) -> the verdict the player saw as ruins.
        -> (results, the sortie book); a scrubbed package flew nothing and books nothing."""
        st = self.state
        book = {} if book is None else book
        results, done = [], []
        for pd in [d for d in st.plan if d["number"] not in skip]:
            pkg = Package.from_dict(pd)
            from . import cover_learn
            share = cover_learn.fighter_share(sim, st, pkg)                 # S234: before the roll, how much of its defence is red's fighters
            first_log_line = len(st.log)
            r = sim.resolve_abstract(st, pkg, force=(forces or {}).get(str(pd["number"])))
            self._tag_result(first_log_line, r)
            war_facts.sortie_by_dice(st, pkg, r)
            results.append(r)
            done.append((pd, r["roll"]))
            if not r.get("scrubbed"):
                self._book(book, pkg, r.get("lost_by") or {})
                if not r.get("held"):
                    cover_learn.note(st, pkg, r, share)                       # S234: a package that bled to red's fighters: more cover there next time
                    from . import red_cover_learn
                    red_cover_learn.note(st, pkg, r)                          # S234b: a red raid stopped by blue's fighters: more escort on that target next time
        self._retire(done)
        return results, book

    def _tag_result(self, first_index: int, result: dict) -> None:
        """WARLOGLOOK: the war-log lines a package's resolution just wrote (from `first_index` on): its result line gets the outcome tag (good / bad / held, from the
        resolver's own success / scrubbed / held), the lines after it the detail tag "d". Done here once, not in every resolver. A scrubbed package writes its own line
        ("Package #N ... was scrubbed"), not its result line: that first line is tagged. No line found: nothing is tagged (the line reads as an old one)."""
        st = self.state
        lines = result.get("lines") or []
        if not lines:
            return
        headline = str(lines[0]).strip()
        outcome = "bad"
        if result.get("success"):
            outcome = "good"
        elif result.get("scrubbed") or result.get("held"):
            outcome = "held"
        start = None
        for index in range(first_index, len(st.log)):
            _stamp, tag, text = log_parts(st.log[index])
            if tag == "" and text == headline:
                start = index
                break
        if start is None and result.get("scrubbed") and first_index < len(st.log):
            start = first_index
        if start is None:
            return
        st.tag_log(start, outcome)
        for index in range(start + 1, len(st.log)):
            st.tag_log(index, "d")

    def _flown_book(self, out: dict, flown: set, book: dict) -> None:
        """The sorties of a flown mission: the flights the manifest really built (`out["flights"]`, from apply_debrief) of the package that was flown and the merged ones really flown."""
        info = out.get("flights") or {}
        for pd in self.state.plan:
            if pd["number"] not in flown:
                continue
            pkg = Package.from_dict(pd)
            mine = {f.id for f in pkg.flights if f.id in info}
            self._book(book, pkg, {i: info[i]["lost"] for i in mine}, {i: info[i]["limped"] for i in mine}, {i: info[i]["flew"] for i in mine}, mine)

    # ---- results -------------------------------------------------------------------------------------
    def manifest(self) -> Manifest | None:
        return Manifest.from_dict(self.state.pending["manifest"]) if self.state and self.state.pending else None

    def poll(self, path=None):
        """-> (status, data, tally). status in none|stale|mismatch|busy|ok."""
        man = self.manifest()
        if man is None:
            return "none", None, None
        status, data = read_state_file(Path(path) if path else self.results_file(), man,
                                       None if path else self.state.pending["built_at"] - 2)
        return status, data, (tally(self.state, man, data) if status == "ok" else None)

    def results_file(self) -> Path:
        """Where the hook writes this sortie's results: the DCS server's own profile folder when SQE started the sortie on the local server (S161b), else the usual file."""
        pending = self.state.pending or {}
        if pending.get("server"):
            from . import dcs_server
            return dcs_server.server_state_path(self.settings.dcs_saves)
        return self.settings.state_file

    def server_start(self) -> tuple:
        """S161b (experimental, Settings): run the built sortie on the local DCS dedicated server. -> (ok, text for the user). The scripting patch is put back first
        when it is missing (the hook could not write its results without it). On success the pending sortie remembers that it runs on the server."""
        from . import dcs_server
        from . import settings as settings_module
        s = self.settings
        if self.state.pending is None:
            return False, "No sortie is built."
        if s.auto_patch_scripting and s.dcs_install and not dcs_server.scripting_is_patched(s.dcs_install):
            settings_module.patch_mission_scripting(s.dcs_install)
        ok, text = dcs_server.start_server(s.dcs_install, s.dcs_saves, s.sortie_miz, wait_for_client=True)
        if ok:
            self.state.pending["server"] = True
            self._keep_saved()
        return ok, text

    def server_stop(self) -> tuple:
        """S161b: stop the server this sortie runs on and put the user's server settings back. Does nothing when the sortie is not a server sortie."""
        pending = self.state.pending or {}
        if not pending.get("server"):
            return True, ""
        from . import dcs_server
        return dcs_server.stop_server(self.settings.dcs_saves)

    def load_manual(self, path):
        """Manually Submit: any file the user picks, checked against the pending sortie."""
        return self.poll(path)

    def abort(self) -> None:
        """Throw the built sortie away. The sortie counter goes back too (v0.41.0): it feeds the mission seed, so flying the same package again
        rebuilds the same layout (sites, spawns, patrols), and two test runs of one package can be compared."""
        self.server_stop()                              # S161b: a sortie on the local DCS server: the server goes down with it
        if self.state.pending is not None and self.state.sortie_counter > 0:
            self.state.sortie_counter -= 1
        self.state.pending = None
        self._keep_saved()

    def apply(self, data: dict) -> dict:
        """Accept results: apply the flown sortie, resolve the turn's other packages, send the turn's jets to refit, move the clock one turn (and through the night, night ops off), autosave."""
        st = self.state
        man = self.manifest()
        pend = st.pending
        self.server_stop()                              # S161b: the results are read (`data`): a server sortie's server stops and the user's server settings go back
        out = apply_debrief(st, man, data)
        if out["player"] == "lost":                 # you can't die: a lost jet means you bailed out and were rescued
            out["player"] = "ejected"
        pl = st.pilot or {"name": st.player.callsign, "sorties": 0, "flight_s": 0, "kills_air": 0, "kills_ground": 0,
                          "kills_ship": 0, "landings": 0, "rescues": 0, "airframes_lost": 0, "first_date": str(st.campaign_date())}
        pi = out["pilot"]
        pl["sorties"] += 1; pl["flight_s"] += pi["flight_s"]
        pl["kills_air"] += pi["ka"]; pl["kills_ground"] += pi["kg"]; pl["kills_ship"] += pi["ks"]
        pl["landings"] += 1 if out["player"] == "recovered" else 0
        if out["player"] == "ejected":
            pl["rescues"] += 1; pl["airframes_lost"] += 1
        elif out["player"] in ("captured", "interned"):             # S130b: you walked away, the jet is gone: an airframe lost, no rescue
            pl["airframes_lost"] += 1
        pl["last_date"] = str(st.campaign_date())
        st.pilot = pl
        out["objective"], out["objective_type"] = pend["objective"], pend["objective_type"]
        out["land_raid"] = bool((((pend.get("package_dict") or {}).get("extra")) or {}).get("land"))          # v0.41.394: the debrief of a raid on land does not talk about the fleet
        rng = self._rng(33 + 1000 * st.turn)
        out["story"] = narrative.debrief_story(out, st, rng)
        out["tempo"] = tempo.record(st, pend["objective_type"], tempo.tone_of(out), tempo.credits(out))      # v0.41.147: the flown result nudges the background jobs of its kind (and resets the idle clock)
        out.setdefault("lines", []).extend(out["tempo"])
        sim = self._sim(rng)
        t_end = float(data.get("time", 0) or 0)
        # their strike was really flown; the rest are dice. A merged raid (v0.41.351) is always flown: `apply_debrief` already settled it from the mission (shot down, got through, left early), so the war sim must not roll it again
        real = {m["number"] for m in pend.get("merged", []) if t_end >= m["tot_s"] + 90 or m.get("type") == "FLEET_DEFENSE"}
        out["merged_real"] = sorted(real)
        flown = {pend["package"]} | real
        war_facts.flown(st, pend, man, data, out, real)                     # before the other packages are resolved: they may change the same targets
        book = {}
        self._flown_book(out, flown, book)                                  # the mission's own sorties first: losses are already off `available` (apply_debrief)
        meanwhile, book = self._resolve_turn(sim, skip=flown, forces=pend.get("ruins"), book=book)      # ruins you saw = what happened
        out["meanwhile"] = meanwhile
        st.history.append({"day": st.day, "turn": st.turn, "date": str(st.campaign_date()), "sortie": man.sortie, "objective": pend["objective"], "player": out["player"],
                           "kills": out["pilot"]["ka"] + out["pilot"]["kg"] + out["pilot"]["ks"], "flight_min": out["pilot"]["flight_s"] // 60,
                           "blue_air_lost": out["blue_air_lost"], "red_air_lost": out["red_air_lost"],
                           "target_damage": out["target_damage"]})
        self._awacs_flown = any(x.slot == "AWACS" for pd in st.plan if pd["number"] in flown for x in Package.from_dict(pd).support)      # v0.41.348: a flown AWACS keeps its own result (no war-sim loss roll this turn; `_tick` reads and clears it)
        self._retire([(pd, {"success": bool(out.get("target_damage", 0.0) >= 0.3) if pd["number"] == pend["package"] else True}) for pd in st.plan if pd["number"] in flown])
        st.pending = None
        out["turn_label"] = self.turn_label()
        out["night"] = self.advance_turn(book, sim)                         # the turn ends; the night after it is resolved for you when night ops are off
        out["status"] = st.status
        self._announce_results = True               # started by the save that holds them, this one or a later one
        self._keep_saved()
        return out
