-- CoA talent window compatibility layer: the class buttons beside the raid window (Blizzard_RaidUI, loaded with the
-- first raid). It gives each class of CLASS_SORT_ORDER the button of its place, but has ten: the eleventh class took the
-- pets' button, and from the fourteenth on there is none, which raised an error at every change of the raid.
-- Here the stock classes keep buttons 1 to 10, pets, main tank and main assist 11 to 13, and the other classes get new
-- ones. 24 and more don't fit, so only the classes in the raid are shown.

local Compat = CoACompat
local STOCK = { "WARRIOR", "DEATHKNIGHT", "PALADIN", "PRIEST", "SHAMAN", "DRUID", "ROGUE", "MAGE", "WARLOCK", "HUNTER" }
local STOCK_SHEET = "Interface\\Glues\\CharacterCreate\\UI-CharacterCreate-Classes"
local OTHERS = { PETS = "UI-RaidFrame-Pets", MAINTANK = "UI-RaidFrame-MainTank", MAINASSIST = "UI-RaidFrame-MainAssist" }
local FIRST_OTHER, LAST_OTHER = 11, 13
local PER_COLUMN = 13
local SPACING_X, SPACING_Y = 40, 30

local slots = {} -- button number -> class token

local function SetIcon(number, file, coords)
    local icon = _G["RaidClassButton" .. number .. "IconTexture"]
    icon:SetTexture(file)
    icon:SetTexCoord(coords[1], coords[2], coords[3], coords[4])
end

-- From the bottom up: main assist, main tank, pets, then the classes that are in the raid.
local function Layout()
    local inRaid = GetNumRaidMembers() > 0
    local place = 0
    local function Put(button, shown)
        if not shown then
            button:Hide()
            return
        end
        button:ClearAllPoints()
        button:SetPoint("BOTTOMLEFT", RaidFrame, "BOTTOMRIGHT", -36 + math.floor(place / PER_COLUMN) * SPACING_X,
            95 + place % PER_COLUMN * SPACING_Y)
        button:Show()
        place = place + 1
    end
    for number = LAST_OTHER, FIRST_OTHER, -1 do
        Put(_G["RaidClassButton" .. number], inRaid)
    end
    for number = MAX_RAID_CLASS_BUTTONS, 1, -1 do
        if slots[number] then
            local button = _G["RaidClassButton" .. number]
            Put(button, inRaid and (button.count or 0) > 0)
        end
    end
end

local function SetUp()
    local numbers = {}
    for number, token in ipairs(STOCK) do
        numbers[token] = number
        slots[number] = token
    end
    local last = LAST_OTHER
    for _, token in ipairs(CLASS_SORT_ORDER) do
        if not numbers[token] then
            last = last + 1
            numbers[token] = last
            slots[last] = token
        end
    end
    for token, number in pairs(numbers) do
        local button = _G["RaidClassButton" .. number]
            or CreateFrame("Button", "RaidClassButton" .. number, RaidFrame, "RaidClassButtonTemplate", number)
        local file, coords = STOCK_SHEET, number <= #STOCK and CLASS_ICON_TCOORDS and CLASS_ICON_TCOORDS[token]
        if not coords then
            file, coords = Compat.ClassIcon(token)
        end
        file, coords = file or "Interface\\Icons\\INV_Misc_QuestionMark", coords or { 0, 1, 0, 1 }
        RAID_CLASS_BUTTONS[token] = { button = number, coords = coords }
        RAID_SUBGROUP_LISTS[token] = RAID_SUBGROUP_LISTS[token] or {}
        button.class, button.count = token, 0
        SetIcon(number, file, coords)
    end
    for token, file in pairs(OTHERS) do
        local number = RAID_CLASS_BUTTONS[token].button
        RAID_SUBGROUP_LISTS[token] = RAID_SUBGROUP_LISTS[token] or {}
        _G["RaidClassButton" .. number].class = token
        _G["RaidClassButton" .. number].count = 0
        SetIcon(number, "Interface\\RaidFrame\\" .. file, { 0, 1, 0, 1 })
    end
    MAX_RAID_CLASS_BUTTONS = last
    hooksecurefunc("RaidClassButton_Update", Layout)
end

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("ADDON_LOADED")
watcher:SetScript("OnEvent", function(self, _, addon)
    if addon == "Blizzard_RaidUI" then
        self:UnregisterEvent("ADDON_LOADED")
        SetUp()
    end
end)
