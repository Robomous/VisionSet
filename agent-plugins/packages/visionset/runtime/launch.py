"""Start `visionset mcp` for an agent client over stdio.

    python3 -I runtime/launch.py            # what both client declarations run
    python3 -I runtime/launch.py --prepare  # find or build the runtime, then stop

This file only refuses an interpreter too old for the plugin, then runs `launcher.py`. It is
kept to syntax every Python 3 parses (no f-strings, annotations or `__future__` imports), so an
old interpreter prints why instead of failing with a SyntaxError.
"""

import os
import sys

MIN_PYTHON = (3, 11)
EXIT_UNSUPPORTED = 2


def main():  # type: () -> int
    found = sys.version_info[:2]
    if found < MIN_PYTHON:
        sys.stderr.write(
            "visionset plugin: `python3` is Python "
            + ".".join(str(part) for part in found)
            + "; the plugin needs Python 3.11 or newer on PATH\n"
        )
        return EXIT_UNSUPPORTED
    here = os.path.dirname(os.path.realpath(__file__))
    # Run with `-I`, so neither the working directory nor this directory is on the path.
    if sys.path[:1] != [here]:
        sys.path.insert(0, here)
    import launcher

    return launcher.run()


if __name__ == "__main__":
    sys.exit(main())
