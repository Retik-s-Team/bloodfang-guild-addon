#!/bin/sh
# Packaging check: build a zip with test config and verify what ships (slash commands, icon, TOC, site address). Needs
# lupa + Pillow.
set -eu
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
python3 -c "from PIL import Image; Image.new('RGBA', (96, 80), (200, 20, 30, 255)).save('$tmp/logo.png')"
# The site key is the contract golden's test key (contract/golden/feed/feed.v1.pub.hex), never a real one.
KEY=$(cat contract/golden/feed/feed.v1.pub.hex)
ADDON_NAME=Guildaddon ADDON_TITLE="Guild Addon" ADDON_SLASH=ga ADDON_ICON="$tmp/logo.png" ADDON_SITE_PUBKEY="$KEY" \
  ADDON_SITE_URL=https://guild.example SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null
python3 tests/package_check.py dist/Guildaddon-9.9.9.zip Guildaddon /ga /guildaddon "$KEY" https://guild.example
# A malformed key stops the build.
if ADDON_NAME=Guildaddon ADDON_SLASH=ga ADDON_SITE_PUBKEY=xyz SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null 2>&1; then
  echo "package check: a malformed ADDON_SITE_PUBKEY was accepted"; exit 1
fi
# The site address (ADDON_SITE_URL, Config.lua ns.siteUrl): https only, no quotes, backslashes or spaces; a trailing slash is
# dropped. Unset, it falls back to the origin of an https ADDON_ICON (the site's logo); neither: "".
config() { python3 -c "import zipfile; print(zipfile.ZipFile('dist/Guildaddon-9.9.9.zip').read('Guildaddon/Config.lua').decode())"; }
for bad in http://guild.example 'https://guild.example/a b' 'https://guild."example' 'https://guild\example' https:// ftp://guild.example; do
  if ADDON_NAME=Guildaddon ADDON_SLASH=ga ADDON_SITE_URL="$bad" SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null 2>&1; then
    echo "package check: a bad ADDON_SITE_URL was accepted: $bad"; exit 1
  fi
done
ADDON_NAME=Guildaddon ADDON_SLASH=ga ADDON_SITE_URL=https://guild.example/ SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null
config | grep -q '^ns.siteUrl = "https://guild.example"$' || { echo "package check: trailing slash not dropped"; config; exit 1; }
# Fallback from an https ADDON_ICON: a stand-in curl on PATH serves the test logo, so the check stays offline.
mkdir -p "$tmp/bin"
printf '%s\n' '#!/bin/sh' 'out=""; url=""' \
  'while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift;; -*) ;; *) url="$1";; esac; shift; done' \
  "echo \"\$url\" > \"$tmp/curl-url\"" "cp \"$tmp/logo.png\" \"\$out\"" > "$tmp/bin/curl"
chmod +x "$tmp/bin/curl"
PATH="$tmp/bin:$PATH" ADDON_NAME=Guildaddon ADDON_SLASH=ga ADDON_ICON='https://guild.example/static/logo.png?v=2' \
  SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null
config | grep -q '^ns.siteUrl = "https://guild.example"$' || { echo "package check: no fallback from ADDON_ICON"; config; exit 1; }
grep -q '^https://guild.example/static/logo.png?v=2$' "$tmp/curl-url" || { echo "package check: icon not fetched"; exit 1; }
# An explicit ADDON_SITE_URL wins over the icon's origin.
PATH="$tmp/bin:$PATH" ADDON_NAME=Guildaddon ADDON_SLASH=ga ADDON_ICON=https://cdn.guild.example/logo.png ADDON_SITE_URL=https://guild.example \
  SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null
config | grep -q '^ns.siteUrl = "https://guild.example"$' || { echo "package check: ADDON_SITE_URL must win"; config; exit 1; }
echo "package check: site address (ADDON_SITE_URL, ADDON_ICON fallback, bad values refused) OK"
# Without an icon the TOC has no IconTexture line, and without a site address ns.siteUrl is "".
ADDON_NAME=Guildaddon ADDON_SLASH=ga SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh 9.9.9 >/dev/null
python3 - <<'PY'
import zipfile
z = zipfile.ZipFile("dist/Guildaddon-9.9.9.zip")
toc = z.read("Guildaddon/Guildaddon.toc").decode()
assert "## IconTexture" not in toc and "Guildaddon/Icon.tga" not in z.namelist(), "icon line without icon"
cfg = z.read("Guildaddon/Config.lua").decode().splitlines()
assert 'ns.siteUrl = ""' in cfg, "site address without ADDON_SITE_URL or an https icon"
assert "ns.TEST_RAIDS = false" in cfg, "release build must set ns.TEST_RAIDS = false"
print("package check: no-icon build OK")
PY
# Test-raids build (--test-raids / BF_TEST_RAIDS=1): stamps ns.TEST_RAIDS = true and -rfc-test version suffix.
ADDON_NAME=Guildaddon ADDON_TITLE="Guild Addon" ADDON_SLASH=ga ADDON_ICON="$tmp/logo.png" ADDON_SITE_PUBKEY="$KEY" \
  ADDON_SITE_URL=https://guild.example SOURCE_DATE_EPOCH=1793836800 sh scripts/build-addon.sh --test-raids 9.9.9 >/dev/null
python3 tests/package_check.py dist/Guildaddon-9.9.9-rfc-test.zip Guildaddon /ga /guildaddon "$KEY" https://guild.example true
python3 - <<'PY'
import zipfile
z = zipfile.ZipFile("dist/Guildaddon-9.9.9-rfc-test.zip")
toc = z.read("Guildaddon/Guildaddon.toc").decode().splitlines()
assert "## Version: 9.9.9-rfc-test" in toc, toc
print("package check: test-raids build OK")
PY
rm -rf dist
