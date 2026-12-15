"""Who records loot, which items, and the Delete button (Ian, Dec 15, 2026, after a pug raid on the test build).

G1  Not the master looter (group loot, or another player is the looter): no list, no rows, nothing to upload; Home and
    Loot say why.
G2  The master looter in a group that is not a scheduled guild raid (no site raid list, another instance, a night that is
    not on now, a cancelled night): the same, nothing recorded.
G3  The master looter in the raid instance of a scheduled guild raid night records, and the list can be sent.
G4  Only items at or above the group's loot threshold are recorded; an unreadable threshold means Rare; chat lines never add
    a row (greens and other raiders' loot were recorded from them).
G5  History > Delete asks first; confirming removes the list from the saved variables and its upload from the outbox.
G6  A raider with the loot toast on still sees loot in a guild raid (display only, nothing recorded or queued).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing  # noqa: E402

T9 = harness.T0
DUO_GUID = "Player-4395-00000088"
RAID = "{ { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }" % DUO_GUID


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def make_feed(instance="Upper Blackrock Spire", start=None, end=None, cancelled=False, with_raids=True):
    chars = [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE", "level": 60},
             {"guid": DUO_GUID, "name": "DruidDuo", "class": "DRUID", "level": 60}]
    secs = [signing.section("chars", "guild", T9, {"chars": chars})]
    if with_raids:
        raids = [{"group": 2, "name": "Guild raid", "instance": instance, "size": 10, "mode": "open", "kind": "one_off",
                  "oneOff": None, "nights": [],
                  "next": [{"event": "ev-night", "start": T9 - 600 if start is None else start,
                            "end": T9 + 7200 if end is None else end, "cancelled": cancelled}], "counts": {}}]
        secs.append(signing.section("raids", "guild", T9, {"raids": raids}))
    return golden.feed_lua(signing.feed(secs), fetched=T9)


def setup(label, ml=True, method="master", threshold=3, instance="Upper Blackrock Spire", map_id=229, **feed_kw):
    """The player in a 2-person raid group inside UBRS, master loot with the player (ml) or DruidDuo as the looter."""
    lua, ns = harness.new(label, t0=T9 + 60, feed_lua=make_feed(**feed_kw))
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("E2E_RAID = %s" % RAID)
    # E2E_ML_PARTY = 0: the player is the looter; otherwise raid member 2 is.
    lua.execute("E2E_LOOT_METHOD = '%s' E2E_ML_PARTY = %s E2E_ML_RAID = 2" % (method, "0" if ml else "nil"))
    lua.execute("GetLootThreshold = function() return %s end" % threshold)
    lua.execute("E2E_INSTANCE = { name = '%s', typ = 'raid', mapId = %d, max = 10 }" % (instance, map_id))
    return lua, ns


# Every text shown in a canvas body (a banner's lines included).
SHOWN_TEXTS = r"""function(body)
  local out = {}
  for _, w in pairs(body.w) do
    if w.IsVisible and w:IsVisible() then
      if w.GetText then out[#out + 1] = w:GetText() or "" end
      if w.label and w.label.GetText then out[#out + 1] = w.label:GetText() or "" end
      for _, k in ipairs({ "bold", "txt", "text", "title", "msg" }) do
        local v = rawget(w, k)
        if type(v) == "table" and v.GetText then out[#out + 1] = v:GetText() or "" end
      end
    end
  end
  return out
end"""


def fire(lua, event, *args):
    lua.globals().E2E_FIRE(event, *args)


def link(item, name, color):
    return "|cff%s|Hitem:%d::::::::60:::::|h[%s]|h|r" % (color, item, name)


EPIC = ("a335ee", 4)
RARE = ("0070dd", 3)
GREEN = ("1eff00", 2)
ITEMS = {13359: ("Crown of Tyranny", EPIC), 13360: ("Gift of the Elven Magi", RARE), 13361: ("Mighty Girdle", GREEN)}


def stock(lua):
    """ITEM info and a loot window holding one epic, one rare and one green."""
    lua.execute("E2E_ITEMS = { [13359] = { 'Crown of Tyranny', 4 }, [13360] = { 'Gift of the Elven Magi', 3 }, [13361] = { 'Mighty Girdle', 2 } }")


def open_window(lua, ids):
    parts = []
    for i in ids:
        name, (color, q) = ITEMS[i]
        parts.append("{ item = %d, name = %r, quality = %d, link = %r }" % (i, name, q, link(i, name, color)))
    lua.execute("E2E_LOOT = { %s }" % ", ".join(parts))
    fire(lua, "LOOT_OPENED")


def state(lua, ns):
    """(sessions, rows, outbox entries, waiting, recording)"""
    return list(lua.eval("""function(ns)
      local rows = 0
      for _, s in ipairs(ns.loot.sessions()) do rows = rows + #s.rows end
      local n = 0 for _ in pairs(GuildaddonDB.outbox) do n = n + 1 end
      return #ns.loot.sessions(), rows, n, ns.outbox.waiting(), ns.loot.current() ~= nil and ns.loot.isRecording() or false
    end""")(ns))


def play_raid_night(lua, ns):
    """A boss kill, a loot window with an epic, a rare and a green, the chat lines for them and for another raider's loot."""
    stock(lua)
    fire(lua, "ENCOUNTER_START", 276, "Pyroguard Emberseer", 1, 10)
    fire(lua, "ENCOUNTER_END", 276, "Pyroguard Emberseer", 1, 10, 1)
    open_window(lua, [13359, 13360, 13361])
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13361, "Mighty Girdle", "1eff00"))
    fire(lua, "LOOT_CLOSED")


def g1_not_master_looter(label):
    for kw, why in [({"ml": False}, "not the master looter"), ({"method": "group", "ml": False}, "Master loot")]:
        lua, ns = setup(label, **kw)
        play_raid_night(lua, ns)
        check(state(lua, ns) == [0, 0, 0, 0, False], label, "G1 nothing recorded or queued", kw, state(lua, ns))
        check(lua.eval("function(ns) return ns.loot.current() end")(ns) is None, label, "G1 no list", kw)
        check(not lua.eval("function(ns) return (ns.loot.gate()) end")(ns), label, "G1 gate closed", kw)
        text = lua.eval("function(ns) return (ns.loot.notRecordingWhy()) end")(ns)
        check(text and why in text, label, "G1 says why", kw, text)
        # Home and the Loot page say it is not recording and why.
        ns.ui.show("home", None)
        tile = ns.ui.canvas.body.w["tile2Text"].GetText(ns.ui.canvas.body.w["tile2Text"])
        check(tile.startswith("Not recording\n") and ("looter" in tile or "Master loot" in tile), label, "G1 Home tile", kw, tile)
        ns.ui.show("loot", lua.table_from({"tab": "raid"}))
        shown = " ".join(str(x) for x in lua.eval(SHOWN_TEXTS)(ns.ui.canvas.body).values())
        check("Not recording yet" in shown and ("not the master looter" in shown or "Master loot is off" in shown),
              label, "G1 Loot page banner says why", kw, shown[:300])


def g2_not_a_guild_raid(label):
    cases = [("no site raid list", dict(with_raids=False)),
             ("another instance on the night", dict(instance="Molten Core")),
             ("the night ended hours ago", dict(start=T9 - 30000, end=T9 - 20000)),
             ("the night is over an hour away", dict(start=T9 + 6000, end=T9 + 20000)),
             ("the night is cancelled", dict(cancelled=True))]
    for what, kw in cases:
        lua, ns = setup(label, **kw)
        play_raid_night(lua, ns)
        check(state(lua, ns) == [0, 0, 0, 0, False], label, "G2 nothing recorded or queued:", what, state(lua, ns))
        ok, why = list(lua.eval("function(ns) return ns.loot.gate() end")(ns))[:2]
        check(not ok and why == "no-event", label, "G2 gate says no-event:", what, ok, why)
        check(lua.eval("function(ns) return (ns.loot.start(true)) end")(ns) is None, label, "G2 even a manual start is refused:", what)
        text = lua.eval("function(ns) return (ns.loot.notRecordingWhy()) end")(ns)
        check(text and "isn't a scheduled guild raid" in text, label, "G2 says why:", what, text)
    # Outside any raid instance: nothing either, and no reason to give.
    lua, ns = setup(label)
    harness.leave_instance(lua)
    play_raid_night(lua, ns)
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G2 open world", state(lua, ns))


def g3_master_looter_in_guild_raid(label):
    lua, ns = setup(label)
    play_raid_night(lua, ns)
    rows = lua.eval("""function(ns)
      local s = ns.loot.current()
      local t = {}
      for _, r in ipairs(s.rows) do t[#t + 1] = r.item .. ':' .. tostring(r.boss) .. ':' .. tostring(r.winner ~= nil) end
      return s.group, s.event, ns.loot.isRecording(s), s.bosses, table.concat(t, ',')
    end""")(ns)
    check(list(rows) == [2, "ev-night", True, 1, "13359:Pyroguard Emberseer:true,13360:Pyroguard Emberseer:false"], label, "G3 recorded", list(rows))
    # Giving the rare to DruidDuo and sending: the list is queued for upload.
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13360, "Gift of the Elven Magi", "0070dd"))
    ok = lua.eval("function(ns) return ns.loot.markReady() end")(ns)
    check(ok is True and state(lua, ns)[2:4] == [1, 1], label, "G3 queued for upload", ok, state(lua, ns))
    text = lua.eval("function(ns) return (ns.loot.notRecordingWhy()) end")(ns)
    check(text is None, label, "G3 nothing to explain while recording", text)
    # The raid leaves and the list stays; a pug afterwards (other looter) adds nothing to it.
    lua.execute("E2E_ML_PARTY = nil E2E_ML_RAID = 2")
    before = state(lua, ns)
    open_window(lua, [13359])
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
    check(state(lua, ns)[:3] == before[:3] and not state(lua, ns)[4], label, "G3 another looter: the list is not added to", state(lua, ns))


