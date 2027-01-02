-- CoA talent window compatibility layer: the battleground scoreboard. WorldStateFrame.lua reads each player's class
-- icon from CLASS_BUTTONS, which has the stock classes only: the first CoA class raises an error there and no row is
-- shown. CoA's round class icons (atlas class-round-<token>, in the patch) stand in.

local Compat = CoACompat

-- The sheet and the coordinates of a class the stock icons do not have.
local function IconOf(token)
    local file, _, _, left, right, top, bottom = Compat.AtlasInfoOf("class-round-" .. token:lower())
    if file and left then
        return file, { left, right, top, bottom }
    end
end

Compat.ClassIcon = IconOf

if CLASS_BUTTONS then
    setmetatable(CLASS_BUTTONS, { __index = function(_, token)
        if type(token) ~= "string" then
            return nil
        end
        local _, coords = IconOf(token)
        -- An unknown class gets no icon, but its row.
        return coords or { 0, 0, 0, 0 }
    end })
end

-- The scoreboard has set the stock sheet for every row: put CoA's on the rows of its classes.
if WorldStateScoreFrame_Update then
    hooksecurefunc("WorldStateScoreFrame_Update", function()
        local offset = FauxScrollFrame_GetOffset(WorldStateScoreScrollFrame)
        local scores = GetNumBattlefieldScores()
        for i = 1, MAX_WORLDSTATE_SCORE_BUTTONS do
            local icon = _G["WorldStateScoreButton" .. i .. "ClassButtonIcon"]
            local token = offset + i <= scores and select(10, GetBattlefieldScore(offset + i))
            if icon and token and not rawget(CLASS_BUTTONS, token) then
                local file = IconOf(token)
                if file then
                    icon:SetTexture(file)
                end
            end
        end
    end)
end
