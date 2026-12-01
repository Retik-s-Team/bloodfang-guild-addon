-- SHA-512 and Ed25519 signature verification (RFC 8032), for the site's signed feed sections and import strings.
-- Plain Lua 5.1 (the game's runtime) and LuaJIT. No game API calls here, so it runs in tests outside the game.
-- Verification only (public data): no secrets, so nothing here needs to be constant time.
--
--   ns.sha512(msg)                 -> 64-byte raw digest
--   ns.ed25519Verify(pub, msg, sig) -> true/false (pub 32 raw bytes, sig 64 raw bytes); never raises
--   ns.ed25519Job(pub, msg, sig)   -> job; job:step(budget) -> done, ok
--
-- A job spreads one verification over several frames. `budget` is in work units: one unit is one field multiplication
-- or squaring mod 2^255-19 (the curve part), and one 128-byte SHA-512 block counts as SHA_UNITS units (about the same
-- time). The job pauses only at checkpoints (each scalar bit of the ladder, every 8 squarings, each SHA-512 block), so
-- a step can run up to about 70 units past its budget. A whole verification is about 3,000 units plus 64 per block of
-- R || A || M. Suggested budget: 1000 units per frame (about 1.3 ms in the Lua 5.1 interpreter, 0.15 ms in LuaJIT, on a
-- desktop PC), so a feed section takes 4 to 5 frames.
local _, ns = ...
local bit = ns.bit or bit
local bxor, band = bit.bxor, bit.band
local floor, char, byte, sub, concat = math.floor, string.char, string.byte, string.sub, table.concat
local yield, HUGE = coroutine.yield, math.huge
local M32 = 4294967296

-- Work accounting for jobs: `work` counts units done in the current step, `limit` is the step's budget.
local work, limit = 0, HUGE
local function pause() if work >= limit then yield() end end
-- A SHA-512 block takes about 64 field multiplications' time in Lua 5.1 with a C `bit` library (measured: ~85 us of
-- arithmetic per block vs ~1.3 us per multiplication); LuaJIT hashes relatively slower (~200), but is fast anyway.
local SHA_UNITS = 64

-- ---------- SHA-512 (FIPS 180-4) on 64-bit words kept as hi/lo pairs of unsigned 32-bit numbers ----------
-- Rotations and shifts are plain arithmetic (OR of disjoint bit ranges is addition); only xor/and use `bit`.
-- The game's `bit` returns unsigned results and LuaJIT's signed ones: every bit result is normalised with % M32.
local H0 = { 0x6a09e667,0xf3bcc908,0xbb67ae85,0x84caa73b,0x3c6ef372,0xfe94f82b,0xa54ff53a,0x5f1d36f1,
  0x510e527f,0xade682d1,0x9b05688c,0x2b3e6c1f,0x1f83d9ab,0xfb41bd6b,0x5be0cd19,0x137e2179 }
local K = {
  0x428a2f98,0xd728ae22,0x71374491,0x23ef65cd,0xb5c0fbcf,0xec4d3b2f,0xe9b5dba5,0x8189dbbc,
  0x3956c25b,0xf348b538,0x59f111f1,0xb605d019,0x923f82a4,0xaf194f9b,0xab1c5ed5,0xda6d8118,
  0xd807aa98,0xa3030242,0x12835b01,0x45706fbe,0x243185be,0x4ee4b28c,0x550c7dc3,0xd5ffb4e2,
  0x72be5d74,0xf27b896f,0x80deb1fe,0x3b1696b1,0x9bdc06a7,0x25c71235,0xc19bf174,0xcf692694,
  0xe49b69c1,0x9ef14ad2,0xefbe4786,0x384f25e3,0x0fc19dc6,0x8b8cd5b5,0x240ca1cc,0x77ac9c65,
  0x2de92c6f,0x592b0275,0x4a7484aa,0x6ea6e483,0x5cb0a9dc,0xbd41fbd4,0x76f988da,0x831153b5,
  0x983e5152,0xee66dfab,0xa831c66d,0x2db43210,0xb00327c8,0x98fb213f,0xbf597fc7,0xbeef0ee4,
  0xc6e00bf3,0x3da88fc2,0xd5a79147,0x930aa725,0x06ca6351,0xe003826f,0x14292967,0x0a0e6e70,
  0x27b70a85,0x46d22ffc,0x2e1b2138,0x5c26c926,0x4d2c6dfc,0x5ac42aed,0x53380d13,0x9d95b3df,
  0x650a7354,0x8baf63de,0x766a0abb,0x3c77b2a8,0x81c2c92e,0x47edaee6,0x92722c85,0x1482353b,
  0xa2bfe8a1,0x4cf10364,0xa81a664b,0xbc423001,0xc24b8b70,0xd0f89791,0xc76c51a3,0x0654be30,
  0xd192e819,0xd6ef5218,0xd6990624,0x5565a910,0xf40e3585,0x5771202a,0x106aa070,0x32bbd1b8,
  0x19a4c116,0xb8d2d0c8,0x1e376c08,0x5141ab53,0x2748774c,0xdf8eeb99,0x34b0bcb5,0xe19b48a8,
  0x391c0cb3,0xc5c95a63,0x4ed8aa4a,0xe3418acb,0x5b9cca4f,0x7763e373,0x682e6ff3,0xd6b2b8a3,
  0x748f82ee,0x5defb2fc,0x78a5636f,0x43172f60,0x84c87814,0xa1f0ab72,0x8cc70208,0x1a6439ec,
  0x90befffa,0x23631e28,0xa4506ceb,0xde82bde9,0xbef9a3f7,0xb2c67915,0xc67178f2,0xe372532b,
  0xca273ece,0xea26619c,0xd186b8c7,0x21c0c207,0xeada7dd6,0xcde0eb1e,0xf57d4f7f,0xee6ed178,
  0x06f067aa,0x72176fba,0x0a637dc5,0xa2c898a6,0x113f9804,0xbef90dae,0x1b710b35,0x131c471b,
  0x28db77f5,0x23047d84,0x32caab7b,0x40c72493,0x3c9ebe0a,0x15c9bebc,0x431d67c4,0x9c100d4c,
  0x4cc5d4be,0xcb3e42b6,0x597f299c,0xfc657e2a,0x5fcb6fab,0x3ad6faec,0x6c44198c,0x4a475817 }

