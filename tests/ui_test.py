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


def rect(lua, o):
    return tuple(lua.globals().E2E_RECT(o))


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
SIZES = {"a": (940, 640), "a2": (940, 640), "b1": (940, 640), "b2": (940, 640), "b3": (940, 640), "b4": (940, 640), "b5": (940, 720),
         "c1": (940, 680), "c2": (940, 680), "c3": (980, 680), "d1": (1000, 660), "d2": (1000, 660), "d3": (1000, 660),
         "f1": (980, 620), "settings": (940, 640), "home-full": (940, 640), "b5-url": (940, 720), "f1-outbox": (980, 620),
         "f1-log": (980, 620)}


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


# ---------------------------------------------------------------- chrome: sidebar, header, tabs, footer
def t_chrome(label):
    lua, ns = F.build(label, "a")
    labels = [text(side(ns, "nav%dLabel" % i)) for i in range(1, 7)]
    check(labels == ["Home", "Characters", "Raids & Signups", "Loot", "Sync", "Settings"], label, "nav order", labels)
    ys = [rect(lua, side(ns, "nav%dLabel" % i))[1] for i in range(1, 7)]
    check(ys == sorted(ys) and ys[1] - ys[0] > 29, label, "nav rows stacked 30 px", ys)
    check(shown(side(ns, "nav1Bar")) and not shown(side(ns, "nav2Bar")), label, "active bar on Home only")
    bar = rect(lua, side(ns, "nav1Bar"))
    check(abs(bar[2] - 2) < .01 and abs(bar[0] - win_px(lua, ns)[0]) < 1, label, "2 px crimson bar at the left edge", bar)
    check(text(side(ns, "brand")) == "GUILD ADDON" and text(side(ns, "version")).startswith("Guild addon "), label, "brand from ns.title")
    check(text(side(ns, "nav2Tag").label) == "2", label, "Characters badge counts not linked + relink", text(side(ns, "nav2Tag").label))
    check(text(side(ns, "nav3Tag").label) == "1", label, "Raids badge: one unanswered upcoming raid")
    check(shown(side(ns, "nav5Dot")), label, "Sync dot when nothing waits")
    check(text(foot(ns, "text")) == "/ga to open · drag the title to move", label, "footer hint", text(foot(ns, "text")))
    # switching pages
    click(side(ns, "nav3"))
    check(ns.ui.current == "raids" and text(head(ns, "title")) == "Raids & Signups", label, "nav switches page")
    check(shown(side(ns, "nav3Bar")) and not shown(side(ns, "nav1Bar")), label, "active bar moves")
    tab2 = head(ns, "tab2Hit")
    click(tab2)
    check(ns.ui.pst.raids.tab == "mine", label, "tab click")
    check(shown(head(ns, "tab2Bar")) and not shown(head(ns, "tab1Bar")), label, "gold underline on the active tab")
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
    click(foot(ns, "sync"))
    check(g.E2E_POPUP == ns.ui.SYNC_POPUP, label, "Sync now asks first", g.E2E_POPUP)
    check(not g.E2E_RELOADED, label, "no reload before the confirm")
    ev(lua, "function(ns) StaticPopupDialogs[ns.ui.SYNC_POPUP].OnAccept() end", ns)
    check(g.E2E_RELOADED == 1, label, "confirm reloads")
    lua.execute("E2E_POPUP = nil E2E_COMBAT = true")
    g.E2E_FIRE("PLAYER_REGEN_DISABLED")
    check(not foot(ns, "sync").IsEnabled(foot(ns, "sync")), label, "Sync now disabled in combat")
    check(ev(lua, "function(ns) return ns.ui.syncNow() end", ns) is False and g.E2E_POPUP is None, label, "never in combat")
    lua.execute("E2E_COMBAT = false")
    ev(lua, "function(ns) StaticPopupDialogs[ns.ui.SYNC_POPUP].OnAccept() end", ns)
    check(g.E2E_RELOADED == 2, label, "reload after combat")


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
    check(text(body(ns, "tile2Chip").label) == "Idle", label, "loot tile idle")
    names = [text(body(ns, "up%dName" % i)) for i in (1, 2, 3)]
    check(names == ["Molten Core", "Blackwing Lair", "Upper Blackrock Spire"], label, "next 3 raids", names)
    xs = [rect(lua, body(ns, "up%dDay" % i))[0] for i in (1, 2, 3)]
    check(len(set(round(x) for x in xs)) == 1, label, "date column aligned", xs)
    check(text(body(ns, "up1St").label) == "Signed up · Testchar", label, "signed chip", text(body(ns, "up1St").label))
    sign = body(ns, "up2StBtn")
    check(shown(sign) and text(sign.label) == "Sign up", label, "Sign up button for BWL")
    check(text(body(ns, "up3St").label) == "Static roster · on Bench", label, "bench chip")
    check(text(body(ns, "ch1Note")) == "playing now", label, "characters list")
    check(text(body(ns, "chSecR")) == "This WoW account: 5 characters", label, "quiet account label", text(body(ns, "chSecR")))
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
    check(ns.ui.current == "chars" and ns.ui.pst.chars.tab == "link", label, "goes to the link tab")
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
    check(text(body(ns, "chSecR")) == "This WoW account: 50 characters", label, "account label", text(body(ns, "chSecR")))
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
    check(text(body(ns, "r1Act").label) == "Relink...", label, "Relink button for the current character")
    xs = [rect(lua, body(ns, "r%dLevel" % i))[0] for i in range(1, 6)]
    check(len(set(round(x) for x in xs)) == 1, label, "level column aligned")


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
    check(text(body(ns, "card1St").label) == "Testchar · Holy", label, "card status", text(body(ns, "card1St").label))
    check(shown(body(ns, "card2Sign")) and shown(body(ns, "card2Roster")), label, "card buttons")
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
    # the string carries the spec only; the site derives the role from it (wire format unchanged)
    p = ev(lua, "function(ns, s) local _, _, j = ns.decodeString(s) local t = {} for k in pairs(j.p) do t[#t + 1] = k end table.sort(t) return table.concat(t, ',') end", ns, e.s)
    check(p == "group,level,note,op,spec", label, "signup payload fields (no role)", p)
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
    # R3 (item 3): my own character stands out: gold name, a tint from the palette and a You chip
    me_n = body(ns, "g1m4N")
    check(text(me_n) == "Testchar", label, "my row", text(me_n))
    gold = tuple(round(v, 3) for v in ev(lua, "function(ns) return { ns.ui.K.col('gold') } end", ns).values())[:3]
    col = tuple(round(v, 3) for v in me_n.GetTextColor(me_n))[:3]
    check(col == gold, label, "my name in gold", col, gold)
    other = body(ns, "g1m1N")
    check(tuple(round(v, 3) for v in other.GetTextColor(other))[:3] != gold, label, "others keep class colours")
    you, tint = body(ns, "g1m4You"), body(ns, "g1m4Me")
    check(you is not None and shown(you.bg) and text(you.label) == "You", label, "You chip")
    check(tint is not None and shown(tint), label, "my row tinted")
    check(body(ns, "g1m1You") is None or not shown(body(ns, "g1m1You").bg), label, "no chip on other rows")
    tr, gr = rect(lua, tint), rect(lua, body(ns, "g1").bg)
    check(tr[0] >= gr[0] - EPS and tr[0] + tr[2] <= gr[0] + gr[2] + EPS, label, "tint inside the group box")
    nr, yr = rect(lua, me_n), rect(lua, you.bg)
    check(nr[0] + nr[2] <= yr[0] + EPS, label, "name left of the chip")
    click(head(ns, "tab2Hit"))
    idx = [i for i in range(1, 40) if body(ns, "s%dN" % i) is not None and shown(body(ns, "s%dN" % i)) and text(body(ns, "s%dN" % i)) == "Testchar"]
    check(idx and shown(body(ns, "s%dYou" % idx[0]).bg) and shown(body(ns, "s%dMe" % idx[0])), label, "You chip on the Signups tab")
    click(head(ns, "tab1Hit"))
    check(all(body(ns, "g%d" % g) is not None for g in range(1, 9)), label, "8 groups for 40")
    check(text(body(ns, "poolH")) == "SIGNUPS" and text(body(ns, "poolN")) == "1 not placed", label, "Signups pool")
    check(shown(body(ns, "poolNote")), label, "no notes for members")
    g1 = [rect(lua, body(ns, "g%d" % g).bg) for g in (1, 2, 3, 4)]
    check(len(set(round(r[1]) for r in g1)) == 1 and abs(g1[0][2] - g1[3][2]) < 1, label, "group boxes in a row")
    click(head(ns, "rBack"))
    check(ns.ui.pst.raids.view is None, label, "Back to raids")


