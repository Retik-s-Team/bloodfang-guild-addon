-- Sync (mockup frame f1): uploader on this PC, the guild relay, how fresh each piece of site data is, and the outbox
-- (Pending / Relayed / Sent / Conflict with Keep site / Send mine; a relayable string with no relay yet says it waits for
-- a guildmate with the uploader and will be retried). Log: the sync log (sends, retries, answers) and the verified site
-- data. Also the sidebar's sync line.
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "sync", label = "Sync" }
local TABS = { { label = "Status", id = "status" }, { label = "Outbox", id = "outbox" }, { label = "Log", id = "log" } }
local WAITING = { Pending = true, Relayed = true, Sent = true, Conflict = true, Refused = true }
function page.tabs() return TABS end
function page.head() return "Sync", "How site data reaches the addon and how your signups and loot reach the site" end

-- Guildmates by their short name (no realm).
local function short(n) return type(n) == "string" and (n:match("^([^%-]+)") or n) or n end
local FRESH_TONE = { fresh = "ok", aging = "warn", stale = "bad", none = "off" }
-- The freshness of the site data as a whole: the best of the guild sections.
local function overall()
  local best, age = "none", nil
  local rank = { fresh = 1, aging = 2, stale = 3, none = 4 }
  for _, n in ipairs({ "raids", "rosters", "chars", "me", "receipts" }) do
    local f, a = api("feed", "freshness", n)
    if f and rank[f] and rank[f] < rank[best] then best, age = f, a end
  end
  return best, age
end
local function relayLine()
  local s = api("relay", "status")
  if s == "own" then return "Uploader on this PC" end
  if s == "relay" then return "Relay: " .. tostring(short(api("relay", "chosen")) or "?") end
  return "No uploader, no relay online"
end
function UI.syncSummary()
  local last = api("feed", "lastUpdate")
  local wait = api("outbox", "waiting") or 0
  if wait > 0 then return { tone = "warn", bold = wait .. " waiting", rest = last and ("· data " .. K.when(last)) or "", line2 = relayLine() } end
  if not last then return { tone = "off", bold = K.feedAvailable() and "No site data yet" or "Site data needs a newer build", rest = "", line2 = relayLine() } end
  local f, age = overall()
  -- "Synced 2:01 PM" when current; "Synced 2:01 PM · 14 h ago" once it is old enough to need a look.
  local rest = K.when(last) .. ((f == "aging" or f == "stale") and age and (" · " .. K.ago(age) .. " ago") or "")
  return { tone = FRESH_TONE[f] or "off", bold = f == "stale" and "Stale" or "Synced", rest = rest, line2 = relayLine() }
end
function page.badge()
  local wait = api("outbox", "waiting") or 0
  if wait > 0 then return "amb", wait end
  if not api("feed", "lastUpdate") then return "dot", "off" end
  return "dot", FRESH_TONE[(overall())] or "off"
end
function page.foot()
  local combat = InCombatLockdown and InCombatLockdown() or false
  return { text = "Site data loads on login or reload. Sending needs the uploader (yours or a relay's) to see a reload.",
    buttons = { { "Sync now (reloads UI)", "default", function() UI.syncNow() end, combat, "sync" } } }
end
function page.wheel(st, d) st.scroll = math.max(0, (st.scroll or 0) - d) end

local function freshChip(c, key, x, y, f, age, o)
  o = o or {}
  -- o.long (the Site data tile): "Fresh · updated 10 min ago"; the table rows keep the short form beside their time column.
  -- Long tile form is "Fresh · 14 min ago" (not "updated 14 min ago"): the longer wording ran to the card edge.
  local function dur() return o.long and (K.ago(age) .. " ago") or K.ago(age) end
  local chipOpt = { check = o.long and f == "fresh", right = o.right, mid = o.mid, maxW = o.maxW }
  if f == "fresh" then return c:chip(key, x, y, "ok", o.long and ("Fresh · " .. dur()) or "Fresh", chipOpt) end
  if f == "aging" then return c:chip(key, x, y, "warn", "Aging · " .. dur(), chipOpt) end
  if f == "stale" then return c:chip(key, x, y, "bad", "Stale · " .. dur(), chipOpt) end
  return c:chip(key, x, y, "mute", "None", chipOpt)
end