-- (h, l) rotated right by n < 32 bits, with p = 2^n and q = 2^(32-n). For n >= 32 swap h and l and use n - 32.
local function rotr(h, l, p, q)
  local hl, ll = h % p, l % p
  return (h - hl) / p + ll * q, (l - ll) / p + hl * q
end
-- x3(a, b, c) = a xor b xor c, two-argument calls only (safe in every client).
local function x3(a, b, c) return bxor(bxor(a, b), c) % M32 end

-- `onBlock`, when given, is called after each 128-byte block (jobs use it to pause).
local function sha512(msg, onBlock)
  local len = #msg
  local bits = len * 8
  local tail = {}
  for i = 7, 0, -1 do tail[#tail + 1] = char(floor(bits / 2 ^ (8 * i)) % 256) end
  msg = msg .. "\128" .. string.rep("\0", (111 - len) % 128) .. string.rep("\0", 8) .. concat(tail)
  local h = {}
  for i = 1, 16 do h[i] = H0[i] end
  local wh, wl = {}, {}
  for blk = 1, #msg, 128 do
    for i = 0, 15 do
      local o = blk + 8 * i
      local a1, a2, a3, a4, b1, b2, b3, b4 = byte(msg, o, o + 7)
      wh[i] = ((a1 * 256 + a2) * 256 + a3) * 256 + a4
      wl[i] = ((b1 * 256 + b2) * 256 + b3) * 256 + b4
    end
    for i = 16, 79 do
      local xh, xl = wh[i - 15], wl[i - 15]
      local r1h, r1l = rotr(xh, xl, 2, 2147483648)
      local r8h, r8l = rotr(xh, xl, 256, 16777216)
      local xll = xl % 128
      local s0h = x3(r1h, r8h, (xh - xh % 128) / 128)
      local s0l = x3(r1l, r8l, (xl - xll) / 128 + (xh % 128) * 33554432)
      local yh, yl = wh[i - 2], wl[i - 2]
      local r19h, r19l = rotr(yh, yl, 524288, 8192)
      local r61h, r61l = rotr(yl, yh, 536870912, 8) -- 61 = 32 + 29
      local s1h = x3(r19h, r61h, (yh - yh % 64) / 64)
      local s1l = x3(r19l, r61l, (yl - yl % 64) / 64 + (yh % 64) * 67108864)
      local lo = wl[i - 16] + s0l + wl[i - 7] + s1l
      local c = lo % M32
      wl[i] = c
      wh[i] = (wh[i - 16] + s0h + wh[i - 7] + s1h + (lo - c) / M32) % M32
    end
    local ah, al, bh, bl, ch, cl, dh, dl = h[1], h[2], h[3], h[4], h[5], h[6], h[7], h[8]
    local eh, el, fh, fl, gh, gl, hh, hl = h[9], h[10], h[11], h[12], h[13], h[14], h[15], h[16]
    for i = 0, 79 do
      local r14h, r14l = rotr(eh, el, 16384, 262144)
      local r18h, r18l = rotr(eh, el, 262144, 16384)
      local r41h, r41l = rotr(el, eh, 512, 8388608) -- 41 = 32 + 9
      local S1h, S1l = x3(r14h, r18h, r41h), x3(r14l, r18l, r41l)
      local chh = bxor(gh, band(eh, bxor(fh, gh))) % M32
      local chl = bxor(gl, band(el, bxor(fl, gl))) % M32
      local t1l = hl + S1l + chl + K[2 * i + 2] + wl[i]
      local c = t1l % M32
      local t1h = hh + S1h + chh + K[2 * i + 1] + wh[i] + (t1l - c) / M32
      t1l = c
      local r28h, r28l = rotr(ah, al, 268435456, 16)
      local r34h, r34l = rotr(al, ah, 4, 1073741824) -- 34 = 32 + 2
      local r39h, r39l = rotr(al, ah, 128, 33554432) -- 39 = 32 + 7
      local S0h, S0l = x3(r28h, r34h, r39h), x3(r28l, r34l, r39l)
      -- maj = (a and b) + (c and (a xor b)): the two parts share no bits.
      local mjh = band(ah, bh) % M32 + band(ch, bxor(ah, bh)) % M32
      local mjl = band(al, bl) % M32 + band(cl, bxor(al, bl)) % M32
      hh, hl, gh, gl, fh, fl = gh, gl, fh, fl, eh, el
      local el2 = dl + t1l
      local c2 = el2 % M32
      eh, el = (dh + t1h + (el2 - c2) / M32) % M32, c2
      dh, dl, ch, cl, bh, bl = ch, cl, bh, bl, ah, al
      local al2 = t1l + S0l + mjl
      local c3 = al2 % M32
      ah, al = (t1h + S0h + mjh + (al2 - c3) / M32) % M32, c3
    end
    local v = { ah, al, bh, bl, ch, cl, dh, dl, eh, el, fh, fl, gh, gl, hh, hl }
    for i = 1, 15, 2 do
      local lo = h[i + 1] + v[i + 1]
      local c = lo % M32
      h[i + 1] = c
      h[i] = (h[i] + v[i] + (lo - c) / M32) % M32
    end
    if onBlock then onBlock() end
  end
  local out = {}
  for i = 1, 16 do local x = h[i] out[i] = char(floor(x / 16777216) % 256, floor(x / 65536) % 256, floor(x / 256) % 256, x % 256) end
  return concat(out)
end
function ns.sha512(msg) return sha512(msg) end

-- ---------- Field arithmetic mod p = 2^255 - 19 ----------
-- An element is a table of 15 limbs of 17 bits (radix 2^17, 15 * 17 = 255), little-endian, value sum(l[i] * 2^(17(i-1))).
-- No bit operations. Exactness in doubles (53-bit mantissa): fmul/fsq return limbs with |l| < 2^18; fadd/fsub of such
-- results give |l| < 2^20 at most here (never more than three of them summed before a multiplication). A product
-- column is at most 15 products, the 14 wrapped ones (2^255 = 19 mod p) times 19: (1 + 14 * 19) * 2^(2*20) < 2^49.
-- The carry chain uses % (exact for a power-of-two modulus on doubles) and leaves limbs in [0, 2^17), except limb 2,
-- which gets the last small carry (|carry| < 2^17), so |l| < 2^18. (Measured over random verifications: inputs stay
-- below 2^18.6, columns below 2^43.5.) fmul and fsq were generated (fully unrolled: much faster in the Lua 5.1 interpreter).
local function fmul(o, a, b)
  work = work + 1
  local a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14 = a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12], a[13], a[14], a[15]
  local b0, b1, b2, b3, b4, b5, b6, b7, b8, b9, b10, b11, b12, b13, b14 = b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]
  local r0 = a0*b0 + 19*(a1*b14 + a2*b13 + a3*b12 + a4*b11 + a5*b10 + a6*b9 + a7*b8 + a8*b7 + a9*b6 + a10*b5 + a11*b4 + a12*b3 + a13*b2 + a14*b1)
  local r1 = a0*b1 + a1*b0 + 19*(a2*b14 + a3*b13 + a4*b12 + a5*b11 + a6*b10 + a7*b9 + a8*b8 + a9*b7 + a10*b6 + a11*b5 + a12*b4 + a13*b3 + a14*b2)
  local r2 = a0*b2 + a1*b1 + a2*b0 + 19*(a3*b14 + a4*b13 + a5*b12 + a6*b11 + a7*b10 + a8*b9 + a9*b8 + a10*b7 + a11*b6 + a12*b5 + a13*b4 + a14*b3)
  local r3 = a0*b3 + a1*b2 + a2*b1 + a3*b0 + 19*(a4*b14 + a5*b13 + a6*b12 + a7*b11 + a8*b10 + a9*b9 + a10*b8 + a11*b7 + a12*b6 + a13*b5 + a14*b4)
  local r4 = a0*b4 + a1*b3 + a2*b2 + a3*b1 + a4*b0 + 19*(a5*b14 + a6*b13 + a7*b12 + a8*b11 + a9*b10 + a10*b9 + a11*b8 + a12*b7 + a13*b6 + a14*b5)
  local r5 = a0*b5 + a1*b4 + a2*b3 + a3*b2 + a4*b1 + a5*b0 + 19*(a6*b14 + a7*b13 + a8*b12 + a9*b11 + a10*b10 + a11*b9 + a12*b8 + a13*b7 + a14*b6)
  local r6 = a0*b6 + a1*b5 + a2*b4 + a3*b3 + a4*b2 + a5*b1 + a6*b0 + 19*(a7*b14 + a8*b13 + a9*b12 + a10*b11 + a11*b10 + a12*b9 + a13*b8 + a14*b7)
  local r7 = a0*b7 + a1*b6 + a2*b5 + a3*b4 + a4*b3 + a5*b2 + a6*b1 + a7*b0 + 19*(a8*b14 + a9*b13 + a10*b12 + a11*b11 + a12*b10 + a13*b9 + a14*b8)
  local r8 = a0*b8 + a1*b7 + a2*b6 + a3*b5 + a4*b4 + a5*b3 + a6*b2 + a7*b1 + a8*b0 + 19*(a9*b14 + a10*b13 + a11*b12 + a12*b11 + a13*b10 + a14*b9)
  local r9 = a0*b9 + a1*b8 + a2*b7 + a3*b6 + a4*b5 + a5*b4 + a6*b3 + a7*b2 + a8*b1 + a9*b0 + 19*(a10*b14 + a11*b13 + a12*b12 + a13*b11 + a14*b10)
  local r10 = a0*b10 + a1*b9 + a2*b8 + a3*b7 + a4*b6 + a5*b5 + a6*b4 + a7*b3 + a8*b2 + a9*b1 + a10*b0 + 19*(a11*b14 + a12*b13 + a13*b12 + a14*b11)
  local r11 = a0*b11 + a1*b10 + a2*b9 + a3*b8 + a4*b7 + a5*b6 + a6*b5 + a7*b4 + a8*b3 + a9*b2 + a10*b1 + a11*b0 + 19*(a12*b14 + a13*b13 + a14*b12)
  local r12 = a0*b12 + a1*b11 + a2*b10 + a3*b9 + a4*b8 + a5*b7 + a6*b6 + a7*b5 + a8*b4 + a9*b3 + a10*b2 + a11*b1 + a12*b0 + 19*(a13*b14 + a14*b13)
  local r13 = a0*b13 + a1*b12 + a2*b11 + a3*b10 + a4*b9 + a5*b8 + a6*b7 + a7*b6 + a8*b5 + a9*b4 + a10*b3 + a11*b2 + a12*b1 + a13*b0 + 19*(a14*b14)
  local r14 = a0*b14 + a1*b13 + a2*b12 + a3*b11 + a4*b10 + a5*b9 + a6*b8 + a7*b7 + a8*b6 + a9*b5 + a10*b4 + a11*b3 + a12*b2 + a13*b1 + a14*b0
  local c
  c = r0 % 131072 r1 = r1 + (r0 - c) / 131072 r0 = c
  c = r1 % 131072 r2 = r2 + (r1 - c) / 131072 r1 = c
  c = r2 % 131072 r3 = r3 + (r2 - c) / 131072 r2 = c
  c = r3 % 131072 r4 = r4 + (r3 - c) / 131072 r3 = c
  c = r4 % 131072 r5 = r5 + (r4 - c) / 131072 r4 = c
  c = r5 % 131072 r6 = r6 + (r5 - c) / 131072 r5 = c
  c = r6 % 131072 r7 = r7 + (r6 - c) / 131072 r6 = c
  c = r7 % 131072 r8 = r8 + (r7 - c) / 131072 r7 = c
  c = r8 % 131072 r9 = r9 + (r8 - c) / 131072 r8 = c
  c = r9 % 131072 r10 = r10 + (r9 - c) / 131072 r9 = c
  c = r10 % 131072 r11 = r11 + (r10 - c) / 131072 r10 = c
  c = r11 % 131072 r12 = r12 + (r11 - c) / 131072 r11 = c
  c = r12 % 131072 r13 = r13 + (r12 - c) / 131072 r12 = c
  c = r13 % 131072 r14 = r14 + (r13 - c) / 131072 r13 = c
  c = r14 % 131072 r0 = r0 + 19 * ((r14 - c) / 131072) r14 = c
  c = r0 % 131072 r1 = r1 + (r0 - c) / 131072 r0 = c
  o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[9], o[10], o[11], o[12], o[13], o[14], o[15] = r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14
