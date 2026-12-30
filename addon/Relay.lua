-- Guild relay (mockups f1/f2, README "Sync design" and "Comm limits"; contract/SPEC.md 3.7.6).
-- Down: a guildmate whose uploader wrote Feed.lua beacons on GUILD (`HI uploader=1 rev=<8 hex> t=<unix>`); members
-- without the uploader ask one of them by WHISPER for newer `guild` sections only, and verify each signature before
-- caching it (Sync.lua feed.offer). Up: members without the uploader whisper their pending signup and loot strings to a
-- relay, which keeps them unchanged in `relay[]` for its own uploader. Never relayed: `chars:` sections (so no notes)
-- and link strings. Limits: 255-byte messages, 240-byte chunks with a reassembly timeout, bulk only by WHISPER,
-- ChatThrottleLib when loaded and an own cap of 600 B/s, one bulk transfer at a time, paused in combat and encounters,
-- 2-8 s random wait before asking.
-- Retries (owner round 3): a push that finds no relay, or gets no OK, stays queued and is tried again when a guildmate
-- who runs the uploader comes online (their beacon, a guild roster update or the "has come online" line for a known
-- uploader runner) and on a 60 s timer that backs off (1, 2, 5, 10, 15 minutes). One outbox transfer in flight at a time;
-- an entry is Relayed only on the relay's OK. Asking the guild ("WHO") happens at most every 2 minutes (30 s right after
-- a known uploader runner comes online). Each attempt goes to the sync log (Outbox.lua outbox.log).
local _, ns = ...
local relay = {}
ns.relay = relay

local CHUNK = 240
local RATE = 600            -- bytes per second, own cap
local REASSEMBLY = 30       -- seconds after the last chunk
local PEER_TTL = 10 * 60
local BEACON_EVERY = 5 * 60
local RELAY_KEEP = 7 * 86400
local RELAY_MAX = 200
local TYPES = { signup = { [2] = true }, loot = { [1] = true, [2] = true } } -- relayable types and their versions (SPEC 3.7.6)

local peers = {}            -- sender -> { name, rev, t, seen }
local inbound = {}          -- sender .. xid -> { parts, n, last, kind }
local sendq = {}            -- { msg, channel, target, bulk }
local bulkq = {}            -- queued bulk transfers { target, kind, payload }
local bulkActive = false
local budget, lastTick = RATE, nil
local lastBeacon, asked, askPending = -1e9, {}, false
local lastFeedReq = -1e9
local FEED_REQ_COOLDOWN = 30
local ticker
local RETRY = { 60, 120, 300, 600, 900 } -- seconds to the next try after 1, 2, 3, 4, 5+ failed tries
local INFLIGHT = 90         -- seconds to wait for a relay's OK
local WHO_EVERY = 120       -- the retry timer asks the guild at most this often
local WHO_PRESENCE = 30     -- ... and this often right after a known uploader runner comes online
local ROSTER_EVERY = 10     -- guild roster scans, at most this often
local RETRY_TICK = 60
local PEER_FORGET = 30 * 86400
local inflight              -- { to, at, ids = { [envelope id] = true } }: the outbox transfer waiting for its OK
local fails, nextTry = 0, 0 -- failed tries in a row (backoff) and the server time of the next retry
local lastWho = -1e9
local online                -- guild roster: short name -> true while online (nil before the first scan)
local lastRoster, rosterLater = -1e9, false
relay.onChange = {}

local function db() return ns.db() end
local function now() return GetServerTime() end
local function clock() return GetTime() end
local function changed() for _, fn in ipairs(relay.onChange) do pcall(fn) end end
local function L()
  if ns.LibDeflate then return ns.LibDeflate end
  local lib = LibStub and LibStub("LibDeflate", true)
  if lib then ns.LibDeflate = lib end
  return lib
end
-- One note if the library is missing; bulk still goes out uncompressed instead of throwing.
local missingLibNoted = false
local function noteMissingLib()
  if missingLibNoted then return end
  missingLibNoted = true
  if ns.outbox and ns.outbox.log then
    ns.outbox.log("Relay compression library is missing; sending uncompressed.", "warn")
  end
