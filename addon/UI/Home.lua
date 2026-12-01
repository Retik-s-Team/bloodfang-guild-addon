-- Home (mockup frames a and a2): three action tiles, the next three raid nights, your characters; on a first run (character
-- not linked, or no site data yet) the welcome page with the link prompt.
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
  local s = api("loot", "current")
  if not s then return nil end
  local n, waiting = 0, 0
  for _, r in ipairs(s.rows or {}) do
    if not r.gone then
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
    t1 = { K.instanceIcon(r.instance), "Next raid: " .. (r.instance or r.name or "?"),
      ("%s %s%s"):format(K.weekday(tonumber(date("%w", up.start))), K.range(up.start, up["end"]), count and (" · " .. count .. " signed up") or "") }
  else
    t1 = { K.instanceIcon(nil), "Next raid", K.hasFeed() and "No raid nights on the site yet." or "Raids show up after your first sync." }
  end
  -- 2: loot tracker
  local s, n, waiting = sessionInfo()
  local t2 = { K.TEX.bag, "Loot tracker", s and s.recording and (("%s · %s so far."):format(s.instance or s.raid or "Raid", K.plural(n, "item")))
    or "Starts by itself at the first boss kill when you lead or master loot." }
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
    if status == "signed" then c:chip("tile1Chip", xs[1] + x, chipY, "ok", "Signed up" .. (d.spec and (" · " .. d.spec) or ""), { check = true })
    elseif status == "pending" then c:chip("tile1Chip", xs[1] + x, chipY, "warn", "Pending" .. (d.spec and (" · " .. d.spec) or ""))
    elseif status == "bench" then c:chip("tile1Chip", xs[1] + x, chipY, "mute", "On Bench")
    else
      c:button("tile1Btn", xs[1] + x, chipY - 2, "Sign up", { variant = "pri", sm = true, disabled = not K.canSignUp(),
        onClick = function() UI.openSignup(up.raid.group) end })
    end
  end
  if s and s.recording then c:chip("tile2Chip", xs[2] + x, chipY, "red", "Recording")
  elseif waiting and waiting > 0 then c:chip("tile2Chip", xs[2] + x, chipY, "warn", waiting .. " pending upload")
  else c:chip("tile2Chip", xs[2] + x, chipY, "mute", "Idle") end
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
    c:text(key .. "Day", K.day(u.start), xs[1], ry, { size = 12, narrow = true, color = "ink3", mid = 34 })
    local nm = c:text(key .. "Name", r.instance or r.name or "?", xs[2], ry, { size = 13, mid = 34 })
    c:text(key .. "Sub", "· " .. (r.name or "") .. " · " .. tostring(r.size or ""), xs[2] + math.ceil(nm:GetStringWidth()) + 5, ry + 1,
      { size = 12, color = "ink3", mid = 34 })
    c:text(key .. "Time", K.range(u.start, u["end"]), xs[3], ry, { size = 12, narrow = true, color = "ink3", mid = 34 })
    local status = K.signupStatus(r.group)
    K.raidStatusCell(c, key .. "St", xs[4] + ws[4], ry, r, { mid = 34, primary = firstOpen and status == "none" })
    if status == "none" then firstOpen = false end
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
local function drawChars(c, y, bw, bh)
  y = c:sec("chSec", 0, y, bw, "Your characters", "ones you've logged in to with the addon")
  c:hline("chTop", 0, y, bw)
  local xs, ws = K.cols(bw, { "fr", 70, 190, 120 })
  local me = UnitGUID("player")
  local rows = K.toons()
  local fit = math.max(1, math.floor((bh - y - 1) / 35))
  for i, t in ipairs(rows) do
    if i > fit then break end
    local ry = y + 1 + (i - 1) * 35
    local key = "ch" .. i
    c:classIcon(key .. "Icon", xs[1], ry, 16, t.class, { mid = 34 })
    c:text(key .. "Name", t.name or "?", xs[1] + 23, ry, { size = 13, color = K.classHex(t.class), mid = 34 })
    c:text(key .. "Level", tostring(t.level or ""), xs[2], ry, { size = 12, narrow = true, color = "ink3", mid = 34 })
    local state = K.linkState(t.guid)
    local s = K.STATE[state] or K.STATE["not-linked"]
    c:chip(key .. "State", xs[3], ry, s[1], s[2], { check = s[3], mid = 34 })
    local note = t.guid == me and "playing now" or STATE_NOTE[state]
    if t.guid == me and not K.isLinked(state) and state ~= "pending" then note = "link it now" end
    if note then c:text(key .. "Note", note, xs[4] + ws[4], ry, { size = 12, color = "ink3", right = true, mid = 34 }) end
    c:hline(key .. "Line", 0, ry + 34, bw)
  end
end

-- a2: first run.
local function drawWelcome(c, bw, notLinked, noFeed)
  local y = 0
  local me = K.me()
  if notLinked then
    local _, h = c:banner("linkBan", 0, y, bw, "warn", "Link " .. (me.name or "this character") .. " to get started.",
      "Linking ties this character to your account on the guild site so its signups and loot count.",
      { action = "Link this character", onAction = function() UI.show("chars", { tab = "link" }) end })
    y = y + h + 8
  end
  if noFeed then
    local _, h
    if not K.feedAvailable() then
      _, h = c:banner("dataBan", 0, y, bw, "info", "Site data needs a newer addon build.", "This build can't check the site's signature, so raids and rosters stay hidden. Update the addon.")
    else
      _, h = c:banner("dataBan", 0, y, bw, "info", "No site data yet.", "Raids and rosters show up after your first sync: install the uploader, or log in while a guildmate with the uploader is online.")
    end
    y = y + h
  end
  y = c:sec("whatSec", 0, y + 18, bw, "What the addon does")
  c:hline("whatTop", 0, y, bw)
  local rows = { { "Characters", "Link your characters to the site." }, { "Raids & Signups", "Sign up for raids and see the roster." },
    { "Loot", "Records who got what during a raid and sends it to the site." },
    { "Guild bank and recipes", "Saved when you open the bank or a profession window (unchanged)." } }
  local xs = K.cols(bw, { 180, "fr" })
  for i, r in ipairs(rows) do
    local ry = y + 1 + (i - 1) * 35
    c:text("what" .. i, r[1], xs[1], ry, { size = 13, color = "ink", mid = 34 })
    c:text("what" .. i .. "T", r[2], xs[2], ry, { size = 12, color = "ink2", mid = 34 })
    c:hline("what" .. i .. "L", 0, ry + 34, bw)
  end
  y = y + 1 + #rows * 35 + 18
  local x = 0
  if notLinked then
    local _, w = c:button("linkBtn", x, y, "Link this character", { variant = "pri", onClick = function() UI.show("chars", { tab = "link" }) end })
    x = x + w + 8
  end
  if type(ns.siteUrl) == "string" and ns.siteUrl ~= "" then
    c:button("uploaderBtn", x, y, "Get the uploader", { onClick = function() ns.showCopy("Copy this address into your browser", ns.siteUrl) end })
  end
end

function page.render(c, st, bw, bh)
  local notLinked, noFeed = firstRun()
  if notLinked or noFeed then return drawWelcome(c, bw, notLinked, noFeed) end
  local th = drawTiles(c, bw)
  local y = drawRaids(c, th + 20, bw)
  drawChars(c, y + 20, bw, bh)
end

UI.register(page)
