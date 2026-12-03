import contextlib
import ctypes
import io
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, call, patch


MODULE_PATH = Path(__file__).resolve().parents[1] / 'src' / 'intel_jtag_uart' / 'intel_jtag_uart.py'
PLATFORMS = {
    'Linux': ('libjtag_client.so', 'libjtag_atlantic.so', 'linux64'),
    'Windows': ('jtag_client.dll', 'jtag_atlantic.dll', 'bin64'),
}


def make_library():
    library = MagicMock()
    symbols = {}

    def get_symbol(name):
        if name not in symbols:
            symbols[name] = MagicMock(name=name)
        return symbols[name]

    library.__getitem__.side_effect = get_symbol
    return library


class LibraryErrorsTests(unittest.TestCase):
    def setUp(self):
        self.client = make_library()
        self.atlantic = make_library()

    def library_for(self, path):
        return self.client if 'client' in os.path.basename(path) else self.atlantic

    def paths_for(self, system, filename, root='/quartus'):
        paths = [str(MODULE_PATH.parent / filename), os.path.join('.', filename), filename]
        if root:
            paths.append(os.path.join(root, PLATFORMS[system][2], filename))
        return paths

    def load_module(self, system, loader, root='/quartus'):
        environment = {} if root is None else {'QUARTUS_ROOTDIR': root}
        with patch('platform.uname', return_value=SimpleNamespace(system=system)), \
                patch.dict(os.environ, environment, clear=True), \
                patch('ctypes.CDLL', loader):
            return runpy.run_path(str(MODULE_PATH))

    def test_supported_platforms_load_and_configure_each_symbol(self):
        for system, (client_name, atlantic_name, bin_dir) in PLATFORMS.items():
            with self.subTest(system=system):
                loader = MagicMock(side_effect=lambda path, mode: self.library_for(path))
                module = self.load_module(system, loader, root=None)
                self.assertEqual(module['system'], system)
                self.assertEqual(module['bin_dir'], bin_dir)
                self.assertIs(module['libjtag_client'], self.client)
                self.assertIs(module['libjtag_atlantic'], self.atlantic)
                self.assertEqual(loader.call_args_list, [
                    call(self.paths_for(system, client_name)[0], mode=ctypes.RTLD_GLOBAL),
                    call(self.paths_for(system, atlantic_name)[0], mode=ctypes.RTLD_GLOBAL),
                ])
                table = module['intel_jtag_uart'].function_table
                pointers = []
                for entry in table.values():
                    pointer = entry['ptr']
                    pointers.append(pointer)
                    self.assertIs(pointer, self.atlantic[entry[system]])
                    self.assertEqual(pointer.argtypes, entry['argtypes'])
                    self.assertEqual(pointer.restype, entry['restype'])
                self.assertEqual(len(set(map(id, pointers))), len(table))

    def test_unsupported_platform_fails_before_loading(self):
        for system in ('Darwin', 'FreeBSD'):
            with self.subTest(system=system):
                loader = MagicMock()
                with self.assertRaises(OSError) as raised:
                    self.load_module(system, loader)
                self.assertIn(system, str(raised.exception))
                self.assertIn('only Linux and Windows are supported', str(raised.exception))
                loader.assert_not_called()

    def test_each_fallback_succeeds_in_search_order(self):
        for system, (client_name, atlantic_name, _) in PLATFORMS.items():
            for success_index in (1, 2, 3):
                with self.subTest(system=system, success_index=success_index):
                    paths = {
                        name: self.paths_for(system, name)
                        for name in (client_name, atlantic_name)
                    }

                    def load(path, mode):
                        name = os.path.basename(path)
                        if path != paths[name][success_index]:
                            raise OSError('not found: ' + path)
                        return self.library_for(path)

                    loader = MagicMock(side_effect=load)
                    module = self.load_module(system, loader)
                    self.assertIs(module['libjtag_client'], self.client)
                    self.assertIs(module['libjtag_atlantic'], self.atlantic)
                    self.assertEqual(loader.call_args_list, [
                        call(path, mode=ctypes.RTLD_GLOBAL)
                        for name in (client_name, atlantic_name)
                        for path in paths[name][:success_index + 1]
                    ])

    def test_all_lookup_failures_raise_informative_chained_oserror(self):
        for system, (client_name, atlantic_name, _) in PLATFORMS.items():
            for failed_name in (client_name, atlantic_name):
                with self.subTest(system=system, failed_name=failed_name):
                    failures = []

                    def load(path, mode):
                        if os.path.basename(path) != failed_name:
                            return self.library_for(path)
                        error = OSError('cannot load: ' + path)
                        failures.append(error)
                        raise error

                    loader = MagicMock(side_effect=load)
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output), self.assertRaises(OSError) as raised:
                        self.load_module(system, loader)
                    message = str(raised.exception)
                    self.assertIn(failed_name, message)
                    self.assertIn(system, message)
                    expected_paths = self.paths_for(system, failed_name)
                    for path in expected_paths:
                        self.assertIn(repr(path), message)
                    self.assertIs(raised.exception.__cause__, failures[-1])
                    self.assertIn(str(failures[-1]), message)
                    self.assertEqual(output.getvalue(), '')
                    expected_calls = []
                    if failed_name == atlantic_name:
                        expected_calls.append(call(
                            self.paths_for(system, client_name)[0], mode=ctypes.RTLD_GLOBAL))
                    expected_calls.extend(call(path, mode=ctypes.RTLD_GLOBAL) for path in expected_paths)
                    self.assertEqual(loader.call_args_list, expected_calls)

    def test_unset_or_empty_quartus_root_preserves_the_load_failure(self):
        for root in (None, ''):
            with self.subTest(root=root):
                failure = OSError('library is missing')
                loader = MagicMock(side_effect=failure)
                with self.assertRaises(OSError) as raised:
                    self.load_module('Linux', loader, root=root)
                self.assertIn('QUARTUS_ROOTDIR is not set or is empty', str(raised.exception))
                self.assertIs(raised.exception.__cause__, failure)
                self.assertEqual(loader.call_args_list, [
                    call(path, mode=ctypes.RTLD_GLOBAL)
                    for path in self.paths_for('Linux', 'libjtag_client.so', root=root)
                ])

    def test_non_load_errors_are_not_hidden_by_fallbacks(self):
        failure = TypeError('invalid loader call')
        loader = MagicMock(side_effect=failure)
        with self.assertRaises(TypeError) as raised:
            self.load_module('Linux', loader)
        self.assertIs(raised.exception, failure)
        self.assertEqual(loader.call_count, 1)


if __name__ == '__main__':
    unittest.main()
