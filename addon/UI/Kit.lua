-- UI kit: colours and type from the approved mockups (window style A: flat dark, gold edges, crimson primary, client fonts
-- only), the widgets every page uses, and a small "canvas" that places widgets by key so a page can redraw any state.
-- Sizes are the mockup's CSS pixels; the window's scale makes one unit one screen pixel at 1080p (Window.lua).
local ADDON, ns = ...
local K = {}
ns.ui = ns.ui or {}
ns.ui.K = K
ns.ui.errors = ns.ui.errors or {}

-- ---------------------------------------------------------------- colours (addon.css)
local C = {
  gold = "ffd100", gold2 = "c9a24a", edge = "8f7339", edge2 = "5a4a2e", ink = "f7f3ec", ink2 = "d0c8bb", ink3 = "a39b8d",
  bg = "100d0c", bg2 = "171312", bg3 = "211a18", line = "4a3f38", red = "c40818", redHi = "e8142a", ok = "4cd964",
  warn = "f5b52e", bad = "ff5a4f", input = "0a0807", inputEdge = "615446", foot = "0d0b0a", sel = "2a2016",
  amberBg = "4a3510", menu = "0b0908", btn = "1b1612", pri = "9c0513", priEdge = "d9a441", dangerEdge = "b34a42",
  muteBg = "1d1816", btnEdge = "c0b6a5", infoBg = "15110e", veil = "050404", tipBg = "06060e", tipEdge = "6e6e78", black = "000000", white = "ffffff",
}
-- Contrast on bg (WCAG ratio): ink 17.5, ink2 11.7, ink3 7.0 (body, secondary and muted text all clear AA); line, edge2 and
-- inputEdge are raised so dividers, panel edges and inputs read on the dark background.
K.C = C
local CLASS_HEX = { WARRIOR = "c69b6d", HUNTER = "aad372", MAGE = "3fc7eb", PRIEST = "ffffff", ROGUE = "fff468",
  SHAMAN = "0070dd", WARLOCK = "8788ee", DRUID = "ff7c0a", PALADIN = "f48cba" }
local QUALITY_HEX = { [0] = "9d9d9d", [1] = "ffffff", [2] = "1eff00", [3] = "0070dd", [4] = "a335ee", [5] = "ff8000" }
K.CLASS_HEX, K.QUALITY_HEX = CLASS_HEX, QUALITY_HEX

local function hex(h)
  h = C[h] or h
  return tonumber(h:sub(1, 2), 16) / 255, tonumber(h:sub(3, 4), 16) / 255, tonumber(h:sub(5, 6), 16) / 255
end
-- A colour argument: a key of C, a "rrggbb" string or { r, g, b[, a] }. Returns r, g, b, a.
function K.col(c, a)
  if type(c) == "table" then return c[1], c[2], c[3], a or c[4] or 1 end
  local r, g, b = hex(c or "ffffff")
  return r, g, b, a or 1
end
local col = K.col
function K.classHex(class) return CLASS_HEX[class or ""] or C.ink end
function K.qualityHex(q) return QUALITY_HEX[tonumber(q) or 4] or QUALITY_HEX[4] end
-- "|cffrrggbb" .. text .. "|r"
function K.paint(c, text) return "|cff" .. (C[c] or c) .. tostring(text) .. "|r" end

-- Tones of chips and banners (addon.css .chip.* / .ban.*): text, background (colour, alpha), border (colour, alpha).
local TONES = {
  ok = { "ok", "ok", .10, "ok", .25 }, warn = { "warn", "warn", .10, "warn", .28 }, bad = { "bad", "bad", .10, "bad", .30 },
  mute = { "ink2", "muteBg", 1, "line", 1 }, gold = { "gold", "gold", .08, "gold", .25 }, red = { "white", "red", 1, "red", 1 },
}
local BANNERS = { ok = { "ok", .06, "ok", .35 }, warn = { "warn", .06, "warn", .35 }, bad = { "bad", .07, "bad", .40 },
  info = { "infoBg", 1, "edge2", 1 } }
local BANNER_ICON = { ok = "ok", warn = "warn", bad = "bad", info = "gold2" }

