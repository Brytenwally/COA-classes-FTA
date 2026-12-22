-- Tests CoACompat_Client.lua (error log, xpcall, PlaySound) in plain Lua 5.1.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_client.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"

local handled, played, saved, frames = {}, {}, {}, {}
local handler = function(message) handled[#handled + 1] = message return "seen" end
function geterrorhandler() return handler end
function seterrorhandler(func) handler = func end
function debugstack() return "stack" end
function date() return "2026-01-01 00:00:00" end
function RegisterForSave(name) saved[name] = true end
function PlaySound(name) assert(type(name) == "string") played[#played + 1] = name end
function CreateFrame()
    local frame = { events = {} }
    function frame:RegisterEvent(event) self.events[event] = true end
    function frame:SetScript(_, func) self.script = func end
    frames[#frames + 1] = frame
    return frame
end
bit = bit or { band = function(a, b)
    local result, place = 0, 1
    while a > 0 and b > 0 do
        if a % 2 == 1 and b % 2 == 1 then result = result + place end
        a, b, place = math.floor(a / 2), math.floor(b / 2), place * 2
    end
    return result
end }
local plainXpcall = xpcall
xpcall = function(func, h, ...) assert(select("#", ...) == 0) return plainXpcall(func, h) end

dofile(root .. "/CoACompat_Client.lua")

-- Errors reach the stock handler once each and the log, counted by message.
assert(geterrorhandler()("boom") == "seen")
geterrorhandler()("boom")
geterrorhandler()({})
assert(#handled == 3)
assert(#CoACompatErrorLog.errors == 2)
assert(CoACompatErrorLog.errors[1].message == "boom" and CoACompatErrorLog.errors[1].count == 2)
assert(CoACompatErrorLog.errors[1].stack == "stack")
for index = 1, 200 do
    geterrorhandler()("error " .. index)
end
assert(#CoACompatErrorLog.errors == 80 and CoACompatErrorLog.dropped == 122)

-- The saved copy of the last session does not replace this session's log.
assert(saved.CoACompatErrorLog)
local log = CoACompatErrorLog
CoACompatErrorLog = { old = true }
assert(frames[1].events.VARIABLES_LOADED)
frames[1].script(frames[1], "VARIABLES_LOADED")
assert(CoACompatErrorLog == log)

-- xpcall passes arguments, nil ones included.
local ok, a, b, c = xpcall(function(...) return select("#", ...), ... end, error, 1, nil)
assert(ok and a == 2 and b == 1 and c == nil)
assert(xpcall(function() return true end, error))
assert(not xpcall(function() error("x") end, function(e) return e end, 1))

-- Only names reach the stock PlaySound.
PlaySound("igMainMenuOpen")
PlaySound(850)
PlaySound("850")
PlaySound({ 850, 851 })
PlaySound(nil)
assert(#played == 1 and played[1] == "igMainMenuOpen")

-- bit.contains.
assert(bit.contains(0xFFFFF800, 0x80000000) and bit.contains(6, 2) and bit.contains(6, 6))
assert(not bit.contains(6, 1) and not bit.contains(6, 3) and not bit.contains(6, 0) and not bit.contains(6, nil))

print("OK")
