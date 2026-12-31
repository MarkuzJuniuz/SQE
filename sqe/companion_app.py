"""A companion app that runs beside SQE. Its own setup registers it in SQE's settings folder (%APPDATA%\\SQE):

companion.json        {"app": "Its Name", "program": "C:\\\\...\\\\program.exe"}
companion_state.json  {"app": "Its Name", "state": "asleep" | "loading" | "on_air" | "fault", "reason": "", "beat": "2026-12-31T12:00:00.000Z"}

The first file is written by the setup, the second by the running program, which renews `beat` (UTC) every few seconds. SQE starts the program with itself
(`--hidden --sqe <SQE's process number>`), shows its state in the sidebar, and on a click starts it again without `--hidden`. With no registration nothing of this is
seen anywhere. Both files are another program's work, so whatever is in them never raises and is never read past READ_LIMIT. No Qt in here."""
from __future__ import annotations
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import companion_program
from .settings import config_dir

REGISTRATION_NAME = "companion.json"
STATE_NAME = "companion_state.json"
READ_LIMIT = 16384                        # bytes; a longer file is a damaged one
NAME_LIMIT = 24                           # letters of the app's name in the sidebar
REASON_LIMIT = 200
FRESH_SECONDS = 10.0                      # an older beat: the program is gone
FALLBACK_NAME = "Companion"
EVENT = "companion app"                   # how its lines start in the log

NOT_RUNNING = "not_running"
STATE_WORDS = {"asleep": "asleep", "loading": "loading", "on_air": "on the air", "fault": "fault", NOT_RUNNING: "not running"}

_logged = set()                           # each trouble with the registration is written down once per run of SQE


@dataclass
class Registration:
    name: str
    program: str


@dataclass
class State:
    name: str                             # "" when the state file gives none
    state: str                            # a key of STATE_WORDS
    reason: str


def _one_line(value, limit: int) -> str:
    """Any value of the file as a short plain line; what is not text gives ""."""
    if not isinstance(value, str):
        return ""
    printable = []
    for letter in value[:limit * 4]:
        if letter.isprintable():
            printable.append(letter)
        else:
            printable.append(" ")
    words = "".join(printable).split()
    return " ".join(words)[:limit].strip()


def _read_object(path: Path) -> dict:
    """The JSON object in the file. Raises for anything else."""
    if not path.is_file():
        raise ValueError("it is not a file")
    with open(path, "rb") as file:
        data = file.read(READ_LIMIT + 1)
    if len(data) > READ_LIMIT:
        raise ValueError("it is too large")
    content = json.loads(data.decode("utf-8-sig"))
    if not isinstance(content, dict):
        raise ValueError("it holds no object")
    return content


def _log_once(settings, text: str) -> None:
    if text in _logged:
        return
    _logged.add(text)
    if settings.dcs_saves:                # no saves folder yet: there is no place for the log
        companion_program.write_log(settings, f"{EVENT}: {text}")


def read_registration(settings):
    """The registered app, or None: no file, a damaged one, or a program that is no .exe with a full path or is not there. Never raises."""
    try:
        path = config_dir() / REGISTRATION_NAME
        if not path.exists():
            return None
        content = _read_object(path)
        program = content.get("program")
        if not isinstance(program, str) or not Path(program).is_absolute():
            raise ValueError("\"program\" is not a full path")
        if Path(program).suffix.lower() != ".exe":
            raise ValueError(f"{program} is not a program (.exe)")
        if not Path(program).is_file():
            raise ValueError(f"there is no file {program}")
        name = _one_line(content.get("app"), NAME_LIMIT)
        return Registration(name or FALLBACK_NAME, program)
    except Exception as error:
        _log_once(settings, f"{REGISTRATION_NAME} is not used: {error}")
        return None


def read_state(now: datetime | None = None) -> State:
    """What the program says it is doing. Anything doubtful (no file, a half written one, an old beat, an unknown state) is "not running". Never raises."""
    try:
        content = _read_object(config_dir() / STATE_NAME)
        beat = datetime.fromisoformat(content["beat"])
        if beat.tzinfo is None:
            beat = beat.replace(tzinfo=timezone.utc)
        if now is None:
            now = datetime.now(timezone.utc)
        age = (now - beat).total_seconds()
        word = content.get("state")
        if abs(age) > FRESH_SECONDS or word not in STATE_WORDS:
            return State("", NOT_RUNNING, "")
        return State(_one_line(content.get("app"), NAME_LIMIT), word, _one_line(content.get("reason"), REASON_LIMIT))
    except Exception:
        return State("", NOT_RUNNING, "")


def command_of(registration: Registration, is_hidden: bool) -> list:
    command = [registration.program]
    if is_hidden:
        command.append("--hidden")
    command.append("--sqe")
    command.append(str(os.getpid()))      # the program ends itself after SQE has gone
    return command


def start(settings, registration: Registration, is_hidden: bool) -> None:
    """Start the program; without `is_hidden` it shows its window. Never raises, never waits for it."""
    try:
        program = registration.program
        if not Path(program).is_file():
            companion_program.write_log(settings, f"{EVENT}: not started: there is no file {program}")
            return
        if not is_hidden:
            _let_it_come_to_the_front()
        companion_program.run_detached(settings, command_of(registration, is_hidden), EVENT, program)
    except Exception as error:
        companion_program.write_log(settings, f"{EVENT}: not started: {error}")


def _let_it_come_to_the_front() -> None:
    """Windows lets a window come to the front only when the program in front passes that right on."""
    if sys.platform != "win32":
        return
    import ctypes
    any_program = -1
    ctypes.windll.user32.AllowSetForegroundWindow(any_program)
