import os, random, unittest
from latticefire import Machine
from latticefire.isa import OPS, BY_NAME, FORMATS, Keth, encode
from latticefire.machine import Image, TEXT_BASE

N = int(os.environ.get("CAELVYR_FUZZ_N", "300"))
CAUSES = {"ILLEGAL", "MISALIGNED_FETCH", "MISALIGNED", "ADDR_RANGE", "ACCESS", "PERM", "DIV_ZERO", "BAD_ECALL"}


def random_keth(r):
    name, _, fmt = r.choice(OPS)
    used, has_imm = FORMATS[fmt]
    g = lambda f: r.randrange(32) if f in used else 0
    aux = r.choice([0, 1, 2]) if fmt in ("lrrr", "lrri") else (r.randrange(8) if "aux" in used else 0)
    imm = 0
    if has_imm:
        imm = r.randrange(1 << 32) if name == "ins32" else r.choice([r.randrange(-64, 64), r.randrange(-8, 8) * 8, r.randrange(-(1 << 31), 1 << 31)])
    return Keth(name, g("rd"), g("ra"), g("rb"), aux, imm)


def build(seed):
    r = random.Random(seed)
    text = b"".join(encode(random_keth(r)).to_bytes(8, "little") for _ in range(40)) + encode(Keth("halt")).to_bytes(8, "little")
    return Image(text=text), r


def run_once(seed):
    img, r = build(seed)
    m = Machine(trace=True).load(img)
    for i in range(1, 32):
        m.reg[i] = r.getrandbits(256) if r.random() < .7 else r.choice([0, 1, 2**255, 2**256 - 1, 0x2000, 0x1000])
    m.run(500)
    return m


class Fuzz(unittest.TestCase):
    def test_random_programs_never_crash_the_host_and_are_deterministic(self):
        faults = halts = 0
        for seed in range(N):
            a, b = run_once(seed), run_once(seed)
            self.assertEqual(a.trace, b.trace, seed)
            self.assertEqual((a.reg.r, a.pc, a.stop_reason), (b.reg.r, b.pc, b.stop_reason), seed)
            self.assertEqual(a.reg[0], 0)
            self.assertTrue(all(0 <= v < 1 << 256 for v in a.reg.r))
            self.assertIn(a.stop_reason, ("halt", "exit", "fault", "limit"))
            if a.fault:
                self.assertIn(a.fault.cause, CAUSES)
                faults += 1
            else:
                halts += 1
        self.assertGreater(faults, 0); self.assertGreater(halts + faults, 0)


if __name__ == "__main__":
    unittest.main()
