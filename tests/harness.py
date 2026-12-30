"""Shared loader for the addon tests: game API stubs, a controllable clock and timers, and the whole addon loaded in .toc
order under Lua 5.1 (with tests/bitshim.lua) and LuaJIT. tests/run.py uses STUBS; the newer tests use new().

    for label, lua, ns in harness.each():   # both runtimes, fresh state each
        harness.login(lua)                  # ADDON_LOADED, PLAYER_LOGIN, PLAYER_ENTERING_WORLD
        lua.globals().E2E_ADVANCE(5)        # move the clock 5 s and run the timers due
"""
import os
import lupa.lua51 as L51
import lupa.luajit21 as LJ

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON_DIR = os.path.join(HERE, "..", "addon")
ADDON = "Guildaddon"
GUID = "Player-4395-0ABCDEF1"
T0 = 1793836800
SECRET = "11" * 32
# The site feed golden's test key (seed 00 01 .. 1f): contract/golden/feed/feed.v1.pub.hex.
FEED_PUB = open(os.path.join(HERE, "..", "contract", "golden", "feed", "feed.v1.pub.hex")).read().strip()

STUBS = r'''
local t0 = E2E_T0
GetServerTime = function() return t0 end
GetTime = function() return 12.5 end
-- Deterministic math.random (Park-Miller; products stay exact in doubles on Lua 5.1 and LuaJIT), so export ids
-- are the same on both runtimes. E2E_SEED resets the sequence before the golden strings are made.
local seed = 1
function E2E_SEED(n) seed = n end
math.random = function(a, b)
  seed = (seed * 16807) % 2147483647
  if a == nil then return seed / 2147483647 end
  if b == nil then a, b = 1, a end
  return a + seed % (b - a + 1)
end
math.randomseed = function() end
time = GetServerTime
UnitGUID = function() return E2E_GUID end
UnitFullName = function() return "Testchar", "Testrealm" end
GetRealmName = function() return "Testrealm" end
UnitClass = function() return "Mage", "MAGE" end
UnitRace = function() return "Gnome", "Gnome" end
UnitLevel = function() return 60 end
GetAddOnMetadata = function() return "0.1.0" end
printed = {}
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) printed[#printed+1] = m end }
local frame = {} frame.__index = function() return function() end end
-- Frames remember the events they register; E2E_FIRE delivers an event to them the way the client does. Like the
-- client, RegisterEvent raises an error for an event the client doesn't know (E2E_KNOWN_EVENTS, when set).
local frames = {}
CreateFrame = function()
  local f = setmetatable({ events = {}, SetScript = function(self, k, fn) self[k] = fn end }, frame)
  f.RegisterEvent = function(self, e)
    if E2E_KNOWN_EVENTS and not E2E_KNOWN_EVENTS[e] then error('Attempt to register unknown event "' .. tostring(e) .. '"') end
    self.events[e] = true
  end
  frames[#frames + 1] = f
  return f
end
function E2E_FIRE(e, ...) for _, f in ipairs(frames) do if f.events[e] and f.OnEvent then f.OnEvent(f, e, ...) end end end
function E2E_REGISTERED(e) for _, f in ipairs(frames) do if f.events[e] then return true end end return false end
-- The events the addon may register that the WoW Forever client knows (wowless data/products/wowf/events.yaml,
-- client 1.60.1.70888). CRAFT_SHOW is not one of them. GUILDBANKFRAME_OPENED/_CLOSED are known but never fire there:
-- the guild bank opens through PLAYER_INTERACTION_MANAGER_FRAME_SHOW with Enum.PlayerInteractionType.GuildBanker.
E2E_KNOWN_EVENTS = {}
for _, e in ipairs({ "ADDON_LOADED", "PLAYER_LOGIN", "PLAYER_ENTERING_WORLD", "PLAYER_GUILD_UPDATE", "GUILD_ROSTER_UPDATE",
  "CHAT_MSG_ADDON", "TRADE_SKILL_SHOW", "GUILDBANKFRAME_OPENED", "GUILDBANKFRAME_CLOSED", "GUILDBANKBAGSLOTS_CHANGED",
  "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" }) do E2E_KNOWN_EVENTS[e] = true end
Enum = { PlayerInteractionType = { Merchant = 5, GuildBanker = 10 } }
C_Timer = { After = function(_, f) end, NewTimer = function() return { Cancel = function() end } end, NewTicker = function() end }
SlashCmdList = {}
UISpecialFrames = {}
tinsert = table.insert
GetItemInfoInstant = function(id) return id, nil, nil, nil, 100000 + id end
IsInGuild = function() return E2E_IN_GUILD end
GetGuildInfo = function(u) return "Example Guild", "Officer", 1 end
GuildControlGetNumRanks = function() return #E2E_RANKS end
GuildControlGetRankName = function(i) return E2E_RANKS[i] end
E2E_IN_GUILD = true
E2E_RANKS = { "Guild Master", " Officer ", "Raid Lead", "Guild Member", "Trial", "Alt" }
'''

