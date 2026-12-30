"""Master-loot requirement tests (loot rules sections 8-11; contract/SPEC.md 3.8; mockups addon-loot-v1). Both runtimes.

R1  rank line: present guild raid members with wishlist priority only; absent, not in the guild, no priority, struck and
    received are left out with the reason; best (lowest) fixed rank first, gaps kept.
R2  one raider at the best rank: recorded as rank-roll with rank and copy, no roll, no prompt.
R3  two or more at the best rank: a Roll / Pass prompt to each (addon message from the master looter); /roll 1-100; the
    highest roll wins; a tie at the top rolls again among the tied only; only a prompted raider's first roll of the
    right range in a round counts.
R4  pass or no answer drops that raider; the next best rank is prompted; when every listed raider passed, MS / OS opens.
R5  MS / OS is locked while a present listed raider hasn't passed; the override needs a reason of 3-200 characters
    after trimming (2 and 201 refused, 3 and 200 taken, whitespace only refused); the reason is kept on the row.
R6  MS / OS: every present raider; /roll 100 = MS, /roll 99 = OS; any MS beats every OS; an MS tie rolls again on MS
    only; OS counts only 1-99; the highest OS wins when nobody rolled MS.
R7  council item: no rank line; the council's choice of any present raid member, with or without priority; not someone
    absent; council is refused for an ordinary item and an ordinary decision for a council item.
R8  a character without wishlist priority gets an ordinary item only as MS / OS: rank-roll and override to them are
    refused or recorded as MS / OS; the outcome override needs the reason.
R9  Bank only for bind-on-equip items and to the Banker; Disenchant to the Enchanter; an empty setting or a character
    not in the raid still records the decision, given by hand; BoE from the client's item info without feed data.
R10 the master-loot popup state exists only for the master looter while the loot method is Master loot.
R11 prompts over addon messages: raiders trust only the current master looter; a prompt ends at its time (also when
    minimized) and on the master looter's end message; the master looter gets the same prompt when listed; raiders
    without the addon get one raid-chat line per round and "pass" in raid chat counts; one result line per round.
R12 roll time: half of the rollTime START_LOOT_ROLL reported (kept in saved variables, else 60 s), rounded half up,
    minimum 5 s.
R13 `loot` v2: markReady makes a v2 string with decision, reason, rank, copy, tied and roll; a list without decisions
    is the v1 golden envelope unchanged; the golden `loot.v2` payload is what the addon makes from the same rows.
R14 the relay keeps `loot` v1 and v2 strings and refuses other versions.
R15 Review & send: only the rows that still need a decision, and every override with its reason.
R16 Settings: Banker and Enchanter are kept in the account's saved variables (pickers from the guild roster).
R17 skipping the order by hand is an override: on an ordinary item without a decision, ms-roll, os-roll, bank and
    disenchant while a present listed raider hasn't passed, and rank-roll for a raider outside the best remaining rank,
    are refused without a reason ("locked") and with a bad one ("reason"); a 3-200 character reason (or the reason an
    "Override and start" MS / OS round already gave) records it with the reason, which goes out in loot v2; once
    everyone listed passed, MS / OS needs none.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing, ui_fixtures as F  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "contract", "golden")


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def L(t):
    """A Lua table (array or map) as Python."""
    return F._py(t)


def ev(lua, src, *args):
    return lua.eval(src)(*args)


def rt(label, **kw):
    lua, ns = F._ml_rt(label, **kw)
    F.ml_loot(lua, [F.CAPE, F.SULFURAS, F.BINDINGS, F.STAFF])
    ks = {i: F.row_k(lua, ns, i) for i in (F.CAPE, F.SULFURAS, F.BINDINGS, F.STAFF)}
    return lua, ns, ks


def sys_roll(lua, who, roll, hi=100):
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "%s rolls %d (1-%d)" % (who, roll, hi))


def row(lua, ns, k):
    r = L(ev(lua, "function(ns, k) local r = ns.loot.row(k) return { decision = r.decision, wname = r.wname, rank = r.rank, copy = r.copy, "
                     "tied = r.tied, roll = r.roll, reason = r.reason, method = r.method, byHand = r.byHand, overFrom = r.overFrom, winner = r.winner, inBags = r.inBags, "
                     "directNoAddon = r.directNoAddon, directPassedFrom = r.directPassedFrom, directPassedRank = r.directPassedRank } end", ns, k))
    return r if isinstance(r, dict) else {}


def prompt(lua, ns):
    p = ev(lua, "function(ns) local p = ns.ml.openPrompt() if not p then return nil end table.sort(p.names) "
                "return { id = p.id, kind = p.kind, rank = p.rank, tied = p.tied, names = p.names, secs = p.secs, round = p.round } end", ns)
    return L(p) if p is not None else None


def sent(lua):
    out = ev(lua, "function() local t = {} for i, m in ipairs(E2E_SENT) do t[i] = m.channel .. '|' .. m.msg end E2E_SENT = {} return t end")
    return L(out)


def chat(lua):
    out = ev(lua, "function() local t = {} for i, m in ipairs(E2E_CHAT) do t[i] = m.ch .. '|' .. m.m end E2E_CHAT = {} return t end")
    return L(out)


# ---------------------------------------------------------------- R1, R2
def r1_line(label):
    lua, ns, ks = rt(label)
    line = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, F.CAPE))
    ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line["ranks"]]
    check(ranks == [(1, ["Testaxe", "Testblade", "Testwin"]), (2, ["Testcurse", "Testfrost"]), (4, ["Testchar", "Testknife", "Testspark"])],
          label, "R1 ranks", ranks)
    skipped = sorted((x["name"], x["why"]) for x in line["skipped"])
    check(skipped == [("Testabsent", "absent"), ("Testhymn", "struck"), ("Testlight", "received"), ("Testrime", "no-priority"),
                      ("Teststab", "not-in-guild")], label, "R1 skipped", skipped)
    ch = [r for r in line["ranks"][2]["raiders"] if r["name"] == "Testchar"][0]
    check(ch["copy"] == 2, label, "R1 best open copy (the received copy is not in line)", ch)
    st = L(ev(lua, "function(ns, k) local s = ns.ml.state(k) return { council = s.council, boe = s.boe, locked = s.msosLocked, data = s.data } end", ns, ks[F.CAPE]))
    check(st == {"council": False, "boe": False, "locked": True, "data": True}, label, "R1 state", st)
    check(ev(lua, "function(ns) return ns.ml.hasPriority('Testtotem') end", ns) is False, label, "R1 empty list: no priority")
    check(ev(lua, "function(ns) return ns.ml.hasPriority('Teststorm') end", ns) is False, label, "R1 no list: no priority")


def r2_single(label):
    lua, ns, ks = rt(label)
    sent(lua)
    ok = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, ks[F.STAFF]))
    check(ok == [True, "single"], label, "R2 single", ok)
    r = row(lua, ns, ks[F.STAFF])
    check((r["decision"], r["wname"], r["rank"], r["copy"], r["tied"], r.get("roll")) == ("rank-roll", "Testspark", 1, 1, 1, None),
          label, "R2 recorded without a roll", r)
    check(prompt(lua, ns) is None and not any("MLP:" in m for m in sent(lua)), label, "R2 no prompt")


# ---------------------------------------------------------------- R3, R4
def r3_tie(label):
    lua, ns, ks = rt(label)
    opened = sent(lua)
    check(any(m == "RAID|MLV:1" for m in opened), label, "R3 presence check when the loot window opens", opened)
    check(not any("MLD:" in m for m in opened),
          label, "R3 no passive drop notes sent on loot open", opened)
    chat(lua)
    k = ks[F.CAPE]
    ok = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k))
    check(ok == [True, "prompt"], label, "R3 prompt", ok)
    p = prompt(lua, ns)
    check(p["kind"] == "R" and p["rank"] == 1 and p["tied"] == 3 and p["names"] == ["Testaxe", "Testblade", "Testwin"] and p["secs"] == 30,
          label, "R3 prompt round", p)
    msgs = sent(lua)
    mlp = [m for m in msgs if m.startswith("RAID|MLP:1:")]
    check(len(mlp) == 1 and mlp[0].endswith(":R:%d:30:1:3:Testaxe,Testblade,Testwin" % F.CAPE), label, "R3 MLP message", msgs)
    sys_roll(lua, "Testcurse", 99)              # not prompted: ignored
    sys_roll(lua, "Testwin", 70, hi=99)         # wrong range: doesn't count
    sys_roll(lua, "Testwin", 50)
    sys_roll(lua, "Testwin", 95)                # second roll: ignored
    sys_roll(lua, "Testaxe", 50)
    sys_roll(lua, "Testblade", 20)
    p2 = prompt(lua, ns)
    check(p2 is not None and p2["names"] == ["Testaxe", "Testwin"] and p2["round"] == 2 and p2["rank"] == 1 and p2["tied"] == 3,
          label, "R3 the top tie rolls again among the tied only", p2)
    sys_roll(lua, "Testblade", 100)             # dropped by the first round: ignored
    sys_roll(lua, "Testaxe", 12)
    sys_roll(lua, "Testwin", 88)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["rank"], r["copy"], r["tied"], r["roll"], r["method"]) == ("rank-roll", "Testwin", 1, 1, 3, 88, "MS"),
          label, "R3 highest wins", r)
    check(prompt(lua, ns) is None, label, "R3 closed")
    rolls = L(ev(lua, "function(ns, k) local t = {} for _, x in ipairs(ns.loot.row(k).rolls) do t[#t+1] = x.name .. ':' .. tostring(x.roll) .. ':' .. x.kind end return t end", ns, k))
    check(rolls == ["Testwin:50:Roll", "Testaxe:50:Roll", "Testblade:20:Roll", "Testaxe:12:Roll", "Testwin:88:Roll"], label, "R3 rolls heard", rolls)


def r4_pass(label):
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    pid = prompt(lua, ns)["id"]
    lua.globals().E2E_DELIVER(ev(lua, "function(ns) return ns.prefix end", ns), "MLA:1:%s:P" % pid, "RAID", "Testaxe-Testrealm")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testblade-Testrealm")
    lua.globals().E2E_ADVANCE(31)                 # Testwin doesn't answer: Pass
    p = prompt(lua, ns)
    check(p is not None and p["rank"] == 2 and p["names"] == ["Testcurse", "Testfrost"], label, "R4 next rank prompted", p)
    st = L(ev(lua, "function(ns, k) local s = ns.ml.state(k) local t = {} for n in pairs(s.passed) do t[#t+1] = n end table.sort(t) return t end", ns, k))
    check(st == ["testaxe", "testblade", "testwin"], label, "R4 dropped", st)
    lua.globals().E2E_ADVANCE(31)
    p = prompt(lua, ns)
    check(p is not None and p["rank"] == 4 and p["names"] == ["Testchar", "Testknife", "Testspark"], label, "R4 rank 4", p)
    check(list(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k)) == [None, "locked"], label, "R4 MS / OS still locked")
    lua.globals().E2E_ADVANCE(31)
    st = L(ev(lua, "function(ns, k) local s = ns.ml.state(k) return { all = s.allPassed, locked = s.msosLocked, open = s.prompt ~= nil } end", ns, k))
    check(st == {"all": True, "locked": False, "open": False}, label, "R4 everyone passed: MS / OS unlocked", st)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k) is True, label, "R4 MS / OS starts without a reason")
    check(row(lua, ns, k).get("reason") is None, label, "R4 no reason needed")


# ---------------------------------------------------------------- R5, R6
def r5_override(label):
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    start = lua.eval("function(ns, k, r) local ok, err = ns.ml.msosStart(k, r) return { ok = ok == true, err = err } end")
    check(L(start(ns, k, None)) == {"ok": False, "err": "locked"}, label, "R5 locked without a reason")
    for bad in ("ab", "x" * 201, "   ", "  a\t "):
        check(L(start(ns, k, bad)) == {"ok": False, "err": "reason"}, label, "R5 reason refused", repr(bad))
    for good in ("abc", "  abc  ", "y" * 200):
        check(ev(lua, "function(ns, r) return ns.ml.reason(r) end", ns, good) == good.strip(), label, "R5 reason taken", repr(good))
    check(ev(lua, "function(ns, r) return ns.ml.reason(r) end", ns, "é" * 200) is not None, label, "R5 counts characters, not bytes")
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)       # a rank prompt is open: the override closes it
    sent(lua)
    check(L(start(ns, k, "  Testwin is away and said he doesn't need it.  ")) == {"ok": True}, label, "R5 started with a reason")
    msgs = sent(lua)
    check(any(m.startswith("RAID|MLE:1:") for m in msgs) and any(":B:%d:30:0:0:*" % F.CAPE in m for m in msgs), label, "R5 rank round ended, MS / OS for all", msgs)
    sys_roll(lua, "Teststorm", 40)
    lua.globals().E2E_ADVANCE(31)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["roll"], r["reason"]) == ("ms-roll", "Teststorm", 40, "Testwin is away and said he doesn't need it."),
          label, "R5 reason kept on the row", r)


def r6_msos(label):
    lua, ns, ks = rt(label)
    k = ks[F.BINDINGS]
    check(L(ev(lua, "function(ns, k) return ns.ml.state(k).msosLocked end", ns, k)) is False, label, "R6 nobody listed: open")
    chat(lua)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k) is True, label, "R6 start")
    p = prompt(lua, ns)
    check(p["kind"] == "B" and len(p["names"]) == len(F.RAID_UNITS), label, "R6 every present raider", p)
    sys_roll(lua, "Testtotem", 99, hi=99)        # OS 99 (no priority: may roll)
    sys_roll(lua, "Testmend", 60)                # MS 60
    sys_roll(lua, "Teststorm", 60)               # MS 60: tie
    sys_roll(lua, "Testabsent", 100)             # not in the raid: ignored
    lua.globals().E2E_ADVANCE(31)
    p = prompt(lua, ns)
    check(p is not None and p["kind"] == "M" and p["names"] == ["Testmend", "Teststorm"], label, "R6 MS tie rolls again, MS only", p)
    sys_roll(lua, "Teststorm", 98, hi=99)        # OS in an MS reroll: doesn't count
    sys_roll(lua, "Testmend", 31)
    sys_roll(lua, "Teststorm", 30)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["roll"], r["method"]) == ("ms-roll", "Testmend", 31, "MS"), label, "R6 MS beats OS 99", r)
    # OS only: the highest OS; a 1-100 roll in an OS reroll doesn't count
    lua, ns, ks = rt(label)
    k = ks[F.BINDINGS]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k)
    sys_roll(lua, "Testtotem", 50, hi=99)
    sys_roll(lua, "Testmend", 50, hi=99)
    lua.globals().E2E_ADVANCE(31)
    p = prompt(lua, ns)
    check(p is not None and p["kind"] == "O" and p["names"] == ["Testmend", "Testtotem"], label, "R6 OS tie rolls again, OS only", p)
    sys_roll(lua, "Testmend", 100)               # MS range in an OS round: ignored
    sys_roll(lua, "Testmend", 20, hi=99)
    sys_roll(lua, "Testtotem", 70, hi=99)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["roll"], r["method"]) == ("os-roll", "Testtotem", 70, "OS"), label, "R6 highest OS", r)
    # nobody rolls: no decision, Bank / Disenchant next
    lua, ns, ks = rt(label)
    k = ks[F.BINDINGS]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k)
    lua.globals().E2E_ADVANCE(31)
    check(row(lua, ns, k).get("decision") is None and ev(lua, "function(ns, k) return ns.ml.state(k).nobody end", ns, k) is True,
          label, "R6 nobody rolled")


# ---------------------------------------------------------------- R7, R8
def r7_council(label):
    lua, ns, ks = rt(label)
    k = ks[F.SULFURAS]
    check(list(ev(lua, "function(ns, k) return ns.ml.record(k, { decision = 'ms-roll', name = 'Testwin' }) end", ns, k))[1] == "council",
          label, "R7 ordinary decision refused for a council item")
    st = L(ev(lua, "function(ns, k) local s = ns.ml.state(k) return { council = s.council, left = #s.left } end", ns, k))
    check(st == {"council": True, "left": 0}, label, "R7 council item has no line", st)
    check(list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k))[1] == "council", label, "R7 no rank roll")
    check(list(ev(lua, "function(ns, k) return ns.ml.council(k, 'Testabsent') end", ns, k))[1] == "absent", label, "R7 not someone absent")
    check(ev(lua, "function(ns, k) return ns.ml.council(k, 'Testtotem') end", ns, k) is True, label, "R7 any present raider, no priority too")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["method"]) == ("council", "Testtotem", "COUNCIL"), label, "R7 recorded", r)
    check(list(ev(lua, "function(ns, k) return ns.ml.council(k, 'Testwin') end", ns, ks[F.CAPE]))[1] == "council", label, "R7 council refused for an ordinary item")


def r8_priority(label):
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    rec = lua.eval("function(ns, k, d, n, r) local ok, err = ns.ml.record(k, { decision = d, name = n, reason = r }) return { ok = ok == true, err = err } end")
    check(L(rec(ns, k, "rank-roll", "Testrime", None)) == {"ok": False, "err": "no-priority"}, label, "R8 rank-roll refused without priority")
    check(L(rec(ns, k, "rank-roll", "Testtotem", None)) == {"ok": False, "err": "no-priority"}, label, "R8 empty list: refused")
    check(L(rec(ns, k, "override", "Teststorm", "Officer decision.")) == {"ok": False, "err": "no-priority"}, label, "R8 override to no priority refused")
    check(L(rec(ns, k, "rank-roll", "Teststorm", None)) == {"ok": False, "err": "no-priority"}, label, "R8 rank-roll for someone without a list")
    # (rank 1 hasn't passed yet, so MS before then is an override with a reason: R17)
    check(L(rec(ns, k, "ms-roll", "Teststorm", "Rank 1 raiders said they don't need it.")) == {"ok": True}, label, "R8 MS / OS for no priority")
    # outcome override: reason required; to a character without priority it is recorded as MS / OS
    ov = lua.eval("function(ns, k, d, r, kind) local ok, err = ns.ml.override(k, d, r, kind) return { ok = ok == true, err = err } end")
    check(L(ov(ns, k, "Testwin", "no")) == {"ok": False, "err": "reason"}, label, "R8 override needs a reason")
    check(L(ov(ns, k, "Testwin", "Teststorm left the raid before it was given.")) == {"ok": True}, label, "R8 override to a priority raider")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["overFrom"], r["reason"]) == ("override", "Testwin", "Teststorm", "Teststorm left the raid before it was given."),
          label, "R8 override recorded", r)
    check(L(ov(ns, k, "Testrime", "Testwin traded it to Testrime, officer approved.", "os")) == {"ok": True}, label, "R8 override to no priority")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["method"], r["overFrom"]) == ("os-roll", "Testrime", "OS", "Testwin"), label, "R8 recorded as OS", r)
    # a plain record that changes an earlier decision is an override: refused without a reason
    check(L(rec(ns, k, "ms-roll", "Testmend", None)) == {"ok": False, "err": "reason"}, label, "R8 change without a reason refused")


# ---------------------------------------------------------------- R9
def r9_bank(label):
    lua, ns, ks = rt(label)
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.CAPE]))[1] == "boe", label, "R9 Bank refused for bind on pickup")
    res = list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.BINDINGS]))
    r = row(lua, ns, ks[F.BINDINGS])
    given = L(lua.globals().E2E_GIVEN)
    check(res == [True, "given"] and (r["decision"], r["wname"], r["method"], r.get("byHand")) == ("bank", "Testtide", "BANK", None), label, "R9 bank to the banker", res, r)
    check(len(given) == 1, label, "R9 given in game", given)
    # Disenchant: the enchanter (Testfrost, in the raid); Testspark (rank 1) hasn't passed, so it takes a reason (R17)
    res = list(ev(lua, "function(ns, k) return ns.ml.disenchant(k, 'Testspark asked for it to be disenchanted.') end", ns, ks[F.STAFF]))
    r = row(lua, ns, ks[F.STAFF])
    check(res == [True, "given"] and (r["decision"], r["wname"], r["method"]) == ("disenchant", "Testfrost", "DE"), label, "R9 disenchant", res, r)
    # banker not in the raid, enchanter empty: recorded, given by hand
    lua, ns, ks = rt(label, banker="Testabsent", enchanter=None)
    res = list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.BINDINGS]))
    r = row(lua, ns, ks[F.BINDINGS])
    check(res == [True, "by-hand"] and r["decision"] == "bank" and r["byHand"] is True and len(L(lua.globals().E2E_GIVEN)) == 0, label, "R9 banker absent", res, r)
    res = list(ev(lua, "function(ns, k) return ns.ml.disenchant(k, 'Nobody listed needs it any more.') end", ns, ks[F.CAPE]))
    r = row(lua, ns, ks[F.CAPE])
    check(res == [True, "by-hand"] and r["decision"] == "disenchant" and r.get("wname") is None and r["byHand"] is True, label, "R9 no enchanter", res, r)
    st = ev(lua, "function(ns) return ns.loot.status(ns.loot.row(ns.loot.current().rows[1].k)) end", ns)
    p = L(ev(lua, "function(ns) return ns.loot.payload(ns.loot.current()) end", ns))
    de = [e for e in p["items"] if e["item"] == F.CAPE][0]
    check("winner" not in de and de["decision"] == "disenchant" and de["method"] == "DE", label, "R9 disenchant without a character is sent", de)
    # no wishlist data: Bank from the client's item info (bindType 2), unknown: off
    lua, ns, ks = rt(label, data=False)
    lua.execute("local gi = GetItemInfo GetItemInfo = function(id) local r = { gi(id) } if r[1] then r[14] = (tonumber(id) == %d) and 2 or nil end return unpack(r, 1, 14) end" % F.BINDINGS)
    check(ev(lua, "function(ns) return ns.ml.isBoe(%d) end" % F.BINDINGS, ns) is True, label, "R9 BoE from item info")
    check(ev(lua, "function(ns) return ns.ml.isBoe(%d) end" % F.CAPE, ns) is None, label, "R9 unknown binding")
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.CAPE]))[1] == "boe", label, "R9 unknown: Bank off")
    check(ev(lua, "function(ns, k) return ns.ml.state(k).data end", ns, ks[F.CAPE]) is False, label, "R9 no wishlist data")


# ---------------------------------------------------------------- R10, R11, R12
def r10_popup_only_ml(label):
    lua, ns, ks = rt(label)
    check(ev(lua, "function(ns) return ns.loot.popupState() ~= nil end", ns) is True, label, "R10 master looter, Master loot")
    lua.execute("E2E_LOOT_METHOD = 'group'")
    check(ev(lua, "function(ns) return ns.loot.popupState() == nil end", ns) is True, label, "R10 never in group loot")
    lua, ns = F._ml_rt(label, ml=False)
    F.ml_loot(lua, [F.CAPE])
    check(ev(lua, "function(ns) return ns.loot.popupState() == nil end", ns) is True, label, "R10 not for raiders")


def r11_comms(label):
    # Raider: Testchar, master looter Testwin (raid unit 2).
    lua, ns = F._ml_rt(label, ml=False)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    mine = "function(ns) local p = ns.ml.myPrompt() if not p then return nil end return { id = p.id, kind = p.kind, rank = p.rank, min = p.min == true } end"
    deliver(pre, "MLP:1:abc123:R:%d:30:4:3:Testchar,Testknife,Testspark" % F.CAPE, "RAID", "Testaxe-Testrealm")
    check(ev(lua, mine, ns) is None, label, "R11 a prompt from someone else is ignored")
    deliver(pre, "MLP:2:abc123:R:%d:30:4:3:Testchar" % F.CAPE, "RAID", "Testwin-Testrealm")
    check(ev(lua, mine, ns) is None, label, "R11 unknown message version ignored")
    deliver(pre, "MLP:1:abc123:R:%d:30:4:3:Testchar,Testknife,Testspark" % F.CAPE, "RAID", "Testwin-Testrealm")
    p = L(ev(lua, mine, ns))
    check(p == {"id": "abc123", "kind": "R", "rank": 4, "min": False}, label, "R11 prompt from the master looter", p)
    ev(lua, "function(ns) ns.ml.minimize('abc123', true) end", ns)
    sent(lua)
    ev(lua, "function(ns) ns.ml.answer('abc123', 'roll') end", ns)
    rolls = L(lua.globals().E2E_ROLLS)
    check(rolls == [{"lo": 1, "hi": 100}] and sent(lua) == ["RAID|MLA:1:abc123:R"], label, "R11 Roll = RandomRoll(1, 100)", rolls)
    lua.globals().E2E_ADVANCE(31)
    check(ev(lua, mine, ns) is None, label, "R11 minimized prompt vanishes at its time")
    deliver(pre, "MLP:1:def456:B:%d:30:0:0:*" % F.BINDINGS, "RAID", "Testwin-Testrealm")
    check(L(ev(lua, mine, ns))["kind"] == "B", label, "R11 MS / OS for every raider")
    ev(lua, "function(ns) ns.ml.answer('def456', 'os') end", ns)
    check(L(lua.globals().E2E_ROLLS)[-1] == {"lo": 1, "hi": 99}, label, "R11 OS = RandomRoll(1, 99)")
    deliver(pre, "MLE:1:def456", "RAID", "Testwin-Testrealm")
    check(ev(lua, mine, ns) is None, label, "R11 the master looter's end message closes it")
    # a raider not in the round, or receiving an older client's MLD drop note, gets no prompt and no error
    deliver(pre, "MLP:1:aaa111:R:%d:30:1:3:Testaxe,Testblade,Testwin" % F.CAPE, "RAID", "Testwin-Testrealm")
    check(ev(lua, mine, ns) is None, label, "R11 non-mine prompt does not open a prompt")
    deliver(pre, "MLD:1:%d:C:0:0" % F.SULFURAS, "RAID", "Testwin-Testrealm")
    deliver(pre, "MLD:1:%d:N:0:0" % F.BINDINGS, "RAID", "Testwin-Testrealm")
    check(ev(lua, mine, ns) is None, label, "R11 old MLD drop notes are ignored cleanly")
    # Master looter: listed raiders with the addon answered the presence check; one chat line names the others.
    lua, ns, ks = rt(label)
    for who in ("Testaxe",):
        lua.globals().E2E_DELIVER(ev(lua, "function(ns) return ns.prefix end", ns), "MLY:1", "RAID", who + "-Testrealm")
    chat(lua)
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, ks[F.CAPE])
    lines = chat(lua)
    check(len(lines) == 1 and lines[0].startswith("RAID|") and "[Dragon's Blood Cape]" in lines[0]
          and lines[0].endswith(" rank 1: Testblade and Testwin: type /roll, or pass in raid chat · 30 s"), label, "R11 one raid-chat line for raiders without the addon", lines)
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "Pass ", "Testblade-Testrealm")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testcurse-Testrealm")    # not prompted: nothing
    sys_roll(lua, "Testaxe", 40)
    lua.globals().E2E_ADVANCE(31)
    # BLO-138: Testaxe sent MLY:1 (has addon), so they receive wishlist confirmation before final award.
    cid = ev(lua, "function(ns, k) local cf = ns.ml.state(k).confirm return cf and cf.id end", ns, ks[F.CAPE])
    check(cid is not None, label, "R11 addon winner enters wishlist confirmation")
    lua.globals().E2E_DELIVER(ev(lua, "function(ns) return ns.prefix end", ns), "MLCA:1:%s:Y" % cid, "RAID", "Testaxe-Testrealm")
    lines = chat(lua)
    check(len(lines) == 1 and "goes to Testaxe (rank 1 roll 40)" in lines[0], label, "R11 one result line", lines)
    check("testblade" in L(ev(lua, "function(ns, k) return ns.ml.state(k).passed end", ns, ks[F.CAPE])), label, "R11 raid-chat pass counts")
    # the master looter is listed at rank 4: the same prompt as everyone else
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    lua.globals().E2E_ADVANCE(31)
    lua.globals().E2E_ADVANCE(31)
    p = ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and p.rank end", ns)
    check(p == 4, label, "R11 the master looter gets the prompt at rank 4", p)
    ev(lua, "function(ns) ns.ml.answer(ns.ml.myPrompt().id, 'pass') end", ns)
    check(ev(lua, "function(ns) return ns.ml.openPrompt().answers.testchar end", ns) == "pass", label, "R11 the master looter's own Pass counts")


def r12_roll_time(label):
    lua, ns, ks = rt(label)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 30, label, "R12 default halved 60 -> 30 s")
    ev(lua, "function(ns) ns.db().loot.rollTime = 60 end", ns)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 30, label, "R12 stored 60 -> 30 s")
    check(ev(lua, "function(ns) return ns.db().loot.rollTime end", ns) == 60, label, "R12 stored 60 unchanged")
    ev(lua, "function(ns) ns.db().loot.rollTime = 180 end", ns)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 90, label, "R12 stored 180 -> 90 s")
    check(ev(lua, "function(ns) return ns.db().loot.rollTime end", ns) == 180, label, "R12 stored 180 unchanged")
    ev(lua, "function(ns) ns.db().loot.rollTime = 5 end", ns)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 5, label, "R12 stored 5 stays 5 s (minimum)")
    check(ev(lua, "function(ns) return ns.db().loot.rollTime end", ns) == 5, label, "R12 stored 5 unchanged")
    ev(lua, "function(ns) ns.db().loot.rollTime = 11 end", ns)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 6, label, "R12 stored 11 -> 6 s (round half up)")
    lua.globals().E2E_FIRE("START_LOOT_ROLL", 7, 120000)
    check(ev(lua, "function(ns) return ns.ml.rollTime() end", ns) == 60, label, "R12 from START_LOOT_ROLL (ms), halved")
    check(ev(lua, "function(ns) return ns.db().loot.rollTime end", ns) == 120, label, "R12 kept in saved variables unchanged")
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, ks[F.CAPE])
    check(prompt(lua, ns)["secs"] == 60, label, "R12 prompt uses halved rollTime")


# ---------------------------------------------------------------- R13, R14
def r13_loot_v2(label):
    lua, ns, ks = rt(label)
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, ks[F.STAFF])
    ev(lua, "function(ns, k) ns.ml.council(k, 'Testtotem') end", ns, ks[F.SULFURAS])
    ev(lua, "function(ns, k) ns.ml.bank(k) end", ns, ks[F.BINDINGS])
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    for who, v in (("Testwin", 61), ("Testaxe", 94), ("Testblade", 3)):
        sys_roll(lua, who, v)
    ev(lua, "function(ns, k) ns.ml.override(k, 'Testwin', 'Testaxe left the raid before the item was given.') end", ns, k)
    ok = ev(lua, "function(ns) return ns.loot.markReady() end", ns)
    check(ok is True, label, "R13 markReady", ok)
    s = ev(lua, "function() return GuildaddonDB.outbox['loot:m1'].s end")
    check(s.startswith("!BF:loot:v2:"), label, "R13 v2 string", s[:16])
    _, _, text, env = golden.decode(s)
    check(text == golden.canonical(env) and golden.sig_ok(env, harness.SECRET), label, "R13 canonical and signed")
    by = {e["item"]: e for e in env["p"]["items"]}
    check({x: by[F.STAFF].get(x) for x in ("decision", "rank", "copy", "tied", "roll")} == {"decision": "rank-roll", "rank": 1, "copy": 1, "tied": 1, "roll": None},
          label, "R13 single rank", by[F.STAFF])
    check(by[F.SULFURAS]["decision"] == "council" and by[F.SULFURAS]["method"] == "COUNCIL", label, "R13 council", by[F.SULFURAS])
    check(by[F.BINDINGS]["decision"] == "bank" and by[F.BINDINGS]["method"] == "BANK" and by[F.BINDINGS]["wname"] == "Testtide", label, "R13 bank", by[F.BINDINGS])
    cape = by[F.CAPE]
    check(cape["decision"] == "override" and cape["reason"] == "Testaxe left the raid before the item was given." and cape["wname"] == "Testwin"
          and "rank" not in cape, label, "R13 override with its reason", cape)
    for e in env["p"]["items"]:
        check(set(e) <= {"k", "boss", "enc", "item", "name", "winner", "wname", "method", "note", "at", "ed", "was", "gone",
                         "decision", "reason", "rank", "copy", "tied", "roll"}, label, "R13 only SPEC fields", sorted(e))
    # v2 entry fields against the golden loot.v2 payload: the addon makes the same p from the same rows
    gp = json.load(open(os.path.join(ROOT, "strings", "loot.v2.json"), encoding="utf-8"))["p"]
    lua2, ns2 = harness.new(label, t0=1764547200)
    harness.login(lua2)
    lua2.execute("E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0")
    mine = L(lua2.eval("function(ns, rows) local s = { id = 'g1', group = 2, event = 'cgoldenevent0000000000000', startedAt = 1764540000, rows = {} } "
                       "for i, r in ipairs(rows) do s.rows[i] = r end return ns.loot.payload(s) end")(ns2, lua2.eval(golden.LOOT_V2_ROWS)()))
    check(mine == gp, label, "R13 golden loot.v2 payload is the addon's", json.dumps(mine, sort_keys=True), json.dumps(gp, sort_keys=True))


def r14_relay(label):
    lua, ns = harness.new(label, t0=1764547200)
    harness.login(lua)
    mk = lambda v: signing.hmac_string("loot", v, {"id": ("%x" % v) * 32, "t": 1764547200, "addon": "0.4.0",
                                                    "char": {"guid": harness.GUID, "name": "Testchar", "realm": "Testrealm"},
                                                    "p": {"group": 1, "items": []}}, harness.SECRET)
    strings = [mk(1), mk(2), mk(3)]
    ev(lua, "function(ns, a, b, c) ns.relay.keep('Testbench-Testrealm', { a, b, c }) end", ns, *strings)
    held = L(ev(lua, "function() local t = {} for _, r in ipairs(GuildaddonDB.relay) do t[#t+1] = r.s end return t end"))
    check(held == strings[:2], label, "R14 relay keeps loot v1 and v2 only", [h[:12] for h in held])


# ---------------------------------------------------------------- R15, R16
def r15_review(label):
    lua, ns, ks = rt(label)
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, ks[F.STAFF])
    ev(lua, "function(ns, k) ns.ml.override(k, 'Testaxe', 'Testspark already has one from last week.') end", ns, ks[F.STAFF])
    rv = L(ev(lua, "function(ns) local rv = ns.loot.review() local n, o = {}, {} for _, r in ipairs(rv.needs) do n[#n+1] = r.item end "
                   "for _, r in ipairs(rv.overrides) do o[#o+1] = r.item .. ':' .. r.reason .. ':' .. tostring(r.overFrom) end return { needs = n, overrides = o } end", ns))
    check(sorted(rv["needs"]) == sorted([F.CAPE, F.SULFURAS, F.BINDINGS]), label, "R15 only undecided", rv)
    check(rv["overrides"] == ["%d:Testspark already has one from last week.:Testspark" % F.STAFF], label, "R15 overrides with reasons", rv)


def r16_settings(label):
    lua, ns = harness.new(label, db="{ chars = {}, outbox = {}, settings = { banker = 'Testtide', enchanter = 'Testfrost', rollMS = 5 } }", strict=True)
    harness.login(lua)
    s = ns.db().settings
    check(s.banker == "Testtide" and s.enchanter == "Testfrost" and s.rollMS is None, label, "R16 kept across a login", s.banker, s.enchanter)
    lua.execute("""GetNumGuildMembers = function() return 3 end
      local m = { { "Testtide-Testrealm", "Officer", "SHAMAN", true }, { "Testfrost-Testrealm", "Member", "MAGE", false }, { "Testaxe-Testrealm", "Member", "WARRIOR", true } }
      GetGuildRosterInfo = function(i) local x = m[i] return x[1], x[2], 1, 60, x[3], "Zone", "", "", x[4], 0, x[3] end""")
    gm = [(m["name"], m["online"], m["class"]) for m in L(ev(lua, "function(ns) return ns.guildMembers() end", ns))]
    check(gm == [("Testaxe", True, "WARRIOR"), ("Testtide", True, "SHAMAN"), ("Testfrost", False, "MAGE")], label, "R16 guild members", gm)


# ---------------------------------------------------------------- R17
def r17_skip_order(label):
    rec = "function(ns, k, d, n, r) local ok, err = ns.ml.record(k, { decision = d, name = n, reason = r }) return { ok = ok == true, err = err } end"
    tochar = "function(ns, k, d, r) local ok, err = ns.ml[d](k, r) return { ok = ok == true, err = (not ok) and err or nil } end"
    boe = "function(ns, id) for _, it in ipairs(ns.ml.wishlists().items) do if it.id == id then it.boe = true end end end"
    LOCKED, BAD, OK = {"ok": False, "err": "locked"}, {"ok": False, "err": "reason"}, {"ok": True}
    why = "  Rank 1 raiders are away from keyboard, officer call.  "

    # MS / OS, Bank and Disenchant while rank 1 (Testaxe, Testblade, Testwin) hasn't passed
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, boe, ns, F.CAPE)                     # the cape counts as bind on equip here, so Bank isn't refused for that
    check(ev(lua, "function(ns, k) return ns.ml.state(k).msosLocked end", ns, k) is True, label, "R17 locked")
    check(L(ev(lua, "function(ns, k) local ok, err = ns.ml.check(k, 'ms-roll', 'Teststorm') return { ok = ok == true, err = err } end", ns, k)) == LOCKED,
          label, "R17 ml.check refuses MS while locked")
    for d in ("ms-roll", "os-roll", "bank", "disenchant"):
        name = None if d in ("bank", "disenchant") else "Teststorm"
        check(L(ev(lua, rec, ns, k, d, name, None)) == LOCKED, label, "R17 refused without a reason", d)
        check(L(ev(lua, rec, ns, k, d, name, "")) == LOCKED, label, "R17 refused with an empty reason", d)
        check(L(ev(lua, rec, ns, k, d, name, "ab")) == BAD, label, "R17 refused with a 2-character reason", d)
    for d in ("bank", "disenchant"):
        check(L(ev(lua, tochar, ns, k, d, None)) == LOCKED, label, "R17 ml.%s refused without a reason" % d)
        check(L(ev(lua, tochar, ns, k, d, "ab")) == BAD, label, "R17 ml.%s refused with a 2-character reason" % d)
    check(row(lua, ns, k).get("decision") is None, label, "R17 nothing recorded", row(lua, ns, k))
    check(L(ev(lua, rec, ns, k, "ms-roll", "Teststorm", why)) == OK, label, "R17 MS with a reason")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["method"], r["reason"]) == ("ms-roll", "Teststorm", "MS", why.strip()), label, "R17 reason on the row", r)
    p = L(ev(lua, "function(ns) return ns.loot.payload(ns.loot.current()) end", ns))
    e = [x for x in p["items"] if x["item"] == F.CAPE][0]
    check(e["decision"] == "ms-roll" and e["reason"] == why.strip(), label, "R17 reason in the loot v2 entry", e)
    # Bank (record path) and Disenchant (ml.disenchant) with a reason
    lua, ns, ks = rt(label)
    ev(lua, boe, ns, F.CAPE)
    check(L(ev(lua, rec, ns, ks[F.CAPE], "bank", None, why)) == OK, label, "R17 Bank with a reason")
    r = row(lua, ns, ks[F.CAPE])
    check((r["decision"], r["wname"], r["reason"]) == ("bank", "Testtide", why.strip()), label, "R17 Bank reason kept", r)
    check(L(ev(lua, tochar, ns, ks[F.STAFF], "disenchant", None)) == LOCKED, label, "R17 Disenchant while Testspark (rank 1) hasn't passed")
    check(L(ev(lua, tochar, ns, ks[F.STAFF], "disenchant", "Testspark asked for it to be disenchanted.")) == OK, label, "R17 Disenchant with a reason")
    r = row(lua, ns, ks[F.STAFF])
    check((r["decision"], r["wname"], r["reason"]) == ("disenchant", "Testfrost", "Testspark asked for it to be disenchanted."), label, "R17 Disenchant reason kept", r)
    p = L(ev(lua, "function(ns) return ns.loot.payload(ns.loot.current()) end", ns))
    by = {x["item"]: x for x in p["items"]}
    check(by[F.CAPE].get("reason") == why.strip() and by[F.STAFF].get("reason") == "Testspark asked for it to be disenchanted.", label, "R17 reasons in loot v2", by)

    # rank-roll for a rank 2 raider while rank 1 hasn't passed
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    check(L(ev(lua, rec, ns, k, "rank-roll", "Testcurse", None)) == LOCKED, label, "R17 rank 2 before rank 1 refused")
    check(L(ev(lua, rec, ns, k, "rank-roll", "Testcurse", "ab")) == BAD, label, "R17 rank 2 with a 2-character reason refused")
    check(row(lua, ns, k).get("decision") is None, label, "R17 rank-roll not recorded")
    check(L(ev(lua, rec, ns, k, "rank-roll", "Testcurse", "Rank 1 raiders all said they don't need it.")) == OK, label, "R17 rank 2 with a reason")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["rank"], r["reason"]) == ("rank-roll", "Testcurse", 2, "Rank 1 raiders all said they don't need it."),
          label, "R17 rank-roll override kept with its reason", r)
    # the best rank needs no reason
    lua, ns, ks = rt(label)
    check(L(ev(lua, rec, ns, ks[F.CAPE], "rank-roll", "Testaxe", None)) == OK, label, "R17 rank 1 without a reason")
    check(row(lua, ns, ks[F.CAPE]).get("reason") is None, label, "R17 no reason stored for rank 1")
    # rank 1 passed (no answer): rank 2 is the best remaining rank, no reason needed
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    lua.globals().E2E_ADVANCE(31)
    check(L(ev(lua, rec, ns, k, "rank-roll", "Testfrost", None)) == OK, label, "R17 rank 2 after rank 1 passed")
    check(row(lua, ns, k).get("reason") is None, label, "R17 no reason for rank 2 after rank 1 passed")

    # everyone listed passed: MS without a reason
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    for _ in range(3):
        lua.globals().E2E_ADVANCE(31)
    check(ev(lua, "function(ns, k) return ns.ml.state(k).msosLocked end", ns, k) is False, label, "R17 everyone passed")
    check(L(ev(lua, rec, ns, k, "ms-roll", "Teststorm", None)) == OK, label, "R17 MS without a reason after everyone passed")
    check(row(lua, ns, k).get("reason") is None, label, "R17 no reason stored")

    # an "Override and start" MS / OS round gave the reason: nobody rolled, Disenchant takes that reason
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    early = "Rank 1 raiders left for the night."
    check(ev(lua, "function(ns, k, r) return ns.ml.msosStart(k, r) end", ns, k, early) is True, label, "R17 MS / OS started early")
    lua.globals().E2E_ADVANCE(31)
    check(L(ev(lua, tochar, ns, k, "disenchant", None)) == OK, label, "R17 Disenchant after the early round, its reason counts")
    check(row(lua, ns, k).get("reason") == early, label, "R17 the early reason kept", row(lua, ns, k))


def r18_loot_review_ml(label):
    # A10: ml.line accounts for awards already recorded earlier in the same raid session (before /reload + feed refresh).
    lua, ns, ks = rt(label)
    # Testspark is sole rank 1 on STAFF (1 copy). Award first drop of STAFF to Testspark.
    check(L(ev(lua, "function(ns, k) return { ns.ml.rankStart(k) } end", ns, ks[F.STAFF])) == [True, "single"], label, "A10 award 1st STAFF")
    # A second STAFF drops in the same session: Testspark must now be skipped as "received", not still rank 1.
    line2 = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, F.STAFF))
    r1_names = [x["name"] for rk in line2["ranks"] for x in rk["raiders"]]
    skip_map = {x["name"]: x["why"] for x in line2["skipped"]}
    check("Testspark" not in r1_names and skip_map.get("Testspark") == "received", label, "A10 already won in session excluded", line2)

    # A17: ml.record changing a decided row to bank/disenchant with f.name set records bank/disenchant, NOT override.
    lua2, ns2, ks2 = rt(label)
    k = ks2[F.STAFF]
    ev(lua2, "function(ns, k) ns.ml.rankStart(k) end", ns2, k)
    ok = ev(lua2, "function(ns, k) return ns.ml.record(k, { decision = 'disenchant', name = 'Testfrost', reason = 'Winner passed after receiving' }) end", ns2, k)
    r = row(lua2, ns2, k)
    check(ok is True and r["decision"] == "disenchant" and r["method"] == "DE" and r["wname"] == "Testfrost",
          label, "A17 record->disenchant keeps decision disenchant", (ok, r))
    # A17: ml.skipsOrderItem detects skipping listed raiders for manual Add an item.
    skip = ev(lua2, "function(ns, id) return ns.ml.skipsOrderItem(id, 'ms-roll', 'Teststorm') end", ns2, F.CAPE)
    check(skip == "msos", label, "A17 skipsOrderItem flags manual add skipping listed raiders", skip)


def r19_guild_eligibility(label):
    """Guild-wide wishlist eligibility (owner decision 2026-12-17): present guild members are eligible regardless of
    list.groups; non-guild raiders are skipped with 'not-in-guild'; out-of-range falls back to the guild roster;
    unloaded roster / missing APIs / not-in-guild player / secret values never error or falsely reject."""
    def line_maps(lua, ns, item=F.CAPE):
        line = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, item))
        in_line = {r["name"]: rk["rank"] for rk in line["ranks"] for r in rk["raiders"]}
        skipped = {x["name"]: x["why"] for x in line["skipped"]}
        return in_line, skipped

    # 1. Present guild member not on tonight's site raid group (groups=[2] or groups=[]) IS in line.
    lua, ns, _ = rt(label)
    lua.execute("""
    GetGuildInfo = function(u) return "Example Guild", "Officer", 1 end
    """)
    ev(lua, """function(ns)
      local w = ns.feed.get('wishlists')
      for _, l in ipairs(w.lists) do
        if l.name == 'Testaxe' then l.groups = {} end
        if l.name == 'Teststab' then l.groups = { 2 } end
      end
    end""", ns)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Testaxe") == 1 and in_line.get("Teststab") == 1,
          label, "R19 guild members with empty or other groups are in line", (in_line, skipped))
    check("Testaxe" not in skipped and "Teststab" not in skipped,
          label, "R19 not skipped for groups", skipped)

    # 2. Present raider in another guild is skipped with 'not-in-guild'.
    lua, ns, _ = rt(label)
    in_line, skipped = line_maps(lua, ns)
    check("Teststab" not in in_line and skipped.get("Teststab") == "not-in-guild",
          label, "R19 other guild skipped with not-in-guild", (in_line, skipped))

    # 3. Out-of-range member (GetGuildInfo(unit) == nil) found on loaded guild roster IS in line (short, case-insensitive).
    #    Out-of-range member NOT on loaded guild roster IS skipped with 'not-in-guild'.
    lua, ns, _ = rt(label)
    lua.execute("""
    local roster = {
      { "testaxe-Testrealm", "Member", 3, 60, "Warrior", "", "", "", true, 0, "WARRIOR" },
      { "Testblade", "Member", 3, 60, "Rogue", "", "", "", true, 0, "ROGUE" },
      { "Testwin-OtherRealm", "Officer", 1, 60, "Warrior", "", "", "", false, 0, "WARRIOR" },
    }
    GetNumGuildMembers = function() return #roster end
    GetGuildRosterInfo = function(i) local r = roster[i] if r then return unpack(r) end end
    GetGuildInfo = function(u)
      if u == "player" then return "Example Guild", "Officer", 1 end
      local n = UnitName(u)
      if n == "Testaxe" or n == "Teststab" then return nil end
      return "Example Guild", "Member", 3
    end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Testaxe") == 1, label, "R19 out-of-range on roster is in line", (in_line, skipped))
    check("Teststab" not in in_line and skipped.get("Teststab") == "not-in-guild",
          label, "R19 out-of-range not on loaded roster is skipped", (in_line, skipped))

    # 4. Unloaded guild roster + GetGuildInfo(unit) == nil does NOT reject, and throttles GuildRoster() requests (~10s).
    lua, ns, _ = rt(label)
    lua.globals().E2E_ADVANCE(10)  # drain startup timers (e.g. Guild.lua's login roster request)
    ev(lua, "function(ns) ns.ml.reset() end", ns)
    lua.execute("""
    E2E_ROSTER_ASKS = 0
    C_GuildInfo = { GuildRoster = function() E2E_ROSTER_ASKS = E2E_ROSTER_ASKS + 1 end }
    GetNumGuildMembers = function() return 0 end
    GetGuildRosterInfo = function() return nil end
    GetGuildInfo = function(u)
      if u == "player" then return "Example Guild", "Officer", 1 end
      return nil
    end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Teststab") == 1 and "Teststab" not in skipped,
          label, "R19 unloaded roster does not reject", (in_line, skipped))
    check(lua.globals().E2E_ROSTER_ASKS == 1, label, "R19 requested roster once", lua.globals().E2E_ROSTER_ASKS)
    line_maps(lua, ns)
    check(lua.globals().E2E_ROSTER_ASKS == 1, label, "R19 roster request throttled within 10s", lua.globals().E2E_ROSTER_ASKS)
    lua.globals().E2E_ADVANCE(11)
    line_maps(lua, ns)
    check(lua.globals().E2E_ROSTER_ASKS == 2, label, "R19 roster request allowed after 10s", lua.globals().E2E_ROSTER_ASKS)

    # 5. GetGuildInfo unavailable (nil) and roster unloaded does NOT reject present raiders.
    lua, ns, _ = rt(label)
    lua.execute("""
    GetGuildInfo = nil
    GetNumGuildMembers = function() return 0 end
    GetGuildRosterInfo = function() return nil end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Teststab") == 1 and in_line.get("Testwin") == 1 and "Teststab" not in skipped,
          label, "R19 missing GetGuildInfo does not reject", (in_line, skipped))

    # 6. Player not in a guild at all (IsInGuild() == false) does NOT reject present raiders.
    lua, ns, _ = rt(label)
    lua.execute("""
    E2E_IN_GUILD = false
    GetGuildInfo = function(u)
      if u == "player" then return nil end
      return "Other Guild", "Member", 3
    end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Teststab") == 1 and in_line.get("Testwin") == 1 and in_line.get("Testchar") == 4,
          label, "R19 player not in guild does not reject present raiders", (in_line, skipped))

    # 7. Player themself is always in their own guild when in a guild, even if GetGuildInfo is nil and roster omits them.
    lua, ns, _ = rt(label)
    lua.execute("""
    GetNumGuildMembers = function() return 1 end
    GetGuildRosterInfo = function(i)
      if i == 1 then return "Testwin", "Officer", 1, 60, "Warrior", "", "", "", true, 0, "WARRIOR" end
    end
    GetGuildInfo = function() return nil end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Testchar") == 4 and "Testchar" not in skipped,
          label, "R19 player themself is always in their own guild", (in_line, skipped))

    # 8. Secret values from GetGuildInfo / IsInGuild / GetGuildRosterInfo never error and do not falsely reject.
    lua, ns, _ = rt(label)
    lua.execute("""
    local SECRET = setmetatable({}, {
      __index = function() error("secret value indexed") end,
      __eq = function() error("secret value compared") end,
    })
    issecretvalue = function(v) return rawequal(v, SECRET) end
    canaccessvalue = function(v) return not rawequal(v, SECRET) end
    GetGuildInfo = function(u) return SECRET, SECRET, 1 end
    GetNumGuildMembers = function() return 1 end
    GetGuildRosterInfo = function(i) return SECRET, "Member", 3, 60, "Warrior", "", "", "", true, 0, "WARRIOR" end
    """)
    in_line, skipped = line_maps(lua, ns)
    check(in_line.get("Testwin") == 1 and in_line.get("Teststab") == 1 and "Teststab" not in skipped,
          label, "R19 secret values from GetGuildInfo/roster handled without error", (in_line, skipped))
    lua.execute("IsInGuild = function() return SECRET end")
    in_line2, skipped2 = line_maps(lua, ns)
    check(in_line2.get("Testwin") == 1 and in_line2.get("Teststab") == 1,
          label, "R19 secret value from IsInGuild handled without error", (in_line2, skipped2))


