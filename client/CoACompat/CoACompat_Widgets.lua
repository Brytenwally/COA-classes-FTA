-- CoA talent window compatibility layer: widget methods and class helpers.
--
-- CoA's client DLL adds methods of later clients to 3.3.5's widgets (SetShown, SetEnabled, SetAtlas,
-- ...), and CoA's GlobalOverwrites.lua (left out of our patch: it replaces many stock functions) adds
-- class ids and masks to UnitClass. These are the ones the talent window uses. A method a widget type
-- already has is never replaced.

local Compat = CoACompat

------------------------------------------------------------------------------------------------------
-- Widget methods.
------------------------------------------------------------------------------------------------------

local function AtlasInfoOf(atlas)
    local info = atlas and AtlasInfo and (AtlasInfo[atlas] or AtlasInfo[atlas:lower()])
    if not info then
        return nil
    end
    -- { file, width, height, left, right, top, bottom, tilesHorizontally, tilesVertically }
    return info[1], info[2], info[3], info[4], info[5], info[6], info[7], info[8], info[9]
end
Compat.AtlasInfoOf = AtlasInfoOf

local function ApplyAtlas(texture, atlas, useAtlasSize)
    local file, width, height, left, right, top, bottom, tileH, tileV = AtlasInfoOf(atlas)
    if not file then
        return false
    end
    texture:SetTexture(file, tileH or tileV)
    texture:SetTexCoord(left, right, top, bottom)
    if useAtlasSize then
        texture:SetSize(width, height)
    end
    texture.coaAtlas = atlas
    return true
end

local REGION = {}
local FRAME = {}
local TEXTURE = {}
local BUTTON = {}

function REGION:SetShown(shown)
    if shown then
        self:Show()
    else
        self:Hide()
    end
end

function REGION:ClearAndSetPoint(...)
    self:ClearAllPoints()
    self:SetPoint(...)
end

local function Points(region)
    local points = {}
    for index = 1, region:GetNumPoints() do
        points[index] = { region:GetPoint(index) }
    end
    return points
end

function REGION:GetPointByName(name)
    for _, point in ipairs(Points(self)) do
        if point[1] == name then
            return unpack(point, 1, 5)
        end
    end
end

function REGION:ClearPoint(name)
    local points = Points(self)
    self:ClearAllPoints()
    for _, point in ipairs(points) do
        if point[1] ~= name then
            self:SetPoint(unpack(point, 1, 5))
        end
    end
end

-- Moves every anchor by (x, y) from where it was first set; ResetPointsOffset puts them back.
function REGION:SetPointOffset(x, y)
    if not self.coaPoints then
        self.coaPoints = Points(self)
    end
    self:ClearAllPoints()
    for _, point in ipairs(self.coaPoints) do
        self:SetPoint(point[1], point[2], point[3], (point[4] or 0) + x, (point[5] or 0) + y)
    end
end

function REGION:ResetPointsOffset()
    if not self.coaPoints then
        return
    end
    self:ClearAllPoints()
    for _, point in ipairs(self.coaPoints) do
        self:SetPoint(unpack(point, 1, 5))
    end
    self.coaPoints = nil
end

function REGION:GetDebugName()
    return self:GetName() or tostring(self)
end

function REGION:FrameFadeIn(duration)
    self:Show()
    UIFrameFade(self, { mode = "IN", timeToFade = duration or 0.5, startAlpha = 0, endAlpha = 1 })
end

function REGION:FrameFadeOut(duration)
    self:Show()
    UIFrameFade(self, {
        mode = "OUT", timeToFade = duration or 0.5, startAlpha = 1, endAlpha = 0,
        finishedFunc = function() self:Hide() end,
    })
end

function REGION:IsRectValid()
    return self:GetLeft() ~= nil
end

function REGION:SetSnapToPixelGrid() end
function REGION:SetTexelSnappingBias() end
function REGION:SetIgnoreParentAlpha() end
function REGION:SetIgnoreParentScale() end

