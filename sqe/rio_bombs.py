"""F-14 RIO "Setup Bombs" (experimental, S242; XO 2026-11-28, the air-to-ground calls that replace Hunt Bandit).

Once the LANTIRN is on (the RIO export script watches the cockpit), Jester puts the pod on the target and designates (`point_orders`). Then, by itself once the jet is
airborne and SETUP_AFTER_POINT_S after that (XO 2026-12-03: "can it auto-execute as long as the jet has bombs and the TGP has lit up?" ... "Then there'll be no need
for the menu item"), Jester sets up the bomb run, singles; there is no F10 menu item any more (it was one command since S265). The setup uses Heatblur's set commands (DCS `Mods/aircraft/F14/Cockpit/command_defs.lua`, Heatblur manual "Jester / Iceman set commands"), sent from the player's PC by the RIO export script
(`data/sqe_f14_radar_export.lua`, the same one Hunt Bandit used):
- the stations that carry bombs selected (10026), the bomb type on the weapon wheel (10027; the F-14B(U)'s JDAMs have no wheel entry), attack mode MAN (10028; S242d, XO 2026-12-02),
  delivery STEP with singles (10029; pairs are the crew's call on Jester's own wheel);
- the LANTIRN on the target: done by `point_orders` at pod-on (the plain F-14B tracks the trigger zone `LantirnZone01` on the TGT point, 10013); the setup only zooms to narrow
  (10035) and does not track the zone again, which could pull the pod off the designation just made;
- F-14B(U) with JDAMs: the TGT waypoint selected (10037) and its coordinates sent to each JDAM station (10039).
Not possible by command: the fuzing (the crew's switch) and the laser code (no command; the LANTIRN and the bombs both default to 1688, from memory: S242's flight check
looks). The quantity and interval rollers (10030, 10031) are left as they are: their values are not documented.

Ground units and AI are not touched; only the player's own jet gets these calls. Pure functions, no pydcs.
"""
from __future__ import annotations

# S270 (XO 2026-12-04: "no more autosetup bombs. we'll let other players sort it out"): Setup Bombs is off for now, the pod pointing at pod-on included.
# False = no Setup Bombs script and no LantirnZone01 zone in the mission; the RIO navigation, the fuze settings and the install stay as they are. True brings it back.
SETUP_BOMBS_ON = False

REQUEST_FILE = "SQE_bombs.req"
READY_FILE = "SQE_bombs.res"            # the RIO export script writes SQEBOMBREADY here once the LANTIRN is on
CLOCK_FILE = "SQE_bombs.clk"            # S242b: the mission script writes it at its start; the file's time gives the mission's start in wall-clock time
# The automatic setup goes out at least this long after the pod request: a new request replaces what the export is still sending (the slew-zoom-designate takes
# POINT_SLEW_WAIT_S + ZOOM_WAIT_S plus an order gap each, about 7 s), so 15 s leaves room (judgment call). It also waits until the jet is airborne: whether
# Jester takes JDAM coordinates on the ramp is not known (judgment call, costs nothing).
SETUP_AFTER_POINT_S = 15
LANTIRN_ZONE = "LantirnZone01"
LANTIRN_ZONE_VALUE = 0.01          # 10013: 0.01 = the zone named LantirnZone01
ZOOM_NARROW = 0.66                 # 10035: 0 auto, 0.33 wide, 0.66 narrow, 1.0 expanded
# S242e: the LANTIRN stick's QWP+ (Heatblur Cockpit/devices.lua LANTIRN = 7, command_defs.lua LANTIRN_QWP_Plus = 3511, read 2026-12-02 with lupa; a Heatblur update can renumber them)
LANTIRN_DEVICE = 7
LANTIRN_QWP_PLUS = 3511
POINT_SLEW_WAIT_S = 4.0            # judgment call: the pod's slew to the waypoint before the zoom (not measured)
ZOOM_WAIT_S = 2.0                  # judgment call: the zoom settles before Jester designates (not measured)
# 10028 ATTK MODE knob: 0.0 CMPTR TGT, 0.1 CMPTR IP, 0.2 CMPTR PLT, 0.3 MAN (Jester set commands). S242d (XO 2026-12-02: "i prefer manual"): MAN for every bomb;
# the Heatblur manual (p. 1075) allows JDAMs only Manual or Computer Pilot, so CMPTR TGT was wrong for them
ATTACK_MAN = 0.3
SINGLES, PAIRS = 0.00, 0.01        # 10029: 0.xy, x 0 STP / 1 RPL, y 0 SGL / 1 PRS
# pydcs pylon of the F-14B / B(U) -> the station number Jester's 10026 / 10039 use (1 to 8): 1A / 1B, 2, the tunnel 3 to 6, 7, 8B / 8A
PYLON_STATION = {1: 1, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 8}
# 10027 weapon wheel, by a word in the weapon's pydcs name (first match wins; Mk-82 low drag unless the name says Snakeye / high drag)
WHEEL = (("GBU_10", 0.26), ("GBU_12", 0.27), ("GBU_16", 0.28), ("GBU_24", 0.29), ("SNAKEYE", 0.12), ("MK_82", 0.13), ("MK_83", 0.15), ("MK_84", 0.16),
         ("MK_81", 0.11), ("MK_20", 0.22), ("ROCKEYE", 0.22), ("CBU_59", 0.19), ("BDU_33", 0.30))
