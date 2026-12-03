/** Read-only removable-media handoff diagnostics.
    SPDX-License-Identifier: BSD-2-Clause-Patent
**/
#include <Uefi.h>
#include <Guid/Acpi.h>
#include <Protocol/BlockIo.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/SimpleFileSystem.h>
#include <Library/BaseMemoryLib.h>
#include <Library/PrintLib.h>

STATIC VOID
Report (EFI_SYSTEM_TABLE *St, CONST CHAR16 *Name, UINT64 Value)
{
  CHAR16 Line[128];
  UnicodeSPrint (Line, sizeof (Line), L"%s=0x%lx\r\n", Name, Value);
  St->ConOut->OutputString (St->ConOut, Line);
}

STATIC EFI_STATUS
CheckFile (EFI_FILE_PROTOCOL *Root, CHAR16 *Path, CONST CHAR8 *Signature, UINTN Length)
{
  EFI_FILE_PROTOCOL *File;
  CHAR8 Header[8];
  EFI_STATUS Status;
  UINTN Size = Length;

  Status = Root->Open (Root, &File, Path, EFI_FILE_MODE_READ, 0);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  Status = File->Read (File, &Size, Header);
  File->Close (File);
  if (!EFI_ERROR (Status) &&
      ((Size != Length) || (CompareMem (Header, Signature, Length) != 0))) {
    return EFI_VOLUME_CORRUPTED;
  }
  return Status;
}

EFI_STATUS
EFIAPI
UefiMain (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *St)
{
  EFI_STATUS Status;
  EFI_LOADED_IMAGE_PROTOCOL *Image;
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs;
  EFI_FILE_PROTOCOL *Root;
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
  EFI_BLOCK_IO_PROTOCOL *Block;
  EFI_HANDLE *Handles;
  UINTN Count;
  UINTN Index;
  BOOLEAN Acpi = FALSE;

  if ((St == NULL) || (St->ConOut == NULL) || (St->BootServices == NULL)) {
    return EFI_NOT_READY;
  }
  St->ConOut->OutputString (St->ConOut, L"DBY SD probe entered\r\n");
  Status = St->BootServices->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop);
  Report (St, L"GOP status", Status);
  if (!EFI_ERROR (Status) && (Gop->Mode != NULL) && (Gop->Mode->Info != NULL)) {
    Report (St, L"GOP width", Gop->Mode->Info->HorizontalResolution);
    Report (St, L"GOP height", Gop->Mode->Info->VerticalResolution);
  }
  for (Index = 0; Index < St->NumberOfTableEntries; Index++) {
    if (CompareGuid (&St->ConfigurationTable[Index].VendorGuid, &gEfiAcpi20TableGuid) &&
        (St->ConfigurationTable[Index].VendorTable != NULL)) {
      Acpi = TRUE;
    }
  }
  Report (St, L"ACPI 2+ pointer present", Acpi);
  Status = St->BootServices->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid, NULL, &Count, &Handles);
  Report (St, L"Block IO enumeration status", Status);
  if (!EFI_ERROR (Status)) {
    for (Index = 0; Index < Count; Index++) {
      Status = St->BootServices->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&Block);
      if (!EFI_ERROR (Status) && (Block->Media != NULL) && Block->Media->MediaPresent &&
          !Block->Media->LogicalPartition) {
        Report (St, L"whole medium last LBA", Block->Media->LastBlock);
        Report (St, L"block bytes", Block->Media->BlockSize);
        Report (St, L"removable flag", Block->Media->RemovableMedia);
      }
    }
    St->BootServices->FreePool (Handles);
  }

  Status = St->BootServices->HandleProtocol (ImageHandle, &gEfiLoadedImageProtocolGuid, (VOID **)&Image);
  if (!EFI_ERROR (Status)) {
    Status = St->BootServices->HandleProtocol (Image->DeviceHandle, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs);
  }
  if (!EFI_ERROR (Status)) {
    Status = Fs->OpenVolume (Fs, &Root);
  }
  Report (St, L"loaded image volume status", Status);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  Status = CheckFile (Root, L"\\EFI\\BOOT\\BOOTAA64.EFI", "MZ", 2);
  Report (St, L"SD fallback MZ status", Status);
  Report (St, L"BCD regf status", CheckFile (Root, L"\\EFI\\Microsoft\\Boot\\BCD", "regf", 4));
  Report (St, L"boot.wim header status", CheckFile (Root, L"\\sources\\boot.wim", "MSWIM\0\0\0", 8));
  Root->Close (Root);
  return Status;
}
