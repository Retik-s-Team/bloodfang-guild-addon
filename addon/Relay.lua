-- Guild relay (mockups f1/f2, README "Sync design" and "Comm limits"; contract/SPEC.md 3.7.6).
-- Down: a guildmate whose uploader wrote Feed.lua beacons on GUILD (`HI uploader=1 rev=<8 hex> t=<unix>`); members
-- without the uploader ask one of them by WHISPER for newer `guild` sections only, and verify each signature before
-- caching it (Sync.lua feed.offer). Up: members without the uploader whisper their pending signup and loot strings to a
-- relay, which keeps them unchanged in `relay[]` for its own uploader. Never relayed: `chars:` sections (so no notes)
-- and link strings. Limits: 255-byte messages, 240-byte chunks with a reassembly timeout, bulk only by WHISPER,
-- ChatThrottleLib when loaded and an own cap of 600 B/s, one bulk transfer at a time, paused in combat and encounters,
-- 2-8 s random wait before asking.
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
local TYPES = { signup = 2, loot = 1 } -- relayable types and their versions

local peers = {}            -- sender -> { name, rev, t, seen }
local inbound = {}          -- sender .. xid -> { parts, n, last, kind }
local sendq = {}            -- { msg, channel, target, bulk }
local bulkq = {}            -- queued bulk transfers { target, kind, payload }
local bulkActive = false
local budget, lastTick = RATE, nil
local lastBeacon, asked, askPending = -1e9, {}, false
local ticker
relay.onChange = {}

local function db() return ns.db() end
local function now() return GetServerTime() end
local function clock() return GetTime() end
local function changed() for _, fn in ipairs(relay.onChange) do pcall(fn) end end
local function L() return ns.LibDeflate end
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
  local LD = L()
  local data = LD:EncodeForWoWAddonChannel(LD:CompressDeflate(b.payload, { level = 9 }))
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
local function ask()
  if askPending or ns.feed.uploaderHere() or not ns.feed.available() then return end
  askPending = true
  C_Timer.After(2 + math.random() * 6, function()
    askPending = false
    local p = relay.peers()[1]
    if not p or p.rev == ns.feed.combinedRev() or p.t < ns.feed.guildT() then return end
    if asked[p.name] and asked[p.name] == p.rev then return end
    asked[p.name] = p.rev
    local have = {}
    for _, s in ipairs(ns.feed.guildSections()) do have[#have + 1] = s.name .. "." .. s.rev end
    send("REQ " .. (#have > 0 and table.concat(have, ",") or "-"), "WHISPER", p.name)
  end)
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
-- Members without the uploader hand their pending signup and loot strings to the chosen relay.
function relay.pushOutbox()
  local to = relay.chosen()
  if not to then return 0 end
  local items = ns.outbox.relayable()
  if #items == 0 then return 0 end
  local list = ns.array()
  for _, e in ipairs(items) do if e.type == "signup" or e.type == "loot" then list[#list + 1] = e.s end end
  if #list == 0 then return 0 end
  bulk(to, "O", ns.jsonEncode({ strings = list }))
  return #list
end

-- Relay side: keep each string unchanged; answer with the envelope ids kept.
local function keep(sender, strings)
  local d = db()
  local ids, seen = {}, {}
  for _, r in ipairs(d.relay) do seen[r.s] = true end
  for _, s in ipairs(strings) do
    if type(s) == "string" and #s < 65536 then
      local ty, v, j = ns.decodeString(s)
      if ty and TYPES[ty] == v and type(j) == "table" and type(j.id) == "string" and type(j.sig) == "string" then
        if not seen[s] then
          d.relay[#d.relay + 1] = { s = s, type = ty, id = j.id, from = short(sender), t = now() }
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

-- ---------- receiving ----------
local function received(sender, kind, data)
  local LD = L()
  local bin = LD:DecodeForWoWAddonChannel(data)
  local txt = bin and LD:DecompressDeflate(bin)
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
  if prefix ~= ns.prefix or type(msg) ~= "string" or isMe(sender) then return end
  if channel == "GUILD" then
    local up, rev, t = msg:match("^HI uploader=(%d) rev=(%x+) t=(%d+)$")
    if up == "1" then
      local name = sender
      peers[name] = { name = name, rev = rev, t = tonumber(t), seen = now() }
      if tonumber(t) > ns.feed.guildT() then ns.feed.newerAnnounced = true end
      changed()
      ask()
      if not ns.feed.uploaderHere() then C_Timer.After(1 + math.random() * 4, relay.pushOutbox) end
    elseif msg == "WHO" and ns.feed.uploaderHere() then
      C_Timer.After(2 + math.random() * 6, function() relay.beacon(true) end)
    end
  elseif channel == "WHISPER" then
    local kind = msg:sub(1, 1)
    if msg:sub(1, 4) == "REQ " then answer(sender, msg:sub(5))
    elseif msg:sub(1, 3) == "OK " then
      for id in msg:sub(4):gmatch("[^,]+") do ns.outbox.markRelayed(id, short(sender)) end
      changed()
    elseif kind == "D" or kind == "O" then chunk(sender, kind, msg) end
  end
end
relay.onMessage = onMessage
ns.on("CHAT_MSG_ADDON", onMessage)

-- Login: relays beacon after the feed is checked, then every 5 minutes; others ask once who runs the uploader.
ns.on("PLAYER_LOGIN", function()
  if not (C_Timer and C_Timer.After) then return end
  C_Timer.After(20 + math.random() * 20, function()
    if ns.feed.uploaderHere() then
      relay.beacon(true)
      if C_Timer.NewTicker then C_Timer.NewTicker(BEACON_EVERY, function() relay.beacon(true) end) end
    elseif IsInGuild and IsInGuild() then
      send("WHO", "GUILD")
    end
  end)
end)
ns.outbox.onChange[#ns.outbox.onChange + 1] = function() if relay.chosen() then C_Timer.After(1, relay.pushOutbox) end end
