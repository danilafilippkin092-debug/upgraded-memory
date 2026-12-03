#!/usr/bin/env python3
"""DBY-W09 ACPI 6.2 research tables, offline only.

Hardware values agreed across the three Kona DTBs in the owner's original
Recovery SHA256 af1af40f96c0c77d73b43c5f50813e3c888bd8f8cd66c78ca478780d08737c7a.
No runtime FDT, interrupt-controller probe, or Windows validation yet.
Do not install these tables into a live firmware.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

MPIDRS = tuple(i << 8 for i in range(8))
GICD = 0x17a00000
GICR = 0x17a60000
GICR_SIZE = 0x100000
MAINTENANCE_GSIV = 25
# DT order: secure physical, nonsecure physical, virtual, hypervisor.
# DT PPI number + 16. DT flags 0xff08 = level-low, ACPI flag bit 1.
TIMER_GSIV = (29, 30, 27, 28)
TIMER_FLAGS = 2

def table(sig, revision, body):
    header = struct.pack("<4sIBB6s8sI4sI", sig, 36 + len(body), revision,
                         0, b"HUAWEI", b"DBYW09VD", 1, b"DBY9", 1)
    data = bytearray(header + body)
    data[9] = (-sum(data)) & 255
    assert len(data) == struct.unpack_from("<I", data, 4)[0]
    assert sum(data) % 256 == 0
    return bytes(data)

def madt():
    body = struct.pack("<II", 0, 0)
    for uid, mpidr in enumerate(MPIDRS):
        # ACPI 6.2 GICC, 80 bytes. Optional PMU, parking and GICv2
        # fields not described. Discover GICR via separate range entry.
        gicc = struct.pack("<BBHIIIIIQQQQIQQB3x", 11, 80, 0,
                           uid, uid, 1, 0, 0, 0, 0, 0, 0,
                           MAINTENANCE_GSIV, 0, mpidr, 0)
        assert len(gicc) == 80
        body += gicc
    body += struct.pack("<BBHIQIB3x", 12, 24, 0, 0, GICD, 0, 3)
    body += struct.pack("<BBHQI", 14, 16, 0, GICR, GICR_SIZE)
    return table(b"APIC", 4, body)

def pptt():
    # /cpus/cpu-map in all three Kona base FDTs of the archived stock boot.
    # ACPI 6.2 PPTT rev 1 processor nodes; no inferred cache descriptors.
    nodes = bytearray()

    def processor(flags, parent=0, uid=0):
        offset = 36 + len(nodes)
        nodes.extend(struct.pack("<BBHIIII", 0, 20, 0, flags, parent, uid, 0))
        return offset

    package = processor(1)
    for uids in ((0, 1, 2, 3), (4, 5, 6), (7,)):
        cluster = processor(0, package)
        for uid in uids:
            processor(2, cluster, uid)
    return table(b"PPTT", 1, nodes)


def gtdt():
    timer = [value for gsiv in TIMER_GSIV for value in (gsiv, TIMER_FLAGS)]
    # No memory-mapped timer frames asserted. Always-on not asserted.
    body = struct.pack("<QI8IQII", 0xffffffffffffffff, 0, *timer,
                       0xffffffffffffffff, 0, 0)
    return table(b"GTDT", 2, body)

def dsdt():
    lines = ['DefinitionBlock ("", "DSDT", 2, "HUAWEI", "DBYW09VD", 1)',
             "{", r"    Scope (\_SB)", "    {"]
    for uid in range(len(MPIDRS)):
        lines.extend([f"        Device (C{uid:03d})",
                      "        {",
                      '            Name (_HID, "ACPI0007")',
                      f"            Name (_UID, {uid})",
                      "        }"])
    lines.extend(["    }", "}", ""])
    return "\n".join(lines)

def validate(m, g):
    assert len(m) == 724 and len(g) == 96
    pos = 44
    seen = []
    for uid in range(8):
        assert m[pos:pos+2] == bytes((11, 80))
        assert struct.unpack_from("<I", m, pos+8)[0] == uid
        assert struct.unpack_from("<I", m, pos+12)[0] == 1
        seen.append(struct.unpack_from("<Q", m, pos+68)[0])
        pos += 80
    assert tuple(seen) == MPIDRS
    assert m[pos:pos+2] == bytes((12, 24))
    assert struct.unpack_from("<Q", m, pos+8)[0] == GICD
    pos += 24
    assert m[pos:pos+2] == bytes((14, 16))
    assert struct.unpack_from("<QI", m, pos+4) == (GICR, GICR_SIZE)
    assert tuple(struct.unpack_from("<I", g, 48+8*i)[0] for i in range(4)) == TIMER_GSIV

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    m, g = madt(), gtdt()
    validate(m, g)
    files = {"APIC.aml": m, "GTDT.aml": g, "PPTT.aml": pptt(), "DSDT.dsl": dsdt().encode()}
    for name, data in files.items():
        (args.out / name).write_bytes(data)
    report = {
        "status": "OFFLINE RESEARCH ONLY; NOT INSTALLED IN UEFI",
        "source": "Owner Recovery base DTBs Kona v2.1, v2, v1; not merged runtime DT",
        "source_sha256": "af1af40f96c0c77d73b43c5f50813e3c888bd8f8cd66c78ca478780d08737c7a",
        "cpu_mpidr": [hex(x) for x in MPIDRS],
        "gic_distributor": hex(GICD), "gic_redistributor": hex(GICR),
        "gic_redistributor_length": hex(GICR_SIZE), "gic_maintenance_gsiv": 25,
        "timer_gsiv_secure_ns_virtual_hyp": list(TIMER_GSIV),
        "psci_dt_method": "smc (FADT ARM boot flags still to be implemented)",
        "limitations": ["No runtime overlay confirmation", "No PMU or efficiency class verification",
                        "No FADT, RSDP, XSDT or ACPI memory allocation/registration",
                        "No UFS, USB, IOMMU, power or device driver namespace",
                        "No Windows boot claim"],
        "sha256": {k: hashlib.sha256(v).hexdigest() for k,v in files.items()}
    }
    (args.out / "STATUS.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
