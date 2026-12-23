"""A14 addon sync requirement tests (contract/SPEC.md 3.3.9-3.7; mockups README "Sync design"). Both runtimes.

R1  signup v2 strings match the site's golden files (decoded canonical envelope and HMAC).
R2  loot strings carry the site's v1 golden envelope unchanged (a list without master-loot decisions); since the master-loot
    task they go out as `loot` v2 (contract/SPEC.md 3.8), whose envelope has no version, so only the header differs.
R3  signup v2 rules: spec of the character's class, note <= 140 characters, withdraw, one entry per raid.
R4  feed reader: Feed.lua sections verified before use; kid, rev, scope, newest-t and bad-signature rules; no key = nothing.
R5  feed verification is sliced over frames, verified once per (name, rev) and cached for the right character only.
R6  outbox states from feed receipts: Pending, Sent, Accepted, Refused (with reason), Conflict, Expired.
R7  A9: link-ok and signups imports need the site's Ed25519 signature; a build without the key refuses them.
R8  link v2 goes to the outbox for the uploader and is never relayed; the feed's me.links confirms it.
R9  loot tracker: sessions, chat parsing with the client's locale strings, rolls, master loot, review checks, who may send,
    toast defaults.
R10 guild relay: beacon, request, 240-byte chunks under the 255-byte limit and 600 B/s, verification on receipt, no chars:
    sections, outbox strings carried unchanged and acknowledged, paused in combat, reassembly timeout.
R11 (owner round 3) failed relay pushes stay queued and are retried: roster updates, online notices, beacons and a
    backing-off timer; one transfer in flight; marked only on an ack; every attempt in the sync log.
R12 (owner round 3) account-wide SavedVariables: an account id made once, character GUID and account id on outbox entries,
    toons and loot recordings; old roll and scale settings migrate once.
R13 raid roles (site src/lib/raid-roles.ts): Tank, Healer, DPS; MELEE and RANGED read as DPS. signup v2 carries an optional
    `role` (TANK, HEALER or DPS; anything else is refused with reason "role"); without it the payload is the older one;
    withdraw is unchanged; a pending entry without a role (older addon) still loads and sends.
R14 relay bulk send: uses the compression library from the addon table or from LibStub; if it is missing, the transfer
    is sent uncompressed with one sync-log warning and does not throw, and the receiver still accepts it.
R15 secret chat values (WoW Forever / Midnight): issecretvalue / canaccessvalue; a secret CHAT_MSG_SYSTEM / CHAT_MSG_LOOT
    / CHAT_MSG_RAID / CHAT_MSG_ADDON payload is skipped without throwing; a normal string still parses; older clients
    without those globals are unchanged.
R16 link confirmation without the uploader: the guild `chars` section (relayable; `me` never is) confirms a waiting link
    string. With the site's `linkedAt`: listed and linkedAt >= the string's time - 600 (first link and relink). On an older
    site (no `linkedAt`): listed, and not listed when the string was made. A relayed section flips the chip live; me.links
    still works (R8).
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "contract", "golden")
GOLD_GUID = "Player-1234-0ABCDEF1"
GOLD_T = 1764547200
FEED_LUA = open(os.path.join(ROOT, "feed", "feed.v1.lua"), encoding="utf-8").read()
BAD_FEED = json.load(open(os.path.join(ROOT, "feed", "feed.v1.bad-sig.json"), encoding="utf-8"))


def gold(name):
    s = open(os.path.join(ROOT, "strings", name + ".txt"), encoding="utf-8").read().strip()
    return golden.decode(s)


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def lua_list(t):
    return [t[i] for i in range(1, len(t) + 1)] if t is not None else []


def priest(lua, ns, version="0.3.0"):
    """The golden files' character: Testchar of realm Example, a level 60 priest, Player-1234-0ABCDEF1."""
    lua.execute('UnitFullName = function() return "Testchar", "Example" end UnitClass = function() return "Priest", "PRIEST" end')
    ns.version = version


def fixed_id(lua, ns, hexid):
    lua.eval("function(ns, h) local orig = ns.randomHex ns.randomHex = function(n) if n == 16 then ns.randomHex = orig return h end return orig(n) end end")(ns, hexid)


def decoded(s):
    _, _, text, env = golden.decode(s)
    return text, env


# ---------- R1, R2: producers against the site golden ----------
def r1_signup_golden(label):
    for name, hexid, t, call in [("signup.v2.set", "00112233445566778899aabbccddeeff", GOLD_T, "set"),
                                 ("signup.v2.withdraw", "0123456789abcdef0123456789abcdef", GOLD_T + 60, "withdraw")]:
        lua, ns = harness.new(label, guid=GOLD_GUID, t0=t)
        priest(lua, ns)
        harness.login(lua)
        fixed_id(lua, ns, hexid)
        if call == "set":
            ok = lua.eval("function(ns, g) return ns.signup.set(g, 2, 'Holy', '  Late on Tuesday ') end")(ns, GOLD_GUID)
        else:
            ok = lua.eval("function(ns, g) return ns.signup.withdraw(g, 2) end")(ns, GOLD_GUID)
        check(ok is True, label, "R1", name, "not made", ok)
        s = lua.eval("function() return GuildaddonDB.outbox['signup:2'].s end")()
        check(s.startswith("!BF:signup:v2:"), label, "R1", name, s[:20])
        _, _, gtext, genv = gold(name)
        text, env = decoded(s)
        check(env == genv, label, "R1", name, "envelope differs", env, genv)
        check(text == golden.canonical(env), label, "R1", name, "not canonical")
        check(env["sig"] == genv["sig"] and golden.sig_ok(env, harness.SECRET), label, "R1", name, "HMAC")


def loot_session_lua():
    return r'''function(ns)
      local s = { id = "s1", group = 2, event = "cgoldenevent0000000000000", raid = "Example raid", instance = "Molten Core",
        startedAt = 1764540000, recording = true, rows = {
        { k = "0123456789abcdef", boss = "Ragnaros", enc = 672, item = 17204, name = "Eye of Sulfuras", note = "Council vote",
          winner = "Player-1234-0ABCDEF2", wname = "Testwin", method = "MS", at = 1764543600, ed = 1764543600, rolls = {} },
        { k = "89abcdef01234567", boss = "Ragnaros", enc = 672, item = 16922, name = "Leggings of Transcendence", method = "TIER",
          winner = "Player-1234-0ABCDEF1", was = "Player-1234-0ABCDEF3", at = 1764543700, ed = 1764545400, rolls = {} },
        { k = "fedcba9876543210", boss = "Golemagg the Incinerator", enc = 670, item = 17203, method = "BANK", gone = true,
          winner = "Player-1234-0ABCDEF3", at = 1764540000, ed = 1764546300, rolls = {} } } }
      GuildaddonDB.loot.sessions.s1 = s
      GuildaddonDB.loot.current = "s1"
      return s
    end'''


def r2_loot_golden(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T)
    priest(lua, ns)
    harness.login(lua)
    lua.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    s = lua.eval(loot_session_lua())(ns)
    fixed_id(lua, ns, "fedcba9876543210fedcba9876543210")
    ok = lua.eval("function(ns, s) return ns.loot.markReady(s) end")(ns, s)
    check(ok is True, label, "R2 markReady", ok)
    out = lua.eval("function() return GuildaddonDB.outbox['loot:s1'].s end")()
    check(out.startswith("!BF:loot:v2:"), label, "R2", out[:20])
    _, _, _, genv = gold("loot.v1")
    text, env = decoded(out)
    check(env == genv, label, "R2 envelope differs", json.dumps(env, sort_keys=True), json.dumps(genv, sort_keys=True))
    check(text == golden.canonical(env) and env["sig"] == genv["sig"], label, "R2 canonical/HMAC")


# ---------- R3: signup rules ----------
def r3_signup_rules(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T)
    priest(lua, ns)
    harness.login(lua)
    f = lua.eval("function(ns, ...) return ns.signup.set(...) end")
    r = lambda *a: list(f(ns, *a)) if isinstance(f(ns, *a), tuple) else [f(ns, *a)]
    check(r(GOLD_GUID, 2, "Fury", "") == [None, "spec"], label, "R3 spec of another class", r(GOLD_GUID, 2, "Fury", ""))
    check(r(GOLD_GUID, 2, "Holy", "x" * 141) == [None, "note"], label, "R3 note 141")
    check(r(GOLD_GUID, 2, "Holy", "é" * 140) == [True], label, "R3 note 140 multibyte")
    _, env = decoded(lua.eval("function() return GuildaddonDB.outbox['signup:2'].s end")())
    check(env["p"] == {"group": 2, "op": "set", "spec": "Holy", "note": "é" * 140, "level": 60}, label, "R3 payload", env["p"])
    check(r(GOLD_GUID, 2, "Discipline", "") == [True], label, "R3 edit")
    _, env = decoded(lua.eval("function() return GuildaddonDB.outbox['signup:2'].s end")())
    check("note" not in env["p"] and env["p"]["spec"] == "Discipline", label, "R3 empty note left out", env["p"])
    st = lua.eval("function(ns) local a, b = ns.signup.status(2) return a, b and b.spec end")(ns)
    check(list(st) == ["pending", "Discipline"], label, "R3 status pending", st)
    n = lua.eval("function() local n = 0 for k in pairs(GuildaddonDB.outbox) do n = n + 1 end return n end")()
    check(n == 1, label, "R3 one outbox entry per raid", n)
    # The panel lists linked characters of this account; level 60 only can sign up.
    lua.execute("GuildaddonDB.chars['Player-1234-0ABCDEF9'] = { secret = string.rep('33', 32) } "
                "GuildaddonDB.toons['Player-1234-0ABCDEF9'] = { name = 'Testalt', realm = 'Example', class = 'WARRIOR', level = 42 }")
    el = lua.eval("function(ns) local t = {} for _, e in ipairs(ns.signup.eligible()) do t[#t+1] = e.name .. ':' .. tostring(e.ok) .. ':' .. tostring(e.why) end return table.concat(t, ',') end")(ns)
    check(el == "Testchar:true:nil,Testalt:false:level", label, "R3 eligible", el)
    # Signing as another linked character of this account uses that character's identity and secret.
    lua.execute("GuildaddonDB.toons['Player-1234-0ABCDEF9'].level = 60")
    ok = f(ns, "Player-1234-0ABCDEF9", 3, "Protection", "")
    _, env = decoded(lua.eval("function() return GuildaddonDB.outbox['signup:3'].s end")())
    check(ok is True and env["char"] == {"guid": "Player-1234-0ABCDEF9", "name": "Testalt", "realm": "Example"}, label, "R3 alt", env["char"])
    check(golden.sig_ok(env, "33" * 32), label, "R3 alt signed with its own secret")


