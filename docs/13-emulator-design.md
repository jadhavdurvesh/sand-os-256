# 13 — Emulator design

**Status:** Implemented for profile 0 (`latticefire/`); see [23](23-profile-0-specification.md)  
**Emulator codename:** Latticefire

## Purpose

Latticefire is the executable reference for Caelvyr. Correctness, observability, and reproducibility matter more than speed.

## Components

- Image parser and validator.
- Instruction fetch and decoder.
- Architectural register state.
- 256-bit arithmetic helpers.
- Memory and permission model.
- Instruction executor.
- Exception and interrupt engine.
- Deterministic trace output.
- Conformance-test runner.

## Wide-value implementation

Do not depend on host integer overflow. A portable multi-limb representation can store a 256-bit value as 4 64-bit limbs, with explicit carry, borrow, comparison, shift, multiplication, and division helpers. The limb order and serialization order must be defined.

## Tests

- Zero, maximum, and sign-boundary values.
- Carry and borrow propagation across every limb.
- Overflow and truncation.
- Shift counts at zero, width−1, width, and larger.
- Signed and unsigned division.
- Invalid instruction encodings.
- Memory faults and permission checks.
- Deterministic replay.

## Trace

Each trace event should record instruction location, bytes, decoded operation, source values, destination values, memory effects, state changes, and exceptions.

## Implementation note

The reference is written in Python. Wide arithmetic is implemented twice: with explicit masking of host integers (used by the machine) and with four 64-bit limbs and explicit carry and borrow (used only to cross-check it). The image parser, privilege model, interrupt engine and conformance-test runner are not implemented; the trace records the program counter, operation, destination and store of each retired instruction.
