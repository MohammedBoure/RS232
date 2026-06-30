import argparse
import ctypes
import os
import re
import sys
import time
from decimal import Decimal, InvalidOperation
from typing import Optional

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    list_ports = None


DEFAULT_PORT = "COM4"
DEFAULT_BAUD = 9600
DEFAULT_BYTESIZE = 8
DEFAULT_PARITY = "N"
DEFAULT_STOPBITS = "1"
DEFAULT_POLL = None
PROBE_COMMANDS = ("SI", "S", "I0", "@")

MTSICS_WEIGHT_RE = re.compile(
    r"^\s*S\s+(?P<stability>S|D|I|\?)\s+"
    r"(?P<sign>[+-])?\s*(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>mg|g|kg|ct|carat|oz|ozt|lb|dwt|gn)?\s*$",
    re.IGNORECASE,
)


class WindowsRawSerial:
    configured_by_program = False

    def __init__(self, port_name: str, timeout: float):
        if os.name != "nt":
            raise RuntimeError("--no-configure is only available on Windows.")

        self.handle = None
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._timeout_ms = max(1, int(timeout * 1000))
        self._open(port_name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    @property
    def in_waiting(self) -> int:
        return 0

    def _open(self, port_name: str) -> None:
        from ctypes import wintypes

        kernel32 = self._kernel32
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.SetCommTimeouts.restype = wintypes.BOOL

        path = port_name if port_name.startswith("\\\\.\\") else "\\\\.\\" + port_name
        handle = kernel32.CreateFileW(
            path,
            0xC0000000,  # GENERIC_READ | GENERIC_WRITE
            0,
            None,
            3,  # OPEN_EXISTING
            0,
            None,
        )
        if handle == ctypes.c_void_p(-1).value:
            self._raise_last_error(f"could not open {port_name}")

        self.handle = handle
        self._set_timeouts()
        self._escape_comm_function(3)  # SETRTS
        self._escape_comm_function(5)  # SETDTR

    def _set_timeouts(self) -> None:
        from ctypes import wintypes

        class COMMTIMEOUTS(ctypes.Structure):
            _fields_ = [
                ("ReadIntervalTimeout", wintypes.DWORD),
                ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
                ("ReadTotalTimeoutConstant", wintypes.DWORD),
                ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
                ("WriteTotalTimeoutConstant", wintypes.DWORD),
            ]

        timeouts = COMMTIMEOUTS(50, 0, self._timeout_ms, 0, self._timeout_ms)
        if not self._kernel32.SetCommTimeouts(self.handle, ctypes.byref(timeouts)):
            self._raise_last_error("could not set COM timeouts")

    def _escape_comm_function(self, code: int) -> None:
        from ctypes import wintypes

        self._kernel32.EscapeCommFunction.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel32.EscapeCommFunction.restype = wintypes.BOOL
        if not self._kernel32.EscapeCommFunction(self.handle, code):
            self._raise_last_error("could not set COM control line")

    def read(self, size: int = 1) -> bytes:
        from ctypes import wintypes

        buffer = ctypes.create_string_buffer(max(1, int(size)))
        bytes_read = wintypes.DWORD()
        self._kernel32.ReadFile.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        self._kernel32.ReadFile.restype = wintypes.BOOL

        ok = self._kernel32.ReadFile(
            self.handle,
            buffer,
            len(buffer),
            ctypes.byref(bytes_read),
            None,
        )
        if not ok:
            self._raise_last_error("could not read from COM port")

        return bytes(buffer.raw[: bytes_read.value])

    def write(self, data: bytes) -> int:
        from ctypes import wintypes

        if not data:
            return 0

        bytes_written = wintypes.DWORD()
        buffer = ctypes.create_string_buffer(data)
        self._kernel32.WriteFile.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        self._kernel32.WriteFile.restype = wintypes.BOOL

        ok = self._kernel32.WriteFile(
            self.handle,
            buffer,
            len(data),
            ctypes.byref(bytes_written),
            None,
        )
        if not ok:
            self._raise_last_error("could not write to COM port")

        return bytes_written.value

    def close(self) -> None:
        from ctypes import wintypes

        if self.handle is not None:
            self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            self._kernel32.CloseHandle(self.handle)
            self.handle = None

    def _raise_last_error(self, message: str) -> None:
        raise OSError(ctypes.get_last_error(), message)


def require_pyserial() -> bool:
    if serial is not None:
        return True

    print("pyserial is not installed. Install it with:")
    print("  py -m pip install pyserial")
    return False


def list_serial_ports() -> int:
    if not require_pyserial():
        return 1

    ports = list(list_ports.comports())
    if not ports:
        print("No serial ports found.")
        return 0

    for item in ports:
        print(f"{item.device}: {item.description}")
    return 0


def clean_text(raw: bytes, encoding: str) -> str:
    text = raw.decode(encoding, errors="backslashreplace")
    text = text.replace("\x02", "").replace("\x03", "")
    return "".join(ch for ch in text if ch.isprintable() or ch in " \t").strip()


def parse_weight(text: str) -> Optional[str]:
    if "\\x" in text:
        return None

    match = MTSICS_WEIGHT_RE.match(text)
    if not match:
        return None

    value = match.group("value").replace(",", ".")
    if match.group("sign") == "-":
        value = "-" + value

    try:
        weight = Decimal(value)
    except InvalidOperation:
        return None

    unit = (match.group("unit") or "").lower()
    stability = (match.group("stability") or "").upper()

    parts = [f"weight={format(weight, 'f')}"]
    if unit:
        parts.append(f"unit={unit}")
    if stability in {"S", "ST"}:
        parts.append("stable=yes")
    elif stability in {"D", "I", "?"}:
        parts.append("stable=no")
    parts.append(f"raw={ascii(text)}")
    return " | ".join(parts)


def describe_frame(raw: bytes, args: argparse.Namespace) -> str:
    text = clean_text(raw, args.encoding)
    seven_bit_text = clean_text(bytes(byte & 0x7F for byte in raw), args.encoding)
    parts = [
        "invalid-mt-sics",
        f"ascii={ascii(text)}",
        f"hex={raw.hex(' ')}",
    ]
    if seven_bit_text != text:
        parts.append(f"7bit={ascii(seven_bit_text)}")
    return " | ".join(parts)


def open_pyserial(args: argparse.Namespace):
    if not require_pyserial():
        raise RuntimeError("pyserial is not installed")

    bytesize_map = {
        7: serial.SEVENBITS,
        8: serial.EIGHTBITS,
    }
    parity_map = {
        "N": serial.PARITY_NONE,
        "E": serial.PARITY_EVEN,
        "O": serial.PARITY_ODD,
    }
    stopbits_map = {
        "1": serial.STOPBITS_ONE,
        "2": serial.STOPBITS_TWO,
    }

    port = serial.Serial()
    port.port = args.port
    port.baudrate = args.baud
    port.bytesize = bytesize_map[args.bytesize]
    port.parity = parity_map[args.parity]
    port.stopbits = stopbits_map[args.stopbits]
    port.timeout = args.timeout
    port.write_timeout = args.timeout
    port.rts = True
    port.dtr = True
    port.open()
    time.sleep(args.open_delay)
    return port


def open_port(args: argparse.Namespace):
    if args.no_configure:
        if args.verbose:
            print("Opening without configuring COM settings. Windows Device Manager settings will be used.")
        return WindowsRawSerial(args.port, args.timeout)

    try:
        return open_pyserial(args)
    except Exception as exc:
        if args.verbose:
            print(f"Could not configure {args.port} as {args.baud} {args.bytesize}{args.parity}{args.stopbits}: {exc}")
        if os.name == "nt":
            if args.verbose:
                print("Falling back to no-configure mode so the program can still listen for scale data.")
            return WindowsRawSerial(args.port, args.timeout)
        raise


def make_command(command: Optional[str], encoding: str, eol: str) -> Optional[bytes]:
    if not command:
        return None

    endings = {
        "crlf": b"\r\n",
        "cr": b"\r",
        "lf": b"\n",
        "none": b"",
    }
    return command.encode(encoding) + endings[eol]


def read_loop(args: argparse.Namespace) -> int:
    commands = [args.poll] if args.poll else []
    if args.probe:
        commands = list(PROBE_COMMANDS)

    eols = [args.eol]
    if args.probe:
        eols = ["crlf", "cr"]

    command_packets = [
        (command, eol, make_command(command, args.encoding, eol))
        for command in commands
        for eol in eols
    ]
    command_index = 0
    next_poll = 0.0
    buffer = bytearray()
    last_rx = None
    next_heartbeat = time.monotonic() + args.heartbeat

    try:
        if args.verbose:
            print(f"Opening {args.port} for Mettler Toledo MT-SICS: {args.baud} {args.bytesize}{args.parity}{args.stopbits}")
        with open_port(args) as port:
            if args.verbose:
                print("Connected. RTS=ON, DTR=ON. Press Ctrl+C to stop.")
            if args.verbose and args.no_configure:
                print("Note: no-configure mode uses the current Windows Device Manager COM settings.")
            if args.verbose and command_packets:
                if args.probe:
                    print("Probe mode: trying MT-SICS commands SI, S, I0, @ with CRLF and CR.")
                else:
                    print(f"Polling with MT-SICS command: {args.poll!r}, EOL={args.eol.upper()}")

            while True:
                now = time.monotonic()
                if command_packets and now >= next_poll:
                    command, eol, packet = command_packets[command_index]
                    port.write(packet)
                    if args.show_tx:
                        print(f"tx={command!r} eol={eol} hex={packet.hex(' ')}")
                    command_index = (command_index + 1) % len(command_packets)
                    next_poll = now + args.poll_interval

                waiting = getattr(port, "in_waiting", 0)
                chunk = port.read(waiting or 1)
                now = time.monotonic()

                if chunk:
                    last_rx = now
                    next_heartbeat = now + args.heartbeat
                    for byte in chunk:
                        if byte in (10, 13):
                            if buffer:
                                handle_frame(bytes(buffer), args)
                                buffer.clear()
                        else:
                            buffer.append(byte)
                    continue

                if buffer and last_rx and now - last_rx >= args.frame_idle:
                    handle_frame(bytes(buffer), args)
                    buffer.clear()
                    next_heartbeat = now + args.heartbeat
                elif args.heartbeat > 0 and now >= next_heartbeat:
                    print("waiting... no bytes received from scale")
                    next_heartbeat = now + args.heartbeat

    except KeyboardInterrupt:
        if args.verbose:
            print("\nProgram stopped by user.")
        return 0
    except Exception as exc:
        print(f"Serial error: {exc}", file=sys.stderr)
        return 1


def handle_frame(raw: bytes, args: argparse.Namespace) -> None:
    text = clean_text(raw, args.encoding)
    if not text:
        return

    if args.inspect:
        print(describe_frame(raw, args))
        return

    if not args.parse:
        print(text)
        return

    parsed = parse_weight(text)
    if parsed:
        print(parsed)
    else:
        print(describe_frame(raw, args))


def loopback_test(args: argparse.Namespace) -> int:
    payload = b"LOOPBACK-TEST\r\n"
    deadline_seconds = max(1.0, args.loopback_seconds)
    received = bytearray()
    max_capture = 256

    try:
        print(f"Opening {args.port} for loopback test.")
        print("Hardware task: disconnect the scale, then short DB9 pin 2 to pin 3 on the USB-RS232 adapter.")
        with open_port(args) as port:
            print(f"Sending hex={payload.hex(' ')}")
            port.write(payload)
            deadline = time.monotonic() + deadline_seconds

            while time.monotonic() < deadline:
                waiting = getattr(port, "in_waiting", 0)
                chunk = port.read(waiting or 1)
                if chunk:
                    received.extend(chunk)
                    if payload in received:
                        print("Loopback OK: transmitted bytes were received back.")
                        print(f"rx={ascii(received.decode(args.encoding, errors='replace'))} | hex={received.hex(' ')}")
                        return 0
                    if len(received) >= max_capture:
                        break

            if received:
                print("Loopback partial/garbled response:")
                sample = bytes(received[:max_capture])
                print(f"rx={ascii(sample.decode(args.encoding, errors='replace'))} | hex={sample.hex(' ')}")
                print(
                    "This usually means pin 2 and pin 3 are not correctly shorted, "
                    "or RX is floating/noisy."
                )
            else:
                print("Loopback failed: no bytes received back.")
            return 1

    except Exception as exc:
        print(f"Loopback serial error: {exc}")
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read a Mettler Toledo scale using MT-SICS over RS-232.")
    parser.add_argument("--port", default=DEFAULT_PORT)
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    parser.add_argument("--bytesize", type=int, choices=(7, 8), default=DEFAULT_BYTESIZE)
    parser.add_argument("--parity", choices=("N", "E", "O"), default=DEFAULT_PARITY)
    parser.add_argument("--stopbits", choices=("1", "2"), default=DEFAULT_STOPBITS)
    parser.add_argument("--timeout", type=float, default=0.2)
    parser.add_argument("--open-delay", type=float, default=0.2)
    parser.add_argument("--frame-idle", type=float, default=0.3)
    parser.add_argument("--encoding", default="ascii")
    parser.add_argument("--poll", default=DEFAULT_POLL, help="MT-SICS command to send repeatedly. Default is listen-only.")
    parser.add_argument("--eol", choices=("crlf", "cr", "lf", "none"), default="crlf")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--probe", action="store_true", help="Try common MT-SICS commands and line endings.")
    parser.add_argument("--show-tx", action="store_true", help="Print transmitted command bytes.")
    parser.add_argument("--heartbeat", type=float, default=0.0)
    parser.add_argument("--parse", action="store_true", help="Parse received scale lines instead of printing them as received.")
    parser.add_argument("--inspect", action="store_true", help="Print raw diagnostics for each received frame.")
    parser.add_argument("--verbose", action="store_true", help="Print connection and diagnostic messages.")
    parser.add_argument("--loopback-test", action="store_true", help="Test the USB-RS232 adapter by shorting DB9 pins 2 and 3.")
    parser.add_argument("--loopback-seconds", type=float, default=5.0)
    parser.add_argument(
        "--no-configure",
        action="store_true",
        default=os.name == "nt",
        help="Open COM without changing Windows COM settings.",
    )
    parser.add_argument(
        "--configure",
        action="store_false",
        dest="no_configure",
        help="Force PySerial to configure baud/parity/stopbits before reading.",
    )
    parser.add_argument("--list-ports", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.poll == "":
        args.poll = None
    if args.list_ports:
        return list_serial_ports()
    if args.loopback_test:
        return loopback_test(args)
    return read_loop(args)


if __name__ == "__main__":
    sys.exit(main())
