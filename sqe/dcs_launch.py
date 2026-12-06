"""S255 (Experimental setting "Launch DCS Into the Sortie", default OFF; XO 2026-11-29): after Fly builds the sortie, SQE starts DCS for you.

* Single player: DCS starts with "--mission <sortie file>" (a DCS command-line option, checked in DCS 2026-11), so it opens straight on the sortie's
  briefing; you press Fly there as usual.
* On the local DCS dedicated server (the "Fly on the Local DCS Dedicated Server" setting): SQE copies a small hook (sqe/data/sqe_autojoin_hook.lua) into
  Saved Games\\DCS\\Scripts\\Hooks and leaves a one-shot request beside it. When DCS starts, the hook connects to 127.0.0.1:10308 the way DCS's own server
  list does (net.start_client) and takes your flight lead's slot (net.set_slot). The hook deletes the request at once, so a DCS you start by hand later is
  never touched; without a request the hook does nothing.
If DCS is already running, SQE starts nothing and says so (you open the sortie or join by hand).

DCSMENU-LAUNCH (XO 2026-12-05, Experimental "Black VR Scene When SQE Starts DCS"): with `black_scene`, SQE swaps DCS's VR scene file for a black one just
before it starts DCS and puts the stock file back when that DCS has exited (`vr_scene`). A swap that fails never stops the launch: DCS starts with its own scene.

DCSFRONT (XO 2026-12-03, flying in VR): DCS comes to the front by itself only if nothing else is clicked while it loads; Windows' foreground lock then
keeps it behind. So, on Windows: SQE allows any process to take the foreground right before it starts DCS (SQE is the window in front when you press
Fly), and a background thread brings DCS to the front at most twice: when its main window ("DCS") appears, and once more when the sortie has loaded
(single player: the client dcs.log says "loadMission Done"; server: the join hook has taken the slot). Each push happens only if DCS is not already
in front, so SQE never fights you after the load. Every step is noted in Saved Games\\DCS\\SQE\\sqe_front_log.txt.

DCSAFFINITY (XO 2026-12-05, Experimental "DCS on Performance Cores Only"): with `perf_cores`, right after DCS starts SQE sets its CPU affinity to the
performance cores (`cpu_affinity`), as a Start-menu shortcut with /affinity does. The mask set, or why none was, goes in the same log. It never stops or
delays the launch. The local dedicated server is not touched.
"""
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from . import cpu_affinity, dcs_server, vr_scene

HOOK_NAME = "sqe_autojoin_hook.lua"
REQUEST_NAME = "sqe_autojoin.lua"
HOOK_SOURCE = Path(__file__).resolve().parent / "data" / HOOK_NAME
CLIENT_QUERY = ("Get-CimInstance Win32_Process -Filter \"Name='DCS.exe'\" | Where-Object { $_.CommandLine -notlike '*--server*' } | "
                "ForEach-Object { $_.ProcessId }")

# DCSFRONT: bringing the DCS window to the front
FRONT_LOG_NAME = "sqe_front_log.txt"
DCS_WINDOW_TITLE = "DCS"                     # the main window; the first one DCS shows, "DCS Login", is skipped
MISSION_LOADED_TEXT = b"loadMission Done"    # client dcs.log, single player: "Dispatcher (Main): loadMission Done: Control passed to the player" (XO's rig, 2026-12-03)
SLOT_TAKEN_TEXT = "now in side"              # sqe_autojoin_hook.lua's note right after net.set_slot
WINDOW_WAIT_S = 300                          # judgment call: the window came at 0:40 on the rig (FlightOps probe 2026-12-03); a slow PC gets much more
LOAD_WAIT_S = 300                            # judgment call, after the window: the briefing was up at 1:24 on the rig
POLL_S = 1.0
CLIENT_RECHECK_S = 10                        # how often to look for another client DCS.exe once DCS's own process shows no window or has ended
OTHER_CLIENT_AFTER_S = 20                    # start looking for another client DCS.exe after this long without a window
ASFW_ANY = 0xFFFFFFFF                        # AllowSetForegroundWindow: any process may take the foreground
SW_RESTORE = 9
VK_MENU = 0x12                               # the Alt key
KEYEVENTF_KEYUP = 2
PM_NOREMOVE = 0


