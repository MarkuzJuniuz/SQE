"""The progress of a companion app that writes crew stories, for the slim card in the sidebar. No Qt in here.

The companion app keeps one small file, `crew_writing.json` in SQE's config folder. SQE only reads it, never writes or deletes it:

    {"format": 1, "state": "writing", "what": "Stories for the crew", "now": "Viper 2", "done": 14, "total": 40,
     "seconds_left": 360, "beat": 1700000000.0}

state         "writing", "paused", "done" or "failed"
seconds_left  whole seconds, or null when the writer does not know yet
beat          unix time, renewed every few seconds while writing or paused: an old beat means the writer has stopped

A missing, broken or unknown file means "nothing to show", never an error.
The time is always an argument, so a test does not have to wait.
"""
from __future__ import annotations
import json
import math
from dataclasses import dataclass
from pathlib import Path

FILE_NAME = "crew_writing.json"
FORMAT = 1
STATES = ("writing", "paused", "done", "failed")
MAX_FILE_BYTES = 64 * 1024            # the real file is a few hundred bytes: anything bigger is not ours
STALE_SECONDS = 30                    # a writer that is alive renews its beat every 5 seconds
FUTURE_SECONDS = 60                   # a beat further ahead than this means the PC's clock was changed
FORGET_SECONDS = 10 * 60              # a run that stopped earlier than this is old news when SQE starts
STOPPED_SHOWN_SECONDS = 60            # "stopped" stays this long, then the card goes away


@dataclass(frozen=True)
class Report:
    """The checked content of the file."""
    state: str
    what: str
    now: str
    done: int
    total: int
    seconds_left: int | None
    beat: float


@dataclass(frozen=True)
class Shown:
    """What the card shows."""
    status: str               # "writing", "paused" or "stopped"
    what: str
    now: str
    count: str                # "14 of 40"
    percent: int
    note: str                 # "about 6 min left", "under a minute", "paused", "stopped" or ""

    def line(self) -> str:
        """Everything but the note on one line: "Stories for the crew: Viper 2, 14 of 40"."""
        if self.now:
            return f"{self.what}: {self.now}, {self.count}"
        return f"{self.what}: {self.count}"


def _is_whole_number(value) -> bool:
    # In Python True and False are ints too, so they need their own check.
    if isinstance(value, bool):
        return False
    return isinstance(value, int)


def _one_line(text: str) -> str:
    """Line breaks and double spaces become one space, so a text can't make the card taller."""
    return " ".join(text.split())


def parse(raw: bytes) -> Report | None:
    """The file's content as a Report, or None when anything about it is wrong."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))     # some programs put a byte order mark in front: read both
    except (ValueError, RecursionError):              # not UTF-8, half a file, no JSON, or nested without end
        return None
    if not isinstance(data, dict):
        return None
    file_format = data.get("format")
    if not _is_whole_number(file_format) or file_format != FORMAT:
        return None
    state = data.get("state")
    what = data.get("what")
    now = data.get("now")
    if not isinstance(state, str) or state not in STATES:
        return None
    if not isinstance(what, str) or not isinstance(now, str):
        return None
    done = data.get("done")
    total = data.get("total")
    if not _is_whole_number(done) or not _is_whole_number(total):
        return None
    if done < 0 or total < 1 or done > total:
        return None
    seconds_left = data.get("seconds_left")
    if seconds_left is not None:
        if not _is_whole_number(seconds_left):
            return None
        if seconds_left < 0:                          # a guess that ran out: the rest of the file is still good
            seconds_left = None
    beat = data.get("beat")
    if isinstance(beat, bool) or not isinstance(beat, (int, float)):
        return None
    try:
        beat = float(beat)
    except OverflowError:                             # a whole number too big for a float
        return None
    if not math.isfinite(beat):                       # Python's JSON reader lets NaN and Infinity through
        return None
    what = _one_line(what)
    if not what:
        what = "Crew stories"
    return Report(state, what, _one_line(now), done, total, seconds_left, beat)


def time_left_text(seconds: int | None) -> str:
    """Whole minutes, because the number is only a guess. "" when it is not known."""
    if seconds is None:
        return ""
    if seconds < 60:
        return "under a minute"
    minutes = (seconds + 30) // 60
    return f"about {minutes} min left"


class CrewWriting:
    """Reads the file when it changed and says what to show now. Call `look` once a second."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.report = None                # the last good content, or None
        self._stamp = None                # time and size of the file when it was last read
        self._stopped_since = None        # when SQE first saw that the writer had stopped
        self._stopped_beat = None         # the beat of the report that said so

    def look(self, now: float) -> Shown | None:
        """What to show at the time `now` (unix seconds), or None for no card."""
        self._read_if_changed()
        return self._decide(now)

    def _read_if_changed(self) -> None:
        try:
            info = self.path.stat()
        except FileNotFoundError:
            self.report = None
            self._stamp = None
            return
        except (OSError, ValueError):
            return                        # the file is busy: keep what we know, look again in a second
        stamp = (info.st_mtime_ns, info.st_size)
        if stamp == self._stamp:
            return
        if info.st_size > MAX_FILE_BYTES:
            self.report = None
            self._stamp = stamp
            return
        try:
            raw = self.path.read_bytes()
        except OSError:
            return                        # the writer is swapping the file right now: the old stamp stays, so the next look tries again
        self._stamp = stamp
        self.report = parse(raw)

    def _decide(self, now: float) -> Shown | None:
        report = self.report
        if report is None:
            return None
        if report.state == "done":
            self._stopped_since = None    # a run that ended well: the next one that stops gets its own minute
            return None
        age = now - report.beat
        if age > FORGET_SECONDS:
            return None
        beat_is_good = -FUTURE_SECONDS <= age <= STALE_SECONDS
        if report.state != "failed" and beat_is_good:
            self._stopped_since = None
            if report.state == "paused":
                return self._shown(report, "paused", "paused")
            return self._shown(report, "writing", time_left_text(report.seconds_left))
        # Failed, or no sign of life: say so for a minute, then leave the player alone.
        if beat_is_good and report.beat != self._stopped_beat:
            self._stopped_since = None    # "failed" with a new beat is another run that failed at once: it gets its own minute
        if self._stopped_since is None or now < self._stopped_since:      # the second case: the clock was set back
            self._stopped_since = now
            self._stopped_beat = report.beat
        if now - self._stopped_since >= STOPPED_SHOWN_SECONDS:
            return None
        return self._shown(report, "stopped", "stopped")

    @staticmethod
    def _shown(report: Report, status: str, note: str) -> Shown:
        percent = report.done * 100 // report.total         # rounded down: 100% only when every piece is done
        count = f"{report.done} of {report.total}"
        return Shown(status, report.what, report.now, count, percent, note)
