"""Allow ``python -m chrono``."""

import sys

from chrono.cli import main

if __name__ == "__main__":
    sys.exit(main())
