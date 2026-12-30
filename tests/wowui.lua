-- tests/wowui.lua: a frame-tree stub of the WoW widget API, in plain Lua 5.1 / LuaJIT, for the UI tests and the render
-- tool. Loaded by tests/harness.py after STUBS and EXTRA, so this CreateFrame replaces the simple one there.
--
-- Coordinates: "base units" are UI units at scale 1, the screen being (768 * 16/9) x 768 base units (WoW's virtual
-- screen height is 768). A frame's own units are base units divided by its effective scale. E2E_DUMP() reports screen
-- pixels on a 1920x1080 screen, top-left origin.
local W = {}
E2E_WOWUI = W

local SCREEN_W, SCREEN_H = 1920, 1080
local BASE_H = 768
local BASE_W = BASE_H * SCREEN_W / SCREEN_H
local PX = SCREEN_H / BASE_H -- screen pixels per base unit
W.uiScale = E2E_UISCALE or 1

local STRATA = { "BACKGROUND", "LOW", "MEDIUM", "HIGH", "DIALOG", "FULLSCREEN", "FULLSCREEN_DIALOG", "TOOLTIP" }
local STRATA_I = {} for i, s in ipairs(STRATA) do STRATA_I[s] = i end
local LAYERS = { "BACKGROUND", "BORDER", "ARTWORK", "OVERLAY", "HIGHLIGHT" }
local LAYER_I = {} for i, s in ipairs(LAYERS) do LAYER_I[s] = i end
local POINTS = { TOPLEFT = { 0, 1 }, TOP = { .5, 1 }, TOPRIGHT = { 1, 1 }, LEFT = { 0, .5 }, CENTER = { .5, .5 },
  RIGHT = { 1, .5 }, BOTTOMLEFT = { 0, 0 }, BOTTOM = { .5, 0 }, BOTTOMRIGHT = { 1, 0 } }

-- In game date() is local time; the tests use UTC so the output is the same on every machine.
date = function(fmt, t)
  fmt = fmt or "%c"
  if fmt:sub(1, 1) ~= "!" then fmt = "!" .. fmt end
  return os.date(fmt, t)
end

local seq = 0
local function nextId() seq = seq + 1 return seq end
W.all = {} -- every object, in creation order

local function err(msg) error(msg, 3) end
local function inCombat() return InCombatLockdown and InCombatLockdown() == true end
local function hasShownProtectedChild(f)
  for _, c in ipairs(f._children or {}) do
    if c._shown and (c._protected or hasShownProtectedChild(c)) then return true end
  end
  return false
end
local function guardProtected(self, op)
  if self._protected and inCombat() then
    error(op .. ": protected frame blocked in combat", 3)
  end
end

-- ---------------------------------------------------------------- classes
local function class(parent)
  local c = {}
  c.__index = c
  if parent then setmetatable(c, { __index = parent }) end
  return c
end
local Object = class()
local Region = class(Object)
local Texture = class(Region)
local FontString = class(Region)
local Frame = class(Region)
local Button = class(Frame)
local CheckButton = class(Button)
local EditBox = class(Frame)
local ScrollFrame = class(Frame)
local Slider = class(Frame)
local StatusBar = class(Frame)
local Tooltip = class(Frame)
local FontObj = class()
W.classes = { Region = Region, Texture = Texture, FontString = FontString, Frame = Frame, Button = Button,
  CheckButton = CheckButton, EditBox = EditBox, ScrollFrame = ScrollFrame, Slider = Slider, StatusBar = StatusBar }

-- ---------------------------------------------------------------- fonts
local fonts = {}
function CreateFont(name)
  local f = setmetatable({ _name = name, _file = nil, _size = 12, _flags = "", _color = { 1, 1, 1, 1 } }, FontObj)
  if name then _G[name] = f fonts[name] = f end
  return f
end
function FontObj:SetFont(file, size, flags) self._file, self._size, self._flags = file, size, flags or "" return true end
function FontObj:GetFont() return self._file, self._size, self._flags end
function FontObj:SetTextColor(r, g, b, a) self._color = { r, g, b, a or 1 } end
function FontObj:GetTextColor() local c = self._color return c[1], c[2], c[3], c[4] end
function FontObj:SetShadowColor() end
function FontObj:SetShadowOffset() end
function FontObj:SetJustifyH(j) self._justifyH = j end
function FontObj:SetJustifyV(j) self._justifyV = j end
function FontObj:SetSpacing(s) self._spacing = s end
function FontObj:GetName() return self._name end
function FontObj:IsObjectType(t) return t == "Font" end
function FontObj:GetObjectType() return "Font" end
function FontObj:CopyFontObject(o)
  if type(o) == "string" then o = _G[o] end
  self._file, self._size, self._flags = o._file, o._size, o._flags
  self._color = { o._color[1], o._color[2], o._color[3], o._color[4] }
end
local FRIZ, ARIALN, MORPH, SKURRI = "Fonts\\FRIZQT__.TTF", "Fonts\\ARIALN.TTF", "Fonts\\MORPHEUS.TTF", "Fonts\\skurri.ttf"
W.CLIENT_FONTS = { [FRIZ] = true, [ARIALN] = true, [MORPH] = true, [SKURRI] = true }
local function defFont(name, file, size, r, g, b, flags)
  local f = CreateFont(name) f:SetFont(file, size, flags) f:SetTextColor(r, g, b, 1)
end
local GOLD, WHITE, GREY = { 1, .82, 0 }, { 1, 1, 1 }, { .5, .5, .5 }
for _, d in ipairs({
  { "GameFontNormal", FRIZ, 12, GOLD }, { "GameFontNormalSmall", FRIZ, 10, GOLD }, { "GameFontNormalLarge", FRIZ, 16, GOLD },
  { "GameFontNormalHuge", FRIZ, 20, GOLD }, { "GameFontHighlight", FRIZ, 12, WHITE }, { "GameFontHighlightSmall", FRIZ, 10, WHITE },
  { "GameFontHighlightLarge", FRIZ, 16, WHITE }, { "GameFontDisable", FRIZ, 12, GREY }, { "GameFontDisableSmall", FRIZ, 10, GREY },
  { "GameFontRed", FRIZ, 12, { 1, .1, .1 } }, { "GameFontGreen", FRIZ, 12, { .1, 1, .1 } }, { "GameFontWhite", FRIZ, 12, WHITE },
  { "NumberFontNormal", ARIALN, 14, WHITE, "OUTLINE" }, { "NumberFontNormalSmall", ARIALN, 12, WHITE, "OUTLINE" },
  { "NumberFontNormalLarge", ARIALN, 16, WHITE, "OUTLINE" }, { "ChatFontNormal", ARIALN, 14, WHITE }, { "ChatFontSmall", ARIALN, 12, WHITE },
  { "GameTooltipText", FRIZ, 12, WHITE }, { "GameTooltipTextSmall", FRIZ, 10, WHITE }, { "GameTooltipHeaderText", FRIZ, 14, WHITE },
  { "SystemFont_Small", FRIZ, 10, WHITE }, { "SystemFont_Med1", FRIZ, 12, WHITE }, { "QuestFont", FRIZ, 13, { 0, 0, 0 } },
}) do defFont(d[1], d[2], d[3], d[4][1], d[4][2], d[4][3], d[5]) end
STANDARD_TEXT_FONT, UNIT_NAME_FONT, DAMAGE_TEXT_FONT, NAMEPLATE_FONT = FRIZ, FRIZ, FRIZ, ARIALN