def r20_forever_loot_method(label):
    """R20: WoW Forever C_PartyInfo.GetLootMethod() returns (2, 0, <raidIndex>) for every raid member.
    Raid index resolves before party == 0, non-ML raid members accept MLP prompts from the real ML, party ML
    (party == 0, raid == nil/0) still works, and the ML gets their own MS / OS prompt even when raid unit names are secret."""
    # 1. Non-ML raid member: Testwin is raid1 (real ML), Testchar is raid2; GetLootMethod returns (2, 0, 1).
    lua, ns = F._ml_rt(label, ml=False)
    lua.execute("""
    E2E_RAID[1], E2E_RAID[2] = E2E_RAID[2], E2E_RAID[1] -- raid1 = Testwin (ML), raid2 = Testchar (player, non-ML)
    E2E_RAID[1][5] = true
    E2E_RAID[2][5] = false
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    """)
    ml_info = list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns))
    check(ml_info == ["Testwin", "raid1", False], label, "R20 non-ML raid member resolves raid1 before party==0", ml_info)
    check(ev(lua, "function(ns) return ns.loot.isML() end", ns) is False, label, "R20 non-ML loot.isML is false")
    check(ev(lua, "function(ns) return ns.ml.mlName() end", ns) == "Testwin", label, "R20 non-ML mlName is Testwin")
    ml_flags = L(ev(lua, "function(ns) local t = {} for _, m in ipairs(ns.group.members()) do if m.isML then t[#t+1] = m.name end end return t end", ns))
    check(ml_flags == ["Testwin"], label, "R20 group.members marks only raid1 as ML", ml_flags)
    # Non-ML accepts MLP from real ML (Testwin) and ignores MLP from non-ML (Testaxe).
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    deliver(pre, "MLP:1:bad001:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testaxe-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R20 non-ML ignores MLP from non-ML")
    deliver(pre, "MLP:1:ok0001:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testwin-Testrealm")
    p = L(ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and { id = p.id, kind = p.kind, mine = p.mine } end", ns))
    check(p == {"id": "ok0001", "kind": "B", "mine": True}, label, "R20 non-ML accepts MLP from real ML", p)

    # 2. ML raid member: Testchar is raid2 (own index = 2); GetLootMethod returns (2, 0, 2).
    lua, ns = F._ml_rt(label, ml=True)
    lua.execute("""
    E2E_RAID[1], E2E_RAID[2] = E2E_RAID[2], E2E_RAID[1] -- raid1 = Testwin, raid2 = Testchar (player, ML)
    E2E_RAID[1][5] = false
    E2E_RAID[2][5] = true
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 2 end, GetLootThreshold = function() return 3 end }
    """)
    ml_info = list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns))
    check(ml_info == ["Testchar", "raid2", True], label, "R20 ML raid member resolves own raid index", ml_info)
    check(ev(lua, "function(ns) return ns.loot.isML() end", ns) is True, label, "R20 ML loot.isML is true")
    # Secret UnitIsUnit on Forever: falls back to GUID/name and still identifies ML as isMe = true.
    lua.execute("""
    local SECRET = {}
    issecretvalue = function(v) return rawequal(v, SECRET) end
    canaccessvalue = function(v) return not rawequal(v, SECRET) end
    UnitIsUnit = function() return SECRET end
    """)
    ml_info2 = list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns))
    check(ml_info2 == ["Testchar", "raid2", True], label, "R20 ML resolves isMe with secret UnitIsUnit", ml_info2)

    # 3. 5-man party behaviour preserved: party == 0 with raid == nil or 0 means player is ML; party == 1 means party1.
    lua, ns = F._ml_rt(label, ml=True)
    lua.execute("""
    E2E_RAID = nil
    E2E_PARTY = { { 'Testwin', 'WARRIOR', 'Player-4395-00000012' } }
    C_PartyInfo = { GetLootMethod = function() return 2, 0, nil end, GetLootThreshold = function() return 3 end }
    """)
    check(list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns)) == ["Testchar", "player", True], label, "R20 party ML (2, 0, nil)")
    lua.execute("C_PartyInfo.GetLootMethod = function() return 2, 0, 0 end")
    check(list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns)) == ["Testchar", "player", True], label, "R20 party ML (2, 0, 0)")
    lua.execute("C_PartyInfo.GetLootMethod = function() return 2, 1, nil end")
    check(list(ev(lua, "function(ns) return ns.group.masterLooter() end", ns)) == ["Testwin", "party1", False], label, "R20 party1 ML (2, 1, nil)")

    # 4. ML's own MS / OS prompt appears and accepts ML's roll even if raid roster names are secret on Forever.
    lua, ns, ks = rt(label)
    lua.execute("""
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    local SECRET = setmetatable({}, { __index = function() error("secret") end })
    issecretvalue = function(v) return rawequal(v, SECRET) end
    canaccessvalue = function(v) return not rawequal(v, SECRET) end
    local origUN = UnitName
    UnitName = function(u) if u == "player" then return origUN(u) end return SECRET end
    GetRaidRosterInfo = function(i) if E2E_RAID and E2E_RAID[i] then return SECRET, 0, 1, 60, "Priest", "PRIEST", "Zone", true, false, nil, i == 1 end end
    """)
    k = ks[F.BINDINGS]
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k) is True, label, "R20 msosStart with secret raid names")
    p = L(ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and { kind = p.kind, mine = p.mine } end", ns))
    check(p == {"kind": "B", "mine": True}, label, "R20 ML receives own MS/OS prompt even with secret raid names", p)
    sys_roll(lua, "Testchar", 87)
    lua.globals().E2E_ADVANCE(31)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["roll"]) == ("ms-roll", "Testchar", 87), label, "R20 ML own roll recorded", r)


def r21_forever_surnames(label):
    """WoW Forever two-word surname matching across MLV/MLY, MLP, MLA, /roll, raid-chat pass, and Comms self-check."""
    # 1. Non-ML raider: UnitName("raid1") returns "Testwin", while CHAT_MSG_ADDON sender has a surname "Testwin Surname".
    lua, ns = F._ml_rt(label, ml=False)
    lua.execute("""
    E2E_RAID[1], E2E_RAID[2] = E2E_RAID[2], E2E_RAID[1] -- raid1 = Testwin (ML), raid2 = Testchar (player)
    E2E_RAID[1][5] = true
    E2E_RAID[2][5] = false
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    """)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    sent(lua)
    deliver(pre, "MLV:1", "RAID", "Testwin Surname")
    check(sent(lua) == ["RAID|MLY:1"], label, "R21 MLV from ML with surname replies MLY")
    deliver(pre, "MLP:1:sur001:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testwin Surname")
    p = L(ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and { id = p.id, kind = p.kind, mine = p.mine } end", ns))
    check(p == {"id": "sur001", "kind": "B", "mine": True}, label, "R21 MLP from ML with surname received", p)
    deliver(pre, "MLE:1:sur001", "RAID", "Testwin Surname-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R21 MLE from ML with surname-realm closes prompt")
    # Named rank prompt where player's entry includes a surname:
    deliver(pre, "MLP:1:sur002:R:%d:60:4:3:Testchar Surname,Testknife,Testspark" % F.CAPE, "RAID", "Testwin Surname-Testrealm")
    p = L(ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and { id = p.id, kind = p.kind, rank = p.rank } end", ns))
    check(p == {"id": "sur002", "kind": "R", "rank": 4}, label, "R21 named MLP matches player with surname", p)
    sent(lua)
    ev(lua, "function(ns) ns.ml.answer('sur002', 'pass') end", ns)
    check(sent(lua) == ["RAID|MLA:1:sur002:P"] and ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None,
          label, "R21 MLA sent and prompt closed after Pass")

    # 2. Comms.lua self-check ignores messages from the player's own name with a surname (with or without -Realm).
    lua, ns = F._ml_rt(label, ml=True)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    deliver(pre, "LOC:Orgrimmar:Valley:500:500", "GUILD", "Testchar Surname")
    deliver(pre, "LOC:Orgrimmar:Valley:500:500", "GUILD", "Testchar Surname-Testrealm")
    check(len(L(ev(lua, "function(ns) return ns.roster end", ns))) == 0, label, "R21 Comms ignores own LOC with surname")
    # Also ensure RAID handler doesn't fire on own message with surname.
    lua.execute("E2E_SURNAME_GOT = 0")
    ev(lua, "function(ns) ns.comms.handlers.TESTPING = function() E2E_SURNAME_GOT = E2E_SURNAME_GOT + 1 end end", ns)
    deliver(pre, "TESTPING:1", "RAID", "Testchar Surname")
    deliver(pre, "TESTPING:1", "RAID", "Testchar Surname-Testrealm")
    check(lua.globals().E2E_SURNAME_GOT == 0, label, "R21 Comms ignores own RAID addon msg with surname")
    deliver(pre, "TESTPING:1", "RAID", "Testwin Surname")
    check(lua.globals().E2E_SURNAME_GOT == 1, label, "R21 Comms delivers other player RAID addon msg with surname")

    # 3. ML side: MLY, MLA pass, CHAT_MSG_RAID pass, and /roll (CHAT_MSG_SYSTEM) all work with surnames.
    lua, ns, ks = rt(label)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    deliver(pre, "MLY:1", "RAID", "Testaxe Surname")
    check(ev(lua, "function(ns) return ns.ml.hasAddon('Testaxe') and ns.ml.hasAddon('Testaxe Surname-Testrealm') end", ns) is True,
          label, "R21 MLY with surname marks hasAddon")
    chat(lua)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    lines = chat(lua)
    check(len(lines) == 1 and "Testaxe" not in lines[0] and "Testblade and Testwin" in lines[0],
          label, "R21 raid chat omits raider who sent MLY with surname", lines)
    pid = prompt(lua, ns)["id"]
    deliver(pre, "MLA:1:%s:P" % pid, "RAID", "Testblade Surname")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testwin Surname-Testrealm")
    check(ev(lua, "function(ns) local p = ns.ml.openPrompt() return p and p.answers.testblade == 'pass' and p.answers.testwin == 'pass' end", ns) is True,
          label, "R21 MLA and raid-chat pass with surname recorded")
    sys_roll(lua, "Testaxe Surname", 84)
    # BLO-138: Testaxe Surname sent MLY:1, so they confirm via MLCA (also testing surname matching on MLCA).
    cid = ev(lua, "function(ns, k) local cf = ns.ml.state(k).confirm return cf and cf.id end", ns, k)
    check(cid is not None, label, "R21 /roll with surname enters wishlist confirmation")
    deliver(pre, "MLCA:1:%s:Y" % cid, "RAID", "Testaxe Surname-Testrealm")
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["roll"]) == ("rank-roll", "Testaxe", 84),
          label, "R21 /roll with surname finishes round and records winner", r)