# Extra stubs for the newer tests: a clock that tests move with E2E_ADVANCE, timers that fire when it passes them, and the
# game APIs the sync, loot and relay code read (a test may replace any of them).
EXTRA = r'''
E2E_ADV = 0
GetServerTime = function() return E2E_T0 + math.floor(E2E_ADV) end
time = function(t) if t then return os.time(t) end return GetServerTime() end
GetTime = function() return 12.5 + E2E_ADV end
local timers, seq = {}, 0
local function add(d, f, rep, n)
  seq = seq + 1
  local t = { at = GetTime() + (d or 0), f = f, rep = rep, d = d or 0, n = n, seq = seq }
  t.Cancel = function(self) self.cancelled = true end
  t.IsCancelled = function(self) return self.cancelled == true end
  timers[#timers + 1] = t
  return t
end
C_Timer = {
  After = function(d, f) add(d, f) end,
  NewTimer = function(d, f) return add(d, f) end,
  NewTicker = function(d, f, n) return add(d, f, true, n) end,
}
-- Runs every timer due within `sec` seconds, in time order, moving the clock as it goes.
function E2E_ADVANCE(sec)
  local stop = GetTime() + (sec or 0)
  for _ = 1, 200000 do
    local best, bestIdx
    local i = 1
    while i <= #timers do
      local t = timers[i]
      if t.cancelled then
        timers[i] = timers[#timers]
        timers[#timers] = nil
      else
        if t.at <= stop and (not best or t.at < best.at or (t.at == best.at and t.seq < best.seq)) then
          best, bestIdx = t, i
        end
        i = i + 1
      end
    end
    if not best then break end
    E2E_ADV = E2E_ADV + (best.at - GetTime())
    if best.rep then
      best.at = best.at + math.max(best.d, 0.001)
      if best.n then best.n = best.n - 1 if best.n <= 0 then best.cancelled = true end end
    else
      best.cancelled = true
    end
    if best.cancelled then
      timers[bestIdx] = timers[#timers]
      timers[#timers] = nil
    end
    best.f(best)
  end
  E2E_ADV = E2E_ADV + (stop - GetTime())
  local keep = {}
  for _, t in ipairs(timers) do if not t.cancelled then keep[#keep + 1] = t end end
  timers = keep
end
function E2E_PENDING_TIMERS() local n = 0 for _, t in ipairs(timers) do if not t.cancelled then n = n + 1 end end return n end
-- Addon messages: everything sent is recorded; E2E_DELIVER hands a message to the addon as CHAT_MSG_ADDON.
E2E_SENT = {}
C_ChatInfo = {
  RegisterAddonMessagePrefix = function() return true end,
  SendAddonMessage = function(prefix, msg, channel, target)
    assert(#msg <= 255, "addon message longer than 255 bytes")
    E2E_SENT[#E2E_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
    return true
  end,
}
function E2E_DELIVER(prefix, msg, channel, sender) E2E_FIRE("CHAT_MSG_ADDON", prefix, msg, channel, sender) end
-- Addon messages may hold any byte but NUL, so tests move them as hex.
local function hex(s) return (s:gsub(".", function(c) return string.format("%02x", c:byte()) end)) end
local function unhex(h) return (h:gsub("..", function(x) return string.char(tonumber(x, 16)) end)) end
function E2E_TAKE_SENT() local out = {} for i, m in ipairs(E2E_SENT) do out[i] = { prefix = m.prefix, hex = hex(m.msg), channel = m.channel, target = m.target } end E2E_SENT = {} return out end
function E2E_DELIVER_HEX(prefix, h, channel, sender) E2E_DELIVER(prefix, unhex(h), channel, sender) end
GetRealZoneText = function() return (E2E_INSTANCE and E2E_INSTANCE.zone) or "Eastern Kingdoms" end
GetSubZoneText = function() return E2E_SUBZONE or "" end
GetMinimapZoneText = function() return E2E_MINIMAP_ZONE or "" end
CombatLogGetCurrentEventInfo = function() if E2E_CLEU then return unpack(E2E_CLEU) end end
InCombatLockdown = function() return E2E_COMBAT == true end
-- E2E_INSTANCE = { name, typ ("raid"|"none"|...), mapId, max, zone }. typ "none" or unset is the open world:
-- GetInstanceInfo still returns the continent name, as the client does.
IsInInstance = function()
  local i = E2E_INSTANCE
  if i and i.typ and i.typ ~= "none" then return true, i.typ end
  return false, "none"
end
GetInstanceInfo = function()
  local i = E2E_INSTANCE
  if i and i.typ and i.typ ~= "none" then
    return i.name, i.typ, 0, "", i.max or 40, 0, false, i.mapId
  end
  return (i and i.name) or "Eastern Kingdoms", "none", 0, "", 0, 0, false, (i and i.mapId) or 0
end
IsInRaid = function() return E2E_RAID ~= nil end
IsInGroup = function() return E2E_RAID ~= nil or E2E_PARTY ~= nil end
GetNumGroupMembers = function() return E2E_RAID and #E2E_RAID or (E2E_PARTY and (#E2E_PARTY + 1) or 0) end
-- E2E_RAID = { { name, class file, guid, rank (2 leader, 1 assist), isML }, ... }
-- E2E_PARTY = { { name, class file, guid }, ... } for party1..party4 (nil in raid tests)
GetRaidRosterInfo = function(i)
  local m = E2E_RAID and E2E_RAID[i]
  if not m then return nil end
  return m[1], m[4] or 0, 1, 60, m[2], m[2], "Zone", true, false, nil, m[5] and true or false
end
UnitIsGroupLeader = function(u) return u == "player" and E2E_LEADER == true end
local function raidMember(u) local i = type(u) == "string" and tonumber(u:match("^raid(%d+)$")) return i and E2E_RAID and E2E_RAID[i] end
local function partyMember(u) local i = type(u) == "string" and tonumber(u:match("^party(%d+)$")) return i and E2E_PARTY and E2E_PARTY[i] end
UnitGUID = function(u) if u == nil or u == "player" then return E2E_GUID end local m = raidMember(u) or partyMember(u) return m and m[3] end
UnitName = function(u) if u == "player" then return E2E_NAME or "Testchar", nil end local m = raidMember(u) or partyMember(u) return m and m[1] end
local unitClass = UnitClass
UnitClass = function(u) if u == nil or u == "player" then return unitClass(u) end local m = raidMember(u) or partyMember(u) if m then return m[2], m[2] end end
date = os.date
UnitIsUnit = function(a, b)
  if a == b then return true end
  local ga, gb = UnitGUID(a), UnitGUID(b)
  if issecretvalue and (issecretvalue(ga) or issecretvalue(gb)) then return false end
  return ga ~= nil and ga == gb
end
GetLootMethod = function() return E2E_LOOT_METHOD or "group", E2E_ML_PARTY, E2E_ML_RAID end
GetNumLootItems = function() return E2E_LOOT and #E2E_LOOT or 0 end
-- E2E_LOOT = { { item = id, name = "...", quality = 4, icon = fileId }, ... }
GetLootSlotInfo = function(i) local l = E2E_LOOT and E2E_LOOT[i] if l then return l.icon or 134400, l.name, 1, nil, l.quality or 4 end end
GetLootSlotLink = function(i) local l = E2E_LOOT and E2E_LOOT[i] if l then return l.link or ("|cffa335ee|Hitem:" .. l.item .. "::::::::60:::::|h[" .. l.name .. "]|h|r") end end
GetLootThreshold = function() return 4 end
GetMasterLootCandidate = function(slot, i)
  if E2E_RAID then local m = E2E_RAID[i] return m and m[1] end
  if E2E_PARTY then
    if i == 1 then return E2E_NAME or "Testchar" end
    local m = E2E_PARTY[i - 1]
    return m and m[1]
  end
end
E2E_GIVEN = {}
GiveMasterLoot = function(slot, i) E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i } end
-- E2E_ITEMS[id] = { name, quality, icon[, bindType], classID = ..., subclassID = ..., itemType = ..., itemSubType = ... }
GetItemInfo = function(id)
  local n = tonumber(type(id) == "string" and id:match("item:(%d+)") or id)
  local i = E2E_ITEMS and E2E_ITEMS[n]
  if i then return i[1], "|cffa335ee|Hitem:" .. n .. "|h[" .. i[1] .. "]|h|r", i[2] or 4, 66, 60, i.itemType or "Armor", i.itemSubType or "Misc", 1, "", i[3] or 134400, 0, i.classID or 0, i.subclassID or 0, i.bindType or i[4] end
end
-- E2E_TALENTS = { { "Discipline", 11 }, { "Holy", 0 }, { "Shadow", 40 } }
GetTalentTabInfo = function(i) local t = E2E_TALENTS and E2E_TALENTS[i] if t then return t[1], "", t[2] end end
GetNumTalentTabs = function() return E2E_TALENTS and #E2E_TALENTS or 0 end
LOOT_ITEM = "%s receives loot: %s."
LOOT_ITEM_MULTIPLE = "%s receives loot: %sx%d."
LOOT_ITEM_SELF = "You receive loot: %s."
LOOT_ITEM_SELF_MULTIPLE = "You receive loot: %sx%d."
RANDOM_ROLL_RESULT = "%s rolls %d (%d-%d)"
ReloadUI = function() E2E_RELOADED = (E2E_RELOADED or 0) + 1 end
StaticPopupDialogs = {}
StaticPopup_Show = function(which, ...) E2E_POPUP = which return {} end
'''

