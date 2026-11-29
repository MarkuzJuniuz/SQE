-- SQE: launch DCS straight into the sortie (S255, Experimental setting "Launch DCS Into the Sortie"). Installed by SQE into Saved Games\DCS\Scripts\Hooks.
-- Does nothing unless SQE left a one-shot request, Saved Games\DCS\SQE\sqe_autojoin.lua:
--     return { address = "127.0.0.1:10308", password = "", side = 2, slot = "123" }
-- The request is deleted as soon as it is read, so a later DCS start (yours, by hand) is never touched.
-- With an address: connects to the local DCS server the way DCS's own server list does (net.start_client), then, once connected, takes the given slot
-- (net.set_slot) when SQE gave one. A single-player sortie needs no hook: SQE starts DCS with "--mission <file>".

local SQE_DIR = lfs.writedir() .. [[SQE\]]
local REQUEST = SQE_DIR .. "sqe_autojoin.lua"
local NOTE = SQE_DIR .. "sqe_autojoin_log.txt"

local function note(text)
    local file = io.open(NOTE, "a")
    if file then
        file:write(os.date("%Y-%m-%d %H:%M:%S") .. " " .. text .. "\n")
        file:close()
    end
    log.write("SQE.autojoin", log.INFO, text)
end

local chunk = loadfile(REQUEST)
if not chunk then
    return
end
os.remove(REQUEST)
local ok_request, request = pcall(chunk)
if not ok_request or type(request) ~= "table" or not request.address then
    note("request unreadable: " .. tostring(request))
    return
end
note("request: join " .. tostring(request.address) .. ", slot " .. tostring(request.slot))

local callbacks = {}
local connected = false
local tries = 0
local MAX_TRIES = 8         -- DCS may be up before the server has loaded the sortie: a failed try is retried when DCS reports it (judgment call)

local function try_connect()
    if type(net) ~= "table" or type(net.start_client) ~= "function" then
        note("net.start_client is not available here: join by hand (Multiplayer, " .. tostring(request.address) .. ")")
        return
    end
    tries = tries + 1
    local ok, result = pcall(net.start_client, request.address, request.password or "")
    note("start_client try " .. tries .. ": " .. tostring(ok) .. " " .. tostring(result))
end

-- the slot can be taken only once the sortie has loaded on this side (asked at the connection itself, DCS ignored it: S255 test 2026-11-29)
local slot_taken = false
local function take_slot(when)
    if slot_taken or not connected or not (request.slot and request.side) then
        return
    end
    local ok, err = pcall(net.set_slot, request.side, request.slot)
    note("take slot " .. tostring(request.slot) .. " (" .. when .. "): " .. tostring(ok) .. " " .. tostring(err))
    local my_id = net.get_my_player_id and net.get_my_player_id()
    if my_id and net.get_slot then
        local side, slot = net.get_slot(my_id)
        note("now in side " .. tostring(side) .. " slot " .. tostring(slot))
        if tostring(slot) == tostring(request.slot) then
            slot_taken = true
        end
    end
end

function callbacks.onNetConnect(my_player_id)
    connected = true
    note("connected as player " .. tostring(my_player_id))
end

function callbacks.onMissionLoadEnd()
    take_slot("mission loaded")
end

function callbacks.onSimulationStart()
    take_slot("simulation start")
end

local next_frame_try = 0
local frame_tries = 0
function callbacks.onSimulationFrame()
    -- a last chance in the first frames, in case the load events came before the connection was complete
    if not slot_taken and connected and request.slot and frame_tries < 10 then
        local now = DCS.getRealTime()
        if now >= next_frame_try then
            next_frame_try = now + 2
            frame_tries = frame_tries + 1
            take_slot("frame " .. frame_tries)
        end
    end
end

function callbacks.onNetDisconnect(reason, code)
    note("disconnected: " .. tostring(reason) .. " " .. tostring(code))
    -- only before the first connection: once you were in, leaving is yours
    if not connected and tries < MAX_TRIES then
        try_connect()
    end
end

DCS.setUserCallbacks(callbacks)
try_connect()
