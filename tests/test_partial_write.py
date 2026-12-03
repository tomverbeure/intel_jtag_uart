import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "intel_jtag_uart"
    / "intel_jtag_uart.py"
)


class PartialWriteTests(unittest.TestCase):
    def setUp(self):
        library = MagicMock()
        library.__getitem__.side_effect = lambda symbol: Mock(name=symbol)
        with patch("platform.uname", return_value=SimpleNamespace(system="Linux")):
            with patch("ctypes.CDLL", return_value=library):
                module = runpy.run_path(str(MODULE_PATH))

        uart_class = module["intel_jtag_uart"]
        self.uart = uart_class.__new__(uart_class)
        self.uart.handle = 123
        self.native_write = uart_class.function_table["jtagatlantic_write"]["ptr"]
        self.native_flush = uart_class.function_table["jtagatlantic_flush"]["ptr"]

    def assert_single_write(self, data):
        self.native_write.assert_called_once()
        handle, buffer, length = self.native_write.call_args[0]
        self.assertEqual(handle, self.uart.handle)
        self.assertEqual(buffer.value, data)
        self.assertEqual(length.value, len(data))

    def test_short_write_returns_count_without_retrying(self):
        self.native_write.return_value = 2

        self.assertEqual(self.uart.write(b"abcdef"), 2)

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_called_once_with(self.uart.handle)

    def test_full_write_returns_count(self):
        self.native_write.return_value = 6

        self.assertEqual(self.uart.write(b"abcdef"), 6)

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_called_once_with(self.uart.handle)

    def test_zero_write_returns_zero_without_retrying(self):
        self.native_write.return_value = 0

        self.assertEqual(self.uart.write(b"abcdef"), 0)

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_called_once_with(self.uart.handle)

    def test_error_raises_without_flushing(self):
        self.native_write.return_value = -1

        with self.assertRaisesRegex(Exception, "^Connection broken$"):
            self.uart.write(b"abcdef")

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_not_called()

    def test_flush_false_does_not_flush(self):
        self.native_write.return_value = 2

        self.assertEqual(self.uart.write(b"abcdef", flush=False), 2)

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_not_called()

    def test_flush_true_flushes(self):
        self.native_write.return_value = 2

        self.assertEqual(self.uart.write(b"abcdef", flush=True), 2)

        self.assert_single_write(b"abcdef")
        self.native_flush.assert_called_once_with(self.uart.handle)


if __name__ == "__main__":
    unittest.main()
