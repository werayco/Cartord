"""Compose scheduler: run immediately, then hourly, even after failed runs."""
import logging
import subprocess
import sys
import time


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        started = time.monotonic()
        try:
            result = subprocess.run([sys.executable, "-m", "app.jobs.fetch_exchange_rates"], timeout=120)
            if result.returncode:
                logging.warning("Rate fetch failed; next scheduled run will retry")
        except (subprocess.TimeoutExpired, OSError):
            logging.warning("Rate fetch could not complete; next scheduled run will retry")
        time.sleep(max(1, 3600 - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
