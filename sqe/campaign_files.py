"""The campaign files of the saves folder: what the Campaigns page lists, the file of a new campaign, rename, duplicate and delete. No Qt in here.

The rule of this module: a save is never lost. Nothing is ever written over another file, a delete is a move into `deleted`, and listing writes nothing.
Only the files directly in the saves folder are listed: `backups` and `deleted` are folders of their own inside it."""
from __future__ import annotations
import contextlib
import json
import os
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from . import CAMPAIGN_EXT, clock, theatres
from .aircraft import AIRCRAFT
from .difficulty import LEVELS
from .state import CampaignState, SaveIncompatible, write_whole

DELETED_FOLDER = "deleted"
KEPT_FOLDERS = ("backups", DELETED_FOLDER)      # inside the saves folder: what is in them is kept, never played in
NAME_LIMIT = 80                  # the longest campaign name a rename takes
FILE_NAME_LIMIT = 60             # the longest name part of a file name (Windows paths are short)
STATE_WORDS = {"ACTIVE": "running", "VICTORY": "won", "DEFEAT": "lost"}


class CampaignFileError(Exception):
    """A file operation that is refused; the text is for the player."""


# ---- names and paths ----------------------------------------------------------------------------------------------------------------------
def safe_name(name: str) -> str:
    """A campaign name as part of a file name: letters, digits, "-", "_" and spaces; anything else becomes "_"."""
    letters = []
    for letter in str(name):
        if letter.isalnum() or letter in "-_ ":
            letters.append(letter)
        else:
            letters.append("_")
    safe = "".join(letters).strip()[:FILE_NAME_LIMIT].strip()
    if not safe:
        return "campaign"
    return safe


def new_campaign_path(folder: str | Path, name: str, campaign_id: str) -> Path:
    return Path(folder) / f"{safe_name(name)}_{campaign_id}{CAMPAIGN_EXT}"


def same_file(first, second) -> bool:
    """Do two paths name the same file (Windows: whatever the case or the slashes)?"""
    if not first or not second:
        return False
    one = os.path.normcase(os.path.realpath(str(first)))
    other = os.path.normcase(os.path.realpath(str(second)))
    return one == other


def is_kept_copy(path: str | Path, folder: str | Path) -> bool:
    """Is this file in `backups` or `deleted` of the saves folder, at any depth (by its own path or by where a link leads)?"""
    for name in KEPT_FOLDERS:
        kept = Path(folder) / name
        for own, inside in ((os.path.abspath(path), os.path.abspath(kept)), (os.path.realpath(path), os.path.realpath(kept))):
            if os.path.normcase(own).startswith(os.path.normcase(inside) + os.sep):
                return True
    return False


def copy_out(source: str | Path, folder: str | Path) -> Path:
    """A kept file (a backup, a deleted campaign) as a new campaign file in `folder`: the same campaign, the same id, byte for byte. The source stays.
    Raises SaveIncompatible for a file this build cannot open (and copies nothing)."""
    source = Path(source)
    folder = Path(folder)
    content = source.read_bytes()
    try:
        text = content.decode("utf-8")
    except UnicodeError as error:
        raise SaveIncompatible({}, "damaged", str(error)) from error
    check_openable(text)
    data = json.loads(text)
    wanted = new_campaign_path(folder, data.get("name") or source.stem, str(data.get("campaign_id") or "copy"))
    folder.mkdir(parents=True, exist_ok=True)
    target = free_path(folder, wanted.name)
    with open(target, "xb") as stream:              # "x": never over a file
        try:
            stream.write(content)
        except OSError:
            stream.close()
            target.unlink(missing_ok=True)
            raise
    return target


def free_path(folder: str | Path, file_name: str) -> Path:
    """A path in `folder` that nothing has: the name itself, else "name (2).sqe", "name (3).sqe", ..."""
    folder = Path(folder)
    candidate = folder / file_name
    stem = Path(file_name).stem
    suffix = Path(file_name).suffix
    number = 2
    while candidate.exists():
        candidate = folder / f"{stem} ({number}){suffix}"
        number += 1
    return candidate


