#!/usr/bin/env python3
"""Atajo para usar phone-control sin instalarlo: `python pc.py --help`."""

import sys

from phonecontrol.cli import main

if __name__ == "__main__":
    sys.exit(main())
