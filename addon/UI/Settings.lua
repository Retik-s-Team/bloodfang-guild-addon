-- Settings (no mockup frame; same style as the other pages): loot toast (Q9), location sharing (existing
-- settings.location). The roll convention is fixed (Loot.lua: /roll 100 main spec, /roll 99 off spec) and the window's
-- scale comes from its resize grip (Window.lua), so neither is a setting any more (owner round 3).
local ADDON, ns = ...
local UI = ns.ui
local K = UI.K
local api = K.api

local page = { id = "set", label = "Settings" }
function page.head() return "Settings", "How the addon behaves for every character on this account" end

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

function page.render(c, st, bw, bh)
  local s = K.settings()
  local y = c:sec("lootSec", 0, 0, bw, "Loot")
  c:hline("lootTop", 0, y, bw)
  local toastOn = s.toast
  if toastOn == nil then toastOn = api("loot", "toastEnabled") and true or false end
  y = row(c, "toast", y + 1, bw, "Loot toast", "One line when someone receives loot while the tracker records. Default: on for the master looter, raid leader and officers.", function(xr, ry, h)
    c:toggle("toastToggle", xr, ry, toastOn, function() s.toast = not toastOn UI.redraw() end, { right = true, mid = h })
  end)
  y = c:sec("privSec", 0, y + 16, bw, "Privacy")
  c:hline("privTop", 0, y, bw)
  row(c, "loc", y + 1, bw, "Share my location with guildmates", "Your zone, for the guild's " .. (ns.cmd or "") .. " where list. It stays in game; off in instances.", function(xr, ry, h)
    c:toggle("locToggle", xr, ry, s.location ~= false, function() s.location = not (s.location ~= false) UI.redraw() end, { right = true, mid = h })
  end)
end

UI.register(page)
