-- Raids & Signups (mockup frames c1-c3): the next three raid nights as cards and every raid in a table with my status,
-- the sign-up panel (character, spec with the active talents preselected, the raid role for this raid - Tank, Healer or DPS,
-- starting as the spec's role - and a note for officers; close X, Cancel or Esc), and the roster (groups by party, the Signups / Bench pool; your own characters
-- framed in red with a You chip). Groups are edited on the site only (Q6).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "raids", label = "Raids & Signups" }
local LIST_TABS = { { label = "Raids", id = "raids" }, { label = "My signups", id = "mine" }, { label = "Addon versions", id = "versions" } }
local ROSTER_TABS = { { label = "Roster", id = "roster" }, { label = "Signups", id = "signups" } }

local function raidOf(group) return api("feed", "raid", group) or (function()
  for _, r in ipairs(api("feed", "raids") or {}) do if r.group == group then return r end end
end)() end
local function modeText(r) return r.mode == "static" and "Static roster" or "Open signups" end

-- The list has no Past raids tab any more (past raids are on the site); a tab id that no longer exists (such as "past"
-- from before) shows the Raids tab.
local LIST_TAB = { raids = true, mine = true, versions = true }
local function listTab(st) if st.view ~= "roster" and st.tab and not LIST_TAB[st.tab] then st.tab = "raids" end end
function page.tabs(st) listTab(st) return st.view == "roster" and ROSTER_TABS or LIST_TABS end
function page.onTab(st, id)
  if st.view ~= "roster" and id == "versions" then
    api("versionAudit", "startCheck")
  end
