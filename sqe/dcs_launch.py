"""S255 (Experimental setting "Launch DCS Into the Sortie", default OFF; XO 2026-11-29): after Fly builds the sortie, SQE starts DCS for you.

* Single player: DCS starts with "--mission <sortie file>" (a DCS command-line option, checked in DCS 2026-11), so it opens straight on the sortie's
  briefing; you press Fly there as usual.
* On the local DCS dedicated server (the "Fly on the Local DCS Dedicated Server" setting): SQE copies a small hook (sqe/data/sqe_autojoin_hook.lua) into
  Saved Games\\DCS\\Scripts\\Hooks and leaves a one-shot request beside it. When DCS starts, the hook connects to 127.0.0.1:10308 the way DCS's own server
  list does (net.start_client) and takes your flight lead's slot (net.set_slot). The hook deletes the request at once, so a DCS you start by hand later is
  never touched; without a request the hook does nothing.
If DCS is already running, SQE starts nothing and says so (you open the sortie or join by hand).
"""
import shutil
import subprocess
import zipfile
from pathlib import Path

from . import dcs_server

HOOK_NAME = "sqe_autojoin_hook.lua"
REQUEST_NAME = "sqe_autojoin.lua"
HOOK_SOURCE = Path(__file__).resolve().parent / "data" / HOOK_NAME
CLIENT_QUERY = ("Get-CimInstance Win32_Process -Filter \"Name='DCS.exe'\" | Where-Object { $_.CommandLine -notlike '*--server*' } | "
                "ForEach-Object { $_.ProcessId }")


def client_running() -> bool:
    """True when a DCS client (DCS.exe without --server) is running. A failed query counts as not running (SQE then starts DCS, as the user asked)."""
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", CLIENT_QUERY], capture_output=True, text=True, timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    for word in result.stdout.split():
        if word.strip().isdigit():
            return True
    return False


def client_slot(miz_path) -> tuple:
    """(side, unit id) of the sortie's client slot (the flight lead's unit with skill "Client"), or (None, None). Side 2 is blue, as DCS numbers it."""
    from dcs import lua
    with zipfile.ZipFile(miz_path) as archive:
        mission = lua.loads(archive.read("mission").decode("utf-8"))["mission"]
    side_numbers = {"red": 1, "blue": 2}
    for side_name in ("blue", "red"):
        countries = ((mission.get("coalition") or {}).get(side_name) or {}).get("country") or {}
        for country in countries.values():
            for category in ("plane", "helicopter"):
                groups = ((country.get(category) or {}).get("group")) or {}
                for group in groups.values():
                    for unit in (group.get("units") or {}).values():
                        if unit.get("skill") == "Client":
                            return side_numbers[side_name], str(unit.get("unitId"))
    return None, None


def install_hook(dcs_saves: str) -> Path:
    hooks = Path(dcs_saves) / "Scripts" / "Hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    target = hooks / HOOK_NAME
    shutil.copy2(HOOK_SOURCE, target)
    return target


def remove_hook(dcs_saves: str) -> None:
    """Takes the hook and any request left over out of Saved Games (the setting turned off)."""
    if not dcs_saves:
        return
    for path in (Path(dcs_saves) / "Scripts" / "Hooks" / HOOK_NAME, Path(dcs_saves) / "SQE" / REQUEST_NAME):
        if path.exists():
            path.unlink()


def write_join_request(dcs_saves: str, side, slot) -> Path:
    folder = Path(dcs_saves) / "SQE"
    folder.mkdir(parents=True, exist_ok=True)
    text = 'return { address = "127.0.0.1:%d", password = ""' % dcs_server.SERVER_PORT
    if side is not None and slot is not None:
        text += ', side = %d, slot = "%s"' % (side, slot)
    text += " }\n"
    path = folder / REQUEST_NAME
    path.write_text(text, encoding="utf-8")
    return path


def launch(dcs_install: str, dcs_saves: str, miz_path, on_server: bool) -> tuple:
    """Starts DCS into the built sortie. -> (started, text for the user)."""
    exe = dcs_server.dcs_exe_path(dcs_install)
    if not exe.exists():
        return False, "DCS.exe was not found (Settings, DCS install folder)."
    if client_running():
        if on_server:
            return False, "DCS is already running: join the sortie by hand (Multiplayer, 127.0.0.1:%d, no password)." % dcs_server.SERVER_PORT
        return False, "DCS is already running: open the sortie by hand (Mission, SQE folder)."
    try:
        if on_server:
            side, slot = client_slot(miz_path)
            install_hook(dcs_saves)
            write_join_request(dcs_saves, side, slot)
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return True, "DCS is starting and will join the sortie on the local server."
        subprocess.Popen([str(exe), "--mission", str(miz_path)], cwd=str(exe.parent))
        return True, "DCS is starting with the sortie."
    except OSError as error:
        return False, "Could not start DCS: %s" % error
