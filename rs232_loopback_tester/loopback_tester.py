import argparse
import sys
import time

import serial
from serial.tools import list_ports


DEFAULT_BAUD_RATE = 9600
DEFAULT_TIMEOUT = 3.0
TEST_MESSAGE = b"TEST_RS232_OK\n"
PIN_23_MESSAGE = b"23\n"
CABLE_A_TO_B_MESSAGE = b"RS232_A_TO_B\n"
CABLE_B_TO_A_MESSAGE = b"RS232_B_TO_A\n"


def available_ports():
    return list(list_ports.comports())


def choose_port(requested_port):
    if requested_port:
        return requested_port

    ports = available_ports()
    if not ports:
        raise RuntimeError("No serial ports were detected.")

    if len(ports) == 1:
        port = ports[0]
        print(f"[*] Auto-selected serial port: {port.device} ({port.description})")
        return port.device

    print("[!] Multiple serial ports were detected. Choose one with --port:")
    for port in ports:
        print(f"    {port.device}: {port.description}")
    raise RuntimeError("Serial port was not specified.")


def read_loopback(ser, expected_length):
    deadline = time.monotonic() + ser.timeout
    received = bytearray()

    while len(received) < expected_length and time.monotonic() < deadline:
        waiting = ser.in_waiting
        chunk = ser.read(waiting or expected_length - len(received))
        if chunk:
            received.extend(chunk)

    return bytes(received)


def open_serial_port(port, baud_rate, timeout):
    # Keep the initial open close to pyserial defaults. Some low-cost USB serial
    # drivers are picky when every hardware-control flag is configured at once.
    return serial.Serial(
        port=port,
        baudrate=baud_rate,
        timeout=timeout,
        write_timeout=timeout,
    )


def test_rs232_cable(port, baud_rate, timeout):
    print(f"[*] Opening {port} at {baud_rate} baud")

    with open_serial_port(port, baud_rate, timeout) as ser:
        time.sleep(0.5)
        ser.reset_input_buffer()
        ser.reset_output_buffer()

        print(f"[*] Sending data: {TEST_MESSAGE.decode('ascii').strip()}")
        ser.write(TEST_MESSAGE)
        ser.flush()

        received_data = read_loopback(ser, len(TEST_MESSAGE))

    print("-" * 40)
    if received_data == TEST_MESSAGE:
        print("[OK] TEST SUCCESSFUL! Data looped back perfectly.")
        print("[=>] The current physical jumper is completing the circuit.")
        return True

    print("[FAIL] TEST FAILED. No matching loopback data was received.")
    print(f"[=>] Received text: {received_data.decode('ascii', errors='replace').strip()!r}")
    print(f"[=>] Received bytes: {received_data.hex(' ') or '<none>'}")
    print("\n[!] Troubleshooting Tip:")
    print("    - Make sure you selected the USB-to-RS232 COM port, not another device.")
    print("    - For a single DB9 adapter loopback, jumper pin 2 to pin 3 on the same connector.")
    print("    - If you are testing a cable, try the other end or a null-modem wiring layout.")
    print("    - Check that the adapter is a real RS232 adapter, not TTL UART.")
    return False


def check_pin_23_once(ser):
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    ser.write(PIN_23_MESSAGE)
    ser.flush()
    received = read_loopback(ser, len(PIN_23_MESSAGE))
    return received == PIN_23_MESSAGE


def watch_pin_23(port, baud_rate, timeout, interval):
    print(f"[*] Opening {port} at {baud_rate} baud")
    print("[*] Touch DB9 pin 2 to pin 3. Press Ctrl+C to stop.")

    with open_serial_port(port, baud_rate, timeout) as ser:
        time.sleep(0.5)
        last_state = None

        while True:
            connected = check_pin_23_once(ser)
            if connected != last_state:
                if connected:
                    print("[CONNECTED] Pin 2 and pin 3 are electrically connected.")
                else:
                    print("[OPEN] Pin 2 and pin 3 are not connected.")
                last_state = connected
            time.sleep(interval)


def print_db9_pinout():
    print("DB9 pin numbering depends on which side you are looking at.")
    print("")
    print("Front / mating face of one connector:")
    print("    1 2 3 4 5")
    print("     6 7 8 9")
    print("")
    print("Back / solder side, or the opposite connector face:")
    print("    5 4 3 2 1")
    print("     9 8 7 6")
    print("")
    print("Important pins for a basic RS232 data cable:")
    print("    pin 2 = RXD")
    print("    pin 3 = TXD")
    print("    pin 5 = GND")
    print("")
    print("Straight-through cable:")
    print("    end A pin 2 -> end B pin 2")
    print("    end A pin 3 -> end B pin 3")
    print("    end A pin 5 -> end B pin 5")
    print("")
    print("Null-modem / crossover cable:")
    print("    end A pin 2 -> end B pin 3")
    print("    end A pin 3 -> end B pin 2")
    print("    end A pin 5 -> end B pin 5")


def read_exact_message(ser, expected_message):
    received = read_loopback(ser, len(expected_message))
    return received == expected_message, received


