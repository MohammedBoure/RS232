# RS232 Python Toolkit

A collection of Python scripts and utilities for interacting with devices via RS-232 serial communication.

## Modules

This repository is organized into three main modules:

### 1. `mettler_balance_reader`
A set of tools for reliably reading weights sent by a Mettler Toledo balance over RS-232. It listens to the serial port and extracts measurements using regular expressions when the balance sends a complete line.

### 2. `rs232_loopback_tester`
A utility designed to perform loopback testing on RS-232 ports and cables. It checks if the serial port can send and receive data correctly, making it easier to diagnose hardware or cable issues.

### 3. `mtsics_serial_reader`
An advanced serial reader for interacting with balances that support the Mettler Toledo Standard Interface Command Set (MT-SICS). On Windows, it leverages raw serial APIs (`kernel32`) to achieve precise, low-level control of the serial port.

## Prerequisites

Most of these tools require `pyserial` to communicate with the hardware.

You can install the dependencies by running:
```bash
pip install pyserial
```
Or by installing from the requirements file inside `mettler_balance_reader`:
```bash
pip install -r mettler_balance_reader/requirements.txt
```

## Usage

Each script is designed to be run from the command line and provides a set of arguments for configuring the serial connection (e.g., baud rate, parity, port).

You can see the available options for each script by using the `--help` flag:
```bash
python mettler_balance_reader/read_mettler_weight.py --help
python rs232_loopback_tester/loopback_tester.py --help
python mtsics_serial_reader/mtsics_reader.py --help
```

## License
MIT License
