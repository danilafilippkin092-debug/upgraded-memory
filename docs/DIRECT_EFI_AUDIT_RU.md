# DIRECT-EFI на DBY-W09, проверка 3 декабря 2026 года

На QEMU ARM64 удалось запустить предоставленный владельцем Windows Boot Manager из GPT/FAT32 через функцию DIRECT-EFI и прочитать запись **Windows Setup** из его BCD. На самом MatePad владелец ранее наблюдал UEFI, GOP, EFI Diagnostics и чтение microSD до сообщения V89. Аппаратная трасса этой сборки заканчивается на этом сообщении по описанию владельца. Для нового DIRECT-EFI пока нет аппаратного журнала, подтверждающего StartImage, WinPE или обнаружение UFS драйвером Windows.

## История сборок

| Сборка | Коммит | Результат и граница проверки |
|---|---|---|
| KonaPkg на main | 3f84c45 | Project Aloha, полная компиляция FD, проверки вложенного FV. Эта ветка использует другой firmware core. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/43297662159) |
| V89 №10 | c337ec5 | Скомпилирован диагностический путь через команду bootefi. Сообщение «calling bootefi» печатается до вызова. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/46250293952) |
| Isolated №11 | 4fa15d4 | Отдельные пункты запуска с SD и с исследовательским ACPI, семь host-тестов диспетчера. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/46252075795) |
| DIRECT №12 | 761ffee | В полном журнале job 141316613709 компиляция ARM64 завершилась. В QEMU LoadImage вернул 0, проверка DeviceHandle прошла, StartImage запустил Shell, команда напечатала DBY_DIRECT_SHELL_OK. Затем pexpect истёк по тайм-ауту при ожидании другого маркера. [Журнал](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/46253430000/job/141316613709) |
| DIRECT №13 | dbf71bb | Коммит исправил рассогласование маркеров в Python. Общая переменная используется для команды и ожидаемой строки. Тест загружал Shell.efi с FAT целого виртуального диска 0:0 и завершал виртуальную машину из Shell. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/46292538298) |
| DIRECT №14 | 1be6251 | Два EFI-приложения на FAT32-разделе GPT. Проба реально открывает том LoadedImage и читает файл по стандартному пути; оба приложения возвращают EFI_SUCCESS в StartImage. Выпущен отдельный архив microSD. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/47178384381) |
| DIRECT №15 | 211ac29 | Добавлены фиксированные резервы VD в DTB U-Boot, контроль карты перед LoadImage, отдельные QEMU-конфигурации ACPI и FDT. [Сборка](https://github.com/danilafilippkin092-debug/upgraded-memory/actions/runs/47180476528) |

## Испытание загрузчика владельца

`BOOTAA64.EFI` имеет размер 1789800 байт, PE32+ AA64, EFI Application. В ресурсе версии записано 10.0.22621.1. SHA-256 файла — `d4956d3093f59da855d7ff8a663265c15905c098f30a7e8bbb29320a6f85bc58`. Встроенный Authenticode digest совпал с вычисленным osslsigncode. Доверие цепочке локальным хранилищем сертификатов не подтверждено. BCD размером 16384 байта имеет SHA-256 `d231a1c6faab1e47e1df9be28cb64f07bfb283cd7b33b85389a8387e58b9b052`.

Локальный стенд использовал QEMU 10.0.13, virt/GICv3, Cortex-A72, 2 ГиБ RAM и один виртуальный диск только для чтения. U-Boot 2026.10 собран из архива, проверенного по SHA-256 донора. Таблицы ACPI виртуальной машины взяты из QEMU fw_cfg. Вариант с GOP использовал bochs-display.

| Прошивка QEMU | Содержимое ESP | Что наблюдалось |
|---|---|---|
| U-Boot DIRECT, FDT, без PCI-видео и отдельно с PCI-видео | EFI | LoadImage успешен; после входа в StartImage сам загрузчик напечатал BlInitializeLibrary failed 0xc0000225. |
| U-Boot DIRECT, ACPI из QEMU, без PCI-видео и отдельно с PCI-видео | EFI | Появился Windows Boot Manager. Указаны отсутствующий файл EFI/Microsoft/Boot/BCD и статус 0xc000000f. |
| U-Boot DIRECT, ACPI из QEMU | EFI и BCD владельца | После ошибки отсутствующего носителя клавиша Enter открыла меню выбора ОС. Автотест прочитал строки Choose an operating system и Windows Setup. |
| EDK2 AAVMF | EFI и BCD владельца | Появилось такое же меню. Сохранён снимок кадрового буфера. |

В BCD указаны `\boot\boot.sdi`, `\sources\boot.wim` и `\windows\system32\boot\winload.efi`. Два предоставленных файла позволяют проверить загрузчик и его меню. Загрузка среды установщика требует ещё как минимум содержимого ramdisk. Тесты доступны в `tools/test_direct_windows_qemu.py` для локального GPT-образа с FAT ESP в первом разделе и `tools/test_direct_efi_qemu.py` для свободно распространяемых EFI-приложений CI. Файлы владельца в репозиторий не включены.

## Платформа и драйверы

| Компонент | Проверка и оставшаяся работа |
|---|---|
| UEFI | DIRECT использует U-Boot донора youzjuzi/dby-w09-uboot в коммите 61eb9fb. EDK2 stable202508 используется для компиляции пробы и UEFI Shell. Aloha KonaPkg на main использует другую реализацию UEFI, заимствованные DXE и другую карту. Успешный FD свидетельствует о компиляции именно Aloha. [Донор](https://github.com/youzjuzi/dby-w09-uboot/tree/61eb9fb3991b46c1ca9e4c1ea4c8a35d3945fa66) |
| ACPI | Для явно выбранного режима на плате формируются RSDP/XSDT/FADT/MADT/GTDT/DSDT/PPTT. RSDP и указатели пересчитываются при размещении в EFI ACPI Reclaim Memory. PPTT описывает один SoC и кластеры 4+3+1 по phandle в /cpus/cpu-map трёх заводских DTB. Кэши и периферийные устройства в PPTT не добавлялись. После резервирования памяти ACPI-режим оставляет для ОС таблицу ACPI; базовый режим передаёт FDT. Успех QEMU с его ACPI ещё требует проверки таблиц Huawei на устройстве. |
| Память | У закреплённого донора внутренний sd-read.dts описывал в reserved-memory только command-db. В прошедшем staging DTB проверены 22 неперекрывающихся постраничных резерва из fdt_reserved профиля VD, включая framebuffer и защитную память. Перед LoadImage добавлена проверка EFI memory map на пересечение с объявленными диапазонами. Снимки Linux kernel code/data из /proc/iomem не перенесены в постоянные аппаратные резервы. Полноту списка для текущего экземпляра планшета нужно сверить с его runtime DTB. |
| IORT | Офлайн-кандидат описывает два SMMUv2 с MMIO 0x15000000/0x100000 и 0x03da0000/0x10000. У каждого по два глобальных IRQ, а также 96 и 8 контекстных IRQ соответственно. Все SPI, их порядок, полярность и родитель GIC проверены по трём исходным DTB архивного boot. Проверка намеренно изменённого IRQ отклонена. В IORT пока отсутствуют привязки DMA-устройств Windows. Таблица остаётся вне XSDT. Для повторения: `python3 tools/build_v88_iort.py --out /tmp/iort --verify-dtb path/to/kona.dtb`; нужен fdtget. |
| UFS | В трёх базовых DTB Huawei контроллер 0x01d84000 имеет окно 0x3000 и SPI 265 (GSIV 297). У PHY окно 0xe00; в контрольном DT донора оно 0x1000. Статус UFS в базовых деревьях disabled; фактическое состояние определяет overlay. Явного свойства iommus у этого UFS-узла нет. В DT U-Boot донора указаны SID 0xe0 и 0x4e0. Общий Renegade SM8250 ASL передаёт QCOM24A5, окно 0x1c000, IRQ 297 и _STA=0. Одного совпадающего IRQ недостаточно для включения драйвера. В WinPE требуется собственное обнаружение внутренней UFS и проверка её идентичности. [Renegade UFS ASL](https://github.com/edk2-porting/edk2-msm/blob/master/Silicon/Qualcomm/sm8250/AcpiTables/ufs.asl) |
| microSD | На Huawei SDHC2 — 0x08804000/0x1000, SPI 204 и 222. В QEMU протестированы GPT, FAT, DeviceHandle, обратное открытие файла и чтение BCD. В QEMU использовался VirtIO. На плате отдельно нужны передача DMA, дальнейшее чтение большого WIM и доступ из Windows после ExitBootServices. |
| USB | В дереве Huawei DWC3 расположен по 0x0a600000, дочернее ядро имеет окно 0xd93c, SPI 133. Донорская конфигурация отключает CONFIG_USB; питание и смена роли Type-C и работа USB в Windows не проверены. |
| Экран | Донор использует унаследованный framebuffer 0x9c000000, 1600×2560, stride 6400. Исходный FDT донора снят с HarmonyOS 4.2.0.213. Владелец сообщил о работе GOP на ранее запущенном UEFI. Новая проба выводит фактическое состояние GOP. Панель, подсветка и графический драйвер Windows требуют отдельных испытаний. |
| Драйверы Windows | В просмотренном дереве edk2-porting/WOA-Drivers есть семейства MSM8998, SDM845 и AnySoC. В Qualcomm-Reference-Drivers есть пакеты других SoC и устройств, включая 8180. Подходящий загрузочный INF/CAT/SYS для UFS этого DBY-W09 и совпадение требований к ACPI пока не подтверждены. [Renegade](https://github.com/edk2-porting/WOA-Drivers/tree/main/components) · [Qualcomm Reference Drivers](https://github.com/WOA-Project/Qualcomm-Reference-Drivers) |

Источником для независимой проверки CPU/IRQ были три базовых DTB внутри архивного boot размером 96 МиБ: SHA-256 DTB `ff26ac411c2d92bbaa933f2da51c59e25f19781bddccf28077d35742116d7212`, `f68530fd03a8dce476542494a9b68f69d20e153788525d8e72854e29d01e4de1`, `4e28a8b47ac28fd1b3d4c6f69f405153728f6589b57a6767a38435f01290cf0b`. Хэш полного boot указан в инструкции восстановления. Связь этих образов с текущей прошивкой владельца нужно подтвердить по его устройству. [Архивный проект](https://github.com/danilafilippkin092-debug/Gpt6astra/tree/3e07a37d3736bd1996e4ed03df0086b2eb1efe99)
