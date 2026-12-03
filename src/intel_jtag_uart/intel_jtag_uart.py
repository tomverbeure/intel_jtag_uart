#! /usr/bin/env python3

import platform
import ctypes, ctypes.util
import os.path

from ctypes import POINTER

system = platform.uname().system
if system == "Windows":
    libjtag_client_filename   = 'jtag_client.dll'
    libjtag_atlantic_filename = 'jtag_atlantic.dll'
    bin_dir                   = 'bin64'
elif system == "Linux":
    libjtag_client_filename   = 'libjtag_client.so'
    libjtag_atlantic_filename = 'libjtag_atlantic.so'
    bin_dir                   = 'linux64'
else:
    raise OSError("Unsupported platform {!r}; only Linux and Windows are supported".format(system))

def load_shared_library(lib_filename):
    """Load a library from the module directory, cwd, OS search, or Quartus.

    Raise OSError with the searched paths, configuration guidance, and the
    original load failure as its cause when no location succeeds.
    """
    paths = [
        os.path.join(os.path.dirname(os.path.realpath(__file__)), lib_filename),
        os.path.join('.', lib_filename),
        lib_filename,
    ]
    quartus_rootdir = os.environ.get('QUARTUS_ROOTDIR')
    if quartus_rootdir:
        paths.append(os.path.join(quartus_rootdir, bin_dir, lib_filename))

    for path in paths:
        try:
            # Export libjtag_client symbols so libjtag_atlantic can find them.
            return ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
        except OSError as error:
            last_error = error

    message = "Unable to load {!r} on {}. Searched: {}.".format(
        lib_filename, system, ', '.join(repr(path) for path in paths))
    if not quartus_rootdir:
        message += " QUARTUS_ROOTDIR is not set or is empty; set it to the Quartus installation directory."
    message += " Last load error: {}".format(last_error)
    raise OSError(message) from last_error

libjtag_client   = load_shared_library(libjtag_client_filename)
libjtag_atlantic = load_shared_library(libjtag_atlantic_filename)

