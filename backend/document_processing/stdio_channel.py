"""Keep native/Python diagnostics off the MCP wire, including at shutdown."""
import io
import os
import sys


def reserve_protocol_stdout():
    sys.stdout.flush()
    protocol_fd=os.dup(sys.stdout.fileno())
    # Keep fd 1 on stderr for the entire process lifetime. Inference libraries
    # can flush native buffers during finalization, after the SDK exits its
    # transport context; restoring fd 1 to the wire would corrupt that stream.
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno())
    sys.stdout=sys.stderr
    if sys.platform=='win32':
        import ctypes
        import msvcrt
        if not ctypes.windll.kernel32.SetStdHandle(
                ctypes.c_ulong(-11),ctypes.c_void_p(msvcrt.get_osfhandle(1))):
            raise ctypes.WinError()
    return io.TextIOWrapper(os.fdopen(protocol_fd,'wb',buffering=0),
                           encoding='utf-8',write_through=True)
