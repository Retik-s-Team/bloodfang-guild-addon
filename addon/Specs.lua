-- Raid specs (addon sync contract, signup v2): the site's CLASS_SPECS as a fallback copy, the active talent tree of the
-- logged-in character, and the role groups the sign-up panel lists. The feed's `specs` section wins when present.
local _, ns = ...

-- A spec's own role (four-way: what the spec plays). Only about the spec; a raid seat uses the raid roles below.
ns.ROLE_ORDER = { "TANK", "HEALER", "MELEE", "RANGED" }
ns.ROLE_LABEL = { TANK = "Tank", HEALER = "Healer", MELEE = "Melee", RANGED = "Ranged" }

-- The raid roles (the site's src/lib/raid-roles.ts): exactly Tank, Healer, DPS. A sign-up's role and a roster seat use these.
ns.RAID_ROLES = { "TANK", "HEALER", "DPS" }
ns.RAID_ROLE_LABEL = { TANK = "Tank", HEALER = "Healer", DPS = "DPS" }
local RAID_ROLE = { TANK = "TANK", HEALER = "HEALER", DPS = "DPS", MELEE = "DPS", RANGED = "DPS" }
-- The raid role of a feed value (a sign-up's, a roster member's or a spec's role): MELEE and RANGED read as DPS; case and
-- surrounding spaces don't matter; nil, empty or unknown is nil (the site's toRaidRole).
function ns.raidRole(v)
  if type(v) ~= "string" then return nil end
  return RAID_ROLE[(v:gsub("^%s+", ""):gsub("%s+$", "")):upper()]
end

-- Melee/Ranged for a DPS sign-up (owner, 2026-12-03): only Druid and Shaman pick it in the dialog when the role is DPS;
-- every other class is derived automatically. Hunters are always ranged (every spec, Survival included) and never get
-- the choice, even if the feed labels a Hunter spec as MELEE.
ns.DPS_TYPES = { "melee", "ranged" }
ns.DPS_TYPE_LABEL = { melee = "Melee", ranged = "Ranged" }
local DPS_TYPE_CHOICE = { DRUID = true, SHAMAN = true }
local FROM_SPEC_ROLE = { MELEE = "melee", TANK = "melee", RANGED = "ranged", HEALER = "ranged" }
-- Named defaults: Feral and Enhancement are melee, Balance and Elemental are ranged. Feral (Bear) is Feral, so melee
-- when the role is DPS; Restoration on either class falls through to the healer mapping (ranged).
local FROM_SPEC = {
  DRUID = { ["Balance"] = "ranged", ["Feral (Cat)"] = "melee", ["Feral (Bear)"] = "melee" },
  SHAMAN = { Enhancement = "melee", Elemental = "ranged" },
}

function ns.dpsTypeChoice(class)
  return class ~= nil and DPS_TYPE_CHOICE[class] == true
end

-- A stored or typed value as "melee" or "ranged": case-insensitive; MELEE/RANGED accepted; else nil.
function ns.dpsTypeValue(v)
  if type(v) ~= "string" then return nil end
  local u = (v:gsub("^%s+", ""):gsub("%s+$", "")):lower()
  if u == "melee" or u == "ranged" then return u end
end

-- The melee/ranged type of a DPS sign-up from the class and spec. Hunter is ranged first, before the spec's role.
function ns.dpsType(class, spec)
  if class == "HUNTER" then return "ranged" end
  if type(spec) == "string" then
    local named = FROM_SPEC[class]
    if named and named[spec] then return named[spec] end
    if class == "DRUID" and spec:find("^Feral") then return "melee" end
  end
  return FROM_SPEC_ROLE[ns.specRole(class, spec) or ""]
end

-- Fallback copy of the site's CLASS_SPECS (label = what the site stores, role = the raid role it fills).
ns.CLASS_SPECS = {
  DRUID = { { label = "Balance", role = "RANGED" }, { label = "Feral (Bear)", role = "TANK" }, { label = "Feral (Cat)", role = "MELEE" }, { label = "Restoration", role = "HEALER" } },
  HUNTER = { { label = "Beast Mastery", role = "RANGED" }, { label = "Marksmanship", role = "RANGED" }, { label = "Survival", role = "RANGED" } },
  MAGE = { { label = "Arcane", role = "RANGED" }, { label = "Fire", role = "RANGED" }, { label = "Frost", role = "RANGED" } },
  PALADIN = { { label = "Holy", role = "HEALER" }, { label = "Protection", role = "TANK" }, { label = "Retribution", role = "MELEE" } },
  PRIEST = { { label = "Discipline", role = "HEALER" }, { label = "Holy", role = "HEALER" }, { label = "Shadow", role = "RANGED" } },
  ROGUE = { { label = "Assassination", role = "MELEE" }, { label = "Combat", role = "MELEE" }, { label = "Subtlety", role = "MELEE" } },
  SHAMAN = { { label = "Elemental", role = "RANGED" }, { label = "Enhancement", role = "MELEE" }, { label = "Restoration", role = "HEALER" } },
  WARLOCK = { { label = "Affliction", role = "RANGED" }, { label = "Demonology", role = "RANGED" }, { label = "Destruction", role = "RANGED" } },
  WARRIOR = { { label = "Arms", role = "MELEE" }, { label = "Fury", role = "MELEE" }, { label = "Protection", role = "TANK" } },
}

-- The specs of a class: the verified feed `specs` section, else the fallback copy.
function ns.specsFor(class)
  local f = ns.feed and ns.feed.get and ns.feed.get("specs")
  local list = f and type(f.specs) == "table" and f.specs[class]
  if type(list) == "table" and #list > 0 then return list end
  return ns.CLASS_SPECS[class] or {}
end

function ns.specRole(class, label)
  for _, s in ipairs(ns.specsFor(class)) do if s.label == label then return s.role end end
end

-- The sign-up panel's list: the class's specs grouped by role, in role order, empty roles left out.
function ns.specGroups(class)
  local out = {}
  for _, r in ipairs(ns.ROLE_ORDER) do
    local g = { role = r, label = ns.ROLE_LABEL[r], specs = {} }
    for _, s in ipairs(ns.specsFor(class)) do if s.role == r then g.specs[#g.specs + 1] = s end end
    if #g.specs > 0 then out[#out + 1] = g end
  end
  return out
end

-- The logged-in character's active talent tree: (spec label, "a/b/c" points) or nil. Tree names map to the site's labels;
-- a druid's Feral tree is "Feral (Bear)" or "Feral (Cat)" by the last spec signed up with, else Bear.
function ns.activeSpec(lastSpec)
  if not (GetNumTalentTabs and GetTalentTabInfo) then return nil end
  local ok, n = pcall(GetNumTalentTabs)
  if not ok or type(n) ~= "number" or n < 1 then return nil end
  local best, bestPts, pts = nil, -1, {}
  for i = 1, n do
    local ok2, name, _, points = pcall(GetTalentTabInfo, i)
    points = ok2 and tonumber(points) or 0
    pts[#pts + 1] = tostring(points)
    if ok2 and type(name) == "string" and points > bestPts then best, bestPts = name, points end
  end
  if not best or bestPts <= 0 then return nil end
  local _, class = UnitClass("player")
  if best == "Feral Combat" or best == "Feral" then
    best = (lastSpec == "Feral (Cat)") and "Feral (Cat)" or "Feral (Bear)"
  end
  for _, s in ipairs(ns.specsFor(class)) do
    if s.label == best then return best, table.concat(pts, "/") end
  end
  return nil, table.concat(pts, "/")
end
