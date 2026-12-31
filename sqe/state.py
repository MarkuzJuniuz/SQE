"""Campaign state and the .sqe save format (human-readable JSON, versioned)."""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from . import FORMAT_VERSION, COMPAT_ERA, MIN_COMPAT_ERA, __version__, clock, war_facts
from .models import (Base, BaseKind, Squadron, EnemyAsset, AssetKind, EnemyAirWing, wing_from_dict, PlayerProfile, OLD_TAG_NAMES)


def _upgrade_cap_tags(*parts) -> None:
    """S52: walk the saved plan, the resolved plan and the patrol state and give every old "BASECAP" / "CVCAP" flight tag or patrol kind its new name (models.OLD_TAG_NAMES).
    Done once, on load, so no other code compares against the old names. Only the `tag` and `kind` keys are touched."""
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("tag", "kind") and isinstance(v, str) and v in OLD_TAG_NAMES:
                    x[k] = OLD_TAG_NAMES[v]
                elif k == "task" and isinstance(v, str) and v.startswith("HAVCAP ("):
                    x[k] = "HVAACAP (" + v[len("HAVCAP ("):]          # S192: the stored label "HAVCAP (guards the AWACS)" of a planned guard flight
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for p in parts:
        walk(p)


_OLD_RUNWAY_TEXT = re.compile(r"^Crater the runway at (.+) \((\d+) aircraft\)$")


def _upgrade_runway_text(*parts) -> None:
    """S78 open point: a package planned before v0.41.435 stored its description as "Crater the runway at <field> (<n> aircraft)"; today's runway strike reads "OCA: Runway Strike,
    <field> (<n> aircraft)" (`war.py`). Walk the plan, the resolved plan, the pending sortie and the history (their objective dicts) on load and map exactly that pattern, only under the
    `description` key (and the plain-text `objective` of a history or pending entry, which holds the same sentence). The war log keeps what it said at the time."""
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("description", "objective") and isinstance(v, str):
                    m = _OLD_RUNWAY_TEXT.match(v)
                    if m:
                        x[k] = f"OCA: Runway Strike, {m.group(1)} ({m.group(2)} aircraft)"
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for p in parts:
        walk(p)


def _upgrade_tactical_edge(ground) -> None:
    """S88 R3: the two Tactical Edge switches were app settings the engine copied into `ground` on every open, under their old names. Move an old key to its new name
    (`pilot_influence` -> `tactical_edge`, `tempo_decay` -> `tactical_edge_decay`) on load, in place; the new key wins if both exist. A save with neither key gets the
    readers' defaults (edge on, decay off), as before. No format bump: saving writes only the new names."""
    if not isinstance(ground, dict):
        return
    for old, new in (("pilot_influence", "tactical_edge"), ("tempo_decay", "tactical_edge_decay")):
        if old in ground:
            val = ground.pop(old)
            ground.setdefault(new, val)


def _upgrade_su34(x) -> None:
    """S106 (XO 2026-11-18): the Su-34 is gone from red's order of battle; an old save's Su-34s become Su-24Ms, one for one. Walks the raw saved dict in place, once, on load:
    a "Su_34" value becomes "Su_24M" (squadron aircraft, flight and raid types, a wing's `types` list, which then loses the repeat), a "Su-34" inside a text becomes "Su-24M",
    and a count table keyed "Su_34" adds its number to the "Su_24M" key. No format bump: the jets are the same jets, only the type name changes."""
    def fix(s):
        return "Su_24M" if s == "Su_34" else (s.replace("Su-34", "Su-24M") if "Su-34" in s else s)
    if isinstance(x, dict):
        for k in list(x):
            v = x[k]
            if k == "Su_34":
                del x[k]
                if isinstance(v, (int, float)) and isinstance(x.get("Su_24M"), (int, float)):
                    x["Su_24M"] += v
                else:
                    x.setdefault("Su_24M", v)
                    v = x["Su_24M"]
            if isinstance(v, str):
                if k != "Su_24M" or v != "Su_24M":
                    x[k] = fix(v)
            else:
                _upgrade_su34(v)
    elif isinstance(x, list):
        changed = False
        for i, v in enumerate(x):
            if isinstance(v, str):
                n = fix(v)
                changed = changed or n != v
                x[i] = n
            else:
                _upgrade_su34(v)
        if changed and all(isinstance(v, str) for v in x) and len(set(x)) < len(x):
            x[:] = list(dict.fromkeys(x))


