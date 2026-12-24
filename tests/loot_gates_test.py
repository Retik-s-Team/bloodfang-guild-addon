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


def setup(label, ml=True, method="master", threshold=3, instance="Upper Blackrock Spire", map_id=229, feed_instance=None, **feed_kw):
    """The player in a 2-person raid group inside UBRS, master loot with the player (ml) or DruidDuo as the looter."""
    if feed_instance is not None:
        feed_kw["instance"] = feed_instance
    lua, ns = harness.new(label, t0=T9 + 60, feed_lua=make_feed(**feed_kw))
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("E2E_RAID = %s" % RAID)
    # E2E_ML_RAID = 1: the player (raid1) is the looter; otherwise raid member 2 (DruidDuo) is.
    lua.execute("E2E_LOOT_METHOD = '%s' E2E_ML_PARTY = %s E2E_ML_RAID = %d" % (method, "0" if ml else "nil", 1 if ml else 2))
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
    check(ns.ui.confirmShown(ns.ui.LOOT_DELETE_POPUP), label, "G5 asks first", ns.ui.confirmId())
    check(lua.globals().E2E_POPUP is None and lua.globals().StaticPopupDialogs[ns.ui.LOOT_DELETE_POPUP] is None, label, "G5 does not use StaticPopup")
    check(tuple(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] ~= nil, GuildaddonDB.outbox['loot:old1'] ~= nil end")()) == (True, True), label, "G5 still there before the confirm")
    cw = ns.ui.confirm.c.w
    body_txt = cw["body"].GetText(cw["body"])
    check(body_txt.startswith("Delete the loot list for Test, ") and body_txt.endswith("? It is removed from this computer and from the upload queue. Loot the site already has stays there."), label, "G5 confirm text", body_txt)
    check(cw["btn1"].label.GetText(cw["btn1"].label) == "Delete" and cw["btn2"].IsShown(cw["btn2"]), label, "G5 confirm dialog buttons")
    # Cancel keeps it.
    cw["btn2"].Click(cw["btn2"])
    check(not ns.ui.confirmShown(), label, "G5 cancel closes dialog")
    check(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] == nil end")() is False, label, "G5 cancel keeps the list")
    # Esc also cancels (keeps the list and leaves the addon window open).
    btn = ns.ui.canvas.body.w["hS2X"]
    btn.Click(btn)
    check(ns.ui.confirmShown(ns.ui.LOOT_DELETE_POPUP), label, "G5 reopens for Esc")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.confirmShown() and ns.ui.win.IsShown(ns.ui.win), label, "G5 Esc closes dialog only")
    check(lua.eval("function() return GuildaddonDB.loot.sessions['old1'] == nil end")() is False, label, "G5 Esc keeps the list")
    # Confirm removes the list and its upload, and leaves the other list and its upload alone.
    btn = ns.ui.canvas.body.w["hS2X"]
    btn.Click(btn)
    ns.ui.confirm.c.w["btn1"].Click(ns.ui.confirm.c.w["btn1"])
    check(not ns.ui.confirmShown(), label, "G5 confirm closes dialog")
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


