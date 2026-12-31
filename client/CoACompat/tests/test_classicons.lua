-- Tests CoACompat_ClassIcons.lua in plain Lua 5.1.
-- Run from the repository root: lua5.1 client/CoACompat/tests/test_classicons.lua

local root = (arg and arg[0] or ""):match("^(.*)/tests/[^/]*$") or "client/CoACompat"
local rows = { "WARRIOR", "TINKER", "NOSUCH", "MONK" }
local offset, icons = 0, {}
CoACompat = { AtlasInfoOf = function(atlas)
    if atlas == "class-round-tinker" then return "round", 128, 128, 0.25, 0.375, 0.75, 1 end
    if atlas == "class-round-monk" then return "round", 128, 128, 0.375, 0.5, 0.25, 0.5 end
end }
CLASS_BUTTONS = { WARRIOR = { 0, 0.25, 0, 0.25 } }
MAX_WORLDSTATE_SCORE_BUTTONS = 3
function FauxScrollFrame_GetOffset() return offset end
function GetNumBattlefieldScores() return #rows end
function GetBattlefieldScore(i) return "name", 1, 1, 1, 1, 0, 0, "race", "class", rows[i], 5, 6 end
function hooksecurefunc(name, f)
    local old = _G[name]
    _G[name] = function(...) old(...) f(...) end
end
for i = 1, 3 do
    _G["WorldStateScoreButton" .. i .. "ClassButtonIcon"] = {
        SetTexture = function(_, file) icons[i] = file end, SetTexCoord = function(_, a, b, c, d) assert(a and b and c and d) end }
end
-- As the client's own: stops at a class without coordinates.
function WorldStateScoreFrame_Update()
    icons = {}
    for i = 1, 3 do
        local token = rows[offset + i]
        if token then
            local coords = CLASS_BUTTONS[token]
            local icon = _G["WorldStateScoreButton" .. i .. "ClassButtonIcon"]
            icon:SetTexture("stock")
            icon:SetTexCoord(coords[1], coords[2], coords[3], coords[4])
        end
    end
end
assert(not pcall(WorldStateScoreFrame_Update), "the client's own scoreboard fails")

dofile(root .. "/CoACompat_ClassIcons.lua")

WorldStateScoreFrame_Update()
assert(table.concat(icons, ",") == "stock,round,stock")
assert(CLASS_BUTTONS.TINKER[1] == 0.25 and CLASS_BUTTONS.WARRIOR[2] == 0.25 and CLASS_BUTTONS.NOSUCH[1] == 0)
offset = 2  -- scrolled: MONK in row 2, row 3 empty
WorldStateScoreFrame_Update()
assert(icons[1] == "stock" and icons[2] == "round" and icons[3] == nil)
print("CoACompat_ClassIcons: all tests passed")