JDAM_WORDS = ("GBU_31", "GBU_38", "GBU_32")
# The fuze (XO 2026-11-28 "set fuse as appropriate"): Jester's wheel option turns two RIO armament-panel switches; the export script turns them the same way on the
# weapons device. Numbers from Heatblur's Cockpit/devices.lua (WEAPONS = 55) and command_defs.lua (WEAP_Elec_Fuse 3152, WEAP_Mech_Fuse 3155), loaded in lupa
# 2026-11-28 (the same load gives the proxy device 1 and 10029, as known); values from Input/F-14-RIO/keyboard/default.lua. A Heatblur update can renumber them.
WEAPONS_DEVICE = 55
ELEC_FUSE, MECH_FUSE = 3152, 3155
ELEC_INST, ELEC_DLY1, ELEC_DLY2 = 0.5, 0.75, 1.0      # Safe 0, VT 0.25, INST 0.5, DLY1 0.75, DLY2 1.0
MECH_NOSE, MECH_NOSE_TAIL = 1.0, -1.0                 # Nose 1, Safe 0, Nose/Tail -1
# Heatblur manual (stores, Mk-80 series and Rockeye pages): the Mk-80s have nose fuzes only, drop with Mech N; the retarded Mk-82AIR / Snakeye need N/T for the fins;
# the Mk-20 Rockeye Mech N. Paveways and JDAMs fuze electrically (FMU-139 tail fuze): INST on soft targets, a delay into a structure, the longest delay on a runway
# (judgment calls; public guidance: Navy ordnance manual https://tpub.com/aviord321/8.htm, https://www.fighterpilotpodcast.com/post/understanding-the-fmu-139-and-its-employment-options).
MECH_FUSED = ("MK_81", "MK_82", "MK_83", "MK_84", "MK_20", "ROCKEYE", "SNAKEYE", "CBU_59")
RETARDED = ("SNAKEYE", "MK_82AIR", "AIR")
ELEC_FUSED = ("GBU_10", "GBU_12", "GBU_16", "GBU_24") + JDAM_WORDS
BUILDING_KINDS = ("DEPOT", "C2")          # a delay to burst inside the structure (a works plant is a DEPOT)
SOFT_KINDS = ("ARMOR", "ARTILLERY", "SAM", "EWR", "FUEL", "AIRFIELD")


def fuze_orders(weapon_names: list, target_kind: str, runway: bool) -> list:
    """The fuze switch orders [(device, command, value)] for the player's bombs (weapon names, upper case) on a target of `target_kind` (AssetKind value).
    Only the switch the bombs use is turned, so a bomb never meets a Safe it did not have."""
    mech = None
    elec = False
    for name in weapon_names:
        text = str(name).upper().replace("-", "_").replace(" ", "_")
        for word in ELEC_FUSED:
            if word in text:
                elec = True
        for word in MECH_FUSED:
            if word in text:
                retarded = False
                for mark in RETARDED:
                    if mark in text and word in ("MK_82", "SNAKEYE"):
                        retarded = True
                if retarded:
                    mech = MECH_NOSE_TAIL
                elif mech is None:
                    mech = MECH_NOSE
    out = []
    if mech is not None:
        out.append((WEAPONS_DEVICE, MECH_FUSE, mech))
    if elec:
        if runway:
            value = ELEC_DLY2
        elif str(target_kind) in BUILDING_KINDS:
            value = ELEC_DLY1
        else:
            value = ELEC_INST
        out.append((WEAPONS_DEVICE, ELEC_FUSE, value))
    return out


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


