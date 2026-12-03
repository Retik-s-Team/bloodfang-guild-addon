-- Minimap button: the addon's icon on the minimap's edge. Left-click opens or closes the window, right-click opens
-- Settings, drag moves it around the edge. Its place (an angle in degrees from the minimap's centre, 0 = east,
-- counter-clockwise) and whether it shows are saved in settings.minimap = { angle = deg, hide = bool } for the WoW account.
-- No library: the frame follows the client's own minimap buttons (31x31, tracking border, zoom-button highlight).
-- Every client API it uses is checked first, so a client or UI without a minimap just has no button.
local ADDON, ns = ...
local UI = ns.ui
if not UI then return end
local K = UI.K

local M = { DEFAULT_ANGLE = 215, SIZE = 31, GAP = 5 }
UI.minimap = M

-- The saved table, made on first use. Without saved data (before ADDON_LOADED) it is a throwaway table.
function M.conf()
  local s = K.settings()
  if type(s.minimap) ~= "table" then s.minimap = {} end
  local m = s.minimap
  if type(m.angle) ~= "number" or m.angle ~= m.angle then m.angle = M.DEFAULT_ANGLE end
  return m
end
function M.angle() return M.conf().angle end
function M.hidden() return M.conf().hide == true end

-- Which quarters of the minimap are round for each GetMinimapShape() value (quarter 1 = bottom right, 2 = bottom left,
-- 3 = top right, 4 = top left). A square quarter puts the button on the square's edge instead of the circle.
local SHAPES = {
  ROUND = { true, true, true, true }, SQUARE = { false, false, false, false },
  ["CORNER-TOPLEFT"] = { false, false, false, true }, ["CORNER-TOPRIGHT"] = { false, false, true, false },
  ["CORNER-BOTTOMLEFT"] = { false, true, false, false }, ["CORNER-BOTTOMRIGHT"] = { true, false, false, false },
  ["SIDE-LEFT"] = { false, true, false, true }, ["SIDE-RIGHT"] = { true, false, true, false },
  ["SIDE-TOP"] = { false, false, true, true }, ["SIDE-BOTTOM"] = { true, true, false, false },
  ["TRICORNER-TOPLEFT"] = { false, true, true, true }, ["TRICORNER-TOPRIGHT"] = { true, false, true, true },
  ["TRICORNER-BOTTOMLEFT"] = { true, true, false, true }, ["TRICORNER-BOTTOMRIGHT"] = { true, true, true, false },
}

-- The button's centre offset from the minimap's centre for an angle, in the minimap's units.
function M.offset(angle)
  local mm = Minimap
  local r = ((mm and mm.GetWidth and mm:GetWidth()) or 140) / 2 + M.GAP
  local a = math.rad(angle or M.DEFAULT_ANGLE)
  local x, y = math.cos(a), math.sin(a)
  local shape = type(GetMinimapShape) == "function" and GetMinimapShape() or "ROUND"
  local q = 1
  if x < 0 then q = q + 1 end
  if y > 0 then q = q + 2 end
  local round = (SHAPES[shape] or SHAPES.ROUND)[q]
  if round then return x * r, y * r end
  local diag = math.sqrt(2 * r * r) - 10
  return math.max(-r, math.min(x * diag, r)), math.max(-r, math.min(y * diag, r))
end

function M.place()
  local b = M.button
  if not b then return end
  local x, y = M.offset(M.angle())
  b:ClearAllPoints()
  b:SetPoint("CENTER", Minimap, "CENTER", x, y)
end

