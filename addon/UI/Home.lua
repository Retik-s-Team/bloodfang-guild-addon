-- Home (mockup frames a and a2): three action tiles, the next three raid nights, your characters (all of this WoW
-- account and every other linked character on the site account, scrolling when they don't fit); on a first run (character not linked, or no site data yet) the welcome page:
-- Link this character as the main action, then (when the build has a site address) Get the uploader, then an overview
-- (linked characters, next raid night, sync).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local function firstRun()
  local state = K.linkState(UnitGUID("player"))
  return not K.isLinked(state) and state ~= "pending", not K.hasFeed()
end

local page = { id = "home", label = "Home" }

function page.head()
  local me = K.me()
  local notLinked = firstRun()
  if notLinked then
    return "Welcome to " .. (ns.title or ADDON), ("%s · Level %d %s · not linked yet"):format(me.name or "?", me.level or 0, K.className(me.class))
  end
  local parts = { me.name or "?" }
  local g = K.guildName()
  if g then parts[#parts + 1] = g end
  parts[#parts + 1] = K.dayLong(GetServerTime())
  return "Home", table.concat(parts, " · ")
end

-- A tile (.tile): icon 30, gold title, grey text, a chip or button below. Returns the tile's height.
local function tileText(c, key, x, y, w, icon, title, text)
  c:icon(key .. "Icon", x + 12, y + 11, 30, icon)
  c:text(key .. "Title", title, x + 53, y + 11, { size = 13, color = "gold", w = w - 53 - 10 })
  local fs = c:text(key .. "Text", text, x + 53, y + 31, { size = 11.5, color = "ink3", w = w - 53 - 12, wrap = true, spacing = 2 })
  return 31 + math.ceil(fs:GetStringHeight())
end

local function sessionInfo()
  local s = api("loot", "displaySession")
  if not s then return nil end
  local n, waiting = 0, 0
  for _, r in ipairs(s.rows or {}) do
    if not r.gone and not api("loot", "rowBelowThreshold", r) then
      n = n + 1
      local st = api("loot", "status", r, s) or r.status
      if st == "pending" or st == "edited" then waiting = waiting + 1 end
    end
  end
  return s, n, waiting
end
UI.lootSession = sessionInfo

local function drawTiles(c, bw)
  local tw = math.floor((bw - 20) / 3)
  local xs = { 0, tw + 10, 2 * tw + 20 }
  -- 1: next raid
  local up = K.upcoming(1)[1]
  local t1
  if up then
    local r = up.raid
    local count = r.counts and r.counts.total
    local when = ("%s %s"):format(K.weekday(tonumber(date("%w", up.start))), K.range(up.start, up["end"]))
    t1 = { K.instanceIcon(r.instance), "Next raid: " .. (r.instance or r.name or "?"),
      count and (when .. "\n" .. count .. " signed up") or when }
  else
    t1 = { K.instanceIcon(nil), "Next raid", K.hasFeed() and "No raid nights on the site yet." or "Raids show up after your first sync." }
  end
  -- 2: loot tracker. The place is only the raid instance, and only while recording; a continent or zone is never shown.
  local s, n, waiting = sessionInfo()
  local recording = s and api("loot", "isRecording", s)
  local place = recording and api("loot", "instanceLabel", s)
  local t2text
  if recording then
    t2text = (place and (place .. " · ") or "") .. (K.plural(n, "item") .. " so far.")
  else
    local _, why = api("loot", "notRecordingWhy")
    t2text = "Not recording\n" .. (api("loot", "gateText", why, true) or "Starts in a raid") .. (n and n > 0 and ("\n" .. K.plural(n, "item") .. " in the last list") or "")
  end
  local t2 = { K.TEX.bag, "Loot tracker", t2text }
  -- 3: sync
  local last = api("feed", "lastUpdate")
  local wait = api("outbox", "waiting") or 0
  local t3 = { K.TEX.noteIcon, "Sync", (last and ("Site data from " .. K.when(last) .. ". ") or "No site data yet. ")
    .. (wait > 0 and (K.plural(wait, "item") .. " waiting to send.") or "Nothing waiting to send.") }
  local tiles = { t1, t2, t3 }
  local h = 0
  for i, t in ipairs(tiles) do h = math.max(h, tileText(c, "tile" .. i, xs[i], 0, tw, t[1], t[2], t[3])) end
  local chipY = h + 7
  local th = chipY + 19 + 11
  local pages = { "raids", "loot", "sync" }
  for i = 1, 3 do
    c:box("tile" .. i, xs[i], 0, tw, th, "bg2", "line")
    local id = pages[i]
    c:hit("tile" .. i .. "Hit", xs[i], 0, tw, th, function() UI.show(id) end)
  end
  -- chips
  local x = 53
  if up then
    local status, d = K.signupStatus(up.raid.group)
    if K.isStatic(up.raid) and (status == "signed" or status == "none") then
      K.staticLabel(c, "tile1Chip", xs[1] + x, chipY, status, { mid = 19, name = K.charName(d.guid), maxW = tw - x - 12 })
    elseif status == "signed" then c:chip("tile1Chip", xs[1] + x, chipY, "ok", "Signed up" .. (d.spec and (" · " .. d.spec) or ""), { check = true })
    elseif status == "pending" then c:chip("tile1Chip", xs[1] + x, chipY, "warn", "Pending" .. (d.spec and (" · " .. d.spec) or ""))
    elseif status == "bench" then c:chip("tile1Chip", xs[1] + x, chipY, "mute", "On Bench")
    else
      c:button("tile1Btn", xs[1] + x, chipY - 2, "Sign up", { variant = "pri", sm = true, disabled = not K.canSignUp(),
        onClick = function() UI.openSignup(up.raid.group) end })
    end
  end
  if recording then c:chip("tile2Chip", xs[2] + x, chipY, "red", "Recording")
  elseif waiting and waiting > 0 then c:chip("tile2Chip", xs[2] + x, chipY, "warn", waiting .. " pending upload")
  end
  local fr = api("feed", "freshness", "raids") or "none"
  if wait > 0 then c:chip("tile3Chip", xs[3] + x, chipY, "warn", wait .. " waiting")
  elseif not last then c:chip("tile3Chip", xs[3] + x, chipY, "mute", "No site data")
  elseif fr == "stale" then c:chip("tile3Chip", xs[3] + x, chipY, "bad", "Stale")
  elseif fr == "aging" then c:chip("tile3Chip", xs[3] + x, chipY, "warn", "Aging")
  else c:chip("tile3Chip", xs[3] + x, chipY, "ok", "Up to date", { check = true }) end
  return th
end

local function drawRaids(c, y, bw)
  local last = api("feed", "lastUpdate")
  y = c:sec("upSec", 0, y, bw, "Upcoming raids", last and ("from the site, " .. K.when(last)) or nil)
  c:hline("upTop", 0, y, bw)
  local xs, ws = K.cols(bw, { 86, "fr", 128, 170 })
  local list = K.upcoming(3)
  local firstOpen = true
  for i, u in ipairs(list) do
    local r = u.raid
    local ry = y + 1 + (i - 1) * 35
    local key = "up" .. i
    c:text(key .. "Day", K.day(u.start), xs[1], ry, { size = 12, color = "ink3", mid = 34 })
    local nm = c:text(key .. "Name", r.instance or r.name or "?", xs[2], ry, { size = 13, mid = 34 })
    c:text(key .. "Sub", "· " .. (r.name or "") .. " · " .. tostring(r.size or ""), xs[2] + math.ceil(nm:GetStringWidth()) + 5, ry + 1,
      { size = 12, color = "ink3", mid = 34 })
    c:text(key .. "Time", K.range(u.start, u["end"]), xs[3], ry, { size = 12, color = "ink3", mid = 34 })
    local status = K.signupStatus(r.group)
    K.raidStatusCell(c, key .. "St", xs[4] + ws[4], ry, r, { mid = 34, maxW = ws[4], primary = firstOpen and status == "none" and not K.isStatic(r) })
    if status == "none" and not K.isStatic(r) then firstOpen = false end
    c:hline(key .. "Line", 0, ry + 34, bw)
  end
  if #list == 0 then
    c:text("upNone", K.hasFeed() and "No raid nights coming up on the site." or "Raids show up after your first sync.", 8, y + 1, { size = 12, color = "ink3", mid = 34 })
    c:hline("upNoneLine", 0, y + 35, bw)
    return y + 36
  end
  return y + 1 + #list * 35
end

local STATE_NOTE = { pending = "waiting for the site", relink = "log in to relink", ["not-linked"] = "log in to link" }
local ROW = 35
-- Every linked character on the site account (this WoW account and others that share the feed), plus any still-unlinked
-- toon on this WoW account, same rows and order as the Characters tab (K.accountChars). The current one is marked
-- "playing now". The header counts the linked ones.
local function drawChars(c, st, y, bw, bh)
  local rows = K.accountChars()
  local linked = 0
  for _, t in ipairs(rows) do
    if t.other or K.isLinked(K.linkState(t.guid)) then linked = linked + 1 end
  end
  y = c:sec("chSec", 0, y, bw, "Your characters", K.plural(linked, "linked character"))
  c:hline("chTop", 0, y, bw)
  local fit = math.max(1, math.floor((bh - y - 1) / ROW))
  local first = math.max(0, math.min(st.chScroll or 0, #rows - fit))
  st.chScroll = first
  local scroll = #rows > fit
  local xs, ws = K.cols(bw - (scroll and 12 or 0), { "fr", 70, 190, 120 })
  local me = UnitGUID("player")
  for i = 1, math.min(fit, #rows - first) do
    local t = rows[first + i]
    local ry = y + 1 + (i - 1) * ROW
    local key = "ch" .. i
    c:classIcon(key .. "Icon", xs[1], ry, 16, t.class, { mid = 34 })
    c:text(key .. "Name", t.name or "?", xs[1] + 23, ry, { size = 13, color = K.classHex(t.class), mid = 34 })
    c:text(key .. "Level", tostring(t.level or ""), xs[2], ry, { size = 12, narrow = true, color = "ink3", mid = 34 })
    local state = t.other and (t.main and "linked-main" or "linked") or K.linkState(t.guid)
    local s = K.STATE[state] or K.STATE["not-linked"]
    c:chip(key .. "State", xs[3], ry, s[1], s[2], { check = s[3], mid = 34 })
    local note = t.guid == me and "playing now" or STATE_NOTE[state]
    if t.guid == me and not K.isLinked(state) and state ~= "pending" then note = "link it now" end
    if note then c:text(key .. "Note", note, xs[4] + ws[4], ry, { size = 12, color = "ink3", right = true, mid = 34 }) end
    c:hline(key .. "Line", 0, ry + 34, bw - (scroll and 12 or 0))
  end
  if scroll then
    local top, h = y + 1, fit * ROW - 1
    c:rect("chTrack", bw - 3, top, 3, h, "line", 1, "BACKGROUND", 1)
    local th = math.max(18, math.floor(h * fit / #rows))
    c:rect("chThumb", bw - 3, top + math.floor((h - th) * first / (#rows - fit)), 3, th, "gold2", 1, "BORDER", 1)
  end
end
function page.wheel(st, d) st.chScroll = math.max(0, (st.chScroll or 0) - d) end

-- First run, the overview: what is linked, the next raid night, how sync stands (with the way to the Sync page).
local function drawOverview(c, y, bw)
  y = c:sec("ovSec", 0, y, bw, "Overview")
  c:hline("ovTop", 0, y, bw)
  local toons = K.toons()
  local linked = 0
  for _, t in ipairs(toons) do if K.isLinked(K.linkState(t.guid)) then linked = linked + 1 end end
  local up = K.upcoming(1)[1]
  local s = UI.syncSummary and UI.syncSummary() or {}
  local last = api("feed", "lastUpdate")
  local wait = api("outbox", "waiting") or 0
  local rows = {
    { "Characters", ("%d of %d characters linked"):format(linked, #toons), "Characters", function() UI.showCharacters() end },
    { "Next raid night", up and ("%s · %s %s"):format(up.raid.instance or up.raid.name or "?", K.day(up.start), K.range(up.start, up["end"]))
      or "No raid nights in the site data", up and "Raids" or nil, function() UI.show("raids") end },
    { "Sync", table.concat({ s.line2 ~= "" and s.line2 or "No uploader, no relay online",
      wait > 0 and (K.plural(wait, "string") .. " waiting to send") or "nothing waiting to send",
      last and ("site data from " .. K.when(last)) or "no site data yet" }, " · "), "Open Sync", function() UI.show("sync") end },
  }
  y = y + 1
  for i, r in ipairs(rows) do
    local key = "ov" .. i
    local bwid = 0
    if r[3] then
      local _, w = c:button(key .. "Btn", bw - 8, y, r[3], { sm = true, right = true, onClick = r[4] })
      bwid = w + 16
    end
    local fs = c:text(key .. "V", r[2], 170, y + 13, { size = 12.5, color = "ink2", w = bw - 170 - 8 - bwid, wrap = true, spacing = 2 })
    local rh = math.max(44, math.ceil(fs:GetHeight()) + 26)
    c:text(key .. "L", r[1], 8, y, { size = 13, mid = rh })
    if r[3] then c:button(key .. "Btn", bw - 8, y, r[3], { sm = true, right = true, mid = rh, onClick = r[4] }) end
    c:hline(key .. "Line", 0, y + rh, bw)
    y = y + rh + 1
  end
  return y
end

-- Copy-the-site-address dialog for "Get the uploader": ns.siteUrl only, selected for Ctrl+C, X or Esc closes it.
local function drawSiteUrl(o, st, ow, oh)
  local url = type(ns.siteUrl) == "string" and ns.siteUrl or ""
  local function close() st.sitePopup = nil UI.redraw() end
  UI.dialog(function() st.sitePopup = nil UI.redraw() end)
  o:rect("veil", 0, 0, ow, oh, "veil", .66, "BACKGROUND", -8)
  local w = 460
  local x0, y0 = math.floor((ow - w) / 2), 90
  local ix, iw = x0 + 18, w - 36
  o:text("getTitle", "Get the uploader", ix, y0 + 16, { size = 16, color = "gold", w = iw - 28 })
  o:button("getClose", x0 + w - 8, y0 + 8, "x", { variant = "ghost", w = 24, h = 24, right = true, close = true, onClick = close })
  o:hline("getTL", x0, y0 + 48, w)
  local cap = o:text("getCap", "Copy this address into your browser:",
    ix, y0 + 62, { size = 12, color = "ink2", w = iw, wrap = true, spacing = 2 })
  local y = y0 + 62 + math.ceil(cap:GetHeight()) + 8
  local eb = o:edit("getBox", ix, y, iw, 30, { narrow = true, size = 13, focusLook = true,
    onChange = function(text, user)
      local box = o.w.getBox
      if user and box and text ~= url then box:SetText(url) box:HighlightText() end
    end })
  if eb:GetText() ~= url then eb:SetText(url) end
  eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() close() end)
  eb:HighlightText()
  eb:SetFocus()
  y = y + 30 + 8
  local help = o:text("getHelp", "Selected: press " .. K.paint("ink", "Ctrl+C") .. " to copy it. The guild site has the uploader.",
    ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true, spacing = 2 })
  y = y + math.ceil(help:GetHeight()) + 16
  o:box("getFrame", x0, y0, w, y - y0, "bg", "edge", { sub = -6 })
  o:hit("veilHit", 0, 0, ow, oh, function() end, nil, true)
  o.w.veilHit:SetFrameLevel(o.frame:GetFrameLevel())
end

-- a2: first run. The welcome card holds the main action, Link this character, with what linking does beside it.
-- Get the uploader is a secondary control, only when the build has a site address.
local function drawWelcome(c, st, bw, notLinked, noFeed)
  local y = 0
  local me = K.me()
  if notLinked then
    local pad, tx = 16, 16 + 34 + 14
    local btn, w = c:button("linkBtn", bw - pad, pad, "Link this character", { variant = "pri", right = true,
      onClick = function() UI.showCharacters("link") end })
    local tw = bw - pad - w - 24 - tx
    c:classIcon("linkIcon", pad, pad, 34, me.class)
    c:text("linkTitle", "Link " .. (me.name or "this character") .. " to get started", tx, pad - 1, { size = 15, color = "gold", w = tw })
    local fs = c:text("linkText", "Linking ties this character to your account on the guild site, so its raid signups and loot count as yours. It takes a code from the site's Link page.",
      tx, pad + 22, { size = 12, color = "ink2", w = tw, wrap = true, spacing = 2 })
    local h = math.max(34 + 2 * pad, pad + 22 + math.ceil(fs:GetHeight()) + pad)
    btn:ClearAllPoints()
    btn:SetPoint("TOPLEFT", c.frame, "TOPLEFT", bw - pad - w, -math.floor((h - 26) / 2))
    c:box("linkCard", 0, 0, bw, h, "bg2", "edge2")
    y = h + 12
  end
  if noFeed then
    local _, h
    if not K.feedAvailable() then
      _, h = c:banner("dataBan", 0, y, bw, "info", "Site data needs a newer addon build.", "This build can't check the site's signature, so raids and rosters stay hidden. Update the addon.")
    else
      _, h = c:banner("dataBan", 0, y, bw, "info", "No site data yet.", "Raids and rosters show up after your first sync: install the uploader, or log in while a guildmate with the uploader is online.")
    end
    y = y + h + 12
  end
  local site = type(ns.siteUrl) == "string" and ns.siteUrl or ""
  if site ~= "" then
    c:button("getUp", 0, y, "Get the uploader", { variant = "ghost", onClick = function() st.sitePopup = true UI.redraw() end })
    y = y + 26 + 12
  else
    st.sitePopup = nil
  end
  drawOverview(c, y + 6, bw)
end

function page.render(c, st, bw, bh, o, ow, oh)
  local notLinked, noFeed = firstRun()
  if notLinked or noFeed then
    drawWelcome(c, st, bw, notLinked, noFeed)
    if st.sitePopup and o then drawSiteUrl(o, st, ow, oh) end
    return
  end
  st.sitePopup = nil
  local th = drawTiles(c, bw)
  local y = drawRaids(c, th + 20, bw)
  drawChars(c, st, y + 20, bw, bh)
end

UI.register(page)
