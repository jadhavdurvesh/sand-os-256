# 18 — Testing and verification

**Status:** Planned

## Verification levels

1. Arithmetic helper unit tests.
2. Register-state and reset tests.
3. Decoder positive and negative tests.
4. Per-instruction semantic tests.
5. Memory translation and permission tests.
6. Trap and privilege tests.
7. Assembler/disassembler round trips.
8. ABI conformance programs.
9. Kernel boot integration tests.
10. Deterministic replay and differential testing.

## Wide arithmetic edge cases

Tests must exercise carry and borrow across all 4 64-bit limbs, signed boundaries, maximum unsigned values, division corner cases, shifts around the scalar width, and serialization round trips.

## Status labels

- Proposed: design candidate.
- Accepted: decision approved for current revision.
- Implemented: code exists.
- Verified: tests demonstrate specified behaviour.
- Deferred: intentionally postponed.

A feature must not be called verified merely because it compiles.

## Status of the levels above (profile 0)

| Level | State |
|---|---|
| 1 Arithmetic helpers | Verified: integer helpers cross-checked against an independent four-limb implementation (`tests/test_wide.py`, `tests/test_alu.py`) |
| 2 Register state and reset | Verified for `a0`, `sp` and reset (`tests/test_memory.py`) |
| 3 Decoder | Verified: round trip for every operation, unknown opcode, reserved and unused fields, lanes and chunks (`tests/test_isa.py`) |
| 4 Per-instruction semantics | Verified for arithmetic, lane, field and memory operations; control transfer is covered by program-level tests |
| 5 Memory translation | Not applicable: no translation in profile 0; permissions and ranges are Verified |
| 6 Trap and privilege | Faults Verified and precise; privilege and interrupts Deferred |
| 7 Assembler round trip | Verified for every operation (`tests/test_asm.py`) |
| 8 ABI conformance | Not started |
| 9 Kernel boot | Not started |
| 10 Replay and differential | Replay Verified (identical traces); a random-program fuzzer checks that no program crashes the host and that every stop is a defined halt or fault (`tests/test_fuzz.py`). There is no second independent machine yet, so this is not full differential testing |
