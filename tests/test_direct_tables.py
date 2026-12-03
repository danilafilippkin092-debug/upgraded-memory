import json
import struct
import unittest

from tools.build_v86_acpi import pptt
from tools.direct_memory import COMMAND_DB, PROFILE, page_ranges


class DirectTablesTests(unittest.TestCase):
    def test_pptt_uses_madt_uids_and_vendor_cpu_map(self):
        data = pptt()
        self.assertEqual(data[:4], b"PPTT")
        self.assertEqual(len(data), int.from_bytes(data[4:8], "little"))
        self.assertEqual(sum(data) % 256, 0)
        nodes = {pos: struct.unpack_from("<BBHIIII", data, pos)
                 for pos in range(36, len(data), 20)}
        self.assertEqual(nodes[36], (0, 20, 0, 1, 0, 0, 0))
        clusters = {pos: [] for pos, node in nodes.items() if node[4] == 36}
        for node in nodes.values():
            if node[3] == 2:
                clusters[node[4]].append(node[5])
        self.assertEqual(list(clusters.values()), [[0, 1, 2, 3], [4, 5, 6], [7]])

    def test_dtb_reservations_cover_every_fixed_stock_range(self):
        profile = json.loads(PROFILE.read_text())
        ranges = page_ranges(profile)
        self.assertIn(COMMAND_DB, ranges)
        for start, end, label in profile["fdt_reserved"]:
            self.assertTrue(any(a <= int(start,16) and b >= int(end,16) for a,b in ranges), label)
        for start, end in ranges:
            self.assertEqual((start % 4096, end % 4096), (0, 0))
        self.assertTrue(all(a[1] <= b[0] for a,b in zip(ranges, ranges[1:])))
        self.assertIn((0xb0400000, 0xb0401000), ranges)
