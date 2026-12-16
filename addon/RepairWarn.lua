-- Guild-raid repair warning: when the player first joins a scheduled guild raid group (a raid group where at least half
-- of the members, counting the player, are in the player's guild, and the site has a raid night on now, [start - 1 h,
-- end + 4 h], that the player is signed up for or on the roster of) and any equipped item has durability below THRESHOLD
-- at that join moment, show a dismissible StaticPopup (no chat line). A pug, or a guild raid the player isn't in
-- tonight's raid for, never warns.
-- Fires at most once per scheduled raid night: each checked raid ("<group>:<event>:<start>") is persisted per character
-- GUID in db.repairWarn (outside db.settings so it survives Core.lua's SETTINGS whitelist across /reload) and never
-- cleared by transient states, zoning, deaths/releases, or leaving and re-entering the same raid group. Only a different
-- scheduled raid (another event id or another night) may warn again.
local ADDON, ns = ...

-- Single durability threshold for "needs repair": any equipped item with durability below this fraction of max
-- (1.0 = below 100%, i.e. any damage at all: current < max, including broken items at 0). Change this one constant to
-- adjust the rule.
local THRESHOLD = 1.0
local FIRST_SLOT, LAST_SLOT = 1, 19
local POPUP = ADDON .. "_REPAIR_WARN"
local WARN_TEXT = "Your gear is not fully repaired"

local function num(f, ...)
  if type(f) ~= "function" then return 0 end
  local ok, n = pcall(f, ...)
  if not ok or ns.unusable(n) then return 0 end
  return tonumber(n) or 0
end

local function yes(f, ...)
  if type(f) ~= "function" then return nil end
  local ok, v = pcall(f, ...)
  if not ok or ns.unusable(v) then return nil end
  return v and true or false
end

local function inRaid()
  local v = yes(IsInRaid)
  if v ~= nil then return v end
  return num(GetNumRaidMembers) > 0
end

local function raidCount()
  if type(GetNumGroupMembers) == "function" then return num(GetNumGroupMembers) end
  return num(GetNumRaidMembers)
end

local function shortName(s)
  if ns.unusable(s) or type(s) ~= "string" or s == "" then return nil end
  return s:match("^([^%-]+)") or s
end

local function playerName()
  if type(UnitName) == "function" then
    local ok, n = pcall(UnitName, "player")
    if ok then
      local s = shortName(n)
      if s then return s end
    end
  end
  if type(UnitFullName) == "function" then
    local ok, n = pcall(UnitFullName, "player")
    if ok then return shortName(n) end
  end
  return nil
end

local function playerGuid()
  if type(UnitGUID) ~= "function" then return nil end
  local ok, g = pcall(UnitGUID, "player")
  if ok and not ns.unusable(g) and type(g) == "string" and g ~= "" then return g end
  return nil
end

-- Returns guildName (string or nil), inGuild (boolean).
local function playerGuild()
  if not yes(IsInGuild) then return nil, false end
  if type(GetGuildInfo) ~= "function" then return nil, true end
  local ok, g = pcall(GetGuildInfo, "player")
  if ok and not ns.unusable(g) and type(g) == "string" and g ~= "" then return g, true end
  return nil, true
end

local function unitGuild(unit)
  if type(GetGuildInfo) ~= "function" then return nil end
  local ok, g = pcall(GetGuildInfo, unit)
  if ok and not ns.unusable(g) and type(g) == "string" and g ~= "" then return g end
  return nil
end

local function raidMemberName(i, unit)
  if type(GetRaidRosterInfo) == "function" then
    local ok, n = pcall(GetRaidRosterInfo, i)
    if ok then
      local s = shortName(n)
      if s then return s end
    end
  end
  if type(UnitName) == "function" then
    local ok, n = pcall(UnitName, unit)
    if ok then return shortName(n) end
  end
  return nil
end

local function rosterSet()
  local set, count = {}, 0
  if type(ns.guildMembers) == "function" then
    local ok, list = pcall(ns.guildMembers)
    if ok and type(list) == "table" then
      for _, m in ipairs(list) do
        local s = type(m) == "table" and shortName(m.name)
        if s then
          set[s:lower()] = true
          count = count + 1
        end
      end
    end
  end
  return set, count > 0
end

local lastAsk = -1e9
local function requestRoster()
  if not yes(IsInGuild) then return end
  local now = (type(GetTime) == "function" and num(GetTime)) or 0
  if now - lastAsk < 10 then return end
  lastAsk = now
  local fn = (C_GuildInfo and C_GuildInfo.GuildRoster) or GuildRoster
  if type(fn) == "function" then pcall(fn) end
end

-- Returns "not-raid", "no", "yes", or "unknown" (when membership cannot be determined yet, e.g. guild roster unloaded).
local function guildRaidStatus()
  if not inRaid() then return "not-raid" end
  local n = raidCount()
  if n <= 0 then return "unknown" end
  local myGuild, inGuild = playerGuild()
  if not inGuild then return "no" end
  if not myGuild then
    requestRoster()
    return "unknown"
  end

  local myName = playerName()
  local myNameLow = myName and myName:lower() or nil
  local roster, rosterLoaded = rosterSet()
  local guildCount, unknownCount = 0, 0

  for i = 1, n do
    local unit = "raid" .. i
    if yes(UnitIsUnit, unit, "player") then
      guildCount = guildCount + 1
    else
      local g = unitGuild(unit)
      if g then
        if g == myGuild then guildCount = guildCount + 1 end
      else
        local name = raidMemberName(i, unit)
        local low = name and name:lower() or nil
        if low and myNameLow and low == myNameLow then
          guildCount = guildCount + 1
        elseif low and rosterLoaded then
          if roster[low] then guildCount = guildCount + 1 end
        else
          unknownCount = unknownCount + 1
        end
      end
    end
  end

  if guildCount * 2 >= n then return "yes" end
  if (guildCount + unknownCount) * 2 < n then return "no" end
  if not rosterLoaded then requestRoster() end
  return "unknown"
end

-- True when any equipped item (slots 1..19) has durability below THRESHOLD. Items with no durability (nil) are skipped.
local function needsRepair()
  if type(GetInventoryItemDurability) ~= "function" then return false end
  for slot = FIRST_SLOT, LAST_SLOT do
    local ok, cur, max = pcall(GetInventoryItemDurability, slot)
    if ok and not ns.unusable(cur) and not ns.unusable(max) and type(cur) == "number" and type(max) == "number" and max > 0 then
      if THRESHOLD >= 1 then
        if cur < max then return true end
      elseif (cur / max) < THRESHOLD then
        return true
      end
    end
  end
  return false
end

local function warn()
  if type(StaticPopupDialogs) == "table" and type(StaticPopup_Show) == "function" then
    StaticPopupDialogs[POPUP] = StaticPopupDialogs[POPUP] or {
      text = WARN_TEXT,
      button1 = OKAY or "OK",
      timeout = 0,
      whileDead = true,
      hideOnEscape = true,
      preferredIndex = 3,
    }
    pcall(StaticPopup_Show, POPUP)
  end
end

-- A raid night on the site that is on now and that this player is signed up for or on the roster of (any instance: the
-- group forms before the raid walks in). Uses the same night window as the loot tracker (feed.raidAt).
-- Returns a stable key "<group>:<event>:<start>" identifying that scheduled raid night, or nil when none is active.
local function scheduledRaidKey(guid)
  if not (ns.feed and ns.feed.raidAt and type(GetServerTime) == "function") then return nil end
  local now = num(GetServerTime)
  if now <= 0 then return nil end
  local ok, raid, event, occ = pcall(ns.feed.raidAt, now, nil, guid, { member = true })
  if not ok or ns.unusable(raid) or type(raid) ~= "table" then return nil end
  local start
  if not ns.unusable(occ) and type(occ) == "table" and not ns.unusable(occ.start) and type(occ.start) == "number" then
    start = occ.start
  elseif not ns.unusable(raid.next) and type(raid.next) == "table" then
    for _, e in ipairs(raid.next) do
      if type(e) == "table" and not e.cancelled and (event == nil or e.event == event) then
        local s, en = e.start or 0, e["end"] or 0
        if now >= s - 3600 and now <= en + 4 * 3600 and type(e.start) == "number" then
          start = e.start
          break
        end
      end
    end
  end
  local g = (not ns.unusable(raid.group) and raid.group ~= nil) and tostring(raid.group) or ""
  local ev = (not ns.unusable(event) and event ~= nil) and tostring(event) or ""
  local night = start and string.format("%d", start) or ""
  return g .. ":" .. ev .. ":" .. night
end

local PRUNE_AGE = 14 * 86400
local enteredWorld = false
local joinState = nil -- { guid = string, damaged = boolean, checked = boolean }

local function pruneSeen(seen, now)
  if now <= 0 then return end
  for k, t in pairs(seen) do
    if type(t) ~= "number" or (now - t) > PRUNE_AGE then
      seen[k] = nil
    end
  end
end

local function check(event)
  if event == "PLAYER_ENTERING_WORLD" or event == "GROUP_ROSTER_UPDATE" then
    enteredWorld = true
  elseif event == "FEED_CHANGED" and not enteredWorld then
    return
  end
  local d = ns.db and ns.db()
  local guid = playerGuid()
  if not d or not guid then return end
  if type(d.repairWarn) ~= "table" then d.repairWarn = {} end
  if type(d.repairWarn[guid]) ~= "table" then d.repairWarn[guid] = {} end

  if not inRaid() then
    -- Reset the in-memory join snapshot only on an explicit roster leave (or direct check), never on zoning or
    -- unrelated roster/feed events where IsInRaid() can transiently read false. Never clear d.repairWarn[guid].
    if event == "GROUP_ROSTER_UPDATE" or event == nil then
      joinState = nil
    end
    return
  end

  -- Snapshot durability at the moment the player is first seen in a raid group (even if the guild roster or site feed
  -- hasn't finished loading yet), so damage taken later before the feed loads never causes a mid-raid warning.
  if not joinState or joinState.guid ~= guid then
    joinState = { guid = guid, damaged = needsRepair(), checked = false }
  end

  local status = guildRaidStatus()
  if status ~= "yes" then return end

  local key = scheduledRaidKey(guid)
  if not key then return end

  local seen = d.repairWarn[guid]
  if seen[key] then
    joinState.checked = true
    return
  end
  if joinState.checked then return end

  local now = num(GetServerTime)
  pruneSeen(seen, now)
  seen[key] = now
  joinState.checked = true

  local s = ns.settings and ns.settings()
  if s and s.repairWarn == false then return end
  if joinState.damaged and needsRepair() then warn() end
end

ns.repairWarn = {
  THRESHOLD = THRESHOLD,
  POPUP = POPUP,
  WARN_TEXT = WARN_TEXT,
  needsRepair = needsRepair,
  guildRaidStatus = guildRaidStatus,
  scheduledRaidKey = scheduledRaidKey,
  check = check,
}

ns.on("GROUP_ROSTER_UPDATE", function() check("GROUP_ROSTER_UPDATE") end)
ns.on("GUILD_ROSTER_UPDATE", function() check("GUILD_ROSTER_UPDATE") end)
ns.on("PLAYER_GUILD_UPDATE", function() check("PLAYER_GUILD_UPDATE") end)
ns.on("PLAYER_ENTERING_WORLD", function() check("PLAYER_ENTERING_WORLD") end)

ns.ready = ns.ready or {}
table.insert(ns.ready, function()
  if ns.feed and type(ns.feed.onChange) == "table" then
    table.insert(ns.feed.onChange, function() check("FEED_CHANGED") end)
  end
end)

if ns.commands then
  ns.commands.repairwarn = function(arg)
    arg = (arg or ""):lower()
    if arg == "on" or arg == "off" then ns.settings().repairWarn = (arg == "on") end
    ns.print("Guild-raid repair warning is " .. (ns.settings().repairWarn ~= false and "on" or "off") .. ". " .. ns.cmd .. " repairwarn on|off")
  end
end
