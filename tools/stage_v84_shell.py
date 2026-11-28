#!/usr/bin/env python3
"""Embed a locally compiled ARM64 EFI Shell into the compile-only U-Boot candidate.
Never accesses a device or prepares a flashable Android image.
"""
import struct
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
shell = Path(sys.argv[2]).resolve()
data = shell.read_bytes()
if len(data) < 64 or data[:2] != b"MZ":
    raise SystemExit("Missing DOS/PE header")
off = struct.unpack_from("<I", data, 0x3c)[0]
if off + 94 > len(data) or data[off:off+4] != b"PE\0\0":
    raise SystemExit("Invalid PE signature")
if struct.unpack_from("<H", data, off + 4)[0] != 0xaa64:
    raise SystemExit("Shell is not AArch64")
if struct.unpack_from("<H", data, off + 24)[0] != 0x20b:
    raise SystemExit("Shell is not PE32+")
if struct.unpack_from("<H", data, off + 24 + 68)[0] != 10:
    raise SystemExit("Shell is not an EFI application")
if len(data) > 8 * 1024 * 1024:
    raise SystemExit("Unexpectedly large shell")

def edit(path, replacements):
    path = root / path
    s = path.read_text()
    for old, new in replacements:
        if s.count(old) != 1:
            raise SystemExit(f"Unexpected source in {path}: {old!r}")
        s = s.replace(old, new, 1)
    path.write_text(s)

edit("cmd/dby-boot.c", [
    ("DBY_TWRP, DBY_EFI_DIAG };", "DBY_TWRP, DBY_EFI_DIAG, DBY_EFI_SHELL };"),
    ('else if (!strcmp(argv[1], "efi-diag"))',
     'else if (!strcmp(argv[1], "efi-shell"))\n\t\tselected = DBY_EFI_SHELL;\n\telse if (!strcmp(argv[1], "efi-diag"))'),
    ('ret |= env_set("bootmenu_3", "EFI Hardware Diagnostics=dbyselect efi-diag");',
     'ret |= env_set("bootmenu_3", "EFI Hardware Diagnostics=dbyselect efi-diag");\n'
     '\tif (!IS_ENABLED(CONFIG_DBY_TWRP))\n'
     '\t\tret |= env_set("bootmenu_4", "Launch UEFI Shell=dbyselect efi-shell");\n'
     '\tret |= env_set("bootmenu_5", NULL);'),
    ('if (selected == DBY_EFI_DIAG) {',
     'if (selected == DBY_EFI_SHELL) {\n'
     '\t\tret = run_command("bootefi dby-shell", 0);\n'
     '\t\tprintf("EFI Shell returned rc=%d; reboot in 15 seconds\\n", ret);\n'
     '\t\texp_diag_flush();\n\t\tmdelay(15000);\n'
     '\t\tselected = DBY_REBOOT;\n\t}\n'
     '\tif (selected == DBY_EFI_DIAG) {'),
])
edit("cmd/bootefi.c", [
    ("static int do_bootefi(struct cmd_tbl *cmdtp, int flag, int argc,",
     "extern const unsigned char dby_shell_begin[], dby_shell_end[];\n"
     "static int do_bootefi(struct cmd_tbl *cmdtp, int flag, int argc,"),
    ('if (IS_ENABLED(CONFIG_CMD_BOOTEFI_HELLO) &&\n\t    !strcmp(argv[1], "hello")) {',
     'if (!strcmp(argv[1], "dby-shell")) {\n'
     '\t\timage_buf = (void *)dby_shell_begin;\n'
     '\t\tsize = dby_shell_end - dby_shell_begin;\n'
     '\t\tefi_clear_bootdev();\n'
     '\t} else if (IS_ENABLED(CONFIG_CMD_BOOTEFI_HELLO) &&\n\t    !strcmp(argv[1], "hello")) {'),
])

loader = root / "lib/efi_loader"
# Generate a plain assembly object using a pinned local build output.
# No private firmware is included.
if '"' in str(shell) or '\\' in str(shell):
    raise SystemExit("Unsupported shell path")
(loader / "dby_shell.S").write_text(
    '.section .rodata,"a"\n.balign 16\n'
    '.global dby_shell_begin\n.global dby_shell_end\n'
    'dby_shell_begin:\n.incbin "' + str(shell) + '"\n'
    'dby_shell_end:\n'
)
with (loader / "Makefile").open("a") as f:
    f.write("\n# DBY-W09 compile-only shell experiment\nobj-y += dby_shell.o\n")
print(f"Embedded AArch64 EFI Shell: {len(data)} bytes; added fixed menu entry")
