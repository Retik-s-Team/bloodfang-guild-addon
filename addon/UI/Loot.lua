-- Loot (mockup frames d1-d3): the live list of who got what this raid, the edit-winner panel, and Review & send. Everyone
-- sees their raid's list read-only; the master looter, the raid leader and officers edit and send (Q7/Q8).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "loot", label = "Loot" }
local TABS = { { label = "This raid", id = "raid" }, { label = "Review & send", id = "review" }, { label = "History", id = "history" } }
local METHODS = { { "MS", nil, "MS" }, { "OS", nil, "OS" }, { "Council", nil, "COUNCIL" }, { "Bank", nil, "BANK" }, { "DE", nil, "DE" }, { "Tier", nil, "TIER" } }
local METHOD_TEXT = { MS = "MS", OS = "OS", COUNCIL = "Council", BANK = "Bank", DE = "Disenchant", TIER = "Tier" }
local QUALITY_NAME = { [2] = "Uncommon", [3] = "Rare", [4] = "Epic", [5] = "Legendary" }
local STATUS = { pending = { "warn", "Pending upload" }, needs = { "bad", "Needs winner" }, edited = { "warn", "Edited · pending" },
  uploaded = { "ok", "Uploaded", true }, refused = { "bad", "Refused" } }

function page.tabs() return TABS end
function page.size() return 1000, 660 end
function page.head() return "Loot", "Who got what this raid. Fix it here, then send it to the site." end

