# Checks addon/Crypto.lua (SHA-512, Ed25519 verification) under Lua 5.1 (with tests/bitshim.lua, as plain Lua 5.1 has no
# `bit` library) and LuaJIT (whose `bit` returns signed results). Pure Python + lupa. `python tests/crypto_test.py`.
# Every check runs under both runtimes: the slow bitshim costs about 3 ms per SHA-512 block, so the full set stays fast.
import hashlib
import json
import os
import random
import sys

import lupa.lua51 as L51
import lupa.luajit21 as LJ

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ed25519_ref as ref  # noqa: E402

ROOT = os.path.join(HERE, "..")
GOLDEN = os.path.join(ROOT, "contract", "golden", "feed")
L = ref.q  # the group order

# RFC 8032 section 7.1 (Ed25519): name, secret key, public key, message, signature (hex).
RFC8032 = [
    ('TEST 1', '9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60',
     'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a',
     '',
     'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155'
     '5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'),
    ('TEST 2', '4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb',
     '3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c',
     '72',
     '92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da'
     '085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00'),
    ('TEST 3', 'c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7',
     'fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025',
     'af82',
     '6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac'
     '18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a'),
    ('TEST 1024', 'f5e5767cf153319517630f226876b86c8160cc583bc013744c6bf255f5cc0ee5',
     '278117fc144c72340f67d0f2316e8386ceffbf2b2428c9c51fef7c597f1d426e',
     (
         '08b8b2b733424243760fe426a4b54908632110a66c2f6591eabd3345e3e4eb98fa6e264bf09efe12ee50f8f54e9f77b1'
         'e355f6c50544e23fb1433ddf73be84d879de7c0046dc4996d9e773f4bc9efe5738829adb26c81b37c93a1b270b20329d'
         '658675fc6ea534e0810a4432826bf58c941efb65d57a338bbd2e26640f89ffbc1a858efcb8550ee3a5e1998bd177e93a'
         '7363c344fe6b199ee5d02e82d522c4feba15452f80288a821a579116ec6dad2b3b310da903401aa62100ab5d1a36553e'
         '06203b33890cc9b832f79ef80560ccb9a39ce767967ed628c6ad573cb116dbefefd75499da96bd68a8a97b928a8bbc10'
         '3b6621fcde2beca1231d206be6cd9ec7aff6f6c94fcd7204ed3455c68c83f4a41da4af2b74ef5c53f1d8ac70bdcb7ed1'
         '85ce81bd84359d44254d95629e9855a94a7c1958d1f8ada5d0532ed8a5aa3fb2d17ba70eb6248e594e1a2297acbbb39d'
         '502f1a8c6eb6f1ce22b3de1a1f40cc24554119a831a9aad6079cad88425de6bde1a9187ebb6092cf67bf2b13fd65f270'
         '88d78b7e883c8759d2c4f5c65adb7553878ad575f9fad878e80a0c9ba63bcbcc2732e69485bbc9c90bfbd62481d9089b'
         'eccf80cfe2df16a2cf65bd92dd597b0707e0917af48bbb75fed413d238f5555a7a569d80c3414a8d0859dc65a46128ba'
         'b27af87a71314f318c782b23ebfe808b82b0ce26401d2e22f04d83d1255dc51addd3b75a2b1ae0784504df543af8969b'
         'e3ea7082ff7fc9888c144da2af58429ec96031dbcad3dad9af0dcbaaaf268cb8fcffead94f3c7ca495e056a9b47acdb7'
         '51fb73e666c6c655ade8297297d07ad1ba5e43f1bca32301651339e22904cc8c42f58c30c04aafdb038dda0847dd988d'
         'cda6f3bfd15c4b4c4525004aa06eeff8ca61783aacec57fb3d1f92b0fe2fd1a85f6724517b65e614ad6808d6f6ee34df'
         'f7310fdc82aebfd904b01e1dc54b2927094b2db68d6f903b68401adebf5a7e08d78ff4ef5d63653a65040cf9bfd4aca7'
         '984a74d37145986780fc0b16ac451649de6188a7dbdf191f64b5fc5e2ab47b57f7f7276cd419c17a3ca8e1b939ae49e4'
         '88acba6b965610b5480109c8b17b80e1b7b750dfc7598d5d5011fd2dcc5600a32ef5b52a1ecc820e308aa342721aac09'
         '43bf6686b64b2579376504ccc493d97e6aed3fb0f9cd71a43dd497f01f17c0e2cb3797aa2a2f256656168e6c496afc5f'
         'b93246f6b1116398a346f1a641f3b041e989f7914f90cc2c7fff357876e506b50d334ba77c225bc307ba537152f3f161'
         '0e4eafe595f6d9d90d11faa933a15ef1369546868a7f3a45a96768d40fd9d03412c091c6315cf4fde7cb68606937380d'
         'b2eaaa707b4c4185c32eddcdd306705e4dc1ffc872eeee475a64dfac86aba41c0618983f8741c5ef68d3a101e8a3b8ca'
         'c60c905c15fc910840b94c00a0b9d0'
     ),
     '0aab4c900501b3e24d7cdf4663326a3a87df5e4843b2cbdb67cbf6e460fec350'
     'aa5371b1508f9f4528ecea23c436d94b5e8fcd4f681e30a6ac00a9704a188a03'),
    ('TEST SHA(abc)', '833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42',
     'ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf',
     (
         'ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd'
         '454d4423643ce80e2a9ac94fa54ca49f'
     ),
     'dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b589'
     '09351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704'),
]


