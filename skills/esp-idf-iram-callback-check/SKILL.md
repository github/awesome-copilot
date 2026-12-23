---
name: esp-idf-iram-callback-check
description: 'Review ESP-IDF Xtensa interrupt callbacks for flash-cache-disabled execution using a linked ELF, GNU linker map and disassembly. Use when checking IRAM_ATTR, ESP_INTR_FLAG_IRAM, I2S callbacks, or cache errors during flash operations.'
---

# Check an ESP-IDF interrupt callback

Determine whether a callback can reach cache-backed code or data while the flash cache is disabled. Start with the actual interrupt registration, including any driver that calls the callback. For I2S, check `CONFIG_I2S_ISR_IRAM_SAFE` in the generated configuration. `CONFIG_I2S_CTRL_FUNC_IN_IRAM` is a separate setting. If cache-off execution is uncertain, report the placement finding conditionally.

## Establish the build and memory regions

1. Record the SoC, ESP-IDF revision, configuration, optimization flags and tool versions. Use the unstripped application ELF, map and generated linker scripts from the same link. Matching section ranges alone cannot establish provenance. An object file can show a relocation but cannot establish final placement.
2. Find the callback's exact raw ELF name with `xtensa-esp32s3-elf-readelf -Ws build/app.elf`. Use the matching target tools. Disambiguate C++ names, clones and duplicate locals before choosing the entry.
3. Match runtime virtual addresses (VMAs) to the active linker MEMORY regions. For example, the ESP32-S3 v6.1 [memory template](https://github.com/espressif/esp-idf/blob/v6.1/components/esp_system/ld/esp32s3/memory.ld.in) switches `default_code_seg` between `iram0_2_seg` and `iram0_0_seg` according to `CONFIG_APP_BUILD_USE_FLASH_SECTIONS`. The [section template](https://github.com/espressif/esp-idf/blob/v6.1/components/esp_system/ld/esp32s3/sections.ld.in) puts `.flash.text` in that alias. Check the actual mapping before assigning a region label.

## Inspect one function at a time

Run the [checker](scripts/check.py) from this skill directory with Python 3.9+ and trusted GNU Xtensa tools on PATH. Replace the paths and symbol. The example labels apply only if the link above confirms those regions for this build. Repeat region options as needed or omit uncertain labels.

```sh
python -B scripts/check.py build/app.elf build/app.map on_sent --internal iram0_0_seg --mapped iram0_2_seg
```

The helper supports little-endian ELF32 Xtensa executables and GNU ld maps. It defaults to `xtensa-esp32s3-elf-`. For another Xtensa toolchain, pass its trusted executable prefix with `--prefix`. For unsupported targets or formats, keep the result unresolved and inspect manually with matching tools.

| Exit | Finding | Follow-up |
| --- | --- | --- |
| 1 | MAPPED entry or resolved code target | Cite the entry or site PC, instruction, symbol, VMA, section and confirmed mapped region. Retain any unknown sites too. |
| 2 | UNKNOWN | Inspect exceptions, decode gaps, branches, tail jumps, register targets, ambiguous symbols or missing labels. Request the possible runtime targets if needed. |
| 0 | INTERNAL for the selected entry and resolved immediate calls | Repeat for each callee, tracking visited addresses. Review data separately before drawing a conclusion. |
| 3 | Input or tool error | Check arguments, build pair, symbol, machine, executable range, map format and tools. |

A known mapped call before a decode gap still takes precedence (exit 1). Keep the remaining bytes unresolved. For a zero-sized callee the checker reports entry placement only. Obtain a bounded function before inspecting its body. A selected root needs a positive size. Explicitly labeled MEMORY regions may omit `x` if the ELF section is allocated and executable.

Check `objdump -dw` and `objdump -s` with the same target prefix. For a direct `call8`, follow its numeric destination. For `l32r a8, ...` immediately followed by `callx8 a8` in a straight-line body, read the little-endian word at the literal address. Confirm it resolves to one function in the linked image. A further `l32i` through mutable storage changes the register value. Even an internal initial pointer leaves that call unresolved. The script does not reconstruct control flow, prove reachability or follow callees automatically.

Review constants, strings, jump tables, compiler helpers, callback context, virtual dispatch and pointed-to storage. Confirm access to internal RAM or documented cache-independent ROM for this exact target. If a path reaches flash, consider keeping only the minimum work in the ISR and deferring the rest, or relocating the necessary code and data within the RAM budget. Rebuild with the same flags and compare the same path.

Report the cache-off precondition, build identity, observed chain, unresolved paths, data checks and remaining verification separately. An internal code result alone cannot certify interrupt safety. See Espressif's [interrupt allocation guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/intr_alloc.html#iram-safe-interrupt-handlers) and [memory placement guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/memory-types.html).

## Reproduce the distinction

Run `python -B -m unittest discover -s tests -v` with the ESP32-S3 GNU tools on PATH. The [tests](tests/test_check.py) build [callbacks](tests/fixtures/cases.c) and [assembly edge cases](tests/fixtures/edge-cases.S) with a [freestanding layout](tests/fixtures/layout.ld) in a temporary directory. They exercise a mapped long call, a nearby direct call, an internal helper, a mutable pointer and invalid inputs. One control keeps the name `.flash.text` while moving it to internal memory. The addresses model placement only. No device, driver registration or bootable image is involved.