def t_loot(label):
    lua, ns = F.build(label, "d1")
    check(text(body(ns, "rec").label) == "Recording", label, "recording chip")
    check(text(body(ns, "r1It" + "N")) == "[Band of Accuria]", label, "newest first", text(body(ns, "r1ItN")))
    stat = [text(body(ns, "r%dS" % i).label) for i in (1, 3, 5, 10)]
    check(stat == ["Pending upload", "Needs winner", "Edited · pending", "Uploaded"], label, "status chips", stat)
    check(text(body(ns, "r1M")) == "MS roll 96", label, "method with roll")
    check(text(body(ns, "r3WN")) == "- pick a winner", label, "needs winner cell")
    check(shown(body(ns, "r1E")) and shown(head(ns, "addRow")), label, "ML edits")
    check(text(side(ns, "nav4Tag").label) == "12", label, "red loot badge", text(side(ns, "nav4Tag").label))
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
    check(head(ns2, "addRow") is None or not shown(head(ns2, "addRow")), label, "raider: no Add a row")
    check("read-only" in text(body(ns2, "ml")), label, "raider: read-only line")
    ev(lua2, "function(ns) ns.ui.editLoot('%016x') end" % (0xA000 + 11), ns2)
    check(over(ns2, "edBox") is None or not shown(over(ns2, "edBox")), label, "raider: no edit panel")
    ns2.ui.show("loot", lua2.table_from({"tab": "review"}))
    mr = foot(ns2, "markReady")
    check(not mr.IsEnabled(mr), label, "raider: can't send")