def read(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


def load(mk, shim):
    """A fresh runtime with Codec.lua and Crypto.lua loaded the way the game (and tests/run.py) loads addon files."""
    lua = mk()
    ns = lua.table()
    if shim:
        lua.execute(read(os.path.join(HERE, "bitshim.lua")))
    loader = lua.eval("function(src, name, ns) local f = assert(loadstring(src, name)) return f('Guildaddon', ns) end")
    for f in ["Codec.lua", "Crypto.lua"]:
        loader(read(os.path.join(ROOT, "addon", f)), f, ns)
    return lua, ns


# The message a feed section's signature covers (contract: "BF-FEED-1\n" name "\n" scope "\n" t "\n" body), built in Lua.
FEED_MSG = """function(name, scope, t, body)
  return "BF-FEED-1\\n" .. name .. "\\n" .. scope .. "\\n" .. tostring(t) .. "\\n" .. body
end"""

# Runs a job in steps of `budget`; returns ok, the number of steps, whether every step before the last returned
# done=false with ok=nil, and what one more step returns (it must stay done with the same result).
RUN_JOB = """function(ns, p, m, s, budget)
  local j = ns.ed25519Job(p, m, s)
  local n, early = 0, true
  while true do
    n = n + 1
    local done, ok = j:step(budget)
    if done then
      local d2, ok2 = j:step(budget)
      return ok, n, early, d2, ok2
    end
    if done ~= false or ok ~= nil then early = false end
    if n > 100000 then error("job never finished") end
  end
end"""


def flip(b, i, bit=0):
    b = bytearray(b)
    b[i] ^= 1 << bit
    return bytes(b)


def check(cond, label, what):
    if not cond:
        raise AssertionError("%s: %s" % (label, what))


def run(label, mk, shim):
    lua, ns = load(mk, shim)
    sha = lua.eval("function(ns, m) return ns.toHex(ns.sha512(m)) end")
    verify = lua.eval("function(ns, p, m, s) return ns.ed25519Verify(p, m, s) end")
    job = lua.eval(RUN_JOB)
    feed_msg = lua.eval(FEED_MSG)
    n = 0

    # 1. SHA-512 against hashlib, around the padding boundaries (111/112 bytes: one block or two).
    msgs = [b"", b"abc",
            b"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu",
            bytes((i * 7 + 3) % 256 for i in range(1000))]
    msgs += [bytes((i * 13 + k) % 256 for i in range(k)) for k in (111, 112, 127, 128, 129)]
    for m in msgs:
        check(sha(ns, m) == hashlib.sha512(m).hexdigest(), label, "sha512 of %d bytes" % len(m))
    check(sha(ns, b"abc") == "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
          "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f", label, "sha512('abc') FIPS 180 value")
    n += len(msgs) + 1

    # 2. RFC 8032 7.1 vectors, then tampering: one bit of the message, of R, of S, of the public key; S + L.
    for name, _sk, pk, m, s in RFC8032:
        pub, msg, sig = bytes.fromhex(pk), bytes.fromhex(m), bytes.fromhex(s)
        check(verify(ns, pub, msg, sig) is True, label, name + " verifies")
        if msg:
            check(verify(ns, pub, flip(msg, len(msg) // 2, 3), sig) is False, label, name + " flipped message bit")
        check(verify(ns, pub, msg + b"\0", sig) is False, label, name + " extra message byte")
        check(verify(ns, pub, msg, flip(sig, 5, 1)) is False, label, name + " flipped R bit")
        check(verify(ns, pub, msg, flip(sig, 40, 6)) is False, label, name + " flipped S bit")
        check(verify(ns, flip(pub, 9, 2), msg, sig) is False, label, name + " flipped public key bit")
        sig_l = sig[:32] + (int.from_bytes(sig[32:], "little") + L).to_bytes(32, "little")
        check(ref.verify(pub, msg, sig_l) is False, label, name + " S + L rejected by the reference")
        check(verify(ns, pub, msg, sig_l) is False, label, name + " non-canonical S + L")
        n += 7
    pub, msg, sig = (bytes.fromhex(RFC8032[2][2]), bytes.fromhex(RFC8032[2][3]), bytes.fromhex(RFC8032[2][4]))
    # Wrong lengths and wrong types: false, never an error.
    for p_, m_, s_, what in [(pub[:31], msg, sig, "31-byte key"), (pub + b"\0", msg, sig, "33-byte key"),
                             (pub, msg, sig[:63], "63-byte sig"), (pub, msg, sig + b"\0", "65-byte sig"),
                             (b"", msg, b"", "empty key and sig"), (None, msg, sig, "nil key"),
                             (pub, None, sig, "nil msg"), (pub, msg, None, "nil sig"), (12, msg, sig, "number key")]:
        check(verify(ns, p_, m_, s_) is False, label, what)
        n += 1
    # S = L exactly, and S with its top bit set: not canonical.
    check(verify(ns, pub, msg, sig[:32] + L.to_bytes(32, "little")) is False, label, "S = L")
    check(verify(ns, pub, msg, sig[:32] + flip(sig[32:], 31, 7)) is False, label, "S top bit set")
    n += 2
    # Undecodable public keys and R values: y >= p, x = 0 with the sign bit set, a y with no x on the curve.
    y_big = (2 ** 255 - 1).to_bytes(32, "little")
    y_p = ref.p.to_bytes(32, "little")
    x0_neg = (1 | (1 << 255)).to_bytes(32, "little")
    y_bad = next(y for y in range(2, 100) if ref.recover_x(y, 0) is None).to_bytes(32, "little")
    for enc, what in [(y_big, "y >= p"), (y_p, "y = p"), (x0_neg, "x = 0 with sign 1"), (y_bad, "no x for y")]:
        check(ref.point_decompress(enc) is None, label, "the reference rejects " + what)
        check(verify(ns, enc, msg, sig) is False, label, "public key " + what)
        check(verify(ns, pub, msg, enc + sig[32:]) is False, label, "R " + what)
        n += 2
    # The neutral element (y = 1, x = 0, sign 0) decodes; it is just a key this signature does not match.
    check(verify(ns, (1).to_bytes(32, "little"), msg, sig) is False, label, "neutral element key")
    n += 1

    # 3. Site golden feed: every section verifies, the message construction matches the golden bytes, the kid matches.
    feed = json.loads(read(os.path.join(GOLDEN, "feed.v1.json")))
    bad = json.loads(read(os.path.join(GOLDEN, "feed.v1.bad-sig.json")))
    gpub = bytes.fromhex(read(os.path.join(GOLDEN, "feed.v1.pub.hex")).strip())
    gmsg = read(os.path.join(GOLDEN, "feed.v1.msg.txt"), "rb")
    kid = lua.eval("function(ns, p) return ns.toHex(ns.sha256(p)):sub(1, 16) end")(ns, gpub)
    check(kid == feed["kid"], label, "kid is the first 16 hex of SHA-256(pub): %s vs %s" % (kid, feed["kid"]))

    def section_msg(sec):
        m = feed_msg(sec["name"], sec["scope"], sec["t"], sec["body"])
        return m if isinstance(m, bytes) else m.encode("utf-8")

    raids = None
    for sec in feed["sections"]:
        m = section_msg(sec)
        if sec["name"] == "raids":
            raids = (m, bytes.fromhex(sec["sig"]))
            check(m == gmsg, label, "the raids message built in Lua equals feed.v1.msg.txt")
        check(verify(ns, gpub, m, bytes.fromhex(sec["sig"])) is True, label, "golden section %s verifies" % sec["name"])
        n += 1
    check(raids is not None, label, "the golden feed has a raids section")
    for sec in bad["sections"]:
        want = sec["name"] != "raids"
        got = verify(ns, gpub, section_msg(sec), bytes.fromhex(sec["sig"]))
        check(got is want, label, "bad-sig feed: section %s gives %s" % (sec["name"], got))
        n += 1

    # 4. Sliced job: several steps, the same result as ed25519Verify; tampering fails through the job too.
    rm, rs = raids
    ok, steps, early, d2, ok2 = job(ns, gpub, rm, rs, 200)
    check(ok is True and steps > 1 and early and d2 is True and ok2 is True, label,
          "job(200) on raids: ok=%s steps=%s early=%s again=%s,%s" % (ok, steps, early, d2, ok2))
    ok, steps, _, _, _ = job(ns, gpub, rm, rs, None)
    check(ok is True and steps == 1, label, "a job without a budget finishes in one step")
    ok, steps, _, d2, ok2 = job(ns, gpub, flip(rm, 30), rs, 200)
    check(ok is False and steps > 1 and d2 is True and ok2 is False, label, "a job on a tampered message is false")
    ok, steps, _, _, _ = job(ns, gpub[:31], rm, rs, 200)
    check(ok is False and steps == 1, label, "a job with a bad key length is done and false at once")
    # A verification run between two steps of another job leaves that job's results and slicing intact.
    nested = lua.eval("""function(ns, p, m, s)
      local outer = ns.ed25519Job(p, m, s)
      local done, ok = outer:step(100)
      local inner = ns.ed25519Verify(p, m, s)
      local n = 1
      while not done do done, ok = outer:step(100) n = n + 1 end
      return inner, ok, n
    end""")
    inner, outer_ok, outer_steps = nested(ns, gpub, rm, rs)
    check(inner is True and outer_ok is True and outer_steps > 2, label, "a verify between the steps of a job")
    n += 5

    # 5. Messages signed by the Python reference (random lengths 0..300, fixed seed).
    rng = random.Random(8032)
    seed = bytes(rng.randrange(256) for _ in range(32))
    rpub = ref.secret_to_public(seed)
    for _ in range(4):
        m = bytes(rng.randrange(256) for _ in range(rng.randrange(301)))
        s = ref.sign(seed, m)
        check(verify(ns, rpub, m, s) is True, label, "a reference signature over %d bytes" % len(m))
        check(verify(ns, rpub, m, flip(s, rng.randrange(64), rng.randrange(8))) is False, label,
              "a tampered reference signature over %d bytes" % len(m))
        n += 2
    return n


def main():
    # The Python reference against the site's golden: the test key's seed is 00 01 .. 1f, and Ed25519 is deterministic.
    gpub = read(os.path.join(GOLDEN, "feed.v1.pub.hex")).strip()
    gmsg = read(os.path.join(GOLDEN, "feed.v1.msg.txt"), "rb")
    feed = json.loads(read(os.path.join(GOLDEN, "feed.v1.json")))
    raids = next(s for s in feed["sections"] if s["name"] == "raids")
    seed = bytes(range(32))
    if ref.secret_to_public(seed).hex() != gpub:
        raise AssertionError("ed25519_ref: the public key from seed 00..1f differs from feed.v1.pub.hex")
    if ref.sign(seed, gmsg).hex() != raids["sig"]:
        raise AssertionError("ed25519_ref: the signature over feed.v1.msg.txt differs from the golden raids sig")
    for name, sk, pk, m, s in RFC8032:
        sk, m = bytes.fromhex(sk), bytes.fromhex(m)
        if ref.secret_to_public(sk).hex() != pk or ref.sign(sk, m).hex() != s or not ref.verify(bytes.fromhex(pk), m, bytes.fromhex(s)):
            raise AssertionError("ed25519_ref: RFC 8032 %s not reproduced" % name)
    for label, mk, shim in [("luajit", LJ.LuaRuntime, False), ("lua51", L51.LuaRuntime, True)]:
        n = run(label, mk, shim)
        print("crypto %s: %d checks ok" % (label, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
