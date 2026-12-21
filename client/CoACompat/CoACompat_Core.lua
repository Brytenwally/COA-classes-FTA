-- CoA talent window compatibility layer: core.
--
-- CoA's talent window runs on built-in functions and events of CoA's client DLL. FTA's client has
-- neither; this layer gives them in Lua. It loads in FrameXML before CoA's files (see CoACompat.toc).
-- This file: the shared namespace, custom events (fired to frames that registered them) and the
-- transport to the server (addon whispers with the prefix COA1, see docs/talent-port.md).

CoACompat = CoACompat or {}
local Compat = CoACompat

C_CharacterAdvancement = C_CharacterAdvancement or {}
C_ClassInfo = C_ClassInfo or {}

------------------------------------------------------------------------------------------------------
-- Custom events. The client's RegisterEvent knows only its own events; names in CUSTOM_EVENTS are kept
-- here and fired by Compat.Fire to the frames that registered them.
------------------------------------------------------------------------------------------------------

local CUSTOM_EVENTS = {
    ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED = true,
    ASCENSION_KNOWN_ENTRIES_UPDATED = true,
    CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED = true,
    CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT = true,
    CHARACTER_ADVANCEMENT_PURGE_TALENTS_RESULT = true,
    CHARACTER_ADVANCEMENT_ENTRY_PATCHED = true,
    CHARACTER_ADVANCEMENT_LOADOUT_OWNED_PAYLOAD = true,
    CHARACTER_ADVANCEMENT_LOADOUT_ACTIVE_PAYLOAD = true,
    INSPECT_CHARACTER_ADVANCEMENT_RESULT = true,
    BUILD_CREATOR_ACTIVATE_RESULT = true,
    BUILD_CREATOR_DEACTIVATE_RESULT = true,
    BUILD_CREATOR_CATEGORY_RESULT = true,
    BUILD_CREATOR_RATE_RESULT = true,
    GLOBAL_MOUSE_DOWN = true,
    GLOBAL_MOUSE_UP = true,
    SET_ACTION_BUTTON_SPELL_PAYLOAD = true,
    SEND_ACTION_BUTTONS_PAYLOAD = true,
    TOKEN_UPDATED = true,
    ITEM_USED_PAYLOAD = true,
    FRIEND_METADATA_CHANGED = true,
    SCROLL_OF_FORTUNE_USED = true,
    CASE_OF_FORTUNE_USED = true,
    MYTHIC_PLUS_STARTED = true,
    MYTHIC_PLUS_COUNTDOWN_STARTED = true,
    MYTHIC_PLUS_COMPLETE = true,
    ASCENSION_MYTHIC_PLUS_KEYSTONE_ACTIVATION_WINDOW_VISIBILITY_CHANGED = true,
    ASCENSION_CUSTOM_GAME_MODE_CHANGED = true,
    ASCENSION_CUSTOM_QUEST_REWARDED = true,
    UI_SCALE_CHANGED = false, -- a stock event: listed so nobody adds it by mistake
}
for name, custom in pairs(CUSTOM_EVENTS) do
    if not custom then
        CUSTOM_EVENTS[name] = nil
    end
end
Compat.CUSTOM_EVENTS = CUSTOM_EVENTS

local listeners = {} -- event -> { [frame] = true }, in registration order through `order`
local order = {}     -- event -> array of frames

function Compat.IsCustomEvent(event)
    return CUSTOM_EVENTS[event] == true
end

local function Register(frame, event)
    local set = listeners[event]
    if not set then
        set = {}
        listeners[event] = set
        order[event] = {}
    end
    if not set[frame] then
        set[frame] = true
        table.insert(order[event], frame)
    end
end

local function Unregister(frame, event)
    local set = listeners[event]
    if set and set[frame] then
        set[frame] = nil
        local list = order[event]
        for index = #list, 1, -1 do
            if list[index] == frame then
                table.remove(list, index)
            end
        end
    end
end

function Compat.IsRegistered(frame, event)
    local set = listeners[event]
    return set ~= nil and set[frame] == true
end

