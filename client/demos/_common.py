"""Small shared helpers so every demo script stays runnable standalone."""

import argparse
import logging


def demo_args(description: str, **extra_flags) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--target", default="localhost:50051", help="server address")
    for flag, kwargs in extra_flags.items():
        parser.add_argument(flag, **kwargs)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return parser.parse_args()


def banner(text: str) -> None:
    print(f"\n--- {text} ---")