# ---------- R13: raid role on sign-ups ----------
def r13_signup_role(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T)
    priest(lua, ns)
    harness.login(lua)
    # the helper: exactly Tank, Healer, DPS; old four-way values collapse; case and spaces don't matter; unknown is nil
    rr = lua.eval("function(ns, v) return ns.raidRole(v) end")
    cases = {"TANK": "TANK", "healer": "HEALER", "DPS": "DPS", "dps": "DPS", "MELEE": "DPS", " Ranged ": "DPS", "none": None, "": None}
    for v, want in cases.items():
        check(rr(ns, v) == want, label, "R13 raidRole", repr(v), rr(ns, v))
    check(rr(ns, None) is None and rr(ns, 3) is None, label, "R13 raidRole nil and non-strings")
    check(lua_list(lua.eval("function(ns) return ns.RAID_ROLES end")(ns)) == ["TANK", "HEALER", "DPS"], label, "R13 raid roles in order")
    labels = lua.eval("function(ns) local t = {} for _, r in ipairs(ns.RAID_ROLES) do t[#t + 1] = ns.RAID_ROLE_LABEL[r] end return table.concat(t, ',') end")(ns)
    check(labels == "Tank,Healer,DPS", label, "R13 labels", labels)
    # a spec's role collapsed: what a sign-up starts with
    sr = lua.eval("function(ns, c, s) return ns.raidRole(ns.specRole(c, s)) end")
    for c, sp, want in [("PRIEST", "Shadow", "DPS"), ("PRIEST", "Holy", "HEALER"), ("PALADIN", "Protection", "TANK"), ("WARRIOR", "Protection", "TANK"),
                        ("WARRIOR", "Fury", "DPS"), ("DRUID", "Feral (Cat)", "DPS"), ("DRUID", "Feral (Bear)", "TANK")]:
        check(sr(ns, c, sp) == want, label, "R13 spec role", c, sp, sr(ns, c, sp))
    f = lua.eval("function(ns, ...) return ns.signup.set(...) end")
    def r(*a):
        v = f(ns, *a)
        return list(v) if isinstance(v, tuple) else [v]
    entry = lambda k="signup:2": lua.eval("function(k) return GuildaddonDB.outbox[k] end")(k)
    # the role goes next to spec, level and note
    check(r(GOLD_GUID, 2, "Shadow", "", "DPS") == [True], label, "R13 set with role")
    e = entry()
    _, env = decoded(e.s)
    check(env["p"] == {"group": 2, "op": "set", "spec": "Shadow", "level": 60, "role": "DPS", "dpsType": "ranged"}, label, "R13 payload with role and dpsType", env["p"])
    check(golden.sig_ok(env, harness.SECRET), label, "R13 signed")
    check(e.args.role == "DPS" and e.args.spec == "Shadow" and e.args.op == "set", label, "R13 role in outbox args")
    check(e.sub == "Testchar · Shadow · DPS", label, "R13 row sub", e.sub)
    check(r(GOLD_GUID, 2, "Holy", "Late", "TANK") == [True], label, "R13 any of the three")
    _, env = decoded(entry().s)
    check(env["p"]["role"] == "TANK" and env["p"]["note"] == "Late" and env["p"]["spec"] == "Holy" and env["p"].get("dpsType") is None,
          label, "R13 role and note, no dpsType on a tank", env["p"])
    # dpsType helper: only Druid and Shaman choose; Hunters are always ranged, including Survival
    dt = lua.eval("function(ns, c, s) return ns.dpsType(c, s) end")
    choice = lua.eval("function(ns, c) return ns.dpsTypeChoice(c) end")
    for c, sp, want in [
        ("DRUID", "Feral (Cat)", "melee"), ("DRUID", "Feral (Bear)", "melee"), ("DRUID", "Balance", "ranged"),
        ("DRUID", "Restoration", "ranged"), ("SHAMAN", "Enhancement", "melee"), ("SHAMAN", "Elemental", "ranged"),
        ("SHAMAN", "Restoration", "ranged"), ("HUNTER", "Survival", "ranged"), ("HUNTER", "Marksmanship", "ranged"),
        ("HUNTER", "Beast Mastery", "ranged"), ("WARRIOR", "Fury", "melee"), ("WARRIOR", "Protection", "melee"),
        ("PRIEST", "Shadow", "ranged"), ("PRIEST", "Holy", "ranged"), ("ROGUE", "Combat", "melee"),
        ("MAGE", "Frost", "ranged"), ("PALADIN", "Retribution", "melee"),
    ]:
        check(dt(ns, c, sp) == want, label, "R13 dpsType", c, sp, dt(ns, c, sp), want)
    check(choice(ns, "DRUID") is True and choice(ns, "SHAMAN") is True, label, "R13 dpsTypeChoice hybrids")
    for c in ("HUNTER", "WARRIOR", "PRIEST", "MAGE", "ROGUE", "PALADIN", "WARLOCK", None):
        check(not choice(ns, c), label, "R13 no dpsTypeChoice", c)
    # Hunter stays ranged even if the feed labels Survival as MELEE
    lua.eval("""function(ns)
      ns.CLASS_SPECS.HUNTER = { { label = "Beast Mastery", role = "RANGED" }, { label = "Marksmanship", role = "RANGED" },
        { label = "Survival", role = "MELEE" } }
    end""")(ns)
    check(dt(ns, "HUNTER", "Survival") == "ranged", label, "R13 Hunter Survival always ranged")
    # explicit dpsType, refused values, and a hybrid override
    check(r(GOLD_GUID, 2, "Shadow", "", "DPS", "melee") == [True], label, "R13 priest can still send a type")
    _, env = decoded(entry().s)
    check(env["p"]["dpsType"] == "melee", label, "R13 explicit dpsType", env["p"])
    lua.execute("GuildaddonDB.outbox = {}")
    check(r(GOLD_GUID, 2, "Shadow", "", "DPS", "MELEE") == [True], label, "R13 MELEE reads as melee")
    _, env = decoded(entry().s)
    check(env["p"]["dpsType"] == "melee", label, "R13 MELEE stored as melee", env["p"])
    lua.execute("GuildaddonDB.outbox = {}")
    for bad in ("DPS", "tank", "", 1, True):
        check(r(GOLD_GUID, 2, "Shadow", "", "DPS", bad) == [None, "dpsType"], label, "R13 dpsType refused", repr(bad))
    check(entry() is None, label, "R13 refused dpsType queues nothing")
    # anything else is refused with reason "role", nothing queued
    lua.execute("GuildaddonDB.outbox = {}")
    for bad in ("MELEE", "RANGED", "dps", "Tank", "", "NONE", 1, True):
        check(r(GOLD_GUID, 2, "Holy", "", bad) == [None, "role"], label, "R13 role refused", repr(bad), r(GOLD_GUID, 2, "Holy", "", bad))
    check(entry() is None, label, "R13 refused role queues nothing")
    # spec is still required, checked first
    check(r(GOLD_GUID, 2, None, "", "DPS") == [None, "spec"], label, "R13 spec still required")
    check(r(GOLD_GUID, 2, "Fury", "", "DPS") == [None, "spec"], label, "R13 spec of another class")
    # no role: exactly the older payload (no role key)
    check(r(GOLD_GUID, 2, "Holy", "", None) == [True], label, "R13 set without role")
    _, env = decoded(entry().s)
    check(env["p"] == {"group": 2, "op": "set", "spec": "Holy", "level": 60}, label, "R13 no role, old payload", env["p"])
    check(entry().sub == "Testchar · Holy" and entry().args.role is None, label, "R13 no role, old sub", entry().sub)
    # withdraw unchanged after a sign-up with a role
    r(GOLD_GUID, 2, "Shadow", "", "DPS")
    check(lua.eval("function(ns, g) return ns.signup.withdraw(g, 2) end")(ns, GOLD_GUID) is True, label, "R13 withdraw")
    _, env = decoded(entry().s)
    check(env["p"] == {"group": 2, "op": "withdraw"}, label, "R13 withdraw payload unchanged", env["p"])
    check(entry().args.role is None, label, "R13 withdraw args have no role")
    # a pending entry written by an older addon (args without role) still loads and sends without a role
    r(GOLD_GUID, 5, "Holy", "", None)
    lua.execute("local e = GuildaddonDB.outbox['signup:5'] e.args = { op = 'set', spec = 'Holy', note = 'old' } e.sub = 'Testchar · Holy'")
    st = lua.eval("function(ns) local a, b = ns.signup.status(5) return a, b.spec, b.role, b.op, b.guid end")(ns)
    check(list(st) == ["pending", "Holy", None, "set", GOLD_GUID], label, "R13 old pending entry loads", st)
    lua.execute("GuildaddonDB.outbox['signup:5'].state = 'Conflict'")
    check(lua.eval("function(ns) return ns.signup.sendMine(5) end")(ns) is True, label, "R13 old entry Send mine")
    _, env = decoded(entry("signup:5").s)
    check(env["p"] == {"group": 5, "op": "set", "spec": "Holy", "note": "old", "level": 60}, label, "R13 old entry re-signed without role", env["p"])
    # Send mine keeps a role the entry has
    r(GOLD_GUID, 6, "Shadow", "", "HEALER")
    lua.execute("GuildaddonDB.outbox['signup:6'].state = 'Conflict'")
    lua.eval("function(ns) return ns.signup.sendMine(6) end")(ns)
    _, env = decoded(entry("signup:6").s)
    check(env["p"]["role"] == "HEALER" and entry("signup:6").args.role == "HEALER", label, "R13 Send mine keeps the role", env["p"])
    st = lua.eval("function(ns) local a, b = ns.signup.status(6) return a, b.role end")(ns)
    check(list(st) == ["pending", "HEALER"], label, "R13 status carries the role", st)


# ---------- R4, R5: feed reader ----------
def sections(lua, ns):
    return sorted(lua_list(lua.eval("function(ns) local t = {} for k in pairs(ns.feed.sections()) do t[#t+1] = k end return t end")(ns)))


ALL = ["chars", "loot", "me", "officer", "raids", "receipts", "rosters", "specs"]
GUILD = ["chars", "loot", "raids", "receipts", "rosters", "specs"]


def r4_feed_rules(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    check(sections(lua, ns) == ALL, label, "R4 all sections", sections(lua, ns))
    check(lua.eval("function(ns) return ns.feed.get('raids').raids[1].instance end")(ns) == "Molten Core", label, "R4 parsed")
    check(lua.eval("function(ns) return ns.feed.isOfficer() end")(ns) is True, label, "R4 officer")
    check(lua.eval("function(ns) return ns.feed.uploaderHere() end")(ns) is True, label, "R4 uploader here")
    # Another character on the same account: the chars: sections are not for it.
    lua, ns = harness.new(label, guid="Player-1234-0ABCDEF3", t0=GOLD_T + 60, feed_lua=FEED_LUA)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    check(sections(lua, ns) == GUILD, label, "R4 chars scope", sections(lua, ns))
    # A bad signature drops that section only.
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=golden.feed_lua(BAD_FEED))
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    check(sections(lua, ns) == [x for x in ALL if x != "raids"], label, "R4 bad sig", sections(lua, ns))
    # Another key (kid mismatch) or no key at all: nothing is used.
    other = signing.ed25519_ref.secret_to_public(bytes(32)).hex()
    for key in (other, ""):
        lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA, pubkey=key)
        harness.login(lua)
        lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
        check(sections(lua, ns) == [], label, "R4 key", key[:8], sections(lua, ns))
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA, pubkey="")
    check(lua.eval("function(ns) return ns.feed.available() end")(ns) is False, label, "R4 available without key")
    # rev must match the body; an older section never replaces a newer one; a newer one does.
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    offer = lua.eval("function(ns, s) local r = ns.feed.offer(s, 'file') ns.feed.verifyNow() return r end")
    def tbl(d):
        return lua.table_from({k: v for k, v in d.items()})
    old = signing.section("raids", "guild", GOLD_T - 10, {"raids": []})
    check(offer(ns, tbl(old)) == "older", label, "R4 older")
    bad = dict(signing.section("raids", "guild", GOLD_T + 10, {"raids": []}), rev="0" * 16)
    check(offer(ns, tbl(bad)) == "rev", label, "R4 rev")
    new = signing.section("raids", "guild", GOLD_T + 10, {"raids": []})
    check(offer(ns, tbl(new)) == "queued", label, "R4 newer queued")
    check(lua.eval("function(ns) return #ns.feed.get('raids').raids end")(ns) == 0, label, "R4 newer wins")
    forged = dict(signing.section("chars", "guild", GOLD_T + 10, {"chars": []}, seed=bytes(32)))
    offer(ns, tbl(forged))
    check(lua.eval("function(ns) return #ns.feed.get('chars').chars end")(ns) == 3, label, "R4 forged section dropped")
    # A relayed chars: section is never used, even for the right character.
    me = signing.section("me", "chars:" + GOLD_GUID, GOLD_T + 10, {"chars": []})
    r = lua.eval("function(ns, s) return ns.feed.offer(s, 'relay:Testwin') end")(ns, tbl(me))
    check(r == "scope", label, "R4 relayed chars:", r)
    # The Lua 5.1 lexer refuses "[[" in a level-0 long string: the writer's rule picks level 1 and the file loads.
    tricky = signing.feed([signing.section("raids", "guild", GOLD_T, {"raids": [], "x": [[1, 2]], "y": "]]"})])
    text = golden.feed_lua(tricky).replace("GuildaddonFeed", "GuildaddonFeed")
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=text)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    check(lua.eval("function(ns) return ns.feed.get('raids').y end")(ns) == "]]", label, "R4 long bracket")


