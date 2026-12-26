-- CoA talent window compatibility layer: the other built-ins of CoA's client.
--
-- A few have a real equivalent on FTA (spell knowledge, descriptions, item info); the rest belong to CoA
-- systems FTA does not have (build creator, Mystic Enchants, mythic+, Wildcard, ...) and answer "nothing".
-- Nothing here replaces a function the client already has.

local Compat = CoACompat

local function Define(name, func)
    if _G[name] == nil then
        _G[name] = func
    end
end

local function Nothing() end

-- A namespace whose missing functions do nothing and return nil.
local function Namespace(name, functions)
    local namespace = _G[name]
    if namespace == nil then
        namespace = {}
        _G[name] = namespace
    end
    for key, func in pairs(functions or {}) do
        if namespace[key] == nil then
            namespace[key] = func
        end
    end
    local meta = getmetatable(namespace)
    if not meta then
        setmetatable(namespace, { __index = function()
            return Nothing
        end })
    end
    return namespace
end
Compat.Namespace = Namespace

------------------------------------------------------------------------------------------------------
-- Spells.
------------------------------------------------------------------------------------------------------

local knownSpells -- "name\001rank" -> true, rebuilt on SPELLS_CHANGED

local function RebuildKnownSpells()
    knownSpells = {}
    local index = 1
    while true do
        local name, rank = GetSpellName(index, BOOKTYPE_SPELL)
        if not name then
            break
        end
        knownSpells[name .. "\001" .. (rank or "")] = true
        index = index + 1
    end
end

local spellWatcher = CreateFrame("Frame")
spellWatcher:RegisterEvent("SPELLS_CHANGED")
spellWatcher:RegisterEvent("LEARNED_SPELL_IN_TAB")
spellWatcher:SetScript("OnEvent", function()
    knownSpells = nil
end)

Define("IsSpellIDKnown", function(spellID)
    if not spellID then
        return false
    end
    if IsSpellKnown then
        local ok, known = pcall(IsSpellKnown, spellID)
        if ok and known then
            return true
        end
    end
    local name, rank = GetSpellInfo(spellID)
    if not name then
        return false
    end
    if not knownSpells then
        RebuildKnownSpells()
    end
    return knownSpells[name .. "\001" .. (rank or "")] == true
end)

local scanner = CreateFrame("GameTooltip", "CoACompatScanTooltip", nil, "GameTooltipTemplate")
scanner:SetOwner(WorldFrame, "ANCHOR_NONE")

local function ScanSpell(spellID)
    scanner:ClearLines()
    scanner:SetOwner(WorldFrame, "ANCHOR_NONE")
    local ok = pcall(scanner.SetHyperlink, scanner, "spell:" .. spellID)
    if not ok then
        return nil
    end
    local lines = {}
    for index = 1, scanner:NumLines() do
        local left = _G["CoACompatScanTooltipTextLeft" .. index]
        local right = _G["CoACompatScanTooltipTextRight" .. index]
        lines[index] = {
            left = left and left:GetText(),
            right = right and right:IsShown() and right:GetText() or nil,
        }
    end
    return lines
end

local descriptions = {}
Define("GetSpellDescription", function(spellID)
    if not spellID then
        return nil
    end
    if descriptions[spellID] == nil then
        local lines = ScanSpell(spellID)
        descriptions[spellID] = lines and #lines > 1 and lines[#lines].left or false
    end
    return descriptions[spellID] or nil
end)

-- The client's SetSpellByID only shows spells the player knows (Wow.exe 0x625B90 asks IsSpellKnown's lookup) and
-- leaves the tooltip empty otherwise; CoA's shows every spell, and its talent nodes rely on that.
local nativeSetSpellByID = GameTooltip.SetSpellByID
function GameTooltip:SetSpellByID(spellID, ...)
    if nativeSetSpellByID and (IsSpellKnown(spellID) or IsSpellKnown(spellID, true)) then
        return nativeSetSpellByID(self, spellID, ...)
    end
    return self:SetHyperlink("spell:" .. spellID)
end