def client_process_ids() -> list:
    """Process ids of every running DCS client (DCS.exe without --server). A failed query gives an empty list."""
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", CLIENT_QUERY], capture_output=True, text=True, timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return []
    process_ids = []
    for word in result.stdout.split():
        if word.strip().isdigit():
            process_ids.append(int(word.strip()))
    return process_ids


def client_running() -> bool:
    """True when a DCS client (DCS.exe without --server) is running. A failed query counts as not running (SQE then starts DCS, as the user asked)."""
    return len(client_process_ids()) > 0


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


# ---- DCSFRONT: the DCS window to the front ------------------------------------------------------------------------------------------------------

class WindowsApi:
    """The few Windows calls the front push needs (user32 / kernel32 through ctypes, Python's way to call a C library, like P/Invoke in C#).
    Every function gets its argument and return types declared, window handles as c_void_p, so 64-bit handles are not cut to 32 bits."""

    @classmethod
    def load(cls):
        """A WindowsApi, or None when not on Windows or ctypes cannot load the libraries."""
        if sys.platform != "win32":
            return None
        try:
            return cls()
        except (OSError, AttributeError, ImportError):
            return None

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        self.wintypes = wintypes
        # own library objects (not ctypes.windll), so the types declared here touch no other code in SQE
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = ctypes.c_void_p
        user32 = self.user32
        # AllowSetForegroundWindow(process id): lets that process (ASFW_ANY: any) take the foreground
        user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
        user32.AllowSetForegroundWindow.restype = wintypes.BOOL
        # EnumWindows(callback, extra): calls the callback once per top-level window
        self.enum_callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, handle, handle)
        user32.EnumWindows.argtypes = [self.enum_callback_type, handle]
        user32.EnumWindows.restype = wintypes.BOOL
        # GetWindowThreadProcessId(window, out process id) -> the id of the thread that owns the window
        user32.GetWindowThreadProcessId.argtypes = [handle, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        # IsWindowVisible(window)
        user32.IsWindowVisible.argtypes = [handle]
        user32.IsWindowVisible.restype = wintypes.BOOL
        # GetWindowTextW(window, buffer, buffer size) -> the window's title into the buffer
        user32.GetWindowTextW.argtypes = [handle, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        # GetForegroundWindow() -> the window in front
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = handle
        # IsIconic(window): minimised?
        user32.IsIconic.argtypes = [handle]
        user32.IsIconic.restype = wintypes.BOOL
        # ShowWindow(window, how): SW_RESTORE brings a minimised window back
        user32.ShowWindow.argtypes = [handle, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        # keybd_event(key, scan code, flags, extra): a synthetic key press or release
        user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, handle]
        user32.keybd_event.restype = None
        # AttachThreadInput(this thread, other thread, attach?): share the input state with the thread that owns the foreground
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        # SetForegroundWindow(window): put it in front and give it the keyboard
        user32.SetForegroundWindow.argtypes = [handle]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        # BringWindowToTop(window): top of the window stack
        user32.BringWindowToTop.argtypes = [handle]
        user32.BringWindowToTop.restype = wintypes.BOOL
        # PeekMessageW(message, window, first, last, flags): used once only to give this thread a message queue, which AttachThreadInput needs
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), handle, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL
        # GetCurrentThreadId() -> this thread's id
        self.kernel32.GetCurrentThreadId.argtypes = []
        self.kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    def allow_any_foreground(self) -> bool:
        # works only while SQE itself is in front, which it is when the player presses Fly
        return bool(self.user32.AllowSetForegroundWindow(ASFW_ANY))

    def make_message_queue(self) -> None:
        message = self.wintypes.MSG()
        self.user32.PeekMessageW(self.ctypes.byref(message), None, 0, 0, PM_NOREMOVE)

    def top_windows(self) -> list:
        """Every top-level window as (handle, process id, visible, title)."""
        found = []

        def note_window(window, unused_extra):
            process_id = self.wintypes.DWORD()
            self.user32.GetWindowThreadProcessId(window, self.ctypes.byref(process_id))
            visible = bool(self.user32.IsWindowVisible(window))
            title_buffer = self.ctypes.create_unicode_buffer(256)
            self.user32.GetWindowTextW(window, title_buffer, 256)
            found.append((window, process_id.value, visible, title_buffer.value))
            return True

        # EnumWindows calls back into Python for each window: ctypes needs the Python function wrapped as a C function (WINFUNCTYPE, Windows' calling convention)
        callback = self.enum_callback_type(note_window)
        self.user32.EnumWindows(callback, None)
        return found

    def foreground(self):
        return self.user32.GetForegroundWindow()

    def push_to_front(self, window) -> bool:
        """The method proven by the FlightOps probe (2026-12-03, `Front.Force`): restore, a lone Alt tap (Windows lets a process that just sent
        keyboard input set the foreground), attach to the foreground window's thread, set the foreground, bring to top, detach. -> SetForegroundWindow's answer."""
        user32 = self.user32
        if user32.IsIconic(window):
            user32.ShowWindow(window, SW_RESTORE)
        # Alt down, then Alt up
        user32.keybd_event(VK_MENU, 0, 0, None)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, None)
        front_window = user32.GetForegroundWindow()
        front_thread = user32.GetWindowThreadProcessId(front_window, None)
        own_thread = self.kernel32.GetCurrentThreadId()
        attached = False
        try:
            if front_thread != 0 and front_thread != own_thread:
                attached = bool(user32.AttachThreadInput(own_thread, front_thread, True))
            done = bool(user32.SetForegroundWindow(window))
            user32.BringWindowToTop(window)
        finally:
            if attached:
                user32.AttachThreadInput(own_thread, front_thread, False)
        return done


