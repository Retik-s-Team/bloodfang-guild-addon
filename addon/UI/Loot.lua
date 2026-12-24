-- Loot (mockups addon-loot-v1 d2, d2-override, d3; d1 from the first round): where each item went this raid, the
-- decision panel (Wishlist rank, MS roll, OS roll, Council, Bank, Disenchant; rolls heard; destination; Give / Save only),
-- the outcome override with its required reason, and Review & send (only what still needs a decision, then every
-- override with its reason). Everyone sees their raid's list read-only; the master looter, the raid leader and officers
-- edit and send (Q7/Q8). The rules themselves live in MasterLoot.lua.
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "loot", label = "Loot" }
local TABS = { { label = "This raid", id = "raid" }, { label = "Review & send", id = "review" }, { label = "History", id = "history" } }
local METHOD_TEXT = { MS = "MS", OS = "OS", COUNCIL = "Council", BANK = "Bank", DE = "Disenchant", TIER = "Tier" }
local QUALITY_NAME = { [2] = "Uncommon", [3] = "Rare", [4] = "Epic", [5] = "Legendary" }
local STATUS = { pending = { "warn", "Pending upload" }, needs = { "warn", "Needs a decision" }, edited = { "warn", "Edited · pending" },
  uploaded = { "ok", "Uploaded", true }, refused = { "bad", "Refused" } }
-- The decision options of the d2 panel, with their one-line rule.
local OPTIONS = {
  { "rank-roll", "Wishlist rank", "Best open rank on locked lists rolls." },
  { "ms-roll", "MS roll", "Everyone may roll. Highest MS roll gets it." },
  { "os-roll", "OS roll", "Only if nobody rolled MS. Highest OS roll." },
  { "council", "Council", "Officers pick. Always for council items." },
  { "bank", "Bank", "Bind-on-equip only. To the banker." },
  { "disenchant", "Disenchant", "To the enchanter." },
}
local FROM_METHOD = { MS = "ms-roll", OS = "os-roll", COUNCIL = "council", BANK = "bank", DE = "disenchant" }
local ERR = { reason = "Changing a recorded decision is an override: use Override… and type a reason.",
  ["no-priority"] = "No wishlist priority: an ordinary item goes to this character only as an MS or OS roll.",
  council = "Council is for council items only, and a council item takes only the council's choice.",
  absent = "The council's choice must be in the raid.", boe = "Bank takes only items that bind when equipped.",
  ["not-listed"] = "This character has no open copy of the item on a wishlist rank.", decision = "Pick a decision first.",
  locked = "Listed raiders come first: skipping them is an override. Type a reason." }

function page.tabs() return TABS end
function page.head(st)
  if st and st.tab == "review" then return "Loot", "Check before sending. Then send it to the site." end
  return "Loot", "Where each item went this raid. Check it here, then send it to the site."
end

