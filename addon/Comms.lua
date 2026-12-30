-- In-game addon messages (contract/SPEC.md, Addon messages): VER/VREQ version checks and LOC location sharing on GUILD;
-- on RAID / PARTY, the master-loot messages (SPEC 3.8.6) go to the handlers MasterLoot.lua registers in ns.comms.handlers.
local _, ns = ...
local CT = C_ChatInfo
local lastVer, vreqSent, warned, replyPending = 0, false, false, false
local higher = {} -- version -> { [sender] = true }
ns.roster = {}    -- sender -> { zone, sub, x, y, t } for "<cmd> where"

local SEND_RESULT_NAMES = {
  [0] = "Success",
  [1] = "InvalidPrefix",
  [2] = "InvalidMessage",
  [3] = "AddonMessageThrottle",
  [4] = "InvalidChatType",
  [5] = "NotInGroup",
  [6] = "TargetRequired",
  [7] = "InvalidChannel",
  [8] = "ChannelThrottle",
  [9] = "GeneralError",
  [10] = "NotInGuild",
  [11] = "AddOnMessageLockdown",
  [12] = "TargetOffline",
}

local function isInGuild()
  if type(IsInGuild) ~= "function" then return false end
  local ok, v = pcall(IsInGuild)
  if not ok or (ns.unusable and ns.unusable(v)) then return false end
  return v == true
end

local function classifySendResult(pcallOk, rawRes)
  if not pcallOk then return false, "error", nil, "error" end
  if ns.unusable and ns.unusable(rawRes) then return false, "restricted", "secret", "secret" end
  if rawRes == true then return true, "ok", 0, "Success" end
  if rawRes == false or rawRes == nil then return false, "failed", nil, "failed" end
  if type(rawRes) == "number" then
    local enumTbl = Enum and Enum.SendAddonMessageResult
    local okCode = 0
    if type(enumTbl) == "table" then
      local sv = enumTbl.Success
      if type(sv) == "number" and not (ns.unusable and ns.unusable(sv)) then okCode = sv end
    end
    if rawRes == okCode then return true, "ok", rawRes, "Success" end
    local name = nil
    if type(enumTbl) == "table" then
      for k, v in pairs(enumTbl) do
        if type(k) == "string" and type(v) == "number" and not (ns.unusable and ns.unusable(v)) and v == rawRes then
          name = k
          break
        end
      end
    end
    name = name or SEND_RESULT_NAMES[rawRes]
    local lower = type(name) == "string" and name:lower() or ""
    local kind = "failed"
    if lower:find("throttle", 1, true) or rawRes == 3 or rawRes == 8 then
      kind = "throttled"
    elseif lower:find("lockdown", 1, true) or lower:find("restrict", 1, true) or rawRes == 11 then
      kind = "restricted"
    end
    return false, kind, rawRes, name
  end
  return false, "failed", nil, type(rawRes)
end

-- Group and guild addon messages: at most 255 bytes. Returns (ok, kind, code, name).
ns.comms = ns.comms or {}
ns.comms.handlers = ns.comms.handlers or {}
ns.comms.classifySendResult = classifySendResult
function ns.comms.send(msg, channel)
  local safeMsg = ns.usableStr and ns.usableStr(msg) or (type(msg) == "string" and msg ~= "" and msg or nil)
  local safeCh = ns.usableStr and ns.usableStr(channel) or (type(channel) == "string" and channel ~= "" and channel or nil)
  if not safeMsg or #safeMsg > 255 or not safeCh then return false, "invalid", nil, "InvalidMessage" end
  if safeCh == "GUILD" and not isInGuild() then return false, "not_in_guild", 10, "NotInGuild" end
  if not (CT and type(CT.SendAddonMessage) == "function") then return false, "failed", nil, "unavailable" end
  local ok, res = pcall(CT.SendAddonMessage, ns.prefix, safeMsg, safeCh)
  return classifySendResult(ok, res)
end
function ns.comms.guild(msg)
  return ns.comms.send(msg, "GUILD")
end
function ns.comms.sendVreq()
  vreqSent = true
  return ns.comms.guild("VREQ")
end
function ns.comms.group(msg)
  local safeMsg = ns.usableStr and ns.usableStr(msg) or (type(msg) == "string" and msg ~= "" and msg or nil)
  if not safeMsg or #safeMsg > 255 then return false, "invalid", nil, "InvalidMessage" end
  local ch = ns.group and ns.group.chatChannel() or ((IsInRaid and IsInRaid()) and "RAID" or ((IsInGroup and IsInGroup()) and "PARTY") or nil)
  if not ch then return false, "not_in_group", 5, "NotInGroup" end
  return ns.comms.send(safeMsg, ch)
end
local function send(msg) return ns.comms.guild(msg) end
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
  if ns.unusable(prefix) or ns.unusable(msg) or ns.unusable(channel) or ns.unusable(sender) then return end
  if prefix ~= ns.prefix or type(msg) ~= "string" then return end
  if isOwnSender(sender) then return end
  if ns.ml and ns.ml.noteAddonSeen then ns.ml.noteAddonSeen(sender, channel) end
  local cmd, rest = msg:match("^(%u+):?(.*)$")
  if channel == "RAID" or channel == "PARTY" then
    local h = cmd and ns.comms.handlers[cmd]
    if h then pcall(h, sender, rest or "", channel) end
    return
  end
  if channel ~= "GUILD" then return end
  if cmd == "VER" then onVer(sender, rest)
  elseif cmd == "VAR" then
    if ns.versionAudit and ns.versionAudit.onGuildVar then ns.versionAudit.onGuildVar(sender, rest) end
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
