"""Inspect one Xtensa function. No target code is executed."""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple


class Section(NamedTuple):
    name: str
    address: int
    offset: int
    size: int
    flags: str


def run(tool, *args):
    result = subprocess.run([tool, *args], capture_output=True, encoding="utf-8",
                            errors="replace", env=dict(os.environ, LC_ALL="C"))
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"{tool} failed")
    return result.stdout


def read_image(header):
    if not all(re.search(pattern, header) for pattern in (
        r"Class:\s+ELF32", r"Type:\s+EXEC", r"Machine:.*Xtensa", r"Data:.*little endian"
    )):
        raise ValueError("expected a linked little-endian ELF32 Xtensa executable")
    sections = {}
    functions = []
    for line in header.splitlines():
        match = re.match(r"\s*\[\s*(\d+)\]\s+(\S+)\s+PROGBITS\s+([\da-f]+)\s+"
                         r"([\da-f]+)\s+([\da-f]+)\s+\S+\s+([A-Z]+)\s", line, re.I)
        if match:
            index, name, vma, offset, size, flags = match.groups()
            sections[index] = Section(name, int(vma, 16), int(offset, 16), int(size, 16), flags)
        fields = line.split()
        if len(fields) == 8 and fields[3] == "FUNC" and fields[6].isdigit():
            functions.append((fields[7], int(fields[1], 16), int(fields[2], 0), fields[6]))
    return sections, functions


def read_map(text):
    _, sep, body = text.partition("Memory Configuration")
    memory, marker, live = body.partition("Linker script and memory map")
    if not sep or not marker:
        raise ValueError("expected a GNU ld map with memory and live output sections")
    regions = {}
    for line in memory.splitlines():
        fields = line.split()
        if len(fields) not in (3, 4) or fields[0] == "*default*" or not fields[1].startswith("0x"):
            continue
        # MEMORY attributes guide default placement. Explicit assignments can override them.
        origin = int(fields[1], 16)
        regions[fields[0]] = (origin, origin + int(fields[2], 16))
    # Output section names start in column zero. Input sections are indented.
    outputs = re.findall(r"^(\.\S+)\s+(0x[\da-f]+)\s+(0x[\da-f]+)\b", live, re.M | re.I)
    return regions, [(name, int(v, 16), int(s, 16)) for name, v, s in outputs]


def placement(function, sections, regions, outputs, *, callee=False):
    name, address, size, index = function
    sec = sections.get(index)
    if (not sec or not {"A", "X"}.issubset(sec.flags) or size < 0 or
            (size == 0 and not callee) or
            not sec.address <= address < sec.address + sec.size or
            address + size > sec.address + sec.size):
        raise ValueError(f"invalid executable range for {name}")
    if [row for row in outputs if row[0] == sec.name] != [(sec.name, sec.address, sec.size)]:
        raise ValueError(f"ELF/map output range mismatch for {sec.name}")
    matches = [key for key, (lo, hi) in regions.items()
               if lo <= sec.address and sec.address + sec.size <= hi]
    if len(matches) != 1:
        raise ValueError(f"ambiguous or missing executable region for {sec.name}")
    return sec, matches[0]


