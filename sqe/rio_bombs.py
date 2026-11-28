"""F-14 RIO "Setup Bombs" (experimental, S242; XO 2026-11-28, the air-to-ground calls that replace Hunt Bandit).

Once the player's jet is airborne and he has pressed the HUD A/G mode button and the LANTIRN is on (the RIO export script watches the cockpit), F10 > Other > RIO Enhancements > Setup Bombs offers "Arm Singles" and "Arm Pairs". Either call has Jester set up the bomb run with Heatblur's
set commands (DCS `Mods/aircraft/F14/Cockpit/command_defs.lua`, Heatblur manual "Jester / Iceman set commands"), sent from the player's PC by the RIO export script
(`data/sqe_f14_radar_export.lua`, the same one Hunt Bandit used):
- the stations that carry bombs selected (10026), the bomb type on the weapon wheel (10027; the F-14B(U)'s JDAMs have no wheel entry), attack mode CMPTR TGT (10028),
  delivery STEP with singles or pairs (10029);
- the LANTIRN on the target: Jester tracks the trigger zone `LantirnZone01` that the mission places on the TGT point (10013), zoomed to narrow (10035);
- F-14B(U) with JDAMs: the TGT waypoint selected (10037) and its coordinates sent to each JDAM station (10039).
Not possible by command: the fuzing (the crew's switch) and the laser code (no command; the LANTIRN and the bombs both default to 1688, from memory: S242's flight check
looks). The quantity and interval rollers (10030, 10031) are left as they are: their values are not documented.

Ground units and AI are not touched; only the player's own jet gets these calls. Pure functions, no pydcs.
"""
from __future__ import annotations

from .rio_nav import MENU_LUA, MENU_TITLE

REQUEST_FILE = "SQE_bombs.req"
READY_FILE = "SQE_bombs.res"            # the RIO export script writes SQEBOMBREADY here once the A/G HUD button was pressed and the LANTIRN is on
SETUP_TITLE = "Setup Bombs"
SINGLES_TITLE = "Arm Singles"
PAIRS_TITLE = "Arm Pairs"
LANTIRN_ZONE = "LantirnZone01"
LANTIRN_ZONE_VALUE = 0.01          # 10013: 0.01 = the zone named LantirnZone01
ZOOM_NARROW = 0.66                 # 10035: 0 auto, 0.33 wide, 0.66 narrow, 1.0 expanded
ATTACK_CMPTR_TGT = 0.0             # 10028
SINGLES, PAIRS = 0.00, 0.01        # 10029: 0.xy, x 0 STP / 1 RPL, y 0 SGL / 1 PRS
# pydcs pylon of the F-14B / B(U) -> the station number Jester's 10026 / 10039 use (1 to 8): 1A / 1B, 2, the tunnel 3 to 6, 7, 8B / 8A
PYLON_STATION = {1: 1, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 8}
# 10027 weapon wheel, by a word in the weapon's pydcs name (first match wins; Mk-82 low drag unless the name says Snakeye / high drag)
WHEEL = (("GBU_10", 0.26), ("GBU_12", 0.27), ("GBU_16", 0.28), ("GBU_24", 0.29), ("SNAKEYE", 0.12), ("MK_82", 0.13), ("MK_83", 0.15), ("MK_84", 0.16),
         ("MK_81", 0.11), ("MK_20", 0.22), ("ROCKEYE", 0.22), ("CBU_59", 0.19), ("BDU_33", 0.30))
JDAM_WORDS = ("GBU_31", "GBU_38", "GBU_32")


def bomb_stations(pylon_weapons: dict) -> tuple:
    """`pylon_weapons` {pylon: weapon name (pydcs, upper case)} of the player's jet -> (stations with bombs [sorted], wheel value or None, jdam: bool)."""
    stations = []
    wheel = None
    jdam = False
    for pylon in sorted(pylon_weapons):
        name = str(pylon_weapons[pylon]).upper().replace("-", "_")
        is_jdam = False
        for word in JDAM_WORDS:
            if word in name:
                is_jdam = True
        found = None
        for word, value in WHEEL:
            if word in name:
                found = value
                break
        if not is_jdam and found is None:
            continue
        station = PYLON_STATION.get(int(pylon))
        if station is None or station in stations:
            continue
        stations.append(station)
        if is_jdam:
            jdam = True
        elif wheel is None:
            wheel = found
    stations.sort()
    return stations, wheel, jdam


def orders(stations: list, wheel, jdam: bool, pairs: bool, tgt_waypoint) -> list:
    """The set commands of one call, in order: [(command, value)]."""
    out = []
    for station in stations:
        out.append((10026, round(station / 10.0 + 0.01, 2)))          # 0.x1 = station x up
    if wheel is not None and not jdam:
        out.append((10027, wheel))
    out.append((10028, ATTACK_CMPTR_TGT))
    if pairs:
        out.append((10029, PAIRS))
    else:
        out.append((10029, SINGLES))
    out.append((10013, LANTIRN_ZONE_VALUE))
    out.append((10035, ZOOM_NARROW))
    if jdam and tgt_waypoint:
        out.append((10037, round(int(tgt_waypoint) / 100.0, 2)))
        for station in stations:
            if 3 <= station <= 6:
                out.append((10039, round(station / 10.0, 2)))
    return out


