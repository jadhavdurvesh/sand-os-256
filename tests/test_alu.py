import random, unittest
from latticefire import wide as w
from latticefire.machine import alu, Fault
from tests.test_wide import vectors


def limb_alu(name, a, b):
    """Independent reference built only from the limb helpers."""
    A, B = w.to_limbs(a), w.to_limbs(b)
    if name == "add": return w.from_limbs(w.Ladd(A, B)[0])
    if name == "sub": return w.from_limbs(w.Lsub(A, B)[0])
    if name == "mul": return w.from_limbs(w.Lmul_full(A, B)[:4])
    if name == "mulhu": return w.from_limbs(w.Lmul_full(A, B)[4:])
    if name == "divu": return w.from_limbs(w.Ldivmod(A, B)[0])
    if name == "remu": return w.from_limbs(w.Ldivmod(A, B)[1])
    if name == "shl": return w.from_limbs(w.Lshl(A, min(b, 256)))
    if name == "shr": return w.from_limbs(w.Lshr(A, min(b, 256)))
    if name == "sar": return w.from_limbs(w.Lshr(A, min(b, 256), fill=a >> 255))
    if name == "sltu": return int(w.Lcmp(A, B) < 0)
    if name == "slt":
        sa, sb = a >> 255, b >> 255
        return int(sa > sb or (sa == sb and w.Lcmp(A, B) < 0))
    raise KeyError(name)


class Differential(unittest.TestCase):
    def test_integer_alu_matches_limb_alu(self):
        v = vectors(250)
        rnd = random.Random(5)
        ops = ["add", "sub", "mul", "mulhu", "shl", "shr", "sar", "slt", "sltu", "divu", "remu"]
        n = 0
        for i in range(len(v)):
            for b in (v[i - 1], rnd.choice(v), rnd.choice(v)):
                a = v[i]
                for op in ops:
                    if op in ("divu", "remu") and b == 0:
                        continue
                    self.assertEqual(alu(op, a, b), limb_alu(op, a, b), (op, hex(a), hex(b)))
                    n += 1
        self.assertGreater(n, 10000)


class Contract(unittest.TestCase):
    def test_wraparound(self):
        self.assertEqual(alu("add", w.MASK, 1), 0)
        self.assertEqual(alu("sub", 0, 1), w.MASK)
        self.assertEqual(alu("mul", 1 << 255, 2), 0)
        self.assertEqual(alu("mulhu", w.MASK, w.MASK), w.MASK - 1)

    def test_division_by_zero_traps(self):
        for op in ("divu", "remu", "divs", "rems"):
            with self.assertRaises(Fault) as c:
                alu(op, 5, 0)
            self.assertEqual(c.exception.cause, "DIV_ZERO")

    def test_signed_division_truncates_toward_zero(self):
        neg = lambda x: (-x) & w.MASK
        self.assertEqual(alu("divs", neg(7), 2), neg(3))
        self.assertEqual(alu("rems", neg(7), 2), neg(1))
        self.assertEqual(alu("divs", 7, neg(2)), neg(3))
        self.assertEqual(alu("rems", 7, neg(2)), 1)
        self.assertEqual(alu("divs", neg(7), neg(2)), 3)
        self.assertEqual(alu("rems", neg(7), neg(2)), neg(1))

    def test_signed_division_overflow_case(self):
        self.assertEqual(alu("divs", w.SIGN, w.MASK), w.SIGN)
        self.assertEqual(alu("rems", w.SIGN, w.MASK), 0)

    def test_shift_counts_around_the_width(self):
        x = w.MASK
        for c in (0, 1, 255):
            self.assertEqual(alu("shl", x, c), (x << c) & w.MASK)
        for c in (256, 257, 1 << 200, w.MASK):
            self.assertEqual(alu("shl", x, c), 0)
            self.assertEqual(alu("shr", x, c), 0)
            self.assertEqual(alu("sar", x, c), w.MASK)               # sign fill
            self.assertEqual(alu("sar", 1, c), 0)
        self.assertEqual(alu("sar", w.SIGN, 255), w.MASK)

    def test_rotate_is_modulo_width(self):
        x = 0x123456789ABCDEF << 100
        self.assertEqual(alu("rol", x, 0), x)
        self.assertEqual(alu("rol", x, 256), x)
        self.assertEqual(alu("ror", alu("rol", x, 77), 77), x)
        self.assertEqual(alu("rol", 1, 255), 1 << 255)

    def test_comparisons_signed_vs_unsigned(self):
        self.assertEqual(alu("slt", w.MASK, 0), 1)
        self.assertEqual(alu("sltu", w.MASK, 0), 0)
        self.assertEqual(alu("slt", w.SIGN, w.SIGN - 1), 1)


if __name__ == "__main__":
    unittest.main()
