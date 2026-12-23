-- Tests the compatibility layer in plain Lua 5.1 against a small mock of the client API.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_compat.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"

------------------------------------------------------------------------------------------------------
-- Mock client.
------------------------------------------------------------------------------------------------------

bit = bit or {}
if not bit.band then
    function bit.band(a, b)
        local result, place = 0, 1
        while a > 0 and b > 0 do
            if a % 2 == 1 and b % 2 == 1 then
                result = result + place
            end
            a, b, place = math.floor(a / 2), math.floor(b / 2), place * 2
        end
        return result
    end
end

function wipe(t)
    for key in pairs(t) do
        t[key] = nil
    end
    return t
end

function strtrim(s)
    return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local errors = {}
function geterrorhandler()
    return function(err)
        errors[#errors + 1] = err
    end
end

local stockEvents = {}  -- frame -> { event = true } registered through the original RegisterEvent
local methodTables = {}

local function MethodsFor(widgetType)
    local methods = methodTables[widgetType]
    if methods then
        return methods
    end
    methods = {}
    function methods:RegisterEvent(event)
        stockEvents[self] = stockEvents[self] or {}
        stockEvents[self][event] = true
    end
    function methods:UnregisterEvent(event)
        if stockEvents[self] then
            stockEvents[self][event] = nil
        end
    end
    function methods:UnregisterAllEvents()
        stockEvents[self] = {}
    end
    function methods:IsEventRegistered(event)
        return stockEvents[self] ~= nil and stockEvents[self][event] == true
    end
    function methods:SetScript(name, func)
        self.scripts[name] = func
    end
    function methods:GetScript(name)
        return self.scripts[name]
    end
    function methods:Hide() end
    function methods:Show() end
    function methods:SetOwner() end
    function methods:ClearLines() end
    function methods:SetHyperlink() end
    function methods:NumLines() return 0 end
    methodTables[widgetType] = { __index = methods }
    return methodTables[widgetType]
end

function CreateFrame(widgetType, name)
    local frame = setmetatable({ scripts = {} }, MethodsFor(widgetType))
    if name then
        _G[name] = frame
    end
    return frame
end

WorldFrame = CreateFrame("Frame")
GameTooltip = CreateFrame("GameTooltip")
local shown = {}
GameTooltip.SetSpellByID = function(_, id) shown[#shown + 1] = "native " .. id end
GameTooltip.SetHyperlink = function(_, link) shown[#shown + 1] = link end
function IsSpellKnown(id) return id == 1010 end
local money = 100
function GetMoney() return money end
function GetCoinTextureString(amount) return amount .. "c" end
StaticPopupDialogs = {}
local popups = {}
function StaticPopup_Show(which, a, b, data)
    popups[#popups + 1] = { which = which, a = a, b = b, data = data }
end
UIErrorsFrame = { messages = {}, AddMessage = function(self, text) self.messages[#self.messages + 1] = text end }
BOOKTYPE_SPELL = "spell"
SPELL_PASSIVE = "Passive"

local player = { class = "BARBARIAN", level = 10, combat = false }
function UnitClass()
    return "Barbarian", player.class
end
function UnitLevel()
    return player.level
end
function UnitName()
    return "Tester"
end
function InCombatLockdown()
    return player.combat
end
function IsMouseButtonDown()
    return false
end
function GetSpellInfo(id)
    return "Spell" .. id, ""
end
function GetSpellName()
    return nil
end
function time()
    return 0
end

local sent = {}
function SendAddonMessage(prefix, message, channel, target)
    sent[#sent + 1] = { prefix = prefix, message = message, channel = channel, target = target }
end

------------------------------------------------------------------------------------------------------
-- Data (the shape talentdata.py writes).
------------------------------------------------------------------------------------------------------

COA_TALENT_DATA = {
    ClassTypes = { [14] = { ID = 14, Name = "Barbarian", ClassID = 12, Token = "BARBARIAN", DisplayName = "Barbarian" } },
    TabTypes = { [87] = "Class", [1] = "Brutality", [2] = "Tactics" },
    Specs = {
        [1] = { ID = 1, Class = "BARBARIAN", Spec = "BRUTALITY", Name = "Brutality", SortOrder = 2, PassiveID = 100,
                ExampleSpells = { 5001 }, PrimaryStats = { "Strength" } },
        [2] = { ID = 2, Class = "BARBARIAN", Spec = "TACTICS", Name = "Tactics", SortOrder = 1, PassiveID = 200,
                ExampleSpells = { 4000 } },
    },
    Essence = { [12] = { [1] = { 2, 0 }, [10] = { 5, 3 }, [20] = { 9, 7 } } },
    Entries = {},
}

local function Add(entry)
    entry.Class = "Barbarian"
    entry.ClassID = 12
    entry.Tab = entry.Tab or (entry.SpecID == 1 and "Brutality" or entry.SpecID == 2 and "Tactics" or "Class")
    entry.TabID = entry.SpecID == 0 and 87 or entry.SpecID
    entry.Type = entry.Type or "Talent"
    entry.Name = entry.Name or ("Entry " .. entry.ID)
    entry.AECost = entry.AECost or 0
    entry.TECost = entry.TECost or 0
    entry.RequiredLevel = entry.RequiredLevel or 1
    entry.RequiredAEInvestment = entry.RequiredAEInvestment or 0
    entry.RequiredTEInvestment = entry.RequiredTEInvestment or 0
    entry.Flags = entry.Flags or 0
    entry.Group = entry.Group or 0
    entry.NodeType = "SpendCircle"
    COA_TALENT_DATA.Entries[entry.ID] = entry
end

Add({ ID = 100, SpecID = 1, Type = "Ability", Spells = { 1000 }, RequiredLevel = 10 })
Add({ ID = 200, SpecID = 2, Type = "Ability", Spells = { 2000 }, RequiredLevel = 10 })
Add({ ID = 10, SpecID = 0, AECost = 1, Spells = { 1010, 1011 } })
Add({ ID = 11, SpecID = 0, AECost = 1, Spells = { 1110 }, RequiredIDs = { 10 }, RequiredAEInvestment = 2,
      Description = "Hits hard" })
Add({ ID = 20, SpecID = 1, TECost = 1, Spells = { 2010, 2011, 2012 } })
Add({ ID = 21, SpecID = 2, TECost = 1, Spells = { 2110 } })
Add({ ID = 30, SpecID = 0, Group = 5, Spells = { 3000 } })
Add({ ID = 31, SpecID = 0, Group = 5, Spells = { 3100 } })
Add({ ID = 40, SpecID = 0, AECost = 1, Spells = { 4000 }, Flags = 0x8 })
Add({ ID = 50, SpecID = 0, AECost = 1, Spells = { 5010 } })
Add({ ID = 51, SpecID = 0, AECost = 1, Spells = { 5110 }, Group = 7, ConnectedNodes = { 50 } })
Add({ ID = 52, SpecID = 0, AECost = 1, Spells = { 5210 }, Group = 7, ConnectedNodes = { 50 } })
Add({ ID = 54, SpecID = 2, Spells = { 5410 }, RequiredIDs = { 200, 40 } })
Add({ ID = 55, SpecID = 2, TECost = 1, Spells = { 5510 }, ConnectedNodes = { 54 } })
Add({ ID = 53, SpecID = 0, AECost = 1, Spells = { 5310 }, ConnectedNodes = { 51, 52 } })

for _, file in ipairs({ "CoACompat_Core.lua", "CoACompat_CharacterAdvancement.lua", "CoACompat_Stubs.lua",
                        "CoACompat_Strings.lua" }) do
    dofile(root .. "/" .. file)
end

------------------------------------------------------------------------------------------------------
-- Helpers.
------------------------------------------------------------------------------------------------------

local failures = 0
local function Check(condition, message)
    if not condition then
        failures = failures + 1
        print("FAIL: " .. message)
    end
end

local function Equal(actual, expected, message)
    Check(actual == expected, message .. ": expected " .. tostring(expected) .. ", got " .. tostring(actual))
end

local function HexU32(value)
    return CoACompat.HexU32(value)
end

local function Known(list)
    local hex = { HexU32(#list) }
    for _, item in ipairs(list) do
        hex[#hex + 1] = HexU32(item[1]) .. HexU32(item[2]) .. HexU32(0) .. "00" .. HexU32(0) .. HexU32(0)
    end
    return table.concat(hex)
end

local function CStr(text)
    local out = {}
    for index = 1, #text do
        out[#out + 1] = string.format("%02x", text:byte(index))
    end
    out[#out + 1] = "00"
    return table.concat(out)
end

-- Delivers a body the way the server does: split into parts of `size` hex digits.
local function Deliver(op, hex, size)
    size = size or 200
    local parts = math.max(1, math.ceil(#hex / size))
    for part = 1, parts do
        CoACompat.HandleAddonMessage("COA1", string.format("%s\t%d\t%d\t%s", op, part, parts,
            hex:sub((part - 1) * size + 1, part * size)), "WHISPER", "Tester")
    end
end

local function DecodeUpload()
    local parts = {}
    local total
    for _, message in ipairs(sent) do
        local part, count, hex = message.message:match("^u\t(%d+)\t(%d+)\t(%x*)$")
        if part then
            parts[tonumber(part)] = hex
            total = tonumber(count)
        end
    end
    wipe(sent)
    if not total then
        return nil
    end
    local reader = CoACompat.NewReader(CoACompat.HexToBytes(table.concat(parts, "", 1, total)))
    local list = {}
    for _ = 1, reader:U32() do
        local id, rank = reader:U32(), reader:U32()
        reader:U32(); reader:U8(); reader:U32(); reader:U32()
        list[#list + 1] = id .. ":" .. rank
    end
    Equal(reader:Remaining(), 0, "upload has no trailing bytes")
    table.sort(list)
    return table.concat(list, " ")
end

local fired = {}
local listener = CreateFrame("Frame")
listener:SetScript("OnEvent", function(self, event, ...)
    fired[#fired + 1] = { event = event, args = { ... } }
end)
for _, event in ipairs({ "ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED", "CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED",
                         "CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT", "ASCENSION_KNOWN_ENTRIES_UPDATED" }) do
    listener:RegisterEvent(event)
end
listener:RegisterEvent("PLAYER_LOGIN")

local function FiredCount(event)
    local count = 0
    for _, item in ipairs(fired) do
        if item.event == event then
            count = count + 1
        end
    end
    return count
end

local CA = C_CharacterAdvancement

------------------------------------------------------------------------------------------------------
-- Events.
------------------------------------------------------------------------------------------------------

Check(stockEvents[listener] and stockEvents[listener].PLAYER_LOGIN, "stock events reach the client")
Check(not (stockEvents[listener] and stockEvents[listener].CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED),
    "custom events stay in the layer")
Check(listener:IsEventRegistered("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED"), "custom event registered")
local button = CreateFrame("Button")
button:RegisterEvent("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED")
button:UnregisterEvent("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED")
Check(not CoACompat.IsRegistered(button, "CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED"), "custom event unregistered")

------------------------------------------------------------------------------------------------------
-- Before the server's state.
------------------------------------------------------------------------------------------------------

Check(not CA.IsPendingBuildAvailable(), "no state before the server sends it")
Equal(CA.GetActiveChrSpec(), nil, "no spec before the state")

-- Active slot.
Deliver("A", HexU32(2) .. HexU32(20))
Equal(CA.GetActiveSpecID(), 3, "active slot, 1-based")
Equal(FiredCount("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED"), 1, "slot change fires")

-- Credits.
Deliver("C", "01" .. HexU32(4))
Equal(CA_GetCreditAmount(1), 4, "reset credits")

-- Known entries, split into several parts.
Deliver("K", Known({ { 100, 1 }, { 10, 1 } }), 16)
Check(CA.IsPendingBuildAvailable(), "state loaded")
Equal(CA.GetActiveChrSpec(), 1, "spec from its identity entry")
Check(CA.IsKnownID(10) and not CA.IsKnownID(11), "known entries")
Equal(CA.GetRemainingAE(), 4, "remaining class points at level 10")
Equal(CA.GetRemainingTE(), 3, "remaining spec points at level 10")
Equal(select(2, CA.GetTalentRankByID(10)), 2, "max rank")

------------------------------------------------------------------------------------------------------
-- The pending build.
------------------------------------------------------------------------------------------------------

local ok, reason = CA.CanAddByEntryID(11, 1)
Check(not ok and reason == "CA_LEARN_NOT_ENOUGH_INVESTED_AE", "tab gate: " .. tostring(reason))
Check(not CA.MeetsInvestmentForAddByEntryID(11), "gate not met")
Check(CA.AddByEntryID(10, 1), "add rank 2")
Equal(CA.GetPendingRankByEntryID(10), 2, "pending rank")
Check(CA.CanAddByEntryID(11, 1), "gate met after rank 2")
Check(CA.AddByEntryID(11, 1), "add gated talent")
ok, reason = CA.CanAddByEntryID(10, 1)
Check(not ok and reason == "CA_LEARN_MAX_RANK", "max rank: " .. tostring(reason))
ok, reason = CA.CanAddByEntryID(21, 1)
Check(not ok and reason == "CA_LEARN_WRONG_SPEC", "other spec: " .. tostring(reason))
ok, reason = CA.CanAddByEntryID(40, 1)
Check(not ok and reason == "CA_LEARN_BAD_ABILITY", "disabled entry: " .. tostring(reason))
ok, reason = CA.CanAddByEntryID(100, 1)
Check(not ok, "free automatic entries cannot be added")

for _ = 1, 3 do
    CA.AddByEntryID(20, 1)
end
Equal(CA.GetPendingRemainingTE(), 0, "spec points spent")
ok, reason = CA.CanAddByEntryID(20, 1)
Check(not ok and reason == "CA_LEARN_MAX_RANK", "spec talent max: " .. tostring(reason))
Equal(CA.GetPendingRemainingAE(), 2, "class points after rank 2 and the gated talent")
Equal(CA.GetPendingTabTEInvestment("Barbarian", "Brutality"), 3, "tab investment by CoA names")

ok, reason = CA.CanRemoveByEntryID(10)
Check(not ok and reason == "CA_UNLEARN_INVESTMENT", "removal keeps gates: " .. tostring(reason))
Check(CA.CanRemoveByEntryID(11), "the gated talent can be removed")

-- Free choices replace each other.
Check(CA.AddByEntryID(30, 1), "choose 30")
Check(CA.AddByEntryID(31, 1), "choose 31")
Equal(CA.GetPendingRankByEntryID(30), 0, "the other choice is dropped")

Check(CA.IsPending(), "pending")
Check(CA.CanApplyPendingBuild(), "can apply")
Check(FiredCount("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED") > 5, "pending updates fire")

-- Search.
CA.SetFilteredEntries("hits", {})
Check(CA.IsFiltered(11) and not CA.IsFiltered(10), "search by description")
CA.SetFilteredEntries("", {})
Check(not CA.IsFiltered(11), "search cleared")

------------------------------------------------------------------------------------------------------
-- Saving.
------------------------------------------------------------------------------------------------------

wipe(sent)
Check(CA.ApplyPendingBuild(), "apply sends")
Equal(DecodeUpload(), "10:2 11:1 20:3 31:1", "uploaded build")

Deliver("K", Known({ { 100, 1 }, { 10, 2 }, { 11, 1 }, { 20, 3 }, { 31, 1 } }))
Deliver("U", CStr("CA_UPDATE_ENTRIES_OK") .. CStr("") .. HexU32(0) .. HexU32(0))
Check(not CA.IsPending(), "nothing pending after the server's answer")
local last = fired[#fired - 1]
Equal(last.event, "CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT", "result event")
Equal(last.args[1], true, "result success")

-- A refusal keeps the pending change.
CA.RemoveByEntryID(11)
CA.ApplyPendingBuild()
wipe(sent)
Deliver("U", CStr("CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE") .. CStr("CA_LEARN_LOW_LEVEL") .. HexU32(11) .. HexU32(1))
Check(CA.IsPending(), "refused change stays pending")
CA.CancelPendingBuild()
Check(not CA.IsPending(), "cancel")

-- Reset all.
CA.ClearPendingBuild(true)
Equal(CA.GetPendingRemainingAE(), 5, "cleared class tree")
Equal(CA.GetPendingRemainingTE(), 3, "cleared spec tree")
CA.CancelPendingBuild()
CA.ClearPendingBuildByTab("Barbarian", "Brutality", true)
Equal(CA.GetPendingRankByEntryID(20), 0, "tab reset clears its tab")
Equal(CA.GetPendingRankByEntryID(10), 2, "tab reset keeps the other tab")
CA.CancelPendingBuild()

------------------------------------------------------------------------------------------------------
-- Specializations.
------------------------------------------------------------------------------------------------------

Check(not CA.CanSwitchActiveChrSpec(1), "cannot switch to the active spec")
Check(CA.CanSwitchActiveChrSpec(2), "can switch to another spec")
player.level = 9
Check(not CA.CanSwitchActiveChrSpec(2), "spec identity needs its level")
player.level = 10
wipe(sent)
Check(CA.SwitchActiveChrSpec(2), "switch sends")
Equal(DecodeUpload(), "10:2 11:1 200:1 31:1 40:1", "switch uploads the class tree, the new identity and its talent")
local before = FiredCount("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED")
Deliver("K", Known({ { 200, 1 }, { 10, 2 }, { 11, 1 }, { 31, 1 } }))
Equal(CA.GetActiveChrSpec(), 2, "new spec")
Equal(FiredCount("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED"), before + 1, "spec change fires")

-- Resetting keeps the active spec's signature talent (40).
Deliver("K", Known({ { 200, 1 }, { 10, 1 }, { 40, 1 }, { 21, 1 } }))
CA.ClearPendingBuild(true)
Equal(CA.GetPendingRankByEntryID(40), 1, "reset keeps the signature talent")
Equal(CA.GetPendingRankByEntryID(10), 0, "reset clears the rest")
CA.CancelPendingBuild()

-- Prices: nothing up to level 10, then per talent left out (signature talents are free).
player.level = 13
CA.ClearPendingBuildByTab("Barbarian", "Tactics", true)
local canApply, _, _, _, _, marksCost, goldCost = CA.CanApplyPendingBuild()
Check(not canApply and goldCost == 104 and marksCost == 0, "price at level 13, not enough money")
money = 104
canApply, _, _, _, _, marksCost, goldCost = CA.CanApplyPendingBuild()
Check(canApply and goldCost == 104, "price at level 13, enough money")
CA.CancelPendingBuild()
wipe(sent)
Check(CA.SwitchActiveChrSpec(1), "switch asks")
Equal(#sent, 0, "nothing sent before the answer")
Equal(popups[#popups].which .. popups[#popups].b, "COA_COMPAT_SWITCH_SPEC104c", "switch price")
StaticPopupDialogs.COA_COMPAT_SWITCH_SPEC.OnAccept(nil, popups[#popups].data)
Check(#sent > 0, "sent after the answer")
money, sent = 103, {}
Check(not CA.SwitchActiveChrSpec(1) and #sent == 0, "a switch the player cannot pay is not sent")
Check(UIErrorsFrame.messages[#UIErrorsFrame.messages]:find("104c", 1, true), "and says the price")
player.level = 10

-- Links: 51 and 52 (a choice) under 50; 53 under both halves.
Deliver("K", Known({ { 200, 1 }, { 40, 1 } }))
Check(not CA.CanAddByEntryID(53, 1), "a linked talent needs one above it")
ok, reason = CA.CanAddByEntryID(51, 1)
Check(not ok and reason == "CA_LEARN_MISSING_CONNECTED_ENTRIES", "missing link: " .. tostring(reason))
Check(not CA.IsConnectionAllowed(50, 51), "arrow is dark")
Check(CA.AddByEntryID(50, 1), "the top row has no link")
Check(CA.IsConnectionAllowed(50, 51), "arrow is lit")
Check(CA.AddByEntryID(52, 1) and CA.AddByEntryID(53, 1), "one half of a choice is enough")
Check(CA.IsConnectionAllowed(51, 53), "arrow from a choice is lit by its other half")
ok, reason = CA.CanRemoveByEntryID(50)
Check(not ok and reason == "CA_UNLEARN_MISSING_CONNECTED_ENTRIES", "removal keeps links: " .. tostring(reason))
Check(CA.CanRemoveByEntryID(53), "the lowest talent can be removed")
Check(CA.CanApplyPendingBuild(), "linked build can be saved")
CA.CancelPendingBuild()
-- A choice: the second half replaces the first, at no extra point.
Deliver("K", Known({ { 50, 1 } }))
Check(CA.AddByEntryID(51, 1) and CA.AddByEntryID(53, 1), "first half and a talent under it")
Check(CA.AddByEntryID(52, 1), "the other half can be picked instead")
Equal(CA.GetPendingRankByEntryID(51), 0, "the first half goes")
Equal(CA.GetPendingRankByEntryID(52), 1, "the second half stays")
Check(CA.CanApplyPendingBuild(), "a swapped choice can be saved")
CA.CancelPendingBuild()
Deliver("K", Known({ { 50, 1 }, { 51, 1 } }))
Check(CA.AddByEntryID(52, 1), "a saved half can be swapped")
Equal(CA.GetPendingRankByEntryID(51), 0, "the saved half goes")
-- A talent linked to only one half keeps that half.
CoACompat.Data.Entries[53].ConnectedNodes = { 51 }
CA.CancelPendingBuild()
Deliver("K", Known({ { 50, 1 }, { 51, 1 }, { 53, 1 } }))
ok, reason = CA.CanAddByEntryID(52, 1)
Check(not ok, "a half that another talent needs stays")
Equal(reason, "CA_LEARN_GROUP", "reason")
CoACompat.Data.Entries[53].ConnectedNodes = { 51, 52 }
-- Both halves saved before this rule: nothing breaks, and one can be dropped.
CA.CancelPendingBuild()
Deliver("K", Known({ { 50, 1 }, { 51, 1 }, { 52, 1 } }))
Check(CA.CanRemoveByEntryID(51) and CA.RemoveByEntryID(51) and CA.CanApplyPendingBuild(), "a doubled choice can be fixed")

-- A new level redraws the window with its points.
for _, event in ipairs({ "PLAYER_LEVEL_UP", "UNIT_LEVEL" }) do
    local before = FiredCount("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED")
    for frame, events in pairs(stockEvents) do
        if events[event] and frame.scripts.OnEvent then
            frame.scripts.OnEvent(frame, event, event == "UNIT_LEVEL" and "player" or 11)
        end
    end
    Equal(FiredCount("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED"), before + 1, event .. " redraws the window")
end

CA.CancelPendingBuild()
-- An automatic entry at the top of a tree counts once its own conditions are met.
Deliver("K", Known({ { 200, 1 }, { 40, 1 } }))
Check(CA.CanAddByEntryID(55, 1) and CA.IsConnectionAllowed(54, 55), "automatic entry above")
Deliver("K", Known({ { 200, 1 } }))
Check(not CA.CanAddByEntryID(55, 1), "automatic entry without its condition")
-- A build saved without its links still works and can be changed.
Deliver("K", Known({ { 200, 1 }, { 40, 1 }, { 53, 1 } }))
Check(CA.AddByEntryID(50, 1) and CA.CanApplyPendingBuild(), "old build can be saved")
CA.CancelPendingBuild()
Check(CA.CanRemoveByEntryID(53), "old build can drop the talent")

-- Tooltips: the client's function for known spells, a link for the others.
wipe(shown)
GameTooltip:SetSpellByID(1010)
GameTooltip:SetSpellByID(5001)
Equal(table.concat(shown, ","), "native 1010,spell:5001", "spell tooltips")

------------------------------------------------------------------------------------------------------
-- Entries and spec info.
------------------------------------------------------------------------------------------------------

local all = CA.GetAllEntries()
Equal(#all, 15, "all entries")
all[1].Class = "BARBARIAN"
Equal(CA.GetEntryByInternalID(all[1].ID).Class, "Barbarian", "GetAllEntries hands out copies")
Equal(CA.GetEntryBySpellID(2011).ID, 20, "entry by rank spell")
Equal(CA.GetInternalID(1110), 11, "internal id by spell")
Check(CA.IsTalentSpellID(1110) and not CA.IsTalentSpellID(1000), "talent spell ids")
Equal(CA.GetAbilityEssenceCost(1010), 1, "AE cost by spell")
Equal(CA.GetTalentEssenceCost(2010), 1, "TE cost by spell")

local specs = C_ClassInfo.GetAllSpecs("BARBARIAN")
Equal(table.concat(specs, ","), "TACTICS,BRUTALITY", "specs by sort order")
Equal(C_ClassInfo.GetSpecInfo("BARBARIAN", "BRUTALITY").ID, 1, "spec info")
Equal(C_ClassInfo.GetSpecInfoByID(2).Spec, "TACTICS", "spec info by id")
Equal(#C_ClassInfo.GetSpecInfoByID(2).PrimaryStats, 0, "spec lists default to empty")
Equal(C_ClassInfo.GetClassBySpecName("TACTICS"), "BARBARIAN", "class by spec")

------------------------------------------------------------------------------------------------------
-- Stubs and strings.
------------------------------------------------------------------------------------------------------

Equal(C_MythicPlus.AnythingAtAll(), nil, "unknown namespaces answer nothing")
local ae, te = C_BuildEditor.GetEssenceForLevel(20)
Check(ae == 9 and te == 7, "essence for level")
Equal(C_BuildCreator.GetNumBuilds(), 0, "no builds")
Equal(C_Realm.IsDevelopment(), false, "not a development realm")
Equal(#SPEC_SWAP_SPELLS, 20, "slot spells")
Equal(IS_SPEC_SWAP_SPELL[84896], 20, "slot spell index")
Check(type(CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE) == "string", "reason strings")

-- Unlearn all asks the server.
wipe(sent)
CA.UnlearnAllTalents()
Equal(sent[1] and sent[1].message, "r", "unlearn all")
Equal(sent[1] and sent[1].target, "Tester", "whispered to oneself")

-- Each tree gets its own entries (40 is disabled), with a connection list to walk.
Equal(#CA.GetEntriesByClass("Barbarian", "Class", false), 8, "class tree entries")
Equal(#CA.GetEntriesByClass("BARBARIAN", "Brutality", false), 2, "spec tree entries")
Equal(#CA.GetEntriesByClass("Barbarian"), 14, "all entries of the class")
Equal(#CA.GetEntriesByClass("Barbarian", "Class", true), 9, "class tree with hidden entries")
Equal(type(CA.GetEntriesByClass("Barbarian")[1].ConnectedNodes), "table", "connections default to none")

Equal(#errors, 0, "no errors from handlers: " .. tostring(errors[1]))

if failures > 0 then
    print(failures .. " check(s) failed")
    os.exit(1)
end
print("OK")