local passive = {}
Define("IsPassiveSpellID", function(spellID)
    if not spellID then
        return false
    end
    if passive[spellID] == nil then
        local found = false
        for _, line in ipairs(ScanSpell(spellID) or {}) do
            if line.left == SPELL_PASSIVE or line.right == SPELL_PASSIVE then
                found = true
                break
            end
        end
        passive[spellID] = found
    end
    return passive[spellID]
end)

Define("IsTrainerSpell", function() return false end)
Define("IsSpellHoldToCast", function() return false end)
Define("IsAbsorbSpell", function() return false end)
Define("GetSpellCharges", function() return nil end)
Define("UnitCastingSpellID", function() return nil end)

-- CoA casts the specialization slot spells this way; on FTA they are ordinary spells.
Define("CastSpecialSpell", function(spellID)
    local name = spellID and GetSpellInfo(spellID)
    if name then
        CastSpellByName(name)
    end
end)

------------------------------------------------------------------------------------------------------
-- Items, units, time, realm.
------------------------------------------------------------------------------------------------------

local function ItemID(item)
    if type(item) == "number" then
        return item
    end
    if type(item) == "string" then
        return tonumber(item:match("item:(%d+)") or item)
    end
end

Define("GetItemInfoInstant", function(item)
    local itemID = ItemID(item)
    if not itemID then
        return nil
    end
    local _, _, _, _, _, itemType, itemSubType, _, equipLoc, icon = GetItemInfo(itemID)
    return itemID, itemType, itemSubType, equipLoc, icon
end)
Define("GetItemName", function(item)
    return (GetItemInfo(ItemID(item) or item))
end)
Define("GetItemQuality", function(item)
    return select(3, GetItemInfo(ItemID(item) or item))
end)
Define("GetItemFlavorText", function() return nil end)
Define("GetItemWeaponSpeed", function() return nil end)
Define("GetAuctionItemRequiredLevel", function() return nil end)
Define("UnitAverageItemLevel", function() return 0 end)
Define("GetUnitPrimaryStat", function() return nil end)
Define("GetServerTime", function() return time() end)
Define("GetRealmId", function() return 0 end)
Define("GetRealmMaxLevel", function()
    return MAX_PLAYER_LEVEL_TABLE and MAX_PLAYER_LEVEL_TABLE[GetAccountExpansionLevel()] or 80
end)
Define("GetCustomGameMode", function() return 0 end)
Define("GetActiveMapID", function() return nil end)
Define("GetMapID", function() return nil end)
Define("GetMapName", function() return nil end)
Define("GetCurrentPlayerPosition", function() return nil end)
Define("GetCheckpointsEnabled", function() return false end)
Define("GetLootLockouts", function() return {} end)
Define("GetEncounterDatasForMapAndDifficulty", function() return {} end)
Define("GetGameEventInfo", function() return nil end)
Define("GetQuestLogIndexByID", function() return nil end)
Define("GetTitleForQuestID", function() return nil end)
Define("AddAutoQuestPopUp", Nothing)
Define("GetFriendsMetadata", function() return nil end)
Define("SetFriendsMetadata", Nothing)
Define("IsKnownAddon", function() return false end)
Define("GetJsonCacheCategory", function() return nil end)
Define("DecodeJSON", function() return nil end)
Define("GetCallstackHeight", function() return 0 end)
Define("GetErrorCallstackHeight", function() return 0 end)
Define("OpenAscensionURL", Nothing)
Define("OpenAscensionDBURL", Nothing)

Define("IsKeyDown", function(key)
    if key == "SHIFT" or key == "LSHIFT" or key == "RSHIFT" then
        return IsShiftKeyDown()
    elseif key == "CTRL" or key == "LCTRL" or key == "RCTRL" then
        return IsControlKeyDown()
    elseif key == "ALT" or key == "LALT" or key == "RALT" then
        return IsAltKeyDown()
    end
    return false
end)

-- No clipboard on this client: open the chat box with the text selected, ready to copy.
Define("Internal_CopyToClipboard", function(text)
    if text and ChatFrame_OpenChat then
        ChatFrame_OpenChat(text)
        local editBox = ChatEdit_GetActiveWindow and ChatEdit_GetActiveWindow()
        if editBox then
            editBox:HighlightText()
        end
    end
end)

Define("RegisterSavedCVar", function(name, default)
    if RegisterCVar then
        pcall(RegisterCVar, name, default)
    end
end)

