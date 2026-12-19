#!/usr/bin/env python3
# ECHO's save contract, tested (see docs/reference/GAME_API.md, the save contract):
#
# 1. The sleep snapshot's current format is pinned by a committed real blob
#    (fixtures/echo_snapshot_v1.bin): a seeded scripted session that completed two
#    rounds writes exactly those bytes. The snapshot is the "where was I" state -
#    best round, the round under way, its pattern - and the fixture stands for the
#    snapshots this game leaves behind. Never regenerate it by hand: `--record`
#    rewrites it from the same scripted session, and the test itself proves the
#    session still produces it byte for byte on every run.
# 2. A snapshot either loads whole or is refused: one flipped byte must not be
#    guessed at (the game falls back to a fresh game - version byte, length, run
#    values all checked).
# 3. Two consoles waking from the same snapshot run on identically.
# 4. The int save (the "best" key, this game's namespace) survives a restart.
#
#   python games/echo/tests/test_save.py             the checks
#   python games/echo/tests/test_save.py --record    rewrite the fixture
#
# Needs the emulator's compiler (tools/emu). Run from the repo root or anywhere.
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "emu"))
import emu  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "echo_snapshot_v1.bin")
SEED = 7          # the seed the fixture was recorded with; never change it
ROUNDS = 2        # rounds completed before the snapshot was taken

# The pads, by the note each sounds (tune.h's NOTE table), and where a pad is on the
# screen: the middle of each quarter of the pad ring, in screen pixels.
PAD_BY_HZ = {523: "up", 392: "right", 330: "down", 262: "left"}
PAD_XY = {"up": (233, 80), "right": (386, 233), "down": (233, 386), "left": (80, 233)}
TONE = re.compile(r"audio: triangle (\d+)->0 Hz.*vol 0\.70")   # a pad sounding, game's own volume


class PadWatcher:
    """Steps frames until the game sounds its next pad, and says which one."""

    def __init__(self, console):
        self.c = console
        self.seen = 0

    def next_pad(self, limit=30.0):
        end = self.c.time + limit
        while True:
            self.c.pump_log()
            hits = [l for l in self.c.log_lines if TONE.search(l)]
            if len(hits) > self.seen:
                self.seen = len(hits)
                hz = int(TONE.search(hits[-1]).group(1))
                return PAD_BY_HZ[hz]
            if self.c.time >= end:
                raise SystemExit(f"no pad tone within {limit}s (log tail: {self.c.log_lines[-3:]})")
            self.c.step()

    def tap(self, pad):
        x, y = PAD_XY[pad]
        self.c.touch = (True, x, y)
        self.c.run(0.08)
        self.c.touch = (False, x, y)
        self.c.run(0.05)

    def sync(self):
        """Take the pile as read: every tone logged so far - the show's and the
        presses' - is counted, so the next collection starts from what comes next."""
        self.c.pump_log()
        self.seen = len([l for l in self.c.log_lines if TONE.search(l)])


def play_round(c, watcher, n):
    """Round n: the pattern plays and is watched; then the same pads are touched back
    in order. Waiting for round n's own done line matters: it lands after the last
    press's tone, so the watcher's count is current before the next round's show - a
    stale or leaked line would read the wrong pattern. A wrong or late touch plays
    the lose jingle instead, and this wait fails loudly."""
    pattern = [watcher.next_pad() for _ in range(n)]   # the show, untouched
    c.run(0.8)   # the last pad's light out, and the turn passes to the player
    for pad in pattern:
        watcher.tap(pad)   # each press sounds the pad again - same volume, same note
    done = f"round {n} done"
    end = c.time + 6.0
    while c.time < end:
        c.pump_log()
        if any(done in l for l in c.log_lines):
            watcher.sync()
            return
        if any("square 110->82" in l for l in c.log_lines):
            raise SystemExit(f"round {n} was lost (pattern {pattern}, taps {' '.join(pattern)})")
        c.step()
    raise SystemExit(f"round {n} never completed")


def scripted_session():
    """The fixture's session: seed SEED, ROUNDS rounds played back exactly, then into
    the next round's show - the state a sleep should keep. Deterministic, so it must
    produce the same snapshot every run."""
    c = emu.Console("echo", seed=SEED, fresh=True, quiet=True)
    c.run(1.0)
    c.touch = (True, 233, 233)   # tap to start: the READY screen takes any tap
    c.run(0.08)
    c.touch = (False, 233, 233)
    c.run(0.05)
    watcher = PadWatcher(c)
    for n in range(1, ROUNDS + 1):
        play_round(c, watcher, n)
    c.run(2.0)   # the cheer, then the next pattern's first pads, all on the record
    blob = c.state_save()
    best_line = next((l for l in c.log_lines if "best" in l), "")
    c.close()
    return blob, best_line


def check(name, ok, detail=""):
    print(f"  [{'ok' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail and not ok else ""))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="rewrite the fixture from the scripted session")
    args = ap.parse_args()

    blob, _ = scripted_session()
    if not blob:
        print("FAIL: the scripted session saved nothing")
        return 1

    if args.record:
        os.makedirs(os.path.dirname(FIXTURE), exist_ok=True)
        with open(FIXTURE, "wb") as f:
            f.write(blob)
        print(f"recorded {FIXTURE}: {len(blob)} bytes (seed {SEED}, {ROUNDS} rounds completed)")
        return 0

    with open(FIXTURE, "rb") as f:
        pinned = f.read()
    ok = check(f"the scripted session still writes the pinned snapshot ({len(pinned)} bytes)",
               blob == pinned,
               f"got {len(blob)} bytes - the snapshot layout changed; bump EC_STATE_VERSION, "
               f"then --record a v2 fixture and teach the game to refuse v1")

    # The pinned snapshot loads, and two wakes from it run on identically.
    a = emu.Console("echo", quiet=True)
    b = emu.Console("echo", quiet=True)
    loaded = a.state_load(pinned) and b.state_load(pinned)
    ok &= check("the pinned snapshot loads whole", bool(loaded))
    if loaded:
        a.run(1.0)
        b.run(1.0)
        ok &= check("two wakes from one snapshot agree", a.state_save() == b.state_save())
    a.close()
    b.close()

    # One flipped byte is not a save: refused, not guessed at.
    torn = bytearray(pinned)
    torn[len(torn) // 2] ^= 0x40
    c = emu.Console("echo", quiet=True)
    refused = not c.state_load(bytes(torn))
    c.close()
    ok &= check("a corrupted snapshot is refused, not guessed at", refused)

    # The int save crosses a restart: the session's best lands in this game's own
    # namespace and is read back by a console that begins fresh.
    c = emu.Console("echo", seed=SEED, fresh=True, quiet=True)
    c.run(1.0)
    c.touch = (True, 233, 233)
    c.run(0.08)
    c.touch = (False, 233, 233)
    c.run(0.05)
    watcher = PadWatcher(c)
    for n in range(1, ROUNDS + 1):
        play_round(c, watcher, n)
    c.close()
    again = emu.Console("echo", seed=SEED, quiet=True)   # no --fresh: the save.txt stays
    again.run(1.0)
    again.pump_log()
    best = next((l for l in again.log_lines if "ready, best" in l), "")
    ok &= check("the best round survives a restart through the int save", f"best {ROUNDS}" in best,
                best or "no ready line")
    again.close()

    print("save contract: " + ("passed" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
