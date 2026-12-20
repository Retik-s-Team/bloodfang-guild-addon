-- Settings (mockup settings-loot for the Loot tab; General in the same style): General has location sharing (existing
-- settings.location) and the minimap button (settings.minimap, UI/Minimap.lua); Loot has the loot toast (Q9) and, for the
-- master looter, the Banker and Enchanter picked from guild members (rules section 10). All of it is saved for the WoW
-- account. The roll convention is fixed (/roll 100 main spec, /roll 99 off spec), the roll window is the game's own
-- Need/Greed roll time (MasterLoot.lua), and the window's scale comes from its resize grip (Window.lua): none of them is
-- a setting. The Characters tab is the former Characters page (UI/Characters.lua): the character list and Link this
-- character, switched in the header; the Settings nav item carries its badge (characters not linked or needing a relink).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "set", label = "Settings" }
local TABS = { { label = "General", id = "general" }, { label = "Loot", id = "loot" }, { label = "Characters", id = "chars" } }
function page.tabs() return TABS end
local function chars() return UI.charsPage end
local function charsState() return UI.state("chars") end
function page.head(st)
  if st and st.tab == "chars" and chars() then return "Settings", chars().sub end
  return "Settings", "Saved for this WoW account."
end

-- Opens Settings > Characters, on its list ("list") or Link this character ("link"); nil keeps the one shown last.
function UI.showCharacters(tab)
  return UI.show("chars", tab and { tab = tab } or nil)
end