end
local function encodeBulk(payload)
  local LD = L()
  if LD then
    local ok, data = pcall(function()
      return LD:EncodeForWoWAddonChannel(LD:CompressDeflate(payload, { level = 9 }))
    end)
    if ok and type(data) == "string" then return data end
  end
  noteMissingLib()
  return payload
end
local function decodeBulk(data)
  local LD = L()
  if LD then
    local ok, txt = pcall(function()
      local bin = LD:DecodeForWoWAddonChannel(data)
      return bin and LD:DecompressDeflate(bin)
    end)
    if ok and type(txt) == "string" then return txt end
  end
  return data
end
local function short(name) return type(name) == "string" and (name:match("^([^%-]+)") or name) or name end
local function isMe(sender) return short(sender) == (UnitName and UnitName("player")) or sender == ns.me().name .. "-" .. ns.me().realm end
local function paused() return (InCombatLockdown and InCombatLockdown()) or (ns.loot and ns.loot.inEncounter and ns.loot.inEncounter()) end

-- ---------- sending: throttled queue ----------
local function rawSend(m)
  local CTL = _G.ChatThrottleLib
  if CTL and CTL.SendAddonMessage then
    CTL:SendAddonMessage(m.bulk and "BULK" or "NORMAL", ns.prefix, m.msg, m.channel, m.target)
  elseif C_ChatInfo and C_ChatInfo.SendAddonMessage then
    C_ChatInfo.SendAddonMessage(ns.prefix, m.msg, m.channel, m.target)
  end
end
local function tick()
  local t = clock()
  budget = math.min(RATE, budget + (t - (lastTick or t)) * RATE)
  lastTick = t
  while sendq[1] do
    local m = sendq[1]
    if m.bulk and paused() then break end
    local cost = #m.msg + #ns.prefix
    if cost > budget then break end
    budget = budget - cost
    table.remove(sendq, 1)
    rawSend(m)
  end
  if not sendq[1] and bulkActive then
    bulkActive = false
    relay.nextBulk()
  end
  if not sendq[1] and ticker then ticker:Cancel() ticker = nil end -- idle: no ticker running
end
local function ensureTicker()
  if not ticker and C_Timer and C_Timer.NewTicker then ticker = C_Timer.NewTicker(0.1, tick) end
