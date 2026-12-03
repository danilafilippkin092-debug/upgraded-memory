#!/usr/bin/env python3
"""Test compiled ARM64 Shell on an emulated reference machine, never a device."""
import argparse
import sys
import pexpect

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--acpi", action="store_true")
acpi = parser.parse_args().acpi

args = [
    "-machine", "virt", "-cpu", "cortex-a57", "-m", "1024",
    "-nographic", "-monitor", "none", "-bios", "qemu-out/u-boot.bin",
    "-drive", "if=none,id=shell,file=shell-test.img,format=raw,snapshot=on",
    "-device", "virtio-blk-pci,drive=shell",
]
p = pexpect.spawn("qemu-system-aarch64", args, encoding="utf-8",
                  codec_errors="replace", timeout=90)
p.logfile_read = sys.stdout


def launch(path):
    p.sendline(f"fatload virtio 0:1 $loadaddr {path}")
    p.expect(r"[0-9]+ bytes read")
    p.expect(r"=> ")
    p.sendline(f"directefi $loadaddr $filesize virtio 0:1 {path}")
    p.expect_exact("DIRECT: platform ACPI" if acpi else "DIRECT: platform FDT")
    p.expect(r"DIRECT: LoadImage status=0 handle=")
    p.expect_exact("DIRECT: loaded image filesystem verified")
    p.expect_exact("DIRECT: before StartImage")


def returned():
    for stage in ("StartImage returned", "execution returned", "final"):
        p.expect(r"DIRECT: " + stage + r" status=0[\r\n]")
    p.expect(r"=> ")

try:
    if p.expect(["Hit any key to stop autoboot", r"=> "]) == 0:
        p.send(" ")
        p.expect(r"=> ")
    p.sendline("virtio scan")
    p.expect(r"=> ")
    launch("/EFI/BOOT/BOOTAA64.EFI")
    p.expect_exact("DBY SD probe entered")
    p.expect_exact(f"ACPI 2+ pointer present=0x{int(acpi)}")
    p.expect(r"loaded image volume status=0x0[\r\n]")
    p.expect(r"SD fallback MZ status=0x0[\r\n]")
    returned()
    launch("/Shell.efi")
    p.expect(r"UEFI Interactive Shell")
    p.expect(r"Shell>")
    # UEFI Simple Text Input expects CR for Enter, unlike a Unix line feed.
    marker = "DBY_DIRECT_SHELL_OK"
    p.send(f"echo {marker}\r")
    # EDK2 emits ANSI cursor and color escapes around output.
    ansi = r"(?:\x1b\[[0-?]*[ -/]*[@-~])*"
    p.expect(r"[\r\n]+" + ansi + marker + ansi + r"[\r\n]+")
    p.expect(r"Shell>")
    p.send("exit 0\r")
    returned()
    print("\nPASS: same direct EFI helper loaded and started Shell from reference FAT disk.")
finally:
    p.close(force=True)
