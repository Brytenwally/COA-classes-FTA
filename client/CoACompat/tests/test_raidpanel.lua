-- Tests CoACompat_RaidPanel.lua in plain Lua 5.1.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_raidpanel.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"
local raid, handler = 0, nil
CoACompat = { ClassIcon = function(token) return "round-" .. token, { 0, 0.5, 0, 0.5 } end }
CLASS_ICON_TCOORDS = { WARRIOR = { 0, 0.25, 0, 0.25 }, TINKER = { 9, 9, 9, 9 } }
CLASS_SORT_ORDER = { "WARRIOR", "DEATHKNIGHT", "PALADIN", "PRIEST", "SHAMAN", "DRUID", "ROGUE", "MAGE", "WARLOCK",
    "HUNTER" }
for i = 1, 20 do CLASS_SORT_ORDER[10 + i] = "COA" .. i end
CLASS_SORT_ORDER[31] = "TINKER"
MAX_RAID_CLASS_BUTTONS = 13
RAID_CLASS_BUTTONS, RAID_SUBGROUP_LISTS = {}, {}
RaidFrame = {}
function GetNumRaidMembers() return raid end
function hooksecurefunc(name, f)
    local old = _G[name]
    _G[name] = function(...) old(...) f(...) end
end
local function Button(name)
    local b = { ClearAllPoints = function() end, SetPoint = function(s, _, _, _, x, y) s.at = x .. "," .. y end,
        Show = function(s) s.shown = true end, Hide = function(s) s.shown = false end }
    _G[name] = b
    _G[name .. "IconTexture"] = { SetTexture = function(s, file) s.file = file end, SetTexCoord = function(_, a) assert(a) end }
    return b
end
function CreateFrame(kind, name)
    if kind == "Button" then return Button(name) end
    return { RegisterEvent = function() end, UnregisterEvent = function() end, SetScript = function(_, _, f) handler = f end }
end
-- As Blizzard_RaidUI: buttons 1 to 13, one entry for each class.
for i = 1, 13 do Button("RaidClassButton" .. i) end
for i, token in ipairs(CLASS_SORT_ORDER) do RAID_CLASS_BUTTONS[token] = { button = i, coords = CLASS_ICON_TCOORDS[token] } end
for i, token in ipairs({ "PETS", "MAINTANK", "MAINASSIST" }) do RAID_CLASS_BUTTONS[token] = { button = 10 + i, coords = { 0, 1, 0, 1 } } end
function RaidClassButton_Update()
    for token, value in pairs(RAID_CLASS_BUTTONS) do
        _G["RaidClassButton" .. value.button].count = #RAID_SUBGROUP_LISTS[token]
    end
end

dofile(root .. "/CoACompat_RaidPanel.lua")
handler({ UnregisterEvent = function() end }, "ADDON_LOADED", "Blizzard_RaidUI")

local used = {}
for token, value in pairs(RAID_CLASS_BUTTONS) do
    assert(not used[value.button], token .. " shares a button")
    used[value.button] = token
    assert(_G["RaidClassButton" .. value.button] and value.coords and RAID_SUBGROUP_LISTS[token])
end
assert(MAX_RAID_CLASS_BUTTONS == 34 and used[1] == "WARRIOR" and used[11] == "PETS")
assert(RaidClassButton34IconTexture.file == "round-TINKER", "CoA's own icon, not the stock sheet")

raid = 3
RAID_SUBGROUP_LISTS.WARRIOR = { 1 }
RAID_SUBGROUP_LISTS.TINKER = { 2, 3 }
RaidClassButton_Update()
local shown, places = 0, {}
for i = 1, 34 do
    local b = _G["RaidClassButton" .. i]
    if b.shown then
        shown = shown + 1
        assert(not places[b.at]) places[b.at] = true
    end
end
assert(shown == 5 and RaidClassButton1.shown and RaidClassButton34.shown and not RaidClassButton2.shown)
raid = 0
RaidClassButton_Update()
for i = 1, 34 do assert(not _G["RaidClassButton" .. i].shown) end
print("CoACompat_RaidPanel: all tests passed")
