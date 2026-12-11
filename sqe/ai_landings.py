"""How AI flights land at a field: DCS's own overhead break, where it is safe.

DCS's Mission Editor has "Landing Options" for a flight (option 36; pydcs does not know it). "Overhead break": two low laps over the field, a break over
the runway, a short final, and the jets land one at a time. Without it a pair flies one long straight final about 30 m apart.

Flown 2026-12-11 on the test server (AILAND, DCS 2.9.32, eight Caucasus fields): the jets in BREAK_JETS landed every time; the F-15E did not (wingmen too
low in the turn to final), so every type that is not in the list lands as before. With three pairs arriving at one field the last jet was down sooner.

It is a pattern flown by eye: by day and in good weather only (judgment call: no cloud or haze that `weather.low_visibility` calls low). It is also low over
the field for several minutes, so no AI flight flies it while you take off or land there.
"""
from __future__ import annotations

import datetime

from dcs import task

from . import timeofday, weather

BREAK_JETS = {"FA_18C_hornet", "F_16C_50", "F_15C", "F_117A", "A_10A", "A_10C_2", "F_14B"}      # pydcs class names, as in `aircraft.py`
YOUR_TAKEOFF_CLEAR_S = 300      # after your planned takeoff: you may be late (judgment call)
YOUR_LANDING_CLEAR_S = 900      # before and after your planned landing: both times are estimates (judgment call; the pattern itself takes 4 to 5 minutes)


class LandingOption(task.Option):
    """The Mission Editor's "Landing Options" (DCS: MissionEditor/modules/me_action_db.lua)."""
    Key = 36
    STRAIGHT_IN = 0
    FORCE_PAIR = 1
    RESTRICT_PAIR = 2
    OVERHEAD_BREAK = 3


task.options[LandingOption.Key] = LandingOption      # so pydcs can read such a mission back


def meets_you(landing_s: float, your_takeoff_s: float, your_landing_s: float) -> bool:
    """Would a flight that lands at `landing_s` be in the pattern while you take off or land at the same field? (All in seconds of mission time.)"""
    if landing_s < your_takeoff_s + YOUR_TAKEOFF_CLEAR_S:
        return True
    return abs(landing_s - your_landing_s) < YOUR_LANDING_CLEAR_S


def flown_by_eye(wx, mission_start: datetime.datetime, landing_s: float) -> bool:
    """Is it day, with good weather, when the flight lands?"""
    if weather.low_visibility(wx):
        return False
    landing_time = mission_start + datetime.timedelta(seconds=landing_s)
    return not timeofday.is_night(landing_time.date(), landing_time.strftime("%H:%M"))


def set_overhead_break(group) -> None:
    """The flight's landing option, on its first point (where it was flown in the test)."""
    group.points[0].tasks.append(LandingOption(LandingOption.OVERHEAD_BREAK))
