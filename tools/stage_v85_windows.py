#!/usr/bin/env python3
"""Add an explicit removable-SD ARM64 EFI launch path after v8.4 staging.
No Windows binaries, ACPI fabrication, partitioning or device flashing.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
def edit(path, pairs):
    p = root / path
    s = p.read_text()
    for old, new in pairs:
        if s.count(old) != 1:
            raise SystemExit(f"Unexpected {path}: {old!r}")
        s = s.replace(old, new, 1)
    p.write_text(s)

edit("cmd/dby-boot.c", [
    ("DBY_EFI_DIAG, DBY_EFI_SHELL };", "DBY_EFI_DIAG, DBY_EFI_SHELL, DBY_EFI_WINDOWS };"),
    ('else if (!strcmp(argv[1], "efi-shell"))',
     'else if (!strcmp(argv[1], "efi-windows"))\n\t\tselected = DBY_EFI_WINDOWS;\n\telse if (!strcmp(argv[1], "efi-shell"))'),
    ('ret |= env_set("bootmenu_5", NULL);',
     'if (!IS_ENABLED(CONFIG_DBY_TWRP))\n\t\tret |= env_set("bootmenu_5", "Boot Windows ARM64 from SD=dbyselect efi-windows");\n\tret |= env_set("bootmenu_6", NULL);'),
    ('env_set("bootmenu_default", "0")', 'env_set("bootmenu_default", "1")'),
    ('if (selected == DBY_EFI_SHELL) {',
     'if (selected == DBY_EFI_WINDOWS) {\n\t\tret = run_command("sdread windows", 0);\n\t\tprintf("Windows SD path returned rc=%d\\n", ret);\n\t\texp_diag_flush();\n\t\tselected = DBY_REBOOT;\n\t}\n\tif (selected == DBY_EFI_SHELL) {'),
])

loader = r'''
/* The SD power, DMA and card identity checks are inherited from sdread.
 * Only a bounded ARM64 PE32+ EFI application from this FAT partition is loaded.
 * No filesystem writes, format, install or ACPI generation here.
 */
#define DBY_WIN_PATH "/EFI/BOOT/BOOTAA64.EFI"
static unsigned int dby_le16(const unsigned char *p)
{
    return (unsigned int)p[0] | ((unsigned int)p[1] << 8);
}
static unsigned int dby_le32(const unsigned char *p)
{
    return dby_le16(p) | (dby_le16(p + 2) << 16);
}
static int dby_windows_pe(const unsigned char *p, size_t n)
{
    unsigned int off, optional;
    if (n < 64 || p[0] != 'M' || p[1] != 'Z')
        return -ENOEXEC;
    off = dby_le32(p + 0x3c);
    if (off > n - 24 || n - off < 94 ||
        memcmp(p + off, "PE\0\0", 4) ||
        dby_le16(p + off + 4) != 0xaa64)
        return -ENOEXEC;
    optional = dby_le16(p + off + 20);
    if (optional < 70 || optional > n - off - 24 ||
        dby_le16(p + off + 24) != 0x20b ||
        dby_le16(p + off + 24 + 68) != 10)
        return -ENOEXEC;
    return 0;
}
static int dby_windows_boot(struct blk_desc *desc, int part)
{
    void *image = (void *)dby_kernel_buffer;
    void *known = NULL;
    size_t known_size = 0;
    loff_t size = 0, got = 0;
    char devpart[32], command[64];
    int ret;
    if (!image || (dby_kernel_buffer & (SZ_2M - 1)))
        return -ENOMEM;
    ret = fat_size(DBY_WIN_PATH, &size);
    if (ret)
        return ret;
    if (size < 64 || size > SZ_32M)
        return -EFBIG;
    ret = fat_read_file(DBY_WIN_PATH, image, 0, size, &got);
    if (ret || got != size)
        return ret ? ret : -EIO;
    ret = dby_windows_pe(image, (size_t)size);
    if (ret)
        return ret;
    fat_close();
    snprintf(devpart, sizeof(devpart), "%x:%x", desc->devnum, part);
    efi_clear_bootdev();
    efi_set_bootdev("mmc", devpart, DBY_WIN_PATH, image, (size_t)size);
    efi_get_image_parameters(&known, &known_size);
    if (known != image || known_size != (size_t)size)
        return -ENODEV;
    ret = env_set("bootargs", NULL);
    if (ret)
        return ret;
    printf("DBY Windows test: mmc %s %s (%llu bytes)\n",
           devpart, DBY_WIN_PATH, (unsigned long long)size);
    puts("No ACPI platform tables; Windows OS boot is not established.\n");
    exp_diag_flush();
    /* No explicit :size: preserve the originating EFI device path. */
    snprintf(command, sizeof(command), "bootefi %lx", (ulong)dby_kernel_buffer);
    ret = run_command(command, 0);
    printf("BOOTAA64.EFI returned rc=%d\n", ret);
    return ret ? ret : -EIO;
}
'''
edit("cmd/sd-read.c", [
    ("#include <image.h>", "#include <image.h>\n#include <efi_loader.h>"),
    ("static int do_sdread(", loader + "\nstatic int do_sdread("),
    ('const char *step = "already invoked";', 'const char *step = "already invoked";\n\tbool windows = argc == 2 && !strcmp(argv[1], "windows");\n\tloff_t efi_size;'),
    ('if (invoked) goto done;', 'if (argc > 1 && !windows) return CMD_RET_USAGE;\n\tif (invoked) goto done;'),
    ('if (!first && !diagnostic_fat_probe(desc, &part)) { first=p; chosen=part; }',
     'if (!first && !diagnostic_fat_probe(desc, &part) &&\n\t\t    (!windows || (!fat_size(DBY_WIN_PATH, &efi_size) && efi_size > 0))) {\n\t\t\tfirst = p; chosen = part;\n\t\t}'),
    ('step = "root listing";',
     'if (windows) {\n\t\tstep = "SD FAT / ARM64 BOOTAA64.EFI";\n\t\tret = dby_windows_boot(desc, first);\n\t\tgoto done;\n\t}\n\tstep = "root listing";'),
    ('U_BOOT_CMD(sdread, 1, 0, do_sdread, "hash-checked Linux booti after misc clear", "");',
     'U_BOOT_CMD(sdread, 2, 0, do_sdread, "SD Linux or explicit ARM64 EFI boot", "[windows]");'),
])
print("Staged explicit SD FAT ARM64 EFI boot; no ACPI or Windows payload included")