# Events the addon may register. The first group is what tests/run.py lists (checked against the wowless data); the
# second is what A14 adds (Classic Era 1.15 API names, assumed present on the WoW Forever client: mockup risk R1,
# not checked against the wowless data here).
KNOWN_EVENTS = ["ADDON_LOADED", "PLAYER_LOGIN", "PLAYER_ENTERING_WORLD", "PLAYER_GUILD_UPDATE", "GUILD_ROSTER_UPDATE",
                "CHAT_MSG_ADDON", "TRADE_SKILL_SHOW", "GUILDBANKFRAME_OPENED", "GUILDBANKFRAME_CLOSED",
                "GUILDBANKBAGSLOTS_CHANGED", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW",
                "PLAYER_INTERACTION_MANAGER_FRAME_HIDE",
                "PLAYER_LOGOUT", "PLAYER_LEVEL_UP", "LOOT_OPENED", "LOOT_SLOT_CLEARED", "LOOT_CLOSED", "CHAT_MSG_LOOT",
                "CHAT_MSG_SYSTEM", "ENCOUNTER_START", "ENCOUNTER_END", "GROUP_ROSTER_UPDATE", "PLAYER_REGEN_DISABLED",
                "PLAYER_REGEN_ENABLED", "GET_ITEM_INFO_RECEIVED", "CHARACTER_POINTS_CHANGED", "UI_SCALE_CHANGED",
                "DISPLAY_SIZE_CHANGED",
                # master loot (Classic Era 1.15 API names; not checked against the wowless data here)
                "START_LOOT_ROLL", "CHAT_MSG_RAID", "CHAT_MSG_RAID_LEADER", "CHAT_MSG_PARTY", "CHAT_MSG_PARTY_LEADER",
                # Invite all redraws on a leader change (Classic Era 1.15 API name; not checked against the wowless data here)
                "PARTY_LEADER_CHANGED", "PARTY_LOOT_METHOD_CHANGED",
                # Test-raid boss kill and subzone detection (gated behind ns.TEST_RAIDS)
                "BOSS_KILL", "ZONE_CHANGED", "ZONE_CHANGED_INDOORS", "ZONE_CHANGED_NEW_AREA",
                # In-bag loot handoff and auto-trade (Classic Era 1.15 API names)
                "TRADE_SHOW", "TRADE_PLAYER_ITEM_CHANGED", "TRADE_TARGET_ITEM_CHANGED", "TRADE_ACCEPT_UPDATE", "TRADE_CLOSED", "TRADE_REQUEST_CANCEL",
                "UI_INFO_MESSAGE", "BAG_UPDATE", "BAG_UPDATE_DELAYED"]