end
local function send(msg, channel, target, bulk)
  assert(#msg <= 255)
  sendq[#sendq + 1] = { msg = msg, channel = channel, target = target, bulk = bulk }
  ensureTicker()
  tick()
end
relay.flush = tick

local function xid()
  local a = "0123456789abcdefghijklmnopqrstuvwxyz"
  local t = {}
  for i = 1, 4 do local k = math.random(1, 36) t[i] = a:sub(k, k) end
  return table.concat(t)
end

-- One bulk transfer at a time: the payload (JSON) is deflated, escaped for the addon channel and cut into chunks.
function relay.nextBulk()
  if bulkActive or not bulkq[1] then return end
  local b = table.remove(bulkq, 1)
  local data = encodeBulk(b.payload)
  local n = math.max(1, math.ceil(#data / CHUNK))
  local id = xid()
  bulkActive = true
  for i = 1, n do
    sendq[#sendq + 1] = { msg = ("%s%s:%d:%d:%s"):format(b.kind, id, i, n, data:sub((i - 1) * CHUNK + 1, i * CHUNK)), channel = "WHISPER", target = b.target, bulk = true }
  end
  ensureTicker()
  tick()
end
local function bulk(target, kind, payload)
  bulkq[#bulkq + 1] = { target = target, kind = kind, payload = payload }
  relay.nextBulk()
end

-- ---------- peers ----------
function relay.peers()
  local out = {}
  for _, p in pairs(peers) do if now() - p.seen < PEER_TTL then out[#out + 1] = p end end
  table.sort(out, function(a, b) if a.t ~= b.t then return a.t > b.t end return a.name < b.name end)
  return out
end
-- The relay we use: the freshest feed, then the name (deterministic, mockup f1).
function relay.chosen()
  if ns.feed.uploaderHere() then return nil end
  local p = relay.peers()[1]
  return p and p.name
end
function relay.status()
  if ns.feed.uploaderHere() then return "own" end
  if relay.chosen() then return "relay" end
  return "none"
end
function relay.held() return #db().relay end

function relay.beacon(force)
  if not ns.feed.uploaderHere() or not (IsInGuild and IsInGuild()) then return false end
  if not force and clock() - lastBeacon < 60 then return false end
  if #ns.feed.guildSections() == 0 then return false end
  lastBeacon = clock()
  send(("HI uploader=1 rev=%s t=%d"):format(ns.feed.combinedRev(), ns.feed.guildT()), "GUILD")
  return true
end

-- After a 2-8 s random wait, ask the best relay for the guild sections we lack.
local function ask(forceMissing)
  if askPending or ns.feed.uploaderHere() or not ns.feed.available() then return end
  askPending = true
  C_Timer.After(2 + math.random() * 6, function()
    askPending = false
    local p = relay.peers()[1]
    if not p or p.rev == ns.feed.combinedRev() or (not forceMissing and p.t < ns.feed.guildT()) then return end
    if asked[p.name] and asked[p.name] == p.rev then return end
    asked[p.name] = p.rev
    local have = {}
    for _, s in ipairs(ns.feed.guildSections()) do have[#have + 1] = s.name .. "." .. s.rev end
    send("REQ " .. (#have > 0 and table.concat(have, ",") or "-"), "WHISPER", p.name)
  end)
end

-- Ask a guild relay for missing guild feed sections (e.g. wishlists when switching to master loot).
-- No-op when this PC runs the uploader; throttled so repeated loot-method/roster events never spam.
function relay.requestFeed()
  if ns.feed.uploaderHere() or not ns.feed.available() or not (IsInGuild and IsInGuild()) then return false end
  local t = clock()
  if t - lastFeedReq < FEED_REQ_COOLDOWN then return false end
  local p = relay.peers()[1]
  if p then
    if p.rev == ns.feed.combinedRev() then return false end
    lastFeedReq = t
    asked[p.name] = nil
    ask(true)
    return true
  end
  lastFeedReq = t
  return relay.askWho("ml")
end

-- Relay side: the guild sections the asker lacks, one bulk transfer each.
local function answer(sender, list)
  if not ns.feed.uploaderHere() then return end
  local have = {}
  for item in (list or ""):gmatch("[^,]+") do have[item] = true end
  for _, s in ipairs(ns.feed.guildSections()) do
    if s.scope == "guild" and not have[s.name .. "." .. s.rev] then
      bulk(sender, "D", ns.jsonEncode({ name = s.name, scope = s.scope, rev = s.rev, t = s.t, sig = s.sig, body = s.body }))
    end
  end
end

-- ---------- outbox relay ----------
local function plural(n, one) return n .. " " .. one .. (n == 1 and "" or "s") end
local function waiting() return ns.outbox.relayable() end
local function backoff()
  fails = fails + 1
  nextTry = now() + RETRY[math.min(fails, #RETRY)]
end
local function knownRunner(name)
  local p = db().relayPeers
  return type(p) == "table" and p[short(name)] ~= nil
end

-- Asks the guild who runs the uploader (relays answer with their beacon) and asks the client for a fresh guild roster.
-- why: "login", "retry" (the timer) or "online" (a known uploader runner came online).
function relay.askWho(why)
  if ns.feed.uploaderHere() or not (IsInGuild and IsInGuild()) then return false end
  if clock() - lastWho < (why == "online" and WHO_PRESENCE or WHO_EVERY) then return false end
  lastWho = clock()
  send("WHO", "GUILD")
  local n = #waiting()
  if n > 0 then
    if why ~= "online" then backoff() end
    ns.outbox.log(("No guildmate with the uploader online. Asked the guild who runs it (%s waiting)."):format(plural(n, "string")), "warn")
    changed()
  end
  if C_GuildInfo and C_GuildInfo.GuildRoster then pcall(C_GuildInfo.GuildRoster) elseif GuildRoster then pcall(GuildRoster) end
  return true
end

-- The transfer in flight got no OK in time: log it and back off.
function relay.timedOut()
  if not inflight then return end
  ns.outbox.log(("No answer from %s. Will try again."):format(short(inflight.to)), "bad")
  inflight = nil
  backoff()
  changed()
end

-- Members without the uploader hand their pending signup and loot strings to the chosen relay: one transfer at a time,
-- not before the backoff allows (force: a relay just announced itself, so try at once).
function relay.pushOutbox(force)
  if ns.feed.uploaderHere() then return 0 end
  local to = relay.chosen()
  if not to then return 0 end
  if inflight then
    if now() - inflight.at < INFLIGHT then return 0 end
    relay.timedOut()
  end
  if force == true then fails, nextTry = 0, 0 end
  if now() < nextTry then return 0 end
  local items = waiting()
  if #items == 0 then return 0 end
  local list, ids, try = ns.array(), {}, 0
  for _, e in ipairs(items) do
    list[#list + 1] = e.s
    if e.id then ids[e.id] = true end
    e.tries, e.lastTry, e.lastTo = (e.tries or 0) + 1, now(), short(to)
    if e.tries > try then try = e.tries end
  end
  inflight = { to = to, at = now(), ids = ids }
  bulk(to, "O", ns.jsonEncode({ strings = list }))
  ns.outbox.log(("Sent %s to %s for its uploader (try %d)."):format(plural(#list, "string"), short(to), try), "warn")
  changed()
  return #list
end

-- The retry timer: a timed-out transfer, then the next try once the backoff allows (a push to the relay we know, else a
-- WHO to find one).
function relay.retryTick()
  if ns.feed.uploaderHere() then return end
  if #waiting() == 0 then fails, nextTry = 0, 0 return end
  if inflight and now() - inflight.at >= INFLIGHT then relay.timedOut() end
  if inflight or now() < nextTry then return end
  if relay.chosen() then relay.pushOutbox() else relay.askWho("retry") end
end

-- Guildmates came online (short names): with strings waiting, send to a relay we know, or ask the guild when one of them
-- is a known uploader runner (their beacon answers).
function relay.presence(names)
  if ns.feed.uploaderHere() or #waiting() == 0 then return end
  if relay.chosen() then
    if not inflight then relay.pushOutbox() end
    return
  end
  for _, n in ipairs(names or {}) do
    if not isMe(n) and knownRunner(n) then
      if C_Timer and C_Timer.After then
        C_Timer.After(2 + math.random() * 6, function() if not relay.chosen() then relay.askWho("online") end end)
      end
      return
    end
  end
end

-- GUILD_ROSTER_UPDATE (at most every 10 s): who came online since the last scan (the first scan: everyone online).
function relay.scanRoster()
  if not (GetNumGuildMembers and GetGuildRosterInfo) then return end
  local t = clock()
  if t - lastRoster < ROSTER_EVERY then
    if not rosterLater and C_Timer and C_Timer.After then
      rosterLater = true
      C_Timer.After(ROSTER_EVERY - (t - lastRoster), function() rosterLater = false relay.scanRoster() end)
    end
    return
  end
  lastRoster = t
  local total = tonumber((GetNumGuildMembers())) or 0
  local nowOn, came, first = {}, {}, online == nil
  for i = 1, math.min(total, 1000) do
    local name, _, _, _, _, _, _, _, isOnline = GetGuildRosterInfo(i)
    if type(name) == "string" and isOnline then
      local n = short(name)
      nowOn[n] = true
      if first or not online[n] then came[#came + 1] = n end
    end
  end
  online = nowOn
  relay.presence(came)
end

-- What a waiting relayable entry is doing, for the Outbox (nil: not waiting for a relay): kind "waiting" (nobody with
-- the uploader online), "sending" (handed to `to`, no OK yet) or "retry" (a relay is online; next try at `next`); tries.
function relay.waitInfo(e)
  if type(e) ~= "table" or not TYPES[e.type] or (e.state or "Pending") ~= "Pending" or ns.feed.uploaderHere() then return nil end
  local info = { tries = e.tries or 0, last = e.lastTry }
  if inflight and e.id and inflight.ids[e.id] then
    info.kind, info.to = "sending", short(inflight.to)
  else
    local to = relay.chosen()
    if to then info.kind, info.to, info.next = "retry", short(to), math.max(nextTry, now())
    else info.kind = "waiting" end
  end
  return info
end

-- Relay side: keep each string unchanged; answer with the envelope ids kept.
local function keep(sender, strings)
  local d = db()
  local ids, seen = {}, {}
  for _, r in ipairs(d.relay) do seen[r.s] = true end
  for _, s in ipairs(strings) do
    if type(s) == "string" and #s < 65536 then
      local ty, v, j = ns.decodeString(s)
      if ty and TYPES[ty] and TYPES[ty][v] and type(j) == "table" and type(j.id) == "string" and type(j.sig) == "string" then
        if not seen[s] then
          -- the signer's GUID and this (holding) WoW account ride along, like the outbox entries
          d.relay[#d.relay + 1] = { s = s, type = ty, id = j.id, from = short(sender), t = now(),
            guid = type(j.char) == "table" and j.char.guid or nil, account = d.account }
          seen[s] = true
        end
        ids[#ids + 1] = j.id
      end
    end
  end
  -- Oldest first out: at most RELAY_MAX strings, none older than 7 days.
  local fresh = {}
  for _, r in ipairs(d.relay) do if now() - (r.t or 0) < RELAY_KEEP then fresh[#fresh + 1] = r end end
  while #fresh > RELAY_MAX do table.remove(fresh, 1) end
  d.relay = fresh
  if #ids > 0 then send("OK " .. table.concat(ids, ","), "WHISPER", sender) end
  changed()
end
relay.keep = keep -- tests: what a relay keeps from a member's strings

-- ---------- receiving ----------
local function received(sender, kind, data)
  local txt = decodeBulk(data)
  local j = txt and ns.jsonDecode(txt)
  if type(j) ~= "table" then return end
  if kind == "D" then
    ns.feed.offer({ name = j.name, scope = j.scope, rev = j.rev, t = j.t, sig = j.sig, body = j.body }, "relay:" .. short(sender))
  elseif kind == "O" and ns.feed.uploaderHere() and type(j.strings) == "table" then
    keep(sender, j.strings)
  end
end

local function chunk(sender, kind, msg)
  local id, i, n, data = msg:match("^.(%w%w%w%w):(%d+):(%d+):(.*)$")
  i, n = tonumber(i), tonumber(n)
  if not id or not i or not n or i < 1 or i > n or n > 2000 then return end
  local key = sender .. ":" .. kind .. id
  local t = clock()
  for k, x in pairs(inbound) do if t - x.last > REASSEMBLY then inbound[k] = nil end end
  local x = inbound[key] or { parts = {}, n = n, got = 0, last = t }
  inbound[key] = x
  if not x.parts[i] then x.parts[i] = data x.got = x.got + 1 end
  x.last = t
  if x.got == x.n then
    inbound[key] = nil
    received(sender, kind, table.concat(x.parts))
  end
end

local function onMessage(prefix, msg, channel, sender)
  if ns.unusable(prefix) or ns.unusable(msg) or ns.unusable(sender) then return end
  if prefix ~= ns.prefix or type(msg) ~= "string" or isMe(sender) then return end
  if channel == "GUILD" then
    local up, rev, t = msg:match("^HI uploader=(%d) rev=(%x+) t=(%d+)$")
    if up == "1" then
      local name = sender
      peers[name] = { name = name, rev = rev, t = tonumber(t), seen = now() }
      local d = db()
      d.relayPeers = d.relayPeers or {}
      d.relayPeers[short(name)] = now() -- remembered, so their coming online later is a reason to ask
      if tonumber(t) > ns.feed.guildT() then ns.feed.newerAnnounced = true end
      changed()
      ask()
      if not ns.feed.uploaderHere() then C_Timer.After(1 + math.random() * 4, function() relay.pushOutbox(true) end) end
    elseif msg == "WHO" and ns.feed.uploaderHere() then
      C_Timer.After(2 + math.random() * 6, function() relay.beacon(true) end)
    end
  elseif channel == "WHISPER" then
    local kind = msg:sub(1, 1)
    if msg:sub(1, 4) == "REQ " then answer(sender, msg:sub(5))
    elseif msg:sub(1, 3) == "OK " then
      local n = 0
      for id in msg:sub(4):gmatch("[^,]+") do
        n = n + (ns.outbox.markRelayed(id, short(sender)) or 0)
        if inflight then inflight.ids[id] = nil end
      end
      if inflight and short(inflight.to) == short(sender) then
        local left = next(inflight.ids)
        inflight = nil
        if left then backoff() else fails, nextTry = 0, 0 end
      end
      if n > 0 then ns.outbox.log(("%s confirmed %s for its uploader."):format(short(sender), plural(n, "string")), "ok") end
      if #waiting() > 0 and C_Timer and C_Timer.After then C_Timer.After(2, function() relay.pushOutbox() end) end
      changed()
    elseif kind == "D" or kind == "O" then chunk(sender, kind, msg) end
  end
end
relay.onMessage = onMessage
ns.on("CHAT_MSG_ADDON", onMessage)

-- "<name> has come online." (ERR_FRIEND_ONLINE_SS, for friends and guild members): the name, or nil.
local onlinePattern
local function onlineName(msg)
  if ns.unusable(msg) or type(msg) ~= "string" then return nil end
  if not onlinePattern then
    if type(ERR_FRIEND_ONLINE_SS) ~= "string" then return nil end
    local p = ERR_FRIEND_ONLINE_SS:gsub("([%^%$%(%)%.%[%]%*%+%-%?|])", "%%%1")
    onlinePattern = "^" .. p:gsub("%%s", "(.-)") .. "$"
  end
  return msg:match(onlinePattern)
end

-- Login: relays beacon after the feed is checked, then every 5 minutes; others ask once who runs the uploader and run
-- the retry timer.
ns.on("PLAYER_LOGIN", function()
  if not (C_Timer and C_Timer.After) then return end
  local d = db()
  if type(d.relayPeers) == "table" then
    for n, t in pairs(d.relayPeers) do if type(t) ~= "number" or now() - t > PEER_FORGET then d.relayPeers[n] = nil end end
  end
  C_Timer.After(20 + math.random() * 20, function()
    if ns.feed.uploaderHere() then
      relay.beacon(true)
      if C_Timer.NewTicker then C_Timer.NewTicker(BEACON_EVERY, function() relay.beacon(true) end) end
    else
      relay.askWho("login")
    end
  end)
  if C_Timer.NewTicker then C_Timer.NewTicker(RETRY_TICK, function() relay.retryTick() end) end
end)
ns.on("PLAYER_ENTERING_WORLD", function()
  if C_Timer and C_Timer.After then C_Timer.After(10, function() if relay.chosen() then relay.pushOutbox() end end) end
end)
ns.on("GUILD_ROSTER_UPDATE", function() relay.scanRoster() end)
ns.on("CHAT_MSG_SYSTEM", function(msg)
  local n = onlineName(msg)
  if n then relay.presence({ short(n) }) end
end)
ns.outbox.onChange[#ns.outbox.onChange + 1] = function()
  if relay.chosen() then C_Timer.After(1, function() relay.pushOutbox() end) end
end