-- ---------------------------------------------------------------- client textures only
local WHITE = "Interface\\Buttons\\WHITE8X8"
K.TEX = {
  white = WHITE,
  check = "Interface\\Buttons\\UI-CheckBox-Check",
  caret = "Interface\\ChatFrame\\UI-ChatIcon-ScrollDown-Up",
  alert = "Interface\\DialogFrame\\UI-Dialog-Icon-AlertNew",
  info = "Interface\\GossipFrame\\GossipGossipIcon",
  note = "Interface\\Buttons\\UI-GuildButton-PublicNote-Up",
  classes = "Interface\\GLUES\\CHARACTERCREATE\\UI-CHARACTERCREATE-CLASSES",
  question = "Interface\\Icons\\INV_Misc_QuestionMark",
  coin = "Interface\\Icons\\INV_Misc_Coin_01",
  disenchant = "Interface\\Icons\\INV_Enchant_Disenchant",
  bag = "Interface\\Icons\\INV_Misc_Bag_10_Red",
  noteIcon = "Interface\\Icons\\INV_Misc_Note_01",
  relay = "Interface\\Icons\\Spell_Holy_PrayerOfSpirit",
  uploader = "Interface\\Icons\\INV_Misc_Note_02",
  clock = "Interface\\Icons\\INV_Misc_PocketWatch_01",
  refresh = "Interface\\Buttons\\UI-RefreshButton",
}
-- Sidebar icons (client icon textures stand in for the mockup's line icons).
K.NAV_ICON = { home = "Interface\\Icons\\INV_Misc_Rune_01", chars = "Interface\\Icons\\INV_Misc_Head_Human_01",
  raids = "Interface\\Icons\\INV_Misc_Head_Dragon_Black", loot = "Interface\\Icons\\INV_Misc_Bag_10_Red",
  sync = "Interface\\Icons\\INV_Misc_Note_01", set = "Interface\\Icons\\INV_Misc_Gear_01" }
-- Role glyphs: client spell icons (the mockup's shield / cross / sword / target).
K.ROLE_ICON = { TANK = "Interface\\Icons\\Ability_Warrior_DefensiveStance", HEALER = "Interface\\Icons\\Spell_Holy_FlashHeal",
  MELEE = "Interface\\Icons\\Ability_MeleeDamage", RANGED = "Interface\\Icons\\Ability_Marksmanship",
  DPS = "Interface\\Icons\\Ability_MeleeDamage" }
-- Card/roster role counts: Tank, Healer, DPS. DPS is counts.DPS when the feed has it, otherwise MELEE+RANGED
-- (SPEC 3.7.2). Static rosters are not treated as role-less; the numbers come from the feed as they are.
K.COUNT_ROLES = { "TANK", "HEALER", "DPS" }
function K.roleCount(counts, role)
  if type(counts) ~= "table" then return 0 end
  local function num(k)
    local v = counts[k]
    if v == nil and type(k) == "string" then
      v = counts[string.upper(k)] or counts[string.lower(k)]
    end
    return tonumber(v) or 0
  end
  if role == "DPS" then
    if counts.DPS ~= nil or counts.dps ~= nil then return num("DPS") end
    return num("MELEE") + num("RANGED")
  end
  return num(role)
end
-- The four cells of a raid's role counts (cards, the roster's counts line): Tank, Healer, Melee, Ranged. The feed's counts
-- win when they carry MELEE or RANGED. A site that doesn't send them yet (0 and 0) is read from the raid's own roster
-- members: each DPS member's type is the member's `dpsType` when the site sends one, a Hunter is always ranged, else
-- the old MELEE/RANGED role or the spec's. When the feed's counts are all 0 the tanks and healers come from the roster
-- too. No members to read (the roster section isn't loaded) but a DPS count: one DPS cell. Returns { { role, n }, ... }.
K.COUNT_CELLS = { "TANK", "HEALER", "MELEE", "RANGED" }
local MELEE_CLASS = { WARRIOR = true, ROGUE = true, PALADIN = true }
local function memberClass(m)
  return K.classToken(m.class) or (type(m.class) == "string" and m.class:upper() or nil)
end
local function memberRaidRole(m)
  if type(m) ~= "table" then return nil end
  local cls = memberClass(m)
  return ns.raidRole(m.role) or ns.raidRole(ns.specRole and ns.specRole(cls, m.spec))
end
function K.memberDpsType(m)
  if type(m) ~= "table" then return nil end
  local cls = memberClass(m) or ""
  if cls == "HUNTER" then return "ranged" end
  local v = ns.dpsTypeValue and ns.dpsTypeValue(m.dpsType)
  if v then return v end
  local r = type(m.role) == "string" and (m.role:gsub("^%s+", ""):gsub("%s+$", "")):upper() or ""
  if r == "MELEE" then return "melee" elseif r == "RANGED" then return "ranged" end
  local t = ns.dpsType and ns.dpsType(cls, m.spec)
  if t then return t end
  if MELEE_CLASS[cls] then return "melee" end
  if cls == "DRUID" or cls == "SHAMAN" then return nil end
  return "ranged"
end
-- The role icon key for a roster member: TANK, HEALER, MELEE, RANGED, DPS, or nil (no role and no spec).
-- Matches K.raidCounts so a member's row icon agrees with the roster counts and ranged DPS never show the melee sword.
function K.memberRoleIcon(m)
  local role = memberRaidRole(m)
  if not role then return nil end
  if role ~= "DPS" then return role end
  local ty = K.memberDpsType(m)
  if ty == "ranged" then return "RANGED" end
  if ty == "melee" then return "MELEE" end
  return "DPS"
end
function K.raidCounts(raid)
  local counts = raid and raid.counts
  local tank, healer = K.roleCount(counts, "TANK"), K.roleCount(counts, "HEALER")
  local function num(k) return K.roleCount(counts, k) end
  local melee, ranged = num("MELEE"), num("RANGED")
  local dps = K.roleCount(counts, "DPS")
  if melee + ranged == 0 then
    local members = (raid and raid.group ~= nil and K.api("feed", "roster", raid.group)) or {}
    local dm, dr, dt, dh = 0, 0, 0, 0
    for _, m in ipairs(members) do
      local role = memberRaidRole(m)
      if role == "DPS" then
        local ty = K.memberDpsType(m)
        if ty == "melee" then dm = dm + 1 elseif ty == "ranged" then dr = dr + 1 end
      elseif role == "TANK" then dt = dt + 1
      elseif role == "HEALER" then dh = dh + 1 end
    end
    if dm + dr > 0 then melee, ranged = dm, dr
    elseif dps > 0 then return { { "TANK", tank }, { "HEALER", healer }, { "DPS", dps } } end
    if tank + healer + dps == 0 then tank, healer = dt, dh end
  end
  return { { "TANK", tank }, { "HEALER", healer }, { "MELEE", melee }, { "RANGED", ranged } }
end
-- Seated (static) or signed-up (open) members with no raid role and no spec: the feed's `counts.none`, else counted
-- from the roster. A class alone is not a role (a Warrior is not guessed as melee or tank).
function K.rolelessCount(raid)
  local counts = raid and raid.counts
  if type(counts) == "table" and counts.none ~= nil then return tonumber(counts.none) or 0 end
  local members = (raid and raid.group ~= nil and K.api("feed", "roster", raid.group)) or {}
  local n = 0
  for _, m in ipairs(members) do
    if K.isStatic(raid) and m.party == nil then
      -- bench is not a seat
    elseif not memberRaidRole(m) then
      n = n + 1
    end
  end
  return n
end
-- Every instance on the site's raid list (Instance rows): a client icon, or K.instanceIcon returns the question mark.
local INSTANCE_ICON = {
  ["Molten Core"] = "Interface\\Icons\\Spell_Fire_Incinerate", ["Blackwing Lair"] = "Interface\\Icons\\INV_Misc_Head_Dragon_Black",
  ["Upper Blackrock Spire"] = "Interface\\Icons\\INV_Misc_Idol_03", ["Onyxia's Lair"] = "Interface\\Icons\\INV_Misc_Head_Dragon_01",
  ["Zul'Gurub"] = "Interface\\Icons\\INV_Misc_Idol_02", ["Ruins of Ahn'Qiraj"] = "Interface\\Icons\\INV_Misc_Idol_01",
  ["Temple of Ahn'Qiraj"] = "Interface\\Icons\\INV_Misc_Idol_01", ["Naxxramas"] = "Interface\\Icons\\INV_Misc_Bone_HumanSkull_01",
  ["Hyjal Summit"] = "Interface\\Icons\\INV_Misc_Head_Dragon_Green",
  ["Barrow Deeps"] = "Interface\\Icons\\Spell_Nature_Sleep",
  ["The Barrow Deeps"] = "Interface\\Icons\\Spell_Nature_Sleep",
}
function K.instanceIcon(name)
  if type(name) == "string" then
    local n = name:gsub("\226\128\153", "'")
    if INSTANCE_ICON[n] then return INSTANCE_ICON[n] end
    if ns.testRaids and ns.testRaids.enabled() then
      local ti = ns.testRaids.icon(n)
      if ti then return ti end
    end
  end
  return K.TEX.question
end
local CLASS_COORDS = { WARRIOR = { 0, .25, 0, .25 }, MAGE = { .25, .49609375, 0, .25 }, ROGUE = { .49609375, .7421875, 0, .25 },
  DRUID = { .7421875, .98828125, 0, .25 }, HUNTER = { 0, .25, .25, .5 }, SHAMAN = { .25, .49609375, .25, .5 },
  PRIEST = { .49609375, .7421875, .25, .5 }, WARLOCK = { .7421875, .98828125, .25, .5 }, PALADIN = { 0, .25, .5, .75 } }
function K.classCoords(class)
  local t = (CLASS_ICON_TCOORDS and CLASS_ICON_TCOORDS[class or ""]) or CLASS_COORDS[class or ""]
  return t
end
local CLASS_NAME = { WARRIOR = "Warrior", HUNTER = "Hunter", MAGE = "Mage", PRIEST = "Priest", ROGUE = "Rogue",
  SHAMAN = "Shaman", WARLOCK = "Warlock", DRUID = "Druid", PALADIN = "Paladin" }
function K.className(class)
  return (LOCALIZED_CLASS_NAMES_MALE and LOCALIZED_CLASS_NAMES_MALE[class or ""]) or CLASS_NAME[class or ""] or "?"
end
-- The addon's own list icon (build config ADDON_ICON; the toc drops IconTexture when there is none), else a client icon.
function K.brandIcon()
  local get = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
  local ok, v = pcall(get or function() end, ADDON, "IconTexture")
  if ok and type(v) == "string" and v ~= "" then return v end
  return "Interface\\Icons\\INV_Misc_Head_Dragon_Black"
end

-- ---------------------------------------------------------------- fonts: the client's own files
local fileText, fileNum
local function files()
  if not fileText then
    fileText = (GameFontNormal and GameFontNormal.GetFont and GameFontNormal:GetFont()) or "Fonts\\FRIZQT__.TTF"
    fileNum = (NumberFontNormal and NumberFontNormal.GetFont and NumberFontNormal:GetFont()) or "Fonts\\ARIALN.TTF"
  end
  return fileText, fileNum
end
local fontCache = {}
-- A font object at a mockup size: Friz Quadrata (text) or Arial Narrow (numbers, small labels; the mockup's Archivo Narrow).
function K.font(size, narrow)
  local key = (narrow and "N" or "T") .. math.floor(size * 10 + .5)
  local f = fontCache[key]
  if not f then
    local t, n = files()
    f = CreateFont(ADDON .. "Font" .. key)
    f:SetFont(narrow and n or t, size, "")
    f:SetTextColor(col("ink"))
    fontCache[key] = f
  end
  return f
end
function K.fs(parent, size, narrow, color, layer)
  local fs = parent:CreateFontString(nil, layer or "OVERLAY")
  fs:SetFontObject(K.font(size or 13, narrow))
  fs:SetTextColor(col(color or "ink"))
  fs:SetJustifyH("LEFT")
  if fs.SetWordWrap then fs:SetWordWrap(false) end
  return fs
end
function K.styleText(fs, size, narrow, color)
  fs:SetFontObject(K.font(size or 13, narrow))
  fs:SetTextColor(col(color or "ink"))
end
function K.tex(parent, layer, sub)
  local t = parent:CreateTexture(nil, layer or "ARTWORK", nil, sub or 0)
  return t
end
function K.color(t, c, a)
  local r, g, b, al = col(c, a)
  if t.SetColorTexture then t:SetColorTexture(r, g, b, al) else t:SetTexture(WHITE) t:SetVertexColor(r, g, b, al) end
end

-- ---------------------------------------------------------------- formatting
local dateFn = date or os.date
local function clean(s) return (s:gsub("^0", "")) end
function K.time(t) if not t then return "" end return clean(dateFn("%I:%M %p", t)) end
function K.hm(t) if not t then return "" end return clean(dateFn("%I:%M", t)) end
function K.day(t) if not t then return "" end return dateFn("%a %b ", t) .. tonumber(dateFn("%d", t)) end
function K.dayLong(t) if not t then return "" end return dateFn("%A, %b ", t) .. tonumber(dateFn("%d", t)) end
function K.dateShort(t) if not t then return "" end return dateFn("%b ", t) .. tonumber(dateFn("%d", t)) end
-- One consistent date+time, e.g. "Dec 3, 8:26 AM".
function K.dateTime(t) if not t then return "" end return K.dateShort(t) .. ", " .. K.time(t) end
function K.range(s, e) if not s then return "" end return K.time(s) .. (e and ("-" .. K.time(e)) or "") end
-- A time that is today: "7:31 PM", else "Nov 22".
function K.when(t)
  if not t then return "" end
  local now = GetServerTime()
  if dateFn("%Y%m%d", t) == dateFn("%Y%m%d", now) then return K.time(t) end
  return K.dateShort(t)
end
function K.ago(sec)
  sec = math.max(0, math.floor(sec or 0))
  if sec < 60 then return "1 min" end -- K.updated wraps it: "updated 10 min ago"
  if sec < 3600 then return math.floor(sec / 60) .. " min" end
  if sec < 86400 then return math.floor(sec / 3600) .. " h" end
  local d = math.floor(sec / 86400)
  return d .. (d == 1 and " day" or " days")
end
function K.updated(sec) return "updated " .. K.ago(sec) .. " ago" end
local WEEKDAY = { "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat" }
function K.weekday(w) return WEEKDAY[(tonumber(w) or 0) % 7 + 1] end
function K.plural(n, one, many) return n .. " " .. (n == 1 and one or (many or one .. "s")) end

-- ---------------------------------------------------------------- safe model calls
-- Calls ns[tbl][fn](...) when it exists; a failing call is recorded (ns.ui.errors) and returns nil, so a missing or
-- broken model never breaks the window (first run, no feed, older builds).
function K.api(tbl, fn, ...)
  local t = tbl and ns[tbl] or ns
  local f = t and t[fn]
  if type(f) ~= "function" then return nil end
  local r = { n = 0 }
  local function keep(ok, ...) r.n = select("#", ...) for i = 1, r.n do r[i] = (select(i, ...)) end return ok end
  if not keep(pcall(f, ...)) then
    local e = ns.ui.errors
    e[#e + 1] = tostring(tbl) .. "." .. tostring(fn) .. ": " .. tostring(r[1])
    return nil
  end
  return unpack(r, 1, r.n)
end
local api = K.api
function K.db() return ns.db and ns.db() end
function K.settings() local d = K.db() return d and d.settings or {} end
function K.me()
  local guid = UnitGUID("player")
  local name = UnitName("player")
  local _, class = UnitClass("player")
  return { guid = guid, name = name, class = class, level = UnitLevel("player") }
end
-- b1 site state of a character (ns.linkState when the model has it; a display fallback from the saved data otherwise).
function K.linkState(guid)
  local s = api(nil, "linkState", guid)
  if s then return s end
  local d = K.db() or {}
  local toon = d.toons and d.toons[guid]
  local c = d.chars and d.chars[guid]
  if toon and toon.guild == false then return "not-in-guild" end
  if guid == UnitGUID("player") and IsInGuild and not IsInGuild() then return "not-in-guild" end
  local e = d.outbox and d.outbox["link:" .. guid]
  if e and (e.state == "Pending" or e.state == "Sent" or e.state == "Relayed" or e.state == nil) then return "pending" end
  if c and c.secret then
    -- relink (SPEC 3.3.3): the site refused a string signed here, or the feed lists my characters without this one.
    if e and e.state == "Refused" and (e.error == "bad_sig" or e.reason == "bad_sig") then return "relink" end
    local me = api("feed", "get", "me")
    if me and type(me.chars) == "table" then
      local listed = false
      for _, m in ipairs(me.chars) do if m.guid == guid then listed = true end end
      if not listed then return "relink" end
    end
    if api("feed", "main") == guid then return "linked-main" end
    return "linked"
  end
  return "not-linked"
end
K.STATE = {
  ["linked-main"] = { "ok", "Linked · main", true }, linked = { "ok", "Linked", true }, pending = { "warn", "Link pending" },
  relink = { "bad", "Relink needed" }, ["not-linked"] = { "warn", "Not linked" }, ["not-in-guild"] = { "mute", "Not in the guild" },
}
function K.isLinked(state) return state == "linked" or state == "linked-main" end
-- Site data present at all (any verified section).
function K.hasFeed() return api("feed", "lastUpdate") ~= nil end
function K.feedAvailable()
  local v = api("feed", "available")
  if v == nil then return ns.sitePubKey ~= nil and ns.sitePubKey ~= "" end
  return v
end
K.MISSING_WISHLIST_WARN = "No wishlist data. /reload to load it"
function K.missingWishlistsInRaid()
  local s = api("loot", "current")
  if not (s and api("loot", "isRecording", s)) then return false end
  return api("ml", "wishlists") == nil
end

-- ---------------------------------------------------------------- composites (regions on a canvas frame)
local Comp = {}
Comp.__index = Comp
function Comp:Show() for _, r in ipairs(self._parts) do r:Show() end end
function Comp:Hide() for _, r in ipairs(self._parts) do r:Hide() end end
function Comp:ClearAllPoints() for _, r in ipairs(self._parts) do r:ClearAllPoints() end end
local function main(c) return c.bg or c.label or c.frame or c._parts[1] end
function Comp:IsShown() local p = main(self) return p ~= nil and p:IsShown() end
function Comp:IsVisible() local p = main(self) return p ~= nil and p:IsVisible() end
function Comp:GetBottom()
  local lo
  for _, r in ipairs(self._parts) do
    if r.GetBottom and (not r.IsShown or r:IsShown()) then
      local b = r:GetBottom()
      if b and (not lo or b < lo) then lo = b end
    end
  end
  return lo
end
local function comp(parts) local c = setmetatable({ _parts = {} }, Comp) for k, v in pairs(parts) do c[k] = v c._parts[#c._parts + 1] = v end return c end
local function at(r, f, x, y, w, h)
  r:ClearAllPoints()
  r:SetPoint("TOPLEFT", f, "TOPLEFT", x, -y)
  if w then r:SetWidth(w) end
  if h then r:SetHeight(h) end
end
K.at = at

-- Four 1 px edges around (x, y, w, h).
local function edges(f, layer, sub)
  return { K.tex(f, layer or "BORDER", sub), K.tex(f, layer or "BORDER", sub), K.tex(f, layer or "BORDER", sub), K.tex(f, layer or "BORDER", sub) }
end
local function placeEdges(e, f, x, y, w, h, c, a)
  at(e[1], f, x, y, w, 1) at(e[2], f, x, y + h - 1, w, 1) at(e[3], f, x, y, 1, h) at(e[4], f, x + w - 1, y, 1, h)
  for i = 1, 4 do K.color(e[i], c, a) e[i]:Show() end
end
-- Edges anchored to a frame's own sides (buttons, inputs).
local function frameEdges(f, layer)
  local e = edges(f, layer or "BORDER")
  e[1]:SetPoint("TOPLEFT") e[1]:SetPoint("TOPRIGHT") e[1]:SetHeight(1)
  e[2]:SetPoint("BOTTOMLEFT") e[2]:SetPoint("BOTTOMRIGHT") e[2]:SetHeight(1)
  e[3]:SetPoint("TOPLEFT") e[3]:SetPoint("BOTTOMLEFT") e[3]:SetWidth(1)
  e[4]:SetPoint("TOPRIGHT") e[4]:SetPoint("BOTTOMRIGHT") e[4]:SetWidth(1)
  return e
end
local function colorEdges(e, c, a) for i = 1, 4 do K.color(e[i], c, a) end end
K.frameEdges, K.colorEdges = frameEdges, colorEdges

-- ---------------------------------------------------------------- canvas
-- A canvas redraws a page: get(key, ctor) returns the widget made for `key` (making it the first time), and finish()
-- hides every widget the last draw didn't ask for. Widgets are stored on the frame under their key too.
local Canvas = {}
Canvas.__index = Canvas
function K.canvas(frame)
  return setmetatable({ frame = frame, w = {}, used = {} }, Canvas)
end
function Canvas:begin() self.used = {} end
function Canvas:finish() for k, w in pairs(self.w) do if not self.used[k] then w:Hide() end end end
function Canvas:get(key, ctor)
  local w, fresh = self.w[key], false
  if not w then
    w = ctor(self.frame)
    self.w[key] = w
    self.frame[key] = w
    if getmetatable(w) == Comp then
      for name, r in pairs(w) do if name:sub(1, 1) ~= "_" and type(r) == "table" and r.GetObjectType then self.frame[key .. "." .. name] = r end end
    end
    fresh = true
  end
  self.used[key] = true
  w:ClearAllPoints()
  w:Show()
  return w, fresh
end
function Canvas:has(key) return self.used[key] == true end
-- The bottom of the lowest used widget, in this canvas's units: the height a scroll child needs to show everything.
function Canvas:contentHeight()
  local top = self.frame.GetTop and self.frame:GetTop()
  if not top then return 0 end
  local lo = top
  for k in pairs(self.used) do
    local w = self.w[k]
    if w and (not w.IsShown or w:IsShown()) and w.GetBottom then
      local b = w:GetBottom()
      if b and b < lo then lo = b end
    end
  end
  return math.max(0, top - lo)
end

-- A wrapped string gets an explicit height (its measured lines), so every line shows whether or not the renderer grows
-- an unsized string to fit; an unwrapped one goes back to its natural height (0 = automatic).
function K.fitHeight(fs, wrapped)
  if not fs.SetHeight then return 0 end
  fs:SetHeight(0)
  if not wrapped then return 0 end
  local h = math.ceil(fs:GetStringHeight() or 0)
  fs:SetHeight(h)
  return h
end
-- Height of `text` wrapped at `w` in a mockup font (nonSpace: long tokens break anywhere, like an edit box).
local measurer
function K.textHeight(text, size, narrow, w, nonSpace)
  if not measurer then
    measurer = UIParent:CreateFontString(nil, "OVERLAY")
    measurer:Hide()
  end
  measurer:SetFontObject(K.font(size or 13, narrow))
  measurer:SetWidth(w)
  if measurer.SetWordWrap then measurer:SetWordWrap(true) end
  if measurer.SetNonSpaceWrap then measurer:SetNonSpaceWrap(nonSpace and true or false) end
  measurer:SetText(text or "")
  return math.ceil(measurer:GetStringHeight() or 0)
end

-- Text. o: size, narrow, color, w (width; wraps when o.wrap), justify, right (x is the right edge), mid (row height:
-- centred vertically in a row starting at y), layer.
function Canvas:text(key, str, x, y, o)
  o = o or {}
  local fs = self:get(key, function(f) return K.fs(f, 13, false, "ink", o.layer) end)
  K.styleText(fs, o.size or 13, o.narrow, o.color or "ink")
  fs:SetText(str or "")
  fs:SetWidth(o.w or 0)
  if fs.SetWordWrap then fs:SetWordWrap(o.wrap and true or false) end
  fs:SetJustifyH(o.justify or (o.right and "RIGHT" or "LEFT"))
  fs:SetJustifyV("TOP")
  if o.spacing and fs.SetSpacing then fs:SetSpacing(o.spacing) end
  K.fitHeight(fs, o.wrap and (o.w or 0) > 0)
  local f = self.frame
  if o.mid then
    fs:SetPoint(o.right and "RIGHT" or "LEFT", f, "TOPLEFT", x, -(y + o.mid / 2))
  elseif o.center then
    fs:SetPoint("TOP", f, "TOPLEFT", x, -y)
  else
    fs:SetPoint(o.right and "TOPRIGHT" or "TOPLEFT", f, "TOPLEFT", x, -y)
  end
  return fs
end
function Canvas:rect(key, x, y, w, h, c, a, layer, sub)
  local t = self:get(key, function(f) return K.tex(f, layer or "BACKGROUND", sub or 0) end)
  t:SetDrawLayer(layer or "BACKGROUND", sub or 0)
  K.color(t, c, a)
  at(t, self.frame, x, y, w, h)
  return t
end
function Canvas:hline(key, x, y, w, c) return self:rect(key, x, y, w, 1, c or "line", 1, "BACKGROUND", 2) end
function Canvas:vline(key, x, y, h, c) return self:rect(key, x, y, 1, h, c or "line", 1, "BACKGROUND", 2) end
-- A flat box: background and a 1 px border. o.layer: draw layer of the background (default BACKGROUND -8).
function Canvas:box(key, x, y, w, h, bg, border, o)
  o = o or {}
  local b = self:get(key, function(f)
    local e = edges(f, "BACKGROUND", -4)
    return comp({ bg = K.tex(f, "BACKGROUND", -8), t = e[1], b = e[2], l = e[3], r = e[4] })
  end)
  local sub = o.sub or -8
  b.bg:SetDrawLayer(o.layer or "BACKGROUND", sub)
  for _, k in ipairs({ "t", "b", "l", "r" }) do b[k]:SetDrawLayer(o.layer or "BACKGROUND", sub + 3) end
  if bg then K.color(b.bg, bg, o.bgAlpha) at(b.bg, self.frame, x, y, w, h) else b.bg:Hide() end
  if border then placeEdges({ b.t, b.b, b.l, b.r }, self.frame, x, y, w, h, border, o.borderAlpha)
  else b.t:Hide() b.b:Hide() b.l:Hide() b.r:Hide() end
  return b
end
-- An icon with the mockup's 1 px black frame. o: coord {l,r,t,b}, desat, vertex, mid (row height), noBorder.
function Canvas:icon(key, x, y, size, path, o)
  o = o or {}
  local ic = self:get(key, function(f) return comp({ frame = K.tex(f, "BORDER", 2), img = K.tex(f, "ARTWORK", 1) }) end)
  if o.mid then y = y + (o.mid - size) / 2 end
  if o.noBorder then ic.frame:Hide() else K.color(ic.frame, "black") at(ic.frame, self.frame, x, y, size, size) end
  ic.img:SetTexture(path or K.TEX.question)
  local c = o.coord or { .07, .93, .07, .93 }
  ic.img:SetTexCoord(c[1], c[2], c[3], c[4])
  if ic.img.SetDesaturated then ic.img:SetDesaturated(o.desat and true or false) end
  ic.img:SetVertexColor(col(o.vertex or "ffffff"))
  if o.noBorder then at(ic.img, self.frame, x, y, size, size) else at(ic.img, self.frame, x + 1, y + 1, size - 2, size - 2) end
  return ic
end
function Canvas:classIcon(key, x, y, size, class, o)
  o = o or {}
  local c = K.classCoords(class)
  if not c then return self:icon(key, x, y, size, K.TEX.question, o) end
  local p = { c[1] + .01, c[2] - .01, c[3] + .01, c[4] - .01 }
  return self:icon(key, x, y, size, K.TEX.classes, { coord = p, mid = o.mid })
end
function Canvas:roleIcon(key, x, y, size, role, o)
  o = o or {}
  if not K.ROLE_ICON[role or ""] then
    return self:text(key .. "-", "-", x + size / 2 - 2, y, { size = 12, color = "ink3", mid = o.mid })
  end
  return self:icon(key, x, y, size, K.ROLE_ICON[role], { mid = o.mid, noBorder = true, desat = o.desat, vertex = o.vertex })
end
-- A chip (addon.css .chip): 19 high, Narrow 11.5, tone colours, optional check. Returns the chip and its width.
-- o: check, right (x is the right edge), mid (row height), h.
function Canvas:chip(key, x, y, tone, text, o)
  o = o or {}
  local ch = self:get(key, function(f)
    local e = edges(f, "BORDER", 1)
    return comp({ bg = K.tex(f, "BORDER", 0), t = e[1], b = e[2], l = e[3], r = e[4], ic = K.tex(f, "OVERLAY", 1), label = K.fs(f, 11.5) })
  end)
  local tn = TONES[tone] or TONES.mute
  K.styleText(ch.label, o.size or 11.5, o.narrow, tn[1])
  ch.label:SetText(text or "")
  ch.label:SetWidth(0)
  local h = o.h or 19
  local pad = o.pad or 7
  local tw = math.ceil(ch.label:GetStringWidth())
  local w = tw + pad * 2 + (o.check and 15 or 0)
  if o.maxW and w > o.maxW then w = math.max(o.maxW, pad * 2 + (o.check and 15 or 0)) end
  if o.right then x = x - w end
  if o.mid then y = y + (o.mid - h) / 2 end
  K.color(ch.bg, tn[2], tn[3]) at(ch.bg, self.frame, x, y, w, h)
  placeEdges({ ch.t, ch.b, ch.l, ch.r }, self.frame, x, y, w, h, tn[4], tn[5])
  if tone == "red" then ch.t:Hide() ch.b:Hide() ch.l:Hide() ch.r:Hide() end
  if o.check then
    ch.ic:SetTexture(K.TEX.check)
    ch.ic:SetTexCoord(0, 1, 0, 1)
    ch.ic:SetVertexColor(col(tn[1]))
    at(ch.ic, self.frame, x + 5, y + (h - 12) / 2, 12, 12)
  else ch.ic:Hide() end
  ch.label:ClearAllPoints()
  local lx = x + pad + (o.check and 15 or 0)
  ch.label:SetPoint("LEFT", self.frame, "TOPLEFT", lx, -(y + h / 2))
  ch.label:SetWidth(math.max(0, w - (lx - x) - pad))
  ch.x, ch.y, ch.w, ch.h = x, y, w, h
  return ch, w
end
-- A sidebar badge (.tag): red or amber, 16 high.
function Canvas:tag(key, x, y, tone, text, o)
  o = o or {}
  local tg = self:get(key, function(f) return comp({ bg = K.tex(f, "BORDER", 0), label = K.fs(f, 11, true) }) end)
  K.styleText(tg.label, 11, true, tone == "red" and "white" or "warn")
  tg.label:SetText(text or "")
  tg.label:SetWidth(0)
  local w = math.max(18, math.ceil(tg.label:GetStringWidth()) + 10)
  if o.right then x = x - w end
  if o.mid then y = y + (o.mid - 16) / 2 end
  K.color(tg.bg, tone == "red" and "red" or "amberBg") at(tg.bg, self.frame, x, y, w, 16)
  tg.label:ClearAllPoints()
  tg.label:SetPoint("CENTER", self.frame, "TOPLEFT", x + w / 2, -(y + 8))
  return tg, w
end
local DOT = { ok = "ok", warn = "warn", bad = "bad", off = "ink3" }
function Canvas:dot(key, x, y, tone, o)
  o = o or {}
  if o.mid then y = y + (o.mid - 7) / 2 end
  if o.right then x = x - 7 end
  return self:rect(key, x, y, 7, 7, DOT[tone] or "ink3", 1, "BORDER", 3)
end
-- Section label (.sec): uppercase 10.5, ink3, optional right text. Returns the y below it.
function Canvas:sec(key, x, y, w, text, right, rightColor)
  self:text(key, (text or ""):upper(), x, y, { size = 10.5, color = "ink3" })
  if right then self:text(key .. "R", right, x + w, y, { size = 11.5, color = rightColor or "ink3", right = true }) end
  return y + 20
end
-- A banner (.ban). Returns the banner and its height. o: action (label), onAction, icon tone.
function Canvas:banner(key, x, y, w, tone, bold, text, o)
  o = o or {}
  local bn = self:get(key, function(f)
    local e = edges(f, "BACKGROUND", -3)
    return comp({ bg = K.tex(f, "BACKGROUND", -6), t = e[1], b = e[2], l = e[3], r = e[4], ic = K.tex(f, "ARTWORK", 2), label = K.fs(f, 12.5, false, "ink2") })
  end)
  local bt = BANNERS[tone] or BANNERS.info
  local actionW = 0
  if o.action then
    local b = self:button(key .. "Act", 0, 0, o.action, { variant = "link", onClick = o.onAction })
    actionW = b:GetWidth() + 8
  end
  local body = (bold and (K.paint("ink", bold) .. (text and text ~= "" and " " or "")) or "") .. (text or "")
  K.styleText(bn.label, 12.5, false, "ink2")
  bn.label:SetText(body)
  bn.label:SetWidth(w - 47 - actionW)
  if bn.label.SetWordWrap then bn.label:SetWordWrap(true) end
  if bn.label.SetSpacing then bn.label:SetSpacing(3) end
  bn.label:SetJustifyH("LEFT")
  local th = K.fitHeight(bn.label, true)
  local h = math.max(th, 15) + 18 + (o.extra or 0)
  K.color(bn.bg, bt[1], bt[2]) at(bn.bg, self.frame, x, y, w, h)
  placeEdges({ bn.t, bn.b, bn.l, bn.r }, self.frame, x, y, w, h, bt[3], bt[4])
  local icon = tone == "ok" and K.TEX.check or (tone == "info" and K.TEX.info or K.TEX.alert)
  bn.ic:SetTexture(icon)
  bn.ic:SetTexCoord(0, 1, 0, 1)
  bn.ic:SetVertexColor(col(BANNER_ICON[tone] or "gold2"))
  at(bn.ic, self.frame, x + 12, y + 10, 15, 15)
  bn.label:ClearAllPoints()
  bn.label:SetPoint("TOPLEFT", self.frame, "TOPLEFT", x + 37, -(y + 9))
  if o.action then
    local b = self.w[key .. "Act"]
    b:ClearAllPoints()
    b:SetPoint("TOPRIGHT", self.frame, "TOPLEFT", x + w - 12, -(y + 7))
  end
  bn.h = h
  return bn, h
end

-- ---------------------------------------------------------------- buttons
-- Variants (addon.css .btn): default (white on dark, light edge), pri (crimson), ghost, danger, link (gold text only),
-- plain (text only). Every enabled boxed button reads as clickable: ghost has the default look (white text, light edge;
-- it used to be grey on a dark edge and looked disabled), danger a red edge. A disabled button of any variant takes the
-- dim style (dim, or dimText for the text-only variants), so only a disabled button looks dim.
local VARIANT = {
  default = { "btn", 1, "btnEdge", 1, "white" }, pri = { "pri", 1, "priEdge", 1, "white" }, ghost = { "btn", 1, "btnEdge", 1, "white" },
  gold = { "btn", 1, "edge", 1, "gold" },
  cancel = { nil, 0, "line", 1, "ink2" },
  danger = { nil, 0, "dangerEdge", 1, "bad" }, link = { nil, 0, nil, 0, "gold" }, plain = { nil, 0, nil, 0, "ink2" },
  on = { "sel", 1, "edge2", 1, "gold" }, dim = { "muteBg", 1, "line", 1, "ink3" }, dimText = { nil, 0, nil, 0, "ink3" },
}
K.VARIANT = VARIANT
function K.newButton(parent)
  local b = CreateFrame("Button", nil, parent)
  b.bg = K.tex(b, "BACKGROUND")
  b.bg:SetAllPoints(b)
  b.edges = frameEdges(b, "BORDER")
  b.hl = K.tex(b, "HIGHLIGHT")
  b.hl:SetAllPoints(b)
  K.color(b.hl, "white", .06)
  b.label = K.fs(b, 12.5, false, "gold")
  b.label:SetPoint("CENTER", b, "CENTER", 0, 0)
  b:RegisterForClicks("LeftButtonUp")
  return b
end
-- Styles a button and returns its width. o: variant, sm, w, h, size (font), disabled, narrow, role (a role icon before
-- the text, the icon and the text centred together).
local ROLE_ICON_SIZE, ROLE_ICON_GAP = 14, 6
function K.styleButton(b, text, o)
  o = o or {}
  b.styleOpts = o
  local v = VARIANT[o.variant or "default"] or VARIANT.default
  b.variant = o.variant or "default"
  local textOnly = o.variant == "link" or o.variant == "plain"
  if o.disabled then v = textOnly and VARIANT.dimText or VARIANT.dim end
  b.dim = o.disabled and true or false
  local size = o.size or (o.sm and 12 or 12.5)
  K.styleText(b.label, size, o.narrow, v[5])
  b.label:SetText(text or "")
  b.label:SetWidth(0)
  local pad = (o.variant == "link" or o.variant == "plain") and 0 or (o.sm and 9 or 13)
  local icon = o.icon or (o.role and K.ROLE_ICON[o.role])
  local iconSize = o.iconSize or ROLE_ICON_SIZE
  local iconGap = o.iconGap or ROLE_ICON_GAP
  local iw = icon and (iconSize + iconGap) or 0
  local tw = math.ceil(b.label:GetStringWidth())
  local w = o.w or math.max(o.minW or 0, tw + iw + pad * 2)
  local h = o.h or (o.sm and 22 or 26)
  if o.variant == "link" or o.variant == "plain" then h = o.h or 18 end
  b:SetSize(w, h)
  if icon then
    b.ic = b.ic or K.tex(b, "ARTWORK")
    b.ic:SetTexture(icon)
    local tc = o.iconCoord or (o.icon and { 0, 1, 0, 1 } or { .07, .93, .07, .93 })
    b.ic:SetTexCoord(tc[1], tc[2], tc[3], tc[4])
    b.ic:SetSize(iconSize, iconSize)
    if b.ic.SetDesaturated then b.ic:SetDesaturated(o.disabled and true or false) end
    b.ic:SetVertexColor(col(o.iconTint or (o.disabled and "ink3" or "white")))
    local start = math.floor((w - tw - iw) / 2)
    b.ic:ClearAllPoints() b.ic:SetPoint("LEFT", b, "LEFT", start, 0) b.ic:Show()
    b.label:ClearAllPoints() b.label:SetPoint("LEFT", b, "LEFT", start + iw, 0)
  elseif b.ic then
    b.ic:Hide()
    b.label:ClearAllPoints() b.label:SetPoint("CENTER", b, "CENTER", 0, 0)
  end
  if v[1] then K.color(b.bg, v[1], v[2]) b.bg:Show() else b.bg:Hide() end
  if v[3] then colorEdges(b.edges, v[3], v[4]) for i = 1, 4 do b.edges[i]:Show() end else for i = 1, 4 do b.edges[i]:Hide() end end
  if textOnly or o.disabled then b.hl:Hide() else b.hl:Show() end
  local enabled = not o.disabled
  b:SetEnabled(enabled)
  b:SetAlpha(enabled and 1 or .7)
  return w, h
end
-- Turns a styled button on or off in place (a reason typed in a box): its colours follow, not just its alpha. Keeps the
-- width and anchors it was drawn with.
function K.setButtonEnabled(b, on)
  if not b then return end
  local o = {}
  for k, v in pairs(b.styleOpts or {}) do o[k] = v end
  o.disabled = not on
  o.w = o.w or b:GetWidth()
  K.styleButton(b, b.label:GetText(), o)
end
-- The close X of the window and of every dialog: two crossed bars of the same texture, rotated +-45 degrees about the
-- button's centre, so the X is exactly centred in its box whatever the font does. (A lowercase x glyph sits low in its
-- line, so a label never centred.) Without Texture:SetRotation the label's "x" is the fallback.
local CLOSE_BAR_LEN, CLOSE_BAR_THICK = 13, 2
function K.closeX(b)
  b.isClose = true
  if not (b.CreateTexture and b.hl and b.hl.SetRotation) then
    K.styleText(b.label, 14, false, "white")
    return b
  end
  b.label:Hide()
  if not b.xBars then
    b.xBars = {}
    for i = 1, 2 do
      local bar = K.tex(b, "ARTWORK", 3)
      K.color(bar, "white", 1)
      bar:SetSize(CLOSE_BAR_LEN, CLOSE_BAR_THICK)
      bar:SetPoint("CENTER", b, "CENTER", 0, 0)
      bar:SetRotation(i == 1 and math.pi / 4 or -math.pi / 4)
      b.xBars[i] = bar
    end
  end
  for _, bar in ipairs(b.xBars) do K.color(bar, b.dim and "ink3" or "white", 1) bar:Show() end
  return b
end
-- o: variant, sm, w, h, onClick, disabled, right, mid, tip = function(tooltip) end.
function Canvas:button(key, x, y, text, o)
  o = o or {}
  local b = self:get(key, K.newButton)
  local w, h = K.styleButton(b, text, o)
  if o.right then x = x - w end
  if o.mid then y = y + (o.mid - h) / 2 end
  b:SetPoint("TOPLEFT", self.frame, "TOPLEFT", x, -y)
  b:SetScript("OnClick", o.onClick)
  K.tip(b, o.tip)
  if o.close then K.closeX(b) end
  b.x, b.y = x, y
  return b, w
end
-- An invisible clickable area (rows, links, tooltips). noHl: no hover tint (a dialog's click-catching veil).
function Canvas:hit(key, x, y, w, h, onClick, tip, noHl)
  local b = self:get(key, function(f)
    local h2 = CreateFrame("Button", nil, f)
    h2.hl = K.tex(h2, "HIGHLIGHT") h2.hl:SetAllPoints(h2) K.color(h2.hl, "white", .03)
    return h2
  end)
  if noHl then b.hl:Hide() else b.hl:Show() end
  at(b, self.frame, x, y, w, h)
  b:SetScript("OnClick", onClick)
  b:EnableMouse(onClick ~= nil or tip ~= nil)
  K.tip(b, tip)
  return b
end

-- A tooltip line in a theme colour. (Passing K.col(...) inside an argument list keeps only its first value, which turned
-- the line red and stopped it wrapping, so a long line overlapped itself.)
function K.tipLine(tt, text, color, wrap)
  local r, g, b = K.col(color or "ink2")
  tt:AddLine(text, r, g, b, wrap and true or false)
end

local function tipUnusable(v)
  return ns.unusable and ns.unusable(v) or false
end
local function tipStr(v)
  if v == nil or tipUnusable(v) or type(v) ~= "string" or v == "" then return nil end
  return v
end
local function tipNum(v)
  if v == nil or tipUnusable(v) then return nil end
  local n = tonumber(v)
  if n == nil or n ~= n then return nil end
  return n
end
local function tipInt(v)
  local n = tipNum(v)
  if n and n > 0 and math.floor(n) == n then return n end
end
local function tipClear(tt)
  if type(tt.ClearLines) == "function" then pcall(tt.ClearLines, tt) end
end
local function tipFilled(tt, ok)
  if not ok then return false end
  if type(tt.NumLines) == "function" then
    local okN, n = pcall(tt.NumLines, tt)
    if not okN then return false end
    return (tipNum(n) or 0) > 0
  end
  return true
end

-- GameTooltip on hover. fn(tooltip) fills it. The tooltip takes the owner's scale (the window's), so its text matches the
-- window at any window scale; its own scale comes back when it hides, for whoever uses it next.
local tipScaled
local function tipRestore()
  if tipScaled and GameTooltip then
    local s = tipScaled
    tipScaled = nil
    GameTooltip:SetScale(s)
  end
end
K.tipRestore = tipRestore

local function isDescendant(frame, ancestor)
  local cur = frame
  while cur do
    if cur == ancestor then return true end
    cur = cur.GetParent and cur:GetParent() or nil
  end
  return false
end
-- Hides GameTooltip only when it is owned by `container` or one of its descendants, restoring scale.
function K.hideTipFor(container)
  if not (GameTooltip and container) then return end
  if GameTooltip.GetOwner then
    local ok, owner = pcall(GameTooltip.GetOwner, GameTooltip)
    if not ok or not owner or not isDescendant(owner, container) then return end
  end
  pcall(GameTooltip.Hide, GameTooltip)
  tipRestore()
end

-- Picks ANCHOR_RIGHT by default, flipping to ANCHOR_LEFT when near the right edge of the screen so tooltips on
-- side panels and popups docked beside LootFrame/TradeFrame stay on screen.
local TIP_EST_W = 320
function K.tipAnchor(frame)
  if not (frame and UIParent) then return "ANCHOR_RIGHT" end
  local okR, right = pcall(function() return frame.GetRight and frame:GetRight() end)
  local okL, left = pcall(function() return frame.GetLeft and frame:GetLeft() end)
  local okFS, fScale = pcall(function() return frame.GetEffectiveScale and frame:GetEffectiveScale() end)
  local okUS, uiScale = pcall(function() return UIParent.GetEffectiveScale and UIParent:GetEffectiveScale() end)
  local okUR, uiRight = pcall(function()
    return (UIParent.GetRight and UIParent:GetRight()) or (GetScreenWidth and GetScreenWidth())
  end)
  right = okR and tipNum(right) or nil
  left = okL and tipNum(left) or nil
  fScale = okFS and tipNum(fScale) or nil
  uiScale = okUS and tipNum(uiScale) or nil
  uiRight = okUR and tipNum(uiRight) or nil
  if not (right and left and fScale and fScale > 0 and uiScale and uiScale > 0 and uiRight and uiRight > 0) then
    return "ANCHOR_RIGHT"
  end
  local screenRight = uiRight * uiScale
  local spaceRight = screenRight - (right * fScale)
  local spaceLeft = left * fScale
  if spaceRight < (TIP_EST_W * fScale) and spaceLeft > spaceRight then
    return "ANCHOR_LEFT"
  end
  return "ANCHOR_RIGHT"
end

function K.tip(frame, fn, key)
  local prevKey = frame._tipKey
  frame._tipKey = fn and key or nil
  if GameTooltip and GameTooltip.IsOwned then
    local okOwn, owned = pcall(GameTooltip.IsOwned, GameTooltip, frame)
    if okOwn and owned and (not fn or (prevKey ~= nil and key ~= prevKey)) then
      pcall(GameTooltip.Hide, GameTooltip)
      tipRestore()
    end
  end
  if not fn then
    frame:SetScript("OnEnter", nil)
    frame:SetScript("OnLeave", nil)
    return
  end
  if not frame._tipHideHooked then
    frame._tipHideHooked = true
    local onHide = function(self) K.hideTipFor(self) end
    if frame.HookScript then frame:HookScript("OnHide", onHide) else frame:SetScript("OnHide", onHide) end
  end
  frame:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    if not K.tipHooked and GameTooltip.HookScript then
      K.tipHooked = true
      GameTooltip:HookScript("OnHide", tipRestore)
    end
    GameTooltip:SetOwner(self, K.tipAnchor(self)) -- may hide it (and restore an earlier scale) first
    tipRestore()
    local ui = UIParent and UIParent.GetEffectiveScale and UIParent:GetEffectiveScale()
    local fs = self.GetEffectiveScale and self:GetEffectiveScale()
    local s = (ui and ui > 0 and fs and fs > 0) and (fs / ui) or 1
    tipScaled = GameTooltip:GetScale()
    GameTooltip:SetScale(s)
    local res = fn(GameTooltip)
    if res == false then
      GameTooltip:Hide()
      tipRestore()
    else
      GameTooltip:Show()
    end
  end)
  frame:SetScript("OnLeave", function(self) K.hideTipFor(self) end)
end

-- Fills a GameTooltip with an item from the best available source, guarding missing APIs and secret values:
--   1. Corpse loot slot (SetLootItem / SetLootSlot) when the corpse loot window is open and the slot still holds this item
--   2. Bag slot (SetBagItem) when known or resolved for an in-bag item
--   3. Full stored item link (SetHyperlink, preserving enchants/suffixes)
--   4. Numeric item ID (SetItemByID, else SetHyperlink("item:" .. id))
--   5. Item name as plain text so a tooltip still appears
function K.fillItemTooltip(tt, info)
  if not (tt and type(info) == "table") then return false, nil end
  local rowKey = tipStr(info.k)
  local link = tipStr(info.link)
  if link and not link:find("item:%d+") then link = nil end
  local itemId = tipInt(info.item or info.itemId)
  if not itemId and link then itemId = tipInt(link:match("item:(%d+)")) end

  -- 1. Corpse loot slot (only while that corpse's loot window is open and the slot still holds this item)
  local slot = tipInt(info.slot)
  if not slot and rowKey then
    slot = tipInt(api("loot", "slotForRow", rowKey))
  end
  if slot then
    local slotOk = true
    if ns.loot and type(ns.loot.isLootOpen) == "function" then
      local okOpen, isOpen = pcall(ns.loot.isLootOpen)
      if not okOpen or isOpen ~= true then slotOk = false end
    end
    local rowMatched = false
    if slotOk and rowKey and ns.loot and type(ns.loot.slotRow) == "function" then
      local okRow, sr = pcall(ns.loot.slotRow, slot)
      if okRow and sr == rowKey then rowMatched = true else slotOk = false end
    end
    if slotOk and type(GetNumLootItems) == "function" then
      local okN, n = pcall(GetNumLootItems)
      local count = okN and tipNum(n) or nil
      if not count or slot > count then slotOk = false end
    end
    if slotOk and type(GetLootSlotLink) == "function" then
      local okL, rawSlotLink = pcall(GetLootSlotLink, slot)
      if not okL or rawSlotLink == nil then
        slotOk = false
      else
        local sLink = tipStr(rawSlotLink)
        if sLink then
          local sId = tipInt(sLink:match("item:(%d+)"))
          if itemId and sId and sId ~= itemId then
            slotOk = false
          elseif not link and sLink:find("item:%d+") then
            link = sLink
            if not itemId then itemId = sId end
          end
        elseif not rowMatched then
          -- Secret slot link without row verification: check the slot isn't empty before calling SetLootItem.
          if type(GetLootSlotInfo) == "function" then
            local okI, ic, nm = pcall(GetLootSlotInfo, slot)
            if not okI or (ic == nil and nm == nil) then slotOk = false end
          else
            slotOk = false
          end
        end
      end
    end
    if slotOk then
      if type(tt.SetLootItem) == "function" then
        tipClear(tt)
        if tipFilled(tt, (pcall(tt.SetLootItem, tt, slot))) then return true, "loot" end
      end
      if type(tt.SetLootSlot) == "function" then
        tipClear(tt)
        if tipFilled(tt, (pcall(tt.SetLootSlot, tt, slot))) then return true, "loot" end
      end
    end
  end

  -- 2. Bag slot (explicit or resolved for items held in bags)
  local bag, bagSlot = tipNum(info.bag), tipInt(info.bagSlot)
  if bag == nil or bagSlot == nil then
    local checkBag = info.inBag == true or (rowKey ~= nil and api("loot", "bagEntryForRow", rowKey) ~= nil)
    if checkBag and ns.loot and type(ns.loot.findBagSlotForItem) == "function" then
      local okB, b, bs = pcall(ns.loot.findBagSlotForItem, link, itemId, nil, true)
      if okB then bag, bagSlot = tipNum(b), tipInt(bs) end
    end
  end
  if bag ~= nil and bag >= 0 and math.floor(bag) == bag and bagSlot ~= nil and type(tt.SetBagItem) == "function" then
    tipClear(tt)
    if tipFilled(tt, (pcall(tt.SetBagItem, tt, bag, bagSlot))) then return true, "bag" end
  end

  -- 3. Full stored item link (preserves enchants / random suffixes)
  if link and type(tt.SetHyperlink) == "function" then
    tipClear(tt)
    if tipFilled(tt, (pcall(tt.SetHyperlink, tt, link))) then return true, "link" end
  end

  -- 4. Numeric item ID (SetItemByID, else SetHyperlink("item:" .. id))
  if itemId then
    if type(tt.SetItemByID) == "function" then
      tipClear(tt)
      if tipFilled(tt, (pcall(tt.SetItemByID, tt, itemId))) then return true, "id" end
    end
    if type(tt.SetHyperlink) == "function" then
      tipClear(tt)
      if tipFilled(tt, (pcall(tt.SetHyperlink, tt, "item:" .. tostring(itemId)))) then return true, "id-link" end
    end
  end

  -- 5. Fallback: item name as text so a tooltip still appears
  tipClear(tt)
  local label = tipStr(info.name or info.itemName or info.iname) or (itemId and ("Item " .. tostring(itemId)) or nil)
  if label then
    local q = tipNum(info.quality)
    local r, g, b = 1, 1, 1
    if q ~= nil then r, g, b = K.col(K.qualityHex(q)) end
    if type(tt.SetText) == "function" then
      if (pcall(tt.SetText, tt, label, r, g, b)) then return true, "name" end
    elseif type(tt.AddLine) == "function" then
      if (pcall(tt.AddLine, tt, label, r, g, b)) then return true, "name" end
    end
  end
  return false, nil
end

local function itemTipKey(info)
  if type(info) ~= "table" then return nil end
  return table.concat({
    tostring(tipInt(info.slot) or ""),
    tipStr(info.k) or "",
    tostring(tipNum(info.bag) or ""),
    tostring(tipInt(info.bagSlot) or ""),
    info.inBag and "1" or "",
    tipStr(info.link) or "",
    tostring(tipInt(info.item or info.itemId) or ""),
    tipStr(info.name or info.itemName or info.iname) or "",
  }, "\0")
end

-- Attaches a hover item tooltip to an existing frame/button without replacing its click handler.
function K.itemTip(frame, info)
  if type(info) ~= "table" then K.tip(frame, nil) return end
  local copy = {
    slot = info.slot, k = info.k, bag = info.bag, bagSlot = info.bagSlot, inBag = info.inBag,
    link = info.link, item = info.item or info.itemId,
    name = info.name or info.itemName or info.iname, quality = info.quality,
  }
  K.tip(frame, function(tt)
    return K.fillItemTooltip(tt, copy)
  end, itemTipKey(copy))
end

-- Invisible mouse-enabled hover overlay covering an item icon + name. Forwards drags when the canvas frame is
-- movable (e.g. BagLootFrame, RollPrompt) so hovering an item never blocks dragging the popup, and never takes focus.
function Canvas:itemHit(key, x, y, w, h, info, onClick)
  local b = self:hit(key, x, y, w, h, onClick, nil, onClick == nil)
  if type(info) == "table" then
    K.itemTip(b, info)
    b:EnableMouse(true)
  else
    K.tip(b, nil)
    b:EnableMouse(onClick ~= nil)
  end
  local parent = self.frame
  if parent and parent.IsMovable and parent:IsMovable() and parent.GetScript and parent:GetScript("OnDragStart") then
    if b.RegisterForDrag then b:RegisterForDrag("LeftButton") end
    b:SetScript("OnDragStart", function(selfBtn, ...)
      K.hideTipFor(selfBtn)
      local fn = parent:GetScript("OnDragStart")
      if fn then fn(parent, ...) end
    end)
    b:SetScript("OnDragStop", function(_, ...)
      local fn = parent:GetScript("OnDragStop")
      if fn then fn(parent, ...) end
    end)
  else
    b:SetScript("OnDragStart", nil)
    b:SetScript("OnDragStop", nil)
  end
  return b
end

-- ---------------------------------------------------------------- inputs
function K.newEdit(parent)
  local eb = CreateFrame("EditBox", nil, parent)
  eb:SetAutoFocus(false)
  eb.bg = K.tex(eb, "BACKGROUND") eb.bg:SetAllPoints(eb) K.color(eb.bg, "input")
  eb.edges = frameEdges(eb, "BORDER")
  colorEdges(eb.edges, "inputEdge")
  eb.ph = K.fs(eb, 13, false, "ink3", "ARTWORK")
  eb.ph:SetPoint("LEFT", eb, "LEFT", 9, 0)
  eb:SetTextInsets(9, 9, 0, 0)
  eb:SetFontObject(K.font(13))
  eb:SetTextColor(col("ink"))
  eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  eb:SetScript("OnEditFocusGained", function(self) self.focused = true K.editBorder(self) end)
  eb:SetScript("OnEditFocusLost", function(self) self.focused = false K.editBorder(self) end)
  eb:SetScript("OnTextChanged", function(self, user)
    self.ph:SetShown((self:GetText() or "") == "")
    if self.box and self.box.scroll then
      local sf = self.box.scroll
      if sf.UpdateScrollChildRect then sf:UpdateScrollChildRect() end
      local range = sf:GetVerticalScrollRange() or 0
      if (sf:GetVerticalScroll() or 0) > range then sf:SetVerticalScroll(range) end
    end
    if self.onChange then self.onChange(self:GetText() or "", user) end
  end)
  return eb
end
function K.editBorder(eb)
  local e = eb.boxEdges or eb.edges
  if eb.noBorder then
    for i = 1, 4 do e[i]:Hide() end
    return
  end
  for i = 1, 4 do e[i]:Show() end
  if eb.err then colorEdges(e, "bad") elseif eb.focused or eb.keepFocusLook then colorEdges(e, "gold2")
  else colorEdges(e, "inputEdge") end
end
-- o: size, narrow, maxLetters, placeholder, onChange(text, user), onEnter, err, multi, focusLook, noBorder.
function Canvas:edit(key, x, y, w, h, o)
  o = o or {}
  local eb, fresh
  if o.multi then
    -- Real WoW multi-line EditBoxes ignore SetHeight and shrink/grow to their text lines; wrap in a fixed-height
    -- bordered container + ScrollFrame so all four borders stay crisp and long text scrolls without overflowing.
    local wrap = self:get(key .. "Box", function(f)
      local b = CreateFrame("Frame", nil, f)
      b:EnableMouse(true)
      b.bg = K.tex(b, "BACKGROUND") b.bg:SetAllPoints(b) K.color(b.bg, "input")
      b.edges = frameEdges(b, "BORDER")
      colorEdges(b.edges, "inputEdge")
      local sf = CreateFrame("ScrollFrame", nil, b)
      sf:SetPoint("TOPLEFT", b, "TOPLEFT", 1, -1)
      sf:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", -1, 1)
      sf:EnableMouse(true)
      sf:EnableMouseWheel(true)
      b.scroll = sf
      return b
    end)
    at(wrap, self.frame, x, y, w, h)
    eb, fresh = self:get(key, function() return K.newEdit(wrap.scroll) end)
    if eb:GetParent() ~= wrap.scroll then eb:SetParent(wrap.scroll) end
    wrap.scroll:SetScrollChild(eb)
    eb.bg:Hide()
    for i = 1, 4 do eb.edges[i]:Hide() end
    eb.box = wrap
    eb.boxEdges = wrap.edges
    eb:SetWidth(math.max(1, w - 2))
    eb:SetHeight(math.max(1, h - 2))
    if eb.SetMultiLine then eb:SetMultiLine(true) end
    eb:SetTextInsets(10, 10, 8, 8)
    eb.ph:ClearAllPoints()
    eb.ph:SetPoint("TOPLEFT", eb, "TOPLEFT", 10, -8)
    eb.ph:SetWidth(math.max(1, w - 22))
    eb.ph:SetJustifyV("TOP")
    local focusEdit = function() if eb.SetFocus then eb:SetFocus() end end
    wrap:SetScript("OnMouseDown", focusEdit)
    wrap.scroll:SetScript("OnMouseDown", focusEdit)
    wrap.scroll:SetScript("OnMouseWheel", function(sf, d)
      local range = sf:GetVerticalScrollRange() or 0
      if range <= 0 then return end
      local cur = sf:GetVerticalScroll() or 0
      local nxt = math.max(0, math.min(range, cur - d * 18))
      if nxt ~= cur then sf:SetVerticalScroll(nxt) end
    end)
    eb:SetScript("OnCursorChanged", function(_, _, cy, _, ch)
      local sf = wrap.scroll
      if not sf or not cy or not ch then return end
      if sf.UpdateScrollChildRect then sf:UpdateScrollChildRect() end
      local viewH = sf:GetHeight() or 0
      if viewH <= 0 then return end
      local range = sf:GetVerticalScrollRange() or 0
      local cur = sf:GetVerticalScroll() or 0
      local top = math.max(0, -cy)
      local bot = top + ch
      if top < cur then
        sf:SetVerticalScroll(math.max(0, math.min(range, top)))
      elseif bot > cur + viewH then
        sf:SetVerticalScroll(math.max(0, math.min(range, bot - viewH)))
      end
    end)
  else
    eb, fresh = self:get(key, K.newEdit)
    at(eb, self.frame, x, y, w, h)
    eb.box, eb.boxEdges = nil, nil
    eb.bg:Show()
  end
  eb:SetFontObject(K.font(o.size or 13, o.narrow))
  eb:SetTextColor(col(o.color or "ink"))
  if o.maxLetters then eb:SetMaxLetters(o.maxLetters) end
  K.styleText(eb.ph, o.size or 13, o.narrow, "ink3")
  eb.ph:SetText(o.placeholder or "")
  eb.ph:SetShown((eb:GetText() or "") == "")
  eb.onChange = o.onChange
  eb:SetScript("OnEnterPressed", o.onEnter or function(self) self:ClearFocus() end)
  eb.err = o.err
  eb.keepFocusLook = o.focusLook
  eb.noBorder = o.noBorder and true or false
  K.editBorder(eb)
  return eb, fresh
end

-- Dropdown button (.inp with a caret). Content: icon (class), text, extra (grey).
function K.newDropdown(parent)
  local d = CreateFrame("Button", nil, parent)
  d.bg = K.tex(d, "BACKGROUND") d.bg:SetAllPoints(d) K.color(d.bg, "input")
  d.edges = frameEdges(d, "BORDER")
  colorEdges(d.edges, "inputEdge")
  d.ic = K.tex(d, "ARTWORK")
  d.label = K.fs(d, 13, false, "ink")
  d.extra = K.fs(d, 12, false, "ink3")
  d.caret = K.tex(d, "ARTWORK")
  d.caret:SetTexture(K.TEX.caret)
  d.caret:SetSize(16, 16)
  d.caret:SetPoint("RIGHT", d, "RIGHT", -6, 0)
  d.hl = K.tex(d, "HIGHLIGHT") d.hl:SetAllPoints(d) K.color(d.hl, "white", .04)
  return d
end
-- o: icon (path), class, role, text, color, extra, onClick, focus, disabled, size.
function Canvas:dropdown(key, x, y, w, h, o)
  o = o or {}
  local d = self:get(key, K.newDropdown)
  at(d, self.frame, x, y, w, h)
  colorEdges(d.edges, o.focus and "gold2" or "inputEdge")
  local tx = 9
  d.ic:ClearAllPoints()
  if o.class and K.classCoords(o.class) then
    local c = K.classCoords(o.class)
    d.ic:SetTexture(K.TEX.classes) d.ic:SetTexCoord(c[1] + .01, c[2] - .01, c[3] + .01, c[4] - .01) d.ic:SetSize(16, 16)
    d.ic:SetPoint("LEFT", d, "LEFT", 9, 0) d.ic:Show() tx = 32
  elseif o.role and K.ROLE_ICON[o.role] then
    d.ic:SetTexture(K.ROLE_ICON[o.role]) d.ic:SetTexCoord(.07, .93, .07, .93) d.ic:SetSize(14, 14)
    d.ic:SetPoint("LEFT", d, "LEFT", 9, 0) d.ic:Show() tx = 30
  elseif o.icon then
    d.ic:SetTexture(o.icon) d.ic:SetTexCoord(.07, .93, .07, .93) d.ic:SetSize(16, 16)
    d.ic:SetPoint("LEFT", d, "LEFT", 9, 0) d.ic:Show() tx = 32
  else d.ic:Hide() end
  K.styleText(d.label, o.size or 13, false, o.color or "ink")
  d.label:SetText(o.text or "")
  d.label:ClearAllPoints()
  d.label:SetPoint("LEFT", d, "LEFT", tx, 0)
  K.styleText(d.extra, 12, false, "ink3")
  d.extra:SetText(o.extra or "")
  d.extra:ClearAllPoints()
  d.extra:SetPoint("LEFT", d.label, "RIGHT", 8, 0)
  d:SetScript("OnClick", o.onClick)
  d:SetEnabled(not o.disabled)
  d:SetAlpha(o.disabled and .45 or 1)
  return d
end

-- Segmented control (.seg). items = { { label, n, value } }. o: fill (equal widths over w), onPick(value), h.
function Canvas:seg(key, x, y, items, current, o)
  o = o or {}
  local h = o.h or 24
  local widths, total = {}, 0
  local probe = self:get(key .. "Probe", function(f) return K.fs(f, 12) end)
  probe:Hide()
  for i, it in ipairs(items) do
    probe:SetText(it[1] .. (it[2] and ("  " .. it[2]) or ""))
    widths[i] = o.fill and math.floor(o.w / #items) or (math.ceil(probe:GetStringWidth()) + 20)
    total = total + widths[i]
  end
  if o.fill then widths[#items] = o.w - (total - widths[#items]) total = o.w end
  if o.right then x = x - total end
  self:box(key .. "Box", x, y, total, h, nil, "edge2", { layer = "BORDER", sub = 0 })
  local cx = x
  for i, it in ipairs(items) do
    local on = it[3] == current
    local b = self:get(key .. i, K.newButton)
    K.styleButton(b, it[1], { variant = on and "on" or "plain", w = widths[i], h = h, size = 12 })
    if not on then b.label:SetTextColor(col("ink2")) end
    for e = 1, 4 do b.edges[e]:Hide() end
    b.hl:Show()
    b:SetPoint("TOPLEFT", self.frame, "TOPLEFT", cx, -y)
    -- The count is a font string of the button itself, in the label's font and size, both anchored LEFT at the button's
    -- middle: one centre line (a different font made the "0" sit low), and it draws above the button's own background
    -- (as a font string of the canvas it hid behind the selected segment).
    if not b.cnt then b.cnt = K.fs(b, 12, false, "ink3") b.cnt:SetDrawLayer("OVERLAY") end
    if it[2] then
      b.cnt:SetText(tostring(it[2]))
      b.cnt:SetTextColor(col("ink3"))
      b.cnt:Show()
      b.label:ClearAllPoints()
      local lw = b.label:GetStringWidth()
      local nw = b.cnt:GetStringWidth()
      local start = (widths[i] - lw - 5 - nw) / 2
      b.label:SetPoint("LEFT", b, "LEFT", start, 0)
      b.cnt:ClearAllPoints()
      b.cnt:SetPoint("LEFT", b, "LEFT", start + lw + 5, 0)
    else
      b.cnt:Hide()
    end
    local v = it[3]
    b:SetScript("OnClick", function() if o.onPick then o.onPick(v) end end)
    if i > 1 then self:vline(key .. i .. "s", cx, y, h, "edge2") end
    cx = cx + widths[i]
  end
  return total
end

-- Toggle (.tgl) 30x16.
function Canvas:toggle(key, x, y, on, onClick, o)
  o = o or {}
  local t = self:get(key, function(f)
    local b = CreateFrame("Button", nil, f)
    b:SetSize(30, 16)
    b.bg = K.tex(b, "BACKGROUND") b.bg:SetAllPoints(b)
    b.edges = frameEdges(b, "BORDER")
    b.knob = K.tex(b, "ARTWORK") b.knob:SetSize(10, 10)
    return b
  end)
  if o.right then x = x - 30 end
  if o.mid then y = y + (o.mid - 16) / 2 end
  t:SetPoint("TOPLEFT", self.frame, "TOPLEFT", x, -y)
  K.color(t.bg, on and "red" or "2b2420")
  colorEdges(t.edges, on and "e04050" or "inputEdge")
  K.color(t.knob, on and "white" or "ink3")
  t.knob:ClearAllPoints()
  t.knob:SetPoint("LEFT", t, "LEFT", on and 17 or 3, 0)
  t.on = on and true or false
  t:SetScript("OnClick", onClick)
  return t
end
-- Checkbox (.cb) with a label.
function Canvas:check(key, x, y, text, on, onClick, o)
  o = o or {}
  local c = self:get(key, function(f)
    local b = CreateFrame("CheckButton", nil, f)
    b.box = K.tex(b, "BACKGROUND") b.box:SetSize(14, 14) b.box:SetPoint("LEFT", b, "LEFT", 0, 0) K.color(b.box, "input")
    b.edges = edges(b, "BORDER")
    b.mark = K.tex(b, "ARTWORK") b.mark:SetTexture(K.TEX.check) b.mark:SetSize(14, 14) b.mark:SetPoint("CENTER", b.box, "CENTER", 0, 0)
    b.label = K.fs(b, 12, false, "ink2") b.label:SetPoint("LEFT", b, "LEFT", 21, 0)
    return b
  end)
  for i, e in ipairs(c.edges) do
    e:ClearAllPoints()
    if i == 1 then e:SetPoint("TOPLEFT", c.box) e:SetPoint("TOPRIGHT", c.box) e:SetHeight(1)
    elseif i == 2 then e:SetPoint("BOTTOMLEFT", c.box) e:SetPoint("BOTTOMRIGHT", c.box) e:SetHeight(1)
    elseif i == 3 then e:SetPoint("TOPLEFT", c.box) e:SetPoint("BOTTOMLEFT", c.box) e:SetWidth(1)
    else e:SetPoint("TOPRIGHT", c.box) e:SetPoint("BOTTOMRIGHT", c.box) e:SetWidth(1) end
    K.color(e, "edge")
  end
  c.label:SetText(text or "")
  c:SetSize(21 + math.ceil(c.label:GetStringWidth()), 16)
  if o.mid then y = y + (o.mid - 16) / 2 end
  c:SetPoint("TOPLEFT", self.frame, "TOPLEFT", x, -y)
  c:SetChecked(on and true or false)
  c.mark:SetShown(on and true or false)
  c:SetScript("OnClick", onClick)
  return c
end
-- Horizontal slider (window scale). o: min, max, step, value, onChange(value), w.
function Canvas:slider(key, x, y, w, o)
  local s, fresh = self:get(key, function(f)
    local sl = CreateFrame("Slider", nil, f)
    sl:SetOrientation("HORIZONTAL")
    sl:SetHeight(16)
    sl.track = K.tex(sl, "BACKGROUND") sl.track:SetHeight(4)
    sl.track:SetPoint("LEFT", sl, "LEFT", 0, 0) sl.track:SetPoint("RIGHT", sl, "RIGHT", 0, 0)
    K.color(sl.track, "bg3")
    sl:SetThumbTexture(WHITE)
    local th = sl:GetThumbTexture()
    if th then th:SetSize(10, 16) th:SetVertexColor(col("gold")) end
    sl:EnableMouseWheel(true)
    sl:SetScript("OnMouseWheel", function(self, d) self:SetValue(self:GetValue() + d * (self:GetValueStep() or 1)) end)
    return sl
  end)
  at(s, self.frame, x, y, w, 16)
  s.onChange = nil
  s:SetMinMaxValues(o.min, o.max)
  if s.SetValueStep then s:SetValueStep(o.step or 1) end
  if s.SetObeyStepOnDrag then s:SetObeyStepOnDrag(true) end
  s:SetValue(o.value)
  s.onChange = o.onChange
  s:SetScript("OnValueChanged", function(self, v) if self.onChange then self.onChange(v) end end)
  return s
end

-- ---------------------------------------------------------------- dropdown menu (flat UIDropDownMenu look)
-- items: { { header = "Healer", role = "HEALER" }, { text, value, on, disabled, right, searchText }, { sep = true } }
local menu
local function menuFrame()
  if menu then return menu end
  menu = CreateFrame("Frame", ADDON .. "Menu", UIParent)
  menu:SetFrameStrata("FULLSCREEN_DIALOG")
  menu:EnableMouse(true)
  menu:EnableMouseWheel(true)
  if menu.SetClampedToScreen then menu:SetClampedToScreen(true) end
  menu:Hide()
  menu.canvas = K.canvas(menu)
  menu.scroll = CreateFrame("ScrollFrame", nil, menu)
  menu.scroll:EnableMouseWheel(true)
  menu.scrollChild = CreateFrame("Frame", nil, menu.scroll)
  menu.scroll:SetScrollChild(menu.scrollChild)
  menu.listCanvas = K.canvas(menu.scrollChild)
  menu.scroll:Hide()
  menu.catcher = CreateFrame("Button", nil, UIParent)
  menu.catcher:SetFrameStrata("FULLSCREEN")
  menu.catcher:SetAllPoints(UIParent)
  menu.catcher:Hide()
  menu.catcher:SetScript("OnClick", function() K.closeMenu() end)
  menu:SetScript("OnHide", function()
    menu.catcher:Hide()
    local sb = menu.canvas and menu.canvas.w and menu.canvas.w.search
    if sb and sb.ClearFocus then sb:ClearFocus() end
  end)
  return menu
end
function K.closeMenu() if menu then menu:Hide() menu.owner = nil end end
function K.menuOpen() return menu ~= nil and menu:IsShown() end
function K.menu() return menu end

-- Case-insensitive plain substring filter (no Lua pattern interpretation).
function K.filterMenuItems(items, query)
  local q = type(query) == "string" and (query:gsub("^%s+", ""):gsub("%s+$", "")):lower() or ""
  if q == "" then return items end
  local out = {}
  for _, it in ipairs(items or {}) do
    local hay = it.searchText or it.text
    if type(hay) == "string" and hay:lower():find(q, 1, true) then
      out[#out + 1] = it
    end
  end
  if #out == 0 then
    out[1] = { text = "No matches", disabled = true }
  end
  return out
end

local function drawMenuRows(c, list, w, y0, onPick)
  local y = y0
  for i, it in ipairs(list) do
    if it.sep then
      c:hline("s" .. i, 0, y + 4, w)
      y = y + 9
    elseif it.header then
      if it.role then c:roleIcon("hi" .. i, 12, y + 6, 12, it.role) end
      c:text("h" .. i, it.header, it.role and 30 or 12, y + 6, { size = 11.5, color = "gold" })
      y = y + 24
    else
      if it.on then c:rect("bg" .. i, 0, y, w, 24, "sel", 1, "BACKGROUND", 0) c:rect("dot" .. i, 12, y + 7, 9, 9, "gold", 1, "ARTWORK", 0) end
      local b = c:hit("i" .. i, 0, y, w, 24, (not it.disabled) and function() K.closeMenu() if onPick then onPick(it.value, it) end end or nil)
      b:EnableMouse(true)
      c:text("t" .. i, it.text, 30, y, { size = 12.5, color = it.disabled and "ink3" or "ink", mid = 24 })
      if it.right then c:text("r" .. i, it.right, w - 12, y, { size = 11.5, color = "ink3", right = true, mid = 24 }) end
      y = y + 24
    end
  end
  return y
end

local function positionMenu(m, owner, totalH, scale, o)
  local ox, oy = o.x or 0, o.y or 4
  local flipUp = false
  local os = (owner.GetEffectiveScale and owner:GetEffectiveScale()) or 1
  local us = (UIParent.GetEffectiveScale and UIParent:GetEffectiveScale()) or 1
  local ob = owner.GetBottom and owner:GetBottom()
  local ot = owner.GetTop and owner:GetTop()
  local uiT = UIParent.GetTop and UIParent:GetTop()
  local uiB = UIParent.GetBottom and UIParent:GetBottom()
  if ob and uiB and ot and uiT then
    local spaceBelow = ob * os - uiB * us
    local spaceAbove = uiT * us - ot * os
    local menuPx = (totalH + oy) * (scale * us)
    if spaceBelow < menuPx and spaceAbove > spaceBelow then
      flipUp = true
    end
  end
  m:ClearAllPoints()
  if flipUp then
    m:SetPoint("BOTTOMLEFT", owner, "TOPLEFT", ox, oy)
  else
    m:SetPoint("TOPLEFT", owner, "BOTTOMLEFT", ox, -oy)
  end
end

function K.openMenu(owner, items, onPick, o)
  o = o or {}
  local m = menuFrame()
  local c = m.canvas
  local scale = owner:GetEffectiveScale() / UIParent:GetEffectiveScale()
  m:SetScale(scale)
  local w = o.w or owner:GetWidth()
  local searchable = o.searchable and true or false
  local maxH = o.maxH or (searchable and 240 or nil)
  m.owner = owner
  m.allItems = items
  m.searchable = searchable
  m.maxH = maxH
  m.scrollPos = 0

  if not searchable and not maxH then
    m.scrollable = false
    m.scroll:Hide()
    m:SetScript("OnMouseWheel", nil)
    m.scroll:SetScript("OnMouseWheel", nil)
    c:begin()
    local y = drawMenuRows(c, items, w, 5, onPick) + 5
    c:box("frame", 0, 0, w, y, "menu", "edge")
    c:finish()
    m:SetSize(w, y)
    positionMenu(m, owner, y, scale, o)
    m.items = items
    m:Show()
    m.catcher:Show()
    return m
  end

  m.scrollable = true
  m.query = ""
  local listTop = searchable and 36 or 5

  local function updateScrollbar(viewH, contentH, range)
    local sbTrack = c.w.sbTrack
    local sbThumb = c.w.sbThumb
    if range > 0 then
      if sbTrack then sbTrack:Show() end
      if sbThumb then
        local th = math.max(18, math.floor(viewH * viewH / contentH))
        local ty = listTop + math.floor((viewH - th) * (m.scrollPos / range))
        sbThumb:ClearAllPoints()
        sbThumb:SetPoint("TOPLEFT", m, "TOPLEFT", w - 6, -ty)
        sbThumb:SetSize(3, th)
        sbThumb:Show()
      end
    else
      if sbTrack then sbTrack:Hide() end
      if sbThumb then sbThumb:Hide() end
    end
  end

  local function renderList()
    local list = searchable and K.filterMenuItems(m.allItems, m.query) or m.allItems
    m.items = list
    local lc = m.listCanvas
    -- First compute total content height to know whether a scrollbar is needed.
    local estH = 0
    for _, it in ipairs(list) do estH = estH + (it.sep and 9 or 24) end
    local needScroll = maxH ~= nil and estH > maxH
    local itemW = needScroll and (w - 10) or w

    lc:begin()
    local contentH = drawMenuRows(lc, list, itemW, 0, onPick)
    lc:finish()

    local viewH = maxH and math.min(math.max(contentH, 24), maxH) or math.max(contentH, 24)
    local range = math.max(0, contentH - viewH)
    m.scrollRange = range
    m.viewH = viewH
    m.contentH = contentH
    if m.scrollPos > range then m.scrollPos = range end
    if m.scrollPos < 0 then m.scrollPos = 0 end

    local totalH = listTop + viewH + 5
    c:begin()
    if searchable then
      local eb = c:edit("search", 6, 6, w - 12, 24, {
        size = 12,
        placeholder = o.searchPlaceholder or "Filter by name...",
        onChange = function(t, user)
          if user then
            m.query = t or ""
            m.scrollPos = 0
            renderList()
          end
        end,
      })
      if eb:GetText() ~= m.query then eb:SetText(m.query) end
      eb:SetScript("OnEscapePressed", function(self)
        if (self:GetText() or "") ~= "" then
          self:SetText("")
          m.query = ""
          m.scrollPos = 0
          renderList()
        else
          self:ClearFocus()
          K.closeMenu()
        end
      end)
      c:hline("searchLine", 0, 35, w)
    end
    if range > 0 then
      c:rect("sbTrack", w - 6, listTop, 3, viewH, "line", 1, "BORDER", 1)
      local th = math.max(18, math.floor(viewH * viewH / contentH))
      local ty = listTop + math.floor((viewH - th) * (m.scrollPos / range))
      c:rect("sbThumb", w - 6, ty, 3, th, "gold2", 1, "ARTWORK", 1)
    end
    c:box("frame", 0, 0, w, totalH, "menu", "edge")
    c:finish()

    m.scroll:ClearAllPoints()
    m.scroll:SetPoint("TOPLEFT", m, "TOPLEFT", 0, -listTop)
    m.scroll:SetSize(itemW, viewH)
    m.scrollChild:SetSize(itemW, math.max(contentH, viewH))
    m.scroll:SetVerticalScroll(m.scrollPos)
    m.scroll:Show()

    m:SetSize(w, totalH)
    positionMenu(m, owner, totalH, scale, o)
  end

  local function onWheel(_, d)
    local range = m.scrollRange or 0
    if range <= 0 then return end
    local nextPos = m.scrollPos - d * 48
    if nextPos < 0 then nextPos = 0 elseif nextPos > range then nextPos = range end
    if nextPos == m.scrollPos then return end
    m.scrollPos = nextPos
    m.scroll:SetVerticalScroll(m.scrollPos)
    updateScrollbar(m.viewH or 0, m.contentH or 0, range)
  end
  m:SetScript("OnMouseWheel", onWheel)
  m.scroll:SetScript("OnMouseWheel", onWheel)

  renderList()
  m:Show()
  m.catcher:Show()
  if searchable and c.w.search and c.w.search.SetFocus then
    c.w.search:SetFocus()
  end
  return m
end
-- The menu's item buttons by text (tests).
function K.menuItem(text)
  if not menu or not menu:IsShown() then return nil end
  local cv = menu.scrollable and menu.listCanvas or menu.canvas
  for i, it in ipairs(menu.items or {}) do if it.text == text then return cv.w["i" .. i] end end
end

-- ---------------------------------------------------------------- column layout
-- Grid columns like the mockup's grid-template-columns: spec = list of widths, "fr" fills. Returns x positions.
function K.cols(total, spec, gap, pad)
  pad, gap = pad or 8, gap or 12
  local fixed, fr = 0, 0
  for _, s in ipairs(spec) do if s == "fr" then fr = fr + 1 else fixed = fixed + s end end
  local free = total - 2 * pad - gap * (#spec - 1) - fixed
  local xs, ws, x = {}, {}, pad
  for i, s in ipairs(spec) do
    local w = s == "fr" and math.max(0, free / math.max(fr, 1)) or s
    xs[i], ws[i] = x, w
    x = x + w + gap
  end
  return xs, ws
end

-- ---------------------------------------------------------------- refresh plumbing
ns.ui.redraw = ns.ui.redraw or function() end
-- Model change hooks (ns.feed/outbox/loot/relay .onChange lists) redraw the window and the popup.
function K.hook()
  if K.hooked then return end
  K.hooked = true
  for _, t in ipairs({ "feed", "outbox", "loot", "relay", "versionAudit" }) do
    local m = ns[t]
    if m and type(m.onChange) == "table" then
      m.onChange[#m.onChange + 1] = function() if ns.ui.redraw then ns.ui.redraw() end end
    end
  end
end

-- ---------------------------------------------------------------- shared views of the model
-- The next n raid nights: { { raid, start, end, event } } (ns.feed.upcoming, else from raids() + nextOccurrence).
function K.upcoming(n)
  local u = api("feed", "upcoming", n)
  if type(u) == "table" then return u end
  local out = {}
  for _, r in ipairs(api("feed", "raids") or {}) do
    local s, e, ev = api("feed", "nextOccurrence", r)
    if s then out[#out + 1] = { raid = r, start = s, ["end"] = e, event = ev } end
  end
  table.sort(out, function(a, b) return a.start < b.start end)
  while n and #out > n do table.remove(out) end
  return out
end
-- A character's name by GUID: this account's toons, the feed's characters, the roster.
function K.charName(guid)
  if not guid then return nil end
  if guid == UnitGUID("player") then return UnitName("player") end
  local d = K.db()
  local t = d and d.toons and d.toons[guid]
  if t and t.name then return t.name end
  local c = api("feed", "linkedChar", guid)
  if c and c.name then return c.name end
  for _, m in ipairs(api("feed", "myChars") or {}) do if m.guid == guid then return m.name end end
end
function K.charClass(guid)
  if not guid then return nil end
  if guid == UnitGUID("player") then local _, c = UnitClass("player") return c end
  local d = K.db()
  local t = d and d.toons and d.toons[guid]
  if t and t.class then return t.class end
  local c = api("feed", "linkedChar", guid)
  return c and c.class
end
-- My state for a raid group: status ("signed" | "pending" | "bench" | "none"), details { spec, guid, ... }.
function K.signupStatus(group)
  local s, d = api("signup", "status", group)
  return s or "none", d or {}
end
-- Can this character sign up at all (linked here and the site lists it)? Returns ok, why.
function K.canSignUp()
  local list = api("signup", "eligible")
  if type(list) == "table" then
    for _, e in ipairs(list) do if e.ok then return true end end
    return false, (list[1] and list[1].why) or "not-linked"
  end
  return K.isLinked(K.linkState(UnitGUID("player"))), "not-linked"
end
-- Characters this WoW account has played with the addon (toons), the logged-in one first.
function K.toons()
  local d = K.db() or {}
  local me = UnitGUID("player")
  local out, seen = {}, {}
  for guid, t in pairs(d.toons or {}) do out[#out + 1] = { guid = guid, name = t.name, class = t.class, level = t.level, guild = t.guild, t = t.t } seen[guid] = true end
  if me and not seen[me] then
    local m = K.me()
    out[#out + 1] = { guid = me, name = m.name, class = m.class, level = m.level, t = GetServerTime() }
  end
  table.sort(out, function(a, b)
    if (a.guid == me) ~= (b.guid == me) then return a.guid == me end
    if (a.level or 0) ~= (b.level or 0) then return (a.level or 0) > (b.level or 0) end
    return (a.name or "") < (b.name or "")
  end)
  return out
end
-- A class file name (MAGE) from a feed `class` field ("MAGE", "mage", "Mage", "DEATH_KNIGHT"), or nil when the addon
-- doesn't know it (the row then draws a question icon and plain ink).
function K.classToken(class)
  if type(class) ~= "string" then return nil end
  local t = class:upper():gsub("[%s_%-]", "")
  if CLASS_HEX[t] or K.classCoords(t) then return t end
end
-- The Characters list: this WoW account's characters (K.toons, they keep their own data and behaviour), then the site
-- account's other characters from the feed's `me.chars` (SPEC 3.7.2), deduped by GUID: characters on another WoW
-- account that shares this addon folder. Those rows carry other = true and main from the feed; main first, then level.
function K.accountChars()
  local out = K.toons()
  local seen = {}
  for _, t in ipairs(out) do seen[t.guid] = true end
  local d = K.db() or {}
  for guid in pairs(d.chars or {}) do seen[guid] = true end
  local others = {}
  for _, m in ipairs(api("feed", "myChars") or {}) do
    local g = type(m) == "table" and m.guid
    if type(g) == "string" and g ~= "" and not seen[g] then
      seen[g] = true
      others[#others + 1] = { guid = g, name = type(m.name) == "string" and m.name or nil, class = K.classToken(m.class),
        level = tonumber(m.level), main = m.main == true, other = true }
    end
  end
  table.sort(others, function(a, b)
    if a.main ~= b.main then return a.main end
    if (a.level or 0) ~= (b.level or 0) then return (a.level or 0) > (b.level or 0) end
    return (a.name or "") < (b.name or "")
  end)
  for _, t in ipairs(others) do out[#out + 1] = t end
  return out
end
function K.guildName()
  if not (IsInGuild and IsInGuild()) or not GetGuildInfo then return nil end
  local ok, g = pcall(GetGuildInfo, "player")
  if ok and type(g) == "string" and g ~= "" then return g end
end
-- A static raid (mode "static"): officers set the roster on the site, so there is no Sign up. The raid shows a chip
-- with the placed character's name (falling back to "On roster" if no name is known) when one of my characters is
-- placed in a group, and nothing at all otherwise (the old muted "Roster set by officers" line is gone, owner
-- 2026-12-03). Bench and pending keep their own chips (K.raidStatusCell).
K.STATIC_ON = "On roster"
function K.isStatic(raid) return type(raid) == "table" and raid.mode == "static" end
-- Draws the static-raid chip at (x, y): o.right (x is the right edge), o.mid (row height), o.name (placed character's
-- name, else K.STATIC_ON), o.maxW (optional maximum chip width). Returns the widget and its width, or nil and 0 when
-- there is nothing to show.
function K.staticLabel(c, key, x, y, status, o)
  o = o or {}
  if status == "signed" then
    local label = (type(o.name) == "string" and o.name ~= "") and o.name or K.STATIC_ON
    return c:chip(key, x, y, "ok", label, { check = true, right = o.right, mid = o.mid, maxW = o.maxW })
  end
  return nil, 0
end
-- Status cell for a raid (Home rows, c1 table): a chip, or a Sign up button (open raids only). o.primary: crimson button.
function K.raidStatusCell(c, key, x, y, raid, o)
  o = o or {}
  local status, d = K.signupStatus(raid.group)
  local who = K.charName(d.guid)
  if status == "pending" then
    return c:chip(key, x, y, "warn", "Pending" .. (who and (" · " .. who) or ""), { right = true, mid = o.mid })
  elseif status == "bench" then
    return c:chip(key, x, y, "mute", o.short and "Bench" or "Static roster · on Bench", { right = true, mid = o.mid })
  elseif K.isStatic(raid) then
    return K.staticLabel(c, key, x, y, status, { right = true, mid = o.mid, name = who, maxW = o.maxW })
  elseif status == "signed" then
    return c:chip(key, x, y, "ok", o.short and (who or "Signed up") or ("Signed up" .. (who and (" · " .. who) or "")), { check = true, right = true, mid = o.mid })
  end
  local ok = K.canSignUp()
  return c:button(key .. "Btn", x, y, "Sign up", { variant = o.primary and "pri" or "default", sm = true, right = true, mid = o.mid,
    disabled = not ok, onClick = function() if ns.ui.openSignup then ns.ui.openSignup(raid.group) end end })
end
