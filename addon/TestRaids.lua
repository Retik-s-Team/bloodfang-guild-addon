-- Temporary test-raid support (Ragefire Chasm 5-man + Lower Blackrock Spire split inside map 229).
-- Gated behind ns.TEST_RAIDS (default false in source; stamped true only by scripts/build-addon.sh --test-raids or
-- BF_TEST_RAIDS=1, or toggled in-game via "<cmd> testraid on|off" saved in db().testRaids).
-- When disabled: nothing here takes effect and normal raid-mode behaviour is unchanged.
local _, ns = ...
if ns.TEST_RAIDS == nil then ns.TEST_RAIDS = false end

local tr = {}
ns.testRaids = tr

local LBRS_NAME = "Lower Blackrock Spire"
local UBRS_NAME = "Upper Blackrock Spire"
local RFC_NAME = "Ragefire Chasm"
local RFC_MAP = 389
local BRS_MAP = 229

-- Test-only map definitions (not in Loot.lua's RAID_MAP when disabled).
local TEST_MAPS = {
  [RFC_MAP] = { name = RFC_NAME, maxPlayers = 5 },
}
local TEST_NAMES = {
  [RFC_NAME] = RFC_MAP,
  [LBRS_NAME] = BRS_MAP,
}
local TEST_ICONS = {
  [RFC_NAME] = "Interface\\Icons\\Spell_Fire_Incinerate",
  [LBRS_NAME] = "Interface\\Icons\\INV_Misc_Idol_03",
}

-- Ragefire Chasm bosses (Classic creature IDs, mapId 389).
local RFC_BOSSES = {
  [11517] = { name = "Oggleflint", mapId = RFC_MAP, instance = RFC_NAME },
  [11518] = { name = "Jergosh the Invoker", mapId = RFC_MAP, instance = RFC_NAME },
  [11519] = { name = "Bazzalan", mapId = RFC_MAP, instance = RFC_NAME },
  [11520] = { name = "Taragaman the Hungerer", mapId = RFC_MAP, instance = RFC_NAME },
}

-- Lower Blackrock Spire bosses and rares (Classic creature IDs, mapId 229).
local LBRS_BOSSES = {
  [9196]  = { name = "Highlord Omokk", mapId = BRS_MAP, instance = LBRS_NAME },
  [9236]  = { name = "Shadow Hunter Vosh'gajin", mapId = BRS_MAP, instance = LBRS_NAME },
  [9237]  = { name = "War Master Voone", mapId = BRS_MAP, instance = LBRS_NAME },
  [10596] = { name = "Mother Smolderweb", mapId = BRS_MAP, instance = LBRS_NAME },
  [10584] = { name = "Urok Doomhowl", mapId = BRS_MAP, instance = LBRS_NAME },
  [9736]  = { name = "Quartermaster Zigris", mapId = BRS_MAP, instance = LBRS_NAME },
  [10220] = { name = "Halycon", mapId = BRS_MAP, instance = LBRS_NAME },
  [10268] = { name = "Gizrul the Slavener", mapId = BRS_MAP, instance = LBRS_NAME },
  [9568]  = { name = "Overlord Wyrmthalak", mapId = BRS_MAP, instance = LBRS_NAME },
  -- Rares in LBRS
  [9596]  = { name = "Bannok Grimaxe", mapId = BRS_MAP, instance = LBRS_NAME },
  [9219]  = { name = "Spirestone Butcher", mapId = BRS_MAP, instance = LBRS_NAME },
  [9718]  = { name = "Ghok Bashguud", mapId = BRS_MAP, instance = LBRS_NAME },
  [10376] = { name = "Crystal Fang", mapId = BRS_MAP, instance = LBRS_NAME },
  [10263] = { name = "Burning Felguard", mapId = BRS_MAP, instance = LBRS_NAME },
}

-- Known UBRS bosses (matches Loot.lua's BOSS_NPC table) for mapId 229 disambiguation.
local UBRS_BOSSES = {
  [9816]  = { name = "Pyroguard Emberseer", enc = 276, mapId = BRS_MAP, instance = UBRS_NAME },
  [10264] = { name = "Solakar Flamewreath", enc = 277, mapId = BRS_MAP, instance = UBRS_NAME },
  [10899] = { name = "Goraluk Anvilcrack", enc = 10899, mapId = BRS_MAP, instance = UBRS_NAME },
  [10429] = { name = "Warchief Rend Blackhand", enc = 278, mapId = BRS_MAP, instance = UBRS_NAME },
  [10339] = { name = "Warchief Rend Blackhand", enc = 278, mapId = BRS_MAP, instance = UBRS_NAME },
  [10430] = { name = "The Beast", enc = 279, mapId = BRS_MAP, instance = UBRS_NAME },
  [10363] = { name = "General Drakkisath", enc = 280, mapId = BRS_MAP, instance = UBRS_NAME },
  [10509] = { name = "Jed Runewatcher", enc = 10509, mapId = BRS_MAP, instance = UBRS_NAME },
  [16042] = { name = "Lord Valthalak", enc = 16042, mapId = BRS_MAP, instance = UBRS_NAME },
}

local BOSS_BY_NAME = {}
local UBRS_ENCS = {}
for _, b in pairs(RFC_BOSSES) do BOSS_BY_NAME[b.name:lower()] = b end
for _, b in pairs(LBRS_BOSSES) do BOSS_BY_NAME[b.name:lower()] = b end
for _, b in pairs(UBRS_BOSSES) do
  BOSS_BY_NAME[b.name:lower()] = b
  if b.enc then UBRS_ENCS[b.enc] = true end
end

tr.RFC_MAP, tr.BRS_MAP = RFC_MAP, BRS_MAP
tr.RFC_NAME, tr.LBRS_NAME, tr.UBRS_NAME = RFC_NAME, LBRS_NAME, UBRS_NAME
tr.RFC_BOSSES, tr.LBRS_BOSSES, tr.UBRS_BOSSES = RFC_BOSSES, LBRS_BOSSES, UBRS_BOSSES

local wing229, wing229Locked = nil, false

local function pass(ok, ...) if ok then return ... end end
local function call(fn, ...) if type(fn) ~= "function" then return nil end return pass(pcall(fn, ...)) end
local function usableStr(v) return type(v) == "string" and not ns.unusable(v) and v ~= "" and v or nil end
local function npcIdFromGuid(g)
  if type(g) ~= "string" or ns.unusable(g) then return nil end
  local id = g:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)%-") or g:match("^Vehicle%-%d+%-%d+%-%d+%-%d+%-(%d+)%-")
  return tonumber(id)
end
local function currentMapId()
  local name, _, _, _, _, _, _, mapId = call(GetInstanceInfo)
  return mapId, usableStr(name)
end

-- Effective toggle: SavedVariables override (when set by "<cmd> testraid on|off") wins over build-time ns.TEST_RAIDS.
function tr.enabled()
  local d = ns.db and ns.db()
  if type(d) == "table" and d.testRaids ~= nil then return d.testRaids == true end
  return ns.TEST_RAIDS == true
end

function tr.clearVisit() wing229, wing229Locked = nil, false end
function tr.wingConfirmed() return wing229Locked == true end

function tr.isTestMap(mapId)
  if not tr.enabled() then return false end
  return mapId ~= nil and TEST_MAPS[mapId] ~= nil
end

function tr.isTestInstanceName(name)
  if not tr.enabled() or type(name) ~= "string" then return false end
  return TEST_NAMES[name] ~= nil
end

function tr.icon(name)
  if not tr.enabled() or type(name) ~= "string" then return nil end
  return TEST_ICONS[name]
end

-- Subzone keyword check inside map 229: only matches explicit "lower" / "upper" text reported by the client.
local function subzoneWing(instName)
  for _, raw in ipairs({ instName, call(GetSubZoneText), call(GetMinimapZoneText) }) do
    local s = usableStr(raw)
    if s then
      local low = s:lower()
      if low:find("lower", 1, true) then return LBRS_NAME end
      if low:find("upper", 1, true) then return UBRS_NAME end
    end
  end
  return nil
end

-- Resolves RFC (map 389, even with instance type "party") and the LBRS/UBRS wing inside map 229.
-- Returns (instanceName, mapId) when handled, or nil to fall through to normal Loot.lua logic.
function tr.resolveInstance(name, typ, instType, mapId)
  if not tr.enabled() then return nil end
  local uname = usableStr(name)
  if mapId == RFC_MAP or (uname and uname:lower() == RFC_NAME:lower()) then
    return RFC_NAME, RFC_MAP
  end
  if mapId == BRS_MAP or (uname and (uname == LBRS_NAME or uname == UBRS_NAME or uname == "Blackrock Spire")) then
    if wing229Locked and wing229 then return wing229, BRS_MAP end
    local sw = subzoneWing(uname)
    if sw then return sw, BRS_MAP end
    if wing229 then return wing229, BRS_MAP end
    -- Preserve a confirmed wing across /reload while still actively recording inside map 229.
    local cur = ns.loot and ns.loot.current and ns.loot.current()
    if cur and cur.mapId == BRS_MAP and cur.recording and (cur.instance == LBRS_NAME or cur.instance == UBRS_NAME) then
      if cur.wingLocked then wing229, wing229Locked = cur.instance, true end
      return cur.instance, BRS_MAP
    end
    return UBRS_NAME, BRS_MAP
  end
  return nil
end

-- Boss lookup for test raids (RFC and LBRS; UBRS stays in Loot.lua's BOSS_NPC).
function tr.bossByNpc(npcId)
  if not tr.enabled() or not npcId then return nil end
  return RFC_BOSSES[npcId] or LBRS_BOSSES[npcId]
end

function tr.wingForNpc(npcId)
  if not tr.enabled() or not npcId then return nil end
  if LBRS_BOSSES[npcId] then return LBRS_NAME end
  if UBRS_BOSSES[npcId] then return UBRS_NAME end
  return nil
end

local function inBrs()
  local mapId, name = currentMapId()
  return mapId == BRS_MAP or name == LBRS_NAME or name == UBRS_NAME or name == "Blackrock Spire"
end

-- Strong (boss) signal from a creature ID seen in UNIT_DIED, GetLootSourceInfo, or target corpse.
function tr.onNpcSeen(npcId)
  if not tr.enabled() or not npcId then return nil end
  local wing = tr.wingForNpc(npcId)
  if wing and inBrs() then
    wing229, wing229Locked = wing, true
    if ns.loot and ns.loot.setInstanceWing then ns.loot.setInstanceWing(BRS_MAP, wing, true) end
  end
  return tr.bossByNpc(npcId)
end

-- Strong (boss) signal from ENCOUNTER_END or BOSS_KILL.
function tr.onEncounterEnd(enc, name, targetGuid)
  if not tr.enabled() then return end
  local wing
  local tid = npcIdFromGuid(targetGuid)
  if tid then wing = tr.wingForNpc(tid) end
  if not wing and enc and UBRS_ENCS[enc] then wing = UBRS_NAME end
  if not wing and type(name) == "string" and not ns.unusable(name) then
    local b = BOSS_BY_NAME[name:lower()]
    if b and b.mapId == BRS_MAP then wing = b.instance end
  end
  if wing and inBrs() then
    wing229, wing229Locked = wing, true
    if ns.loot and ns.loot.setInstanceWing then ns.loot.setInstanceWing(BRS_MAP, wing, true) end
  end
end

-- Fallback boss lookup from current target when GetLootSourceInfo is unavailable.
function tr.targetBoss()
  if not tr.enabled() then return nil end
  local tg = call(UnitGUID, "target")
  local npcId = npcIdFromGuid(tg)
  if npcId then
    local b = tr.onNpcSeen(npcId) or UBRS_BOSSES[npcId]
    if b then return b, tg end
  end
  local tn = usableStr(call(UnitName, "target"))
  if tn then
    local b = BOSS_BY_NAME[tn:lower()]
    if b then
      local mapId = currentMapId()
      if b.mapId == mapId then
        if b.mapId == BRS_MAP then
          wing229, wing229Locked = b.instance, true
          if ns.loot and ns.loot.setInstanceWing then ns.loot.setInstanceWing(BRS_MAP, b.instance, true) end
        end
        return b, tg
      end
    end
  end
  return nil
end

-- ---------- events (all no-op when disabled) ----------
if ns.on then
  ns.on("PLAYER_LOGIN", function()
    if tr.enabled() then
      ns.print("TEST BUILD: Ragefire Chasm recording enabled (LBRS/UBRS split active)")
    end
  end)

  ns.on("COMBAT_LOG_EVENT_UNFILTERED", function()
    if not tr.enabled() then return end
    if type(CombatLogGetCurrentEventInfo) ~= "function" then return end
    local ok, _, subevent, _, _, _, _, _, destGuid = pcall(CombatLogGetCurrentEventInfo)
    if not ok or ns.unusable(subevent) or subevent ~= "UNIT_DIED" then return end
    local npcId = npcIdFromGuid(destGuid)
    if not npcId then return end
    local b = RFC_BOSSES[npcId] or LBRS_BOSSES[npcId] or UBRS_BOSSES[npcId]
    if not b then return end
    local mapId = currentMapId()
    if b.mapId ~= mapId then return end
    if b.mapId == BRS_MAP then
      wing229, wing229Locked = b.instance, true
      if ns.loot and ns.loot.setInstanceWing then ns.loot.setInstanceWing(BRS_MAP, b.instance, true) end
    end
    if ns.loot and ns.loot.recordBossKill then
      ns.loot.recordBossKill(b.name, b.enc, destGuid)
    end
  end)

  ns.on("BOSS_KILL", function(encId, bossName)
    if not tr.enabled() then return end
    local bname = usableStr(bossName)
    if not bname then return end
    local enc = tonumber(encId)
    tr.onEncounterEnd(enc, bname, call(UnitGUID, "target"))
    if ns.loot and ns.loot.inRaidInstance and ns.loot.inRaidInstance() and ns.loot.recordBossKill then
      local tg = call(UnitGUID, "target")
      local tn = usableStr(call(UnitName, "target"))
      local src = (tg and tn and tn:lower() == bname:lower()) and tg or nil
      ns.loot.recordBossKill(bname, enc, src)
    end
  end)

  local function onZoneChange()
    if not tr.enabled() then return end
    if not inBrs() then return end
    if wing229Locked then return end
    local sw = subzoneWing()
    if sw then
      wing229 = sw
      if ns.loot and ns.loot.setInstanceWing then ns.loot.setInstanceWing(BRS_MAP, sw, false) end
    end
  end
  ns.on("ZONE_CHANGED", onZoneChange)
  ns.on("ZONE_CHANGED_INDOORS", onZoneChange)
  ns.on("ZONE_CHANGED_NEW_AREA", onZoneChange)
end

-- Runtime slash toggle: "<cmd> testraid on|off" (saved in db().testRaids so it survives /reload).
if ns.commands then
  ns.commands.testraid = function(arg)
    local a = (arg or ""):lower():match("^%s*(.-)%s*$")
    local d = ns.db and ns.db()
    if a == "on" then
      if type(d) == "table" then d.testRaids = true else ns.TEST_RAIDS = true end
      ns.print("Test raids enabled (Ragefire Chasm & LBRS/UBRS split).")
      if ns.loot and ns.loot.syncPlace then ns.loot.syncPlace() end
      if ns.ui and ns.ui.redraw then ns.ui.redraw() end
    elseif a == "off" then
      if type(d) == "table" then d.testRaids = false else ns.TEST_RAIDS = false end
      tr.clearVisit()
      ns.print("Test raids disabled (release raid behaviour).")
      if ns.loot and ns.loot.syncPlace then ns.loot.syncPlace() end
      if ns.ui and ns.ui.redraw then ns.ui.redraw() end
    else
      ns.print("Test raids: " .. (tr.enabled() and "on" or "off") .. ". Usage: " .. ns.cmd .. " testraid on|off")
    end
  end
end
