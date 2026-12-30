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
local pendingSelfLoot, recentPendingSelf = {}, {}
local promoteSelfLoot, clearBagEntriesForSession, clearBagEntriesForRow, isSelfBagLootChat
local findLootCandidate, bumpPendingBagCounts, countItemInBags
local givingDirect, hadSelfLootInVisit, bagDecidedSeq, bagRecoverSeq = false, false, 0, 0
local recordKillForRecovery, recordCorpseDropsForRecovery, recordChatDropForRecovery
local onLootMethodChangedForRecovery, clearKillCountForSession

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
local function store()
  local d = db()
  d.loot = d.loot or { sessions = {}, bagQueue = {}, historyEdits = {}, recentKills = {}, recentDrops = {}, dismissedBag = {} }
  d.loot.sessions = d.loot.sessions or {}
  d.loot.bagQueue = d.loot.bagQueue or {}
  d.loot.historyEdits = d.loot.historyEdits or {}
  d.loot.recentKills = d.loot.recentKills or {}
  d.loot.recentDrops = d.loot.recentDrops or {}
  d.loot.dismissedBag = d.loot.dismissedBag or {}
  return d.loot
end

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
-- Scheduled guild raid check without requiring Master Loot (used to passively observe boss kills, drops, and
-- raid-member trades so loot received before switching to Master Loot can be queued once Master Loot is on).
local function scheduledRaid()
  local name, mapId = loot.instanceInfo()
  if not name then return nil, nil, nil, nil, "no-instance" end
  local label = loot.instanceLabel({ instance = name, mapId = mapId }) or name
  local raid, event = ns.feed.raidAt(now(), label, usable(call(UnitGUID, "player")), { instance = true })
  if not raid then return nil, nil, nil, nil, "no-event" end
  return raid, event, label, mapId
end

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
  s = s or loot.displaySession()
  local g = usable(call(UnitGUID, "player"))
  if s and g then
    if s.ml == g then return true, "ml" end
    if s.leader == g then return true, "leader" end
  end
  return false
end
-- Q9: the loot toast is on by default for everyone unless Settings turns it off.
function loot.toastEnabled()
  local t = db().settings.toast
  if t ~= nil then return t end
  return true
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

local function fullNameKey(name)
  if ns.fullNameKey then return ns.fullNameKey(name) end
  local s = usable(name)
  if not s then return nil end
  s = s:gsub("^%s+", ""):gsub("%s+$", "")
  s = s:match("^([^%-]+)") or s
  s = s:gsub("%s+$", "")
  return s ~= "" and s:lower() or nil
end

-- A raider's GUID and class by name: the group roster (raid or party) first, then the feed's linked characters.
-- Pass 1 matches full names (preserving spaces, stripping "-Realm"); Pass 2 allows a single-word given-name fallback
-- without colliding distinct space-separated names or falsely matching the player.
function loot.member(name)
  name = usable(name)
  if not name then return nil end
  local short = cleanWinnerName(name) or name:match("^([^%-]+)") or name
  local fkey = fullNameKey(short)
  local low = (ns.nameKey and ns.nameKey(short)) or short:lower()
  local me = usable(call(UnitName, "player"))
  local meFull = me and fullNameKey(me) or nil
  if meFull and fkey and meFull == fkey then
    local _, c = call(UnitClass, "player")
    return usable(call(UnitGUID, "player")), usable(c), cleanWinnerName(me) or me:match("^([^%-]+)") or me
  end
  local members = (ns.group and ns.group.members) and ns.group.members() or nil
  if members and fkey then
    for _, m in ipairs(members) do
      if type(m.name) == "string" and fullNameKey(m.name) == fkey then
        return m.guid, m.class, m.name
      end
    end
  end
  local c = ns.feed.charByName(short)
  if c then return c.guid, c.class, c.name end
  -- Pass 2: WoW Forever surname fallback when one side has no space and the match is unambiguous.
  if members and low then
    local nameHasSpace = fkey and fkey:find("%s") ~= nil
    local match, count = nil, 0
    for _, m in ipairs(members) do
      if type(m.name) == "string" then
        local mf = fullNameKey(m.name)
        local mHasSpace = mf and mf:find("%s") ~= nil
        local mLow = (ns.nameKey and ns.nameKey(m.name)) or m.name:lower()
        if mLow == low and not (nameHasSpace and mHasSpace) and mf ~= meFull then
          match = m
          count = count + 1
        end
      end
    end
    if count == 1 and match then return match.guid, match.class, match.name end
  end
  if low and low ~= (fkey or short:lower()) and (not meFull or meFull ~= low) then
    local c2 = ns.feed.charByName(low)
    if c2 then return c2.guid, c2.class, c2.name end
  end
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
      loot.matchRaid(s)
      loot.captureRole(s)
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
    item = f.item, name = f.name, quality = q, icon = f.icon, link = f.link, winner = f.winner, wname = wname, method = f.method, note = f.note,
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
    if r.wname and fullNameKey(cleanW) ~= fullNameKey(r.wname) then
      if r.winner and r.sentAt and not r.was then r.was = r.winner end
      r.winner = nil
    end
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
  if loot.onRowDecided then loot.onRowDecided(k) end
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
  if clearBagEntriesForSession then clearBagEntriesForSession(id) end
  if clearKillCountForSession then clearKillCountForSession(id) end
  ns.outbox.drop("loot:" .. id)
  changed()
  return true
end
function loot.remove(k)
  local r, s, i = loot.row(k)
  if not r then return nil end
  if r.sentAt then r.gone, r.edited, r.ed = true, true, math.max(now(), r.at or 0) else table.remove(s.rows, i) end
  if ns.ml and ns.ml.closePrompt then ns.ml.closePrompt(k) end
  if clearBagEntriesForRow then clearBagEntriesForRow(k) end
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
  s = s or loot.displaySession()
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
  s = s or loot.displaySession()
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
    if not loot.rowBelowThreshold(r) then r.sentAt, r.edited = math.max(t, r.ed or 0), false end
  end
  s.ready, s.sentAt = true, t
  changed()
  return true
end

-- Whether a loot session has unsent changes ("needs"), is waiting in the outbox ("ready"),
-- was accepted by the site with no newer changes ("uploaded"), or has nothing recorded ("empty").
function loot.readyState(s)
  s = s or loot.displaySession()
  if not s then return "empty" end
  local anyRow, unsent = false, false
  for _, r in ipairs(s.rows or {}) do
    if not loot.rowBelowThreshold(r) then
      if not r.gone then anyRow = true end
      if not r.sentAt then
        if not r.gone then unsent = true end
      elseif r.edited or (r.ed or 0) > r.sentAt then
        unsent = true
      end
    end
  end
  local e = ns.outbox and ns.outbox.get and ns.outbox.get("loot:" .. s.id)
  if not anyRow and not unsent then
    if s.ready and s.sentAt then
      if e and e.state == "Accepted" then return "uploaded" end
      if e and (e.state == "Refused" or e.state == "Conflict" or e.state == "Expired") then return "needs" end
      return "ready"
    end
    return "empty"
  end
  if unsent or not s.ready or not s.sentAt then return "needs" end
  if e and e.state == "Accepted" then return "uploaded" end
  if e and (e.state == "Refused" or e.state == "Conflict" or e.state == "Expired") then return "needs" end
  return "ready"
end

-- Whether a saved loot session still has un-uploaded work: not yet uploaded, waiting in the outbox,
-- refused/expired/conflict, has any item whose status is not "uploaded" (needs/pending/edited/refused),
-- or has unsent edits/removals after upload.
function loot.hasUnuploadedWork(s)
  if not s then return false end
  local rs = loot.readyState(s)
  if rs == "needs" or rs == "ready" then return true end
  for _, r in ipairs(s.rows or {}) do
    if not r.gone and not loot.rowBelowThreshold(r) then
      if loot.status(r, s) ~= "uploaded" then return true end
    end
  end
  return false
end

-- The session shown on Loot > This raid, Review & send, and the Home "Loot tracker" card:
-- while actively recording in a raid, always show the current raid; when not recording (or when
-- loot.current() is nil), only show the current/most-recent saved session if it still has un-uploaded
-- work. Saved sessions are never deleted here (History and "Saved on this PC" keep listing them).
function loot.displaySession()
  local cur = loot.current()
  if cur then
    if loot.isRecording(cur) or (cur.recording and loot.inRaidInstance()) then return cur end
    if loot.hasUnuploadedWork(cur) then return cur end
    return nil
  end
  local last = loot.sessions()[1]
  if last and loot.hasUnuploadedWork(last) then return last end
  return nil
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
  if not s or not id or (q or 0) < loot.qualityMin() then return false end
  if isSelfBagLootChat and isSelfBagLootChat(who, id, link) then return true end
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
          local was = x.looted
          x.looted = true
          if not was then changed() end
          return true
        end
      elseif x.winner and x.winner == guid and (not x.looted or t - recent < 5) then
        local was = x.looted
        x.looted = true
        if not was then changed() end
        return true
      end
    end
  end
  -- Pass 2: fill an undecided row opened from the loot window.
  local r
  for i = #s.rows, 1, -1 do
    local x = s.rows[i]
    local recent = math.max(x.ed or 0, x.at or 0)
    if x.item == id and not x.gone and not x.inBags and not loot.rowBelowThreshold(x) and not x.winner and not x.decision and t - recent < 600 then
      r = x
      break
    end
  end
  if not r then return false end
  if link and not r.link then r.link = link end
  if not r.edited then r.winner, r.wname = guid, short end
  r.looted = true
  if not r.rolls[1] then
    for _, x in ipairs(recentRolls) do if now() - x.at < ROLL_WINDOW then r.rolls[#r.rolls + 1] = x end end
  end
  recentRolls = {} -- rolls heard before this award belong to it, not to the next item
  if not r.method and not r.edited then r.method, r.roll = methodFromRolls(r) end
  if ns.ml and ns.ml.closePrompt then ns.ml.closePrompt(r.k) end
  changed()
  if loot.toastEnabled() then
    local text = ("%s receives %s · %s"):format(short or "?", name and ("[" .. name .. "]") or "an item", r.boss or "")
    for _, fn in ipairs(loot.onToast) do pcall(fn, text, r) end
  end
  return true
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
  if recordKillForRecovery then recordKillForRecovery(name, enc, src, s and s.id or nil) end
end

ns.on("PLAYER_ENTERING_WORLD", function() loot.syncPlace() end)
ns.on("PARTY_LOOT_METHOD_CHANGED", function()
  if onLootMethodChangedForRecovery then onLootMethodChangedForRecovery() end
  changed()
end)
ns.on("GROUP_ROSTER_UPDATE", function()
  if onLootMethodChangedForRecovery and onLootMethodChangedForRecovery() then changed() end
end)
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
    if recordKillForRecovery then recordKillForRecovery(name, tonumber(enc), src or (dup and prev.src) or nil, (s and not dup) and s.id or nil) end
  end
end)
function loot.inEncounter() return inEncounter end
function loot.isLootOpen() return lootOpen == true end
function loot.slotRow(slot)
  if not (lootOpen and not givenSlot[slot]) then return nil end
  local k = slotRow[slot]
  local r = k and loot.row(k)
  if r and not r.gone and not loot.rowBelowThreshold(r) then return k end
end
function loot.slotForRow(k)
  if not (lootOpen and k) then return nil end
  for slot, rk in pairs(slotRow) do
    if rk == k and not givenSlot[slot] then
      local r = loot.row(k)
      if r and not r.gone and not loot.rowBelowThreshold(r) then return slot end
    end
  end
end