def g8_below_threshold_enforced(label):
    """BLO-69 follow-up: never record, show, count or upload loot below the group's current threshold."""
    # Helper loot.belowThreshold: known number below qualityMin is true; at/above, nil, or secret is false.
    lua, ns = setup(label, threshold=3)
    res = list(lua.eval("""function(ns)
      local b = ns.loot.belowThreshold
      return b(0), b(1), b(2), b(3), b(4), b(5), b(nil)
    end""")(ns))
    check(res == [True, True, True, False, False, False, False], label, "G8 belowThreshold at Rare", res)
    lua.execute("GetLootThreshold = function() return 2 end")
    res2 = list(lua.eval("""function(ns)
      local b = ns.loot.belowThreshold
      return b(1), b(2), b(3), b(nil)
    end""")(ns))
    check(res2 == [True, False, False, False], label, "G8 belowThreshold at Uncommon", res2)
    # Secret quality value is treated as unknown (not below, and never errors).
    lua.execute("GetLootThreshold = function() return 3 end issecretvalue = function(v) return v == 2 end canaccessvalue = function(v) return v ~= 2 end")
    check(lua.eval("function(ns) return ns.loot.belowThreshold(2) end")(ns) is False, label, "G8 belowThreshold secret value")

    # (a) Threshold Rare, ML in scheduled guild raid: manual addRow of a green is refused and no row exists.
    lua, ns = setup(label, threshold=3)
    stock(lua)
    r1 = list(lua.eval("function(ns) local r, why = ns.loot.addRow({ item = 13361, name = 'Mighty Girdle', quality = 2 }) return r, why end")(ns))
    check(r1 == [None, "below-threshold"], label, "G8a direct addRow green refused", r1)
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G8a no session or row created", state(lua, ns))
    # Even without passing quality explicitly, a cached green item ID is refused.
    r2 = list(lua.eval("function(ns) local r, why = ns.loot.addRow({ item = 13361, name = 'Mighty Girdle' }) return r, why end")(ns))
    check(r2 == [None, "below-threshold"], label, "G8a cached green without explicit quality refused", r2)
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G8a still no session or row", state(lua, ns))
    # Manual "Add an item" UI path: shift-clicked green link (even if uncached!) shows below-threshold message, not gate error.
    lua.execute("E2E_ITEMS = {}")
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    add_btn = ns.ui.canvas.head.w["addRow"]
    add_btn.Click(add_btn)
    panel = ns.ui.lootPanel.c.w
    lua.globals().E2E_TYPE(panel["edItemBox"], link(13361, "Mighty Girdle", "1eff00"))
    panel["edSave"].Click(panel["edSave"])
    err_w = ns.ui.lootPanel.c.w["edErr"]
    err_txt = err_w.GetText(err_w) if err_w else None
    check(err_txt == "That item is below the loot threshold.", label, "G8a UI green link message", err_txt)
    check("Master loot" not in (err_txt or "") and "guild raid" not in (err_txt or ""), label, "G8a UI does not reuse gate text", err_txt)
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G8a UI green link adds no row", state(lua, ns))
    # Cached green added by bare item ID via UI is also refused with the threshold message.
    stock(lua)
    lua.globals().E2E_TYPE(ns.ui.lootPanel.c.w["edItemBox"], "13361")
    ns.ui.lootPanel.c.w["edSave"].Click(ns.ui.lootPanel.c.w["edSave"])
    err_w = ns.ui.lootPanel.c.w["edErr"]
    check(err_w and err_w.GetText(err_w) == "That item is below the loot threshold.", label, "G8a UI cached green ID refused")
    check(state(lua, ns) == [0, 0, 0, 0, False], label, "G8a UI cached green ID adds no row", state(lua, ns))
    # Changing the input to a Rare item clears the error, adds the row, and closes the dialog.
    lua.globals().E2E_TYPE(ns.ui.lootPanel.c.w["edItemBox"], "13360")
    ns.ui.lootPanel.c.w["edSave"].Click(ns.ui.lootPanel.c.w["edSave"])
    check(state(lua, ns)[1] == 1 and not ns.ui.lootPanel.IsShown(ns.ui.lootPanel), label, "G8a UI rare item succeeds after refusal", state(lua, ns))

    # (b) Green recorded while threshold was Uncommon is no longer shown/counted/uploaded after threshold raised to Rare,
    # and does not block sending (needs-winner).
    lua, ns = setup(label, threshold=2)
    stock(lua)
    fire(lua, "ENCOUNTER_START", 276, "Pyroguard Emberseer", 1, 10)
    fire(lua, "ENCOUNTER_END", 276, "Pyroguard Emberseer", 1, 10, 1)
    open_window(lua, [13359, 13361])
    # Epic is awarded; green stays undecided and still in the open loot window.
    fire(lua, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
    fire(lua, "LOOT_SLOT_CLEARED", 1)
    # While threshold is Uncommon (2), both rows are counted, green blocks review, and popupState sees the green.
    before = list(lua.eval("""function(ns)
      local rv = ns.loot.review()
      local ps = ns.loot.popupState()
      local u = ns.ml.undecided()
      return rv.total, rv.withWinner, rv.needsWinner, #u, ps ~= nil and #ps.items or 0
    end""")(ns))
    check(before == [2, 1, 1, 1, 1], label, "G8b at Uncommon both tracked", before)
    # Now raise threshold to Rare (3) and notify.
    lua.execute("GetLootThreshold = function() return 3 end")
    fire(lua, "PARTY_LOOT_METHOD_CHANGED")
    after = list(lua.eval("""function(ns)
      local rv = ns.loot.review()
      local ps = ns.loot.popupState()
      local u = ns.ml.undecided()
      local p = ns.loot.payload(ns.loot.current())
      local ids = {}
      for _, it in ipairs(p.items) do ids[#ids + 1] = it.item end
      return rv.total, rv.withWinner, rv.needsWinner, #rv.needs, #u, ps == nil, table.concat(ids, ",")
    end""")(ns))
    check(after == [1, 1, 0, 0, 0, True, "13359"], label, "G8b at Rare green hidden from review/ml/popup/payload", after)
    # Loot list UI: hides the green, All count is 1, Needs a decision count is 0.
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    shown_raid = " ".join(str(x) for x in lua.eval(SHOWN_TEXTS)(ns.ui.canvas.body).values())
    check("Crown of Tyranny" in shown_raid and "Mighty Girdle" not in shown_raid, label, "G8b Loot list hides green", shown_raid)
    f1_cnt = ns.ui.canvas.body.w["filter1"].cnt.GetText(ns.ui.canvas.body.w["filter1"].cnt)
    f2_cnt = ns.ui.canvas.body.w["filter2"].cnt.GetText(ns.ui.canvas.body.w["filter2"].cnt)
    check(f1_cnt == "1" and f2_cnt == "0", label, "G8b Loot filter counts exclude green", f1_cnt, f2_cnt)
    # Home tile count excludes the green.
    ns.ui.show("home", None)
    tile = ns.ui.canvas.body.w["tile2Text"].GetText(ns.ui.canvas.body.w["tile2Text"])
    check("1 item so far" in tile, label, "G8b Home tile excludes green", tile)
    # History saved list count excludes the green.
    ns.ui.show("loot", lua.table_from({"tab": "history"}))
    hist_cnt = ns.ui.canvas.body.w["hS1C"].GetText(ns.ui.canvas.body.w["hS1C"])
    check(hist_cnt == "1 item", label, "G8b History saved list excludes green", hist_cnt)
    # Mark ready to send succeeds (undecided green does NOT block with needs-winner) and uploads ONLY the epic.
    check(not ns.ui.lootSendBlocked(), label, "G8b UI send not blocked by hidden green")
    ok = lua.eval("function(ns) return ns.loot.markReady() end")(ns)
    check(ok is True, label, "G8b markReady succeeds", ok)
    uploaded_ids = list(lua.eval("""function(ns)
      local e = GuildaddonDB.outbox['loot:' .. ns.loot.current().id]
      local _, _, env = ns.decodeString(e.s)
      local out = {}
      for _, it in ipairs(env.p.items) do out[#out + 1] = it.item end
      return out
    end""")(ns).values())
    check(uploaded_ids == [13359], label, "G8b uploaded payload has only epic", uploaded_ids)
    # Saved data was kept (read-time filtering), and the hidden green was NOT falsely marked sentAt.
    green_sent = lua.eval("function(ns) for _, r in ipairs(ns.loot.current().rows) do if r.item == 13361 then return r.sentAt ~= nil end end return 'missing' end")(ns)
    check(green_sent is False, label, "G8b hidden green kept unsent", green_sent)
    # Lowering threshold back to Uncommon and reopening the same corpse reuses the green row without duplicating it.
    fire(lua, "LOOT_CLOSED")
    lua.execute("GetLootThreshold = function() return 2 end")
    open_window(lua, [13361])
    green_rows = lua.eval("function(ns) local n = 0 for _, r in ipairs(ns.loot.current().rows) do if r.item == 13361 then n = n + 1 end end return n end")(ns)
    check(green_rows == 1, label, "G8b LOOT_OPENED reuses existing green row when threshold lowered again", green_rows)
    fire(lua, "LOOT_CLOSED")
    # A session containing ONLY a decided green cannot be sent once threshold is raised to Rare.
    lua2, ns2 = setup(label, threshold=2)
    stock(lua2)
    open_window(lua2, [13361])
    fire(lua2, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13361, "Mighty Girdle", "1eff00"))
    fire(lua2, "LOOT_CLOSED")
    lua2.execute("GetLootThreshold = function() return 3 end")
    mr = list(lua2.eval("function(ns) return ns.loot.markReady() end")(ns2))
    check(mr == [None, "empty"] and state(lua2, ns2)[2] == 0, label, "G8b green-only session not sent at Rare", mr, state(lua2, ns2))

    # (c) Loot window still records items >= threshold at Rare and still records greens at Uncommon.
    lua3, ns3 = setup(label, threshold=3)
    stock(lua3)
    open_window(lua3, [13359, 13360, 13361])
    items3 = list(lua3.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t + 1] = r.item end return t end")(ns3).values())
    check(items3 == [13359, 13360], label, "G8c Rare threshold records epic+rare, skips green", items3)
    lua4, ns4 = setup(label, threshold=2)
    stock(lua4)
    open_window(lua4, [13361])
    items4 = list(lua4.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t + 1] = r.item end return t end")(ns4).values())
    check(items4 == [13361], label, "G8c Uncommon threshold still records green", items4)

    # (d) Manual add of an uncached item by ID does not default quality to 4 (keeps nil); link colour is used when present.
    lua5, ns5 = setup(label, threshold=3)
    lua5.execute("E2E_ITEMS = {}")
    ns5.ui.show("loot", lua5.table_from({"tab": "raid"}))
    ns5.ui.canvas.head.w["addRow"].Click(ns5.ui.canvas.head.w["addRow"])
    lua5.globals().E2E_TYPE(ns5.ui.lootPanel.c.w["edItemBox"], "99887")
    ns5.ui.lootPanel.c.w["edSave"].Click(ns5.ui.lootPanel.c.w["edSave"])
    row_q = lua5.eval("function(ns) local r = ns.loot.current().rows[1] return r.item, r.quality == nil, r.quality end")(ns5)
    check(list(row_q) == [99887, True, None], label, "G8d uncached item by ID keeps nil quality, not 4", list(row_q))
    # Once the client caches that ID as a green, read-time filtering hides it at threshold Rare.
    lua5.execute("E2E_ITEMS[99887] = { 'Late Cached Green', 2 }")
    check(lua5.eval("function(ns) return ns.loot.review().total end")(ns5) == 0, label, "G8d late-cached green is filtered out")
    # Shift-clicked link for an uncached Rare takes quality 3 from the link colour, not 4.
    ns5.ui.canvas.head.w["addRow"].Click(ns5.ui.canvas.head.w["addRow"])
    lua5.globals().E2E_TYPE(ns5.ui.lootPanel.c.w["edItemBox"], link(99886, "Uncached Rare", "0070dd"))
    ns5.ui.lootPanel.c.w["edSave"].Click(ns5.ui.lootPanel.c.w["edSave"])
    q_rare = lua5.eval("function(ns) local rs = ns.loot.current().rows return rs[#rs].item, rs[#rs].quality end")(ns5)
    check(list(q_rare) == [99886, 3], label, "G8d uncached link takes quality from colour", list(q_rare))


