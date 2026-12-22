-- CoA talent window compatibility layer: the error log, and the parts of CoA's SharedOverwrites.lua and
-- ErrorHandler the window uses. Those two CoA files stay out of the patch: they replace the client's error
-- handler, xpcall and PlaySound for every addon, and hid the real errors behind "error in error handling".

CoACompat = CoACompat or {}
local Compat = CoACompat

------------------------------------------------------------------------------------------------------
-- Error log. Every Lua error of the session (first MAX_ERRORS different ones) is kept with its call stack
-- and written to WTF\Account\<account>\SavedVariables.lua at logout, as CoACompatErrorLog.
------------------------------------------------------------------------------------------------------

local MAX_ERRORS = 80
local log = { session = date and date("%Y-%m-%d %H:%M:%S") or "", errors = {}, dropped = 0 }
local byMessage = {}
Compat.ErrorLog = log
CoACompatErrorLog = log

function Compat.LogError(message)
    message = tostring(message)
    local entry = byMessage[message]
    if entry then
        entry.count = entry.count + 1
    elseif #log.errors < MAX_ERRORS then
        entry = { message = message, count = 1, stack = debugstack and debugstack(3, 12, 12) or "" }
        byMessage[message] = entry
        table.insert(log.errors, entry)
    else
        log.dropped = log.dropped + 1
    end
end

if seterrorhandler and geterrorhandler then
    local previous = geterrorhandler()
    local showing = false
    -- The client's error window can raise errors itself while the interface loads, thousands of times over:
    -- those are logged, not shown.
    seterrorhandler(function(message, ...)
        Compat.LogError(message)
        if previous and not showing then
            showing = true
            local _, result = pcall(previous, message, ...)
            showing = false
            return result
        end
    end)
end

if RegisterForSave then
    RegisterForSave("CoACompatErrorLog")
    -- Loading the saved variables puts the last session's log in the global: keep this session's.
    local keeper = CreateFrame("Frame")
    keeper:RegisterEvent("VARIABLES_LOADED")
    keeper:SetScript("OnEvent", function()
        CoACompatErrorLog = log
    end)
end

------------------------------------------------------------------------------------------------------
-- Lua and sound.
------------------------------------------------------------------------------------------------------

-- CoA's files pass arguments to xpcall, as later clients take them; Lua 5.1 drops them.
local stockXpcall = xpcall
function xpcall(func, handler, ...)
    local count = select("#", ...)
    if count == 0 then
        return stockXpcall(func, handler)
    end
    local args = { ... }
    return stockXpcall(function()
        return func(unpack(args, 1, count))
    end, handler)
end

-- CoA's SOUNDKIT holds sound numbers or lists of them; this client plays sounds by name. Names pass
-- through; numbers have no sound here and are skipped (the stock function would raise an error).
local stockPlaySound = PlaySound
function PlaySound(sound, ...)
    if type(sound) == "string" and not tonumber(sound) then
        return stockPlaySound(sound, ...)
    end
end

-- CoA's client adds this to the bit library: whether every bit of `flags` is set in `mask`.
if bit.contains == nil then
    function bit.contains(mask, flags)
        if type(mask) ~= "number" or type(flags) ~= "number" or flags == 0 then
            return false
        end
        return bit.band(mask, flags) == bit.band(flags, flags)
    end
end

------------------------------------------------------------------------------------------------------
-- Names CoA's files expect.
------------------------------------------------------------------------------------------------------

-- CoA's error window: hyperlinks and a developer menu ask it. Errors go to the client's own handler.
ErrorHandler = ErrorHandler or {
    IsShown = function() return false end,
    Show = function() end,
    Hide = function() end,
    ShowNewestError = function() end,
}

-- From CoA's Constants.lua (17 on custom classes).
NUM_MYSTIC_ENCHANT_SLOTS = NUM_MYSTIC_ENCHANT_SLOTS or 17

-- CoA's client asks the server for things it has not cached and calls back when they arrive. 3.3.5 has no
-- event for that: call back at once, with what the cache holds.
local function QueryListener()
    local listener = {}
    function listener:Query() end
    function listener:AddCallback(_, callback)
        if callback then
            callback()
        end
    end
    function listener:AddCancelableCallback(id, callback)
        self:AddCallback(id, callback)
        return function() end
    end
    return listener
end
ItemQueryListener = ItemQueryListener or QueryListener()
QuestQueryListener = QuestQueryListener or QueryListener()
CreatureQueryListener = CreatureQueryListener or QueryListener()

-- CoA hooks these two invite functions of its client; a missing one would stop its file from loading.
if SuggestInvite == nil then
    function SuggestInvite() end
end
if RequestInvite == nil then
    function RequestInvite() end
end
