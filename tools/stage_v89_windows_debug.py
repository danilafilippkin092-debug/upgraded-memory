#!/usr/bin/env python3
"""v8.9: trace menu and SD handoff; explicitly opt into research ACPI."""
import sys
from pathlib import Path
root=Path(sys.argv[1])
def edit(path,pairs):
    p=root/path
    s=p.read_text()
    for old,new in pairs:
        if s.count(old)!=1:
            raise SystemExit(f"Unexpected {path}: {old!r}")
        s=s.replace(old,new,1)
    p.write_text(s)
edit("cmd/dby-boot.c", [
    ("DBY_EFI_WINDOWS, DBY_ACPI_RESEARCH };", "DBY_EFI_WINDOWS, DBY_ACPI_RESEARCH, DBY_WINDOWS_ACPI };"),
    ('else if (!strcmp(argv[1], "efi-windows"))', 'else if (!strcmp(argv[1], "windows-acpi"))\n\t\tselected = DBY_WINDOWS_ACPI;\n\telse if (!strcmp(argv[1], "efi-windows"))'),
    ('ret |= env_set("bootmenu_7", NULL);', 'if (!IS_ENABLED(CONFIG_DBY_TWRP))\n\t\tret |= env_set("bootmenu_7", "Windows SD + research ACPI=dbyselect windows-acpi");\n\tret |= env_set("bootmenu_8", NULL);'),
    ('ret = run_command("bootmenu", 0);\n\tclear_ctrlc();\n\tif (ret)\n\t\tselected = DBY_UBUNTU;', 'ret = run_command("bootmenu", 0);\n\tclear_ctrlc();\n\tprintf("V89 menu rc=%d selected=%d\\n", ret, selected);\n\texp_diag_flush();\n\tif (ret)\n\t\tselected = DBY_REBOOT;'),
    ('if (selected == DBY_EFI_WINDOWS) {\n\t\tret = run_command("sdread windows", 0);', 'if (selected == DBY_EFI_WINDOWS || selected == DBY_WINDOWS_ACPI) {\n\t\tputs(selected == DBY_WINDOWS_ACPI ? "V89 WINDOWS ACPI selected\\n" : "V89 WINDOWS SD selected\\n");\n\t\texp_diag_flush();\n\t\tret = run_command(selected == DBY_WINDOWS_ACPI ? "sdread windows-acpi" : "sdread windows", 0);'),
    ('printf("Windows SD path returned rc=%d\\n", ret);\n\t\texp_diag_flush();', 'printf("V89 Windows SD path returned rc=%d\\n", ret);\n\t\texp_diag_flush();\n\t\tmdelay(15000);'),
])
edit("cmd/dby-acpi-research.c",[
    ("int dby_acpi_research(void)", "int dby_acpi_publish(void)"),
    ('/* Only the diagnostic EFI app runs in this boot session. */\n    return run_command("bootefi hello", 0);', 'return CMD_RET_SUCCESS;'),
])
p=root/"cmd/dby-acpi-research.c"
with p.open("a") as f:
    f.write('\nint dby_acpi_research(void)\n{\n    int ret = dby_acpi_publish();\n    return ret ? ret : run_command("bootefi hello", 0);\n}\n')
