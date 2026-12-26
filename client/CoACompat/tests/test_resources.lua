-- Tests CoACompat_Resources.lua in plain Lua 5.1 against a small mock.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_resources.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"

local cvars, native, book, ranks, handler, sent = {}, {}, {}, {}, nil, 0
function RegisterCVar(name, default) cvars[name] = default end
function GetCVar(name) return cvars[name] end
function SetCVar(name, value) cvars[name] = tostring(value) end
function RegisterForSave() end
function hooksecurefunc(name, hook)
    local old = _G[name]
    _G[name] = function(...) old(...) hook(...) end
end
function securecall(f, ...) return f(...) end
function UnitName() return "Tester" end
function GetRealmName() return "Realm" end
function IsSpellKnown(id) return native[id] end
function GetSpellInfo(id) return ({ [802036] = "Skullpiercer", [3] = "Bright Moon" })[id] end
function GetSpellName(index) return book[index] end
function wipe(t) for k in pairs(t) do t[k] = nil end end
function CreateFrame()
    return { RegisterEvent = function() end, SetScript = function(_, _, f) handler = f end }
end
C_Hook = { SendEvent = function(_, event) assert(event == "ASCENSION_SPELLS_UPDATED") sent = sent + 1 end }
CoACompat = { Data = { Entries = { [7] = { ID = 7, Spells = { 3, 4 } } } }, SpellStacks = { [5] = { 10, 92123, -10 }, [802985] = { 4, 3, 2, 4, 4, 92123, 1 } } }
C_CharacterAdvancement = {
    GetInternalID = function(spell) return (spell == 3 or spell == 4) and 7 or nil end,
    GetTalentRankByID = function(id) return ranks[id] or 0, 2 end,
}

dofile(root .. "/CoACompat_Resources.lua")

local function check(what, got, want)
    if got ~= want then
        error(what .. ": got " .. tostring(got) .. ", want " .. tostring(want), 2)
    end
end

-- Highest stacks: the learned rank counts, the other rank does not.
check("base", GetSpellMaxStack(802985), 4)
ranks[7] = 2
check("cached until told", GetSpellMaxStack(802985), 4)
handler(nil, "ASCENSION_KNOWN_ENTRIES_UPDATED")
check("rank 2", GetSpellMaxStack(802985), 8)
native[92123] = 1
handler(nil, "SPELLS_CHANGED")
check("rank 2 and spec passive", GetSpellMaxStack(802985), 9)
check("never below one", GetSpellMaxStack(5), 1)
check("unknown aura", GetSpellMaxStack(1), 1)
check("displays told", sent, 2)

-- Any rank of a spell.
check("not known", CoACompat.IsSpellLineKnown(802036), false)
book = { "Attack", "Skullpiercer" } -- rank 5 took the place of rank 1
handler(nil, "SPELLS_CHANGED")
check("known by a later rank", CoACompat.IsSpellLineKnown(802036), true)
check("talent known", CoACompat.IsSpellLineKnown(3), true)
check("rank 1 replaced", CoACompat.IsSpellRankKnown(3), false)
check("nil", CoACompat.IsSpellLineKnown(nil), false)

-- Auras: buff or debuff.
local function List(...)
    local ids = { ... }
    return function(unit, index)
        local id = unit == "player" and ids[index]
        if id then
            return "Aura " .. id, "", "icon", id * 2, nil, 0, 0, "player", nil, nil, id
        end
    end
end
UnitBuff, UnitDebuff = List(1, 2), List(3)
check("buff", (select(4, CoACompat.GetPlayerAura("player", 2, true))), 4)
check("debuff", (select(4, CoACompat.GetPlayerAura("player", 3, true))), 6)
check("no aura", CoACompat.GetPlayerAura("player", 4, true), nil)

-- Settings: kept per account or per character, and put back into the client and the displays.
SetCVar("coaResourceBarLocked", 0)
SetCVar("COA_MULTICAST2", 504901)
SetCVar("autoLootDefault", 1)
check("account setting", CoACompatSettings.account.coaResourceBarLocked, "0")
check("character setting", CoACompatSettings["Tester-Realm"].COA_MULTICAST2, "504901")
check("other settings stay out", CoACompatSettings.account.autoLootDefault, nil)
CoACompatSettings = { account = { coaResourceSize = "5" } } -- the saved file is loaded
local loaded = 0
CoAResourceSegmentBar = { cvarLocked = "x", LoadCVars = function() loaded = loaded + 1 end }
handler(nil, "VARIABLES_LOADED")
check("setting restored", GetCVar("coaResourceSize"), "5")
check("display reloaded", loaded, 1)
print("CoACompat_Resources: all tests passed")
