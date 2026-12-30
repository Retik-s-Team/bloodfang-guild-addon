-- Addon version audit (approved mockups 01 & 02): checks addon versions of players in the current raid (or party),
-- tracks the newest version seen in the guild (from own version, guild VER messages, and raid/party audit messages),
-- classifies each player as No response / Out of date / Up to date, and prints the chat report for `<cmd> audit`.
local ADDON, ns = ...
local audit = {}
ns.versionAudit = audit

audit.RESPONSE_WINDOW = 10      -- seconds to wait for raid/party + guild fallback replies
audit.QUERY_COOLDOWN = 10       -- minimum seconds between outgoing VAQ broadcasts
audit.GUILD_QUERY_COOLDOWN = 15 -- minimum seconds between outgoing guild VREQ fallback broadcasts
audit.REPLY_COOLDOWN = 5        -- minimum seconds between outgoing VAR replies to VAQ
audit.ANNOUNCE_COOLDOWN = 15    -- minimum seconds between automatic VAR announcements on group join
audit.RETRY_DELAY = 0.5         -- seconds to wait after combat/encounter ends before retrying a blocked raid query
audit.MSG = { query = "VAQ", reply = "VAR" }

local CLASS_HEX = {
  WARRIOR = "c69b6d", HUNTER = "aad372", MAGE = "3fc7eb", PRIEST = "ffffff",
  ROGUE = "fff468", SHAMAN = "0070dd", WARLOCK = "8788ee", DRUID = "ff7c0a", PALADIN = "f48cba",
}
local STATUS_RANK = { pending = 0, unavailable = 0, none = 0, old = 1, ok = 2 }
local MAX_PART = 9999
local MAX_PARTS = 4

audit.onChange = {}

local responses = {}       -- fullNameKey -> { version = str, at = clock, serverAt = serverTime, seq = int, sender = str, source = str }
local checking = false
local checkSeq = 0
local checkTimer = nil
local checkedAt = nil      -- GetServerTime() when last check completed
local lastQueryAt = -1e9
local lastGuildQueryAt = -1e9
local lastReplyAt = -1e9
local lastAnnounceAt = -1e9
local replyPending = false
local announcePending = false
local wasInGroup = false
local newestMem = nil      -- fallback if db() is not yet initialized
local pendingCallbacks = {}
local sendError = nil      -- { kind, code, name, message, retryPending } when all send channels failed
local sendNotice = nil     -- { kind, code, name, message, retryPending } when raid send failed but guild fallback succeeded
local retryPending = false
local retryTimer = nil
local retryEventsRegistered = false

local function db() return ns.db and ns.db() end
local function now() return GetServerTime and GetServerTime() or 0 end
local function clock() return GetTime and GetTime() or 0 end
local function changed()
  for _, fn in ipairs(audit.onChange) do pcall(fn) end
end
local function inRaid()
  if ns.group and ns.group.isInRaid then return ns.group.isInRaid() end
  return (IsInRaid and IsInRaid()) or false
end
local function inGroup()
  if ns.group and ns.group.isInGroup then return ns.group.isInGroup() end
  return inRaid() or (IsInGroup and IsInGroup()) or false
end
local function inCombat()
  if type(InCombatLockdown) ~= "function" then return false end
  local ok, v = pcall(InCombatLockdown)
  if not ok or (ns.unusable and ns.unusable(v)) then return false end
  return v == true
end
local function inGuild()
  if type(IsInGuild) ~= "function" then return false end
  local ok, v = pcall(IsInGuild)
  if not ok or (ns.unusable and ns.unusable(v)) then return false end
  return v == true
end