def find_dcs_window(windows, process_ids):
    """The handle of the first visible top-level window titled exactly "DCS" owned by one of `process_ids`, or None.
    `windows` is a list of (handle, process id, visible, title), as WindowsApi.top_windows gives it."""
    for window, process_id, visible, title in windows:
        if not visible:
            continue
        if title != DCS_WINDOW_TITLE:
            continue
        if process_id in process_ids:
            return window
    return None


class DcsProcessWatch:
    """Which processes count as the DCS client: the one SQE started, plus (should DCS start itself again under a new process) any DCS.exe without
    --server, looked up at most every CLIENT_RECHECK_S seconds (the look-up runs PowerShell)."""

    def __init__(self, process):
        self.process = process
        self.process_ids = {process.pid}
        self.last_lookup = 0.0
        self.others_found = False

    def look_for_others(self) -> None:
        now = time.time()
        if now - self.last_lookup < CLIENT_RECHECK_S:
            return
        self.last_lookup = now
        others = client_process_ids()
        self.others_found = len(others) > 0
        for process_id in others:
            self.process_ids.add(process_id)

    def running(self) -> bool:
        if self.process.poll() is None:
            return True
        self.look_for_others()
        return self.others_found


class LogWatch:
    """Reads a growing log file a piece at a time and says when `text` (bytes) has appeared in a file written after `started_at`."""

    def __init__(self, path, text: bytes, started_at: float):
        self.path = Path(path)
        self.text = text
        self.started_at = started_at
        self.offset = 0

    def seen(self) -> bool:
        try:
            status = self.path.stat()
        except OSError:
            return False
        # still the file from before this start
        if status.st_mtime < self.started_at:
            return False
        # a new, shorter file (DCS moves the old dcs.log to dcs.log.old when it starts)
        if status.st_size < self.offset:
            self.offset = 0
        # read again a little before where the last read ended, in case the text was cut in two
        read_from = max(0, self.offset - len(self.text))
        try:
            with open(self.path, "rb") as file:
                file.seek(read_from)
                piece = file.read()
        except OSError:
            return False
        self.offset = read_from + len(piece)
        return self.text in piece


