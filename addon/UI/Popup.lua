-- Master-loot popup (mockups addon-loot-v1 e, e2, e-pass, e-pass-done, e-pass-override): docked to the right of the default
-- loot window, only for the master looter while the loot method is Master loot (never in group loot). One item at a time
-- with who is in line for it (MasterLoot.lua), the rank roll, MS / OS, Bank and Disenchant; the other items that still
-- need a decision below. The raider's roll prompt (e-raider, d2-raider, d2-raider-min): a countdown, Roll / Pass or
-- MS / OS / Pass, minimizable, never closable; one-line notes for raiders who are not prompted; and the one-line raider
-- toast for loot received while the tracker records (Q9). None of them takes keyboard focus except the reason box.
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local W = 500          -- the mockup popup's width
local RW = 460         -- the raider dialog's width
local pop, rp, toast
local sel              -- row k shown in the popup (nil: the first item that needs a decision)
local ovr              -- the "Start the MS / OS roll anyway?" dialog: { k, reason }
local ticker

local function scale(f) f:SetScale(UI.baseScale() * UI.userScale()) end
local function clock() return GetTime and GetTime() or 0 end
local function left(endsAt) return math.max(0, math.ceil((endsAt or 0) - clock())) end
local function mmss(sec) sec = math.max(0, math.ceil(sec or 0)) return ("%d:%02d"):format(math.floor(sec / 60), sec % 60) end
UI.mmss = mmss

-- Parse an ISO-8601 UTC timestamp ("YYYY-MM-DDTHH:MM:SSZ") to Unix seconds, or nil.
local function parseIsoUtc(s)
  if type(s) ~= "string" then return nil end
  local y, mo, d, h, mi, sc = s:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)[Tt](%d%d):(%d%d):(%d%d)%.?%d*[Zz]$")
  if not y then return nil end
  y, mo, d, h, mi, sc = tonumber(y), tonumber(mo), tonumber(d), tonumber(h), tonumber(mi), tonumber(sc)
  if mo < 1 or mo > 12 or d < 1 or d > 31 or h > 23 or mi > 59 or sc > 60 then return nil end
  if mo <= 2 then y = y - 1 mo = mo + 12 end
  local era = math.floor(y / 400)
  local yoe = y - era * 400
  local doy = math.floor((153 * (mo - 3) + 2) / 5) + d - 1
  local doe = yoe * 365 + math.floor(yoe / 4) - math.floor(yoe / 100) + doy
  local days = era * 146097 + doe - 719468
  return days * 86400 + h * 3600 + mi * 60 + sc
end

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
  pop:EnableMouse(true)
  pop:SetSize(W, 100)
  pop:Hide()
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
  if st.boe == true then return "Binds when equipped" elseif st.boe == false then return "Binds when picked up" end
  return "Binding unknown"