-- Fires a custom event to every frame that registered it, as the client would.
function Compat.Fire(event, ...)
    local list = order[event]
    if not list or #list == 0 then
        return
    end
    local snapshot = {}
    for index, frame in ipairs(list) do
        snapshot[index] = frame
    end
    for _, frame in ipairs(snapshot) do
        if listeners[event][frame] then
            local handler = frame:GetScript("OnEvent")
            if handler then
                local ok, err = pcall(handler, frame, event, ...)
                if not ok then
                    geterrorhandler()(err)
                end
            end
        end
    end
end

-- Every widget type has its own method table; wrap RegisterEvent and its relatives in each.
local WIDGET_TYPES = {
    "Frame", "Button", "CheckButton", "EditBox", "ScrollFrame", "Slider", "StatusBar", "GameTooltip",
    "MessageFrame", "ScrollingMessageFrame", "SimpleHTML", "Model", "PlayerModel", "DressUpModel",
    "TabardModel", "ColorSelect", "Cooldown", "MovieFrame",
}

local wrapped = {}
local function WrapMethods(methods)
    if wrapped[methods] then
        return
    end
    wrapped[methods] = true

    local registerEvent = methods.RegisterEvent
    local unregisterEvent = methods.UnregisterEvent
    local unregisterAll = methods.UnregisterAllEvents
    local isEventRegistered = methods.IsEventRegistered

    methods.RegisterEvent = function(frame, event, ...)
        if CUSTOM_EVENTS[event] then
            return Register(frame, event)
        end
        return registerEvent(frame, event, ...)
    end
    methods.UnregisterEvent = function(frame, event, ...)
        if CUSTOM_EVENTS[event] then
            return Unregister(frame, event)
        end
        return unregisterEvent(frame, event, ...)
    end
    if unregisterAll then
        methods.UnregisterAllEvents = function(frame, ...)
            for event in pairs(listeners) do
                Unregister(frame, event)
            end
            return unregisterAll(frame, ...)
        end
    end
    if isEventRegistered then
        methods.IsEventRegistered = function(frame, event, ...)
            if CUSTOM_EVENTS[event] then
                return Compat.IsRegistered(frame, event)
            end
            return isEventRegistered(frame, event, ...)
        end
    end
end

for _, widgetType in ipairs(WIDGET_TYPES) do
    local ok, widget = pcall(CreateFrame, widgetType)
    if ok and widget then
        local meta = getmetatable(widget)
        if meta and type(meta.__index) == "table" then
            WrapMethods(meta.__index)
        end
        widget:Hide()
    end
end

------------------------------------------------------------------------------------------------------
-- GLOBAL_MOUSE_DOWN / GLOBAL_MOUSE_UP (later clients' events; CoA's dialogs close on them).
------------------------------------------------------------------------------------------------------

local MOUSE_BUTTONS = { "LeftButton", "RightButton", "MiddleButton" }
local mouseDown = {}
local driver = CreateFrame("Frame", "CoACompatDriver")
Compat.Driver = driver

