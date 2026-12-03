"""Protect the VD stock FDT's fixed ranges in the DIRECT-EFI control DTB."""
import json
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1] / "profiles/dby-w09-vd-reserved.json"
COMMAND_DB = (0x80860000, 0x80880000)


def page_ranges(profile):
    if (profile["device"], profile["board_variant"]) != ("DBY-W09", "DBY_W09_VD"):
        raise ValueError("Expected the DBY_W09_VD reserved-memory profile")
    ranges = []
    for base, limit, _ in profile["fdt_reserved"]:
        start, end = int(base, 16), int(limit, 16)
        if not 0 <= start < end <= 2**64 - 4096:
            raise ValueError("Invalid FDT reservation")
        ranges.append((start & ~4095, (end + 4095) & ~4095))
    if COMMAND_DB not in ranges:
        raise ValueError("Missing command DB reservation")
    merged = []
    for start, end in sorted(ranges):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def stage(root):
    ranges = page_ranges(json.loads(PROFILE.read_text()))
    dts = root / "arch/arm/dts/sd-read.dts"
    source = dts.read_text()
    anchor = 'cmd_db: command-db { compatible = "qcom,cmd-db"; no-map; };'
    if source.count(anchor) != 1:
        raise ValueError("Expected the donor's command DB node")
    if '&cmd_db { reg = <0x0 0x80860000 0x0 0x20000>; };' not in (
        dts.parent / "sd-private.dtsi"
    ).read_text():
        raise ValueError("Command DB geometry changed")
    nodes = []
    for start, end in ranges:
        if (start, end) == COMMAND_DB:
            continue
        size = end - start
        nodes.append(f"reserved@{start:x} {{ reg = <0x{start >> 32:x} "
                     f"0x{start & 0xffffffff:x} 0x{size >> 32:x} "
                     f"0x{size & 0xffffffff:x}>; no-map; }};")
    dts.write_text(source.replace(anchor, anchor + "\n\t\t" + "\n\t\t".join(nodes)))
    header = ["static const struct { u64 start, end; } dby_reserved[] = {"]
    header.extend(f"    {{ 0x{a:x}ULL, 0x{b:x}ULL }}," for a, b in ranges)
    (root / "cmd/dby-reserved.h").write_text("\n".join(header + ["};", ""]))