def r5_feed_slices_and_cache(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    lua.eval("""function(ns)
      E2E_JOBS, E2E_STEPS = 0, 0
      local mk = ns.ed25519Job
      ns.ed25519Job = function(...)
        E2E_JOBS = E2E_JOBS + 1
        local j = mk(...)
        local step = j.step
        j.step = function(self, b) E2E_STEPS = E2E_STEPS + 1 return step(self, b) end
        return j
      end
    end""")(ns)
    harness.login(lua)
    check(sections(lua, ns) == [], label, "R5 nothing used before verification")
    lua.globals().E2E_ADVANCE(0)
    g = lua.globals()
    check(sections(lua, ns) == ALL, label, "R5 verified over frames", sections(lua, ns))
    check(g.E2E_JOBS == 8 and g.E2E_STEPS > 8, label, "R5 sliced", g.E2E_JOBS, g.E2E_STEPS)
    db = lua.eval("function() return GuildaddonDB end")()
    check(sorted(lua_list(lua.eval("function(t) local r = {} for k in pairs(t) do r[#r+1] = k end return r end")(db.feedCache.guild))) == GUILD,
          label, "R5 guild cache")
    # Next login with the same Feed.lua: nothing verified again.
    lua.eval("function(ns) E2E_JOBS = 0 ns.feed.load() ns.feed.verifyNow() end")(ns)
    check(g.E2E_JOBS == 0 and sections(lua, ns) == ALL, label, "R5 once per name+rev", g.E2E_JOBS)
    # The cache serves the next session without Feed.lua, and only this character gets its chars: sections.
    dump = lua.eval("""function()
      local function ser(v, out)
        if type(v) == "table" then out[#out+1] = "{" for k, x in pairs(v) do out[#out+1] = "[" ser(k, out) out[#out+1] = "]=" ser(x, out) out[#out+1] = "," end out[#out+1] = "}"
        elseif type(v) == "string" then out[#out+1] = string.format("%q", v) else out[#out+1] = tostring(v) end
      end
      local out = {} ser(GuildaddonDB, out) return table.concat(out)
    end""")()
    for guid, want in [(GOLD_GUID, ALL), ("Player-1234-0ABCDEF3", GUILD)]:
        lua2, ns2 = harness.new(label, guid=guid, t0=GOLD_T + 3600, db=dump)
        harness.login(lua2)
        check(sections(lua2, ns2) == want, label, "R5 cache for", guid, sections(lua2, ns2))
        check(lua2.eval("function(ns) return ns.feed.uploaderHere() end")(ns2) is False, label, "R5 no Feed.lua: no uploader")


# ---------- R6: outbox states ----------
def r6_outbox(label):
    # The golden feed's receipts: the signup 0011.. refused (level); the loot list fedc.. accepted, 1 entry superseded.
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T - 600)
    priest(lua, ns)
    harness.login(lua)
    fixed_id(lua, ns, "00112233445566778899aabbccddeeff")
    lua.eval("function(ns, g) ns.signup.set(g, 2, 'Holy', '') end")(ns, GOLD_GUID)
    lua.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    s = lua.eval(loot_session_lua())(ns)
    fixed_id(lua, ns, "fedcba9876543210fedcba9876543210")
    lua.eval("function(ns, s) ns.loot.markReady(s) end")(ns, s)
    lua.eval("function(ns, g) ns.signup.set(g, 7, 'Shadow', '') end")(ns, GOLD_GUID)  # no receipt for this one
    st = lambda: {k: lua.eval("function(k) local e = GuildaddonDB.outbox[k] return e and e.state end")(k) for k in ("signup:2", "loot:s1", "signup:7")}
    check(st() == {"signup:2": "Pending", "loot:s1": "Pending", "signup:7": "Pending"}, label, "R6 pending", st())
    check(lua.eval("function(ns) return ns.outbox.waiting() end")(ns) == 3, label, "R6 waiting")
    # Next login: Feed.lua written after the strings by this PC's uploader, with receipts.
    dump = lua.eval("function(ns) return ns.jsonEncode(GuildaddonDB.outbox) end")(ns)
    lua2, ns2 = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    priest(lua2, ns2)
    lua2.eval("function(ns, j) GuildaddonDB.outbox = ns.jsonDecode(j) end")(ns2, dump)
    lua2.execute("GuildaddonDB.loot = { sessions = {} }")
    lua2.eval(loot_session_lua())(ns2)
    lua2.eval("function() for _, r in ipairs(GuildaddonDB.loot.sessions.s1.rows) do r.sentAt = 1764546900 end end")()
    harness.login(lua2)
    lua2.eval("function(ns) ns.feed.verifyNow() end")(ns2)
    st2 = {k: lua2.eval("function(k) local e = GuildaddonDB.outbox[k] return e and e.state end")(k) for k in ("signup:2", "loot:s1", "signup:7")}
    check(st2 == {"signup:2": "Refused", "loot:s1": "Accepted", "signup:7": "Sent"}, label, "R6 receipts", st2)
    why = lua2.eval("function(ns) return ns.outbox.reasonText(GuildaddonDB.outbox['signup:2']) end")(ns2)
    check("level 60" in why, label, "R6 reason", why)
    rows = lua2.eval("function(ns) local t = {} for _, r in ipairs(GuildaddonDB.loot.sessions.s1.rows) do t[#t+1] = r.k .. '=' .. ns.loot.status(r) end return table.concat(t, ',') end")(ns2)
    check(rows == "0123456789abcdef=uploaded,89abcdef01234567=uploaded,fedcba9876543210=removed", label, "R6 loot rows", rows)
    # superseded -> Conflict; Send mine re-signs with a newer time; Keep site drops it.
    lua2.execute("GuildaddonDB.outbox['signup:2'].state = 'Pending' GuildaddonDB.outbox['signup:2'].id = 'c0ffee'")
    lua2.eval("""function(ns) local r = ns.feed.receipt('00112233445566778899aabbccddeeff') r.id = 'c0ffee' r.error = 'superseded' r.reason = nil ns.outbox.refresh() end""")(ns2)
    check(lua2.eval("function() return GuildaddonDB.outbox['signup:2'].state end")() == "Conflict", label, "R6 conflict")
    t_before = lua2.eval("function() return GuildaddonDB.outbox['signup:2'].t end")()
    lua2.globals().E2E_ADVANCE(5)
    lua2.eval("function(ns) ns.signup.sendMine(2) end")(ns2)
    e = lua2.eval("function() local e = GuildaddonDB.outbox['signup:2'] return e.state, e.t end")()
    check(e[0] == "Pending" and e[1] > t_before, label, "R6 send mine", e, t_before)
    lua2.eval("function(ns) GuildaddonDB.outbox['signup:2'].state = 'Conflict' ns.signup.keepSite(2) end")(ns2)
    check(lua2.eval("function() return GuildaddonDB.outbox['signup:2'] == nil end")(), label, "R6 keep site")
    # No receipt in 7 days: Expired; 7 days after an answer: removed.
    lua2.globals().E2E_ADVANCE(8 * 86400)
    lua2.eval("function(ns) ns.outbox.refresh() end")(ns2)
    check(lua2.eval("function() local e = GuildaddonDB.outbox['signup:7'] return e and e.state end")() == "Expired", label, "R6 expired")
    lua2.globals().E2E_ADVANCE(8 * 86400)
    lua2.eval("function(ns) ns.outbox.refresh() end")(ns2)
    check(lua2.eval("function() return GuildaddonDB.outbox['loot:s1'] == nil and GuildaddonDB.outbox['signup:7'] == nil end")(), label, "R6 pruned")


# ---------- R7: A9 import signatures ----------
def r7_imports(label):
    env = {"id": "a" * 32, "t": harness.T0, "char": {"guid": harness.GUID}, "p": {"secret": "44" * 32}}
    good = signing.site_import("link-ok", env)
    unsigned = signing.string("link-ok", 1, env)
    tampered = signing.site_import("link-ok", env, tamper=lambda e: e["p"].update(secret="55" * 32))
    otherkey = signing.site_import("link-ok", env, seed=bytes(32))
    roster = {"eventId": "e1", "instanceId": 409, "startsAt": harness.T0, "raidGroup": 2,
              "roster": [{"name": "Testwin", "class": "WARRIOR", "role": None, "status": "ACCEPTED", "confirmed": True, "party": None, "slot": None}]}
    signups = signing.site_import("signups", {"id": "b" * 32, "t": harness.T0, "char": {"guid": harness.GUID}, "p": roster})
    run = """function(ns, s)
      for k in pairs(printed) do printed[k] = nil end
      ns.commands.import(s)
      return GuildaddonDB.chars[E2E_GUID] and GuildaddonDB.chars[E2E_GUID].secret, printed[#printed] or ""
    end"""
    for key, cases in [(signing.TEST_PUB, [(good, "44" * 32, "Linked"), (unsigned, harness.SECRET, "isn't signed"),
                                           (tampered, harness.SECRET, "isn't signed"), (otherkey, harness.SECRET, "isn't signed")]),
                       ("", [(good, harness.SECRET, "no site key")])]:
        for s, want, msg in cases:
            lua, ns = harness.new(label, pubkey=key)
            harness.login(lua)
            secret, said = lua.eval(run)(ns, s)
            check(secret == want and msg in said, label, "R7", key[:6], msg, secret, said)
    lua, ns = harness.new(label)
    harness.login(lua)
    _, said = lua.eval(run)(ns, signups)
    check("checked: 1" in said, label, "R7 signups with nulls verified", said)


# ---------- R8: link v2 by the uploader ----------
def r8_link_outbox(label):
    lua, ns = harness.new(label, guid=GOLD_GUID, t0=GOLD_T - 3600)
    priest(lua, ns)
    harness.login(lua)
    r = lua.eval("function(ns, c) local r = ns.linkStart(c, true) return r.ok, r.version, r.s end")(ns, golden.LINK_TEST_CODE)
    check(list(r)[:2] == [True, 2], label, "R8 linkStart", r)
    e = lua.eval("function() local e = GuildaddonDB.outbox['link:' .. E2E_GUID] return e.type, e.s, e.state end")()
    check(list(e) == ["link", r[2], "Pending"], label, "R8 outbox", e)
    check(lua.eval("function(ns) return #ns.outbox.relayable() end")(ns) == 0, label, "R8 never relayable")
    bad = lua.eval("function(ns) local r = ns.linkStart('nope', true) return r.ok, r.err end")(ns)
    check(list(bad) == [False, "code"], label, "R8 bad code", bad)
    # The feed's me.links lists the link: Accepted.
    me = signing.section("me", "chars:" + GOLD_GUID, GOLD_T, {"chars": [{"guid": GOLD_GUID, "name": "Testchar", "class": "PRIEST", "level": 60, "main": True}],
                                                             "links": [{"guid": GOLD_GUID, "at": GOLD_T - 3000}], "signups": [], "user": {"display": "Testuser"}})
    f = golden.feed_lua(signing.feed([me]), fetched=GOLD_T)
    dump = lua.eval("function(ns) return ns.jsonEncode(GuildaddonDB.outbox) end")(ns)
    lua2, ns2 = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=f)
    lua2.eval("function(ns, j) GuildaddonDB.outbox = ns.jsonDecode(j) end")(ns2, dump)
    harness.login(lua2)
    lua2.eval("function(ns) ns.feed.verifyNow() end")(ns2)
    check(lua2.eval("function() return GuildaddonDB.outbox['link:' .. E2E_GUID].state end")() == "Accepted", label, "R8 confirmed")


# ---------- R9: loot tracker ----------
T9 = 1793836800
RAID = [["Testchar", "PRIEST", "Player-4395-0ABCDEF1", 2, True], ["Testwin", "WARRIOR", "Player-4395-0ABCDEF2", 0],
        ["Testbench", "MAGE", "Player-4395-0ABCDEF3", 0], ["Testpug", "ROGUE", "Player-4395-0ABCDEF4", 0]]


def loot_feed(officer=False, instances=("Molten Core",)):
    # One scheduled raid night per instance (group 2 for the first), all on now: loot is only recorded in a guild raid.
    raids = [{"group": 2 + i, "name": "Example raid", "instance": inst, "size": 40,
              "mode": "open", "kind": "recurring", "oneOff": None, "nights": [],
              "next": [{"event": "ev1" if i == 0 else "ev%d" % (i + 1), "start": T9 - 1800, "end": T9 + 9000, "cancelled": False}],
              "counts": {"TANK": 0, "HEALER": 0, "MELEE": 0, "RANGED": 0, "none": 0, "total": 0}} for i, inst in enumerate(instances)]
    secs = [signing.section("raids", "guild", T9, {"raids": raids}),
            signing.section("chars", "guild", T9, {"chars": [{"guid": "Player-4395-0ABCDEF2", "name": "Testwin", "class": "WARRIOR", "level": 60},
                                                            {"guid": "Player-4395-0ABCDEF1", "name": "Testchar", "class": "PRIEST", "level": 60}]})]
    if officer:
        secs.append(signing.section("officer", "chars:" + harness.GUID, T9, {"notes": [], "lootNotes": []}))
    return golden.feed_lua(signing.feed(secs), fetched=T9)


def loot_runtime(label, officer=False, ml=False, leader=False, instances=("Molten Core",)):
    lua, ns = harness.new(label, t0=T9 + 60, feed_lua=loot_feed(officer, instances))
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    g = lua.globals()
    g.E2E_RAID = lua.table_from([lua.table_from(m) for m in RAID])
    g.E2E_ITEMS = lua.table_from({17204: lua.table_from(["Eye of Sulfuras", 5, 135000]), 16922: lua.table_from(["Leggings of Transcendence", 4]),
                                  18814: lua.table_from(["Choker of the Fire Lord", 4]), 9999: lua.table_from(["Plain Ring", 3])})
    if ml:
        lua.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    if leader:
        lua.execute("E2E_LEADER = true")
    harness.enter_raid(lua, "Molten Core", 409)
    lua.eval("function(ns) ns.loot.syncPlace() end")(ns)
    return lua, ns


def link(item, name, q="a335ee"):
    return "|cff%s|Hitem:%d::::::::60:::::|h[%s]|h|r" % (q, item, name)