end
local function fsq(o, a)
  work = work + 1
  local a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14 = a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12], a[13], a[14], a[15]
  local d0, d1, d2, d3, d4, d5, d6, d7, d8, d9, d10, d11, d12, d13 = 2*a0, 2*a1, 2*a2, 2*a3, 2*a4, 2*a5, 2*a6, 2*a7, 2*a8, 2*a9, 2*a10, 2*a11, 2*a12, 2*a13
  local r0 = a0*a0 + 19*(d1*a14 + d2*a13 + d3*a12 + d4*a11 + d5*a10 + d6*a9 + d7*a8)
  local r1 = d0*a1 + 19*(d2*a14 + d3*a13 + d4*a12 + d5*a11 + d6*a10 + d7*a9 + a8*a8)
  local r2 = d0*a2 + a1*a1 + 19*(d3*a14 + d4*a13 + d5*a12 + d6*a11 + d7*a10 + d8*a9)
  local r3 = d0*a3 + d1*a2 + 19*(d4*a14 + d5*a13 + d6*a12 + d7*a11 + d8*a10 + a9*a9)
  local r4 = d0*a4 + d1*a3 + a2*a2 + 19*(d5*a14 + d6*a13 + d7*a12 + d8*a11 + d9*a10)
  local r5 = d0*a5 + d1*a4 + d2*a3 + 19*(d6*a14 + d7*a13 + d8*a12 + d9*a11 + a10*a10)
  local r6 = d0*a6 + d1*a5 + d2*a4 + a3*a3 + 19*(d7*a14 + d8*a13 + d9*a12 + d10*a11)
  local r7 = d0*a7 + d1*a6 + d2*a5 + d3*a4 + 19*(d8*a14 + d9*a13 + d10*a12 + a11*a11)
  local r8 = d0*a8 + d1*a7 + d2*a6 + d3*a5 + a4*a4 + 19*(d9*a14 + d10*a13 + d11*a12)
  local r9 = d0*a9 + d1*a8 + d2*a7 + d3*a6 + d4*a5 + 19*(d10*a14 + d11*a13 + a12*a12)
  local r10 = d0*a10 + d1*a9 + d2*a8 + d3*a7 + d4*a6 + a5*a5 + 19*(d11*a14 + d12*a13)
  local r11 = d0*a11 + d1*a10 + d2*a9 + d3*a8 + d4*a7 + d5*a6 + 19*(d12*a14 + a13*a13)
  local r12 = d0*a12 + d1*a11 + d2*a10 + d3*a9 + d4*a8 + d5*a7 + a6*a6 + 19*(d13*a14)
  local r13 = d0*a13 + d1*a12 + d2*a11 + d3*a10 + d4*a9 + d5*a8 + d6*a7 + 19*(a14*a14)
  local r14 = d0*a14 + d1*a13 + d2*a12 + d3*a11 + d4*a10 + d5*a9 + d6*a8 + a7*a7
  local c
  c = r0 % 131072 r1 = r1 + (r0 - c) / 131072 r0 = c
  c = r1 % 131072 r2 = r2 + (r1 - c) / 131072 r1 = c
  c = r2 % 131072 r3 = r3 + (r2 - c) / 131072 r2 = c
  c = r3 % 131072 r4 = r4 + (r3 - c) / 131072 r3 = c
  c = r4 % 131072 r5 = r5 + (r4 - c) / 131072 r4 = c
  c = r5 % 131072 r6 = r6 + (r5 - c) / 131072 r5 = c
  c = r6 % 131072 r7 = r7 + (r6 - c) / 131072 r6 = c
  c = r7 % 131072 r8 = r8 + (r7 - c) / 131072 r7 = c
  c = r8 % 131072 r9 = r9 + (r8 - c) / 131072 r8 = c
  c = r9 % 131072 r10 = r10 + (r9 - c) / 131072 r9 = c
  c = r10 % 131072 r11 = r11 + (r10 - c) / 131072 r10 = c
  c = r11 % 131072 r12 = r12 + (r11 - c) / 131072 r11 = c
  c = r12 % 131072 r13 = r13 + (r12 - c) / 131072 r12 = c
  c = r13 % 131072 r14 = r14 + (r13 - c) / 131072 r13 = c
  c = r14 % 131072 r0 = r0 + 19 * ((r14 - c) / 131072) r14 = c
  c = r0 % 131072 r1 = r1 + (r0 - c) / 131072 r0 = c
  o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[9], o[10], o[11], o[12], o[13], o[14], o[15] = r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14
