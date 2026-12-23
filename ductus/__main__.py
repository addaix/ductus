"""``python -m ductus`` -- the CLI, built from the same functions the library exposes.

ductus gauge draft.md                      # a markdown diagnosis on stdout
ductus gauge draft.md --format html --out report.html
ductus gauge - --format json < draft.md    # from stdin, machine-readable
ductus tells --tier E                      # what the catalogue enforces
ductus would-send draft.md pangram         # what an outside service would get; sends nothing
ductus install-skills --write              # link the skills into ~/.claude
"""

import sys

import cw

from ductus.outside import OutsideRefused, SentThenFailed, calling_from
from ductus.tools import _dispatch_funcs

#: The status a shell reports for a command ended by Ctrl-C (128 + SIGINT).
INTERRUPTED = 130


def main() -> int:
    with calling_from("cli"):
        try:
            return cw.dispatch(_dispatch_funcs)
        except (OutsideRefused, SentThenFailed) as e:
            # Two errors whose whole point is telling the user something: what to do
            # next, and that the text has already gone.
            raise SystemExit(f"ductus: {e}") from None
        except KeyboardInterrupt as e:
            if not getattr(e, "outside", None):
                raise
            print(f"\nductus: interrupted; {e}", file=sys.stderr)
            raise SystemExit(INTERRUPTED) from None


if __name__ == "__main__":
    raise SystemExit(main())
