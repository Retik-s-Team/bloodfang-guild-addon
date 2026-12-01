# Harness renders (review aid)

Draws the addon UI from the Lua test harness so the owner can compare it with the mockups. These are not tests and
not in-game screenshots: every image is stamped "harness render, not in game". Output goes to `.renders/` (git-ignored);
never commit it.

```sh
python tools/render/render.py --mockups <mockups folder> [--frames a,b1,c2] [--out .renders]
python tools/render/render.py --selftest --mockups <mockups folder>   # synthetic dump, checks size and pixels
```

For each frame (default: `FRAMES` in `tests/ui_fixtures.py`), it builds the state under LuaJIT, writes the dump
(`<frame>.json`), the render (`<frame>.png`, 1920x1080) and `<frame>-side.png` (mockup `png/<frame>-1080.png` on the
left, render on the right, 3840x1120 with a caption strip). `f2` (a diagram) is skipped; `settings` has no mockup.

Icons (`icons/<basename>.jpg`, `icons/class_<class>.jpg`) and stand-in fonts (`fonts/marcellus.ttf` for FRIZQT,
`fonts/archivo-narrow-400.ttf` for ARIALN) are read from the mockups folder at run time. Don't copy them into this repo.

Approximations: stand-in fonts, no text shadow or outline, no backdrops or textures missing from `icons/` (drawn as
labelled placeholders), white client textures (`WHITE8X8` and similar) drawn as their vertex colour, non-wrapping text
cut with "...", no clipping to parent frames.
