-- CoA talent window compatibility layer: what CoA's class resource displays need (Insanity, Heat and Embers,
-- Solar Power, the Necromancer's minion bar, ...). The displays themselves are CoA's files, added to the patch by
-- tools/ui-port/uipatch.py; they read the stacks of auras the server puts on the player.
--
-- Here: their settings (kept between sessions), the highest stack count of an aura, whether a spell or talent is
-- known, the refresh when talents change, and the buttons of the minion bar.

local Compat = CoACompat
local CA = C_CharacterAdvancement

------------------------------------------------------------------------------------------------------
-- Settings. CoA's client keeps its own console variables; here they are registered with CoA's defaults and
-- kept in the saved variable CoACompatSettings (one set for the account, the minion bar's per character).
------------------------------------------------------------------------------------------------------

local ACCOUNT_SETTINGS = {
    SpellActivationOverlayEnabled = "1",
    SpellActivationOverlayAlpha = "0.8",
    coaResourceLocked = "1",
    coaResourceSize = "3",
    coaResourceBarLocked = "1",
    coaResourceBarSize = "3",
    coaResourceBarShowText = "0",
}
local CHARACTER_SETTINGS = {}
for index = 1, 6 do
    CHARACTER_SETTINGS["COA_MULTICAST" .. index] = "0"
end

local settingOf = {} -- lower-case name -> { name, per character }
for name, default in pairs(ACCOUNT_SETTINGS) do
    pcall(RegisterCVar, name, default)
    settingOf[name:lower()] = { name, false }
end
for name, default in pairs(CHARACTER_SETTINGS) do
    pcall(RegisterCVar, name, default)
    settingOf[name:lower()] = { name, true }
end

CoACompatSettings = CoACompatSettings or {}
if RegisterForSave then
    RegisterForSave("CoACompatSettings")
end

local function SettingsTable(perCharacter)
    local key = "account"
    if perCharacter then
        key = (UnitName("player") or "") .. "-" .. (GetRealmName() or "")
    end
    CoACompatSettings[key] = CoACompatSettings[key] or {}
    return CoACompatSettings[key]
end

local restoring = false
hooksecurefunc("SetCVar", function(name, value)
    local setting = not restoring and name and settingOf[tostring(name):lower()]
    if setting then
        SettingsTable(setting[2])[setting[1]] = tostring(value == nil and "0" or value)
    end
end)

local DISPLAYS = { "CoAResourceSegmentBar", "CoAResourceBar", "CoAResourceOrb", "CoAMultiCastActionBarFrame" }

local function PutSettingsBack()
    restoring = true
    for _, setting in pairs(settingOf) do
        local value = SettingsTable(setting[2])[setting[1]]
        if value ~= nil then
            pcall(SetCVar, setting[1], value)
        end
    end
    restoring = false
end

function Compat.RestoreResourceSettings()
    -- Apart from the rest: values from a saved file must not make the minion bar's buttons insecure.
    securecall(PutSettingsBack)
    for _, name in ipairs(DISPLAYS) do
        local display = _G[name]
        if display and display.LoadCVars and display.cvarLocked then
            display:LoadCVars()
        end
        if display and display.RestorePosition then
            display:RestorePosition()
        end
    end
end

------------------------------------------------------------------------------------------------------
-- Known spells and talents.
------------------------------------------------------------------------------------------------------

local lineKnown = {} -- spell id -> boolean, until spells or talents change
local rankKnown = {}

local function NativeKnown(spellID)
    local ok, known = pcall(IsSpellKnown, spellID)
    return ok and known and true or false
end

-- A talent entry of this spell, as (entry, learned rank).
local function TalentOf(spellID)
    local id = CA.GetInternalID(spellID)
    local entry = id and Compat.Data and Compat.Data.Entries[id]
    if entry then
        return entry, CA.GetTalentRankByID(id) or 0
    end
end

-- Exactly this rank.
function Compat.IsSpellRankKnown(spellID)
    if rankKnown[spellID] == nil then
        local entry, rank = TalentOf(spellID)
        if entry then
            rankKnown[spellID] = entry.Spells ~= nil and entry.Spells[rank] == spellID
        else
            rankKnown[spellID] = NativeKnown(spellID)
        end
    end
    return rankKnown[spellID]
end

local function InSpellBook(name)
    local index = 1
    while true do
        local known = GetSpellName(index, BOOKTYPE_SPELL)
        if not known then
            return false
        end
        if known == name then
            return true
        end
        index = index + 1
    end
end

-- This spell or another rank of it. The server replaces a rank by the next one, so the client forgets the first
-- rank, which is the one CoA's files ask for.
function Compat.IsSpellLineKnown(spellID)
    if not spellID then
        return false
    end
    if lineKnown[spellID] == nil then
        local known = NativeKnown(spellID)
        if not known then
            local entry, rank = TalentOf(spellID)
            known = entry ~= nil and rank > 0
        end
        if not known then
            local name = GetSpellInfo(spellID)
            known = name ~= nil and InSpellBook(name)
        end
        lineKnown[spellID] = known
    end
    return lineKnown[spellID]
end

-- The most stacks an aura can have. CoACompat.SpellStacks is written by uipatch.py from Spell.dbc:
-- [aura] = { stacks, spell, extra stacks while it is known, spell, extra, ... }.
if GetSpellMaxStack == nil then
    function GetSpellMaxStack(spellID)
        local row = Compat.SpellStacks and Compat.SpellStacks[spellID]
        if not row then
            return 1
        end
        local stacks = row[1]
        for index = 2, #row, 2 do
            if Compat.IsSpellRankKnown(row[index]) then
                stacks = stacks + row[index + 1]
            end
        end
        return math.max(stacks, 1)
    end
end

-- An aura of the player by spell id, as UnitAura returns it. The server decides whether an aura counts as buff or
-- debuff, so both lists are searched.
function Compat.GetPlayerAura(unit, spellID)
    for _, list in ipairs({ UnitBuff, UnitDebuff }) do
        local index = 1
        while list(unit, index) do
            if select(11, list(unit, index)) == spellID then
                return list(unit, index)
            end
            index = index + 1
        end
    end
end

-- CoA's client tells the displays when spells or talents change.
local watcher = CreateFrame("Frame")
for _, event in ipairs({
    "VARIABLES_LOADED", "SPELLS_CHANGED", "LEARNED_SPELL_IN_TAB", "PLAYER_LEVEL_UP",
    "ASCENSION_KNOWN_ENTRIES_UPDATED", "ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED",
}) do
    watcher:RegisterEvent(event)
end
watcher:SetScript("OnEvent", function(self, event)
    if event == "VARIABLES_LOADED" then
        Compat.RestoreResourceSettings()
        return
    end
    wipe(lineKnown)
    wipe(rankKnown)
    if C_Hook and C_Hook.SendEvent then
        C_Hook:SendEvent("ASCENSION_SPELLS_UPDATED")
    end
end)

------------------------------------------------------------------------------------------------------
-- The minion bar's buttons. CoA builds them on its extra action button, which belongs to a system FTA does not
-- have: this one casts a spell and shows its icon, cooldown and tooltip. Template: CoACompat_Templates.xml.
------------------------------------------------------------------------------------------------------

if ExtraActionButtonMixin == nil then
    ExtraActionButtonMixin = {}
    local Button = ExtraActionButtonMixin
    local function Still() end

    function Button:OnLoad()
        self.NormalTexture = self:GetNormalTexture()
        self.FadeIn = { Play = Still }
        self.FadeOut = { Play = Still }
        self.wait = 0
    end

    function Button:SetAction(_, name, spellID)
        if not name or not spellID then
            return
        end
        self.actionID = spellID
        self.actionName = name
        self:SetAttribute("type", "spell")
        self:SetAttribute("spell", name) -- by name: the highest rank
        self.Icon:SetTexture((select(3, GetSpellInfo(spellID))))
    end

    function Button:ClearAction()
        self.actionID = nil
        self.actionName = nil
        self:SetAttribute("type", nil)
        self:SetAttribute("spell", nil)
        self.Cooldown:Hide()
    end

    function Button:GetAction()
        return self.actionID
    end

    function Button:HasAction()
        return self.actionID ~= nil
    end

    function Button:OnClick(button)
        SecureActionButton_OnClick(self, button)
        self:SetChecked(false)
    end

    function Button:OnUpdate(elapsed)
        self.wait = self.wait - elapsed
        if self.wait > 0 then
            return
        end
        self.wait = 0.1
        if not self.actionName then
            self.Icon:SetVertexColor(1, 1, 1)
            return
        end
        local start, duration, enable = GetSpellCooldown(self.actionName)
        if start and start > 0 and duration > 0 and enable == 1 then
            if self.cooldownStart ~= start or not self.Cooldown:IsShown() then
                self.cooldownStart = start
                self.Cooldown:SetCooldown(start, duration)
                self.Cooldown:Show()
            end
        else
            self.cooldownStart = nil
            self.Cooldown:Hide()
        end
        if IsUsableSpell(self.actionName) then
            self.Icon:SetVertexColor(1, 1, 1)
        else
            self.Icon:SetVertexColor(0.4, 0.4, 0.4)
        end
    end

    function Button:OnEnter()
        if self.actionID then
            GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
            GameTooltip:SetHyperlink("spell:" .. self.actionID)
            GameTooltip:Show()
        end
    end

    function Button:OnLeave()
        GameTooltip:Hide()
    end
end

-- Texts CoA's client has in its own tables.
ALWAYS_SHOW_TEXT = ALWAYS_SHOW_TEXT or "Always show text"
RESET_POSITION = RESET_POSITION or "Reset position"

------------------------------------------------------------------------------------------------------
-- The second resource, in the small bar under the player's mana (the one that shows a druid's mana in a form).
-- FTA's file only ever shows mana there. CoA's AlternatePowerBar.lua takes the resource from a table by class,
-- CLASS_ALTERNATE_POWERS; the Necromancer and the Venomancer are in it with mana, which FTA's bar does already.
-- One addition: while the second resource is the main one (a form), the bar shows mana instead of nothing.
------------------------------------------------------------------------------------------------------