end
local function fnew() return { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 } end
local function fset(o, a) for i = 1, 15 do o[i] = a[i] end return o end
local function fadd(o, a, b) for i = 1, 15 do o[i] = a[i] + b[i] end end
local function fsub(o, a, b) for i = 1, 15 do o[i] = a[i] - b[i] end end
local function fneg(o, a) for i = 1, 15 do o[i] = -a[i] end end
local function fsqn(o, a, n) -- o = a^(2^n)
  fsq(o, a)
  for i = 2, n do
    fsq(o, o)
    if i % 8 == 0 then pause() end
  end
end
local ONE = { 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }
local D = { 96419, 68012, 54130, 93885, 7562, 27146, 114729, 77824, 96744, 15547, 78288, 118385, 46847, 92017, 83981 }
local D2 = { 61785, 4953, 108261, 56698, 15125, 54292, 98386, 24577, 62417, 31095, 25504, 105699, 93695, 52962, 36891 }
local SQRTM1 = { 41136, 107783, 100041, 71837, 65095, 13673, 68704, 85598, 130007, 19614, 54080, 123237, 64541, 74754, 44556 }
local BX = { 120090, 18322, 101208, 22826, 23163, 66729, 45853, 47314, 120540, 71934, 10552, 32728, 55013, 112286, 34212 }
local BY = { 26200, 78643, 104857, 52428, 26214, 78643, 104857, 52428, 26214, 78643, 104857, 52428, 26214, 78643, 104857 }
local BT = { 122275, 119515, 107180, 44475, 70959, 954, 115326, 64065, 44003, 83762, 113299, 52396, 96439, 63614, 106013 }

