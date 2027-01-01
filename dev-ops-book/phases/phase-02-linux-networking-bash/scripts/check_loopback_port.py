#!/usr/bin/env python3
"""Check whether one TCP port accepts connections on this host's loopback."""

from __future__ import annotations

import argparse
import socket
import sys


def valid_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be an integer") from error
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def accepts_loopback(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=valid_port, help="TCP port on 127.0.0.1")
    port = parser.parse_args().port

    if accepts_loopback(port):
        print(f"PASS: 127.0.0.1:{port} accepts TCP connections")
        return 0

    print(f"FAIL: 127.0.0.1:{port} is not accepting TCP connections", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
