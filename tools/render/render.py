"""Harness renders of the addon UI for review (not tests, not in game).

Builds each mockup frame state from tests/ui_fixtures.py in the Lua test harness, dumps the visible frame tree, draws it
with Pillow at 1920x1080 and puts it next to the mockup's png/<frame>-1080.png. Output goes to the git-ignored .renders/.

    python tools/render/render.py --mockups <mockups folder> [--frames a,b1] [--out .renders]
    python tools/render/render.py --selftest --mockups <mockups folder>

Icons and stand-in fonts are read from the mockups folder at run time; nothing from it is copied into the repo.
"""
import argparse
import json
import os
import re
import sys
import traceback

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
TESTS = os.path.join(REPO, "tests")

W, H = 1920, 1080
SCREEN_BG = (16, 16, 16)
STAMP = "harness render, not in game"
CAPTION_H = 40

CLASS_ICON_TCOORDS = {
    "warrior": (0, 0.25, 0, 0.25), "mage": (0.25, 0.49609375, 0, 0.25),
    "rogue": (0.49609375, 0.7421875, 0, 0.25), "druid": (0.7421875, 0.98828125, 0, 0.25),
    "hunter": (0, 0.25, 0.25, 0.5), "shaman": (0.25, 0.49609375, 0.25, 0.5),
    "priest": (0.49609375, 0.7421875, 0.25, 0.5), "warlock": (0.7421875, 0.98828125, 0.25, 0.5),
    "paladin": (0, 0.25, 0.5, 0.75),
}
# Client textures that are plain white and only take their colour from the vertex colour.
WHITE_TEXTURES = {"white8x8", "chatframebackground", "ui-tooltip-background", "ui-dialogbox-background"}
FONT_STANDINS = {"FRIZQT": "marcellus.ttf", "ARIALN": "archivo-narrow-400.ttf"}


# ---------------------------------------------------------------- dump normalisation

def to_py(v):
    """lupa tables (1-based arrays or maps) and plain Python containers -> plain dicts/lists."""
    if isinstance(v, dict):
        return {k: to_py(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_py(x) for x in v]
    if hasattr(v, "items") and callable(getattr(v, "items")) and type(v).__name__.endswith("LuaTable"):
        d = {k: to_py(x) for k, x in v.items()}
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [d[i] for i in range(1, len(d) + 1)]
        if not d:
            return []
        return {(k.decode() if isinstance(k, bytes) else k): x for k, x in d.items()}
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    return v


def as_list(v, keys=None):
    if v is None:
        return []
    if isinstance(v, dict):
        if keys and all(k in v for k in keys[:3]):  # a named map such as {r, g, b, a} or {l, r, t, b}
            return [v[k] for k in keys if k in v]
        return [v[k] for k in sorted(v)]  # a Lua array that came through as a map (1-based integer keys)
    return list(v)


def rgba(c, default=(1, 1, 1, 1)):
    c = as_list(c, ("r", "g", "b", "a")) if c is not None else list(default)
    c = [float(x) for x in c] + [1.0] * (4 - len(c))
    return tuple(max(0, min(255, round(x * 255))) for x in c[:4])


# ---------------------------------------------------------------- assets

class Assets:
    def __init__(self, mockups):
        self.mockups = mockups
        self._fonts = {}
        self._icons = {}

    def font(self, font_file, size, font_name=None):
        size = max(1, int(round(float(size or 12))))
        key_file = (font_file or "").upper()
        standin = None
        for tag, fname in FONT_STANDINS.items():
            if tag in key_file:
                standin = fname
        if standin is None and not font_file and font_name:
            # No file reported: GameFont*-style objects use Friz Quadrata, number fonts Arial Narrow.
            standin = FONT_STANDINS["ARIALN" if "number" in font_name.lower() else "FRIZQT"]
        key = (standin, size)
        if key not in self._fonts:
            f = None
            if standin and self.mockups:
                p = os.path.join(self.mockups, "fonts", standin)
                if os.path.isfile(p):
                    f = ImageFont.truetype(p, size)
            if f is None:
                try:
                    f = ImageFont.load_default(size)
                except TypeError:
                    f = ImageFont.load_default()
            self._fonts[key] = f
        return self._fonts[key]

    def icon(self, name):
        if name not in self._icons:
            img = None
            if self.mockups:
                p = os.path.join(self.mockups, "icons", name + ".jpg")
                if os.path.isfile(p):
                    img = Image.open(p).convert("RGBA")
            self._icons[name] = img
        return self._icons[name]


# ---------------------------------------------------------------- text

ESC_RE = re.compile(r"\|c([0-9a-fA-F]{8})|\|r|\|T[^|]*\|t|\|A[^|]*\|a|\|H[^|]*\|h|\|h|\|n|\|\|")


def parse_runs(text, base):
    """WoW escapes -> [(text, rgba)]. |c..|r colour runs, |T|t and |A|a dropped, |H links unwrapped, |n newline."""
    runs, color, pos = [], base, 0
    for m in ESC_RE.finditer(text):
        if m.start() > pos:
            runs.append((text[pos:m.start()], color))
        tok = m.group(0)
        if m.group(1):
            h = m.group(1)
            color = (int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16), base[3])
        elif tok == "|r":
            color = base
        elif tok == "|n":
            runs.append(("\n", color))
        elif tok == "||":
            runs.append(("|", color))
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], color))
    return runs