def r22_bind_types(label):
    """Non-binding (bindType 0) and Bind-on-Use (bindType 3) items are bankable with accurate labels; 1 and 4 refused."""
    lua, ns, ks = rt(label, data=False)
    # Stub GetItemInfo bindType (return #14) for test items:
    # 0 = Does not bind (schematic/recipe), 1 = BoP, 2 = BoE, 3 = BoU, 4 = Quest item, nil = unknown
    lua.execute("""
    local BINDS = { [%d] = 0, [%d] = 1, [%d] = 3, [%d] = 4, [16802] = 2 }
    local gi = GetItemInfo
    GetItemInfo = function(id)
      local nid = tonumber(id)
      local r = { gi(id) }
      if not r[1] and BINDS[nid] ~= nil then
        r = { "Test Item " .. nid, "|cff0070dd|Hitem:" .. nid .. "|h[Test Item " .. nid .. "]|h|r", 3, 60, 0, "Recipe", "Engineering", 1, "", 134000, 0, 0, 0, BINDS[nid] }
      else
        r[14] = BINDS[nid]
      end
      return unpack(r, 1, 14)
    end
    """ % (F.BINDINGS, F.CAPE, F.STAFF, F.SULFURAS))
    for item_id, want_boe, want_lbl in (
        (F.BINDINGS, True, "Does not bind"),
        (F.CAPE, False, "Binds when picked up"),
        (16802, True, "Binds when equipped"),
        (F.STAFF, True, "Binds when used"),
        (F.SULFURAS, False, "Quest item"),
        (99999, None, None),
    ):
        got_boe = ev(lua, "function(ns, id) return ns.ml.isBoe(id) end", ns, item_id)
        got_lbl = ev(lua, "function(ns, id) return ns.ml.bindLabel(id) end", ns, item_id)
        check(got_boe is want_boe and got_lbl == want_lbl,
              label, "R22 bindType check item %d" % item_id, (got_boe, got_lbl), (want_boe, want_lbl))
    check(ev(lua, "function(ns, k) return ns.ml.state(k).bindLabel end", ns, ks[F.BINDINGS]) == "Does not bind", label, "R22 state bindLabel 0")
    check(ev(lua, "function(ns, k) return ns.ml.state(k).bindLabel end", ns, ks[F.STAFF]) == "Binds when used", label, "R22 state bindLabel 3")
    check(ev(lua, "function(ns, k) return ns.ml.state(k).bindLabel end", ns, ks[F.SULFURAS]) == "Quest item", label, "R22 state bindLabel 4")
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.BINDINGS]))[0] is True, label, "R22 bindType 0 bankable")
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.STAFF]))[0] is True, label, "R22 bindType 3 bankable")
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.CAPE]))[1] == "boe", label, "R22 bindType 1 refused")
    check(list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, ks[F.SULFURAS]))[1] == "boe", label, "R22 bindType 4 refused")
    # Wishlist feed it.boe overrides stay intact:
    lua2, ns2, ks2 = rt(label, data=True)
    check(ev(lua2, "function(ns) return ns.ml.isBoe(%d), ns.ml.bindLabel(%d) end" % (F.BINDINGS, F.BINDINGS), ns2) == (True, "Binds when equipped"),
          label, "R22 feed boe=true")
    check(ev(lua2, "function(ns) return ns.ml.isBoe(%d), ns.ml.bindLabel(%d) end" % (F.CAPE, F.CAPE), ns2) == (False, "Binds when picked up"),
          label, "R22 feed boe=false")


def r23_dismiss_prompt_on_answer(label):
    """Answering a roll prompt (button, /roll, or raid-chat pass) dismisses the raider prompt immediately without affecting ML tracking."""
    lua, ns = F._ml_rt(label, ml=False)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    # 1. Button answers: pass, ms, os, roll all dismiss immediately and a repeated MLP chunk does not reopen it.
    for pid, kind, what in (("p1", "B", "pass"), ("p2", "B", "ms"), ("p3", "B", "os"), ("p4", "R", "roll")):
        names = "*" if kind == "B" else "Testchar,Testknife"
        deliver(pre, "MLP:1:%s:%s:%d:60:4:2:%s" % (pid, kind, F.CAPE, names), "RAID", "Testwin-Testrealm")
        check(ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns) == pid, label, "R23 prompt open before " + what)
        ev(lua, "function(ns, id, w) ns.ml.answer(id, w) end", ns, pid, what)
        check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R23 prompt dismissed immediately on " + what)
        # Re-delivering a split chunk for the same pid must not reappear.
        deliver(pre, "MLP:1:%s:%s:%d:60:4:2:%s" % (pid, kind, F.CAPE, names), "RAID", "Testwin-Testrealm")
        check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R23 dismissed prompt does not reappear for " + pid)
    # 2. Typing /roll in chat dismisses the raider's prompt immediately (including with surname).
    deliver(pre, "MLP:1:p5:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testwin-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.myPrompt() ~= nil end", ns) is True, label, "R23 prompt open before /roll")
    sys_roll(lua, "Testchar Surname", 64)
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R23 /roll dismisses prompt immediately")
    # 3. Typing "pass" in raid chat dismisses the raider's prompt immediately.
    deliver(pre, "MLP:1:p6:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testwin-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.myPrompt() ~= nil end", ns) is True, label, "R23 prompt open before raid pass")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testchar Surname-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R23 raid-chat pass dismisses prompt immediately")
    # 4. ML's own prompt tracking (prompts[pid]) stays open after ML answers Pass on their own prompt.
    lua, ns, ks = rt(label)
    k = ks[F.BINDINGS]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k)
    pid = ev(lua, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns)
    check(pid is not None, label, "R23 ML has own prompt")
    ev(lua, "function(ns, id) ns.ml.answer(id, 'pass') end", ns, pid)
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None, label, "R23 ML own raider prompt dismissed")
    check(ev(lua, "function(ns) local p = ns.ml.openPrompt() return p and p.open and p.answers.testchar == 'pass' end", ns) is True,
          label, "R23 ML prompts[pid] stays open with live pass recorded")


def r24_loot_to_self_and_all(label):
    """Loot to me & Loot all to me: candidate normalization, no ML award recorded, multi-slot and single-slot-per-click resilience."""
    # 1. Single Loot to me with realm-suffix/surname candidate normalization + CHAT_MSG_LOOT suppression
    lua, ns, ks = rt(label)
    ev(lua, """function()
      -- Normalize ML candidate with realm suffix + surname
      local origCand = GetMasterLootCandidate
      GetMasterLootCandidate = function(slot, i)
        if i == 1 then return "Testchar Surname-Testrealm" end
        return origCand(slot, i)
      end
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
    end""")
    idx = ev(lua, "function(ns) return (ns.loot.selfCandidateIndex(1)) end", ns)
    check(idx == 1, label, "R24 selfCandidateIndex normalizes realm+surname", idx)
    ok = ev(lua, "function(ns) return ns.loot.lootToSelf(1) end", ns)
    check(ok is True, label, "R24 lootToSelf returns true")
    # WoW fires CHAT_MSG_LOOT("You receive loot: ...") right after GiveMasterLoot
    link1 = ev(lua, "function() return GetLootSlotLink(1) end")
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " + link1 + ".")
    r1 = row(lua, ns, ks[F.CAPE])
    check(r1.get("winner") is None and r1.get("wname") is None and r1.get("decision") is None and r1.get("inBags") is True,
          label, "R24 lootToSelf never records ML as winner", r1)
    q = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    check(len(q) == 1 and q[0]["itemId"] == F.CAPE and q[0]["itemName"] == "Dragon's Blood Cape"
          and q[0]["bossName"] == "Ragnaros" and q[0]["state"] == "pending" and q[0]["isBoP"] is True
          and q[0]["id"] is not None and q[0]["lootedAt"] is not None and q[0]["texture"] is not None
          and q[0]["itemLink"] == link1 and isinstance(q[0]["tradeMeta"], (dict, list)),
          label, "R24 bagQueue entry stores all required fields", q)
    # Remaining slots 2, 3, 4 still on corpse
    ps = L(ev(lua, "function(ns) return ns.loot.popupState().items end", ns))
    check(len(ps) == 3 and [x["slot"] for x in ps] == [2, 3, 4], label, "R24 remaining slots still on corpse", ps)

    # 2. Loot all to me: multi-slot clears all remaining items in one click
    n = ev(lua, "function(ns) return ns.loot.lootAllToSelf() end", ns)
    check(n == 3, label, "R24 lootAllToSelf attempts remaining 3 slots", n)
    check(ev(lua, "function(ns) return ns.loot.popupState() end", ns) is None, label, "R24 corpse cleared after multi-slot lootAll")
    q2 = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    check(len(q2) == 4 and {e["itemId"] for e in q2} == {F.CAPE, F.SULFURAS, F.BINDINGS, F.STAFF},
          label, "R24 all 4 items moved to bagQueue", q2)
    for item_id in (F.CAPE, F.SULFURAS, F.BINDINGS, F.STAFF):
        rx = row(lua, ns, ks[item_id])
        check(rx.get("winner") is None and rx.get("decision") is None, label, "R24 no ML award on " + str(item_id), rx)

    # 3. Single-slot-per-hardware-click client resilience: only first slot per click clears; remaining slots stay clickable
    lua2, ns2, ks2 = rt(label)
    ev(lua2, """function()
      E2E_CLICK_CLEARED = false
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        if not E2E_CLICK_CLEARED then
          E2E_CLICK_CLEARED = true
          E2E_FIRE("LOOT_SLOT_CLEARED", slot)
        end
      end
    end""")
    ev(lua2, "function(ns) E2E_CLICK_CLEARED = false ns.loot.lootAllToSelf() end", ns2)
    ps1 = L(ev(lua2, "function(ns) return ns.loot.popupState().items end", ns2))
    q_s1 = L(ev(lua2, "function(ns) return ns.loot.bagQueue('pending') end", ns2))
    check(len(q_s1) == 1 and len(ps1) == 3 and [x["slot"] for x in ps1] == [2, 3, 4],
          label, "R24 single-slot client: click 1 moves slot 1 and leaves 2,3,4 clickable", q_s1, ps1)
    # Second click moves slot 2
    ev(lua2, "function(ns) E2E_CLICK_CLEARED = false ns.loot.lootAllToSelf() end", ns2)
    ps2 = L(ev(lua2, "function(ns) return ns.loot.popupState().items end", ns2))
    q_s2 = L(ev(lua2, "function(ns) return ns.loot.bagQueue('pending') end", ns2))
    check(len(q_s2) == 2 and len(ps2) == 2 and [x["slot"] for x in ps2] == [3, 4],
          label, "R24 single-slot client: click 2 moves slot 2 and leaves 3,4 clickable", q_s2, ps2)
    # Third click moves slot 3
    ev(lua2, "function(ns) E2E_CLICK_CLEARED = false ns.loot.lootAllToSelf() end", ns2)
    # Fourth click: simulate LOOT_CLOSED firing before CHAT_MSG_LOOT on the last slot
    ev(lua2, """function(ns)
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_CLOSED")
        E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. GetLootSlotLink(slot) .. ".")
      end
      ns.loot.lootAllToSelf()
    end""", ns2)
    q_s4 = L(ev(lua2, "function(ns) return ns.loot.bagQueue('pending') end", ns2))
    r4 = row(lua2, ns2, ks2[F.STAFF])
    check(len(q_s4) == 4 and r4.get("winner") is None and r4.get("inBags") is True,
          label, "R24 CHAT_MSG_LOOT after LOOT_CLOSED promotes without ML award", q_s4, r4)


def r25_bag_queue_persistence_and_bop(label):
    """Bag-loot queue persists in SavedVariables across /reload; BoP 2h timer vs non-BoP detection."""
    lua, ns, ks = rt(label)
    ev(lua, """function()
      GiveMasterLoot = function(slot, i)
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
    end""")
    ev(lua, "function(ns) ns.loot.lootAllToSelf() end", ns)
    # Decide one item (Bindings -> Bank) so we persist BOTH pending and decided items across reload
    ev(lua, "function(ns, k) ns.ml.bank(k) end", ns, ks[F.BINDINGS])
    # Serialize SavedVariables into a Lua table literal and boot a fresh runtime (simulating /reload)
    ser = ev(lua, r"""function()
      local function dump(v)
        local t = type(v)
        if t == "string" then return string.format("%q", v)
        elseif t == "number" or t == "boolean" then return tostring(v)
        elseif t == "table" then
          local parts = {}
          local n = #v
          for i = 1, n do parts[#parts + 1] = dump(v[i]) end
          for k, val in pairs(v) do
            if not (type(k) == "number" and k >= 1 and k <= n and math.floor(k) == k) then
              local ks = type(k) == "string" and string.format("[%q]", k) or ("[" .. tostring(k) .. "]")
              parts[#parts + 1] = ks .. "=" .. dump(val)
            end
          end
          return "{" .. table.concat(parts, ",") .. "}"
        end
        return "nil"
      end
      return dump(GuildaddonDB)
    end""")
    t = F.T_LOOT - 3 * F.HOUR
    secs = F.feed(t, t - 60, extra=[F.section("wishlists", "guild", t, F.wishlists())])
    lua2, ns2 = harness.new(label, t0=F.T_LOOT, feed_lua=F.golden.feed_lua(F.signing.feed(secs, t)), db=ser, strict=True)
    F.set_raid(lua2, ml=True)
    harness.enter_raid(lua2, "Molten Core", 409)
    harness.login(lua2)
    counts = L(ev(lua2, "function(ns) return ns.loot.bagCounts() end", ns2))
    check(counts == {"total": 4, "pending": 3, "decided": 1}, label, "R25 bagCounts preserved across reload", counts)
    pending = L(ev(lua2, "function(ns) return ns.loot.bagQueue('pending') end", ns2))
    decided = L(ev(lua2, "function(ns) return ns.loot.bagQueue('decided') end", ns2))
    check(len(pending) == 3 and len(decided) == 1 and decided[0]["destinationKind"] == "bank"
          and decided[0]["recipientName"] == "Testtide",
          label, "R25 pending & decided entries intact after reload", pending, decided)
    # BoP vs non-BoP detection & 2-hour countdown
    cape_entry = [e for e in pending if e["itemId"] == F.CAPE][0]
    bind_entry = decided[0]
    check(cape_entry["isBoP"] is True and bind_entry["isBoP"] is False,
          label, "R25 BoP vs BoE detected cleanly", cape_entry["isBoP"], bind_entry["isBoP"])
    # GetItemInfo bindType == 1 vs bindType == 2 vs bindType == 0
    ev(lua2, """function()
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[99001] = { "Test BoP Helm", 4, 134400, 1 }
      E2E_ITEMS[99002] = { "Test BoE Belt", 4, 134400, 2 }
      E2E_ITEMS[99003] = { "Test Pattern", 4, 134400, 0 }
    end""")
    bop_checks = list(ev(lua2, "function(ns) return ns.loot.detectIsBoP(nil, 99001), ns.loot.detectIsBoP(nil, 99002), ns.loot.detectIsBoP(nil, 99003) end", ns2))
    check(bop_checks == [True, False, False], label, "R25 GetItemInfo bindType BoP vs BoE/pattern", bop_checks)
    # 2h countdown math: starts at 7200, drops after advance, returns 0 when expired, nil for non-BoP
    t1, t_boe = ev(lua2, "function(ns, id1, id2) return ns.loot.bagBoPTimeLeft(ns.loot.bagEntry(id1)), ns.loot.bagBoPTimeLeft(ns.loot.bagEntry(id2)) end",
                   ns2, cape_entry["id"], bind_entry["id"])
    check(t1 == 7200 and t_boe is None, label, "R25 initial BoP 2h left and non-BoP nil", t1, t_boe)
    lua2.globals().E2E_ADVANCE(3660)
    t2 = ev(lua2, "function(ns, id1) return ns.loot.bagBoPTimeLeft(ns.loot.bagEntry(id1)) end", ns2, cape_entry["id"])
    check(t2 == 3540, label, "R25 BoP time ticks down", t2)
    lua2.globals().E2E_ADVANCE(4000)
    t3 = ev(lua2, "function(ns, id1) return ns.loot.bagBoPTimeLeft(ns.loot.bagEntry(id1)) end", ns2, cape_entry["id"])
    check(t3 == 0, label, "R25 BoP time clamps at 0 when expired", t3)


def r26_in_bag_decisions_and_grouping(label):
    """Deciding in-bag items (winner, bank, disenchant) records awards and queues trades; ML winning self skips queue; groups by recipient."""
    lua, ns, ks = rt(label)
    ev(lua, """function()
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
    end""")
    # Loot all 4 items to self and close the corpse
    ev(lua, "function(ns) ns.loot.lootAllToSelf() end", ns)
    lua.globals().E2E_FIRE("LOOT_CLOSED")

    # 1. Wishlist roll on in-bag CAPE -> Testaxe wins -> award recorded & queued in Ready to trade
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, ks[F.CAPE])
    sys_roll(lua, "Testaxe", 91)
    sys_roll(lua, "Testblade", 40)
    sys_roll(lua, "Testwin", 22)
    r_cape = row(lua, ns, ks[F.CAPE])
    check(r_cape["decision"] == "rank-roll" and r_cape["wname"] == "Testaxe" and r_cape["roll"] == 91,
          label, "R26 in-bag wishlist roll records award", r_cape)
    e_cape = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, ks[F.CAPE]))
    check(e_cape["state"] == "decided" and e_cape["recipientName"] == "Testaxe" and e_cape["destinationKind"] == "winner"
          and "Rank 1" in e_cape["decisionLabel"],
          label, "R26 in-bag winner queued for trade", e_cape)

    # 2. Council decision on in-bag SULFURAS -> ALSO Testaxe -> grouped under Testaxe!
    ev(lua, "function(ns, k) ns.ml.council(k, 'Testaxe') end", ns, ks[F.SULFURAS])
    r_sulf = row(lua, ns, ks[F.SULFURAS])
    check(r_sulf["decision"] == "council" and r_sulf["wname"] == "Testaxe", label, "R26 council award recorded", r_sulf)

    # 3. Bank on in-bag BINDINGS -> Testtide (banker) -> queued under Testtide with destinationKind="bank"
    ev(lua, "function(ns, k) ns.ml.bank(k) end", ns, ks[F.BINDINGS])
    e_br = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, ks[F.BINDINGS]))
    check(e_br["state"] == "decided" and e_br["recipientName"] == "Testtide" and e_br["destinationKind"] == "bank",
          label, "R26 bank queued for banker", e_br)

    # 4. Disenchant on a 5th in-bag item -> Testfrost (enchanter)
    # 5. ML winning self on a 6th in-bag item -> skips Ready to trade!
    ev(lua, """function(ns)
      E2E_LOOT = {
        { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 },
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
    end""", ns)
    k_de = F.row_k(lua, ns, 19137)
    k_self = F.row_k(lua, ns, 19138)
    ev(lua, "function(ns, k) ns.ml.disenchant(k) end", ns, k_de)
    # ML wins Band of Sulfuras via MS/OS roll
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_self)
    sys_roll(lua, "Testchar", 98)
    lua.globals().E2E_ADVANCE(31)
    r_self = row(lua, ns, k_self)
    check(r_self["decision"] == "ms-roll" and r_self["wname"] == "Testchar", label, "R26 ML self-win award recorded", r_self)
    check(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_self) is None,
          label, "R26 ML self-win skips Ready to trade queue")
    traded = L(ev(lua, "function(ns) return ns.loot.bagQueue('traded') end", ns))
    check(len(traded) == 1 and traded[0]["itemId"] == 19138 and traded[0]["tradeMeta"]["selfWon"] is True,
          label, "R26 ML self-win marked traded/complete", traded)

    # Grouping check: Testaxe (2 items), Testtide (1 bank item), Testfrost (1 disenchant item)
    groups = L(ev(lua, "function(ns) return ns.loot.readyToTradeGroups() end", ns))
    check(len(groups) == 3, label, "R26 3 recipient groups", groups)
    check(groups[0]["recipientName"] == "Testaxe" and len(groups[0]["items"]) == 2,
          label, "R26 Testaxe grouped with 2 items", groups[0])
    check(groups[1]["recipientName"] == "Testtide" and groups[1]["destinationKinds"].get("bank") is True,
          label, "R26 Testtide grouped with bank tag", groups[1])
    check(groups[2]["recipientName"] == "Testfrost" and groups[2]["destinationKinds"].get("disenchant") is True,
          label, "R26 Testfrost grouped with disenchant tag", groups[2])

    # Manual dismiss / mark-traded fallback
    de_id = groups[2]["items"][0]["id"]
    check(ev(lua, "function(ns, id) return ns.loot.markBagTraded(id, 'manual') end", ns, de_id) is True,
          label, "R26 manual markBagTraded returns true")
    groups_after = L(ev(lua, "function(ns) return ns.loot.readyToTradeGroups() end", ns))
    check(len(groups_after) == 2 and all(g["recipientName"] != "Testfrost" for g in groups_after),
          label, "R26 manual markBagTraded removes item from queue", groups_after)


def r27_auto_trade_slotting_and_completion(label):
    """Range check, InitiateTrade, TRADE_SHOW auto-slotting (duplicates, max 6, manual open, ClearCursor, no AcceptTrade), completion vs cancellation."""
    lua, ns, ks = rt(label)
    ev(lua, """function()
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
    end""")
    # Loot two copies of Dragon's Blood Cape + Sulfuras (all decided for Testaxe)
    ev(lua, """function(ns)
      E2E_LOOT = {
        { item = 17107, name = "Dragon's Blood Cape", quality = 4, icon = 133767 },
        { item = 17107, name = "Dragon's Blood Cape", quality = 4, icon = 133767 },
        { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      local pending = ns.loot.bagQueue("pending")
      ns.ml.record(pending[1].rowKey, { decision = "rank-roll", name = "Testaxe", rank = 1, copy = 1, tied = 1 })
      ns.ml.record(pending[2].rowKey, { decision = "ms-roll", name = "Testaxe", roll = 75, reason = "second copy for testing" })
      ns.ml.council(pending[3].rowKey, "Testaxe")
    end""", ns)

    # 1. Range check & InitiateTrade
    ev(lua, """function()
      E2E_IN_RANGE = {}
      E2E_INITIATED = {}
      CheckInteractDistance = function(unit, idx) return idx == 2 and E2E_IN_RANGE[unit] == true end
      InitiateTrade = function(unit) E2E_INITIATED[#E2E_INITIATED + 1] = unit end
    end""")
    st_far = L(ev(lua, "function(ns) return ns.loot.tradeStatus('Testaxe') end", ns))
    check(st_far["canTrade"] is False and st_far["text"] == "Out of range · move closer to trade",
          label, "R27 out of range disables trade with muted text", st_far)
    check(ev(lua, "function(ns) return ns.loot.initiateTrade('Testaxe') end", ns) == (False, "range"),
          label, "R27 initiateTrade blocked when out of range")
    unit = st_far["unit"]
    check(unit is not None and unit.startswith("raid"), label, "R27 resolves raid unit token", unit)
    ev(lua, "function(u) E2E_IN_RANGE[u] = true end", unit)
    st_near = L(ev(lua, "function(ns) return ns.loot.tradeStatus('Testaxe') end", ns))
    check(st_near["canTrade"] is True and st_near["unit"] == unit, label, "R27 in range enables trade", st_near)
    check(ev(lua, "function(ns) return ns.loot.initiateTrade('Testaxe') end", ns) is True, label, "R27 initiateTrade succeeds in range")
    check(L(lua.globals().E2E_INITIATED) == [unit], label, "R27 InitiateTrade called with unit", L(lua.globals().E2E_INITIATED))

    # 2. TRADE_SHOW auto-slotting with duplicate items in distinct bag slots + manual trade open (with realm suffix)
    ev(lua, """function()
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 17107, hyperlink = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r", stackCount = 1, isLocked = false },
          [2] = { itemID = 17107, hyperlink = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r", stackCount = 1, isLocked = false },
          [3] = { itemID = 17182, hyperlink = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r", stackCount = 1, isLocked = false },
        },
      }
      E2E_TRADE_SLOTS = {}
      E2E_PICKUPS = {}
      E2E_CLICKS = {}
      E2E_CLEARS = 0
      E2E_ACCEPT_CALLED = 0
      E2E_CURSOR = nil
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
        PickupContainerItem = function(b, s)
          E2E_PICKUPS[#E2E_PICKUPS + 1] = { bag = b, slot = s }
          E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s]
        end,
      }
      GetTradePlayerItemLink = function(tSlot) return E2E_TRADE_SLOTS[tSlot] end
      ClickTradeButton = function(tSlot)
        E2E_CLICKS[#E2E_CLICKS + 1] = tSlot
        if E2E_CURSOR then
          E2E_TRADE_SLOTS[tSlot] = E2E_CURSOR.hyperlink
          E2E_CURSOR = nil
        end
      end
      CursorHasItem = function() return E2E_CURSOR ~= nil end
      ClearCursor = function() E2E_CLEARS = E2E_CLEARS + 1 E2E_CURSOR = nil end
      AcceptTrade = function() E2E_ACCEPT_CALLED = E2E_ACCEPT_CALLED + 1 end
      local origUnitName = UnitName
      UnitName = function(u)
        if u == "npc" then return E2E_NPC_NAME end
        return origUnitName(u)
      end
      E2E_NPC_NAME = "Testaxe-OtherRealm"
    end""")
    # Open trade manually (no initiateTrade needed) with realm-suffixed npc name
    lua.globals().E2E_FIRE("TRADE_SHOW")
    pickups = L(lua.globals().E2E_PICKUPS)
    clicks = L(lua.globals().E2E_CLICKS)
    tst = L(ev(lua, "function(ns) return ns.loot.tradeState() end", ns))
    check(len(pickups) == 3 and [(p["bag"], p["slot"]) for p in pickups] == [(0, 1), (0, 2), (0, 3)],
          label, "R27 duplicate copies picked from distinct bag slots", pickups)
    check(clicks == [1, 2, 3], label, "R27 slotted into trade slots 1..3", clicks)
    check(lua.globals().E2E_ACCEPT_CALLED == 0, label, "R27 NEVER calls AcceptTrade")
    check(tst["statusText"] == "Auto-placed 3 items in Trade · click Trade in WoW to finish",
          label, "R27 confirmation text shown", tst["statusText"])
    # While trade is open, another recipient sees busy status
    st_busy = L(ev(lua, "function(ns) return ns.loot.tradeStatus('Testblade') end", ns))
    check(st_busy["canTrade"] is False and st_busy["reason"] == "busy", label, "R27 busy while another trade is open", st_busy)

    # 3. Trade cancellation keeps ALL items in Ready to trade!
    lua.globals().E2E_FIRE("TRADE_REQUEST_CANCEL")
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    dec_after_cancel = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(dec_after_cancel) == 3, label, "R27 trade cancel keeps items in Ready to trade", dec_after_cancel)

    # 4. Trade completion via TRADE_ACCEPT_UPDATE(1,1) + TRADE_CLOSED clears the queue!
    ev(lua, "function() E2E_TRADE_SLOTS = {} E2E_PICKUPS = {} E2E_CLICKS = {} end")
    lua.globals().E2E_FIRE("TRADE_SHOW")
    lua.globals().E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    dec_after_done = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(dec_after_done) == 0, label, "R27 trade completion clears Ready to trade queue", dec_after_done)

    # 5. Completion via UI_INFO_MESSAGE("Trade complete.") + ClearCursor on failed ClickTradeButton + cap at 6 items
    ev(lua, """function(ns)
      E2E_LOOT = {}
      E2E_BAGS = { [0] = {} }
      for i = 1, 7 do
        local id = 19200 + i
        E2E_LOOT[i] = { item = id, name = "Test Cap Item " .. i, quality = 4, icon = 134400 }
        E2E_BAGS[0][i] = { itemID = id, hyperlink = "|cffa335ee|Hitem:" .. id .. "::::::::60:::::|h[Test Cap Item " .. i .. "]|h|r", stackCount = 1, isLocked = false }
      end
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      for _, e in ipairs(ns.loot.bagQueue("pending")) do
        ns.ml.record(e.rowKey, { decision = "ms-roll", name = "Testaxe", roll = 50 })
      end
      E2E_TRADE_SLOTS = {}
      E2E_PICKUPS = {}
      E2E_CLICKS = {}
      E2E_NPC_NAME = "Testaxe"
    end""", ns)
    lua.globals().E2E_FIRE("TRADE_SHOW")
    check(len(L(lua.globals().E2E_CLICKS)) == 6, label, "R27 caps auto-slotting at 6 items per trade", L(lua.globals().E2E_CLICKS))
    lua.globals().E2E_FIRE("UI_INFO_MESSAGE", 0, "Trade complete.")
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    rem_after_6 = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(rem_after_6) == 1, label, "R27 7th item stays queued for second trade", rem_after_6)

    # 6. ClearCursor on stuck/failed slot, then completion via BAG_UPDATE_DELAYED after TRADE_CLOSED
    ev(lua, """function()
      E2E_TRADE_SLOTS = {}
      E2E_CLICKS = {}
      E2E_CLEARS = 0
      local origClick = ClickTradeButton
      ClickTradeButton = function(tSlot)
        -- Simulate failure: cursor keeps item
        E2E_CLICKS[#E2E_CLICKS + 1] = tSlot
      end
      E2E_FIRE("TRADE_SHOW")
      ClickTradeButton = origClick
    end""")
    check(lua.globals().E2E_CLEARS == 1 and len(L(ev(lua, "function(ns) return ns.loot.tradeState().slotted end", ns))) == 0,
          label, "R27 ClearCursor called on failed slot placement", lua.globals().E2E_CLEARS)
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    # Now succeed on 7th item and complete via items leaving bags + BAG_UPDATE_DELAYED
    ev(lua, "function() E2E_TRADE_SLOTS = {} E2E_CLICKS = {} end")
    lua.globals().E2E_FIRE("TRADE_SHOW")
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    # Items leave bags right after TRADE_CLOSED
    ev(lua, "function() E2E_BAGS[0][7] = nil E2E_FIRE('BAG_UPDATE_DELAYED') end")
    check(len(L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))) == 0,
          label, "R27 bag-delta completion via BAG_UPDATE_DELAYED clears final item")


