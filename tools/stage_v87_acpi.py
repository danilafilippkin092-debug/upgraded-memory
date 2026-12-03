#!/usr/bin/env python3
"""Build relocatable ACPI 6.2 core and an explicit U-Boot diagnostics entry.
Not a Windows platform implementation. Never automatically publishes candidates.
"""
import struct
import sys
from pathlib import Path
from build_v86_acpi import table, madt, gtdt, pptt, validate

root, acpi = (Path(x).resolve() for x in sys.argv[1:3])
dsdt = (acpi / "DSDT.aml").read_bytes()
assert dsdt[:4] == b"DSDT" and len(dsdt) == struct.unpack_from("<I", dsdt, 4)[0] and sum(dsdt)%256 == 0
m, g = madt(), gtdt()
validate(m,g)
body = bytearray(240)
body[45-36] = 8  # Tablet
struct.pack_into("<I",body,112-36,1<<20) # HW_REDUCED_ACPI
struct.pack_into("<H",body,129-36,1) # PSCI SMC
body[131-36] = 2
f = table(b"FACP",6,body)
x = table(b"XSDT",1,bytes(32))
r = bytearray(36)
r[:8] = b"RSD PTR "
r[9:15] = b"HUAWEI"
r[15] = 2
struct.pack_into("<I",r,20,36)
parts = [("RSDP",r),("XSDT",x),("FADT",f),("MADT",m),("GTDT",g),("PPTT",pptt()),("DSDT",dsdt)]
blob = bytearray()
offset = {}
for name,data in parts:
    blob.extend(bytes((-len(blob))%16))
    offset[name] = len(blob)
    blob.extend(data)
assert len(blob) <= 4096
def checksum(buf, start, size, index):
    buf[start+index]=0
    buf[start+index]=(-sum(buf[start:start+size]))&255
def relocate(base):
    b=bytearray(blob)
    o=offset
    struct.pack_into("<Q",b,o["FADT"]+140,base+o["DSDT"])
    struct.pack_into("<4Q",b,o["XSDT"]+36,*(base+o[n] for n in ("FADT","MADT","GTDT","PPTT")))
    struct.pack_into("<Q",b,o["RSDP"]+24,base+o["XSDT"])
    for n in ("FADT","XSDT"):
        checksum(b,o[n],struct.unpack_from("<I",b,o[n]+4)[0],9)
    checksum(b,0,20,8)
    checksum(b,0,36,32)
    assert sum(b[:20])%256==sum(b[:36])%256==0
    for name,data in parts[1:]:
        assert sum(b[o[name]:o[name]+len(data)])%256==0
    assert struct.unpack_from("<Q",b,o["FADT"]+140)[0]-base==o["DSDT"]
    assert tuple(v-base for v in struct.unpack_from("<4Q",b,o["XSDT"]+36))==tuple(o[n] for n in ("FADT","MADT","GTDT","PPTT"))
    return b
for base in (0x80000000,0x180000000):
    b=relocate(base)
    (acpi / ("relocation-%x.bin"%base)).write_bytes(b)
    for n in ("FADT","XSDT"):
        start=offset[n]
        (acpi / ("%s-%x.aml"%(n,base))).write_bytes(b[start:start+struct.unpack_from("<I",b,start+4)[0]])