def layout_lines(runs, font, maxw, wrap):
    """Greedy word wrap over coloured runs -> list of lines, each a list of (text, rgba)."""
    lines, cur, curw = [], [], 0.0
    for text, color in runs:
        for tok in re.split(r"(\n|\s+)", text):
            if not tok:
                continue
            if tok == "\n":
                lines.append(cur)
                cur, curw = [], 0.0
                continue
            tw = font.getlength(tok)
            if wrap and maxw > 0 and cur and curw + tw > maxw + 0.5:
                if tok.isspace():
                    continue
                lines.append(cur)
                cur, curw = [], 0.0
            if tok.isspace() and not cur and lines:
                continue  # no leading space on a wrapped line
            cur.append((tok, color))
            curw += tw
    lines.append(cur)
    out = []
    for ln in lines:  # trim trailing spaces
        while ln and ln[-1][0].isspace():
            ln = ln[:-1]
        out.append(ln)
    if not wrap and maxw > 0:
        out = [ellipsize(ln, font, maxw) for ln in out]
    return out


def line_width(line, font):
    return sum(font.getlength(t) for t, _ in line)


def ellipsize(line, font, maxw):
    if line_width(line, font) <= maxw + 0.5:
        return line
    flat = [(ch, c) for t, c in line for ch in t]
    dots = font.getlength("...")
    while flat and sum(font.getlength(ch) for ch, _ in flat) + dots > maxw:
        flat.pop()
    color = flat[-1][1] if flat else (line[0][1] if line else (255, 255, 255, 255))
    return [(ch, c) for ch, c in flat] + [("...", color)]


def draw_text(canvas, node, assets):
    text = str(node.get("text") or "")
    if not text:
        return
    x, y, w, h = rect(node)
    font = assets.font(node.get("fontFile"), node.get("fontSize"), node.get("font"))
    base = rgba(node.get("textColor"), (1, 0.82, 0, 1))
    runs = parse_runs(text, base)
    # A FontString without its own width sizes to its text in the client, so it never cuts: the harness only estimates
    # that width, and the stand-in font is wider than the estimate.
    auto = bool(node.get("autoW")) and not node.get("wrap")
    lines = layout_lines(runs, font, 0 if auto else w, bool(node.get("wrap")))
    try:
        ascent, descent = font.getmetrics()
    except AttributeError:
        ascent, descent = int(node.get("fontSize") or 12), 2
    line_h = ascent + descent
    total = line_h * len(lines)
    jv = str(node.get("justifyV") or "MIDDLE").upper()
    jh = str(node.get("justifyH") or "CENTER").upper()
    top = 0 if jv == "TOP" else (h - total if jv == "BOTTOM" else (h - total) / 2)
    pad = line_h  # text may spill outside its rect a little (descenders, wide words)
    widest = max([line_width(ln, font) for ln in lines] + [w])
    pw, ph = int(widest + 2 * pad), int(max(h, total) + 2 * pad + abs(min(top, 0)))
    patch = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(patch)
    ox, oy = pad, pad - min(top, 0)
    for i, ln in enumerate(lines):
        lw = line_width(ln, font)
        lx = 0 if jh == "LEFT" else (w - lw if jh == "RIGHT" else (w - lw) / 2)
        cx = ox + lx
        by = oy + top + i * line_h + ascent
        for t, c in ln:
            d.text((cx, by), t, font=font, fill=c, anchor="ls")
            cx += font.getlength(t)
    paste(canvas, patch, x - ox, y - oy)


