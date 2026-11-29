#!/usr/bin/env python3
"""Host test of the actual staged board C dispatcher, mocked devices only."""
import sys, tempfile, subprocess
from pathlib import Path
source=Path(sys.argv[1]).resolve()/"cmd/dby-boot.c"
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    (p/"linux").mkdir()
    for name in ("command.h","console.h","diagnostic.h","env.h","hang.h","linux/delay.h","linux/errno.h"):
        (p/name).write_text("")
    code=r'''
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <stdlib.h>
#include <setjmp.h>
#include <assert.h>
#define EPERM 1
#define __noreturn __attribute__((noreturn))
#define CMD_RET_USAGE -1
#define CMD_RET_SUCCESS 0
#define U_BOOT_CMD(...)
struct cmd_tbl { int dummy; };
static jmp_buf exitpoint;
static int menu_rc, misc_rc, calls, which;
static const char *choice, *expected;
static int console_assign(FILE *f, const char *s) { return 0; }
static void console_clear(void) {}
static void clear_ctrlc(void) {}
static void exp_diag_flush(void) {}
static void mdelay(int n) {}
static const char *env_get(const char *k) { return NULL; }
static int env_set(const char *k, const char *v) {
    if (!strcmp(k,"bootmenu_0")) assert(!strcmp(v,"Return to HarmonyOS=dbyselect reboot"));
    if (!strcmp(k,"bootmenu_1")) assert(!strcmp(v,"Windows from microSD=dbyselect windows"));
    if (!strcmp(k,"bootmenu_2")) assert(!strcmp(v,"Windows with research ACPI=dbyselect windows-acpi"));
    return 0;
}
static int run_command(const char *s, int flags) {
    if (!strcmp(s,"reset")) return 0;
    assert(expected && !strcmp(s,expected));
    calls++;
    return 1;
}
static void __noreturn hang(void) { longjmp(exitpoint,1); }
#include "STAGED"
int dby_clear_misc(void) { return misc_rc; }
int dby_bootmenu_run(void) {
    if (choice) {
        char *argv[]={"dbyselect",(char *)choice};
        do_dbyselect(NULL,0,2,argv);
    }
    return menu_rc;
}
static void test(const char *c,int error,int misc,const char *cmd) {
    entered=false; selected=DBY_NONE; calls=0;
    choice=c; menu_rc=error; misc_rc=misc; expected=cmd;
    if (!setjmp(exitpoint)) do_dbyboot(NULL,0,0,NULL);
    assert(calls==(cmd?1:0));
}
int main(void) {
    test("windows",0,0,"sdread windows");
    test("windows-acpi",0,0,"sdread windows-acpi");
    test("reboot",0,0,NULL);
    test("efi-diag",0,0,NULL);
    test("windows",1,0,NULL);
    test(NULL,0,0,NULL);
    test("windows",0,1,NULL);
    puts("Seven dispatcher cases passed; mocked hardware only");
    return 0;
}
'''.replace("STAGED",str(source))
    (p/"test.c").write_text(code)
    subprocess.run(["cc","-std=c11","-I",d,str(p/"test.c"),"-o",str(p/"test")],check=True)
    subprocess.run([str(p/"test")],check=True)
