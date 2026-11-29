# 19 — Research roadmap

**Status:** Initial roadmap; no dates promised. Progress: Stage B partly done (profile 0, [23](23-profile-0-specification.md)); Stage C done for profile 0; Stage D has an assembler and disassembler but no executable format or linker; Stages E and F not started.

## Stage A — Charter
Complete scope, terminology, and decision register.
**Exit:** clear non-goals and open questions.

## Stage B — Machine specification
Select register inventory and subfield semantics; specify instruction encoding, arithmetic, execution, address model, reset, privilege, and traps.
**Exit:** versioned base ISA with precise instruction semantics.

## Stage C — Reference emulator
Implement Latticefire with explicit 256-bit arithmetic, deterministic state transitions, memory, exceptions, and traces.
**Exit:** accepted instructions pass boundary and negative tests.

## Stage D — Toolchain
Implement assembler, disassembler, executable format, and linker.
**Exit:** a small assembled program runs in the emulator.

## Stage E — Kernel
Implement Orrenfold for a documented virtual platform.
**Exit:** kernel boots, reports status, and handles a controlled exception.

## Stage F — Evaluation
Measure state-save size, arithmetic cost, code density, and memory behaviour before considering extensions or hardware.

### Next measurements (Stage F, not yet done)

Instruction counts of 256-bit kernels (multi-limb integer arithmetic, 128-bit and 64-bit lane workloads) against the same kernels expressed with 64-bit limbs on the same emulator; state-save size per context; code size per task. These are instruction counts on an emulator, not time, and a comparison is meaningful only against a stated baseline.
