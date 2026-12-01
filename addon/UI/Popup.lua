-- Master-loot popup (mockup frame e): docked to the right of the default loot window while I am the master looter, with
-- Roll / Give / Bank / DE per item; and the one-line raider toast for loot received while the tracker records (Q9).
-- Neither takes keyboard focus.
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local W = 396
local pop, toast
local picks, rolling = {}, {}

local function scale(f) f:SetScale(UI.baseScale() * UI.userScale()) end

-- popupState() gives the next item (slot, k, item, name, quality, icon, candidates, rolls); a model may also give items[].
local function items(ps)
  if not ps then return {} end
  if type(ps.items) == "table" then return ps.items end
  return { ps }
end

local function build()
  if pop then return pop end
  pop = CreateFrame("Frame", ADDON .. "LootPopup", UIParent)
  pop:SetFrameStrata("DIALOG")
  pop:EnableMouse(true)
  pop:SetSize(W, 100)
  pop:Hide()
  pop.c = K.canvas(pop)
  pop.edge = CreateFrame("Frame", nil, pop)
  pop.edge:SetAllPoints(pop)
  pop.edge:SetFrameLevel(pop:GetFrameLevel() + 30)
  pop.ec = K.canvas(pop.edge)
  UI.popup = pop
  return pop
end

local function dock()
  pop:ClearAllPoints()
  local lf = _G.LootFrame
  if lf and lf.IsShown and lf:IsShown() then
    pop:SetPoint("TOPLEFT", lf, "TOPRIGHT", 16, 0)
  else
    pop:SetPoint("LEFT", UIParent, "CENTER", -224, 140)
  end
end

local function winnerFor(it)
  if picks[it.slot] then return picks[it.slot], "pick" end
  local top = it.rolls and it.rolls[1]
  if top and top.name then return top.name, "won", top end
end

