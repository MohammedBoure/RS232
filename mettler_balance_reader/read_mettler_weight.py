#!/usr/bin/env python3
"""Read weights sent by a Mettler Toledo balance over RS-232.

The script listens to the serial port and prints a fresh terminal line whenever
the balance sends a complete line, for example after pressing the print/function
key on the balance.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import datetime
from types import SimpleNamespace

try:
    import serial
    from serial.tools import list_ports
except ImportError as exc:  # pragma: no cover - depends on local environment
    raise SystemExit(
        "Missing dependency: pyserial\n"
        "Install it with: python -m pip install -r requirements.txt"
    ) from exc


WEIGHT_RE = re.compile(
    r"(?P<value>[+-]?\d+(?:[.,]\d+)?)\s*(?P<unit>mg|g|kg|ct|lb|oz)\b",
    re.IGNORECASE,
)

BAUD_CHOICES = (4800, 9600, 2400, 1200, 19200)
BYTE_CHOICES = (8, 7)
PARITY_CHOICES = ("N", "E", "O")
STOPBIT_CHOICES = (1, 2)
HANDSHAKE_CHOICES = ("xonxoff", "none", "rtscts", "dsrdtr")
MODE_CHOICES = ("poll", "key", "continuous", "listen")
EOL_CHOICES = ("crlf", "cr", "lf")
EOL_BYTES = {"crlf": b"\r\n", "cr": b"\r", "lf": b"\n"}
COMMON_SETTINGS = (
    (4800, 8, "N", 1, "xonxoff"),
    (4800, 8, "N", 1, "none"),
    (9600, 8, "N", 1, "xonxoff"),
    (9600, 8, "N", 1, "none"),
    (19200, 8, "N", 1, "none"),
    (2400, 7, "E", 1, "none"),
    (2400, 7, "E", 1, "rtscts"),
    (1200, 7, "E", 1, "none"),
)


def parse_weight(line: str) -> tuple[str, str, str] | None:
    """Return value, unit, and status from an MT-SICS-like balance line."""
    matches = list(WEIGHT_RE.finditer(line))
    if not matches:
        return None

    match = matches[-1]
    value = match.group("value").replace(",", ".")
    unit = match.group("unit")

    parts = line.split()
    status = ""
    if len(parts) >= 2 and parts[0].isalpha():
        status = " ".join(parts[:2])

    return value, unit, status


def available_ports() -> str:
    ports = list(list_ports.comports())
    if not ports:
        return "No serial ports detected."

    rows = []
    for port in ports:
        rows.append(f"  {port.device:<8} {port.description}")
    return "\n".join(rows)


def choose_from_menu(
    title: str,
    choices: tuple[object, ...],
    default: object,
    allow_manual: bool = False,
) -> object:
    """Prompt for one value from a numbered terminal menu."""
    default_index = choices.index(default) + 1 if default in choices else 1

    while True:
        print(f"\n{title}")
        for index, choice in enumerate(choices, start=1):
            marker = " (default)" if choice == default else ""
            print(f"  {index}. {choice}{marker}")

        manual_index = len(choices) + 1
        if allow_manual:
            print(f"  {manual_index}. Enter manually")

        answer = input(f"Choose [{default_index}]: ").strip()
        if not answer:
            return default
        if answer.isdigit():
            selected = int(answer)
            if 1 <= selected <= len(choices):
                return choices[selected - 1]
            if allow_manual and selected == manual_index:
                manual = input("Value: ").strip()
                if manual:
                    return manual
        else:
            return answer

        print("Invalid choice. Try again.")


def ask_yes_no(question: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        answer = input(f"{question} {suffix}: ").strip().lower()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please answer y or n.")


def choose_port(default: str | None) -> str:
    ports = list(list_ports.comports())
    choices = tuple(port.device for port in ports)

    print("\nSerial ports")
    if ports:
        for index, port in enumerate(ports, start=1):
            marker = " (default)" if port.device == default else ""
            print(f"  {index}. {port.device} - {port.description}{marker}")
    else:
        print("  No serial ports detected.")

    manual_index = len(choices) + 1
    print(f"  {manual_index}. Enter manually")

    fallback = default or (choices[0] if choices else None)
    default_prompt = choices.index(fallback) + 1 if fallback in choices else manual_index

    while True:
        answer = input(f"Choose port [{default_prompt}]: ").strip()
        if not answer:
            if fallback:
                return str(fallback)
            answer = str(manual_index)

        if answer.isdigit():
            selected = int(answer)
            if 1 <= selected <= len(choices):
                return str(choices[selected - 1])
            if selected == manual_index:
                manual = input("Port name, for example COM3: ").strip()
                if manual:
                    return manual
        else:
            return answer

        print("Invalid port choice. Try again.")


def choose_settings(args: argparse.Namespace) -> argparse.Namespace:
    if not sys.stdin.isatty():
        raise SystemExit("Missing --port. Run in a terminal or pass --port COM3.")

    print("Mettler Toledo RS-232 setup")
    print("Press Enter to keep the default value shown in each menu.")

    settings = SimpleNamespace(**vars(args))
    settings.port = choose_port(args.port)
    settings.baud = int(
        choose_from_menu("Baud rate", BAUD_CHOICES, args.baud, allow_manual=True)
    )
    settings.mode = str(
        choose_from_menu(
            "Read mode",
            MODE_CHOICES,
            args.mode,
        )
    )

    if ask_yes_no("Change advanced serial settings?", default=False):
        settings.bytesize = int(
            choose_from_menu("Data bits", BYTE_CHOICES, args.bytesize, allow_manual=True)
        )
        settings.parity = str(
            choose_from_menu("Parity (N none, E even, O odd)", PARITY_CHOICES, args.parity)
        ).upper()
        settings.stopbits = float(
            choose_from_menu("Stop bits", STOPBIT_CHOICES, args.stopbits, allow_manual=True)
        )
        settings.handshake = str(
            choose_from_menu("Handshake", HANDSHAKE_CHOICES, args.handshake)
        ).lower()
        settings.eol = str(choose_from_menu("Command end-of-line", EOL_CHOICES, args.eol)).lower()
        settings.timeout = float(input(f"Read timeout seconds [{args.timeout}]: ") or args.timeout)
        settings.interval = float(input(f"Poll interval seconds [{args.interval}]: ") or args.interval)
        settings.command = input(f"Poll command [{args.command}]: ").strip() or args.command
        settings.raw = ask_yes_no("Show unparsed RAW lines?", default=args.raw)

    return argparse.Namespace(**vars(settings))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Print weights received from a Mettler Toledo RS-232 balance.",
    )
    parser.add_argument(
        "--port",
        default=None,
        help="Serial port name, for example COM1, COM3, or /dev/ttyUSB0.",
    )
    parser.add_argument("--baud", type=int, default=4800, help="Baud rate.")
    parser.add_argument(
        "--bytesize",
        type=int,
        choices=(5, 6, 7, 8),
        default=8,
        help="Data bits.",
    )
    parser.add_argument(
        "--parity",
        choices=("N", "E", "O", "M", "S"),
        default="N",
        help="Parity: N none, E even, O odd, M mark, S space.",
    )
    parser.add_argument(
        "--stopbits",
        type=float,
        choices=(1, 1.5, 2),
        default=1,
        help="Stop bits.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=0.2,
        help="Read timeout in seconds.",
    )
    parser.add_argument(
        "--handshake",
        choices=HANDSHAKE_CHOICES,
        default="xonxoff",
        help="Flow control / handshake mode.",
    )
    parser.add_argument(
        "--eol",
        choices=EOL_CHOICES,
        default="crlf",
        help="End-of-line sent after MT-SICS commands.",
    )
    parser.add_argument(
        "--mode",
        choices=MODE_CHOICES,
        default="poll",
        help=(
            "poll sends an MT-SICS command repeatedly; key enables transfer-key "
            "events; continuous sends SIR; listen only receives."
        ),
    )
    parser.add_argument(
        "--command",
        default="SI",
        help="MT-SICS command used in poll mode. SI sends the current weight immediately.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Seconds between poll commands in poll mode.",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Also print lines that do not contain a parsed weight.",
    )
    parser.add_argument(
        "--list-ports",
        action="store_true",
        help="List available serial ports and exit.",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Choose serial settings from an interactive terminal menu.",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Try common serial settings and send SI once until the balance replies.",
    )
    parser.add_argument(
        "--scan-timeout",
        type=float,
        default=2.0,
        help="Seconds to wait for a reply for each setting in --scan mode.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Send or wait for one reading, then exit with success only if a weight is parsed.",
    )
    parser.add_argument(
        "--once-timeout",
        type=float,
        default=5.0,
        help="Seconds to wait for a parsed weight in --once mode.",
    )
    return parser


def open_scale(args: argparse.Namespace) -> serial.Serial:
    return serial.Serial(
        port=args.port,
        baudrate=args.baud,
        bytesize=args.bytesize,
        parity=args.parity,
        stopbits=args.stopbits,
        timeout=args.timeout,
        write_timeout=2,
        rtscts=args.handshake == "rtscts",
        xonxoff=args.handshake == "xonxoff",
        dsrdtr=args.handshake == "dsrdtr",
    )


def write_command(scale: serial.Serial, command: str, eol: str) -> None:
    payload = command.strip().encode("ascii") + EOL_BYTES[eol]
    scale.write(payload)
    scale.flush()


def read_line(scale: serial.Serial, buffer: bytearray) -> str | None:
    chunk = scale.read(1)
    if not chunk:
        return None

    if chunk in (b"\r", b"\n"):
        if not buffer:
            return None

        line = buffer.decode("ascii", errors="replace").strip()
        buffer.clear()
        return line

    buffer.extend(chunk)
    return None


def print_balance_line(line: str, raw: bool, show_control: bool = False) -> bool:
    parsed = parse_weight(line)
    now = datetime.now().strftime("%H:%M:%S")
    if parsed:
        value, unit, status = parsed
        suffix = f"  [{status}]" if status else ""
        print(f"{now}  {value} {unit}{suffix}", flush=True)
        return True

    if raw:
        print(f"{now}  RAW: {line}", flush=True)
    elif show_control:
        print(f"{now}  RESPONSE: {line}", flush=True)

    return False


def describe_mode(args: argparse.Namespace) -> str:
    if args.mode == "poll":
        return f"poll, sending {args.command!r} every {args.interval:g}s"
    if args.mode == "key":
        return "key, enabling transfer-key event with 'ST 1'"
    if args.mode == "continuous":
        return "continuous, sending 'SIR' once"
    return "listen, waiting for balance output only"


def serial_settings_text(args: argparse.Namespace) -> str:
    return (
        f"{args.baud} {args.bytesize}{args.parity}{args.stopbits:g}, "
        f"handshake={args.handshake}, EOL={args.eol.upper()}"
    )


def no_data_hint(args: argparse.Namespace) -> str:
    if args.mode == "poll":
        return (
            f"No data yet after sending {args.command!r}. Check balance HOST + MT-SICS, "
            f"or try listen mode if the balance used to send only after Print. "
            f"Serial settings: {serial_settings_text(args)}."
        )
    if args.mode == "listen":
        return (
            "No data yet. Press the balance Print / Function key and check RS232 "
            f"SND.STB/PRINTER output. Serial settings: {serial_settings_text(args)}."
        )
    if args.mode == "key":
        return (
            "No data yet. Press the balance Print / Function key and check that HOST "
            f"accepts ST 1. Serial settings: {serial_settings_text(args)}."
        )
    return (
        "No data yet. Check COM port, RS-232 cable TX/RX/GND, and balance settings: "
        f"{serial_settings_text(args)}."
    )


def read_loop(args: argparse.Namespace) -> None:
    with open_scale(args) as scale:
        print(
            f"Listening on {args.port} at {args.baud} "
            f"{args.bytesize}{args.parity}{args.stopbits:g}, handshake={args.handshake}.",
            flush=True,
        )
        print(f"Mode: {describe_mode(args)}.", flush=True)
        print("Press Ctrl+C to stop.", flush=True)

        if args.mode == "key":
            write_command(scale, "ST 1", args.eol)
            print("Press the balance Print / Function key to send a stable weight.", flush=True)
        elif args.mode == "continuous":
            write_command(scale, "SIR", args.eol)

        buffer = bytearray()
        next_poll = 0.0
        last_rx = time.monotonic()
        last_warning = 0.0

        while True:
            now = time.monotonic()

            if args.mode == "poll" and now >= next_poll:
                write_command(scale, args.command, args.eol)
                next_poll = now + args.interval

            line = read_line(scale, buffer)
            if line:
                last_rx = time.monotonic()
                print_balance_line(line, args.raw, show_control=args.mode != "listen")
                continue

            now = time.monotonic()
            no_data_seconds = now - last_rx
            if no_data_seconds >= 5 and now - last_warning >= 5:
                last_warning = now
                print(no_data_hint(args), flush=True)


def prepare_mode(scale: serial.Serial, args: argparse.Namespace) -> None:
    if args.mode == "poll":
        write_command(scale, args.command, args.eol)
    elif args.mode == "key":
        write_command(scale, "ST 1", args.eol)
        print("Press the balance Print / Function key now.", flush=True)
    elif args.mode == "continuous":
        write_command(scale, "SIR", args.eol)


def read_once(args: argparse.Namespace) -> int:
    with open_scale(args) as scale:
        print(
            f"Testing {args.port} at {args.baud} "
            f"{args.bytesize}{args.parity}{args.stopbits:g}, handshake={args.handshake}.",
            flush=True,
        )
        print(f"Mode: {describe_mode(args)}.", flush=True)
        prepare_mode(scale, args)

        buffer = bytearray()
        deadline = time.monotonic() + args.once_timeout
        saw_response = False

        while time.monotonic() < deadline:
            line = read_line(scale, buffer)
            if not line:
                continue

            saw_response = True
            if print_balance_line(line, raw=True, show_control=True):
                return 0

        if saw_response:
            print("No parsed weight was received before timeout.", file=sys.stderr)
        else:
            print("No data received before timeout.", file=sys.stderr)
            print(no_data_hint(args), file=sys.stderr)
        return 1


def copy_args(args: argparse.Namespace, **updates: object) -> argparse.Namespace:
    values = vars(args).copy()
    values.update(updates)
    return argparse.Namespace(**values)


def scan_settings(args: argparse.Namespace) -> int:
    if args.port is None:
        if not sys.stdin.isatty():
            print("Missing --port for --scan. Example: --scan --port COM4", file=sys.stderr)
            return 1
        args.port = choose_port(None)

    print(f"Scanning {args.port} with MT-SICS command SI...")
    for baud, bytesize, parity, stopbits, handshake in COMMON_SETTINGS:
        trial = copy_args(
            args,
            baud=baud,
            bytesize=bytesize,
            parity=parity,
            stopbits=stopbits,
            handshake=handshake,
            timeout=0.2,
        )
        label = f"{baud} {bytesize}{parity}{stopbits}, handshake={handshake}"
        print(f"Trying {label}...", flush=True)

        try:
            with open_scale(trial) as scale:
                write_command(scale, "SI", args.eol)
                buffer = bytearray()
                deadline = time.monotonic() + args.scan_timeout
                while time.monotonic() < deadline:
                    line = read_line(scale, buffer)
                    if not line:
                        continue

                    print(f"Reply found with {label}")
                    print_balance_line(line, raw=True)
                    return 0
        except serial.SerialException as exc:
            print(f"  failed to open: {exc}", flush=True)

    print("No MT-SICS reply found.")
    print("If COM4 says access denied, close other serial programs or unplug/replug the USB adapter.")
    return 1


def print_serial_error(exc: serial.SerialException, args: argparse.Namespace) -> None:
    message = str(exc)
    print(f"Serial error: {exc}", file=sys.stderr)

    lowered = message.lower()
    if (
        "device attached to the system is not functioning" in lowered
        or "un périphérique attaché au système ne fonctionne pas correctement" in lowered
        or "winerror 31" in lowered
    ):
        print(
            "The USB-RS232 adapter could not be configured with the selected serial settings.",
            file=sys.stderr,
        )
        print(
            "For this CH340 adapter, xonxoff is the setting that opened on this PC. Try:",
            file=sys.stderr,
        )
        print(
            f"  python .\\read_mettler_weight.py --port {args.port} --baud 4800 "
            "--handshake xonxoff --mode listen --raw",
            file=sys.stderr,
        )
        print(
            "Then press Print / Function on the balance. If that works, the balance is sending "
            "printer/key output instead of replying to MT-SICS commands.",
            file=sys.stderr,
        )
        print(
            "If this still fails at 4800, Windows is not releasing/configuring the COM port.",
            file=sys.stderr,
        )
        print(
            "Close other Python/serial programs, unplug and reconnect the USB-RS232 adapter, "
            "or try another USB port.",
            file=sys.stderr,
        )
        return

    if "access is denied" in lowered or "accès refusé" in lowered:
        print(
            "The COM port is busy. Close any Serial Monitor/terminal, then unplug and reconnect the USB adapter.",
            file=sys.stderr,
        )
        return

    print("Tip: run again without arguments to choose settings from the menu.", file=sys.stderr)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_ports:
        print(available_ports())
        return 0

    if args.scan:
        return scan_settings(args)

    if args.setup or args.port is None:
        args = choose_settings(args)

    try:
        if args.once:
            return read_once(args)
        read_loop(args)
    except serial.SerialException as exc:
        print_serial_error(exc, args)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