-- Characters tab: the Characters / Link this character switch sits in the header's right slot.
function page.right(c, x, y, st)
  local p = chars()
  if st.tab ~= "chars" or not p then return end
  local cst = charsState()
  local items = {}
  for _, t in ipairs(p.TABS) do items[#items + 1] = { t.label, nil, t.id } end
  c:seg("charTabs", x, y + 1, items, cst.tab == "link" and "link" or "list", { right = true, onPick = function(v)
    if (cst.tab == "link" and "link" or "list") == v then return end
    cst.tab, st.bodyScroll = v, 0
    if p.onTab then p.onTab(cst, v) end
    UI.redraw()
  end })
end
function page.badge() local p = chars() if p and p.badge then return p.badge() end end
function page.wheel(st, d)
  local p = chars()
  if st.tab == "chars" and p and p.wheel then return p.wheel(charsState(), d) end
  return false
end
function page.onTab(st, id)
  local p = chars()
  if id == "chars" and p and p.onTab then p.onTab(charsState(), charsState().tab) end
end

-- A settings row: label, help (wraps left of the 260-wide control area; the row grows to fit), control drawn by
-- fn(xRight, y, h). Returns the y below it.
local function row(c, key, y, bw, label, help, fn)
  c:text(key .. "L", label, 8, y + 10, { size = 13 })
  local fs = c:text(key .. "H", help, 8, y + 29, { size = 11.5, color = "ink3", w = bw - 8 - 260, wrap = true, spacing = 2 })
  local h = math.max(54, 29 + math.ceil(fs:GetHeight()) + 11)
  fn(bw - 8, y, h)
  c:hline(key .. "Line", 0, y + h, bw)
  return y + h + 1
end

local function drawGeneral(c, st, bw)
  local s = K.settings()
  local y = c:sec("privSec", 0, 0, bw, "Privacy")
  c:hline("privTop", 0, y, bw)
  y = row(c, "loc", y + 1, bw, "Share my location with guildmates", "Your zone, for the guild's " .. (ns.cmd or "") .. " where list. It stays in game; off in instances.", function(xr, ry, h)
    c:toggle("locToggle", xr, ry, s.location ~= false, function() s.location = not (s.location ~= false) UI.redraw() end, { right = true, mid = h })
  end)
  y = c:sec("raidSec", 0, y + 18, bw, "Raids")
  c:hline("raidTop", 0, y, bw)
  y = row(c, "repairWarn", y + 1, bw, "Warn me to repair when I join a guild raid", "Shows a one-time reminder if any equipped gear is below 100% durability when you join a guild raid.", function(xr, ry, h)
    c:toggle("repairWarnToggle", xr, ry, s.repairWarn ~= false, function() s.repairWarn = not (s.repairWarn ~= false) UI.redraw() end, { right = true, mid = h })
  end)
  y = c:sec("uiSec", 0, y + 18, bw, "Interface")
  c:hline("uiTop", 0, y, bw)
  local mmOn = not (type(s.minimap) == "table" and s.minimap.hide == true)
  row(c, "mm", y + 1, bw, "Show minimap button", "Left-click opens the window, right-click opens Settings. Drag it around the minimap.", function(xr, ry, h)
    c:toggle("mmToggle", xr, ry, mmOn, function() UI.minimap.setShown(not mmOn) UI.redraw() end, { right = true, mid = h })
  end)
end

-- Where a guild member is now, for the picker's grey text.
local function whereIs(name)
  if not name then return nil end
  if api("ml", "inRaid", name) then return "Guild member · in raid" end
  for _, m in ipairs(ns.guildMembers and ns.guildMembers() or {}) do
    if m.name == name then return m.online and "Guild member · online" or "Guild member · offline" end
  end
  return "Not in the guild roster the client has"
end

local function picker(c, key, y, bw, label, help, field)
  local s = K.settings()
  c:text(key .. "L", label, 0, y, { size = 13 })
  c:text(key .. "R", "Pick from guild members", bw, y, { size = 11.5, color = "ink3", right = true })
  local who = s[field]
  local members = ns.guildMembers and ns.guildMembers() or {}
  local cl
  for _, m in ipairs(members) do if m.name == who then cl = m.class end end
  if not cl then local _, c2 = api("loot", "member", who) cl = c2 end
  c:dropdown(key .. "DD", 0, y + 22, 340, 30, { class = who and cl, text = who or "Nobody: the button records the decision only", color = who and K.classHex(cl) or "ink3",
    extra = who and whereIs(who) or nil, onClick = function(self)
      local items = { { text = "Nobody", searchText = "Nobody", value = "", on = who == nil } }
      for _, m in ipairs(members) do
        items[#items + 1] = { text = m.name .. (m.online and "" or "  (offline)"), searchText = m.name, value = m.name, on = m.name == who }
      end
      if #members == 0 then items[#items + 1] = { text = "No guild roster yet: open the guild window once", disabled = true } end
      K.openMenu(self, items, function(v) s[field] = (v ~= "" and v) or nil UI.redraw() end, { w = 340, searchable = true, searchPlaceholder = "Filter by name...", maxH = 240 })
    end })
  local fs = c:text(key .. "H", help, 0, y + 58, { size = 12, color = "ink3", w = bw, wrap = true })
  return y + 58 + math.ceil(fs:GetHeight()) + 16
end

local function drawLoot(c, st, bw)
  local s = K.settings()
  local y = c:sec("lootSec", 0, 0, bw, "Loot")
  c:hline("lootTop", 0, y, bw)
  local toastOn = s.toast
  if toastOn == nil then toastOn = api("loot", "toastEnabled") and true or false end
  y = row(c, "toast", y + 1, bw, "Loot toast", "One line when someone receives loot while the tracker records. Default: on for the master looter, raid leader and officers.", function(xr, ry, h)
    c:toggle("toastToggle", xr, ry, toastOn, function() s.toast = not toastOn UI.redraw() end, { right = true, mid = h })
  end)
  y = c:sec("mlSec", 0, y + 18, bw, "Master looter")
  local sub = c:text("mlSub", "Used only when you are the master looter. Other raiders don't need these.", 0, y - 2, { size = 12, color = "ink3" })
  y = y + math.ceil(sub:GetHeight()) + 10
  y = picker(c, "banker", y, bw, "Banker", "Bank gives the item straight to this character. Bank is offered only for bind-on-equip items.", "banker")
  y = picker(c, "enchanter", y, bw, "Enchanter", "Disenchant gives the item straight to this character.", "enchanter")
  c:banner("mlInfo", 0, y, math.min(bw, 640), "info", nil,
    "If the banker or enchanter isn't in the raid, the button records the decision only, and you give the item by hand. Empty fields work the same way.")
end

function page.render(c, st, bw, bh, o, ow, oh)
  st.tab = st.tab or "general"
  if st.tab == "chars" and chars() then
    local cst = charsState()
    cst.tab = cst.tab or "list"
    chars().render(c, cst, bw, bh, o, ow, oh)
  elseif st.tab == "loot" then drawLoot(c, st, bw) else drawGeneral(c, st, bw) end
end

UI.register(page)
