"""DCSMENU-LAUNCH (Experimental setting "Black VR Scene When SQE Starts DCS", default OFF; XO 2026-12-05): a black VR scene while a DCS that SQE started is running.

DCS shows its VR menu and loading view inside a small 3D scene: a Su-27 in a shelter (`Scripts\\DemoScenes\\sceneVR.lua` in the DCS folder). The main menu
can take a theme's own scene from Saved Games, but a DCS started straight into a mission (`--mission`, "Launch DCS Into the Sortie") never runs that menu
code and uses the stock file. So SQE swaps that one install file for a dark scene of its own, and only around its own launch (XO's choice C):
* `apply` just before SQE starts DCS: the stock file is kept as `sceneVR.lua.sqe.bak`, SQE's scene and its black cube (`sqe-black-cube.dds`) are written.
* `restore` when that DCS has exited (`watch_and_restore`), or when SQE closes, or at SQE's next start after a crash (`recover`).
The install is stock at every other time, so a multiplayer server's file check never sees SQE's file unless SQE itself started that DCS.
A state file in SQE's settings folder records the file, the stock hash and SQE's hash. `restore` puts the backup back only while the file still has SQE's
hash: if a DCS update or repair replaced it meanwhile, DCS's new file wins and the backup is dropped. Every swap and restore is noted with the hashes in
`vr_scene_log.txt` beside the settings."""
import hashlib
import json
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

SCENE_PATH = Path("Scripts") / "DemoScenes" / "sceneVR.lua"       # inside the DCS folder
CUBE_NAME = "sqe-black-cube.dds"                                     # written beside the scene; SQE's scene loads it by this name
BACKUP_SUFFIX = ".sqe.bak"
STATE_NAME = "vr_scene_state.json"
LOG_NAME = "vr_scene_log.txt"
DATA = Path(__file__).resolve().parent / "data"
OUR_SCENE = DATA / "sqe_vr_black_scene.lua"
OUR_CUBE = DATA / CUBE_NAME
POLL_S = 5.0                     # how often the watcher looks for a running DCS client
START_GRACE_S = 180.0            # judgment call: a DCS that was never seen running this long after the launch did not start (or the process query fails): put the file back
GONE_POLLS = 2                   # the client must be missing this many polls in a row (DCS may hand over from one process to another while it starts)


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _config_dir() -> Path:
    from .settings import config_dir                                 # settings imports a lot; only when needed
    return config_dir()


def _state_path() -> Path:
    return _config_dir() / STATE_NAME