# ---------------------------------------------------------------- textures

def rect(node):
    return (float(node.get("x") or 0), float(node.get("y") or 0), float(node.get("w") or 0), float(node.get("h") or 0))


def paste(canvas, patch, x, y):
    """Alpha-composite an RGBA patch onto the canvas at (x, y), clipped to the canvas."""
    x, y = int(round(x)), int(round(y))
    cw, ch = canvas.size
    l, t = max(0, -x), max(0, -y)
    r, b = min(patch.width, cw - x), min(patch.height, ch - y)
    if r <= l or b <= t:
        return
    if (l, t, r, b) != (0, 0, patch.width, patch.height):
        patch = patch.crop((l, t, r, b))
    canvas.alpha_composite(patch, dest=(x + l, y + t))


def tex_basename(path):
    p = str(path).replace("\\", "/").rsplit("/", 1)[-1]
    return os.path.splitext(p)[0].lower()


def class_from_texcoord(tc):
    if not tc or len(tc) < 4:
        return None
    for cls, ref in CLASS_ICON_TCOORDS.items():
        if all(abs(float(a) - b) < 0.01 for a, b in zip(tc[:4], ref)):
            return cls
    return None


def crop_texcoord(img, tc):
    if not tc or len(tc) < 4:
        return img
    l, r, t, b = (float(v) for v in tc[:4])
    if (l, r, t, b) == (0, 1, 0, 1):
        return img
    box = (int(round(min(l, r) * img.width)), int(round(min(t, b) * img.height)),
           int(round(max(l, r) * img.width)), int(round(max(t, b) * img.height)))
    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
        return img
    out = img.crop(box)
    if l > r:
        out = out.transpose(Image.FLIP_LEFT_RIGHT)
    if t > b:
        out = out.transpose(Image.FLIP_TOP_BOTTOM)
    return out