# ---- reading ------------------------------------------------------------------------------------------------------------------------------
@dataclass
class CampaignRow:
    """What one save file says about itself. `problem` is "" for a save this build can open, else why it cannot ("damaged", "older", "newer", "unreadable")."""
    path: Path
    name: str = ""
    map_name: str = ""
    jet: str = ""
    squadron: str = ""
    difficulty: str = ""
    day: int = 0
    date: date | None = None
    sorties: int = 0
    state: str = ""
    created: float = 0.0               # seconds since 1970
    last_played: float = 0.0           # seconds since 1970
    campaign_id: str = ""
    problem: str = ""
    saved_by: str = ""                 # the SQE version that wrote it


@contextlib.contextmanager
def _keep_game_settings():
    """Reading a save sets the campaign clock (and may set the theatre) for the whole program: put back what the open campaign had."""
    start_minute = clock.START_MIN
    theatre = theatres.active()["id"]
    try:
        yield
    finally:
        clock.START_MIN = start_minute
        if theatres.active()["id"] != theatre:
            theatres.use(theatre)


def check_openable(text: str) -> None:
    """Raise SaveIncompatible when this build cannot open a save with this content."""
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("not a campaign")
    except Exception as error:
        raise SaveIncompatible({}, "damaged", str(error)) from error
    with _keep_game_settings():
        CampaignState.from_data(data)


def _section(data: dict, key: str) -> dict:
    value = data.get(key)
    if isinstance(value, dict):
        return value
    return {}