def toc_files():
    """Lua files in .toc order, without the generated Config.lua and the uploader's Feed.lua."""
    out = []
    for line in open(os.path.join(ADDON_DIR, "Addon.toc.template"), encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        f = line.replace("\\", "/")
        if f in ("Config.lua", "Feed.lua"):
            continue
        out.append(f)
    return out


def new(label="luajit", guid=GUID, t0=T0, pubkey=FEED_PUB, feed_lua=None, db=None, ui=True, strict=None, site_url=None, test_raids=False):
    """A fresh runtime with the addon loaded.
    feed_lua: text of a Feed.lua (contract/SPEC.md 3.7.5), run before the addon files as the client would.
    db: Lua source of the <Addon>DB table (default: this character linked with SECRET).
    ui: load tests/wowui.lua (the frame-tree stub) when it exists.
    strict: a .toc file that doesn't exist is an error (False loads what exists; ns.E2E_MISSING lists the rest).
    site_url: the build config's site address (Config.lua ns.siteUrl); None leaves it out, as a build without one."""
    if strict is None:
        strict = os.environ.get("E2E_ALLOW_MISSING") != "1"
    lua = (LJ.LuaRuntime if label == "luajit" else L51.LuaRuntime)()
    g = lua.globals()
    g.E2E_GUID, g.E2E_T0 = guid, t0
    lua.execute(STUBS)
    lua.execute(EXTRA)
    if label != "luajit":
        lua.execute(open(os.path.join(HERE, "bitshim.lua")).read())
    lua.execute("E2E_KNOWN_EVENTS = {}")
    for e in KNOWN_EVENTS:
        g.E2E_KNOWN_EVENTS[e] = True
    if ui and os.path.exists(os.path.join(HERE, "wowui.lua")):
        lua.execute(open(os.path.join(HERE, "wowui.lua"), encoding="utf-8").read())
    ns = lua.table()
    ns.slash = lua.table_from(["/ga", "/guildaddon"])
    ns.sitePubKey = pubkey
    ns.title = "Guild Addon"
    if site_url is not None:
        ns.siteUrl = site_url
    if test_raids:
        ns.TEST_RAIDS = True
    run = lua.eval("function(src, name, ns) local f = assert(loadstring(src, name)) return f('%s', ns) end" % ADDON)
    if feed_lua is not None:
        run(feed_lua, "Feed.lua", ns)
    missing = []
    for f in toc_files():
        p = os.path.join(ADDON_DIR, f)
        if not os.path.exists(p):
            if strict:
                raise AssertionError("addon file listed in the .toc is missing: " + f)
            missing.append(f)
            continue
        run(open(p, encoding="utf-8").read(), f, ns)
    lua.execute("%sDB = %s" % (ADDON, db if db is not None else
                "{ chars = { [E2E_GUID] = { secret = '%s' } }, outbox = {}, settings = {} }" % SECRET))
    ns.E2E_MISSING = lua.table_from(missing)
    return lua, ns



def enter_raid(lua, name="Molten Core", map_id=409, typ="raid"):
    """Stand the player in a raid instance (or typ="none" for the open world). Does not fire events."""
    lua.eval("function(name, typ, id) E2E_INSTANCE = { name = name, typ = typ, mapId = id, max = 40 } end")(name, typ, map_id)

def leave_instance(lua, name="Eastern Kingdoms", map_id=0):
    """Stand the player in the open world. GetInstanceInfo returns the continent name with typ none."""
    enter_raid(lua, name, map_id, typ="none")
    lua.eval("function(z) if E2E_INSTANCE then E2E_INSTANCE.zone = z end end")(name)

def zone_change(lua):
    """Fire PLAYER_ENTERING_WORLD as the client does when zoning, so loot.syncPlace runs."""
    lua.globals().E2E_FIRE("PLAYER_ENTERING_WORLD", False, False)

def login(lua):
    """ADDON_LOADED for this addon, then PLAYER_LOGIN and PLAYER_ENTERING_WORLD, as the client does."""
    lua.eval("function(a) E2E_FIRE('ADDON_LOADED', a) E2E_FIRE('PLAYER_LOGIN') E2E_FIRE('PLAYER_ENTERING_WORLD', true, false) end")(ADDON)


def each(**kw):
    """(label, lua, ns) for LuaJIT and Lua 5.1, each freshly loaded."""
    for label in ("luajit", "lua51"):
        lua, ns = new(label, **kw)
        yield label, lua, ns
