#!/usr/bin/env python3
# The recorded-solution replays - the second layer of the game testing pyramid
# (docs/reference/GAME_API.md). Each file under solutions/ is a recorded winning
# input for one seed: exact touches at exact times, with expect_log words asserting
# every round. The replay is open loop - the script runs as written, nothing reads
# back - so a change to the pacing (tune.h), the pattern rolls, or the input
# handling breaks the replay loudly on the exact round where it broke. That is a
# regression on the game's own rules, not a proof that the game can be won: that is
# bot.py's layer to say.
#
#   python games/echo/tests/test_solutions.py            replay every solution
#   python games/echo/tests/bot.py --perfect --record-solutions 7 --rounds 6
#       (how a solution is recorded; re-recording must produce the same bytes)
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "emu"))
import emu  # noqa: E402


def main():
    files = sorted(glob.glob(os.path.join(HERE, "solutions", "seed*.txt")))
    if not files:
        print("no recorded solutions under solutions/ - record one with bot.py "
              "--perfect --record-solutions <seed>")
        return 1
    failed = 0
    for path in files:
        name = os.path.basename(path)
        seed = int(re.search(r"seed(\d+)", name).group(1))
        with open(path, encoding="utf-8") as f:
            script = f.read()
        expected = len(re.findall(r'expect_log "round (\d+) done"', script))
        c = emu.Console("echo", seed=seed, fresh=True, quiet=True)
        try:
            emu.run_script(c, script, os.path.join(emu.OUT, "echo"))
            print(f"ok   {name}: seed {seed}, {expected} rounds replayed open loop")
        except SystemExit as e:
            print(f"FAIL {name}: seed {seed} - the recording no longer wins: {e}")
            failed += 1
        finally:
            c.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
