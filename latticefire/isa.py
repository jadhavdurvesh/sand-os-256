"""Caelvyr instruction set, profile 0 (provisional). One Keth = one 64-bit word; a Kethline is a sequence of them (little-endian).

  63      56 55  51 50  46 45  41 40    35 34 32 31            0
  +---------+------+------+------+--------+-----+---------------+
  | opcode  |  rd  |  ra  |  rb  |  aux   | 000 |     imm32     |
  +---------+------+------+------+--------+-----+---------------+

Fields a format does not use must be zero, and the decoder rejects any word where they are not (docs/06 asks for negative tests).
"""
from dataclasses import dataclass

NREGS = 32
WORD = 8
LANES = {0: 128, 1: 64, 2: 32}          # aux code -> lane width in bits
LANE_CODE = {v: k for k, v in LANES.items()}

# format -> fields used (besides opcode). imm: does the format use imm32?
FORMATS = {
    "none": (set(), False), "rrr": ({"rd", "ra", "rb"}, False), "rr": ({"rd", "ra"}, False), "rri": ({"rd", "ra"}, True),
    "ri": ({"rd"}, True), "rik": ({"rd", "aux"}, True), "load": ({"rd", "ra"}, True), "store": ({"ra", "rb"}, True),
    "branch": ({"ra", "rb"}, True), "jal": ({"rd"}, True), "lrrr": ({"rd", "ra", "rb", "aux"}, False), "lrri": ({"rd", "ra", "aux"}, True),
}

OPS = [  # (mnemonic, opcode, format)
    ("nop", 0x00, "none"), ("halt", 0x01, "none"), ("ecall", 0x02, "none"),
    ("li", 0x10, "ri"), ("ins32", 0x11, "rik"),
    ("add", 0x20, "rrr"), ("sub", 0x21, "rrr"), ("mul", 0x22, "rrr"), ("mulhu", 0x23, "rrr"), ("divu", 0x24, "rrr"), ("remu", 0x25, "rrr"),
    ("divs", 0x26, "rrr"), ("rems", 0x27, "rrr"), ("and", 0x28, "rrr"), ("or", 0x29, "rrr"), ("xor", 0x2A, "rrr"), ("shl", 0x2B, "rrr"),
    ("shr", 0x2C, "rrr"), ("sar", 0x2D, "rrr"), ("rol", 0x2E, "rrr"), ("ror", 0x2F, "rrr"), ("slt", 0x30, "rrr"), ("sltu", 0x31, "rrr"),
    ("not", 0x38, "rr"), ("neg", 0x39, "rr"),
    ("addi", 0x40, "rri"), ("andi", 0x41, "rri"), ("ori", 0x42, "rri"), ("xori", 0x43, "rri"), ("shli", 0x44, "rri"), ("shri", 0x45, "rri"),
    ("sari", 0x46, "rri"), ("slti", 0x47, "rri"), ("sltiu", 0x48, "rri"),
    ("padd", 0x50, "lrrr"), ("psub", 0x51, "lrrr"), ("pmul", 0x52, "lrrr"), ("pminu", 0x53, "lrrr"), ("pmaxu", 0x54, "lrrr"),
    ("pceq", 0x55, "lrrr"), ("pcltu", 0x56, "lrrr"), ("pshli", 0x57, "lrri"), ("pshri", 0x58, "lrri"),
    ("fhi", 0x60, "rr"), ("flo", 0x61, "rr"), ("fpair", 0x62, "rrr"), ("fswap", 0x63, "rr"), ("wmul", 0x64, "rrr"),
    ("ld8", 0x70, "load"), ("ld16", 0x71, "load"), ("ld32", 0x72, "load"), ("ld64", 0x73, "load"), ("ld128", 0x74, "load"), ("ld256", 0x75, "load"),
    ("lds8", 0x76, "load"), ("lds16", 0x77, "load"), ("lds32", 0x78, "load"), ("lds64", 0x79, "load"), ("lds128", 0x7A, "load"),
    ("st8", 0x80, "store"), ("st16", 0x81, "store"), ("st32", 0x82, "store"), ("st64", 0x83, "store"), ("st128", 0x84, "store"), ("st256", 0x85, "store"),
    ("beq", 0x90, "branch"), ("bne", 0x91, "branch"), ("blt", 0x92, "branch"), ("bge", 0x93, "branch"), ("bltu", 0x94, "branch"), ("bgeu", 0x95, "branch"),
    ("jal", 0x98, "jal"), ("jalr", 0x99, "rri"),
]
BY_NAME = {n: (o, f) for n, o, f in OPS}
BY_CODE = {o: (n, f) for n, o, f in OPS}
assert len(BY_NAME) == len(BY_CODE) == len(OPS)
MEM_BYTES = {"ld8": 1, "ld16": 2, "ld32": 4, "ld64": 8, "ld128": 16, "ld256": 32, "lds8": 1, "lds16": 2, "lds32": 4, "lds64": 8, "lds128": 16,
             "st8": 1, "st16": 2, "st32": 4, "st64": 8, "st128": 16, "st256": 32}