end
function page.head(st)
  if st.view == "roster" then
    local r = raidOf(st.group) or {}
    local s, e = api("feed", "nextOccurrence", r)
    local count = r.counts and r.counts.total
    local parts = {}
    if s then parts[#parts + 1] = K.day(s) parts[#parts + 1] = K.range(s, e) end
    parts[#parts + 1] = modeText(r)
    if count then parts[#parts + 1] = count .. (r.mode == "static" and " on roster" or " signed up") end
    return (r.instance or "Raid") .. " · " .. (r.name or ""), table.concat(parts, " · ")
  end
  listTab(st)
  if st.tab == "versions" then
    local snap = api("versionAudit", "snapshot")
    if snap and snap.scope == "raid" then
      local n = snap.counts.total
      return "Raids & Signups", ("Addon versions of the %d %s in your raid"):format(n, n == 1 and "player" or "players")
    elseif snap and snap.scope == "party" then
      local n = snap.counts.total
      return "Raids & Signups", ("Addon versions of the %d %s in your party"):format(n, n == 1 and "player" or "players")
    end
    return "Raids & Signups", "Join a raid or party to check addon versions"
  end
  return "Raids & Signups", "Sign up, check who's going, see the roster"
end
local FRESH = { fresh = { "ok", "Fresh", true }, aging = { "warn", "Aging" }, stale = { "bad", "Stale" } }
function page.right(c, x, y, st)
  if st.view == "roster" then
    local status, d = K.signupStatus(st.group)
    local r = raidOf(st.group)
    local label = (status == "signed" or status == "pending") and "Edit my signup" or "Sign up"
    local w
    if K.isStatic(r) and status ~= "pending" and status ~= "bench" then
      -- officers set a static roster: no Sign up (nor Edit); a character-name chip (or On roster) when you are placed, else nothing
      local _, lw = K.staticLabel(c, "rStatic", x, y, status, { right = true, mid = 26, name = K.charName(d.guid) })
      w = lw or 0
    elseif K.isStatic(r) and status == "bench" then
      local _, cw = c:chip("rBench", x, y, "mute", "On Bench", { right = true, mid = 26 })
      w = cw
    else
      _, w = c:button("rEdit", x, y, label, { variant = "pri", sm = true, right = true, mid = 26,
        disabled = not K.canSignUp(), onClick = function() UI.openSignup(st.group) end })
    end
    local bx = x - w - (w > 0 and 8 or 0)
    local _, bw2 = c:button("rBack", bx, y, "Back to raids", { variant = "ghost", sm = true, right = true, mid = 26,
      onClick = function() st.view, st.tab, st.group = nil, "raids", nil UI.redraw() end })
    -- Invite all: raid leaders and assistants, or solo/party-leader officers (UI.canInviteAll); hidden for everyone else.
    -- While it runs for this raid the button shows the progress and stops the run.
    if UI.canInviteAll() then
      local g = st.group
      local run = UI.inviteState(g)
      local label = run and ("Stop · " .. run.done .. "/" .. run.total) or "Invite all"
      c:button("rInvite", bx - bw2 - 8, y, label, { variant = run and "danger" or "pri", sm = true, right = true, mid = 26,
        onClick = function() UI.inviteAll(g) end,
        tip = function(tt)
          local now = UI.inviteState(g)
          if now then
            tt:SetText("Inviting", 1, 1, 1)
            local what = now.phase == "join" and "Waiting for someone to join, then the party becomes a raid."
              or now.phase == "raid" and "Waiting for the party to become a raid."
              or now.paused and "Paused for combat." or "One invite every few tenths of a second."
            K.tipLine(tt, now.done .. " of " .. now.total .. " sent. " .. what .. " Click to stop.", "ink2", true)
          else
            tt:SetText("Invite all", 1, 1, 1)
            K.tipLine(tt, "Invites everyone on this raid's roster who isn't in your group yet, one at a time. Bench players are skipped.", "ink2", true)
          end
        end })
    end
    return
  end
  listTab(st)
  if st.tab == "versions" then return end
  local f = api("feed", "freshness", "raids") or "none"
  local s = api("feed", "section", "raids")
  local t = FRESH[f]
  if t then c:chip("fresh", x, y, t[1], t[2] .. (api("feed", "asOf", "raids") and (" · " .. K.when(api("feed", "asOf", "raids"))) or ""), { check = t[3], right = true, mid = 26 }) end
end

-- ---------------------------------------------------------------- Invite all (roster view)
-- Group state, read through whichever calls this client has (IsInGroup and GetNumGroupMembers on current clients; the
-- older GetNumRaidMembers and GetNumPartyMembers otherwise). Every call is guarded: a missing one reads as "no".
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
  if ns.group and ns.group.isInRaid then return ns.group.isInRaid() end
  local v = yes(IsInRaid)
  if v ~= nil then return v end
  return num(GetNumRaidMembers) > 0
end
local function inGroup()
  if ns.group and ns.group.isInGroup then return ns.group.isInGroup() end
  local v = yes(IsInGroup)
  if v ~= nil then return v end
  return num(GetNumGroupMembers) > 0 or num(GetNumRaidMembers) > 0 or num(GetNumPartyMembers) > 0
end
-- Members in the party or raid, the player included (0 when solo).
local function members()
  if ns.group and ns.group.size then return ns.group.size() end
  if type(GetNumGroupMembers) == "function" then return num(GetNumGroupMembers) end
  local r = num(GetNumRaidMembers)
  if r > 0 then return r end
  local p = num(GetNumPartyMembers)
  return p > 0 and p + 1 or 0
end
local function groupSize() return math.max(1, members()) end
local function inCombat() return yes(InCombatLockdown) or false end

local PARTY_MAX, RAID_MAX = 5, 40
local INVITE_WAIT = 120 -- seconds a solo player's first invites have to be accepted before the rest are dropped
local INVITE_GAP = 0.3  -- seconds between two invites: the client drops invites sent in a burst
UI.INVITE_GAP = INVITE_GAP
-- "Testwin-Some Realm" and "TESTWIN" are the same character to the group checks: no realm, lower case.
local function short(name)
  if name == nil or ns.unusable(name) then return nil end
  local s = tostring(name)
  return (s:match("^([^%-]+)") or s):lower()
end
local function inviteFn() return (C_PartyInfo and C_PartyInfo.InviteUnit) or InviteUnit end
local function convertFn() return (C_PartyInfo and C_PartyInfo.ConvertToRaid) or ConvertToRaid end
local function unitName(unit)
  if type(UnitName) ~= "function" then return nil end
  local ok, n = pcall(UnitName, unit)
  if ok and n and not ns.unusable(n) and n ~= "" and n ~= UNKNOWNOBJECT then return n end
end
-- Raid roster rank for the player (2 = leader, 1 = assistant, 0 = member) as a fallback when UnitIsGroupLeader or
-- UnitIsGroupAssistant is unavailable, errors, or returns a secret value on the Forever client.
local function myRaidRank()
  if not inRaid() or type(GetRaidRosterInfo) ~= "function" then return nil end
  local me = short(unitName("player"))
  if not me then return nil end
  for i = 1, RAID_MAX do
    local ok, name, rank = pcall(GetRaidRosterInfo, i)
    if ok and name ~= nil and short(name) == me then
      if not ns.unusable(rank) and type(rank) == "number" then return rank end
      return nil
    end
  end
  return nil
end
local function isLeader()
  local v = yes(UnitIsGroupLeader, "player")
  if v ~= nil then return v end
  return myRaidRank() == 2
end
local function isAssist()
  local v = yes(UnitIsGroupAssistant, "player")
  if v ~= nil then return v end
  return myRaidRank() == 1
end

-- In a raid: visible to anyone who is the raid leader or a raid assistant (regardless of the site officer section).
-- Outside a raid: visible only to guild officers (feed.isOfficer) who are solo or the party leader.
function UI.canInviteAll()
  if inRaid() then return isLeader() or isAssist() end
  if not api("feed", "isOfficer") then return false end
  if not inGroup() then return true end
  return isLeader()
end
-- Short, lower-case names of everyone in the player's party or raid (the player included): player, party1..4 and
-- raid1..40, plus the raid roster where the client has it.
local function groupNames()
  local out = {}
  local function add(n) local k = short(n) if k then out[k] = true end end
  if ns.group and ns.group.members then
    for _, m in ipairs(ns.group.members()) do add(m.name) end
  end
  add(unitName("player"))
  for i = 1, 4 do add(unitName("party" .. i)) end
  for i = 1, RAID_MAX do add(unitName("raid" .. i)) end
  if inRaid() and type(GetRaidRosterInfo) == "function" then
    for i = 1, RAID_MAX do
      local ok, n = pcall(GetRaidRosterInfo, i)
      if ok and n then add(n) end
    end
  end
  return out
end
-- The set above, or an empty one while the player isn't in a group (the roster marks no one then).
function UI.groupMembers() return inGroup() and groupNames() or {} end
function UI.inMyGroup(name, set) local k = short(name) return k ~= nil and (set or UI.groupMembers())[k] == true end

-- The name the invite call gets: the bare name for the player's own realm, Name-Realm only for another realm.
local function myRealm()
  local r = (type(GetNormalizedRealmName) == "function" and GetNormalizedRealmName()) or (type(GetRealmName) == "function" and GetRealmName()) or ""
  return (tostring(r):gsub("[%s%-]", "")):lower()
end
local function inviteName(name)
  local base, realm = tostring(name):match("^([^%-]+)%-(.+)$")
  if not base then return name end
  if (realm:gsub("[%s%-]", "")):lower() == myRealm() then return base end
  return name
end
UI.inviteName = inviteName

-- The name the invite call needs for a roster member. The site's roster has bare names, and an invite by a bare name only
-- finds a character on the player's own realm, so a character on another (connected) realm needs Name-Realm. In order:
--   1. the member's GUID: GetPlayerInfoByGUID gives the name and realm ("" or nil: the player's own realm);
--   2. the guild roster (GetGuildRosterInfo names are "Name-Realm" for other realms), by GUID, then by name;
--   3. the bare name, as before (UI.inviteName).
-- Name-Realm is written without spaces or hyphens in the realm, the form the invite call takes. Every game call is
-- guarded; a value the client won't let addons read (a secret value) is never used. Returns the name and where it came
-- from ("guid", "guild" or "name"), or nil when the only name there is can't be read.
local function readable(v) return v ~= nil and not ns.unusable(v) and type(v) == "string" and v ~= "" end
local function withRealm(base, realm)
  if not readable(realm) then return base end
  local r = realm:gsub("[%s%-]", "")
  if r == "" or r:lower() == myRealm() then return base end
  return base .. "-" .. r
end
local function rosterTarget(full)
  local base, realm = full:match("^([^%-]+)%-(.+)$")
  if not base then return full end
  return withRealm(base, realm)
end
-- The guild roster's names, read again the next time a name is needed after GUILD_ROSTER_UPDATE (dirty).
local guild = { dirty = true }
local GUILD_STALE = 180 -- seconds: an older (or empty) roster is asked for again when Invite all is clicked
local function now() return GetTime and GetTime() or 0 end
local function guildRoster()
  local c = guild
  if not c.dirty then return c end
  if type(GetNumGuildMembers) ~= "function" or type(GetGuildRosterInfo) ~= "function" then return c end
  local okN, n = pcall(GetNumGuildMembers)
  n = okN and tonumber(n) or 0
  local byName, byGuid, any = {}, {}, false
  for i = 1, n do
    local r = { pcall(GetGuildRosterInfo, i) }
    local full, guid = r[2], r[18] -- name is the 1st value, the GUID the 17th (current clients)
    if r[1] and readable(full) then
      local k, t = short(full), rosterTarget(full)
      -- the same name on two realms: the one on the player's own realm (the bare name) wins
      if k and (byName[k] == nil or not t:find("-", 1, true)) then byName[k] = t any = true end
      if readable(guid) then byGuid[guid] = t end
    end
  end
  -- nothing read (no guild, or the roster hasn't loaded): read again next time
  if any then c.byName, c.byGuid, c.at, c.dirty = byName, byGuid, now(), false end
  return c
end
-- Asks the server for the guild roster when the one we have is empty or a few minutes old (once per click at most).
local function askGuildRoster()
  local c = guildRoster()
  if c.byName and c.at and now() - c.at < GUILD_STALE then return false end
  local f = (C_GuildInfo and C_GuildInfo.GuildRoster) or GuildRoster
  if type(f) ~= "function" then return false end
  return (pcall(f))
end
function UI.inviteTarget(name, guid)
  if readable(guid) and type(GetPlayerInfoByGUID) == "function" then
    local ok, _, _, _, _, _, n, realm = pcall(GetPlayerInfoByGUID, guid)
    if ok and readable(n) then return withRealm(n:match("^([^%-]+)") or n, realm), "guid" end
  end
  local c = guildRoster()
  local t = readable(guid) and c.byGuid and c.byGuid[guid]
  if t then return t, "guild" end
  if not readable(name) then return nil end
  t = c.byName and c.byName[short(name)]
  if t then return t, "guild" end
  return inviteName(name), "name"
end

-- Who Invite all invites for a raid: in open mode everyone signed up (or placed in a group), in static mode everyone
-- placed in a group; the static pool (party = nil) is the Bench and is skipped. The player and anyone already in the
-- group are skipped. Returns the names to invite and the counts { inGroup, bench }.
local function plan(group)
  local r = raidOf(group)
  local roster = r and api("feed", "roster", group) or nil
  if not roster then return nil end
  local static = K.isStatic(r)
  local have = groupNames()
  local meGuid = UnitGUID and UnitGUID("player")
  local me = short(unitName("player"))
  local names, seen, skip, guids = {}, {}, { inGroup = 0, bench = 0 }, {}
  for _, m in ipairs(roster) do
    local key = short(m.name)
    if key and not seen[key] and not (meGuid and m.guid == meGuid) and key ~= me then
      seen[key] = true
      local onRaid = static and m.party ~= nil or (not static and (m.signed or m.party ~= nil))
      if static and m.party == nil then skip.bench = skip.bench + 1
      elseif not onRaid then -- open mode: in the pool without a signup; not part of the raid
      elseif have[key] then skip.inGroup = skip.inGroup + 1
      else names[#names + 1] = m.name guids[m.name] = m.guid end
    end
  end
  return names, skip, guids
end
function UI.invitePlan(group)
  local names, skip = plan(group)
  return names, skip
end

-- "Invite all: invited 12, skipped 3 already in group, skipped 2 bench." (extra: a sentence after it)
local function summary(invited, skip, extra, lead)
  local parts = { type(invited) == "string" and invited or ("invited " .. invited) }
  if (skip.inGroup or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.inGroup .. " already in group" end
  if (skip.bench or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.bench .. " bench" end
  if (skip.full or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.full .. " (raid full)" end
  if (skip.failed or 0) > 0 then parts[#parts + 1] = skip.failed .. " failed" end
  if (skip.unreadable or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.unreadable .. " (name not readable)" end
  if (skip.notFound or 0) > 0 then parts[#parts + 1] = skip.notFound .. " not found (wrong realm or offline)" end
  if (skip.grouped or 0) > 0 then parts[#parts + 1] = skip.grouped .. " already in another group" end
  return "Invite all: " .. (lead or "") .. table.concat(parts, ", ") .. "." .. (extra and (" " .. extra) or "")
end
UI.inviteSummary = summary

-- Redraws the roster (the button's label and the in-group marks) when it is on screen.
local function refresh()
  if UI.shown and UI.shown() and UI.current == "raids" and UI.state("raids").view == "roster" then UI.redraw() end
end

-- One-shot loot setup after Invite all converts a party to a raid: sets Master Looter to the player, then sets the
-- loot threshold to Rare (3) once master loot settles. Never fights a later manual change; clears if conversion fails,
-- times out, leadership changes, or the player leaves the group.
local pendingRaidLoot
local LOOT_SETTLE_WAIT = 5
local function setLootMethodFn() return SetLootMethod or (C_PartyInfo and C_PartyInfo.SetLootMethod) end
local function setLootThresholdFn() return SetLootThreshold or (C_PartyInfo and C_PartyInfo.SetLootThreshold) end
local function currentLootMethod()
  if ns.getLootMethod then return (ns.getLootMethod()) end
  if type(GetLootMethod) == "function" then
    local ok, m = pcall(GetLootMethod)
    if ok and not ns.unusable(m) then return m end
  end
end
local function applyPendingRaidLoot()
  local p = pendingRaidLoot
  if not p then return end
  if not inGroup() or not isLeader() then pendingRaidLoot = nil return end
  if p.stage == "wait_raid" then
    if now() - (p.armedAt or 0) > INVITE_WAIT then pendingRaidLoot = nil return end
    if not inRaid() then return end
    local me = unitName("player")
    local setMethod = setLootMethodFn()
    if not readable(me) or type(setMethod) ~= "function" then pendingRaidLoot = nil return end
    local ok = pcall(setMethod, "master", me)
    if not ok then pendingRaidLoot = nil return end
    p.stage = "wait_master"
    p.masterSentAt = now()
    if currentLootMethod() == "master" then
      local setThresh = setLootThresholdFn()
      pendingRaidLoot = nil
      if type(setThresh) == "function" then pcall(setThresh, 3) end
      return
    end
    if C_Timer and type(C_Timer.After) == "function" then
      local token = p
      C_Timer.After(0.5, function() if pendingRaidLoot == token then applyPendingRaidLoot() end end)
      C_Timer.After(LOOT_SETTLE_WAIT, function() if pendingRaidLoot == token then pendingRaidLoot = nil end end)
    end
    return
  end
  if p.stage == "wait_master" then
    if not inRaid() then pendingRaidLoot = nil return end
    if currentLootMethod() == "master" then
      local setThresh = setLootThresholdFn()
      pendingRaidLoot = nil
      if type(setThresh) == "function" then pcall(setThresh, 3) end
      return
    end
    if now() - (p.masterSentAt or 0) >= LOOT_SETTLE_WAIT then
      pendingRaidLoot = nil
    end
  end
end
function UI.pendingRaidLoot() return pendingRaidLoot end

-- Asks the client to turn the party into a raid. Returns true when it did, else prints what the player can do.
local CONVERT_HELP = "Make the party a raid (right-click your portrait, Convert to Raid), then click Invite all again."
local function convert()
  local f = convertFn()
  if inCombat() then ns.print("Invite all: a party can't become a raid in combat. Click Invite all again after the fight.") return false end
  if not f or not isLeader() then ns.print("Invite all: only the party leader can make it a raid. " .. CONVERT_HELP) return false end
  local wasInRaid = inRaid()
  local ok, err = pcall(f)
  if not ok then ns.print("Invite all: the party couldn't be made a raid (" .. tostring(err) .. "). " .. CONVERT_HELP) return false end
  if not wasInRaid then
    pendingRaidLoot = { stage = "wait_raid", armedAt = now() }
    if inRaid() then applyPendingRaidLoot() end
  end
  return true
end

-- The running Invite all: one invite per tick, INVITE_GAP apart, so the client doesn't drop them.
--   q.names: the names still to invite, in roster order; q.sent / q.total: invites sent / names planned
--   q.phase: "send" (inviting), "join" (a solo player's first 4 are out; waiting for someone to join) or "raid" (the party
--            is becoming a raid; waiting for the client to report it)
--   q.needRaid: more are coming than a party holds; q.soloCap: invites a solo player sends before a raid is needed
--   q.cap: the most invites this run may send (room in the party or raid); q.at: when a wait began
local queue
local step

-- The tick: C_Timer.After where the client has it, else a frame's OnUpdate counting down.
local driver
function UI.inviteDriver() return driver end
-- soft: keep a tick that is already coming (events don't push the next invite back).
local function schedule(q, delay, soft)
  if soft and q.armed then return end
  q.armed = true
  q.tick = (q.tick or 0) + 1
  local id = q.tick
  local function fire() if queue == q and q.tick == id then q.armed = false step() end end
  if C_Timer and type(C_Timer.After) == "function" then
    C_Timer.After(delay, fire)
    return
  end
  if not driver then driver = CreateFrame("Frame") end
  local left = delay
  driver:SetScript("OnUpdate", function(self, elapsed)
    left = left - (tonumber(elapsed) or 0)
    if left > 0 then return end
    self:SetScript("OnUpdate", nil)
    fire()
  end)
end

-- The run's start line waits for its first invite and goes out with it ("... one at a time. Inviting Testwin (1/3).").
local function flushIntro(q, tail)
  if q and q.intro then ns.print(q.intro .. (tail and (" " .. tail) or "")) q.intro = nil end
end
local function stop(msg)
  flushIntro(queue)
  queue = nil
  if pendingRaidLoot and pendingRaidLoot.stage == "wait_raid" and not inRaid() then pendingRaidLoot = nil end
  if driver then driver:SetScript("OnUpdate", nil) end
  if msg then ns.print(msg) end
  refresh()
end
local function finish(q, extra, lead) stop(summary(q.sent, q.skip, extra or q.extra, lead)) end

-- The client's replies to invites (CHAT_MSG_SYSTEM), watched only while a run goes and for REPLY_WAIT seconds after its
-- last invite (watched: the run that sent last). The global strings where the client has them, else the English text.
local REPLY_WAIT = 5
local watched
local REPLIES = {
  { "notFound", "ERR_CHAT_PLAYER_NOT_FOUND_S", "No player named '%s' is currently playing." },
  { "notFound", "ERR_BAD_PLAYER_NAME_S", "Cannot find player '%s'." },
  { "grouped", "ERR_ALREADY_IN_GROUP_S", "%s is already in a group." },
}
-- A format string as an anchored pattern: magic characters escaped, %s (or %1$s) a capture.
local function replyPattern(fmt)
  local p = fmt:gsub("[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0")
  p = p:gsub("%%%%%d%%%$s", "(.+)"):gsub("%%%%s", "(.+)")
  return "^" .. p .. "$"
end
UI.inviteReplyPattern = replyPattern
-- "notFound" / "grouped" and the name in the reply, or nil.
local function classifyReply(msg)
  for _, r in ipairs(REPLIES) do
    local fmt = _G[r[2]]
    if fmt == nil or ns.unusable(fmt) or type(fmt) ~= "string" then fmt = r[3] end
    local who = msg:match(replyPattern(fmt))
    if who then return r[1], (who:gsub("^'(.*)'$", "%1")) end
  end
end
local HINT = "Invite all: the client could not find that name; if the character is on another realm, make sure the guild "
  .. "roster has loaded (open the guild window once) and click again."
local function onReply(msg)
  local q = queue
  if not (q and q.sentSet) then
    q = watched
    if not q or now() > (q.watchUntil or 0) then watched = nil return end
  end
  if msg == nil or ns.unusable(msg) or type(msg) ~= "string" then return end
  local kind, who = classifyReply(msg)
  local key = who and short(who)
  if not kind or not key or not q.sentSet[key] then return end -- a reply to something else (a whisper, say)
  q.skip[kind] = (q.skip[kind] or 0) + 1
  if q ~= queue then -- after the summary: a line of its own
    if kind == "notFound" then
      ns.print(("Invite all: %s not found (wrong realm or offline); %d not found in this run."):format(who, q.skip.notFound))
    else
      ns.print(("Invite all: %s is already in another group."):format(who))
    end
  end
  if kind == "notFound" and q.firstOk and not q.hinted then q.hinted = true ns.print(HINT) end
end

-- Sends one invite. Returns false when the client has no invite call (nothing more can be sent).
local function sendOne(q, name)
  local f = inviteFn()
  if type(f) ~= "function" then
    stop(summary(q.sent, q.skip, "This client has no invite call (C_PartyInfo.InviteUnit or InviteUnit), so the rest weren't invited."))
    return false
  end
  q.done = q.done + 1
  local of = math.min(q.total, q.cap)
  local target = UI.inviteTarget(name, q.guids and q.guids[name])
  if not readable(target) then
    q.skip.unreadable = (q.skip.unreadable or 0) + 1
    flushIntro(q)
    ns.print(("Invite all: skipped a name the client won't let addons read (%d/%d)."):format(q.done, of))
    return true
  end
  -- each invite in chat, with the exact name sent, so a missing realm shows
  local line = ("inviting %s (%d/%d)"):format(target, q.done, of)
  if q.intro then flushIntro(q, "I" .. line:sub(2) .. ".") else ns.print("Invite all: " .. line) end
  q.sentSet[short(target)] = true
  if short(name) then q.sentSet[short(name)] = true end
  q.watchUntil = now() + REPLY_WAIT
  watched = q
  local ok, err = pcall(f, target)
  q.calls = (q.calls or 0) + 1
  if q.calls == 1 then q.firstOk = ok end
  if ok then q.sent = q.sent + 1
  else
    q.skip.failed = (q.skip.failed or 0) + 1
    ns.print(("Invite all: inviting %s failed (%s)."):format(tostring(target), tostring(err)))
  end
  return true
end

-- Drops the queued names that are in the group by now (they joined while the queue ran); counts them as in the group.
local function prune(q)
  local have = groupNames()
  local keep = {}
  for _, name in ipairs(q.names) do
    if have[short(name)] then q.skip.inGroup = (q.skip.inGroup or 0) + 1 else keep[#keep + 1] = name end
  end
  q.names = keep
end

local function toRaid(q)
  q.phase, q.at = "send", now()
  applyPendingRaidLoot()
  prune(q)
  q.cap = q.done + math.max(0, RAID_MAX - groupSize())
  q.needRaid = false
  ns.print(summary("inviting " .. #q.names, q.skip, nil, "the party is a raid now; "))
end

-- One tick: sends at most one invite. ev: run by GROUP_ROSTER_UPDATE or the end of combat, which only move the run along
-- (convert, raid formed, pause, stop) and never send, so invites stay INVITE_GAP apart.
step = function(ev)
  local q = queue
  if not q then return end
  if q.phase ~= "send" and now() - (q.at or 0) > INVITE_WAIT then
    if q.phase == "join" then
      stop(("Invite all: nobody joined in time, so %d weren't invited. Click Invite all again."):format(#q.names))
    else
      stop(("Invite all: the party didn't become a raid in time, so %d weren't invited. Click Invite all again."):format(#q.names))
    end
    return
  end
  if inCombat() then
    if not q.paused then q.paused = true ns.print("Invite all: paused for combat. The rest go out after the fight.") end
    schedule(q, INVITE_GAP, ev)
    return
  end
  if q.paused then q.paused = false ns.print("Invite all: the fight is over, carrying on.") end
  if inGroup() and not isLeader() and not (inRaid() and isAssist()) then
    finish(q, ("Stopped: only the group leader or a raid assistant can invite. %d weren't invited."):format(#q.names))
    return
  end
  if q.phase == "raid" then
    if inRaid() then toRaid(q) end
    schedule(q, INVITE_GAP, ev)
    return
  end
  if not q.names[1] then finish(q) return end
  if q.needRaid and not inRaid() then
    if members() >= 2 then -- someone joined: the party becomes a raid before the rest go out
      if convert() then q.phase, q.at = "raid", now() schedule(q, INVITE_GAP, ev) refresh()
      else finish(q, ("%d not invited: a party holds 5."):format(#q.names)) end
      return
    end
    if q.phase == "join" or q.done >= q.soloCap then
      if q.phase ~= "join" then
        q.phase, q.at = "join", now()
        ns.print(("Invite all: inviting %d now, %d more once someone joins and the party becomes a raid. Those %d are sent; waiting for someone to accept.")
          :format(q.done, #q.names, q.done))
        refresh()
      end
      schedule(q, INVITE_GAP, ev)
      return
    end
  elseif q.needRaid and inRaid() then
    toRaid(q)
  end
  if ev then schedule(q, INVITE_GAP, true) refresh() return end
  -- the next name not in the group yet
  local have = groupNames()
  while q.names[1] and have[short(q.names[1])] do
    table.remove(q.names, 1)
    q.skip.inGroup = (q.skip.inGroup or 0) + 1
  end
  if not q.names[1] then finish(q) return end
  if q.done >= q.cap then
    q.skip.full = (q.skip.full or 0) + #q.names
    finish(q)
    return
  end
  local name = table.remove(q.names, 1)
  if not sendOne(q, name) then return end
  if q.names[1] == nil and not q.needRaid then finish(q) return end
  schedule(q, INVITE_GAP, ev)
  refresh()
end

-- Click: invites everyone UI.invitePlan lists, one at a time (INVITE_GAP apart; the first goes out at once). A party holds
-- 5. When more are coming and the player isn't in a raid yet: a party of two or more becomes a raid now and the invites
-- go out once the client reports the raid (GROUP_ROSTER_UPDATE); a solo player invites 4 first (a raid needs a group),
-- then the party becomes a raid when someone joins and the rest follow. Nothing starts in combat; combat pauses a run.
-- A click while a run for this raid is going stops it; a click on another raid's roster replaces it.
function UI.inviteAll(group)
  if not UI.canInviteAll() then return false end
  if queue then
    local q = queue
    if q.group == group then
      finish(q, (#q.names > 0) and (#q.names .. " not invited.") or nil, "stopped; ")
      return true
    end
    stop(("Invite all: stopped the invites for %s (%d not invited)."):format(q.label or "another raid", #q.names))
  end
  if inCombat() then ns.print("Invite all can't run in combat. Try again after the fight.") return false end
  local names, skip, guids = plan(group)
  if not names then ns.print("Invite all: this raid has no roster in the site data yet.") return false end
  if #names == 0 then ns.print(summary(0, skip)) return true end
  if type(inviteFn()) ~= "function" then
    ns.print("Invite all: this client has no invite call (C_PartyInfo.InviteUnit or InviteUnit), so nobody was invited.")
    return false
  end
  askGuildRoster()
  local r = raidOf(group) or {}
  local q = { group = group, label = r.instance or r.name, names = names, total = #names, sent = 0, done = 0,
    skip = skip, phase = "send", soloCap = PARTY_MAX - 1, cap = RAID_MAX, needRaid = false, at = now(),
    guids = guids, sentSet = {} }
  local size = groupSize()
  if inRaid() then
    q.cap = math.max(0, RAID_MAX - size)
    q.intro = ("Invite all: inviting %d, one at a time."):format(math.min(#names, q.cap))
  elseif #names <= PARTY_MAX - size then
    q.cap = PARTY_MAX - size
    q.intro = ("Invite all: inviting %d, one at a time."):format(#names)
  elseif size >= 2 then
    if not convert() then
      q.cap = math.max(0, PARTY_MAX - size)
      q.extra = (#names - q.cap) .. " not invited: a party holds 5."
      q.names = {}
      for i = 1, math.min(q.cap, #names) do q.names[i] = names[i] end
      q.intro = ("Invite all: inviting %d, one at a time."):format(#q.names)
    else
      q.phase, q.needRaid = "raid", true
      queue = q
      ns.print(("Invite all: making the party a raid, then inviting %d."):format(#names))
      schedule(q, INVITE_GAP)
      refresh()
      return true
    end
  else
    q.needRaid = true
    q.intro = ("Invite all: inviting %d now, %d more once someone joins and the party becomes a raid."):format(q.soloCap, #names - q.soloCap)
  end
  queue = q
  step()
  return true
end

-- The waiting part of a run (a solo player's first invites are out, or the party is becoming a raid): the names still to
-- invite, when the wait began, whether the party is converting, the counts. nil while nothing waits.
function UI.invitePending()
  local q = queue
  if not q or q.phase == "send" then return nil end
  return { names = q.names, at = q.at, converting = q.phase == "raid", skip = q.skip }
end
-- The running Invite all for a raid (any raid when group is nil): { group, sent, done, total, phase, left, paused }.
function UI.inviteState(group)
  local q = queue
  if not q or (group ~= nil and q.group ~= group) then return nil end
  return { group = q.group, sent = q.sent, done = q.done, total = q.total, phase = q.phase, left = #q.names, paused = q.paused == true }
end

-- GROUP_ROSTER_UPDATE and the end of combat move a run along at once instead of at the next tick.
local function onGroupChange() if queue then step(true) end end

function page.badge()
  if not K.canSignUp() then return nil end
  local n = 0
  for _, u in ipairs(K.upcoming(3)) do if u.raid.mode ~= "static" and K.signupStatus(u.raid.group) == "none" then n = n + 1 end end
  if n > 0 then return "amb", n end
end
function page.wheel(st, d)
  if st.view ~= "roster" and st.tab == "versions" then return false end
  st.scroll = math.max(0, (st.scroll or 0) - d)
end

-- ---------------------------------------------------------------- c1: cards and table
local COUNT_TIP = { TANK = "Tanks", HEALER = "Healers", MELEE = "Melee DPS", RANGED = "Ranged DPS", DPS = "DPS" }
local function roleCounts(c, key, xr, y, raid)
  local x = xr
  local cells = K.raidCounts(raid)
  for i = #cells, 1, -1 do
    local role, n = cells[i][1], cells[i][2]
    local fs = c:text(key .. role, tostring(n), x, y, { size = 12, narrow = true, color = "ink3", right = true })
    x = x - math.ceil(fs:GetStringWidth()) - 3
    c:roleIcon(key .. role .. "I", x - 13, y, 13, role)
    local tip = COUNT_TIP[role]
    c:hit(key .. role .. "Tip", x - 13, y - 1, 13 + 3 + math.ceil(fs:GetStringWidth()), 16, nil, function(tt) tt:SetText(tip .. ": " .. n, 1, 1, 1) end, true)
    x = x - 13 - 5
  end
  return x
end

-- The card's subtitle stays on one line: the longest form that fits its width ("Raid 1 · 40 players · Open signups",
-- then shorter ones down to "40 · Static").
local function cardSub(c, key, r, x, y, w)
  local name, size, short = r.name or "", tostring(r.size or "?"), r.mode == "static" and "Static" or "Open"
  local forms = { ("%s · %s players · %s"):format(name, size, modeText(r)), ("%s · %s players · %s"):format(name, size, short),
    ("%s · %s · %s"):format(name, size, short), ("%s players · %s"):format(size, short), ("%s · %s"):format(size, short) }
  local fs
  for i, f in ipairs(forms) do
    fs = c:text(key, f, x, y, { size = 11.5, color = "ink3", w = w })
    fs:SetWidth(0)
    local fits = math.ceil(fs:GetStringWidth()) <= w
    fs:SetWidth(w)
    if fits then break end
  end
  return fs
end

local function card(c, key, x, y, w, u, h)
  local r = u.raid
  c:icon(key .. "Icon", x + 12, y + 10, 34, K.instanceIcon(r.instance))
  c:text(key .. "Name", r.instance or r.name or "?", x + 56, y + 10, { size = 14, color = "gold", w = w - 56 - 10 })
  local sub = cardSub(c, key .. "Sub", r, x + 56, y + 30, w - 56 - 12)
  local hy = math.max(34, 20 + math.ceil(sub:GetStringHeight()))
  local dy = y + 10 + hy + 9
  c:text(key .. "When", K.day(u.start) .. " · " .. K.range(u.start, u["end"]), x + 12, dy, { size = 12.5, color = "ink2" })
  local cy = dy + 21
  local total = r.counts and r.counts.total or 0
  local n = c:text(key .. "Count", tostring(total), x + 12, cy, { size = 12, color = "ink" })
  local countL = r.mode == "static" and "on roster" or "signed up"
  c:text(key .. "CountL", countL, x + 12 + math.ceil(n:GetStringWidth()) + 4, cy, { size = 12, color = "ink3" })
  roleCounts(c, key .. "Role", x + w - 12, cy, r)
  -- A seat with no role is flagged on its own line so it does not run into the role-count icons.
  local none = K.rolelessCount(r)
  if none > 0 then
    c:text(key .. "None", none .. " without a role", x + 12, cy + 16, { size = 12, color = "warn" })
    cy = cy + 16
  end
  local by = cy + 26
  if h then by = math.max(cy + 26, y + h - 32) end
  if h then
    c:box(key, x, y, w, h, "171211", "edge2")
    local status, d = K.signupStatus(r.group)
    local who = K.charName(d.guid)
    local static = K.isStatic(r)
    -- buttons first (right to left), so the status chip on the left knows how much room it has
    local _, rw = c:button(key .. "Roster", x + w - 12, by, "Roster", { sm = true, right = true, onClick = function() UI.openRoster(r.group) end })
    local room = w - 12 - rw - 6 - 12
    if status == "pending" or (status == "signed" and not static) then
      local _, ew = c:button(key .. "Edit", x + w - 12 - rw - 6, by, "Edit", { variant = "ghost", sm = true, right = true, onClick = function() UI.openSignup(r.group) end })
      room = room - ew - 6
    end
    -- A chip too wide for its room drops its detail (the spec, the character); the hover shows the whole line.
    local function chip(tone, full, short, o)
      local ch, cw = c:chip(key .. "St", x + 12, by, tone, full, o)
      local tip
      if cw > room and short and short ~= full then
        ch, cw = c:chip(key .. "St", x + 12, by, tone, short, o)
        tip = function(tt) tt:SetText(full, 1, 1, 1) end
      end
      c:hit(key .. "StTip", x + 12, by + (22 - ch.h) / 2, cw, ch.h, nil, tip)
      if not tip then c.w[key .. "StTip"]:Hide() end
    end
    if static and (status == "signed" or status == "none") then
      K.staticLabel(c, key .. "St", x + 12, by, status, { mid = 22, name = who, maxW = room })
    elseif status == "signed" then
      chip("ok", (who or "Signed up") .. (d.spec and (" · " .. d.spec) or ""), who or "Signed up", { check = true, mid = 22 })
    elseif status == "pending" then
      chip("warn", "Pending" .. (who and (" · " .. who) or ""), "Pending", { mid = 22 })
    elseif status == "bench" then
      chip("mute", "On Bench", nil, { mid = 22 })
    else
      c:button(key .. "Sign", x + 12, by, "Sign up", { variant = "pri", sm = true, disabled = not K.canSignUp(),
        onClick = function() UI.openSignup(r.group) end })
    end
  end
  return by + 22 + 10 - y
end

local function nights(r)
  local out = {}
  for _, n in ipairs(r.nights or {}) do out[#out + 1] = K.weekday(n.weekday) end
  if #out == 0 and r.oneOff then return "once" end
  return table.concat(out, ", ")
end

local TABLE_ROW_H = 32
local TABLE_ROW_H2 = 46
local TABLE_LINE_GAP = 3
local tableProbe1, tableProbe2

local function tableProbes()
  if not tableProbe1 then
    tableProbe1 = UIParent:CreateFontString(nil, "OVERLAY")
    tableProbe1:Hide()
    tableProbe2 = UIParent:CreateFontString(nil, "OVERLAY")
    tableProbe2:Hide()
  end
  tableProbe1:SetFontObject(K.font(13, false))
  tableProbe1:SetWidth(0)
  if tableProbe1.SetWordWrap then tableProbe1:SetWordWrap(false) end
  tableProbe2:SetFontObject(K.font(12, false))
  tableProbe2:SetWidth(0)
  if tableProbe2.SetWordWrap then tableProbe2:SetWordWrap(false) end
  return tableProbe1, tableProbe2
end

local function utf8SafeCut(str, cut)
  while cut > 0 do
    local b = str:byte(cut + 1)
    if b and b >= 128 and b < 192 then cut = cut - 1 else break end
  end
  return cut
end

local function fitText(fs, str, maxW)
  str = str or ""
  fs:SetText(str)
  if maxW <= 0 or math.ceil(fs:GetStringWidth()) <= maxW then
    return str, false
  end
  local ell = "..."
  fs:SetText(ell)
  if math.ceil(fs:GetStringWidth()) > maxW then
    fs:SetText("")
    return "", true
  end
  local lo, hi = 0, #str
  while lo < hi do
    local mid = math.floor((lo + hi + 1) / 2)
    local cut = utf8SafeCut(str, mid)
    local cand = str:sub(1, cut):gsub("%s+$", "") .. ell
    fs:SetText(cand)
    if math.ceil(fs:GetStringWidth()) <= maxW then
      lo = mid
    else
      hi = mid - 1
    end
  end
  local out = str:sub(1, utf8SafeCut(str, lo)):gsub("%s+$", "") .. ell
  fs:SetText(out)
  return out, true
end

local function measureRaidRow(r, raidW, p1, p2)
  local inst = r.instance or r.name or "?"
  local rname = r.name or ""
  p1:SetText(inst)
  local instW = math.ceil(p1:GetStringWidth())
  local h1 = math.max(13, math.ceil(p1:GetStringHeight()))
  local inlineSub = "· " .. rname
  p2:SetText(inlineSub)
  local subOneW = math.ceil(p2:GetStringWidth())
  local h2 = math.max(12, math.ceil(p2:GetStringHeight()))
  if instW + 5 + subOneW <= raidW then
    return {
      twoLine = false, rowH = TABLE_ROW_H,
      instText = inst, instW = instW, subText = inlineSub,
      truncated = false, fullInst = inst, fullName = rname,
    }
  end
  local instText, t1 = fitText(p1, inst, raidW)
  if rname == "" then
    return {
      twoLine = false, rowH = TABLE_ROW_H,
      instText = instText, instW = math.ceil(p1:GetStringWidth()), subText = nil,
      truncated = t1, fullInst = inst, fullName = rname,
    }
  end
  local subText, t2 = fitText(p2, rname, raidW)
  local rowH = math.max(TABLE_ROW_H2, h1 + TABLE_LINE_GAP + h2 + 12)
  return {
    twoLine = true, rowH = rowH, h1 = h1, h2 = h2,
    instText = instText, subText = subText,
    truncated = t1 or t2, fullInst = inst, fullName = rname,
  }
end

local function drawTable(c, st, y, bw, bh, list)
  local xs, ws = K.cols(bw, { "fr", 62, 50, 50, 126, 58 })
  c:hline("tTop", 0, y, bw)
  local hd = { "Raid", "Nights", "Mode", "Signed", "You" }
  for i, t in ipairs(hd) do c:text("tHd" .. i, t:upper(), xs[i], y + 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("tHdLine", 0, y + 27, bw)
  y = y + 28
  if #list == 0 then st.scroll = 0 return end
  local p1, p2 = tableProbes()
  local rows = {}
  for idx = 1, #list do rows[idx] = measureRaidRow(list[idx], ws[1], p1, p2) end
  local avail = bh - y
  local tailH, tailFit = 0, 0
  for idx = #list, 1, -1 do
    local stride = rows[idx].rowH + 1
    if tailFit == 0 or tailH + stride <= avail then
      tailH = tailH + stride
      tailFit = tailFit + 1
    else
      break
    end
  end
  local first = math.max(0, math.min(st.scroll or 0, math.max(0, #list - tailFit)))
  st.scroll = first
  local ry = y
  for i = 1, #list - first do
    local idx = first + i
    local r = list[idx]
    local row = rows[idx]
    local rowH = row.rowH
    if i > 1 and (ry - y) + rowH + 1 > avail then break end
    local key = "t" .. i
    if row.twoLine then
      local top = math.floor((rowH - (row.h1 + TABLE_LINE_GAP + row.h2)) / 2)
      c:text(key .. "Name", row.instText, xs[1], ry + top, { size = 13 })
      c:text(key .. "Sub", row.subText, xs[1], ry + top + row.h1 + TABLE_LINE_GAP, { size = 12, color = "ink3" })
    else
      c:text(key .. "Name", row.instText, xs[1], ry, { size = 13, mid = rowH })
      if row.subText then
        c:text(key .. "Sub", row.subText, xs[1] + row.instW + 5, ry + 1, { size = 12, color = "ink3", mid = rowH })
      end
    end
    if row.truncated then
      local tipInst, tipName = row.fullInst, row.fullName
      c:hit(key .. "Tip", xs[1], ry, ws[1], rowH, nil, function(tt)
        tt:SetText(tipInst, 1, 1, 1)
        if tipName ~= "" and tipName ~= tipInst then K.tipLine(tt, tipName, "ink2", true) end
      end, true)
    end
    local nightsStr = nights(r)
    local nightsText, truncNights = fitText(p2, nightsStr, ws[2])
    c:text(key .. "Nights", nightsText, xs[2], ry, { size = 12, color = "ink3", mid = rowH, w = ws[2] })
    if truncNights then
      c:hit(key .. "NightsTip", xs[2], ry, ws[2], rowH, nil, function(tt) tt:SetText(nightsStr, 1, 1, 1) end, true)
    end
    c:text(key .. "Mode", r.mode == "static" and "Static" or "Open", xs[3], ry, { size = 12, color = "ink3", mid = rowH })
    c:text(key .. "Signed", ("%d/%s"):format(r.counts and r.counts.total or 0, tostring(r.size or "?")), xs[4], ry, { size = 12, narrow = true, color = "ink3", mid = rowH })
    local status, d = K.signupStatus(r.group)
    if K.isStatic(r) and (status == "none" or status == "signed") then
      K.staticLabel(c, key .. "You", xs[5], ry, status, { mid = rowH, name = K.charName(d.guid), maxW = ws[5] })
    elseif status == "none" then
      K.raidStatusCell(c, key .. "You", xs[5], ry, r, { mid = rowH, primary = true })
      local b = c.w[key .. "YouBtn"]
      if b then b:ClearAllPoints() b:SetPoint("TOPLEFT", c.frame, "TOPLEFT", xs[5], -(ry + (rowH - b:GetHeight()) / 2)) end
    else
      local ch = K.raidStatusCell(c, key .. "You", xs[5] + ws[5], ry, r, { mid = rowH, short = true })
      -- left-align the chip in its column
      if ch and ch.x then
        c:chip(key .. "You", xs[5], ry, status == "signed" and "ok" or status == "pending" and "warn" or "mute",
          ch.label:GetText(), { check = status == "signed", mid = rowH, maxW = ws[5] })
      end
    end
    local g = r.group
    c:button(key .. "Roster", xs[6] + ws[6], ry, "Roster", { variant = "ghost", sm = true, right = true, mid = rowH, onClick = function() UI.openRoster(g) end })
    c:hline(key .. "Line", 0, ry + rowH, bw)
    ry = ry + rowH + 1
  end
end

local function drawList(c, st, bw, bh)
  local y = 0
  if not K.hasFeed() then
    if not K.feedAvailable() then
      c:banner("noData", 0, 0, bw, "info", "Site data needs a newer addon build.", "This build can't check the site's signature, so raids stay hidden.")
    else
      c:banner("noData", 0, 0, bw, "info", "No site data yet.", "Raids show up after your first sync: install the uploader, or log in while a guildmate with the uploader is online.")
    end
    return
  end
  local ok, why = K.canSignUp()
  if not ok then
    local me = K.me()
    local _, h = c:banner("linkBan", 0, 0, bw, "warn", why == "level" and "Signups are for level 60 characters." or ("Link " .. (me.name or "this character") .. " to sign up."),
      "You can still see every raid and roster.", why ~= "level" and { action = "Link this character", onAction = function() UI.showCharacters("link") end } or nil)
    y = h + 12
  end
  local raids = api("feed", "raids") or {}
  local last = api("feed", "lastUpdate")
  local up = K.upcoming(3)
  if st.tab ~= "mine" then
    y = c:sec("upSec", 0, y, bw, "Upcoming raids", last and ("from the site, " .. K.when(last)) or nil)
    local cw = math.floor((bw - 20) / 3)
    local h = 0
    for i, u in ipairs(up) do h = math.max(h, card(c, "card" .. i, (i - 1) * (cw + 10), y, cw, u, nil)) end
    for i, u in ipairs(up) do card(c, "card" .. i, (i - 1) * (cw + 10), y, cw, u, h) end
    if #up == 0 then c:text("upNone", "No raid nights coming up on the site.", 0, y, { size = 12, color = "ink3" }) h = 20 end
    y = y + h + 18
  end
  local list = {}
  for _, r in ipairs(raids) do
    if st.tab ~= "mine" or K.signupStatus(r.group) ~= "none" then list[#list + 1] = r end
  end
  y = c:sec("allSec", 0, y, bw, st.tab == "mine" and "My signups" or "All raids", #list .. " active")
  drawTable(c, st, y, bw, bh, list)
end

-- ---------------------------------------------------------------- c3: roster
-- Already in your party or raid: a green (ok) tint and a green bar at the left edge. Names keep their class colour.
-- Your own rows don't get these (they have the red frame below, and you are always in your own group).
local function inGroupMark(c, key, x, y, w, h)
  c:rect(key .. "Grp", x, y, w, h, "ok", .08, "BORDER", -3)
  c:rect(key .. "GrpBar", x, y, 3, h, "ok", 1, "BORDER", 1)
end
-- Your own row: a crisp 2 px red (redHi) frame on all four sides, drawn inside the row's box so it never covers the
-- next row, the group box's edge or the row line below. No background fill: the name keeps its class colour.
local SELF_EDGE = 2
local function selfFrame(c, key, x, y, w, h)
  local e = SELF_EDGE
  c:rect(key .. "SelfT", x, y, w, e, "redHi", 1, "BORDER", 3)
  c:rect(key .. "SelfB", x, y + h - e, w, e, "redHi", 1, "BORDER", 3)
  c:rect(key .. "SelfL", x, y, e, h, "redHi", 1, "BORDER", 3)
  c:rect(key .. "SelfR", x + w - e, y, e, h, "redHi", 1, "BORDER", 3)
end
-- One member in a group box or the pool. o.mine: one of your own characters, marked by the red frame.
local function memberRow(c, key, x, y, w, h, m, o)
  o = o or {}
  if o.mine then
    selfFrame(c, key, x + 1, y, w - 2, h)
  elseif o.inGroup then
    inGroupMark(c, key, x + 1, y, w - 2, h)
  end
  c:classIcon(key .. "I", x + 8, y, 14, m.class, { mid = h })
  c:text(key .. "N", m.name or "?", x + 28, y, { size = 12, color = K.classHex(m.class), mid = h, w = w - 28 - 30 })
  c:roleIcon(key .. "R", x + w - 8 - 13, y, 13, K.memberRoleIcon(m), { mid = h })
end

local function drawRoster(c, st, bw, bh)
  local r = raidOf(st.group)
  if not r then c:text("none", "This raid isn't in the site data any more.", 0, 0, { size = 13, color = "ink3" }) return end
  local members = api("feed", "roster", r.group) or {}
  local me = UnitGUID("player")
  local mine = {}
  for _, ch in ipairs(api("feed", "myChars") or {}) do mine[ch.guid] = true end
  mine[me] = true
  -- who is in the player's party or raid now (empty when solo); GROUP_ROSTER_UPDATE redraws
  local grp = UI.groupMembers()
  local function here(m) return UI.inMyGroup(m.name, grp) end
  local y = 0
  local static = r.mode == "static"
  local officer = api("feed", "isOfficer")
  if st.tab == "signups" then
    local xs, ws = K.cols(bw, { "fr", 150, 70, 110 })
    c:hline("sTop", 0, y, bw)
    local hd = { "Character", "Spec", "Role", "Group" }
    for i, t in ipairs(hd) do c:text("sHd" .. i, t:upper(), xs[i], y + 1, { size = 10.5, color = "ink3", mid = 26 }) end
    c:hline("sHdLine", 0, y + 27, bw)
    y = y + 28
    local list = {}
    for _, m in ipairs(members) do if m.signed then list[#list + 1] = m end end
    local fit = math.max(1, math.floor((bh - y) / 29))
    local first = math.min(st.scroll or 0, math.max(0, #list - fit))
    st.scroll = first
    for i = 1, math.min(fit, #list - first) do
      local m = list[first + i]
      local ry = y + (i - 1) * 29
      local own = mine[m.guid]
      if own then selfFrame(c, "s" .. i, 0, ry, bw, 28) elseif here(m) then inGroupMark(c, "s" .. i, 0, ry, bw, 28) end
      c:classIcon("s" .. i .. "I", xs[1], ry, 14, m.class, { mid = 28 })
      c:text("s" .. i .. "N", m.name or "?", xs[1] + 21, ry, { size = 12, color = K.classHex(m.class), mid = 28 })
      c:text("s" .. i .. "S", m.spec or "-", xs[2], ry, { size = 12, color = "ink2", mid = 28 })
      c:roleIcon("s" .. i .. "R", xs[3], ry, 13, K.memberRoleIcon(m), { mid = 28 })
      c:text("s" .. i .. "G", m.party and ("Group " .. m.party) or "not placed", xs[4], ry, { size = 12, color = "ink3", mid = 28 })
      c:hline("s" .. i .. "L", 0, ry + 28, bw)
    end
    return
  end
  -- groups board
  local poolW = 180
  local gw = bw - poolW - 14
  local colW = math.floor((gw - 24) / 4)
  local groups = math.max(1, math.ceil((tonumber(r.size) or 40) / 5))
  local byParty, pool = {}, {}
  for _, m in ipairs(members) do
    if m.party then byParty[m.party] = byParty[m.party] or {} table.insert(byParty[m.party], m) else pool[#pool + 1] = m end
  end
  for _, list in pairs(byParty) do table.sort(list, function(a, b) return (a.slot or 9) < (b.slot or 9) end) end
  local boxH = 22 + 5 * 22 + 2
  for g = 1, groups do
    local col, row = (g - 1) % 4, math.floor((g - 1) / 4)
    local gx, gy = col * (colW + 8), y + row * (boxH + 8)
    c:box("g" .. g, gx, gy, colW, boxH, "bg2", "line")
    c:text("g" .. g .. "H", "GROUP " .. g, gx + 8, gy + 5, { size = 11, color = "ink3" })
    c:hline("g" .. g .. "HL", gx, gy + 21, colW)
    for i, m in ipairs(byParty[g] or {}) do
      if i > 5 then break end
      memberRow(c, "g" .. g .. "m" .. i, gx, gy + 22 + (i - 1) * 22, colW, 22, m, { mine = mine[m.guid], inGroup = here(m) })
      if officer and api("feed", "officerNote", r.group, m.guid) then
        local note = api("feed", "officerNote", r.group, m.guid)
        c:icon("g" .. g .. "m" .. i .. "Nt", gx + colW - 8 - 13 - 18, gy + 22 + (i - 1) * 22 + 4, 14, K.TEX.note, { noBorder = true, coord = { 0, 1, 0, 1 } })
        c:hit("g" .. g .. "m" .. i .. "NtH", gx + colW - 8 - 13 - 18, gy + 22 + (i - 1) * 22 + 4, 14, 14, nil, function(tt) tt:SetText(m.name or "?", 1, 1, 1) tt:AddLine(note, K.col("ink2")) end)
      end
    end
  end
  local rows = math.ceil(groups / 4)
  local boardH = rows * boxH + (rows - 1) * 8
  -- pool
  local px = gw + 14
  local label = static and "BENCH" or "SIGNUPS"
  local fitPool = math.max(1, math.floor((boardH - 25 - (officer and 0 or 40)) / 24))
  local shown = math.min(#pool, fitPool)
  local NOTE = "Notes are for officers and aren't shown here."
  local noteH = officer and 0 or K.textHeight(NOTE, 11.5, false, poolW - 16)
  local poolH = math.max(boardH, 26 + shown * 24 + (officer and 8 or (8 + noteH + 12)))
  c:box("pool", px, y, poolW, poolH, "bg2", "line")
  c:text("poolH", label, px + 8, y + 7, { size = 11, color = "ink3" })
  c:text("poolN", #pool .. " not placed", px + poolW - 8, y + 7, { size = 11, color = "ink3", right = true })
  c:hline("poolHL", px, y + 25, poolW)
  for i = 1, shown do
    local m = pool[i]
    local ry = y + 26 + (i - 1) * 24
    memberRow(c, "p" .. i, px, ry, poolW, 24, m, { mine = mine[m.guid], inGroup = here(m) })
  end
  if not officer then
    c:text("poolNote", NOTE, px + 8, y + 26 + shown * 24 + 8, { size = 11.5, color = "ink3", w = poolW - 16, wrap = true })
  end
  -- counts line
  local ly = y + math.max(boardH, poolH) + 10
  local x = 0
  local words = { TANK = { "tank", "tanks" }, HEALER = { "healer", "healers" }, MELEE = { "melee", "melee" }, RANGED = { "ranged", "ranged" },
    DPS = { "dps", "dps" } }
  for _, cell in ipairs(K.raidCounts(r)) do
    local role, n = cell[1], cell[2]
    c:roleIcon("cnt" .. role .. "I", x, ly, 13, role)
    local fs = c:text("cnt" .. role, n .. " " .. (n == 1 and words[role][1] or words[role][2]), x + 17, ly, { size = 12, color = "ink3" })
    x = x + 17 + math.ceil(fs:GetStringWidth()) + 14
  end
  -- the legend for the green marks, only while someone on this roster is in your group
  local n = 0
  for _, m in ipairs(members) do if here(m) then n = n + 1 end end
  if n > 0 then
    c:rect("cntGrpD", x, ly + 1, 3, 13, "ok", 1, "BORDER", 1)
    c:text("cntGrp", n .. " in your group (green)", x + 9, ly, { size = 12, color = "ok" })
  end
  local s = api("feed", "section", "rosters")
  if s and s.t then c:text("cntFrom", "Roster from the site, " .. K.when(s.t), bw, ly, { size = 12, color = "ink3", right = true }) end
end

-- ---------------------------------------------------------------- c2: the sign-up panel
local ERR = { group = "That raid isn't open for sign-ups.", char = "Pick one of your linked characters.", spec = "Pick a spec of this class.",
  role = "Pick a role: Tank, Healer or DPS.",
  dpsType = "Pick Melee or Ranged.",
  note = "The note is longer than 140 characters.", ["not-linked"] = "This character isn't linked yet." }

local function eligible()
  local list = api("signup", "eligible")
  if type(list) == "table" then return list end
  local me = K.me()
  return { { guid = me.guid, name = me.name, class = me.class, level = me.level, ok = K.isLinked(K.linkState(me.guid)) and (me.level or 0) >= 60, why = "not-linked" } }
end
local function lastSpecFor(guid)
  local me = api("feed", "get", "me")
  local best
  for _, s in ipairs((me and me.signups) or {}) do if s.guid == guid and (not best or (s.at or 0) > (best.at or 0)) then best = s end end
  return best and best.spec
end
local function defaultSpec(guid, class)
  local last = lastSpecFor(guid)
  if guid == UnitGUID("player") then
    local a = api(nil, "activeSpec", last)
    if a then return a end
  end
  if last then return last end
  local groups = api(nil, "specGroups", class) or {}
  return groups[1] and groups[1].specs[1] and groups[1].specs[1].label
end
local function roleOf(class, spec) return api(nil, "specRole", class, spec) end
-- The raid role a sign-up starts with: the spec's role, collapsed to Tank, Healer or DPS. The site starts with the
-- character's own default role first, then the spec's; the feed has no per-character default role yet. When it does
-- (a `role` on me.chars[]), read it here first: ns.raidRole(charDefault) or ns.raidRole(roleOf(class, spec)).
local function startRole(class, spec) return ns.raidRole(roleOf(class, spec)) end
local function startDpsType(class, spec) return ns.dpsType(class, spec) end
local function showDpsType(p) return p.role == "DPS" and ns.dpsTypeChoice(p.class) end

function UI.openSignup(group)
  local st = UI.state("raids")
  local status, d = K.signupStatus(group)
  local list = eligible()
  local p = { group = group, note = "" }
  if (status == "signed" or status == "pending") and d.guid then
    -- the sign-up's own role (the pending change's, else the feed's, an old MELEE or RANGED read as DPS); an entry from an
    -- older addon has none: the spec's role below
    p.guid, p.spec, p.edit, p.role = d.guid, d.spec, true, ns.raidRole(d.role)
    p.dpsType = ns.dpsTypeValue(d.dpsType) or (d.entry and d.entry.args and ns.dpsTypeValue(d.entry.args.dpsType))
    if d.entry and d.entry.args and d.entry.args.note then p.note = d.entry.args.note end
  else
    for _, e in ipairs(list) do if e.ok and e.guid == UnitGUID("player") then p.guid = e.guid end end
    if not p.guid then for _, e in ipairs(list) do if e.ok then p.guid = e.guid break end end end
  end
  for _, e in ipairs(list) do if e.guid == p.guid then p.class, p.name, p.level, p.main = e.class, e.name, e.level, e.main end end
  p.spec = p.spec or (p.guid and defaultSpec(p.guid, p.class))
  -- the role is for this raid only: kept on the panel, never remembered anywhere else. roleByHand: picked in this dialog,
  -- so a spec change keeps it.
  p.role = p.role or startRole(p.class, p.spec)
  p.roleByHand = false
  -- dpsType is only for DPS; a feed or pending value wins when present, else the spec (Hunters always ranged).
  if p.role == "DPS" then p.dpsType = p.dpsType or startDpsType(p.class, p.spec) else p.dpsType = nil end
  p.dpsTypeByHand = false
  st.panel = p
  UI.show("raids")
end
function UI.openRoster(group)
  local st = UI.state("raids")
  st.view, st.group, st.tab, st.scroll, st.panel = "roster", group, "roster", 0, nil
  UI.show("raids")
end

local function drawPanel(o, st, ow, oh)
  local p = st.panel
  local r = raidOf(p.group) or { group = p.group }
  o:rect("veil", 0, 0, ow, oh, "veil", .66, "BACKGROUND", -8)
  local x0, w = 150, 430
  -- Height of the panel (independent of y0). The Melee/Ranged row must still fit in the
  -- overlay above the window footer at the fixed 940x640 size.
  local extra = showDpsType(p) and 76 or 0
  local hEst = 375 + extra + (p.err and 24 or 0) + 8
  local y0 = math.max(6, math.floor((oh - hEst) / 2))
  if y0 + hEst > oh - 8 then y0 = 6 end
  local key = "pn"
  local function close() st.panel = nil UI.redraw() end
  -- Esc closes the dialog first (Window.lua UI.dialog); the window's close X stays for the window.
  UI.dialog(function() st.panel = nil UI.redraw() end)
  -- title, close X
  o:icon(key .. "Icon", x0 + 18, y0 + 14, 28, K.instanceIcon(r.instance))
  o:text(key .. "Title", (p.edit and "Edit signup: " or "Sign up: ") .. (r.instance or r.name or "?"), x0 + 56, y0 + 13, { size = 16, color = "gold", w = w - 56 - 18 - 28 })
  o:button("pnClose", x0 + w - 8, y0 + 8, "x", { variant = "ghost", w = 24, h = 24, right = true, close = true, onClick = close })
  local s, e = api("feed", "nextOccurrence", r)
  local sub = { r.name or "" }
  if s then sub[#sub + 1] = K.day(s) sub[#sub + 1] = K.range(s, e) end
  sub[#sub + 1] = modeText(r)
  o:text(key .. "Sub", table.concat(sub, " · "), x0 + 56, y0 + 35, { size = 11.5, color = "ink3", w = w - 56 - 18 - 28 })
  o:hline(key .. "TL", x0, y0 + 62, w)
  local y = y0 + 63 + 8
  local ix, iw = x0 + 18, w - 36
  -- character
  o:text(key .. "CharL", "Character", ix, y, { size = 12, color = "ink2" })
  local list = eligible()
  local extra = p.level and ("Level " .. p.level .. (p.main and " · main" or "")) or ""
  o:dropdown("charDD", ix, y + 21, iw, 28, { class = p.class, text = p.name or "Pick a character", color = K.classHex(p.class), extra = extra,
    onClick = function(self)
      local items = {}
      for _, e2 in ipairs(list) do
        items[#items + 1] = { text = e2.name or "?", value = e2.guid, on = e2.guid == p.guid, disabled = not e2.ok,
          right = e2.ok and ("Level " .. (e2.level or "?") .. (e2.main and " · main" or "")) or (e2.why == "level" and "level 60 only" or "not linked on the site"), e = e2 }
      end
      K.openMenu(self, items, function(_, it)
        p.guid, p.class, p.name, p.level, p.main = it.e.guid, it.e.class, it.e.name, it.e.level, it.e.main
        p.spec = defaultSpec(p.guid, p.class)
        p.role, p.roleByHand = startRole(p.class, p.spec), false
        p.dpsType = p.role == "DPS" and startDpsType(p.class, p.spec) or nil
        p.dpsTypeByHand = false
        UI.redraw()
      end)
    end })
  y = y + 21 + 28 + 8
  -- spec
  local active, pts
  if p.guid == UnitGUID("player") then active, pts = api(nil, "activeSpec", lastSpecFor(p.guid)) end
  o:text(key .. "SpecL", "Spec", ix, y, { size = 12, color = "ink2" })
  if active then o:text(key .. "SpecR", "your active talents: " .. active .. (pts and (" " .. pts) or ""), ix + iw, y, { size = 11.5, color = "ink3", right = true }) end
  local role = roleOf(p.class, p.spec)
  o:dropdown("specDD", ix, y + 21, iw, 28, { role = role, text = p.spec or "Pick a spec", extra = role and (ns.ROLE_LABEL and ns.ROLE_LABEL[role]) or "", focus = true,
    onClick = function(self)
      -- The class's specs, one list (the spec's own role shows beside the choice). The raid role for this raid is the
      -- Role row below; it starts as the spec's role and follows a spec change until picked by hand.
      local items = {}
      for _, sp in ipairs(api(nil, "specsFor", p.class) or {}) do
        items[#items + 1] = { text = sp.label, value = sp.label, on = sp.label == p.spec, right = sp.label == active and "active talents" or nil }
      end
      K.openMenu(self, items, function(v)
        p.spec = v
        if not p.roleByHand then p.role = startRole(p.class, v) end
        if p.role == "DPS" then
          if not p.dpsTypeByHand then p.dpsType = startDpsType(p.class, v) end
        else
          p.dpsType, p.dpsTypeByHand = nil, false
        end
        UI.redraw()
      end)
    end })
  y = y + 21 + 28 + 8
  -- role: Tank, Healer, DPS as one segmented control (the chosen one crimson, the others bright default buttons)
  o:text(key .. "RoleL", "Role", ix, y, { size = 12, color = "ink2" })
  local roles = ns.RAID_ROLES
  local segW = math.floor(iw / #roles)
  for i, rr in ipairs(roles) do
    local on = p.role == rr
    -- joined: each segment overlaps the one before by its 1 px edge; the last one takes the rounding rest
    local bx = ix + (i - 1) * (segW - 1)
    local bwi = (i == #roles) and (ix + iw - bx) or segW
    local b = o:button("role" .. rr, bx, y + 24, ns.RAID_ROLE_LABEL[rr], { variant = on and "pri" or "default", role = rr, w = bwi, h = 28,
      onClick = function()
        p.role, p.roleByHand = rr, true
        if rr == "DPS" then
          if not p.dpsTypeByHand then p.dpsType = startDpsType(p.class, p.spec) end
        else
          p.dpsType, p.dpsTypeByHand = nil, false
        end
        UI.redraw()
      end })
    b:SetFrameLevel(o.frame:GetFrameLevel() + (on and 3 or 2))
  end
  y = y + 24 + 28 + 4
  o:text(key .. "RoleH", "Starts as your spec's role. Change it for this raid only.", ix, y, { size = 11.5, color = "ink3", w = iw })
  y = y + 16 + 6
  -- Melee/Ranged: only when DPS is picked and only for Druid and Shaman (owner, 2026-12-03). Other classes, Hunters
  -- included, derive it automatically and do not see this row.
  if showDpsType(p) then
    o:text(key .. "DtL", "Melee or ranged", ix, y, { size = 12, color = "ink2" })
    local types = ns.DPS_TYPES
    local segW2 = math.floor(iw / #types)
    for i, dt in ipairs(types) do
      local on = p.dpsType == dt
      local bx = ix + (i - 1) * (segW2 - 1)
      local bwi = (i == #types) and (ix + iw - bx) or segW2
      local icon = dt == "melee" and "MELEE" or "RANGED"
      local b = o:button("dps" .. dt, bx, y + 24, ns.DPS_TYPE_LABEL[dt], { variant = on and "pri" or "default", role = icon, w = bwi, h = 28,
        onClick = function() p.dpsType, p.dpsTypeByHand = dt, true UI.redraw() end })
      b:SetFrameLevel(o.frame:GetFrameLevel() + (on and 3 or 2))
    end
    y = y + 24 + 28 + 4
    o:text(key .. "DtH", "Starts as your spec. Change it for this raid only.", ix, y, { size = 11.5, color = "ink3", w = iw })
    y = y + 16 + 6
  end
  -- note
  o:text(key .. "NoteL", "Note " .. K.paint("ink3", "· optional, officers only"), ix, y, { size = 12, color = "ink2" })
  local count = o:text(key .. "NoteN", "0/140", ix + iw, y, { size = 11.5, color = "ink3", right = true })
  local eb, fresh = o:edit("note", ix, y + 21, iw, 30, { maxLetters = 140, placeholder = "",
    onChange = function(text, user) if user then p.note = text end count:SetText(((select(2, text:gsub("[^\128-\191]", "")))) .. "/140") end })
  if eb:GetText() ~= (p.note or "") then eb:SetText(p.note or "") end
  count:SetText(((select(2, (p.note or ""):gsub("[^\128-\191]", "")))) .. "/140")
  y = y + 21 + 30 + 4
  local help = o:text(key .. "Help", "Sends on your next sync: the uploader on this PC, or a guildmate's relay.", ix, y, { size = 11.5, color = "ink3", w = iw, wrap = true, spacing = 2 })
  y = y + math.max(16, help:GetHeight() + 2)
  if p.err then
    local err = o:text(key .. "Err", p.err, ix, y + 4, { size = 11.5, color = "bad", w = iw, wrap = true, spacing = 2 })
    y = y + math.max(20, err:GetHeight() + 6)
  end
  y = y + 8
  o:hline(key .. "FL", x0, y, w)
  local fy = y + 8
  local needType = showDpsType(p)
  local _, bw1 = o:button("pnSubmit", ix, fy, p.edit and "Save" or "Sign up", { variant = "pri", disabled = not (p.guid and p.spec and p.role and (not needType or p.dpsType)),
    onClick = function()
      local ok, err = api("signup", "set", p.guid, p.group, p.spec, p.note, p.role, p.role == "DPS" and p.dpsType or nil)
      if ok then st.panel = nil else p.err = ERR[err or ""] or ("The sign-up wasn't saved (" .. tostring(err) .. ").") end
      UI.redraw()
    end })
  o:button("pnCancel", ix + bw1 + 8, fy, "Cancel", { onClick = close })
  if p.edit then
    o:button("pnWithdraw", ix + iw, fy, "Withdraw", { variant = "danger", sm = true, right = true, mid = 26,
      onClick = function()
        local ok, err = api("signup", "withdraw", p.guid, p.group)
        if ok then st.panel = nil else p.err = ERR[err or ""] or ("The withdrawal wasn't saved (" .. tostring(err) .. ").") end
        UI.redraw()
      end })
  else
    o:text(key .. "One", "One character per raid", ix + iw, fy, { size = 11.5, color = "ink3", right = true, mid = 26 })
  end
  local h = fy + 26 + 8 - y0
  o:box(key .. "Box", x0, y0, w, h, "bg", "edge", { sub = -6 })
  -- swallow clicks on the veil
  o:hit("veilHit", 0, 0, ow, oh, function() end, nil, true)
  o.w.veilHit:SetFrameLevel(o.frame:GetFrameLevel())
end

-- ---------------------------------------------------------------- addon version audit tab (mockup 01)
local AUD_STATUS_LABEL = { none = "No response", old = "Out of date", ok = "Up to date", pending = "Checking...", unavailable = "Not checked" }
local AUD_VER_COLOR = { none = "bad", old = "warn", ok = "ink2", pending = "ink3", unavailable = "ink3" }
local AUD_ST_COLOR = { none = "bad", old = "warn", ok = "ink3", pending = "ink3", unavailable = "ink3" }
local EM_DASH = "\226\128\148"

local function drawVersions(c, st, bw, bh)
  local audit = ns.versionAudit
  if audit and audit.scope() ~= "solo" and not audit.hasChecked() then
    audit.startCheck()
  end
  local snap = (audit and audit.snapshot()) or {
    scope = "solo", newest = tostring(ns.version or "0.0.0"), checking = false, checkedAt = nil,
    rows = {}, counts = { total = 0, none = 0, old = 0, ok = 0, pending = 0 },
  }
  local inGrp = snap.scope ~= "solo"
  local SUM_H = 24
  -- Summary line: left "Newest version seen in the guild <ver>", right counts + Check again button
  local lbl = c:text("vaNewL", "Newest version seen in the guild", 2, 0, { size = 12.5, color = "ink3", mid = SUM_H })
  c:text("vaNewV", snap.newest, 2 + math.ceil(lbl:GetStringWidth()) + 5, 0, { size = 14, narrow = true, color = "gold", mid = SUM_H })

  local rx = bw
  local _, btnW = c:button("vaCheck", rx, 0, "Check again", {
    variant = "default", sm = true, right = true, mid = SUM_H,
    icon = K.TEX.refresh, iconSize = 12, iconGap = 6,
    disabled = not inGrp,
    onClick = function()
      if audit then audit.startCheck({ force = true }) end
      UI.redraw()
    end,
    tip = not inGrp and function(tt)
      tt:SetText("Check again", 1, 1, 1)
      K.tipLine(tt, "Join a raid or party to check addon versions.", "ink2", true)
    end or nil,
  })
  rx = rx - btnW - 18

  if inGrp then
    local function drawCount(key, n, word, numCol, wordCol)
      local wfs = c:text(key .. "W", word, rx, 0, { size = 12.5, narrow = true, color = wordCol, right = true, mid = SUM_H })
      rx = rx - math.ceil(wfs:GetStringWidth()) - 5
      local nfs = c:text(key .. "N", tostring(n), rx, 0, { size = 14, narrow = true, color = numCol, right = true, mid = SUM_H })
      rx = rx - math.ceil(nfs:GetStringWidth()) - 18
    end
    local cnt = snap.counts
    drawCount("vaCntOk", cnt.ok, "up to date", "ink2", "ink3")
    drawCount("vaCntOld", cnt.old, "out of date", "warn", "warn")
    if snap.checking and cnt.pending > 0 then
      drawCount("vaCntNone", cnt.pending, "checking", "ink2", "ink3")
    elseif snap.sendError then
      drawCount("vaCntNone", cnt.unavailable or 0, "not checked", "ink2", "ink3")
    else
      drawCount("vaCntNone", cnt.none, "no response", "bad", "bad")
    end
  end

  local y = SUM_H + 12
  if not inGrp then
    local ownVer = tostring(ns.version or "0.0.0")
    local ownStatus = audit and audit.classify(ownVer, snap.newest, false) or "ok"
    local detail = ("Join a raid or party to check who is running an out-of-date addon. Your addon version is %s."):format(ownVer)
    if ownStatus == "old" then
      detail = detail .. (" A newer version (%s) has been seen in the guild."):format(snap.newest)
    end
    local _, banH = c:banner("vaSolo", 0, y, bw, "info", "You aren't in a raid or party.", detail)
    y = y + banH + 12
    local cmdStr = (ns.cmd or ("/" .. ADDON:lower())) .. " audit"
    local cf = c:text("vaCmd", cmdStr, bw, y, { size = 12, narrow = true, color = "ink2", right = true })
    c:text("vaChk", "Same list:", bw - math.ceil(cf:GetStringWidth()) - 4, y, { size = 12, narrow = true, color = "ink3", right = true })
    return
  end

  if snap.sendError then
    local _, banH = c:banner("vaErr", 0, y, bw, "warn", "Could not check addon versions", snap.sendError.message)
    y = y + banH + 10
  elseif snap.sendNotice then
    local _, banH = c:banner("vaNotice", 0, y, bw, "warn", "Using guild fallback", snap.sendNotice.message)
    y = y + banH + 10
  end

  -- Two side-by-side columns, split with first half in left column.
  local COL_GAP, HD_H, ROW_H = 28, 24, 27
  local colW = math.floor((bw - COL_GAP) / 2)
  local xs, ws = K.cols(colW, { "fr", 60, 98 }, 10, 8)
  local rows = snap.rows
  local half = math.ceil(#rows / 2)
  local cols = {
    { x = 0, start = 1, stop = half },
    { x = colW + COL_GAP, start = half + 1, stop = #rows },
  }
  for ci, col in ipairs(cols) do
    local cx = col.x
    local pfx = "vc" .. ci
    c:hline(pfx .. "Top", cx, y, colW)
    c:text(pfx .. "Hd1", "CHARACTER", cx + xs[1], y + 1, { size = 10.5, color = "ink3", mid = HD_H })
    c:text(pfx .. "Hd2", "VERSION", cx + xs[2], y + 1, { size = 10.5, color = "ink3", mid = HD_H })
    c:text(pfx .. "Hd3", "STATUS", cx + xs[3], y + 1, { size = 10.5, color = "ink3", mid = HD_H })
    c:hline(pfx .. "HdL", cx, y + HD_H, colW)
    local rowIndex = 0
    for ri = col.start, col.stop do
      rowIndex = rowIndex + 1
      local r = rows[ri]
      local ry = y + HD_H + 1 + (rowIndex - 1) * (ROW_H + 1)
      local rk = pfx .. "r" .. rowIndex
      if r.status == "none" then
        c:rect(rk .. "Bg", cx, ry, colW, ROW_H, "bad", 0.07, "BACKGROUND", -4)
      elseif r.status == "old" then
        c:rect(rk .. "Bg", cx, ry, colW, ROW_H, "warn", 0.07, "BACKGROUND", -4)
      end
      c:classIcon(rk .. "I", cx + xs[1], ry, 16, r.class, { mid = ROW_H })
      local nameX = cx + xs[1] + 23
      local maxNameW = ws[1] - 23 - (r.isMe and 40 or 0)
      local nfs = c:text(rk .. "N", r.name or "?", nameX, ry, { size = 13, color = K.classHex(r.class), mid = ROW_H })
      local nw = math.ceil(nfs:GetStringWidth())
      if maxNameW > 0 and nw > maxNameW then
        nfs:SetWidth(maxNameW)
        nw = maxNameW
      end
      if r.isMe then
        c:chip(rk .. "You", nameX + nw + 7, ry, "gold", "YOU", { mid = ROW_H, h = 16, size = 10.5, narrow = true, pad = 5 })
      end
      c:text(rk .. "V", r.version or EM_DASH, cx + xs[2], ry, { size = 13, narrow = true, color = AUD_VER_COLOR[r.status] or "ink2", mid = ROW_H })
      local stLabel = AUD_STATUS_LABEL[r.status] or ""
      if r.stale then stLabel = stLabel .. "*" end
      c:text(rk .. "S", stLabel, cx + xs[3], ry, { size = 12.5, narrow = true, color = AUD_ST_COLOR[r.status] or "ink3", mid = ROW_H })
      if r.stale then
        local seenAt = r.seenAt
        c:hit(rk .. "StTip", cx + xs[2], ry, ws[2] + ws[3] + 8, ROW_H, nil, function(tt)
          tt:SetText(r.name or "?", 1, 1, 1)
          local whenStr = seenAt and K.time(seenAt) or "earlier"
          K.tipLine(tt, "Last known version from an earlier check (" .. whenStr .. ").", "ink2", true)
        end, true)
      end
      c:hline(rk .. "L", cx, ry + ROW_H, colW)
    end
  end

  -- Footer legend
  local fy = y + HD_H + 1 + half * (ROW_H + 1) + 12
  local fx = 0
  c:box("vaLegOldSw", fx, fy + 2, 22, 12, "warn", "warn", { bgAlpha = 0.18, borderAlpha = 0.40 })
  fx = fx + 29
  local l1 = c:text("vaLegOld", "Out of date: older than " .. snap.newest, fx, fy, { size = 12, narrow = true, color = "ink3" })
  fx = fx + math.ceil(l1:GetStringWidth()) + 22
  c:box("vaLegNoneSw", fx, fy + 2, 22, 12, "bad", "bad", { bgAlpha = 0.18, borderAlpha = 0.45 })
  fx = fx + 29
  local l2 = c:text("vaLegNone", "No response: addon didn't answer, or isn't installed", fx, fy, { size = 12, narrow = true, color = "ink3" })
  local leftEnd = fx + math.ceil(l2:GetStringWidth())

  local cmdStr = (ns.cmd or ("/" .. ADDON:lower())) .. " audit"
  local stalePrefix = (snap.counts.stale and snap.counts.stale > 0) and "* Earlier check · " or ""
  local chkPrefix
  if snap.checkedAt then
    chkPrefix = stalePrefix .. "Checked " .. K.time(snap.checkedAt) .. " · same list:"
  elseif snap.checking then
    chkPrefix = stalePrefix .. "Checking... · same list:"
  else
    chkPrefix = stalePrefix .. "Same list:"
  end
  local cf = c:text("vaCmd", cmdStr, bw, fy, { size = 12, narrow = true, color = "ink2", right = true })
  local cw = math.ceil(cf:GetStringWidth())
  local pf = c:text("vaChk", chkPrefix, bw - cw - 4, fy, { size = 12, narrow = true, color = "ink3", right = true })
  local rightStart = bw - cw - 4 - math.ceil(pf:GetStringWidth())
  if leftEnd + 10 > rightStart then
    local fy2 = fy + 20
    c:text("vaCmd", cmdStr, bw, fy2, { size = 12, narrow = true, color = "ink2", right = true })
    c:text("vaChk", chkPrefix, bw - cw - 4, fy2, { size = 12, narrow = true, color = "ink3", right = true })
  end
end

function page.render(c, st, bw, bh, o, ow, oh)
  listTab(st)
  if st.view == "roster" then drawRoster(c, st, bw, bh)
  elseif st.tab == "versions" then drawVersions(c, st, bw, bh)
  else drawList(c, st, bw, bh) end
  if st.panel then drawPanel(o, st, ow, oh) end
end

UI.register(page)

-- The Invite all button follows the group: redraw the roster when the group or its leader changes.
local function redrawRoster()
  if UI.shown and UI.shown() and UI.current == "raids" and UI.state("raids").view == "roster" then UI.redraw() end
end
if ns.on then
  ns.on("GROUP_ROSTER_UPDATE", function() applyPendingRaidLoot() onGroupChange() redrawRoster() end)
  ns.on("PARTY_LEADER_CHANGED", function() applyPendingRaidLoot() redrawRoster() end)
  ns.on("PARTY_LOOT_METHOD_CHANGED", applyPendingRaidLoot)
  ns.on("PLAYER_REGEN_ENABLED", onGroupChange)
  ns.on("CHAT_MSG_SYSTEM", onReply) -- returns at once outside a run and its few seconds after
  ns.on("GUILD_ROSTER_UPDATE", function() guild.dirty = true end)
end