function FRAME:SetEnabled(enabled)
    if self.Enable and self.Disable then
        if enabled then
            self:Enable()
        else
            self:Disable()
        end
    end
end

-- 3.3.5 cannot list a frame's attributes; uipatch.py writes the names CoA's XML uses.
function FRAME:GetAllAttributes()
    local attributes = {}
    for _, name in ipairs(Compat.AttributeNames or {}) do
        local value = self:GetAttribute(name)
        if value ~= nil then
            attributes[name] = value
        end
    end
    return attributes
end

function FRAME:SetClipsChildren() end
function FRAME:SetFixedFrameStrata() end
function FRAME:SetFixedFrameLevel() end
function FRAME:SetPropagateKeyboardInput() end

function TEXTURE:SetAtlas(atlas, useAtlasSize)
    return ApplyAtlas(self, atlas, useAtlasSize)
end

function TEXTURE:GetAtlas()
    return self.coaAtlas
end

-- 3.3.5 has no texture masks. SetPortraitToTexture cuts a 64x64 texture (every icon) to a circle, which fits
-- the round and the eight-sided nodes; square masks keep the texture as it is. The two halves of a choice node
-- become the left and right half of a circle.
function TEXTURE:SetMaskedTexture(file, mask)
    mask = tostring(mask or ""):lower()
    if file and not mask:find("flyout") and pcall(SetPortraitToTexture, self, file) then
        if mask:find("choiceleft") then
            self:SetTexCoord(0, 0.5, 0, 1)
            self:ClearAllPoints()
            self:SetPoint("TOPLEFT", self:GetParent(), "TOPLEFT")
            self:SetPoint("BOTTOMRIGHT", self:GetParent(), "BOTTOM")
        elseif mask:find("choiceright") then
            self:SetTexCoord(0.5, 1, 0, 1)
            self:ClearAllPoints()
            self:SetPoint("TOPLEFT", self:GetParent(), "TOP")
            self:SetPoint("BOTTOMRIGHT", self:GetParent(), "BOTTOMRIGHT")
        end
        return
    end
    self:SetTexture(file)
end

function TEXTURE:SetPortraitTexture(file)
    if not pcall(SetPortraitToTexture, self, file) then
        self:SetTexture(file)
    end
end

function TEXTURE:SetPortraitUnit(unit)
    SetPortraitTexture(self, unit)
end

function TEXTURE:SetColorTexture(r, g, b, a)
    self:SetTexture(r, g, b, a)
end

-- The corners of a texture's coordinates: ULx, ULy, LLx, LLy, URx, URy, LRx, LRy.
function TEXTURE:FlipX()
    local ulx, uly, llx, lly, urx, ury, lrx, lry = self:GetTexCoord()
    self:SetTexCoord(urx, ury, lrx, lry, ulx, uly, llx, lly)
end

function TEXTURE:FlipY()
    local ulx, uly, llx, lly, urx, ury, lrx, lry = self:GetTexCoord()
    self:SetTexCoord(llx, lly, ulx, uly, lrx, lry, urx, ury)
end

-- Narrows the current coordinates to a part of them (fractions of the current rectangle).
function TEXTURE:ScaleTexCoord(left, right, top, bottom)
    local ulx, uly, llx, lly, urx, ury = self:GetTexCoord()
    local width, height = urx - ulx, lly - uly
    self:SetTexCoord(ulx + width * left, ulx + width * right, uly + height * top, uly + height * bottom)
end

local function ButtonAtlas(setter, getter)
    return function(self, atlas, ...)
        local file, _, _, left, right, top, bottom = AtlasInfoOf(atlas)
        if not file then
            return false
        end
        self[setter](self, file, ...)
        local texture = self[getter](self)
        if texture then
            texture:SetTexCoord(left, right, top, bottom)
            texture.coaAtlas = atlas
        end
        return true
    end
end