def r28_space_names_and_self_loot_races(label):
    """Space-in-name normalization, self-check non-false-positive, all decision paths, and loot-to-self race/ordering fixes."""
    # 1. Space-named winner across direct award, wishlist rank roll, MS/OS roll, Council, Bank, Disenchant, and override
    lua, ns, ks = rt(label)
    ev(lua, """function(ns)
      E2E_NAME = "Testml"
      E2E_RAID = {
        { "Testml", "PRIEST", E2E_GUID, 2, true },
        { "Testwinner Two", "WARRIOR", "Player-4395-00000021", 0, false },
        { "Testwinner One", "MAGE", "Player-4395-00000022", 0, false },
        { "Testml Two", "ROGUE", "Player-4395-00000023", 0, false },
        { "Testbank Two", "SHAMAN", "Player-4395-00000024", 0, false },
        { "Testench Two", "WARLOCK", "Player-4395-00000025", 0, false },
      }
      local db = ns.db()
      db.settings.banker = "Testbank Two"
      db.settings.enchanter = "Testench Two"
      -- Add wishlists for Testwinner Two and Testwinner One on CAPE (17107)
      local w = ns.feed.get("wishlists")
      w.lists[#w.lists + 1] = { guid = "Player-4395-00000021", name = "Testwinner Two", class = "WARRIOR", priority = true,
        entries = { { 17107, 1, 1, 0 } } }
      w.lists[#w.lists + 1] = { guid = "Player-4395-00000022", name = "Testwinner One", class = "MAGE", priority = true,
        entries = { { 17107, 1, 1, 0 } } }
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = {
        { item = 17107, name = "Dragon's Blood Cape", quality = 4, icon = 133767 },
        { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053 },
        { item = 16799, name = "Arcanist Bindings", quality = 4, icon = 132609 },
        { item = 18842, name = "Staff of Dominance", quality = 4, icon = 133044 },
        { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 },
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
      }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)

    # selfCandidateIndex must NOT match "Testml Two" (another raid member sharing first word) over "Testml-Testrealm"!
    cand_check = ev(lua, """function(ns)
      local orig = GetMasterLootCandidate
      GetMasterLootCandidate = function(slot, i)
        if i == 1 then return "Testml Two-Testrealm" end
        if i == 2 then return "Testwinner Two-Testrealm" end
        if i == 3 then return "Testml-Testrealm" end
        return nil
      end
      local idx = ns.loot.selfCandidateIndex(1)
      GetMasterLootCandidate = orig
      return idx
    end""", ns)
    check(cand_check == 3, label, "R28 selfCandidateIndex preserves full name with spaces and skips other member sharing first word", cand_check)

    # Loot all 6 items to self and close corpse
    ev(lua, "function(ns) ns.loot.lootAllToSelf() E2E_FIRE('LOOT_CLOSED') end", ns)
    pending = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    check(len(pending) == 6, label, "R28 all 6 items held in bagQueue", len(pending))
    by_id = {e["itemId"]: e["rowKey"] for e in pending}

    # Path 1: Wishlist rank roll -> Testwinner Two beats Testwinner One (same first word!)
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, by_id[F.CAPE])
    sys_roll(lua, "Testwinner Two", 93)
    sys_roll(lua, "Testwinner One", 41)
    e_cape = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[F.CAPE]))
    check(e_cape["state"] == "decided" and e_cape["recipientName"] == "Testwinner Two",
          label, "R28 rank roll winner with space queued in Ready to trade", e_cape)

    # Path 2: Council -> Testwinner Two
    ev(lua, "function(ns, k) ns.ml.council(k, 'Testwinner Two') end", ns, by_id[F.SULFURAS])
    e_sulf = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[F.SULFURAS]))
    check(e_sulf["state"] == "decided" and e_sulf["recipientName"] == "Testwinner Two",
          label, "R28 council winner with space queued", e_sulf)

    # Path 3: Bank -> Testbank Two
    ev(lua, "function(ns, k) ns.ml.bank(k) end", ns, by_id[F.BINDINGS])
    e_bank = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[F.BINDINGS]))
    check(e_bank["state"] == "decided" and e_bank["recipientName"] == "Testbank Two" and e_bank["destinationKind"] == "bank",
          label, "R28 bank with space-named banker queued", e_bank)

    # Path 4: Disenchant -> Testench Two
    ev(lua, "function(ns, k) ns.ml.disenchant(k) end", ns, by_id[F.STAFF])
    e_de = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[F.STAFF]))
    check(e_de["state"] == "decided" and e_de["recipientName"] == "Testench Two" and e_de["destinationKind"] == "disenchant",
          label, "R28 disenchant with space-named enchanter queued", e_de)

    # Path 5: MS/OS roll -> Testwinner One wins (distinct group from Testwinner Two!)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, by_id[19137])
    sys_roll(lua, "Testwinner One", 88)
    sys_roll(lua, "Testwinner Two", 21)
    lua.globals().E2E_ADVANCE(31)
    e_msos = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[19137]))
    check(e_msos["state"] == "decided" and e_msos["recipientName"] == "Testwinner One",
          label, "R28 MS/OS roll winner with space queued distinctly", e_msos)

    # Path 6: Direct award to "Testml Two" (shares first word with ML "Testml", AND test with unknown GUID!)
    ev(lua, "function(ns, k) ns.loot.edit(k, { wname = 'Testml Two' }) end", ns, by_id[19138])
    e_share = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, by_id[19138]))
    check(e_share is not None and e_share["state"] == "decided" and e_share["recipientName"] == "Testml Two",
          label, "R28 recipient sharing ML first word never false-positives as self", e_share)

    # Grouping must keep Testwinner Two (2 items) and Testwinner One (1 item) in SEPARATE groups
    groups = L(ev(lua, "function(ns) return ns.loot.readyToTradeGroups() end", ns))
    by_recip = {g["recipientName"]: len(g["items"]) for g in groups}
    check(by_recip == {"Testwinner Two": 2, "Testbank Two": 1, "Testench Two": 1, "Testwinner One": 1, "Testml Two": 1},
          label, "R28 readyToTradeGroups preserves full names with spaces", by_recip)

    # groupUnitFor & TRADE_SHOW auto-slotting preserve spaces and strip -Realm only
    u_two = ev(lua, "function(ns) return ns.loot.groupUnitFor('Testwinner Two') end", ns)
    u_one = ev(lua, "function(ns) return ns.loot.groupUnitFor('Testwinner One') end", ns)
    u_ml2 = ev(lua, "function(ns) return ns.loot.groupUnitFor('Testml Two') end", ns)
    check((u_two, u_one, u_ml2) == ("raid2", "raid3", "raid4"),
          label, "R28 groupUnitFor resolves distinct space-named raid tokens", (u_two, u_one, u_ml2))

    ev(lua, """function()
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 17107, hyperlink = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r", stackCount = 1, isLocked = false },
          [2] = { itemID = 17182, hyperlink = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r", stackCount = 1, isLocked = false },
          [3] = { itemID = 19137, hyperlink = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r", stackCount = 1, isLocked = false },
        },
      }
      E2E_TRADE_SLOTS = {}
      E2E_PICKUPS = {}
      E2E_CLICKS = {}
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
        PickupContainerItem = function(b, s) E2E_PICKUPS[#E2E_PICKUPS + 1] = { bag = b, slot = s } E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s] end,
      }
      GetTradePlayerItemLink = function(s) return E2E_TRADE_SLOTS[s] end
      ClickTradeButton = function(s) E2E_CLICKS[#E2E_CLICKS + 1] = s if E2E_CURSOR then E2E_TRADE_SLOTS[s] = E2E_CURSOR.hyperlink E2E_CURSOR = nil end end
      CursorHasItem = function() return E2E_CURSOR ~= nil end
      ClearCursor = function() E2E_CURSOR = nil end
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Testwinner Two-OtherRealm" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
    end""")
    pickups = L(lua.globals().E2E_PICKUPS)
    check([(p["bag"], p["slot"]) for p in pickups] == [(0, 1), (0, 2)],
          label, "R28 TRADE_SHOW auto-slots ONLY Testwinner Two items, not Testwinner One", pickups)
    lua.globals().E2E_FIRE("TRADE_REQUEST_CANCEL")
    lua.globals().E2E_FIRE("TRADE_CLOSED")

    # Overriding a self-won bag item to Testwinner Two moves it from selfWon/traded to decided!
    ev(lua, """function(ns)
      E2E_LOOT = { { item = 19139, name = "Flameguard Gauntlets", quality = 4, icon = 132960 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      local k = ns.loot.bagQueue("pending")[1].rowKey
      ns.ml.record(k, { decision = "ms-roll", name = "Testml", roll = 99 })
      ns.ml.override(k, "Testwinner Two", "reassigned to raid member")
    end""", ns)
    e_ov = L(ev(lua, "function(ns) local q = ns.loot.bagQueue('decided') for _, e in ipairs(q) do if e.itemId == 19139 then return e end end end", ns))
    check(e_ov is not None and e_ov["state"] == "decided" and e_ov["recipientName"] == "Testwinner Two",
          label, "R28 overriding self-won bag item moves it to Ready to trade", e_ov)

    # 2. Root-cause reproductions: corpse popup race + event-order resilience + secret CHAT_MSG_LOOT + Blizzard GiveMasterLoot
    lua2, ns2, _ = rt(label)
    ev(lua2, """function(ns)
      E2E_NAME = "Testml"
      E2E_RAID = {
        { "Testml", "PRIEST", E2E_GUID, 2, true },
        { "Testwinner Two", "WARRIOR", "Player-4395-00000021", 0, false },
      }
      E2E_BAGS = { [0] = {} }
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
      }
      -- Async GiveMasterLoot (does NOT fire LOOT_SLOT_CLEARED synchronously)
      GiveMasterLoot = function(slot, i) E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i } end
    end""", ns2)

    # 2a. Corpse popup race: ML clicks Loot to me, then chooses Testwinner Two (council + give) BEFORE LOOT_SLOT_CLEARED,
    # then server delivers the item to ML (CHAT_MSG_LOOT "You receive loot: ...") -> must land in Ready to trade!
    ev(lua2, """function(ns)
      E2E_LOOT = { { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053 } }
      E2E_FIRE("LOOT_OPENED")
      local k = ns.loot.slotRow(1)
      ns.loot.lootToSelf(1)
      ns.ml.council(k, "Testwinner Two")
      ns.ml.give(k) -- would previously wipe pendingSelfLoot[1]!
      E2E_FIRE("LOOT_SLOT_CLEARED", 1)
      E2E_FIRE("LOOT_CLOSED")
      E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. GetLootSlotLink(1) .. ".")
    end""", ns2)
    dec_2a = L(ev(lua2, "function(ns) return ns.loot.bagQueue('decided') end", ns2))
    check(len(dec_2a) == 1 and dec_2a[0]["itemId"] == 17182 and dec_2a[0]["recipientName"] == "Testwinner Two",
          label, "R28 corpse-popup lootToSelf + immediate winner choice stays in Ready to trade", dec_2a)

    # 2b. Roll finishes BEFORE LOOT_SLOT_CLEARED arrives -> promoteSelfLoot immediately transitions to decided!
    ev(lua2, """function(ns)
      E2E_LOOT = { { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 } }
      E2E_FIRE("LOOT_OPENED")
      local k = ns.loot.slotRow(1)
      ns.ml.msosStart(k)
      ns.loot.lootToSelf(1)
      E2E_FIRE("CHAT_MSG_SYSTEM", "Testwinner Two rolls 95 (1-100)")
      E2E_ADVANCE(31) -- roll finishes BEFORE LOOT_SLOT_CLEARED!
      E2E_FIRE("LOOT_SLOT_CLEARED", 1)
      E2E_FIRE("LOOT_CLOSED")
    end""", ns2)
    e_2b = L(ev(lua2, "function(ns) for _, e in ipairs(ns.loot.bagQueue('decided')) do if e.itemId == 19137 then return e end end end", ns2))
    check(e_2b is not None and e_2b["state"] == "decided" and e_2b["recipientName"] == "Testwinner Two",
          label, "R28 roll finishing before LOOT_SLOT_CLEARED lands in Ready to trade", e_2b)

    # 2c. LOOT_CLOSED fires BEFORE LOOT_SLOT_CLEARED -> LOOT_SLOT_CLEARED still promotes via recentPendingSelf!
    ev(lua2, """function(ns)
      E2E_LOOT = { { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      E2E_FIRE("LOOT_SLOT_CLEARED", 1)
    end""", ns2)
    e_2c = L(ev(lua2, "function(ns) for _, e in ipairs(ns.loot.bagQueue('pending')) do if e.itemId == 19138 then return e end end end", ns2))
    check(e_2c is not None and e_2c["state"] == "pending",
          label, "R28 LOOT_SLOT_CLEARED after LOOT_CLOSED still promotes to bagQueue", e_2c)

    # 2d. LOOT_CLOSED fires + secret CHAT_MSG_LOOT (no LOOT_SLOT_CLEARED) -> BAG_UPDATE_DELAYED promotes when item lands in bag!
    ev(lua2, """function(ns)
      E2E_LOOT = { { item = 19140, name = "Cauterizing Band", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      -- Secret chat skipped; item lands in bag slot 1
      E2E_BAGS[0][1] = { itemID = 19140, hyperlink = GetLootSlotLink(1), stackCount = 1, isLocked = false }
      E2E_FIRE("BAG_UPDATE_DELAYED")
    end""", ns2)
    e_2d = L(ev(lua2, "function(ns) for _, e in ipairs(ns.loot.bagQueue('pending')) do if e.itemId == 19140 then return e end end end", ns2))
    check(e_2d is not None and e_2d["state"] == "pending",
          label, "R28 BAG_UPDATE_DELAYED promotes pending self-loot even when CHAT_MSG_LOOT is secret", e_2d)

    # 2e. LOOT_ITEM_PUSHED_SELF promotes pending self-loot after LOOT_CLOSED
    ev(lua2, """function(ns)
      LOOT_ITEM_PUSHED_SELF = "You receive item: %s."
      E2E_LOOT = { { item = 19142, name = "Fire Runed Grimoire", quality = 4, icon = 133738 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      E2E_FIRE("CHAT_MSG_LOOT", "You receive item: " .. GetLootSlotLink(1) .. ".")
    end""", ns2)
    e_2e = L(ev(lua2, "function(ns) for _, e in ipairs(ns.loot.bagQueue('pending')) do if e.itemId == 19142 then return e end end end", ns2))
    check(e_2e is not None and e_2e["state"] == "pending",
          label, "R28 LOOT_ITEM_PUSHED_SELF promotes pending self-loot", e_2e)

    # 2f. Blizzard MasterLooterFrame calling GiveMasterLoot(slot, mlIdx) directly on an undecided item (via hooksecurefunc)
    lua3, ns3 = F._ml_rt(label, ml=True)
    ev(lua3, """function(ns)
      E2E_LOOT = { { item = 19143, name = "Flameguard Gauntlets", quality = 4, icon = 132960 } }
      E2E_FIRE("LOOT_OPENED")
      GiveMasterLoot(1, 1) -- Blizzard's MasterLooterFrame assigns undecided slot 1 to ML (candidate 1)
      E2E_FIRE("LOOT_SLOT_CLEARED", 1)
      E2E_FIRE("LOOT_CLOSED")
      E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. GetLootSlotLink(1) .. ".")
    end""", ns3)
    e_2f = L(ev(lua3, "function(ns) return ns.loot.bagQueue('pending') end", ns3))
    r_2f = row(lua3, ns3, F.row_k(lua3, ns3, 19143))
    check(len(e_2f) == 1 and e_2f[0]["itemId"] == 19143 and r_2f.get("winner") is None and r_2f.get("inBags") is True,
          label, "R28 Blizzard GiveMasterLoot to self tracks undecided item in bagQueue without ML award", e_2f, r_2f)


def r29_in_bag_msos_award_and_recipes(label):
    """In-bag MS/OS auto-resolve (surname mismatch, offline member, 2-person party/raid), ml.awardRoll early award,
    prompt cleanup on decision, and non-catalog recipe/pattern items (in bags and on corpse)."""
    # 1a. 2-person raid with UnitName("player") vs GetRaidRosterInfo surname mismatch:
    # must NOT append a phantom 3rd entry to p.names; both rolling resolves immediately without waiting for timer!
    lua, ns, _ = rt(label)
    ev(lua, """function(ns)
      E2E_NAME = "Testml"
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
      }
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 } -- BoP
      E2E_ITEMS[13495] = { "Recipe: Greater Nature Protection Potion", 4, 134939, 0 } -- Does not bind, not in wishlists
      E2E_ITEMS[21371] = { "Pattern: Core Felcloth Bag", 4, 134939, 0 } -- Does not bind, not in wishlists
      local db = ns.db()
      db.settings.banker = "Testbank Two"
      db.settings.enchanter = "Testml One"
      -- Simulate 150s (2:30) group-loot roll timer
      E2E_FIRE("START_LOOT_ROLL", 1, 150000)
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = {
        { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      -- Corpse closed: GetMasterLootCandidate returns nil
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    k_boots = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_boots) is True,
          label, "R29 1a msosStart succeeds on in-bag BoP item")
    pnames = L(ev(lua, "function(ns) return ns.ml.openPrompt().names end", ns))
    check(len(pnames) == 2 and set(pnames) == {"Testml One", "Testbank Two"},
          label, "R29 1a no phantom duplicate player entry on surname mismatch", pnames)
    sys_roll(lua, "Testbank Two", 67)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() ~= nil end", ns) is True,
          label, "R29 1a still open after 1 of 2 rolls")
    sys_roll(lua, "Testml One", 10)
    # Must resolve IMMEDIATELY (0 seconds advanced!) and move to Ready to trade for Testbank Two
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R29 1a resolves immediately when both raiders roll")
    r_b = row(lua, ns, k_boots)
    e_b = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_boots))
    check((r_b["decision"], r_b["wname"], r_b["roll"]) == ("ms-roll", "Testbank Two", 67),
          label, "R29 1a records ms-roll winner Testbank Two 67", r_b)
    check(e_b is not None and e_b["state"] == "decided" and e_b["recipientName"] == "Testbank Two",
          label, "R29 1a moves Chasm Walkers to Ready to trade", e_b)

    # 1b. 2 online raiders + 1 offline 3rd member: offline member is excluded from MS/OS prompt so roll resolves immediately!
    ev(lua, """function(ns)
      E2E_NAME = "Testml One"
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
        { "Testoff Three", "MAGE", "Player-4395-00000032", 0, false },
      }
      GetRaidRosterInfo = function(i)
        local m = E2E_RAID[i]
        if not m then return nil end
        local online = (i ~= 3)
        return m[1], m[4] or 0, 1, 60, m[2], m[2], online and "Molten Core" or "Offline", online, false, nil, m[5] and true or false
      end
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    k_off = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_off)
    pnames_off = L(ev(lua, "function(ns) return ns.ml.openPrompt().names end", ns))
    check(pnames_off == ["Testml One", "Testbank Two"], label, "R29 1b offline member excluded from MS/OS prompt", pnames_off)
    sys_roll(lua, "Testbank Two", 67)
    sys_roll(lua, "Testml One", 10)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R29 1b resolves immediately when online raiders roll")
    e_off = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_off))
    check(e_off is not None and e_off["state"] == "decided" and e_off["recipientName"] == "Testbank Two",
          label, "R29 1b queued in Ready to trade", e_off)

    # 1c. 3 online raiders, 2 roll, 3rd AFK -> ml.awardRoll awards Testbank Two immediately & closes prompt!
    # Also test 1d (ML awarding self skips Ready to trade) and 2a (recipe unblocked once first prompt closes).
    ev(lua, """function(ns)
      GetRaidRosterInfo = function(i)
        local m = E2E_RAID[i]
        if not m then return nil end
        return m[1], m[4] or 0, 1, 60, m[2], m[2], "Molten Core", true, false, nil, m[5] and true or false
      end
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = {
        { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 },
        { item = 13495, name = "Recipe: Greater Nature Protection Potion", quality = 4, icon = 134939 },
        { item = 21371, name = "Pattern: Core Felcloth Bag", quality = 4, icon = 134939 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    pend = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    by_item = {e["itemId"]: e for e in pend}
    k_b3, k_rec, k_pat = by_item[10839]["rowKey"], by_item[13495]["rowKey"], by_item[21371]["rowKey"]
    check(by_item[10839]["isBoP"] is True and by_item[13495]["isBoP"] is False and by_item[21371]["isBoP"] is False,
          label, "R29 BoP vs non-BoP recipe/pattern detection", by_item)
    check(ev(lua, "function(ns, id) return ns.loot.bagBoPTimeLeft(ns.loot.bagEntry(id)) end", ns, by_item[13495]["id"]) is None,
          label, "R29 recipe has no 2h BoP timer")
    # Start MS/OS on Chasm Walkers -> 2 roll, 3rd AFK -> prompt open -> recipe msosStart returns busy
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_b3)
    sys_roll(lua, "Testbank Two", 67)
    sys_roll(lua, "Testml One", 10)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() ~= nil end", ns) is True, label, "R29 1c open while 3rd online raider waiting")
    check(list(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_rec)) == [None, "busy"],
          label, "R29 2a recipe msosStart reports busy while another prompt is open")
    # Early award Chasm Walkers to Testbank Two -> prompt closes immediately & item moves to Ready to trade
    sent(lua)
    check(ev(lua, "function(ns, k) return ns.ml.awardRoll(k, 'Testbank Two') end", ns, k_b3) is True,
          label, "R29 1c awardRoll succeeds on rolled row")
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R29 1c awardRoll closes open prompt")
    check(any("MLE:1:" in m for m in sent(lua)), label, "R29 1c awardRoll broadcasts MLE")
    e_b3 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_b3))
    check(e_b3 is not None and e_b3["state"] == "decided" and e_b3["recipientName"] == "Testbank Two",
          label, "R29 1c awardRoll queues item in Ready to trade", e_b3)

    # Now recipe MS/OS roll starts cleanly (no longer blocked!), both roll, awardRoll to Testbank Two queues in Ready to trade!
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_rec) is True,
          label, "R29 2a recipe msosStart succeeds once prior prompt closed")
    sys_roll(lua, "Testbank Two", 82)
    sys_roll(lua, "Testml One", 25)
    check(ev(lua, "function(ns, k) return ns.ml.awardRoll(k, 'Testbank Two') end", ns, k_rec) is True,
          label, "R29 2a recipe awardRoll succeeds")
    e_rec = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_rec))
    check(e_rec is not None and e_rec["state"] == "decided" and e_rec["recipientName"] == "Testbank Two" and e_rec["isBoP"] is False,
          label, "R29 2a recipe queued in Ready to trade without BoP timer", e_rec)

    # 2b. Non-catalog pattern (bindType 0) in bags with corpse closed -> Bank succeeds and queues for Testbank Two!
    # Also verify deciding via Disenchant/Bank closes any open prompt on that item.
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_pat)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() ~= nil end", ns) is True, label, "R29 2b pattern prompt open")
    res_bank = list(ev(lua, "function(ns, k) return ns.ml.bank(k) end", ns, k_pat))
    check(res_bank[0] is True, label, "R29 2b bank succeeds on in-bag non-BoP pattern with corpse closed", res_bank)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R29 2b bank closes open prompt on item")
    e_pat = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_pat))
    check(e_pat is not None and e_pat["state"] == "decided" and e_pat["recipientName"] == "Testbank Two"
          and e_pat["destinationKind"] == "bank",
          label, "R29 2b banked pattern queued in Ready to trade", e_pat)

    # 1d. ML winning self via awardRoll skips Ready to trade
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
    end""", ns)
    k_self = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_self)
    sys_roll(lua, "Testml One", 99)
    check(ev(lua, "function(ns, k) return ns.ml.awardRoll(k, 'Testml One') end", ns, k_self) is True,
          label, "R29 1d awardRoll to ML self succeeds")
    check(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_self) is None,
          label, "R29 1d ML self-award never queues Ready to trade")

    # 1e. 2-person PARTY (not raid) + 2c recipe on open corpse
    lua2, ns2, _ = rt(label)
    ev(lua2, """function(ns)
      E2E_NAME = "Testml One"
      E2E_RAID = nil
      E2E_PARTY = { { "Testbank Two", "WARRIOR", "Player-4395-00000031" } }
      E2E_ML_PARTY, E2E_ML_RAID = 0, nil
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 }
      E2E_ITEMS[21371] = { "Pattern: Core Felcloth Bag", 4, 134939, 0 }
      E2E_IN_RANGE = { party1 = true }
      CheckInteractDistance = function(u, idx) return idx == 2 and E2E_IN_RANGE[u] == true end
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = {
        { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 },
        { item = 21371, name = "Pattern: Core Felcloth Bag", quality = 4, icon = 134939 },
      }
      E2E_FIRE("LOOT_OPENED")
    end""", ns2)
    # 2c. Recipe on open corpse starts MS/OS cleanly and resolves when both party members roll
    k_corpse_pat = ev(lua2, "function(ns) return ns.loot.slotRow(2) end", ns2)
    check(ev(lua2, "function(ns, k) return ns.ml.msosStart(k) end", ns2, k_corpse_pat) is True,
          label, "R29 2c recipe msosStart succeeds on open corpse in 2-person party")
    sys_roll(lua2, "Testbank Two", 75)
    sys_roll(lua2, "Testml One", 12)
    r_cp = row(lua2, ns2, k_corpse_pat)
    check((r_cp["decision"], r_cp["wname"], r_cp["roll"]) == ("ms-roll", "Testbank Two", 75),
          label, "R29 2c corpse recipe resolves cleanly in 2-person party", r_cp)
    # 1e. Loot Chasm Walkers to self, close corpse, MS/OS roll resolves and tradeStatus finds party1
    ev(lua2, "function(ns) ns.loot.lootToSelf(1) E2E_FIRE('LOOT_CLOSED') end", ns2)
    k_pboots = ev(lua2, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns2)
    ev(lua2, "function(ns, k) ns.ml.msosStart(k) end", ns2, k_pboots)
    sys_roll(lua2, "Testbank Two", 67)
    sys_roll(lua2, "Testml One", 10)
    e_pb = L(ev(lua2, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns2, k_pboots))
    ts_pb = L(ev(lua2, "function(ns) return ns.loot.tradeStatus('Testbank Two') end", ns2))
    check(e_pb is not None and e_pb["state"] == "decided" and e_pb["recipientName"] == "Testbank Two"
          and ts_pb["canTrade"] is True and ts_pb["unit"] == "party1",
          label, "R29 1e 2-person party in-bag MS/OS moves to Ready to trade with party1 tradeable", e_pb, ts_pb)


def r30_in_bag_timer_expiry(label):
    """Timer-expiry handling for in-bag items: non-ML winner -> Ready to trade, secret raid names root cause,
    no rolls / all pass -> stays in Decide, ML top roller -> completes without trade, wishlist rank roll expiry,
    in-bag recipe expiry, loot.edit stale-GUID cleanup, and overdue expirePrompts outside openPrompt."""
    lua, ns, _ = rt(label)
    ev(lua, """function(ns)
      E2E_NAME = "Testml One"
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
        { "Testafk Three", "MAGE", "Player-4395-00000032", 0, false },
      }
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 } -- BoP
      E2E_ITEMS[13495] = { "Recipe: Flask of Titans", 4, 134939, 0 } -- non-BoP recipe
      local db = ns.db()
      db.settings.banker = "Testbank Two"
      db.settings.enchanter = "Testml One"
      E2E_FIRE("START_LOOT_ROLL", 1, 180000) -- 3-minute roll timer
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)

    # 1. In-bag BoP item, MS/OS roll with 2 rollers (non-ML MS 67 vs ML MS 10, 3rd member AFK) -> timer expires -> Ready to trade
    k1 = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k1) is True, label, "R30 1 msosStart")
    sys_roll(lua, "Testbank Two", 67)
    sys_roll(lua, "Testml One", 10)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() ~= nil end", ns) is True,
          label, "R30 1 still open before 90s timer expiry")
    lua.globals().E2E_ADVANCE(91)
    r1 = row(lua, ns, k1)
    e1 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k1))
    counts1 = L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    check((r1["decision"], r1["wname"], r1["roll"]) == ("ms-roll", "Testbank Two", 67),
          label, "R30 1 timer expiry records non-ML top roller", r1)
    check(e1 is not None and e1["state"] == "decided" and e1["recipientName"] == "Testbank Two"
          and counts1 == {"total": 1, "pending": 0, "decided": 1},
          label, "R30 1 timer expiry moves item to Ready to trade · 1", e1, counts1)
    ev(lua, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns, e1["id"])

    # 2. Root-cause: secret raid member names on WoW Forever (GetNumGroupMembers=2, raid2 name is secret)
    # Non-ML rolls MS 67, ML rolls MS 10 -> non-ML roll MUST be recorded (not dropped), MUST NOT early-resolve on ML alone,
    # and on timer expiry awards non-ML to Ready to trade · 1 (never self-awarded/vanishing)!
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
      E2E_ORIG_UN_R30 = UnitName
      E2E_ORIG_GRI_R30 = GetRaidRosterInfo
      local SECRET = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return rawequal(v, SECRET) end
      canaccessvalue = function(v) return not rawequal(v, SECRET) end
      UnitName = function(u) if u == "player" or u == "raid1" then return E2E_ORIG_UN_R30(u) end return SECRET end
      GetRaidRosterInfo = function(i)
        if i == 1 then return E2E_ORIG_GRI_R30(1) end
        if i == 2 then return SECRET, 0, 1, 60, "Warrior", "WARRIOR", "Zone", true, false, nil, false end
      end
    end""", ns)
    k2 = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k2) is True, label, "R30 2 secret-roster msosStart")
    sys_roll(lua, "Testml One", 10)
    # Must NOT auto-finish early on ML's roll alone while incompleteRoster is true!
    check(ev(lua, "function(ns) return ns.ml.openPrompt() ~= nil end", ns) is True,
          label, "R30 2 incomplete secret roster does not prematurely self-award on ML roll alone")
    sys_roll(lua, "Testbank Two", 67)
    lua.globals().E2E_ADVANCE(91)
    r2 = row(lua, ns, k2)
    e2 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k2))
    check((r2["decision"], r2["wname"], r2["roll"]) == ("ms-roll", "Testbank Two", 67),
          label, "R30 2 secret-roster non-ML MS 67 recorded and awarded on timer expiry", r2)
    check(e2 is not None and e2["state"] == "decided" and e2["recipientName"] == "Testbank Two",
          label, "R30 2 secret-roster winner moves to Ready to trade · 1", e2)
    ev(lua, """function(ns, id)
      UnitName = E2E_ORIG_UN_R30
      GetRaidRosterInfo = E2E_ORIG_GRI_R30
      issecretvalue = nil
      canaccessvalue = nil
      ns.loot.markBagTraded(id, "test")
    end""", ns, e2["id"])

    # 3. Timer expiry with NO rolls (and with everyone passing) -> item stays in Decide · 1 (never vanishes)
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
        { "Testafk Three", "MAGE", "Player-4395-00000032", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    k3 = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k3)
    lua.globals().E2E_ADVANCE(91)
    r3 = row(lua, ns, k3)
    e3 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k3))
    counts3 = L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    check(r3.get("decision") is None and r3.get("winner") is None
          and e3 is not None and e3["state"] == "pending" and counts3 == {"total": 1, "pending": 1, "decided": 0},
          label, "R30 3 no-rolls timer expiry keeps item in Decide · 1", r3, e3, counts3)
    # Everyone passing also keeps item in Decide · 1
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k3)
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testml One")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testbank Two")
    lua.globals().E2E_FIRE("CHAT_MSG_RAID", "pass", "Testafk Three")
    counts3b = L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    check(counts3b == {"total": 1, "pending": 1, "decided": 0},
          label, "R30 3b all-pass keeps item in Decide · 1", counts3b)

    # 4. Timer expiry where ML is the top roller -> completes without a trade (Decide · 0, Ready to trade · 0)
    # Also test when UnitName("player") omits surname and UnitGUID is secret!
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k3)
    sys_roll(lua, "Testml One", 88)
    sys_roll(lua, "Testbank Two", 22)
    ev(lua, """function()
      E2E_ORIG_UN_R30B = UnitName
      E2E_ORIG_UG_R30B = UnitGUID
      E2E_ORIG_UIU_R30B = UnitIsUnit
      UnitName = function(u) if u == "player" then return "Testml" end return E2E_ORIG_UN_R30B(u) end
      UnitGUID = function() return nil end
      UnitIsUnit = function(a, b) return (a == "raid1" and b == "player") or (a == "player" and b == "raid1") or a == b end
    end""")
    lua.globals().E2E_ADVANCE(91)
    ev(lua, "function() UnitName = E2E_ORIG_UN_R30B UnitGUID = E2E_ORIG_UG_R30B UnitIsUnit = E2E_ORIG_UIU_R30B end")
    r4 = row(lua, ns, k3)
    counts4 = L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    traded4 = L(ev(lua, "function(ns) return ns.loot.bagQueue('traded') end", ns))
    check((r4["decision"], r4["wname"], r4["roll"]) == ("ms-roll", "Testml One", 88),
          label, "R30 4 ML top roller recorded", r4)
    check(counts4 == {"total": 0, "pending": 0, "decided": 0}
          and any(e["rowKey"] == k3 and e["tradeMeta"].get("selfWon") is True for e in traded4),
          label, "R30 4 ML self-win completes without trade even with surname mismatch + nil GUID", counts4, traded4)

    # 5. loot.edit reassigning a self-won row to a non-ML winner whose GUID is nil/secret clears stale r.winner
    ev(lua, """function()
      E2E_ORIG_UG_R30C = UnitGUID
      UnitGUID = function(u) if u == "player" then return E2E_GUID end return nil end
    end""")
    ev(lua, "function(ns, k) ns.loot.edit(k, { wname = 'Testbank Two' }) end", ns, k3)
    ev(lua, "function() UnitGUID = E2E_ORIG_UG_R30C end")
    r5 = row(lua, ns, k3)
    e5 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k3))
    check(r5.get("winner") != ev(lua, "function() return E2E_GUID end")
          and e5 is not None and e5["state"] == "decided" and e5["recipientName"] == "Testbank Two",
          label, "R30 5 loot.edit clears stale ML GUID and moves item to Ready to trade", r5, e5)
    ev(lua, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns, e5["id"])

    # 6. In-bag recipe (bindType 0) timer expiry -> Ready to trade · 1, and no-rolls keeps in Decide with Bank allowed
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 13495, name = "Recipe: Flask of Titans", quality = 4, icon = 134939 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    k_rec = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_rec)
    lua.globals().E2E_ADVANCE(91)
    check(L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns)) == {"total": 1, "pending": 1, "decided": 0},
          label, "R30 6a recipe no-rolls stays in Decide · 1")
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_rec)
    sys_roll(lua, "Testbank Two", 73)
    sys_roll(lua, "Testml One", 19)
    lua.globals().E2E_ADVANCE(91)
    e_rec = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k_rec))
    check(e_rec is not None and e_rec["state"] == "decided" and e_rec["recipientName"] == "Testbank Two"
          and e_rec["isBoP"] is False,
          label, "R30 6b in-bag recipe timer expiry moves to Ready to trade · 1", e_rec)
    ev(lua, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns, e_rec["id"])

    # 7. Overdue prompt expiry via ml.expirePrompts() (delayed C_Timer.After) resolves cleanly; openPrompt stays read-only
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    k7 = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    ev(lua, """function(ns, k)
      local origAfter = C_Timer.After
      C_Timer.After = function() end
      ns.ml.msosStart(k)
      C_Timer.After = origAfter
    end""", ns, k7)
    sys_roll(lua, "Testbank Two", 67)
    sys_roll(lua, "Testml One", 10)
    # Advance clock past endsAt + 1 without firing timers/tickers to verify openPrompt is read-only before expirePrompts runs
    ev(lua, "function() E2E_ADV = E2E_ADV + 93 end")
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None
          and row(lua, ns, k7).get("decision") is None,
          label, "R30 7 openPrompt is read-only for overdue prompt")
    ev(lua, "function(ns) ns.ml.expirePrompts() end", ns)
    e7 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k7))
    check(e7 is not None and e7["state"] == "decided" and e7["recipientName"] == "Testbank Two",
          label, "R30 7 expirePrompts awards non-ML top roller to Ready to trade · 1", e7)
    ev(lua, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns, e7["id"])

    # 8. In-bag wishlist rank roll timer expiry: non-ML top roller moves to Ready to trade; nobody rolling stays in Decide
    ev(lua, """function(ns)
      E2E_ITEMS[19145] = { "Test Wishlist Boots", 4, 132541, 1 }
      local w = ns.feed.get("wishlists")
      w.lists[#w.lists + 1] = { guid = "Player-4395-00000031", name = "Testbank Two", class = "WARRIOR", priority = true,
        entries = { { 19145, 1, 1, 0 } } }
      w.lists[#w.lists + 1] = { guid = "Player-4395-00000032", name = "Testafk Three", class = "MAGE", priority = true,
        entries = { { 19145, 1, 1, 0 } } }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = {
        { item = 19145, name = "Test Wishlist Boots", quality = 4, icon = 132541 },
        { item = 19145, name = "Test Wishlist Boots", quality = 4, icon = 132541 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns)
    pend8 = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    k8a, k8b = pend8[0]["rowKey"], pend8[1]["rowKey"]
    # 8a: only Testbank Two rolls, Testafk Three times out -> timer expires -> Ready to trade for Testbank Two
    check(list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k8a)) == [True, "prompt"],
          label, "R30 8a wishlist rankStart prompts tied raiders")
    sys_roll(lua, "Testbank Two", 55)
    lua.globals().E2E_ADVANCE(91)
    e8a = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k8a))
    check(e8a is not None and e8a["state"] == "decided" and e8a["recipientName"] == "Testbank Two",
          label, "R30 8a wishlist rank timer expiry moves item to Ready to trade · 1", e8a)
    ev(lua, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns, e8a["id"])
    # 8b: second copy (only Testafk Three left on wishlist, add a second rank-1 candidate so it prompts, nobody rolls)
    ev(lua, """function(ns)
      local w = ns.feed.get("wishlists")
      w.lists[#w.lists + 1] = { guid = E2E_GUID, name = "Testml One", class = "WARLOCK", priority = true,
        entries = { { 19145, 1, 1, 0 } } }
    end""", ns)
    check(list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k8b)) == [True, "prompt"],
          label, "R30 8b wishlist rankStart prompts second copy")
    lua.globals().E2E_ADVANCE(91)
    counts8b = L(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    check(counts8b == {"total": 1, "pending": 1, "decided": 0}
          and ev(lua, "function(ns, k) return ns.ml.state(k).allPassed end", ns, k8b) is True,
          label, "R30 8b wishlist rank timer expiry with no rolls stays in Decide · 1", counts8b)


def r31_msos_surname_trade_and_reconcile(label):
    """Surname ML roll completion, shared-first-name prompt isolation, TRADE_SHOW surname/UnitIsUnit/deferred auto-slotting,
    manual drag-to-trade without duplicate double-counting, and dynamic bag reconciliation."""
    lua, ns, _ = rt(label)
    ev(lua, """function(ns)
      E2E_NAME = "Testalpha"
      E2E_RAID = {
        { "Testalpha Surname", "PRIEST", E2E_GUID, 2, true },
        { "Testbeta Surname", "WARLOCK", "Player-4395-00000021", 0, false },
      }
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = {
        { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 },
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
    end""", ns)
    pending = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    by_id = {e["itemId"]: e["rowKey"] for e in pending}

    # 1. ML wins MS/OS roll from in-bag dialog: no phantom given-name entry, finishes immediately on last roll
    k1 = by_id[19137]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k1)
    pnames = L(ev(lua, "function(ns) return ns.ml.openPrompt().names end", ns))
    check(pnames == ["Testalpha Surname", "Testbeta Surname"],
          label, "R31 MS/OS prompt does not append duplicate given-name entry for surname ML", pnames)
    sys_roll(lua, "Testalpha Surname", 63)
    sys_roll(lua, "Testbeta Surname", 1)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R31 MS/OS prompt closes immediately once all raiders roll (no waiting for timer)")
    r1 = row(lua, ns, k1)
    check((r1.get("decision"), r1.get("wname"), r1.get("roll")) == ("ms-roll", "Testalpha Surname", 63),
          label, "R31 MS/OS immediately awards to ML winner", r1)

    # 2. Other raider wins MS/OS roll: finishes immediately and transitions bag entry to Ready to trade
    k2 = by_id[19138]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k2)
    sys_roll(lua, "Testalpha Surname", 22)
    sys_roll(lua, "Testbeta Surname", 88)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R31 MS/OS closes immediately when non-ML raider wins")
    e2 = L(ev(lua, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns, k2))
    check(e2 is not None and e2["state"] == "decided" and e2["recipientName"] == "Testbeta Surname",
          label, "R31 non-ML MS/OS winner immediately moves to Ready to trade", e2)

    # 3. Offline raider in raid does not stall MS/OS prompt completion
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testalpha Surname", "PRIEST", E2E_GUID, 2, true },
        { "Testbeta Surname", "WARLOCK", "Player-4395-00000021", 0, false },
        { "Testoffline Raider", "MAGE", "Player-4395-00000022", 0, false },
      }
      local origGRRI = GetRaidRosterInfo
      GetRaidRosterInfo = function(i)
        local a, b, c, d, e, f, g, on, dead, role, isML = origGRRI(i)
        if i == 3 then on = false end
        return a, b, c, d, e, f, g, on, dead, role, isML
      end
      E2E_LOOT = { { item = 19139, name = "Flameguard Gauntlets", quality = 4, icon = 132960 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
    end""", ns)
    k3 = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))[0]["rowKey"]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k3)
    pnames3 = L(ev(lua, "function(ns) return ns.ml.openPrompt().names end", ns))
    check(pnames3 == ["Testalpha Surname", "Testbeta Surname"],
          label, "R31 MS/OS prompt excludes offline raid members", pnames3)
    sys_roll(lua, "Testalpha Surname", 15)
    sys_roll(lua, "Testbeta Surname", 74)
    check(ev(lua, "function(ns) return ns.ml.openPrompt() end", ns) is None,
          label, "R31 MS/OS finishes immediately without waiting on offline raider")

    # 4. Two raiders sharing ML's given name:
    #    4a. Other raider rolling or typing 'pass' in chat must NOT dismiss ML's own roll prompt!
    #    4b. ML passing via ml.answer() + other rolling -> immediate award to Ready to trade (not selfWon).
    lua2, ns2, _ = rt(label)
    ev(lua2, """function(ns)
      E2E_NAME = "Testalpha"
      E2E_RAID = {
        { "Testalpha Surname", "PRIEST", E2E_GUID, 2, true },
        { "Testalpha Other", "ROGUE", "Player-4395-00000031", 0, false },
      }
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
      E2E_LOOT = { { item = 19140, name = "Cauterizing Band", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
    end""", ns2)
    k4 = L(ev(lua2, "function(ns) return ns.loot.bagQueue('pending') end", ns2))[0]["rowKey"]
    ev(lua2, "function(ns, k) ns.ml.msosStart(k) end", ns2, k4)
    pnames4 = L(ev(lua2, "function(ns) return ns.ml.openPrompt().names end", ns2))
    check(pnames4 == ["Testalpha Surname", "Testalpha Other"],
          label, "R31 MS/OS with shared first name has exact 2 raiders", pnames4)
    sys_roll(lua2, "Testalpha Other", 52)
    check(ev(lua2, "function(ns) return ns.ml.myPrompt() ~= nil end", ns2) is True,
          label, "R31 shared first name: other raider rolling must NOT dismiss ML's own roll prompt")
    pid4 = ev(lua2, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns2)
    ev(lua2, "function(ns, pid) ns.ml.answer(pid, 'pass') end", ns2, pid4)
    check(ev(lua2, "function(ns) return ns.ml.openPrompt() end", ns2) is None,
          label, "R31 shared first name ML pass + other roll finishes immediately")
    e4 = L(ev(lua2, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns2, k4))
    check(e4 is not None and e4["state"] == "decided" and e4["recipientName"] == "Testalpha Other",
          label, "R31 shared first name winner lands in Ready to trade (not selfWon)", e4)

    # 5. Missing/secret UnitIsUnit & UnitGUID on raid1 still deduplicates surname ML in group.members()
    mems5 = L(ev(lua2, """function(ns)
      E2E_RAID = {
        { "Testalpha Surname", "PRIEST", nil, 2, true },
        { "Testbeta Surname", "WARLOCK", nil, 0, false },
      }
      local origUIU = UnitIsUnit
      UnitIsUnit = function() return nil end
      local out = ns.group.members()
      UnitIsUnit = origUIU
      return out
    end""", ns2))
    check([m["name"] for m in mems5] == ["Testalpha Surname", "Testbeta Surname"] and mems5[0].get("isMe") is True,
          label, "R31 group.members deduplicates surname ML when UnitIsUnit/GUID unavailable", mems5)

    # 6. TRADE_SHOW auto-slotting when UnitName("npc") omits WoW Forever surname (and via UnitIsUnit / deferred retry)
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testalpha Surname", "PRIEST", E2E_GUID, 2, true },
        { "Testbeta Surname", "WARLOCK", "Player-4395-00000021", 0, false },
        { "Testbeta Other", "MAGE", "Player-4395-00000029", 0, false },
      }
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 19138, hyperlink = "|cffa335ee|Hitem:19138::::::::60:::::|h[Band of Sulfuras]|h|r", stackCount = 1, isLocked = false },
          [2] = { itemID = 19139, hyperlink = "|cffa335ee|Hitem:19139::::::::60:::::|h[Flameguard Gauntlets]|h|r", stackCount = 1, isLocked = false },
        },
      }
      E2E_TRADE_SLOTS, E2E_PICKUPS, E2E_CLICKS, E2E_CURSOR = {}, {}, {}, nil
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
        PickupContainerItem = function(b, s) E2E_PICKUPS[#E2E_PICKUPS + 1] = { bag = b, slot = s } E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s] end,
      }
      GetTradePlayerItemLink = function(s) return E2E_TRADE_SLOTS[s] end
      ClickTradeButton = function(s) E2E_CLICKS[#E2E_CLICKS + 1] = s if E2E_CURSOR then E2E_TRADE_SLOTS[s] = E2E_CURSOR.hyperlink E2E_CURSOR = nil end end
      CursorHasItem = function() return E2E_CURSOR ~= nil end
      ClearCursor = function() E2E_CURSOR = nil end
      -- 6a. UnitName("npc") returns given name only ("Testbeta"), UnitGUID("npc") nil, unambiguous decided recipient "Testbeta Surname"
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Testbeta" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      UnitName = origUN
    end""", ns)
    p6a = L(lua.globals().E2E_PICKUPS)
    ts6a = L(ev(lua, "function(ns) return ns.loot.tradeStatus('Testbeta Surname') end", ns))
    check([(p["bag"], p["slot"]) for p in p6a] == [(0, 1), (0, 2)] and ts6a.get("reason") == "trading",
          label, "R31 TRADE_SHOW auto-slots when UnitName('npc') omits surname", p6a, ts6a)
    lua.globals().E2E_FIRE("TRADE_REQUEST_CANCEL")
    lua.globals().E2E_FIRE("TRADE_CLOSED")

    # 6b. Shared first-word recipients + UnitIsUnit("npc", "raid2") resolves exact partner even if UnitName("npc") is secret/nil
    ev(lua, """function(ns)
      E2E_TRADE_SLOTS, E2E_PICKUPS, E2E_CLICKS, E2E_CURSOR = {}, {}, {}, nil
      local origUN, origUIU = UnitName, UnitIsUnit
      UnitName = function(u) if u == "npc" then return nil end return origUN(u) end
      UnitIsUnit = function(a, b) if (a == "npc" and b == "raid2") or (b == "npc" and a == "raid2") then return true end return origUIU(a, b) end
      E2E_FIRE("TRADE_SHOW")
      UnitName, UnitIsUnit = origUN, origUIU
    end""", ns)
    p6b = L(lua.globals().E2E_PICKUPS)
    check([(p["bag"], p["slot"]) for p in p6b] == [(0, 1), (0, 2)],
          label, "R31 TRADE_SHOW auto-slots via UnitIsUnit('npc', unit) even when UnitName('npc') is nil", p6b)
    lua.globals().E2E_FIRE("TRADE_REQUEST_CANCEL")
    lua.globals().E2E_FIRE("TRADE_CLOSED")

    # 6c. Deferred retry when TradeFrameRecipientNameText populates right after TRADE_SHOW
    ev(lua, """function(ns)
      E2E_TRADE_SLOTS, E2E_PICKUPS, E2E_CLICKS, E2E_CURSOR = {}, {}, {}, nil
      local tfText = nil
      TradeFrameRecipientNameText = { GetText = function() return tfText end }
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return nil end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      tfText = "Testbeta Surname"
      E2E_ADVANCE(1)
      UnitName = origUN
      TradeFrameRecipientNameText = nil
    end""", ns)
    p6c = L(lua.globals().E2E_PICKUPS)
    check([(p["bag"], p["slot"]) for p in p6c] == [(0, 1), (0, 2)],
          label, "R31 TRADE_SHOW deferred retry auto-slots once TradeFrameRecipientNameText populates", p6c)
    lua.globals().E2E_FIRE("TRADE_REQUEST_CANCEL")
    lua.globals().E2E_FIRE("TRADE_CLOSED")

    # 6d. Manual drag-to-trade (TRADE_PLAYER_ITEM_CHANGED) auto-marks traded on completion and preserves on cancel
    ev(lua, """function(ns)
      E2E_TRADE_SLOTS, E2E_PICKUPS, E2E_CLICKS, E2E_CURSOR = {}, {}, {}, nil
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Someoneelse" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      E2E_TRADE_SLOTS[1] = E2E_BAGS[0][1].hyperlink
      E2E_FIRE("TRADE_PLAYER_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_REQUEST_CANCEL")
      E2E_FIRE("TRADE_CLOSED")
      UnitName = origUN
    end""", ns)
    check(len(L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))) == 2,
          label, "R31 manual drag-to-trade cancel keeps both items in Ready to trade")
    ev(lua, """function(ns)
      E2E_TRADE_SLOTS = {}
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Someoneelse" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      E2E_TRADE_SLOTS[1] = E2E_BAGS[0][1].hyperlink
      E2E_FIRE("TRADE_PLAYER_ITEM_CHANGED", 1)
      E2E_FIRE("UI_INFO_MESSAGE", 1, "Trade complete.")
      E2E_FIRE("TRADE_CLOSED")
      E2E_BAGS[0][1] = nil
      UnitName = origUN
    end""", ns)
    rem6d = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(rem6d) == 1 and rem6d[0]["itemId"] == 19139,
          label, "R31 manual drag-to-trade completion auto-marks item traded", rem6d)

    # 6e. Out-of-band bag removal: cursor pickup must NOT clear; leaving bags on BAG_UPDATE_DELAYED auto-marks traded
    ev(lua, """function()
      E2E_CURSOR = E2E_BAGS[0][2]
      E2E_BAGS[0][2] = nil
      E2E_FIRE("BAG_UPDATE_DELAYED")
    end""")
    check(len(L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))) == 1,
          label, "R31 item held on cursor is NOT falsely cleared by bag reconciliation")
    ev(lua, """function()
      E2E_CURSOR = nil
      E2E_FIRE("BAG_UPDATE_DELAYED")
    end""")
    check(len(L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))) == 0,
          label, "R31 item leaving bags automatically marks it traded on BAG_UPDATE_DELAYED")

    # 7. Duplicate item copies for TWO different recipients: auto-slotting 1 copy for recipient A + TRADE_PLAYER_ITEM_CHANGED
    #    must NOT double-count recipient B's copy into manualSlotted!
    ev(lua, """function(ns)
      local origGRRI = GetRaidRosterInfo
      GetRaidRosterInfo = function(i)
        local m = E2E_RAID[i]
        if not m then return nil end
        return m[1], m[4] or 0, 1, 60, m[2], m[2], "Molten Core", true, false, nil, m[5] and true or false
      end
      E2E_LOOT = {
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      local pend = ns.loot.bagQueue("pending")
      ns.ml.record(pend[1].rowKey, { decision = "ms-roll", name = "Testbeta Surname", roll = 90 })
      ns.ml.record(pend[2].rowKey, { decision = "ms-roll", name = "Testbeta Other", roll = 85 })
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 19138, hyperlink = "|cffa335ee|Hitem:19138::::::::60:::::|h[Band of Sulfuras]|h|r", stackCount = 1, isLocked = false },
          [2] = { itemID = 19138, hyperlink = "|cffa335ee|Hitem:19138::::::::60:::::|h[Band of Sulfuras]|h|r", stackCount = 1, isLocked = false },
        },
      }
      E2E_TRADE_SLOTS, E2E_PICKUPS, E2E_CLICKS, E2E_CURSOR = {}, {}, {}, nil
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Testbeta Surname" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_PLAYER_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("UI_INFO_MESSAGE", 1, "Trade complete.")
      E2E_FIRE("TRADE_CLOSED")
      E2E_BAGS[0][1] = nil
      E2E_FIRE("BAG_UPDATE_DELAYED")
      UnitName = origUN
    end""", ns)
    rem7 = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(rem7) == 1 and rem7[0]["recipientName"] == "Testbeta Other",
          label, "R31 duplicate auto-slotted item does not double-count second recipient's copy on trade complete", rem7)


