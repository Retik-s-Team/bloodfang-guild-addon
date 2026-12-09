-- Characters (mockup frames b1-b5): every character this WoW account played with the addon and its state on the site (plus
-- the site account's characters on another WoW account, from the feed's me.chars: Linked, no action), and
-- the link flow for the logged-in character: paste the site code (b2), copy the link string (b3), linked (b4), errors (b5),
-- and the link page's address to copy (Open link page: <site>/settings/link, the site address from the build config).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

-- Not a page of its own any more: Settings draws it as its Characters tab (UI/Settings.lua), with the Characters /
-- Link this character switch in the header. Its state stays in UI.state("chars"); UI.show("chars", ...) lands there.
local page = { id = "chars", label = "Characters" }
page.TABS = { { label = "Characters", id = "list" }, { label = "Link this character", id = "link" } }
page.sub = "Link a character to your account on the guild site"

local NEEDS = { ["not-linked"] = true, relink = true }
function page.badge()
  local n = 0
  for _, t in ipairs(K.toons()) do if NEEDS[K.linkState(t.guid)] then n = n + 1 end end
  if n > 0 then return "amb", n end
end

local function outboxEntry(key)
  local e = api("outbox", "get", key)
  if e then return e end
  local d = K.db()
  return d and d.outbox and d.outbox[key]
end
local function linkEntry() return outboxEntry("link:" .. tostring(UnitGUID("player"))) end

