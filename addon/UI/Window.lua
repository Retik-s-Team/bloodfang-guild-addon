-- The main window (mockup frame a's chrome): sidebar (brand, nav with badges, sync footer), header (title, subtitle,
-- right slot, close X), tabs, body, window footer ("Sync now (reloads UI)"). Pages register in their own files.
-- Movable by the title, resized by the grip in its bottom-right corner, Esc closes (UISpecialFrames; an open dialog
-- first), remembers its position (settings.pos) and scale (windowScale, account-wide). The window's unscaled size is
-- always W_DEFAULT x H_DEFAULT on every page and tab; a taller page scrolls inside the body instead of growing the frame
-- (owner, 2026-12-03: the Link tab and the other pages must not change the window size).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K

UI.pages, UI.pst = UI.pages or {}, UI.pst or {}
UI.ORDER = { { head = "Guild" }, "home", "raids", "loot", { head = "Addon" }, "sync", "set" }
-- Old page ids that now live inside another page: Characters is Settings' Characters tab (UI/Settings.lua). Its own state
-- (the list or the Link view, the link flow) stays in UI.state("chars"), so UI.show("chars", { tab = "link" }) and
-- `<cmd> show chars` still work and land on Settings > Characters.
UI.ALIAS = { chars = { page = "set", tab = "chars" } }
UI.current = "home"
local W_DEFAULT, H_DEFAULT = 940, 640
local SIDE_W, FOOT_H = 184, 44
local FOOT_PAD, FOOT_GAP = 12, 5 -- sidebar status block: side margin, gap between its two lines

function UI.register(page)
  UI.pages[page.id] = page
  UI.pst[page.id] = UI.pst[page.id] or {}
end
function UI.state(id) UI.pst[id] = UI.pst[id] or {} return UI.pst[id] end

local win

