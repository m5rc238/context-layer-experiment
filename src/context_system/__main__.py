"""Allow running `python3 -m context_system`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