-- ---------------------------------------------------------------- b1: the list
local TYPE_LABEL = { recipes = "Recipes", gbank = "Guild bank", ranks = "Guild ranks", signup = "Signup", loot = "Loot", link = "Link" }
-- The newest outbox entry of a character on this PC (this WoW account's uploads only).
local function lastEntry(guid)
  local me = UnitGUID("player")
  local best
  for _, e in ipairs(api("outbox", "list") or {}) do
    local key = e.key or ""
    local mine = e.guid == guid or key:find(guid, 1, true) or (e.guid == nil and guid == me and not key:find("Player%-"))
    if mine and (not best or (e.t or 0) > (best.t or 0)) then best = e end
  end
  return best
end
-- The Last upload cell: only a date and time in one style ("Dec 3, 8:26 AM"), or a dash. What was uploaded lives in the tooltip and on Sync.
local function lastUpload(guid)
  local best = lastEntry(guid)
  if not best then return "-" end
  local t = best.state == "Refused" and (best.receiptAt or best.t) or best.t
  return (t and K.dateTime(t)) or "-"
end
-- The full detail for the row tooltip (the cell may be cut short).
local function lastUploadDetail(guid)
  local best = lastEntry(guid)
  if not best then return "Last upload: none from this PC yet" end
  local label = TYPE_LABEL[best.type] or best.type or "Upload"
  local t = best.state == "Refused" and (best.receiptAt or best.t) or best.t
  local at = t and K.dateTime(t) or "?"
  if best.state == "Refused" then return ("Last upload: %s, refused %s"):format(label, at) end
  return ("Last upload: %s, %s%s"):format(label, at, best.state and (" · " .. tostring(best.state)) or "")
end
local EXPLAIN = {
  ["linked-main"] = "%s is your main on the site. Uploads signed here count as yours.",
  linked = "%s is linked to your account on the site.",
  pending = "A link string was made for %s. The chip turns green once the site lists it.",
  relink = "%s was linked again on another computer, so uploads signed here are refused. Log in to %s and link it again.",
  ["not-linked"] = "Log in to %s and link it from this window.",
  ["not-in-guild"] = "%s wasn't in the guild when it last logged in.",
  other = "%s is on another WoW account of yours. Its uploads come from that account.",
}
-- A feed-only character (K.accountChars other = true): linked on the site, its link secret lives on the other WoW account.
local function rowState(t) if t.other then return t.main and "linked-main" or "linked" end return K.linkState(t.guid) end
local function drawList(c, st, bw, bh)
  local me = K.me()
  local _, h = c:banner("info", 0, 0, bw, "info", nil, ("You're playing %s. A character can only be linked while you're logged in to it, so the other rows tell you where to go.")
    :format(K.paint("ink", me.name or "?")))
  local y = h + 14
  local xs, ws = K.cols(bw, { "fr", 54, 170, 170, 100 })
  c:hline("top", 0, y, bw)
  local hd = { "Character", "Level", "On the site", "Last upload" }
  for i, t in ipairs(hd) do c:text("hd" .. i, t:upper(), xs[i], y + 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("hdLine", 0, y + 27, bw)
  y = y + 28
  local last = api("feed", "lastUpdate")
  local rows = K.accountChars()
  local fit = math.max(1, math.floor((bh - y) / 39))
  local first = math.min(st.listScroll or 0, math.max(0, #rows - fit))
  st.listScroll = first
  local scroll = #rows > fit
  if scroll then
    local top, h = y, fit * 39
    c:rect("listTrack", bw - 3, top, 3, h, "line", 1, "BACKGROUND", 1)
    local th = math.max(18, math.floor(h * fit / #rows))
    c:rect("listThumb", bw - 3, top + math.floor((h - th) * first / (#rows - fit)), 3, th, "gold2", 1, "BORDER", 1)
  end
  for i = 1, math.min(fit, #rows - first) do
    local t = rows[first + i]
    local key = "r" .. i
    local ry = y + (i - 1) * 39
    c:classIcon(key .. "Icon", xs[1], ry, 16, t.class, { mid = 38 })
    local nm = c:text(key .. "Name", t.name or "?", xs[1] + 23, ry, { size = 13, color = K.classHex(t.class), mid = 38 })
    if t.guid == me.guid then c:text(key .. "You", "(you)", xs[1] + 28 + math.ceil(nm:GetStringWidth()), ry, { size = 12, color = "ink3", mid = 38 }) end
    c:text(key .. "Level", tostring(t.level or ""), xs[2], ry, { size = 12, narrow = true, color = "ink3", mid = 38 })
    local state = rowState(t)
    local s = K.STATE[state] or K.STATE["not-linked"]
    c:chip(key .. "State", xs[3], ry, s[1], s[2], { check = s[3], mid = 38 })
    local name = t.name or "this character"
    local current = not t.other and t.guid == me.guid
    -- Last upload: a time or "-" only. The site feed has no per-character upload time, so a character on another WoW
    -- account shows "-"; where it is goes in the tooltip.
    c:text(key .. "Last", t.other and "-" or lastUpload(t.guid), xs[4], ry, { size = 12, color = "ink3", mid = 38, w = ws[4] })
    -- The tooltip covers the row up to the action column (name, level, chip and last upload), so the action keeps its clicks.
    c:hit(key .. "Tip", xs[1], ry, xs[5] - xs[1], 38, nil, function(tt)
      tt:SetText(s[2], 1, 1, 1)
      tt:AddLine((EXPLAIN[t.other and "other" or state] or "%s"):format(name, name), K.col("ink2"))
      if t.other then tt:AddLine("Last upload: not in the site data", K.col("ink2"))
      else tt:AddLine(lastUploadDetail(t.guid), K.col("ink2")) end
      if current and K.isLinked(state) then tt:AddLine("To link it again, open Link this character.", K.col("ink2")) end
      if last then tt:AddLine("From the site feed, " .. K.when(last), K.col("ink3")) end
    end)
    local ax = xs[5] + ws[5]
    if t.other then -- no action: linking needs that character logged in, on its own WoW account
    elseif current then
      -- Linked (or pending): no action here; relinking is on the Link this character tab. Not linked: Link...
      if not K.isLinked(state) and state ~= "pending" then
        c:button(key .. "Act", ax, ry, "Link...", { variant = "pri", sm = true, right = true, mid = 38,
          onClick = function() st.tab = "link" UI.redraw() end })
      end
    elseif state == "not-linked" then c:text(key .. "Note", "log in to link", ax, ry, { size = 12, color = "ink3", right = true, mid = 38 })
    elseif state == "relink" then c:text(key .. "Note", "log in to relink", ax, ry, { size = 12, color = "ink3", right = true, mid = 38 }) end
    c:hline(key .. "Line", 0, ry + 38, bw)
  end
end

-- ---------------------------------------------------------------- b2-b5: the link flow
local function who(c, bw, tone, text, check)
  local me = K.me()
  c:classIcon("whoIcon", 0, 0, 34, me.class)
  c:text("whoName", me.name or "?", 46, 1, { size = 15, color = K.classHex(me.class) })
  local g = K.guildName()
  c:text("whoSub", ("Level %d %s%s"):format(me.level or 0, K.className(me.class), g and (" · " .. g) or ""), 46, 21, { size = 12, color = "ink3" })
  c:chip("whoState", bw, 0, tone, text, { right = true, mid = 34, check = check })
  c:hline("whoLine", 0, 46, bw)
  return 47
end
-- A numbered step: circle (square in game), title, optional content drawn by fn(x, y) returning its height.
local function step(c, key, y, bw, n, state, title, fn, last)
  local cy = y + 12
  if state == "done" then
    c:box(key .. "Dot", 0, cy, 24, 24, { .30, .85, .39, .14 }, { .30, .85, .39, .4 }, { layer = "BORDER", sub = 0 })
    c:icon(key .. "Check", 4, cy + 4, 16, K.TEX.check, { noBorder = true, coord = { 0, 1, 0, 1 }, vertex = "ok" })
  elseif state == "on" then
    c:box(key .. "Dot", 0, cy, 24, 24, "red", "priEdge", { layer = "BORDER", sub = 0 })
    c:text(key .. "N", tostring(n), 12, cy + 6, { size = 12, narrow = true, color = "white", center = true })
  else
    c:box(key .. "Dot", 0, cy, 24, 24, nil, "line", { layer = "BORDER", sub = 0 })
    c:text(key .. "N", tostring(n), 12, cy + 6, { size = 12, narrow = true, color = "ink3", center = true })
  end
  c:text(key .. "Title", title, 40, cy, { size = 13, color = state == "off" and "ink3" or state == "on" and "gold" or "ink2", mid = 24, w = bw - 40 })
  local h = 24
  if fn then h = h + 4 + fn(40, cy + 28) end
  -- No divider after the last step: the dialog (or page) already has a footer line just below.
  if not last then c:hline(key .. "Line", 0, cy + h + 12, bw) end
  return y + h + 25
end

local function codeCheck(text)
  local raw = (text or ""):gsub("[%s%-]", "")
  if raw == "" then return nil end
  if #raw == 8 and raw:match("^[%w]+$") then return "ok" end
  if ns.linkCode and ns.linkCode(text) then return "ok" end
  if #raw ~= 26 then return ("That's %d characters. A link code has 26."):format(#raw) end
  return "That code has a character a site code never uses. Copy it again from the site."
end
UI.codeCheck = codeCheck

local function makeString(st, text)
  local r = api(nil, "linkStart", text, true)
  if type(r) ~= "table" then st.linkErr = "Linking needs a newer addon build." UI.redraw() return end
  if not r.ok then st.linkErr = codeCheck(text) or "That isn't a link code from the site." UI.redraw() return end
  local raw = (text or ""):gsub("[%s%-]", ""):upper()
  st.code, st.linkString, st.made, st.linkErr, st.codeText = raw, r.s, true, nil, nil
  UI.redraw()
end

local function drawPaste(c, st, bw, refused, inDialog)
  local state = K.linkState(UnitGUID("player"))
  local y
  if inDialog then y = 0 -- the dialog's title names the character; the page behind shows who it is
  elseif state == "relink" or refused then y = who(c, bw, "bad", "Not linked")
  elseif K.isLinked(state) then y = who(c, bw, "ok", "Linked", true)
  else y = who(c, bw, "warn", "Not linked") end
  if refused then
    local _, h = c:banner("refused", 0, y + (inDialog and 0 or 12), bw, "bad", "The site refused your last link string.",
      api("outbox", "reasonText", refused) or "Get a new code and paste it below.", { extra = 16 })
    local gap = inDialog and 0 or 12
    c:text("refusedAt", "Receipt from the site feed · " .. K.when(refused.receiptAt or refused.t), 37, y + gap + h - 25, { size = 11.5, color = "ink3" })
    y = y + gap + h
  end
  local y1 = y
  y = step(c, "s1", y, bw, 1, "done", refused and "Get a new code on the site" or "Get a code on the site: Settings, then Link a character")
  local t1 = c.w.s1Title
  c:button("openLink", 40 + math.ceil(t1:GetStringWidth()) + 12, y1 + 12, "Open link page", { sm = true, mid = 24,
    onClick = function() st.urlPopup = true UI.redraw() end, tip = function(tt) tt:SetText("The site's Link page", 1, 1, 1) tt:AddLine("Shows its address to copy into your browser.", K.col("ink2")) end })
  local typed = st.codeText or ""
  local check = codeCheck(typed)
  local err = st.linkErr or (check ~= "ok" and check or nil)
  y = step(c, "s2", y, bw, 2, "on", "Paste the code here", function(x, cy)
    c:edit("code", x, cy + 6, 380, 28, { narrow = true, size = 14, maxLetters = 64, err = err ~= nil, focusLook = err == nil and typed ~= "",
      placeholder = "8 or 26 letters and numbers",
      onChange = function(text, user) if user then st.codeText, st.linkErr = text, nil UI.redraw() end end,
      onEnter = function(self) if codeCheck(self:GetText()) == "ok" then makeString(st, self:GetText()) end end })
    -- The help sits under the 380-wide input (mockup .help) and wraps there.
    local help = c:text("codeHelp", err or "26 letters and numbers. Spaces and dashes are fine. Codes last 10 minutes.", x, cy + 39,
      { size = 11.5, color = err and "bad" or "ink3", w = 380, wrap = true, spacing = 2 })
    c:button("make", x + 388, cy + 6, "Link character", { variant = "pri", disabled = check ~= "ok",
      onClick = function() makeString(st, st.codeText) end })
    return 6 + 28 + 5 + math.max(16, help:GetHeight() + 2)
  end)
  y = step(c, "s3", y, bw, 3, "off", "Copy the link string and paste it on the same site page")
  y = step(c, "s4", y, bw, 4, "off", refused and "Done" or "Done: the site confirms on the next sync", nil, true)
  -- Other messages (b5): already linked, not in a guild.
  local warns = {}
  local d = K.db()
  local held = d and d.chars and d.chars[UnitGUID("player")]
  if held and held.secret and not inDialog then
    warns[#warns + 1] = { "Already linked.", "Making a new string replaces the old link once you paste it; until then uploads still use the old one." }
  end
  if not (IsInGuild and IsInGuild()) then
    warns[#warns + 1] = { "Not in a guild.", "Linking works, but signups and loot need you in the guild." }
  end
  if #warns > 0 then
    local w = #warns == 2 and math.floor((bw - 8) / 2) or bw
    local maxH = 0
    for i, wn in ipairs(warns) do
      local _, h = c:banner("warn" .. i, (i - 1) * (w + 8), y + 16, w, "warn", wn[1], wn[2])
      maxH = math.max(maxH, h)
    end
    y = y + 16 + maxH
  end
  return y
end

local function drawCopy(c, st, bw, inDialog)
  local y = inDialog and 0 or who(c, bw, "warn", "Link pending")
  local e = linkEntry()
  local s = st.linkString or (e and e.s) or ""
  y = step(c, "s1", y, bw, 1, "done", "Get a code on the site")
  local code = st.code
  y = step(c, "s2", y, bw, 2, "done", "Paste the code here" .. (code and #code > 8 and (" " .. K.paint("ink3", "· " .. code:sub(1, 4) .. "..." .. code:sub(-4))) or ""))
  y = step(c, "s3", y, bw, 3, "on", "Copy this string and paste it on the same site page", function(x, cy)
    -- The box is the mockup's 74 high, taller when the string needs more lines (10 + 10 side and 8 + 8 top insets), so
    -- the whole string shows inside it.
    local boxH = math.max(74, K.textHeight(s, 12, true, bw - x - 20, true) + 16 + 4)
    local eb = c:edit("linkString", x, cy + 6, bw - x, boxH, { narrow = true, size = 12, multi = true, focusLook = true })
    if eb:GetText() ~= s then eb:SetText(s) end
    eb:SetScript("OnTextChanged", function(self, user) if user and self:GetText() ~= s then self:SetText(s) self:HighlightText() end end)
    eb:HighlightText()
    eb:SetFocus()
    local by = cy + 6 + boxH + 8
    c:button("selectAll", x, by, "Select all", { onClick = function() eb:HighlightText() eb:SetFocus() end })
    c:text("copyHelp", "Selected. Press " .. K.paint("ink", "Ctrl+C") .. ", then paste on the site. Nothing comes back to paste here.",
      x + 98, by, { size = 11.5, color = "ink3", mid = 26 })
    return 6 + boxH + 8 + 26
  end)
  local here = api("feed", "uploaderHere")
  return step(c, "s4", y, bw, 4, "off", "Done: the site confirms on the next sync", function(x, cy)
    local fs = c:text("doneHelp", (here and "The uploader on this PC posts it after your next sync (Sync now)." or "Paste it on the site, or let the uploader on this PC post it after your next sync.")
      .. " You can close this window; the chip turns green by itself.", x, cy - 2, { size = 11.5, color = "ink3", w = bw - x, wrap = true, spacing = 2 })
    return math.max(14, fs:GetHeight() - 2)
  end, true)
end

local function drawDone(c, st, bw)
  -- Linked-state view: header, account and times, what this character syncs, then actions. Relink opens the 4-step flow.
  local me = K.me()
  local state = K.linkState(me.guid)
  local chip = K.STATE[state] or K.STATE.linked
  local y = who(c, bw, chip[1], chip[2], chip[3])
  -- Keep the existing test hooks: "Name is linked" and the site account in okSub.
  c:text("okTitle", (me.name or "?") .. " is linked", 0, y + 12, { size = 18, color = "ink" })
  local feedMe = api("feed", "get", "me")
  local display = feedMe and feedMe.user and feedMe.user.display
  -- When it was linked: the site feed's link (it lists the last 7 days only), else the time this PC made the link.
  local linkedAt
  for _, l in ipairs((feedMe and feedMe.links) or {}) do if l.guid == me.guid then linkedAt = l.at end end
  if not linkedAt then
    local held = K.db() and K.db().chars and K.db().chars[me.guid]
    linkedAt = held and tonumber(held.linkedAt) or nil
  end
  local account = display and (display .. "'s site account") or "your site account"
  c:text("okSub", "on " .. account, 0, y + 36, { size = 12.5, color = "ink2" })
  y = y + 56

  y = c:sec("linkSec", 0, y, bw, "On the site")
  c:hline("linkTop", 0, y, bw)
  local facts = { { "Site account", display or "Your site account" } }
  if linkedAt then facts[#facts + 1] = { "Linked", K.dateTime(linkedAt) } end -- no date known: no row
  facts[#facts + 1] = { "Last upload", lastUpload(me.guid) }
  facts[#facts + 1] = { "Main", (api("feed", "main") == me.guid) and "This character" or (api("feed", "main") and ("Currently: " .. (K.charName(api("feed", "main")) or "?")) or "Not set on the site") }
  local xs, ws = K.cols(bw, { 200, "fr" })
  local FACT_KEY = { ["Site account"] = 1, Linked = 2, ["Last upload"] = 3, Main = 4 }
  for i, r in ipairs(facts) do
    local ry = y + 1 + (i - 1) * 28
    local k = FACT_KEY[r[1]]
    c:text("fact" .. k .. "L", r[1], xs[1], ry, { size = 13, color = "ink3", mid = 27 })
    c:text("fact" .. k, r[2], xs[2], ry, { size = 13, mid = 27 })
    c:hline("fact" .. k .. "Line", 0, ry + 27, bw)
  end
  y = y + 1 + #facts * 28 + 12

  y = c:sec("onSec", 0, y, bw, "What this character syncs")
  c:hline("onTop", 0, y, bw)
  local rows = {
    { "Raid signups", "From Raids & Signups, level 60 only" },
    { "Guild bank and loot", "Uploads are signed as this character" },
    { "Recipes", "Profession windows you open" },
    { "Guild ranks", "When an officer reads them" },
  }
  local xs2, ws2 = K.cols(bw, { 22, 200, "fr" })
  for i, r in ipairs(rows) do
    local ry = y + 1 + (i - 1) * 28
    c:icon("on" .. i .. "Ic", xs2[1], ry + 7, 14, K.TEX.check, { noBorder = true, coord = { 0, 1, 0, 1 }, vertex = "ok" })
    c:text("on" .. i, r[1], xs2[2], ry, { size = 13, mid = 27 })
    c:text("on" .. i .. "R", r[2], xs2[3], ry, { size = 12, color = "ink3", mid = 27 })
    c:hline("on" .. i .. "L", 0, ry + 27, bw)
  end
  y = y + 1 + #rows * 28 + 12

  local _, ow = c:button("openSite", 0, y, "Open on the site", { onClick = function() st.urlPopup = true UI.redraw() end,
    tip = function(tt) tt:SetText("Open on the site", 1, 1, 1) K.tipLine(tt, "Shows the site's link page address to copy into your browser.", "ink2", true) end })
  local _, gw = c:button("goRaids", ow + 10, y, "Go to Raids & Signups", { variant = "pri", onClick = function() UI.show("raids") end })
  -- Relink opens a dialog over this page (UI.relinkDialog); closing it comes back here.
  c:button("relink", ow + 10 + gw + 10, y, "Relink this character", {
    onClick = function() st.relink, st.made, st.relinkBase, st.codeText, st.linkErr = true, nil, true, nil, nil UI.redraw() end,
    tip = function(tt)
      tt:SetText("Relink this character", 1, 1, 1)
      K.tipLine(tt, "Opens the link steps: get a new code on the site, paste it here, then paste the string it gives back. Until the site takes the new string, uploads keep using the old link.", "ink2", true)
    end })
end

-- ---------------------------------------------------------------- the link page's address (Open link page)
-- A small dialog with <site>/settings/link selected in a read-only box, so Ctrl+C copies it. A build without the site
-- address (ns.siteUrl "") shows the path alone. X or Esc closes it.
local LINK_PATH = "/settings/link"
function UI.linkPageUrl()
  local site = type(ns.siteUrl) == "string" and ns.siteUrl or ""
  return site .. LINK_PATH, site ~= ""
end
local function drawUrl(o, st, ow, oh)
  local url, hasSite = UI.linkPageUrl()
  local function close() st.urlPopup = nil UI.redraw() end
  UI.dialog(function() st.urlPopup = nil UI.redraw() end)
  o:rect("veil", 0, 0, ow, oh, "veil", .66, "BACKGROUND", -8)
  local w = 460
  local x0, y0 = math.floor((ow - w) / 2), 90
  local ix, iw = x0 + 18, w - 36
  o:text("urlTitle", "The site's Link page", ix, y0 + 16, { size = 16, color = "gold", w = iw - 28 })
  o:button("urlClose", x0 + w - 8, y0 + 8, "x", { variant = "ghost", w = 24, h = 24, right = true, close = true, onClick = close })
  o:hline("urlTL", x0, y0 + 48, w)
  local cap = o:text("urlCap", hasSite and "Copy this address into your browser:" or "Add this to your guild site's address",
    ix, y0 + 62, { size = 12, color = "ink2", w = iw, wrap = true, spacing = 2 })
  local y = y0 + 62 + math.ceil(cap:GetHeight()) + 8
  local eb = o:edit("urlBox", ix, y, iw, 30, { narrow = true, size = 13, focusLook = true,
    onChange = function(text, user)
      local box = o.w.urlBox
      if user and box and text ~= url then box:SetText(url) box:HighlightText() end
    end })
  if eb:GetText() ~= url then eb:SetText(url) end
  eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() close() end)
  eb:HighlightText()
  eb:SetFocus()
  y = y + 30 + 8
  local help = o:text("urlHelp", "Selected: press " .. K.paint("ink", "Ctrl+C") .. " to copy it. Get a code there and paste it in step 2.",
    ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true, spacing = 2 })
  y = y + math.ceil(help:GetHeight()) + 16
  local h = y - y0
  o:box("urlFrame", x0, y0, w, h, "bg", "edge", { sub = -6 })
  o:hit("veilHit", 0, 0, ow, oh, function() end, nil, true)
  o.w.veilHit:SetFrameLevel(o.frame:GetFrameLevel())
end

-- Does the site's own data list this character as linked? (A character linked before: relinking is a dialog over its
-- linked view, never a page of its own.)
local function siteLists(guid)
  local me = api("feed", "get", "me")
  for _, m in ipairs((me and me.chars) or {}) do if m.guid == guid then return true end end
  return false
end
local function linkView(st)
  local guid = UnitGUID("player")
  local state = K.linkState(guid)
  local e = linkEntry()
  if st.made and e and e.state == "Accepted" then st.made, st.relink, st.relinkBase = nil, nil, nil end
  -- The linked view stays behind the relink dialog; a character the site lists keeps its linked view while a new
  -- string waits for the site.
  if st.relinkBase or (siteLists(guid) and (state == "pending" or K.isLinked(state)) and not st.made) then return "done" end
  if st.made or state == "pending" then return "copy" end
  local refused = e and e.state == "Refused" and e or nil
  if refused then return "paste", refused end
  if K.isLinked(state) then return "done" end
  return "paste"
end

-- ---------------------------------------------------------------- the relink dialog
-- The 4-step flow in a dialog over the linked view. X, Cancel or Esc close it and the linked view is still there.
local DLG_W = 620
local function closeRelink(st) st.relink, st.relinkBase, st.made, st.codeText, st.linkErr = nil, nil, nil, nil, nil UI.redraw() end
function UI.relinkDialogOpen() local st = UI.state("chars") return st.relink and true or false end
local function drawRelink(o, st, ow, oh)
  local me = K.me()
  local e = linkEntry()
  local refused = e and e.state == "Refused" and e or nil
  local state = K.linkState(UnitGUID("player"))
  local copy = st.made or (state == "pending" and e ~= nil)
  UI.dialog(function() closeRelink(st) end)
  o:rect("veil", 0, 0, ow, oh, "veil", .66, "BACKGROUND", -8)
  local f = UI.relinkInner
  if not f then
    f = CreateFrame("Frame", nil, o.frame)
    f:EnableMouse(true)
    f.c = K.canvas(f)
    UI.relinkInner = f
    UI.sidePanels = UI.sidePanels or {}
    UI.sidePanels[#UI.sidePanels + 1] = f
  end
  f:SetParent(o.frame)
  f:SetFrameLevel(o.frame:GetFrameLevel() + 20)
  local x0 = math.floor((ow - DLG_W) / 2)
  local ix, iw = x0 + 18, DLG_W - 36
  f:SetWidth(iw)
  -- content first (its height sizes the dialog), anchored at a provisional top
  local top = 62
  f:ClearAllPoints()
  f:SetPoint("TOPLEFT", o.frame, "TOPLEFT", ix, -top)
  f:Show()
  local ic = f.c
  ic:begin()
  local endY = copy and drawCopy(ic, st, iw, true) or drawPaste(ic, st, iw, refused, true)
  ic:finish()
  local ih = math.max(60, (endY or 0) - 13)
  f:SetHeight(ih)
  local h = top + ih + 14 + 1 + 12 + 26 + 12
  local y0 = math.max(6, math.floor((oh - h) / 2))
  f:ClearAllPoints()
  f:SetPoint("TOPLEFT", o.frame, "TOPLEFT", ix, -(y0 + top))
  o:text("rlTitle", "Relink " .. (me.name or "this character"), ix, y0 + 16, { size = 16, color = "gold", w = iw - 30 })
  o:button("rlClose", x0 + DLG_W - 8, y0 + 8, "x", { variant = "ghost", w = 24, h = 24, right = true, close = true, onClick = function() closeRelink(st) end })
  o:hline("rlTL", x0, y0 + 48, DLG_W)
  local fy = y0 + top + ih + 14
  o:hline("rlFL", x0, fy, DLG_W)
  o:button("rlCancel", ix, fy + 13, copy and "Close" or "Cancel", { onClick = function() closeRelink(st) end })
  o:text("rlNote", copy and "The linked view stays as it is until the site takes the new string." or "Nothing changes until you paste the string it gives back on the site.",
    ix + iw, fy + 13, { size = 11.5, color = "ink3", right = true, mid = 26, w = iw - 100 })
  o:box("rlBox", x0, y0, DLG_W, h, "bg", "edge", { sub = -6 })
  o:hit("veilHit", 0, 0, ow, oh, function() end, nil, true)
  o.w.veilHit:SetFrameLevel(o.frame:GetFrameLevel())
end
function page.wheel(st, d)
  -- The list of characters scrolls by rows; the Link tab uses the window body's scroll frame instead.
  if st.tab == "link" then return false end
  st.listScroll = math.max(0, (st.listScroll or 0) - d)
end
function page.onTab(st) st.urlPopup, st.listScroll, st.bodyScroll, st.relink, st.relinkBase = nil, 0, 0, nil, nil end
function page.render(c, st, bw, bh, o, ow, oh)
  if st.tab == "link" then
    local v, refused = linkView(st)
    st.view = v
    if v == "copy" then drawCopy(c, st, bw)
    elseif v == "done" then drawDone(c, st, bw)
    else drawPaste(c, st, bw, refused) end
    -- The site's Link page address sits over everything, the relink dialog included; closing it brings the dialog back.
    if st.urlPopup and o then drawUrl(o, st, ow, oh)
    elseif v == "done" and st.relink and o then drawRelink(o, st, ow, oh) end
    return
  end
  st.view, st.urlPopup = "list", nil
  drawList(c, st, bw, bh)
end

UI.charsPage = page
UI.state("chars")
