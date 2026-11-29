#!/usr/bin/env python3
"""Isolate the Windows handoff; no hello/shell/Linux fallback in board menu."""
import sys
from pathlib import Path
root=Path(sys.argv[1])
(root/"cmd/dby-boot.c").write_text(r'''// SPDX-License-Identifier: GPL-2.0+
#include <command.h>
#include <console.h>
#include <diagnostic.h>
#include <env.h>
#include <hang.h>
#include <linux/delay.h>
#include <linux/errno.h>

int dby_clear_misc(void);
int dby_bootmenu_run(void);
static bool entered;
static int misc_status = -EPERM;
enum dby_action { DBY_NONE, DBY_REBOOT, DBY_WINDOWS, DBY_WINDOWS_ACPI };
static enum dby_action selected = DBY_NONE;

bool dby_bootmenu_fixed(void) { return entered; }
int dby_boot_misc_status(void) { return misc_status; }

static int do_dbyselect(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
    selected = DBY_NONE;
    if (argc != 2) return CMD_RET_USAGE;
    if (!strcmp(argv[1], "reboot")) selected = DBY_REBOOT;
    else if (!strcmp(argv[1], "windows")) selected = DBY_WINDOWS;
    else if (!strcmp(argv[1], "windows-acpi")) selected = DBY_WINDOWS_ACPI;
    else return CMD_RET_USAGE;
    printf("WIN-ISO: confirmed action %s\n", argv[1]);
    exp_diag_flush();
    return CMD_RET_SUCCESS;
}

static void __noreturn return_to_system(void)
{
    puts("WIN-ISO: return to HarmonyOS\n");
    exp_diag_flush();
    run_command("reset", 0);
    hang();
}

static int do_dbyboot(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
    int ret, i;
    char key[20];
    if (entered) return_to_system();
    entered = true;
    console_assign(stdout, "vidconsole");
    console_assign(stderr, "vidconsole");
    console_clear();
    puts("DBY-W09 WIN-ISO isolated Windows boot\n");
    misc_status = dby_clear_misc();
    exp_diag_flush();
    if (misc_status) { mdelay(15000); hang(); }
    ret = console_assign(stdin, "button-kbd");
    if (ret) return_to_system();

    /* Clear the entire menu range, then define exactly three entries.
     * First/default is the normal OS. No legacy diagnostic action exists. */
    for (i=0; i<99; i++) {
        snprintf(key, sizeof(key), "bootmenu_%d", i);
        if (env_get(key) && env_set(key, NULL)) return_to_system();
    }
    ret = env_set("bootmenu_0", "Return to HarmonyOS=dbyselect reboot");
    ret |= env_set("bootmenu_1", "Windows from microSD=dbyselect windows");
    ret |= env_set("bootmenu_2", "Windows with research ACPI=dbyselect windows-acpi");
    ret |= env_set("bootmenu_default", "0");
    ret |= env_set("bootmenu_delay", "30");
    if (ret) return_to_system();

    selected = DBY_NONE;
    clear_ctrlc();
    ret = dby_bootmenu_run();
    clear_ctrlc();
    printf("WIN-ISO: menu status=%d action=%d\n", ret, selected);
    exp_diag_flush();
    if (ret || selected == DBY_NONE || selected == DBY_REBOOT)
        return_to_system();
    if (selected == DBY_WINDOWS || selected == DBY_WINDOWS_ACPI) {
        const char *cmd = selected == DBY_WINDOWS ? "sdread windows" : "sdread windows-acpi";
        printf("WIN-ISO: dispatch %s\n", cmd);
        exp_diag_flush();
        mdelay(1500);
        ret = run_command(cmd, 0);
        printf("WIN-ISO: Windows path returned %d\n", ret);
        exp_diag_flush();
        mdelay(15000);
    }
    return_to_system();
}

U_BOOT_CMD(dbyboot, 1, 0, do_dbyboot, "isolated Windows SD boot policy", "");
U_BOOT_CMD(dbyselect, 2, 0, do_dbyselect, "select a fixed action", "reboot|windows|windows-acpi");
''')
p=root/"cmd/bootmenu.c"
s=p.read_text()
anchor="int do_bootmenu(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])"
assert s.count(anchor)==1
s=s.replace(anchor, "int dby_bootmenu_run(void)\n{\n\treturn bootmenu_show(0, 30);\n}\n\n"+anchor,1)
# Treat an absent selection/allocation failure as a failure in the fixed menu.
a="int ret = BOOTMENU_RET_SUCCESS;\n\tstruct bootmenu_data *bootmenu;"
assert s.count(a)==1
# Keep general upstream behavior; selected == DBY_NONE additionally protects our caller.
a='debug("Starting entry \'%s\'\\n", title);'
assert s.count(a)==1
s=s.replace(a,a+'\n\t\tif (dby_bootmenu_fixed()) printf("WIN-ISO menu command: %s\\n", command);',1)
p.write_text(s)
# Make the EFI stage banner distinguishable from all older versions.
p=root/"cmd/sd-read.c"
s=p.read_text()
assert s.count("DBY-W09 V89 WINDOWS SD TRACE")==1
s=s.replace("DBY-W09 V89 WINDOWS SD TRACE","DBY-W09 WIN-ISO WINDOWS SD TRACE")
p.write_text(s)
print("Isolated menu staged: normal OS, Windows SD, Windows SD + research ACPI.")