def r32_msos_popup_delivery_and_timer_stop(label):
    """Regression test for MS/OS popup delivery to a second character (shared first name / secret ML unit / nil raidIdx)
    and immediate roll timer auto-stop once every eligible online player has rolled or passed."""
    # 1. Two live clients sharing a first word: Priest ("Testalpha Priest", raid1, ML) & Warlock ("Testalpha Warlock", raid2, non-ML).
    #    Both must get the MS/OS roll popup, Priest rolling must NOT dismiss Warlock's popup, and Warlock passing via MLA
    #    must reach Priest and immediately stop the roll timer.
    lua_ml, ns_ml, _ = rt(label)
    ev(lua_ml, """function(ns)
      E2E_NAME = "Testalpha"
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", E2E_GUID, 2, true },
        { "Testalpha Warlock", "WARLOCK", "Player-4395-00000041", 0, false },
      }
      C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
      E2E_LOOT = {
        { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 },
        { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 },
      }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootAllToSelf()
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
    end""", ns_ml)

    lua_wl, ns_wl = F._ml_rt(label, ml=False)
    ev(lua_wl, """function(ns)
      E2E_NAME = "Testalpha"
      E2E_GUID = "Player-4395-00000041"
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", "Player-4395-00000001", 2, true },
        { "Testalpha Warlock", "WARLOCK", E2E_GUID, 0, false },
      }
      C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    end""", ns_wl)

    pend = L(ev(lua_ml, "function(ns) return ns.loot.bagQueue('pending') end", ns_ml))
    by_id = {e["itemId"]: e["rowKey"] for e in pend}
    k1, k2 = by_id[19137], by_id[19138]
    pre_ml = ev(lua_ml, "function(ns) return ns.prefix end", ns_ml)
    pre_wl = ev(lua_wl, "function(ns) return ns.prefix end", ns_wl)
    sent(lua_ml)
    check(ev(lua_ml, "function(ns, k) return ns.ml.msosStart(k) end", ns_ml, k1) is True,
          label, "R32 1 Priest msosStart succeeds")
    ml_msgs = sent(lua_ml)
    mlp = [m.split("|", 1)[1] for m in ml_msgs if m.startswith("RAID|MLP:1:")]
    check(len(mlp) == 1 and ev(lua_ml, "function(ns) return ns.ml.myPrompt() ~= nil end", ns_ml) is True,
          label, "R32 1 Priest gets roll popup and broadcasts MLP", ml_msgs)
    # Deliver MLP from Priest to Warlock (sharing first word "Testalpha")
    lua_wl.globals().E2E_DELIVER(pre_wl, mlp[0], "RAID", "Testalpha Priest-Testrealm")
    wl_p = L(ev(lua_wl, "function(ns) local p = ns.ml.myPrompt() return p and { id = p.id, kind = p.kind, mine = p.mine } end", ns_wl))
    check(wl_p is not None and wl_p["kind"] == "B" and wl_p["mine"] is True,
          label, "R32 1 Warlock sharing first word ALSO receives MS/OS roll popup", wl_p)
    # Priest rolls 42 -> Priest's own popup dismisses, Warlock's popup stays open, timer still open waiting for Warlock
    sys_roll(lua_ml, "Testalpha Priest", 42)
    sys_roll(lua_wl, "Testalpha Priest", 42)
    check(ev(lua_ml, "function(ns) return ns.ml.myPrompt() end", ns_ml) is None,
          label, "R32 1 Priest's own popup dismisses on Priest roll")
    check(ev(lua_wl, "function(ns) return ns.ml.myPrompt() ~= nil end", ns_wl) is True,
          label, "R32 1 Priest rolling does NOT dismiss Warlock's popup")
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() ~= nil end", ns_ml) is True,
          label, "R32 1 timer stays open while Warlock has not answered")
    # Warlock passes via ml.answer -> MLA delivered to Priest -> timer stops IMMEDIATELY (0s advanced!)
    sent(lua_wl)
    ev(lua_wl, "function(ns, pid) ns.ml.answer(pid, 'pass') end", ns_wl, wl_p["id"])
    wl_msgs = sent(lua_wl)
    mla = [m.split("|", 1)[1] for m in wl_msgs if m.startswith("RAID|MLA:1:")]
    check(len(mla) == 1, label, "R32 1 Warlock sends MLA pass", wl_msgs)
    lua_ml.globals().E2E_DELIVER(pre_ml, mla[0], "RAID", "Testalpha Warlock-Testrealm")
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "R32 1 timer stops immediately once Priest rolled and Warlock passed via MLA")
    r1 = row(lua_ml, ns_ml, k1)
    check((r1.get("decision"), r1.get("wname"), r1.get("roll")) == ("ms-roll", "Testalpha Priest", 42),
          label, "R32 1 Priest wins ms-roll 42 immediately", r1)

    # 1b. Second item: Priest passes, Warlock rolls 88 -> timer stops immediately, Warlock moves to Ready to trade
    sent(lua_ml)
    ev(lua_ml, "function(ns, k) ns.ml.msosStart(k) end", ns_ml, k2)
    mlp2 = [m.split("|", 1)[1] for m in sent(lua_ml) if m.startswith("RAID|MLP:1:")][0]
    lua_wl.globals().E2E_DELIVER(pre_wl, mlp2, "RAID", "Testalpha Priest-Testrealm")
    check(ev(lua_wl, "function(ns) return ns.ml.myPrompt() ~= nil end", ns_wl) is True,
          label, "R32 1b Warlock gets second roll popup")
    pid2_ml = ev(lua_ml, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns_ml)
    ev(lua_ml, "function(ns, pid) ns.ml.answer(pid, 'pass') end", ns_ml, pid2_ml)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() ~= nil end", ns_ml) is True,
          label, "R32 1b timer stays open after Priest passes while Warlock hasn't answered")
    sys_roll(lua_ml, "Testalpha Warlock", 88)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "R32 1b timer stops immediately once Warlock rolls after Priest passed")
    e2 = L(ev(lua_ml, "function(ns, k) return ns.loot.bagEntryForRow(k) end", ns_ml, k2))
    check(e2 is not None and e2["state"] == "decided" and e2["recipientName"] == "Testalpha Warlock",
          label, "R32 1b Warlock winner moves to Ready to trade", e2)
    ev(lua_ml, "function(ns, id) ns.loot.markBagTraded(id, 'test') end", ns_ml, e2["id"])

    # 2. Secret raid unit names on WoW Forever:
    #    2a. On Warlock: raid1 (Priest ML) name is SECRET -> Warlock STILL accepts MLP from Priest (and rejects known non-ML)!
    #    2b. On Priest: raid2 (Warlock) name is SECRET (online=true) -> Priest rolling stays open (1/2),
    #        Warlock rolling stops the timer IMMEDIATELY (2/2) without waiting for full timer expiry!
    ev(lua_wl, """function()
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", "Player-4395-00000001", 2, true },
        { "Testalpha Warlock", "WARLOCK", E2E_GUID, 0, false },
        { "Testaxe", "WARRIOR", "Player-4395-00000042", 0, false },
      }
      local SECRET = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return rawequal(v, SECRET) end
      canaccessvalue = function(v) return not rawequal(v, SECRET) end
      local origUN, origGRI = UnitName, GetRaidRosterInfo
      E2E_ORIG_UN_32W, E2E_ORIG_GRI_32W = origUN, origGRI
      UnitName = function(u) if u == "raid1" then return SECRET end return origUN(u) end
      GetRaidRosterInfo = function(i)
        if i == 1 then return SECRET, 2, 1, 60, "Priest", "PRIEST", "Zone", true, false, nil, true end
        return origGRI(i)
      end
    end""")
    ev(lua_wl, "function(ns) ns.ml.reset() end", ns_wl)
    lua_wl.globals().E2E_DELIVER(pre_wl, "MLP:1:secbad:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testaxe-Testrealm")
    check(ev(lua_wl, "function(ns) return ns.ml.myPrompt() end", ns_wl) is None,
          label, "R32 2a secret ML unit still rejects MLP from known non-ML raider")
    lua_wl.globals().E2E_DELIVER(pre_wl, "MLP:1:secok1:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testalpha Priest-Testrealm")
    check(ev(lua_wl, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns_wl) == "secok1",
          label, "R32 2a Warlock accepts MLP when ML raid unit name is secret")
    ev(lua_wl, "function() UnitName = E2E_ORIG_UN_32W GetRaidRosterInfo = E2E_ORIG_GRI_32W issecretvalue = nil canaccessvalue = nil end")

    # 2b. Priest side with secret raid2 (online=true): stops immediately on 2nd roll (0 seconds advanced!)
    ev(lua_ml, """function(ns)
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", E2E_GUID, 2, true },
        { "Testalpha Warlock", "WARLOCK", "Player-4395-00000041", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 19139, name = "Flameguard Gauntlets", quality = 4, icon = 132960 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
      local SECRET = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return rawequal(v, SECRET) end
      canaccessvalue = function(v) return not rawequal(v, SECRET) end
      E2E_ORIG_UN_32M, E2E_ORIG_GRI_32M = UnitName, GetRaidRosterInfo
      UnitName = function(u) if u == "raid2" then return SECRET end return E2E_ORIG_UN_32M(u) end
      GetRaidRosterInfo = function(i)
        if i == 2 then return SECRET, 0, 1, 60, "Warlock", "WARLOCK", "Zone", true, false, nil, false end
        return E2E_ORIG_GRI_32M(i)
      end
    end""", ns_ml)
    k3 = ev(lua_ml, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns_ml)
    ev(lua_ml, "function(ns, k) ns.ml.msosStart(k) end", ns_ml, k3)
    sys_roll(lua_ml, "Testalpha Priest", 25)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() ~= nil end", ns_ml) is True,
          label, "R32 2b secret raid2 online: timer stays open after Priest alone rolls (1 of 2)")
    sys_roll(lua_ml, "Testalpha Warlock", 79)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "R32 2b secret raid2 online: timer STOPS IMMEDIATELY once both online players roll (2 of 2)")
    r3 = row(lua_ml, ns_ml, k3)
    check((r3.get("decision"), r3.get("wname"), r3.get("roll")) == ("ms-roll", "Testalpha Warlock", 79),
          label, "R32 2b secret raid2 winner awarded immediately", r3)

    # 3. Single eligible online roller cases:
    #    3a. raid2 is OFFLINE with SECRET name -> onlineCount() == 1 -> Priest rolling stops timer IMMEDIATELY!
    ev(lua_ml, """function(ns)
      UnitName = E2E_ORIG_UN_32M
      GetRaidRosterInfo = E2E_ORIG_GRI_32M
      issecretvalue = nil
      canaccessvalue = nil
      for _, e in ipairs(ns.loot.bagQueue("decided")) do ns.loot.markBagTraded(e.id, "test") end
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 19140, name = "Cauterizing Band", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
      local SECRET = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return rawequal(v, SECRET) end
      canaccessvalue = function(v) return not rawequal(v, SECRET) end
      UnitName = function(u) if u == "raid2" then return SECRET end return E2E_ORIG_UN_32M(u) end
      GetRaidRosterInfo = function(i)
        if i == 2 then return SECRET, 0, 1, 60, "Warlock", "WARLOCK", "Offline", false, false, nil, false end
        return E2E_ORIG_GRI_32M(i)
      end
    end""", ns_ml)
    k4 = ev(lua_ml, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns_ml)
    ev(lua_ml, "function(ns, k) ns.ml.msosStart(k) end", ns_ml, k4)
    sys_roll(lua_ml, "Testalpha Priest", 61)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "R32 3a single online roller (secret offline raid2): timer stops immediately on Priest roll")
    ev(lua_ml, "function() UnitName = E2E_ORIG_UN_32M GetRaidRosterInfo = E2E_ORIG_GRI_32M issecretvalue = nil canaccessvalue = nil end")

    #    3b. Single online roller passing via ml.answer() after loot method switched off master loot (in-bag roll):
    ev(lua_ml, """function(ns)
      E2E_RAID = { { "Testalpha Priest", "PRIEST", E2E_GUID, 2, true } }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 19141, name = "Test Ring", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
      C_PartyInfo = { GetLootMethod = function() return 3, nil, nil end, GetLootThreshold = function() return 3 end }
    end""", ns_ml)
    k5 = ev(lua_ml, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns_ml)
    ev(lua_ml, "function(ns, k) ns.ml.msosStart(k) end", ns_ml, k5)
    pid5 = ev(lua_ml, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns_ml)
    ev(lua_ml, "function(ns, pid) ns.ml.answer(pid, 'pass') end", ns_ml, pid5)
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "R32 3b single online roller passing via ml.answer stops timer immediately even off master loot")

    # 4. Raid GetLootMethod() returning (2, 0, nil) while GetRaidRosterInfo(1) has isML == true:
    #    Warlock must NOT misidentify self as ML and must accept MLP from Priest!
    ev(lua_wl, """function(ns)
      ns.ml.reset()
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", "Player-4395-00000001", 2, true },
        { "Testalpha Warlock", "WARLOCK", E2E_GUID, 0, false },
      }
      C_PartyInfo = { GetLootMethod = function() return 2, 0, nil end, GetLootThreshold = function() return 3 end }
    end""", ns_wl)
    ml_info4 = list(ev(lua_wl, "function(ns) return ns.group.masterLooter() end", ns_wl))
    check(ml_info4 == ["Testalpha Priest", "raid1", False],
          label, "R32 4 raid masterLooter recovers raidIdx from GetRaidRosterInfo isML when GetLootMethod raidIdx is nil", ml_info4)
    lua_wl.globals().E2E_DELIVER(pre_wl, "MLP:1:nilidx:B:%d:60:0:0:*" % F.BINDINGS, "RAID", "Testalpha Priest-Testrealm")
    check(ev(lua_wl, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns_wl) == "nilidx",
          label, "R32 4 Warlock gets popup when GetLootMethod omits raidIdx")