edit("cmd/sd-read.c",[
    ('static int dby_windows_boot(struct blk_desc *desc, int part)', 'int dby_acpi_publish(void);\nstatic int dby_windows_boot(struct blk_desc *desc, int part, bool acpi)'),
    ('int ret;\n    if (!image', 'int ret;\n    efi_status_t status;\n    unsigned char digest[32];\n    unsigned int i;\n    if (!image'),
    ('ret = fat_size(DBY_WIN_PATH, &size);\n    if (ret)', 'ret = fat_size(DBY_WIN_PATH, &size);\n    printf("V89 FAT size rc=%d bytes=%lld\\n", ret, (long long)size);\n    exp_diag_flush();\n    if (ret)'),
    ('ret = fat_read_file(DBY_WIN_PATH, image, 0, size, &got);\n    if (ret', 'ret = fat_read_file(DBY_WIN_PATH, image, 0, size, &got);\n    printf("V89 FAT read rc=%d bytes=%lld\\n", ret, (long long)got);\n    exp_diag_flush();\n    if (ret'),
    ('ret = dby_windows_pe(image, (size_t)size);\n    if (ret)', 'ret = dby_windows_pe(image, (size_t)size);\n    printf("V89 PE ARM64 validation rc=%d\\n", ret);\n    exp_diag_flush();\n    if (ret)'),
    ('fat_close();\n    snprintf(devpart', 'sha256_csum_wd(image, size, digest, 65536);\n    puts("V89 EFI SHA256: ");\n    for (i=0; i<32; i++) printf("%02x", digest[i]);\n    puts("\\n");\n    fat_close();\n    status = efi_init_obj_list();\n    printf("V89 EFI init status=%lx\\n", (ulong)status);\n    exp_diag_flush();\n    if (status != EFI_SUCCESS) return -EIO;\n    if (acpi && dby_acpi_publish()) return -EIO;\n    snprintf(devpart'),
    ('efi_get_image_parameters(&known, &known_size);\n    if (known', 'efi_get_image_parameters(&known, &known_size);\n    printf("V89 device mmc %s known=%p expected=%p bytes=%lu\\n", devpart, known, image, (ulong)known_size);\n    exp_diag_flush();\n    if (known'),
    ('puts("No ACPI platform tables; Windows OS boot is not established.\\n");', 'puts(acpi ? "V89 research ACPI published; IORT not installed\\n" : "V89 baseline: no research ACPI\\n");\n    puts("V89 calling bootefi; Windows compatibility unproven\\n");'),
    ('bool windows = argc == 2 && !strcmp(argv[1], "windows");', 'bool acpi = argc == 2 && !strcmp(argv[1], "windows-acpi");\n\tbool windows = acpi || (argc == 2 && !strcmp(argv[1], "windows"));'),
    ('puts("DBY-W09 SD LINUX BOOT " PLAIN_VERSION "\\n");', 'puts(windows ? "DBY-W09 V89 WINDOWS SD TRACE\\n" : "DBY-W09 SD LINUX BOOT " PLAIN_VERSION "\\n");\n\texp_diag_flush();'),
    ('desc = mmc_get_blk_desc(mmc);', 'desc = mmc_get_blk_desc(mmc);\n\tif (!desc) { ret=-ENODEV; goto done; }\n\tprintf("V89 card dev=%d block=%lu\\n", desc->devnum, (ulong)desc->blksz);\n\texp_diag_flush();'),
    ('if (!first && !diagnostic_fat_probe(desc, &part) &&\n\t\t    (!windows || (!fat_size(DBY_WIN_PATH, &efi_size) && efi_size > 0))) {\n\t\t\tfirst = p; chosen = part;\n\t\t}', 'if (!first && !diagnostic_fat_probe(desc, &part)) {\n\t\t\tint probe = windows ? fat_size(DBY_WIN_PATH, &efi_size) : 0;\n\t\t\tprintf("V89 partition=%d FAT probe EFI rc=%d\\n", p, probe);\n\t\t\texp_diag_flush();\n\t\t\tif (!probe && (!windows || efi_size > 0)) { first=p; chosen=part; }\n\t\t}'),
    ('ret = dby_windows_boot(desc, first);','ret = dby_windows_boot(desc, first, acpi);'),
    ('exp_diag_sd(ret, step, misc_ret);','if (windows) printf("V89 STOP step=%s rc=%d misc=%d\\n", step, ret, misc_ret);\n\texp_diag_sd(ret, step, misc_ret);'),
])
edit("cmd/bootefi.c",[
    ('ret = efi_binary_run(image_buf, size, fdt, initrd, rd_len);','printf("V89 EFI binary enter bytes=%lu\\n", size);\n\tret = efi_binary_run(image_buf, size, fdt, initrd, rd_len);\n\tprintf("V89 EFI binary return status=%lx\\n", (ulong)ret);'),
])
print("V89 staging complete: trace plus separate opt-in research ACPI")