function UI.drawPopup()
  if not pop or not pop:IsShown() then return end
  local ps = api("loot", "popupState")
  if not ps then pop:Hide() return end
  scale(pop)
  local c = pop.c
  c:begin()
  local list = items(ps)
  local boss = ps.boss
  if not boss then
    local r = api("loot", "row", list[1] and list[1].k)
    boss = r and r.boss
  end
  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:text("title", (boss or "Loot") .. " · " .. K.plural(#list, "item"), 38, 10, { size = 13, color = "gold", mid = 20 })
  c:button("close", W - 12, 9, "x", { variant = "ghost", w = 22, h = 22, right = true, onClick = function() pop:Hide() end })
  c:text("ml", "Master loot", W - 12 - 22 - 10, 10, { size = 11.5, narrow = true, color = "ink3", right = true, mid = 20 })
  c:hline("titleLine", 0, 40, W)
  local y = 41
  for i, it in ipairs(list) do
    local key = "i" .. i
    local slot = it.slot
    c:icon(key .. "Ic", 12, y + 8, 22, it.icon or K.TEX.question)
    c:text(key .. "N", "[" .. (it.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(it.quality), mid = 22, w = W - 42 - 160 })
    local name, kind, top = winnerFor(it)
    local h = 38
    local rollEnd = rolling[slot]
    local now = GetTime and GetTime() or 0
    if rollEnd and rollEnd > now and not picks[slot] then
      local left = math.ceil(rollEnd - now)
      c:chip(key .. "Rolling", W - 12, y + 9, "warn", ("Rolling · 0:%02d"):format(left), { right = true })
      local leader = top and (" · leader " .. top.name .. " " .. tostring(top.roll)) or ""
      c:text(key .. "Sub", ("Announced in raid · %s so far%s"):format(K.plural(#(it.rolls or {}), "roll"), leader), 12, y + 34, { size = 12, narrow = true, color = "ink3" })
      h = 56
    elseif name then
      local winner = name
      c:button(key .. "Give", W - 12, y + 8, "Give", { variant = kind == "won" and "pri" or "default", sm = true, right = true,
        onClick = function() api("loot", "give", slot, winner) picks[slot] = nil end })
      if kind == "won" then
        local _, cl = api("loot", "member", name)
        local lbl = c:text(key .. "WL", "Winner:", 12, y + 34, { size = 12, narrow = true, color = "ink3" })
        local lx = 12 + math.ceil(lbl:GetStringWidth()) + 5
        c:classIcon(key .. "WI", lx, y + 33, 14, cl)
        local nm = c:text(key .. "WN", name, lx + 18, y + 34, { size = 12, narrow = true, color = K.classHex(cl) })
        local tx = lx + 18 + math.ceil(nm:GetStringWidth())
        local rest = c:text(key .. "WR", (" · %s roll %s · "):format(top.kind or "MS", K.paint("gold", tostring(top.roll))), tx, y + 34, { size = 12, narrow = true, color = "ink3" })
        local cx = tx + math.ceil(rest:GetStringWidth())
        local ch = c:button(key .. "Change", cx, y + 33, "change", { variant = "plain", size = 12, narrow = true, h = 16, onClick = function(self)
          UI.pickCandidate(self, it)
        end })
        h = 58
      else
        local _, cl = api("loot", "member", name)
        c:dropdown(key .. "Pick", 12, y + 38, W - 24, 24, { class = cl, text = name, color = K.classHex(cl), extra = "Council pick", size = 12,
          onClick = function(self) UI.pickCandidate(self, it) end })
        h = 70
      end
    else
      local _, w1 = c:button(key .. "DE", W - 12, y + 8, "DE", { variant = "ghost", sm = true, right = true, onClick = function() api("loot", "markMethod", slot, "DE") end })
      local _, w2 = c:button(key .. "Bank", W - 12 - w1 - 5, y + 8, "Bank", { variant = "ghost", sm = true, right = true, onClick = function() api("loot", "markMethod", slot, "BANK") end })
      c:button(key .. "Roll", W - 12 - w1 - w2 - 10, y + 8, "Roll", { sm = true, right = true, onClick = function()
        api("loot", "announce", slot)
        rolling[slot] = (GetTime and GetTime() or 0) + 15
        if C_Timer then for s = 1, 16 do C_Timer.After(s, function() UI.drawPopup() end) end end
        UI.drawPopup()
      end })
      local pick = c:hit(key .. "PickHit", 12, y + 4, W - 24 - 140, 30, function(self) UI.pickCandidate(self, it) end)
    end
    c:hline(key .. "Line", 0, y + h, W)
    y = y + h + 1
  end
  c:button("tracker", W - 12, y + 8, "Open loot tracker", { variant = "link", right = true, size = 12, onClick = function() UI.show("loot") end })
  y = y + 36
  c:rect("bg", 0, 0, W, y, "bg", 1, "BACKGROUND", -8)
  c:finish()
  pop:SetHeight(y)
  local e = pop.ec
  e:begin()
  e:box("frame", 0, 0, W, y, nil, "edge", { layer = "OVERLAY" })
  e:box("outer", -1, -1, W + 2, y + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
  e:finish()
end

function UI.pickCandidate(owner, it)
  local menuItems = {}
  for _, cnd in ipairs(it.candidates or {}) do menuItems[#menuItems + 1] = { text = cnd.name, value = cnd.name, on = picks[it.slot] == cnd.name } end
  if #menuItems == 0 then menuItems[1] = { text = "No loot candidates", disabled = true } end
  K.openMenu(owner, menuItems, function(v) picks[it.slot] = v UI.drawPopup() end, { w = 200 })
end

function UI.showPopup()
  if not api("loot", "popupState") then if pop then pop:Hide() end return end
  build()
  dock()
  pop:Show()
  UI.drawPopup()
end

-- ---------------------------------------------------------------- raider toast
local function buildToast()
  if toast then return toast end
  toast = CreateFrame("Frame", ADDON .. "LootToast", UIParent)
  toast:SetFrameStrata("DIALOG")
  toast:SetSize(360, 36)
  toast:Hide()
  toast.c = K.canvas(toast)
  UI.toast = toast
  return toast
end
local toastSeq = 0
function UI.showToast(text, r)
  if api("loot", "toastEnabled") == false then return end
  buildToast()
  scale(toast)
  toast:ClearAllPoints()
  toast:SetPoint("TOP", UIParent, "TOP", 0, -120)
  local c = toast.c
  c:begin()
  c:icon("logo", 12, 9, 18, K.brandIcon(), { noBorder = true })
  local x = 38
  local W = 360 -- the mockup's width; wider when the line needs it (one line, never cut)
  if type(r) == "table" and (r.wname or r.winner) then
    local lbl = c:text("lbl", "Recorded:", x, 0, { size = 12.5, mid = 36 })
    x = x + math.ceil(lbl:GetStringWidth()) + 6
    local _, cl = api("loot", "member", r.wname)
    cl = cl or K.charClass(r.winner)
    c:classIcon("ci", x, 0, 16, cl, { mid = 36 })
    local nm = c:text("who", r.wname or K.charName(r.winner) or "?", x + 20, 0, { size = 12.5, color = K.classHex(cl), mid = 36 })
    x = x + 20 + math.ceil(nm:GetStringWidth()) + 6
    local dot = c:text("sep", "·", x, 0, { size = 12.5, color = "ink3", mid = 36 })
    x = x + 10
    c:icon("ii", x, 0, 18, r.icon or K.TEX.question, { mid = 36 })
    local item = c:text("item", "[" .. (r.name or "?") .. "]", x + 23, 0, { size = 12.5, color = K.qualityHex(r.quality), mid = 36 })
    x = x + 23 + math.ceil(item:GetStringWidth())
    local bossW = 0
    if r.boss then
      local boss = c:text("boss", r.boss, 0, 0, { size = 11, narrow = true, color = "ink3", right = true, mid = 36 })
      bossW = math.ceil(boss:GetStringWidth()) + 12
    end
    W = math.max(W, x + bossW + 12)
    if r.boss then c:text("boss", r.boss, W - 12, 0, { size = 11, narrow = true, color = "ink3", right = true, mid = 36 }) end
  else
    local plain = c:text("plain", tostring(text or ""), x, 0, { size = 12.5, mid = 36 })
    W = math.max(W, x + math.ceil(plain:GetStringWidth()) + 12)
  end
  toast:SetWidth(W)
  c:box("frame", 0, 0, W, 36, { .063, .051, .047, .94 }, "edge")
  c:finish()
  toast:SetAlpha(1)
  toast:Show()
  toastSeq = toastSeq + 1
  local mine = toastSeq
  if C_Timer then C_Timer.After(4, function() if toastSeq == mine and toast then toast:Hide() end end) end
end

-- ---------------------------------------------------------------- wiring
local hooked = false
local function hook()
  if hooked or not ns.loot then return end
  hooked = true
  if type(ns.loot.onToast) == "table" then table.insert(ns.loot.onToast, function(text, r) UI.showToast(text, r) end) end
  if type(ns.loot.onChange) == "table" then table.insert(ns.loot.onChange, function() if pop and pop:IsShown() then UI.drawPopup() end end) end
end
UI.hookPopup = hook
if ns.on then
  ns.on("PLAYER_LOGIN", hook)
  ns.on("LOOT_OPENED", function() hook() picks, rolling = {}, {} UI.showPopup() end)
  ns.on("LOOT_CLOSED", function() if pop then pop:Hide() end K.closeMenu() end)
end
