#!/usr/bin/env python3
"""Call the same direct EFI launch helper on DBY and reference QEMU."""
import sys
from direct_memory import stage as stage_memory
from pathlib import Path
root=Path(sys.argv[1])
qemu=len(sys.argv)==3 and sys.argv[2]=="qemu"
def edit(path,pairs):
    p=root/path
    s=p.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(path,old)
        s=s.replace(old,new,1)
    p.write_text(s)

helper=r'''// SPDX-License-Identifier: GPL-2.0+
#include <command.h>
#include <efi_loader.h>
#include <efi_device_path.h>
#include <vsprintf.h>
#ifdef DBY_DIRECT_BOARD
#include <diagnostic.h>
#include "dby-reserved.h"
#define DIRECT_FLUSH() exp_diag_flush()

static efi_status_t check_reserved_memory(void)
{
    struct efi_mem_desc *map;
    efi_uintn_t bytes;
    efi_status_t status = efi_get_memory_map_alloc(&bytes, &map);
    if (status != EFI_SUCCESS)
        return status;

    for (size_t i = 0; i < bytes / sizeof(*map); i++) {
        u64 start = map[i].physical_start;
        u64 end = start + (map[i].num_pages << EFI_PAGE_SHIFT);
        if (map[i].type == EFI_RESERVED_MEMORY_TYPE)
            continue;
        for (size_t j = 0; j < ARRAY_SIZE(dby_reserved); j++) {
            if (start < dby_reserved[j].end && end > dby_reserved[j].start) {
                printf("DIRECT: reserved RAM conflict at %llx type %u\n",
                       (unsigned long long)max(start, dby_reserved[j].start), map[i].type);
                status = EFI_DEVICE_ERROR;
                goto done;
            }
        }
    }
done:
    efi_free_pool(map);
    return status;
}
#else
#define DIRECT_FLUSH() do {} while (0)
#endif

efi_status_t dby_direct_efi(void *image, size_t size, const char *dev,
                           const char *devpart, const char *name)
{
    static const efi_guid_t acpi_guid = EFI_ACPI_TABLE_GUID;
    struct efi_device_path *dp=NULL, *file=NULL;
    struct efi_handler *handler=NULL;
    struct efi_loaded_image *loaded;
    efi_handle_t disk=NULL, handle=NULL;
    efi_status_t status;
    u16 *options=NULL;
    puts("DIRECT: begin device path\n");
    DIRECT_FLUSH();
    status=efi_dp_from_name(dev, devpart, name, &dp, &file);
    printf("DIRECT: device path status=%lx\n", (ulong)status);
    DIRECT_FLUSH();
    if (status!=EFI_SUCCESS) goto done;
    if (!dp || !file) { status=EFI_NOT_FOUND; goto done; }

    disk=efi_dp_find_obj(dp, &efi_simple_file_system_protocol_guid, NULL);
    printf("DIRECT: filesystem handle=%p\n", disk);
    DIRECT_FLUSH();
    if (!disk) { status=EFI_NOT_FOUND; goto done; }

    /* Let U-Boot reserve memory before choosing the OS configuration table. */
    puts("DIRECT: before FDT setup\n");
    DIRECT_FLUSH();
    status=efi_install_fdt(EFI_FDT_USE_INTERNAL);
    printf("DIRECT: FDT setup status=%lx\n", (ulong)status);
    DIRECT_FLUSH();
    if (status!=EFI_SUCCESS) goto done;

    if (efi_get_configuration_table(&acpi_guid)) {
        if (efi_get_configuration_table(&efi_guid_fdt)) {
            status = efi_install_configuration_table(&efi_guid_fdt, NULL);
            if (status != EFI_SUCCESS) goto done;
        }
        puts("DIRECT: platform ACPI\n");
    } else {
        puts("DIRECT: platform FDT\n");
    }
#ifdef DBY_DIRECT_BOARD
    status = check_reserved_memory();
    if (status != EFI_SUCCESS) goto done;
#endif
    puts("DIRECT: before LoadImage\n");
    DIRECT_FLUSH();
    status=EFI_CALL(efi_load_image(false, efi_root, file, image, size, &handle));
    printf("DIRECT: LoadImage status=%lx handle=%p\n", (ulong)status, handle);
    DIRECT_FLUSH();
    if (status!=EFI_SUCCESS) goto unload;
    if (!handle) { status=EFI_LOAD_ERROR; goto done; }
    status=efi_search_protocol(handle,&efi_guid_loaded_image,&handler);
    if (status!=EFI_SUCCESS) goto unload;
    if (!handler) { status=EFI_PROTOCOL_ERROR; goto unload; }
    loaded=handler->protocol_interface;
    if (!loaded || loaded->device_handle!=disk) {
        puts("DIRECT: loaded image has wrong device handle\n");
        status=EFI_DEVICE_ERROR; goto unload;
    }
    puts("DIRECT: loaded image filesystem verified\n");
    DIRECT_FLUSH();
    status=efi_env_set_load_options(handle,"bootargs",&options);
    if (status!=EFI_SUCCESS) goto unload;

    /* Use the upstream execution wrapper for CPU mode, watchdog, StartImage
     * and cleanup; trace the actual StartImage inside that wrapper. */
    puts("DIRECT: entering execution wrapper\n");
    DIRECT_FLUSH();
    status=do_bootefi_exec(handle,options);
    printf("DIRECT: execution returned status=%lx\n",(ulong)status);
    DIRECT_FLUSH();
    goto done;
unload:
    /* LoadImage may also return a handle with EFI_SECURITY_VIOLATION. */
    if (handle)
        EFI_CALL(efi_unload_image(handle));
done:
    if (file) efi_free_pool(file);
    if (dp) efi_free_pool(dp);
    printf("DIRECT: final status=%lx\n",(ulong)status);
    DIRECT_FLUSH();
    return status;
}
'''
if qemu:
    helper+=r'''
static int do_directefi(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
    efi_status_t status;
    if (argc!=6) return CMD_RET_USAGE;
    status=efi_init_obj_list();
    if (status!=EFI_SUCCESS) return CMD_RET_FAILURE;
    return dby_direct_efi((void *)hextoul(argv[1],NULL),hextoul(argv[2],NULL),
                          argv[3],argv[4],argv[5])!=EFI_SUCCESS;
}
U_BOOT_CMD(directefi,6,0,do_directefi,"reference test of direct EFI API","addr size dev devpart path");
'''
else:
    stage_memory(root)
    helper="#define DBY_DIRECT_BOARD 1\n"+helper