end
local function queueTag(st)
  if st.council then return "Council item" end
  local top = st.top
  if top then return ("Rank %d · %s"):format(top.rank, K.plural(#top.raiders, "raider")) end
  return "Not on any list" .. (st.boe and " · BoE" or "")
end
local PASS = { pass = { "mute", "Passed", true }, timeout = { "mute", "Passed (time ran out)", true } }

local function wrapText(c, key, str, x, y, w, o)
  o = o or {}
  local fs = c:text(key, str, x, y, { size = o.size or 12, narrow = o.narrow ~= false, color = o.color or "ink3", w = w, wrap = true, spacing = 2 })
  return math.ceil(fs:GetHeight())
end

-- ---------------------------------------------------------------- master-loot popup
local function drawItem(c, st, it, y)
  local r = st.row
  c:icon("itIc", 12, y + 8, 34, it.icon or r.icon or K.TEX.question)
  local nm = c:text("itN", "[" .. (it.name or r.name or "?") .. "]", 56, y + 8, { size = 14, color = K.qualityHex(it.quality or r.quality), mid = 34, w = W - 56 - 150 })
  local nx = 56 + math.min(math.ceil(nm:GetStringWidth()), W - 56 - 150) + 10
  c:text("itBind", bindText(st), nx, y + 8, { size = 12.5, color = "ink3", mid = 34 })
  local p = st.prompt
  if p then
    c:chip("promptChip", W - 12, y + 8, "warn", "Prompt open · " .. mmss(left(p.endsAt)), { right = true, mid = 34 })
  elseif st.last and not st.last.open then
    c:chip("promptChip", W - 12, y + 8, "warn", "Prompt closed", { right = true, mid = 34 })
  end
  return y + 50
end

local function drawRound(c, st, p, y, iw)
  local x = 12
  local passed, total = 0, #p.names
  for _, n in ipairs(p.names) do local a = p.answers[n:lower()] if a == "pass" or a == "timeout" then passed = passed + 1 end end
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
    for _, n in ipairs(p.names) do if p.answers[n:lower()] == "roll" or p.answers[n:lower()] == "pass" then rows[#rows + 1] = n end end
    table.sort(rows, function(a, b)
      local ra, rb = p.rolls[a:lower()], p.rolls[b:lower()]
      local ka, kb = ra and (ra.kind == "MS" and 2 or 1) or 0, rb and (rb.kind == "MS" and 2 or 1) or 0
      if ka ~= kb then return ka > kb end
      return (ra and ra.roll or 0) > (rb and rb.roll or 0)
    end)
  end
  for i, n in ipairs(rows) do
    if i > 6 then break end
    local ry = y + (i - 1) * 32
    names(c, "pr" .. i, x, ry, { n }, 31)
    local a = p.answers[n:lower()]
    local rl = p.rolls[n:lower()]
    if rl then
      c:chip("pr" .. i .. "S", W - 20, ry, "gold", (rl.kind == "Roll" and "Rolled " or (rl.kind .. " ")) .. rl.roll, { right = true, mid = 31 })
    elseif PASS[a] then
      c:chip("pr" .. i .. "S", W - 20, ry, PASS[a][1], PASS[a][2], { right = true, mid = 31, check = true })
    else
      c:chip("pr" .. i .. "S", W - 20, ry, "warn", "Waiting", { right = true, mid = 31 })
    end
    c:hline("pr" .. i .. "Line", x, ry + 31, iw)
  end
  y = y + math.min(#rows, 6) * 32 + 8
  if #rows == 0 then c:text("prNone", "No answers yet.", x, y - 4, { size = 12, color = "ink3" }) y = y + 16 end
  y = y + timeline(c, "tl", x, y, iw, p.open and p.endsAt or 0, p.secs) + 6
  local help
  if p.kind == "R" then help = "Each of them got Roll / Pass. If nobody answers in time, that counts as Pass."
  else help = "Raiders answer MS (/roll 100), OS (/roll 99) or Pass. Any MS roll beats every OS roll. No answer counts as Pass." end
  local sk = p.kind == "R" and skippedText(st.line)
  if sk then help = help .. " " .. sk end
  y = y + wrapText(c, "prHelp", help, x, y, iw) + 4
  return y
end

local function drawLine(c, st, y, iw)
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
    c:button("rollBtn", x, y, "Give to " .. who, { variant = "pri", onClick = function()
      api("ml", "rankStart", k)
      api("ml", "give", k)
      UI.drawPopup()
    end })
    c:text("rollSub", ("Rank %d · only one: no roll"):format(top.rank), x + c.w.rollBtn:GetWidth() + 14, y, { size = 12.5, color = "ink3", mid = 26 })
  else
    local n = #top.raiders
    local busy = api("ml", "openPrompt") ~= nil
    c:button("rollBtn", x, y, ("Roll for the %d at rank %d"):format(n, top.rank), { variant = "pri", disabled = busy, onClick = function()
      api("ml", "rankStart", k)
      UI.drawPopup()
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

local function drawMsOs(c, st, y, iw)
  local x = 12
  local k = st.k
  local locked = st.msosLocked or st.prompt ~= nil
  local running = st.prompt and st.prompt.kind ~= "R"
  local _, bw = c:button("msos", x, y, "Start MS / OS roll", { variant = locked and "ghost" or "pri", disabled = locked or running, onClick = function()
    api("ml", "msosStart", k)
    UI.drawPopup()
  end })
  local label
  if running then label = "Running · every raider gets MS / OS / Pass"
  elseif st.prompt and st.prompt.kind == "R" then
    local waiting = {}
    for _, n in ipairs(st.prompt.names) do if not st.prompt.answers[n:lower()] then waiting[#waiting + 1] = n end end
    label = "Locked until " .. (#waiting > 0 and joinNames(waiting) or "the round ends") .. (#waiting == 1 and " passes" or (#waiting > 1 and " pass" or ""))
  elseif st.msosLocked then label = "Locked: MS / OS opens only after every raider listed here has passed"
  elseif st.allPassed then label = "Everyone listed passed · every raider gets MS / OS / Pass"
  else label = ("Every raider gets MS / OS / Pass · %d s"):format(st.rollTime) end
  local link = locked and not running
  local lw = iw - bw - 14
  local need = K.textHeight(label, 12.5, true, lw)
  local oneLine = K.textHeight("M", 12.5, true, lw)
  local fits = link and need <= oneLine and (iw - bw - 14 - 130) >= 0 and K.textHeight(label, 12.5, true, iw - bw - 14 - 130) <= oneLine
  if fits then lw = iw - bw - 14 - 130 end
  local fs = c:text("msosSub", label, x + bw + 14, y + 5, { size = 12.5, color = "ink3", w = lw, wrap = true })
  local th = math.max(26, math.ceil(fs:GetHeight()) + 10)
  if link then
    local ly = fits and (y + 4) or (y + th + 2)
    c:button("override", x + iw, ly, "Override and start…", { variant = "link", right = true, size = 12, onClick = function()
      ovr = { k = k, reason = "" }
      UI.drawPopup()
    end })
    if not fits then th = th + 22 end
  end
  y = y + th + 6
  if not st.top or st.allPassed then
    y = y + wrapText(c, "msosHelp", "MS is /roll 100, OS is /roll 99. Any MS roll beats every OS roll.", x, y, iw) + 6
  end
  return y
end

local function drawBankDE(c, st, y, iw)
  local x = 12
  local k = st.k
  local banker, ench = st.banker, st.enchanter
  local bankOn = st.boe == true
  local function btn(key, bx, icon, text, who, on, fn)
    local _, cl = api("loot", "member", who)
    local lb = c:text(key .. "L", text .. (who and " · give to" or " · not set"), bx + 32, y, { size = 12.5, color = on and "ink" or "ink3", mid = 28 })
    local w = 32 + math.ceil(lb:GetStringWidth()) + 12
    if who then
      local lx = bx + w - 4
      local ci = c:classIcon(key .. "CI", lx, y + 6, 16, cl)
      for _, part in ipairs(ci._parts or {}) do part:SetAlpha(on and 1 or .45) end
      local wn = c:text(key .. "W", who, lx + 20, y, { size = 13, color = on and K.classHex(cl) or "ink3", mid = 28 })
      w = lx + 20 + math.ceil(wn:GetStringWidth()) + 12 - bx
    end
    c:button(key, bx, y, "", { variant = "ghost", w = w, h = 28, disabled = not on, onClick = fn })
    local ic = c:icon(key .. "Ic", bx + 10, y + 6, 16, icon)
    for _, part in ipairs(ic._parts or {}) do part:SetAlpha(on and 1 or .45) end
    return w
  end
  -- Before every raider listed here passed, Bank and Disenchant are an override: the tracker's panel asks for the reason.
  local function toChar(action)
    local ok, err = api("ml", action, k)
    if not ok and err == "locked" and UI.editLoot then UI.editLoot(k, action) end
    UI.drawPopup()
  end
  local w1 = btn("bank", x, K.TEX.coin, "Bank", banker, bankOn, function() toChar("bank") end)
  local deFn = function() toChar("disenchant") end
  local w2 = btn("de", x + w1 + 10, K.TEX.disenchant, "Disenchant", ench, true, deFn)
  if w1 + 10 + w2 > iw then -- both don't fit on one line: Disenchant goes below Bank
    y = y + 34
    btn("de", x, K.TEX.disenchant, "Disenchant", ench, true, deFn)
  end
  y = y + 36
  local t
  if bankOn then t = "Bank is on: this item binds when equipped."
  elseif st.boe == false then t = "Bank is off: only bind-on-equip items go to the bank. This one binds when picked up."
  else t = "Bank is off: the addon can't tell whether this item binds when equipped." end
  t = t .. " Banker and enchanter are set in Settings > Loot."
  local away = {}
  if banker and not st.bankerHere and bankOn then away[#away + 1] = banker end
  if ench and not st.enchanterHere then away[#away + 1] = ench end
  if #away > 0 then t = t .. " " .. joinNames(away) .. (#away == 1 and " isn't" or " aren't") .. " in the raid: the button records the decision and you give the item by hand." end
  if not banker or not ench then t = t .. " An empty field records the decision only; you give the item by hand." end
  y = y + wrapText(c, "bankSub", t, x, y, iw) + 8
  return y
end

local function drawCouncil(c, st, y, iw)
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
      K.openMenu(self, menu, function(v) UI.councilPick = UI.councilPick or {} UI.councilPick[k] = v UI.drawPopup() end, { w = iw - 150 })
    end })
  c:button("councilRec", x + iw, y + 1, "Record and give", { variant = "pri", right = true, disabled = not st.pick, onClick = function()
    if api("ml", "council", k, st.pick) then api("ml", "give", k) end
    UI.drawPopup()
  end })
  return y + 40
end

local function drawOverride(st, y0, h)
  local d = pop.dc
  d:begin()
  if not ovr or ovr.k ~= st.k then d:finish() return end
  UI.dialogOpen = true
  local w, x0 = 420, 40
  local y = y0
  local ix, iw = x0 + 12, w - 24
  d:rect("veil", 0, 0, W, h, "veil", .55, "BACKGROUND", -8)
  d:text("ovTitle", "Start the MS / OS roll anyway?", ix, y + 12, { size = 14, color = "gold" })
  d:hline("ovTL", x0, y + 40, w)
  y = y + 52
  local waiting = {}
  if st.prompt and st.prompt.kind == "R" then
    for _, n in ipairs(st.prompt.names) do if not st.prompt.answers[n:lower()] then waiting[#waiting + 1] = n end end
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
  local valid = api("ml", "reason", ovr.reason or "")
  local eb = d:edit("ovReason", ix, y, iw, 30, { maxLetters = 400, placeholder = "Why the roll starts before everyone listed passed", focusLook = true,
    onChange = function(t, user) if user then ovr.reason = t local ok = api("ml", "reason", t) K.setButtonEnabled(d.w.ovStart, ok ~= nil) end end })
  if eb:GetText() ~= (ovr.reason or "") then eb:SetText(ovr.reason or "") end
  y = y + 36
  y = y + wrapText(d, "ovHelp", "3 to 200 characters. The reason shows in the loot tracker, on Review & send and in the public loot record on the website.", ix, y, iw) + 10
  local k = st.k
  local _, w1 = d:button("ovStart", ix, y, "Start roll anyway", { variant = "pri", disabled = not valid, onClick = function()
    local ok = api("ml", "msosStart", k, ovr.reason)
    if ok then ovr = nil end
    UI.drawPopup()
  end })
  local _, w2 = d:button("ovCancel", ix + w1 + 8, y, "Cancel", { variant = "ghost", onClick = function() ovr = nil UI.drawPopup() end })
  d:text("ovSub", "Start is off until a reason is typed", ix + w1 + w2 + 22, y, { size = 11.5, color = "ink3", mid = 26,
    w = iw - w1 - w2 - 22, wrap = true })
  y = y + 26 + 12
  d:box("ovBox", x0, y0, w, y - y0, "bg", "edge", { sub = -6 })
  d:hit("ovSwallow", x0, y0, w, y - y0, function() end)
  d.w.ovSwallow:SetFrameLevel(pop.dlg:GetFrameLevel())
  d:finish()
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
  for _, it in ipairs(list) do
    local r = api("loot", "row", it.k)
    if r and not r.decision and not r.winner then undecided[#undecided + 1] = it elseif r then decided[#decided + 1] = it end
  end
  local cur
  for _, it in ipairs(undecided) do if it.k == sel then cur = it end end
  cur = cur or undecided[1]
  local first = api("loot", "row", list[1] and list[1].k)
  local boss = ps.boss or (first and first.boss) or "Loot"
  local iw = W - 24
  c:icon("logo", 12, 11, 18, K.brandIcon(), { noBorder = true })
  c:text("title", boss .. " · " .. (#undecided > 0 and (K.plural(#undecided, "item") .. " to decide") or "every item decided"), 38, 10, { size = 14, color = "gold", mid = 20 })
  c:button("close", W - 12, 9, "x", { variant = "ghost", w = 22, h = 22, right = true, close = true, onClick = function() pop:Hide() end })
  c:chip("mlChip", W - 12 - 22 - 10, 10, "gold", "MASTER LOOTER ONLY", { right = true, mid = 20 })
  c:hline("titleLine", 0, 40, W)
  local y = 41
  -- who sees it
  local eyeH = K.textHeight("Only you see this window: you are the master looter and the loot method is Master loot. Other raiders get a roll prompt or a one-line note.", 12.5, true, iw - 24)
  c:rect("eyeBg", 0, y, W, eyeH + 16, "gold", .03, "BACKGROUND", -6)
  c:icon("eyeIc", 12, y + 8, 14, K.TEX.info, { noBorder = true, vertex = "gold" })
  c:text("eye", "Only you see this window: you are the master looter and the loot method is Master loot. Other raiders get a roll prompt or a one-line note.",
    34, y + 8, { size = 12.5, color = "ink2", w = iw - 24, wrap = true })
  y = y + eyeH + 16
  c:hline("eyeLine", 0, y, W)
  -- where the lists come from
  local w = api("ml", "wishlists")
  local srcText
  if w then
    local sec = api("feed", "section", "wishlists")
    local state = "locked lists of raid members"
    if type(w.window) == "table" and type(w.window["until"]) == "string" then
      local untilTs = parseIsoUtc(w.window["until"])
      state = untilTs and ("Lists frozen until " .. K.time(untilTs)) or "Lists frozen"
    end
    srcText = ("Wishlists from the site · %s · %s · signed data, synced %s"):format(
      (type(w.phase) == "table" and w.phase.name) or "this phase", state, sec and K.time(sec.t) or "?")
  else
    srcText = "No wishlist data from the site: no rank rolls or council items. MS / OS, Bank and Disenchant still work."
  end
  local srcH = K.textHeight(srcText, 12, true, iw - 24)
  c:icon("srcIc", 12, y + 7, 14, w and K.TEX.check or K.TEX.alert, { noBorder = true, vertex = w and "ok" or "warn" })
  c:text("src", srcText, 34, y + 7, { size = 12, color = w and "ink3" or "warn", w = iw - 24, wrap = true })
  y = y + srcH + 14
  c:hline("srcLine", 0, y, W)
  y = y + 1
  local st = cur and api("ml", "state", cur.k)
  if st then
    y = drawItem(c, st, cur, y)
    if st.council then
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
    local _, h = c:banner("allDone", 12, y + 10, iw, "ok", "Every item here has a decision.", "Give them below, or save and send the list later from the loot tracker.")
    y = y + h + 20
  end
  -- the other items: still to decide, then decided and not given yet
  c:rect("queueTop", 0, y, W, 2, "edge2", 1, "BACKGROUND", 2)
  y = y + 2
  local qi = 0
  for _, it in ipairs(undecided) do
    if it ~= cur then
      qi = qi + 1
      local qst = api("ml", "state", it.k)
      local key = "q" .. qi
      c:icon(key .. "Ic", 12, y + 8, 22, it.icon or K.TEX.question)
      c:text(key .. "N", "[" .. (it.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(it.quality), mid = 22, w = iw - 42 - 150 })
      local _, ow = c:button(key .. "Open", W - 12, y + 6, "Open", { sm = true, right = true, onClick = function() sel = it.k ovr = nil UI.drawPopup() end })
      c:text(key .. "Tag", queueTag(qst), W - 12 - ow - 8, y + 8, { size = 12, color = "ink3", right = true, mid = 22 })
      c:hline(key .. "Line", 0, y + 37, W)
      y = y + 38
    end
  end
  for i, it in ipairs(decided) do
    local r = api("loot", "row", it.k)
    local key = "d" .. i
    c:icon(key .. "Ic", 12, y + 8, 22, it.icon or K.TEX.question)
    c:text(key .. "N", "[" .. (it.name or "?") .. "]", 42, y + 8, { size = 13, color = K.qualityHex(it.quality), mid = 22, w = iw - 42 - 190 })
    local giveable = r.wname and api("ml", "inRaid", r.wname)
    local _, gw = c:button(key .. "Give", W - 12, y + 6, giveable and ("Give to " .. r.wname) or "By hand", { sm = true, right = true, variant = giveable and "pri" or "ghost",
      disabled = not giveable, onClick = function() api("ml", "give", it.k) UI.drawPopup() end })
    c:text(key .. "Tag", "Decided", W - 12 - gw - 8, y + 8, { size = 12, color = "ok", right = true, mid = 22 })
    if not giveable then c.w[key .. "Give"]:SetScript("OnClick", nil) end
    c:hline(key .. "Line", 0, y + 37, W)
    y = y + 38
  end
  c:text("foot", "Only items that still need a decision are listed.", 12, y + 9, { size = 12, color = "ink3" })
  c:button("tracker", W - 12, y + 8, "Open loot tracker", { variant = "link", right = true, size = 12.5, onClick = function() UI.show("loot") end })
  y = y + 36
  c:rect("bg", 0, 0, W, y, "bg", 1, "BACKGROUND", -8)
  c:finish()
  pop:SetHeight(y)
  UI.dialogOpen = false
  if st then drawOverride(st, 160, y) else pop.dc:begin() pop.dc:finish() end
  local e = pop.ec
  e:begin()
  e:box("frame", 0, 0, W, y, nil, "edge", { layer = "OVERLAY" })
  e:box("outer", -1, -1, W + 2, y + 2, nil, "black", { layer = "OVERLAY", sub = 1 })
  e:finish()
end
function UI.popupSelect(k) sel = k ovr = nil UI.drawPopup() end
function UI.popupOverride(k) sel = k ovr = { k = k, reason = "" } UI.drawPopup() end

function UI.showPopup()
  if not api("loot", "popupState") then if pop then pop:Hide() end return end
  build()
  dock()
  pop:Show()
  UI.drawPopup()
end

-- ---------------------------------------------------------------- raider roll prompt (e-raider, d2-raider, d2-raider-min)
local function buildPrompt()
  if rp then return rp end
  rp = CreateFrame("Frame", ADDON .. "RollPrompt", UIParent)
  rp:SetFrameStrata("DIALOG")
  rp:EnableMouse(true)
  rp:SetSize(RW, 100)
  rp:Hide()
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
  y = y + 42
  local bind = p.kind ~= "R" and api("ml", "isBoe", p.item)
  if p.kind ~= "R" and bind ~= nil then
    c:text("bind", bind and "Binds when equipped" or "Binds when picked up", 12, y - 4, { size = 12, color = "ink3" })
    y = y + 16
  end
  local me = UnitName and UnitName("player") or "You"
  local body
  if p.kind == "R" then
    local others = {}
    for _, n in ipairs(p.names) do if n:lower() ~= (me or ""):lower() then others[#others + 1] = n end end
    body = ("%s, this is %s on your wishlist."):format(me, K.paint("gold", "rank " .. tostring(p.rank)))
    if #others > 0 then body = body .. (" You're tied with %s."):format(joinNames(others)) end
  elseif p.kind == "B" then body = "The master looter asks for MS / OS rolls."
  else body = ("You tied for the top %s roll. Roll again: %s only."):format(p.kind == "M" and "MS" or "OS", p.kind == "M" and "MS" or "OS") end
  y = y + wrapText(c, "body", body, 12, y, iw, { size = 13, narrow = false, color = "ink2" }) + 10
  y = y + timeline(c, "tl", 12, y, iw, p.endsAt, p.secs) + 12
  local done = p.answered ~= nil
  local bx = 12
  local function b(key, text, variant, what)
    local _, w = c:button(key, bx, y, text, { variant = variant, disabled = done, h = 30, onClick = function() api("ml", "answer", p.id, what) end })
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

-- Notes for raiders who are not prompted (e-raider): "[item] dropped" and the note.
local noteFrames = {}
local function drawNotes(y0)
  local list = api("ml", "notes") or {}
  local noteY = y0 -- notes stack down; a note's text wraps and its box grows to hold it
  for i = 1, math.max(#list, #noteFrames) do
    local n = list[i]
    local f = noteFrames[i]
    if n then
      if not f then
        f = CreateFrame("Frame", ADDON .. "LootNote" .. i, UIParent)
        f:SetFrameStrata("DIALOG")
        f.c = K.canvas(f)
        noteFrames[i] = f
        UI.notes = noteFrames
      end
      scale(f)
      local c = f.c
      c:begin()
      local p = { item = n.item }
      c:icon("logo", 12, 9, 18, K.brandIcon(), { noBorder = true })
      c:icon("ic", 38, 9, 20, itemIcon(p))
      local nm = c:text("item", "[" .. itemName(p) .. "]", 64, 9, { size = 13, color = K.qualityHex(itemQuality(p)), mid = 20, w = RW - 64 - 80 })
      c:text("dropped", "dropped", 64 + math.min(math.ceil(nm:GetStringWidth()), RW - 64 - 80) + 6, 9, { size = 13, color = "ink", mid = 20 })
      local note = c:text("note", n.text, 38, 34, { size = 12, color = "ink3", w = RW - 50, wrap = true })
      local fh = math.max(58, 34 + math.ceil(note:GetHeight()) + 10)
      c:box("frame", 0, 0, RW, fh, "bg", "edge")
      c:finish()
      f:SetSize(RW, fh)
      f:ClearAllPoints()
      f:SetPoint("TOP", UIParent, "TOP", 0, -noteY)
      noteY = noteY + fh + 8
      f:Show()
    elseif f then
      f:Hide()
    end
  end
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
    rp:ClearAllPoints()
    rp:SetPoint("TOP", UIParent, "TOP", 0, -top)
    rp:Show()
    top = top + h + 20
  elseif rp then
    rp:Hide()
  end
  drawNotes(top)
  local any = p ~= nil or #(api("ml", "notes") or {}) > 0 or api("ml", "openPrompt") ~= nil
  if any and not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(1, function() UI.drawPrompt() if pop and pop:IsShown() then UI.drawPopup() end end)
  elseif not any and ticker then
    ticker:Cancel()
    ticker = nil
  end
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
    local lbl = c:text("lbl", r.display and "Received:" or "Recorded:", x, 0, { size = 12.5, mid = 36 })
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
  if type(ns.loot.onToast) == "table" then table.insert(ns.loot.onToast, function(text, r) UI.showToast(text, r) end) end
  if type(ns.loot.onChange) == "table" then
    table.insert(ns.loot.onChange, function()
      if pop and pop:IsShown() then UI.drawPopup() end
      UI.drawPrompt()
    end)
  end
end
UI.hookPopup = hook
if ns.on then
  ns.on("PLAYER_LOGIN", hook)
  ns.on("LOOT_OPENED", function() hook() sel, ovr = nil, nil UI.showPopup() end)
  ns.on("LOOT_CLOSED", function() if pop then pop:Hide() end K.closeMenu() end)
end
