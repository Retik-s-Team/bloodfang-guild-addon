-- Raids & Signups (mockup frames c1-c3): the next three raid nights as cards and every raid in a table with my status,
-- the sign-up panel (character, spec with the active talents preselected, the raid role for this raid - Tank, Healer or DPS,
-- starting as the spec's role - and a note for officers; close X, Cancel or Esc), and the roster (groups by party, the Signups / Bench pool; your own characters
-- in gold with a You chip). Groups are edited on the site only (Q6).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "raids", label = "Raids & Signups" }
local LIST_TABS = { { label = "Raids", id = "raids" }, { label = "My signups", id = "mine" } }
local ROSTER_TABS = { { label = "Roster", id = "roster" }, { label = "Signups", id = "signups" } }

local function raidOf(group) return api("feed", "raid", group) or (function()
  for _, r in ipairs(api("feed", "raids") or {}) do if r.group == group then return r end end
end)() end
local function modeText(r) return r.mode == "static" and "Static roster" or "Open signups" end

-- The list has no Past raids tab any more (past raids are on the site); a tab id that no longer exists (such as "past"
-- from before) shows the Raids tab.
local LIST_TAB = { raids = true, mine = true }
local function listTab(st) if st.view ~= "roster" and st.tab and not LIST_TAB[st.tab] then st.tab = "raids" end end
function page.tabs(st) listTab(st) return st.view == "roster" and ROSTER_TABS or LIST_TABS end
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
  return "Raids & Signups", "Sign up, check who's going, see the roster"
end
local FRESH = { fresh = { "ok", "Fresh", true }, aging = { "warn", "Aging" }, stale = { "bad", "Stale" } }
function page.right(c, x, y, st)
  if st.view == "roster" then
    local status = K.signupStatus(st.group)
    local r = raidOf(st.group)
    local label = (status == "signed" or status == "pending") and "Edit my signup" or "Sign up"
    local w
    if K.isStatic(r) and status ~= "pending" and status ~= "bench" then
      -- officers set a static roster: no Sign up (nor Edit); an On roster chip when you are placed, else nothing
      local _, lw = K.staticLabel(c, "rStatic", x, y, status, { right = true, mid = 26 })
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
    -- Invite all: officers who can invite (UI.canInviteAll); hidden for everyone else.
    if UI.canInviteAll() then
      local g = st.group
      c:button("rInvite", bx - bw2 - 8, y, "Invite all", { variant = "pri", sm = true, right = true, mid = 26,
        onClick = function() UI.inviteAll(g) end,
        tip = function(tt)
          tt:SetText("Invite all", 1, 1, 1)
          K.tipLine(tt, "Invites everyone on this raid's roster who isn't in your group yet. Bench players are skipped.", "ink2", true)
        end })
    end
    return
  end
  local f = api("feed", "freshness", "raids") or "none"
  local s = api("feed", "section", "raids")
  local t = FRESH[f]
  if t then c:chip("fresh", x, y, t[1], t[2] .. (api("feed", "asOf", "raids") and (" · " .. K.when(api("feed", "asOf", "raids"))) or ""), { check = t[3], right = true, mid = 26 }) end
end

