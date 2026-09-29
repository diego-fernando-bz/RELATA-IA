"""Punto de entrada de RelataIA."""

from __future__ import annotations

import sys

from relataia.app import RelataIAApp


def main() -> int:
    app = RelataIAApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
