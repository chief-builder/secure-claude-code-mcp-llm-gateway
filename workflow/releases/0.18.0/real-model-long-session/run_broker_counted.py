"""Start the unchanged broker for the live run, with two additions to its log.

Every log line gets the time of day, and each request writes one line when it gets
the broker's turn: `broker event=turn_taken waited_ms=N busy=yes|no`. `busy=yes` means
another request held the turn when this one arrived. Takes the broker's own options.

    uv run python run_broker_counted.py CLIENT_DIR --keycloak-ca ... --interactive
"""
import asyncio
import logging
import time

import broker


class CountingLock(asyncio.Lock):
    async def acquire(self):
        busy = self.locked()
        start = time.monotonic()
        result = await super().acquire()
        broker.LOG.info("broker event=turn_taken waited_ms=%d busy=%s",
                        (time.monotonic() - start) * 1000, "yes" if busy else "no")
        return result


def count_turns():
    original = broker.Session.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.lock = CountingLock()
    broker.Session.__init__ = init


if __name__ == "__main__":
    # The broker's own call to basicConfig then changes nothing.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s.%(msecs)03d %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    count_turns()
    raise SystemExit(broker.main())
