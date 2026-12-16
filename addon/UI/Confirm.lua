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
local secBtn, pendingSecHide
local closeInternal

local function inCombat()
  return InCombatLockdown and InCombatLockdown() and true or false
end

local function applyScale()
  local base = UI.baseScale and UI.baseScale() or 1
  local user = UI.userScale and UI.userScale() or 1
  local s = base * user
  if frame then frame:SetScale(s) end
  if secBtn and not inCombat() then secBtn:SetScale(s) end
end
UI.scaleConfirm = applyScale

-- Standalone secure Reload button parented and anchored to UIParent (never a child of `frame` or anchored to it),
-- so hiding or re-laying out `frame` in combat is never blocked. Created out of combat at PLAYER_LOGIN (or lazily).
local function ensureSecureReload()
  if secBtn then return secBtn end
  if inCombat() or not (CreateFrame and UIParent) then return nil end
  local b = CreateFrame("Button", ADDON .. "ConfirmReload", UIParent, "SecureActionButtonTemplate")
  b:SetFrameStrata("FULLSCREEN_DIALOG")
  b:SetToplevel(true)
  b:SetClampedToScreen(true)
  b.bg = K.tex(b, "BACKGROUND")
  b.bg:SetAllPoints(b)
  b.edges = K.frameEdges(b, "BORDER")
  b.hl = K.tex(b, "HIGHLIGHT")
  b.hl:SetAllPoints(b)
  K.color(b.hl, "white", .06)
  b.label = K.fs(b, 13, false, "gold")
  b.label:SetPoint("CENTER", b, "CENTER", 0, 0)
  b:RegisterForClicks("AnyUp", "AnyDown")
  b:SetAttribute("type", "macro")
  b:SetAttribute("macrotext", "/reload")
  -- PostClick runs insecurely after SecureActionButton_OnClick; match its key-down/key-up check
  -- so mouse-down does not hide the button before mouse-up fires when ActionButtonUseKeyDown is off.
  local onPost = function(self, _, down)
    local useDown = self:GetAttribute("useOnKeyDown")
    if useDown == nil then
      useDown = GetCVarBool and GetCVarBool("ActionButtonUseKeyDown") and true or false
    else
      useDown = useDown and true or false
    end
    if (down and true or false) ~= useDown then return end
    if active and active.secureReload then
      closeInternal(false, true)
    end
  end
  if b.HookScript then b:HookScript("PostClick", onPost) else b:SetScript("PostClick", onPost) end
  K.styleButton(b, "Reload", { variant = "pri", h = BTN_H, minW = BTN_MIN_W, size = 13 })
  b:Hide()
  secBtn = b
  UI.confirmReload = b
  return b
end

local function hideSecureReload()
  if not (secBtn and secBtn:IsShown()) then
    pendingSecHide = false
    return
  end
  if inCombat() then
    pendingSecHide = true
    return
  end
  secBtn:Hide()
  pendingSecHide = false
end

local function build()
  if frame then return frame end
  frame = CreateFrame("Frame", ADDON .. "Confirm", UIParent)
  frame:SetFrameStrata("FULLSCREEN_DIALOG")
  frame:EnableMouse(true)
  frame:SetClampedToScreen(true)
  frame:SetWidth(W)
  frame:Hide()
  frame.c = K.canvas(frame)
  UI.confirm = frame
  applyScale()
  return frame
end

closeInternal = function(runCancel, releaseEsc)
  local prev = active
  active = nil
  if frame and frame:IsShown() then frame:Hide() end
  hideSecureReload()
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
  local useSecure = o.secureReload and true or false
  if useSecure and inCombat() then return false end
  -- Cancel any previously open confirm dialog before replacing it.
  if active then closeInternal(true, false) end

  local sb
  if useSecure then
    sb = ensureSecureReload()
    if not sb then return false end
  end

  local f = build()
  applyScale()

  local spec = {
    id = o.id,
    text = o.text or "",
    button1 = o.button1 or OKAY or "OK",
    button2 = o.button2,
    onAccept = o.onAccept,
    onCancel = o.onCancel,
    secureReload = useSecure,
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

  if useSecure then
    b1:Hide()
    K.styleButton(sb, spec.button1, { variant = "pri", h = BTN_H, minW = BTN_MIN_W, size = 13, w = w1 })
    sb:SetScale(f:GetScale())
    sb:SetFrameLevel(f:GetFrameLevel() + 10)
    sb:ClearAllPoints()
    sb:SetPoint("TOPLEFT", UIParent, "TOP", -W / 2 + bx, Y_OFFSET - btnY)
    sb:SetSize(w1, BTN_H)
    pendingSecHide = false
    sb:Show()
    if sb.Raise then sb:Raise() end
  else
    hideSecureReload()
  end

  if UI.onConfirmShown then UI.onConfirmShown(spec.id, f) end
  return true
end

if ns.on then
  ns.on("PLAYER_LOGIN", ensureSecureReload)
  ns.on("PLAYER_REGEN_DISABLED", function()
    if active and active.secureReload and not inCombat() then
      closeInternal(true, true)
    end
  end)
  ns.on("PLAYER_REGEN_ENABLED", function()
    ensureSecureReload()
    if pendingSecHide or (secBtn and secBtn:IsShown() and not (frame and frame:IsShown() and active and active.secureReload)) then
      hideSecureReload()
    elseif secBtn and secBtn:IsShown() then
      applyScale()
    end
  end)
end
