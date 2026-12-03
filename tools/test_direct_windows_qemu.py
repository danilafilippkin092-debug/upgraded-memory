#!/usr/bin/env python3
"""Exercise a user-supplied Windows Setup ESP using the QEMU directefi command.

Only the provided local raw disk is attached, read-only. Successful completion
requires the actual Windows Boot Manager OS-selection menu from the media BCD.
"""
import argparse
from pathlib import Path
import sys

import pexpect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bios", type=Path, required=True, help="QEMU ARM64 U-Boot with directefi")
    parser.add_argument("--disk", type=Path, required=True, help="raw GPT image, FAT ESP in partition 1")
    args = parser.parse_args()
    disk = str(args.disk.resolve(strict=True)).replace(",", ",,")
    child = pexpect.spawn(
        "qemu-system-aarch64",
        ["-machine", "virt,gic-version=3", "-cpu", "cortex-a72", "-smp", "2", "-m", "2048",
         "-nographic", "-monitor", "none", "-nic", "none", "-bios", str(args.bios.resolve(strict=True)),
         "-drive", f"if=none,id=media,format=raw,readonly=on,file={disk}",
         "-device", "virtio-blk-pci,drive=media"],
        encoding="utf-8", codec_errors="replace", timeout=90)
    child.logfile_read = sys.stdout
    try:
        if child.expect_exact(["Hit any key to stop autoboot", "=> "]) == 0:
            child.send(" ")
            child.expect_exact("=> ")
        child.sendline("virtio scan")
        child.expect_exact("=> ")
        path = "/EFI/BOOT/BOOTAA64.EFI"
        child.sendline(f"fatload virtio 0:1 $loadaddr {path}")
        child.expect(r"[0-9]+ bytes read")
        child.expect_exact("=> ")
        child.sendline(f"directefi $loadaddr $filesize virtio 0:1 {path}")
        child.expect_exact("DIRECT: LoadImage status=0 handle=")
        child.expect_exact("DIRECT: loaded image filesystem verified")
        child.expect_exact("DIRECT: before StartImage")
        state = child.expect_exact(["Windows Boot Manager", "BlInitializeLibrary failed", "DIRECT: StartImage returned"])
        if state:
            child.expect(r"[^\r\n]*[\r\n]")
            raise SystemExit("Windows did not display the boot manager menu")
        state = child.expect_exact(["Choose an operating system", "ENTER=OS Selection", "ESC=UEFI Firmware Settings"])
        if state == 2:
            raise SystemExit("Boot Manager reported an error before OS selection")
        if state == 1:
            child.send("\r")
            child.expect_exact("Choose an operating system")
        child.expect_exact("Windows Setup")
        print("\nPASS: Windows Boot Manager displayed the Windows Setup BCD entry")
    finally:
        child.close(force=True)


if __name__ == "__main__":
    main()
