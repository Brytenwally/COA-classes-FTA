-- CoA talent window compatibility layer: the window's host frame and how it opens.
--
-- On CoA the talent window (CoATalentFrame) is a tab of "Collections", a frame that also hosts systems
-- FTA does not have (vanity, wardrobe, Mystic Enchants). This is a plain stand-in with the same name:
-- CoATalentFrame's XML names it as its parent, so it must exist before CoA's files load.
-- The talent key and the talent micro button open it for the CoA classes; stock classes keep the stock
-- talent frame.

local Compat = CoACompat

local host = CreateFrame("Frame", "Collections", UIParent)
host:SetSize(784, 512)
host:SetPoint("CENTER", 0, 30)
host:SetFrameStrata("DIALOG")
host:SetClampedToScreen(true)
host:SetMovable(true)
host:EnableMouse(true)
host:RegisterForDrag("LeftButton")
host:SetScript("OnDragStart", host.StartMoving)
host:SetScript("OnDragStop", host.StopMovingOrSizing)
host:Hide()
table.insert(UISpecialFrames, "Collections")

-- The ChrClasses ids of the CoA classes (12 to 32).
function Compat.IsCoAClass(unit)
    local _, classFile = UnitClass(unit or "player")
    local data = Compat.Data
    if not data or not classFile then
        return false
    end
    for _, row in pairs(data.ClassTypes) do
        if row.Token == classFile then
            return true
        end
    end
    return false
end

local function Panel()
    return CoATalentFrame
end

host:SetScript("OnShow", function(self)
    local panel = Panel()
    if panel then
        panel:ClearAllPoints()
        panel:SetPoint("TOPLEFT", self, "TOPLEFT")
        local width, height = panel:GetSize()
        if width and width > 0 and height and height > 0 then
            self:SetSize(width, height)
        end
        panel:Show()
    end
    if TalentMicroButton and SetButtonPulse then
        SetButtonPulse(TalentMicroButton, 0, 1) -- stops the blinking that a new level starts
    end
    PlaySound("igCharacterInfoOpen")
    if UpdateMicroButtons then
        UpdateMicroButtons()
    end
end)

host:SetScript("OnHide", function(self)
    local panel = Panel()
    if panel then
        panel:Hide()
    end
    PlaySound("igCharacterInfoClose")
    if UpdateMicroButtons then
        UpdateMicroButtons()
    end
end)

-- Combat closes it, as on CoA.
host:RegisterEvent("PLAYER_REGEN_DISABLED")
host:SetScript("OnEvent", function(self)
    self:Hide()
end)

function Compat.ToggleTalents()
    if host:IsShown() then
        host:Hide()
    else
        host:Show()
    end
end

-- ToggleTalentFrame (UIParent.lua) is what the talent key binding and the micro button call.
local stockToggleTalentFrame = ToggleTalentFrame
function ToggleTalentFrame(...)
    if Compat.IsCoAClass("player") and Panel() then
        return Compat.ToggleTalents()
    end
    if stockToggleTalentFrame then
        return stockToggleTalentFrame(...)
    end
end

-- The micro button's XML holds the stock function itself, taken before the replacement above: point it here.
if TalentMicroButton then
    TalentMicroButton:SetScript("OnClick", function()
        ToggleTalentFrame()
    end)
    -- Pressed while the window is open, as with the stock one.
    hooksecurefunc("UpdateMicroButtons", function()
        if host:IsShown() then
            TalentMicroButton:SetButtonState("PUSHED", 1)
        end
    end)
end

-- CoA classes have no glyphs. The glyph page is a tab of the stock talent window, which also opens by itself in a
-- few cases (a talent wipe, the glyph key): for these classes neither window is loaded at all.
for _, name in ipairs({ "TalentFrame_LoadUI", "GlyphFrame_LoadUI", "ToggleGlyphFrame" }) do
    local stock = _G[name]
    _G[name] = function(...)
        if stock and not Compat.IsCoAClass("player") then
            return stock(...)
        end
    end
end

-- USE_GLYPH: a glyph item was used and the cursor waits for a socket.
local stockOpenGlyphFrame = OpenGlyphFrame
function OpenGlyphFrame(...)
    if Compat.IsCoAClass("player") then
        SpellStopTargeting()
        UIErrorsFrame:AddMessage(COA_COMPAT_NO_GLYPHS, 1, 0.1, 0.1)
    elseif stockOpenGlyphFrame then
        return stockOpenGlyphFrame(...)
    end
end

-- FTA's ExtraGlyphSlots addon: its button hangs on the stock talent window, so only its command and its level 70
-- message are left to silence.
local glyphAddon = CreateFrame("Frame")
glyphAddon:RegisterEvent("PLAYER_LOGIN")
glyphAddon:SetScript("OnEvent", function()
    local addon = ExtraGlyphSlots
    if type(addon) ~= "table" or not addon.TogglePanel or not Compat.IsCoAClass("player") then
        return
    end
    addon:UnregisterAllEvents()
    addon.ShowPanel = function()
        UIErrorsFrame:AddMessage(COA_COMPAT_NO_GLYPHS, 1, 0.1, 0.1)
    end
    addon.TogglePanel = addon.ShowPanel
    if addon.frame then
        addon.frame:Hide()
    end
end)

SLASH_COATALENTS1 = "/coatalents"
SlashCmdList["COATALENTS"] = function()
    Compat.ToggleTalents()
end
