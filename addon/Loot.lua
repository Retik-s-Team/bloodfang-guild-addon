-- Loot tracker (contract/SPEC.md 3.6, mockups d1-d3 and e). Anyone records (Q7); the master looter, the raid leader
-- or an officer sends one signed `loot` v1 list per raid night (Q7/Q8). Rows come from the loot window (master looter),
-- from "X receives loot" chat lines (everyone) and by hand; rolls from "/roll" system lines; bosses from ENCOUNTER_END.
-- Every client call is guarded: a client without one of these APIs records less, never errors (mockup risk R1).
local _, ns = ...
local loot = {}
ns.loot = loot

local QUALITY_MIN = 4      -- epic and better
local MAX_ITEMS = 200      -- SPEC 3.6.1
local SESSION_GAP = 12 * 3600
local ROLL_WINDOW = 120
local LOOT_VERSION = 2     -- `loot` v2 (SPEC 3.8); the site must accept it before a release produces it
loot.VERSION = LOOT_VERSION
loot.onChange, loot.onToast = {}, {}
local lootOpen, inEncounter, lastBoss = false, false, nil
local slotRow, givenSlot, recentRolls = {}, {}, {}

local function db() return ns.db() end
local function now() return GetServerTime() end
local function changed() for _, fn in ipairs(loot.onChange) do pcall(fn) end end
loot.changed = changed
local function call(fn, ...) if type(fn) ~= "function" then return nil end local r = { pcall(fn, ...) } if r[1] then return unpack(r, 2) end end
local function store() local d = db() d.loot = d.loot or { sessions = {} } d.loot.sessions = d.loot.sessions or {} return d.loot end

-- ---------- who is who ----------
function loot.isML()
  local method, party, raid = call(GetLootMethod)
  if method ~= "master" then return false end
  if party == 0 then return true end
  return raid ~= nil and call(UnitIsUnit, "raid" .. raid, "player") == true
end
function loot.isLeader() return call(UnitIsGroupLeader, "player") == true end
-- Q7/Q8: the master looter, the raid leader or an officer (an `officer` feed section) sends and edits.
function loot.canSend()
  if loot.isML() then return true, "ml" end
  if loot.isLeader() then return true, "leader" end
  if ns.feed.isOfficer() then return true, "officer" end
  return false
end
-- Q9: the loot toast is on for senders and off for everyone else unless Settings says otherwise.
function loot.toastEnabled()
  local t = db().settings.toast
  if t ~= nil then return t end
  return (loot.canSend())
end

-- A raider's GUID and class by name: the raid roster first, then the feed's linked characters.
function loot.member(name)
  if type(name) ~= "string" or name == "" then return nil end
  local short = name:match("^([^%-]+)") or name
  if short == call(UnitName, "player") then local _, c = call(UnitClass, "player") return UnitGUID("player"), c, short end
  for i = 1, 40 do
    local n = call(UnitName, "raid" .. i)
    if n == nil and i > (call(GetNumGroupMembers) or 0) then break end
    if n == short then local _, c = call(UnitClass, "raid" .. i) return call(UnitGUID, "raid" .. i), c, short end
  end
  local c = ns.feed.charByName(short)
  if c then return c.guid, c.class, c.name end
  return nil, nil, short
end

-- Classic 40/20/10-man raid instances. Used when GetInstanceInfo's type is missing, and to refuse continent
-- and zone names (GetInstanceInfo's first value is the current map even in the open world: "Kalimdor",
-- "Eastern Kingdoms"). A session is never labelled with those.
local RAID_MAP = {
  [409] = "Molten Core", [469] = "Blackwing Lair", [249] = "Onyxia's Lair", [309] = "Zul'Gurub",
  [509] = "Ruins of Ahn'Qiraj", [531] = "Temple of Ahn'Qiraj", [533] = "Naxxramas",
  [229] = "Upper Blackrock Spire",
}
local RAID_NAME = {}
for id, n in pairs(RAID_MAP) do RAID_NAME[n] = id end

function loot.isRaidName(name) return type(name) == "string" and RAID_NAME[name] ~= nil end