def orders(stations: list, wheel, jdam: bool, pairs: bool, tgt_waypoint, waypoint_cue: bool = False) -> list:
    """The set commands of one call, in order: [(command, value)]. `waypoint_cue` (S242e, the F-14B(U)): the pod is already on the target waypoint
    (`point_orders`), so the zone track, which would pull it off, is left out."""
    out = []
    for station in stations:
        out.append((10026, round(station / 10.0 + 0.01, 2)))          # 0.x1 = station x up
    if wheel is not None and not jdam:
        out.append((10027, wheel))
    out.append((10028, ATTACK_MAN))
    # S265 (XO 2026-12-02: "not pairs, just singles"): the one Setup Bombs call arms singles; pairs stay possible for other callers
    if pairs:
        out.append((10029, PAIRS))
    else:
        out.append((10029, SINGLES))
    if not waypoint_cue:
        out.append((10013, LANTIRN_ZONE_VALUE))
    out.append((10035, ZOOM_NARROW))
    if jdam and tgt_waypoint:
        out.append((10037, round(int(tgt_waypoint) / 100.0, 2)))
        for station in stations:
            if 3 <= station <= 6:
                out.append((10039, round(station / 10.0, 2)))
    return out


def point_orders(waypoint_cue: bool) -> list:
    """S242e (XO 2026-12-02: "once lantirn is on point it to wp already regardless of anything ... automatically designates the waypoint coordinates"):
    sent by itself once the pod is on, before any menu call. F-14B(U): one QWP+ press on the LANTIRN stick (the target waypoint "TGTXSTL" is the pod's only
    LANTIRN waypoint), a wait for the pod to slew, zoom narrow, Jester's manual designate (10014: what is under the cross). Plain F-14B: QWp steps through
    every WCS waypoint and how many presses reach ST is not documented, so Jester tracks the zone on the target instead (10013), then the same wait and designate.
    The export holds a LANTIRN stick press until the pod is operational."""
    out = []
    if waypoint_cue:
        out.append((LANTIRN_DEVICE, LANTIRN_QWP_PLUS, 1.0))
    else:
        out.append((10013, LANTIRN_ZONE_VALUE))
    out.append(("wait", POINT_SLEW_WAIT_S))
    out.append((10035, ZOOM_NARROW))
    out.append(("wait", ZOOM_WAIT_S))
    out.append((10014, 1.0))
    return out


def _orders_text(pairs_list: list) -> str:
    """"10026:0.31 ..." for proxy set commands (command, value); "55/3152:0.50" for a cockpit switch (device, command, value); "W:4.00" = the export waits 4 s."""
    parts = []
    for order in pairs_list:
        if order[0] == "wait":
            parts.append("W:%.2f" % order[1])
        elif len(order) == 3:
            parts.append("%d/%d:%.2f" % order)
        else:
            parts.append("%d:%.2f" % order)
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
local mission_start_wall = nil
local function ask(orders, words)
  local unit = Unit.getByName(PLAYER)
  if not (unit and unit:isExist()) then return end
  requests = requests + 1
  local file = io.open(request_path, "w")
  if not file then
    trigger.action.outTextForGroup(GROUP, "RIO: could not reach the jet (no file access).", 10)
    return
  end
  -- S242e: "M<wall clock start>" makes the text new in every mission, so the export never takes it for an earlier flight's identical request (it skips that token)
  file:write(string.format("SQEBOMB %d %d M%d %s", requests, math.floor(timer.getTime()), math.floor(mission_start_wall or 0), orders))
  file:close()
  trigger.action.outTextForGroup(GROUP, "RIO: " .. words, 15)
end
-- XO 2026-12-03: the setup goes by itself, no menu item: once the jet is airborne and SETUP_AFTER_S after the pod request
-- (a new request replaces what the export is still sending, so the slew-zoom-designate must be done first)
local SETUP_AFTER_S = __SETUP_AFTER__
local point_time = 0
local function watch_setup()
  local unit = Unit.getByName(PLAYER)
  if not (unit and unit:isExist()) then
    return nil
  end
  if timer.getTime() >= point_time + SETUP_AFTER_S and unit:inAir() then
    ask(__SETUP_ORDERS__, __SETUP_WORDS__)
    return nil
  end
  return timer.getTime() + 2
end
-- XO 2026-11-28: the menu waits for the cockpit: the RIO export script on the player's PC writes SQEBOMBREADY into Logs\__READY__ once the LANTIRN is on.
local ready_path = lfs.writedir() .. [[Logs\__READY__]]
local function read_ready()
  local file = io.open(ready_path, "r")
  if not file then return "" end
  local text = file:read("*a") or ""
  file:close()
  return text
end
-- Fallback (no file clock): what the file holds when the script starts is old, only a change counts.
local old_ready = read_ready()
-- S242b (XO 2026-12-01): the export writes the ready file once, at mission time 0 when the pod is on at spawn; a text compare then saw "no change" and the menu never came.
-- So the file counts when it was WRITTEN DURING THIS MISSION. os is sanitized, so the mission's start in wall-clock time comes from a small file written now:
-- its modification time (lfs) minus the mission time.
local clock_path = lfs.writedir() .. [[Logs\__CLOCK__]]
local READY_SLACK_S = 10   -- lfs times are whole seconds and the export writes at mission time 0; an earlier flight's file is a mission load (about 60 s) older
local clock_file = io.open(clock_path, "w")
if clock_file then
  clock_file:write("SQE " .. tostring(math.floor(timer.getTime())))
  clock_file:close()
  local clock_time = lfs.attributes(clock_path, "modification")
  if clock_time then
    mission_start_wall = clock_time - timer.getTime()
  end
