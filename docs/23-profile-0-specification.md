# 23 — Caelvyr profile 0: implemented specification

**Status:** Implemented in Latticefire and Veyrforge; verified only where a test named below demonstrates it.
**Nature:** a provisional, emulation-only profile. It makes the open decisions of [20](20-decision-register.md) concrete enough to run and measure. It is not hardware, makes no performance claim, and any choice below may be revised by the decision register.

## 1. Architectural state

| Item | Profile 0 rule |
|---|---|
| Aru | 256-bit register: a **high field** (bits 255:128) and a **low field** (bits 127:0) |
| Aruvane | 32 Aru, `a0`…`a31`; `a0` reads zero and ignores writes (alias `zero`); `a1` = `ra`, `a2` = `sp` |
| Instruction location | 64-bit `pc`, 8-byte aligned; reset value 0x1000 |
| Condition state | none: comparisons write 0/1 into an Aru; carries are detected with `sltu` |
| Privilege | single level; privilege and interrupts are **Deferred** (C256-008) |
| Byte order | little-endian: the least significant octet is at the lowest address (test: `test_little_endian_and_all_widths`) |

Reset: all Aru zero except `sp`, which is the top of installed RAM.

## 2. Instruction encoding (Kethline)

Every Keth is one 64-bit little-endian word: `opcode[63:56] rd[55:51] ra[50:46] rb[45:41] aux[40:35] reserved[34:32]=0 imm32[31:0]`. Fields a format does not use must be zero; the decoder rejects any other word with an `ILLEGAL` fault (tests: `tests/test_isa.py`). The generated table of opcodes is [`specifications/caelvyr-v0-ops.json`](../specifications/caelvyr-v0-ops.json) and CI fails when it is out of date.

## 3. Operand interpretation and arithmetic contract

Register contents are bit-vectors; each operation names its interpretation. Immediates are sign-extended from 32 bits (`ins32` takes an unsigned 32-bit chunk).

| Operation | Result |
|---|---|
| `add sub mul` | low 256 bits (wraparound) |
| `mulhu` | high 256 bits of the unsigned 512-bit product |
| `divu remu divs rems` | `DIV_ZERO` fault on a zero divisor; signed division truncates toward zero, the remainder takes the dividend's sign; `MIN ÷ −1` returns `MIN` with remainder 0 and does not fault |
| `and or xor not neg` | bitwise / two's-complement |
| `shl shr sar` | the count is the whole unsigned register value; a count ≥ 256 gives 0 (`sar`: all copies of the sign bit) |
| `rol ror` | the count is taken modulo 256 |
| `slt sltu` | 1 if signed / unsigned less-than, else 0 |
| `li rd, imm` | sign-extended 32-bit constant; the assembler expands any 256-bit constant to `li` + one `ins32` per non-zero 32-bit chunk |

Tests: `tests/test_alu.py` checks the integer implementation against an independent four-limb implementation (explicit carry and borrow, no host width) on boundary and random vectors; `tests/test_wide.py` tests the limb helpers themselves.

## 4. The paired-field model (C256-003, proposed)

Subfields are **operands, not register views**: an instruction names a lane width in its `aux` field, the whole Aru is read and written, and nothing aliases. Lane 0 is the least significant.

| Operation | Meaning |
|---|---|
| `padd.W psub.W pmul.W` | independent lane-wise add, subtract, multiply (low half) at W = 128, 64 or 32 bits; **no carry crosses a lane boundary** |
| `pminu.W pmaxu.W` | lane-wise unsigned minimum / maximum |
| `pceq.W pcltu.W` | lane mask: all ones where equal / unsigned less-than, else zero |
| `pshli.W pshri.W` | shift every lane by an immediate count; a count ≥ W empties the lane |
| `fhi` `flo` | the high / low 128-bit field, zero-extended |
| `fpair rd, ra, rb` | high field = low field of `ra`; low field = low field of `rb` |
| `fswap` | exchange the two fields |
| `wmul` | widening multiply: low field × low field as unsigned numbers, a full 256-bit product that cannot overflow |

Tests: `tests/test_pairs.py` compares every lane operation with a model built from the little-endian byte layout, shows that a field add equals a scalar add exactly when no carry would cross the field boundary, and tests the field moves and `wmul`.

## 5. Memory and faults

Loads and stores take sizes of 1, 2, 4, 8, 16 and 32 bytes (`ldN`, zero-extending; `ldsN`, sign-extending; `stN`). The effective address is `ra + imm` in 256-bit arithmetic.

- **Address width:** 48 virtual bits. An effective address with any higher bit set, including a negative offset that wraps, raises `ADDR_RANGE`. The pointer is the low 48 bits of an Aru. (C256-005, proposed.)
- **Physical memory:** an installed RAM of configurable size (1 MiB by default); an address beyond it raises `ACCESS`.
- **Alignment:** naturally aligned accesses only; otherwise `MISALIGNED`. The `pc` and every jump or branch target must be 8-byte aligned (`MISALIGNED_FETCH`).
- **Permissions:** regions carry `r`, `w`, `x`; fetch needs `x`, loads `r`, stores `w`; anything else raises `PERM`. The loader maps text as `rx`, data as `rw` and a 64 KiB stack as `rw`. There is no address translation in profile 0.
- **Precise faults:** a fault changes no register, no memory and not the `pc` (test: `test_faults_are_precise`). Fault causes: `ILLEGAL`, `MISALIGNED_FETCH`, `MISALIGNED`, `ADDR_RANGE`, `ACCESS`, `PERM`, `DIV_ZERO`, `BAD_ECALL`.

## 6. Control transfer and the provisional environment call

`beq bne blt bge bltu bgeu` compare two Aru and branch by a signed byte offset; `jal rd, off` and `jalr rd, ra, imm` write `pc + 8` to `rd`. `ecall` takes the call number in `a3` and one argument in `a4`: 0 exit, 1 write one octet, 2 write `a4` as a decimal number. This is a host-call stub, not an operating-system interface; Orrenfold is not implemented.

## 7. Toolchain

`veyrforge.assemble` turns Kethline source into an image (text at 0x1000, data on the next page); `veyrforge.disassemble` is its inverse. Round-trip tests cover every operation. Syntax is documented in `veyrforge/asm.py`.

## 8. Not implemented

Address translation, privilege levels, interrupts, atomics, floating point, a compiler, a kernel, an object format, a stable ABI, and any hardware or timing model. Their decisions stay Open.
