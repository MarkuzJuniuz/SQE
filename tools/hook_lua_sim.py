"""tools/hook_lua_sim.py (v0.41.217): runs the mission hook (sqe/debrief.py lua_hook) under lupa with a stubbed DCS API and fires fake blue events (hit, eject, dead, crash)
at it. Catches what `load()` cannot: a local declared further down the file than the event handler that reads it ("attempt to index global 'DMGL'", XO's 2026-10-30
script error), and any undefined global the hook reads. Needs `pip install lupa`; the smoke check skips without it.

    run(lua_source) -> "ok | undefined globals read: <none> | said: <the radio lines the stub saw>"  or  "COMPILE: / RUN: / EVENT ERRORS: <message>"
"""
DRIVER = r'''
local src, ALLOWED = ...
local reads, said_ = {}, {}
local stub; stub = setmetatable({}, {__index = function(t,k) return stub end, __call = function() return stub end})
local ev, n = {}, 0
setmetatable(ev, {__index = function(t,k) n = n + 1; rawset(t,k,n); return n end})
local handler
local unit = function(name, life) return setmetatable({getName = function() return name end, isExist = function() return true end, inAir = function() return true end,
   getCoalition = function() return 2 end, getPoint = function() return {x=0,y=0,z=0} end, getGroup = function() return {getName=function() return "g" end, getID=function() return 1 end} end,
   getTypeName = function() return "FA-18C_hornet" end, hasAttribute = function() return false end, getLife = function() return life or 1 end, getLife0 = function() return 1 end, getDesc = function() return {} end}, {__index = function() return function() return nil end end}) end
local env = {}
local base = {env=true, world=true, timer=true, trigger=true, coalition=true, Group=true, Unit=true, Object=true, lfs=true, io=true, os=true, math=true, string=true, table=true,
  pcall=true, ipairs=true, pairs=true, tostring=true, tonumber=true, next=true, type=true, select=true, land=true, missionCommands=true, StaticObject=true, Airbase=true,
  SceneryObject=true, net=true, atmosphere=true, require=true, error=true, assert=true, setmetatable=true, getmetatable=true, unpack=true, print=true, rawset=true, rawget=true, xpcall=true, loadstring=true, load=true, _G=true, AI=true, Weapon=true, country=true, radio=true, a_do_script=true}
setmetatable(env, {__index = function(t,k) if not base[k] then reads[k] = true end; return nil end})
env._G = env
env.math, env.string, env.table, env.pcall, env.ipairs, env.pairs, env.tostring, env.tonumber, env.next, env.type, env.select = math, string, table, pcall, ipairs, pairs, tostring, tonumber, next, type, select
env.setmetatable, env.getmetatable, env.error, env.assert, env.rawset, env.rawget, env.unpack = setmetatable, getmetatable, error, assert, rawset, rawget, unpack or table.unpack
env.os = {time = function() return 0 end, date = function() return "" end, clock = function() return 0 end}
env.io = {open = function() return nil end}
env.lfs = setmetatable({writedir = function() return "C:\\tmp\\" end}, {__index = function() return function() return nil end end})
env.env = {info = function() end, warning = function() end, error = function() end}
env.timer = {getTime = function() return 100 end, getAbsTime = function() return 100 end, scheduleFunction = function() return 1 end}
env.trigger = {action = setmetatable({}, {__index = function() return function(...) local a = {...}; for _, v in ipairs(a) do if type(v) == "string" and v ~= "" then said_[#said_+1] = v end end end end}), misc = {getUserFlag = function() return 1 end, setUserFlag = function() end}}
env.world = {event = ev, addEventHandler = function(h) handler = h end}
env.coalition = {side = {RED = 1, BLUE = 2}, getGroups = function() return {} end}
env.Group = {Category = {AIRPLANE = 0}, getByName = function() return {getID = function() return 1 end, getUnits = function() return {} end, getUnit = function() return unit("Viper 1-1") end} end}
env.Unit = {getByName = function(n) return unit(n) end}
env.Object = {Category = {UNIT = 1, STATIC = 3}}
env.StaticObject = {getByName = function() return nil end}
env.missionCommands = {addCommandForGroup = function() end}
env.land = {getHeight = function() return 0 end}
env.net = {}
local fn, err = load(src, "hook", "t", env)
if not fn then return "COMPILE: " .. tostring(err) end
local ok, e1 = pcall(fn)
if not ok then return "RUN: " .. tostring(e1) end
local errs = {}
local lastdump                                      -- v0.41.334: the stub file keeps the last state-file text the hook wrote, so the limped list can be read back
env.io = {open = function() return {write = function(_, s) lastdump = s end, close = function() end} end}
local function fire(t) local ok2, e2 = pcall(function() handler:onEvent(t) end); if not ok2 then errs[#errs+1] = tostring(e2) end end
local ids = {hit = ev.S_EVENT_HIT, dead = ev.S_EVENT_DEAD, ej = ev.S_EVENT_EJECTION, crash = ev.S_EVENT_CRASH, shot = ev.S_EVENT_SHOT, kill = ev.S_EVENT_KILL, land = ev.S_EVENT_LAND, take = ev.S_EVENT_TAKEOFF}
for _, who in ipairs({"Viper 1-2", "Magic 1-1"}) do
  fire({id = ids.hit, initiator = unit("Mig 1"), target = unit(who), weapon = nil})
  fire({id = ids.ej, initiator = unit(who)})
  fire({id = ids.dead, initiator = unit(who)})
  fire({id = ids.crash, initiator = unit(who)})
end
-- v0.41.334: a hurt jet (half its hit points) and a healthy one land: only the hurt one may be in the state file's "limped" object
fire({id = ids.land, initiator = unit("Viper 1-3", 0.5), place = {getName = function() return "Kutaisi" end}})
fire({id = ids.land, initiator = unit("Viper 1-4"), place = {getName = function() return "Kutaisi" end}})
local missing = {}
for k in pairs(reads) do missing[#missing+1] = k end
table.sort(missing)
return (#errs > 0 and ("EVENT ERRORS: " .. table.concat(errs, " | ")) or "ok") .. " | undefined globals read: " .. table.concat(missing, ",") .. " | said: " .. table.concat(said_, " ## ")
  .. " | limped: " .. tostring(lastdump and lastdump:match('"limped":(%b{})'))
'''


