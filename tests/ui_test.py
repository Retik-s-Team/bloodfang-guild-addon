"""Window behaviour and layout tests (mockup frames a..f1, Settings), under Lua 5.1 and LuaJIT, against the real model.
No pixel tests (AGENTS.md rule 5): every assertion reads the frame tree (tests/wowui.lua) - texts, shown/hidden, sizes,
relative positions, fonts - or the model state a click changed.

    python tests/ui_test.py
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness, ui_fixtures as F  # noqa: E402

LABELS = ("luajit", "lua51")
EPS = 0.51
failures = []


def check(cond, *what):
    if not cond:
        failures.append(" ".join(str(w) for w in what))


def ev(lua, src, *args):
    return lua.eval(src)(*args)


def body(ns, key):
    return ns.ui.canvas.body.w[key]


def over(ns, key):
    return ns.ui.canvas.over.w[key]


def head(ns, key):
    return ns.ui.canvas.head.w[key]


def side(ns, key):
    return ns.ui.canvas.side.w[key]


def foot(ns, key):
    return ns.ui.canvas.foot.w[key]


def panel(ns, key):
    """The loot decision/edit side panel (right of the window, mockup d2)."""
    p = ns.ui.lootPanel
    return p.c.w[key] if p is not None else None


def popw(ns, key):
    return ns.ui.popup.c.w[key]


def promptw(ns, key):
    return ns.ui.rollPrompt.c.w[key]


def rect(lua, o):
    return tuple(lua.globals().E2E_RECT(o))


def rects_overlap(a, b):
    return (a[0] < b[0] + b[2] - 0.5 and b[0] < a[0] + a[2] - 0.5
            and a[1] < b[1] + b[3] - 0.5 and b[1] < a[1] + a[3] - 0.5)


def shown(o):
    return o is not None and bool(o.IsVisible(o))


def text(o):
    return o.GetText(o) if o is not None else None


def click(o):
    o.Click(o)


def errors(ns):
    return list(ns.ui.errors.values())


def win_px(lua, ns):
    return rect(lua, ns.ui.win)


def texts(d):
    return [n.get("text", "") for n in d["nodes"] if n.get("text")]


# ---------------------------------------------------------------- every fixture
# One window size on every page and tab (owner, 2026-12-03). The grip still scales it; pages do not pick a size.
WIN_SIZE = (940, 640)
SIZES = {f: WIN_SIZE for f in (
    "a", "a2", "b1", "b2", "b3", "b4", "b5", "c1", "c2", "c3", "d1", "d2", "d3", "f1", "settings",
    "home-full", "b5-url", "f1-outbox", "f1-log", "ml-d2", "ml-d2-override", "ml-d3", "ml-settings-loot")}


def t_fixtures(label):
    for f in F.FRAMES:
        lua, ns = F.build(label, f)
        d = F.dump_json(lua)
        check(not errors(ns), label, f, "UI errors", errors(ns))
        check(len(d["nodes"]) > 20, label, f, "dump has nodes", len(d["nodes"]))
        check(d["screen"] == {"w": 1920, "h": 1080}, label, f, "screen")
        for n in d["nodes"]:
            inside = n["x"] >= -EPS and n["y"] >= -EPS and n["x"] + n["w"] <= 1920 + EPS and n["y"] + n["h"] <= 1080 + EPS
            check(inside, label, f, "node outside the screen", n["id"], round(n["x"]), round(n["y"]), round(n["w"]), round(n["h"]))
            for k in ("id", "kind", "x", "y", "w", "h", "strata", "level", "order"):
                check(k in n, label, f, "node field", k, n.get("id"))
        orders = [n["order"] for n in d["nodes"]]
        check(orders == sorted(orders), label, f, "nodes in draw order")
        # client fonts only
        for fo in lua.globals().E2E_FONTS().values():
            check(fo.file in ("Fonts\\FRIZQT__.TTF", "Fonts\\ARIALN.TTF"), label, f, "font outside the client", fo.path, fo.file)
        if f in SIZES:
            x, y, w, h = win_px(lua, ns)
            check(abs(w - SIZES[f][0]) < 1 and abs(h - SIZES[f][1]) < 1, label, f, "window size px", w, h, SIZES[f])
            # default place: centred, 20 px above the middle (the mockups' (1080 - h) / 2 - 20)
            check(abs(x - (1920 - w) / 2) < 1 and abs(y - ((1080 - h) / 2 - 20)) < 1, label, f, "window position", x, y)


def t_window_size_stable(label):
    """The main window stays 940x640 on every page and sub-tab (owner, 2026-12-03). A new test; it does not replace t_fixtures."""
    lua, ns = F.build(label, "a")
    x, y, w0, h0 = win_px(lua, ns)
    check(abs(w0 - 940) < 1 and abs(h0 - 640) < 1, label, "home is 940x640", w0, h0)
    sizes = [("home", w0, h0)]

    def visit(tag, fn):
        fn()
        _, _, w, h = win_px(lua, ns)
        sizes.append((tag, w, h))
        check(abs(w - w0) < 1 and abs(h - h0) < 1, label, tag, "window size changed", w, h, w0, h0)

    # nav pages
    for i, (pid, name) in enumerate((
            ("home", "Home"), ("raids", "Raids & Signups"),
            ("loot", "Loot"), ("sync", "Sync"), ("set", "Settings")), start=1):
        visit("nav " + name, lambda i=i: click(side(ns, "nav%d" % i)))
        # every tab on that page
        st = ns.ui.pst[pid] if pid in ns.ui.pst else ns.ui.state(pid)
        page = ns.ui.pages[pid]
        tabs = ev(lua, "function(ns, id) local p = ns.ui.pages[id] return p.tabs and p.tabs(ns.ui.pst[id] or {}) end", ns, pid)
        if tabs:
            n = ev(lua, "function(t) return #t end", tabs)
            for ti in range(1, (n or 0) + 1):
                hit = head(ns, "tab%dHit" % ti)
                if hit is not None:
                    visit("%s tab %d" % (name, ti), lambda hit=hit: click(hit))
    # roster is a sub-view of Raids, with its own tabs
    ev(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    visit("roster", lambda: None)
    tabs = ev(lua, "function(ns) local p = ns.ui.pages.raids return p.tabs and p.tabs(ns.ui.pst.raids or {}) end", ns)
    if tabs:
        n = ev(lua, "function(t) return #t end", tabs)
        for ti in range(1, (n or 0) + 1):
            hit = head(ns, "tab%dHit" % ti)
            if hit is not None:
                visit("roster tab %d" % ti, lambda hit=hit: click(hit))
    # Link tab's unlinked (paste) and refused views, from their fixtures
    for fid, tag in (("b2", "link unlinked"), ("b4", "link done"), ("b5", "link refused"), ("b5-url", "link url popup"),
                     ("f1-outbox", "sync outbox"), ("f1-log", "sync log"), ("settings", "settings"),
                     ("ml-settings-loot", "settings loot"), ("c2", "signup dialog"), ("d2", "loot d2")):
        lua2, ns2 = F.build(label, fid)
        _, _, w, h = win_px(lua2, ns2)
        check(abs(w - 940) < 1 and abs(h - 640) < 1, label, tag, "window size", w, h)
        sizes.append((tag, w, h))
    check(len(sizes) >= 12, label, "visited pages and tabs", len(sizes), sizes)


# ---------------------------------------------------------------- chrome: sidebar, header, tabs, footer
def t_chrome(label):
    lua, ns = F.build(label, "a")
    labels = [text(side(ns, "nav%dLabel" % i)) for i in range(1, 6)]
    check(labels == ["Home", "Raids & Signups", "Loot", "Sync", "Settings"], label, "nav order", labels)
    ys = [rect(lua, side(ns, "nav%dLabel" % i))[1] for i in range(1, 6)]
    check(ys == sorted(ys) and ys[1] - ys[0] > 29, label, "nav rows stacked 30 px", ys)
    check(shown(side(ns, "nav1Bar")) and not shown(side(ns, "nav2Bar")), label, "active bar on Home only")
    bar = rect(lua, side(ns, "nav1Bar"))
    check(abs(bar[2] - 2) < .01 and abs(bar[0] - win_px(lua, ns)[0]) < 1, label, "2 px crimson bar at the left edge", bar)
    check(text(side(ns, "brand")) == "GUILD ADDON" and text(side(ns, "version")).startswith("Guild addon "), label, "brand from ns.title")
    check(text(side(ns, "nav5Tag").label) == "2", label, "Characters badge (on Settings) counts not linked + relink", text(side(ns, "nav5Tag").label))
    check(text(side(ns, "nav2Tag").label) == "1", label, "Raids badge: one unanswered upcoming raid")
    check(shown(side(ns, "nav4Dot")), label, "Sync dot when nothing waits")
    check(text(foot(ns, "text")) == "/ga to open · drag the title to move", label, "footer hint", text(foot(ns, "text")))
    # switching pages
    click(side(ns, "nav2"))
    check(ns.ui.current == "raids" and text(head(ns, "title")) == "Raids & Signups", label, "nav switches page")
    check(shown(side(ns, "nav2Bar")) and not shown(side(ns, "nav1Bar")), label, "active bar moves")
    tab2 = head(ns, "tab2Hit")
    click(tab2)
    check(ns.ui.pst.raids.tab == "mine", label, "tab click")
    check(shown(head(ns, "tab2Bar")) and not shown(head(ns, "tab1Bar")), label, "gold underline on the active tab")
    # the tab's underline and hit area span the label plus 11 px of padding on each side
    bar2, hit2, lab2 = rect(lua, head(ns, "tab2Bar")), rect(lua, head(ns, "tab2Hit")), rect(lua, head(ns, "tab2"))
    check(abs(bar2[0] - hit2[0]) < .01 and abs(bar2[2] - hit2[2]) < .01, label, "underline spans the tab hit area", (bar2, hit2))
    check(abs((lab2[0] - bar2[0]) - 11) < .6 and abs((bar2[0] + bar2[2]) - (lab2[0] + lab2[2]) - 11) < 1.6, label, "even tab padding", (bar2, lab2))
    # header right slot stays left of the close button
    fresh = head(ns, "fresh")
    close = head(ns, "close")
    if fresh:
        check(rect(lua, fresh.bg)[0] + rect(lua, fresh.bg)[2] <= rect(lua, close)[0], label, "right slot left of close")
    # Esc closes (UISpecialFrames)
    check(ev(lua, "function(ns) for _, n in ipairs(UISpecialFrames) do if n == ns.ui.win:GetName() then return true end end end", ns), label, "in UISpecialFrames")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "Esc closes")
    # slash: the empty command opens the window (Core routes it to ns.commands.show)
    ev(lua, "function() SlashCmdList.GUILDADDON('') end")
    check(ns.ui.win.IsShown(ns.ui.win), label, "slash opens")
    click(head(ns, "close"))
    check(not ns.ui.win.IsShown(ns.ui.win), label, "close button")


def t_sync_now(label):
    lua, ns = F.build(label, "a")
    g = lua.globals()
    # Addon code must never call ReloadUI directly (protected on Forever).
    lua.execute("E2E_RELOAD_CALLS = 0 ReloadUI = function() E2E_RELOAD_CALLS = E2E_RELOAD_CALLS + 1 error('ReloadUI called by addon code') end")
    click(foot(ns, "sync"))
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP), label, "Sync now asks first", ns.ui.confirmId())
    check(g.E2E_POPUP is None and g.StaticPopupDialogs[ns.ui.SYNC_POPUP] is None, label, "Sync now does not use StaticPopup")
    check(g.E2E_RELOAD_CALLS == 0, label, "no ReloadUI call before confirm")
    cw = ns.ui.confirm.c.w
    sb = ns.ui.confirmReload
    check(sb is not None and shown(sb) and not shown(cw["btn1"]), label, "Sync now shows secure Reload button instead of normal btn1")
    check(text(cw["body"]) == "Sync now reloads your UI. The uploader then sends what is waiting, and new site data loads.", label, "Sync now text", text(cw["body"]))
    check(text(sb.label) == "Reload" and text(cw["btn2"].label) == "Cancel", label, "Sync now buttons")
    # Cancel and Esc close without reloading (and Esc leaves the window open).
    click(cw["btn2"])
    check(not ns.ui.confirmShown() and not shown(sb) and g.E2E_RELOAD_CALLS == 0, label, "Cancel closes dialog and hides secure Reload")
    click(foot(ns, "sync"))
    g.CloseSpecialWindows()
    check(not ns.ui.confirmShown() and not shown(sb) and ns.ui.win.IsShown(ns.ui.win) and g.E2E_RELOAD_CALLS == 0, label, "Esc closes dialog only and hides secure Reload")
    # Confirm click runs via SecureActionButtonTemplate macro /reload (not addon ReloadUI), and PostClick closes dialog.
    click(foot(ns, "sync"))
    click(sb)
    check(not ns.ui.confirmShown() and not shown(sb) and g.E2E_RELOAD_CALLS == 0, label, "confirm closes via PostClick without calling ReloadUI")
    # Combat: button disabled, syncNow returns false, no dialog, prints chat line.
    lua.execute("E2E_POPUP = nil E2E_COMBAT = true printed = {}")
    g.E2E_FIRE("PLAYER_REGEN_DISABLED")
    check(not foot(ns, "sync").IsEnabled(foot(ns, "sync")), label, "Sync now disabled in combat")
    check(ev(lua, "function(ns) return ns.ui.syncNow() end", ns) is False and not ns.ui.confirmShown() and not shown(sb), label, "never in combat")
    check(any("Sync now reloads the UI, which can't happen in combat. Try again after the fight." in str(m) for m in g.printed.values()), label, "combat chat line")
    # Combat starts while dialog is open: closing in combat does not error; secure Reload hides on PLAYER_REGEN_ENABLED.
    lua.execute("E2E_COMBAT = false")
    g.E2E_FIRE("PLAYER_REGEN_ENABLED")
    click(foot(ns, "sync"))
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and shown(sb), label, "reopened out of combat")
    lua.execute("E2E_COMBAT = true")
    click(cw["btn2"])
    check(not ns.ui.confirmShown() and g.E2E_RELOAD_CALLS == 0, label, "Cancel closes dialog safely in combat")
    lua.execute("E2E_COMBAT = false")
    g.E2E_FIRE("PLAYER_REGEN_ENABLED")
    check(not shown(sb), label, "secure Reload hidden after combat ends")
    # After combat: works again.
    click(foot(ns, "sync"))
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and shown(sb), label, "reopens cleanly after combat")
    click(sb)
    check(not ns.ui.confirmShown() and not shown(sb) and g.E2E_RELOAD_CALLS == 0, label, "PostClick closes after combat without calling ReloadUI")


def t_sync_now_secure_reload(label):
    """Sync now Reload uses SecureActionButtonTemplate macro /reload, never calls ReloadUI, and handles combat safely."""
    # 1. No ReloadUI calls anywhere in addon/ (excluding vendored Libs/).
    addon_dir = os.path.join(HERE, "..", "addon")
    found_reload = []
    for root, dirs, files in os.walk(addon_dir):
        dirs[:] = [d for d in dirs if d != "Libs"]
        for fn in files:
            if fn.endswith(".lua"):
                p = os.path.join(root, fn)
                if "ReloadUI" in open(p, encoding="utf-8").read():
                    found_reload.append(os.path.relpath(p, addon_dir))
    check(found_reload == [], label, "addon/ must contain no ReloadUI calls", found_reload)

    # 2. Created out of combat at PLAYER_LOGIN with required template, attributes, clicks, and intact OnClick.
    lua, ns = harness.new(label)
    lua.execute("ReloadUI = function() error('ReloadUI must not be called by addon code') end")
    harness.login(lua)
    sb = ns.ui.confirmReload
    check(sb is not None, label, "secure Reload button created at PLAYER_LOGIN")
    check(sb._template == "SecureActionButtonTemplate" and sb.IsProtected(sb), label, "uses SecureActionButtonTemplate", sb._template)
    check(sb.GetAttribute(sb, "type") == "macro", label, "attribute type is macro", sb.GetAttribute(sb, "type"))
    check(sb.GetAttribute(sb, "macrotext") == "/reload", label, "attribute macrotext is /reload", sb.GetAttribute(sb, "macrotext"))
    clicks = list(sb._clicks.values()) if sb._clicks else []
    check("AnyUp" in clicks and "AnyDown" in clicks, label, "registered for AnyUp and AnyDown", clicks)
    check(sb.GetScript(sb, "OnClick") is None, label, "OnClick not overwritten on secure action button")
    check(not shown(sb), label, "secure Reload button starts hidden")

    # 3. If PLAYER_LOGIN happens in combat (e.g. /reload mid-fight), does not create in combat; creates once combat ends.
    lua_c, ns_c = harness.new(label)
    lua_c.execute("E2E_COMBAT = true")
    harness.login(lua_c)
    check(ns_c.ui.confirmReload is None, label, "not created during in-combat login")
    check(ev(lua_c, "function(ns) return ns.ui.syncNow() end", ns_c) is False, label, "syncNow refuses in combat")
    lua_c.execute("E2E_COMBAT = false")
    lua_c.globals().E2E_FIRE("PLAYER_REGEN_ENABLED")
    check(ns_c.ui.confirmReload is not None and not shown(ns_c.ui.confirmReload), label, "created cleanly when combat ends")

    # 4. Shown for Sync now only, never for repair warning or loot delete confirmation.
    lua, ns = F.build(label, "a")
    g = lua.globals()
    lua.execute("ReloadUI = function() error('ReloadUI must not be called by addon code') end")
    sb = ns.ui.confirmReload
    # Repair warning: normal btn1, secure button hidden.
    ev(lua, "function(ns) ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns)
    check(shown(ns.ui.confirm.c.w["btn1"]) and not shown(sb), label, "repair warning uses normal btn1, not secure Reload")
    # Loot delete confirm: normal btn1, secure button hidden.
    ns.ui.confirmDeleteLoot("s1", "Molten Core, Nov 4")
    check(shown(ns.ui.confirm.c.w["btn1"]) and not shown(sb), label, "loot delete uses normal btn1, not secure Reload")
    # Sync now: secure Reload shown in exact btn1 slot with pri style & 13 px label; normal btn1 hidden.
    ns.ui.syncNow()
    cw = ns.ui.confirm.c.w
    check(shown(sb) and not shown(cw["btn1"]) and shown(cw["btn2"]), label, "Sync now shows secure Reload and Cancel, hides btn1")
    check(sb.variant == "pri" and round(sb.label.GetFont(sb.label)[1], 1) == 13, label, "secure Reload has pri style and 13 px label")
    st_sb = btn_style(lua, sb)
    check(st_sb["bg_shown"] and st_sb["bg"] == kcol(lua, ns, "pri") and st_sb["text"] == kcol(lua, ns, "white"), label, "secure Reload crimson pri colours", st_sb)
    sbr, b1r = rect(lua, sb), rect(lua, cw["btn1"])
    check(all(abs(a - b) < 1 for a, b in zip(sbr, b1r)), label, "secure Reload matches btn1 slot rect", (sbr, b1r))
    check(sb.GetFrameLevel(sb) > ns.ui.confirm.GetFrameLevel(ns.ui.confirm), label, "secure Reload draws above confirm frame")
    # Scale change keeps secure Reload aligned to btn1 slot.
    lua.execute("E2E_SET_UISCALE(0.8)")
    sbr2, b1r2 = rect(lua, sb), rect(lua, cw["btn1"])
    check(all(abs(a - b) < 1 for a, b in zip(sbr2, b1r2)), label, "secure Reload stays aligned after UI scale change", (sbr2, b1r2))
    lua.execute("E2E_SET_UISCALE(1)")
    # Replacing Sync now with repair warning hides secure Reload.
    ev(lua, "function(ns) ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns)
    check(not shown(sb) and shown(cw["btn1"]), label, "replacing Sync now with repair warning hides secure Reload")
    g.CloseSpecialWindows()

    # 5. PostClick respects ActionButtonUseKeyDown: mouse-down does not dismiss prematurely when UseKeyDown is off.
    lua.execute("GetCVarBool = function(k) return k == 'ActionButtonUseKeyDown' and false or false end")
    ns.ui.syncNow()
    g.E2E_CLICK(sb, "LeftButton", True)
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and shown(sb), label, "mouse-down leaves dialog open when ActionButtonUseKeyDown is off")
    g.E2E_CLICK(sb, "LeftButton", False)
    check(not ns.ui.confirmShown() and not shown(sb), label, "mouse-up closes dialog when ActionButtonUseKeyDown is off")
    lua.execute("GetCVarBool = function(k) return k == 'ActionButtonUseKeyDown' and true or false end")
    ns.ui.syncNow()
    g.E2E_CLICK(sb, "LeftButton", True)
    check(not ns.ui.confirmShown() and not shown(sb), label, "mouse-down closes dialog when ActionButtonUseKeyDown is on")
    lua.execute("GetCVarBool = nil")

    # 6. Closing Sync now while in combat lockdown never errors across Cancel, Esc, window hide, and another dialog;
    # secure Reload is hidden once PLAYER_REGEN_ENABLED fires.
    for mode in ("cancel", "esc", "win_hide", "other_dialog", "click"):
        ns.ui.show("home")
        ns.ui.syncNow()
        check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and shown(sb), label, "combat close setup", mode)
        lua.execute("E2E_COMBAT = true")
        if mode == "cancel":
            click(ns.ui.confirm.c.w["btn2"])
            check(not ns.ui.confirmShown(), label, "in-combat Cancel closes dialog", mode)
        elif mode == "esc":
            g.CloseSpecialWindows()
            check(not ns.ui.confirmShown() and ns.ui.win.IsShown(ns.ui.win), label, "in-combat Esc closes dialog only", mode)
        elif mode == "win_hide":
            ns.ui.hide()
            check(not ns.ui.confirmShown() and not ns.ui.win.IsShown(ns.ui.win), label, "in-combat window hide closes dialog", mode)
        elif mode == "other_dialog":
            ev(lua, "function(ns) ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns)
            check(ns.ui.confirmShown(ns.repairWarn.POPUP), label, "in-combat replacement dialog opens without error", mode)
        elif mode == "click":
            click(sb)
            check(not ns.ui.confirmShown(), label, "in-combat click closes dialog without error", mode)
        lua.execute("E2E_COMBAT = false")
        g.E2E_FIRE("PLAYER_REGEN_ENABLED")
        check(not shown(sb), label, "secure Reload hidden on PLAYER_REGEN_ENABLED", mode)
        if mode == "other_dialog":
            ns.ui.hideConfirm(False)
    # 7. Normal combat entry (PLAYER_REGEN_DISABLED before InCombatLockdown engages) closes Sync now and hides secure Reload.
    ns.ui.show("home")
    ns.ui.syncNow()
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and shown(sb), label, "Sync now open before PLAYER_REGEN_DISABLED")
    g.E2E_FIRE("PLAYER_REGEN_DISABLED")
    check(not ns.ui.confirmShown() and not shown(sb), label, "PLAYER_REGEN_DISABLED before lockdown closes Sync now and hides secure Reload")
    check(not errors(ns), label, "secure Reload no UI errors", errors(ns))


# R3 (owner round 3, item 1): the window scales by its bottom-right resize grip, not a Settings slider.
GRIP_DRAG = r"""
function(ns, dx, dy, up)
  local g = ns.ui.win.grip
  local W = E2E_WOWUI
  local PX = 1080 / 768
  E2E_CUR = { 900, 300 }
  GetCursorPosition = function() return E2E_CUR[1], E2E_CUR[2] end
  W.fire(g, "OnMouseDown", "LeftButton")
  E2E_CUR = { 900 + dx / PX, 300 - dy / PX }
  W.fire(g, "OnUpdate", 0.02)
  if up then W.fire(g, "OnMouseUp", "LeftButton") end
end"""


def grip_drag(lua, ns, dx, dy, up=True):
    """Drags the window's resize grip by (dx, dy) screen pixels (dy positive = down); up=False keeps the button down."""
    lua.eval(GRIP_DRAG)(ns, dx, dy, up)


def t_resize_grip(label):
    lua, ns = F.build(label, "a")
    win = ns.ui.win
    grip = win.grip
    check(grip is not None and shown(grip), label, "resize grip shown")
    gx, gy, gw, gh = rect(lua, grip)
    x0, y0, w0, h0 = win_px(lua, ns)
    check(10 <= gw <= 20 and abs((gx + gw) - (x0 + w0)) <= 3 and abs((gy + gh) - (y0 + h0)) <= 3, label, "grip in the bottom-right corner",
          (gx, gy, gw, gh), (x0, y0, w0, h0))
    tex = grip.GetNormalTexture(grip)
    check(tex is not None and "SizeGrabber" in (tex.GetTexture(tex) or ""), label, "the client's resize grip texture")
    base = ev(lua, "function(ns) return ns.ui.baseScale() end", ns)
    # live while dragging: 10% larger along the diagonal, aspect kept, top-left fixed, nothing saved yet
    grip_drag(lua, ns, 94, 64, up=False)
    x1, y1, w1, h1 = win_px(lua, ns)
    check(abs(w1 - w0 * 1.1) < 1.5 and abs(h1 - h0 * 1.1) < 1.5, label, "live scale while dragging", w1, h1)
    check(abs(w1 / h1 - w0 / h0) < 1e-3, label, "aspect ratio kept", w1 / h1, w0 / h0)
    check(abs(x1 - x0) < 1 and abs(y1 - y0) < 1, label, "top-left stays put while resizing", (x0, y0), (x1, y1))
    check(ns.db().windowScale is None, label, "not saved before release", ns.db().windowScale)
    lua.eval("function(ns) E2E_WOWUI.fire(ns.ui.win.grip, 'OnMouseUp', 'LeftButton') end")(ns)
    check(ns.db().windowScale is not None and abs(ns.db().windowScale - 1.1) < 0.006, label, "saved on release, account-wide", ns.db().windowScale)
    check(ns.db().settings.scale is None, label, "no settings.scale any more")
    eff = win.GetEffectiveScale(win)
    uip = lua.globals().UIParent
    check(abs(eff - base * ns.db().windowScale * uip.GetEffectiveScale(uip)) < 1e-6, label, "keeps the base scale math")
    # clamped to 60%..140%
    grip_drag(lua, ns, 3000, 3000)
    check(abs(ns.db().windowScale - 1.4) < 1e-9, label, "clamped at 140%", ns.db().windowScale)
    grip_drag(lua, ns, -5000, -5000)
    check(abs(ns.db().windowScale - 0.6) < 1e-9, label, "clamped at 60%", ns.db().windowScale)
    # back to 100%: nothing stored
    _, _, w6, h6 = win_px(lua, ns)
    grip_drag(lua, ns, w0 - w6, h0 - h6)
    check(ns.db().windowScale is None and abs(win_px(lua, ns)[2] - w0) < 1.5, label, "100% = nil", ns.db().windowScale, win_px(lua, ns)[2])
    # no slider on Settings any more
    ns.ui.show("set")
    check(body(ns, "scaleSlider") is None and body(ns, "scaleL") is None, label, "no window scale row in Settings")
    # a stored scale survives a reopen and keeps its share of the screen at another client UI scale
    ns.ui.show("home")
    grip_drag(lua, ns, 188, 128)
    w12 = win_px(lua, ns)[2]
    check(abs(w12 - w0 * 1.2) < 1.5, label, "120%", w12)
    ns.ui.hide()
    ns.commands.show("")
    check(abs(win_px(lua, ns)[2] - w12) < 1, label, "scale remembered on reopen")
    lua.globals().E2E_SET_UISCALE(0.71)
    check(abs(win_px(lua, ns)[2] - w12) < 1, label, "same share of the screen at UI scale 0.71", win_px(lua, ns)[2], w12)
    check(not errors(ns), label, "resize errors", errors(ns))


def t_scale_migration(label):
    """A legacy settings.scale becomes the account-wide windowScale (once); the old settings are dropped."""
    for legacy, want in ((1.25, 1.25), (3, 1.4), (1, None)):
        lua, ns = harness.new(label, db="{ chars = {}, outbox = {}, settings = { scale = %r, rollMS = 50, rollOS = 20 } }" % legacy, strict=True)
        harness.login(lua)
        d = ns.db()
        got = d.windowScale
        check((got is None and want is None) or (got is not None and want is not None and abs(got - want) < 1e-9), label, "migrated scale", legacy, got)
        check(d.settings.scale is None and d.settings.rollMS is None and d.settings.rollOS is None, label, "old settings dropped", legacy)
        lua.globals().E2E_FIRE("ADDON_LOADED", harness.ADDON)
        got2 = ns.db().windowScale
        check(got2 == got, label, "migration idempotent", got, got2)
        ns.ui.show("home")
        check(abs(ns.ui.userScale() - (want or 1)) < 1e-9, label, "window uses the migrated scale", ns.ui.userScale())
    # the window still moves by its title and remembers the place
    lua, ns = F.build(label, "a")
    x0, y0 = win_px(lua, ns)[:2]
    lua.globals().E2E_DRAG(ns.ui.win.head, 100, 50)
    x1, y1 = win_px(lua, ns)[:2]
    check(abs(x1 - x0 - 100) < 1 and abs(y1 - y0 - 50) < 1, label, "drag moves", x0, y0, x1, y1)
    check(ns.db().settings.pos is not None, label, "position saved")
    ns.ui.hide()
    ns.commands.show("")
    x2, y2 = win_px(lua, ns)[:2]
    check(abs(x2 - x1) < 1 and abs(y2 - y1) < 1, label, "position remembered", x2, y2)


# ---------------------------------------------------------------- frames
def t_home(label):
    lua, ns = F.build(label, "a")
    r = [rect(lua, body(ns, "tile%d" % i).bg) for i in (1, 2, 3)]
    check(abs(r[0][2] - r[1][2]) < 1 and abs(r[1][2] - r[2][2]) < 1, label, "tiles equal width", r)
    check(r[0][1] == r[1][1] == r[2][1] and r[0][3] == r[2][3], label, "tiles in one row, same height")
    check(r[0][0] + r[0][2] < r[1][0], label, "tiles don't overlap")
    check(text(body(ns, "tile1Title")) == "Next raid: Molten Core", label, "next raid tile", text(body(ns, "tile1Title")))
    check(body(ns, "tile2Chip") is None or not shown(body(ns, "tile2Chip")), label, "loot tile: no chip when not recording")
    check(text(body(ns, "tile2Text")).startswith("Not recording\nStarts in a raid"), label, "loot tile idle text", text(body(ns, "tile2Text")))
    check("Kalimdor" not in text(body(ns, "tile2Text")) and "Eastern Kingdoms" not in text(body(ns, "tile2Text")), label, "loot tile shows no continent")
    names = [text(body(ns, "up%dName" % i)) for i in (1, 2, 3)]
    check(names == ["Molten Core", "Blackwing Lair", "Upper Blackrock Spire"], label, "next 3 raids", names)
    xs = [rect(lua, body(ns, "up%dDay" % i))[0] for i in (1, 2, 3)]
    check(len(set(round(x) for x in xs)) == 1, label, "date column aligned", xs)
    check(text(body(ns, "up1St").label) == "Signed up · Testchar", label, "signed chip", text(body(ns, "up1St").label))
    sign = body(ns, "up2StBtn")
    check(shown(sign) and text(sign.label) == "Sign up", label, "Sign up button for BWL")
    check(text(body(ns, "up3St").label) == "Static roster · on Bench", label, "bench chip")
    check(text(body(ns, "ch1Note")) == "playing now", label, "characters list")
    check(text(body(ns, "chSecR")) == "2 linked characters", label, "quiet account label", text(body(ns, "chSecR")))
    click(sign)
    check(ns.ui.current == "raids" and ns.ui.pst.raids.panel is not None and ns.ui.pst.raids.panel.group == 2, label, "Sign up opens the panel")


def t_first_run(label):
    lua, ns = F.build(label, "a2")
    check(text(head(ns, "title")) == "Welcome to Guild Addon", label, "welcome title", text(head(ns, "title")))
    check("not linked yet" in text(head(ns, "sub")), label, "subtitle")
    # R3 (item 7): Link this character is the main action of the welcome card, the explanation beside it
    card, btn, expl = body(ns, "linkCard"), body(ns, "linkBtn"), body(ns, "linkText")
    check(card is not None and shown(card.bg) and shown(btn) and shown(expl), label, "welcome card with its button")
    cx, cy, cw, ch = rect(lua, card.bg)
    bx, by, bw_, bh_ = rect(lua, btn)
    ex, ey, ew, eh = rect(lua, expl)
    check(cx <= bx and bx + bw_ <= cx + cw and cy <= by and by + bh_ <= cy + ch, label, "button inside the welcome card")
    check(ex + ew <= bx and ey < by + bh_ and by < ey + eh, label, "explanation next to the button", (ex, ew), bx)
    check(text(btn.label) == "Link this character" and btn.variant == "pri", label, "primary Link this character")
    check(body(ns, "linkBan") is None or not shown(body(ns, "linkBan")), label, "no banner action any more")
    check(body(ns, "up1Name") is None or not shown(body(ns, "up1Name")), label, "no raids on a first run")
    check("No site data yet." in text(body(ns, "dataBan").label), label, "no site data banner")
    check(body(ns, "whatSec") is None and body(ns, "what1") is None, label, "no 'What the addon does' section")
    # the overview card: linked status, next raid night, sync status with a way to the Sync page
    check(text(body(ns, "ovSec")) == "OVERVIEW", label, "overview section", text(body(ns, "ovSec")))
    check(text(body(ns, "ov1V")) == "0 of 1 characters linked", label, "linked count", text(body(ns, "ov1V")))
    check(text(body(ns, "ov2V")) == "No raid nights in the site data", label, "next raid night", text(body(ns, "ov2V")))
    sv = text(body(ns, "ov3V"))
    check("No uploader, no relay online" in sv and "nothing waiting to send" in sv and "no site data yet" in sv, label, "sync status", sv)
    alltext = " ".join(texts(F.dump_json(lua)))
    check("(unchanged)" not in alltext and "what the addon does" not in alltext.lower(), label, "no leftover wording")
    click(body(ns, "ov3Btn"))
    check(ns.ui.current == "sync", label, "overview opens the Sync page")
    lua, ns = F.build(label, "a2")
    click(body(ns, "linkBtn"))
    check(ns.ui.current == "set" and ns.ui.pst.set.tab == "chars" and ns.ui.pst.chars.tab == "link", label, "goes to the link tab")
    # linked, site data present but a raid night coming: the overview names it (first run with no feed shows none)
    lua, ns = F.build(label, "a")
    ev(lua, "function(ns) ns.db().chars[UnitGUID('player')] = nil ns.ui.show('home') end", ns)
    check(text(body(ns, "ov1V")) == "1 of 5 characters linked", label, "linked count with the feed", text(body(ns, "ov1V")))
    check(text(body(ns, "ov2V")).startswith("Molten Core"), label, "next raid night from the feed", text(body(ns, "ov2V")))
    # no site key in this build: the site-data state says so
    lua2, ns2 = harness.new(label, pubkey="", strict=True)
    harness.login(lua2)
    ns2.commands.show("")
    check("newer addon build" in text(ns2.ui.canvas.body.w.dataBan.label), label, "pubkey '' state")
    check(not errors(ns2), label, "no errors without a key", errors(ns2))
    # R4: "Get the uploader" on a2 when the site address is set; hidden when it is not
    lua, ns = F.build(label, "a2")
    check(body(ns, "getUp") is None or not shown(body(ns, "getUp")), label, "Get the uploader hidden without a site address")
    ns.siteUrl = "https://guild.example"
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    get = body(ns, "getUp")
    check(get is not None and shown(get) and text(get.label) == "Get the uploader", label, "Get the uploader shown when the site address is set")
    check(get is None or getattr(get, "variant", None) != "pri", label, "Get the uploader is not the primary action")
    if get is None or not shown(get):
        return
    click(get)
    box = over(ns, "getBox")
    check(box is not None and shown(box) and text(box) == "https://guild.example", label, "copyable site address", text(box) if box else None)
    check(over(ns, "getDone") is None or not shown(over(ns, "getDone")), label, "Get the uploader dialog has no bottom Close")
    check(shown(over(ns, "getClose")) and shown(over(ns, "veil")), label, "Get the uploader X and veil")
    lua.globals().CloseSpecialWindows()
    check((over(ns, "getBox") is None or not shown(over(ns, "getBox"))) and ns.ui.win.IsShown(ns.ui.win), label, "Esc closes the Get the uploader dialog, not the window")
    click(body(ns, "getUp"))
    click(over(ns, "getClose"))
    check(over(ns, "getBox") is None or not shown(over(ns, "getBox")), label, "X closes the Get the uploader dialog")
    check(not errors(ns), label, "Get the uploader errors", errors(ns))


def t_home_full(label):
    """R3 (item 8): 50 linked characters on one WoW account: the list scrolls inside the window."""
    lua, ns = F.build(label, "home-full")
    check(text(body(ns, "chSecR")) == "50 linked characters", label, "account label", text(body(ns, "chSecR")))
    bx, by, bw_, bh_ = rect(lua, ns.ui.win.body)
    vis = lambda: [i for i in range(1, 51) if body(ns, "ch%dName" % i) is not None and shown(body(ns, "ch%dName" % i))]
    rows = vis()
    check(3 <= len(rows) < 50, label, "some rows, not all", len(rows))
    check(rect(lua, body(ns, "ch%dLine" % rows[-1]))[1] <= by + bh_ + EPS, label, "list stays inside the window")
    check(text(body(ns, "ch1Name")) == "Testchar", label, "me first")
    thumb = body(ns, "chThumb")
    check(thumb is not None and shown(thumb), label, "scroll thumb when the list is longer than the box")
    second = text(body(ns, "ch2Name"))
    lua.globals().E2E_WHEEL(ns.ui.win.body, -1)
    check(text(body(ns, "ch1Name")) == second, label, "wheel scrolls by a row", text(body(ns, "ch1Name")), second)
    for _ in range(80):
        lua.globals().E2E_WHEEL(ns.ui.win.body, -1)
    rows = vis()
    names = ev(lua, "function(ns) local t = {} for i, x in ipairs(ns.ui.K.toons()) do t[i] = x.name end return t end", ns)
    check(text(body(ns, "ch%dName" % rows[-1])) == names[50], label, "the last character is reachable", text(body(ns, "ch%dName" % rows[-1])))
    states = {text(body(ns, "ch%dState" % i).label) for i in rows}
    check(states <= {"Linked", "Linked · main"}, label, "all linked", states)
    for _ in range(80):
        lua.globals().E2E_WHEEL(ns.ui.win.body, 1)
    check(text(body(ns, "ch1Name")) == "Testchar", label, "wheel back to the top")
    check(not errors(ns), label, "home-full errors", errors(ns))


def t_characters(label):
    lua, ns = F.build(label, "b1")
    names = [text(body(ns, "r%dName" % i)) for i in range(1, 6)]
    check(names == ["Testchar", "Testalt", "Testwar", "Testheal", "Testpocket"], label, "b1 rows", names)
    states = [text(body(ns, "r%dState" % i).label) for i in range(1, 6)]
    check(states == ["Linked · main", "Not linked", "Linked", "Relink needed", "Not in the guild"], label, "b1 states", states)
    check(text(body(ns, "r2Note")) == "log in to link" and text(body(ns, "r4Note")) == "log in to relink", label, "where to go")
    tip = lua.globals().GameTooltip
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 2 and text(tip.GetLine(tip, 1)) == "Relink needed", label, "relink tooltip")
    check(not shown(body(ns, "r1Act")), label, "no Relink button for the linked current character (relink is on the Link tab)")
    xs = [rect(lua, body(ns, "r%dLevel" % i))[0] for i in range(1, 6)]
    check(len(set(round(x) for x in xs)) == 1, label, "level column aligned")


# ---------------------------------------------------------------- Characters: the site account's other WoW account
OTHER = [  # me.chars entries of characters on another WoW account (not in this account's toons or chars)
    {"guid": F.guid(0x20), "name": "Testother", "class": "MAGE", "level": 60, "main": False},
    {"guid": F.guid(0x21), "name": "Testfar", "class": "Paladin", "level": 25, "main": False},
    {"guid": F.guid(0x22), "name": "Testodd", "class": "TINKER", "level": 10, "main": False},
]
LOCAL_NAMES = ["Testchar", "Testalt", "Testwar", "Testheal", "Testpocket"]
LOCAL_STATES = ["Linked · main", "Not linked", "Linked", "Relink needed", "Not in the guild"]


def merged_rt(label, me_chars=None, feed=True):
    """The b1 state (this account's toons and link secrets) with me.chars = me_chars, on the Characters list."""
    if feed:
        if me_chars is None:
            me_chars = F.me_section()["chars"] + OTHER
        secs = F.feed(F.T0 - 540, F.T0 - 600, me=F.me_section(chars=me_chars))
        lua, ns = F._runtime(label, feed_secs=secs)
    else:
        lua, ns = F._runtime(label)
    F._show(lua, ns, "chars", tab="list")
    return lua, ns


def row_names(ns, n=12):
    return [text(body(ns, "r%dName" % i)) for i in range(1, n + 1) if shown(body(ns, "r%dName" % i))]


def row_cells(ns, i):
    """What a row shows: name, level, chip, last upload, note, action label (None when not shown)."""
    def t(k):
        o = body(ns, "r%d%s" % (i, k))
        return text(o) if shown(o) else None
    act = body(ns, "r%dAct" % i)
    return (t("Name"), t("Level"), text(body(ns, "r%dState" % i).label), t("Last"), t("Note"), text(act.label) if shown(act) else None)


def name_hex(ns, i):
    r, g, b, _ = body(ns, "r%dName" % i).GetTextColor(body(ns, "r%dName" % i))
    return "%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def t_characters_merged(label):
    lua, ns = merged_rt(label)
    check(not errors(ns), label, "merged: UI errors", errors(ns))
    names = row_names(ns)
    check(names == LOCAL_NAMES + ["Testother", "Testfar", "Testodd"], label, "merged: this account's rows, then the feed's others", names)
    # dedupe by GUID: Testchar and Testwar are in me.chars and in this account's toons; each shows once
    check(names.count("Testchar") == 1 and names.count("Testwar") == 1, label, "merged: deduped by GUID", names)
    # feed-only rows: Linked, a muted dash in the last-upload column (the feed has no upload time), no Relink (or any) action
    for i, (nm, lvl) in zip((6, 7, 8), (("Testother", "60"), ("Testfar", "25"), ("Testodd", "10"))):
        cells = row_cells(ns, i)
        check(cells == (nm, lvl, "Linked", "-", None, None), label, "merged: feed-only row", i, cells)
        last = body(ns, "r%dLast" % i)
        r, g, b, _ = last.GetTextColor(last)
        check("%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255)) == ev(lua, "function(ns) return ns.ui.K.C.ink3 end", ns),
              label, "merged: other-account note is muted", i)
    # class colour and icon: MAGE as given, "Paladin" mapped to PALADIN, an unknown class plain ink and a question icon
    K = "ns.ui.K"
    check(name_hex(ns, 6) == ev(lua, "function(ns) return %s.classHex('MAGE') end" % K, ns), label, "merged: mage colour", name_hex(ns, 6))
    check(name_hex(ns, 7) == ev(lua, "function(ns) return %s.classHex('PALADIN') end" % K, ns), label, "merged: Paladin mapped", name_hex(ns, 7))
    check(name_hex(ns, 8) == ev(lua, "function(ns) return %s.C.ink end" % K, ns), label, "merged: unknown class in ink", name_hex(ns, 8))
    icons = [body(ns, "r%dIcon" % i).img for i in (6, 7, 8)]
    tex = [o.GetTexture(o) for o in icons]
    check(tex[0] == tex[1] and "CHARACTERCREATE-CLASSES" in tex[0], label, "merged: class icons for known classes", tex)
    check("QuestionMark" in tex[2], label, "merged: question icon for an unknown class", tex[2])
    # the tooltip says where the character is
    lua.globals().E2E_ENTER(body(ns, "r6Tip"))
    tip = lua.globals().GameTooltip
    check(text(tip.GetLine(tip, 1)) == "Linked" and "another WoW account" in text(tip.GetLine(tip, 2)), label, "merged: feed-only tooltip",
          text(tip.GetLine(tip, 2)))
    # the badge still counts this account's characters that need action only
    check(text(side(ns, "nav5Tag").label) == "2", label, "merged: badge unchanged", text(side(ns, "nav5Tag").label))


def t_characters_merged_local_unchanged(label):
    lua, ns = F.build(label, "b1")
    base = [row_cells(ns, i) for i in range(1, 6)]
    lua, ns = merged_rt(label)
    rows = [row_cells(ns, i) for i in range(1, 6)]
    check(rows == base, label, "merged: this account's rows unchanged", rows, base)
    check([r[2] for r in rows] == LOCAL_STATES, label, "merged: local states", [r[2] for r in rows])
    check(rows[0][5] is None, label, "merged: no Relink button for the linked current character")


def t_characters_merged_main(label):
    # the feed's main is a character on the other WoW account: that row says main, the local one no longer does
    chars = [dict(c, main=False) for c in F.me_section()["chars"]] + [dict(OTHER[0], main=True)] + OTHER[1:]
    lua, ns = merged_rt(label, chars)
    names = row_names(ns)
    check(names == LOCAL_NAMES + ["Testother", "Testfar", "Testodd"], label, "main: rows", names)
    check(row_cells(ns, 6)[2] == "Linked · main" and row_cells(ns, 6)[5] is None, label, "main: feed-only main, no action", row_cells(ns, 6))
    check(row_cells(ns, 1)[2] == "Linked", label, "main: local row follows the feed's main", row_cells(ns, 1))
    # the feed's main is a local character other than the one playing (it has a link secret here)
    chars = [dict(c, main=c["name"] == "Testwar") for c in F.me_section()["chars"]] + OTHER
    lua, ns = merged_rt(label, chars)
    states = [row_cells(ns, i)[2] for i in range(1, 9)]
    check(states == ["Linked", "Not linked", "Linked · main", "Relink needed", "Not in the guild", "Linked", "Linked", "Linked"], label,
          "main: local main from me.chars", states)
    # feed-only mains sort first among the others; a repeated GUID shows once
    chars = F.me_section()["chars"] + OTHER[:2] + [dict(OTHER[2], main=True), dict(OTHER[0], name="Testdupe")]
    lua, ns = merged_rt(label, chars)
    check(not errors(ns), label, "main: UI errors", errors(ns))
    names = row_names(ns)
    check(names == LOCAL_NAMES + ["Testodd", "Testother", "Testfar"], label, "main: feed-only order and dedupe", names)


def t_characters_no_feed(label):
    lua, ns = merged_rt(label, feed=False)
    check(not errors(ns), label, "no feed: UI errors", errors(ns))
    check(row_names(ns) == LOCAL_NAMES, label, "no feed: this account's rows only", row_names(ns))
    check(all(row_cells(ns, i)[3] != "Other WoW account" for i in range(1, 6)), label, "no feed: no other-account note")
    # a feed whose me.chars lists only this account's characters changes nothing (the b1 fixture)
    lua, ns = F.build(label, "b1")
    check(row_names(ns) == LOCAL_NAMES, label, "me.chars of this account only: unchanged", row_names(ns))


def t_link(label):
    lua, ns = F.build(label, "b2")
    make = body(ns, "make")
    check(make.IsEnabled(make), label, "b2: a full code enables Link character")
    check(text(make.label) == "Link character", label, "R3: submit-style label", text(make.label))
    eb = body(ns, "code")
    lua.globals().E2E_TYPE(eb, F.CODE[:-3])
    make = body(ns, "make")
    check(not make.IsEnabled(make), label, "short code disables it")
    check(text(body(ns, "codeHelp")) == "That's 24 characters. A link code has 26.", label, "inline check", text(body(ns, "codeHelp")))
    lua.globals().E2E_TYPE(body(ns, "code"), F.CODE)
    click(body(ns, "make"))
    check(ns.ui.pst.chars.view == "copy", label, "b3 after Make")
    box = body(ns, "linkString")
    s = text(box)
    check(s.startswith("!BF:link:v2:"), label, "link string in the box", s[:20])
    hl = box._hl
    check(hl is not None and hl[1] == 0 and hl[2] == len(s) and box.HasFocus(box), label, "pre-selected for Ctrl+C")
    check(text(body(ns, "whoState").label) == "Link pending", label, "Link pending chip")
    entry = ns.db().outbox["link:" + harness.GUID]
    check(entry is not None and entry.s == s, label, "link string in the outbox")
    check("uploader on this PC" in text(body(ns, "doneHelp")), label, "says the uploader posts it")
    # typing into the copy box can't change the string
    lua.globals().E2E_TYPE(box, "x")
    check(text(box) == s, label, "copy box is read-only")
    # b4
    lua, ns = F.build(label, "b4")
    check(text(body(ns, "okTitle")).endswith(" is linked"), label, "b4 title")
    check("Testuser" in text(body(ns, "okSub")), label, "b4 account name")
    check(text(body(ns, "whoState").label) in ("Linked", "Linked · main"), label, "b4 Linked badge", text(body(ns, "whoState").label))
    check(shown(body(ns, "openSite")) and text(body(ns, "openSite").label) == "Open on the site", label, "b4 Open on the site")
    check(shown(body(ns, "relink")) and text(body(ns, "relink").label).startswith("Relink"), label, "b4 secondary Relink")
    check(text(body(ns, "fact3")) in ("-",) or TIME_OR_DASH.match(text(body(ns, "fact3")) or ""), label, "b4 last upload fact", text(body(ns, "fact3")))
    check(body(ns, "done") is None or not shown(body(ns, "done")), label, "R3: no Done button on b4")
    click(body(ns, "goRaids"))
    check(ns.ui.current == "raids", label, "Go to Raids & Signups")
    # b5
    lua, ns = F.build(label, "b5")
    check("refused" in text(body(ns, "refused").label), label, "b5 refusal banner")
    check("expired" in text(body(ns, "refused").label), label, "b5 reason from the receipt")
    check(not body(ns, "make").IsEnabled(body(ns, "make")), label, "b5 bad code")
    check(shown(body(ns, "warn1")) and shown(body(ns, "warn2")), label, "already linked + not in a guild")
    check(text(body(ns, "whoState").label) == "Not linked", label, "b5 chip")


def t_link_url(label):
    """R3 (item 5): Open link page shows <site address>/settings/link, selected for Ctrl+C, read-only, closed by X or Esc."""
    lua, ns = F.build(label, "b5-url")
    btn = body(ns, "openLink")
    check(btn is not None and shown(btn) and text(btn.label) == "Open link page", label, "Open link page button")
    s1, br = rect(lua, body(ns, "s1Title")), rect(lua, btn)
    check(br[0] > s1[0] and abs((br[1] + br[3] / 2) - (s1[1] + s1[3] / 2)) < 8, label, "next to 'Get a new code on the site'", s1, br)
    box = over(ns, "urlBox")
    url = "https://guild.example/settings/link"
    check(box is not None and shown(box) and text(box) == url, label, "copyable URL", text(box) if box else None)
    hl = box._hl
    check(hl is not None and hl[1] == 0 and hl[2] == len(url) and box.HasFocus(box), label, "selected and focused for Ctrl+C")
    lua.globals().E2E_TYPE(box, "https://elsewhere.example")
    check(text(over(ns, "urlBox")) == url, label, "the URL can't be changed")
    check(shown(over(ns, "urlClose")) and shown(over(ns, "veil")), label, "close X and veil")
    check(over(ns, "urlDone") is None or not shown(over(ns, "urlDone")), label, "link page popup has no bottom Close")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.pst.chars.urlPopup and ns.ui.win.IsShown(ns.ui.win), label, "Esc closes the popup, not the window")
    check(over(ns, "urlBox") is None or not shown(over(ns, "urlBox")), label, "popup hidden")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "the next Esc closes the window")
    # X closes it too; a build without a site address shows only the path
    lua, ns = F.build(label, "b5")
    ns.siteUrl = ""
    click(body(ns, "openLink"))
    check(text(over(ns, "urlBox")) == "/settings/link", label, "path only without a site address", text(over(ns, "urlBox")))
    check(text(over(ns, "urlCap")) == "Add this to your guild site's address", label, "caption without a site address", text(over(ns, "urlCap")))
    click(over(ns, "urlClose"))
    check(not ns.ui.pst.chars.urlPopup and (over(ns, "urlBox") is None or not shown(over(ns, "urlBox"))), label, "X closes")
    check(not errors(ns), label, "url popup errors", errors(ns))
    # the b2 paste step has the button too
    lua, ns = F.build(label, "b2")
    check(shown(body(ns, "openLink")), label, "Open link page on b2")
    # Core keeps only a clean https site address from the build config (Config.lua ns.siteUrl)
    for v, want in (("https://guild.example", "https://guild.example"), ("http://guild.example", ""), ('https://a"b.example', ""),
                    ("https://guild.example/", ""), ("https://guild .example", ""), (None, "")):
        lua5, ns5 = harness.new(label, site_url=v)
        check(ns5.siteUrl == want, label, "ns.siteUrl from the build config", v, ns5.siteUrl)


def t_raids(label):
    lua, ns = F.build(label, "c1")
    cards = [rect(lua, body(ns, "card%d" % i).bg) for i in (1, 2, 3)]
    check(abs(cards[0][2] - cards[2][2]) < 1 and cards[0][1] == cards[2][1], label, "cards equal, one row")
    check(text(body(ns, "card1St").label) == "Testchar", label, "card status", text(body(ns, "card1St").label))
    tip = body(ns, "card1StTip")
    lua.globals().E2E_ENTER(tip)
    gt = lua.globals().GameTooltip
    check(shown(tip) and gt.IsVisible(gt) and text(gt.GetLine(gt, 1)) == "Testchar · Holy", label, "card status tooltip has the spec")
    cr, er = rect(lua, body(ns, "card1St").bg), rect(lua, body(ns, "card1Edit"))
    check(cr[0] + cr[2] + 4 <= er[0], label, "card status chip left of Edit", cr, er)
    check(shown(body(ns, "card2Sign")) and shown(body(ns, "card2Roster")), label, "card buttons")
    sign_btns = [body(ns, "t%dYouBtn" % i) for i in range(1, 7) if shown(body(ns, "t%dYouBtn" % i))]
    check(len(sign_btns) >= 2, label, "all raids table has multiple Sign up rows (upcoming + non-upcoming)", len(sign_btns))
    pri_bg = kcol(lua, ns, "pri")
    for b in sign_btns:
        check(b.variant == "pri" and tex_col(lua, b.bg) == pri_bg, label, "all raids Sign up button is primary/red", b.variant, tex_col(lua, b.bg))
    check(text(body(ns, "t4You").label) == "Pending · Testchar", label, "pending chip from the outbox", text(body(ns, "t4You").label))
    check(text(body(ns, "allSecR")) == "6 active", label, "all raids count")
    xs = [rect(lua, body(ns, "t%dNights" % i))[0] for i in range(1, 6)]
    check(len(set(round(x) for x in xs)) == 1, label, "table column aligned")
    check(head(ns, "fresh") is not None and text(head(ns, "fresh").label).startswith("Fresh"), label, "freshness chip")
    # c2: the panel
    lua, ns = F.build(label, "c2")
    menu = ev(lua, "function(ns) return ns.ui.K.menu() end", ns)
    check(menu is not None and menu.IsShown(menu), label, "spec menu open")
    hdrs = [it.header for it in menu["items"].values() if it.header]
    check(hdrs == [], label, "R3: no role picker, the role comes from the spec", hdrs)
    specs = [it.text for it in menu["items"].values() if it.text]
    check(specs == ["Discipline", "Holy", "Shadow"], label, "the class's specs", specs)
    on = [it.text for it in menu["items"].values() if it.on]
    check(on == ["Holy"], label, "active talents preselected", on)
    check(text(over(ns, "specDD").label) == "Holy", label, "spec dropdown")
    check(text(over(ns, "pnSpecR")) == "your active talents: Holy 11/40/0", label, "active talents line", text(over(ns, "pnSpecR")))
    check(text(over(ns, "charDD").label) == "Testchar", label, "character")
    check(shown(over(ns, "veil")), label, "veil")
    # R3 (item 4): a close X in the corner, Cancel, and Esc close the dialog (only the dialog)
    x, box = over(ns, "pnClose"), over(ns, "pnBox")
    check(x is not None and shown(x) and shown(over(ns, "pnCancel")), label, "close X and Cancel")
    xr, br = rect(lua, x), rect(lua, box.bg)
    check(br[0] + br[2] - 16 <= xr[0] + xr[2] <= br[0] + br[2] and br[1] <= xr[1] <= br[1] + 16, label, "X in the top-right corner", xr, br)
    ev(lua, "function(ns) ns.ui.K.closeMenu() end", ns)
    lua.globals().CloseSpecialWindows()
    check(ns.ui.pst.raids.panel is None and ns.ui.win.IsShown(ns.ui.win), label, "Esc closes the sign-up dialog, not the window")
    check(over(ns, "veil") is None or not shown(over(ns, "veil")), label, "dialog gone")
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    click(over(ns, "pnClose"))
    check(ns.ui.pst.raids.panel is None, label, "X closes the dialog")
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    click(over(ns, "pnCancel"))
    check(ns.ui.pst.raids.panel is None, label, "Cancel closes the dialog")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "Esc without a dialog closes the window")
    lua, ns = F.build(label, "c2")
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Shadow') end", ns))
    check(ns.ui.pst.raids.panel.spec == "Shadow", label, "pick a spec")
    note = over(ns, "note")
    lua.globals().E2E_TYPE(note, "x" * 150)
    check(len(text(note)) == 140, label, "note capped at 140")
    check(text(over(ns, "pnNoteN")) == "140/140", label, "note counter", text(over(ns, "pnNoteN")))
    lua.globals().E2E_TYPE(note, "Late on Tuesday")
    click(over(ns, "pnSubmit"))
    check(ns.ui.pst.raids.panel is None, label, "panel closes after Sign up", errors(ns))
    e = ns.db().outbox["signup:2"]
    check(e is not None and e.state == "Pending" and e.args.spec == "Shadow" and e.args.note == "Late on Tuesday", label, "signup in the outbox")
    # the string carries the spec and the raid role picked in the dialog (Shadow starts as DPS; signup v2 `role`, additive)
    p = ev(lua, "function(ns, s) local _, _, j = ns.decodeString(s) local t = {} for k in pairs(j.p) do t[#t + 1] = k end table.sort(t) return table.concat(t, ',') end", ns, e.s)
    check(p == "dpsType,group,level,note,op,role,spec", label, "signup payload fields (with role and dpsType)", p)
    st = ev(lua, "function(ns) return (ns.signup.status(2)) end", ns)
    check(st == "pending", label, "status pending")
    check(text(body(ns, "card2St").label).startswith("Pending"), label, "card shows Pending")
    # edit -> withdraw
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(ns.ui.pst.raids.panel.edit and shown(over(ns, "pnWithdraw")), label, "edit has Withdraw")
    click(over(ns, "pnWithdraw"))
    check(ns.db().outbox["signup:2"].args.op == "withdraw", label, "withdraw queued")
    # c3: roster
    lua, ns = F.build(label, "c3")
    check(text(head(ns, "title")) == "Molten Core · Raid 1", label, "roster title", text(head(ns, "title")))
    check(body(ns, "ro") is None or not shown(body(ns, "ro")), label, "R3: no Read-only banner")
    check(abs(rect(lua, body(ns, "g1").bg)[1] - rect(lua, ns.ui.win.body)[1]) < 1, label, "groups start at the top of the body")
    # R3 (item 3): my own character stands out: a red frame round the row (no tint, no You chip) and the class-coloured
    # name (t_roster_self_frame checks the frame and reclaimed name width in detail)
    me_n = body(ns, "g1m4N")
    check(text(me_n) == "Testchar", label, "my row", text(me_n))
    priest = tuple(round(v, 3) for v in ev(lua, "function(ns) return ns.ui.K.col(ns.ui.K.classHex('PRIEST')) end", ns))[:3]
    col = tuple(round(v, 3) for v in me_n.GetTextColor(me_n))[:3]
    check(col == priest, label, "my name in its class colour", col, priest)
    gold = tuple(round(v, 3) for v in ev(lua, "function(ns) return { ns.ui.K.col('gold') } end", ns).values())[:3]
    other = body(ns, "g1m1N")
    check(tuple(round(v, 3) for v in other.GetTextColor(other))[:3] != gold, label, "others keep class colours")
    check(not shown(body(ns, "g1m4Me")), label, "my row not tinted")
    you = body(ns, "g1m4You")
    check(you is None or not shown(you.bg), label, "no You chip on my row")
    gr = rect(lua, body(ns, "g1").bg)
    p = self_frame_problems(lua, ns, "g1m4", gr)
    check(not p, label, "my row framed in red, inside the group box", p)
    check(body(ns, "g1m1You") is None or not shown(body(ns, "g1m1You").bg), label, "no chip on other rows")
    check(not shown(body(ns, "g1m1SelfT")), label, "no frame on other rows")
    me_r = body(ns, "g1m4R")
    check(me_r is not None and shown(me_r.img), label, "my row keeps role icon")
    nr, rr = rect(lua, me_n), rect(lua, me_r.img)
    check(nr[0] + nr[2] <= rr[0] + EPS, label, "name left of the role icon")
    click(head(ns, "tab2Hit"))
    idx = [i for i in range(1, 40) if body(ns, "s%dN" % i) is not None and shown(body(ns, "s%dN" % i)) and text(body(ns, "s%dN" % i)) == "Testchar"]
    check(idx and (body(ns, "s%dYou" % idx[0]) is None or not shown(body(ns, "s%dYou" % idx[0]).bg))
          and shown(body(ns, "s%dSelfT" % idx[0])) and not shown(body(ns, "s%dMe" % idx[0])),
          label, "red frame and no You chip on the Signups tab")
    click(head(ns, "tab1Hit"))
    check(all(body(ns, "g%d" % g) is not None for g in range(1, 9)), label, "8 groups for 40")
    check(text(body(ns, "poolH")) == "SIGNUPS" and text(body(ns, "poolN")) == "1 not placed", label, "Signups pool")
    check(body(ns, "p1C") is None or not shown(body(ns, "p1C").bg), label, "no redundant Signed up chip in SIGNUPS pool")
    check(shown(body(ns, "poolNote")), label, "no notes for members")
    g1 = [rect(lua, body(ns, "g%d" % g).bg) for g in (1, 2, 3, 4)]
    check(len(set(round(r[1]) for r in g1)) == 1 and abs(g1[0][2] - g1[3][2]) < 1, label, "group boxes in a row")
    click(head(ns, "rBack"))
    check(ns.ui.pst.raids.view is None, label, "Back to raids")


def t_all_raids_long_names(label):
    """ALL RAIDS table: widened RAID column, one-line fitting rows, two-line fallback for long names, ellipsis + hover
    tooltip when line 2 still overflows, no column overlap, and clean row recycling."""
    long_fit = "Evening Sunday 10man"
    long_two = "Weekend Deeps Finisher (Second Half)"
    long_trunc = "Weekend Deeps Finisher Progression Run Extended Roster Signups"
    raids = [
        F.raid(1, long_trunc, "The Barrow Deeps", 10, "open", F.at(3, 19), 3, (2, 2, 3, 3), 0, nights=False),
        F.raid(2, long_two, "The Barrow Deeps", 10, "open", F.at(4, 19), 3, (2, 2, 3, 2), 0, nights=False),
        F.raid(3, long_fit, "The Barrow Deeps", 10, "open", F.at(5, 19), 3, (2, 2, 3, 3), 2),
        F.raid(4, "Main Group", "Onyxia's Lair", 40, "static", F.at(6, 19), 2, (4, 8, 8, 8), 2),
        F.raid(5, "Alt Run", "Hyjal Summit", 20, "open", F.at(7, 19), 3, (2, 4, 7, 7), 4),
        F.raid(6, "Raid 1", "Molten Core", 40, "open", F.at(8, 19), 3, (4, 8, 9, 10), 4),
        F.raid(7, "Raid 2", "Blackwing Lair", 40, "open", F.at(9, 19), 3, (3, 6, 7, 6), 6),
        F.raid(8, "Evening Run", "Zul'Gurub", 20, "open", F.at(10, 19), 3, (2, 4, 6, 6), 5),
    ]
    raids[0]["oneOff"] = True
    raids[1]["oneOff"] = True
    t = F.T0 - 540
    secs = []
    for sec in F.feed(t, F.T0 - 600):
        if sec["name"] == "raids":
            sec = F.section("raids", "guild", t, {"raids": raids})
        secs.append(sec)
    lua, ns = F._runtime(label, feed_secs=secs)
    F._show(lua, ns, "raids", tab="raids")
    check(not errors(ns), label, "long raids: no UI errors", errors(ns))
    check(not text_problems(lua, ns), label, "long raids: no text problems", text_problems(lua, ns))

    # Headers align with their columns and RAID has more space than the old 214 px layout.
    hd1, hd2, hd3, hd4, hd5 = [rect(lua, body(ns, "tHd%d" % i)) for i in range(1, 6)]
    r1_name, r1_sub = rect(lua, body(ns, "t1Name")), rect(lua, body(ns, "t1Sub"))
    r1_nights, r1_mode, r1_signed = rect(lua, body(ns, "t1Nights")), rect(lua, body(ns, "t1Mode")), rect(lua, body(ns, "t1Signed"))
    check(abs(hd1[0] - r1_name[0]) < 1 and abs(hd2[0] - r1_nights[0]) < 1 and abs(hd3[0] - r1_mode[0]) < 1
          and abs(hd4[0] - r1_signed[0]) < 1, label, "table headers align with columns", hd1, hd2, hd3, hd4)
    raid_col_w = r1_nights[0] - r1_name[0] - 12
    check(raid_col_w >= 270, label, "RAID column gained horizontal space", raid_col_w)

    # Row 1 (very long): two-line, second line truncated with ellipsis, full name in hover tooltip, stays inside RAID col.
    t1_line = rect(lua, body(ns, "t1Line"))
    hd_line = rect(lua, body(ns, "tHdLine"))
    row1_h = t1_line[1] - (hd_line[1] + 1)
    check(row1_h >= 46, label, "row 1 grows for two-line label", row1_h)
    check(text(body(ns, "t1Name")) == "The Barrow Deeps", label, "row 1 line 1 is instance", text(body(ns, "t1Name")))
    sub1_txt = text(body(ns, "t1Sub"))
    check(sub1_txt.endswith("...") and not sub1_txt.startswith("·"), label, "row 1 line 2 truncated without dot", sub1_txt)
    check(r1_sub[1] >= r1_name[1] + r1_name[3] and abs(r1_sub[0] - r1_name[0]) < 1, label, "row 1 line 2 sits below line 1", r1_name, r1_sub)
    check(r1_name[0] + r1_name[2] <= r1_nights[0] - 12 + EPS and r1_sub[0] + r1_sub[2] <= r1_nights[0] - 12 + EPS,
          label, "row 1 stays inside RAID column", r1_name, r1_sub, r1_nights)
    tip1 = body(ns, "t1Tip")
    check(tip1 is not None and shown(tip1), label, "row 1 truncated label has hover hit")
    lua.globals().E2E_ENTER(tip1)
    gt = lua.globals().GameTooltip
    check(gt.IsVisible(gt) and text(gt.GetLine(gt, 1)) == "The Barrow Deeps" and text(gt.GetLine(gt, 2)) == long_trunc,
          label, "row 1 hover tooltip shows full name", text(gt.GetLine(gt, 1)), text(gt.GetLine(gt, 2)))
    lua.globals().E2E_LEAVE(tip1)

    # Row 1 other cells vertically centered inside the taller row.
    row1_mid = (hd_line[1] + 1) + row1_h / 2.0
    for nm_k in ("t1Nights", "t1Mode", "t1Signed", "t1Roster"):
        rr = rect(lua, body(ns, nm_k))
        check(abs((rr[1] + rr[3] / 2.0) - row1_mid) <= 2.5, label, "row 1 cell vertically centered: " + nm_k, rr, row1_mid)

    # Row 2 (two-line, fits on line 2 without truncation): starts below row 1, no overlap, no tooltip.
    r2_name, r2_sub = rect(lua, body(ns, "t2Name")), rect(lua, body(ns, "t2Sub"))
    r2_nights, r2_mode, r2_signed = rect(lua, body(ns, "t2Nights")), rect(lua, body(ns, "t2Mode")), rect(lua, body(ns, "t2Signed"))
    r2_btn = rect(lua, body(ns, "t2YouBtn"))
    r2_roster = rect(lua, body(ns, "t2Roster"))
    t2_line = rect(lua, body(ns, "t2Line"))
    row2_h = t2_line[1] - (t1_line[1] + 1)
    check(r2_name[1] > t1_line[1], label, "row 2 starts below row 1 divider", r2_name, t1_line)
    check(row2_h >= 46, label, "row 2 grows for two-line label", row2_h)
    check(text(body(ns, "t2Sub")) == long_two, label, "row 2 line 2 fits without truncation", text(body(ns, "t2Sub")))
    check(r2_sub[1] >= r2_name[1] + r2_name[3] and r2_sub[0] + r2_sub[2] <= r2_nights[0] - 12 + EPS,
          label, "row 2 stays inside RAID column", r2_name, r2_sub, r2_nights)
    check(not shown(body(ns, "t2Tip")), label, "row 2 untruncated has no hover tip")
    row2_mid = (t1_line[1] + 1) + row2_h / 2.0
    check(abs((r2_btn[1] + r2_btn[3] / 2.0) - row2_mid) <= 2.5, label, "row 2 Sign up button vertically centered", r2_btn, row2_mid)
    check(r2_nights[0] + r2_nights[2] <= r2_mode[0] and r2_mode[0] + r2_mode[2] <= r2_signed[0]
          and r2_signed[0] + r2_signed[2] <= r2_btn[0] and r2_btn[0] + r2_btn[2] <= r2_roster[0],
          label, "row 2 columns do not overlap", r2_nights, r2_mode, r2_signed, r2_btn, r2_roster)

    # Row 3 (fits in widened RAID column): stays on one line (32 px high), dot separator, no tooltip.
    r3_name, r3_sub = rect(lua, body(ns, "t3Name")), rect(lua, body(ns, "t3Sub"))
    r3_nights = rect(lua, body(ns, "t3Nights"))
    t3_line = rect(lua, body(ns, "t3Line"))
    row3_h = t3_line[1] - (t2_line[1] + 1)
    check(r3_name[1] > t2_line[1], label, "row 3 starts below row 2 divider", r3_name, t2_line)
    check(abs(row3_h - 32) <= 1, label, "fitting row stays 32 px high", row3_h)
    check(text(body(ns, "t3Sub")) == "· " + long_fit, label, "fitting row keeps inline dot separator", text(body(ns, "t3Sub")))
    check(r3_sub[0] > r3_name[0] + r3_name[2] and abs((r3_sub[1] + r3_sub[3] / 2.0) - (r3_name[1] + r3_name[3] / 2.0)) <= 2.5,
          label, "fitting row stays on one line", r3_name, r3_sub)
    check(r3_sub[0] + r3_sub[2] <= r3_nights[0] - 12 + EPS, label, "fitting row stays inside RAID column", r3_sub, r3_nights)
    check(not shown(body(ns, "t3Tip")), label, "fitting row has no hover tip")

    # Recycling: scroll down 2 rows so slot t1 switches from 2-line truncated to 1-line fitting, then scroll back.
    ev(lua, "function(ns) ns.ui.state('raids').scroll = 2 ns.ui.redraw() end", ns)
    check(not errors(ns), label, "scrolled table: no UI errors", errors(ns))
    s1_name, s1_sub = rect(lua, body(ns, "t1Name")), rect(lua, body(ns, "t1Sub"))
    s1_line = rect(lua, body(ns, "t1Line"))
    s2_name = rect(lua, body(ns, "t2Name"))
    check(text(body(ns, "t1Sub")) == "· " + long_fit, label, "recycled t1 now shows fitting 1-line raid", text(body(ns, "t1Sub")))
    check(abs((s1_line[1] - (hd_line[1] + 1)) - 32) <= 1, label, "recycled t1 shrunk back to 32 px")
    check(s1_sub[0] > s1_name[0] + s1_name[2], label, "recycled t1 sub back on line 1", s1_name, s1_sub)
    check(not shown(body(ns, "t1Tip")), label, "recycled t1 hides old truncation tooltip")
    check(s2_name[1] > s1_line[1], label, "recycled t2 sits cleanly below t1", s2_name, s1_line)

    ev(lua, "function(ns) ns.ui.state('raids').scroll = 0 ns.ui.redraw() end", ns)
    b1_line, b2_name = rect(lua, body(ns, "t1Line")), rect(lua, body(ns, "t2Name"))
    check(b1_line[1] - (hd_line[1] + 1) >= 46 and shown(body(ns, "t1Tip")) and b2_name[1] > b1_line[1],
          label, "recycled t1 grows back to 2-line with tooltip and no overlap")


def t_loot(label):
    lua, ns = F.build(label, "d1")
    check(text(body(ns, "rec").label) == "Recording", label, "recording chip")
    check(text(body(ns, "r1It" + "N")) == "[Band of Accuria]", label, "newest first", text(body(ns, "r1ItN")))
    # d1 has a recording raid session with no wishlists section, so the missing-wishlist banner shows above the table
    # and 9 rows fit per page; scroll by 1 to inspect row 10 ("Uploaded") as r9S, then restore scroll = 0.
    check(shown(body(ns, "wlWarn")) and "No wishlist data. /reload to load it" in text(body(ns, "wlWarn").label),
          label, "d1 shows missing wishlist warning banner")
    stat_top = [text(body(ns, "r%dS" % i).label) for i in (1, 3, 5)]
    ev(lua, "function(ns) ns.ui.pst.loot.scroll = 1 ns.ui.redraw() end", ns)
    stat_up = text(body(ns, "r9S").label)
    ev(lua, "function(ns) ns.ui.pst.loot.scroll = 0 ns.ui.redraw() end", ns)
    stat = stat_top + [stat_up]
    check(stat == ["Pending upload", "Needs a decision", "Edited · pending", "Uploaded"], label, "status chips", stat)
    check(text(body(ns, "r1M")) == "MS roll 96", label, "method with roll")
    check(text(body(ns, "r3WN")) == "None yet", label, "needs winner cell")
    check(shown(body(ns, "r1E")) and shown(head(ns, "addRow")), label, "ML edits")
    check(text(side(ns, "nav3Tag").label) == "12", label, "red loot badge", text(side(ns, "nav3Tag").label))
    check(text(head(ns, "pendingChip").label) == "12 pending upload", label, "pending chip")
    ys = [rect(lua, body(ns, "r%dT" % i))[1] for i in (1, 2, 3)]
    check(abs((ys[1] - ys[0]) - 34) < 1, label, "rows 34 px")
    item = rect(lua, body(ns, "r1ItN"))
    win = rect(lua, body(ns, "r1WN"))
    check(item[0] < win[0], label, "item column left of winner")
    # filter
    click(body(ns, "filter2"))
    check(text(body(ns, "r1ItN")) == "[Crown of Destruction]" and not shown(body(ns, "r2T")), label, "Needs winner filter")
    # read-only for raiders
    lua2, ns2 = F._loot_rt(label, ml=False)
    ns2.ui.show("loot")
    check(body(ns2, "r1E") is None or not shown(body(ns2, "r1E")), label, "raider: no edit")
    check(head(ns2, "addRow") is None or not shown(head(ns2, "addRow")), label, "raider: no Add an item")
    check("read-only" in text(body(ns2, "ml")), label, "raider: read-only line")
    ev(lua2, "function(ns) ns.ui.editLoot('%016x') end" % (0xA000 + 11), ns2)
    check(panel(ns2, "edBox") is None or not shown(panel(ns2, "edBox")), label, "raider: no edit panel")
    ns2.ui.show("loot", lua2.table_from({"tab": "review"}))
    mr = foot(ns2, "markReady")
    check(not mr.IsEnabled(mr), label, "raider: can't send")


def t_review_send(label):
    lua, ns = F.build(label, "d3")
    mr = foot(ns, "markReady")
    check(shown(mr) and not mr.IsEnabled(mr), label, "Mark ready disabled while a row needs a winner")
    check(text(body(ns, "st3N")) == "1" and text(body(ns, "st4N")) == "0", label, "counts", text(body(ns, "st3N")), text(body(ns, "st4N")))
    check(text(body(ns, "st4L")) == "changed, with a reason", label, "review 4th tile says changed, with a reason", text(body(ns, "st4L")))
    check(text(body(ns, "ovSec")) == "CHANGES" and text(body(ns, "ov0")) == "No changes.",
          label, "review Changes section and empty state", text(body(ns, "ovSec")), text(body(ns, "ov0")))
    rev_texts = list(ev(lua, """function(ns)
      local out = {}
      for _, w in pairs(ns.ui.win.bodyC.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    check(all("overrid" not in t.lower() for t in rev_texts), label, "review empty state has no override wording", rev_texts)
    check(text(body(ns, "nd1ItN")) == "[Crown of Destruction]" and text(body(ns, "nd1Why")).startswith("No wishlist data."), label, "the row that needs a decision first",
          text(body(ns, "nd1Why")))
    check(text(body(ns, "nd1A1").label) == "MS / OS roll" and text(body(ns, "nd1A2").label) == "Disenchant", label, "its fixes (no Bank: binding unknown)")
    check(any("Testtotem isn't linked to the site." in (text(body(ns, "nl%d" % i).label) or "") for i in range(1, 8) if body(ns, "nl%d" % i) is not None),
          label, "not linked warning")
    check(text(foot(ns, "text")).startswith("Sends as one signed loot list from Testchar"), label, "review footer")
    # Fix -> d2 with the best roll suggested -> Save
    click(body(ns, "nd1A1"))
    st = ns.ui.pst.loot
    check(st.tab == "raid" and st.edit is not None and st.edit.wname == "Teststorm", label, "Fix opens the panel with the top roll", st.edit and st.edit.wname)
    check(text(panel(ns, "edWinner").label) == "Teststorm", label, "winner dropdown")
    sel = panel(ns, "edR1Sel")
    check(shown(sel), label, "top roll selected")
    check(panel(ns, "edGive") is None or not shown(panel(ns, "edGive")), label, "no Give while the loot window is closed")
    click(panel(ns, "edSave"))
    check(st.edit is None, label, "Save closes", errors(ns))
    r = ev(lua, "function(ns) local s = ns.loot.current() for _, r in ipairs(s.rows) do if r.name == 'Crown of Destruction' then return r.wname, r.method, ns.loot.status(r, s) end end end", ns)
    check(tuple(r) == ("Teststorm", "MS", "pending"), label, "row edited", tuple(r))
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    check(foot(ns, "back") is None, label, "Review & send has no Back button")
    mr = foot(ns, "markReady")
    check(mr.IsEnabled(mr), label, "Mark ready enabled once every row has a winner")
    click(mr)
    e = ns.db().outbox["loot:s1"]
    check(e is not None and e.state == "Pending" and e.s.startswith("!BF:loot:v2:"), label, "loot list in the outbox", e and e.state)
    check(shown(body(ns, "marked")), label, "ready banner")
    check(foot(ns, "markReady") is None or not shown(foot(ns, "markReady")), label, "Mark ready replaced once ready")
    sync_btn = foot(ns, "sync")
    check(sync_btn is not None and shown(sync_btn) and text(sync_btn.label) == "Sync now (reloads UI)" and sync_btn.IsEnabled(sync_btn),
          label, "Sync now (reloads UI) button shown after marking ready", sync_btn and text(sync_btn.label))
    # Swapping tabs and returning preserves Ready to send banner and Sync now button (no duplicate Mark ready)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    check(shown(body(ns, "marked")), label, "ready banner persists across tab switches")
    check((foot(ns, "markReady") is None or not shown(foot(ns, "markReady"))) and shown(foot(ns, "sync")),
          label, "Sync now persists across tab switches when nothing new needs marking ready")
    # Adding a new item or editing an existing row unlocks Mark ready to send again
    ev(lua, "function(ns) local s = ns.loot.current() ns.loot.edit(s.rows[1].k, { note = 'updated' }) end", ns)
    ns.ui.redraw()
    check(body(ns, "marked") is None or not shown(body(ns, "marked")), label, "ready banner clears after an edit")
    mr2 = foot(ns, "markReady")
    check(mr2 is not None and shown(mr2) and mr2.IsEnabled(mr2), label, "Mark ready returns when an item is edited")


def t_popup_toast(label):
    lua, ns = F.build(label, "e")
    pop = ns.ui.popup
    check(pop is not None and pop.IsVisible(pop), label, "ML popup shown")
    lf = lua.globals().LootFrame
    pr, lr = rect(lua, pop), rect(lua, lf)
    check(abs(pr[0] - (lr[0] + lr[2] + 16)) < 1 and abs(pr[1] - lr[1]) < 1, label, "docked right of the loot window", pr, lr)
    check(abs(pr[2] - 500) < 1, label, "500 px wide", pr[2])
    c = pop.c.w
    check(text(c.itN) == "[Bonereaver's Edge]" and shown(c.msos) and shown(c.bank) and shown(c.de), label, "MS / OS, Bank, Disenchant")
    check(not c.bank.IsEnabled(c.bank) and c.msos.IsEnabled(c.msos), label, "Bank off while the binding is unknown; MS / OS open without wishlist data")
    toast = ns.ui.toast
    check(toast is not None and toast.IsVisible(toast) and text(toast.c.w.who) == "Testdagger", label, "ML toast on")
    lua.globals().E2E_ADVANCE(5)
    check(not toast.IsVisible(toast), label, "toast fades after 4 s")
    lua.execute("SendChatMessage = function(m, ch) E2E_CHAT = { m, ch } end")
    click(c.msos)
    chat = lua.globals().E2E_CHAT
    check(chat is not None and "MS /roll 100, OS /roll 99" in chat[1], label, "Start MS / OS announces the convention in raid chat")
    check(shown(pop.c.w.promptChip) and text(pop.c.w.promptChip.label).startswith("Prompt open"), label, "prompt chip")
    click(pop.c.w.close)
    check(not pop.IsVisible(pop), label, "close")
    # not the master looter: no popup; raider toast on by default
    lua2, ns2 = F._loot_rt(label, ml=False)
    lua2.globals().E2E_LOOT = lua2.table_from([lua2.table_from({"item": 17076, "name": "Bonereaver's Edge", "quality": 4})])
    lua2.globals().E2E_FIRE("LOOT_OPENED")
    check(ns2.ui.popup is None or not ns2.ui.popup.IsVisible(ns2.ui.popup), label, "no popup for raiders")
    check(ev(lua2, "function(ns) return ns.loot.toastEnabled() end", ns2) is True, label, "raider toast on by default")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testdagger receives loot: |cffa335ee|Hitem:17066::::::::60:::::|h[Drillborer Disk]|h|r.")
    check(ns2.ui.toast is not None and ns2.ui.toast.IsVisible(ns2.ui.toast), label, "raider toast shown by default")
    lua2.globals().E2E_ADVANCE(5)
    check(not ns2.ui.toast.IsVisible(ns2.ui.toast), label, "raider toast fades after 4 s")
    # Settings turns it off, then back on (Settings > Loot)
    ns2.ui.show("set", lua2.table_from({"tab": "loot"}))
    check(body(ns2, "toastToggle").on is True and ns2.db().settings.toast is None, label, "raider toast toggle on by default")
    click(body(ns2, "toastToggle"))
    check(ns2.db().settings.toast is False, label, "toast setting off")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: |cffa335ee|Hitem:17076::::::::60:::::|h[Bonereaver's Edge]|h|r.")
    check(not ns2.ui.toast.IsVisible(ns2.ui.toast), label, "no raider toast when turned off")
    click(body(ns2, "toastToggle"))
    check(ns2.db().settings.toast is True, label, "toast setting on")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: |cffa335ee|Hitem:17076::::::::60:::::|h[Bonereaver's Edge]|h|r.")
    check(ns2.ui.toast is not None and ns2.ui.toast.IsVisible(ns2.ui.toast), label, "raider toast when turned back on")


def t_sync_page(label):
    lua, ns = F.build(label, "f1")
    check(text(body(ns, "tile1C").label) == "Not running", label, "uploader not running")
    check(text(body(ns, "tile2C").label) == "Relay: Testaxe" or text(body(ns, "tile2C").label).startswith("Relay: "), label, "relay chip", text(body(ns, "tile2C").label))
    check(text(body(ns, "d5C").label).startswith("Aging"), label, "loot history: unchanged for 2 days but the uploader confirmed it 3 h ago, so Aging")
    check(text(body(ns, "d1C").label) == "Fresh", label, "raids fresh")
    chips = [text(body(ns, "o%dC" % i).label) for i in (1, 2, 3) if body(ns, "o%dC" % i)]
    check("Pending" in chips and "Conflict" in chips and any(c.startswith("Relayed") for c in chips), label, "outbox states", chips)
    check(text(side(ns, "nav4Tag").label) == "3", label, "amber Sync badge")
    check(text(side(ns, "foot2")).startswith("Relay: "), label, "sidebar relay line", text(side(ns, "foot2")))
    check(text(foot(ns, "text")).startswith("Site data loads on login or reload"), label, "f1 footer")
    check(foot(ns, "close") is None or not shown(foot(ns, "close")), label, "f1 footer has no Close")
    idx = [i for i in (1, 2, 3) if text(body(ns, "o%dC" % i).label) == "Conflict"][0]
    check("Site has Shadow" in text(body(ns, "o%dS" % idx)), label, "conflict says the site's copy")
    click(body(ns, "o%dSite" % idx))
    check(ns.db().outbox["signup:2"] is None, label, "Keep site drops mine")
    click(head(ns, "tab2Hit"))
    check(ns.ui.pst.sync.tab == "outbox" and shown(body(ns, "ob1L")), label, "Outbox tab")
    click(head(ns, "tab3Hit"))
    check(shown(body(ns, "l1")), label, "Log tab")


def t_sync_retry_view(label):
    """R3 (item 2): queued relay strings say they wait for a guildmate with the uploader; the Log lists each retry."""
    lua, ns = F.build(label, "f1-outbox")

    def rows():
        out = {}
        for i in range(1, 9):
            l = body(ns, "ob%dL" % i)
            if l is not None and shown(l):
                out[text(l)] = i
        return out
    r = rows()
    check(set(r) >= {"Signup · Onyxia's Lair", "Guild bank", "Recipes · Alchemy", "Signup · Blackwing Lair"}, label, "outbox rows", sorted(r))
    i = r.get("Signup · Onyxia's Lair")
    check(text(body(ns, "ob%dC" % i).label) == "Waiting for uploader", label, "waiting chip", text(body(ns, "ob%dC" % i).label))
    w = text(body(ns, "ob%dW" % i))
    check(w == "Will retry when a guildmate with the uploader comes online · tried 2 times", label, "retry line", w)
    check(text(body(ns, "ob%dC" % r["Guild bank"]).label) == "Pending", label, "plain pending (bank strings aren't relayed)")
    check(text(body(ns, "ob%dC" % r["Recipes · Alchemy"]).label) == "Sent", label, "sent")
    check(text(body(ns, "ob%dC" % r["Signup · Blackwing Lair"]).label) == "Conflict", label, "conflict")
    # the Status tab's waiting list shows the same state
    click(head(ns, "tab1Hit"))
    st = [text(body(ns, "o%dC" % k).label) for k in range(1, 6) if body(ns, "o%dC" % k) is not None and shown(body(ns, "o%dC" % k).bg)]
    check("Waiting for uploader" in st, label, "status tab waiting chip", st)
    # a relay online: the chip names it
    ev(lua, "function(ns, msg, who) E2E_DELIVER(ns.prefix, msg, 'GUILD', who .. '-Testrealm') end", ns,
       "HI uploader=1 rev=0a1b2c30 t=%d" % (F.T0 - 840), "Testshot")
    click(head(ns, "tab2Hit"))
    i = rows()["Signup · Onyxia's Lair"]
    chip = text(body(ns, "ob%dC" % i).label)
    check(chip in ("Retry · Testshot", "Sending · Testshot"), label, "relay chip", chip)
    check(not errors(ns), label, "f1-outbox errors", errors(ns))
    # Log tab: newest first, retries listed, verified site data below
    lua, ns = F.build(label, "f1-log")
    check(text(body(ns, "logSec")) == "SYNC LOG", label, "sync log section", text(body(ns, "logSec")))
    first = text(body(ns, "g1"))
    check(first.startswith("No guildmate with the uploader online"), label, "newest first", first)
    got = [text(body(ns, "g%d" % k)) for k in range(1, 12) if body(ns, "g%d" % k) is not None and shown(body(ns, "g%d" % k))]
    check(sum(1 for l in got if "(try " in l) == 2 and sum(1 for l in got if l.startswith("No answer from")) == 2, label, "retry attempts logged", got)
    check(shown(body(ns, "dataLogSec")) and shown(body(ns, "l1")), label, "verified site data still listed")
    check(not errors(ns), label, "f1-log errors", errors(ns))



def t_settings(label):
    lua, ns = F.build(label, "settings")
    s = ns.db().settings
    # R3 (item 1): no roll convention and no window scale rows; loot keeps /roll 100 = main spec, /roll 99 = off spec
    check(body(ns, "rollMS") is None and body(ns, "rollOS") is None and body(ns, "rollL") is None, label, "no roll convention row")
    check(body(ns, "scaleSlider") is None and body(ns, "winSec") is None, label, "no window scale row")
    check(s.rollMS is None and s.rollOS is None, label, "no roll settings saved")
    msg = ev(lua, "function(ns) return ns.loot.announce(1) end", ns)
    check("/roll 100 main spec, /roll 99 off spec" in msg, label, "loot roll defaults hard-wired", msg)
    click(body(ns, "locToggle"))
    check(s.location is False, label, "location off")
    click(body(ns, "locToggle"))
    check(s.location is True, label, "location on")
    # Q9: loot toast is on by default for everyone (Settings > Loot); explicit off/on overrides for raiders and senders
    ns.ui.show("set", lua.table_from({"tab": "loot"}))
    check(ev(lua, "function(ns) return ns.loot.canSend() end", ns) is False and s.toast is None and body(ns, "toastToggle").on is True, label, "toast on by default for raiders")
    click(body(ns, "toastToggle"))
    check(s.toast is False and ev(lua, "function(ns) return ns.loot.toastEnabled() end", ns) is False and body(ns, "toastToggle").on is False, label, "toast explicit off for raiders")
    lua.execute("E2E_LEADER = true")
    ns.ui.redraw()
    check(ev(lua, "function(ns) return (ns.loot.canSend()) end", ns) is True and ev(lua, "function(ns) return ns.loot.toastEnabled() end", ns) is False and body(ns, "toastToggle").on is False, label, "toast stays off for sender when explicitly off")
    click(body(ns, "toastToggle"))
    check(s.toast is True and ev(lua, "function(ns) return ns.loot.toastEnabled() end", ns) is True and body(ns, "toastToggle").on is True, label, "toast explicit on")
    lua.execute("GuildaddonDB.settings.toast = nil")
    ns.ui.redraw()
    check(body(ns, "toastToggle").on is True and s.toast is None, label, "toast on by default for the raid leader")


def t_first_run_pages(label):
    """No feed, nothing linked: every page draws without an error."""
    lua, ns = harness.new(label, db="{ chars = {}, outbox = {}, settings = {} }", strict=True)
    harness.login(lua)
    for p in ("home", "chars", "raids", "loot", "sync", "set"):
        ns.ui.show(p)
        for t in ("list", "link", "raids", "mine", "past", "raid", "review", "history", "status", "outbox", "log"):
            ns.ui.show(p, lua.table_from({"tab": t}))
    check(not errors(ns), label, "first run errors", errors(ns))
    # the feed golden (another character's GUID): no crash either
    feed = open(os.path.join(HERE, "..", "contract", "golden", "feed", "feed.v1.lua"), encoding="utf-8").read()
    lua, ns = harness.new(label, guid="Player-1234-0ABCDEF1", t0=1764547200 + 600, feed_lua=feed, strict=True)
    harness.login(lua)
    ev(lua, "function(ns) ns.feed.verifyNow() end", ns)
    for p in ("home", "chars", "raids", "loot", "sync", "set"):
        ns.ui.show(p)
    ev(lua, "function(ns) ns.ui.openRoster(2) ns.ui.openSignup(2) end", ns)
    check(not errors(ns), label, "golden feed errors", errors(ns))


# ---------------------------------------------------------------- text fits (harness font metrics, tests/wowui.lua)
# Every visible string of the window, the loot popup and the toast: a one-line string with a width is not cut (its text
# is no wider than the width); a wrapped string has an explicit height of all its lines (a renderer that doesn't grow an
# unsized string still shows them all); an unsized or wrapped string stays inside the frame that holds it.
TEXT_FITS = r'''
function(roots)
  local W = E2E_WOWUI
  local out = {}
  local isRoot = {}
  for _, r in ipairs(roots) do isRoot[r] = true end
  local function rootOf(o) local x = o._parent while x do if isRoot[x] then return x end x = x._parent end end
  local FS = getmetatable(roots[1]:CreateFontString())
  for _, o in ipairs(W.all) do
    if getmetatable(o) == FS and o._text and o._text ~= "" and o._shown and o._parent and o._parent:IsVisible()
        and o._layer ~= "HIGHLIGHT" and rootOf(o) then
      local key, txt = W.pathOf(o), W.plain(o._text):sub(1, 50)
      local tw = W.measure(o, nil)
      local wrap, w = o._wrap ~= false, o._w or 0
      if not wrap and w > 0 and tw > w + 0.5 then out[#out + 1] = ("cut %s: text %.1f wider than %.1f (%s)"):format(key, tw, w, txt) end
      if wrap and w > 0 then
        local _, th = W.measure(o, w)
        if not (o._h and o._h + 0.5 >= th) then out[#out + 1] = ("wrapped without its height %s: %s < %.1f (%s)"):format(key, tostring(o._h), th, txt) end
      end
      if w == 0 or wrap then
        local e = W.scaleOf(o)
        local l, _, rw = W.rectOf(o)
        local cl, _, cw = W.rectOf(o._parent)
        local tl, tr = l, l + ((w > 0) and rw or tw * e)
        if tr > cl + cw + 0.5 * e or tl < cl - 0.5 * e then
          out[#out + 1] = ("outside its frame %s: %.1f..%.1f, frame %.1f..%.1f (%s)"):format(key, tl / e, tr / e, cl / e, (cl + cw) / e, txt)
        end
      end
    end
  end
  return out
end'''


def text_problems(lua, ns):
    roots = [r for r in (ns.ui.win, ns.ui.popup, ns.ui.bagPopup, ns.ui.toast, ns.ui.rollPrompt) if r is not None]
    roots += [f for f in (list(ns.ui.notes.values()) if ns.ui.notes is not None else [])]
    if not roots:
        return []
    return list(lua.eval(TEXT_FITS)(lua.table_from(roots)).values())


def lines(lua, fs):
    """Lines of a string at its width (harness metrics)."""
    return lua.eval("function(fs) local _, _, n = E2E_WOWUI.measure(fs, fs._w) return n end")(fs)


def t_text_fits(label):
    for f in F.FRAMES:
        lua, ns = F.build(label, f)
        for p in text_problems(lua, ns):
            check(False, label, f, p)
    # the check itself finds a cut string, an unsized wrapped one and one that runs out of its frame
    lua, ns = F.build(label, "settings")
    lua.eval("""function(ns)
      local b = ns.ui.win.body
      local a = b:CreateFontString() a:SetFontObject(ns.ui.K.font(13)) a:SetText("A string far too long for forty units") a:SetWidth(40) a:SetWordWrap(false) a:SetPoint("TOPLEFT", b, "TOPLEFT", 0, 0)
      local c = b:CreateFontString() c:SetFontObject(ns.ui.K.font(13)) c:SetText("one two three four five six") c:SetWidth(40) c:SetWordWrap(true) c:SetPoint("TOPLEFT", b, "TOPLEFT", 0, -20)
      local d = b:CreateFontString() d:SetFontObject(ns.ui.K.font(13)) d:SetText("runs out") d:SetPoint("TOPLEFT", b, "TOPRIGHT", -10, -40)
    end""")(ns)
    found = text_problems(lua, ns)
    check(len(found) == 3 and found[0].startswith("cut ") and found[1].startswith("wrapped without")
          and found[2].startswith("outside"), label, "text check finds planted problems", found)


def t_text_spots(label):
    """The spots the wow-ui-sim renders showed cut or overflowing (owner review, A14 repair round)."""
    # b2: the code help wraps under the 380-wide input, and step 3 starts below it
    lua, ns = F.build(label, "b2")
    hp = body(ns, "codeHelp")
    check(hp.GetWordWrap(hp) and lines(lua, hp) >= 2 and rect(lua, hp)[2] <= 380 + EPS, label, "b2 help wraps at 380", lines(lua, hp))
    hx, hy, hw, hh = rect(lua, hp)
    check(rect(lua, body(ns, "s2Line"))[1] >= hy + hh, label, "b2 help above the step line")
    check(rect(lua, body(ns, "make"))[0] >= hx + 380, label, "b2 button right of the help column")
    # b3: the box holds the whole link string (it breaks anywhere, like the edit box), Select all sits below the box
    lua, ns = F.build(label, "b3")
    box = body(ns, "linkString")
    bx, by, bw_, bh = rect(lua, box)
    need = ev(lua, "function(ns, s, w) return ns.ui.K.textHeight(s, 12, true, w, true) end", ns, text(box), bw_ - 20)
    check(need >= 3 * 12 and bh >= need + 16, label, "b3 box fits the string", need, bh)
    check(rect(lua, body(ns, "selectAll"))[1] >= by + bh, label, "b3 Select all below the box")
    dh = body(ns, "doneHelp")
    check(dh.GetWordWrap(dh) and rect(lua, body(ns, "s3Line"))[1] <= rect(lua, dh)[1], label, "b3 step 4 help wraps below step 3")
    # c3: the officers note wraps inside the pool box, all lines shown
    lua, ns = F.build(label, "c3")
    note, pool = body(ns, "poolNote"), body(ns, "pool")
    nx, ny, nw, nh = rect(lua, note)
    px, py, pw, ph = rect(lua, pool.bg)
    check(lines(lua, note) == 2 and nh >= 2 * 11.5, label, "c3 note on two lines", lines(lua, note), nh)
    check(nx >= px and nx + nw <= px + pw + EPS and ny + nh <= py + ph, label, "c3 note inside the pool box", (nx, ny, nw, nh), (px, py, pw, ph))
    # f1: section names on one line, uncut; the conflict line wraps beside its buttons
    lua, ns = F.build(label, "f1")
    for i in range(1, 6):
        d = body(ns, "d%d" % i)
        check(lines(lua, d) == 1 and not d.IsTruncated(d), label, "f1 site data name fits", text(d))
    idx = [i for i in (1, 2, 3) if text(body(ns, "o%dC" % i).label) == "Conflict"][0]
    sub, keep = body(ns, "o%dS" % idx), body(ns, "o%dSite" % idx)
    sx, sy, sw, sh = rect(lua, sub)
    check(sx + sw <= rect(lua, keep)[0], label, "f1 conflict line left of Keep site")
    check(sy + sh <= rect(lua, body(ns, "o%dLine" % idx))[1], label, "f1 conflict row holds its line")
    # e: the toast is one uncut line; the boss name stays inside, right of the item
    lua, ns = F.build(label, "e")
    t = ns.ui.toast
    tx, ty, tw, th = rect(lua, t)
    item, boss = t.c.w.item, t.c.w.boss
    ix, iy, iw, ih = rect(lua, item)
    bx2 = rect(lua, boss)
    check(text(item) == "[Drillborer Disk]" and not item.IsTruncated(item), label, "e toast item uncut")
    check(tw >= 360 - EPS and ix + iw + 8 <= bx2[0] and bx2[0] + bx2[2] <= tx + tw - 8, label, "e toast fits item and boss", (tx, tw), (ix, iw), bx2)
    check(abs(rect(lua, t.c.w.frame.bg)[2] - tw) < 1, label, "e toast box as wide as the toast")
    # settings: the help lines wrap; each row grows to hold them and keeps its control centred
    lua, ns = F.build(label, "settings")
    for k in ("loc", "toast"):
        ns.ui.show("set", lua.table_from({"tab": "loot" if k == "toast" else "general"}))
        h = body(ns, k + "H")
        hx2, hy2, hw2, hh2 = rect(lua, h)
        check(h.GetWordWrap(h) and hy2 + hh2 <= rect(lua, body(ns, k + "Line"))[1], label, "settings help inside its row", k)
    check(lines(lua, body(ns, "toastH")) >= 2, label, "settings toast help on two lines")
    ty2 = rect(lua, body(ns, "toastL"))[1]
    rowH = rect(lua, body(ns, "toastLine"))[1] - ty2 + 10
    tg = rect(lua, body(ns, "toastToggle"))
    check(abs((tg[1] + tg[3] / 2) - (ty2 - 10 + rowH / 2)) < 1.5, label, "settings toggle centred in the taller row")


def t_tooltip_scale(label):
    """Tooltips from the window take its scale (so their text matches the window), and give the tooltip back as it was."""
    lua, ns = F.build(label, "b1")
    tip, win, uip = lua.globals().GameTooltip, ns.ui.win, lua.globals().UIParent
    check(tip.IsVisible(tip), label, "b1 tooltip shown")
    check(abs(tip.GetEffectiveScale(tip) - win.GetEffectiveScale(win)) < 1e-6, label, "tooltip at the window's scale",
          tip.GetEffectiveScale(tip), win.GetEffectiveScale(win))
    lua.globals().E2E_LEAVE(body(ns, "r4Tip"))
    check(abs(tip.GetScale(tip) - 1) < 1e-9, label, "tooltip scale restored on leave", tip.GetScale(tip))
    # window at 120%: the tooltip follows; hidden another way (window closed): restored too
    ns.db().windowScale = 1.2
    ns.ui.applyScale()
    lua.globals().E2E_ENTER(body(ns, "r4Tip"))
    check(abs(tip.GetEffectiveScale(tip) - win.GetEffectiveScale(win)) < 1e-6, label, "tooltip follows the window scale")
    ns.ui.hide()
    check(not tip.IsVisible(tip) and abs(tip.GetScale(tip) - 1) < 1e-9, label, "tooltip restored when the window closes")
    check(abs(uip.GetEffectiveScale(uip) - 1) < 1e-9, label, "UIParent untouched")


def t_scale_model(label):
    """100% window scale = the mockup's share of the screen (940x640 of 1920x1080) at any client UI scale. The harness draws
    one unit as physical_height / 768 * effective scale pixels, the client's model (Blizzard_SharedXML PixelUtil:
    GetPixelToUIUnitFactor() = 768 / physical height)."""
    lua, ns = F.build(label, "a")
    for ui in (1.0, 0.64, 0.8, 1.15):
        lua.globals().E2E_SET_UISCALE(ui)
        ns.ui.applyScale()
        x, y, w, h = win_px(lua, ns)
        check(abs(w - 940) < 1 and abs(h - 640) < 1, label, "940x640 px at UI scale", ui, w, h)
        base = ev(lua, "function(ns) return ns.ui.baseScale() end", ns)
        check(abs(base - (768 / 1080) / ui) < 1e-9, label, "baseScale = (768/1080) / UIParent effective scale", ui, base)


def t_no_leftovers(label):
    """R3: wording and settings the owner asked to drop are gone from the addon source."""
    root = os.path.join(HERE, "..", "addon")
    for dirpath, _, files in os.walk(root):
        if "Libs" in dirpath:
            continue
        for f in files:
            if f.endswith(".lua"):
                src = open(os.path.join(dirpath, f), encoding="utf-8").read()
                check("(unchanged)" not in src, label, "'(unchanged)' left in", f)
                check("What the addon does" not in src, label, "'What the addon does' left in", f)
                check("rollMS" not in src and "rollOS" not in src, label, "roll convention setting left in", f)
                check("Make link string" not in src, label, "old button label left in", f)



def t_no_bottom_close(label):
    """R4: no page, window or dialog has a bottom Close button; the header or dialog X remains."""
    for f in F.FRAMES:
        lua, ns = F.build(label, f)
        if ns.ui.win and ns.ui.win.IsShown(ns.ui.win) and ns.ui.canvas and ns.ui.canvas.foot:
            check(foot(ns, "close") is None or not shown(foot(ns, "close")), label, f, "footer has no Close")
            close = head(ns, "close")
            check(close is not None and shown(close), label, f, "header X remains")


# ---------------------------------------------------------------- master loot (mockups addon-loot-v1; rules 8-11)
def t_ml_popup(label):
    """R-UI1 (e, e2): the master looter's popup: who sees it, where the lists come from, the rank line with left-out
    raiders, Roll for the tied rank, MS / OS locked, Bank off for bind on pickup, the other items, only for the master
    looter in Master loot."""
    lua, ns = F.build(label, "ml-e")
    pop = ns.ui.popup
    check(shown(pop) and abs(rect(lua, pop)[2] - 500) < 1, label, "ml-e popup 500 px")
    lf = lua.globals().LootFrame
    pr, lr = rect(lua, pop), rect(lua, lf)
    check(abs(pr[0] - (lr[0] + lr[2] + 16)) < 1, label, "ml-e docked right of the loot window")
    check(text(popw(ns, "title")) == "Ragnaros · 3 items to decide", label, "ml-e title", text(popw(ns, "title")))
    check(popw(ns, "mlChip") is None or not shown(popw(ns, "mlChip")), label, "ml-e master looter chip removed")
    check(popw(ns, "eye") is None or not shown(popw(ns, "eye")), label, "ml-e explainer banner removed")
    check(popw(ns, "src") is None or not shown(popw(ns, "src")), label, "ml-e frozen line removed without window")
    # Even when a raid lock window is present, the frozen-status row is not shown in the popup.
    lua.eval("function(ns) local w = ns.feed.get('wishlists') w.window = { from = '2026-12-15T16:00:00Z', ['until'] = '2026-12-16T01:00:00Z' } ns.ui.drawPopup() end")(ns)
    check((popw(ns, "src") is None or not shown(popw(ns, "src"))) and (popw(ns, "srcIc") is None or not shown(popw(ns, "srcIc")))
          and (popw(ns, "srcLine") is None or not shown(popw(ns, "srcLine"))),
          label, "ml-e frozen line removed even with window")
    lua.eval("function(ns) local w = ns.feed.get('wishlists') w.window = nil ns.ui.drawPopup() end")(ns)
    check(text(popw(ns, "itN")) == "[Dragon's Blood Cape]" and text(popw(ns, "itBind")) == "Binds when picked up", label, "ml-e item")
    check([text(popw(ns, "rk%dN" % i)) for i in (1, 2, 3)] == ["1", "2", "4"], label, "ml-e ranks with gaps")
    check(text(popw(ns, "rk1C")) == "3 tied" and text(popw(ns, "rk3C")) == "3 raiders", label, "ml-e counts")
    check([text(popw(ns, "rk1%dN" % j)) for j in (1, 2, 3)] == ["Testaxe", "Testblade", "Testwin"], label, "ml-e names at rank 1")
    ys = [rect(lua, popw(ns, "rk%dBox" % i).bg)[1] for i in (1, 2, 3)]
    check(ys == sorted(ys), label, "ml-e rank rows stacked")
    help_ = text(popw(ns, "lineHelp"))
    for part in ("Testabsent (rank 1) is not in the raid", "Testrime (rank 1) has no wishlist priority", "Teststab (rank 1) is not in the guild",
                 "Testhymn struck it through", "Testlight already received it", "gaps are normal"):
        check(part in help_, label, "ml-e left out", part)
    check(text(popw(ns, "rollBtn").label) == "Roll for the 3 at rank 1" and text(popw(ns, "rollSub")) == "Prompts the 3 (Roll or Pass) · 30 s", label, "ml-e roll")
    ms = popw(ns, "msos")
    check(not ms.IsEnabled(ms) and text(popw(ns, "msosSub")).startswith("Locked: MS / OS opens only after every raider listed here has passed"), label, "ml-e MS / OS locked")
    b = popw(ns, "bank")
    de = popw(ns, "de")
    check(not b.IsEnabled(b) and text(b.c.w.w) == "Testtide" and text(de.c.w.w) == "Testfrost", label, "ml-e Bank off, banker and enchanter")
    check(popw(ns, "bankSub") is None or not shown(popw(ns, "bankSub")), label, "ml-e bank help paragraph removed")
    check(text(popw(ns, "q1N")) == "[Sulfuras, Hand of Ragnaros]" and text(popw(ns, "q1Tag")) == "Council item", label, "ml-e council item queued")
    check(text(popw(ns, "q2Tag")) == "Not on any list · BoE" and shown(popw(ns, "q2Open")), label, "ml-e BoE item queued")
    trk = popw(ns, "tracker")
    check((popw(ns, "foot") is None or not shown(popw(ns, "foot"))) and text(trk.label) == "Open loot tracker", label, "ml-e tracker link")
    br, der, trkr, qtr = rect(lua, b), rect(lua, de), rect(lua, trk), rect(lua, popw(ns, "queueTop"))
    # Open loot tracker sits on the Bank / Disenchant row (above the queue divider) and never overlaps Bank or DE.
    check(trkr[1] + trkr[3] <= qtr[1] + 1, label, "ml-e tracker above queue divider", trkr, qtr)
    check(not rects_overlap(br, der) and not rects_overlap(br, trkr) and not rects_overlap(der, trkr), label, "ml-e bank/de/tracker no overlap", br, der, trkr)
    check(abs((trkr[1] + trkr[3] / 2) - (der[1] + der[3] / 2)) <= 2, label, "ml-e tracker vertically centered with DE", trkr, der)
    check(popw(ns, "close") is not None and shown(popw(ns, "close")), label, "ml-e popup has a close X")
    # the council item: Open shows the council's choice of any raid member
    click(popw(ns, "q1Open"))
    check(text(popw(ns, "itN")) == "[Sulfuras, Hand of Ragnaros]" and shown(popw(ns, "councilDD")), label, "ml-e council: pick the council's choice")
    rec = popw(ns, "councilRec")
    check(not rec.IsEnabled(rec), label, "ml-e council: nothing to record before a pick")
    click(popw(ns, "councilDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testtotem') end", ns))
    click(popw(ns, "councilRec"))
    r = ev(lua, "function(ns) for _, r in ipairs(ns.loot.current().rows) do if r.item == %d then return r.decision, r.wname end end end" % F.SULFURAS, ns)
    check(tuple(r) == ("council", "Testtotem"), label, "ml-e council recorded for a raider without priority", tuple(r))
    check(text(popw(ns, "title")) == "Ragnaros · 2 items to decide"
          and "Testtotem" in text(popw(ns, "d1Tag")) and "Council" in text(popw(ns, "d1Tag")),
          label, "ml-e decided item leaves the list to decide", text(popw(ns, "d1Tag")))
    # e2: bind on equip, nobody listed
    lua, ns = F.build(label, "ml-e2")
    check(text(popw(ns, "title")) == "Ragnaros · 2 items to decide" and text(popw(ns, "itBind")) == "Binds when equipped", label, "ml-e2 item")
    check(text(popw(ns, "noLine").label).startswith(ns.ui.K.paint("ink", "No raid member here has this on a locked list.")), label, "ml-e2 nobody listed")
    ms, b = popw(ns, "msos"), popw(ns, "bank")
    check(ms.IsEnabled(ms) and b.IsEnabled(b) and (popw(ns, "bankSub") is None or not shown(popw(ns, "bankSub"))), label, "ml-e2 MS / OS and Bank on")
    check(text(popw(ns, "msosSub")) == "Every raider gets MS / OS / Pass · 30 s" and (popw(ns, "msosHelp") is None or not shown(popw(ns, "msosHelp"))),
          label, "ml-e2 MS / OS copy")
    click(b)
    r = ev(lua, "function(ns) for _, r in ipairs(ns.loot.current().rows) do if r.item == %d then return r.decision, r.wname end end end" % F.BINDINGS, ns)
    check(tuple(r) == ("bank", "Testtide") and len(F._py(lua.globals().E2E_GIVEN)) == 1, label, "ml-e2 Bank gives to the banker", tuple(r))
    # never for raiders, never in group loot
    lua2, ns2 = F._ml_rt(label, ml=False)
    F.loot_frame(lua2)
    F.ml_loot(lua2, [F.CAPE])
    check(ns2.ui.popup is None or not shown(ns2.ui.popup), label, "no popup for a raider")
    lua3, ns3 = F._ml_rt(label)
    lua3.execute("E2E_LOOT_METHOD = 'group'")
    F.ml_loot(lua3, [F.CAPE])
    check(ns3.ui.popup is None or not shown(ns3.ui.popup), label, "no popup in group loot")
    check(not errors(ns), label, "ml-e errors", errors(ns))


def t_ml_rounds(label):
    """R-UI2 (e-pass, e-pass-done, e-pass-override): the open round, everyone passed, and the override with its reason."""
    lua, ns = F.build(label, "ml-e-pass")
    check(text(popw(ns, "promptChip").label) == "Prompt open · 0:12", label, "e-pass prompt chip", text(popw(ns, "promptChip").label))
    check(text(popw(ns, "secL")) == "LISTED RAIDERS HERE NOW · RANK 1" and text(popw(ns, "secLR")) == "1 of 3 passed", label, "e-pass head", text(popw(ns, "secLR")))
    st = [(text(popw(ns, "pr%d1N" % i)), text(popw(ns, "pr%dS" % i).label)) for i in (1, 2, 3)]
    check(st == [("Testaxe", "Passed"), ("Testblade", "Rolled 64"), ("Testwin", "Waiting")], label, "e-pass statuses", st)
    check(text(popw(ns, "tlL")) == "0:12 left", label, "e-pass seconds left")
    check(text(popw(ns, "msosSub")) == "Locked until Testwin passes" and shown(popw(ns, "override")), label, "e-pass locked, override", text(popw(ns, "msosSub")))
    check(text(popw(ns, "override").label) == "Override and start…", label, "e-pass override link")
    lua, ns = F.build(label, "ml-e-pass-done")
    check(text(popw(ns, "promptChip").label) == "Prompt closed" and text(popw(ns, "secLR")) == "3 of 3 passed", label, "e-pass-done head")
    st = [(text(popw(ns, "pr%d1N" % i)), text(popw(ns, "pr%dS" % i).label)) for i in (1, 2, 3)]
    check(st == [("Testchar", "Passed"), ("Testknife", "Passed"), ("Testspark", "Passed (time ran out)")], label, "e-pass-done statuses", st)
    ms = popw(ns, "msos")
    check(ms.IsEnabled(ms) and text(popw(ns, "msosSub")) == "Everyone listed passed · every raider gets MS / OS / Pass", label, "e-pass-done MS / OS unlocked")
    check(popw(ns, "override") is None or not shown(popw(ns, "override")), label, "e-pass-done no override needed")
    click(ms)
    k = F.row_k(lua, ns, F.CAPE)
    check(ev(lua, "function(ns, k) local p = ns.ml.state(k).prompt return p and p.kind end", ns, k) == "B", label, "e-pass-done MS / OS for every raider")
    # override: the reason gates Start
    lua, ns = F.build(label, "ml-e-pass")
    click(popw(ns, "override"))
    d = ns.ui.popup.dc.w
    check(shown(d.ovTitle) and text(d.ovTitle) == "Start the MS / OS roll anyway?", label, "e-pass-override dialog")
    check(text(d.ovWarn.label).startswith(ns.ui.K.paint("ink", "Testwin has this on a list and hasn't passed.")), label, "e-pass-override who hasn't passed", text(d.ovWarn.label))
    check(text(d.ovReasonL) == "Reason · required" and text(d.ovSub) == "Start is off until a reason is typed", label, "e-pass-override labels")
    check("public loot record on the website" in text(d.ovHelp), label, "e-pass-override: reasons are public")
    check(not d.ovStart.IsEnabled(d.ovStart), label, "e-pass-override Start off without a reason")
    for t, ok in (("ab", False), ("   ", False), ("x" * 201, False), ("abc", True), ("y" * 200, True)):
        ev(lua, "function(ns, t) local eb = ns.ui.popup.dc.w.ovReason eb:SetFocus() eb:SetText('') E2E_TYPE(eb, t) end", ns, t)
        check(bool(d.ovStart.IsEnabled(d.ovStart)) == ok, label, "e-pass-override reason", len(t), ok)
    lua, ns = F.build(label, "ml-e-pass-override")
    d = ns.ui.popup.dc.w
    check(d.ovStart.IsEnabled(d.ovStart), label, "e-pass-override Start on with a reason")
    click(d.ovStart)
    k = F.row_k(lua, ns, F.CAPE)
    check(ev(lua, "function(ns, k) local p = ns.ml.state(k).prompt return p and p.kind end", ns, k) == "B", label, "e-pass-override MS / OS started")
    check(ns.ui.popup.dc.w.ovTitle is None or not shown(ns.ui.popup.dc.w.ovTitle), label, "e-pass-override dialog closed")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Teststorm rolls 52 (1-100)")
    lua.globals().E2E_ADVANCE(31)
    r = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.wname, r.reason end", ns, k)
    check(tuple(r) == ("ms-roll", "Teststorm", "Testwin is away from keyboard and said in raid chat he doesn't need it."), label, "e-pass-override reason recorded", tuple(r))


def t_ml_prompt(label):
    """R-UI3 (e-raider, d2-raider, d2-raider-min): the raider's prompt: countdown, Roll / Pass or MS / OS / Pass, minimize,
    no close, vanishes at its time; notes for raiders who are not prompted."""
    lua, ns = F.build(label, "ml-e-raider")
    rp = ns.ui.rollPrompt
    check(shown(rp) and abs(rect(lua, rp)[2] - 460) < 1, label, "e-raider prompt 460 px")
    check(text(promptw(ns, "title")) == "Roll for loot" and text(promptw(ns, "tag").label) == "ONLY RAIDERS LISTED FOR THIS ITEM", label, "e-raider head")
    check(promptw(ns, "close") is None and shown(promptw(ns, "minimize")), label, "e-raider minimize, no close")
    body_ = text(promptw(ns, "body"))
    check("Testchar, this is" in body_ and "rank 4" in body_ and "on your wishlist. You're tied with Testknife and Testspark." in body_, label, "e-raider text", body_)
    check(text(promptw(ns, "tlL")) == "0:22 left", label, "e-raider countdown", text(promptw(ns, "tlL")))
    check(text(promptw(ns, "roll").label) == "Roll (/roll)" and text(promptw(ns, "pass").label) == "Pass", label, "e-raider Roll / Pass")
    check("You can minimize this window but not close it." in text(promptw(ns, "help")) and "No answer by the end counts as Pass." in text(promptw(ns, "help")), label, "e-raider help")
    check(ns.ui.notes is None, label, "e-raider no passive drop notes shown")
    click(promptw(ns, "minimize"))
    check(shown(promptw(ns, "restore")) and not shown(promptw(ns, "roll")) and abs(rect(lua, rp)[2] - 380) < 1, label, "e-raider minimized")
    lua.globals().E2E_ADVANCE(23)
    check(not shown(rp), label, "e-raider minimized prompt vanishes at its time")
    lua, ns = F.build(label, "ml-d2-raider")
    check(text(promptw(ns, "tag").label) == "EVERY RAIDER" and text(promptw(ns, "bind")) == "Binds when equipped", label, "d2-raider head")
    check([text(promptw(ns, k).label) for k in ("ms", "os", "pass")] == ["MS (/roll 100)", "OS (/roll 99)", "Pass"], label, "d2-raider buttons")
    check("Your roll is read from raid chat." in text(promptw(ns, "help")), label, "d2-raider help")
    click(promptw(ns, "ms"))
    check(F._py(lua.globals().E2E_ROLLS) == [{"lo": 1, "hi": 100}] and not shown(ns.ui.rollPrompt), label, "d2-raider MS rolls 1-100 and closes prompt")
    lua, ns = F.build(label, "ml-d2-raider-min")
    check(text(promptw(ns, "mN")) == "[Arcanist Bindings]" and text(promptw(ns, "mS")) == " · MS / OS" and text(promptw(ns, "mL")) == "0:12",
          label, "d2-raider-min", text(promptw(ns, "mS")))
    click(promptw(ns, "restore"))
    check(shown(promptw(ns, "ms")) and promptw(ns, "ms").IsEnabled(promptw(ns, "ms")), label, "d2-raider-min restores")
    click(promptw(ns, "pass"))
    check(not shown(ns.ui.rollPrompt), label, "d2-raider-min Pass closes prompt immediately")


def t_ml_tracker(label):
    """R-UI4 (d2): decisions on This raid, the edit panel with live MS / OS roll, and destination-change note-as-reason."""
    lua, ns = F.build(label, "ml-d2")
    win = rect(lua, ns.ui.win)
    pnl = rect(lua, ns.ui.lootPanel)
    check(shown(ns.ui.lootPanel) and pnl[0] >= win[0] + win[2] + 15 and pnl[0] + pnl[2] <= 1920, label, "d2 panel right of the window", pnl, win)
    hd = [text(body(ns, "hd%d" % i)) for i in range(1, 7)]
    check(hd == ["TIME", "BOSS", "ITEM", "DESTINATION", "DECISION", "STATUS"], label, "d2 columns", hd)
    cells = {text(body(ns, "r%dItN" % i)): (text(body(ns, "r%dWN" % i)), text(body(ns, "r%dM" % i))) for i in range(1, 9) if body(ns, "r%dItN" % i) is not None}
    check(cells["[Dragon's Blood Cape]"] == ("Testwin", "Changed · was Testaxe"), label, "d2 changed row", cells["[Dragon's Blood Cape]"])
    check(cells["[Staff of Dominance]"][1] == "Rank 1 · only one" and cells["[Arcanist Leggings]"][1] == "Rank 2 roll · 61", label, "d2 rank rows")
    check(cells["[Felheart Belt]"] == ("Guild bank", "Bank") and cells["[Cauterizing Band]"] == ("Disenchant", "Disenchant"), label, "d2 bank and disenchant rows")
    check(cells["[Striker's Mark]"] == ("Testtotem", "MS roll · 77") and cells["[Arcanist Bindings]"][0] == "None yet", label, "d2 MS row, undecided row")
    check(text(panel(ns, "edMsL")) == "MS / OS roll" and text(panel(ns, "edMsR")) == "Nobody here has it on a locked list", label, "d2 MS / OS head")
    st_ = panel(ns, "edMsStart")
    check(text(st_.label) == "Start MS / OS roll for everyone" and not st_.IsEnabled(st_) and text(panel(ns, "edMsSub")) == "Running · 30 s", label, "d2 running")
    check(text(panel(ns, "edTlL")) == "0:12 left", label, "d2 countdown")
    rolls = [(text(panel(ns, "edR%dN" % i)), text(panel(ns, "edR%dK" % i).label), text(panel(ns, "edR%dV" % i))) for i in range(1, 5)]
    check(rolls == [("Testtotem", "MS", "88"), ("Testmend", "MS", "41"), ("Testrime", "OS", "97"), ("Teststorm", "Pass", "")], label, "d2 rolls heard", rolls)
    check(text(panel(ns, "edRollsHelp")) == "Any MS roll beats every OS roll. Testtotem leads with MS 88.", label, "d2 leader")
    opts = [text(panel(ns, "edO%dL" % i)) for i in range(1, 7)]
    check(opts == ["Wishlist rank", "MS roll", "OS roll", "Council", "Bank", "Disenchant"], label, "d2 decisions", opts)
    check(text(panel(ns, "edO1D")) == "Off: no list here has it." and text(panel(ns, "edO5D")) == "Bind-on-equip only. To the banker, Testtide.", label, "d2 rules")
    check(text(panel(ns, "edWinner").label) == "Testtotem" and text(panel(ns, "edGive").label) == "Give to Testtotem", label, "d2 destination, Give")
    check(text(panel(ns, "edSave").label) == "Save only" and shown(panel(ns, "edRemove")), label, "d2 Save only, Remove")
    # Decided row: no Override… button; Save only and Remove remain.
    k = F.row_k(lua, ns, F.CAPE)
    ev(lua, "function(ns, k) ns.ui.editLoot(k) end", ns, k)
    check(panel(ns, "edOverride") is None or not shown(panel(ns, "edOverride")), label, "d2 no Override… button on a decided row")
    check(shown(panel(ns, "edSave")) and shown(panel(ns, "edRemove")), label, "d2 decided row keeps Save only and Remove")
    lua, ns = F.build(label, "ml-d2-override")
    check(text(panel(ns, "edItem")) == "[Arcanist Leggings]", label, "d2-override edit item head")
    check(text(panel(ns, "edWinner").label) == "Testcurse"
          and "required: why it changes" in text(panel(ns, "edNoteL"))
          and text(panel(ns, "edNoteR")) == "Visible to members once wishlists lock",
          label, "d2-override destination changed, required note labels", text(panel(ns, "edNoteL")), text(panel(ns, "edNoteR")))
    sv = panel(ns, "edSave")
    check(sv.IsEnabled(sv) and (panel(ns, "edNoteHelp") is None or not shown(panel(ns, "edNoteHelp"))),
          label, "d2-override Save only enabled with filled note and no helper line")
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote eb:SetFocus() eb:SetText('') E2E_TYPE(eb, 'no') end", ns)
    check(not sv.IsEnabled(sv) and shown(panel(ns, "edNoteHelp")), label, "d2-override Save only off with 2 characters")
    ev(lua, "function(ns, t) local eb = ns.ui.lootPanel.c.w.edNote eb:SetText('') E2E_TYPE(eb, t) end", ns, "Testfrost left the raid before the item was given.")
    check(sv.IsEnabled(sv), label, "d2-override Save only re-enabled with 3+ characters")
    click(sv)
    k = F.row_k(lua, ns, 16796)
    r = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.wname, r.overFrom, r.reason, r.note end", ns, k)
    check(tuple(r) == ("override", "Testcurse", "Testfrost", "Testfrost left the raid before the item was given.", "Testfrost left the raid before the item was given."),
          label, "d2-override saved with note as reason", tuple(r))
    cells = {text(body(ns, "r%dItN" % i)): text(body(ns, "r%dM" % i)) for i in range(1, 9) if body(ns, "r%dItN" % i) is not None}
    check(cells["[Arcanist Leggings]"] == "Changed · was Testfrost", label, "d2-override shows Changed · was Testfrost on This raid", cells["[Arcanist Leggings]"])
    check(not shown(ns.ui.lootPanel), label, "d2-override closed")
    # a destination without wishlist priority: recorded as MS / OS with reason when saved via edit panel
    ev(lua, """function(ns, k)
      ns.ui.editLoot(k)
      local st = ns.ui.state('loot')
      st.edit.decision = 'os-roll'
      st.edit.wname, st.edit.wclass = 'Teststorm', 'SHAMAN'
      st.edit.winner = ns.loot.member('Teststorm')
      st.edit.note = 'Testcurse traded it to Teststorm for off-spec.'
      ns.ui.redraw()
    end""", ns, k)
    click(panel(ns, "edSave"))
    r2 = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.method, r.wname, r.overFrom, r.reason end", ns, k)
    check(tuple(r2) == ("os-roll", "OS", "Teststorm", "Testcurse", "Testcurse traded it to Teststorm for off-spec."),
          label, "d2-override no priority: recorded as OS roll with reason", tuple(r2))


def t_ml_skip_reason(label):
    """R17 in the tracker (d2): a first decision that skips listed raiders who haven't passed, or the best rank left,
    shows the override's reason field and saves only with a 3-200 character reason; the popup's Disenchant opens it."""
    lua, ns = F.build(label, "ml-e")             # the cape: rank 1 Testaxe, Testblade, Testwin haven't passed
    k = F.row_k(lua, ns, F.CAPE)
    F.popup_click(lua, ns, "de")
    check(ev(lua, "function(ns, k) return ns.loot.row(k).decision end", ns, k) is None, label, "R17 popup Disenchant not recorded while locked")
    check(shown(ns.ui.lootPanel) and shown(panel(ns, "edReasonL")), label, "R17 popup Disenchant opens the panel with the reason field")
    check(text(panel(ns, "edReasonL")) == "Reason · required" and text(panel(ns, "edReasonR")) == "Shown in the public loot record on the website",
          label, "R17 reason labels as in the override dialog")
    check(text(panel(ns, "edReasonH")).startswith("Listed raiders come first: Testaxe, Testblade, Testwin, ")
          and "Saving now requires a reason." in text(panel(ns, "edReasonH"))
          and "overrid" not in text(panel(ns, "edReasonH")).lower(),
          label, "R17 who comes first (no override wording)", text(panel(ns, "edReasonH")))
    check(text(panel(ns, "edWinner").label) == "Testfrost", label, "R17 Disenchant shows the enchanter", text(panel(ns, "edWinner").label))
    sv = panel(ns, "edSave")
    check(not sv.IsEnabled(sv), label, "R17 Save off without a reason")
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edReason eb:SetFocus() eb:SetText('') E2E_TYPE(eb, 'no') end", ns)
    check(not sv.IsEnabled(sv), label, "R17 Save off with 2 characters")
    ev(lua, "function(ns, t) local eb = ns.ui.lootPanel.c.w.edReason eb:SetText('') E2E_TYPE(eb, t) end", ns, "Nobody listed is still here for it.")
    check(sv.IsEnabled(sv), label, "R17 Save on with a reason")
    click(sv)
    r = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.reason end", ns, k)
    check(tuple(r) == ("disenchant", "Nobody listed is still here for it."), label, "R17 saved with its reason", tuple(r))
    # Wishlist rank below the best rank left asks for the reason; the best rank doesn't
    lua, ns = F.build(label, "ml-e")
    k = F.row_k(lua, ns, F.CAPE)
    pick = "function(ns, k, n) ns.ui.editLoot(k, 'rank-roll') local st = ns.ui.state('loot') st.edit.wname = n ns.ui.redraw() end"
    ev(lua, pick, ns, k, "Testcurse")
    check(shown(panel(ns, "edReasonL")) and text(panel(ns, "edReasonH")).startswith("Rank 1 comes first: Testaxe, Testblade, Testwin."), label, "R17 rank 2 asks for a reason",
          text(panel(ns, "edReasonH")))
    ev(lua, pick, ns, k, "Testaxe")
    check(not shown(panel(ns, "edReasonL")) and panel(ns, "edSave").IsEnabled(panel(ns, "edSave")), label, "R17 rank 1 needs no reason")


def t_ml_review(label):
    """R-UI5 (d3): only the items that still need a decision, each with its fixes; every override with its reason."""
    lua, ns = F.build(label, "ml-d3")
    tiles = [(text(body(ns, "st%dN" % i)), text(body(ns, "st%dL" % i))) for i in range(1, 5)]
    check(tiles == [("8", "items recorded"), ("6", "decided"), ("2", "need a decision"), ("1", "changed, with a reason")], label, "d3 tiles", tiles)
    check(text(body(ns, "needSec")) == "NEEDS A DECISION" and text(body(ns, "needSecR")) == "Sending unlocks when this list is empty", label, "d3 section")
    rows_ = [(text(body(ns, "nd%dItN" % i)), text(body(ns, "nd%dWhy" % i))) for i in (1, 2)]
    check(rows_ == [("[Sulfuras, Hand of Ragnaros]", "Council item. Pick the destination the officers chose."),
                    ("[Arcanist Bindings]", "Not on any list here. Bind on equip.")], label, "d3 only undecided", rows_)
    check(body(ns, "nd3ItN") is None or not shown(body(ns, "nd3ItN")), label, "d3 nothing decided listed")
    check(text(body(ns, "nd1A1").label) == "Pick destination", label, "d3 council fix")
    check([text(body(ns, "nd2A%d" % j).label) for j in (1, 2, 3)] == ["MS / OS roll", "Bank", "Disenchant"], label, "d3 BoE fixes")
    check(text(body(ns, "ovSec")) == "CHANGES", label, "d3 changes section")
    d3_texts = list(ev(lua, """function(ns)
      local out = {}
      for _, w in pairs(ns.ui.win.bodyC.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    check(all("overrid" not in t.lower() for t in d3_texts), label, "d3 Review & send has no override wording", d3_texts)
    check(text(body(ns, "ov1ItN")) == "[Dragon's Blood Cape]" and text(body(ns, "ov1R")).startswith("Reason: Testaxe left the raid before the item was given."),
          label, "d3 override reason", text(body(ns, "ov1R")))
    check(text(body(ns, "ov1From")) == "Testaxe" and text(body(ns, "ov1To")) == "Testwin", label, "d3 override from and to")
    check(any("Testtotem isn't linked to the site." in (text(body(ns, "nl%d" % i).label) or "") for i in range(1, 8) if body(ns, "nl%d" % i) is not None),
          label, "d3 not linked warning")
    check("Bank and Disenchant strike nothing." in text(body(ns, "strike")), label, "d3 strike rule")
    mr = foot(ns, "markReady")
    check(not mr.IsEnabled(mr), label, "d3 sending locked while items need a decision")
    click(body(ns, "nd2A2"))                    # Bank the bindings
    check(text(body(ns, "st3N")) == "1" and text(body(ns, "nd1ItN")) == "[Sulfuras, Hand of Ragnaros]" and
          (body(ns, "nd2ItN") is None or not shown(body(ns, "nd2ItN"))), label, "d3 the banked item leaves the list")
    click(body(ns, "nd1A1"))                    # Pick destination: the panel with Council chosen
    check(ns.ui.pst.loot.tab == "raid" and ns.ui.pst.loot.edit.decision == "council", label, "d3 Pick destination opens Council")


def t_ml_settings(label):
    """R-UI6 (settings-loot): Banker and Enchanter picked from guild members, kept for the account; no roll window."""
    lua, ns = F.build(label, "ml-settings-loot")
    tabs = [text(head(ns, "tab%d" % i)) if head(ns, "tab%d" % i) is not None else None for i in (1, 2, 3)]
    check(text(body(ns, "mlSec")) == "MASTER LOOTER", label, "settings-loot section")
    check(text(body(ns, "bankerDD").label) == "Testtide" and text(body(ns, "bankerDD").extra) == "Guild member · in raid", label, "settings-loot banker",
          text(body(ns, "bankerDD").extra))
    check(text(body(ns, "enchanterDD").label) == "Testfrost" and text(body(ns, "bankerR")) == "Pick from guild members", label, "settings-loot enchanter")
    check(text(body(ns, "bankerH")) == "Bank gives the item straight to this character. Bank is offered only for bind-on-equip items.", label, "settings-loot banker help")
    check("you give the item by hand" in text(body(ns, "mlInfo").label), label, "settings-loot by hand")
    d = F.dump_json(lua)
    check(not any("Roll window" in t or "30 s" in t for t in texts(d)), label, "settings-loot has no roll window")
    click(body(ns, "enchanterDD"))
    names = [it.text for it in ev(lua, "function(ns) return ns.ui.K.menu() end", ns)["items"].values() if it.text]
    check(names[:1] == ["Nobody"] and "Testaxe" in names and "Testabsent  (offline)" in names, label, "settings-loot guild members", names)
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testaxe') end", ns))
    check(ns.db().settings.enchanter == "Testaxe" and text(body(ns, "enchanterDD").label) == "Testaxe", label, "settings-loot enchanter saved")
    click(body(ns, "bankerDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Nobody') end", ns))
    check(ns.db().settings.banker is None, label, "settings-loot banker cleared")
    # 6b: large guild roster -> online before offline (alphabetical within each group), searchable, capped height & scrollable
    lua.execute("""
      local big = {}
      for i = 1, 12 do big[#big + 1] = { string.format("Offchar%02d-Testrealm", i), "Member", "MAGE", false } end
      for i = 1, 12 do big[#big + 1] = { string.format("Onchar%02d-Testrealm", i), "Member", "WARRIOR", true } end
      big[#big + 1] = { "Alphaon-Testrealm", "Member", "PRIEST", true }
      big[#big + 1] = { "Alphaoff-Testrealm", "Member", "ROGUE", false }
      GetNumGuildMembers = function() return #big end
      GetGuildRosterInfo = function(i) local x = big[i] return x[1], x[2], 1, 60, x[3], "Zone", "", "", x[4], 0, x[3] end
    """)
    ns.ui.redraw()
    click(body(ns, "bankerDD"))
    menu = ev(lua, "function(ns) return ns.ui.K.menu() end", ns)
    names = [it.text for it in menu["items"].values() if it.text]
    check(names[0] == "Nobody" and names[1] == "Alphaon" and names[13] == "Onchar12" and names[14] == "Alphaoff  (offline)",
          label, "settings-loot picker online-first alphabetical", names[:16])
    # Capped height (~240px list + 36px search + 5px bottom = 281px) and scrollable with scrollbar
    mh = rect(lua, menu)[3]
    check(mh <= 290 and menu.scrollRange > 0 and shown(menu.canvas.w.sbTrack) and shown(menu.canvas.w.sbThumb),
          label, "settings-loot picker capped height and scrollbar", mh, menu.scrollRange)
    # Mousewheel scrolls the list
    ev(lua, "function(ns) E2E_WHEEL(ns.ui.K.menu().scroll, -1) end", ns)
    check(menu.scrollPos > 0 and menu.scroll.GetVerticalScroll(menu.scroll) == menu.scrollPos,
          label, "settings-loot picker mousewheel scrolls", menu.scrollPos)
    # Search box filters live (case-insensitive, plain substring not Lua patterns)
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:SetText('') E2E_TYPE(eb, 'alpha') end", ns)
    fnames = [it.text for it in menu["items"].values() if it.text]
    check(fnames == ["Alphaon", "Alphaoff  (offline)"], label, "settings-loot picker live filter", fnames)
    # Plain find: "." must not act as a wildcard pattern
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:SetText('') E2E_TYPE(eb, '.') end", ns)
    fnames = [it.text for it in menu["items"].values() if it.text]
    check(fnames == ["No matches"], label, "settings-loot picker plain substring filter", fnames)
    # Nobody matches "nob"
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:SetText('') E2E_TYPE(eb, 'NOB') end", ns)
    fnames = [it.text for it in menu["items"].values() if it.text]
    check(fnames == ["Nobody"], label, "settings-loot picker Nobody matches filter", fnames)
    # Escape clears non-empty search text first (stays open), second Escape closes menu
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:GetScript('OnEscapePressed')(eb) end", ns)
    check(menu.IsShown(menu) and ev(lua, "function(ns) return ns.ui.K.menu().canvas.w.search:GetText() end", ns) == "",
          label, "settings-loot picker Escape clears search")
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:GetScript('OnEscapePressed')(eb) end", ns)
    check(not menu.IsShown(menu), label, "settings-loot picker Escape closes when empty")
    # Pick after filtering saves properly
    click(body(ns, "bankerDD"))
    ev(lua, "function(ns) local eb = ns.ui.K.menu().canvas.w.search eb:SetText('') E2E_TYPE(eb, 'alphaoff') end", ns)
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Alphaoff  (offline)') end", ns))
    check(ns.db().settings.banker == "Alphaoff" and not menu.IsShown(menu), label, "settings-loot picker filtered pick saved")
    check(not errors(ns), label, "settings-loot errors", errors(ns))


# ---------------------------------------------------------------- UI polish 2 (approved batch)
FRIZ, ARIALN = "Fonts\\FRIZQT__.TTF", "Fonts\\ARIALN.TTF"


def kcol(lua, ns, c):
    return tuple(round(v, 3) for v in ev(lua, "function(ns, c) return { ns.ui.K.col(c) } end", ns, c).values())[:3]


def tex_col(lua, t):
    return tuple(round(v, 3) for v in ev(lua, "function(t) local c = t._color or t._vertex or { 1, 1, 1 } return { c[1], c[2], c[3] } end", t).values())


def fs_col(o):
    return tuple(round(v, 3) for v in o.GetTextColor(o))[:3]


def font_file(o):
    return o.GetFont(o)[0]


def polish_rt(label, static=(3,), drop_me=(), place_me=None, names=None):
    """The c1 data with the raids in `static` set to mode "static"; Testchar left out of the rosters (and sign-ups) of the
    groups in drop_me, or placed in party place_me[group] (not signed up: an officer put them there)."""
    place_me = place_me or {}
    raids = [dict(r, mode="static" if r["group"] in static else "open", name=(names or {}).get(r["group"], r["name"])) for r in F.RAIDS]
    ros = []
    for r in F.rosters()["rosters"]:
        g = r["group"]
        ms = [m for m in r["members"] if not (m["name"] == "Testchar" and (g in drop_me or g in place_me))]
        if g in place_me:
            ms.append(F.member("Testchar", place_me[g], 5, signed=False))
        ros.append({"group": g, "members": ms})
    signups = [s for s in F.me_section()["signups"] if s["group"] not in drop_me and s["group"] not in place_me]
    t = F.T0 - 540
    secs = []
    for sec in F.feed(t, F.T0 - 600, me=F.me_section(signups=signups)):
        if sec["name"] == "raids":
            sec = F.section("raids", "guild", t, {"raids": raids})
        elif sec["name"] == "rosters":
            sec = F.section("rosters", "guild", t, {"rosters": ros})
        secs.append(sec)
    return F._runtime(label, feed_secs=secs)


def visible_labels(ns, canvas):
    out = []
    for k, w in canvas.w.items():
        lb = getattr(w, "label", None) if not isinstance(w, (str, int, float)) else None
        try:
            if lb is not None and shown(w) and text(lb):
                out.append((k, text(lb)))
        except Exception:
            pass
    return out


def t_button_styles(label):
    """Item 1: a disabled button of any variant has the dim style; an enabled default button is white on a light edge."""
    lua, ns = F.build(label, "c1")
    get = lua.eval("""function(ns, variant, disabled)
      local K = ns.ui.K
      local b = K.newButton(UIParent)
      K.styleButton(b, "Sign up", { variant = variant, disabled = disabled, sm = true })
      local c = b.bg._color or { 0, 0, 0 }
      local e = b.edges[1]._color or { 0, 0, 0 }
      local lr, lg, lb = b.label:GetTextColor()
      return { b.bg:IsShown() and 1 or 0, c[1], c[2], c[3], e[1], e[2], e[3], lr, lg, lb, b:IsEnabled() and 1 or 0, b.edges[1]:IsShown() and 1 or 0 }
    end""")
    def st(variant, disabled):
        v = [round(x, 3) for x in get(ns, variant, disabled).values()]
        return {"bg_shown": v[0] == 1, "bg": tuple(v[1:4]), "edge": tuple(v[4:7]), "text": tuple(v[7:10]), "enabled": v[10] == 1, "edge_shown": v[11] == 1}
    mute, line, ink3, white = kcol(lua, ns, "muteBg"), kcol(lua, ns, "line"), kcol(lua, ns, "ink3"), kcol(lua, ns, "white")
    for variant in ("pri", "default", "ghost", "danger", "on"):
        d = st(variant, True)
        check(d["bg_shown"] and d["bg"] == mute and d["edge"] == line and d["text"] == ink3 and not d["enabled"], label,
              "disabled %s button is dim" % variant, d)
    for variant in ("link", "plain"):
        d = st(variant, True)
        check(not d["bg_shown"] and not d["edge_shown"] and d["text"] == ink3 and not d["enabled"], label, "disabled %s text is dim" % variant, d)
    pri = st("pri", False)
    check(pri["bg"] == kcol(lua, ns, "pri") and pri["text"] == white and pri["enabled"], label, "enabled pri stays crimson", pri)
    d = st("default", False)
    check(d["text"] == white and d["enabled"], label, "enabled default: white text", d)
    check(min(d["edge"]) > max(kcol(lua, ns, "edge")) * 0.9 and sum(d["edge"]) > sum(kcol(lua, ns, "edge")), label, "enabled default: light edge", d["edge"])
    # turned on in place (a reason typed): the colours follow, not just the alpha; off again: dim again
    live = lua.eval("""function(ns)
      local K = ns.ui.K
      local b = K.newButton(UIParent)
      K.styleButton(b, "Save override", { variant = "pri", disabled = true })
      local w = b:GetWidth()
      K.setButtonEnabled(b, true)
      local on = { b.bg._color[1], b.bg._color[2], b.bg._color[3], b:IsEnabled() and 1 or 0, b:GetWidth() - w }
      K.setButtonEnabled(b, false)
      return { on[1], on[2], on[3], on[4], on[5], b.bg._color[1], b.bg._color[2], b.bg._color[3], b:IsEnabled() and 1 or 0 }
    end""")(ns)
    v = [round(x, 3) for x in live.values()]
    check(tuple(v[0:3]) == kcol(lua, ns, "pri") and v[3] == 1 and abs(v[4]) < EPS, label, "setButtonEnabled on: crimson, same width", v)
    check(tuple(v[5:8]) == mute and v[8] == 0, label, "setButtonEnabled off: dim", v)
    # in place: the Roster button (default) on a card is white; a not-linked character's Sign up is dim, not crimson
    ro = body(ns, "card1Roster")
    check(fs_col(ro.label) == white and ro.IsEnabled(ro), label, "card Roster button bright", fs_col(ro.label))
    lua, ns = F._unlinked(label)
    F._show(lua, ns, "raids", tab="raids")
    sb = body(ns, "card2Sign")
    check(sb is not None and shown(sb) and not sb.IsEnabled(sb), label, "unlinked: Sign up disabled")
    check(tex_col(lua, sb.bg) == mute and fs_col(sb.label) == ink3, label, "unlinked: disabled Sign up dim", tex_col(lua, sb.bg), fs_col(sb.label))
    F._show(lua, ns, "home")
    check(not errors(ns), label, "unlinked home: UI errors", errors(ns))


def t_static_raids(label):
    """Static raids have no Sign up anywhere and no "Roster set by officers" text (it only repeated what the missing button
    says); when placed, the chip shows the placed character's name (falling back to "On roster" if no name is known)."""
    # not on the roster of static raid 3: card, table and roster header show the muted label, no Sign up
    lua, ns = polish_rt(label, static=(3,), drop_me=(3,))
    F._show(lua, ns, "raids", tab="raids")
    check(not errors(ns), label, "static: UI errors", errors(ns))
    check(not shown(body(ns, "card3StStatic")), label, "static card: no label")
    check("Roster set by officers" not in " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values()), label, "static raids page: no 'Roster set by officers' anywhere")
    check(not shown(body(ns, "card3Sign")) and not shown(body(ns, "card3Edit")), label, "static card: no Sign up or Edit")
    check(shown(body(ns, "card3Roster")), label, "static card keeps Roster")
    check(shown(body(ns, "card2Sign")), label, "open raid keeps Sign up")
    rows = [i for i in range(1, 7) if text(body(ns, "t%dName" % i)) == "Upper Blackrock Spire"]
    i = rows[0]
    check(not shown(body(ns, "t%dYouStatic" % i)) and not shown(body(ns, "t%dYouBtn" % i)), label, "static table row: no label, no button")
    for k, t in visible_labels(ns, ns.ui.canvas.body):
        if t == "Sign up":
            check(not k.startswith("card3") and not k.startswith("t%d" % i), label, "no Sign up on the static raid", k)
    ns.ui.openRoster(3)
    check(not shown(head(ns, "rEdit")) and not shown(head(ns, "rStaticStatic")), label, "static roster header: no Sign up, no label")
    check(shown(head(ns, "rBack")), label, "Back to raids still there")
    # placed on the static roster by an officer: shows the character's name
    lua, ns = polish_rt(label, static=(3,), place_me={3: 2})
    F._show(lua, ns, "raids", tab="raids")
    ch = body(ns, "card3St")
    check(shown(ch.bg) and text(ch.label) == "Testchar", label, "static card: character name", text(ch.label))
    check(not shown(body(ns, "card3Sign")) and not shown(body(ns, "card3Edit")), label, "static placed: no Sign up or Edit")
    yo = body(ns, "t%dYou" % i)
    check(text(yo.label) == "Testchar", label, "static table: character name", text(yo.label))
    ns.ui.openRoster(3)
    check(not shown(head(ns, "rEdit")) and text(head(ns, "rStatic").label) == "Testchar", label, "static roster header: character name", text(head(ns, "rStatic").label))
    # Home: the next raid (1) static, not on it: tile and list show the label; the crimson Sign up goes to the next open raid
    lua, ns = polish_rt(label, static=(1,), drop_me=(1,))
    F._show(lua, ns, "home")
    check(not errors(ns), label, "static home: UI errors", errors(ns))
    check(not shown(body(ns, "tile1ChipStatic")) and not shown(body(ns, "tile1Btn")), label, "static home tile: no label, no button")
    check(not shown(body(ns, "up1StStatic")) and not shown(body(ns, "up1StBtn")), label, "static home row: no label, no button")
    b2 = body(ns, "up2StBtn")
    check(shown(b2) and b2.variant == "pri", label, "first open raid gets the crimson Sign up", b2.variant if b2 else None)
    lua, ns = polish_rt(label, static=(1,), place_me={1: 1})
    F._show(lua, ns, "home")
    check(text(body(ns, "tile1Chip").label) == "Testchar" and text(body(ns, "up1St").label) == "Testchar", label, "home: character name",
          text(body(ns, "tile1Chip").label), text(body(ns, "up1St").label))
    # Fallback to "On roster" when no character name is available for the placed character (all screens)
    anon_guid = "Player-9999-00000099"
    raids_anon = [dict(r, mode="static" if r["group"] in (1, 3) else "open") for r in F.RAIDS]
    ros_anon = []
    for r in F.rosters()["rosters"]:
        g = r["group"]
        ms = [m for m in r["members"] if not (m["name"] == "Testchar" and g in (1, 3))]
        if g in (1, 3):
            ms.append({"guid": anon_guid, "class": "WARRIOR", "party": 1, "slot": 5, "signed": False})
        ros_anon.append({"group": g, "members": ms})
    me_anon = F.me_section(signups=[s for s in F.me_section()["signups"] if s["group"] not in (1, 3)])
    me_anon["chars"] = list(me_anon["chars"]) + [{"guid": anon_guid, "class": "WARRIOR", "level": 60}]
    t = F.T0 - 540
    secs_anon = []
    for sec in F.feed(t, F.T0 - 600, me=me_anon):
        if sec["name"] == "raids":
            sec = F.section("raids", "guild", t, {"raids": raids_anon})
        elif sec["name"] == "rosters":
            sec = F.section("rosters", "guild", t, {"rosters": ros_anon})
        secs_anon.append(sec)
    lua, ns = F._runtime(label, feed_secs=secs_anon)
    F._show(lua, ns, "raids", tab="raids")
    check(text(body(ns, "card3St").label) == "On roster", label, "static card fallback: On roster", text(body(ns, "card3St").label))
    check(text(body(ns, "t%dYou" % i).label) == "On roster", label, "static table fallback: On roster", text(body(ns, "t%dYou" % i).label))
    ns.ui.openRoster(3)
    check(text(head(ns, "rStatic").label) == "On roster", label, "static roster header fallback: On roster", text(head(ns, "rStatic").label))
    F._show(lua, ns, "home")
    check(text(body(ns, "tile1Chip").label) == "On roster" and text(body(ns, "up1St").label) == "On roster",
          label, "home fallback: On roster", text(body(ns, "tile1Chip").label), text(body(ns, "up1St").label))
    # every raid static: no Sign up button on Home or Raids at all
    lua, ns = polish_rt(label, static=(1, 2, 3, 4, 5, 6), drop_me=(1, 2, 3, 4, 5, 6))
    for page in ("home", "raids"):
        F._show(lua, ns, page)
        found = [k for k, t in visible_labels(ns, ns.ui.canvas.body) if t == "Sign up"]
        check(found == [], label, "all static: no Sign up on " + page, found)
    check(ns.ui.pages.raids.badge() is None, label, "all static: no Raids badge")


def t_fonts(label):
    """Item 2: Friz Quadrata for headings, labels, body text, dates, times and buttons; Arial Narrow for dense numbers."""
    lua, ns = F.build(label, "c1")
    friz = {"card1When": body(ns, "card1When"), "card1Sub": body(ns, "card1Sub"), "card1CountL": body(ns, "card1CountL"),
            "t1Name": body(ns, "t1Name"), "allSecR": body(ns, "allSecR"), "upSecR": body(ns, "upSecR"),
            "chip": body(ns, "card1St").label, "button": body(ns, "card1Roster").label, "fresh": head(ns, "fresh").label,
            "foot1": side(ns, "foot1"), "foot2": side(ns, "foot2"), "version": side(ns, "version")}
    for k, o in friz.items():
        check(font_file(o) == FRIZ, label, "Friz Quadrata:", k, font_file(o))
    narrow = {"t1Signed": body(ns, "t1Signed"), "card1RoleTANK": body(ns, "card1RoleTANK")}
    for k, o in narrow.items():
        check(font_file(o) == ARIALN, label, "Arial Narrow (numbers):", k, font_file(o))
    lua, ns = F.build(label, "a")
    for k in ("up1Day", "up1Time"):
        check(font_file(body(ns, k)) == FRIZ, label, "Friz Quadrata home date/time:", k)
    check(font_file(body(ns, "ch1Level")) == ARIALN, label, "Arial Narrow: level")
    lua, ns = F.build(label, "c3")
    for k in ("poolH", "poolN", "cntTANK", "cntFrom", "g1H"):
        check(font_file(body(ns, k)) == FRIZ, label, "Friz Quadrata roster label:", k)
    lua, ns = F.build(label, "f1")
    check(font_file(body(ns, "d1T")) == FRIZ, label, "Friz Quadrata: site data time")
    check(font_file(body(ns, "l1R") if body(ns, "l1R") is not None else body(ns, "d1T")) in (FRIZ, ARIALN), label, "rev cell font")


def t_card_subtitle(label):
    """Item 4: a raid card's subtitle is one line, uncut: the full form when it fits, a shorter one when not."""
    lua, ns = F.build(label, "c1")
    for i in (1, 2, 3):
        sub = body(ns, "card%dSub" % i)
        check(not sub.GetWordWrap(sub) and lines(lua, sub) == 1 and not sub.IsTruncated(sub), label, "card subtitle one line", i, text(sub))
        check(rect(lua, sub)[3] < 20, label, "card subtitle single-line height", i, rect(lua, sub)[3])
    check("Static" in text(body(ns, "card3Sub")), label, "static card subtitle says Static", text(body(ns, "card3Sub")))
    full = text(body(ns, "card1Sub"))
    sw, ww = ev(lua, "function(fs) local w = fs:GetWidth() fs:SetWidth(0) local s = fs:GetStringWidth() fs:SetWidth(w) return s end", body(ns, "card1Sub")), rect(lua, body(ns, "card1Sub"))[2]
    check(sw <= ww + EPS, label, "card subtitle fits its width", sw, ww)
    lua, ns = polish_rt(label, names={1: "Thursday progression with the alts"})
    F._show(lua, ns, "raids", tab="raids")
    sub = body(ns, "card1Sub")
    check(lines(lua, sub) == 1 and not sub.IsTruncated(sub), label, "long raid name: one uncut line", text(sub))
    check(text(sub) != "Thursday progression with the alts · 40 players · Open signups", label, "long raid name: shortened", text(sub))
    # the cards' rows line up below a one-line subtitle
    whens = [rect(lua, body(ns, "card%dWhen" % i))[1] for i in (1, 2, 3)]
    check(max(whens) - min(whens) < 1, label, "card date rows aligned", whens)


def t_small_text(label):
    """Item 5: "Fresh · updated 10 min ago"; the main-character tick is green; there is no Past raids tab."""
    lua, ns = F.build(label, "c1")
    K = ns.ui.K
    for sec, want in ((30, "updated 1 min ago"), (600, "updated 10 min ago"), (7200, "updated 2 h ago"), (86400, "updated 1 day ago"), (3 * 86400, "updated 3 days ago")):
        check(K.updated(sec) == want, label, "K.updated", sec, K.updated(sec))
    lua, ns = F.build(label, "f1")
    t3 = text(body(ns, "tile3C").label)
    import re
    check(re.match(r"^(Fresh|Aging|Stale) · \d+ (min|h|days?) ago$", t3) is not None, label, "sync tile freshness", t3)
    for i in range(1, 6):
        c = text(body(ns, "d%dC" % i).label)
        check("updated" not in c, label, "site data table keeps the short chip", c)
    lua, ns = F.build(label, "b4")
    ok = kcol(lua, ns, "ok")
    for i in (1, 2, 3):
        ic = body(ns, "on%dIc" % i)
        check(tex_col(lua, ic.img) == ok, label, "link done: tick %d green" % i, tex_col(lua, ic.img))
    lua, ns = F.build(label, "c1")
    check("check who's going" in text(head(ns, "sub")), label, "raids subtitle")
    F._show(lua, ns, "raids", tab="past")
    tabs = [text(head(ns, "tab%d" % i)) for i in range(1, 6) if shown(head(ns, "tab%d" % i))]
    check("Past raids" not in tabs and ns.ui.pst.raids.tab == "raids", label, "no Past raids tab: a stale past tab shows Raids", tabs)
    check(not shown(body(ns, "past")), label, "no past banner")


def t_side_status(label):
    """Item 6: the sidebar's status block (dot + "Synced 7:31 PM", "Uploader on this PC") is centred in the footer."""
    for f in ("a", "c1", "f1", "a2"):
        lua, ns = F.build(label, f)
        sx, sy, sw, sh = rect(lua, ns.ui.win.side)
        dot, l1, l2, ln = side(ns, "footDot"), side(ns, "foot1"), side(ns, "foot2"), side(ns, "footLine")
        dx, dy, dw, dh = rect(lua, dot)
        x1, y1, w1, h1 = rect(lua, l1)
        x2, y2, w2, h2 = rect(lua, l2)
        check(abs(((dx + x1 + w1) / 2) - (sx + sw / 2)) <= 1, label, f, "line 1 centred", dx, x1 + w1, sx + sw / 2)
        if text(l2):
            check(abs((x2 + w2 / 2) - (sx + sw / 2)) <= 1, label, f, "line 2 centred", x2, w2, text(l2))
        # rects are (left, top, width, height) in screen pixels, y down: the footer runs from its top line to the sidebar's bottom
        ft, fb = rect(lua, ln)[1] + 1, sy + sh
        top, bottom = min(y1, dy), max(y2 + h2 if text(l2) else y1 + h1, dy + dh)
        check(abs((top - ft) - (fb - bottom)) <= 2, label, f, "block centred vertically", top - ft, fb - bottom)
        check(abs((dy + dh / 2) - (y1 + h1 / 2)) <= 1.5, label, f, "dot level with line 1", dy, y1, h1)
        check(sx + 8 <= min(dx, x2) and max(x1 + w1, x2 + w2) <= sx + sw - 8, label, f, "block inside the sidebar")


# ---------------------------------------------------------------- minimap button (UI/Minimap.lua)
MINIMAP = r'''
Minimap = CreateFrame("Minimap", "Minimap", UIParent)
Minimap:SetSize(140, 140)
Minimap:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -17, -22)
'''


def mm_runtime(label, settings=None, minimap=True, before=""):
    """A logged-in runtime with a client minimap (unless minimap=False) and the given saved settings (Lua source)."""
    db = "{ chars = { [E2E_GUID] = { secret = '%s' } }, outbox = {}, settings = %s }" % (harness.SECRET, settings or "{}")
    lua, ns = harness.new(label, db=db, strict=True)
    if minimap:
        lua.execute(MINIMAP)
    if before:
        lua.execute(before)
    harness.login(lua)
    return lua, ns


def mm_button(ns):
    return ns.ui.minimap.button


def mm_offset(lua, b):
    """The button's centre from the minimap's centre, in the minimap's units."""
    return tuple(lua.eval("function(b) local bx, by = b:GetCenter() local mx, my = Minimap:GetCenter() return bx - mx, by - my end")(b))


def mm_drag_to(lua, b, deg, dist=90):
    """Drags the button with the cursor `dist` minimap units from the minimap's centre at `deg` degrees."""
    lua.eval('''function(b, deg, dist)
      local mx, my = Minimap:GetCenter()
      local e = Minimap:GetEffectiveScale()
      local a = math.rad(deg)
      local W = E2E_WOWUI
      W.fire(b, "OnDragStart", "LeftButton")
      GetCursorPosition = function() return (mx + math.cos(a) * dist) * e, (my + math.sin(a) * dist) * e end
      W.fire(b, "OnUpdate", 0.02)
      W.fire(b, "OnDragStop")
    end''')(b, deg, dist)


def t_minimap_button(label):
    """The button: 31x31 on the minimap, the client's round border and highlight, the addon's own icon, 215 degrees by
    default, on the circle (minimap radius + 5) for the saved angle."""
    import math
    lua, ns = mm_runtime(label)
    b = mm_button(ns)
    g = lua.globals()
    check(b is not None and shown(b), label, "minimap button created and shown")
    check(b.GetObjectType(b) == "Button" and ev(lua, "function(b) return b:GetParent() == Minimap end", b), label, "a Button parented to Minimap")
    check(b.GetName(b) == harness.ADDON + "MinimapButton", label, "named from the addon folder", b.GetName(b))
    check(abs(b.GetWidth(b) - 31) < 1e-9 and abs(b.GetHeight(b) - 31) < 1e-9, label, "31x31")
    check(b.border.GetTexture(b.border) == "Interface\\Minimap\\MiniMap-TrackingBorder", label, "tracking border")
    check(ev(lua, "function(b) return (b.border:GetDrawLayer()) end", b) == "OVERLAY", label, "border on OVERLAY")
    hl = b.GetHighlightTexture(b)
    check(hl is not None and hl.GetTexture(hl) == "Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight", label, "highlight")
    check(b.icon.GetTexture(b.icon) == "Interface\\AddOns\\%s\\Icon" % harness.ADDON, label, "addon icon", b.icon.GetTexture(b.icon))
    check(ns.db().settings.minimap.angle == 215, label, "default angle 215 saved", ns.db().settings.minimap.angle)
    r = 140 / 2 + 5
    dx, dy = mm_offset(lua, b)
    want = (math.cos(math.radians(215)) * r, math.sin(math.radians(215)) * r)
    check(abs(dx - want[0]) < 1e-6 and abs(dy - want[1]) < 1e-6, label, "placed at 215 degrees", dx, dy, want)
    for deg in (0, 90, 180, 300):
        ns.db().settings.minimap.angle = deg
        ns.ui.minimap.place()
        dx, dy = mm_offset(lua, b)
        check(abs(dx - math.cos(math.radians(deg)) * r) < 1e-6 and abs(dy - math.sin(math.radians(deg)) * r) < 1e-6, label,
              "position from angle", deg, dx, dy)
    check(not errors(ns), label, "minimap errors", errors(ns))
    # restored at login from the saved angle; a build without the toc icon line uses the window's client icon
    lua, ns = mm_runtime(label, settings="{ minimap = { angle = 30 } }",
                         before="GetAddOnMetadata = function(_, k) if k == 'IconTexture' then return nil end return '0.1.0' end")
    b = mm_button(ns)
    dx, dy = mm_offset(lua, b)
    check(abs(dx - math.cos(math.radians(30)) * r) < 1e-6 and abs(dy - math.sin(math.radians(30)) * r) < 1e-6, label, "saved angle restored", dx, dy)
    check(b.icon.GetTexture(b.icon) == ns.ui.K.brandIcon(), label, "icon fallback without IconTexture", b.icon.GetTexture(b.icon))
    # square minimap: on the square's edge
    lua, ns = mm_runtime(label, settings="{ minimap = { angle = 0 } }", before="GetMinimapShape = function() return 'SQUARE' end")
    b = mm_button(ns)
    dx, dy = mm_offset(lua, b)
    check(abs(dx - r) < 1e-6 and abs(dy) < 1e-6, label, "square: 0 degrees on the right edge", dx, dy)
    ns.db().settings.minimap.angle = 45
    ns.ui.minimap.place()
    dx, dy = mm_offset(lua, b)
    d = math.sqrt(2 * r * r) - 10
    check(abs(dx - math.cos(math.radians(45)) * d) < 1e-6 and abs(dy - dx) < 1e-6 and dx > math.cos(math.radians(45)) * r, label,
          "square: 45 degrees towards the corner", dx, dy)


def t_minimap_drag(label):
    """Dragging moves the button round the edge and saves the cursor's angle, at any UI and minimap scale."""
    import math
    lua, ns = mm_runtime(label)
    b = mm_button(ns)
    r = 140 / 2 + 5
    for ui, mms, deg in ((1.0, 1.0, 30), (0.8, 1.25, 120), (1.15, 0.9, 250)):
        lua.globals().E2E_SET_UISCALE(ui)
        g = lua.globals()
        g.Minimap.SetScale(g.Minimap, mms)
        mm_drag_to(lua, b, deg)
        a = ns.db().settings.minimap.angle
        check(abs(a - deg) < 0.051, label, "drag saves the angle", ui, mms, deg, a)
        dx, dy = mm_offset(lua, b)
        check(abs(dx - math.cos(math.radians(a)) * r) < 1e-6 and abs(dy - math.sin(math.radians(a)) * r) < 1e-6, label,
              "drag places the button on the edge", deg, dx, dy)
    check(b.GetScript(b, "OnUpdate") is None, label, "no OnUpdate after the drag")
    # without GetCursorPosition (or the minimap's centre) a drag keeps the angle and doesn't raise
    before = ns.db().settings.minimap.angle
    lua.eval("function(b) GetCursorPosition = nil local W = E2E_WOWUI W.fire(b, 'OnDragStart', 'LeftButton') W.fire(b, 'OnUpdate', 0.02) W.fire(b, 'OnDragStop') end")(b)
    check(ns.db().settings.minimap.angle == before, label, "no cursor API: angle kept")
    check(not errors(ns), label, "minimap drag errors", errors(ns))
    # the saved angle survives the next load (Core keeps settings.minimap)
    lua2, ns2 = mm_runtime(label, settings="{ minimap = { angle = %r } }" % before)
    check(ns2.db().settings.minimap.angle == before, label, "angle kept on load", ns2.db().settings.minimap.angle)


def t_minimap_clicks(label):
    """Left-click opens and closes the window; right-click opens Settings > General; the tooltip names the actions."""
    lua, ns = mm_runtime(label)
    b = mm_button(ns)
    g = lua.globals()
    check(not ns.ui.shown(), label, "window closed at login")
    g.E2E_CLICK(b, "LeftButton")
    check(ns.ui.shown(), label, "left-click opens the window")
    g.E2E_CLICK(b, "LeftButton")
    check(not ns.ui.shown(), label, "left-click closes the window")
    g.E2E_CLICK(b, "RightButton")
    check(ns.ui.shown() and ns.ui.current == "set" and ns.ui.pst.set.tab == "general", label, "right-click opens Settings > General",
          ns.ui.current)
    ns.ui.show("raids")
    g.E2E_CLICK(b, "RightButton")
    check(ns.ui.shown() and ns.ui.current == "set", label, "right-click from another page", ns.ui.current)
    tip = g.GameTooltip
    g.E2E_ENTER(b)
    lines = [text(tip.GetLine(tip, i)) for i in range(1, tip.NumLines(tip) + 1)]
    check(tip.IsVisible(tip) and ev(lua, "function(b) return GameTooltip:IsOwned(b) end", b), label, "tooltip on hover")
    check(lines == ["Guild Addon", "Left-click: open window", "Right-click: settings", "Drag: move"], label, "tooltip lines", lines)
    g.E2E_LEAVE(b)
    check(not tip.IsVisible(tip), label, "tooltip hidden on leave")
    check(not errors(ns), label, "minimap click errors", errors(ns))


def t_minimap_setting(label):
    """Settings > General > Show minimap button: on by default, hides and shows the button at once, kept on the next load."""
    lua, ns = mm_runtime(label)
    b = mm_button(ns)
    ns.ui.show("set", lua.table_from({"tab": "general"}))
    tg = body(ns, "mmToggle")
    check(tg is not None and tg.on is True, label, "minimap toggle on by default")
    check(text(body(ns, "mmL")) == "Show minimap button", label, "row label", text(body(ns, "mmL")))
    click(tg)
    check(ns.db().settings.minimap.hide is True and not shown(b), label, "toggle hides the button at once")
    check(body(ns, "mmToggle").on is False, label, "toggle drawn off")
    # kept on the next load: no button at login, and the angle stays
    lua2, ns2 = mm_runtime(label, settings="{ minimap = { angle = 100, hide = true } }")
    check(mm_button(ns2) is None or not shown(mm_button(ns2)), label, "hidden after reload")
    ns2.ui.show("set", lua2.table_from({"tab": "general"}))
    check(body(ns2, "mmToggle").on is False, label, "toggle off after reload")
    click(body(ns2, "mmToggle"))
    b2 = mm_button(ns2)
    check(b2 is not None and shown(b2) and ns2.db().settings.minimap.hide is False, label, "toggle shows the button again")
    import math
    dx, dy = mm_offset(lua2, b2)
    check(abs(dx - math.cos(math.radians(100)) * 75) < 1e-6 and abs(dy - math.sin(math.radians(100)) * 75) < 1e-6, label,
          "shown at the saved angle", dx, dy)
    check(not errors(ns) and not errors(ns2), label, "minimap setting errors", errors(ns), errors(ns2))


def t_minimap_guards(label):
    """No client minimap (or no tooltip): no button, no error; the setting still saves."""
    lua, ns = mm_runtime(label, minimap=False)
    check(ns.ui.minimap.button is None, label, "no minimap: no button")
    check(not errors(ns), label, "no minimap: no errors", errors(ns))
    ns.ui.show("set", lua.table_from({"tab": "general"}))
    click(body(ns, "mmToggle"))
    check(ns.db().settings.minimap.hide is True and ns.ui.minimap.button is None, label, "no minimap: setting saved")
    lua, ns = mm_runtime(label, before="GameTooltip = nil")
    b = mm_button(ns)
    lua.globals().E2E_ENTER(b)
    lua.globals().E2E_LEAVE(b)
    check(not errors(ns), label, "no tooltip: no errors", errors(ns))


# ---------------------------------------------------------------- PR 32: bright enabled buttons, Characters, Site data, contrast
BTN_STYLE = """function(b)
  local c = b.bg._color or { 0, 0, 0 }
  local e = b.edges[1]._color or { 0, 0, 0 }
  local lr, lg, lb = b.label:GetTextColor()
  return { b.bg:IsShown() and 1 or 0, c[1], c[2], c[3], b.edges[1]:IsShown() and 1 or 0, e[1], e[2], e[3], lr, lg, lb, b:IsEnabled() and 1 or 0 }
end"""


def btn_style(lua, b):
    v = [round(x, 3) for x in ev(lua, BTN_STYLE, b).values()]
    return {"bg_shown": v[0] == 1, "bg": tuple(v[1:4]), "edge_shown": v[4] == 1, "edge": tuple(v[5:8]), "text": tuple(v[8:11]), "enabled": v[11] == 1}


# Every styled button that is shown on the window's canvases (and the overlay): key, variant, style.
ALL_BUTTONS = """function(ns)
  local out = {}
  for _, cn in ipairs({ "head", "body", "foot", "side", "over" }) do
    local cv = ns.ui.canvas[cn]
    for k, w in pairs(cv and cv.w or {}) do
      if type(w) == "table" and w.styleOpts and w.label and w.IsVisible and w:IsVisible() then out[#out + 1] = { cn .. ":" .. k, w } end
    end
  end
  return out
end"""


def all_buttons(lua, ns):
    return [(it[1], it[2]) for it in ev(lua, ALL_BUTTONS, ns).values()]


def lum(rgb):
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def t_bright_buttons(label):
    """PR 32 items 1, 2, 6: every enabled button looks enabled (the row Roster like the card Roster); only disabled ones are dim."""
    lua, ns = F.build(label, "c1")
    white, btn_edge, edge = kcol(lua, ns, "white"), kcol(lua, ns, "btnEdge"), kcol(lua, ns, "edge")
    card, row = btn_style(lua, body(ns, "card1Roster")), btn_style(lua, body(ns, "t1Roster"))
    check(row == card, label, "row Roster has the card Roster's enabled style", row, card)
    check(row["text"] == white and row["edge_shown"] and row["edge"] == btn_edge and row["enabled"], label, "row Roster: white text, light edge", row)
    # the ghost variant itself is bright (Edit, Back to raids, Keep site, close x, Sync now in the window footer)
    g = lua.eval("""function(ns, v) local b = ns.ui.K.newButton(UIParent) ns.ui.K.styleButton(b, "X", { variant = v, sm = true }) return b end""")
    for v in ("ghost", "default"):
        d = btn_style(lua, g(ns, v))
        check(d["text"] == white and d["edge"] == btn_edge and d["edge_shown"] and d["enabled"], label, "enabled %s is bright" % v, d)
    d = btn_style(lua, g(ns, "danger"))
    check(d["edge_shown"] and sum(d["edge"]) > sum(kcol(lua, ns, "line")) * 1.5 and d["text"] == kcol(lua, ns, "bad"), label, "enabled danger: red edge", d)
    # audit: every shown, enabled boxed button on these pages has white text on a light (or crimson-gold) edge; text-only
    # buttons are readable (never ink3); disabled ones are dim
    ink3, mute = kcol(lua, ns, "ink3"), kcol(lua, ns, "muteBg")
    bright_edges = {btn_edge, kcol(lua, ns, "priEdge"), kcol(lua, ns, "dangerEdge")}
    def audit(tag):
        n = 0
        for key, b in all_buttons(lua, ns):
            v = b.styleOpts.variant or "default"
            st = btn_style(lua, b)
            n += 1
            if b.dim:
                check(not st["enabled"] and st["text"] == ink3, label, tag, "disabled button is dim", key, st)
            elif v in ("link", "plain"):
                check(st["text"] != ink3 and contrast(st["text"], kcol(lua, ns, "bg")) >= 7, label, tag, "text button readable", key, v, st)
            elif v == "on":
                check(st["text"] == kcol(lua, ns, "gold"), label, tag, "selected segment gold", key, st)
            elif v == "danger":
                check(st["edge"] in bright_edges, label, tag, "danger edge", key, st)
            elif v == "gold":
                check(st["text"] == kcol(lua, ns, "gold") and st["edge_shown"] and st["edge"] == edge and st["enabled"], label, tag, "gold button bright", key, st)
            else:
                check(st["text"] == white and st["edge"] in bright_edges and st["enabled"], label, tag, "enabled button bright", key, v, st)
        return n
    check(audit("c1") >= 8, label, "c1 audit saw the buttons")
    for frame in ("a", "b1", "b4", "b2", "f1", "settings", "c3", "d1"):
        lua, ns = F.build(label, frame)
        audit(frame)
    # the sign-up dialog's Role row: the chosen role (crimson, pri) and the two others (default) are bright, never the dim
    # disabled style; a disabled Sign up next to them is dim
    lua, ns = F.build(label, "c2")
    ev(lua, "function(ns) ns.ui.K.closeMenu() end", ns)
    check(audit("c2") >= 6, label, "c2 audit saw the dialog's buttons")
    dim = btn_style(lua, lua.eval('function(ns) local b = ns.ui.K.newButton(UIParent) ns.ui.K.styleButton(b, "X", { disabled = true }) return b end')(ns))
    for rr in ("TANK", "HEALER", "DPS"):
        b = over(ns, "role" + rr)
        st = btn_style(lua, b)
        on = ns.ui.pst.raids.panel.role == rr
        check(not b.dim and st["enabled"] and st["text"] == white and st["text"] != dim["text"] and st["bg"] != dim["bg"] and st["edge"] != dim["edge"],
              label, "role button bright, not the dim style", rr, st, dim)
        check(st["edge"] in bright_edges and contrast(st["edge"], kcol(lua, ns, "bg")) > contrast(dim["edge"], kcol(lua, ns, "bg")),
              label, "role button edge brighter than a disabled one", rr, st)
        check(st["bg"] == (kcol(lua, ns, "pri") if on else kcol(lua, ns, "btn")), label, "chosen role filled crimson, the others default", rr, on, st)
    ev(lua, "function(ns) ns.ui.pst.raids.panel.role = nil ns.ui.redraw() end", ns)
    sb = btn_style(lua, over(ns, "pnSubmit"))
    check(over(ns, "pnSubmit").dim and not sb["enabled"] and sb["text"] == ink3 and sb["bg"] == mute, label, "Sign up without a role is dim", sb)
    audit("c2 no role")
    lua, ns = F._unlinked(label)
    F._show(lua, ns, "raids", tab="raids")
    audit("unlinked raids")
    # the window footer's Sync now (ghost): bright out of combat, dim in combat
    lua, ns = F.build(label, "a")
    sn = foot(ns, "sync")
    d = btn_style(lua, sn)
    check(d["enabled"] and d["text"] == white and d["edge"] == btn_edge, label, "Sync now bright out of combat", d)
    lua.execute("E2E_COMBAT = true")
    lua.globals().E2E_FIRE("PLAYER_REGEN_DISABLED")
    d = btn_style(lua, foot(ns, "sync"))
    check(not d["enabled"] and d["text"] == ink3 and d["bg"] == mute and d["edge"] == kcol(lua, ns, "line"), label, "Sync now dim in combat", d)
    lua.execute("E2E_COMBAT = false")
    lua.globals().E2E_FIRE("PLAYER_REGEN_ENABLED")
    d = btn_style(lua, foot(ns, "sync"))
    check(d["enabled"] and d["text"] == white, label, "Sync now bright again after combat", d)


TIME_OR_DASH = __import__("re").compile(r"^(-|[A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d{2} [AP]M)$")


def tip_lines(lua):
    tip = lua.globals().GameTooltip
    return [text(tip.GetLine(tip, i)) for i in range(1, tip.NumLines(tip) + 1)]



def cells(lua, ns, raid_lua):
    """K.raidCounts of a raid table as [(role, n), ...]."""
    r = ev(lua, "function(ns, raid) return ns.ui.K.raidCounts(raid) end", ns, raid_lua)
    return [(c[1], c[2]) for c in r.values()]


def t_role_counts(label):
    """Raid cards and the roster header show tank, healer, melee and ranged counts (four icons with a number each); a
    feed that carries MELEE and RANGED is shown as is, one that carries zeros is derived from the roster."""
    lua, ns = F.build(label, "c1")
    # fixture Raid 1 counts are TANK 4, HEALER 8, MELEE 9, RANGED 10
    check(not shown(body(ns, "card1RoleDPS")), label, "no combined DPS cell")
    got = [(r, text(body(ns, "card1Role" + r))) for r in ("TANK", "HEALER", "MELEE", "RANGED")]
    check(got == [("TANK", "4"), ("HEALER", "8"), ("MELEE", "9"), ("RANGED", "10")], label, "four cells from the feed counts", got)
    xs = [rect(lua, body(ns, "card1Role%sI" % r).img)[0] for r in ("TANK", "HEALER", "MELEE", "RANGED")]
    check(xs == sorted(xs) and len(set(xs)) == 4, label, "tank, healer, melee, ranged left to right", xs)
    for r in ("TANK", "HEALER", "MELEE", "RANGED"):
        check(shown(body(ns, "card1Role%sI" % r).img), label, "icon for " + r)
        check(rect(lua, body(ns, "card1Role%sI" % r).img)[0] < rect(lua, body(ns, "card1Role" + r))[0], label, "icon left of its count: " + r)
    # 0 feed counts: derived from the roster, melee and ranged apart (Hunter always ranged, a Druid by spec or pick)
    lua2, ns2 = F.build(label, "c1")
    ev(lua2, """function(ns)
      ns.feed.roster = function() return {
        { class = "WARRIOR", spec = "Protection", role = "TANK" }, { class = "PRIEST", spec = "Holy" },
        { class = "ROGUE", spec = "Combat" }, { class = "ROGUE", spec = "Combat" }, { class = "WARRIOR", spec = "Fury" },
        { class = "MAGE", spec = "Fire" }, { class = "HUNTER", spec = "Beast Mastery" },
        { class = "DRUID", spec = "Feral", role = "DPS", dpsType = "melee" }, { class = "SHAMAN", spec = "Elemental", role = "DPS", dpsType = "ranged" },
      } end
    end""", ns2)
    zero = lua2.table_from({"group": 1, "counts": lua2.table_from({"TANK": 0, "HEALER": 0, "DPS": 0, "MELEE": 0, "RANGED": 0})})
    check(cells(lua2, ns2, zero) == [("TANK", 1), ("HEALER", 1), ("MELEE", 4), ("RANGED", 3)], label, "zero counts derived from the roster, melee and ranged apart", cells(lua2, ns2, zero))
    # counts without any MELEE/RANGED key (the site before PR 125) behave the same
    old = lua2.table_from({"group": 1, "counts": lua2.table_from({"TANK": 0, "HEALER": 0})})
    check(cells(lua2, ns2, old) == [("TANK", 1), ("HEALER", 1), ("MELEE", 4), ("RANGED", 3)], label, "no MELEE/RANGED keys: derived", cells(lua2, ns2, old))
    # feed MELEE/RANGED present: used as sent, whatever the roster says
    sent = lua2.table_from({"group": 1, "counts": lua2.table_from({"TANK": 2, "HEALER": 3, "MELEE": 5, "RANGED": 6})})
    check(cells(lua2, ns2, sent) == [("TANK", 2), ("HEALER", 3), ("MELEE", 5), ("RANGED", 6)], label, "feed MELEE/RANGED win", cells(lua2, ns2, sent))
    # nobody on the roster but the feed has a DPS number: one DPS cell
    ev(lua2, "function(ns) ns.feed.roster = function() return {} end end", ns2)
    dps = lua2.table_from({"group": 1, "counts": lua2.table_from({"TANK": 2, "HEALER": 3, "DPS": 12})})
    check(cells(lua2, ns2, dps) == [("TANK", 2), ("HEALER", 3), ("DPS", 12)], label, "DPS only when the split can't be known", cells(lua2, ns2, dps))
    # nothing at all: four zeros
    nothing = lua2.table_from({"group": 1, "counts": lua2.table_from({})})
    check(cells(lua2, ns2, nothing) == [("TANK", 0), ("HEALER", 0), ("MELEE", 0), ("RANGED", 0)], label, "nothing known: four zeros", cells(lua2, ns2, nothing))
    # the card shows it
    ev(lua2, "function(ns) ns.feed.roster = nil; local r = ns.ui.K.upcoming(1)[1].raid r.counts = { TANK = 0, HEALER = 0, DPS = 5 } end", ns2)
    ns2.ui.redraw()
    check([text(body(ns2, "card1Role" + r)) for r in ("TANK", "HEALER", "DPS")] == ["0", "0", "5"], label, "card with a DPS number and no roster: one DPS cell", [text(body(ns2, "card1Role" + r)) for r in ("TANK", "HEALER", "DPS")])
    rc = "function(ns, t) return ns.ui.K.roleCount(t, 'DPS') end"
    check(ev(lua2, rc, ns2, lua2.table_from({"MELEE": 2, "RANGED": 3})) == 5, label, "no DPS key: MELEE+RANGED")
    check(ev(lua2, rc, ns2, lua2.table_from({"DPS": 0, "MELEE": 2, "RANGED": 3})) == 0, label, "DPS 0 key: 0")


def t_role_counts_roster_header(label):
    """The roster page's counts line names tanks, healers, melee and ranged."""
    lua, ns = F.build(label, "c3")
    ev(lua, "function(ns) ns.feed.roster = function() return { { class = 'WARRIOR', role = 'TANK' }, { class = 'PRIEST', spec = 'Holy' }, { class = 'ROGUE', spec = 'Combat' }, { class = 'HUNTER', spec = 'Marksmanship' }, { class = 'MAGE', spec = 'Fire' } } end end", ns)
    ns.ui.redraw()
    txt = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values()) + " " + " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.head).values())
    for word in ("tank", "healer", "melee", "ranged"):
        check(word in txt.lower(), label, "roster header names " + word, txt[:200])


def t_role_counts_golden(label):
    """The site's golden feed sample (contract/golden/feed): its raid counts carry DPS 0 with MELEE and RANGED 0 (the site
    before PR 125); the card derives melee and ranged from the roster and shows zeros when it has nobody."""
    feed = open(os.path.join(HERE, "..", "contract", "golden", "feed", "feed.v1.lua"), encoding="utf-8").read()
    lua, ns = harness.new(label, guid="Player-1234-0ABCDEF1", t0=1764547200 + 600, feed_lua=feed, strict=True)
    harness.login(lua)
    ev(lua, "function(ns) ns.feed.verifyNow() end", ns)
    got = ev(lua, """function(ns) local c = ns.feed.get('raids').raids[1].counts
      return { c.DPS, c.MELEE, c.RANGED, c.TANK, c.HEALER, ns.ui.K.roleCount(c, 'DPS'), ns.ui.K.roleCount(c, 'TANK'), ns.ui.K.roleCount(c, 'HEALER') } end""", ns)
    check(list(got.values()) == [0, 0, 0, 1, 1, 0, 1, 1], label, "golden counts: DPS 0 read from the DPS key", list(got.values()))
    ns.ui.show("raids", lua.table_from({"tab": "raids"}))
    cs = [(r, text(body(ns, "card1Role" + r))) for r in ("TANK", "HEALER", "MELEE", "RANGED")]
    check(cs[0] == ("TANK", "1") and cs[1] == ("HEALER", "1") and shown(body(ns, "card1RoleMELEE")) and shown(body(ns, "card1RoleRANGED")),
          label, "golden raid card shows tank, healer, melee, ranged", cs)
    check(not errors(ns), label, "golden feed errors", errors(ns))


# Every shown string of a canvas (its font strings and its buttons' labels).
SHOWN_TEXTS = """function(cv)
  local out = {}
  for _, w in pairs(cv.w) do
    local fs = (type(w) == "table" and w.GetText and w) or (type(w) == "table" and w.label)
    if fs and fs.GetText and fs:IsVisible() and fs:GetText() then out[#out + 1] = fs:GetText() end
  end
  return out
end"""


def role_buttons(lua, ns):
    return [over(ns, "role" + r) for r in ("TANK", "HEALER", "DPS")]


def chosen_role(ns):
    return [r for r in ("TANK", "HEALER", "DPS") if over(ns, "role" + r).styleOpts.variant == "pri"]


def t_signup_role(label):
    """Sign-up dialog Role row (site src/lib/raid-roles.ts): Tank, Healer, DPS under Spec, starting as the spec's role,
    a hand pick survives a spec change, a character change starts over, Sign up needs a role, the string carries it."""
    lua, ns = F.build(label, "c2")
    ev(lua, "function(ns) ns.ui.K.closeMenu() end", ns)
    bs = role_buttons(lua, ns)
    check(all(shown(b) for b in bs), label, "three role buttons")
    check([text(b.label) for b in bs] == ["Tank", "Healer", "DPS"], label, "role labels in order", [text(b.label) for b in bs])
    rs = [rect(lua, b) for b in bs]
    check(rs[0][0] < rs[1][0] < rs[2][0] and len(set(round(r[1], 1) for r in rs)) == 1, label, "one row, Tank Healer DPS left to right", rs)
    check(all(0 < rs[i][0] + rs[i][2] - rs[i + 1][0] < 1.6 for i in range(2)), label, "one segmented control (segments share an edge)", rs)
    icons = [b.ic.GetTexture(b.ic) for b in bs]
    want = [ev(lua, "function(ns, r) return ns.ui.K.ROLE_ICON[r] end", ns, r) for r in ("TANK", "HEALER", "DPS")]
    check(icons == want and all(shown(b.ic) for b in bs), label, "role icons with the words", icons)
    for b in bs:
        ir, lr = rect(lua, b.ic), rect(lua, b.label)
        check(ir[0] + ir[2] <= lr[0] + EPS and rect(lua, b)[0] < ir[0], label, "icon left of the word, inside the button", text(b.label), ir, lr)
    lab, dd, hint, note = over(ns, "pnRoleL"), over(ns, "specDD"), over(ns, "pnRoleH"), over(ns, "pnNoteL")
    check(text(lab) == "Role", label, "Role label", text(lab))
    lr, ddr, hr, nr = rect(lua, lab), rect(lua, dd), rect(lua, hint), rect(lua, note)
    check(ddr[1] + ddr[3] < lr[1], label, "Role row under the Spec dropdown", ddr, lr)
    check(rs[0][1] - (lr[1] + lr[3]) >= 8, label, "clear gap between the label and the buttons", lr, rs[0])
    check(abs(rs[0][0] - lr[0]) < EPS and abs(rs[2][0] + rs[2][2] - (ddr[0] + ddr[2])) < EPS, label, "row spans the dialog's input width", rs, ddr)
    check(text(hint) == "Starts as your spec's role. Change it for this raid only.", label, "hint", text(hint))
    check(fs_col(hint) == kcol(lua, ns, "ink3") and rs[0][1] + rs[0][3] < hr[1] < nr[1], label, "hint in ink3 under the row, above Note", hr, nr)
    check(lines(lua, hint) == 1, label, "hint is one line")
    check(not text_problems(lua, ns), label, "c2 text fits", text_problems(lua, ns))
    # defaults: Holy (active talents) starts as Healer; picking Shadow moves it to DPS
    p = lambda: ns.ui.pst.raids.panel
    check(p().spec == "Holy" and p().role == "HEALER" and chosen_role(ns) == ["HEALER"], label, "Holy starts as Healer", p().role, chosen_role(ns))
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Shadow') end", ns))
    check(p().spec == "Shadow" and p().role == "DPS" and chosen_role(ns) == ["DPS"], label, "Shadow starts as DPS", p().role)
    # the spec dropdown keeps the spec's own role beside it; the Role row is the 3-way choice
    check(text(over(ns, "specDD").label) == "Shadow", label, "spec dropdown")
    # a hand pick survives a spec change
    click(over(ns, "roleTANK"))
    check(p().role == "TANK" and chosen_role(ns) == ["TANK"], label, "pick Tank by hand")
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Holy') end", ns))
    check(p().spec == "Holy" and p().role == "TANK", label, "hand-picked role kept on a spec change", p().role)
    # Sign up stays off without a role
    ev(lua, "function(ns) ns.ui.pst.raids.panel.role = nil ns.ui.redraw() end", ns)
    sub = over(ns, "pnSubmit")
    check(not sub.IsEnabled(sub) and sub.dim and chosen_role(ns) == [], label, "Sign up disabled without a role")
    click(over(ns, "roleDPS"))
    sub = over(ns, "pnSubmit")
    check(sub.IsEnabled(sub) and not sub.dim, label, "Sign up enabled with character, spec and role")
    click(sub)
    e = ns.db().outbox["signup:2"]
    check(ns.ui.pst.raids.panel is None and e is not None and e.args.role == "DPS" and e.args.spec == "Holy", label, "role in the outbox args", errors(ns))
    check(e.sub == "Testchar · Holy · DPS", label, "outbox row sub shows the role", e.sub)
    j = ev(lua, "function(ns, s) local _, _, j = ns.decodeString(s) return j.p.role end", ns, e.s)
    check(j == "DPS", label, "payload role", j)
    # the Sync page's outbox row shows it
    ns.ui.show("sync", lua.table_from({"tab": "outbox"}))
    subs = list(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check(any(s_ and s_.startswith("Testchar · Holy · DPS") for s_ in subs), label, "Sync outbox row sub", subs)
    # editing: starts with the pending change's role, not the spec's
    ns.ui.show("raids", lua.table_from({"tab": "raids"}))
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(p().edit and p().spec == "Holy" and p().role == "DPS" and chosen_role(ns) == ["DPS"], label, "edit starts with the sign-up's role", p().role)
    # a pending entry from an older addon (no role) still loads: the spec's role, Save enabled
    ev(lua, "function(ns) ns.ui.pst.raids.panel = nil ns.ui.openSignup(4) end", ns)
    sv = over(ns, "pnSubmit")
    check(p().edit and p().spec == "Holy" and p().role == "HEALER" and sv.IsEnabled(sv) and text(sv.label) == "Save", label, "old pending entry without role loads", p().role)
    check(text(body(ns, "t4You").label) == "Pending · Testchar", label, "old pending entry still shows Pending")


def _role_rt(label, signups=None, outbox=None):
    """Testchar (priest) and Testwar (warrior), both level 60 and linked, so the dialog can switch characters."""
    toons = dict(F.TOONS)
    toons[F.guid(0x11)] = dict(F.TOONS[F.guid(0x11)], level=60)
    me = F.me_section(signups=signups, chars=[{"guid": F.ME, "name": "Testchar", "class": "PRIEST", "level": 60, "main": True},
                                             {"guid": F.guid(0x11), "name": "Testwar", "class": "WARRIOR", "level": 60, "main": False}])
    lua, ns = F._runtime(label, toons=toons, outbox=outbox, feed_secs=F.feed(F.T0 - 540, F.T0 - 600, me=me))
    F._show(lua, ns, "raids", tab="raids")
    return lua, ns


def t_signup_role_char(label):
    """Picking another character starts the role over from its spec (Protection warrior: Tank); the feed's old four-way
    roles read as DPS when editing; the role is the dialog's only (nothing saved elsewhere)."""
    lua, ns = _role_rt(label)
    p = lambda: ns.ui.pst.raids.panel
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    click(over(ns, "roleDPS"))
    check(p().role == "DPS" and p().roleByHand, label, "hand pick before the character change")
    click(over(ns, "charDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testwar') end", ns))
    check(p().name == "Testwar" and p().spec == "Protection" and p().role == "TANK" and not p().roleByHand and chosen_role(ns) == ["TANK"],
          label, "character change resets spec and role (Protection: Tank)", p().spec, p().role)
    # after the reset the role follows the spec again
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Arms') end", ns))
    check(p().role == "DPS", label, "role follows the spec again after a character change", p().role)
    # nothing about the role is remembered outside the dialog
    click(over(ns, "pnCancel"))
    saved = ev(lua, """function() local n = 0
      for _, t in ipairs({ GuildaddonDB, GuildaddonDB.settings or {}, GuildaddonDB.chars or {}, GuildaddonDB.toons or {} }) do
        for k, v in pairs(t) do
          if type(k) == "string" and k:lower():find("role") then n = n + 1 end
          if type(v) == "table" then for k2 in pairs(v) do if type(k2) == "string" and k2:lower():find("role") then n = n + 1 end end end
        end
      end
      return n end""")
    check(saved == 0 and not ns.db().outbox["signup:2"], label, "role not remembered", saved)
    # the feed's sign-up role wins over the spec's, and an old MELEE reads as DPS
    lua, ns = _role_rt(label, signups=[{"group": 2, "guid": F.ME, "spec": "Holy", "role": "MELEE", "at": F.T0 - 3600}])
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(ns.ui.pst.raids.panel.edit and ns.ui.pst.raids.panel.role == "DPS", label, "feed MELEE reads as DPS when editing", ns.ui.pst.raids.panel.role)
    lua, ns = _role_rt(label, signups=[{"group": 2, "guid": F.ME, "spec": "Shadow", "role": "HEALER", "at": F.T0 - 3600}])
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(ns.ui.pst.raids.panel.role == "HEALER", label, "feed sign-up role kept over the spec's", ns.ui.pst.raids.panel.role)
    # a pending change with a role: that role
    ob = {"signup:2": {"type": "signup", "s": "!BF:signup:v2:x", "t": F.T0 - 300, "id": "d" * 32, "state": "Pending", "label": "Signup · Blackwing Lair",
                       "sub": "Testchar · Holy · Tank", "group": 2, "guid": F.ME, "args": {"op": "set", "spec": "Holy", "role": "TANK"}}}
    lua, ns = _role_rt(label, outbox=ob)
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(ns.ui.pst.raids.panel.role == "TANK", label, "pending change's role", ns.ui.pst.raids.panel.role)
    check(not errors(ns), label, "errors", errors(ns))


def _hybrid_rt(label):
    """Testchar (priest), Testdru (druid), Testsha (shaman) and Testhunt (hunter), all level 60 and linked."""
    dru, sha, hun = F.guid(0x14), F.guid(0x15), F.guid(0x16)
    toons = dict(F.TOONS)
    toons[dru] = {"name": "Testdru", "realm": "Testrealm", "class": "DRUID", "level": 60, "guild": "Example Guild", "t": F.T0}
    toons[sha] = {"name": "Testsha", "realm": "Testrealm", "class": "SHAMAN", "level": 60, "guild": "Example Guild", "t": F.T0}
    toons[hun] = {"name": "Testhunt", "realm": "Testrealm", "class": "HUNTER", "level": 60, "guild": "Example Guild", "t": F.T0}
    chars = {F.ME: {"secret": F.SECRET, "linkedAt": F.T0 - 2 * F.DAY}, dru: {"secret": F.SECRET}, sha: {"secret": F.SECRET},
             hun: {"secret": F.SECRET}}
    me = F.me_section(chars=[{"guid": F.ME, "name": "Testchar", "class": "PRIEST", "level": 60, "main": True},
                             {"guid": dru, "name": "Testdru", "class": "DRUID", "level": 60, "main": False},
                             {"guid": sha, "name": "Testsha", "class": "SHAMAN", "level": 60, "main": False},
                             {"guid": hun, "name": "Testhunt", "class": "HUNTER", "level": 60, "main": False}])
    lua, ns = F._runtime(label, toons=toons, chars=chars, feed_secs=F.feed(F.T0 - 540, F.T0 - 600, me=me))
    F._show(lua, ns, "raids", tab="raids")
    return lua, ns


def t_signup_dps_type(label):
    """Melee/Ranged sub-choice only for Druid and Shaman when DPS is picked; Hunters are always ranged and get no row
    (owner, 2026-12-03). Other classes derive it automatically. The string carries dpsType."""
    lua, ns = _hybrid_rt(label)
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    p = lambda: ns.ui.pst.raids.panel
    typ = lambda: [dt for dt in ("melee", "ranged") if over(ns, "dps" + dt) is not None and shown(over(ns, "dps" + dt))]
    # priest (the player): no row, even on DPS
    check(getattr(p(), "class") == "PRIEST", label, "starts as the player")
    click(over(ns, "roleDPS"))
    check(p().role == "DPS" and typ() == [], label, "priest on DPS: no Melee/Ranged row", typ())
    check(p().dpsType == "ranged", label, "priest Shadow/Holy as DPS is ranged", p().dpsType)
    # Druid: row appears on DPS, defaults from spec
    click(over(ns, "charDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testdru') end", ns))
    check(p().name == "Testdru" and getattr(p(), "class") == "DRUID", label, "switched to Testdru")
    # default first spec is Feral (Bear) (tank group first): role Tank, no row
    check(p().spec == "Feral (Bear)" and p().role == "TANK" and typ() == [], label, "Feral (Bear) starts as Tank, no row", p().spec, p().role, typ())
    click(over(ns, "roleDPS"))
    check(typ() == ["melee", "ranged"] and p().dpsType == "melee", label, "Druid DPS: row shown, Feral defaults to melee", typ(), p().dpsType)
    lab, hint = over(ns, "pnDtL"), over(ns, "pnDtH")
    check(text(lab) == "Melee or ranged", label, "sub-choice label", text(lab))
    check(text(hint) == "Starts as your spec. Change it for this raid only.", label, "sub-choice hint", text(hint))
    lr, r0 = rect(lua, lab), rect(lua, over(ns, "dpsmelee"))
    check(r0[1] - (lr[1] + lr[3]) >= 8, label, "clear gap between the label and the buttons", lr, r0)
    # switching spec moves the type until picked by hand
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Balance') end", ns))
    check(p().spec == "Balance" and p().dpsType == "ranged" and p().role == "DPS", label, "Balance defaults to ranged", p().dpsType)
    click(over(ns, "dpsmelee"))
    check(p().dpsType == "melee" and p().dpsTypeByHand, label, "pick melee by hand")
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Feral (Cat)') end", ns))
    check(p().spec == "Feral (Cat)" and p().dpsType == "melee", label, "hand-picked melee kept on a spec change", p().dpsType)
    # Sign up stays off without a type
    ev(lua, "function(ns) ns.ui.pst.raids.panel.dpsType = nil ns.ui.redraw() end", ns)
    sub = over(ns, "pnSubmit")
    check(not sub.IsEnabled(sub) and typ() == ["melee", "ranged"], label, "Sign up disabled without a melee/ranged pick")
    click(over(ns, "dpsranged"))
    sub = over(ns, "pnSubmit")
    check(sub.IsEnabled(sub), label, "Sign up enabled with a type")
    # leaving DPS hides the row
    click(over(ns, "roleHEALER"))
    check(p().role == "HEALER" and typ() == [] and p().dpsType is None, label, "Healer hides the row", typ(), p().dpsType)
    click(over(ns, "roleDPS"))
    click(over(ns, "dpsmelee"))
    click(over(ns, "pnSubmit"))
    e = ns.db().outbox["signup:2"]
    check(e is not None and e.args.role == "DPS" and e.args.dpsType == "melee", label, "outbox args carry dpsType", e and e.args)
    j = ev(lua, "function(ns, s) local _, _, j = ns.decodeString(s) return j.p.role, j.p.dpsType end", ns, e.s)
    check(list(j) == ["DPS", "melee"], label, "payload dpsType", j)
    # Shaman Enhancement is melee; Elemental is ranged
    ev(lua, "function(ns) ns.ui.openSignup(3) end", ns)
    click(over(ns, "charDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testsha') end", ns))
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Enhancement') end", ns))
    check(p().role == "DPS" and p().dpsType == "melee" and typ() == ["melee", "ranged"], label, "Enhancement defaults to melee", p().role, p().dpsType)
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Elemental') end", ns))
    check(p().dpsType == "ranged", label, "Elemental defaults to ranged", p().dpsType)
    click(over(ns, "pnCancel"))
    # Hunter: always ranged, no row, including Survival
    ev(lua, "function(ns) ns.ui.openSignup(4) end", ns)
    click(over(ns, "charDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testhunt') end", ns))
    click(over(ns, "specDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Survival') end", ns))
    check(getattr(p(), "class") == "HUNTER" and p().spec == "Survival" and p().role == "DPS", label, "Hunter Survival is DPS", p().spec, p().role)
    check(typ() == [] and p().dpsType == "ranged", label, "Hunter: no row, always ranged", typ(), p().dpsType)
    click(over(ns, "pnSubmit"))
    e = ns.db().outbox["signup:4"]
    j = ev(lua, "function(ns, s) local _, _, j = ns.decodeString(s) return j.p.dpsType end", ns, e.s)
    check(j == "ranged", label, "Hunter Survival payload is ranged", j)
    # bright buttons on the sub-choice
    ev(lua, "function(ns) ns.ui.openSignup(3) end", ns)
    click(over(ns, "charDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testdru') end", ns))
    click(over(ns, "roleDPS"))
    dim = btn_style(lua, lua.eval('function(ns) local b = ns.ui.K.newButton(UIParent) ns.ui.K.styleButton(b, "X", { disabled = true }) return b end')(ns))
    for dt in ("melee", "ranged"):
        b = over(ns, "dps" + dt)
        st = btn_style(lua, b)
        check(not b.dim and st["enabled"] and st["text"] != dim["text"] and st["bg"] != dim["bg"], label, "dpsType button bright", dt, st)
    check(not errors(ns), label, "errors", errors(ns))


def t_roster_roles_dps(label):
    """Roster rows (board, pool and Signups tab) show Tank, Healer, Melee and Ranged icons; the Signups tab never
    prints the words Melee or Ranged."""
    lua, ns = F.build(label, "c3")
    icon = lambda r: ev(lua, "function(ns, r) return ns.ui.K.ROLE_ICON[r] end", ns, r)
    allowed = {icon("TANK"), icon("HEALER"), icon("MELEE"), icon("RANGED")}
    def role_textures(pattern):
        import re
        out = []
        for k, w in ns.ui.canvas.body.w.items():
            if isinstance(k, str) and re.fullmatch(pattern, k) and w is not None and w.img is not None and shown(w.img):
                out.append(w.img.GetTexture(w.img))
        return out
    board = role_textures(r"(g\d+m\d+|p\d+)R")
    check(board and set(board) <= allowed and icon("MELEE") in board and icon("RANGED") in board,
          label, "board role icons are Tank, Healer, Melee or Ranged", set(board))
    click(head(ns, "tab2Hit"))
    tab = role_textures(r"s\d+R")
    check(tab and set(tab) <= allowed and icon("MELEE") in tab and icon("RANGED") in tab,
          label, "Signups tab role icons are Tank, Healer, Melee or Ranged", set(tab))
    words = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Melee" not in words and "Ranged" not in words and "MELEE" not in words and "RANGED" not in words, label, "Signups tab: no Melee or Ranged", words[:200])


def t_roster_role_icons(label):
    """Priest and other ranged/melee/healer/tank role icons render accurately in both group slots and the SIGNUPS pool
    (and on the Signups tab), matching K.raidCounts."""
    members = [
        # Group 1: Priest Healer, Priest generic DPS (Shadow), Priest generic DPS (no spec), Warrior generic DPS, Rogue generic DPS
        {"guid": F.guid(0x90), "name": "TestpriestH", "class": "PRIEST", "role": "HEALER", "spec": "Holy", "party": 1, "slot": 1, "signed": True},
        {"guid": F.guid(0x91), "name": "TestpriestS", "class": "PRIEST", "role": "DPS", "spec": "Shadow", "party": 1, "slot": 2, "signed": True},
        {"guid": F.guid(0x92), "name": "TestpriestN", "class": "PRIEST", "role": "DPS", "spec": None, "party": 1, "slot": 3, "signed": True},
        {"guid": F.guid(0x93), "name": "TestwarD", "class": "WARRIOR", "role": "DPS", "spec": None, "party": 1, "slot": 4, "signed": True},
        {"guid": F.guid(0x94), "name": "TestrogD", "class": "ROGUE", "role": "DPS", "spec": "Combat", "party": 1, "slot": 5, "signed": True},
        # Group 2: Mage/Warlock/Hunter generic DPS, Warrior Tank, Druid ranged DPS (dpsType)
        {"guid": F.guid(0x95), "name": "TestmageD", "class": "MAGE", "role": "DPS", "spec": None, "party": 2, "slot": 1, "signed": True},
        {"guid": F.guid(0x96), "name": "TestlockD", "class": "WARLOCK", "role": "DPS", "spec": None, "party": 2, "slot": 2, "signed": True},
        {"guid": F.guid(0x97), "name": "TesthuntD", "class": "HUNTER", "role": "DPS", "spec": None, "party": 2, "slot": 3, "signed": True},
        {"guid": F.guid(0x98), "name": "TestwarT", "class": "WARRIOR", "role": "TANK", "spec": "Protection", "party": 2, "slot": 4, "signed": True},
        {"guid": F.guid(0x99), "name": "TestdruR", "class": "DRUID", "role": "DPS", "dpsType": "ranged", "spec": None, "party": 2, "slot": 5, "signed": True},
        # SIGNUPS pool: own Priest (generic DPS), Priest (spec-only Holy -> healer), Priest (HEALER), Paladin (generic DPS), Shaman (melee dpsType), role-less
        {"guid": F.ME, "name": "Testchar", "class": "PRIEST", "role": "DPS", "spec": "Shadow", "party": None, "slot": None, "signed": True},
        {"guid": F.guid(0x9a), "name": "TestpoolH1", "class": "PRIEST", "role": None, "spec": "Holy", "party": None, "slot": None, "signed": True},
        {"guid": F.guid(0x9b), "name": "TestpoolH2", "class": "PRIEST", "role": "HEALER", "spec": "Discipline", "party": None, "slot": None, "signed": True},
        {"guid": F.guid(0x9c), "name": "TestpalD", "class": "PALADIN", "role": "DPS", "spec": None, "party": None, "slot": None, "signed": True},
        {"guid": F.guid(0x9d), "name": "TestshaM", "class": "SHAMAN", "role": "DPS", "dpsType": "melee", "spec": None, "party": None, "slot": None, "signed": True},
        {"guid": F.guid(0x9e), "name": "Testnone", "class": "PRIEST", "role": None, "spec": None, "party": None, "slot": None, "signed": True},
    ]
    ros = {"rosters": [{"group": 1, "members": members}]}
    lua, ns = invite_rt(label, rosters=ros)
    icon = lambda r: ev(lua, "function(ns, r) return ns.ui.K.ROLE_ICON[r] end", ns, r)
    def row_tex(prefix):
        w = body(ns, prefix + "R")
        return w.img.GetTexture(w.img) if (w is not None and w.img is not None and shown(w.img)) else None

    # Group slots
    check(row_tex("g1m1") == icon("HEALER"), label, "group Priest HEALER -> healer icon", row_tex("g1m1"))
    check(row_tex("g1m2") == icon("RANGED"), label, "group Priest Shadow DPS -> ranged icon", row_tex("g1m2"))
    check(row_tex("g1m3") == icon("RANGED"), label, "group Priest generic DPS (no spec) -> ranged icon", row_tex("g1m3"))
    check(row_tex("g1m4") == icon("MELEE"), label, "group Warrior generic DPS -> melee icon", row_tex("g1m4"))
    check(row_tex("g1m5") == icon("MELEE"), label, "group Rogue generic DPS -> melee icon", row_tex("g1m5"))
    check(row_tex("g2m1") == icon("RANGED"), label, "group Mage generic DPS -> ranged icon", row_tex("g2m1"))
    check(row_tex("g2m2") == icon("RANGED"), label, "group Warlock generic DPS -> ranged icon", row_tex("g2m2"))
    check(row_tex("g2m3") == icon("RANGED"), label, "group Hunter generic DPS -> ranged icon", row_tex("g2m3"))
    check(row_tex("g2m4") == icon("TANK"), label, "group Warrior TANK -> tank icon", row_tex("g2m4"))
    check(row_tex("g2m5") == icon("RANGED"), label, "group Druid dpsType=ranged -> ranged icon", row_tex("g2m5"))

    # SIGNUPS pool
    pool_by_name = {text(body(ns, "p%dN" % i)): "p%d" % i for i in range(1, 20) if shown(body(ns, "p%dN" % i))}
    check(row_tex(pool_by_name["Testchar"]) == icon("RANGED"), label, "pool own Priest DPS -> ranged icon", row_tex(pool_by_name["Testchar"]))
    check(row_tex(pool_by_name["TestpoolH1"]) == icon("HEALER"), label, "pool Priest spec=Holy (no role) -> healer icon", row_tex(pool_by_name["TestpoolH1"]))
    check(row_tex(pool_by_name["TestpoolH2"]) == icon("HEALER"), label, "pool Priest HEALER -> healer icon", row_tex(pool_by_name["TestpoolH2"]))
    check(row_tex(pool_by_name["TestpalD"]) == icon("MELEE"), label, "pool Paladin generic DPS -> melee icon", row_tex(pool_by_name["TestpalD"]))
    check(row_tex(pool_by_name["TestshaM"]) == icon("MELEE"), label, "pool Shaman dpsType=melee -> melee icon", row_tex(pool_by_name["TestshaM"]))
    check(row_tex(pool_by_name["Testnone"]) is None and text(body(ns, pool_by_name["Testnone"] + "R-")) == "-",
          label, "pool role-less Priest -> dash, no icon")

    # Signups tab
    click(head(ns, "tab2Hit"))
    tab_by_name = {text(body(ns, "s%dN" % i)): "s%d" % i for i in range(1, 30) if shown(body(ns, "s%dN" % i))}
    check(row_tex(tab_by_name["Testchar"]) == icon("RANGED"), label, "signups tab Priest DPS -> ranged icon", row_tex(tab_by_name["Testchar"]))
    check(row_tex(tab_by_name["TestpoolH1"]) == icon("HEALER"), label, "signups tab Priest spec=Holy -> healer icon", row_tex(tab_by_name["TestpoolH1"]))
    check(row_tex(tab_by_name["TestwarD"]) == icon("MELEE"), label, "signups tab Warrior generic DPS -> melee icon", row_tex(tab_by_name["TestwarD"]))
    check(not errors(ns), label, "roster role icons: no errors", errors(ns))


def t_characters_last_upload(label):
    """PR 32 item 3: the Last upload column is a time or a dash only; the row tooltip has the full detail or the account note."""
    lua, ns = merged_rt(label)
    check(not errors(ns), label, "last upload: UI errors", errors(ns))
    for i in range(1, 9):
        last = text(body(ns, "r%dLast" % i))
        check(TIME_OR_DASH.match(last or "") and "account" not in last.lower() and "WoW" not in last, label, "last upload is a time or dash", i, last)
    for i in (6, 7, 8):
        check(text(body(ns, "r%dLast" % i)) == "-", label, "feed-only: dash (no upload time in the feed)", i)
        lua.globals().E2E_ENTER(body(ns, "r%dTip" % i))
        ls = tip_lines(lua)
        check(len(ls) >= 3 and "another WoW account" in ls[1] and "uploads come from that account" in ls[1], label, "feed-only tooltip", i, ls)
        check(any(l.startswith("Last upload:") for l in ls), label, "feed-only tooltip says there is no upload time", ls)
    # the hover covers the name and the last-upload cell, and stops before the action column
    tip_r, name_r, last_r = rect(lua, body(ns, "r6Tip")), rect(lua, body(ns, "r6Name")), rect(lua, body(ns, "r6Last"))
    check(tip_r[0] <= name_r[0] and tip_r[0] + tip_r[2] >= last_r[0] + 20, label, "row tooltip spans name to last upload", tip_r, name_r, last_r)
    note = body(ns, "r2Note")
    check(tip_r[0] + tip_r[2] <= rect(lua, note)[0] + rect(lua, note)[2] - 60, label, "row tooltip leaves the action column", tip_r, rect(lua, note))
    # this account's rows: every row has the full last-upload detail in its tooltip
    for i in range(1, 6):
        lua.globals().E2E_ENTER(body(ns, "r%dTip" % i))
        ls = tip_lines(lua)
        check(any(l.startswith("Last upload:") for l in ls), label, "local row tooltip has the last upload", i, ls)
    # an upload of this character: the cell is short, the tooltip has the date, time and state
    outbox = {"gbank:1": {"type": "gbank", "s": "!BF:gbank:v1:x", "t": F.T0 - 1500, "id": "d" * 32, "state": "Accepted", "guid": F.ME}}
    lua, ns = F._runtime(label, outbox=outbox, feed_secs=F.feed(F.T0 - 540, F.T0 - 600))
    F._show(lua, ns, "chars", tab="list")
    last = body(ns, "r1Last")
    want = ev(lua, "function(ns, t) return ns.ui.K.dateTime(t) end", ns, F.T0 - 1500)
    check(text(last) == want and TIME_OR_DASH.match(text(last)), label, "local last upload is date and time only", text(last), want)
    check(last.GetStringWidth(last) <= rect(lua, last)[2] + EPS, label, "last upload fits its column", last.GetStringWidth(last), rect(lua, last))
    lua.globals().E2E_ENTER(body(ns, "r1Tip"))
    ls = tip_lines(lua)
    day = ev(lua, "function(ns, t) return ns.ui.K.dateShort(t) end", ns, F.T0 - 1500)
    check(any(l.startswith("Last upload: Guild bank, %s, " % day) and " · " in l for l in ls), label, "local tooltip detail: date, time, state", ls)


def t_characters_link_actions(label):
    """PR 32 item 5: no Relink on a correctly linked current character's row; Link... only when it is not linked; relink on
    the Link tab as a quiet text action."""
    lua, ns = F.build(label, "b1")
    check(text(body(ns, "r1Name")) == "Testchar" and not shown(body(ns, "r1Act")), label, "linked current character: no row action")
    check(all(text(b.label) != "Relink..." for _, b in all_buttons(lua, ns)), label, "no Relink... button on the list")
    lua.globals().E2E_ENTER(body(ns, "r1Tip"))
    check(any("Link this character" in l for l in tip_lines(lua)), label, "linked row tooltip points to the Link tab", tip_lines(lua))
    # not linked: a prominent Link... (pri)
    lua, ns = F._unlinked(label)
    F._show(lua, ns, "chars", tab="list")
    i = [i for i in range(1, 6) if text(body(ns, "r%dName" % i)) == "Testchar"][0]
    act = body(ns, "r%dAct" % i)
    check(shown(act) and text(act.label) == "Link..." and act.styleOpts.variant == "pri", label, "unlinked current character: Link... (pri)")
    click(act)
    check(ns.ui.pst.chars.tab == "link", label, "Link... opens the Link tab")
    # pending: neither
    outbox = {"link:" + F.ME: {"type": "link", "s": "!BF:link:v2:x", "t": F.T0 - 60, "id": "f" * 32, "state": "Pending", "guid": F.ME}}
    lua, ns = F._runtime(label, outbox=outbox, chars={})
    F._show(lua, ns, "chars", tab="list")
    i = [i for i in range(1, 6) if text(body(ns, "r%dName" % i)) == "Testchar"][0]
    check(text(body(ns, "r%dState" % i).label) != "Link pending" or not shown(body(ns, "r%dAct" % i)), label, "pending: no row action")
    # the Link tab, already linked: a real Relink button; it opens a dialog over the linked view, Cancel comes back
    lua, ns = F.build(label, "b4")
    rl = body(ns, "relink")
    check(shown(rl) and rl.styleOpts.variant not in ("plain", "ghost", "link") and text(rl.label) == "Relink this character", label, "Link tab: real Relink button, no dots", text(rl.label) if rl else None)
    check(fs_col(rl.label) != kcol(lua, ns, "ink3"), label, "Link tab Relink readable", fs_col(rl.label))
    open_r, goto_r = rect(lua, body(ns, "openSite")), rect(lua, body(ns, "goRaids"))
    rr = rect(lua, rl)
    check(abs(open_r[1] - rr[1]) < 1 and abs(goto_r[1] - rr[1]) < 1 and rr[0] > goto_r[0] + goto_r[2], label, "Relink on the same row as the other actions", open_r, goto_r, rr)
    click(rl)
    check(ns.ui.pst.chars.view == "done" and ns.ui.pst.chars.relink, label, "Relink keeps the linked view behind a dialog", ns.ui.pst.chars.view)
    panel = ns.ui.relinkInner
    check(panel is not None and shown(panel) and shown(over(ns, "rlTitle")) and "Relink" in text(over(ns, "rlTitle")), label, "relink dialog open")
    check(shown(panel.c.w["code"]), label, "dialog holds the code step")
    check(shown(over(ns, "rlCancel")) and text(over(ns, "rlCancel").label) == "Cancel", label, "dialog has Cancel")
    check(shown(over(ns, "rlClose")), label, "dialog has the X")
    check(not errors(ns), label, "relink dialog errors", errors(ns))
    # No divider under the last step: only the footer line sits below "Done: the site confirms on the next sync".
    ic = ns.ui.relinkInner.c
    s4line = ic.w["s4Line"] if "s4Line" in ic.w else None
    check(s4line is None or not shown(s4line), label, "relink dialog: no divider after the last step")
    check(shown(ic.w["s3Line"]), label, "relink dialog: still a divider between earlier steps")
    click(over(ns, "rlCancel"))
    check(not ns.ui.pst.chars.relink and shown(body(ns, "relink")) and not shown(panel), label, "Cancel returns to the linked view")
    click(body(ns, "relink"))
    click(over(ns, "rlClose"))
    check(not ns.ui.pst.chars.relink and shown(body(ns, "relink")), label, "X closes the dialog too")
    click(body(ns, "relink"))
    # Linked row: the site feed's link date, else the date this PC made it, else no row
    lua, ns = F.build(label, "b4")
    lab = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Linked" in lab and not any(text(body(ns, "fact%dL" % k)) == "Linked" and text(body(ns, "fact%d" % k)) == "-" for k in (1, 2, 3, 4) if body(ns, "fact%d" % k)), label, "no 'Linked -' row")
    ev(lua, "function(ns) local d = ns.db() for g, c in pairs(d.chars) do c.linkedAt = nil end ns.feed.get('me').links = {} end", ns)
    ns.ui.redraw()
    rows = [text(body(ns, "fact%dL" % k)) for k in (1, 2, 3, 4) if body(ns, "fact%dL" % k) and shown(body(ns, "fact%dL" % k))]
    check("Linked" not in rows, label, "no date known: the Linked row is hidden", rows)
    # the Open on the site and Relink tooltips use the theme's grey and wrap (they were a red unwrapped line)
    g = lua.globals()
    for key in ("relink", "openSite"):
        g.E2E_ENTER(body(ns, key))
        tip = g.GameTooltip
        last = tip.GetLine(tip, tip.NumLines(tip))
        check(tip.IsVisible(tip) and fs_col(last) == kcol(lua, ns, "ink2") and last._wrapWanted, label, "tooltip line is grey and wraps: " + key, fs_col(last))
        g.E2E_LEAVE(body(ns, key))


def t_close_buttons(label):
    """Every close X is drawn centred in its button, and the dialog X has no tooltip and no dimming: hovering it highlights
    the button only."""
    lua, ns = F.build(label, "b4")
    g = lua.globals()

    def centred(b, what):
        bars = b.xBars
        br = rect(lua, b)
        bc = (br[0] + br[2] / 2, br[1] + br[3] / 2)
        ok = bars is not None and all(shown(x) for x in bars.values())
        check(ok, label, what + ": X bars drawn", bars)
        if ok:
            for x in bars.values():
                r = rect(lua, x)
                check(abs(r[0] + r[2] / 2 - bc[0]) < .6 and abs(r[1] + r[3] / 2 - bc[1]) < .6, label, what + ": bar centred in the button", r, br)
            check(not shown(b.label) or text(b.label) == "", label, what + ": no stray glyph", text(b.label))
    # the site's Link page dialog (Open on the site)
    click(body(ns, "openSite"))
    x = over(ns, "urlClose")
    centred(x, "link dialog X")
    g.E2E_ENTER(x)
    check(not g.GameTooltip.IsVisible(g.GameTooltip), label, "link dialog X: no tooltip")
    veil = over(ns, "veilHit")
    check(not shown(veil.hl), label, "dialog veil never tints on hover", shown(veil.hl))
    g.E2E_LEAVE(x)
    click(x)
    # the relink dialog
    click(body(ns, "relink"))
    centred(over(ns, "rlClose"), "relink dialog X")
    click(over(ns, "rlCancel"))
    # the sign-up dialog and the Add an item dialog
    lua, ns = F.build(label, "c2")
    centred(over(ns, "pnClose"), "sign-up dialog X")
    lua, ns = F.build(label, "d1")
    click(head(ns, "addRow"))
    centred(panel(ns, "edClose"), "Add an item dialog X")


def t_site_data_time(label):
    """PR 32 item 4: the Site data tile shows one time from one source."""
    # the uploader runs on this PC (Feed.lua written 10 min before login): when it received the data
    lua, ns = F._home(label)
    F._show(lua, ns, "sync", tab="status")
    x = text(body(ns, "tile3X"))
    want = "Received " + ev(lua, "function(ns) return ns.ui.K.when(ns.feed.fetched()) end", ns) + "."
    check(x == want, label, "site data: received time with the uploader here", x, want)
    check("Built" not in x and "received" not in x, label, "site data: no mixed times", x)
    # f1: Feed.lua is 3 h old and the data came by relay: the newest section time, not the old file's
    lua, ns = F.build(label, "f1")
    x = text(body(ns, "tile3X"))
    want = "Updated " + ev(lua, "function(ns) return ns.ui.K.when(ns.feed.lastUpdate()) end", ns) + "."
    check(x == want, label, "site data: updated time when the uploader isn't here", x, want)
    check("Received" not in x and "Built" not in x, label, "site data: one time only", x)
    # no Feed.lua time at all: the newest section time
    ev(lua, "function(ns) ns.feed.file = nil ns.ui.redraw() end", ns)
    check(ev(lua, "function(ns) return ns.feed.fetched() end", ns) is None, label, "site data: Feed.lua time gone")
    check(text(body(ns, "tile3X")) == want, label, "site data: updated time without Feed.lua", text(body(ns, "tile3X")), want)

def t_contrast_tokens(label):
    """PR 32 item 7: body, secondary and muted text clear WCAG AA on the window background; dividers are visible."""
    lua, ns = F.build(label, "a")
    bg = kcol(lua, ns, "bg")
    ratios = {k: contrast(kcol(lua, ns, k), bg) for k in ("ink", "ink2", "ink3", "line", "edge2", "inputEdge", "btnEdge")}
    check(ratios["ink"] >= 15 and ratios["ink2"] >= 9 and ratios["ink3"] >= 6, label, "text tokens clear AA with margin", ratios)
    check(ratios["ink"] > ratios["ink2"] > ratios["ink3"], label, "text tokens keep their order", ratios)
    check(ratios["line"] >= 1.7 and ratios["edge2"] >= 2 and ratios["inputEdge"] >= 2.3, label, "dividers and edges raised", ratios)
    check(ratios["btnEdge"] > ratios["ink3"], label, "enabled button edge brighter than muted text", ratios)


def t_loot_model(label):
    """Loot recording is automatic: no Start button, a status that says so, no manual Stop. "Add an item" (not "Add a row"),
    the count in each filter pill shares its word's centre line, and the threshold shows only where it means something."""
    lua, ns = F.build(label, "d1")
    g = lua.globals()
    check(body(ns, "start") is None or not shown(body(ns, "start")), label, "no Start recording button while recording")
    check(text(head(ns, "addRow").label) == "Add an item", label, "button reads Add an item", text(head(ns, "addRow").label))
    g.E2E_ENTER(body(ns, "recTip"))
    lines = " ".join(tip_lines(lua))
    check("automatic" in lines and "nothing to start or stop" in lines.lower(), label, "status tooltip says it is automatic", lines)
    g.E2E_LEAVE(body(ns, "recTip"))
    for i in (1, 2, 3):
        lab, n = rect(lua, body(ns, "filter%d" % i).label), rect(lua, body(ns, "filter%d" % i).cnt)
        check(abs((lab[1] + lab[3] / 2) - (n[1] + n[3] / 2)) < 1, label, "pill %d: count centred on the word's line" % i, lab, n)
    click(head(ns, "addRow"))
    check(text(panel(ns, "edItem")) == "Add an item", label, "dialog title Add an item", text(panel(ns, "edItem")))
    click(panel(ns, "edClose"))
    # nothing recorded: the banner explains, no Start; an empty list says so; the threshold needs a group
    ev(lua, "function(ns) local d = ns.db() d.loot.sessions = {} d.loot.current = nil end", ns)
    ns.ui.redraw()
    ban = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Not recording yet" in ban and "automatically" in ban and (body(ns, "start") is None or not shown(body(ns, "start"))), label, "no list: explains, no Start", ban[:200])
    ev(lua, "function(ns) local s = ns.loot.start(true) s.ml = nil ns.loot.isML = function() return false end GetNumGroupMembers = function() return 0 end GetLootThreshold = function() return 2 end end", ns)
    ns.ui.redraw()
    check(shown(body(ns, "empty")) and text(body(ns, "empty")).startswith("No items recorded yet"), label, "empty list says so", text(body(ns, "empty")))
    check("threshold" not in text(body(ns, "ml")).lower(), label, "alone: no stray threshold line", text(body(ns, "ml")))
    ev(lua, "function(ns) GetNumGroupMembers = function() return 5 end end", ns)
    ns.ui.redraw()
    check("Loot threshold: Uncommon" in text(body(ns, "ml")), label, "in a group: labelled threshold", text(body(ns, "ml")))


def t_review_no_raid(label):
    """Review with no raid on the site for the night: a plain "No raid is scheduled on the site for tonight." (not a link
    error), the reason when the raid list hasn't loaded, a lazy re-match once a raid exists, and the window keeps its size
    and sidebar on the Review tab."""
    lua, ns = F.build(label, "d3")
    ev(lua, "function(ns) local s = ns.loot.current() s.group, s.event = nil, nil ns.feed.get('raids').raids = {} end", ns)
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    texts_ = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("No raid is scheduled on the site for" in texts_ and "matches this night" not in texts_, label, "plain no-raid message", texts_[:240])
    mr = foot(ns, "markReady")
    check(not mr.IsEnabled(mr), label, "can't send without a raid night")
    sizes = ev(lua, "function(ns) local w = ns.ui.win return { w:GetWidth(), w:GetHeight(), ns.ui.canvas.side.frame:IsVisible() and 1 or 0, ns.ui.canvas.head.frame:IsVisible() and 1 or 0 } end", ns)
    check(list(sizes.values()) == [940, 640, 1, 1], label, "Review keeps 940x640 with sidebar and header", list(sizes.values()))
    check(shown(side(ns, "nav1")) and shown(side(ns, "nav4")), label, "sidebar entries shown on Review")
    # the raid list not loaded at all: say that instead
    ev(lua, "function(ns) ns.feed.sections().raids = nil end", ns)
    ns.ui.redraw()
    texts2 = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("raid list hasn't reached the addon yet" in texts2, label, "no raid list: says so", texts2[:240])
    # a raid night turns up around the session: the session matches it on the next look
    lua2, ns2 = F.build(label, "d3")
    got = ev(lua2, """function(ns) local s = ns.loot.current() s.group, s.event = nil, nil
      local r, e = ns.feed.raidAt(s.startedAt)
      return { ns.loot.matchRaid(s) and 1 or 0, s.group and 1 or 0 } end""", ns2)
    check(list(got.values()) == [1, 1], label, "lazy re-match picks the raid up", list(got.values()))


def t_page_error_keeps_window(label):
    """A page that fails to draw leaves the sidebar, header and footer in place and says so in the pane."""
    lua, ns = F.build(label, "d3")
    ev(lua, "function(ns) ns.ui.pages.loot.render = function() error('boom') end end", ns)
    ns.ui.redraw()
    check(shown(side(ns, "nav1")) and shown(body(ns, "renderErr")), label, "sidebar stays, pane explains", errors(ns))
    check(any("render loot" in e for e in errors(ns)), label, "error kept for the authors")
    sizes = ev(lua, "function(ns) local w = ns.ui.win return { w:GetWidth(), w:GetHeight() } end", ns)
    check(list(sizes.values()) == [940, 640], label, "size unchanged", list(sizes.values()))


def t_sync_freshness(label):
    """The feed's "as of" time is the uploader's last confirmation for sections its Feed.lua carried (a quiet section keeps
    an old own time), and its own time otherwise; the Status table keeps its chips in one column and says what to do; the
    Log table shows name and time, details behind a toggle."""
    lua, ns = F.build(label, "f1")
    # f1: Feed.lua fetched 3 h before now, loot changed 2 days ago, relayed sections as old as their time
    r = ev(lua, """function(ns) local out = {}
      for _, n in ipairs({ 'raids', 'loot' }) do local s = ns.feed.section(n) out[#out + 1] = (ns.feed.asOf(n) or 0) - s.t end
      return out end""", ns)
    asof = list(r.values())
    check(all(d >= 0 for d in asof), label, "as-of is never older than the section's own time", asof)
    # chips: one column, whatever their text
    xs = [rect(lua, body(ns, "d%dC" % i).bg)[0] for i in range(1, 6)]
    check(max(xs) - min(xs) < .6, label, "status chips start at one x", xs)
    ts = [rect(lua, body(ns, "d%dT" % i))[0] for i in range(1, 6)]
    check(max(ts) - min(ts) < .6 and ts[0] < xs[0], label, "times in their own column, left of the chips", ts)
    adv = body(ns, "dAdvice")
    check(adv is not None and shown(adv) and text(adv), label, "advice line under the table", text(adv))
    check("Sync now" in text(adv) or "uploader" in text(adv), label, "advice says what to do", text(adv))
    # Log tab: no version or source columns by default
    F._show(lua, ns, "sync", tab="log")
    check(not any(body(ns, "l%dR" % i) is not None and shown(body(ns, "l%dR" % i)) for i in range(1, 8)), label, "no version column by default")
    check(not any(body(ns, "l%dF" % i) is not None and shown(body(ns, "l%dF" % i)) for i in range(1, 8)), label, "no source column by default")
    allt = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Feed.lua" not in allt and "rev " not in allt, label, "no Feed.lua or rev text", allt[:200])
    check(shown(body(ns, "l1")) and shown(body(ns, "l1T")), label, "name and last updated time")
    click(body(ns, "logDetails"))
    check(shown(body(ns, "l1R")) and shown(body(ns, "l1F")), label, "details toggle adds version and source")
    check(text(body(ns, "logDetails").label) == "Hide details", label, "toggle label flips")
    click(body(ns, "logDetails"))
    check(not shown(body(ns, "l1R")), label, "toggle hides them again")
    # "as of": a section 20 h old that the uploader confirmed 10 min ago is fresh; the same data confirmed 20 h ago is not
    for fetched_ago, want in ((600, "fresh"), (20 * 3600, "aging")):
        secs = F.feed(F.T0 - 20 * 3600, F.T0 - fetched_ago)
        lua3, ns3 = F._runtime(label, feed_secs=secs, fetched=F.T0 - fetched_ago)
        got = ev(lua3, "function(ns) return { (ns.feed.freshness('raids')), ns.feed.lastUpdate() } end", ns3)
        check(list(got.values())[0] == want and list(got.values())[1] == F.T0 - fetched_ago, label, "as-of for a file section, fetched %d s ago" % fetched_ago, list(got.values()))
    ev(lua3, "function(ns) ns.feed.file = nil end", ns3)
    own = ev(lua3, "function(ns) return ns.feed.asOf('raids') - ns.feed.section('raids').t end", ns3)
    check(own >= 0, label, "no file: the section's own time at least")


def t_loot_raid_instance(label):
    """Recording is only on inside a raid instance. A continent (Kalimdor, Eastern Kingdoms) never becomes a session
    or a label; leaving pauses the list; re-entering the same raid the same night resumes it; load closes a stale
    open-world session."""
    # Open world, a raid group, GetInstanceInfo named Kalimdor (as the client does): no session, no continent on the card.
    lua, ns = F._home(label)
    harness.leave_instance(lua, "Kalimdor", 1)
    lua.globals().E2E_RAID = lua.table_from([lua.table_from(["Testchar", "PRIEST", F.ME, 2, True])])
    lua.eval("function(ns) ns.loot.syncPlace() end")(ns)
    started = ev(lua, "function(ns) return (ns.loot.start(true)) end", ns)
    check(started is None and ev(lua, "function(ns) return ns.loot.current() end", ns) is None, label, "start refused in Kalimdor")
    ev(lua, "function() E2E_FIRE('ENCOUNTER_END', 672, 'Ragnaros', 9, 40, 1) end")
    check(ev(lua, "function(ns) return ns.loot.current() end", ns) is None, label, "boss kill in the open world starts nothing")
    F._show(lua, ns, "home")
    txt = text(body(ns, "tile2Text"))
    check(txt.startswith("Not recording\nStarts in a raid"), label, "home: not recording in the open world", txt)
    check(body(ns, "tile2Chip") is None or not shown(body(ns, "tile2Chip")), label, "home: no red chip in the open world")
    check("Kalimdor" not in txt and "Eastern Kingdoms" not in (txt or ""), label, "home: no continent on the card", txt)
    # The Loot page likewise
    F._show(lua, ns, "loot", tab="raid")
    shown_ = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Kalimdor" not in shown_ and "Eastern Kingdoms" not in shown_, label, "loot page: no continent", shown_[:200])
    check("Not recording yet" in shown_, label, "loot page empty state", shown_[:200])

    # Enter Molten Core, first boss kill starts a session labelled Molten Core (never GetRealZoneText).
    ev(lua, "function() GetRealZoneText = function() return 'Kalimdor' end end")
    # Recording needs the master looter in a scheduled guild raid: Molten Core is on the site from 19:00 (a list starts from
    # 1 h before), and the player is the looter, so move the clock into the window.
    ev(lua, "function() E2E_LOOT_METHOD = 'master' E2E_ML_PARTY = 0 end")
    lua.globals().E2E_ADVANCE(1500)
    harness.enter_raid(lua, "Molten Core", 409)
    harness.zone_change(lua)
    check(ev(lua, "function(ns) return ns.loot.inRaidInstance() end", ns) is True, label, "in Molten Core")
    check(ev(lua, "function(ns) return ns.loot.current() end", ns) is None, label, "entering the instance does not start a list by itself")
    ev(lua, "function() E2E_FIRE('ENCOUNTER_END', 672, 'Ragnaros', 9, 40, 1) end")
    info = ev(lua, """function(ns)
      local s = ns.loot.current()
      return { s and s.id, s and s.instance, s and s.mapId, ns.loot.isRecording(s) and 1 or 0, ns.loot.instanceLabel(s) }
    end""", ns)
    info = list(info.values())
    check(info[1] == "Molten Core" and info[2] == 409 and info[3] == 1 and info[4] == "Molten Core", label, "session is Molten Core, recording", info)
    sid = info[0]
    F._show(lua, ns, "home")
    txt = text(body(ns, "tile2Text"))
    check(txt.startswith("Molten Core ·") and "so far" in txt, label, "home recording text uses the instance", txt)
    check("Kalimdor" not in txt, label, "home recording: zone name is not used", txt)
    check(shown(body(ns, "tile2Chip")) and text(body(ns, "tile2Chip").label) == "Recording", label, "home red Recording chip")
    F._show(lua, ns, "loot", tab="raid")
    check(text(body(ns, "rec").label) == "Recording", label, "loot page recording")
    check(text(body(ns, "raidName")) == "Molten Core", label, "loot page instance name", text(body(ns, "raidName")))

    # Leave the instance: recording pauses, last list's items can still be shown, no location.
    ev(lua, "function(ns) ns.loot.addRow({ item = 1, name = 'Band of Accuria', wname = 'Testchar' }) end", ns)
    harness.leave_instance(lua, "Eastern Kingdoms", 0)
    harness.zone_change(lua)
    left = ev(lua, """function(ns)
      local s = ns.loot.current()
      return { s and s.id, ns.loot.isRecording(s) and 1 or 0, s and s.recording and 1 or 0, #(s.rows or {}), ns.loot.instanceLabel(s) }
    end""", ns)
    left = list(left.values())
    check(left[0] == sid and left[1] == 0 and left[2] == 0 and left[3] == 1, label, "leave instance: same list, idle", left)
    F._show(lua, ns, "home")
    txt = text(body(ns, "tile2Text"))
    check(txt.startswith("Not recording\nStarts in a raid") and "1 item in the last list" in txt and "\n1 item in the last list" in txt, label, "home idle with last items", txt)
    check("Molten Core" not in txt and "Eastern Kingdoms" not in txt and "Kalimdor" not in txt, label, "home idle: no location", txt)
    check(body(ns, "tile2Chip") is None or not shown(body(ns, "tile2Chip")) or text(body(ns, "tile2Chip").label) != "Recording",
          label, "home idle: no red chip")
    F._show(lua, ns, "loot", tab="raid")
    check(text(body(ns, "rec").label) == "Not recording", label, "loot page idle chip", text(body(ns, "rec").label))
    check(body(ns, "raidName") is None or not shown(body(ns, "raidName")), label, "loot page idle: no location")
    page = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Kalimdor" not in page and "Eastern Kingdoms" not in page, label, "loot page idle: no continent", page[:200])

    # Re-enter Molten Core the same night: the same session resumes.
    harness.enter_raid(lua, "Molten Core", 409)
    harness.zone_change(lua)
    back = ev(lua, """function(ns)
      local s = ns.loot.current()
      return { s and s.id, ns.loot.isRecording(s) and 1 or 0, s and s.instance, #(s.rows or {}) }
    end""", ns)
    back = list(back.values())
    check(back == [sid, 1, "Molten Core", 1], label, "re-enter same raid same night resumes", back)

    # A different raid the same night does not resume this list (and does not start a new one by itself).
    harness.enter_raid(lua, "Blackwing Lair", 469)
    harness.zone_change(lua)
    other = ev(lua, """function(ns)
      local s = ns.loot.current()
      return { s and s.id, ns.loot.isRecording(s) and 1 or 0, s and s.instance }
    end""", ns)
    other = list(other.values())
    check(other[0] == sid and other[1] == 0, label, "a different raid does not resume tonight's other list", other)

    # On load: a leftover Kalimdor session with no items is cleared; a Molten Core list with items goes idle in the open world.
    lua2, ns2 = F._home(label)
    ev(lua2, """function(ns)
      local L = ns.db().loot
      L.sessions = { k1 = { id = "k1", instance = "Kalimdor", startedAt = GetServerTime(), recording = true, rows = {} } }
      L.current = "k1"
    end""", ns2)
    harness.leave_instance(lua2, "Eastern Kingdoms", 0)
    ev(lua2, "function(ns) ns.loot.syncPlace() end", ns2)
    gone = ev(lua2, "function(ns) local L = ns.db().loot return { L.current or false, L.sessions.k1 and 1 or 0 } end", ns2)
    check(list(gone.values()) == [False, 0], label, "stale Kalimdor empty session is cleared", list(gone.values()))
    ev(lua2, """function(ns)
      local L = ns.db().loot
      L.sessions = { s1 = { id = "s1", instance = "Molten Core", mapId = 409, startedAt = GetServerTime(), recording = true,
        rows = { { k = "a", item = 1, name = "x" } } } }
      L.current = "s1"
    end""", ns2)
    harness.leave_instance(lua2, "Eastern Kingdoms", 0)
    ev(lua2, "function(ns) ns.loot.syncPlace() end", ns2)
    kept = ev(lua2, """function(ns)
      local s = ns.loot.current()
      return { s and s.id, ns.loot.isRecording(s) and 1 or 0, s and s.recording and 1 or 0, #(s.rows or {}), ns.loot.instanceLabel(s) }
    end""", ns2)
    kept = list(kept.values())
    check(kept[0] == "s1" and kept[1] == 0 and kept[2] == 0 and kept[3] == 1 and kept[4] == "Molten Core",
          label, "MC list with items idles in the open world and keeps its instance for a resume", kept)
    F._show(lua2, ns2, "home")
    txt = text(body(ns2, "tile2Text"))
    check("Not recording\nStarts in a raid" in txt and "1 item" in txt, label, "home after load: idle with items, no location shown anyway", txt)
    check("Molten Core" not in txt and "Eastern Kingdoms" not in txt, label, "home after load: no location", txt)
    # typ missing but map id 409 still counts as a raid instance
    ev(lua2, "function() E2E_INSTANCE = { name = 'Molten Core', typ = nil, mapId = 409, max = 40 } end")
    check(ev(lua2, "function(ns) return ns.loot.inRaidInstance() end", ns2) is True, label, "known raid map id is enough")



def t_instance_icons(label):
    """Every instance on the site's raid list has a mapped icon; Hyjal Summit is not the question mark."""
    lua, ns = F.build(label, "a")
    names = [
        "Molten Core", "Onyxia's Lair", "Onyxia\N{RIGHT SINGLE QUOTATION MARK}s Lair", "Blackwing Lair", "Zul'Gurub",
        "Ruins of Ahn'Qiraj", "Temple of Ahn'Qiraj", "Naxxramas", "Upper Blackrock Spire",
        "Hyjal Summit", "Barrow Deeps", "The Barrow Deeps",
    ]
    question = ev(lua, "function(ns) return ns.ui.K.TEX.question end", ns)
    for name in names:
        got = ev(lua, "function(ns, n) return ns.ui.K.instanceIcon(n) end", ns, name)
        check(got and got != question, label, "icon for " + repr(name), got, question)
    check(ev(lua, "function(ns) return ns.ui.K.instanceIcon('The Barrow Deeps') == ns.ui.K.instanceIcon('Barrow Deeps') end", ns),
          label, "The Barrow Deeps shares Barrow Deeps icon")
    check(ev(lua, "function(ns) return ns.ui.K.instanceIcon('Unknown Raid') end", ns) == question, label, "unknown still the question mark")


def t_roleless_flag(label):
    """A seated member with no role is flagged as N without a role; a Warrior is not guessed as melee or tank."""
    lua, ns = F.build(label, "c1")
    ev(lua, """function(ns)
      ns.feed.roster = function() return { { name = "Rotton", class = "WARRIOR", party = 1, slot = 1 } } end
      local r = ns.ui.K.upcoming(1)[1].raid
      r.mode = "static"
      r.counts = { TANK = 0, HEALER = 0, DPS = 0, MELEE = 0, RANGED = 0, none = 1, total = 1 }
    end""", ns)
    ns.ui.redraw()
    check(cells(lua, ns, ev(lua, "function(ns) return ns.ui.K.upcoming(1)[1].raid end", ns)) == [("TANK", 0), ("HEALER", 0), ("MELEE", 0), ("RANGED", 0)],
          label, "role-less warrior is not guessed", cells(lua, ns, ev(lua, "function(ns) return ns.ui.K.upcoming(1)[1].raid end", ns)))
    check(text(body(ns, "card1None")) == "1 without a role", label, "card flags a seat with no role", text(body(ns, "card1None")))
    check(ev(lua, "function(ns) return ns.ui.K.rolelessCount(ns.ui.K.upcoming(1)[1].raid) end", ns) == 1, label, "rolelessCount is 1")
    # Mixed-content row (card1 has the roleless line, card2/card3 do not): action buttons align at the same bottom y.
    r1y, r2y, s2y, r3y = (rect(lua, body(ns, k))[1] for k in ("card1Roster", "card2Roster", "card2Sign", "card3Roster"))
    check(abs(r1y - r2y) < EPS and abs(r1y - s2y) < EPS and abs(r1y - r3y) < EPS,
          label, "mixed-height cards align action buttons at bottom", (r1y, r2y, s2y, r3y))
    # Also verify status chip + Edit + Roster on a card without the roleless line align with a sibling that has it.
    lua2, ns2 = F.build(label, "c1")
    ev(lua2, """function(ns)
      local r = ns.ui.K.upcoming(2)[2].raid
      r.counts = { TANK = 0, HEALER = 0, DPS = 0, MELEE = 0, RANGED = 0, none = 1, total = 1 }
    end""", ns2)
    ns2.ui.redraw()
    check(text(body(ns2, "card2None")) == "1 without a role", label, "card2 flags a seat with no role")
    e1, r1, s2, r2, st1 = (rect(lua2, o) for o in (
        body(ns2, "card1Edit"), body(ns2, "card1Roster"),
        body(ns2, "card2Sign"), body(ns2, "card2Roster"), body(ns2, "card1St").bg))
    check(abs(e1[1] - r2[1]) < EPS and abs(r1[1] - r2[1]) < EPS and abs(s2[1] - r2[1]) < EPS,
          label, "Edit/Roster/Sign up align across mixed-height cards", (e1[1], r1[1], s2[1], r2[1]))
    check(abs((st1[1] + st1[3] / 2) - (r2[1] + r2[3] / 2)) < EPS,
          label, "status chip centered on aligned action row", (st1[1], st1[3], r2[1], r2[3]))


def t_sync_fresh_chip_padding(label):
    """The Site data 'Fresh · updated N min ago' chip keeps 12 px of padding from the card edge."""
    lua, ns = F.build(label, "f1")
    tile, chip = body(ns, "tile3"), body(ns, "tile3C")
    check(tile is not None and chip is not None and shown(chip), label, "site data chip shown")
    tx, ty, tw, th = rect(lua, tile.bg)
    cx, cy, cw, ch = rect(lua, chip.bg)
    check(cx + cw <= tx + tw - 12 + EPS, label, "chip right edge 12 px inside the card", cx, cw, tx, tw)


def t_review_stat_padding(label):
    """Review & send stat boxes share 12 px inner padding, including the long fourth label."""
    lua, ns = F.build(label, "d3")
    F._show(lua, ns, "loot", tab="review")
    for i in (1, 2, 3, 4):
        box, lab = body(ns, "st%d" % i), body(ns, "st%dL" % i)
        check(box is not None and lab is not None, label, "stat %d present" % i)
        bx, by, bw_, bh_ = rect(lua, box.bg)
        lx, ly, lw, lh = rect(lua, lab)
        check(lx >= bx + 12 - EPS, label, "stat %d label left padding" % i, lx, bx)
        check(lx + lw <= bx + bw_ - 12 + EPS, label, "stat %d label right padding" % i, lx, lw, bx, bw_)
    check(text(body(ns, "st4L")) == "changed, with a reason", label, "fourth label copy", text(body(ns, "st4L")))


def t_home_next_raid_count_line(label):
    """The Home Next raid tile puts the signup count on its own line under the date and time."""
    lua, ns = F.build(label, "a")
    txt = text(body(ns, "tile1Text"))
    check("\n" in txt and txt.split("\n")[-1].endswith("signed up"), label, "signup count on its own line", txt)


# ---------------------------------------------------------------- Raids: no Past raids tab
def t_raids_no_past_tab(label):
    """The Raids & Signups list has Raids, My signups, and Addon versions (no Past raids); a stored "past" tab shows Raids."""
    lua, ns = F.build(label, "c1")
    tabs = [text(head(ns, "tab%d" % i)) for i in (1, 2, 3, 4) if shown(head(ns, "tab%d" % i))]
    check(tabs == ["Raids", "My signups", "Addon versions"], label, "list tabs", tabs)
    alltext = " ".join(texts(F.dump_json(lua)))
    check("Past raids" not in alltext, label, "no Past raids anywhere on the list")
    F._show(lua, ns, "raids", tab="past")
    check(ns.ui.pst.raids.tab == "raids", label, "a stored past tab falls back to raids", ns.ui.pst.raids.tab)
    check(body(ns, "past") is None or not shown(body(ns, "past")), label, "no past banner")
    check(shown(body(ns, "upSec")) and shown(body(ns, "allSec")), label, "the Raids tab's sections show")
    check("check who's going" in text(head(ns, "sub")), label, "raids subtitle after the fallback")
    F._show(lua, ns, "raids", tab="mine")
    check(text(body(ns, "allSec")) == "MY SIGNUPS", label, "My signups still works", text(body(ns, "allSec")))
    check(not errors(ns), label, "no errors", errors(ns))


# ---------------------------------------------------------------- Raids: Invite all
# A group the tests set up: E2E_GROUP nil (solo), "party" or "raid"; E2E_MEMBERS = names in it (the player first);
# E2E_LEADER, E2E_ASSIST. Invites and conversions are recorded.
GROUP_STUBS = r'''
IsInGroup = function() return E2E_GROUP ~= nil end
IsInRaid = function() return E2E_GROUP == "raid" end
UnitIsGroupLeader = function(u) return u == "player" and E2E_LEADER == true end
UnitIsGroupAssistant = function(u) return u == "player" and E2E_ASSIST == true end
GetNumGroupMembers = function() return E2E_GROUP and #E2E_MEMBERS or 0 end
GetRaidRosterInfo = function(i) local n = E2E_GROUP == "raid" and E2E_MEMBERS[i] if n then return n, 0, 1, 60, "Priest", "PRIEST" end end
UnitName = function(u)
  if u == "player" then return "Testchar", nil end
  local i = type(u) == "string" and tonumber(u:match("^party(%d+)$"))
  if i and E2E_GROUP == "party" then return E2E_MEMBERS[i + 1] end
  local j = type(u) == "string" and tonumber(u:match("^raid(%d+)$"))
  if j and E2E_GROUP == "raid" then return E2E_MEMBERS[j] end
end
E2E_MEMBERS = { "Testchar" }
E2E_INVITED, E2E_CONVERTED = {}, 0
C_PartyInfo = { InviteUnit = function(n) E2E_INVITED[#E2E_INVITED + 1] = n end,
  ConvertToRaid = function() E2E_CONVERTED = E2E_CONVERTED + 1 end }
'''


def invite_rt(label, officer=True, rosters=None):
    """The roster view of raid 1 with the group stubs; rosters: a replacement for F.rosters()."""
    old = F.rosters
    if rosters is not None:
        F.rosters = lambda: rosters
    try:
        lua, ns = F._raids_rt(label, officer=officer)
    finally:
        F.rosters = old
    lua.execute(GROUP_STUBS)
    ev(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    return lua, ns


def set_group(lua, kind=None, members=("Testchar",), leader=False, assist=False):
    g = lua.globals()
    g.E2E_GROUP = kind
    g.E2E_MEMBERS = lua.table_from(list(members))
    g.E2E_LEADER = leader
    g.E2E_ASSIST = assist


def invite_btn(ns):
    b = head(ns, "rInvite")
    return b if shown(b) else None


def t_invite_all_visibility(label):
    """Invite all: in a raid, raid leaders and assistants see it regardless of officer status; outside a raid, solo or party-leader officers see it."""
    cases = [  # (officer, group kind, leader, assist, visible, what)
        (True, None, False, False, True, "officer, not in a group"),
        (True, "party", True, False, True, "officer, party leader"),
        (True, "raid", True, False, True, "officer, raid leader"),
        (True, "raid", False, True, True, "officer, raid assistant"),
        (True, "party", False, False, False, "officer, party member"),
        (True, "party", False, True, False, "officer, assistant flag in a party (not a raid)"),
        (True, "raid", False, False, False, "officer, raid member"),
        (False, None, False, False, False, "non-officer, not in a group"),
        (False, "party", True, False, False, "non-officer, party leader"),
        (False, "party", False, True, False, "non-officer, assistant flag in a party (not a raid)"),
        (False, "raid", True, False, True, "non-officer, raid leader"),
        (False, "raid", False, True, True, "non-officer, raid assistant"),
        (False, "raid", False, False, False, "non-officer, raid member"),
    ]
    rts = {True: invite_rt(label, officer=True), False: invite_rt(label, officer=False)}
    for officer, kind, leader, assist, visible, what in cases:
        lua, ns = rts[officer]
        set_group(lua, kind, ("Testchar", "Testwin") if kind else ("Testchar",), leader, assist)
        ev(lua, "function(ns) ns.ui.redraw() end", ns)
        b = invite_btn(ns)
        check((b is not None) == visible, label, what, "Invite all shown" if b else "Invite all hidden")
        check(ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns) == visible, label, what, "canInviteAll")
    # non-officer raid assistant clicking Invite all actually invites from the guild rosters section
    lua_no, ns_no = rts[False]
    set_group(lua_no, "raid", ("Testchar", "Testwin"), leader=False, assist=True)
    lua_no.globals().E2E_INVITED = lua_no.table_from([])
    ev(lua_no, "function(ns) ns.ui.redraw() end", ns_no)
    b_no = invite_btn(ns_no)
    check(b_no is not None, label, "non-officer raid assistant button present before click")
    if b_no is not None:
        click(b_no)
        lua_no.globals().E2E_ADVANCE(10)
        check(len(invited(lua_no)) > 0, label, "non-officer raid assistant Invite all sends invites", invited(lua_no))
    lua, ns = rts[True]
    set_group(lua)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    b = invite_btn(ns)
    check(b is not None and text(b.label) == "Invite all" and b.variant == "pri", label, "primary Invite all button")
    back, edit = head(ns, "rBack"), head(ns, "rEdit")
    bx, by, bw_, bh_ = rect(lua, b)
    kx, ky, kw, kh = rect(lua, back)
    ex, ey, ew, eh = rect(lua, edit)
    check(bx + bw_ <= kx and kx + kw <= ex, label, "Invite all, Back to raids, Sign up from left to right", bx, kx, ex)
    check(abs(by - ky) < 1 and abs(bh_ - kh) < 1, label, "Invite all sits on the Back button's row", by, ky)
    # the raid list has no Invite all
    F._show(lua, ns, "raids", view=None, tab="raids")
    ev(lua, "function(ns) ns.ui.pst.raids.view = nil ns.ui.redraw() end", ns)
    check(invite_btn(ns) is None, label, "no Invite all on the raid list")
    for lua, ns in rts.values():
        check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_redraw(label):
    """The button follows the group: GROUP_ROSTER_UPDATE and PARTY_LEADER_CHANGED redraw the roster."""
    lua, ns = invite_rt(label)
    g = lua.globals()
    check(g.E2E_REGISTERED("GROUP_ROSTER_UPDATE") and g.E2E_REGISTERED("PARTY_LEADER_CHANGED"), label, "events registered")
    check(invite_btn(ns) is not None, label, "solo officer: shown")
    set_group(lua, "raid", ("Testwin", "Testchar"), leader=False)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns) is None, label, "joined a raid as a member: hidden after GROUP_ROSTER_UPDATE")
    g.E2E_LEADER = True
    g.E2E_FIRE("PARTY_LEADER_CHANGED")
    check(invite_btn(ns) is not None, label, "made leader: shown after PARTY_LEADER_CHANGED")
    g.E2E_LEADER = False
    g.E2E_FIRE("PARTY_LEADER_CHANGED")
    check(invite_btn(ns) is None, label, "leader passed on: hidden after PARTY_LEADER_CHANGED")
    g.E2E_ASSIST = True
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns) is not None, label, "made assistant: shown after GROUP_ROSTER_UPDATE")
    set_group(lua)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns) is not None, label, "left the group: shown")
    check(not errors(ns), label, "no errors", errors(ns))

    # Non-officer: hidden solo / party leader / raid member, shown after promotion to assist or leader in a raid.
    lua2, ns2 = invite_rt(label, officer=False)
    g2 = lua2.globals()
    check(invite_btn(ns2) is None, label, "non-officer solo: hidden")
    set_group(lua2, "raid", ("Testwin", "Testchar"), leader=False, assist=False)
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns2) is None, label, "non-officer raid member: hidden after GROUP_ROSTER_UPDATE")
    g2.E2E_ASSIST = True
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns2) is not None, label, "non-officer promoted to assist: shown after GROUP_ROSTER_UPDATE")
    g2.E2E_ASSIST = False
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns2) is None, label, "non-officer demoted from assist: hidden after GROUP_ROSTER_UPDATE")
    g2.E2E_LEADER = True
    g2.E2E_FIRE("PARTY_LEADER_CHANGED")
    check(invite_btn(ns2) is not None, label, "non-officer made raid leader: shown after PARTY_LEADER_CHANGED")
    g2.E2E_LEADER = False
    g2.E2E_FIRE("PARTY_LEADER_CHANGED")
    check(invite_btn(ns2) is None, label, "non-officer lost raid leader: hidden after PARTY_LEADER_CHANGED")
    set_group(lua2, "party", ("Testchar", "Testwin"), leader=True, assist=False)
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(invite_btn(ns2) is None, label, "non-officer party leader: hidden after GROUP_ROSTER_UPDATE")
    check(not errors(ns2), label, "non-officer redraw: no errors", errors(ns2))


def t_invite_all_secret_flags(label):
    """Secret return values from UnitIsGroupLeader/Assistant do not error and fall back to GetRaidRosterInfo rank."""
    lua, ns = invite_rt(label, officer=False)
    lua.execute(r'''
      E2E_SECRET_VAL = {}
      issecretvalue = function(v) return v == E2E_SECRET_VAL end
      canaccessvalue = function(v) return v ~= E2E_SECRET_VAL end
      E2E_RAID_RANK = 0
      E2E_RAID_NAME = "Testchar-Testrealm"
      UnitIsGroupLeader = function() return E2E_SECRET_VAL end
      UnitIsGroupAssistant = function() return E2E_SECRET_VAL end
      GetRaidRosterInfo = function(i)
        if E2E_GROUP ~= "raid" then return nil end
        if i == 1 then return E2E_SECRET_VAL, E2E_SECRET_VAL, 1, 60, "Mage", "MAGE" end
        if i == 2 then return E2E_RAID_NAME, E2E_RAID_RANK, 1, 60, "Priest", "PRIEST" end
      end
    ''')
    g = lua.globals()
    set_group(lua, "raid", ("Other", "Testchar"), leader=False, assist=False)
    # Secret leader/assist + raid member (rank 0): must not error and must NOT treat truthy secret sentinel as true
    g.E2E_RAID_RANK = 0
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    check(ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns) is False, label, "secret flags + rank 0: false")
    check(invite_btn(ns) is None, label, "secret flags + rank 0: hidden")
    # Secret leader/assist + raid assistant (rank 1): falls back to GetRaidRosterInfo rank
    g.E2E_RAID_RANK = 1
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    check(ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns) is True, label, "secret flags + rank 1: true")
    check(invite_btn(ns) is not None, label, "secret flags + rank 1: shown")
    # Secret leader/assist + raid leader (rank 2): falls back to GetRaidRosterInfo rank
    g.E2E_RAID_RANK = 2
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    check(ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns) is True, label, "secret flags + rank 2: true")
    check(invite_btn(ns) is not None, label, "secret flags + rank 2: shown")
    # Secret rank in GetRaidRosterInfo as well: no error, hidden
    lua.execute("E2E_RAID_RANK = E2E_SECRET_VAL")
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    check(ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns) is False, label, "secret flags + secret rank: false")
    check(invite_btn(ns) is None, label, "secret flags + secret rank: hidden")
    check(not errors(ns), label, "secret flags: no errors", errors(ns))
    # Officer in a raid with secret leader/assist and rank 0: must not treat a truthy secret value as true
    lua_o, ns_o = invite_rt(label, officer=True)
    lua_o.execute(r'''
      E2E_SECRET_VAL = {}
      issecretvalue = function(v) return v == E2E_SECRET_VAL end
      canaccessvalue = function(v) return v ~= E2E_SECRET_VAL end
      UnitIsGroupLeader = function() return E2E_SECRET_VAL end
      UnitIsGroupAssistant = function() return E2E_SECRET_VAL end
      GetRaidRosterInfo = function(i)
        if E2E_GROUP == "raid" and i == 1 then return "Testchar", 0, 1, 60, "Priest", "PRIEST" end
      end
    ''')
    set_group(lua_o, "raid", ("Testchar", "Testwin"), leader=False, assist=False)
    ev(lua_o, "function(ns) ns.ui.redraw() end", ns_o)
    check(ev(lua_o, "function(ns) return ns.ui.canInviteAll() end", ns_o) is False, label, "officer secret flags + rank 0: false")
    check(invite_btn(ns_o) is None, label, "officer secret flags + rank 0: hidden")
    check(not errors(ns_o), label, "officer secret flags: no errors", errors(ns_o))


def invited(lua):
    return list(lua.globals().E2E_INVITED.values())


def last_print(lua):
    p = lua.globals().printed
    return p[len(p)] if len(p) else ""


def static_rosters():
    """Raid 1 open: four signed (two placed, two in the pool), one placed without a signup, the player placed. Raid 3
    static: six placed (the player one of them) and two on the Bench. Raid 2 open: three, fits in a party."""
    m = F.member
    r1 = [m("Testwin", 1, 1), m("Testtide", 1, 2), m("Testchar", 1, 3), m("Testaxe", 2, 1, signed=False),
          m("Testfrost", None, None), m("Testblade", None, None)]
    r3 = [m("Testwall", 1, 1), m("Testgrove", 1, 2), m("Testchar", 1, 3), m("Testcurse", 2, 1), m("Testshot", 2, 2),
          m("Testdagger", 2, 3), m("Testlight", None, None, signed=False), m("Teststorm", None, None)]
    r2 = [m("Testwin", 1, 1), m("Testtide", 1, 2), m("Testaxe", None, None)]
    return {"rosters": [{"group": 1, "members": r1}, {"group": 2, "members": r2}, {"group": 3, "members": r3}]}


def t_invite_all_who(label):
    """Who Invite all invites (not the player, not anyone in the group, not the Bench) and its summary line."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    # a raid that fits in a party: solo, three to invite, no raid needed
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
    click(invite_btn(ns))
    check("Invite all: inviting 3, one at a time." in last_print(lua), label, "party start line", last_print(lua))
    g.E2E_ADVANCE(5)  # one invite per tick (t_invite_all_sequential): let the run finish
    check(invited(lua) == ["Testwin", "Testtide", "Testaxe"] and g.E2E_CONVERTED == 0, label, "fits in a party: invites, no raid", invited(lua))
    check("Invite all: invited 3." in last_print(lua), label, "party summary", last_print(lua))
    # open raid, a party leader with Testwin in the party: four more need a raid, so it converts, then invites the other
    # four (signed or placed) and skips Testwin
    g.E2E_INVITED = lua.table_from([])
    ev(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    set_group(lua, "party", ("Testchar", "Testwin"), leader=True)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    click(invite_btn(ns))
    check(invited(lua) == [] and g.E2E_CONVERTED == 1, label, "party of 2 + 4: converts first", invited(lua), g.E2E_CONVERTED)
    set_group(lua, "raid", ("Testchar", "Testwin"), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check("Invite all: the party is a raid now; inviting 4, skipped 1 already in group." in last_print(lua), label, "open: raid line", last_print(lua))
    g.E2E_ADVANCE(5)
    check(invited(lua) == ["Testtide", "Testaxe", "Testfrost", "Testblade"], label, "open: signed or placed, not in the group", invited(lua))
    check("Invite all: invited 4, skipped 1 already in group." in last_print(lua), label, "open summary", last_print(lua))
    # static raid in a raid: placed members only; the Bench and the player are skipped
    g.E2E_INVITED = lua.table_from([])
    set_group(lua, "raid", ("Testchar", "Testwall"), leader=True)
    n = len(lua.globals().printed)
    ev(lua, "function(ns) ns.ui.openRoster(3) end", ns)
    click(invite_btn(ns))
    check("Invite all: inviting 4, one at a time." in last_print(lua), label, "static start line", last_print(lua))
    g.E2E_ADVANCE(5)
    check(invited(lua) == ["Testgrove", "Testcurse", "Testshot", "Testdagger"], label, "static: rostered members only", invited(lua))
    msg = last_print(lua)
    check("Invite all: invited 4, skipped 1 already in group, skipped 2 bench." in msg, label, "static summary", msg)
    # the plan itself
    names, skip = ev(lua, "function(ns) local n, s = ns.ui.invitePlan(3) return n, s end", ns)
    check(list(names.values()) == ["Testgrove", "Testcurse", "Testshot", "Testdagger"] and skip.inGroup == 1 and skip.bench == 2,
          label, "invitePlan static", list(names.values()), skip.inGroup, skip.bench)
    names, skip = ev(lua, "function(ns) local n, s = ns.ui.invitePlan(1) return n, s end", ns)
    check(list(names.values()) == ["Testwin", "Testtide", "Testaxe", "Testfrost", "Testblade"] and skip.inGroup == 0 and skip.bench == 0,
          label, "invitePlan open: signed or placed, not the player", list(names.values()))
    # names with a realm in the group still count as in the group
    set_group(lua, "raid", ("Testchar", "Testwin-Testrealm", "Testtide"), leader=True)
    names, skip = ev(lua, "function(ns) local n, s = ns.ui.invitePlan(1) return n, s end", ns)
    check(list(names.values()) == ["Testaxe", "Testfrost", "Testblade"] and skip.inGroup == 2, label, "realm names match", list(names.values()))
    # everyone already in: invites nobody
    g.E2E_INVITED = lua.table_from([])
    set_group(lua, "raid", ("Testchar", "Testwin", "Testtide", "Testaxe", "Testfrost", "Testblade"), leader=True)
    ev(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    click(invite_btn(ns))
    check(invited(lua) == [] and "Invite all: invited 0, skipped 5 already in group." in last_print(lua), label, "nobody left to invite", last_print(lua))
    # the summary wording
    s = ev(lua, "function(ns) return ns.ui.inviteSummary(12, { inGroup = 3, bench = 2 }) end", ns)
    check(s == "Invite all: invited 12, skipped 3 already in group, skipped 2 bench.", label, "summary text", s)
    # the older InviteUnit global when C_PartyInfo has none
    lua.execute("C_PartyInfo = nil InviteUnit = function(n) E2E_INVITED[#E2E_INVITED + 1] = 'old:' .. n end")
    g.E2E_INVITED = lua.table_from([])
    set_group(lua, "raid", ("Testchar", "Testwin", "Testtide", "Testaxe", "Testfrost"), leader=True)
    click(invite_btn(ns))
    check(invited(lua) == ["old:Testblade"], label, "InviteUnit fallback", invited(lua))
    # in combat: no invites, a message
    g.E2E_INVITED = lua.table_from([])
    g.E2E_COMBAT = True
    set_group(lua)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    click(invite_btn(ns))
    check(invited(lua) == [] and "combat" in last_print(lua), label, "combat: nothing sent", last_print(lua))
    g.E2E_COMBAT = False
    # not an officer: the call does nothing even if made
    lua2, ns2 = invite_rt(label, officer=False, rosters=static_rosters())
    check(ev(lua2, "function(ns) return ns.ui.inviteAll(1) end", ns2) is False and invited(lua2) == [], label, "non-officer: no invites")
    check(not errors(ns) and not errors(ns2), label, "no errors", errors(ns), errors(ns2))


def t_invite_all_convert(label):
    """More than a party holds: a party becomes a raid first; a solo player invites 4, then converts when someone joins."""
    lua, ns = invite_rt(label)  # raid 1: 30 to invite (31 on the roster, the player one of them)
    g = lua.globals()
    # solo: 4 invites, then wait
    click(invite_btn(ns))
    g.E2E_ADVANCE(5)
    first = invited(lua)
    check(len(first) == 4, label, "solo: 4 invites first", first)
    msg = last_print(lua)
    check("Invite all: inviting 4 now" in msg and "26 more once someone joins" in msg, label, "solo start line", msg)
    check(g.E2E_CONVERTED == 0, label, "no conversion while solo")
    # someone accepts: a party of two led by the player converts
    set_group(lua, "party", ("Testchar", first[0]), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(g.E2E_CONVERTED == 1 and len(invited(lua)) == 4, label, "converts once someone joins, no new invites yet", g.E2E_CONVERTED)
    # the raid is there: the rest go out (the one already in is skipped)
    set_group(lua, "raid", ("Testchar", first[0]), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check("the party is a raid now; inviting 26." in last_print(lua), label, "raid line", last_print(lua))
    g.E2E_ADVANCE(30)
    allv = invited(lua)
    check(len(allv) == 30 and len(set(allv)) == 30 and "Testchar" not in allv, label, "everyone but the player invited once", len(allv))
    check("Invite all: invited 30." in last_print(lua), label, "raid summary", last_print(lua))
    check(ev(lua, "function(ns) return ns.ui.invitePending() end", ns) is None, label, "nothing pending after")
    # a party of 3 led by the player: converts at once, then invites on the raid
    lua, ns = invite_rt(label)
    g = lua.globals()
    set_group(lua, "party", ("Testchar", "Testwin", "Testwall"), leader=True)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    click(invite_btn(ns))
    check(g.E2E_CONVERTED == 1 and invited(lua) == [], label, "party: converts first", g.E2E_CONVERTED, invited(lua))
    check("making the party a raid" in last_print(lua), label, "party: says so", last_print(lua))
    set_group(lua, "raid", ("Testchar", "Testwin", "Testwall"), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    g.E2E_ADVANCE(30)
    check(len(invited(lua)) == 28 and "Testwin" not in invited(lua), label, "party: the rest once it's a raid", len(invited(lua)))
    check("skipped 2 already in group" in last_print(lua), label, "party: skipped in summary", last_print(lua))
    # no way to convert: invites what fits and says what to do
    lua, ns = invite_rt(label)
    g = lua.globals()
    lua.execute("C_PartyInfo.ConvertToRaid = nil ConvertToRaid = nil")
    set_group(lua, "party", ("Testchar", "Testwin"), leader=True)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    click(invite_btn(ns))
    g.E2E_ADVANCE(5)
    p = lua.globals().printed
    out = " ".join(p[i] for i in range(1, len(p) + 1))
    check(len(invited(lua)) == 3 and "Convert to Raid" in out, label, "no convert: 3 invites and how to convert", len(invited(lua)), out[-300:])
    # converting waits for the end of combat
    lua, ns = invite_rt(label)
    g = lua.globals()
    click(invite_btn(ns))
    g.E2E_COMBAT = True
    set_group(lua, "party", ("Testchar", invited(lua)[0]), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(g.E2E_CONVERTED == 0, label, "no conversion in combat")
    g.E2E_COMBAT = False
    g.E2E_FIRE("PLAYER_REGEN_ENABLED")
    check(g.E2E_CONVERTED == 1, label, "converts after the fight")
    # nobody accepts in time: the rest are dropped
    lua, ns = invite_rt(label)
    g = lua.globals()
    click(invite_btn(ns))
    g.E2E_ADVANCE(200)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(ev(lua, "function(ns) return ns.ui.invitePending() end", ns) is None and "nobody joined in time" in last_print(lua),
          label, "pending invites expire", last_print(lua))
    check(not errors(ns), label, "no errors", errors(ns))


# ---------------------------------------------------------------- Raids: Invite all, one invite at a time
# In-game report (Classic-era client): invites sent all at once in one frame didn't go out. Invite all now sends one
# invite per tick, UI.INVITE_GAP (0.3 s) apart, from C_Timer.After or, where the client has no C_Timer, a frame's
# OnUpdate. The older Invite all tests above step the clock after each click for the same reason.
TIMED_INVITES = r'''
E2E_INVITE_AT = {}
C_PartyInfo.InviteUnit = function(n) E2E_INVITED[#E2E_INVITED + 1] = n E2E_INVITE_AT[#E2E_INVITE_AT + 1] = GetTime() end
'''


def invite_times(lua):
    return list(lua.globals().E2E_INVITE_AT.values())


def prints_since(lua, n):
    p = lua.globals().printed
    return [p[i] for i in range(n + 1, len(p) + 1)]


def run_state(lua, ns, group=None):
    return ev(lua, "function(ns, g) return ns.ui.inviteState(g) end", ns, group)


def t_invite_all_sequential(label):
    """One invite per tick, 0.3 s apart: the click sends the first only; the summary comes after the last."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    lua.execute(TIMED_INVITES)
    g = lua.globals()
    check(abs(ev(lua, "function(ns) return ns.ui.INVITE_GAP end", ns) - 0.3) < 1e-9, label, "gap is 0.3 s")
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)  # three to invite, solo: fits in a party
    n0 = len(g.printed)
    timers0 = g.E2E_PENDING_TIMERS()
    click(invite_btn(ns))
    check(invited(lua) == ["Testwin"], label, "click frame: the first invite only", invited(lua))
    check(any("Invite all: inviting 3, one at a time." in p for p in prints_since(lua, n0)), label, "start line", prints_since(lua, n0))
    b = invite_btn(ns)
    check(b is not None and text(b.label) == "Stop · 1/3" and b.variant == "danger", label, "button shows progress and stops", text(b.label) if b else None)
    g.E2E_ADVANCE(0.29)
    check(invited(lua) == ["Testwin"], label, "nothing before 0.3 s", invited(lua))
    g.E2E_ADVANCE(0.02)
    check(invited(lua) == ["Testwin", "Testtide"], label, "second at 0.3 s", invited(lua))
    check(text(invite_btn(ns).label) == "Stop · 2/3", label, "label follows", text(invite_btn(ns).label))
    check("Invite all: invited" not in last_print(lua), label, "no summary while running", last_print(lua))
    g.E2E_ADVANCE(0.3)
    check(invited(lua) == ["Testwin", "Testtide", "Testaxe"], label, "third at 0.6 s", invited(lua))
    check("Invite all: invited 3." in last_print(lua), label, "summary after the last", last_print(lua))
    t = invite_times(lua)
    gaps = [round(t[i + 1] - t[i], 6) for i in range(len(t) - 1)]
    check(gaps == [0.3, 0.3], label, "0.3 s apart", gaps)
    check(run_state(lua, ns) is None and text(invite_btn(ns).label) == "Invite all" and invite_btn(ns).variant == "pri",
          label, "done: button back to Invite all", text(invite_btn(ns).label))
    check(g.E2E_PENDING_TIMERS() == timers0, label, "no invite timer left", g.E2E_PENDING_TIMERS(), timers0)
    g.E2E_ADVANCE(5)
    check(len(invited(lua)) == 3, label, "nothing more later", invited(lua))
    # a raid leader inviting 4 into the raid: one per tick too
    g.E2E_INVITED, g.E2E_INVITE_AT = lua.table_from([]), lua.table_from([])
    set_group(lua, "raid", ("Testchar", "Testwall"), leader=True)
    ev(lua, "function(ns) ns.ui.openRoster(3) end", ns)
    click(invite_btn(ns))
    check(invited(lua) == ["Testgrove"], label, "raid: first only", invited(lua))
    g.E2E_ADVANCE(2)
    check(invited(lua) == ["Testgrove", "Testcurse", "Testshot", "Testdagger"], label, "raid: all four", invited(lua))
    t = invite_times(lua)
    check(all(abs(t[i + 1] - t[i] - 0.3) < 1e-6 for i in range(len(t) - 1)), label, "raid: 0.3 s apart", t)
    check("Invite all: invited 4, skipped 1 already in group, skipped 2 bench." in last_print(lua), label, "raid summary", last_print(lua))
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_onupdate(label):
    """No C_Timer on the client: a frame's OnUpdate paces the invites the same way."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    lua.execute("E2E_SAVED_TIMER = C_Timer C_Timer = nil")
    tick = lua.eval("""function(ns, dt)
      local d = ns.ui.inviteDriver()
      local f = d and d:GetScript("OnUpdate")
      if not f then return false end
      f(d, dt)
      return true
    end""")
    try:
        ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
        click(invite_btn(ns))
        check(invited(lua) == ["Testwin"], label, "OnUpdate: first at the click", invited(lua))
        check(tick(ns, 0.1) and tick(ns, 0.1) and invited(lua) == ["Testwin"], label, "OnUpdate: nothing at 0.2 s", invited(lua))
        tick(ns, 0.15)
        check(invited(lua) == ["Testwin", "Testtide"], label, "OnUpdate: second after 0.3 s", invited(lua))
        tick(ns, 0.2)
        check(len(invited(lua)) == 2, label, "OnUpdate: not yet", invited(lua))
        tick(ns, 0.1)
        check(invited(lua) == ["Testwin", "Testtide", "Testaxe"], label, "OnUpdate: third", invited(lua))
        check("Invite all: invited 3." in last_print(lua), label, "OnUpdate: summary", last_print(lua))
        check(not tick(ns, 1), label, "OnUpdate: the frame stops ticking when done")
    finally:
        lua.execute("C_Timer = E2E_SAVED_TIMER")
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_solo_to_raid(label):
    """Solo, 30 to invite: 4 one at a time, wait for someone to join, convert, wait for the raid, then the rest."""
    lua, ns = invite_rt(label)
    lua.execute(TIMED_INVITES)
    g = lua.globals()
    click(invite_btn(ns))
    check(len(invited(lua)) == 1, label, "click: one invite", invited(lua))
    check("inviting 4 now, 26 more once someone joins" in last_print(lua), label, "solo start line", last_print(lua))
    g.E2E_ADVANCE(1.0)
    first = invited(lua)
    check(len(first) == 4, label, "4 invites by 0.9 s", first)
    g.E2E_ADVANCE(10)
    check(len(invited(lua)) == 4 and g.E2E_CONVERTED == 0, label, "solo: waits after 4, no conversion", len(invited(lua)))
    p = ev(lua, "function(ns) return ns.ui.invitePending() end", ns)
    check(p is not None and not p.converting, label, "pending: waiting for a join")
    check(text(invite_btn(ns).label) == "Stop · 4/30", label, "label while waiting", text(invite_btn(ns).label))
    # someone joins: the party becomes a raid; no invite in the event's frame
    set_group(lua, "party", ("Testchar", first[1]), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(g.E2E_CONVERTED == 1 and len(invited(lua)) == 4, label, "converts on the join, no invite", g.E2E_CONVERTED, len(invited(lua)))
    check(ev(lua, "function(ns) return ns.ui.invitePending().converting end", ns) is True, label, "pending: converting")
    g.E2E_ADVANCE(2)
    check(len(invited(lua)) == 4 and g.E2E_CONVERTED == 1, label, "no invites until the client reports the raid", len(invited(lua)))
    # the raid is there
    set_group(lua, "raid", ("Testchar", first[1]), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check("Invite all: the party is a raid now; inviting 26." in last_print(lua), label, "raid line", last_print(lua))
    check(len(invited(lua)) == 4, label, "raid event: no invite in its frame", len(invited(lua)))
    check(ev(lua, "function(ns) return ns.ui.invitePending() end", ns) is None, label, "nothing pending once inviting")
    g.E2E_ADVANCE(0.3)
    check(len(invited(lua)) == 5, label, "the rest start on the next tick", len(invited(lua)))
    g.E2E_ADVANCE(30)
    allv = invited(lua)
    check(len(allv) == 30 and len(set(allv)) == 30 and "Testchar" not in allv, label, "everyone once", len(allv), len(set(allv)))
    t = invite_times(lua)
    check(all(t[i + 1] - t[i] >= 0.3 - 1e-6 for i in range(len(t) - 1)), label, "never closer than 0.3 s", t)
    check("Invite all: invited 30." in last_print(lua), label, "final summary", last_print(lua))
    check(g.E2E_CONVERTED == 1 and run_state(lua, ns) is None, label, "one conversion, run over")
    # a GROUP_ROSTER_UPDATE storm while inviting doesn't send extra invites or stall the run
    lua, ns = invite_rt(label)
    lua.execute(TIMED_INVITES)
    g = lua.globals()
    set_group(lua, "raid", ("Testchar",), leader=True)
    click(invite_btn(ns))
    for _ in range(20):
        g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(len(invited(lua)) == 1, label, "events never send", len(invited(lua)))
    g.E2E_ADVANCE(0.3)
    check(len(invited(lua)) == 2, label, "the tick still comes", len(invited(lua)))
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_group_match(label):
    """In the group: names match without the realm and in any case, over player, party1..4 and raid1..40."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    inm = lua.eval("function(ns, n) return ns.ui.inMyGroup(n) end")
    set_group(lua, "raid", ("Testchar", "testwin-Other Realm", "TESTTIDE"), leader=True)
    check(inm(ns, "Testwin") and inm(ns, "TestWin-Testrealm") and inm(ns, "Testtide") and inm(ns, "testchar"), label, "raid: realm and case ignored")
    check(not inm(ns, "Testaxe") and not inm(ns, "Testwinner"), label, "raid: others not in")
    set_group(lua, "party", ("Testchar", "Testaxe-Testrealm"), leader=True)
    check(inm(ns, "testaxe") and not inm(ns, "Testwin"), label, "party units read")
    set_group(lua)
    check(not inm(ns, "Testchar"), label, "solo: nobody is in your group")
    # invitePlan uses the same matching
    set_group(lua, "raid", ("Testchar", "TESTWIN", "testtide-Other Realm"), leader=True)
    names, skip = ev(lua, "function(ns) local n, s = ns.ui.invitePlan(1) return n, s end", ns)
    check(list(names.values()) == ["Testaxe", "Testfrost", "Testblade"] and skip.inGroup == 2, label, "plan: case and realm", list(names.values()))
    # the name sent: bare for this realm, Name-Realm for another
    nm = lua.eval("function(ns, n) return ns.ui.inviteName(n) end")
    check(nm(ns, "Testwin-Testrealm") == "Testwin" and nm(ns, "Testwin") == "Testwin" and nm(ns, "Testwin-Other Realm") == "Testwin-Other Realm",
          label, "invite name", nm(ns, "Testwin-Testrealm"), nm(ns, "Testwin-Other Realm"))
    # a client without IsInGroup / IsInRaid / GetNumGroupMembers: the older party and raid counts
    lua.execute("""IsInGroup, IsInRaid, GetNumGroupMembers = nil, nil, nil
      GetNumPartyMembers = function() return E2E_GROUP == "party" and #E2E_MEMBERS - 1 or 0 end
      GetNumRaidMembers = function() return E2E_GROUP == "raid" and #E2E_MEMBERS or 0 end""")
    set_group(lua, "party", ("Testchar", "Testwin"), leader=True)
    check(inm(ns, "Testwin") and ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns), label, "old counts: party seen, leader can invite")
    set_group(lua, "party", ("Testchar", "Testwin"), leader=False)
    check(not ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns), label, "old counts: party member can't")
    set_group(lua)
    check(not inm(ns, "Testchar") and ev(lua, "function(ns) return ns.ui.canInviteAll() end", ns), label, "old counts: solo")
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_joined_midway(label):
    """Who joins while the queue runs is skipped at their turn (realm and case ignored) and counted as in the group."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    set_group(lua, "raid", ("Testchar", "Testwall"), leader=True)
    ev(lua, "function(ns) ns.ui.openRoster(3) end", ns)
    click(invite_btn(ns))
    check(invited(lua) == ["Testgrove"], label, "first sent", invited(lua))
    set_group(lua, "raid", ("Testchar", "Testwall", "testcurse", "TESTSHOT-Testrealm"), leader=True)
    g.E2E_ADVANCE(0.3)
    check(invited(lua) == ["Testgrove", "Testdagger"], label, "joined ones skipped, next sent on the same tick", invited(lua))
    g.E2E_ADVANCE(2)
    check(invited(lua) == ["Testgrove", "Testdagger"], label, "nothing more", invited(lua))
    check("Invite all: invited 2, skipped 3 already in group, skipped 2 bench." in last_print(lua), label, "summary counts them", last_print(lua))
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_cancel(label):
    """A click while the run goes stops it (no second queue); a click on another raid's roster replaces it."""
    lua, ns = invite_rt(label)
    g = lua.globals()
    set_group(lua, "raid", ("Testchar",), leader=True)
    click(invite_btn(ns))
    check(len(invited(lua)) == 1 and text(invite_btn(ns).label) == "Stop · 1/30", label, "running", text(invite_btn(ns).label))
    g.E2E_ADVANCE(0.3)
    click(invite_btn(ns))
    msg = last_print(lua)
    check("Invite all: stopped; invited 2." in msg and "28 not invited." in msg, label, "stop line", msg)
    check(run_state(lua, ns) is None and text(invite_btn(ns).label) == "Invite all", label, "stopped: button back")
    g.E2E_ADVANCE(10)
    check(len(invited(lua)) == 2, label, "nothing after the stop", len(invited(lua)))
    # start again, then open another raid's roster: its button is Invite all, and a click replaces the run
    click(invite_btn(ns))
    check(run_state(lua, ns, 1) is not None, label, "raid 1 running")
    ev(lua, "function(ns) ns.ui.openRoster(3) end", ns)
    check(text(invite_btn(ns).label) == "Invite all", label, "other raid: Invite all", text(invite_btn(ns).label))
    n0 = len(g.printed)
    click(invite_btn(ns))
    out = " ".join(prints_since(lua, n0))
    check("stopped the invites for Molten Core" in out, label, "replaced: says so", out)
    check(run_state(lua, ns, 1) is None and run_state(lua, ns, 3) is not None, label, "only the new run")
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_errors(label):
    """A missing invite call or one that errors prints a line instead of failing silently; combat pauses a run."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
    lua.execute("E2E_SAVED_PI = C_PartyInfo C_PartyInfo = nil InviteUnit = nil")
    r = ev(lua, "function(ns) return ns.ui.inviteAll(2) end", ns)
    check(r is False and invited(lua) == [] and "no invite call" in last_print(lua), label, "missing invite call: says so", last_print(lua))
    check(run_state(lua, ns) is None, label, "missing invite call: no run")
    # the call errors for one name: the others still go, the error is printed, the summary counts it
    lua.execute("""C_PartyInfo = { InviteUnit = function(n) if n == "Testtide" then error("boom") end E2E_INVITED[#E2E_INVITED + 1] = n end,
      ConvertToRaid = E2E_SAVED_PI.ConvertToRaid }""")
    n0 = len(g.printed)
    click(invite_btn(ns))
    g.E2E_ADVANCE(2)
    out = " ".join(prints_since(lua, n0))
    check(invited(lua) == ["Testwin", "Testaxe"] and "inviting Testtide failed" in out and "boom" in out, label, "error printed", out)
    check("Invite all: invited 2, 1 failed." in last_print(lua), label, "summary counts the failure", last_print(lua))
    # the call disappears mid-run
    g.E2E_INVITED = lua.table_from([])
    lua.execute("C_PartyInfo = E2E_SAVED_PI")
    click(invite_btn(ns))
    lua.execute("C_PartyInfo = nil InviteUnit = nil")
    g.E2E_ADVANCE(1)
    check(invited(lua) == ["Testwin"] and "no invite call" in last_print(lua) and run_state(lua, ns) is None, label, "mid-run: stops and says so", last_print(lua))
    lua.execute("C_PartyInfo = E2E_SAVED_PI")
    # combat starts mid-run: paused with a line, nothing sent in combat, carries on after the fight
    g.E2E_INVITED = lua.table_from([])
    set_group(lua, "raid", ("Testchar", "Testwall"), leader=True)
    ev(lua, "function(ns) ns.ui.openRoster(3) end", ns)
    click(invite_btn(ns))
    g.E2E_COMBAT = True
    g.E2E_ADVANCE(3)
    check(invited(lua) == ["Testgrove"] and "paused for combat" in last_print(lua), label, "combat: paused", last_print(lua))
    check(run_state(lua, ns).paused is True, label, "state says paused")
    g.E2E_COMBAT = False
    g.E2E_FIRE("PLAYER_REGEN_ENABLED")
    check(invited(lua) == ["Testgrove"] and "fight is over" in last_print(lua), label, "after the fight: says so, no burst", last_print(lua))
    g.E2E_ADVANCE(2)
    check(len(invited(lua)) == 4, label, "after the fight: the rest", invited(lua))
    # losing the lead mid-run stops it
    g.E2E_INVITED = lua.table_from([])
    set_group(lua, "raid", ("Testchar",), leader=True)
    ev(lua, "function(ns) ns.ui.openRoster(1) end", ns)
    click(invite_btn(ns))
    g.E2E_LEADER = False
    g.E2E_ADVANCE(1)
    check(len(invited(lua)) == 1 and "only the group leader or a raid assistant" in last_print(lua), label, "lost the lead: stops", last_print(lua))
    check(not errors(ns), label, "no errors", errors(ns))


# ---------------------------------------------------------------- Raids: Invite all, names on other realms
# In-game report (PR 39): nobody was invited. The site's roster has bare names, and the guild spans connected realms; an
# invite by a bare name finds only a character on the player's own realm. UI.inviteTarget gives the name the invite call
# needs: from the member's GUID (GetPlayerInfoByGUID), else the guild roster, else the bare name. Chat shows each invite
# and the client's "not found" replies. The stubs below exist only in these tests.
def guid_info_stub(entries):
    """GetPlayerInfoByGUID for {guid: (name, realm)}; other GUIDs give nothing (not in the client's cache)."""
    rows = ", ".join("[%r] = { %r, %r }" % (gd, n, r) for gd, (n, r) in entries.items())
    return "local info = { %s }\nGetPlayerInfoByGUID = function(g) local x = info[g] if x then return 'Warrior', 'WARRIOR', 'Human', 'Human', 2, x[1], x[2] end end" % rows


def guild_roster_stub(entries):
    """GetGuildRosterInfo for [(full name, guid or None)], the GUID as the 17th value; asks counted in E2E_GROSTER_ASKED."""
    rows = ", ".join("{ %r, %s }" % (n, ("%r" % gd) if gd else "nil") for n, gd in entries)
    return ("local m = { %s }\nGetNumGuildMembers = function() return #m, #m end\n"
            "GetGuildRosterInfo = function(i) local x = m[i] if x then return x[1], 'Member', 1, 60, 'Warrior', 'Zone', '', '', true, 0, "
            "'WARRIOR', 0, 0, false, false, 0, x[2] end end\n"
            "E2E_GROSTER_ASKED = 0\nC_GuildInfo = { GuildRoster = function() E2E_GROSTER_ASKED = E2E_GROSTER_ASKED + 1 end }") % rows


def t_invite_all_realm_names(label):
    """The invite name: Name-Realm (realm without spaces) for another realm, the bare name for your own; GUID, guild, bare."""
    P = F.PEOPLE
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    lua.execute(guid_info_stub({P["Testwin"][0]: ("Testwin", "Other Realm"), P["Testtide"][0]: ("Testtide", ""),
                                P["Testfrost"][0]: ("Testfrost", "Test Realm"), P["Testblade"][0]: ("Testblade", "Far-Away Realm")}))
    tgt = lua.eval("function(ns, n, gd) local t, src = ns.ui.inviteTarget(n, gd) return t, src end")
    check(tuple(tgt(ns, "Testwin", P["Testwin"][0])) == ("Testwin-OtherRealm", "guid"), label, "GUID, other realm: Name-Realm", tgt(ns, "Testwin", P["Testwin"][0]))
    check(tuple(tgt(ns, "Testtide", P["Testtide"][0])) == ("Testtide", "guid"), label, "GUID, realm empty: bare", tgt(ns, "Testtide", P["Testtide"][0]))
    check(tuple(tgt(ns, "Testfrost", P["Testfrost"][0])) == ("Testfrost", "guid"), label, "GUID, own realm spelled with a space: bare",
          tgt(ns, "Testfrost", P["Testfrost"][0]))
    check(tgt(ns, "Testblade", P["Testblade"][0])[0] == "Testblade-FarAwayRealm", label, "spaces and hyphens removed from the realm",
          tgt(ns, "Testblade", P["Testblade"][0]))
    # nothing known: the bare name, as before (own realm stripped)
    check(tuple(tgt(ns, "Testaxe", P["Testaxe"][0])) == ("Testaxe", "name"), label, "nothing known: bare", tgt(ns, "Testaxe", P["Testaxe"][0]))
    check(tgt(ns, "Testaxe-Testrealm", None)[0] == "Testaxe", label, "nothing known: own realm stripped")
    # the guild roster: by name (keeps the realm), by GUID, and the bare name for the player's own realm
    lua.execute(guild_roster_stub([("Testaxe-FarRealm", None), ("Testgrove-Testrealm", None), ("Testnew-OtherRealm", "Player-9999-00000001"),
                                   ("Testtwin-Testrealm", None), ("Testtwin-OtherRealm", None)]))
    g.E2E_FIRE("GUILD_ROSTER_UPDATE")
    check(tuple(tgt(ns, "Testaxe", P["Testaxe"][0])) == ("Testaxe-FarRealm", "guild"), label, "guild roster: Name-Realm", tgt(ns, "Testaxe", P["Testaxe"][0]))
    check(tuple(tgt(ns, "TESTAXE", None)) == ("Testaxe-FarRealm", "guild"), label, "guild roster: name in any case")
    check(tgt(ns, "Testgrove", None)[0] == "Testgrove", label, "guild roster, own realm: bare", tgt(ns, "Testgrove", None))
    check(tuple(tgt(ns, "Testold", "Player-9999-00000001")) == ("Testnew-OtherRealm", "guild"), label, "guild roster by GUID",
          tgt(ns, "Testold", "Player-9999-00000001"))
    check(tgt(ns, "Testtwin", None)[0] == "Testtwin", label, "same name on two realms: your own realm wins", tgt(ns, "Testtwin", None))
    check(tgt(ns, "Testwin", P["Testwin"][0])[0] == "Testwin-OtherRealm", label, "the GUID comes before the guild roster")
    check(tuple(tgt(ns, "Testnobody", None)) == ("Testnobody", "name"), label, "not in the guild roster: bare")
    # a whole run sends those names and echoes each one
    n0 = len(g.printed)
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)  # Testwin, Testtide, Testaxe
    click(invite_btn(ns))
    g.E2E_ADVANCE(2)
    check(invited(lua) == ["Testwin-OtherRealm", "Testtide", "Testaxe-FarRealm"], label, "run: names as resolved", invited(lua))
    out = prints_since(lua, n0)
    check(any("Invite all: inviting 3, one at a time. Inviting Testwin-OtherRealm (1/3)." in p for p in out), label, "echo: first, with the start line", out)
    check(any(p.endswith("Invite all: inviting Testtide (2/3)") for p in out), label, "echo: second", out)
    check(any(p.endswith("Invite all: inviting Testaxe-FarRealm (3/3)") for p in out), label, "echo: third", out)
    check("Invite all: invited 3." in last_print(lua), label, "summary last", last_print(lua))
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_guild_roster_ask(label):
    """A click asks the server for the guild roster when ours is empty or a few minutes old, not otherwise. Other parts of
    the addon ask too (on GUILD_ROSTER_UPDATE and on timers), so only the calls the click itself makes are counted."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()

    def click_asks(counter="E2E_GROSTER_ASKED"):
        g[counter] = 0
        click(invite_btn(ns))
        n = g[counter]
        g.E2E_ADVANCE(2)
        return n
    lua.execute(guild_roster_stub([]))
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
    n = click_asks()
    check(n == 1, label, "empty roster: asked once", n)
    lua.execute(guild_roster_stub([("Testwin-OtherRealm", None)]))
    g.E2E_FIRE("GUILD_ROSTER_UPDATE")
    g.E2E_INVITED = lua.table_from([])
    n = click_asks()
    check(n == 0 and invited(lua)[0] == "Testwin-OtherRealm", label, "fresh roster: not asked, used", n, invited(lua))
    g.E2E_ADVANCE(600)
    n = click_asks()
    check(n == 1, label, "old roster: asked again", n)
    # GuildRoster where C_GuildInfo has none
    lua.execute("C_GuildInfo = nil GuildRoster = function() E2E_OLD_ASKED = E2E_OLD_ASKED + 1 end")
    g.E2E_ADVANCE(600)
    n = click_asks("E2E_OLD_ASKED")
    check(n == 1, label, "GuildRoster fallback", n)
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_unreadable(label):
    """A name the client won't let addons read (canaccessvalue false) is never sent: skipped, said, counted."""
    P = F.PEOPLE
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    tgt = lua.eval("function(ns, n, gd) local t, src = ns.ui.inviteTarget(n, gd) return t, src end")
    try:
        ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
        click(invite_btn(ns))  # Testwin goes out
        lua.execute("canaccessvalue = function(v) return v ~= 'Testtide' and v ~= 'Testsecret' end")
        n0 = len(g.printed)
        g.E2E_ADVANCE(2)
        out = prints_since(lua, n0)
        check(invited(lua) == ["Testwin", "Testaxe"], label, "unreadable name not sent", invited(lua))
        check(any("Invite all: skipped a name the client won't let addons read (2/3)." in p for p in out), label, "chat line", out)
        check("Invite all: invited 2, skipped 1 (name not readable)." in last_print(lua), label, "summary counts it", last_print(lua))
        # a secret name from GetPlayerInfoByGUID isn't used; the next source is
        lua.execute(guid_info_stub({P["Testwin"][0]: ("Testsecret", "Other Realm")}))
        check(tuple(tgt(ns, "Testwin", P["Testwin"][0])) == ("Testwin", "name"), label, "secret GUID name: falls back", tgt(ns, "Testwin", P["Testwin"][0]))
        check(tgt(ns, "Testsecret", None)[0] is None, label, "secret name and nothing else: nil")
    finally:
        lua.execute("canaccessvalue = nil")
    check(not errors(ns), label, "no errors", errors(ns))


def t_invite_all_replies(label):
    """The client's replies (CHAT_MSG_SYSTEM) are counted during a run and 5 s after its last invite, never otherwise."""
    lua, ns = invite_rt(label, rosters=static_rosters())
    g = lua.globals()
    fire = lambda m: g.E2E_FIRE("CHAT_MSG_SYSTEM", m)
    hint = "Invite all: the client could not find that name; if the character is on another realm, make sure the guild roster has loaded (open the guild window once) and click again."
    # before any run: ignored
    n0 = len(g.printed)
    fire("No player named 'Testwin' is currently playing.")
    check(len(g.printed) == n0, label, "no run: reply ignored", prints_since(lua, n0))
    ev(lua, "function(ns) ns.ui.openRoster(2) end", ns)
    click(invite_btn(ns))
    n0 = len(g.printed)
    fire("No player named 'Testwin' is currently playing.")
    check(len(prints_since(lua, n0)) == 1 and last_print(lua).endswith(hint), label,
          "first call fine but not found: the hint", prints_since(lua, n0))
    fire("No player named 'Testsomeone' is currently playing.")  # a whisper to someone else, say
    fire("Testchar rolls 50 (1-100)")
    check(len(g.printed) == n0 + 1, label, "other system lines: nothing", prints_since(lua, n0))
    g.E2E_ADVANCE(0.3)
    fire("Testtide is already in a group.")
    fire("No player named 'Testtide' is currently playing.")
    g.E2E_ADVANCE(0.3)
    msg = last_print(lua)
    check("Invite all: invited 3, 2 not found (wrong realm or offline), 1 already in another group." in msg, label, "summary counts replies", msg)
    check(sum(1 for p in prints_since(lua, n0) if p.endswith(hint)) == 1, label, "hint once")
    # after the summary, within 5 s: a line of its own
    fire("No player named 'Testaxe' is currently playing.")
    check("Invite all: Testaxe not found (wrong realm or offline); 3 not found in this run." in last_print(lua), label, "late reply", last_print(lua))
    # 5 s after the last invite: ignored
    g.E2E_ADVANCE(6)
    n1 = len(g.printed)
    fire("No player named 'Testaxe' is currently playing.")
    check(len(g.printed) == n1, label, "after the window: ignored", prints_since(lua, n1))
    # the client's own string (ERR_CHAT_PLAYER_NOT_FOUND_S) when it has one, %1$s too; a secret line is skipped
    lua.execute("ERR_CHAT_PLAYER_NOT_FOUND_S = 'Kein Spieler namens \"%s\" spielt gerade.' ERR_ALREADY_IN_GROUP_S = '%1$s ist schon in einer Gruppe.'")
    try:
        click(invite_btn(ns))
        fire('Kein Spieler namens "Testwin" spielt gerade.')
        lua.execute("canaccessvalue = function(v) return v ~= 'Testtide ist schon in einer Gruppe.' end")
        fire("Testtide ist schon in einer Gruppe.")
        lua.execute("canaccessvalue = nil")
        fire("Testwin ist schon in einer Gruppe.")
        g.E2E_ADVANCE(2)
        check("Invite all: invited 3, 1 not found (wrong realm or offline), 1 already in another group." in last_print(lua), label,
              "global strings; secret line skipped", last_print(lua))
    finally:
        lua.execute("ERR_CHAT_PLAYER_NOT_FOUND_S = nil ERR_ALREADY_IN_GROUP_S = nil canaccessvalue = nil")
    p = ev(lua, "function(ns) return ns.ui.inviteReplyPattern(\"No player named '%s' is currently playing.\") end", ns)
    check(p == "^No player named '(.+)' is currently playing%.$", label, "pattern escaped", p)
    # the first invite call failed: no hint (the error line says what happened)
    lua.execute("E2E_PI = C_PartyInfo C_PartyInfo = { InviteUnit = function(n) if n == 'Testwin' then error('boom') end end }")
    n2 = len(g.printed)
    click(invite_btn(ns))
    fire("No player named 'Testwin' is currently playing.")
    g.E2E_ADVANCE(2)
    lua.execute("C_PartyInfo = E2E_PI")
    check(not any(p.endswith(hint) for p in prints_since(lua, n2)), label, "first call failed: no hint", prints_since(lua, n2))
    check(not errors(ns), label, "no errors", errors(ns))


def tex_rgba(lua, t):
    return tuple(round(v, 3) for v in lua.eval("function(t) local c = t._color or {} return c[1], c[2], c[3], c[4] end")(t))


def t_roster_in_group_color(label):
    """Roster rows of characters already in your party or raid get a green tint and bar, live on GROUP_ROSTER_UPDATE."""
    lua, ns = invite_rt(label)  # raid 1: group 1 is Testwin, Testwall, Testtide, Testchar (you), Testaxe
    g = lua.globals()
    ok = tuple(round(v, 3) for v in ev(lua, "function(ns) return ns.ui.K.col('ok') end", ns))[:3]
    check(not shown(body(ns, "g1m1GrpBar")) and not shown(body(ns, "cntGrp")), label, "solo: no marks, no legend")
    name_color = ev(lua, "function(fs) return fs:GetTextColor() end", body(ns, "g1m1N"))
    set_group(lua, "raid", ("Testchar", "testwin-Other Realm", "TESTTIDE"), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    for key in ("g1m1", "g1m3"):
        bar, tint = body(ns, key + "GrpBar"), body(ns, key + "Grp")
        check(shown(bar) and shown(tint), label, key, "in group: bar and tint")
        check(tex_rgba(lua, bar)[:3] == ok and tex_rgba(lua, tint)[:3] == ok and tex_rgba(lua, tint)[3] < 0.2, label, key, "green (ok token)", tex_rgba(lua, tint))
        bx, by, bw_, bh = rect(lua, bar)
        rx, ry, rw, rh = rect(lua, body(ns, key + "N"))
        check(bx < rx and abs(by + bh / 2 - (ry + rh / 2)) < 3, label, key, "bar at the row's left edge")
    check(ev(lua, "function(fs) return fs:GetTextColor() end", body(ns, "g1m1N")) == name_color, label, "class colour kept")
    check(not shown(body(ns, "g1m2GrpBar")) and not shown(body(ns, "g1m5GrpBar")), label, "others unmarked")
    # you: the red frame, no You chip, no green tint or bar (your own row has no background marks)
    check(shown(body(ns, "g1m4SelfT")) and (body(ns, "g1m4You") is None or not shown(body(ns, "g1m4You").bg))
          and not shown(body(ns, "g1m4Me")) and not shown(body(ns, "g1m4Grp")) and not shown(body(ns, "g1m4GrpBar")),
          label, "you: red frame, no You chip, no green marks")
    check(shown(body(ns, "cntGrp")) and text(body(ns, "cntGrp")) == "3 in your group (green)", label, "legend", text(body(ns, "cntGrp")))
    lx = rect(lua, body(ns, "cntGrp"))
    fx = rect(lua, body(ns, "cntFrom")) if shown(body(ns, "cntFrom")) else None
    check(fx is None or lx[0] + lx[2] <= fx[0], label, "legend left of the site line", lx, fx)
    # someone joins: the row lights up on GROUP_ROSTER_UPDATE
    set_group(lua, "raid", ("Testchar", "Testwin", "Testtide", "Testaxe"), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(shown(body(ns, "g1m5GrpBar")) and text(body(ns, "cntGrp")) == "4 in your group (green)", label, "joined: lit up live")
    # the Signups tab marks them too (your own row has the red frame instead)
    ev(lua, "function(ns) ns.ui.pst.raids.tab = 'signups' ns.ui.redraw() end", ns)
    marked = [i for i in range(1, 20) if shown(body(ns, "s%dGrpBar" % i))]
    names = [text(body(ns, "s%dN" % i)) for i in marked]
    check(sorted(names) == ["Testaxe", "Testtide", "Testwin"], label, "signups tab marks", names)
    framed = [text(body(ns, "s%dN" % i)) for i in range(1, 20) if shown(body(ns, "s%dSelfT" % i))]
    check(framed == ["Testchar"], label, "signups tab: red frame on your row", framed)
    # leaving the group clears every mark
    ev(lua, "function(ns) ns.ui.pst.raids.tab = 'roster' ns.ui.redraw() end", ns)
    set_group(lua)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(not any(shown(body(ns, "g1m%dGrpBar" % i)) for i in range(1, 6)) and not shown(body(ns, "cntGrp")), label, "left: marks gone")
    check(not text_problems(lua, ns), label, "text fits", text_problems(lua, ns))
    check(not errors(ns), label, "no errors", errors(ns))


def self_frame_problems(lua, ns, key, box):
    """What is wrong with the red frame around the row `key` (your own row), drawn inside the rectangle `box`."""
    out = []
    red = tuple(round(v, 3) for v in ev(lua, "function(ns) return ns.ui.K.col('redHi') end", ns))[:3]
    parts = {s: body(ns, key + "Self" + s) for s in "TBLR"}
    if not all(shown(t) for t in parts.values()):
        return ["frame sides missing: " + ",".join(s for s, t in parts.items() if not shown(t))]
    for s, t in parts.items():
        if tex_rgba(lua, t)[:3] != red or tex_rgba(lua, t)[3] != 1:
            out.append("side %s not opaque redHi %r" % (s, tex_rgba(lua, t)))
    rt, rb, rl, rr = (rect(lua, parts[s]) for s in "TBLR")
    x0, y0 = rl[0], rt[1]
    x1, y1 = rr[0] + rr[2], rb[1] + rb[3]
    if not (rt[3] == rb[3] == rl[2] == rr[2] and 1 <= rt[3] <= 2):
        out.append("sides not 1-2 px %r" % ((rt[3], rb[3], rl[2], rr[2]),))
    if abs(rt[0] - x0) > EPS or abs(rt[0] + rt[2] - x1) > EPS or abs(rb[0] - x0) > EPS or abs(rb[0] + rb[2] - x1) > EPS:
        out.append("top/bottom don't span the row")
    if abs(rl[1] - y0) > EPS or abs(rl[1] + rl[3] - y1) > EPS or abs(rr[1] - y0) > EPS or abs(rr[1] + rr[3] - y1) > EPS:
        out.append("left/right don't span the row")
    if x0 < box[0] - EPS or y0 < box[1] - EPS or x1 > box[0] + box[2] + EPS or y1 > box[1] + box[3] + EPS:
        out.append("frame outside %r: %r" % (box, (x0, y0, x1 - x0, y1 - y0)))
    if x1 - x0 < 40 or y1 - y0 < 16:
        out.append("frame too small %r" % ((x1 - x0, y1 - y0),))
    # no background fill: no tint of any colour on the row (the old gold one, the green one or any other)
    if shown(body(ns, key + "Me")) or shown(body(ns, key + "Grp")) or shown(body(ns, key + "GrpBar")):
        out.append("background marks on the row")
    for k, w in ns.ui.canvas.body.w.items():
        if not (isinstance(k, str) and k.startswith(key) and not k[len(key):][:1].isdigit()) or k.startswith(key + "Self"):
            continue
        if lua.eval("function(t) return type(t) == 'table' and t._color ~= nil and t.IsVisible ~= nil and t:IsVisible() and t.GetDrawLayer ~= nil end")(w):
            wx, wy, ww, wh = rect(lua, w)
            if ww >= (x1 - x0) / 2 and wh >= (y1 - y0) / 2:
                out.append("fill %s %r" % (k, tex_rgba(lua, w)))
    return out


def t_roster_self_frame(label):
    """Your own roster row: a crisp red frame on all four sides, no background fill, the name in its class colour, no
    You chip (and no Signed up chip in the SIGNUPS pool); other rows in your group keep the green tint and bar. Groups
    board, pool and Signups tab."""
    lua, ns = invite_rt(label)  # raid 1: group 1 is Testwin, Testwall, Testtide, Testchar (you, PRIEST), Testaxe
    g = lua.globals()
    priest = tuple(round(v, 3) for v in ev(lua, "function(ns) return ns.ui.K.col(ns.ui.K.classHex('PRIEST')) end", ns))[:3]
    ok = tuple(round(v, 3) for v in ev(lua, "function(ns) return ns.ui.K.col('ok') end", ns))[:3]

    def name_rgb(key):
        n = body(ns, key + "N")
        return tuple(round(v, 3) for v in n.GetTextColor(n))[:3]

    def no_chip(key):
        ch = body(ns, key)
        return ch is None or not shown(ch.bg)

    for grouped in (False, True):
        what = "in a raid" if grouped else "solo"
        if grouped:
            set_group(lua, "raid", ("Testchar", "Testwin", "Testtide"), leader=True)
            g.E2E_FIRE("GROUP_ROSTER_UPDATE")
        check(text(body(ns, "g1m4N")) == "Testchar", label, what, "my row", text(body(ns, "g1m4N")))
        p = self_frame_problems(lua, ns, "g1m4", rect(lua, body(ns, "g1").bg))
        check(not p, label, what, "board: red frame, no fill", p)
        check(name_rgb("g1m4") == priest, label, what, "board: my name in its class colour", name_rgb("g1m4"), priest)
        check(no_chip("g1m4You"), label, what, "board: no You chip")
        check(body(ns, "g1m4R") is not None and shown(body(ns, "g1m4R").img), label, what, "board: role icon shown")
        nr, rr = rect(lua, body(ns, "g1m4N")), rect(lua, body(ns, "g1m4R").img)
        check(nr[0] + nr[2] <= rr[0] + EPS, label, what, "board: name left of the role icon")
        fr = rect(lua, body(ns, "g1m4SelfR"))
        check(rr[0] + rr[2] <= fr[0] + EPS, label, what, "board: role icon inside the frame")
        for i in (1, 2, 3, 5):
            check(not shown(body(ns, "g1m%dSelfT" % i)), label, what, "board: no frame on g1m%d" % i)
    for key in ("g1m1", "g1m3"):  # Testwin and Testtide: in your group
        bar, tint = body(ns, key + "GrpBar"), body(ns, key + "Grp")
        check(shown(bar) and shown(tint) and tex_rgba(lua, bar)[:3] == ok and tex_rgba(lua, tint)[:3] == ok, label, key, "board: green tint and bar kept")
    check(text(body(ns, "cntGrp")) == "3 in your group (green)", label, "legend unchanged", text(body(ns, "cntGrp")))
    # the Signups tab
    ev(lua, "function(ns) ns.ui.pst.raids.tab = 'signups' ns.ui.redraw() end", ns)
    rows = {text(body(ns, "s%dN" % i)): i for i in range(1, 40) if shown(body(ns, "s%dN" % i))}
    i = rows.get("Testchar")
    check(i is not None, label, "signups: my row", sorted(rows))
    if i is not None:
        key = "s%d" % i
        p = self_frame_problems(lua, ns, key, (rect(lua, body(ns, "sTop"))[0], rect(lua, body(ns, key + "N"))[1] - 14, rect(lua, body(ns, "sTop"))[2], 28 + 14))
        check(not p, label, "signups: red frame, no fill", p)
        lr, br = rect(lua, body(ns, key + "L")), rect(lua, body(ns, key + "SelfB"))
        check(br[1] + br[3] <= lr[1] + EPS, label, "signups: frame above the row line", br, lr)
        check(name_rgb(key) == priest, label, "signups: my name in its class colour", name_rgb(key))
        check(no_chip(key + "You"), label, "signups: no You chip")
    for n in ("Testwin", "Testtide"):
        j = rows.get(n)
        check(j is not None and shown(body(ns, "s%dGrp" % j)) and shown(body(ns, "s%dGrpBar" % j))
              and not shown(body(ns, "s%dSelfT" % j)), label, n, "signups: green tint and bar kept, no frame")
    check(not text_problems(lua, ns), label, "signups: text fits", text_problems(lua, ns))
    check(not errors(ns), label, "no errors", errors(ns))
    # the pool (SIGNUPS): my row gets the same red frame inside the pool box, with no You or Signed up chips,
    # so the character name gets the reclaimed horizontal space up to the role icon without truncating.
    ros = F.rosters()
    for m in ros["rosters"][0]["members"]:
        if m["name"] == "Testchar":
            m["party"], m["slot"] = None, None
    lua, ns = invite_rt(label, rosters=ros)
    pi = [i for i in range(1, 20) if shown(body(ns, "p%dN" % i)) and text(body(ns, "p%dN" % i)) == "Testchar"]
    check(pi, label, "pool: my row")
    if pi:
        key = "p%d" % pi[0]
        p = self_frame_problems(lua, ns, key, rect(lua, body(ns, "pool").bg))
        check(not p, label, "pool: red frame, no fill", p)
        check(name_rgb(key) == priest, label, "pool: my name in its class colour", name_rgb(key))
        check(no_chip(key + "You"), label, "pool: no You chip")
        check(no_chip(key + "C"), label, "pool: no Signed up chip")
        check(body(ns, key + "R") is not None and shown(body(ns, key + "R").img), label, "pool: role icon shown")
        nr, rr = rect(lua, body(ns, key + "N")), rect(lua, body(ns, key + "R").img)
        fr = rect(lua, body(ns, key + "SelfR"))
        check(nr[0] + nr[2] <= rr[0] + EPS, label, "pool: name left of the role icon", nr, rr)
        check(rr[0] + rr[2] <= fr[0] + EPS, label, "pool: role icon inside the frame", rr, fr)
        check(nr[2] >= 100, label, "pool: name gets reclaimed width", nr[2])
    check(not text_problems(lua, ns), label, "pool: text fits without truncation", text_problems(lua, ns))
    check(not errors(ns), label, "no errors", errors(ns))


# ---------------------------------------------------------------- Settings > Characters
def t_settings_characters(label):
    """Characters is a Settings tab: no nav item, the list and Link this character inside it, the badge on Settings."""
    lua, ns = F.build(label, "a")
    labels = [text(side(ns, "nav%dLabel" % i)) for i in range(1, 6)]
    check(labels == ["Home", "Raids & Signups", "Loot", "Sync", "Settings"], label, "nav without Characters", labels)
    check(side(ns, "nav6Label") is None or not shown(side(ns, "nav6Label")), label, "five nav items")
    lua, ns = F.build(label, "settings")
    tabs = [text(head(ns, "tab%d" % i)) for i in (1, 2, 3)]
    check(tabs == ["General", "Loot", "Characters"], label, "settings tabs", tabs)
    click(head(ns, "tab3Hit"))
    check(ns.ui.current == "set" and ns.ui.pst.set.tab == "chars", label, "Characters tab")
    check(shown(body(ns, "r1Name")) and shown(body(ns, "hd1")), label, "character list inside Settings")
    check(head(ns, "title") and text(head(ns, "title")) == "Settings", label, "title stays Settings")
    seg1, seg2 = head(ns, "charTabs1"), head(ns, "charTabs2")
    check(shown(seg1) and shown(seg2) and text(seg2.label) == "Link this character", label, "Characters / Link this character switch")
    click(seg2)
    check(ns.ui.pst.chars.tab == "link" and ns.ui.pst.chars.view in ("done", "copy", "paste"), label, "Link view inside Settings > Characters", ns.ui.pst.chars.view)
    check(shown(body(ns, "whoName")), label, "the link view draws")
    click(seg1)
    check(ns.ui.pst.chars.tab == "list" and shown(body(ns, "r1Name")), label, "back to the list")
    # other tabs still work
    click(head(ns, "tab1Hit"))
    check(shown(body(ns, "locToggle")), label, "General still works")
    # the old page id lands on Settings > Characters
    for call, want in (("ns.ui.show('chars', { tab = 'link' })", "link"), ("ns.ui.show('chars', { tab = 'list' })", "list"),
                       ("ns.ui.showCharacters('link')", "link"), ("ns.commands.show('chars')", "link")):
        ev(lua, "function(ns) ns.ui.show('home') %s end" % call, ns)
        check(ns.ui.current == "set" and ns.ui.pst.set.tab == "chars" and ns.ui.pst.chars.tab == want, label, call,
              ns.ui.current, ns.ui.pst.set.tab, ns.ui.pst.chars.tab)
    check(ev(lua, "function(ns) return ns.ui.pages.chars end", ns) is None, label, "no Characters page of its own")
    # Home's links and the Raids banner open it
    lua, ns = F.build(label, "a2")
    click(body(ns, "linkBtn"))
    check(ns.ui.current == "set" and ns.ui.pst.set.tab == "chars" and ns.ui.pst.chars.tab == "link", label, "Home Link this character")
    lua, ns = F.build(label, "a")
    ev(lua, "function(ns) ns.db().chars[UnitGUID('player')] = nil ns.ui.show('home') end", ns)
    click(body(ns, "ov1Btn"))
    check(ns.ui.current == "set" and ns.ui.pst.set.tab == "chars", label, "Home overview Characters opens Settings > Characters")
    lua, ns = F._raids_rt(label)
    ev(lua, "function(ns) ns.db().chars[UnitGUID('player')] = nil ns.ui.show('raids', { tab = 'raids' }) end", ns)
    act = body(ns, "linkBanAct")
    check(shown(act), label, "raids link banner has its action")
    if act is not None:
        click(act)
        check(ns.ui.current == "set" and ns.ui.pst.chars.tab == "link", label, "Raids banner opens Settings > Characters > Link")
    # the badge moved to Settings
    lua, ns = F.build(label, "a")
    ev(lua, "function(ns) ns.db().chars = {} ns.ui.redraw() end", ns)
    tags = {text(side(ns, "nav%dLabel" % i)): side(ns, "nav%dTag" % i) for i in range(1, 6)}
    st_tag = tags.get("Settings")
    check(shown(st_tag), label, "badge on Settings")
    want = ev(lua, "function(ns) local t, n = ns.ui.charsPage.badge() return n end", ns)
    check(st_tag is not None and want is not None and text(st_tag.label) == str(int(want)), label, "badge count", want)
    check(not shown(tags.get("Home")), label, "no badge on Home")
    check(not errors(ns), label, "no errors", errors(ns))


def t_own_dialogs(label):
    """Addon-owned dialogs replace all StaticPopups (repair warning, Sync now, loot delete confirm): look, layout, Esc order."""
    # 1. No StaticPopup use anywhere in addon/ (excluding vendored Libs/).
    addon_dir = os.path.join(HERE, "..", "addon")
    found_sp = []
    for root, dirs, files in os.walk(addon_dir):
        dirs[:] = [d for d in dirs if d != "Libs"]
        for fn in files:
            if fn.endswith(".lua"):
                p = os.path.join(root, fn)
                if "StaticPopup" in open(p, encoding="utf-8").read():
                    found_sp.append(os.path.relpath(p, addon_dir))
    check(found_sp == [], label, "addon/ must contain no StaticPopup references", found_sp)

    # 2. Repair warning: appears while addon window was never built; exact Variation A layout; Esc closes without opening window.
    lua, ns = harness.new(label)
    harness.login(lua)
    g = lua.globals()
    check(ns.ui.win is None, label, "window not yet built")
    ok = ev(lua, "function(ns) return ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns)
    check(ok is True and ns.ui.confirmShown(ns.repairWarn.POPUP), label, "repair dialog shown")
    f = ns.ui.confirm
    w = f.c.w
    fx, fy, fw, fh = rect(lua, f)
    check(abs(fw - 360) < 1, label, "360 px wide", fw)
    check(abs(fx - (1920 - 360) / 2) < 1 and abs(fy - 135) < 1, label, "anchored TOP UIParent y=-135 centred", (fx, fy))
    check(f.GetFrameStrata(f) in ("DIALOG", "FULLSCREEN_DIALOG"), label, "strata above window", f.GetFrameStrata(f))
    check(not f._keyboard and f.GetScript(f, "OnKeyDown") is None, label, "no keyboard capture")
    # Background C.bg, 1 px outer #7a6132, 1 px inner #3b2f1a
    bg_c = tuple(round(x, 3) for x in w["bg"].bg._color.values())[:3]
    out_c = tuple(round(x, 3) for x in w["bg"].t._color.values())[:3]
    in_c = tuple(round(x, 3) for x in w["inner"].t._color.values())[:3]
    want_outer = tuple(round(int("7a6132"[i:i + 2], 16) / 255, 3) for i in (0, 2, 4))
    want_inner = tuple(round(int("3b2f1a"[i:i + 2], 16) / 255, 3) for i in (0, 2, 4))
    check(bg_c == kcol(lua, ns, "bg") and out_c == want_outer and in_c == want_inner, label, "dialog colours", (bg_c, out_c, in_c))
    # Body: centred, 14 px, C.ink, padding 20 top / 22 sides
    body_fs = w["body"]
    check(text(body_fs) == "Your gear is not fully repaired", label, "repair text")
    check(body_fs.GetJustifyH(body_fs) == "CENTER" and body_fs.GetWordWrap(body_fs), label, "body centred and wraps")
    check(round(body_fs.GetFont(body_fs)[1], 1) == 14, label, "body 14 px", body_fs.GetFont(body_fs))
    bx, by, bw, bh = rect(lua, body_fs)
    check(abs((bx - fx) - 22) < 1 and abs((by - fy) - 20) < 1 and abs(bw - 316) < 1, label, "body padding", (bx - fx, by - fy, bw))
    # Single primary OK button: 28 px tall, >= 96 px wide, 13 px label, centred, 16 px below text, 18 px above bottom
    b1 = w["btn1"]
    b2 = w["btn2"]
    check(shown(b1) and (b2 is None or not shown(b2)), label, "repair warning has one button")
    b1x, b1y, b1w, b1h = rect(lua, b1)
    check(abs(b1h - 28) < 1 and b1w >= 96 - EPS, label, "btn1 size", (b1w, b1h))
    check(round(b1.label.GetFont(b1.label)[1], 1) == 13, label, "btn1 13 px label")
    check(b1.variant == "pri", label, "btn1 primary variant", b1.variant)
    check(abs((b1x + b1w / 2) - (fx + fw / 2)) < 1, label, "single button centred", (b1x, b1w, fx, fw))
    check(abs((b1y - (by + bh)) - 16) < 1.5 and abs(((fy + fh) - (b1y + b1h)) - 18) < 1.5, label, "vertical spacing", (b1y - (by + bh), (fy + fh) - (b1y + b1h)))
    # Esc closes the repair warning without building or opening the window
    g.CloseSpecialWindows()
    check(not ns.ui.confirmShown() and ns.ui.win is None, label, "Esc closes repair warning, window still unbuilt")
    # Opening window afterwards: Esc closes the window normally
    ns.ui.show("home")
    check(ns.ui.win.IsShown(ns.ui.win), label, "window opens after prior confirm")
    g.CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "Esc closes window normally")
    # Repair warning while window is built and closed: Esc closes dialog and does NOT open window
    ev(lua, "function(ns) ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns)
    check(ns.ui.confirmShown(ns.repairWarn.POPUP) and not ns.ui.win.IsShown(ns.ui.win), label, "dialog open while window closed")
    g.CloseSpecialWindows()
    check(not ns.ui.confirmShown() and not ns.ui.win.IsShown(ns.ui.win), label, "Esc closes dialog, window stays closed")

    # 3. Repair warning open BEFORE window is built, then window opens: first Esc closes dialog, second Esc closes window.
    lua_pre, ns_pre = harness.new(label)
    harness.login(lua_pre)
    ev(lua_pre, "function(ns) ns.ui.showConfirm({ id = ns.repairWarn.POPUP, text = ns.repairWarn.WARN_TEXT, button1 = OKAY or 'OK' }) end", ns_pre)
    ns_pre.ui.show("home")
    check(ns_pre.ui.confirmShown(ns_pre.repairWarn.POPUP) and ns_pre.ui.win.IsShown(ns_pre.ui.win), label, "both open when window built after dialog")
    lua_pre.globals().CloseSpecialWindows()
    check(not ns_pre.ui.confirmShown() and ns_pre.ui.win.IsShown(ns_pre.ui.win), label, "first Esc closes dialog only")
    lua_pre.globals().CloseSpecialWindows()
    check(not ns_pre.ui.win.IsShown(ns_pre.ui.win), label, "second Esc closes window")

    # 4. Sync now over open window: two buttons (pri + transparent cancel with C.line border & C.ink2 text), Esc order, redraw safety.
    lua, ns = F.build(label, "a")
    g = lua.globals()
    ns.ui.syncNow()
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP), label, "Sync now shown")
    f = ns.ui.confirm
    w = f.c.w
    _, _, _, sync_h = rect(lua, f)
    check(sync_h > fh, label, "Sync now taller than 1-line repair warning", (sync_h, fh))
    b1, b2 = ns.ui.confirmReload, w["btn2"]
    check(b1 is not None and shown(b1) and not shown(w["btn1"]) and shown(b2), label, "Sync now shows secure Reload and Cancel, hides normal btn1")
    b1r, b2r = rect(lua, b1), rect(lua, b2)
    check(abs(b2r[0] - (b1r[0] + b1r[2]) - 10) < 1, label, "10 px gap between buttons", (b1r, b2r))
    fx2, _, fw2, _ = rect(lua, f)
    check(abs(((b1r[0] + b2r[0] + b2r[2]) / 2) - (fx2 + fw2 / 2)) < 1, label, "two buttons centred as a row")
    st2 = btn_style(lua, b2)
    check(not st2["bg_shown"] and st2["edge_shown"] and st2["edge"] == kcol(lua, ns, "line") and st2["text"] == kcol(lua, ns, "ink2"),
          label, "Cancel button: transparent bg, C.line border, C.ink2 text", st2)
    # Background UI.redraw() must not dismiss the confirm dialog or break Esc order
    ns.ui.redraw()
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP), label, "UI.redraw keeps confirm dialog open")
    g.CloseSpecialWindows()
    check(not ns.ui.confirmShown() and ns.ui.win.IsShown(ns.ui.win), label, "first Esc closes Sync now only")
    g.CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "second Esc closes window")

    # 5. Loot delete confirm: longer wrapped text grows frame height; fallback "this raid"; window close & dialog handoff.
    lua, ns = F.build(label, "a")
    g = lua.globals()
    ns.ui.confirmDeleteLoot("s1", None)
    check(text(ns.ui.confirm.c.w["body"]) == "Delete the loot list for this raid? It is removed from this computer and from the upload queue. Loot the site already has stays there.",
          label, "delete confirm default label")
    ns.ui.confirmDeleteLoot("s1", "Molten Core, Nov 4")
    f = ns.ui.confirm
    w = f.c.w
    check(text(w["body"]) == "Delete the loot list for Molten Core, Nov 4? It is removed from this computer and from the upload queue. Loot the site already has stays there.",
          label, "delete confirm named label")
    check(text(w["btn1"].label) == "Delete" and text(w["btn2"].label) == "Cancel", label, "delete confirm buttons")
    _, dy, _, dh = rect(lua, f)
    _, by2, _, bh2 = rect(lua, w["body"])
    _, b1y2, _, b1h2 = rect(lua, w["btn1"])
    check(dh > sync_h, label, "longer delete text grows frame height", (dh, sync_h))
    check(b1y2 >= by2 + bh2 + 15 and abs(((dy + dh) - (b1y2 + b1h2)) - 18) < 1.5, label, "wrapped delete text does not overlap buttons")
    # Closing the addon window while a confirm dialog is open must not error and closes the dialog cleanly.
    ns.ui.hide()
    check(not ns.ui.win.IsShown(ns.ui.win) and not ns.ui.confirmShown(), label, "window hide closes confirm dialog cleanly")

    # 6. Mutual exclusion with window page dialogs (Sign-up panel): opening one closes the other cleanly.
    lua, ns = F.build(label, "c2")
    ev(lua, "function(ns) ns.ui.K.closeMenu() end", ns)
    check(ns.ui.pst.raids.panel is not None, label, "sign-up panel open")
    ns.ui.syncNow()
    check(ns.ui.confirmShown(ns.ui.SYNC_POPUP) and ns.ui.pst.raids.panel is None, label, "opening Sync now closes sign-up panel")
    # Opening sign-up panel while confirm dialog is open closes confirm dialog cleanly (running its cancel cleanup)
    ev(lua, "function(ns) ns.ui.openSignup(2) end", ns)
    check(not ns.ui.confirmShown() and ns.ui.pst.raids.panel is not None, label, "opening sign-up panel closes Sync now")
    lua.globals().CloseSpecialWindows()
    check(ns.ui.pst.raids.panel is None and ns.ui.win.IsShown(ns.ui.win), label, "Esc still closes sign-up panel first")
    lua.globals().CloseSpecialWindows()
    check(not ns.ui.win.IsShown(ns.ui.win), label, "next Esc closes window")
    check(not errors(ns), label, "own dialogs no UI errors", errors(ns))


def t_ml_fixes_pr51(label):
    """Owner-reported PR 51 fixes: ML and non-ML both see the MS / OS roll prompt under Forever GetLootMethod (2, 0, 1),
    Bank and Disenchant labels/icons render above their buttons, and bind text never overlaps the Prompt open badge."""
    # 1. Bug 2 + Bug 1: Start MS / OS roll shows "Roll for loot" for both the ML and a non-ML raid member.
    lua_ml, ns_ml = F._ml_rt(label, ml=True)
    lua_ml.execute("C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }")
    F.loot_frame(lua_ml)
    F.ml_loot(lua_ml, [F.BINDINGS])
    lua_ml.execute("E2E_SENT = {}")
    click(popw(ns_ml, "msos"))
    rp_ml = ns_ml.ui.rollPrompt
    check(shown(rp_ml) and text(promptw(ns_ml, "title")) == "Roll for loot", label, "ML sees Roll for loot prompt after msosStart")
    check([text(promptw(ns_ml, k).label) for k in ("ms", "os", "pass")] == ["MS (/roll 100)", "OS (/roll 99)", "Pass"],
          label, "ML roll prompt buttons")
    check(not errors(ns_ml), label, "ML roll prompt no UI errors", errors(ns_ml))
    sent_mlps = [m["msg"] for m in F._py(lua_ml.globals().E2E_SENT) if m["msg"].startswith("MLP:")]
    check(len(sent_mlps) == 1, label, "ML broadcast one MLP", sent_mlps)

    # Non-ML raid member (raid2) receiving the MLP with Forever GetLootMethod returning (2, 0, 1) (raid1 = Testwin = ML).
    lua_r, ns_r = F._ml_rt(label, ml=False)
    lua_r.execute("""
    E2E_RAID[1], E2E_RAID[2] = E2E_RAID[2], E2E_RAID[1]
    E2E_RAID[1][5] = true
    E2E_RAID[2][5] = false
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    """)
    F.deliver(lua_r, ns_r, sent_mlps[0], "Testwin")
    rp_r = ns_r.ui.rollPrompt
    check(shown(rp_r) and text(promptw(ns_r, "title")) == "Roll for loot", label, "non-ML raid member sees Roll for loot prompt")
    check([text(promptw(ns_r, k).label) for k in ("ms", "os", "pass")] == ["MS (/roll 100)", "OS (/roll 99)", "Pass"],
          label, "non-ML roll prompt buttons")
    check(not errors(ns_r), label, "non-ML roll prompt no UI errors", errors(ns_r))

    # ML still sees Roll for loot prompt even when raid unit names are secret on Forever.
    lua_sec, ns_sec = F._ml_rt(label, ml=True)
    lua_sec.execute("""
    C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    """)
    F.loot_frame(lua_sec)
    F.ml_loot(lua_sec, [F.BINDINGS])
    lua_sec.execute("""
    local SECRET = setmetatable({}, { __index = function() error("secret") end })
    issecretvalue = function(v) return rawequal(v, SECRET) end
    canaccessvalue = function(v) return not rawequal(v, SECRET) end
    local origUN = UnitName
    UnitName = function(u) if u == "player" then return origUN(u) end return SECRET end
    GetRaidRosterInfo = function(i) if E2E_RAID and E2E_RAID[i] then return SECRET, 0, 1, 60, "Priest", "PRIEST", "Zone", true, false, nil, i == 1 end end
    """)
    k_sec = F.row_k(lua_sec, ns_sec, F.BINDINGS)
    ev(lua_sec, "function(ns, k) ns.ml.msosStart(k) ns.ui.drawPrompt() end", ns_sec, k_sec)
    check(shown(ns_sec.ui.rollPrompt) and text(promptw(ns_sec, "title")) == "Roll for loot",
          label, "ML sees Roll for loot prompt with secret raid unit names")

    # 2. Bug 3: Bank and Disenchant labels, icons, class icons and target names render ABOVE the button background.
    for frame_name, bank_enabled in (("ml-e", False), ("ml-e2", True)):
        lua_b, ns_b = F.build(label, frame_name)
        d = F.dump_json(lua_b)
        by_id = {n["id"]: n for n in d["nodes"]}
        for key, label_prefix, who in (("bank", "Bank · give to", "Testtide"), ("de", "Disenchant · give to", "Testfrost")):
            btn = popw(ns_b, key)
            parented = ev(lua_b, "function(b) return b.c.w.l:GetParent() == b and b.c.w.w:GetParent() == b "
                                 "and b.c.w.ic.img:GetParent() == b and b.c.w.ci.img:GetParent() == b end", btn)
            check(parented is True, label, frame_name, key, "button contents parented to button")
            check(text(btn.c.w.l) == label_prefix and text(btn.c.w.w) == who,
                  label, frame_name, key, "button text set", text(btn.c.w.l), text(btn.c.w.w))
            bg_id = "GuildaddonLootPopup.%s.bg" % key
            l_id = "GuildaddonLootPopup.%s.l" % key
            w_id = "GuildaddonLootPopup.%s.w" % key
            ic_id = "GuildaddonLootPopup.%s.ic.img" % key
            ci_id = "GuildaddonLootPopup.%s.ci.img" % key
            for nid in (bg_id, l_id, w_id, ic_id, ci_id):
                check(nid in by_id, label, frame_name, key, "visible in dump", nid)
            bg_ord = by_id[bg_id]["order"]
            for nid in (l_id, w_id, ic_id, ci_id):
                check(by_id[nid]["order"] > bg_ord, label, frame_name, key, "draws above button bg", nid, by_id[nid]["order"], bg_ord)
        check(bool(popw(ns_b, "bank").IsEnabled(popw(ns_b, "bank"))) == bank_enabled, label, frame_name, "bank enabled state")
    # Unset banker/enchanter ("· not set") renders above button background too.
    lua_u, ns_u = F._ml_rt(label, ml=True, banker=None, enchanter=None)
    F.loot_frame(lua_u)
    F.ml_loot(lua_u, [F.BINDINGS])
    du = F.dump_json(lua_u)
    by_idu = {n["id"]: n for n in du["nodes"]}
    for key, want in (("bank", "Bank · not set"), ("de", "Disenchant · not set")):
        check(text(popw(ns_u, key).c.w.l) == want, label, "unset button text", key, text(popw(ns_u, key).c.w.l))
        check(by_idu["GuildaddonLootPopup.%s.l" % key]["order"] > by_idu["GuildaddonLootPopup.%s.bg" % key]["order"],
              label, "unset button text draws above bg", key)

    # 3. Bug 4: item header bind text never overlaps "Prompt open · 1:31" badge, and MS/OS round omits prHelp.
    lua_o, ns_o = F._ml_rt(label, ml=True)
    lua_o.globals().E2E_FIRE("START_LOOT_ROLL", 1, 185000)  # 3:05 client roll window (1:33 halved)
    F.loot_frame(lua_o)
    F.ml_loot(lua_o, [F.BINDINGS])
    click(popw(ns_o, "msos"))
    lua_o.globals().E2E_ADVANCE(2)  # Prompt open · 1:31
    ns_o.ui.drawPopup()
    check(text(popw(ns_o, "promptChip").label) == "Prompt open · 1:31", label, "1:31 badge", text(popw(ns_o, "promptChip").label))
    check(popw(ns_o, "prHelp") is None or not shown(popw(ns_o, "prHelp")), label, "MS/OS round omits prHelp")
    rn = rect(lua_o, popw(ns_o, "itN"))
    rb = rect(lua_o, popw(ns_o, "itBind"))
    rc = rect(lua_o, popw(ns_o, "promptChip").bg)
    check(rn[0] + rn[2] <= rc[0] + 0.5, label, "item name does not overlap Prompt open badge", rn, rc)
    check(rb[0] + rb[2] <= rc[0] + 0.5, label, "bind text does not overlap Prompt open badge", rb, rc)
    check(rn[1] + rn[3] <= rb[1] + 0.5, label, "item name and bind text do not overlap vertically", rn, rb)
    check(not errors(ns_o), label, "overlap check no UI errors", errors(ns_o))


def t_ml_bind_and_dismiss(label):
    """UI checks for bindType 0/3/4 labels + Bank button state, and immediate prompt dismissal on Pass."""
    # 1. Popup and Raider Roll prompt show accurate bind labels and Bank enabled for bindType 0 & 3, disabled for 4.
    for bind_type, want_label, want_bank in (
        (0, "Does not bind", True),
        (3, "Binds when used", True),
        (4, "Quest item", False),
    ):
        lua, ns = F._ml_rt(label, ml=True, data=False)
        lua.execute("""
        local gi = GetItemInfo
        GetItemInfo = function(id)
          local r = { gi(id) }
          if tonumber(id) == %d and r[1] then r[14] = %d end
          return unpack(r, 1, 14)
        end
        """ % (F.BINDINGS, bind_type))
        F.ml_loot(lua, [F.BINDINGS])
        ev(lua, "function(ns) ns.ui.showPopup() end", ns)
        check(text(popw(ns, "itBind")) == want_label, label, "popup itBind for bindType %d" % bind_type, text(popw(ns, "itBind")))
        bank_btn = popw(ns, "bank")
        check(bool(bank_btn.IsEnabled(bank_btn)) is want_bank, label, "popup bank button for bindType %d" % bind_type)
        # Also verify the Raider Roll prompt shows the same bind label in MS / OS mode.
        k = ev(lua, "function(ns) return ns.loot.current().rows[1].k end", ns)
        ev(lua, "function(ns, k) ns.ml.msosStart(k) ns.ui.drawPrompt() end", ns, k)
        check(shown(ns.ui.rollPrompt) and text(promptw(ns, "bind")) == want_label,
              label, "raider prompt bind label for bindType %d" % bind_type, text(promptw(ns, "bind")))
        # Clicking Pass closes the raider prompt immediately while keeping the ML popup round open.
        click(promptw(ns, "pass"))
        check(not shown(ns.ui.rollPrompt), label, "Pass closes rollPrompt immediately (bindType %d)" % bind_type)
        lua.globals().E2E_ADVANCE(2)
        ev(lua, "function(ns) ns.ui.drawPrompt() end", ns)
        check(not shown(ns.ui.rollPrompt), label, "rollPrompt stays closed on tick (bindType %d)" % bind_type)
        check(shown(ns.ui.popup) and text(popw(ns, "promptChip").label).startswith("Prompt open"),
              label, "ML popup round stays open after ML passes (bindType %d)" % bind_type)


def t_ml_edit_and_rolls(label):
    """Fixes 7 & 8: Edit dialog preserves saved decisions/destinations (never overwritten by live rolls),
    rolls deduplicate across surnames via ns.nameKey (keeping meaningful rolls over Pass),
    and the Edit dialog footer buttons never overlap even with long character names."""
    lua, ns = F.build(label, "ml-d2")
    # 7a: Disenchant row with live MS roll on it keeps decision='disenchant' and destination=enchanter
    k_de = F.row_k(lua, ns, 18815)  # Cauterizing Band (Disenchant)
    ev(lua, """function(ns, k)
      local r = ns.loot.row(k)
      r.rolls = { { name = "Testtotem", roll = 88, min = 1, max = 100, kind = "MS", at = 100 } }
      ns.ui.editLoot(k)
    end""", ns, k_de)
    st_edit = ns.ui.pst.loot.edit
    check(st_edit.decision == "disenchant" and st_edit.wname == "Testfrost", label,
          "editLoot preserves Disenchant over live roll", st_edit.decision, st_edit.wname)
    check(text(panel(ns, "edWinner").label) == "Testfrost", label,
          "editLoot Disenchant shows enchanter in destination", text(panel(ns, "edWinner").label))
    # 7a: Bank row with live MS roll keeps decision='bank' and destination=banker
    k_bank = F.row_k(lua, ns, 16806)  # Felheart Belt (Bank)
    ev(lua, """function(ns, k)
      local r = ns.loot.row(k)
      r.rolls = { { name = "Testtotem", roll = 91, min = 1, max = 100, kind = "MS", at = 100 } }
      ns.ui.editLoot(k)
    end""", ns, k_bank)
    st_edit = ns.ui.pst.loot.edit
    check(st_edit.decision == "bank" and st_edit.wname == "Testtide", label,
          "editLoot preserves Bank over live roll", st_edit.decision, st_edit.wname)
    # 7a: Override row keeps decision='override' and saved destination
    k_ov = F.row_k(lua, ns, F.CAPE)
    ev(lua, "function(ns, k) ns.ui.editLoot(k) end", ns, k_ov)
    st_edit = ns.ui.pst.loot.edit
    check(st_edit.decision == "override" and st_edit.wname == "Testwin", label,
          "editLoot preserves Override decision and winner", st_edit.decision, st_edit.wname)

    # 7b: Rolls heard deduplication across WoW Forever surnames (ns.nameKey)
    k_bind = F.row_k(lua, ns, F.BINDINGS)
    ev(lua, """function(ns, k)
      local r = ns.loot.row(k)
      r.rolls = {
        { name = "Testchar", kind = "Pass", at = 100 },
        { name = "Testchar Surname", roll = 42, min = 1, max = 100, kind = "MS", at = 101 },
        { name = "Otherchar Surname", roll = 65, min = 1, max = 100, kind = "MS", at = 102 },
        { name = "Otherchar", kind = "Pass", at = 103 },
      }
      ns.ui.editLoot(k)
    end""", ns, k_bind)
    dedup = ev(lua, """function(ns, k)
      local out = {}
      for _, x in ipairs(ns.loot.rollsFor(k)) do out[#out + 1] = { x.name, x.kind, x.roll or 0 } end
      return out
    end""", ns, k_bind)
    got = [(row[1], row[2], row[3]) for row in dedup.values()]
    check(got == [("Otherchar Surname", "MS", 65), ("Testchar Surname", "MS", 42)], label,
          "rollsFor deduplicates surnames keeping meaningful roll over Pass", got)

    # 8: Edit dialog footer buttons (Give to <Long Name>, Save only, Remove) never overlap and have no Override…
    long_name = "Testlongcharactername Surname"
    ev(lua, """function(ns, k, lname)
      local r = ns.loot.row(k)
      r.decision = "ms-roll"
      r.wname = lname
      local origInRaid = ns.ml.inRaid
      ns.ml.inRaid = function(n) if n == lname then return true end return origInRaid(n) end
      ns.ui.editLoot(k)
    end""", ns, k_bind, long_name)
    check(panel(ns, "edOverride") is None or not shown(panel(ns, "edOverride")), label, "edit footer has no Override button")
    btns = [panel(ns, key) for key in ("edGive", "edSave", "edRemove")]
    check(all(shown(b) for b in btns), label, "edit footer all 3 buttons shown")
    rs = [rect(lua, b) for b in btns]
    for i in range(len(rs)):
        for j in range(i + 1, len(rs)):
            check(not rects_overlap(rs[i], rs[j]), label, "edit footer buttons %d and %d no overlap" % (i, j), rs[i], rs[j])
    # Ordered left-to-right with clean gaps and contained inside panel
    pnl = rect(lua, ns.ui.lootPanel)
    for i in range(len(rs) - 1):
        check(rs[i][0] + rs[i][2] <= rs[i + 1][0] - 4, label, "edit footer gap %d->%d" % (i, i + 1), rs[i], rs[i + 1])
    check(rs[0][0] >= pnl[0] and rs[-1][0] + rs[-1][2] <= pnl[0] + pnl[2], label, "edit footer inside panel", rs[0], rs[-1], pnl)
    check(text(panel(ns, "edGive").label).endswith("…"), label, "edit footer long Give label ellipsized", text(panel(ns, "edGive").label))
    check(not errors(ns), label, "edit and rolls errors", errors(ns))


def t_ml_popup_decided_layout(label):
    """Decided and queued popup rows never overlap with long item names + surname winners, and decided rows show winner & how."""
    lua, ns = F.build(label, "ml-e")
    long_item = "Aboriginal Loincloth of the Whale"
    long_winner = "Testchar Longsurname"
    # 1. Undecided queue row with a long item name: q<i>N must not overlap q<i>Tag or q<i>Open
    ev(lua, """function(ns, iname)
      local s = ns.loot.current()
      for _, r in ipairs(s.rows) do
        if r.item == 16802 then r.name = iname end
      end
      ns.ui.drawPopup()
    end""", ns, long_item)
    pop = ns.ui.popup
    pr = rect(lua, pop)
    check(abs(pr[2] - 500) < 1, label, "queue long-item popup stays 500 px", pr)
    qn = rect(lua, popw(ns, "q2N"))
    qt = rect(lua, popw(ns, "q2Tag"))
    qo = rect(lua, popw(ns, "q2Open"))
    check(not rects_overlap(qn, qt), label, "queue long item does not overlap tag", qn, qt)
    check(not rects_overlap(qn, qo), label, "queue long item does not overlap Open", qn, qo)
    check(not rects_overlap(qt, qo), label, "queue tag does not overlap Open", qt, qo)
    check(qn[0] + qn[2] <= qt[0] - 4, label, "queue long item has gap before tag", qn, qt)

    # 2. Every item decided view: long item name + surname winner, plus all decision types
    ev(lua, """function(ns, iname, wname)
      local s = ns.loot.current()
      local origInRaid = ns.ml.inRaid
      ns.ml.inRaid = function(n) if n == wname then return true end return origInRaid(n) end
      local origMember = ns.loot.member
      ns.loot.member = function(n)
        if n == wname then return "Player-0001-00009999", "MAGE", wname end
        return origMember(n)
      end
      local rows = s.rows
      -- Row 1: MS roll 84 with long item + surname winner
      rows[1].name = iname
      rows[1].decision = "ms-roll"
      rows[1].wname = wname
      rows[1].roll = 84
      -- Row 2: Council
      rows[2].decision = "council"
      rows[2].wname = "Testtotem"
      -- Row 3: Bank
      rows[3].decision = "bank"
      rows[3].wname = "Testtide"
      ns.ui.drawPopup()
    end""", ns, long_item, long_winner)
    pr = rect(lua, pop)
    check(abs(pr[2] - 500) < 1, label, "decided popup stays 500 px", pr)
    check(text(popw(ns, "title")) == "Ragnaros · every item decided", label, "decided title", text(popw(ns, "title")))
    # Check geometry on decided row 1:
    # Row 1: item icon + full-width item name (above row 2).
    # Row 2: winner & roll summary on the left, Give button on the right, vertically aligned, with a clean gap.
    ic1 = rect(lua, popw(ns, "d1Ic").img)
    n1 = rect(lua, popw(ns, "d1N"))
    g1 = rect(lua, popw(ns, "d1Give"))
    c1 = rect(lua, popw(ns, "d1Change"))
    t1 = rect(lua, popw(ns, "d1Tag"))
    check(text(popw(ns, "d1Give").label) == "Give to " + long_winner, label, "d1 Give button surname", text(popw(ns, "d1Give").label))
    check(text(popw(ns, "d1Change").label) == "Change", label, "d1 Change button label", text(popw(ns, "d1Change").label))
    check(abs((n1[0] + n1[2]) - (pr[0] + pr[2] - 12)) < 2, label, "d1 item name spans full width to right padding", n1, pr)
    check(n1[1] + n1[3] <= g1[1], label, "d1 item name sits above Give button", n1, g1)
    check(n1[1] + n1[3] <= t1[1], label, "d1 item name sits above winner summary", n1, t1)
    check(abs((t1[1] + t1[3] / 2) - (g1[1] + g1[3] / 2)) <= 2, label, "d1 winner summary vertically aligned with Give button", t1, g1)
    check(abs((c1[1] + c1[3] / 2) - (g1[1] + g1[3] / 2)) <= 2, label, "d1 Change aligned with Give", c1, g1)
    check(c1[0] + c1[2] <= g1[0] - 4, label, "d1 Change sits left of Give with gap", c1, g1)
    check(t1[0] + t1[2] <= c1[0] - 4, label, "d1 winner summary ends before Change with gap", t1, c1)
    check(t1[0] + t1[2] <= g1[0] - 4, label, "d1 winner summary ends before Give button with gap", t1, g1)
    check(g1[0] + g1[2] <= pr[0] + pr[2], label, "d1 Give button inside popup", g1, pr)
    check(not rects_overlap(ic1, n1), label, "d1 icon does not overlap item name", ic1, n1)
    check(not rects_overlap(ic1, t1), label, "d1 icon does not overlap winner summary", ic1, t1)
    check(not rects_overlap(n1, g1), label, "d1 item name does not overlap Give button", n1, g1)
    check(not rects_overlap(n1, c1), label, "d1 item name does not overlap Change button", n1, c1)
    check(not rects_overlap(n1, t1), label, "d1 item name does not overlap winner summary", n1, t1)
    check(not rects_overlap(t1, c1), label, "d1 winner summary does not overlap Change button", t1, c1)
    check(not rects_overlap(c1, g1), label, "d1 Change button does not overlap Give button", c1, g1)
    check(not rects_overlap(t1, g1), label, "d1 winner summary does not overlap Give button", t1, g1)
    # Check decided summary text for MS roll (class-colored), Council, Bank
    tag1 = text(popw(ns, "d1Tag"))
    check("|cff3fc7eb" + long_winner + "|r" in tag1 and "MS 84" in tag1, label, "d1 MS roll summary with class color", tag1)
    tag2 = text(popw(ns, "d2Tag"))
    check("Testtotem" in tag2 and "Council" in tag2, label, "d2 Council summary", tag2)
    tag3 = text(popw(ns, "d3Tag"))
    check(tag3.endswith(" · Bank") and "Testtide" in tag3, label, "d3 Bank summary", tag3)

    # 3. Other decision types: OS roll, rank-roll tied, rank-roll single, disenchant, override
    ev(lua, """function(ns, wname)
      local rows = ns.loot.current().rows
      rows[1].decision, rows[1].wname, rows[1].roll = "os-roll", wname, 62
      rows[2].decision, rows[2].wname, rows[2].rank, rows[2].tied, rows[2].roll = "rank-roll", "Testaxe", 1, 3, 84
      rows[3].decision, rows[3].wname = "disenchant", "Testfrost"
      ns.ui.drawPopup()
    end""", ns, long_winner)
    check(long_winner in text(popw(ns, "d1Tag")) and "OS 62" in text(popw(ns, "d1Tag")), label, "d1 OS roll summary", text(popw(ns, "d1Tag")))
    check("Testaxe" in text(popw(ns, "d2Tag")) and "Rank 1 · Roll 84" in text(popw(ns, "d2Tag")), label, "d2 rank roll summary", text(popw(ns, "d2Tag")))
    check(text(popw(ns, "d3Tag")).endswith(" · Disenchant") and "Testfrost" in text(popw(ns, "d3Tag")), label, "d3 Disenchant summary", text(popw(ns, "d3Tag")))

    ev(lua, """function(ns)
      local rows = ns.loot.current().rows
      rows[1].decision, rows[1].wname, rows[1].rank, rows[1].tied, rows[1].roll = "rank-roll", "Testaxe", 1, 1, nil
      rows[2].decision, rows[2].wname, rows[2].overFrom = "override", "Testwin", "Testaxe"
      rows[3].decision, rows[3].wname = "bank", nil
      ns.ui.drawPopup()
    end""", ns)
    check("Testaxe" in text(popw(ns, "d1Tag")) and "Rank 1 · only one" in text(popw(ns, "d1Tag")), label, "d1 rank single summary", text(popw(ns, "d1Tag")))
    check("Testwin" in text(popw(ns, "d2Tag")) and "Override" in text(popw(ns, "d2Tag")), label, "d2 override summary", text(popw(ns, "d2Tag")))
    check(text(popw(ns, "d3Tag")) == "Bank", label, "d3 Bank without banker", text(popw(ns, "d3Tag")))
    check(not errors(ns), label, "decided layout errors", errors(ns))


def t_ml_popup_change_decided(label):
    """Change a decided loot item before it is given (mockups 02..06): Change button left of Give, reopened choices
    without Roll again or Override, BoP disables Bank, required note on destination change, Save records without giving,
    Cancel keeps decision unchanged, prefilled existing note, Change stays until given and disappears once given."""
    lua, ns = F._ml_rt(label)
    F.loot_frame(lua)
    F.ml_loot(lua, [F.BINDINGS, F.CAPE])
    pop = ns.ui.popup
    check(shown(pop), label, "chg: popup shown")

    # Finish an MS/OS roll on the BoE item (F.BINDINGS, slot 1) with MS 84, MS 61, OS 77, and a Pass
    k_boe = ev(lua, "function(ns) for _, r in ipairs(ns.loot.current().rows) do if r.item == %d then return r.k end end end" % F.BINDINGS, ns)
    k_bop = ev(lua, "function(ns) for _, r in ipairs(ns.loot.current().rows) do if r.item == %d then return r.k end end end" % F.CAPE, ns)
    ev(lua, "function(ns, k) ns.ml.msosStart(k) end", ns, k_boe)
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testaxe rolls 84 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testblade rolls 61 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testtotem rolls 77 (1-99)")
    ev(lua, "function(ns) ns.ml.onPass('Testtide') end", ns)
    lua.globals().E2E_ADVANCE(31)
    ev(lua, "function(ns) ns.ml.expirePrompts() end", ns)
    # Also decide the BoP item (F.CAPE) so every item is decided
    ev(lua, "function(ns, k) ns.ml.record(k, { decision = 'ms-roll', name = 'Testaxe', reason = 'Early test decision.' }) end", ns, k_bop)
    ns.ui.drawPopup()

    # Mockup 2: decided row has gold-outlined Change button left of Give
    check(text(popw(ns, "title")) == "Ragnaros · every item decided", label, "chg: title every item decided", text(popw(ns, "title")))
    check(shown(popw(ns, "d1Change")) and text(popw(ns, "d1Change").label) == "Change", label, "chg: d1 Change shown")
    check(popw(ns, "d1Change").variant == "gold", label, "chg: d1 Change gold variant", popw(ns, "d1Change").variant)
    check(shown(popw(ns, "d1Give")) and text(popw(ns, "d1Give").label) == "Give to Testaxe", label, "chg: d1 Give to Testaxe")
    cr1, gr1 = rect(lua, popw(ns, "d1Change")), rect(lua, popw(ns, "d1Give"))
    check(cr1[0] + cr1[2] <= gr1[0] - 4 and not rects_overlap(cr1, gr1), label, "chg: Change left of Give", cr1, gr1)
    check(not text_problems(lua, ns), label, "chg: mockup 2 text_problems", text_problems(lua, ns))

    # Mockup 3: click Change on BoE item -> reopens choices in popup
    click(popw(ns, "d1Change"))
    check(text(popw(ns, "itN")) == "[Arcanist Bindings]" and text(popw(ns, "itBind")) == "Binds when equipped",
          label, "chg: reopened BoE header", text(popw(ns, "itN")), text(popw(ns, "itBind")))
    check(shown(popw(ns, "chCancel")) and text(popw(ns, "chCancel").label) == "Cancel", label, "chg: Cancel button shown")
    dec_txt = text(popw(ns, "chDecided"))
    check("Decided:" in dec_txt and "Testaxe" in dec_txt and "MS 84" in dec_txt and "still on the corpse, not given yet" in dec_txt,
          label, "chg: decided status line", dec_txt)
    check(text(popw(ns, "chRollsSec")) == "ROLLS HEARD" and text(popw(ns, "chRollsSecR")) == "Any MS roll beats every OS roll",
          label, "chg: rolls heard header")
    # Roller 1 (Testaxe, MS 84) -> Recorded winner, no Pick
    check(text(popw(ns, "chR1N")) == "Testaxe" and text(popw(ns, "chR1K").label) == "MS" and text(popw(ns, "chR1V")) == "84",
          label, "chg: roller 1 Testaxe MS 84")
    check(shown(popw(ns, "chR1Win")) and text(popw(ns, "chR1Win")) == "Recorded winner", label, "chg: roller 1 Recorded winner")
    check(popw(ns, "chR1Pick") is None or not shown(popw(ns, "chR1Pick")), label, "chg: no Pick on recorded winner")
    # Roller 2 (Testblade, MS 61) & Roller 3 (Testtotem, OS 77) -> Pick buttons
    check(text(popw(ns, "chR2N")) == "Testblade" and text(popw(ns, "chR2K").label) == "MS" and text(popw(ns, "chR2V")) == "61"
          and shown(popw(ns, "chR2Pick")) and text(popw(ns, "chR2Pick").label) == "Pick",
          label, "chg: roller 2 Pick")
    check(text(popw(ns, "chR3N")) == "Testtotem" and text(popw(ns, "chR3K").label) == "OS" and text(popw(ns, "chR3V")) == "77"
          and shown(popw(ns, "chR3Pick")) and text(popw(ns, "chR3Pick").label) == "Pick",
          label, "chg: roller 3 Pick")
    # Roller 4 (Testtide, Passed) -> Passed chip, no Pick
    check(text(popw(ns, "chR4N")) == "Testtide" and text(popw(ns, "chR4K").label) == "Passed", label, "chg: roller 4 Passed")
    check(popw(ns, "chR4Pick") is None or not shown(popw(ns, "chR4Pick")), label, "chg: no Pick on passer")
    # Destination controls
    check(text(popw(ns, "chDestSec")) == "DESTINATION" and text(popw(ns, "chDestSecR")) == "Another player, Bank or Disenchant",
          label, "chg: destination header")
    check(text(popw(ns, "chDestDD").label) == "Pick a raid member", label, "chg: dropdown placeholder")
    bank_b, de_b = popw(ns, "chBank"), popw(ns, "chDe")
    check(bank_b.IsEnabled(bank_b) and "Bank" in text(bank_b.c.w.l) and text(bank_b.c.w.w) == "Testtide", label, "chg: BoE Bank enabled")
    check(de_b.IsEnabled(de_b) and "Disenchant" in text(de_b.c.w.l) and text(de_b.c.w.w) == "Testfrost", label, "chg: DE enabled")
    check(shown(popw(ns, "chTracker")) and text(popw(ns, "chTracker").label) == "Open loot tracker", label, "chg: Open loot tracker link")
    # Note + Save disabled initially
    check("optional unless the destination changes" in text(popw(ns, "chNoteL")), label, "chg: optional note label")
    check(text(popw(ns, "chNoteR")) == "Visible to members once wishlists lock", label, "chg: note right hint")
    save_b = popw(ns, "chSave")
    check(shown(save_b) and not save_b.IsEnabled(save_b), label, "chg: Save disabled when nothing changed")
    check(text(popw(ns, "chSaveSub")) == "Save records the new decision. Nothing is given until you press Give.",
          label, "chg: Save helper copy")
    # Verify NO Roll again and NO Override anywhere in the popup
    bad_btns = ev(lua, """function(ns)
      local out = {}
      for k, w in pairs(ns.ui.popup.c.w) do
        if w and w.IsShown and w:IsShown() and w.label and w.label.GetText then
          local t = (w.label:GetText() or ""):lower()
          if t:find("roll again", 1, true) or t:find("override", 1, true) or t:find("start ms", 1, true) then
            out[#out + 1] = k .. ":" .. t
          end
        end
      end
      return out
    end""", ns)
    check(len(F._py(bad_btns)) == 0, label, "chg: no Roll again / Start MS / Override buttons", F._py(bad_btns))
    check(popw(ns, "msos") is None or not shown(popw(ns, "msos")), label, "chg: msos hidden")
    check(popw(ns, "override") is None or not shown(popw(ns, "override")), label, "chg: override hidden")
    check(not text_problems(lua, ns), label, "chg: mockup 3 text_problems", text_problems(lua, ns))

    # Picking the SAME recorded winner from Destination dropdown keeps Save disabled even with a note
    click(popw(ns, "chDestDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testaxe') end", ns))
    ev(lua, "function(ns) E2E_TYPE(ns.ui.popup.c.w.chNote, 'Same person note.') end", ns)
    check(not popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: Save stays disabled for same destination")

    # Cancel after selecting another roller + note changes nothing
    click(popw(ns, "chR2Pick"))
    check(popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: Save enabled when destination changed + note filled")
    click(popw(ns, "chCancel"))
    check(shown(popw(ns, "d1Give")) and text(popw(ns, "d1Give").label) == "Give to Testaxe", label, "chg: Cancel returns to decided list")
    r_after_cancel = F._py(ev(lua, "function(ns, k) local r = ns.loot.row(k) return { d = r.decision, w = r.wname, note = r.note, reason = r.reason } end", ns, k_boe))
    check(r_after_cancel == {"d": "ms-roll", "w": "Testaxe"}, label, "chg: Cancel left row untouched", r_after_cancel)

    # Mockup 3b: BoP item disables Bank with "Bank · bind-on-equip only"
    click(popw(ns, "d2Change"))
    check(text(popw(ns, "itN")) == "[Dragon's Blood Cape]" and text(popw(ns, "itBind")) == "Binds when picked up",
          label, "chg: BoP reopened header")
    bop_bank = popw(ns, "chBank")
    check(not bop_bank.IsEnabled(bop_bank) and text(bop_bank.c.w.l) == "Bank · bind-on-equip only",
          label, "chg: BoP Bank disabled with bind-on-equip only", text(bop_bank.c.w.l))
    check(not text_problems(lua, ns), label, "chg: mockup 3b text_problems", text_problems(lua, ns))
    click(popw(ns, "chCancel"))

    # Mockup 4: reopen BoE item, click Disenchant -> dropdown updates, note required, Save stays off while note empty
    click(popw(ns, "d1Change"))
    click(popw(ns, "chDe"))
    check("Disenchant · " in text(popw(ns, "chDestDD").label) and "Testfrost" in text(popw(ns, "chDestDD").label),
          label, "chg: mockup 4 dropdown reads Disenchant · enchanter", text(popw(ns, "chDestDD").label))
    check(shown(popw(ns, "chDestDD").ic), label, "chg: mockup 4 dropdown shows Disenchant icon")
    check("required: why it changes" in text(popw(ns, "chNoteL")), label, "chg: mockup 4 note required label", text(popw(ns, "chNoteL")))
    check(text(popw(ns, "chNote").ph) == "Why it goes to Disenchant instead of Testaxe",
          label, "chg: mockup 4 placeholder", text(popw(ns, "chNote").ph))
    check(shown(popw(ns, "chNoteWarn")) and text(popw(ns, "chNoteWarn")) == "Save stays off until the note says why.",
          label, "chg: mockup 4 Save stays off warning")
    check(not popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: mockup 4 Save disabled with empty note")
    ev(lua, "function(ns) E2E_TYPE(ns.ui.popup.c.w.chNote, '   ') end", ns)
    check(not popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: Save stays disabled with whitespace note")
    check(not text_problems(lua, ns), label, "chg: mockup 4 text_problems", text_problems(lua, ns))

    # Mockup 5: fill note -> warning hides, Save enabled
    note_text = "Nobody needed it. Testaxe said he did not need it."
    ev(lua, "function(ns, t) E2E_TYPE(ns.ui.popup.c.w.chNote, t) end", ns, note_text)
    check(popw(ns, "chNoteWarn") is None or not shown(popw(ns, "chNoteWarn")), label, "chg: mockup 5 warning hidden")
    check(popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: mockup 5 Save enabled")
    check(not text_problems(lua, ns), label, "chg: mockup 5 text_problems", text_problems(lua, ns))

    # Mockup 6: click Save -> back on decided list, new decision recorded, nothing given, Change still present
    click(popw(ns, "chSave"))
    check(len(F._py(lua.globals().E2E_GIVEN)) == 0, label, "chg: mockup 6 Save did not give item")
    tag1 = text(popw(ns, "d1Tag"))
    check("Testfrost" in tag1 and tag1.endswith(" · Disenchant") and "Override" not in tag1,
          label, "chg: mockup 6 row shows enchanter · Disenchant", tag1)
    check(text(popw(ns, "d1Give").label) == "Give to Testfrost", label, "chg: mockup 6 Give to enchanter")
    check(shown(popw(ns, "d1Change")), label, "chg: mockup 6 Change still present after Save")
    r_saved = F._py(ev(lua, "function(ns, k) local r = ns.loot.row(k) local dt, g = ns.ui.lootDecisionText(r) return { d = r.decision, m = r.method, w = r.wname, f = r.overFrom, rs = r.reason, n = r.note, dt = dt, g = g } end", ns, k_boe))
    check(r_saved == {"d": "disenchant", "m": "DE", "w": "Testfrost", "n": note_text, "dt": "Disenchant"},
          label, "chg: loot tracker row updated cleanly as Disenchant (no override)", r_saved)
    check(not text_problems(lua, ns), label, "chg: mockup 6 text_problems", text_problems(lua, ns))

    # Existing note is prefilled on reopen and counts as filled once destination changes (Pick MS roller Testblade)
    click(popw(ns, "d1Change"))
    check(popw(ns, "chNote").GetText(popw(ns, "chNote")) == note_text, label, "chg: existing note prefilled")
    check(not popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: Save disabled before changing destination")
    click(popw(ns, "chR2Pick"))
    check(popw(ns, "chSave").IsEnabled(popw(ns, "chSave")), label, "chg: prefilled note enables Save on Pick")
    click(popw(ns, "chSave"))
    tag_ms = text(popw(ns, "d1Tag"))
    check("Testblade" in tag_ms and tag_ms.endswith(" · MS 61") and "Override" not in tag_ms,
          label, "chg: decided row after Pick MS roller reads Testblade · MS 61 (not Override)", tag_ms)
    trk_ms = F._py(ev(lua, "function(ns, k) local r = ns.loot.row(k) local dt, g = ns.ui.lootDecisionText(r) return { dt = dt, g = g, d = r.decision, roll = r.roll, f = r.overFrom, rs = r.reason, n = r.note } end", ns, k_boe))
    check(trk_ms == {"dt": "MS roll · 61", "d": "ms-roll", "roll": 61, "n": note_text},
          label, "chg: loot tracker shows MS roll · 61 (not Override / early)", trk_ms)
    check(text(popw(ns, "d1Give").label) == "Give to Testblade", label, "chg: Give updated to picked roller")
    check(len(F._py(lua.globals().E2E_GIVEN)) == 0, label, "chg: Save after Pick still did not give")
    check(shown(popw(ns, "d1Change")), label, "chg: Change still present after second Save")

    # Change to OS roller (Testtotem OS 77) -> decided row & tracker read OS 77, not Override
    click(popw(ns, "d1Change"))
    check("Testblade" in text(popw(ns, "chDecided")) and "MS 61" in text(popw(ns, "chDecided")) and "Override" not in text(popw(ns, "chDecided")),
          label, "chg: reopened status line reads Testblade · MS 61", text(popw(ns, "chDecided")))
    click(popw(ns, "chR3Pick"))
    click(popw(ns, "chSave"))
    tag_os = text(popw(ns, "d1Tag"))
    check("Testtotem" in tag_os and tag_os.endswith(" · OS 77") and "Override" not in tag_os,
          label, "chg: decided row after Pick OS roller reads Testtotem · OS 77 (not Override)", tag_os)
    trk_os = F._py(ev(lua, "function(ns, k) local r = ns.loot.row(k) local dt, g = ns.ui.lootDecisionText(r) return { dt = dt, g = g } end", ns, k_boe))
    check(trk_os == {"dt": "OS roll · 77"}, label, "chg: loot tracker shows OS roll · 77", trk_os)

    # Change via Destination dropdown to a raid member who did not roll (Testfrost) -> reads Testfrost · MS, not Override
    click(popw(ns, "d1Change"))
    click(popw(ns, "chDestDD"))
    click(ev(lua, "function(ns) return ns.ui.K.menuItem('Testfrost') end", ns))
    click(popw(ns, "chSave"))
    tag_dd = text(popw(ns, "d1Tag"))
    check("Testfrost" in tag_dd and tag_dd.endswith(" · MS") and "Override" not in tag_dd,
          label, "chg: decided row after dropdown player reads Testfrost · MS (not Override)", tag_dd)
    trk_dd = F._py(ev(lua, "function(ns, k) local r = ns.loot.row(k) local dt, g = ns.ui.lootDecisionText(r) return { dt = dt, g = g } end", ns, k_boe))
    check(trk_dd == {"dt": "MS roll"}, label, "chg: loot tracker shows MS roll (not Override)", trk_dd)

    # Switch back to Testblade and Give item -> GiveMasterLoot targets Testblade -> after CHAT_MSG_LOOT, Change is hidden -> after LOOT_SLOT_CLEARED, item leaves popup
    click(popw(ns, "d1Change"))
    click(popw(ns, "chR2Pick"))
    click(popw(ns, "chSave"))
    check(text(popw(ns, "d1Give").label) == "Give to Testblade", label, "chg: Give back to Testblade")
    click(popw(ns, "d1Give"))
    given = F._py(lua.globals().E2E_GIVEN)
    check(len(given) == 1 and given[0]["slot"] == 1, label, "chg: Give calls GiveMasterLoot", given)
    lua.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: |cffa335ee|Hitem:%d:0:0:0|h[Arcanist Bindings]|h|r." % F.BINDINGS)
    check(popw(ns, "d1Change") is None or not shown(popw(ns, "d1Change")), label, "chg: Change hidden once item is given (looted)")
    lua.globals().E2E_FIRE("LOOT_SLOT_CLEARED", 1)
    check(text(popw(ns, "d1N")) == "[Dragon's Blood Cape]", label, "chg: cleared item leaves decided list", text(popw(ns, "d1N")))
    check(not errors(ns), label, "chg: zero UI errors", errors(ns))


def t_ml_frame_backdrop(label):
    """MasterLooterFrame polish adds an opaque dark child-frame backdrop above Blizzard's Bg and DIALOG strata when present, and is a no-op when absent."""
    # 1. Absent MasterLooterFrame: login and ADDON_LOADED succeed with no errors.
    lua0, ns0 = harness.new(label, strict=True)
    harness.login(lua0)
    lua0.globals().E2E_FIRE("ADDON_LOADED", "Blizzard_LootFrame")
    check(not errors(ns0), label, "ml frame absent: no errors", errors(ns0))

    # 2. Present MasterLooterFrame (initially hidden, MEDIUM strata, with Blizzard Bg on BACKGROUND -6 and a child button):
    #    HookScript("OnShow") + MasterLooterFrame_Show apply an unnamed mouse-transparent child backdrop at f's level
    #    (above f's own Bg regions, below child buttons at level + 1) and re-apply it on every show.
    lua, ns = harness.new(label, strict=True)
    lua.execute("""
      local f = CreateFrame("Frame", "MasterLooterFrame", UIParent)
      f:SetSize(180, 220)
      f:SetFrameStrata("MEDIUM")
      local blizzBg = f:CreateTexture(nil, "BACKGROUND", nil, -6)
      blizzBg:SetAllPoints(f)
      E2E_ML_BLIZZ_BG = blizzBg
      local btn = CreateFrame("Button", nil, f)
      btn:SetSize(120, 20)
      E2E_ML_BTN = btn
      f:Hide()
      E2E_ORIG_ONSHOW = 0
      f:SetScript("OnShow", function() E2E_ORIG_ONSHOW = E2E_ORIG_ONSHOW + 1 end)
      MasterLooterFrame_Show = function() MasterLooterFrame:Show() end
    """)
    harness.login(lua)
    res = list(ev(lua, """function()
      local f = MasterLooterFrame
      local btn = E2E_ML_BTN
      local beforeChildren, beforeRegions = f:GetNumChildren(), f:GetNumRegions()
      MasterLooterFrame_Show()
      local after1Children, after1Regions = f:GetNumChildren(), f:GetNumRegions()
      local bg
      for i = 1, f:GetNumChildren() do
        local c = select(i, f:GetChildren())
        if c ~= btn then bg = c end
      end
      local tex = bg and select(1, bg:GetRegions()) or nil
      local p1, rp1, x1, y1, p2, rp2, x2, y2
      if bg then
        p1, _, rp1, x1, y1 = bg:GetPoint(1)
        p2, _, rp2, x2, y2 = bg:GetPoint(2)
      end
      local colA = tex and tex._color and tex._color[4] or 0
      local bgName = bg and bg:GetName() or nil
      local bgMouse = bg and bg:IsMouseEnabled() or false
      local bgWheel = bg and bg:IsMouseWheelEnabled() or false
      local fLvl = f:GetFrameLevel()
      local bgLvl = bg and bg:GetFrameLevel() or -1
      local btnLvl = btn:GetFrameLevel()
      local bgStrata = bg and bg:GetFrameStrata() or ""

      -- Simulate a UI skin hiding/fading the backdrop, enabling mouse, changing level, and lowering strata.
      if bg then
        bg:Hide()
        bg:SetAlpha(0)
        bg:EnableMouse(true)
        bg:SetFrameLevel(btnLvl + 5)
      end
      if tex then
        tex:Hide()
        tex:SetAlpha(0)
      end
      f:SetFrameStrata("LOW")
      f:Hide()
      MasterLooterFrame_Show()
      local after2Children = f:GetNumChildren()
      local restoredShown = (bg and bg:IsShown() and tex and tex:IsShown()) and true or false
      local restoredAlpha = (bg and bg:GetAlpha() == 1 and tex and tex:GetAlpha() == 1) and true or false
      local restoredColA = tex and tex._color and tex._color[4] or 0
      local restoredMouse = bg and bg:IsMouseEnabled() or false
      local restoredBgLvl = bg and bg:GetFrameLevel() or -1
      return beforeChildren, after1Children, after2Children, beforeRegions, after1Regions,
             f:GetFrameStrata(), bgStrata, bgName == nil, bgMouse, bgWheel,
             fLvl, bgLvl, btnLvl, colA, E2E_ORIG_ONSHOW,
             p1, x1, y1, p2, x2, y2,
             restoredShown, restoredAlpha, restoredColA, restoredMouse, restoredBgLvl
    end"""))
    check(res[0] == 1 and res[1] == 2 and res[2] == 2, label, "ml frame creates exactly one child backdrop frame", res[:3])
    check(res[3] == 1 and res[4] == 1, label, "ml frame does not add texture regions directly onto MasterLooterFrame", res[3:5])
    check(res[5] == "DIALOG" and res[6] == "DIALOG", label, "ml frame and backdrop strata raised to DIALOG", res[5:7])
    check(res[7] is True, label, "ml frame backdrop child is unnamed", res[7])
    check(res[8] is False and res[9] is False, label, "ml frame backdrop is not mouse or wheel enabled", res[8:10])
    check(res[11] == res[10] and res[11] < res[12], label, "ml frame backdrop sits at parent level (above Blizzard Bg) and below child buttons", res[10:13])
    check(res[13] >= 0.95, label, "ml frame backdrop alpha high", res[13])
    check(res[14] == 2, label, "ml frame original OnShow preserved", res[14])
    check((res[15], res[16], res[17]) == ("TOPLEFT", 4, -4) and (res[18], res[19], res[20]) == ("BOTTOMRIGHT", -4, 4),
          label, "ml frame backdrop inset 4 px inside border", res[15:21])
    check(res[21] is True and res[22] is True and res[23] >= 0.95 and res[24] is False and res[25] == res[10],
          label, "ml frame backdrop restored on re-show after hide/fade/strata/level changes", res[21:26])
    check(not errors(ns), label, "ml frame present: no errors", errors(ns))

    # 3. Already-shown MasterLooterFrame loaded via ADDON_LOADED + SetTexture fallback when SetColorTexture is absent.
    lua2, ns2 = harness.new(label, strict=True)
    harness.login(lua2)
    res2 = list(ev(lua2, """function()
      local f = CreateFrame("Frame", "MasterLooterFrame", UIParent)
      f:SetSize(180, 220)
      f:SetFrameStrata("LOW")
      local origCreateFrame = CreateFrame
      CreateFrame = function(...)
        local fr = origCreateFrame(...)
        local origCreateTex = fr.CreateTexture
        fr.CreateTexture = function(self, ...)
          local t = origCreateTex(self, ...)
          t.SetColorTexture = false
          return t
        end
        return fr
      end
      f:Show()
      E2E_FIRE("ADDON_LOADED", "Blizzard_LootFrame")
      CreateFrame = origCreateFrame
      local bg = select(1, f:GetChildren())
      local tex = bg and select(1, bg:GetRegions()) or nil
      local va = 0
      if tex then _, _, _, va = tex:GetVertexColor() end
      return f:GetNumChildren(), f:GetFrameStrata(), tex and tex:GetTexture(), va or 0
    end"""))
    check(res2[0] == 1 and res2[1] == "DIALOG", label, "ml frame already-shown via ADDON_LOADED", res2[:2])
    check(res2[2] == "Interface\\Buttons\\WHITE8X8" and res2[3] >= 0.95, label, "ml frame SetTexture fallback", res2[2:])
    check(not errors(ns2), label, "ml frame fallback: no errors", errors(ns2))


def t_loot_table_columns(label):
    """Loot > This raid columns keep normal decisions on one line and give destinations room without starving items."""
    lua, ns = F.build(label, "ml-d2")
    # Inject rows with a two-digit rank roll ("Rank 10 roll · 100"), a single-digit rank roll ("Rank 2 roll · 81"),
    # a 15-character destination name, and a typical item name ("[Crystalline Cuffs]").
    ev(lua, """function(ns)
      local s = ns.loot.current()
      local t = s.startedAt + 120
      s.rows[#s.rows + 1] = { k = "c001", boss = "Golemagg", item = 19135, name = "Crystalline Cuffs", quality = 4,
        at = t, ed = t, decision = "rank-roll", rank = 2, tied = 2, roll = 81, wname = "Testchar Bright", method = "MS" }
      s.rows[#s.rows + 1] = { k = "c002", boss = "Ragnaros", item = 19136, name = "Crystalline Cuffs", quality = 4,
        at = t + 10, ed = t + 10, decision = "rank-roll", rank = 10, tied = 2, roll = 100, wname = "Testlongname", method = "MS" }
      ns.ui.show("loot", { tab = "raid" })
    end""", ns)
    # Newest first: r1 is c002 ("Rank 10 roll · 100"), r2 is c001 ("Rank 2 roll · 81").
    for idx, want_m, want_w in ((1, "Rank 10 roll · 100", "Testlongname"), (2, "Rank 2 roll · 81", "Testchar Bright")):
        m = body(ns, "r%dM" % idx)
        w = body(ns, "r%dWN" % idx)
        it = body(ns, "r%dItN" % idx)
        check(text(m) == want_m, label, "loot col decision text %d" % idx, text(m))
        check(not m.GetWordWrap(m) and lines(lua, m) == 1 and not m.IsTruncated(m),
              label, "loot col decision single line uncut %d" % idx, text(m), m._w, m.GetStringWidth(m))
        check(text(w) == want_w and not w.IsTruncated(w),
              label, "loot col destination uncut %d" % idx, text(w), w._w, w.GetStringWidth(w))
        check(text(it) == "[Crystalline Cuffs]" and not it.IsTruncated(it),
              label, "loot col item uncut %d" % idx, text(it), it._w, it.GetStringWidth(it))
        # Adjacent cells on the row do not overlap horizontally.
        row_rects = [rect(lua, body(ns, "r%d%s" % (idx, s))) for s in ("T", "B", "ItN", "WN", "M")]
        row_rects.append(rect(lua, body(ns, "r%dS" % idx).bg))
        row_rects.append(rect(lua, body(ns, "r%dE" % idx)))
        for j in range(len(row_rects) - 1):
            check(row_rects[j][0] + row_rects[j][2] <= row_rects[j + 1][0] + 0.5,
                  label, "loot col %d..%d no overlap on row %d" % (j, j + 1, idx), row_rects[j], row_rects[j + 1])
    check(not text_problems(lua, ns), label, "loot col text_problems", text_problems(lua, ns))


def bagw(ns, k):
    return ns.ui.bagPopup and ns.ui.bagPopup.c.w[k]


def t_ml_bag_loot_popup_and_dialog(label):
    """End-to-end UI & layout test for corpse Loot-to-me/Loot-all-to-me, In-Bag Decide/Ready-to-trade dialog, /cmd loot, and Loot tab banner + pills."""
    lua, ns = F.build(label, "ml-e")
    ev(lua, """function()
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
    end""")

    # 1. Corpse popup geometry: Loot all to me in title bar, Loot to me on active item & queued rows, zero overlaps & zero text_problems
    pop = ns.ui.popup
    pr = rect(lua, pop)
    check(shown(pop) and abs(pr[2] - 500) < 1, label, "bag-ui corpse popup 500px", pr)
    r_title = rect(lua, popw(ns, "title"))
    r_lall = rect(lua, popw(ns, "lootAll"))
    r_close = rect(lua, popw(ns, "close"))
    check(text(popw(ns, "lootAll").label) == "Loot all to me", label, "bag-ui lootAll label")
    check(r_title[0] + r_title[2] <= r_lall[0] - 4, label, "bag-ui title left of lootAll", r_title, r_lall)
    check(r_lall[0] + r_lall[2] <= r_close[0] - 4, label, "bag-ui lootAll left of X close", r_lall, r_close)
    check(not rects_overlap(r_title, r_lall) and not rects_overlap(r_lall, r_close), label, "bag-ui title bar no overlap")

    r_itn = rect(lua, popw(ns, "itN"))
    r_itb = rect(lua, popw(ns, "itBind"))
    r_lself = rect(lua, popw(ns, "lootSelf"))
    r_msos = rect(lua, popw(ns, "msos"))
    r_bank = rect(lua, popw(ns, "bank"))
    r_de = rect(lua, popw(ns, "de"))
    r_trk = rect(lua, popw(ns, "tracker"))
    check(text(popw(ns, "lootSelf").label) == "Loot to me", label, "bag-ui active lootSelf label")
    check(r_itn[0] + r_itn[2] <= r_lself[0] - 4 and not rects_overlap(r_itn, r_lself) and not rects_overlap(r_itb, r_lself),
          label, "bag-ui active lootSelf clean on header row", r_itn, r_lself)
    for nm, rr in (("msos", r_msos), ("bank", r_bank), ("de", r_de), ("tracker", r_trk)):
        check(r_lself[1] + r_lself[3] < rr[1] and not rects_overlap(r_lself, rr),
              label, "bag-ui lootSelf away from " + nm, r_lself, rr)

    for qi in (1, 2):
        r_qn = rect(lua, popw(ns, "q%dN" % qi))
        r_qt = rect(lua, popw(ns, "q%dTag" % qi))
        r_ql = rect(lua, popw(ns, "q%dLootSelf" % qi))
        r_qo = rect(lua, popw(ns, "q%dOpen" % qi))
        check(text(popw(ns, "q%dLootSelf" % qi).label) == "Loot to me", label, "bag-ui q%dLootSelf label" % qi)
        check(not rects_overlap(r_qn, r_qt) and not rects_overlap(r_qt, r_ql) and not rects_overlap(r_ql, r_qo),
              label, "bag-ui q%d row no overlap" % qi, r_qn, r_qt, r_ql, r_qo)
        check(r_qt[0] + r_qt[2] <= r_ql[0] - 4 and r_ql[0] + r_ql[2] <= r_qo[0] - 4,
              label, "bag-ui q%d clean gaps" % qi, r_qt, r_ql, r_qo)
    check(not text_problems(lua, ns), label, "bag-ui corpse popup text_problems", text_problems(lua, ns))

    # Click single "Loot to me" on queued item 1 (Sulfuras), then "Loot all to me" for remaining 2 items
    click(popw(ns, "q1LootSelf"))
    check(ev(lua, "function(ns) return ns.loot.bagCounts().pending end", ns) == 1, label, "bag-ui q1LootSelf moved 1 item")
    click(popw(ns, "lootAll"))
    check(ev(lua, "function(ns) return ns.loot.bagCounts().pending end", ns) == 3, label, "bag-ui lootAll moved remaining items")
    lua.globals().E2E_FIRE("LOOT_CLOSED")

    # 2. Reopen via slash command "/ga loot" (same handler as /bfr loot in production)
    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot') end")
    bp = ns.ui.bagPopup
    check(bp is not None and shown(bp), label, "bag-ui slash loot opens bagPopup")
    check(text(bagw(ns, "tabDecide")) == "Decide · 3" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0",
          label, "bag-ui live tab counts", text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    # Active item is Sulfuras (BoP): shows "In your bags · 2h 0m left to trade"
    check("In your bags · 2h 0m left to trade" == text(bagw(ns, "bagBadge").label),
          label, "bag-ui BoP 2h countdown badge", text(bagw(ns, "bagBadge").label))
    check(text(bagw(ns, "alsoSec")) == "ALSO IN YOUR BAGS", label, "bag-ui Also in your bags section")
    check(not text_problems(lua, ns), label, "bag-ui Decide tab (BoP) text_problems", text_problems(lua, ns))

    # Open the BoE item (Arcanist Bindings, q2 -> bq2Open): badge shows "In your bags" WITHOUT 2h timer
    boe_idx = 2 if "Bindings" in text(bagw(ns, "bq2N")) else 1
    click(bagw(ns, "bq%dOpen" % boe_idx))
    check(text(bagw(ns, "bagBadge").label) == "In your bags",
          label, "bag-ui non-BoP item omits 2h timer", text(bagw(ns, "bagBadge").label))
    check(not text_problems(lua, ns), label, "bag-ui Decide tab (BoE) text_problems", text_problems(lua, ns))

    # Decide BoE item via Bank button in In-Bag dialog -> moves to Ready to trade (Testtide)
    click(bagw(ns, "bank"))
    check(text(bagw(ns, "tabDecide")) == "Decide · 2" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "bag-ui Bank decision updates tab counts", text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(bagw(ns, "bd1Chip") is not None and text(bagw(ns, "bd1Chip").label) == "Ready to trade",
          label, "bag-ui decided item shows Ready to trade indicator under Also in your bags")
    check(not text_problems(lua, ns), label, "bag-ui Decide tab with decided row text_problems", text_problems(lua, ns))

    # 3. Main Loot > This raid tab: thin banner + "Open loot queue" button + "In your bags" / "Ready to trade" status pills
    ns.ui.hideBagQueue()
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(shown(body(ns, "bagBanner")), label, "bag-ui Loot tab banner shown")
    btxt = text(body(ns, "bagBannerText"))
    check(btxt == "3 items in your bags · 2 to decide · 1 ready to trade · or type /ga loot",
          label, "bag-ui Loot tab banner text", btxt)
    check(text(body(ns, "bagBannerBtn").label) == "Open loot queue", label, "bag-ui Open loot queue button")
    # Banner does not overlap its own button or the Recording chip below
    r_btxt = rect(lua, body(ns, "bagBannerText"))
    r_bbtn = rect(lua, body(ns, "bagBannerBtn"))
    r_rec = rect(lua, body(ns, "rec").bg)
    check(r_btxt[0] + r_btxt[2] <= r_bbtn[0] - 4 and not rects_overlap(r_btxt, r_bbtn),
          label, "bag-ui banner text left of Open loot queue button", r_btxt, r_bbtn)
    check(rect(lua, body(ns, "bagBanner").bg)[1] + rect(lua, body(ns, "bagBanner").bg)[3] <= r_rec[1] - 4,
          label, "bag-ui banner sits cleanly above Recording row")
    # Check status pills on Loot > This raid rows
    pills = [text(body(ns, "r%dS" % i).label) for i in range(1, 4) if body(ns, "r%dS" % i) is not None and shown(body(ns, "r%dS" % i))]
    check("In your bags" in pills and "Ready to trade" in pills,
          label, "bag-ui Loot table shows In your bags and Ready to trade pills", pills)
    check(not text_problems(lua, ns), label, "bag-ui Loot tab with banner + pills text_problems", text_problems(lua, ns))

    # Clicking "Open loot queue" opens Decide tab when pending > 0
    click(body(ns, "bagBannerBtn"))
    check(shown(bp) and bagw(ns, "tabDecideBar") is not None and shown(bagw(ns, "tabDecideBar")),
          label, "bag-ui Open loot queue opens Decide tab when items need deciding")

    # Decide remaining 2 items: Sulfuras (council -> Testaxe) and Cape (rank-roll -> Testaxe)
    ev(lua, """function(ns)
      for _, e in ipairs(ns.loot.bagQueue("pending")) do
        if e.itemId == 17182 then
          ns.ml.council(e.rowKey, "Testaxe")
        elseif e.itemId == 17107 then
          ns.ml.record(e.rowKey, { decision = "rank-roll", name = "Testaxe", rank = 1, copy = 1, tied = 1 })
        end
      end
      ns.ui.drawBagQueue()
      ns.ui.redraw()
    end""", ns)
    # With pending == 0 and decided == 3, clicking "Open loot queue" opens Ready to trade tab directly!
    ns.ui.hideBagQueue()
    click(body(ns, "bagBannerBtn"))
    check(shown(bp) and bagw(ns, "tabTradeBar") is not None and shown(bagw(ns, "tabTradeBar")),
          label, "bag-ui Open loot queue opens Ready to trade when pending == 0")

    # 4. Ready to trade tab UI: grouping, Bank tag, out-of-range vs in-range, auto-slot confirmation, layout check
    ev(lua, """function(ns)
      E2E_IN_RANGE = {}
      E2E_INITIATED = {}
      CheckInteractDistance = function(unit, idx) return idx == 2 and E2E_IN_RANGE[unit] == true end
      InitiateTrade = function(unit) E2E_INITIATED[#E2E_INITIATED + 1] = unit end
      local uAxe = ns.loot.groupUnitFor("Testaxe")
      if uAxe then E2E_IN_RANGE[uAxe] = true end
      -- Testtide stays out of range!
      ns.ui.drawBagQueue()
    end""", ns)
    # Group 1 = Testtide (Bank, out of range) or Testaxe (2 items, in range) depending on order of decision
    g_names = [text(bagw(ns, "tr%dName" % i)) for i in (1, 2)]
    check(set(g_names) == {"Testtide", "Testaxe"}, label, "bag-ui Ready to trade grouped recipients", g_names)
    tide_i = 1 if g_names[0] == "Testtide" else 2
    axe_i = 2 if tide_i == 1 else 1
    check(bagw(ns, "tr%dBankTag" % tide_i) is not None and text(bagw(ns, "tr%dBankTag" % tide_i).label) == "Bank",
          label, "bag-ui Bank destination tag shown")
    tide_btn = bagw(ns, "tr%dBtn" % tide_i)
    axe_btn = bagw(ns, "tr%dBtn" % axe_i)
    check(not tide_btn.IsEnabled(tide_btn) and text(bagw(ns, "tr%dSt" % tide_i)) == "Out of range · move closer to trade",
          label, "bag-ui out-of-range disables Trade and shows muted text", text(bagw(ns, "tr%dSt" % tide_i)))
    check(axe_btn.IsEnabled(axe_btn), label, "bag-ui in-range enables Trade")
    check(bagw(ns, "tr%dI2N" % axe_i) is not None and shown(bagw(ns, "tr%dI2N" % axe_i)),
          label, "bag-ui Testaxe card groups both items")
    check(not text_problems(lua, ns), label, "bag-ui Ready to trade tab text_problems", text_problems(lua, ns))
    # Verify non-overlap on out-of-range card header (name, BankTag, status text, Trade button)
    r_tn = rect(lua, bagw(ns, "tr%dName" % tide_i))
    r_tb = rect(lua, bagw(ns, "tr%dBankTag" % tide_i).bg)
    r_ts = rect(lua, bagw(ns, "tr%dSt" % tide_i))
    r_tbtn = rect(lua, tide_btn)
    check(not rects_overlap(r_tn, r_tb) and not rects_overlap(r_tb, r_ts) and not rects_overlap(r_ts, r_tbtn),
          label, "bag-ui out-of-range card header no overlap", r_tn, r_tb, r_ts, r_tbtn)

    # Click Trade for Testaxe, then fire TRADE_SHOW to verify confirmation banner + layout
    click(axe_btn)
    check(len(F._py(lua.globals().E2E_INITIATED)) == 1, label, "bag-ui Trade click calls InitiateTrade")
    ev(lua, """function()
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 17182, hyperlink = "|cffff8000|Hitem:17182::::::::60:::::|h[Sulfuras, Hand of Ragnaros]|h|r", stackCount = 1, isLocked = false },
          [2] = { itemID = 17107, hyperlink = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r", stackCount = 1, isLocked = false },
        },
      }
      E2E_TRADE_SLOTS = {}
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
        PickupContainerItem = function(b, s) E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s] end,
      }
      GetTradePlayerItemLink = function(s) return E2E_TRADE_SLOTS[s] end
      ClickTradeButton = function(s) if E2E_CURSOR then E2E_TRADE_SLOTS[s] = E2E_CURSOR.hyperlink E2E_CURSOR = nil end end
      CursorHasItem = function() return E2E_CURSOR ~= nil end
      ClearCursor = function() E2E_CURSOR = nil end
      local origUnitName = UnitName
      UnitName = function(u) if u == "npc" then return "Testaxe" end return origUnitName(u) end
      E2E_FIRE("TRADE_SHOW")
    end""")
    check(bagw(ns, "trConfirm") is not None and "Auto-placed 2 items in Trade · click Trade in WoW to finish" in text(bagw(ns, "trConfirm").label),
          label, "bag-ui auto-slot confirmation banner shown", bagw(ns, "trConfirm") and text(bagw(ns, "trConfirm").label))
    check(not text_problems(lua, ns), label, "bag-ui Ready to trade with confirmation text_problems", text_problems(lua, ns))

    # Complete trade -> Testaxe cleared; only 1 item left (Testtide) -> singular banner on Loot tab!
    lua.globals().E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
    lua.globals().E2E_FIRE("TRADE_CLOSED")
    ns.ui.redraw()
    check(text(bagw(ns, "tabTrade")) == "Ready to trade · 1", label, "bag-ui completed trade drops count to 1", text(bagw(ns, "tabTrade")))
    check(bagw(ns, "tr1I1Done") is None, label, "bag-ui Mark traded button removed in favor of dynamic detection")
    check(text(body(ns, "bagBannerText")) == "1 item in your bags · 0 to decide · 1 ready to trade · or type /ga loot",
          label, "bag-ui singular banner text", text(body(ns, "bagBannerText")))
    # Dynamic bag-removal detection clears the remaining item, auto-closes the empty bag dialog and hides the Loot tab banner
    ev(lua, """function()
      E2E_BAGS[0][3] = { itemID = 16799, hyperlink = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r", stackCount = 1, isLocked = false }
      E2E_FIRE("BAG_UPDATE_DELAYED")
      E2E_BAGS[0][3] = nil
      E2E_FIRE("BAG_UPDATE_DELAYED")
    end""")
    ns.ui.redraw()
    check(not shown(bp) and ev(lua, "function(ns) return ns.loot.bagCounts().total end", ns) == 0,
          label, "bag-ui dynamic bag removal clears last item and auto-closes empty dialog")
    check(body(ns, "bagBanner") is None or not shown(body(ns, "bagBanner")), label, "bag-ui banner hidden when queue empty")

    # BoP expired badge check ("Trade window expired")
    ev(lua, """function(ns)
      ns.ui.hideBagQueue()
      E2E_LOOT = { { item = 17107, name = "Dragon's Blood Cape", quality = 4, icon = 133767 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      E2E_ADVANCE(7260)
      ns.ui.showBagQueue("decide")
    end""", ns)
    check(text(bagw(ns, "bagBadge").label) == "Trade window expired",
          label, "bag-ui expired BoP badge", text(bagw(ns, "bagBadge").label))
    check(not text_problems(lua, ns), label, "bag-ui expired BoP text_problems", text_problems(lua, ns))
    check(not errors(ns), label, "bag-ui zero errors", errors(ns))


def t_ml_bag_loot_auto_open_and_space_winner(label):
    """Auto-open /cmd loot on LOOT_CLOSED with unresolved items (and not when 0), auto-switch Decide -> Ready to trade
    when Decide hits 0, space-named winner across direct award / roll / Bank / Disenchant, and corpse-popup race."""
    lua, ns = F.build(label, "ml-e")
    ev(lua, """function(ns)
      E2E_NAME = "Testml"
      E2E_RAID = {
        { "Testml", "PRIEST", E2E_GUID, 2, true },
        { "Testwinner Two", "WARRIOR", "Player-4395-00000021", 0, false },
        { "Testml Two", "ROGUE", "Player-4395-00000023", 0, false },
        { "Testbank Two", "SHAMAN", "Player-4395-00000024", 0, false },
        { "Testench Two", "WARLOCK", "Player-4395-00000025", 0, false },
      }
      local db = ns.db()
      db.settings.banker = "Testbank Two"
      db.settings.enchanter = "Testench Two"
      E2E_IN_RANGE = { raid2 = true, raid3 = true, raid4 = true, raid5 = true }
      CheckInteractDistance = function(unit, idx) return idx == 2 and E2E_IN_RANGE[unit] == true end
      InitiateTrade = function(unit) E2E_INITIATED = E2E_INITIATED or {} E2E_INITIATED[#E2E_INITIATED + 1] = unit end
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
    end""", ns)

    # 1. LOOT_CLOSED with NO unresolved held items must NOT pop open bagPopup
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    check(ns.ui.bagPopup is None or not shown(ns.ui.bagPopup),
          label, "auto-open: LOOT_CLOSED with 0 held items does not open bagPopup")

    # 2. Loot to me -> LOOT_CLOSED -> bagPopup automatically opens on Decide with the held item (0 text_problems)
    ev(lua, """function()
      E2E_LOOT = { { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    click(popw(ns, "lootSelf"))
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    bp = ns.ui.bagPopup
    check(bp is not None and shown(bp), label, "auto-open: LOOT_CLOSED with 1 unresolved item opens bagPopup")
    check(shown(bagw(ns, "tabDecideBar")) and text(bagw(ns, "tabDecide")) == "Decide · 1",
          label, "auto-open: opens on Decide tab with count 1", text(bagw(ns, "tabDecide")))
    check(not text_problems(lua, ns), label, "auto-open Decide tab text_problems", text_problems(lua, ns))

    # 3. Council / direct award to space-named winner ("Testwinner Two") -> Decide hits 0 -> auto-switches to Ready to trade!
    ev(lua, """function(ns)
      local k = ns.loot.bagQueue("pending")[1].rowKey
      ns.ui.councilPick = ns.ui.councilPick or {}
      ns.ui.councilPick[k] = "Testwinner Two"
      ns.ui.drawBagQueue()
    end""", ns)
    click(bagw(ns, "councilRec"))
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")),
          label, "space-winner council: auto-switches to Ready to trade when Decide hits 0")
    check(text(bagw(ns, "tabDecide")) == "Decide · 0" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "space-winner council: tab counts 0 / 1", text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testwinner Two" and shown(bagw(ns, "tr1Btn")) and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "space-winner council: Trade button visible and enabled for Testwinner Two", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "space-winner council Ready to trade text_problems", text_problems(lua, ns))

    def clear_decided():
        ev(lua, "function(ns) for _, e in ipairs(ns.loot.bagQueue('decided')) do ns.loot.markBagTraded(e.id, 'test') end end", ns)

    # Clear first item, then test MS/OS roll winner with space in name -> auto-switches to Ready to trade!
    check(bagw(ns, "tr1I1Done") is None, label, "space-winner council: no Mark traded button rendered")
    clear_decided()
    ns.ui.hideBagQueue()
    ev(lua, """function()
      E2E_LOOT = { { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    click(popw(ns, "lootAll"))
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    check(shown(bp) and shown(bagw(ns, "tabDecideBar")), label, "roll-winner: auto-opens on Decide after Loot all to me")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testwinner Two rolls 94 (1-100)")
    lua.globals().E2E_ADVANCE(31)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "roll-winner: auto-switches to Ready to trade · 1 when roll finishes", text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testwinner Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "roll-winner: Trade button shown for Testwinner Two", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "roll-winner Ready to trade text_problems", text_problems(lua, ns))

    # Clear, then test Bank (space-named banker) -> auto-switches to Ready to trade!
    clear_decided()
    ns.ui.hideBagQueue()
    ev(lua, """function()
      E2E_LOOT = { { item = 16799, name = "Arcanist Bindings", quality = 4, icon = 132609 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    click(popw(ns, "lootSelf"))
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    click(bagw(ns, "bank"))
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tr1Name")) == "Testbank Two"
          and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "bank space-named: auto-switches to Ready to trade with Trade button", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "bank space-named Ready to trade text_problems", text_problems(lua, ns))

    # Clear, then test Disenchant (space-named enchanter) -> auto-switches to Ready to trade!
    clear_decided()
    ns.ui.hideBagQueue()
    ev(lua, """function()
      E2E_LOOT = { { item = 18842, name = "Staff of Dominance", quality = 4, icon = 133044 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    click(popw(ns, "lootSelf"))
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    click(bagw(ns, "de"))
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tr1Name")) == "Testench Two"
          and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "disenchant space-named: auto-switches to Ready to trade with Trade button", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "disenchant space-named Ready to trade text_problems", text_problems(lua, ns))

    # 4. If bagPopup is closed when a held item is decided (e.g. via Edit panel or finished roll), it opens on Ready to trade!
    clear_decided()
    ns.ui.hideBagQueue()
    ev(lua, """function(ns)
      E2E_LOOT = { { item = 19138, name = "Band of Sulfuras", quality = 4, icon = 133345 } }
      E2E_FIRE("LOOT_OPENED")
      ns.loot.lootToSelf(1)
      E2E_FIRE("LOOT_CLOSED")
      ns.ui.hideBagQueue()
      -- Decide via direct edit to "Testml Two" (shares first word with ML "Testml") while bagPopup is hidden
      local k = ns.loot.bagQueue("pending")[1].rowKey
      ns.loot.edit(k, { wname = "Testml Two" })
    end""", ns)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "closed-dialog decision: Ready to trade opens immediately without typing /cmd loot", text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testml Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "closed-dialog decision: recipient sharing ML first word shows Trade button", text(bagw(ns, "tr1Name")))
    # Closing and reopening via /cmd loot opens directly on Ready to trade when Decide == 0 and Ready to trade > 0
    ns.ui.hideBagQueue()
    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot') end")
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")),
          label, "reopen via slash loot opens on Ready to trade when Decide == 0 and Ready to trade > 0")
    # Clear before next subtest
    clear_decided()
    ns.ui.hideBagQueue()

    # 5. Root-cause UI regression: ML clicks Loot to me on corpse popup (async GiveMasterLoot), immediately picks
    # "Testwinner Two" while corpse popup is still open, then LOOT_CLOSED + CHAT_MSG_LOOT arrives -> Ready to trade · 1 opens!
    ev(lua, """function(ns)
      GiveMasterLoot = function(slot, i) E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i } end
      E2E_LOOT = { { item = 17182, name = "Sulfuras, Hand of Ragnaros", quality = 5, icon = 133053 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, """function(ns)
      local k = ns.loot.slotRow(1)
      ns.ui.councilPick = ns.ui.councilPick or {}
      ns.ui.councilPick[k] = "Testwinner Two"
      ns.ui.drawPopup()
    end""", ns)
    click(popw(ns, "councilRec"))
    ev(lua, """function()
      E2E_FIRE("LOOT_CLOSED")
      E2E_FIRE("CHAT_MSG_LOOT", "You receive loot: " .. GetLootSlotLink(1) .. ".")
    end""")
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "root-cause UI: corpse popup lootToSelf + immediate winner choice opens Ready to trade · 1", text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testwinner Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "root-cause UI: Trade button visible for Testwinner Two", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "root-cause UI text_problems", text_problems(lua, ns))

    # 6. Closing a mob loot window WITHOUT clicking Loot to me / Loot all to me must NOT auto-open bagPopup
    # even when the corpse popup was open and an earlier item sits in Ready to trade.
    ns.ui.hideBagQueue()
    ev(lua, """function()
      E2E_LOOT = { { item = 18842, name = "Staff of Dominance", quality = 4, icon = 133044 } }
      E2E_FIRE("LOOT_OPENED")
      E2E_FIRE("LOOT_CLOSED")
    end""")
    check(not shown(bp), label, "auto-open: LOOT_CLOSED without clicking Loot to me / Loot all to me keeps bagPopup closed")

    # 7. Dialog strata & frame levels: RollPrompt sits above BagLootFrame and LootPopup without interleaving
    clear_decided()
    ev(lua, """function()
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
      E2E_LOOT = { { item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506 } }
      E2E_FIRE("LOOT_OPENED")
    end""")
    click(popw(ns, "lootSelf"))
    lua.globals().E2E_FIRE("LOOT_CLOSED")
    click(bagw(ns, "msos"))
    rp = ns.ui.rollPrompt
    check(shown(bp) and rp is not None and shown(rp), label, "strata: bagPopup and rollPrompt both shown")
    check(rp.GetFrameStrata(rp) == "FULLSCREEN_DIALOG" and bp.GetFrameStrata(bp) == "DIALOG"
          and ns.ui.popup.GetFrameStrata(ns.ui.popup) == "DIALOG"
          and bp.GetFrameLevel(bp) > ns.ui.popup.GetFrameLevel(ns.ui.popup),
          label, "strata: rollPrompt renders above bagPopup and loot popup without interleaving",
          rp.GetFrameStrata(rp), bp.GetFrameStrata(bp), bp.GetFrameLevel(bp), ns.ui.popup.GetFrameLevel(ns.ui.popup))

    # 8. Docking beside TradeFrame: bagPopup docks to TradeFrame TOPRIGHT (+16) on TRADE_SHOW and restores on TRADE_CLOSED
    ev(lua, """function(ns)
      local tf = CreateFrame("Frame", "TradeFrame", UIParent)
      tf:SetSize(344, 440)
      tf:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 16, -116)
      tf:Show()
      TradeFrame = tf
      E2E_FIRE("TRADE_SHOW")
    end""", ns)
    r_tf = rect(lua, lua.globals().TradeFrame)
    r_bp = rect(lua, bp)
    check(not rects_overlap(r_tf, r_bp) and r_bp[0] >= r_tf[2] + 15,
          label, "trade dock: bagPopup docks to right of TradeFrame without overlapping", r_tf, r_bp)
    ev(lua, """function()
      TradeFrame:Hide()
      E2E_FIRE("TRADE_CLOSED")
      TradeFrame = nil
    end""")
    pt_after = ev(lua, "function(ns) return (ns.ui.bagPopup:GetPoint(1)) end", ns)
    check(pt_after == "CENTER", label, "trade dock: bagPopup restores prior position after TRADE_CLOSED", pt_after)

    # 9. Completing trade of the last item via loot.onChange auto-closes bagPopup; manual /cmd loot when empty still opens it
    ev(lua, """function(ns)
      local k = ns.loot.bagQueue("pending")[1].rowKey
      ns.ml.record(k, { decision = "ms-roll", name = "Testwinner Two", roll = 99 })
      E2E_BAGS = { [0] = { [1] = { itemID = 19137, hyperlink = "|cffa335ee|Hitem:19137::::::::60:::::|h[Onslaught Girdle]|h|r", stackCount = 1, isLocked = false } } }
      E2E_TRADE_SLOTS, E2E_CURSOR = {}, nil
      C_Container = {
        GetContainerNumSlots = function(b) return b == 0 and 16 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink end,
        PickupContainerItem = function(b, s) E2E_CURSOR = E2E_BAGS[b] and E2E_BAGS[b][s] end,
      }
      GetTradePlayerItemLink = function(s) return E2E_TRADE_SLOTS[s] end
      ClickTradeButton = function(s) if E2E_CURSOR then E2E_TRADE_SLOTS[s] = E2E_CURSOR.hyperlink E2E_CURSOR = nil end end
      CursorHasItem = function() return E2E_CURSOR ~= nil end
      ClearCursor = function() E2E_CURSOR = nil end
      local origUN = UnitName
      UnitName = function(u) if u == "npc" then return "Testwinner Two" end return origUN(u) end
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("UI_INFO_MESSAGE", 1, "Trade complete.")
      E2E_FIRE("TRADE_CLOSED")
      UnitName = origUN
    end""", ns)
    check(not shown(bp), label, "auto-close: completing trade of last item via loot.onChange hides bagPopup")
    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot') end")
    check(shown(bp), label, "auto-close: manual /cmd loot still opens empty bagPopup")
    check(not errors(ns), label, "auto-open and space-winner zero errors", errors(ns))


def t_ml_bag_msos_award_and_recipe(label):
    """Regression UI test for Issue A (2-person MS/OS auto-resolve + surname mismatch, Award button on rolled rows,
    Direct award and Bank on non-BoP moving to Ready to trade with Trade button) and Issue B (recipe/pattern MS/OS
    rolls both in bags and on corpse, plus clear busy feedback instead of silent no-op)."""
    # 1. Pure 2-person group (both with spaces in names, surname mismatch between UnitName and GetRaidRosterInfo):
    # [Chasm Walkers] (BoP) looted to self -> corpse closes -> /cmd loot opens -> Start MS/OS -> both roll (67 vs 10)
    # -> resolves IMMEDIATELY, moves to Ready to trade · 1, switches to Ready to trade tab with enabled Trade button.
    lua, ns = F.build(label, "ml-e")
    ev(lua, """function(ns)
      E2E_NAME = "Testml"
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
      }
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 } -- BoP
      E2E_ITEMS[13495] = { "Recipe: Flask of Titans", 4, 134939, 0 } -- Does not bind (recipe)
      E2E_ITEMS[21371] = { "Pattern: Core Bag", 4, 134939, 0 } -- Does not bind (pattern)
      local db = ns.db()
      db.settings.banker = "Testbank Two"
      db.settings.enchanter = "Testml One"
      E2E_FIRE("START_LOOT_ROLL", 1, 150000) -- 2:30 client roll timer (1:15 halved)
      E2E_IN_RANGE = { raid2 = true }
      CheckInteractDistance = function(u, idx) return idx == 2 and E2E_IN_RANGE[u] == true end
      InitiateTrade = function(u) E2E_INITIATED = E2E_INITIATED or {} E2E_INITIATED[#E2E_INITIATED + 1] = u end
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    bp = ns.ui.bagPopup
    check(bp is not None and shown(bp) and shown(bagw(ns, "tabDecideBar"))
          and text(bagw(ns, "tabDecide")) == "Decide · 1" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0",
          label, "A-repro: auto-opens on Decide · 1", text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "itN")) == "[Chasm Walkers]" and text(bagw(ns, "itBind")) == "Binds when picked up",
          label, "A-repro: Chasm Walkers BoP header")
    # BoP item intentionally disables Bank (cannot bank BoP) while Disenchant and Start MS/OS are enabled
    check(not bagw(ns, "bank").IsEnabled(bagw(ns, "bank")) and bagw(ns, "de").IsEnabled(bagw(ns, "de"))
          and bagw(ns, "msos").IsEnabled(bagw(ns, "msos")),
          label, "A-repro: BoP disables Bank, keeps Disenchant and Start MS/OS enabled")
    check(not text_problems(lua, ns), label, "A-repro Decide text_problems", text_problems(lua, ns))
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    # Resolves immediately without waiting 1:15 -> switches straight to Ready to trade · 1!
    check(shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabDecide")) == "Decide · 0"
          and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "A-repro: 2-person MS/OS resolves immediately and switches to Ready to trade · 1",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testbank Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "A-repro: Ready to trade shows Testbank Two with enabled Trade button", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "A-repro Ready to trade text_problems", text_problems(lua, ns))
    def clear_decided():
        ev(lua, "function(ns) for _, e in ipairs(ns.loot.bagQueue('decided')) do ns.loot.markBagTraded(e.id, 'test') end end", ns)
    clear_decided()
    ns.ui.hideBagQueue()

    # 2. Open MS/OS roll with 3rd online raider waiting: Award button shown on rolled rows, busy feedback on recipe,
    # awarding top roller moves Chasm Walkers to Ready to trade AND unblocks Start MS/OS roll on the Recipe!
    ev(lua, """function(ns)
      E2E_NAME = "Testml One"
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
        { "Testafk Three", "MAGE", "Player-4395-00000032", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = {
        { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 },
        { item = 13495, name = "Recipe: Flask of Titans", quality = 4, icon = 134939 },
      }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootAll"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    check(text(bagw(ns, "tabDecide")) == "Decide · 2", label, "A+B: Decide · 2 with boots + recipe")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    # Prompt stays open (Testafk Three waiting), Award buttons visible on rolled rows with zero overlap & 0 text_problems
    check(shown(bagw(ns, "pr1Award")) and text(bagw(ns, "pr1Award").label) == "Award"
          and bagw(ns, "pr1Award").IsEnabled(bagw(ns, "pr1Award")),
          label, "A-award: Award button shown on top rolled row")
    check(text(bagw(ns, "pr11N")) == "Testbank Two" and text(bagw(ns, "pr1S").label) == "MS 67",
          label, "A-award: top roller Testbank Two MS 67")
    r_nm = rect(lua, bagw(ns, "pr11N"))
    r_ch = rect(lua, bagw(ns, "pr1S").bg)
    r_aw = rect(lua, bagw(ns, "pr1Award"))
    check(not rects_overlap(r_nm, r_ch) and not rects_overlap(r_ch, r_aw) and r_ch[0] + r_ch[2] <= r_aw[0] - 4,
          label, "A-award: row name, chip, and Award button do not overlap", r_nm, r_ch, r_aw)
    check(not text_problems(lua, ns), label, "A-award open round text_problems", text_problems(lua, ns))

    # Switch to Recipe while Chasm Walkers prompt is still open -> Start MS/OS clearly explains why it is blocked
    click(bagw(ns, "bq1Open"))
    check(text(bagw(ns, "itN")) == "[Recipe: Flask of Titans]", label, "B-busy: recipe selected")
    check(text(bagw(ns, "bagBadge").label) == "In your bags", label, "B-recipe: no 2h BoP timer on non-BoP recipe",
          text(bagw(ns, "bagBadge").label))
    check(bagw(ns, "bank").IsEnabled(bagw(ns, "bank")),
          label, "B-recipe: Bank · give to Testbank Two IS ENABLED on non-BoP recipe in bags with corpse closed")
    check(not bagw(ns, "msos").IsEnabled(bagw(ns, "msos"))
          and "Another roll is open on [Chasm Walkers]" in text(bagw(ns, "msosSub")),
          label, "B-busy: Start MS/OS disabled with clear reason instead of silent no-op", text(bagw(ns, "msosSub")))
    check(not text_problems(lua, ns), label, "B-busy recipe view text_problems", text_problems(lua, ns))

    # Switch back to Chasm Walkers and click Award on Testbank Two -> moves to Ready to trade, unblocks recipe!
    click(bagw(ns, "bq1Open"))
    click(bagw(ns, "pr1Award"))
    check(text(bagw(ns, "tabDecide")) == "Decide · 1" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "A-award: Award moves Chasm Walkers to Ready to trade · 1",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "itN")) == "[Recipe: Flask of Titans]"
          and bagw(ns, "msos").IsEnabled(bagw(ns, "msos")),
          label, "B-recipe: Start MS/OS is now ENABLED on recipe")
    click(bagw(ns, "msos"))
    check(shown(bagw(ns, "promptChip")) and text(bagw(ns, "promptChip").label).startswith("Prompt open"),
          label, "B-recipe: clicking Start MS/OS starts roll cleanly")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 88 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 14 (1-100)")
    click(bagw(ns, "pr1Award"))
    check(shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabDecide")) == "Decide · 0"
          and text(bagw(ns, "tabTrade")) == "Ready to trade · 2",
          label, "B-recipe: awarding recipe switches to Ready to trade · 2", text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testbank Two" and shown(bagw(ns, "tr1I2N"))
          and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "B-recipe: both items grouped under Testbank Two with enabled Trade button")
    check(not text_problems(lua, ns), label, "B-recipe Ready to trade text_problems", text_problems(lua, ns))
    clear_decided()
    ns.ui.hideBagQueue()

    # 3. In-bag Direct award… (BoP) and Bank · give to Testbank Two (BoE/pattern) both move to Ready to trade with Trade button
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 21371, name = "Pattern: Core Bag", quality = 4, icon = 134939 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    check(bagw(ns, "bank").IsEnabled(bagw(ns, "bank")), label, "bank-in-bag: Bank enabled on non-BoP pattern")
    click(bagw(ns, "bank"))
    check(shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "bank-in-bag: Bank moves item to Ready to trade with Trade button visible")
    check(not text_problems(lua, ns), label, "bank-in-bag text_problems", text_problems(lua, ns))
    clear_decided()
    ns.ui.hideBagQueue()

    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    click(bagw(ns, "tracker"))  # "Direct award…" opens Loot tracker Edit panel for this in-bag item
    check(shown(ns.ui.lootPanel), label, "direct-award: opens Loot tracker Edit panel")
    ev(lua, """function(ns)
      local st = ns.ui.state("loot")
      st.edit.decision = "ms-roll"
      st.edit.wname = "Testbank Two"
      st.edit.winner = "Player-4395-00000031"
      st.edit.wclass = "WARRIOR"
      ns.ui.redraw()
    end""", ns)
    click(panel(ns, "edSave"))
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "direct-award: Save only moves in-bag item to Ready to trade with Trade button visible")
    check(not text_problems(lua, ns), label, "direct-award text_problems", text_problems(lua, ns))
    clear_decided()
    ns.ui.hideBagQueue()
    ns.ui.hide()

    # 4. Recipe/pattern on the open corpse popup: Start MS/OS roll -> roll -> Give button on rolled row works cleanly!
    ev(lua, """function(ns)
      E2E_GIVEN = {}
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 21371, name = "Pattern: Core Bag", quality = 4, icon = 134939 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    check(shown(ns.ui.popup) and popw(ns, "msos").IsEnabled(popw(ns, "msos")) and popw(ns, "bank").IsEnabled(popw(ns, "bank")),
          label, "corpse-recipe: Start MS/OS and Bank enabled on corpse popup")
    click(popw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 79 (1-100)")
    check(shown(popw(ns, "pr1Award")) and text(popw(ns, "pr1Award").label) == "Give",
          label, "corpse-recipe: Give button shown on rolled row of corpse popup")
    check(not text_problems(lua, ns), label, "corpse-recipe open round text_problems", text_problems(lua, ns))
    click(popw(ns, "pr1Award"))
    check(len(F._py(lua.globals().E2E_GIVEN)) == 1, label, "corpse-recipe: Give awards and calls GiveMasterLoot")
    check(not errors(ns), label, "bag-msos-award-and-recipe zero errors", errors(ns))


def t_ml_bag_timer_expiry(label):
    """Regression UI test for roll timer expiry on in-bag items: non-ML top roller moves to Ready to trade with Trade
    button (open dialog auto-switch, closed dialog auto-open, delayed C_Timer ticker expiry, and secret raid names
    root cause), no rolls stays in Decide, ML top roller completes without trade, and in-bag recipe moves to Ready to trade."""
    lua, ns = F.build(label, "ml-e")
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
      E2E_FIRE("START_LOOT_ROLL", 1, 180000) -- 3-minute client roll timer (90s halved)
      E2E_IN_RANGE = { raid2 = true }
      CheckInteractDistance = function(u, idx) return idx == 2 and E2E_IN_RANGE[u] == true end
      InitiateTrade = function(u) E2E_INITIATED = E2E_INITIATED or {} E2E_INITIATED[#E2E_INITIATED + 1] = u end
      GiveMasterLoot = function(slot, i)
        E2E_GIVEN[#E2E_GIVEN + 1] = { slot = slot, i = i }
        E2E_FIRE("LOOT_SLOT_CLEARED", slot)
      end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)

    # 1. In-bag BoP item, MS/OS roll with two rollers (non-ML MS 67 vs ML MS 10), 3rd AFK -> timer expires
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    bp = ns.ui.bagPopup
    check(shown(bp) and text(bagw(ns, "tabDecide")) == "Decide · 1" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0",
          label, "timer-expiry-1: Decide · 1 before roll")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    check(text(bagw(ns, "tabDecide")) == "Decide · 1" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0",
          label, "timer-expiry-1: still open waiting for timer")
    lua.globals().E2E_ADVANCE(91)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar"))
          and text(bagw(ns, "tabDecide")) == "Decide · 0" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1",
          label, "timer-expiry-1: timer expiry switches to Ready to trade · 1",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(text(bagw(ns, "tr1Name")) == "Testbank Two" and text(bagw(ns, "tr1I1N")) == "[Chasm Walkers]"
          and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "timer-expiry-1: Ready to trade shows Testbank Two + Trade button", text(bagw(ns, "tr1Name")))
    check(not text_problems(lua, ns), label, "timer-expiry-1 text_problems", text_problems(lua, ns))
    def clear_decided():
        ev(lua, "function(ns) for _, e in ipairs(ns.loot.bagQueue('decided')) do ns.loot.markBagTraded(e.id, 'test') end end", ns)
    clear_decided()
    ns.ui.hideBagQueue()

    # 1b. Closed dialog before timer expiry -> timer expiry auto-opens Ready to trade · 1
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    ns.ui.hideBagQueue()
    check(not shown(bp), label, "timer-expiry-1b: dialog closed before expiry")
    lua.globals().E2E_ADVANCE(91)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "timer-expiry-1b: timer expiry auto-opens Ready to trade · 1")
    check(not text_problems(lua, ns), label, "timer-expiry-1b text_problems", text_problems(lua, ns))
    clear_decided()
    ns.ui.hideBagQueue()

    # 2. Delayed C_Timer.After (ticker expires overdue prompt via expirePrompts before drawBagQueue -> no canvas corruption)
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    ev(lua, """function(ns)
      local origAfter = C_Timer.After
      C_Timer.After = function() end -- simulate missed/delayed C_Timer.After
      ns.ml.msosStart(ns.loot.bagQueue("pending")[1].rowKey)
      C_Timer.After = origAfter
    end""", ns)
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    lua.globals().E2E_ADVANCE(93)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar")) and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two" and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "timer-expiry-2: ticker expiry cleanly switches to Ready to trade · 1 without corruption")
    check(not text_problems(lua, ns), label, "timer-expiry-2 text_problems", text_problems(lua, ns))
    clear_decided()
    ns.ui.hideBagQueue()

    # 3. Root-cause UI test: secret raid member names on WoW Forever -> non-ML MS 67 + ML MS 10 -> timer expires -> Ready to trade · 1!
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, """function()
      E2E_FIRE("LOOT_CLOSED")
      GetMasterLootCandidate = function() return nil end
      E2E_ORIG_UN_T30 = UnitName
      E2E_ORIG_GRI_T30 = GetRaidRosterInfo
      local SECRET = setmetatable({}, { __index = function() error("secret") end })
      issecretvalue = function(v) return rawequal(v, SECRET) end
      canaccessvalue = function(v) return not rawequal(v, SECRET) end
      UnitName = function(u) if u == "player" or u == "raid1" then return E2E_ORIG_UN_T30(u) end return SECRET end
      GetRaidRosterInfo = function(i)
        if i == 1 then return E2E_ORIG_GRI_T30(1) end
        if i == 2 then return SECRET, 0, 1, 60, "Warrior", "WARRIOR", "Zone", true, false, nil, false end
      end
    end""")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 67 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 10 (1-100)")
    lua.globals().E2E_ADVANCE(91)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar"))
          and text(bagw(ns, "tabDecide")) == "Decide · 0" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two",
          label, "timer-expiry-3: secret raid names still award non-ML MS 67 to Ready to trade · 1 (never vanishes)",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(not text_problems(lua, ns), label, "timer-expiry-3 text_problems", text_problems(lua, ns))
    ev(lua, """function()
      UnitName = E2E_ORIG_UN_T30
      GetRaidRosterInfo = E2E_ORIG_GRI_T30
      issecretvalue = nil
      canaccessvalue = nil
    end""")
    clear_decided()
    ns.ui.hideBagQueue()

    # 4. Timer expiry with NO rolls -> item stays in Decide · 1 (unresolved) so ML can still decide it
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testml One", "WARLOCK", E2E_GUID, 2, true },
        { "Testbank Two", "WARRIOR", "Player-4395-00000031", 0, false },
        { "Testafk Three", "MAGE", "Player-4395-00000032", 0, false },
      }
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    click(bagw(ns, "msos"))
    lua.globals().E2E_ADVANCE(91)
    check(shown(bp) and shown(bagw(ns, "tabDecideBar"))
          and text(bagw(ns, "tabDecide")) == "Decide · 1" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0",
          label, "timer-expiry-4: no rolls keeps item in Decide · 1",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(shown(bagw(ns, "noLine")) and "Nobody rolled." in text(bagw(ns, "noLine").label)
          and bagw(ns, "msos").IsEnabled(bagw(ns, "msos"))
          and bagw(ns, "de").IsEnabled(bagw(ns, "de"))
          and shown(bagw(ns, "tracker")),
          label, "timer-expiry-4: Nobody rolled banner and decision actions stay available")
    check(not text_problems(lua, ns), label, "timer-expiry-4 text_problems", text_problems(lua, ns))

    # 5. Timer expiry where ML is the top roller -> completes without a trade (queue empty -> auto-closes dialog)
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 84 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 12 (1-100)")
    lua.globals().E2E_ADVANCE(91)
    counts5 = F._py(ev(lua, "function(ns) return ns.loot.bagCounts() end", ns))
    check(not shown(bp) and counts5 == {"total": 0, "pending": 0, "decided": 0},
          label, "timer-expiry-5: ML winning completes without trade and auto-closes empty dialog", counts5)
    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot') end")
    check(shown(bp) and text(bagw(ns, "tabDecide")) == "Decide · 0" and text(bagw(ns, "tabTrade")) == "Ready to trade · 0"
          and shown(bagw(ns, "bagEmpty")),
          label, "timer-expiry-5: manual /cmd loot still opens empty bagPopup",
          text(bagw(ns, "tabDecide")), text(bagw(ns, "tabTrade")))
    check(not text_problems(lua, ns), label, "timer-expiry-5 text_problems", text_problems(lua, ns))
    ns.ui.hideBagQueue()

    # 6. Recipe/pattern held in bags -> MS/OS timer expiry moves to Ready to trade · 1 with Trade button
    ev(lua, """function(ns)
      GetMasterLootCandidate = function(slot, i) return E2E_RAID[i] and E2E_RAID[i][1] end
      E2E_LOOT = { { item = 13495, name = "Recipe: Flask of Titans", quality = 4, icon = 134939 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns)
    click(popw(ns, "lootSelf"))
    ev(lua, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")
    check(text(bagw(ns, "bagBadge").label) == "In your bags", label, "timer-expiry-6: recipe has no BoP timer")
    click(bagw(ns, "msos"))
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testbank Two rolls 73 (1-100)")
    lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testml One rolls 19 (1-100)")
    lua.globals().E2E_ADVANCE(91)
    check(shown(bp) and shown(bagw(ns, "tabTradeBar"))
          and text(bagw(ns, "tabDecide")) == "Decide · 0" and text(bagw(ns, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns, "tr1Name")) == "Testbank Two" and text(bagw(ns, "tr1I1N")) == "[Recipe: Flask of Titans]"
          and bagw(ns, "tr1Btn").IsEnabled(bagw(ns, "tr1Btn")),
          label, "timer-expiry-6: in-bag recipe timer expiry moves to Ready to trade · 1 with Trade button")
    check(not text_problems(lua, ns), label, "timer-expiry-6 text_problems", text_problems(lua, ns))
    check(not errors(ns), label, "bag-timer-expiry zero errors", errors(ns))


def t_ml_priest_warlock_popup_and_timer(label):
    """UI regression: Priest (ML) + Warlock (non-ML) sharing a given name both get the RollPrompt UI frame when ML
    clicks Start MS / OS roll, and the roll timer stops immediately once all eligible online raiders roll/pass
    (including when the second raider's raid unit name is secret)."""
    lua_ml, ns_ml = F.build(label, "ml-e")
    ev(lua_ml, """function(ns)
      E2E_NAME = "Testalpha"
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", E2E_GUID, 2, true },
        { "Testalpha Warlock", "WARLOCK", "Player-4395-00000041", 0, false },
      }
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 }
      C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
      GiveMasterLoot = function(slot, i) E2E_FIRE("LOOT_SLOT_CLEARED", slot) end
      E2E_LOOT = { { item = 10839, name = "Chasm Walkers", quality = 4, icon = 132541 } }
      E2E_FIRE("LOOT_OPENED")
    end""", ns_ml)
    click(popw(ns_ml, "lootSelf"))
    ev(lua_ml, "function() E2E_FIRE('LOOT_CLOSED') GetMasterLootCandidate = function() return nil end end")

    lua_wl, ns_wl = F.build(label, "ml-e-raider")
    ev(lua_wl, """function(ns)
      ns.ml.reset()
      ns.ui.drawPrompt()
      E2E_NAME = "Testalpha"
      E2E_GUID = "Player-4395-00000041"
      E2E_RAID = {
        { "Testalpha Priest", "PRIEST", "Player-4395-00000001", 2, true },
        { "Testalpha Warlock", "WARLOCK", E2E_GUID, 0, false },
      }
      E2E_ITEMS = E2E_ITEMS or {}
      E2E_ITEMS[10839] = { "Chasm Walkers", 4, 132541, 1 }
      C_PartyInfo = { GetLootMethod = function() return 2, 0, 1 end, GetLootThreshold = function() return 3 end }
    end""", ns_wl)

    lua_ml.execute("E2E_SENT = {}")
    click(bagw(ns_ml, "msos"))
    sent_mlps = [m["msg"] for m in F._py(lua_ml.globals().E2E_SENT) if m["msg"].startswith("MLP:1:")]
    check(len(sent_mlps) == 1, label, "pw-ui: Priest broadcasts MLP on Start MS / OS roll", sent_mlps)
    check(ns_ml.ui.rollPrompt is not None and shown(ns_ml.ui.rollPrompt),
          label, "pw-ui: Priest sees RollPrompt")

    pre_wl = ev(lua_wl, "function(ns) return ns.prefix end", ns_wl)
    lua_wl.globals().E2E_DELIVER(pre_wl, sent_mlps[0], "RAID", "Testalpha Priest-Testrealm")
    check(ns_wl.ui.rollPrompt is not None and shown(ns_wl.ui.rollPrompt),
          label, "pw-ui: Warlock sharing first word ALSO sees RollPrompt")

    # Priest clicks Pass, Warlock rolls 74 -> timer stops immediately (0s advanced!) and Ready to trade · 1 appears
    click(promptw(ns_ml, "pass"))
    check(not shown(ns_ml.ui.rollPrompt), label, "pw-ui: Priest RollPrompt closes on Pass")
    check(shown(ns_wl.ui.rollPrompt), label, "pw-ui: Warlock RollPrompt stays open after Priest passes")
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() ~= nil end", ns_ml) is True,
          label, "pw-ui: timer still open while Warlock has not rolled")
    lua_ml.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "Testalpha Warlock rolls 74 (1-100)")
    check(ev(lua_ml, "function(ns) return ns.ml.openPrompt() end", ns_ml) is None,
          label, "pw-ui: timer stops immediately once both eligible players answered")
    check(shown(bagw(ns_ml, "tabTradeBar")) and text(bagw(ns_ml, "tabTrade")) == "Ready to trade · 1"
          and text(bagw(ns_ml, "tr1Name")) == "Testalpha Warlock",
          label, "pw-ui: bag dialog switches immediately to Ready to trade · 1 for Warlock",
          text(bagw(ns_ml, "tabTrade")))
    check(not errors(ns_ml) and not errors(ns_wl), label, "pw-ui: zero errors", errors(ns_ml), errors(ns_wl))


def rect_covers(outer, inner, tol=1.5):
    return (outer[0] <= inner[0] + tol and outer[1] <= inner[1] + tol
            and outer[0] + outer[2] >= inner[0] + inner[2] - tol
            and outer[1] + outer[3] >= inner[1] + inner[3] - tol)


def tip_source(lua):
    return ev(lua, "function() local s = GameTooltip._itemSource return s and s.kind or nil end")


def t_item_tooltip_helper_priority(label):
    """K.fillItemTooltip priority: corpse loot slot (open & matching) > bag slot > full hyperlink > item ID > name fallback;
    clears stale lines, guards missing/failing APIs, flips anchor near screen right edge, restores scale."""
    lua, ns = F.build(label, "ml-e")
    tip = lua.globals().GameTooltip
    K = ns.ui.K
    ev(lua, """function(ns)
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 18821, hyperlink = "|cffa335ee|Hitem:18821:1894:0:0:0:0:0:0:60|h[Quick Strike Ring]|h|r", isLocked = false, stackCount = 1 },
          [2] = { itemID = 19137, hyperlink = "|cffa335ee|Hitem:19137:0:0:0:0:0:0:0:60|h[Onslaught Girdle]|h|r", isLocked = true, stackCount = 1 },
        }
      }
      C_Container = {
        GetContainerNumSlots = function(b) return E2E_BAGS[b] and 4 or 0 end,
        GetContainerItemInfo = function(b, s) return E2E_BAGS[b] and E2E_BAGS[b][s] or nil end,
        GetContainerItemLink = function(b, s) local x = E2E_BAGS[b] and E2E_BAGS[b][s] return x and x.hyperlink or nil end,
      }
    end""", ns)
    # 1. Corpse loot slot wins while loot window is open and slot matches
    res = list(ev(lua, """function(ns)
      GameTooltip:SetOwner(UIParent, "ANCHOR_RIGHT")
      GameTooltip:AddLine("STALE LINE", 1, 0, 0)
      local ps = ns.loot.popupState()
      local it = ps.items[1]
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { slot = it.slot, k = it.k, bag = 0, bagSlot = 1,
        link = "|cffa335ee|Hitem:18821:1894:0:0:0:0:0:0:60|h[Quick Strike Ring]|h|r", item = it.item, name = it.name, quality = 4 })
      return ok, src, GameTooltip:NumLines(), GameTooltip:GetLine(1):GetText(), GameTooltip._itemSource and GameTooltip._itemSource.kind
    end""", ns))
    check(res[0] is True and res[1] == "loot" and res[2] == 1 and "STALE" not in str(res[3]) and res[4] == "loot",
          label, "priority-1 SetLootItem wins & clears stale line", res)

    # 1b. SetLootSlot fallback when SetLootItem is unavailable
    res1b = list(ev(lua, """function(ns)
      GameTooltip.SetLootItem = false
      local ps = ns.loot.popupState()
      local it = ps.items[1]
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { slot = it.slot, k = it.k, item = it.item, name = it.name })
      GameTooltip.SetLootItem = nil
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind
    end""", ns))
    check(res1b == [True, "loot", "lootSlot"], label, "priority-1b SetLootSlot fallback", res1b)

    # 1c. Slot holding a different item is rejected -> falls through to bag slot (Priority 2)
    res2 = list(ev(lua, """function(ns)
      local ps = ns.loot.popupState()
      local it = ps.items[1]
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { slot = it.slot, bag = 0, bagSlot = 1,
        link = "|cffa335ee|Hitem:18821:1894:0:0:0:0:0:0:60|h[Quick Strike Ring]|h|r", item = 18821, name = "Quick Strike Ring", quality = 4 })
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind, GameTooltip._itemSource and GameTooltip._itemSource.bag, GameTooltip._itemSource and GameTooltip._itemSource.slot
    end""", ns))
    check(res2 == [True, "bag", "bag", 0, 1], label, "priority-2 SetBagItem when corpse slot mismatches", res2)

    # 2b. Locked bag item resolved via inBag=true still uses SetBagItem
    res2b = list(ev(lua, """function(ns)
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { inBag = true, item = 19137, name = "Onslaught Girdle", quality = 4 })
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind, GameTooltip._itemSource and GameTooltip._itemSource.slot
    end""", ns))
    check(res2b == [True, "bag", "bag", 2], label, "priority-2b locked bag item resolved via inBag=true", res2b)

    # 3. Full stored item link (preserves enchants/suffixes) when neither corpse slot nor bag slot applies
    full_link = "|cffa335ee|Hitem:18821:1894:0:0:0:0:1234:0:60|h[Quick Strike Ring]|h|r"
    res3 = list(ev(lua, """function(ns, lnk)
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { link = lnk, item = 18821, name = "Quick Strike Ring", quality = 4 })
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind, GameTooltip._itemSource and GameTooltip._itemSource.link
    end""", ns, full_link))
    check(res3 == [True, "link", "hyperlink", full_link], label, "priority-3 full hyperlink preserves enchant/suffix", res3)

    # 4a. Numeric item ID -> SetItemByID
    res4a = list(ev(lua, """function(ns)
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { item = 17103, name = "Azuresong Mageblade", quality = 4 })
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind, GameTooltip._itemSource and GameTooltip._itemSource.id
    end""", ns))
    check(res4a == [True, "id", "itemID", 17103], label, "priority-4a SetItemByID", res4a)

    # 4b. Numeric item ID -> SetHyperlink("item:"..id) when SetItemByID is missing or raises
    res4b = list(ev(lua, """function(ns)
      local orig = GameTooltip.SetItemByID
      GameTooltip.SetItemByID = function() error("no SetItemByID") end
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { item = 17103, name = "Azuresong Mageblade", quality = 4 })
      GameTooltip.SetItemByID = orig
      return ok, src, GameTooltip._itemSource and GameTooltip._itemSource.kind, GameTooltip._itemSource and GameTooltip._itemSource.link
    end""", ns))
    check(res4b == [True, "id-link", "hyperlink", "item:17103"], label, "priority-4b SetHyperlink item:id fallback on SetItemByID error", res4b)

    # 5. Name fallback when all item tooltip APIs are absent or fail
    res5 = list(ev(lua, """function(ns)
      GameTooltip.SetLootItem, GameTooltip.SetLootSlot, GameTooltip.SetBagItem, GameTooltip.SetHyperlink, GameTooltip.SetItemByID = false, false, false, false, false
      GameTooltip:AddLine("STALE", 1, 0, 0)
      local ok, src = ns.ui.K.fillItemTooltip(GameTooltip, { item = 17103, name = "Azuresong Mageblade", quality = 4 })
      GameTooltip.SetLootItem, GameTooltip.SetLootSlot, GameTooltip.SetBagItem, GameTooltip.SetHyperlink, GameTooltip.SetItemByID = nil, nil, nil, nil, nil
      return ok, src, GameTooltip:NumLines(), GameTooltip:GetLine(1):GetText()
    end""", ns))
    check(res5 == [True, "name", 1, "Azuresong Mageblade"], label, "priority-5 name fallback clears stale lines", res5)

    # Anchor flips to ANCHOR_LEFT near right edge of screen, stays ANCHOR_RIGHT on left side
    anchors = list(ev(lua, """function(ns)
      local fL = CreateFrame("Frame", nil, UIParent)
      fL:SetSize(100, 30) fL:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 100, -100)
      local fR = CreateFrame("Frame", nil, UIParent)
      fR:SetSize(100, 30) fR:SetPoint("TOPRIGHT", UIParent, "TOPRIGHT", -20, -100)
      return ns.ui.K.tipAnchor(fL), ns.ui.K.tipAnchor(fR)
    end""", ns))
    check(anchors == ["ANCHOR_RIGHT", "ANCHOR_LEFT"], label, "tipAnchor flips near right edge", anchors)
    check(not errors(ns), label, "helper-priority zero errors", errors(ns))


def t_item_tooltips_popups(label):
    """Every popup item surface shows a hover GameTooltip without stealing clicks or blocking popup drag:
    corpse popup (active, undecided queue, decided queue, Change view, Bank-disabled text tip preserved),
    BagLootFrame (Decide active, Also-in-bags pending/decided, Ready-to-trade rows, drag preserved),
    RollPrompt (expanded & minimized, drag preserved), and LootToast (hover & hide on fade)."""
    lua, ns = F.build(label, "ml-e")
    g = lua.globals()
    tip = g.GameTooltip
    pop = ns.ui.popup

    # --- 1. Master-loot corpse popup: active item, undecided queue row, decided row ---
    # Active item header (slot 1)
    it_tip = popw(ns, "itTip")
    check(shown(it_tip) and it_tip.IsMouseEnabled(it_tip), label, "corpse active item hit shown & mouse-enabled")
    check(rect_covers(rect(lua, it_tip), rect(lua, popw(ns, "itIc").frame))
          and rect_covers(rect(lua, it_tip), rect(lua, popw(ns, "itN"))),
          label, "corpse active itTip covers icon and name")
    check(not rects_overlap(rect(lua, it_tip), rect(lua, popw(ns, "lootSelf"))),
          label, "corpse active itTip does not overlap Loot to me button")
    g.E2E_ENTER(it_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and tip_source(lua) == "loot"
          and "Dragon's Blood Cape" in text(tip.GetLine(tip, 1)),
          label, "corpse active item tooltip filled from corpse loot slot", tip_source(lua), text(tip.GetLine(tip, 1)))
    check(abs(tip.GetEffectiveScale(tip) - pop.GetEffectiveScale(pop)) < 1e-5, label, "corpse tooltip scale synced")
    g.E2E_LEAVE(it_tip)
    check(not tip.IsVisible(tip) and abs(tip.GetScale(tip) - 1) < 1e-6, label, "corpse tooltip hidden & scale restored on leave")

    # Undecided queue row (slot 2)
    q1_tip = popw(ns, "q1Tip")
    check(shown(q1_tip) and rect_covers(rect(lua, q1_tip), rect(lua, popw(ns, "q1Ic").frame))
          and rect_covers(rect(lua, q1_tip), rect(lua, popw(ns, "q1N"))),
          label, "corpse queue q1Tip covers icon and name")
    check(not rects_overlap(rect(lua, q1_tip), rect(lua, popw(ns, "q1Open"))),
          label, "corpse queue q1Tip does not overlap Open button")
    g.E2E_ENTER(q1_tip)
    check(tip.IsVisible(tip) and tip_source(lua) == "loot" and "Sulfuras, Hand of Ragnaros" in text(tip.GetLine(tip, 1)),
          label, "corpse queue row tooltip filled from loot slot", tip_source(lua), text(tip.GetLine(tip, 1)))
    # Clicking Open still selects q1 and recycles/hides tooltip
    click(popw(ns, "q1Open"))
    check("Sulfuras, Hand of Ragnaros" in text(popw(ns, "itN")), label, "corpse queue Open click still works")
    check(not tip.IsVisible(tip), label, "corpse queue tooltip hidden when row recycled")

    # Bank-disabled text tooltip still works (Dragon's Blood Cape is BoP)
    click(popw(ns, "q1Open"))  # back to Dragon's Blood Cape
    g.E2E_ENTER(popw(ns, "bank"))
    check(tip.IsVisible(tip) and text(tip.GetLine(tip, 1)) == "Bank", label, "Bank-disabled text tooltip preserved")
    g.E2E_LEAVE(popw(ns, "bank"))

    # Decided / not-yet-given row on corpse popup
    ev(lua, """function(ns)
      local ps = ns.loot.popupState()
      ns.ml.record(ps.items[3].k, { decision = "ms-roll", name = "Testwar" })
      ns.ui.drawPopup()
    end""", ns)
    d1_tip = popw(ns, "d1Tip")
    check(shown(d1_tip) and rect_covers(rect(lua, d1_tip), rect(lua, popw(ns, "d1Ic").frame))
          and rect_covers(rect(lua, d1_tip), rect(lua, popw(ns, "d1N"))),
          label, "corpse decided d1Tip covers icon and name")
    check(not rects_overlap(rect(lua, d1_tip), rect(lua, popw(ns, "d1Give"))),
          label, "corpse decided d1Tip does not overlap Give button")
    check(not rects_overlap(rect(lua, d1_tip), rect(lua, popw(ns, "d1Change"))),
          label, "corpse decided d1Tip does not overlap Change button")
    g.E2E_ENTER(d1_tip)
    check(tip.IsVisible(tip) and tip_source(lua) == "loot" and "Arcanist Bindings" in text(tip.GetLine(tip, 1)),
          label, "corpse decided row tooltip filled", tip_source(lua), text(tip.GetLine(tip, 1)))

    # Change view for a decided item (clicking Change hides stale d1Tip; Change header has hover item tooltip)
    click(popw(ns, "d1Change"))
    check(not tip.IsVisible(tip), label, "opening Change view hides previous decided-row tooltip")
    ch_tip = popw(ns, "itTip")
    check(shown(ch_tip) and ch_tip.IsMouseEnabled(ch_tip), label, "Change view itTip shown & mouse-enabled")
    check(rect_covers(rect(lua, ch_tip), rect(lua, popw(ns, "itIc").frame))
          and rect_covers(rect(lua, ch_tip), rect(lua, popw(ns, "itN")))
          and rect_covers(rect(lua, ch_tip), rect(lua, popw(ns, "itBind"))),
          label, "Change view itTip covers icon, name, and bind text")
    check(not rects_overlap(rect(lua, ch_tip), rect(lua, popw(ns, "chCancel"))),
          label, "Change view itTip does not overlap Cancel button")
    # Hovering Change view item header populates GameTooltip from corpse loot slot without stealing Note focus
    ch_note = popw(ns, "chNote")
    ch_note.SetFocus(ch_note)
    g.E2E_ENTER(ch_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and tip_source(lua) == "loot"
          and "Arcanist Bindings" in text(tip.GetLine(tip, 1)),
          label, "Change view item tooltip filled from corpse loot slot", tip_source(lua), text(tip.GetLine(tip, 1)))
    check(abs(tip.GetEffectiveScale(tip) - pop.GetEffectiveScale(pop)) < 1e-5, label, "Change view tooltip scale synced")
    check(ch_note.HasFocus(ch_note), label, "Change view item tooltip hover does not steal Note focus")
    g.E2E_LEAVE(ch_tip)
    check(not tip.IsVisible(tip) and abs(tip.GetScale(tip) - 1) < 1e-6, label, "Change view tooltip hidden & scale restored on leave")
    # Re-hover then click Cancel: returns to decided list and hides stale Change-view tooltip
    g.E2E_ENTER(ch_tip)
    check(tip.IsVisible(tip), label, "Change view tooltip visible before Cancel")
    click(popw(ns, "chCancel"))
    check(shown(popw(ns, "d1Change")) and not tip.IsVisible(tip),
          label, "Cancel from Change view restores decided list and hides tooltip")
    # Re-open Change view, hover, and hide popup: OnHide hides tooltip & restores scale
    click(popw(ns, "d1Change"))
    g.E2E_ENTER(popw(ns, "itTip"))
    check(tip.IsVisible(tip), label, "Change view tooltip visible before popup Hide")
    pop.Hide(pop)
    check(not tip.IsVisible(tip) and abs(tip.GetScale(tip) - 1) < 1e-6, label, "corpse popup OnHide hides tooltip & restores scale")

    # --- 2. In-bag decide/trade dialog (BagLootFrame) ---
    ev(lua, """function(ns)
      local s = ns.loot.current()
      E2E_BAGS = {
        [0] = {
          [1] = { itemID = 19137, hyperlink = "|cffa335ee|Hitem:19137:0:0:0:0:0:0:0:60|h[Onslaught Girdle]|h|r", isLocked = false, stackCount = 1 },
          [2] = { itemID = 17063, hyperlink = "|cffa335ee|Hitem:17063:0:0:0:0:0:0:0:60|h[Band of Accuria]|h|r", isLocked = false, stackCount = 1 },
          [3] = { itemID = 18821, hyperlink = "|cffa335ee|Hitem:18821:1894:0:0:0:0:0:0:60|h[Quick Strike Ring]|h|r", isLocked = true, stackCount = 1 },
        }
      }
      C_Container = {
        GetContainerNumSlots = function(b) return E2E_BAGS[b] and 4 or 0 end,
        GetContainerItemInfo = function(b, slot) return E2E_BAGS[b] and E2E_BAGS[b][slot] or nil end,
        GetContainerItemLink = function(b, slot) local x = E2E_BAGS[b] and E2E_BAGS[b][slot] return x and x.hyperlink or nil end,
      }
      local q = ns.db().loot.bagQueue
      for i = #q, 1, -1 do table.remove(q, i) end
      local me = UnitGUID("player")
      q[1] = { id = "b1", rowKey = s.rows[1].k, ownerGuid = me, itemId = 19137, itemName = "Onslaught Girdle",
               itemLink = E2E_BAGS[0][1].hyperlink, quality = 4, icon = 132506, isBoP = true, lootedAt = GetServerTime(), state = "pending" }
      q[2] = { id = "b2", rowKey = s.rows[2].k, ownerGuid = me, itemId = 17063, itemName = "Band of Accuria",
               itemLink = E2E_BAGS[0][2].hyperlink, quality = 4, icon = 133396, isBoP = true, lootedAt = GetServerTime(), state = "pending" }
      q[3] = { id = "b3", rowKey = s.rows[3].k, ownerGuid = me, itemId = 18821, itemName = "Quick Strike Ring",
               itemLink = E2E_BAGS[0][3].hyperlink, quality = 4, icon = 133399, isBoP = true, lootedAt = GetServerTime(), state = "decided",
               recipientName = "Testwar", recipientClass = "WARRIOR", destinationKind = "winner", decisionLabel = "MS 85" }
      E2E_FIRE("LOOT_CLOSED")
      ns.ui.showBagQueue("decide")
    end""", ns)
    bp = ns.ui.bagPopup
    check(shown(bp), label, "bag popup shown")

    # 2a. Decide tab active item
    bit = bagw(ns, "itTip")
    check(shown(bit) and rect_covers(rect(lua, bit), rect(lua, bagw(ns, "itIc").frame))
          and rect_covers(rect(lua, bit), rect(lua, bagw(ns, "itN"))),
          label, "bag active itTip covers icon and name")
    g.E2E_ENTER(bit)
    check(tip.IsVisible(tip) and tip_source(lua) == "bag" and "Onslaught Girdle" in text(tip.GetLine(tip, 1)),
          label, "bag active item tooltip uses SetBagItem", tip_source(lua), text(tip.GetLine(tip, 1)))
    # Dragging on bag item hit moves BagLootFrame and hides tooltip
    bx0, by0 = rect(lua, bp)[0], rect(lua, bp)[1]
    g.E2E_DRAG(bit, 40, 25)
    bx1, by1 = rect(lua, bp)[0], rect(lua, bp)[1]
    check(abs((bx1 - bx0) - 40) < 2 and abs((by1 - by0) - 25) < 2, label, "dragging on bag itTip moves BagLootFrame", bx0, bx1, by0, by1)
    check(not tip.IsVisible(tip), label, "dragging on bag itTip hides tooltip")

    # 2b. "Also in your bags" pending row
    bq1 = bagw(ns, "bq1Tip")
    check(shown(bq1) and rect_covers(rect(lua, bq1), rect(lua, bagw(ns, "bq1Ic").frame))
          and rect_covers(rect(lua, bq1), rect(lua, bagw(ns, "bq1N")))
          and not rects_overlap(rect(lua, bq1), rect(lua, bagw(ns, "bq1Open"))),
          label, "bag pending row bq1Tip covers icon+name and avoids Open button")
    g.E2E_ENTER(bq1)
    check(tip.IsVisible(tip) and tip_source(lua) == "bag" and "Band of Accuria" in text(tip.GetLine(tip, 1)),
          label, "bag pending row tooltip uses SetBagItem", tip_source(lua), text(tip.GetLine(tip, 1)))
    g.E2E_LEAVE(bq1)

    # 2c. "Also in your bags" decided row
    bd1 = bagw(ns, "bd1Tip")
    check(shown(bd1) and rect_covers(rect(lua, bd1), rect(lua, bagw(ns, "bd1Ic").frame))
          and rect_covers(rect(lua, bd1), rect(lua, bagw(ns, "bd1N")))
          and not rects_overlap(rect(lua, bd1), rect(lua, bagw(ns, "bd1Hit"))),
          label, "bag decided row bd1Tip covers icon+name and avoids Ready-to-trade chip")
    g.E2E_ENTER(bd1)
    check(tip.IsVisible(tip) and tip_source(lua) == "bag" and "Quick Strike Ring" in text(tip.GetLine(tip, 1)),
          label, "bag decided row tooltip uses SetBagItem (even when locked)", tip_source(lua), text(tip.GetLine(tip, 1)))
    # Clicking Ready to trade chip still switches tab & hides tooltip
    click(bagw(ns, "bd1Hit"))
    check(shown(bagw(ns, "tabTradeBar")), label, "bd1Hit click still switches to Ready to trade tab")
    check(not tip.IsVisible(tip), label, "switching bag tab hides previous item tooltip")

    # 2d. Ready to trade tab item row
    tr1 = bagw(ns, "tr1I1Tip")
    check(shown(tr1) and rect_covers(rect(lua, tr1), rect(lua, bagw(ns, "tr1I1Ic").frame))
          and rect_covers(rect(lua, tr1), rect(lua, bagw(ns, "tr1I1N")))
          and not rects_overlap(rect(lua, tr1), rect(lua, bagw(ns, "tr1Btn"))),
          label, "bag trade row tr1I1Tip covers icon+name and avoids Trade button")
    g.E2E_ENTER(tr1)
    check(tip.IsVisible(tip) and tip_source(lua) == "bag" and "Quick Strike Ring" in text(tip.GetLine(tip, 1)),
          label, "bag trade row tooltip uses SetBagItem", tip_source(lua), text(tip.GetLine(tip, 1)))
    bp.Hide(bp)
    check(not tip.IsVisible(tip) and abs(tip.GetScale(tip) - 1) < 1e-6, label, "bag popup OnHide hides tooltip & restores scale")

    # --- 3. Raider roll prompt (expanded & minimized) ---
    lua_r, ns_r = F.build(label, "ml-e-raider")
    gr = lua_r.globals()
    tip_r = gr.GameTooltip
    rp = ns_r.ui.rollPrompt
    check(shown(rp), label, "raider prompt shown")
    rp_tip = promptw(ns_r, "itemTip")
    check(shown(rp_tip) and rect_covers(rect(lua_r, rp_tip), rect(lua_r, promptw(ns_r, "ic").frame))
          and rect_covers(rect(lua_r, rp_tip), rect(lua_r, promptw(ns_r, "item"))),
          label, "roll prompt expanded itemTip covers icon and name")
    check(not rects_overlap(rect(lua_r, rp_tip), rect(lua_r, promptw(ns_r, "minimize"))),
          label, "roll prompt itemTip avoids minimize button")
    gr.E2E_ENTER(rp_tip)
    check(tip_r.IsVisible(tip_r) and tip_r.NumLines(tip_r) >= 1 and "Dragon's Blood Cape" in text(tip_r.GetLine(tip_r, 1)),
          label, "roll prompt expanded tooltip filled", text(tip_r.GetLine(tip_r, 1)))
    rx0, ry0 = rect(lua_r, rp)[0], rect(lua_r, rp)[1]
    gr.E2E_DRAG(rp_tip, 30, 15)
    rx1, ry1 = rect(lua_r, rp)[0], rect(lua_r, rp)[1]
    check(abs((rx1 - rx0) - 30) < 2 and abs((ry1 - ry0) - 15) < 2, label, "dragging on roll prompt itemTip moves RollPrompt")
    # Minimize -> minimized itemTip
    click(promptw(ns_r, "minimize"))
    m_tip = promptw(ns_r, "mTip")
    check(shown(m_tip) and rect_covers(rect(lua_r, m_tip), rect(lua_r, promptw(ns_r, "mIc").frame))
          and rect_covers(rect(lua_r, m_tip), rect(lua_r, promptw(ns_r, "mN")))
          and not rects_overlap(rect(lua_r, m_tip), rect(lua_r, promptw(ns_r, "restore"))),
          label, "roll prompt minimized mTip covers icon+name and avoids restore button")
    gr.E2E_ENTER(m_tip)
    check(tip_r.IsVisible(tip_r) and "Dragon's Blood Cape" in text(tip_r.GetLine(tip_r, 1)),
          label, "roll prompt minimized tooltip filled", text(tip_r.GetLine(tip_r, 1)))
    rp.Hide(rp)
    check(not tip_r.IsVisible(tip_r) and abs(tip_r.GetScale(tip_r) - 1) < 1e-6, label, "roll prompt OnHide hides tooltip")

    # --- 4. Loot toast ---
    toast_link = "|cffa335ee|Hitem:19137:0:0:0:0:0:0:0:60|h[Onslaught Girdle]|h|r"
    ev(lua_r, """function(ns, lnk)
      ns.db().settings.toast = true
      ns.ui.showToast("Testwar receives [Onslaught Girdle]", {
        item = 19137, name = "Onslaught Girdle", quality = 4, icon = 132506,
        link = lnk, wname = "Testwar", boss = "Ragnaros", display = true,
      })
    end""", ns_r, toast_link)
    t_frame = ns_r.ui.toast
    t_tip = t_frame.c.w["itemTip"]
    check(shown(t_tip) and rect_covers(rect(lua_r, t_tip), rect(lua_r, t_frame.c.w["ii"].frame))
          and rect_covers(rect(lua_r, t_tip), rect(lua_r, t_frame.c.w["item"])),
          label, "toast itemTip covers icon and name")
    gr.E2E_ENTER(t_tip)
    check(tip_r.IsVisible(tip_r) and tip_source(lua_r) == "hyperlink" and "Onslaught Girdle" in text(tip_r.GetLine(tip_r, 1)),
          label, "toast tooltip filled from item link", tip_source(lua_r), text(tip_r.GetLine(tip_r, 1)))
    # Auto-hide after 4s hides GameTooltip
    gr.E2E_ADVANCE(5)
    check(not shown(t_frame) and not tip_r.IsVisible(tip_r) and abs(tip_r.GetScale(tip_r) - 1) < 1e-6,
          label, "toast auto-hide hides tooltip & restores scale")
    # Plain-text toast has no itemTip shown
    ev(lua_r, "function(ns) ns.ui.showToast('Plain notice') end", ns_r)
    check(not shown(t_frame.c.w["itemTip"]), label, "plain-text toast hides itemTip")

    check(not errors(ns) and not errors(ns_r), label, "popup tooltips zero errors", errors(ns), errors(ns_r))


def t_item_tooltips_loot_window(label):
    """Every item surface in the main Loot window shows a hover GameTooltip:
    This raid rows (with Recording & Reason text tooltips preserved, row recycle hides stale tip),
    Edit side panel (keyboard focus preserved, anchor flips left when near right edge),
    Review & send (Needs a decision + Overrides), and History (with Note text tooltip preserved)."""
    lua, ns = F.build(label, "ml-d2")
    g = lua.globals()
    tip = g.GameTooltip

    # --- 1. Loot > This raid ---
    r1_tip = body(ns, "r1ItTip")
    check(shown(r1_tip) and rect_covers(rect(lua, r1_tip), rect(lua, body(ns, "r1ItI").frame))
          and rect_covers(rect(lua, r1_tip), rect(lua, body(ns, "r1ItN"))),
          label, "This raid r1ItTip covers icon and name")
    check(not rects_overlap(rect(lua, r1_tip), rect(lua, body(ns, "r1E"))),
          label, "This raid r1ItTip does not overlap Edit button")
    g.E2E_ENTER(r1_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and "Arcanist Bindings" in text(tip.GetLine(tip, 1)),
          label, "This raid row 1 tooltip filled", text(tip.GetLine(tip, 1)))
    # Row recycled via filter switch hides stale tooltip owned by r1ItTip
    ev(lua, "function(ns) ns.ui.state('loot').filter = 'needs' ns.ui.redraw() end", ns)
    check(not tip.IsVisible(tip), label, "This raid row recycle hides stale item tooltip")
    ev(lua, "function(ns) ns.ui.state('loot').filter = 'all' ns.ui.redraw() end", ns)

    # Existing text tooltips on This raid still work: Recording chip & Reason cell
    g.E2E_ENTER(body(ns, "recTip"))
    check(tip.IsVisible(tip) and "Recording" in text(tip.GetLine(tip, 1)), label, "Recording chip tooltip preserved")
    g.E2E_LEAVE(body(ns, "recTip"))
    # Find the overridden row that has MTip
    mtip_key = ev(lua, """function(ns)
      for i = 1, 10 do
        local h = ns.ui.canvas.body.w["r" .. i .. "MTip"]
        if h and h:IsShown() then return "r" .. i .. "MTip" end
      end
    end""", ns)
    check(mtip_key is not None, label, "ml-d2 has an override row with MTip")
    g.E2E_ENTER(body(ns, mtip_key))
    check(tip.IsVisible(tip) and text(tip.GetLine(tip, 1)) == "Reason", label, "Reason cell tooltip preserved")
    g.E2E_LEAVE(body(ns, mtip_key))

    # --- 2. Loot Edit side panel ---
    ed_tip = panel(ns, "edItemTip")
    check(shown(ed_tip) and rect_covers(rect(lua, ed_tip), rect(lua, panel(ns, "edIcon").frame))
          and rect_covers(rect(lua, ed_tip), rect(lua, panel(ns, "edItem")))
          and not rects_overlap(rect(lua, ed_tip), rect(lua, panel(ns, "edClose"))),
          label, "Edit panel edItemTip covers icon+name and avoids Close button")
    # Focus on edNote is NOT broken by hovering edItemTip
    note_eb = panel(ns, "edNote")
    note_eb.SetFocus(note_eb)
    check(note_eb.HasFocus(note_eb), label, "edNote focused before hover")
    g.E2E_ENTER(ed_tip)
    check(tip.IsVisible(tip) and "Arcanist Bindings" in text(tip.GetLine(tip, 1)),
          label, "Edit panel item tooltip filled", text(tip.GetLine(tip, 1)))
    check(tip.GetAnchorType(tip) == "ANCHOR_LEFT", label, "Edit side panel near right edge flips tooltip to ANCHOR_LEFT",
          tip.GetAnchorType(tip))
    check(note_eb.HasFocus(note_eb), label, "hovering edItemTip does not break keyboard focus on edNote")
    # Closing Edit panel hides GameTooltip
    click(panel(ns, "edClose"))
    check(not tip.IsVisible(tip), label, "closing Edit panel hides tooltip")

    # Add an item mode (no row) does not show edItemTip
    click(head(ns, "addRow"))
    check(panel(ns, "edItemTip") is None or not shown(panel(ns, "edItemTip")),
          label, "Add an item panel has no edItemTip")
    click(panel(ns, "edClose"))

    # --- 3. Loot > Review & send (Needs a decision + Overrides) ---
    ev(lua, "function(ns) ns.ui.show('loot', { tab = 'review' }) end", ns)
    nd_tip = body(ns, "nd1ItTip")
    check(shown(nd_tip) and rect_covers(rect(lua, nd_tip), rect(lua, body(ns, "nd1ItI").frame))
          and rect_covers(rect(lua, nd_tip), rect(lua, body(ns, "nd1ItN")))
          and not rects_overlap(rect(lua, nd_tip), rect(lua, body(ns, "nd1A1"))),
          label, "Review Needs nd1ItTip covers icon+name and avoids fix buttons")
    g.E2E_ENTER(nd_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and "Sulfuras, Hand of Ragnaros" in text(tip.GetLine(tip, 1)),
          label, "Review Needs item tooltip filled", text(tip.GetLine(tip, 1)))
    g.E2E_LEAVE(nd_tip)

    ov1_tip = body(ns, "ov1ItTip")
    check(shown(ov1_tip) and rect_covers(rect(lua, ov1_tip), rect(lua, body(ns, "ov1ItI").frame))
          and rect_covers(rect(lua, ov1_tip), rect(lua, body(ns, "ov1ItN"))),
          label, "Review Overrides ov1ItTip covers icon and name")
    g.E2E_ENTER(ov1_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and "Dragon's Blood Cape" in text(tip.GetLine(tip, 1)),
          label, "Review Overrides item tooltip filled", text(tip.GetLine(tip, 1)))

    # --- 5. Loot > History (site loot history + Note cell tooltip preserved) ---
    ev(lua, """function(ns)
      local hist = ns.feed.lootHistory and ns.feed.lootHistory() or {}
      if hist[1] then hist[1].note = "Traded after raid" end
      ns.ui.show('loot', { tab = 'history' })
    end""", ns)
    check(not tip.IsVisible(tip), label, "switching tab hides previous item tooltip")
    h1_tip = body(ns, "h1ITip")
    check(shown(h1_tip) and rect_covers(rect(lua, h1_tip), rect(lua, body(ns, "h1II").frame))
          and rect_covers(rect(lua, h1_tip), rect(lua, body(ns, "h1IN"))),
          label, "History h1ITip covers icon and name")
    g.E2E_ENTER(h1_tip)
    check(tip.IsVisible(tip) and tip.NumLines(tip) >= 1 and tip_source(lua) in ("itemID", "hyperlink"),
          label, "History row item tooltip filled", tip_source(lua), text(tip.GetLine(tip, 1)))
    g.E2E_LEAVE(h1_tip)

    # Note cell tooltip on History still works and does not overlap item tooltip hit
    h1_ntip = body(ns, "h1NTip")
    check(shown(h1_ntip) and not rects_overlap(rect(lua, h1_tip), rect(lua, h1_ntip)),
          label, "History Note cell h1NTip shown and separate from h1ITip")
    g.E2E_ENTER(h1_ntip)
    check(tip.IsVisible(tip) and text(tip.GetLine(tip, 1)) == "Note" and "Traded after raid" in text(tip.GetLine(tip, 2)),
          label, "History Note cell tooltip preserved")
    g.E2E_LEAVE(h1_ntip)

    check(not errors(ns), label, "loot window tooltips zero errors", errors(ns))


def t_this_raid_edit_button(label):
    """Loot > This raid replaces the per-row pen icon with a gold 'Edit' button and keeps Save only and Remove (no Override...)."""
    lua, ns = F.build(label, "ml-d2")
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    btn = body(ns, "r1E")
    check(shown(btn), label, "This raid r1E shown for ML/officer")
    check(text(btn.label) == "Edit", label, "This raid edit button says 'Edit'", text(btn.label))
    check(btn.variant == "gold", label, "This raid edit button uses gold variant", btn.variant)
    check(btn.pen is None or not shown(btn.pen), label, "This raid edit button has no pen icon")
    # Button sizing, vertical centering inside 33 px row, and right inset away from table edge.
    br = rect(lua, ns.ui.win.bodyChild)
    er = rect(lua, btn)
    row_line = rect(lua, body(ns, "r1L"))
    row_top = row_line[1] - 33
    check(abs(er[2] - 48) < 0.5 and abs(er[3] - 19) < 0.5, label, "This raid Edit button is 48x19", er)
    check(abs((er[1] - row_top) - 7) < 0.5 and abs((row_line[1] - (er[1] + er[3])) - 7) < 0.5,
          label, "This raid Edit button has 7px top/bottom padding in 33px row", er, row_top, row_line)
    check(abs((br[0] + br[2]) - (er[0] + er[2]) - 8) < 0.5,
          label, "This raid Edit button has 8px right inset", br, er)
    raid_texts = list(ev(lua, """function(ns)
      local out = {}
      for _, w in pairs(ns.ui.win.bodyC.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    check(all("overrid" not in t.lower() for t in raid_texts), label, "This raid rows have no override wording", raid_texts)
    # Clicking Edit on a decided row opens the This raid edit panel with Save only and Remove, and no Override... button.
    decided_btn = None
    for idx in range(1, 10):
        s_chip = body(ns, "r%dS" % idx)
        e_btn = body(ns, "r%dE" % idx)
        if s_chip is not None and shown(s_chip) and text(s_chip.label) != "Needs a decision" and shown(e_btn):
            decided_btn = e_btn
            break
    check(decided_btn is not None, label, "found decided row with Edit button")
    click(decided_btn)
    check(shown(panel(ns, "edBox")), label, "This raid edit panel opens on Edit click")
    check(shown(panel(ns, "edSave")) and text(panel(ns, "edSave").label) == "Save only",
          label, "This raid edit panel keeps Save only", panel(ns, "edSave") and text(panel(ns, "edSave").label))
    check(panel(ns, "edOverride") is None or not shown(panel(ns, "edOverride")),
          label, "This raid edit panel has no Override button")
    check(ns.ui.overrideLoot is None, label, "UI.overrideLoot removed")
    check(shown(panel(ns, "edRemove")) and text(panel(ns, "edRemove").label) == "Remove",
          label, "This raid edit panel keeps Remove", panel(ns, "edRemove") and text(panel(ns, "edRemove").label))
    check(not errors(ns), label, "This raid edit button zero errors", errors(ns))


def t_this_raid_edit_no_override(label):
    """Loot > This raid edit panel: no Override button; changing destination requires note as reason, existing note counts,
    changing back restores optional state, unchanged saves without note, changed saves as override + uploads reason."""
    lua, ns = F.build(label, "ml-d2")
    k_legs = F.row_k(lua, ns, 16796)  # Arcanist Leggings: rank-roll, Testfrost, note empty
    ev(lua, "function(ns, k) ns.ui.editLoot(k) end", ns, k_legs)

    # 1. No Override button; Save only (bottom left) and Remove (bottom right) shown; unchanged state has optional note.
    check(panel(ns, "edOverride") is None or not shown(panel(ns, "edOverride")), label, "no-ov: no Override button")
    check(ns.ui.overrideLoot is None, label, "no-ov: UI.overrideLoot removed")
    sv = panel(ns, "edSave")
    rm = panel(ns, "edRemove")
    check(shown(sv) and text(sv.label) == "Save only" and sv.IsEnabled(sv), label, "no-ov: Save only enabled when unchanged")
    check(shown(rm) and text(rm.label) == "Remove", label, "no-ov: Remove shown")
    check("optional, visible to members once wishlists lock" in text(panel(ns, "edNoteL")),
          label, "no-ov: unchanged note label optional", text(panel(ns, "edNoteL")))
    check(panel(ns, "edNoteR") is None or not shown(panel(ns, "edNoteR")), label, "no-ov: edNoteR hidden when unchanged")
    check(panel(ns, "edNoteHelp") is None or not shown(panel(ns, "edNoteHelp")), label, "no-ov: helper hidden when unchanged")
    check(not text_problems(lua, ns), label, "no-ov: unchanged zero text_problems", text_problems(lua, ns))

    # 2. Unchanged destination saves without a note (no override/reason added).
    click(sv)
    check(not shown(ns.ui.lootPanel), label, "no-ov: unchanged Save only closes panel")
    r_same = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.wname, r.overFrom, r.reason, r.note end", ns, k_legs)
    check(tuple(r_same) == ("rank-roll", "Testfrost", None, None, None), label, "no-ov: unchanged save keeps decision without override", tuple(r_same))

    # 2b. Unchanged destination with a note saves note as a note (still no override).
    ev(lua, "function(ns, k) ns.ui.editLoot(k) end", ns, k_legs)
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote eb:SetFocus() E2E_TYPE(eb, 'Traded right after kill') end", ns)
    click(panel(ns, "edSave"))
    r_note = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.wname, r.overFrom, r.reason, r.note end", ns, k_legs)
    check(tuple(r_note) == ("rank-roll", "Testfrost", None, None, "Traded right after kill"),
          label, "no-ov: unchanged save stores note only", tuple(r_note))

    # 3. Clear note, open Edit, change destination directly via Destination dropdown to Testcurse -> note required!
    ev(lua, "function(ns, k) ns.loot.row(k).note = nil ns.ui.editLoot(k) end", ns, k_legs)
    click(panel(ns, "edWinner"))
    mi_curse = ev(lua, "function(ns) return ns.ui.K.menuItem('Testcurse') end", ns)
    check(mi_curse is not None, label, "no-ov: Destination dropdown includes Testcurse")
    click(mi_curse)
    check(text(panel(ns, "edWinner").label) == "Testcurse", label, "no-ov: destination updated to Testcurse")
    check("required: why it changes" in text(panel(ns, "edNoteL")),
          label, "no-ov: changed note label says required: why it changes", text(panel(ns, "edNoteL")))
    nr = panel(ns, "edNoteR")
    nl = panel(ns, "edNoteL")
    check(shown(nr) and text(nr) == "Visible to members once wishlists lock",
          label, "no-ov: changed note right label", nr and text(nr))
    rl, rr = rect(lua, nl), rect(lua, nr)
    check(abs(rl[1] - rr[1]) <= 2 and not rects_overlap(rl, rr),
          label, "no-ov: edNoteL and edNoteR sit on same line without overlap", rl, rr)
    check(text(panel(ns, "edNote").ph) == "Why Testcurse gets it instead of Testfrost",
          label, "no-ov: changed placeholder matches mockup", text(panel(ns, "edNote").ph))
    check(shown(panel(ns, "edNoteHelp")) and text(panel(ns, "edNoteHelp")) == "Save only stays off until the note says why.",
          label, "no-ov: helper line matches mockup", panel(ns, "edNoteHelp") and text(panel(ns, "edNoteHelp")))
    sv = panel(ns, "edSave")
    check(not sv.IsEnabled(sv), label, "no-ov: Save only disabled when destination changed and note empty")
    check(not text_problems(lua, ns), label, "no-ov: changed-empty zero text_problems", text_problems(lua, ns))

    # 3b. Typing < 3 chars keeps Save only disabled; 3+ chars enables Save only and hides helper line.
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote eb:SetFocus() E2E_TYPE(eb, 'ab') end", ns)
    check(not sv.IsEnabled(sv) and shown(panel(ns, "edNoteHelp")), label, "no-ov: 2 chars keeps Save only disabled")
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote E2E_TYPE(eb, 'abc') end", ns)
    check(sv.IsEnabled(sv) and (panel(ns, "edNoteHelp") is None or not shown(panel(ns, "edNoteHelp"))),
          label, "no-ov: 3 chars enables Save only and hides helper")

    # 4. Changing destination back to recorded (Testfrost) returns panel to unchanged state.
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote eb:SetText('') E2E_TYPE(eb, '') end", ns)
    click(panel(ns, "edWinner"))
    mi_frost = ev(lua, "function(ns) return ns.ui.K.menuItem('Testfrost') end", ns)
    check(mi_frost is not None, label, "no-ov: Destination dropdown includes recorded winner Testfrost to switch back")
    click(mi_frost)
    check("optional, visible to members once wishlists lock" in text(panel(ns, "edNoteL")),
          label, "no-ov: switching back restores optional note label", text(panel(ns, "edNoteL")))
    check(panel(ns, "edNoteR") is None or not shown(panel(ns, "edNoteR")), label, "no-ov: switching back hides edNoteR")
    check(panel(ns, "edNoteHelp") is None or not shown(panel(ns, "edNoteHelp")), label, "no-ov: switching back hides helper")
    check(panel(ns, "edSave").IsEnabled(panel(ns, "edSave")), label, "no-ov: switching back re-enables Save only with empty note")

    # 5. Existing note counts as the reason: Save only enabled immediately, no helper line.
    existing_note = "Testfrost thought he was DEing it and did /roll"
    ev(lua, "function(ns, k, n) ns.loot.row(k).note = n ns.ui.editLoot(k) end", ns, k_legs, existing_note)
    ev(lua, """function(ns)
      local st = ns.ui.state("loot")
      st.edit.wname, st.edit.wclass = "Testcurse", "WARLOCK"
      st.edit.winner = ns.loot.member("Testcurse")
      ns.ui.redraw()
    end""", ns)
    check("required: why it changes" in text(panel(ns, "edNoteL")), label, "no-ov: existing note shows required label")
    check(panel(ns, "edNoteHelp") is None or not shown(panel(ns, "edNoteHelp")), label, "no-ov: existing note hides helper line")
    check(panel(ns, "edSave").IsEnabled(panel(ns, "edSave")), label, "no-ov: existing note enables Save only immediately")
    check(not text_problems(lua, ns), label, "no-ov: changed-filled zero text_problems", text_problems(lua, ns))

    # 6. Saving changed destination with note records override (overFrom + reason) and uploads reason in loot v2.
    click(panel(ns, "edSave"))
    check(not shown(ns.ui.lootPanel), label, "no-ov: save closes panel")
    saved = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.wname, r.overFrom, r.reason, r.note, r.method end", ns, k_legs)
    check(tuple(saved) == ("override", "Testcurse", "Testfrost", existing_note, existing_note, "MS"),
          label, "no-ov: changed destination saved via override path with note as reason", tuple(saved))
    cells = {text(body(ns, "r%dItN" % i)): (text(body(ns, "r%dWN" % i)), text(body(ns, "r%dM" % i)))
             for i in range(1, 10) if body(ns, "r%dItN" % i) is not None}
    check(cells["[Arcanist Leggings]"] == ("Testcurse", "Changed · was Testfrost"),
          label, "no-ov: This raid row shows new destination and Changed · was Testfrost", cells["[Arcanist Leggings]"])
    # Verify payload and encoded loot v2 outbox upload carry decision + reason + note.
    # Decide remaining undecided rows so markReady succeeds.
    import golden
    payload_item, outbox_str = ev(lua, """function(ns, k)
      local s = ns.loot.current()
      for _, r in ipairs(s.rows) do
        if not r.decision and not r.winner then
          if r.item == 17182 then ns.ml.council(r.k, "Testwin")
          else ns.ml.record(r.k, { decision = "ms-roll", name = "Testtotem" }) end
        end
      end
      local p = ns.loot.payload(s)
      local pItem
      for _, it in ipairs(p.items) do if it.k == k then pItem = it break end end
      local ok, err = ns.loot.markReady(s)
      assert(ok, "markReady failed: " .. tostring(err))
      local e = ns.outbox.get("loot:" .. s.id)
      return pItem, e.s
    end""", ns, k_legs)
    p_d = F._py(payload_item)
    check(outbox_str.startswith("!BF:loot:v2:"), label, "no-ov: outbox string is loot v2", outbox_str[:16])
    _, _, _, env = golden.decode(outbox_str)
    o_d = [it for it in env["p"]["items"] if it["k"] == k_legs][0]
    check(p_d.get("decision") == "override" and p_d.get("reason") == existing_note and p_d.get("note") == existing_note and p_d.get("wname") == "Testcurse",
          label, "no-ov: loot.payload carries override decision and reason", p_d)
    check(o_d.get("decision") == "override" and o_d.get("reason") == existing_note and o_d.get("note") == existing_note and o_d.get("wname") == "Testcurse",
          label, "no-ov: encoded loot v2 upload carries override decision and reason", o_d)

    # 7. Switching a decided player row to Disenchant also requires a note with proper placeholder and records override.
    ev(lua, "function(ns, k) ns.loot.row(k).note = nil ns.ui.editLoot(k) end", ns, k_legs)
    click(panel(ns, "edO6H"))  # Disenchant
    check(text(panel(ns, "edNote").ph) == "Why Disenchant gets it instead of Testcurse",
          label, "no-ov: Disenchant placeholder uses Disenchant and old winner", text(panel(ns, "edNote").ph))
    check(not panel(ns, "edSave").IsEnabled(panel(ns, "edSave")), label, "no-ov: Disenchant requires note")
    ev(lua, "function(ns) local eb = ns.ui.lootPanel.c.w.edNote eb:SetFocus() E2E_TYPE(eb, 'Nobody needed it after trade') end", ns)
    check(panel(ns, "edSave").IsEnabled(panel(ns, "edSave")), label, "no-ov: Disenchant enabled with note")
    click(panel(ns, "edSave"))
    r_de = ev(lua, "function(ns, k) local r = ns.loot.row(k) return r.decision, r.method, r.overFrom, r.reason end", ns, k_legs)
    check(tuple(r_de) == ("disenchant", "DE", "Testcurse", "Nobody needed it after trade"),
          label, "no-ov: Disenchant override recorded with reason", tuple(r_de))
    check(not errors(ns), label, "no-ov: zero errors", errors(ns))


def t_history_edit_officer(label):
    """Loot > History: officer Edit button, side panel with raid-only holders (no 'In that raid' heading), reason required, pending upload + clear on sync, member read-only."""
    g_orvik = F.PEOPLE["Testwin"][0]
    g_moon = F.PEOPLE["Testgrove"][0]
    g_frost = F.PEOPLE["Testfrost"][0]
    g_outsider = F.PEOPLE["Testblade"][0]  # in guild chars, NOT in this raid!

    loot_body = {"loot": [
        {"id": "loot_1", "event": "ev_mc_1", "group": 1, "boss": "Ragnaros", "item": 17107,
         "name": "Dragon's Blood Cape", "winner": g_orvik, "wname": "Testwin", "method": "MS",
         "at": F.at(1, 20, 41), "ed": None},
        {"id": "loot_2", "event": "ev_mc_1", "group": 1, "boss": "Sulfuron", "item": 16806,
         "name": "Felheart Belt", "winner": None, "wname": None, "method": "BANK",
         "at": F.at(1, 20, 10), "ed": None},
    ]}
    officer_body = {
        "notes": [],
        "lootNotes": [],
        "raidRosters": [{
            "event": "ev_mc_1",
            "members": [
                {"guid": g_orvik, "name": "Testwin", "class": "WARRIOR"},
                {"guid": g_moon, "name": "Testgrove", "class": "DRUID"},
                {"guid": g_frost, "name": "Testfrost", "class": "MAGE"},
            ],
        }],
    }

    def make_rt(officer):
        secs = [
            F.section("raids", "guild", F.T0 - 540, {"raids": F.RAIDS}),
            F.section("rosters", "guild", F.T0 - 540, F.rosters()),
            F.section("chars", "guild", F.T0 - 540, F.guild_chars()),
            F.section("receipts", "guild", F.T0 - 540, {"receipts": []}),
            F.section("loot", "guild", F.T0 - 540, loot_body),
            F.section("me", "chars:" + F.ME, F.T0 - 540, F.me_section()),
        ]
        if officer:
            secs.append(F.section("officer", "chars:" + F.ME, F.T0 - 540, officer_body))
        return F._runtime(label, feed_secs=secs, loot={"sessions": {"s1": F.loot_session()}, "current": "s1"})

    # --- 1. Non-officer (member): read-only, no Edit button, no officer header text ---
    lua_m, ns_m = make_rt(officer=False)
    ns_m.ui.show("loot", lua_m.table_from({"tab": "history"}))
    check(body(ns_m, "h1E") is None or not shown(body(ns_m, "h1E")), label, "member: no Edit button on History")
    check(text(body(ns_m, "hSiteSecR")) == "Last 4 weeks", label, "member: no officer header text", text(body(ns_m, "hSiteSecR")))
    mbr = rect(lua_m, ns_m.ui.win.bodyChild)
    msr = rect(lua_m, body(ns_m, "hSiteSecR"))
    check(abs((mbr[0] + mbr[2]) - (msr[0] + msr[2]) - 16) < 0.5,
          label, "member: History header subtitle has 16px right inset", mbr, msr)
    check(text(body(ns_m, "h2W")) == "Guild bank", label, "History Bank row renders 'Guild bank'", text(body(ns_m, "h2W")))
    # Direct API calls by non-officer are blocked.
    ev(lua_m, "function(ns) ns.ui.editHistoryLoot(ns.feed.lootHistory()[1]) end", ns_m)
    check(ns_m.ui.lootPanel is None or not shown(ns_m.ui.lootPanel), label, "member: History edit panel refuses to open")
    ok_m, err_m = ev(lua_m, "function(ns) return ns.loot.correctHistory(ns.feed.lootHistory()[1], { kind = 'bank' }, 'Valid reason') end", ns_m)
    check(ok_m is None and err_m == "perm", label, "member: correctHistory refused with perm", ok_m, err_m)

    # --- 2. Officer: Edit button shown, header text matches mockup ---
    lua, ns = make_rt(officer=True)
    ns.ui.show("loot", lua.table_from({"tab": "history"}))
    check(text(body(ns, "hSiteSecR")) == "Last 4 weeks · officers can edit who an item went to",
          label, "officer: header right text", text(body(ns, "hSiteSecR")))
    e1 = body(ns, "h1E")
    check(shown(e1) and text(e1.label) == "Edit" and e1.variant == "gold",
          label, "officer: History row has gold 'Edit' button", e1 and text(e1.label), e1 and e1.variant)
    check(not rects_overlap(rect(lua, body(ns, "h1M")), rect(lua, e1)), label, "officer: Method and Edit do not overlap")
    # History Edit button dimensions, vertical centering, right inset, and matching header subtitle right inset.
    hbr = rect(lua, ns.ui.win.bodyChild)
    her = rect(lua, e1)
    h1l = rect(lua, body(ns, "h1L"))
    h1_top = h1l[1] - 33
    hsr = rect(lua, body(ns, "hSiteSecR"))
    check(abs(her[2] - 48) < 0.5 and abs(her[3] - 19) < 0.5, label, "officer: History Edit button is 48x19", her)
    check(abs((her[1] - h1_top) - 7) < 0.5 and abs((h1l[1] - (her[1] + her[3])) - 7) < 0.5,
          label, "officer: History Edit button has 7px top/bottom padding in 33px row", her, h1_top, h1l)
    check(abs((hbr[0] + hbr[2]) - (her[0] + her[2]) - 16) < 0.5,
          label, "officer: History Edit button has 16px right inset", hbr, her)
    check(abs((hbr[0] + hbr[2]) - (hsr[0] + hsr[2]) - 16) < 0.5,
          label, "officer: History header subtitle has matching 16px right inset", hbr, hsr)

    # --- 3. Open side panel: positioned right of window, raid-only holders, no 'In that raid' heading ---
    click(e1)
    p = ns.ui.lootPanel
    check(shown(p), label, "History edit side panel opens")
    wr, pr = rect(lua, ns.ui.win), rect(lua, p)
    check(abs(pr[0] - (wr[0] + wr[2] + 16)) < 1.5 and abs(pr[1] - wr[1]) < 1.5,
          label, "History side panel positioned 16px right of window", wr, pr)
    check(text(panel(ns, "heRole")) == "History · officers", label, "panel header right label", text(panel(ns, "heRole")))
    check(text(panel(ns, "heRecL")) == "Recorded for", label, "Recorded for label")
    check("Ragnaros" in text(panel(ns, "heRecR")) and "MS" in text(panel(ns, "heRecR")),
          label, "Recorded for right metadata", text(panel(ns, "heRecR")))
    check(text(panel(ns, "heReasonL")) == "Reason · required" and text(panel(ns, "heReasonR")) == "3 to 200 characters",
          label, "Reason header labels")
    check(panel(ns, "heReasonH") is None or not shown(panel(ns, "heReasonH")),
          label, "removed 'Guild members see...' helper line is absent")
    check(panel(ns, "heInfo") is None or not shown(panel(ns, "heInfo")),
          label, "removed 'Choose a different holder...' callout box is absent")
    # Save and Cancel sit cleanly 12px below the visible bordered Reason box (heReasonBox) and panel height fits with 14px bottom padding.
    rb_wrap = panel(ns, "heReasonBox")
    check(rb_wrap is not None and shown(rb_wrap)
          and ev(lua, "function(ns) return ns.ui.lootPanel.c.w.heReason.box == ns.ui.lootPanel.c.w.heReasonBox end", ns),
          label, "Reason input wrapped in fixed-height container box heReasonBox")
    rr_box = rect(lua, rb_wrap)
    rr_bot_edge = rect(lua, rb_wrap.edges[2])
    sv_box = rect(lua, panel(ns, "heSave"))
    cn_box = rect(lua, panel(ns, "heCancel"))
    check(all(shown(rb_wrap.edges[i]) for i in (1, 2, 3, 4)) and abs(rr_box[3] - 52) < 1.0,
          label, "Reason box shows all 4 borders at crisp 52px height", rr_box)
    check(abs((sv_box[1] - (rr_bot_edge[1] + rr_bot_edge[3])) - 12) < 1.5 and abs(sv_box[1] - cn_box[1]) < 1.0,
          label, "Save and Cancel sit 12px below Reason box bottom border", rr_box, rr_bot_edge, sv_box, cn_box)
    check(abs((pr[1] + pr[3]) - (sv_box[1] + sv_box[3]) - 14) < 1.5 and abs(pr[3] - 455) < 1.5,
          label, "History panel height shrunk cleanly with 14px bottom padding", pr, sv_box)

    # Collect all visible text nodes inside the side panel.
    panel_texts = list(ev(lua, """function(ns)
      local out = {}
      for k, w in pairs(ns.ui.lootPanel.c.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    check(all("in that raid" not in t.lower() for t in panel_texts), label, "no 'In that raid' heading in panel", panel_texts)
    check(all("guild members see" not in t.lower() and "choose a different holder" not in t.lower() and "struck through" not in t.lower() and "overrid" not in t.lower() for t in panel_texts),
          label, "removed helper texts and override wording absent from History panel", panel_texts)
    check("Testwin" in panel_texts and "Testgrove" in panel_texts and "Testfrost" in panel_texts,
          label, "raid members listed in panel", panel_texts)
    check("Testblade" not in panel_texts, label, "non-raid guild character excluded from panel", panel_texts)
    check("Guild bank" in panel_texts and "Disenchant" in panel_texts, label, "Guild bank and Disenchant listed")
    check(text(panel(ns, "heC1N")) == "Testwin" and text(panel(ns, "heC1Cur")) == "current",
          label, "current holder marked 'current'", text(panel(ns, "heC1N")), text(panel(ns, "heC1Cur")))

    # Non-raid guild character is also rejected by the model even if passed directly.
    ok_nr, err_nr = ev(lua, "function(ns, g) return ns.loot.correctHistory(ns.feed.lootHistory()[1], { kind = 'char', guid = g, name = 'Testblade', class = 'ROGUE' }, 'Valid reason') end", ns, g_outsider)
    check(ok_nr is None and err_nr == "not-in-raid", label, "model rejects non-raid guild character", ok_nr, err_nr)

    # Search filter narrows inline list.
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heSearch, 'grove') end", ns)
    check(text(panel(ns, "heC1N")) == "Testgrove" and (panel(ns, "heC2N") is None or not shown(panel(ns, "heC2N"))),
          label, "search filters holder list to Testgrove", text(panel(ns, "heC1N")))
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heSearch, '') end", ns)

    # --- 4. Reason required & Save disabled until different holder + 3..200 chars ---
    save_btn = panel(ns, "heSave")
    check(not save_btn.IsEnabled(save_btn), label, "Save disabled while same holder and empty reason")
    # Pick a different holder (Testgrove, index 2 after current Testwin -> Testfrost sorted before Testgrove).
    pick_key = None
    for idx in range(1, 5):
        n = panel(ns, "heC%dN" % idx)
        if n is not None and shown(n) and text(n) == "Testgrove":
            pick_key = "heC%dH" % idx
            break
    check(pick_key is not None, label, "found Testgrove choice")
    click(panel(ns, pick_key))
    check(text(panel(ns, "heSel").label) == "Testgrove", label, "dropdown reflects selected holder Testgrove")
    check(panel(ns, "heInfo") is None or not shown(panel(ns, "heInfo")),
          label, "callout box stays absent after picking a new holder")
    diff_texts = list(ev(lua, """function(ns)
      local out = {}
      for _, w in pairs(ns.ui.lootPanel.c.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    check(all("struck through" not in t.lower() and "choose a different holder" not in t.lower() and "guild members see" not in t.lower() for t in diff_texts),
          label, "alternate wishlist-effect callout also absent when new holder picked", diff_texts)
    check(not save_btn.IsEnabled(save_btn), label, "Save still disabled with empty reason")
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heReason, 'no') end", ns)
    check(not save_btn.IsEnabled(save_btn), label, "Save disabled with <3 char reason")
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heReason, 'Testwin traded it to Testgrove after the raid.') end", ns)
    check(save_btn.IsEnabled(save_btn), label, "Save enabled with different holder and valid reason")

    # --- 5. Save marks pending, updates row, note tooltip shows reason, queues loot v2 corrections ---
    click(save_btn)
    check(not shown(p), label, "panel closes on Save")
    check(text(body(ns, "h1W")) == "Testgrove", label, "History row updated to new holder Testgrove", text(body(ns, "h1W")))
    check(shown(body(ns, "h1NI").img) and shown(body(ns, "h1NTip")), label, "note icon shown next to method")
    check(shown(body(ns, "hPendChip")) and text(body(ns, "hPendChip").label) == "1 edit pending upload",
          label, "pending chip says '1 edit pending upload'", body(ns, "hPendChip") and text(body(ns, "hPendChip").label))
    check(text(body(ns, "hPendHelp")) == "The note icon shows the reason for the edit.",
          label, "pending helper text matches mockup", text(body(ns, "hPendHelp")))
    g = lua.globals()
    g.E2E_ENTER(body(ns, "h1NTip"))
    tip = g.GameTooltip
    check(tip.IsVisible(tip) and "Testwin traded it to Testgrove after the raid." in text(tip.GetLine(tip, 2)),
          label, "note icon tooltip shows edit reason", text(tip.GetLine(tip, 1)), text(tip.GetLine(tip, 2)))
    g.E2E_LEAVE(body(ns, "h1NTip"))

    # Outbox carries a signed loot v2 corrections payload.
    ob_info = ev(lua, """function(ns)
      local e = ns.db().outbox["loot-edit:loot_1"]
      if not e then return nil end
      local ty, v, j = ns.decodeString(e.s)
      local c = j and j.p and j.p.corrections and j.p.corrections[1]
      return { state = e.state, ty = ty, v = v, lootId = c and c.lootId, to = c and c.to, reason = c and c.reason, envId = e.id }
    end""", ns)
    check(ob_info is not None and ob_info.ty == "loot" and ob_info.v == 2 and ob_info.lootId == "loot_1"
          and ob_info.to == g_moon and ob_info.reason == "Testwin traded it to Testgrove after the raid.",
          label, "outbox holds signed loot v2 correction", ob_info and dict(ob_info.items()))

    # --- 6. Pending clears once the site accepts the edit (receipt + updated feed) ---
    env_id = ob_info.envId
    updated_loot = {"loot": [
        {"id": "loot_1", "event": "ev_mc_1", "group": 1, "boss": "Ragnaros", "item": 17107,
         "name": "Dragon's Blood Cape", "winner": g_moon, "wname": "Testgrove", "method": "MS",
         "at": F.at(1, 20, 41), "ed": F.T0, "reason": "Testwin traded it to Testgrove after the raid."},
        loot_body["loot"][1],
    ]}
    updated_receipts = {"receipts": [{"id": env_id, "type": "loot", "ok": True, "applied": 1, "entries": [], "at": F.T0}]}
    sec_loot = F.section("loot", "guild", F.T0 + 10, updated_loot)
    sec_rcpt = F.section("receipts", "guild", F.T0 + 10, updated_receipts)
    ev(lua, """function(ns, s1, s2)
      ns.feed.offer(s1, "file")
      ns.feed.offer(s2, "file")
      ns.feed.verifyNow()
      ns.ui.redraw()
    end""", ns, lua.table_from(sec_loot), lua.table_from(sec_rcpt))
    check(ev(lua, "function(ns) return ns.loot.pendingHistoryEdits() end", ns) == 0,
          label, "pending count clears after Accepted receipt")
    check(body(ns, "hPendChip") is None or not shown(body(ns, "hPendChip")),
          label, "pending chip hidden once site accepts edit")
    check(text(body(ns, "h1W")) == "Testgrove" and shown(body(ns, "h1NI").img),
          label, "accepted row keeps new holder and note icon for reason")
    check(not text_problems(lua, ns), label, "History edit zero text_problems", text_problems(lua, ns))
    check(not errors(ns), label, "History edit zero errors", errors(ns))


def t_history_edit_fallback_and_refusal(label):
    """Loot > History: fallback holder list excludes current group roster & guild chars; refused edits show visible indicator + tooltip until dismissed or re-edited."""
    g_win = F.PEOPLE["Testwin"][0]
    g_grove = F.PEOPLE["Testgrove"][0]
    g_frost = F.PEOPLE["Testfrost"][0]
    g_tide = F.PEOPLE["Testtide"][0]
    g_blade = F.PEOPLE["Testblade"][0]   # on group 1 current roster + different event; NOT in ev_past_1
    g_wall = F.PEOPLE["Testwall"][0]     # on group 1 current roster only; NOT in ev_past_1

    loot_body = {"loot": [
        {"id": "loot_fb_1", "event": "ev_past_1", "group": 1, "boss": "Ragnaros", "item": 17107,
         "name": "Dragon's Blood Cape", "winner": g_win, "wname": "Testwin", "method": "MS",
         "at": F.at(1, 20, 41), "ed": None},
        {"id": "loot_fb_2", "event": "ev_past_1", "group": 1, "boss": "Sulfuron", "item": 16806,
         "name": "Felheart Belt", "winner": g_grove, "wname": "Testgrove", "method": "MS",
         "at": F.at(1, 20, 10), "ed": None},
        {"id": "loot_fb_other", "event": "ev_other_2", "group": 1, "boss": "Lucifron", "item": 16800,
         "name": "Arcanist Boots", "winner": g_blade, "wname": "Testblade", "method": "MS",
         "at": F.at(2, 20, 10), "ed": None},
    ]}
    # Officer feed WITHOUT raidRosters (matches live site before site deploy).
    officer_body = {"notes": [], "lootNotes": []}
    local_sess = {
        "id": "s_past",
        "event": "ev_past_1",
        "group": 1,
        "instance": "Molten Core",
        "startedAt": F.at(1, 19, 0),
        "rows": [{
            "k": "r_local_1",
            "item": 18821,
            "name": "Quick Strike Ring",
            "boss": "Majordomo",
            "winner": g_frost,
            "wname": "Testfrost",
            "method": "MS",
            "at": F.at(1, 20, 20),
            "ed": F.at(1, 20, 20),
            "rolls": [{"name": "Testtide", "guid": g_tide, "roll": 84, "kind": "MS"}],
        }],
    }

    secs = [
        F.section("raids", "guild", F.T0 - 540, {"raids": F.RAIDS}),
        F.section("rosters", "guild", F.T0 - 540, F.rosters()),
        F.section("chars", "guild", F.T0 - 540, F.guild_chars()),
        F.section("receipts", "guild", F.T0 - 540, {"receipts": []}),
        F.section("loot", "guild", F.T0 - 540, loot_body),
        F.section("me", "chars:" + F.ME, F.T0 - 540, F.me_section()),
        F.section("officer", "chars:" + F.ME, F.T0 - 540, officer_body),
    ]
    lua, ns = F._runtime(label, feed_secs=secs, loot={"sessions": {"s_past": local_sess}, "current": None})
    ns.ui.show("loot", lua.table_from({"tab": "history"}))

    # --- 1. Fallback holder list: ONLY current holder + same-event winners + matching local session winners/rollers ---
    names = list(ev(lua, """function(ns)
      local r = ns.feed.lootHistory()[1]
      local out = {}
      for _, h in ipairs(ns.loot.historyHolders(r)) do out[#out + 1] = h.name end
      return out
    end""", ns).values())
    check(names == ["Testwin", "Testfrost", "Testgrove", "Testtide"],
          label, "fallback historyHolders keeps only current holder, same-event winners, and local session winners/rollers", names)
    check("Testblade" not in names and "Testwall" not in names and "Testwar" not in names,
          label, "fallback excludes current group roster, other events, and guild-wide chars", names)

    # Panel displays the same fallback list + Guild bank & Disenchant, excluding current-group-roster-only Testwall.
    click(body(ns, "h1E"))
    panel_texts = list(ev(lua, """function(ns)
      local out = {}
      for _, w in pairs(ns.ui.lootPanel.c.w) do
        if w and w.IsVisible and w:IsVisible() and w.GetText then
          local t = w:GetText()
          if t and t ~= "" then out[#out + 1] = t end
        end
      end
      return out
    end""", ns).values())
    for want in ("Testwin", "Testfrost", "Testgrove", "Testtide", "Guild bank", "Disenchant"):
        check(want in panel_texts, label, "fallback panel lists " + want, panel_texts)
    check("Testwall" not in panel_texts and "Testblade" not in panel_texts,
          label, "fallback panel excludes current group roster members not in that raid", panel_texts)
    check(text(panel(ns, "heC1N")) == "Testwin" and text(panel(ns, "heC1Cur")) == "current",
          label, "fallback panel marks current holder 'current'")

    # Model rejects a character who is on the current group roster (ns.feed.roster(1)) but not in the fallback list.
    ok_r, err_r = ev(lua, "function(ns, g) return ns.loot.correctHistory(ns.feed.lootHistory()[1], { kind = 'char', guid = g, name = 'Testwall', class = 'WARRIOR' }, 'Valid reason') end", ns, g_wall)
    check(ok_r is None and err_r == "not-in-raid", label, "correctHistory rejects current-group-roster-only character", ok_r, err_r)
    ok_b, err_b = ev(lua, "function(ns, g) return ns.loot.correctHistory(ns.feed.lootHistory()[1], { kind = 'char', guid = g, name = 'Testblade', class = 'ROGUE' }, 'Valid reason') end", ns, g_blade)
    check(ok_b is None and err_b == "not-in-raid", label, "correctHistory rejects winner from a different event", ok_b, err_b)

    # --- 2. Refused edit (envelope error e.g. bad_envelope): row reverts to site holder, visible red chip + tooltip + Dismiss ---
    # Save an edit via the panel: Testwin -> Testgrove.
    pick_key = None
    for idx in range(1, 6):
        n = panel(ns, "heC%dN" % idx)
        if n is not None and shown(n) and text(n) == "Testgrove":
            pick_key = "heC%dH" % idx
            break
    check(pick_key is not None, label, "found Testgrove in fallback panel")
    click(panel(ns, pick_key))
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heReason, 'Traded after raid') end", ns)
    click(panel(ns, "heSave"))
    check(text(body(ns, "h1W")) == "Testgrove", label, "pending edit shows new holder before receipt")
    env_id = ev(lua, "function(ns) return ns.db().outbox['loot-edit:loot_fb_1'].id end", ns)

    # Site refuses the envelope with bad_envelope.
    sec_ref = F.section("receipts", "guild", F.T0 + 10, {
        "receipts": [{"id": env_id, "type": "loot", "ok": False, "error": "bad_envelope", "at": F.T0 + 10}]
    })
    ev(lua, """function(ns, s)
      ns.feed.offer(s, "file")
      ns.feed.verifyNow()
      ns.ui.redraw()
    end""", ns, lua.table_from(sec_ref))

    check(text(body(ns, "h1W")) == "Testwin", label, "refused edit keeps row showing site holder Testwin", text(body(ns, "h1W")))
    check(ev(lua, "function(ns) return ns.loot.pendingHistoryEdits() end", ns) == 0, label, "refused edit removed from pending count")
    check(ev(lua, "function(ns) return (ns.loot.refusedHistoryEdits()) end", ns) == 1, label, "refusedHistoryEdits reports 1")
    check(body(ns, "hPendChip") is None or not shown(body(ns, "hPendChip")), label, "pending chip hidden when refused")
    ref_chip = body(ns, "hRefChip")
    check(shown(ref_chip) and text(ref_chip.label) == "Edit refused",
          label, "red 'Edit refused' chip shown under table", ref_chip and text(ref_chip.label))
    check(shown(body(ns, "h1RefBar")), label, "refused row shows red left accent bar")
    check("bad_envelope" in text(body(ns, "hRefHelp")), label, "refused help text explains reason", text(body(ns, "hRefHelp")))
    g = lua.globals()
    g.E2E_ENTER(body(ns, "hRefTip"))
    tip = g.GameTooltip
    tip_lines = [text(tip.GetLine(tip, i)) for i in range(1, 5) if tip.GetLine(tip, i) is not None]
    check(tip.IsVisible(tip) and any("Dragon's Blood Cape" in ln for ln in tip_lines) and any("bad_envelope" in ln for ln in tip_lines),
          label, "refused chip tooltip shows item and reason", tip_lines)
    g.E2E_LEAVE(body(ns, "hRefTip"))
    check(not text_problems(lua, ns), label, "refused state zero text_problems", text_problems(lua, ns))

    # Dismiss clears the refusal indicator.
    click(body(ns, "hRefDismiss"))
    check(ev(lua, "function(ns) return (ns.loot.refusedHistoryEdits()) end", ns) == 0, label, "Dismiss clears refusedHistoryEdits")
    check(body(ns, "hRefChip") is None or not shown(body(ns, "hRefChip")), label, "Dismiss hides 'Edit refused' chip")
    check(body(ns, "h1RefBar") is None or not shown(body(ns, "h1RefBar")), label, "Dismiss hides row red accent bar")

    # --- 3. Refused edit via entry error (ok=true, entries=[{k, error='not_in_raid'}]) cleared when officer edits row again ---
    ok2, pe2 = ev(lua, "function(ns, g) return ns.loot.correctHistory(ns.feed.lootHistory()[1], { kind = 'char', guid = g, name = 'Testgrove', class = 'DRUID' }, 'Second attempt') end", ns, g_grove)
    check(ok2 is True, label, "second history edit queued")
    sec_ent_ref = F.section("receipts", "guild", F.T0 + 20, {
        "receipts": [{"id": pe2.envelopeId, "type": "loot", "ok": True, "applied": 0,
                      "entries": [{"k": pe2.k, "error": "not_in_raid"}], "at": F.T0 + 20}]
    })
    ev(lua, """function(ns, s)
      ns.feed.offer(s, "file")
      ns.feed.verifyNow()
      ns.ui.redraw()
    end""", ns, lua.table_from(sec_ent_ref))
    check(text(body(ns, "h1W")) == "Testwin", label, "entry-refused edit keeps site holder Testwin")
    check(shown(body(ns, "hRefChip")) and "wasn't in that raid" in text(body(ns, "hRefHelp")),
          label, "entry error refusal shown with human-readable reason", text(body(ns, "hRefHelp")))

    # Officer edits the row again (to Guild bank) -> clears refusal and shows pending chip.
    click(body(ns, "h1E"))
    click(panel(ns, "heSp1H"))  # Guild bank
    ev(lua, "function(ns) E2E_TYPE(ns.ui.lootPanel.c.w.heReason, 'Sent to guild bank instead') end", ns)
    click(panel(ns, "heSave"))
    check(ev(lua, "function(ns) return (ns.loot.refusedHistoryEdits()) end", ns) == 0, label, "re-editing row clears refusal")
    check(body(ns, "hRefChip") is None or not shown(body(ns, "hRefChip")), label, "re-editing row hides 'Edit refused' chip")
    check(shown(body(ns, "hPendChip")) and text(body(ns, "hPendChip").label) == "1 edit pending upload",
          label, "re-editing row shows pending upload chip")
    check(not text_problems(lua, ns), label, "fallback & refusal zero text_problems", text_problems(lua, ns))
    check(not errors(ns), label, "fallback & refusal zero errors", errors(ns))


def t_history_edit_panel_layout(label):
    """History edit panel Reason box borders, exact Reason-to-Save gap, bottom padding (short/long list, 200-char reason, error), and Loot UI polish alignments."""
    g_win = F.PEOPLE["Testwin"][0]
    loot_body = {"loot": [
        {"id": "loot_lay_1", "event": "ev_lay_1", "group": 1, "boss": "Ancient of Decay", "item": 17107,
         "name": "Dragon's Blood Cape", "winner": g_win, "wname": "Testwin", "method": "MS",
         "at": F.at(1, 20, 41), "ed": None},
    ]}

    def open_panel(n_members):
        mems = [{"guid": F.PEOPLE[nm][0], "name": nm, "class": F.PEOPLE[nm][1]} for nm, _, _, _ in F.ROSTER[:n_members]]
        secs = [
            F.section("raids", "guild", F.T0 - 540, {"raids": F.RAIDS}),
            F.section("rosters", "guild", F.T0 - 540, F.rosters()),
            F.section("chars", "guild", F.T0 - 540, F.guild_chars()),
            F.section("receipts", "guild", F.T0 - 540, {"receipts": []}),
            F.section("loot", "guild", F.T0 - 540, loot_body),
            F.section("me", "chars:" + F.ME, F.T0 - 540, F.me_section()),
            F.section("officer", "chars:" + F.ME, F.T0 - 540, {"notes": [], "lootNotes": [], "raidRosters": [{"event": "ev_lay_1", "members": mems}]}),
        ]
        lua, ns = F._runtime(label, feed_secs=secs, loot={"sessions": {"s1": F.loot_session()}, "current": "s1"})
        ns.ui.show("loot", lua.table_from({"tab": "history"}))
        # Saved-on-this-PC Delete button aligns with Site loot history Edit button & subtitle at 16px right inset.
        hbr = rect(lua, ns.ui.win.bodyChild)
        del_r = rect(lua, body(ns, "hS1X"))
        ed_r = rect(lua, body(ns, "h1E"))
        check(abs((hbr[0] + hbr[2]) - (del_r[0] + del_r[2]) - 16) < 0.5 and abs((del_r[0] + del_r[2]) - (ed_r[0] + ed_r[2])) < 0.5,
              label, "History Saved Delete button aligns with Edit button at 16px right inset", del_r, ed_r, hbr)
        click(body(ns, "h1E"))
        return lua, ns

    def check_reason_and_bottom(lua, ns, tag, expect_err=False):
        pr = rect(lua, ns.ui.lootPanel)
        wrap = panel(ns, "heReasonBox")
        eb = panel(ns, "heReason")
        sv = rect(lua, panel(ns, "heSave"))
        cn = rect(lua, panel(ns, "heCancel"))
        wb = rect(lua, wrap)
        # All 4 visible border edges are shown on the fixed-height container box and none on the inner EditBox.
        check(all(shown(wrap.edges[i]) for i in (1, 2, 3, 4)), label, tag + ": Reason box shows all 4 borders")
        check(all(not shown(eb.edges[i]) for i in (1, 2, 3, 4)), label, tag + ": inner multi-line EditBox hides duplicate borders")
        top_e = rect(lua, wrap.edges[1])
        bot_e = rect(lua, wrap.edges[2])
        left_e = rect(lua, wrap.edges[3])
        right_e = rect(lua, wrap.edges[4])
        check(abs(wb[3] - 52) < 0.5 and abs(top_e[1] - wb[1]) < 0.5 and abs((bot_e[1] + bot_e[3]) - (wb[1] + wb[3])) < 0.5,
              label, tag + ": Reason box borders span full 52px height", wb, top_e, bot_e)
        check(abs(left_e[0] - wb[0]) < 0.5 and abs((right_e[0] + right_e[2]) - (wb[0] + wb[2])) < 0.5,
              label, tag + ": Reason box left/right borders span full width", wb, left_e, right_e)
        if expect_err:
            err_r = rect(lua, panel(ns, "heErr"))
            check(abs((err_r[1] - (bot_e[1] + bot_e[3])) - 6) < 1.5,
                  label, tag + ": error text sits 6px below Reason box bottom border", bot_e, err_r)
            check(abs((sv[1] - (err_r[1] + err_r[3])) - 10) < 1.5 and abs(sv[1] - cn[1]) < 0.5,
                  label, tag + ": Save/Cancel sit 10px below error text", err_r, sv, cn)
        else:
            gap = sv[1] - (bot_e[1] + bot_e[3])
            check(12 <= gap <= 14 and abs(gap - 12) < 1.0 and abs(sv[1] - cn[1]) < 0.5,
                  label, tag + ": Save/Cancel sit 12px below Reason box bottom border", bot_e, sv, cn)
        bot_pad = (pr[1] + pr[3]) - (sv[1] + sv[3])
        check(abs(bot_pad - 14) < 1.0, label, tag + ": panel bottom padding is 14px below Save/Cancel", pr, sv)
        # Header title box leaves >=10px clearance before History · officers; search box has no double border inside picker box.
        hi_r = rect(lua, panel(ns, "heItem"))
        hr_r = rect(lua, panel(ns, "heRole"))
        check(not rects_overlap(hi_r, hr_r) and hi_r[0] + hi_r[2] <= hr_r[0] - 9.5,
              label, tag + ": header item box leaves >=10px clearance before History · officers", hi_r, hr_r)
        sb = panel(ns, "heSearch")
        check(all(not shown(sb.edges[i]) for i in (1, 2, 3, 4)), label, tag + ": heSearch has no double border inside picker")
        check(not text_problems(lua, ns), label, tag + ": zero text_problems", text_problems(lua, ns))
        check(not errors(ns), label, tag + ": zero errors", errors(ns))

    # 1. Short list (3 members)
    lua_s, ns_s = open_panel(3)
    check_reason_and_bottom(lua_s, ns_s, "short-3")

    # 2. Long list (10 members, scrollable) + 200-char reason wrapping inside fixed-height ScrollFrame + error shown
    lua_l, ns_l = open_panel(10)
    check_reason_and_bottom(lua_l, ns_l, "long-10-empty")
    check(shown(panel(ns_l, "heSbThumb")), label, "long-10: scrollbar shown for >5 raid members")
    # Type a 200-character reason: container stays 52px tall (never pushes into Save/Cancel) and ScrollFrame scrolls.
    long_reason = ("Traded after raid because original winner already had a better upgrade in bags. " * 3)[:200]
    ev(lua_l, "function(ns, t) E2E_TYPE(ns.ui.lootPanel.c.w.heReason, t) end", ns_l, long_reason)
    check(text(panel(ns_l, "heReason")) == long_reason, label, "long-10: 200-char reason accepted")
    check_reason_and_bottom(lua_l, ns_l, "long-10-200chars")
    scroll_range = ev(lua_l, "function(ns) return ns.ui.lootPanel.c.w.heReasonBox.scroll:GetVerticalScrollRange() end", ns_l)
    check(scroll_range > 0, label, "long-10: 200-char reason scrolls inside fixed 52px box", scroll_range)
    # Clicking container or scroll viewport focuses the multi-line EditBox, and OnCursorChanged keeps caret visible.
    focus_and_caret = ev(lua_l, """function(ns)
      local eb = ns.ui.lootPanel.c.w.heReason
      local wrap = ns.ui.lootPanel.c.w.heReasonBox
      local sf = wrap.scroll
      eb:ClearFocus()
      wrap:GetScript("OnMouseDown")(wrap)
      local f1 = eb:HasFocus()
      eb:ClearFocus()
      sf:GetScript("OnMouseDown")(sf)
      local f2 = eb:HasFocus()
      sf:SetVerticalScroll(0)
      local fn = eb:GetScript("OnCursorChanged")
      fn(eb, 0, -64, 1, 14)
      local sDown = sf:GetVerticalScroll()
      fn(eb, 0, -4, 1, 14)
      local sUp = sf:GetVerticalScroll()
      return f1, f2, sDown, sUp
    end""", ns_l)
    check(focus_and_caret[0] and focus_and_caret[1], label, "long-10: clicking container or scroll focuses heReason", focus_and_caret)
    check(focus_and_caret[2] > 0 and focus_and_caret[3] <= 4, label, "long-10: OnCursorChanged scrolls down and back up for caret", focus_and_caret)
    # Error shown: layout shifts cleanly and panel height grows to keep 14px bottom padding.
    ev(lua_l, "function(ns) ns.ui.state('loot').histEdit.err = 'Give a reason: 3 to 200 characters.' ns.ui.redraw() end", ns_l)
    check_reason_and_bottom(lua_l, ns_l, "long-10-error", expect_err=True)

    # 2b. Characters linkString multi-line container: shows text, 4 borders on container, accepts selection/focus.
    lua_b3, ns_b3 = F.build(label, "b3")
    ls_eb = body(ns_b3, "linkString")
    ls_box = body(ns_b3, "linkStringBox")
    check(ls_box is not None and shown(ls_box) and all(shown(ls_box.edges[i]) for i in (1, 2, 3, 4)),
          label, "b3: linkStringBox shows all 4 borders")
    check(all(not shown(ls_eb.edges[i]) for i in (1, 2, 3, 4)),
          label, "b3: linkString inner EditBox hides duplicate borders")
    ls_txt = text(ls_eb)
    check(ls_txt.startswith("!BF:link:v2:") and ls_eb.HasFocus(ls_eb), label, "b3: linkString shows text and has focus")
    ls_refocus = ev(lua_b3, """function(eb, wrap)
      eb:ClearFocus()
      wrap:GetScript("OnMouseDown")(wrap)
      return eb:HasFocus()
    end""", ls_eb, ls_box)
    check(ls_refocus, label, "b3: clicking linkStringBox focuses linkString")

    # 2c. This raid footer: older summary fits uncut on d1 and stays clear of ml.
    lua_d1, ns_d1 = F.build(label, "d1")
    ml_fs = body(ns_d1, "ml")
    old_fs = body(ns_d1, "older")
    ml_r = rect(lua_d1, ml_fs)
    old_r = rect(lua_d1, old_fs)
    check(not old_fs.IsTruncated(old_fs) and not ml_fs.IsTruncated(ml_fs), label, "d1: ml and older both fit uncut")
    check(ml_r[0] + ml_r[2] + 12 <= old_r[0] + 0.5, label, "d1: older stays clear of ml", ml_r, old_r)

    # 3. Review & send polish: stat cards span full body width and Needs-a-decision headers align with columns.
    lua_r, ns_r = F.build(label, "ml-d3")
    rbr = rect(lua_r, ns_r.ui.win.bodyChild)
    st4r = rect(lua_r, body(ns_r, "st4").bg)
    check(abs((rbr[0] + rbr[2]) - (st4r[0] + st4r[2])) < 0.5, label, "Review st4 right edge flush with body width", rbr, st4r)
    for idx, cell_key in ((1, "nd1ItI"), (2, "nd1B"), (3, "nd1Why")):
        hr = rect(lua_r, body(ns_r, "nhd%d" % idx))
        cw = body(ns_r, cell_key)
        cr = rect(lua_r, cw.frame if hasattr(cw, "frame") and cw.frame is not None else cw)
        check(abs(hr[0] - cr[0]) < 0.5, label, "Review Needs header %d aligned with column" % idx, hr, cr)
    check(not text_problems(lua_r, ns_r), label, "Review ml-d3 zero text_problems", text_problems(lua_r, ns_r))


def t_this_raid_clear_uploaded(label):
    """When out of a raid, This raid and Review & send only fall back to the last saved session if it still
    has un-uploaded work. Once fully uploaded (or 0 items and ended), This raid shows its clean empty state
    while the saved session stays in SavedVariables and History > Saved on this PC."""
    # Helper: make a clean raid runtime with one decided item in Molten Core.
    def make_raid():
        lua, ns = F._ml_rt(label)
        ev(lua, """function(ns)
          ns.loot.addRow({ item = 17063, name = 'Band of Accuria', quality = 5, boss = 'Ragnaros', wname = 'Testblade', method = 'MS' })
        end""", ns)
        return lua, ns

    # 1. Actively in a raid (loot.current() set & recording): This raid & Review & send show the current raid
    #    even after every item is marked ready and Accepted ("Uploaded").
    lua, ns = make_raid()
    ok = ev(lua, """function(ns)
      local s = ns.loot.current()
      local r = ns.loot.markReady(s)
      if not r then return false end
      local e = ns.outbox.get('loot:' .. s.id)
      e.state, e.entries = 'Accepted', {}
      return ns.loot.readyState(s) == 'uploaded' and ns.loot.status(s.rows[1], s) == 'uploaded'
    end""", ns)
    check(ok is True, label, "active raid: all items uploaded")
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(text(body(ns, "rec").label) == "Recording", label, "active raid: Recording chip shown even when uploaded")
    check(text(body(ns, "r1ItN")) == "[Band of Accuria]" and text(body(ns, "r1S").label) == "Uploaded",
          label, "active raid: uploaded row still shown while in raid")
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    check(text(body(ns, "st1N")) == "1" and shown(body(ns, "marked")), label, "active raid: Review & send still shows uploaded raid")

    # 2. Leave the raid (out of instance, not recording) with everything already uploaded:
    #    both when loot.current() still points at s and when loot.current() is nil, This raid and Review & send clear.
    harness.leave_instance(lua, "Eastern Kingdoms", 0)
    harness.zone_change(lua)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    ban = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Not recording yet." in ban and (body(ns, "r1ItN") is None or not shown(body(ns, "r1ItN"))),
          label, "left raid + fully uploaded (current still set): This raid shows empty state", ban[:200])
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    check(text(body(ns, "st1N")) == "0" and (body(ns, "marked") is None or not shown(body(ns, "marked"))),
          label, "left raid + fully uploaded: Review & send shows empty state", text(body(ns, "st1N")))
    check(ns.ui.lootSendBlocked() is True, label, "left raid + fully uploaded: send blocked")
    F._show(lua, ns, "home")
    h_txt = text(body(ns, "tile2Text"))
    check(h_txt.startswith("Not recording\nStarts in a raid") and "in the last list" not in h_txt,
          label, "Home Loot tracker clears old uploaded raid", h_txt)

    # Same when loot.current() is explicitly nil (stopped / cleared current) and sessions()[1] is fully uploaded.
    ev(lua, "function(ns) ns.loot.stop() end", ns)
    check(ev(lua, "function(ns) return ns.loot.current() == nil and ns.loot.displaySession() == nil end", ns) is True,
          label, "loot.current() nil + uploaded sessions()[1] -> displaySession() is nil")
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    ban2 = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("Not recording yet." in ban2 and (body(ns, "r1ItN") is None or not shown(body(ns, "r1ItN"))),
          label, "current nil + uploaded sessions()[1]: This raid shows empty state", ban2[:200])

    # 3. Saved session is NOT deleted from SavedVariables and still appears in History > Saved on this PC.
    kept = ev(lua, "function(ns) local L = ns.db().loot return L.sessions['m1'] ~= nil and #ns.loot.sessions() == 1 end", ns)
    check(kept is True, label, "fully uploaded session preserved in SavedVariables")
    ns.ui.show("loot", lua.table_from({"tab": "history"}))
    hist_txt = " ".join(ev(lua, SHOWN_TEXTS, ns.ui.canvas.body).values())
    check("saved on this pc" in hist_txt.lower() and "Molten Core" in hist_txt,
          label, "History > Saved on this PC still lists the uploaded session", hist_txt[:260])

    # 4. Officer edits a row AFTER upload (note edit in same second, with loot.current() nil):
    #    unsent change causes This raid and Review & send to show the session again until re-uploaded.
    ev(lua, """function(ns)
      local s = ns.loot.sessions()[1]
      ns.loot.edit(s.rows[1].k, { note = 'corrected after upload' })
    end""", ns)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(text(body(ns, "r1ItN")) == "[Band of Accuria]",
          label, "post-upload note edit while out of raid: This raid shows session again")
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    mr = foot(ns, "markReady")
    check(text(body(ns, "st1N")) == "1" and mr is not None and shown(mr) and mr.IsEnabled(mr),
          label, "post-upload edit while out of raid: Review & send allows re-uploading")

    # Re-upload -> Pending in outbox (not yet Accepted): still shown until Accepted.
    ev(lua, "function(ns) assert(ns.loot.markReady(ns.loot.sessions()[1])) end", ns)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(text(body(ns, "r1ItN")) == "[Band of Accuria]",
          label, "outbox Pending (not yet Accepted): This raid still shows session")
    # Accepted with an entry-level refusal -> still shown.
    ev(lua, """function(ns)
      local s = ns.loot.sessions()[1]
      local e = ns.outbox.get('loot:' .. s.id)
      e.state = 'Accepted'
      e.entries = { { k = s.rows[1].k, error = 'unknown_winner' } }
    end""", ns)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(text(body(ns, "r1ItN")) == "[Band of Accuria]" and text(body(ns, "r1S").label) == "Refused",
          label, "entry-level Refused on Accepted receipt: This raid still shows session")
    # Cleanly Accepted -> clears again.
    ev(lua, """function(ns)
      local s = ns.loot.sessions()[1]
      local e = ns.outbox.get('loot:' .. s.id)
      e.entries = {}
    end""", ns)
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(body(ns, "r1ItN") is None or not shown(body(ns, "r1ItN")),
          label, "re-uploaded and cleanly Accepted: This raid clears again")

    # 5. Removing an uploaded row creates an unsent deletion -> session shows until re-uploaded.
    ev(lua, "function(ns) local s = ns.loot.sessions()[1] ns.loot.remove(s.rows[1].k) end", ns)
    check(ev(lua, "function(ns) return ns.loot.displaySession() ~= nil and ns.loot.readyState(ns.loot.sessions()[1]) == 'needs' end", ns) is True,
          label, "removing an uploaded row counts as unsent work")
    ev(lua, """function(ns)
      local s = ns.loot.sessions()[1]
      assert(ns.loot.markReady(s))
      local e = ns.outbox.get('loot:' .. s.id)
      e.state, e.entries = 'Accepted', {}
    end""", ns)
    check(ev(lua, "function(ns) return ns.loot.displaySession() == nil end", ns) is True,
          label, "0 visible items after uploaded deletion -> displaySession() is nil")

    # 6. Raid disbanded BEFORE uploading (both with current nil and with current set + not recording):
    #    session MUST still show in This raid and Review & send so it can be reviewed and uploaded.
    lua2, ns2 = make_raid()
    harness.leave_instance(lua2, "Eastern Kingdoms", 0)
    harness.zone_change(lua2)
    ev(lua2, "function(ns) ns.loot.stop() end", ns2)
    ns2.ui.show("loot", lua2.table_from({"tab": "raid"}))
    check(text(body(ns2, "rec").label) == "Not recording" and text(body(ns2, "r1ItN")) == "[Band of Accuria]",
          label, "disbanded before upload (current nil): This raid still shows session")
    ns2.ui.show("loot", lua2.table_from({"tab": "review"}))
    mr2 = foot(ns2, "markReady")
    check(text(body(ns2, "st1N")) == "1" and mr2 is not None and shown(mr2) and mr2.IsEnabled(mr2),
          label, "disbanded before upload: Review & send still shows session ready to send")


def t_ml_traded_boss_loot_ui(label):
    """UI & layout test for traded/group-looted boss items: Loot tab banner, pre-ML guidance, auto-open on ML switch,
    Add / Add all / Dismiss buttons, long names, item tooltips, and /cmd loot add."""
    t_now = F.T_LOOT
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
    ev(lua, """function(ns)
      E2E_RAID = {
        { "Testchar", "MAGE", E2E_GUID, 2, false },
        { "Testlongsurname Member", "WARRIOR", "Player-4395-00000021", 0, false },
        { "Testblade", "ROGUE", "Player-4395-00000003", 0, false },
      }
      E2E_LOOT_METHOD = "group"
      E2E_ML_PARTY = nil
      E2E_ML_RAID = nil
      E2E_LEADER = true
      E2E_ITEMS = {
        [17107] = { "Dragon's Blood Cape", 4, 133767, 1 },
        [16799] = { "Arcanist Bindings", 4, 132609, 2 },
      }
      E2E_BAGS = { [0] = {} }
      E2E_TARGET_TRADE = {}
      E2E_NPC_NAME = nil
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
      -- Boss killed under Group Loot; long-surnamed member trades both items to RL.
      E2E_FIRE("ENCOUNTER_END", 1084, "Onyxia", 1, 40, 1)
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lBind = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r"
      E2E_FIRE("CHAT_MSG_LOOT", "Testlongsurname Member receives loot: " .. lCape .. ".")
      E2E_FIRE("CHAT_MSG_LOOT", "Testlongsurname Member receives loot: " .. lBind .. ".")
      E2E_NPC_NAME = "Testlongsurname Member"
      E2E_TARGET_TRADE = {
        [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 },
        [2] = { link = lBind, name = "Arcanist Bindings", icon = 132609, quality = 4 },
      }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_BAGS[0][1] = { itemID = 17107, hyperlink = lCape, stackCount = 1, isLocked = false }
      E2E_BAGS[0][2] = { itemID = 16799, hyperlink = lBind, stackCount = 1, isLocked = false }
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""", ns)

    # 1. Before switching to Master Loot: Loot > This raid banner prompts to switch to Master Loot; /ga loot shows disabled Add buttons + tooltip.
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(shown(body(ns, "bagBanner")), label, "traded-ui Loot banner shown before ML switch")
    check("Onyxia" in text(body(ns, "bagBannerText")) and "Master Loot" in text(body(ns, "bagBannerText")),
          label, "traded-ui pre-ML banner text", text(body(ns, "bagBannerText")))
    check(not text_problems(lua, ns), label, "traded-ui Loot tab pre-ML text_problems", text_problems(lua, ns))

    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot') end")
    bp = ns.ui.bagPopup
    check(bp is not None and shown(bp), label, "traded-ui /ga loot opens bagPopup")
    check(bagw(ns, "recGate") is not None and shown(bagw(ns, "recGate")), label, "traded-ui pre-ML guidance banner shown")
    add_all = bagw(ns, "recAddAll")
    add1 = bagw(ns, "br1Add")
    check(add_all is not None and not add_all.IsEnabled(add_all) and add1 is not None and not add1.IsEnabled(add1),
          label, "traded-ui Add buttons disabled before ML switch")
    # Item tooltip works on recoverable item row.
    tip_hit = bagw(ns, "br1Tip")
    check(tip_hit is not None, label, "traded-ui item tooltip hitbox present")
    lua.globals().E2E_ENTER(tip_hit)
    check(lua.globals().GameTooltip.IsShown(lua.globals().GameTooltip), label, "traded-ui item tooltip opens on hover")
    lua.globals().E2E_LEAVE(tip_hit)
    # Non-overlap check on row 1 (item name vs Add vs Dismiss) and zero text_problems even with long name & surname!
    r_n1 = rect(lua, bagw(ns, "br1N"))
    r_a1 = rect(lua, add1)
    r_x1 = rect(lua, bagw(ns, "br1Dismiss"))
    check(r_n1[0] + r_n1[2] <= r_a1[0] - 4 and r_a1[0] + r_a1[2] <= r_x1[0] - 2
          and not rects_overlap(r_n1, r_a1) and not rects_overlap(r_a1, r_x1),
          label, "traded-ui row 1 no overlap", r_n1, r_a1, r_x1)
    check(not text_problems(lua, ns), label, "traded-ui bagPopup pre-ML text_problems", text_problems(lua, ns))

    # 2. Switch to Master Loot while bagPopup is closed -> auto-opens bagPopup on Decide tab with enabled Add buttons!
    ns.ui.hideBagQueue()
    ev(lua, """function()
      E2E_LOOT_METHOD = "master"
      E2E_ML_PARTY = 0
      E2E_ML_RAID = 1
      E2E_RAID[1][5] = true
      E2E_FIRE("PARTY_LOOT_METHOD_CHANGED")
    end""")
    check(shown(bp) and bagw(ns, "recAddAll").IsEnabled(bagw(ns, "recAddAll")),
          label, "traded-ui switching to ML auto-opens bagPopup with enabled Add all button")
    check(bagw(ns, "recGate") is None or not shown(bagw(ns, "recGate")),
          label, "traded-ui pre-ML banner disappears once ML is on")
    check(not text_problems(lua, ns), label, "traded-ui bagPopup post-ML text_problems", text_problems(lua, ns))

    # Click single Add on item 1 -> item 1 moves to Decide · 1, item 2 stays under BOSS LOOT IN YOUR BAGS below!
    click(bagw(ns, "br1Add"))
    check(text(bagw(ns, "tabDecide")) == "Decide · 1" and bagw(ns, "br1Add") is not None and shown(bagw(ns, "br1Add")),
          label, "traded-ui single Add moves 1 item to Decide and keeps remaining candidate visible")
    check(not text_problems(lua, ns), label, "traded-ui mixed Decide + recoverable text_problems", text_problems(lua, ns))

    # Click Add all to queue for remaining item -> moves to Decide · 2, recoverable section disappears!
    click(bagw(ns, "recAddAll"))
    check(text(bagw(ns, "tabDecide")) == "Decide · 2" and (bagw(ns, "recAddAll") is None or not shown(bagw(ns, "recAddAll"))),
          label, "traded-ui Add all to queue moves remaining item to Decide")
    check(not text_problems(lua, ns), label, "traded-ui after Add all text_problems", text_problems(lua, ns))

    # 3. Verify Loot > This raid "Add to loot queue" button & /ga loot add & Dismiss button.
    ev(lua, """function(ns)
      ns.ui.hideBagQueue()
      local s = ns.loot.current()
      ns.loot.deleteSession(s.id)
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lBind = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r"
      E2E_NPC_NAME = "Testlongsurname Member"
      E2E_TARGET_TRADE = {
        [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 },
      }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""", ns)
    ns.ui.hideBagQueue()
    ns.ui.show("loot", lua.table_from({"tab": "raid"}))
    check(text(body(ns, "bagBannerBtn").label) == "Add to loot queue",
          label, "traded-ui Loot tab banner shows Add to loot queue when ML is on", text(body(ns, "bagBannerBtn").label))
    click(body(ns, "bagBannerBtn"))
    check(shown(bp) and text(bagw(ns, "tabDecide")) == "Decide · 1",
          label, "traded-ui clicking Add to loot queue on Loot tab queues and opens Decide")

    # 4. Verify Dismiss ("x") button removes a candidate and "/ga loot add" queues remaining items and opens Decide.
    ev(lua, """function(ns)
      ns.ui.hideBagQueue()
      local s = ns.loot.current()
      ns.loot.deleteSession(s.id)
      local lCape = "|cffa335ee|Hitem:17107::::::::60:::::|h[Dragon's Blood Cape]|h|r"
      local lBind = "|cffa335ee|Hitem:16799::::::::60:::::|h[Arcanist Bindings]|h|r"
      E2E_FIRE("CHAT_MSG_LOOT", "Testlongsurname Member receives loot: " .. lBind .. ".")
      E2E_NPC_NAME = "Testlongsurname Member"
      E2E_TARGET_TRADE = {
        [1] = { link = lCape, name = "Dragon's Blood Cape", icon = 133767, quality = 4 },
        [2] = { link = lBind, name = "Arcanist Bindings", icon = 132609, quality = 4 },
      }
      E2E_FIRE("TRADE_SHOW")
      E2E_FIRE("TRADE_TARGET_ITEM_CHANGED", 1)
      E2E_FIRE("TRADE_ACCEPT_UPDATE", 1, 1)
      E2E_FIRE("TRADE_CLOSED")
    end""", ns)
    check(shown(bp) and bagw(ns, "br1Dismiss") is not None and shown(bagw(ns, "br1Dismiss"))
          and bagw(ns, "br2Dismiss") is not None and shown(bagw(ns, "br2Dismiss")),
          label, "traded-ui both candidates shown before dismiss")
    click(bagw(ns, "br1Dismiss"))
    check((bagw(ns, "br2Dismiss") is None or not shown(bagw(ns, "br2Dismiss")))
          and bagw(ns, "br1Add") is not None and shown(bagw(ns, "br1Add")),
          label, "traded-ui Dismiss removes one candidate and leaves the other")
    ns.ui.hideBagQueue()
    ev(lua, "function() SlashCmdList[next(SlashCmdList)]('loot add') end")
    check(shown(bp) and text(bagw(ns, "tabDecide")) == "Decide · 1",
          label, "traded-ui /ga loot add queues remaining candidate and opens Decide")
    check(not text_problems(lua, ns), label, "traded-ui after /ga loot add text_problems", text_problems(lua, ns))
    check(not errors(ns), label, "traded-ui zero UI errors", errors(ns))


def t_missing_wishlist_warning(label):
    """BLO-136 owed warning: 'No wishlist data. /reload to load it' shows in raid session without wishlists on Loot UI and Sync page, and hides otherwise."""
    warn_text = "No wishlist data. /reload to load it"
    # 1. In raid session WITHOUT wishlists (d1): shown on Loot > This raid AND Sync page (all tabs).
    lua, ns = F.build(label, "d1")
    check(shown(body(ns, "wlWarn")) and warn_text in text(body(ns, "wlWarn").label),
          label, "wlWarn shown on Loot > This raid when in raid without wishlists")
    check(not text_problems(lua, ns), label, "wlWarn Loot > This raid zero text_problems", text_problems(lua, ns))
    ns.ui.show("sync", lua.table_from({"tab": "status"}))
    check(shown(body(ns, "wlWarn")) and warn_text in text(body(ns, "wlWarn").label),
          label, "wlWarn shown on Sync > Status when in raid without wishlists")
    check(not text_problems(lua, ns), label, "wlWarn Sync > Status zero text_problems", text_problems(lua, ns))
    ns.ui.show("sync", lua.table_from({"tab": "outbox"}))
    check(shown(body(ns, "wlWarn")) and warn_text in text(body(ns, "wlWarn").label),
          label, "wlWarn shown on Sync > Outbox when in raid without wishlists")
    # Also shown on boss master-loot popup and Loot in your bags when in raid without wishlists.
    lua_e, ns_e = F.build(label, "e")
    check(shown(popw(ns_e, "wlWarn")) and warn_text in text(popw(ns_e, "wlWarn").label),
          label, "wlWarn shown on boss master-loot popup without wishlists")
    ev(lua_e, "function(ns) ns.ui.showBagQueue('decide') end", ns_e)
    check(shown(ns_e.ui.bagPopup.c.w["wlWarn"]) and warn_text in text(ns_e.ui.bagPopup.c.w["wlWarn"].label),
          label, "wlWarn shown on Loot in your bags without wishlists")

    # 2. In raid session WITH wishlists (ml-d2 / ml-e): hidden on Loot > This raid, Sync page, boss popup, and bag queue.
    lua_w, ns_w = F._ml_rt(label, data=True)
    ns_w.ui.show("loot", lua_w.table_from({"tab": "raid"}))
    check(body(ns_w, "wlWarn") is None or not shown(body(ns_w, "wlWarn")),
          label, "wlWarn hidden on Loot > This raid when wishlists loaded")
    ns_w.ui.show("sync", lua_w.table_from({"tab": "status"}))
    check(body(ns_w, "wlWarn") is None or not shown(body(ns_w, "wlWarn")),
          label, "wlWarn hidden on Sync page when wishlists loaded")
    F.loot_frame(lua_w)
    F.ml_loot(lua_w, [F.CAPE])
    check(popw(ns_w, "wlWarn") is None or not shown(popw(ns_w, "wlWarn")),
          label, "wlWarn hidden on boss popup when wishlists loaded")

    # 3. NOT in a raid session (f1 / out of raid, no wishlists): hidden on Sync page and Loot > This raid.
    lua_f, ns_f = F.build(label, "f1")
    check(body(ns_f, "wlWarn") is None or not shown(body(ns_f, "wlWarn")),
          label, "wlWarn hidden on Sync page when not in a raid session")
    ns_f.ui.show("loot", lua_f.table_from({"tab": "raid"}))
    check(body(ns_f, "wlWarn") is None or not shown(body(ns_f, "wlWarn")),
          label, "wlWarn hidden on Loot > This raid when not in a raid session")


def t_blo138_confirm_ui(label):
    """BLO-138 UI tests: winner confirm popup, ML waiting view, pass transition, no-addon direct award, tooltips, and both popups."""
    # 1. Winner's confirmation popup (roll-off and uncontested rank), tooltips, minimize/restore, Want it & Pass.
    lua_r, ns_r = F._ml_rt(label, ml=False)
    pre_r = ev(lua_r, "function(ns) return ns.prefix end", ns_r)
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:cf0001:%d:1:92:R:Testchar::0::R:Testblade:ROGUE:74:B" % F.CAPE, "RAID", "Testwin-Testrealm")
    cfp = ns_r.ui.confirmPrompt
    check(shown(cfp), label, "blo138 winner confirm popup shown on MLC")
    cw = cfp.c.w
    check(text(cw["title"]) == "Confirm your wishlist item"
          and "[Dragon's Blood Cape]" in text(cw["item"])
          and "Testchar, you won the roll-off." in text(cw["why"])
          and "Wishlist rank 1 · your roll 92" in text(cw["detail"])
          and "Testblade" in text(cw["ask"]) and "(74)" in text(cw["ask"])
          and text(cw["want"].label) == "Want it" and text(cw["pass"].label) == "Pass"
          and "No time limit." in text(cw["footer"]),
          label, "blo138 winner roll-off confirm popup copy")
    # Item tooltip works on confirm popup
    ev(lua_r, "function(w) w:GetScript('OnEnter')(w) end", cw["itemTip"])
    check(lua_r.globals().GameTooltip.IsVisible(lua_r.globals().GameTooltip), label, "blo138 confirm popup item tooltip shown")
    ev(lua_r, "function(w) w:GetScript('OnLeave')(w) end", cw["itemTip"])
    # Minimize & restore
    click(cw["minimize"])
    check(shown(cfp) and shown(cw["cmRestore"]) and shown(cw["cmTip"]), label, "blo138 confirm popup minimized with tooltip")
    click(cw["cmRestore"])
    check(shown(cw["want"]) and shown(cw["pass"]), label, "blo138 confirm popup restored")
    # Clicking Want it closes popup and sends MLCA:Y
    lua_r.globals().E2E_TAKE_SENT()
    click(cw["want"])
    check(not shown(cfp), label, "blo138 Want it closes winner confirm popup")
    # Uncontested rank popup copy
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:cf0002:%d:3:0:S:Testchar::0::K:Testaxe:WARRIOR:6:B" % F.STAFF, "RAID", "Testwin-Testrealm")
    check(shown(cfp) and "wishlist rank 3" in text(cw["why"]) and "No roll was needed." in text(cw["detail"])
          and "next wishlist rank (6)" in text(cw["ask"]),
          label, "blo138 winner uncontested rank popup copy")
    # Next candidate after a pass popup copy
    lua_r.globals().E2E_DELIVER(pre_r, "MLCE:1:cf0002", "RAID", "Testwin-Testrealm")
    check(not shown(cfp), label, "blo138 MLCE closes winner popup")
    lua_r.globals().E2E_DELIVER(pre_r, "MLC:1:cf0003:%d:1:74:NR:Testchar:Testaxe:1:WARRIOR:R:Testwin:WARRIOR:38:B" % F.CAPE, "RAID", "Testwin-Testrealm")
    check(shown(cfp) and "you are next for this item." in text(cw["why"])
          and "Testaxe" in text(cw["detail"]) and "passed. You were the next-highest roller at wishlist rank 1 (roll 74)." in text(cw["detail"])
          and "Testwin" in text(cw["ask"]) and "(38)" in text(cw["ask"]),
          label, "blo138 next candidate after pass popup copy")
    check(not errors(ns_r), label, "blo138 winner popup zero UI errors", errors(ns_r))

    # 2. Master looter bag loot queue: waiting for answers, secondary waiting item, pass transition, and Ready to trade no-addon view.
    lua, ns = F._ml_rt(label, data=True)
    pre = ev(lua, "function(ns) return ns.prefix end", ns)
    for who in ("Testaxe", "Testblade", "Testwin", "Testspark"):
        lua.globals().E2E_DELIVER(pre, "MLY:1", "RAID", who + "-Testrealm")
    # Testcurse has NO addon comms -> will be direct-awarded when reached!
    F.loot_frame(lua)
    F.ml_loot(lua, [F.CAPE, F.STAFF, F.BINDINGS])
    # Put CAPE, STAFF, BINDINGS into bag queue directly via lootToSelf / bag queue helpers
    ev(lua, """function(ns)
      local ids = { 17107, 18842, 16799 }
      local q = ns.db().loot.bagQueue or {}
      ns.db().loot.bagQueue = q
      local s = ns.loot.current()
      for _, r in ipairs(s.rows) do
        r.inBags = true
        q[#q + 1] = {
          id = "bg_" .. r.k, sessionId = s.id, rowKey = r.k, itemId = r.item, itemName = r.name,
          itemLink = r.link or ("|cffa335ee|Hitem:" .. r.item .. "::::::::60:::::|h[" .. r.name .. "]|h|r"),
          quality = r.quality, icon = r.icon, isBoP = true, lootedAt = GetServerTime() - 720,
          ownerGuid = UnitGUID("player"), state = "pending",
        }
      end
      ns.ui.popup:Hide()
      ns.ui.showBagQueue("decide")
    end""", ns)
    k_cape = F.row_k(lua, ns, F.CAPE)
    k_staff = F.row_k(lua, ns, F.STAFF)
    # Start rank roll-off on CAPE and single-player confirm on STAFF
    ev(lua, "function(ns, ks) ns.ml.rankStart(ks) end", ns, k_staff)
    ev(lua, "function(ns, kc) ns.ml.rankStart(kc) end", ns, k_cape)
    for who, v in (("Testaxe", 92), ("Testblade", 74), ("Testwin", 38)):
        lua.globals().E2E_FIRE("CHAT_MSG_SYSTEM", "%s rolls %d (1-100)" % (who, v))
    bp = ns.ui.bagPopup
    bw = bp.c.w
    check(shown(bp) and shown(bw["cfWait"]) and "Waiting for" in text(bw["cfWait"]) and "Testaxe" in text(bw["cfWait"])
          and text(bw["cfNoLimit"]) == "No time limit"
          and text(bw["cfConfirm"].label) == "Confirm for them" and text(bw["cfPass"].label) == "Pass for them"
          and text(bw["co1N"]) == "Testaxe" and text(bw["co1St"]) == "Waiting for answer"
          and text(bw["co2N"]) == "Testblade" and text(bw["co2St"]) == "Next if they pass"
          and text(bw["co3N"]) == "Testwin" and text(bw["co3St"]) == "3rd roller",
          label, "blo138 ML bag queue waiting state matches mockup 2")
    # Secondary waiting item (Staff of Dominance) in Also in your bags has Confirm/Pass buttons and tooltip!
    check(shown(bw["bq1Wait"]) and "Testspark" in text(bw["bq1Wait"])
          and shown(bw["bq1Confirm"]) and shown(bw["bq1Pass"]) and shown(bw["bq1Tip"]),
          label, "blo138 secondary waiting item in Also in your bags")
    check(shown(bw["bq2Open"]) and text(bw["bq2Tag"]) == "Needs a decision",
          label, "blo138 undecided item in Also in your bags says Needs a decision")
    # Pass for Testaxe -> banner appears, order updates, Testblade is now waiting.
    click(bw["cfPass"])
    check(shown(bw["passBan"]) and "passed." in text(bw["passBan"].label) and "Testblade" in text(bw["passBan"].label)
          and text(bw["co1St"]) == "Passed" and text(bw["co2St"]) == "Waiting for answer" and text(bw["co3St"]) == "Next if they pass",
          label, "blo138 ML bag queue after pass matches mockup 3")
    # Confirm for Testblade -> moves CAPE to Ready to trade!
    click(bw["cfConfirm"])
    check(text(bw["tabTrade"]) == "Ready to trade · 1", label, "blo138 Confirm for them moves item to Ready to trade")

    # 3. Winner without addon: boss popup direct-award banner and Ready to trade no-addon banner + item note.
    lua_na, ns_na = F._ml_rt(label, data=True)
    # Testspark has NO addon comms -> direct award!
    F.loot_frame(lua_na)
    F.ml_loot(lua_na, [F.STAFF])
    click(popw(ns_na, "rollBtn"))
    check(shown(popw(ns_na, "allDone")) and "Awarded directly to" in text(popw(ns_na, "allDone").label)
          and "Testspark" in text(popw(ns_na, "allDone").label) and "don't have" in text(popw(ns_na, "allDone").label),
          label, "blo138 boss popup direct award banner for no-addon winner matches mockup 4")
    # Bag queue Ready to trade no-addon view
    lua_nb, ns_nb = F._ml_rt(label, data=True)
    F.loot_frame(lua_nb)
    F.ml_loot(lua_nb, [F.STAFF])
    ev(lua_nb, """function(ns)
      local s = ns.loot.current()
      local r = s.rows[1]
      r.inBags = true
      ns.db().loot.bagQueue = { {
        id = "bg_na", sessionId = s.id, rowKey = r.k, itemId = r.item, itemName = r.name,
        itemLink = "|cffa335ee|Hitem:" .. r.item .. "::::::::60:::::|h[" .. r.name .. "]|h|r",
        quality = r.quality, icon = r.icon, isBoP = true, lootedAt = GetServerTime() - 60,
        ownerGuid = UnitGUID("player"), state = "pending",
      } }
      ns.ui.popup:Hide()
      ns.ui.showBagQueue("decide")
    end""", ns_nb)
    click(ns_nb.ui.bagPopup.c.w["rollBtn"])
    nbw = ns_nb.ui.bagPopup.c.w
    check(shown(nbw["trDirect"]) and "Awarded directly to" in text(nbw["trDirect"].label)
          and "No confirmation popup was sent." in text(nbw["trDirect"].label)
          and shown(nbw["tr1I1Note"]) and text(nbw["tr1I1Note"]) == "Awarded directly · no addon",
          label, "blo138 Ready to trade no-addon banner and note match mockup 4")
    check(not errors(ns) and not errors(ns_na) and not errors(ns_nb), label, "blo138 ML views zero UI errors")


def t_invite_all_raid_loot(label):
    """Invite all converting a party to a raid sets Master Looter (player) then Rare threshold (3), one-shot, leader only."""
    def stub_loot_apis(lua, sync_master=False):
        lua.execute("""
          E2E_LOOT_CALLS = {}
          E2E_LOOT_METHOD = "group"
          E2E_LOOT_THRESHOLD = 2
          GetLootThreshold = function() return E2E_LOOT_THRESHOLD end
          SetLootMethod = function(m, who)
            E2E_LOOT_CALLS[#E2E_LOOT_CALLS + 1] = { "method", m, who }
            if %s then E2E_LOOT_METHOD = m end
          end
          SetLootThreshold = function(th)
            E2E_LOOT_CALLS[#E2E_LOOT_CALLS + 1] = { "threshold", th }
            E2E_LOOT_THRESHOLD = th
          end
        """ % ("true" if sync_master else "false"))

    def calls(lua):
        return [list(x.values()) for x in lua.globals().E2E_LOOT_CALLS.values()]

    # 1. Leader party -> raid (async WoW flow: ConvertToRaid -> GROUP_ROSTER_UPDATE -> SetLootMethod -> PARTY_LOOT_METHOD_CHANGED -> SetLootThreshold(3)).
    lua, ns = invite_rt(label)
    stub_loot_apis(lua, sync_master=False)
    g = lua.globals()
    set_group(lua, "party", ("Testchar", "Testwin", "Testwall"), leader=True)
    ev(lua, "function(ns) ns.ui.redraw() end", ns)
    click(invite_btn(ns))
    check(g.E2E_CONVERTED == 1 and calls(lua) == [], label, "raid-loot waits for raid conversion before SetLootMethod", calls(lua))
    set_group(lua, "raid", ("Testchar", "Testwin", "Testwall"), leader=True)
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(calls(lua) == [["method", "master", "Testchar"]], label, "raid-loot calls SetLootMethod('master', me) once raid forms", calls(lua))
    lua.execute("E2E_LOOT_METHOD = 'master'")
    g.E2E_FIRE("PARTY_LOOT_METHOD_CHANGED")
    check(calls(lua) == [["method", "master", "Testchar"], ["threshold", 3]],
          label, "raid-loot calls SetLootThreshold(3) after master loot settles", calls(lua))
    check(ev(lua, "function(ns) return ns.ui.pendingRaidLoot() end", ns) is None, label, "raid-loot clears pending state once applied")

    # 2. Later manual change is NEVER overwritten!
    lua.execute("E2E_LOOT_METHOD = 'group' E2E_LOOT_THRESHOLD = 4")
    g.E2E_FIRE("PARTY_LOOT_METHOD_CHANGED")
    g.E2E_FIRE("GROUP_ROSTER_UPDATE")
    g.E2E_ADVANCE(10)
    check(calls(lua) == [["method", "master", "Testchar"], ["threshold", 3]],
          label, "raid-loot never fights later manual loot method or threshold change", calls(lua))

    # 3. Solo -> 4 invites -> someone joins -> converts to raid (sync SetLootMethod stub).
    lua2, ns2 = invite_rt(label)
    stub_loot_apis(lua2, sync_master=True)
    g2 = lua2.globals()
    click(invite_btn(ns2))
    g2.E2E_ADVANCE(5)
    check(calls(lua2) == [], label, "raid-loot solo before join does not touch loot settings")
    set_group(lua2, "party", ("Testchar", "Testwin"), leader=True)
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(g2.E2E_CONVERTED == 1 and calls(lua2) == [], label, "raid-loot solo->party waits for raid")
    set_group(lua2, "raid", ("Testchar", "Testwin"), leader=True)
    g2.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(calls(lua2) == [["method", "master", "Testchar"], ["threshold", 3]],
          label, "raid-loot solo->party->raid applies master loot and Rare threshold", calls(lua2))

    # 4. Already in a raid (leader clicks Invite all): must NOT call SetLootMethod or SetLootThreshold.
    lua3, ns3 = invite_rt(label)
    stub_loot_apis(lua3, sync_master=True)
    g3 = lua3.globals()
    set_group(lua3, "raid", ("Testchar", "Testwin"), leader=True)
    ev(lua3, "function(ns) ns.ui.redraw() end", ns3)
    click(invite_btn(ns3))
    g3.E2E_FIRE("GROUP_ROSTER_UPDATE")
    g3.E2E_ADVANCE(10)
    check(g3.E2E_CONVERTED == 0 and calls(lua3) == [],
          label, "raid-loot does nothing when already in a raid", calls(lua3))

    # 5. Non-leader (party member or raid assistant): must NOT call SetLootMethod or SetLootThreshold.
    lua4, ns4 = invite_rt(label)
    stub_loot_apis(lua4, sync_master=True)
    g4 = lua4.globals()
    set_group(lua4, "raid", ("Testwin", "Testchar"), leader=False, assist=True)
    ev(lua4, "function(ns) ns.ui.redraw() end", ns4)
    click(invite_btn(ns4))
    g4.E2E_FIRE("GROUP_ROSTER_UPDATE")
    g4.E2E_ADVANCE(5)
    check(calls(lua4) == [], label, "raid-loot does nothing for non-leader raid assistant", calls(lua4))

    # 6. Leaving group or losing leadership before raid forms clears pending state safely.
    lua5, ns5 = invite_rt(label)
    stub_loot_apis(lua5, sync_master=True)
    g5 = lua5.globals()
    set_group(lua5, "party", ("Testchar", "Testwin"), leader=True)
    ev(lua5, "function(ns) ns.ui.redraw() end", ns5)
    click(invite_btn(ns5))
    check(ev(lua5, "function(ns) return ns.ui.pendingRaidLoot() ~= nil end", ns5) is True, label, "raid-loot armed on convert")
    set_group(lua5, "none", ())
    g5.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(ev(lua5, "function(ns) return ns.ui.pendingRaidLoot() end", ns5) is None, label, "raid-loot cleared when leaving group")
    set_group(lua5, "raid", ("Testchar", "Testwin"), leader=True)
    g5.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(calls(lua5) == [], label, "raid-loot does not fire on a later raid after leaving group", calls(lua5))

    # 7. Error safety: pcall absorbs errors from SetLootMethod / SetLootThreshold cleanly.
    lua6, ns6 = invite_rt(label)
    lua6.execute("SetLootMethod = function() error('blocked') end SetLootThreshold = function() error('blocked') end")
    g6 = lua6.globals()
    set_group(lua6, "party", ("Testchar", "Testwin"), leader=True)
    ev(lua6, "function(ns) ns.ui.redraw() end", ns6)
    click(invite_btn(ns6))
    set_group(lua6, "raid", ("Testchar", "Testwin"), leader=True)
    g6.E2E_FIRE("GROUP_ROSTER_UPDATE")
    check(ev(lua6, "function(ns) return ns.ui.pendingRaidLoot() end", ns6) is None and not errors(ns6),
          label, "raid-loot pcall absorbs SetLootMethod error cleanly")


TESTS = [t_fixtures, t_window_size_stable, t_chrome, t_sync_now, t_sync_now_secure_reload, t_own_dialogs, t_resize_grip, t_scale_migration, t_home, t_home_full, t_home_next_raid_count_line, t_instance_icons, t_roleless_flag, t_sync_fresh_chip_padding, t_review_stat_padding, t_first_run, t_characters,
         t_characters_merged, t_characters_merged_local_unchanged, t_characters_merged_main, t_characters_no_feed,
         t_link, t_link_url, t_close_buttons, t_loot_model, t_loot_raid_instance, t_review_no_raid, t_page_error_keeps_window, t_sync_freshness, t_role_counts, t_role_counts_roster_header, t_role_counts_golden, t_signup_role, t_signup_role_char, t_signup_dps_type, t_roster_roles_dps, t_roster_role_icons, t_raids, t_all_raids_long_names, t_loot, t_loot_table_columns, t_this_raid_edit_button, t_this_raid_edit_no_override, t_this_raid_clear_uploaded, t_history_edit_officer, t_history_edit_fallback_and_refusal, t_history_edit_panel_layout, t_review_send, t_popup_toast, t_sync_page, t_sync_retry_view, t_settings,
         t_first_run_pages, t_text_fits, t_text_spots, t_tooltip_scale, t_scale_model, t_no_leftovers, t_no_bottom_close,
         t_ml_popup, t_ml_popup_decided_layout, t_ml_popup_change_decided, t_ml_frame_backdrop, t_ml_bag_loot_popup_and_dialog, t_ml_bag_loot_auto_open_and_space_winner, t_ml_bag_msos_award_and_recipe, t_ml_bag_timer_expiry, t_ml_traded_boss_loot_ui, t_ml_priest_warlock_popup_and_timer, t_ml_rounds, t_ml_prompt, t_ml_tracker, t_ml_edit_and_rolls, t_ml_skip_reason, t_ml_review, t_ml_settings, t_ml_fixes_pr51, t_ml_bind_and_dismiss,
         t_item_tooltip_helper_priority, t_item_tooltips_popups, t_item_tooltips_loot_window,
         t_minimap_button, t_minimap_drag, t_minimap_clicks, t_minimap_setting, t_minimap_guards,
         t_button_styles, t_static_raids, t_fonts, t_card_subtitle, t_small_text, t_side_status,
         t_bright_buttons, t_characters_last_upload, t_characters_link_actions, t_site_data_time, t_contrast_tokens,
         t_raids_no_past_tab, t_invite_all_visibility, t_invite_all_redraw, t_invite_all_secret_flags, t_invite_all_who, t_invite_all_convert, t_invite_all_raid_loot, t_settings_characters,
         t_invite_all_sequential, t_invite_all_onupdate, t_invite_all_solo_to_raid, t_invite_all_group_match,
         t_invite_all_joined_midway, t_invite_all_cancel, t_invite_all_errors, t_roster_in_group_color,
         t_roster_self_frame, t_invite_all_realm_names, t_invite_all_guild_roster_ask, t_invite_all_unreadable,
         t_invite_all_replies, t_missing_wishlist_warning, t_blo138_confirm_ui]


def main():
    del failures[:]
    for label in LABELS:
        for t in TESTS:
            try:
                t(label)
            except Exception as e:  # a crash is a failure with its test name
                import traceback
                failures.append("%s %s crashed: %s\n%s" % (label, t.__name__, e, traceback.format_exc()))
    if failures:
        for f in failures[:60]:
            print("FAIL", f)
        raise AssertionError("%d UI check(s) failed" % len(failures))
    print("ui tests passed (%d tests x %d runtimes)" % (len(TESTS), len(LABELS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