class SaveIncompatible(Exception):
    """A campaign file this build cannot open. `kind`: "older" (saved by an earlier SQE), "newer" (a later one), "damaged" (not a readable save).
    The GUI turns it into the friendly dialog; `info()` is what the file says about itself."""
    def __init__(self, d: dict, kind: str, why: str = ""):
        super().__init__(f"{kind}: {why}")
        self.kind, self.why, self.d = kind, why, d or {}

    def info(self) -> dict:
        d = self.d
        pl = d.get("player")
        if not isinstance(pl, dict):                  # a damaged file may hold anything: the dialog must still come up
            pl = {}
        squadrons = d.get("squadrons")
        sq = {}
        if isinstance(squadrons, dict):
            sq = squadrons.get(str(pl.get("squadron_id", "")))
        if not isinstance(sq, dict):
            sq = {}
        return {"name": d.get("name", ""), "day": d.get("day"), "saved_by": d.get("app_version"), "level": d.get("level"), "aircraft": sq.get("aircraft"),
                "squadron_id": pl.get("squadron_id")}


# ---- writing save files (CAMPAIGNPAGE) -------------------------------------------------------------------------------------------------
RETRY_WAITS = (0.1, 0.15, 0.25)           # seconds between the four tries to give a written file its name


def _take_name(temporary: Path, path: Path, new: bool) -> None:
    """The temporary file gets the real name. A virus scanner, a sync tool or another program that reads the file refuses that for a moment, so it is
    tried again. A read-only file stays refused: no waiting for that one. Nor is a file written over that changed during the wait (a sync tool put a newer
    version there): that is a failed save, and the next one sees the change and goes beside it."""
    before = _stamp_or_none(path)
    for wait in RETRY_WAITS + (None,):
        try:
            if new:
                os.rename(temporary, path)            # on Windows a rename refuses to write over a file
            else:
                os.replace(temporary, path)
            return
        except PermissionError:                       # never FileExistsError: a new file does not wait for another to go away
            is_read_only = path.is_file() and not os.access(path, os.W_OK)
            if wait is None or is_read_only:
                raise
            time.sleep(wait)
            if _stamp_or_none(path) != before:
                raise


def _stamp_or_none(path: Path):
    try:
        return file_stamp(path)
    except OSError:
        return None


def write_whole(path: str | Path, text: str, new: bool = False) -> tuple:
    """Write a file in one piece: a temporary file beside it first, then it takes the real name. A failure leaves what was there as it was.
    `new`: the file must not exist yet; one that does is never written over (FileExistsError). -> the written file as `file_mark` sees it."""
    path = Path(path)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")       # a second SQE window has its own
    content = text.replace("\n", os.linesep).encode("utf-8")           # what a file opened as text would get
    try:
        with open(temporary, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())                 # on the disk before the old file is replaced
        stamp = file_stamp(temporary)                  # a rename keeps it
        if new:
            if path.exists():
                raise FileExistsError(f"{path} is already there")
        else:
            _carry_creation_time(path, temporary)
        _take_name(temporary, path, new)
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass
    return stamp, hashlib.sha1(content).hexdigest()


def file_stamp(path: str | Path) -> tuple:
    """What the folder says about a file (time, size, file number): quick to ask, and enough to see that nothing has touched it."""
    status = os.stat(path)
    return status.st_mtime_ns, status.st_size, status.st_ino


def content_mark(path: str | Path) -> str:
    """A short mark of a file's content: the same content, the same mark, whatever its time says (sync tools touch times)."""
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def file_mark(path: str | Path) -> tuple:
    """(stamp, content mark) of a file."""
    return file_stamp(path), content_mark(path)


