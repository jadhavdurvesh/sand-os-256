import random, unittest
from latticefire import wide as w

EDGE = [0, 1, 2, w.MASK, w.MASK - 1, w.SIGN, w.SIGN - 1, w.SIGN + 1, (1 << 64) - 1, 1 << 64, (1 << 128) - 1, 1 << 128, (1 << 192) - 1, 1 << 192]


def vectors(n=400, seed=1):
    r = random.Random(seed)
    return EDGE + [r.getrandbits(256) for _ in range(n)] + [r.getrandbits(r.randrange(1, 256)) for _ in range(n)]


class LimbVsInteger(unittest.TestCase):
    def test_add_sub_carry_across_every_limb(self):
        for a in EDGE:
            for b in EDGE:
                A, B = w.to_limbs(a), w.to_limbs(b)
                r, c = w.Ladd(A, B)
                self.assertEqual((w.from_limbs(r), c), ((a + b) & w.MASK, (a + b) >> 256))
                r, br = w.Lsub(A, B)
                self.assertEqual((w.from_limbs(r), br), ((a - b) & w.MASK, int(a < b)))

    def test_mul_shift_div_random(self):
        v = vectors()
        r = random.Random(2)
        for i in range(0, len(v) - 1):
            a, b = v[i], v[i + 1]
            A, B = w.to_limbs(a), w.to_limbs(b)
            self.assertEqual(w.from_limbs(w.Lmul_full(A, B)), a * b)
            n = r.randrange(0, 300)
            self.assertEqual(w.from_limbs(w.Lshl(A, n)), (a << n) & w.MASK if n < 256 else 0)
            self.assertEqual(w.from_limbs(w.Lshr(A, n)), a >> n if n < 256 else 0)
            self.assertEqual(w.from_limbs(w.Lshr(A, n, fill=a >> 255)), (w.s(a) >> min(n, 255)) & w.MASK)
            if b:
                q, rem = w.Ldivmod(A, B)
                self.assertEqual((w.from_limbs(q), w.from_limbs(rem)), divmod(a, b))
            self.assertEqual(w.Lcmp(A, B), (a > b) - (a < b))

    def test_serialization_round_trip(self):
        for a in vectors(50):
            self.assertEqual(w.from_bytes(w.to_bytes(a)), a)
            self.assertEqual(len(w.to_bytes(a)), 32)
            self.assertEqual(w.from_limbs(w.to_limbs(a)), a)
        self.assertEqual(w.to_bytes(1)[0], 1)      # little-endian: least significant octet first

    def test_signed_view_and_extension(self):
        self.assertEqual(w.s(w.SIGN), -(1 << 255))
        self.assertEqual(w.s(w.MASK), -1)
        self.assertEqual(w.sext(0x80, 8), w.MASK - 0x7F)
        self.assertEqual(w.sext(0x7F, 8), 0x7F)


if __name__ == "__main__":
    unittest.main()