def t_review_send(label):
    lua, ns = F.build(label, "d3")
    mr = foot(ns, "markReady")
    check(shown(mr) and not mr.IsEnabled(mr), label, "Mark ready disabled while a row needs a winner")
    check(text(body(ns, "st3N")) == "1" and text(body(ns, "st4N")) == "1", label, "counts", text(body(ns, "st3N")), text(body(ns, "st4N")))
    check("has no winner" in text(body(ns, "ck1").label), label, "blocking check first")
    check(text(foot(ns, "text")).startswith("Sends as one signed loot list from Testchar"), label, "review footer")
    # Fix -> d2 with the best roll suggested -> Save
    click(body(ns, "ck1Act"))
    st = ns.ui.pst.loot
    check(st.tab == "raid" and st.edit is not None and st.edit.wname == "Teststorm", label, "Fix opens the panel with the top roll", st.edit and st.edit.wname)
    check(text(over(ns, "edWinner").label) == "Teststorm", label, "winner dropdown")
    sel = over(ns, "edR1Sel")
    check(shown(sel), label, "top roll selected")
    check(over(ns, "edGive") is None or not shown(over(ns, "edGive")), label, "no Give while the loot window is closed")
    click(over(ns, "edSave"))
    check(st.edit is None, label, "Save closes", errors(ns))
    r = ev(lua, "function(ns) local s = ns.loot.current() for _, r in ipairs(s.rows) do if r.name == 'Crown of Destruction' then return r.wname, r.method, ns.loot.status(r, s) end end end", ns)
    check(tuple(r) == ("Teststorm", "MS", "pending"), label, "row edited", tuple(r))
    ns.ui.show("loot", lua.table_from({"tab": "review"}))
    mr = foot(ns, "markReady")
    check(mr.IsEnabled(mr), label, "Mark ready enabled once every row has a winner")
    click(mr)
    e = ns.db().outbox["loot:s1"]
    check(e is not None and e.state == "Pending" and e.s.startswith("!BF:loot:v1:"), label, "loot list in the outbox", e and e.state)
    check(shown(body(ns, "marked")), label, "ready banner")