(root/"cmd/dby-direct-efi.c").write_text(helper)
with (root/"cmd/Makefile").open("a") as f:
    f.write("\nobj-$(CONFIG_CMD_BOOTEFI) += dby-direct-efi.o\n")

edit("lib/efi_loader/efi_helper.c",[
    ('/* Call our payload! */\n\tret = EFI_CALL(efi_start_image(handle, &exit_data_size, &exit_data));',
     'puts("DIRECT: before StartImage\\n");\n'+
     ('\texp_diag_flush();\n' if not qemu else '')+
     '\tret = EFI_CALL(efi_start_image(handle, &exit_data_size, &exit_data));\n\tprintf("DIRECT: StartImage returned status=%lx\\n", (ulong)ret);'+
     ('\n\texp_diag_flush();' if not qemu else '')),
])
if not qemu:
    p=root/"lib/efi_loader/efi_helper.c"
    p.write_text("#include <diagnostic.h>\n"+p.read_text())
    p=root/"cmd/sd-read.c"
    s=p.read_text()
    begin=s.index('    efi_clear_bootdev();\n    efi_set_bootdev("mmc",')
    end=s.index('\n    return ret ? ret : -EIO;',begin)
    s=s[:begin]+r'''    ret = env_set("bootargs", NULL);
    if (ret) return ret;
    puts("DIRECT: invoking API from SD reader\n");
    exp_diag_flush();
    status = dby_direct_efi(image, (size_t)size, "mmc", devpart, DBY_WIN_PATH);
    printf("DIRECT: SD API result=%lx\n", (ulong)status);
    exp_diag_flush();
    return status == EFI_SUCCESS ? 0 : -EIO;'''+s[end+len('\n    return ret ? ret : -EIO;'):]
    s=s.replace("int dby_acpi_publish(void);","int dby_acpi_publish(void);\nefi_status_t dby_direct_efi(void *image, size_t size, const char *dev,\n                           const char *devpart, const char *name);")
    s=s.replace("    void *known = NULL;\n    size_t known_size = 0;\n","").replace("char devpart[32], command[64];","char devpart[32];")
    p.write_text(s)
    p=root/"cmd/dby-boot.c"
    p.write_text(p.read_text().replace("DBY-W09 WIN-ISO isolated Windows boot","DBY-W09 DIRECT-EFI Windows boot"))
print("Direct EFI API staged; QEMU reference mode:",qemu)
