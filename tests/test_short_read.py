import ctypes
import runpy
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "intel_jtag_uart"
    / "intel_jtag_uart.py"
)


class ShortReadTests(unittest.TestCase):
    def setUp(self):
        native_functions = defaultdict(MagicMock)
        library = MagicMock()
        library.__getitem__.side_effect = native_functions.__getitem__
        with patch("platform.uname", return_value=SimpleNamespace(system="Linux")):
            with patch("ctypes.CDLL", return_value=library):
                module = runpy.run_path(str(MODULE_PATH))

        uart_class = module["intel_jtag_uart"]
        self.uart = uart_class.__new__(uart_class)
        self.uart.handle = 1234
        self.available = uart_class.function_table["jtagatlantic_bytes_available"]["ptr"]
        self.native_read = uart_class.function_table["jtagatlantic_read"]["ptr"]

    def set_read_result(self, available, data):
        self.available.return_value = available

        def read(handle, buffer, length):
            self.assertEqual(handle, self.uart.handle)
            self.assertIsInstance(buffer, ctypes.Array)
            self.assertEqual(ctypes.sizeof(buffer), available)
            self.assertEqual(length.value, available)
            ctypes.memmove(buffer, data, len(data))
            return len(data)

        self.native_read.side_effect = read

    def test_short_read_returns_only_received_bytes(self):
        self.set_read_result(8, b"abc")

        self.assertEqual(self.uart.read(), b"abc")
        self.native_read.assert_called_once()

    def test_full_read_returns_entire_buffer(self):
        self.set_read_result(4, b"abcd")

        self.assertEqual(self.uart.read(), b"abcd")
        self.native_read.assert_called_once()

    def test_no_available_data_skips_allocation_and_native_read(self):
        self.available.return_value = 0

        with patch("ctypes.create_string_buffer") as allocate:
            self.assertEqual(self.uart.read(), b"")

        allocate.assert_not_called()
        self.native_read.assert_not_called()

    def test_zero_bytes_read_returns_empty_bytes(self):
        self.set_read_result(4, b"")

        self.assertEqual(self.uart.read(), b"")
        self.native_read.assert_called_once()

    def test_binary_read_preserves_embedded_nulls_and_high_bytes(self):
        data = b"\x00\xffa\x00\x80"
        self.set_read_result(9, data)

        self.assertEqual(self.uart.read(), data)
        self.native_read.assert_called_once()

    def test_native_read_error_preserves_connection_broken_exception(self):
        self.available.return_value = 4
        self.native_read.return_value = -1

        with self.assertRaisesRegex(Exception, "^Connection broken$"):
            self.uart.read()

        self.native_read.assert_called_once()

    def test_negative_availability_raises_before_allocation(self):
        for available in (-1, -2):
            with self.subTest(available=available):
                self.available.return_value = available
                with patch("ctypes.create_string_buffer") as allocate:
                    with self.assertRaisesRegex(Exception, "^Connection broken$"):
                        self.uart.read()

                allocate.assert_not_called()
                self.native_read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