end
local function ready_counts(text)
  if not string.find(text, "SQEBOMBREADY", 1, true) then return false end
  if mission_start_wall then
    local ready_time = lfs.attributes(ready_path, "modification")
    if ready_time then
      return ready_time >= mission_start_wall - READY_SLACK_S
    end
  end
  return text ~= old_ready
end
-- XO 2026-11-28: "How about just waiting for the lantirn to be on? No more waypoint and my button tests?": the LANTIRN on is the only condition
local function watch_ready()
  local text = read_ready()
  if ready_counts(text) then
    -- S242e (XO 2026-12-02: "once lantirn is on point it to wp already regardless of anything"): the pod goes to the target and Jester designates, no menu needed
    ask(__POINT_ORDERS__, __POINT_WORDS__)
    point_time = timer.getTime()
    timer.scheduleFunction(watch_setup, nil, timer.getTime() + 2)
    return nil
  end
  return timer.getTime() + 2
end
timer.scheduleFunction(watch_ready, nil, timer.getTime() + 1)
"""


FUZE_WORDS = {(MECH_FUSE, MECH_NOSE): "mech fuze nose", (MECH_FUSE, MECH_NOSE_TAIL): "mech fuze nose/tail",
              (ELEC_FUSE, ELEC_INST): "elec fuze INST", (ELEC_FUSE, ELEC_DLY1): "elec fuze DLY1", (ELEC_FUSE, ELEC_DLY2): "elec fuze DLY2"}


def mission_script(group_id: int, unit_name: str, stations: list, wheel, jdam: bool, tgt_waypoint, weapon_names=(), target_kind: str = "", runway: bool = False,
                   waypoint_cue: bool = False) -> str:
    """The mission's DoScript text for the player's F-14 group: once the LANTIRN is on, the pod pointed at the target and designated (`point_orders`); once airborne
    and SETUP_AFTER_POINT_S later, the bomb setup by itself (no menu item).
    `weapon_names` / `target_kind` / `runway` choose the fuze; `waypoint_cue` = the target waypoint is a LANTIRN waypoint (the B(U)'s "TGTXSTL")."""
    fuzes = fuze_orders(list(weapon_names), target_kind, runway)
    point = point_orders(waypoint_cue)
    # The setup request replaces whatever the export still holds: in the B(U) the pod request waits until the pod is operational (up to 15 min), so a
    # take-off before the pod warmed up would lose it. The setup therefore starts with the pod orders again (the B(U)'s press still held until operational),
    # then arms; after the designate it never tracks the zone again (the last argument True leaves it out).
    setup = point + orders(stations, wheel, jdam, False, tgt_waypoint, True) + fuzes
    if waypoint_cue:
        point_words = "Pod's up. Slewing it to the target waypoint, zooming in and designating."
    else:
        point_words = "Pod's up. Putting it on the target, zooming in and designating."
    # (the setup words below follow the same request, which re-checks the pod on the target first)
    if jdam:
        kind = "JDAMs, target coordinates sent to the bombs, attack mode manual"
    else:
        kind = "bombs on the wheel, attack mode manual"
    fuze_parts = []
    for _device, command, value in fuzes:
        fuze_parts.append(FUZE_WORDS.get((command, value), "fuze set"))
    if fuze_parts:
        fuze_text = ", ".join(fuze_parts)
    else:
        fuze_text = "fuze is yours"
    pod_text = "LANTIRN stays on the target"
    if waypoint_cue:
        pod_text = "LANTIRN stays on the target waypoint"
    setup_words = "Setting up singles: %s; %s; %s." % (kind, pod_text, fuze_text)
    script = _SCRIPT
    values = {
        "__UNIT__": _lua_text(unit_name), "__GROUP__": str(int(group_id)), "__REQUEST__": REQUEST_FILE, "__READY__": READY_FILE, "__CLOCK__": CLOCK_FILE,
        "__SETUP_AFTER__": str(int(SETUP_AFTER_POINT_S)),
        "__SETUP_ORDERS__": _lua_text(_orders_text(setup)), "__SETUP_WORDS__": _lua_text(setup_words),
        "__POINT_ORDERS__": _lua_text(_orders_text(point)), "__POINT_WORDS__": _lua_text(point_words),
    }
    for mark, value in values.items():
        script = script.replace(mark, value)
    return script
