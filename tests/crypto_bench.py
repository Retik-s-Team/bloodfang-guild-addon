# Timing report for addon/Crypto.lua: Ed25519 verification of every section of the golden feed, under LuaJIT and under
# Lua 5.1 with tests/bitshim.lua. Not a test (no assertions on time). `python tests/crypto_bench.py [budget]`.
import json
import os
import re
import statistics
import sys
import time

import lupa.lua51 as L51
import lupa.luajit21 as LJ

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
GOLDEN = os.path.join(ROOT, "contract", "golden", "feed")
BUDGET = 1000  # the recommended per-frame budget for job:step, in work units
RUNS = 5


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load(mk, shim):
    lua = mk()
    ns = lua.table()
    if shim:
        lua.execute(read(os.path.join(HERE, "bitshim.lua")))
    loader = lua.eval("function(src, name, ns) local f = assert(loadstring(src, name)) return f('Guildaddon', ns) end")
    loader(read(os.path.join(ROOT, "addon", "Codec.lua")), "Codec.lua", ns)
    # Bench-only instrumentation of a copy: each job adds up the work units of its steps in job.units.
    src = read(os.path.join(ROOT, "addon", "Crypto.lua"))
    hook = "  work, limit = w0, l0\n"
    if src.count(hook) != 1:
        raise SystemExit("crypto_bench: cannot instrument Crypto.lua (Job:step changed?)")
    src = src.replace(hook, "  self.units = (self.units or 0) + work\n" + hook)
    loader(src, "Crypto.lua", ns)
    return lua, ns


SHA_UNITS = int(re.search(r"^local SHA_UNITS = (\d+)$", read(os.path.join(ROOT, "addon", "Crypto.lua")), re.M).group(1))


def median_ms(fn):
    times = []
    for _ in range(RUNS):
        t = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def measure(mk, shim, sections, pub, budget):
    lua, ns = load(mk, shim)
    msg_of = lua.eval("""function(name, scope, t, body)
      return "BF-FEED-1\\n" .. name .. "\\n" .. scope .. "\\n" .. tostring(t) .. "\\n" .. body end""")
    verify = lua.eval("function(ns, p, m, s) return ns.ed25519Verify(p, m, s) end")
    sha = lua.eval("function(ns, m) return #ns.sha512(m) end")
    new_job = lua.eval("function(ns, p, m, s) return ns.ed25519Job(p, m, s) end")
    units = lua.eval("function(ns, p, m, s) local j = ns.ed25519Job(p, m, s) j:step() return j.units end")
    out = {}
    for sec in sections:
        m = msg_of(sec["name"], sec["scope"], sec["t"], sec["body"])
        m = m if isinstance(m, bytes) else m.encode("utf-8")
        sig = bytes.fromhex(sec["sig"])
        if verify(ns, pub, m, sig) is not True:  # also the warm-up (base point table, JIT traces)
            raise SystemExit("crypto_bench: section %s does not verify" % sec["name"])
        total = median_ms(lambda: verify(ns, pub, m, sig))
        hashed = sig[:32] + pub + m
        sha_ms = median_ms(lambda: sha(ns, hashed))
        step_ms, steps = [], 0
        for _ in range(RUNS):
            job, n = new_job(ns, pub, m, sig), 0
            while True:
                t = time.perf_counter()
                done, ok = job.step(job, budget)
                step_ms.append((time.perf_counter() - t) * 1000)
                n += 1
                if done:
                    break
            if ok is not True:
                raise SystemExit("crypto_bench: job on %s failed" % sec["name"])
            steps = n
        out[sec["name"]] = dict(total=total, sha=sha_ms, curve=total - sha_ms, steps=steps,
                                step_med=statistics.median(step_ms), step_max=max(step_ms),
                                units=units(ns, pub, m, sig), blocks=(len(hashed) + 17 + 127) // 128)
    return out


def main(argv):
    budget = int(argv[1]) if len(argv) > 1 else BUDGET
    feed = json.loads(read(os.path.join(GOLDEN, "feed.v1.json")))
    pub = bytes.fromhex(read(os.path.join(GOLDEN, "feed.v1.pub.hex")).strip())
    sections = feed["sections"]
    jit = measure(LJ.LuaRuntime, False, sections, pub, budget)
    l51 = measure(L51.LuaRuntime, True, sections, pub, budget)
    print("Ed25519 verify per golden feed section: median of %d runs, ms. Job budget %d units per step." % (RUNS, budget))
    print("SHA = SHA-512 of R||A||M alone; curve = verify minus SHA; units = work units of the whole job.")
    hdr = "%-9s %5s %3s %5s | %-30s | %-30s | %5s" % ("section", "bytes", "blk", "units", "LuaJIT verify / SHA / curve",
                                                    "Lua 5.1+bitshim verify/SHA/crv", "steps")
    print(hdr)
    print("-" * len(hdr))
    for sec in sections:
        a, b = jit[sec["name"]], l51[sec["name"]]
        print("%-9s %5d %3d %5d | %8.2f %8.2f %8.2f    | %8.1f %8.1f %8.1f    | %5d" % (
            sec["name"], len(sec["body"].encode("utf-8")), a["blocks"], a["units"], a["total"], a["sha"], a["curve"],
            b["total"], b["sha"], b["curve"], a["steps"]))
    print()
    print("Per job step at budget %d (all sections, %d runs each): median / max ms" % (budget, RUNS))
    js = [s for r in jit.values() for s in (r["step_med"], r["step_max"])]
    ls = [s for r in l51.values() for s in (r["step_med"], r["step_max"])]
    print("  LuaJIT:          %.3f / %.3f" % (statistics.median(js[0::2]), max(js[1::2])))
    print("  Lua 5.1+bitshim: %.2f / %.2f  (the steps that hash with the bitshim are the slow ones)" % (
        statistics.median(ls[0::2]), max(ls[1::2])))
    unit_jit = statistics.median((r["curve"] / (r["units"] - SHA_UNITS * r["blocks"])) * 1000 for r in jit.values())
    unit_l51 = statistics.median((r["curve"] / (r["units"] - SHA_UNITS * r["blocks"])) * 1000 for r in l51.values())
    print("  one curve unit (field multiplication): LuaJIT %.2f us, Lua 5.1 %.2f us" % (unit_jit, unit_l51))
    print()
    print("Note: the real client's Lua 5.1 has a native C `bit` library. The bitshim here is pure Lua (32 loop turns per")
    print("bit operation), so the Lua 5.1 SHA-512 numbers (and the steps that hash) are pessimistic; the curve part uses no")
    print("bit operations, so its Lua 5.1 number is representative of the interpreter (on this machine).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