def slot_taken_since(note_path, started_at: float) -> bool:
    """True when the join hook's notes (sqe_autojoin_log.txt, lines "YYYY-MM-DD HH:MM:SS text", local time) hold a "now in side" line written at or
    after `started_at` (whole seconds: the notes have no fractions)."""
    note_path = Path(note_path)
    try:
        if note_path.stat().st_mtime < started_at:
            return False
        text = note_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        if SLOT_TAKEN_TEXT not in line:
            continue
        try:
            written_at = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            continue
        if written_at >= int(started_at):
            return True
    return False


def write_front_note(dcs_saves: str, started_at: float, text: str) -> None:
    """One line in <saves>/SQE/sqe_front_log.txt: the clock, the time since DCS was started (mm:ss), the text. Never raises."""
    seconds = int(time.time() - started_at)
    since_start = "%02d:%02d" % (seconds // 60, seconds % 60)
    line = "%s +%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), since_start, text)
    try:
        folder = Path(dcs_saves) / "SQE"
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / FRONT_LOG_NAME, "a", encoding="utf-8") as file:
            file.write(line)
    except OSError:
        pass


def wait_for_dcs_window(api, watch, dcs_saves: str, started_at: float):
    """Polls for DCS's main window up to WINDOW_WAIT_S. -> its handle, or None (gave up, or DCS ended; noted)."""
    deadline = time.time() + WINDOW_WAIT_S
    while time.time() < deadline:
        if not watch.running():
            write_front_note(dcs_saves, started_at, "DCS ended before its window appeared: stopped")
            return None
        window = find_dcs_window(api.top_windows(), watch.process_ids)
        if window is not None:
            return window
        if time.time() - started_at > OTHER_CLIENT_AFTER_S:
            watch.look_for_others()
        time.sleep(POLL_S)
    write_front_note(dcs_saves, started_at, "no DCS window after %d:%02d: gave up" % (WINDOW_WAIT_S // 60, WINDOW_WAIT_S % 60))
    return None


def push_if_behind(api, window, label: str, dcs_saves: str, started_at: float) -> None:
    if api.foreground() == window:
        write_front_note(dcs_saves, started_at, "%s skipped: DCS already in front" % label)
        return
    answer = api.push_to_front(window)
    time.sleep(0.5)
    in_front = api.foreground() == window
    write_front_note(dcs_saves, started_at, "%s done (SetForegroundWindow %s), DCS in front now: %s" % (label, answer, in_front))


def bring_dcs_forward_when_ready(process, dcs_saves: str, on_server: bool, started_at: float) -> None:
    """The background thread: at most two pushes, when DCS's window appears and when the sortie has loaded. Never raises."""
    try:
        api = WindowsApi.load()
        if api is None:
            return
        api.make_message_queue()
        watch = DcsProcessWatch(process)
        write_front_note(dcs_saves, started_at, "DCS started (process %d), waiting for its window" % process.pid)
        window = wait_for_dcs_window(api, watch, dcs_saves, started_at)
        if window is None:
            return
        write_front_note(dcs_saves, started_at, "DCS window found")
        push_if_behind(api, window, "push 1", dcs_saves, started_at)

        if on_server:
            what = "slot taken on the server"
            note_path = Path(dcs_saves) / "SQE" / "sqe_autojoin_log.txt"
            log_watch = None
        else:
            what = "sortie loaded"
            note_path = None
            log_watch = LogWatch(Path(dcs_saves) / "Logs" / "dcs.log", MISSION_LOADED_TEXT, started_at)
        deadline = time.time() + LOAD_WAIT_S
        ready = False
        while time.time() < deadline:
            if not watch.running():
                write_front_note(dcs_saves, started_at, "DCS ended before the %s: stopped" % what)
                return
            if log_watch is not None:
                ready = log_watch.seen()
            else:
                ready = slot_taken_since(note_path, started_at)
            if ready:
                break
            time.sleep(POLL_S)
        if not ready:
            write_front_note(dcs_saves, started_at, "%s not seen within %d:%02d after the window: no second push" % (what, LOAD_WAIT_S // 60, LOAD_WAIT_S % 60))
            return
        write_front_note(dcs_saves, started_at, what)
        # look the window up again: DCS may have made a new one by now; keep the old handle if none is found
        new_window = find_dcs_window(api.top_windows(), watch.process_ids)
        if new_window is not None:
            window = new_window
        push_if_behind(api, window, "push 2", dcs_saves, started_at)
    except Exception as error:      # a helper thread: whatever goes wrong must not disturb SQE
        write_front_note(dcs_saves, started_at, "stopped on an error: %r" % error)


def allow_any_foreground() -> None:
    """Right before DCS starts: let any process take the foreground (Windows only; does nothing elsewhere or on any failure)."""
    try:
        api = WindowsApi.load()
        if api is not None:
            api.allow_any_foreground()
    except Exception:       # never stop DCS from starting over this
        pass


def start_front_watch(process, dcs_saves: str, on_server: bool, started_at: float) -> None:
    if sys.platform != "win32":
        return
    try:
        thread = threading.Thread(target=bring_dcs_forward_when_ready, args=(process, dcs_saves, on_server, started_at),
                                  name="sqe-dcs-front", daemon=True)
        thread.start()
    except RuntimeError:
        pass


def pin_to_performance_cores(process, dcs_saves: str, started_at: float) -> None:
    """DCSAFFINITY: DCS (the Popen `process`) onto the performance cores; the result goes in sqe_front_log.txt. Never raises, never waits."""
    try:
        mask = cpu_affinity.performance_core_mask()
        problem = cpu_affinity.apply_to_process(process, mask)
        if problem:
            write_front_note(dcs_saves, started_at, "performance cores: not set (%s)" % problem)
        else:
            write_front_note(dcs_saves, started_at, "performance cores: DCS affinity set to %X" % mask)
    except Exception as error:      # never stop DCS from starting over this
        write_front_note(dcs_saves, started_at, "performance cores: not set (error: %s)" % error)


def launch(dcs_install: str, dcs_saves: str, miz_path, on_server: bool, black_scene: bool = False, perf_cores: bool = False) -> tuple:
    """Starts DCS into the built sortie. With `black_scene` the VR scene file is swapped first and put back when that DCS exits (DCSMENU-LAUNCH). With `perf_cores`
    DCS is put on the CPU's performance cores once it has started (DCSAFFINITY).
    -> (started, text for the user, warning: "" or why the black scene could not be put in place)."""
    exe = dcs_server.dcs_exe_path(dcs_install)
    if not exe.exists():
        return False, "DCS.exe was not found (Settings, DCS install folder).", ""
    if client_running():
        if on_server:
            return False, "DCS is already running: join the sortie by hand (Multiplayer, 127.0.0.1:%d, no password)." % dcs_server.SERVER_PORT, ""
        return False, "DCS is already running: open the sortie by hand (Mission, SQE folder).", ""
    warning = ""
    swapped = False
    if black_scene:
        swapped, scene_text = vr_scene.apply(dcs_install)
        if not swapped:
            warning = scene_text
    try:
        if on_server:
            side, slot = client_slot(miz_path)
            install_hook(dcs_saves)
            write_join_request(dcs_saves, side, slot)
            started_at = time.time()
            allow_any_foreground()
            process = subprocess.Popen([str(exe)], cwd=str(exe.parent))
            if perf_cores:
                pin_to_performance_cores(process, dcs_saves, started_at)
            start_front_watch(process, dcs_saves, on_server, started_at)
            if swapped:
                vr_scene.watch_and_restore(dcs_install, client_running, started_at)
            return True, "DCS is starting and will join the sortie on the local server.", warning
        started_at = time.time()
        allow_any_foreground()
        process = subprocess.Popen([str(exe), "--mission", str(miz_path)], cwd=str(exe.parent))
        if perf_cores:
            pin_to_performance_cores(process, dcs_saves, started_at)
        start_front_watch(process, dcs_saves, on_server, started_at)
        if swapped:
            vr_scene.watch_and_restore(dcs_install, client_running, started_at)
        return True, "DCS is starting with the sortie.", warning
    except OSError as error:
        if swapped:
            vr_scene.restore(dcs_install)                       # DCS did not start: the stock file goes back at once
        return False, "Could not start DCS: %s" % error, warning
