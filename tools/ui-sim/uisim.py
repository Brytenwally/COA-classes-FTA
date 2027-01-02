"""A simulator of the 3.3.5 client's interface engine, enough to load the real FrameXML and open windows.

It runs interface files (Lua through minilua.py, XML here) against a mock of the client: frames, regions,
templates, anchors and sizes, scripts, events, animations, tooltips, and the client's C functions. Errors
are collected with their Lua traceback instead of being lost in the game's error handler. Names are checked
against the client's own executable: a widget method Wow.exe does not contain does not exist here either,
and a global C function it does contain but the mock lacks answers nil and is reported.

See simtalents.py for the run against the talent window.
"""

import math
import re

from minilua import Function, Lua, LuaError, Table, tonum, typename

TYPES = {"UIObject": None, "Region": "UIObject", "LayeredRegion": "Region", "Texture": "LayeredRegion",
         "FontString": "LayeredRegion", "Frame": "Region", "Button": "Frame", "CheckButton": "Button",
         "EditBox": "Frame", "ScrollFrame": "Frame", "Slider": "Frame", "StatusBar": "Frame", "GameTooltip": "Frame",
         "MessageFrame": "Frame", "ScrollingMessageFrame": "Frame", "SimpleHTML": "Frame", "Model": "Frame",
         "PlayerModel": "Model", "DressUpModel": "PlayerModel", "TabardModel": "PlayerModel", "ColorSelect": "Frame",
         "Cooldown": "Frame", "MovieFrame": "Frame", "Minimap": "Frame", "WorldFrame": "Frame", "Font": "UIObject",
         "QuestPOIFrame": "Frame", "TaxiRouteFrame": "Frame",
         "AnimationGroup": "UIObject", "Animation": "UIObject", "Alpha": "Animation", "Rotation": "Animation",
         "Scale": "Animation", "Translation": "Animation", "Path": "Animation"}
FONTISH = ("SetFont GetFont SetFontObject GetFontObject SetTextColor GetTextColor SetShadowColor GetShadowColor "
           "SetShadowOffset GetShadowOffset SetSpacing GetSpacing SetJustifyH GetJustifyH SetJustifyV GetJustifyV "
           "SetIndentedWordWrap GetIndentedWordWrap")
# Methods that only keep and return values; the others are defined below as m_<Type>_<Name>.
PLAIN = {
    "Region": "SetAlpha GetAlpha IsProtected CanChangeProtectedState StopAnimating GetAnimationGroups IsDragging",
    "Texture": "SetVertexColor GetVertexColor SetBlendMode GetBlendMode SetDesaturated IsDesaturated SetGradient "
               "SetGradientAlpha SetRotation SetTexCoordModifiesRect GetTexCoordModifiesRect SetNonBlocking GetNonBlocking "
               "SetHorizTile GetHorizTile SetVertTile GetVertTile",
    "FontString": FONTISH + " SetNonSpaceWrap CanNonSpaceWrap SetWordWrap CanWordWrap SetTextHeight SetAlphaGradient SetVertexColor "
                            "GetVertexColor SetMaxLines GetMaxLines",
    "Font": FONTISH + " CopyFontObject SetAlpha GetAlpha",
    "Frame": "EnableMouse IsMouseEnabled EnableMouseWheel IsMouseWheelEnabled EnableKeyboard IsKeyboardEnabled "
             "EnableJoystick IsJoystickEnabled SetMovable IsMovable SetResizable IsResizable SetClampedToScreen "
             "IsClampedToScreen SetClampRectInsets GetClampRectInsets SetHitRectInsets GetHitRectInsets SetMinResize "
             "GetMinResize SetMaxResize GetMaxResize StartMoving StartSizing StopMovingOrSizing SetUserPlaced "
             "IsUserPlaced SetDontSavePosition SetToplevel IsToplevel RegisterForDrag SetBackdrop GetBackdrop "
             "SetBackdropColor GetBackdropColor SetBackdropBorderColor GetBackdropBorderColor SetID GetID "
             "SetFrameStrata SetDepth GetDepth IgnoreDepth IsIgnoringDepth GetEffectiveDepth "
             "SetHyperlinksEnabled GetHyperlinksEnabled EnableDrawLayer DisableDrawLayer SetUserPlaced "
             "AllowAttributeChanges CanChangeAttribute SetFrameRef GetBoundsRect",
    "Button": "RegisterForClicks SetButtonState LockHighlight UnlockHighlight SetNormalFontObject GetNormalFontObject "
              "SetHighlightFontObject GetHighlightFontObject SetDisabledFontObject GetDisabledFontObject "
              "SetPushedTextOffset GetPushedTextOffset SetMotionScriptsWhileDisabled GetMotionScriptsWhileDisabled",
    "EditBox": FONTISH + " SetAutoFocus IsAutoFocus SetMaxLetters GetMaxLetters SetMaxBytes GetMaxBytes SetMultiLine IsMultiLine "
               "SetNumeric IsNumeric SetPassword IsPassword SetHistoryLines GetHistoryLines AddHistoryLine SetTextInsets "
               "GetTextInsets SetCursorPosition GetCursorPosition HighlightText GetNumLetters SetAltArrowKeyMode "
               "GetAltArrowKeyMode ToggleInputLanguage GetInputLanguage SetBlinkSpeed GetBlinkSpeed Insert GetUTF8CursorPosition "
               "SetCountInvisibleLetters IsCountInvisibleLetters ClearHistory",
    "Slider": "SetMinMaxValues SetValueStep GetValueStep SetOrientation GetOrientation SetStepsPerPage GetStepsPerPage",
    "StatusBar": "SetMinMaxValues SetOrientation GetOrientation SetStatusBarColor GetStatusBarColor SetRotatesTexture "
                 "GetRotatesTexture",
    "GameTooltip": "SetMinimumWidth GetMinimumWidth SetPadding GetPadding AddTexture AppendText FadeOut SetScale "
                   "GetItem GetSpell GetUnit IsEquippedItem IsUnit SetInventoryItem SetBagItem SetUnit SetAction SetTalent SetGlyph "
                   "SetTrainerService SetUnitAura SetUnitBuff SetUnitDebuff SetShapeshift SetPetAction SetText_ "
                   "SetQuestItem SetQuestLogItem SetMerchantItem SetLootItem SetTotem SetTracking SetPossession SetBackpackToken "
                   "SetCurrencyToken SetEquipmentSet SetCompanion SetHyperlinkCompareItem SetFrameStack SetSpell AddFontStrings",
    "MessageFrame": FONTISH + " AddMessage Clear SetFading GetFading SetTimeVisible GetTimeVisible SetFadeDuration GetFadeDuration "
                    "SetInsertMode GetInsertMode",
    "ScrollingMessageFrame": FONTISH + " AddMessage Clear SetFading GetFading SetTimeVisible GetTimeVisible SetFadeDuration "
                             "GetFadeDuration SetInsertMode GetInsertMode SetMaxLines GetMaxLines GetNumMessages ScrollUp ScrollDown PageUp "
                             "PageDown ScrollToTop ScrollToBottom AtTop AtBottom SetScrollOffset GetCurrentScroll UpdateColorByID RemoveMessagesByAccessID "
                             "GetNumLinesDisplayed GetCurrentLine GetHyperlinkFormat GetMessageInfo",
    "SimpleHTML": FONTISH + " SetText SetHyperlinkFormat GetHyperlinkFormat",
    "Model": "SetModel GetModel ClearModel SetPosition GetPosition SetFacing GetFacing SetModelScale GetModelScale SetLight "
             "GetLight SetCamera SetSequence SetSequenceTime AdvanceTime ReplaceIconTexture SetFogColor GetFogColor "
             "SetFogNear GetFogNear SetFogFar GetFogFar ClearFog SetGlow",
    "PlayerModel": "SetUnit RefreshUnit SetRotation SetCreature SetDisplayInfo",
    "DressUpModel": "Dress Undress TryOn", "TabardModel": "InitializeTabardColors Save CycleVariation GetUpperBackgroundFileName "
                    "GetLowerBackgroundFileName GetUpperEmblemFileName GetLowerEmblemFileName GetUpperEmblemTexture GetLowerEmblemTexture CanSaveTabardNow",
    "ColorSelect": "SetColorRGB GetColorRGB SetColorHSV GetColorHSV SetColorWheelTexture GetColorWheelTexture "
                   "SetColorWheelThumbTexture GetColorWheelThumbTexture SetColorValueTexture GetColorValueTexture "
                   "SetColorValueThumbTexture GetColorValueThumbTexture",
    "Cooldown": "SetCooldown SetReverse GetReverse SetDrawEdge GetDrawEdge",
    "MovieFrame": "StartMovie StopMovie EnableSubtitles",
    "Minimap": "SetMaskTexture SetIconTexture SetBlipTexture SetClassBlipTexture SetZoom GetZoom GetZoomLevels "
               "SetPlayerTexture SetPlayerTextureHeight SetPlayerTextureWidth SetPOIArrowTexture SetCorpsePOIArrowTexture "
               "SetStaticPOIArrowTexture GetPingPosition PingLocation SetArrowModel SetPlayerModel SetQuestBlobInsideTexture "
               "SetQuestBlobInsideAlpha SetQuestBlobOutsideTexture SetQuestBlobOutsideAlpha SetQuestBlobRingTexture "
               "SetQuestBlobRingScalar SetQuestBlobRingAlpha SetQuestBlobOutsideSelectedTexture",
    "QuestPOIFrame": "SetFillTexture SetFillAlpha SetBorderTexture SetBorderAlpha SetBorderScalar DrawQuestBlob "
                     "EnableSmoothing EnableMerging SetMergeThreshold SetNumSplinePoints UpdateQuestPOI UpdateMouseOverTooltip GetTooltipIndex GetNumTooltips",
    "AnimationGroup": "SetInitialOffset GetInitialOffset SetToFinalAlpha",
    "Animation": "SetSmoothing GetSmoothing SetMaxFramerate GetMaxFramerate SetOrder GetOrder SetStartDelay "
                 "GetStartDelay SetEndDelay GetEndDelay SetDuration GetDuration",
    "Alpha": "SetChange GetChange", "Rotation": "SetDegrees GetDegrees SetRadians GetRadians SetOrigin GetOrigin",
    "Scale": "SetScale GetScale SetOrigin GetOrigin", "Translation": "SetOffset GetOffset",
}
SCRIPT_ARGS = {"OnEvent": "self, event, ...", "OnUpdate": "self, elapsed", "OnClick": "self, button, down",
               "PostClick": "self, button, down", "PreClick": "self, button, down", "OnDoubleClick": "self, button",
               "OnEnter": "self, motion", "OnLeave": "self, motion", "OnValueChanged": "self, value",
               "OnAttributeChanged": "self, name, value", "OnTextChanged": "self, userInput", "OnChar": "self, text",
               "OnKeyDown": "self, key", "OnKeyUp": "self, key", "OnSizeChanged": "self, w, h",
               "OnMouseDown": "self, button", "OnMouseUp": "self, button", "OnMouseWheel": "self, delta",
               "OnDragStart": "self, button", "OnVerticalScroll": "self, offset", "OnHorizontalScroll": "self, offset",
               "OnScrollRangeChanged": "self, xrange, yrange", "OnFinished": "self, requested", "OnLoop": "self, loopState",
               "OnHyperlinkClick": "self, link, text, button", "OnHyperlinkEnter": "self, link, text",
               "OnHyperlinkLeave": "self, link, text", "OnMinMaxChanged": "self, min, max",
               "OnCursorChanged": "self, x, y, w, h", "OnTooltipAddMoney": "self, cost, maxcost",
               "OnColorSelect": "self, r, g, b", "OnInputLanguageChanged": "self, language"}
