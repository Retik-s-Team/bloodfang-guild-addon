"""Guild-raid repair warning requirement tests. Both runtimes (LuaJIT and Lua 5.1).

R1  Trigger & dismissible warning: joining a guild raid with damaged equipped gear shows a StaticPopup (one OK button,
    whileDead, hideOnEscape) and prints one chat line with the expected wording; if StaticPopup is unavailable, no error
    and the chat line still prints.
R2  Needs-repair rule: single named threshold (1.0 = below 100%, current < max) over equipment slots 1..19; damaged
    items (e.g. 99/100) and broken items (0/100) warn; full durability (current == max) does not; items with no
    durability (nil) are skipped; missing API or secret values never error.
R3  Guild-raid detection: IsInRaid (with GetNumRaidMembers fallback) AND at least half of group members in the player's
    guild (counting the player); uses GetGuildInfo(unit) or falls back to guild roster (by name without realm); parties,
    solo, unguilded players, and < half guild raids do not warn; unloaded guild roster waits and re-checks on
    GUILD_ROSTER_UPDATE / GROUP_ROSTER_UPDATE; secret values handled safely.
R4  Once per join & /reload persistence: warns once per join; no repeat on GROUP_ROSTER_UPDATE, zone change
    (PLAYER_ENTERING_WORLD) or GUILD_ROSTER_UPDATE; no repeat after a simulated /reload while still in the raid; warns
    again after leaving the raid or after the group stops being a guild raid and rejoining.
R5  Setting: "Warn me to repair when I join a guild raid" defaults ON (db.settings.repairWarn), survives Core's SETTINGS
    whitelist, suppresses the warning when off, is toggled on Settings > General, and has a slash subcommand.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing  # noqa: E402


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


EXPECTED_TEXT = "Your gear is not fully repaired"
OLD_CHAT_TEXT = "Raiders are expected to arrive at 100% durability."

T9 = harness.T0


def guild_feed(signed_up=True, on_roster=False, start=None, end=None, cancelled=False):
    """A site feed with one raid night (group 2) on now, and the player signed up for it (me.signups) or on its roster."""
    start = T9 - 1800 if start is None else start
    end = T9 + 9000 if end is None else end
    raids = [{"group": 2, "name": "Example raid", "instance": "Molten Core", "size": 40, "mode": "open", "kind": "recurring",
              "oneOff": None, "nights": [], "next": [{"event": "ev1", "start": start, "end": end, "cancelled": cancelled}],
              "counts": {}}]
    me = {"user": {"display": "Testuser"}, "links": [], "chars": [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE", "level": 60, "main": True}],
          "signups": [{"group": 2, "guid": harness.GUID, "spec": "Fire", "role": "DPS", "at": T9 - 3600}] if signed_up else []}
    members = [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE"}] if on_roster else []
    return golden.feed_lua(signing.feed([
        signing.section("raids", "guild", T9, {"raids": raids}),
        signing.section("rosters", "guild", T9, {"rosters": [{"group": 2, "members": members}]}),
        signing.section("me", "chars:" + harness.GUID, T9, me),
    ]), fetched=T9)


def new_rt(label, db=None, **feed_kw):
    """A runtime whose site feed has a raid night on now that the player is signed up for (feed_kw changes that)."""
    return harness.new(label, feed_lua=guild_feed(**feed_kw), db=db)


def login(lua):
    """harness.login, then let the feed verify (the feed is loaded and checked once the login timers run)."""
    harness.login(lua)
    lua.globals().E2E_ADVANCE(30)


def setup_env(lua, gear=None, raid=None, guild_map=None, guild_roster=None, in_guild=True, in_party=False):
    """Configure durability, raid, guild info, and guild roster stubs on a loaded runtime."""
    lua.execute("E2E_POPUPS = {}")
    lua.execute("StaticPopup_Show = function(which, ...) E2E_POPUP = which E2E_POPUPS[#E2E_POPUPS + 1] = which return {} end")
    lua.execute("E2E_IN_GUILD = %s" % ("true" if in_guild else "false"))

    # Durability table: slot -> { cur, max }
    lua.execute("E2E_GEAR = {}")
    if gear:
        for slot, pair in gear.items():
            if pair is None:
                lua.execute("E2E_GEAR[%d] = nil" % slot)
            else:
                lua.execute("E2E_GEAR[%d] = { %s, %s }" % (slot, pair[0], pair[1]))
    lua.execute("""
      GetInventoryItemDurability = function(slot)
        local g = E2E_GEAR and E2E_GEAR[slot]
        if not g then return nil end
        return g[1], g[2]
      end
    """)

    # Raid / party setup
    if raid is None:
        lua.execute("E2E_RAID = nil")
        if in_party:
            lua.execute("IsInRaid = function() return false end")
            lua.execute("IsInGroup = function() return true end")
            lua.execute("GetNumGroupMembers = function() return 5 end")
        else:
            lua.execute("IsInRaid = function() return false end")
            lua.execute("IsInGroup = function() return false end")
            lua.execute("GetNumGroupMembers = function() return 0 end")
    else:
        rows = []
        for m in raid:
            rows.append('{ %r, %r, %r }' % (m[0], m[1], m[2]))
        lua.execute("E2E_RAID = { %s }" % ", ".join(rows))
        lua.execute("IsInRaid = function() return E2E_RAID ~= nil end")
        lua.execute("IsInGroup = function() return E2E_RAID ~= nil end")
        lua.execute("GetNumGroupMembers = function() return E2E_RAID and #E2E_RAID or 0 end")

    # GetGuildInfo per unit
    lua.execute("E2E_UNIT_GUILD = {}")
    if guild_map:
        for unit, gname in guild_map.items():
            if gname is None:
                lua.execute("E2E_UNIT_GUILD[%r] = false" % unit)
            else:
                lua.execute("E2E_UNIT_GUILD[%r] = %r" % (unit, gname))
    lua.execute("""
      GetGuildInfo = function(u)
        if u == "player" then
          if not E2E_IN_GUILD then return nil end
          if E2E_UNIT_GUILD["player"] == false then return nil end
          return E2E_UNIT_GUILD["player"] or "Example Guild", "Member", 3
        end
        local v = E2E_UNIT_GUILD[u]
        if v == false or v == nil then return nil end
        return v, "Member", 3
      end
    """)

    # Guild roster (GetNumGuildMembers / GetGuildRosterInfo)
    lua.execute("E2E_GUILD_ROSTER = {}")
    if guild_roster:
        items = ", ".join("{ %r, 'Member', true, 'WARRIOR' }" % name for name in guild_roster)
        lua.execute("E2E_GUILD_ROSTER = { %s }" % items)
    lua.execute("""
      GetNumGuildMembers = function() return #E2E_GUILD_ROSTER end
      GetGuildRosterInfo = function(i)
        local m = E2E_GUILD_ROSTER[i]
        if not m then return nil end
        return m[1], m[2], 3, 60, m[4], "Zone", "", "", m[3], 0, m[4]
      end
    """)


def clear_output(lua):
    lua.execute("printed = {} E2E_POPUPS = {} E2E_POPUP = nil")


def popups(lua):
    return list(lua.globals().E2E_POPUPS.values())


def chat_lines(lua):
    return [str(v) for v in lua.globals().printed.values()]


def warn_lines(lua):  # the warning is a popup only: there must never be a chat line with it
    return [m for m in chat_lines(lua) if EXPECTED_TEXT in m]


def serialize_db(lua):
    """Serialize GuildaddonDB.settings and GuildaddonDB.repairWarn for a simulated /reload."""
    return lua.eval(r"""function()
      local d = GuildaddonDB
      local function ser(v)
        local t = type(v)
        if t == "boolean" or t == "number" then return tostring(v)
        elseif t == "string" then return string.format("%q", v)
        elseif t == "table" then
          local parts = {}
          for k, val in pairs(v) do
            parts[#parts + 1] = "[" .. ser(k) .. "]=" .. ser(val)
          end
          return "{" .. table.concat(parts, ",") .. "}"
        end
        return "nil"
      end
      return "{ chars = { [E2E_GUID] = { secret = '" .. (d.chars[E2E_GUID] and d.chars[E2E_GUID].secret or "") .. "' } }, outbox = {}, settings = "
        .. ser(d.settings or {}) .. ", repairWarn = " .. ser(d.repairWarn or {}) .. " }"
    end""")()


RAID_GUILD_4 = [
    ("Testchar", "MAGE", harness.GUID),
    ("Allyone", "WARRIOR", "Player-4395-00000002"),
    ("Pugone", "PRIEST", "Player-4395-00000003"),
    ("Pugtwo", "ROGUE", "Player-4395-00000004"),
]
GUILD_MAP_4_HALF = {
    "player": "Example Guild",
    "raid1": "Example Guild",
    "raid2": "Example Guild",
    "raid3": "Other Guild",
    "raid4": "Other Guild",
}


def t_r1_trigger_and_popup(label):
    """R1: warns once on joining a guild raid with low gear; a StaticPopup with the exact text and no chat line; safe when
    StaticPopup is missing."""
    lua, ns = new_rt(label)
    setup_env(lua, gear={1: (100, 100), 5: (99, 100), 4: None})
    login(lua)
    clear_output(lua)

    # Join a guild raid (2 of 4 = 50% in guild)
    setup_env(lua, gear={1: (100, 100), 5: (99, 100), 4: None}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")

    ps = popups(lua)
    check(len(ps) == 1, label, "one popup shown on join", ps)
    which = ps[0]
    dlg = lua.globals().StaticPopupDialogs[which]
    check(dlg is not None, label, "popup registered in StaticPopupDialogs", which)
    check(dlg.text == EXPECTED_TEXT, label, "popup text", dlg.text)
    check(dlg.button1 is not None and dlg.button2 is None, label, "single OK button", dlg.button1, dlg.button2)
    check(dlg.whileDead is True and dlg.hideOnEscape is True, label, "whileDead and hideOnEscape")
    check(dlg.timeout == 0, label, "timeout 0", dlg.timeout)
    check(dlg.button1 == "OK" or dlg.button1 == lua.globals().OKAY, label, "OK button", dlg.button1)
    check(warn_lines(lua) == [], label, "no chat line at all (the popup only)", warn_lines(lua))
    check(not any(OLD_CHAT_TEXT in m for m in chat_lines(lua)), label, "the old chat wording is gone", chat_lines(lua))

    # StaticPopup unavailable: no error, chat line still prints
    lua2, ns2 = new_rt(label)
    setup_env(lua2, gear={5: (50, 100)})
    login(lua2)
    clear_output(lua2)
    lua2.execute("StaticPopupDialogs = nil StaticPopup_Show = nil")
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua2.execute("StaticPopupDialogs = nil StaticPopup_Show = nil")
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(warn_lines(lua2) == [], label, "no chat line without StaticPopup either", chat_lines(lua2))


def t_r2_durability_rule(label):
    """R2: < 100% (current < max) over slots 1..19; skips nil; broken warns; full does not; single threshold constant."""
    lua, ns = new_rt(label)
    login(lua)
    check(ns.repairWarn is not None, label, "ns.repairWarn table exists")
    check(ns.repairWarn.THRESHOLD == 1.0, label, "single named threshold constant = 1.0", ns.repairWarn.THRESHOLD)

    # Full durability + nil slots (shirt=4, tabard=19, rings=11,12, trinkets=13,14) -> does not warn
    setup_env(lua, gear={1: (100, 100), 4: None, 5: (120, 120), 11: None, 13: None, 16: (80, 80), 19: None},
              raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    clear_output(lua)
    check(ns.repairWarn.needsRepair() is False, label, "full gear does not need repair")
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "full gear does not warn")

    # Leave raid so next join triggers fresh
    setup_env(lua, gear={1: (100, 100)}, raid=None)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")

    # 99/100 on slot 1 -> warns
    setup_env(lua, gear={1: (99, 100), 4: None}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    clear_output(lua)
    check(ns.repairWarn.needsRepair() is True, label, "99/100 needs repair")
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 1, label, "99/100 warns")

    # Leave raid, test broken item (0/100) on slot 19
    setup_env(lua, raid=None)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    setup_env(lua, gear={1: (100, 100), 19: (0, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    clear_output(lua)
    check(ns.repairWarn.needsRepair() is True, label, "0/100 broken item on slot 19 needs repair")
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 1, label, "broken item warns")

    # Missing API -> safe false, no error
    lua.execute("GetInventoryItemDurability = nil")
    check(ns.repairWarn.needsRepair() is False, label, "missing GetInventoryItemDurability returns false")


def t_r3_guild_raid_detection(label):
    """R3: >= half guild members in raid; party/solo/unguilded/<half no warn; roster fallback + delayed load; secrets."""
    # Party (not raid) -> no warn
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)}, raid=None, in_party=True)
    login(lua)
    clear_output(lua)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "party does not warn")

    # Unguilded player in raid -> no warn
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, in_guild=False)
    login(lua)
    clear_output(lua)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "unguilded player does not warn")

    # Less than half guild members (1 of 4) -> no warn
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    clear_output(lua)
    less_half = {"player": "Example Guild", "raid1": "Example Guild", "raid2": "Other", "raid3": "Other", "raid4": "Other"}
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=less_half)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "< half guild members does not warn")

    # Roster fallback (GetGuildInfo returns nil for other raid units, cross-realm names in raid) + delayed roster load
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    clear_output(lua)
    cross_realm_raid = [
        ("Testchar", "MAGE", harness.GUID),
        ("Allyone-OtherRealm", "WARRIOR", "Player-4395-00000002"),
        ("Pugone-OtherRealm", "PRIEST", "Player-4395-00000003"),
        ("Pugtwo", "ROGUE", "Player-4395-00000004"),
    ]
    # Initially guild roster is empty and GetGuildInfo returns nil for raid2..4
    setup_env(lua, gear={5: (50, 100)}, raid=cross_realm_raid,
              guild_map={"player": "Example Guild", "raid1": "Example Guild"}, guild_roster=[])
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "waits when guild roster not loaded yet")

    # Now guild roster loads and GUILD_ROSTER_UPDATE fires -> detects guild raid and warns!
    setup_env(lua, gear={5: (50, 100)}, raid=cross_realm_raid,
              guild_map={"player": "Example Guild", "raid1": "Example Guild"},
              guild_roster=["Testchar-Testrealm", "Allyone-OtherRealm"])
    lua.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    check(len(popups(lua)) == 1, label, "warns once guild roster loads")

    # Secret values from GetGuildInfo / GetRaidRosterInfo: no error
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    login(lua)
    clear_output(lua)
    lua.execute("canaccessvalue = function(v) return v ~= 'SECRET' end")
    lua.execute("GetGuildInfo = function(u) if u == 'player' then return 'Example Guild' end return 'SECRET' end")
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    # No error raised; unknown members prevent false decision
    check(len(popups(lua)) == 0, label, "secret guild info handled without error")

    # Classic fallback: IsInRaid and GetNumGroupMembers absent, GetNumRaidMembers present
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    clear_output(lua)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua.execute("IsInRaid = nil GetNumGroupMembers = nil GetNumRaidMembers = function() return 4 end")
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 1, label, "GetNumRaidMembers fallback works")


def t_r4_once_per_join_and_reload(label):
    """R4: warns once per join; no repeat on roster/zone/reload; warns again after leaving or losing guild-raid status."""
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    clear_output(lua)

    # Join guild raid -> warns once
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 1, label, "warns on initial join")

    # More roster updates, zone change, guild roster update -> no repeat
    clear_output(lua)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    harness.zone_change(lua)
    lua.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "no repeat on roster/zone/guild updates")

    # Simulate /reload while still in the raid (even if guild roster isn't loaded at first, then loads)
    saved = serialize_db(lua)
    lua2, ns2 = new_rt(label, db=saved)
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4,
              guild_map={"player": "Example Guild", "raid1": "Example Guild"}, guild_roster=[])
    login(lua2)
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    # Roster arrives after reload
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua2.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua2)) == 0, label, "no repeat after /reload while in raid")

    # Leave the raid -> clears flag -> rejoin warns again
    setup_env(lua2, gear={5: (50, 100)}, raid=None)
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    clear_output(lua2)
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua2)) == 1, label, "warns again after leaving and rejoining")

    # Group stops being a guild raid (< half) -> clears flag -> becomes guild raid again -> warns again
    less_half = {"player": "Example Guild", "raid1": "Example Guild", "raid2": "Other", "raid3": "Other", "raid4": "Other"}
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=less_half)
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    clear_output(lua2)
    setup_env(lua2, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua2.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua2)) == 1, label, "warns again after non-guild-raid -> guild-raid")


def t_r5_setting_and_ui(label):
    """R5: setting defaults ON, survives Core SETTINGS whitelist, disables warning when off, Settings > General toggle."""
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    check(ns.db().settings.repairWarn is True, label, "repairWarn defaults to true")

    # Settings > General toggle exists, is on by default, and toggles the setting
    ns.ui.show("set", lua.table_from({"tab": "general"}))
    lbl = ns.ui.canvas.body.w["repairWarnL"]
    tg = ns.ui.canvas.body.w["repairWarnToggle"]
    check(lbl is not None and lbl.GetText(lbl) == "Warn me to repair when I join a guild raid",
          label, "Settings > General label", lbl and lbl.GetText(lbl))
    check(tg is not None and tg.on is True, label, "Settings > General toggle on by default")

    # Click toggle -> turns off
    lua.globals().E2E_CLICK(tg, "LeftButton")
    check(ns.db().settings.repairWarn is False, label, "toggle turns repairWarn off")
    tg2 = ns.ui.canvas.body.w["repairWarnToggle"]
    check(tg2.on is False, label, "toggle drawn off")

    # Joining a guild raid with setting off does NOT warn
    clear_output(lua)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(popups(lua)) == 0, label, "no warning when setting is off")

    # Setting false survives /reload (Core's SETTINGS whitelist)
    saved = serialize_db(lua)
    lua2, ns2 = new_rt(label, db=saved)
    login(lua2)
    check(ns2.db().settings.repairWarn is False, label, "repairWarn=false survives ADDON_LOADED whitelist")

    # Slash subcommand toggles on/off
    ns2.commands.repairwarn("on")
    check(ns2.db().settings.repairWarn is True, label, "slash repairwarn on")
    ns2.commands.repairwarn("off")
    check(ns2.db().settings.repairWarn is False, label, "slash repairwarn off")


def joined_popups(label, guild_map=GUILD_MAP_4_HALF, feed=True, **feed_kw):
    """Popups shown on joining a (mostly guild) raid group with damaged gear, for a given site feed."""
    lua, ns = new_rt(label, **feed_kw) if feed else harness.new(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    clear_output(lua)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=guild_map)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(warn_lines(lua) == [], label, "never a chat line", chat_lines(lua))
    return len(popups(lua))


def t_r6_only_a_scheduled_guild_raid_you_signed_up_for(label):
    """R6 (Ian, Dec 15, 2026: a guildmate got the warning in a non-guild raid): the warning needs a raid night on the site that
    is on now (1 h before its start to 4 h after its end) that the player is signed up for or on the roster of, on top of
    the group being mostly guildmates."""
    check(joined_popups(label) == 1, label, "signed up for the raid night on now: warns")
    check(joined_popups(label, signed_up=False, on_roster=True) == 1, label, "on the roster (a static raid): warns")
    check(joined_popups(label, signed_up=False) == 0, label, "a raid night on now but not signed up: no warning")
    check(joined_popups(label, feed=False) == 0, label, "no site raid list at all (a pug): no warning")
    check(joined_popups(label, start=T9 - 30000, end=T9 - 20000) == 0, label, "that night's raid ended hours ago: no warning")
    check(joined_popups(label, start=T9 + 5000, end=T9 + 15000) == 0, label, "the raid is over an hour away: no warning")
    check(joined_popups(label, start=T9 + 3000, end=T9 + 15000) == 1, label, "the raid starts within the hour: warns")
    check(joined_popups(label, cancelled=True) == 0, label, "a cancelled raid night: no warning")
    pug = {"player": "Example Guild", "raid1": "Example Guild", "raid2": "Other", "raid3": "Other", "raid4": "Other"}
    check(joined_popups(label, guild_map=pug) == 0, label, "signed up, but this group is a pug: no warning")


def t_r7_popup_only_exact_text(label):
    """R7: the popup says exactly "Your gear is not fully repaired", has one OK button and the chat line is gone."""
    lua, ns = new_rt(label)
    setup_env(lua, gear={5: (50, 100)})
    login(lua)
    check(ns.repairWarn.WARN_TEXT == "Your gear is not fully repaired", label, "text", ns.repairWarn.WARN_TEXT)
    clear_output(lua)
    setup_env(lua, gear={5: (50, 100)}, raid=RAID_GUILD_4, guild_map=GUILD_MAP_4_HALF)
    lua.globals().E2E_FIRE("GROUP_ROSTER_UPDATE")
    ps = popups(lua)
    check(len(ps) == 1, label, "one popup", ps)
    dlg = lua.globals().StaticPopupDialogs[ps[0]]
    check(dlg.text == "Your gear is not fully repaired", label, "exact popup text", dlg.text)
    check(dlg.button1 is not None and dlg.button2 is None, label, "one OK button")
    check(chat_lines(lua) == [] or all("repaired" not in m for m in chat_lines(lua)), label, "no chat message", chat_lines(lua))


TESTS = [
    t_r1_trigger_and_popup,
    t_r2_durability_rule,
    t_r3_guild_raid_detection,
    t_r4_once_per_join_and_reload,
    t_r5_setting_and_ui,
    t_r6_only_a_scheduled_guild_raid_you_signed_up_for,
    t_r7_popup_only_exact_text,
]


def main():
    for label in ("luajit", "lua51"):
        for fn in TESTS:
            fn(label)
        print("repair_warn %s: %d tests ok" % (label, len(TESTS)))


if __name__ == "__main__":
    main()