-- The raid instance the player is standing in, or nil in the open world. Never returns a continent or zone.
-- typ "raid" from GetInstanceInfo / IsInInstance, or a known raid map id.
function loot.instanceInfo()
  local name, typ, _, _, _, _, _, mapId = call(GetInstanceInfo)
  local inInst, instType = call(IsInInstance)
  if typ == "raid" or instType == "raid" or (mapId and RAID_MAP[mapId]) then
    return name or RAID_MAP[mapId], mapId
  end
  return nil
end
function loot.inRaidInstance() return loot.instanceInfo() ~= nil end

-- A name safe to show on the Home card and the Loot page: the raid instance, never a continent or zone.
function loot.instanceLabel(s)
  if type(s) == "string" then return RAID_NAME[s] and s or nil end
  if type(s) ~= "table" then return nil end
  if s.instance and RAID_NAME[s.instance] then return s.instance end
  if s.mapId and RAID_MAP[s.mapId] then return RAID_MAP[s.mapId] end
  return nil
end

local function sameNight(s, t)
  t = t or now()
  if not s or not tonumber(s.startedAt) then return false end
  if date("%Y%j", s.startedAt) == date("%Y%j", t) then return true end
  return t >= s.startedAt and (t - s.startedAt) < SESSION_GAP
end
local function sameInstance(s, name, mapId)
  if not s then return false end
  if mapId and s.mapId and mapId == s.mapId then return true end
  if name and s.instance and s.instance == name then return true end
  return false
end
function loot.findTonight(name, mapId)
  if name == nil and mapId == nil then name, mapId = loot.instanceInfo() end
  if not name and not mapId then return nil end
  for _, s in ipairs(loot.sessions()) do
    if sameInstance(s, name, mapId) and sameNight(s) then return s end
  end
end
-- Recording is only on while the player is in this session's raid instance, and the list is from tonight.
function loot.isRecording(s)
  s = s or loot.current()
  if not (s and s.recording and sameNight(s)) then return false end
  local name, mapId = loot.instanceInfo()
  return name ~= nil and sameInstance(s, name, mapId)
end

-- ---------- sessions ----------
function loot.current()
  local L = store()
  local s = L.current and L.sessions[L.current]
  return s