-- The unique representative in [0, p) as 15 limbs in [0, 2^17).
local function freeze(a)
  local r = fset({}, a)
  repeat
    local moved = false
    for i = 1, 14 do
      local x = r[i]
      local c = x % 131072
      if c ~= x then moved = true r[i] = c r[i + 1] = r[i + 1] + (x - c) / 131072 end
    end
    local x = r[15]
    local c = x % 131072
    if c ~= x then moved = true r[15] = c r[1] = r[1] + 19 * ((x - c) / 131072) end
  until not moved
  local ge = r[1] >= 131053 -- value >= p = (2^17 - 19) + sum over limbs 2..15 of (2^17 - 1) * 2^(17(i-1))
  for i = 2, 15 do if r[i] ~= 131071 then ge = false break end end
  if ge then
    r[1] = r[1] - 131053
    for i = 2, 15 do r[i] = 0 end
  end
  return r
end
local function fzero(a) local r = freeze(a) for i = 1, 15 do if r[i] ~= 0 then return false end end return true end
local function fodd(a) return freeze(a)[1] % 2 end

-- 32 little-endian bytes -> element (bit 255 ignored) and whether the 255-bit value is < p (canonical).
local function fromBytes(s)
  local o, acc, n = {}, 0, 0
  for i = 1, 32 do
    acc = acc + byte(s, i) * 2 ^ n
    n = n + 8
    if n >= 17 and #o < 15 then
      local c = acc % 131072
      o[#o + 1] = c
      acc = (acc - c) / 131072
      n = n - 17
    end
  end
  local canon = o[1] < 131053
  for i = 2, 15 do if o[i] ~= 131071 then canon = true break end end
  return o, canon
end
-- Element -> 32 little-endian bytes (canonical, bit 255 clear).
local function toBytes(a)
  local r = freeze(a)
  local out, acc, n = {}, 0, 0
  for i = 1, 15 do
    acc = acc + r[i] * 2 ^ n
    n = n + 17
    while n >= 8 do
      local c = acc % 256
      out[#out + 1] = c
      acc = (acc - c) / 256
      n = n - 8
    end
  end
  out[32] = acc
  return out
end

-- z^(2^250 - 1) and z^11: the shared start of the inversion and the square root exponent chains (as in ref10).
local function pow250(z)
  local z2, t, z9, z11, a, b = fnew(), fnew(), fnew(), fnew(), fnew(), fnew()
  fsq(z2, z)          -- 2
  fsqn(t, z2, 2)      -- 8
  fmul(z9, t, z)      -- 9
  fmul(z11, z2, z9)   -- 11
  fsq(t, z11)         -- 22
  fmul(a, t, z9)      -- 2^5 - 1
  fsqn(t, a, 5) fmul(a, t, a)    -- 2^10 - 1
  local a10 = fset(fnew(), a)
  fsqn(t, a, 10) fmul(a, t, a)   -- 2^20 - 1
  fsqn(t, a, 20) fmul(a, t, a)   -- 2^40 - 1
  fsqn(t, a, 10) fmul(a, t, a10) -- 2^50 - 1
  local a50 = fset(fnew(), a)
  fsqn(t, a, 50) fmul(b, t, a)   -- 2^100 - 1
  fsqn(t, b, 100) fmul(b, t, b)  -- 2^200 - 1
  fsqn(t, b, 50) fmul(a, t, a50) -- 2^250 - 1
  return a, z11
end
local function finv(o, z) -- z^(p - 2) = z^(2^255 - 21)
  local a, z11 = pow250(z)
  local t = fnew()
  fsqn(t, a, 5)
  fmul(o, t, z11)
end
local function fpow22523(o, z) -- z^((p - 5) / 8) = z^(2^252 - 3)
  local a = pow250(z)
  local t = fnew()
  fsqn(t, a, 2)
  fmul(o, t, z)
end

-- ---------- Points on -x^2 + y^2 = 1 + d x^2 y^2 (ref10 representations) ----------
-- p3: {X, Y, Z, T} extended (x = X/Z, y = Y/Z, xy = T/Z); p2: {X, Y, Z}; p1p1: {X, Y, Z, T} completed
-- (x = X/Z, y = Y/T); cached: {Y+X, Y-X, Z, 2dT}.
local function newPoint() return { fnew(), fnew(), fnew(), fnew() } end
local T0 = fnew()
local function dbl(r, p) -- p1p1 r = 2 * p (p2 or p3): 4 squarings
  local X, Y, Z, T = r[1], r[2], r[3], r[4]
  fsq(X, p[1])
  fsq(Z, p[2])
  fsq(T, p[3]) fadd(T, T, T)
  fadd(Y, p[1], p[2])
  fsq(T0, Y)
  fadd(Y, Z, X)
  fsub(Z, Z, X)
  fsub(X, T0, Y)
  fsub(T, T, Z)
end
local function toP2(r, p) -- p1p1 -> p2: 3 multiplications
  fmul(r[1], p[1], p[4])
  fmul(r[2], p[2], p[3])
  fmul(r[3], p[3], p[4])
end
local function toP3(r, p) -- p1p1 -> p3: 4 multiplications
  fmul(r[1], p[1], p[4])
  fmul(r[2], p[2], p[3])
  fmul(r[3], p[3], p[4])
  fmul(r[4], p[1], p[2])
end
local function toCached(r, p) -- p3 -> cached: 1 multiplication
  fadd(r[1], p[2], p[1])
  fsub(r[2], p[2], p[1])
  fset(r[3], p[3])
  fmul(r[4], p[4], D2)
end
local function addSub(r, p, q, neg) -- p1p1 r = p (p3) + q (cached), or p - q when neg: 4 multiplications
  local X, Y, Z, T = r[1], r[2], r[3], r[4]
  local qp, qm = q[1], q[2]
  if neg then qp, qm = qm, qp end
  fadd(X, p[2], p[1])
  fsub(Y, p[2], p[1])
  fmul(Z, X, qp)
  fmul(Y, Y, qm)
  fmul(T, q[4], p[4])
  fmul(X, p[3], q[3])
  fadd(T0, X, X)
  fsub(X, Z, Y)
  fadd(Y, Z, Y)
  if neg then fsub(Z, T0, T) fadd(T, T0, T) else fadd(Z, T0, T) fsub(T, T0, T) end
end

-- The odd multiples P, 3P, ..., 15P of a p3 point, cached.
local function oddMultiples(P)
  local out, t, u, p2 = {}, newPoint(), newPoint(), newPoint()
  out[1] = newPoint() toCached(out[1], P)
  dbl(t, P) toP3(p2, t)
  for i = 2, 8 do
    addSub(t, p2, out[i - 1]) toP3(u, t)
    out[i] = newPoint() toCached(out[i], u)
    pause()
  end
  return out
end
local baseTable -- oddMultiples of the base point, made by the first verification

-- Decodes a point (RFC 8032 5.1.3) and returns its negation as p3, or nil when the bytes are not a valid point.
local function decodeNeg(s)
  local y, canon = fromBytes(s)
  if not canon then return nil end
  local sign = floor(byte(s, 32) / 128)
  local u, v, v3, x, t = fnew(), fnew(), fnew(), fnew(), fnew()
  fsq(u, y)
  fmul(v, u, D) fadd(v, v, ONE) -- v = d y^2 + 1
  fsub(u, u, ONE)               -- u = y^2 - 1
  fsq(v3, v) fmul(v3, v3, v)    -- v^3
  fsq(x, v3) fmul(x, x, v) fmul(x, x, u) -- u v^7
  fpow22523(x, x)
  fmul(x, x, v3) fmul(x, x, u)  -- x = u v^3 (u v^7)^((p-5)/8)
  fsq(t, x) fmul(t, t, v)       -- v x^2
  local chk = fnew()
  fsub(chk, t, u)
  if not fzero(chk) then
    fadd(chk, t, u)
    if not fzero(chk) then return nil end
    fmul(x, x, SQRTM1)
  end
  local xr = freeze(x)
  local zero = true
  for i = 1, 15 do if xr[i] ~= 0 then zero = false break end end
  if zero and sign == 1 then return nil end
  local P = newPoint()
  if xr[1] % 2 == sign then fneg(P[1], xr) else fset(P[1], xr) end -- P = -A
  fset(P[2], y)
  fset(P[3], ONE)
  fmul(P[4], P[1], P[2])
  return P
end

-- ---------- Scalars mod L = 2^252 + 27742317777372353535851937790883648493 ----------
local LB = { [0] = 0xed, 0xd3, 0xf5, 0x5c, 0x1a, 0x63, 0x12, 0x58, 0xd6, 0x9c, 0xf7, 0xa2, 0xde, 0xf9, 0xde, 0x14,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x10 }
-- A 64-byte little-endian string mod L -> bytes [0..31] (TweetNaCl's modL; values stay small integers).
local function modL(h)
  local x = {}
  for i = 0, 63 do x[i] = byte(h, i + 1) end
  for i = 63, 32, -1 do
    local carry, j = 0, i - 32
    while j < i - 12 do
      x[j] = x[j] + carry - 16 * x[i] * LB[j - (i - 32)]
      carry = floor((x[j] + 128) / 256)
      x[j] = x[j] - carry * 256
      j = j + 1
    end
    x[j] = x[j] + carry
    x[i] = 0
  end
  local carry = 0
  for j = 0, 31 do
    x[j] = x[j] + carry - floor(x[31] / 16) * LB[j]
    carry = floor(x[j] / 256)
    x[j] = x[j] % 256
  end
  for j = 0, 31 do x[j] = x[j] - carry * LB[j] end
  local r = {}
  for i = 0, 31 do
    x[i + 1] = x[i + 1] + floor(x[i] / 256)
    r[i] = x[i] % 256
  end
  return r
end
-- Signed sliding window digits (odd, |d| <= 15, ref10's slide) of a scalar < 2^253 given as bytes [0..31].
local function slide(s)
  local r = {}
  for i = 0, 255 do r[i] = floor(s[floor(i / 8)] / 2 ^ (i % 8)) % 2 end
  for i = 0, 255 do
    if r[i] ~= 0 then
      for b = 1, 6 do
        if i + b > 255 then break end
        local rb = r[i + b]
        if rb ~= 0 then
          local v = rb * 2 ^ b
          if r[i] + v <= 15 then
            r[i] = r[i] + v
            r[i + b] = 0
          elseif r[i] - v >= -15 then
            r[i] = r[i] - v
            for k = i + b, 255 do
              if r[k] == 0 then r[k] = 1 break end
              r[k] = 0
            end
          else
            break
          end
        end
      end
    end
  end
  return r
end

-- ---------- Verification ----------
local function blockPause() work = work + SHA_UNITS pause() end

local function verify(pub, msg, sig)
  -- S must be canonical: S < L.
  local S, lt = {}, false
  for i = 0, 31 do S[i] = byte(sig, 33 + i) end
  for i = 31, 0, -1 do
    if S[i] ~= LB[i] then lt = S[i] < LB[i] break end
  end
  if not lt then return false end
  local A = decodeNeg(pub)
  if not A then return false end
  local k = modL(sha512(sub(sig, 1, 32) .. pub .. msg, blockPause))
  if not baseTable then
    local B = { fset(fnew(), BX), fset(fnew(), BY), fset(fnew(), ONE), fset(fnew(), BT) }
    baseTable = oddMultiples(B)
  end
  local Ai, Bi = oddMultiples(A), baseTable
  -- R' = [k](-A) + [S]B by a joint sliding window (Straus), then compare its encoding with R.
  local ka, sb = slide(k), slide(S)
  local top = 255
  while top >= 0 and ka[top] == 0 and sb[top] == 0 do top = top - 1 end
  local r = { fnew(), fset(fnew(), ONE), fset(fnew(), ONE) }
  local t, u = newPoint(), newPoint()
  for i = top, 0, -1 do
    dbl(t, r)
    local da, db = ka[i], sb[i]
    if da > 0 then toP3(u, t) addSub(t, u, Ai[(da + 1) / 2])
    elseif da < 0 then toP3(u, t) addSub(t, u, Ai[(1 - da) / 2], true) end
    if db > 0 then toP3(u, t) addSub(t, u, Bi[(db + 1) / 2])
    elseif db < 0 then toP3(u, t) addSub(t, u, Bi[(1 - db) / 2], true) end
    toP2(r, t)
    pause()
  end
  local zi, x, y = fnew(), fnew(), fnew()
  finv(zi, r[3])
  fmul(x, r[1], zi)
  fmul(y, r[2], zi)
  local enc = toBytes(y)
  enc[32] = enc[32] + 128 * fodd(x)
  for i = 1, 32 do if enc[i] ~= byte(sig, i) then return false end end
  return true
end

local Job = {}
Job.__index = Job
-- Runs at most about `budget` work units (nil: to the end). Returns done, ok; once done it keeps returning true, ok.
function Job:step(budget)
  if self.done then return true, self.ok end
  local w0, l0 = work, limit -- a verification may run inside another job's step
  work, limit = 0, budget or HUGE
  local fine, res = coroutine.resume(self.co)
  work, limit = w0, l0
  if not fine then
    self.done, self.ok, self.err = true, false, res
  elseif coroutine.status(self.co) == "dead" then
    self.done, self.ok = true, res == true
  end
  return self.done or false, self.ok
end

function ns.ed25519Job(pub, msg, sig)
  local job = setmetatable({}, Job)
  if type(pub) ~= "string" or type(msg) ~= "string" or type(sig) ~= "string" or #pub ~= 32 or #sig ~= 64 then
    job.done, job.ok = true, false
  else
    job.co = coroutine.create(function() return verify(pub, msg, sig) end)
  end
  return job
end

function ns.ed25519Verify(pub, msg, sig)
  local job = ns.ed25519Job(pub, msg, sig)
  local done, ok = job:step()
  return done and ok == true
end
