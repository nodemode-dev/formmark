#!/usr/bin/env python3
"""Probe a running FormMark engine and window. Standard library only.

usage: health_probe.py [--engine-port N] [--window-port N] [--wait SECONDS]
exit 0 when the engine answers /api/health, 1 when it does not, 2 on bad usage.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENGINE_PORT = 8440
DEFAULT_WINDOW_PORT = 5440
POLL_SECONDS = 1.0
REQUEST_TIMEOUT = 3.0


def fetch(url):
    with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT) as reply:
        return reply.status, reply.read().decode("utf-8", "replace")


def wait_for(url, wait):
    deadline = time.monotonic() + wait
    last = "no answer"
    while True:
        try:
            return fetch(url), ""
        except (urllib.error.URLError, OSError, ValueError) as err:
            last = str(err)
        if time.monotonic() >= deadline:
            return None, last
        time.sleep(POLL_SECONDS)


def main():
    parser = argparse.ArgumentParser(description="Probe the FormMark engine and window.")
    parser.add_argument("--engine-port", type=int, default=int(os.environ.get("FORMMARK_PORT") or DEFAULT_ENGINE_PORT))
    parser.add_argument("--window-port", type=int, default=DEFAULT_WINDOW_PORT)
    parser.add_argument("--wait", type=float, default=0.0, help="seconds to keep retrying the engine")
    opts = parser.parse_args()
    engine = "http://127.0.0.1:%d/api/health" % opts.engine_port
    got, why = wait_for(engine, opts.wait)
    if got is None:
        print("FAIL engine %s: %s" % (engine, why))
        print("hint: boot it with ./formmark backend (or ./formmark), then run ./formmark doctor for port and toolchain problems")
        return 1
    status, body = got
    try:
        body = json.dumps(json.loads(body))
    except ValueError:
        pass
    print("PASS engine %s status %d %s" % (engine, status, body[:300]))
    window = "http://localhost:%d/" % opts.window_port
    got, why = wait_for(window, 0.0)
    print("PASS window %s" % window if got else "SKIP window %s not answering (fine for headless work): %s" % (window, why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
