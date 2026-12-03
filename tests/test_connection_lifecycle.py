import ctypes
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "intel_jtag_uart"
    / "intel_jtag_uart.py"
)


class ConnectionLifecycleTests(unittest.TestCase):
    CONNECTION_OPERATIONS = (
        ("get_info", (), "jtagatlantic_get_info"),
        ("write", (b"hello", False), "jtagatlantic_write"),
        ("read", (), "jtagatlantic_read"),
        ("flush", (), "jtagatlantic_flush"),
        ("bytes_available", (), "jtagatlantic_bytes_available"),
        ("cable_warning", (), "jtagatlantic_cable_warning"),
        ("is_setup_done", (), "jtagatlantic_is_setup_done"),
        ("wait_open", (), "jtagatlantic_wait_open"),
        ("scan_thread", (), "jtagatlantic_scan_thread"),
    )

    def setUp(self):
        symbols = {}

        def get_symbol(name):
            if name not in symbols:
                symbols[name] = MagicMock(name=name, return_value=0)
            return symbols[name]

        library = MagicMock()
        library.__getitem__.side_effect = get_symbol
        with patch("platform.uname", return_value=SimpleNamespace(system="Linux")):
            with patch("ctypes.CDLL", return_value=library):
                module = runpy.run_path(str(MODULE_PATH))

        self.uart_class = module["intel_jtag_uart"]
        self.native = {
            name: entry["ptr"]
            for name, entry in self.uart_class.function_table.items()
        }
        self.uart = self.uart_class.__new__(self.uart_class)
        self.uart.handle = 1234

    def reset_native_calls(self):
        for function in self.native.values():
            function.reset_mock()

    def assert_no_native_calls(self):
        for name, function in self.native.items():
            with self.subTest(native_function=name):
                function.assert_not_called()

    def test_close_releases_handle_once_and_invalidates_before_native_call(self):
        def close(handle):
            self.assertEqual(handle, 1234)
            self.assertIsNone(self.uart.handle)

        self.native["jtagatlantic_close"].side_effect = close
        self.uart.close()
        self.uart.close()

        self.assertIsNone(self.uart.handle)
        self.native["jtagatlantic_close"].assert_called_once_with(1234)
        for name, function in self.native.items():
            if name != "jtagatlantic_close":
                function.assert_not_called()

    def test_close_does_not_reuse_handle_when_native_close_raises(self):
        self.native["jtagatlantic_close"].side_effect = RuntimeError("native failure")

        with self.assertRaisesRegex(RuntimeError, "native failure"):
            self.uart.close()
        self.uart.close()

        self.assertIsNone(self.uart.handle)
        self.native["jtagatlantic_close"].assert_called_once_with(1234)

    def test_every_connection_operation_rejects_closed_handle_without_native_calls(self):
        self.uart.close()
        self.reset_native_calls()

        for method, args, _ in self.CONNECTION_OPERATIONS:
            with self.subTest(method=method):
                with self.assertRaisesRegex(RuntimeError, "JTAG UART connection is closed"):
                    getattr(self.uart, method)(*args)
                self.assert_no_native_calls()

    def test_null_handles_are_closed_without_native_calls(self):
        for handle in (None, 0, ctypes.c_void_p()):
            with self.subTest(handle=handle):
                self.uart.handle = handle
                for method, args, _ in self.CONNECTION_OPERATIONS:
                    with self.subTest(method=method):
                        with self.assertRaisesRegex(RuntimeError, "connection is closed"):
                            getattr(self.uart, method)(*args)
                self.uart.close()
                self.assertIsNone(self.uart.handle)
                self.assert_no_native_calls()

    def test_connection_operations_forward_live_handle(self):
        def get_info(handle, cable_name, device_nr, instance_nr):
            ctypes.cast(cable_name, ctypes.POINTER(ctypes.c_char_p))[0] = b"cable"
            ctypes.cast(device_nr, ctypes.POINTER(ctypes.c_int))[0] = 1
            ctypes.cast(instance_nr, ctypes.POINTER(ctypes.c_int))[0] = 2

        self.native["jtagatlantic_get_info"].side_effect = get_info
        self.native["jtagatlantic_bytes_available"].return_value = 1
        self.native["jtagatlantic_read"].return_value = 0
        for method, args, native_name in self.CONNECTION_OPERATIONS:
            with self.subTest(method=method):
                self.reset_native_calls()
                getattr(self.uart, method)(*args)
                function = self.native[native_name]
                function.assert_called_once()
                self.assertEqual(function.call_args.args[0], 1234)
                self.assertEqual(self.uart.handle, 1234)

    def test_open_and_error_queries_do_not_require_existing_handle(self):
        self.uart.close()
        self.reset_native_calls()
        self.native["jtagatlantic_open"].return_value = 5678
        self.native["jtagatlantic_get_error"].return_value = -3

        self.assertEqual(self.uart.open(None, -1, -1, None), 5678)
        self.assertEqual(self.uart.get_error_nr(), -3)
        self.assertEqual(self.uart.get_error_msg(), "Cable not available")
        self.assertIsNone(self.uart.handle)
        self.native["jtagatlantic_open"].assert_called_once()
        self.assertEqual(self.native["jtagatlantic_get_error"].call_count, 2)
        for name, function in self.native.items():
            if name not in ("jtagatlantic_open", "jtagatlantic_get_error"):
                function.assert_not_called()


if __name__ == "__main__":
    unittest.main()
