"""Fixture states for the addon window, one per mockup frame (docs: the approved mockups a..f1, plus Settings).

    lua, ns = ui_fixtures.build("luajit", "c2")   # a loaded runtime with the window open on that frame's state
    d = ui_fixtures.dump_json(lua)                # E2E_DUMP() as a dict: {screen, uiScale, nodes: [...]}

Every fixture drives the real model (Sync, Outbox, Signup, Loot, Relay): a Feed.lua of sections signed with the site golden's
test key (tests/signing.py), saved variables (characters, toons, outbox, loot sessions) and the game stubs (raid roster,
master loot, talents). The `verified` cache is pre-filled with the sections' signatures, as after an earlier login, so no
fixture spends time on Ed25519 in Lua. Names are neutral fixtures (Testchar, Testwin, ...); item names are game data.
"""
import functools, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness, golden, signing  # noqa: E402

FRAMES = ["a", "a2", "b1", "b2", "b3", "b4", "b5", "c1", "c2", "c3", "d1", "d2", "d3", "e", "f1", "settings",
          "home-full", "b5-url", "f1-outbox", "f1-log"]
ACCOUNT = "a1b2c3d4e5f60718"               # db().account of the fixtures' WoW account

ME = harness.GUID                       # Player-4395-0ABCDEF1, "Testchar"
T0 = 1796319600                         # Thu Dec 3 2026, 17:40 UTC (the stub's date() is UTC)
T_LOOT = 1796331600                     # Thu Dec 3 2026, 21:00 UTC (loot frames)
HOUR, DAY = 3600, 86400


def guid(n):
    return "Player-4395-0ABCD%03X" % n


# ---------------------------------------------------------------- Lua literals
def lua_lit(v):
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=True).replace("\\u00b7", "\\194\\183").replace("\\u2019", "\\226\\128\\153")
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(lua_lit(x) for x in v) + " }"
    if isinstance(v, dict):
        return "{ " + ", ".join("[%s] = %s" % (lua_lit(k), lua_lit(x)) for k, x in v.items() if x is not None) + " }"
    raise TypeError(type(v))


# ---------------------------------------------------------------- people
TOONS = {
    ME: {"name": "Testchar", "realm": "Testrealm", "class": "PRIEST", "level": 60, "guild": "Example Guild", "t": T0},
    guid(0x10): {"name": "Testalt", "realm": "Testrealm", "class": "MAGE", "level": 60, "guild": "Example Guild", "t": T0 - 2 * DAY},
    guid(0x11): {"name": "Testwar", "realm": "Testrealm", "class": "WARRIOR", "level": 42, "guild": "Example Guild", "t": T0 - 9 * DAY},
    guid(0x12): {"name": "Testheal", "realm": "Testrealm", "class": "PRIEST", "level": 27, "guild": "Example Guild", "t": T0 - 4 * DAY},
    guid(0x13): {"name": "Testpocket", "realm": "Testrealm", "class": "ROGUE", "level": 9, "guild": False, "t": T0 - 20 * DAY},
}
SECRET = harness.SECRET
# Raid members: name, class, role, spec.
ROSTER = [
    ("Testwin", "WARRIOR", "TANK", "Protection"), ("Testwall", "WARRIOR", "TANK", "Protection"), ("Testtide", "SHAMAN", "HEALER", "Restoration"),
    ("Testchar", "PRIEST", "HEALER", "Holy"), ("Testaxe", "WARRIOR", "MELEE", "Fury"), ("Testfrost", "MAGE", "RANGED", "Frost"),
    ("Testblade", "ROGUE", "MELEE", "Combat"), ("Testcurse", "WARLOCK", "RANGED", "Destruction"), ("Testshot", "HUNTER", "RANGED", "Marksmanship"),
    ("Testgrove", "DRUID", "HEALER", "Restoration"), ("Testdagger", "ROGUE", "MELEE", "Combat"), ("Testlight", "PRIEST", "HEALER", "Holy"),
    ("Teststorm", "SHAMAN", "MELEE", "Enhancement"), ("Testflame", "MAGE", "RANGED", "Fire"), ("Testhex", "WARLOCK", "RANGED", "Affliction"),
    ("Testarrow", "HUNTER", "RANGED", "Survival"), ("Testcleave", "WARRIOR", "MELEE", "Arms"), ("Testtotem", "SHAMAN", "HEALER", "Restoration"),
    ("Testshade", "PRIEST", "RANGED", "Shadow"), ("Testbear", "DRUID", "TANK", "Feral (Bear)"), ("Testknife", "ROGUE", "MELEE", "Combat"),
    ("Testspark", "MAGE", "RANGED", "Arcane"), ("Testfury", "WARRIOR", "MELEE", "Fury"), ("Testhymn", "PRIEST", "HEALER", "Holy"),
    ("Testgloom", "WARLOCK", "RANGED", "Destruction"), ("Testtrap", "HUNTER", "RANGED", "Beast Mastery"), ("Testmend", "SHAMAN", "HEALER", "Restoration"),
    ("Testrime", "MAGE", "RANGED", "Frost"), ("Testfist", "WARRIOR", "MELEE", "Arms"), ("Testclaw", "DRUID", "MELEE", "Feral (Cat)"),
    ("Teststab", "ROGUE", "MELEE", "Assassination"), ("Testpray", "PRIEST", "HEALER", "Holy"), ("Testbolt", "WARLOCK", "RANGED", "Demonology"),
]
PEOPLE = {name: (guid(0x40 + i) if name != "Testchar" else ME, cls, role, spec) for i, (name, cls, role, spec) in enumerate(ROSTER)}


