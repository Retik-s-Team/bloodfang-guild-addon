-- Master-loot popup (mockups addon-loot-v1 e, e2, e-pass, e-pass-done, e-pass-override): docked to the right of the default
-- loot window, only for the master looter while the loot method is Master loot (never in group loot). One item at a time
-- with who is in line for it (MasterLoot.lua), the rank roll, MS / OS, Bank and Disenchant; the other items that still
-- need a decision below. The raider's roll prompt (e-raider, d2-raider, d2-raider-min): a countdown, Roll / Pass or
-- MS / OS / Pass, minimizable, never closable; and the one-line raider toast for loot received while the tracker
-- records (Q9). None of them takes keyboard focus except the reason box.
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local W = 500          -- the mockup popup's width
local BW = 540         -- the in-bag decision & ready-to-trade dialog's width
local RW = 460         -- the raider dialog's width
local pop, bagPop, rp, cfPop, toast
local sel              -- row k shown in the popup (nil: the first item that needs a decision)
local ovr              -- the "Start the MS / OS roll anyway?" dialog: { k, reason }
local chg              -- change-decided-item view: { k, destKind, destName, destClass, destRollKind, note, err }
local bagSel, bagTab, bagOvr -- in-bag dialog state: selected entry id, active tab ("decide"|"trade"), override modal
local msosErr          -- { k = rowKey, text = "..." } inline reason when Start MS / OS roll cannot proceed
local manualEmptyDecide = false
local bagPopHadItems = false
local bagDockedToTrade = false
local bagSavedPoint = nil
local tradeFrameHooked = false
local rpMoved = false
local cfMoved = false
local lootPopWasOpen = false
local pendingAutoOpenAfterClose = nil
local lastBagDecidedSeq = 0
local lastBagRecoverSeq = 0
local ticker

local function scale(f) f:SetScale(UI.baseScale() * UI.userScale()) end
local function clock() return GetTime and GetTime() or 0 end
local function left(endsAt) return math.max(0, math.ceil((endsAt or 0) - clock())) end
local function mmss(sec) sec = math.max(0, math.ceil(sec or 0)) return ("%d:%02d"):format(math.floor(sec / 60), sec % 60) end
local function nkey(n)
  if ns.nameKey then return ns.nameKey(n) end
  if type(n) ~= "string" then return nil end
  local first = n:match("^%s*([^%-%s]+)")
  return first and first:lower() or nil
end
local function fkey(n)
  if ns.fullNameKey then return ns.fullNameKey(n) end
  if type(n) ~= "string" then return nil end
  local s = n:gsub("^%s+", ""):gsub("%s+$", "")
  s = s:match("^([^%-]+)") or s
  s = s:gsub("%s+$", "")
  return s ~= "" and s:lower() or nil
end
local function sameName(a, b)
  local fa, fb = fkey(a), fkey(b)
  if not fa or not fb then return false end
  if fa == fb then return true end
  if fa:find("%s") and fb:find("%s") then return false end
  local na, nb = nkey(a), nkey(b)
  return na ~= nil and na == nb
end
local function pKey(p, n)
  local fk = fkey(n)
  if fk and ((p.answers and p.answers[fk] ~= nil) or (p.rolls and p.rolls[fk] ~= nil) or (p.set and p.set[fk] ~= nil)) then
    return fk
  end
  return nkey(n) or fk or ""
end
UI.mmss = mmss

-- popupState() gives the items still in the loot window (slot, k, item, name, quality, icon, candidates, rolls).
local function items(ps)
  if not ps then return {} end
  if type(ps.items) == "table" then return ps.items end
  return { ps }
end

local function build()
  if pop then return pop end
  pop = CreateFrame("Frame", ADDON .. "LootPopup", UIParent)
  pop:SetFrameStrata("DIALOG")
  pop:SetFrameLevel(10)
  pop:EnableMouse(true)
  pop:SetSize(W, 100)
  pop:Hide()
  pop:SetScript("OnHide", function(self) K.hideTipFor(self) end)
  pop.c = K.canvas(pop)
  pop.dlg = CreateFrame("Frame", nil, pop)
  pop.dlg:SetAllPoints(pop)
  pop.dlg:SetFrameLevel(pop:GetFrameLevel() + 20)
  pop.dc = K.canvas(pop.dlg)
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

-- A timer bar and "0:12 left" (mockup .tline). Returns the height used.
local function timeline(c, key, x, y, w, endsAt, secs)
  local l = left(endsAt)
  local lbl = c:text(key .. "L", mmss(l) .. " left", x + w, y, { size = 14, color = "gold", right = true, mid = 18 })
  local bw = w - math.ceil(lbl:GetStringWidth()) - 18
  c:rect(key .. "T", x, y + 7, bw, 5, "muteBg", 1, "BORDER", 0)
  local frac = (secs and secs > 0) and math.min(1, l / secs) or 0
  local fill = c:rect(key .. "F", x, y + 7, math.max(1, math.floor(bw * frac)), 5, l <= 8 and "warn" or "gold", 1, "BORDER", 1)
  if frac <= 0 then fill:Hide() end
  return 18
end
UI.timeline = timeline