header = "\n".join("#define DBY_%s %d"%(k,v) for k,v in offset.items())
header += "\nstatic const unsigned char dby_acpi_template[] = {\n"
header += ",\n".join(",".join("0x%02x"%v for v in blob[i:i+16]) for i in range(0,len(blob),16))
header += "\n};\n"
(root/"cmd/dby-acpi-data.h").write_text(header)
(root/"cmd/dby-acpi-research.c").write_text(r'''// SPDX-License-Identifier: GPL-2.0+
#include <command.h>
#include <efi_loader.h>
#include <linux/delay.h>
#include <diagnostic.h>
#include "dby-acpi-data.h"

static const efi_guid_t guid = EFI_ACPI_TABLE_GUID;
static void put64(unsigned char *p, u64 v)
{
    unsigned int i;
    for (i = 0; i < 8; i++) p[i] = v >> (8*i);
}
static void sumfix(unsigned char *p, unsigned int n, unsigned int pos)
{
    unsigned int i;
    unsigned char sum = 0;
    p[pos] = 0;
    for (i = 0; i < n; i++) sum += p[i];
    p[pos] = 0 - sum;
}
int dby_acpi_research(void)
{
    u64 addr = 0;
    unsigned char *p;
    efi_status_t ret;
    unsigned int i;
    ret = efi_init_obj_list();
    if (ret != EFI_SUCCESS) goto fail;
    /* Reject existing tables instead of replacing platform-provided ACPI. */
    for (i = 0; i < systab.nr_tables; i++)
        if (!memcmp(&systab.tables[i].guid, &guid, sizeof(guid)))
            return CMD_RET_FAILURE;
    ret = efi_allocate_pages(EFI_ALLOCATE_ANY_PAGES, EFI_ACPI_RECLAIM_MEMORY, 1, &addr);
    if (ret != EFI_SUCCESS) goto fail;
    p = (void *)(uintptr_t)addr;
    memset(p, 0, 4096);
    memcpy(p, dby_acpi_template, sizeof(dby_acpi_template));
    put64(p + DBY_FADT + 140, addr + DBY_DSDT);
    put64(p + DBY_XSDT + 36, addr + DBY_FADT);
    put64(p + DBY_XSDT + 44, addr + DBY_MADT);
    put64(p + DBY_XSDT + 52, addr + DBY_GTDT);
    put64(p + DBY_XSDT + 60, addr + DBY_PPTT);
    put64(p + DBY_RSDP + 24, addr + DBY_XSDT);
    sumfix(p + DBY_FADT, 276, 9);
    sumfix(p + DBY_XSDT, 68, 9);
    sumfix(p + DBY_RSDP, 20, 8);
    sumfix(p + DBY_RSDP, 36, 32);
    ret = efi_install_configuration_table(&guid, p + DBY_RSDP);
    if (ret != EFI_SUCCESS) {
        efi_free_pages(addr, 1);
        goto fail;
    }
    printf("Research ACPI RSDP=%llx (not Windows validated)\n", (unsigned long long)addr);
    exp_diag_flush();
    /* Only the diagnostic EFI app runs in this boot session. */
    return run_command("bootefi hello", 0);
fail:
    printf("Research ACPI initialization failed: %lx\n", (ulong)ret);
    exp_diag_flush();
    return CMD_RET_FAILURE;
}
''')
def edit(p,pairs):
    p=root/p
    s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1, a
        s=s.replace(a,b,1)
    p.write_text(s)
edit("cmd/dby-boot.c",[
    ("DBY_EFI_SHELL, DBY_EFI_WINDOWS };","DBY_EFI_SHELL, DBY_EFI_WINDOWS, DBY_ACPI_RESEARCH };"),
    ("int dby_twrp_boot(void);","int dby_twrp_boot(void);\nint dby_acpi_research(void);"),
    ('else if (!strcmp(argv[1], "efi-windows"))','else if (!strcmp(argv[1], "acpi-research"))\n\t\tselected = DBY_ACPI_RESEARCH;\n\telse if (!strcmp(argv[1], "efi-windows"))'),
    ('ret |= env_set("bootmenu_6", NULL);','if (!IS_ENABLED(CONFIG_DBY_TWRP))\n\t\tret |= env_set("bootmenu_6", "ACPI Research Diagnostics=dbyselect acpi-research");\n\tret |= env_set("bootmenu_7", NULL);'),
    ('if (selected == DBY_EFI_WINDOWS) {','if (selected == DBY_ACPI_RESEARCH) {\n\t\tret = dby_acpi_research();\n\t\tprintf("ACPI research returned rc=%d; reboot in 15 seconds\\n", ret);\n\t\texp_diag_flush();\n\t\tmdelay(15000);\n\t\tselected = DBY_REBOOT;\n\t}\n\tif (selected == DBY_EFI_WINDOWS) {'),
])
with (root/"cmd/Makefile").open("a") as out:
    out.write("\nobj-y += dby-acpi-research.o\n")
print("Generated core ACPI blob; passed two relocation/checksum tests; staged explicit diagnostics only.")