def run(src: str) -> str:
    import lupa
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    return rt.eval("function(d) return load(d) end")(DRIVER)(src, None)


SANITIZED_TAIL = r"""
-- the same stub DCS, but MissionScripting.lua is not patched: io and lfs are nil, so the hook returns early
env.io = nil
env.lfs = nil
local fn, err = load(src, "hook", "t", env)
if not fn then return "COMPILE: " .. tostring(err) end
local ok, e1 = pcall(fn)
if not ok then return "RUN: " .. tostring(e1) end
return "SQE_PASSED=" .. type(env.SQE_PASSED) .. " SQE_RECOVER=" .. type(env.SQE_RECOVER)
"""


def run_sanitized(src: str) -> str:
    """Runs the hook with io and lfs missing (an unpatched MissionScripting.lua): -> "SQE_PASSED=function SQE_RECOVER=function" when the stubs that waypoint
    scripts call exist, or "COMPILE: / RUN: <message>"."""
    import lupa
    driver = DRIVER.split("local fn, err = load(src")[0] + SANITIZED_TAIL
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    return rt.eval("function(d) return load(d) end")(driver)(src, None)


# v0.41.223: replay for the package scrub. Same stub DCS, but timer.getTime() is `now`, scheduleFunction records the function, Group.getByName gives a controller that
# records resetTask / SwitchWaypoint, and `eject` units get an ejection event. Then the LAST function the hook scheduled while loading (the scrub trigger) is run once.
SCRUB_TAIL = r"""
local sched, cmds = {}, {}
env.timer = {getTime = function() return NOW end, getAbsTime = function() return NOW end, scheduleFunction = function(f, a, t) sched[#sched+1] = {f = f, a = a, t = t}; return #sched end}
env.Group.getByName = function(name)
  return {getID = function() return 1 end, getUnits = function() return {} end, getUnit = function() return unit(name .. "-1") end,
          getController = function() return {resetTask = function() cmds[#cmds+1] = name .. ":reset" end,
                                             setCommand = function(_, c) cmds[#cmds+1] = name .. ":" .. c.id .. ":" .. tostring(c.params.goToWaypointIndex) end} end}
end
local fn, err = load(src, "hook", "t", env)
if not fn then return "COMPILE: " .. tostring(err) end
local ok, e1 = pcall(fn)
if not ok then return "RUN: " .. tostring(e1) end
for _, who in ipairs(EJECT) do handler:onEvent({id = ev.S_EVENT_EJECTION, initiator = unit(who)}) end
local last = sched[#sched]
local okf, ef = pcall(last.f, last.a, last.t)
if not okf then return "TRIGGER ERROR: " .. tostring(ef) end
table.sort(cmds)
return table.concat(cmds, "|") .. " ## " .. table.concat(said_, " ## ")
"""


