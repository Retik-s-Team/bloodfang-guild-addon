-- Loot tracker (contract/SPEC.md 3.6, mockups d1-d3 and e). Only the master looter records, and only in a scheduled guild
-- raid (loot.gate, owner decision Dec 15 2026: a pug or any other group records nothing and queues nothing for upload).
-- The master looter, the raid leader or an officer sends one signed `loot` v1 list per raid night (Q7/Q8). Rows come from
-- the loot window (master looter) and by hand; "X receives loot" chat lines only complete a row the window already made
-- (they never add one); rolls from "/roll" system lines; bosses from ENCOUNTER_END.
-- Every client call is guarded: a client without one of these APIs records less, never errors (mockup risk R1).
local _, ns = ...
local loot = {}
ns.loot = loot

local DEFAULT_QUALITY_MIN = 3 -- rare fallback when loot threshold can't be read (owner decision Dec 14 2026)
local MAX_ITEMS = 200      -- SPEC 3.6.1
local SESSION_GAP = 12 * 3600
local ROLL_WINDOW = 120
local BOSS_WINDOW = 180    -- seconds a recent ENCOUNTER_END applies when loot source can't be told
local LOOT_VERSION = 2     -- `loot` v2 (SPEC 3.8)
loot.VERSION = LOOT_VERSION
loot.onChange, loot.onToast = {}, {}
local lootOpen, inEncounter, lastBoss = false, false, nil
local slotRow, givenSlot, recentRolls = {}, {}, {}

-- Known UBRS bosses by creature ID (including non-ENCOUNTER_END bosses: Jed, Goraluk, Valthalak).
local BOSS_NPC = {
  [9816]  = { name = "Pyroguard Emberseer", enc = 276 },
  [10264] = { name = "Solakar Flamewreath", enc = 277 },
  [10899] = { name = "Goraluk Anvilcrack", enc = 10899 },
  [10429] = { name = "Warchief Rend Blackhand", enc = 278 },
  [10339] = { name = "Warchief Rend Blackhand", enc = 278 },
  [10430] = { name = "The Beast", enc = 279 },
  [10363] = { name = "General Drakkisath", enc = 280 },
  [10509] = { name = "Jed Runewatcher", enc = 10509 },
  [16042] = { name = "Lord Valthalak", enc = 16042 },
}

