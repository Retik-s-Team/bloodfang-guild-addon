-- Master loot by the guild's loot rules (contract/SPEC.md 3.8; rules sections 8-11; mockups addon-loot-v1 e, e2, e-pass*,
-- e-raider, d2*, d3). The master looter's addon works out who is in line for each item from the signed `wishlists` feed
-- section, prompts the raiders over addon messages (raid chat for raiders without the addon), reads their /roll lines and
-- records the decision on the loot tracker's row, which goes to the site in a `loot` v2 string (Loot.lua).
--
-- Award order per item: a council item goes to the loot council's choice of any present raid member; else the best
-- (lowest) open wishlist rank among present raid members with wishlist priority (one raider: no roll; two or more: Roll /
-- Pass, /roll 1-100, ties at the top roll again); pass or no answer drops a raider and the next rank is prompted; MS / OS
-- (/roll 100 beats every /roll 99) opens when nobody present is listed, everyone listed passed, or the master looter
-- overrides with a reason; Bank (bind-on-equip only) and Disenchant give to the characters set in Settings > Loot, and
-- before everyone listed passed they too need a reason, as does a hand-recorded rank-roll below the best remaining rank.
-- A character without wishlist priority gets an ordinary item only as MS / OS. Every game call is guarded.
local _, ns = ...
local ml = {}
ns.ml = ml
local loot = ns.loot

ml.REASON_MIN, ml.REASON_MAX = 3, 200
ml.DEFAULT_ROLL_TIME = 60 -- the Classic group-loot (Need/Greed) roll time, used until START_LOOT_ROLL reports one
ml.MSG = { hello = "MLV", here = "MLY", prompt = "MLP", answer = "MLA", ended = "MLE", drop = "MLD",
  confirm = "MLC", confirmAns = "MLCA", confirmEnd = "MLCE" }
local V = "1" -- version field of every master-loot addon message (SPEC 3.8.6)
local DECISIONS = { ["rank-roll"] = true, council = true, ["ms-roll"] = true, ["os-roll"] = true, bank = true, disenchant = true, override = true }
ml.DECISIONS = DECISIONS
-- The `loot` v1 method each decision is sent with (SPEC 3.8.3): the site's older readers keep working.
local METHOD = { ["rank-roll"] = "MS", council = "COUNCIL", ["ms-roll"] = "MS", ["os-roll"] = "OS", bank = "BANK", disenchant = "DE", override = "MS" }
ml.METHOD = METHOD

