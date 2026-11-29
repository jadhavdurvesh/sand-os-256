"""Benchmark kernels, each written for the 64-bit baseline ('b64') and the 256-bit machine ('a256'; 'w128' also uses the widening multiply).

Every kernel's result is checked against ordinary Python integers, on every machine, before its counts are accepted. The baseline kernels use
only baseline instructions (the baseline interpreter rejects anything else). All counts are retired instructions; none is a time.
"""
import random
from veyrforge import assemble
from latticefire import Machine
from .baseline64 import Machine64

SEED = 20261129


def rng(tag):
    return random.Random(f"{SEED}:{tag}")


def le(vals, width_bytes):
    return b"".join(v.to_bytes(width_bytes, "little") for v in vals)


def limbs(x, lw, n):
    return [(x >> lw * i) & ((1 << lw) - 1) for i in range(n)]


def unlimbs(b, lw):
    return int.from_bytes(b, "little")


# ---------------------------------------------------------------------------------------------------------------------------------
def bigadd(bits, variant):
    lw = 64 if variant == "b64" else 256
    n, B = bits // lw, lw // 8
    asm = f""".text
_start:
  la a5, A
  la a6, B
  la a7, C
  li a8, {n}
  li a9, 0
loop:
  ld{lw} a10, [a5]
  ld{lw} a11, [a6]
  add a12, a10, a11
  sltu a13, a12, a10
  add a12, a12, a9
  sltu a14, a12, a9
  or a9, a13, a14
  st{lw} a12, [a7]
  addi a5, a5, {B}
  addi a6, a6, {B}
  addi a7, a7, {B}
  addi a8, a8, -1
  bne a8, a0, loop
  halt
.data
.align 32
A: .zero {bits // 8}
B: .zero {bits // 8}
C: .zero {bits // 8}
"""
    r = rng(f"bigadd{bits}")
    a, b = r.getrandbits(bits), r.getrandbits(bits)
    a |= 1 << (bits - 1); b |= 1 << (bits - 1)             # forces a carry out of the top limb

    def setup(m, img):
        put(m, img, "A", a.to_bytes(bits // 8, "little")); put(m, img, "B", b.to_bytes(bits // 8, "little"))

    def check(m, img):
        got = get(m, img, "C", bits // 8)
        assert int.from_bytes(got, "little") == (a + b) & ((1 << bits) - 1), "bigadd"
    return asm, setup, check


def bigmul(bits, variant):
    lw = {"b64": 64, "a256": 256, "w128": 128}[variant]
    n, B = bits // lw, lw // 8
    if variant == "w128":
        body = f"""  ld128 a14, [a10]
  wmul a15, a9, a14
  ld128 a17, [a11]
  add a15, a15, a17
  add a15, a15, a13
  flo a18, a15
  fhi a13, a15
  st128 a18, [a11]
"""
        final = "st128 a13, [a11]"
    else:
        body = f"""  ld{lw} a14, [a10]
  mul a15, a9, a14
  mulhu a16, a9, a14
  ld{lw} a17, [a11]
  add a15, a15, a17
  sltu a18, a15, a17
  add a15, a15, a13
  sltu a19, a15, a13
  add a16, a16, a18
  add a13, a16, a19
  st{lw} a15, [a11]
"""
        final = f"st{lw} a13, [a11]"
    asm = f""".text
_start:
  la a5, A
  la a6, B
  la a7, R
  li a8, {n}
outer:
  ld{lw if variant != 'w128' else 128} a9, [a5]
  addi a10, a6, 0
  addi a11, a7, 0
  li a12, {n}
  li a13, 0
inner:
{body}  addi a10, a10, {B}
  addi a11, a11, {B}
  addi a12, a12, -1
  bne a12, a0, inner
  {final}
  addi a5, a5, {B}
  addi a7, a7, {B}
  addi a8, a8, -1
  bne a8, a0, outer
  halt
.data
.align 32
A: .zero {bits // 8}
B: .zero {bits // 8}
R: .zero {bits // 4}
"""
    r = rng(f"bigmul{bits}")
    a, b = r.getrandbits(bits) | 1 << (bits - 1), r.getrandbits(bits) | 1 << (bits - 1)

    def setup(m, img):
        put(m, img, "A", a.to_bytes(bits // 8, "little")); put(m, img, "B", b.to_bytes(bits // 8, "little"))

    def check(m, img):
        assert int.from_bytes(get(m, img, "R", bits // 4), "little") == a * b, "bigmul"
    return asm, setup, check


def vecadd(count, variant):
    """Element-wise addition of two arrays of 64-bit integers (wrapping)."""
    if variant == "b64":
        step, ld, st, iters, add = 8, "ld64", "st64", count, "add"
    else:
        step, ld, st, iters, add = 32, "ld256", "st256", count // 4, "padd.64"
    asm = f""".text
_start:
  la a5, X
  la a6, Y
  la a7, Z
  li a8, {iters}
loop:
  {ld} a9, [a5]
  {ld} a10, [a6]
  {add} a9, a9, a10
  {st} a9, [a7]
  addi a5, a5, {step}
  addi a6, a6, {step}
  addi a7, a7, {step}
  addi a8, a8, -1
  bne a8, a0, loop
  halt
.data
.align 32
X: .zero {count * 8}
Y: .zero {count * 8}
Z: .zero {count * 8}
"""
    r = rng(f"vec{count}")
    xs = [r.getrandbits(64) for _ in range(count)]; ys = [r.getrandbits(64) for _ in range(count)]

    def setup(m, img):
        put(m, img, "X", le(xs, 8)); put(m, img, "Y", le(ys, 8))

    def check(m, img):
        got = get(m, img, "Z", count * 8)
        assert got == le([(x + y) & (2**64 - 1) for x, y in zip(xs, ys)], 8), "vecadd"
    return asm, setup, check


def modadd(iters, variant):
    """x <- (x + y) mod p, repeated; p is a 256-bit odd modulus with its top bit set and x, y < p."""
    r = rng("modadd")
    p = r.getrandbits(256) | 1 << 255 | 1
    x0, y = r.randrange(p), r.randrange(p)
    if variant == "a256":
        asm = f""".text
_start:
  la a5, V
  ld256 a6, [a5]
  ld256 a7, [a5 + 32]
  ld256 a8, [a5 + 64]
  li a9, {iters}
loop:
  add a10, a6, a7
  sltu a11, a10, a6
  sltu a12, a10, a8
  xori a12, a12, 1
  or a11, a11, a12
  neg a11, a11
  and a13, a8, a11
  sub a6, a10, a13
  addi a9, a9, -1
  bne a9, a0, loop
  st256 a6, [a5]
  halt
.data
.align 32
V: .zero 96
"""
    else:
        X, Y, P, T, D = [6, 7, 8, 9], [10, 11, 12, 13], [14, 15, 16, 17], [18, 19, 20, 21], [22, 23, 24, 25]
        c, c1, c2, co, bo, mask, cnt, tmp = 26, 27, 28, 29, 30, 31, 3, 4
        L = ["  la a5, V"] + [f"  ld64 a{X[i]}, [a5 + {8 * i}]" for i in range(4)] + [f"  ld64 a{Y[i]}, [a5 + {32 + 8 * i}]" for i in range(4)] \
            + [f"  ld64 a{P[i]}, [a5 + {64 + 8 * i}]" for i in range(4)] + [f"  li a{cnt}, {iters}", "loop:"]
        L += [f"  add a{T[0]}, a{X[0]}, a{Y[0]}", f"  sltu a{c}, a{T[0]}, a{X[0]}"]
        for i in range(1, 4):
            L += [f"  add a{tmp}, a{X[i]}, a{Y[i]}", f"  sltu a{c1}, a{tmp}, a{X[i]}", f"  add a{T[i]}, a{tmp}, a{c}", f"  sltu a{c2}, a{T[i]}, a{c}", f"  or a{c}, a{c1}, a{c2}"]
        L += [f"  addi a{co}, a{c}, 0", f"  sub a{D[0]}, a{T[0]}, a{P[0]}", f"  sltu a{c}, a{T[0]}, a{P[0]}"]
        for i in range(1, 4):
            L += [f"  sub a{tmp}, a{T[i]}, a{P[i]}", f"  sltu a{c1}, a{T[i]}, a{P[i]}", f"  sub a{D[i]}, a{tmp}, a{c}", f"  sltu a{c2}, a{tmp}, a{c}", f"  or a{c}, a{c1}, a{c2}"]
        L += [f"  xori a{bo}, a{c}, 1", f"  or a{bo}, a{bo}, a{co}", f"  neg a{mask}, a{bo}"]
        for i in range(4):
            L += [f"  xor a{tmp}, a{T[i]}, a{D[i]}", f"  and a{tmp}, a{tmp}, a{mask}", f"  xor a{X[i]}, a{T[i]}, a{tmp}"]
        L += [f"  addi a{cnt}, a{cnt}, -1", f"  bne a{cnt}, a0, loop"] + [f"  st64 a{X[i]}, [a5 + {8 * i}]" for i in range(4)] + ["  halt"]
        asm = ".text\n_start:\n" + "\n".join(L) + "\n.data\n.align 32\nV: .zero 96\n"

    def setup(m, img):
        put(m, img, "V", x0.to_bytes(32, "little") + y.to_bytes(32, "little") + p.to_bytes(32, "little"))

    def check(m, img):
        x = x0
        for _ in range(iters):
            x = (x + y) % p
        assert int.from_bytes(get(m, img, "V", 32), "little") == x, "modadd"
    return asm, setup, check


def put(m, img, label, data):
    a = img.symbols[label]
    m.mem.ram[a:a + len(data)] = data


def get(m, img, label, n):
    a = img.symbols[label]
    return bytes(m.mem.ram[a:a + n])


def run(build, variant, limit=20_000_000):
    asm, setup, check = build(variant)
    img = assemble(asm)
    m = (Machine64() if variant == "b64" else Machine()).load(img)
    setup(m, img)
    m.run(limit)
    assert m.stop_reason == "halt", (variant, m.stop_reason, m.fault)
    check(m, img)
    ops = m.opcount
    return {"instructions": m.count, "static": len(img.text) // 8, "read_bytes": m.mem.rbytes, "write_bytes": m.mem.wbytes, "regs_written": len(m.written),
            "mul": ops["mul"], "mulhu": ops["mulhu"], "wmul": ops["wmul"], "opcount": dict(ops)}


SUITE = []
for bits in (512, 1024, 2048):
    SUITE.append((f"bigadd-{bits}", lambda v, b=bits: bigadd(b, v), ("b64", "a256")))
for bits in (512, 1024, 2048):
    SUITE.append((f"bigmul-{bits}", lambda v, b=bits: bigmul(b, v), ("b64", "w128", "a256")))
SUITE.append(("vecadd-u64-1024", lambda v: vecadd(1024, v), ("b64", "a256")))
SUITE.append(("modadd-256-x1000", lambda v: modadd(1000, v), ("b64", "a256")))