def r9_loot(label):
    lua, ns = loot_runtime(label, ml=True)
    fire = lua.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire("ENCOUNTER_START", 672, "Ragnaros", 9, 40)
    fire("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
    sess = lua.eval("function(ns) local s = ns.loot.current() return s and s.group, s and s.event, s and s.recording end")(ns)
    check(list(sess) == [2, "ev1", True], label, "R9 session from ENCOUNTER_END and the feed", sess)
    # Rolls with the configured convention, then the chat line naming the winner.
    lua.execute("E2E_LOOT = { { item = 17204, name = 'Eye of Sulfuras', quality = 5 }, { item = 9999, name = 'Plain Ring', quality = 3 } }")
    fire("LOOT_OPENED")
    rows = lua.eval("function(ns) return #ns.loot.current().rows end")(ns)
    check(rows == 1, label, "R9 loot window: epic and better only", rows)
    pop = lua.eval("function(ns) local p = ns.loot.popupState() return p and p.name, p and #p.candidates end")(ns)
    check(list(pop) == ["Eye of Sulfuras", 4], label, "R9 popup: the item and the raid as candidates", pop)
    fire("CHAT_MSG_SYSTEM", "Testwin rolls 96 (1-100)")
    fire("CHAT_MSG_SYSTEM", "Testbench rolls 98 (1-99)")
    fire("CHAT_MSG_SYSTEM", "Testwin rolls 12 (1-100)")  # the first roll counts
    rolls = lua.eval("function(ns) local t = {} for _, r in ipairs(ns.loot.rollsFor(ns.loot.current().rows[1].k)) do t[#t+1] = r.name .. r.roll .. r.kind end return table.concat(t, ',') end")(ns)
    check(rolls == "Testwin96MS,Testbench98OS", label, "R9 rolls", rolls)
    ok = lua.eval("function(ns) return ns.loot.give(1, 'Testwin') end")(ns)
    given = lua.eval("function() return #E2E_GIVEN, E2E_GIVEN[1] and E2E_GIVEN[1].i end")()
    check(ok and list(given) == [1, 2], label, "R9 GiveMasterLoot", given)
    fire("CHAT_MSG_LOOT", "Testwin receives loot: %s." % link(17204, "Eye of Sulfuras", "ff8000"))
    r = lua.eval("function(ns) local r = ns.loot.current().rows[1] return r.winner, r.wname, r.method, r.boss, r.enc, #ns.loot.current().rows end")(ns)
    check(list(r) == ["Player-4395-0ABCDEF2", "Testwin", "MS", "Ragnaros", 672, 1], label, "R9 award", r)
    # Chat lines for loot the loot window didn't make add no row (owner decision Dec 15, 2026: only the master looter's loot
    # window makes rows), in any locale; the rows below are added by hand, as the Loot page's Add an item does.
    fire("CHAT_MSG_SYSTEM", "Testpug rolls 55 (1-99)")
    fire("CHAT_MSG_LOOT", "Testpug receives loot: %s." % link(16922, "Leggings of Transcendence"))
    fire("CHAT_MSG_LOOT", "Testpug receives loot: %s." % link(9999, "Plain Ring", "0070dd"))
    lua.execute('LOOT_ITEM = "%s bekommt Beute: %s."')
    fire("CHAT_MSG_LOOT", "Testbench bekommt Beute: %s." % link(18814, "Choker of the Fire Lord"))
    lua.execute("LOOT_ITEM = '%s receives loot: %s.'")
    rows_src = "function(ns) local t = {} for _, r in ipairs(ns.loot.current().rows) do t[#t+1] = r.item .. ':' .. tostring(r.wname) .. ':' .. tostring(r.method) end return table.concat(t, ',') end"
    got = lua.eval(rows_src)(ns)
    check(got == "17204:Testwin:MS", label, "R9 chat lines add no rows", got)
    lua.eval("function(ns) ns.loot.addRow({ item = 16922, name = 'Leggings of Transcendence', quality = 4, wname = 'Testpug', method = 'OS' }) ns.loot.addRow({ item = 18814, name = 'Choker of the Fire Lord', quality = 4, wname = 'Testbench' }) end")(ns)
    got = lua.eval(rows_src)(ns)
    check(got == "17204:Testwin:MS,16922:Testpug:OS,18814:Testbench:nil", label, "R9 rows", got)
    # A row without a winner blocks sending; the review lists it, and winners not linked on the site.
    lua.eval("function(ns) ns.loot.addRow({ item = 17063, name = 'Band of Accuria' }) end")(ns)
    rv = lua.eval("function(ns) local v = ns.loot.review() local c = {} for _, x in ipairs(v.checks) do c[#c+1] = x.level .. ':' .. x.code end return v.total, v.withWinner, v.needsWinner, v.notLinked, table.concat(c, ',') end")(ns)
    check(list(rv) == [4, 3, 1, 2, "error:needs-winner,warn:not-linked,warn:not-linked"], label, "R9 review", rv)
    nr = lua.eval("function(ns) return ns.loot.markReady() end")(ns)
    check(list(nr) == [None, "needs-winner"], label, "R9 blocked", nr)
    k = lua.eval("function(ns) return ns.loot.current().rows[4].k end")(ns)
    lua.eval("function(ns, k) ns.loot.edit(k, { wname = 'Testwin', method = 'COUNCIL', note = 'vote' }) end")(ns, k)
    ok = lua.eval("function(ns) return ns.loot.markReady() end")(ns)
    check(ok is True, label, "R9 ready", ok)
    s = lua.eval("function(ns) return GuildaddonDB.outbox['loot:' .. ns.loot.current().id].s end")(ns)
    _, env = decoded(s)
    items = env["p"]["items"]
    check(env["p"]["group"] == 2 and env["p"]["event"] == "ev1" and env["p"]["ml"] == harness.GUID and len(items) == 4, label, "R9 payload", env["p"])
    check(items[3]["method"] == "COUNCIL" and items[3]["note"] == "vote" and items[3]["winner"] == "Player-4395-0ABCDEF2", label, "R9 edited row", items[3])
    check(golden.sig_ok(env, harness.SECRET), label, "R9 signed")
    # After sending, a changed winner carries `was`; a removed row is sent as gone.
    lua.globals().E2E_ADVANCE(30)
    k1 = lua.eval("function(ns) return ns.loot.current().rows[1].k end")(ns)
    lua.eval("function(ns, k) ns.loot.edit(k, { wname = 'Testbench' }) end")(ns, k1)
    st = lua.eval("function(ns) local r = ns.loot.current().rows[1] return r.was, ns.loot.status(r) end")(ns)
    check(list(st) == ["Player-4395-0ABCDEF2", "edited"], label, "R9 was", st)
    # Who may send: not the ML, not the leader, no officer section -> refused; the leader or an officer may.
    # Toast is on by default for everyone (senders and non-senders alike); explicit false/true overrides it.
    for kw, want in [({}, False), ({"leader": True}, True), ({"officer": True}, True)]:
        lua3, ns3 = loot_runtime(label, **kw)
        can = lua3.eval("function(ns) return (ns.loot.canSend()) end")(ns3)
        toast = lua3.eval("function(ns) return ns.loot.toastEnabled() end")(ns3)
        check(can is want and toast is True, label, "R9 who may send / toast default on", kw, can, toast)
        lua3.execute("GuildaddonDB.settings.toast = false")
        check(lua3.eval("function(ns) return ns.loot.toastEnabled() end")(ns3) is False, label, "R9 toast explicit off", kw)
        lua3.execute("GuildaddonDB.settings.toast = true")
        check(lua3.eval("function(ns) return ns.loot.toastEnabled() end")(ns3) is True, label, "R9 toast explicit on", kw)
    # A raider has no list of their own now, so the list is made while the player is the master looter, then the role is lost
    # (and not remembered on the list): the player can't send it.
    lua4, ns4 = loot_runtime(label, ml=True)
    lua4.eval("function(ns) local s = ns.loot.start(true) ns.loot.addRow({ item = 1, name = 'x', wname = 'Testwin' }) s.ml = nil end")(ns4)
    lua4.execute("E2E_LOOT_METHOD = 'group' E2E_ML_PARTY = nil")
    check(list(lua4.eval("function(ns) return ns.loot.markReady() end")(ns4)) == [None, "perm"], label, "R9 raider can't send")
    # The toast fires for a sender with the item and winner.
    toasts = lua.eval("function(ns) local t = {} ns.loot.onToast[#ns.loot.onToast+1] = function(x) t[#t+1] = x end E2E_LOOT = { { item = 19137, name = 'Onslaught Girdle', quality = 4 } } E2E_FIRE('LOOT_OPENED') E2E_FIRE('CHAT_MSG_LOOT', 'Testwin receives loot: |cffa335ee|Hitem:19137::|h[Onslaught Girdle]|h|r.') return t[1] end")(ns)
    check(toasts and "Testwin" in toasts and "Onslaught Girdle" in toasts, label, "R9 toast", toasts)


# ---------- R10: guild relay ----------
def wire(src, dst, dst_name, src_sender):
    """Hand every message src sent (since the last call) to dst, as the server would: GUILD to everyone, WHISPER to its target."""
    sent = src.globals().E2E_TAKE_SENT()
    out = []
    for i in range(1, len(sent) + 1):
        m = sent[i]
        raw = bytes.fromhex(m.hex)
        out.append((m.prefix, raw.decode("latin-1"), m.channel, m.target))
        if m.channel == "GUILD" or (m.channel == "WHISPER" and m.target and m.target.split("-")[0] == dst_name):
            dst.globals().E2E_DELIVER_HEX(m.prefix, m.hex, m.channel, src_sender)
    return out


def r10_relay(label):
    # A: uploader on this PC (Feed.lua fresh). B: a guildmate without the uploader, nothing cached.
    a, nsa = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    harness.login(a)
    a.eval("function(ns) ns.feed.verifyNow() end")(nsa)
    b, nsb = harness.new(label, guid="Player-1234-0ABCDEF3", t0=GOLD_T + 60, db="{ chars = { ['Player-1234-0ABCDEF3'] = { secret = '%s' } }, outbox = {}, settings = {} }" % ("66" * 32))
    b.execute("E2E_NAME = 'Testbench' UnitFullName = function() return 'Testbench', 'Example' end UnitClass = function() return 'Mage', 'MAGE' end")
    harness.login(b)
    check(sections(b, nsb) == [] and b.eval("function(ns) return ns.relay.status() end")(nsb) == "none", label, "R10 B starts empty")
    # B queues a signup (and a link string, which must never travel).
    b.eval("function(ns) ns.signup.set('Player-1234-0ABCDEF3', 2, 'Frost', 'secret note') end")(nsb)
    b.execute("GuildaddonDB.outbox['link:x'] = { type = 'link', s = '!BF:link:v2:abc', t = GetServerTime(), state = 'Pending' }")
    log, sizes = [], []
    combat_checked = False
    for step in range(400):
        for x in (a, b):
            x.globals().E2E_ADVANCE(0.5)
        log += [("A",) + m for m in wire(a, b, "Testbench", "Testchar-Example")]
        log += [("B",) + m for m in wire(b, a, "Testchar", "Testbench-Example")]
        if not combat_checked and any(m[0] == "A" and m[2].startswith("D") for m in log):
            # Combat pauses bulk transfers.
            a.execute("E2E_COMBAT = true")
            a.globals().E2E_ADVANCE(5)
            paused = wire(a, b, "Testbench", "Testchar-Example")
            check(not any(m[1].startswith("D") for m in paused), label, "R10 combat pause", len(paused))
            a.execute("E2E_COMBAT = false")
            combat_checked = True
        if sections(b, nsb) == GUILD and b.eval("function() local e = GuildaddonDB.outbox['signup:2'] return e and e.state end")() == "Relayed":
            break
    check(sections(b, nsb) == GUILD, label, "R10 B got the guild sections only", sections(b, nsb))
    check(any(m[0] == "A" and m[2].startswith("HI uploader=1 rev=") and m[3] == "GUILD" for m in log), label, "R10 beacon")
    check(any(m[0] == "B" and m[2].startswith("REQ ") and m[3] == "WHISPER" for m in log), label, "R10 request")
    bulk = [m for m in log if re.match(r"^[DO]\w{4}:\d+:\d+:", m[2]) and m[3] == "WHISPER"]
    check(bulk and all(len(m[2]) <= 255 and len(m[2].split(":", 3)[3]) <= 240 for m in bulk), label, "R10 chunk sizes")
    check(not any(m[3] in ("GUILD", "RAID") and re.match(r"^[DO]\w{4}:", m[2]) for m in log), label, "R10 bulk only by whisper")
    check(b.eval("function() return GuildaddonDB.feedCache.guild.raids ~= nil end")(), label, "R10 B cached")
    # The relay holds B's signup string unchanged; B's entry is Relayed to A; the link string never left B.
    held = a.eval("function() local t = {} for _, r in ipairs(GuildaddonDB.relay) do t[#t+1] = r.s end return t end")()
    bs = b.eval("function() return GuildaddonDB.outbox['signup:2'].s end")()
    check(lua_list(held) == [bs], label, "R10 relay[] holds the string unchanged", lua_list(held))
    e = b.eval("function() local e = GuildaddonDB.outbox['signup:2'] return e.state, e.relayedTo end")()
    check(list(e) == ["Relayed", "Testchar"], label, "R10 relayed", e)
    check(not any("link" in m[2] for m in log), label, "R10 no link strings on the wire")
    # 600 B/s: no window of 1 s carries more than 600 bytes of A's bulk messages plus the burst.
    check(b.eval("function() return GuildaddonDB.outbox['link:x'].state end")() == "Pending", label, "R10 link stays")
    # Reassembly timeout: a partial transfer is dropped after 30 s and a late chunk doesn't complete it.
    b.globals().E2E_DELIVER("GUILDADDON", "Dzzzz:1:2:abc", "WHISPER", "Testchar-Example")
    b.globals().E2E_ADVANCE(31)
    b.globals().E2E_DELIVER("GUILDADDON", "Dzzzz:2:2:def", "WHISPER", "Testchar-Example")
    check(sections(b, nsb) == GUILD, label, "R10 reassembly timeout")


def throttle_check(label):
    """600 B/s: A's sends over time never exceed the cap (plus one second of burst)."""
    a, nsa = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    harness.login(a)
    a.eval("function(ns) ns.feed.verifyNow() end")(nsa)
    a.execute("""E2E_TIMES = {}
      local send = C_ChatInfo.SendAddonMessage
      C_ChatInfo.SendAddonMessage = function(p, m, c, t) E2E_TIMES[#E2E_TIMES+1] = { GetTime(), #m + #p } return send(p, m, c, t) end""")
    a.globals().E2E_DELIVER("GUILDADDON", "REQ -", "WHISPER", "Testbench-Example")
    a.globals().E2E_ADVANCE(60)
    times = [(a.globals().E2E_TIMES[i][1], a.globals().E2E_TIMES[i][2]) for i in range(1, len(a.globals().E2E_TIMES) + 1)]
    total = sum(n for _, n in times)
    check(total > 1500, label, "throttle: something was sent", total)
    for t0, _ in times:
        window = sum(n for t, n in times if t0 <= t < t0 + 1)
        check(window <= 1200, label, "throttle: more than 600 B/s (+burst)", t0, window)
    span = times[-1][0] - times[0][0]
    check(span >= (total - 600) / 600 - 0.5, label, "throttle: too fast", total, span)


# ---------- R11, R12: owner round 3 ----------
BENCH = "Player-1234-0ABCDEF3"
ROSTER_STUBS = r"""
E2E_ROSTER = { { "Testbench-Example", true } }
GetNumGuildMembers = function()
  local n = 0
  for _, m in ipairs(E2E_ROSTER) do if m[2] then n = n + 1 end end
  return #E2E_ROSTER, n
end
GetGuildRosterInfo = function(i)
  local m = E2E_ROSTER[i]
  if m then return m[1], "Member", 3, 60, "Mage", "Zone", "", "", m[2] end
end
E2E_ROSTER_ASKED = 0
C_GuildInfo = { GuildRoster = function() E2E_ROSTER_ASKED = E2E_ROSTER_ASKED + 1 end }
ERR_FRIEND_ONLINE_SS = "|Hplayer:%s|h[%s]|h has come online."
"""


def bench(label, extra_db=""):
    """A guildmate without the uploader (no Feed.lua), with a guild roster the test controls. Location sharing is off, so
    the guild channel carries only relay traffic."""
    b, nsb = harness.new(label, guid=BENCH, t0=GOLD_T + 60,
                         db="{ chars = { ['%s'] = { secret = '%s' } }, outbox = {}, settings = { location = false } %s }" % (BENCH, "66" * 32, extra_db))
    b.execute("E2E_NAME = 'Testbench' UnitFullName = function() return 'Testbench', 'Example' end UnitClass = function() return 'Mage', 'MAGE' end")
    b.execute(ROSTER_STUBS)
    harness.login(b)
    return b, nsb


def sent(lua):
    out = []
    s = lua.globals().E2E_TAKE_SENT()
    for i in range(1, len(s) + 1):
        out.append((bytes.fromhex(s[i].hex).decode("latin-1"), s[i].channel, s[i].target))
    return out


def log_lines(lua):
    return lua_list(lua.eval("function() local t = {} for i, e in ipairs(GuildaddonDB.syncLog or {}) do t[i] = e.text end return t end")())


def r11_relay_retry(label):
    """Owner round 3 (f1): a relay push that finds no uploader stays queued and is retried when a guildmate with the uploader
    comes online and on a backing-off timer; one transfer in flight; marked only by a real ack; no resend after it."""
    b, nsb = bench(label, ", relayPeers = { Testshot = %d }" % (GOLD_T - 3600))
    state = lambda: b.eval("function() local e = GuildaddonDB.outbox['signup:2'] return e and e.state end")()
    info = lambda: b.eval("function(ns) local i = ns.relay.waitInfo(GuildaddonDB.outbox['signup:2']) return i and i.kind, i and i.tries end")(nsb)
    b.eval("function(ns) ns.signup.set('%s', 2, 'Frost', '') end" % BENCH)(nsb)
    # Nobody with the uploader online: the string stays queued, waiting.
    b.globals().E2E_ADVANCE(60)
    m = sent(b)
    check(not any(x[0][:1] == "O" for x in m), label, "R11 nothing sent with nobody to send to", m)
    check(sum(1 for x in m if x == ("WHO", "GUILD", None)) == 1, label, "R11 one WHO at login", m)
    check(state() == "Pending" and list(info())[0] == "waiting", label, "R11 queued and waiting", state(), info())
    # Periodic retry with backoff: asks the guild again now and then (never more than every 2 minutes) and requests a
    # roster refresh; each attempt is logged.
    b.globals().E2E_ADVANCE(1800)
    m = sent(b)
    whos = sum(1 for x in m if x == ("WHO", "GUILD", None))
    check(2 <= whos <= 6 and all(x[1] != "GUILD" or x[0] == "WHO" for x in m), label, "R11 backing-off WHO retries", whos, m)
    check(b.globals().E2E_ROSTER_ASKED >= 1, label, "R11 roster refresh requested")
    asked = [l for l in log_lines(b) if l.startswith("No guildmate with the uploader online")]
    check(len(asked) == whos + 1, label, "R11 each retry logged", len(asked), whos, log_lines(b))
    check(state() == "Pending", label, "R11 still queued")
    # A guildmate known to run the uploader comes online (roster update, throttled): ask at once, then send on their beacon.
    b.execute("E2E_ROSTER[2] = { 'Testshot-Example', true }")
    for _ in range(5):
        b.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    b.globals().E2E_ADVANCE(20)
    m = sent(b)
    check(sum(1 for x in m if x == ("WHO", "GUILD", None)) == 1, label, "R11 roster update -> one WHO", m)
    b.globals().E2E_DELIVER("GUILDADDON", "HI uploader=1 rev=0a1b2c3d t=%d" % GOLD_T, "GUILD", "Testshot-Example")
    b.globals().E2E_ADVANCE(10)
    m = sent(b)
    bulk1 = [x for x in m if x[0][:1] == "O" and x[1] == "WHISPER"]
    check(bulk1 and all(x[2] == "Testshot-Example" for x in bulk1), label, "R11 resent to the uploader peer", m)
    check(state() == "Pending" and list(info())[0] == "sending", label, "R11 not marked before an ack", state(), info())
    # No ack: after the in-flight timeout it is retried (max one transfer in flight meanwhile).
    b.globals().E2E_ADVANCE(60)
    check(not any(x[0][:1] == "O" for x in sent(b)), label, "R11 one transfer in flight")
    b.globals().E2E_ADVANCE(240)
    m = sent(b)
    starts = [x for x in m if x[0][:1] == "O" and x[0].split(":")[1] == "1"]
    check(len(starts) == 1, label, "R11 retried after no answer", m)
    check(any(l.startswith("No answer from Testshot") for l in log_lines(b)), label, "R11 timeout logged", log_lines(b))
    tries = b.eval("function() return GuildaddonDB.outbox['signup:2'].tries end")()
    check(tries == 2, label, "R11 tries counted", tries)
    # The real ack marks it Relayed; nothing is sent again afterwards.
    eid = b.eval("function() return GuildaddonDB.outbox['signup:2'].id end")()
    b.globals().E2E_DELIVER("GUILDADDON", "OK " + eid, "WHISPER", "Testshot-Example")
    check(state() == "Relayed" and info()[0] is None, label, "R11 relayed on ack", state())
    check(any("Testshot confirmed" in l for l in log_lines(b)), label, "R11 ack logged", log_lines(b))
    b.globals().E2E_DELIVER("GUILDADDON", "HI uploader=1 rev=0a1b2c3d t=%d" % GOLD_T, "GUILD", "Testshot-Example")
    b.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    b.globals().E2E_ADVANCE(3600)
    m = sent(b)
    check(not any(x[0][:1] == "O" for x in m) and not any(x[0] == "WHO" for x in m), label, "R11 no resend or WHO after the ack", m)
    # The system line "<name> has come online" for a known uploader runner asks too (fresh session, string waiting).
    c, nsc = bench(label, ", relayPeers = { Testshot = %d }" % (GOLD_T - 3600))
    c.eval("function(ns) ns.signup.set('%s', 2, 'Frost', '') end" % BENCH)(nsc)
    c.globals().E2E_ADVANCE(240)
    sent(c)
    c.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "|Hplayer:Testshot|h[Testshot]|h has come online.")
    c.globals().E2E_ADVANCE(15)
    check(sum(1 for x in sent(c) if x[0] == "WHO") == 1, label, "R11 online notice of a known uploader runner -> WHO")
    c.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "|Hplayer:Testrando|h[Testrando]|h has come online.")
    c.globals().E2E_ADVANCE(15)
    check(sum(1 for x in sent(c) if x[0] == "WHO") == 0, label, "R11 others coming online don't spam the guild")
    # With the uploader on this PC nothing is relayed or asked.
    a, nsa = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
    a.execute(ROSTER_STUBS)
    harness.login(a)
    a.eval("function(ns) ns.feed.verifyNow() ns.signup.set('%s', 2, 'Holy', '') end" % GOLD_GUID)(nsa)
    a.globals().E2E_FIRE("GUILD_ROSTER_UPDATE")
    a.globals().E2E_ADVANCE(1800)
    check(not any(x[0] == "WHO" or x[0][:1] == "O" for x in sent(a)), label, "R11 own uploader: no relay traffic")