-- ---------------------------------------------------------------- object basics
local function new(cls, kind, name, parent)
  local o = setmetatable({}, cls)
  o._kind, o._name, o._parent, o._id = kind, name, parent, nextId()
  o._points, o._shown, o._alpha, o._scale = {}, true, 1, 1
  o._scripts = {}
  W.all[#W.all + 1] = o
  if name then _G[name] = o end
  return o
end
function Object:GetName() return self._name end
function Object:GetObjectType() return self._kind end
function Object:IsObjectType(t)
  if t == self._kind or t == "Region" or t == "ScriptObject" or t == "Object" then return true end
  if t == "Frame" then return getmetatable(self) ~= Texture and getmetatable(self) ~= FontString end
  if t == "Button" then return self._kind == "Button" or self._kind == "CheckButton" end
  return false
end
function Object:IsForbidden() return false end
function Object:GetParent() return self._parent end
function Object:GetDebugName() return self._name or self._kind end

-- ---------------------------------------------------------------- regions: anchors and size
local function resolveRel(self, rel)
  if rel == nil then return self._parent or UIParent end
  if type(rel) == "string" then
    local r = _G[rel]
    if not r then err("SetPoint: unknown relative frame " .. rel) end
    return r
  end
  return rel
end
function Region:SetPoint(point, a, b, c, d)
  guardProtected(self, "SetPoint")
  if not POINTS[point] then err("SetPoint: bad point " .. tostring(point)) end
  local rel, rp, x, y
  if type(a) == "number" then rel, rp, x, y = nil, point, a, b
  elseif a == nil then rel, rp, x, y = nil, point, 0, 0
  else
    rel = a
    if type(b) == "number" then rp, x, y = point, b, c
    else rp, x, y = b or point, c or 0, d or 0 end
  end
  rel = resolveRel(self, rel)
  if rel == self then err("SetPoint: cannot anchor to itself") end
  if not POINTS[rp] then err("SetPoint: bad relative point " .. tostring(rp)) end
  for i, p in ipairs(self._points) do
    if p[1] == point then table.remove(self._points, i) break end
  end
  table.insert(self._points, { point, rel, rp, x or 0, y or 0 })
end
function Region:ClearAllPoints() guardProtected(self, "ClearAllPoints") self._points = {} end
function Region:SetAllPoints(rel)
  guardProtected(self, "SetAllPoints")
  rel = resolveRel(self, rel)
  self._points = { { "TOPLEFT", rel, "TOPLEFT", 0, 0 }, { "BOTTOMRIGHT", rel, "BOTTOMRIGHT", 0, 0 } }
end
function Region:GetNumPoints() return #self._points end
function Region:GetPoint(i)
  local p = self._points[i or 1]
  if p then return p[1], p[2], p[3], p[4], p[5] end
end
function Region:SetSize(w, h) guardProtected(self, "SetSize") self._w, self._h = w, h end
function Region:SetWidth(w) guardProtected(self, "SetWidth") self._w = w end
function Region:SetHeight(h) guardProtected(self, "SetHeight") self._h = h end

-- Effective scale and alpha.
function W.scaleOf(o)
  if o == UIParent then return W.uiScale * (o._scale or 1) end
  if getmetatable(o) == Texture or getmetatable(o) == FontString then return W.scaleOf(o._parent) end
  local p = o._parent
  return (o._scale or 1) * (p and W.scaleOf(p) or 1)
end
function W.alphaOf(o)
  local a = o._alpha or 1
  if o._parent then a = a * W.alphaOf(o._parent) end
  return a
end

-- The rectangle of an object in base units: left, bottom, width, height.
local depth = 0
local rectOf
local function natural(o)
  -- size in own units when not set by two anchors
  if o._textW then return o:_textW() end
  if getmetatable(o) == EditBox and o._multi then
    -- Real WoW multi-line EditBoxes ignore SetHeight and auto-size vertically to their text lines + vertical insets.
    local w = o._w or 0
    local ins = o._insets or { 0, 0, 0, 0 }
    local innerW = w > 0 and math.max(1, w - (ins[1] or 0) - (ins[2] or 0)) or nil
    local _, th = W.measure({ _fontObj = o._fontObj, _font = o._font, _text = o._text or "", _spacing = o._spacing, _wrap = true, _nsw = true }, innerW)
    return w, th + (ins[3] or 0) + (ins[4] or 0)
  end
  return o._w or 0, o._h or 0
end
local function pointXY(o, point)
  local l, b, w, h = rectOf(o)
  local f = POINTS[point]
  return l + w * f[1], b + h * f[2]
end
rectOf = function(o)
  if o == UIParent then return 0, 0, BASE_W, BASE_H end
  depth = depth + 1
  if depth > 200 then depth = 0 error("anchor loop") end
  local e = W.scaleOf(o)
  local left, right, cx, top, bottom, cy
  if #o._points == 0 then
    if o._scrollOf then
      local sl, sb, sw, sh = rectOf(o._scrollOf)
      left, top = sl - (o._scrollOf._hscroll or 0) * e, sb + sh + (o._scrollOf._vscroll or 0) * e
    else
      left, bottom = 0, 0
    end
  end
  for _, p in ipairs(o._points) do
    local ax, ay = pointXY(p[2], p[3])
    local px, py = ax + p[4] * e, ay + p[5] * e
    local f = POINTS[p[1]]
    if f[1] == 0 then left = px elseif f[1] == 1 then right = px else cx = px end
    if f[2] == 1 then top = py elseif f[2] == 0 then bottom = py else cy = py end
  end
  local w, h
  local nw, nh
  if left and right then w = right - left
  else
    nw, nh = natural(o)
    w = nw * e
  end
  if top and bottom then h = top - bottom
  else
    if not nh then nw, nh = natural(o) end
    if o._textW and left and right then nh = select(2, o:_textW(w / e)) end
    h = nh * e
  end
  left = left or (right and right - w) or (cx and cx - w / 2) or 0
  bottom = bottom or (top and top - h) or (cy and cy - h / 2) or 0
  depth = depth - 1
  return left, bottom, w, h
end
W.rectOf = rectOf
function Region:GetRect()
  local l, b, w, h = rectOf(self)
  local e = W.scaleOf(self)
  return l / e, b / e, w / e, h / e
end
function Region:GetLeft() local l = self:GetRect() return l end
function Region:GetBottom() local _, b = self:GetRect() return b end
function Region:GetRight() local l, _, w = self:GetRect() return l + w end
function Region:GetTop() local _, b, _, h = self:GetRect() return b + h end
function Region:GetCenter() local l, b, w, h = self:GetRect() return l + w / 2, b + h / 2 end
function Region:GetWidth()
  if #self._points >= 2 then local _, _, w = self:GetRect() return w end
  local w = natural(self) return w
end
function Region:GetHeight()
  if #self._points >= 2 or self._textW then local _, _, _, h = self:GetRect() return h end
  local _, h = natural(self) return h
end
function Region:GetSize() return self:GetWidth(), self:GetHeight() end
function Region:GetEffectiveScale() return W.scaleOf(self) end
function Region:GetScale() return self._scale or 1 end

-- Visibility
function Region:Show()
  guardProtected(self, "Show")
  if self._shown then return end
  self._shown = true
  if self._scripts.OnShow and self:IsVisible() then self._scripts.OnShow(self) end
end
function Region:Hide()
  guardProtected(self, "Hide")
  if self._shown and inCombat() and hasShownProtectedChild(self) then
    error("Hide: frame has shown protected child in combat", 2)
  end
  if not self._shown then return end
  local was = self:IsVisible()
  self._shown = false
  if was and self._scripts.OnHide then self._scripts.OnHide(self) end
end
function Region:SetShown(v) if v then self:Show() else self:Hide() end end
function Region:IsShown() return self._shown == true end
function Region:IsVisible()
  if not self._shown then return false end
  local p = self._parent
  if p == nil or p == UIParent then return p == UIParent or self == UIParent or self._root == true end
  return p:IsVisible()
end
function Region:SetAlpha(a) self._alpha = a end
function Region:GetAlpha() return self._alpha end
function Region:GetEffectiveAlpha() return W.alphaOf(self) end
function Region:SetParent(p)
  guardProtected(self, "SetParent")
  if type(p) == "string" then p = _G[p] end
  local old = self._parent
  if old then
    local list = (getmetatable(self) == Texture or getmetatable(self) == FontString) and old._regions or old._children
    for i, x in ipairs(list or {}) do if x == self then table.remove(list, i) break end end
  end
  self._parent = p
  if p then
    if getmetatable(self) == Texture or getmetatable(self) == FontString then table.insert(p._regions, self)
    else table.insert(p._children, self) end
  end
end
function Region:SetIgnoreParentAlpha() end
function Region:SetIgnoreParentScale() end
function Region:IsMouseOver() return false end
function Region:SetDrawLayer(layer, sub)
  if not LAYER_I[layer] then err("SetDrawLayer: bad layer " .. tostring(layer)) end
  self._layer, self._sub = layer, sub or 0
end
function Region:GetDrawLayer() return self._layer, self._sub end
function Region:SetVertexColor(r, g, b, a) self._vertex = { r, g, b, a or 1 } end
function Region:GetVertexColor() local v = self._vertex or { 1, 1, 1, 1 } return v[1], v[2], v[3], v[4] end

-- ---------------------------------------------------------------- textures
local function newRegion(cls, kind, parent, name, layer, sub)
  local o = new(cls, kind, name, parent)
  o._layer, o._sub = layer or "ARTWORK", sub or 0
  if not LAYER_I[o._layer] then error("bad draw layer " .. tostring(layer), 3) end
  table.insert(parent._regions, o)
  return o
end
function Texture:SetTexture(path, ...)
  self._color = nil
  self._texture = path
  return true
end
function Texture:GetTexture() return self._texture end
function Texture:SetColorTexture(r, g, b, a) self._texture = nil self._color = { r, g, b, a or 1 } end
function Texture:SetTexCoord(...)
  local n = select("#", ...)
  local a = { ... }
  if n == 4 then self._texcoord = { a[1], a[2], a[3], a[4] }
  elseif n == 8 then self._texcoord = { a[1], a[7], a[2], a[8] }
  else error("SetTexCoord: 4 or 8 arguments", 2) end
end
function Texture:GetTexCoord() local t = self._texcoord or { 0, 1, 0, 1 } return t[1], t[3], t[1], t[4], t[2], t[3], t[2], t[4] end
function Texture:SetDesaturated(v) self._desat = v and true or false end
function Texture:IsDesaturated() return self._desat == true end
function Texture:SetGradient() end
function Texture:SetGradientAlpha() end
function Texture:SetBlendMode(m) self._blend = m end
function Texture:SetRotation(r) self._rotation = r end
function Texture:SetHorizTile() end
function Texture:SetVertTile() end
function Texture:SetSnapToPixelGrid() end
function Texture:SetTexelSnappingBias() end

-- ---------------------------------------------------------------- font strings
local function fontOf(o)
  local file, size, flags
  local fo = o._fontObj
  if fo then file, size, flags = fo._file, fo._size, fo._flags end
  if o._font then file, size, flags = o._font[1], o._font[2], o._font[3] end
  return file, size or 12, flags
end
W.fontOf = fontOf
local function plain(s)
  s = tostring(s or "")
  s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h(.-)|h", "%1"):gsub("|T.-|t", "  "):gsub("||", "|")
  return s
end
W.plain = plain
local function charW(file, size)
  if file == ARIALN then return size * 0.45 end
  return size * 0.52
end
local function utf8len(s) local _, n = s:gsub("[^\128-\191]", "") return n end
-- Text width (own units) of one line.
local function lineW(file, size, s) return utf8len(s) * charW(file, size) end
-- Returns width, height (own units). maxW (own units) wraps when given and word wrap is on.
local function measure(o, maxW)
  local file, size = fontOf(o)
  local text = plain(o._text)
  local spacing = o._spacing or 0
  local lines, widest = 0, 0
  for para in (text .. "\n"):gmatch("(.-)\n") do
    if maxW and o._wrap ~= false then
      local cur = ""
      for word in para:gmatch("%S+") do
        local try = cur == "" and word or (cur .. " " .. word)
        if cur ~= "" and lineW(file, size, try) > maxW then
          lines = lines + 1
          widest = math.max(widest, lineW(file, size, cur))
          cur = word
        else cur = try end
        -- SetNonSpaceWrap(true): a token wider than the line breaks anywhere (as in an edit box).
        while o._nsw and lineW(file, size, cur) > maxW do
          local n = math.max(1, math.floor(maxW / charW(file, size)))
          lines = lines + 1
          widest = math.max(widest, lineW(file, size, cur:sub(1, n)))
          cur = cur:sub(n + 1)
        end
      end
      lines = lines + 1
      widest = math.max(widest, lineW(file, size, cur))
    else
      lines = lines + 1
      widest = math.max(widest, lineW(file, size, para))
    end
  end
  if o._maxLines and o._maxLines > 0 then lines = math.min(lines, o._maxLines) end
  if text == "" then lines, widest = 1, 0 end
  return widest, lines * size + (lines - 1) * spacing, lines
end
W.measure = measure
function FontString:_textW(maxW)
  local w = self._w
  local constrained = maxW or (w and w > 0 and w)
  local tw, th = measure(self, constrained)
  if w and w > 0 then tw = w end
  if maxW then tw = maxW end
  if self._h and self._h > 0 then th = self._h end
  return tw, th
end
function FontString:SetFontObject(fo)
  if type(fo) == "string" then
    local f = _G[fo]
    if not f then error("SetFontObject: unknown font " .. fo, 2) end
    fo = f
  end
  if fo ~= nil and getmetatable(fo) ~= FontObj then error("SetFontObject: not a font object", 2) end
  self._fontObj, self._font = fo, nil
end
function FontString:GetFontObject() return self._fontObj end
function FontString:SetFont(file, size, flags)
  if type(file) ~= "string" or type(size) ~= "number" then error("SetFont(file, size)", 2) end
  self._font = { file, size, flags or "" }
  return true
end
function FontString:GetFont() return fontOf(self) end
function FontString:SetText(t)
  if t ~= nil and type(t) ~= "string" and type(t) ~= "number" then error("SetText: string expected", 2) end
  self._text = t ~= nil and tostring(t) or nil
end
function FontString:SetFormattedText(fmt, ...) self._text = fmt:format(...) end
function FontString:GetText() return self._text end
function FontString:SetTextColor(r, g, b, a) self._tcolor = { r, g, b, a or 1 } end
function FontString:GetTextColor()
  local c = self._tcolor or (self._fontObj and self._fontObj._color) or { 1, 1, 1, 1 }
  return c[1], c[2], c[3], c[4]
end
function FontString:SetJustifyH(j) self._justifyH = j end
function FontString:GetJustifyH() return self._justifyH or "CENTER" end
function FontString:SetJustifyV(j) self._justifyV = j end
function FontString:GetJustifyV() return self._justifyV or "MIDDLE" end
function FontString:SetWordWrap(v) self._wrap = v and true or false end
function FontString:GetWordWrap() return self._wrap ~= false end
function FontString:SetNonSpaceWrap(v) self._nsw = v and true or false end
function FontString:SetMaxLines(n) self._maxLines = n end
function FontString:SetSpacing(s) self._spacing = s end
function FontString:SetShadowColor() end
function FontString:SetShadowOffset() end
function FontString:SetIndentedWordWrap() end
function FontString:GetStringWidth() local w = measure(self, nil) return w end
function FontString:GetUnboundedStringWidth() local w = measure(self, nil) return w end
function FontString:GetStringHeight()
  local w = self._w
  if #self._points >= 2 then local _, _, ww = self:GetRect() w = ww end
  local _, h = measure(self, (w and w > 0) and w or nil)
  return h
end
function FontString:GetNumLines() local w = self._w local _, _, n = measure(self, (w and w > 0) and w or nil) return n end
function FontString:IsTruncated()
  local w = self._w
  if not w or w <= 0 then return false end
  return measure(self, nil) > w and self._wrap == false
end

-- ---------------------------------------------------------------- frames
local frames = {} -- frames created here (event delivery)
local function newFrame(cls, kind, name, parent)
  if parent ~= nil and type(parent) == "string" then parent = _G[parent] end
  local o = new(cls, kind, name, parent)
  o._children, o._regions, o._events = {}, {}, {}
  o._enabled = true
  o._strata = parent and parent._strata or "MEDIUM"
  o._level = parent and ((parent._level or 0) + 1) or 0
  if parent then table.insert(parent._children, o) end
  frames[#frames + 1] = o
  return o
end
function Frame:CreateTexture(name, layer, template, sub)
  local t = newRegion(Texture, "Texture", self, name, layer, sub)
  return t
end
function Frame:CreateFontString(name, layer, inherits)
  local fs = newRegion(FontString, "FontString", self, name, layer or "ARTWORK", 0)
  if inherits then fs:SetFontObject(inherits) end
  return fs
end
function Frame:CreateMaskTexture() return self:CreateTexture() end
function Frame:CreateAnimationGroup()
  local g = {}
  function g:CreateAnimation() local a = {} setmetatable(a, { __index = function() return function() end end }) return a end
  function g:Play() end function g:Stop() end function g:IsPlaying() return false end
  function g:SetScript() end function g:SetLooping() end
  return g
end
function Frame:GetChildren() return unpack(self._children) end
function Frame:GetNumChildren() return #self._children end
function Frame:GetRegions() return unpack(self._regions) end
function Frame:GetNumRegions() return #self._regions end
function Frame:SetScale(s)
  guardProtected(self, "SetScale")
  if type(s) ~= "number" or s <= 0 then error("SetScale: positive number expected", 2) end
  self._scale = s
end
function Frame:SetFrameStrata(s)
  if not STRATA_I[s] then error("SetFrameStrata: bad strata " .. tostring(s), 2) end
  self._strata = s
  local function down(f) for _, c in ipairs(f._children) do if not c._ownStrata then c._strata = s down(c) end end end
  self._ownStrata = true
  down(self)
end
function Frame:GetFrameStrata() return self._strata end
function Frame:SetFrameLevel(l)
  local d = l - (self._level or 0)
  self._level = l
  local function down(f) for _, c in ipairs(f._children) do c._level = (c._level or 0) + d down(c) end end
  down(self)
end
function Frame:GetFrameLevel() return self._level end
function Frame:SetToplevel() end
function Frame:Raise() end
function Frame:Lower() end
function Frame:EnableMouse(v) self._mouse = v and true or false end
function Frame:IsMouseEnabled() return self._mouse == true end
function Frame:EnableMouseWheel(v) self._wheel = v and true or false end
function Frame:IsMouseWheelEnabled() return self._wheel == true end
function Frame:EnableKeyboard(v) self._keyboard = v end
function Frame:SetPropagateKeyboardInput() end
function Frame:SetMovable(v) self._movable = v and true or false end
function Frame:IsMovable() return self._movable == true end
function Frame:SetResizable() end
function Frame:SetUserPlaced(v) self._userPlaced = v end
function Frame:SetClampedToScreen(v) self._clamped = v end
function Frame:SetClampRectInsets() end
function Frame:SetHitRectInsets() end
function Frame:SetDontSavePosition() end
function Frame:RegisterForDrag(...) self._drag = { ... } end
function Frame:StartMoving()
  if not self._movable then error("StartMoving: frame is not movable", 2) end
  self._moving = true
end
function Frame:StopMovingOrSizing() self._moving = false end
function Frame:SetID(i) self._idn = i end
function Frame:GetID() return self._idn or 0 end
function Frame:SetAttribute(k, v) guardProtected(self, "SetAttribute") self._attr = self._attr or {} self._attr[k] = v end
function Frame:GetAttribute(k) return self._attr and self._attr[k] end
function Frame:IsProtected() return self._protected == true end
function Frame:SetFixedFrameStrata() end
function Frame:SetFixedFrameLevel() end
function Frame:RegisterEvent(e)
  if E2E_KNOWN_EVENTS and not E2E_KNOWN_EVENTS[e] then error('Attempt to register unknown event "' .. tostring(e) .. '"', 2) end
  self._events[e] = true
end
function Frame:RegisterUnitEvent(e) return self:RegisterEvent(e) end
function Frame:UnregisterEvent(e) self._events[e] = nil end
function Frame:UnregisterAllEvents() self._events = {} end
function Frame:IsEventRegistered(e) return self._events[e] == true end
-- BackdropTemplate (Classic 1.15 has BackdropTemplateMixin).
function Frame:SetBackdrop(b) self._backdrop = b end
function Frame:SetBackdropColor(r, g, b, a) self._bdColor = { r, g, b, a or 1 } end
function Frame:SetBackdropBorderColor(r, g, b, a) self._bdBorder = { r, g, b, a or 1 } end
function Frame:ApplyBackdrop() end

-- Scripts
local SCRIPTS = {}
function Frame:SetScript(name, fn)
  if type(name) ~= "string" then error("SetScript: name", 2) end
  self._scripts[name] = fn
end
function Frame:GetScript(name) return self._scripts[name] end
function Frame:HasScript() return true end
function Frame:HookScript(name, fn)
  local old = self._scripts[name]
  if old then self._scripts[name] = function(...) old(...) return fn(...) end else self._scripts[name] = fn end
end
local function fire(o, name, ...)
  local fn = o._scripts and o._scripts[name]
  if fn then return fn(o, ...) end
end
W.fire = fire

-- Buttons
function Button:SetText(t)
  if not self._fs then
    self._fs = self:CreateFontString(nil, "OVERLAY", self._normalFont or "GameFontNormal")
    self._fs:SetPoint("CENTER")
  end
  self._fs:SetText(t)
end
function Button:GetText() return self._fs and self._fs:GetText() end
function Button:GetFontString() return self._fs end
function Button:SetFontString(fs) self._fs = fs end
function Button:SetFormattedText(fmt, ...) self:SetText(fmt:format(...)) end
function Button:SetNormalFontObject(f) self._normalFont = f if self._fs then self._fs:SetFontObject(f) end end
function Button:SetHighlightFontObject() end
function Button:SetDisabledFontObject() end
function Button:GetTextWidth() return self._fs and self._fs:GetStringWidth() or 0 end
local function btnTex(self, slot, tex, layer)
  if type(tex) == "string" or type(tex) == "number" then
    local t = self["_" .. slot] or self:CreateTexture(nil, layer)
    t:SetTexture(tex) t:SetAllPoints(self)
    tex = t
  end
  self["_" .. slot] = tex
  if tex and slot == "highlight" then tex._layer = "HIGHLIGHT" tex._isHighlight = true end
end
function Button:SetNormalTexture(t) btnTex(self, "normal", t, "ARTWORK") end
function Button:SetPushedTexture(t) btnTex(self, "pushed", t, "ARTWORK") if self._pushed then self._pushed._hidden = true end end
function Button:SetDisabledTexture(t) btnTex(self, "disabled", t, "ARTWORK") if self._disabled then self._disabled._hidden = true end end
function Button:SetHighlightTexture(t) btnTex(self, "highlight", t, "HIGHLIGHT") end
function Button:GetNormalTexture() return self._normal end
function Button:GetHighlightTexture() return self._highlight end
function Button:GetPushedTexture() return self._pushed end
function Button:RegisterForClicks(...) self._clicks = { ... } end
function Button:SetEnabled(v) self._enabled = v and true or false end
function Button:Enable() self._enabled = true end
function Button:Disable() self._enabled = false end
function Button:IsEnabled() return self._enabled ~= false end
function Button:LockHighlight() end
function Button:UnlockHighlight() end
function Button:SetButtonState() end
function Button:SetMotionScriptsWhileDisabled() end
function Button:Click(btn, down)
  if not self._enabled then return end
  local d = down and true or false
  if getmetatable(self) == CheckButton then self._checked = not self._checked end
  fire(self, "PreClick", btn or "LeftButton", d)
  fire(self, "OnClick", btn or "LeftButton", d)
  fire(self, "PostClick", btn or "LeftButton", d)
end
function CheckButton:SetChecked(v) self._checked = v and true or false end
function CheckButton:GetChecked() return self._checked == true end
function CheckButton:SetCheckedTexture(t) btnTex(self, "checkedTex", t, "OVERLAY") end
function CheckButton:GetCheckedTexture() return self._checkedTex end

-- Edit boxes
function EditBox:SetText(t)
  t = tostring(t or "")
  if self._maxLetters and self._maxLetters > 0 and utf8len(t) > self._maxLetters then t = t:sub(1, self._maxLetters) end
  self._text = t
  self._hl = nil
  fire(self, "OnTextChanged", false)
end
function EditBox:GetText() return self._text or "" end
function EditBox:Insert(t) self:SetText((self._text or "") .. t) end
function EditBox:GetNumLetters() return utf8len(self._text or "") end
function EditBox:SetMaxLetters(n) self._maxLetters = n end
function EditBox:GetMaxLetters() return self._maxLetters or 0 end
function EditBox:SetMaxBytes(n) self._maxBytes = n end
function EditBox:HighlightText(a, b)
  local len = #(self._text or "")
  a, b = a or 0, b or len
  if b < 0 then b = len end
  self._hl = { a, b }
end
function EditBox:ClearHighlightText() self._hl = nil end
function EditBox:SetFocus() self._focus = true W.focus = self fire(self, "OnEditFocusGained") end
function EditBox:ClearFocus() if self._focus then self._focus = false fire(self, "OnEditFocusLost") end end
function EditBox:HasFocus() return self._focus == true end
function EditBox:SetAutoFocus(v) self._autoFocus = v end
function EditBox:SetMultiLine(v) self._multi = v end
function EditBox:IsMultiLine() return self._multi == true end
function EditBox:SetNumeric(v) self._numeric = v end
function EditBox:SetCursorPosition(p) self._cursor = p end
function EditBox:GetCursorPosition() return self._cursor or 0 end
function EditBox:SetTextInsets(l, r, t, b) self._insets = { l, r, t, b } end
function EditBox:SetFontObject(fo)
  if type(fo) == "string" then fo = _G[fo] end
  self._fontObj, self._font = fo, nil
end
function EditBox:GetFontObject() return self._fontObj end
function EditBox:SetFont(file, size, flags) self._font = { file, size, flags or "" } return true end
function EditBox:GetFont() return fontOf(self) end
function EditBox:SetTextColor(r, g, b, a) self._tcolor = { r, g, b, a or 1 } end
function EditBox:SetJustifyH(j) self._justifyH = j end
function EditBox:SetJustifyV(j) self._justifyV = j end
function EditBox:SetSpacing(s) self._spacing = s end
function EditBox:SetHistoryLines() end
function EditBox:SetAltArrowKeyMode() end
function EditBox:SetCountInvisibleLetters() end
function EditBox:IsAutoFocus() return self._autoFocus == true end

-- Scroll frames
function ScrollFrame:SetScrollChild(c) self._child = c c._scrollOf = self end
function ScrollFrame:GetScrollChild() return self._child end
function ScrollFrame:SetVerticalScroll(v) self._vscroll = v end
function ScrollFrame:GetVerticalScroll() return self._vscroll or 0 end
function ScrollFrame:SetHorizontalScroll(v) self._hscroll = v end
function ScrollFrame:GetHorizontalScroll() return self._hscroll or 0 end
function ScrollFrame:UpdateScrollChildRect() end
function ScrollFrame:GetVerticalScrollRange()
  if not self._child then return 0 end
  return math.max(0, self._child:GetHeight() - self:GetHeight())
end

-- Sliders and status bars
-- The client keeps a slider's thumb at the value's place along the track.
local function placeThumb(self)
  local th = self._thumb
  if not th then return end
  local lo, hi = self._min or 0, self._max or 1
  local frac = hi > lo and ((self._value or lo) - lo) / (hi - lo) or 0
  th:ClearAllPoints()
  if self._orient == "VERTICAL" then th:SetPoint("CENTER", self, "TOP", 0, -frac * (self._h or 0))
  else th:SetPoint("CENTER", self, "LEFT", frac * (self._w or 0), 0) end
end
local function setValue(self, v, user)
  local lo, hi = self._min or 0, self._max or 1
  if v < lo then v = lo end
  if v > hi then v = hi end
  if self._step and self._step > 0 then v = lo + math.floor((v - lo) / self._step + 0.5) * self._step end
  local changed = v ~= self._value
  self._value = v
  placeThumb(self)
  if changed then fire(self, "OnValueChanged", v, user and true or false) end
end
function Slider:SetMinMaxValues(a, b) self._min, self._max = a, b if self._value then setValue(self, self._value) end end
function Slider:GetMinMaxValues() return self._min or 0, self._max or 1 end
function Slider:SetValue(v) setValue(self, v, false) end
function Slider:GetValue() return self._value or self._min or 0 end
function Slider:SetValueStep(s) self._step = s end
function Slider:GetValueStep() return self._step or 0 end
function Slider:SetObeyStepOnDrag() end
function Slider:SetStepsPerPage() end
function Slider:SetOrientation(o) self._orient = o end
function Slider:SetThumbTexture(t)
  if type(t) == "string" or type(t) == "number" then
    local tex = self._thumb or self:CreateTexture(nil, "OVERLAY")
    tex:SetTexture(t)
    t = tex
  end
  self._thumb = t
  placeThumb(self)
end
function Slider:GetThumbTexture() return self._thumb end
function Slider:Enable() self._enabled = true end
function Slider:Disable() self._enabled = false end
function Slider:IsEnabled() return self._enabled ~= false end
W.userSlide = function(s, v) setValue(s, v, true) end
function StatusBar:SetMinMaxValues(a, b) self._min, self._max = a, b end
function StatusBar:GetMinMaxValues() return self._min or 0, self._max or 1 end
function StatusBar:SetValue(v) self._value = v end
function StatusBar:GetValue() return self._value or 0 end
function StatusBar:SetStatusBarTexture(t) self._sbTex = t end
function StatusBar:GetStatusBarTexture() return self._sbTexObj or self:CreateTexture() end
function StatusBar:SetStatusBarColor(r, g, b, a) self._sbColor = { r, g, b, a } end

-- ---------------------------------------------------------------- tooltips
function Tooltip:SetOwner(owner, anchor, x, y)
  self._owner, self._anchor = owner, anchor
  self:ClearLines()
  self:ClearAllPoints()
  if anchor == "ANCHOR_NONE" then return end
  if anchor == "ANCHOR_LEFT" then self:SetPoint("BOTTOMRIGHT", owner, "TOPLEFT", x or 0, y or 0)
  elseif anchor == "ANCHOR_TOP" then self:SetPoint("BOTTOM", owner, "TOP", x or 0, y or 0)
  elseif anchor == "ANCHOR_BOTTOM" then self:SetPoint("TOP", owner, "BOTTOM", x or 0, y or 0)
  elseif anchor == "ANCHOR_BOTTOMRIGHT" then self:SetPoint("TOPRIGHT", owner, "BOTTOMRIGHT", x or 0, y or 0)
  else self:SetPoint("BOTTOMLEFT", owner, "TOPRIGHT", x or 0, y or 0) end
end
function Tooltip:GetOwner() return self._owner end
function Tooltip:GetAnchorType() return self._anchor end
function Tooltip:IsOwned(f) return self._owner == f end
function Tooltip:ClearLines()
  for _, l in ipairs(self._lines or {}) do l:Hide() l:SetText(nil) end
  self._n = 0
  self._itemSource = nil
  self:_layout()
end
function Tooltip:_line(text, r, g, b, wrap, font)
  self._lines = self._lines or {}
  self._n = (self._n or 0) + 1
  local fs = self._lines[self._n]
  if not fs then
    fs = self:CreateFontString((self._name or "Tooltip") .. "TextLeft" .. self._n, "ARTWORK", font)
    self._lines[self._n] = fs
  end
  fs:SetFontObject(font)
  fs:SetText(text) fs:SetTextColor(r or 1, g or .82, b or 0, 1) fs:Show()
  fs._wrapWanted = wrap
  self:_layout()
end
function Tooltip:_layout()
  local y, w = 10, 0
  for i = 1, self._n or 0 do
    local fs = self._lines[i]
    fs:ClearAllPoints()
    fs._w = nil
    local sw = fs:GetStringWidth()
    if fs._wrapWanted and sw > 260 then fs:SetWidth(260) sw = 260 end
    fs:SetPoint("TOPLEFT", self, "TOPLEFT", 10, -y)
    y = y + fs:GetHeight() + 2
    w = math.max(w, sw)
  end
  self:SetSize(w + 20, y + 8)
end
function Tooltip:SetText(t, r, g, b, a, wrap)
  self:ClearLines()
  self:_line(t, r or 1, g or 1, b or 1, wrap, "GameTooltipHeaderText")
end
function Tooltip:AddLine(t, r, g, b, wrap) self:_line(t, r, g, b, wrap, "GameTooltipText") end
function Tooltip:AddDoubleLine(a, b, r1, g1, b1) self:_line(tostring(a) .. "  " .. tostring(b), r1, g1, b1, false, "GameTooltipText") end
function Tooltip:NumLines() return self._n or 0 end
function Tooltip:SetMinimumWidth() end
function Tooltip:SetPadding() end
function Tooltip:SetHyperlink(link)
  local id = type(link) == "string" and (not issecretvalue or not issecretvalue(link)) and tonumber(link:match("item:(%d+)"))
  local lines = E2E_TOOLTIPS and ((not issecretvalue or not issecretvalue(link)) and E2E_TOOLTIPS[link] or (id and E2E_TOOLTIPS[id]))
  if type(lines) == "table" and #lines > 0 then
    self:SetText(lines[1])
    for i = 2, #lines do self:AddLine(lines[i]) end
  else
    self:SetText(link)
  end
  self._itemSource = { kind = "hyperlink", link = link }
end
function Tooltip:SetItemByID(id)
  if type(id) ~= "number" or id <= 0 then self:ClearLines() return end
  local name
  if type(GetItemInfo) == "function" then
    local ok, n = pcall(GetItemInfo, id)
    if ok and type(n) == "string" and (not issecretvalue or not issecretvalue(n)) and n ~= "" then name = n end
  end
  self:SetText(name or ("item:" .. tostring(id)))
  self._itemSource = { kind = "itemID", id = id }
end
local function tooltipLootText(slot)
  local link = type(GetLootSlotLink) == "function" and GetLootSlotLink(slot) or nil
  local name = nil
  if link and issecretvalue and issecretvalue(link) then
    return "loot:" .. tostring(slot), nil
  end
  if not link and type(GetLootSlotInfo) == "function" then
    local _, nm = GetLootSlotInfo(slot)
    if nm and issecretvalue and issecretvalue(nm) then nm = "loot:" .. tostring(slot) end
    name = nm
  end
  return link or name, link
end
function Tooltip:SetLootItem(slot)
  self:ClearLines()
  local text, link = tooltipLootText(slot)
  if not text then return end
  self:SetText(text)
  self._itemSource = { kind = "loot", slot = slot, link = link }
end
function Tooltip:SetLootSlot(slot)
  self:ClearLines()
  local text, link = tooltipLootText(slot)
  if not text then return end
  self:SetText(text)
  self._itemSource = { kind = "lootSlot", slot = slot, link = link }
end
function Tooltip:SetBagItem(bag, slot)
  self:ClearLines()
  local link
  if C_Container and type(C_Container.GetContainerItemLink) == "function" then
    link = C_Container.GetContainerItemLink(bag, slot)
  elseif type(GetContainerItemLink) == "function" then
    link = GetContainerItemLink(bag, slot)
  end
  if not link and C_Container and type(C_Container.GetContainerItemInfo) == "function" then
    local info = C_Container.GetContainerItemInfo(bag, slot)
    if type(info) == "table" then link = info.hyperlink or (info.itemID and ("item:" .. tostring(info.itemID))) end
  elseif not link and type(GetContainerItemInfo) == "function" then
    local _, _, _, _, _, _, lnk, _, _, iid = GetContainerItemInfo(bag, slot)
    link = lnk or (iid and ("item:" .. tostring(iid)))
  end
  if not link then return end
  local lines = E2E_BAG_TOOLTIPS and E2E_BAG_TOOLTIPS[tostring(bag) .. ":" .. tostring(slot)]
  if type(lines) == "table" and #lines > 0 then
    self:SetText(lines[1])
    for i = 2, #lines do self:AddLine(lines[i]) end
  else
    self:SetText(link)
  end
  self._itemSource = { kind = "bag", bag = bag, slot = slot, link = link }
end
function Tooltip:FadeOut() self:Hide() end
function Tooltip:GetLine(i) return self._lines and self._lines[i] end

-- ---------------------------------------------------------------- CreateFrame
local KINDS = { Frame = Frame, Button = Button, CheckButton = CheckButton, EditBox = EditBox, ScrollFrame = ScrollFrame,
  Slider = Slider, StatusBar = StatusBar, GameTooltip = Tooltip, Cooldown = Frame, Model = Frame, PlayerModel = Frame,
  MessageFrame = Frame, ScrollingMessageFrame = Frame, SimpleHTML = Frame, ColorSelect = Frame, Minimap = Frame }
local TEMPLATES = { BackdropTemplate = true, UIPanelButtonTemplate = true, UIPanelScrollFrameTemplate = true,
  InputBoxTemplate = true, OptionsSliderTemplate = true, UICheckButtonTemplate = true, GameTooltipTemplate = true,
  UIPanelCloseButton = true, SecureActionButtonTemplate = true, ChatConfigCheckButtonTemplate = true }
function CreateFrame(kind, name, parent, template)
  local cls = KINDS[kind]
  if not cls then error("CreateFrame: unknown frame type " .. tostring(kind), 2) end
  local isProtected = false
  if template then
    for t in tostring(template):gmatch("[^,%s]+") do
      if not TEMPLATES[t] then error("CreateFrame: unknown template " .. t, 2) end
      if t == "SecureActionButtonTemplate" then isProtected = true end
    end
  end
  if isProtected and inCombat() then error("CreateFrame: cannot create protected frame in combat", 2) end
  local f = newFrame(cls, kind, name, parent)
  f._template = template
  if isProtected then f._protected = true end
  if template and template:find("UIPanelButtonTemplate") then f._normalFont = "GameFontNormal" end
  if template and template:find("InputBoxTemplate") then f:SetFontObject("ChatFontNormal") end
  if template and template:find("OptionsSliderTemplate") and name then
    _G[name .. "Low"] = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    _G[name .. "High"] = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    _G[name .. "Text"] = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  end
  if template and template:find("UICheckButtonTemplate") then
    f.text = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    f.text:SetPoint("LEFT", f, "RIGHT", 2, 0)
    if name then _G[name .. "Text"] = f.text end
  end
  if template and template:find("UIPanelScrollFrameTemplate") then
    f.ScrollBar = newFrame(Slider, "Slider", name and (name .. "ScrollBar") or nil, f)
    f.ScrollBar:SetPoint("TOPLEFT", f, "TOPRIGHT", 6, -16)
    f.ScrollBar:SetPoint("BOTTOMLEFT", f, "BOTTOMRIGHT", 6, 16)
    f.ScrollBar:SetWidth(16)
  end
  if kind == "EditBox" and not f._fontObj then f._fontObj = nil end
  return f
end

-- ---------------------------------------------------------------- the screen
UIParent = setmetatable({}, Frame)
UIParent._kind, UIParent._name, UIParent._id = "Frame", "UIParent", nextId()
UIParent._points, UIParent._shown, UIParent._alpha, UIParent._scale = {}, true, 1, 1
UIParent._scripts, UIParent._children, UIParent._regions, UIParent._events = {}, {}, {}, {}
UIParent._strata, UIParent._level = "MEDIUM", 0
function UIParent:GetEffectiveScale() return W.uiScale * self._scale end
function UIParent:GetScale() return W.uiScale * self._scale end
function UIParent:SetScale(s) W.uiScale = s end
function UIParent:IsVisible() return self._shown end
WorldFrame = UIParent
function GetScreenWidth() return BASE_W / W.uiScale end
function GetScreenHeight() return BASE_H / W.uiScale end
function GetPhysicalScreenSize() return SCREEN_W, SCREEN_H end
function E2E_SET_UISCALE(s)
  W.uiScale = s
  if E2E_FIRE then E2E_FIRE("UI_SCALE_CHANGED") end
end

GameTooltip = CreateFrame("GameTooltip", "GameTooltip", UIParent, "GameTooltipTemplate")
GameTooltip:SetFrameStrata("TOOLTIP")
-- The client's tooltip backdrop (dark blue-black, grey edge), so a dump shows the tooltip as drawn.
GameTooltip.bg = GameTooltip:CreateTexture(nil, "BACKGROUND")
GameTooltip.bg:SetAllPoints(GameTooltip)
GameTooltip.bg:SetColorTexture(.024, .024, .055, .94)
for i, p in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" }, { "TOPRIGHT", "BOTTOMRIGHT" } }) do
  local e = GameTooltip:CreateTexture(nil, "BORDER")
  e:SetPoint(p[1], GameTooltip, p[1]) e:SetPoint(p[2], GameTooltip, p[2])
  if i <= 2 then e:SetHeight(1) else e:SetWidth(1) end
  e:SetColorTexture(.43, .43, .47, 1)
  GameTooltip["edge" .. i] = e
end
GameTooltip:Hide()
GameTooltip._n = 0

BackdropTemplateMixin = BackdropTemplateMixin or {}
CLOSE, OKAY, CANCEL, ACCEPT, YES, NO = "Close", "Okay", "Cancel", "Accept", "Yes", "No"
UISpecialFrames = UISpecialFrames or {}
function CloseSpecialWindows()
  local closed = false
  for _, n in ipairs(UISpecialFrames) do
    local f = _G[n]
    if f and f:IsShown() then f:Hide() closed = true end
  end
  return closed
end
function CreateColor(r, g, b, a)
  return { r = r, g = g, b = b, a = a or 1, GetRGB = function(c) return c.r, c.g, c.b end, GetRGBA = function(c) return c.r, c.g, c.b, c.a end }
end
RAID_CLASS_COLORS = {}
for k, v in pairs({ WARRIOR = { .78, .61, .43 }, MAGE = { .25, .78, .92 }, ROGUE = { 1, .96, .41 }, DRUID = { 1, .49, .04 },
  HUNTER = { .67, .83, .45 }, SHAMAN = { 0, .44, .87 }, PRIEST = { 1, 1, 1 }, WARLOCK = { .53, .53, .93 }, PALADIN = { .96, .55, .73 } }) do
  RAID_CLASS_COLORS[k] = { r = v[1], g = v[2], b = v[3], colorStr = "ff" .. string.format("%02x%02x%02x", v[1] * 255, v[2] * 255, v[3] * 255) }
end
CLASS_ICON_TCOORDS = { WARRIOR = { 0, .25, 0, .25 }, MAGE = { .25, .49609375, 0, .25 }, ROGUE = { .49609375, .7421875, 0, .25 },
  DRUID = { .7421875, .98828125, 0, .25 }, HUNTER = { 0, .25, .25, .5 }, SHAMAN = { .25, .49609375, .25, .5 },
  PRIEST = { .49609375, .7421875, .25, .5 }, WARLOCK = { .7421875, .98828125, .25, .5 }, PALADIN = { 0, .25, .5, .75 } }
ITEM_QUALITY_COLORS = {}
for q, c in pairs({ [0] = { .62, .62, .62 }, [1] = { 1, 1, 1 }, [2] = { .12, 1, 0 }, [3] = { 0, .44, .87 }, [4] = { .64, .21, .93 }, [5] = { 1, .5, 0 } }) do
  ITEM_QUALITY_COLORS[q] = { r = c[1], g = c[2], b = c[3] }
end
LOCALIZED_CLASS_NAMES_MALE = { WARRIOR = "Warrior", MAGE = "Mage", ROGUE = "Rogue", DRUID = "Druid", HUNTER = "Hunter",
  SHAMAN = "Shaman", PRIEST = "Priest", WARLOCK = "Warlock", PALADIN = "Paladin" }
GetClassInfo = nil
PlaySound = function() end
SOUNDKIT = { IG_MAINMENU_OPEN = 850, IG_MAINMENU_CLOSE = 851, U_CHAT_SCROLL_BUTTON = 1115 }
IsShiftKeyDown = function() return false end
IsControlKeyDown = function() return false end
GetCursorPosition = function() return 0, 0 end
hooksecurefunc = hooksecurefunc or function(t, name, fn)
  if type(t) == "string" then t, name, fn = _G, t, name end
  local old = t[name]
  t[name] = function(...) local r = { old(...) } fn(...) return unpack(r) end
end

-- ---------------------------------------------------------------- events: reach frames made here and by STUBS
local stubFire, stubRegistered = E2E_FIRE, E2E_REGISTERED
function E2E_FIRE(e, ...)
  if stubFire then stubFire(e, ...) end
  for _, f in ipairs(frames) do
    if f._events[e] and f._scripts.OnEvent then f._scripts.OnEvent(f, e, ...) end
  end
end
function E2E_REGISTERED(e)
  if stubRegistered and stubRegistered(e) then return true end
  for _, f in ipairs(frames) do if f._events[e] then return true end end
  return false
end

-- ---------------------------------------------------------------- test input helpers
function E2E_CLICK(b, btn, down) b:Click(btn, down) end
function E2E_ENTER(f) fire(f, "OnEnter", true) end
function E2E_LEAVE(f) fire(f, "OnLeave", true) end
function E2E_WHEEL(f, d) fire(f, "OnMouseWheel", d) end
-- Typing into an edit box: the text changes as user input.
function E2E_TYPE(eb, text)
  eb._text = text
  if eb._maxLetters and eb._maxLetters > 0 and utf8len(text) > eb._maxLetters then eb._text = text:sub(1, eb._maxLetters) end
  fire(eb, "OnTextChanged", true)
end
function E2E_KEY(eb, which) fire(eb, which == "ENTER" and "OnEnterPressed" or which == "ESCAPE" and "OnEscapePressed" or which) end
function E2E_SLIDE(s, v) setValue(s, v, true) end
-- Drags a frame by (dx, dy) screen pixels (dy positive = down), the way the client moves it.
function E2E_DRAG(handle, dx, dy)
  fire(handle, "OnDragStart", "LeftButton")
  local f = handle
  while f and not f._moving do f = f._parent end
  if f then
    local e = W.scaleOf(f)
    local l, b, w, h = rectOf(f)
    local left, top = l / e + dx / PX / e, (b + h) / e - dy / PX / e
    f:ClearAllPoints()
    f:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", left, top)
  end
  fire(handle, "OnDragStop")
end
-- Screen-pixel rectangle (x, y from the top left, w, h) of an object.
function E2E_RECT(o)
  local l, b, w, h = rectOf(o)
  return l * PX, (BASE_H - (b + h)) * PX, w * PX, h * PX
end

-- ---------------------------------------------------------------- the dump
local function keyOf(o)
  local p = o._parent
  if p then
    local best
    for k, v in pairs(p) do
      if v == o and type(k) == "string" and k:sub(1, 1) ~= "_" and (not best or #k < #best) then best = k end
    end
    if best then return best end
  end
  if o._name then return o._name end
  local idx = 0
  if p then
    local list = (getmetatable(o) == Texture or getmetatable(o) == FontString) and p._regions or p._children
    for i, x in ipairs(list) do if x == o then idx = i break end end
  end
  return o._kind .. idx
end
local function pathOf(o)
  local parts = {}
  local x = o
  while x and x ~= UIParent do
    table.insert(parts, 1, keyOf(x))
    if x._name then break end
    x = x._parent
  end
  return table.concat(parts, ".")
end
W.pathOf = pathOf
local function rgba(c) if c then return { r = c[1], g = c[2], b = c[3], a = c[4] or 1 } end end
local function visibleRegion(r)
  if not r._shown or r._hidden then return false end
  if r._isHighlight or r._layer == "HIGHLIGHT" then return false end -- shown on mouse-over only
  return r._parent:IsVisible()
end
function E2E_DUMP()
  local items = {}
  local function push(o, key) items[#items + 1] = { o = o, key = key } end
  for _, o in ipairs(W.all) do
    local mt = getmetatable(o)
    if mt == Texture or mt == FontString then
      if visibleRegion(o) and (mt == Texture or (o._text and o._text ~= "")) then
        local p = o._parent
        push(o, { STRATA_I[p._strata] or 3, p._level or 0, p._id, LAYER_I[o._layer] or 3, o._sub or 0, o._id })
      end
    elseif o ~= UIParent and o:IsVisible() then
      -- An edit box's text draws above its own textures (between ARTWORK and OVERLAY).
      push(o, { STRATA_I[o._strata] or 3, o._level or 0, o._id, mt == EditBox and 3.5 or 0, 0, 0 })
    end
  end
  table.sort(items, function(a, b)
    for i = 1, 6 do if a.key[i] ~= b.key[i] then return a.key[i] < b.key[i] end end
    return false
  end)
  local nodes = {}
  for i, it in ipairs(items) do
    local o = it.o
    local x, y, w, h = E2E_RECT(o)
    local mt = getmetatable(o)
    local holder = (mt == Texture or mt == FontString) and o._parent or o
    local n = { id = pathOf(o), kind = o._kind, x = x, y = y, w = w, h = h, strata = holder._strata, level = holder._level,
      order = i, alpha = W.alphaOf(o) }
    if mt == Texture or mt == FontString then n.layer = o._layer end
    if mt == Texture then
      n.color = rgba(o._color)
      if o._texture then n.texture = o._texture end
      if o._texcoord then n.texcoord = { l = o._texcoord[1], r = o._texcoord[2], t = o._texcoord[3], b = o._texcoord[4] } end
      n.vertex = rgba(o._vertex)
      n.desaturated = o._desat or nil
      if o._rotation then n.rotation = o._rotation end
    end
    if mt == FontString or mt == EditBox then
      local text = o._text
      if text and text ~= "" then
        n.text = text
        local file, size = fontOf(o)
        n.font = o._fontObj and o._fontObj._name or nil
        n.fontFile = file
        n.fontSize = size * W.scaleOf(o) * PX
        local r, g, b, a
        if mt == FontString then r, g, b, a = o:GetTextColor() else
          local c = o._tcolor or (o._fontObj and o._fontObj._color) or { 1, 1, 1, 1 } r, g, b, a = c[1], c[2], c[3], c[4] end
        n.textColor = { r = r, g = g, b = b, a = a }
        n.justifyH = o._justifyH or (mt == EditBox and "LEFT" or "CENTER")
        n.justifyV = o._justifyV or "MIDDLE"
        n.wrap = o._wrap ~= false and mt == FontString
        if mt == FontString and not (o._w and o._w > 0) then n.autoW = true end
        if mt == EditBox then
          n.highlight = o._hl and { o._hl[1], o._hl[2] } or nil
          if o._insets then n.insets = { l = o._insets[1], r = o._insets[2], t = o._insets[3], b = o._insets[4] } end
        end
      end
    end
    nodes[#nodes + 1] = n
  end
  return { screen = { w = SCREEN_W, h = SCREEN_H }, uiScale = W.uiScale, nodes = nodes }
end

-- Every visible FontString with its font file (tests: client fonts only).
function E2E_FONTS()
  local out = {}
  for _, o in ipairs(W.all) do
    local mt = getmetatable(o)
    if (mt == FontString or mt == EditBox) and o._parent and o._parent:IsVisible() and o._shown then
      local file = fontOf(o)
      out[#out + 1] = { path = pathOf(o), file = file, text = o._text }
    end
  end
  return out
end