def run_scrub(src: str, eject: list, now: float = 100.0) -> str:
    """-> "<sorted commands the hook issued> ## <radio lines>": group:reset, group:SwitchWaypoint:<index>."""
    import lupa
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    head = DRIVER[:DRIVER.index("local fn, err = load(src")]
    driver = head.replace("local src, ALLOWED = ...", "local src, ALLOWED, EJECT, NOW = ...") + SCRUB_TAIL
    return rt.eval("function(d) return load(d) end")(driver)(src, None, rt.table_from(eject), now)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from sqe import debrief as db
    print(run(db.lua_hook("c", 1, "p", [], "Viper 1-1", "Viper 1", flights={"Viper 1-2": "VIPER 1-2"}, tune_flags=[9101], tune_mhz=262.5, awacs_unit="Magic 1-1",
                          dmg={"Viper 1-2": "VIPER 1-2", "Magic 1-1": "*MAGIC"}, dmg_on=True, awacs="Magic")))


# S130b: landings. Same stub DCS; each case is (unit name, place name, the place's getCoalition answer or -9 for "the call raises an error"). The hook's state-file text is read back:
# the "landings" object says, per unit, the place and the coalition number (c) it stored.
LANDING_TAIL = r"""
local fn, err = load(src, "hook", "t", env)
if not fn then return "COMPILE: " .. tostring(err) end
local ok, e1 = pcall(fn)
if not ok then return "RUN: " .. tostring(e1) end
local lastdump
env.io = {open = function() return {write = function(_, s) lastdump = s end, close = function() end} end}
local errs = {}
for _, c in ipairs(CASES) do
  local place = {getName = function() return c[2] end}
  if c[3] ~= -9 and c[3] ~= -8 then place.getCoalition = function() return c[3] end end
  if c[3] == -9 then place.getCoalition = function() error("no coalition") end end
  local okf, ef = pcall(function() handler:onEvent({id = ev.S_EVENT_LAND, initiator = unit(c[1]), place = place}) end)
  if not okf then errs[#errs+1] = tostring(ef) end
end
return (#errs > 0 and table.concat(errs, " | ") or "ok") .. " | " .. tostring(lastdump and lastdump:match('"landings":(%b{})'))
"""


def run_landings(src: str, cases: list) -> str:
    """cases: [(unit, place, coalition)]; coalition -9 = getCoalition raises, -8 = the place has no getCoalition. -> "ok | {"unit":{"t":..,"p":"..","c":N}, ...}"."""
    import lupa
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    head = DRIVER[:DRIVER.index("local fn, err = load(src")]
    driver = head.replace("local src, ALLOWED = ...", "local src, ALLOWED, CASES = ...") + LANDING_TAIL
    table = rt.table_from([rt.table_from(list(c)) for c in cases])
    return rt.eval("function(d) return load(d) end")(driver)(src, None, table)