-- The angle from the minimap's centre to the cursor. GetCursorPosition is in screen units; dividing by the minimap's
-- effective scale (UIParent's scale times its own) puts it in the minimap's units, the same as GetCenter.
function M.cursorAngle()
  local mm = Minimap
  if not (mm and mm.GetCenter and type(GetCursorPosition) == "function") then return nil end
  local mx, my = mm:GetCenter()
  local cx, cy = GetCursorPosition()
  if not (mx and my and cx and cy) then return nil end
  local scale = (mm.GetEffectiveScale and mm:GetEffectiveScale()) or (UIParent and UIParent:GetEffectiveScale()) or 1
  cx, cy = cx / scale, cy / scale
  local deg = math.deg(math.atan2(cy - my, cx - mx)) % 360
  return math.floor(deg * 10 + .5) / 10 % 360
end

local function dragUpdate()
  local a = M.cursorAngle()
  if not a then return end
  M.conf().angle = a
  M.place()
end

local TIPS = { "Left-click: open window", "Right-click: settings", "Drag: move" }
function M.tipLines() return TIPS end

local function onEnter(self)
  if self.dragging or not GameTooltip then return end
  GameTooltip:SetOwner(self, "ANCHOR_LEFT")
  GameTooltip:SetText(ns.title or ADDON, 1, .82, 0)
  for _, l in ipairs(TIPS) do GameTooltip:AddLine(l, 1, 1, 1) end
  GameTooltip:Show()
end
local function onLeave(self)
  if GameTooltip and (not GameTooltip.IsOwned or GameTooltip:IsOwned(self)) then GameTooltip:Hide() end
end

function M.onClick(_, btn)
  if btn == "RightButton" then
    UI.show("set", { tab = "general" })
  else
    UI.toggle()
  end
end

-- The icon: the addon's own (Interface\AddOns\<folder>\Icon, shipped when the build has ADDON_ICON and named by the
-- toc's IconTexture), else the client icon the window uses.
function M.icon()
  local get = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
  local ok, v = pcall(get or function() end, ADDON, "IconTexture")
  if ok and type(v) == "string" and v ~= "" then return "Interface\\AddOns\\" .. ADDON .. "\\Icon" end
  return K.brandIcon()
end

local function build()
  local b = CreateFrame("Button", ADDON .. "MinimapButton", Minimap)
  b:SetSize(M.SIZE, M.SIZE)
  if b.SetFrameStrata then b:SetFrameStrata("MEDIUM") end
  if b.SetFrameLevel then b:SetFrameLevel(8) end
  b:EnableMouse(true)
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:RegisterForDrag("LeftButton")
  b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
  local bg = b:CreateTexture(nil, "BACKGROUND")
  bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
  bg:SetSize(20, 20)
  bg:SetPoint("TOPLEFT", b, "TOPLEFT", 7, -5)
  local icon = b:CreateTexture(nil, "ARTWORK")
  icon:SetTexture(M.icon())
  icon:SetSize(17, 17)
  icon:SetPoint("TOPLEFT", b, "TOPLEFT", 7, -6)
  local border = b:CreateTexture(nil, "OVERLAY")
  border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  border:SetSize(53, 53)
  border:SetPoint("TOPLEFT", b, "TOPLEFT", 0, 0)
  b.bg, b.icon, b.border = bg, icon, border
  b:SetScript("OnClick", M.onClick)
  b:SetScript("OnEnter", onEnter)
  b:SetScript("OnLeave", onLeave)
  b:SetScript("OnDragStart", function(self)
    self.dragging = true
    if self.LockHighlight then self:LockHighlight() end
    if GameTooltip and GameTooltip.IsOwned and GameTooltip:IsOwned(self) then GameTooltip:Hide() end
    self:SetScript("OnUpdate", dragUpdate)
  end)
  b:SetScript("OnDragStop", function(self)
    self:SetScript("OnUpdate", nil)
    self.dragging = nil
    if self.UnlockHighlight then self:UnlockHighlight() end
    dragUpdate()
  end)
  return b
end

-- Shows or hides the button as the setting says, building it the first time it is needed.
function M.refresh()
  if not (Minimap and type(CreateFrame) == "function") then return nil end
  if M.hidden() then
    if M.button then M.button:Hide() end
    return M.button
  end
  M.button = M.button or build()
  M.place()
  M.button:Show()
  return M.button
end

function M.setShown(on)
  M.conf().hide = not on
  M.refresh()
end

-- At login (saved data loaded, the minimap made). A failure is recorded with the UI's other errors, never raised.
function M.init()
  local ok, e = pcall(M.refresh)
  if not ok then
    local errs = ns.ui.errors
    errs[#errs + 1] = "minimap: " .. tostring(e)
  end
end

if ns.on then ns.on("PLAYER_LOGIN", M.init) end