class IllegalKeth(Exception):
    pass


@dataclass(frozen=True)
class Keth:
    name: str
    rd: int = 0
    ra: int = 0
    rb: int = 0
    aux: int = 0
    imm: int = 0          # signed 32-bit (ins32 stores the raw unsigned chunk in `imm`)

    @property
    def fmt(self):
        return BY_NAME[self.name][1]


def encode(k: Keth) -> int:
    op, fmt = BY_NAME[k.name]
    used, has_imm = FORMATS[fmt]
    for f in ("rd", "ra", "rb", "aux"):
        v = getattr(k, f)
        if f not in used and v:
            raise ValueError(f"{k.name}: field {f} not used by format {fmt}")
    if not has_imm and k.imm:
        raise ValueError(f"{k.name}: takes no immediate")
    for f in ("rd", "ra", "rb"):
        if not 0 <= getattr(k, f) < NREGS:
            raise ValueError(f"{k.name}: register {f} out of range")
    if fmt in ("lrrr", "lrri") and k.aux not in LANES:
        raise ValueError(f"{k.name}: bad lane code {k.aux}")
    if k.name == "ins32":
        if not 0 <= k.aux < 8 or not 0 <= k.imm < 1 << 32:
            raise ValueError("ins32: chunk 0..7 and 32-bit value required")
        imm = k.imm
    else:
        if not -(1 << 31) <= k.imm < 1 << 31:
            raise ValueError(f"{k.name}: immediate {k.imm} does not fit 32 bits")
        imm = k.imm & 0xFFFFFFFF
    return op << 56 | k.rd << 51 | k.ra << 46 | k.rb << 41 | k.aux << 35 | imm


def decode(word: int) -> Keth:
    op = word >> 56 & 0xFF
    if op not in BY_CODE:
        raise IllegalKeth(f"unknown opcode {op:#04x}")
    name, fmt = BY_CODE[op]
    used, has_imm = FORMATS[fmt]
    rd, ra, rb, aux, resv, imm = word >> 51 & 31, word >> 46 & 31, word >> 41 & 31, word >> 35 & 63, word >> 32 & 7, word & 0xFFFFFFFF
    if resv:
        raise IllegalKeth("reserved bits set")
    for f, v in (("rd", rd), ("ra", ra), ("rb", rb), ("aux", aux)):
        if f not in used and v:
            raise IllegalKeth(f"{name}: unused field {f} non-zero")
    if not has_imm and imm:
        raise IllegalKeth(f"{name}: unused immediate non-zero")
    if fmt in ("lrrr", "lrri") and aux not in LANES:
        raise IllegalKeth(f"{name}: bad lane code")
    if name == "ins32":
        if aux > 7:
            raise IllegalKeth("ins32: chunk index out of range")
    elif imm >> 31:
        imm -= 1 << 32
    return Keth(name, rd, ra, rb, aux, imm)