-- Class icon and name in a row, then the next one. Returns the x after the last.
local function names(c, key, x, y, list, h, maxX)
  for j, n in ipairs(list) do
    local _, cl = api("loot", "member", n.name or n)
    cl = n.class or cl
    if maxX and x > maxX - 40 then
      c:text(key .. "More", ("+%d"):format(#list - j + 1), x, y, { size = 12.5, color = "ink3", mid = h })
      break
    end
    c:classIcon(key .. j .. "I", x, y, 16, cl, { mid = h })
    local fs = c:text(key .. j .. "N", n.name or n, x + 20, y, { size = 13, color = K.classHex(cl), mid = h })
    x = x + 20 + math.ceil(fs:GetStringWidth()) + 12
  end
  return x
end

local SKIP = { absent = "is not in the raid", ["not-in-guild"] = "is not in the guild", ["no-priority"] = "has no wishlist priority",
  received = "already received it", struck = "struck it through" }
local function skippedText(line)
  local parts = {}
  for _, x in ipairs((line and line.skipped) or {}) do
    if SKIP[x.why] then parts[#parts + 1] = ("%s%s %s"):format(x.name, x.rank and (" (rank " .. x.rank .. ")") or "", SKIP[x.why]) end
  end
  if #parts == 0 then return nil end
  return "Left out: " .. table.concat(parts, ". ") .. "."
end

local function bindText(st)
  if st.bindLabel then return st.bindLabel end
  if st.boe == true then return "Binds when equipped" elseif st.boe == false then return "Binds when picked up" end
  return "Binding unknown"
end
local function queueTag(st)
  if st.council then return "Council item" end
  local top = st.top
  if top then return ("Rank %d · %s"):format(top.rank, K.plural(#top.raiders, "raider")) end
  return "Not on any list" .. (st.boe and " · BoE" or "")
end
local function decidedSummary(r)
  if not r then return "Decided" end
  local who = r.wname or (r.winner and K.charName(r.winner))
  local cl
  if who then _, cl = api("loot", "member", who) end
  cl = cl or (r.winner and K.charClass(r.winner))
  local painted = who and K.paint(K.classHex(cl), who) or nil
  local d = r.decision
  if d == "bank" or (not d and r.method == "BANK") then
    return painted and (painted .. " · Bank") or "Bank"
  elseif d == "disenchant" or (not d and r.method == "DE") then
    return painted and (painted .. " · Disenchant") or "Disenchant"
  end
  local detail
  if r.overFrom or d == "override" then
    detail = "Override"
  elseif d == "ms-roll" then
    detail = r.roll and ("MS " .. r.roll) or "MS"
  elseif d == "os-roll" then
    detail = r.roll and ("OS " .. r.roll) or "OS"
  elseif d == "rank-roll" then
    if r.roll and (r.tied or 0) > 1 then
      detail = ("Rank %d · Roll %d"):format(r.rank or 0, r.roll)
    else
      detail = ("Rank %d · only one"):format(r.rank or 0)
    end
  elseif d == "council" then
    detail = "Council"
  elseif r.method == "MS" or r.method == "OS" then
    local roll = r.roll
    if not roll then
      for _, x in ipairs(r.rolls or {}) do
        if (r.winner and x.guid == r.winner) or (who and x.name == who) then roll = x.roll end
      end
    end
    detail = roll and (r.method .. " " .. roll) or r.method
  elseif r.method == "COUNCIL" then
    detail = "Council"
  elseif r.method then
    detail = r.method
  end
  if painted and detail then return painted .. " · " .. detail end
  return painted or detail or "Decided"
end
local PASS = { pass = { "mute", "Passed", true }, timeout = { "mute", "Passed (time ran out)", true } }

local function wrapText(c, key, str, x, y, w, o)
  o = o or {}
  local fs = c:text(key, str, x, y, { size = o.size or 12, narrow = o.narrow ~= false, color = o.color or "ink3", w = w, wrap = true, spacing = 2 })
  return math.ceil(fs:GetHeight())
end

local function addonLabel()
  local t = ns.title or ADDON
  if type(t) ~= "string" or t == "" then return "the addon" end
  if t:lower():find("addon", 1, true) then return "the " .. t end
  return "the " .. t .. " addon"
end

local EQUIP_LABEL = {
  INVTYPE_HEAD = "Head", INVTYPE_NECK = "Neck", INVTYPE_SHOULDER = "Shoulder", INVTYPE_BODY = "Shirt",
  INVTYPE_CHEST = "Chest", INVTYPE_ROBE = "Chest", INVTYPE_WAIST = "Waist", INVTYPE_LEGS = "Legs",
  INVTYPE_FEET = "Feet", INVTYPE_WRIST = "Wrist", INVTYPE_HAND = "Hands", INVTYPE_FINGER = "Finger",
  INVTYPE_TRINKET = "Trinket", INVTYPE_CLOAK = "Back", INVTYPE_WEAPON = "One-Hand", INVTYPE_SHIELD = "Off Hand",
  INVTYPE_2HWEAPON = "Two-Hand", INVTYPE_WEAPONMAINHAND = "Main Hand", INVTYPE_WEAPONOFFHAND = "Off Hand",
  INVTYPE_HOLDABLE = "Held In Off-hand", INVTYPE_RANGED = "Ranged", INVTYPE_RANGEDRIGHT = "Ranged",
  INVTYPE_THROWN = "Thrown", INVTYPE_RELIC = "Relic",
}
local SUBTYPE_SINGULAR = {
  Staves = "Staff", Swords = "Sword", Axes = "Axe", Maces = "Mace", Daggers = "Dagger", Polearms = "Polearm",
  Bows = "Bow", Crossbows = "Crossbow", Guns = "Gun", Wands = "Wand", Shields = "Shield",
}
local function itemSubtitle(item, link)
  local parts = {}
  if ns.getItemInfo then
    local _, _, _, _, _, itype, isub, _, equipLoc = ns.getItemInfo(link or item)
    if (not equipLoc or equipLoc == "") and item then
      _, _, _, _, _, itype, isub, _, equipLoc = ns.getItemInfo(item)
    end
    local slot = equipLoc and equipLoc ~= "" and (_G[equipLoc] or EQUIP_LABEL[equipLoc]) or nil
    if slot and slot ~= "" then parts[#parts + 1] = slot end
    if type(isub) == "string" and isub ~= "" and isub:lower() ~= "misc" and isub:lower() ~= "miscellaneous" then
      local sub = SUBTYPE_SINGULAR[isub] or isub
      if not slot or sub:lower() ~= slot:lower() then parts[#parts + 1] = sub end
    end
  end
  local bind = api("ml", "bindLabel", item, link)
  if bind and bind ~= "" then parts[#parts + 1] = bind end
  return #parts > 0 and table.concat(parts, " · ") or "Binds when picked up"
end

-- Banner shown above an active item after a pass moved it to the next candidate.
local function drawPassNoticeBanner(c, notice, y, iw, key)
  if not (notice and notice.kind == "passed" and notice.prevWinner) then return y end
  local prev = K.paint(K.classHex(notice.prevClass), notice.prevWinner)
  local bold = prev .. " passed."
  local rest
  if notice.via == "next-roll" and notice.winner then
    local nxt = K.paint(K.classHex(notice.winnerClass), notice.winner)
    rest = ("Moved to %s, the next-highest roller at rank %d."):format(nxt, notice.rank or 0)
  elseif notice.via == "next-rank" and notice.winner then
    local nxt = K.paint(K.classHex(notice.winnerClass), notice.winner)
    rest = ("Moved to %s, the next wishlist rank (%d)."):format(nxt, notice.rank or 0)
  elseif notice.via == "next-rank-roll" or notice.via == "tie-roll" then
    rest = ("Started rank %d roll-off."):format(notice.rank or 0)
  elseif notice.via == "msos" then
    rest = "Everyone listed passed. MS / OS, bank, and disenchant are now open."
  end
  if not rest then return y end
  local _, bh = c:banner(key or "passBan", 12, y + 8, iw, "info", bold, rest)
  return y + bh + 8
end

-- Master looter waiting view when a wishlist award confirmation popup has been sent to the winner.
local function drawConfirmPending(c, st, y, iw, pw, ctx)
  pw = pw or W
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local isBag = ctx and ctx.mode == "bag"
  local cf = st.confirm
  local k = st.k
  local x = 12
  -- Amber pending box (.pending)
  local boxY = y
  local px, piw = x + 10, iw - 20
  local py = boxY + 10
  local waitLabel = K.paint("warn", "Waiting for ") .. K.paint(K.classHex(cf.winnerClass), cf.winner)
  c:text("cfWait", waitLabel, px, py, { size = 14, color = "warn", w = piw - 90 })
  c:text("cfNoLimit", "No time limit", px + piw, py + 2, { size = 12, color = "ink3", right = true })
  py = py + 22
  local desc = isBag and "Popup sent. The item stays in your bags until a decision." or "Popup sent. The item stays on the corpse until a decision."
  py = py + wrapText(c, "cfDesc", desc, px, py, piw, { size = 12, narrow = false, color = "ink2" }) + 10
  local _, w1 = c:button("cfConfirm", px, py, "Confirm for them", {
    variant = "gold", sm = true, onClick = function()
      if api("ml", "confirmAccept", k) and not isBag then api("ml", "give", k) end
      redraw()
      if UI.drawConfirm then UI.drawConfirm() end
    end,
  })
  c:button("cfPass", px + w1 + 8, py, "Pass for them", {
    variant = "ghost", sm = true, onClick = function()
      api("ml", "confirmPass", k)
      redraw()
      if UI.drawConfirm then UI.drawConfirm() end
      UI.drawPrompt()
    end,
  })
  local boxH = (py + 24 + 10) - boxY
  c:box("cfBox", x, boxY, iw, boxH, { .96, .71, .18, .06 }, { .96, .71, .18, .35 }, { sub = -6 })
  y = boxY + boxH + 12

  -- WISHLIST ORDER table
  y = c:sec("cfOrdSec", x, y, iw, "Wishlist order", "Next roller first, then next rank")
  local xs, ws = K.cols(iw, { 66, "fr", 52, 134 }, 8, 8)
  c:hline("cfOrdTop", x, y, iw)
  c:text("cfHd1", "RANK", x + xs[1], y + 1, { size = 10.5, color = "ink3", mid = 24 })
  c:text("cfHd2", "CHARACTER", x + xs[2], y + 1, { size = 10.5, color = "ink3", mid = 24 })
  c:text("cfHd3", "ROLL", x + xs[3], y + 1, { size = 10.5, color = "ink3", mid = 24 })
  c:text("cfHd4", "STATUS", x + iw - 8, y + 1, { size = 10.5, color = "ink3", right = true, mid = 24 })
  c:hline("cfOrdHd", x, y + 25, iw)
  y = y + 26
  local order = st.confirmOrder or {}
  for i, row in ipairs(order) do
    local ry = y + (i - 1) * 32
    local rk = "co" .. i
    if row.current then c:rect(rk .. "Bg", x, ry, iw, 31, "bg3", 1, "BACKGROUND", -5) end
    c:text(rk .. "R", tostring(row.rank or ""), x + xs[1], ry, { size = 13, narrow = true, color = "ink2", mid = 31 })
    c:classIcon(rk .. "CI", x + xs[2], ry, 16, row.class, { mid = 31 })
    c:text(rk .. "N", row.name or "?", x + xs[2] + 21, ry, { size = 12.5, color = K.classHex(row.class), mid = 31, w = math.max(40, ws[2] - 21) })
    c:text(rk .. "Roll", row.roll and tostring(row.roll) or "—", x + xs[3], ry, { size = 13, narrow = true, color = "ink2", mid = 31 })
    c:text(rk .. "St", row.status or "", x + iw - 8, ry, { size = 12.5, color = row.tone or "ink3", right = true, mid = 31 })
    c:hline(rk .. "Line", x, ry + 31, iw)
  end
  y = y + #order * 32 + 12
  return y
end

-- Compact waiting row in the secondary queue ("Also in your bags" or boss popup queue) for another item awaiting confirm.
local function drawConfirmQueueRow(c, key, qst, itemInfo, y, pw, isBag, onOpen, redraw)
  local qcf = qst.confirm
  local k = qst.k
  local iw = pw - 24
  c:icon(key .. "Ic", 12, y + 8, 22, itemInfo.icon or K.TEX.question)
  local waitStr = K.paint("warn", "Waiting for ") .. K.paint(K.classHex(qcf.winnerClass), qcf.winner)
  local wf = c:text(key .. "Wait", waitStr, pw - 12, y + 8, { size = 12, color = "warn", right = true, mid = 22 })
  local ww = math.ceil(wf:GetStringWidth())
  local nameW = math.max(60, pw - 12 - ww - 10 - 42)
  c:text(key .. "N", "[" .. (itemInfo.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(itemInfo.quality), mid = 22, w = nameW })
  c:itemHit(key .. "Tip", 12, y + 8, 30 + nameW, 22, {
    slot = itemInfo.slot, k = k, inBag = isBag,
    link = itemInfo.link, item = itemInfo.item, name = itemInfo.name, quality = itemInfo.quality,
  })
  local ry = y + 32
  local notice = qst.confirmNotice
  if notice and notice.kind == "passed" and notice.prevWinner then
    local prev = K.paint(K.classHex(notice.prevClass), notice.prevWinner)
    local nxt = K.paint(K.classHex(qcf.winnerClass), qcf.winner)
    local rtxt
    if notice.via == "next-roll" then
      rtxt = ("%s passed at rank %d. New popup sent to %s, next-highest roller (%d)."):format(prev, notice.prevRank or 0, nxt, qcf.roll or 0)
    else
      rtxt = ("%s passed at rank %d. New popup sent to %s, next wishlist rank (%d)."):format(prev, notice.prevRank or 0, nxt, qcf.rank or 0)
    end
    local rh = wrapText(c, key .. "Reason", rtxt, 42, ry, iw - 30, { size = 12, narrow = true, color = "ink3" })
    ry = ry + rh + 7
  end
  local _, pW = c:button(key .. "Pass", pw - 12, ry, "Pass for them", {
    variant = "ghost", sm = true, right = true, onClick = function()
      api("ml", "confirmPass", k)
      redraw()
      if UI.drawConfirm then UI.drawConfirm() end
      UI.drawPrompt()
    end,
  })
  local _, cW = c:button(key .. "Confirm", pw - 12 - pW - 8, ry, "Confirm for them", {
    variant = "gold", sm = true, right = true, onClick = function()
      if api("ml", "confirmAccept", k) and not isBag then api("ml", "give", k) end
      redraw()
      if UI.drawConfirm then UI.drawConfirm() end
    end,
  })
  local subLabel
  if qcf.roll then subLabel = ("Wishlist rank %d · roll %d"):format(qcf.rank or 0, qcf.roll)
  elseif qcf.prevWinner then subLabel = ("Wishlist rank %d"):format(qcf.rank or 0)
  else subLabel = ("Wishlist rank %d · only one"):format(qcf.rank or 0) end
  local subW = math.max(40, pw - 12 - pW - 8 - cW - 10 - 42)
  c:text(key .. "Sub", subLabel, 42, ry, { size = 12, color = "ink2", mid = 24, w = subW })
  local endY = ry + 32
  c:hline(key .. "Line", 0, endY - 1, pw)
  return endY
end

-- ---------------------------------------------------------------- master-loot popup
local function drawItem(c, st, it, y)
  local r = st.row
  c:icon("itIc", 12, y + 8, 34, it.icon or r.icon or K.TEX.question)
  local rightX = W - 12
  if it.slot then
    local canSelf = api("loot", "selfCandidateIndex", it.slot) ~= nil
    local slot = it.slot
    local _, lsw = c:button("lootSelf", rightX, y + 8, "Loot to me", { variant = "ghost", sm = true, right = true, mid = 34, disabled = not canSelf, onClick = function()
      api("loot", "lootToSelf", slot)
      UI.drawPopup()
    end })
    rightX = rightX - lsw - 8
  end
  local p = st.prompt
  local chipW = 0
  if p then
    _, chipW = c:chip("promptChip", rightX, y + 8, "warn", "Prompt open · " .. mmss(left(p.endsAt)), { right = true, mid = 34 })
  elseif st.last and not st.last.open and not st.confirm then
    _, chipW = c:chip("promptChip", rightX, y + 8, "warn", "Prompt closed", { right = true, mid = 34 })
  end
  local availW = math.max(60, rightX - (chipW > 0 and (chipW + 10) or 0) - 56)
  c:text("itN", "[" .. (it.name or r.name or "?") .. "]", 56, y + 8, { size = 14, color = K.qualityHex(it.quality or r.quality), w = availW })
  c:text("itBind", bindText(st), 56, y + 27, { size = 12, color = "ink3", w = availW })
  c:itemHit("itTip", 12, y + 8, 44 + availW, 34, {
    slot = it.slot, k = it.k, link = it.link or (r and r.link),
    item = it.item or (r and r.item), name = it.name or (r and r.name), quality = it.quality or (r and r.quality),
  })
  return y + 50
end

local function drawRound(c, st, p, y, iw, pw, ctx)
  pw = pw or W
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local isBag = ctx and ctx.mode == "bag"
  local x = 12
  local passed, total = 0, #p.names
  for _, n in ipairs(p.names) do local a = p.answers[pKey(p, n)] if a == "pass" or a == "timeout" then passed = passed + 1 end end
  local head
  if p.kind == "R" then head = ("Listed raiders here now · rank %d"):format(p.rank or 0) .. ((p.round or 1) > 1 and " · roll again" or "")
  elseif p.kind == "B" then head = "MS / OS roll · every raider"
  else head = (p.kind == "M" and "MS" or "OS") .. " tie · roll again" end
  local rolled = 0
  for _ in pairs(p.rolls) do rolled = rolled + 1 end
  y = c:sec("secL", x, y, iw, head, p.kind == "R" and ("%d of %d passed"):format(passed, total) or ("%d rolled · %d passed"):format(rolled, passed))
  -- Rank rounds list every prompted raider; MS / OS lists who rolled or passed, best first (at most 6).
  local rows = {}
  if p.kind == "R" or p.kind == "M" or p.kind == "O" then
    for _, n in ipairs(p.names) do rows[#rows + 1] = n end
  else
    for _, n in ipairs(p.names) do local a = p.answers[pKey(p, n)] if a == "roll" or a == "pass" then rows[#rows + 1] = n end end
    table.sort(rows, function(a, b)
      local ra, rb = p.rolls[pKey(p, a)], p.rolls[pKey(p, b)]
      local ka, kb = ra and (ra.kind == "MS" and 2 or 1) or 0, rb and (rb.kind == "MS" and 2 or 1) or 0
      if ka ~= kb then return ka > kb end
      return (ra and ra.roll or 0) > (rb and rb.roll or 0)
    end)
  end
  for i, n in ipairs(rows) do
    if i > 6 then break end
    local ry = y + (i - 1) * 32
    local pk = pKey(p, n)
    local a = p.answers[pk]
    local rl = p.rolls[pk]
    local rightEdge = pw - 20
    if rl and p.open and p.kind ~= "R" then
      local who = n
      local k = st.k
      local _, aw = c:button("pr" .. i .. "Award", pw - 12, ry, isBag and "Award" or "Give", {
        variant = i == 1 and "pri" or "ghost",
        sm = true,
        right = true,
        mid = 31,
        onClick = function()
          if api("ml", "awardRoll", k, who) and not isBag then
            api("ml", "give", k)
          end
          redraw()
          UI.drawPrompt()
        end,
      })
      rightEdge = pw - 12 - aw - 8
    end
    if rl then
      c:chip("pr" .. i .. "S", rightEdge, ry, "gold", (rl.kind == "Roll" and "Rolled " or (rl.kind .. " ")) .. rl.roll, { right = true, mid = 31 })
    elseif PASS[a] then
      c:chip("pr" .. i .. "S", rightEdge, ry, PASS[a][1], PASS[a][2], { right = true, mid = 31, check = true })
    else
      c:chip("pr" .. i .. "S", rightEdge, ry, "warn", "Waiting", { right = true, mid = 31 })
    end
    names(c, "pr" .. i, x, ry, { n }, 31)
    c:hline("pr" .. i .. "Line", x, ry + 31, iw)
  end
  y = y + math.min(#rows, 6) * 32 + 8
  if #rows == 0 then c:text("prNone", "No answers yet.", x, y - 4, { size = 12, color = "ink3" }) y = y + 16 end
  y = y + timeline(c, "tl", x, y, iw, p.open and p.endsAt or 0, p.secs) + 6
  if p.kind == "R" then
    local help = "Each of them got Roll / Pass. If nobody answers in time, that counts as Pass."
    local sk = skippedText(st.line)
    if sk then help = help .. " " .. sk end
    y = y + wrapText(c, "prHelp", help, x, y, iw) + 4
  end
  return y
end

local function drawLine(c, st, y, iw, ctx)
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local isBag = ctx and ctx.mode == "bag"
  local x = 12
  y = c:sec("secL", x, y, iw, "Who wants it · raid members here now", "Best open rank goes first")
  for i, rk in ipairs(st.line.ranks) do
    if i > 4 then break end
    local top = i == 1
    c:box("rk" .. i .. "Box", x, y, iw, 40, top and "bg3" or "bg2", top and "edge" or "line")
    c:text("rk" .. i .. "N", tostring(rk.rank), x + 16, y, { size = 20, narrow = true, color = top and "gold" or "ink3", mid = 40 })
    names(c, "rk" .. i, x + 46, y, rk.raiders, 40, x + iw - 90)
    c:text("rk" .. i .. "C", top and #rk.raiders > 1 and (#rk.raiders .. " tied") or K.plural(#rk.raiders, "raider"), x + iw - 12, y,
      { size = 12.5, color = "ink3", right = true, mid = 40 })
    y = y + 46
  end
  local sk = skippedText(st.line)
  y = y + wrapText(c, "lineHelp", "Ranks are each raider's fixed rank on their locked list, so gaps are normal." .. (sk and (" " .. sk) or ""), x, y, iw) + 10
  local top = st.top
  local k = st.k
  if #top.raiders == 1 then
    local who = top.raiders[1].name
    c:button("rollBtn", x, y, (isBag and "Award to " or "Give to ") .. who, { variant = "pri", onClick = function()
      local ok, mode = api("ml", "rankStart", k)
      if ok and mode == "single" and not isBag then api("ml", "give", k) end
      redraw()
      if UI.drawConfirm then UI.drawConfirm() end
    end })
    c:text("rollSub", ("Rank %d · only one: no roll"):format(top.rank), x + c.w.rollBtn:GetWidth() + 14, y, { size = 12.5, color = "ink3", mid = 26 })
  else
    local n = #top.raiders
    local busy = api("ml", "openPrompt") ~= nil
    c:button("rollBtn", x, y, ("Roll for the %d at rank %d"):format(n, top.rank), { variant = "pri", disabled = busy, onClick = function()
      api("ml", "rankStart", k)
      redraw()
      UI.drawPrompt()
    end })
    c:text("rollSub", ("Prompts the %d (Roll or Pass) · %d s"):format(n, st.rollTime), x + c.w.rollBtn:GetWidth() + 14, y,
      { size = 12.5, color = "ink3", mid = 26 })
  end
  return y + 34
end

local function joinNames(list)
  if #list <= 1 then return list[1] or "" end
  return table.concat(list, ", ", 1, #list - 1) .. " and " .. list[#list]
end

local MSOS_ERR = {
  busy = "Another roll is already open.",
  locked = "Listed raiders come first. Use Override and start… to skip them.",
  council = "Council item: pick the council's choice instead.",
  decided = "This item already has a decision.",
  row = "This item is no longer in the loot list.",
}

local function drawMsOs(c, st, y, iw, ctx)
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local onOverride = (ctx and ctx.onOverride) or function(k) ovr = { k = k, reason = "" } UI.drawPopup() end
  local x = 12
  local k = st.k
  local openP = api("ml", "openPrompt")
  local otherBusy = (openP and openP.k ~= k) and openP or nil
  local locked = st.msosLocked or st.prompt ~= nil
  local running = st.prompt and st.prompt.kind ~= "R"
  local disabled = locked or running or otherBusy ~= nil
  local _, bw = c:button("msos", x, y, "Start MS / OS roll", { variant = disabled and "ghost" or "pri", disabled = disabled, onClick = function()
    local ok, err = api("ml", "msosStart", k)
    if ok then
      msosErr = nil
    else
      local p = api("ml", "openPrompt")
      local msg = (err == "busy" and p and p.iname) and ("Another roll is open on [" .. p.iname .. "].")
        or (MSOS_ERR[err or ""] or ("Can't start MS / OS roll (" .. tostring(err) .. ")."))
      msosErr = { k = k, text = msg }
    end
    redraw()
    UI.drawPrompt()
  end })
  local label
  local errText = (msosErr and msosErr.k == k and not running and not otherBusy) and msosErr.text or nil
  if running then label = "Running · every raider gets MS / OS / Pass"
  elseif otherBusy then label = "Another roll is open on [" .. (otherBusy.iname or "another item") .. "]"
  elseif errText then label = errText
  elseif st.prompt and st.prompt.kind == "R" then
    local waiting = {}
    for _, n in ipairs(st.prompt.names) do if not st.prompt.answers[pKey(st.prompt, n)] then waiting[#waiting + 1] = n end end
    label = "Locked until " .. (#waiting > 0 and joinNames(waiting) or "the round ends") .. (#waiting == 1 and " passes" or (#waiting > 1 and " pass" or ""))
  elseif st.msosLocked then label = "Locked: MS / OS opens only after every raider listed here has passed"
  elseif st.allPassed then label = "Everyone listed passed · every raider gets MS / OS / Pass"
  else label = ("Every raider gets MS / OS / Pass · %d s"):format(st.rollTime) end
  local link = locked and not running and not otherBusy
  local lw = iw - bw - 14
  local need = K.textHeight(label, 12.5, true, lw)
  local oneLine = K.textHeight("M", 12.5, true, lw)
  local fits = link and need <= oneLine and (iw - bw - 14 - 130) >= 0 and K.textHeight(label, 12.5, true, iw - bw - 14 - 130) <= oneLine
  if fits then lw = iw - bw - 14 - 130 end
  local fs = c:text("msosSub", label, x + bw + 14, y + 5, { size = 12.5, color = (otherBusy or errText) and "warn" or "ink3", w = lw, wrap = true })
  local th = math.max(26, math.ceil(fs:GetHeight()) + 10)
  if link then
    local ly = fits and (y + 4) or (y + th + 2)
    c:button("override", x + iw, ly, "Override and start…", { variant = "link", right = true, size = 12, onClick = function()
      onOverride(k)
    end })
    if not fits then th = th + 22 end
  end
  y = y + th + 6
  return y
end

local function drawBankDE(c, st, y, iw, ctx)
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local isBag = ctx and ctx.mode == "bag"
  local x = 12
  local k = st.k
  local banker, ench = st.banker, st.enchanter
  local bankOn = st.boe == true
  local function btn(key, bx, icon, text, who, on, fn)
    local _, cl = api("loot", "member", who)
    local b = c:button(key, bx, y, "", { variant = "ghost", w = 40, h = 28, disabled = not on, onClick = fn })
    b.c = b.c or K.canvas(b)
    local bc = b.c
    bc:begin()
    local ic = bc:icon("ic", 10, 6, 16, icon)
    for _, part in ipairs(ic._parts or {}) do part:SetAlpha(on and 1 or .65) end
    local lb = bc:text("l", text .. (who and " · give to" or " · not set"), 32, 0, { size = 12.5, color = on and "ink" or "ink3", mid = 28 })
    local w = 32 + math.ceil(lb:GetStringWidth()) + 12
    if who then
      local lx = w - 4
      local ci = bc:classIcon("ci", lx, 6, 16, cl)
      for _, part in ipairs(ci._parts or {}) do part:SetAlpha(on and 1 or .65) end
      local wn = bc:text("w", who, lx + 20, 0, { size = 13, color = on and K.classHex(cl) or "ink3", mid = 28 })
      w = lx + 20 + math.ceil(wn:GetStringWidth()) + 12
    end
    bc:finish()
    b:SetWidth(w)
    if b.styleOpts then b.styleOpts.w = w end
    return w
  end
  -- Before every raider listed here passed, Bank and Disenchant are an override: the tracker's panel asks for the reason.
  local function toChar(action)
    local ok, err = api("ml", action, k)
    if not ok and err == "locked" and UI.editLoot then UI.editLoot(k, action) end
    redraw()
  end
  local w1 = btn("bank", x, K.TEX.coin, "Bank", banker, bankOn, function() toChar("bank") end)
  if not bankOn and c.w.bank then
    local tipWhy = st.boe == false and "Bind-on-pickup items can't go to the guild bank." or "Bank is offered only for tradeable (non-BoP) items."
    K.tip(c.w.bank, function(tt) tt:SetText("Bank", 1, 1, 1) K.tipLine(tt, tipWhy, "ink2", true) end)
  end
  local deFn = function() toChar("disenchant") end
  local w2 = btn("de", x + w1 + 10, K.TEX.disenchant, "Disenchant", ench, true, deFn)
  local linkLabel = isBag and "Direct award…" or "Open loot tracker"
  local trkFn = function()
    if isBag and UI.editLoot then UI.editLoot(k) else UI.show("loot") end
  end
  local _, tw = c:button("tracker", x + iw, y, linkLabel, { variant = "link", right = true, mid = 28, size = 12.5, onClick = trkFn })
  if w1 + 10 + w2 + 10 + tw > iw then -- doesn't fit on one line: stack Disenchant below Bank
    y = y + 34
    btn("de", x, K.TEX.disenchant, "Disenchant", ench, true, deFn)
    if w2 + 10 + tw <= iw then
      c:button("tracker", x + iw, y, linkLabel, { variant = "link", right = true, mid = 28, size = 12.5, onClick = trkFn })
    else
      y = y + 34
      c:button("tracker", x + iw, y, linkLabel, { variant = "link", right = true, size = 12.5, onClick = trkFn })
      return y + 26
    end
  end
  return y + 38
end

local function drawCouncil(c, st, y, iw, ctx)
  local redraw = (ctx and ctx.redraw) or UI.drawPopup
  local isBag = ctx and ctx.mode == "bag"
  local x = 12
  local k = st.k
  local _, h = c:banner("councilBan", x, y, iw, "info", "Council item.", "The loot council picks the destination: any raid member here, with or without wishlist priority. Record its choice.")
  y = y + h + 10
  st.pick = UI.councilPick and UI.councilPick[k]
  local _, cl = api("loot", "member", st.pick)
  c:dropdown("councilDD", x, y, iw - 150, 28, { class = cl, text = st.pick or "Pick the council's choice", color = st.pick and K.classHex(cl) or "ink3",
    onClick = function(self)
      local menu = {}
      for _, m in ipairs(api("ml", "roster") or {}) do menu[#menu + 1] = { text = m.name, value = m.name, on = m.name == st.pick } end
      if #menu == 0 then menu[1] = { text = "Nobody in your raid", disabled = true } end
      K.openMenu(self, menu, function(v) UI.councilPick = UI.councilPick or {} UI.councilPick[k] = v redraw() end, { w = iw - 150 })
    end })
  c:button("councilRec", x + iw, y + 1, isBag and "Record choice" or "Record and give", { variant = "pri", right = true, disabled = not st.pick, onClick = function()
    if api("ml", "council", k, st.pick) and not isBag then api("ml", "give", k) end
    redraw()
  end })
  return y + 40
end

local function drawOverrideModal(frame, stateRef, clearState, redraw, pw, st, y0, h)
  local d = frame.dc
  d:begin()
  if not stateRef or stateRef.k ~= st.k then d:finish() return end
  UI.dialogOpen = true
  local w = math.min(420, pw - 40)
  local x0 = math.floor((pw - w) / 2)
  local y = y0
  local ix, iw = x0 + 12, w - 24
  d:rect("veil", 0, 0, pw, h, "veil", .55, "BACKGROUND", -8)
  d:text("ovTitle", "Start the MS / OS roll anyway?", ix, y + 12, { size = 14, color = "gold" })
  d:hline("ovTL", x0, y + 40, w)
  y = y + 52
  local waiting = {}
  if st.prompt and st.prompt.kind == "R" then
    for _, n in ipairs(st.prompt.names) do if not st.prompt.answers[pKey(st.prompt, n)] then waiting[#waiting + 1] = n end end
  else
    for _, n in ipairs(st.left or {}) do waiting[#waiting + 1] = n end
  end
  local who = joinNames(waiting)
  local _, bh = d:banner("ovWarn", ix, y, iw, "warn", who .. (#waiting == 1 and " has" or " have") .. " this on a list and hasn't passed.",
    "Starting the roll now takes the item away from the rank roll.")
  y = y + bh + 12
  d:text("ovReasonL", "Reason · required", ix, y, { size = 12.5, color = "ink2" })
  d:text("ovReasonR", "Saved with this row and sent to the site", ix + iw, y, { size = 11.5, color = "ink3", right = true })
  y = y + 20
  local valid = api("ml", "reason", stateRef.reason or "")
  local eb = d:edit("ovReason", ix, y, iw, 30, { maxLetters = 400, placeholder = "Why the roll starts before everyone listed passed", focusLook = true,
    onChange = function(t, user) if user then stateRef.reason = t local ok = api("ml", "reason", t) K.setButtonEnabled(d.w.ovStart, ok ~= nil) end end })
  if eb:GetText() ~= (stateRef.reason or "") then eb:SetText(stateRef.reason or "") end
  y = y + 36
  y = y + wrapText(d, "ovHelp", "3 to 200 characters. The reason shows in the loot tracker, on Review & send and in the public loot record on the website.", ix, y, iw) + 10
  local k = st.k
  local _, w1 = d:button("ovStart", ix, y, "Start roll anyway", { variant = "pri", disabled = not valid, onClick = function()
    local ok = api("ml", "msosStart", k, stateRef.reason)
    if ok then clearState() end
    redraw()
    UI.drawPrompt()
  end })
  local _, w2 = d:button("ovCancel", ix + w1 + 8, y, "Cancel", { variant = "ghost", onClick = function() clearState() redraw() end })
  d:text("ovSub", "Start is off until a reason is typed", ix + w1 + w2 + 22, y, { size = 11.5, color = "ink3", mid = 26,
    w = iw - w1 - w2 - 22, wrap = true })
  y = y + 26 + 12
  d:box("ovBox", x0, y0, w, y - y0, "bg", "edge", { sub = -6 })
  d:hit("ovSwallow", x0, y0, w, y - y0, function() end)
  d.w.ovSwallow:SetFrameLevel(frame.dlg:GetFrameLevel())
  d:finish()
  return y
end

local function drawOverride(st, y0, h)
  return drawOverrideModal(pop, ovr, function() ovr = nil end, UI.drawPopup, W, st, y0, h)
end

local function isDestChanged(r, stChg)
  if not (r and stChg and stChg.destKind) then return false end
  local curKind = (r.decision == "bank" or (not r.decision and r.method == "BANK")) and "bank"
    or ((r.decision == "disenchant" or (not r.decision and r.method == "DE")) and "disenchant")
    or "player"
  if stChg.destKind ~= curKind then return true end
  if stChg.destKind == "player" then
    if not stChg.destName then return false end
    return not (r.wname and sameName(stChg.destName, r.wname))
  end
  return false
end

local function drawChange(c, st, it, y, iw)
  local r = st.row
  local k = st.k
  local x = 12
  -- Item header with Cancel top-right
  c:icon("itIc", x, y + 8, 34, it.icon or r.icon or K.TEX.question)
  local _, cancelW = c:button("chCancel", W - 12, y + 8, "Cancel", {
    variant = "cancel",
    right = true,
    mid = 34,
    onClick = function()
      chg = nil
      K.closeMenu()
      UI.drawPopup()
    end,
  })
  local availW = math.max(60, W - 12 - cancelW - 10 - 56)
  c:text("itN", "[" .. (it.name or r.name or "?") .. "]", 56, y + 8, { size = 14, color = K.qualityHex(it.quality or r.quality), w = availW })
  c:text("itBind", bindText(st), 56, y + 27, { size = 12, color = "ink3", w = availW })
  c:itemHit("itTip", x, y + 8, 44 + availW, 34, {
    slot = it.slot, k = it.k, link = it.link or (r and r.link),
    item = it.item or (r and r.item), name = it.name or (r and r.name), quality = it.quality or (r and r.quality),
  })
  y = y + 50

  -- Current decision status line
  local decLine = "Decided: " .. decidedSummary(r) .. " · still on the corpse, not given yet"
  y = y + wrapText(c, "chDecided", decLine, x, y, iw, { size = 12.5, narrow = false, color = "ink3" }) + 12

  -- ROLLS HEARD (when any rolls/passes were recorded for this item)
  local rolls = api("loot", "rollsFor", k) or r.rolls or {}
  if #rolls > 0 then
    y = c:sec("chRollsSec", x, y, iw, "Rolls heard", "Any MS roll beats every OS roll")
    local curIsPlayer = r.decision ~= "bank" and r.decision ~= "disenchant" and r.method ~= "BANK" and r.method ~= "DE"
    local shownRolls = math.min(#rolls, 8)
    for i = 1, shownRolls do
      local rl = rolls[i]
      local ry = y + (i - 1) * 32
      local _, cl = api("loot", "member", rl.name)
      cl = cl or (rl.guid and K.charClass(rl.guid))
      c:classIcon("chR" .. i .. "I", x, ry, 16, cl, { mid = 31 })
      c:text("chR" .. i .. "N", rl.name or "?", x + 20, ry, { size = 13, color = K.classHex(cl), mid = 31, w = 236 })
      local kind = rl.kind or "Roll"
      local chipTone = (kind == "MS" or kind == "Roll") and "gold" or "mute"
      local chipText = kind == "Pass" and "Passed" or kind
      c:chip("chR" .. i .. "K", x + 264, ry, chipTone, chipText, { mid = 31 })
      if kind ~= "Pass" and rl.roll then
        c:text("chR" .. i .. "V", tostring(rl.roll), x + 360, ry, { size = 14, color = "ink", right = true, mid = 31 })
      end
      local isRecWinner = curIsPlayer and r.wname and sameName(r.wname, rl.name)
      if isRecWinner then
        c:text("chR" .. i .. "Win", "Recorded winner", W - 12, ry, { size = 12, color = "ink3", right = true, mid = 31 })
      elseif kind ~= "Pass" then
        local picked = chg.destKind == "player" and chg.destName and sameName(chg.destName, rl.name)
        local who, wcl, rkind = rl.name, cl, (kind == "OS") and "os" or ((kind == "Roll") and "rank" or "ms")
        c:button("chR" .. i .. "Pick", W - 12, ry, "Pick", {
          variant = picked and "on" or "gold",
          sm = true,
          right = true,
          mid = 31,
          minW = 54,
          onClick = function()
            chg.destKind = "player"
            chg.destName = who
            chg.destClass = wcl
            chg.destRollKind = rkind
            chg.err = nil
            UI.drawPopup()
          end,
        })
      end
      c:hline("chR" .. i .. "Line", x, ry + 31, iw)
    end
    y = y + shownRolls * 32 + 12
  end

  -- DESTINATION: raid member dropdown, Bank, Disenchant, Open loot tracker
  y = c:sec("chDestSec", x, y, iw, "Destination", "Another player, Bank or Disenchant")
  local ddIcon, ddClass, ddText, ddColor, ddFocus
  if chg.destKind == "bank" then
    ddIcon = K.TEX.coin
    local _, bcl = api("loot", "member", st.banker)
    ddText = st.banker and ("Bank · " .. K.paint(K.classHex(bcl), st.banker)) or "Bank"
    ddColor = "ink"
    ddFocus = true
  elseif chg.destKind == "disenchant" then
    ddIcon = K.TEX.disenchant
    local _, ecl = api("loot", "member", st.enchanter)
    ddText = st.enchanter and ("Disenchant · " .. K.paint(K.classHex(ecl), st.enchanter)) or "Disenchant"
    ddColor = "ink"
    ddFocus = true
  elseif chg.destKind == "player" and chg.destName then
    ddClass = chg.destClass
    ddText = chg.destName
    ddColor = K.classHex(chg.destClass)
    ddFocus = true
  else
    ddText = "Pick a raid member"
    ddColor = "ink3"
    ddFocus = false
  end
  c:dropdown("chDestDD", x, y, iw, 30, {
    icon = ddIcon,
    class = ddClass,
    text = ddText,
    color = ddColor,
    focus = ddFocus,
    onClick = function(self)
      local menu, seen = {}, {}
      local function add(name, cl)
        local key = name and (fkey(name) or name)
        if name and not seen[key] then
          seen[key] = true
          menu[#menu + 1] = {
            text = name,
            value = name,
            class = cl,
            on = chg.destKind == "player" and chg.destName ~= nil and sameName(chg.destName, name),
          }
        end
      end
      for _, m in ipairs(api("ml", "roster") or {}) do add(m.name, m.class) end
      for _, rl in ipairs(rolls) do
        if rl.kind ~= "Pass" and rl.name then
          local _, cl = api("loot", "member", rl.name)
          add(rl.name, cl)
        end
      end
      if #menu == 0 then menu[1] = { text = "Nobody in your raid", disabled = true } end
      K.openMenu(self, menu, function(v, pickedIt)
        chg.destKind = "player"
        chg.destName = v
        local _, cl = api("loot", "member", v)
        chg.destClass = (pickedIt and pickedIt.class) or cl
        local rkind = nil
        for _, rl in ipairs(rolls) do
          if rl.kind ~= "Pass" and rl.name and sameName(rl.name, v) then
            rkind = (rl.kind == "OS") and "os" or ((rl.kind == "Roll") and "rank" or "ms")
            break
          end
        end
        chg.destRollKind = rkind
        chg.err = nil
        UI.drawPopup()
      end, { w = iw, maxH = 240 })
    end,
  })
  y = y + 38

  local bankOn = st.boe == true
  local function destBtn(key, bx, by, icon, text, who, on, disabledLabel, selected, fn)
    local _, cl = api("loot", "member", who)
    local b = c:button(key, bx, by, "", { variant = selected and "gold" or "ghost", w = 40, h = 28, disabled = not on, onClick = fn })
    if on and selected then K.colorEdges(b.edges, "gold2", 1) end
    b.c = b.c or K.canvas(b)
    local bc = b.c
    bc:begin()
    local ic = bc:icon("ic", 10, 6, 16, icon)
    for _, part in ipairs(ic._parts or {}) do part:SetAlpha(on and 1 or .65) end
    local w
    if not on and disabledLabel then
      local lb = bc:text("l", disabledLabel, 32, 0, { size = 12.5, color = "ink3", mid = 28 })
      w = 32 + math.ceil(lb:GetStringWidth()) + 12
    else
      local headText = selected and (K.paint("gold", text) .. K.paint("ink2", who and " · give to" or " · not set"))
        or (text .. (who and " · give to" or " · not set"))
      local lb = bc:text("l", headText, 32, 0, { size = 12.5, color = on and "ink" or "ink3", mid = 28 })
      w = 32 + math.ceil(lb:GetStringWidth()) + 12
      if who then
        local lx = w - 4
        local ci = bc:classIcon("ci", lx, 6, 16, cl)
        for _, part in ipairs(ci._parts or {}) do part:SetAlpha(on and 1 or .65) end
        local wn = bc:text("w", who, lx + 20, 0, { size = 13, color = on and (selected and "gold" or K.classHex(cl)) or "ink3", mid = 28 })
        w = lx + 20 + math.ceil(wn:GetStringWidth()) + 12
      end
    end
    bc:finish()
    b:SetWidth(w)
    if b.styleOpts then b.styleOpts.w = w end
    return w
  end

  destBtn("chBank", x, y, K.TEX.coin, "Bank", st.banker, bankOn, "Bank · bind-on-equip only", chg.destKind == "bank", function()
    chg.destKind = "bank"
    chg.destName = st.banker
    chg.destClass = nil
    chg.destRollKind = nil
    chg.err = nil
    UI.drawPopup()
  end)
  if not bankOn and c.w.chBank then
    local tipWhy = st.boe == false and "Bind-on-pickup items can't go to the guild bank." or "Bank is offered only for tradeable (non-BoP) items."
    K.tip(c.w.chBank, function(tt) tt:SetText("Bank", 1, 1, 1) K.tipLine(tt, tipWhy, "ink2", true) end)
  end
  y = y + 34

  local w2 = destBtn("chDe", x, y, K.TEX.disenchant, "Disenchant", st.enchanter, true, nil, chg.destKind == "disenchant", function()
    chg.destKind = "disenchant"
    chg.destName = st.enchanter
    chg.destClass = nil
    chg.destRollKind = nil
    chg.err = nil
    UI.drawPopup()
  end)
  local _, tw = c:button("chTracker", x + iw, y, "Open loot tracker", { variant = "link", right = true, mid = 28, size = 12.5, onClick = function() UI.show("loot") end })
  if w2 + 10 + tw > iw then
    y = y + 34
    c:button("chTracker", x + iw, y, "Open loot tracker", { variant = "link", right = true, size = 12.5, onClick = function() UI.show("loot") end })
    y = y + 26
  else
    y = y + 38
  end

  -- Note (optional unless destination changes; required when destination changes)
  local destChanged = isDestChanged(r, chg)
  local noteValid = api("ml", "changeNote", chg.note or "") ~= nil
  local canSave = destChanged and noteValid
  local noteLText = destChanged
    and (K.paint("ink", "Note") .. " · " .. K.paint("gold", "required: why it changes"))
    or (K.paint("ink", "Note") .. " · optional unless the destination changes")
  local noteLFs = c:text("chNoteL", noteLText, x, y, { size = 12, color = "ink3" })
  local noteRFs = c:text("chNoteR", "Visible to members once wishlists lock", x + iw, y, { size = 11.5, color = "ink3", right = true })
  if math.ceil(noteLFs:GetStringWidth()) + 8 + math.ceil(noteRFs:GetStringWidth()) > iw then
    noteRFs:ClearAllPoints()
    noteRFs:SetPoint("TOPLEFT", c.frame, "TOPLEFT", x, -(y + 16))
    noteRFs:SetJustifyH("LEFT")
    y = y + 16
  end
  y = y + 20

  local ph = ""
  if destChanged then
    local newDest = chg.destKind == "bank" and "Bank" or (chg.destKind == "disenchant" and "Disenchant" or (chg.destName or "the new recipient"))
    local oldDest = r.wname or (r.decision == "bank" and "Bank") or (r.decision == "disenchant" and "Disenchant")
    ph = oldDest and ("Why it goes to " .. newDest .. " instead of " .. oldDest) or ("Why it goes to " .. newDest)
  end
  local eb = c:edit("chNote", x, y, iw, 30, {
    maxLetters = 140,
    placeholder = ph,
    focusLook = destChanged and not noteValid,
    onChange = function(t, user)
      if not user then return end
      chg.note = t
      chg.err = nil
      local nowCan = destChanged and (api("ml", "changeNote", t) ~= nil)
      if nowCan ~= canSave then
        UI.drawPopup()
      else
        K.setButtonEnabled(c.w.chSave, nowCan)
        if destChanged and not nowCan and c.w.chNoteWarn then
          local trimmed = (t or ""):gsub("%c", " "):gsub("^%s+", ""):gsub("%s+$", "")
          c.w.chNoteWarn:SetText(trimmed == "" and "Save stays off until the note says why." or "Save stays off until the note says why (3 to 140 characters).")
        end
      end
    end,
  })
  if eb:GetText() ~= (chg.note or "") then eb:SetText(chg.note or "") end
  y = y + 36

  if destChanged and not noteValid then
    local trimmed = (chg.note or ""):gsub("%c", " "):gsub("^%s+", ""):gsub("%s+$", "")
    local warnText = trimmed == "" and "Save stays off until the note says why."
      or "Save stays off until the note says why (3 to 140 characters)."
    c:text("chNoteWarn", warnText, x, y, { size = 12, color = "ink3", w = iw })
    y = y + 22
  end
  if chg.err then
    y = y + wrapText(c, "chErr", chg.err, x, y, iw, { size = 11.5, color = "bad" }) + 6
  end

  local _, saveW = c:button("chSave", x, y + 4, "Save", {
    variant = "pri",
    disabled = not canSave,
    onClick = function()
      local dest = (chg.destKind == "bank" or chg.destKind == "disenchant") and chg.destKind or chg.destName
      local ok, err = api("ml", "changeDecision", k, dest, chg.note, chg.destRollKind)
      if ok then
        chg = nil
        K.closeMenu()
      else
        chg.err = (err == "boe" and "Bank takes only bind-on-equip items.")
          or (err == "reason" and "Type a note of 3 to 140 characters saying why it changes.")
          or (err == "absent" and "That player must be in the raid.")
          or (err == "given" and "This item was already given out.")
          or ("Could not save (" .. tostring(err) .. ").")
      end
      UI.drawPopup()
    end,
  })
  local subH = wrapText(c, "chSaveSub", "Save records the new decision. Nothing is given until you press Give.",
    x + saveW + 14, y + 8, iw - saveW - 14, { size = 12, narrow = false, color = "ink3" })
  y = y + math.max(30, subH + 8) + 12
  return y
end

function UI.drawPopup()
  if not pop or not pop:IsShown() then return end
  local ps = api("loot", "popupState")
  if not ps then pop:Hide() return end
  scale(pop)
  local c = pop.c
  c:begin()
  local list = items(ps)
  local undecided, decided = {}, {}
  local directTop = api("ml", "directNotice")
  for _, it in ipairs(list) do
    local r = api("loot", "row", it.k)
    if r and not r.decision and not r.winner then
      undecided[#undecided + 1] = it
    elseif r and not (r.looted and directTop and not directTop.isBag and directTop.k == it.k) then
      decided[#decided + 1] = it
    end
  end
  local cur
  for _, it in ipairs(undecided) do if it.k == sel then cur = it end end
  cur = cur or undecided[1]
  local chgItem
  if chg then
    for _, it in ipairs(decided) do
      if it.k == chg.k then
        local r = api("loot", "row", it.k)
        if r and not r.looted then chgItem = it end
        break
      end
    end
    if not chgItem then chg = nil end
  end
  local first = api("loot", "row", list[1] and list[1].k)
  local boss = ps.boss or (first and first.boss) or "Loot"
  local iw = W - 24
  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:button("close", W - 12, 9, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() chg = nil pop:Hide() end })
  local titleRight = W - 12 - 22 - 8
  if #undecided > 0 and not chgItem then
    local anySelf = false
    for _, it in ipairs(undecided) do
      if it.slot and api("loot", "selfCandidateIndex", it.slot) ~= nil then anySelf = true break end
    end
    local _, aw = c:button("lootAll", titleRight, 9, "Loot all to me", { variant = "ghost", sm = true, right = true, disabled = not anySelf, onClick = function()
      api("loot", "lootAllToSelf")
      UI.drawPopup()
    end })
    titleRight = titleRight - aw - 8
  end
  c:text("title", boss .. " · " .. (#undecided > 0 and (K.plural(#undecided, "item") .. " to decide") or "every item decided"), 38, 10,
    { size = 14, color = "gold", mid = 20, w = math.max(80, titleRight - 38) })
  c:hline("titleLine", 0, 40, W)
  local y = 41
  local st
  if chgItem then
    local cst = api("ml", "state", chgItem.k)
    if cst then
      y = drawChange(c, cst, chgItem, y, iw)
    else
      chg = nil
    end
  end
  if not chgItem then
    if K.missingWishlistsInRaid() then
      local _, wh = c:banner("wlWarn", 12, y + 8, iw, "warn", K.MISSING_WISHLIST_WARN, nil)
      y = y + wh + 8
    end
    st = cur and api("ml", "state", cur.k)
    local direct = api("ml", "directNotice")
    if st then
      if st.confirmNotice and st.confirmNotice.kind == "passed" then
        y = drawPassNoticeBanner(c, st.confirmNotice, y, iw, "passBan")
      elseif direct and not direct.isBag then
        local wStr = K.paint(K.classHex(direct.winnerClass), direct.winner)
        local iStr = K.paint(K.qualityHex(direct.quality), "[" .. (direct.itemName or "?") .. "]")
        local _, dh = c:banner("directBan", 12, y + 8, iw, "ok", "Awarded directly to " .. wStr .. ".",
          iStr .. " went to them immediately because they don't have " .. addonLabel() .. ".")
        y = y + dh + 8
      end
      y = drawItem(c, st, cur, y)
      if st.confirm then
        y = drawConfirmPending(c, st, y, iw, W, { mode = "corpse", redraw = UI.drawPopup })
      elseif st.council then
        y = drawCouncil(c, st, y, iw)
        y = drawBankDE(c, st, y, iw)
      else
        if st.prompt or (st.last and not st.last.open and st.last.kind == "R" and st.allPassed) then
          y = drawRound(c, st, st.prompt or st.last, y, iw)
        elseif st.top then
          y = drawLine(c, st, y, iw)
        else
          local bold = st.data and "No raid member here has this on a locked list." or "No wishlist data."
          local rest = st.data and "There is no rank to roll for." or "Nobody is in line, so the item goes to MS / OS, the bank or the enchanter."
          if st.nobody then bold, rest = "Nobody rolled.", "Bank it (bind on equip only) or disenchant it." end
          local _, h = c:banner("noLine", 12, y, iw, "info", bold, rest)
          y = y + h + 12
        end
        y = drawMsOs(c, st, y, iw)
        y = drawBankDE(c, st, y, iw)
      end
    else
      if direct and not direct.isBag then
        local wStr = K.paint(K.classHex(direct.winnerClass), direct.winner)
        local iStr = K.paint(K.qualityHex(direct.quality), "[" .. (direct.itemName or "?") .. "]")
        local _, h = c:banner("allDone", 12, y + 10, iw, "ok", "Awarded directly to " .. wStr .. ".",
          iStr .. " went to them immediately because they don't have " .. addonLabel() .. ".")
        y = y + h + 16
      else
        local _, h = c:banner("allDone", 12, y + 10, iw, "ok", "Every item here has a decision.", "Give them below, or save and send the list later from the loot tracker.")
        y = y + h + 16
      end
      c:button("tracker", W - 12, y, "Open loot tracker", { variant = "link", right = true, size = 12.5, onClick = function() UI.show("loot") end })
      y = y + 26
    end
    -- the other items: still to decide, then decided and not given yet
    local hasQueue = (#undecided > (cur and 1 or 0)) or (#decided > 0)
    if hasQueue then
      c:rect("queueTop", 0, y, W, 2, "edge2", 1, "BACKGROUND", 2)
      y = y + 2
    end
    local qi = 0
    for _, it in ipairs(undecided) do
      if it ~= cur then
        qi = qi + 1
        local qst = api("ml", "state", it.k)
        local key = "q" .. qi
        local qr = api("loot", "row", it.k)
        if qst and qst.confirm then
          y = drawConfirmQueueRow(c, key, qst, {
            slot = it.slot, icon = it.icon, name = it.name, quality = it.quality,
            link = it.link or (qr and qr.link), item = it.item or (qr and qr.item),
          }, y, W, false, function() sel = it.k ovr = nil chg = nil UI.drawPopup() end, UI.drawPopup)
        else
          c:icon(key .. "Ic", 12, y + 8, 22, it.icon or K.TEX.question)
          local _, ow = c:button(key .. "Open", W - 12, y + 6, "Open", { sm = true, right = true, onClick = function() sel = it.k ovr = nil chg = nil UI.drawPopup() end })
          local rightEdge = W - 12 - ow - 6
          if it.slot then
            local canSelf = api("loot", "selfCandidateIndex", it.slot) ~= nil
            local slot = it.slot
            local _, lsw = c:button(key .. "LootSelf", rightEdge, y + 6, "Loot to me", { variant = "ghost", sm = true, right = true, disabled = not canSelf, onClick = function()
              api("loot", "lootToSelf", slot)
              UI.drawPopup()
            end })
            rightEdge = rightEdge - lsw - 8
          else
            rightEdge = rightEdge - 2
          end
          local tagFs = c:text(key .. "Tag", queueTag(qst), rightEdge, y + 8, { size = 12, color = "ink3", right = true, mid = 22 })
          local tw = math.ceil(tagFs:GetStringWidth())
          local nameW = math.max(40, rightEdge - tw - 10 - 42)
          c:text(key .. "N", "[" .. (it.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(it.quality), mid = 22, w = nameW })
          c:itemHit(key .. "Tip", 12, y + 8, 30 + nameW, 22, {
            slot = it.slot, k = it.k, link = it.link or (qr and qr.link),
            item = it.item or (qr and qr.item), name = it.name or (qr and qr.name), quality = it.quality or (qr and qr.quality),
          })
          c:hline(key .. "Line", 0, y + 37, W)
          y = y + 38
        end
      end
    end
    for i, it in ipairs(decided) do
      local r = api("loot", "row", it.k)
      local key = "d" .. i
      c:icon(key .. "Ic", 12, y + 8, 22, it.icon or K.TEX.question)
      c:text(key .. "N", "[" .. (it.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(it.quality), mid = 22, w = W - 12 - 42 })
      c:itemHit(key .. "Tip", 12, y + 8, W - 24, 22, {
        slot = it.slot, k = it.k, link = it.link or (r and r.link),
        item = it.item or (r and r.item), name = it.name or (r and r.name), quality = it.quality or (r and r.quality),
      })
      local row2Y = y + 34
      local giveable = r.wname and api("ml", "inRaid", r.wname)
      local _, gw = c:button(key .. "Give", W - 12, row2Y, giveable and ("Give to " .. r.wname) or "By hand", { sm = true, right = true, variant = giveable and "pri" or "ghost",
        disabled = not giveable, onClick = function() api("ml", "give", it.k) UI.drawPopup() end })
      local rightEdge = W - 12 - gw
      if not r.looted then
        local k = it.k
        local _, cw = c:button(key .. "Change", rightEdge - 8, row2Y, "Change", { sm = true, right = true, variant = "gold",
          onClick = function()
            local row = api("loot", "row", k)
            local initNote = (row and row.note and row.note ~= "" and row.note) or ""
            chg = { k = k, note = initNote }
            ovr = nil
            K.closeMenu()
            UI.drawPopup()
          end })
        rightEdge = rightEdge - 8 - cw
      end
      local tagW = math.max(40, rightEdge - 10 - 42)
      c:text(key .. "Tag", decidedSummary(r), 42, row2Y, { size = 12, color = "ink3", mid = 22, w = tagW })
      if not giveable then c.w[key .. "Give"]:SetScript("OnClick", nil) end
      c:hline(key .. "Line", 0, y + 63, W)
      y = y + 64
    end
  end
  UI.dialogOpen = false
  local ovEnd
  if st and not chgItem then
    ovEnd = drawOverride(st, math.max(46, math.min(90, y - 280)), y)
  else
    pop.dc:begin()
    pop.dc:finish()
  end
  if ovEnd and ovEnd + 12 > y then
    y = ovEnd + 12
    if pop.dc.w.veil then pop.dc.w.veil:SetHeight(y) end
  end
  c:rect("bg", 0, 0, W, y, "bg", 1, "BACKGROUND", -8)
  c:finish()
  pop:SetHeight(y)
  local e = pop.ec
  e:begin()
  e:box("frame", 0, 0, W, y, nil, "edge", { layer = "OVERLAY" })
  e:box("outer", -1, -1, W + 2, y + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
  e:finish()
end
function UI.popupSelect(k) sel = k ovr = nil chg = nil UI.drawPopup() end
function UI.popupOverride(k) sel = k ovr = { k = k, reason = "" } chg = nil UI.drawPopup() end

function UI.showPopup()
  if not api("loot", "popupState") then if pop then pop:Hide() end return end
  build()
  dock()
  pop:Show()
  lootPopWasOpen = true
  UI.drawPopup()
end

-- ---------------------------------------------------------------- in-bag decision & ready-to-trade dialog
local function ensureTicker()
  local any = api("ml", "myPrompt") ~= nil or api("ml", "openPrompt") ~= nil or (bagPop ~= nil and bagPop:IsShown())
  if any and not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(1, function()
      api("ml", "expirePrompts")
      UI.drawPrompt()
      if pop and pop:IsShown() then UI.drawPopup() end
      if bagPop and bagPop:IsShown() then UI.drawBagQueue() end
    end)
  elseif not any and ticker then
    ticker:Cancel()
    ticker = nil
  end
end

local function saveBagPoint()
  if not (bagPop and bagPop.GetPoint) then return end
  local ok, p, rel, rp2, x, y = pcall(bagPop.GetPoint, bagPop, 1)
  if ok and p then bagSavedPoint = { p, rel, rp2, x, y } end
end

local function isTradeFrameShown()
  local tf = _G.TradeFrame
  if not (tf and tf.IsShown) then return false end
  local ok, shown = pcall(tf.IsShown, tf)
  return ok and shown == true
end

local function dockBagToTrade()
  if not (bagPop and bagPop:IsShown()) then return end
  if not isTradeFrameShown() then return end
  if not bagDockedToTrade then saveBagPoint() end
  bagDockedToTrade = true
  bagPop:ClearAllPoints()
  bagPop:SetPoint("TOPLEFT", _G.TradeFrame, "TOPRIGHT", 16, 0)
end

local function undockBagFromTrade()
  if not bagDockedToTrade then return end
  bagDockedToTrade = false
  if not bagPop then bagSavedPoint = nil return end
  bagPop:ClearAllPoints()
  if bagSavedPoint and bagSavedPoint[1] then
    bagPop:SetPoint(bagSavedPoint[1], bagSavedPoint[2] or UIParent, bagSavedPoint[3] or bagSavedPoint[1], bagSavedPoint[4] or 0, bagSavedPoint[5] or 0)
  else
    bagPop:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
  end
  bagSavedPoint = nil
end

local function hookTradeFrame()
  local tf = _G.TradeFrame
  if tradeFrameHooked or not (tf and tf.HookScript) then return end
  tradeFrameHooked = true
  pcall(tf.HookScript, tf, "OnShow", function() dockBagToTrade() end)
  pcall(tf.HookScript, tf, "OnHide", function() undockBagFromTrade() end)
end

local function buildBagPopup()
  if bagPop then return bagPop end
  bagPop = CreateFrame("Frame", ADDON .. "BagLootFrame", UIParent)
  bagPop:SetFrameStrata("DIALOG")
  bagPop:SetFrameLevel(60)
  bagPop:EnableMouse(true)
  bagPop:SetMovable(true)
  if bagPop.SetClampedToScreen then bagPop:SetClampedToScreen(true) end
  bagPop:RegisterForDrag("LeftButton")
  bagPop:SetScript("OnDragStart", function(self)
    bagDockedToTrade = false
    bagSavedPoint = nil
    self:StartMoving()
  end)
  bagPop:SetScript("OnDragStop", bagPop.StopMovingOrSizing)
  bagPop:SetSize(BW, 120)
  bagPop:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
  bagPop:Hide()
  bagPop:SetScript("OnHide", function(self) K.hideTipFor(self) K.closeMenu() undockBagFromTrade() ensureTicker() end)
  bagPop.c = K.canvas(bagPop)
  bagPop.dlg = CreateFrame("Frame", nil, bagPop)
  bagPop.dlg:SetAllPoints(bagPop)
  bagPop.dlg:SetFrameLevel(bagPop:GetFrameLevel() + 20)
  bagPop.dc = K.canvas(bagPop.dlg)
  bagPop.edge = CreateFrame("Frame", nil, bagPop)
  bagPop.edge:SetAllPoints(bagPop)
  bagPop.edge:SetFrameLevel(bagPop:GetFrameLevel() + 30)
  bagPop.ec = K.canvas(bagPop.edge)
  if type(UISpecialFrames) == "table" then tinsert(UISpecialFrames, bagPop:GetName()) end
  UI.bagPopup = bagPop
  return bagPop
end

local function bagBadgeInfo(entry)
  if entry and entry.isBoP then
    local rem = api("loot", "bagBoPTimeLeft", entry)
    if rem and rem > 0 then
      local h = math.floor(rem / 3600)
      local m = math.floor((rem % 3600) / 60)
      return rem < 1800 and "warn" or "gold", ("In your bags · %dh %dm left to trade"):format(h, m)
    end
    return "bad", "Trade window expired"
  end
  return "mute", "In your bags"
end

local function drawBagItem(c, st, entry, y)
  local r = st and st.row
  local icon = (entry and (entry.icon or entry.texture)) or (r and r.icon) or K.TEX.question
  local name = (entry and entry.itemName) or (r and r.name) or "?"
  local quality = (entry and entry.quality) or (r and r.quality) or 4
  c:icon("itIc", 12, y + 10, 34, icon)
  local p = st and st.prompt
  local chipW = 0
  if p then
    _, chipW = c:chip("promptChip", BW - 12, y + 10, "warn", "Prompt open · " .. mmss(left(p.endsAt)), { right = true, mid = 20 })
  elseif st and st.last and not st.last.open and not st.confirm then
    _, chipW = c:chip("promptChip", BW - 12, y + 10, "warn", "Prompt closed", { right = true, mid = 20 })
  end
  local bTone, bText = bagBadgeInfo(entry)
  local badgeY = chipW > 0 and (y + 30) or (y + 10)
  local badgeMid = chipW > 0 and 20 or 34
  local _, badgeW = c:chip("bagBadge", BW - 12, badgeY, bTone, bText, { right = true, mid = badgeMid })
  local rightBlock = chipW > 0 and (chipW + 10) or (badgeW + 10)
  local nameW = math.max(60, BW - 12 - rightBlock - 56)
  c:text("itN", "[" .. name .. "]", 56, y + 10, { size = 14, color = K.qualityHex(quality), w = nameW })
  local bindStr = st and bindText(st) or (entry.isBoP and "Binds when picked up" or "Does not bind on pickup")
  local bindW = math.max(60, BW - 12 - badgeW - 10 - 56)
  c:text("itBind", bindStr, 56, y + 30, { size = 12, color = "ink3", mid = 20, w = bindW })
  c:itemHit("itTip", 12, y + 10, 44 + nameW, 34, {
    k = entry and entry.rowKey, inBag = true,
    link = (entry and entry.itemLink) or (r and r.link),
    item = (entry and entry.itemId) or (r and r.item),
    name = name, quality = quality,
  })
  return y + 58
end

local function recoverableMeta(cand)
  local parts = {}
  if cand.boss and cand.boss ~= "" then parts[#parts + 1] = cand.boss end
  if cand.tradedFrom and cand.tradedFrom ~= "" then
    parts[#parts + 1] = "Traded by " .. cand.tradedFrom
  elseif cand.source == "self-loot" then
    parts[#parts + 1] = "Looted before Master Loot"
  elseif cand.source == "bag-bop-timer" then
    parts[#parts + 1] = "Tradeable in your bags"
  end
  if cand.isBoP and cand.timeLeftText then
    parts[#parts + 1] = cand.timeLeftText .. " left to trade"
  end
  return table.concat(parts, " · ")
end

local function drawRecoverableSection(c, recoverable, y, iw, isTop)
  if not recoverable or #recoverable == 0 then return y end
  if not isTop then
    c:rect("recTop", 0, y, BW, 2, "edge2", 1, "BACKGROUND", 2)
    y = y + 10
  else
    y = y + 10
  end
  local gateOk, gateWhy = api("loot", "gate")
  if not gateOk then
    local head = gateWhy == "no-master" and "Switch to Master Loot to add these items."
      or (gateWhy == "not-ml" and "Only the master looter can add these items."
      or "Boss loot in your bags.")
    local sub = gateWhy == "no-master"
      and "Once loot method is Master Loot and you are the master looter, add them to run wishlist rolls, MS / OS rolls and trades."
      or "You must be the master looter in a scheduled guild raid to add items to the loot queue."
    local _, bh = c:banner("recGate", 12, y, iw, "info", head, sub)
    y = y + bh + 10
  end
  local _, allW = c:button("recAddAll", BW - 12, y, "Add all to queue", {
    variant = gateOk and "pri" or "ghost",
    sm = true,
    right = true,
    mid = 26,
    disabled = not gateOk,
    onClick = function()
      api("loot", "queueAllBagItems")
      UI.drawBagQueue()
    end,
  })
  c:text("recSec", "BOSS LOOT IN YOUR BAGS", 12, y, { size = 10.5, color = "gold", mid = 26, w = math.max(80, iw - allW - 10) })
  y = y + 30
  c:hline("recSecLine", 12, y, iw)
  y = y + 2
  for i, cand in ipairs(recoverable) do
    local key = "br" .. i
    local cid = cand.id
    c:icon(key .. "Ic", 12, y + 8, 22, cand.icon or K.TEX.question)
    local _, xw = c:button(key .. "Dismiss", BW - 12, y + 8, "x", {
      variant = "ghost",
      w = 22,
      h = 22,
      right = true,
      close = true,
      onClick = function()
        api("loot", "dismissBagCandidate", cid)
        UI.drawBagQueue()
      end,
    })
    local _, aw = c:button(key .. "Add", BW - 12 - xw - 6, y + 8, "Add", {
      variant = gateOk and "pri" or "ghost",
      sm = true,
      right = true,
      disabled = not gateOk,
      onClick = function()
        api("loot", "queueBagItem", cid)
        UI.drawBagQueue()
      end,
    })
    local rightEdge = BW - 12 - xw - 6 - aw - 10
    local nameW = math.max(60, rightEdge - 42)
    c:text(key .. "N", "[" .. (cand.itemName or "?") .. "]", 42, y + 6, { size = 13, color = K.qualityHex(cand.quality), mid = 22, w = nameW })
    local meta = recoverableMeta(cand)
    local metaH = 0
    if meta ~= "" then
      local mf = c:text(key .. "Meta", meta, 42, y + 28, { size = 11.5, color = "ink3", w = iw - 30, wrap = true })
      metaH = math.ceil(mf:GetHeight())
    end
    local rowH = math.max(46, 30 + metaH + 6)
    c:itemHit(key .. "Tip", 12, y + 6, 30 + nameW, rowH - 10, {
      inBag = true,
      link = cand.itemLink,
      item = cand.itemId,
      name = cand.itemName,
      quality = cand.quality,
    })
    c:hline(key .. "Line", 0, y + rowH - 1, BW)
    y = y + rowH
  end
  return y
end

local function drawBagDecide(c, pending, decided, recoverable, y, iw)
  if K.missingWishlistsInRaid() then
    local _, wh = c:banner("wlWarn", 12, y + 8, iw, "warn", K.MISSING_WISHLIST_WARN, nil)
    y = y + wh + 8
  end
  local cur
  for _, e in ipairs(pending) do if e.id == bagSel then cur = e break end end
  cur = cur or pending[1]
  local st = cur and cur.rowKey and api("ml", "state", cur.rowKey)
  local ctx = {
    mode = "bag",
    W = BW,
    redraw = UI.drawBagQueue,
    onOverride = function(k) bagOvr = { k = k, reason = "" } UI.drawBagQueue() end,
  }
  local recDrawnAtTop = false
  if cur then
    if st and st.confirmNotice and st.confirmNotice.kind == "passed" then
      y = drawPassNoticeBanner(c, st.confirmNotice, y, iw, "passBan")
    end
    y = drawBagItem(c, st, cur, y)
    if st then
      if st.confirm then
        y = drawConfirmPending(c, st, y, iw, BW, ctx)
      elseif st.council then
        y = drawCouncil(c, st, y, iw, ctx)
        y = drawBankDE(c, st, y, iw, ctx)
      else
        if st.prompt or (st.last and not st.last.open and st.last.kind == "R" and st.allPassed) then
          y = drawRound(c, st, st.prompt or st.last, y, iw, BW, ctx)
        elseif st.top then
          y = drawLine(c, st, y, iw, ctx)
        else
          local bold = st.data and "No raid member here has this on a locked list." or "No wishlist data."
          local rest = st.data and "There is no rank to roll for." or "Nobody is in line, so the item goes to MS / OS, the bank or the enchanter."
          if st.nobody then bold, rest = "Nobody rolled.", "Bank it (bind on equip only) or disenchant it." end
          local _, h = c:banner("noLine", 12, y, iw, "info", bold, rest)
          y = y + h + 12
        end
        y = drawMsOs(c, st, y, iw, ctx)
        y = drawBankDE(c, st, y, iw, ctx)
      end
    else
      local _, h = c:banner("noRow", 12, y, iw, "info", "Held in your bags.", "Open the loot tracker to assign a destination.")
      y = y + h + 12
      c:button("tracker", BW - 12, y, "Open loot tracker", { variant = "link", right = true, size = 12.5, onClick = function() UI.show("loot") end })
      y = y + 32
    end
  elseif #(recoverable or {}) > 0 then
    y = drawRecoverableSection(c, recoverable, y, iw, true)
    recDrawnAtTop = true
  elseif #decided > 0 then
    local _, h = c:banner("allDone", 12, y + 10, iw, "ok", "All held items decided.", "Switch to Ready to trade to hand them out.",
      { action = "Ready to trade", onAction = function() bagTab = "trade" UI.drawBagQueue() end })
    y = y + h + 18
  else
    local _, h = c:banner("bagEmpty", 12, y + 10, iw, "info", "No items waiting in your bags.",
      "Use Loot to me or Loot all to me when looting a boss to hold items here and decide later.")
    y = y + h + 18
  end

  local otherPending = {}
  for _, e in ipairs(pending) do if e ~= cur then otherPending[#otherPending + 1] = e end end
  if #otherPending > 0 or #decided > 0 then
    c:rect("queueTop", 0, y, BW, 2, "edge2", 1, "BACKGROUND", 2)
    y = y + 10
    y = c:sec("alsoSec", 12, y, iw, "Also in your bags")
    for i, e in ipairs(otherPending) do
      local qst = e.rowKey and api("ml", "state", e.rowKey)
      local key = "bq" .. i
      local eid = e.id
      if qst and qst.confirm then
        y = drawConfirmQueueRow(c, key, qst, {
          icon = e.icon or e.texture, name = e.itemName, quality = e.quality,
          link = e.itemLink, item = e.itemId,
        }, y, BW, true, function() bagSel = eid bagOvr = nil UI.drawBagQueue() end, UI.drawBagQueue)
      else
        c:icon(key .. "Ic", 12, y + 8, 22, e.icon or e.texture or K.TEX.question)
        local _, ow = c:button(key .. "Open", BW - 12, y + 6, "Open", { sm = true, right = true, onClick = function() bagSel = eid bagOvr = nil UI.drawBagQueue() end })
        local tagX = BW - 12 - ow - 8
        local tagText = (st and st.confirm) and "Needs a decision" or (qst and queueTag(qst) or "In your bags")
        local tagFs = c:text(key .. "Tag", tagText, tagX, y + 8, { size = 12, color = "ink3", right = true, mid = 22 })
        local tw = math.ceil(tagFs:GetStringWidth())
        local nameW = math.max(60, tagX - tw - 10 - 42)
        c:text(key .. "N", "[" .. (e.itemName or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(e.quality), mid = 22, w = nameW })
        c:itemHit(key .. "Tip", 12, y + 8, 30 + nameW, 22, {
          k = e.rowKey, inBag = true, link = e.itemLink, item = e.itemId, name = e.itemName, quality = e.quality,
        })
        c:hline(key .. "Line", 0, y + 37, BW)
        y = y + 38
      end
    end
    for i, e in ipairs(decided) do
      local key = "bd" .. i
      c:icon(key .. "Ic", 12, y + 8, 22, e.icon or e.texture or K.TEX.question)
      local _, cw = c:chip(key .. "Chip", BW - 12, y + 8, "gold", "Ready to trade", { right = true, mid = 22 })
      c:hit(key .. "Hit", BW - 12 - cw, y + 6, cw, 26, function() bagTab = "trade" UI.drawBagQueue() end)
      local who = e.recipientName
      local sub = (who and K.paint(K.classHex(e.recipientClass), who) or (e.destinationKind == "bank" and "Bank" or "Disenchant"))
        .. (e.decisionLabel and (" · " .. e.decisionLabel) or "")
      local subX = BW - 12 - cw - 8
      local subFs = c:text(key .. "Sub", sub, subX, y + 8, { size = 12, color = "ink3", right = true, mid = 22 })
      local sw = math.ceil(subFs:GetStringWidth())
      local nameW = math.max(60, subX - sw - 10 - 42)
      c:text(key .. "N", "[" .. (e.itemName or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(e.quality), mid = 22, w = nameW })
      c:itemHit(key .. "Tip", 12, y + 8, 30 + nameW, 22, {
        k = e.rowKey, inBag = true, link = e.itemLink, item = e.itemId, name = e.itemName, quality = e.quality,
      })
      c:hline(key .. "Line", 0, y + 37, BW)
      y = y + 38
    end
  end
  if not recDrawnAtTop and #(recoverable or {}) > 0 then
    y = drawRecoverableSection(c, recoverable, y, iw, false)
  end
  return y, st
end

local function drawBagTrade(c, y, iw)
  y = y + 10
  local tst = api("loot", "tradeState")
  local direct = api("ml", "directNotice")
  if tst and tst.statusText then
    local _, bh = c:banner("trConfirm", 12, y, iw, "ok", tst.statusText, nil)
    y = y + bh + 10
  elseif direct and direct.isBag then
    local wStr = K.paint(K.classHex(direct.winnerClass), direct.winner)
    local _, bh = c:banner("trDirect", 12, y, iw, "ok", "Awarded directly to " .. wStr .. ".",
      wStr .. " doesn't have " .. addonLabel() .. ". No confirmation popup was sent.")
    y = y + bh + 10
  end
  local groups = api("loot", "readyToTradeGroups") or {}
  if #groups == 0 then
    local _, bh = c:banner("trEmpty", 12, y, iw, "info", "Nothing ready to trade.",
      "Items you decide for another player appear here grouped by recipient.")
    return y + bh + 14
  end
  for gi, g in ipairs(groups) do
    local key = "tr" .. gi
    local cardX, cardY, cardW = 12, y, iw
    local ix, cardIw = cardX + 10, cardW - 20
    local hy = cardY + 6
    local nx = ix
    if g.recipientName then
      c:classIcon(key .. "CI", nx, hy + 6, 16, g.recipientClass)
      local nf = c:text(key .. "Name", g.recipientName, nx + 22, hy, { size = 13.5, color = K.classHex(g.recipientClass), mid = 28 })
      nx = nx + 22 + math.ceil(nf:GetStringWidth()) + 8
    else
      local isBank = g.destinationKinds and g.destinationKinds.bank
      c:icon(key .. "CI", nx, hy + 6, 16, isBank and K.TEX.coin or K.TEX.disenchant)
      local nf = c:text(key .. "Name", isBank and "Guild bank" or "Disenchant", nx + 22, hy, { size = 13.5, color = "ink2", mid = 28 })
      nx = nx + 22 + math.ceil(nf:GetStringWidth()) + 8
    end
    if g.destinationKinds and g.destinationKinds.bank then
      local _, cw = c:chip(key .. "BankTag", nx, hy, "mute", "Bank", { mid = 28 })
      nx = nx + cw + 6
    end
    if g.destinationKinds and g.destinationKinds.disenchant then
      local _, cw = c:chip(key .. "DETag", nx, hy, "mute", "Disenchant", { mid = 28 })
      nx = nx + cw + 6
    end
    if #g.items > 6 then
      local cf = c:text(key .. "Cap", ("(%d · 6 per trade)"):format(#g.items), nx, hy, { size = 11.5, color = "ink3", mid = 28 })
      nx = nx + math.ceil(cf:GetStringWidth()) + 6
    end
    local ts = api("loot", "tradeStatus", g.recipientName) or { canTrade = false, text = "Out of range · move closer to trade" }
    local recip = g.recipientName
    local _, bw = c:button(key .. "Btn", ix + cardIw, hy, "Trade", {
      variant = ts.canTrade and "pri" or "ghost",
      sm = true,
      right = true,
      mid = 28,
      disabled = not ts.canTrade,
      onClick = function()
        api("loot", "initiateTrade", recip)
        UI.drawBagQueue()
      end,
    })
    local ry = hy + 30
    if not ts.canTrade and ts.text then
      local stProbe = c:text(key .. "St", ts.text, ix + cardIw - bw - 10, hy, { size = 11.5, color = "ink3", right = true, mid = 28 })
      local stW = math.ceil(stProbe:GetStringWidth())
      if nx + 8 + stW > ix + cardIw - bw - 10 then
        -- Doesn't fit beside the recipient header: place cleanly on a sub-line below the header.
        c:text(key .. "St", ts.text, ix, ry, { size = 11.5, color = "ink3", w = cardIw })
        ry = ry + 18
      end
    end
    for ii, e in ipairs(g.items) do
      local ikey = key .. "I" .. ii
      c:hline(ikey .. "Line", cardX + 1, ry, cardW - 2)
      ry = ry + 1
      c:icon(ikey .. "Ic", ix, ry + 6, 18, e.icon or e.texture or K.TEX.question)
      local decW = 0
      if e.decisionLabel and e.decisionLabel ~= "" then
        local dfs = c:text(ikey .. "Dec", e.decisionLabel, ix + cardIw, ry, { size = 11.5, color = "ink3", right = true, mid = 30 })
        decW = math.ceil(dfs:GetStringWidth()) + 10
      end
      local nameW = math.max(60, cardIw - decW - 24)
      c:text(ikey .. "N", "[" .. (e.itemName or "?") .. "]", ix + 24, ry, { size = 12.5, color = K.qualityHex(e.quality), mid = 30, w = nameW })
      c:itemHit(ikey .. "Tip", ix, ry, 24 + nameW, 30, {
        k = e.rowKey, inBag = true, link = e.itemLink, item = e.itemId, name = e.itemName, quality = e.quality,
      })
      ry = ry + 30
      if e.directNoAddon then
        local noteStr
        if e.directPassedFrom then
          noteStr = K.paint(K.classHex(e.directPassedClass), e.directPassedFrom)
            .. (" passed at rank %d. Awarded directly · no addon"):format(e.directPassedRank or 0)
        else
          noteStr = "Awarded directly · no addon"
        end
        local nh = wrapText(c, ikey .. "Note", noteStr, ix + 24, ry - 2, cardIw - 24, { size = 12, narrow = true, color = "ink3" })
        ry = ry + nh + 6
      end
    end
    local cardH = (ry + 4) - cardY
    c:box(key .. "Box", cardX, cardY, cardW, cardH, "bg2", "line", { sub = -6 })
    y = cardY + cardH + 10
  end
  return y
end

function UI.drawBagQueue()
  if not bagPop or not bagPop:IsShown() then return end
  local pending = api("loot", "bagQueue", "pending") or {}
  local decided = api("loot", "bagQueue", "decided") or {}
  local recoverable = api("loot", "recoverableBagItems") or {}
  if #pending + #decided + #recoverable > 0 then
    bagPopHadItems = true
  elseif bagPopHadItems then
    bagPopHadItems = false
    bagOvr = nil
    bagPop:Hide()
    return
  end
  scale(bagPop)
  local c = bagPop.c
  c:begin()
  local iw = BW - 24
  if #pending > 0 or #recoverable > 0 then
    manualEmptyDecide = false
  elseif #decided > 0 and bagTab == "decide" and not manualEmptyDecide then
    bagTab = "trade"
  end
  bagTab = bagTab or ((#pending > 0 or #recoverable > 0) and "decide" or (#decided > 0 and "trade" or "decide"))

  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:text("title", "Loot in your bags", 38, 10, { size = 14, color = "gold", mid = 20 })
  c:button("close", BW - 12, 9, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() bagPop:Hide() end })
  c:hline("titleLine", 0, 40, BW)

  -- Tabs: "Decide · N" and "Ready to trade · M"
  local tabs = {
    { id = "decide", label = ("Decide · %d"):format(#pending) },
    { id = "trade", label = ("Ready to trade · %d"):format(#decided) },
  }
  local tx = 12
  for i, t in ipairs(tabs) do
    local on = bagTab == t.id
    local key = "tab" .. (t.id == "decide" and "Decide" or "Trade")
    local fs = c:text(key, t.label, tx + 10, 48, { size = 13, color = on and "gold" or "ink2" })
    local tw = math.ceil(fs:GetStringWidth()) + 20
    if on then c:rect(key .. "Bar", tx, 73, tw, 2, "gold", 1, "BORDER", 2) end
    local tid = t.id
    c:hit(key .. "Hit", tx, 41, tw, 34, function()
      bagTab = tid
      manualEmptyDecide = (tid == "decide" and #pending == 0 and #recoverable == 0 and #decided > 0)
      bagOvr = nil
      UI.drawBagQueue()
    end)
    tx = tx + tw + 8
  end
  c:hline("tabLine", 0, 75, BW)

  local y = 76
  local st
  if bagTab == "trade" then
    y = drawBagTrade(c, y, iw)
  else
    y, st = drawBagDecide(c, pending, decided, recoverable, y, iw)
  end

  local ovEnd
  if bagTab == "decide" and st and bagOvr and bagOvr.k == st.k then
    ovEnd = drawOverrideModal(bagPop, bagOvr, function() bagOvr = nil end, UI.drawBagQueue, BW, st, math.max(80, math.min(110, y - 280)), y)
  else
    bagPop.dc:begin()
    bagPop.dc:finish()
  end
  if ovEnd and ovEnd + 12 > y then
    y = ovEnd + 12
    if bagPop.dc.w.veil then bagPop.dc.w.veil:SetHeight(y) end
  end
  c:rect("bg", 0, 0, BW, y, "bg", 1, "BACKGROUND", -8)
  c:finish()
  bagPop:SetHeight(y)
  local e = bagPop.ec
  e:begin()
  e:box("frame", 0, 0, BW, y, nil, "edge", { layer = "OVERLAY" })
  e:box("outer", -1, -1, BW + 2, y + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
  e:finish()
end

function UI.showBagQueue(tab)
  buildBagPopup()
  local counts = api("loot", "bagCounts") or { pending = 0, decided = 0 }
  local rec = api("loot", "recoverableBagItems") or {}
  bagPopHadItems = ((counts.pending or 0) + (counts.decided or 0) + #rec) > 0
  if tab == "decide" or tab == "trade" then
    bagTab = tab
    manualEmptyDecide = (tab == "decide" and (counts.pending or 0) == 0 and #rec == 0 and (counts.decided or 0) > 0)
  else
    bagTab = ((counts.pending or 0) > 0 or #rec > 0) and "decide" or ((counts.decided or 0) > 0 and "trade" or "decide")
    manualEmptyDecide = false
  end
  bagOvr = nil
  msosErr = nil
  bagPop:Show()
  hookTradeFrame()
  dockBagToTrade()
  UI.drawBagQueue()
  ensureTicker()
  return bagPop
end
function UI.hideBagQueue() if bagPop then bagPop:Hide() end end
function UI.bagSelect(id) bagSel = id bagTab = "decide" bagOvr = nil UI.drawBagQueue() end

-- ---------------------------------------------------------------- raider roll prompt (e-raider, d2-raider, d2-raider-min)
local function buildPrompt()
  if rp then return rp end
  rp = CreateFrame("Frame", ADDON .. "RollPrompt", UIParent)
  rp:SetFrameStrata("FULLSCREEN_DIALOG")
  rp:SetFrameLevel(20)
  rp:EnableMouse(true)
  rp:SetMovable(true)
  if rp.SetClampedToScreen then rp:SetClampedToScreen(true) end
  rp:RegisterForDrag("LeftButton")
  rp:SetScript("OnDragStart", function(self) rpMoved = true self:StartMoving() end)
  rp:SetScript("OnDragStop", rp.StopMovingOrSizing)
  rp:SetSize(RW, 100)
  rp:Hide()
  rp:SetScript("OnHide", function(self) K.hideTipFor(self) end)
  rp.c = K.canvas(rp)
  UI.rollPrompt = rp
  return rp
end
local TAG = { R = "ONLY RAIDERS LISTED FOR THIS ITEM", B = "EVERY RAIDER", M = "TIED RAIDERS", O = "TIED RAIDERS" }
local function itemName(p) return p.iname or (ns.getItemInfo and select(1, ns.getItemInfo(p.item))) or ("Item " .. tostring(p.item)) end
local function itemIcon(p) local ic = ns.getItemInfo and select(10, ns.getItemInfo(p.item)) return ic or K.TEX.question end
local function itemQuality(p) return (ns.getItemInfo and select(3, ns.getItemInfo(p.item))) or 4 end
local function answered(p)
  if p.answered == "pass" then return "you passed" end
  if p.myRoll then return ("you rolled %s %d"):format(p.myRoll.kind == "Roll" and "" or p.myRoll.kind, p.myRoll.roll):gsub("rolled  ", "rolled ") end
  if p.answered then return "your roll is on its way" end
end

local function drawMinimized(c, p)
  local w = 380
  rp:SetWidth(w)
  c:icon("mIc", 10, 8, 28, itemIcon(p))
  local kind = p.kind == "R" and ("Rank " .. tostring(p.rank)) or (p.kind == "B" and "MS / OS" or (p.kind == "M" and "MS tie" or "OS tie"))
  local a = answered(p)
  local nm = c:text("mN", "[" .. itemName(p) .. "]", 48, 8, { size = 12.5, color = K.qualityHex(itemQuality(p)), w = 150 })
  local nw = math.min(150, math.ceil(nm:GetStringWidth()))
  nm:SetWidth(nw)
  c:itemHit("mTip", 10, 8, 38 + nw, 28, {
    link = p.link, item = p.item, name = itemName(p), quality = itemQuality(p),
  })
  -- up to the restore button (26 wide, 10 from the edge, 6 apart); the kind goes when the answer doesn't fit beside it
  -- (the answer says it anyway)
  local sw = w - 10 - 26 - 6 - 48 - nw
  local sub = c:text("mS", " · " .. kind .. (a and (" · " .. a) or ""), 48 + nw, 9, { size = 11, color = "ink3" })
  if a and sub:GetStringWidth() > sw then sub:SetText(" · " .. a) end
  sub:SetWidth(sw)
  local l = left(p.endsAt)
  local bw = w - 48 - 44 - 56
  c:rect("mT", 48, 30, bw, 5, "muteBg", 1, "BORDER", 0)
  c:rect("mF", 48, 30, math.max(1, math.floor(bw * math.min(1, l / math.max(1, p.secs)))), 5, l <= 8 and "warn" or "gold", 1, "BORDER", 1)
  c:text("mL", mmss(l), 48 + bw + 50, 24, { size = 14, color = "gold", right = true })
  c:button("restore", w - 10, 12, "^", { variant = "ghost", w = 26, h = 26, right = true, onClick = function() api("ml", "minimize", p.id, false) end })
  return 46
end

local function drawPrompt(c, p)
  rp:SetWidth(RW)
  local iw = RW - 24
  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:text("title", "Roll for loot", 38, 10, { size = 14, color = "gold", mid = 20 })
  local _, mw = c:button("minimize", RW - 12, 9, "_", { variant = "ghost", w = 26, h = 24, right = true, onClick = function() api("ml", "minimize", p.id, true) end })
  c:chip("tag", RW - 12 - mw - 8, 10, "mute", TAG[p.kind] or "", { right = true, mid = 20 })
  c:hline("titleLine", 0, 42, RW)
  local y = 54
  c:icon("ic", 12, y, 34, itemIcon(p))
  c:text("item", "[" .. itemName(p) .. "]", 56, y, { size = 14, color = K.qualityHex(itemQuality(p)), mid = 34, w = iw - 44 })
  c:itemHit("itemTip", 12, y, iw, 34, {
    link = p.link, item = p.item, name = itemName(p), quality = itemQuality(p),
  })
  y = y + 42
  local bind = p.kind ~= "R" and api("ml", "bindLabel", p.item)
  if p.kind ~= "R" and bind ~= nil then
    c:text("bind", bind, 12, y - 4, { size = 12, color = "ink3" })
    y = y + 16
  end
  local me = (ns.usableStr and UnitName and ns.usableStr(UnitName("player"))) or (UnitName and UnitName("player")) or "You"
  local body
  if p.kind == "R" then
    local others = {}
    local meKey = nkey(me)
    for _, n in ipairs(p.names) do if nkey(n) ~= meKey then others[#others + 1] = n end end
    body = ("%s, this is %s on your wishlist."):format(me, K.paint("gold", "rank " .. tostring(p.rank)))
    if #others > 0 then body = body .. (" You're tied with %s."):format(joinNames(others)) end
  elseif p.kind == "B" then body = "The master looter asks for MS / OS rolls."
  else body = ("You tied for the top %s roll. Roll again: %s only."):format(p.kind == "M" and "MS" or "OS", p.kind == "M" and "MS" or "OS") end
  y = y + wrapText(c, "body", body, 12, y, iw, { size = 13, narrow = false, color = "ink2" }) + 10
  y = y + timeline(c, "tl", 12, y, iw, p.endsAt, p.secs) + 12
  local done = p.answered ~= nil
  local bx = 12
  local function b(key, text, variant, what)
    local _, w = c:button(key, bx, y, text, { variant = variant, disabled = done, h = 30, onClick = function()
      api("ml", "answer", p.id, what)
      UI.drawPrompt()
    end })
    bx = bx + w + 8
  end
  if p.kind == "R" then b("roll", "Roll (/roll)", "pri", "roll")
  else
    if p.kind ~= "O" then b("ms", "MS (/roll 100)", "pri", "ms") end
    if p.kind ~= "M" then b("os", "OS (/roll 99)", p.kind == "O" and "pri" or "default", "os") end
  end
  b("pass", "Pass", "ghost", "pass")
  local a = answered(p)
  if a then c:text("answered", (a:gsub("^%l", string.upper)) .. ".", bx + 6, y, { size = 12.5, color = "ok", mid = 30 }) end
  y = y + 40
  local help
  if p.kind == "R" then
    help = "No answer by the end counts as Pass. If everyone listed passes, the master looter can open an MS / OS roll. You can minimize this window but not close it."
  else
    help = "MS: your main spec. OS: off spec or a second set. Any MS roll beats every OS roll. Your roll is read from raid chat. No answer counts as Pass. You can minimize this window but not close it."
  end
  y = y + wrapText(c, "help", help, 12, y, iw) + 12
  return y
end

function UI.drawPrompt()
  local p = api("ml", "myPrompt")
  local top = 120
  if p then
    buildPrompt()
    scale(rp)
    local c = rp.c
    c:begin()
    local h = p.min and drawMinimized(c, p) or drawPrompt(c, p)
    c:rect("bg", 0, 0, rp:GetWidth(), h, "bg", 1, "BACKGROUND", -8)
    c:box("frame", 0, 0, rp:GetWidth(), h, nil, "edge", { layer = "OVERLAY" })
    c:box("outer", -1, -1, rp:GetWidth() + 2, h + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
    c:finish()
    rp:SetHeight(h)
    if not rpMoved then
      rp:ClearAllPoints()
      rp:SetPoint("TOP", UIParent, "TOP", 0, -top)
    end
    rp:Show()
  elseif rp then
    rp:Hide()
  end
  ensureTicker()
end

-- ---------------------------------------------------------------- winner wishlist award confirmation popup (BLO-138)
local function buildConfirmPopup()
  if cfPop then return cfPop end
  cfPop = CreateFrame("Frame", ADDON .. "ConfirmPrompt", UIParent)
  cfPop:SetFrameStrata("FULLSCREEN_DIALOG")
  cfPop:SetFrameLevel(25)
  cfPop:EnableMouse(true)
  cfPop:SetMovable(true)
  if cfPop.SetClampedToScreen then cfPop:SetClampedToScreen(true) end
  cfPop:RegisterForDrag("LeftButton")
  cfPop:SetScript("OnDragStart", function(self) cfMoved = true self:StartMoving() end)
  cfPop:SetScript("OnDragStop", cfPop.StopMovingOrSizing)
  cfPop:SetSize(RW, 120)
  cfPop:Hide()
  cfPop:SetScript("OnHide", function(self) K.hideTipFor(self) end)
  cfPop.c = K.canvas(cfPop)
  UI.confirmPrompt = cfPop
  return cfPop
end

local function drawConfirmMinimized(c, cf)
  local w = 380
  cfPop:SetWidth(w)
  c:icon("cmIc", 10, 8, 28, itemIcon(cf))
  local nm = c:text("cmN", "[" .. itemName(cf) .. "]", 48, 8, { size = 12.5, color = K.qualityHex(itemQuality(cf)), w = 170 })
  local nw = math.min(170, math.ceil(nm:GetStringWidth()))
  nm:SetWidth(nw)
  c:itemHit("cmTip", 10, 8, 38 + nw, 28, {
    link = cf.link, item = cf.item, name = itemName(cf), quality = itemQuality(cf),
  })
  local sw = w - 10 - 26 - 6 - 48 - nw
  c:text("cmS", " · Confirm wishlist item", 48 + nw, 9, { size = 11, color = "warn", w = math.max(40, sw) })
  c:button("cmRestore", w - 10, 10, "^", { variant = "ghost", w = 26, h = 24, right = true, onClick = function() api("ml", "minimizeConfirm", cf.id, false) end })
  return 44
end

local function drawConfirmFull(c, cf)
  cfPop:SetWidth(RW)
  local iw = RW - 24
  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:text("title", "Confirm your wishlist item", 38, 10, { size = 14, color = "gold", mid = 20 })
  c:button("minimize", RW - 12, 8, "-", { variant = "ghost", w = 26, h = 24, right = true, onClick = function() api("ml", "minimizeConfirm", cf.id, true) end })
  c:hline("titleLine", 0, 40, RW)
  local y = 54
  c:icon("ic", 12, y, 34, itemIcon(cf))
  c:text("item", "[" .. itemName(cf) .. "]", 56, y - 1, { size = 16, color = K.qualityHex(itemQuality(cf)), w = iw - 44 })
  c:text("sub", itemSubtitle(cf.item, cf.link), 56, y + 20, { size = 12, color = "ink3", w = iw - 44 })
  c:itemHit("itemTip", 12, y, iw, 36, {
    link = cf.link, item = cf.item, name = itemName(cf), quality = itemQuality(cf),
  })
  y = y + 48

  local who = cf.winner or (ns.usableStr and UnitName and ns.usableStr(UnitName("player"))) or "You"
  local whyText, detailText
  if cf.source == "NR" and cf.prevWinner then
    whyText = ("%s, you are next for this item."):format(who)
    local prev = K.paint(K.classHex(cf.prevClass), cf.prevWinner)
    detailText = ("%s passed. You were the next-highest roller at wishlist rank %d (roll %d)."):format(prev, cf.rank or 0, cf.roll or 0)
  elseif cf.source == "NK" and cf.prevWinner then
    whyText = ("%s, you are next for this item."):format(who)
    local prev = K.paint(K.classHex(cf.prevClass), cf.prevWinner)
    detailText = ("%s passed at rank %d. You have the next open wishlist rank (%d)."):format(prev, cf.prevRank or 0, cf.rank or 0)
  elseif cf.source == "R" and cf.roll then
    whyText = ("%s, you won the roll-off."):format(who)
    detailText = ("Wishlist rank %d · your roll %d"):format(cf.rank or 0, cf.roll)
  else
    whyText = ("%s, this is %s."):format(who, K.paint("gold", "wishlist rank " .. tostring(cf.rank or 0)))
    detailText = "You have the best open rank for this item. No roll was needed."
  end
  y = y + wrapText(c, "why", whyText, 12, y, iw, { size = 14, narrow = false, color = "ink" }) + 4
  y = y + wrapText(c, "detail", detailText, 12, y, iw, { size = 12.5, narrow = false, color = "ink2" }) + 10

  local ask1 = cf.isBag and "Choose Want it and the master looter will trade the item to you."
    or "Choose Want it and the master looter will give the item to you."
  local ask2
  if cf.nextKind == "R" and cf.nextName then
    ask2 = ("Passing sends it to %s, the next-highest roller (%d)."):format(K.paint(K.classHex(cf.nextClass), cf.nextName), cf.nextVal or 0)
  elseif cf.nextKind == "K" and cf.nextName then
    ask2 = ("Passing sends it to %s, the next wishlist rank (%d)."):format(K.paint(K.classHex(cf.nextClass), cf.nextName), cf.nextVal or 0)
  elseif cf.nextKind == "T" then
    ask2 = ("Passing opens a roll-off at wishlist rank %d (%s raiders)."):format(cf.nextVal or 0, tostring(cf.nextName or ""))
  else
    ask2 = "Passing opens MS / OS rolls, bank, or disenchant."
  end
  y = y + wrapText(c, "ask", ask1 .. "\n" .. ask2, 12, y, iw, { size = 13, narrow = false, color = "ink2" }) + 12

  local _, w1 = c:button("want", 12, y, "Want it", {
    variant = "pri", h = 30, minW = 112, onClick = function()
      api("ml", "answerConfirm", cf.id, "want")
      UI.drawConfirm()
    end,
  })
  c:button("pass", 12 + w1 + 8, y, "Pass", {
    variant = "ghost", h = 30, minW = 112, onClick = function()
      api("ml", "answerConfirm", cf.id, "pass")
      UI.drawConfirm()
    end,
  })
  y = y + 30 + 12

  c:hline("footLine", 0, y, RW)
  local fy = y + 1
  local fh = wrapText(c, "footer", "No time limit. If the master looter decides before you answer, this popup closes.", 12, fy + 9, iw, { size = 12, narrow = true, color = "ink3" }) + 18
  c:rect("footBg", 0, fy, RW, fh, "foot", 1, "BACKGROUND", -5)
  return fy + fh
end

function UI.drawConfirm()
  local cf = api("ml", "myConfirm")
  if cf then
    buildConfirmPopup()
    scale(cfPop)
    local c = cfPop.c
    c:begin()
    local h = cf.min and drawConfirmMinimized(c, cf) or drawConfirmFull(c, cf)
    c:rect("bg", 0, 0, cfPop:GetWidth(), h, "bg", 1, "BACKGROUND", -8)
    c:box("frame", 0, 0, cfPop:GetWidth(), h, nil, "edge", { layer = "OVERLAY" })
    c:box("outer", -1, -1, cfPop:GetWidth() + 2, h + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
    c:finish()
    cfPop:SetHeight(h)
    if not cfMoved then
      cfPop:ClearAllPoints()
      local top = (rp and rp:IsShown()) and 340 or 120
      cfPop:SetPoint("TOP", UIParent, "TOP", 0, -top)
    end
    cfPop:Show()
  elseif cfPop then
    cfPop:Hide()
  end
end

-- ---------------------------------------------------------------- raider toast
local function buildToast()
  if toast then return toast end
  toast = CreateFrame("Frame", ADDON .. "LootToast", UIParent)
  toast:SetFrameStrata("FULLSCREEN_DIALOG")
  toast:SetFrameLevel(60)
  toast:SetSize(360, 36)
  toast:Hide()
  toast:SetScript("OnHide", function(self) K.hideTipFor(self) end)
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
    local lbl = c:text("lbl", r.display and "Received:" or "Recorded:", x, 0, { size = 12.5, mid = 36 })
    x = x + math.ceil(lbl:GetStringWidth()) + 6
    local _, cl = api("loot", "member", r.wname)
    cl = cl or K.charClass(r.winner)
    c:classIcon("ci", x, 0, 16, cl, { mid = 36 })
    local nm = c:text("who", r.wname or K.charName(r.winner) or "?", x + 20, 0, { size = 12.5, color = K.classHex(cl), mid = 36 })
    x = x + 20 + math.ceil(nm:GetStringWidth()) + 6
    local dot = c:text("sep", "·", x, 0, { size = 12.5, color = "ink3", mid = 36 })
    x = x + 10
    local itemX = x
    c:icon("ii", x, 0, 18, r.icon or K.TEX.question, { mid = 36 })
    local item = c:text("item", "[" .. (r.name or "?") .. "]", x + 23, 0, { size = 12.5, color = K.qualityHex(r.quality), mid = 36 })
    local itemW = 23 + math.ceil(item:GetStringWidth())
    c:itemHit("itemTip", itemX, 0, itemW, 36, {
      k = r.k, link = r.link, item = r.item, name = r.name, quality = r.quality,
    })
    x = x + itemW
    local bossW = 0
    if r.boss then
      local boss = c:text("boss", r.boss, 0, 0, { size = 11, color = "ink3", right = true, mid = 36 })
      bossW = math.ceil(boss:GetStringWidth()) + 12
    end
    W = math.max(W, x + bossW + 12)
    if r.boss then c:text("boss", r.boss, W - 12, 0, { size = 11, color = "ink3", right = true, mid = 36 }) end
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
  lastBagDecidedSeq = api("loot", "bagDecidedSeq") or 0
  lastBagRecoverSeq = api("loot", "bagRecoverSeq") or 0
  if ns.feed and type(ns.feed.onChange) == "table" then
    table.insert(ns.feed.onChange, function()
      if pop and pop:IsShown() then pcall(UI.drawPopup) end
      if bagPop and bagPop:IsShown() then pcall(UI.drawBagQueue) end
    end)
  end
  if type(ns.loot.onToast) == "table" then table.insert(ns.loot.onToast, function(text, r) UI.showToast(text, r) end) end
  if type(ns.loot.onChange) == "table" then
    table.insert(ns.loot.onChange, function()
      if pop and pop:IsShown() then
        local ok, err = pcall(UI.drawPopup)
        if not ok and ns.ui and ns.ui.errors then ns.ui.errors[#ns.ui.errors + 1] = "drawPopup: " .. tostring(err) end
      end
      local seq = api("loot", "bagDecidedSeq") or 0
      local newlyDecided = seq > lastBagDecidedSeq
      if newlyDecided then
        lastBagDecidedSeq = seq
        manualEmptyDecide = false
      end
      local rseq = api("loot", "bagRecoverSeq") or 0
      local newlyRecoverable = rseq > lastBagRecoverSeq
      if newlyRecoverable then
        lastBagRecoverSeq = rseq
        manualEmptyDecide = false
      end
      local counts = api("loot", "bagCounts") or { pending = 0, decided = 0 }
      local corpseOpen = (pop ~= nil and pop:IsShown()) and true or false
      local inCombat = (InCombatLockdown and InCombatLockdown() == true) and true or false
      if pendingAutoOpenAfterClose and not corpseOpen then
        if clock() - pendingAutoOpenAfterClose <= 15 then
          if (counts.pending or 0) > 0 then
            pendingAutoOpenAfterClose = nil
            pcall(UI.showBagQueue, "decide")
          elseif (counts.decided or 0) > 0 then
            pendingAutoOpenAfterClose = nil
            pcall(UI.showBagQueue, "trade")
          end
        else
          pendingAutoOpenAfterClose = nil
        end
      elseif newlyRecoverable and not corpseOpen and not inCombat and api("loot", "gate") == true then
        local rec = api("loot", "recoverableBagItems") or {}
        if #rec > 0 and not (bagPop and bagPop:IsShown()) then
          pcall(UI.showBagQueue, "decide")
        end
      elseif newlyDecided and not corpseOpen and (counts.pending or 0) == 0 and (counts.decided or 0) > 0 then
        if not (bagPop and bagPop:IsShown()) then
          pcall(UI.showBagQueue, "trade")
        end
      end
      if bagPop and bagPop:IsShown() then
        local ok, err = pcall(UI.drawBagQueue)
        if not ok and ns.ui and ns.ui.errors then ns.ui.errors[#ns.ui.errors + 1] = "drawBagQueue: " .. tostring(err) end
      end
      local ok, err = pcall(UI.drawPrompt)
      if not ok and ns.ui and ns.ui.errors then ns.ui.errors[#ns.ui.errors + 1] = "drawPrompt: " .. tostring(err) end
      local okc, errc = pcall(UI.drawConfirm)
      if not okc and ns.ui and ns.ui.errors then ns.ui.errors[#ns.ui.errors + 1] = "drawConfirm: " .. tostring(errc) end
    end)
  end
end
UI.hookPopup = hook
if ns.commands then
  ns.commands.loot = function(arg)
    local a = (arg or ""):lower()
    if a == "add" or a == "queue" then
      if api("loot", "gate") == true then api("loot", "queueAllBagItems") end
      UI.showBagQueue("decide")
    elseif a == "trade" or a == "ready" then
      UI.showBagQueue("trade")
    elseif a == "decide" then
      UI.showBagQueue("decide")
    else
      UI.showBagQueue()
    end
  end
end
if ns.on then
  ns.on("PLAYER_LOGIN", function() hook() hookTradeFrame() end)
  ns.on("TRADE_SHOW", function()
    hookTradeFrame()
    if bagPop and bagPop:IsShown() then
      dockBagToTrade()
      if not bagDockedToTrade and C_Timer and C_Timer.After then
        C_Timer.After(0, function() dockBagToTrade() end)
      end
    end
  end)
  ns.on("TRADE_CLOSED", function()
    undockBagFromTrade()
  end)
  ns.on("LOOT_OPENED", function()
    hook()
    sel, ovr, chg, msosErr = nil, nil, nil, nil
    api("ml", "clearDirectNotice")
    pendingAutoOpenAfterClose = nil
    lootPopWasOpen = false
    UI.showPopup()
  end)
  ns.on("GET_ITEM_INFO_RECEIVED", function()
    if pop and pop:IsShown() then pcall(UI.drawPopup) end
    if bagPop and bagPop:IsShown() then pcall(UI.drawBagQueue) end
    if cfPop and cfPop:IsShown() then pcall(UI.drawConfirm) end
  end)
  ns.on("BAG_UPDATE_DELAYED", function()
    if bagPop and bagPop:IsShown() then pcall(UI.drawBagQueue) end
  end)
  ns.on("GUILD_ROSTER_UPDATE", function()
    if pop and pop:IsShown() then pcall(UI.drawPopup) end
    if bagPop and bagPop:IsShown() then pcall(UI.drawBagQueue) end
  end)
  ns.on("LOOT_CLOSED", function()
    chg = nil
    if pop then pop:Hide() end
    K.closeMenu()
    local wasSelfLoot = (api("loot", "hadSelfLootInVisit") == true)
    lootPopWasOpen = false
    api("loot", "clearSelfLootVisit")
    if wasSelfLoot then
      local counts = api("loot", "bagCounts") or { pending = 0, decided = 0 }
      if (counts.pending or 0) > 0 then
        UI.showBagQueue("decide")
      elseif (counts.decided or 0) > 0 then
        UI.showBagQueue("trade")
      elseif api("loot", "hasRecentPendingSelf") == true then
        pendingAutoOpenAfterClose = clock()
      end
    end
  end)
end