-- CoA keeps some settings in its own .wtf files; here they last for the session.
local customWTF = {}
Define("ReadCustomWTF", function(file)
    return customWTF[file]
end)
Define("WriteCustomWTF", function(file, data)
    customWTF[file] = data
end)

------------------------------------------------------------------------------------------------------
-- Specialization slots: equipment sets and Mystic Enchant presets per slot are CoA features.
------------------------------------------------------------------------------------------------------

Define("GetEquipmentSetIDForSpecialization", function() return nil end)
Define("SetEquipmentSetIDForSpecialization", Nothing)
Define("GetMysticEnchantPresetIDForSpecialization", function() return nil end)
Define("SetMysticEnchantPresetIDForSpecialization", Nothing)
Define("IsBuildDraftModeEnabled", function() return false end)

Define("CA_GetCreditAmount", function(creditType)
    return Compat.State and Compat.State.credits[creditType] or 0
end)

------------------------------------------------------------------------------------------------------
-- Namespaces.
------------------------------------------------------------------------------------------------------

Namespace("C_Realm", {
    IsDevelopment = function() return false end,
    IsLive = function() return true end,
    IsSeasonal = function() return false end,
})

Namespace("C_Config", {
    GetBoolConfig = function() return false end,
    GetIntConfig = function() return 0 end,
    GetRateConfig = function() return 1 end,
})

Namespace("C_Logger", {
    Error = function(message, ...)
        if select("#", ...) > 0 then
            message = string.format(message, ...)
        end
        -- CoA's event hook catches its callbacks' errors and reports them here only. (Notices have no line number.)
        if Compat.LogError and tostring(message):find("%.lua:%d+:") then
            Compat.LogError(message)
        end
        if Compat.debug and DEFAULT_CHAT_FRAME then
            DEFAULT_CHAT_FRAME:AddMessage("|cffff4040CoA:|r " .. tostring(message))
        end
    end,
})

Namespace("C_Wildcard", {
    WillRollStartingAbilities = function() return false end,
})

-- The build creator (CoA's shared builds website) does not exist here: no builds, no results.
local function FireLater(event, ...)
    local args = { ... }
    local count = select("#", ...)
    local frame = CreateFrame("Frame")
    frame:SetScript("OnUpdate", function(self)
        self:SetScript("OnUpdate", nil)
        Compat.Fire(event, unpack(args, 1, count))
    end)
end

Namespace("C_BuildCreator", {
    GetNumBuilds = function() return 0 end,
    GetBuildAtIndex = function() return nil end,
    GetActiveBuild = function() return nil end,
    QueryAllBuilds = function(category)
        FireLater("BUILD_CREATOR_CATEGORY_RESULT", category)
    end,
    ActivateBuild = function() return false end,
    IsUpvotedBuild = function() return false end,
    RateBuild = function() return false end,
    UpdateFilter = function() end,
    GetSpell = function() return nil end,
})

Namespace("C_BuildEditor", {
    GetEssenceForLevel = function(level)
        return Compat.Internal.Budget(level or UnitLevel("player"))
    end,
    DoesBuildHaveSpellID = function() return false end,
    CanSetSpellLevel = function() return false end,
    SetSpellLevel = function() end,
    RemoveSpell = function() end,
})

for _, name in ipairs({
    "C_AccountInfo", "C_Appearance", "C_Aura", "C_BuildDraft", "C_Challenge", "C_Format", "C_LootLockout",
    "C_MysticEnchant", "C_MysticEnchantPreset", "C_MythicPlus", "C_Token", "C_TrialCreator", "C_Tutorial",
    "C_VanityCollection",
}) do
    Namespace(name)
end

-- CoA's reminder that a trainer has a new rank of a known spell, at each level-up. The server teaches the ranks by itself
-- here (CoAClasses.AutoProgression), so there is never one waiting. CoA's C_Spell.lua keeps an existing C_Spell table.
-- Set as a field of _G on purpose: written as a plain or quoted name, uipatch.py takes the layer for C_Spell's home and leaves that file out.
do
    local spells = _G.C_Spell or {}
    _G.C_Spell = spells
    spells.GetMaxLearnableRank = spells.GetMaxLearnableRank or function()
        return nil
    end
end
