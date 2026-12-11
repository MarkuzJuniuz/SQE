"""WINGRANGE: when your AI wingmen shoot their radar missiles, picked in flight from F10 > Other > Wingmen.

DCS decides how far out an AI fighter fires by one option (missile attack range). A mission script sets it on each wingman's own controller: flown in
XO's client 2026-12-10 (WINGTACTICS, DCS 2.9.32, F/A-18C, a MiG-29S nose-on at 25,000 ft): first AIM-120C at 28.4 nm on the maximum range, 18.5 nm
with no option, 8.5 nm on the no-escape zone; a wingman in the player's own flight obeys like any other.

Pure text functions, no pydcs."""
from __future__ import annotations

MENU_TITLE = "Wingmen"
OPTION_MISSILE_ATTACK = 18          # AI.Option.Air.id.MISSILE_ATTACK (DCS's MissionEditor/modules/me_action_db.lua)
MAX_RANGE = 0
NO_ESCAPE = 1
DCS_DEFAULT = 3                     # TARGET_THREAT_EST: the Mission Editor's default, "by the target's threat"
MENU_CHECK_S = 5                    # seconds between looks for your flight, until the menu can be made

_SCRIPT = """-- SQE WINGRANGE: F10 > Other > Wingmen, when your AI wingmen shoot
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
  local function make_menu(_, now)
    if Unit.getByName(lead_name) == nil then return now + __CHECK_S__ end
    local menu = missionCommands.addSubMenuForGroup(group_id, "__MENU_TITLE__")
    missionCommands.addCommandForGroup(group_id, "Shoot Early", menu, calls.early)
    missionCommands.addCommandForGroup(group_id, "Shoot Late", menu, calls.late)
    missionCommands.addCommandForGroup(group_id, "Shoot Normal", menu, calls.normal)
    return nil
  end
  timer.scheduleFunction(make_menu, nil, timer.getTime() + 1)
end
"""


def _lua_text(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def mission_script(group_id: int, lead_name: str, wing_names: list, normal: int = DCS_DEFAULT) -> str:
    """The script of one player flight. `normal`: the setting the mission gave the flight (DCS's own default when it gave none)."""
    wing = []
    for name in wing_names:
        wing.append(_lua_text(name))
    values = {"__GROUP_ID__": str(int(group_id)), "__LEAD__": _lua_text(lead_name), "__WING__": ", ".join(wing), "__OPTION__": str(OPTION_MISSILE_ATTACK),
              "__EARLY__": str(MAX_RANGE), "__LATE__": str(NO_ESCAPE), "__NORMAL__": str(int(normal)), "__CHECK_S__": str(MENU_CHECK_S),
              "__MENU_TITLE__": MENU_TITLE}
    script = _SCRIPT
    for mark, value in values.items():
        script = script.replace(mark, value)
    return script
