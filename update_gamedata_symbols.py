#!/usr/bin/env python3
"""Refresh gamedata/sigsegv symbol names from a server ELF.

objdump -t supplies the full symbol table, including local GCC clones
(.isra, .part) that objdump -T does not show. A 32-bit server_srv.so
rewrites "sym". A 64-bit binary rewrites "sym64", or adds "sym64" when
that name differs from the 32-bit one. Pattern scanners, convars, and
libraries other than server are left alone.

"addr" and "build" are the Windows fixed-address path. Linux looks the
symbol up by name and ignores them. Pass --update-fixed-addrs to write
the ELF symbol value into those fields anyway.

An existing name or regex that already resolves to one symbol is kept.
A name is rewritten only when it is gone and exactly one GCC clone remains.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import warnings
from pathlib import Path


SERVER_LIBS = {"server"}
UPDATABLE = {"sym", "sym regex", "fixed", "datamap"}
CLONE_MARKERS = (".isra.", ".part.", ".constprop.", ".cold.")

KEY_RE = re.compile(
    r'^(\s*)(?:'
    r'"(sym64|lib64|sym|lib|type|addr|build)"'
    r'|(sym64|lib64|sym|lib|type|addr|build)'
    r')(\s+)"((?:\\.|[^"\\])*)"(.*)$'
)
PAIR_RE = re.compile(
    r'^(\s*)"((?:\\.|[^"\\])*)"(\s+)"((?:\\.|[^"\\])*)"(.*)$'
)
NAME_RE = re.compile(r'^"((?:\\.|[^"\\])*)"$')
INLINE_OPEN_RE = re.compile(r'^"((?:\\.|[^"\\])*)"\s*\{$')
CLONE_SUFFIX_RE = re.compile(
    r"^(?P<base>.*?)\\.(?:isra|part|constprop|cold)\\\.\.\*$"
)


def kv_unescape(value: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            nxt = value[index + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, nxt))
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def kv_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def code_part(line: str) -> str:
    out: list[str] = []
    in_string = False
    index = 0
    while index < len(line):
        char = line[index]
        if char == '"':
            in_string = not in_string
            out.append(char)
        elif char == "\\" and in_string and index + 1 < len(line):
            out.append(char)
            out.append(line[index + 1])
            index += 2
            continue
        elif not in_string and char == "/" and index + 1 < len(line) and line[index + 1] == "/":
            break
        else:
            out.append(char)
        index += 1
    return "".join(out)


def brace_counts(line: str) -> tuple[int, int]:
    opens = 0
    closes = 0
    in_string = False
    index = 0
    while index < len(line):
        char = line[index]
        if char == '"':
            in_string = not in_string
        elif char == "\\" and in_string and index + 1 < len(line):
            index += 2
            continue
        elif not in_string and char == "/" and index + 1 < len(line) and line[index + 1] == "/":
            break
        elif not in_string and char == "{":
            opens += 1
        elif not in_string and char == "}":
            closes += 1
        index += 1
    return opens, closes


def split_ending(line: str) -> tuple[str, str]:
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    return line, ""


def parse_objdump_symbols(text: str) -> dict[str, list[int]]:
    symbols: dict[str, list[int]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("SYMBOL TABLE") or line.endswith(":"):
            continue
        match = re.match(r"^([0-9a-fA-F]+)\s+(.*)$", line)
        if match is None:
            continue
        value = int(match.group(1), 16)
        parts = match.group(2).split()
        section_index = None
        for index, part in enumerate(parts):
            if part.startswith(".") or part.startswith("*"):
                section_index = index
                break
        if section_index is None or section_index + 2 >= len(parts):
            continue
        section = parts[section_index]
        if section == "*UND*":
            continue
        name = " ".join(parts[section_index + 2 :])
        if not name or name.startswith("."):
            continue
        if name.endswith((".c", ".cc", ".cpp", ".h", ".hpp", ".s")):
            continue
        symbols.setdefault(name, []).append(value)
        bare = name.split("@@", 1)[0]
        if bare != name and bare not in symbols:
            symbols[bare] = symbols[name]
    return symbols


def load_objdump(binary: Path) -> dict[str, list[int]]:
    completed = subprocess.run(
        ["objdump", "-t", str(binary)],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if completed.returncode != 0:
        raise SystemExit(f"objdump -t failed for {binary}:\n{completed.stderr.strip()}")
    symbols = parse_objdump_symbols(completed.stdout)
    if not symbols:
        raise SystemExit(f"objdump -t produced no symbols for {binary}")
    return symbols


def elf_bits(binary: Path) -> int:
    completed = subprocess.run(
        ["objdump", "-f", str(binary)],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if completed.returncode != 0:
        raise SystemExit(f"objdump -f failed for {binary}:\n{completed.stderr.strip()}")
    if "elf64" in completed.stdout:
        return 64
    if "elf32" in completed.stdout:
        return 32
    raise SystemExit(f"could not tell if {binary} is ELF32 or ELF64")


def read_server_build(steam_inf: Path | None, explicit: int | None) -> int | None:
    if explicit is not None:
        return explicit
    if steam_inf is None or not steam_inf.is_file():
        return None
    text = steam_inf.read_text(encoding="utf-8", errors="replace")
    for key in ("ServerVersion", "PatchVersion"):
        match = re.search(rf"^{key}\s*=\s*(\d+)\s*$", text, re.MULTILINE)
        if match is not None:
            return int(match.group(1))
    return None


class Use:
    def __init__(
        self,
        name: str,
        kind: str,
        lib: str,
        lib64: str | None,
        pair: bool,
        sym: tuple[int, str] | None,
        sym64: tuple[int, str] | None = None,
        addr: tuple[int, str] | None = None,
        build: tuple[int, str] | None = None,
    ) -> None:
        self.name = name
        self.kind = kind
        self.lib = lib
        self.lib64 = lib64
        self.pair = pair
        self.sym = sym
        self.sym64 = sym64
        self.addr = addr
        self.build = build


def classify(name: str, parent: str | None) -> str:
    if parent == "addrs":
        return "entry"
    if parent == "addrs_group" and name == "[common]":
        return "common"
    if name == "addrs":
        return "addrs"
    if name == "addrs_group":
        return "addrs_group"
    return "generic"


def parse_uses(lines: list[str]) -> tuple[list[Use], int]:
    uses: list[Use] = []
    common_count = 0
    depth = 0
    pending: str | None = None
    stack: list[dict] = []

    def parent_kind() -> str | None:
        return stack[-1]["kind"] if stack else None

    for index, line in enumerate(lines):
        code = code_part(line).rstrip("\r\n").strip()
        opens, closes = brace_counts(line)
        inline = INLINE_OPEN_RE.match(code)
        if inline is not None:
            pending = kv_unescape(inline.group(1))
            code = "{"

        if pending is not None and code == "{":
            kind = classify(pending, parent_kind())
            frame: dict = {"name": pending, "depth": depth, "kind": kind, "keys": {}}
            if kind == "addrs_group":
                frame["common"] = {}
            stack.append(frame)
            if kind == "common":
                common_count += 1
            pending = None
        elif pending is not None and code:
            pending = None

        if code and code != "{":
            key_match = KEY_RE.match(code_part(line).rstrip("\r\n"))
            pair_match = PAIR_RE.match(code_part(line).rstrip("\r\n"))
            if key_match is not None and stack and stack[-1]["kind"] in {"entry", "common"}:
                key = key_match.group(2) or key_match.group(3)
                value = kv_unescape(key_match.group(5))
                stack[-1]["keys"].setdefault(key, (index, value))
            elif (
                pair_match is not None
                and stack
                and stack[-1]["kind"] == "addrs_group"
                and key_match is None
            ):
                common = stack[-1].get("common", {})
                kind = common["type"][1] if "type" in common else ""
                lib = common["lib"][1] if "lib" in common else "server"
                lib64 = common["lib64"][1] if "lib64" in common else None
                uses.append(Use(
                    kv_unescape(pair_match.group(2)),
                    kind,
                    lib,
                    lib64,
                    True,
                    (index, kv_unescape(pair_match.group(4))),
                ))
            elif NAME_RE.match(code):
                pending = kv_unescape(NAME_RE.match(code).group(1))

        if opens:
            depth += opens
        if closes:
            for _ in range(closes):
                depth = max(0, depth - 1)
                while stack and stack[-1]["depth"] >= depth:
                    frame = stack.pop()
                    if frame["kind"] == "common" and stack and stack[-1]["kind"] == "addrs_group":
                        stack[-1]["common"] = frame["keys"]
                    elif frame["kind"] == "entry" and "type" in frame["keys"]:
                        keys = frame["keys"]
                        uses.append(Use(
                            frame["name"],
                            keys["type"][1],
                            keys["lib"][1] if "lib" in keys else "server",
                            keys["lib64"][1] if "lib64" in keys else None,
                            False,
                            keys.get("sym"),
                            keys.get("sym64"),
                            keys.get("addr"),
                            keys.get("build"),
                        ))
    return uses, common_count


def clone_names(name: str, symbols: dict[str, list[int]]) -> list[str]:
    prefix = name + "."
    found: list[str] = []
    for candidate in symbols:
        if not candidate.startswith(prefix):
            continue
        tail = candidate[len(name):]
        if any(marker in tail for marker in CLONE_MARKERS):
            found.append(candidate)
    return found


class Lookup:
    def __init__(self, status: str, name: str | None, addresses: list[int], detail: str) -> None:
        self.status = status
        self.name = name
        self.addresses = addresses
        self.detail = detail


def lookup(pattern: str, symbols: dict[str, list[int]], is_regex: bool) -> Lookup:
    literal = pattern
    if is_regex:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                compiled = re.compile(pattern)
        except re.error as exc:
            return Lookup("invalid", None, [], str(exc))
        matched: list[str] = []
        total = 0
        for name, addresses in symbols.items():
            if compiled.fullmatch(name):
                matched.append(name)
                total += len(addresses)
        if total == 1:
            return Lookup("works", matched[0], symbols[matched[0]], "")
        if total > 1:
            return Lookup("ambiguous", None, [], f"matched {total} symbols")
        suffix = CLONE_SUFFIX_RE.fullmatch(pattern)
        if suffix is not None:
            literal = suffix.group("base")
        elif re.escape(pattern) != pattern:
            return Lookup("missing", None, [], pattern)

    if literal in symbols:
        return Lookup("works", literal, symbols[literal], "")
    clones = sorted(set(clone_names(literal, symbols)))
    if len(clones) == 1:
        name = clones[0]
        addresses = symbols[name]
        if is_regex and len(addresses) != 1:
            return Lookup("ambiguous", name, addresses, f"{len(addresses)} addresses")
        return Lookup("replacement", name, addresses, "")
    if len(clones) > 1:
        shown = ", ".join(clones[:6])
        return Lookup("ambiguous", None, [], shown)
    return Lookup("missing", None, [], literal)


def stored_name(name: str, is_regex: bool) -> str:
    return re.escape(name) if is_regex else name


def needed_text(result: Lookup, pattern: str, is_regex: bool) -> str | None:
    if result.status == "works":
        return pattern
    if result.status == "replacement" and result.name is not None:
        return stored_name(result.name, is_regex)
    return None


def replace_key_value(line: str, new_value: str) -> str:
    body, ending = split_ending(line)
    match = KEY_RE.match(body)
    if match is None:
        return line
    indent, quoted, bare, spacing, _value, rest = match.groups()
    key = quoted or bare
    key_text = f'"{key}"' if quoted else key
    return f'{indent}{key_text}{spacing}"{kv_escape(new_value)}"{rest}{ending}'


def replace_pair_value(line: str, new_value: str) -> str:
    body, ending = split_ending(line)
    match = PAIR_RE.match(body)
    if match is None:
        return line
    indent, name, spacing, _value, rest = match.groups()
    return f'{indent}"{name}"{spacing}"{kv_escape(new_value)}"{rest}{ending}'


def replace_value(line: str, new_value: str, pair: bool) -> str:
    if pair:
        return replace_pair_value(line, new_value)
    return replace_key_value(line, new_value)


def sym64_line(template: str, value: str) -> str:
    body, ending = split_ending(template)
    indent = body[:len(body) - len(body.lstrip(" \t"))]
    if not ending:
        ending = "\n"
    return f'{indent}sym64 "{kv_escape(value)}"{ending}'


def uses_server(use: Use, bits: int) -> bool:
    if bits == 64 and use.lib64:
        return use.lib64 in SERVER_LIBS
    return use.lib in SERVER_LIBS


class Report:
    def __init__(self) -> None:
        self.updated: list[str] = []
        self.missing: list[str] = []
        self.ambiguous: list[str] = []
        self.skipped = 0


def consider(
    use: Use,
    lines: list[str],
    jobs: list[tuple[int, dict[str, list[int]], bool]],
    build: int | None,
    report: Report,
    label: str,
) -> tuple[dict[int, str], dict[int, str]]:
    replacements: dict[int, str] = {}
    insertions: dict[int, str] = {}
    if use.kind not in UPDATABLE or use.sym is None:
        return replacements, insertions

    active = [(bits, symbols, update_fixed) for bits, symbols, update_fixed in jobs if uses_server(use, bits)]
    if not active:
        report.skipped += 1
        return replacements, insertions

    is_regex = use.kind == "sym regex"
    by_bits = {bits: (symbols, update_fixed) for bits, symbols, update_fixed in active}
    look32 = None
    look64 = None
    if 32 in by_bits:
        look32 = lookup(use.sym[1], by_bits[32][0], is_regex)
    if 64 in by_bits:
        pattern64 = use.sym64[1] if use.sym64 is not None else use.sym[1]
        look64 = lookup(pattern64, by_bits[64][0], is_regex)

    def report_lookup(bits: int, result: Lookup | None, pattern: str) -> None:
        if result is None or result.status in {"works", "replacement"}:
            return
        message = f"{label}: {use.name}: ELF{bits} {pattern}"
        if result.detail and result.detail != pattern:
            message += f" ({result.detail})"
        if result.status == "ambiguous":
            report.ambiguous.append(message)
        else:
            report.missing.append(message)

    report_lookup(32, look32, use.sym[1])
    if look64 is not None:
        report_lookup(64, look64, use.sym64[1] if use.sym64 is not None else use.sym[1])

    sym_after = use.sym[1]
    if use.pair:
        texts: list[str] = []
        usable = True
        for bits, result, pattern in (
            (32, look32, use.sym[1]),
            (64, look64, use.sym[1]),
        ):
            if result is None:
                continue
            text = needed_text(result, pattern, is_regex)
            if text is None:
                usable = False
                continue
            texts.append(text)
        if usable and texts and len(set(texts)) == 1 and texts[0] != use.sym[1]:
            replacements[use.sym[0]] = replace_value(lines[use.sym[0]], texts[0], True)
            report.updated.append(f"{label}: {use.name}: {use.sym[1]} -> {texts[0]}")
        elif usable and len(set(texts)) > 1:
            report.ambiguous.append(
                f"{label}: {use.name}: 32-bit and 64-bit names differ and this group entry has one field"
            )
    else:
        if look32 is not None:
            text32 = needed_text(look32, use.sym[1], is_regex)
            if text32 is not None and text32 != use.sym[1]:
                replacements[use.sym[0]] = replace_value(lines[use.sym[0]], text32, False)
                report.updated.append(f"{label}: {use.name}: sym {use.sym[1]} -> {text32}")
                sym_after = text32
        if look64 is not None:
            pattern64 = use.sym64[1] if use.sym64 is not None else use.sym[1]
            text64 = needed_text(look64, pattern64, is_regex)
            if text64 is not None and use.sym64 is not None and text64 != use.sym64[1]:
                replacements[use.sym64[0]] = replace_value(lines[use.sym64[0]], text64, False)
                report.updated.append(f"{label}: {use.name}: sym64 {use.sym64[1]} -> {text64}")
            elif text64 is not None and use.sym64 is None and text64 != sym_after:
                insertions[use.sym[0]] = sym64_line(lines[use.sym[0]], text64)
                report.updated.append(f"{label}: {use.name}: add sym64 {text64}")

    addr_lookup = None
    update_fixed = False
    if use.kind == "fixed" and not use.pair:
        if look32 is not None and 32 in by_bits and by_bits[32][1]:
            addr_lookup = look32
            update_fixed = True
        elif look32 is None and look64 is not None and 64 in by_bits and by_bits[64][1]:
            addr_lookup = look64
            update_fixed = True
    if update_fixed and addr_lookup is not None and addr_lookup.status in {"works", "replacement"}:
        unique = list(dict.fromkeys(addr_lookup.addresses))
        if len(unique) == 1 and use.addr is not None:
            offset = hex(unique[0])
            if use.addr[1].lower() != offset:
                replacements[use.addr[0]] = replace_key_value(lines[use.addr[0]], offset)
                report.updated.append(f"{label}: {use.name}: addr {use.addr[1]} -> {offset}")
            if build is not None and use.build is not None and use.build[1] != str(build):
                replacements[use.build[0]] = replace_key_value(lines[use.build[0]], str(build))
                report.updated.append(f"{label}: {use.name}: build {use.build[1]} -> {build}")
        elif len(unique) != 1:
            report.ambiguous.append(f"{label}: {use.name}: {len(unique)} addresses, left addr alone")
    return replacements, insertions


def apply_edits(lines: list[str], replacements: dict[int, str], insertions: dict[int, str]) -> list[str]:
    updated: list[str] = []
    for index, line in enumerate(lines):
        updated.append(replacements.get(index, line))
        if index in insertions:
            updated.append(insertions[index])
    return updated


def process_file(
    path: Path,
    jobs: list[tuple[int, dict[str, list[int]], bool]],
    build: int | None,
    dry_run: bool,
    report: Report,
) -> None:
    with open(path, "r", encoding="utf-8", newline="") as handle:
        text = handle.read()
    lines = text.splitlines(keepends=True)
    uses, _common_count = parse_uses(lines)
    replacements: dict[int, str] = {}
    insertions: dict[int, str] = {}
    for use in uses:
        file_replacements, file_insertions = consider(use, lines, jobs, build, report, path.name)
        replacements.update(file_replacements)
        insertions.update(file_insertions)
    if not replacements and not insertions:
        return
    updated = apply_edits(lines, replacements, insertions)
    if dry_run or updated == lines:
        return
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("".join(updated))


def print_report(report: Report) -> None:
    for line in report.updated:
        print(f"update {line}")
    for line in report.missing[:80]:
        print(f"missing {line}")
    if len(report.missing) > 80:
        print(f"missing ... {len(report.missing) - 80} more")
    for line in report.ambiguous[:80]:
        print(f"ambiguous {line}")
    if len(report.ambiguous) > 80:
        print(f"ambiguous ... {len(report.ambiguous) - 80} more")
    print(
        f"summary updated={len(report.updated)} missing={len(report.missing)} "
        f"ambiguous={len(report.ambiguous)} skipped_other_lib={report.skipped}"
    )


def type_line_count(lines: list[str]) -> int:
    count = 0
    for line in lines:
        if re.match(r'type\s+"', code_part(line).strip()):
            count += 1
    return count


def self_test() -> None:
    dump = """