def _note(text: str) -> None:
    """One line in vr_scene_log.txt (clock and text). Never raises."""
    try:
        with open(_config_dir() / LOG_NAME, "a", encoding="utf-8") as file:
            file.write("%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), text))
    except OSError:
        pass


def _read_state() -> dict:
    """The state file's {path, stock_md5, ours_md5}, or {} when there is none (or it cannot be read)."""
    path = _state_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pending() -> bool:
    """True while SQE's scene may still be in a DCS folder (a state file is left)."""
    return _state_path().exists()


def apply(dcs_install: str) -> tuple:
    """Put SQE's black scene in place of the stock one, keeping the stock file as a backup. Safe to call twice (the second call finds SQE's file and
    keeps the first backup). -> (ok, text for the user)."""
    if not dcs_install:
        return False, "Black VR scene: no DCS install folder is set (Settings)."
    scene = Path(dcs_install) / SCENE_PATH
    if not scene.exists():
        return False, "Black VR scene: %s was not found, DCS starts with its own scene." % scene
    ours = OUR_SCENE.read_bytes()
    ours_md5 = hashlib.md5(ours).hexdigest()
    backup = scene.with_name(scene.name + BACKUP_SUFFIX)
    cube = scene.with_name(CUBE_NAME)
    try:
        on_disk_md5 = _md5(scene)
        if on_disk_md5 == ours_md5 and backup.exists():
            # already ours (a launch whose DCS is still running, or a restore that did not run): keep the first backup
            if not pending():
                _state_path().write_text(json.dumps({"path": str(scene), "stock_md5": _md5(backup), "ours_md5": ours_md5}), encoding="utf-8")
            if not cube.exists():
                shutil.copyfile(OUR_CUBE, cube)
            return True, "Black VR scene already in place."
        shutil.copy2(scene, backup)
        _state_path().write_text(json.dumps({"path": str(scene), "stock_md5": on_disk_md5, "ours_md5": ours_md5}), encoding="utf-8")
        shutil.copyfile(OUR_CUBE, cube)
        scene.write_bytes(ours)
    except OSError as error:
        _note("apply FAILED on %s: %s" % (scene, error))
        restore(dcs_install)                                         # put back whatever was changed before the error
        return False, "Black VR scene: could not change %s (%s); DCS starts with its own scene." % (scene, error)
    _note("apply %s: stock %s -> SQE %s" % (scene, on_disk_md5, ours_md5))
    return True, "Black VR scene in place until DCS closes."


def restore(dcs_install: str = "") -> tuple:
    """Put the stock scene back, if SQE's file is still there; a file DCS replaced meanwhile (an update or repair) is kept and the backup dropped. Removes
    the black cube and the state file. Does nothing when there is nothing of SQE's. -> (ok, text)."""
    state = _read_state()
    if state.get("path"):
        scene = Path(state["path"])
    elif dcs_install:
        scene = Path(dcs_install) / SCENE_PATH
    else:
        return True, "Nothing of SQE's to put back."
    backup = scene.with_name(scene.name + BACKUP_SUFFIX)
    cube = scene.with_name(CUBE_NAME)
    ours_md5 = state.get("ours_md5")
    if not ours_md5:                                                 # no state file (lost): SQE's scene as shipped
        ours_md5 = hashlib.md5(OUR_SCENE.read_bytes()).hexdigest()
    text = "Nothing of SQE's to put back."
    try:
        on_disk_md5 = "(missing)"
        if scene.exists():
            on_disk_md5 = _md5(scene)
        if backup.exists():
            if on_disk_md5 == ours_md5 or not scene.exists():
                shutil.copy2(backup, scene)
                backup.unlink()
                _note("restore %s: SQE %s -> stock %s" % (scene, on_disk_md5, _md5(scene)))
                text = "Stock VR scene put back."
            else:
                backup.unlink()
                _note("restore %s: the file changed to %s (a DCS update or repair?): kept it, backup dropped" % (scene, on_disk_md5))
                text = "DCS replaced the VR scene file meanwhile: its new file is kept."
        if cube.exists():
            cube.unlink()
        if _state_path().exists():
            _state_path().unlink()
    except OSError as error:
        _note("restore FAILED on %s: %s" % (scene, error))
        return False, "Could not put the stock VR scene back (%s). The stock file is kept as %s." % (error, backup)
    return True, text


def watch_and_restore(dcs_install: str, client_running, started_at: float = None) -> None:
    """Start a daemon thread that waits until the DCS SQE started has exited, then calls `restore`. `client_running` is `dcs_launch.client_running`
    (passed in, so this module needs nothing of the launcher). The process list is polled rather than waiting on SQE's own process: DCS may hand over to
    another process while it starts. A DCS never seen running within START_GRACE_S counts as not started."""
    if started_at is None:
        started_at = time.time()

    def watch():
        seen = False
        gone = 0
        while True:
            time.sleep(POLL_S)
            if client_running():
                seen = True
                gone = 0
                continue
            gone += 1
            if seen and gone >= GONE_POLLS:
                break
            if not seen and time.time() - started_at > START_GRACE_S:
                break
        restore(dcs_install)

    try:
        thread = threading.Thread(target=watch, name="sqe-vr-scene-watch", daemon=True)
        thread.start()
    except RuntimeError:
        restore(dcs_install)


def recover(dcs_install: str, client_running) -> None:
    """At SQE's start: a state file left over means SQE did not close cleanly while its scene was in place. With no DCS client running, put the stock
    file back now; with one running (the DCS SQE started may still be up), wait for it to exit first."""
    if not pending():
        return
    if client_running():
        _note("start: SQE's scene left in place and a DCS is running: restoring when it exits")
        watch_and_restore(dcs_install, client_running, time.time() - START_GRACE_S)      # it is running now: no start grace needed
        return
    _note("start: SQE's scene left in place (SQE did not close cleanly): restoring")
    restore(dcs_install)