def g4_threshold(label):
    # Threshold Rare: the epic and the rare, not the green.
    lua, ns = setup(label, threshold=3)
    play_raid_night(lua, ns)
    items = list(lua.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t + 1] = r.item end return t end")(ns).values())
    check(items == [13359, 13360], label, "G4 threshold Rare: no green", items)
    # Threshold Uncommon: the green is in the loot window, so it is recorded (the group chose it), still not from chat lines.
    lua, ns = setup(label, threshold=2)
    stock(lua)
    open_window(lua, [13361])
    n = lua.eval("function(ns) return #ns.loot.current().rows end")(ns)
    check(n == 1, label, "G4 threshold Uncommon records a green from the loot window", n)
    # Epic threshold: the rare is not recorded.
    lua, ns = setup(label, threshold=4)
    stock(lua)
    open_window(lua, [13359, 13360, 13361])
    items = list(lua.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t + 1] = r.item end return t end")(ns).values())
    check(items == [13359], label, "G4 threshold Epic", items)
    # An unreadable threshold (no API, nothing, or a secret number) falls back to Rare: no greens.
    for what, src in [("no API", "GetLootThreshold = nil C_PartyInfo = nil"),
                      ("nil", "GetLootThreshold = function() return nil end"),
                      ("secret", "issecretvalue = function(v) return v == 2 end canaccessvalue = function(v) return v ~= 2 end GetLootThreshold = function() return 2 end"),
                      ("C_PartyInfo returns nothing", "C_PartyInfo = { GetLootThreshold = function() return nil end } GetLootThreshold = function() return 3 end")]:
        lua, ns = setup(label, threshold=2)
        lua.execute(src)
        stock(lua)
        open_window(lua, [13359, 13360, 13361])
        items = list(lua.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t + 1] = r.item end return t end")(ns).values())
        want = [13359, 13360]
        check(items == want, label, "G4 unreadable threshold (%s) means Rare" % what, items)
    # Chat lines never add a row, whatever the quality, and only complete one the loot window made.
    lua, ns = setup(label, threshold=2)
    stock(lua)
    fire(lua, "ENCOUNTER_END", 276, "Pyroguard Emberseer", 1, 10, 1)
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13361, "Mighty Girdle", "1eff00"))
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
    fire(lua, "CHAT_MSG_LOOT", "You receive loot: %s." % link(13360, "Gift of the Elven Magi", "0070dd"))
    check(lua.eval("function(ns) return #ns.loot.current().rows end")(ns) == 0, label, "G4 chat lines add no rows")
    open_window(lua, [13359])
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
    r = list(lua.eval("function(ns) local rs = ns.loot.current().rows return #rs, rs[1].wname end")(ns))
    check(r == [1, "DruidDuo"], label, "G4 a chat line completes the window's row", r)


