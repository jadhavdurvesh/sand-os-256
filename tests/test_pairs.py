import random, unittest
from latticefire import wide as w
from latticefire.machine import lane_op, lane_shift, lanes_of, join
from tests.helpers import run

M128 = (1 << 128) - 1


def by_bytes(a, b, width, f):
    """Independent lane model built from the little-endian byte layout, not from shifts."""
    nb, ab, bb = width // 8, w.to_bytes(a), w.to_bytes(b)
    out = b""
    for i in range(0, 32, nb):
        x, y = int.from_bytes(ab[i:i + nb], "little"), int.from_bytes(bb[i:i + nb], "little")
        out += (f(x, y) & ((1 << width) - 1)).to_bytes(nb, "little")
    return w.from_bytes(out)


class Lanes(unittest.TestCase):
    def test_lane_ops_match_byte_model(self):
        r = random.Random(3)
        for width in (128, 64, 32):
            mk = (1 << width) - 1
            for _ in range(200):
                a, b = r.getrandbits(256), r.getrandbits(256)
                self.assertEqual(lane_op("padd", a, b, width), by_bytes(a, b, width, lambda x, y: x + y))
                self.assertEqual(lane_op("psub", a, b, width), by_bytes(a, b, width, lambda x, y: x - y))
                self.assertEqual(lane_op("pmul", a, b, width), by_bytes(a, b, width, lambda x, y: x * y))
                self.assertEqual(lane_op("pminu", a, b, width), by_bytes(a, b, width, min))
                self.assertEqual(lane_op("pmaxu", a, b, width), by_bytes(a, b, width, max))
                self.assertEqual(lane_op("pceq", a, a, width), by_bytes(a, a, width, lambda x, y: mk))
                self.assertEqual(lane_op("pcltu", a, b, width), by_bytes(a, b, width, lambda x, y: mk if x < y else 0))

    def test_no_carry_crosses_a_field_boundary(self):
        lo_max = M128
        a, b = lo_max, 1                      # the low field overflows
        self.assertEqual(lane_op("padd", a, b, 128), 0)              # field add: carry is dropped inside the field
        self.assertEqual(w.u(a + b), 1 << 128)                       # scalar add: carry lands in the high field
        for width in (64, 32):
            self.assertEqual(lane_op("padd", (1 << width) - 1, 1, width), 0)

    def test_field_add_equals_scalar_add_only_without_carry(self):
        r = random.Random(4)
        for _ in range(300):
            a, b = r.getrandbits(256), r.getrandbits(256)
            carry = ((a & M128) + (b & M128)) >> 128
            same = lane_op("padd", a, b, 128) == w.u(a + b)
            self.assertEqual(same, carry == 0)

    def test_compare_masks_and_shifts(self):
        a = join([5, 9], 128); b = join([5, 3], 128)
        self.assertEqual(lanes_of(lane_op("pceq", a, b, 128), 128), [M128, 0])
        self.assertEqual(lanes_of(lane_op("pcltu", b, a, 128), 128), [0, M128])
        x = join([0x80, 0x01, 0xFF, 0x00], 64)
        self.assertEqual(lanes_of(lane_shift("pshli", x, 4, 64), 64), [0x800, 0x10, 0xFF0, 0])
        self.assertEqual(lanes_of(lane_shift("pshri", x, 4, 64), 64), [0x8, 0x0, 0xF, 0])
        self.assertEqual(lane_shift("pshli", x, 64, 64), 0)                    # count >= lane width empties every lane
        self.assertEqual(lane_shift("pshli", x, 63, 64), join([(v << 63) & (2**64 - 1) for v in lanes_of(x, 64)], 64))


class FieldMoves(unittest.TestCase):
    def test_field_instructions(self):
        hi, lo = 0x1111 << 100 | 7, 0x2222 << 90 | 9
        src = f""".text
_start:
  li a5, {hi << 128 | lo:#x}
  li a6, {lo:#x}
  fhi a7, a5
  flo a8, a5
  fpair a9, a5, a6
  fswap a10, a5
  wmul a11, a5, a6
  halt"""
        m = run(src)
        self.assertEqual(m.stop_reason, "halt")
        R = m.reg
        self.assertEqual((R[7], R[8]), (hi, lo))
        self.assertEqual(R[9], lo << 128 | lo)
        self.assertEqual(R[10], lo << 128 | hi)
        self.assertEqual(R[11], lo * lo)

    def test_widening_multiply_never_overflows(self):
        m = run(f".text\n_start:\n li a5, {M128:#x}\n wmul a6, a5, a5\n mul a7, a5, a5\n halt")
        self.assertEqual(m.reg[6], M128 * M128)
        self.assertEqual(m.reg[6], m.reg[7])     # a 128x128 product fits 256 bits, so the scalar multiply agrees


if __name__ == "__main__":
    unittest.main()
