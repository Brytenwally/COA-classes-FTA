-- Tests CoACompat_Roles.lua in plain Lua 5.1.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_roles.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"

local spec, class, mode, handler, updated = nil, 28, nil, nil, 0
local roles = { true, true, true, true }
CoACompat = {}
C_CharacterAdvancement = { GetActiveChrSpec = function() return spec end }
function UnitClass() return "x", "X", class end
function GetAvailableRoles() return "stock" end
function GetLFGMode() return mode end
function GetLFGRoles() return unpack(roles, 1, 4) end
function SetLFGRoles(...) roles = { ... } end
function LFG_UpdateAvailableRoles() updated = updated + 1 end
function LFG_UpdateRoleCheckboxes() end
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

class = 1
assert(GetAvailableRoles() == "stock")
class = 28
Is("--D", GetAvailableRoles()) -- no specialization yet
handler()
assert(updated == 0 and roles[2] and roles[3]) -- nothing touched before the server sent the talents

local expected = { [21] = "T--", [98] = "-H-", [25] = "-HD", [58] = "-HD", [3] = "--D", [13] = "--D", [20] = "--D",
    [29] = "--D", [33] = "--D", [2] = "--D" }
for id, want in pairs(expected) do
    spec = id
    Is(want, GetAvailableRoles())
end

spec = 20
handler()
Is("--D", select(2, unpack(roles, 1, 4)))
assert(roles[1] and updated == 1)
spec = 98
handler()
Is("-H-", select(2, unpack(roles, 1, 4)))
spec = 58 -- keeps the healer role it had
handler()
Is("-H-", select(2, unpack(roles, 1, 4)))
spec, mode = 21, "queued"
handler()
Is("-H-", select(2, unpack(roles, 1, 4)))
print("CoACompat_Roles: all tests passed")