-- ---------- version parsing & numeric comparison ----------
-- Parses dot-separated numeric version components (e.g. "0.3.7", "0.3.10", "0.3.7-rfc-test").
-- Returns (partsArray, canonicalString) or nil for invalid/unusable inputs.
function audit.parseVersion(v)
  local s = ns.usableStr and ns.usableStr(v) or (type(v) == "string" and v ~= "" and v or nil)
  if not s then return nil end
  s = s:gsub("^%s+", ""):gsub("%s+$", "")
  if s == "" then return nil end
  local core, suffix = s:match("^([0-9%.]+)(%-.*)$")
  if core then
    if not suffix:match("^%-[%w%.%-]+$") then return nil end
  else
    core = s
  end
  if core:sub(1, 1) == "." or core:sub(-1) == "." or core:find("..", 1, true) then return nil end
  local parts = {}
  for seg in core:gmatch("[^%.]+") do
    if not seg:match("^%d+$") then return nil end
    local n = tonumber(seg)
    if not n or n < 0 or n > MAX_PART then return nil end
    parts[#parts + 1] = n
    if #parts > MAX_PARTS then return nil end
  end
  if #parts < 2 then return nil end
  return parts, table.concat(parts, ".")
end

-- Compares two version strings numerically per component. Returns -1, 0, 1, or nil if either is invalid.
function audit.compareVersions(a, b)
  local pa = audit.parseVersion(a)
  local pb = audit.parseVersion(b)
  if not pa or not pb then return nil end
  local len = math.max(#pa, #pb)
  for i = 1, len do
    local na, nb = pa[i] or 0, pb[i] or 0
    if na < nb then return -1 end
    if na > nb then return 1 end
  end
  return 0
end

local function store()
  local d = db()
  if not d then return nil end
  d.versionAudit = d.versionAudit or {}
  return d.versionAudit
end

-- Newest valid addon version seen in the guild (persisted in SavedVariables, always at least our own ns.version).
function audit.newestVersion()
  local st = store()
  local best = (st and st.newest) or newestMem
  if best and not audit.parseVersion(best) then best = nil end
  local _, ownCanon = audit.parseVersion(ns.version)
  if ownCanon then
    if not best or (audit.compareVersions(ownCanon, best) or 0) > 0 then
      best = ownCanon
      newestMem = best
      if st then st.newest = best end
    end
  end
  return best or tostring(ns.version or "0.0.0")
end

-- Records an observed addon version; updates newestVersion if numerically higher. Returns true when newest changed.
function audit.observeVersion(v)
  local _, canon = audit.parseVersion(v)
  if not canon then return false end
  local cur = audit.newestVersion()
  local cmp = audit.compareVersions(canon, cur)
  if cmp and cmp > 0 then
    newestMem = canon
    local st = store()
    if st then st.newest = canon end
    changed()
    return true
  end
  return false
end

-- Called by Comms.lua on GUILD VER messages: updates newest version seen in the guild,
-- and records the reply if the sender is in the current raid/party.
local recordReply
local isInCurrentGroup
function audit.onGuildVer(sender, v)
  local updated = audit.observeVersion(v)
  if inGroup() and isInCurrentGroup and isInCurrentGroup(sender) then
    recordReply(sender, v, "guild")
  end
  return updated
end

-- Called by Comms.lua on GUILD VAR messages: same guild fallback for raid/party members.
function audit.onGuildVar(sender, v)
  local updated = audit.observeVersion(v)
  if inGroup() and isInCurrentGroup and isInCurrentGroup(sender) then
    recordReply(sender, v, "guild")
  end
  return updated
end

-- ---------- scope, matching, classification, sorting ----------
function audit.scope()
  if inRaid() then return "raid" end
  if inGroup() then return "party" end
  return "solo"
end

function audit.isChecking() return checking end
function audit.lastCheckedAt() return checkedAt end
function audit.hasChecked() return checkedAt ~= nil or checking or sendError ~= nil end
function audit.isRetryPending() return retryPending end

-- Classifies a reported version (or nil) against the newest guild version.
-- While a check is in progress, nil is "pending"; when a send failed completely, nil is "unavailable" rather than "none".
function audit.classify(version, newest, isCheckingNow, blocked)
  if version == nil then
    if isCheckingNow then return "pending" end
    if blocked then return "unavailable" end
    return "none"
  end
  local cmp = audit.compareVersions(version, newest)
  if cmp ~= nil and cmp < 0 then return "old" end
  return "ok"
end

-- Resolves sender to the canonical fullNameKey of the matching member in the current raid/party, or nil if not in group.
local function resolveGroupKey(sender)
  if not inGroup() or not (ns.group and ns.group.members) then return nil end
  local fk = ns.fullNameKey and ns.fullNameKey(sender) or nil
  if not fk then return nil end
  local members = ns.group.members()
  for _, m in ipairs(members) do
    if not m.isMe and m.name then
      local mk = ns.fullNameKey and ns.fullNameKey(m.name) or nil
      if mk and mk == fk then return mk end
    end
  end
  -- WoW Forever surname fallback: match by first name only when unambiguous and at least one side has no surname.
  local nk = ns.nameKey and ns.nameKey(sender) or nil
  if not nk then return nil end
  local fkHasSpace = fk:find("%s") ~= nil
  local found, count = nil, 0
  for _, m in ipairs(members) do
    if not m.isMe and m.name then
      local mk = ns.fullNameKey and ns.fullNameKey(m.name) or nil
      local mkHasSpace = mk and mk:find("%s") ~= nil
      if not (fkHasSpace and mkHasSpace) then
        local mnk = ns.nameKey and ns.nameKey(m.name) or nil
        if mnk == nk then found, count = mk, count + 1 end
      end
    end
  end
  if count == 1 then return found end
  return nil
end

isInCurrentGroup = function(sender)
  return resolveGroupKey(sender) ~= nil
end

local function lookupResponse(member)
  if member.isMe then
    local _, ownCanon = audit.parseVersion(ns.version)
    return ownCanon or tostring(ns.version or "0.0.0"), nil
  end
  local fk = ns.fullNameKey and ns.fullNameKey(member.name) or nil
  if not fk then return nil, nil end
  local hit = responses[fk]
  if hit then return hit.version, hit end
  -- WoW Forever surname fallback: match by first name only when unambiguous and at least one side has no surname.
  local nk = ns.nameKey and ns.nameKey(member.name) or nil
  if not nk then return nil, nil end
  local fkHasSpace = fk:find("%s") ~= nil
  local found, count = nil, 0
  for key, rec in pairs(responses) do
    local keyHasSpace = key:find("%s") ~= nil
    if not (fkHasSpace and keyHasSpace) then
      local rnk = ns.nameKey and ns.nameKey(key) or key:match("^([^%s]+)")
      if rnk == nk then
        found, count = rec, count + 1
      end
    end
  end
  if count == 1 and found then return found.version, found end
  return nil, nil
end

-- Pure sort: No response (and pending/unavailable) first, then Out of date, then Up to date; alphabetical within each group.
function audit.sortRows(rows)
  table.sort(rows, function(a, b)
    local ra, rb = STATUS_RANK[a.status] or 9, STATUS_RANK[b.status] or 9
    if ra ~= rb then return ra < rb end
    local la, lb = (a.name or ""):lower(), (b.name or ""):lower()
    if la ~= lb then return la < lb end
    return (a.name or "") < (b.name or "")
  end)
  return rows
end

-- Returns the full current audit snapshot: { scope, newest, checking, checkedAt, rows, counts, sendError, sendNotice, retryPending }.
function audit.snapshot()
  local sc = audit.scope()
  local newest = audit.newestVersion()
  local members = (sc ~= "solo" and ns.group and ns.group.members) and ns.group.members() or {}
  local blocked = (sendError ~= nil)
  local rows = {}
  local counts = { total = 0, none = 0, old = 0, ok = 0, pending = 0, unavailable = 0, stale = 0 }
  for _, m in ipairs(members) do
    local ver, rec = lookupResponse(m)
    local st = audit.classify(ver, newest, checking, blocked)
    local stale = (not m.isMe) and (rec ~= nil) and (checkSeq > 0) and (rec.seq ~= checkSeq)
    rows[#rows + 1] = {
      name = m.name or "?",
      class = m.class,
      guid = m.guid,
      unit = m.unit,
      isMe = m.isMe == true,
      online = m.online ~= false,
      version = ver,
      status = st,
      stale = stale,
      seenAt = rec and rec.serverAt or nil,
      source = rec and rec.source or nil,
    }
    counts.total = counts.total + 1
    if counts[st] ~= nil then counts[st] = counts[st] + 1 end
    if stale then counts.stale = counts.stale + 1 end
  end
  audit.sortRows(rows)
  return {
    scope = sc,
    newest = newest,
    checking = checking,
    checkedAt = checkedAt,
    rows = rows,
    counts = counts,
    sendError = sendError,
    sendNotice = sendNotice,
    retryPending = retryPending,
  }
end

-- ---------- check lifecycle & raid/party + guild messaging ----------
local function cancelCheckTimer()
  if checkTimer and checkTimer.Cancel then pcall(checkTimer.Cancel, checkTimer) end
  checkTimer = nil
end

local function cancelRetryTimer()
  if retryTimer and retryTimer.Cancel then pcall(retryTimer.Cancel, retryTimer) end
  retryTimer = nil
end

local function allResponded(requireCurrentSeq)
  if not inGroup() or not (ns.group and ns.group.members) then return true end
  local members = ns.group.members()
  for _, m in ipairs(members) do
    if not m.isMe then
      local ver, rec = lookupResponse(m)
      if not ver then return false end
      if requireCurrentSeq and rec and rec.seq ~= checkSeq then return false end
    end
  end
  return true
end

local function flushCallbacks(snap)
  if #pendingCallbacks == 0 then return end
  local cbs = pendingCallbacks
  pendingCallbacks = {}
  for _, fn in ipairs(cbs) do pcall(fn, snap) end
end

local function finishCheck()
  cancelCheckTimer()
  checking = false
  checkedAt = now()
  local snap = audit.snapshot()
  changed()
  flushCallbacks(snap)
end

local function sendGroupMsg(msg)
  if ns.comms and ns.comms.group then return ns.comms.group(msg) end
  return false, "failed", nil, "unavailable"
end

local function sendGuildVreq()
  if not inGuild() then return false, "not_in_guild", 10, "NotInGuild" end
  if ns.comms and ns.comms.sendVreq then return ns.comms.sendVreq() end
  if ns.comms and ns.comms.guild then return ns.comms.guild("VREQ") end
  return false, "failed", nil, "unavailable"
end

local function codeTag(code, name)
  if type(code) == "number" and type(name) == "string" and name ~= "" then
    return (" (%s, code %d)"):format(name, code)
  elseif type(code) == "number" then
    return (" (code %d)"):format(code)
  elseif type(code) == "string" and code ~= "" then
    return (" (%s)"):format(code)
  end
  return ""
end

local function formatSendMessage(kind, code, name, fallbackUsed, willRetry)
  local tag = codeTag(code, name)
  if fallbackUsed then
    if kind == "throttled" then
      return "Raid addon messages throttled" .. tag .. "; checking via guild channel."
    elseif kind == "restricted" then
      return "Raid addon messages restricted" .. tag .. "; checking via guild channel." .. (willRetry and " Will retry raid check after combat." or "")
    end
    return "Raid addon message failed" .. tag .. "; checking via guild channel."
  end
  if kind == "throttled" then
    return "Could not check: addon messages throttled" .. tag .. ". Try again in a moment."
  elseif kind == "restricted" then
    return "Could not check: addon messages restricted" .. tag .. "." .. (willRetry and " Will retry after combat." or "")
  end
  return "Could not check: addon messages failed" .. tag .. "."
end

local function onRetryEvent()
  if not retryPending or not inGroup() or inCombat() then return end
  retryPending = false
  cancelRetryTimer()
  local function fireRetry()
    retryTimer = nil
    if not inGroup() or inCombat() then return end
    audit.startCheck({ force = true, isRetry = true })
  end
  if C_Timer and type(C_Timer.NewTimer) == "function" then
    retryTimer = C_Timer.NewTimer(audit.RETRY_DELAY, fireRetry)
  elseif C_Timer and type(C_Timer.After) == "function" then
    C_Timer.After(audit.RETRY_DELAY, fireRetry)
  else
    fireRetry()
  end
end

local function ensureRetryEvents()
  if retryEventsRegistered or not ns.on then return end
  retryEventsRegistered = true
  ns.on("PLAYER_REGEN_ENABLED", onRetryEvent)
  ns.on("ENCOUNTER_END", onRetryEvent)
end

local function scheduleReply()
  if replyPending or not inGroup() then return end
  local t = clock()
  if t - lastReplyAt < audit.REPLY_COOLDOWN then return end
  replyPending = true
  local delay = 0.15 + math.random() * 0.85
  local function fire()
    replyPending = false
    if not inGroup() then return end
    if clock() - lastReplyAt < audit.REPLY_COOLDOWN then return end
    lastReplyAt = clock()
    sendGroupMsg(audit.MSG.reply .. ":" .. tostring(ns.version or "0.0.0"))
  end
  if C_Timer and type(C_Timer.After) == "function" then
    C_Timer.After(delay, fire)
  else
    fire()
  end
end

local function scheduleJoinAnnounce()
  if announcePending or not inGroup() then return end
  local t = clock()
  if t - lastAnnounceAt < audit.ANNOUNCE_COOLDOWN then return end
  announcePending = true
  local delay = 1 + math.random() * 2
  local function fire()
    announcePending = false
    if not inGroup() then return end
    if clock() - lastAnnounceAt < audit.ANNOUNCE_COOLDOWN then return end
    lastAnnounceAt = clock()
    sendGroupMsg(audit.MSG.reply .. ":" .. tostring(ns.version or "0.0.0"))
  end
  if C_Timer and type(C_Timer.After) == "function" then
    C_Timer.After(delay, fire)
  else
    fire()
  end
end

recordReply = function(sender, rawVersion, source)
  local safeSender = ns.usableStr and ns.usableStr(sender) or (type(sender) == "string" and sender ~= "" and sender or nil)
  if not safeSender then return false end
  local _, canon = audit.parseVersion(rawVersion)
  if not canon then return false end
  audit.observeVersion(canon)
  local fk = resolveGroupKey(safeSender) or (ns.fullNameKey and ns.fullNameKey(safeSender)) or nil
  if not fk then return false end
  responses[fk] = {
    version = canon,
    at = clock(),
    serverAt = now(),
    seq = checkSeq,
    sender = safeSender,
    source = source or "group",
  }
  if checking and allResponded(true) then
    finishCheck()
  else
    changed()
  end
  return true
end

-- Starts an audit check over the raid/party addon channel with a guild VREQ fallback.
-- Keeps last-known versions from earlier checks until leaving the group.
-- opts: { force = bool, isRetry = bool, onComplete = function(snap) }
-- Returns true if an async check is running, false if completed immediately (e.g. solo, blocked, or all responded).
function audit.startCheck(opts)
  opts = opts or {}
  if not inGroup() then
    cancelCheckTimer()
    cancelRetryTimer()
    checking = false
    retryPending = false
    if opts.onComplete then pcall(opts.onComplete, audit.snapshot()) end
    return false
  end
  if opts.onComplete then
    pendingCallbacks[#pendingCallbacks + 1] = opts.onComplete
  end
  if checking and not opts.isRetry then
    return true
  end
  local t = clock()
  local canQuery = opts.isRetry or ((t - lastQueryAt) >= audit.QUERY_COOLDOWN)
  if not canQuery then
    -- Respect rate limiting: reuse current results instead of sending another query or starting an empty wait.
    local snap = audit.snapshot()
    flushCallbacks(snap)
    return false
  end
  -- Start a new check generation unless this is a post-combat retry of an already-running check.
  if not (opts.isRetry and checking) then
    checkSeq = checkSeq + 1
  end
  sendError = nil
  sendNotice = nil

  local groupOk, groupKind, groupCode, groupName = true, "ok", 0, "Success"
  local guildOk = false
  if canQuery then
    lastQueryAt = t
    groupOk, groupKind, groupCode, groupName = sendGroupMsg(audit.MSG.query .. ":" .. tostring(ns.version or "0.0.0"))
    -- Guild VREQ fallback: covers restricted raid channels and older clients that only answer GUILD VREQ/VER.
    local canGuildQuery = inGuild() and ((t - lastGuildQueryAt) >= audit.GUILD_QUERY_COOLDOWN
      or (not groupOk and (t - lastGuildQueryAt) >= audit.QUERY_COOLDOWN))
    if canGuildQuery then
      lastGuildQueryAt = t
      guildOk = sendGuildVreq()
    end
    local shouldRetry = (not groupOk) and (groupKind == "restricted" or inCombat())
    if shouldRetry then
      retryPending = true
      ensureRetryEvents()
    elseif groupOk then
      retryPending = false
      cancelRetryTimer()
    end
    if not groupOk and not guildOk then
      sendError = {
        kind = groupKind or "failed",
        code = groupCode,
        name = groupName,
        retryPending = retryPending,
        message = formatSendMessage(groupKind, groupCode, groupName, false, retryPending),
      }
      cancelCheckTimer()
      checking = false
      local snap = audit.snapshot()
      changed()
      flushCallbacks(snap)
      return false
    elseif not groupOk and guildOk then
      sendNotice = {
        kind = groupKind or "failed",
        code = groupCode,
        name = groupName,
        retryPending = retryPending,
        message = formatSendMessage(groupKind, groupCode, groupName, true, retryPending),
      }
    end
  end

  if allResponded(true) then
    finishCheck()
    return false
  end
  checking = true
  local seq = checkSeq
  cancelCheckTimer()
  local function onTimeout()
    if checkSeq ~= seq or not checking then return end
    finishCheck()
  end
  if C_Timer and type(C_Timer.NewTimer) == "function" then
    checkTimer = C_Timer.NewTimer(audit.RESPONSE_WINDOW, onTimeout)
  elseif C_Timer and type(C_Timer.After) == "function" then
    C_Timer.After(audit.RESPONSE_WINDOW, onTimeout)
  else
    onTimeout()
    return false
  end
  changed()
  return true
end

-- Resets transient group state (used on leaving a group and in tests).
function audit.resetGroup()
  cancelCheckTimer()
  cancelRetryTimer()
  responses = {}
  checking = false
  checkedAt = nil
  sendError = nil
  sendNotice = nil
  retryPending = false
  pendingCallbacks = {}
  replyPending = false
  announcePending = false
  changed()
end

-- Register RAID / PARTY addon message handlers via Comms.lua.
if ns.comms and ns.comms.handlers then
  ns.comms.handlers[audit.MSG.query] = function(sender, rest)
    local safeRest = ns.usableStr and ns.usableStr(rest) or (type(rest) == "string" and rest ~= "" and rest or nil)
    if safeRest then recordReply(sender, safeRest, "group") end
    scheduleReply()
  end
  ns.comms.handlers[audit.MSG.reply] = function(sender, rest)
    recordReply(sender, rest, "group")
  end
end

-- ---------- chat formatting & slash command (mockup 02) ----------
local function paint(hex, text) return "|cff" .. hex .. tostring(text) .. "|r" end
local function classColor(class) return CLASS_HEX[type(class) == "string" and class:upper() or ""] or "f2ede4" end

-- Formats the mockup 02 chat lines for a snapshot (without the ns.print prefix).
function audit.formatChatLines(snap)
  snap = snap or audit.snapshot()
  local lines = {}
  if snap.scope == "solo" then
    local _, ownCanon = audit.parseVersion(ns.version)
    local ver = ownCanon or tostring(ns.version or "0.0.0")
    local st = audit.classify(ver, snap.newest, false)
    local stStr = st == "old" and paint("f5b52e", "Out of date") or paint("cfc8bb", "Up to date")
    lines[1] = ("You aren't in a raid or party. Your addon version: %s (%s) · newest seen in the guild: %s."):format(ver, stStr, snap.newest)
    return lines
  end
  if snap.sendError then
    lines[#lines + 1] = paint("f5b52e", snap.sendError.message)
    local shownCached = false
    for _, row in ipairs(snap.rows) do
      if not row.isMe and row.version then
        shownCached = true
        local nm = paint(classColor(row.class), row.name)
        local tail = row.stale and paint("a39b8d", " (earlier)") or ""
        if row.status == "old" then
          lines[#lines + 1] = paint("f5b52e", "Out of date") .. " · " .. nm .. " · " .. paint("f5b52e", row.version) .. tail
        else
          lines[#lines + 1] = paint("cfc8bb", "Up to date") .. " · " .. nm .. " · " .. paint("a39b8d", row.version) .. tail
        end
      end
    end
    if shownCached then
      lines[#lines + 1] = paint("a39b8d", "Showing last-known versions from an earlier check.")
    end
    return lines
  end
  local scopeWord = snap.scope == "raid" and "raid" or "party"
  local n = snap.counts.total
  lines[#lines + 1] = ("Addon versions in your %s (%d %s) · newest seen in the guild: %s"):format(
    scopeWord, n, n == 1 and "player" or "players", snap.newest)
  if snap.sendNotice then
    lines[#lines + 1] = paint("f5b52e", snap.sendNotice.message)
  end
  for _, row in ipairs(snap.rows) do
    local nm = paint(classColor(row.class), row.name)
    local tail = row.stale and paint("a39b8d", " (earlier)") or ""
    if row.status == "unavailable" then
      lines[#lines + 1] = paint("a39b8d", "Not checked") .. " · " .. nm
    elseif row.status == "none" or row.status == "pending" then
      lines[#lines + 1] = paint("ff5a4f", "No response") .. " · " .. nm
    elseif row.status == "old" then
      lines[#lines + 1] = paint("f5b52e", "Out of date") .. " · " .. nm .. " · " .. paint("f5b52e", row.version) .. tail
    else
      lines[#lines + 1] = paint("cfc8bb", "Up to date") .. " · " .. nm .. " · " .. paint("a39b8d", row.version) .. tail
    end
  end
  local c = snap.counts
  lines[#lines + 1] = ("%s · %s · %s"):format(
    paint("ff5a4f", c.none .. " no response"),
    paint("f5b52e", c.old .. " out of date"),
    paint("a39b8d", c.ok .. " up to date"))
  return lines
end

function audit.printChat(snap)
  for _, line in ipairs(audit.formatChatLines(snap)) do
    ns.print(line)
  end
end

local chatQueued = false
local function runSlashAudit()
  local sc = audit.scope()
  if sc == "solo" then
    audit.printChat(audit.snapshot())
    return
  end
  if chatQueued and checking then
    return
  end
  chatQueued = true
  local function onDone(snap)
    chatQueued = false
    audit.printChat(snap)
  end
  local waiting = audit.startCheck({ force = true, onComplete = onDone })
  if waiting then
    local scopeWord = sc == "raid" and "raid" or "party"
    ns.print("Checking addon versions in your " .. scopeWord .. "...")
  end
end

if ns.commands then
  ns.commands.audit = runSlashAudit
end

-- ---------- events ----------
if ns.on then
  ns.on("ADDON_LOADED", function(name)
    if name ~= ADDON then return end
    audit.newestVersion()
  end)
  ns.on("PLAYER_ENTERING_WORLD", function()
    audit.newestVersion()
    if inGroup() then
      wasInGroup = true
      scheduleJoinAnnounce()
    else
      wasInGroup = false
    end
  end)
  ns.on("GROUP_ROSTER_UPDATE", function()
    if not inGroup() then
      if wasInGroup or checking or checkedAt ~= nil or sendError ~= nil or sendNotice ~= nil or retryPending or next(responses) ~= nil then
        wasInGroup = false
        chatQueued = false
        audit.resetGroup()
      end
      return
    end
    if not wasInGroup then
      wasInGroup = true
      scheduleJoinAnnounce()
    end
    if checking and allResponded(true) then
      finishCheck()
    else
      changed()
    end
  end)
end
