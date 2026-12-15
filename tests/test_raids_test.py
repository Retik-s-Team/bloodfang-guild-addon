"""Tests for party-mode loot/ML, Uncommon threshold, RFC test-raid gating, LBRS/UBRS map-229 split, and raid regressions.

R1  Flag OFF (release default): RFC (map 389) is never recorded, no login notice or TEST BUILD indicator, map 229 always
    behaves as Upper Blackrock Spire, LBRS boss IDs are inactive.
R2  Flag ON + runtime slash toggle: login prints TEST BUILD notice, main window shows TEST BUILD in footer and sidebar,
    `<cmd> testraid off|on` persists in SavedVariables across reload.
R3  2-person party mode + Uncommon/Rare thresholds + full ML flow + valid signed `loot` v2 string in RFC; also Classic
    Era global fallbacks (GetNumPartyMembers without IsInGroup/GetNumGroupMembers).
R4  RFC boss kill detection (BOSS_KILL for all 4 bosses, GetLootSourceInfo, ENCOUNTER_END dedup, target fallback,
    and "Trash" fallback when no signal exists).
R5  LBRS vs UBRS in map 229 (flag ON): raid group + party paths, all 14 LBRS boss/rare creature IDs, all UBRS boss IDs,
    relabel of pre-boss trash session on first LBRS boss, same-night non-merging between LBRS and UBRS, subzone keyword
    signal, /reload preservation, icon mapping, and matching the site feed's Lower Blackrock Spire raid.
R6  Raid-mode regression: normal UBRS and MC raid sessions, roster order, ML, and loot strings are unchanged.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing  # noqa: E402

T_BASE = harness.T0
PARTY_GUID = "Player-4395-00000099"
DUO_GUID = "Player-4395-00000088"

LBRS_BOSSES = [
    (9196, "Highlord Omokk"),
    (9236, "Shadow Hunter Vosh'gajin"),
    (9237, "War Master Voone"),
    (10596, "Mother Smolderweb"),
    (10584, "Urok Doomhowl"),
    (9736, "Quartermaster Zigris"),
    (10220, "Halycon"),
    (10268, "Gizrul the Slavener"),
    (9568, "Overlord Wyrmthalak"),
    (9596, "Bannok Grimaxe"),
    (9219, "Spirestone Butcher"),
    (9718, "Ghok Bashguud"),
    (10376, "Crystal Fang"),
    (10263, "Burning Felguard"),
]

UBRS_BOSSES = [
    (9816, "Pyroguard Emberseer", 276),
    (10264, "Solakar Flamewreath", 277),
    (10899, "Goraluk Anvilcrack", 10899),
    (10429, "Warchief Rend Blackhand", 278),
    (10339, "Warchief Rend Blackhand", 278),
    (10430, "The Beast", 279),
    (10363, "General Drakkisath", 280),
    (10509, "Jed Runewatcher", 10509),
    (16042, "Lord Valthalak", 16042),
]

RFC_BOSSES = [
    (11517, "Oggleflint"),
    (11518, "Jergosh the Invoker"),
    (11519, "Bazzalan"),
    (11520, "Taragaman the Hungerer"),
]


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def make_feed(raids, extra_chars=()):
    chars = [
        {"guid": harness.GUID, "name": "Testchar", "class": "MAGE", "level": 60},
        {"guid": PARTY_GUID, "name": "PartyPal", "class": "PALADIN", "level": 60},
        {"guid": DUO_GUID, "name": "DruidDuo", "class": "DRUID", "level": 60},
    ] + list(extra_chars)
    rosters = [{"group": r["group"], "members": [
        {"guid": harness.GUID, "name": "Testchar", "class": "MAGE"},
        {"guid": PARTY_GUID, "name": "PartyPal", "class": "PALADIN"},
        {"guid": DUO_GUID, "name": "DruidDuo", "class": "DRUID"},
    ]} for r in raids]
    return golden.feed_lua(signing.feed([
        signing.section("raids", "guild", T_BASE, {"raids": raids}),
        signing.section("rosters", "guild", T_BASE, {"rosters": rosters}),
        signing.section("chars", "guild", T_BASE, {"chars": chars}),
        signing.section("me", "chars:" + harness.GUID, T_BASE, {
            "user": {"display": "Testchar"},
            "chars": [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE", "level": 60, "main": True}],
            "signups": [], "links": [],
        }),
    ]), fetched=T_BASE)


def raid_entry(group, name, instance, size, ev_id):
    return {
        "group": group, "name": name, "instance": instance, "size": size,
        "mode": "open", "kind": "one_off", "oneOff": None, "nights": [],
        "next": [{"event": ev_id, "start": T_BASE - 600, "end": T_BASE + 7200, "cancelled": False}],
        "counts": {},
    }


def link(item_id, name, color="ff1eff00"):
    return "|c%s|Hitem:%d::::::::60:::::|h[%s]|h|r" % (color, item_id, name)


def boss_guid(npc_id, map_id):
    return "Creature-0-1-%d-1-%d-00000001" % (map_id, npc_id)


# ---------------------------------------------------------------- R1: Flag OFF (release behaviour unchanged)
def r1_flag_off(label):
    lua, ns = harness.new(label, t0=T_BASE + 60, test_raids=False)
    harness.login(lua)
    check(bool(ns.TEST_RAIDS) is False and ns.testRaids.enabled() is False, label, "R1 default flag off")
    printed = list(lua.eval("function() return printed end")().values())
    check(not any("TEST BUILD" in m for m in printed), label, "R1 no login TEST BUILD line", printed)

    # Window has no TEST BUILD when flag is off.
    lua.eval("function(ns) ns.ui.show('home') end")(ns)
    foot_txt = lua.eval("function(ns) return ns.ui.canvas.foot.w.text:GetText() end")(ns)
    ver_txt = lua.eval("function(ns) return ns.ui.canvas.side.w.version:GetText() end")(ns)
    check("TEST BUILD" not in foot_txt and "TEST BUILD" not in ver_txt, label, "R1 no UI TEST BUILD", foot_txt, ver_txt)

    # RFC (map 389, party) is NOT recordable when flag is off.
    lua.execute("""
      E2E_PARTY = { { 'PartyPal-OtherRealm', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 2 end
      E2E_INSTANCE = { name = 'Ragefire Chasm', typ = 'party', mapId = 389, max = 5 }
    """ % PARTY_GUID)
    check(ns.loot.instanceInfo() is None and ns.loot.inRaidInstance() is False, label, "R1 RFC not raid instance")
    check(ns.loot.isRaidName("Ragefire Chasm") is False, label, "R1 RFC not known raid name")
    lua.globals().E2E_FIRE("BOSS_KILL", 0, "Taragaman the Hungerer")
    lua.globals().E2E_FIRE("BOSS_KILL", 0, "Taragaman the Hungerer")
    lua.globals().E2E_FIRE("ENCOUNTER_END", 0, "Taragaman the Hungerer", 1, 5, 1)
    lua.execute("E2E_LOOT = { { item = 14149, name = 'Subterranean Cape', quality = 2 } }")
    lua.globals().E2E_FIRE("LOOT_OPENED")
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "PartyPal receives loot: %s." % link(14149, "Subterranean Cape"))
    check(ns.loot.current() is None, label, "R1 RFC starts no session when flag off")

    # Map 229 with flag OFF behaves identically to release (always Upper Blackrock Spire, LBRS NPC ignored).
    lua_b, ns_b = harness.new(label, t0=T_BASE + 60, feed_lua=make_feed([raid_entry(2, "UBRS Tonight", "Upper Blackrock Spire", 10, "ev-ubrs")]), test_raids=False)
    harness.login(lua_b)
    lua_b.eval("function(ns) ns.feed.verifyNow() end")(ns_b)
    lua_b.execute("""
      E2E_RAID = { { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      E2E_INSTANCE = { name = 'Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }
      E2E_SUBZONE = 'Lower Blackrock Spire'
      GetLootThreshold = function() return 3 end
      GetLootSourceInfo = function() return 'Creature-0-1-229-1-9196-00000001' end
      E2E_LOOT = { { item = 16670, name = 'Boots of Elements', quality = 3 } }
    """ % DUO_GUID)
    lua_b.globals().E2E_FIRE("LOOT_OPENED")
    res = list(lua_b.eval("function(ns) local s = ns.loot.current() return ns.loot.instanceLabel(s), s.rows[1].boss, ns.ui.K.instanceIcon('Ragefire Chasm') == ns.ui.K.TEX.question, ns.ui.K.instanceIcon('Lower Blackrock Spire') == ns.ui.K.TEX.question end")(ns_b))
    check(res == ["Upper Blackrock Spire", "Trash", True, True], label, "R1 map 229 unchanged with flag off", res)


# ---------------------------------------------------------------- R2: Flag ON + runtime toggle
def r2_flag_on_and_toggle(label):
    lua, ns = harness.new(label, t0=T_BASE + 60, test_raids=True)
    harness.login(lua)
    printed = list(lua.eval("function() return printed end")().values())
    check(any("TEST BUILD: Ragefire Chasm recording enabled" in m for m in printed), label, "R2 login line", printed)

    lua.eval("function(ns) ns.ui.show('home') end")(ns)
    foot_txt = lua.eval("function(ns) return ns.ui.canvas.foot.w.text:GetText() end")(ns)
    ver_txt = lua.eval("function(ns) return ns.ui.canvas.side.w.version:GetText() end")(ns)
    check("TEST BUILD" in foot_txt and "TEST BUILD" in ver_txt, label, "R2 UI TEST BUILD shown", foot_txt, ver_txt)

    # Toggle off via slash command -> persists in SavedVariables and hides TEST BUILD.
    lua.eval("function() SlashCmdList[next(SlashCmdList)]('testraid off') end")()
    check(ns.testRaids.enabled() is False, label, "R2 slash off")
    check(lua.eval("function() return GuildaddonDB.testRaids end")() is False, label, "R2 saved off in DB")
    foot_off = lua.eval("function(ns) return ns.ui.canvas.foot.w.text:GetText() end")(ns)
    check("TEST BUILD" not in foot_off, label, "R2 UI hides TEST BUILD after off", foot_off)

    # Simulate ADDON_LOADED (as on /reload): Core.lua SETTINGS cleanup must NOT wipe db().testRaids.
    lua.globals().E2E_FIRE("ADDON_LOADED", harness.ADDON)
    check(ns.testRaids.enabled() is False, label, "R2 off survives reload")

    # Toggle on via slash command on a release build (ns.TEST_RAIDS = false).
    lua2, ns2 = harness.new(label, t0=T_BASE + 60, test_raids=False)
    harness.login(lua2)
    check(ns2.testRaids.enabled() is False, label, "R2 starts off on release build")
    lua2.eval("function() SlashCmdList[next(SlashCmdList)]('testraid on') end")()
    check(ns2.testRaids.enabled() is True, label, "R2 slash on enables")
    lua2.globals().E2E_FIRE("ADDON_LOADED", harness.ADDON)
    check(ns2.testRaids.enabled() is True, label, "R2 on survives reload")


# ---------------------------------------------------------------- R3: Party mode + thresholds + ML flow + loot v2 string
def r3_party_rfc_threshold_and_ml(label):
    feed = make_feed([raid_entry(7, "RFC Sanity Check", "Ragefire Chasm", 5, "ev-rfc")])
    lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("""
      E2E_CHAT = {}
      SendChatMessage = function(m, ch) E2E_CHAT[#E2E_CHAT+1] = { m = m, ch = ch } end
      E2E_PARTY = { { 'PartyPal-OtherRealm', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 2 end
      E2E_INSTANCE = { name = 'Ragefire Chasm', typ = 'party', mapId = 389, max = 5 }
    """ % PARTY_GUID)

    # Verify ns.group helper in 2-person party.
    ginfo = list(lua.eval("""function(ns)
      local ms = ns.group.members()
      local mlName, mlUnit, mlMe = ns.group.masterLooter()
      return ns.group.isInGroup(), ns.group.isInRaid(), ns.group.size(), ns.group.chatChannel(),
             mlName, mlUnit, mlMe, #ms, ms[1].name, ms[1].unit, ms[1].isML, ms[2].name, ms[2].class, ms[2].guid, ms[2].unit, ms[2].isML
    end""")(ns))
    check(ginfo == [True, False, 2, "PARTY", "Testchar", "player", True, 2,
                    "Testchar", "player", True, "PartyPal", "PALADIN", PARTY_GUID, "party1", False],
          label, "R3 ns.group party", ginfo)

    # Classic Era fallback: IsInGroup and GetNumGroupMembers nil, only GetNumPartyMembers present.
    era = list(lua.eval("""function(ns)
      local ig, ng = IsInGroup, GetNumGroupMembers
      IsInGroup, GetNumGroupMembers = nil, nil
      GetNumPartyMembers = function() return 1 end
      local ok1, ok2, sz, ch = ns.group.isInGroup(), ns.group.isInRaid(), ns.group.size(), ns.group.chatChannel()
      IsInGroup, GetNumGroupMembers, GetNumPartyMembers = ig, ng, nil
      return ok1, ok2, sz, ch
    end""")(ns))
    check(era == [True, False, 2, "PARTY"], label, "R3 Classic Era GetNumPartyMembers fallback", era)

    # Open loot on a trash mob with a Common (quality 1) white and an Uncommon (quality 2) green at threshold Uncommon (2).
    lua.execute("""
      GetLootSourceInfo = function() return 'Creature-0-1-389-1-11320-00000001' end
      E2E_LOOT = {
        { item = 2589, name = 'Linen Cloth', quality = 1, link = '|cffffffff|Hitem:2589::::::::60:::::|h[Linen Cloth]|h|r' },
        { item = 14149, name = 'Subterranean Cape', quality = 2, link = '|cff1eff00|Hitem:14149::::::::60:::::|h[Subterranean Cape]|h|r' },
      }
      E2E_SENT = {}
    """)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    rows = list(lua.eval("function(ns) local s = ns.loot.current() return s.instance, s.mapId, s.group, s.event, #s.rows, s.rows[1].item, s.rows[1].boss, s.rows[1].quality end")(ns))
    check(rows == ["Ragefire Chasm", 389, 7, "ev-rfc", 1, 14149, "Trash", 2], label, "R3 Uncommon recorded as Trash, Common ignored", rows)

    # Check UI/Loot.lua renders ML line ("Master looter: Testchar (you) · Loot threshold: Uncommon") and party candidates.
    lua.eval("function(ns) ns.ui.show('loot') end")(ns)
    ml_line = lua.eval("function(ns) return ns.ui.canvas.body.w.ml:GetText() end")(ns)
    check("Master looter: Testchar (you)" in ml_line and "Loot threshold: Uncommon" in ml_line, label, "R3 UI mlLine (player ML)", ml_line)
    # Also check when party1 is ML (partyIndex = 1).
    lua.execute("E2E_ML_PARTY = 1")
    lua.eval("function(ns) local s = ns.loot.current() local saved = s.ml s.ml = nil ns.ui.redraw() s.ml = saved end")(ns)
    ml_line_p1 = lua.eval("function(ns) return ns.ui.canvas.body.w.ml:GetText() end")(ns)
    check("Master looter: PartyPal" in ml_line_p1 and "Loot threshold: Uncommon" in ml_line_p1, label, "R3 UI mlLine (party1 ML)", ml_line_p1)
    lua.execute("E2E_ML_PARTY = 0")

    # Full ML flow in 2-person party: MS/OS roll over PARTY channel, PartyPal wins, GiveMasterLoot called, CHAT_MSG_LOOT deduped.
    k = lua.eval("function(ns) return ns.loot.current().rows[1].k end")(ns)
    lua.execute("E2E_SENT = {} E2E_CHAT = {}")
    check(lua.eval("function(ns, k) return ns.ml.msosStart(k) end")(ns, k) is True, label, "R3 msosStart in party")
    sent_ch = list(lua.eval("function() local t = {} for i, m in ipairs(E2E_SENT) do t[i] = m.channel .. '|' .. m.msg end return t end")().values())
    chat_ch = list(lua.eval("function() local t = {} for i, m in ipairs(E2E_CHAT) do t[i] = m.ch .. '|' .. m.m end return t end")().values())
    check(any(m.startswith("PARTY|MLP:1:") for m in sent_ch), label, "R3 MLP sent on PARTY", sent_ch)
    check(any(m.startswith("PARTY|") for m in chat_ch), label, "R3 chat prompt sent on PARTY", chat_ch)

    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "PartyPal rolls 82 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_PARTY", "pass", "Testchar-Testrealm")
    dec = list(lua.eval("function(ns, k) local r = ns.loot.row(k) return r.decision, r.winner, r.wname, r.roll, r.method end")(ns, k))
    check(dec == ["ms-roll", PARTY_GUID, "PartyPal", 82, "MS"], label, "R3 party ML decision", dec)

    # Give item via ML flow + CHAT_MSG_LOOT must not duplicate.
    check(lua.eval("function(ns, k) return ns.ml.give(k) end")(ns, k) is True, label, "R3 ml.give in party")
    given = list(lua.eval("function() return E2E_GIVEN[1].slot, E2E_GIVEN[1].i end")())
    check(given == [2, 2], label, "R3 GiveMasterLoot slot 2 candidate 2 (PartyPal)", given)
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "PartyPal receives loot: %s." % link(14149, "Subterranean Cape"))
    check(lua.eval("function(ns) return #ns.loot.current().rows end")(ns) == 1, label, "R3 no duplicate on CHAT_MSG_LOOT")

    # Mark ready to send -> valid signed loot v2 string!
    ok_ready, err_ready = lua.eval("function(ns) local ok, err = ns.loot.markReady() return ok, err end")(ns)
    check(ok_ready is True and err_ready is None, label, "R3 markReady in RFC", ok_ready, err_ready)
    s_str = lua.eval("function(ns) return GuildaddonDB.outbox['loot:' .. ns.loot.current().id].s end")(ns)
    check(s_str.startswith("!BF:loot:v2:"), label, "R3 loot v2 prefix", s_str[:20])
    ty, ver, _, env = golden.decode(s_str)
    check(ty == "loot" and ver == 2 and golden.sig_ok(env, harness.SECRET), label, "R3 valid signed loot v2 string")
    p = env["p"]
    check(p["group"] == 7 and p["event"] == "ev-rfc" and p["ml"] == harness.GUID and len(p["items"]) == 1, label, "R3 loot payload header", p)
    it = p["items"][0]
    check((it["item"], it["boss"], it["winner"], it["wname"], it["decision"], it["roll"], it["method"]) ==
          (14149, "Trash", PARTY_GUID, "PartyPal", "ms-roll", 82, "MS"), label, "R3 loot payload item", it)

    # Threshold = Rare (3): green (quality 2) is ignored; Rare (quality 3) is recorded.
    lua2, ns2 = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua2)
    lua2.eval("function(ns) ns.feed.verifyNow() end")(ns2)
    lua2.execute("""
      E2E_PARTY = { { 'PartyPal', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 3 end
      E2E_INSTANCE = { name = 'Ragefire Chasm', typ = 'party', mapId = 389, max = 5 }
      E2E_LOOT = {
        { item = 14149, name = 'Subterranean Cape', quality = 2, link = '|cff1eff00|Hitem:14149::::::::60:::::|h[Subterranean Cape]|h|r' },
      }
    """ % PARTY_GUID)
    lua2.globals().E2E_FIRE("LOOT_OPENED")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "PartyPal receives loot: %s." % link(14149, "Subterranean Cape", "ff1eff00"))
    check(ns2.loot.current() is None, label, "R3 Rare threshold ignores green")
    lua2.execute("E2E_LOOT = { { item = 14148, name = 'Crystalline Cuffs', quality = 3, link = '|cff0070dd|Hitem:14148::::::::60:::::|h[Crystalline Cuffs]|h|r' } }")
    lua2.globals().E2E_FIRE("LOOT_OPENED")
    check(lua2.eval("function(ns) local s = ns.loot.current() return s ~= nil and #s.rows == 1 and s.rows[1].item == 14148 end")(ns2),
          label, "R3 Rare threshold records blue")


# ---------------------------------------------------------------- R4: RFC boss detection (all signals + fallback)
def r4_rfc_boss_detection(label):
    feed = make_feed([raid_entry(7, "RFC Sanity Check", "Ragefire Chasm", 5, "ev-rfc")])
    lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("""
      E2E_PARTY = { { 'PartyPal', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 2 end
      E2E_INSTANCE = { name = 'Ragefire Chasm', typ = 'party', mapId = 389, max = 5 }
    """ % PARTY_GUID)

    # Test all 4 RFC bosses via BOSS_KILL + GetLootSourceInfo, plus ENCOUNTER_END dedup.
    # (The combat log is not used: the WoW Forever client forbids addons from registering it.)
    for idx, (npc_id, bname) in enumerate(RFC_BOSSES, 1):
        guid = boss_guid(npc_id, 389)
        lua.globals().E2E_FIRE("BOSS_KILL", 0, bname)
        # Firing ENCOUNTER_END right after BOSS_KILL for the same boss must NOT double-count s.bosses.
        lua.globals().E2E_FIRE("ENCOUNTER_END", 0, bname, 1, 5, 1)
        lua.eval("""function(g, id)
          GetLootSourceInfo = function() return g end
          E2E_LOOT = { { item = 14100 + id, name = 'RFC Drop ' .. id, quality = 2, link = '|cff1eff00|Hitem:' .. (14100 + id) .. '::::::::60:::::|h[RFC Drop ' .. id .. ']|h|r' } }
        end""")(guid, idx)
        lua.globals().E2E_FIRE("LOOT_OPENED")
        lua.globals().E2E_FIRE("LOOT_CLOSED")
        lua.globals().E2E_ADVANCE(20)

    # Target corpse fallback when GetLootSourceInfo is unavailable (nil) and lastBoss expired.
    lua.globals().E2E_ADVANCE(300)
    lua.execute("""
      GetLootSourceInfo = nil
      local origGuid, origName = UnitGUID, UnitName
      UnitGUID = function(u) if u == 'target' then return 'Creature-0-1-389-1-11520-00000099' end return origGuid(u) end
      UnitName = function(u) if u == 'target' then return 'Taragaman the Hungerer' end return origName(u) end
      E2E_LOOT = { { item = 14149, name = 'Subterranean Cape', quality = 2, link = '|cff1eff00|Hitem:14149::::::::60:::::|h[Subterranean Cape]|h|r' } }
    """)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    check(lua.eval("function(ns) local rs = ns.loot.current().rows return rs[#rs].boss end")(ns) == "Taragaman the Hungerer",
          label, "R4 target corpse fallback")

    # Unknown mob with no signal falls back to Trash (never drops the item).
    lua.execute("""
      local origGuid, origName = UnitGUID, UnitName
      UnitGUID = function(u) if u == 'target' then return 'Creature-0-1-389-1-11320-00000099' end return origGuid(u) end
      UnitName = function(u) if u == 'target' then return 'Ragefire Trogg' end return origName(u) end
      E2E_LOOT = { { item = 14150, name = 'Trogg Green', quality = 2, link = '|cff1eff00|Hitem:14150::::::::60:::::|h[Trogg Green]|h|r' } }
    """)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    check(lua.eval("function(ns) local rs = ns.loot.current().rows return rs[#rs].boss, rs[#rs].item end")(ns) == ("Trash", 14150),
          label, "R4 unknown mob falls back to Trash")


# ---------------------------------------------------------------- R5: LBRS vs UBRS in map 229
def r5_lbrs_ubrs_split(label):
    feed = make_feed([
        raid_entry(2, "UBRS Tonight", "Upper Blackrock Spire", 10, "ev-ubrs"),
        raid_entry(8, "LBRS Test Run", "Lower Blackrock Spire", 10, "ev-lbrs"),
    ])
    lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)

    # Real raid group (IsInRaid true, druid duoing bosses) inside map 229 with generic "Blackrock Spire" name.
    lua.execute("""
      E2E_RAID = { { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 3 end
      E2E_INSTANCE = { name = 'Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }
      E2E_SUBZONE = ''
      E2E_MINIMAP_ZONE = ''
    """ % DUO_GUID)

    # 1. Pre-boss trash drop starts tentative session with default label, then first LBRS boss (Omokk 9196) relabels it!
    lua.execute("""
      GetLootSourceInfo = function() return 'Creature-0-1-229-1-9199-00000001' end
      E2E_LOOT = { { item = 12600, name = 'Trash Blue', quality = 3, link = '|cff0070dd|Hitem:12600::::::::60:::::|h[Trash Blue]|h|r' } }
    """)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    pre = list(lua.eval("function(ns) local s = ns.loot.current() return s.id, s.instance, s.rows[1].boss, s.wingLocked end")(ns))
    check(pre[1] == "Upper Blackrock Spire" and pre[2] == "Trash" and pre[3] is None, label, "R5 tentative pre-boss session", pre)
    sid_lbrs = pre[0]

    # Kill & loot Highlord Omokk (9196): relabels SAME session to Lower Blackrock Spire and re-matches LBRS event!
    guid_omokk = boss_guid(9196, 229)
    lua.eval("""function(g)
      GetLootSourceInfo = function() return g end
      E2E_LOOT = { { item = 16670, name = 'Boots of Elements', quality = 3, link = '|cff0070dd|Hitem:16670::::::::60:::::|h[Boots of Elements]|h|r' } }
    end""")(guid_omokk)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    post = list(lua.eval("function(ns) local s = ns.loot.current() return s.id, s.instance, ns.loot.instanceLabel(s), s.group, s.event, s.wingLocked, #s.rows, s.rows[1].boss, s.rows[2].boss end")(ns))
    check(post == [sid_lbrs, "Lower Blackrock Spire", "Lower Blackrock Spire", 8, "ev-lbrs", True, 2, "Trash", "Highlord Omokk"],
          label, "R5 relabelled to LBRS on Omokk", post)

    # Check icon for LBRS and markReady payload points to LBRS group 8 / ev-lbrs.
    check(lua.eval("function(ns) return ns.ui.K.instanceIcon('Lower Blackrock Spire') == ns.ui.K.instanceIcon('Upper Blackrock Spire') end")(ns),
          label, "R5 LBRS icon matches BRS icon")
    lua.eval("function(ns) local s = ns.loot.current() for _, r in ipairs(s.rows) do ns.loot.edit(r.k, { wname = 'DruidDuo', method = 'MS' }) end end")(ns)
    ok_r, err_r = lua.eval("function(ns) local ok, err = ns.loot.markReady() return ok, err end")(ns)
    check(ok_r is True and err_r is None, label, "R5 LBRS markReady", ok_r, err_r)
    lbrs_str = lua.eval("function(ns) return GuildaddonDB.outbox['loot:' .. ns.loot.current().id].s end")(ns)
    _, _, _, env_lbrs = golden.decode(lbrs_str)
    check(env_lbrs["p"]["group"] == 8 and env_lbrs["p"]["event"] == "ev-lbrs" and golden.sig_ok(env_lbrs, harness.SECRET),
          label, "R5 LBRS loot string targets LBRS event", env_lbrs["p"])

    # /reload inside LBRS preserves Lower Blackrock Spire.
    lua.eval("function(ns) ns.testRaids.clearVisit() ns.loot.syncPlace() end")(ns)
    check(lua.eval("function(ns) local s = ns.loot.current() return s.id, s.instance, s.recording end")(ns) ==
          (sid_lbrs, "Lower Blackrock Spire", True), label, "R5 /reload inside LBRS preserves label")

    # 2. Same night: leave LBRS, enter map 229 later for UBRS -> MUST NOT merge with LBRS session!
    harness.leave_instance(lua)
    harness.zone_change(lua)
    check(lua.eval("function(ns) return ns.loot.current().recording end")(ns) is False, label, "R5 paused on leave")

    lua.execute("E2E_INSTANCE = { name = 'Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }")
    harness.zone_change(lua)
    # Kill & loot Pyroguard Emberseer (9816): creates a SEPARATE UBRS session!
    guid_emb = boss_guid(9816, 229)
    lua.eval("""function(g)
      GetLootSourceInfo = function() return g end
      E2E_LOOT = { { item = 12927, name = 'Truestrike Shoulders', quality = 3, link = '|cff0070dd|Hitem:12927::::::::60:::::|h[Truestrike Shoulders]|h|r' } }
    end""")(guid_emb)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    ubrs_st = list(lua.eval("function(ns) local s = ns.loot.current() return s.id, s.instance, s.group, s.event, #ns.loot.sessions(), #s.rows, s.rows[1].boss end")(ns))
    check(ubrs_st[0] != sid_lbrs and ubrs_st[1:] == ["Upper Blackrock Spire", 2, "ev-ubrs", 2, 1, "Pyroguard Emberseer"],
          label, "R5 UBRS same night creates separate session (not merged with LBRS)", ubrs_st)

    # 3. Verify ALL 14 LBRS creature IDs resolve to Lower Blackrock Spire and ALL UBRS IDs resolve to Upper Blackrock Spire.
    for npc_id, bname in LBRS_BOSSES:
        b, w = lua.eval("function(ns, id) local b = ns.testRaids.bossByNpc(id) return b and b.name, ns.testRaids.wingForNpc(id) end")(ns, npc_id)
        check((b, w) == (bname, "Lower Blackrock Spire"), label, "R5 LBRS NPC", npc_id, b, w)
    for npc_id, bname, _ in UBRS_BOSSES:
        w = lua.eval("function(ns, id) return ns.testRaids.wingForNpc(id) end")(ns, npc_id)
        check(w == "Upper Blackrock Spire", label, "R5 UBRS NPC", npc_id, bname, w)

    # 4. Subzone signal (b): Lower subzone labels session before any boss kill.
    lua2, ns2 = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua2)
    lua2.eval("function(ns) ns.feed.verifyNow() end")(ns2)
    lua2.execute("""
      E2E_RAID = { { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 3 end
      E2E_INSTANCE = { name = 'Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }
      E2E_SUBZONE = 'Lower Blackrock Spire'
      GetLootSourceInfo = function() return 'Creature-0-1-229-1-9199-00000001' end
      E2E_LOOT = { { item = 12600, name = 'Trash Blue', quality = 3, link = '|cff0070dd|Hitem:12600::::::::60:::::|h[Trash Blue]|h|r' } }
    """ % DUO_GUID)
    lua2.globals().E2E_FIRE("LOOT_OPENED")
    check(lua2.eval("function(ns) local s = ns.loot.current() return s.instance, s.group, s.event end")(ns2) ==
          ("Lower Blackrock Spire", 8, "ev-lbrs"), label, "R5 subzone signal labels LBRS")

    # 5. LBRS in 5-man party mode (IsInRaid false, typ party, map 229) also records as Lower Blackrock Spire.
    lua3, ns3 = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=True)
    harness.login(lua3)
    lua3.eval("function(ns) ns.feed.verifyNow() end")(ns3)
    lua3.execute("""
      E2E_PARTY = { { 'PartyPal', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 2 end
      E2E_INSTANCE = { name = 'Blackrock Spire', typ = 'party', mapId = 229, max = 5 }
    """ % PARTY_GUID)
    guid_wyrm = boss_guid(9568, 229)
    lua3.eval("""function(g)
      GetLootSourceInfo = function() return g end
      E2E_LOOT = { { item = 13143, name = 'Mark of the Dragon Lord', quality = 3, link = '|cff0070dd|Hitem:13143::::::::60:::::|h[Mark of the Dragon Lord]|h|r' } }
    end""")(guid_wyrm)
    lua3.globals().E2E_FIRE("LOOT_OPENED")
    check(lua3.eval("function(ns) local s = ns.loot.current() return s.instance, s.group, s.rows[1].boss end")(ns3) ==
          ("Lower Blackrock Spire", 8, "Overlord Wyrmthalak"), label, "R5 LBRS in party mode")


# ---------------------------------------------------------------- R6: Raid-mode regression
def r6_raid_regression(label):
    feed = make_feed([
        raid_entry(2, "UBRS Tonight", "Upper Blackrock Spire", 10, "ev-ubrs"),
        raid_entry(4, "MC Raid", "Molten Core", 40, "ev-mc"),
    ])
    for flag in (False, True):
        lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=feed, test_raids=flag)
        harness.login(lua)
        lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
        lua.execute("""
          E2E_CHAT = {}
          SendChatMessage = function(m, ch) E2E_CHAT[#E2E_CHAT+1] = { m = m, ch = ch } end
          E2E_RAID = { { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }
          E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
          GetLootThreshold = function() return 3 end
          E2E_INSTANCE = { name = 'Upper Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }
        """ % DUO_GUID)
        # UBRS non-ENCOUNTER_END boss (Jed Runewatcher 10509) still records with enc 10509 under UBRS.
        lua.execute("""
          GetLootSourceInfo = function() return 'Creature-0-1-229-1-10509-00000001' end
          E2E_LOOT = { { item = 12930, name = 'Briarwood Reed', quality = 3, link = '|cff0070dd|Hitem:12930::::::::60:::::|h[Briarwood Reed]|h|r' } }
        """)
        lua.globals().E2E_FIRE("LOOT_OPENED")
        st = list(lua.eval("function(ns) local s = ns.loot.current() return s.instance, s.group, s.event, s.rows[1].boss, s.rows[1].enc, ns.group.chatChannel() end")(ns))
        check(st == ["Upper Blackrock Spire", 2, "ev-ubrs", "Jed Runewatcher", 10509, "RAID"],
              label, "R6 UBRS regression flag=%s" % flag, st)
        lua.eval("function(ns) ns.loot.announce(1) end")(ns)
        check(lua.eval("function() return E2E_CHAT[#E2E_CHAT].ch end")() == "RAID", label, "R6 RAID chat channel")


# ---------------------------------------------------------------- R7: the combat log is never registered
def r7_no_combat_log(label):
    import glob
    addon_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon")
    hits = []
    for path in glob.glob(os.path.join(addon_dir, "**", "*.lua"), recursive=True) + glob.glob(os.path.join(addon_dir, "*.toc*")):
        with open(path, encoding="utf-8") as fh:
            if "COMBAT_LOG_EVENT_UNFILTERED" in fh.read():
                hits.append(os.path.relpath(path, addon_dir))
    check(hits == [], label, "R7 no addon file mentions COMBAT_LOG_EVENT_UNFILTERED", hits)
    for flag in (False, True):
        lua, ns = harness.new(label, t0=T_BASE + 60, test_raids=flag)
        harness.login(lua)
        check(lua.eval("function() return E2E_REGISTERED('COMBAT_LOG_EVENT_UNFILTERED') end")() is not True,
              label, "R7 combat log not registered flag=%s" % flag)

    # ENCOUNTER_END alone (no BOSS_KILL) records an RFC boss kill in a test-flag party.
    lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=make_feed([raid_entry(7, "RFC Sanity Check", "Ragefire Chasm", 5, "ev-rfc")]), test_raids=True)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("""
      E2E_PARTY = { { 'PartyPal', 'PALADIN', '%s' } }
      E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
      GetLootThreshold = function() return 2 end
      E2E_INSTANCE = { name = 'Ragefire Chasm', typ = 'party', mapId = 389, max = 5 }
      GetLootSourceInfo = function() return 'Creature-0-1-389-1-11517-00000001' end
      E2E_LOOT = { { item = 14101, name = 'RFC Drop 1', quality = 2, link = '|cff1eff00|Hitem:14101::::::::60:::::|h[RFC Drop 1]|h|r' } }
    """ % PARTY_GUID)
    lua.globals().E2E_FIRE("ENCOUNTER_END", 0, "Oggleflint", 1, 5, 1)
    lua.globals().E2E_FIRE("LOOT_OPENED")
    res = list(lua.eval("function(ns) local s = ns.loot.current() return s and s.bosses, s and s.rows[1].boss end")(ns))
    check(res == [1, "Oggleflint"], label, "R7 ENCOUNTER_END records RFC boss", res)


TESTS = [r1_flag_off, r2_flag_on_and_toggle, r3_party_rfc_threshold_and_ml,
         r4_rfc_boss_detection, r5_lbrs_ubrs_split, r6_raid_regression,
         r7_no_combat_log]


def main():
    for label in ("luajit", "lua51"):
        for fn in TESTS:
            fn(label)
    print("test-raids tests passed (%d x 2 runtimes)" % len(TESTS))


if __name__ == "__main__":
    main()
