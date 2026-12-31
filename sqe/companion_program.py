"""The companion program: one program of the user's own that SQE starts after a campaign is created or results are accepted (Settings, empty = none).

It gets two arguments behind the user's own ones: the event and the full path of the save, which is already written. SQE does not wait for it, and it lives on when SQE closes.
Nothing in here may ever disturb SQE: a program that is missing, cannot start or ends with an error gives one line in <saves>\\SQE\\companion_program_log.txt.
No Qt in here."""
from __future__ import annotations
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

CAMPAIGN_CREATED = "campaign-created"
RESULTS_ACCEPTED = "results-accepted"
LOG_NAME = "companion_program_log.txt"
SHELL_FILES = (".bat", ".cmd")            # Windows runs these through its shell, which would read signs in the save's path (& or %) as commands


def split_arguments(text: str) -> list:
    """The arguments field as a list: spaces separate, double quotes keep a path with spaces together, a backslash is a plain character."""
    arguments = []
    current = ""
    is_inside_quotes = False
    has_argument = False                  # so that "" gives one empty argument
    for letter in text:
        if letter == '"':
            is_inside_quotes = not is_inside_quotes
            has_argument = True
        elif letter.isspace() and not is_inside_quotes:
            if has_argument:
                arguments.append(current)
            current = ""
            has_argument = False
        else:
            current += letter
            has_argument = True
    if has_argument:
        arguments.append(current)
    return arguments


def start(settings, event: str, save_path) -> None:
    """Start the user's program for this event, if there is one. Never raises, never waits for the program."""
    try:
        program = settings.companion_program
        if not program:
            return
        _start(settings, program, event, save_path)
    except Exception as error:            # whatever it is, the campaign goes on
        write_log(settings, f"{event}: not started: {error}")


def _start(settings, program: str, event: str, save_path) -> None:
    if not Path(program).is_file():
        write_log(settings, f"{event}: not started: there is no file {program}")
        return
    if Path(program).suffix.lower() in SHELL_FILES:
        write_log(settings, f"{event}: not started: {program} is a batch file; choose a program (.exe) and put your script in its arguments")
        return
    command = [program] + split_arguments(settings.companion_arguments) + [event, os.path.abspath(save_path)]
    run_detached(settings, command, event, program)


def run_detached(settings, command: list, event: str, program: str) -> None:
    """Start a program that lives its own life. Raises when it cannot be started; an end with an error gives a line in the log."""
    # No console window. The program keeps no handle of ours: it can neither block SQE nor end with it.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    _use_own_dll_folder(False)
    try:
        process = subprocess.Popen(command, cwd=str(Path(program).parent), env=_environment(), creationflags=flags,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        _use_own_dll_folder(True)
    # A daemon thread: it ends with SQE, so closing SQE never waits for the program.
    threading.Thread(target=_note_a_failure, args=(process, settings, event, program), name="sqe-companion", daemon=True).start()


def _note_a_failure(process, settings, event: str, program: str) -> None:
    code = process.wait()
    if code != 0:
        write_log(settings, f"{event}: {program} ended with code {code}")


def _environment() -> dict:
    """SQE.exe puts its own folder in front of PATH. The program must not find SQE's libraries before its own."""
    environment = dict(os.environ)
    own_folder = getattr(sys, "_MEIPASS", "")
    if own_folder:
        kept = []
        for folder in environment.get("PATH", "").split(os.pathsep):
            if not os.path.normcase(folder).startswith(os.path.normcase(own_folder)):
                kept.append(folder)
        environment["PATH"] = os.pathsep.join(kept)
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"        # for a program that was packed the same way as SQE.exe
    return environment


def _use_own_dll_folder(is_on: bool) -> None:
    """The same for the library folder SQE.exe sets for itself, which a started program inherits: off for the start, then on again."""
    own_folder = getattr(sys, "_MEIPASS", None)
    if own_folder is None or sys.platform != "win32":
        return
    import ctypes
    if is_on:
        ctypes.windll.kernel32.SetDllDirectoryW(own_folder)
    else:
        ctypes.windll.kernel32.SetDllDirectoryW(None)


def write_log(settings, text: str) -> None:
    """One line in the log. Never raises."""
    line = " ".join(text.split())
    try:
        folder = settings.sqe_dir
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / LOG_NAME, "a", encoding="utf-8") as file:
            file.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
    except Exception:
        pass
