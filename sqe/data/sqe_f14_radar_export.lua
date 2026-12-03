-- SQE F-14 RIO Radar export script (S219, experimental). Installed by SQE: Settings > DCS Integration. One line at the end of Export.lua loads it.
-- The mission writes "SQERAD <count> <time> <command>:<value> ..." into Logs\SQE_radar.req (in your Saved Games\DCS folder in single player, DCS_Server for your own server).
-- This script sends those set commands to the F-14 (Jester's lock order 10024 and break lock 10025), watches the radar mode on the TID and answers in Logs\SQE_radar.res:
-- "SQERES <count> locked", "SQERES <count> lost", or "SQERES <count> blind" when the display cannot be read. It acts only in an F-14 and only when the mission asks.
-- What it did is logged in Logs\SQE_rio_radar.log.

local lfs = require("lfs")

local COMMAND_DEVICE = 1          -- the F-14's proxy device (its devices.lua: the device set commands go to)
local LOCK_ORDER = 10024
local LAST_INDICATION = 40
local POLL_S = 0.2
local ORDER_GAP_S = 0.3
local WATCH_S = 7                 -- how long a lock order is watched for a lock (the mission gives up after 6)
local LOST_AFTER = 5              -- this many looks without single-target track = the lock is gone (1 s)

local state = {}
local previous_start = LuaExportStart
local previous_stop = LuaExportStop
local previous_after_frame = LuaExportAfterNextFrame

local function reset()
  state = { next_poll = 0, seen = {}, queue = {}, next_send = 0, watch = nil, page = nil, log_started = false, bombs_ready = false, oper_since = nil }
end


local function log(text)
  local mode = "a"
  if not state.log_started then mode = "w" end
  local file = io.open(lfs.writedir() .. [[Logs\SQE_rio_radar.log]], mode)
  if not file then return end
  state.log_started = true
  file:write(string.format("%.1f %s\n", LoGetModelTime() or 0, text))
  file:close()
end

-- "C:\Users\You\Saved Games\DCS\" -> "C:\Users\You\Saved Games\"
local function parent_folder(path)
  return (string.gsub(path, "[^\\/]+[\\/]*$", ""))
end

local function request_paths()
  local own = lfs.writedir()
  -- S242: the Setup Bombs calls come in their own file (SQE_bombs.req)
  return { own .. [[Logs\SQE_radar.req]], parent_folder(own) .. [[DCS_Server\Logs\SQE_radar.req]], own .. [[Logs\SQE_bombs.req]], parent_folder(own) .. [[DCS_Server\Logs\SQE_bombs.req]] }
end

-- S242: the set commands a Setup Bombs request may carry (stations, wheel, attack and delivery mode, LANTIRN zone track and zoom, JDAM waypoint select and transfer)
local BOMB_ORDERS = { [10013] = true, [10014] = true, [10026] = true, [10027] = true, [10028] = true, [10029] = true, [10035] = true, [10037] = true, [10039] = true }
-- ...and the cockpit switches it may turn, as Jester's wheel does (written "device/command:value"): the RIO Elec Fuse (3152) and Mech Fuse (3155) on the weapons device (55)
local BOMB_SWITCHES = { [55] = { [3152] = true, [3155] = true }, [7] = { [3510] = true, [3511] = true } }
-- S242e: the LANTIRN stick's QWP- / QWP+ (device 7, commands 3510 / 3511) point the pod at a LANTIRN waypoint; a press waits until the pod is operational
-- (OPER light on for POD_SETTLE_S: a pod still starting up ignores it). "W:<seconds>" in a request makes the next order wait that long (the pod's slew).
local LANTIRN_DEVICE = 7
local POD_SETTLE_S = 5            -- judgment call (not measured): the OPER light has been on this long
local POD_WAIT_LIMIT_S = 900      -- a press still waiting after 15 min (pod never operational) is dropped

-- S242 (XO 2026-11-28): the Setup Bombs menu waits for the LANTIRN to be on. The cockpit arguments read (Heatblur Cockpit/draw_args.lua): the LANTIRN power
-- knob 667 (three positions 0, 0.5, 1) and its OPER light 673. Which knob position is "on" is a flight-check question: the top position or the OPER light counts.
local LANTIRN_POWER, LANTIRN_OPER = 667, 673

local function argument(number)
  local ok, value = pcall(function() return GetDevice(0):get_argument_value(number) end)
  if ok and type(value) == "number" then return value end
  return nil
end

local function ready_paths()
  local own = lfs.writedir()
  return { own .. [[Logs\SQE_bombs.res]], parent_folder(own) .. [[DCS_Server\Logs\SQE_bombs.res]] }
end

-- XO 2026-11-28 "How about just waiting for the lantirn to be on? No more waypoint and my button tests?": the LANTIRN on is the only condition; tell the mission once
local function watch_bombs(now)
  if state.bombs_ready then return end
  local power = argument(LANTIRN_POWER)
  local oper = argument(LANTIRN_OPER)
  if (power and power > 0.75) or (oper and oper > 0.5) then
    state.bombs_ready = true
    log(string.format("LANTIRN on (power %s, OPER light %s): Setup Bombs ready", tostring(power), tostring(oper)))
    for _, path in ipairs(ready_paths()) do
      local file = io.open(path, "w")
      if file then
        file:write(string.format("SQEBOMBREADY %d", math.floor(now)))
        file:close()
      end
    end
  end
end

local function read_text(path)
  local file = io.open(path, "r")
  if not file then return "" end
  local text = file:read("*a") or ""
  file:close()
  return text
end

local function answer(path, count, word)
  local file = io.open((string.gsub(path, "%.req$", ".res")), "w")
  if file then
    file:write(string.format("SQERES %d %s", count, word))
    file:close()
  end
  log("reported " .. count .. " " .. word)
end

-- "locked" (a single-target track mode is on the display), "search" (a search mode is), or nil when no radar mode can be read
local function radar_mode()
  local function look(number)
    local ok, text = pcall(list_indication, number)
    if not ok or type(text) ~= "string" then return nil end
    if string.find(text, "PDSTT", 1, true) or string.find(text, "PSTT", 1, true) then return "locked" end
    if string.find(text, "TWSA ", 1, true) or string.find(text, "TWSM ", 1, true) or string.find(text, "RWS ", 1, true) or string.find(text, "PDSRCH", 1, true) or string.find(text, "PSRCH", 1, true) then return "search" end
    return nil
  end
  if state.page then
    local mode = look(state.page)
    if mode then return mode end
  end
  for number = 0, LAST_INDICATION do
    local mode = look(number)
    if mode then
      state.page = number
      return mode
    end
  end
  return nil
end

-- S242e: the pod is operational when its OPER light has been on for POD_SETTLE_S
local function pod_operational(now)
  local oper = argument(LANTIRN_OPER)
  if oper and oper > 0.5 then
    if not state.oper_since then state.oper_since = now end
    return now - state.oper_since >= POD_SETTLE_S
  end
  state.oper_since = nil
  return false
end

local function send_next(now)
  local order = state.queue[1]
  if not order or now < state.next_send then return end
  if order.wait then
    table.remove(state.queue, 1)
    state.next_send = now + order.wait
    log(string.format("waiting %.1f s", order.wait))
    return
  end
  if order.device == LANTIRN_DEVICE and not pod_operational(now) then
    if not order.held_since then
      order.held_since = now
      log("LANTIRN press held until the pod is operational")
    end
    if now - order.held_since > POD_WAIT_LIMIT_S then
      log("pod never operational: the LANTIRN orders are dropped")
      state.queue = {}
    end
    return
  end
  table.remove(state.queue, 1)
  local device = order.device or COMMAND_DEVICE
  local ok, problem = pcall(function() GetDevice(device):performClickableAction(order.command, order.value) end)
  if ok then
    log(string.format("sent %d/%d %.2f", device, order.command, order.value))
  else
    log("send failed: " .. tostring(problem))
  end
  state.next_send = now + ORDER_GAP_S
  -- watch for the lock from the moment the order is in the jet
  if order.watch then
    state.watch = { path = order.path, count = order.count, started = now, locked = false, seen_mode = false, misses = 0 }
  end
end

-- What a file holds when we first look is old (an earlier flight): only a change after that is a request.
local function poll(now)
  for _, path in ipairs(request_paths()) do
    local text = read_text(path)
    if state.seen[path] == nil then
      state.seen[path] = text
    elseif state.seen[path] ~= text then
      state.seen[path] = text
      local bomb_count = tonumber(string.match(text, "^SQEBOMB (%d+) "))
      if bomb_count then
        log("bombs request: " .. text)
        state.queue = {}
        for word in string.gmatch(text, "%S+") do
          local device, switch, switch_value = string.match(word, "^(%d+)/(%d+):(%-?[%d%.]+)$")
          local command, value = string.match(word, "^(%d+):(%-?[%d%.]+)$")
          local wait_s = string.match(word, "^W:([%d%.]+)$")
          if wait_s then
            state.queue[#state.queue + 1] = { wait = math.min(tonumber(wait_s) or 0, 30), path = path, count = bomb_count }
          elseif device then
            local allowed = BOMB_SWITCHES[tonumber(device)]
            if allowed and allowed[tonumber(switch)] then
              state.queue[#state.queue + 1] = { device = tonumber(device), command = tonumber(switch), value = tonumber(switch_value), watch = false, path = path, count = bomb_count }
            end
          elseif command and BOMB_ORDERS[tonumber(command)] then
            state.queue[#state.queue + 1] = { command = tonumber(command), value = tonumber(value), watch = false, path = path, count = bomb_count }
          end
        end
      end
      local count = tonumber(string.match(text, "^SQERAD (%d+) "))
      if count then
        log("request: " .. text)
        state.queue, state.watch = {}, nil
        for command, value in string.gmatch(text, "(%d+):(%-?[%d%.]+)") do
          local number = tonumber(command)
          if number == LOCK_ORDER or number == 10025 then
            local amount = tonumber(value)
            state.queue[#state.queue + 1] = { command = number, value = amount, watch = number == LOCK_ORDER and amount > 0, path = path, count = count }
          end
        end
      end
    end
  end
end

local function watch(now)
  local current = state.watch
  if not current then return end
  local mode = radar_mode()
  if mode then current.seen_mode = true end
  if not current.locked then
    if mode == "locked" then
      current.locked = true
      answer(current.path, current.count, "locked")
    elseif now - current.started > WATCH_S then
      state.watch = nil
    elseif not current.seen_mode and now - current.started > 2 then
      state.watch = nil
      answer(current.path, current.count, "blind")
    end
  else
    if mode == "locked" then
      current.misses = 0
    else
      current.misses = current.misses + 1
      if current.misses >= LOST_AFTER then
        state.watch = nil
        answer(current.path, current.count, "lost")
      end
    end
  end
end

local function tick()
  local now = LoGetModelTime()
  if not now then return end
  local me = LoGetSelfData()
  if not me or string.sub(tostring(me.Name), 1, 4) ~= "F-14" then return end
  watch_bombs(now)
  send_next(now)
  if now < state.next_poll then return end
  state.next_poll = now + POLL_S
  poll(now)
  watch(now)
end

reset()

function LuaExportStart()
  if previous_start then pcall(previous_start) end
  reset()
end

function LuaExportStop()
  reset()
  if previous_stop then pcall(previous_stop) end
end

function LuaExportAfterNextFrame()
  if previous_after_frame then pcall(previous_after_frame) end
  local ok, problem = pcall(tick)
  if not ok then pcall(log, "error " .. tostring(problem)) end
end