def t_popup_toast(label):
    lua, ns = F.build(label, "e")
    pop = ns.ui.popup
    check(pop is not None and pop.IsVisible(pop), label, "ML popup shown")
    lf = lua.globals().LootFrame
    pr, lr = rect(lua, pop), rect(lua, lf)
    check(abs(pr[0] - (lr[0] + lr[2] + 16)) < 1 and abs(pr[1] - lr[1]) < 1, label, "docked right of the loot window", pr, lr)
    check(abs(pr[2] - 396) < 1, label, "396 px wide", pr[2])
    c = pop.c.w
    check(text(c.i1N) == "[Bonereaver's Edge]" and shown(c.i1Roll) and shown(c.i1Bank) and shown(c.i1DE), label, "Roll / Bank / DE")
    toast = ns.ui.toast
    check(toast is not None and toast.IsVisible(toast) and text(toast.c.w.who) == "Testdagger", label, "ML toast on")
    lua.globals().E2E_ADVANCE(5)
    check(not toast.IsVisible(toast), label, "toast fades after 4 s")
    lua.execute("SendChatMessage = function(m, ch) E2E_CHAT = { m, ch } end")
    click(c.i1Roll)
    chat = lua.globals().E2E_CHAT
    check(chat is not None and "/roll 100" in chat[1], label, "Roll announces the convention")
    check(shown(pop.c.w.i1Rolling), label, "rolling chip")
    click(pop.c.w.close)
    check(not pop.IsVisible(pop), label, "close")
    # not the master looter: no popup; raider toast off by default
    lua2, ns2 = F._loot_rt(label, ml=False)
    lua2.globals().E2E_LOOT = lua2.table_from([lua2.table_from({"item": 17076, "name": "Bonereaver's Edge", "quality": 4})])
    lua2.globals().E2E_FIRE("LOOT_OPENED")
    check(ns2.ui.popup is None or not ns2.ui.popup.IsVisible(ns2.ui.popup), label, "no popup for raiders")
    check(ev(lua2, "function(ns) return ns.loot.toastEnabled() end", ns2) is False, label, "raider toast off by default")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testdagger receives loot: |cffa335ee|Hitem:17066::::::::60:::::|h[Drillborer Disk]|h|r.")
    check(ns2.ui.toast is None or not ns2.ui.toast.IsVisible(ns2.ui.toast), label, "no raider toast")
    # Settings turns it on
    ns2.ui.show("set")
    click(body(ns2, "toastToggle"))
    check(ns2.db().settings.toast is True, label, "toast setting")
    lua2.globals().E2E_FIRE("CHAT_MSG_LOOT", "Testblade receives loot: |cffa335ee|Hitem:17076::::::::60:::::|h[Bonereaver's Edge]|h|r.")
    check(ns2.ui.toast is not None and ns2.ui.toast.IsVisible(ns2.ui.toast), label, "raider toast when turned on")


def t_sync_page(label):
    lua, ns = F.build(label, "f1")
    check(text(body(ns, "tile1C").label) == "Not running", label, "uploader not running")
    check(text(body(ns, "tile2C").label) == "Relay: Testaxe" or text(body(ns, "tile2C").label).startswith("Relay: "), label, "relay chip", text(body(ns, "tile2C").label))
    check(text(body(ns, "d5C").label).startswith("Stale"), label, "loot history stale")
    check(text(body(ns, "d1C").label) == "Fresh", label, "raids fresh")
    chips = [text(body(ns, "o%dC" % i).label) for i in (1, 2, 3) if body(ns, "o%dC" % i)]
    check("Pending" in chips and "Conflict" in chips and any(c.startswith("Relayed") for c in chips), label, "outbox states", chips)
    check(text(side(ns, "nav5Tag").label) == "3", label, "amber Sync badge")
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
    # Q9: not the master looter, raid leader or an officer here, so the toast is off by default
    check(ev(lua, "function(ns) return ns.loot.canSend() end", ns) is False and body(ns, "toastToggle").on is False, label, "toast off by default for raiders")
    lua.execute("E2E_LEADER = true")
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
    roots = [r for r in (ns.ui.win, ns.ui.popup, ns.ui.toast) if r is not None]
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
    for k in ("toast", "loc"):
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


TESTS = [t_fixtures, t_chrome, t_sync_now, t_resize_grip, t_scale_migration, t_home, t_home_full, t_first_run, t_characters,
         t_link, t_link_url, t_raids, t_loot, t_review_send, t_popup_toast, t_sync_page, t_sync_retry_view, t_settings,
         t_first_run_pages, t_text_fits, t_text_spots, t_tooltip_scale, t_scale_model, t_no_leftovers, t_no_bottom_close]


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