def _whole_number(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0


def _time_of(value) -> float:
    """An ISO time from a save ("2026-12-31T14:05:09") as seconds; 0 when it is none."""
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return 0.0


def _file_created(status) -> float:
    birth = getattr(status, "st_birthtime", None)
    if birth is None:
        return status.st_ctime
    return birth


def _fill_row(row: CampaignRow, data: dict, map_names: dict) -> None:
    """The columns from a save's own content. Every field may be missing or odd: an old, a newer or a damaged save is listed too."""
    row.name = str(data.get("name") or row.name)
    row.campaign_id = str(data.get("campaign_id") or "")
    row.saved_by = str(data.get("app_version") or "")
    theatre_id = str(data.get("theatre") or "caucasus")
    row.map_name = str(map_names.get(theatre_id, theatre_id))
    player = _section(data, "player")
    squadron = _section(_section(data, "squadrons"), str(player.get("squadron_id") or ""))
    aircraft_key = str(player.get("aircraft") or squadron.get("aircraft") or "")
    if aircraft_key in AIRCRAFT:
        row.jet = AIRCRAFT[aircraft_key].display
    else:
        row.jet = aircraft_key
    row.squadron = str(squadron.get("name") or "")
    level = _whole_number(data.get("level"))
    if level in LEVELS:
        row.difficulty = LEVELS[level].name
    row.day = _whole_number(data.get("day"))
    if row.day > 0:
        try:
            row.date = date.fromisoformat(str(data.get("start_date"))) + timedelta(days=row.day - 1)
        except (TypeError, ValueError, OverflowError):
            row.date = None
    row.sorties = _whole_number(_section(data, "pilot").get("sorties"))
    row.state = STATE_WORDS.get(str(data.get("status") or "ACTIVE"), "")
    created = _time_of(data.get("created"))
    if created:
        row.created = created
    saved = _time_of(data.get("saved"))
    if saved:
        row.last_played = saved


def read_row(path: str | Path, map_names: dict | None = None) -> CampaignRow:
    """One file as a row. It only reads."""
    path = Path(path)
    if map_names is None:
        map_names = theatres.available()
    row = CampaignRow(path=path, name=path.stem)
    try:
        status = path.stat()
        row.created = _file_created(status)          # an older save has no `created`: the file's own date, and nothing is written
        row.last_played = status.st_mtime
        text = path.read_text(encoding="utf-8")
    except OSError:
        row.problem = "unreadable"
        return row
    except UnicodeError:
        row.problem = "damaged"
        return row
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("not a campaign")
        _fill_row(row, data, map_names)
        with _keep_game_settings():
            CampaignState.from_data(data)            # the same test Open makes (it upgrades `data` in place, so it comes last)
    except SaveIncompatible as error:
        row.problem = error.kind
    except Exception:
        row.problem = "damaged"
    return row


def _last_played(row: CampaignRow) -> float:
    return row.last_played


class CampaignList:
    """The rows of the saves folder. A file is read once; it is read again only when its path, time or size changed."""

    def __init__(self):
        self._cache = {}
        self.reads = 0                               # files really read (the tests look at it)

    def forget(self, path) -> None:
        self._cache.pop(os.path.normcase(str(path)), None)

    def files(self, folder: str | Path) -> list:
        """The campaign files directly in `folder`."""
        folder = Path(folder)
        paths = []
        if folder.is_dir():
            for path in folder.iterdir():
                if path.suffix.lower() == CAMPAIGN_EXT and path.is_file():
                    paths.append(path)
        return paths

    def row(self, path: Path, map_names: dict | None = None) -> CampaignRow:
        """One file's row: from the cache when its time and size are those of the last read."""
        try:
            status = path.stat()
        except OSError:
            return CampaignRow(path=path, name=path.stem, problem="unreadable")
        key = os.path.normcase(str(path))
        stamp = (status.st_mtime_ns, status.st_size, status.st_ino)          # a replaced file is a new one, whatever its time and size
        cached = self._cache.get(key)
        if cached is not None and cached[0] == stamp:
            return replace(cached[1], path=path)
        row = read_row(path, map_names)
        self.reads += 1
        if row.problem != "unreadable":              # a file in use just now is tried again next time
            self._cache[key] = (stamp, row)
        return replace(row)

    def rows(self, folder: str | Path, also: str | Path | None = None) -> list:
        """Every campaign file directly in `folder` (and `also`, a file elsewhere: the open campaign), the one played last first."""
        paths = self.files(folder)
        if also and not same_file(Path(also).parent, folder) and Path(also).is_file():
            paths.append(Path(also))
        map_names = theatres.available()
        rows = []
        for path in paths:
            rows.append(self.row(path, map_names))
        rows.sort(key=_last_played, reverse=True)
        return rows


# ---- rename, duplicate, delete --------------------------------------------------------------------------------------------------------------
def _openable_content(path: Path) -> dict:
    """The content of a save that this build can open, exactly as it is in the file (not upgraded, not advanced)."""
    text = path.read_text(encoding="utf-8")
    try:
        check_openable(text)
    except SaveIncompatible as error:
        raise CampaignFileError(f"This version of SQE cannot open {path.name}, so it is left as it is.") from error
    return json.loads(text)


def clean_name(name: str) -> str:
    name = str(name).strip()[:NAME_LIMIT].strip()
    if not name:
        raise CampaignFileError("A campaign needs a name.")
    return name


def rename_campaign(path: str | Path, new_name: str) -> None:
    """A new campaign name inside a save that is NOT open. Only the name changes; the file keeps its own name."""
    path = Path(path)
    name = clean_name(new_name)
    data = _openable_content(path)
    data["name"] = name
    write_whole(path, json.dumps(data, indent=1))


def duplicate_campaign(path: str | Path, folder: str | Path) -> Path:
    """A copy of a campaign as a new file in `folder`, with a new campaign id and " (copy)" after its name. -> the new file."""
    path = Path(path)
    folder = Path(folder)
    data = _openable_content(path)
    old_id = data.get("campaign_id")
    name = f"{data.get('name') or path.stem} (copy)"
    for _attempt in range(20):
        campaign_id = uuid.uuid4().hex[:10]
        target = new_campaign_path(folder, name, campaign_id)
        if campaign_id != old_id and not target.exists():
            break
    else:
        raise CampaignFileError("No free file name for the copy.")
    data["name"] = name
    data["campaign_id"] = campaign_id
    data["created"] = datetime.now().isoformat(timespec="seconds")
    folder.mkdir(parents=True, exist_ok=True)
    write_whole(target, json.dumps(data, indent=1), new=True)
    return target


def delete_campaign(path: str | Path, folder: str | Path, open_path: str | Path | None = None) -> Path:
    """Move a campaign file into `<folder>/deleted`; a file of that name already there stays. -> where it is now."""
    path = Path(path)
    if same_file(path, open_path):
        raise CampaignFileError("The open campaign cannot be deleted. Open another one first.")
    if not same_file(path.parent, folder):
        raise CampaignFileError(f"{path.name} is not in SQE's campaign folder, so it is left where it is.")
    deleted = Path(folder) / DELETED_FOLDER
    deleted.mkdir(exist_ok=True)
    target = free_path(deleted, path.name)
    os.rename(path, target)                          # on Windows a rename refuses to write over a file
    return target