end
function loot.sessions()
  local out = {}
  for _, s in pairs(store().sessions) do out[#out + 1] = s end
  table.sort(out, function(a, b) return (a.startedAt or 0) > (b.startedAt or 0) end)
  return out
end
function loot.start(manual)
  -- A continent or the open world is never a session: only a real raid instance.
  local name, mapId = loot.instanceInfo()
  if not name then return nil end
  local have = loot.findTonight(name, mapId)
  if have then
    have.recording = true
    have.instance, have.mapId = name, mapId or have.mapId
    store().current = have.id
    changed()
    return have
  end
  local t = now()
  local raid, event = ns.feed.raidAt(t)
  local s = { id = ns.randomHex(8), group = raid and raid.group, event = event, raid = raid and raid.name or name,
    instance = name, mapId = mapId, startedAt = t, recording = true, manual = manual and true or false, rows = {}, bosses = 0,
    recorder = UnitGUID("player"), account = db().account }
  local L = store()
  L.sessions[s.id] = s
  L.current = s.id
  changed()
  return s
end
-- The raid night a session belongs to (SPEC 3.6.3 window), looked up again when the session has none yet: a session that
-- began before the site's raid list reached the addon (a fresh login, an old Feed.lua) matches once the list is there.
function loot.matchRaid(s)
  if not s then return false end
  if s.group then return true end
  local raid, event = ns.feed.raidAt(s.startedAt or now())
  if raid then
    s.group, s.event = raid.group, event
    s.instance = s.instance or raid.instance
    return true
  end
  return false
end
function loot.stop()
  local s = loot.current()
  if s then s.recording = false end
  store().current = nil
  changed()
end
-- Leave the instance: the list stays (so it can be reviewed and resumed), but it is no longer recording.
function loot.idle(s)
  s = s or loot.current()
  if s and s.recording then s.recording = false changed() end
  return s
end
-- Close sessions whose label is not a raid instance (a leftover "Kalimdor" list), and pause or resume
-- tonight's list to match whether the player is in that instance now.
function loot.syncPlace()
  local L = store()
  for id, s in pairs(L.sessions) do
    local ok = (s.mapId and RAID_MAP[s.mapId]) or (s.instance and RAID_NAME[s.instance])
    if not ok then
      s.recording = false
      s.instance, s.mapId = nil, nil -- never show a continent or zone
      if not s.rows or #s.rows == 0 then
        L.sessions[id] = nil
        if L.current == id then L.current = nil end
      end
    end
  end
  local name, mapId = loot.instanceInfo()
  if name then
    local s = loot.findTonight(name, mapId)
    if s then
      s.recording = true
      s.instance, s.mapId = name, mapId or s.mapId
      L.current = s.id
    end
  else
    local s = loot.current()
    if s and s.recording then s.recording = false end
  end
  changed()
end
local function session()
  local s = loot.current()
  if s and loot.isRecording(s) then return s end
end

function loot.row(k, s)
  for _, sess in ipairs(s and { s } or loot.sessions()) do
    for i, r in ipairs(sess.rows) do if r.k == k then return r, sess, i end end
  end
end

-- The guild's roll convention (mockup Q5): /roll 100 = main spec, /roll 99 = off spec.
local ROLL_MAIN, ROLL_OFF = 100, 99
loot.ROLL_MAIN, loot.ROLL_OFF = ROLL_MAIN, ROLL_OFF
local function rollKind(max)
  if max == ROLL_MAIN then return "MS" elseif max == ROLL_OFF then return "OS" end
  return nil
end
local function methodFromRolls(r)
  for _, x in ipairs(r.rolls or {}) do
    if x.guid and x.guid == r.winner or (x.name and x.name == r.wname) then return rollKind(x.max), x.roll end
  end
end

function loot.addRow(f)
  -- Attach to tonight's list if there is one; never start a session in the open world.
  local s = session() or loot.current() or loot.start(true)
  if not s then return nil end
  local t = now()
  local r = { k = ns.randomHex(8), boss = f.boss or (lastBoss and lastBoss.name) or "Trash", enc = f.enc or (f.boss == nil and lastBoss and lastBoss.enc) or nil,
    item = f.item, name = f.name, quality = f.quality, icon = f.icon, winner = f.winner, wname = f.wname, method = f.method, note = f.note,
    at = f.at or t, ed = f.at or t, rolls = {} }
  if r.winner == nil and r.wname then r.winner = loot.member(r.wname) end
  s.rows[#s.rows + 1] = r
  changed()
  return r
end

-- Edits from d2 (winner, method, note). A changed winner on a row already sent carries `was` (SPEC 3.6.4 step 3).
function loot.edit(k, f)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if f.wname and not f.winner then f.winner = loot.member(f.wname) end
  if f.winner ~= nil and f.winner ~= r.winner then
    if r.winner and r.sentAt and not r.was then r.was = r.winner end
    r.winner = f.winner
    local _, _, n = loot.member(f.wname)
    r.wname = f.wname or n
    if not r.wname then local c = ns.feed.linkedChar(f.winner) r.wname = c and c.name end
  end
  if f.method ~= nil then r.method = f.method end
  if f.note ~= nil then r.note = f.note end
  r.ed = math.max(now(), r.at or 0)
  r.edited = true
  changed()
  return true
end
function loot.remove(k)
  local r, s, i = loot.row(k)
  if not r then return nil end
  if r.sentAt then r.gone, r.ed = true, math.max(now(), r.at or 0) else table.remove(s.rows, i) end
  changed()
  return true
end

-- d1 status chips: "needs", "pending", "edited", "uploaded", "refused", "removed".
function loot.status(r, s)
  if r.gone then return "removed" end
  if not r.winner and not (r.decision == "bank" or r.decision == "disenchant") then return "needs" end
  s = s or select(2, loot.row(r.k))
  local e = s and ns.outbox.get("loot:" .. s.id)
  if r.sentAt and r.ed > r.sentAt then return "edited" end
  if e and e.state == "Accepted" and r.sentAt then
    for _, x in ipairs(e.entries or {}) do if x.k == r.k then return "refused", x.error end end
    return "uploaded"
  end
  return "pending"
end

-- ---------- review and send (d3) ----------
function loot.review(s)
  s = s or loot.current() or loot.sessions()[1]
  local rv = { total = 0, withWinner = 0, needsWinner = 0, notLinked = 0, edited = 0, checks = {}, byBoss = {}, needs = {}, overrides = {} }
  if not s then return rv end
  local haveChars = ns.feed.get("chars") ~= nil
  local bosses = {}
  for _, r in ipairs(s.rows) do
    if not r.gone then
      rv.total = rv.total + 1
      local b = bosses[r.boss]
      if not b then b = { boss = r.boss, count = 0, winners = {} } bosses[r.boss] = b rv.byBoss[#rv.byBoss + 1] = b end
      b.count = b.count + 1
      if r.reason then rv.overrides[#rv.overrides + 1] = r end
      if r.winner or r.decision == "bank" or r.decision == "disenchant" then
        rv.withWinner = rv.withWinner + 1
        b.winners[#b.winners + 1] = r.wname or "?"
        if haveChars and not ns.feed.linkedChar(r.winner) then
          rv.notLinked = rv.notLinked + 1
          rv.checks[#rv.checks + 1] = { level = "warn", k = r.k, code = "not-linked", name = r.wname,
            text = ("%s isn't linked to the site."):format(r.wname or "The winner") }
        end
      else
        rv.needsWinner = rv.needsWinner + 1
        rv.needs[#rv.needs + 1] = r
        b.winners[#b.winners + 1] = "—"
        table.insert(rv.checks, 1, { level = "error", k = r.k, code = "needs-winner", item = r.name,
          text = ("%s needs a decision."):format(r.name or ("Item " .. tostring(r.item))) })
      end
      if r.edited then rv.edited = rv.edited + 1 end
    end
  end
  if not loot.matchRaid(s) then
    -- Why: the addon has no raid list from the site yet, or the list has no raid night around this session (nothing is
    -- scheduled that night). Say which, plainly; the second is not a link error.
    local f = ns.feed.get("raids")
    local text, detail
    if not f then
      text = "The site's raid list hasn't reached the addon yet."
      detail = "Use Sync now (it reloads the UI), then check again. A list can't be matched to a raid until it has loaded."
    else
      local same = date("%Y%j", s.startedAt or now()) == date("%Y%j", now())
      text = same and "No raid is scheduled on the site for tonight." or "No raid is scheduled on the site for that night."
      detail = "Loot is matched to a raid night on the site from 1 hour before it starts to 4 hours after it ends. You can still record and edit; sending needs a raid night."
      local up = ns.feed.upcoming(1)[1]
      if up then detail = detail .. (" Next on the site: %s, %s."):format(up.raid.instance or up.raid.name or "raid", date("%a %b %d, %I:%M %p", up.start)) end
      local fr, age = ns.feed.freshness("raids")
      if fr == "aging" or fr == "stale" then
        detail = detail .. (" The addon's raid list is %d h old; Sync now loads a newer one if the uploader has fetched it."):format(math.floor((age or 0) / 3600))
      end
    end
    table.insert(rv.checks, 1, { level = "error", code = "no-raid", text = text, detail = detail, reason = f and "none" or "nofeed" })
  end
  if not loot.canSend() then
    table.insert(rv.checks, 1, { level = "error", code = "perm", text = "Only the master looter, the raid leader or an officer can send this list." })
  end
  if rv.edited > 0 then rv.checks[#rv.checks + 1] = { level = "info", code = "edited", text = ("You edited %d row%s."):format(rv.edited, rv.edited == 1 and "" or "s") } end
  return rv
end

-- The `loot` v2 payload for a session (SPEC 3.8.3: the v1 entry of 3.6.1 plus the master-loot decision fields). Rows
-- without a destination are never in it; Bank and Disenchant may go without a character (the master looter gave the
-- item by hand to a banker or enchanter the addon didn't know).
local function bounded(v, lo, hi) v = tonumber(v) if v and v == math.floor(v) and v >= lo and v <= hi then return v end end
function loot.payload(s)
  local items = ns.array()
  for _, r in ipairs(s.rows) do
    local byHand = not r.winner and (r.decision == "bank" or r.decision == "disenchant")
    if (r.winner or byHand) and #items < MAX_ITEMS then
      local e = { k = r.k, boss = r.boss, item = r.item, winner = r.winner, method = r.method or "MS", at = r.at, ed = math.max(r.ed or r.at, r.at) }
      if r.decision and ns.ml and ns.ml.DECISIONS[r.decision] then
        e.decision = r.decision
        local reason = r.reason and ns.ml.reason(r.reason)
        if reason then e.reason = reason end
        if r.decision == "rank-roll" then e.rank, e.copy, e.tied = bounded(r.rank, 1, 1000), bounded(r.copy, 1, 20), bounded(r.tied, 1, 40) end
        if r.decision ~= "bank" and r.decision ~= "disenchant" then e.roll = bounded(r.roll, 1, 100) end
      end
      if r.enc then e.enc = r.enc end
      if r.name and r.name ~= "" then e.name = r.name end
      if r.wname and r.wname ~= "" then e.wname = r.wname end
      if r.note and r.note ~= "" then e.note = r.note end
      if r.was then e.was = r.was end
      if r.gone then e.gone = true end
      items[#items + 1] = e
    end
  end
  local p = { group = s.group, items = items }
  if s.event then p.event = s.event end
  if s.ml then p.ml = s.ml end
  return p
end

-- "Mark ready to send": one signed list per raid night into the outbox. Returns true, or nil and a reason:
-- "perm", "no-raid", "needs-winner", "empty", "not-linked".
function loot.markReady(s)
  s = s or loot.current() or loot.sessions()[1]
  if not s then return nil, "empty" end
  if not loot.canSend() then return nil, "perm" end
  if not s.group then return nil, "no-raid" end
  local rv = loot.review(s)
  if rv.needsWinner > 0 then return nil, "needs-winner" end
  if rv.total == 0 and not s.sentAt then return nil, "empty" end
  if loot.isML() then s.ml = UnitGUID("player") end
  local p = loot.payload(s)
  if #p.items == 0 then return nil, "empty" end
  local str, id = ns.exportAs(UnitGUID("player"), "loot", LOOT_VERSION, p)
  if not str then return nil, id end
  local t = now()
  ns.outbox.put("loot:" .. s.id, "loot", str, { label = ("Loot · %s, %s"):format(s.instance or s.raid or "Raid", date("%b %d", s.startedAt or t)),
    sub = ("%d items · ready %s"):format(#p.items, date("%H:%M", t)), group = s.group, id = id })
  for _, r in ipairs(s.rows) do r.sentAt, r.edited = t, false end
  s.ready, s.sentAt = true, t
  changed()
  return true
end

-- ---------- client events ----------
local QCOLOR = { ["ff9d9d9d"] = 0, ["ffffffff"] = 1, ["ff1eff00"] = 2, ["ff0070dd"] = 3, ["ffa335ee"] = 4, ["ffff8000"] = 5 }
local function itemInfo(link)
  local id = tonumber(link and link:match("item:(%d+)"))
  local name = link and link:match("%[(.-)%]")
  local q = link and QCOLOR[(link:match("|c(%x%x%x%x%x%x%x%x)") or ""):lower()]
  local n2, _, q2, _, _, _, _, _, _, icon = call(GetItemInfo, link or id)
  return id, n2 or name, q2 or q, icon
end

local function pattern(fmt)
  if type(fmt) ~= "string" then return nil end
  fmt = fmt:gsub("%%%d%$", "%%")                       -- positional "%1$s" -> "%s"
  fmt = fmt:gsub("([%(%)%.%+%-%*%?%[%]%^%$])", "%%%1")  -- escape magic characters
  fmt = fmt:gsub("%%s", "(.+)"):gsub("%%d", "(%%d+)")
  return "^" .. fmt .. "$"
end
-- The client's own locale strings (LOOT_ITEM etc.), so any language parses.
local function parseLoot(msg)
  if ns.unusable(msg) or type(msg) ~= "string" then return end
  local me = call(UnitName, "player")
  for _, p in ipairs({ { LOOT_ITEM_MULTIPLE, false }, { LOOT_ITEM, false }, { LOOT_ITEM_SELF_MULTIPLE, true }, { LOOT_ITEM_SELF, true } }) do
    local pat = pattern(p[1])
    if pat then
      if p[2] then
        local link = msg:match(pat)
        if link then return me, link end
      else
        local who, link = msg:match(pat)
        if who and link then return who, link end
      end
    end
  end
end
loot.parseLoot = parseLoot
function loot.parseRoll(msg)
  if ns.unusable(msg) or type(msg) ~= "string" then return nil end
  local pat = pattern(RANDOM_ROLL_RESULT)
  if not pat then return nil end
  local who, roll, lo, hi = msg:match(pat)
  if who then return who, tonumber(roll), tonumber(lo), tonumber(hi) end
end

local function activeRow(s)
  if not s then return nil end
  for i = #s.rows, 1, -1 do
    local r = s.rows[i]
    if not r.winner and not r.gone and now() - (r.at or 0) < 600 then return r end
  end
end

local function award(s, who, link)
  local id, name, q, icon = itemInfo(link)
  if not id or (q or 0) < QUALITY_MIN then return end
  local guid, _, short = loot.member(who)
  local r
  for i = #s.rows, 1, -1 do
    local x = s.rows[i]
    if x.item == id and not x.gone and now() - (x.at or 0) < 600 then
      if not x.winner then r = x break end
      if x.winner == guid and now() - (x.at or 0) < 60 then return end -- the same line twice
    end
  end
  if r then
    if not r.edited then r.winner, r.wname = guid, short end
  else
    r = loot.addRow({ item = id, name = name, quality = q, icon = icon, winner = guid, wname = short })
  end
  if not r.rolls[1] then
    for _, x in ipairs(recentRolls) do if now() - x.at < ROLL_WINDOW then r.rolls[#r.rolls + 1] = x end end
  end
  recentRolls = {} -- rolls heard before this award belong to it, not to the next item
  if not r.method and not r.edited then r.method, r.roll = methodFromRolls(r) end
  changed()
  if loot.toastEnabled() then
    local text = ("%s receives %s · %s"):format(short or "?", name and ("[" .. name .. "]") or "an item", r.boss or "")
    for _, fn in ipairs(loot.onToast) do pcall(fn, text, r) end
  end
end

ns.on("PLAYER_ENTERING_WORLD", function() loot.syncPlace() end)
ns.on("ENCOUNTER_START", function() inEncounter = true end)
ns.on("ENCOUNTER_END", function(enc, name, _, _, success)
  inEncounter = false
  if success == 1 or success == true then
    lastBoss = { name = name, enc = tonumber(enc), at = now() }
    -- Only inside a raid instance (IsInRaid is also true in the open world, and must not start a list there).
    if loot.inRaidInstance() and not session() then loot.start(false) end
    local s = session()
    if s then s.bosses = (s.bosses or 0) + 1 changed() end
  end
end)
function loot.inEncounter() return inEncounter end
function loot.slotRow(slot) if lootOpen and not givenSlot[slot] then return slotRow[slot] end end

ns.on("LOOT_OPENED", function()
  lootOpen = true
  slotRow, givenSlot = {}, {}
  local s = session()
  if not (s and loot.isML()) then changed() return end
  for slot = 1, call(GetNumLootItems) or 0 do
    local link = call(GetLootSlotLink, slot)
    local _, _, _, _, q = call(GetLootSlotInfo, slot)
    local id, name, q2, icon = itemInfo(link)
    q = q or q2
    if id and (q or 0) >= QUALITY_MIN then
      local src = call(GetLootSourceInfo, slot)
      local key = (src or (lastBoss and lastBoss.name) or "") .. ":" .. id .. ":" .. slot
      s.seen = s.seen or {}
      local k = s.seen[key]
      if not (k and loot.row(k, s)) then
        local r = loot.addRow({ item = id, name = name, quality = q, icon = icon })
        s.seen[key] = r.k
        k = r.k
      end
      slotRow[slot] = k
    end
  end
  changed()
end)
ns.on("LOOT_SLOT_CLEARED", function(slot) if slotRow[slot] then givenSlot[slot] = true changed() end end)
ns.on("LOOT_CLOSED", function() lootOpen = false changed() end)
ns.on("CHAT_MSG_LOOT", function(msg)
  local s = session()
  if not s or ns.unusable(msg) or type(msg) ~= "string" then return end
  local who, link = parseLoot(msg)
  if who and link then award(s, who, link) end
end)
ns.on("CHAT_MSG_SYSTEM", function(msg)
  if ns.unusable(msg) or type(msg) ~= "string" then return end
  local who, roll, lo, hi = loot.parseRoll(msg)
  if not who then return end
  if ns.ml and ns.ml.onRoll(who, roll, lo, hi) then return end -- a roll for the master looter's open prompt
  local guid = loot.member(who)
  local x = { name = who, guid = guid, roll = roll, min = lo, max = hi, at = now(), kind = rollKind(hi) }
  local r = activeRow(session())
  if r then
    -- An item waiting for a winner (the master looter's loot window): the roll is for it.
    for _, y in ipairs(r.rolls) do if y.name == who then return end end -- the first roll counts
    r.rolls[#r.rolls + 1] = x
    changed()
    return
  end
  local keep = {}
  for _, y in ipairs(recentRolls) do
    if now() - y.at < ROLL_WINDOW then
      if y.name == who then return end
      keep[#keep + 1] = y
    end
  end
  keep[#keep + 1] = x
  recentRolls = keep
end)

-- Rolls heard for a row, best first within each kind (MS before OS).
function loot.rollsFor(k)
  local r = loot.row(k)
  local out = {}
  for _, x in ipairs((r and r.rolls) or {}) do out[#out + 1] = x end
  local order = { MS = 1, OS = 2 }
  table.sort(out, function(a, b)
    local oa, ob = order[a.kind] or 3, order[b.kind] or 3
    if oa ~= ob then return oa < ob end
    return (a.roll or 0) > (b.roll or 0)
  end)
  return out
end

-- ---------- master-loot popup (frame e) ----------
-- The first item still in the loot window (its fields at the top level) and every such item in `items` (mockup e lists them all).
function loot.popupState()
  if not lootOpen or not loot.isML() then return nil end
  local items = {}
  for slot = 1, call(GetNumLootItems) or 0 do
    local k = slotRow[slot]
    local r = k and not givenSlot[slot] and loot.row(k)
    if r then
      local cands = {}
      for i = 1, 40 do
        local n = call(GetMasterLootCandidate, slot, i)
        if n then local g, c = loot.member(n) cands[#cands + 1] = { name = n, guid = g, class = c, index = i } end
      end
      items[#items + 1] = { slot = slot, k = k, item = r.item, name = r.name, quality = r.quality, icon = r.icon, candidates = cands,
        rolls = loot.rollsFor(k), winner = r.winner, wname = r.wname, method = r.method }
    end
  end
  if not items[1] then return nil end
  local st = {}
  for key, v in pairs(items[1]) do st[key] = v end
  st.items = items
  return st
end
-- Roll: ask the raid to roll with the guild's convention (Q5).
function loot.announce(slot)
  local link = call(GetLootSlotLink, slot)
  local msg = ("Roll for %s: /roll %d main spec, /roll %d off spec"):format(link or "this item", ROLL_MAIN, ROLL_OFF)
  if SendChatMessage then pcall(SendChatMessage, msg, call(IsInRaid) and "RAID" or "PARTY") end
  return msg
end
function loot.give(slot, name)
  for i = 1, 40 do
    if call(GetMasterLootCandidate, slot, i) == name then
      call(GiveMasterLoot, slot, i)
      local k = slotRow[slot]
      if k then
        local guid = loot.member(name)
        local r = loot.row(k)
        if r and not r.winner then r.winner, r.wname = guid, name:match("^([^%-]+)") or name end
        if r and not r.method then r.method = methodFromRolls(r) end
      end
      changed()
      return true
    end
  end
  return false
end
-- Bank / DE (frame e): set the row's method; the item then goes to the banker or enchanter with Give.
function loot.markMethod(slot, method)
  local r = slotRow[slot] and loot.row(slotRow[slot])
  if r then r.method = method r.ed = math.max(now(), r.at or 0) changed() return true end
  return false
end