local function db() return ns.db() end
local function now() return GetServerTime() end
local function changed()
  for _, fn in ipairs(loot.onChange) do
    local ok, err = pcall(fn)
    if not ok and ns.ui and ns.ui.errors then ns.ui.errors[#ns.ui.errors + 1] = "loot.onChange: " .. tostring(err) end
  end
end
loot.changed = changed
local function pass(ok, ...) if ok then return ... end end
local function call(fn, ...) if type(fn) ~= "function" then return nil end return pass(pcall(fn, ...)) end
-- Client strings (unit names/GUIDs, loot sources, chat) can be secret on the Forever client; nil unless usable.
local function usable(v) return ns.usableStr(v) end
local function store() local d = db() d.loot = d.loot or { sessions = {} } d.loot.sessions = d.loot.sessions or {} return d.loot end

-- Minimum item quality to track: the group's loot threshold as reported by the client, else Rare (3) when the client
-- gives no usable number (a missing API or a secret value), so an unreadable threshold never records greens.
function loot.qualityMin()
  local th = ns.getLootThreshold and ns.getLootThreshold()
  if type(th) == "number" and not ns.unusable(th) and th >= 0 and th <= 5 then return th end
  return DEFAULT_QUALITY_MIN
end
-- True when quality is a known usable number below the group's current loot threshold. Unknown (nil) is not below.
function loot.belowThreshold(quality)
  return type(quality) == "number" and not ns.unusable(quality) and quality < loot.qualityMin()
end
local function rowQuality(r)
  if type(r) ~= "table" then return nil end
  if type(r.quality) == "number" and not ns.unusable(r.quality) then return r.quality end
  if r.item and ns.getItemInfo then
    local _, _, q = ns.getItemInfo(r.item)
    if type(q) == "number" and not ns.unusable(q) then return q end
  end
  return nil
end
-- True when a saved row's quality is known to be below the group's current loot threshold.
function loot.rowBelowThreshold(r)
  return loot.belowThreshold(rowQuality(r))
end

-- ---------- who is who ----------
function loot.isML()
  if ns.group and ns.group.masterLooter then
    local _, _, isMe = ns.group.masterLooter()
    return isMe == true
  end
  local method, party, raid = ns.getLootMethod()
  if method ~= "master" then return false end
  if type(raid) == "number" and not ns.unusable(raid) and raid > 0 then
    return call(UnitIsUnit, "raid" .. raid, "player") == true
  end
  return type(party) == "number" and not ns.unusable(party) and party == 0
end
function loot.isLeader() return call(UnitIsGroupLeader, "player") == true end

-- The recording rule (owner decision Dec 15 2026). The list is recorded only by the master looter (loot method Master
-- loot, the player as looter) while standing in the raid instance of a scheduled guild raid night that the addon has
-- synced from the site: the raid's instance is this instance and now is inside the night's window ([start - 1 h,
-- end + 4 h], SPEC 3.6.3, which is also "the same night"). Any other group (a pug, a raid with another looter, an
-- instance nothing is scheduled for) gets no session and no rows, so nothing is queued for upload.
-- Returns true, raid, event id; or false and why: "no-instance", "no-master", "not-ml" or "no-event".
function loot.gate()
  local name, mapId = loot.instanceInfo()
  if not name then return false, "no-instance" end
  -- The client's name for a map can differ from the site's (map 229 is "Blackrock Spire"): use the label the addon knows.
  name = loot.instanceLabel({ instance = name, mapId = mapId }) or name
  if ns.getLootMethod() ~= "master" then return false, "no-master" end
  if not loot.isML() then return false, "not-ml" end
  local raid, event = ns.feed.raidAt(now(), name, usable(call(UnitGUID, "player")), { instance = true })
  if not raid then return false, "no-event" end
  return true, raid, event
end
-- Why the tracker is off, in words for the Home tile and the Loot page (nil when there is nothing to say: recording, or
-- not in a raid instance). short: the one-line form for the tile.
local WHY = {
  ["no-master"] = { "Master loot is off, so nothing is recorded.", "Master loot isn't on" },
  ["not-ml"] = { "You're not the master looter, so nothing is recorded.", "You're not the master looter" },
  ["no-event"] = { "This isn't a scheduled guild raid, so nothing is recorded.", "This isn't a guild raid" },
}
function loot.gateText(why, short)
  local w = WHY[why or ""]
  return w and (short and w[2] or w[1]) or nil
end
function loot.notRecordingWhy()
  local ok, why = loot.gate()
  if ok then return nil end
  return loot.gateText(why), why
end
-- Record the player's ML / raid leader status on the session while in the raid, so sending still works after disbanding.
function loot.captureRole(s)
  if not s then return end
  local g = usable(call(UnitGUID, "player"))
  if not g then return end
  if loot.isML() then s.ml = g end
  if loot.isLeader() then s.leader = g end
end
-- Q7/Q8: the master looter, the raid leader or an officer (an `officer` feed section) sends and edits.
function loot.canSend(s)
  if loot.isML() then return true, "ml" end
  if loot.isLeader() then return true, "leader" end
  if ns.feed.isOfficer() then return true, "officer" end
  s = s or loot.current() or loot.sessions()[1]
  local g = usable(call(UnitGUID, "player"))
  if s and g then
    if s.ml == g then return true, "ml" end
    if s.leader == g then return true, "leader" end
  end
  return false
end
-- Q9: the loot toast is on for senders and off for everyone else unless Settings says otherwise.
function loot.toastEnabled()
  local t = db().settings.toast
  if t ~= nil then return t end
  return (loot.canSend())
end

-- Strip "-Realm" and NFC-normalize common Latin combining accents in winner names (contract/SPEC.md C4 / X4).
local NFC_MAP = {
  -- Combining grave (U+0300 = CC 80)
  ["A\204\128"] = "\195\128", ["E\204\128"] = "\195\136", ["I\204\128"] = "\195\140", ["O\204\128"] = "\195\146", ["U\204\128"] = "\195\153",
  ["a\204\128"] = "\195\160", ["e\204\128"] = "\195\168", ["i\204\128"] = "\195\172", ["o\204\128"] = "\195\178", ["u\204\128"] = "\195\185",
  -- Combining acute (U+0301 = CC 81)
  ["A\204\129"] = "\195\129", ["E\204\129"] = "\195\137", ["I\204\129"] = "\195\141", ["O\204\129"] = "\195\147", ["U\204\129"] = "\195\154", ["Y\204\129"] = "\195\157",
  ["a\204\129"] = "\195\161", ["e\204\129"] = "\195\169", ["i\204\129"] = "\195\173", ["o\204\129"] = "\195\179", ["u\204\129"] = "\195\186", ["y\204\129"] = "\195\189",
  -- Combining circumflex (U+0302 = CC 82)
  ["A\204\130"] = "\195\130", ["E\204\130"] = "\195\138", ["I\204\130"] = "\195\142", ["O\204\130"] = "\195\148", ["U\204\130"] = "\195\155",
  ["a\204\130"] = "\195\162", ["e\204\130"] = "\195\170", ["i\204\130"] = "\195\174", ["o\204\130"] = "\195\180", ["u\204\130"] = "\195\187",
  -- Combining tilde (U+0303 = CC 83)
  ["A\204\131"] = "\195\131", ["N\204\131"] = "\195\145", ["O\204\131"] = "\195\149",
  ["a\204\131"] = "\195\163", ["n\204\131"] = "\195\177", ["o\204\131"] = "\195\181",
  -- Combining diaeresis (U+0308 = CC 88)
  ["A\204\136"] = "\195\132", ["E\204\136"] = "\195\139", ["I\204\136"] = "\195\143", ["O\204\136"] = "\195\150", ["U\204\136"] = "\195\156",
  ["a\204\136"] = "\195\164", ["e\204\136"] = "\195\171", ["i\204\136"] = "\195\175", ["o\204\136"] = "\195\182", ["u\204\136"] = "\195\188", ["y\204\136"] = "\195\191",
  -- Combining ring above (U+030A = CC 8A)
  ["A\204\138"] = "\195\133", ["a\204\138"] = "\195\165",
  -- Combining cedilla (U+0327 = CC A7)
  ["C\204\167"] = "\195\135", ["c\204\167"] = "\195\167",
}
local function cleanWinnerName(name)
  if type(name) ~= "string" or ns.unusable(name) then return nil end
  local s = name:gsub("^%s+", ""):gsub("%s+$", "")
  s = s:match("^([^%-]+)") or s
  s = s:gsub("([A-Za-z]\204[\128-\191])", function(pair) return NFC_MAP[pair] or pair end)
  return s ~= "" and s or nil
end
loot.cleanWinnerName = cleanWinnerName

-- A raider's GUID and class by name: the group roster (raid or party) first, then the feed's linked characters.
function loot.member(name)
  name = usable(name)
  if not name then return nil end
  local short = cleanWinnerName(name) or name:match("^([^%-]+)") or name
  local low = (ns.nameKey and ns.nameKey(short)) or short:lower()
  local me = usable(call(UnitName, "player"))
  if me and ((ns.nameKey and ns.nameKey(me)) or (me:match("^([^%-]+)") or me):lower()) == low then
    local _, c = call(UnitClass, "player")
    return usable(call(UnitGUID, "player")), usable(c), me:match("^([^%-]+)") or me
  end
  if ns.group and ns.group.members then
    for _, m in ipairs(ns.group.members()) do
      if type(m.name) == "string" and ((ns.nameKey and ns.nameKey(m.name)) or m.name:lower()) == low then
        return m.guid, m.class, m.name
      end
    end
  end
  local c = ns.feed.charByName(short) or (low ~= short:lower() and ns.feed.charByName(low) or nil)
  if c then return c.guid, c.class, c.name end
  return nil, nil, short
end

-- Classic Era & Classic Forever raid instances. Used when GetInstanceInfo's type is missing, and to refuse continent
-- and zone names (GetInstanceInfo's first value is the current map even in the open world: "Kalimdor",
-- "Eastern Kingdoms"). A session is never labelled with those.
local RAID_MAP = {
  [409] = "Molten Core", [469] = "Blackwing Lair", [249] = "Onyxia's Lair", [309] = "Zul'Gurub",
  [509] = "Ruins of Ahn'Qiraj", [531] = "Temple of Ahn'Qiraj", [533] = "Naxxramas",
  [229] = "Upper Blackrock Spire",
}
local RAID_NAME = {
  -- Classic Forever raids (matched by instance name; no stable client map id is hard-coded here).
  ["Hyjal Summit"] = true,
  ["Barrow Deeps"] = true,
  ["The Barrow Deeps"] = true,
}
for id, n in pairs(RAID_MAP) do RAID_NAME[n] = id end

local function normInst(name)
  if type(name) ~= "string" or ns.unusable(name) then return nil end
  return name:gsub("\226\128\153", "'")
end
local function knownRaidName(name)
  local n = normInst(name)
  if not n or n == "" then return false end
  if RAID_NAME[n] ~= nil then return true end
  if ns.testRaids and ns.testRaids.enabled() and ns.testRaids.isTestInstanceName(n) then return true end
  if ns.feed and ns.feed.raids then
    local low = n:lower()
    for _, r in ipairs(ns.feed.raids()) do
      if type(r.instance) == "string" and normInst(r.instance):lower() == low then return true end
    end
  end
  return false
end

function loot.isRaidName(name) return knownRaidName(name) end

-- The raid instance the player is standing in, or nil in the open world. Never returns a continent or zone.
-- typ "raid" from GetInstanceInfo / IsInInstance, a known raid map id, or a known raid instance name.
function loot.instanceInfo()
  local name, typ, _, _, _, _, _, mapId = call(GetInstanceInfo)
  name = usable(name)
  local inInst, instType = call(IsInInstance)
  if ns.testRaids and ns.testRaids.enabled() then
    local tname, tmap = ns.testRaids.resolveInstance(name, typ, instType, mapId)
    if tname then return tname, tmap end
  end
  if typ == "raid" or instType == "raid" or (mapId and RAID_MAP[mapId]) or knownRaidName(name) then
    return name or RAID_MAP[mapId], mapId
  end
  return nil
end
function loot.inRaidInstance() return loot.instanceInfo() ~= nil end

-- A name safe to show on the Home card and the Loot page: the raid instance, never a continent or zone.
function loot.instanceLabel(s)
  if type(s) == "string" then return knownRaidName(s) and s or nil end
  if type(s) ~= "table" then return nil end
  if s.instance and knownRaidName(s.instance) then return s.instance end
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
  if ns.testRaids and ns.testRaids.enabled() and (mapId == 229 or s.mapId == 229) then
    if mapId and s.mapId and mapId ~= s.mapId then return false end
    return name ~= nil and s.instance ~= nil and s.instance == name
  end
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
  return name ~= nil and sameInstance(s, name, mapId) and (loot.gate())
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
  -- A continent or the open world is never a session: only a real raid instance, and only for the master looter in a
  -- scheduled guild raid (loot.gate). Returns nil and the gate's reason otherwise.
  local name, mapId = loot.instanceInfo()
  if not name then return nil, "no-instance" end
  local ok, raid, event = loot.gate()
  if not ok then return nil, raid end
  local have = loot.findTonight(name, mapId)
  if have then
    have.recording = true
    have.instance, have.mapId = name, mapId or have.mapId
    loot.captureRole(have)
    store().current = have.id
    changed()
    return have
  end
  local t = now()
  local s = { id = ns.randomHex(8), group = raid and raid.group, event = event, raid = raid and raid.name or name,
    instance = name, mapId = mapId, startedAt = t, recording = true, manual = manual and true or false, rows = {}, bosses = 0,
    recorder = usable(UnitGUID("player")), account = db().account }
  if mapId == 229 and ns.testRaids and ns.testRaids.enabled() and ns.testRaids.wingConfirmed() then s.wingLocked = true end
  loot.captureRole(s)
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
  local raid, event = ns.feed.raidAt(s.startedAt or now(), loot.instanceLabel(s) or s.instance, s.recorder or usable(call(UnitGUID, "player")))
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
  if ns.testRaids and ns.testRaids.enabled() then
    local _, _, _, _, _, _, _, rawMap = call(GetInstanceInfo)
    if rawMap ~= 229 then ns.testRaids.clearVisit() end
  end
  for id, s in pairs(L.sessions) do
    local ok = (s.mapId and RAID_MAP[s.mapId]) or knownRaidName(s.instance)
      or (ns.testRaids and ns.testRaids.enabled() and ns.testRaids.isTestMap(s.mapId))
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
  if name and loot.gate() then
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
-- Relabel or split a map-229 session (LBRS vs UBRS) when TestRaids detects a strong boss or subzone signal.
function loot.setInstanceWing(mapId, wing, lock)
  if not (ns.testRaids and ns.testRaids.enabled()) then return nil end
  local L = store()
  local s = loot.current()
  if s and s.mapId == mapId and sameNight(s) then
    if s.instance == wing then
      if lock then s.wingLocked = true end
      return s
    end
    if not s.wingLocked then
      local existing = loot.findTonight(wing, mapId)
      if existing and existing ~= s then
        for _, r in ipairs(s.rows or {}) do existing.rows[#existing.rows + 1] = r end
        existing.bosses = (existing.bosses or 0) + (s.bosses or 0)
        existing.recording = true
        if lock then existing.wingLocked = true end
        L.sessions[s.id] = nil
        L.current = existing.id
        changed()
        return existing
      end
      s.instance = wing
      if lock then s.wingLocked = true end
      local raid, event = ns.feed.raidAt(s.startedAt or now(), wing, s.recorder or usable(call(UnitGUID, "player")))
      if raid then
        s.group, s.event, s.raid = raid.group, event, raid.name
      else
        s.group, s.event, s.raid = nil, nil, wing
      end
      changed()
      return s
    elseif lock then
      s.recording = false
      L.current = nil
      local existing = loot.findTonight(wing, mapId)
      if existing then
        existing.recording = true
        existing.wingLocked = true
        L.current = existing.id
        changed()
        return existing
      end
      changed()
      return loot.start(false)
    end
  end
  return nil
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

local function freshBoss()
  if lastBoss and now() - (lastBoss.at or 0) <= BOSS_WINDOW then return lastBoss end
end
local function npcIdFromGuid(g)
  g = usable(g)
  if not g then return nil end
  local id = g:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)%-") or g:match("^Vehicle%-%d+%-%d+%-%d+%-%d+%-(%d+)%-")
  return tonumber(id)
end
local function unitNameForGuid(g)
  g = usable(g)
  if not g then return nil end
  for _, u in ipairs({ "target", "mouseover" }) do
    if usable(call(UnitGUID, u)) == g then
      local n = usable(call(UnitName, u))
      if n then return n end
    end
  end
end
-- Attribute a drop to a boss only when the loot source is that boss's corpse or a known boss NPC,
-- or the boss died moments ago and the source can't be told; otherwise record "Trash" with no enc.
local function bossForSource(src)
  -- A secret loot source can't be read: treat it as no source (the recent boss kill, if any, names the drop).
  src = usable(src)
  local npcId = npcIdFromGuid(src)
  if npcId and BOSS_NPC[npcId] then
    local b = BOSS_NPC[npcId]
    if ns.testRaids and ns.testRaids.enabled() then ns.testRaids.onNpcSeen(npcId) end
    if lastBoss and ((b.enc and lastBoss.enc == b.enc) or (lastBoss.name == b.name)) then lastBoss.src = src end
    return b.name, b.enc
  end
  if npcId and ns.testRaids and ns.testRaids.enabled() then
    local b = ns.testRaids.onNpcSeen(npcId)
    if b then
      if lastBoss and ((b.enc and lastBoss.enc == b.enc) or (lastBoss.name == b.name)) then lastBoss.src = src end
      return b.name, b.enc
    end
  end
  local lb = freshBoss()
  if src then
    if lastBoss and lastBoss.src and lastBoss.src == src then
      return lastBoss.name, lastBoss.enc
    end
    local uname = unitNameForGuid(src)
    if uname then
      if lb and lb.name and uname:lower() == lb.name:lower() then
        lb.src = src
        return lb.name, lb.enc
      end
      return "Trash", nil
    end
    if lastBoss and lastBoss.src and lastBoss.src ~= src then
      return "Trash", nil
    end
    if lb then
      lb.src = src
      return lb.name, lb.enc
    end
    return "Trash", nil
  end
  if ns.testRaids and ns.testRaids.enabled() then
    local tb, tg = ns.testRaids.targetBoss()
    if tb then
      if lastBoss and lastBoss.name == tb.name then lastBoss.src = lastBoss.src or tg end
      return tb.name, tb.enc
    end
  end
  if lb then return lb.name, lb.enc end
  return "Trash", nil
end

function loot.addRow(f)
  local q = f and f.quality
  if type(q) ~= "number" or ns.unusable(q) then q = nil end
  if q == nil and f and f.item and ns.getItemInfo then
    local _, _, q2 = ns.getItemInfo(f.item)
    if type(q2) == "number" and not ns.unusable(q2) then q = q2 end
  end
  if loot.belowThreshold(q) then return nil, "below-threshold" end
  -- Attach to tonight's list if there is one; never start a session in the open world.
  local s, why = session() or loot.current()
  if not s then s, why = loot.start(true) end
  if not s then return nil, why end
  local t = now()
  local lb = freshBoss()
  local boss = f.boss or (lb and lb.name) or "Trash"
  local enc = f.enc
  if enc == nil and f.boss == nil and lb then enc = lb.enc end
  local wname = cleanWinnerName(f.wname)
  local r = { k = ns.randomHex(8), boss = boss, enc = enc,
    item = f.item, name = f.name, quality = q, icon = f.icon, winner = f.winner, wname = wname, method = f.method, note = f.note,
    at = f.at or t, ed = f.at or t, rolls = {} }
  if r.winner == nil and r.wname then r.winner = loot.member(r.wname) end
  s.rows[#s.rows + 1] = r
  changed()
  return r
end

-- Edits from d2 (winner, method, note, boss). A changed winner on a row already sent carries `was` (SPEC 3.6.4 step 3).
function loot.edit(k, f)
  local r = loot.row(k)
  if not r then return nil, "row" end
  local cleanW = cleanWinnerName(f.wname)
  if cleanW and not f.winner then f.winner = loot.member(cleanW) end
  if f.winner ~= nil and f.winner ~= r.winner then
    if r.winner and r.sentAt and not r.was then r.was = r.winner end
    r.winner = f.winner
    local _, _, n = loot.member(cleanW)
    r.wname = cleanWinnerName(cleanW or n)
    if not r.wname then local c = ns.feed.linkedChar(f.winner) r.wname = c and cleanWinnerName(c.name) end
  elseif cleanW and cleanW ~= r.wname then
    r.wname = cleanW
  end
  if f.boss ~= nil and f.boss ~= r.boss then
    r.boss = f.boss
    r.enc = f.enc
  end
  if f.method ~= nil then r.method = f.method end
  if f.note ~= nil then r.note = f.note end
  r.ed = math.max(now(), r.at or 0)
  r.edited = true
  changed()
  return true
end
-- Deletes a saved list (a past raid, a test raid): its rows leave the saved variables and its upload leaves the outbox,
-- so nothing of it is sent later. Rows already accepted by the site stay on the site. Returns true, or nil and "none".
function loot.deleteSession(id)
  local L = store()
  local s = id and L.sessions[id]
  if not s then return nil, "none" end
  L.sessions[id] = nil
  if L.current == id then L.current = nil end
  ns.outbox.drop("loot:" .. id)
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
    if not r.gone and not loot.rowBelowThreshold(r) then
      rv.total = rv.total + 1
      local b = bosses[r.boss]
      if not b then b = { boss = r.boss, count = 0, winners = {} } bosses[r.boss] = b rv.byBoss[#rv.byBoss + 1] = b end
      b.count = b.count + 1
      if r.reason then rv.overrides[#rv.overrides + 1] = r end
      if r.winner or r.decision == "bank" or r.decision == "disenchant" then
        rv.withWinner = rv.withWinner + 1
        b.winners[#b.winners + 1] = r.wname or "?"
        if haveChars and r.winner and not ns.feed.linkedChar(r.winner) then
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
  if not loot.canSend(s) then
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
    if not loot.rowBelowThreshold(r) then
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
        local wn = cleanWinnerName(r.wname)
        if wn then e.wname = wn end
        if r.note and r.note ~= "" then e.note = r.note end
        if r.was then e.was = r.was end
        if r.gone then e.gone = true end
        items[#items + 1] = e
      end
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
  if not loot.canSend(s) then return nil, "perm" end
  loot.matchRaid(s)
  if not s.group then return nil, "no-raid" end
  local rv = loot.review(s)
  if rv.needsWinner > 0 then return nil, "needs-winner" end
  if rv.total == 0 and not s.sentAt then return nil, "empty" end
  loot.captureRole(s)
  local p = loot.payload(s)
  if #p.items == 0 then return nil, "empty" end
  local str, id = ns.exportAs(UnitGUID("player"), "loot", LOOT_VERSION, p)
  if not str then return nil, id end
  local t = now()
  ns.outbox.put("loot:" .. s.id, "loot", str, { label = ("Loot · %s, %s"):format(s.instance or s.raid or "Raid", date("%b %d", s.startedAt or t)),
    sub = ("%d items · ready %s"):format(#p.items, date("%H:%M", t)), group = s.group, id = id })
  for _, r in ipairs(s.rows) do
    if not loot.rowBelowThreshold(r) then r.sentAt, r.edited = t, false end
  end
  s.ready, s.sentAt = true, t
  changed()
  return true
end

-- ---------- client events ----------
local QCOLOR = { ["ff9d9d9d"] = 0, ["ffffffff"] = 1, ["ff1eff00"] = 2, ["ff0070dd"] = 3, ["ffa335ee"] = 4, ["ffff8000"] = 5 }
local function qualityFromLink(link)
  link = usable(link)
  if not link then return nil end
  return QCOLOR[(link:match("|c(%x%x%x%x%x%x%x%x)") or ""):lower()]
end
loot.qualityFromLink = qualityFromLink
local function itemInfo(link)
  link = usable(link)
  local id = tonumber(link and link:match("item:(%d+)"))
  local name = link and link:match("%[(.-)%]")
  local q = qualityFromLink(link)
  local n2, _, q2, _, _, _, _, _, _, icon = ns.getItemInfo(link or id)
  if type(n2) ~= "string" or ns.unusable(n2) or n2 == "" then n2 = nil end
  if type(q2) ~= "number" or ns.unusable(q2) then q2 = nil end
  if ns.unusable(icon) then icon = nil end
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
  local me = usable(call(UnitName, "player"))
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
    if not r.winner and not r.gone and not loot.rowBelowThreshold(r) and now() - (r.at or 0) < 600 then return r end
  end
end

-- A "X receives loot" chat line completes a row the master looter's loot window already made (the winner, the roll). It
-- never adds a row and never starts a list: chat lines also announce free-for-all and below-threshold drops and every
-- other raider's loot, which are not the master looter's to hand out.
local function award(s, who, link)
  local id, name, q, icon = itemInfo(link)
  if not s or not id or (q or 0) < loot.qualityMin() then return end
  loot.captureRole(s)
  local guid, _, short = loot.member(who)
  local t = now()
  -- Pass 1: match an existing decided/assigned row for this item (including after >=60s rolls,
  -- or winnerless bank/disenchant rows looted by the ML) without overwriting or duplicating it.
  for i = #s.rows, 1, -1 do
    local x = s.rows[i]
    local recent = math.max(x.ed or 0, x.at or 0)
    if x.item == id and not x.gone and not loot.rowBelowThreshold(x) and t - recent < 600 then
      if x.decision == "bank" or x.decision == "disenchant" then
        if (not x.winner or x.winner == guid) and (not x.looted or t - recent < 5) then
          x.looted = true
          return
        end
      elseif x.winner and x.winner == guid and (not x.looted or t - recent < 5) then
        x.looted = true
        return
      end
    end
  end
  -- Pass 2: fill an undecided row opened from the loot window.
  local r
  for i = #s.rows, 1, -1 do
    local x = s.rows[i]
    local recent = math.max(x.ed or 0, x.at or 0)
    if x.item == id and not x.gone and not loot.rowBelowThreshold(x) and not x.winner and not x.decision and t - recent < 600 then
      r = x
      break
    end
  end
  if not r then return end
  if not r.edited then r.winner, r.wname = guid, short end
  r.looted = true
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

-- Record a boss kill detected outside ENCOUNTER_END (BOSS_KILL in TestRaids.lua).
function loot.recordBossKill(name, enc, src)
  name, src = usable(name), usable(src)
  local t = now()
  local dup = lastBoss and lastBoss.countedAt and (t - lastBoss.countedAt) <= 10 and (
    (src and lastBoss.src and lastBoss.src == src) or
    (name and lastBoss.name and lastBoss.name:lower() == name:lower())
  )
  if dup then
    if src and not lastBoss.src then lastBoss.src = src end
    if enc and not lastBoss.enc then lastBoss.enc = enc end
    return
  end
  lastBoss = { name = name, enc = enc, at = t, src = src, countedAt = t }
  if loot.inRaidInstance() and not session() then loot.start(false) end
  local s = session()
  if s then s.bosses = (s.bosses or 0) + 1 changed() end
end

ns.on("PLAYER_ENTERING_WORLD", function() loot.syncPlace() end)
ns.on("PARTY_LOOT_METHOD_CHANGED", function() changed() end)
ns.on("ENCOUNTER_START", function() inEncounter = true end)
ns.on("ENCOUNTER_END", function(enc, name, _, _, success)
  inEncounter = false
  name = usable(name)
  if success == 1 or success == true then
    local t = now()
    local prev = lastBoss
    -- The target's GUID and name are secret for NPCs on the Forever client: only use them when readable.
    local tg = usable(call(UnitGUID, "target"))
    local tn = tg and usable(call(UnitName, "target"))
    local src = (tg and tn and name and tn:lower() == name:lower()) and tg or nil
    local dup = prev and prev.countedAt and (t - prev.countedAt) <= 10 and name and prev.name and prev.name:lower() == name:lower()
    lastBoss = { name = name, enc = tonumber(enc), at = t, src = src or (dup and prev.src) or nil, countedAt = t }
    if ns.testRaids and ns.testRaids.enabled() then
      ns.testRaids.onEncounterEnd(tonumber(enc), name, tg)
    end
    -- Only inside a raid instance (IsInRaid is also true in the open world, and must not start a list there).
    if loot.inRaidInstance() and not session() then loot.start(false) end
    local s = session()
    if s and not dup then s.bosses = (s.bosses or 0) + 1 changed() end
  end
end)
function loot.inEncounter() return inEncounter end
function loot.slotRow(slot)
  if not (lootOpen and not givenSlot[slot]) then return nil end
  local k = slotRow[slot]
  local r = k and loot.row(k)
  if r and not r.gone and not loot.rowBelowThreshold(r) then return k end
end

ns.on("LOOT_OPENED", function()
  lootOpen = true
  slotRow, givenSlot = {}, {}
  if not loot.gate() then changed() return end
  local s = session()
  local minQ = loot.qualityMin()
  local usedInOpen = {}
  for slot = 1, call(GetNumLootItems) or 0 do
    local link = usable(call(GetLootSlotLink, slot))
    local _, _, _, _, q = call(GetLootSlotInfo, slot)
    if type(q) ~= "number" or ns.unusable(q) then q = nil end
    local id, name, q2, icon = itemInfo(link)
    q = q or q2
    if id and (q or 0) >= minQ then
      local src = usable(call(GetLootSourceInfo, slot))
      if ns.testRaids and ns.testRaids.enabled() then
        local sid = npcIdFromGuid(src)
        if sid then ns.testRaids.onNpcSeen(sid) elseif src == nil then ns.testRaids.targetBoss() end
        s = session()
      end
      if not s then
        s = loot.start(false)
        if not s then break end
      end
      loot.captureRole(s)
      local boss, enc = bossForSource(src)
      local base = (src or boss or "") .. ":" .. id
      s.seen = s.seen or {}
      -- Reuse an existing unlooted row for this (source, item) regardless of shifting slot numbers.
      local k, idx = nil, 1
      while s.seen[base .. ":" .. idx] do
        local candK = s.seen[base .. ":" .. idx]
        local candR = not usedInOpen[candK] and loot.row(candK, s)
        if candR and not candR.gone and not candR.looted and not loot.rowBelowThreshold(candR) then
          if not candR.winner and not candR.decision then k = candK break end
          if not k then k = candK end
        end
        idx = idx + 1
      end
      if not k then
        local r = loot.addRow({ item = id, name = name, quality = q, icon = icon, boss = boss, enc = enc })
        if r then
          s.seen[base .. ":" .. idx] = r.k
          k = r.k
        end
      end
      if k then
        usedInOpen[k] = true
        slotRow[slot] = k
      end
    end
  end
  changed()
end)
ns.on("LOOT_SLOT_CLEARED", function(slot) if slotRow[slot] then givenSlot[slot] = true changed() end end)
ns.on("LOOT_CLOSED", function() lootOpen = false changed() end)
-- Display only: a raider (not recording) who has the loot toast on sees who got what in a scheduled guild raid. Nothing is
-- recorded, no list is started and nothing is queued for upload.
local function toastOnly(who, link)
  if not loot.toastEnabled() then return end
  local name = loot.instanceInfo()
  if not name or not ns.feed.raidAt(now(), name, usable(call(UnitGUID, "player")), { instance = true }) then return end
  local id, iname, q, icon = itemInfo(link)
  if not id or (q or 0) < loot.qualityMin() then return end
  local _, _, short = loot.member(who)
  local lb = freshBoss()
  local r = { item = id, name = iname, quality = q, icon = icon, wname = short, boss = lb and lb.name, display = true }
  local text = ("%s receives %s"):format(short or "?", iname and ("[" .. iname .. "]") or "an item")
  for _, fn in ipairs(loot.onToast) do pcall(fn, text, r) end
end
ns.on("CHAT_MSG_LOOT", function(msg)
  if not usable(msg) then return end
  local who, link = parseLoot(msg)
  if not (who and link) then return end
  local s = session()
  if s then award(s, who, link) else toastOnly(who, link) end
end)
local function nkey(name)
  if ns.nameKey then return ns.nameKey(name) end
  if type(name) ~= "string" then return nil end
  local first = name:match("^%s*([^%-%s]+)")
  return first and first:lower() or nil
end
local ROLL_RANK = { MS = 4, OS = 3, Roll = 2, Pass = 1 }
local function rollBetter(a, b)
  local ra, rb = ROLL_RANK[a and a.kind or ""] or 2, ROLL_RANK[b and b.kind or ""] or 2
  if ra ~= rb then return ra > rb end
  return (a and a.roll or 0) > (b and b.roll or 0)
end

ns.on("CHAT_MSG_SYSTEM", function(msg)
  if not usable(msg) then return end
  local who, roll, lo, hi = loot.parseRoll(msg)
  if not who then return end
  if ns.ml and ns.ml.onRoll(who, roll, lo, hi) then return end -- a roll for the master looter's open prompt
  local guid = loot.member(who)
  local x = { name = who, guid = guid, roll = roll, min = lo, max = hi, at = now(), kind = rollKind(hi) }
  local wk = nkey(who)
  local r = activeRow(session())
  if r then
    -- An item waiting for a winner (the master looter's loot window): the roll is for it.
    for i, y in ipairs(r.rolls) do
      local yk = nkey(y.name)
      if (wk and yk and wk == yk) or y.name == who then
        if y.kind == "Pass" and x.kind ~= "Pass" then
          r.rolls[i] = x
          changed()
        end
        return -- the first meaningful roll counts
      end
    end
    r.rolls[#r.rolls + 1] = x
    changed()
    return
  end
  local keep = {}
  for _, y in ipairs(recentRolls) do
    if now() - y.at < ROLL_WINDOW then
      local yk = nkey(y.name)
      if (wk and yk and wk == yk) or y.name == who then return end
      keep[#keep + 1] = y
    end
  end
  keep[#keep + 1] = x
  recentRolls = keep
end)

-- Rolls heard for a row, deduplicated by normalized character name (keeping meaningful roll over Pass / best roll),
-- best first within each kind (MS before OS).
function loot.rollsFor(k)
  local r = loot.row(k)
  local out, byKey = {}, {}
  for _, x in ipairs((r and r.rolls) or {}) do
    local key = nkey(x.name) or x.name
    local idx = key and byKey[key]
    if idx then
      if rollBetter(x, out[idx]) then out[idx] = x end
    else
      out[#out + 1] = x
      if key then byKey[key] = #out end
    end
  end
  local order = { MS = 1, OS = 2, Roll = 3, Pass = 4 }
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
    if r and not r.gone and not loot.rowBelowThreshold(r) then
      local cands = {}
      for i = 1, 40 do
        local n = usable(call(GetMasterLootCandidate, slot, i))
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
  local link = usable(call(GetLootSlotLink, slot))
  local msg = ("Roll for %s: /roll %d main spec, /roll %d off spec"):format(link or "this item", ROLL_MAIN, ROLL_OFF)
  ns.sendChat(msg, (ns.group and ns.group.chatChannel()) or (call(IsInRaid) and "RAID" or "PARTY"))
  return msg
end
function loot.give(slot, name)
  name = usable(name)
  local want = name and ((ns.nameKey and ns.nameKey(name)) or (name:match("^([^%-]+)") or name):lower()) or nil
  if not want or want == "" then return false end
  for i = 1, 40 do
    local cand = usable(call(GetMasterLootCandidate, slot, i))
    if cand and ((ns.nameKey and ns.nameKey(cand)) or (cand:match("^([^%-]+)") or cand):lower()) == want then
      call(GiveMasterLoot, slot, i)
      local k = slotRow[slot]
      if k then
        local guid = loot.member(cand)
        local r = loot.row(k)
        if r and not loot.rowBelowThreshold(r) then
          if not r.winner then r.winner, r.wname = guid, cleanWinnerName(cand) end
          if not r.method then r.method = methodFromRolls(r) end
        end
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
  if r and not loot.rowBelowThreshold(r) then r.method = method r.ed = math.max(now(), r.at or 0) changed() return true end
  return false
end
