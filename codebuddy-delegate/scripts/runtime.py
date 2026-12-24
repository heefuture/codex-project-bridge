"""Monitor an already launched CLI process for a delegate runtime."""

import subprocess
import time

MAX_OUTPUT_BYTES = 32 * 1024 * 1024
MAX_POLL_SECONDS = 0.5


class MonitorError(ValueError):
    """Raised when a monitored process exceeds a runtime limit."""

    def __init__(self, reason, stats):
        super().__init__(reason)
        self.reason = reason
        self.stats = stats


def monitor(proc, payload, out, err, hard, *, soft=600, idle=180):
    """Monitor a process using caller-owned output files without killing it."""
    start = time.monotonic()
    hard_at = start + hard
    soft_at = start + soft
    last_growth = start
    previous_out = 0
    first_at = None
    extended = False
    first_send = True

    def stats(now, out_size):
        def ms(value):
            return int(round((value - start) * 1000))
        return {
            "elapsed_ms": ms(now),
            "first_ms": None if first_at is None else ms(first_at),
            "stdout_bytes": out_size,
            "soft_extended": extended,
        }

    def observe(now):
        nonlocal previous_out, last_growth, first_at, extended
        out_size = out.stat().st_size
        err_size = err.stat().st_size
        if out_size > previous_out:
            previous_out = out_size
            last_growth = now
            if first_at is None:
                first_at = now
            if now > soft_at:
                extended = True
        return out_size, err_size

    def check(now, out_size, err_size):
        if out_size > MAX_OUTPUT_BYTES or err_size > MAX_OUTPUT_BYTES:
            raise MonitorError("output_limit", stats(now, out_size))
        if now >= hard_at:
            raise MonitorError("hard_timeout", stats(now, out_size))
        if now - last_growth >= idle:
            raise MonitorError("idle_timeout", stats(now, out_size))

    while True:
        now = time.monotonic()
        out_size, err_size = observe(now)
        check(now, out_size, err_size)
        wait = min(MAX_POLL_SECONDS, hard_at - now, idle - (now - last_growth))
        if now < soft_at:
            wait = min(wait, soft_at - now)
        try:
            if first_send:
                proc.communicate(input=payload, timeout=wait)
                first_send = False
            else:
                proc.communicate(timeout=wait)
        except subprocess.TimeoutExpired:
            first_send = False
            continue
        now = time.monotonic()
        out_size, err_size = observe(now)
        check(now, out_size, err_size)
        return stats(now, out_size)