def _carry_creation_time(old: Path, new: Path) -> None:
    """Windows: give the replacing file the creation time of the file it replaces. The Campaigns page shows that time for a save from before `created`
    was written, and without this every save would reset it. Never fails a save."""
    if os.name != "nt" or not old.exists():
        return
    try:
        import ctypes
        from ctypes import wintypes
        born = os.stat(old).st_birthtime_ns // 100 + 116444736000000000           # Windows counts 100 ns steps from 1601
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(new), 0x100, 7, None, 3, 0x80, None)          # write attributes only; open the existing file
        if handle == wintypes.HANDLE(-1).value:
            return
        stamp = wintypes.FILETIME(born & 0xFFFFFFFF, born >> 32)
        kernel.SetFileTime(handle, ctypes.byref(stamp), None, None)
        kernel.CloseHandle(handle)
    except (OSError, AttributeError, ValueError):
        pass


def backup_key(path: str | Path, backups_dir: str | Path) -> str:
    """The name the backups of one save FILE carry: its stem. A file outside the saves folder gets a mark for its folder too, so it cannot push out
    the backups of a file of the same name inside."""
    path = Path(path)
    saves_folder = os.path.normcase(os.path.abspath(Path(backups_dir).parent))
    own_folder = os.path.normcase(os.path.abspath(path.parent))
    if own_folder == saves_folder:
        return path.stem
    folder_mark = hashlib.sha1(own_folder.encode("utf-8")).hexdigest()[:6]
    return f"{path.stem}~ext{folder_mark}"


def back_up(path: str | Path, backups_dir: str | Path, keep: int = 6) -> None:
    """Copy a save into the backups folder as `<key>~<date>_<time>_<microseconds>.sqe` and keep the newest `keep` of THIS file. Backups named any other
    way (the older ones by campaign name, those of other files) are never counted and never removed."""
    folder = Path(backups_dir)
    folder.mkdir(parents=True, exist_ok=True)
    key = backup_key(path, folder)
    pattern = re.compile(re.escape(key) + r"~(\d{8}_\d{6}_\d{6})\.sqe", re.IGNORECASE)
    own = []
    newest = ""
    for candidate in folder.iterdir():
        found = pattern.fullmatch(candidate.name)
        if found:
            own.append(candidate)
            newest = max(newest, found.group(1))
    copy = folder / f"{key}~{_next_stamp(newest)}.sqe"
    shutil.copy2(path, copy)
    own.append(copy)
    own.sort(key=_file_name)
    for old in own[:-keep]:
        old.unlink(missing_ok=True)


def _next_stamp(newest: str) -> str:
    """The time now as a backup's stamp, but always after the newest one there is: the names sort in the order of the saves even when the PC's clock
    went back (else the copy just made would be the one thrown away)."""
    form = "%Y%m%d_%H%M%S_%f"
    moment = datetime.now()
    if newest:
        try:
            moment = max(moment, datetime.strptime(newest, form) + timedelta(microseconds=1))
        except (ValueError, OverflowError):
            pass
    return moment.strftime(form)


def _file_name(path: Path) -> str:
    return path.name.lower()


_OLD_STAMP = re.compile(r"^\[day (\d+) (\d\d)(\d\d)\] ")     # S129: the war-log stamp before v0.41.538


# A fresh campaign id (a dataclass default must be built by a function, so each campaign gets its own).
def _new_campaign_id() -> str:
    return uuid.uuid4().hex[:10]


# WARLOGLOOK (XO 2026-12-09: "make the war log look similar to the theater wide reports"): a war-log line may carry ONE tag right after its stamp, so the War Log can colour
# a package's result like the after-action report. "{good}" / "{bad}" / "{held}" = a package's result line (succeeded / failed / scrubbed or turned back), "{d}" = a detail
# line of that package, "{you}" = a line of your own sortie. Example: "[Day 2, 04:00] {good} Strike: destroy X: objective achieved". The save stays a list of strings;
# every reader goes through `log_parts` / `log_text`. Old saves have no tags (their lines read as before).
LOG_TAGS = ("good", "bad", "held", "d", "you")
_LOG_LINE_RE = re.compile(r"^(\[[^\]]*\]) (?:\{(good|bad|held|d|you)\} )?(.*)$", re.S)


