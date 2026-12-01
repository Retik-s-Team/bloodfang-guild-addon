-- Settings (no mockup frame; same style as the other pages): roll convention (Q5), window scale (R9), loot toast (Q9),
-- location sharing (existing settings.location).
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

local function rollBox(c, key, x, y, value, other, label, apply)
  local eb = c:edit(key, x, y, 56, 26, { narrow = true, size = 13, maxLetters = 4, err = c.frame[key] and c.frame[key].bad,
    onChange = function(text, user)
      if not user then return end
      local n = tonumber(text)
      local self = c.frame[key]
      self.bad = not (n and n >= 2 and n <= 1000 and n == math.floor(n) and n ~= other())
      if not self.bad then apply(n) end
      self.err = self.bad
      K.editBorder(self)
    end })
  if not eb:HasFocus() and eb:GetText() ~= tostring(value) then eb:SetText(tostring(value)) end
  c:text(key .. "L", label, x - 6, y, { size = 12, color = "ink2", right = true, mid = 26 })
  return eb
end

function page.render(c, st, bw, bh)
  local s = K.settings()
  local y = c:sec("lootSec", 0, 0, bw, "Loot")
  c:hline("lootTop", 0, y, bw)
  y = row(c, "roll", y + 1, bw, "Roll convention", ("/roll %d counts as main spec, /roll %d as off spec."):format(s.rollMS or 100, s.rollOS or 99), function(xr, ry, h)
    rollBox(c, "rollOS", xr - 56, ry + math.floor(h / 2) - 13, s.rollOS or 99, function() return s.rollMS end, "Off spec /roll", function(n) s.rollOS = n end)
    rollBox(c, "rollMS", xr - 56 - 110 - 56, ry + math.floor(h / 2) - 13, s.rollMS or 100, function() return s.rollOS end, "Main spec /roll", function(n) s.rollMS = n end)
  end)
  local toastOn = s.toast
  if toastOn == nil then toastOn = api("loot", "toastEnabled") and true or false end
  y = row(c, "toast", y, bw, "Loot toast", "One line when someone receives loot while the tracker records. Default: on for the master looter, raid leader and officers.", function(xr, ry, h)
    c:toggle("toastToggle", xr, ry, toastOn, function() s.toast = not toastOn UI.redraw() end, { right = true, mid = h })
  end)
  y = c:sec("winSec", 0, y + 16, bw, "Window")
  c:hline("winTop", 0, y, bw)
  local pct = math.floor(UI.userScale() * 100 + .5)
  y = row(c, "scale", y + 1, bw, "Window scale", "100% makes this window the same share of the screen at any resolution and UI scale.", function(xr, ry, h)
    c:text("scaleV", pct .. "%", xr, ry, { size = 12, narrow = true, color = "ink2", right = true, mid = h })
    c:slider("scaleSlider", xr - 40 - 180, ry + math.floor(h / 2) - 8, 180, { min = 60, max = 140, step = 5, value = pct, onChange = function(v)
      v = math.floor(v + .5)
      if v == math.floor(UI.userScale() * 100 + .5) then return end
      if v == 100 then s.scale = nil else s.scale = v / 100 end
      UI.applyScale()
      UI.redraw()
    end })
  end)
  y = c:sec("privSec", 0, y + 16, bw, "Privacy")
  c:hline("privTop", 0, y, bw)
  row(c, "loc", y + 1, bw, "Share my location with guildmates", "Your zone, for the guild's " .. (ns.cmd or "") .. " where list. It stays in game; off in instances.", function(xr, ry, h)
    c:toggle("locToggle", xr, ry, s.location ~= false, function() s.location = not (s.location ~= false) UI.redraw() end, { right = true, mid = h })
  end)
end

UI.register(page)
