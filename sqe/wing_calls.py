"""F10 > Other > Wingmen: calls to the AI wingmen of your own flight.

WINGRANGE: when they shoot their radar missiles (Shoot Early / Late / Normal).
WINGBRACKET: one call sends them out to the side and ahead, so a bandit ends up between you and them, then they come home by themselves.
Not on a ground-attack flight: a bracket or rejoin replaces the wingman's whole task, his attack order with it.

DCS decides how far out an AI fighter fires by one option (missile attack range). A mission script sets it on each wingman's own controller: flown in
XO's client 2026-12-10 (WINGTACTICS, DCS 2.9.32, F/A-18C, a MiG-29S nose-on at 25,000 ft): first AIM-120C at 28.4 nm on the maximum range, 18.5 nm
with no option, 8.5 nm on the no-escape zone; a wingman in the player's own flight obeys like any other.

The bracket is the section's basic attack: it forces the bandit between the two jets (CNATRA T-45C Air Combat Maneuvering, P-1222, on
navyflightmanuals.tpub.com). The manual gives no distance for a fight beyond visual range: BRACKET_* are judgment calls, the distances flown in
WINGTACTICS (points passed within 0.2 nm, back in formation about 3 minutes after the second one).

Pure text functions, no pydcs."""
from __future__ import annotations

MENU_TITLE = "Wingmen"
OPTION_MISSILE_ATTACK = 18          # AI.Option.Air.id.MISSILE_ATTACK (DCS's MissionEditor/modules/me_action_db.lua)
MAX_RANGE = 0
NO_ESCAPE = 1
DCS_DEFAULT = 3                     # TARGET_THREAT_EST: the Mission Editor's default, "by the target's threat"
BRACKET_SIDE_NM = 8                 # how far out to the side (judgment call, flown 2026-12-10)
BRACKET_AHEAD_NM = (10, 25)         # the two points, ahead of where you are at the call (the same)
BRACKET_FASTER_MS = 41              # his speed over yours: 80 kt, as flown (500 kt against 420), so he pulls ahead while he moves out
BRACKET_SLOWEST_MS = 180            # never ordered slower than this (350 kt true: judgment call, well above a loaded jet's slow end at 25,000 ft)
BRACKET_ENGAGE_NM = 30              # he attacks aircraft inside this distance while he is out there (flown 2026-12-10: first shot at 24 nm, back home after the kill)
WING_GAP_M = 900                    # two wingmen on one bracket: each next one this much farther out (about half a mile)
MENU_CHECK_S = 5                    # seconds between looks for your flight, until the menu can be made

_SCRIPT = """-- SQE WINGCALLS: F10 > Other > Wingmen, when your AI wingmen shoot (WINGRANGE) and the bracket (WINGBRACKET)
do
  local group_id = __GROUP_ID__
  local lead_name = __LEAD__
  local wing_names = { __WING__ }
  local function tell(text)
    pcall(function() trigger.action.outTextForGroup(group_id, text, 8) end)
  end
  -- each wingman's own controller gets the option (never the lead: that is you). Returns how many took it.
  local function set_range(value)
    local done = 0
    for _, name in ipairs(wing_names) do
      local unit = Unit.getByName(name)
      if unit ~= nil and unit:isExist() then
        local ok = pcall(function() unit:getController():setOption(__OPTION__, value) end)
        if ok then done = done + 1 end
      end
    end
    return done
  end
  local function order(value, text)
    if set_range(value) > 0 then tell(text) else tell("You have no wingmen left.") end
  end
  local calls = {
    early = function() order(__EARLY__, "Wingmen: shooting early, at maximum range.") end,
    late = function() order(__LATE__, "Wingmen: holding the shot until the bandit can't get away.") end,
    normal = function() order(__NORMAL__, "Wingmen: back to the normal shooting range.") end,
  }
  -- for companion apps and tests: SQE_WINGMEN_SHOOT("early"), ("late") or ("normal")
  function SQE_WINGMEN_SHOOT(word)
    if calls[word] ~= nil then calls[word]() end
  end
__MOVES__  local function make_menu(_, now)
    if Unit.getByName(lead_name) == nil then return now + __CHECK_S__ end
    local menu = missionCommands.addSubMenuForGroup(group_id, "__MENU_TITLE__")
    missionCommands.addCommandForGroup(group_id, "Shoot Early", menu, calls.early)
    missionCommands.addCommandForGroup(group_id, "Shoot Late", menu, calls.late)
    missionCommands.addCommandForGroup(group_id, "Shoot Normal", menu, calls.normal)
__MOVE_ITEMS__    return nil
  end
  timer.scheduleFunction(make_menu, nil, timer.getTime() + 1)
end
"""

