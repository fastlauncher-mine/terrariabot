import unittest

from terrariabot.protocol import packet, read_7bit_int, read_string, write_7bit_int, write_string


class ProtocolTests(unittest.TestCase):
    def test_string_round_trip_ascii_and_unicode(self):
        for value in ("Terraria279", "Бот"):
            raw = write_string(value)
            decoded, end = read_string(raw)
            self.assertEqual(decoded, value)
            self.assertEqual(end, len(raw))

    def test_7bit_integer_round_trip(self):
        for value in (0, 1, 127, 128, 255, 16384, 2**28):
            raw = write_7bit_int(value)
            decoded, end = read_7bit_int(raw)
            self.assertEqual(decoded, value)
            self.assertEqual(end, len(raw))

    def test_packet_header_contains_total_length(self):
        raw = packet(6)
        self.assertEqual(raw, b"\x03\x00\x06")


if __name__ == "__main__":
    unittest.main()
