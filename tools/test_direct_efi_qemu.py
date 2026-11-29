#!/usr/bin/env python3
"""Test compiled ARM64 Shell on an emulated reference machine, never a device."""
import sys
import pexpect

args = [
    "-machine", "virt", "-cpu", "cortex-a57", "-m", "1024",
    "-nographic", "-monitor", "none", "-bios", "qemu-out/u-boot.bin",
    "-drive", "if=none,id=shell,file=shell-test.img,format=raw,snapshot=on",
    "-device", "virtio-blk-pci,drive=shell",
]
p = pexpect.spawn("qemu-system-aarch64", args, encoding="utf-8",
                  codec_errors="replace", timeout=90)
p.logfile_read = sys.stdout
try:
    if p.expect(["Hit any key to stop autoboot", r"=> "]) == 0:
        p.send(" ")
        p.expect(r"=> ")
    p.sendline("virtio scan")
    p.expect(r"=> ")
    p.sendline("fatload virtio 0:0 $loadaddr Shell.efi")
    p.expect(r"[0-9]+ bytes read")
    p.expect(r"=> ")
    p.sendline("directefi $loadaddr $filesize virtio 0:0 /Shell.efi")
    p.expect(r"DIRECT: LoadImage status=0 handle=")
    p.expect(r"DIRECT: loaded image filesystem verified")
    p.expect(r"DIRECT: before StartImage")
    p.expect(r"UEFI Interactive Shell")
    p.expect(r"Shell>")
    # UEFI Simple Text Input expects CR for Enter, unlike a Unix line feed.
    marker = "DBY_DIRECT_SHELL_OK"
    p.send(f"echo {marker}\r")
    # EDK2 emits ANSI cursor and color escapes around output.
    ansi = r"(?:\x1b\[[0-?]*[ -/]*[@-~])*"
    p.expect(r"[\r\n]+" + ansi + marker + ansi + r"[\r\n]+")
    p.expect(r"Shell>")
    print("\nPASS: same direct EFI helper loaded and started Shell from reference FAT disk.")
finally:
    p.close(force=True)