TESTS.append(g8_below_threshold_enforced)


def g9_barrow_deeps_instance_name_alias(label):
    """The Barrow Deeps and Barrow Deeps match in both directions for scheduled-raid checks; other instances stay strict."""
    for client_inst, feed_inst in [
        ("The Barrow Deeps", "Barrow Deeps"),
        ("The Barrow Deeps", "The Barrow Deeps"),
        ("Barrow Deeps", "The Barrow Deeps"),
    ]:
        lua, ns = setup(label, instance=client_inst, map_id=3052, feed_instance=feed_inst)
        stock(lua)
        # Gate passes, ml.group resolves the scheduled raid before any session starts.
        gate_res = list(lua.eval("function(ns) local ok, r, ev = ns.loot.gate() return ok, r and r.group, ev, ns.ml.group() end")(ns))
        check(gate_res == [True, 2, "ev-night", 2], label, "G9 gate & ml.group", client_inst, feed_inst, gate_res)
        # Opening the loot window starts the session, creates a row, and popupState returns the item.
        open_window(lua, [13359])
        res = list(lua.eval("""function(ns)
          local s = ns.loot.current()
          local ps = ns.loot.popupState()
          return s ~= nil, s and s.group, s and s.event, ns.loot.isRecording(s),
            s and #s.rows or 0, s and s.rows[1] and s.rows[1].item,
            ps ~= nil, ps and ps.item, ps and #ps.items or 0
        end""")(ns))
        check(res == [True, 2, "ev-night", True, 1, 13359, True, 13359, 1],
              label, "G9 session, row, and popupState", client_inst, feed_inst, res)
        # loot.matchRaid matches an unlinked session with this client instance name.
        matched = list(lua.eval("""function(ns)
          local s = ns.loot.current()
          s.group, s.event = nil, nil
          local ok = ns.loot.matchRaid(s)
          return ok, s.group, s.event
        end""")(ns))
        check(matched == [True, 2, "ev-night"], label, "G9 matchRaid", client_inst, feed_inst, matched)
        # Non-ML raider with toast enabled sees the loot toast in this instance.
        lua_r, ns_r = setup(label, ml=False, instance=client_inst, map_id=3052, feed_instance=feed_inst)
        lua_r.execute("GuildaddonDB.settings.toast = true")
        lua_r.eval("function(ns) ns.loot.onToast[#ns.loot.onToast + 1] = function(_, r) GOT = (GOT or 0) + 1 end end")(ns_r)
        stock(lua_r)
        fire(lua_r, "CHAT_MSG_LOOT", "DruidDuo receives loot: %s." % link(13359, "Crown of Tyranny", "a335ee"))
        check((lua_r.globals().GOT or 0) == 1, label, "G9 raider toast", client_inst, feed_inst)

    # Different instance: client Hyjal Summit with feed only The Barrow Deeps is still refused (no-event).
    for client_inst, map_id, feed_inst in [
        ("Hyjal Summit", 534, "The Barrow Deeps"),
        ("The Hyjal Summit", 9999, "Hyjal Summit"),
    ]:
        lua, ns = setup(label, instance=client_inst, map_id=map_id, feed_instance=feed_inst)
        stock(lua)
        ok, why = list(lua.eval("function(ns) return ns.loot.gate() end")(ns))[:2]
        check(ok is False and why == "no-event", label, "G9 different instance stays no-event", client_inst, feed_inst, ok, why)
        open_window(lua, [13359])
        check(state(lua, ns) == [0, 0, 0, 0, False], label, "G9 different instance records nothing", client_inst, feed_inst, state(lua, ns))
        check(lua.eval("function(ns) return ns.loot.popupState() end")(ns) is None, label, "G9 different instance no popup", client_inst, feed_inst)


TESTS.append(g9_barrow_deeps_instance_name_alias)


def main():
    for label in ("luajit", "lua51"):
        for fn in TESTS:
            fn(label)
    print("loot gate tests passed (%d x 2 runtimes)" % len(TESTS))


if __name__ == "__main__":
    main()
