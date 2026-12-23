"""Punkt wejścia pakietu Windows."""

import sys

from host.studio import main
from tools.check_studio import main as check

if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        main()