class intel_jtag_uart:

    # The error strings below were copied from following MIT-licensed file:
    # https://github.com/thotypous/alterajtaguart/blob/master/software/jtag_atlantic.h
    ERROR_MSGS = [
        "No error",
        "Unable to connect to local JTAG server",
        "More than one cable available, provide more specific cable name",
        "Cable not available",
        "Selected cable is not plugged",
        "JTAG not connected to board, or board powered down",
        "Another program is already using the UART",
        "More than one UART available, specify device/instance",
        "No UART matching the specified device/instance",
        "Selected UART is not compatible with this version of the library"
    ]

    function_table = {
        'jtagatlantic_open'             : { 
            'Linux'         : '_Z17jtagatlantic_openPKciiS0_',
            'Windows'       : '?jtagatlantic_open@@YAPEAUJTAGATLANTIC@@PEBDHH0@Z',
            'argtypes'      : [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p],
            'restype'       : ctypes.c_void_p,
        },
        'jtagatlantic_read'             : { 
            'Linux'         : '_Z17jtagatlantic_readP12JTAGATLANTICPcj',
            'Windows'       : '?jtagatlantic_read@@YAHPEAUJTAGATLANTIC@@PEADI@Z',
            'argtypes'      : [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint],
            'restype'       : ctypes.c_int
        },
        'jtagatlantic_close'            : { 
            'Linux'         : '_Z18jtagatlantic_closeP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_close@@YAXPEAUJTAGATLANTIC@@@Z',
            'argtypes'      :  [ctypes.c_void_p],
            'restype'       :  None
        },
        'jtagatlantic_flush'            : { 
            'Linux'         : '_Z18jtagatlantic_flushP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_flush@@YAHPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       :  None
        },
        'jtagatlantic_write'            : { 
            'Linux'         : '_Z18jtagatlantic_writeP12JTAGATLANTICPKcj',
            'Windows'       : '?jtagatlantic_write@@YAHPEAUJTAGATLANTIC@@PEBDI@Z',
            'argtypes'      : [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint],
            'restype'       : ctypes.c_int
        },
        'jtagatlantic_get_info'         : { 
            'Linux'         : '_Z21jtagatlantic_get_infoP12JTAGATLANTICPPKcPiS4_',
            'Windows'       : '?jtagatlantic_get_info@@YAXPEAUJTAGATLANTIC@@PEAPEBDPEAH2@Z',
            'argtypes'      : [ ctypes.c_void_p, POINTER(ctypes.c_char_p), POINTER(ctypes.c_int), POINTER(ctypes.c_int) ],
            'restype'       : None,
        },
        'jtagatlantic_get_error'        : { 
            'Linux'         : '_Z22jtagatlantic_get_errorPPKc',
            'Windows'       : '?jtagatlantic_get_error@@YA?AW4JATL_ERROR@@PEAPEBD@Z',
            'argtypes'      : [POINTER(ctypes.c_char_p)], 
            'restype'       : ctypes.c_int,
        },
        'jtagatlantic_wait_open'        : { 
            'Linux'         : '_Z22jtagatlantic_wait_openP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_wait_open@@YAHPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       : ctypes.c_int,
        },
        'jtagatlantic_scan_thread'      : { 
            'Linux'         : '_Z24jtagatlantic_scan_threadP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_scan_thread@@YAXPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       : ctypes.c_int,
        },
        'jtagatlantic_cable_warning'    : { 
            'Linux'         : '_Z26jtagatlantic_cable_warningP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_cable_warning@@YAHPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       : ctypes.c_int,
        },
        'jtagatlantic_is_setup_done'    : { 
            'Linux'         : '_Z26jtagatlantic_is_setup_doneP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_is_setup_done@@YA_NPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       : ctypes.c_int,
        },
        'jtagatlantic_bytes_available'  : { 
            'Linux'         : '_Z28jtagatlantic_bytes_availableP12JTAGATLANTIC',
            'Windows'       : '?jtagatlantic_bytes_available@@YAHPEAUJTAGATLANTIC@@@Z',
            'argtypes'      : [ctypes.c_void_p],
            'restype'       : ctypes.c_int,
        },
    }

    @classmethod
    def setup_functions(cls):

        for (func_name, func_info) in cls.function_table.items():
            if 'argtypes' not in func_info: 
                continue

            if 'restype' not in func_info: 
                continue

            func_ptr            = libjtag_atlantic[func_info[system]]
            func_ptr.argtypes   = func_info['argtypes']
            func_ptr.restype    = func_info['restype']
            func_info['ptr']    = func_ptr

    def __init__(self, cable_name = None, device_nr = -1, instance_nr = -1):
        """Open a connection to a JTAG UART.

        cable_name:   name of the JTAG cable that is used to control the FPGA with the JTAG UART.
                      When there is only 1 cable, this argument can be omitted.
        device_nr:    number of the device that is connected to the JTAG cable.
                      When there is only 1 device, this argument can be omitted.
        instance_nr:  number of the JTAG UART instance that is embedded in the device.
                      When there is only 1 JTAG UART in the device, this argument can be omitted.

        When a link can't be opened, this method throws an exception.
        """

        self.exe_name   = None

        if cable_name is None:
            cable_name_b    = None
        elif type(cable_name) == str:
            cable_name_b    = bytes(cable_name, 'utf-8')
        elif type(cable_name) == bytes:
            cable_name_b    = cable_name
        else:
            raise Exception

        self.handle = self.open(cable_name_b, device_nr, instance_nr, self.exe_name)
        if self.handle is None:
            err_str = self.get_error_msg()
            raise Exception(err_str)

    def open(self, cable_name, device_nr, instance_nr, exe_name):
        """Open a connection with the JTAG UART.

        This function is called by __init__(). Under normal circumstanced, 
        there is no need to call it.
        """

        handle = intel_jtag_uart.function_table['jtagatlantic_open']['ptr'](
                        ctypes.c_char_p(cable_name), 
                        ctypes.c_int(device_nr), 
                        ctypes.c_int(instance_nr), 
                        ctypes.c_char_p(exe_name)
                        )

        return handle

    def _require_handle(self):
        if not self.handle:
            raise RuntimeError("JTAG UART connection is closed")
        return self.handle

    def close(self):
        """Invalidate the handle and close the connection only once.

        Repeated calls have no effect, even if the native close raised an exception.
        """

        handle = self.handle
        self.handle = None
        if handle:
            intel_jtag_uart.function_table['jtagatlantic_close']['ptr'](handle)

    def get_error_nr(self):
        """Get the integer value of the last error.
        
        The error code:
        -1 Unable to connect to local JTAG server.
        -2 More than one cable available, provide more specific cable name.
        -3 Cable not available
        -4 Selected cable is not plugged.
        -5 JTAG not connected to board, or board powered down.
        -6 Another program (progname) is already using the UART.
        -7 More than one UART available, specify device/instance.
        -8 No UART matching the specified device/instance.
        -9 Selected UART is not compatible with this version of the library.
        """

        other_info = ctypes.c_char_p()
        err = intel_jtag_uart.function_table['jtagatlantic_get_error']['ptr'](ctypes.byref(other_info))

        return err

    def get_error_msg(self):
        """Return the string of the last error."""

        err = self.get_error_nr()
        if err >= -9 and err <= 0:
            return intel_jtag_uart.ERROR_MSGS[-err]

        return None

    def get_info(self):
        """Return information of the JTAG UART connection.
        
        Returns a list with:
        * cable name
        * device number
        * instance number

        Raises RuntimeError when the connection is closed.
        """

        cable_name  = ctypes.c_char_p()
        device_nr   = ctypes.c_int()
        instance_nr = ctypes.c_int()

        intel_jtag_uart.function_table['jtagatlantic_get_info']['ptr'](
                            self._require_handle(),
                            ctypes.byref(cable_name),
                            ctypes.byref(device_nr),
                            ctypes.byref(instance_nr)
                        )

        return [cable_name.value.decode("utf-8"), device_nr.value, instance_nr.value ]

    def write(self, data_bytes, flush = True):
        """Write the contents of a given bytes() object to the JTAG UART.

        Arguments: 
        data_bytes : a Python bytes object
        flush      : when True, immediately transmit the data to the JTAG UART. (default = True)

        Returns the number of bytes accepted, which may be less than len(data_bytes).
        Callers must retry the remaining bytes after a short write. A return value
        of zero means no progress was made. This method does not retry writes.

        Raises an exception when the connection with the JTAG UART is broken.
        Raises RuntimeError when the connection is closed.
        """

        bytes_written = intel_jtag_uart.function_table['jtagatlantic_write']['ptr'](
                            self._require_handle(),
                            ctypes.c_char_p(data_bytes),
                            ctypes.c_uint(len(data_bytes))
                        )

        if bytes_written == -1:
            raise Exception("Connection broken")

        if flush:
            self.flush()

        return bytes_written

    def read(self):
        """Read from the JTAG UART.

        Returns only the bytes actually read, or b'' when no data is available.

        Raises an exception when the connection with the JTAG UART is broken.
        Raises RuntimeError when the connection is closed.
        """
        buf_len = self.bytes_available()
        if buf_len < 0:
            raise Exception("Connection broken")
        if buf_len == 0:
            return b''

        buf = ctypes.create_string_buffer(buf_len)
        bytes_read = intel_jtag_uart.function_table['jtagatlantic_read']['ptr'](
                            self.handle,
                            buf,
                            ctypes.c_uint(buf_len)
                        )

        if bytes_read == -1:
            raise Exception("Connection broken")

        return buf.raw[:bytes_read]

    def flush(self):
        """Send all data queued up by write() to the JTAG UART.

        Raises RuntimeError when the connection is closed.
        """
        intel_jtag_uart.function_table['jtagatlantic_flush']['ptr'](
                            self._require_handle()
                        )

    def bytes_available(self):
        """Number of bytes fetched from the JTAG UART and waiting to be read.

        Raises RuntimeError when the connection is closed.
        """
        nr_bytes = intel_jtag_uart.function_table['jtagatlantic_bytes_available']['ptr'](
                            self._require_handle()
                        )
        return nr_bytes

    def cable_warning(self):
        """Check if the given JTAG cable supports JTAG UART transfers.

        Raises RuntimeError when the connection is closed.
        """
        status = intel_jtag_uart.function_table['jtagatlantic_cable_warning']['ptr'](
                            self._require_handle()
                        )
        return status != 0

    def is_setup_done(self):
        """Check if JTAG UART setup is complete.

        When transactions with the JTAG UART are requested before the setup is complete,
        the transactions will be stalled until ready.

        In most circumstances, calling this function is not needed.

        Raises RuntimeError when the connection is closed.
        """
        status = intel_jtag_uart.function_table['jtagatlantic_is_setup_done']['ptr'](
                            self._require_handle()
                        )
        return status != 0

    def wait_open(self):
        """Unknown functionality. Included for completeness.

        Raises RuntimeError when the connection is closed.
        """
        status = intel_jtag_uart.function_table['jtagatlantic_wait_open']['ptr'](
                            self._require_handle()
                        )
        return status

    def scan_thread(self):
        """Unknown functionality. Included for completeness.

        Raises RuntimeError when the connection is closed.
        """
        status = intel_jtag_uart.function_table['jtagatlantic_scan_thread']['ptr'](
                            self._require_handle()
                        )
        return status

intel_jtag_uart.setup_functions()

