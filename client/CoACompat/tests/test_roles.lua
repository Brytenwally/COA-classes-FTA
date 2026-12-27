-- Tests CoACompat_Roles.lua in plain Lua 5.1.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_roles.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"

local spec, class, mode, handler, updated, sent, shown = nil, 28, nil, nil, 0, nil, nil
-- The client: keeps only the roles it accepts for the class.
local accepts = { true, true, true, true }
local client = { true, true, true, true }
CoACompat = { Send = function(message) sent = message end }
C_CharacterAdvancement = { GetActiveChrSpec = function() return spec end }
function UnitClass() return "x", "X", class end
function GetAvailableRoles() return "stock" end
function GetLFGMode() return mode end
function GetLFGRoles() return unpack(client, 1, 4) end
function SetLFGRoles(...)
    local want = { ... }
    for index = 1, 4 do
        client[index] = want[index] and accepts[index] or false
    end
end
function hooksecurefunc(name, f)
    local old = _G[name]
    _G[name] = function(...) old(...) f(...) end
end
local joined, checked
function ClearAllLFGDungeons() end
function SetLFGDungeon() end
function JoinLFG() joined = true end
function CompleteLFGRoleCheck(accept) checked = accept return "stock" end
function LFG_UpdateAvailableRoles() updated = updated + 1 end
function LFG_UpdateRoleCheckboxes() shown = { GetLFGRoles() } end
LFDParentFrame = { HookScript = function(self, name, f) self[name] = f end }
function CreateFrame()
    return { RegisterEvent = function() end, SetScript = function(_, _, f) handler = f end }
end

dofile(root .. "/CoACompat_Roles.lua")

local function Is(want, ...)
    local got = ""
    for index = 1, 3 do
        got = got .. (select(index, ...) and ("THD"):sub(index, index) or "-")
    end
    assert(got == want, got .. ", want " .. want)
end
local function Chosen(want)
    Is(want, select(2, GetLFGRoles()))
end
local function Client(want)
    Is(want, select(2, unpack(client, 1, 4)))
end

class = 1
assert(GetAvailableRoles() == "stock")
SetLFGRoles(nil, true, nil, nil)
Chosen("T--")
assert(sent == nil and not client[1]) -- a stock class goes past the layer
client = { true, true, true, true }

class = 28
Is("--D", GetAvailableRoles()) -- no specialization yet
handler(nil, "PLAYER_LOGIN")
assert(updated == 0 and client[2] and client[3]) -- nothing touched before the server sent the talents
assert(LFDParentFrame.OnShow)

local expected = { [21] = "T--", [98] = "-H-", [25] = "-HD", [58] = "-HD", [3] = "--D", [13] = "--D", [20] = "--D",
    [29] = "--D", [33] = "--D", [2] = "--D" }
for id, want in pairs(expected) do
    spec = id
    Is(want, GetAvailableRoles())
end

spec = 20
handler()
Chosen("--D")
Client("--D")
assert(GetLFGRoles() and updated == 1 and sent == "l\t9" and shown[4])
spec = 98
handler()
Chosen("-H-")
Client("-H-")
spec = 58 -- keeps the healer role it had
handler()
Chosen("-H-")
spec, mode = 21, "queued"
handler()
Chosen("-H-")
mode = nil

-- A Felsworn: the client takes only the tank role. Slayer damage, then the tank specialization.
class, accepts = 14, { false, true, false, false }
spec = 7
handler()
Chosen("--D")
Client("T--") -- something to queue with; the server makes it damage
SetLFGRoles(1, nil, nil, nil) -- the player takes the tick away
Chosen("---")
Client("---")
assert(sent == "l\t1" and not shown[4])
sent = nil
SetLFGRoles(1, nil, nil, 1) -- and clicks it again
Chosen("--D")
Client("T--")
assert(sent == "l\t9" and shown[4] and GetLFGRoles() == true)
sent = nil
SetLFGRoles(1, nil, nil, 1)
assert(sent == nil) -- the same choice is not sent twice
SetLFGRoles(1, nil, nil, nil)
LFDParentFrame.OnShow() -- opening the window ticks it again
Chosen("--D")
spec = 9
handler()
Chosen("T--")
Client("T--")

-- A Sun Cleric: only damage.
class, accepts, spec = 27, { false, false, false, true }, 98
handler()
Chosen("-H-")
Client("--D")

-- What the window does to queue (LFDQueueFrame_Join).
local function Join(...)
    joined, checked, sent = nil, nil, nil
    ClearAllLFGDungeons()
    for index = 1, select("#", ...) do
        SetLFGDungeon((select(index, ...)))
    end
    JoinLFG()
end
Join(258)
assert(joined and sent == nil) -- the client has a role: its own way
assert(CompleteLFGRoleCheck(true) == "stock" and checked == true)

-- A class the client gives no role at all: past the client.
class, accepts, spec = 20, { false, false, false, false }, 25
handler()
SetLFGRoles(1, nil, 1, 1)
Chosen("-HD")
Client("---")
Join(258)
assert(not joined and sent == "j\t13\t258")
Join(1, 4, 6)
assert(not joined and sent == "j\t13\t1,4,6")
Join()
assert(joined and sent == nil)
assert(CompleteLFGRoleCheck(true) == true and checked == nil and sent == "c\t13")
assert(CompleteLFGRoleCheck(false) == "stock" and checked == false)
SetLFGRoles(1, nil, nil, nil) -- no role chosen: the client says so
Join(258)
assert(joined and sent == nil)
local many = {}
for index = 1, 60 do
    many[index] = 200 + index
end
SetLFGRoles(1, nil, nil, 1)
Join(unpack(many))
assert(#sent < 240)
accepts = { true, true, true, true } -- a Bloodmage always, even when the client reports a role
SetLFGRoles(1, nil, 1, nil)
Client("-H-")
Join(258)
assert(not joined and sent == "j\t5\t258")
-- A stock class goes its own way whatever the client has.
class = 1
Join(258)
assert(joined and sent == nil)
print("CoACompat_Roles: all tests passed")
