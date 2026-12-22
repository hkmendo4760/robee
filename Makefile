# CSCI 212 Final Project - robot car
# Builds the ARM assembly decision code into a shared library that
# robot.py loads with ctypes. Needs 32-bit Raspberry Pi OS.

CC     = gcc
CFLAGS = -g

all: libpilot.so

libpilot.o: libpilot.s
	$(CC) $(CFLAGS) -c libpilot.s -o libpilot.o

libpilot.so: libpilot.o
	$(CC) -shared -o libpilot.so libpilot.o

# unit tests of the assembly (no car needed)
test: libpilot.so
	python3 test_pilot.py

# no hardware: fake distances, phone app / send_key.py still work
dry: libpilot.so
	python3 robot.py --dry-run

# the real car
run: libpilot.so
	python3 robot.py

follow: libpilot.so
	python3 robot.py --mode follow

clean:
	rm -f *.o libpilot.so

.PHONY: all test dry run follow clean
