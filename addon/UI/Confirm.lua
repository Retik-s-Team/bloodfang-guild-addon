-- Shared alert / confirmation dialog (Variation A: repair warning, Sync now, loot list delete confirmation).
-- Addon-owned frame anchored TOP of UIParent at y = -135, centred horizontally, using the Kit's canvas and buttons.
-- Esc closes it first through Window.lua's UISpecialFrames stand-in (no keyboard capture).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K

local W = 360
local PAD_TOP, PAD_X, PAD_TEXT_BTN, PAD_BOTTOM = 20, 22, 16, 18
local BTN_H, BTN_MIN_W, BTN_GAP = 28, 96, 10
local Y_OFFSET = -135
local EDGE_OUTER, EDGE_INNER = "7a6132", "3b2f1a"

local frame, active

local function applyScale()
  if not frame then return end
  local base = UI.baseScale and UI.baseScale() or 1
  local user = UI.userScale and UI.userScale() or 1
  frame:SetScale(base * user)
end
UI.scaleConfirm = applyScale

local function build()
  if frame then return frame end
  frame = CreateFrame("Frame", ADDON .. "Confirm", UIParent)
  frame:SetFrameStrata("FULLSCREEN_DIALOG")
  frame:SetToplevel(true)
  frame:EnableMouse(true)
  frame:SetClampedToScreen(true)
  frame:SetWidth(W)
  frame:Hide()
  frame.c = K.canvas(frame)
  UI.confirm = frame
  applyScale()
  return frame
end

local function closeInternal(runCancel, releaseEsc)
  local prev = active
  active = nil
  if frame and frame:IsShown() then frame:Hide() end
  if releaseEsc and UI.releaseDialog then UI.releaseDialog("confirm") end
  if runCancel and prev and prev.onCancel then prev.onCancel() end
end

function UI.hideConfirm(runCancel)
  closeInternal(runCancel and true or false, true)
end

function UI.confirmId()
  return (frame and frame:IsShown() and active) and active.id or nil
end

function UI.confirmShown(id)
  if not (frame and frame:IsShown() and active) then return false end
  if id ~= nil then return active.id == id end
  return true
end

function UI.showConfirm(o)
  if type(o) ~= "table" then return false end
  if not (CreateFrame and UIParent) then return false end
  -- Cancel any previously open confirm dialog before replacing it.
  if active then closeInternal(true, false) end

  local f = build()
  applyScale()

  local spec = {
    id = o.id,
    text = o.text or "",
    button1 = o.button1 or OKAY or "OK",
    button2 = o.button2,
    onAccept = o.onAccept,
    onCancel = o.onCancel,
  }
  active = spec

  local c = f.c
  c:begin()
  local body = c:text("body", spec.text, PAD_X, PAD_TOP, {
    size = 14, color = "ink", w = W - 2 * PAD_X, wrap = true, justify = "CENTER", spacing = 4,
  })
  local bodyH = math.max(14, math.ceil(body:GetHeight() or 0))
  local btnY = PAD_TOP + bodyH + PAD_TEXT_BTN

  local function accept()
    local cur = active
    closeInternal(false, true)
    if cur and cur.onAccept then cur.onAccept() end
  end
  local function cancel()
    closeInternal(true, true)
  end

  local b1, w1 = c:button("btn1", 0, btnY, spec.button1, {
    variant = "pri", h = BTN_H, minW = BTN_MIN_W, size = 13, onClick = accept,
  })
  local b2, w2
  if spec.button2 then
    b2, w2 = c:button("btn2", 0, btnY, spec.button2, {
      variant = "cancel", h = BTN_H, minW = BTN_MIN_W, size = 13, onClick = cancel,
    })
  end

  local rowW = w1 + (w2 and (BTN_GAP + w2) or 0)
  local bx = math.floor((W - rowW) / 2 + .5)
  b1:ClearAllPoints()
  b1:SetPoint("TOPLEFT", f, "TOPLEFT", bx, -btnY)
  b1.x, b1.y = bx, btnY
  if b2 then
    b2:ClearAllPoints()
    b2:SetPoint("TOPLEFT", f, "TOPLEFT", bx + w1 + BTN_GAP, -btnY)
    b2.x, b2.y = bx + w1 + BTN_GAP, btnY
  end

  local H = btnY + BTN_H + PAD_BOTTOM
  c:box("bg", 0, 0, W, H, "bg", EDGE_OUTER, { layer = "BACKGROUND", sub = -8 })
  c:box("inner", 1, 1, W - 2, H - 2, nil, EDGE_INNER, { layer = "BORDER", sub = 0 })
  c:finish()

  f:SetSize(W, H)
  f:ClearAllPoints()
  f:SetPoint("TOP", UIParent, "TOP", 0, Y_OFFSET)
  if UI.claimDialog then
    UI.claimDialog("confirm", function()
      closeInternal(true, false)
    end)
  end
  f:Show()
  if f.Raise then f:Raise() end
  if UI.onConfirmShown then UI.onConfirmShown(spec.id, f) end
  return true
end