def r12_account_storage(label):
    """Owner round 3 (a): SavedVariables are account-wide; every record says which character and which WoW account wrote it,
    so several accounts' files merge without doubt; old settings migrate once."""
    toc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon", "Addon.toc.template"), encoding="utf-8").read()
    check("## SavedVariables: @ADDON_NAME@DB" in toc and "PerCharacter" not in toc, label, "R12 account-wide SavedVariables only")
    lua, ns = harness.new(label, feed_lua=loot_feed(), db="{ chars = { [E2E_GUID] = { secret = '%s' } }, outbox = {}, settings = { rollMS = 50, rollOS = 20 } }" % ("11" * 32))
    harness.login(lua)
    acct = lua.eval("function() return GuildaddonDB.account end")()
    check(isinstance(acct, str) and re.fullmatch(r"[0-9a-f]{16}", acct), label, "R12 account id", acct)
    lua.globals().E2E_FIRE("ADDON_LOADED", harness.ADDON)
    check(lua.eval("function() return GuildaddonDB.account end")() == acct, label, "R12 account id made once")
    lua.execute('UnitClass = function() return "Priest", "PRIEST" end')
    lua.eval("function(ns) ns.signup.set(E2E_GUID, 2, 'Holy', '') ns.queue('gbank', 'gbank', '!BF:gbank:v1:x') end")(ns)
    for key in ("signup:2", "gbank"):
        e = lua.eval("function(k) local e = GuildaddonDB.outbox[k] return e.guid, e.account end")(key)
        check(list(e) == [harness.GUID, acct], label, "R12 outbox entry identity", key, e)
    t = lua.eval("function() local t = GuildaddonDB.toons[E2E_GUID] return t and t.account end")()
    check(t == acct, label, "R12 toon carries the account", t)
    # A list is only made by the master looter in a scheduled guild raid (the feed has Molten Core on now).
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    harness.enter_raid(lua, "Molten Core", 409)
    s = lua.eval("function(ns) local s = ns.loot.start(true) return s.recorder, s.account end")(ns)
    check(list(s) == [harness.GUID, acct], label, "R12 loot recording identity", s)
    keys = lua_list(lua.eval("function() local t = {} for g in pairs(GuildaddonDB.chars) do t[#t + 1] = g end for g in pairs(GuildaddonDB.toons) do t[#t + 1] = g end return t end")())
    check(all(re.fullmatch(r"Player-\d+-[0-9A-F]+", k) for k in keys), label, "R12 characters keyed by GUID", keys)
    # Roll convention: the setting is gone (dropped on load), loot keeps /roll 100 main spec, /roll 99 off spec.
    st = lua.eval("function() return GuildaddonDB.settings.rollMS, GuildaddonDB.settings.rollOS end")()
    check(list(st) == [None, None], label, "R12 roll settings dropped", st)
    msg = lua.eval("function(ns) return ns.loot.announce(1) end")(ns)
    check("/roll 100 main spec, /roll 99 off spec" in msg, label, "R12 roll constants", msg)
    # A second WoW account (its own SavedVariables file) gets its own id, so merged files stay apart.
    lua2, _ = harness.new(label, guid="Player-4395-0ABCDEF9", db="{ chars = {}, outbox = {}, settings = {} }")
    lua2.execute("E2E_SEED(7)")
    harness.login(lua2)
    acct2 = lua2.eval("function() return GuildaddonDB.account end")()
    check(re.fullmatch(r"[0-9a-f]{16}", acct2 or "") and acct2 != acct, label, "R12 another account, another id", acct, acct2)



def r14_relay_bulk_lib(label):
    """Bulk send uses the compression library from the addon table or LibStub, and does not throw if it is missing."""

    def pair():
        a, nsa = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=FEED_LUA)
        harness.login(a)
        a.eval("function(ns) ns.feed.verifyNow() end")(nsa)
        b, nsb = harness.new(label, guid="Player-1234-0ABCDEF3", t0=GOLD_T + 60,
                             db="{ chars = { ['Player-1234-0ABCDEF3'] = { secret = '%s' } }, outbox = {}, settings = {} }" % ("66" * 32))
        b.execute("E2E_NAME = 'Testbench' UnitFullName = function() return 'Testbench', 'Example' end UnitClass = function() return 'Mage', 'MAGE' end")
        harness.login(b)
        return a, nsa, b, nsb

    def deliver_guild(a, b, nsb):
        a.globals().E2E_DELIVER("GUILDADDON", "REQ -", "WHISPER", "Testbench-Example")
        log = []
        for _ in range(80):
            for x in (a, b):
                x.globals().E2E_ADVANCE(0.5)
            log += wire(a, b, "Testbench", "Testchar-Example")
            if sections(b, nsb) == GUILD:
                break
        b.eval("function(ns) ns.feed.verifyNow() end")(nsb)
        return log

    def bodies(log):
        return [m[1].split(":", 3)[3] for m in log if re.match(r"^D\w{4}:", m[1])]

    # Library on the addon table (normal load).
    a, nsa, b, nsb = pair()
    check(a.eval("function(ns) return ns.LibDeflate ~= nil end")(nsa), label, "R14 library loaded")
    log = deliver_guild(a, b, nsb)
    check(sections(b, nsb) == GUILD, label, "R14 with library", sections(b, nsb))

    # Only LibStub has the library (another addon already loaded it; the addon's table was never set).
    a, nsa, b, nsb = pair()
    a.eval("""function(ns)
      local lib = ns.LibDeflate
      ns.LibDeflate = nil
      LibStub = function(name)
        if name == "LibDeflate" then return lib end
      end
    end""")(nsa)
    log = deliver_guild(a, b, nsb)
    check(sections(b, nsb) == GUILD, label, "R14 via LibStub only", sections(b, nsb))
    chunks = bodies(log)
    check(chunks and not any(x.startswith("{") for x in chunks), label, "R14 LibStub path is compressed", chunks[:1])

    # No library at all: no throw, uncompressed chunks, one warning, and the receiver still accepts them.
    a, nsa, b, nsb = pair()
    a.eval("function(ns) ns.LibDeflate = nil LibStub = nil end")(nsa)
    log = deliver_guild(a, b, nsb)
    check(sections(b, nsb) == GUILD, label, "R14 without library", sections(b, nsb))
    chunks = bodies(log)
    check(chunks and any(x.startswith("{") for x in chunks), label, "R14 missing library sends uncompressed", chunks[:1])
    notes = [l for l in log_lines(a) if "compression library is missing" in l]
    check(len(notes) == 1, label, "R14 one missing-library note", log_lines(a))