local SECOND_POWER = { WITCHHUNTER = "RAGE", STARCALLER = "ENERGY", WILDWALKER = "RAGE" } -- WILDWALKER: Primalist
local POWER_INDEX = { MANA = 0, RAGE = 1, ENERGY = 3 }

local function ShowPower(bar, name)
    if bar.powerName ~= name then
        bar.powerName = name
        bar.powerIndex = POWER_INDEX[name]
        local color = PowerBarColor[name]
        bar:SetStatusBarColor(color.r, color.g, color.b)
        AlternatePowerBar_UpdateMaxValues(bar)
        AlternatePowerBar_UpdateValue(bar)
    end
end

local secondPower = SECOND_POWER[select(2, UnitClass("player"))]
if secondPower and PlayerFrameAlternateManaBar then
    PlayerFrameAlternateManaBar:RegisterEvent("UNIT_MAX" .. secondPower)

    -- FTA's function shows the bar, unless its resource is the main one or has no maximum.
    local update = AlternatePowerBar_UpdatePowerType
    function AlternatePowerBar_UpdatePowerType(bar)
        local isMain = UnitPowerType(bar:GetParent().unit) == POWER_INDEX[secondPower]
        ShowPower(bar, isMain and "MANA" or secondPower)
        update(bar)
    end

    -- FTA's handler knows UNIT_MAXMANA only. (The value itself is read on every frame.)
    hooksecurefunc("AlternatePowerBar_OnEvent", function(bar, event, unit)
        if event == "UNIT_MAX" .. bar.powerName and unit == bar:GetParent().unit then
            AlternatePowerBar_UpdateMaxValues(bar)
            AlternatePowerBar_UpdatePowerType(bar)
        end
    end)
end
