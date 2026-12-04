-- Raid sign-ups in game (contract/SPEC.md 3.5, mockups c1-c2): a `signup` v2 string per raid group, signed as the chosen
-- character (one character per raid), into the outbox. The site applies it as that character's owner; newest change wins
-- (an older string than the site's last change comes back `superseded`: the outbox shows Conflict).
local _, ns = ...
local signup = {}
ns.signup = signup

local NOTE_MAX = 140
local function db() return ns.db() end

local function trim(s) return ((s or ""):gsub("^%s+", ""):gsub("%s+$", "")) end
-- Characters, not bytes (the site counts characters): UTF-8 continuation bytes don't count.
local function chars(s) local _, n = s:gsub("[^\128-\191]", "") return n end

local function toon(guid)
  if guid == UnitGUID("player") then
    local _, class = UnitClass("player")
    local me = ns.me()
    return { name = me.name, realm = me.realm, class = class, level = UnitLevel("player") }
  end
  return db().toons and db().toons[guid]
end

-- Characters this WoW account can sign up with: linked here (holds a secret). ok = level 60 and, when the feed lists
-- the user's characters, listed there. why: "level", "not-linked".
function signup.eligible()
  local out, mine, hasMe = {}, {}, ns.feed.get("me") ~= nil
  for _, c in ipairs(ns.feed.myChars()) do mine[c.guid] = c end
  for guid, c in pairs(db().chars) do
    local t = c.secret and toon(guid)
    if t then
      local site = mine[guid]
      local level = tonumber(t.level) or (site and site.level) or 0
      local e = { guid = guid, name = t.name, class = t.class, level = level, main = site and site.main or false }
      if hasMe and not site then e.ok, e.why = false, "not-linked"
      elseif level < 60 then e.ok, e.why = false, "level"
      else e.ok = true end
      out[#out + 1] = e
    end
  end
  table.sort(out, function(a, b)
    if a.ok ~= b.ok then return a.ok end
    if a.main ~= b.main then return a.main end
    return (a.name or "") < (b.name or "")
  end)
  return out
end

local function raidName(group)
  local r = ns.feed.raid(group)
  return r and (r.instance or r.name) or ("Raid " .. tostring(group))
end

local function put(group, guid, p, sub)
  local s, id = ns.exportAs(guid, "signup", 2, p)
  if not s then return nil, id end
  ns.outbox.put("signup:" .. group, "signup", s, { label = "Signup · " .. raidName(group), sub = sub, group = group, guid = guid, id = id,
    args = { op = p.op, spec = p.spec, note = p.note, role = p.role, dpsType = p.dpsType } })
  return true
end

-- The raid roles a sign-up may send (contract/SPEC.md signup v2 `role`): exactly these, nothing else.
local SEND_ROLE = { TANK = true, HEALER = true, DPS = true }

-- Sign up or edit (also "with another character": the site replaces the old one). role: optional raid role for this raid
-- only ("TANK", "HEALER" or "DPS"); nil leaves it out (the payload is then exactly the older one and the site uses the
-- spec's role). dpsType: optional "melee" or "ranged" for a DPS sign-up (so the site can count melee vs ranged DPS);
-- when role is DPS and dpsType is nil it is derived from the class and spec (Hunters are always ranged). Any other
-- value is refused with reason "dpsType". When role is not DPS the field is left out. Returns true, or nil and a reason:
-- "group", "char", "spec", "role", "dpsType", "note", "not-linked".
function signup.set(guid, group, spec, note, role, dpsType)
  if type(group) ~= "number" then return nil, "group" end
  local t = toon(guid)
  if not t or not t.class then return nil, "char" end
  if not ns.specRole(t.class, spec) then return nil, "spec" end
  if role ~= nil and not SEND_ROLE[role] then return nil, "role" end
  local dt
  if dpsType ~= nil then
    dt = ns.dpsTypeValue(dpsType)
    if not dt then return nil, "dpsType" end
  elseif role == "DPS" then
    dt = ns.dpsType(t.class, spec)
  end
  if role ~= "DPS" then dt = nil end
  note = trim(note)
  if chars(note) > NOTE_MAX then return nil, "note" end
  local p = { group = group, op = "set", spec = spec, role = role }
  if dt then p.dpsType = dt end
  if note ~= "" then p.note = note end
  local level = tonumber(t.level)
  if level and level >= 1 and level <= 60 and level == math.floor(level) then p.level = level end
  local sub = ("%s · %s"):format(t.name or "?", spec)
  if role then sub = sub .. " · " .. ns.RAID_ROLE_LABEL[role] end
  return put(group, guid, p, sub)
end

-- Leave the raid (DECISIONS 2).
function signup.withdraw(guid, group)
  if type(group) ~= "number" then return nil, "group" end
  local t = toon(guid)
  if not t then return nil, "char" end
  return put(group, guid, { group = group, op = "withdraw" }, ("%s · withdraw"):format(t.name or "?"))
end

-- My state for a raid group: "pending" (a string waits), "signed" (the site lists a sign-up), "bench" (static roster,
-- in the pool), "none". Second value: details { spec, guid, role, op, entry }. A pending entry written by an older addon
-- has no role (role nil); the feed's role may be an old four-way one (read it through ns.raidRole).
function signup.status(group)
  local e = ns.outbox.get("signup:" .. group)
  if e and (e.state == "Pending" or e.state == "Relayed" or e.state == "Sent" or e.state == nil) then
    local a = e.args or {}
    return "pending", { spec = a.spec, guid = e.guid, role = a.role, dpsType = a.dpsType, op = a.op, entry = e }
  end
  local s = ns.feed.mySignup(group)
  if s then
    local raid = ns.feed.raid(group)
    if raid and raid.mode == "static" then
      for _, m in ipairs(ns.feed.roster(group)) do
        if m.guid == s.guid and m.party == nil then return "bench", s end
      end
    end
    return "signed", s
  end
  local raid = ns.feed.raid(group)
  if raid and raid.mode == "static" then
    local mine = {}
    for _, c in ipairs(ns.feed.myChars()) do mine[c.guid] = true end
    for _, m in ipairs(ns.feed.roster(group)) do
      if m.guid and mine[m.guid] then return (m.party == nil) and "bench" or "signed", m end
    end
  end
  return "none"
end

-- Conflict (mockup f1): the outbox entry the site refused as superseded, and the site's copy.
function signup.conflict(group)
  local e = ns.outbox.get("signup:" .. group)
  if e and e.state == "Conflict" then return e, ns.feed.mySignup(group) end
end
function signup.keepSite(group) ns.outbox.drop("signup:" .. group) end
-- Send mine: sign the same change again with a new time, so it is newer than the site's.
function signup.sendMine(group)
  local e = ns.outbox.get("signup:" .. group)
  if not (e and e.args and e.guid) then return nil, "none" end
  if e.args.op == "withdraw" then return signup.withdraw(e.guid, group) end
  return signup.set(e.guid, group, e.args.spec, e.args.note, e.args.role, e.args.dpsType)
end