def r15_secret_chat(label):
    """Secret chat/system payloads are skipped without throwing; normal strings still parse."""
    lua, ns = loot_runtime(label, ml=True)
    fire = lua.eval("function(e, ...) E2E_FIRE(e, ...) end")
    # Older client (no issecretvalue / canaccessvalue): parseRoll still works.
    who, roll, lo, hi = lua.eval("function(ns) return ns.loot.parseRoll('Testwin rolls 96 (1-100)') end")(ns)
    check((who, roll, lo, hi) == ("Testwin", 96, 1, 100), label, "R15 parseRoll without secret API", (who, roll, lo, hi))

    # issecretvalue true: parseRoll returns nil and CHAT_MSG_SYSTEM / CHAT_MSG_LOOT do not throw.
    lua.execute("issecretvalue = function() return true end")
    check(lua.eval("function(ns) return ns.unusable('x') end")(ns) is True, label, "R15 unusable when secret")
    parsed = lua.eval("function(ns) return ns.loot.parseRoll('Testwin rolls 50 (1-100)') end")(ns)
    check(parsed is None, label, "R15 parseRoll skips a secret string", parsed)
    loot_parsed = lua.eval("function(ns) return ns.loot.parseLoot('Testwin receives loot: |Hitem:17204::|h[Eye]|h|r.') end")(ns)
    check(loot_parsed is None, label, "R15 parseLoot skips a secret string", loot_parsed)
    ok, err = lua.eval("""function()
      local ok, err = pcall(function()
        E2E_FIRE("CHAT_MSG_SYSTEM", "Testwin rolls 50 (1-100)")
        E2E_FIRE("CHAT_MSG_LOOT", "Testwin receives loot: |cffa335ee|Hitem:17204::|h[Eye]|h|r.")
        E2E_FIRE("CHAT_MSG_RAID", "pass", "Testwin-Example")
        E2E_FIRE("CHAT_MSG_ADDON", "GUILDADDON", "HI uploader=1 rev=0a1b2c3d t=1", "GUILD", "Testwin-Example")
      end)
      return ok, err
    end""")()
    check(ok is True, label, "R15 secret events do not throw", err)

    # canaccessvalue true: a secret value this caller may still operate on is parsed.
    lua.execute("canaccessvalue = function() return true end")
    got = lua.eval("function(ns) return ns.loot.parseRoll('Testwin rolls 77 (1-100)') end")(ns)
    check(list(got)[:2] == ["Testwin", 77], label, "R15 parseRoll when canaccessvalue allows it", got)

    # canaccessvalue false wins over a false issecretvalue (inaccessible for any reason).
    lua.execute("issecretvalue = function() return false end canaccessvalue = function() return false end")
    check(lua.eval("function(ns) return ns.loot.parseRoll('Testwin rolls 12 (1-100)') end")(ns) is None, label, "R15 skipped when canaccessvalue is false")

    # Restore: no secret API, a later roll still files (existing behaviour).
    lua.execute("issecretvalue = nil canaccessvalue = nil")
    got = lua.eval("function(ns) return ns.loot.parseRoll('Testbench rolls 40 (1-99)') end")(ns)
    check(list(got)[:2] == ["Testbench", 40], label, "R15 parseRoll after clearing secret API", got)


# ---------- R16: link confirmation from the guild chars section ----------
MEMBER = "Player-1234-0ABCDEF3"
CODE_B = "0123456789ABCDEFGHJKMNPQRS"  # a second valid 26-character code (Crockford alphabet, no I L O U)


def chars_sec(t, rows):
    return signing.section("chars", "guild", t, {"chars": rows})


def char_row(guid, name, cls, at=None):
    r = {"guid": guid, "name": name, "class": cls, "level": 60}
    if at is not None:
        r["linkedAt"] = at
    return r


def member(label, db="{ chars = {}, outbox = {}, settings = {} }", t0=GOLD_T + 60):
    """Testbench: a mage on this PC without the uploader (nothing in Feed.lua)."""
    b, nsb = harness.new(label, guid=MEMBER, t0=t0, db=db)
    b.execute("E2E_NAME = 'Testbench' UnitFullName = function() return 'Testbench', 'Example' end UnitClass = function() return 'Mage', 'MAGE' end")
    harness.login(b)
    return b, nsb


def link_state(lua):
    return lua.eval("function() local e = GuildaddonDB.outbox['link:' .. E2E_GUID] return e and e.state, e and e.receiptAt, e and e.t end")()


def chip(lua, ns):
    return lua.eval("function(ns) return ns.ui.K.linkState(E2E_GUID) end")(ns)


def relay_section(lua, ns, sec):
    """A guild section as a relay delivers it: offered, then verified over the following frames (no verifyNow)."""
    r = lua.eval("function(ns, s) return ns.feed.offer(s, 'relay:Testchar') end")(ns, lua.table_from(sec))
    lua.globals().E2E_ADVANCE(0)
    return r


def r16_link_via_guild_chars(label):
    # First link, no uploader, over a real relay: Testchar's PC has the uploader and its Feed.lua lists Testbench with linkedAt
    # after the string was made. The link string is never relayed; the chars section is.
    feed = golden.feed_lua(signing.feed([chars_sec(GOLD_T + 200, [char_row(GOLD_GUID, "Testchar", "PRIEST", GOLD_T - 5000),
                                                                  char_row(MEMBER, "Testbench", "MAGE", GOLD_T + 180)])]), fetched=GOLD_T + 30)
    a, nsa = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 60, feed_lua=feed)
    harness.login(a)
    a.eval("function(ns) ns.feed.verifyNow() end")(nsa)
    b, nsb = member(label)
    ok = b.eval("function(ns, c) return ns.linkStart(c, true).ok end")(nsb, golden.LINK_TEST_CODE)
    st = link_state(b)
    check(ok and st[0] == "Pending" and chip(b, nsb) == "pending", label, "R16 first link waits", list(st), chip(b, nsb))
    check(b.eval("function(ns) return ns.feed.uploaderHere() end")(nsb) is False, label, "R16 no uploader here")
    a.globals().E2E_DELIVER("GUILDADDON", "REQ -", "WHISPER", "Testbench-Example")
    for _ in range(80):
        for x in (a, b):
            x.globals().E2E_ADVANCE(0.5)
        wire(a, b, "Testbench", "Testchar-Example")
        if link_state(b)[0] == "Accepted":
            break
    st = link_state(b)
    check(st[0] == "Accepted" and st[1] == GOLD_T + 180, label, "R16 relayed chars confirm the link live", list(st))
    check(chip(b, nsb) == "linked", label, "R16 chip flips", chip(b, nsb))

    # Relink: Testbench is listed already (old link time). A new string is queued; only a link time after it confirms.
    b, nsb = member(label, db="{ chars = { ['%s'] = { secret = '%s' } }, outbox = {}, settings = {} }" % (MEMBER, "66" * 32))
    old = GOLD_T - 86400
    relay_section(b, nsb, chars_sec(GOLD_T - 100, [char_row(MEMBER, "Testbench", "MAGE", old)]))
    ok = b.eval("function(ns, c) return ns.linkStart(c, true).ok end")(nsb, CODE_B)
    check(ok and link_state(b)[0] == "Pending" and chip(b, nsb) == "pending", label, "R16 relink waits", list(link_state(b)))
    t = link_state(b)[2]
    relay_section(b, nsb, chars_sec(GOLD_T + 5, [char_row(MEMBER, "Testbench", "MAGE", old), char_row(GOLD_GUID, "Testchar", "PRIEST", old)]))
    check(link_state(b)[0] == "Pending", label, "R16 relink: the old link time doesn't confirm", list(link_state(b)))
    relay_section(b, nsb, chars_sec(GOLD_T + 6, [char_row(MEMBER, "Testbench", "MAGE", t - 601)]))
    check(link_state(b)[0] == "Pending", label, "R16 relink: just before the 10 minute slack", list(link_state(b)))
    relay_section(b, nsb, chars_sec(GOLD_T + 7, [char_row(MEMBER, "Testbench", "MAGE", t + 90)]))
    st = link_state(b)
    check(st[0] == "Accepted" and st[1] == t + 90 and chip(b, nsb) == "linked", label, "R16 relink confirmed by linkedAt", list(st), chip(b, nsb))

    # Old site (no linkedAt): listed now and not before the string was made: confirmed. Listed before: waits (a relink).
    b, nsb = member(label)
    relay_section(b, nsb, chars_sec(GOLD_T - 100, [char_row(GOLD_GUID, "Testchar", "PRIEST")]))
    b.eval("function(ns, c) return ns.linkStart(c, true).ok end")(nsb, golden.LINK_TEST_CODE)
    check(link_state(b)[0] == "Pending", label, "R16 old site: waits")
    relay_section(b, nsb, chars_sec(GOLD_T + 5, [char_row(GOLD_GUID, "Testchar", "PRIEST")]))
    check(link_state(b)[0] == "Pending", label, "R16 old site: not listed yet", list(link_state(b)))
    relay_section(b, nsb, chars_sec(GOLD_T + 6, [char_row(GOLD_GUID, "Testchar", "PRIEST"), char_row(MEMBER, "Testbench", "MAGE")]))
    check(link_state(b)[0] == "Accepted" and chip(b, nsb) == "linked", label, "R16 old site: listed after the string was made", list(link_state(b)))
    b, nsb = member(label, db="{ chars = { ['%s'] = { secret = '%s' } }, outbox = {}, settings = {} }" % (MEMBER, "66" * 32))
    relay_section(b, nsb, chars_sec(GOLD_T - 100, [char_row(MEMBER, "Testbench", "MAGE")]))
    b.eval("function(ns, c) return ns.linkStart(c, true).ok end")(nsb, CODE_B)
    relay_section(b, nsb, chars_sec(GOLD_T + 5, [char_row(MEMBER, "Testbench", "MAGE"), char_row(GOLD_GUID, "Testchar", "PRIEST")]))
    check(link_state(b)[0] == "Pending" and chip(b, nsb) == "pending", label, "R16 old site relink: can't be told apart, waits for me", list(link_state(b)))


