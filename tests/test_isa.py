import unittest
from latticefire.isa import OPS, BY_NAME, Keth, encode, decode, IllegalKeth, FORMATS, LANES


def sample(name):
    fmt = BY_NAME[name][1]
    used, has_imm = FORMATS[fmt]
    f = {"rd": 31 if "rd" in used else 0, "ra": 17 if "ra" in used else 0, "rb": 9 if "rb" in used else 0}
    aux = 1 if fmt in ("lrrr", "lrri") else (7 if "aux" in used else 0)
    imm = (0xFFFFFFFF if name == "ins32" else -5) if has_imm else 0
    return Keth(name, f["rd"], f["ra"], f["rb"], aux, imm)


class Encoding(unittest.TestCase):
    def test_every_operation_round_trips(self):
        for n, _, _ in OPS:
            k = sample(n)
            self.assertEqual(decode(encode(k)), k, n)

    def test_opcode_space_has_no_collisions(self):
        self.assertEqual(len({o for _, o, _ in OPS}), len(OPS))

    def test_unknown_opcode_rejected(self):
        for op in (0x03, 0x0F, 0x7F, 0xFF):
            with self.assertRaises(IllegalKeth):
                decode(op << 56)

    def test_reserved_bits_rejected(self):
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("nop")) | 1 << 32)

    def test_unused_fields_rejected(self):
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("nop")) | 1 << 51)                 # rd on nop
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("add", 1, 2, 3)) | 1)              # immediate on add
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("fhi", 1, 2)) | 3 << 41)           # rb on fhi

    def test_bad_lane_and_chunk_rejected(self):
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("padd", 1, 2, 3, 0)) | 5 << 35)
        with self.assertRaises(IllegalKeth):
            decode(encode(Keth("ins32", 1, 0, 0, 0, 1)) | 9 << 35)

    def test_encoder_rejects_bad_operands(self):
        for bad in (Keth("add", 32), Keth("addi", 1, 1, 0, 0, 1 << 31), Keth("add", 1, 2, 3, 0, 4), Keth("padd", 1, 2, 3, 5), Keth("ins32", 1, 0, 0, 8, 1)):
            with self.assertRaises(ValueError):
                encode(bad)

    def test_word_is_64_bits(self):
        for n, _, _ in OPS:
            self.assertLess(encode(sample(n)), 1 << 64)


if __name__ == "__main__":
    unittest.main()