def member(name, party, slot, signed=True):
    g, cls, role, spec = PEOPLE[name]
    return {"guid": g, "name": name, "class": cls, "party": party, "slot": slot, "role": role if signed else None,
            "spec": spec if signed else None, "signed": signed}


# ---------------------------------------------------------------- site feed
def at(day, hh, mm=0):
    """Unix time for Dec <day> 2026 hh:mm UTC."""
    return 1796256000 + (day - 3) * DAY + hh * HOUR + mm * 60  # 1796256000 = Thu Dec 3 2026 00:00 UTC


def raid(group, name, instance, size, mode, start, hours, counts, weekday, nights=True):
    return {"group": group, "name": name, "instance": instance, "size": size, "mode": mode, "kind": "recurring", "oneOff": None,
            "nights": [{"weekday": weekday, "start": "19:00", "end": "22:00", "tz": "UTC"}] if nights else [],
            "next": [{"event": "ev%d" % group, "start": start, "end": start + hours * HOUR, "cancelled": False}],
            "counts": dict(zip(["TANK", "HEALER", "MELEE", "RANGED"], counts), none=0, total=sum(counts))}


RAIDS = [
    raid(1, "Raid 1", "Molten Core", 40, "open", at(3, 19), 3, (4, 8, 9, 10), 4),
    raid(2, "Raid 1", "Blackwing Lair", 40, "open", at(5, 19), 3, (3, 6, 7, 6), 6),
    raid(3, "Alt run", "Upper Blackrock Spire", 10, "static", at(6, 18), 2, (2, 2, 3, 3), 0),
    raid(4, "Raid 1", "Onyxia's Lair", 40, "open", at(8, 19), 2, (4, 8, 8, 8), 2),
    raid(5, "Raid 2", "Molten Core", 40, "open", at(9, 19), 3, (2, 5, 5, 5), 3),
    raid(6, "Pug night", "Zul'Gurub", 20, "open", at(11, 19), 3, (1, 3, 2, 3), 5),
]