def r17_loot_review_blockers(label):
    # A1: dynamic loot threshold (C_PartyInfo.GetLootThreshold / GetLootThreshold, fallback Rare 3).
    lua, ns = loot_runtime(label, ml=True)
    fire = lua.eval("function(e, ...) E2E_FIRE(e, ...) end")
    # A5: auto-starts on first eligible loot in a raid instance without ENCOUNTER_END.
    check(lua.eval("function(ns) return ns.loot.current() == nil end")(ns), label, "A5 starts with no session")
    lua.execute("GetLootThreshold = function() return 3 end")
    lua.execute("E2E_LOOT = { { item = 9999, name = 'Plain Ring', quality = 3 }, { item = 1001, name = 'Green Thing', quality = 2 } }")
    fire("LOOT_OPENED")
    r_cnt = lua.eval("function(ns) local s = ns.loot.current() return s ~= nil, s and #s.rows, s and s.rows[1].item, s and s.rows[1].boss, s and s.rows[1].enc end")(ns)
    check(list(r_cnt) == [True, 1, 9999, "Trash", None], label, "A1+A5+A8 rare tracked at rare threshold, auto-starts as Trash", r_cnt)
    # Fallback to Rare (3) when threshold can't be read.
    lua.execute("GetLootThreshold = nil C_PartyInfo = nil")
    check(lua.eval("function(ns) return ns.loot.qualityMin() end")(ns) == 3, label, "A1 fallback rare 3")
    # C_PartyInfo.GetLootThreshold overrides global.
    lua.execute("C_PartyInfo = { GetLootThreshold = function() return 4 end }")
    check(lua.eval("function(ns) return ns.loot.qualityMin() end")(ns) == 4, label, "A1+A2 C_PartyInfo.GetLootThreshold")

    # A2: C_PartyInfo.GetLootMethod (Enum.LootMethod.Masterlooter / numeric 2), C_ChatInfo.SendChatMessage, C_Item.GetItemInfo.
    lua2, ns2 = loot_runtime(label, ml=False)
    lua2.execute("""
      GetLootMethod = nil SendChatMessage = nil GetItemInfo = nil
      Enum = Enum or {} Enum.LootMethod = { Masterlooter = 2 }
      C_PartyInfo = { GetLootMethod = function() return Enum.LootMethod.Masterlooter, 0, nil end, GetLootThreshold = function() return 3 end }
      E2E_CHAT = {}
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.SendChatMessage = function(m, ch) E2E_CHAT[#E2E_CHAT+1] = { m = m, ch = ch } end
      C_Item = { GetItemInfo = function(id) return "Dal'Rend's Sacred Charge", nil, 3, 63, 58, "Weapon", "One-Handed Swords", 1, "", 135327, 0, 2, 7, 1 end }
    """)
    a2 = lua2.eval("function(ns) ns.loot.announce(1) local n = ns.getItemInfo(12940) return ns.loot.isML(), ns.ml.isMasterLoot(), ns.ml.mlName(), #E2E_CHAT, n end")(ns2)
    check(list(a2) == [True, True, "Testchar", 1, "Dal'Rend's Sacred Charge"], label, "A2 C_* fallbacks", a2)

    # A3: >= 60s roll does not duplicate on CHAT_MSG_LOOT, and winnerless Bank/DE is not overwritten when ML loots it.
    lua3, ns3 = loot_runtime(label, ml=True)
    fire3 = lua3.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire3("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
    lua3.execute("E2E_LOOT = { { item = 17204, name = 'Eye of Sulfuras', quality = 5 }, { item = 16922, name = 'Leggings of Transcendence', quality = 4 } }")
    fire3("LOOT_OPENED")
    lua3.globals().E2E_ADVANCE(75)  # past 60s default roll time
    lua3.eval("function(ns) local k = ns.loot.current().rows[1].k ns.ml.record(k, { decision = 'ms-roll', name = 'Testwin', roll = 88 }) end")(ns3)
    fire3("CHAT_MSG_LOOT", "Testwin receives loot: %s." % link(17204, "Eye of Sulfuras", "ff8000"))
    # Second item marked disenchant with no enchanter set; ML loots it to DE.
    lua3.eval("function(ns) local k = ns.loot.current().rows[2].k ns.ml.disenchant(k) end")(ns3)
    fire3("CHAT_MSG_LOOT", "You receive loot: %s." % link(16922, "Leggings of Transcendence"))
    a3 = lua3.eval("function(ns) local rs = ns.loot.current().rows return #rs, rs[1].winner, rs[2].decision, rs[2].winner end")(ns3)
    check(list(a3) == [2, "Player-4395-0ABCDEF2", "disenchant", None], label, "A3 no dup after 75s & winnerless DE preserved", a3)

    # A4: looting gold / item and re-opening corpse with shifted slot indices does not duplicate remaining items.
    lua4, ns4 = loot_runtime(label, ml=True)
    fire4 = lua4.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire4("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
    lua4.execute("GetLootSourceInfo = function() return 'Creature-0-1-409-1-11502-00000001' end")
    lua4.execute("E2E_LOOT = { { item = 17204, name = 'Eye of Sulfuras', quality = 5 }, { item = 16922, name = 'Leggings of Transcendence', quality = 4 } }")
    fire4("LOOT_OPENED")
    fire4("LOOT_CLOSED")
    # Item 1 looted (or gold in slot 1 cleared), item 2 shifts to slot 1.
    lua4.execute("E2E_LOOT = { { item = 16922, name = 'Leggings of Transcendence', quality = 4 } }")
    fire4("LOOT_OPENED")
    a4 = lua4.eval("function(ns) return #ns.loot.current().rows, ns.loot.slotRow(1) == ns.loot.current().rows[2].k end")(ns4)
    check(list(a4) == [2, True], label, "A4 shifted slot reuses existing row", a4)

    # A6: overlapping raids — feed.raidAt prefers matching instance and player roster membership.
    ov_feed = golden.feed_lua(signing.feed([
        signing.section("raids", "guild", T9, {"raids": [
            {"group": 1, "name": "Onyxia Raid", "instance": "Onyxia's Lair", "size": 40, "mode": "open", "kind": "recurring", "oneOff": None, "nights": [],
             "next": [{"event": "ev-ony", "start": T9 - 600, "end": T9 + 7200, "cancelled": False}], "counts": {}},
            {"group": 2, "name": "UBRS Group A", "instance": "Upper Blackrock Spire", "size": 10, "mode": "open", "kind": "one_off", "oneOff": None, "nights": [],
             "next": [{"event": "ev-ubrs-a", "start": T9 - 600, "end": T9 + 7200, "cancelled": False}], "counts": {}},
            {"group": 3, "name": "UBRS Group B", "instance": "Upper Blackrock Spire", "size": 10, "mode": "open", "kind": "one_off", "oneOff": None, "nights": [],
             "next": [{"event": "ev-ubrs-b", "start": T9 - 600, "end": T9 + 7200, "cancelled": False}], "counts": {}},
        ]}),
        signing.section("rosters", "guild", T9, {"rosters": [
            {"group": 1, "members": []},
            {"group": 2, "members": [{"guid": "Player-4395-0ABCDEF2", "name": "Testwin", "class": "WARRIOR"}]},
            {"group": 3, "members": [{"guid": harness.GUID, "name": "Testchar", "class": "PRIEST"}]},
        ]}),
    ]), fetched=T9)
    lua6, ns6 = harness.new(label, t0=T9 + 60, feed_lua=ov_feed)
    harness.login(lua6)
    lua6.eval("function(ns) ns.feed.verifyNow() end")(ns6)
    lua6.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    harness.enter_raid(lua6, "Upper Blackrock Spire", 229)
    a6 = lua6.eval("function(ns) local s = ns.loot.start(false) return s.group, s.event end")(ns6)
    check(list(a6) == [3, "ev-ubrs-b"], label, "A6 picks matching instance + roster raid", a6)

    # A7: non-officer ML can still send after disbanding raid (group loot / solo).
    lua7, ns7 = loot_runtime(label, ml=True, officer=False, leader=False)
    fire7 = lua7.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire7("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
    lua7.execute("E2E_LOOT = { { item = 17204, name = 'Eye of Sulfuras', quality = 5 } }")
    fire7("LOOT_OPENED")  # the row comes from the master looter's loot window; the chat line then names the winner
    fire7("CHAT_MSG_LOOT", "Testwin receives loot: %s." % link(17204, "Eye of Sulfuras", "ff8000"))
    # Disband raid: no longer ML or in raid.
    lua7.execute("E2E_LOOT_METHOD = 'group' E2E_ML_PARTY = nil E2E_RAID = nil")
    a7 = lua7.eval("function(ns) local ok = ns.loot.canSend() local m, err = ns.loot.markReady() return ok, m, err, ns.loot.current().ml end")(ns7)
    check(list(a7) == [True, True, None, harness.GUID], label, "A7 ML can still markReady after disband", a7)

    # A8: lastBoss expires -> Trash (no enc); different corpse -> Trash; UBRS non-encounter NPCs -> named boss + enc; boss edit clears enc.
    lua8, ns8 = loot_runtime(label, ml=True)
    fire8 = lua8.eval("function(e, ...) E2E_FIRE(e, ...) end")
    fire8("ENCOUNTER_END", 276, "Pyroguard Emberseer", 1, 10, 1)
    lua8.execute("GetLootSourceInfo = function() return 'Creature-0-1-229-1-9816-00000001' end")
    lua8.execute("E2E_LOOT = { { item = 16922, name = 'Leggings of Transcendence', quality = 4 } }")
    fire8("LOOT_OPENED")
    fire8("LOOT_CLOSED")
    # Loot a different trash corpse right after Emberseer dies (before 180s expiry!).
    lua8.execute("GetLootSourceInfo = function() return 'Creature-0-1-229-1-9818-00000099' end")
    lua8.execute("E2E_LOOT = { { item = 18814, name = 'Choker of the Fire Lord', quality = 4 } }")
    fire8("LOOT_OPENED")
    fire8("LOOT_CLOSED")
    # Loot Jed Runewatcher (creature id 10509, no ENCOUNTER_END).
    lua8.execute("GetLootSourceInfo = function() return 'Creature-0-1-229-1-10509-00000002' end")
    lua8.execute("E2E_LOOT = { { item = 17204, name = 'Eye of Sulfuras', quality = 5 } }")
    fire8("LOOT_OPENED")
    fire8("LOOT_CLOSED")
    # Advance past 180s expiry with nil loot source -> Trash (no enc).
    lua8.globals().E2E_ADVANCE(240)
    lua8.execute("GetLootSourceInfo = nil")
    # (a row now comes only from the loot window, so this one is opened there, not named by a chat line)
    lua8.execute("E2E_LOOT = { { item = 19137, name = 'Onslaught Girdle', quality = 4 } }")
    fire8("LOOT_OPENED")
    fire8("LOOT_CLOSED")
    # Editing boss clears enc.
    lua8.eval("function(ns) ns.loot.edit(ns.loot.current().rows[1].k, { boss = 'Trash' }) end")(ns8)
    a8 = lua8.eval("""function(ns)
      local rs = ns.loot.current().rows
      return rs[1].boss, rs[1].enc, rs[2].boss, rs[2].enc, rs[3].boss, rs[3].enc, rs[4].boss, rs[4].enc
    end""")(ns8)
    check(list(a8) == ["Trash", None, "Trash", None, "Jed Runewatcher", 10509, "Trash", None], label, "A8 boss/trash attribution & edit clears enc", a8)


def r18_loot_review_remaining(label):
    # A9: Hyjal Summit and Barrow Deeps survive syncPlace() and label properly.
    lua, ns = loot_runtime(label, ml=True, instances=("Hyjal Summit", "Barrow Deeps", "The Barrow Deeps"))
    for inst in ("Hyjal Summit", "Barrow Deeps", "The Barrow Deeps"):
        lua.execute("E2E_INSTANCE = { name = %r, typ = 'raid', mapId = 9999 }" % inst)
        a9 = lua.eval("function(ns) local s = ns.loot.start(false) ns.loot.syncPlace() return ns.loot.isRaidName(s.instance), ns.loot.instanceLabel(s), s.recording end")(ns)
        check(list(a9) == [True, inst, True], label, "A9 Forever raid survives syncPlace", inst, a9)

    # A16: loot.member checks party1..4 and is case-insensitive; loot.give strips -Realm and ignores case.
    lua2, ns2 = loot_runtime(label, ml=True)
    lua2.execute("""
      IsInRaid = function() return false end
      UnitName = function(u) if u == 'player' then return 'Testchar' elseif u == 'party1' then return 'PartyPal-OtherRealm' end end
      UnitGUID = function(u) if u == 'player' then return E2E_GUID elseif u == 'party1' then return 'Player-4395-00000099' end end
      UnitClass = function(u) if u == 'party1' then return 'Paladin', 'PALADIN' end return 'Mage', 'MAGE' end
      GetMasterLootCandidate = function(slot, i) if i == 1 then return 'PartyPal-OtherRealm' end end
    """)
    a16 = lua2.eval("function(ns) local g, c, n = ns.loot.member('partypal') local ok = ns.loot.give(1, 'PARTYPAL') return g, c, n, ok, #E2E_GIVEN end")(ns2)
    check(list(a16) == ["Player-4395-00000099", "PALADIN", "PartyPal", True, 1], label, "A16 party member + cross-realm give", a16)

    # A18: winnerless Bank/DE does not warn not-linked; markReady calls matchRaid when s.group was nil.
    lua3, ns3 = loot_runtime(label, ml=True)
    lua3.eval("function(ns) local s = ns.loot.start(true) s.group, s.event = nil, nil local r = ns.loot.addRow({ item = 16922, name = 'Leggings' }) r.decision = 'disenchant' r.method = 'DE' r.winner = nil end")(ns3)
    a18 = lua3.eval("function(ns) local rv = ns.loot.review() local ok, err = ns.loot.markReady() return rv.notLinked, ok, err, ns.loot.current().group end")(ns3)
    check(list(a18) == [0, True, None, 2], label, "A18 winnerless DE no not-linked & markReady matches raid", a18)

    # A19: feed.load evicts cached chars: sections omitted by a newer Feed.lua (e.g. demoted officer).
    f_off = loot_feed(officer=True)
    lua4, ns4 = harness.new(label, t0=T9 + 60, feed_lua=f_off)
    harness.login(lua4)
    lua4.eval("function(ns) ns.feed.verifyNow() end")(ns4)
    check(lua4.eval("function(ns) return ns.feed.isOfficer() end")(ns4) is True, label, "A19 starts as officer")
    # Newer Feed.lua arrives without officer section.
    f_no_off = golden.feed_lua(signing.feed([
        signing.section("chars", "guild", T9 + 120, {"chars": [{"guid": harness.GUID, "name": "Testchar", "class": "PRIEST", "level": 60}]}),
        signing.section("me", "chars:" + harness.GUID, T9 + 120, {"user": {"display": "Testchar"}, "chars": [], "signups": [], "links": []}),
    ]), fetched=T9 + 120)
    lua4.execute(f_no_off)
    lua4.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns4)
    check(lua4.eval("function(ns) return ns.feed.isOfficer() end")(ns4) is False, label, "A19 evicted stale officer section")

    # C1 (S3): feed.lootNote returns guild loot note for everyone when present, else officer lootNotes for officers.
    c1_feed = golden.feed_lua(signing.feed([
        signing.section("loot", "guild", T9, {"loot": [
            {"event": "ev1", "group": 2, "boss": "Ragnaros", "item": 17204, "name": "Eye", "winner": "Player-4395-0ABCDEF2", "wname": "Testwin", "method": "MS", "at": T9, "note": "Public locked note"},
            {"event": "ev1", "group": 2, "boss": "Ragnaros", "item": 16922, "name": "Legs", "winner": "Player-4395-0ABCDEF2", "wname": "Testwin", "method": "MS", "at": T9},
        ]}),
    ]), fetched=T9)
    lua5, ns5 = harness.new(label, t0=T9 + 60, feed_lua=c1_feed)
    harness.login(lua5)
    lua5.eval("function(ns) ns.feed.verifyNow() end")(ns5)
    c1 = lua5.eval("function(ns) local l = ns.feed.lootHistory() return ns.feed.lootNote(l[1]), ns.feed.lootNote(l[2]) == nil end")(ns5)
    check(list(c1) == ["Public locked note", True], label, "C1 guild loot note shown to non-officer", c1)

    # BLO-71 (owner decision Dec 15, 2026): wishlists section is relayed to EVERY guild member regardless of `viewers`
    # (deprecated/ignored); signature and `chars:` scope checks stay enforced; optional `window` field is accepted.
    WL_LISTED = "Player-1234-0ABCDEF3"
    WL_UNLISTED = "Player-1234-0ABCDEF4"
    wl_with_viewers = signing.section("wishlists", "guild", GOLD_T + 100, {
        "phase": {"id": "p1", "name": "Phase 1", "raids": [2], "lockAt": GOLD_T},
        "council": [], "items": [], "lists": [],
        "viewers": [GOLD_GUID, WL_LISTED],
    })
    wl_no_viewers_window = signing.section("wishlists", "guild", GOLD_T + 200, {
        "phase": {"id": "p1", "name": "Phase 1", "raids": [2], "lockAt": GOLD_T + 86400},
        "window": {"from": "2026-12-15T16:00:00Z", "until": "2026-12-16T01:00:00Z"},
        "council": [], "items": [], "lists": [
            {"guid": WL_UNLISTED, "name": "Testpug", "class": "ROGUE", "groups": [2], "lockedAt": GOLD_T, "priority": True, "entries": [[17107, 1, 1, 0]]},
        ],
    })
    chars_s = signing.section("chars", "guild", GOLD_T + 100, {"chars": [
        {"guid": GOLD_GUID, "name": "Testchar", "class": "PRIEST", "level": 60},
        {"guid": WL_LISTED, "name": "Testbench", "class": "MAGE", "level": 60},
        {"guid": WL_UNLISTED, "name": "Testpug", "class": "ROGUE", "level": 60},
    ]})
    relay_feed = golden.feed_lua(signing.feed([chars_s, wl_with_viewers]), fetched=GOLD_T + 100)
    ra, nsra = harness.new(label, guid=GOLD_GUID, t0=GOLD_T + 120, feed_lua=relay_feed)
    harness.login(ra)
    ra.eval("function(ns) ns.feed.verifyNow() end")(nsra)
    # Requester NOT in deprecated `viewers` asks relay -> receives both chars AND wishlists.
    rb_all, nsrb_all = harness.new(label, guid=WL_UNLISTED, t0=GOLD_T + 120)
    rb_all.execute("E2E_NAME = 'Testpug'")
    harness.login(rb_all)
    ra.globals().E2E_DELIVER("GUILDADDON", "REQ -", "WHISPER", "Testpug-Example")
    for _ in range(40):
        for x in (ra, rb_all):
            x.globals().E2E_ADVANCE(0.5)
        wire(ra, rb_all, "Testpug", "Testchar-Example")
    rb_all.eval("function(ns) ns.feed.verifyNow() end")(nsrb_all)
    check(rb_all.eval("function(ns) return ns.feed.get('chars') ~= nil, ns.feed.get('wishlists') ~= nil end")(nsrb_all) == (True, True),
          label, "BLO-71 relay sends wishlists to every guild member regardless of viewers")
    # Sync.lua accepts relayed wishlists with `window` and no `viewers` field.
    acc = rb_all.eval("function(ns, s) local r = ns.feed.offer(s, 'relay:Testchar') ns.feed.verifyNow() return r end")(nsrb_all, rb_all.table_from(wl_no_viewers_window))
    check(acc in ("queued", "used"), label, "BLO-71 Sync.lua accepts relayed wishlists with window and no viewers", acc)
    win = rb_all.eval("function(ns) local w = ns.feed.get('wishlists') return w and w.window and w.window.from, w and w.window and w.window['until'] end")(nsrb_all)
    check(win == ("2026-12-15T16:00:00Z", "2026-12-16T01:00:00Z"), label, "BLO-71 wishlists window fields preserved", win)
    # Signature check still enforced on relayed wishlists.
    bad_wl = dict(wl_no_viewers_window, sig="00" * 64, t=GOLD_T + 300)
    rb_bad, nsrb_bad = harness.new(label, guid=WL_UNLISTED, t0=GOLD_T + 320)
    harness.login(rb_bad)
    rb_bad.eval("function(ns, s) ns.feed.offer(s, 'relay:Testchar') ns.feed.verifyNow() end")(nsrb_bad, rb_bad.table_from(bad_wl))
    check(rb_bad.eval("function(ns) return ns.feed.get('wishlists') == nil end")(nsrb_bad) is True, label, "BLO-71 bad signature on relayed wishlists still rejected")
    # Golden feed/wishlists.window.v1.json verifies and loads cleanly.
    wl_win_golden = json.load(open(os.path.join(ROOT, "feed", "wishlists.window.v1.json"), encoding="utf-8"))["section"]
    rb_g, nsrb_g = harness.new(label, guid=WL_UNLISTED, t0=GOLD_T + 120)
    harness.login(rb_g)
    rb_g.eval("function(ns, s) ns.feed.offer(s, 'relay:Testchar') ns.feed.verifyNow() end")(nsrb_g, rb_g.table_from(wl_win_golden))
    check(rb_g.eval("function(ns) local w = ns.feed.get('wishlists') return w ~= nil and type(w.window) == 'table' and w.window['until'] ~= nil end")(nsrb_g) is True,
          label, "BLO-71 golden wishlists.window.v1.json verifies via relay")

    # X4 / C4: wname strips -Realm and NFC-normalizes before signing.
    lua6, ns6 = loot_runtime(label, ml=True)
    lua6.eval("function(ns) local s = ns.loot.start(true) local r = ns.loot.addRow({ item = 16922, name = 'Legs', winner = 'Player-4395-0ABCDEF2', wname = 'E\\204\\129lise-Fairbanks' }) end")(ns6)
    p6 = lua6.eval("function(ns) return ns.loot.payload(ns.loot.current()).items[1].wname end")(ns6)
    check(p6 == "Élise", label, "C4 wname strips -Realm and NFC-normalizes", repr(p6))

    # X5 / C5: Outbox.lua has sentences for canonical site signup refusal codes including role and dpsType.
    c5 = lua6.eval("function(ns) return ns.outbox.reasonText({ reason = 'role' }), ns.outbox.reasonText({ reason = 'dpsType' }) end")(ns6)
    check(c5[0] and "Tank" in c5[0] and c5[1] and "Melee" in c5[1], label, "C5 Outbox role & dpsType reasons", c5)


def r19_guild_section_eviction(label):
    """feed.load evicts stale cached guild sections (e.g. wishlists) omitted by a newer Feed.lua, while keeping older
    snapshots and newer relayed sections safe."""
    T = GOLD_T + 1000
    chars_t0 = signing.section("chars", "guild", T, {"chars": [{"guid": harness.GUID, "name": "Testchar", "class": "PRIEST", "level": 60}]})
    wl_t0 = signing.section("wishlists", "guild", T, {
        "phase": {"id": "p1", "name": "Phase 1", "raids": [2], "lockAt": T},
        "council": [], "items": [], "lists": [
            {"guid": harness.GUID, "name": "Testchar", "class": "PRIEST", "groups": [2], "lockedAt": T, "priority": True, "entries": [[17107, 1, 1, 0]]},
        ],
    })
    me_t0 = signing.section("me", "chars:" + harness.GUID, T, {"user": {"display": "Testchar"}, "chars": [], "signups": [], "links": []})

    # 1. Newer Feed.lua omitting wishlists -> cached wishlists evicted from feedCache.guild and sections.
    f_with_wl = golden.feed_lua(signing.feed([chars_t0, wl_t0, me_t0]), fetched=T)
    lua, ns = harness.new(label, t0=T + 60, feed_lua=f_with_wl)
    harness.login(lua)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    check(lua.eval("function(ns) return ns.feed.get('wishlists') ~= nil, ns.ml.wishlists() ~= nil end")(ns) == (True, True),
          label, "R19 starts with cached wishlists")

    f_no_wl = golden.feed_lua(signing.feed([
        signing.section("chars", "guild", T + 120, {"chars": [{"guid": harness.GUID, "name": "Testchar", "class": "PRIEST", "level": 60}]}),
        signing.section("me", "chars:" + harness.GUID, T + 120, {"user": {"display": "Testchar"}, "chars": [], "signups": [], "links": []}),
    ]), fetched=T + 120)
    lua.execute(f_no_wl)
    lua.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns)
    evicted = lua.eval("function(ns) return ns.feed.get('wishlists') == nil, ns.feed.section('wishlists') == nil, ns.db().feedCache.guild.wishlists == nil, ns.ml.wishlists() == nil, ns.feed.get('chars') ~= nil end")(ns)
    check(list(evicted) == [True, True, True, True, True], label, "R19 newer Feed.lua evicts omitted wishlists and keeps chars", evicted)

    # 2. Older/stale Feed.lua (fetched < prevFetched) omitting wishlists -> must NOT evict cached wishlists.
    wl_t2 = signing.section("wishlists", "guild", T + 200, {
        "phase": {"id": "p2", "name": "Phase 2", "raids": [2], "lockAt": T + 200},
        "council": [], "items": [], "lists": [],
    })
    f_t2 = golden.feed_lua(signing.feed([chars_t0, wl_t2, me_t0]), fetched=T + 200)
    lua.execute(f_t2)
    lua.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns)
    check(lua.eval("function(ns) return ns.feed.get('wishlists') ~= nil end")(ns) is True, label, "R19 reloaded wishlists at T+200")
    f_older_no_wl = golden.feed_lua(signing.feed([chars_t0, me_t0]), fetched=T + 150)
    lua.execute(f_older_no_wl)
    lua.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns)
    kept_old = lua.eval("function(ns) return ns.feed.get('wishlists') ~= nil, ns.db().feedCache.guild.wishlists ~= nil end")(ns)
    check(list(kept_old) == [True, True], label, "R19 older Feed.lua does not evict cached wishlists", kept_old)

    # 3. Relay safety: a relayed wishlists newer than Feed.lua survives /reload on the same Feed.lua,
    #    and is evicted only once a newer Feed.lua (fetched >= relayed.t) omits it.
    lua2, ns2 = harness.new(label, t0=T + 60, feed_lua=golden.feed_lua(signing.feed([chars_t0, me_t0]), fetched=T))
    harness.login(lua2)
    lua2.eval("function(ns) ns.feed.verifyNow() end")(ns2)
    wl_relayed = signing.section("wishlists", "guild", T + 50, {
        "phase": {"id": "p1", "name": "Phase 1", "raids": [2], "lockAt": T + 50},
        "council": [], "items": [], "lists": [],
    })
    acc = lua2.eval("function(ns, s) local r = ns.feed.offer(s, 'relay:Guildmate') ns.feed.verifyNow() return r end")(ns2, lua2.table_from(wl_relayed))
    check(acc in ("queued", "used"), label, "R19 relayed wishlists accepted", acc)
    # Reload with the same older Feed.lua (fetched=T < relayed.t=T+50): must keep relayed wishlists.
    lua2.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns2)
    kept_relay = lua2.eval("function(ns) return ns.feed.get('wishlists') ~= nil, ns.db().feedCache.guild.wishlists ~= nil end")(ns2)
    check(list(kept_relay) == [True, True], label, "R19 relayed wishlists newer than Feed.lua survives reload", kept_relay)
    # Now a newer Feed.lua (fetched=T+100 >= T+50) omits wishlists -> evicts it.
    lua2.execute(golden.feed_lua(signing.feed([chars_t0, me_t0]), fetched=T + 100))
    lua2.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns2)
    evicted_relay = lua2.eval("function(ns) return ns.feed.get('wishlists') == nil, ns.db().feedCache.guild.wishlists == nil end")(ns2)
    check(list(evicted_relay) == [True, True], label, "R19 newer Feed.lua evicts stale relayed wishlists", evicted_relay)

    # 4. No Feed.lua at all: relayed wishlists survives /reload untouched.
    lua3, ns3 = harness.new(label, t0=T + 60)
    harness.login(lua3)
    lua3.eval("function(ns, s) ns.feed.offer(s, 'relay:Guildmate') ns.feed.verifyNow() end")(ns3, lua3.table_from(wl_relayed))
    lua3.eval("function(ns) ns.feed.load() ns.feed.verifyNow() end")(ns3)
    check(lua3.eval("function(ns) return ns.feed.get('wishlists') ~= nil end")(ns3) is True,
          label, "R19 relayed wishlists survives reload without Feed.lua")


TESTS = [r1_signup_golden, r2_loot_golden, r3_signup_rules, r4_feed_rules, r5_feed_slices_and_cache, r6_outbox, r7_imports,
         r8_link_outbox, r9_loot, r10_relay, throttle_check, r11_relay_retry, r12_account_storage, r13_signup_role,
         r14_relay_bulk_lib, r15_secret_chat, r16_link_via_guild_chars, r17_loot_review_blockers, r18_loot_review_remaining,
         r19_guild_section_eviction]


def main():
    failed = 0
    for label in ("luajit", "lua51"):
        for t in TESTS:
            try:
                t(label)
            except Exception as e:  # report every requirement, not only the first failure
                failed += 1
                print("FAIL", label, t.__name__, repr(e)[:600])
    if failed:
        raise AssertionError("%d sync requirement test(s) failed" % failed)
    print("sync tests passed (%d requirements x 2 runtimes)" % len(TESTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