local function session() return api("loot", "current") or (api("loot", "sessions") or {})[1] end
local function canSend() return api("loot", "canSend") and true or false end
local function statusOf(r, s) return api("loot", "status", r, s) or r.status or (r.winner and "pending" or "needs") end
local function rows(s)
  local out = {}
  for _, r in ipairs((s and s.rows) or {}) do
    if not r.gone and not api("loot", "rowBelowThreshold", r) and statusOf(r, s) ~= "removed" then out[#out + 1] = r end
  end
  return out
end
local function waiting(s)
  local n = 0
  for _, r in ipairs(rows(s)) do local st = statusOf(r, s) if st == "pending" or st == "edited" then n = n + 1 end end
  return n
end
function page.badge()
  local s = api("loot", "current")
  local n = s and waiting(s) or 0
  if n > 0 then return "red", n end
end
function page.right(c, x, y, st)
  if st.tab ~= "raid" and st.tab ~= nil then return end
  local s = api("loot", "current")
  if canSend() then
    local _, w = c:button("addRow", x, y, "Add an item", { sm = true, right = true, mid = 26, onClick = function() st.edit = { k = false, note = "" } st.override = nil UI.redraw() end })
    x = x - w - 8
  end
  local n = s and waiting(s) or 0
  if n > 0 then c:chip("pendingChip", x, y, "warn", n .. " pending upload", { right = true, mid = 26 }) end
end
function page.wheel(st, d) st.scroll = math.max(0, (st.scroll or 0) - d) end

-- Who an item went to: name, class (raid roster, then feed), or the bank / disenchant rows.
local function winnerOf(r)
  if r.decision == "bank" or r.decision == "disenchant" then return nil end
  if r.winner or r.wname then
    local name = r.wname or K.charName(r.winner)
    local _, class = api("loot", "member", name)
    return name, class or K.charClass(r.winner)
  end
end
local function drawWinner(c, key, x, y, w, r, h)
  local name, class = winnerOf(r)
  local bank = r.decision == "bank" or (not r.decision and r.method == "BANK" and not name)
  local de = r.decision == "disenchant" or (not r.decision and r.method == "DE" and not name)
  if bank or de then
    c:icon(key .. "I", x, y, 16, bank and K.TEX.coin or K.TEX.disenchant, { mid = h })
    c:text(key .. "N", bank and "Guild bank" or "Disenchant", x + 22, y, { size = 12, color = "ink2", mid = h, w = w - 22 })
  elseif name then
    c:classIcon(key .. "I", x, y, 16, class, { mid = h })
    c:text(key .. "N", name, x + 22, y, { size = 12, color = K.classHex(class), mid = h, w = w - 22 })
  else
    c:text(key .. "N", "None yet", x, y, { size = 12, color = "warn", mid = h })
  end
end
-- The decision cell (d2): "Rank 1 · only one", "Rank 2 roll · 61", "MS roll · 77", "Council", "Bank", "Disenchant",
-- "Override · was X". Rows recorded before the master-loot rules keep their method text ("MS roll 96").
local function decisionText(r)
  if r.overFrom then return "Override · was " .. r.overFrom, true end
  local d = r.decision
  if d == "rank-roll" then
    if r.roll and (r.tied or 0) > 1 then return ("Rank %d roll · %d"):format(r.rank or 0, r.roll) end
    return ("Rank %d · only one"):format(r.rank or 0)
  elseif d == "ms-roll" or d == "os-roll" then
    return (d == "ms-roll" and "MS roll" or "OS roll") .. (r.roll and (" · " .. r.roll) or "") .. (r.reason and " · early" or "")
  elseif d == "council" then return "Council"
  elseif d == "bank" then return "Bank"
  elseif d == "disenchant" then return "Disenchant"
  elseif d == "override" then return "Override", true end
  if not r.method and not r.winner then return "—" end
  local m = METHOD_TEXT[r.method or ""] or (r.method or "")
  if (r.method == "MS" or r.method == "OS") then
    local roll = r.roll
    if not roll then
      local name = winnerOf(r)
      for _, x in ipairs(r.rolls or {}) do if (r.winner and x.guid == r.winner) or (name and x.name == name) then roll = x.roll end end
    end
    if roll then return m .. " roll " .. roll end
  end
  return m
end
UI.lootDecisionText = decisionText
local function itemCell(c, key, x, y, w, r, h, compact)
  local q = K.qualityHex(r.quality)
  local ic = compact and 20 or 22
  local off = compact and 25 or 30
  c:icon(key .. "I", x, y, ic, r.icon or K.TEX.question, { mid = h })
  c:text(key .. "N", "[" .. (r.name or ("Item " .. tostring(r.item))) .. "]", x + off, y, { size = compact and 12 or 13, color = q, mid = h, w = w - off })
  c:itemHit(key .. "Tip", x, y, w, h, {
    k = r.k, link = r.link, item = r.item, name = r.name, quality = r.quality,
  })
end

-- ---------------------------------------------------------------- This raid
local function mlLine(s)
  local parts = {}
  local ml
  if api("loot", "isML") then ml = (UnitName("player") or "?") .. " (you)"
  elseif s and s.ml then ml = K.charName(s.ml) end
  -- Only in a group: alone, the loot method is never "master", and a stray "Master looter: <you>" line was not shown before.
  local inGroup = ns.group and ns.group.size() > 0 or (GetNumGroupMembers and (GetNumGroupMembers() or 0) > 0)
  if not ml and inGroup and ns.group and ns.group.masterLooter then
    ml = (ns.group.masterLooter())
  end
  if not ml and inGroup and ns.group then
    for _, m in ipairs(ns.group.members()) do
      if m.isML and m.name then ml = m.name break end
    end
  end
  if ml then parts[#parts + 1] = "Master looter: " .. ml end
  -- The loot threshold means something only in a group; alone it was a stray "threshold Uncommon".
  local th = ns.getLootThreshold and ns.getLootThreshold()
  local grouped = inGroup
  if th and QUALITY_NAME[th] and (ml or grouped) then parts[#parts + 1] = "Loot threshold: " .. QUALITY_NAME[th] end
  if not canSend() then parts[#parts + 1] = "read-only: the master looter, raid leader or officers edit and send" end
  return table.concat(parts, " · ")
end

local function drawBagBanner(c, bw)
  local bc = api("loot", "bagCounts")
  if not (bc and (bc.total or 0) > 0) then return 0 end
  local total, nDec, nTrd = bc.total or 0, bc.pending or 0, bc.decided or 0
  local cmd = (ns.cmd or ("/" .. ADDON:lower())) .. " loot"
  local h = 34
  c:box("bagBanner", 0, 0, bw, h, "infoBg", "edge", { sub = -6 })
  c:icon("bagBannerIc", 10, 9, 16, K.TEX.bag)
  local _, btnW = c:button("bagBannerBtn", bw - 8, 0, "Open loot queue", {
    variant = "pri",
    sm = true,
    right = true,
    mid = h,
    onClick = function()
      if UI.showBagQueue then UI.showBagQueue(nDec > 0 and "decide" or "trade") end
    end,
  })
  local msg = ("%s in your bags · %d to decide · %d ready to trade · or type %s"):format(K.plural(total, "item"), nDec, nTrd, cmd)
  c:text("bagBannerText", msg, 34, 0, { size = 12, color = "ink2", mid = h, w = math.max(80, bw - 8 - btnW - 10 - 34) })
  return h + 8
end

local function drawRaid(c, st, bw, bh)
  local y0 = drawBagBanner(c, bw)
  local s = api("loot", "current")
  if not s then
    -- Recording is automatic: no Start button. It begins at the first boss kill in a raid instance, and "Add an item"
    -- can add to tonight's list; it never starts a list in the open world.
    local why = api("loot", "notRecordingWhy")
    c:banner("none", 0, y0, bw, "info", "Not recording yet.", (why and (why .. " ") or "") .. "Loot is recorded automatically, only for the master looter in a guild raid scheduled on the site. It starts at the first boss kill or eligible loot in that raid's instance, and pauses when you leave. Re-entering the same raid the same night continues the same list. Nothing to start or stop here.")
    return
  end
  local all = rows(s)
  local me = UnitGUID("player")
  local myName = UnitName("player")
  local nNeeds, nMine = 0, 0
  for _, r in ipairs(all) do
    if statusOf(r, s) == "needs" then nNeeds = nNeeds + 1 end
    if r.winner == me or r.wname == myName then nMine = nMine + 1 end
  end
  local x = 0
  local _, cw
  local recording = api("loot", "isRecording", s)
  if recording then _, cw = c:chip("rec", 0, y0, "red", "Recording", { mid = 24 }) else _, cw = c:chip("rec", 0, y0, "mute", "Not recording", { mid = 24 }) end
  c:hit("recTip", 0, y0, cw, 24, nil, function(tt)
    tt:SetText(recording and "Recording" or "Not recording", 1, 1, 1)
    if recording then
      K.tipLine(tt, (s.manual and "This list began when an item was added by hand." or "This list began automatically in this raid.") .. " Recording is automatic: it is on only while you are in the raid instance, and pauses when you leave. Re-entering the same raid the same night continues this list. There is nothing to start or stop.", "ink2", true)
    else
      local why = api("loot", "notRecordingWhy")
      K.tipLine(tt, (why or "Recording is off because you are not in this list's raid instance.") .. " Re-entering the same raid the same night as the master looter continues this list. The next boss kill in a new guild raid starts a new one.", "ink2", true)
    end
  end, true)
  x = cw + 12
  -- The place is only the raid instance, and only while recording; never a continent, zone, or a fallback "Raid".
  local place = recording and api("loot", "instanceLabel", s)
  if place then
    local nm = c:text("raidName", place, x, y0, { size = 13, mid = 24 })
    x = x + math.ceil(nm:GetStringWidth()) + 12
  end
  local bosses = {}
  local nb = 0
  for _, r in ipairs(all) do if r.boss and not bosses[r.boss] then bosses[r.boss] = true nb = nb + 1 end end
  nb = math.max(nb, tonumber(s.bosses) or 0)
  c:text("raidSub", ("%s · started %s · %s"):format(K.day(s.startedAt), K.time(s.startedAt), K.plural(nb, "boss", "bosses")), x, y0, { size = 12, color = "ink3", mid = 24 })
  st.filter = st.filter or "all"
  c:seg("filter", bw, y0, { { "All", #all, "all" }, { "Needs a decision", nNeeds, "needs" }, { "Mine", nMine, "mine" } }, st.filter,
    { right = true, onPick = function(v) st.filter, st.scroll = v, 0 UI.redraw() end })
  local y = y0 + 36
  local xs, ws = K.cols(bw, { 32, 54, "fr", 116, 118, 108, 38 }, 4, 2)
  c:hline("tTop", 0, y, bw)
  local hd = { "Time", "Boss", "Item", "Destination", "Decision", "Status" }
  for i, t in ipairs(hd) do c:text("hd" .. i, t:upper(), xs[i], y + 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("hdLine", 0, y + 27, bw)
  y = y + 28
  local list = {}
  for i = #all, 1, -1 do
    local r = all[i]
    local keep = st.filter == "all" or (st.filter == "needs" and statusOf(r, s) == "needs") or (st.filter == "mine" and (r.winner == me or r.wname == myName))
    if keep then list[#list + 1] = r end
  end
  local fit = math.max(1, math.floor((bh - y - 26) / 34))
  local first = math.min(st.scroll or 0, math.max(0, #list - fit))
  st.scroll = first
  if #list == 0 then
    local msg = #all == 0 and "No items recorded yet. Loot appears here as it is handed out."
      or (st.filter == "needs" and "Nothing needs a decision." or "None of these items went to you.")
    c:text("empty", msg, 8, y + 1, { size = 12.5, color = "ink3", mid = 34 })
    y = y + 34 -- the line under the table (master looter, threshold) sits below the message
  end
  local edit = canSend()
  local selK = (st.edit and st.edit.k) or (st.override and st.override.k)
  for i = 1, math.min(fit, #list - first) do
    local r = list[first + i]
    local key = "r" .. i
    local ry = y + (i - 1) * 34
    if r.k == selK then c:box(key .. "Sel", 0, ry, bw, 33, "bg3", "edge2", { sub = -7 }) end
    c:text(key .. "T", K.hm(r.at), xs[1], ry, { size = 12, color = "ink3", mid = 33 })
    c:text(key .. "B", r.boss or "", xs[2], ry, { size = 12, color = "ink3", mid = 33, w = ws[2] })
    itemCell(c, key .. "It", xs[3], ry, ws[3], r, 33, true)
    drawWinner(c, key .. "W", xs[4], ry, ws[4], r, 33)
    local dt, gold = decisionText(r)
    local mx = xs[5]
    if gold then
      c:icon(key .. "MI", mx, ry, 12, K.TEX.note, { mid = 33, noBorder = true })
      mx = mx + 16
    end
    -- Only overrides ("Override · was Testaxe") wrap to a second line; regular decisions stay on one line.
    c:text(key .. "M", dt, mx, ry, { size = 12, color = gold and "gold" or "ink3", mid = 33, w = ws[5] - (mx - xs[5]), wrap = gold and true or false })
    if r.reason then
      local reason = r.reason
      c:hit(key .. "MTip", xs[5], ry, ws[5], 33, nil, function(tip) tip:AddLine("Reason", 1, .82, 0) tip:AddLine(reason, 1, 1, 1, true) end)
    end
    local bagEntry = api("loot", "bagEntryForRow", r.k)
    local stt
    if bagEntry and bagEntry.state == "pending" then
      stt = { "warn", "In your bags" }
    elseif bagEntry and bagEntry.state == "decided" then
      stt = { "gold", "Ready to trade" }
    else
      stt = STATUS[statusOf(r, s)] or STATUS.pending
    end
    c:chip(key .. "S", xs[6], ry, stt[1], stt[2], { check = stt[3], mid = 33 })
    if edit then
      local k = r.k
      local b = c:button(key .. "E", xs[7], ry, "Edit", { variant = "gold", sm = true, w = 38, mid = 33, onClick = function() UI.editLoot(k) end })
      if b.pen then b.pen:Hide() end
      b.k = k
    end
    c:hline(key .. "L", 0, ry + 33, bw)
  end
  local ly = y + math.min(fit, #list - first) * 34 + 10
  c:text("ml", mlLine(s), 0, ly, { size = 12, color = "ink3", w = bw - 260 })
  local older = #list - first - fit
  if older > 0 then
    local names, seen = {}, {}
    for i = first + fit + 1, #list do local b = list[i].boss if b and not seen[b] then seen[b] = true names[#names + 1] = b end end
    c:text("older", ("%s · %s"):format(K.plural(older, "older row"), table.concat(names, ", ")), bw, ly, { size = 12, color = "ink3", right = true, w = bw })
  end
end

-- ---------------------------------------------------------------- d2: the decision panel
local function findRow(k)
  local r = api("loot", "row", k)
  if r and not api("loot", "rowBelowThreshold", r) then return r end
  for _, x in ipairs(rows(session())) do if x.k == k then return x end end
end

local function fkey(name)
  if ns.fullNameKey then return ns.fullNameKey(name) end
  if type(name) ~= "string" then return nil end
  local s = name:gsub("^%s+", ""):gsub("%s+$", "")
  s = s:match("^([^%-]+)") or s
  s = s:gsub("%s+$", "")
  return s ~= "" and s:lower() or nil
end

function UI.editLoot(k, decision)
  local st = UI.state("loot")
  local r = findRow(k)
  if not r then return end
  local name, class = winnerOf(r)
  local savedDecision = r.decision or FROM_METHOD[r.method or ""]
  local hasSaved = (savedDecision ~= nil) or (r.winner ~= nil) or (r.wname ~= nil)
  local dec = decision or savedDecision
  st.override = nil
  st.edit = { k = k, winner = r.winner, wname = name, wclass = class, decision = dec, note = r.note or "" }
  if dec == "bank" or dec == "disenchant" then
    local who = (r.decision == dec and r.wname) or api("ml", dec == "bank" and "banker" or "enchanter")
    st.edit.wname = who
    if who then
      local g, cl = api("loot", "member", who)
      st.edit.winner, st.edit.wclass = (r.decision == dec and r.winner) or g, cl
    else
      st.edit.winner, st.edit.wclass = nil, nil
    end
  end
  -- Nothing decided yet: the best roll heard is the suggestion (never overwrite an existing saved decision/destination).
  if not hasSaved and (not decision or decision == "ms-roll" or decision == "os-roll") then
    local top = (api("loot", "rollsFor", k) or {})[1]
    if top and top.name and top.kind ~= "Pass" then
      local g, cl = api("loot", "member", top.name)
      st.edit.wname, st.edit.winner, st.edit.wclass = top.name, top.guid or g, cl
      if not decision then
        if top.kind == "MS" then st.edit.decision = "ms-roll" elseif top.kind == "OS" then st.edit.decision = "os-roll" end
      end
    end
  end
  st.tab = "raid"
  UI.show("loot")
end
function UI.overrideLoot(k)
  local st = UI.state("loot")
  local r = findRow(k)
  if not r then return end
  st.edit = nil
  st.override = { k = k, reason = "" }
  st.tab = "raid"
  UI.show("loot")
end

-- Characters to pick from: the item's line for Wishlist rank, else the rolls heard and the raid.
local function candidates(r, decision)
  local out, seen = {}, {}
  local function add(name, class, guid)
    local key = name and (fkey(name) or name)
    if name and not seen[key] then seen[key] = true out[#out + 1] = { name = name, class = class, guid = guid } end
  end
  if decision == "rank-roll" and r and r.item then
    local line = api("ml", "line", r.item)
    for _, rk in ipairs((line and line.ranks) or {}) do
      for _, x in ipairs(rk.raiders) do add(x.name, x.class, x.guid) end
    end
    return out
  end
  for _, x in ipairs((r and (api("loot", "rollsFor", r.k) or r.rolls)) or {}) do
    if x.kind ~= "Pass" then local g, cl = api("loot", "member", x.name) add(x.name, cl, x.guid or g) end
  end
  if ns.group and ns.group.isInGroup() then
    for _, m in ipairs(ns.group.members()) do
      if m.name then add(m.name, m.class, m.guid or api("loot", "member", m.name)) end
    end
  elseif GetNumGroupMembers and GetRaidRosterInfo then
    for i = 1, (GetNumGroupMembers() or 0) do
      local name, _, _, _, _, class = GetRaidRosterInfo(i)
      if name then local g = api("loot", "member", name) add(name, class, g) end
    end
  end
  return out
end

-- The decision panel and the override dialog sit in their own frame right of the window, where the mockup puts them
-- (16 px from its right edge, level with its top). UI.lootPanel; its canvas is UI.lootPanel.c.
local PW = 460
local function panelFrame()
  local f = UI.lootPanel
  if not f then
    f = CreateFrame("Frame", nil, UI.win)
    f:SetFrameLevel(UI.win:GetFrameLevel() + 45)
    f:EnableMouse(true)
    f:SetScript("OnHide", function(self) K.hideTipFor(self) end)
    f.c = K.canvas(f)
    UI.lootPanel = f
    UI.sidePanels = UI.sidePanels or {}
    UI.sidePanels[#UI.sidePanels + 1] = f
  end
  f:ClearAllPoints()
  f:SetPoint("TOPLEFT", UI.win, "TOPRIGHT", 16, 0)
  f:SetWidth(PW)
  return f
end
local function panelBox(o, x0, y0, w, h)
  o:box("edBox", x0, y0, w, h, "bg", "edge", { sub = -6 })
  o:box("edOuter", x0 - 1, y0 - 1, w + 2, h + 2, nil, "black", { sub = -7 })
  o.frame:SetHeight(h)
end
local function panelPos() return 0, 0 end

local function slotOf(k)
  local ps = api("loot", "popupState")
  if not ps then return nil end
  for _, it in ipairs(ps.items or { ps }) do if it.k == k then return it.slot end end
end

local function drawEdit(o, st)
  local e = st.edit
  local s = session()
  local r
  if e.k then for _, x in ipairs(rows(s)) do if x.k == e.k then r = x end end end
  if e.k and not r then st.edit = nil return end
  local x0, y0 = panelPos()
  local w = PW
  local ix, iw = x0 + 16, w - 32
  local mst = r and api("ml", "state", r.k)
  if r then
    o:icon("edIcon", ix, y0 + 14, 22, r.icon or K.TEX.question)
    o:text("edItem", "[" .. (r.name or "?") .. "]", ix + 30, y0 + 14, { size = 13, color = K.qualityHex(r.quality), mid = 22, w = iw - 30 - 150 })
    o:itemHit("edItemTip", ix, y0 + 14, iw - 150, 22, {
      k = r.k, link = r.link, item = r.item, name = r.name, quality = r.quality,
    })
  else
    o:text("edItem", "Add an item", ix, y0 + 14, { size = 16, color = "gold", mid = 22 })
  end
  o:button("edClose", x0 + w - 16, y0 + 14, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() st.edit = nil UI.redraw() end })
  if api("loot", "isML") then o:chip("edML", x0 + w - 16 - 22 - 8, y0 + 14, "gold", "MASTER LOOTER", { right = true, mid = 22 }) end
  o:hline("edTL", x0, y0 + 48, w)
  local y = y0 + 49 + 12
  if not r then
    o:text("edItemL", "Item " .. K.paint("ink3", "· shift-click an item or type its ID"), ix, y, { size = 12, color = "ink2" })
    o:edit("edItemBox", ix, y + 21, iw, 28, { onChange = function(t, user) if user then e.itemText = t end end })
    y = y + 21 + 28 + 10
    o:text("edBossL", "Boss", ix, y, { size = 12, color = "ink2" })
    o:edit("edBossBox", ix, y + 21, iw, 28, { onChange = function(t, user) if user then e.boss = t end end })
    y = y + 21 + 28 + 12
  else
    -- MS / OS roll for everyone (not for council items or decided rows)
    local p = mst and mst.prompt
    if mst and not mst.council and (not r.decision or p) then
      local right = (mst.top and not mst.allPassed) and "Listed raiders first" or (mst.allPassed and "Everyone listed passed" or "Nobody here has it on a locked list")
      o:text("edMsL", "MS / OS roll", ix, y, { size = 12.5, color = "ink" })
      o:text("edMsR", right, ix + iw, y, { size = 11.5, color = "ink3", right = true })
      y = y + 22
      if p then y = y + UI.timeline(o, "edTl", ix, y, iw, p.endsAt, p.secs) + 6 end
      local openP = api("ml", "openPrompt")
      local otherBusy = (openP and openP.k ~= r.k) and openP or nil
      local locked = mst.msosLocked or p ~= nil
      local running = p and p.kind ~= "R"
      local canRoll = slotOf(r.k) ~= nil or (api("loot", "bagEntryForRow", r.k) ~= nil)
      local _, bw2 = o:button("edMsStart", ix, y, "Start MS / OS roll for everyone", { variant = "pri", disabled = locked or otherBusy ~= nil or not canRoll, onClick = function()
        local ok, err = api("ml", "msosStart", r.k)
        if not ok then
          local op = api("ml", "openPrompt")
          e.err = (err == "busy" and op and op.iname) and ("Another roll is open on [" .. op.iname .. "].")
            or ERR[err or ""] or ("Can't start roll (" .. tostring(err) .. ").")
        else
          e.err = nil
        end
        UI.redraw()
      end })
      local sub = running and ("Running · %d s"):format(p.secs)
        or (otherBusy and "Another roll is open")
        or (locked and "Listed raiders first")
        or (canRoll and ("%d s window"):format(mst.rollTime) or "Loot window closed")
      o:text("edMsSub", sub, ix + bw2 + 10, y, { size = 12, color = otherBusy and "warn" or "ink3", mid = 26, w = iw - bw2 - 10 })
      y = y + 30
      local hf = o:text("edMsHelp", "Every raider gets MS / OS / Pass, for the game's own roll time. Raiders without the addon get one line in raid chat.",
        ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true })
      y = y + math.ceil(hf:GetHeight()) + 8
    end
    -- rolls heard, tagged MS / OS / Pass (Roll for rank rolls)
    local rolls = api("loot", "rollsFor", r.k) or r.rolls or {}
    if #rolls > 0 then
      o:text("edRollsL", "Rolls heard", ix, y, { size = 12.5, color = "ink" })
      if p then o:text("edRollsT", "live", ix + iw, y, { size = 11.5, color = "ink3", right = true }) end
      y = y + 20
      for i, x in ipairs(rolls) do
        if i > 4 then break end
        local sel = e.wname ~= nil and (e.wname == x.name or (fkey(e.wname) ~= nil and fkey(e.wname) == fkey(x.name)))
        local ry = y + (i - 1) * 26
        if sel or i == 1 then o:box("edR" .. i .. "Sel", ix, ry, iw, 25, sel and "bg3" or nil, sel and "edge2" or "line", { sub = -5 }) end
        local _, cl = api("loot", "member", x.name)
        o:classIcon("edR" .. i .. "I", ix + 6, ry, 16, cl, { mid = 25 })
        o:text("edR" .. i .. "N", x.name or "?", ix + 29, ry, { size = 13, color = K.classHex(cl), mid = 25 })
        o:chip("edR" .. i .. "K", ix + iw - 50, ry, x.kind == "MS" and "gold" or "mute", x.kind or "", { right = true, mid = 25 })
        o:text("edR" .. i .. "V", x.roll and tostring(x.roll) or "", ix + iw - 6, ry, { size = 15, narrow = true, color = sel and "gold" or "ink", right = true, mid = 25 })
        local name, guid, kind = x.name, x.guid, x.kind
        o:hit("edR" .. i .. "H", ix, ry, iw, 25, function()
          if kind == "Pass" then return end
          e.wname, e.winner, e.wclass = name, guid or api("loot", "member", name), cl
          if kind == "MS" then e.decision = "ms-roll" elseif kind == "OS" then e.decision = "os-roll" end
          UI.redraw()
        end)
      end
      y = y + math.min(#rolls, 4) * 26 + 2
      local lead = rolls[1]
      if lead and lead.kind ~= "Pass" and lead.roll then
        o:text("edRollsHelp", ("Any MS roll beats every OS roll. %s leads with %s %d."):format(lead.name, lead.kind == "Roll" and "a roll of" or lead.kind, lead.roll),
          ix, y, { size = 11.5, color = "ink3", w = iw })
        y = y + 18
      end
      y = y + 6
    end
  end
  -- decision options
  o:text("edDecL", "Decision", ix, y, { size = 12.5, color = "ink" })
  y = y + 20
  local council = mst and mst.council
  for i, opt in ipairs(OPTIONS) do
    local id = opt[1]
    local why = opt[3]
    local off = false
    if id == "rank-roll" then
      off = not (mst and mst.data and mst.line and #mst.line.ranks > 0) or council == true
      if off then why = "Off: no list here has it." end
    elseif id == "council" then off = council ~= true
    elseif id == "bank" then
      off = not (mst and mst.boe == true) or council == true
      why = ("Bind-on-equip only. To the banker%s."):format(mst and mst.banker and (", " .. mst.banker) or "")
    elseif id == "disenchant" then why = ("To the enchanter%s."):format(mst and mst.enchanter and (", " .. mst.enchanter) or "")
    elseif council == true then off = true end
    if not r then off = (id == "rank-roll" or id == "council") end
    local on = e.decision == id
    local ry = y + (i - 1) * 27
    o:box("edO" .. i, ix, ry, iw, 25, on and "bg3" or "bg", on and "edge" or "line", { sub = -5 })
    o:rect("edO" .. i .. "Dot", ix + 8, ry + 8, 9, 9, on and "gold" or "edge2", off and .4 or 1, "ARTWORK", 1)
    o:text("edO" .. i .. "L", opt[2], ix + 24, ry, { size = 12.5, color = on and "gold" or (off and "ink3" or "ink"), mid = 25 })
    o:text("edO" .. i .. "D", why, ix + 112, ry, { size = 11.5, color = "ink3", mid = 25, w = iw - 118 })
    o:hit("edO" .. i .. "H", ix, ry, iw, 25, (not off) and function()
      local prev = e.decision
      e.decision = id
      if id == "bank" then e.wname = mst and mst.banker elseif id == "disenchant" then e.wname = mst and mst.enchanter end
      if id == "bank" or id == "disenchant" then
        local g, cl = api("loot", "member", e.wname) e.winner, e.wclass = g, cl
      elseif (id == "ms-roll" or id == "os-roll") and (not e.wname or prev == "bank" or prev == "disenchant") then
        local want = id == "ms-roll" and "MS" or "OS"
        local rlist = (r and (api("loot", "rollsFor", r.k) or r.rolls)) or {}
        local pick
        for _, x in ipairs(rlist) do if x.kind == want then pick = x break end end
        if pick and pick.name then
          local g, cl = api("loot", "member", pick.name)
          e.wname, e.winner, e.wclass = pick.name, pick.guid or g, cl
        elseif prev == "bank" or prev == "disenchant" then
          e.wname, e.winner, e.wclass = nil, nil, nil
        end
      end
      e.err = nil
      UI.redraw()
    end or nil)
  end
  y = y + #OPTIONS * 27 + 8
  -- destination
  o:text("edWinL", "Destination", ix, y, { size = 12.5, color = "ink" })
  local fixed = e.decision == "bank" or e.decision == "disenchant"
  local list = candidates(r, e.decision)
  local destText = e.wname or (fixed and "Not set: you give it by hand" or "Pick the destination")
  o:dropdown("edWinner", ix, y + 20, iw, 28, { class = e.wname and e.wclass, text = destText, color = e.wname and K.classHex(e.wclass) or "ink3", disabled = fixed,
    onClick = function(self)
      local items = {}
      for _, cnd in ipairs(list) do items[#items + 1] = { text = cnd.name, value = cnd.name, on = cnd.name == e.wname, cnd = cnd } end
      if #items == 0 then items[1] = { text = "Nobody in your raid", disabled = true } end
      K.openMenu(self, items, function(_, it) e.wname, e.winner, e.wclass = it.cnd.name, it.cnd.guid, it.cnd.class UI.redraw() end)
    end })
  y = y + 20 + 28 + 10
  o:text("edNoteL", "Note " .. K.paint("ink3", "· optional, visible to members once wishlists lock"), ix, y, { size = 12, color = "ink2" })
  local eb = o:edit("edNote", ix, y + 20, iw, 26, { placeholder = "e.g. traded after the raid", maxLetters = 140,
    onChange = function(t, user) if user then e.note = t end end })
  if eb:GetText() ~= (e.note or "") then eb:SetText(e.note or "") end
  y = y + 20 + 26 + 10
  -- Skipping the order (rules 8.2 and 9): a first decision that passes over listed raiders who haven't passed, or a
  -- wishlist rank below the best one left, is an override and takes a reason, as in the override dialog.
  local addId = (not r) and tonumber((e.itemText or ""):match("item:(%d+)") or (e.itemText or ""):match("^%s*(%d+)%s*$")) or nil
  local skip = (r and not r.decision and e.decision and api("ml", "needsReason", r.k, e.decision, e.wname) and api("ml", "skipsOrder", r.k, e.decision, e.wname))
    or (not r and addId and e.decision and api("ml", "skipsOrderItem", addId, e.decision, e.wname))
    or nil
  local reasonOk = not skip or api("ml", "reason", e.reason or "") ~= nil
  if skip then
    o:text("edReasonL", "Reason · required", ix, y, { size = 12.5, color = "ink" })
    o:text("edReasonR", "Shown in the public loot record on the website", ix + iw, y, { size = 11.5, color = "ink3", right = true })
    local rb = o:edit("edReason", ix, y + 20, iw, 30, { maxLetters = 400, focusLook = true,
      placeholder = skip == "rank" and "Why the best wishlist rank is skipped" or "Why the raiders listed are skipped",
      onChange = function(t, user)
        if not user then return end
        e.reason = t
        local ok = api("ml", "reason", t) ~= nil
        for _, key in ipairs({ "edGive", "edSave" }) do
          local b = o.w[key]
          K.setButtonEnabled(b, ok)
        end
      end })
    if rb:GetText() ~= (e.reason or "") then rb:SetText(e.reason or "") end
    y = y + 20 + 30 + 8
    local names, lead = {}, nil
    local lineInfo = (not r and addId) and api("ml", "line", addId) or nil
    local topRank = (mst and mst.top) or (lineInfo and lineInfo.ranks and lineInfo.ranks[1])
    if skip == "rank" and topRank then
      for _, x in ipairs(topRank.raiders) do names[#names + 1] = x.name end
      lead = ("Rank %d comes first: %s."):format(topRank.rank, table.concat(names, ", "))
    else
      if mst and mst.left then
        for _, n in ipairs(mst.left) do names[#names + 1] = n end
      elseif lineInfo and lineInfo.ranks then
        for _, rk in ipairs(lineInfo.ranks) do for _, x in ipairs(rk.raiders) do names[#names + 1] = x.name end end
      end
      lead = ("Listed raiders come first: %s %s this on a list and %s passed."):format(table.concat(names, ", "), #names == 1 and "has" or "have", #names == 1 and "hasn't" or "haven't")
    end
    local fs = o:text("edReasonH", lead .. " Saving now is an override. 3 to 200 characters. The reason is kept with the row, shown in the tracker and Review & send, sent to the site with the upload and shown in the public loot record on the website.",
      ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true, spacing = 2 })
    y = y + math.ceil(fs:GetHeight()) + 10
  end
  local function decided() return { decision = e.decision, name = e.wname, reason = skip and e.reason or nil } end
  if e.err then
    local fs = o:text("edErr", e.err, ix, y, { size = 11.5, color = "bad", w = iw, wrap = true })
    y = y + math.ceil(fs:GetHeight()) + 6
  end
  local fy = y + 4
  local slot = r and slotOf(r.k)
  local giveTo = e.wname
  local showGive = (r and slot and giveTo and api("ml", "inRaid", giveTo)) and true or false
  local showOver = (r and (r.decision or r.winner)) and true or false

  -- Measure fixed-width footer buttons first so the primary "Give to <Name>" button can be capped & ellipsized
  -- without ever colliding with Save only, Override… or Remove.
  local rw = 0
  if r then
    local _, w_ = o:button("edRemove", ix + iw, fy, "Remove", { variant = "danger", right = true, onClick = function()
      api("loot", "remove", r.k) st.edit = nil UI.redraw()
    end })
    rw = w_
  end

  local saveLabel = r and "Save only" or "Add row"
  local probe = o:get("_edBtnProbe", function(f) return K.fs(f, 12.5) end)
  probe:Hide()
  K.styleText(probe, 12.5, false, "white")
  probe:SetWidth(0)
  local function btnWidth(lbl)
    probe:SetText(lbl)
    return math.ceil(probe:GetStringWidth()) + 26
  end
  local function utf8Cut(s, n)
    if n >= #s then return s end
    while n > 0 do
      local b = s:byte(n + 1)
      if not b or b < 128 or b >= 192 then break end
      n = n - 1
    end
    return s:sub(1, n)
  end
  local function fitLabel(lbl, maxW)
    if btnWidth(lbl) <= maxW then return lbl end
    local ell = "…"
    local lo, hi, best = 1, #lbl, ell
    while lo <= hi do
      local mid = math.floor((lo + hi) / 2)
      local cand = utf8Cut(lbl, mid):gsub("%s+$", "") .. ell
      if btnWidth(cand) <= maxW then best = cand lo = mid + 1 else hi = mid - 1 end
    end
    return best
  end

  local gap = 8
  local swEst = btnWidth(saveLabel)
  local owEst = showOver and btnWidth("Override…") or 0
  local rightReserved = rw > 0 and (rw + gap) or 0
  local leftFixed = swEst + (showOver and (gap + owEst) or 0)
  local bx = ix

  if showGive then
    local maxGiveW = math.max(72, iw - rightReserved - leftFixed - gap)
    local giveLabel = fitLabel("Give to " .. giveTo, maxGiveW)
    local _, gw = o:button("edGive", bx, fy, giveLabel, { variant = "pri", disabled = not reasonOk, onClick = function()
      local ok, err = true, nil
      if e.decision then ok, err = api("ml", "record", r.k, decided()) end
      if not ok then e.err = ERR[err or ""] or ("Not saved (" .. tostring(err) .. ").") UI.redraw() return end
      api("loot", "give", slot, giveTo)
      st.edit = nil
      UI.redraw()
    end })
    bx = bx + gw + gap
  end
  local _, sw = o:button("edSave", bx, fy, saveLabel, { variant = showGive and "ghost" or "pri", disabled = not reasonOk, onClick = function()
    if r then
      local ok, err = true, nil
      if e.decision then
        if e.decision == r.decision and e.wname == r.wname then ok = true
        else ok, err = api("ml", "record", r.k, decided()) end
      elseif e.wname then
        ok, err = api("loot", "edit", r.k, { winner = e.winner, wname = e.wname })
      end
      if ok and (e.note or "") ~= (r.note or "") then api("loot", "edit", r.k, { note = e.note }) end
      if ok then st.edit = nil else e.err = ERR[err or ""] or ("Not saved (" .. tostring(err) .. ").") end
    else
      e.err = nil
      local text = e.itemText or ""
      local id = tonumber(text:match("item:(%d+)") or text:match("^%s*(%d+)%s*$"))
      if not id then e.err = "Shift-click the item into the box, or type its item ID." UI.redraw() return end
      local name, q, icon = text:match("%[(.-)%]"), api("loot", "qualityFromLink", text), nil
      if ns.getItemInfo then
        local n2, _, q2, _, _, _, _, _, _, ic = ns.getItemInfo(id)
        if type(n2) == "string" and not ns.unusable(n2) and n2 ~= "" then name = n2 end
        if q == nil and type(q2) == "number" and not ns.unusable(q2) then q = q2 end
        if not ns.unusable(ic) then icon = ic end
      end
      local link = text:find("|Hitem:%d+") and text or nil
      local row, why = api("loot", "addRow", { item = id, name = name, quality = q, icon = icon, link = link, boss = (e.boss and e.boss ~= "") and e.boss or nil,
        winner = e.winner, wname = e.wname, method = e.decision and ns.ml and ns.ml.METHOD[e.decision] or "MS", note = (e.note ~= "" and e.note) or nil })
      if row and e.decision then
        local ok, err = api("ml", "record", row.k, { decision = e.decision, name = e.wname, reason = e.reason })
        if not ok then
          e.k = row.k
          e.err = ERR[err or ""] or ("Saved without the decision (" .. tostring(err) .. ").")
        end
      end
      if row and not e.err then st.edit = nil
      elseif not row then
        if why == "below-threshold" then
          e.err = "That item is below the loot threshold."
        else
          local ok, gwhy = api("loot", "gate")
          e.err = (not ok and api("loot", "gateText", gwhy)) or "The row wasn't added."
        end
      end
    end
    UI.redraw()
  end })
  bx = bx + sw + gap
  if showOver then
    local k = r.k
    o:button("edOverride", bx, fy, "Override…", { variant = "ghost", onClick = function() UI.overrideLoot(k) end })
  end
  local h = fy + 26 + 14 - y0
  panelBox(o, x0, y0, w, h)
end

-- d2-override: a different destination after a rank or roll decision; the reason is required (3-200 characters).
local function drawOverride(o, st)
  local v = st.override
  local r = findRow(v.k)
  if not r then st.override = nil return end
  local x0, y0 = panelPos()
  local w = PW
  local ix, iw = x0 + 16, w - 32
  o:text("ovTitle", "Override the outcome", ix, y0 + 14, { size = 14, color = "gold", mid = 22 })
  o:button("ovClose", x0 + w - 16, y0 + 14, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() st.override = nil UI.redraw() end })
  o:hline("ovTL", x0, y0 + 48, w)
  local y = y0 + 60
  o:icon("ovIcon", ix, y, 22, r.icon or K.TEX.question)
  o:text("ovItem", "[" .. (r.name or "?") .. "]", ix + 30, y, { size = 13, color = K.qualityHex(r.quality), mid = 22, w = iw - 30 })
  o:itemHit("ovItemTip", ix, y, iw, 22, {
    k = r.k, link = r.link, item = r.item, name = r.name, quality = r.quality,
  })
  y = y + 32
  local was = r.wname or (r.decision == "bank" and "the bank") or (r.decision == "disenchant" and "the enchanter") or "nobody"
  local how = decisionText(r)
  local verb = (r.decision == "rank-roll" and r.roll) and "The roll gave" or "The decision gave"
  local _, bh = o:banner("ovInfo", ix, y, iw, "info", nil, ("%s %s (%s). You are changing it."):format(verb, K.paint("ink", was), how:lower()))
  y = y + bh + 12
  o:text("ovDestL", "New destination", ix, y, { size = 12.5, color = "ink" })
  local dest = v.wname or v.dest
  local destLabel = (v.dest == "bank" and "Guild bank (the banker)") or (v.dest == "disenchant" and "Disenchant (the enchanter)") or v.wname or "Pick the new destination"
  o:dropdown("ovDest", ix, y + 20, iw, 28, { class = v.wname and v.wclass, text = destLabel, color = dest and (v.wname and K.classHex(v.wclass) or "ink") or "ink3",
    onClick = function(self)
      local items = {}
      for _, cnd in ipairs(candidates(r, "ms-roll")) do if cnd.name ~= r.wname then items[#items + 1] = { text = cnd.name, value = cnd.name, on = cnd.name == v.wname, cnd = cnd } end end
      items[#items + 1] = { sep = true }
      if api("ml", "isBoe", r.item, r.link) == true and r.decision ~= "bank" then items[#items + 1] = { text = "Guild bank (the banker)", value = "bank" } end
      if r.decision ~= "disenchant" then items[#items + 1] = { text = "Disenchant (the enchanter)", value = "disenchant" } end
      K.openMenu(self, items, function(val, it)
        if it and it.cnd then v.wname, v.winner, v.wclass, v.dest = it.cnd.name, it.cnd.guid, it.cnd.class, nil
        else v.dest, v.wname = val, nil end
        UI.redraw()
      end)
    end })
  y = y + 20 + 28 + 8
  -- a destination without wishlist priority gets an ordinary item only as MS / OS
  if v.wname and api("ml", "isCouncil", r.item) ~= true and not api("ml", "hasPriority", v.wname) then
    o:text("ovKindL", v.wname .. " has no wishlist priority: recorded as", ix, y, { size = 12, color = "warn", mid = 24 })
    o:seg("ovKind", ix + iw, y, { { "MS roll", nil, "ms" }, { "OS roll", nil, "os" } }, v.kind or "ms", { right = true, onPick = function(val) v.kind = val UI.redraw() end })
    y = y + 32
  end
  o:text("ovReasonL", "Reason · required", ix, y, { size = 12.5, color = "ink" })
  o:text("ovReasonR", "Shown in the public loot record on the website", ix + iw, y, { size = 11.5, color = "ink3", right = true })
  local valid = api("ml", "reason", v.reason or "") ~= nil and dest ~= nil
  local eb = o:edit("ovReason", ix, y + 20, iw, 30, { maxLetters = 400, placeholder = "Why the outcome changes", focusLook = true,
    onChange = function(t, user)
      if not user then return end
      v.reason = t
      local ok = api("ml", "reason", t) ~= nil and (v.wname or v.dest) ~= nil
      K.setButtonEnabled(o.w.ovSave, ok)
    end })
  if eb:GetText() ~= (v.reason or "") then eb:SetText(v.reason or "") end
  y = y + 20 + 30 + 10
  if v.err then
    local fs = o:text("ovErr", v.err, ix, y, { size = 11.5, color = "bad", w = iw, wrap = true })
    y = y + math.ceil(fs:GetHeight()) + 6
  end
  local _, w1 = o:button("ovSave", ix, y, "Save override", { variant = "pri", disabled = not valid, onClick = function()
    local ok, err = api("ml", "override", r.k, v.dest or v.wname, v.reason, v.kind)
    if ok then st.override = nil else v.err = ERR[err or ""] or ("Not saved (" .. tostring(err) .. ").") end
    UI.redraw()
  end })
  local _, w2 = o:button("ovCancel", ix + w1 + 8, y, "Cancel", { variant = "ghost", onClick = function() st.override = nil UI.redraw() end })
  o:text("ovSub", "Save is off until a reason is typed", ix + w1 + w2 + 22, y, { size = 11.5, color = "ink3", mid = 26,
    w = iw - w1 - w2 - 22, wrap = true })
  y = y + 26 + 12
  local fs = o:text("ovHelp", "3 to 200 characters. The reason is kept with the row, shown in the tracker and Review & send, sent to the site with the upload and shown in the public loot record on the website. The site strikes through the entry of whoever the item is recorded for.",
    ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true, spacing = 2 })
  y = y + math.ceil(fs:GetHeight()) + 14
  panelBox(o, x0, y0, w, y - y0)
end

-- ---------------------------------------------------------------- d3: review & send
local MARK_ERR = { perm = "Only the master looter, the raid leader or an officer can send this list.",
  ["no-raid"] = "No raid on the site matches this night, so the site can't take this list.",
  ["needs-winner"] = "Every item needs a decision first.", empty = "There is nothing to send yet." }
local function review(s) return api("loot", "review", s) or { total = 0, withWinner = 0, needsWinner = 0, notLinked = 0, checks = {}, byBoss = {}, needs = {}, overrides = {} } end
local function readyState(s) return api("loot", "readyState", s) or "empty" end
local function sendBlocked(s, rv)
  if not s then return true end
  if not canSend() then return true end
  if (rv.needsWinner or 0) > 0 then return true end
  for _, ch in ipairs(rv.checks or {}) do if ch.level == "error" then return true end end
  return (rv.total or 0) == 0
end
UI.lootSendBlocked = function() local s = session() return sendBlocked(s, review(s)) end

-- What is missing for a row and the fixes that apply (d3).
local function missing(r)
  local st = api("ml", "state", r.k)
  if st and st.council then return "Council item. Pick the destination the officers chose.", { { "Pick destination", "pri", "council" } } end
  local bind = st and (st.boe == true and " Bind on equip." or (st.boe == false and " Binds when picked up." or "")) or ""
  local fixes = {}
  if st and st.top and not st.allPassed then
    local names = {}
    for _, x in ipairs(st.top.raiders) do names[#names + 1] = x.name end
    fixes[#fixes + 1] = { "Wishlist rank", "pri", "rank-roll" }
    fixes[#fixes + 1] = { "MS / OS roll", "default", "ms-roll" }
    if st.boe == true then fixes[#fixes + 1] = { "Bank", "ghost", "bank" } end
    fixes[#fixes + 1] = { "Disenchant", "ghost", "disenchant" }
    return ("Rank %d: %s.%s"):format(st.top.rank, table.concat(names, ", "), bind), fixes
  end
  fixes[#fixes + 1] = { "MS / OS roll", "default", "ms-roll" }
  if st and st.boe == true then fixes[#fixes + 1] = { "Bank", "ghost", "bank" } end
  fixes[#fixes + 1] = { "Disenchant", "ghost", "disenchant" }
  local why = (st and st.data == false) and "No wishlist data." or (st and st.allPassed and "Everyone listed passed." or "Not on any list here.")
  return why .. bind, fixes
end

local function drawReview(c, st, bw, bh)
  local s = session()
  local rv = review(s)
  local rstate = readyState(s)
  local y = 0
  if st.markErr then
    local _, h = c:banner("markErr", 0, 0, bw, "bad", "Not sent.", st.markErr)
    y = h + 10
  elseif rstate == "ready" then
    local _, h = c:banner("marked", 0, 0, bw, "ok", "Ready to send.", "The list is in the outbox; Sync now reloads so the uploader can post it.")
    y = h + 10
  elseif rstate == "uploaded" then
    local _, h = c:banner("marked", 0, 0, bw, "ok", "Uploaded.", "The site has this loot list. New items or edits will unlock Mark ready to send again.")
    y = h + 10
  end
  for i, ch in ipairs(rv.checks or {}) do
    if ch.code == "perm" or ch.code == "no-raid" then
      local _, h = c:banner("err" .. i, 0, y, bw, ch.code == "no-raid" and "warn" or "bad", ch.text, ch.detail)
      y = y + h + 8
    end
  end
  local tw = math.floor((bw - 30) / 4)
  local nOver = #(rv.overrides or {})
  local stats = { { rv.total or 0, "items recorded", "ink" }, { rv.withWinner or 0, "decided", "ink" },
    { rv.needsWinner or 0, (rv.needsWinner == 1) and "needs a decision" or "need a decision", "warn" }, { nOver, "overridden, with a reason", "gold" } }
  local boxH = 72
  for i, t in ipairs(stats) do
    local x = (i - 1) * (tw + 10)
    c:box("st" .. i, x, y, tw, boxH, "bg2", "line")
    c:text("st" .. i .. "N", tostring(t[1]), x + 12, y + 9, { size = 22, narrow = true, color = (t[1] > 0 or i < 3) and t[3] or "ink" })
    -- 12 px inner padding on both sides, same on all four boxes, so a long label does not run to the edge.
    c:text("st" .. i .. "L", t[2], x + 12, y + 38, { size = 12, color = "ink3", w = tw - 24, wrap = true, spacing = 1 })
  end
  y = y + boxH
  y = c:sec("needSec", 0, y + 14, bw, "Needs a decision", "Sending unlocks when this list is empty")
  local needs = rv.needs or {}
  local xs, ws = K.cols(bw, { "fr", 80, 352 })
  if #needs == 0 then
    local _, h = c:banner("need0", 0, y, bw, "ok", "Every item has a decision.", nil)
    y = y + h + 6
  else
    c:hline("needTop", 0, y, bw)
    for i, t in ipairs({ "Item", "Boss", "What's missing" }) do c:text("nhd" .. i, t:upper(), xs[i] + 6, y + 1, { size = 10.5, color = "ink3", mid = 24 }) end
    c:hline("needHd", 0, y + 25, bw)
    y = y + 26
    for i, r in ipairs(needs) do
      if i > 3 then
        c:text("needMore", ("%s more on This raid."):format(#needs - 3), 6, y + 4, { size = 12, color = "ink3" })
        y = y + 20
        break
      end
      local key = "nd" .. i
      local why, fixes = missing(r)
      itemCell(c, key .. "It", xs[1] + 6, y, ws[1] - 12, r, 52)
      c:text(key .. "B", r.boss or "", xs[2], y, { size = 12.5, color = "ink3", mid = 52, w = ws[2], wrap = true })
      c:text(key .. "Why", why, xs[3], y + 6, { size = 12.5, color = "ink2", w = ws[3] })
      local bx = xs[3]
      local k = r.k
      for j, f in ipairs(fixes) do
        local action = f[3]
        local _, fw = c:button(key .. "A" .. j, bx, y + 24, f[1], { sm = true, variant = f[2], onClick = function()
          if not canSend() then return end
          if (action == "bank" or action == "disenchant") then
            local ok, err = api("ml", action, k)
            if not ok and err == "locked" then UI.editLoot(k, action) return end
            if not ok then st.markErr = ERR[err or ""] or tostring(err) end
            UI.redraw()
          elseif action == "ms-roll" and slotOf(k) then
            local ok = api("ml", "msosStart", k)
            if not ok then UI.editLoot(k, "ms-roll") else UI.redraw() end
          else
            UI.editLoot(k, action)
          end
        end })
        bx = bx + fw + 6
      end
      c:hline(key .. "L", 0, y + 52, bw)
      y = y + 53
    end
  end
  y = c:sec("ovSec", 0, y + 14, bw, "Overrides", "Your reason is sent with the upload and shown in the public loot record")
  if nOver == 0 then
    c:text("ov0", "No overrides.", 0, y, { size = 12.5, color = "ink3" })
    y = y + 22
  else
    c:hline("ovTop", 0, y, bw)
    for i, r in ipairs(rv.overrides) do
      if i > 2 then
        c:text("ovMore", ("%s more on This raid."):format(nOver - 2), 6, y + 4, { size = 12, color = "ink3" })
        y = y + 20
        break
      end
      local key = "ov" .. i
      itemCell(c, key .. "It", 6, y + 2, bw - 220, r, 24)
      local to = r.wname or (r.decision == "bank" and "Guild bank") or (r.decision == "disenchant" and "Disenchant") or "?"
      local _, cl = api("loot", "member", r.wname)
      local from = r.overFrom
      local tx = bw - 6
      local tn = c:text(key .. "To", to, tx, y + 2, { size = 13, color = r.wname and K.classHex(cl) or "ink2", right = true, mid = 24 })
      tx = tx - math.ceil(tn:GetStringWidth()) - 6
      if from then
        local ar = c:text(key .. "Arrow", "→", tx, y + 2, { size = 12, color = "ink3", right = true, mid = 24 })
        tx = tx - math.ceil(ar:GetStringWidth()) - 6
        local _, fcl = api("loot", "member", from)
        c:text(key .. "From", from, tx, y + 2, { size = 13, color = K.classHex(fcl), right = true, mid = 24 })
      else
        c:text(key .. "From", decisionText(r), tx, y + 2, { size = 12, color = "ink3", right = true, mid = 24 })
      end
      local fs = c:text(key .. "R", "Reason: " .. r.reason, 6, y + 28, { size = 12.5, color = "ink2", w = bw - 12, wrap = true })
      local h = 28 + math.ceil(fs:GetHeight()) + 8
      c:hline(key .. "L", 0, y + h, bw)
      y = y + h + 1
    end
  end
  for i, ch in ipairs(rv.checks or {}) do
    if ch.code == "not-linked" and y < bh - 70 then
      local _, h = c:banner("nl" .. i, 0, y + 10, bw, "warn", ch.text, "The site holds that row until an officer matches the name.")
      y = y + h + 10
    end
  end
  local decided = (rv.withWinner or 0)
  c:text("strike", ("The %s on This raid. After upload the site strikes each received item through on its destination's wishlist. Bank and Disenchant strike nothing."):format(
    decided == 1 and "decided item is" or (decided .. " decided items are")), 0, y + 10, { size = 12, color = "ink3", w = bw, wrap = true })
end

function page.foot(st)
  if st.tab ~= "review" then return nil end
  local s = session()
  local rv = review(s)
  local rstate = readyState(s)
  local combat = InCombatLockdown and InCombatLockdown() or false
  local buttons
  if rstate == "needs" then
    local blocked = sendBlocked(s, rv)
    buttons = {
      { "Mark ready to send", "pri", function()
        local ok, err = api("loot", "markReady", s)
        st.markErr = (not ok) and (MARK_ERR[err or ""] or ("Not sent (" .. tostring(err) .. ").")) or nil
        UI.redraw()
      end, blocked, "markReady" },
    }
  else
    buttons = {
      { "Sync now (reloads UI)", rstate == "ready" and "pri" or "ghost", function() UI.syncNow() end, combat, "sync" },
    }
  end
  return { text = ("Sends as one signed loot list from %s. Uploader on this PC, or a guildmate's relay."):format(UnitName("player") or "you"),
    buttons = buttons }
end

-- ---------------------------------------------------------------- history
local function isOfficer() return api("feed", "isOfficer") and true or false end

local HIST_ERR = {
  perm = "Only officers can edit past loot history.",
  reason = "Give a reason: 3 to 200 characters.",
  same = "Choose a different holder first.",
  ["not-in-raid"] = "Only someone who was in that raid (or Guild bank / Disenchant) can hold this item.",
  ["not-linked"] = "Link this character to the site before saving an edit.",
}

local function historyHolderEqual(a, b)
  if not a or not b then return false end
  if a.kind ~= b.kind then return false end
  if a.kind ~= "char" then return true end
  if a.guid and b.guid then return a.guid == b.guid end
  local fa, fb = fkey(a.name), fkey(b.name)
  return fa ~= nil and fa == fb
end

local function historyEffectiveHolder(r, pe)
  if pe then
    return { kind = pe.toKind, guid = pe.toGuid, name = pe.toName, class = pe.toClass }
  end
  return api("loot", "historyHolderOf", r) or { kind = "char", guid = r.winner, name = r.wname or K.charName(r.winner) or "?", class = K.charClass(r.winner) }
end

local function historyEffectiveMethod(r, pe)
  if pe then
    if pe.toKind == "bank" then return "Bank" end
    if pe.toKind == "disenchant" then return "Disenchant" end
    if r.method == "BANK" or r.method == "DE" then return "MS" end
  end
  return METHOD_TEXT[r.method or ""] or ""
end

local function drawHistoryHolder(c, key, x, y, w, h, holder, size)
  size = size or 13
  if holder.kind == "bank" or holder.kind == "disenchant" then
    c:icon(key .. "I", x, y, 16, holder.kind == "bank" and K.TEX.coin or K.TEX.disenchant, { mid = h })
    c:text(key .. "N", holder.kind == "bank" and "Guild bank" or "Disenchant", x + 23, y, { size = size, color = "ink2", mid = h, w = math.max(20, w - 23) })
  else
    local cl = holder.class or K.charClass(holder.guid)
    c:classIcon(key .. "I", x, y, 16, cl, { mid = h })
    c:text(key .. "N", holder.name or "?", x + 23, y, { size = size, color = K.classHex(cl), mid = h, w = math.max(20, w - 23) })
  end
end

function UI.editHistoryLoot(r)
  if not isOfficer() or type(r) ~= "table" then return end
  local st = UI.state("loot")
  local key = api("loot", "historyKey", r)
  local pe = api("loot", "historyEditFor", r)
  local recorded = api("loot", "historyHolderOf", r) or { kind = "char", guid = r.winner, name = r.wname or K.charName(r.winner) or "?", class = K.charClass(r.winner) }
  local sel = pe and { kind = pe.toKind, guid = pe.toGuid, name = pe.toName, class = pe.toClass } or recorded
  st.edit, st.override = nil, nil
  st.histEdit = {
    key = key,
    row = r,
    selected = { kind = sel.kind, guid = sel.guid, name = sel.name, class = sel.class },
    query = "",
    scroll = 0,
    reason = pe and pe.reason or "",
    err = nil,
  }
  st.tab = "history"
  UI.show("loot")
end

-- History edit side panel (mockup b2-officer-correct-panel.png): reuses panelFrame() to the right of UI.win.
local HIST_LIST_ROWS = 5
local function drawHistoryEdit(o, st)
  local he = st.histEdit
  if not he or not isOfficer() then st.histEdit = nil return end
  local r = he.row
  -- Re-sync against the current feed row if available.
  for _, x in ipairs(api("feed", "lootHistory") or {}) do
    if api("loot", "historyKey", x) == he.key then r = x he.row = x break end
  end
  if not r then st.histEdit = nil return end

  local x0, y0 = panelPos()
  local w = PW
  local ix, iw = x0 + 16, w - 32

  -- Header: item icon + quality-colored name, right label "History · officers", close X.
  local q, icon = 4, r.icon
  if ns.getItemInfo and r.item then
    local _, _, q2, _, _, _, _, _, _, ic = ns.getItemInfo(r.item)
    if q2 then q = q2 end
    if ic and not icon then icon = ic end
  end
  o:icon("heIcon", ix, y0 + 14, 22, icon or K.TEX.question)
  o:text("heItem", "[" .. (r.name or ("Item " .. tostring(r.item))) .. "]", ix + 30, y0 + 14, { size = 13, color = K.qualityHex(q), mid = 22, w = iw - 30 - 132 })
  o:itemHit("heItemTip", ix, y0 + 14, iw - 132, 22, {
    link = r.link, item = r.item, name = r.name, quality = q,
  })
  o:button("heClose", x0 + w - 16, y0 + 14, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() st.histEdit = nil UI.redraw() end })
  o:text("heRole", "History · officers", x0 + w - 16 - 22 - 10, y0 + 14, { size = 11.5, color = "ink3", right = true, mid = 22 })
  o:hline("heTL", x0, y0 + 48, w)

  local y = y0 + 60
  -- "Recorded for" + boss/date/method on the right, then current holder with class icon/color.
  local recorded = api("loot", "historyHolderOf", r) or { kind = "char", guid = r.winner, name = r.wname or K.charName(r.winner) or "?", class = K.charClass(r.winner) }
  o:text("heRecL", "Recorded for", ix, y, { size = 11.5, color = "ink3" })
  local metaParts = {}
  if r.boss and r.boss ~= "" then metaParts[#metaParts + 1] = r.boss end
  if r.at then metaParts[#metaParts + 1] = K.dateShort(r.at) end
  local mLabel = METHOD_TEXT[r.method or ""]
  if mLabel and mLabel ~= "" then metaParts[#metaParts + 1] = mLabel end
  o:text("heRecR", table.concat(metaParts, " · "), ix + iw, y, { size = 11.5, color = "ink3", right = true })
  y = y + 18
  drawHistoryHolder(o, "heRecH", ix, y, iw, 22, recorded, 12.5)
  y = y + 28

  -- "New holder": dropdown-style display box + search box + inline list of raid members (no group heading) + Guild bank / Disenchant.
  o:text("heNewL", "New holder", ix, y, { size = 12.5, color = "ink" })
  y = y + 20
  local sel = he.selected or recorded
  local selText = sel.kind == "bank" and "Guild bank" or (sel.kind == "disenchant" and "Disenchant" or (sel.name or "?"))
  local selColor = sel.kind == "char" and K.classHex(sel.class or K.charClass(sel.guid)) or "ink2"
  o:dropdown("heSel", ix, y, iw, 28, {
    class = sel.kind == "char" and (sel.class or K.charClass(sel.guid)) or nil,
    icon = sel.kind == "bank" and K.TEX.coin or (sel.kind == "disenchant" and K.TEX.disenchant or nil),
    text = selText,
    color = selColor,
    focus = true,
    onClick = function()
      local sb = o.w.heSearch
      if sb and sb.SetFocus then sb:SetFocus() end
    end,
  })
  y = y + 28 + 6

  local boxTop = y
  local searchH = 28
  local sb = o:edit("heSearch", ix + 1, y + 1, iw - 2, searchH, {
    size = 12,
    placeholder = "Type a name",
    onChange = function(t, user)
      if user then
        he.query = t or ""
        he.scroll = 0
        UI.redraw()
      end
    end,
  })
  if sb:GetText() ~= (he.query or "") then sb:SetText(he.query or "") end
  y = y + searchH + 1
  o:hline("heSearchLine", ix + 1, y, iw - 2)
  y = y + 2

  local qlow = (he.query or ""):gsub("^%s+", ""):gsub("%s+$", ""):lower()
  local allRaid = api("loot", "historyHolders", r) or {}
  local raidList = {}
  for _, h in ipairs(allRaid) do
    if qlow == "" or (h.name or ""):lower():find(qlow, 1, true) then
      raidList[#raidList + 1] = h
    end
  end
  local specials = {}
  for _, sp in ipairs({
    { kind = "bank", name = "Guild bank" },
    { kind = "disenchant", name = "Disenchant" },
  }) do
    if qlow == "" or sp.name:lower():find(qlow, 1, true) then
      specials[#specials + 1] = sp
    end
  end

  local rowH = 24
  local visRaid = math.min(#raidList, HIST_LIST_ROWS)
  local maxScroll = math.max(0, #raidList - HIST_LIST_ROWS)
  he.scroll = math.max(0, math.min(he.scroll or 0, maxScroll))

  -- Invisible wheel catcher over the raid member list when scrollable.
  if maxScroll > 0 then
    local wh = o:get("heListWheel", function(f)
      local fr = CreateFrame("Frame", nil, f)
      fr:EnableMouseWheel(true)
      return fr
    end)
    K.at(wh, o.frame, ix + 1, y, iw - 2, visRaid * rowH)
    wh:SetScript("OnMouseWheel", function(_, d)
      he.scroll = math.max(0, math.min(maxScroll, (he.scroll or 0) - d))
      UI.redraw()
    end)
  end

  local listW = maxScroll > 0 and (iw - 10) or (iw - 2)
  if #raidList == 0 and #specials == 0 then
    o:text("heNoMatch", "No matches", ix + 10, y, { size = 12, color = "ink3", mid = rowH })
    y = y + rowH
  else
    for i = 1, visRaid do
      local h = raidList[he.scroll + i]
      local ry = y + (i - 1) * rowH
      local isSel = historyHolderEqual(h, sel)
      local isCur = historyHolderEqual(h, recorded)
      if isSel then o:rect("heC" .. i .. "Bg", ix + 1, ry, listW, rowH, "sel", 1, "BACKGROUND", -2) end
      local cl = h.class or K.charClass(h.guid)
      o:classIcon("heC" .. i .. "I", ix + 8, ry, 16, cl, { mid = rowH })
      o:text("heC" .. i .. "N", h.name or "?", ix + 30, ry, { size = 12.5, color = K.classHex(cl), mid = rowH, w = listW - (isCur and 88 or 38) })
      if isCur then
        o:text("heC" .. i .. "Cur", "current", ix + listW - 8, ry, { size = 11, color = "ink3", right = true, mid = rowH })
      end
      local pick = h
      o:hit("heC" .. i .. "H", ix + 1, ry, listW, rowH, function()
        he.selected = { kind = "char", guid = pick.guid, name = pick.name, class = pick.class }
        he.err = nil
        UI.redraw()
      end)
    end
    if maxScroll > 0 then
      local listH = visRaid * rowH
      o:rect("heSbTrack", ix + iw - 6, y + 2, 3, listH - 4, "line", 1, "BORDER", 1)
      local th = math.max(16, math.floor((listH - 4) * visRaid / #raidList))
      local ty = y + 2 + math.floor((listH - 4 - th) * (he.scroll / maxScroll))
      o:rect("heSbThumb", ix + iw - 6, ty, 3, th, "gold2", 1, "ARTWORK", 1)
    end
    y = y + visRaid * rowH
    if #specials > 0 then
      if visRaid > 0 then
        o:hline("heSpecSep", ix + 1, y + 2, iw - 2)
        y = y + 5
      end
      for j, sp in ipairs(specials) do
        local ry = y + (j - 1) * rowH
        local isSel = historyHolderEqual(sp, sel)
        local isCur = historyHolderEqual(sp, recorded)
        if isSel then o:rect("heSp" .. j .. "Bg", ix + 1, ry, iw - 2, rowH, "sel", 1, "BACKGROUND", -2) end
        o:icon("heSp" .. j .. "I", ix + 8, ry, 16, sp.kind == "bank" and K.TEX.coin or K.TEX.disenchant, { mid = rowH })
        o:text("heSp" .. j .. "N", sp.name, ix + 30, ry, { size = 12.5, color = "ink2", mid = rowH, w = iw - (isCur and 90 or 40) })
        if isCur then
          o:text("heSp" .. j .. "Cur", "current", ix + iw - 10, ry, { size = 11, color = "ink3", right = true, mid = rowH })
        end
        local pick = sp
        o:hit("heSp" .. j .. "H", ix + 1, ry, iw - 2, rowH, function()
          he.selected = { kind = pick.kind, name = pick.name }
          he.err = nil
          UI.redraw()
        end)
      end
      y = y + #specials * rowH
    end
  end
  y = y + 2
  o:box("hePickerBox", ix, boxTop, iw, y - boxTop, "input", "line", { sub = -5 })
  y = y + 12

  -- Reason · required (3 to 200 characters), multi-line text box + helper.
  o:text("heReasonL", "Reason · required", ix, y, { size = 12.5, color = "ink" })
  o:text("heReasonR", "3 to 200 characters", ix + iw, y, { size = 11.5, color = "ink3", right = true })
  y = y + 20
  local different = not historyHolderEqual(recorded, sel)
  local reasonOk = api("loot", "cleanHistoryReason", he.reason or "") ~= nil
  local canSave = different and reasonOk
  local rb = o:edit("heReason", ix, y, iw, 56, {
    maxLetters = 400,
    multi = true,
    focusLook = true,
    onChange = function(t, user)
      if not user then return end
      he.reason = t or ""
      he.err = nil
      local ok = (not historyHolderEqual(recorded, he.selected or recorded)) and (api("loot", "cleanHistoryReason", he.reason) ~= nil)
      K.setButtonEnabled(o.w.heSave, ok)
    end,
  })
  if rb:GetText() ~= (he.reason or "") then rb:SetText(he.reason or "") end
  y = y + 56 + 6
  o:text("heReasonH", "Guild members see the reason on the site's loot record.", ix, y, { size = 11.5, color = "ink3", w = iw })
  y = y + 22

  -- Wishlist effect info note (adapts for Guild bank / Disenchant / same holder).
  local function paintHolder(h)
    if h.kind == "bank" then return K.paint("ink", "Guild bank") end
    if h.kind == "disenchant" then return K.paint("ink", "Disenchant") end
    return K.paint(K.classHex(h.class or K.charClass(h.guid)), h.name or "?")
  end
  local noteText
  if not different then
    noteText = "Choose a different holder to change who this item is recorded for."
  elseif recorded.kind == "char" and sel.kind == "char" then
    noteText = ("%s's entry is no longer struck through. %s's highest open copy is struck through with today's date."):format(paintHolder(recorded), paintHolder(sel))
  elseif recorded.kind == "char" and sel.kind ~= "char" then
    noteText = ("%s's entry is no longer struck through. %s strikes nothing through."):format(paintHolder(recorded), paintHolder(sel))
  elseif recorded.kind ~= "char" and sel.kind == "char" then
    noteText = ("%s's highest open copy is struck through with today's date."):format(paintHolder(sel))
  else
    noteText = "Neither Guild bank nor Disenchant strikes any wishlist entry through."
  end
  local _, bh = o:banner("heInfo", ix, y, iw, "info", nil, noteText)
  y = y + bh + 12

  if he.err then
    local fs = o:text("heErr", he.err, ix, y, { size = 11.5, color = "bad", w = iw, wrap = true })
    y = y + math.ceil(fs:GetHeight()) + 8
  end

  local _, sw = o:button("heSave", ix, y, "Save", {
    variant = "pri",
    disabled = not canSave,
    onClick = function()
      local ok, err = api("loot", "correctHistory", r, he.selected, he.reason)
      if ok then
        st.histEdit = nil
      else
        he.err = HIST_ERR[err or ""] or ("Not saved (" .. tostring(err) .. ").")
      end
      UI.redraw()
    end,
  })
  o:button("heCancel", ix + sw + 8, y, "Cancel", {
    variant = "ghost",
    onClick = function()
      st.histEdit = nil
      UI.redraw()
    end,
  })
  y = y + 26 + 14
  panelBox(o, x0, y0, w, y - y0)
end

-- Delete (a saved list on this PC): asks first, then removes the list from the saved variables and its upload from the
-- outbox (Loot.lua loot.deleteSession). Rows the site already has stay there.
local DELETE_POPUP = ADDON .. "_LOOT_DELETE"
UI.LOOT_DELETE_POPUP = DELETE_POPUP
local pendingDelete
function UI.confirmDeleteLoot(id, label)
  if not UI.showConfirm then return false end
  if UI.hideConfirm then UI.hideConfirm(true) end
  pendingDelete = id
  return UI.showConfirm({
    id = DELETE_POPUP,
    text = ("Delete the loot list for %s? It is removed from this computer and from the upload queue. Loot the site already has stays there."):format(label or "this raid"),
    button1 = "Delete",
    button2 = CANCEL or "Cancel",
    onAccept = function()
      local id2 = pendingDelete
      pendingDelete = nil
      if id2 then api("loot", "deleteSession", id2) end
      UI.redraw()
    end,
    onCancel = function()
      if pendingDelete == id then pendingDelete = nil end
    end,
  })
end

local MAX_SAVED = 6
-- "Saved on this PC": every loot list kept in the saved variables, newest first, each with a Delete button. Returns the
-- y below the section (0 when there are none).
local function drawSavedLists(c, st, bw)
  local lists = api("loot", "sessions") or {}
  if #lists == 0 then return 0 end
  local y = c:sec("hSavedSec", 0, 0, bw, "Saved on this PC", #lists > MAX_SAVED and ("newest " .. MAX_SAVED .. " of " .. #lists) or nil)
  c:hline("hSavedTop", 0, y, bw)
  y = y + 1
  for i = 1, math.min(MAX_SAVED, #lists) do
    local s = lists[i]
    local ry = y + (i - 1) * 34
    local label = api("loot", "instanceLabel", s) or s.raid or s.instance or "Raid"
    local n = #rows(s)
    local when = K.dateShort(s.startedAt) .. ", " .. K.time(s.startedAt)
    c:text("hS" .. i .. "D", when, 8, ry, { size = 12, color = "ink3", mid = 33 })
    c:text("hS" .. i .. "N", label, 150, ry, { size = 13, mid = 33, w = bw - 150 - 330 })
    c:text("hS" .. i .. "C", K.plural(n, "item"), bw - 320, ry, { size = 12, color = "ink3", mid = 33 })
    local w = waiting(s)
    if api("loot", "isRecording", s) then c:chip("hS" .. i .. "T", bw - 250, ry, "red", "Recording", { mid = 33 })
    elseif w > 0 then c:chip("hS" .. i .. "T", bw - 250, ry, "warn", w .. " pending upload", { mid = 33 })
    elseif s.sentAt then c:chip("hS" .. i .. "T", bw - 250, ry, "ok", "Sent", { mid = 33 })
    else c:chip("hS" .. i .. "T", bw - 250, ry, "mute", "Not sent", { mid = 33 }) end
    local id = s.id
    c:button("hS" .. i .. "X", bw - 8, ry, "Delete", { variant = "danger", sm = true, right = true, mid = 33,
      onClick = function() UI.confirmDeleteLoot(id, label .. ", " .. K.dateShort(s.startedAt)) end })
    c:hline("hS" .. i .. "L", 0, ry + 33, bw)
  end
  return y + math.min(MAX_SAVED, #lists) * 34 + 14
end

-- The site's loot history (feed loot section), below the lists saved on this PC.
local function drawHistory(c, st, bw, bh)
  local oy = drawSavedLists(c, st, bw)
  local officer = isOfficer()
  local list = api("feed", "lootHistory") or {}
  local rightText = officer and "Last 4 weeks · officers can edit who an item went to" or "Last 4 weeks"
  if oy > 0 or officer then
    oy = c:sec("hSiteSec", 0, oy, bw, "Site loot history", rightText) - 4
  end
  if #list == 0 then
    c:banner("histNone", 0, oy, bw, "info", "No loot history yet.", "The site's last four weeks of loot show up here after a sync.")
    return
  end
  local xs, ws
  if officer then
    xs, ws = K.cols(bw, { 54, 118, "fr", 128, 86, 46 }, 10, 8)
  else
    xs, ws = K.cols(bw, { 60, 150, "fr", 140, 90 })
  end
  c:hline("hTop", 0, oy, bw)
  local hd = { "Date", "Boss", "Item", "Winner", "Method" }
  for i, t in ipairs(hd) do c:text("hHd" .. i, t:upper(), xs[i], oy + 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("hHdLine", 0, oy + 27, bw)
  local y = oy + 28
  local nPending = officer and (api("loot", "pendingHistoryEdits") or 0) or 0
  local nRefused, refusedList = 0, {}
  if officer and ns.loot and ns.loot.refusedHistoryEdits then
    nRefused, refusedList = ns.loot.refusedHistoryEdits()
  end
  local footReserve = (nPending > 0 and 32 or 0) + (nRefused > 0 and 32 or 0)
  local fit = math.max(1, math.floor((bh - y - footReserve) / 34))
  local first = math.min(st.scroll or 0, math.max(0, #list - fit))
  st.scroll = first
  local selKey = st.histEdit and st.histEdit.key or nil
  for i = 1, math.min(fit, #list - first) do
    local r = list[first + i]
    local ry = y + (i - 1) * 34
    local rKey = api("loot", "historyKey", r)
    local pe = officer and api("loot", "historyEditFor", r) or nil
    local ref = officer and not pe and api("loot", "refusedHistoryEditFor", r) or nil
    if selKey and rKey == selKey then
      c:box("h" .. i .. "Sel", 0, ry, bw, 33, "bg3", "edge2", { sub = -7 })
    end
    if ref then
      c:rect("h" .. i .. "RefBar", 0, ry + 2, 3, 29, "bad", 1, "ARTWORK", 1)
    end
    c:text("h" .. i .. "D", K.dateShort(r.at), xs[1], ry, { size = 12, color = "ink3", mid = 33 })
    c:text("h" .. i .. "B", r.boss or "", xs[2], ry, { size = 12, color = "ink3", mid = 33, w = ws[2] })
    local q
    if ns.getItemInfo and r.item then local _, _, q2, _, _, _, _, _, _, ic = ns.getItemInfo(r.item) q = q2 r.icon = r.icon or ic end
    itemCell(c, "h" .. i .. "I", xs[3], ry, ws[3], { name = r.name, item = r.item, link = r.link, quality = q or 4, icon = r.icon }, 33)
    local holder = historyEffectiveHolder(r, pe)
    if holder.kind == "bank" or holder.kind == "disenchant" then
      c:icon("h" .. i .. "WI", xs[4], ry, 16, holder.kind == "bank" and K.TEX.coin or K.TEX.disenchant, { mid = 33 })
      c:text("h" .. i .. "W", holder.kind == "bank" and "Guild bank" or "Disenchant", xs[4] + 23, ry, { size = 13, color = "ink2", mid = 33, w = ws[4] - 23 })
    else
      local cl = holder.class or K.charClass(holder.guid)
      c:classIcon("h" .. i .. "WI", xs[4], ry, 16, cl, { mid = 33 })
      c:text("h" .. i .. "W", holder.name or "?", xs[4] + 23, ry, { size = 13, color = K.classHex(cl), mid = 33, w = ws[4] - 23 })
    end
    local mText = historyEffectiveMethod(r, pe)
    local reason = (pe and pe.reason) or api("feed", "lootReason", r)
    local note = api("feed", "lootNote", r) or (type(r.note) == "string" and r.note ~= "" and r.note or nil)
    local mx = xs[5]
    if reason or note then
      c:icon("h" .. i .. "NI", mx, ry, 12, K.TEX.note, { mid = 33, noBorder = true, vertex = pe and "warn" or "ffffff" })
      mx = mx + 16
      local tipReason, tipNote, tipPend = reason, note, pe ~= nil
      c:hit("h" .. i .. "NTip", xs[5], ry, ws[5], 33, nil, function(tip)
        if tipReason then
          tip:AddLine(tipPend and "Reason (pending upload)" or "Reason", 1, .82, 0)
          tip:AddLine(tipReason, 1, 1, 1, true)
          if tipNote and tipNote ~= tipReason then
            tip:AddLine("Note", 1, .82, 0)
            tip:AddLine(tipNote, 1, 1, 1, true)
          end
        else
          tip:AddLine("Note", 1, .82, 0)
          tip:AddLine(tipNote, 1, 1, 1, true)
        end
      end)
    end
    c:text("h" .. i .. "M", mText, mx, ry, { size = 12, color = "ink3", mid = 33, w = ws[5] - (mx - xs[5]) })
    if officer then
      local rowRef = r
      c:button("h" .. i .. "E", xs[6], ry, "Edit", { variant = "gold", sm = true, w = 44, mid = 33, onClick = function() UI.editHistoryLoot(rowRef) end })
    end
    c:hline("h" .. i .. "L", 0, ry + 33, bw)
  end
  local fy = y + math.min(fit, #list - first) * 34 + 10
  if nPending > 0 then
    local _, cw = c:chip("hPendChip", 0, fy, "warn", K.plural(nPending, "edit") .. " pending upload", { h = 21 })
    c:text("hPendHelp", "The note icon shows the reason for the edit.", cw + 12, fy, { size = 12, color = "ink3", mid = 21, w = bw - cw - 12 })
    fy = fy + 28
  end
  if nRefused > 0 then
    local refLabel = nRefused == 1 and "Edit refused" or (K.plural(nRefused, "edit") .. " refused")
    local _, rw = c:chip("hRefChip", 0, fy, "bad", refLabel, { h = 21 })
    local snap = refusedList
    c:hit("hRefTip", 0, fy, rw, 21, nil, function(tip)
      tip:AddLine(refLabel, 1, .35, .35)
      for _, rf in ipairs(snap) do
        local itemLabel = rf.itemName and ("[" .. rf.itemName .. "]") or ("Item " .. tostring(rf.item or "?"))
        local toLabel = rf.toKind == "bank" and "Guild bank" or (rf.toKind == "disenchant" and "Disenchant" or (rf.toName or "?"))
        local whyText = api("loot", "historyRefusalText", rf.refused) or tostring(rf.refused)
        tip:AddLine(("%s → %s"):format(itemLabel, toLabel), 1, .82, 0)
        tip:AddLine(whyText, 1, 1, 1, true)
      end
    end, true)
    local _, dw = c:button("hRefDismiss", bw, fy, "Dismiss", {
      variant = "ghost",
      sm = true,
      right = true,
      mid = 21,
      onClick = function()
        api("loot", "dismissHistoryRefusal")
        UI.redraw()
      end,
    })
    local helpText = nRefused == 1
      and (api("loot", "historyRefusalText", refusedList[1].refused) or "The site refused this edit.")
      or "The site refused these edits. Hover for details."
    c:text("hRefHelp", helpText, rw + 12, fy, { size = 12, color = "ink3", mid = 21, w = math.max(60, bw - rw - 12 - dw - 10) })
  end
end

function page.onTab(st)
  st.scroll, st.markErr = 0, nil
  st.edit, st.override, st.histEdit = nil, nil, nil
  if UI.lootPanel then UI.lootPanel:Hide() end
end
function page.render(c, st, bw, bh, o, ow, oh)
  st.tab = st.tab or "raid"
  if st.tab == "review" then
    drawReview(c, st, bw, bh)
    if UI.lootPanel then UI.lootPanel:Hide() end
  elseif st.tab == "history" then
    drawHistory(c, st, bw, bh)
    if st.histEdit and isOfficer() then
      local f = panelFrame()
      local pc = f.c
      pc:begin()
      drawHistoryEdit(pc, st)
      pc:finish()
      if st.histEdit then f:Show() else f:Hide() end
    else
      st.histEdit = nil
      if UI.lootPanel then UI.lootPanel:Hide() end
    end
  else
    drawRaid(c, st, bw, bh)
    if (st.override or st.edit) and canSend() then
      local f = panelFrame()
      local pc = f.c
      pc:begin()
      if st.override then st.edit = nil drawOverride(pc, st) else drawEdit(pc, st) end
      pc:finish()
      if st.override or st.edit then f:Show() else f:Hide() end
    else
      st.edit, st.override = nil, nil
      if UI.lootPanel then UI.lootPanel:Hide() end
    end
  end
end

UI.register(page)
