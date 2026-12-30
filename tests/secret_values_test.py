"""Secret values on the WoW Forever / Midnight client (issecretvalue / canaccessvalue).

S1  ENCOUNTER_END with a secret target GUID and name (Ian, Dec 14, 2026: Loot.lua "attempt to index local 'tn' (a secret
    string value)", 8 times): no error, the boss kill counts, the session starts in the raid instance.
S2  LOOT_OPENED with a secret GetLootSourceInfo GUID and secret target GUID/name: no error, the drop is recorded and named
    after the boss from ENCOUNTER_END.
S3  Secret chat messages (CHAT_MSG_LOOT / CHAT_MSG_SYSTEM) are ignored without error; usable values behave as before
    (the target GUID is kept as the boss source when the target name matches the encounter).
Runs with the test-raid flag off (release behaviour) and on.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness, golden, signing  # noqa: E402

T_BASE = harness.T0
DUO_GUID = "Player-4395-00000088"
SECRET_GUID = "Creature-0-1-229-1-10435-00000077"
SECRET_NAME = "SecretTargetName"


def check(cond, *what):
    if not cond:
        raise AssertionError(" | ".join(str(w) for w in what))


def make_feed():
    chars = [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE", "level": 60},
             {"guid": DUO_GUID, "name": "DruidDuo", "class": "DRUID", "level": 60}]
    raids = [{"group": 2, "name": "UBRS Tonight", "instance": "Upper Blackrock Spire", "size": 10, "mode": "open",
              "kind": "one_off", "oneOff": None, "nights": [],
              "next": [{"event": "ev-ubrs", "start": T_BASE - 600, "end": T_BASE + 7200, "cancelled": False}], "counts": {}}]
    rosters = [{"group": 2, "members": [{"guid": harness.GUID, "name": "Testchar", "class": "MAGE"},
                                        {"guid": DUO_GUID, "name": "DruidDuo", "class": "DRUID"}]}]
    return golden.feed_lua(signing.feed([
        signing.section("raids", "guild", T_BASE, {"raids": raids}),
        signing.section("rosters", "guild", T_BASE, {"rosters": rosters}),
        signing.section("chars", "guild", T_BASE, {"chars": chars}),
    ]), fetched=T_BASE)


# Marks strings secret and makes indexing / length / concat of a secret string raise, as the client does for tainted code.
SECRETS = r'''
E2E_SECRETS = {}
function E2E_SECRET(s) E2E_SECRETS[s] = true return s end
local function isSecret(v) return type(v) == "string" and E2E_SECRETS[v] == true end
issecretvalue = function(v) return isSecret(v) end
canaccessvalue = function(v) return not isSecret(v) end
local mt = getmetatable("")
local lib = mt.__index
mt.__index = function(s, k)
  if isSecret(s) then error("attempt to index a secret string value, while execution tainted by 'SomeAddon'", 2) end
  return lib[k]
end
local oldlen, oldcat = mt.__len, mt.__concat
mt.__len = function(s)
  if isSecret(s) then error("attempt to get length of a secret string value", 2) end
  if oldlen then return oldlen(s) end
  return (#(s .. ""))
end
'''

SETUP = r'''
E2E_RAID = { { 'Testchar', 'MAGE', E2E_GUID, 2, true }, { 'DruidDuo', 'DRUID', '%s', 0, false } }
E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0
GetLootThreshold = function() return 3 end
E2E_INSTANCE = { name = 'Upper Blackrock Spire', typ = 'raid', mapId = 229, max = 10 }
E2E_TARGET_GUID = E2E_SECRET('%s')
E2E_TARGET_NAME = E2E_SECRET('%s')
local og, on_ = UnitGUID, UnitName
UnitGUID = function(u) if u == 'target' then return E2E_TARGET_GUID end return og(u) end
UnitName = function(u) if u == 'target' then return E2E_TARGET_NAME end return on_(u) end
''' % (DUO_GUID, SECRET_GUID, SECRET_NAME)


def setup(label, flag):
    lua, ns = harness.new(label, t0=T_BASE + 60, feed_lua=make_feed(), test_raids=flag)
    harness.login(lua)
    lua.execute(SECRETS)
    lua.eval("function(ns) ns.feed.verifyNow() end")(ns)
    lua.execute(SETUP)
    return lua, ns


def fire(lua, event, *args):
    """Fire an event; return the error text if a handler raised, else None."""
    ok, err = lua.eval("function(e, ...) local ok, err = pcall(E2E_FIRE, e, ...) return ok, err end")(event, *args)
    return None if ok else str(err)


def saved_has_secret(lua):
    return lua.eval(r'''function()
      local seen = {}
      local function walk(v)
        if type(v) == "string" then return E2E_SECRETS[v] == true end
        if type(v) ~= "table" or seen[v] then return false end
        seen[v] = true
        for k, x in pairs(v) do if walk(k) or walk(x) then return true end end
        return false
      end
      return walk(GuildaddonDB)
    end''')()


def s1_encounter_end_secret_target(label, flag):
    lua, ns = setup(label, flag)
    err = fire(lua, "ENCOUNTER_END", 482, "Magistrate Barthilas", 1, 5, 1)
    check(err is None, label, flag, "S1 ENCOUNTER_END raised", err)
    st = list(lua.eval("function(ns) local s = ns.loot.current() return s ~= nil, s and s.instance, s and s.bosses end")(ns))
    check(st == [True, "Upper Blackrock Spire", 1], label, flag, "S1 boss kill counted and session started", st)
    check(not saved_has_secret(lua), label, flag, "S1 secret stored in SavedVariables")
    # A second kill still counts.
    lua.globals().E2E_ADVANCE(60)
    err = fire(lua, "ENCOUNTER_END", 483, "Ramstein the Gorger", 1, 5, 1)
    check(err is None, label, flag, "S1 second ENCOUNTER_END raised", err)
    check(lua.eval("function(ns) return ns.loot.current().bosses end")(ns) == 2, label, flag, "S1 second kill counted")


def s2_loot_open_secret_source(label, flag):
    lua, ns = setup(label, flag)
    check(fire(lua, "ENCOUNTER_END", 482, "Magistrate Barthilas", 1, 5, 1) is None, label, flag, "S2 setup")
    lua.execute("""
      E2E_SECRET_SRC = E2E_SECRET('%s')
      GetLootSourceInfo = function() return E2E_SECRET_SRC end
      E2E_LOOT = { { item = 13359, name = 'Crown of Tyranny', quality = 4, link = '|cffa335ee|Hitem:13359::::::::60:::::|h[Crown of Tyranny]|h|r' } }
    """ % SECRET_GUID)
    err = fire(lua, "LOOT_OPENED")
    check(err is None, label, flag, "S2 LOOT_OPENED raised", err)
    st = list(lua.eval("function(ns) local s = ns.loot.current() return s and #s.rows, s and s.rows[1] and s.rows[1].boss, s and s.rows[1] and s.rows[1].item end")(ns))
    check(st == [1, "Magistrate Barthilas", 13359], label, flag, "S2 loot recorded with ENCOUNTER_END boss name", st)
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    # No loot source at all, secret target: target fallback must not raise either.
    lua.globals().E2E_ADVANCE(5)
    lua.execute("""
      GetLootSourceInfo = nil
      E2E_LOOT = { { item = 13360, name = 'Gift of the Elven Magi', quality = 4, link = '|cffa335ee|Hitem:13360::::::::60:::::|h[Gift of the Elven Magi]|h|r' } }
    """)
    err = fire(lua, "LOOT_OPENED")
    check(err is None, label, flag, "S2 LOOT_OPENED without source raised", err)
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    check(not saved_has_secret(lua), label, flag, "S2 secret stored in SavedVariables")


def s3_secret_chat_and_usable_target(label, flag):
    lua, ns = setup(label, flag)
    check(fire(lua, "ENCOUNTER_END", 482, "Magistrate Barthilas", 1, 5, 1) is None, label, flag, "S3 setup")
    err1 = fire(lua, "CHAT_MSG_LOOT", lua.eval("function() return E2E_SECRET('DruidDuo receives loot: secret.') end")())
    err2 = fire(lua, "CHAT_MSG_SYSTEM", lua.eval("function() return E2E_SECRET('DruidDuo rolls 55 (1-100)') end")())
    check(err1 is None and err2 is None, label, flag, "S3 secret chat raised", err1, err2)
    # Usable target whose name matches the encounter: unchanged behaviour, kill counted.
    lua.globals().E2E_ADVANCE(60)
    lua.execute("E2E_TARGET_GUID = 'Creature-0-1-229-1-10435-00000078' E2E_TARGET_NAME = 'Magistrate Barthilas'")
    err = fire(lua, "ENCOUNTER_END", 482, "Magistrate Barthilas", 1, 5, 1)
    check(err is None, label, flag, "S3 usable ENCOUNTER_END raised", err)
    check(lua.eval("function(ns) return ns.loot.current().bosses end")(ns) == 2, label, flag, "S3 usable kill counted")


def s4_secret_item_tooltip(label, flag):
    lua, ns = setup(label, flag)
    # Load wowui so GameTooltip and Kit item tooltip helpers run with full UI stubs + secret guards.
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wowui.lua"), encoding="utf-8") as fh:
        lua.execute(fh.read())
    res = list(lua.eval(r'''function(ns)
      local sLink = E2E_SECRET("|cffa335ee|Hitem:19137:0:0:0:0:0:0:0:60|h[Secret Belt]|h|r")
      local sName = E2E_SECRET("Secret Belt")
      local origSlotLink = GetLootSlotLink
      GetLootSlotLink = function() return sLink end
      local ok1, err1 = pcall(ns.ui.K.fillItemTooltip, GameTooltip, { slot = 1, link = sLink, item = 19137, name = sName, quality = 4 })
      local lines1 = GameTooltip:NumLines()
      local ok2, err2 = pcall(ns.ui.K.fillItemTooltip, GameTooltip, { link = sLink, name = sName })
      local ok3, err3 = pcall(function()
        local b = CreateFrame("Button", nil, UIParent)
        ns.ui.K.itemTip(b, { link = sLink, item = 19137, name = sName, quality = 4 })
        E2E_ENTER(b)
        E2E_LEAVE(b)
      end)
      GetLootSlotLink = origSlotLink
      return ok1, err1, lines1, ok2, err2, ok3, err3
    end''')(ns))
    check(res[0] is True and res[2] >= 1, label, flag, "S4 secret link/name falls back to numeric item ID cleanly", res)
    check(res[3] is True, label, flag, "S4 all-secret item tooltip does not raise", res)
    check(res[5] is True, label, flag, "S4 K.itemTip hover/leave with secret fields does not raise", res)


def s5_secret_trade_and_bag_recovery(label, flag):
    lua, ns = setup(label, flag)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wowui.lua"), encoding="utf-8") as fh:
        lua.execute(fh.read())
    check(fire(lua, "ENCOUNTER_END", 482, "Magistrate Barthilas", 1, 5, 1) is None, label, flag, "S5 encounter")
    lua.execute(r'''
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 13359, hyperlink = E2E_SECRET("|cffa335ee|Hitem:13359::::::::60:::::|h[Crown of Tyranny]|h|r"), stackCount = 1, isLocked = false },
        },
      }
      E2E_BAG_TOOLTIPS = {
        ["0:1"] = {
          E2E_SECRET("Crown of Tyranny"),
          E2E_SECRET("Binds when picked up"),
          E2E_SECRET("You may trade this item with players that were also eligible to loot this item for the next 1 hr 50 min."),
        },
      }
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
      }
      GetTradeTargetItemLink = function(s) if s == 1 then return E2E_SECRET("|cffa335ee|Hitem:13359::::::::60:::::|h[Crown of Tyranny]|h|r") end end
      GetTradeTargetItemInfo = function(s) if s == 1 then return E2E_SECRET("Crown of Tyranny"), 134400, 1, 4 end end
      local origUnitName = UnitName
      UnitName = function(u) if u == "npc" then return E2E_SECRET("DruidDuo") end return origUnitName(u) end
    ''')
    for ev_name, args in (
        ("TRADE_SHOW", ()),
        ("TRADE_TARGET_ITEM_CHANGED", (1,)),
        ("TRADE_ACCEPT_UPDATE", (1, 1)),
        ("UI_INFO_MESSAGE", (0, "Trade complete.")),
        ("TRADE_CLOSED", ()),
    ):
        err = fire(lua, ev_name, *args)
        check(err is None, label, flag, "S5 " + ev_name + " raised", err)
    ok_rec, err_rec = lua.eval("function(ns) return pcall(ns.loot.recoverableBagItems) end")(ns)
    check(ok_rec is True, label, flag, "S5 recoverableBagItems raised", err_rec)
    check(not saved_has_secret(lua), label, flag, "S5 secret stored in SavedVariables")


def s6_secret_version_audit(label, flag):
    lua, ns = setup(label, flag)
    res = list(lua.eval(r'''function(ns)
      local sPref = E2E_SECRET("SECRET_PREFIX")
      local sMsg = E2E_SECRET("VER:0.9.9")
      local sChan = E2E_SECRET("GUILD")
      local sSender = E2E_SECRET("DruidDuo-Testrealm")
      local sRet = E2E_SECRET("SECRET_RESULT")

      -- Secret values on CHAT_MSG_ADDON (prefix, msg, channel, sender) must not error.
      local ok1, e1 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", sPref, "VER:0.3.9", "GUILD", "DruidDuo-Testrealm")
      local ok2, e2 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, sMsg, "GUILD", "DruidDuo-Testrealm")
      local ok3, e3 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, "VER:0.3.9", sChan, "DruidDuo-Testrealm")
      local ok4, e4 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, "VER:0.3.9", "GUILD", sSender)
      local ok5, e5 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, "VAR:0.3.9", "RAID", sSender)

      -- Secret return value from C_ChatInfo.SendAddonMessage must not error and must report restricted failure.
      local origSend = C_ChatInfo.SendAddonMessage
      C_ChatInfo.SendAddonMessage = function() return sRet end
      local ok6, e6 = pcall(function() ns.versionAudit.startCheck({ force = true }) end)
      local snap = ns.versionAudit.snapshot()
      C_ChatInfo.SendAddonMessage = origSend
      return ok1 and ok2 and ok3 and ok4 and ok5 and ok6, e1 or e2 or e3 or e4 or e5 or e6, snap.sendError and snap.sendError.kind or nil
    end''')(ns))
    check(res[0] is True, label, flag, "S6 secret version audit raised", res)
    check(res[2] == "restricted", label, flag, "S6 secret send result classified as restricted", res)
    check(not saved_has_secret(lua), label, flag, "S6 secret stored in SavedVariables")


def s7_secret_wishlist_confirm_and_raid_loot(label, flag):
    lua, ns = setup(label, flag)
    res = list(lua.eval(r'''function(ns)
      local sName = E2E_SECRET("SECRET_PLAYER_NAME")
      local sMsg = E2E_SECRET("MLC:1:abc123:17107:1:92:R:Testchar::0::M:::0:B")
      local sChan = E2E_SECRET("SECRET_RAID_CHAN")
      local ok1, e1 = pcall(ns.ml.noteAddonSeen, sName, "RAID")
      local ok2, e2 = pcall(ns.ml.hasAddon, sName)
      local ok3, e3 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, sMsg, sChan, sName)
      local ok4, e4 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, "MLCA:1:abc123:Y", "RAID", sName)
      local ok5, e5 = pcall(E2E_FIRE, "CHAT_MSG_ADDON", ns.prefix, "MLCE:1:abc123", "RAID", sName)
      -- Secret UnitName / GetLootMethod during Invite all raid conversion must not error.
      local origUN, origGM = UnitName, GetLootMethod
      UnitName = function(u) if u == "player" then return sName end return origUN(u) end
      GetLootMethod = function() return E2E_SECRET("SECRET_MASTER_METHOD"), nil, nil end
      local ok6, e6 = pcall(E2E_FIRE, "GROUP_ROSTER_UPDATE")
      local ok7, e7 = pcall(E2E_FIRE, "PARTY_LOOT_METHOD_CHANGED")
      UnitName, GetLootMethod = origUN, origGM
      return ok1 and ok2 and ok3 and ok4 and ok5 and ok6 and ok7, e1 or e2 or e3 or e4 or e5 or e6 or e7
    end''')(ns))
    check(res[0] is True, label, flag, "S7 secret wishlist confirm / raid loot raised", res)
    check(not saved_has_secret(lua), label, flag, "S7 secret stored in SavedVariables")


def main():
    for label in ("luajit", "lua51"):
        for flag in (False, True):
            for fn in (s1_encounter_end_secret_target, s2_loot_open_secret_source, s3_secret_chat_and_usable_target,
                       s4_secret_item_tooltip, s5_secret_trade_and_bag_recovery, s6_secret_version_audit,
                       s7_secret_wishlist_confirm_and_raid_loot):
                fn(label, flag)
    print("secret-value tests passed (7 x 2 flags x 2 runtimes)")


if __name__ == "__main__":
    main()