driver:SetScript("OnUpdate", function(self, elapsed)
    if not (order.GLOBAL_MOUSE_DOWN and #order.GLOBAL_MOUSE_DOWN > 0)
            and not (order.GLOBAL_MOUSE_UP and #order.GLOBAL_MOUSE_UP > 0) then
        return
    end
    for _, button in ipairs(MOUSE_BUTTONS) do
        local down = IsMouseButtonDown(button) and true or false
        if down ~= (mouseDown[button] or false) then
            mouseDown[button] = down
            Compat.Fire(down and "GLOBAL_MOUSE_DOWN" or "GLOBAL_MOUSE_UP", button)
        end
    end
end)

------------------------------------------------------------------------------------------------------
-- Transport. Server to client: addon whispers "COA1", "<op>\t<part>\t<parts>\t<hex>"; the body is the
-- CoA packet body, hex-encoded, split into parts. Client to server: addon whispers to oneself.
------------------------------------------------------------------------------------------------------

Compat.PREFIX = "COA1"
Compat.UPLOAD_PART_HEX = 200
Compat.UPLOAD_MAX_PARTS = 64

local handlers = {} -- op -> function(reader)
local partial = {}  -- op -> { parts = n, got = {} }

function Compat.OnMessage(op, handler)
    handlers[op] = handler
end

local function HexToBytes(hex)
    local bytes = {}
    for index = 1, #hex - 1, 2 do
        local value = tonumber(hex:sub(index, index + 1), 16)
        if not value then
            return nil
        end
        bytes[#bytes + 1] = value
    end
    return bytes
end
Compat.HexToBytes = HexToBytes

-- Little-endian reader over a byte array, as the server's WorldPacket writes.
local Reader = {}
Reader.__index = Reader

function Compat.NewReader(bytes)
    return setmetatable({ bytes = bytes, pos = 1 }, Reader)
end

function Reader:Remaining()
    return #self.bytes - self.pos + 1
end

function Reader:U8()
    local value = self.bytes[self.pos]
    if value == nil then
        error("CoACompat: read past the end of a message")
    end
    self.pos = self.pos + 1
    return value
end

function Reader:U32()
    local b0, b1, b2, b3 = self:U8(), self:U8(), self:U8(), self:U8()
    return b0 + b1 * 256 + b2 * 65536 + b3 * 16777216
end

function Reader:U64Hex()
    local low = self:U32()
    local high = self:U32()
    return string.format("%08X%08X", high, low)
end

function Reader:CString()
    local chars = {}
    while true do
        local value = self:U8()
        if value == 0 then
            break
        end
        chars[#chars + 1] = string.char(value)
    end
    return table.concat(chars)
end

local function Dispatch(op, hex)
    local handler = handlers[op]
    if not handler then
        return
    end
    local bytes = HexToBytes(hex)
    if not bytes then
        return
    end
    local ok, err = pcall(handler, Compat.NewReader(bytes))
    if not ok then
        geterrorhandler()(err)
    end
end

function Compat.HandleAddonMessage(prefix, message, channel, sender)
    if prefix ~= Compat.PREFIX then
        return false
    end
    local op, part, parts, hex = string.match(message, "^(%a)\t(%d+)\t(%d+)\t(%x*)$")
    if not op then
        return true
    end
    part, parts = tonumber(part), tonumber(parts)
    if parts <= 1 then
        Dispatch(op, hex)
        return true
    end
    local state = partial[op]
    if not state or state.parts ~= parts or part == 1 then
        state = { parts = parts, got = {}, count = 0 }
        partial[op] = state
    end
    if not state.got[part] then
        state.got[part] = hex
        state.count = state.count + 1
    end
    if state.count == parts then
        partial[op] = nil
        Dispatch(op, table.concat(state.got))
    end
    return true
end

function Compat.Send(message)
    SendAddonMessage(Compat.PREFIX, message, "WHISPER", UnitName("player"))
end

local function HexU32(value)
    local out = {}
    for _ = 1, 4 do
        out[#out + 1] = string.format("%02x", value % 256)
        value = math.floor(value / 256)
    end
    return table.concat(out)
end
Compat.HexU32 = HexU32

-- Uploads a known-entries list (CMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES on CoA): uint32 count, then
-- 21-byte records (entry, rank, learned spell rank, locked, learn order, 0).
function Compat.SendKnownEntries(list)
    local hex = { HexU32(#list) }
    for _, item in ipairs(list) do
        hex[#hex + 1] = HexU32(item.EntryID)
        hex[#hex + 1] = HexU32(item.Rank)
        hex[#hex + 1] = HexU32(0)
        hex[#hex + 1] = "00"
        hex[#hex + 1] = HexU32(0)
        hex[#hex + 1] = HexU32(0)
    end
    local body = table.concat(hex)
    local size = Compat.UPLOAD_PART_HEX
    local parts = math.max(1, math.ceil(#body / size))
    if parts > Compat.UPLOAD_MAX_PARTS then
        return false
    end
    for part = 1, parts do
        Compat.Send(string.format("u\t%d\t%d\t%s", part, parts, body:sub((part - 1) * size + 1, part * size)))
    end
    return true
end

function Compat.RequestState()
    Compat.Send("q")
end

driver:RegisterEvent("CHAT_MSG_ADDON")
driver:RegisterEvent("PLAYER_ENTERING_WORLD")
driver:SetScript("OnEvent", function(self, event, ...)
    if event == "CHAT_MSG_ADDON" then
        Compat.HandleAddonMessage(...)
    elseif event == "PLAYER_ENTERING_WORLD" then
        -- The server sends the state once after login; ask again after a UI reload.
        Compat.RequestState()
    end
end)