# Bracket and rejoin: a text of their own, left out when your flight attacks the ground (WINGMOVESAIR)
_MOVES = """  -- WINGBRACKET ---------------------------------------------------------------------------------------------------------------------------------
  local out_there = {}                 -- wingman name -> true while he flies a bracket we ordered
  local function point(x, z, height, speed)
    return { type = "Turning Point", action = "Turning Point", x = x, y = z, alt = height, alt_type = "BARO", speed = speed, speed_locked = true,
      ETA = 0, ETA_locked = false }
  end
  -- true when he was on a bracket of ours
  local function call_back(name, unit)
    if not out_there[name] then return false end
    pcall(function() unit:getController():resetTask() end)
    out_there[name] = nil
    return true
  end
  -- side: 1 = right of your nose, -1 = left. The points are laid from where you are and where you are going now.
  local function bracket(side, word)
    local lead = Unit.getByName(lead_name)
    if lead == nil or not lead:inAir() then return end
    local p = lead:getPoint()
    local v = lead:getVelocity()
    local ground_speed = math.sqrt(v.x * v.x + v.z * v.z)
    if ground_speed < 50 then return end
    local ahead_x, ahead_z = v.x / ground_speed, v.z / ground_speed        -- x is north, z is east
    local side_x, side_z = -ahead_z * side, ahead_x * side
    local speed = math.max(ground_speed + __FASTER__, __SLOWEST__)
    local flying = {}
    for _, name in ipairs(wing_names) do
      local unit = Unit.getByName(name)
      if unit ~= nil and unit:isExist() and unit:inAir() then flying[#flying + 1] = { name = name, unit = unit } end
    end
    -- two or more wingmen: the first stays on your wing, the others go out
    local first = 1
    if #flying > 1 then first = 2 end
    local sent = 0
    for index, wingman in ipairs(flying) do
      local name, unit = wingman.name, wingman.unit
      if index < first then
        call_back(name, unit)
      else
        local out = __SIDE_M__ + sent * __GAP_M__
        local points = {}
        for _, ahead in ipairs({ __AHEAD_M__ }) do
          points[#points + 1] = point(p.x + ahead_x * ahead + side_x * out, p.z + ahead_z * ahead + side_z * out, p.y, speed)
        end
        -- on the way he attacks the aircraft he meets
        points[1].task = { id = "ComboTask", params = { tasks = { { id = "EngageTargets", number = 1, auto = false, enabled = true,
          params = { targetTypes = { "Air" }, maxDist = __ENGAGE_M__, maxDistEnabled = true, priority = 0 } } } } }
        -- setTask, not pushTask: a new bracket must replace the old one (pushed on top, he flew back to the old points afterwards, rig 2026-12-10)
        local ok = pcall(function()
          unit:getController():setTask({ id = "Mission", params = { airborne = true, route = { points = points } } })
        end)
        if ok then
          sent = sent + 1
          out_there[name] = true
        end
      end
    end
    if sent > 0 then tell("Wingmen: bracketing " .. word .. ".") else tell("You have no wingmen left.") end
  end
  -- returns how many were called back. Silent when nobody was out: a companion app sends this with every rejoin order
  local function rejoin()
    local called = 0
    for _, name in ipairs(wing_names) do
      local unit = Unit.getByName(name)
      if unit ~= nil and unit:isExist() and call_back(name, unit) then called = called + 1 end
    end
    if called > 0 then tell("Wingmen: coming back to you.") end
    return called
  end
  -- the menu always answers, or the pick looks broken
  local function menu_rejoin()
    if rejoin() == 0 then tell("Wingmen: nobody is out on a bracket.") end
  end
  local moves = {
    left = function() bracket(-1, "left") end,
    right = function() bracket(1, "right") end,
    rejoin = rejoin,
  }
  -- for companion apps and tests: SQE_WINGMEN_MOVE("left"), ("right") or ("rejoin")
  function SQE_WINGMEN_MOVE(word)
    if moves[word] ~= nil then moves[word]() end
  end
"""

_MOVE_ITEMS = """    missionCommands.addCommandForGroup(group_id, "Bracket Left", menu, moves.left)
    missionCommands.addCommandForGroup(group_id, "Bracket Right", menu, moves.right)
    missionCommands.addCommandForGroup(group_id, "Rejoin", menu, menu_rejoin)
"""


def _lua_text(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def mission_script(group_id: int, lead_name: str, wing_names: list, normal: int = DCS_DEFAULT, moves: bool = True) -> str:
    """The script of one player flight. `normal`: the setting the mission gave the flight (DCS's own default when it gave none).
    `moves`: with the bracket and rejoin calls. Without them SQE_WINGMEN_MOVE does not exist in the mission."""
    wing = []
    for name in wing_names:
        wing.append(_lua_text(name))
    ahead = []
    for distance_nm in BRACKET_AHEAD_NM:
        ahead.append(str(int(distance_nm * 1852)))
    values = {"__GROUP_ID__": str(int(group_id)), "__LEAD__": _lua_text(lead_name), "__WING__": ", ".join(wing), "__OPTION__": str(OPTION_MISSILE_ATTACK),
              "__EARLY__": str(MAX_RANGE), "__LATE__": str(NO_ESCAPE), "__NORMAL__": str(int(normal)), "__CHECK_S__": str(MENU_CHECK_S),
              "__MENU_TITLE__": MENU_TITLE, "__SIDE_M__": str(BRACKET_SIDE_NM * 1852), "__AHEAD_M__": ", ".join(ahead),
              "__FASTER__": str(BRACKET_FASTER_MS), "__SLOWEST__": str(BRACKET_SLOWEST_MS), "__GAP_M__": str(WING_GAP_M),
              "__ENGAGE_M__": str(BRACKET_ENGAGE_NM * 1852)}
    move_calls = ""
    move_items = ""
    if moves:
        move_calls = _MOVES
        move_items = _MOVE_ITEMS
    script = _SCRIPT.replace("__MOVES__", move_calls).replace("__MOVE_ITEMS__", move_items)
    for mark, value in values.items():
        script = script.replace(mark, value)
    return script