BUTTON.SetNormalAtlas = ButtonAtlas("SetNormalTexture", "GetNormalTexture")
BUTTON.SetPushedAtlas = ButtonAtlas("SetPushedTexture", "GetPushedTexture")
BUTTON.SetDisabledAtlas = ButtonAtlas("SetDisabledTexture", "GetDisabledTexture")
BUTTON.SetHighlightAtlas = ButtonAtlas("SetHighlightTexture", "GetHighlightTexture")
BUTTON.SetCheckedAtlas = ButtonAtlas("SetCheckedTexture", "GetCheckedTexture")

local function AddMissing(methods, additions)
    for name, func in pairs(additions) do
        if methods[name] == nil then
            methods[name] = func
        end
    end
end

local FRAME_TYPES = {
    "Frame", "Button", "CheckButton", "EditBox", "ScrollFrame", "Slider", "StatusBar", "GameTooltip",
    "MessageFrame", "ScrollingMessageFrame", "SimpleHTML", "Model", "PlayerModel", "DressUpModel",
    "TabardModel", "ColorSelect", "Cooldown", "MovieFrame",
}
local BUTTON_TYPES = { Button = true, CheckButton = true }

local function MethodsOf(object)
    local meta = object and getmetatable(object)
    return meta and type(meta.__index) == "table" and meta.__index or nil
end

local holder = CreateFrame("Frame")
for _, widgetType in ipairs(FRAME_TYPES) do
    local ok, widget = pcall(CreateFrame, widgetType, nil, holder)
    local methods = ok and MethodsOf(widget)
    if methods then
        AddMissing(methods, REGION)
        AddMissing(methods, FRAME)
        if BUTTON_TYPES[widgetType] then
            AddMissing(methods, BUTTON)
        end
    end
    if ok and widget then
        widget:Hide()
    end
end
local textureMethods = MethodsOf(holder:CreateTexture())
if textureMethods then
    AddMissing(textureMethods, REGION)
    AddMissing(textureMethods, TEXTURE)
end
local fontStringMethods = MethodsOf(holder:CreateFontString())
if fontStringMethods then
    AddMissing(fontStringMethods, REGION)
end
holder:Hide()

------------------------------------------------------------------------------------------------------
-- Class ids and masks (CoA's UnitClass returns them; Enum.Class and Enum.ClassMask come from CoA's
-- Enum.lua, read when called).
------------------------------------------------------------------------------------------------------

local function ClassValues(classFile)
    local enum = Enum
    if not enum or not classFile then
        return nil, nil
    end
    return enum.Class and enum.Class[classFile], enum.ClassMask and enum.ClassMask[classFile]
end

local stockUnitClass = UnitClass
UnitClass = function(unit)
    local className, classFile, classID = stockUnitClass(unit)
    local enumID, mask = ClassValues(classFile)
    return className, classFile, classID or enumID, mask
end

if UnitClassBase then
    local stockUnitClassBase = UnitClassBase
    UnitClassBase = function(unit)
        local className, classFile, classID = stockUnitClassBase(unit)
        local enumID, mask = ClassValues(classFile)
        return className, classFile, classID or enumID, mask
    end
else
    UnitClassBase = UnitClass
end

if UnitClassID == nil then
    function UnitClassID(unit)
        return (select(3, UnitClassBase(unit)))
    end
end

if UnitClassMask == nil then
    function UnitClassMask(unit)
        return (select(4, UnitClassBase(unit)))
    end
end

if GetClassInfo == nil then
    function GetClassInfo(classID)
        if not classID or not Enum or not Enum.Class then
            return nil
        end
        local classFile
        if Enum.Class[classID] then
            classFile = classID
            classID = Enum.Class[classFile]
        else
            classFile = Enum.ClassFile and Enum.ClassFile[classID]
        end
        if not classFile then
            return nil
        end
        local names = LOCALIZED_CLASS_NAMES_MALE or {}
        return names[classFile] or classFile, classFile, classID, Enum.ClassMask and Enum.ClassMask[classFile]
    end
end

-- From CoA's GlobalOverwrites: item quality ("Quality" of an entry) is not used on FTA.
local CA = C_CharacterAdvancement
function CA.GetQualityInfo() return nil end
function CA.GetQualityCount() return 0 end
function CA.GetQualityLimit() return 0 end