SYMBOL TABLE:
00000000 l    df *ABS*	00000000              file.cpp
0018c830 g     F .text	00000010              _ZN11CBaseEntity19DispatchTraceAttackERK15CTakeDamageInfoRK6VectorP10CGameTraceP15CDmgAccumulator
004d56e0 g     F .text	00000020              _ZNK6CTFBot17IsLineOfFireClearERK6Vector.isra.0
004d5700 g     F .text	00000020              _ZNK6CTFBot17IsLineOfFireClearERK6Vector.isra.1
00001234 g     F .text	00000008              _ZN12CBaseTrigger20PassesTriggerFiltersEP11CBaseEntity
00002000 g     F .text	00000008              _ZN9CTFPlayer5SpawnEv.isra.0
00003000 g     O .data	00000004              gpGlobals
"""
    symbols = parse_objdump_symbols(dump)
    assert "file.cpp" not in symbols
    assert "_ZN9CTFPlayer5SpawnEv.isra.0" in symbols

    sample = """\
"Games"
{
	"sigsegv"
	{
		"addrs"
		{
			"CBaseEntity::DispatchTraceAttack"
			{
				type "fixed"
				sym  "_ZN11CBaseEntity19DispatchTraceAttackERK15CTakeDamageInfoRK6VectorP10CGameTraceP15CDmgAccumulator"
				addr  "0x1"
				build "1"
			}
			"CTFBot::IsLineOfFireClear_vec"
			{
				type "sym"
				sym  "_ZNK6CTFBot17IsLineOfFireClearERK6Vector"
			}
			"CBaseTrigger::PassesTriggerFilters"
			{
				type "sym regex"
				sym  ".*PassesTriggerFilters.*"
			}
			"BraceInName"
			{
				type "sym"
				sym  "_ZNK15CTFPlayerShared17GetConditionsBitsER7CBitVecILi[[:digit:]]{3}EE"
			}
			"CTFWeaponBase::DeflectProjectiles"
			{
				type   "func ebpprologue unistr"
				sym    "_ZN13CTFWeaponBase18DeflectProjectilesEv"
				unistr "victim:0"
			}
			"DataTable_Warning"
			{
				type "sym"
				sym  "_Z17DataTable_WarningPKcz"
				lib  "engine"
			}
			"CollectPlayers<CTFPlayer>"
			{
				type "sym"
				lib "sigsegv"
				lib64 "server"
				sym "SigsegvCollectTFPlayers"
				sym64 "_Z14CollectPlayersI9CTFPlayerEiP10CUtlVectorIPT_10CUtlMemoryIS3_iEEibb"
			}
			//"Action<CTFBot>::InvokeOnEnd"
			//{
			//	type "fixed"
			//	sym  "_ZN6MissingEv"
			//}
			"CTFPlayer::Spawn"
			{
				type "sym"
				sym  "_ZN9CTFPlayer5SpawnEv"
			}
		}
		"addrs_group"
		{
			"[common]"
			{
				type "sym"
				lib  "server"
			}
			"gpGlobals" "gpGlobals"
			// "hidden" "_ZN6HiddenEv"
		}
	}
}
"""
    lines = [line + "\n" for line in sample.splitlines()]
    uses, common_count = parse_uses(lines)
    names = {use.name: use for use in uses}
    assert "CBaseEntity::DispatchTraceAttack" in names
    assert names["CBaseEntity::DispatchTraceAttack"].kind == "fixed"
    assert "CTFWeaponBase::DeflectProjectiles" in names
    assert "Action<CTFBot>::InvokeOnEnd" not in names
    assert "gpGlobals" in names and names["gpGlobals"].pair
    assert "hidden" not in names
    assert common_count == 1
    assert type_line_count(lines) == sum(1 for use in uses if not use.pair) + common_count
    assert "BraceInName" in names

    jobs = [(32, symbols, True)]
    report = Report()
    replacements: dict[int, str] = {}
    insertions: dict[int, str] = {}
    for use in uses:
        file_replacements, file_insertions = consider(use, lines, jobs, 4242, report, "sample.txt")
        replacements.update(file_replacements)
        insertions.update(file_insertions)
    updated = "".join(apply_edits(lines, replacements, insertions))
    assert 'addr  "0x18c830"' in updated
    assert 'build "4242"' in updated
    assert "_ZNK6CTFBot17IsLineOfFireClearERK6Vector.isra." not in updated
    assert any("IsLineOfFireClear" in line for line in report.ambiguous)
    assert ".*PassesTriggerFilters.*" in updated
    assert "_ZN9CTFPlayer5SpawnEv.isra.0" in updated
    assert "_Z17DataTable_WarningPKcz" in updated
    assert "SigsegvCollectTFPlayers" in updated

    symbols64 = {
        "_ZN9CTFPlayer5SpawnEv": [0x1000],
        "gpGlobals": [0x3000],
    }
    report64 = Report()
    replacements = {}
    insertions = {}
    for use in uses:
        file_replacements, file_insertions = consider(
            use, lines, [(32, symbols, False), (64, symbols64, False)], None, report64, "sample.txt"
        )
        replacements.update(file_replacements)
        insertions.update(file_insertions)
    both = "".join(apply_edits(lines, replacements, insertions))
    assert '_ZN9CTFPlayer5SpawnEv.isra.0"' in both
    assert 'sym64 "_ZN9CTFPlayer5SpawnEv"' in both
    assert 'addr  "0x1"' in both

    root = Path(__file__).resolve().parent / "gamedata" / "sigsegv"
    if root.is_dir():
        block_count = 0
        commons = 0
        type_lines = 0
        found: dict[str, Use] = {}
        for path in sorted(root.glob("*.txt")):
            file_lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            file_uses, file_commons = parse_uses(file_lines)
            block_count += sum(1 for use in file_uses if not use.pair)
            commons += file_commons
            type_lines += type_line_count(file_lines)
            for use in file_uses:
                found[use.name] = use
        assert block_count + commons == type_lines, (block_count, commons, type_lines)
        fixed = found["CBaseEntity::DispatchTraceAttack"]
        assert fixed.kind == "fixed" and fixed.addr is not None and fixed.addr[1] == "0x18c830"
        assert found["CBaseAnimating::DrawServerHitboxes"].kind == "pattern"
        assert found["CPopulationManager::Spawn"].pair
        assert found["gpGlobals"].pair
        invoke = found["Action<CTFBot>::InvokeOnEnd"]
        assert invoke.kind == "sym regex"
        assert found["con_filter_enable"].kind == "convar"
        assert found["CTFPlayer::PlayerRunCommand"].kind == "sym"
    print("self-test ok")


def run(args: argparse.Namespace) -> int:
    jobs: list[tuple[int, dict[str, list[int]], bool]] = []
    have_32 = args.bin is not None
    if args.bin is not None:
        binary = Path(args.bin)
        bits = elf_bits(binary)
        if bits != 32:
            raise SystemExit(f"--bin must be the 32-bit server binary, got ELF{bits}: {binary}")
        jobs.append((32, load_objdump(binary), args.update_fixed_addrs))
    if args.bin64 is not None:
        binary = Path(args.bin64)
        bits = elf_bits(binary)
        if bits != 64:
            raise SystemExit(f"--bin64 must be the 64-bit server binary, got ELF{bits}: {binary}")
        jobs.append((64, load_objdump(binary), args.update_fixed_addrs and not have_32))
    if not jobs:
        raise SystemExit("pass --bin and/or --bin64")

    build = read_server_build(Path(args.steam_inf) if args.steam_inf else None, args.build)
    gamedata = Path(args.gamedata)
    if not gamedata.is_dir():
        raise SystemExit(f"gamedata directory not found: {gamedata}")
    files = sorted(gamedata.glob("*.txt"))
    if not files:
        raise SystemExit(f"no .txt files in {gamedata}")

    report = Report()
    for path in files:
        process_file(path, jobs, build, args.dry_run, report)
    print_report(report)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gamedata", type=Path, default=Path("gamedata/sigsegv"))
    parser.add_argument("--bin", type=Path, help="32-bit server_srv.so")
    parser.add_argument("--bin64", type=Path, help="64-bit server_srv.so")
    parser.add_argument("--steam-inf", type=Path)
    parser.add_argument("--build", type=int, help="server build number; overrides steam.inf")
    parser.add_argument(
        "--update-fixed-addrs",
        action="store_true",
        help="write ELF symbol values into fixed addr/build fields (Windows uses those fields)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
