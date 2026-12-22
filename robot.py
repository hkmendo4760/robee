#!/usr/bin/env python3
"""Main loop for the robot car.

Each loop: read one UDP key from the phone app (port 8888), time one
ultrasonic echo, call pilot_step() in ARM assembly, apply the wheel speeds
it chose. Python moves data only; every decision is made in libpilot.s.

    python3 robot.py                      real car, starts in MANUAL
    python3 robot.py --mode follow        start in FOLLOW (Part 1)
    python3 robot.py --dry-run            no hardware, fake distances
    python3 robot.py --set t_turn=500     override a tuning value
"""
import argparse
import csv
import os
import socket
import time

import hw
import look_test
import pilot

LOOKING = 8            # obstacle phase: stopped, waiting for left and right distances

UDP_PORT = 8888


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="no hardware, fake sensor")
    ap.add_argument("--no-box", action="store_true", help="dry run with no echo at all")
    ap.add_argument("--mode", choices=["manual", "follow", "obstacle"], default="manual")
    ap.add_argument("--swap", action="store_true", help="swap left and right motors")
    ap.add_argument("--trim", type=int, default=0, choices=range(-50, 51), metavar="PCT",
                    help="fix curving: + slows the left wheel, - slows the right (percent)")
    ap.add_argument("--period", type=float, default=0.05, help="loop time in seconds")
    ap.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    args = ap.parse_args()

    lib = pilot.load()
    st = pilot.PilotState()
    lib.pilot_init(st)
    for item in args.set:
        name, value = item.split("=")
        if name not in pilot.FIELDS:
            raise SystemExit(f"unknown field {name!r}; choose from {pilot.FIELDS}")
        setattr(st, name, int(value))
    if args.mode == "follow":
        lib.apply_cmd(st, ord("T"))
    elif args.mode == "obstacle":
        lib.apply_cmd(st, ord("O"))

    car = hw.FakeCar(box=not args.no_box) if args.dry_run else hw.Car(swap_sides=args.swap, trim=args.trim)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", UDP_PORT))
    sock.setblocking(False)

    os.makedirs("logs", exist_ok=True)
    log_name = time.strftime("logs/run_%Y%m%d_%H%M%S.csv")
    log_file = open(log_name, "w", newline="")
    log = csv.writer(log_file)
    log.writerow(["t_ms", "key", "echo_us", "cm", "mode", "phase",
                  "tgt_l", "tgt_r", "cur_l", "cur_r"])

    print(f"listening on UDP {UDP_PORT}, logging to {log_name}  (Ctrl+C to quit)")
    start = last = time.monotonic()
    tick = 0
    try:
        car.look(look_test.CENTER)
        while True:
            key = 0
            try:
                msg, _ = sock.recvfrom(64)
                text = msg.decode(errors="ignore").strip()
                if text:
                    key = ord(text[0])
            except BlockingIOError:
                pass

            now = time.monotonic()
            dt_ms = int((now - last) * 1000)
            last = now

            echo = car.echo_us()
            cm = lib.pilot_step(st, key, echo, dt_ms)      # <-- assembly decides
            car.drive(st.cur_l, st.cur_r)

            mode = pilot.MODE_NAMES.get(st.mode, "?")
            log.writerow([int((now - start) * 1000), chr(key) if key else "",
                          echo, cm, mode, st.phase,
                          st.tgt_l, st.tgt_r, st.cur_l, st.cur_r])
            if key or tick % 10 == 0:
                tag = f"key={chr(key)} " if key else ""
                print(f"{tag}{mode:8s} phase={st.phase} cm={cm:3d} "
                      f"target=({st.tgt_l:4d},{st.tgt_r:4d}) "
                      f"wheels=({st.cur_l:4d},{st.cur_r:4d})")
            tick += 1

            if mode == "OBSTACLE" and st.phase == LOOKING:
                left = int(look_test.look(car, look_test.LEFT))
                right = int(look_test.look(car, look_test.RIGHT))
                car.look(look_test.CENTER)
                time.sleep(look_test.SETTLE)
                lib.choose_side(st, left, right)       # <-- assembly decides
                way = "BLOCKED" if st.phase == 0 else "LEFT" if st.side > 0 else "RIGHT"
                print(f"LOOK     left={left} right={right} -> {way}", flush=True)
                last = time.monotonic()                # looking time doesn't count
                continue

            spare = args.period - (time.monotonic() - now)
            if spare > 0:
                time.sleep(spare)
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        car.close()
        sock.close()
        log_file.close()


if __name__ == "__main__":
    main()
