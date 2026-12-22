#!/usr/bin/env python3
"""Send one app key to robot.py without the phone.

    python3 send_key.py O        toggle obstacle mode (same as app F8)
    python3 send_key.py T        toggle follow mode   (same as app F7)
    python3 send_key.py A        forward   (B back, L left, R right, E stop)
"""
import socket
import sys

key = sys.argv[1] if len(sys.argv) > 1 else "E"
host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(key.encode(), (host, 8888))
print(f"sent {key!r} to {host}:8888")