-- ---------------------------------------------------------------- scale and position
-- One window unit is one screen pixel at 1080p (the mockups' 940x640 of 1920x1080), times the user's scale (0.6..1.4):
-- db().windowScale, one value for the WoW account (nil = 100%), set by dragging the resize grip.
local MIN_SCALE, MAX_SCALE = ns.WINDOW_SCALE_MIN or .6, ns.WINDOW_SCALE_MAX or 1.4
function UI.baseScale()
  local ui = (UIParent and UIParent.GetEffectiveScale and UIParent:GetEffectiveScale()) or 1
  if not ui or ui <= 0 then ui = 1 end
  return (768 / 1080) / ui
end
function UI.userScale()
  local d = K.db()
  local s = UI.dragScale or tonumber(d and d.windowScale)
  if not s then return 1 end
  return math.max(MIN_SCALE, math.min(MAX_SCALE, s))
end
function UI.applyScale()
  if UI.scaleConfirm then UI.scaleConfirm() end
  if not win then return end
  win:SetScale(UI.baseScale() * UI.userScale())
  UI.place()
end
-- settings.pos = { "TOPLEFT", x, y }: UIParent units from its bottom-left (independent of the window's scale).
function UI.place()
  if not win then return end
  local pos = K.settings().pos
  local s = win:GetScale()
  win:ClearAllPoints()
  if type(pos) == "table" and tonumber(pos[2]) and tonumber(pos[3]) then
    win:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", pos[2] / s, pos[3] / s)
  else
    win:SetPoint("CENTER", UIParent, "CENTER", 0, 20)
  end
end
local function savePos()
  local l, t = win:GetLeft(), win:GetTop()
  if not (l and t) then return end
  local s = win:GetScale()
  local st = K.settings()
  st.pos = { "TOPLEFT", l * s, t * s }
  UI.place()
end

-- ---------------------------------------------------------------- resize grip
-- Dragging the bottom-right grip scales the whole window (aspect kept) live; the scale is saved on release. The top-left
-- corner stays where it is. Cursor and window sizes are compared in the client's cursor units (GetCursorPosition), in
-- which a frame is width x effective scale wide.
local drag
local function snap(s) return math.floor(s * 100 + .5) / 100 end
local function gripMove()
  if not drag then return end
  local x, y = GetCursorPosition()
  local dx, dy = (x or drag.x) - drag.x, drag.y - (y or drag.y)
  local w, h = drag.w, drag.h
  local f = ((w + dx) * w + (h + dy) * h) / (w * w + h * h)
  UI.dragScale = math.max(MIN_SCALE, math.min(MAX_SCALE, snap(drag.s * f)))
  UI.applyScale()
end
local function gripDown(self)
  if drag then return end
  savePos() -- pin the top-left corner
  local x, y = GetCursorPosition()
  local e = win:GetEffectiveScale()
  drag = { x = x or 0, y = y or 0, w = win:GetWidth() * e, h = win:GetHeight() * e, s = UI.userScale() }
  self:SetScript("OnUpdate", gripMove)
end
local function gripUp(self)
  if not drag then return end
  gripMove()
  local s = UI.dragScale or drag.s
  drag, UI.dragScale = nil, nil
  self:SetScript("OnUpdate", nil)
  local d = K.db()
  if d then d.windowScale = (math.abs(s - 1) >= .005) and s or nil end
  UI.applyScale()
  savePos()
  UI.redraw()
end
local function buildGrip(level)
  local g = CreateFrame("Button", nil, win)
  g:SetSize(16, 16)
  g:SetPoint("BOTTOMRIGHT", win, "BOTTOMRIGHT", -2, 2)
  g:SetFrameLevel(level)
  g:SetNormalTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Up")
  g:SetHighlightTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Highlight")
  g:SetPushedTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Down")
  g:EnableMouse(true)
  g:SetScript("OnMouseDown", gripDown)
  g:SetScript("OnMouseUp", gripUp)
  g:SetScript("OnHide", gripUp)
  K.tip(g, function(tt) tt:SetText("Drag to resize the window", 1, 1, 1) end)
  return g
end

-- ---------------------------------------------------------------- dialogs over the window
-- A page that shows a dialog (the sign-up panel, the link page popup) calls UI.dialog(onClose) while drawing it. While a
-- dialog is open the window's name leaves UISpecialFrames and a stand-in frame takes its place, so Esc
-- (CloseSpecialWindows) closes only the dialog; the next Esc closes the window. onClose runs when Esc (or the window
-- closing) ends the dialog; a page that closes its dialog itself just stops drawing it.
local dlg, dlgClose, dlgWanted, dlgOwner
-- Puts `add` where `remove` was (in place: Esc runs this while it walks the list, so nothing is inserted or moved then).
local function escSwap(add, remove)
  local list = UISpecialFrames
  if not list then return end
  local hasAdd, at = false, nil
  for i, n in ipairs(list) do
    if n == add then hasAdd = true end
    if n == remove and not at then at = i end
  end
  if at and not hasAdd then list[at] = add
  elseif at then table.remove(list, at)
  elseif not hasAdd then list[#list + 1] = add end
end
local function ensureDialog()
  if not dlg then
    dlg = CreateFrame("Frame", ADDON .. "Dialog", UIParent)
    dlg:SetSize(1, 1)
    dlg:SetPoint("CENTER")
    dlg:Hide()
    dlg:SetScript("OnHide", function()
      if win then escSwap(win:GetName(), dlg:GetName()) end
      local f = dlgClose
      dlgClose, dlgOwner = nil, nil
      if f then f() end
    end)
  end
  return dlg
end
function UI.dialog(onClose)
  dlgWanted = true
  if dlgOwner == "confirm" and dlg and dlg:IsShown() then
    local prev = dlgClose
    dlgClose, dlgOwner = nil, nil
    if prev then prev() end
  end
  ensureDialog()
  dlgOwner = "page"
  dlgClose = onClose
  if not dlg:IsShown() then
    escSwap(dlg:GetName(), win and win:GetName())
    dlg:Show()
  end
end
function UI.claimDialog(owner, onClose)
  if dlgOwner == "page" and dlg and dlg:IsShown() then
    local prev = dlgClose
    dlgClose, dlgOwner = nil, nil
    dlg:Hide()
    if prev then prev() end
  end
  ensureDialog()
  dlgOwner = owner
  dlgClose = onClose
  if not dlg:IsShown() then
    escSwap(dlg:GetName(), win and win:GetName())
    dlg:Show()
  end
end
function UI.releaseDialog(owner)
  if dlg and dlg:IsShown() and (not owner or dlgOwner == owner) then
    dlgClose, dlgOwner = nil, nil
    dlg:Hide()
  end
end
local function dialogDone()
  if dlg and dlg:IsShown() and dlgOwner == "page" then dlgClose, dlgOwner = nil, nil dlg:Hide() end
end
function UI.dialogShown() return dlg ~= nil and dlg:IsShown() end

-- ---------------------------------------------------------------- Sync now
local POPUP = ADDON .. "_SYNC_NOW"
function UI.syncNow()
  if InCombatLockdown and InCombatLockdown() then
    ns.print("Sync now reloads the UI, which can't happen in combat. Try again after the fight.")
    return false
  end
  if not UI.showConfirm then return false end
  return UI.showConfirm({
    id = POPUP,
    text = "Sync now reloads your UI. The uploader then sends what is waiting, and new site data loads.",
    button1 = "Reload",
    button2 = CANCEL or "Cancel",
    secureReload = true,
  })
end
UI.SYNC_POPUP = POPUP

-- ---------------------------------------------------------------- build
local function frame(parent, level)
  local f = CreateFrame("Frame", nil, parent)
  if level then f:SetFrameLevel(level) end
  return f
end
local function build()
  if win then return win end
  win = CreateFrame("Frame", ADDON .. "Window", UIParent)
  win:SetFrameStrata("HIGH")
  win:SetToplevel(true)
  win:EnableMouse(true)
  win:SetMovable(true)
  win:SetClampedToScreen(true)
  win:SetSize(W_DEFAULT, H_DEFAULT)
  win:Hide()
  local L = win:GetFrameLevel()
  win.chrome = K.canvas(win)
  win.side = frame(win, L + 2)
  win.sideC = K.canvas(win.side)
  win.head = frame(win, L + 2)
  win.head:EnableMouse(true)
  win.head:RegisterForDrag("LeftButton")
  win.head:SetScript("OnDragStart", function() win:StartMoving() end)
  win.head:SetScript("OnDragStop", function() win:StopMovingOrSizing() savePos() end)
  win.headC = K.canvas(win.head)
  -- The body is a scroll frame so a page taller than the pane (the Link tab's linked view, for example) scrolls
  -- inside the window instead of changing the window's size. Pages that already scroll by rows (page.wheel) keep doing
  -- that; their content fits the pane, so this scroll range stays 0.
  win.body = CreateFrame("ScrollFrame", nil, win)
  win.body:SetFrameLevel(L + 4)
  win.bodyChild = frame(win.body, L + 5)
  win.body:SetScrollChild(win.bodyChild)
  win.bodyC = K.canvas(win.bodyChild)
  win.bodyBar = frame(win, L + 6)
  win.bodyBarC = K.canvas(win.bodyBar)
  win.body:EnableMouseWheel(true)
  win.body:SetScript("OnMouseWheel", function(_, d)
    local p = UI.pages[UI.current]
    local st = UI.state(p and p.id or UI.current)
    if p and p.wheel then
      local r = p.wheel(st, d)
      if r ~= false then UI.redraw() return end
    end
    local max = win.body:GetVerticalScrollRange() or 0
    if max <= 0 then return end
    local v = (win.body:GetVerticalScroll() or 0) - d * 36
    if v < 0 then v = 0 elseif v > max then v = max end
    if v == (st.bodyScroll or 0) then return end
    st.bodyScroll = v
    UI.redraw()
  end)
  win.over = frame(win, L + 40)
  win.overC = K.canvas(win.over)
  win.foot = frame(win, L + 2)
  win.footC = K.canvas(win.foot)
  win.edge = frame(win, L + 60)
  win.edgeC = K.canvas(win.edge)
  win.grip = buildGrip(L + 70)
  win:SetScript("OnHide", function()
    K.closeMenu()
    if GameTooltip then GameTooltip:Hide() end
    gripUp(win.grip)
    if dlg and dlg:IsShown() then dlg:Hide() end -- the dialog ends with the window
  end)
  win:SetScript("OnShow", function() UI.redraw() end)
  if not (dlg and dlg:IsShown()) then escSwap(win:GetName(), dlg and dlg:GetName()) end
  UI.win = win
  UI.canvas = { side = win.sideC, head = win.headC, body = win.bodyC, over = win.overC, foot = win.footC }
  UI.applyScale()
  return win
end
UI.build = build

-- ---------------------------------------------------------------- drawing
local function badgeFor(id)
  local p = UI.pages[id]
  if p and p.badge then
    local ok, tone, text = pcall(p.badge)
    if ok then return tone, text end
    UI.errors[#UI.errors + 1] = "badge " .. id .. ": " .. tostring(tone)
  end
end

local function drawSide(H)
  local c = win.sideC
  win.side:ClearAllPoints()
  win.side:SetPoint("TOPLEFT", win, "TOPLEFT", 0, 0)
  win.side:SetSize(SIDE_W, H)
  c:begin()
  c:rect("bg", 0, 0, SIDE_W, H, "bg2", 1, "BACKGROUND", -8)
  c:vline("edge", SIDE_W - 1, 0, H, "line")
  c:icon("logo", 16, 15, 32, K.brandIcon(), { noBorder = true })
  c:text("brand", (ns.title or ADDON):upper(), 58, 15, { size = 15, color = "gold", w = SIDE_W - 58 - 8 })
  if ns.testRaids and ns.testRaids.enabled() then
    c:text("version", "TEST BUILD · " .. tostring(ns.version or ""), 58, 36, { size = 11, color = "warn", w = SIDE_W - 58 - 8 })
  else
    c:text("version", "Guild addon " .. tostring(ns.version or ""), 58, 36, { size = 11, color = "ink3" })
  end
  c:hline("brandLine", 0, 63, SIDE_W)
  local y = 72
  local n = 0
  for _, item in ipairs(UI.ORDER) do
    if type(item) == "table" then
      y = y + 12
      c:text("sh" .. item.head, item.head:upper(), 16, y, { size = 10.5, color = "gold2" })
      y = y + 19
    else
      n = n + 1
      local p = UI.pages[item]
      if p then
        local on = UI.current == item
        local key = "nav" .. n
        if on then
          c:rect(key .. "On", 0, y, SIDE_W - 1, 30, "bg3", 1, "BACKGROUND", -6)
          c:rect(key .. "Bar", 0, y + 6, 2, 18, "redHi", 1, "BORDER", 4)
        end
        c:icon(key .. "Icon", 16, y + 7, 16, K.NAV_ICON[item], { noBorder = true, desat = not on, vertex = on and "ffffff" or "ink2" })
        c:text(key .. "Label", p.label, 42, y, { size = 13, color = on and "gold" or "ink2", mid = 30 })
        local tone, text = badgeFor(item)
        if tone == "dot" then c:dot(key .. "Dot", SIDE_W - 13, y, text, { mid = 30, right = true })
        elseif tone and text then c:tag(key .. "Tag", SIDE_W - 13, y, tone, tostring(text), { mid = 30, right = true }) end
        local id = item
        local h = c:hit(key, 0, y, SIDE_W - 1, 30, function() UI.show(id) end)
        h.page = id
        y = y + 30
      end
    end
  end
  -- Footer: sync summary (Sync page's foot line).
  local fy = H - 56
  c:hline("footLine", 0, fy, SIDE_W)
  local s = UI.syncSummary and UI.syncSummary() or { tone = "off", bold = "No site data yet", rest = "", line2 = "" }
  -- The block (dot + "Synced 1:31 AM", then "Uploader on this PC") is centred both ways in the footer; a line too wide
  -- for the sidebar wraps inside it instead (still centred).
  local avail, FOOT_SIDE = SIDE_W - 2 * FOOT_PAD, H - fy
  local l1 = c:text("foot1", K.paint("ink2", s.bold) .. (s.rest ~= "" and (" " .. s.rest) or ""), 0, 0, { size = 11.5, color = "ink3" })
  local l2 = c:text("foot2", s.line2 or "", 0, 0, { size = 11.5, color = "ink3" })
  local w1, w2 = math.ceil(l1:GetStringWidth()), math.ceil(l2:GetStringWidth())
  local wrap1, wrap2 = w1 + 13 > avail, w2 > avail
  l1 = c:text("foot1", l1:GetText(), 0, 0, { size = 11.5, color = "ink3", w = wrap1 and (avail - 13) or nil, wrap = wrap1 })
  l2 = c:text("foot2", l2:GetText(), 0, 0, { size = 11.5, color = "ink3", w = wrap2 and avail or nil, wrap = wrap2, justify = "CENTER" })
  local h1 = math.max(12, math.ceil(l1:GetStringHeight()))
  local h2 = (s.line2 or "") ~= "" and math.max(12, math.ceil(l2:GetStringHeight())) or 0
  local bh = h1 + (h2 > 0 and (FOOT_GAP + h2) or 0)
  local top = fy + math.max(4, math.floor((FOOT_SIDE - bh) / 2 + .5))
  local x1 = wrap1 and FOOT_PAD or math.floor((SIDE_W - (13 + w1)) / 2 + .5)
  c:dot("footDot", x1, top + math.floor((12 - 7) / 2 + .5), s.tone)
  l1:ClearAllPoints()
  l1:SetPoint("TOPLEFT", win.side, "TOPLEFT", x1 + 13, -top)
  l2:ClearAllPoints()
  l2:SetPoint("TOP", win.side, "TOPLEFT", SIDE_W / 2, -(top + h1 + FOOT_GAP))
  c:finish()
end

local function drawHead(p, st, W)
  local c = win.headC
  local hw = W - SIDE_W
  local tabs = p.tabs and p.tabs(st) or nil
  local headH = tabs and 110 or 63
  win.head:ClearAllPoints()
  win.head:SetPoint("TOPLEFT", win, "TOPLEFT", SIDE_W, 0)
  win.head:SetSize(hw, headH)
  c:begin()
  local title, sub = p.head(st)
  c:text("title", title or p.label, 24, 18, { size = 22, color = "ink", w = hw - 24 - 260 })
  if sub and sub ~= "" then c:text("sub", sub, 24, 46, { size = 12.5, color = "ink3", w = hw - 24 - 200 }) end
  if p.right then p.right(c, hw - 24 - 34, 37, st) end
  -- close
  c:button("close", hw - 10, 10, "x", { variant = "ghost", w = 24, h = 24, right = true, close = true, onClick = function() UI.hide() end })
  if tabs then
    local TAB_PAD = 11 -- even padding left and right of the label; the underline and the hit area span it
    local tx = 24 - TAB_PAD
    st.tab = st.tab or tabs[1].id
    for i, t in ipairs(tabs) do
      local on = st.tab == t.id
      local fs = c:text("tab" .. i, t.label, tx + TAB_PAD, 83, { size = 13, color = on and "gold" or "ink2" })
      local tw = math.ceil(fs:GetStringWidth())
      if t.n then
        local n = c:text("tab" .. i .. "N", tostring(t.n), tx + TAB_PAD + tw + 4, 85, { size = 11, narrow = true, color = "ink3" })
        tw = tw + 4 + math.ceil(n:GetStringWidth())
      end
      tw = tw + 2 * TAB_PAD
      if on then c:rect("tab" .. i .. "Bar", tx, 107, tw, 2, "gold", 1, "BORDER", 2) end
      local id = t.id
      local h = c:hit("tab" .. i .. "Hit", tx, 75, tw, 34, function()
        st.tab, st.bodyScroll = id, 0
        if p.onTab then p.onTab(st, id) end
        UI.redraw()
      end)
      h.tab = id
      tx = tx + tw + 4
    end
    c:hline("tabLine", 0, 109, hw)
  end
  c:finish()
  return headH
end

local function drawFoot(p, st, W)
  local c = win.footC
  local fw = W - SIDE_W
  win.foot:ClearAllPoints()
  win.foot:SetPoint("BOTTOMLEFT", win, "BOTTOMLEFT", SIDE_W, 0)
  win.foot:SetSize(fw, FOOT_H)
  c:begin()
  c:rect("bg", 0, 0, fw, FOOT_H, "foot", 1, "BACKGROUND", -8)
  c:hline("line", 0, 0, fw)
  local f = p.foot and p.foot(st) or nil
  local combat = InCombatLockdown and InCombatLockdown() or false
  if not f then
    f = { text = (ns.cmd or "/" .. ADDON:lower()) .. " to open · drag the title to move", buttons = {
      { "Sync now (reloads UI)", "ghost", function() UI.syncNow() end, combat, "sync" },
    } }
  end
  local x = fw - 14
  for i = #f.buttons, 1, -1 do
    local b = f.buttons[i]
    local key = b[5] or ("b" .. i)
    local btn, w = c:button(key, x, 0, b[1], { variant = b[2], sm = true, onClick = b[3], disabled = b[4], right = true, mid = FOOT_H })
    x = x - w - 10
  end
  local footText = f.text or ""
  if ns.testRaids and ns.testRaids.enabled() then
    footText = K.paint("warn", "TEST BUILD") .. (footText ~= "" and (" · " .. footText) or "")
  end
  c:text("text", footText, 24, 0, { size = 11.5, color = "ink3", mid = FOOT_H, w = math.max(40, x - 24 - 6), wrap = true })
  c:finish()
end

local function drawChrome(W, H)
  local c = win.chrome
  c:begin()
  c:rect("bg", 0, 0, W, H, "bg", 1, "BACKGROUND", -8)
  c:finish()
  local e = win.edgeC
  win.edge:ClearAllPoints()
  win.edge:SetAllPoints(win)
  e:begin()
  e:box("outer", -1, -1, W + 2, H + 2, nil, "black", { layer = "OVERLAY", sub = 0 })
  e:box("frame", 0, 0, W, H, nil, "edge", { layer = "OVERLAY", sub = 1 })
  e:box("inner", 1, 1, W - 2, H - 2, nil, "edge2", { layer = "OVERLAY", sub = 2 })
  e:finish()
end

local drawing, again = false, false
function UI.redraw()
  if not win or not win:IsShown() then return end
  if drawing then again = true return end
  drawing = true
  local ok, err
  for _ = 1, 3 do
    again = false
    ok, err = pcall(UI.draw)
    if not ok then UI.errors[#UI.errors + 1] = "draw: " .. tostring(err) end
    if not again then break end
  end
  drawing = false
end
function UI.draw()
  local p = UI.pages[UI.current] or UI.pages.home
  local st = UI.state(p.id)
  -- One size on every page and tab. The grip still scales the window (windowScale); pages do not pick a size.
  local W, H = W_DEFAULT, H_DEFAULT
  win:SetSize(W, H)
  drawChrome(W, H)
  drawSide(H)
  local headH = drawHead(p, st, W)
  drawFoot(p, st, W)
  -- body: content box inside the padding (16 24), overlay over the padding box
  local bw, bh = W - SIDE_W - 48, H - headH - FOOT_H - 32
  win.body:ClearAllPoints()
  win.body:SetPoint("TOPLEFT", win, "TOPLEFT", SIDE_W + 24, -(headH + 16))
  win.body:SetSize(bw, bh)
  win.over:ClearAllPoints()
  win.over:SetPoint("TOPLEFT", win, "TOPLEFT", SIDE_W, -headH)
  win.over:SetSize(W - SIDE_W, H - headH - FOOT_H)
  win.over:EnableMouse(false)
  local c, o = win.bodyC, win.overC
  c:begin()
  o:begin()
  K.closeMenu()
  dlgWanted = false
  for _, f in pairs(UI.sidePanels or {}) do f:Hide() end -- a page shows its own side panel again while it draws
  -- A page that errors must not take the window with it: the chrome, sidebar and footer are already drawn, the page's
  -- own widgets are finished below, and the pane says what happened. (The error is kept in /bfr errors.)
  local rok, rerr = pcall(p.render, c, st, bw, bh, o, W - SIDE_W, H - headH - FOOT_H)
  if not rok then
    UI.errors[#UI.errors + 1] = "render " .. tostring(p.id) .. ": " .. tostring(rerr)
    c:banner("renderErr", 0, 0, bw, "bad", "This page couldn't be drawn.", "Switch tabs and come back, or /reload. The details are saved for the addon's authors.")
  end
  if not dlgWanted then dialogDone() end
  c:finish()
  o:finish()
  win.over:EnableMouse(o:has("veil"))
  -- Scroll the body when the page drew more than the pane; otherwise the child is the pane's size and the range is 0.
  win.bodyChild:SetWidth(bw)
  local ch = math.max(bh, (c:contentHeight() or 0) + 2)
  win.bodyChild:SetHeight(ch)
  local range = math.max(0, ch - bh)
  if range <= 0 then st.bodyScroll = 0 end
  st.bodyScroll = math.max(0, math.min(st.bodyScroll or 0, range))
  win.body:SetVerticalScroll(st.bodyScroll)
  -- A thin bar on the right of the pane, not on the scrolling child, so it stays put.
  win.bodyBar:ClearAllPoints()
  win.bodyBar:SetPoint("TOPLEFT", win.body, "TOPRIGHT", 2, 0)
  win.bodyBar:SetSize(3, bh)
  local b = win.bodyBarC
  b:begin()
  if range > 0 then
    b:rect("track", 0, 0, 3, bh, "line", 1, "BACKGROUND", 1)
    local th = math.max(18, math.floor(bh * bh / ch))
    b:rect("thumb", 0, math.floor((bh - th) * (st.bodyScroll / range)), 3, th, "gold2", 1, "BORDER", 1)
  end
  b:finish()
end

-- ---------------------------------------------------------------- open / close
function UI.show(id, patch)
  local alias = id and UI.ALIAS[id]
  if alias then
    if patch then
      local st = UI.state(id)
      for k, v in pairs(patch) do st[k] = v end
    end
    local st = UI.state(alias.page)
    if st.tab ~= alias.tab then st.tab, st.bodyScroll = alias.tab, 0 end
    return UI.show(alias.page)
  end
  build()
  if id and UI.pages[id] and id ~= UI.current then
    UI.current = id
    UI.state(id).bodyScroll = 0
  elseif id and UI.pages[id] then
    UI.current = id
  end
  if patch then
    local st = UI.state(UI.current)
    for k, v in pairs(patch) do st[k] = v end
  end
  if win:IsShown() then UI.redraw() else win:Show() end
  return win
end
function UI.hide() if win then win:Hide() end end
function UI.toggle(id) if win and win:IsShown() and (not id or id == UI.current) then UI.hide() else UI.show(id) end end
function UI.shown() return win ~= nil and win:IsShown() end

-- ---------------------------------------------------------------- slash, events
if ns.commands then
  -- `<cmd> show` (and, once Core routes it, `<cmd>` alone) opens the window.
  ns.commands.show = function(arg)
    local id = arg and arg:lower() or ""
    UI.show((UI.pages[id] or UI.ALIAS[id]) and id or nil)
  end
end
if ns.on then
  ns.on("PLAYER_LOGIN", function() K.hook() end)
  ns.on("UI_SCALE_CHANGED", function() UI.applyScale() end)
  ns.on("DISPLAY_SIZE_CHANGED", function() UI.applyScale() end)
  ns.on("PLAYER_REGEN_DISABLED", function() UI.redraw() end)
  ns.on("PLAYER_REGEN_ENABLED", function() UI.redraw() end)
end