def rosters():
    names = [n for n, *_ in ROSTER]
    g1 = []
    for i, n in enumerate(names[:30]):
        g1.append(member(n, i // 5 + 1, i % 5 + 1))
    g1.append(member(names[30], None, None))
    g3 = [member(n, i // 5 + 1, i % 5 + 1) for i, n in enumerate(["Testwin", "Testtide", "Testaxe", "Testfrost", "Testblade",
                                                                   "Testwall", "Testgrove", "Testcurse", "Testshot", "Testdagger"])]
    g3.append(member("Testchar", None, None, signed=False))
    return {"rosters": [{"group": 1, "members": g1}, {"group": 3, "members": g3}]}


def guild_chars():
    # Testtotem isn't linked to the site (d3: "winner not linked").
    out = [{"guid": g, "name": n, "class": c, "level": 60} for n, (g, c, _, _) in PEOPLE.items() if n != "Testtotem"]
    out.append({"guid": guid(0x11), "name": "Testwar", "class": "WARRIOR", "level": 42})
    return {"chars": out}


def me_section(signups=None, links=True, chars=None):
    return {"chars": chars if chars is not None else [{"guid": ME, "name": "Testchar", "class": "PRIEST", "level": 60, "main": True},
                                                       {"guid": guid(0x11), "name": "Testwar", "class": "WARRIOR", "level": 42, "main": False}],
            "links": [{"guid": ME, "at": T0 - 2 * DAY}] if links else [],
            "signups": signups if signups is not None else [{"group": 1, "guid": ME, "spec": "Holy", "role": "HEALER", "at": T0 - DAY}],
            "user": {"display": "Testuser"}}


LOOT_HISTORY = {"loot": [
    {"at": at(1, 20, 41), "boss": "Garr", "item": 17071, "name": "Gutgore Ripper", "winner": PEOPLE["Testdagger"][0], "wname": "Testdagger",
     "method": "MS", "ed": None, "event": None, "group": 1},
    {"at": at(1, 20, 10), "boss": "Golemagg the Incinerator", "item": 17203, "name": "Sulfuron Ingot", "winner": PEOPLE["Testfrost"][0],
     "wname": "Testfrost", "method": "BANK", "ed": None, "event": None, "group": 1},
]}


@functools.lru_cache(maxsize=None)
def _signed(name, scope, t, body_json):
    return signing.section(name, scope, t, json.loads(body_json))


def section(name, scope, t, body):
    return dict(_signed(name, scope, t, json.dumps(body, sort_keys=True)))


def feed(t_sec, fetched, me=None, loot_t=None, officer=False, extra=()):
    secs = [section("raids", "guild", t_sec, {"raids": RAIDS}), section("rosters", "guild", t_sec, rosters()),
            section("chars", "guild", t_sec, guild_chars()), section("receipts", "guild", t_sec, {"receipts": []}),
            section("loot", "guild", loot_t or t_sec, LOOT_HISTORY),
            section("me", "chars:" + ME, t_sec, me if me is not None else me_section())]
    if officer:
        secs.append(section("officer", "chars:" + ME, t_sec, {"notes": [{"group": 1, "guid": PEOPLE["Testwin"][0], "note": "Late on Tuesday"}], "lootNotes": []}))
    secs.extend(extra)
    return secs


# ---------------------------------------------------------------- saved variables
def saved(chars=None, toons=None, outbox=None, loot=None, settings=None, sections=(), extra=None):
    verified = {s["name"] + "." + s["rev"]: {"scope": s["scope"], "t": s["t"], "sig": s["sig"]} for s in sections}
    d = {"chars": chars if chars is not None else {ME: {"secret": SECRET, "linkedAt": T0 - 2 * DAY}, guid(0x11): {"secret": SECRET},
                                                   guid(0x12): {"secret": SECRET}},
         "toons": toons if toons is not None else TOONS, "outbox": outbox or {},
         "settings": dict({"location": True}, **(settings or {})),
         "relay": [], "verified": verified, "feedCache": {"guild": {}, "chars": {}}, "account": ACCOUNT}
    if loot:
        d["loot"] = loot
    d.update(extra or {})
    return lua_lit(d)


# ---------------------------------------------------------------- loot
ICON = "Interface\\Icons\\"
LOOT_ROWS = [  # time, boss, item id, name, quality, icon, winner name, method, status
    (at(3, 20, 52), "Ragnaros", 17063, "Band of Accuria", 5, "INV_Jewelry_Ring_15", "Testblade", "MS", "pend", 96),
    (at(3, 20, 52), "Ragnaros", 19137, "Onslaught Girdle", 4, "INV_Belt_22", "Testaxe", "COUNCIL", "pend", None),
    (at(3, 20, 52), "Ragnaros", 19139, "Crown of Destruction", 4, "INV_Helmet_09", None, None, "need", None),
    (at(3, 20, 52), "Ragnaros", 16922, "Leggings of Transcendence", 4, "INV_Pants_06", "Testlight", "TIER", "pend", None),
    (at(3, 20, 31), "Majordomo", 18815, "Cauterizing Band", 4, "INV_Jewelry_Ring_36", "Testchar", "MS", "edit", 88),
    (at(3, 20, 31), "Majordomo", 18809, "Sash of Whispered Secrets", 4, "INV_Belt_13", "Testcurse", "OS", "pend", 41),
    (at(3, 20, 10), "Golemagg", 17203, "Sulfuron Ingot", 4, "INV_Misc_StoneTablet_05", "Testfrost", "BANK", "pend", None),
    (at(3, 20, 10), "Golemagg", 18842, "Staff of Dominance", 4, "INV_Staff_13", "Testspark", "MS", "pend", 77),
    (at(3, 19, 58), "Sulfuron", 17074, "Shadowstrike", 4, "INV_Weapon_ShortBlade_25", "Testknife", "DE", "pend", None),
    (at(3, 19, 41), "Garr", 17071, "Gutgore Ripper", 4, "INV_Sword_39", "Testdagger", "MS", "up", 92),
    (at(3, 19, 30), "Gehennas", 18872, "Manastorm Leggings", 4, "INV_Pants_08", "Testrime", "MS", "pend", 64),
    (at(3, 19, 22), "Magmadar", 18203, "Eskhandar's Right Claw", 4, "INV_Misc_MonsterClaw_04", "Teststab", "MS", "pend", 81),
    (at(3, 19, 15), "Lucifron", 18870, "Helm of the Lifegiver", 4, "INV_Helmet_08", "Testhymn", "MS", "pend", 59),
    (at(3, 19, 12), "Lucifron", 17109, "Choker of Enlightenment", 4, "INV_Jewelry_Necklace_10", "Testtotem", "OS", "pend", 33),
]
SENT_AT = at(3, 20, 40)


def loot_session():
    rows = []
    for i, (t, boss, item, name, q, icon, who, method, status, roll) in enumerate(reversed(LOOT_ROWS)):
        r = {"k": "%016x" % (0xA000 + i), "boss": boss, "item": item, "name": name, "quality": q, "icon": ICON + icon, "at": t, "ed": t,
             "method": method, "rolls": []}
        if who:
            r["winner"], r["wname"] = PEOPLE[who][0], who
        if roll:
            r["rolls"] = [{"name": who, "guid": PEOPLE[who][0], "roll": roll, "max": 100 if method == "MS" else 99, "kind": method, "at": t + 30}]
        if status == "edit":
            r["sentAt"], r["ed"], r["edited"] = SENT_AT, SENT_AT + 300, True
        if status == "up":
            r["sentAt"] = SENT_AT
        if status == "need":
            r["rolls"] = [{"name": n, "guid": PEOPLE[n][0], "roll": v, "max": m, "kind": k, "at": t + 40 + j}
                          for j, (n, v, m, k) in enumerate([("Teststorm", 96, 100, "MS"), ("Testtide", 71, 100, "MS"),
                                                             ("Testtotem", 55, 99, "OS"), ("Testmend", 23, 99, "OS")])]
        rows.append(r)
    return {"id": "s1", "group": 1, "event": "ev1", "raid": "Raid 1", "instance": "Molten Core", "startedAt": at(3, 19, 4),
            "recording": True, "manual": False, "rows": rows, "bosses": 7, "sentAt": SENT_AT}


def loot_outbox():
    return {"loot:s1": {"type": "loot", "s": "!BF:loot:v1:x", "t": SENT_AT, "id": "e" * 32, "state": "Accepted", "label": "Loot · Molten Core, Dec 03",
                        "sub": "9 items", "group": 1, "entries": [], "receiptAt": SENT_AT + 600}}


RAID_UNITS = ["Testchar", "Testwin", "Testtide", "Testaxe", "Testblade", "Testlight", "Testcurse", "Testfrost", "Testspark",
              "Testknife", "Testdagger", "Testrime", "Teststab", "Testhymn", "Testtotem", "Teststorm", "Testmend"]


def set_raid(lua, ml=True):
    g = lua.globals()
    units = [lua.table_from([n, PEOPLE[n][1], PEOPLE[n][0], 2 if n == "Testchar" else 0, n == "Testchar" and ml]) for n in RAID_UNITS]
    g.E2E_RAID = lua.table_from(units)
    if ml:
        lua.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")


# ---------------------------------------------------------------- runtime
def _runtime(label, t0=T0, feed_secs=None, fetched=None, **db):
    feed_lua = golden.feed_lua(signing.feed(feed_secs), fetched=fetched if fetched is not None else t0 - 600) if feed_secs else None
    lua, ns = harness.new(label, t0=t0, feed_lua=feed_lua, db=saved(sections=feed_secs or (), **db), ui=True, strict=True)
    # The player is a level 60 priest with Holy talents.
    lua.execute("""
      local unitClass = UnitClass
      UnitClass = function(u)
        if u == nil or u == "player" then return "Priest", "PRIEST" end
        local i = type(u) == "string" and tonumber(u:match("^raid(%d+)$"))
        local m = i and E2E_RAID and E2E_RAID[i]
        if m then return m[2], m[2] end
      end
      E2E_TALENTS = { { "Discipline", 11 }, { "Holy", 40 }, { "Shadow", 0 } }
    """)
    harness.login(lua)
    lua.eval("function(ns) if ns.feed and ns.feed.verifyNow then ns.feed.verifyNow() end end")(ns)
    return lua, ns


def call(lua, src, *args):
    return lua.eval(src)(*args)


def _home(label):
    s = feed(T0 - 540, T0 - 600)
    return _runtime(label, feed_secs=s)


def build(label_or_runtime, frame_id):
    """A runtime with the window on mockup frame `frame_id` (see FRAMES). label: "luajit" (default) or "lua51"."""
    label = label_or_runtime if isinstance(label_or_runtime, str) else "luajit"
    if frame_id not in FRAMES:
        raise KeyError(frame_id)
    return globals()["_f_" + frame_id.replace("-", "_")](label)


def _show(lua, ns, page, **patch):
    call(lua, "function(ns, p, t) ns.ui.show(p, t) end", ns, page, lua.table_from(patch) if patch else None)


def _f_a(label):
    lua, ns = _home(label)
    _show(lua, ns, "home")
    return lua, ns


def _f_a2(label):
    toons = {ME: dict(TOONS[ME])}
    lua, ns = _runtime(label, chars={}, toons=toons)
    _show(lua, ns, "home")
    return lua, ns


def _f_b1(label):
    lua, ns = _home(label)
    _show(lua, ns, "chars", tab="list")
    call(lua, "function(ns) local h = ns.ui.canvas.body.w.r4Tip if h then E2E_ENTER(h) end end", ns)
    return lua, ns


def _unlinked(label):
    chars = {guid(0x11): {"secret": SECRET}}
    me = me_section(signups=[], links=False, chars=[{"guid": guid(0x11), "name": "Testwar", "class": "WARRIOR", "level": 42, "main": True}])
    return _runtime(label, chars=chars, feed_secs=feed(T0 - 540, T0 - 600, me=me))


CODE = "8F3K 2MQX 7RTD 9VWP AC4H ZN6E 1B"


def _f_b2(label):
    lua, ns = _unlinked(label)
    _show(lua, ns, "chars", tab="link")
    call(lua, "function(ns, code) local eb = ns.ui.canvas.body.w.code eb:SetFocus() E2E_TYPE(eb, code) end", ns, CODE)
    return lua, ns


def _f_b3(label):
    lua, ns = _f_b2(label)
    call(lua, "function(ns) ns.ui.canvas.body.w.make:Click() end", ns)
    return lua, ns


def _f_b4(label):
    lua, ns = _home(label)
    _show(lua, ns, "chars", tab="link")
    return lua, ns


def _f_b5(label):
    outbox = {"link:" + ME: {"type": "link", "s": "!BF:link:v2:x", "t": T0 - 1800, "id": "f" * 32, "state": "Refused", "error": "not_allowed",
                             "guid": ME, "receiptAt": T0 - 1200}}
    lua, ns = _runtime(label, outbox=outbox, feed_secs=feed(T0 - 540, T0 - 600))
    lua.execute("E2E_IN_GUILD = false")
    _show(lua, ns, "chars", tab="link")
    call(lua, "function(ns, code) local eb = ns.ui.canvas.body.w.code eb:SetFocus() E2E_TYPE(eb, code) end", ns, CODE[:-3])
    return lua, ns


def _raids_rt(label):
    outbox = {"signup:4": {"type": "signup", "s": "!BF:signup:v2:x", "t": T0 - 300, "id": "a" * 32, "state": "Pending", "label": "Signup · Onyxia's Lair",
                           "sub": "Testchar · Holy", "group": 4, "guid": ME, "args": {"op": "set", "spec": "Holy"}}}
    return _runtime(label, outbox=outbox, feed_secs=feed(T0 - 540, T0 - 600))


def _f_c1(label):
    lua, ns = _raids_rt(label)
    _show(lua, ns, "raids", tab="raids")
    return lua, ns


def _f_c2(label):
    lua, ns = _raids_rt(label)
    _show(lua, ns, "raids", tab="raids")
    call(lua, "function(ns) ns.ui.openSignup(2) ns.ui.canvas.over.w.specDD:Click() end", ns)
    return lua, ns


def _f_c3(label):
    lua, ns = _raids_rt(label)
    call(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    return lua, ns


def _loot_rt(label, ml=True):
    secs = feed(T_LOOT - 3 * HOUR, T_LOOT - 3 * HOUR - 60)
    lua, ns = _runtime(label, t0=T_LOOT, feed_secs=secs, fetched=T_LOOT - 3 * HOUR, outbox=loot_outbox(),
                       loot={"sessions": {"s1": loot_session()}, "current": "s1"})
    set_raid(lua, ml=ml)
    return lua, ns


def _f_d1(label):
    lua, ns = _loot_rt(label)
    _show(lua, ns, "loot", tab="raid")
    return lua, ns


def _f_d2(label):
    lua, ns = _f_d1(label)
    call(lua, "function(ns) ns.ui.editLoot('%016x') end" % (0xA000 + len(LOOT_ROWS) - 3), ns)
    return lua, ns


def _f_d3(label):
    lua, ns = _loot_rt(label)
    _show(lua, ns, "loot", tab="review")
    return lua, ns


def _f_e(label):
    lua, ns = _loot_rt(label)
    g = lua.globals()
    items = {19019: ["Thunderfury, Blessed Blade of the Windseeker", 5, ICON + "INV_Sword_39"], 17076: ["Bonereaver's Edge", 4, ICON + "INV_Sword_12"],
             16915: ["Netherwind Pants", 4, ICON + "INV_Pants_08"], 18817: ["Crown of Destruction", 4, ICON + "INV_Helmet_09"],
             17066: ["Drillborer Disk", 4, ICON + "INV_Shield_10"]}
    g.E2E_ITEMS = lua.table_from({k: lua.table_from(v) for k, v in items.items()})
    loot = [{"item": 17076, "name": "Bonereaver's Edge", "quality": 4}, {"item": 16915, "name": "Netherwind Pants", "quality": 4},
            {"item": 18817, "name": "Crown of Destruction", "quality": 4}]
    g.E2E_LOOT = lua.table_from([lua.table_from(x) for x in loot])
    # The default loot window, where the client puts it (a stand-in frame: the stub has no Blizzard UI).
    lua.execute("""
      local s = 768 / 1080
      local lf = CreateFrame("Frame", "LootFrame", UIParent)
      lf:SetSize(200 * s, 250 * s)
      lf:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 520 * s, -300 * s)
      local bg = lf:CreateTexture(nil, "BACKGROUND") bg:SetAllPoints(lf) bg:SetColorTexture(.08, .06, .05, .9)
      lf.bg = bg
    """)
    fire = lua.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
    fire("LOOT_OPENED")
    fire("CHAT_MSG_LOOT", "Testdagger receives loot: |cffa335ee|Hitem:17066::::::::60:::::|h[Drillborer Disk]|h|r.")
    return lua, ns


def _f_f1(label):
    me = me_section(signups=[{"group": 1, "guid": ME, "spec": "Holy", "role": "HEALER", "at": T0 - DAY},
                             {"group": 2, "guid": ME, "spec": "Shadow", "role": "RANGED", "at": T0 - 3600}])
    secs = feed(T0 - 840, T0 - 900, me=me, loot_t=T0 - 2 * DAY)
    outbox = {
        "signup:4": {"type": "signup", "s": "!BF:signup:v2:x", "t": T0 - 1200, "id": "a" * 32, "state": "Relayed", "relayedTo": "Testshot",
                     "label": "Signup · Onyxia's Lair", "sub": "Testchar · Holy", "group": 4, "guid": ME, "args": {"op": "set", "spec": "Holy"}},
        "loot:s0": {"type": "loot", "s": "!BF:loot:v1:x", "t": T0 - 600, "id": "b" * 32, "state": "Pending", "label": "Loot · Molten Core, Dec 01",
                    "sub": "14 items · ready 21:12", "group": 1},
        "signup:2": {"type": "signup", "s": "!BF:signup:v2:x", "t": T0 - 2400, "id": "c" * 32, "state": "Conflict", "error": "superseded",
                     "label": "Signup · Blackwing Lair", "sub": "Testchar · Holy", "group": 2, "guid": ME, "args": {"op": "set", "spec": "Holy"}},
    }
    lua, ns = _runtime(label, outbox=outbox, feed_secs=secs, fetched=T0 - 3 * HOUR)
    for i, who in enumerate(["Testshot", "Testlight", "Testaxe"]):
        call(lua, "function(ns, msg, who) E2E_DELIVER(ns.prefix, msg, 'GUILD', who .. '-Testrealm') end", ns,
             "HI uploader=1 rev=0a1b2c3%d t=%d" % (i, T0 - 840), who)
    _show(lua, ns, "sync", tab="status")
    return lua, ns


def _f_settings(label):
    lua, ns = _home(label)
    _show(lua, ns, "set")
    return lua, ns


# ---------------------------------------------------------------- round 3 frames
FULL = 50                               # characters on one WoW account, all linked (owner: up to 50)


def full_toons():
    toons = {ME: dict(TOONS[ME])}
    classes = ["MAGE", "WARRIOR", "PRIEST", "ROGUE", "DRUID", "HUNTER", "WARLOCK", "SHAMAN", "PALADIN"]
    for i in range(1, FULL):
        toons[guid(0x100 + i)] = {"name": "Testalt%02d" % i, "realm": "Testrealm", "class": classes[i % len(classes)],
                                  "level": 60 - (i % 7) * 5, "guild": "Example Guild", "t": T0 - i * HOUR}
    return toons


def _f_home_full(label):
    toons = full_toons()
    chars = {g: {"secret": SECRET} for g in toons}
    mine = [{"guid": g, "name": t["name"], "class": t["class"], "level": t["level"], "main": g == ME} for g, t in toons.items()]
    lua, ns = _runtime(label, chars=chars, toons=toons, feed_secs=feed(T0 - 540, T0 - 600, me=me_section(chars=mine)))
    _show(lua, ns, "home")
    return lua, ns


def _f_b5_url(label):
    lua, ns = _f_b5(label)
    ns.siteUrl = "https://guild.example"
    call(lua, "function(ns) ns.ui.canvas.body.w.openLink:Click() end", ns)
    return lua, ns


def outbox_r3():
    """Outbox of a member without the uploader and no relay online: waiting, plain pending, sent, a conflict."""
    return {
        "signup:4": {"type": "signup", "s": "!BF:signup:v2:x", "t": T0 - 1500, "id": "a" * 32, "state": "Pending", "label": "Signup · Onyxia's Lair",
                     "sub": "Testchar · Holy", "group": 4, "guid": ME, "args": {"op": "set", "spec": "Holy"}, "tries": 2,
                     "lastTry": T0 - 600, "lastTo": "Testshot", "account": ACCOUNT},
        "gbank": {"type": "gbank", "s": "!BF:gbank:v1:x", "t": T0 - 900, "state": "Pending", "guid": ME, "account": ACCOUNT},
        "recipes:" + ME + ":Alchemy": {"type": "recipes", "s": "!BF:recipes:v1:x", "t": T0 - 2 * DAY, "state": "Sent", "guid": ME, "account": ACCOUNT},
        "signup:2": {"type": "signup", "s": "!BF:signup:v2:x", "t": T0 - 2400, "id": "c" * 32, "state": "Conflict", "error": "superseded",
                     "label": "Signup · Blackwing Lair", "sub": "Testchar · Holy", "group": 2, "guid": ME, "args": {"op": "set", "spec": "Holy"},
                     "account": ACCOUNT},
    }


def sync_log():
    return [
        {"t": T0 - 1500, "text": "Signup · Onyxia's Lair saved; it waits for an uploader."},
        {"t": T0 - 1470, "text": "No guildmate with the uploader online. Asked the guild who runs it (1 string waiting).", "tone": "warn"},
        {"t": T0 - 1200, "text": "Sent 1 string to Testshot for its uploader (try 1).", "tone": "warn"},
        {"t": T0 - 1110, "text": "No answer from Testshot. Will try again.", "tone": "bad"},
        {"t": T0 - 600, "text": "Sent 1 string to Testshot for its uploader (try 2).", "tone": "warn"},
        {"t": T0 - 510, "text": "No answer from Testshot. Will try again.", "tone": "bad"},
        {"t": T0 - 300, "text": "No guildmate with the uploader online. Asked the guild who runs it (1 string waiting).", "tone": "warn"},
    ]


def _sync_r3(label):
    me = me_section(signups=[{"group": 1, "guid": ME, "spec": "Holy", "role": "HEALER", "at": T0 - DAY},
                             {"group": 2, "guid": ME, "spec": "Shadow", "role": "RANGED", "at": T0 - 3600}])
    secs = feed(T0 - 840, T0 - 900, me=me, loot_t=T0 - 2 * DAY)
    return _runtime(label, outbox=outbox_r3(), feed_secs=secs, fetched=T0 - 3 * HOUR, extra={"syncLog": sync_log()})


def _f_f1_outbox(label):
    lua, ns = _sync_r3(label)
    _show(lua, ns, "sync", tab="outbox")
    return lua, ns


def _f_f1_log(label):
    lua, ns = _sync_r3(label)
    _show(lua, ns, "sync", tab="log")
    return lua, ns


# ---------------------------------------------------------------- dump
def _py(v):
    if hasattr(v, "keys") and hasattr(v, "values"):
        keys = list(v.keys())
        if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
            return [_py(v[k]) for k in range(1, len(keys) + 1)]
        if not keys:
            return []
        return {str(k): _py(v[k]) for k in keys}
    return v


def dump_json(lua):
    """E2E_DUMP() as a dict {screen: {w, h}, uiScale, nodes: [...]} (nodes visible only, in draw order, screen pixels)."""
    d = _py(lua.globals().E2E_DUMP())
    if isinstance(d.get("nodes"), dict) or d.get("nodes") is None:
        d["nodes"] = list((d.get("nodes") or {}).values())
    return d


if __name__ == "__main__":
    for f in (sys.argv[1:] or FRAMES):
        lua, ns = build("luajit", f)
        d = dump_json(lua)
        errs = list(ns.ui.errors.values())
        print(f, len(d["nodes"]), "nodes", "errors:", errs)
