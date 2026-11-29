# 14 — Toolchain and compiler

**Status:** Assembler and disassembler implemented (`veyrforge/`); everything else Planned  
**Toolchain codename:** Veyrforge

## Components

- Assembler.
- Disassembler.
- Object format.
- Linker and relocation model.
- Executable-image builder.
- Compiler backend.
- Runtime support.
- Emulator integration.

## Development order

1. Freeze the first instruction subset.
2. Build assembler and disassembler.
3. Define object and executable formats.
4. Implement a linker or image builder.
5. Add a compiler backend after register allocation and ABI decisions are stable.

## Compiler requirements

The compiler must model 256-bit values accurately. It must not assume pointer width equals scalar width. Register classes, calling conventions, alignment, and extension state must be represented explicitly.

## Verification

Round-trip assembler/disassembler tests, relocation tests, malformed-object rejection, ABI conformance, and emulator integration are required.

## Current state

Implemented: a two-pass assembler with labels, `.equ`, data directives and the pseudo-instructions `li`, `la`, `mv`, `j`, `call`, `ret`, and a disassembler whose output reassembles to the same bytes. Not implemented: object format, linker, relocations, compiler backend, runtime. See [23](23-profile-0-specification.md) §7.