def g5_delete(label):
    lua, ns = setup(label)
    play_raid_night(lua, ns)
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13360, "Gift of the Elven Magi", "0070dd"))
    check(lua.eval("function(ns) return ns.loot.markReady() end")(ns) is True, label, "G5 setup: queued")
    sid = lua.eval("function(ns) return ns.loot.current().id end")(ns)
    check(state(lua, ns)[:4] == [1, 2, 1, 1], label, "G5 before", state(lua, ns))
    # An older list (a test raid) beside it.
    lua.execute("""GuildaddonDB.loot.sessions['old1'] = { id = 'old1', instance = 'Ragefire Chasm', raid = 'Test', startedAt = %d, rows = { { k = 'a', item = 1, name = 'x', at = %d, ed = %d, winner = E2E_GUID } }, bosses = 1 }""" % (T9 - 90000, T9 - 90000, T9 - 90000))
    lua.execute("GuildaddonDB.outbox['loot:old1'] = { type = 'loot', s = '!BF:loot:v2:x', t = GetServerTime(), state = 'Pending' }")
    ns.ui.show("loot", lua.table_from({"tab": "history"}))
    w = ns.ui.canvas.body.w
    check(w["hS1X"] is not None and w["hS2X"] is not None, label, "G5 a Delete button on each saved list")
    btn = w["hS2X"]
    check(btn.label.GetText(btn.label) == "Delete", label, "G5 Delete button on each saved list", btn.label.GetText(btn.label))
    lua.execute("E2E_POPUP = nil")
    btn.Click(btn)
    check(lua.globals().E2E_POPUP == ns.ui.LOOT_DELETE_POPUP, label, "G5 asks first", lua.globals().E2E_POPUP)
    check(tuple(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] ~= nil, GuildaddonDB.outbox['loot:old1'] ~= nil end")()) == (True, True), label, "G5 still there before the confirm")
    dlg = lua.globals().StaticPopupDialogs[ns.ui.LOOT_DELETE_POPUP]
    check(dlg.button1 == "Delete" and dlg.button2 is not None, label, "G5 confirm popup buttons")
    # Cancel keeps it.
    lua.eval("function(d) d.OnCancel() end")(dlg)
    lua.eval("function(d) d.OnAccept() end")(dlg)  # nothing pending after a cancel: it deletes nothing
    check(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] == nil end")() is False, label, "G5 cancel keeps the list")
    # Confirm removes the list and its upload, and leaves the other list and its upload alone.
    btn = ns.ui.canvas.body.w["hS2X"]
    btn.Click(btn)
    lua.eval("function(d) d.OnAccept() end")(lua.globals().StaticPopupDialogs[ns.ui.LOOT_DELETE_POPUP])
    left = list(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] == nil, GuildaddonDB.outbox['loot:old1'] == nil, GuildaddonDB.loot.sessions[%r] ~= nil, GuildaddonDB.outbox['loot:' .. %r] ~= nil end" % (sid, sid))())
    check(left == [True, True, True, True], label, "G5 deleted the list and its outbox entry only", left)
    errs = list(ns.ui.errors.values())
    check(not errs, label, "G5 no UI errors", errs)
    # The model call: the current list, its outbox entry; an unknown id.
    r = list(lua.eval("function(ns, id) local a = ns.loot.deleteSession(id) local b, why = ns.loot.deleteSession(id) return a, b, why, ns.loot.current(), GuildaddonDB.outbox['loot:' .. id] end")(ns, sid))
    check(r == [True, None, "none", None, None], label, "G5 deleteSession", r)
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G5 nothing left to upload", state(lua, ns))


def g6_raider_toast_is_display_only(label):
    """A raider who turned the toast on still sees loot in a guild raid, but nothing is recorded or queued; in a pug, not even that."""
    for kw, want in [({}, 1), ({"instance": "Molten Core"}, 0)]:
        lua, ns = setup(label, ml=False, **kw)
        lua.execute("GuildaddonDB.settings.toast = true")
        got = lua.eval("function(ns) ns.loot.onToast[#ns.loot.onToast + 1] = function(_, r) GOT = (GOT or 0) + 1 GOTR = r end return true end")(ns)
        stock(lua)
        fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
        n = lua.globals().GOT or 0
        check(n == want, label, "G6 toast shown", kw, n)
        check(state(lua, ns) == [0, 0, 0, 0, False], label, "G6 nothing recorded or queued", kw, state(lua, ns))
        if want:
            check(lua.globals().GOTR.wname == "DruidDuo" and lua.globals().GOTR.display is True, label, "G6 toast carries the winner")


TESTS = [g1_not_master_looter, g2_not_a_guild_raid, g3_master_looter_in_guild_raid, g4_threshold, g5_delete,
         g6_raider_toast_is_display_only]


def g7_client_name_differs_from_site_name(label):
    # The client names map 229 "Blackrock Spire", the site's raid says "Upper Blackrock Spire": the map's own name is used.
    lua, ns = setup(label, instance="Blackrock Spire")
    play_raid_night(lua, ns)
    st = state(lua, ns)
    check(st[0] == 1 and st[1] == 2 and st[4] is True, label, "G7 recorded under the site's raid name", st)


TESTS.append(g7_client_name_differs_from_site_name)


def main():
    for label in ("luajit", "lua51"):
        for fn in TESTS:
            fn(label)
    print("loot gate tests passed (%d x 2 runtimes)" % len(TESTS))


if __name__ == "__main__":
    main()