def decode(text, start, end):
    instructions = []
    cursor = start
    for line in text.splitlines():
        match = re.match(r"^\s*([\da-f]+):\s+([\da-f]+)\s+(\S+)\s*(.*)$", line, re.I)
        if not match:
            continue
        pc, raw, opcode, operands = match.groups()
        if (int(pc, 16) != cursor or len(raw) not in (4, 6) or opcode.startswith(".") or
                cursor + len(raw) // 2 > end):
            return instructions, False
        instructions.append((cursor, opcode, operands))
        cursor += len(raw) // 2
    return instructions, cursor == end


def destination(insns, i, straight, sec, elf):
    _, opcode, args = insns[i]
    if re.fullmatch(r"call(0|4|8|12)", opcode):
        match = re.match(r"([\da-f]+)\b", args, re.I)
        return (int(match[1], 16), "direct") if match else (None, "unparsed destination")
    if not re.fullmatch(r"callx(0|4|8|12)", opcode):
        return None, "unsupported call"
    if not (straight and i and insns[i - 1][1] == "l32r" and "W" not in sec.flags):
        return None, "register target"
    load = re.match(r"(a\d+),\s*([\da-f]+)\b", insns[i - 1][2], re.I)
    if not load or load[1] != args.strip():
        return None, "unmatched register"
    literal = int(load[2], 16)
    if literal % 4 or not sec.address <= literal <= sec.address + sec.size - 4:
        return None, "literal outside read-only code section"
    with elf.open("rb") as image:
        image.seek(sec.offset + literal - sec.address)
        word = image.read(4)
    if len(word) != 4:
        raise ValueError("truncated literal")
    return int.from_bytes(word, "little"), f"literal@{literal:#x}={word.hex()}"


def inspect(args):
    elf = args.elf.resolve(strict=True)
    sections, functions = read_image(run(args.prefix + "readelf", "-hSWs", elf))
    regions, outputs = read_map(args.map.read_text(encoding="utf-8", errors="replace"))
    internal, flash = set(args.internal), set(args.mapped)
    if internal & flash or (internal | flash) - regions.keys():
        raise ValueError("region labels must be distinct MEMORY names in this map")
    roots = [f for f in functions if f[0] == args.symbol]
    if len(roots) != 1:
        raise ValueError(f"expected one defined function named {args.symbol}, found {len(roots)}")
    root = roots[0]
    sec, region = placement(root, sections, regions, outputs)
    start, end = root[1], root[1] + root[2]
    print(f"ENTRY {root[0]} [{start:#x},{end:#x}) {sec.name} {region}")
    hit, unknown = region in flash, region not in internal | flash
    if hit:
        print("MAPPED entry")
    if unknown:
        print("UNKNOWN entry region")
    text = run(args.prefix + "objdump", "-dw", "-j", sec.name,
               f"--start-address={start:#x}", f"--stop-address={end:#x}", elf)
    insns, complete = decode(text, start, end)
    # No control-flow reconstruction. Restrict literal resolution to simple bodies.
    transfers = ("b", "j", "loop", "syscall", "ill")
    flow = [op for _, op, _ in insns if op.startswith(transfers + ("ret", "rf"))]
    straight = (complete and len(flow) == 1 and flow[0] == insns[-1][1] and
                flow[0] in ("ret", "ret.n", "retw", "retw.n"))
    if not complete:
        unknown = True
        print("UNKNOWN incomplete decoding (stopped at first gap)")
    elif not straight:
        unknown = True
        print("UNKNOWN control transfer or missing return")
    by_address = {}
    for function in functions:
        by_address.setdefault(function[1], []).append(function)
    for i, (pc, opcode, operands) in enumerate(insns):
        if opcode.startswith(transfers):
            print(f"UNKNOWN {pc:#x} {opcode} {operands} (inspect control flow)")
        if not opcode.startswith("call"):
            continue
        addr, source = destination(insns, i, straight, sec, elf)
        site = f"{pc:#x} {opcode} {operands} [{source}]"
        choices = by_address.get(addr, [])
        if len(choices) != 1:
            print(f"UNKNOWN {site} (no unique function target)")
            unknown = True
            continue
        target = choices[0]
        target_sec, target_region = placement(target, sections, regions, outputs, callee=True)
        if target[2] == 0:
            print(f"{target[0]}: entry only (zero size)")
        kind = "MAPPED" if target_region in flash else "INTERNAL" if target_region in internal else "UNKNOWN"
        print(f"{kind} {site} -> {target[0]} {addr:#x} {target_sec.name} {target_region}")
        hit |= kind == "MAPPED"
        unknown |= kind == "UNKNOWN"
    print("Scope: one function, code transfers only. Review callees and data separately.")
    print("RESULT", "MAPPED" if hit else "UNKNOWN" if unknown else "INTERNAL")
    return 1 if hit else 2 if unknown else 0


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: error: {message}\n")


def main():
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("elf", type=Path)
    parser.add_argument("map", type=Path)
    parser.add_argument("symbol", help="Exact raw ELF function name")
    parser.add_argument("--prefix", default="xtensa-esp32s3-elf-", help="Trusted GNU tool prefix")
    parser.add_argument("--internal", action="append", default=[], help="Internal code MEMORY name")
    parser.add_argument("--mapped", action="append", default=[], help="Cache-backed MEMORY name")
    args = parser.parse_args()
    try:
        return inspect(args)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
