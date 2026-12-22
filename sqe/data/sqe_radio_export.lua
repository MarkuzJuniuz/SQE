-- SQE COMM2 to the tower (TOWERCH2, XO 2026-12-09): on a ramp or deck start your COMM2 starts on CH2 (the tower, or carrier control on the boat) instead of CH1 (your flight).
--
-- WHAT IT DOES: the mission writes one line into Logs\SQE_radio.req (in your Saved Games\DCS folder in single player, in the sibling DCS_Server folder when the sortie runs on
-- the DCS dedicated server on this PC):
--     SQERADIO|<aircraft type>|<flight frequency in Hz>|<tower frequency in Hz>
-- This script waits until your COMM2 radio has power, then turns it to CH2 ONCE: only if the radio is still on the flight frequency (CH1), so a channel you picked yourself
-- is never changed, and a request left over from another mission (other frequencies) does nothing. It never turns the knob again. Then it deletes the request.
-- What it did is logged in Logs\SQE_radio.log (started afresh each flight). It changes nothing in any other aircraft and nothing on a runway or catapult start (no request).
--
-- JETS (knobs from the game's cockpit files, 2026-12-09):
--   F/A-18C:      the UFC's COMM 2 channel knob, one click clockwise.
--   F-14B, B(U):  the ARC-182 V/UHF channel knob in the back seat, one step up (the "CHAN SEL Inc" key).
--   F-16C:        the ICP: COM2, 2, ENTR (preset 2 on the VHF page), then RTN; only while the DED shows its main (CNI) page, so a page you are typing on is never touched.
--   A-10C II:     the ARC-210 (A10COMM2): it always starts in MAN on 133.000, not on CH1, so once its master switch is on: the secondary switch from MAN to PRST (CH1,
--                 the flight), then the channel knob one step up (CH2). It is touched only while it is still on that untouched 133.000 (or on CH1).
--                 On a runway start (A10PRST-RUNWAY) the request asks for CH1 (both frequencies the same): only the switch to PRST, no channel step.
--
-- VIPERPRESET (XO 2026-12-16): today's missions ask for CH1 only (both frequencies the same), with engines running. The F-16C then starts with the right numbers dialled
-- by hand (the DED shows 251.50, not 1), so both radios are put on preset 1 with the ICP: COM1, 1, ENTR, RTN, then COM2, 1, ENTR, RTN. The request's third number is
-- COMM1's CH1. A radio that already shows a preset, or stands on another frequency, is left as it is.
--
-- HOW TO INSTALL: SQE does it for you (Settings > DCS integration > COMM2 Tower Channel). By hand: copy THIS file to Saved Games\DCS\Scripts\sqe_radio_export.lua and add
-- at the END of Saved Games\DCS\Scripts\Export.lua (create it if it does not exist; this file chains the previous export functions instead of replacing them):
--   --[[SQE RADIO EXPORT]]dofile(lfs.writedir() .. [[Scripts\sqe_radio_export.lua]])
-- Remove the line (and the file) to uninstall.

local lfs = require("lfs")

-- per aircraft type: the radio that is COMM2 (its frequency is read) and the presses that take it from CH1 to CH2
-- a press: device, command, value, and the value that lets go of it afterwards (nil for a knob that only turns)
-- page: words that must all be on one cockpit display before anything is pressed (nil: no check)
-- power_arg: a cockpit argument that must be on (>= 0.05) before the radio counts as powered (the A-10C's ARC-210 answers a frequency even when it is off)
-- start_hz: the frequency the radio starts on when nobody has touched it, if that is not CH1 (it counts as untouched, like CH1)
-- settle: seconds to wait after power instead of POWER_SETTLE_S; wait (on a press): seconds before the next press instead of PRESS_GAP_S
-- ch1_presses: when the request asks for CH1 (its two frequencies are the same), only this many of the presses are made (a jet without it: nothing to do)
local JETS = {
  ["FA-18C_hornet"] = { radio = 39, presses = { { device = 25, command = 3034, value = 1.0 } } },                  -- UHF2 (COMM 2); UFC Comm2Ch, clockwise
  ["F-14B"] = { radio = 4, presses = { { device = 4, command = 3416, value = 1.0, release = 0.0 } } },            -- ARC-182; RADIO_VHF_CHAN_STEP_RIO, up
  ["F-14BU"] = { radio = 4, presses = { { device = 4, command = 3416, value = 1.0, release = 0.0 } } },
  ["F-16C_50"] = { radio = 38, page = { "DED CNI", "Selected VHF Frequency" }, presses = {                                                                          -- VHF ARC-222; ICP buttons
    { device = 17, command = 3013, value = 1.0, release = 0.0 },     -- COM2
    { device = 17, command = 3004, value = 1.0, release = 0.0 },     -- 2
    { device = 17, command = 3016, value = 1.0, release = 0.0 },     -- ENTR
    { device = 17, command = 3032, value = -1.0, release = 0.0 },    -- RTN
  }, ch1_panels = {
    -- both radios on preset 1; the label is the name of the line on the DED that shows the preset's number or the frequency
    { name = "COMM1", radio = 36, label = "Selected UHF Frequency", presses = {
      { device = 17, command = 3012, value = 1.0, release = 0.0 },   -- COM1
      { device = 17, command = 3003, value = 1.0, release = 0.0 },   -- 1
      { device = 17, command = 3016, value = 1.0, release = 0.0 },   -- ENTR
      { device = 17, command = 3032, value = -1.0, release = 0.0 },  -- RTN
    } },
    { name = "COMM2", radio = 38, label = "Selected VHF Frequency", presses = {
      { device = 17, command = 3013, value = 1.0, release = 0.0 },   -- COM2
      { device = 17, command = 3003, value = 1.0, release = 0.0 },   -- 1
      { device = 17, command = 3016, value = 1.0, release = 0.0 },   -- ENTR
      { device = 17, command = 3032, value = -1.0, release = 0.0 },  -- RTN
    } },
  } },
  -- ARC-210 (device 55); rig probe 2026-12-09: master switch arg 551, MAN = 0.3 and PRST = 0.2 on the secondary switch (Button_44), the channel knob (Button_27) +0.1 = one up
  ["A-10C_2"] = { radio = 55, power_arg = 551, start_hz = 133000000, settle = 12, ch1_presses = 1, presses = {
    { device = 55, command = 3044, value = 0.2, wait = 3 },         -- secondary switch to PRST: CH1
    { device = 55, command = 3027, value = 0.1 },                   -- channel knob one step up: CH2
  } },
}

local POLL_S = 0.5
local POWER_SETTLE_S = 3          -- after the radio comes on, wait this long before pressing anything (the panel starts up)
local PRESS_HOLD_S = 0.2          -- a button is held this long before it is let go
local PRESS_GAP_S = 0.6           -- between two presses
local CHECK_AFTER_S = 2           -- after the last press, look at the frequency again this much later
local SAME_HZ = 5000              -- two frequencies closer than this count as the same
local RETRY_S = 10                -- the radio still on CH1 after the presses (the panel not working yet on a cold start): try again this much later
local TRIES_MAX = 12              -- ...at most this many times in all
local PANEL_TRIES_MAX = 3         -- a radio that still shows a frequency after the keys: at most this many times in all
local WAIT_NOTE_S = 60            -- while COMM2 has no power, a line in the log this often

local state = {}
local previous_start = LuaExportStart
local previous_stop = LuaExportStop
local previous_after_frame = LuaExportAfterNextFrame

local function reset()
  state = { next_poll = 0, done = false, powered_at = nil, presses = nil, step = 0, due = 0, held = nil, check_at = nil, request = nil, log_started = false,
            tries = 0, retry_at = nil, wait_note_at = 0, press_limit = 0, press_list = nil, panel = 1, panel_tries = 0 }
end
reset()

local function log(text)
  local mode = "a"
  if not state.log_started then mode = "w" end
  local file = io.open(lfs.writedir() .. [[Logs\SQE_radio.log]], mode)
  if not file then return end
  state.log_started = true
  local now = 0
  local ok, model_time = pcall(LoGetModelTime)
  if ok and model_time then now = model_time end
  file:write(string.format("%.1f %s\n", now, text))
  file:close()
end

-- "C:\Users\You\Saved Games\DCS\" -> "C:\Users\You\Saved Games\"
local function parent_folder(path)
  return (string.gsub(path, "[^\\/]+[\\/]*$", ""))
end

local function request_paths()
  local own = lfs.writedir()
  return { own .. [[Logs\SQE_radio.req]], parent_folder(own) .. [[DCS_Server\Logs\SQE_radio.req]] }
end

local function read_text(path)
  local file = io.open(path, "r")
  if not file then return "" end
  local text = file:read("*a") or ""
  file:close()
  return text
end

-- the request for this aircraft type, or nil
local function find_request(jet_type)
  for _, path in ipairs(request_paths()) do
    local text = read_text(path)
    for line in string.gmatch(text, "[^\r\n]+") do
      local kind, flight_hz, tower_hz = string.match(line, "^SQERADIO|([^|]+)|(%d+)|(%d+)")
      if kind == jet_type then
        -- the third number (VIPERPRESET): COMM1's CH1; older missions have none
        local comm1_hz = string.match(line, "^SQERADIO|[^|]+|%d+|%d+|(%d+)")
        return { path = path, flight_hz = tonumber(flight_hz), tower_hz = tonumber(tower_hz), comm1_hz = tonumber(comm1_hz or "") }
      end
    end
  end
  return nil
end

-- the radio's frequency in Hz, or nil while it has no power (or cannot be read)
local function radio_hz(jet)
  if jet.power_arg then
    local ok_arg, switch = pcall(function() return GetDevice(0):get_argument_value(jet.power_arg) end)
    if not ok_arg or type(switch) ~= "number" or switch < 0.05 then return nil end
  end
  local ok, device = pcall(GetDevice, jet.radio)
  if not ok or not device then return nil end
  local ok_on, on = pcall(function() return device:is_on() end)
  if ok_on and on == false then return nil end
  local ok_hz, hz = pcall(function() return device:get_frequency() end)
  if not ok_hz or type(hz) ~= "number" or hz <= 0 then return nil end
  return hz
end

-- is the page the presses need on a cockpit display? (the F-16C's DED: dark during a cold start until the avionics are on)
local LAST_INDICATION = 30
local function page_shown(words)
  if not words then return true end
  for number = 0, LAST_INDICATION do
    local ok, text = pcall(list_indication, number)
    if ok and type(text) == "string" then
      local all = true
      for _, word in ipairs(words) do
        if not string.find(text, word, 1, true) then all = false end
      end
      if all then return true end
    end
  end
  return false
end

-- what the line with this label shows on the cockpit displays ("1" or "251.50"), or nil
local function shown_at(label)
  for number = 0, LAST_INDICATION do
    local ok, text = pcall(list_indication, number)
    if ok and type(text) == "string" then
      local value = string.match(text, label .. "[\r\n]+([^\r\n]*)")
      if value then return (string.gsub(value, "%s", "")) end
    end
  end
  return nil
end

local function same(a, b)
  return math.abs(a - b) < SAME_HZ
end

-- is the radio where nobody has touched it: on CH1 (the flight), or on the jet's own start frequency?
local function untouched(hz, jet)
  if same(hz, state.request.flight_hz) then return true end
  if jet.start_hz and same(hz, jet.start_hz) then return true end
  return false
end

-- the channel the request asks for: CH1 when its two frequencies are the same (a runway start), else CH2
local function asked_channel()
  if same(state.request.tower_hz, state.request.flight_hz) then return "CH1" end
  return "CH2"
end

local function finish(text)
  log(text)
  state.done = true
  if state.request then pcall(os.remove, state.request.path) end
end

local function press(item, value)
  GetDevice(item.device):performClickableAction(item.command, value)
end

-- the presses, one at a time: down, (hold), up, (gap), the next one
local function run_presses(now)
  if now < state.due then return end
  if state.held then
    press(state.held, state.held.release)
    state.held = nil
    state.due = now + PRESS_GAP_S
    return
  end
  state.step = state.step + 1
  local item = nil
  if state.step <= state.press_limit then item = state.press_list[state.step] end
  if not item then
    state.presses = nil
    state.check_at = now + CHECK_AFTER_S
    return
  end
  press(item, item.value)
  log(string.format("press device %d command %d value %g", item.device, item.command, item.value))
  if item.release ~= nil then
    state.held = item
    state.due = now + PRESS_HOLD_S
  elseif item.wait then
    state.due = now + item.wait
  else
    state.due = now + PRESS_GAP_S
  end
end

-- the radios of a jet with ch1_panels (the F-16C), one after the other: preset 1 on each (VIPERPRESET)
local function tick_panels(now, jet)
  if not page_shown(jet.page) then return end
  local panel = jet.ch1_panels[state.panel]
  if not panel then
    finish("CH1 asked: done")
    return
  end
  local wanted_hz = state.request.flight_hz
  if panel.name == "COMM1" then wanted_hz = state.request.comm1_hz end
  local shown = shown_at(panel.label) or ""
  local preset = string.match(shown, "^%d%d?$")
  local hz = radio_hz({ radio = panel.radio }) or 0
  local result = nil
  if preset == "1" then
    result = "on CH1"
  elseif preset then
    result = "on preset " .. preset .. ": left as it is"
  elseif not wanted_hz then
    result = "not in the request: left as it is"
  elseif not same(hz, wanted_hz) then
    result = string.format("on %.3f MHz, not CH1's %.3f: left as it is", hz / 1e6, wanted_hz / 1e6)
  elseif state.panel_tries >= PANEL_TRIES_MAX then
    result = "NOT on CH1, the DED shows " .. shown
  end
  if result then
    log(panel.name .. " " .. result)
    state.panel = state.panel + 1
    state.panel_tries = 0
    return
  end
  state.panel_tries = state.panel_tries + 1
  state.press_list = panel.presses
  state.press_limit = #panel.presses
  state.presses = true
  state.step = 0
  state.due = now
end

local function tick()
  local now = LoGetModelTime() or 0
  if state.done then return end
  local me = LoGetSelfData()
  if not me then return end
  local jet = JETS[tostring(me.Name)]
  if not jet then return end
  if state.presses then
    run_presses(now)
    return
  end
  if now < state.next_poll then return end
  state.next_poll = now + POLL_S

  if state.check_at then
    if now < state.check_at then return end
    state.check_at = nil
    if jet.ch1_panels and asked_channel() == "CH1" then
      tick_panels(now, jet)
      return
    end
    local hz = radio_hz(jet) or 0
    if same(hz, state.request.tower_hz) then
      finish(string.format("COMM2 on %s: %.3f MHz", asked_channel(), hz / 1e6))
      return
    end
    -- nothing moved: the panel may not work yet (a cold start); the radio is still on CH1, so trying again cannot undo a choice of yours
    if untouched(hz, jet) and state.tries < TRIES_MAX then
      log(string.format("COMM2 still on CH1 after try %d: again in %d s", state.tries, RETRY_S))
      state.retry_at = now + RETRY_S
      return
    end
    finish(string.format("COMM2 NOT on %s: %.3f MHz (%s is %.3f)", asked_channel(), hz / 1e6, asked_channel(), state.request.tower_hz / 1e6))
    return
  end
  if state.retry_at and now < state.retry_at then return end

  if not state.request then
    state.request = find_request(tostring(me.Name))
    if not state.request then return end
    log(string.format("request: %s, flight %.3f, tower %.3f", tostring(me.Name), state.request.flight_hz / 1e6, state.request.tower_hz / 1e6))
    -- how many presses: all of them for CH2; for CH1 only the jet's ch1_presses
    state.press_list = jet.presses
    state.press_limit = #jet.presses
    if asked_channel() == "CH1" and not jet.ch1_panels then
      state.press_limit = jet.ch1_presses or 0
      if state.press_limit == 0 then
        finish("CH1 asked: nothing to do in this jet")
        return
      end
    end
  end
  local hz = radio_hz(jet)
  if not hz then
    state.powered_at = nil
    if now >= state.wait_note_at then
      state.wait_note_at = now + WAIT_NOTE_S
      log("COMM2 has no power yet")
    end
    return
  end
  if not state.powered_at then
    state.powered_at = now
    log(string.format("COMM2 has power: %.3f MHz", hz / 1e6))
  end
  local settle = POWER_SETTLE_S
  if jet.settle then settle = jet.settle end
  if now - state.powered_at < settle then return end
  if jet.ch1_panels and asked_channel() == "CH1" then
    tick_panels(now, jet)
    return
  end
  -- on the jet's own start frequency the radio is not on a preset yet (the A-10C's MAN 133.000), even if the asked channel has the same number
  local on_start = jet.start_hz and same(hz, jet.start_hz)
  if same(hz, state.request.tower_hz) and not on_start then
    finish("COMM2 already on " .. asked_channel())
    return
  end
  if not untouched(hz, jet) then
    finish(string.format("COMM2 on %.3f MHz, not the flight frequency: left as it is", hz / 1e6))
    return
  end
  if not page_shown(jet.page) then
    if now >= state.wait_note_at then
      state.wait_note_at = now + WAIT_NOTE_S
      log("waiting for the cockpit page the presses need")
    end
    return
  end
  state.tries = state.tries + 1
  state.retry_at = nil
  state.presses = true
  state.step = 0
  state.due = now
end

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
  if not ok and not state.problem_logged then
    state.problem_logged = true
    pcall(log, "error: " .. tostring(problem))
  end
end
