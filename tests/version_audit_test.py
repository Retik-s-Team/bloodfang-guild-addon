"""Addon version audit tests (approved mockups 01 & 02). Both runtimes (LuaJIT and Lua 5.1).

R1  Version parsing & numeric comparison: component-by-component numeric compare (0.3.10 > 0.3.9, 0.10.0 > 0.3.7,
    1.0.0 > 0.99.99), handles -rfc-test suffix, rejects malformed/empty/secret inputs.
R2  Newest version seen in the guild: seeded from own ns.version, updated by guild VER messages and raid/party
    audit messages (VAQ/VAR), ignores older or malformed strings, persists in SavedVariables across /reload.
R3  Classification & sorting: No response first, then Out of date (older than newest guild version), then Up to date;
    alphabetical within each group; older pre-feature addons sending only guild VER still show as No response in raid.
R4  Raid/party message flow & rate safety: VAQ triggers jittered VAR reply; VAR/VAQ update list live during the
    response window; early completion when everyone responds; non-responders stay Checking... until window expires,
    then become No response; join announcement on GROUP_ROSTER_UPDATE; cooldown prevents spam; WoW Forever surnames
    and cross-realm -Realm senders match cleanly; secret values never error.
R5  Slash command `<cmd> audit`: prints mockup 02 header, per-raider lines in sorted order with exact colors and
    class-colored names, and totals line; works in raid, 5-man party, and solo without permission restrictions.
R6  Window UI (Raids & Signups > Addon versions tab): mockup 01 tabs, dynamic subtitle, no feed freshness chip,
    summary line & counts, Check again button with sync icon, two-column split (ceil(N/2) left), headers, row tints
    (red/amber 0.07 alpha), gold YOU chip, em-dash for no response, footer legend & checked time & command hint,
    live updates, 40-player raid scrolling, solo banner, layout non-overlap, 940x640 size, zero UI errors.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness  # noqa: E402


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def new_rt(label, version="0.3.7", me_name="Kaelthys", me_class="MAGE", db=None):
    lua, ns = harness.new(label, db=db)
    lua.eval("function(ns, v, nm, cl) ns.version = v E2E_NAME = nm UnitFullName = function() return nm, 'Testrealm' end UnitClass = function(u) if u == nil or u == 'player' then return cl, cl end local i = type(u) == 'string' and tonumber(u:match('^raid(%d+)$')) if i and E2E_RAID and E2E_RAID[i] then return E2E_RAID[i][2], E2E_RAID[i][2] end local p = type(u) == 'string' and tonumber(u:match('^party(%d+)$')) if p and E2E_PARTY and E2E_PARTY[p] then return E2E_PARTY[p][2], E2E_PARTY[p][2] end end end")(ns, version, me_name, me_class)
    harness.login(lua)
    lua.globals().E2E_ADVANCE(20)
    lua.execute("E2E_SENT = {} printed = {}")
    return lua, ns


# Sample 20-player raid matching the mockup structure (neutral fantasy test names).
SAMPLE_RAID = [
    ("Grimtusk", "WARRIOR", "Player-1-0001"),
    ("Brakka", "WARRIOR", "Player-1-0002"),
    ("Doru", "DRUID", "Player-1-0003"),
    ("Vexmora", "SHAMAN", "Player-1-0004"),
    ("Shalea", "PRIEST", "Player-1-0005"),
    ("Nightroot", "DRUID", "Player-1-0006"),
    ("Imzara", "SHAMAN", "Player-1-0007"),
    ("Morgrim", "WARRIOR", "Player-1-0008"),
    ("Zulvek", "ROGUE", "Player-1-0009"),
    ("Drezzik", "ROGUE", "Player-1-0010"),
    ("Ulgar", "SHAMAN", "Player-1-0011"),
    ("Rokhan", "WARRIOR", "Player-1-0012"),
    ("Kaelthys", "MAGE", harness.GUID),
    ("Thandris", "WARLOCK", "Player-1-0014"),
    ("Oshka", "HUNTER", "Player-1-0015"),
    ("Saelith", "MAGE", "Player-1-0016"),
    ("Korvash", "WARLOCK", "Player-1-0017"),
    ("Tavra", "HUNTER", "Player-1-0018"),
    ("Velka", "PRIEST", "Player-1-0019"),
    ("Ashvane", "MAGE", "Player-1-0020"),
]

SAMPLE_VERSIONS = {
    "Grimtusk": "0.3.7", "Brakka": "0.3.7", "Doru": "0.3.6", "Vexmora": "0.3.7",
    "Shalea": None, "Nightroot": "0.3.7", "Imzara": "0.3.7", "Morgrim": "0.3.7",
    "Zulvek": "0.3.5", "Drezzik": "0.3.7", "Ulgar": "0.3.7", "Rokhan": None,
    "Kaelthys": "0.3.7", "Thandris": "0.3.7", "Oshka": "0.3.6", "Saelith": "0.3.7",
    "Korvash": None, "Tavra": "0.3.7", "Velka": "0.3.7", "Ashvane": "0.3.7",
}


def set_raid(lua, members):
    rows = lua.table_from([lua.table_from([n, c, g, 0, False]) for n, c, g in members])
    lua.eval("function(r) E2E_PARTY = nil E2E_RAID = r E2E_FIRE('GROUP_ROSTER_UPDATE') end")(rows)


def set_party(lua, members):
    rows = lua.table_from([lua.table_from([n, c, g]) for n, c, g in members])
    lua.eval("function(p) E2E_RAID = nil E2E_PARTY = p E2E_FIRE('GROUP_ROSTER_UPDATE') end")(rows)


def set_solo(lua):
    lua.execute("E2E_RAID = nil E2E_PARTY = nil E2E_FIRE('GROUP_ROSTER_UPDATE')")


def sent_msgs(lua):
    return [(m.channel, m.msg) for m in lua.globals().E2E_SENT.values()]


def printed_lines(lua):
    return list(lua.globals().printed.values())


def rect(lua, obj):
    return tuple(lua.globals().E2E_RECT(obj))


def rects_overlap(a, b):
    return (a[0] < b[0] + b[2] - 0.5 and b[0] < a[0] + a[2] - 0.5
            and a[1] < b[1] + b[3] - 0.5 and b[1] < a[1] + a[3] - 0.5)


def test_version_compare(label):
    lua, ns = new_rt(label)
    va = ns.versionAudit
    # Numeric component comparisons (not lexicographic string compare)
    check(va.compareVersions("0.3.10", "0.3.9") == 1, label, "0.3.10 > 0.3.9")
    check(va.compareVersions("0.3.9", "0.3.10") == -1, label, "0.3.9 < 0.3.10")
    check(va.compareVersions("0.10.0", "0.3.7") == 1, label, "0.10.0 > 0.3.7")
    check(va.compareVersions("1.0.0", "0.99.99") == 1, label, "1.0.0 > 0.99.99")
    check(va.compareVersions("0.3.7", "0.3.7") == 0, label, "equal")
    check(va.compareVersions("1.2", "1.2.0") == 0, label, "trailing zero equal")
    check(va.compareVersions("0.3.7-rfc-test", "0.3.7") == 0, label, "test suffix equal")
    check(va.compareVersions("0.3.8-rfc-test", "0.3.7") == 1, label, "test suffix newer")
    # Invalid versions rejected
    for bad in ("", "abc", "1", "0..7", ".0.7", "0.3.", "0.3.7foo", "99999.0.0", "1.2.3.4.5", None):
        check(va.parseVersion(bad) is None, label, "reject bad version", repr(bad))
        check(va.compareVersions(bad, "0.3.7") is None, label, "compare rejects bad", repr(bad))


def test_newest_tracking_and_persistence(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    check(va.newestVersion() == "0.3.7", label, "seeded from own ns.version")
    # Guild VER with older version does not downgrade
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.5", "GUILD", "Doru-Testrealm")
    check(va.newestVersion() == "0.3.7", label, "older guild VER ignored")
    # Guild VER with newer version updates newest (numerically: 0.3.10 > 0.3.7)
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.10", "GUILD", "Ashvane-Testrealm")
    check(va.newestVersion() == "0.3.10", label, "newer guild VER updates newest", va.newestVersion())
    # Malformed guild VER ignored
    lua.globals().E2E_DELIVER(ns.prefix, "VER:notaversion", "GUILD", "Doru-Testrealm")
    check(va.newestVersion() == "0.3.10", label, "malformed guild VER ignored")
    # Persisted in SavedVariables
    check(ns.db().versionAudit.newest == "0.3.10", label, "persisted in db().versionAudit.newest")

    # Reload with saved newest = 0.3.10 while still running 0.3.7 -> remembers 0.3.10
    lua2, ns2 = new_rt(label, version="0.3.7", db="{ chars = {}, outbox = {}, settings = {}, versionAudit = { newest = '0.3.10' } }")
    check(ns2.versionAudit.newestVersion() == "0.3.10", label, "persisted across reload")
    # Own row classifies as Out of date when newest is newer than ns.version
    check(ns2.versionAudit.classify("0.3.7", "0.3.10", False) == "old", label, "own older version is old")

    # Reload after upgrading own addon to 0.4.0 -> raises newest to 0.4.0
    lua3, ns3 = new_rt(label, version="0.4.0", db="{ chars = {}, outbox = {}, settings = {}, versionAudit = { newest = '0.3.10' } }")
    check(ns3.versionAudit.newestVersion() == "0.4.0", label, "upgraded own version raises newest")


def test_classification_sorting_and_older_addons(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    # Older pre-feature addon announces guild VER:0.3.6, but does NOT answer raid VAQ -> still No response in raid!
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.6", "GUILD", "Korvash-Testrealm")
    set_raid(lua, SAMPLE_RAID)
    lua.globals().E2E_ADVANCE(20)
    lua.execute("E2E_SENT = {}")

    # Trigger audit check
    waiting = va.startCheck(lua.table_from({"force": True}))
    check(waiting is True, label, "starts async check")
    sent = sent_msgs(lua)
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent), label, "sent VAQ on RAID", sent)

    # During response window: non-responders are pending (Checking...), self is already Up to date
    mid = va.snapshot()
    check(mid.checking is True, label, "checking during response window")
    check(mid.counts.ok == 1 and mid.counts.pending == 19 and mid.counts.none == 0, label, "mid counts", dict(mid.counts))

    # Deliver replies matching mockup 01
    for name, ver in SAMPLE_VERSIONS.items():
        if name != "Kaelthys" and ver is not None:
            lua.globals().E2E_DELIVER(ns.prefix, "VAR:" + ver, "RAID", name + "-Testrealm")

    # Before window expires, the 3 non-responders are still pending
    mid2 = va.snapshot()
    check(mid2.checking is True and mid2.counts.pending == 3 and mid2.counts.none == 0, label, "still waiting for 3")
    check(mid2.counts.old == 3 and mid2.counts.ok == 14, label, "live update of replies during window")

    # Advance past response window -> 3 non-responders become No response (including Korvash who only sent guild VER)
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 0.1)
    done = va.snapshot()
    check(done.checking is False, label, "check completed")
    check(done.checkedAt is not None, label, "checkedAt recorded")
    check(done.counts.total == 20 and done.counts.none == 3 and done.counts.old == 3 and done.counts.ok == 14, label, "final counts", dict(done.counts))

    rows = list(done.rows.values())
    names_and_status = [(r.name, r.status, r.version) for r in rows]
    want = [
        ("Korvash", "none", None), ("Rokhan", "none", None), ("Shalea", "none", None),
        ("Doru", "old", "0.3.6"), ("Oshka", "old", "0.3.6"), ("Zulvek", "old", "0.3.5"),
        ("Ashvane", "ok", "0.3.7"), ("Brakka", "ok", "0.3.7"), ("Drezzik", "ok", "0.3.7"),
        ("Grimtusk", "ok", "0.3.7"), ("Imzara", "ok", "0.3.7"), ("Kaelthys", "ok", "0.3.7"),
        ("Morgrim", "ok", "0.3.7"), ("Nightroot", "ok", "0.3.7"), ("Saelith", "ok", "0.3.7"),
        ("Tavra", "ok", "0.3.7"), ("Thandris", "ok", "0.3.7"), ("Ulgar", "ok", "0.3.7"),
        ("Velka", "ok", "0.3.7"), ("Vexmora", "ok", "0.3.7"),
    ]
    check(names_and_status == want, label, "exact sort and classification", names_and_status)


def test_comms_reply_rate_limit_early_done_and_surnames(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    # Joining a raid schedules a join VAR announcement
    raid3 = [("Kaelthys", "MAGE", harness.GUID), ("Doru", "DRUID", "Player-1-0003"), ("Velka Ironbrow", "PRIEST", "Player-1-0019")]
    set_raid(lua, raid3)
    lua.globals().E2E_ADVANCE(4)
    sent = sent_msgs(lua)
    check(any(ch == "RAID" and msg == "VAR:0.3.7" for ch, msg in sent), label, "announced VAR on group join", sent)

    # Incoming VAQ triggers a jittered VAR reply, coalesced / rate-limited across burst VAQs
    lua.execute("E2E_SENT = {}")
    lua.globals().E2E_DELIVER(ns.prefix, "VAQ:0.3.8", "RAID", "Doru-Testrealm")
    lua.globals().E2E_DELIVER(ns.prefix, "VAQ:0.3.8", "RAID", "Velka Ironbrow-Testrealm")
    # VAQ also updated newest version seen in the guild to 0.3.8 and recorded senders' versions!
    check(va.newestVersion() == "0.3.8", label, "VAQ updates newest version seen")
    lua.globals().E2E_ADVANCE(1.5)
    replies = [m for ch, m in sent_msgs(lua) if ch == "RAID" and m.startswith("VAR:")]
    check(len(replies) == 1 and replies[0] == "VAR:0.3.7", label, "coalesced single VAR reply", replies)

    # Early completion: when all raiders respond before RESPONSE_WINDOW, check finishes immediately
    lua.globals().E2E_ADVANCE(5)
    lua.execute("E2E_SENT = {}")
    completed = []
    va.startCheck(lua.table_from({"force": True, "onComplete": lambda snap: completed.append(snap)}))
    check(va.isChecking() is True, label, "waiting for 2 raiders")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.8", "RAID", "Doru-Testrealm")
    check(va.isChecking() is True and len(completed) == 0, label, "still waiting for 1 raider")
    # WoW Forever surname fallback: raid roster has "Velka Ironbrow", sender is "Velka-Testrealm"
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "RAID", "Velka-Testrealm")
    check(va.isChecking() is False and len(completed) == 1, label, "finished early once all responded")
    snap = completed[0]
    by_name = {r.name: (r.status, r.version) for r in snap.rows.values()}
    check(by_name["Doru"] == ("ok", "0.3.8"), label, "Doru ok at 0.3.8", by_name)
    check(by_name["Velka Ironbrow"] == ("old", "0.3.7"), label, "surname matched", by_name)
    check(by_name["Kaelthys"] == ("old", "0.3.7"), label, "self out of date vs 0.3.8", by_name)

    # Secret values on CHAT_MSG_ADDON never error
    lua.execute("issecretvalue = function(v) return v == 'SECRET_VAL' end")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:SECRET_VAL", "RAID", "SECRET_VAL")
    lua.globals().E2E_DELIVER(ns.prefix, "SECRET_VAL", "RAID", "Doru-Testrealm")
    lua.execute("issecretvalue = nil")


def test_slash_command_raid_party_and_solo(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit

    # Solo: prints immediately without waiting or sending addon messages
    lua.execute("printed = {} E2E_SENT = {}")
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('audit') end")()
    lines = printed_lines(lua)
    check(len(lines) == 1 and "aren't in a raid or party" in lines[0] and "0.3.7" in lines[0], label, "solo slash output", lines)
    check(len(sent_msgs(lua)) == 0, label, "no addon messages when solo")

    # 5-man party: queries PARTY channel and formats "in your party"
    set_party(lua, [("Doru", "DRUID", "Player-1-0003"), ("Korvash", "WARLOCK", "Player-1-0017")])
    lua.globals().E2E_ADVANCE(20)
    lua.execute("printed = {} E2E_SENT = {}")
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('audit') end")()
    check(any(ch == "PARTY" and msg == "VAQ:0.3.7" for ch, msg in sent_msgs(lua)), label, "VAQ on PARTY")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.6", "PARTY", "Doru-Testrealm")
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 0.1)
    plines = printed_lines(lua)
    check(any("Addon versions in your party (3 players) · newest seen in the guild: 0.3.7" in l for l in plines), label, "party header", plines)
    check(any("|cffff5a4fNo response|r · |cff8788eeKorvash|r" in l for l in plines), label, "party no response line", plines)
    check(any("|cfff5b52eOut of date|r · |cffff7c0aDoru|r · |cfff5b52e0.3.6|r" in l for l in plines), label, "party out of date line", plines)
    check(any("|cffcfc8bbUp to date|r · |cff3fc7ebKaelthys|r · |cffa39b8d0.3.7|r" in l for l in plines), label, "party up to date line", plines)
    check(any("|cffff5a4f1 no response|r · |cfff5b52e1 out of date|r · |cffa39b8d1 up to date|r" in l for l in plines), label, "party totals", plines)

    # Full 20-player raid: exact mockup 02 prefix, order, colors, totals
    set_raid(lua, SAMPLE_RAID)
    lua.globals().E2E_ADVANCE(20)
    lua.execute("printed = {} E2E_SENT = {}")
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('audit') end")()
    check(len(printed_lines(lua)) == 1 and "Checking addon versions in your raid" in printed_lines(lua)[0], label, "checking notice")
    for name, ver in SAMPLE_VERSIONS.items():
        if name != "Kaelthys" and ver is not None:
            lua.globals().E2E_DELIVER(ns.prefix, "VAR:" + ver, "RAID", name + "-Testrealm")
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 0.1)
    rlines = printed_lines(lua)
    # 1 checking line + 1 header + 20 raider lines + 1 totals line = 23
    check(len(rlines) == 23, label, "expected 23 lines total", len(rlines))
    prefix = "|cff4fc3f7Guildaddon|r "
    check(rlines[1] == prefix + "Addon versions in your raid (20 players) · newest seen in the guild: 0.3.7", label, "raid header", rlines[1])
    check(rlines[2] == prefix + "|cffff5a4fNo response|r · |cff8788eeKorvash|r", label, "first row Korvash", rlines[2])
    check(rlines[5] == prefix + "|cfff5b52eOut of date|r · |cffff7c0aDoru|r · |cfff5b52e0.3.6|r", label, "fourth row Doru", rlines[5])
    check(rlines[8] == prefix + "|cffcfc8bbUp to date|r · |cff3fc7ebAshvane|r · |cffa39b8d0.3.7|r", label, "seventh row Ashvane", rlines[8])
    check(rlines[22] == prefix + "|cffff5a4f3 no response|r · |cfff5b52e3 out of date|r · |cffa39b8d14 up to date|r", label, "totals line", rlines[22])

    # Help text mentions audit
    lua.execute("printed = {}")
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('help') end")()
    check("/ga audit" in printed_lines(lua)[-1], label, "help includes audit", printed_lines(lua)[-1])


def test_window_ui(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    ns.ui.show("raids")
    head = ns.ui.canvas.head.w
    body = ns.ui.canvas.body.w

    # 3 tabs on Raids & Signups: Raids, My signups, Addon versions
    tab_labels = [head["tab%d" % i].GetText(head["tab%d" % i]) for i in (1, 2, 3)]
    check(tab_labels == ["Raids", "My signups", "Addon versions"], label, "tab labels", tab_labels)

    # Click Addon versions while solo -> info banner, disabled Check again button, solo subtitle
    head["tab3Hit"].Click(head["tab3Hit"])
    check(ns.ui.pst.raids.tab == "versions", label, "switched to versions tab")
    check(head["sub"].GetText(head["sub"]) == "Join a raid or party to check addon versions", label, "solo subtitle")
    check(head["fresh"] is None or not head["fresh"].IsVisible(head["fresh"]), label, "no feed freshness chip on versions tab")
    check(body["vaSolo"] is not None and body["vaSolo"].IsVisible(body["vaSolo"]), label, "solo info banner shown")
    check(body["vaCheck"].IsEnabled(body["vaCheck"]) is False, label, "Check again disabled when solo")
    check(len(list(ns.ui.errors.values())) == 0, label, "no UI errors solo", list(ns.ui.errors.values()))

    # Join 20-player raid and click Addon versions tab -> triggers check & renders mockup 01
    set_raid(lua, SAMPLE_RAID)
    lua.globals().E2E_ADVANCE(20)
    lua.execute("E2E_SENT = {}")
    head["tab1Hit"].Click(head["tab1Hit"])
    head["tab3Hit"].Click(head["tab3Hit"])
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent_msgs(lua)), label, "opening tab triggers VAQ")
    check(head["sub"].GetText(head["sub"]) == "Addon versions of the 20 players in your raid", label, "raid subtitle")
    check(body["vaCheck"].IsEnabled(body["vaCheck"]) is True, label, "Check again enabled in raid")
    check(body["vaCheck"].ic is not None and body["vaCheck"].ic.IsVisible(body["vaCheck"].ic), label, "Check again has sync icon")
    # While checking, non-responders show Checking... and no red background yet
    check(body["vc1r1S"].GetText(body["vc1r1S"]) == "Checking...", label, "checking status during window")
    check(body["vc1r1Bg"] is None or not body["vc1r1Bg"].IsVisible(body["vc1r1Bg"]), label, "no red tint while checking")

    # Replies arrive -> list updates live; advance past window -> 3 no response, 3 out of date, 14 up to date
    for name, ver in SAMPLE_VERSIONS.items():
        if name != "Kaelthys" and ver is not None:
            lua.globals().E2E_DELIVER(ns.prefix, "VAR:" + ver, "RAID", name + "-Testrealm")
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 0.1)

    # Summary line & counts
    check(body["vaNewL"].GetText(body["vaNewL"]) == "Newest version seen in the guild", label, "summary label")
    check(body["vaNewV"].GetText(body["vaNewV"]) == "0.3.7", label, "summary version")
    check(body["vaCntNoneN"].GetText(body["vaCntNoneN"]) == "3" and body["vaCntNoneW"].GetText(body["vaCntNoneW"]) == "no response", label, "none count")
    check(body["vaCntOldN"].GetText(body["vaCntOldN"]) == "3" and body["vaCntOldW"].GetText(body["vaCntOldW"]) == "out of date", label, "old count")
    check(body["vaCntOkN"].GetText(body["vaCntOkN"]) == "14" and body["vaCntOkW"].GetText(body["vaCntOkW"]) == "up to date", label, "ok count")

    # Two columns: 10 in left, 10 in right, both have CHARACTER / VERSION / STATUS headers
    for ci in (1, 2):
        hds = [body["vc%dHd%d" % (ci, k)].GetText(body["vc%dHd%d" % (ci, k)]) for k in (1, 2, 3)]
        check(hds == ["CHARACTER", "VERSION", "STATUS"], label, "column headers", ci, hds)
    # Left col row 1: Korvash, em-dash, No response, red tint
    check(body["vc1r1N"].GetText(body["vc1r1N"]) == "Korvash", label, "left row 1 name")
    check(body["vc1r1V"].GetText(body["vc1r1V"]) == "\u2014", label, "em dash for no response")
    check(body["vc1r1S"].GetText(body["vc1r1S"]) == "No response", label, "No response text")
    check(body["vc1r1Bg"] is not None and body["vc1r1Bg"].IsVisible(body["vc1r1Bg"]), label, "red row tint shown")
    # Left col row 4: Doru, 0.3.6, Out of date, amber tint
    check(body["vc1r4N"].GetText(body["vc1r4N"]) == "Doru", label, "left row 4 Doru")
    check(body["vc1r4V"].GetText(body["vc1r4V"]) == "0.3.6", label, "left row 4 ver")
    check(body["vc1r4S"].GetText(body["vc1r4S"]) == "Out of date", label, "left row 4 Out of date")
    check(body["vc1r4Bg"] is not None and body["vc1r4Bg"].IsVisible(body["vc1r4Bg"]), label, "amber row tint shown")
    # Left col row 7: Ashvane, 0.3.7, Up to date, plain (no tint)
    check(body["vc1r7N"].GetText(body["vc1r7N"]) == "Ashvane", label, "left row 7 Ashvane")
    check(body["vc1r7S"].GetText(body["vc1r7S"]) == "Up to date", label, "left row 7 Up to date")
    check(body["vc1r7Bg"] is None or not body["vc1r7Bg"].IsVisible(body["vc1r7Bg"]), label, "up to date plain")
    # Right col row 1: Imzara; Right col row 2: Kaelthys with gold YOU chip
    check(body["vc2r1N"].GetText(body["vc2r1N"]) == "Imzara", label, "right row 1 Imzara")
    check(body["vc2r2N"].GetText(body["vc2r2N"]) == "Kaelthys", label, "right row 2 Kaelthys")
    check(body["vc2r2You"] is not None and body["vc2r2You"].IsVisible(body["vc2r2You"]), label, "YOU chip on own row")
    check(body["vc2r2You"].label.GetText(body["vc2r2You"].label) == "YOU", label, "YOU chip text")
    check(body["vc2r1You"] is None or not body["vc2r1You"].IsVisible(body["vc2r1You"]), label, "no YOU chip on others")

    # Footer legend, checked time, command hint, and non-overlap
    check(body["vaLegOld"].GetText(body["vaLegOld"]) == "Out of date: older than 0.3.7", label, "amber legend")
    check("No response: addon didn't answer, or isn't installed" == body["vaLegNone"].GetText(body["vaLegNone"]), label, "red legend")
    check("Checked " in body["vaChk"].GetText(body["vaChk"]) and "same list:" in body["vaChk"].GetText(body["vaChk"]), label, "checked time text")
    check(body["vaCmd"].GetText(body["vaCmd"]) == "/ga audit", label, "command hint")
    check(not rects_overlap(rect(lua, body["vaLegNone"]), rect(lua, body["vaChk"])), label, "footer legend does not overlap right text")
    check(not rects_overlap(rect(lua, body["vaNewV"]), rect(lua, body["vaCntNoneN"])), label, "summary left does not overlap counts")
    check(not rects_overlap(rect(lua, body["vc2r2You"].bg), rect(lua, body["vc2r2V"])), label, "YOU chip does not overlap version")

    # Window stays 940x640
    _, _, ww, wh = rect(lua, ns.ui.win)
    check(abs(ww - 940) < 1 and abs(wh - 640) < 1, label, "window stays 940x640", ww, wh)

    # Check again button triggers a fresh check
    lua.globals().E2E_ADVANCE(5)
    lua.execute("E2E_SENT = {}")
    body["vaCheck"].Click(body["vaCheck"])
    check(va.isChecking() is True, label, "Check again restarts check")
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent_msgs(lua)), label, "Check again sends VAQ")

    # 40-player raid scrolls inside the fixed 940x640 window
    raid40 = [("Kaelthys", "MAGE", harness.GUID)] + [("Raider%02d" % i, "WARRIOR", "Player-1-%04d" % i) for i in range(1, 40)]
    set_raid(lua, raid40)
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 1)
    _, _, ww40, wh40 = rect(lua, ns.ui.win)
    check(abs(ww40 - 940) < 1 and abs(wh40 - 640) < 1, label, "40-man keeps 940x640", ww40, wh40)
    srange = ns.ui.win.body.GetVerticalScrollRange(ns.ui.win.body)
    check(srange > 0, label, "40-man enables body scrolling", srange)
    check(ns.ui.pages.raids.wheel(ns.ui.pst.raids, -1) is False, label, "wheel delegates to body scroll on versions tab")

    # Leaving raid clears state and returns to solo banner
    set_solo(lua)
    check(body["vaSolo"] is not None and body["vaSolo"].IsVisible(body["vaSolo"]), label, "leaving raid shows solo banner")
    check(len(list(ns.ui.errors.values())) == 0, label, "no UI errors", list(ns.ui.errors.values()))


def test_send_failure_and_throttled_notices(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    raid3 = [("Kaelthys", "MAGE", harness.GUID), ("Doru", "DRUID", "Player-1-0003"), ("Korvash", "WARLOCK", "Player-1-0017")]
    set_raid(lua, raid3)
    lua.globals().E2E_ADVANCE(20)

    # Restricted send (Enum.SendAddonMessageResult.AddOnMessageLockdown = 11) on both RAID and GUILD:
    # shows restricted notice instead of labeling everyone "No response".
    lua.execute("""
      Enum.SendAddonMessageResult = { Success = 0, AddonMessageThrottle = 3, AddOnMessageLockdown = 11 }
      C_ChatInfo.SendAddonMessage = function() return 11 end
      printed = {}
    """)
    waiting = va.startCheck(lua.table_from({"force": True}))
    check(waiting is False, label, "blocked send completes immediately without waiting")
    snap = va.snapshot()
    check(snap.sendError is not None, label, "sendError populated")
    check(snap.sendError.kind == "restricted" and snap.sendError.code == 11, label, "restricted kind & code", snap.sendError.kind, snap.sendError.code)
    check("restricted" in snap.sendError.message.lower() and "11" in snap.sendError.message, label, "restricted message", snap.sendError.message)
    check(snap.counts.none == 0 and snap.counts.unavailable == 2, label, "no players marked No response", dict(snap.counts))

    # Slash command prints the restricted notice and never "No response".
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    lua.execute("printed = {}")
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('audit') end")()
    plines = printed_lines(lua)
    check(any("restricted" in l.lower() and "11" in l for l in plines), label, "slash prints restricted notice", plines)
    check(not any("No response" in l for l in plines), label, "slash does not print No response on send failure", plines)

    # UI shows warning banner and "Not checked" instead of red "No response".
    ns.ui.show("raids")
    ns.ui.canvas.head.w["tab3Hit"].Click(ns.ui.canvas.head.w["tab3Hit"])
    body = ns.ui.canvas.body.w
    check(body["vaErr"] is not None and body["vaErr"].IsVisible(body["vaErr"]), label, "UI shows send error banner")
    check(body["vaCntNoneW"].GetText(body["vaCntNoneW"]) == "not checked", label, "UI summary says not checked")
    check(body["vc1r1S"].GetText(body["vc1r1S"]) == "Not checked", label, "UI row says Not checked")
    check(body["vc1r1Bg"] is None or not body["vc1r1Bg"].IsVisible(body["vc1r1Bg"]), label, "UI row has no red tint")
    check(len(list(ns.ui.errors.values())) == 0, label, "no UI errors on sendError", list(ns.ui.errors.values()))

    # Throttled send (code 3) shows throttled notice.
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    lua.execute("C_ChatInfo.SendAddonMessage = function() return 3 end")
    va.startCheck(lua.table_from({"force": True}))
    snap_th = va.snapshot()
    check(snap_th.sendError is not None and snap_th.sendError.kind == "throttled", label, "throttled kind", snap_th.sendError)
    check("throttled" in snap_th.sendError.message.lower() and "3" in snap_th.sendError.message, label, "throttled message", snap_th.sendError.message)

    # Unknown non-zero result code (42) treated as failed send and includes the code.
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    lua.execute("C_ChatInfo.SendAddonMessage = function() return 42 end")
    va.startCheck(lua.table_from({"force": True}))
    snap_unk = va.snapshot()
    check(snap_unk.sendError is not None and snap_unk.sendError.kind == "failed" and "42" in snap_unk.sendError.message, label, "unknown code failed", snap_unk.sendError)

    # Numeric 0 (Success) is treated as success.
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    lua.execute("""
      C_ChatInfo.SendAddonMessage = function(p, m, c, t)
        E2E_SENT[#E2E_SENT + 1] = { prefix = p, msg = m, channel = c, target = t }
        return 0
      end
    """)
    waiting_ok = va.startCheck(lua.table_from({"force": True}))
    check(waiting_ok is True and va.snapshot().sendError is None, label, "numeric 0 is success")


def test_guild_fallback_and_non_group_filtering(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    check(va.RESPONSE_WINDOW >= 8, label, "longer response window (8-10s)", va.RESPONSE_WINDOW)
    raid4 = [
        ("Kaelthys", "MAGE", harness.GUID),
        ("Doru", "DRUID", "Player-1-0003"),
        ("Korvash", "WARLOCK", "Player-1-0017"),
        ("Shalea", "PRIEST", "Player-1-0005"),
    ]
    set_raid(lua, raid4)
    lua.globals().E2E_ADVANCE(20)
    lua.execute("E2E_SENT = {} printed = {}")

    # Simulate RAID send restricted (code 11) while GUILD send succeeds (code 0).
    lua.execute("""
      Enum.SendAddonMessageResult = { Success = 0, AddOnMessageLockdown = 11 }
      C_ChatInfo.SendAddonMessage = function(p, m, c, t)
        E2E_SENT[#E2E_SENT + 1] = { prefix = p, msg = m, channel = c, target = t }
        if c == "RAID" then return 11 end
        return 0
      end
    """)
    waiting = va.startCheck(lua.table_from({"force": True}))
    check(waiting is True, label, "guild fallback keeps check running when RAID is restricted")
    sent = sent_msgs(lua)
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent), label, "attempted VAQ on RAID", sent)
    check(any(ch == "GUILD" and msg == "VREQ" for ch, msg in sent), label, "sent VREQ fallback on GUILD", sent)
    snap = va.snapshot()
    check(snap.sendError is None and snap.sendNotice is not None, label, "sendNotice set for guild fallback")
    check("guild" in snap.sendNotice.message.lower(), label, "sendNotice mentions guild", snap.sendNotice.message)

    # GUILD VER from raid member Doru fills in version; GUILD VAR from raid member Korvash fills in version.
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.6", "GUILD", "Doru-Testrealm")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "GUILD", "Korvash-Testrealm")

    # GUILD VER from non-group guildmates: ignored in raid rows, but still updates newestVersion and Comms warning!
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.9", "GUILD", "OutsiderOne-Testrealm")
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.9", "GUILD", "OutsiderTwo-Testrealm")
    check(va.newestVersion() == "0.3.9", label, "non-group guild VER still updates newestVersion")
    check(any("0.3.9" in l and "newer version" in l for l in printed_lines(lua)), label, "Comms.lua newer-version warning preserved", printed_lines(lua))

    # At +5s (past old 3s window), still collecting replies.
    lua.globals().E2E_ADVANCE(5)
    check(va.isChecking() is True, label, "still checking at 5s with longer window")

    # Late GUILD VER from Shalea at +6s completes the check early.
    lua.globals().E2E_ADVANCE(1)
    lua.globals().E2E_DELIVER(ns.prefix, "VER:0.3.9", "GUILD", "Shalea-Testrealm")
    check(va.isChecking() is False, label, "late guild reply completes check early")
    done = va.snapshot()
    by_name = {r.name: (r.status, r.version) for r in done.rows.values()}
    check(len(by_name) == 4 and "OutsiderOne" not in by_name and "OutsiderTwo" not in by_name, label, "non-group guildmates excluded", by_name)
    check(by_name["Doru"] == ("old", "0.3.6"), label, "Doru filled via GUILD VER", by_name)
    check(by_name["Korvash"] == ("old", "0.3.7"), label, "Korvash filled via GUILD VAR", by_name)
    check(by_name["Shalea"] == ("ok", "0.3.9"), label, "Shalea filled via late GUILD VER", by_name)


def test_retry_after_combat_and_encounter(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    raid3 = [("Kaelthys", "MAGE", harness.GUID), ("Doru", "DRUID", "Player-1-0003"), ("Korvash", "WARLOCK", "Player-1-0017")]
    set_raid(lua, raid3)
    lua.globals().E2E_ADVANCE(20)

    # In combat with restricted sends on both RAID and GUILD.
    lua.execute("""
      E2E_COMBAT = true
      Enum.SendAddonMessageResult = { Success = 0, AddOnMessageLockdown = 11 }
      C_ChatInfo.SendAddonMessage = function() return 11 end
      E2E_SENT = {}
    """)
    va.startCheck(lua.table_from({"force": True}))
    check(va.isRetryPending() is True, label, "retry scheduled after restricted raid send")
    check(va.snapshot().sendError is not None, label, "sendError set while blocked")

    # Restore sends, fire ENCOUNTER_END while still in combat -> should NOT retry yet.
    lua.execute("""
      C_ChatInfo.SendAddonMessage = function(p, m, c, t)
        E2E_SENT[#E2E_SENT + 1] = { prefix = p, msg = m, channel = c, target = t }
        return 0
      end
      E2E_FIRE('ENCOUNTER_END', 1, 'Boss', 1, 20, 1)
    """)
    lua.globals().E2E_ADVANCE(1)
    check(len(sent_msgs(lua)) == 0 and va.isRetryPending() is True, label, "waits until combat ends")

    # Leave combat -> PLAYER_REGEN_ENABLED triggers retry after RETRY_DELAY.
    lua.execute("E2E_COMBAT = false E2E_FIRE('PLAYER_REGEN_ENABLED')")
    lua.globals().E2E_ADVANCE(va.RETRY_DELAY + 0.1)
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent_msgs(lua)), label, "retried VAQ after combat", sent_msgs(lua))
    check(va.isChecking() is True and va.isRetryPending() is False, label, "retry running and flag cleared")
    check(va.snapshot().sendError is None, label, "sendError cleared on successful retry")

    # Deliver replies to finish retry check.
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "RAID", "Doru-Testrealm")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "RAID", "Korvash-Testrealm")
    check(va.isChecking() is False and va.snapshot().counts.ok == 3, label, "retry check completed")

    # Also verify ENCOUNTER_END triggers retry when already out of combat.
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    lua.execute("E2E_COMBAT = false C_ChatInfo.SendAddonMessage = function() return 11 end E2E_SENT = {}")
    va.startCheck(lua.table_from({"force": True}))
    check(va.isRetryPending() is True, label, "retry scheduled on out-of-combat restriction")
    lua.execute("""
      C_ChatInfo.SendAddonMessage = function(p, m, c, t)
        E2E_SENT[#E2E_SENT + 1] = { prefix = p, msg = m, channel = c, target = t }
        return 0
      end
      E2E_FIRE('ENCOUNTER_END', 2, 'Boss', 1, 20, 1)
    """)
    lua.globals().E2E_ADVANCE(va.RETRY_DELAY + 0.1)
    check(any(ch == "RAID" and msg == "VAQ:0.3.7" for ch, msg in sent_msgs(lua)), label, "retried VAQ on ENCOUNTER_END")


def test_last_known_versions_kept_and_cleared_on_leave(label):
    lua, ns = new_rt(label, version="0.3.7")
    va = ns.versionAudit
    raid3 = [("Kaelthys", "MAGE", harness.GUID), ("Doru", "DRUID", "Player-1-0003"), ("Korvash", "WARLOCK", "Player-1-0017")]
    set_raid(lua, raid3)
    lua.globals().E2E_ADVANCE(20)

    # Check 1: both Doru and Korvash reply.
    va.startCheck(lua.table_from({"force": True}))
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.6", "RAID", "Doru-Testrealm")
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "RAID", "Korvash-Testrealm")
    check(va.isChecking() is False, label, "check 1 finished early")

    # Check 2 after cooldown: only Korvash replies; Doru does not answer this time.
    lua.globals().E2E_ADVANCE(va.QUERY_COOLDOWN + 1)
    va.startCheck(lua.table_from({"force": True}))
    lua.globals().E2E_DELIVER(ns.prefix, "VAR:0.3.7", "RAID", "Korvash-Testrealm")
    lua.globals().E2E_ADVANCE(va.RESPONSE_WINDOW + 0.1)

    snap = va.snapshot()
    by_name = {r.name: (r.status, r.version, r.stale, r.seenAt) for r in snap.rows.values()}
    check(by_name["Doru"][0] == "old" and by_name["Doru"][1] == "0.3.6" and by_name["Doru"][2] is True and by_name["Doru"][3] is not None,
          label, "Doru kept last-known version marked stale", by_name["Doru"])
    check(by_name["Korvash"][0] == "ok" and by_name["Korvash"][1] == "0.3.7" and by_name["Korvash"][2] is False,
          label, "Korvash updated and not stale", by_name["Korvash"])

    # Chat formatting marks earlier check.
    clines = list(va.formatChatLines(snap).values())
    check(any("Doru" in l and "(earlier)" in l for l in clines), label, "chat marks stale row as (earlier)", clines)

    # UI marks stale row with * and footer note without errors.
    ns.ui.show("raids")
    ns.ui.canvas.head.w["tab3Hit"].Click(ns.ui.canvas.head.w["tab3Hit"])
    body = ns.ui.canvas.body.w
    check(body["vc1r1S"].GetText(body["vc1r1S"]) == "Out of date*", label, "UI marks stale row with *", body["vc1r1S"].GetText(body["vc1r1S"]))
    check("* Earlier check" in body["vaChk"].GetText(body["vaChk"]), label, "UI footer explains *", body["vaChk"].GetText(body["vaChk"]))
    check(len(list(ns.ui.errors.values())) == 0, label, "no UI errors with stale rows", list(ns.ui.errors.values()))

    # Leaving the group clears last-known versions.
    set_solo(lua)
    set_raid(lua, raid3)
    after_rejoin = va.snapshot()
    by_name2 = {r.name: r.version for r in after_rejoin.rows.values()}
    check(by_name2["Doru"] is None and by_name2["Korvash"] is None, label, "last-known versions cleared after leaving group", by_name2)


def main():
    for label in ("luajit", "lua51"):
        test_version_compare(label)
        test_newest_tracking_and_persistence(label)
        test_classification_sorting_and_older_addons(label)
        test_comms_reply_rate_limit_early_done_and_surnames(label)
        test_slash_command_raid_party_and_solo(label)
        test_window_ui(label)
        test_send_failure_and_throttled_notices(label)
        test_guild_fallback_and_non_group_filtering(label)
        test_retry_after_combat_and_encounter(label)
        test_last_known_versions_kept_and_cleared_on_leave(label)
        print(f"version_audit_test ({label}): OK")
    print("all version audit tests passed")


if __name__ == "__main__":
    main()