-- ---------------------------------------------------------------- Invite all (roster view)
-- Shown only to guild officers (the site's officer section, feed.isOfficer) who can invite: not in a group, the party or
-- raid leader, or a raid assistant. Everyone else doesn't see the button.
function UI.canInviteAll()
  if not api("feed", "isOfficer") then return false end
  local inGroup
  if IsInGroup then inGroup = IsInGroup() else inGroup = (GetNumGroupMembers and GetNumGroupMembers() or 0) > 0 end
  if not inGroup then return true end
  if UnitIsGroupLeader and UnitIsGroupLeader("player") then return true end
  if IsInRaid and IsInRaid() and UnitIsGroupAssistant and UnitIsGroupAssistant("player") then return true end
  return false
end

local PARTY_MAX, RAID_MAX = 5, 40
local INVITE_WAIT = 120 -- seconds a solo player's first invites have to be accepted before the rest are dropped
local function short(name) return name and (tostring(name):match("^([^%-]+)") or tostring(name)):lower() or nil end
local function inviteFn() return (C_PartyInfo and C_PartyInfo.InviteUnit) or InviteUnit end
local function convertFn() return (C_PartyInfo and C_PartyInfo.ConvertToRaid) or ConvertToRaid end
local function inCombat() return InCombatLockdown and InCombatLockdown() or false end
local function groupSize()
  local n = GetNumGroupMembers and GetNumGroupMembers() or 0
  return math.max(1, n)
end
local function inRaid() return IsInRaid and IsInRaid() or false end
local function isLeader() return UnitIsGroupLeader and UnitIsGroupLeader("player") or false end
-- Short, lower-case names of everyone in the player's party or raid (the player included).
local function groupNames()
  local out = {}
  local me = short(UnitName and UnitName("player"))
  if me then out[me] = true end
  local n = GetNumGroupMembers and GetNumGroupMembers() or 0
  if inRaid() then
    for i = 1, n do
      local name = GetRaidRosterInfo and GetRaidRosterInfo(i)
      if not name and UnitName then name = UnitName("raid" .. i) end
      if name then out[short(name)] = true end
    end
  else
    for i = 1, 4 do
      local name = UnitName and UnitName("party" .. i)
      if name then out[short(name)] = true end
    end
  end
  return out
end

-- Who Invite all invites for a raid: in open mode everyone signed up (or placed in a group), in static mode everyone
-- placed in a group; the static pool (party = nil) is the Bench and is skipped. The player and anyone already in the
-- group are skipped. Returns the names to invite and the counts { inGroup, bench }.
function UI.invitePlan(group)
  local r = raidOf(group)
  local members = r and api("feed", "roster", group) or nil
  if not members then return nil end
  local static = K.isStatic(r)
  local have = groupNames()
  local meGuid = UnitGUID and UnitGUID("player")
  local names, seen, skip = {}, {}, { inGroup = 0, bench = 0 }
  for _, m in ipairs(members) do
    local key = short(m.name)
    if key and not seen[key] and not (meGuid and m.guid == meGuid) and key ~= short(UnitName and UnitName("player")) then
      seen[key] = true
      local onRaid = static and m.party ~= nil or (not static and (m.signed or m.party ~= nil))
      if static and m.party == nil then skip.bench = skip.bench + 1
      elseif not onRaid then -- open mode: in the pool without a signup; not part of the raid
      elseif have[key] then skip.inGroup = skip.inGroup + 1
      else names[#names + 1] = m.name end
    end
  end
  return names, skip
end

-- "Invite all: invited 12, skipped 3 already in group, skipped 2 bench." (extra: a sentence after it)
local function summary(invited, skip, extra, lead)
  local parts = { "invited " .. invited }
  if (skip.inGroup or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.inGroup .. " already in group" end
  if (skip.bench or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.bench .. " bench" end
  if (skip.full or 0) > 0 then parts[#parts + 1] = "skipped " .. skip.full .. " (raid full)" end
  return "Invite all: " .. (lead or "") .. table.concat(parts, ", ") .. "." .. (extra and (" " .. extra) or "")
end
UI.inviteSummary = summary

-- Invites names (up to `room`) with the client's invite call; returns how many were sent.
local function invite(names, room)
  local f = inviteFn()
  local n = 0
  for _, name in ipairs(names) do
    if n >= room then break end
    if f then pcall(f, name) end
    n = n + 1
  end
  return n
end

-- Asks the client to turn the party into a raid. Returns true when it did, else prints what the player can do.
local CONVERT_HELP = "Make the party a raid (right-click your portrait, Convert to Raid), then click Invite all again."
local function convert()
  local f = convertFn()
  if inCombat() then ns.print("Invite all: a party can't become a raid in combat. Click Invite all again after the fight.") return false end
  if not f or not isLeader() then ns.print("Invite all: only the party leader can make it a raid. " .. CONVERT_HELP) return false end
  if not pcall(f) then ns.print("Invite all: the party couldn't be made a raid. " .. CONVERT_HELP) return false end
  return true
end

local pending -- invites waiting for the raid: { names, at, converting, skip }
local function now() return GetTime and GetTime() or 0 end

-- Click: invites everyone UI.invitePlan lists. A party holds 5. When more are coming and the player isn't in a raid yet:
-- a party of two or more becomes a raid now and the invites go out once the client reports the raid (GROUP_ROSTER_UPDATE);
-- a solo player invites 4 first (a raid needs a group), then the party becomes a raid when someone joins and the rest
-- follow. Nothing runs in combat. Prints one summary line per step.
function UI.inviteAll(group)
  if not UI.canInviteAll() then return false end
  if inCombat() then ns.print("Invite all can't run in combat. Try again after the fight.") return false end
  local names, skip = UI.invitePlan(group)
  if not names then ns.print("Invite all: this raid has no roster in the site data yet.") return false end
  pending = nil
  local size = groupSize()
  if inRaid() then
    local n = invite(names, math.max(0, RAID_MAX - size))
    skip.full = #names - n
    ns.print(summary(n, skip))
    return true
  end
  local room = math.max(0, PARTY_MAX - size)
  if #names <= room then
    ns.print(summary(invite(names, room), skip))
    return true
  end
  if size >= 2 then
    if not convert() then
      local n = invite(names, room)
      ns.print(summary(n, skip, (#names - n) .. " not invited: a party holds 5."))
      return true
    end
    pending = { names = names, at = now(), converting = true, skip = skip }
    ns.print(("Invite all: making the party a raid, then inviting %d."):format(#names))
    return true
  end
  local n = invite(names, room)
  local rest = {}
  for i = n + 1, #names do rest[#rest + 1] = names[i] end
  pending = { names = rest, at = now(), skip = { inGroup = 0, bench = 0 } }
  ns.print(summary(n, skip, ("%d more once someone joins and the party becomes a raid."):format(#rest)))
  return true
end

-- GROUP_ROSTER_UPDATE (and the end of combat) moves a waiting Invite all along: someone joined, so the party becomes a
-- raid; it's a raid now, so the rest are invited. Invites the client sent expire after about two minutes, so a wait
-- longer than INVITE_WAIT drops the rest.
function UI.invitePending() return pending end
local function onGroupChange()
  if not pending then return end
  if now() - (pending.at or 0) > INVITE_WAIT then
    ns.print(("Invite all: nobody joined in time, so %d weren't invited. Click Invite all again."):format(#pending.names))
    pending = nil
    return
  end
  if inCombat() then return end -- PLAYER_REGEN_ENABLED comes back here
  if inRaid() then
    local p = pending
    pending = nil
    local have = groupNames()
    local todo, already = {}, 0
    for _, name in ipairs(p.names) do if have[short(name)] then already = already + 1 else todo[#todo + 1] = name end end
    local n = invite(todo, math.max(0, RAID_MAX - groupSize()))
    local skip = { inGroup = (p.skip.inGroup or 0) + already, bench = p.skip.bench or 0, full = #todo - n }
    ns.print(summary(n, skip, nil, "the party is a raid now; "))
    return
  end
  if pending.converting then return end
  if (GetNumGroupMembers and GetNumGroupMembers() or 0) >= 2 then
    if convert() then pending.converting = true else pending = nil end
  end
end

function page.badge()
  if not K.canSignUp() then return nil end
  local n = 0
  for _, u in ipairs(K.upcoming(3)) do if u.raid.mode ~= "static" and K.signupStatus(u.raid.group) == "none" then n = n + 1 end end
  if n > 0 then return "amb", n end
end
function page.wheel(st, d) st.scroll = math.max(0, (st.scroll or 0) - d) end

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
      K.staticLabel(c, key .. "St", x + 12, by, status, { mid = 22 })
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

local function drawTable(c, st, y, bw, bh, list, upcomingSet)
  local xs, ws = K.cols(bw, { "fr", 70, 70, 64, 150, 64 })
  c:hline("tTop", 0, y, bw)
  local hd = { "Raid", "Nights", "Mode", "Signed", "You" }
  for i, t in ipairs(hd) do c:text("tHd" .. i, t:upper(), xs[i], y + 1, { size = 10.5, color = "ink3", mid = 26 }) end
  c:hline("tHdLine", 0, y + 27, bw)
  y = y + 28
  local fit = math.max(1, math.floor((bh - y) / 33))
  local first = math.min(st.scroll or 0, math.max(0, #list - fit))
  st.scroll = first
  for i = 1, math.min(fit, #list - first) do
    local r = list[first + i]
    local key = "t" .. i
    local ry = y + (i - 1) * 33
    local nm = c:text(key .. "Name", r.instance or r.name or "?", xs[1], ry, { size = 13, mid = 32 })
    c:text(key .. "Sub", "· " .. (r.name or ""), xs[1] + math.ceil(nm:GetStringWidth()) + 5, ry + 1, { size = 12, color = "ink3", mid = 32 })
    c:text(key .. "Nights", nights(r), xs[2], ry, { size = 12, color = "ink3", mid = 32, w = ws[2] })
    c:text(key .. "Mode", r.mode == "static" and "Static" or "Open", xs[3], ry, { size = 12, color = "ink3", mid = 32 })
    c:text(key .. "Signed", ("%d/%s"):format(r.counts and r.counts.total or 0, tostring(r.size or "?")), xs[4], ry, { size = 12, narrow = true, color = "ink3", mid = 32 })
    local status = K.signupStatus(r.group)
    if K.isStatic(r) and (status == "none" or status == "signed") then
      K.staticLabel(c, key .. "You", xs[5], ry, status, { mid = 32 })
    elseif status == "none" then
      K.raidStatusCell(c, key .. "You", xs[5], ry, r, { mid = 32, primary = upcomingSet[r.group] })
      local b = c.w[key .. "YouBtn"]
      if b then b:ClearAllPoints() b:SetPoint("TOPLEFT", c.frame, "TOPLEFT", xs[5], -(ry + 5)) end
    else
      local ch = K.raidStatusCell(c, key .. "You", xs[5] + ws[5], ry, r, { mid = 32, short = true })
      -- left-align the chip in its column
      if ch and ch.x then
        local dx = xs[5] - ch.x
        local w = ch.w
        c:chip(key .. "You", xs[5], ry, status == "signed" and "ok" or status == "pending" and "warn" or "mute",
          ch.label:GetText(), { check = status == "signed", mid = 32 })
      end
    end
    local g = r.group
    c:button(key .. "Roster", xs[6] + ws[6], ry, "Roster", { variant = "ghost", sm = true, right = true, mid = 32, onClick = function() UI.openRoster(g) end })
    c:hline(key .. "Line", 0, ry + 32, bw)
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
  local upcomingSet = {}
  for _, u in ipairs(up) do if not K.isStatic(u.raid) and K.signupStatus(u.raid.group) == "none" then upcomingSet[u.raid.group] = true break end end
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
  drawTable(c, st, y, bw, bh, list, upcomingSet)
end

-- ---------------------------------------------------------------- c3: roster
-- One member in a group box or the pool. o.chipW: room kept at the right for the pool's chip; o.mine: one of your own
-- characters: a gold tint, a gold name and a You chip in the role icon's place (the Signups tab still shows the role), so
-- you see at once that you're in.
local function memberRow(c, key, x, y, w, h, m, o)
  o = o or {}
  local chipW = o.chipW or 0
  local keep = chipW > 0 and (chipW + 4) or 0
  c:classIcon(key .. "I", x + 8, y, 14, m.class, { mid = h })
  if o.mine then
    c:rect(key .. "Me", x + 1, y, w - 2, h, "gold", .10, "BORDER", -2)
    local _, cw = c:chip(key .. "You", x + w - 8 - keep, y, "gold", "You", { right = true, mid = h, h = 16 })
    c:text(key .. "N", m.name or "?", x + 28, y, { size = 12, color = "gold", mid = h, w = w - 28 - 8 - keep - cw - 4 })
  else
    c:text(key .. "N", m.name or "?", x + 28, y, { size = 12, color = K.classHex(m.class), mid = h, w = w - 28 - 30 - chipW })
    c:roleIcon(key .. "R", x + w - 8 - 13, y, 13, ns.raidRole(m.role), { mid = h })
  end
end

local function drawRoster(c, st, bw, bh)
  local r = raidOf(st.group)
  if not r then c:text("none", "This raid isn't in the site data any more.", 0, 0, { size = 13, color = "ink3" }) return end
  local members = api("feed", "roster", r.group) or {}
  local me = UnitGUID("player")
  local mine = {}
  for _, ch in ipairs(api("feed", "myChars") or {}) do mine[ch.guid] = true end
  mine[me] = true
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
      if own then c:rect("s" .. i .. "Me", 0, ry, bw, 28, "gold", .10, "BORDER", -2) end
      c:classIcon("s" .. i .. "I", xs[1], ry, 14, m.class, { mid = 28 })
      local nm = c:text("s" .. i .. "N", m.name or "?", xs[1] + 21, ry, { size = 12, color = own and "gold" or K.classHex(m.class), mid = 28 })
      if own then c:chip("s" .. i .. "You", xs[1] + 21 + math.ceil(nm:GetStringWidth()) + 8, ry, "gold", "You", { mid = 28, h = 16 }) end
      c:text("s" .. i .. "S", m.spec or "-", xs[2], ry, { size = 12, color = "ink2", mid = 28 })
      c:roleIcon("s" .. i .. "R", xs[3], ry, 13, ns.raidRole(m.role), { mid = 28 })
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
      memberRow(c, "g" .. g .. "m" .. i, gx, gy + 22 + (i - 1) * 22, colW, 22, m, { mine = mine[m.guid] })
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
    memberRow(c, "p" .. i, px, ry, poolW, 24, m, { chipW = m.signed and 62 or 0, mine = mine[m.guid] })
    if m.signed then c:chip("p" .. i .. "C", px + poolW - 8 - (mine[m.guid] and 0 or (13 + 6)), ry, "gold", "Signed up", { right = true, mid = 24, h = 16 }) end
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

function page.render(c, st, bw, bh, o, ow, oh)
  listTab(st)
  if st.view == "roster" then drawRoster(c, st, bw, bh) else drawList(c, st, bw, bh) end
  if st.panel then drawPanel(o, st, ow, oh) end
end

UI.register(page)

-- The Invite all button follows the group: redraw the roster when the group or its leader changes.
local function redrawRoster()
  if UI.shown and UI.shown() and UI.current == "raids" and UI.state("raids").view == "roster" then UI.redraw() end
end
if ns.on then
  ns.on("GROUP_ROSTER_UPDATE", function() onGroupChange() redrawRoster() end)
  ns.on("PARTY_LEADER_CHANGED", redrawRoster)
  ns.on("PLAYER_REGEN_ENABLED", onGroupChange)
end
