import unittest
from argparse import Namespace

import read_mettler_weight as reader


class FakeSerial:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.written = bytearray()
        self.flushed = False

    def read(self, size):
        if not self.chunks:
            return b""
        return self.chunks.pop(0)

    def write(self, payload):
        self.written.extend(payload)

    def flush(self):
        self.flushed = True


class ParseWeightTests(unittest.TestCase):
    def test_parse_stable_sics_weight(self):
        self.assertEqual(reader.parse_weight("S S     12.34 g"), ("12.34", "g", "S S"))

    def test_parse_comma_decimal_and_last_value(self):
        self.assertEqual(reader.parse_weight("ID 7 S S  1,25 g"), ("1.25", "g", "ID 7"))

    def test_parse_returns_none_without_weight(self):
        self.assertIsNone(reader.parse_weight("ES"))


class SerialLineTests(unittest.TestCase):
    def test_read_line_returns_complete_line_on_cr(self):
        scale = FakeSerial([b"S", b" ", b"S", b" ", b"1", b".", b"2", b"3", b" ", b"g", b"\r"])
        buffer = bytearray()

        line = None
        while line is None:
            line = reader.read_line(scale, buffer)

        self.assertEqual(line, "S S 1.23 g")
        self.assertEqual(buffer, bytearray())

    def test_read_line_ignores_empty_newlines(self):
        scale = FakeSerial([b"\r", b"S", b" ", b"S", b" ", b"5", b" ", b"g", b"\n"])
        buffer = bytearray()

        self.assertIsNone(reader.read_line(scale, buffer))
        line = None
        while line is None:
            line = reader.read_line(scale, buffer)

        self.assertEqual(line, "S S 5 g")

    def test_write_command_adds_configured_line_ending(self):
        scale = FakeSerial([])

        reader.write_command(scale, " SI ", "crlf")

        self.assertEqual(scale.written, b"SI\r\n")
        self.assertTrue(scale.flushed)


class DiagnosticHintTests(unittest.TestCase):
    def test_poll_hint_points_to_host_and_listen_mode(self):
        args = Namespace(
            baud=4800,
            bytesize=8,
            parity="N",
            stopbits=1,
            handshake="xonxoff",
            eol="crlf",
            mode="poll",
            command="SI",
        )

        hint = reader.no_data_hint(args)

        self.assertIn("HOST + MT-SICS", hint)
        self.assertIn("listen mode", hint)

    def test_listen_hint_points_to_print_key(self):
        args = Namespace(
            baud=4800,
            bytesize=8,
            parity="N",
            stopbits=1,
            handshake="xonxoff",
            eol="crlf",
            mode="listen",
            command="SI",
        )

        hint = reader.no_data_hint(args)

        self.assertIn("Print / Function", hint)
        self.assertIn("SND.STB", hint)


if __name__ == "__main__":
    unittest.main()
