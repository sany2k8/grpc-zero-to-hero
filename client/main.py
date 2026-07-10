"""Runs every demo that works against a plain insecure server, in order.
For the TLS/mTLS/auth/load-balancing demos, see their module docstrings --
they need the server started with specific flags.

Run:  uv run python -m server.main            (in one terminal)
      uv run python -m client.main            (in another)
"""

import argparse
import asyncio
import logging

from client.demos import (
    bidi_streaming,
    client_streaming,
    errors,
    health_reflection,
    metadata_deadlines,
    retry_config,
    server_streaming,
    sync_patterns,
    unary,
)

DEMOS = [
    ("unary", unary.main),
    ("server streaming", server_streaming.main),
    ("client streaming", client_streaming.main),
    ("bidirectional streaming", bidi_streaming.main),
    ("errors and rich status", errors.main),
    ("metadata, deadlines, cancellation", metadata_deadlines.main),
    ("retry via service config", retry_config.main),
    ("health, reflection, channelz", health_reflection.main),
]


async def run_all(target: str) -> None:
    for name, demo in DEMOS:
        print(f"\n{'=' * 60}\nDEMO: {name}\n{'=' * 60}")
        await demo(target)
    print(f"\n{'=' * 60}\nDEMO: sync API variants\n{'=' * 60}")
    sync_patterns.main(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="localhost:50051")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(run_all(args.target))


if __name__ == "__main__":
    main()