def placeholder(w, h, name, assets):
    img = Image.new("RGBA", (w, h), (70, 70, 70, 170))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w - 1, h - 1), outline=(150, 150, 150, 220))
    d.line((0, 0, w - 1, h - 1), fill=(150, 150, 150, 200))
    d.line((0, h - 1, w - 1, 0), fill=(150, 150, 150, 200))
    if w >= 20 and h >= 10:
        f = assets.font(None, 9)
        d.text((2, 1), name[: max(1, w // 5)], font=f, fill=(230, 230, 230, 255))
    return img


def draw_texture(canvas, node, assets, notes):
    x, y, w, h = rect(node)
    iw, ih = int(round(w)), int(round(h))
    if iw < 1 or ih < 1:
        return
    vertex = rgba(node.get("vertex"))
    tc = as_list(node.get("texcoord"), ("l", "r", "t", "b")) if node.get("texcoord") is not None else None
    if node.get("color") is not None:
        c = rgba(node.get("color"))
        c = tuple(round(a * b / 255) for a, b in zip(c, vertex))
        img = Image.new("RGBA", (iw, ih), c)
    else:
        name = tex_basename(node.get("texture"))
        src = None
        if name in WHITE_TEXTURES:
            src = Image.new("RGBA", (1, 1), (255, 255, 255, 255))
        else:
            src = assets.icon(name)
            if src is not None:
                src = crop_texcoord(src, tc)
            else:
                cls = class_from_texcoord(tc) if "class" in name else None
                if cls:
                    src = assets.icon("class_" + cls)
        if src is None:
            notes.add("placeholder texture: " + str(node.get("texture")))
            img = placeholder(iw, ih, name, assets)
        else:
            img = src.resize((iw, ih), Image.LANCZOS)
            if vertex != (255, 255, 255, 255):
                img = ImageChops.multiply(img, Image.new("RGBA", img.size, vertex))
    rot = float(node.get("rotation") or 0)
    if rot:
        # WoW rotates a texture about its centre, counter-clockwise for a positive angle
        import math
        big = img.rotate(math.degrees(rot), expand=True, resample=Image.BICUBIC)
        x -= (big.width - img.width) / 2
        y -= (big.height - img.height) / 2
        img = big
    paste(canvas, img, x, y)


# ---------------------------------------------------------------- frame render

def stamp(img, text, assets):
    f = assets.font(None, 20)
    d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=f)
    x, y = 12, img.height - 40
    d.rectangle((x - 6, y - 4, x + tw + 6, y + 28), fill=(0, 0, 0))
    d.text((x, y), text, font=f, fill=(255, 64, 255))


def render(dump, assets, frame_id):
    """Dump dict -> (RGB image, notes)."""
    dump = to_py(dump)
    nodes = as_list(dump.get("nodes"))
    nodes = [n for _, n in sorted(enumerate(nodes), key=lambda p: (float(p[1].get("order", p[0]) or 0), p[0]))]
    canvas = Image.new("RGBA", (W, H), SCREEN_BG + (255,))
    notes = set()
    for n in nodes:
        try:
            kind = str(n.get("kind") or "")
            if n.get("color") is not None or n.get("texture") is not None:
                draw_texture(canvas, n, assets, notes)
            if n.get("text") and kind not in ("Button", "CheckButton", "Frame"):
                draw_text(canvas, n, assets)
        except Exception as e:  # one bad node shouldn't lose the frame
            notes.add("node %s failed: %s" % (n.get("id"), e))
    img = canvas.convert("RGB")
    stamp(img, "%s · frame %s" % (STAMP, frame_id), assets)
    return img, notes


def side_by_side(mockup_png, render_img, assets):
    out = Image.new("RGB", (2 * W, H + CAPTION_H), (0, 0, 0))
    d = ImageDraw.Draw(out)
    f = assets.font(None, 24)
    if mockup_png and os.path.isfile(mockup_png):
        m = Image.open(mockup_png).convert("RGB")
        if m.size != (W, H):
            m = m.resize((W, H), Image.LANCZOS)
        out.paste(m, (0, CAPTION_H))
        d.text((12, 6), "mockup", font=f, fill=(255, 255, 255))
    else:
        d.rectangle((0, CAPTION_H, W - 1, H + CAPTION_H - 1), fill=(32, 32, 32))
        d.text((W // 2, CAPTION_H + H // 2), "no mockup frame", font=assets.font(None, 48), fill=(200, 200, 200),
               anchor="mm")
        d.text((12, 6), "mockup: none", font=f, fill=(255, 255, 255))
    out.paste(render_img, (W, CAPTION_H))
    d.text((W + 12, 6), STAMP, font=f, fill=(255, 64, 255))
    d.line((W, 0, W, H + CAPTION_H), fill=(255, 64, 255), width=2)
    return out


def mockup_png_for(mockups, frame_id):
    if not mockups:
        return None
    p = os.path.join(mockups, "png", "%s-1080.png" % frame_id)
    return p if os.path.isfile(p) else None


def write_frame(dump, frame_id, assets, out_dir, written):
    img, notes = render(dump, assets, frame_id)
    p = os.path.join(out_dir, "%s.png" % frame_id)
    img.save(p)
    written.append(p)
    s = os.path.join(out_dir, "%s-side.png" % frame_id)
    side_by_side(mockup_png_for(assets.mockups, frame_id), img, assets).save(s)
    written.append(s)
    for n in sorted(notes):
        print("  [%s] %s" % (frame_id, n))
    return img


# ---------------------------------------------------------------- self-test

def selftest(assets, out_dir):
    import lupa.luajit21 as LJ
    nodes = [
        {"id": "Win", "kind": "Frame", "x": 100, "y": 100, "w": 800, "h": 500},
        {"id": "Win.Bg", "kind": "Texture", "x": 100, "y": 100, "w": 800, "h": 500, "color": [0.2, 0.4, 0.6, 1]},
        {"id": "Win.Shade", "kind": "Texture", "x": 600, "y": 100, "w": 300, "h": 100, "color": [1, 0, 0, 0.5]},
        {"id": "Win.Tinted", "kind": "Texture", "x": 120, "y": 400, "w": 60, "h": 60,
         "texture": "Interface\\Buttons\\WHITE8X8", "vertex": [0, 1, 0, 1]},
        {"id": "Win.Icon", "kind": "Texture", "x": 120, "y": 120, "w": 56, "h": 56,
         "texture": "Interface\\Icons\\INV_Misc_Bag_10_Red", "texcoord": [0.08, 0.92, 0.08, 0.92]},
        {"id": "Win.IconDim", "kind": "Texture", "x": 190, "y": 120, "w": 56, "h": 56,
         "texture": "Interface\\Icons\\INV_Misc_Bag_10_Red", "vertex": [0.5, 0.5, 0.5, 1]},
        {"id": "Win.Class", "kind": "Texture", "x": 260, "y": 120, "w": 32, "h": 32,
         "texture": "Interface\\GLUES\\CHARACTERCREATE\\UI-CharacterCreate-Classes",
         "texcoord": [0.25, 0.49609375, 0, 0.25]},
        {"id": "Win.Missing", "kind": "Texture", "x": 310, "y": 120, "w": 64, "h": 40,
         "texture": "Interface\\FrameGeneral\\UI-Frame-Unknown"},
        {"id": "Win.Title", "kind": "FontString", "x": 120, "y": 200, "w": 400, "h": 30, "text": "Example Guild",
         "font": "GameFontNormalLarge", "fontFile": "Fonts\\FRIZQT__.TTF", "fontSize": 20,
         "textColor": [1, 0.82, 0, 1], "justifyH": "LEFT", "justifyV": "MIDDLE", "wrap": False},
        {"id": "Win.Num", "kind": "FontString", "x": 520, "y": 200, "w": 360, "h": 30,
         "text": "Score |cff00ff0042|r / |cffff2020100|r |TInterface\\Icons\\x:0|t", "font": "NumberFontNormal",
         "fontFile": "Fonts\\ARIALN.TTF", "fontSize": 18, "textColor": [1, 1, 1, 1], "justifyH": "RIGHT"},
        {"id": "Win.Body", "kind": "FontString", "x": 120, "y": 240, "w": 300, "h": 120,
         "text": "Testchar wraps this long line of body text across several lines inside its rectangle.",
         "font": "GameFontHighlight", "fontFile": "Fonts\\FRIZQT__.TTF", "fontSize": 14,
         "textColor": [1, 1, 1, 1], "justifyH": "LEFT", "justifyV": "TOP", "wrap": True},
        {"id": "Win.Cut", "kind": "FontString", "x": 450, "y": 240, "w": 120, "h": 20,
         "text": "This does not wrap and gets cut", "fontFile": "Fonts\\FRIZQT__.TTF", "fontSize": 14,
         "textColor": [0.8, 0.8, 0.8, 1], "justifyH": "LEFT", "wrap": False},
        {"id": "Win.Edit", "kind": "EditBox", "x": 450, "y": 300, "w": 300, "h": 28, "text": "!BF:example",
         "fontFile": "Fonts\\ARIALN.TTF", "fontSize": 16, "textColor": [1, 1, 1, 1], "justifyH": "LEFT"},
        {"id": "Win.Btn", "kind": "Button", "x": 450, "y": 350, "w": 120, "h": 28, "text": "not drawn"},
    ]
    for i, n in enumerate(nodes):
        n["order"] = i
    dump = {"screen": {"w": W, "h": H}, "uiScale": 1, "nodes": nodes}
    # Feed it through Lua once so the lupa-table path (1-based arrays) is exercised too.
    lua = LJ.LuaRuntime(unpack_returned_tuples=True)
    lt = lua.eval("function(s) return s end")(lua.table_from(
        {"screen": lua.table_from(dump["screen"]), "uiScale": 1,
         "nodes": lua.table_from([lua.table_from({k: (lua.table_from(v) if isinstance(v, list) else v)
                                                  for k, v in n.items()}) for n in nodes])}))
    norm = to_py(lt)
    assert isinstance(norm["nodes"], list) and len(norm["nodes"]) == len(nodes), "lupa table conversion"
    assert norm["nodes"][1]["color"] == [0.2, 0.4, 0.6, 1], norm["nodes"][1]["color"]

    written = []
    img = write_frame(lt, "selftest", assets, out_dir, written)
    with open(os.path.join(out_dir, "selftest.json"), "w") as fh:
        json.dump(norm, fh, indent=1)
    written.append(os.path.join(out_dir, "selftest.json"))
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    check(img.size == (W, H), "size %s" % (img.size,))
    check(img.getpixel((5, 5)) == SCREEN_BG, "screen bg %s" % (img.getpixel((5, 5)),))
    check(img.getpixel((700, 550)) == (51, 102, 153), "filled rect %s" % (img.getpixel((700, 550)),))
    blend = img.getpixel((850, 190))  # 50% red over (51,102,153)
    check(all(abs(a - b) <= 1 for a, b in zip(blend, (153, 51, 76))), "alpha blend %s" % (blend,))
    check(img.getpixel((150, 430)) == (0, 255, 0), "vertex-tinted white texture %s" % (img.getpixel((150, 430)),))
    check(img.getpixel((460, 365)) == (51, 102, 153), "button text must not be drawn")
    side = Image.open(os.path.join(out_dir, "selftest-side.png"))
    check(side.size == (2 * W, H + CAPTION_H), "side size %s" % (side.size,))
    check(side.getpixel((W + 700, CAPTION_H + 550)) == (51, 102, 153), "side render placement")
    check(parse_runs("a|cff102030b|rc|Tx|t||", (1, 2, 3, 255)) ==
          [("a", (1, 2, 3, 255)), ("b", (16, 32, 48, 255)), ("c", (1, 2, 3, 255)), ("|", (1, 2, 3, 255))],
          "escape parsing")
    if assets.mockups and os.path.isdir(os.path.join(assets.mockups, "icons")):
        check(assets.icon("inv_misc_bag_10_red") is not None, "icon lookup")
        check(assets.icon("class_mage") is not None, "class icon lookup")
        px = img.getpixel((276, 136))
        check(px != (51, 102, 153), "class icon drawn %s" % (px,))
    for p in written:
        print("wrote", p)
    if fails:
        print("SELFTEST FAILED:\n  " + "\n  ".join(fails))
        return 1
    print("selftest ok")
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mockups", required=True, help="mockups folder (png/, icons/, fonts/)")
    ap.add_argument("--frames", help="comma-separated frame ids (default: ui_fixtures.FRAMES)")
    ap.add_argument("--out", default=os.path.join(REPO, ".renders"), help="output folder (default: <repo>/.renders)")
    ap.add_argument("--selftest", action="store_true", help="render a synthetic dump and check it")
    args = ap.parse_args(argv)
    mockups = os.path.abspath(args.mockups)
    if not os.path.isdir(mockups):
        print("warning: mockups folder not found: %s (placeholders and default font)" % mockups)
        mockups = None
    os.makedirs(args.out, exist_ok=True)
    assets = Assets(mockups)
    if args.selftest:
        return selftest(assets, args.out)

    sys.path.insert(0, TESTS)
    try:
        import ui_fixtures  # noqa: E402  (tests/ui_fixtures.py)
    except ImportError as e:
        print("cannot import tests/ui_fixtures.py (%s); try --selftest" % e)
        return 2
    frames = [f.strip() for f in args.frames.split(",")] if args.frames else list(ui_fixtures.FRAMES)
    written, failed = [], []
    for fid in frames:
        if not fid:
            continue
        if fid == "f2":
            print("skip f2: sync design diagram, no UI")
            continue
        try:
            lua, _ns = ui_fixtures.build("luajit", fid)
            dump = to_py(ui_fixtures.dump_json(lua))
            jp = os.path.join(args.out, "%s.json" % fid)
            with open(jp, "w") as fh:
                json.dump(dump, fh, indent=1, default=str)
            written.append(jp)
            write_frame(dump, fid, assets, args.out, written)
        except Exception:
            failed.append(fid)
            print("frame %s failed:" % fid)
            traceback.print_exc(file=sys.stdout)
    print("\nfiles written:")
    for p in written:
        print("  " + p)
    if failed:
        print("failed frames: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
