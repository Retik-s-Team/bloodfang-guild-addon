"""Test-only builders written from contract/SPEC.md, independently of the Lua code: export strings (2.1-2.2), site import
strings signed with Ed25519 over canonical {id, t, char:{guid}, p} (2.5, A9), and feed sections (3.7.3). The key is the
site golden's test key (seed bytes 00 01 .. 1f, contract/golden/feed/feed.v1.pub.hex)."""
import hashlib, hmac, json, zlib
import ed25519_ref
from golden import ALPHA, canonical

TEST_SEED = bytes(range(32))
TEST_PUB = ed25519_ref.secret_to_public(TEST_SEED).hex()


def encode_for_print(b):
    out, i = [], 0
    while i + 3 <= len(b):
        n = b[i] | b[i + 1] << 8 | b[i + 2] << 16
        out += [ALPHA[n & 63], ALPHA[n >> 6 & 63], ALPHA[n >> 12 & 63], ALPHA[n >> 18 & 63]]
        i += 3
    if i < len(b):
        n = 0
        for j, c in enumerate(b[i:]):
            n |= c << (8 * j)
        for _ in range(2 if len(b) - i == 1 else 3):
            out.append(ALPHA[n & 63])
            n >>= 6
    return "".join(out)


def string(ty, v, env):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = c.compress(canonical(env).encode()) + c.flush()
    return f"!BF:{ty}:v{v}:{encode_for_print(raw)}"


def site_import(ty, env, seed=TEST_SEED, tamper=None):
    """A site -> addon string (link-ok, signups) signed like the site: sig over canonical {id, t, char:{guid}, p}."""
    signed = {"id": env["id"], "t": env["t"], "char": {"guid": env["char"]["guid"]}, "p": env["p"]}
    env = dict(env, sig=ed25519_ref.sign(seed, canonical(signed).encode()).hex())
    if tamper:
        tamper(env)
    return string(ty, 1, env)


def hmac_string(ty, v, env, secret_hex):
    body = {k: x for k, x in env.items() if k != "sig"}
    env = dict(body, sig=hmac.new(bytes.fromhex(secret_hex), canonical(body).encode(), hashlib.sha256).hexdigest())
    return string(ty, v, env)


def section(name, scope, t, body_obj, seed=TEST_SEED):
    """A feed section signed like the site (SPEC 3.7.3)."""
    body = canonical(body_obj)
    msg = ("BF-FEED-1\n%s\n%s\n%d\n" % (name, scope, t)).encode() + body.encode()
    return {"name": name, "scope": scope, "rev": hashlib.sha256(body.encode()).hexdigest()[:16], "t": t, "body": body,
            "sig": ed25519_ref.sign(seed, msg).hex()}


def feed(sections, t=None):
    pub = bytes.fromhex(TEST_PUB)
    return {"feed": 1, "t": t or max(s["t"] for s in sections), "kid": hashlib.sha256(pub).hexdigest()[:16], "sections": sections}