ns.on("LOOT_OPENED", function()
  lootOpen = true
  hadSelfLootInVisit = false
  slotRow, givenSlot, pendingSelfLoot = {}, {}, {}
  if not loot.gate() then
    if recordCorpseDropsForRecovery then recordCorpseDropsForRecovery() end
    changed()
    return
  end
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
        local r = loot.addRow({ item = id, name = name, quality = q, icon = icon, link = link, boss = boss, enc = enc })
        if r then
          s.seen[base .. ":" .. idx] = r.k
          k = r.k
        end
      else
        local er = loot.row(k, s)
        if er and link and not er.link then er.link = link end
      end
      if k then
        usedInOpen[k] = true
        slotRow[slot] = k
      end
    end
  end
  changed()
end)
ns.on("LOOT_SLOT_CLEARED", function(slot)
  if pendingSelfLoot[slot] then
    local info = pendingSelfLoot[slot]
    pendingSelfLoot[slot] = nil
    givenSlot[slot] = true
    if promoteSelfLoot then promoteSelfLoot(info) end
    changed()
    return
  end
  -- Also handle LOOT_SLOT_CLEARED arriving right after LOOT_CLOSED (pendingSelfLoot moved to recentPendingSelf).
  local ct = GetTime and GetTime() or now()
  local matched, keep = nil, {}
  for _, info in ipairs(recentPendingSelf) do
    if ct - (info.closedAt or 0) <= 15 then
      if not matched and not info.supersededByGive and info.slot == slot then
        matched = info
      else
        keep[#keep + 1] = info
      end
    end
  end
  recentPendingSelf = keep
  if matched then
    givenSlot[slot] = true
    if promoteSelfLoot then promoteSelfLoot(matched) end
    changed()
    return
  end
  if slotRow[slot] then givenSlot[slot] = true changed() end
end)
ns.on("LOOT_CLOSED", function()
  local t = GetTime and GetTime() or now()
  for _, info in pairs(pendingSelfLoot) do
    info.closedAt = t
    recentPendingSelf[#recentPendingSelf + 1] = info
  end
  pendingSelfLoot = {}
  lootOpen = false
  changed()
end)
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
  local r = { item = id, name = iname, quality = q, icon = icon, link = link, wname = short, boss = lb and lb.name, display = true }
  local text = ("%s receives %s"):format(short or "?", iname and ("[" .. iname .. "]") or "an item")
  for _, fn in ipairs(loot.onToast) do pcall(fn, text, r) end
end
ns.on("CHAT_MSG_LOOT", function(msg)
  if not usable(msg) then return end
  local who, link = parseLoot(msg)
  if not (who and link) then
    -- Also recognize LOOT_ITEM_PUSHED_SELF(_MULTIPLE) solely for promoting an in-flight loot-to-self.
    local me = usable(call(UnitName, "player"))
    if me and isSelfBagLootChat then
      for _, fmt in ipairs({ LOOT_ITEM_PUSHED_SELF_MULTIPLE or false, LOOT_ITEM_PUSHED_SELF or false }) do
        local pat = fmt and pattern(fmt)
        local lnk = pat and msg:match(pat)
        if lnk then
          local pid = tonumber(lnk:match("item:(%d+)"))
          if pid and isSelfBagLootChat(me, pid, lnk) then return end
        end
      end
    end
    return
  end
  local pid = tonumber(link:match("item:(%d+)"))
  if pid and isSelfBagLootChat and isSelfBagLootChat(who, pid, link) then return end
  local s = session()
  local handled = s and award(s, who, link) or false
  if not s then toastOnly(who, link) end
  if not handled and recordChatDropForRecovery then recordChatDropForRecovery(who, link) end
end)
local function nkey(name)
  if ns.nameKey then return ns.nameKey(name) end
  if type(name) ~= "string" then return nil end
  local first = name:match("^%s*([^%-%s]+)")
  return first and first:lower() or nil
end
local function sameRollPerson(a, b)
  local fa, fb = fullNameKey(a), fullNameKey(b)
  if not fa or not fb then return a ~= nil and a == b end
  if fa == fb then return true end
  if fa:find("%s") and fb:find("%s") then return false end
  local na, nb = nkey(a), nkey(b)
  return na ~= nil and na == nb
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
  local r = activeRow(session())
  if r then
    -- An item waiting for a winner (the master looter's loot window): the roll is for it.
    for i, y in ipairs(r.rolls) do
      if sameRollPerson(y.name, who) then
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
      if sameRollPerson(y.name, who) then return end
      keep[#keep + 1] = y
    end
  end
  keep[#keep + 1] = x
  recentRolls = keep
end)

-- Rolls heard for a row, deduplicated by normalized character name (keeping meaningful roll over Pass / best roll),
-- best first within each kind (MS before OS). Preserves distinct space-separated names while deduplicating given+surname.
function loot.rollsFor(k)
  local r = loot.row(k)
  local out = {}
  for _, x in ipairs((r and r.rolls) or {}) do
    local idx
    for i, existing in ipairs(out) do
      if sameRollPerson(existing.name, x.name) then idx = i break end
    end
    if idx then
      if rollBetter(x, out[idx]) then out[idx] = x end
    else
      out[#out + 1] = x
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
      items[#items + 1] = { slot = slot, k = k, item = r.item, name = r.name, quality = r.quality, icon = r.icon, link = r.link, candidates = cands,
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
  if not name or not fullNameKey(name) then return false end
  local idx, cand
  if findLootCandidate then
    idx, cand = findLootCandidate(slot, name)
  else
    local want = fullNameKey(name)
    for i = 1, 40 do
      local c = usable(call(GetMasterLootCandidate, slot, i))
      if c and fullNameKey(c) == want then idx, cand = i, c break end
    end
  end
  if not idx then return false end
  if pendingSelfLoot[slot] then
    local info = pendingSelfLoot[slot]
    pendingSelfLoot[slot] = nil
    info.closedAt = GetTime and GetTime() or now()
    info.supersededByGive = true
    recentPendingSelf[#recentPendingSelf + 1] = info
  end
  givingDirect = true
  call(GiveMasterLoot, slot, idx)
  givingDirect = false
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
-- Bank / DE (frame e): set the row's method; the item then goes to the banker or enchanter with Give.
function loot.markMethod(slot, method)
  local r = slotRow[slot] and loot.row(slotRow[slot])
  if r and not loot.rowBelowThreshold(r) then r.method = method r.ed = math.max(now(), r.at or 0) changed() return true end
  return false
end

-- ---------- Master Looter loot-to-self, in-bag decision queue & auto-trade ----------
do
  local BOP_WINDOW = 2 * 3600 -- 2-hour Classic BoP raid trade window
  local BOSS_DROP_WINDOW = 600 -- 10-minute window after a boss kill for non-ML corpse/chat loot attribution
  local MAX_TRADE_SLOTS = 6
  local scanTip
  local tradeState = { open = false, partnerName = nil, partnerKey = nil, partnerGuid = nil, partnerInGroup = false,
    slotted = {}, manualSlotted = {}, incoming = {}, preIncomingCounts = {}, incomingDone = false,
    playerAccepted = false, targetAccepted = false, bothAccepted = false, completed = false, cancelled = false,
    statusText = nil, preTradeCounts = {} }
  local pendingBagVerify = nil
  local pendingIncomingVerify = nil
  local pendingRecoverNotify = nil
  local recentTradeIntent = nil
  local lastGateOk = false
  local markSeenInBags, reconcileBagQueue

  local function clock() return GetTime and GetTime() or now() end
  local function myName() return usable(call(UnitName, "player")) end
  local function myFullKey() local n = myName() return n and fullNameKey(n) or nil end
  local function myNameKey() local n = myName() return n and nkey(n) or nil end
  local function myGuid() return usable(call(UnitGUID, "player")) end
  local function bagList() return store().bagQueue end
  local function belongsToMe(e)
    if type(e) ~= "table" then return false end
    local g = myGuid()
    if not e.ownerGuid or not g then return true end
    return e.ownerGuid == g
  end
  local function isOtherGroupMember(candFullKey)
    if not candFullKey then return false end
    local myg = myGuid()
    if ns.group and ns.group.members then
      for _, m in ipairs(ns.group.members()) do
        if type(m.name) == "string" and fullNameKey(m.name) == candFullKey then
          local isMeUnit = m.unit and call(UnitIsUnit, m.unit, "player") == true
          local isMeGuid = myg and m.guid and m.guid == myg
          if not isMeUnit and not isMeGuid then return true end
        end
      end
    end
    return false
  end

  local function scanTooltipBoP(link)
    if not link or type(CreateFrame) ~= "function" then return nil end
    if not scanTip then
      local ok, tip = pcall(CreateFrame, "GameTooltip", (ns.name or "Addon") .. "BagScanTip", nil, "GameTooltipTemplate")
      if ok and tip and tip.SetOwner and tip.SetHyperlink and tip.NumLines then
        scanTip = tip
      else
        scanTip = false
      end
    end
    if not scanTip then return nil end
    local ok = pcall(function()
      scanTip:SetOwner(_G.WorldFrame or _G.UIParent, "ANCHOR_NONE")
      scanTip:ClearLines()
      scanTip:SetHyperlink(link)
    end)
    if not ok then return nil end
    local bopStr = usable(_G.ITEM_BIND_ON_PICKUP) or "Binds when picked up"
    local boeStr = usable(_G.ITEM_BIND_ON_EQUIP) or "Binds when equipped"
    local bouStr = usable(_G.ITEM_BIND_ON_USE) or "Binds when used"
    local tipName = scanTip.GetName and scanTip:GetName()
    local nLines = call(scanTip.NumLines, scanTip) or 0
    for i = 1, nLines do
      local fs = tipName and _G[tipName .. "TextLeft" .. i]
      local txt = fs and fs.GetText and usable(call(fs.GetText, fs))
      if txt then
        if txt == bopStr or txt:find(bopStr, 1, true) then return true end
        if txt == boeStr or txt == bouStr or txt:find(boeStr, 1, true) or txt:find(bouStr, 1, true) then return false end
      end
    end
    return nil
  end

  -- Detect BoP vs BoE/pattern/non-BoP cleanly: GetItemInfo bindType == 1, tooltip scan, then wishlist feed boe flag.
  function loot.detectIsBoP(link, itemId)
    local bind = select(14, ns.getItemInfo(link or itemId))
    if type(bind) == "number" and not ns.unusable(bind) then
      return bind == 1
    end
    local tipRes = scanTooltipBoP(link)
    if tipRes ~= nil then return tipRes end
    if itemId and ns.ml and ns.ml.isBoe then
      local boe = ns.ml.isBoe(itemId)
      if boe ~= nil then return boe == false end
    end
    return false
  end

  -- Resolve a candidate index on a loot slot preserving full names with spaces (stripping "-Realm" only).
  -- Pass 1: exact full-name match. Pass 2: unambiguous single-word-to-surname fallback when one side has no space.
  findLootCandidate = function(slot, name)
    local wantFull = fullNameKey(name)
    if not wantFull then return nil end
    local wantFirst = nkey(name)
    local wantHasSpace = wantFull:find("%s") ~= nil
    local fallbackIdx, fallbackCand, fallbackCount = nil, nil, 0
    for i = 1, 40 do
      local cand = usable(call(GetMasterLootCandidate, slot, i))
      if cand then
        local cf = fullNameKey(cand)
        if cf == wantFull then return i, cand end
        if wantFirst and nkey(cand) == wantFirst then
          local cHasSpace = cf and cf:find("%s") ~= nil
          if not (wantHasSpace and cHasSpace) then
            fallbackIdx, fallbackCand = i, cand
            fallbackCount = fallbackCount + 1
          end
        end
      end
    end
    if fallbackCount == 1 then return fallbackIdx, fallbackCand end
    return nil
  end

  -- Resolve the Master Looter's own candidate index on a loot slot, preserving full names with spaces (only stripping "-Realm").
  -- Falls back to a single-word given name match only when the player name has no space and the candidate is not another group member.
  function loot.selfCandidateIndex(slot)
    local myFull = myFullKey()
    if not myFull then return nil end
    local myFirst = myNameKey()
    local myHasSpace = myFull:find("%s") ~= nil
    local fallbackIdx, fallbackCand, fallbackCount = nil, nil, 0
    for i = 1, 40 do
      local cand = usable(call(GetMasterLootCandidate, slot, i))
      if cand then
        local cf = fullNameKey(cand)
        if cf == myFull then return i, cand end
        if not myHasSpace and myFirst and nkey(cand) == myFirst and not isOtherGroupMember(cf) then
          fallbackIdx, fallbackCand = i, cand
          fallbackCount = fallbackCount + 1
        end
      end
    end
    if fallbackCount == 1 then return fallbackIdx, fallbackCand end
    return nil
  end

  local function isSelfCandidateName(cand)
    local cf = fullNameKey(cand)
    local myFull = myFullKey()
    if not (cf and myFull) then return false end
    if cf == myFull then return true end
    if not myFull:find("%s") and nkey(cand) == myNameKey() and not isOtherGroupMember(cf) then return true end
    return false
  end

  local function formatDecisionLabel(r)
    if not r then return "Decided" end
    if r.overFrom or r.decision == "override" then return "Override" end
    local d = r.decision
    if d == "bank" or (not d and r.method == "BANK") then return "Bank" end
    if d == "disenchant" or (not d and r.method == "DE") then return "Disenchant" end
    if d == "council" or (not d and r.method == "COUNCIL") then return "Council" end
    if d == "rank-roll" then
      if r.roll and (r.tied or 0) > 1 then return ("Rank %d · Roll %d"):format(r.rank or 0, r.roll) end
      if r.directPassedFrom then return ("Rank %d"):format(r.rank or 0) end
      return ("Rank %d · only one"):format(r.rank or 0)
    elseif d == "ms-roll" then
      return r.roll and ("MS " .. r.roll) or "MS"
    elseif d == "os-roll" then
      return r.roll and ("OS " .. r.roll) or "OS"
    elseif r.method == "MS" or r.method == "OS" then
      return r.roll and (r.method .. " " .. r.roll) or r.method
    end
    return r.method or "Decided"
  end

  bumpPendingBagCounts = function(itemId)
    if not itemId then return end
    for _, info in pairs(pendingSelfLoot) do
      if info.item == itemId and type(info.preBagCount) == "number" then
        info.preBagCount = info.preBagCount + 1
      end
    end
    for _, info in ipairs(recentPendingSelf) do
      if info.item == itemId and type(info.preBagCount) == "number" then
        info.preBagCount = info.preBagCount + 1
      end
    end
  end

  promoteSelfLoot = function(info)
    if not info then return nil end
    local q = bagList()
    -- Idempotent: do not duplicate if this row was already promoted to the bag queue.
    if info.k then
      for _, e in ipairs(q) do
        if belongsToMe(e) and e.rowKey == info.k and (e.state ~= "traded" or (e.tradeMeta and e.tradeMeta.selfWon)) then
          local r = loot.row(info.k)
          if r and (r.decision or r.winner or r.wname) then loot.onRowDecided(info.k) end
          return e
        end
      end
    end
    local r = info.k and loot.row(info.k)
    local link = info.link or (r and r.link)
    local itemId = info.item or (r and r.item)
    local icon = info.icon or (r and r.icon)
    local entry = {
      id = ns.randomHex(8),
      rowKey = info.k,
      sessionId = info.sessionId,
      ownerGuid = myGuid(),
      itemLink = link,
      itemId = itemId,
      itemName = info.name or (r and r.name),
      texture = icon,
      icon = icon,
      quality = info.quality or (r and r.quality),
      bossName = info.boss or (r and r.boss) or "Loot",
      lootedAt = now(),
      isBoP = loot.detectIsBoP(link, itemId) and true or false,
      state = "pending",
      recipientName = nil,
      recipientClass = nil,
      destinationKind = nil,
      decisionLabel = nil,
      tradeMeta = {},
      seenInBags = (itemId and countItemInBags and countItemInBags(itemId) > 0) and true or false,
    }
    q[#q + 1] = entry
    bumpPendingBagCounts(itemId)
    if r then
      -- Mark held in ML bags awaiting decision; NEVER record ML as final winner.
      r.inBags = true
      r.bagEntryId = entry.id
      r.looted = true
      if link and not r.link then r.link = link end
      -- If the row was already decided while self-loot was in flight (e.g. winner picked on corpse popup or roll finished),
      -- transition immediately to "decided" (Ready to trade) or "traded" (self-won).
      if r.decision or r.winner or r.wname then
        loot.onRowDecided(info.k)
      end
    end
    return entry
  end

  isSelfBagLootChat = function(who, itemId, link)
    local myFull = myFullKey()
    local whoFull = fullNameKey(who)
    if not (myFull and whoFull and whoFull == myFull) then return false end
    -- 1. Pending self-loot on an open loot slot: promote now if CHAT_MSG_LOOT beat LOOT_SLOT_CLEARED.
    for slot, info in pairs(pendingSelfLoot) do
      if info.item == itemId then
        pendingSelfLoot[slot] = nil
        givenSlot[slot] = true
        if link and not info.link then info.link = link end
        promoteSelfLoot(info)
        changed()
        return true
      end
    end
    -- 2. Pending self-loot moved from LOOT_CLOSED (or superseded by a late Give on the corpse popup).
    local ct = clock()
    local keep, matched = {}, nil
    for _, info in ipairs(recentPendingSelf) do
      if ct - (info.closedAt or 0) <= 15 then
        if not matched and info.item == itemId then
          matched = info
        else
          keep[#keep + 1] = info
        end
      end
    end
    recentPendingSelf = keep
    if matched then
      if link and not matched.link then matched.link = link end
      promoteSelfLoot(matched)
      changed()
      return true
    end
    -- 3. Already promoted by LOOT_SLOT_CLEARED / BAG_UPDATE moments ago: suppress recording ML as winner.
    local t = now()
    for i = #bagList(), 1, -1 do
      local e = bagList()[i]
      if belongsToMe(e) and (e.state == "pending" or e.state == "decided") and e.itemId == itemId and t - (e.lootedAt or 0) <= 30 then
        if link and not e.itemLink then e.itemLink = link end
        return true
      end
    end
    return false
  end

  clearBagEntriesForRow = function(k)
    if not k then return end
    local q = bagList()
    for i = #q, 1, -1 do
      if q[i].rowKey == k then table.remove(q, i) end
    end
  end

  clearBagEntriesForSession = function(id)
    if not id then return end
    local q = bagList()
    for i = #q, 1, -1 do
      if q[i].sessionId == id then table.remove(q, i) end
    end
  end

  local function recordPendingSelfLoot(slot, r, sess, fromButton)
    local link = usable(call(GetLootSlotLink, slot)) or r.link
    local info = {
      slot = slot,
      k = r.k,
      item = r.item,
      link = link,
      name = r.name,
      quality = r.quality,
      icon = r.icon,
      boss = r.boss,
      at = now(),
      preBagCount = countItemInBags and countItemInBags(r.item) or 0,
      sessionId = sess and sess.id or nil,
    }
    pendingSelfLoot[slot] = info
    if fromButton then hadSelfLootInVisit = true end
    return info
  end

  -- Loot a single open-corpse slot to the Master Looter's own bags (awaiting decision).
  function loot.lootToSelf(slot)
    if not (lootOpen and not givenSlot[slot]) then return false, "slot" end
    local k = slotRow[slot]
    local r, sess = k and loot.row(k)
    if not r or r.gone or loot.rowBelowThreshold(r) then return false, "slot" end
    local idx = loot.selfCandidateIndex(slot)
    if not idx then return false, "candidate" end
    recordPendingSelfLoot(slot, r, sess, true)
    call(GiveMasterLoot, slot, idx)
    return true
  end

  -- Also track looting an undecided item to self via Blizzard's MasterLooterFrame (taint-safe post-hook).
  local giveHooked = false
  local function hookGiveMasterLoot()
    if giveHooked or type(_G.hooksecurefunc) ~= "function" or type(_G.GiveMasterLoot) ~= "function" then return end
    giveHooked = true
    pcall(_G.hooksecurefunc, "GiveMasterLoot", function(slot, idx)
      if givingDirect or pendingSelfLoot[slot] then return end
      if not (lootOpen and not givenSlot[slot]) then return end
      local k = slotRow[slot]
      local r, sess = k and loot.row(k)
      if not r or r.gone or loot.rowBelowThreshold(r) or r.decision or r.winner then return end
      local cand = usable(call(GetMasterLootCandidate, slot, idx))
      if cand and isSelfCandidateName(cand) then
        recordPendingSelfLoot(slot, r, sess, false)
      end
    end)
  end
  ns.on("PLAYER_LOGIN", hookGiveMasterLoot)
  ns.on("ADDON_LOADED", hookGiveMasterLoot)

  function loot.hadSelfLootInVisit() return hadSelfLootInVisit == true end
  function loot.clearSelfLootVisit() hadSelfLootInVisit = false end
  function loot.hasRecentPendingSelf()
    local ct = clock()
    for _, info in ipairs(recentPendingSelf) do
      if not info.supersededByGive and ct - (info.closedAt or 0) <= 15 then return true end
    end
    return false
  end
  function loot.bagDecidedSeq() return bagDecidedSeq end

  -- Loot all pending/qualifying undecided slots on the open corpse to the Master Looter's own bags.
  function loot.lootAllToSelf()
    if not (lootOpen and loot.isML()) then return 0 end
    local slots = {}
    for slot = 1, call(GetNumLootItems) or 0 do
      local k = slotRow[slot]
      local r = k and not givenSlot[slot] and loot.row(k)
      if r and not r.gone and not loot.rowBelowThreshold(r) and not r.decision and not r.winner then
        slots[#slots + 1] = slot
      end
    end
    local attempted = 0
    for _, slot in ipairs(slots) do
      if loot.lootToSelf(slot) then attempted = attempted + 1 end
    end
    return attempted
  end

  -- Query persisted bag-loot queue entries for the current character.
  -- stateFilter: nil (all), "active" ("pending"|"decided"), "pending", "decided", "traded".
  function loot.bagQueue(stateFilter)
    local out = {}
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) then
        local match = (stateFilter == nil)
          or (stateFilter == "active" and (e.state == "pending" or e.state == "decided"))
          or (e.state == stateFilter)
        if match then out[#out + 1] = e end
      end
    end
    return out
  end

  function loot.bagEntry(id)
    if not id then return nil end
    for _, e in ipairs(bagList()) do
      if e.id == id and belongsToMe(e) then return e end
    end
  end

  function loot.bagEntryForRow(k)
    if not k then return nil end
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and e.rowKey == k and (e.state == "pending" or e.state == "decided") then return e end
    end
  end

  function loot.bagCounts()
    local pending, decided = 0, 0
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) then
        if e.state == "pending" then pending = pending + 1
        elseif e.state == "decided" then decided = decided + 1 end
      end
    end
    return { total = pending + decided, pending = pending, decided = decided }
  end

  -- Seconds left in the 2-hour BoP trade window (0 when expired), or nil for non-BoP items.
  function loot.bagBoPTimeLeft(entry)
    if not (entry and entry.isBoP) then return nil end
    return math.max(0, (entry.lootedAt or 0) + BOP_WINDOW - now())
  end

  local function isSelfRecipient(recipGuid, recipName)
    local myg = myGuid()
    if recipGuid and myg then
      return recipGuid == myg
    end
    local rf = recipName and fullNameKey(recipName) or nil
    if not rf then return false end
    local myFull = myFullKey()
    if myFull and rf == myFull then return true end
    if ns.group and ns.group.members then
      for _, m in ipairs(ns.group.members()) do
        if type(m.name) == "string" and fullNameKey(m.name) == rf then
          if m.isMe or m.unit == "player" or (m.unit and call(UnitIsUnit, m.unit, "player") == true) or (myg and m.guid and m.guid == myg) then
            return true
          end
          return false
        end
      end
    end
    return false
  end

  -- Called whenever a loot row is decided or edited: updates any matching bag-queue entry.
  function loot.onRowDecided(k)
    if not k then return end
    local r = loot.row(k)
    if not r or not (r.decision or r.winner or r.wname) then return end
    if ns.ml and ns.ml.closePrompt then ns.ml.closePrompt(k) end
    local movedToDecided = false
    for _, e in ipairs(bagList()) do
      local editable = e.state ~= "traded" or (e.tradeMeta and e.tradeMeta.selfWon)
      if belongsToMe(e) and e.rowKey == k and editable then
        local destKind = "winner"
        if r.decision == "bank" or (not r.decision and r.method == "BANK") then destKind = "bank"
        elseif r.decision == "disenchant" or (not r.decision and r.method == "DE") then destKind = "disenchant" end
        local recipName = r.wname
        if not recipName and destKind == "bank" and ns.ml and ns.ml.banker then recipName = ns.ml.banker() end
        if not recipName and destKind == "disenchant" and ns.ml and ns.ml.enchanter then recipName = ns.ml.enchanter() end
        if not recipName and r.winner and ns.feed and ns.feed.linkedChar then
          local c = ns.feed.linkedChar(r.winner)
          recipName = c and c.name or nil
        end
        local recipGuid, recipClass
        if recipName then
          local mg, mc, mn = loot.member(recipName)
          recipGuid, recipClass = mg, mc
          recipName = cleanWinnerName(mn or recipName) or recipName
        end
        if not recipClass and r.winner and ns.feed and ns.feed.linkedChar then
          local c = ns.feed.linkedChar(r.winner)
          recipClass = c and c.class or nil
        end
        e.recipientName = recipName
        e.recipientClass = recipClass
        e.destinationKind = destKind
        e.decisionLabel = formatDecisionLabel(r)
        e.directNoAddon = r.directNoAddon or nil
        e.directPassedFrom = r.directPassedFrom or nil
        e.directPassedClass = r.directPassedClass or nil
        e.directPassedRank = r.directPassedRank or nil
        e.tradeMeta = e.tradeMeta or {}
        local sameRowWinner = (not recipName) or (not r.wname) or (fullNameKey(recipName) == fullNameKey(r.wname))
        local effGuid = recipGuid or (sameRowWinner and r.winner or nil)
        e.recipientGuid = effGuid
        local isSelf = isSelfRecipient(effGuid, recipName)
        if isSelf then
          e.state = "traded"
          e.tradeMeta.selfWon = true
          e.tradeMeta.completedAt = now()
        else
          local wasDecided = (e.state == "decided")
          e.state = "decided"
          e.tradeMeta.selfWon = nil
          if not wasDecided then movedToDecided = true end
        end
      end
    end
    if movedToDecided then bagDecidedSeq = bagDecidedSeq + 1 end
    if markSeenInBags then markSeenInBags() end
  end

  -- Group Ready-to-trade entries by recipient (preserving full names with spaces and order).
  function loot.readyToTradeGroups()
    local groups, byKey = {}, {}
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and e.state == "decided" then
        local rkey = e.recipientName and fullNameKey(e.recipientName) or ("__unassigned_" .. (e.destinationKind or "other"))
        local g = byKey[rkey]
        if not g then
          g = {
            key = rkey,
            recipientName = e.recipientName,
            recipientClass = e.recipientClass,
            destinationKinds = {},
            items = {},
          }
          byKey[rkey] = g
          groups[#groups + 1] = g
        end
        if e.recipientClass and not g.recipientClass then g.recipientClass = e.recipientClass end
        if e.destinationKind then g.destinationKinds[e.destinationKind] = true end
        g.items[#g.items + 1] = e
      end
    end
    return groups
  end

  -- Manual dismiss / mark-traded fallback so an item cannot get stuck.
  function loot.markBagTraded(entryId, reason)
    local e = loot.bagEntry(entryId)
    if not e then return false end
    e.state = "traded"
    e.tradeMeta = e.tradeMeta or {}
    e.tradeMeta.tradedAt = now()
    e.tradeMeta.manual = true
    e.tradeMeta.reason = reason or "manual"
    changed()
    return true
  end

  -- Resolve a recipient's group unit token (raid1..40 or party1..4), preserving full names with spaces.
  function loot.groupUnitFor(name)
    local wantFull = fullNameKey(name)
    if not wantFull then return nil end
    local wantFirst = nkey(name)
    local wantHasSpace = wantFull:find("%s") ~= nil
    local fallbackUnit, fallbackCount = nil, 0
    local function inspect(u, un)
      if not un then return false end
      local uf = fullNameKey(un)
      if uf == wantFull then return true end
      if wantFirst and nkey(un) == wantFirst then
        local uHasSpace = uf and uf:find("%s") ~= nil
        if not (wantHasSpace and uHasSpace) then
          fallbackUnit = u
          fallbackCount = fallbackCount + 1
        end
      end
      return false
    end
    if ns.group and ns.group.isInRaid and ns.group.isInRaid() then
      local n = (ns.group.size and ns.group.size()) or 0
      local limit = n > 0 and n or 40
      for i = 1, limit do
        local u = "raid" .. i
        local isMe = call(UnitIsUnit, u, "player")
        if isMe ~= true then
          local un = usable(call(UnitName, u))
          if not un and type(GetRaidRosterInfo) == "function" then
            un = usable(call(GetRaidRosterInfo, i))
          end
          if inspect(u, un) then return u end
        end
      end
    else
      for i = 1, 4 do
        local u = "party" .. i
        local un = usable(call(UnitName, u))
        if inspect(u, un) then return u end
      end
    end
    if fallbackCount == 1 then return fallbackUnit end
    return nil
  end

  local function isTradeWindowOpen()
    if tradeState.open then return true end
    local tf = _G.TradeFrame
    if tf and tf.IsShown then
      local ok, shown = pcall(tf.IsShown, tf)
      if ok and shown then return true end
    end
    return false
  end

  -- Range & state check for initiating trade with a recipient.
  function loot.tradeStatus(recipientName)
    if not recipientName or recipientName == "" then
      return { canTrade = false, reason = "no-recipient", text = "No recipient set" }
    end
    local unit = loot.groupUnitFor(recipientName)
    if isTradeWindowOpen() then
      if tradeState.partnerKey and tradeState.partnerKey == fullNameKey(recipientName) then
        return { canTrade = false, reason = "trading", unit = unit, text = "Trade open" }
      end
      return { canTrade = false, reason = "busy", unit = unit, text = "Another trade is open" }
    end
    if not unit then
      return { canTrade = false, reason = "range", text = "Out of range · move closer to trade" }
    end
    if type(UnitIsConnected) == "function" then
      local ok, conn = pcall(UnitIsConnected, unit)
      if ok and not ns.unusable(conn) and conn == false then
        return { canTrade = false, reason = "range", unit = unit, text = "Out of range · move closer to trade" }
      end
    end
    local inRange = false
    if type(CheckInteractDistance) == "function" then
      local ok, res = pcall(CheckInteractDistance, unit, 2)
      if ok and not ns.unusable(res) and res then inRange = true end
    end
    if not inRange then
      return { canTrade = false, reason = "range", unit = unit, text = "Out of range · move closer to trade" }
    end
    return { canTrade = true, unit = unit }
  end

  function loot.initiateTrade(recipientName)
    local st = loot.tradeStatus(recipientName)
    if not (st.canTrade and st.unit) then return false, st.reason end
    if type(InitiateTrade) ~= "function" then return false, "no-api" end
    recentTradeIntent = {
      name = recipientName,
      key = fullNameKey(recipientName),
      unit = st.unit,
      guid = usable(call(UnitGUID, st.unit)),
      at = clock(),
    }
    local ok = pcall(InitiateTrade, st.unit)
    return ok == true
  end

  -- Classic-compatible bag container shims (C_Container.* with Classic global fallbacks).
  local function getContainerNumSlots(bag)
    local fn = (C_Container and C_Container.GetContainerNumSlots) or GetContainerNumSlots
    if type(fn) ~= "function" then return 0 end
    local ok, n = pcall(fn, bag)
    if ok and type(n) == "number" and not ns.unusable(n) then return n end
    return 0
  end

  local function getContainerSlotData(bag, slot)
    local link, itemId, locked, count
    if C_Container and type(C_Container.GetContainerItemInfo) == "function" then
      local ok, info = pcall(C_Container.GetContainerItemInfo, bag, slot)
      if ok and type(info) == "table" then
        link = usable(info.hyperlink)
        itemId = (type(info.itemID) == "number" and not ns.unusable(info.itemID)) and info.itemID or nil
        locked = (not ns.unusable(info.isLocked)) and info.isLocked == true or false
        count = (type(info.stackCount) == "number" and not ns.unusable(info.stackCount)) and info.stackCount or 1
      end
    elseif type(GetContainerItemInfo) == "function" then
      local ok, _, c, l, _, _, _, lnk, _, _, iid = pcall(GetContainerItemInfo, bag, slot)
      if ok then
        link = usable(lnk)
        itemId = (type(iid) == "number" and not ns.unusable(iid)) and iid or nil
        locked = (not ns.unusable(l)) and l == true or false
        count = (type(c) == "number" and not ns.unusable(c)) and c or 1
      end
    end
    if not link then
      local lfn = (C_Container and C_Container.GetContainerItemLink) or GetContainerItemLink
      if type(lfn) == "function" then link = usable(call(lfn, bag, slot)) end
    end
    if not itemId and link then itemId = tonumber(link:match("item:(%d+)")) end
    if not link and not itemId then return nil end
    return { link = link, itemId = itemId, locked = locked, count = count or 1 }
  end

  local function pickupContainerItem(bag, slot)
    local fn = (C_Container and C_Container.PickupContainerItem) or PickupContainerItem
    if type(fn) ~= "function" then return false end
    return (pcall(fn, bag, slot)) == true
  end

  local function bagCount()
    return tonumber(_G.NUM_BAG_SLOTS) or 4
  end

  countItemInBags = function(targetItemId)
    if not targetItemId then return 0 end
    local total = 0
    for bag = 0, bagCount() do
      for slot = 1, getContainerNumSlots(bag) do
        local info = getContainerSlotData(bag, slot)
        if info and info.itemId == targetItemId then total = total + (info.count or 1) end
      end
    end
    return total
  end

  -- Find an unused, unlocked (bag, slot) holding the item; exact link match first, then itemId fallback.
  -- allowLocked: when true (read-only tooltip lookup), also match locked slots (e.g. items slotted in Trade).
  function loot.findBagSlotForItem(itemLink, itemId, usedSlots, allowLocked)
    usedSlots = usedSlots or {}
    local maxBag = bagCount()
    if itemLink then
      for bag = 0, maxBag do
        for slot = 1, getContainerNumSlots(bag) do
          local key = bag .. ":" .. slot
          if not usedSlots[key] then
            local info = getContainerSlotData(bag, slot)
            if info and (allowLocked or not info.locked) and info.link == itemLink then return bag, slot end
          end
        end
      end
    end
    if itemId then
      for bag = 0, maxBag do
        for slot = 1, getContainerNumSlots(bag) do
          local key = bag .. ":" .. slot
          if not usedSlots[key] then
            local info = getContainerSlotData(bag, slot)
            if info and (allowLocked or not info.locked) and info.itemId == itemId then return bag, slot end
          end
        end
      end
    end
    return nil
  end

  local function tradeSlotEmpty(tSlot)
    local lnk = usable(call(GetTradePlayerItemLink, tSlot))
    if lnk then return false end
    if type(GetTradePlayerItemInfo) == "function" then
      local name = usable(call(GetTradePlayerItemInfo, tSlot))
      if name then return false end
    end
    return true
  end

  local function totalBagSlots()
    local total = 0
    for bag = 0, bagCount() do
      total = total + getContainerNumSlots(bag)
    end
    return total
  end

  local function hasAnyItemInBags()
    for bag = 0, bagCount() do
      for slot = 1, getContainerNumSlots(bag) do
        if getContainerSlotData(bag, slot) then return true end
      end
    end
    return false
  end

  markSeenInBags = function()
    if totalBagSlots() == 0 then return end
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and (e.state == "pending" or e.state == "decided") and not e.seenInBags and e.itemId then
        if countItemInBags(e.itemId) > 0 then e.seenInBags = true end
      end
    end
  end

  -- Automatically clear bag-queue entries whose items have left the player's bags (traded, mailed, disenchanted, etc.).
  reconcileBagQueue = function()
    if tradeState.open then return false end
    if type(CursorHasItem) == "function" and call(CursorHasItem) == true then return false end
    if totalBagSlots() == 0 then return false end
    local byItem = {}
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and (e.state == "pending" or e.state == "decided") and e.itemId then
        byItem[e.itemId] = byItem[e.itemId] or {}
        byItem[e.itemId][#byItem[e.itemId] + 1] = e
      end
    end
    if next(byItem) == nil then return false end
    local anyInBags = nil
    local cleared = false
    local t = now()
    for itemId, entries in pairs(byItem) do
      local inBags = countItemInBags(itemId)
      if inBags > 0 then
        local seen = 0
        for _, e in ipairs(entries) do if e.seenInBags then seen = seen + 1 end end
        for _, e in ipairs(entries) do
          if seen >= inBags then break end
          if not e.seenInBags then e.seenInBags = true seen = seen + 1 end
        end
      end
      local seenDecided, seenPending, staleDecided = {}, {}, {}
      for _, e in ipairs(entries) do
        if e.seenInBags then
          if e.state == "decided" then seenDecided[#seenDecided + 1] = e
          else seenPending[#seenPending + 1] = e end
        elseif e.state == "decided" and inBags == 0 and (t - (e.lootedAt or 0)) >= 60 then
          staleDecided[#staleDecided + 1] = e
        end
      end
      local deficit = (#seenDecided + #seenPending) - inBags
      if deficit > 0 then
        for _, e in ipairs(seenDecided) do
          if deficit <= 0 then break end
          e.state = "traded"
          e.tradeMeta = e.tradeMeta or {}
          e.tradeMeta.tradedAt = t
          e.tradeMeta.reason = "left-bags"
          deficit = deficit - 1
          cleared = true
        end
        for _, e in ipairs(seenPending) do
          if deficit <= 0 then break end
          e.state = "traded"
          e.tradeMeta = e.tradeMeta or {}
          e.tradeMeta.tradedAt = t
          e.tradeMeta.reason = "left-bags"
          deficit = deficit - 1
          cleared = true
        end
      elseif #staleDecided > 0 then
        if anyInBags == nil then anyInBags = hasAnyItemInBags() end
        if anyInBags then
          for _, e in ipairs(staleDecided) do
            e.state = "traded"
            e.tradeMeta = e.tradeMeta or {}
            e.tradeMeta.tradedAt = t
            e.tradeMeta.reason = "left-bags"
            cleared = true
          end
        end
      end
    end
    if cleared then changed() end
    return cleared
  end

  local function finalizeSlottedTrade(slotted, partnerName)
    if not slotted or #slotted == 0 then return false end
    local any = false
    for _, item in ipairs(slotted) do
      local e = loot.bagEntry(item.entryId)
      if e and (e.state == "decided" or e.state == "pending") then
        e.state = "traded"
        e.tradeMeta = e.tradeMeta or {}
        e.tradeMeta.tradedAt = now()
        e.tradeMeta.tradedTo = partnerName or e.recipientName
        any = true
      end
    end
    tradeState.slotted = {}
    tradeState.manualSlotted = {}
    pendingBagVerify = nil
    if any then changed() end
    return any
  end

  local function combinedTradeSlotted()
    local out, seen = {}, {}
    for _, it in ipairs(tradeState.slotted or {}) do
      if it.entryId and not seen[it.entryId] then seen[it.entryId] = true out[#out + 1] = it end
    end
    for _, it in ipairs(tradeState.manualSlotted or {}) do
      if it.entryId and not seen[it.entryId] then seen[it.entryId] = true out[#out + 1] = it end
    end
    return out
  end

  -- Snapshot items currently placed in player trade slots 1..6 (handles manual drag-to-trade too).
  local function snapshotTradePlayerItems()
    if not tradeState.open or tradeState.completed or tradeState.cancelled then return end
    local usedEntry, usedTradeSlot = {}, {}
    for _, it in ipairs(tradeState.slotted or {}) do
      if it.entryId then usedEntry[it.entryId] = true end
      if it.tradeSlot and it.itemId then usedTradeSlot[it.tradeSlot] = it.itemId end
    end
    local manual = {}
    local pkey, pguid = tradeState.partnerKey, tradeState.partnerGuid
    for tSlot = 1, MAX_TRADE_SLOTS do
      local lnk = usable(call(GetTradePlayerItemLink, tSlot))
      local iid = lnk and tonumber(lnk:match("item:(%d+)")) or nil
      if iid and usedTradeSlot[tSlot] ~= iid then
        local chosen = nil
        -- Pass 1: decided entry matching this trade partner (exact link first, then itemId)
        for pass = 1, 2 do
          for _, e in ipairs(bagList()) do
            if belongsToMe(e) and e.state == "decided" and not usedEntry[e.id] then
              local partnerMatch = (pguid and e.recipientGuid and e.recipientGuid == pguid)
                or (pkey and e.recipientName and fullNameKey(e.recipientName) == pkey)
              local itemMatch = (pass == 1 and lnk and e.itemLink == lnk) or (pass == 2 and e.itemId == iid)
              if partnerMatch and itemMatch then chosen = e break end
            end
          end
          if chosen then break end
        end
        -- Pass 2: any other decided/pending entry matching this link/itemId (e.g. traded directly to someone else)
        if not chosen then
          for pass = 1, 2 do
            for _, e in ipairs(bagList()) do
              if belongsToMe(e) and (e.state == "decided" or e.state == "pending") and not usedEntry[e.id] then
                local itemMatch = (pass == 1 and lnk and e.itemLink == lnk) or (pass == 2 and e.itemId == iid)
                if itemMatch then chosen = e break end
              end
            end
            if chosen then break end
          end
        end
        if chosen then
          usedEntry[chosen.id] = true
          if tradeState.preTradeCounts[iid] == nil and totalBagSlots() > 0 then
            tradeState.preTradeCounts[iid] = countItemInBags(iid)
          end
          manual[#manual + 1] = {
            entryId = chosen.id,
            tradeSlot = tSlot,
            itemId = iid,
            itemLink = lnk,
          }
        end
      end
    end
    tradeState.manualSlotted = manual
  end

  local function itemsLeftBags(slotted, preCounts)
    if not (slotted and #slotted > 0 and preCounts) then return false end
    local needed = {}
    for _, it in ipairs(slotted) do
      if it.itemId then needed[it.itemId] = (needed[it.itemId] or 0) + 1 end
    end
    local checkedAny = false
    for itemId, need in pairs(needed) do
      local before = preCounts[itemId]
      if before and before > 0 then
        checkedAny = true
        if before - countItemInBags(itemId) < need then return false end
      end
    end
    return checkedAny
  end

  -- Resolve the trade partner's full name (handling WoW Forever where UnitName("npc") omits surnames or is secret).
  local function resolveTradePartner(rawName, npcGuid)
    local members = (ns.group and ns.group.members) and ns.group.members() or {}
    -- 1. UnitIsUnit("npc", unit) works even when unit names/GUIDs are secret or lack surnames.
    if type(UnitIsUnit) == "function" then
      for _, m in ipairs(members) do
        if m.unit and call(UnitIsUnit, "npc", m.unit) == true and type(m.name) == "string" then
          return m.name
        end
      end
    end
    -- 2. Exact GUID match against raid/party roster, decided bag entries, or recent Trade button intent.
    if npcGuid then
      for _, m in ipairs(members) do
        if m.guid and m.guid == npcGuid and type(m.name) == "string" then return m.name end
      end
      for _, e in ipairs(bagList()) do
        if belongsToMe(e) and e.state == "decided" and e.recipientGuid == npcGuid and e.recipientName then
          return e.recipientName
        end
      end
      if recentTradeIntent and (clock() - (recentTradeIntent.at or 0)) <= 15 and recentTradeIntent.guid == npcGuid and recentTradeIntent.name then
        return recentTradeIntent.name
      end
    end
    -- 3. Name matching: exact full name first; unambiguous given-name fallback when rawName has no space.
    local rf = rawName and fullNameKey(rawName)
    if rf then
      for _, e in ipairs(bagList()) do
        if belongsToMe(e) and e.state == "decided" and e.recipientName and fullNameKey(e.recipientName) == rf then
          return e.recipientName
        end
      end
      for _, m in ipairs(members) do
        if type(m.name) == "string" and fullNameKey(m.name) == rf then return m.name end
      end
      if not rf:find("%s") then
        local rfirst = nkey(rawName)
        if rfirst then
          if recentTradeIntent and (clock() - (recentTradeIntent.at or 0)) <= 15 and recentTradeIntent.name and nkey(recentTradeIntent.name) == rfirst then
            return recentTradeIntent.name
          end
          local seen, match, count = {}, nil, 0
          for _, e in ipairs(bagList()) do
            if belongsToMe(e) and e.state == "decided" and e.recipientName and nkey(e.recipientName) == rfirst then
              local ek = fullNameKey(e.recipientName)
              if ek and not seen[ek] then seen[ek] = true match = e.recipientName count = count + 1 end
            end
          end
          if count == 1 and match then return match end
          seen, match, count = {}, nil, 0
          for _, m in ipairs(members) do
            if type(m.name) == "string" and nkey(m.name) == rfirst then
              local mk = fullNameKey(m.name)
              if mk and not seen[mk] then seen[mk] = true match = m.name count = count + 1 end
            end
          end
          if count == 1 and match then return match end
        end
      end
      return cleanWinnerName(rawName) or rawName
    end
    return nil
  end

  local function autoSlotForPartner(partnerName, partnerGuid)
    local pkey = partnerName and fullNameKey(partnerName)
    if not pkey and not partnerGuid then return 0 end
    if type(CursorHasItem) == "function" and call(CursorHasItem) == true then return 0 end
    local matches = {}
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and e.state == "decided" then
        local byGuid = partnerGuid and e.recipientGuid and e.recipientGuid == partnerGuid
        local byName = pkey and e.recipientName and fullNameKey(e.recipientName) == pkey
        if byGuid or byName then matches[#matches + 1] = e end
      end
    end
    if #matches == 0 then return 0 end
    local usedBag, usedTrade, placed = {}, {}, {}
    local preCounts = {}
    for _, e in ipairs(matches) do
      if #placed >= MAX_TRADE_SLOTS then break end
      local bag, bSlot = loot.findBagSlotForItem(e.itemLink, e.itemId, usedBag)
      local tSlot = nil
      for s = 1, MAX_TRADE_SLOTS do
        if not usedTrade[s] and tradeSlotEmpty(s) then tSlot = s break end
      end
      if bag ~= nil and bSlot ~= nil and tSlot ~= nil then
        if e.itemId and preCounts[e.itemId] == nil then
          preCounts[e.itemId] = countItemInBags(e.itemId)
        end
        local ok1 = pickupContainerItem(bag, bSlot)
        local ok2 = ok1 and (type(ClickTradeButton) == "function") and (pcall(ClickTradeButton, tSlot) == true)
        local stuck = type(CursorHasItem) == "function" and call(CursorHasItem) == true
        if not ok1 or not ok2 or stuck then
          call(ClearCursor)
        else
          usedBag[bag .. ":" .. bSlot] = true
          usedTrade[tSlot] = true
          e.tradeMeta = e.tradeMeta or {}
          e.tradeMeta.lastSlottedAt = now()
          placed[#placed + 1] = {
            entryId = e.id,
            bag = bag,
            slot = bSlot,
            tradeSlot = tSlot,
            itemId = e.itemId,
            itemLink = e.itemLink,
          }
        end
      end
    end
    tradeState.slotted = placed
    tradeState.preTradeCounts = preCounts
    if #placed > 0 then
      local noun = #placed == 1 and "item" or "items"
      tradeState.statusText = ("Auto-placed %d %s in Trade · click Trade in WoW to finish"):format(#placed, noun)
    end
    return #placed
  end

  function loot.tradeState() return tradeState end
  function loot.clearTradeStatus() tradeState.statusText = nil changed() end

  local function readTradePartner()
    local raw = usable(call(UnitName, "npc"))
    local tfName = _G.TradeFrameRecipientNameText and _G.TradeFrameRecipientNameText.GetText
      and usable(call(_G.TradeFrameRecipientNameText.GetText, _G.TradeFrameRecipientNameText)) or nil
    if tfName and (not raw or (not raw:find("%s") and tfName:find("%s"))) then
      raw = tfName
    end
    local guid = usable(call(UnitGUID, "npc"))
    return resolveTradePartner(raw, guid), guid
  end

  local function isGroupPartner(partnerName, partnerGuid)
    local members = (ns.group and ns.group.members) and ns.group.members() or {}
    local myg = myGuid()
    if type(UnitIsUnit) == "function" then
      for _, m in ipairs(members) do
        if m.unit and not m.isMe and call(UnitIsUnit, "npc", m.unit) == true then return true end
      end
    end
    if partnerGuid then
      if myg and partnerGuid == myg then return false end
      for _, m in ipairs(members) do
        if not m.isMe and m.guid and m.guid == partnerGuid then return true end
      end
    end
    local pf = partnerName and fullNameKey(partnerName)
    if pf then
      local myf = myFullKey()
      if myf and pf == myf then return false end
      for _, m in ipairs(members) do
        if not m.isMe and type(m.name) == "string" and fullNameKey(m.name) == pf then return true end
      end
      if not pf:find("%s") then
        local pfirst = nkey(partnerName)
        if pfirst then
          local count = 0
          for _, m in ipairs(members) do
            if not m.isMe and type(m.name) == "string" and nkey(m.name) == pfirst then count = count + 1 end
          end
          if count == 1 then return true end
        end
      end
    end
    return false
  end

  local function isSelfOrGroupMember(who)
    local wf = who and fullNameKey(who)
    if not wf then return false, false end
    local myf = myFullKey()
    if myf and wf == myf then return true, true end
    local members = (ns.group and ns.group.members) and ns.group.members() or {}
    for _, m in ipairs(members) do
      if type(m.name) == "string" and fullNameKey(m.name) == wf then
        return true, m.isMe == true
      end
    end
    if not wf:find("%s") then
      local wfirst = nkey(who)
      if wfirst then
        local match, count = nil, 0
        for _, m in ipairs(members) do
          if type(m.name) == "string" and nkey(m.name) == wfirst then match, count = m, count + 1 end
        end
        if count == 1 and match then return true, match.isMe == true end
      end
    end
    return false, false
  end

  local function samePersonName(a, b)
    local fa, fb = fullNameKey(a), fullNameKey(b)
    if not fa or not fb then return false end
    if fa == fb then return true end
    if fa:find("%s") and fb:find("%s") then return false end
    local na, nb = nkey(a), nkey(b)
    return na ~= nil and na == nb
  end

  local function pruneRecoveryData()
    local L = store()
    local cutoff = now() - BOP_WINDOW
    local kills = {}
    for _, k in ipairs(L.recentKills or {}) do
      if type(k) == "table" and (k.at or 0) > cutoff then kills[#kills + 1] = k end
    end
    L.recentKills = kills
    local drops = {}
    for _, d in ipairs(L.recentDrops or {}) do
      if type(d) == "table" and (d.droppedAt or d.seenAt or 0) > cutoff then drops[#drops + 1] = d end
    end
    L.recentDrops = drops
    local dis = L.dismissedBag or {}
    for k, at in pairs(dis) do
      if type(at) ~= "number" or at <= cutoff then dis[k] = nil end
    end
    L.dismissedBag = dis
  end

  local function sameKillInstance(rec, instLabel, mapId)
    if type(rec) ~= "table" then return false end
    if mapId and rec.mapId and mapId == rec.mapId then
      if ns.testRaids and ns.testRaids.enabled() and mapId == 229 then
        return instLabel ~= nil and rec.instance ~= nil and rec.instance == instLabel
      end
      return true
    end
    if instLabel and rec.instance and rec.instance == instLabel then return true end
    return false
  end

  local function recentBossForInstance(maxAge, instLabel, mapId)
    pruneRecoveryData()
    if not instLabel and not mapId then
      local rawName, rawMap = loot.instanceInfo()
      if not rawName then return nil end
      instLabel = loot.instanceLabel({ instance = rawName, mapId = rawMap }) or rawName
      mapId = rawMap
    end
    local cutoff = now() - (maxAge or BOP_WINDOW)
    local kills = store().recentKills or {}
    for i = #kills, 1, -1 do
      local k = kills[i]
      if (k.at or 0) >= cutoff and sameKillInstance(k, instLabel, mapId) then
        return k
      end
    end
    return nil
  end

  clearKillCountForSession = function(sessId)
    if not sessId then return end
    for _, k in ipairs(store().recentKills or {}) do
      if k.countedInSession == sessId then k.countedInSession = nil end
    end
  end

  recordKillForRecovery = function(name, enc, src, countedSessId)
    local rawName, rawMap = loot.instanceInfo()
    if not rawName then return end
    pruneRecoveryData()
    local instLabel = usable(loot.instanceLabel({ instance = rawName, mapId = rawMap }) or rawName)
    name, src = usable(name), usable(src)
    local t = now()
    local kills = store().recentKills
    local prev = kills[#kills]
    if prev and (t - (prev.at or 0)) <= 10 and sameKillInstance(prev, instLabel, rawMap) and (
      (src and prev.src and prev.src == src) or
      (name and prev.name and prev.name:lower() == name:lower())
    ) then
      if src and not prev.src then prev.src = src end
      if enc and not prev.enc then prev.enc = tonumber(enc) end
      if countedSessId and not prev.countedInSession then prev.countedInSession = countedSessId end
      return
    end
    local method = ns.getLootMethod()
    kills[#kills + 1] = {
      id = ns.randomHex(6),
      name = name or "Boss",
      enc = tonumber(enc),
      at = t,
      src = src,
      instance = instLabel,
      mapId = rawMap,
      lootMethod = type(method) == "string" and method or nil,
      countedInSession = countedSessId,
    }
  end

  recordCorpseDropsForRecovery = function()
    local raid, _, instLabel, instMap = scheduledRaid()
    if not raid then return end
    pruneRecoveryData()
    local minQ = loot.qualityMin()
    local kill = recentBossForInstance(BOSS_DROP_WINDOW, instLabel, instMap)
    local drops = store().recentDrops
    local meG = myGuid()
    local slotCounts = {}
    for slot = 1, call(GetNumLootItems) or 0 do
      local link = usable(call(GetLootSlotLink, slot))
      local _, _, _, _, q = call(GetLootSlotInfo, slot)
      if type(q) ~= "number" or ns.unusable(q) then q = nil end
      local id, name, q2, icon = itemInfo(link)
      q = q or q2
      if id and (q or 0) >= minQ then
        local src = usable(call(GetLootSourceInfo, slot))
        local boss, enc = bossForSource(src)
        if boss == "Trash" and src == nil and kill then
          boss, enc = kill.name, kill.enc
        end
        if boss and boss ~= "Trash" then
          local base = (kill and kill.id or "") .. ":" .. (src or boss) .. ":" .. id
          slotCounts[base] = (slotCounts[base] or 0) + 1
          local ckey = base .. ":" .. slotCounts[base]
          local exists = false
          for _, d in ipairs(drops) do
            if d.corpseKey == ckey and belongsToMe(d) then
              if link and not d.link then d.link = link end
              exists = true
              break
            end
          end
          if not exists then
            local t = now()
            drops[#drops + 1] = {
              id = ns.randomHex(8),
              ownerGuid = meG,
              corpseKey = ckey,
              itemId = id,
              link = link,
              name = usable(name),
              quality = q,
              icon = not ns.unusable(icon) and icon or nil,
              boss = usable(boss) or "Boss",
              enc = tonumber(enc),
              killId = kill and kill.id or nil,
              instance = usable(instLabel),
              mapId = instMap,
              droppedAt = (kill and kill.at) or t,
              seenAt = t,
              isBoP = loot.detectIsBoP(link, id) and true or false,
              source = "corpse",
              inMyBags = false,
              consumed = false,
            }
          end
        end
      end
    end
  end

  recordChatDropForRecovery = function(who, link)
    local raid, _, instLabel, instMap = scheduledRaid()
    if not raid then return end
    local kill = recentBossForInstance(BOSS_DROP_WINDOW, instLabel, instMap)
    if not kill then return end
    -- Only observe drops when loot method is not Master Loot now, the player is not ML now, or the kill happened under non-ML.
    if loot.gate() and kill.lootMethod == "master" then return end
    local id, name, q, icon = itemInfo(link)
    if not id or (q or 0) < loot.qualityMin() then return end
    local inGroup, isSelf = isSelfOrGroupMember(who)
    if not inGroup then return end
    local guid, _, short = loot.member(who)
    local drops = store().recentDrops
    local t = now()
    -- Try to pair with an unclaimed corpse drop from the same kill.
    for _, d in ipairs(drops) do
      if belongsToMe(d) and not d.consumed and not d.dismissed and d.itemId == id and d.source == "corpse"
          and not d.looterName and (not d.killId or d.killId == kill.id) then
        d.looterName = cleanWinnerName(short or who)
        d.looterGuid = guid
        d.isSelf = isSelf
        d.inMyBags = isSelf and true or d.inMyBags
        d.lootedAt = t
        if link and not d.link then d.link = link end
        if isSelf then d.source = "self-loot" end
        if isSelf and loot.gate() then
          bagRecoverSeq = bagRecoverSeq + 1
          changed()
        end
        return
      end
    end
    drops[#drops + 1] = {
      id = ns.randomHex(8),
      ownerGuid = myGuid(),
      itemId = id,
      link = link,
      name = usable(name),
      quality = q,
      icon = not ns.unusable(icon) and icon or nil,
      boss = kill.name or "Boss",
      enc = kill.enc,
      killId = kill.id,
      instance = usable(instLabel),
      mapId = instMap,
      droppedAt = kill.at or t,
      lootedAt = t,
      seenAt = t,
      looterName = cleanWinnerName(short or who),
      looterGuid = guid,
      isSelf = isSelf,
      isBoP = loot.detectIsBoP(link, id) and true or false,
      source = isSelf and "self-loot" or "raid-loot",
      inMyBags = isSelf and true or false,
      consumed = false,
    }
    if isSelf and loot.gate() then
      bagRecoverSeq = bagRecoverSeq + 1
      changed()
    end
  end

  local function parseTradeTimeRemaining(str)
    if type(str) ~= "string" then return nil end
    local low = str:lower()
    local h = tonumber(low:match("(%d+)%s*h")) or 0
    local m = tonumber(low:match("(%d+)%s*m")) or 0
    local s = tonumber(low:match("(%d+)%s*s")) or 0
    local total = h * 3600 + m * 60 + s
    if total > 0 then return math.min(BOP_WINDOW, total) end
    if low:find("min") or low:find("sec") then return 60 end
    return nil
  end

  local function scanBagSlotTradeTimer(bag, slot)
    if not scanTip and type(CreateFrame) == "function" then
      local ok, tip = pcall(CreateFrame, "GameTooltip", (ns.name or "Addon") .. "BagScanTip", nil, "GameTooltipTemplate")
      if ok and tip and tip.SetOwner and tip.SetHyperlink and tip.NumLines then
        if tip.Hide then pcall(tip.Hide, tip) end
        scanTip = tip
      else
        scanTip = false
      end
    end
    if not (scanTip and scanTip.SetBagItem) then return nil, nil, nil end
    local ok = pcall(function()
      scanTip:SetOwner(_G.WorldFrame or _G.UIParent, "ANCHOR_NONE")
      scanTip:ClearLines()
      scanTip:SetBagItem(bag, slot)
    end)
    if not ok then
      if scanTip.Hide then pcall(scanTip.Hide, scanTip) end
      return nil, nil, nil
    end
    local tipName = scanTip.GetName and scanTip:GetName()
    local nLines = call(scanTip.NumLines, scanTip) or 0
    local bopStr = usable(_G.ITEM_BIND_ON_PICKUP) or "Binds when picked up"
    local rawTradeFmt = usable(_G.BIND_TRADE_TIME_REMAINING) or "You may trade this item with players that were also eligible to loot this item for the next %s."
    local tradePat = pattern(rawTradeFmt)
    local hasTimer, remSecs, isBoP = false, nil, nil
    for i = 1, nLines do
      local fs = tipName and _G[tipName .. "TextLeft" .. i]
      local txt = fs and fs.GetText and usable(call(fs.GetText, fs))
      if txt then
        local clean = txt:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("^%s+", ""):gsub("%s+$", "")
        if clean == bopStr or clean:find(bopStr, 1, true) then isBoP = true end
        local timePart = tradePat and clean:match(tradePat)
        if not timePart then
          timePart = clean:match("trade this item.-for the next%s+(.+)%.?$")
        end
        if timePart then
          hasTimer = true
          remSecs = parseTradeTimeRemaining(timePart)
        end
      end
    end
    if scanTip.Hide then pcall(scanTip.Hide, scanTip) end
    if hasTimer then return true, remSecs, isBoP end
    if nLines >= 2 then return false, nil, isBoP end
    return nil, nil, isBoP
  end

  local function snapshotTradeTargetItems()
    if not tradeState.open or tradeState.completed or tradeState.cancelled then return end
    if not tradeState.partnerName or not tradeState.partnerInGroup then
      local p2, g2 = readTradePartner()
      if p2 and not tradeState.partnerName then
        tradeState.partnerName = p2
        tradeState.partnerKey = fullNameKey(p2)
      end
      if g2 and not tradeState.partnerGuid then tradeState.partnerGuid = g2 end
      tradeState.partnerInGroup = isGroupPartner(tradeState.partnerName, tradeState.partnerGuid)
    end
    local items = {}
    for tSlot = 1, MAX_TRADE_SLOTS do
      local lnk = usable(call(GetTradeTargetItemLink, tSlot))
      local tName, tTex, tQty, tQual
      if type(GetTradeTargetItemInfo) == "function" then
        local n, tex, qty, qual = call(GetTradeTargetItemInfo, tSlot)
        tName = usable(n)
        if not ns.unusable(tex) then tTex = tex end
        if type(qty) == "number" and not ns.unusable(qty) then tQty = qty end
        if type(qual) == "number" and not ns.unusable(qual) then tQual = qual end
      end
      if lnk then
        local iid, nm, q, ic = itemInfo(lnk)
        if iid then
          if tradeState.preIncomingCounts[iid] == nil and totalBagSlots() > 0 then
            tradeState.preIncomingCounts[iid] = countItemInBags(iid)
          end
          items[#items + 1] = {
            tradeSlot = tSlot,
            itemId = iid,
            itemLink = lnk,
            name = nm or tName,
            quality = q or tQual,
            icon = ic or tTex,
            quantity = tQty or 1,
          }
        end
      end
    end
    tradeState.incoming = items
  end

  local function itemsEnteredBags(incoming, preCounts)
    if not (incoming and #incoming > 0 and preCounts) then return false end
    local needed = {}
    for _, it in ipairs(incoming) do
      if it.itemId then needed[it.itemId] = (needed[it.itemId] or 0) + 1 end
    end
    local checkedAny = false
    for itemId, need in pairs(needed) do
      local before = preCounts[itemId]
      if type(before) == "number" then
        checkedAny = true
        if countItemInBags(itemId) - before < need then return false end
      end
    end
    return checkedAny
  end

  local function findPartnerRowState(itemId, partnerName, partnerGuid)
    local s = loot.current()
    if not (s and type(s.rows) == "table") then return nil, false end
    local reclaimKey, hasDecided = nil, false
    for i = #s.rows, 1, -1 do
      local r = s.rows[i]
      if r.item == itemId and not r.gone and not r.inBags and not loot.rowBelowThreshold(r) then
        local samePartner = (partnerGuid and r.winner and r.winner == partnerGuid)
          or (partnerName and r.wname and samePersonName(r.wname, partnerName))
        if samePartner then
          if r.decision then
            hasDecided = true
          elseif not reclaimKey then
            reclaimKey = r.k
          end
        end
      end
    end
    return reclaimKey, hasDecided
  end

  local function finalizeIncomingTrade(incoming, partnerName, partnerGuid, partnerInGroup)
    if not (incoming and #incoming > 0 and partnerInGroup) then return false end
    local raid, _, instLabel, instMap = scheduledRaid()
    if not raid then return false end
    local kill = recentBossForInstance(BOP_WINDOW, instLabel, instMap)
    if not kill then return false end
    local minQ = loot.qualityMin()
    local drops = store().recentDrops
    local t = now()
    local addedAny = false
    local usedReclaim = {}
    for _, it in ipairs(incoming) do
      local q = it.quality
      if type(q) ~= "number" or ns.unusable(q) then
        local _, _, q2 = ns.getItemInfo(it.itemLink or it.itemId)
        if type(q2) == "number" and not ns.unusable(q2) then q = q2 end
      end
      if it.itemId and (q or 0) >= minQ and not loot.belowThreshold(q) then
        local reclaimKey, partnerDecided = findPartnerRowState(it.itemId, partnerName, partnerGuid)
        if reclaimKey and usedReclaim[reclaimKey] then reclaimKey = nil end
        -- First try to match an existing drop from this raid (preferring one looted by this trade partner).
        local matched = nil
        for pass = 1, 2 do
          for _, d in ipairs(drops) do
            if belongsToMe(d) and not d.consumed and not d.dismissed and not d.inMyBags
                and d.itemId == it.itemId and sameKillInstance(d, instLabel, instMap) then
              local looterMatch = (partnerGuid and d.looterGuid and d.looterGuid == partnerGuid)
                or (partnerName and d.looterName and samePersonName(d.looterName, partnerName))
              if (pass == 1 and looterMatch) or (pass == 2 and (not d.looterName or looterMatch or d.source == "corpse")) then
                matched = d
                break
              end
            end
          end
          if matched then break end
        end
        if matched then
          matched.inMyBags = true
          matched.tradedFrom = cleanWinnerName(partnerName)
          matched.tradedFromGuid = partnerGuid
          matched.tradedAt = t
          if it.itemLink then matched.link = it.itemLink end
          if it.name and not matched.name then matched.name = it.name end
          if q and not matched.quality then matched.quality = q end
          if it.icon and not matched.icon then matched.icon = it.icon end
          if reclaimKey and not matched.reclaimRowKey then
            matched.reclaimRowKey = reclaimKey
            usedReclaim[reclaimKey] = true
          end
          addedAny = true
        else
          -- No recorded drop: accept only BoP items traded from a raid member (guaranteed from a recent kill in this raid),
          -- and skip if this partner already has an explicitly ML-decided award for this item.
          local isBoP = loot.detectIsBoP(it.itemLink, it.itemId) == true
          if isBoP and not partnerDecided then
            if reclaimKey then usedReclaim[reclaimKey] = true end
            drops[#drops + 1] = {
              id = ns.randomHex(8),
              ownerGuid = myGuid(),
              itemId = it.itemId,
              link = it.itemLink,
              name = usable(it.name),
              quality = q,
              icon = not ns.unusable(it.icon) and it.icon or nil,
              boss = kill.name or "Boss",
              enc = kill.enc,
              killId = kill.id,
              instance = usable(instLabel),
              mapId = instMap,
              droppedAt = kill.at or t,
              tradedAt = t,
              seenAt = t,
              tradedFrom = cleanWinnerName(partnerName),
              tradedFromGuid = partnerGuid,
              isBoP = true,
              source = "traded-bop",
              inMyBags = true,
              consumed = false,
              reclaimRowKey = reclaimKey,
            }
            addedAny = true
          end
        end
      end
    end
    if addedAny then
      if loot.gate() then
        if #(loot.recoverableBagItems()) > 0 then
          pendingRecoverNotify = nil
          bagRecoverSeq = bagRecoverSeq + 1
        else
          pendingRecoverNotify = clock()
        end
      end
      changed()
    end
    return addedAny
  end

  local function formatTimeLeftShort(rem)
    if type(rem) ~= "number" or rem <= 0 then return nil end
    local h = math.floor(rem / 3600)
    local m = math.floor((rem % 3600) / 60)
    if h > 0 then return ("%dh %dm"):format(h, m) end
    return ("%dm"):format(math.max(1, m))
  end

  -- Eligible boss items currently in the player's bags from a recent kill (traded in from raid members, looted while
  -- not master loot, or holding a live BoP raid trade window timer) that are not already queued or decided.
  function loot.recoverableBagItems()
    local raid, _, instLabel, instMap = scheduledRaid()
    if not raid then return {} end
    pruneRecoveryData()
    if totalBagSlots() == 0 then return {} end

    -- Index every item currently in the player's bags.
    local bagSlots = {}
    for bag = 0, bagCount() do
      for slot = 1, getContainerNumSlots(bag) do
        local info = getContainerSlotData(bag, slot)
        if info and info.itemId then
          bagSlots[info.itemId] = bagSlots[info.itemId] or {}
          bagSlots[info.itemId][#bagSlots[info.itemId] + 1] = {
            bag = bag,
            slot = slot,
            link = info.link,
            itemId = info.itemId,
            count = info.count or 1,
          }
        end
      end
    end

    -- Subtract items already accounted for in active bagQueue or already awarded to the player in tonight's session.
    local reserved = {}
    local reservedRowKeys = {}
    for _, e in ipairs(bagList()) do
      if belongsToMe(e) and e.itemId then
        if e.state == "pending" or e.state == "decided" then
          reserved[e.itemId] = (reserved[e.itemId] or 0) + 1
          if e.rowKey then reservedRowKeys[e.rowKey] = true end
        elseif e.state == "traded" and e.tradeMeta and e.tradeMeta.selfWon then
          reserved[e.itemId] = (reserved[e.itemId] or 0) + 1
          if e.rowKey then reservedRowKeys[e.rowKey] = true end
        end
      end
    end
    local curSess = loot.findTonight(instLabel, instMap) or loot.current()
    local myg, myn = myGuid(), myName()
    if curSess and type(curSess.rows) == "table" then
      for _, r in ipairs(curSess.rows) do
        if r.item and not r.gone and not reservedRowKeys[r.k] and not loot.rowBelowThreshold(r) then
          local wonByMe = (myg and r.winner and r.winner == myg) or (myn and r.wname and samePersonName(r.wname, myn))
          if wonByMe then
            reserved[r.item] = (reserved[r.item] or 0) + 1
            reservedRowKeys[r.k] = true
          end
        end
      end
    end

    local availByItem = {}
    for itemId, slots in pairs(bagSlots) do
      local skip = reserved[itemId] or 0
      local list = {}
      for i = skip + 1, #slots do list[#list + 1] = slots[i] end
      if #list > 0 then availByItem[itemId] = list end
    end

    local t = now()
    local minQ = loot.qualityMin()
    local out = {}
    local consumedSlots = {}
    local dismissed = store().dismissedBag or {}

    local function takeBagSlot(itemId, wantLink, isBoP)
      local list = availByItem[itemId]
      if not list then return nil end
      -- Prefer exact link match, then any remaining slot for itemId, verifying BoP tradeability via tooltip when full tooltip exists.
      for pass = 1, 2 do
        for idx, sl in ipairs(list) do
          local key = sl.bag .. ":" .. sl.slot
          if not consumedSlots[key] and ((pass == 1 and wantLink and sl.link == wantLink) or pass == 2) then
            if isBoP then
              local hasTimer, remSecs, tipBoP = scanBagSlotTradeTimer(sl.bag, sl.slot)
              if hasTimer == false and tipBoP ~= false then
                -- Full bag tooltip confirms BoP with no trade window remaining: expired or permanently bound.
                sl._expired = true
              else
                return sl, key, hasTimer, remSecs
              end
            else
              return sl, key, nil, nil
            end
          end
        end
      end
      return nil
    end

    -- Pass 1: tracked non-ML drops and raid-member trades currently in the player's bags.
    for _, d in ipairs(store().recentDrops or {}) do
      if belongsToMe(d) and d.inMyBags and not d.consumed and not d.dismissed
          and sameKillInstance(d, instLabel, instMap) and d.itemId then
        local q = d.quality
        if type(q) ~= "number" or ns.unusable(q) then
          local _, _, q2 = ns.getItemInfo(d.link or d.itemId)
          if type(q2) == "number" and not ns.unusable(q2) then q = q2 end
        end
        -- Skip if reclaimRowKey already received an explicit ML decision.
        local reclaimValid = true
        if d.reclaimRowKey then
          local rr = loot.row(d.reclaimRowKey)
          if rr and (rr.decision or rr.gone or rr.inBags) then reclaimValid = false end
        end
        if reclaimValid and (q or 0) >= minQ and not loot.belowThreshold(q) then
          local isBoP = d.isBoP == true
          local sl, skey, hasTimer, remSecs = takeBagSlot(d.itemId, d.link, isBoP)
          if sl then
            local lootedAt = d.droppedAt or d.lootedAt or d.tradedAt or t
            local timeLeft = nil
            local expired = false
            if isBoP then
              if hasTimer == true and remSecs then
                timeLeft = remSecs
                lootedAt = t - math.max(0, BOP_WINDOW - remSecs)
              else
                timeLeft = math.max(0, lootedAt + BOP_WINDOW - t)
              end
              if timeLeft <= 0 then expired = true end
            end
            if not expired then
              consumedSlots[skey] = true
              local lnk = sl.link or d.link
              local _, nm, q2, ic = itemInfo(lnk)
              out[#out + 1] = {
                id = d.id,
                dropId = d.id,
                itemId = d.itemId,
                itemLink = lnk,
                itemName = d.name or nm or ("Item " .. tostring(d.itemId)),
                quality = q or q2,
                icon = d.icon or ic,
                boss = d.boss or "Boss",
                enc = d.enc,
                killId = d.killId,
                isBoP = isBoP,
                lootedAt = lootedAt,
                timeLeft = timeLeft,
                timeLeftText = formatTimeLeftShort(timeLeft),
                tradedFrom = d.tradedFrom,
                source = d.source,
                bag = sl.bag,
                slot = sl.slot,
                reclaimRowKey = d.reclaimRowKey,
              }
            end
          end
        end
      end
    end

    -- Pass 2: live bag-tooltip fallback for BoP items carrying a BIND_TRADE_TIME_REMAINING timer after a recent kill.
    local kill = recentBossForInstance(BOP_WINDOW, instLabel, instMap)
    if kill then
      local itemIds = {}
      for itemId in pairs(availByItem) do itemIds[#itemIds + 1] = itemId end
      table.sort(itemIds)
      for _, itemId in ipairs(itemIds) do
        local list = availByItem[itemId]
        for _, sl in ipairs(list) do
          local skey = sl.bag .. ":" .. sl.slot
          if not consumedSlots[skey] and not sl._expired then
            local hasTimer, remSecs = scanBagSlotTradeTimer(sl.bag, sl.slot)
            if hasTimer == true and (remSecs == nil or remSecs > 0) then
              local disKey = kill.id .. ":" .. itemId .. ":" .. skey
              if not dismissed[disKey] then
                local _, nm, q, ic = itemInfo(sl.link)
                if q == nil then
                  local _, _, q2 = ns.getItemInfo(itemId)
                  if type(q2) == "number" and not ns.unusable(q2) then q = q2 end
                end
                if (q or 0) >= minQ and not loot.belowThreshold(q) then
                  consumedSlots[skey] = true
                  local tl = remSecs or math.max(0, (kill.at or t) + BOP_WINDOW - t)
                  if tl > 0 then
                    out[#out + 1] = {
                      id = "bag:" .. disKey,
                      dismissKey = disKey,
                      itemId = itemId,
                      itemLink = sl.link,
                      itemName = nm or ("Item " .. tostring(itemId)),
                      quality = q,
                      icon = ic,
                      boss = kill.name or "Boss",
                      enc = kill.enc,
                      killId = kill.id,
                      isBoP = true,
                      lootedAt = remSecs and (t - math.max(0, BOP_WINDOW - remSecs)) or (kill.at or t),
                      timeLeft = tl,
                      timeLeftText = formatTimeLeftShort(tl),
                      tradedFrom = nil,
                      source = "bag-bop-timer",
                      bag = sl.bag,
                      slot = sl.slot,
                    }
                  end
                end
              end
            end
          end
        end
      end
    end

    return out
  end

  local function queueSingleCandidate(cand)
    local s, sw = session() or loot.start(false)
    if not s then return nil, sw end
    loot.captureRole(s)
    if cand.killId then
      for _, k in ipairs(store().recentKills or {}) do
        if k.id == cand.killId then
          if k.countedInSession ~= s.id then
            s.bosses = (s.bosses or 0) + 1
            k.countedInSession = s.id
          end
          break
        end
      end
    end
    local r
    if cand.reclaimRowKey then
      local rr = loot.row(cand.reclaimRowKey, s)
      if rr and not rr.gone and not rr.decision and not rr.inBags then
        r = rr
        r.winner, r.wname, r.method, r.roll = nil, nil, nil, nil
        r.ed = math.max(now(), r.at or 0)
        if cand.itemLink and not r.link then r.link = cand.itemLink end
      end
    end
    if not r then
      local err
      r, err = loot.addRow({
        item = cand.itemId,
        name = cand.itemName,
        quality = cand.quality,
        icon = cand.icon,
        link = cand.itemLink,
        boss = cand.boss,
        enc = cand.enc,
      })
      if not r then return nil, err or "row" end
      s.seen = s.seen or {}
      local base = (cand.boss or "") .. ":" .. cand.itemId
      local idx = 1
      while s.seen[base .. ":" .. idx] do idx = idx + 1 end
      s.seen[base .. ":" .. idx] = r.k
    end
    local entry = {
      id = ns.randomHex(8),
      rowKey = r.k,
      sessionId = s.id,
      ownerGuid = myGuid(),
      itemLink = cand.itemLink or r.link,
      itemId = cand.itemId,
      itemName = cand.itemName or r.name,
      texture = cand.icon or r.icon,
      icon = cand.icon or r.icon,
      quality = cand.quality or r.quality,
      bossName = cand.boss or r.boss or "Loot",
      lootedAt = cand.lootedAt or now(),
      isBoP = cand.isBoP and true or false,
      state = "pending",
      recipientName = nil,
      recipientClass = nil,
      destinationKind = nil,
      decisionLabel = nil,
      tradeMeta = { recovered = true, tradedFrom = cand.tradedFrom, source = cand.source },
      seenInBags = true,
    }
    bagList()[#bagList() + 1] = entry
    r.inBags = true
    r.bagEntryId = entry.id
    r.looted = true
    if entry.itemLink and not r.link then r.link = entry.itemLink end
    if cand.dropId then
      for _, d in ipairs(store().recentDrops or {}) do
        if d.id == cand.dropId then
          d.consumed = true
          d.rowKey = r.k
          d.bagEntryId = entry.id
          break
        end
      end
    end
    return entry, r
  end

  -- Move a single recoverable bag item into the Master Looter's in-bag loot queue (identical to "Loot to me").
  function loot.queueBagItem(candId)
    local ok, why = loot.gate()
    if not ok then return nil, why end
    local cands = loot.recoverableBagItems()
    local target
    for _, c in ipairs(cands) do
      if c.id == candId then target = c break end
    end
    if not target then return nil, "missing" end
    local entry, r = queueSingleCandidate(target)
    if not entry then return nil, r end
    if ns.ml and ns.ml.hello then ns.ml.hello() end
    changed()
    return entry, r
  end

  -- Move all recoverable boss items currently in bags into the Master Looter's in-bag loot queue ("Loot all to myself").
  function loot.queueAllBagItems()
    local ok, why = loot.gate()
    if not ok then return 0, why end
    local cands = loot.recoverableBagItems()
    local added = {}
    for _, c in ipairs(cands) do
      local entry = queueSingleCandidate(c)
      if entry then added[#added + 1] = entry end
    end
    if #added > 0 then
      if ns.ml and ns.ml.hello then ns.ml.hello() end
      changed()
    end
    return #added, added
  end

  function loot.dismissBagCandidate(candId)
    if not candId then return false end
    local found = false
    for _, d in ipairs(store().recentDrops or {}) do
      if d.id == candId and belongsToMe(d) then
        d.dismissed = true
        found = true
        break
      end
    end
    if not found then
      local disKey = type(candId) == "string" and candId:match("^bag:(.+)$") or nil
      if disKey then
        store().dismissedBag[disKey] = now()
        found = true
      end
    end
    if found then changed() end
    return found
  end

  function loot.bagRecoverSeq() return bagRecoverSeq end

  onLootMethodChangedForRecovery = function()
    local nowGate = (loot.gate() == true)
    local transitioned = (nowGate ~= lastGateOk)
    local bumped = false
    if nowGate then
      if transitioned then
        loot.syncPlace()
        -- If a boss was already killed in this raid instance while not Master Loot, start/resume tonight's session now
        -- and count that kill so switching to Master Loot fully initializes the raid session.
        local kill = recentBossForInstance(BOP_WINDOW)
        if kill and not kill.countedInSession then
          local s = session() or loot.start(false)
          if s then
            loot.captureRole(s)
            s.bosses = (s.bosses or 0) + 1
            kill.countedInSession = s.id
            bumped = true
          end
        end
      end
      if ns.ml and ns.ml.hello then ns.ml.hello() end
      if ns.feed and ns.feed.section and not ns.feed.section("wishlists")
          and (not ns.feed.pending or ns.feed.pending() == 0)
          and ns.relay and ns.relay.requestFeed then
        ns.relay.requestFeed()
      end
      if not lastGateOk and #(loot.recoverableBagItems()) > 0 then
        bagRecoverSeq = bagRecoverSeq + 1
        bumped = true
      end
    elseif transitioned then
      loot.syncPlace()
    end
    lastGateOk = nowGate
    return bumped
  end

  ns.on("TRADE_SHOW", function()
    local partner, npcGuid = readTradePartner()
    tradeState = {
      open = true,
      partnerName = partner,
      partnerKey = partner and fullNameKey(partner) or nil,
      partnerGuid = npcGuid,
      partnerInGroup = isGroupPartner(partner, npcGuid),
      slotted = {},
      manualSlotted = {},
      incoming = {},
      preIncomingCounts = {},
      incomingDone = false,
      playerAccepted = false,
      targetAccepted = false,
      bothAccepted = false,
      completed = false,
      cancelled = false,
      statusText = nil,
      preTradeCounts = {},
    }
    pendingBagVerify = nil
    pendingIncomingVerify = nil
    if markSeenInBags then markSeenInBags() end
    local placed = (partner or npcGuid) and autoSlotForPartner(partner, npcGuid) or 0
    if placed == 0 and C_Timer and C_Timer.After then
      local curTrade = tradeState
      C_Timer.After(0.05, function()
        if tradeState ~= curTrade or not tradeState.open then return end
        local p2, g2 = readTradePartner()
        if p2 then
          tradeState.partnerName = p2
          tradeState.partnerKey = fullNameKey(p2)
        end
        if g2 and not tradeState.partnerGuid then tradeState.partnerGuid = g2 end
        tradeState.partnerInGroup = isGroupPartner(tradeState.partnerName, tradeState.partnerGuid)
        if #tradeState.slotted == 0 and (tradeState.partnerName or tradeState.partnerGuid)
            and autoSlotForPartner(tradeState.partnerName, tradeState.partnerGuid) > 0 then
          changed()
        end
      end)
    end
    changed()
  end)

  ns.on("TRADE_PLAYER_ITEM_CHANGED", function()
    if not tradeState.open then return end
    snapshotTradePlayerItems()
  end)

  ns.on("TRADE_TARGET_ITEM_CHANGED", function()
    if not tradeState.open then return end
    snapshotTradeTargetItems()
  end)

  ns.on("TRADE_ACCEPT_UPDATE", function(playerAccepted, targetAccepted)
    if not tradeState.open then return end
    snapshotTradePlayerItems()
    snapshotTradeTargetItems()
    local pa = (not ns.unusable(playerAccepted)) and (playerAccepted == 1 or playerAccepted == true) or false
    local ta = (not ns.unusable(targetAccepted)) and (targetAccepted == 1 or targetAccepted == true) or false
    tradeState.playerAccepted = pa
    tradeState.targetAccepted = ta
    if pa and ta then tradeState.bothAccepted = true end
  end)

  ns.on("TRADE_REQUEST_CANCEL", function()
    tradeState.cancelled = true
    tradeState.statusText = nil
    tradeState.manualSlotted = {}
    tradeState.incoming = {}
    pendingBagVerify = nil
    pendingIncomingVerify = nil
    changed()
  end)

  ns.on("UI_INFO_MESSAGE", function(msgType, msg)
    local text = usable(msg) or usable(msgType)
    if not text then return end
    local low = text:lower()
    local completeStr = (usable(_G.ERR_TRADE_COMPLETE) or "Trade complete."):lower()
    local cancelStr = (usable(_G.ERR_TRADE_CANCELLED) or "Trade cancelled."):lower()
    if low == completeStr or low == "trade complete." or low == "trade complete" then
      tradeState.completed = true
      tradeState.statusText = nil
      local comb = combinedTradeSlotted()
      local slotted = (#comb > 0 and comb)
        or (pendingBagVerify and pendingBagVerify.slotted)
      local partner = tradeState.partnerName or (pendingBagVerify and pendingBagVerify.partnerName)
      if not tradeState.incomingDone then
        local inc = (#tradeState.incoming > 0 and tradeState.incoming)
          or (pendingIncomingVerify and pendingIncomingVerify.incoming)
        local incPartner = tradeState.partnerName or (pendingIncomingVerify and pendingIncomingVerify.partnerName)
        local incGuid = tradeState.partnerGuid or (pendingIncomingVerify and pendingIncomingVerify.partnerGuid)
        local incInGroup = tradeState.partnerInGroup or (pendingIncomingVerify and pendingIncomingVerify.partnerInGroup)
        if inc and #inc > 0 then
          tradeState.incomingDone = true
          tradeState.incoming = {}
          pendingIncomingVerify = nil
          finalizeIncomingTrade(inc, incPartner, incGuid, incInGroup)
        end
      end
      if slotted and #slotted > 0 then
        finalizeSlottedTrade(slotted, partner)
      else
        changed()
      end
    elseif low == cancelStr or low == "trade cancelled." or low == "trade cancelled" then
      tradeState.cancelled = true
      tradeState.statusText = nil
      tradeState.manualSlotted = {}
      tradeState.incoming = {}
      pendingBagVerify = nil
      pendingIncomingVerify = nil
      changed()
    end
  end)

  ns.on("TRADE_CLOSED", function()
    if not tradeState.open then return end
    snapshotTradePlayerItems()
    snapshotTradeTargetItems()
    tradeState.open = false
    local slotted = combinedTradeSlotted()
    local incoming = tradeState.incoming
    local partner = tradeState.partnerName
    local partnerGuid = tradeState.partnerGuid
    local partnerInGroup = tradeState.partnerInGroup
    if tradeState.cancelled then
      tradeState.slotted = {}
      tradeState.manualSlotted = {}
      tradeState.incoming = {}
      tradeState.statusText = nil
      pendingBagVerify = nil
      pendingIncomingVerify = nil
      changed()
      return
    end
    if not tradeState.incomingDone and incoming and #incoming > 0 then
      if tradeState.completed or tradeState.bothAccepted or itemsEnteredBags(incoming, tradeState.preIncomingCounts) then
        tradeState.incomingDone = true
        tradeState.incoming = {}
        finalizeIncomingTrade(incoming, partner, partnerGuid, partnerInGroup)
      else
        pendingIncomingVerify = {
          incoming = incoming,
          preCounts = tradeState.preIncomingCounts,
          partnerName = partner,
          partnerGuid = partnerGuid,
          partnerInGroup = partnerInGroup,
          at = clock(),
        }
        tradeState.incoming = {}
      end
    end
    if tradeState.completed or tradeState.bothAccepted then
      tradeState.statusText = nil
      finalizeSlottedTrade(slotted, partner)
      return
    end
    if slotted and #slotted > 0 then
      if itemsLeftBags(slotted, tradeState.preTradeCounts) then
        tradeState.statusText = nil
        finalizeSlottedTrade(slotted, partner)
        return
      end
      -- Defer bag-delta check briefly in case UI_INFO_MESSAGE or BAG_UPDATE_DELAYED arrives right after TRADE_CLOSED.
      pendingBagVerify = {
        slotted = slotted,
        preTradeCounts = tradeState.preTradeCounts,
        partnerName = partner,
        at = clock(),
      }
      tradeState.slotted = {}
      tradeState.manualSlotted = {}
      tradeState.statusText = nil
    end
    changed()
  end)

  local function checkPendingSelfFromBags()
    local ct = clock()
    local promoted = false
    for slot, info in pairs(pendingSelfLoot) do
      if info.item and type(info.preBagCount) == "number" and countItemInBags(info.item) > info.preBagCount then
        pendingSelfLoot[slot] = nil
        givenSlot[slot] = true
        promoteSelfLoot(info)
        promoted = true
      end
    end
    local keep = {}
    for _, info in ipairs(recentPendingSelf) do
      if ct - (info.closedAt or 0) <= 15 then
        if info.item and type(info.preBagCount) == "number" and countItemInBags(info.item) > info.preBagCount then
          promoteSelfLoot(info)
          promoted = true
        else
          keep[#keep + 1] = info
        end
      end
    end
    recentPendingSelf = keep
    if promoted then changed() end
  end

  local function onBagUpdate()
    checkPendingSelfFromBags()
    if pendingIncomingVerify and not tradeState.cancelled then
      if clock() - (pendingIncomingVerify.at or 0) <= 3 then
        if itemsEnteredBags(pendingIncomingVerify.incoming, pendingIncomingVerify.preCounts) then
          local piv = pendingIncomingVerify
          pendingIncomingVerify = nil
          finalizeIncomingTrade(piv.incoming, piv.partnerName, piv.partnerGuid, piv.partnerInGroup)
        end
      else
        pendingIncomingVerify = nil
      end
    end
    if pendingRecoverNotify then
      if clock() - pendingRecoverNotify <= 5 then
        if loot.gate() and #(loot.recoverableBagItems()) > 0 then
          pendingRecoverNotify = nil
          bagRecoverSeq = bagRecoverSeq + 1
          changed()
        end
      else
        pendingRecoverNotify = nil
      end
    end
    if pendingBagVerify and not tradeState.cancelled then
      if clock() - (pendingBagVerify.at or 0) <= 3 then
        if itemsLeftBags(pendingBagVerify.slotted, pendingBagVerify.preTradeCounts) then
          finalizeSlottedTrade(pendingBagVerify.slotted, pendingBagVerify.partnerName)
          reconcileBagQueue()
          return
        end
        return
      else
        pendingBagVerify = nil
      end
    end
    reconcileBagQueue()
  end
  ns.on("BAG_UPDATE_DELAYED", onBagUpdate)
  ns.on("BAG_UPDATE", onBagUpdate)
  ns.on("PLAYER_ENTERING_WORLD", function()
    lastGateOk = (loot.gate() == true)
    pruneRecoveryData()
    markSeenInBags()
    reconcileBagQueue()
  end)
end

-- ---------- Officer History edits (Loot > History, approved mockups b1-b4, 2026-12-24) ----------
do
  local function cleanHistoryReason(s)
    if ns.ml and ns.ml.reason then return ns.ml.reason(s) end
    if type(s) ~= "string" then return nil, "reason" end
    local t = s:gsub("%c", " "):gsub("^%s+", ""):gsub("%s+$", "")
    local n = 0
    for _ in t:gmatch("[%z\1-\127\194-\244][\128-\191]*") do n = n + 1 end
    if n < 3 or n > 200 then return nil, "reason" end
    return t
  end
  loot.cleanHistoryReason = cleanHistoryReason

  -- Stable key for a site loot history row (prefers the site's LootReceived.id when present).
  function loot.historyKey(r)
    if type(r) ~= "table" then return nil end
    if type(r.id) == "string" and r.id ~= "" then return r.id end
    return table.concat({
      tostring(r.event or ""),
      tostring(r.boss or ""),
      tostring(r.item or ""),
      tostring(r.at or ""),
      tostring(r.winner or r.wname or r.method or ""),
    }, ":")
  end

  local function classForHolder(guid, name, roster)
    if guid and ns.feed and ns.feed.linkedChar then
      local c = ns.feed.linkedChar(guid)
      if c and c.class then return c.class end
    end
    if type(roster) == "table" then
      local fk = name and fullNameKey(name)
      for _, m in ipairs(roster) do
        if (guid and m.guid == guid) or (fk and m.name and fullNameKey(m.name) == fk) then
          if m.class then return m.class end
        end
      end
    end
    if name then
      local _, cl = loot.member(name)
      if cl then return cl end
    end
    return nil
  end

  -- The recorded holder of a site loot history row: { kind = "char"|"bank"|"disenchant", guid, name, class }.
  function loot.historyHolderOf(r, roster)
    if type(r) ~= "table" then return { kind = "char", name = "?" } end
    local linked = r.winner and ns.feed and ns.feed.linkedChar and ns.feed.linkedChar(r.winner)
    local name = (type(r.wname) == "string" and r.wname ~= "" and r.wname) or (linked and linked.name) or nil
    if r.winner or name then
      local cl = classForHolder(r.winner, name, roster)
      return { kind = "char", guid = r.winner, name = name or "?", class = cl }
    end
    if r.method == "DE" then return { kind = "disenchant", name = "Disenchant" } end
    if r.method == "BANK" then return { kind = "bank", name = "Guild bank" } end
    return { kind = "char", name = "?" }
  end

  local function sameHolder(a, b)
    if not a or not b then return false end
    if a.kind ~= b.kind then return false end
    if a.kind ~= "char" then return true end
    if a.guid and b.guid then return a.guid == b.guid end
    local fa, fb = fullNameKey(a.name), fullNameKey(b.name)
    return fa ~= nil and fa == fb
  end
  loot.sameHistoryHolder = sameHolder

  -- People who were in that raid ONLY (never falls back to current group roster or all guild characters).
  -- Source order:
  --   1. Officer feed `raidRosters` for r.event (site Attendance ∪ loot winners, or Signup ∪ RaidGroupMember ∪ loot winners).
  --   2. Fallback when `raidRosters` has no entry for r.event: only the current recorded holder, other winners from that
  --      same event/night in `feed.lootHistory()`, and winners/rollers recorded in matching local saved sessions on this PC.
  -- Always ensures the item's recorded player holder is included first (marked "current" in the panel).
  function loot.historyHolders(r)
    if type(r) ~= "table" then return {} end
    local out, seen = {}, {}
    local function add(guid, name, cls)
      if not name or name == "" then
        local lc = guid and ns.feed and ns.feed.linkedChar and ns.feed.linkedChar(guid)
        name = lc and lc.name or nil
      end
      if not name or name == "" then return end
      local key = guid or ("n:" .. (fullNameKey(name) or name:lower()))
      local nameKey = "n:" .. (fullNameKey(name) or name:lower())
      if seen[key] or seen[nameKey] then return end
      seen[key] = true
      seen[nameKey] = true
      out[#out + 1] = {
        kind = "char",
        guid = guid,
        name = name,
        class = cls or classForHolder(guid, name),
      }
    end

    local eventRoster = r.event and ns.feed and ns.feed.raidRosterForEvent and ns.feed.raidRosterForEvent(r.event) or nil
    local cur = loot.historyHolderOf(r, eventRoster)
    if cur.kind == "char" and cur.name and cur.name ~= "?" then
      add(cur.guid, cur.name, cur.class)
    end

    local others = {}
    local function collect(guid, name, cls)
      if not name or name == "" then
        local lc = guid and ns.feed and ns.feed.linkedChar and ns.feed.linkedChar(guid)
        name = lc and lc.name or nil
      end
      if not name or name == "" then return end
      local key = guid or ("n:" .. (fullNameKey(name) or name:lower()))
      local nameKey = "n:" .. (fullNameKey(name) or name:lower())
      if seen[key] or seen[nameKey] then return end
      seen[key] = true
      seen[nameKey] = true
      others[#others + 1] = {
        kind = "char",
        guid = guid,
        name = name,
        class = cls or classForHolder(guid, name, eventRoster),
      }
    end

    if eventRoster then
      for _, m in ipairs(eventRoster) do
        collect(m.guid, m.name, m.class)
      end
    else
      local rDay = r.at and date("%Y%j", r.at) or nil
      if ns.feed and ns.feed.lootHistory then
        for _, x in ipairs(ns.feed.lootHistory()) do
          local sameRaid = (r.event and x.event == r.event)
            or (not r.event and r.group and x.group == r.group and rDay and x.at and date("%Y%j", x.at) == rDay)
          if sameRaid and (x.winner or (type(x.wname) == "string" and x.wname ~= "")) then
            collect(x.winner, x.wname, nil)
          end
        end
      end
      for _, s in ipairs(loot.sessions()) do
        local sameSess = (r.event and s.event and s.event == r.event)
          or ((not r.event or not s.event) and r.group and s.group == r.group and rDay and s.startedAt and date("%Y%j", s.startedAt) == rDay)
        if sameSess then
          for _, row in ipairs(s.rows or {}) do
            if row.winner or row.wname then collect(row.winner, row.wname, nil) end
            for _, rl in ipairs(row.rolls or {}) do
              if rl.name then collect(rl.guid, rl.name, nil) end
            end
          end
        end
      end
    end

    table.sort(others, function(a, b) return (a.name or ""):lower() < (b.name or ""):lower() end)
    for _, m in ipairs(others) do out[#out + 1] = m end
    return out
  end

  local REFUSE_REASON = {
    bad_envelope = "The site couldn't read this edit (bad_envelope).",
    forbidden = "Only officers can edit past loot history.",
    not_in_raid = "That character wasn't in that raid.",
    not_found = "The site couldn't find that loot record.",
    same_holder = "That item is already recorded for them.",
    superseded = "The site has a newer change for this.",
    unknown_winner = "The site doesn't know that character.",
    refused = "The site refused this edit.",
    Expired = "No answer from the site in 7 days.",
    Conflict = "The site has a newer change for this.",
  }

  function loot.historyRefusalText(code)
    if not code or code == "" then return "The site refused this edit." end
    return REFUSE_REASON[code] or ("The site refused this edit (" .. tostring(code) .. ").")
  end

  local function findFeedRowForEdit(pe)
    local hist = ns.feed and ns.feed.lootHistory and ns.feed.lootHistory() or {}
    for _, r in ipairs(hist) do
      if pe.lootId and r.id and r.id == pe.lootId then return r end
      if loot.historyKey(r) == pe.key then return r end
      if not pe.lootId and r.event == pe.event and r.boss == pe.boss and r.item == pe.item and r.at == pe.at then return r end
    end
    return nil
  end

  -- Clears pending History edits once the site accepts them (outbox receipt Accepted with no entry error, or feed reflects
  -- the updated holder/reason) and marks refused/expired ones so the officer sees the refusal instead of silent revert.
  function loot.reconcileHistoryEdits()
    local edits = store().historyEdits
    if type(edits) ~= "table" then return 0 end
    local dirty = 0
    for key, pe in pairs(edits) do
      if type(pe) ~= "table" then
        edits[key] = nil
        dirty = dirty + 1
      else
        local e = pe.outboxKey and ns.outbox and ns.outbox.get and ns.outbox.get(pe.outboxKey)
        if e and pe.envelopeId and e.id and e.id ~= pe.envelopeId then e = nil end
        local cleared = false
        if e and e.state == "Accepted" then
          local entryErr
          for _, x in ipairs(e.entries or {}) do
            if not pe.k or x.k == pe.k then entryErr = x.error break end
          end
          if not entryErr then
            edits[key] = nil
            cleared = true
            dirty = dirty + 1
          elseif pe.refused ~= entryErr then
            pe.refused = entryErr
            dirty = dirty + 1
          end
        elseif e and (e.state == "Refused" or e.state == "Conflict" or e.state == "Expired") then
          local code = e.error or e.state
          if pe.refused ~= code then
            pe.refused = code
            dirty = dirty + 1
          end
        end
        if not cleared and not pe.refused then
          local fr = findFeedRowForEdit(pe)
          if fr then
            local target = { kind = pe.toKind, guid = pe.toGuid, name = pe.toName }
            local cur = loot.historyHolderOf(fr)
            if sameHolder(cur, target) and ((fr.ed and pe.savedAt and fr.ed >= pe.savedAt - 60) or fr.reason == pe.reason) then
              edits[key] = nil
              dirty = dirty + 1
            end
          end
        end
      end
    end
    return dirty
  end

  function loot.historyEditFor(r)
    loot.reconcileHistoryEdits()
    local key = loot.historyKey(r)
    if not key then return nil end
    local pe = store().historyEdits[key]
    if pe and not pe.refused then return pe end
    return nil
  end

  function loot.refusedHistoryEditFor(r)
    loot.reconcileHistoryEdits()
    local key = loot.historyKey(r)
    if not key then return nil end
    local pe = store().historyEdits[key]
    if pe and pe.refused then return pe end
    return nil
  end

  function loot.pendingHistoryEdits()
    loot.reconcileHistoryEdits()
    local count = 0
    for _, pe in pairs(store().historyEdits) do
      if type(pe) == "table" and not pe.refused then count = count + 1 end
    end
    return count
  end

  function loot.refusedHistoryEdits()
    loot.reconcileHistoryEdits()
    local list = {}
    for _, pe in pairs(store().historyEdits) do
      if type(pe) == "table" and pe.refused then list[#list + 1] = pe end
    end
    table.sort(list, function(a, b) return (a.savedAt or 0) > (b.savedAt or 0) end)
    return #list, list
  end

  function loot.dismissHistoryRefusal(rOrKey)
    local edits = store().historyEdits
    if type(edits) ~= "table" then return 0 end
    local removed = 0
    if rOrKey == nil then
      for key, pe in pairs(edits) do
        if type(pe) == "table" and pe.refused then
          edits[key] = nil
          removed = removed + 1
        end
      end
    else
      local key = type(rOrKey) == "table" and loot.historyKey(rOrKey) or rOrKey
      if key and type(edits[key]) == "table" and edits[key].refused then
        edits[key] = nil
        removed = 1
      end
    end
    if removed > 0 then changed() end
    return removed
  end

  -- Officer-only correction of a past site loot history row: signs a `loot` v2 corrections payload, puts it in the
  -- outbox so the uploader or a guild relay sends it, and records the pending edit for the History table.
  function loot.correctHistory(r, target, reason)
    if not (ns.feed and ns.feed.isOfficer and ns.feed.isOfficer()) then return nil, "perm" end
    if type(r) ~= "table" then return nil, "row" end
    local why = cleanHistoryReason(reason)
    if not why then return nil, "reason" end
    if type(target) ~= "table" or not (target.kind == "char" or target.kind == "bank" or target.kind == "disenchant") then
      return nil, "target"
    end
    local key = loot.historyKey(r)
    if not key then return nil, "row" end
    local cur = loot.historyHolderOf(r)
    if sameHolder(cur, target) then return nil, "same" end
    if target.kind == "char" then
      local allowed = false
      for _, h in ipairs(loot.historyHolders(r)) do
        if sameHolder(h, target) then allowed = true break end
      end
      if not allowed then return nil, "not-in-raid" end
    end

    local k = ns.randomHex(8)
    local entry = { k = k, lootId = (type(r.id) == "string" and r.id ~= "" and r.id) or key, reason = why }
    if target.kind == "bank" then
      entry.to = "BANK"
    elseif target.kind == "disenchant" then
      entry.to = "DISENCHANT"
    else
      if target.guid then entry.to = target.guid end
      local wn = cleanWinnerName(target.name)
      if wn then entry.toName = wn end
      if not entry.to and not entry.toName then return nil, "target" end
    end

    local str, id = ns.exportAs(UnitGUID("player"), "loot", LOOT_VERSION, { corrections = ns.array({ entry }) })
    if not str then return nil, id end

    local t = now()
    local outboxKey = "loot-edit:" .. key
    local toLabel = target.kind == "bank" and "Guild bank" or (target.kind == "disenchant" and "Disenchant" or target.name)
    ns.outbox.put(outboxKey, "loot", str, {
      label = "Loot edit · " .. (r.name or ("Item " .. tostring(r.item))),
      sub = toLabel,
      id = id,
    })

    local pe = {
      key = key,
      k = k,
      lootId = type(r.id) == "string" and r.id ~= "" and r.id or nil,
      event = r.event,
      boss = r.boss,
      item = r.item,
      itemName = r.name,
      at = r.at,
      toKind = target.kind,
      toGuid = target.guid,
      toName = target.name,
      toClass = target.class,
      reason = why,
      outboxKey = outboxKey,
      envelopeId = id,
      savedAt = t,
    }
    store().historyEdits[key] = pe
    changed()
    return true, pe
  end

  if ns.feed and ns.feed.onChange then
    ns.feed.onChange[#ns.feed.onChange + 1] = function()
      if loot.reconcileHistoryEdits() > 0 then changed() end
    end
  end
  if ns.outbox and ns.outbox.onChange then
    ns.outbox.onChange[#ns.outbox.onChange + 1] = function()
      if loot.reconcileHistoryEdits() > 0 then changed() end
    end
  end
end