POINTS = {"TOPLEFT": (0, 1), "TOP": (.5, 1), "TOPRIGHT": (1, 1), "LEFT": (0, .5), "CENTER": (.5, .5), "RIGHT": (1, .5),
          "BOTTOMLEFT": (0, 0), "BOTTOM": (.5, 0), "BOTTOMRIGHT": (1, 0)}
STRATA = ["PARENT", "BACKGROUND", "LOW", "MEDIUM", "HIGH", "DIALOG", "FULLSCREEN", "FULLSCREEN_DIALOG", "TOOLTIP"]
WIDGET_ELEMENTS = {t.lower(): t for t in TYPES if t not in ("UIObject", "Region", "LayeredRegion", "Font", "Animation")}
WIDGET_ELEMENTS.update({"taxirouteframe": "TaxiRouteFrame", "worldframe": "WorldFrame"})
BUTTON_TEXTURES = {"normaltexture": "Normal", "pushedtexture": "Pushed", "disabledtexture": "Disabled",
                   "highlighttexture": "Highlight", "checkedtexture": "Checked", "disabledcheckedtexture": "DisabledChecked"}


# --------------------------------------------------------------------------------------------- XML
class Node:
    __slots__ = ("tag", "attr", "kids", "text", "line")

    def __init__(self, tag, attr, line):
        self.tag, self.attr, self.kids, self.text, self.line = tag.lower(), attr, [], "", line

    def get(self, name, default=None):
        return self.attr.get(name.lower(), default)

    def child(self, tag):
        for k in self.kids:
            if k.tag == tag:
                return k


ENTITY = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "apos": "'"}


def _entities(s):
    def one(m):
        e = m.group(1)
        if e[:1] == "#":
            return chr(int(e[2:], 16) if e[1:2] in "xX" else int(e[1:]))
        return ENTITY.get(e, m.group())
    return re.sub(r"&(#?\w+);", one, s) if "&" in s else s


def parse_xml(text):
    root = Node("", {}, 0)
    stack, at, line = [root], 0, 1
    tokens = re.compile(r"<!--.*?-->|<!\[CDATA\[(.*?)\]\]>|<\?.*?\?>|<!\w[^>]*>|<(/?)([\w:.]+)((?:\s+[\w:.]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*)\s*(/?)>", re.S)
    for m in tokens.finditer(text):
        stack[-1].text += _entities(text[at:m.start()])
        line += text.count("\n", at, m.start())
        if m.group(1) is not None:
            stack[-1].text += m.group(1)
        elif m.group(3):
            if m.group(2):
                if len(stack) > 1:
                    stack.pop()
            else:
                attr = {}
                for k, a, b in re.findall(r"([\w:.]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", m.group(4)):
                    attr[k.lower()] = _entities(a or b)
                node = Node(m.group(3), attr, line)
                stack[-1].kids.append(node)
                if not m.group(5):
                    stack.append(node)
        line += text.count("\n", m.start(), m.end())
        at = m.end()
    return root.kids[0] if root.kids else root


def truthy(v):
    return v is not None and v.lower() in ("true", "1")


# ------------------------------------------------------------------------------------------- widgets
class Widget:
    def __init__(self, ui, kind, table):
        self.ui, self.kind, self.t = ui, kind, table
        self.name = None
        self.parent = None
        self.children, self.regions, self.groups, self.anims = [], [], [], []
        self.points = {}
        self.width = self.height = 0
        self.scale = 1
        self.shown = True
        self.scripts, self.hooks, self.events, self.attrs, self.p = {}, {}, set(), {}, {}
        self.all_events = False
        self.text = None
        self.texture = None
        self.coord = (0, 0, 0, 1, 1, 0, 1, 1)
        self.layer, self.sublayer = "ARTWORK", 0
        self.strata, self.level = "PARENT", 0
        self.enabled = True
        self.value = 0
        self.last_size = None
        self.playing, self.time = False, 0
        self.rect_version, self.rect = -1, None
        self.solving = False

    def is_a(self, kind):
        k = self.kind
        while k:
            if k.lower() == kind.lower():
                return True
            k = TYPES[k]
        return False

    def visible(self):
        w = self
        while w:
            if not w.shown:
                return False
            w = w.parent
        return True

    def eff_scale(self):
        s, w = 1, self
        while w:
            s *= w.scale
            w = w.parent
        return s

    def eff_level(self):
        return self.level

    def eff_strata(self):
        w = self
        while w and w.strata == "PARENT":
            w = w.parent
        return w.strata if w else "MEDIUM"

    # Screen rectangle (left, bottom, right, top) in screen units, or None.
    def solve(self):
        ui = self.ui
        if self.rect_version == ui.version:
            return self.rect
        if self.solving:
            return None
        self.solving = True
        try:
            self.rect = self._solve()
        finally:
            self.solving = False
        self.rect_version = ui.version
        return self.rect

    def _solve(self):
        if self is self.ui.screen:
            return (0, 0, self.ui.W, self.ui.H)
        s = self.eff_scale()
        xs, ys = {}, {}
        for point, (rel, relpoint, x, y) in self.points.items():
            r = rel.solve() if rel else (0, 0, self.ui.W, self.ui.H)
            if r is None:
                return None
            fx, fy = POINTS[relpoint]
            px, py = POINTS[point]
            xs.setdefault(px, r[0] + (r[2] - r[0]) * fx + x * s)
            ys.setdefault(py, r[1] + (r[3] - r[1]) * fy + y * s)
        if not xs:
            return None
        w, h = self.size_hint()
        lr = self._axis(xs, w * s)
        bt = self._axis(ys, h * s)
        return (lr[0], bt[0], lr[1], bt[1])

    @staticmethod
    def _axis(at, size):
        if 0 in at and 1 in at:
            return at[0], at[1]
        if 0 in at:
            return (at[0], at[0] + (at[.5] - at[0]) * 2) if .5 in at and not size else (at[0], at[0] + size)
        if 1 in at:
            return (at[1] - (at[1] - at[.5]) * 2, at[1]) if .5 in at and not size else (at[1] - size, at[1])
        return at[.5] - size / 2, at[.5] + size / 2

    def size_hint(self):
        w, h = self.width, self.height
        if self.kind == "FontString":
            sw, sh = self.string_size(w)
            return w or sw, h or sh
        return w, h

    def font_height(self):
        f = self.p.get("Font")
        seen = 0
        obj = self.p.get("FontObject")
        while f is None and obj is not None and seen < 20:
            ow = self.ui.widget(obj[0]) if obj and obj[0] is not None else None
            if ow is None:
                break
            f, obj, seen = ow.p.get("Font"), ow.p.get("FontObject"), seen + 1
        try:
            return float(f[1]) if f and len(f) > 1 and f[1] else 12.0
        except (TypeError, ValueError):
            return 12.0

    def string_size(self, wrap=0):
        text = self.text or ""
        text = re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|H.*?\|h|\|h", "", text)
        text = re.sub(r"\|T.*?\|t", "MM", text)
        if not text:
            return 0, 0
        fh = self.font_height()
        lines, width = 0, 0
        for line in text.split("\n"):
            lw = len(line) * fh * .5
            width = max(width, lw)
            lines += max(1, math.ceil(lw / wrap)) if wrap else 1
        return min(width, wrap) if wrap else width, lines * fh


