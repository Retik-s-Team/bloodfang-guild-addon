-- In-game addon messages (contract/SPEC.md, Addon messages): VER/VREQ version checks and LOC location sharing on GUILD;
-- on RAID / PARTY, the master-loot messages (SPEC 3.8.6) go to the handlers MasterLoot.lua registers in ns.comms.handlers.
local _, ns = ...
local CT = C_ChatInfo
local lastVer, vreqSent, warned, replyPending = 0, false, false, false
local higher = {} -- version -> { [sender] = true }
ns.roster = {}    -- sender -> { zone, sub, x, y, t } for "<cmd> where"

local function send(msg) if IsInGuild() then CT.SendAddonMessage(ns.prefix, msg, "GUILD") end end
-- Group messages: `<TYPE>:<version>:<fields>`, at most 255 bytes, to the raid (or the party outside a raid).
ns.comms = ns.comms or {}
ns.comms.handlers = ns.comms.handlers or {}
function ns.comms.group(msg)
  if type(msg) ~= "string" or #msg > 255 then return false end
  local ch = ns.group and ns.group.chatChannel() or ((IsInRaid and IsInRaid()) and "RAID" or ((IsInGroup and IsInGroup()) and "PARTY") or nil)
  if not ch then return false end
  return pcall(CT.SendAddonMessage, ns.prefix, msg, ch) and true or false
end
local function parse(v) local a, b, c = (v or ""):match("^(%d+)%.(%d+)%.(%d+)$") if a then return tonumber(a), tonumber(b), tonumber(c) end end

-- Pure: is `theirs` a plausible version newer than `ours`?
function ns.plausiblyNewer(ours, theirs)
  local A, B, C = parse(ours) local a, b, c = parse(theirs)
  if not a or not A then return false end
  if a > A + 1 then return false end
  if a == A and b > B + 20 then return false end
  if a ~= A then return a > A end
  if b ~= B then return b > B end
  return c > C
end

local function sendVer()
  if GetTime() - lastVer < 60 then return end
  lastVer = GetTime() send("VER:" .. ns.version)
end

local function onVer(sender, v)
  if ns.versionAudit and ns.versionAudit.onGuildVer then ns.versionAudit.onGuildVer(sender, v) end
  if not ns.plausiblyNewer(ns.version, v) then return end
  higher[v] = higher[v] or {}
  higher[v][sender] = true
  local n = 0 for _ in pairs(higher[v]) do n = n + 1 end
  if n >= 2 and not warned then
    warned = true
    ns.print(("A newer version (%s) is out. The uploader can update it, or download it from the site's Addons page."):format(v))
  end
end

-- Location: zone and rounded map position, every 60 s, outside instances only. In game only; nothing is sent to the site.
local function locMsg()
  if not ns.settings().location or IsInInstance() then return nil end
  local zone, sub = GetRealZoneText() or "", GetSubZoneText() or ""
  local x, y = 0, 0
  local map = C_Map and C_Map.GetBestMapForUnit("player")
  local pos = map and C_Map.GetPlayerMapPosition(map, "player")
  if pos then x, y = math.floor(pos.x * 1000 + 0.5), math.floor(pos.y * 1000 + 0.5) end
  return ("LOC:%s:%s:%d:%d"):format(zone:gsub(":", ""), sub:gsub(":", ""), x, y)
end

local function isOwnSender(sender)
  local me = ns.me()
  local rawName = ns.usableStr and ns.usableStr(me and me.name) or (type(me and me.name) == "string" and me.name or nil)
  local rawRealm = ns.usableStr and ns.usableStr(me and me.realm) or (type(me and me.realm) == "string" and me.realm or nil)
  if rawName and (sender == rawName or (rawRealm and sender == rawName .. "-" .. rawRealm)) then return true end
  local sf = ns.fullNameKey and ns.fullNameKey(sender)
  if not sf then return false end
  local roster = (ns.group and ns.group.members and ns.group.members()) or {}
  local myRosterName
  for _, m in ipairs(roster) do
    if m.isMe and m.name then myRosterName = m.name break end
  end
  local rf = myRosterName and ns.fullNameKey and ns.fullNameKey(myRosterName) or nil
  local mf = rawName and ns.fullNameKey and ns.fullNameKey(rawName) or nil
  if (rf and sf == rf) or (mf and sf == mf) then return true end
  -- Never drop messages from another group member whose full name explicitly matches sender.
  for _, m in ipairs(roster) do
    if not m.isMe and m.name and ns.fullNameKey and ns.fullNameKey(m.name) == sf then return false end
  end
  -- WoW Forever surname fallback when UnitFullName("player") omits the surname (e.g. me="Testchar",
  -- sender="Testchar Surname-Realm"): only match by first word when at least one side has no surname,
  -- so two characters sharing a first word with different surnames never drop each other's messages.
  local myRef = rf or mf
  if myRef and not (myRef:find("%s") and sf:find("%s")) then
    local myKey = ns.nameKey and ns.nameKey(myRosterName or rawName)
    local senderKey = ns.nameKey and ns.nameKey(sender)
    if myKey and myKey == senderKey then return true end
  end
  return false
end

ns.on("CHAT_MSG_ADDON", function(prefix, msg, channel, sender)
  if ns.unusable(prefix) or ns.unusable(msg) or ns.unusable(sender) then return end
  if prefix ~= ns.prefix or type(msg) ~= "string" then return end
  if isOwnSender(sender) then return end
  local cmd, rest = msg:match("^(%u+):?(.*)$")
  if channel == "RAID" or channel == "PARTY" then
    local h = cmd and ns.comms.handlers[cmd]
    if h then pcall(h, sender, rest or "", channel) end
    return
  end
  if channel ~= "GUILD" then return end
  if cmd == "VER" then onVer(sender, rest)
  elseif cmd == "VREQ" and not replyPending then
    replyPending = true
    C_Timer.After(2 + math.random() * 8, function() replyPending = false sendVer() end)
  elseif cmd == "LOC" then
    local zone, sub, x, y = rest:match("^([^:]*):([^:]*):(%d+):(%d+)$")
    if zone then ns.roster[sender] = { zone = zone, sub = sub, x = tonumber(x), y = tonumber(y), t = time() } end
  end
end)


ns.on("PLAYER_LOGIN", function()
  CT.RegisterAddonMessagePrefix(ns.prefix)
  C_Timer.After(5 + math.random() * 10, function()
    sendVer()
    if not vreqSent then vreqSent = true send("VREQ") end
  end)
  C_Timer.NewTicker(60, function() local m = locMsg() if m then send(m) end end)
end)

ns.commands.location = function(arg)
  arg = arg:lower()
  if arg == "on" or arg == "off" then ns.settings().location = (arg == "on") end
  ns.print("Location sharing with guildmates is " .. (ns.settings().location and "on" or "off") .. ". It stays in game. " .. ns.cmd .. " location on|off")
end
ns.commands.where = function()
  local n = 0
  for who, l in pairs(ns.roster) do
    if time() - l.t < 180 then
      n = n + 1
      ns.print(("%s: %s%s (%.1f, %.1f)"):format(who, l.zone, l.sub ~= "" and (" - " .. l.sub) or "", l.x / 10, l.y / 10))
    end
  end
  if n == 0 then ns.print("No guildmates have shared a location in the last 3 minutes.") end
end
ns.commands.version = function() ns.print("Version " .. ns.version) end