local function session() return api("loot", "current") or (api("loot", "sessions") or {})[1] end
local function canSend() return api("loot", "canSend") and true or false end
local function statusOf(r, s) return api("loot", "status", r, s) or r.status or (r.winner and "pending" or "needs") end
local function rows(s)
  local out = {}
  for _, r in ipairs((s and s.rows) or {}) do
    if not r.gone and statusOf(r, s) ~= "removed" then out[#out + 1] = r end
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
  local s = session()
  if canSend() then
    local _, w = c:button("addRow", x, y, "+ Add a row", { sm = true, right = true, mid = 26, onClick = function() st.edit = { k = false, method = "MS", note = "" } UI.redraw() end })
    x = x - w - 8
  end
  local n = s and waiting(s) or 0
  if n > 0 then c:chip("pendingChip", x, y, "warn", n .. " pending upload", { right = true, mid = 26 }) end
end
function page.wheel(st, d) st.scroll = math.max(0, (st.scroll or 0) - d) end

-- Who a winner is: name, class (raid roster, then feed), or the bank / disenchant rows.
local function winnerOf(r)
  if r.winner or r.wname then
    local name = r.wname or K.charName(r.winner)
    local _, class = api("loot", "member", name)
    return name, class or K.charClass(r.winner)
  end
end
local function drawWinner(c, key, x, y, w, r, h)
  local name, class = winnerOf(r)
  if name then
    c:classIcon(key .. "I", x, y, 16, class, { mid = h })
    c:text(key .. "N", name, x + 23, y, { size = 13, color = K.classHex(class), mid = h, w = w - 23 })
  elseif r.method == "BANK" or r.method == "DE" then
    c:icon(key .. "I", x, y, 16, r.method == "BANK" and K.TEX.coin or K.TEX.disenchant, { mid = h })
    c:text(key .. "N", r.method == "BANK" and "Guild bank" or "Disenchanted", x + 23, y, { size = 13, color = "ink2", mid = h, w = w - 23 })
  else
    c:text(key .. "N", "- pick a winner", x, y, { size = 12, color = "bad", mid = h })
  end
end
local function methodText(r)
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
local function itemCell(c, key, x, y, w, r, h)
  local q = K.qualityHex(r.quality)
  local ic = c:icon(key .. "I", x, y, 22, r.icon or K.TEX.question, { mid = h })
  c:text(key .. "N", "[" .. (r.name or ("Item " .. tostring(r.item))) .. "]", x + 30, y, { size = 13, color = q, mid = h, w = w - 30 })
end

-- ---------------------------------------------------------------- d1
local function mlLine(s)
  local parts = {}
  local ml
  if api("loot", "isML") then ml = (UnitName("player") or "?") .. " (you)"
  elseif s and s.ml then ml = K.charName(s.ml) end
  if not ml and GetRaidRosterInfo and GetNumGroupMembers then
    for i = 1, (GetNumGroupMembers() or 0) do
      local name, _, _, _, _, _, _, _, _, _, isML = GetRaidRosterInfo(i)
      if isML then ml = name end
    end
  end
  if ml then parts[#parts + 1] = "Master looter: " .. ml end
  local th = GetLootThreshold and GetLootThreshold()
  if th and QUALITY_NAME[th] then parts[#parts + 1] = "threshold " .. QUALITY_NAME[th] end
  if not canSend() then parts[#parts + 1] = "read-only: the master looter, raid leader or officers edit and send" end
  return table.concat(parts, " · ")
end

local function drawRaid(c, st, bw, bh)
  local s = session()
  if not s then
    local _, h = c:banner("none", 0, 0, bw, "info", "No loot recorded yet.", "The tracker starts by itself at the first boss kill when you lead or master loot.")
    if canSend() then c:button("start", 0, h + 12, "Start recording", { onClick = function() api("loot", "start", true) UI.redraw() end }) end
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
  -- head row
  local x = 0
  local _, cw
  if s.recording then _, cw = c:chip("rec", 0, 0, "red", "Recording", { mid = 24 }) else _, cw = c:chip("rec", 0, 0, "mute", "Stopped", { mid = 24 }) end
  x = cw + 12
  local nm = c:text("raidName", (s.instance or "Raid") .. (s.raid and s.raid ~= s.instance and (" · " .. s.raid) or ""), x, 0, { size = 13, mid = 24 })
  x = x + math.ceil(nm:GetStringWidth()) + 12
  local bosses = {}
  local nb = 0
  for _, r in ipairs(all) do if r.boss and not bosses[r.boss] then bosses[r.boss] = true nb = nb + 1 end end
  nb = math.max(nb, tonumber(s.bosses) or 0)
  c:text("raidSub", ("%s · started %s · %s"):format(K.day(s.startedAt), K.time(s.startedAt), K.plural(nb, "boss", "bosses")), x, 0, { size = 12, narrow = true, color = "ink3", mid = 24 })
  st.filter = st.filter or "all"
  c:seg("filter", bw, 0, { { "All", #all, "all" }, { "Needs winner", nNeeds, "needs" }, { "Mine", nMine, "mine" } }, st.filter,
    { right = true, onPick = function(v) st.filter, st.scroll = v, 0 UI.redraw() end })
  -- table
  local y = 36
  local xs, ws = K.cols(bw, { 38, 84, "fr", 118, 84, 112, 22 })
  c:hline("tTop", 0, y, bw)
  local hd = { "Time", "Boss", "Item", "Winner", "Method", "Status" }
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
  local edit = canSend()
  local selK = st.edit and st.edit.k
  for i = 1, math.min(fit, #list - first) do
    local r = list[first + i]
    local key = "r" .. i
    local ry = y + (i - 1) * 34
    if r.k == selK then
      c:box(key .. "Sel", 0, ry, bw, 33, "bg3", "edge2", { sub = -7 })
    end
    c:text(key .. "T", K.hm(r.at), xs[1], ry, { size = 12, narrow = true, color = "ink3", mid = 33 })
    c:text(key .. "B", r.boss or "", xs[2], ry, { size = 12, color = "ink3", mid = 33, w = ws[2] })
    itemCell(c, key .. "It", xs[3], ry, ws[3], r, 33)
    drawWinner(c, key .. "W", xs[4], ry, ws[4], r, 33)
    c:text(key .. "M", methodText(r), xs[5], ry, { size = 12, narrow = true, color = "ink3", mid = 33, w = ws[5] })
    local stt = STATUS[statusOf(r, s)] or STATUS.pending
    c:chip(key .. "S", xs[6], ry, stt[1], stt[2], { check = stt[3], mid = 33 })
    if edit then
      local k = r.k
      local b = c:button(key .. "E", xs[7], ry + 5, "", { variant = "ghost", w = 22, h = 22, onClick = function() UI.editLoot(k) end })
      if not b.pen then b.pen = K.tex(b, "ARTWORK") b.pen:SetTexture(K.TEX.note) b.pen:SetSize(14, 14) b.pen:SetPoint("CENTER", b, "CENTER", 0, 0) end
      b.k = k
    end
    c:hline(key .. "L", 0, ry + 33, bw)
  end
  local ly = y + math.min(fit, #list - first) * 34 + 10
  c:text("ml", mlLine(s), 0, ly, { size = 12, narrow = true, color = "ink3", w = bw - 260 })
  local older = #list - first - fit
  if older > 0 then
    local names, seen = {}, {}
    for i = first + fit + 1, #list do local b = list[i].boss if b and not seen[b] then seen[b] = true names[#names + 1] = b end end
    c:text("older", ("%s · %s"):format(K.plural(older, "older row"), table.concat(names, ", ")), bw, ly, { size = 12, narrow = true, color = "ink3", right = true, w = 250 })
  end
end

-- ---------------------------------------------------------------- d2: edit winner
function UI.editLoot(k)
  local st = UI.state("loot")
  local r = api("loot", "row", k)
  if not r then
    for _, x in ipairs(rows(session())) do if x.k == k then r = x end end
  end
  if not r then return end
  local name, class = winnerOf(r)
  st.edit = { k = k, winner = r.winner, wname = name, wclass = class, method = r.method or "MS", note = r.note or "" }
  -- No winner yet: the best roll heard is the suggestion (d2).
  local top = not name and (api("loot", "rollsFor", k) or {})[1]
  if top and top.name then
    local g, cl = api("loot", "member", top.name)
    st.edit.wname, st.edit.winner, st.edit.wclass = top.name, top.guid or g, cl
    if top.kind == "MS" or top.kind == "OS" then st.edit.method = top.kind end
  end
  st.tab = "raid"
  UI.show("loot")
end

local function candidates(r)
  local out, seen = {}, {}
  local function add(name, class, guid)
    if name and not seen[name] then seen[name] = true out[#out + 1] = { name = name, class = class, guid = guid } end
  end
  for _, x in ipairs(api("loot", "rollsFor", r.k) or r.rolls or {}) do local g, cl = api("loot", "member", x.name) add(x.name, cl, x.guid or g) end
  if GetNumGroupMembers and GetRaidRosterInfo then
    for i = 1, (GetNumGroupMembers() or 0) do
      local name, _, _, _, _, class = GetRaidRosterInfo(i)
      if name then local g = api("loot", "member", name) add(name, class, g) end
    end
  end
  return out
end

local function drawEdit(o, st, ow, oh)
  local e = st.edit
  local s = session()
  local r
  if e.k then for _, x in ipairs(rows(s)) do if x.k == e.k then r = x end end end
  if e.k and not r then st.edit = nil return end
  local w = 330
  local x0, y0 = ow - 24 - w, 4
  local ix, iw = x0 + 18, w - 36
  local y
  if r then
    o:icon("edIcon", ix, y0 + 14, 22, r.icon or K.TEX.question)
    o:text("edItem", "[" .. (r.name or "?") .. "]", ix + 30, y0 + 14, { size = 13, color = K.qualityHex(r.quality), mid = 22, w = iw - 30 - 30 })
  else
    o:text("edItem", "Add a row", ix, y0 + 14, { size = 16, color = "gold", mid = 22 })
  end
  o:button("edClose", x0 + w - 18, y0 + 14, "x", { variant = "ghost", w = 22, h = 22, right = true, onClick = function() st.edit = nil UI.redraw() end })
  o:hline("edTL", x0, y0 + 48, w)
  y = y0 + 49 + 14
  if not r then
    -- a new row: item (link or id) and boss
    o:text("edItemL", "Item " .. K.paint("ink3", "· shift-click an item or type its ID"), ix, y, { size = 12, color = "ink2" })
    o:edit("edItemBox", ix, y + 21, iw, 28, { onChange = function(t, user) if user then e.itemText = t end end })
    y = y + 21 + 28 + 12
    o:text("edBossL", "Boss", ix, y, { size = 12, color = "ink2" })
    o:edit("edBossBox", ix, y + 21, iw, 28, { onChange = function(t, user) if user then e.boss = t end end })
    y = y + 21 + 28 + 12
  else
    local rolls = api("loot", "rollsFor", r.k) or r.rolls or {}
    local first, last
    for _, x in ipairs(rolls) do
      if x.at then first = math.min(first or x.at, x.at) last = math.max(last or x.at, x.at) end
    end
    o:text("edRollsL", "Rolls heard", ix, y, { size = 12, color = "ink2" })
    if first then o:text("edRollsT", K.hm(first) .. "-" .. K.time(last), ix + iw, y, { size = 11.5, narrow = true, color = "ink3", right = true }) end
    y = y + 21
    o:hline("edRollsTop", ix, y, iw)
    if #rolls == 0 then
      o:text("edNoRolls", "No rolls heard for this item.", ix + 6, y + 1, { size = 12, color = "ink3", mid = 27 })
      y = y + 28
    end
    for i, x in ipairs(rolls) do
      if i > 5 then break end
      local sel = e.wname == x.name
      local ry = y + 1 + (i - 1) * 28
      if sel then o:box("edR" .. i .. "Sel", ix, ry, iw, 27, "bg3", "edge2", { sub = -5 }) end
      local _, cl = api("loot", "member", x.name)
      o:classIcon("edR" .. i .. "I", ix + 6, ry, 16, cl, { mid = 27 })
      o:text("edR" .. i .. "N", x.name or "?", ix + 29, ry, { size = 13, color = K.classHex(cl), mid = 27 })
      o:text("edR" .. i .. "V", tostring(x.roll or ""), ix + iw - 6 - 30 - 12, ry, { size = 12, narrow = true, color = sel and "gold" or "ink", right = true, mid = 27 })
      o:text("edR" .. i .. "K", x.kind or "", ix + iw - 6, ry, { size = 12, color = "ink3", right = true, mid = 27 })
      local name, guid = x.name, x.guid
      o:hit("edR" .. i .. "H", ix, ry, iw, 27, function()
        e.wname, e.winner, e.wclass = name, guid or api("loot", "member", name), cl
        if x.kind == "MS" or x.kind == "OS" then e.method = x.kind end
        UI.redraw()
      end)
      o:hline("edR" .. i .. "L", ix, ry + 27, iw)
    end
    y = y + 1 + math.min(#rolls, 5) * 28 + 12
  end
  -- winner
  o:text("edWinL", "Winner", ix, y, { size = 12, color = "ink2" })
  local list = r and candidates(r) or candidates({ k = false, rolls = {} })
  o:dropdown("edWinner", ix, y + 21, iw, 28, { class = e.wclass, text = e.wname or "Pick a winner", color = e.wname and K.classHex(e.wclass) or "ink3",
    onClick = function(self)
      local items = {}
      for _, cnd in ipairs(list) do items[#items + 1] = { text = cnd.name, value = cnd.name, on = cnd.name == e.wname, cnd = cnd } end
      if #items == 0 then items[1] = { text = "Nobody in your raid", disabled = true } end
      K.openMenu(self, items, function(_, it) e.wname, e.winner, e.wclass = it.cnd.name, it.cnd.guid, it.cnd.class UI.redraw() end)
    end })
  y = y + 21 + 28 + 12
  o:text("edMethL", "Method", ix, y, { size = 12, color = "ink2" })
  o:seg("edMethod", ix, y + 21, METHODS, e.method, { fill = true, w = iw, h = 26, onPick = function(v) e.method = v UI.redraw() end })
  y = y + 21 + 26 + 12
  o:text("edNoteL", "Note " .. K.paint("ink3", "· optional"), ix, y, { size = 12, color = "ink2" })
  local eb = o:edit("edNote", ix, y + 21, iw, 28, { placeholder = "e.g. traded after the raid", maxLetters = 140,
    onChange = function(t, user) if user then e.note = t end end })
  if eb:GetText() ~= (e.note or "") then eb:SetText(e.note or "") end
  y = y + 21 + 28 + 14
  if e.err then o:text("edErr", e.err, ix, y - 6, { size = 11.5, color = "bad", w = iw }) y = y + 14 end
  o:hline("edFL", x0, y, w)
  local fy = y + 12
  local _, w1 = o:button("edSave", ix, fy, "Save", { variant = "pri", onClick = function()
    if r then
      local f = { method = e.method, note = e.note }
      if e.wname then f.winner, f.wname = e.winner, e.wname end
      local ok, err = api("loot", "edit", r.k, f)
      if ok then st.edit = nil else e.err = "Not saved (" .. tostring(err) .. ")." end
    else
      local text = e.itemText or ""
      local id = tonumber(text:match("item:(%d+)") or text:match("^%s*(%d+)%s*$"))
      if not id then e.err = "Shift-click the item into the box, or type its item ID." UI.redraw() return end
      local name, q, icon = text:match("%[(.-)%]"), 4, nil
      if GetItemInfo then local n2, _, q2, _, _, _, _, _, _, ic = GetItemInfo(id) name, q, icon = n2 or name, q2 or q, ic end
      local row = api("loot", "addRow", { item = id, name = name, quality = q, icon = icon, boss = (e.boss and e.boss ~= "") and e.boss or nil,
        winner = e.winner, wname = e.wname, method = e.method, note = (e.note ~= "" and e.note) or nil })
      if row then st.edit = nil else e.err = "The row wasn't added." end
    end
    UI.redraw()
  end })
  -- Give: master looter only, while this item is in the open loot window.
  local ps = api("loot", "popupState")
  if r and ps and e.wname then
    local slot
    for _, it in ipairs(ps.items or { ps }) do if it.k == r.k then slot = it.slot end end
    if slot then
      o:button("edGive", ix + w1 + 8, fy, "Give to " .. e.wname, { onClick = function() api("loot", "give", slot, e.wname) st.edit = nil UI.redraw() end })
    end
  end
  if r then
    o:button("edRemove", ix + iw, fy + 2, "Remove row", { variant = "danger", sm = true, right = true, onClick = function()
      api("loot", "remove", r.k) st.edit = nil UI.redraw()
    end })
  end
  local h = fy + 26 + 12 - y0
  o:box("edBox", x0, y0, w, h, "bg", "edge", { sub = -6 })
  o:hit("edSwallow", x0, y0, w, h, function() end)
  o.w.edSwallow:SetFrameLevel(o.frame:GetFrameLevel())
end

-- ---------------------------------------------------------------- d3: review & send
local MARK_ERR = { perm = "Only the master looter, the raid leader or an officer can send this list.",
  ["no-raid"] = "No raid on the site matches this night, so the site can't take this list.",
  ["needs-winner"] = "Every row needs a winner first.", empty = "There is nothing to send yet." }
local function review(s) return api("loot", "review", s) or { total = 0, withWinner = 0, needsWinner = 0, notLinked = 0, checks = {}, byBoss = {} } end
local function sendBlocked(s, rv)
  if not s then return true end
  if not canSend() then return true end
  if (rv.needsWinner or 0) > 0 then return true end
  for _, ch in ipairs(rv.checks or {}) do if ch.level == "error" then return true end end
  return (rv.total or 0) == 0
end
UI.lootSendBlocked = function() local s = session() return sendBlocked(s, review(s)) end

local function drawReview(c, st, bw, bh)
  local s = session()
  local rv = review(s)
  local y = 0
  if st.markErr then
    local _, h = c:banner("markErr", 0, 0, bw, "bad", "Not sent.", st.markErr)
    y = h + 10
  elseif st.marked then
    local _, h = c:banner("marked", 0, 0, bw, "ok", "Ready to send.", "The list is in the outbox; Sync now reloads so the uploader can post it.")
    y = h + 10
  end
  local tw = math.floor((bw - 30) / 4)
  local stats = { { rv.total or 0, "items recorded", "ink" }, { rv.withWinner or 0, "with a winner", "ink" },
    { rv.needsWinner or 0, (rv.needsWinner == 1) and "needs a winner" or "need a winner", "bad" }, { rv.notLinked or 0, "winner not linked", "warn" } }
  for i, t in ipairs(stats) do
    local x = (i - 1) * (tw + 10)
    c:box("st" .. i, x, y, tw, 62, "bg2", "line")
    c:text("st" .. i .. "N", tostring(t[1]), x + 12, y + 9, { size = 22, narrow = true, color = (t[1] > 0 or i < 3) and t[3] or "ink" })
    c:text("st" .. i .. "L", t[2], x + 12, y + 38, { size = 12, color = "ink3" })
  end
  y = y + 62
  y = c:sec("checkSec", 0, y + 16, bw, "Check before sending")
  local checks = rv.checks or {}
  if #checks == 0 then
    local _, h = c:banner("ck0", 0, y, bw, "ok", "Nothing blocks sending.", nil)
    y = y + h + 6
  end
  for i, ch in ipairs(checks) do
    if i > 4 then break end
    local tone = ch.level == "error" and "bad" or ch.level == "warn" and "warn" or "info"
    local rest
    if ch.code == "needs-winner" then rest = "Pick one or remove the row."
    elseif ch.code == "not-linked" then rest = "The site holds this row until an officer matches the name."
    end
    local k = ch.k
    local bold, text = ch.text, rest
    if tone == "info" then bold, text = nil, ch.text end
    local _, h = c:banner("ck" .. i, 0, y, bw, tone, bold, text,
      (ch.code == "needs-winner" and k and canSend()) and { action = "Fix", onAction = function() UI.editLoot(k) end } or nil)
    y = y + h + 6
  end
  local sub = s and ((s.instance or "Raid") .. (s.raid and s.raid ~= s.instance and (" · " .. s.raid) or "") .. " · " .. K.day(s.startedAt)) or nil
  y = c:sec("bossSec", 0, y + 10, bw, "By boss", sub)
  c:hline("bossTop", 0, y, bw)
  local xs, ws = K.cols(bw, { 240, 80, "fr" })
  local fit = math.max(0, math.floor((bh - y - 1) / 35))
  for i, b in ipairs(rv.byBoss or {}) do
    if i > fit then break end
    local ry = y + 1 + (i - 1) * 35
    c:text("bb" .. i, b.boss or "?", xs[1], ry, { size = 13, mid = 34, w = ws[1] })
    c:text("bb" .. i .. "N", K.plural(b.count or 0, "item"), xs[2], ry, { size = 12, narrow = true, color = "ink3", mid = 34 })
    local wn = b.winners or {}
    local shown = {}
    for j = 1, math.min(4, #wn) do shown[j] = wn[j] end
    local txt = table.concat(shown, ", ") .. (#wn > 4 and (" and " .. (#wn - 4) .. " more") or "")
    c:text("bb" .. i .. "W", txt, xs[3], ry, { size = 12, color = "ink3", mid = 34, w = ws[3] })
    c:hline("bb" .. i .. "L", 0, ry + 34, bw)
  end
end

function page.foot(st)
  if st.tab ~= "review" then return nil end
  local s = session()
  local rv = review(s)
  local blocked = sendBlocked(s, rv)
  return { text = ("Sends as one signed loot list from %s. Uploader on this PC, or a guildmate's relay."):format(UnitName("player") or "you"),
    buttons = {
      { "Back", "ghost", function() st.tab = "raid" UI.redraw() end, false, "back" },
      { "Mark ready to send", "pri", function()
        local ok, err = api("loot", "markReady", s)
        st.markErr = (not ok) and (MARK_ERR[err or ""] or ("Not sent (" .. tostring(err) .. ").")) or nil
        st.marked = ok and true or nil
        UI.redraw()
      end, blocked, "markReady" },
    } }
end

-- ---------------------------------------------------------------- history (feed loot section)
local function drawHistory(c, st, bw, bh)
  local list = api("feed", "lootHistory") or {}
  if #list == 0 then
    c:banner("histNone", 0, 0, bw, "info", "No loot history yet.", "The site's last four weeks of loot show up here after a sync.")
    return
  end
  local xs, ws = K.cols(bw, { 60, 150, "fr", 140, 90 })
  c:hline("hTop", 0, 0, bw)
  local hd = { "Date", "Boss", "Item", "Winner", "Method" }
  for i, t in ipairs(hd) do c:text("hHd" .. i, t:upper(), xs[i], 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("hHdLine", 0, 27, bw)
  local y = 28
  local fit = math.max(1, math.floor((bh - y) / 34))
  local first = math.min(st.scroll or 0, math.max(0, #list - fit))
  st.scroll = first
  for i = 1, math.min(fit, #list - first) do
    local r = list[first + i]
    local ry = y + (i - 1) * 34
    c:text("h" .. i .. "D", K.dateShort(r.at), xs[1], ry, { size = 12, narrow = true, color = "ink3", mid = 33 })
    c:text("h" .. i .. "B", r.boss or "", xs[2], ry, { size = 12, color = "ink3", mid = 33, w = ws[2] })
    local q
    if GetItemInfo and r.item then local _, _, q2, _, _, _, _, _, _, ic = GetItemInfo(r.item) q = q2 r.icon = r.icon or ic end
    itemCell(c, "h" .. i .. "I", xs[3], ry, ws[3], { name = r.name, item = r.item, quality = q or 4, icon = r.icon }, 33)
    local cl = K.charClass(r.winner)
    c:classIcon("h" .. i .. "WI", xs[4], ry, 16, cl, { mid = 33 })
    c:text("h" .. i .. "W", r.wname or K.charName(r.winner) or "?", xs[4] + 23, ry, { size = 13, color = K.classHex(cl), mid = 33, w = ws[4] - 23 })
    c:text("h" .. i .. "M", METHOD_TEXT[r.method or ""] or "", xs[5], ry, { size = 12, narrow = true, color = "ink3", mid = 33 })
    c:hline("h" .. i .. "L", 0, ry + 33, bw)
  end
end

function page.onTab(st) st.scroll, st.markErr, st.marked = 0, nil, nil end
function page.render(c, st, bw, bh, o, ow, oh)
  st.tab = st.tab or "raid"
  if st.tab == "review" then drawReview(c, st, bw, bh)
  elseif st.tab == "history" then drawHistory(c, st, bw, bh)
  else
    drawRaid(c, st, bw, bh)
    if st.edit and canSend() then drawEdit(o, st, ow, oh) else st.edit = nil end
  end
end

UI.register(page)