def log_parts(entry) -> tuple:
    """A war-log entry -> (stamp, tag, text): "[Day 2, 04:00]", "good" or "", the line itself. An entry with no stamp (or not text) -> ("", "", its text)."""
    if not isinstance(entry, str):
        return "", "", str(entry)
    match = _LOG_LINE_RE.match(entry)
    if match is None:
        return "", "", entry
    return match.group(1), match.group(2) or "", match.group(3)


def log_text(entry) -> str:
    """A war-log entry as plain text, the tag taken out: "[Day 2, 04:00] Strike: destroy X: objective achieved"."""
    stamp, _tag, text = log_parts(entry)
    if not stamp:
        return text
    return f"{stamp} {text}"


@dataclass
class CampaignState:
    name: str
    theatre: str = "caucasus"
    level: int = 2
    a10_variant: str = "A-10C"                     # S103a (Era Equipment): chosen when the campaign is created and never changed; an old save loads as the A-10C / F-14B(U) / Link 16 on it always was (no format change: the loader defaults the three)
    f14_variant: str = "F-14BU"
    link16: bool = True                            # False: no jet is a Link 16 member or donor (no STN codes, no package net, no briefing text)
    supercarrier: bool = False                     # SUPERCARRIER (XO 2026-12-09): the carrier is the DCS Supercarrier (needs the module), chosen at creation and never changed; an old save is the free Stennis
    campaign_id: str = field(default_factory=_new_campaign_id)
    day: int = 1
    start_hour: int = 8                            # S90 J5b: the hour Day 1 / turn 0 starts (the theatre pack's `start_hour`, fixed when the campaign is created; an old save has none = 8, the Caucasus clock). `clock.use` makes it the current one
    turn: int = 0                                  # v0.41.334: the clock (clock.py): four-hour turns since 08:00 (S25; two-hour before) on Day 1; `day` stays equal to clock.day_of(turn). Session._tick moves it one turn at a time (v0.41.337, Phase 3)
    sortie_counter: int = 0
    player: PlayerProfile | None = None
    bases: dict = field(default_factory=dict)
    squadrons: dict = field(default_factory=dict)
    assets: dict = field(default_factory=dict)
    enemy_air: list = field(default_factory=list)
    plan: list = field(default_factory=list)       # today's packages as dicts, the ones not resolved yet (v0.41.337: a package leaves the plan when its turn is resolved)
    plan_done: list = field(default_factory=list)  # v0.41.337 (Phase 3): today's packages that were resolved, with the verdict (`extra["done_roll"]`): earlier packages that may show as ruins (Session.ruin_candidates). Cleared at midnight
    pending: dict | None = None                    # the sortie that has been built but not yet debriefed
    history: list = field(default_factory=list)    # one dict per debriefed sortie
    log: list = field(default_factory=list)
    status: str = "ACTIVE"                         # ACTIVE | VICTORY | DEFEAT
    start_date: str = "2006-06-12"                 # campaign day 1 (year 2006: the F-14B(U) and the A-10C both in service; the Tomcat is kept past its real retirement)
    night_ops: bool = True                         # always True since v0.41.366 (S18): night turns always plan; kept so old saves load
    pilot: dict = field(default_factory=dict)      # your pilot log
    front: int = 0                                 # how far the war has advanced: tiers up to front+2 are open for tasking
    front_days: int = 0                            # days spent at this stage (the anti-stall clock)
    ground: dict = field(default_factory=dict)     # the ground war (ground.py): sectors, strengths, the line, fallen fields
    tempo: dict = field(default_factory=dict)      # v0.41.147: air tempo by job kind (tempo.py): the player's flown results nudge the AI flights' odds
    raids: dict = field(default_factory=dict)      # Red raids and emergencies (raids.py): today's surprise raids, the emergency in play, postponed packages
    red_air: dict = field(default_factory=dict)    # the enemy's air tasking for the day (redair.py): patrol and sweep pairs, windows, stations
    barcap: dict = field(default_factory=dict)     # v0.41.73: today's BARCAP areas for both sides (barcap.py): stations per defended asset and direction
    sams: dict = field(default_factory=dict)       # air defence that rebuilds and moves (sams.py): day each site went down, moves made, original positions
    blue_assets: dict = field(default_factory=dict)  # Blue supply sites (fuel farms, forward depot): same record as the enemy assets
    support_assets: dict = field(default_factory=dict)   # v0.41.87: tankers and AWACS as assets with airframe counts (support_assets.py)
    fleet: dict = field(default_factory=dict)        # v0.41.257: the carrier group's losses (fleet.py): a sunk carrier's days away, sunk escorts; {} = all afloat
    blue_sams: dict = field(default_factory=dict)    # v0.41.62: Blue's air defence sites (bsam_<field>_pat / hawk / aaa): the same record as red's SAM assets (sams.py)
    war_events: list = field(default_factory=list)   # what happened in the war in the last days, for a companion app (war_facts.py); nothing in the campaign reads it
    created: str = ""                                # CAMPAIGNPAGE: when the campaign was created (ISO time), written once; "" in an older save, which never gets one

    def __post_init__(self) -> None:
        clock.use(self.start_hour)                     # S90 J5b: the clock's Day 1 starts at this campaign's hour from the moment it exists (created or loaded)

    # ---- helpers ------------------------------------------------------------------------
    def campaign_date(self):
        from datetime import date, timedelta
        return date.fromisoformat(self.start_date) + timedelta(days=self.day - 1)

    def note(self, text: str, tag: str = "") -> None:
        """A war-log line. `tag` (WARLOGLOOK): "good" / "bad" / "held" on a package's result line, "d" on its detail lines, "you" on your sortie's lines; see `log_parts`."""
        from . import clock
        m = clock.minute(self.turn) % clock.DAY_MIN                    # v0.41.337: [day N HHMM] (the clock's day, so a note written as the clock crosses midnight belongs to the new day)
        stamp = f"[Day {clock.day_of(self.turn)}, {m // 60:02d}:{m % 60:02d}]"          # S129: "[Day 1, 12:00]", the header's form (an old save's "[day 1 1200]" is mapped on load)
        if tag in LOG_TAGS:
            self.log.append(f"{stamp} {{{tag}}} {text}")
        else:
            self.log.append(f"{stamp} {text}")

    def tag_log(self, index: int, tag: str) -> None:
        """WARLOGLOOK: give the war-log line at `index` its tag, after the fact (a line that already has one, or is not a stamped text line, is left as it is)."""
        entry = self.log[index]
        if not isinstance(entry, str) or tag not in LOG_TAGS:
            return
        stamp, old_tag, text = log_parts(entry)
        if old_tag or not stamp:
            return
        self.log[index] = f"{stamp} {{{tag}}} {text}"

    def enemy_air_at(self, asset_id: str):
        return next((w for w in self.enemy_air if w.base_asset_id == asset_id), None)

    def squadrons_for(self, aircraft_key: str) -> list:
        return [s for s in self.squadrons.values() if s.aircraft == aircraft_key]

    # ---- serialisation ------------------------------------------------------------------
    def to_dict(self) -> dict:
        data = {
            "format": FORMAT_VERSION, "compat": COMPAT_ERA, "app_version": __version__, "saved": datetime.now().isoformat(timespec="seconds"),
            "name": self.name, "theatre": self.theatre, "level": self.level, "campaign_id": self.campaign_id,
            "a10_variant": self.a10_variant, "f14_variant": self.f14_variant, "link16": self.link16, "supercarrier": self.supercarrier,
            "day": self.day, "turn": self.turn, "start_hour": self.start_hour, "turn_min": clock.TURN_MIN, "sortie_counter": self.sortie_counter, "status": self.status,
            "start_date": self.start_date, "night_ops": self.night_ops, "pilot": self.pilot,
            "front": self.front, "front_days": self.front_days, "ground": self.ground,
            "player": asdict(self.player) if self.player else None,
            "bases": {k: {**asdict(v), "kind": v.kind.value} for k, v in self.bases.items()},
            "squadrons": {k: asdict(v) for k, v in self.squadrons.items()},
            "assets": {k: {**asdict(v), "kind": v.kind.value} for k, v in self.assets.items()},
            "enemy_air": [asdict(w) for w in self.enemy_air],
            "raids": self.raids,
            "tempo": self.tempo,
            "sams": self.sams,
            "red_air": self.red_air,
            "barcap": self.barcap,
            "support_assets": self.support_assets,
            "fleet": self.fleet,
            "war_events": self.war_events,
            "blue_assets": {k: {**asdict(v), "kind": v.kind.value} for k, v in self.blue_assets.items()},
            "blue_sams": {k: {**asdict(v), "kind": v.kind.value} for k, v in self.blue_sams.items()},
            "plan": self.plan, "plan_done": self.plan_done, "pending": self.pending, "history": self.history[-300:], "log": self.log[-400:],
        }
        if self.created:                      # an older save has none: nothing is made up for it
            data["created"] = self.created
        return data

    @classmethod
    def from_dict(cls, d: dict) -> "CampaignState":
        if d.get("format", 1) > FORMAT_VERSION:
            raise ValueError("This campaign was saved by a newer version of SQE.")
        if d.get("format", 1) < 4:
            raise ValueError("This campaign was saved by an older SQE (before depth tiers and SAM garrisons, v0.8). "
                             "The enemy order of battle changed, so it cannot be loaded; please start a new campaign.")
        if d.get("format", 1) < 7:
            raise ValueError("This campaign was saved before the refit clock (v0.41.334): jets now need time on the ground between sorties, and replacements, "
                             "runway repairs and tankers follow new rules, so it cannot be loaded; please start a new campaign.")
        if int(d.get("turn_min", 120)) != clock.TURN_MIN:         # S25: every clock in a save (turn, idle counter, craters, move_until, raid and support clocks) counts turns of its own length; a missing field is the old 2-hour clock
            raise ValueError(f"This campaign was saved with {int(d.get('turn_min', 120)) // 60}-hour turns; turns are now {clock.TURN_MIN // 60} hours, so its dates cannot be read. Please start a new campaign.")
        _upgrade_su34(d)                                                  # S106: an old save's Su-34s are Su-24Ms now
        s = cls(name=d["name"], theatre=d.get("theatre", "caucasus"), level=d.get("level", 2),
                campaign_id=d.get("campaign_id", uuid.uuid4().hex[:10]), day=d.get("day", 1), turn=int(d.get("turn", 0)), start_hour=int(d.get("start_hour", 8)),
                sortie_counter=d.get("sortie_counter", 0), status=d.get("status", "ACTIVE"),
                start_date=d.get("start_date", "2004-06-12"), night_ops=True, pilot=d.get("pilot", {}),
                a10_variant=d.get("a10_variant", "A-10C"), f14_variant=d.get("f14_variant", "F-14BU"), link16=bool(d.get("link16", True)), supercarrier=bool(d.get("supercarrier", False)),
                front=d.get("front", 0), front_days=d.get("front_days", 0), created=str(d.get("created") or ""))
        s.player = PlayerProfile(**d["player"]) if d.get("player") else None
        s.bases = {k: Base(**{**v, "kind": BaseKind(v["kind"])}) for k, v in d["bases"].items()}
        s.squadrons = {k: Squadron(**v) for k, v in d["squadrons"].items()}
        for squadron in s.squadrons.values():
            if squadron.role == "havcap":                                    # S192: the guard squadrons' role was renamed from "havcap" to "hvaacap"
                squadron.role = "hvaacap"
        s.assets = {k: EnemyAsset(**{**v, "kind": AssetKind(v["kind"])}) for k, v in d["assets"].items()}
        s.enemy_air = [wing_from_dict(w) for w in d["enemy_air"]]
        s.ground = d.get("ground") or {}
        _upgrade_tactical_edge(s.ground)                                  # S88 R3: old saves hold the two Tactical Edge switches under their old names
        if s.ground and int(s.ground.get("v", 1)) < 3:
            raise ValueError("This campaign was saved before the Campaign Revamp supply stage (v0.41.144): the ground war and its supply sites changed, so it cannot be loaded. Please start a new campaign.")
        s.raids = d.get("raids") or {}
        s.tempo = d.get("tempo") or {}
        s.sams = d.get("sams") or {}
        s.red_air = d.get("red_air") or {}
        s.barcap = d.get("barcap") or {}
        s.war_events = war_facts.clean(d.get("war_events"))               # missing in an older save: nothing written down yet
        s.fleet = d.get("fleet") or {}                                    # missing in an older save: nothing sunk
        s.support_assets = d.get("support_assets") or {}                 # missing in an older save: support_assets.ensure
        s.blue_assets = {k: EnemyAsset(**{**v, "kind": AssetKind(v["kind"])}) for k, v in (d.get("blue_assets") or {}).items()}
        s.blue_sams = {k: EnemyAsset(**{**v, "kind": AssetKind(v["kind"])}) for k, v in (d.get("blue_sams") or {}).items()}      # missing in an older save: sams.ensure_blue_sams builds them from each field's `defense`
        s.plan, s.pending = d.get("plan", []), d.get("pending")
        s.plan_done = d.get("plan_done") or []                            # missing in a save from before v0.41.337: nothing resolved yet today
        # Rewrites an old log stamp to the "[Day n, hh:mm]" form.
        def new_log_stamp(match):
            return f"[Day {match.group(1)}, {match.group(2)}:{match.group(3)}] "

        s.history, s.log = d.get("history", []), [_OLD_STAMP.sub(new_log_stamp, x, count=1) if isinstance(x, str) else x for x in d.get("log", [])]
        _upgrade_runway_text(s.plan, s.plan_done, s.pending, s.history)                # S78: the old runway-strike description
        _upgrade_cap_tags(s.plan, s.plan_done, s.barcap, s.pending)                  # S52: a save from before the rename holds "BASECAP" / "CVCAP" in flight tags and patrol kinds
        if not s.ground:                           # a campaign from before the ground war (format 4): give it one for its level
            from . import ground
            if ground.ensure(s):
                s.note("The ground war is now simulated: the front is split into sectors held by both sides (see the Campaign page).")
        return s

    def save(self, path: str | Path, backups_dir: str | Path | None = None, keep: int = 6, new: bool = False) -> tuple:
        """Write the campaign to `path` (`new`: only if no file is there) and put a copy into the backups. -> its `file_mark`."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mark = write_whole(path, json.dumps(self.to_dict(), indent=1), new)
        if backups_dir:
            try:
                back_up(path, backups_dir, keep)
            except OSError as error:                  # the save itself is written: a failed backup must not report it as lost
                print(f"SQE: no backup of {path.name} could be made: {error}", file=sys.stderr)
        return mark

    @classmethod
    def load(cls, path: str | Path) -> "CampaignState":
        """Load a save, or raise SaveIncompatible (never a bare traceback) when this build cannot read it."""
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise ValueError("not a campaign")
        except Exception as e:
            raise SaveIncompatible({}, "damaged", str(e)) from e
        return cls.from_data(d)

    @classmethod
    def from_data(cls, d: dict) -> "CampaignState":
        """The same for a save that is already read (`d` is changed in place by the upgrades of older saves)."""
        try:
            file_format = int(d.get("format", 1))
            file_era = int(d.get("compat", COMPAT_ERA))
        except Exception as e:
            raise SaveIncompatible(d, "damaged", str(e)) from e
        if file_format > FORMAT_VERSION or file_era > COMPAT_ERA:
            raise SaveIncompatible(d, "newer", "saved by a newer SQE")
        if file_era < MIN_COMPAT_ERA:
            raise SaveIncompatible(d, "older", "saved before a format change this build cannot read")
        try:
            return cls.from_dict(d)
        except SaveIncompatible:
            raise
        except Exception as e:
            raise SaveIncompatible(d, "older", f"{type(e).__name__}: {e}") from e