def r33_skip_unusable_rolls(label):
    """Loot rolls skip players who can't use the item (Classes: tooltip line or level-60 armor/shield proficiency)."""
    # 1. Exhaustive level-60 armor/shield matrix + other armor subclasses + tier token + fallback strings + unknown fail-open.
    lua, ns, _ = rt(label)
    ev(lua, """function()
      E2E_ITEMS[90101] = { "Cloth Vest", 4, 134400, classID = 4, subclassID = 1 }
      E2E_ITEMS[90102] = { "Leather Jerkin", 4, 134400, classID = 4, subclassID = 2 }
      E2E_ITEMS[90103] = { "Mail Hauberk", 4, 134400, classID = 4, subclassID = 3 }
      E2E_ITEMS[90104] = { "Plate Breastplate", 4, 134400, classID = 4, subclassID = 4 }
      E2E_ITEMS[90106] = { "Bulwark Shield", 4, 134400, classID = 4, subclassID = 6 }
      E2E_ITEMS[90107] = { "Test Libram", 4, 134400, classID = 4, subclassID = 7 }
      E2E_ITEMS[90108] = { "Test Cosmetic", 4, 134400, classID = 4, subclassID = 5 }
      E2E_ITEMS[90109] = { "Test Misc Armor", 4, 134400, classID = 4, subclassID = 0 }
      E2E_ITEMS[90110] = { "Tier Token", 4, 134400, classID = 15, subclassID = 0 }
      E2E_TOOLTIPS = {
        [90110] = { "Tier Token", "Binds when picked up", "Classes: Warrior, Rogue" },
        [90107] = { "Test Libram", "Binds when picked up", "|cffff2020Classes: Paladin|r" },
      }
    end""")
    all_classes = ["WARRIOR", "PALADIN", "HUNTER", "SHAMAN", "ROGUE", "DRUID", "PRIEST", "MAGE", "WARLOCK"]
    can = lua.eval("function(ns, item, cls) return ns.ml.canUse(item, cls) end")
    expected = {
        90101: set(all_classes),
        90102: {"WARRIOR", "PALADIN", "HUNTER", "SHAMAN", "ROGUE", "DRUID"},
        90103: {"WARRIOR", "PALADIN", "HUNTER", "SHAMAN"},
        90104: {"WARRIOR", "PALADIN"},
        90106: {"WARRIOR", "PALADIN", "SHAMAN"},
        90107: {"PALADIN"},            # subclass 7 not armor-restricted; Classes line restricts to Paladin
        90108: set(all_classes),       # cosmetic armor subclass: unrestricted
        90109: set(all_classes),       # misc armor subclass: unrestricted
        90110: {"WARRIOR", "ROGUE"},   # tier token: not armor, Classes line applies
    }
    for item_id, allowed in expected.items():
        for cls in all_classes:
            got = can(ns, item_id, cls)
            check(got == (cls in allowed), label, "R33 canUse matrix", item_id, cls, got)
    # Case-insensitive & localized class names, unknown class, unknown item
    check(can(ns, 90104, "Warrior") is True and can(ns, 90104, "mage") is False, label, "R33 case-insensitive class")
    check(can(ns, 90110, "warrior") is True and can(ns, 90110, "Priest") is False, label, "R33 Classes line case-insensitive")
    check(can(ns, 90104, None) is True and can(ns, 90110, None) is True and can(ns, 90104, "") is True,
          label, "R33 unknown class fails open")
    check(can(ns, 999999, "MAGE") is True and can(ns, 999999, "PRIEST") is True, label, "R33 unknown item fails open")
    # String fallback when numeric classID/subclassID are nil
    ev(lua, """function()
      local gi = GetItemInfo
      GetItemInfo = function(id)
        if id == 90120 then return "Fallback Plate", "|cffa335ee|Hitem:90120|h[Fallback Plate]|h|r", 4, 66, 60, "Armor", "Plate", 1, "", 134400, 0 end
        if id == 90121 then return "Fallback Shield", "|cffa335ee|Hitem:90121|h[Fallback Shield]|h|r", 4, 66, 60, "Armor", "Shields", 1, "", 134400, 0 end
        return gi(id)
      end
    end""")
    check(can(ns, 90120, "WARRIOR") is True and can(ns, 90120, "MAGE") is False, label, "R33 string fallback plate")
    check(can(ns, 90121, "SHAMAN") is True and can(ns, 90121, "ROGUE") is False, label, "R33 string fallback shield")
    # Link unavailable -> Classes line unknown -> fail open even if E2E_TOOLTIPS has the id
    ev(lua, """function()
      E2E_TOOLTIPS[90122] = { "No-Link Token", "Binds when picked up", "Classes: Paladin" }
      local gi = GetItemInfo
      GetItemInfo = function(id)
        if id == 90122 then return "No-Link Token", nil, 4, 66, 60, "Miscellaneous", "Junk", 1, "", 134400, 0, 15, 0 end
        return gi(id)
      end
    end""")
    check(can(ns, 90122, "MAGE") is True and can(ns, 90122, "WARRIOR") is True,
          label, "R33 missing item link treats Classes line as unknown (fail open)")

    # 2. Rank rolls: Classes-line exclusion, armor-type exclusion (plate for mage, shield for non-wearers,
    #    leather for priest), tier token not restricted by armor, single remaining eligible player auto-award,
    #    unknown class kept in, and Left out list shows no new text.
    PLATE, SHIELD, LEATHER, TOKEN, UNKNOWN = 90201, 90202, 90203, 90204, 90205
    t = F.T_LOOT - 3 * F.HOUR
    # Build custom wishlists with mixed classes at the same ranks:
    #   PLATE:   rank 1 = Testaxe (WARRIOR), Testfrost (MAGE); rank 2 = Testwin (WARRIOR)
    #   SHIELD:  rank 1 = Testtide (SHAMAN), Testblade (ROGUE), Testspark (MAGE) -> only Testtide eligible (auto-award!)
    #   LEATHER: rank 1 = Testchar (PRIEST), Testblade (ROGUE), Testaxe (WARRIOR) -> Priest excluded, Rogue+Warrior roll
    #   TOKEN:   rank 1 = Testfrost (MAGE), Testcurse (WARLOCK), Testaxe (WARRIOR), Testabsent (absent WARRIOR)
    #            Classes: Mage, Warlock -> Warrior excluded, absent Warrior omitted, Mage+Warlock eligible
    #   UNKNOWN: rank 1 = Testfrost (MAGE), Testmystery (unknown class)
    mystery_guid = F.guid(0x250)
    custom_lists = [
        F.ml_list("Testaxe", [(PLATE, 1, 1, 0), (LEATHER, 1, 1, 0), (TOKEN, 1, 1, 0)]),
        F.ml_list("Testfrost", [(PLATE, 1, 1, 0), (TOKEN, 1, 1, 0), (UNKNOWN, 1, 1, 0)]),
        F.ml_list("Testwin", [(PLATE, 2, 1, 0)]),
        F.ml_list("Testtide", [(SHIELD, 1, 1, 0)]),
        F.ml_list("Testblade", [(SHIELD, 1, 1, 0), (LEATHER, 1, 1, 0)]),
        F.ml_list("Testspark", [(SHIELD, 1, 1, 0)]),
        F.ml_list("Testchar", [(LEATHER, 1, 1, 0)]),
        F.ml_list("Testcurse", [(TOKEN, 1, 1, 0)]),
        F.ml_list("Testabsent", [(PLATE, 1, 1, 0), (TOKEN, 1, 1, 0)]),
        {"guid": mystery_guid, "name": "Testmystery", "class": None, "groups": [1], "lockedAt": F.at(1, 0),
         "entries": [[PLATE, 1, 1, 0], [UNKNOWN, 1, 1, 0]]},
    ]
    wl = {
        "phase": {"id": "p1", "name": "Phase 1", "raids": [1], "lockAt": F.at(1, 0)},
        "council": [],
        "items": [{"id": i, "unique": False, "boe": False} for i in (PLATE, SHIELD, LEATHER, TOKEN, UNKNOWN)],
        "lists": custom_lists,
    }
    secs = F.feed(t, t - 60, extra=[F.section("wishlists", "guild", t, wl)])
    session = {"id": "m33", "group": 1, "event": "ev1", "raid": "Raid 1", "instance": "Molten Core",
               "startedAt": F.at(3, 19, 4), "recording": True, "manual": False, "rows": [], "bosses": 1}
    lua, ns = F._runtime(label, t0=F.T_LOOT, feed_secs=secs, fetched=t,
                         loot={"sessions": {"m33": session}, "current": "m33"},
                         settings={"banker": "Testtide", "enchanter": "Testfrost"})
    F.set_raid(lua, ml=True)
    # Add Testmystery (unknown class = nil) to the raid
    ev(lua, """function(g)
      E2E_RAID[#E2E_RAID + 1] = { "Testmystery", nil, g, 0, false }
    end""", mystery_guid)
    harness.enter_raid(lua, "Molten Core", 409)
    ev(lua, "function(ns) ns.loot.syncPlace() end", ns)
    lua.execute(F.ML_STUBS)
    ev(lua, """function()
      E2E_ITEMS = {
        [90201] = { "Plate Helm", 4, 134400, classID = 4, subclassID = 4 },
        [90202] = { "Elementium Shield", 4, 134400, classID = 4, subclassID = 6 },
        [90203] = { "Leather Boots", 4, 134400, classID = 4, subclassID = 2 },
        [90204] = { "Qiraji Bindings", 4, 134400, classID = 15, subclassID = 0 },
      }
      -- Item 90205 (UNKNOWN) intentionally omitted from E2E_ITEMS
      E2E_TOOLTIPS = {
        [90204] = { "Qiraji Bindings", "Binds when picked up", "Classes: Mage, Warlock" },
      }
      E2E_LOOT = {
        { item = 90201, name = "Plate Helm", quality = 4, icon = 134400 },
        { item = 90202, name = "Elementium Shield", quality = 4, icon = 134400 },
        { item = 90203, name = "Leather Boots", quality = 4, icon = 134400 },
        { item = 90204, name = "Qiraji Bindings", quality = 4, icon = 134400 },
        { item = 90205, name = "Mystery Drop", quality = 4, icon = 134400 },
      }
      E2E_FIRE("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
      E2E_FIRE("LOOT_OPENED")
    end""")
    ks = {i: F.row_k(lua, ns, i) for i in (PLATE, SHIELD, LEATHER, TOKEN, UNKNOWN)}

    # Plate: Testfrost (MAGE) skipped; Testaxe (WARRIOR) + Testmystery (unknown class kept in!) remain at rank 1;
    # Testabsent (WARRIOR) is absent -> in skipped. Testfrost must NOT appear in skipped.
    line_plate = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, PLATE))
    plate_ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line_plate["ranks"]]
    check(plate_ranks == [(1, ["Testaxe", "Testmystery"]), (2, ["Testwin"])],
          label, "R33 plate excludes mage, keeps warrior and unknown class", plate_ranks)
    plate_skipped = [(x["name"], x["why"]) for x in line_plate["skipped"]]
    check(plate_skipped == [("Testabsent", "absent")], label, "R33 plate skipped has no unusable entry", plate_skipped)

    # Shield: Testblade (ROGUE) and Testspark (MAGE) excluded; only Testtide (SHAMAN) left at rank 1 -> single auto-award!
    line_shield = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, SHIELD))
    shield_ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line_shield["ranks"]]
    check(shield_ranks == [(1, ["Testtide"])] and line_shield["skipped"] == [],
          label, "R33 shield leaves only shaman and empty skipped", line_shield)
    sent(lua)
    ok_shield = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, ks[SHIELD]))
    check(ok_shield == [True, "single"], label, "R33 single remaining eligible auto-award skips ineligible", ok_shield)
    r_shield = row(lua, ns, ks[SHIELD])
    check((r_shield["decision"], r_shield["wname"], r_shield["rank"], r_shield["tied"]) == ("rank-roll", "Testtide", 1, 1),
          label, "R33 shield auto-awarded to Testtide", r_shield)
    check(not any("MLP:" in m for m in sent(lua)), label, "R33 shield auto-award sends no prompt")

    # Leather: Testchar (PRIEST) excluded; Testaxe (WARRIOR) and Testblade (ROGUE) remain and get prompted.
    line_leather = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, LEATHER))
    leather_ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line_leather["ranks"]]
    check(leather_ranks == [(1, ["Testaxe", "Testblade"])] and line_leather["skipped"] == [],
          label, "R33 leather excludes priest, keeps warrior and rogue, no skipped entry", line_leather)

    # Tier token: not restricted by armor; Classes: Mage, Warlock excludes Testaxe (WARRIOR) and Testabsent (WARRIOR).
    line_token = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, TOKEN))
    token_ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line_token["ranks"]]
    check(token_ranks == [(1, ["Testcurse", "Testfrost"])] and line_token["skipped"] == [],
          label, "R33 tier token Classes line keeps mage+warlock, excludes warrior, no skipped entry", line_token)

    # Unknown item (not in E2E_ITEMS, no tooltip): keeps everyone (Mage + unknown class).
    line_unk = L(ev(lua, "function(ns, id) return ns.ml.line(id) end", ns, UNKNOWN))
    unk_ranks = [(x["rank"], [r["name"] for r in x["raiders"]]) for x in line_unk["ranks"]]
    check(unk_ranks == [(1, ["Testfrost", "Testmystery"])], label, "R33 unknown item fails open", unk_ranks)

    # Rule 5: Popup UI "Left out" list shows NO new text for excluded players.
    F.loot_frame(lua)
    ev(lua, "function(ns, k) ns.ui.showPopup() ns.ui.popupSelect(k) end", ns, ks[LEATHER])
    texts_leather = [n.get("text", "") for n in F.dump_json(lua)["nodes"] if n.get("text")]
    check(not any("Left out:" in tx for tx in texts_leather),
          label, "R33 UI Left out absent when only unusable player was excluded", texts_leather)
    ev(lua, "function(ns, k) ns.ui.popupSelect(k) end", ns, ks[PLATE])
    texts_plate = [n.get("text", "") for n in F.dump_json(lua)["nodes"] if n.get("text")]
    left_out_plate = [tx for tx in texts_plate if "Left out:" in tx]
    check(len(left_out_plate) == 1 and "Testabsent" in left_out_plate[0] and "Testfrost" not in left_out_plate[0],
          label, "R33 UI Left out lists absent player only, never unusable mage", left_out_plate)

    # 3. MS/OS filtering:
    #    - Plate MS/OS sends explicit eligible names (not "*"), omits ineligible players from prompt and raid chat,
    #      does not prompt ineligible ML, ignores ineligible rolls, tie re-rolls stay limited to tied eligible players.
    #    - Cloth MS/OS (nobody filtered) still broadcasts "*".
    #    - All-ineligible MS/OS (0 eligible) falls back to keeping everyone and broadcasts "*".
    lua, ns, _ = rt(label)
    ev(lua, """function()
      -- Raid of 5: Testchar (PRIEST, ML), Testwin (WARRIOR), Testaxe (WARRIOR), Testfrost (MAGE), Testblade (ROGUE)
      E2E_RAID = {
        { "Testchar", "PRIEST", E2E_GUID, 2, true },
        { "Testwin", "WARRIOR", "Player-4395-00000011", 0, false },
        { "Testaxe", "WARRIOR", "Player-4395-00000012", 0, false },
        { "Testfrost", "MAGE", "Player-4395-00000013", 0, false },
        { "Testblade", "ROGUE", "Player-4395-00000014", 0, false },
      }
      E2E_ITEMS[90301] = { "Plate Legs", 4, 134400, classID = 4, subclassID = 4 }
      E2E_ITEMS[90302] = { "Cloth Belt", 4, 134400, classID = 4, subclassID = 1 }
      E2E_ITEMS[90303] = { "Paladin Token", 4, 134400, classID = 15, subclassID = 0 }
      E2E_TOOLTIPS = {
        [90303] = { "Paladin Token", "Binds when picked up", "Classes: Paladin" },
      }
      E2E_LOOT = {
        { item = 90301, name = "Plate Legs", quality = 4, icon = 134400 },
        { item = 90302, name = "Cloth Belt", quality = 4, icon = 134400 },
        { item = 90303, name = "Paladin Token", quality = 4, icon = 134400 },
      }
      E2E_FIRE("LOOT_OPENED")
    end""")
    k_plate = F.row_k(lua, ns, 90301)
    k_cloth = F.row_k(lua, ns, 90302)
    k_pala = F.row_k(lua, ns, 90303)

    # 3a. Filtered MS/OS (Plate): explicit names "Testwin,Testaxe", no "*", ML (Priest) not prompted,
    #     raid chat for non-addon names only Testwin and Testaxe.
    sent(lua)
    chat(lua)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_plate) is True, label, "R33 MS/OS plate start")
    msgs = sent(lua)
    mlp = [m for m in msgs if m.startswith("RAID|MLP:1:")]
    check(len(mlp) == 1 and mlp[0].endswith(":B:90301:30:0:0:Testwin,Testaxe") and not mlp[0].endswith(":*"),
          label, "R33 filtered MS/OS sends explicit eligible names, not *", mlp)
    check(ev(lua, "function(ns) return ns.ml.myPrompt() end", ns) is None,
          label, "R33 ineligible Priest ML is not prompted on plate MS/OS")
    chats = chat(lua)
    check(len(chats) == 1 and "Testwin" in chats[0] and "Testaxe" in chats[0]
          and "Testfrost" not in chats[0] and "Testblade" not in chats[0] and "Testchar" not in chats[0],
          label, "R33 raid-chat line names only eligible players without addon", chats)
    # Ineligible Mage rolling 100 is ignored; eligible Warriors tie at 55 -> tie re-roll (kind M) limited to Warriors!
    sys_roll(lua, "Testfrost", 100)
    sys_roll(lua, "Testblade", 99)
    sys_roll(lua, "Testwin", 55)
    sys_roll(lua, "Testaxe", 55)
    p_tie = prompt(lua, ns)
    check(p_tie is not None and p_tie["kind"] == "M" and p_tie["names"] == ["Testaxe", "Testwin"],
          label, "R33 tie re-roll opens immediately once eligible players answer and stays limited", p_tie)
    tie_msgs = sent(lua)
    tie_mlp = [m for m in tie_msgs if m.startswith("RAID|MLP:1:")]
    check(len(tie_mlp) == 1 and tie_mlp[0].endswith(":M:90301:30:0:0:Testaxe,Testwin"),
          label, "R33 tie re-roll MLP sends explicit tied eligible names", tie_mlp)
    tie_chats = chat(lua)
    check(any("Testaxe" in c and "Testwin" in c and "Testfrost" not in c for c in tie_chats),
          label, "R33 tie re-roll raid chat names only tied eligible players", tie_chats)
    sys_roll(lua, "Testfrost", 100)  # still ignored during tie re-roll
    sys_roll(lua, "Testaxe", 20)
    sys_roll(lua, "Testwin", 80)
    r_p = row(lua, ns, k_plate)
    check((r_p["decision"], r_p["wname"], r_p["roll"]) == ("ms-roll", "Testwin", 80),
          label, "R33 eligible tie winner awarded", r_p)

    # 3a2. Filtered MS/OS OS tie re-roll (kind "O") also stays limited to tied eligible players, and localized
    #      class names in roster ("Warrior" instead of "WARRIOR") work identically.
    ev(lua, """function()
      E2E_RAID = {
        { "Testchar", "Priest", E2E_GUID, 2, true },
        { "Testwin", "Warrior", "Player-4395-00000011", 0, false },
        { "Testaxe", "Warrior", "Player-4395-00000012", 0, false },
        { "Testfrost", "Mage", "Player-4395-00000013", 0, false },
      }
      E2E_ITEMS[90304] = { "Plate Shoulders", 4, 134400, classID = 4, subclassID = 4 }
      E2E_LOOT = { { item = 90304, name = "Plate Shoulders", quality = 4, icon = 134400 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    k_plate2 = F.row_k(lua, ns, 90304)
    sent(lua)
    chat(lua)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_plate2) is True, label, "R33 MS/OS plate2 start")
    sys_roll(lua, "Testfrost", 99, hi=99)  # ineligible OS roll ignored
    sys_roll(lua, "Testwin", 44, hi=99)
    sys_roll(lua, "Testaxe", 44, hi=99)
    p_otie = prompt(lua, ns)
    check(p_otie is not None and p_otie["kind"] == "O" and p_otie["names"] == ["Testaxe", "Testwin"],
          label, "R33 OS tie re-roll stays limited to tied eligible players", p_otie)
    otie_mlp = [m for m in sent(lua) if m.startswith("RAID|MLP:1:") and ":O:" in m]
    check(len(otie_mlp) == 1 and otie_mlp[0].endswith(":O:90304:30:0:0:Testaxe,Testwin"),
          label, "R33 OS tie re-roll sends explicit names", otie_mlp)
    sys_roll(lua, "Testfrost", 99, hi=99)  # ignored in OS tie re-roll
    sys_roll(lua, "Testaxe", 72, hi=99)
    sys_roll(lua, "Testwin", 31, hi=99)
    r_p2 = row(lua, ns, k_plate2)
    check((r_p2["decision"], r_p2["wname"], r_p2["roll"]) == ("os-roll", "Testaxe", 72),
          label, "R33 OS tie winner awarded", r_p2)

    # Restore 5-player roster for 3b / 3c
    ev(lua, """function()
      E2E_RAID = {
        { "Testchar", "PRIEST", E2E_GUID, 2, true },
        { "Testwin", "WARRIOR", "Player-4395-00000011", 0, false },
        { "Testaxe", "WARRIOR", "Player-4395-00000012", 0, false },
        { "Testfrost", "MAGE", "Player-4395-00000013", 0, false },
        { "Testblade", "ROGUE", "Player-4395-00000014", 0, false },
      }
    end""")

    # 3b. Unfiltered MS/OS (Cloth: everyone can wear): still broadcasts "*"!
    sent(lua)
    chat(lua)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_cloth) is True, label, "R33 MS/OS cloth start")
    cloth_mlp = [m for m in sent(lua) if m.startswith("RAID|MLP:1:")]
    check(len(cloth_mlp) == 1 and cloth_mlp[0].endswith(":B:90302:30:0:0:*"),
          label, "R33 unfiltered MS/OS still sends *", cloth_mlp)
    check(ev(lua, "function(ns) return ns.ml.myPrompt() ~= nil end", ns) is True,
          label, "R33 eligible ML gets prompt on cloth MS/OS")
    ev(lua, "function(ns, k) ns.ml.closePrompt(k) end", ns, k_cloth)

    # 3c. Zero eligible players (Paladin-only token, no Paladins in raid): fall back to not filtering (sends "*")!
    sent(lua)
    chat(lua)
    check(ev(lua, "function(ns, k) return ns.ml.msosStart(k) end", ns, k_pala) is True, label, "R33 MS/OS 0-eligible fallback start")
    pala_mlp = [m for m in sent(lua) if m.startswith("RAID|MLP:1:")]
    check(len(pala_mlp) == 1 and pala_mlp[0].endswith(":B:90303:30:0:0:*"),
          label, "R33 zero-eligible MS/OS falls back to * instead of empty round", pala_mlp)
    p_pala = prompt(lua, ns)
    check(p_pala is not None and len(p_pala["names"]) == 5, label, "R33 zero-eligible fallback keeps everyone", p_pala)
    ev(lua, "function(ns, k) ns.ml.closePrompt(k) end", ns, k_pala)

    # 4. Remote client receipt of filtered MS/OS MLP: eligible client gets prompt, ineligible does not.
    lua_w, ns_w = F._ml_rt(label, ml=False)  # Testchar (PRIEST) is non-ML raider, Testwin is ML
    F.deliver(lua_w, ns_w, "MLP:1:f001:B:90301:30:0:0:Testwin,Testaxe", "Testwin")
    check(ev(lua_w, "function(ns) return ns.ml.myPrompt() end", ns_w) is None,
          label, "R33 remote ineligible raider does not receive filtered MS/OS prompt")
    F.deliver(lua_w, ns_w, "MLP:1:f002:B:90302:30:0:0:Testchar,Testfrost", "Testwin")
    check(ev(lua_w, "function(ns) local p = ns.ml.myPrompt() return p and p.id end", ns_w) == "f002",
          label, "R33 remote eligible raider receives filtered MS/OS prompt")


def r33_change_decided_before_given(label):
    """Change a decided loot item before it is given: requires note, BoP blocks Bank, never gives on Save, blocked once given."""
    lua, ns, ks = rt(label)
    k_boe, k_bop = ks[F.BINDINGS], ks[F.CAPE]
    row_note = lua.eval("function(ns, k) local r = ns.loot.row(k) return r and r.note end")
    # Run an MS/OS roll on the BoE item (F.BINDINGS, slot 3; nobody listed -> MS/OS unlocked)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_boe)
    sys_roll(lua, "Testaxe", 84, 100)
    sys_roll(lua, "Testblade", 61, 100)
    sys_roll(lua, "Testtotem", 77, 99)
    ev(lua, "function(ns) ns.ml.onPass('Testtide') end", ns)
    lua.globals().E2E_ADVANCE(31)
    ev(lua, "function(ns) ns.ml.expirePrompts() end", ns)
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("wname"), r.get("roll")) == ("ms-roll", "Testaxe", 84),
          label, "R33 initial MS winner recorded", r)
    check(len(L(lua.globals().E2E_GIVEN)) == 0, label, "R33 roll finish does not give item")

    chg = lua.eval("function(ns, k, dest, note, kind) local ok, err = ns.ml.changeDecision(k, dest, note, kind) return { ok = ok == true, err = err } end")
    # Empty / whitespace / too-short / over-140 notes refused
    for bad in ("", "   ", "no", "x" * 141):
        check(L(chg(ns, k_boe, "disenchant", bad, None)) == {"ok": False, "err": "reason"},
              label, "R33 empty/short/long note refused", len(bad))
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("wname")) == ("ms-roll", "Testaxe"), label, "R33 row unchanged after refusal", r)

    # Change BoE item to Disenchant with note: records decision + note without override/overFrom/reason/chat/give
    chat_before = ev(lua, "function(ns) return ns.ml.lastChat end", ns)
    note_de = "Nobody needed it. Testaxe said he did not need it."
    check(L(chg(ns, k_boe, "disenchant", note_de, None)) == {"ok": True}, label, "R33 change to Disenchant")
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("method"), r.get("wname"), r.get("overFrom"), r.get("reason"), row_note(ns, k_boe))
          == ("disenchant", "DE", "Testfrost", None, None, note_de),
          label, "R33 Disenchant recorded cleanly without override/reason", r)
    check(ev(lua, "function(ns) return ns.ml.lastChat end", ns) == chat_before, label, "R33 Change sends no chat announcement")
    check(ev(lua, "function(ns) return #ns.loot.review().overrides end", ns) == 0, label, "R33 Disenchant not counted as override")
    check(len(L(lua.globals().E2E_GIVEN)) == 0, label, "R33 Save does not give item")

    # Change BoE item to Bank: allowed, no override, no give
    note_bank = "Sending BoE to guild bank instead."
    check(L(chg(ns, k_boe, "bank", note_bank, None)) == {"ok": True}, label, "R33 change BoE to Bank")
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("method"), r.get("wname"), r.get("overFrom"), r.get("reason"), row_note(ns, k_boe))
          == ("bank", "BANK", "Testtide", None, None, note_bank),
          label, "R33 Bank recorded cleanly without override/reason", r)
    check(len(L(lua.globals().E2E_GIVEN)) == 0, label, "R33 Bank change does not give item")

    # Change to MS roller WITH wishlist priority -> recorded as ms-roll with roll 61 (NOT override!), no overFrom/reason
    note_ms = "Testaxe passed on it, giving to next MS roller."
    check(L(chg(ns, k_boe, "Testblade", note_ms, "ms")) == {"ok": True}, label, "R33 change to MS roller with priority")
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("method"), r.get("wname"), r.get("roll"), r.get("overFrom"), r.get("reason"), row_note(ns, k_boe))
          == ("ms-roll", "MS", "Testblade", 61, None, None, note_ms),
          label, "R33 MS roller with priority recorded as ms-roll 61", r)
    pe = L(ev(lua, "function(ns, k) for _, it in ipairs(ns.loot.payload(ns.loot.current()).items) do if it.k == k then return it end end end", ns, k_boe))
    check((pe.get("decision"), pe.get("method"), pe.get("wname"), pe.get("roll"), pe.get("reason"), pe.get("note"))
          == ("ms-roll", "MS", "Testblade", 61, None, note_ms),
          label, "R33 payload exports ms-roll with note and no override/reason", pe)
    check(ev(lua, "function(ns) return #ns.loot.review().overrides end", ns) == 0, label, "R33 MS change not counted as override")

    # Change to a raid member who did not roll (with wishlist priority) -> recorded as ms-roll (no roll), NOT override
    note_pick = "Testfrost needs it for progression."
    check(L(chg(ns, k_boe, "Testfrost", note_pick, None)) == {"ok": True}, label, "R33 change to non-roller player")
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("method"), r.get("wname"), r.get("roll"), r.get("overFrom"), r.get("reason"), row_note(ns, k_boe))
          == ("ms-roll", "MS", "Testfrost", None, None, None, note_pick),
          label, "R33 non-roller player recorded as ms-roll without override", r)

    # Change to OS roller (no wishlist priority) -> recorded as os-roll with roll 77, no overFrom/reason, no give
    note_os = "Testtotem wants it for off-spec."
    check(L(chg(ns, k_boe, "Testtotem", note_os, "os")) == {"ok": True}, label, "R33 change to OS roller")
    r = row(lua, ns, k_boe)
    check((r.get("decision"), r.get("method"), r.get("wname"), r.get("roll"), r.get("overFrom"), r.get("reason"), row_note(ns, k_boe))
          == ("os-roll", "OS", "Testtotem", 77, None, None, note_os),
          label, "R33 OS roller recorded cleanly", r)
    check(len(L(lua.globals().E2E_GIVEN)) == 0, label, "R33 player change does not give item")

    # Give sends GiveMasterLoot to the NEW recipient (Testtotem) on slot 3 (F.BINDINGS)
    check(ev(lua, "function(ns, k) return ns.ml.give(k) end", ns, k_boe) is True, label, "R33 give succeeds")
    given = L(lua.globals().E2E_GIVEN)
    cand_idx = ev(lua, "function() for i = 1, 40 do if GetMasterLootCandidate(3, i) == 'Testtotem' then return i end end end")
    check(len(given) == 1 and given[0]["slot"] == 3 and given[0]["i"] == cand_idx,
          label, "R33 GiveMasterLoot targets new recipient", given, cand_idx)

    # Once CHAT_MSG_LOOT marks item looted/given, changeDecision is refused
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testtotem receives loot: |cffa335ee|Hitem:%d:0:0:0|h[Arcanist Bindings]|h|r." % F.BINDINGS)
    check(L(chg(ns, k_boe, "disenchant", "Too late after giving.", None)) == {"ok": False, "err": "given"},
          label, "R33 changeDecision refused once item is given")

    # BoP item: Bank refused by changeDecision
    ev(lua, "function(ns, k) ns.ml.record(k, { decision = 'ms-roll', name = 'Testaxe', reason = 'Early test.' }) end", ns, k_bop)
    check(L(chg(ns, k_bop, "bank", "Trying to bank BoP item.", None)) == {"ok": False, "err": "boe"},
          label, "R33 BoP item refuses Bank in changeDecision")


def r33_announce_single_and_early_close(label):
    # 1. Initial single-player wishlist award posts exactly one raid-chat line (rank 1).
    lua, ns, ks = rt(label)
    chat(lua)
    ok = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, ks[F.STAFF]))
    check(ok == [True, "single"], label, "R33 initial single award ok", ok)
    lines = chat(lua)
    check(len(lines) == 1 and lines[0].startswith("RAID|") and "[Staff of Dominance]" in lines[0]
          and lines[0].endswith(" goes to Testspark (rank 1)."),
          label, "R33 initial single award announces once", lines)

    # 2. Later-rank single award after earlier ranks all passed posts "everyone passed" then the single-award line once.
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    # Remove Testfrost from the raid so rank 2 on CAPE has only Testcurse.
    ev(lua, """function()
      local kept = {}
      for _, u in ipairs(E2E_RAID or {}) do
        if u[1] ~= 'Testfrost' then kept[#kept + 1] = u end
      end
      E2E_RAID = kept
    end""")
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    chat(lua)
    lua.globals().E2E_ADVANCE(31)
    lines = chat(lua)
    check(len(lines) == 2
          and lines[0].startswith("RAID|") and "[Dragon's Blood Cape]" in lines[0]
          and lines[0].endswith(" rank 1: everyone passed. Rank 2 is next.")
          and lines[1].startswith("RAID|") and "[Dragon's Blood Cape]" in lines[1]
          and lines[1].endswith(" goes to Testcurse (rank 2)."),
          label, "R33 later-rank single award after earlier rank passed", lines)
    r = row(lua, ns, k)
    check((r["decision"], r["wname"], r["rank"], r["tied"], r.get("roll")) == ("rank-roll", "Testcurse", 2, 1, None),
          label, "R33 later-rank single award row", r)
    check(prompt(lua, ns) is None, label, "R33 no open prompt after later-rank single award")

    # 3a. Prompt closed early by deciding the item with a winner and reason announces once (and timer expiry does not double-announce).
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    chat(lua)
    ok = ev(lua, "function(ns, k) return ns.ml.record(k, { decision = 'ms-roll', name = 'Teststorm', reason = 'Rank 1 passed offline' }) end", ns, k)
    check(ok is True, label, "R33 early decide ok", ok)
    check(prompt(lua, ns) is None, label, "R33 prompt closed early")
    lines = chat(lua)
    check(len(lines) == 1 and lines[0].startswith("RAID|") and "[Dragon's Blood Cape]" in lines[0]
          and lines[0].endswith(" goes to Teststorm (Rank 1 passed offline)."),
          label, "R33 early decide announces once", lines)
    lua.globals().E2E_ADVANCE(31)
    check(chat(lua) == [], label, "R33 no duplicate line after early-closed prompt timer fires")

    # 3b. Prompt closed early by Disenchant with a reason does not post a "goes to" line.
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    chat(lua)
    ev(lua, "function(ns, k) ns.ml.disenchant(k, 'Nobody listed needs it') end", ns, k)
    check(chat(lua) == [], label, "R33 early disenchant does not post a goes-to line")

    # 3c. Prompt closed early by a decision without a reason does not announce.
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    chat(lua)
    ev(lua, "function(ns, k) ns.ml.record(k, { decision = 'rank-roll', name = 'Testaxe' }) end", ns, k)
    check(chat(lua) == [], label, "R33 early decide without reason does not announce")

    # 3d. Normal roll finishing with a winner posts the existing result line once (no duplicate).
    lua, ns, ks = rt(label)
    k = ks[F.CAPE]
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, k)
    chat(lua)
    sys_roll(lua, "Testaxe", 84)
    sys_roll(lua, "Testblade", 22)
    sys_roll(lua, "Testwin", 51)
    lines = chat(lua)
    check(len(lines) == 1 and lines[0].startswith("RAID|") and "[Dragon's Blood Cape]" in lines[0]
          and lines[0].endswith(" goes to Testaxe (rank 1 roll 84)."),
          label, "R33 normal roll finish announces once with existing format", lines)


def r34_traded_boss_loot_queue(label):
    """Traded & group-looted boss items: switch to ML after kill, BoP 2h expiry, unrelated bag items excluded, no double recording."""
    # Helper to build a scheduled Onyxia's Lair raid under Group Loot (forgetting Master Loot before the kill).
    def setup_onyxia_group_loot(t_now=None):
        t_now = t_now or F.T_LOOT
        t_feed = t_now - 3 * F.HOUR
        raids = [{
            "group": 1,
            "name": "Raid Night",
            "instance": "Onyxia's Lair",
            "size": 40,
            "mode": "open",
            "kind": "one_off",
            "oneOff": None,
            "nights": [],
            "next": [{
                "event": "ev-ony",
                "start": t_now - 1800,
                "end": t_now + 7200,
                "cancelled": False,
            }],
            "counts": {},
        }]
        secs = [
            F.section("chars", "guild", t_feed, F.guild_chars()),
            F.section("raids", "guild", t_feed, {"raids": raids}),
            F.section("wishlists", "guild", t_feed, F.wishlists()),
        ]
        lua, ns = harness.new(label, t0=t_now, feed_lua=F.golden.feed_lua(F.signing.feed(secs, t_feed)), strict=True)
        harness.enter_raid(lua, "Onyxia's Lair", 249)
        harness.login(lua)
        ev(lua, "function(ns) ns.feed.verifyNow() end", ns)
        F.set_raid(lua, ml=False)
        ev(lua, """function(ns)
          E2E_LOOT_METHOD = "group"
          E2E_ML_PARTY = nil
          E2E_ML_RAID = nil
          E2E_LEADER = true
          E2E_CHAT = {}
          SendChatMessage = function(m, ch) E2E_CHAT[#E2E_CHAT + 1] = ch .. "|" .. m end
          local db = ns.db()
          db.settings.banker = "Testtide"
          db.settings.enchanter = "Testfrost"
          E2E_ITEMS = {
            [17107] = { "Dragon's Blood Cape", 4, 133767, 1 },
            [17182] = { "Sulfuras, Hand of Ragnaros", 5, 133053, 1 },
            [16799] = { "Arcanist Bindings", 4, 132609, 2 },
            [18842] = { "Staff of Dominance", 4, 133044, 1 },
            [19137] = { "Onslaught Girdle", 4, 132506, 1 },
            [19138] = { "Band of Sulfuras", 4, 133345, 1 },
            [19991] = { "Unrelated BoE Ring", 4, 133345, 2 },
            [19992] = { "Old Personal BoP Helm", 4, 133053, 1 },
            [6948]  = { "Hearthstone", 1, 134414, 1 },
            [13444] = { "Major Mana Potion", 1, 134856, 0 },
          }
          E2E_BAGS = { [0] = {} }
          E2E_BAG_TOOLTIPS = {}
          E2E_TRADE_SLOTS = {}
          E2E_TARGET_TRADE = {}
          E2E_PICKUPS = {}
          E2E_CLICKS = {}
          E2E_CURSOR = nil
          E2E_NPC_NAME = nil
          C_Container = {
            GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
            GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
            GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
            PickupContainerItem = function(b, s)
              E2E_PICKUPS[#E2E_PICKUPS + 1] = { bag = b, slot = s }
              E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s]
            end,
          }
          GetTradePlayerItemLink = function(s) return E2E_TRADE_SLOTS[s] end
          GetTradeTargetItemLink = function(s) return E2E_TARGET_TRADE[s] and E2E_TARGET_TRADE[s].link end
          GetTradeTargetItemInfo = function(s)
            local x = E2E_TARGET_TRADE[s]
            if x then return x.name, x.icon, x.qty or 1, x.quality end
          end
          ClickTradeButton = function(s)
            E2E_CLICKS[#E2E_CLICKS + 1] = s
            if E2E_CURSOR then E2E_TRADE_SLOTS[s] = E2E_CURSOR.hyperlink E2E_CURSOR = nil end
          end
          CursorHasItem = function() return E2E_CURSOR ~= nil end
          ClearCursor = function() E2E_CURSOR = nil end
          local origUnitName = UnitName
          UnitName = function(u)
            if u == "npc" then return E2E_NPC_NAME end
            return origUnitName(u)
          end
        end""", ns)
        return lua, ns

    # --- 1. Exact Onyxia bug report: group-loot kill -> trades to RL + self-loot -> switch to ML -> distribute & upload ---
    lua, ns = setup_onyxia_group_loot()
    # Pre-populate RL's bags with unrelated items BEFORE the boss kill (Hearthstone, potion, old BoP helm, unrelated BoE).
    ev(lua, """function()
      E2E_BAGS[0][1] = { itemID = 6948, hyperlink = "|cffffffff|Hitem:6948::::::::60:::::|h[Hearthstone]|h|r", stackCount = 1, isLocked = false }
      E2E_BAGS[0][2] = { itemID = 13444, hyperlink = "|cffffffff|Hitem:13444::::::::60:::::|h[Major Mana Potion]|h|r", stackCount = 5, isLocked = false }
      E2E_BAGS[0][3] = { itemID = 19991, hyperlink = "|cffa335ee|Hitem:19991::::::::60:::::|h[Unrelated BoE Ring]|h|r", stackCount = 1, isLocked = false }
      E2E_BAGS[0][4] = { itemID = 19992, hyperlink = "|cffa335ee|Hitem:19992::::::::60:::::|h[Old Personal BoP Helm]|h|r", stackCount = 1, isLocked = false }
      E2E_BAG_TOOLTIPS["0:4"] = { "Old Personal BoP Helm", "Binds when picked up", "Head" }
    end""")
    # Kill Onyxia while still on Group Loot!
    lua.globals().E2E_FIRE("ENCOUNTER_START", 1084, "Onyxia", 1, 40)
    lua.globals().E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
    # Gate G1 invariant: still NO session and NO rows under Group Loot.
    check(ev(lua, "function(ns) return #ns.loot.sessions() end", ns) == 0, label, "R34 no session started under group loot")
    # Raid members loot 3 items under group loot, and RL loots 1 item himself after everyone passes.
    ev(lua, """function()
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lSulf = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r"
      local lBind = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r"
      local lBelt = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r"
      E2E_FIRE("CHAT_MSG_LOOT", "Testaxe receives loot: " .. lCape .. ".")
      E2E_FIRE("CHAT_MSG_LOOT", "Testaxe receives loot: " .. lBind .. ".")
      E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: " .. lSulf .. ".")
      E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. lBelt .. ".")
      E2E_BAGS[0][5] = { itemID = 19137, hyperlink = lBelt, stackCount = 1, isLocked = false }
    end""")
    # Trade 1 (still under Group Loot): Testaxe trades Cape (BoP) + Bindings (BoE) + an unrelated BoE Ring (did NOT drop!) + Potion (junk/consumable).
    ev(lua, """function()
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lBind = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r"
      local lUnrel = "|cffa335ee|Hitem:19991::::::::60:::::|h[Unrelated BoE Ring]|h|r"
      local lPot = "|cffffffff|Hitem:13444::::::::60:::::|h[Major Mana Potion]|h|r"
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = {
        [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 },
        [2] = { link = lBind, name = "Arcanist Bindings", icon = 132609, quality = 4 },
        [3] = { link = lUnrel, name = "Unrelated BoE Ring", icon = 133345, quality = 4 },
        [4] = { link = lPot, name = "Major Mana Potion", icon = 134856, quality = 1 },
      }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_BAGS[0][6] = { itemID = 17107, hyperlink = lCape, stackCount = 1, isLocked = false }
      E2E_BAGS[0][7] = { itemID = 16799, hyperlink = lBind, stackCount = 1, isLocked = false }
      E2E_BAGS[0][8] = { itemID = 19991, hyperlink = lUnrel, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_CLOSED")
    end""")
    # Trade 2 (cancelled!): Testblade puts Sulfuras in trade then cancels -> must NOT be offered yet!
    ev(lua, """function()
      local lSulf = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r"
      E2E_NPC_NAME = "Testblade"
      E2E_TARGET_TRADE = { [1] = { link = lSulf, name = "Sulfuras, Hand of Ragnaros", icon = 133053, quality = 5 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_REQUEST_CANCEL")
      E2E_FIRE("TRADE_CLOSED")
    end""")
    rec_pre = L(ev(lua, "function(ns) return ns.loot.recoverableBagItems() end", ns))
    check({x["itemId"] for x in rec_pre} == {F.CAPE, F.BINDINGS, 19137},
          label, "R34 before ML switch: offers Cape, Bindings, Belt; excludes unrelated BoE, old BoP, consumables & cancelled trade", rec_pre)
    # Still under Group Loot: queueAllBagItems is refused cleanly (no-master) and creates no session.
    q_refused = list(ev(lua, "function(ns) return ns.loot.queueAllBagItems() end", ns))
    check(q_refused == [0, "no-master"] and ev(lua, "function(ns) return #ns.loot.sessions() end", ns) == 0,
          label, "R34 cannot queue before switching to Master Loot", q_refused)

    # Trade 3 (completed via UI_INFO_MESSAGE): Testblade completes trading Sulfuras to RL.
    ev(lua, """function()
      local lSulf = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r"
      E2E_NPC_NAME = "Testblade"
      E2E_TARGET_TRADE = { [1] = { link = lSulf, name = "Sulfuras, Hand of Ragnaros", icon = 133053, quality = 5 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][9] = { itemID = 17182, hyperlink = lSulf, stackCount = 1, isLocked = false }
      E2E_FIRE("UI_INFO_MESSAGE", 0, "Trade complete.")
      E2E_FIRE("TRADE_CLOSED")
    end""")
    # Now RL switches to Master Loot!
    seq_before = ev(lua, "function(ns) return ns.loot.bagRecoverSeq() end", ns)
    F.set_raid(lua, ml=True)
    ev(lua, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    seq_after = ev(lua, "function(ns) return ns.loot.bagRecoverSeq() end", ns)
    check(seq_after > seq_before, label, "R34 switching to ML bumps bagRecoverSeq when boss items are in bags", seq_before, seq_after)
    rec_ready = L(ev(lua, "function(ns) return ns.loot.recoverableBagItems() end", ns))
    check({x["itemId"] for x in rec_ready} == {F.CAPE, F.BINDINGS, 19137, F.SULFURAS},
          label, "R34 all 4 Onyxia items offered after switching to ML", rec_ready)
    check(all(x["boss"] == "Onyxia" and x["enc"] == 1084 for x in rec_ready),
          label, "R34 all 4 items attributed to Onyxia (enc 1084)", rec_ready)

    # Queue all 4 items ("Loot all to myself" equivalent).
    added_n = ev(lua, "function(ns) return (ns.loot.queueAllBagItems()) end", ns)
    check(added_n == 4, label, "R34 queueAllBagItems queues all 4 items", added_n)
    # Re-checking recoverableBagItems or calling queueAllBagItems again adds 0 (no double recording!).
    check(len(L(ev(lua, "function(ns) return ns.loot.recoverableBagItems() end", ns))) == 0,
          label, "R34 recoverableBagItems empty after queueing")
    check(ev(lua, "function(ns) return (ns.loot.queueAllBagItems()) end", ns) == 0,
          label, "R34 second queueAllBagItems adds 0")

    # Verify session, boss count, rows, and bagQueue entries match "Loot all to myself".
    sess_info = list(ev(lua, """function(ns)
      local s = ns.loot.current()
      return s ~= nil, s and s.instance, s and s.group, s and s.event, s and s.bosses, s and #s.rows
    end""", ns))
    check(sess_info == [True, "Onyxia's Lair", 1, "ev-ony", 1, 4],
          label, "R34 session has exact Onyxia raid attribution and 4 rows", sess_info)
    pend = L(ev(lua, "function(ns) return ns.loot.bagQueue('pending') end", ns))
    check(len(pend) == 4 and all(e["bossName"] == "Onyxia" and e["state"] == "pending" for e in pend),
          label, "R34 4 pending bagQueue entries created", pend)
    by_item = {e["itemId"]: e["rowKey"] for e in pend}
    # Late CHAT_MSG_LOOT must not overwrite winner or duplicate rows.
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: |cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r.")
    r_belt_pre = row(lua, ns, by_item[19137])
    check(r_belt_pre.get("winner") is None and r_belt_pre.get("inBags") is True
          and ev(lua, "function(ns) return #ns.loot.current().rows end", ns) == 4,
          label, "R34 late CHAT_MSG_LOOT does not overwrite or duplicate", r_belt_pre)

    # Full distribution: wishlist roll, council, bank, MS/OS roll -> Ready to trade -> auto-trade -> markReady upload!
    ev(lua, "function(ns, k) ns.ml.rankStart(k) end", ns, by_item[F.CAPE])
    sys_roll(lua, "Testaxe", 88)
    sys_roll(lua, "Testblade", 33)
    sys_roll(lua, "Testwin", 12)
    sys_roll(lua, "Teststab", 10)
    ev(lua, "function(ns, k) ns.ml.council(k, 'Testaxe') end", ns, by_item[F.SULFURAS])
    ev(lua, "function(ns, k) ns.ml.bank(k) end", ns, by_item[F.BINDINGS])
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, by_item[19137])
    sys_roll(lua, "Testblade", 77)
    lua.globals().E2E_ADVANCE(31)

    groups = L(ev(lua, "function(ns) return ns.loot.readyToTradeGroups() end", ns))
    check(len(groups) == 3 and {g["recipientName"] for g in groups} == {"Testaxe", "Testtide", "Testblade"},
          label, "R34 all 4 items decided and grouped in Ready to trade", groups)
    # Auto-trade Testaxe's 2 items (Cape + Sulfuras).
    ev(lua, """function()
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = {}
      E2E_TRADE_SLOTS = {}
      E2E_CLICKS = {}
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_BAGS[0][6] = nil
      E2E_BAGS[0][9] = nil
      E2E_FIRE("TRADE_CLOSED")
    end""")
    check(len(L(lua.globals().E2E_CLICKS)) == 2, label, "R34 auto-slotted 2 items for Testaxe")
    rem_dec = L(ev(lua, "function(ns) return ns.loot.bagQueue('decided') end", ns))
    check(len(rem_dec) == 2 and {e["recipientName"] for e in rem_dec} == {"Testtide", "Testblade"},
          label, "R34 completed trade clears Testaxe items from queue", rem_dec)
    # Site upload (markReady -> loot v2 payload).
    check(ev(lua, "function(ns) return ns.loot.markReady() end", ns) is True, label, "R34 markReady succeeds")
    payload = L(ev(lua, """function(ns)
      local e = GuildaddonDB.outbox["loot:" .. ns.loot.current().id]
      local ty, v, env = ns.decodeString(e.s)
      return { ty = ty, v = v, p = env.p }
    end""", ns))
    check(payload["ty"] == "loot" and payload["v"] == 2 and payload["p"]["group"] == 1
          and payload["p"]["event"] == "ev-ony" and len(payload["p"]["items"]) == 4
          and all(it["boss"] == "Onyxia" and it["enc"] == 1084 for it in payload["p"]["items"]),
          label, "R34 uploaded loot v2 payload matches normal ML upload", payload)

    # --- 2. Switch to ML BEFORE trades + BoP traded without CHAT_MSG_LOOT + delayed BAG_UPDATE_DELAYED race ---
    lua2, ns2 = setup_onyxia_group_loot()
    lua2.globals().E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
    # Switch to ML first.
    F.set_raid(lua2, ml=True)
    ev(lua2, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    # Raid member trades BoP Onslaught Girdle (19137) WITHOUT prior CHAT_MSG_LOOT; bags update AFTER UI_INFO_MESSAGE.
    seq2_pre = ev(lua2, "function(ns) return ns.loot.bagRecoverSeq() end", ns2)
    ev(lua2, """function()
      local lBelt = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r"
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = { [1] = { link = lBelt, name = "Onslaught Girdle", icon = 132506, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_FIRE("UI_INFO_MESSAGE", 0, "Trade complete.")
      E2E_FIRE("TRADE_CLOSED")
    end""")
    # Bag hasn't updated yet -> 0 recoverable.
    check(len(L(ev(lua2, "function(ns) return ns.loot.recoverableBagItems() end", ns2))) == 0,
          label, "R34 item not offered until present in bags")
    # 50ms later BAG_UPDATE_DELAYED delivers the bag slot -> recoverable and bagRecoverSeq bumps!
    ev(lua2, """function()
      E2E_BAGS[0][1] = { itemID = 19137, hyperlink = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r", stackCount = 1, isLocked = false }
      E2E_FIRE("BAG_UPDATE_DELAYED")
    end""")
    rec2 = L(ev(lua2, "function(ns) return ns.loot.recoverableBagItems() end", ns2))
    seq2_post = ev(lua2, "function(ns) return ns.loot.bagRecoverSeq() end", ns2)
    check(len(rec2) == 1 and rec2[0]["itemId"] == 19137 and rec2[0]["tradedFrom"] == "Testaxe" and seq2_post > seq2_pre,
          label, "R34 BoP traded after ML switch detected on BAG_UPDATE_DELAYED", rec2, seq2_pre, seq2_post)
    # Trade from a non-raid outsider must NOT be offered.
    ev(lua2, """function()
      local lBand = "|cffa335ee|Hitem:19138::::::::60:::::|h[Band of Sulfuras]|h|r"
      E2E_NPC_NAME = "Outsider"
      E2E_TARGET_TRADE = { [1] = { link = lBand, name = "Band of Sulfuras", icon = 133345, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][2] = { itemID = 19138, hyperlink = lBand, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""")
    rec2b = L(ev(lua2, "function(ns) return ns.loot.recoverableBagItems() end", ns2))
    check([x["itemId"] for x in rec2b] == [19137], label, "R34 trade from non-raid player ignored", rec2b)

    # --- 3. BoP 2-hour trade window expiry (timestamp + tooltip) and live BIND_TRADE_TIME_REMAINING fallback ---
    lua3, ns3 = setup_onyxia_group_loot()
    lua3.globals().E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
    F.set_raid(lua3, ml=True)
    ev(lua3, """function()
      E2E_ML_RAID = nil
      E2E_FIRE("PARTY_LOOT_METHOD_CHANGED")
      local lBelt = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r"
      local lBand = "|cffa335ee|Hitem:19138::::::::60:::::|h[Band of Sulfuras]|h|r"
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = { [1] = { link = lBelt, name = "Onslaught Girdle", icon = 132506, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][1] = { itemID = 19137, hyperlink = lBelt, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
      -- Slot 2: BoP item already in bags with live BIND_TRADE_TIME_REMAINING tooltip (no chat/trade event!)
      E2E_BAGS[0][2] = { itemID = 19138, hyperlink = lBand, stackCount = 1, isLocked = false }
      E2E_BAG_TOOLTIPS["0:2"] = {
        "Band of Sulfuras",
        "Binds when picked up",
        "You may trade this item with players that were also eligible to loot this item for the next 1 hr 45 min.",
      }
      -- Slot 3: Permanently bound BoP item with full tooltip and NO trade timer line -> must NOT be offered.
      E2E_BAGS[0][3] = { itemID = 19992, hyperlink = "|cffa335ee|Hitem:19992::::::::60:::::|h[Old Personal BoP Helm]|h|r", stackCount = 1, isLocked = false }
      E2E_BAG_TOOLTIPS["0:3"] = { "Old Personal BoP Helm", "Binds when picked up", "Head" }
    end""")
    rec3 = L(ev(lua3, "function(ns) return ns.loot.recoverableBagItems() end", ns3))
    check({x["itemId"] for x in rec3} == {19137, 19138}, label, "R34 live BIND_TRADE_TIME_REMAINING fallback works and excludes old BoP", rec3)
    band_c = [x for x in rec3 if x["itemId"] == 19138][0]
    check(band_c["timeLeft"] == 6300 and band_c["timeLeftText"] == "1h 45m",
          label, "R34 parses exact remaining trade time from bag tooltip", band_c)
    # Full bag tooltip loses trade timer line on slot 1 -> slot 1 is expired and no longer offered!
    ev(lua3, """function()
      E2E_BAG_TOOLTIPS["0:1"] = { "Onslaught Girdle", "Binds when picked up", "Waist" }
    end""")
    rec3_tip_exp = L(ev(lua3, "function(ns) return ns.loot.recoverableBagItems() end", ns3))
    check([x["itemId"] for x in rec3_tip_exp] == [19138],
          label, "R34 BoP item whose bag tooltip has no trade timer is excluded", rec3_tip_exp)
    # Timestamp expiry (> 2 hours after kill): nothing offered!
    ev(lua3, """function() E2E_BAG_TOOLTIPS["0:1"] = nil E2E_BAG_TOOLTIPS["0:2"] = nil end""")
    lua3.globals().E2E_ADVANCE(7205)
    check(len(L(ev(lua3, "function(ns) return ns.loot.recoverableBagItems() end", ns3))) == 0,
          label, "R34 BoP items older than 2 hours are expired and not offered")

    # --- 4. No double recording: reclaim auto-captured row from member who looted it, and skip already-decided items ---
    lua4, ns4 = setup_onyxia_group_loot()
    F.set_raid(lua4, ml=True)
    ev(lua4, """function(ns)
      E2E_ML_RAID = nil
      E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lSulf = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r"
      E2E_LOOT = {
        { item = 17107, name = "Dragon's Blood Cape", quality = 4, icon = 133767, link = lCape },
        { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053, link = lSulf },
      }
      E2E_FIRE("LOOT_OPENED")
      -- Cape was auto-recorded as received by Testaxe with NO ML decision; Sulfuras was explicitly decided via Council.
      local s = ns.loot.current()
      ns.ml.council(s.rows[2].k, "Testblade")
      E2E_FIRE("CHAT_MSG_LOOT", "Testaxe receives loot: " .. lCape .. ".")
      E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: " .. lSulf .. ".")
      E2E_FIRE("LOOT_CLOSED")
      -- Testaxe trades Cape back to ML -> should reclaim the existing row instead of double recording!
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = { [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][1] = { itemID = 17107, hyperlink = lCape, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
      -- Testblade trades already-decided Sulfuras -> must NOT be offered as unqueued drop!
      E2E_NPC_NAME = "Testblade"
      E2E_TARGET_TRADE = { [1] = { link = lSulf, name = "Sulfuras, Hand of Ragnaros", icon = 133053, quality = 5 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][2] = { itemID = 17182, hyperlink = lSulf, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""", ns4)
    rec4 = L(ev(lua4, "function(ns) return ns.loot.recoverableBagItems() end", ns4))
    check(len(rec4) == 1 and rec4[0]["itemId"] == F.CAPE,
          label, "R34 offers undecided auto-captured item for reclaim and excludes already-decided item", rec4)
    ev(lua4, "function(ns) assert(ns.loot.queueAllBagItems() == 1) end", ns4)
    rows4 = L(ev(lua4, """function(ns)
      local out = {}
      for _, r in ipairs(ns.loot.current().rows) do
        out[#out + 1] = { item = r.item, winner = r.winner, decision = r.decision, inBags = r.inBags }
      end
      return out
    end""", ns4))
    check(len(rows4) == 2 and rows4[0]["item"] == F.CAPE and rows4[0].get("winner") is None and rows4[0].get("inBags") is True
          and rows4[1]["item"] == F.SULFURAS and rows4[1].get("decision") == "council",
          label, "R34 reclaims existing row without double recording", rows4)

    # Dismissing a candidate stops offering it.
    lua5, ns5 = setup_onyxia_group_loot()
    lua5.globals().E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
    ev(lua5, """function()
      local lBelt = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r"
      E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. lBelt .. ".")
      E2E_BAGS[0][1] = { itemID = 19137, hyperlink = lBelt, stackCount = 1, isLocked = false }
    end""")
    rec5 = L(ev(lua5, "function(ns) return ns.loot.recoverableBagItems() end", ns5))
    check(len(rec5) == 1, label, "R34 dismiss setup")
    check(ev(lua5, "function(ns, id) return ns.loot.dismissBagCandidate(id) end", ns5, rec5[0]["id"]) is True,
          label, "R34 dismissBagCandidate returns true")
    check(len(L(ev(lua5, "function(ns) return ns.loot.recoverableBagItems() end", ns5))) == 0,
          label, "R34 dismissed candidate no longer offered")


def r35_zone_in_group_loot_switch_ml_wishlists(label):
    """Zone in under Group Loot -> switch to Master Loot: initializes/resumes session, requests missing wishlists from relay,
    refreshes open bag queue on feed arrival, and ranks traded boss items via wishlists."""
    t_now = F.T_LOOT
    t_feed = t_now - 3 * F.HOUR
    ony_raids = [{
        "group": 1,
        "name": "Raid Night",
        "instance": "Onyxia's Lair",
        "size": 40,
        "mode": "open",
        "kind": "one_off",
        "oneOff": None,
        "nights": [],
        "next": [{
            "event": "ev-ony",
            "start": t_now - 1800,
            "end": t_now + 7200,
            "cancelled": False,
        }],
        "counts": {},
    }]

    def setup_bags_and_trade(lua):
        ev(lua, """function()
          E2E_ITEMS = {
            [17107] = { "Dragon's Blood Cape", 4, 133767, 1 },
          }
          E2E_BAGS = { [0] = {} }
          E2E_TARGET_TRADE = {}
          E2E_NPC_NAME = nil
          E2E_CHAT = {}
          SendChatMessage = function(m, ch) E2E_CHAT[#E2E_CHAT + 1] = ch .. "|" .. m end
          C_Container = {
            GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
            GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
            GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
          }
          GetTradeTargetItemLink = function(s) return E2E_TARGET_TRADE[s] and E2E_TARGET_TRADE[s].link end
          GetTradeTargetItemInfo = function(s)
            local x = E2E_TARGET_TRADE[s]
            if x then return x.name, x.icon, x.qty or 1, x.quality end
          end
          local origUnitName = UnitName
          UnitName = function(u)
            if u == "npc" then return E2E_NPC_NAME end
            return origUnitName(u)
          end
        end""")

    # 1. Zone into Onyxia under Group Loot (with wishlists in feed) -> kill Onyxia -> trade Cape -> switch to Master Loot:
    #    session initializes immediately on PARTY_LOOT_METHOD_CHANGED, wishlists work for traded bag item.
    secs_full = [
        F.section("chars", "guild", t_feed, F.guild_chars()),
        F.section("raids", "guild", t_feed, {"raids": ony_raids}),
        F.section("wishlists", "guild", t_feed, F.wishlists()),
    ]
    lua, ns = harness.new(label, t0=t_now, feed_lua=F.golden.feed_lua(F.signing.feed(secs_full, t_feed)), strict=True)
    F.set_raid(lua, ml=False)
    ev(lua, 'function() E2E_LOOT_METHOD = "group" E2E_ML_PARTY = nil E2E_ML_RAID = nil E2E_LEADER = true end')
    harness.enter_raid(lua, "Onyxia's Lair", 249)
    harness.login(lua)
    ev(lua, "function(ns) ns.feed.verifyNow() end", ns)
    setup_bags_and_trade(lua)

    # Kill Onyxia and receive traded Cape under Group Loot -> still no session yet.
    ev(lua, """function()
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      E2E_FIRE("ENCOUNTER_START", 1084, "Onyxia", 1, 40)
      E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
      E2E_FIRE("CHAT_MSG_LOOT", "Testaxe receives loot: " .. lCape .. ".")
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = { [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][1] = { itemID = 17107, hyperlink = lCape, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""")
    check(ev(lua, "function(ns) return ns.loot.current() end", ns) is None, label, "R35 no session under group loot")

    # Switch to Master Loot: session initializes IMMEDIATELY (before clicking Add!) and wishlists are ready.
    F.set_raid(lua, ml=True)
    ev(lua, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    init_state = list(ev(lua, """function(ns)
      local s = ns.loot.current()
      return s ~= nil, ns.loot.isRecording(s), s and s.instance, s and s.group, s and s.event,
        s and s.bosses, ns.ml.group(), ns.ml.wishlists() ~= nil
    end""", ns))
    check(init_state == [True, True, "Onyxia's Lair", 1, "ev-ony", 1, 1, True],
          label, "R35 switching to ML immediately initializes session and wishlists", init_state)

    # Queue the traded bag item and run wishlist rank roll.
    check(ev(lua, "function(ns) return (ns.loot.queueAllBagItems()) end", ns) == 1, label, "R35 queued traded Cape")
    k_cape = ev(lua, "function(ns) return ns.loot.bagQueue('pending')[1].rowKey end", ns)
    st_cape = L(ev(lua, """function(ns, k)
      local st = ns.ml.state(k)
      return { data = st.data, topRank = st.top and st.top.rank, topCount = st.top and #st.top.raiders, group = st.group }
    end""", ns, k_cape))
    check(st_cape["data"] is True and st_cape["topRank"] == 1 and st_cape["topCount"] >= 3 and st_cape["group"] == 1,
          label, "R35 queued bag item has full wishlist state", st_cape)
    ev(lua, "function(ns, k) assert(ns.ml.rankStart(k)) end", ns, k_cape)
    sys_roll(lua, "Testaxe", 95)
    sys_roll(lua, "Testblade", 41)
    sys_roll(lua, "Testwin", 20)
    sys_roll(lua, "Teststab", 10)
    r_cape = row(lua, ns, k_cape)
    check(r_cape["decision"] == "rank-roll" and r_cape["wname"] == "Testaxe" and r_cape["roll"] == 95,
          label, "R35 wishlist rank roll succeeds for traded bag item", r_cape)

    # 2. Paused tonight session when zoning in under Group Loot resumes immediately on PARTY_LOOT_METHOD_CHANGED.
    ev(lua, 'function() E2E_LOOT_METHOD = "group" E2E_ML_PARTY = nil E2E_ML_RAID = nil end')
    harness.zone_change(lua)
    check(ev(lua, "function(ns) return ns.loot.isRecording() end", ns) is False,
          label, "R35 zone-in under group loot pauses tonight session")
    F.set_raid(lua, ml=True)
    ev(lua, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    check(ev(lua, "function(ns) return ns.loot.isRecording() end", ns) is True,
          label, "R35 PARTY_LOOT_METHOD_CHANGED resumes paused tonight session via syncPlace")

    # 3. Non-uploader RL zones in under Group Loot WITHOUT wishlists (even after a dropped earlier relay request):
    #    switching to ML requests wishlists from relay, populates ml.wishlists(), and auto-redraws open bagPopup!
    secs_no_wl = [
        F.section("chars", "guild", t_feed, F.guild_chars()),
        F.section("raids", "guild", t_feed, {"raids": ony_raids}),
    ]
    # Peer A: runs uploader (fetched just before login) and has wishlists!
    lua_a, ns_a = harness.new(label, t0=t_now, guid="Player-4395-0ABCD042",
                              feed_lua=F.golden.feed_lua(F.signing.feed(secs_full, t_now - 60), fetched=t_now - 60), strict=True)
    ev(lua_a, 'function() E2E_NAME = "Testtide" UnitFullName = function() return "Testtide", "Testrealm" end end')
    harness.login(lua_a)
    ev(lua_a, "function(ns) ns.feed.verifyNow() end", ns_a)

    # Peer B (RL): NO local uploader (stale Feed.lua from >20m ago without wishlists).
    lua_b, ns_b = harness.new(label, t0=t_now,
                              feed_lua=F.golden.feed_lua(F.signing.feed(secs_no_wl, t_feed), fetched=t_now - 3600), strict=True)
    F.set_raid(lua_b, ml=False)
    ev(lua_b, 'function() E2E_LOOT_METHOD = "group" E2E_ML_PARTY = nil E2E_ML_RAID = nil E2E_LEADER = true end')
    harness.enter_raid(lua_b, "Onyxia's Lair", 249)
    harness.login(lua_b)
    ev(lua_b, "function(ns) ns.feed.verifyNow() end", ns_b)
    setup_bags_and_trade(lua_b)
    check(ev(lua_b, "function(ns) return ns.feed.uploaderHere(), ns.ml.wishlists() == nil end", ns_b) == (False, True),
          label, "R35 B starts without uploader and without wishlists")

    # Peer A beacons HI; B's initial REQ gets dropped (simulating loading screen / combat loss), pinning asked[A] = rev.
    ev(lua_a, "function(ns) ns.relay.beacon(true) end", ns_a)
    hi_msgs = L(lua_a.globals().E2E_TAKE_SENT())
    for m in hi_msgs:
        lua_b.globals().E2E_DELIVER_HEX(m["prefix"], m["hex"], m["channel"], "Testtide-Testrealm")
    lua_b.globals().E2E_ADVANCE(10)
    dropped_reqs = L(lua_b.globals().E2E_TAKE_SENT())
    check(any(bytes.fromhex(m["hex"]).decode("latin1").startswith("REQ ") for m in dropped_reqs),
          label, "R35 B sent initial REQ (simulated dropped)", dropped_reqs)
    check(ev(lua_b, "function(ns) return ns.ml.wishlists() == nil end", ns_b) is True,
          label, "R35 B still has no wishlists after dropped transfer")

    # Kill Onyxia under group loot and trade Cape to B.
    ev(lua_b, """function()
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
      E2E_FIRE("CHAT_MSG_LOOT", "Testaxe receives loot: " .. lCape .. ".")
      E2E_NPC_NAME = "Testaxe"
      E2E_TARGET_TRADE = { [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 } }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][1] = { itemID = 17107, hyperlink = lCape, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""")

    # B switches to Master Loot -> retries relay request even though earlier REQ for same rev was dropped!
    F.set_raid(lua_b, ml=True)
    ev(lua_b, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    # Queue Cape into bagQueue and open bagPopup while wishlists are still missing -> shows "No wishlist data."
    ev(lua_b, "function(ns) assert(ns.loot.queueAllBagItems() == 1) ns.ui.showBagQueue('decide') end", ns_b)
    no_line_w = ev(lua_b, "function(ns) return ns.ui.bagPopup and ns.ui.bagPopup.c.w.noLine and ns.ui.bagPopup.c.w.noLine:IsShown() end", ns_b)
    check(no_line_w is True, label, "R35 bagPopup shows no-wishlist banner before relay arrives")

    # Advance timers so B sends the retried REQ to A, route REQ -> A -> D chunks -> B, and verify!
    lua_b.globals().E2E_ADVANCE(10)
    retry_msgs = L(lua_b.globals().E2E_TAKE_SENT())
    reqs = [m for m in retry_msgs if bytes.fromhex(m["hex"]).decode("latin1").startswith("REQ ")]
    check(len(reqs) == 1, label, "R35 switching to ML re-requests missing wishlists from relay", retry_msgs)
    for m in reqs:
        lua_a.globals().E2E_DELIVER_HEX(m["prefix"], m["hex"], m["channel"], "Testchar-Testrealm")
    lua_a.globals().E2E_ADVANCE(30)
    chunks = L(lua_a.globals().E2E_TAKE_SENT())
    check(len(chunks) >= 1, label, "R35 relay A sends wishlists chunks")
    for m in chunks:
        lua_b.globals().E2E_DELIVER_HEX(m["prefix"], m["hex"], m["channel"], "Testtide-Testrealm")
    ev(lua_b, "function(ns) ns.feed.verifyNow() end", ns_b)

    # Wishlists are now loaded AND open bagPopup automatically redrew with Rank 1 wishlist UI (noLine hidden, rk1Box shown)!
    refreshed = list(ev(lua_b, """function(ns)
      local w = ns.ui.bagPopup and ns.ui.bagPopup.c.w
      return ns.ml.wishlists() ~= nil,
        (w.noLine == nil or not w.noLine:IsShown()),
        (w.rk1Box ~= nil and w.rk1Box:IsShown())
    end""", ns_b))
    check(refreshed == [True, True, True],
          label, "R35 relayed wishlists auto-refresh open bagPopup with wishlist rank line", refreshed)

    # 4. Uploader PC (uploaderHere() == true) switching to ML without wishlists sends NO relay WHO/REQ traffic.
    lua_u, ns_u = harness.new(label, t0=t_now,
                              feed_lua=F.golden.feed_lua(F.signing.feed(secs_no_wl, t_now - 60), fetched=t_now - 60), strict=True)
    F.set_raid(lua_u, ml=False)
    ev(lua_u, 'function() E2E_LOOT_METHOD = "group" E2E_ML_PARTY = nil E2E_ML_RAID = nil end')
    harness.enter_raid(lua_u, "Onyxia's Lair", 249)
    harness.login(lua_u)
    ev(lua_u, "function(ns) ns.feed.verifyNow() end", ns_u)
    lua_u.globals().E2E_TAKE_SENT()
    F.set_raid(lua_u, ml=True)
    ev(lua_u, 'function() E2E_ML_RAID = nil E2E_FIRE("PARTY_LOOT_METHOD_CHANGED") end')
    lua_u.globals().E2E_ADVANCE(10)
    u_sent = [bytes.fromhex(m["hex"]).decode("latin1") for m in L(lua_u.globals().E2E_TAKE_SENT())]
    check(not any(s == "WHO" or s.startswith("REQ ") for s in u_sent),
          label, "R35 uploader PC never sends relay WHO/REQ on ML switch", u_sent)


def r36_wishlist_confirm(label):
    """BLO-138: Wishlist award confirmation popup, pass cascade, addon-comms tracking, ML override, and scope limits."""
    # 1. Uncontested wishlist rank: player sent a GUILD VER message this raid -> enters confirm instead of awarding immediately.
    lua, ns, ks = rt(label)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    deliver(pre, "VER:0.3.12", "GUILD", "Testspark-Testrealm")
    check(ev(lua, "function(ns) return ns.ml.hasAddon('Testspark') end", ns) is True,
          label, "R36 GUILD VER during raid counts as addon comms seen")
    sent(lua)
    chat(lua)
    k_staff = ks[F.STAFF]
    ok, mode = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k_staff))
    check((ok, mode) == (True, "confirm"), label, "R36 single wishlist rank with addon enters confirm", (ok, mode))
    check(row(lua, ns, k_staff).get("decision") is None, label, "R36 item not awarded yet while awaiting confirm")
    check(chat(lua) == [], label, "R36 no award chat posted before confirm")
    s_msgs = sent(lua)
    mlc = [m for m in s_msgs if m.startswith("RAID|MLC:1:")]
    check(len(mlc) == 1 and ":Testspark:" in mlc[0], label, "R36 MLC sent over RAID for winner", s_msgs)
    st = L(ev(lua, "function(ns, k) return ns.ml.state(k) end", ns, k_staff))
    cid = st["confirm"]["id"]
    check(st["confirm"]["winner"] == "Testspark" and st["confirm"]["rank"] == 1
          and st["confirmOrder"][0]["status"] == "Waiting for answer"
          and st["confirmOrder"][1]["name"] == "Testaxe" and st["confirmOrder"][1]["status"] == "Next if they pass",
          label, "R36 uncontested confirmOrder has waiting winner and next rank", st["confirmOrder"])
    # Spoofed MLCA from someone else is ignored.
    deliver(pre, "MLCA:1:%s:P" % cid, "RAID", "Testaxe-Testrealm")
    check(ev(lua, "function(ns, k) return ns.ml.state(k).confirm ~= nil end", ns, k_staff) is True,
          label, "R36 spoofed MLCA from non-winner ignored")
    # Winner confirms via MLCA:Y -> awards item with BLO-139 shortened wording and sends MLCE.
    sent(lua)
    deliver(pre, "MLCA:1:%s:Y" % cid, "RAID", "Testspark-Testrealm")
    r_staff = row(lua, ns, k_staff)
    check((r_staff["decision"], r_staff["wname"], r_staff["rank"]) == ("rank-roll", "Testspark", 1),
          label, "R36 MLCA:Y awards item", r_staff)
    lines = chat(lua)
    check(len(lines) == 1 and lines[0].endswith(" goes to Testspark (rank 1)."),
          label, "R36 confirm uses shortened rank-only wording", lines)
    check(any(m == "RAID|MLCE:1:%s" % cid for m in sent(lua)), label, "R36 MLCE closes winner popup on confirm")

    # 2. Roll-off winner passes -> next-highest roller at same rank, then 3rd roller, then next rank roll-off, then MS/OS.
    lua, ns, ks = rt(label)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    for who in ("Testaxe", "Testblade", "Testwin", "Testcurse", "Testfrost", "Testknife", "Testspark", "Testhymn"):
        deliver(pre, "MLY:1", "RAID", who + "-Testrealm")
    k_cape = ks[F.CAPE]
    k_staff = ks[F.STAFF]
    # Multiple items can wait for confirm simultaneously without blocking other items.
    ok_s, mode_s = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k_staff))
    check((ok_s, mode_s) == (True, "confirm"), label, "R36 staff enters confirm")
    ok_c, mode_c = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k_cape))
    check((ok_c, mode_c) == (True, "prompt"), label, "R36 pending confirm on another item does not block rankStart", (ok_c, mode_c))
    sys_roll(lua, "Testaxe", 92)
    sys_roll(lua, "Testblade", 74)
    sys_roll(lua, "Testwin", 38)
    # All 3 answered -> rank 1 roll-off finishes -> Testaxe enters confirmation with all 3 rollers + rank 2 in confirmOrder.
    st = L(ev(lua, "function(ns, k) return ns.ml.state(k) end", ns, k_cape))
    check(st["confirm"] is not None and st["confirm"]["winner"] == "Testaxe" and st["confirm"]["roll"] == 92,
          label, "R36 roll-off winner enters confirmation", st["confirm"])
    ord1 = [(x["name"], x.get("roll"), x["status"]) for x in st["confirmOrder"][:4]]
    check(ord1 == [("Testaxe", 92, "Waiting for answer"), ("Testblade", 74, "Next if they pass"),
                   ("Testwin", 38, "3rd roller"), ("Testcurse", None, "Next rank")],
          label, "R36 roll-off confirmOrder matches mockup 2", ord1)
    # Testaxe passes -> 1 short raid chat line, moves to Testblade (74).
    chat(lua)
    deliver(pre, "MLCA:1:%s:P" % st["confirm"]["id"], "RAID", "Testaxe-Testrealm")
    lines = chat(lua)
    check(len(lines) == 1 and "Testaxe passed on " in lines[0] and "[Dragon's Blood Cape]" in lines[0]
          and lines[0].endswith(". Next: Testblade."), label, "R36 pass posts one short raid chat line", lines)
    st2 = L(ev(lua, "function(ns, k) return ns.ml.state(k) end", ns, k_cape))
    check(st2["confirm"]["winner"] == "Testblade" and st2["confirm"]["roll"] == 74 and st2["confirm"]["source"] == "NR",
          label, "R36 pass moves to next-highest roller", st2["confirm"])
    ord2 = [(x["name"], x.get("roll"), x["status"]) for x in st2["confirmOrder"][:4]]
    check(ord2 == [("Testaxe", 92, "Passed"), ("Testblade", 74, "Waiting for answer"),
                   ("Testwin", 38, "Next if they pass"), ("Testcurse", None, "Next rank")],
          label, "R36 confirmOrder after pass matches mockup 3", ord2)
    # ML passes on behalf of Testblade -> moves to Testwin (38); ML passes on behalf of Testwin -> starts rank 2 roll-off (Testcurse & Testfrost)!
    chat(lua)
    ok_p1, m_p1 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_cape))
    check((ok_p1, m_p1) == (True, "confirm") and ev(lua, "function(ns, k) return ns.ml.state(k).confirm.winner end", ns, k_cape) == "Testwin",
          label, "R36 ML Pass for them moves to 3rd roller")
    chat(lua)
    ok_p2, m_p2 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_cape))
    check((ok_p2, m_p2) == (True, "prompt") and prompt(lua, ns)["rank"] == 2,
          label, "R36 last roller at rank 1 passing starts rank 2 roll-off", (ok_p2, m_p2))
    # Staff: Testspark (rank 1) passes -> Testaxe (rank 3) passes -> Testhymn (rank 5, last candidate) passes -> MS/OS!
    chat(lua)
    ok_sp1, m_sp1 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_staff))
    check((ok_sp1, m_sp1) == (True, "confirm") and ev(lua, "function(ns, k) return ns.ml.state(k).confirm.winner end", ns, k_staff) == "Testaxe",
          label, "R36 staff rank 1 pass moves to rank 3 Testaxe")
    chat(lua)
    ok_sp2, m_sp2 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_staff))
    check((ok_sp2, m_sp2) == (True, "confirm") and ev(lua, "function(ns, k) return ns.ml.state(k).confirm.winner end", ns, k_staff) == "Testhymn",
          label, "R36 staff rank 3 pass moves to rank 5 Testhymn")
    chat(lua)
    ok_sp3, m_sp3 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_staff))
    check((ok_sp3, m_sp3) == (True, "msos"), label, "R36 last wishlist candidate passing falls back to MS/OS", (ok_sp3, m_sp3))
    st_staff = L(ev(lua, "function(ns, k) return ns.ml.state(k) end", ns, k_staff))
    check(st_staff["allPassed"] is True and st_staff["msosLocked"] is False,
          label, "R36 after last pass MS/OS is unlocked")

    # 3. Skip confirm and award directly ONLY when player sent NO addon message this raid (both initial and after a pass).
    lua, ns, ks = rt(label)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    deliver = lua.globals().E2E_DELIVER
    # Testspark has addon, Testaxe has NO addon comms this raid!
    deliver(pre, "MLY:1", "RAID", "Testspark-Testrealm")
    k_staff = ks[F.STAFF]
    ok, mode = list(ev(lua, "function(ns, k) return ns.ml.rankStart(k) end", ns, k_staff))
    check((ok, mode) == (True, "confirm"), label, "R36 Testspark with addon gets confirm")
    chat(lua)
    ok2, mode2 = list(ev(lua, "function(ns, k) return ns.ml.confirmPass(k) end", ns, k_staff))
    check((ok2, mode2) == (True, "single"), label, "R36 pass to no-addon player awards directly", (ok2, mode2))
    r_s = row(lua, ns, k_staff)
    check((r_s["decision"], r_s["wname"], r_s["directNoAddon"], r_s["directPassedFrom"], r_s["directPassedRank"])
          == ("rank-roll", "Testaxe", True, "Testspark", 1),
          label, "R36 direct award after pass records directNoAddon and prev pass metadata", r_s)
    lines = chat(lua)
    check(len(lines) == 2 and "Testspark passed on " in lines[0] and lines[0].endswith(". Next: Testaxe.")
          and lines[1].endswith(" goes to Testaxe (rank 3)."),
          label, "R36 pass to no-addon posts pass line then rank award line", lines)
    # Leaving raid clears seen addon comms so a new raid starts fresh.
    ev(lua, "function() E2E_RAID = nil E2E_PARTY = nil E2E_FIRE('GROUP_ROSTER_UPDATE') end")
    check(ev(lua, "function(ns) return ns.ml.hasAddon('Testspark') end", ns) is False,
          label, "R36 leaving raid clears seen addon comms")

    # 4. Raider side: receives MLC from ML (ignores spoofed non-ML), no timer, answers Want it / Pass, closes on MLCE.
    lua_r, ns_r = F._ml_rt(label, ml=False)
    pre_r = ev(lua_r, "function(ns) return ns.prefix end", ns_r)
    # Non-ML MLC is ignored
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:bad001:%d:1:92:R:Testchar::0::R:Testblade:ROGUE:74:B" % F.CAPE, "RAID", "Testaxe-Testrealm")
    check(ev(lua_r, "function(ns) return ns.ml.myConfirm() end", ns_r) is None,
          label, "R36 MLC from non-ML ignored")
    # Valid MLC from ML (Testwin is ML in ml=False)
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:c0ffee:%d:1:92:R:Testchar::0::R:Testblade:ROGUE:74:B" % F.CAPE, "RAID", "Testwin-Testrealm")
    mine = L(ev(lua_r, "function(ns) return ns.ml.myConfirm() end", ns_r))
    check(mine is not None and mine["id"] == "c0ffee" and mine["rank"] == 1 and mine["roll"] == 92 and mine.get("endsAt") is None,
          label, "R36 raider receives MLC with no timer", mine)
    # Advancing clock by 10 minutes does NOT expire confirmation (no timer!)
    lua_r.globals().E2E_ADVANCE(600)
    check(ev(lua_r, "function(ns) return ns.ml.myConfirm() ~= nil end", ns_r) is True,
          label, "R36 confirmation has no timer and never auto-expires")
    sent(lua_r)
    ev(lua_r, "function(ns) ns.ml.answerConfirm('c0ffee', 'want') end", ns_r)
    check(sent(lua_r) == ["RAID|MLCA:1:c0ffee:Y"], label, "R36 answerConfirm want sends MLCA:Y")
    check(ev(lua_r, "function(ns) return ns.ml.myConfirm() end", ns_r) is None, label, "R36 answered confirm dismissed")
    # MLCE closes an open confirmation immediately
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:d00d01:%d:3:0:S:Testchar::0::K:Testaxe:WARRIOR:6:B" % F.STAFF, "RAID", "Testwin-Testrealm")
    check(ev(lua_r, "function(ns) return ns.ml.myConfirm() ~= nil end", ns_r) is True, label, "R36 second MLC opened")
    lua_r.globals().E2E_DELIVER(pre_r, "MLCE:1:d00d01", "RAID", "Testwin-Testrealm")
    check(ev(lua_r, "function(ns) return ns.ml.myConfirm() end", ns_r) is None, label, "R36 MLCE closes open confirmation")

    # 5. Scope check: MS/OS rolls, MS/OS tie rolls, council, bank, and disenchant NEVER trigger wishlist confirmation.
    lua, ns, ks = rt(label)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    for who in ("Testtotem", "Testmend", "Testwin"):
        lua.globals().E2E_DELIVER(pre, "MLY:1", "RAID", who + "-Testrealm")
    k_bind = ks[F.BINDINGS]
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_bind)
    sys_roll(lua, "Testtotem", 88, 100)
    lua.globals().E2E_ADVANCE(31)
    check(ev(lua, "function(ns, k) return ns.ml.state(k).confirm end", ns, k_bind) is None
          and row(lua, ns, k_bind)["decision"] == "ms-roll",
          label, "R36 MS/OS roll awards directly without wishlist confirmation")
    k_sulf = ks[F.SULFURAS]
    ev(lua, "function(ns, k) ns.ml.council(k, 'Testwin') end", ns, k_sulf)
    check(ev(lua, "function(ns, k) return ns.ml.state(k).confirm end", ns, k_sulf) is None
          and row(lua, ns, k_sulf)["decision"] == "council",
          label, "R36 council award never triggers wishlist confirmation")


TESTS = [r1_line, r2_single, r3_tie, r4_pass, r5_override, r6_msos, r7_council, r8_priority, r9_bank, r10_popup_only_ml,
         r11_comms, r12_roll_time, r13_loot_v2, r14_relay, r15_review, r16_settings,
         r17_skip_order, r18_loot_review_ml, r19_guild_eligibility, r20_forever_loot_method,
         r21_forever_surnames, r22_bind_types, r23_dismiss_prompt_on_answer,
         r24_loot_to_self_and_all, r25_bag_queue_persistence_and_bop, r26_in_bag_decisions_and_grouping,
         r27_auto_trade_slotting_and_completion, r28_space_names_and_self_loot_races,
         r29_in_bag_msos_award_and_recipes, r30_in_bag_timer_expiry,
         r31_msos_surname_trade_and_reconcile, r32_msos_popup_delivery_and_timer_stop,
         r33_skip_unusable_rolls, r33_change_decided_before_given, r33_announce_single_and_early_close,
         r34_traded_boss_loot_queue, r35_zone_in_group_loot_switch_ml_wishlists, r36_wishlist_confirm]


def main():
    failed = []
    for label in ("luajit", "lua51"):
        for t in TESTS:
            try:
                t(label)
            except Exception as e:  # noqa: BLE001
                import traceback
                failed.append("%s %s: %s\n%s" % (label, t.__name__, e, traceback.format_exc(limit=3)))
    for f in failed:
        print("FAIL", f)
    if failed:
        raise AssertionError("%d master-loot test(s) failed" % len(failed))
    print("master-loot tests passed (%d x 2 runtimes)" % len(TESTS))


if __name__ == "__main__":
    main()