def test_two_port_cable(port_a, port_b, baud_rate, timeout):
    if port_a.upper() == port_b.upper():
        raise RuntimeError("Use two different serial ports for cable type testing.")

    print(f"[*] Opening end A on {port_a}")
    print(f"[*] Opening end B on {port_b}")

    with open_serial_port(port_a, baud_rate, timeout) as ser_a, open_serial_port(port_b, baud_rate, timeout) as ser_b:
        time.sleep(0.5)
        ser_a.reset_input_buffer()
        ser_a.reset_output_buffer()
        ser_b.reset_input_buffer()
        ser_b.reset_output_buffer()

        print("[*] Sending A -> B")
        ser_a.write(CABLE_A_TO_B_MESSAGE)
        ser_a.flush()
        a_to_b_ok, a_to_b_received = read_exact_message(ser_b, CABLE_A_TO_B_MESSAGE)

        print("[*] Sending B -> A")
        ser_b.write(CABLE_B_TO_A_MESSAGE)
        ser_b.flush()
        b_to_a_ok, b_to_a_received = read_exact_message(ser_a, CABLE_B_TO_A_MESSAGE)

    print("-" * 40)
    if a_to_b_ok and b_to_a_ok:
        print("[OK] Data passed in both directions.")
        print("[=>] With two normal PC/USB RS232 adapters, this means pins 2 and 3 are crossed.")
        print("[=>] Cable type: NULL MODEM / CROSSOVER")
        return True

    print("[FAIL] The two serial ports could not talk through the cable.")
    print(f"[=>] A -> B received: {a_to_b_received.decode('ascii', errors='replace').strip()!r}")
    print(f"[=>] B -> A received: {b_to_a_received.decode('ascii', errors='replace').strip()!r}")
    print("")
    print("[=>] If both adapters are normal PC/USB RS232 adapters, this usually means:")
    print("    - Cable type: STRAIGHT-THROUGH, or")
    print("    - The cable/adapter/driver is faulty, or")
    print("    - One of the selected COM ports is wrong.")
    print("")
    print("[!] Software cannot identify a passive DB9 cable with only one serial port.")
    print("    Use two serial ports, or use a multimeter continuity test for exact pin mapping.")
    return False


def print_serial_error_help(exc):
    message = str(exc)
    print(f"[ERROR] {message}")

    if "PermissionError" in message and "31" in message:
        print("\n[!] Windows detected COM port, but the driver/device failed while configuring it.")
        print("    This is usually not a pin 2/3 jumper problem.")
        print("    Try these in order:")
        print("    - Close Arduino IDE, PuTTY, VS Code serial monitor, or any app using COM3.")
        print("    - Unplug the USB-RS232 adapter, wait 5 seconds, then plug it into another USB port.")
        print("    - Check Device Manager. If CH340 has a warning icon, reinstall the CH340 driver.")
        print("    - If it keeps failing, test with another USB-RS232 adapter or cable.")
        return

    if "Access is denied" in message or "PermissionError" in message:
        print("\n[!] The COM port appears to be busy or blocked by Windows.")
        print("    Close any serial monitor/program using it, then run the test again.")
        return

    print("[!] Run `python .\\main.py --list-ports` to see available serial ports.")


def parse_args():
    parser = argparse.ArgumentParser(description="RS232 cable type and loopback tester")
    parser.add_argument(
        "-p",
        "--port",
        help="Serial port to test, for example COM3. If omitted, a single detected port is auto-selected.",
    )
    parser.add_argument("-b", "--baud", type=int, default=DEFAULT_BAUD_RATE, help="Baud rate")
    parser.add_argument("-t", "--timeout", type=float, default=DEFAULT_TIMEOUT, help="Read timeout in seconds")
    parser.add_argument("--list-ports", action="store_true", help="List detected serial ports and exit")
    parser.add_argument("--pinout", action="store_true", help="Show DB9 pin numbering and straight/null-modem wiring")
    parser.add_argument("--watch-23", action="store_true", help="Continuously detect whether DB9 pins 2 and 3 are shorted")
    parser.add_argument("--interval", type=float, default=0.5, help="Polling interval for --watch-23 in seconds")
    parser.add_argument("--cable-test", action="store_true", help="Test a cable using two serial ports")
    parser.add_argument("--port-a", help="Serial port connected to cable end A, for example COM3")
    parser.add_argument("--port-b", help="Serial port connected to cable end B, for example COM4")
    return parser.parse_args()


def main():
    args = parse_args()
    print("=== RS232 Cable Type & Loopback Tester ===")

    if args.list_ports:
        ports = available_ports()
        if not ports:
            print("[!] No serial ports detected.")
            return 1
        for port in ports:
            print(f"{port.device}: {port.description}")
        return 0

    if args.pinout:
        print_db9_pinout()
        return 0

    try:
        if args.watch_23:
            port = choose_port(args.port)
            try:
                watch_pin_23(port, args.baud, min(args.timeout, 1.0), args.interval)
            except KeyboardInterrupt:
                print("\n[*] Stopped pin 2/3 monitor.")
            return 0

        if args.cable_test:
            if not args.port_a or not args.port_b:
                raise RuntimeError("Cable testing requires --port-a and --port-b.")
            return 0 if test_two_port_cable(args.port_a, args.port_b, args.baud, args.timeout) else 2

        port = choose_port(args.port)
        return 0 if test_rs232_cable(port, args.baud, args.timeout) else 2
    except (RuntimeError, serial.SerialException) as exc:
        print_serial_error_help(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