local function tiles(c, bw, y0)
  y0 = y0 or 0
  local tw = math.floor((bw - 20) / 3)
  local here = api("feed", "uploaderHere")
  local fetched = api("feed", "fetched")
  local peers = api("relay", "peers") or {}
  local chosen = short(api("relay", "chosen"))
  local last = api("feed", "lastUpdate")
  local names = {}
  for i, p in ipairs(peers) do if i <= 3 then names[#names + 1] = short(p.name) end end
  local t = {
    { K.TEX.uploader, "Uploader on this PC", here and ("Running. It wrote site data at " .. K.when(fetched) .. ".")
      or (chosen and "Not seen. Your last site data came by relay." or "Not seen on this PC.") },
    { K.TEX.relay, "Guild relay", here and ("You run the uploader, so guildmates can use you as their relay. Carrying " .. K.plural(api("relay", "held") or 0, "string") .. ".")
      or (#peers > 0 and (("%s run the uploader: %s."):format(#peers == 1 and "1 online guildmate" or (#peers .. " online guildmates"), table.concat(names, ", "))) or "No online guildmate runs the uploader right now.") },
    -- One time from one source: when the uploader running on this PC wrote the data (an old Feed.lua isn't what loaded
    -- when a relay brought newer data), else the newest section's time.
    { K.TEX.clock, "Site data", (here and fetched) and ("Received " .. K.when(fetched) .. ".") or (last and ("Updated " .. K.when(last) .. ".")) or "None yet." },
  }
  local h = 0
  for i, x in ipairs(t) do
    local tx = (i - 1) * (tw + 10)
    c:icon("tile" .. i .. "I", tx + 12, y0 + 11, 30, x[1])
    c:text("tile" .. i .. "T", x[2], tx + 53, y0 + 11, { size = 13, color = "gold", w = tw - 63 })
    local fs = c:text("tile" .. i .. "X", x[3], tx + 53, y0 + 31, { size = 11.5, color = "ink3", w = tw - 65, wrap = true, spacing = 2 })
    h = math.max(h, 31 + math.ceil(fs:GetStringHeight()))
  end
  local cy = y0 + h + 7
  local th = h + 7 + 19 + 11
  for i = 1, 3 do c:box("tile" .. i, (i - 1) * (tw + 10), y0, tw, th, "bg2", "line") end
  if here then c:chip("tile1C", 53, cy, "ok", "Running", { check = true }) else c:chip("tile1C", 53, cy, "mute", "Not running") end
  local x2 = tw + 10 + 53
  if here then c:chip("tile2C", x2, cy, "ok", "You're a relay", { check = true })
  elseif chosen then c:chip("tile2C", x2, cy, "ok", "Relay: " .. chosen, { check = true })
  else c:chip("tile2C", x2, cy, "mute", "No relay online") end
  local f, age = overall()
  -- Same left inset as "Running" / "You're a relay" (53), and 12 px of right padding so a long
  -- "Fresh · updated N min ago" chip does not run to the card edge.
  freshChip(c, "tile3C", 2 * (tw + 10) + 53, cy, f, age, { long = true, maxW = tw - 53 - 12 })
  return y0 + th
end

local SECTIONS = { { "raids", "Raids and nights" }, { "rosters", "Signups and rosters" }, { "me", "Your characters" },
  { "receipts", "Receipts" }, { "loot", "Loot history" } }
-- Plain names for every section the feed can carry (the Log table lists them all).
local SECTION_NAME = { raids = "Raids and nights", rosters = "Signups and rosters", me = "Your characters", receipts = "Receipts",
  loot = "Loot history", chars = "Guild characters", officer = "Officer tools", guild = "Guild" }
local function sectionName(n) return SECTION_NAME[n] or (tostring(n):gsub("^%l", string.upper)) end
-- What the freshness means and what to do about it, in one or two sentences.
local function freshAdvice()
  local last = api("feed", "lastUpdate")
  if not last then return nil end
  local old = {}
  for _, s in ipairs(SECTIONS) do
    local f = api("feed", "freshness", s[1])
    if f == "aging" or f == "stale" then old[#old + 1] = s[2] end
  end
  if #old == 0 then return "Current as of " .. K.when(last) .. ". The addon reads new site data only at login or /reload." end
  local who = #old == 1 and (old[1] .. " is") or (#old .. " of " .. #SECTIONS .. " sections are")
  if api("feed", "uploaderHere") then
    return who .. " more than 2 hours old. The uploader on this PC fetches about every 15 minutes, but the game reads what it wrote only at login or /reload: press Sync now."
  end
  return who .. " more than 2 hours old. Nothing on this PC is bringing newer data: run the uploader here, or a guildmate's relay sends it when one is online."
end
local function siteData(c, x, y, w)
  y = c:sec("dataSec", x, y, w, "Site data")
  c:hline("dataTop", x, y, w)
  -- Name, time and status, each in its own column, all left-aligned: the status chips start at one x whatever their
  -- width ("Fresh", "Aging · 14 h"), so the rows line up. The chip column is as wide as the longest chip.
  local xs, ws = K.cols(w, { "fr", 52, 86 })
  for i, s in ipairs(SECTIONS) do
    local ry = y + 1 + (i - 1) * 32
    local at = api("feed", "asOf", s[1])
    local f, age = api("feed", "freshness", s[1])
    c:text("d" .. i, s[2], x + xs[1], ry, { size = 13, mid = 31, w = ws[1] })
    c:text("d" .. i .. "T", at and K.when(at) or "-", x + xs[2], ry, { size = 12, color = "ink3", mid = 31 })
    freshChip(c, "d" .. i .. "C", x + xs[3], ry, f or "none", age, { mid = 31 })
    c:hline("d" .. i .. "L", x, ry + 31, w)
  end
  local ey = y + 1 + #SECTIONS * 32 + 10
  local adv = freshAdvice()
  if adv then
    local t = c:text("dAdvice", adv, x + 8, ey, { size = 12, color = "ink3", w = w - 16, wrap = true, spacing = 2 })
    ey = ey + math.ceil(t:GetStringHeight())
  end
  return ey
end

-- A row's name: its label, else what kind of string it is.
local TYPE_LABEL = { gbank = "Guild bank", ranks = "Guild ranks", link = "Link", signup = "Signup", loot = "Loot", recipes = "Recipes" }
local function rowLabel(e)
  if e.label then return e.label end
  if e.type == "recipes" then
    local prof = type(e.key) == "string" and e.key:match("^recipes:.+:([^:]+)$")
    return "Recipes" .. (prof and (" · " .. prof) or "")
  end
  return TYPE_LABEL[e.type] or e.key or e.type or "?"
end
-- A signup or loot string waiting for a relay (Relay.lua waitInfo): chip text and the line under the row.
local function relayWait(e)
  local info = api("relay", "waitInfo", e)
  -- A relay is online and this string wasn't tried yet: it goes out in a moment, plain Pending.
  if not info or (info.kind == "retry" and (info.tries or 0) == 0) then return nil end
  local chip, line
  if info.kind == "sending" then
    chip, line = "Sending · " .. tostring(info.to), "Handed to " .. tostring(info.to) .. "; waiting for their answer"
  elseif info.kind == "retry" then
    chip, line = "Retry · " .. tostring(info.to), "Will retry with " .. tostring(info.to) .. (info.next and (" at " .. K.time(info.next)) or "")
  else
    chip, line = "Waiting for uploader", "Will retry when a guildmate with the uploader comes online"
  end
  if (info.tries or 0) > 0 then line = line .. " · tried " .. K.plural(info.tries, "time") end
  return chip, line
end

-- One outbox row: label, sub, state chip (Conflict: Keep site / Send mine; waiting for a relay: a retry line).
local function outRow(c, key, x, y, w, e)
  local conflict = e.state == "Conflict"
  local h = conflict and 52 or 44
  local sub = e.sub or ""
  if conflict and e.group then
    local _, site = api("signup", "conflict", e.group)
    local mine = e.args and e.args.spec
    if site and site.spec then sub = ("Site has %s (%s)%s"):format(site.spec, K.when(site.at), mine and (", you picked " .. mine) or "") end
  elseif e.sub and e.t and not e.sub:find(":%d%d") then sub = e.sub .. " · " .. K.when(e.t) end
  c:text(key .. "L", rowLabel(e), x + 8, y + (conflict and 9 or 7), { size = 13, w = w - 200 })
  local rx = x + w - 8
  if conflict then
    c:chip(key .. "C", rx, y + 6, "bad", "Conflict", { right = true })
    local g = e.group
    local _, w2 = c:button(key .. "Mine", rx, y + 27, "Send mine", { sm = true, right = true, h = 20, onClick = function() api("signup", "sendMine", g) UI.redraw() end })
    local _, w3 = c:button(key .. "Site", rx - w2 - 4, y + 27, "Keep site", { variant = "ghost", sm = true, right = true, h = 20, onClick = function() api("signup", "keepSite", g) UI.redraw() end })
    -- The site's copy wraps beside the two buttons; the row grows to fit it.
    local sw = rx - w2 - 4 - w3 - 10 - (x + 8)
    local fs = c:text(key .. "S", sub, x + 8, y + 27, { size = 11.5, color = "ink3", w = sw, wrap = true, spacing = 2 })
    h = math.max(h, 27 + math.ceil(fs:GetHeight()) + 9)
  else
    c:text(key .. "S", sub, x + 8, y + 25, { size = 11.5, color = "ink3", w = w - 200 })
    local st = e.state or "Pending"
    local text, tone = st, "warn"
    local waitChip, waitLine = relayWait(e)
    if waitChip then
      text = waitChip
      local fs = c:text(key .. "W", waitLine, x + 8, y + 42, { size = 11.5, color = "warn", w = w - 200, wrap = true, spacing = 2 })
      h = 42 + math.ceil(fs:GetHeight()) + 8
    end
    if st == "Relayed" then text = "Relayed" .. (e.relayedTo and (" · " .. e.relayedTo) or "")
    elseif st == "Accepted" then tone = "ok" elseif st == "Refused" or st == "Expired" then tone = "bad" end
    local chip, cw = c:chip(key .. "C", rx, y, tone, text, { right = true, mid = h, check = st == "Accepted" })
    if st == "Refused" or st == "Expired" then
      local why = api("outbox", "reasonText", e)
      if why then c:hit(key .. "Tip", rx - cw, y + (h - 19) / 2, cw, 19, nil, function(tt) tt:SetText(text, 1, 1, 1) tt:AddLine(why, K.col("ink2")) end) end
    end
  end
  c:hline(key .. "Line", x, y + h, w)
  return h + 1
end

local function waitingList(c, x, y, w, maxH, st)
  y = c:sec("outSec", x, y, w, "Waiting to send")
  local link = c:button("outLink", x + w, y - 22, "Outbox ->", { variant = "link", right = true, size = 11.5,
    onClick = function() st.tab = "outbox" UI.redraw() end })
  c:hline("outTop", x, y, w)
  local list = {}
  for _, e in ipairs(api("outbox", "list") or {}) do if WAITING[e.state or "Pending"] and (e.type == "signup" or e.type == "loot" or e.type == "link") then list[#list + 1] = e end end
  if #list == 0 then
    c:text("outNone", "Nothing waiting to send.", x + 8, y + 1, { size = 12, color = "ink3", mid = 34 })
    return
  end
  local yy = y + 1
  for i, e in ipairs(list) do
    if yy + 72 > maxH then break end
    yy = yy + outRow(c, "o" .. i, x, yy, w, e)
  end
end

local function drawOutbox(c, st, bw, bh, y0)
  y0 = y0 or 0
  local list = api("outbox", "list") or {}
  if #list == 0 then c:banner("none", 0, y0, bw, "info", "The outbox is empty.", "Signups, loot lists, guild bank and recipe captures wait here until the uploader posts them.") return end
  c:hline("top", 0, y0, bw)
  local y = y0 + 1
  local first = math.min(st.scroll or 0, math.max(0, #list - 1))
  st.scroll = first
  for i = first + 1, #list do
    if y + 72 > bh then break end
    y = y + outRow(c, "ob" .. (i - first), 0, y, bw, list[i])
  end
end

-- Log: the sync log (newest first: strings saved, sends to a relay with their try number, no answer, asks, acks), then the
-- verified site data. The log scrolls with the wheel; at least two site data rows stay in view.
local LOG_DOT = { ok = "ok", warn = "warn", bad = "bad" }
local function drawLog(c, st, bw, bh, y0)
  y0 = y0 or 0
  local lines = api("outbox", "logLines") or {}
  local y = c:sec("logSec", 0, y0, bw, "Sync log", #lines > 0 and "newest first" or nil)
  c:hline("logTop", 0, y, bw)
  local xs, ws = K.cols(bw, { 96, "fr" })
  local limit = bh - (16 + 20 + 1 + 2 * 32)
  if #lines == 0 then
    c:text("logEmpty", "Nothing yet. Sends to a relay, retries and their answers show up here.", 8, y + 1, { size = 12, color = "ink3", mid = 30 })
    c:hline("logEmptyL", 0, y + 31, bw)
    y = y + 32
  else
    local first = math.min(st.scroll or 0, #lines - 1)
    st.scroll = first
    local yy = y + 1
    for i = 1, #lines - first do
      local e = lines[first + i]
      local key = "g" .. i
      local th = K.textHeight(e.text or "", 12.5, false, ws[2] - 14)
      local rh = math.max(30, th + 14)
      if yy + rh > limit then break end
      c:text(key .. "T", K.when(e.t), xs[1], yy, { size = 12, color = "ink3", mid = rh })
      c:dot(key .. "D", xs[2], yy, LOG_DOT[e.tone] or "off", { mid = rh })
      c:text(key, e.text or "", xs[2] + 14, yy + (rh - th) / 2, { size = 12.5, color = "ink2", w = ws[2] - 14, wrap = true })
      c:hline(key .. "L", 0, yy + rh - 1, bw)
      yy = yy + rh
    end
    y = yy
  end
  local secs = api("feed", "sections") or {}
  local names = {}
  for n in pairs(secs) do names[#names + 1] = n end
  table.sort(names)
  local sy = y + 16
  y = c:sec("dataLogSec", 0, sy, bw, "Verified site data", K.plural(api("relay", "held") or 0, "string") .. " carried for guildmates")
  c:hline("dataLogTop", 0, y, bw)
  if #names == 0 then c:text("logNone", "No verified site data yet.", 8, y + 1, { size = 12, color = "ink3", mid = 34 }) return end
  local xs2, ws2 = K.cols(bw, st.details and { 200, 150, 150, "fr" } or { 200, "fr" })
  for i, n in ipairs(names) do
    local s = secs[n]
    local ry = y + 1 + (i - 1) * 32
    if ry + 32 > bh then break end
    c:text("l" .. i, sectionName(n), xs2[1], ry, { size = 13, mid = 31, w = ws2[1] })
    c:text("l" .. i .. "T", K.when(api("feed", "asOf", n) or s.t), xs2[2], ry, { size = 12, color = "ink3", mid = 31 })
    if st.details then
      c:text("l" .. i .. "R", "Version " .. tostring(s.rev or "?"):sub(1, 8), xs2[3], ry, { size = 12, narrow = true, color = "ink3", mid = 31 })
      local from = tostring(s.from or "file")
      c:text("l" .. i .. "F", from == "file" and "Uploader's file" or ((from:gsub("^relay:", "Relay from "))), xs2[4], ry, { size = 12, color = "ink3", mid = 31, w = ws2[4] })
    end
    c:hline("l" .. i .. "L", 0, ry + 31, bw)
  end
  -- Version and source are for troubleshooting with an officer; the default view is the name and the time.
  local by = y + 1 + math.min(#names, math.max(0, math.floor((bh - y - 1) / 32))) * 32 + 12
  c:button("logDetails", 0, by, st.details and "Hide details" or "Show details", { variant = "ghost", sm = true,
    onClick = function() st.details = not st.details UI.redraw() end,
    tip = function(tt)
      tt:SetText("Details", 1, 1, 1)
      K.tipLine(tt, "Adds each section's version (a short fingerprint of its content, handy when an officer asks) and how it reached this PC.", "ink2", true)
    end })
end

function page.onTab(st) st.scroll = 0 end
function page.render(c, st, bw, bh)
  st.tab = st.tab or "status"
  local y0 = 0
  if K.missingWishlistsInRaid() then
    local _, wh = c:banner("wlWarn", 0, 0, bw, "warn", K.MISSING_WISHLIST_WARN, nil)
    y0 = wh + 10
  end
  if st.tab == "outbox" then return drawOutbox(c, st, bw, bh, y0) end
  if st.tab == "log" then return drawLog(c, st, bw, bh, y0) end
  local th = tiles(c, bw, y0)
  local lw = math.floor((bw - 20) * .45)
  local rw = bw - 20 - lw
  siteData(c, 0, th + 16, lw)
  waitingList(c, lw + 20, th + 16, rw, bh, st)
end

UI.register(page)