class UI:
    W, H = 1365.33, 768.0

    def __init__(self, read_file, exe_names=None, parent_first=True):
        """read_file(path) -> text or None; exe_names: the strings of Wow.exe (None: no checks)."""
        self.lua = Lua()
        self.read = read_file
        self.exe = exe_names
        self.parent_first = parent_first
        self.pending_owner = None
        self.pending_frames = []
        self.version = 0
        self.now = 1000.0
        self.templates = {}
        self.addon_tables = {}
        self.widgets = []
        self.errors = []          # (where, message, traceback)
        self.log = []             # load messages, as in FrameXML.log
        self.unknown_api = {}     # C functions the client has and the mock does not: name -> calls
        self.auto = {}
        self.sent = []            # addon messages
        self.queue = []           # events to deliver on the next tick
        self.sounds = []
        self.context = "start"
        self.methods = {}
        self.screen = None
        self.event_frames = {}
        self.unknown_events = set()
        self.mouse = (0, 0)
        self.mouse_down = set()
        self.focus = None
        self._build_methods()
        self._install_api()
        self.lua.stdout = lambda text: self.log.append("print: " + text)

    # ---------------------------------------------------------------- errors and calls
    def fail(self, exc, where=None):
        value, tb = self.lua.report(exc) if isinstance(exc, BaseException) else (exc, "")
        self.errors.append((where or self.context, value if type(value) is str else self.lua.tostring(value), tb))

    def protect(self, f, args, where):
        """Calls a script as the client does: an error goes to the error handler and nothing else stops."""
        stack, depth = self.lua.stack, len(self.lua.stack)
        try:
            return self.lua.callv(f, args, where)
        except LuaError as e:
            del stack[depth:]
            self.fail(e, where)
            handler = self.lua.G.d.get("__errorhandler")
            if handler is not None:
                try:
                    self.lua.callv(handler, [e.value], "error handler")
                except LuaError as e2:
                    del stack[depth:]
                    self.errors.append((where, f"error in error handling: {self.lua.tostring(e2.value)}", e2.traceback))
            return []
        except RecursionError:
            del stack[depth:]
            self.errors.append((where, "Python recursion limit", ""))
            return []

    def widget(self, t):
        return t.w if type(t) is Table else None

    def dirty(self):
        self.version += 1

    # ---------------------------------------------------------------- object creation
    def in_exe(self, name):
        return self.exe is None or name in self.exe

    def _build_methods(self):
        import inspect
        table = {k: {} for k in TYPES}
        for kind, names in PLAIN.items():
            for name in names.split():
                table[kind][name] = self._plain(name)
        for attr, func in inspect.getmembers(self, callable):
            if attr.startswith("m_"):
                _, kind, name = attr.split("_", 2)
                table[kind][name] = func
        self.dropped = set()
        for kind in TYPES:
            chain, k = [], kind
            while k:
                chain.append(k)
                k = TYPES[k]
            t = Table()
            for k in reversed(chain):
                for name, func in table[k].items():
                    if self.in_exe(name):
                        t.d[name] = func
                    else:
                        self.dropped.add(name)
            meta = Table()
            meta.d["__index"] = t
            self.methods[kind] = (t, meta)
        self.method_names = {n for t, _ in self.methods.values() for n in t.d}

    def _plain(self, name):
        for prefix in ("Set", "Enable"):
            if name.startswith(prefix):
                key = name[len(prefix):] if prefix == "Set" else name[6:] + "Enabled"

                def setter(t, *a, _key=key):
                    self.widget(t).p[_key] = a
                return setter
        for prefix, default in (("Get", None), ("Is", False), ("Can", False)):
            if name.startswith(prefix):
                key = name[len(prefix):]
                defaults = {"Alpha": [1], "VertexColor": [1, 1, 1, 1], "TextColor": [1, 1, 1, 1], "ID": [0], "Spacing": [0],
                            "ShadowOffset": [0, 0], "ShadowColor": [0, 0, 0, 1], "BlendMode": ["BLEND"], "Order": [1],
                            "Duration": [0], "HitRectInsets": [0, 0, 0, 0], "Origin": ["CENTER", 0, 0],
                            "PushedTextOffset": [0, 0], "TextInsets": [0, 0, 0, 0], "BackdropColor": [1, 1, 1, 1],
                            "BackdropBorderColor": [1, 1, 1, 1], "CursorPosition": [0], "ValueStep": [1], "Depth": [0],
                            "EffectiveDepth": [0], "NumMessages": [0], "CurrentScroll": [0], "MaxLines": [128],
                            "Position": [0, 0, 0], "Facing": [0], "ModelScale": [1], "Zoom": [0], "ZoomLevels": [6],
                            "JustifyH": ["CENTER"], "JustifyV": ["MIDDLE"], "Change": [0], "TimeVisible": [120],
                            "FadeDuration": [3], "ColorRGB": [1, 1, 1], "NumLetters": [0], "StartDelay": [0], "EndDelay": [0],
                            "StatusBarColor": [1, 1, 1, 1], "StepsPerPage": [1], "Orientation": ["VERTICAL"],
                            "NumTooltips": [0], "ScrollOffset": [0], "HistoryLines": [0], "MinResize": [0, 0], "MaxResize": [0, 0]}

                def getter(t, *a, _key=key, _name=name):
                    p = self.widget(t).p
                    for k in (_key, _key.replace("MouseWheelEnabled", "MouseWheelEnabled"), _name):
                        if k in p:
                            v = list(p[k])
                            if _key == "TextColor" and len(v) == 3 or _key == "VertexColor" and len(v) == 3:
                                v.append(1)
                            return v
                    return list(defaults.get(_key, [default]))
                return getter

        def other(t, *a):
            return None
        return other

    def new(self, kind, name=None, parent=None):
        t = Table()
        t.meta = self.methods[kind][1]
        t.d[0] = object()
        w = Widget(self, kind, t)
        t.w = w
        self.widgets.append(w)
        w.name = name
        if name:
            self.lua.G.d[name] = t
            self.lua.G.order = None
        if parent is not None:
            self.attach(w, parent)
        self.dirty()
        return w

    def attach(self, w, parent):
        if w.parent is not None:
            for bag in (w.parent.children, w.parent.regions, w.parent.groups, w.parent.anims):
                if w in bag:
                    bag.remove(w)
        w.parent = parent
        if parent is None:
            return
        if w.kind in ("Texture", "FontString"):
            parent.regions.append(w)
        elif w.kind == "AnimationGroup":
            parent.groups.append(w)
        elif w.is_a("Animation"):
            parent.anims.append(w)
        else:
            parent.children.append(w)
            w.level = parent.level + 1

    # ---------------------------------------------------------------- scripts and events
    def run_script(self, w, name, *args):
        f = w.scripts.get(name)
        hooks = w.hooks.get(name)
        if f is None and not hooks:
            return
        where = f"{w.name or self.debug_name(w)}:{name}"
        g = self.lua.G.d
        old = g.get("this")
        g["this"] = w.t
        try:
            if f is not None:
                self.protect(f, [w.t, *args], where)
            for h in list(hooks or ()):
                self.protect(h, [w.t, *args], where + " (hook)")
        finally:
            if old is None:
                g.pop("this", None)
            else:
                g["this"] = old

    def debug_name(self, w):
        parts = []
        while w is not None:
            if w.name:
                parts.append(w.name)
                break
            key = None
            if w.parent is not None:
                for k, v in w.parent.t.d.items():
                    if v is w.t and type(k) is str:
                        key = k
                        break
            parts.append(key or w.kind)
            w = w.parent
        return ".".join(reversed(parts))

    def fire(self, event, *args):
        for w in list(self.widgets):
            if (event in w.events or w.all_events) and "OnEvent" in w.scripts or w.hooks.get("OnEvent") and event in w.events:
                self.run_script(w, "OnEvent", event, *args)

    def set_shown(self, w, shown):
        if w.shown == shown:
            return
        before = w.visible()
        w.shown = shown
        if w.kind in ("Texture", "FontString"):
            return
        after = w.visible()
        if before != after:
            self.cascade(w, after)

    def cascade(self, w, visible):
        name = "OnShow" if visible else "OnHide"
        if self.parent_first:
            self.run_script(w, name)
        for c in list(w.children):
            if c.shown and w.visible() == visible:
                self.cascade(c, visible)
        if not self.parent_first:
            self.run_script(w, name)

    def tick(self, elapsed=0.05, times=1):
        for _ in range(times):
            self.now += elapsed
            queue, self.queue = self.queue, []
            for event, args in queue:
                self.fire(event, *args)
            for w in list(self.widgets):
                if "OnSizeChanged" in w.scripts or "OnSizeChanged" in w.hooks:
                    r = w.solve()
                    if r:
                        s = w.eff_scale()
                        size = (round((r[2] - r[0]) / s, 3), round((r[3] - r[1]) / s, 3))
                        if w.last_size != size:
                            w.last_size = size
                            self.run_script(w, "OnSizeChanged", *size)
                if w.kind == "AnimationGroup" and w.playing:
                    self.advance(w, elapsed)
                if ("OnUpdate" in w.scripts or "OnUpdate" in w.hooks) and w.visible() and w.is_a("Frame"):
                    self.run_script(w, "OnUpdate", elapsed)

    def advance(self, g, elapsed):
        g.time += elapsed
        order = {}
        for a in g.anims:
            total = sum(float((a.p.get(k) or [0])[0] or 0) for k in ("Duration", "StartDelay", "EndDelay"))
            o = (a.p.get("Order") or [1])[0]
            order[o] = max(order.get(o, 0), total)
        if g.time >= sum(order.values()):
            looping = (g.p.get("Looping") or ["NONE"])[0]
            if looping in ("REPEAT", "BOUNCE"):
                g.time = 0
                self.run_script(g, "OnLoop", "NONE")
            else:
                g.playing, g.time = False, 0
                for a in g.anims:
                    self.run_script(a, "OnFinished", False)
                self.run_script(g, "OnFinished", False)

    # ---------------------------------------------------------------- argument checks
    def usage(self, w, method, text):
        self.lua.error(f"Usage: {w.name or '<unnamed>'}:{method}({text})")

    def num(self, w, method, v, text):
        n = tonum(v) if type(v) is not bool else None
        if n is None:
            self.usage(w, method, text)
        return n

    # ---------------------------------------------------------------- methods: UIObject, Region
    def m_UIObject_GetObjectType(self, t):
        return self.widget(t).kind

    def m_UIObject_GetName(self, t):
        return self.widget(t).name

    def m_UIObject_IsObjectType(self, t, kind):
        return self.widget(t).is_a(kind)

    def m_UIObject_GetParent(self, t):
        w = self.widget(t)
        return w.parent.t if w.parent else None

    def m_Region_SetParent(self, t, parent=None):
        w = self.widget(t)
        if type(parent) is str:
            parent = self.lua.G.d.get(parent)
        p = self.widget(parent)
        was = w.visible()
        self.attach(w, p)
        self.dirty()
        now = w.visible()
        if was != now and w.is_a("Frame"):
            self.cascade(w, now)

    def m_Region_Show(self, t):
        self.set_shown(self.widget(t), True)

    def m_Region_Hide(self, t):
        self.set_shown(self.widget(t), False)

    def m_Region_IsShown(self, t):
        return 1 if self.widget(t).shown else None

    def m_Region_IsVisible(self, t):
        return 1 if self.widget(t).visible() else None

    def m_Region_SetWidth(self, t, v=None):
        w = self.widget(t)
        w.width = self.num(w, "SetWidth", v, "width")
        self.dirty()

    def m_Region_SetHeight(self, t, v=None):
        w = self.widget(t)
        w.height = self.num(w, "SetHeight", v, "height")
        self.dirty()

    def m_Region_SetSize(self, t, x=None, y=None):
        w = self.widget(t)
        w.width, w.height = self.num(w, "SetSize", x, "width, height"), self.num(w, "SetSize", y, "width, height")
        self.dirty()

    def _size(self, w):
        r = w.solve() if w.points else None
        if r:
            s = w.eff_scale()
            return (r[2] - r[0]) / s, (r[3] - r[1]) / s
        return w.size_hint()

    def m_Region_GetWidth(self, t):
        return round(self._size(self.widget(t))[0], 4)

    def m_Region_GetHeight(self, t):
        return round(self._size(self.widget(t))[1], 4)

    def m_Region_GetSize(self, t):
        a, b = self._size(self.widget(t))
        return [round(a, 4), round(b, 4)]

    def _edge(self, t, f):
        w = self.widget(t)
        r = w.solve()
        return None if r is None else round(f(r) / w.eff_scale(), 4)

    def m_Region_GetLeft(self, t):
        return self._edge(t, lambda r: r[0])

    def m_Region_GetBottom(self, t):
        return self._edge(t, lambda r: r[1])

    def m_Region_GetRight(self, t):
        return self._edge(t, lambda r: r[2])

    def m_Region_GetTop(self, t):
        return self._edge(t, lambda r: r[3])

    def m_Region_GetCenter(self, t):
        x = self._edge(t, lambda r: (r[0] + r[2]) / 2)
        return None if x is None else [x, self._edge(t, lambda r: (r[1] + r[3]) / 2)]

    def m_Region_GetRect(self, t):
        x = self._edge(t, lambda r: r[0])
        return None if x is None else [x, self._edge(t, lambda r: r[1]), self._edge(t, lambda r: r[2] - r[0]),
                                       self._edge(t, lambda r: r[3] - r[1])]

    def m_Region_IsMouseOver(self, t, top=0, bottom=0, left=0, right=0):
        r = self.widget(t).solve()
        x, y = self.mouse
        return bool(r and r[0] + left <= x <= r[2] + right and r[1] + bottom <= y <= r[3] + top)

    def _rel(self, w, method, v):
        if v is None:
            return None
        if type(v) is str:
            name = v
            if "$parent" in name:
                name = name.replace("$parent", self.parent_name(w))
            v = self.lua.G.d.get(name)
            if v is None:
                self.lua.error(f"{w.name or '<unnamed>'}:{method}(): Couldn't find region named '{name}'")
        r = self.widget(v)
        if r is None:
            self.usage(w, method, '"point" [, region or nil] [, "relativePoint"] [, offsetX, offsetY]')
        x, seen = r, 0
        if r is w:
            self.lua.error(f"{w.name or '<unnamed>'}:{method}(): trying to anchor to itself")
        # the client refuses anchors that depend on the region itself
        todo, done = [r], set()
        while todo and seen < 5000:
            x = todo.pop()
            seen += 1
            for rel, *_ in x.points.values():
                if rel is w:
                    self.lua.error(f"{w.name or '<unnamed>'}:{method}(): {r.name or '<unnamed>'} is dependent on this")
                if rel is not None and id(rel) not in done:
                    done.add(id(rel))
                    todo.append(rel)
        return r

    def m_Region_SetPoint(self, t, point=None, *a):
        w = self.widget(t)
        point = point.upper() if type(point) is str else None
        usage = '"point" [, region or nil] [, "relativePoint"] [, offsetX, offsetY]'
        if point not in POINTS:
            self.usage(w, "SetPoint", usage)
        rel, relpoint, x, y = w.parent, point, 0, 0
        a = list(a)
        if a and (type(a[0]) in (int, float) or type(a[0]) is str and tonum(a[0]) is not None):
            x, y = tonum(a[0]), tonum(a[1]) if len(a) > 1 else 0
        elif a:
            if a[0] is not None:
                rel = self._rel(w, "SetPoint", a[0])
            elif len(a) >= 1:
                rel = None
            rest = a[1:]
            if rest and type(rest[0]) is str and rest[0].upper() in POINTS:
                relpoint = rest.pop(0).upper()
            elif rest and type(rest[0]) is str and tonum(rest[0]) is None:
                self.usage(w, "SetPoint", usage)
            elif rest and rest[0] is None:
                rest.pop(0)
            x = tonum(rest[0]) if rest and rest[0] is not None else 0
            y = tonum(rest[1]) if len(rest) > 1 and rest[1] is not None else 0
        w.points.pop(point, None)
        w.points[point] = (rel, relpoint, x or 0, y or 0)
        self.dirty()

    def m_Region_SetAllPoints(self, t, rel=None):
        w = self.widget(t)
        r = self._rel(w, "SetAllPoints", rel) if rel is not None and rel is not True else w.parent
        w.points = {"TOPLEFT": (r, "TOPLEFT", 0, 0), "BOTTOMRIGHT": (r, "BOTTOMRIGHT", 0, 0)}
        self.dirty()

    def m_Region_ClearAllPoints(self, t):
        self.widget(t).points = {}
        self.dirty()

    def m_Region_GetNumPoints(self, t):
        return len(self.widget(t).points)

    def m_Region_GetPoint(self, t, i=1):
        items = list(self.widget(t).points.items())
        if not 1 <= i <= len(items):
            return None
        p, (rel, relpoint, x, y) = items[int(i) - 1]
        return [p, rel.t if rel else None, relpoint, x, y]

    def m_Region_CreateAnimationGroup(self, t, name=None, template=None):
        return self.create("AnimationGroup", name, self.widget(t), template).t

    # ---------------------------------------------------------------- Texture, FontString
    def m_LayeredRegion_SetDrawLayer(self, t, layer=None, sub=0):
        self.widget(t).layer = layer

    def m_LayeredRegion_GetDrawLayer(self, t):
        return self.widget(t).layer

    def m_Texture_SetTexture(self, t, *a):
        w = self.widget(t)
        v = a[0] if a else None
        if type(v) is Table:
            self.usage(w, "SetTexture", '"texture"')
        if type(v) in (int, float) and len(a) >= 3:
            w.texture = tuple(a)
        elif type(v) in (int, float):
            w.texture = str(v)
        else:
            w.texture = v
        return 1

    def m_Texture_GetTexture(self, t):
        v = self.widget(t).texture
        return "SolidTexture" if type(v) is tuple else re.sub(r"(?i)\.(blp|tga)$", "", v) if v else None

    def m_Texture_SetTexCoord(self, t, *a):
        w = self.widget(t)
        n = [self.num(w, "SetTexCoord", x, "ULx, ULy, LLx, LLy, URx, URy, LRx, LRy or minX, maxX, minY, maxY") for x in a]
        if len(n) == 8:
            w.coord = tuple(n)
        elif len(n) >= 4:
            left, r, top, b = n[:4]
            w.coord = (left, top, left, b, r, top, r, b)
        else:
            self.usage(w, "SetTexCoord", "minX, maxX, minY, maxY")

    def m_Texture_GetTexCoord(self, t):
        return list(self.widget(t).coord)

    def m_FontString_SetText(self, t, text=None, *_):
        w = self.widget(t)
        if text is not None and type(text) not in (str, int, float):
            self.usage(w, "SetText", '"text"')
        w.text = None if text is None else self.lua.tostring(text)
        self.dirty()

    def m_FontString_GetText(self, t):
        return self.widget(t).text or None

    def m_FontString_SetFormattedText(self, t, fmt=None, *a):
        self.widget(t).text = self.lua.callv(self.lua.G.d["format"], [fmt, *a], "SetFormattedText")[0]
        self.dirty()

    def m_FontString_GetStringWidth(self, t):
        return self.widget(t).string_size()[0]

    def m_FontString_GetStringHeight(self, t):
        w = self.widget(t)
        return w.string_size(w.width)[1]

    # ---------------------------------------------------------------- Frame
    def _script_ok(self, w, name, method):
        if type(name) is not str:
            self.usage(w, method, '"type", function')

    def m_Frame_SetScript(self, t, name=None, f=None):
        w = self.widget(t)
        self._script_ok(w, name, "SetScript")
        if f is None:
            w.scripts.pop(name, None)
        elif typename(f) != "function":
            self.usage(w, "SetScript", '"type", function')
        else:
            w.scripts[name] = f
        w.hooks.pop(name, None)

    def m_Frame_GetScript(self, t, name=None):
        return self.widget(t).scripts.get(name)

    def m_Frame_HasScript(self, t, name=None):
        w = self.widget(t)
        return name in SCRIPT_ARGS and not (name in ("OnClick",) and not w.is_a("Button")) or name in (
            "OnLoad", "OnShow", "OnHide", "OnDragStop", "OnReceiveDrag", "OnEnterPressed", "OnEscapePressed", "OnTabPressed", "OnSpacePressed")

    def m_Frame_HookScript(self, t, name=None, f=None):
        w = self.widget(t)
        self._script_ok(w, name, "HookScript")
        w.hooks.setdefault(name, []).append(f)

    m_AnimationGroup_SetScript = m_Animation_SetScript = m_Frame_SetScript
    m_AnimationGroup_GetScript = m_Animation_GetScript = m_Frame_GetScript
    m_AnimationGroup_HookScript = m_Animation_HookScript = m_Frame_HookScript

    def m_Frame_RegisterEvent(self, t, event=None):
        w = self.widget(t)
        if type(event) is not str:
            self.usage(w, "RegisterEvent", '"event"')
        if self.in_exe(event):
            w.events.add(event)
        else:
            self.unknown_events.add(event)

    def m_Frame_UnregisterEvent(self, t, event=None):
        self.widget(t).events.discard(event)

    def m_Frame_UnregisterAllEvents(self, t):
        w = self.widget(t)
        w.events, w.all_events = set(), False

    def m_Frame_RegisterAllEvents(self, t):
        self.widget(t).all_events = True

    def m_Frame_IsEventRegistered(self, t, event=None):
        w = self.widget(t)
        return 1 if event in w.events or w.all_events else None

    def m_Frame_CreateTexture(self, t, name=None, layer=None, template=None, sub=None):
        w = self.widget(t)
        if type(name) is str and "$parent" in name:
            name = name.replace("$parent", self.parent_name(w, own=True))
        r = self.new("Texture", name, w)
        r.layer = layer or "ARTWORK"
        self._inherit(r, template, "CreateTexture")
        return r.t

    def m_Frame_CreateFontString(self, t, name=None, layer=None, template=None):
        w = self.widget(t)
        if type(name) is str and "$parent" in name:
            name = name.replace("$parent", self.parent_name(w, own=True))
        r = self.new("FontString", name, w)
        r.layer = layer or "ARTWORK"
        self._inherit(r, template, "CreateFontString")
        return r.t

    def m_Frame_CreateTitleRegion(self, t):
        w = self.widget(t)
        w.p["TitleRegion_"] = r = self.new("Texture", None, w)
        w.regions.remove(r)
        return r.t

    def m_Frame_GetTitleRegion(self, t):
        r = self.widget(t).p.get("TitleRegion_")
        return r.t if r else None

    def _inherit(self, r, template, method):
        if template is None:
            return
        if type(template) is not str:
            self.usage(r.parent, method, '"name", "layer", "template"')
        for name in re.split(r"\s*,\s*", template.strip()):
            if name in self.templates:
                self.apply(r, self.templates[name], template=True)
            elif self.widget(self.lua.G.d.get(name)) and self.widget(self.lua.G.d.get(name)).kind == "Font" and r.kind == "FontString":
                r.p["FontObject"] = (self.lua.G.d[name],)
            else:
                self.lua.error(f"{method}: Couldn't find inherited node \"{name}\"")

    def m_Frame_GetChildren(self, t):
        return [c.t for c in self.widget(t).children]

    def m_Frame_GetNumChildren(self, t):
        return len(self.widget(t).children)

    def m_Frame_GetRegions(self, t):
        return [c.t for c in self.widget(t).regions]

    def m_Frame_GetNumRegions(self, t):
        return len(self.widget(t).regions)

    def m_Frame_SetAttribute(self, t, name=None, value=None, *more):
        w = self.widget(t)
        if type(name) is str:
            name_ = name.lower()
            if value is None:
                w.attrs.pop(name_, None)
            else:
                w.attrs[name_] = value
            self.run_script(w, "OnAttributeChanged", name_, value)

    def m_Frame_GetAttribute(self, t, a=None, b=None, c=None):
        at = self.widget(t).attrs
        if b is None and c is None:
            return at.get(a.lower()) if type(a) is str else None
        for p in (a or "", "*"):
            for s in (c or "", "*"):
                v = at.get(f"{p}{b}{s}".lower())
                if v is not None:
                    return v
        return at.get(str(b).lower())

    def m_Frame_SetScale(self, t, v=None):
        w = self.widget(t)
        w.scale = self.num(w, "SetScale", v, "scale")
        if w.scale <= 0:
            self.lua.error(f"{w.name or '<unnamed>'}:SetScale(): Scale must be > 0")
        self.dirty()

    def m_Frame_GetScale(self, t):
        return self.widget(t).scale

    def m_Frame_GetEffectiveScale(self, t):
        return self.widget(t).eff_scale()

    def m_Frame_GetEffectiveAlpha(self, t):
        a, w = 1, self.widget(t)
        while w:
            a *= (w.p.get("Alpha") or [1])[0]
            w = w.parent
        return a

    def m_Frame_SetFrameLevel(self, t, v=None):
        w = self.widget(t)
        v = self.num(w, "SetFrameLevel", v, "level")
        if v < 0:
            self.lua.error(f"{w.name or '<unnamed>'}:SetFrameLevel(): Passed negative frame level: {v}")
        delta = v - w.level
        todo = [w]
        while todo:
            x = todo.pop()
            x.level += delta
            todo.extend(x.children)

    def m_Frame_GetFrameLevel(self, t):
        return self.widget(t).level

    def m_Frame_SetFrameStrata(self, t, v=None):
        w = self.widget(t)
        if type(v) is not str or v.upper() not in STRATA:
            self.usage(w, "SetFrameStrata", '"strata"')
        w.strata = v.upper()

    def m_Frame_GetFrameStrata(self, t):
        return self.widget(t).eff_strata()

    def m_Frame_Raise(self, t):
        w = self.widget(t)
        w.level = max([x.level for x in self.widgets if x.is_a("Frame")] + [0]) + 1 if w.p.get("Toplevel") else w.level

    def m_Frame_Lower(self, t):
        return None

    def m_Frame_GetID(self, t):
        return (self.widget(t).p.get("ID") or [0])[0]

    def m_Frame_IsMouseEnabled(self, t):
        v = self.widget(t).p.get("MouseEnabled")
        return bool(v and v[0]) if v is not None else self.widget(t).is_a("Button")

    # ---------------------------------------------------------------- Button
    def _enable(self, t, on):
        w = self.widget(t)
        if w.enabled != on:
            w.enabled = on
            self.run_script(w, "OnEnable" if on else "OnDisable")

    def m_Button_Enable(self, t):
        self._enable(t, True)

    def m_Button_Disable(self, t):
        self._enable(t, False)

    def m_Button_IsEnabled(self, t):
        return 1 if self.widget(t).enabled else 0

    def m_Button_GetButtonState(self, t):
        w = self.widget(t)
        return (w.p.get("ButtonState") or ["NORMAL"])[0] if w.enabled else "DISABLED"

    def m_Button_Click(self, t, button="LeftButton", down=False):
        w = self.widget(t)
        if not w.enabled:
            return
        if w.is_a("CheckButton"):
            w.p["Checked"] = (not (w.p.get("Checked") or [None])[0],)
        for s in ("PreClick", "OnClick", "PostClick"):
            self.run_script(w, s, button or "LeftButton", down)

    def _button_text(self, w):
        fs = w.p.get("FontString_")
        if fs is None:
            fs = self.new("FontString", None, w)
            fs.points = {"CENTER": (w, "CENTER", 0, 0)}
            fs.p["FontObject"] = w.p.get("NormalFontObject") or ()
            w.p["FontString_"] = fs
        return fs

    def m_Button_SetText(self, t, text=None, *_):
        self.m_FontString_SetText(self._button_text(self.widget(t)).t, text)

    def m_Button_SetFormattedText(self, t, *a):
        self.m_FontString_SetFormattedText(self._button_text(self.widget(t)).t, *a)

    def m_Button_GetText(self, t):
        fs = self.widget(t).p.get("FontString_")
        return fs.text if fs else None

    def m_Button_SetFontString(self, t, fs=None):
        self.widget(t).p["FontString_"] = self.widget(fs)

    def m_Button_GetFontString(self, t):
        fs = self.widget(t).p.get("FontString_")
        return fs.t if fs else None

    def m_Button_GetTextWidth(self, t):
        fs = self.widget(t).p.get("FontString_")
        return fs.string_size()[0] if fs else 0

    def m_Button_GetTextHeight(self, t):
        fs = self.widget(t).p.get("FontString_")
        return fs.string_size()[1] if fs else 0

    def _tex(self, w, which, v, more=()):
        cur = w.p.get("Tex" + which)
        r = self.widget(v)
        if r is not None:
            w.p["Tex" + which] = r
            if r.parent is not w:
                self.attach(r, w)
        elif v is None or v == "":
            if cur:
                cur.texture = None
        else:
            if cur is None:
                cur = w.p["Tex" + which] = self.new("Texture", None, w)
                cur.points = {"TOPLEFT": (w, "TOPLEFT", 0, 0), "BOTTOMRIGHT": (w, "BOTTOMRIGHT", 0, 0)}
            cur.texture = v if type(v) is str else str(v)
            if more and type(more[0]) is str:
                cur.p["BlendMode"] = (more[0],)
        r = w.p.get("Tex" + which)
        if r:
            r.p["role"] = which

    def _gettex(self, w, which):
        r = w.p.get("Tex" + which)
        return r.t if r else None

    def m_CheckButton_SetChecked(self, t, v=None):
        self.widget(t).p["Checked"] = (bool(v) and v != 0,)

    def m_CheckButton_GetChecked(self, t):
        return 1 if (self.widget(t).p.get("Checked") or [None])[0] else None

    # ---------------------------------------------------------------- EditBox
    def m_EditBox_SetText(self, t, text=None):
        w = self.widget(t)
        if text is None:
            self.usage(w, "SetText", '"text"')
        text = self.lua.tostring(text)
        changed = text != w.text
        w.text = text
        if changed:
            self.run_script(w, "OnTextChanged", False)

    def m_EditBox_GetText(self, t):
        return self.widget(t).text or ""

    def m_EditBox_SetNumber(self, t, n=None):
        self.m_EditBox_SetText(t, n)

    def m_EditBox_GetNumber(self, t):
        return tonum(self.widget(t).text or "") or 0

    def m_EditBox_SetFocus(self, t):
        w = self.widget(t)
        if self.focus is not w:
            if self.focus:
                self.m_EditBox_ClearFocus(self.focus.t)
            self.focus = w
            self.run_script(w, "OnEditFocusGained")

    def m_EditBox_ClearFocus(self, t):
        w = self.widget(t)
        if self.focus is w:
            self.focus = None
            self.run_script(w, "OnEditFocusLost")

    def m_EditBox_HasFocus(self, t):
        return 1 if self.focus is self.widget(t) else None

    # ---------------------------------------------------------------- Slider, StatusBar, ScrollFrame
    def m_Slider_SetValue(self, t, v=None):
        w = self.widget(t)
        v = self.num(w, "SetValue", v, "value")
        lo, hi = (list(w.p.get("MinMaxValues") or (0, 0)) + [0, 0])[:2]
        v = max(lo, min(hi, v))
        if v != w.value:
            w.value = v
            self.run_script(w, "OnValueChanged", v)

    def m_Slider_GetValue(self, t):
        return self.widget(t).value

    def m_Slider_SetMinMaxValues(self, t, lo=None, hi=None):
        w = self.widget(t)
        lo, hi = self.num(w, "SetMinMaxValues", lo, "min, max"), self.num(w, "SetMinMaxValues", hi, "min, max")
        old = w.p.get("MinMaxValues")
        w.p["MinMaxValues"] = (lo, hi)
        if old != (lo, hi):
            self.run_script(w, "OnMinMaxChanged", lo, hi)
            v = max(lo, min(hi, w.value))
            if v != w.value:
                w.value = v
                self.run_script(w, "OnValueChanged", v)

    def m_Slider_GetMinMaxValues(self, t):
        return list(self.widget(t).p.get("MinMaxValues") or (0, 0))

    def m_Slider_SetThumbTexture(self, t, v=None, layer=None):
        self._tex(self.widget(t), "Thumb", v)

    def m_Slider_GetThumbTexture(self, t):
        return self._gettex(self.widget(t), "Thumb")

    def m_Slider_Enable(self, t):
        self.widget(t).enabled = True

    def m_Slider_Disable(self, t):
        self.widget(t).enabled = False

    def m_Slider_IsEnabled(self, t):
        return 1 if self.widget(t).enabled else 0

    m_StatusBar_SetValue, m_StatusBar_GetValue = m_Slider_SetValue, m_Slider_GetValue
    m_StatusBar_SetMinMaxValues, m_StatusBar_GetMinMaxValues = m_Slider_SetMinMaxValues, m_Slider_GetMinMaxValues

    def m_StatusBar_SetStatusBarTexture(self, t, v=None, layer=None):
        self._tex(self.widget(t), "Bar", v)

    def m_StatusBar_GetStatusBarTexture(self, t):
        return self._gettex(self.widget(t), "Bar")

    def m_ScrollFrame_SetScrollChild(self, t, c=None):
        w, child = self.widget(t), self.widget(self.lua.G.d.get(c) if type(c) is str else c)
        w.p["Child"] = child
        if child:
            if child.parent is not w:
                self.attach(child, w)
            child.points = {"TOPLEFT": (w, "TOPLEFT", 0, 0)}
        self.dirty()

    def m_ScrollFrame_GetScrollChild(self, t):
        c = self.widget(t).p.get("Child")
        return c.t if c else None

    def m_ScrollFrame_SetVerticalScroll(self, t, v=None):
        w = self.widget(t)
        v = self.num(w, "SetVerticalScroll", v, "offset")
        w.p["VScroll"] = v
        c = w.p.get("Child")
        if c:
            c.points = {"TOPLEFT": (w, "TOPLEFT", -w.p.get("HScroll", 0), v)}
        self.dirty()
        self.run_script(w, "OnVerticalScroll", v)

    def m_ScrollFrame_GetVerticalScroll(self, t):
        return self.widget(t).p.get("VScroll", 0)

    def m_ScrollFrame_SetHorizontalScroll(self, t, v=None):
        w = self.widget(t)
        w.p["HScroll"] = self.num(w, "SetHorizontalScroll", v, "offset")
        self.run_script(w, "OnHorizontalScroll", v)

    def m_ScrollFrame_GetHorizontalScroll(self, t):
        return self.widget(t).p.get("HScroll", 0)

    def m_ScrollFrame_GetVerticalScrollRange(self, t):
        w = self.widget(t)
        c = w.p.get("Child")
        return max(0, self._size(c)[1] - self._size(w)[1]) if c else 0

    def m_ScrollFrame_GetHorizontalScrollRange(self, t):
        w = self.widget(t)
        c = w.p.get("Child")
        return max(0, self._size(c)[0] - self._size(w)[0]) if c else 0

    def m_ScrollFrame_UpdateScrollChildRect(self, t):
        w = self.widget(t)
        self.run_script(w, "OnScrollRangeChanged", self.m_ScrollFrame_GetHorizontalScrollRange(t), self.m_ScrollFrame_GetVerticalScrollRange(t))

    # ---------------------------------------------------------------- GameTooltip
    def _line(self, w, i, side):
        name = f"{w.name}Text{side}{i}"
        t = self.lua.G.d.get(name)
        if t is None:
            r = self.new("FontString", name, w)
            t = r.t
        return self.widget(t)

    def m_GameTooltip_ClearLines(self, t):
        w = self.widget(t)
        for i in range(1, w.p.get("Lines", 0) + 1):
            for side in ("Left", "Right"):
                fs = self._line(w, i, side)
                fs.text, fs.shown = None, False
        w.p["Lines"] = 0

    def m_GameTooltip_SetOwner(self, t, owner=None, *a):
        w = self.widget(t)
        if self.widget(owner) is None:
            self.usage(w, "SetOwner", "frame, \"anchorType\"")
        self.m_GameTooltip_ClearLines(t)
        w.p["Owner"] = owner
        self.set_shown(w, False)

    def m_GameTooltip_GetOwner(self, t):
        return self.widget(t).p.get("Owner")

    def m_GameTooltip_IsOwned(self, t, f=None):
        return 1 if self.widget(t).p.get("Owner") is f and f is not None else None

    def m_GameTooltip_SetAnchorType(self, t, *a):
        self.widget(t).p["AnchorType"] = a

    def m_GameTooltip_GetAnchorType(self, t):
        return (self.widget(t).p.get("AnchorType") or ["ANCHOR_NONE"])[0]

    def m_GameTooltip_NumLines(self, t):
        return self.widget(t).p.get("Lines", 0)

    def _add(self, w, left, right=None):
        i = w.p["Lines"] = w.p.get("Lines", 0) + 1
        fs = self._line(w, i, "Left")
        fs.text, fs.shown = left, True
        r = self._line(w, i, "Right")
        r.text, r.shown = right, right is not None

    def m_GameTooltip_AddLine(self, t, text=None, *a):
        w = self.widget(t)
        if type(text) not in (str, int, float):
            self.usage(w, "AddLine", '"text" [, r, g, b [, wrap]]')
        self._add(w, self.lua.tostring(text))

    def m_GameTooltip_AddDoubleLine(self, t, a=None, b=None, *c):
        w = self.widget(t)
        if type(a) not in (str, int, float) or type(b) not in (str, int, float):
            self.usage(w, "AddDoubleLine", '"text1", "text2"')
        self._add(w, self.lua.tostring(a), self.lua.tostring(b))

    def m_GameTooltip_SetText(self, t, text=None, *a):
        w = self.widget(t)
        if type(text) not in (str, int, float):
            self.usage(w, "SetText", '"text" [, color, alphaValue, textWrap]')
        self.m_GameTooltip_ClearLines(t)
        self._add(w, self.lua.tostring(text))
        self.set_shown(w, True)

    def m_GameTooltip_SetHyperlink(self, t, link=None, *a):
        w = self.widget(t)
        if type(link) is not str:
            self.usage(w, "SetHyperlink", '"link"')
        self.m_GameTooltip_ClearLines(t)
        m = re.search(r"(spell|item|talent|enchant):(-?\d+)", link)
        if not m:
            self.lua.error("Unknown link type")
        lines = self.link_lines(m.group(1), int(m.group(2)))
        for line in lines:
            self._add(w, *line)
        if lines:
            self.set_shown(w, True)
            self.run_script(w, "OnTooltipSetSpell" if m.group(1) == "spell" else "OnTooltipSetItem")

    def m_GameTooltip_SetSpellByID(self, t, spell=None):
        # like Wow.exe: only spells the player knows
        known = self.lua.callv(self.lua.G.get("IsSpellKnown"), [spell], "IsSpellKnown")
        if known and known[0]:
            self.m_GameTooltip_SetHyperlink(t, f"spell:{int(self.num(self.widget(t), 'SetSpellByID', spell, 'spellID'))}")

    def link_lines(self, kind, ident):
        return [(f"{kind} {ident}",), (f"Description of {kind} {ident}.",)]

    # ---------------------------------------------------------------- animations, fonts
    def m_AnimationGroup_Play(self, t):
        w = self.widget(t)
        if not w.playing:
            w.playing, w.time = True, 0
            self.run_script(w, "OnPlay")

    def m_AnimationGroup_Stop(self, t):
        w = self.widget(t)
        if w.playing:
            w.playing = False
            self.run_script(w, "OnStop", True)

    def m_AnimationGroup_Pause(self, t):
        self.widget(t).playing = False

    def m_AnimationGroup_Finish(self, t):
        w = self.widget(t)
        w.p["Looping"] = ("NONE",)

    def m_AnimationGroup_IsPlaying(self, t):
        return 1 if self.widget(t).playing else None

    def m_AnimationGroup_IsDone(self, t):
        return None if self.widget(t).playing else 1

    def m_AnimationGroup_IsPaused(self, t):
        return None

    def m_AnimationGroup_GetProgress(self, t):
        return 0

    def m_AnimationGroup_GetDuration(self, t):
        return sum((a.p.get("Duration") or [0])[0] for a in self.widget(t).anims)

    def m_AnimationGroup_SetLooping(self, t, v=None):
        self.widget(t).p["Looping"] = (v,)

    def m_AnimationGroup_GetLooping(self, t):
        return (self.widget(t).p.get("Looping") or ["NONE"])[0]

    def m_AnimationGroup_GetLoopState(self, t):
        return "NONE"

    def m_AnimationGroup_GetAnimations(self, t):
        return [a.t for a in self.widget(t).anims]

    def m_AnimationGroup_CreateAnimation(self, t, kind="Animation", name=None, template=None):
        k = WIDGET_ELEMENTS.get(kind.lower(), "Animation")
        return self.create(k, name, self.widget(t), template).t

    def m_Animation_Play(self, t):
        self.m_AnimationGroup_Play(self.widget(t).parent.t)

    def m_Animation_Stop(self, t):
        self.m_AnimationGroup_Stop(self.widget(t).parent.t)

    def m_Animation_IsPlaying(self, t):
        return self.m_AnimationGroup_IsPlaying(self.widget(t).parent.t)

    def m_Animation_GetRegionParent(self, t):
        return self.widget(t).parent.parent.t

    def m_Animation_GetProgress(self, t):
        return 0

    m_Animation_GetSmoothProgress = m_Animation_GetElapsed = m_Animation_GetProgress

    def m_Animation_SetParent(self, t, p=None):
        self.attach(self.widget(t), self.widget(p))

    # ---------------------------------------------------------------- CreateFrame and XML
    def parent_name(self, w, own=False):
        p = w if own else w.parent
        while p is not None and not p.name:
            p = p.parent
        return p.name if p else ""

    def create(self, kind, name, parent, template=None, from_lua=True):
        if type(name) is str and "$parent" in name:
            p = parent
            while p is not None and not p.name:
                p = p.parent
            name = name.replace("$parent", p.name if p else "")
        w = self.new(kind, name, parent)
        chain = []
        if template:
            for n in re.split(r"\s*,\s*", template.strip()):
                node = self.templates.get(n)
                if node is None:
                    self.lua.error(f"CreateFrame(): Couldn't find inherited node: {n}")
                chain.append(node)
        for node in chain:
            self.apply(w, node, template=True)
        self.finish(w)
        return w

    def finish(self, w):
        """The last step of creating an object from Lua or XML: OnLoad, then OnShow when it is visible."""
        self.run_script(w, "OnLoad")
        if w.is_a("Frame") and w.visible() and self.booted_visible(w):
            self.run_script(w, "OnShow")

    def booted_visible(self, w):
        return self.lua.G.d.get("UIParent") is not None

    def file_text(self, base, ref):
        ref = ref.replace("/", "\\")
        full = (base + "\\" + ref) if base else ref
        parts = []
        for part in full.split("\\"):
            if part == "..":
                if parts:
                    parts.pop()
            elif part not in ("", "."):
                parts.append(part)
        path = "\\".join(parts)
        text = self.read(path)
        if text is None:
            text = self.read(ref)
            path = ref if text is not None else path
        return path, text

    def load_file(self, path, base=""):
        path, text = self.file_text(base, path)
        if text is None:
            self.log.append(f"Couldn't open {path}")
            return
        if text[:3] == "\xef\xbb\xbf":
            text = text[3:]
        if path.lower().endswith(".lua"):
            self.run_lua(text, path)
        else:
            self.load_xml(text, path)

    def run_lua(self, text, path):
        old, self.context = self.context, path
        try:
            f = self.lua.load(text, path)
        except LuaError as e:
            self.fail(e)
        else:
            # An addon's files get its name and a table they share.
            m = re.match(r"(?i)interface\\addons\\([^\\]+)\\", path)
            args = [m.group(1), self.addon_tables.setdefault(m.group(1).lower(), Table())] if m else []
            self.protect(f, args, path)
        self.context = old

    def load_xml(self, text, path):
        old, self.context = self.context, path
        base = path.rsplit("\\", 1)[0]
        for node in parse_xml(text).kids:
            if node.tag == "script":
                if node.get("file"):
                    self.load_file(node.get("file"), base)
                else:
                    self.run_lua(node.text, f"{path}:<Script>")
            elif node.tag == "include":
                self.load_file(node.get("file"), base)
            elif node.tag == "font":
                self.make_font(node)
            elif truthy(node.get("virtual")):
                name = node.get("name")
                if name in self.templates:
                    self.log.append(f"{path}: Virtual object named {name} already exists")
                else:
                    self.templates[name] = node
            elif node.tag in WIDGET_ELEMENTS:
                self.make(node, None)
            else:
                self.log.append(f"{path}:{node.line}: unrecognized element {node.tag}")
        self.context = old

    def make_font(self, node):
        name = node.get("name")
        g = self.lua.G.d
        w = self.widget(g.get(name)) if name else None
        if w is None:
            w = self.new("Font", name)
        self.font_props(w, node)

    def font_props(self, w, node):
        inherits = node.get("inherits")
        if inherits:
            f = self.lua.G.d.get(inherits)
            if self.widget(f) is None:
                self.log.append(f"{self.context}: Couldn't find inherited font: {inherits}")
            else:
                src = self.widget(f)
                for k, v in src.p.items():
                    w.p.setdefault(k, v)
                w.p["FontObject"] = (f,)
        size = node.get("height")
        fh = node.child("fontheight")
        if fh:
            av = fh.child("absvalue")
            size = av.get("val") if av else fh.get("val") or size
        if node.get("font") or size:
            old = w.p.get("Font") or ("", 12, "")
            w.p["Font"] = (node.get("font") or old[0], float(size) if size else old[1], node.get("outline", ""))
        c = node.child("color")
        if c:
            w.p["TextColor"] = tuple(float(c.get(k, d)) for k, d in (("r", 0), ("g", 0), ("b", 0), ("a", 1)))
        for a in ("justifyH", "justifyV"):
            if node.get(a):
                w.p["J" + a[1:]] = (node.get(a),)

    def make(self, node, parent, layer=None):
        kind = WIDGET_ELEMENTS.get(node.tag, "Frame")
        name = node.get("name")
        pn = node.get("parent")
        if parent is None and pn:
            p = self.widget(self.lua.G.d.get(pn))
            if p is None:
                self.log.append(f"{self.context}: Couldn't find frame parent: {pn}")
            parent = p
        if name and "$parent" in name:
            p = parent
            while p is not None and not p.name:
                p = p.parent
            name = name.replace("$parent", p.name if p else "")
        w = self.new(kind, name, parent)
        if layer:
            w.layer = layer
        self.apply(w, node)
        if w.is_a("Frame") or w.kind == "AnimationGroup" or w.is_a("Animation"):
            self.finish(w)
        elif "OnLoad" in w.scripts:
            self.run_script(w, "OnLoad")
        return w

    def number(self, v, default=0):
        try:
            return float(v) if "." in v or "e" in v.lower() else int(v)
        except (TypeError, ValueError, AttributeError):
            return default

    def dim(self, node):
        d = node.child("absdimension") or node
        return self.number(d.get("x")), self.number(d.get("y"))

    def string(self, text):
        v = self.lua.G.d.get(text)
        return v if type(v) is str else text

    def apply(self, w, node, template=False):
        """Applies one XML node (its own inherited templates first) to a widget.

        Child frames are made when the node and all its templates are done, so a child's OnLoad sees the
        attributes of the parent's own node (CoA's button templates depend on it)."""
        outer = self.pending_frames
        if self.pending_owner is not w:
            owner, self.pending_owner, self.pending_frames = self.pending_owner, w, []
            try:
                self.apply_node(w, node, template)
                frames, self.pending_frames = self.pending_frames, []
                for c in frames:
                    for f in c.kids:
                        if f.tag in WIDGET_ELEMENTS:
                            self.make(f, w)
                        else:
                            self.log.append(f"{self.context}:{f.line}: unrecognized frame type {f.tag}")
            finally:
                self.pending_owner, self.pending_frames = owner, outer
        else:
            self.apply_node(w, node, template)
        self.dirty()

    def apply_node(self, w, node, template=False):
        inherits = node.get("inherits")
        if inherits:
            for name in re.split(r"\s*,\s*", inherits.strip()):
                src = self.templates.get(name)
                if src is not None:
                    self.apply(w, src, template=True)
                elif w.kind == "FontString" and self.widget(self.lua.G.d.get(name)):
                    f = self.widget(self.lua.G.d[name])
                    w.p["FontObject"] = (f.t,)
                else:
                    self.log.append(f"{self.context}: Couldn't find inherited node: {name}")
        a = node.attr
        key = a.get("parentkey")
        if key and w.parent is not None:
            w.parent.t.set(key, w.t)
        if "hidden" in a:
            w.shown = not truthy(a["hidden"])
        if "alpha" in a:
            w.p["Alpha"] = (float(a["alpha"]),)
        if "setallpoints" in a and truthy(a["setallpoints"]):
            w.points = {"TOPLEFT": (w.parent, "TOPLEFT", 0, 0), "BOTTOMRIGHT": (w.parent, "BOTTOMRIGHT", 0, 0)}
        if w.is_a("Frame"):
            if "id" in a:
                w.p["ID"] = (self.number(a["id"]),)
            if "framestrata" in a:
                w.strata = a["framestrata"].upper()
            if "framelevel" in a:
                w.level = self.number(a["framelevel"])
            if "scale" in a:
                w.scale = float(a["scale"])
            for k, p in (("enablemouse", "MouseEnabled"), ("movable", "Movable"), ("toplevel", "Toplevel"),
                         ("enablemousewheel", "MouseWheelEnabled")):
                if k in a:
                    w.p[p] = (truthy(a[k]),)
        if w.is_a("Animation"):
            for k, p in (("duration", "Duration"), ("order", "Order"), ("startdelay", "StartDelay"), ("enddelay", "EndDelay"),
                         ("change", "Change"), ("degrees", "Degrees")):
                if k in a:
                    w.p[p] = (self.number(a[k]),)
            if "smoothing" in a:
                w.p["Smoothing"] = (a["smoothing"],)
        if w.kind == "AnimationGroup" and "looping" in a:
            w.p["Looping"] = (a["looping"].upper(),)
        if w.kind == "Texture":
            if "file" in a:
                w.texture = a["file"]
            if "alphamode" in a:
                w.p["BlendMode"] = (a["alphamode"],)
        if w.kind == "FontString":
            if "font" in a or "justifyh" in a or node.child("fontheight") or node.child("color"):
                n2 = Node(node.tag, {k: v for k, v in a.items() if k != "inherits"}, node.line)
                n2.kids = node.kids
                self.font_props(w, n2)
            if "text" in a:
                w.text = self.string(a["text"])
        if w.kind in ("Slider", "StatusBar"):
            if "minvalue" in a or "maxvalue" in a:
                w.p["MinMaxValues"] = (self.number(a.get("minvalue")), self.number(a.get("maxvalue")))
            if "defaultvalue" in a:
                w.value = self.number(a["defaultvalue"])
            if "valuestep" in a:
                w.p["ValueStep"] = (self.number(a["valuestep"]),)
            if "orientation" in a:
                w.p["Orientation"] = (a["orientation"],)
        if w.is_a("Button") and "text" in a:
            self._button_text(w).text = self.string(a["text"])
        frames = []
        for c in node.kids:
            tag = c.tag
            if tag == "size":
                x, y = self.dim(c)
                if x or not w.width:
                    w.width = x
                if y or not w.height:
                    w.height = y
            elif tag == "anchors":
                for an in c.kids:
                    if an.tag == "anchor":
                        self.xml_anchor(w, an)
            elif tag == "scripts":
                for s in c.kids:
                    self.xml_script(w, s)
            elif tag == "attributes":
                for at in c.kids:
                    self.xml_attribute(w, at)
            elif tag == "layers":
                for la in c.kids:
                    for r in la.kids:
                        if r.tag in ("texture", "fontstring"):
                            self.make(r, w, la.get("level", "ARTWORK"))
            elif tag == "frames":
                frames.append(c)
            elif tag == "animations":
                for g in c.kids:
                    if g.tag == "animationgroup":
                        if truthy(g.get("virtual")):
                            self.templates[g.get("name")] = g
                        else:
                            self.make(g, w)
            elif tag in BUTTON_TEXTURES or tag in ("thumbtexture", "bartexture"):
                which = BUTTON_TEXTURES.get(tag) or ("Thumb" if tag[0] == "t" else "Bar")
                r = self.widget(self._gettex(w, which)) if w.p.get("Tex" + which) else None
                if r is None:
                    r = self.new("Texture", None, w)
                n = c.get("name")
                if n:
                    r.name = n.replace("$parent", self.parent_name(r))
                    self.lua.G.set(r.name, r.t)
                self.apply(r, c)
                if not r.points and which != "Thumb":
                    r.points = {"TOPLEFT": (w, "TOPLEFT", 0, 0), "BOTTOMRIGHT": (w, "BOTTOMRIGHT", 0, 0)}
                w.p["Tex" + which] = r
                r.p["role"] = which
            elif tag == "buttontext" or tag == "fontstring" and w.is_a("Frame"):
                r = w.p.get("FontString_") or self.new("FontString", None, w)
                n = c.get("name")
                if n:
                    r.name = n.replace("$parent", self.parent_name(r))
                    self.lua.G.set(r.name, r.t)
                self.apply(r, c)
                if not r.points:
                    r.points = {"CENTER": (w, "CENTER", 0, 0)}
                w.p["FontString_"] = r
            elif tag in ("normalfont", "highlightfont", "disabledfont"):
                f = self.lua.G.d.get(c.get("style") or c.get("inherits") or "")
                if self.widget(f) is None:
                    self.log.append(f"{self.context}: Couldn't find font: {c.get('style') or c.get('inherits')}")
                else:
                    w.p[tag[:-4].capitalize() + "FontObject"] = (f,)
                    if tag == "normalfont" and w.p.get("FontString_"):
                        w.p["FontString_"].p.setdefault("FontObject", (f,))
            elif tag == "scrollchild":
                for f in c.kids:
                    child = self.make(f, w)
                    pts = child.points
                    self.m_ScrollFrame_SetScrollChild(w.t, child.t)
                    child.points = pts or child.points
            elif tag == "texcoords":
                r = c.child("rect")
                if r:
                    w.coord = tuple(float(r.get(k, 0)) for k in ("ulx", "uly", "llx", "lly", "urx", "ury", "lrx", "lry"))
                else:
                    le, ri, to, bo = (float(c.get(k, d)) for k, d in (("left", 0), ("right", 1), ("top", 0), ("bottom", 1)))
                    w.coord = (le, to, le, bo, ri, to, ri, bo)
            elif tag == "color" and w.kind == "Texture":
                col = tuple(float(c.get(k, d)) for k, d in (("r", 0), ("g", 0), ("b", 0), ("a", 1)))
                if w.texture:
                    w.p["VertexColor"] = col
                else:
                    w.texture = col
            elif tag == "backdrop":
                w.p["Backdrop"] = (self.xml_backdrop(c),)
            elif tag in WIDGET_ELEMENTS and WIDGET_ELEMENTS[tag] in ("Alpha", "Rotation", "Scale", "Translation", "Path") or tag == "animation":
                self.make(c, w)
        self.pending_frames.extend(frames)

    def xml_backdrop(self, c):
        t = Table()
        t.set("bgFile", c.get("bgfile"))
        t.set("edgeFile", c.get("edgefile"))
        t.set("tile", truthy(c.get("tile")))
        for tag, key in (("edgesize", "edgeSize"), ("tilesize", "tileSize")):
            n = c.child(tag)
            if n:
                t.set(key, self.number((n.child("absvalue") or n).get("val")))
        ins = c.child("backgroundinsets")
        if ins:
            i = ins.child("absinset") or ins
            it = Table()
            for k in ("left", "right", "top", "bottom"):
                it.set(k, self.number(i.get(k)))
            t.set("insets", it)
        return t

    def xml_anchor(self, w, an):
        point = (an.get("point") or "").upper()
        if point not in POINTS:
            self.log.append(f"{self.context}:{an.line}: bad anchor point {point}")
            return
        rel = w.parent
        name = an.get("relativeto")
        if name:
            name = name.replace("$parent", self.parent_name(w))
            rel = self.widget(self.lua.G.d.get(name))
            if rel is None:
                self.log.append(f"{self.context}:{an.line}: Couldn't find relative frame: {name}")
                rel = w.parent
        x, y = self.number(an.get("x")), self.number(an.get("y"))
        off = an.child("offset")
        if off:
            x, y = self.dim(off)
        w.points.pop(point, None)
        w.points[point] = (rel, (an.get("relativepoint") or point).upper(), x, y)

    def xml_script(self, w, s):
        name = next((n for n in list(SCRIPT_ARGS) + ["OnLoad", "OnShow", "OnHide", "OnDragStop", "OnReceiveDrag", "OnPlay",
                     "OnStop", "OnPause", "OnEnterPressed", "OnEscapePressed", "OnSpacePressed", "OnTabPressed", "OnEnable",
                     "OnDisable", "OnEditFocusGained", "OnEditFocusLost", "OnTooltipCleared", "OnTooltipSetItem",
                     "OnTooltipSetSpell", "OnTooltipSetUnit", "OnTooltipSetDefaultAnchor", "OnMessageScrollChanged",
                     "OnUpdateModel", "OnAnimFinished", "OnTooltipSetQuest", "OnTooltipSetAchievement",
                     "OnMovieFinished", "OnMovieShowSubtitle", "OnMovieHideSubtitle", "OnCharComposition"]
                     if n.lower() == s.tag), None)
        if name is None:
            self.log.append(f"{self.context}:{s.line}: unknown script {s.tag}")
            return
        fn = s.get("function")
        if fn:
            f = self.lua.G.d.get(fn)
            if f is None:
                self.log.append(f"{self.context}:{s.line}: Unknown function {fn}")
                w.scripts.pop(name, None)
            else:
                w.scripts[name] = f
            return
        if not s.text.strip():
            w.scripts.pop(name, None)
            return
        cache = getattr(s, "attr").setdefault("\0f", {})
        if "f" not in cache:
            src = f"return function({SCRIPT_ARGS.get(name, 'self, ...')}) {s.text}\nend"
            try:
                cache["f"] = self.lua.run("\n" * (s.line - 1) + src, f"{self.context}")[0]
            except LuaError as e:
                self.fail(e)
                cache["f"] = None
        if cache["f"] is not None:
            w.scripts[name] = cache["f"]

    def xml_attribute(self, w, at):
        v, kind = at.get("value"), (at.get("type") or "string").lower()
        if kind == "nil":
            v = None
        elif kind == "boolean":
            v = truthy(v)
        elif kind == "number":
            v = self.number(v)
        w.attrs[at.get("name", "").lower()] = v
        # OnAttributeChanged does not run for attributes in XML: CoA's button handler has no guard for it.

    # ---------------------------------------------------------------- the client's C functions
    def api(self, name, func):
        self.lua.G.d[name] = func

    def _install_api(self):
        lua, G = self.lua, self.lua.G
        for which in ("Normal", "Pushed", "Disabled", "Highlight", "Checked", "DisabledChecked"):
            kinds = ("CheckButton",) if "Checked" in which else ("Button", "CheckButton")

            def setter(t, v=None, *more, _w=which):
                self._tex(self.widget(t), _w, v, more)

            def getter(t, _w=which):
                return self._gettex(self.widget(t), _w)
            for k in kinds:
                self.methods[k][0].d[f"Set{which}Texture"] = setter
                self.methods[k][0].d[f"Get{which}Texture"] = getter
        self.method_names |= {n for t, _ in self.methods.values() for n in t.d}

        def create_frame(kind=None, name=None, parent=None, template=None, *_):
            k = WIDGET_ELEMENTS.get(kind.lower()) if type(kind) is str else None
            if k is None or not (k == "Frame" or self.methods.get(k)) or TYPES[k] in ("LayeredRegion", "UIObject", "Animation"):
                lua.error(f"CreateFrame: Unknown frame type '{lua.tostring(kind)}'")
            if type(parent) is str:
                parent = G.d.get(parent)
            if parent is not None and self.widget(parent) is None:
                lua.error("CreateFrame: Couldn't find frame parent")
            if template is not None and type(template) is not str:
                lua.error("Usage: CreateFrame(\"frameType\" [, \"name\"] [, parent] [, \"template\"])")
            return self.create(k, name, self.widget(parent), template or None).t

        def create_font(name=None):
            return self.new("Font", name).t

        def hooksecurefunc(*a):
            tbl, name, hook = (G, a[0], a[1]) if len(a) < 3 else a[:3]
            old = lua.index(tbl, name)
            if typename(old) != "function":
                lua.error(f"hooksecurefunc(): {name} is not a function")

            def hooked(*args):
                r = lua.callv(old, list(args), name)
                lua.callv(hook, list(args), name + " (hook)")
                return r
            tbl.set(name, hooked)

        def securecall(f=None, *a):
            if type(f) is str:
                f = G.d.get(f)
            depth = len(lua.stack)
            try:
                return lua.callv(f, list(a), "securecall")
            except LuaError as e:
                del lua.stack[depth:]
                self.fail(e, "securecall")
                return None

        def debugstack(*_):
            return lua.traceback()

        def seterrorhandler(f=None):
            G.set("__errorhandler", f)

        def enum_frames(prev=None):
            frames = [w for w in self.widgets if w.is_a("Frame")]
            if prev is None:
                return frames[0].t if frames else None
            i = frames.index(self.widget(prev)) + 1
            return frames[i].t if i < len(frames) else None

        def send_addon(prefix=None, msg=None, channel=None, target=None, *_):
            self.sent.append((prefix, msg, channel, target))

        for name, f in {
            "CreateFrame": create_frame, "CreateFont": create_font, "hooksecurefunc": hooksecurefunc, "securecall": securecall,
            "issecure": lambda *a: 1, "issecurevariable": lambda *a: [None, "x"], "forceinsecure": lambda *a: None,
            "debugstack": debugstack, "debuglocals": lambda *a: "", "geterrorhandler": lambda: G.d.get("__errorhandler") or (lambda *a: None),
            "seterrorhandler": seterrorhandler, "EnumerateFrames": enum_frames, "SendAddonMessage": send_addon,
            "GetTime": lambda: self.now, "GetCursorPosition": lambda: list(self.mouse), "PlaySound": self.play_sound,
            "PlaySoundFile": lambda f=None, *_: self.sounds.append(f), "GetScreenWidth": lambda: self.W, "GetScreenHeight": lambda: self.H,
            "IsMouseButtonDown": lambda b=None: 1 if b in self.mouse_down else None,
            "GetFramerate": lambda: 60.0, "RunScript": lambda s: lua.run(s, "RunScript"), "debugprofilestop": lambda: self.now * 1000,
            "InCombatLockdown": lambda: None, "ReloadUI": lambda: None,
            "GetMouseFocus": lambda: G.d.get("WorldFrame"), "GetText": lambda k, *a: G.d.get(k),
        }.items():
            G.d[name] = f

        def missing(t, name):
            if type(name) is not str or name in self.auto:
                return self.auto.get(name) if type(name) is str else None
            if (self.exe is not None and name in self.exe and re.match(r"^[A-Z][a-z]+[A-Z][A-Za-z0-9]*$|^Is[A-Z]|^BN[A-Z][a-z]|^(Sound|VoiceChat|KBSetup|KBArticle)_|^debuginfo$", name)
                    and name not in self.method_names):
                def stub(*a, _n=name):
                    self.unknown_api[_n] = self.unknown_api.get(_n, 0) + 1
                    return None
                self.auto[name] = stub
                return stub
            return None
        meta = Table()
        meta.d["__index"] = missing
        meta.d["__metatable"] = False
        G.meta = meta

    def play_sound(self, name=None, *_):
        if type(name) is not str:
            self.lua.error('Usage: PlaySound("sound")')
        self.sounds.append(name)

    # ---------------------------------------------------------------- looking at the result
    def dump(self, w, depth=0, out=None, limit=4000):
        """Lines describing what a visible window draws."""
        out = [] if out is None else out
        if len(out) >= limit:
            return out
        r = w.solve()
        rect = "no rect" if r is None else "%d,%d %dx%d" % (r[0], self.H - r[3], r[2] - r[0], r[3] - r[1])
        out.append(f"{'  ' * depth}{w.kind} {self.debug_name(w).split('.')[-1]} [{rect}] {w.eff_strata()[:4]}/{w.level}")
        for g in w.regions:
            if not g.shown or g.kind == "Texture" and g.texture is None or g.kind == "FontString" and not g.text:
                continue
            role = g.p.get("role")
            if role and role not in ("Normal", "Bar", "Thumb"):
                continue
            r = g.solve()
            rect = "no rect" if r is None else "%d,%d %dx%d" % (r[0], self.H - r[3], r[2] - r[0], r[3] - r[1])
            what = repr(g.text) if g.kind == "FontString" else str(g.texture)
            alpha = (g.p.get("Alpha") or [1])[0]
            out.append(f"{'  ' * depth}  - {g.kind[:4]} {self.debug_name(g).split('.')[-1]} [{rect}] {what}" + (f" alpha={alpha}" if alpha != 1 else ""))
        for c in w.children:
            if c.shown:
                self.dump(c, depth + 1, out, limit)
        return out
