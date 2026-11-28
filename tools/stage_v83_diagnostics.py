#!/usr/bin/env python3
"""Stage an embedded, diagnostic-only EFI application and fixed menu.
No image packing, flashing or device access. Fail on source drift.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
menu = root / "cmd/dby-boot.c"
s = menu.read_text()

def replace_once(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit(f"Unexpected menu source: {old!r}")
    s = s.replace(old, new, 1)

replace_once("DBY_OFF, DBY_TWRP };", "DBY_OFF, DBY_TWRP, DBY_EFI_DIAG };")
replace_once('else if (!strcmp(argv[1], "off"))',
             'else if (!strcmp(argv[1], "efi-diag"))\n\t\tselected = DBY_EFI_DIAG;\n\telse if (!strcmp(argv[1], "off"))')
replace_once('ret |= env_set("bootmenu_4", NULL);',
             'ret |= env_set("bootmenu_4", NULL);\n'
             '\tif (!IS_ENABLED(CONFIG_DBY_TWRP))\n'
             '\t\tret |= env_set("bootmenu_3", "EFI Hardware Diagnostics=dbyselect efi-diag");')
replace_once('if (selected == DBY_REBOOT || selected == DBY_OFF) {',
             'if (selected == DBY_EFI_DIAG) {\n'
             '\t\tret = run_command("bootefi hello", 0);\n'
             '\t\tprintf("EFI diagnostics returned rc=%d; reboot in 15 seconds\\n", ret);\n'
             '\t\texp_diag_flush();\n\t\tmdelay(15000);\n'
             '\t\tselected = DBY_REBOOT;\n\t}\n'
             '\tif (selected == DBY_REBOOT || selected == DBY_OFF) {')
menu.write_text(s)
app = root / "lib/efi_loader/helloworld.c"
if "efi_main(" not in app.read_text():
    raise SystemExit("Unexpected embedded EFI app source")
app.write_text(r'''// SPDX-License-Identifier: GPL-2.0+
#include <efi_api.h>

static const efi_guid_t gop_guid = EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
static const efi_guid_t block_guid = EFI_BLOCK_IO_PROTOCOL_GUID;
static const efi_guid_t acpi_guid = EFI_ACPI_TABLE_GUID;

static void hex(struct efi_simple_text_output_protocol *out, u64 n)
{
    u16 buf[19];
    unsigned int i;
    buf[0] = '0';
    buf[1] = 'x';
    for (i = 0; i < 16; ++i) {
        unsigned int digit = (n >> (60 - 4 * i)) & 15;
        buf[i + 2] = digit < 10 ? '0' + digit : 'a' + digit - 10;
    }
    buf[18] = 0;
    out->output_string(out, buf);
    out->output_string(out, u"\r\n");
}

efi_status_t EFIAPI efi_main(efi_handle_t handle, struct efi_system_table *st)
{
    struct efi_boot_services *bs;
    struct efi_simple_text_output_protocol *out;
    struct efi_gop *gop = NULL;
    struct efi_block_io *block = NULL;
    efi_uintn_t bytes = 0, key = 0, desc_size = 0, i;
    u32 desc_version = 0;
    efi_status_t rc;
    bool acpi = false;

    (void)handle;
    if (!st || !st->boottime || !st->con_out)
        return EFI_INVALID_PARAMETER;
    bs = st->boottime;
    out = st->con_out;
    out->output_string(out, u"DBY-W09 v8.3 EFI DIAGNOSTICS\r\n");
    out->output_string(out, u"UEFI revision: ");
    hex(out, st->hdr.revision);

    rc = bs->locate_protocol(&gop_guid, NULL, (void **)&gop);
    out->output_string(out, u"GOP status: ");
    hex(out, rc);
    if (rc == EFI_SUCCESS && gop && gop->mode) {
        out->output_string(out, u"Framebuffer base: ");
        hex(out, gop->mode->fb_base);
        out->output_string(out, u"Framebuffer bytes: ");
        hex(out, gop->mode->fb_size);
    }

    rc = bs->get_memory_map(&bytes, NULL, &key, &desc_size, &desc_version);
    out->output_string(out, u"Memory map probe status: ");
    hex(out, rc);
    out->output_string(out, u"Required map bytes: ");
    hex(out, bytes);

    rc = bs->locate_protocol(&block_guid, NULL, (void **)&block);
    out->output_string(out, u"Block IO status (first handle, not necessarily UFS): ");
    hex(out, rc);
    if (rc == EFI_SUCCESS && block && block->media) {
        out->output_string(out, u"Block bytes: ");
        hex(out, block->media->block_size);
        out->output_string(out, u"Read only flag: ");
        hex(out, block->media->read_only);
    }
    for (i = 0; i < st->nr_tables; ++i) {
        if (!memcmp(&st->tables[i].guid, &acpi_guid, sizeof(efi_guid_t)))
            acpi = true;
    }
    out->output_string(out, acpi ? u"ACPI table present\r\n" :
                                   u"ACPI table not found\r\n");
    out->output_string(out, u"No block reads/writes or mode changes requested by this app.\r\n");
    return EFI_SUCCESS;
}
''')
print("Staged fixed menu diagnostic entry and embedded EFI application")