def _orders_text(pairs_list: list) -> str:
    parts = []
    for command, value in pairs_list:
        parts.append("%d:%.2f" % (command, value))
    return " ".join(parts)


def _lua_text(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


_SCRIPT = r"""
-- SQE F-14 RIO Setup Bombs (S242). Writes plain text files only.
if not (io and lfs) then
  return
end
local PLAYER, GROUP = __UNIT__, __GROUP__
local request_path = lfs.writedir() .. [[Logs\__REQUEST__]]
local requests = 0
local function ask(orders, words)
  local unit = Unit.getByName(PLAYER)
  if not (unit and unit:isExist()) then return end
  requests = requests + 1
  local file = io.open(request_path, "w")
  if not file then
    trigger.action.outTextForGroup(GROUP, "RIO: could not reach the jet (no file access).", 10)
    return
  end
  file:write(string.format("SQEBOMB %d %d %s", requests, math.floor(timer.getTime()), orders))
  file:close()
  trigger.action.outTextForGroup(GROUP, "RIO: " .. words, 15)
end
local function add_menu()
  __MENU_LUA__local bombs_menu = missionCommands.addSubMenuForGroup(GROUP, "__SETUP__", rio_menu)
  missionCommands.addCommandForGroup(GROUP, "__SINGLES__", bombs_menu, function() ask(__SINGLES_ORDERS__, __SINGLES_WORDS__) end)
  missionCommands.addCommandForGroup(GROUP, "__PAIRS__", bombs_menu, function() ask(__PAIRS_ORDERS__, __PAIRS_WORDS__) end)
end
-- XO 2026-11-28: the menu waits for the cockpit: the RIO export script on the player's PC writes SQEBOMBREADY into Logs\__READY__ once it has seen the A/G
-- HUD button pressed and then the LANTIRN on. What the file holds when the mission starts is old (an earlier flight): only a change counts.
local ready_path = lfs.writedir() .. [[Logs\__READY__]]
local function read_ready()
  local file = io.open(ready_path, "r")
  if not file then return "" end
  local text = file:read("*a") or ""
  file:close()
  return text
end
local old_ready = read_ready()
local airborne = false
local cockpit_ready = false
-- XO 2026-11-28: "no more mshl test. As long as i took off already": the menu comes once the jet has been airborne and the cockpit is ready, in either order
local function watch_ready()
  if not airborne then
    local unit = Unit.getByName(PLAYER)
    if unit and unit:isExist() and unit:inAir() then
      airborne = true
    end
  end
  if not cockpit_ready then
    local text = read_ready()
    if text ~= old_ready and string.find(text, "SQEBOMBREADY", 1, true) then
      cockpit_ready = true
    end
  end
  if airborne and cockpit_ready then
    add_menu()
    trigger.action.outTextForGroup(GROUP, "RIO: pod's up. Setup Bombs is in the RIO menu.", 10)
    return nil
  end
  return timer.getTime() + 2
end
timer.scheduleFunction(watch_ready, nil, timer.getTime() + 1)
"""


def mission_script(group_id: int, unit_name: str, stations: list, wheel, jdam: bool, tgt_waypoint) -> str:
    """The mission's DoScript text for the player's F-14 group: the Setup Bombs menu once the jet is airborne and the cockpit is ready."""
    singles = orders(stations, wheel, jdam, False, tgt_waypoint)
    pairs = orders(stations, wheel, jdam, True, tgt_waypoint)
    kind = "JDAMs, target coordinates sent to the bombs" if jdam else "bombs on the wheel, CMPTR TGT"
    singles_words = "Setting up singles: %s; LANTIRN on the target, zoomed in. Fuze is yours." % kind
    pairs_words = "Setting up pairs: %s; LANTIRN on the target, zoomed in. Fuze is yours." % kind
    menu = MENU_LUA.replace("__MENU_TITLE__", MENU_TITLE)
    script = _SCRIPT.replace("__MENU_LUA__", menu)
    values = {
        "__UNIT__": _lua_text(unit_name), "__GROUP__": str(int(group_id)), "__REQUEST__": REQUEST_FILE, "__READY__": READY_FILE,
        "__SETUP__": SETUP_TITLE, "__SINGLES__": SINGLES_TITLE, "__PAIRS__": PAIRS_TITLE,
        "__SINGLES_ORDERS__": _lua_text(_orders_text(singles)), "__PAIRS_ORDERS__": _lua_text(_orders_text(pairs)),
        "__SINGLES_WORDS__": _lua_text(singles_words), "__PAIRS_WORDS__": _lua_text(pairs_words),
    }
    for mark, value in values.items():
        script = script.replace(mark, value)
    return script