local items = {}   -- row k -> { passed = { name = true }, prompt = pid, confirm = cid, confirmNotice, allPassed, nobody, early = reason }
local prompts = {} -- pid -> a prompt round (master looter side)
local inbox = {}   -- pid -> a prompt this client received (raider side, the master looter's own included)
local confirms = {} -- cid -> a pending wishlist confirmation (master looter side)
local confirmInbox = {} -- cid -> a pending wishlist confirmation this client received (winner side)
local confirmSeq = 0
local lastDirectNotice = nil
local seenAddonFull = {}  -- fkey(sender) -> true: any addon message seen from this player this raid
local seenAddonFirst = {} -- nkey(sender) -> fkey or "*": first-word index for surname-safe matching
local wasInGroup = false
local helloAt = -1e9

local function db() return ns.db() end
local function now() return GetServerTime() end
local function clock() return GetTime and GetTime() or now() end
local function pass(ok, ...) if ok then return ... end end
local function call(fn, ...) if type(fn) ~= "function" then return nil end return pass(pcall(fn, ...)) end -- keeps every return value, nils too
local function short(n) if type(n) ~= "string" or n == "" then return nil end return n:match("^([^%-]+)") or n end
local function lower(n) return n and n:lower() or nil end
local function nkey(n)
  if ns.nameKey then return ns.nameKey(n) end
  local s = short(n)
  local first = s and s:match("^%s*([^%s]+)")
  return first and first:lower() or nil
end
local function fkey(n)
  if ns.fullNameKey then return ns.fullNameKey(n) end
  local s = short(n)
  if not s then return nil end
  s = s:gsub("^%s+", ""):gsub("%s+$", "")
  return s ~= "" and s:lower() or nil
end
local function sameName(a, b)
  local fa, fb = fkey(a), fkey(b)
  if not fa or not fb then return false end
  if fa == fb then return true end
  if fa:find("%s") and fb:find("%s") then return false end
  local na, nb = nkey(a), nkey(b)
  return na ~= nil and na == nb
end
local function promptKey(p, who)
  if not p or not p.set then return nil end
  local fk = fkey(who)
  if fk and p.set[fk] then return fk end
  local nk = nkey(who)
  if not nk then return nil end
  if p.set[nk] then return nk end
  -- Reverse fallback: prompt holds "First Last", chat/roll came in as "First" (unambiguous only).
  if fk and not fk:find("%s") then
    local found, count = nil, 0
    for k in pairs(p.set) do
      if k:sub(1, #nk + 1) == nk .. " " then found, count = k, count + 1 end
    end
    if count == 1 then return found end
  end
  return nil
end
local function changed() if loot.changed then loot.changed() end end
local function utf8len(s) local _, n = s:gsub("[^\128-\191]", "") return n end
local function me()
  local n = call(UnitName, "player")
  if type(n) ~= "string" or (ns.unusable and ns.unusable(n)) then return nil end
  return short(n)
end
local function store() local d = db() d.loot = d.loot or { sessions = {} } return d.loot end

-- ---------- reasons and roll time ----------
-- A reason: free text, 3 to 200 characters after trimming (control characters count as spaces). Returns it trimmed, or
-- nil and "reason".
function ml.reason(s)
  if type(s) ~= "string" then return nil, "reason" end
  local t = s:gsub("%c", " "):gsub("^%s+", ""):gsub("%s+$", "")
  local n = utf8len(t)
  if n < ml.REASON_MIN or n > ml.REASON_MAX then return nil, "reason" end
  return t
end

-- Seconds raiders have to answer: half of the client's own group-loot roll time when the addon has seen a
-- START_LOOT_ROLL (kept in the account's saved variables), else half of DEFAULT_ROLL_TIME (30 s), rounded half up and
-- never below 5 s.
function ml.rollTime()
  local t = tonumber(store().rollTime)
  local base = (t and t >= 5 and t <= 600) and t or ml.DEFAULT_ROLL_TIME
  return math.max(5, math.floor(base / 2 + 0.5))
end
ns.on("START_LOOT_ROLL", function(_, rollTime)
  local t = tonumber(rollTime)
  if not t then return end
  if t > 1000 then t = t / 1000 end -- the client reports milliseconds
  t = math.floor(t + 0.5)
  if t >= 5 and t <= 600 then store().rollTime = t end
end)

-- ---------- who is who ----------
function ml.mlName()
  if ns.group and ns.group.masterLooter then return (ns.group.masterLooter()) end
  local method, party, raid = ns.getLootMethod()
  if method ~= "master" then return nil end
  if type(raid) == "number" and not (ns.unusable and ns.unusable(raid)) and raid > 0 then
    return short(call(UnitName, "raid" .. raid))
  end
  if type(party) == "number" and not (ns.unusable and ns.unusable(party)) then
    if party == 0 then return me() end
    if party > 0 then return short(call(UnitName, "party" .. party)) end
  end
end
function ml.isMasterLoot() return ns.getLootMethod() == "master" end
local function fromML(sender)
  local m, unit, isMe
  if ns.group and ns.group.masterLooter then
    m, unit, isMe = ns.group.masterLooter()
  else
    m = ml.mlName()
  end
  if m ~= nil then return sameName(sender, m) end
  -- On WoW Forever, the master looter's unit name (UnitName/GetRaidRosterInfo) can be secret/unreadable on non-ML
  -- clients even while GetLootMethod confirms master loot on another unit (unit ~= nil, isMe == false).
  -- Accept the sender when it does not match any known non-ML group member.
  if unit ~= nil and isMe == false and ml.isMasterLoot() then
    local sf = fkey(sender)
    if not sf then return false end
    for _, mem in ipairs(ml.roster()) do
      if mem.unit ~= unit and not mem.isML and mem.name then
        local mf = fkey(mem.name)
        if mf == sf or (not mem.isMe and sameName(sender, mem.name)) then
          return false
        end
      end
    end
    return true
  end
  return false
end

-- Characters in the group now: { name, guid, class, unit }.
function ml.roster()
  if ns.group and ns.group.members then return ns.group.members() end
  local out = {}
  local _, c = call(UnitClass, "player")
  out[1] = { name = me(), guid = call(UnitGUID, "player"), class = c, unit = "player" }
  return out
end
function ml.inRaid(name)
  local fk = fkey(name)
  if not fk then return nil end
  local roster = ml.roster()
  for _, m in ipairs(roster) do if fkey(m.name) == fk then return m end end
  local nk = nkey(name)
  local nameHasSpace = fk:find("%s") ~= nil
  local match, count = nil, 0
  for _, m in ipairs(roster) do
    local mf = fkey(m.name)
    if mf and nkey(m.name) == nk and not (nameHasSpace and mf:find("%s")) then
      match, count = m, count + 1
    end
  end
  if count == 1 then return match end
end
-- The raid group of tonight's raid on the site (the loot session's, else the feed's schedule).
function ml.group()
  local s = loot.current()
  if s and s.group then return s.group end
  local inst, mapId
  if loot.instanceInfo then inst, mapId = loot.instanceInfo() end
  if inst and loot.instanceLabel then inst = loot.instanceLabel({ instance = inst, mapId = mapId }) or inst end
  local r = ns.feed.raidAt(now(), inst, call(UnitGUID, "player"))
  return r and r.group
end

-- ---------- wishlists (feed section `wishlists`, SPEC 3.8.5) ----------
function ml.wishlists()
  local w = ns.feed.get("wishlists")
  if type(w) == "table" and type(w.lists) == "table" then return w end
end
-- Council item: true / false, nil without wishlist data.
function ml.isCouncil(item)
  local w = ml.wishlists()
  if not w then return nil end
  for _, id in ipairs(w.council or {}) do if id == item then return true end end
  return false
end
local BIND_LABELS = {
  [0] = "Does not bind",
  [1] = "Binds when picked up",
  [2] = "Binds when equipped",
  [3] = "Binds when used",
  [4] = "Quest item",
}
local BANKABLE_BIND = { [0] = true, [2] = true, [3] = true }
local function itemBindType(item, link)
  local bind = select(14, ns.getItemInfo(item))
  if type(bind) == "number" and not (ns.unusable and ns.unusable(bind)) then return bind end
  if link then
    bind = select(14, ns.getItemInfo(link))
    if type(bind) == "number" and not (ns.unusable and ns.unusable(bind)) then return bind end
  end
  return nil
end
-- Bankable (tradeable): the feed's items[].boe, else the client's item info (bindType 0/2/3), else nil (unknown: Bank stays off).
function ml.isBoe(item, link)
  local w = ml.wishlists()
  for _, it in ipairs((w and w.items) or {}) do
    if it.id == item and it.boe ~= nil then return it.boe == true end
  end
  local bind = itemBindType(item, link)
  if bind ~= nil then return BANKABLE_BIND[bind] == true end
  return nil
end
-- Human-readable binding label for the popup and roll prompt, or nil when unknown.
function ml.bindLabel(item, link)
  local w = ml.wishlists()
  for _, it in ipairs((w and w.items) or {}) do
    if it.id == item and it.boe ~= nil then return it.boe == true and "Binds when equipped" or "Binds when picked up" end
  end
  local bind = itemBindType(item, link)
  if bind ~= nil then return BIND_LABELS[bind] end
  return nil
end
function ml.isUnique(item)
  local w = ml.wishlists()
  for _, it in ipairs((w and w.items) or {}) do if it.id == item then return it.unique == true end end
  return false
end
local function listOf(w, guid, name)
  if not w then return nil end
  if guid then for _, l in ipairs(w.lists) do if l.guid == guid then return l end end end
  local fk = fkey(name)
  if fk then for _, l in ipairs(w.lists) do if fkey(l.name) == fk then return l end end end
  local n = nkey(name)
  if n then
    local nameHasSpace = fk and fk:find("%s") ~= nil
    for _, l in ipairs(w.lists) do
      local lf = fkey(l.name)
      if nkey(l.name) == n and not (nameHasSpace and lf and lf:find("%s")) then return l end
    end
  end
end
function ml.listFor(name, guid) return listOf(ml.wishlists(), guid, name) end
-- Wishlist priority this phase (rules section 6): a list with at least one entry and `priority` not false.
function ml.hasPriority(name, guid)
  local l = ml.listFor(name, guid)
  return l ~= nil and l.priority ~= false and type(l.entries) == "table" and #l.entries > 0
end
local function yes(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, v = pcall(fn, ...)
  if not ok or (ns.unusable and ns.unusable(v)) then return nil end
  return v and true or false
end
local function selfRosterName()
  local pg = call(UnitGUID, "player")
  if type(pg) ~= "string" or (ns.unusable and ns.unusable(pg)) then pg = nil end
  for _, m in ipairs(ml.roster()) do
    if m.isMe or m.unit == "player" or (m.unit and yes(UnitIsUnit, m.unit, "player") == true) or (pg and m.guid and m.guid == pg) then
      if m.name then return m.name end
    end
  end
  return me()
end
local function isSelfName(who)
  local wf = fkey(who)
  if not wf then return false end
  local my = selfRosterName()
  local myf = fkey(my)
  if myf and wf == myf then return true end
  local roster = ml.roster()
  for _, m in ipairs(roster) do
    if not m.isMe and m.name and fkey(m.name) == wf then return false end
  end
  if my and sameName(who, my) then return true end
  return false
end
local function usableStr(v)
  if ns.usableStr then return ns.usableStr(v) end
  if type(v) ~= "string" or (ns.unusable and ns.unusable(v)) or v == "" then return nil end
  return v
end
local function unitGuild(unit)
  if type(GetGuildInfo) ~= "function" or not unit then return nil end
  local ok, g = pcall(GetGuildInfo, unit)
  if ok then return usableStr(g) end
  return nil
end
local function rosterSet()
  local set, count = {}, 0
  if type(ns.guildMembers) == "function" then
    local ok, list = pcall(ns.guildMembers)
    if ok and type(list) == "table" then
      for _, m in ipairs(list) do
        local k = type(m) == "table" and nkey(m.name)
        if k then
          set[k] = true
          count = count + 1
        end
      end
    end
  end
  return set, count > 0
end
local lastRosterAsk = -1e9
local function requestRoster()
  if not yes(IsInGuild) then return end
  local t = clock()
  if t - lastRosterAsk < 10 then return end
  lastRosterAsk = t
  local fn = (C_GuildInfo and C_GuildInfo.GuildRoster) or GuildRoster
  if type(fn) == "function" then pcall(fn) end
end
-- Guild check for present raid members (owner decision 2026-12-17): a present raider is eligible for wishlist priority
-- when they are in the player's guild, regardless of list.groups. If the player is not in a guild or membership cannot
-- be determined (roster not loaded yet, APIs missing), do not reject the raider.
local function guildCheckContext()
  if yes(IsInGuild) ~= true then return { active = false } end
  return { active = true, myGuild = unitGuild("player"), myNameLow = nkey(me()) }
end
local function inPlayerGuild(m, ctx)
  if not ctx.active then return true end
  if m.unit and yes(UnitIsUnit, m.unit, "player") then return true end
  local low = nkey(m.name)
  if low and ctx.myNameLow and low == ctx.myNameLow then return true end
  local g = m.unit and unitGuild(m.unit)
  if g and ctx.myGuild then return g == ctx.myGuild end
  if ctx.roster == nil then ctx.roster, ctx.rosterLoaded = rosterSet() end
  if ctx.rosterLoaded then
    if not low then return true end
    return ctx.roster[low] == true
  end
  requestRoster()
  return true
end
-- A list's best open copy of an item, and whether it holds received or struck copies.
-- `won` = copies of this item already awarded to this character in the current raid session (A10).
local function entryFor(l, item, won, unique)
  local open, received, struck = {}, false, false
  for _, e in ipairs(l.entries or {}) do
    if type(e) == "table" and e[1] == item then
      local st = e[4] or 0
      if st == 0 then
        open[#open + 1] = e
      elseif st == 2 then received = true
      else struck = true end
    end
  end
  table.sort(open, function(a, b)
    if (a[2] or 0) ~= (b[2] or 0) then return (a[2] or 0) < (b[2] or 0) end
    return (a[3] or 0) < (b[3] or 0)
  end)
  won = won or 0
  if won > 0 then
    received = true
    if unique then return nil, true, struck end
    return open[won + 1], true, struck
  end
  return open[1], received, struck
end

-- Copies of `item` already awarded in the current raid session (not yet reflected in the wishlists feed).
local function sessionWins(item)
  local byGuid, byName = {}, {}
  local s = loot.current and loot.current()
  if not (s and type(s.rows) == "table") then return byGuid, byName end
  local wSec = ns.feed and ns.feed.section and ns.feed.section("wishlists")
  local wT = (wSec and wSec.t) or 0
  for _, r in ipairs(s.rows) do
    local strikes = r.decision and (r.decision ~= "bank" and r.decision ~= "disenchant")
      or (not r.decision and r.winner and r.method ~= "BANK" and r.method ~= "DE")
    -- Skip rows whose upload already preceded a newer wishlists section from the site.
    local alreadyInFeed = r.sentAt and wT > r.sentAt
    if r.item == item and not r.gone and not (loot.rowBelowThreshold and loot.rowBelowThreshold(r)) and strikes and not alreadyInFeed then
      if r.winner then byGuid[r.winner] = (byGuid[r.winner] or 0) + 1 end
      local n = fkey(r.wname)
      if n then byName[n] = (byName[n] or 0) + 1 end
    end
  end
  return byGuid, byName
end

local function slotLink(k)
  for slot = 1, call(GetNumLootItems) or 0 do
    if loot.slotRow and loot.slotRow(slot) == k then return usableStr(call(GetLootSlotLink, slot)) end
  end
  local be = loot.bagEntryForRow and loot.bagEntryForRow(k)
  if be and be.itemLink then return be.itemLink end
  local r = loot.row and loot.row(k)
  if r and r.link then return r.link end
end

-- ---------- item usability (class restriction tooltip + level 60 armor/shield proficiency) ----------
local CLASS_CAN_ARMOR = {
  WARRIOR = { [1] = true, [2] = true, [3] = true, [4] = true, [6] = true },
  PALADIN = { [1] = true, [2] = true, [3] = true, [4] = true, [6] = true },
  HUNTER  = { [1] = true, [2] = true, [3] = true },
  SHAMAN  = { [1] = true, [2] = true, [3] = true, [6] = true },
  ROGUE   = { [1] = true, [2] = true },
  DRUID   = { [1] = true, [2] = true },
  PRIEST  = { [1] = true },
  MAGE    = { [1] = true },
  WARLOCK = { [1] = true },
}
local ARMOR_CHECKED = { [1] = true, [2] = true, [3] = true, [4] = true, [6] = true }
local ARMOR_SUB_BY_NAME = { cloth = 1, leather = 2, mail = 3, plate = 4, shield = 6, shields = 6 }

local function stripColor(s)
  return s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
end

local function normalizeClass(raw)
  local s = usableStr(raw)
  if not s then return nil end
  s = stripColor(s):gsub("^%s+", ""):gsub("%s+$", ""):gsub("%.$", "")
  if s == "" then return nil end
  local up = s:upper()
  if CLASS_CAN_ARMOR[up] then return up end
  local low = s:lower()
  for _, tbl in ipairs({ _G.LOCALIZED_CLASS_NAMES_MALE or false, _G.LOCALIZED_CLASS_NAMES_FEMALE or false }) do
    if type(tbl) == "table" then
      for tok, loc in pairs(tbl) do
        if CLASS_CAN_ARMOR[tok] and type(loc) == "string" and loc:lower() == low then return tok end
      end
    end
  end
  return nil
end

local function playerClass(classVal, unit)
  local tok = normalizeClass(classVal)
  local loc = usableStr(classVal)
  if (not tok or not loc) and unit and type(UnitClass) == "function" then
    local uLoc, uFile = call(UnitClass, unit)
    uLoc, uFile = usableStr(uLoc), usableStr(uFile)
    if not tok then tok = normalizeClass(uFile) or normalizeClass(uLoc) end
    if uLoc then loc = uLoc end
  end
  return tok, loc
end

local function linkForItem(item)
  if not item then return nil end
  for slot = 1, call(GetNumLootItems) or 0 do
    local l = usableStr(call(GetLootSlotLink, slot))
    if l and tonumber(l:match("item:(%d+)")) == item then return l end
  end
  local s = loot.current and loot.current()
  if s and type(s.rows) == "table" then
    for _, r in ipairs(s.rows) do
      if r.item == item and not r.gone then
        local l = slotLink(r.k)
        if l then return l end
      end
    end
  end
  return nil
end

local function itemInfoFields(item, link)
  local function read(q)
    if not q then return nil end
    local _, ilink, _, _, _, itype, isub, _, _, _, _, cid, scid = ns.getItemInfo(q)
    if ilink ~= nil or itype ~= nil or cid ~= nil then
      return usableStr(ilink), usableStr(itype), usableStr(isub),
        (type(cid) == "number" and not (ns.unusable and ns.unusable(cid))) and cid or nil,
        (type(scid) == "number" and not (ns.unusable and ns.unusable(scid))) and scid or nil
    end
  end
  local ilink, itype, isub, cid, scid = read(item)
  if (cid == nil or ilink == nil) and link then
    local il2, it2, is2, c2, s2 = read(link)
    ilink = ilink or il2
    if cid == nil and c2 ~= nil then
      itype, isub, cid, scid = it2, is2, c2, s2
    elseif itype == nil and it2 ~= nil then
      itype, isub = it2, is2
    end
  end
  return ilink, itype, isub, cid, scid
end

local function armorSubclass(itype, isub, cid, scid)
  if cid ~= nil and scid ~= nil then
    if cid == 4 and ARMOR_CHECKED[scid] then return scid end
    return nil
  end
  if itype and isub then
    local armorLoc = usableStr(_G.ARMOR)
    if itype:lower() == "armor" or (armorLoc and itype == armorLoc) then
      return ARMOR_SUB_BY_NAME[isub:lower()]
    end
  end
  return nil
end

local scanTip
local tooltipCache = {}
ns.on("GET_ITEM_INFO_RECEIVED", function() tooltipCache = {} end)

local function scanTooltipClasses(link)
  if not link or type(CreateFrame) ~= "function" then return nil, 0 end
  if scanTip == nil then
    local ok, tip = pcall(CreateFrame, "GameTooltip", (ns.name or "Addon") .. "MLScanTip", nil, "GameTooltipTemplate")
    if ok and tip and tip.SetOwner and tip.SetHyperlink and tip.NumLines then
      if tip.Hide then pcall(tip.Hide, tip) end
      scanTip = tip
    else
      scanTip = false
    end
  end
  if not scanTip then return nil, 0 end
  local ok = pcall(function()
    scanTip:SetOwner(_G.WorldFrame or _G.UIParent, "ANCHOR_NONE")
    scanTip:ClearLines()
    scanTip:SetHyperlink(link)
  end)
  if not ok then
    if scanTip.Hide then pcall(scanTip.Hide, scanTip) end
    return nil, 0
  end
  local tipName = scanTip.GetName and scanTip:GetName()
  local nLines = call(scanTip.NumLines, scanTip) or 0
  local locPat
  local rawFmt = usableStr(_G.ITEM_CLASSES_ALLOWED)
  if rawFmt and rawFmt:find("%%s") then
    local norm = rawFmt:gsub("%%%d%$", "%%")
    locPat = "^" .. norm:gsub("([%(%)%.%%%+%-%*%?%[%]%^%$])", "%%%1"):gsub("%%%%s", "(.+)") .. "$"
  end
  local found
  for i = 1, nLines do
    local fs = tipName and _G[tipName .. "TextLeft" .. i]
    local txt = fs and fs.GetText and usableStr(call(fs.GetText, fs))
    if txt then
      local clean = stripColor(txt):gsub("^%s+", ""):gsub("%s+$", "")
      local rest = clean:match("^[Cc]lasses:%s*(.+)$")
      if not rest and locPat then rest = clean:match(locPat) end
      if rest then
        local tokens, raw, hasKnown = {}, {}, false
        for part in rest:gmatch("[^,]+") do
          local p = part:gsub("^%s+", ""):gsub("%s+$", ""):gsub("%.$", "")
          if p ~= "" then
            raw[p:lower()] = true
            local tok = normalizeClass(p)
            if tok then tokens[tok] = true hasKnown = true end
          end
        end
        if hasKnown then
          found = { tokens = tokens, raw = raw }
          break
        end
      end
    end
  end
  if scanTip.Hide then pcall(scanTip.Hide, scanTip) end
  return found, nLines
end

local function scanTooltipClassesCached(link)
  if not link then return nil end
  local cached = tooltipCache[link]
  if cached ~= nil then return cached ~= false and cached or nil end
  local found, nLines = scanTooltipClasses(link)
  if found ~= nil or nLines >= 2 then tooltipCache[link] = found or false end
  return found
end

local function itemUsability(item, link)
  if not item and not link then return nil, nil end
  local resolvedLink = usableStr(link) or linkForItem(item)
  local ilink, itype, isub, cid, scid = itemInfoFields(item, resolvedLink)
  resolvedLink = resolvedLink or ilink
  local armorSub = armorSubclass(itype, isub, cid, scid)
  local classes = resolvedLink and scanTooltipClassesCached(resolvedLink) or nil
  return armorSub, classes
end

local function canUseWith(armorSub, classes, classVal, unit)
  if armorSub == nil and classes == nil then return true end
  local tok, loc = playerClass(classVal, unit)
  if not tok then return true end
  if classes then
    local ok = classes.tokens[tok] == true
    if not ok and loc then ok = classes.raw[loc:lower()] == true end
    if not ok then return false end
  end
  if armorSub then
    local allowed = CLASS_CAN_ARMOR[tok]
    if allowed and not allowed[armorSub] then return false end
  end
  return true
end

function ml.canUse(item, classVal, link, unit)
  local armorSub, classes = itemUsability(item, link)
  return canUseWith(armorSub, classes, classVal, unit)
end

-- Who is in line for an item: { ranks = { { rank, raiders = { { name, guid, class, rank, copy } } } }, skipped = { { name,
-- rank, why } } }, best rank first. why: "absent" (not in the raid), "not-in-guild" (in the raid but not in the player's
-- guild), "no-priority", "received", "struck", "passed". nil without wishlist data.
function ml.line(item, passed, link)
  local w = ml.wishlists()
  if not w then return nil end
  passed = passed or {}
  local roster, rosterFirst, firstCount = {}, {}, {}
  for _, m in ipairs(ml.roster()) do
    local mf = fkey(m.name)
    if mf then roster[mf] = m end
    local mk = nkey(m.name)
    if mk then
      firstCount[mk] = (firstCount[mk] or 0) + 1
      rosterFirst[mk] = firstCount[mk] == 1 and m or false
    end
    if m.guid then roster[m.guid] = m end
  end
  local gctx = guildCheckContext()
  local winsGuid, winsName = sessionWins(item)
  local unique = ml.isUnique(item)
  local armorSub, classes = itemUsability(item, link)
  local byRank, skipped = {}, {}
  for _, l in ipairs(w.lists) do
    local lf = fkey(l.name)
    local m = (l.guid and roster[l.guid]) or (lf and roster[lf])
    if not m then
      local cand = rosterFirst[nkey(l.name) or ""]
      if cand and not (lf and lf:find("%s") and fkey(cand.name) and fkey(cand.name):find("%s")) then m = cand end
    end
    local name = (m and m.name) or l.name
    local won = (l.guid and winsGuid[l.guid]) or (m and m.guid and winsGuid[m.guid]) or winsName[fkey(name) or ""] or 0
    local best, received, struck = entryFor(l, item, won, unique)
    if best then
      local cls = (m and m.class) or l.class
      if canUseWith(armorSub, classes, cls, m and m.unit) then
        local why
        local nf = fkey(name)
        if not m then why = "absent"
        elseif not inPlayerGuild(m, gctx) then why = "not-in-guild"
        elseif not (l.priority ~= false and #(l.entries or {}) > 0) then why = "no-priority"
        elseif (nf and passed[nf]) or (nf and not nf:find("%s") and passed[nkey(name)]) then why = "passed" end
        if why then
          skipped[#skipped + 1] = { name = name, rank = best[2], why = why }
        else
          local r = best[2] or 0
          byRank[r] = byRank[r] or {}
          table.insert(byRank[r], { name = name, guid = m.guid or l.guid, class = m.class or l.class, rank = r, copy = best[3] })
        end
      end
    elseif received or struck then
      skipped[#skipped + 1] = { name = name, why = received and "received" or "struck" }
    end
  end
  local ranks = {}
  for r, list in pairs(byRank) do
    table.sort(list, function(a, b) return a.name < b.name end)
    ranks[#ranks + 1] = { rank = r, raiders = list }
  end
  table.sort(ranks, function(a, b) return a.rank < b.rank end)
  table.sort(skipped, function(a, b) return (a.rank or 1e9) < (b.rank or 1e9) or ((a.rank or 1e9) == (b.rank or 1e9) and a.name < b.name) end)
  return { ranks = ranks, skipped = skipped }
end

-- ---------- per-item state ----------
local function itemOf(k) items[k] = items[k] or { passed = {} } return items[k] end
local function settings() return db().settings or {} end
function ml.banker() local n = settings().banker return (type(n) == "string" and n ~= "") and n or nil end
function ml.enchanter() local n = settings().enchanter return (type(n) == "string" and n ~= "") and n or nil end
local send, finish, result, buildConfirmOrder
function ml.prompt(pid) return prompts[pid] end
function ml.confirm(cid) return confirms[cid] end
function ml.confirmForRow(k)
  local it = k and items[k]
  local cf = it and it.confirm and confirms[it.confirm]
  return (cf and cf.open) and cf or nil
end
function ml.directNotice() return lastDirectNotice end
function ml.clearDirectNotice() lastDirectNotice = nil end
function ml.closeConfirm(k)
  if not k then return end
  local it = items[k]
  if not (it and it.confirm) then return end
  local cf = confirms[it.confirm]
  it.confirm = nil
  if cf and cf.open then
    cf.open = false
    if send then send(table.concat({ ml.MSG.confirmEnd, V, cf.id }, ":")) end
    if ml.endConfirm then ml.endConfirm(cf.id, true) end
  end
end
function ml.closePrompt(k)
  if not k then return end
  ml.closeConfirm(k)
  local it = items[k]
  if not (it and it.prompt) then return end
  local p = prompts[it.prompt]
  it.prompt = nil
  if p and p.open then
    p.open = false
    it.last = p.id
    if send then send(table.concat({ ml.MSG.ended, V, p.id }, ":")) end
    if ml.endPrompt then ml.endPrompt(p.id, true) end
    local r = loot.row(k)
    if result and not p.resulted and r and not r.gone and r.decision and r.decision ~= "bank" and r.decision ~= "disenchant"
        and r.wname and r.wname ~= "" and r.reason and r.reason ~= "" then
      p.closedEarly = true
      result(p, ("goes to %s (%s)."):format(r.wname, r.reason))
    end
  end
end
function ml.expirePrompts()
  local toClose, toFinish = {}, {}
  for pid, p in pairs(prompts) do
    if p.open then
      local r = loot.row(p.k)
      if not r or r.gone or r.decision or r.winner then
        toClose[#toClose + 1] = p.k
      elseif p.endsAt and clock() > p.endsAt + 1 and finish then
        toFinish[#toFinish + 1] = pid
      end
    end
  end
  for _, k in ipairs(toClose) do ml.closePrompt(k) end
  for _, pid in ipairs(toFinish) do finish(pid) end
  if #toClose > 0 and #toFinish == 0 then changed() end
end
function ml.openPrompt()
  for _, p in pairs(prompts) do
    if p.open then
      local r = loot.row(p.k)
      if r and not r.gone and not r.decision and not r.winner and not (p.endsAt and clock() > p.endsAt + 1) then
        return p
      end
    end
  end
end

-- Everything the popup and the tracker show for a row.
function ml.state(k)
  local r = loot.row(k)
  if not r or (loot.rowBelowThreshold and loot.rowBelowThreshold(r)) then return nil end
  local it = itemOf(k)
  local st = { k = k, item = r.item, name = r.name, quality = r.quality, icon = r.icon, row = r, data = ml.wishlists() ~= nil,
    council = ml.isCouncil(r.item), boe = ml.isBoe(r.item, r.link), bindLabel = ml.bindLabel(r.item, r.link), group = ml.group(), passed = it.passed, decision = r.decision,
    allPassed = it.allPassed, nobody = it.nobody, banker = ml.banker(), enchanter = ml.enchanter(), rollTime = ml.rollTime() }
  st.bankerHere = st.banker and ml.inRaid(st.banker) ~= nil or false
  st.enchanterHere = st.enchanter and ml.inRaid(st.enchanter) ~= nil or false
  st.line = ml.line(r.item, it.passed, slotLink(k))
  local p = it.prompt and prompts[it.prompt]
  st.prompt = (p and p.open) and p or nil
  st.last = st.prompt or (it.last and prompts[it.last]) or nil -- the round on show: the open one, else the last one
  local cf = it.confirm and confirms[it.confirm]
  st.confirm = (cf and cf.open) and cf or nil
  st.confirmNotice = it.confirmNotice
  if st.confirm and buildConfirmOrder then st.confirmOrder = buildConfirmOrder(k, st.confirm, it, st.line) end
  -- Present listed raiders with priority who haven't passed: while any is left, MS / OS needs an override (rules 8.2).
  local left = {}
  if st.line and not st.council then for _, rk in ipairs(st.line.ranks) do for _, x in ipairs(rk.raiders) do left[#left + 1] = x.name end end end
  st.left = left
  st.msosLocked = #left > 0
  st.top = st.line and st.line.ranks[1]
  return st
end
-- Rows of the session that still need a decision (the popup and Review & send list only these).
function ml.undecided(s)
  local out = {}
  s = s or loot.current()
  for _, r in ipairs((s and s.rows) or {}) do
    if not r.gone and not (loot.rowBelowThreshold and loot.rowBelowThreshold(r)) and not r.decision and not r.winner then out[#out + 1] = r end
  end
  return out
end

-- ---------- recording a decision ----------
-- Skipping the order by hand (rules 8.2, 8.4 and 9): the first decision on an ordinary item that passes over present
-- listed raiders with priority who haven't passed. "msos" = MS / OS, Bank or Disenchant while any is left; "rank" = a
-- rank-roll for a raider outside the best remaining rank. nil when the order is kept. Rolls the engine runs itself and
-- changes of an earlier decision (ml.override, always with a reason) don't come through here.
local MSOS_LIKE = { ["ms-roll"] = true, ["os-roll"] = true, bank = true, disenchant = true }
function ml.skipsOrderItem(item, decision, name, passed, link)
  if not item or ml.isCouncil(item) ~= false then return nil end
  if decision ~= "rank-roll" and not MSOS_LIKE[decision] then return nil end
  local line = ml.line(item, passed or {}, link)
  local top = line and line.ranks[1]
  if not top then return nil end
  if decision == "rank-roll" then
    for _, x in ipairs(top.raiders) do if sameName(x.name, name) then return nil end end
    return "rank"
  end
  return "msos"
end
function ml.skipsOrder(k, decision, name)
  local r = loot.row(k)
  if not r or r.decision then return nil end
  return ml.skipsOrderItem(r.item, decision, name, itemOf(k).passed, slotLink(k))
end
-- True when this first decision needs a reason the caller has to give: the order is skipped and, for MS / OS, Bank or
-- Disenchant, no "Override and start" MS / OS round has already recorded one for the item.
function ml.needsReason(k, decision, name)
  local skip = ml.skipsOrder(k, decision, name)
  if skip == "msos" and itemOf(k).early then return false end
  return skip ~= nil
end
-- The reason a first decision takes: the one given, else the item's early-start reason when the order is skipped.
local function reasonFor(k, decision, name, reason)
  if (reason == nil or reason == "") and ml.skipsOrder(k, decision, name) == "msos" then return itemOf(k).early end
  return reason
end

-- The checks every decision passes (rules 8 and 9): returns true or nil and a reason code.
--   "decision" unknown, "council" (council decision on an ordinary item, or an ordinary decision on a council item),
--   "absent" (council: not a present raid member), "no-priority" (ordinary item, character without wishlist priority,
--   decision other than MS / OS), "not-listed" (rank-roll for someone not in line), "boe" (Bank on an item that doesn't
--   bind on equip), "locked" (the order is skipped, ml.skipsOrder, and no reason is given), "reason".
local rules
function ml.check(k, decision, name, reason)
  local ok, err = rules(k, decision, name, reason)
  if not ok then return nil, err end
  if ml.needsReason(k, decision, name) then
    if reason == nil or reason == "" then return nil, "locked" end
    if not ml.reason(reason) then return nil, "reason" end
  end
  return true
end
rules = function(k, decision, name, reason)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if not DECISIONS[decision] then return nil, "decision" end
  local council = ml.isCouncil(r.item)
  if decision == "council" then
    if council ~= true then return nil, "council" end
    if not ml.inRaid(name) then return nil, "absent" end
    return true
  end
  if decision == "bank" then if ml.isBoe(r.item, r.link) ~= true then return nil, "boe" end return true end
  if decision == "disenchant" then return true end
  if decision == "override" and not ml.reason(reason or "") then return nil, "reason" end
  if council == true then
    if decision == "override" then if not ml.inRaid(name) then return nil, "absent" end return true end
    return nil, "council"
  end
  if decision == "ms-roll" or decision == "os-roll" then return true end
  -- rank-roll and override: only a character with wishlist priority (rules 6 and 8)
  if not ml.hasPriority(name, select(1, loot.member(name))) then return nil, "no-priority" end
  if decision == "rank-roll" then
    local line = ml.line(r.item, {}, slotLink(k))
    for _, rk in ipairs((line and line.ranks) or {}) do for _, x in ipairs(rk.raiders) do if sameName(x.name, name) then return true end end end
    return nil, "not-listed"
  end
  return true
end

local function apply(k, f)
  local r = loot.row(k)
  r.decision, r.reason = f.decision, f.reason
  r.rank, r.copy, r.tied, r.roll = f.rank, f.copy, f.tied, f.roll
  r.method = METHOD[f.decision]
  r.byHand = nil
  local name = f.name
  if f.decision == "bank" then name = ml.banker() elseif f.decision == "disenchant" then name = ml.enchanter() end
  if name then
    local guid, _, n = loot.member(name)
    if r.winner and guid ~= r.winner and r.sentAt and not r.was then r.was = r.winner end
    r.winner, r.wname = guid, n or short(name)
  else
    if r.winner and r.sentAt and not r.was then r.was = r.winner end
    r.winner, r.wname = nil, nil
  end
  if (f.decision == "bank" or f.decision == "disenchant") and not (name and ml.inRaid(name)) then r.byHand = true end
  r.ed = math.max(now(), r.at or 0)
  if r.sentAt then r.edited = true end
  local it = itemOf(k)
  it.done = true
  ml.closePrompt(k)
  if loot.onRowDecided then loot.onRowDecided(k) end
  if loot.captureRole then loot.captureRole(loot.current()) end
  changed()
  return true
end

-- Records a decision from the popup or the tracker. f = { decision, name, reason, rank, copy, tied, roll, kind }.
-- Changing an earlier decision is an override and needs a reason (ml.override); so does a first decision that skips the
-- order (ml.skipsOrder). Returns true or nil and a reason code.
function ml.record(k, f)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision and (f.decision ~= r.decision or fkey(f.name) ~= fkey(r.wname)) then
    local dest = (f.decision == "bank" or f.decision == "disenchant") and f.decision or (f.name or f.decision)
    return ml.override(k, dest, f.reason, f.decision == "os-roll" and "os" or nil)
  end
  f.reason = reasonFor(k, f.decision, f.name, f.reason)
  local ok, err = ml.check(k, f.decision, f.name, f.reason)
  if not ok then return nil, err end
  if f.reason ~= nil and f.reason ~= "" then
    local rs = ml.reason(f.reason)
    if not rs then return nil, "reason" end
    f.reason = rs
  else
    f.reason = nil
  end
  if f.decision == "rank-roll" and not f.rank then
    local line = ml.line(r.item, {}, slotLink(k))
    for _, rk in ipairs((line and line.ranks) or {}) do
      for _, x in ipairs(rk.raiders) do if sameName(x.name, f.name) then f.rank, f.copy, f.tied = rk.rank, x.copy, #rk.raiders end end
    end
  end
  if (f.decision == "ms-roll" or f.decision == "os-roll") and not f.roll then
    local want = f.decision == "ms-roll" and "MS" or "OS"
    for _, x in ipairs(r.rolls or {}) do if sameName(x.name, f.name) and x.kind == want then f.roll = x.roll end end
  end
  return apply(k, f)
end

-- Changes the outcome after a rank or roll decision (rules 9): dest = a character name, "bank" or "disenchant"; the
-- reason is required. A character without wishlist priority gets an ordinary item only as MS / OS (kind "os" for OS).
function ml.override(k, dest, reason, kind)
  local r = loot.row(k)
  if not r then return nil, "row" end
  local rs = ml.reason(reason or "")
  if not rs then return nil, "reason" end
  if not (r.decision or r.winner or r.wname) then return nil, "nothing" end
  local from = r.wname or (r.decision == "bank" and "Bank") or (r.decision == "disenchant" and "Disenchant") or nil
  local f = { reason = rs }
  if dest == "bank" or dest == "disenchant" then
    f.decision = dest
  else
    f.name = dest
    if ml.isCouncil(r.item) == true then f.decision = "override"
    elseif ml.hasPriority(dest, select(1, loot.member(dest))) then f.decision = "override"
    else f.decision = (kind == "os") and "os-roll" or "ms-roll" end
  end
  local ok, err = ml.check(k, f.decision, f.name, rs)
  if not ok then return nil, err end
  if f.decision == "ms-roll" or f.decision == "os-roll" then
    local want = f.decision == "ms-roll" and "MS" or "OS"
    for _, x in ipairs(r.rolls or {}) do if sameName(x.name, f.name) and x.kind == want then f.roll = x.roll end end
  end
  apply(k, f)
  r.overFrom = from
  changed()
  return true
end

-- A Change-flow note: free text, 3 to 140 characters after trimming (matching SPEC 3.6.1 loot note limit).
ml.NOTE_MAX = 140
function ml.changeNote(s)
  if type(s) ~= "string" then return nil, "reason" end
  local t = s:gsub("%c", " "):gsub("^%s+", ""):gsub("%s+$", "")
  local n = utf8len(t)
  if n < ml.REASON_MIN or n > ml.NOTE_MAX then return nil, "reason" end
  return t
end

-- Changes a decided item's destination before it is given out (master looter popup Change flow).
-- Records the new decision directly (never as an override, and without setting overFrom or reason),
-- storing the required note on `r.note`, without giving/looting the item.
function ml.changeDecision(k, dest, note, kind)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.looted then return nil, "given" end
  if not (r.decision or r.winner or r.wname) then return nil, "nothing" end
  local rs = ml.changeNote(note or "")
  if not rs then return nil, "reason" end
  local f = {}
  if dest == "bank" or dest == "disenchant" then
    f.decision = dest
  else
    if type(dest) ~= "string" or dest == "" then return nil, "decision" end
    f.name = dest
    if ml.isCouncil(r.item) == true then
      f.decision = "council"
    else
      local rolls = (loot.rollsFor and loot.rollsFor(k)) or r.rolls or {}
      local function findRoll(want)
        for _, x in ipairs(rolls) do
          if x.kind ~= "Pass" and sameName(x.name, dest) and (want == nil or x.kind == want) then return x end
        end
      end
      local function rankInfo()
        local line = ml.line(r.item, {}, slotLink(k))
        for _, rk in ipairs((line and line.ranks) or {}) do
          for _, x in ipairs(rk.raiders) do
            if sameName(x.name, dest) then return rk.rank, x.copy, #rk.raiders end
          end
        end
      end
      if kind == "os" then
        f.decision = "os-roll"
        local rl = findRoll("OS")
        if rl then f.roll = rl.roll end
      elseif kind == "ms" then
        f.decision = "ms-roll"
        local rl = findRoll("MS")
        if rl then f.roll = rl.roll end
      elseif kind == "rank" then
        local rl = findRoll("Roll")
        local rk, cp, td = rankInfo()
        if rk then
          f.decision, f.rank, f.copy, f.tied = "rank-roll", rk, cp, td
          if rl then f.roll = rl.roll end
        else
          f.decision = "ms-roll"
          if rl then f.roll = rl.roll end
        end
      else
        local rl = findRoll("MS") or findRoll("OS") or findRoll("Roll")
        if rl and rl.kind == "OS" then
          f.decision, f.roll = "os-roll", rl.roll
        elseif rl and rl.kind == "MS" then
          f.decision, f.roll = "ms-roll", rl.roll
        elseif rl and rl.kind == "Roll" then
          local rk, cp, td = rankInfo()
          if rk then
            f.decision, f.rank, f.copy, f.tied, f.roll = "rank-roll", rk, cp, td, rl.roll
          else
            f.decision, f.roll = "ms-roll", rl.roll
          end
        else
          local rk, cp, td
          if r.decision == "rank-roll" then rk, cp, td = rankInfo() end
          if rk and td == 1 then
            f.decision, f.rank, f.copy, f.tied = "rank-roll", rk, cp, td
          else
            f.decision = "ms-roll"
          end
        end
      end
    end
  end
  local ok, err = rules(k, f.decision, f.name, nil)
  if not ok then return nil, err end
  r.overFrom = nil
  r.note = rs
  return apply(k, f)
end

-- Council item: the loot council's choice of any present raid member (priority or not).
function ml.council(k, name) return ml.record(k, { decision = "council", name = name }) end

-- ---------- chat and addon messages ----------
local function utf8Trunc(msg, maxBytes)
  if #msg <= maxBytes then return msg end
  local nextB = msg:byte(maxBytes + 1)
  if not nextB or nextB < 128 or nextB >= 192 then return msg:sub(1, maxBytes) end
  local i = maxBytes
  while i > 0 do
    local b = msg:byte(i)
    if b < 128 or b >= 192 then break end
    i = i - 1
  end
  if i > 0 and msg:byte(i) >= 192 then i = i - 1 end
  return msg:sub(1, i)
end
local function chat(msg)
  if #msg > 255 then msg = utf8Trunc(msg, 252) .. "..." end
  ns.sendChat(msg, (ns.group and ns.group.chatChannel()) or (call(IsInRaid) and "RAID" or "PARTY"))
  ml.lastChat = msg
  return msg
end
send = function(msg) if ns.comms and ns.comms.group then ns.comms.group(msg) end end
local function hello()
  if clock() - helloAt < 300 then return end
  helloAt = clock()
  send(ml.MSG.hello .. ":" .. V)
end
ml.hello = hello
local function isGrouped()
  if ns.group and ns.group.isInGroup then return ns.group.isInGroup() == true end
  return call(IsInRaid) == true or call(IsInGroup) == true
end
function ml.noteAddonSeen(sender, channel)
  local s = usableStr(sender)
  if not s then return end
  if channel ~= "RAID" and channel ~= "PARTY" and not isGrouped() then return end
  if isGrouped() then wasInGroup = true end
  local fk = fkey(s)
  if not fk then return end
  seenAddonFull[fk] = true
  local nk = nkey(s)
  if nk then
    if seenAddonFirst[nk] == nil then seenAddonFirst[nk] = fk
    elseif seenAddonFirst[nk] ~= fk then seenAddonFirst[nk] = "*" end
  end
end
function ml.hasAddon(name)
  local s = usableStr(name)
  if not s then return false end
  if isSelfName(s) then return true end
  local fk = fkey(s)
  if not fk then return false end
  if seenAddonFull[fk] then return true end
  local nk = nkey(s)
  if not nk then return false end
  if not fk:find("%s") then
    return seenAddonFirst[nk] ~= nil
  end
  return seenAddonFull[nk] == true
end

local function itemText(p)
  return p.link or ("[" .. (p.iname or ("Item " .. tostring(p.item))) .. "]")
end
local function joinNames(list)
  if #list <= 1 then return list[1] or "" end
  return table.concat(list, ", ", 1, #list - 1) .. " and " .. list[#list]
end

-- ---------- prompt rounds (master looter side) ----------
local function rowItemText(k)
  local link = slotLink(k)
  if link then return link end
  local r = loot.row(k)
  return "[" .. ((r and r.name) or ("Item " .. tostring(r and r.item or ""))) .. "]"
end
local function receive(p) -- the master looter's own copy of a prompt (rules 8: the same prompt as everyone else)
  ml.receivePrompt(p.id, p.kind, p.item, p.secs, p.rank, p.tied, p.all and "*" or table.concat(p.names, ","), p.iname, p.link)
end

local function sendPrompt(p)
  local head = table.concat({ ml.MSG.prompt, V, p.id, p.kind, tostring(p.item), tostring(p.secs), tostring(p.rank or 0), tostring(p.tied or 0) }, ":") .. ":"
  if p.all then
    send(head .. "*")
  else
    local chunk = {}
    local function flush() if #chunk > 0 then send(head .. table.concat(chunk, ",")) chunk = {} end end
    for _, n in ipairs(p.names) do
      if #head + #table.concat(chunk, ",") + #n + 1 > 250 then flush() end
      chunk[#chunk + 1] = n
    end
    flush()
  end
  local my = selfRosterName() or me()
  local myk = fkey(my)
  local rawMe = me()
  if p.all or (myk and p.set[myk]) or (promptKey(p, my) ~= nil) or (rawMe and promptKey(p, rawMe) ~= nil) then receive(p) end
  -- Raiders without the addon: one raid-chat line for this round, naming them and what to type.
  local noAddon = {}
  for _, n in ipairs(p.names) do if not ml.hasAddon(n) then noAddon[#noAddon + 1] = n end end
  if #noAddon > 0 and not p.chatted then
    p.chatted = true
    local what
    if p.kind == "R" then what = "type /roll, or pass in raid chat"
    elseif p.kind == "B" then what = "MS /roll 100, OS /roll 99, or pass in raid chat"
    elseif p.kind == "M" then what = "roll again with /roll 100, or pass in raid chat"
    else what = "roll again with /roll 99, or pass in raid chat" end
    local lead = p.kind == "R" and (" rank %d"):format(p.rank or 0) or (p.kind == "B" and "" or " tie")
    local tail = (": %s · %d s"):format(what, p.secs)
    local head = itemText(p) .. lead .. ": "
    -- the names that fit in one chat line (255 bytes) with the instructions, then "and N more"
    local names, shown = joinNames(noAddon), #noAddon
    while #head + #names + #tail > 255 and shown > 1 do
      shown = shown - 1
      names = table.concat(noAddon, ", ", 1, shown) .. (" and %d more"):format(#noAddon - shown)
    end
    chat(head .. names .. tail)
  end
end

local function open(k, kind, names, f)
  local r = loot.row(k)
  local it = itemOf(k)
  local p = { id = ns.randomHex(3), k = k, item = r.item, iname = r.name, kind = kind, names = {}, set = {}, answers = {}, rolls = {},
    secs = ml.rollTime(), rank = f.rank, tied = f.tied, round = f.round or 1, all = f.all, incompleteRoster = f.incompleteRoster and true or false,
    expectedCount = f.expectedCount, open = true, link = slotLink(k) }
  for _, n in ipairs(names) do
    local fk = fkey(n)
    if fk and not p.set[fk] then
      p.names[#p.names + 1] = n
      p.set[fk] = n
    end
  end
  if f.all then
    local my = selfRosterName() or me()
    local myk = fkey(my)
    if myk and not p.set[myk] then
      local already = false
      local myg = call(UnitGUID, "player")
      if type(myg) ~= "string" or (ns.unusable and ns.unusable(myg)) then myg = nil end
      for _, m in ipairs(ml.roster()) do
        if m.isMe or m.unit == "player" or (m.unit and yes(UnitIsUnit, m.unit, "player") == true) or (myg and m.guid and m.guid == myg) then
          local mf = fkey(m.name)
          if mf and p.set[mf] then already = true break end
        end
      end
      if not already and not myk:find("%s") then
        local matches = 0
        for _, m in ipairs(ml.roster()) do
          local mf = fkey(m.name)
          local notMe = (m.unit and yes(UnitIsUnit, m.unit, "player") == false) or (myg and m.guid and m.guid ~= myg)
          if mf and p.set[mf] and not notMe and sameName(m.name, my) then matches = matches + 1 end
        end
        if matches == 1 then already = true end
      end
      if not already then
        p.names[#p.names + 1] = my
        p.set[myk] = my
      end
    end
  end
  p.endsAt = clock() + p.secs
  prompts[p.id] = p
  it.prompt = p.id
  sendPrompt(p)
  local id = p.id
  if C_Timer and C_Timer.After then C_Timer.After(p.secs, function() finish(id) end) end
  changed()
  return p
end

local function namesOf(raiders) local out = {} for _, x in ipairs(raiders) do out[#out + 1] = x.name end return out end
local function copyOf(k, name)
  local r = loot.row(k)
  local line = ml.line(r.item, {}, slotLink(k))
  for _, rk in ipairs((line and line.ranks) or {}) do for _, x in ipairs(rk.raiders) do if sameName(x.name, name) then return x.copy end end end
end
local function classOf(name, fallback)
  if fallback and fallback ~= "" then return fallback end
  local _, cl = loot.member(name)
  if cl then return cl end
  local m = ml.inRaid(name)
  return m and m.class or nil
end
local function cleanField(s)
  if type(s) ~= "string" then return "" end
  return (s:gsub(":", ""))
end
local function isBagRow(k)
  return loot.bagEntryForRow ~= nil and loot.bagEntryForRow(k) ~= nil
end

-- Preview of what happens if `winner` passes on confirmation: next-highest roller, next wishlist rank, next rank roll-off, or MS/OS.
local function nextAfterPass(k, winner, rank, rollers, passed)
  if type(rollers) == "table" and #rollers > 0 then
    local bestRoll, tied = nil, {}
    for _, x in ipairs(rollers) do
      local fk = fkey(x.name)
      if x.status ~= "passed" and not sameName(x.name, winner) and not (fk and passed[fk]) then
        if not bestRoll or (x.roll or 0) > bestRoll then
          bestRoll, tied = x.roll or 0, { x }
        elseif (x.roll or 0) == bestRoll then
          tied[#tied + 1] = x
        end
      end
    end
    if #tied == 1 then
      return { kind = "R", name = tied[1].name, class = classOf(tied[1].name, tied[1].class) or "", val = bestRoll }
    elseif #tied > 1 then
      return { kind = "T", name = tostring(#tied), class = "", val = rank or 0 }
    end
  end
  local r = loot.row(k)
  if not r then return { kind = "M", name = "", class = "", val = 0 } end
  local nextPassed = {}
  for pk, pv in pairs(passed or {}) do nextPassed[pk] = pv end
  local wf = fkey(winner)
  if wf then nextPassed[wf] = true end
  local line = ml.line(r.item, nextPassed, slotLink(k))
  local top = line and line.ranks[1]
  if not top then return { kind = "M", name = "", class = "", val = 0 } end
  if #top.raiders == 1 then
    local x = top.raiders[1]
    return { kind = "K", name = x.name, class = classOf(x.name, x.class) or "", val = top.rank or 0 }
  end
  return { kind = "T", name = tostring(#top.raiders), class = "", val = top.rank or 0 }
end

local function ordinal(n)
  if n == 1 then return "1st" elseif n == 2 then return "2nd" elseif n == 3 then return "3rd" else return tostring(n) .. "th" end
end

buildConfirmOrder = function(k, cf, it, line)
  if not cf then return nil end
  local rows, seen = {}, {}
  local hasRemainingRoller = false
  if type(cf.rollers) == "table" and #cf.rollers > 0 then
    local remIdx, pos = 0, 0
    for _, x in ipairs(cf.rollers) do
      local fk = fkey(x.name)
      if fk and not seen[fk] then
        seen[fk] = true
        pos = pos + 1
        local status, tone, current
        if x.status == "passed" or (it and it.passed and it.passed[fk] and not sameName(x.name, cf.winner)) then
          status, tone = "Passed", "ink3"
        elseif sameName(x.name, cf.winner) then
          status, tone, current = "Waiting for answer", "warn", true
        else
          remIdx = remIdx + 1
          hasRemainingRoller = true
          if remIdx == 1 then
            status, tone = "Next if they pass", "ink2"
          else
            status, tone = ordinal(pos) .. " roller", "ink3"
          end
        end
        rows[#rows + 1] = { rank = cf.rank, name = x.name, class = classOf(x.name, x.class), roll = x.roll, status = status, tone = tone, current = current }
      end
    end
  else
    local wf = fkey(cf.winner)
    if wf then seen[wf] = true end
    rows[1] = { rank = cf.rank, name = cf.winner, class = classOf(cf.winner, cf.winnerClass), roll = cf.roll, status = "Waiting for answer", tone = "warn", current = true }
  end
  if line and type(line.ranks) == "table" then
    local firstNextRank = true
    for _, rk in ipairs(line.ranks) do
      local unadded = {}
      for _, x in ipairs(rk.raiders) do
        local fk = fkey(x.name)
        if fk and not seen[fk] then unadded[#unadded + 1] = x end
      end
      if #unadded > 0 then
        for _, x in ipairs(unadded) do
          if #rows >= 6 then break end
          local fk = fkey(x.name)
          seen[fk] = true
          local status, tone = "Next rank", "ink3"
          if not hasRemainingRoller and firstNextRank and #unadded == 1 then
            status, tone = "Next if they pass", "ink2"
          end
          rows[#rows + 1] = { rank = rk.rank, name = x.name, class = classOf(x.name, x.class), roll = nil, status = status, tone = tone, current = false }
        end
        firstNextRank = false
      end
      if #rows >= 6 then break end
    end
  end
  return rows
end

local function encodeConfirm(cf)
  local nxt = cf.next or { kind = "M", name = "", class = "", val = 0 }
  local function buildMsg(prevN, nextN)
    return table.concat({
      ml.MSG.confirm, V, cf.id, tostring(cf.item or 0), tostring(cf.rank or 0), tostring(cf.roll or 0),
      cf.source or "S", cleanField(cf.winner), cleanField(prevN), tostring(cf.prevRank or 0), cleanField(cf.prevClass),
      nxt.kind or "M", cleanField(nextN), cleanField(nxt.class), tostring(nxt.val or 0), cf.isBag and "B" or "C",
    }, ":")
  end
  local msg = buildMsg(cf.prevWinner or "", nxt.name or "")
  if #msg > 255 then msg = buildMsg("", nxt.name or "") end
  if #msg > 255 then msg = buildMsg("", "") end
  return msg
end

local function startConfirm(k, f)
  local r = loot.row(k)
  if not r then return nil end
  local it = itemOf(k)
  if it.confirm then ml.closeConfirm(k) end
  local cf = {
    id = ns.randomHex(3),
    k = k,
    item = r.item,
    iname = r.name,
    link = slotLink(k),
    winner = f.winner,
    winnerClass = classOf(f.winner, f.winnerClass),
    rank = f.rank,
    copy = f.copy,
    tied = f.tied or 1,
    roll = f.roll,
    source = f.source or (f.roll and "R" or "S"),
    rollers = f.rollers,
    round = f.round or 1,
    prevWinner = f.prevWinner,
    prevClass = f.prevClass and classOf(f.prevWinner, f.prevClass) or (f.prevWinner and classOf(f.prevWinner) or nil),
    prevRank = f.prevRank,
    open = true,
    isBag = isBagRow(k),
  }
  cf.next = nextAfterPass(k, cf.winner, cf.rank, cf.rollers, it.passed)
  confirms[cf.id] = cf
  it.confirm = cf.id
  send(encodeConfirm(cf))
  if isSelfName(cf.winner) then
    ml.receiveConfirm(cf.id, cf.item, cf.rank, cf.roll or 0, cf.source, cf.winner, cf.prevWinner or "", cf.prevRank or 0,
      cf.prevClass or "", cf.next.kind, cf.next.name or "", cf.next.class or "", cf.next.val or 0, cf.isBag and "B" or "C",
      cf.iname, cf.link)
  end
  changed()
  return cf
end

-- The best rank: one raider gets confirmation (or direct award if no addon comms seen this raid);
-- two or more get a Roll / Pass prompt. Returns true and "confirm" / "single" / "prompt", or nil and error code.
local function nextRank(k, prevPass)
  local r = loot.row(k)
  local it = itemOf(k)
  local line = ml.line(r.item, it.passed, slotLink(k))
  local top = line and line.ranks[1]
  if not top then it.allPassed = true changed() return nil, "none" end
  if #top.raiders == 1 then
    local x = top.raiders[1]
    if ml.hasAddon(x.name) then
      startConfirm(k, {
        winner = x.name, winnerClass = x.class, rank = top.rank, copy = x.copy, tied = 1, roll = nil,
        source = prevPass and "NK" or "S",
        prevWinner = prevPass and prevPass.winner or nil,
        prevClass = prevPass and prevPass.class or nil,
        prevRank = prevPass and prevPass.rank or nil,
      })
      return true, "confirm"
    end
    local itemStr = rowItemText(k)
    r.directNoAddon = true
    r.directPassedFrom = prevPass and prevPass.winner or nil
    r.directPassedClass = prevPass and prevPass.class or nil
    r.directPassedRank = prevPass and prevPass.rank or nil
    lastDirectNotice = {
      k = k, item = r.item, itemName = r.name, quality = r.quality,
      winner = x.name, winnerClass = classOf(x.name, x.class), rank = top.rank,
      isBag = isBagRow(k),
      prevWinner = prevPass and prevPass.winner or nil,
      prevClass = prevPass and prevPass.class or nil,
      prevRank = prevPass and prevPass.rank or nil,
    }
    it.confirmNotice = nil
    apply(k, { decision = "rank-roll", name = x.name, rank = top.rank, copy = x.copy, tied = 1 })
    chat(("%s goes to %s (rank %d)."):format(itemStr, x.name, top.rank))
    return true, "single"
  end
  it.rankFallbackRollers = nil
  open(k, "R", namesOf(top.raiders), { rank = top.rank, tied = #top.raiders })
  return true, "prompt"
end
function ml.rankStart(k)
  ml.expirePrompts()
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return nil, "decided" end
  if ml.isCouncil(r.item) ~= false then return nil, ml.wishlists() and "council" or "no-data" end
  local it = itemOf(k)
  if it.prompt and prompts[it.prompt] and prompts[it.prompt].open then return nil, "open" end
  if it.confirm and confirms[it.confirm] and confirms[it.confirm].open then return nil, "confirm" end
  if ml.openPrompt() then return nil, "busy" end
  hello()
  return nextRank(k)
end

-- Master looter (or winner via MLCA:Y) confirms a pending wishlist award.
function ml.confirmAccept(k)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return nil, "decided" end
  local it = itemOf(k)
  local cf = it.confirm and confirms[it.confirm]
  if not (cf and cf.open) then return nil, "none" end
  local itemStr = rowItemText(k)
  ml.closeConfirm(k)
  it.confirmNotice = nil
  it.rankFallbackRollers = nil
  r.directNoAddon, r.directPassedFrom, r.directPassedClass, r.directPassedRank = nil, nil, nil, nil
  if lastDirectNotice and lastDirectNotice.k == k then lastDirectNotice = nil end
  apply(k, { decision = "rank-roll", name = cf.winner, rank = cf.rank, copy = cf.copy, tied = cf.tied or 1, roll = cf.roll })
  if cf.roll then
    chat(("%s goes to %s (rank %d roll %d)."):format(itemStr, cf.winner, cf.rank or 0, cf.roll))
  else
    chat(("%s goes to %s (rank %d)."):format(itemStr, cf.winner, cf.rank or 0))
  end
  return true
end

-- Master looter (or winner via MLCA:P) passes a pending wishlist award to the next candidate.
function ml.confirmPass(k)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return nil, "decided" end
  local it = itemOf(k)
  local cf = it.confirm and confirms[it.confirm]
  if not (cf and cf.open) then return nil, "none" end
  local itemStr = rowItemText(k)
  ml.closeConfirm(k)
  local wf = fkey(cf.winner)
  if wf then it.passed[wf] = true end
  if type(cf.rollers) == "table" then
    for _, x in ipairs(cf.rollers) do
      if sameName(x.name, cf.winner) then x.status = "passed" end
    end
    local bestRoll, tied = nil, {}
    for _, x in ipairs(cf.rollers) do
      local fk = fkey(x.name)
      if x.status ~= "passed" and not (fk and it.passed[fk]) then
        if not bestRoll or (x.roll or 0) > bestRoll then
          bestRoll, tied = x.roll or 0, { x }
        elseif (x.roll or 0) == bestRoll then
          tied[#tied + 1] = x
        end
      end
    end
    if #tied > 1 then
      local fallback = {}
      local tiedSet = {}
      for _, x in ipairs(tied) do local fk = fkey(x.name) if fk then tiedSet[fk] = true end end
      for _, x in ipairs(cf.rollers) do
        local fk = fkey(x.name)
        if x.status ~= "passed" and fk and not tiedSet[fk] and not it.passed[fk] then
          fallback[#fallback + 1] = x
        end
      end
      it.rankFallbackRollers = fallback
      it.confirmNotice = { kind = "passed", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank, via = "tie-roll", rank = cf.rank }
      chat(("%s passed on %s. Next: rank %d roll-off."):format(cf.winner, itemStr, cf.rank or 0))
      open(k, "R", namesOf(tied), { rank = cf.rank, tied = cf.tied, round = (cf.round or 1) + 1 })
      return true, "prompt"
    elseif #tied == 1 then
      local nxt = tied[1]
      chat(("%s passed on %s. Next: %s."):format(cf.winner, itemStr, nxt.name))
      if ml.hasAddon(nxt.name) then
        it.confirmNotice = {
          kind = "passed", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
          winner = nxt.name, winnerClass = classOf(nxt.name, nxt.class), rank = cf.rank, roll = nxt.roll, via = "next-roll",
        }
        startConfirm(k, {
          winner = nxt.name, winnerClass = nxt.class, rank = cf.rank, copy = nxt.copy or copyOf(k, nxt.name),
          tied = cf.tied, roll = nxt.roll, source = "NR", rollers = cf.rollers, round = cf.round,
          prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
        })
        return true, "confirm"
      end
      r.directNoAddon = true
      r.directPassedFrom = cf.winner
      r.directPassedClass = cf.winnerClass
      r.directPassedRank = cf.rank
      lastDirectNotice = {
        k = k, item = r.item, itemName = r.name, quality = r.quality,
        winner = nxt.name, winnerClass = classOf(nxt.name, nxt.class), rank = cf.rank, roll = nxt.roll,
        isBag = cf.isBag, prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
      }
      it.confirmNotice = nil
      apply(k, { decision = "rank-roll", name = nxt.name, rank = cf.rank, copy = nxt.copy or copyOf(k, nxt.name), tied = cf.tied, roll = nxt.roll })
      chat(("%s goes to %s (rank %d roll %d)."):format(itemStr, nxt.name, cf.rank or 0, nxt.roll))
      return true, "single"
    end
  end
  -- No remaining rollers at this rank: move to the next wishlist rank (or MS/OS fallback if last candidate).
  local line = ml.line(r.item, it.passed, slotLink(k))
  local top = line and line.ranks[1]
  if not top then
    it.allPassed = true
    it.rankFallbackRollers = nil
    it.confirmNotice = { kind = "passed", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank, via = "msos" }
    chat(("%s passed on %s. Everyone listed passed. MS / OS can open."):format(cf.winner, itemStr))
    changed()
    return true, "msos"
  end
  if #top.raiders > 1 then
    it.rankFallbackRollers = nil
    it.confirmNotice = { kind = "passed", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank, via = "next-rank-roll", rank = top.rank }
    chat(("%s passed on %s. Rank %d is next."):format(cf.winner, itemStr, top.rank))
    open(k, "R", namesOf(top.raiders), { rank = top.rank, tied = #top.raiders })
    return true, "prompt"
  end
  local x = top.raiders[1]
  chat(("%s passed on %s. Next: %s."):format(cf.winner, itemStr, x.name))
  if ml.hasAddon(x.name) then
    it.confirmNotice = {
      kind = "passed", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
      winner = x.name, winnerClass = classOf(x.name, x.class), rank = top.rank, via = "next-rank",
    }
    startConfirm(k, {
      winner = x.name, winnerClass = x.class, rank = top.rank, copy = x.copy, tied = 1, roll = nil,
      source = "NK", prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
    })
    return true, "confirm"
  end
  r.directNoAddon = true
  r.directPassedFrom = cf.winner
  r.directPassedClass = cf.winnerClass
  r.directPassedRank = cf.rank
  lastDirectNotice = {
    k = k, item = r.item, itemName = r.name, quality = r.quality,
    winner = x.name, winnerClass = classOf(x.name, x.class), rank = top.rank,
    isBag = cf.isBag, prevWinner = cf.winner, prevClass = cf.winnerClass, prevRank = cf.rank,
  }
  it.confirmNotice = nil
  apply(k, { decision = "rank-roll", name = x.name, rank = top.rank, copy = x.copy, tied = 1 })
  chat(("%s goes to %s (rank %d)."):format(itemStr, x.name, top.rank))
  return true, "single"
end

-- MS / OS for every raider present. Locked while a present listed raider with priority hasn't passed, unless a reason is
-- given (the override, rules 9). Returns true, or nil and "decided", "council", "busy", "locked" or "reason".
function ml.msosStart(k, reason)
  ml.expirePrompts()
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return nil, "decided" end
  if ml.isCouncil(r.item) == true then return nil, "council" end
  local st = ml.state(k)
  local early
  if st.msosLocked or st.prompt then
    if reason == nil or reason == "" then return nil, "locked" end
    early = ml.reason(reason)
    if not early then return nil, "reason" end
  end
  local busy = ml.openPrompt()
  if busy and busy.k ~= k then return nil, "busy" end
  if busy then -- the override takes the item away from the open rank round
    busy.open = false
    itemOf(k).prompt = nil
    send(table.concat({ ml.MSG.ended, V, busy.id }, ":"))
    ml.endPrompt(busy.id, true)
  end
  hello()
  local it = itemOf(k)
  it.early = early
  local roster = ml.roster()
  local armorSub, classes = itemUsability(r.item, slotLink(k))
  local onlineAll, eligibleNames = {}, {}
  local filtered = false
  for _, m in ipairs(roster) do
    local cls = m.class
    if not cls and m.name then
      local l = ml.listFor(m.name, m.guid)
      cls = (l and l.class) or select(2, loot.member(m.name))
    end
    local usable = canUseWith(armorSub, classes, cls, m.unit)
    if not usable then filtered = true end
    if m.online ~= false and m.name then
      onlineAll[#onlineAll + 1] = m.name
      if usable then eligibleNames[#eligibleNames + 1] = m.name end
    end
  end
  if #eligibleNames == 0 then
    eligibleNames = onlineAll
    filtered = false
  end
  if filtered then
    open(k, "B", eligibleNames, {
      all = false,
      incompleteRoster = false,
      expectedCount = #eligibleNames,
    })
  else
    local groupSize = (ns.group and ns.group.size and ns.group.size()) or #roster
    local onlineTotal = (ns.group and ns.group.onlineCount and ns.group.onlineCount()) or #eligibleNames
    open(k, "B", eligibleNames, {
      all = true,
      incompleteRoster = groupSize > #roster,
      expectedCount = math.max(#eligibleNames, onlineTotal),
    })
  end
  return true
end

result = function(p, text) if not p.resulted then p.resulted = true chat(itemText(p) .. " " .. text) end end

-- Highest roll among rolls of the wanted kind (nil = any): best value and every name that rolled it.
local function top(p, kind)
  local best, tied = nil, {}
  for n, x in pairs(p.rolls) do
    if kind == nil or x.kind == kind then
      if not best or x.roll > best then best, tied = x.roll, { n } elseif x.roll == best then tied[#tied + 1] = n end
    end
  end
  table.sort(tied)
  return best, tied
end

finish = function(pid)
  local p = prompts[pid]
  if not p or not p.open then return end
  p.open = false
  for _, n in ipairs(p.names) do local fk = fkey(n) if fk and not p.answers[fk] then p.answers[fk] = "timeout" end end
  send(table.concat({ ml.MSG.ended, V, p.id }, ":"))
  ml.endPrompt(p.id, true)
  local it = itemOf(p.k)
  if it.prompt == p.id then it.prompt = nil end
  it.last = p.id
  local r = loot.row(p.k)
  if not r or r.decision then changed() return end
  if p.kind == "R" then
    for n, a in pairs(p.answers) do if a ~= "roll" then it.passed[n] = true end end
    local best, tied = top(p)
    if not best then
      local line = ml.line(r.item, it.passed, p.link or slotLink(p.k))
      local nxt = line and line.ranks[1]
      if nxt then
        result(p, ("rank %d: everyone passed. Rank %d is next."):format(p.rank or 0, nxt.rank))
        nextRank(p.k)
      else
        it.allPassed = true
        result(p, "everyone listed passed. MS / OS can open.")
      end
    elseif #tied > 1 then
      local tiedSet = {}
      for _, n in ipairs(tied) do tiedSet[n] = true end
      local nonTied = {}
      for n, x in pairs(p.rolls) do
        if not tiedSet[n] then
          local nm = p.set[n]
          nonTied[#nonTied + 1] = { name = nm, class = classOf(nm), roll = x.roll, copy = copyOf(p.k, nm) }
        end
      end
      table.sort(nonTied, function(a, b) if a.roll ~= b.roll then return a.roll > b.roll end return a.name < b.name end)
      local merged = {}
      for _, e in ipairs(nonTied) do merged[#merged + 1] = e end
      for _, e in ipairs(it.rankFallbackRollers or {}) do merged[#merged + 1] = e end
      it.rankFallbackRollers = merged
      result(p, ("rank %d: %s tied at %d and roll again."):format(p.rank or 0, joinNames(tied), best))
      local names = {}
      for _, n in ipairs(tied) do names[#names + 1] = p.set[n] end
      open(p.k, "R", names, { rank = p.rank, tied = p.tied, round = p.round + 1 })
    else
      local who = p.set[tied[1]]
      local rollers, seenR = {}, {}
      for n, x in pairs(p.rolls) do
        local nm = p.set[n]
        if nm then
          seenR[fkey(nm) or n] = true
          rollers[#rollers + 1] = { name = nm, class = classOf(nm), roll = x.roll, copy = copyOf(p.k, nm) }
        end
      end
      table.sort(rollers, function(a, b) if a.roll ~= b.roll then return a.roll > b.roll end return a.name < b.name end)
      for _, e in ipairs(it.rankFallbackRollers or {}) do
        local fk = fkey(e.name)
        if fk and not seenR[fk] then seenR[fk] = true rollers[#rollers + 1] = e end
      end
      it.rankFallbackRollers = nil
      if ml.hasAddon(who) then
        startConfirm(p.k, {
          winner = who, winnerClass = classOf(who), rank = p.rank, copy = copyOf(p.k, who),
          tied = p.tied, roll = best, source = "R", rollers = rollers, round = p.round,
        })
      else
        r.directNoAddon = true
        r.directPassedFrom, r.directPassedClass, r.directPassedRank = nil, nil, nil
        lastDirectNotice = {
          k = p.k, item = r.item, itemName = r.name, quality = r.quality,
          winner = who, winnerClass = classOf(who), rank = p.rank, roll = best,
          isBag = isBagRow(p.k),
        }
        it.confirmNotice = nil
        apply(p.k, { decision = "rank-roll", name = who, rank = p.rank, copy = copyOf(p.k, who), tied = p.tied, roll = best })
        result(p, ("goes to %s (rank %d roll %d)."):format(who, p.rank or 0, best))
      end
    end
  else
    local kind = (p.kind == "O") and "OS" or ((p.kind == "M") and "MS" or nil)
    local best, tied = top(p, kind or "MS")
    if not best and kind == nil then kind = "OS" best, tied = top(p, "OS") else kind = kind or "MS" end
    if not best then
      it.nobody = true
      result(p, "nobody rolled. Bank or Disenchant it.")
    elseif #tied > 1 then
      result(p, ("%s tied at %s %d and roll again."):format(joinNames(tied), kind, best))
      local names = {}
      for _, n in ipairs(tied) do names[#names + 1] = p.set[n] end
      open(p.k, kind == "MS" and "M" or "O", names, { round = p.round + 1 })
    else
      local who = p.set[tied[1]]
      apply(p.k, { decision = kind == "MS" and "ms-roll" or "os-roll", name = who, roll = best, reason = it.early })
      result(p, ("goes to %s (%s %d)."):format(who, kind, best))
    end
  end
  changed()
end
ml.finish = finish

local function allAnswered(p)
  local answered = 0
  for _, n in ipairs(p.names) do
    local fk = fkey(n)
    if fk then
      if not p.answers[fk] then return false end
      answered = answered + 1
    end
  end
  if p.expectedCount and answered < p.expectedCount then return false end
  return true
end
local function ensurePromptMember(p, who)
  local n = promptKey(p, who)
  if n and p.set[n] then return n end
  if not p.all then return nil end
  local m = ml.inRaid(who)
  if m and m.name then
    local fk = fkey(m.name)
    if fk then
      if not p.set[fk] then
        p.names[#p.names + 1] = m.name
        p.set[fk] = m.name
      end
      return fk
    end
  end
  local roster = ml.roster()
  local groupSize = (ns.group and ns.group.size and ns.group.size()) or #roster
  if p.incompleteRoster or groupSize > #roster then
    local s = short(who)
    local fk = fkey(s)
    if fk then
      if not p.set[fk] then
        p.names[#p.names + 1] = s
        p.set[fk] = s
      end
      return fk
    end
  end
  return nil
end
local ROLL_RANK = { MS = 4, OS = 3, Roll = 2, Pass = 1 }
local function rollBetter(a, b)
  local ra, rb = ROLL_RANK[a and a.kind or ""] or 2, ROLL_RANK[b and b.kind or ""] or 2
  if ra ~= rb then return ra > rb end
  return (a and a.roll or 0) > (b and b.roll or 0)
end
local function addRoll(p, name, x)
  local r = loot.row(p.k)
  if not r then return end
  r.rolls = r.rolls or {}
  for i, y in ipairs(r.rolls) do
    if y.round == (x and x.round) and ((x and y and sameName(y.name, x.name)) or (x and y and y.name == x.name)) then
      if y.kind == "Pass" and x.kind ~= "Pass" then
        r.rolls[i] = x
      elseif x.kind == "Pass" and y.kind ~= "Pass" then
        return
      elseif rollBetter(x, y) then
        r.rolls[i] = x
      end
      return
    end
  end
  r.rolls[#r.rolls + 1] = x
end

-- A /roll line (CHAT_MSG_SYSTEM). Returns true when it belongs to the open prompt round (so the tracker doesn't also file
-- it under another row). Only a prompted raider's first roll of the right range in a round counts.
function ml.onRoll(who, roll, lo, hi)
  -- this raider's own roll: dismiss their local prompt immediately when it matches a valid range for the round
  local mine = ml.myPrompt and ml.myPrompt()
  if mine and not mine.myRoll and isSelfName(who) and lo == 1 and (hi == 100 or hi == 99) then
    local valid = (mine.kind == "R" and hi == 100)
      or (mine.kind == "B" and (hi == 100 or hi == 99))
      or (mine.kind == "M" and hi == 100)
      or (mine.kind == "O" and hi == 99)
    if valid then
      mine.myRoll = { roll = roll, kind = hi == 99 and "OS" or (mine.kind == "R" and "Roll" or "MS") }
      mine.answered = mine.answered or (hi == 99 and "os" or (mine.kind == "R" and "roll" or "ms"))
      mine.dismissed = true
      changed()
    end
  end
  ml.expirePrompts()
  local p = ml.openPrompt()
  if not p then return false end
  local n = ensurePromptMember(p, who)
  if not (n and p.set[n]) then return false end
  if p.answers[n] then return true end
  local kind
  if lo == 1 and hi == 100 then kind = (p.kind == "R") and "Roll" or ((p.kind == "B" or p.kind == "M") and "MS" or nil)
  elseif lo == 1 and hi == 99 then kind = (p.kind == "B" or p.kind == "O") and "OS" or nil end
  if not kind then return true end -- wrong range: doesn't count; the raider may still roll the right one
  p.answers[n] = "roll"
  p.rolls[n] = { roll = roll, kind = kind }
  addRoll(p, n, { name = p.set[n], guid = select(1, loot.member(p.set[n])), roll = roll, min = lo, max = hi, kind = kind, at = now(), round = p.round })
  changed()
  if allAnswered(p) then finish(p.id) end
  return true
end
-- Pass: the raider's addon (MLA) or "pass" in raid chat.
function ml.onPass(who)
  ml.expirePrompts()
  local p = ml.openPrompt()
  if not p then return false end
  local n = ensurePromptMember(p, who)
  if not (n and p.set[n]) or p.answers[n] then return false end
  p.answers[n] = "pass"
  addRoll(p, n, { name = p.set[n], kind = "Pass", at = now(), round = p.round })
  changed()
  if allAnswered(p) then finish(p.id) end
  return true
end

-- Early-award an open (or just-closed) MS / OS roll round to a raider who rolled.
-- Closes the open prompt cleanly, records ms-roll / os-roll with their roll, and announces the winner.
function ml.awardRoll(k, who)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return nil, "decided" end
  local it = itemOf(k)
  local p = (it.prompt and prompts[it.prompt]) or (it.last and prompts[it.last])
  if not p or p.kind == "R" then return nil, "round" end
  local pk = promptKey(p, who)
  local rl = pk and p.rolls[pk]
  if not rl then return nil, "no-roll" end
  local winner = p.set[pk] or who
  local kind = rl.kind == "OS" and "OS" or "MS"
  if p.open then
    p.open = false
    send(table.concat({ ml.MSG.ended, V, p.id }, ":"))
    ml.endPrompt(p.id, true)
    if it.prompt == p.id then it.prompt = nil end
    it.last = p.id
  end
  local ok, err = apply(k, { decision = kind == "OS" and "os-roll" or "ms-roll", name = winner, roll = rl.roll, reason = it.early })
  if not ok then return nil, err end
  result(p, ("goes to %s (%s %d)."):format(winner, kind, rl.roll))
  return true
end

-- ---------- bank and disenchant ----------
-- Records Bank (bind-on-equip only) or Disenchant; gives the item when the banker / enchanter is in the raid and the
-- item is in the open loot window. While present listed raiders haven't passed it needs a reason (ml.skipsOrder).
-- Returns true and "given" or "by-hand", or nil and a reason.
local function toChar(k, decision, reason)
  local r = loot.row(k)
  if not r then return nil, "row" end
  if r.decision then return ml.override(k, decision, reason) end
  reason = reasonFor(k, decision, nil, reason)
  local ok, err = ml.check(k, decision, nil, reason)
  if not ok then return nil, err end
  if reason ~= nil and reason ~= "" and not ml.reason(reason) then return nil, "reason" end
  apply(k, { decision = decision, reason = reason and ml.reason(reason) or nil })
  local who = decision == "bank" and ml.banker() or ml.enchanter()
  if who and ml.inRaid(who) then
    for slot = 1, call(GetNumLootItems) or 0 do
      if loot.slotRow and loot.slotRow(slot) == k and loot.give(slot, who) then return true, "given" end
    end
  end
  return true, "by-hand"
end
function ml.bank(k, reason) return toChar(k, "bank", reason) end
function ml.disenchant(k, reason) return toChar(k, "disenchant", reason) end

-- Gives the decided item to its destination while it is in the open loot window.
function ml.give(k)
  local r = loot.row(k)
  if not (r and r.wname) then return false end
  for slot = 1, call(GetNumLootItems) or 0 do
    if loot.slotRow and loot.slotRow(slot) == k then return loot.give(slot, r.wname) end
  end
  return false
end

-- ---------- raider side ----------
-- A prompt from the master looter (or the master looter's own copy). names: "*" (every raider) or a comma list; split
-- prompts with the same id add names.
function ml.receivePrompt(pid, kind, item, secs, rank, tied, names, iname, link)
  local mine = names == "*"
  local my = selfRosterName() or me()
  local list = {}
  for n in tostring(names):gmatch("[^,]+") do list[#list + 1] = n if my and sameName(n, my) then mine = true end end
  local p = inbox[pid]
  if not p then
    p = { id = pid, kind = kind, item = item, secs = secs, rank = rank, tied = tied, names = {}, endsAt = clock() + secs, mine = false,
      iname = iname or select(1, ns.getItemInfo(item)), link = link }
    inbox[pid] = p
    if C_Timer and C_Timer.After then C_Timer.After(secs, function() ml.endPrompt(pid) end) end
  elseif link and not p.link then
    p.link = link
  end
  for _, n in ipairs(list) do p.names[#p.names + 1] = n end
  if mine then p.mine = true end
  changed()
  return p
end
function ml.endPrompt(pid, quiet)
  local p = inbox[pid]
  if p and not p.done then p.done = true if not quiet then changed() end end
end
-- The prompt this raider answers now (newest open one), or nil.
function ml.myPrompt()
  local best
  for _, p in pairs(inbox) do
    if p.mine and not p.done and not p.dismissed and p.endsAt > clock() and (not best or p.endsAt > best.endsAt) then best = p end
  end
  return best
end
function ml.minimize(pid, on) local p = inbox[pid] if p then p.min = on and true or false changed() end end
-- Roll / MS / OS / Pass from the dialog: /roll through RandomRoll and an MLA message (Pass counts at once).
function ml.answer(pid, what)
  local p = inbox[pid]
  if not p or p.done or p.answered then return nil end
  local code = ({ pass = "P", roll = "R", ms = "M", os = "O" })[what]
  if not code then return nil end
  p.answered = what
  p.dismissed = true
  if what == "pass" then
    local my = selfRosterName() or me()
    local own = prompts[pid] and prompts[pid].open
    local m = ml.mlName()
    if my and (own or (m and sameName(m, my))) then ml.onPass(my) end
  else
    local hi = (what == "os") and 99 or 100
    p.rolled = hi
    if RandomRoll then pcall(RandomRoll, 1, hi) end
  end
  send(table.concat({ ml.MSG.answer, V, pid, code }, ":"))
  changed()
  return true
end

-- ---------- raider side: wishlist award confirmation ----------
function ml.receiveConfirm(cid, item, rank, roll, source, winner, prevWinner, prevRank, prevClass, nextKind, nextName, nextClass, nextVal, mode, iname, link)
  if not cid or cid == "" or not isSelfName(winner) then return nil end
  confirmSeq = confirmSeq + 1
  local rollNum = tonumber(roll) or 0
  local icf = {
    id = cid,
    seq = confirmSeq,
    item = tonumber(item) or item,
    iname = iname or select(1, ns.getItemInfo(tonumber(item) or item)),
    link = link or select(2, ns.getItemInfo(tonumber(item) or item)),
    rank = tonumber(rank) or 0,
    roll = rollNum > 0 and rollNum or nil,
    source = source or (rollNum > 0 and "R" or "S"),
    winner = winner,
    prevWinner = (type(prevWinner) == "string" and prevWinner ~= "") and prevWinner or nil,
    prevRank = (tonumber(prevRank) or 0) > 0 and tonumber(prevRank) or nil,
    prevClass = (type(prevClass) == "string" and prevClass ~= "") and prevClass or nil,
    nextKind = (type(nextKind) == "string" and nextKind ~= "") and nextKind or "M",
    nextName = (type(nextName) == "string" and nextName ~= "") and nextName or nil,
    nextClass = (type(nextClass) == "string" and nextClass ~= "") and nextClass or nil,
    nextVal = (tonumber(nextVal) or 0) > 0 and tonumber(nextVal) or nil,
    isBag = mode ~= "C",
    done = false,
    min = false,
  }
  confirmInbox[cid] = icf
  changed()
  return icf
end
function ml.endConfirm(cid, quiet)
  local icf = confirmInbox[cid]
  if icf and not icf.done then icf.done = true if not quiet then changed() end end
end
-- The wishlist confirmation popup this raider should answer now (oldest open one), or nil.
function ml.myConfirm()
  local best
  for _, c in pairs(confirmInbox) do
    if not c.done and not c.answered and (not best or (c.seq or 0) < (best.seq or 0)) then best = c end
  end
  return best
end
function ml.minimizeConfirm(cid, on)
  local icf = confirmInbox[cid]
  if icf then icf.min = on and true or false changed() end
end
function ml.answerConfirm(cid, what)
  local icf = confirmInbox[cid]
  if not icf or icf.done or icf.answered then return nil end
  if what ~= "want" and what ~= "pass" then return nil end
  icf.answered = what
  icf.done = true
  local cf = confirms[cid]
  if cf and cf.open then
    if what == "want" then ml.confirmAccept(cf.k) else ml.confirmPass(cf.k) end
    return true
  end
  send(table.concat({ ml.MSG.confirmAns, V, cid, what == "want" and "Y" or "P" }, ":"))
  changed()
  return true
end

-- ---------- wiring ----------
local function splitColon(s)
  local out = {}
  local pos = 1
  while true do
    local i = s:find(":", pos, true)
    if not i then out[#out + 1] = s:sub(pos) break end
    out[#out + 1] = s:sub(pos, i - 1)
    pos = i + 1
  end
  return out
end
local function handlers()
  if not (ns.comms and ns.comms.handlers) then return end
  local H = ns.comms.handlers
  H[ml.MSG.hello] = function(sender) if fromML(sender) then send(ml.MSG.here .. ":" .. V) end end
  H[ml.MSG.here] = function(sender) ml.noteAddonSeen(sender, "RAID") end
  H[ml.MSG.prompt] = function(sender, rest)
    if not fromML(sender) then return end -- never trust a prompt that doesn't come from the current master looter
    local v, pid, kind, item, secs, rank, tied, names = rest:match("^(%d+):(%w+):([RBMO]):(%d+):(%d+):(%d+):(%d+):(.+)$")
    if v ~= V then return end
    secs = math.max(5, math.min(600, tonumber(secs)))
    ml.receivePrompt(pid, kind, tonumber(item), secs, tonumber(rank), tonumber(tied), names)
  end
  H[ml.MSG.ended] = function(sender, rest)
    if not fromML(sender) then return end
    local v, pid = rest:match("^(%d+):(%w+)$")
    if v == V then ml.endPrompt(pid) end
  end
  H[ml.MSG.drop] = function() end -- older clients may still send drop notes; ignore them quietly
  H[ml.MSG.answer] = function(sender, rest)
    local v, pid, code = rest:match("^(%d+):(%w+):([PRMO])$")
    if v ~= V then return end
    local p = prompts[pid]
    if p and p.open and code == "P" then ml.onPass(sender) end
  end
  H[ml.MSG.confirm] = function(sender, rest)
    if not fromML(sender) then return end
    local f = splitColon(rest)
    if f[1] ~= V or not f[2] or f[2] == "" or not tonumber(f[3]) then return end
    ml.receiveConfirm(f[2], tonumber(f[3]), tonumber(f[4]), tonumber(f[5]), f[6], f[7], f[8], tonumber(f[9]), f[10],
      f[11], f[12], f[13], tonumber(f[14]), f[15])
  end
  H[ml.MSG.confirmEnd] = function(sender, rest)
    if not fromML(sender) then return end
    local v, cid = rest:match("^(%d+):(%w+)$")
    if v == V then ml.endConfirm(cid) end
  end
  H[ml.MSG.confirmAns] = function(sender, rest)
    local v, cid, code = rest:match("^(%d+):(%w+):([YP])$")
    if v ~= V then return end
    local cf = confirms[cid]
    if not (cf and cf.open and sameName(sender, cf.winner)) then return end
    if code == "Y" then ml.confirmAccept(cf.k) else ml.confirmPass(cf.k) end
  end
end
handlers()

ns.on("GROUP_ROSTER_UPDATE", function()
  local g = isGrouped()
  if not g then
    seenAddonFull, seenAddonFirst = {}, {}
    confirms, confirmInbox, lastDirectNotice = {}, {}, nil
    for _, it in pairs(items) do it.confirm = nil it.confirmNotice = nil end
  end
  wasInGroup = g
end)

-- Raid chat "pass" from a prompted raider counts as Pass (and dismisses this raider's own local prompt).
local function onChat(msg, sender)
  if ns.unusable(msg) or ns.unusable(sender) or type(msg) ~= "string" then return end
  if msg:lower():gsub("^%s+", ""):gsub("%s+$", "") ~= "pass" then return end
  local mine = ml.myPrompt and ml.myPrompt()
  if mine and isSelfName(sender) then
    mine.answered = mine.answered or "pass"
    mine.dismissed = true
    changed()
  end
  if ml.openPrompt() then ml.onPass(sender) end
end
ns.on("CHAT_MSG_RAID", onChat)
ns.on("CHAT_MSG_RAID_LEADER", onChat)
ns.on("CHAT_MSG_PARTY", onChat)
ns.on("CHAT_MSG_PARTY_LEADER", onChat)

-- The master looter opens the loot window: ask who has the addon.
ns.on("LOOT_OPENED", function()
  if not (loot.isML() and ml.isMasterLoot()) then return end
  hello()
end)

-- Blizzard's MasterLooterFrame ("Assign Loot" menu) can appear semi-transparent over other windows,
-- and UI skins can fade or hide textures directly on the frame. Attach an unnamed, mouse-transparent
-- child frame at MasterLooterFrame's own frame level (above Blizzard's panel Bg regions, below child
-- buttons at level + 1) with an opaque dark texture inset 4 px inside the border, and re-apply it
-- and DIALOG strata every time the dialog opens without touching protected buttons, replacing
-- handlers, or writing fields onto the Blizzard frame.
local mlBg, mlBgTex, mlBgParent, mlHookedFrame, mlShowHooked
local function applyMlBgColor(tex)
  if type(tex.SetColorTexture) == "function" then
    pcall(tex.SetColorTexture, tex, 0.05, 0.04, 0.035, 0.97)
  elseif type(tex.SetTexture) == "function" then
    pcall(tex.SetTexture, tex, "Interface\\Buttons\\WHITE8X8")
    if type(tex.SetVertexColor) == "function" then
      pcall(tex.SetVertexColor, tex, 0.05, 0.04, 0.035, 0.97)
    end
  end
end

local function polishMasterLooterFrame(f)
  f = f or _G.MasterLooterFrame
  if not f then return end
  if f.SetFrameStrata then
    pcall(f.SetFrameStrata, f, "DIALOG")
  end
  if (not mlBg or mlBgParent ~= f) and type(_G.CreateFrame) == "function" then
    local ok, bg = pcall(_G.CreateFrame, "Frame", nil, f)
    if ok and bg then
      local tex
      if bg.CreateTexture then
        local tok, t = pcall(bg.CreateTexture, bg, nil, "BACKGROUND")
        if tok and t then tex = t end
      end
      if tex then
        mlBg, mlBgTex, mlBgParent = bg, tex, f
      end
    end
  end
  if mlBg and mlBgParent == f then
    if mlBg.EnableMouse then pcall(mlBg.EnableMouse, mlBg, false) end
    if mlBg.EnableMouseWheel then pcall(mlBg.EnableMouseWheel, mlBg, false) end
    if mlBg.SetFrameStrata then pcall(mlBg.SetFrameStrata, mlBg, "DIALOG") end
    if f.GetFrameLevel and mlBg.SetFrameLevel then
      local ok, lvl = pcall(f.GetFrameLevel, f)
      if ok and type(lvl) == "number" then
        pcall(mlBg.SetFrameLevel, mlBg, lvl)
      end
    end
    if mlBg.ClearAllPoints then pcall(mlBg.ClearAllPoints, mlBg) end
    if mlBg.SetPoint then
      pcall(mlBg.SetPoint, mlBg, "TOPLEFT", f, "TOPLEFT", 4, -4)
      pcall(mlBg.SetPoint, mlBg, "BOTTOMRIGHT", f, "BOTTOMRIGHT", -4, 4)
    end
    if mlBg.SetAlpha then pcall(mlBg.SetAlpha, mlBg, 1) end
    if mlBg.Show then pcall(mlBg.Show, mlBg) end
    if mlBgTex then
      applyMlBgColor(mlBgTex)
      if mlBgTex.SetAllPoints then pcall(mlBgTex.SetAllPoints, mlBgTex, mlBg) end
      if mlBgTex.SetAlpha then pcall(mlBgTex.SetAlpha, mlBgTex, 1) end
      if mlBgTex.Show then pcall(mlBgTex.Show, mlBgTex) end
    end
  end
end

local function hookMasterLooterFrame()
  local f = _G.MasterLooterFrame
  if f and mlHookedFrame ~= f then
    mlHookedFrame = f
    if f.HookScript then
      pcall(f.HookScript, f, "OnShow", function(self) polishMasterLooterFrame(self) end)
    end
    if f.IsShown then
      local ok, shown = pcall(f.IsShown, f)
      if ok and shown then polishMasterLooterFrame(f) end
    end
  end
  if not mlShowHooked and type(_G.MasterLooterFrame_Show) == "function" and type(_G.hooksecurefunc) == "function" then
    mlShowHooked = true
    pcall(_G.hooksecurefunc, "MasterLooterFrame_Show", function() polishMasterLooterFrame(_G.MasterLooterFrame) end)
  end
end
ns.on("PLAYER_LOGIN", hookMasterLooterFrame)
ns.on("ADDON_LOADED", hookMasterLooterFrame)

-- Test hook: forget every prompt (a new raid night, or a test).
function ml.reset()
  items, prompts, inbox, confirms, confirmInbox, confirmSeq, lastDirectNotice = {}, {}, {}, {}, {}, 0, nil
  seenAddonFull, seenAddonFirst, wasInGroup, helloAt, lastRosterAsk, tooltipCache = {}, {}, false, -1e9, -1e9, {}
end
