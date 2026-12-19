#!/usr/bin/env python3
# A closed-loop player for ECHO, over the emulator's Console API - the winnability
# layer of the game testing pyramid (docs/reference/GAME_API.md, the testing
# pyramid). It reads the game's own telemetry each frame (the pad tones as they
# light, the screen lines as the game moves) and answers the way a hand does:
#
#   - a beat late (KID_LAG_S: the pad lit, the hand set off);
#   - a little off target (KID_AIM_PX of jitter: the pad is huge, the finger is not
#     a point);
#   - with a memory that slips: recalling a pattern of n pads, each recalled pad
#     comes out as a neighbour with KID_SLIP_BASE + KID_SLIP_PER_PAD * n - the
#     difficulty of a memory game is memory, and the table below is where it gives.
#
# The per-round solve table this prints is the game's difficulty metric: a round the
# kid's-hands model solves well under 80 times in 100 is a round to retune, not a
# bot to blame; the brief's known-gaps section records what the table said.
#
#   python games/echo/tests/bot.py --seeds 1-20 --rounds 16      the table
#   python games/echo/tests/bot.py --gate 12                     fail unless every
#                                                                round <= 12 solves >= 80%
#   python games/echo/tests/bot.py --perfect --record-solutions 7 --rounds 8
#       a perfect player (no lag, no slip) records its exact input as
#       solutions/seed7.txt - the recorded-solution replay test's fixture, which
#       test_solutions.py replays open loop forever after
#
# Deterministic: a seed's run replays identically, so a recorded solution stays
# valid or fails loudly, never quietly differently.
import argparse
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "emu"))
import emu  # noqa: E402

# The kid's hands (see the module comment). The defaults are the model; a run that
# wants another hand passes them.
KID_LAG_S = 0.24        # 240 ms: the pad lit, the hand set off
KID_AIM_PX = 12         # the pad's middle is known; the finger lands near it
KID_SLIP_BASE = 0.005   # recall slips even on a short pattern
KID_SLIP_PER_PAD = 0.006   # ...and more on every pad the memory carries

# A pad, by the note it sounds (tune.h's NOTE table), and where its middle is on the
# screen. The neighbours are what a slipping recall hands back: one step round the ring.
PAD_BY_HZ = {523: 0, 392: 1, 330: 2, 262: 3}   # the game's own pad order, up/right/down/left
PAD_XY = {0: (233, 80), 1: (386, 233), 2: (233, 386), 3: (80, 233)}
NEIGHBOUR = {0: (3, 1), 1: (0, 2), 2: (1, 3), 3: (2, 0)}


def is_pad_tone(line):
    return "vol 0.70" in line and "triangle" in line and "->0 Hz" in line


def pad_of(line):
    return PAD_BY_HZ[int(re.search(r"triangle (\d+)->0 Hz", line).group(1))]


class Player:
    """A hand: lag, aim, and a memory that slips as the pattern grows."""

    def __init__(self, lag=KID_LAG_S, aim=KID_AIM_PX, slip_base=KID_SLIP_BASE,
                 slip_per_pad=KID_SLIP_PER_PAD, seed=0):
        self.lag, self.aim = lag, aim
        self.slip_base, self.slip_per_pad = slip_base, slip_per_pad
        self.rng = random.Random(seed)

    def recall(self, pattern):
        """What the hand will answer: the pattern, with slips."""
        out = []
        for pad in pattern:
            if self.rng.random() < self.slip_base + self.slip_per_pad * len(pattern):
                pad = NEIGHBOUR[pad][self.rng.randrange(2)]
            out.append(pad)
        return out

    def answer(self, console, pad):
        """Answer one pad: a beat late, a little off target. Returns the moment the
        finger came up."""
        x, y = PAD_XY[pad]
        x += self.rng.uniform(-self.aim, self.aim)
        y += self.rng.uniform(-self.aim, self.aim)
        console.run(self.lag)
        console.touch = (True, x, y)
        console.run(0.08)
        console.touch = (False, x, y)
        console.run(0.05)
        return console.time


class Lost(Exception):
    pass


class Recorder:
    """A run's exact input as script words. The waits cover every still moment - the
    show's pacing, the cheer, the beat the hand sat out - so replaying the script
    open loop lands each touch on the same frame the live run touched it."""

    def __init__(self):
        self.words = []
        self.last = 0.0   # the moment the last word's motion ended

    def gap(self, until):
        g = round(until - self.last, 4)
        if g > 0:
            self.words.append(f"wait {g}")
        self.last = max(self.last, until)

    def tap(self, at, pad):
        self.gap(at)
        self.words.append(f"tap {PAD_XY[pad][0]} {PAD_XY[pad][1]}")
        self.last = at + 0.13   # the tap word's own touch down and up

    def expect(self, what, at):
        self.gap(at)
        self.words.append(f'expect_log "{what}"')
        self.last = at


class EchoBot:
    """Sense, remember, answer - one frame of sense per step, through the log."""

    def __init__(self, console, player):
        self.c = console
        self.player = player
        self.sync()

    def _hits(self):
        self.c.pump_log()
        return [l for l in self.c.log_lines if is_pad_tone(l)]

    def lost(self):
        self.c.pump_log()
        return any("square 110->82" in l for l in self.c.log_lines)

    def next_pad(self, limit=30.0):
        """The next pad the game sounds - the sense half of the loop."""
        end = self.c.time + limit
        while True:
            hits = self._hits()
            if len(hits) > self.seen:
                self.seen = len(hits)
                return pad_of(hits[-1])
            if self.c.time >= end:
                raise TimeoutError("no pad tone")
            self.c.step()

    def sync(self):
        """Take the pile as read: the tones logged so far are not the pattern."""
        self.seen = len(self._hits())


def play_round(bot, n, rec=None):
    """Round n: watch the show, recall it, answer. With `rec`, the exact input lands
    there as script words while the same input plays live."""
    pattern = [bot.next_pad() for _ in range(n)]
    bot.c.run(0.8)   # the last pad's light out, the turn passed over
    for pad in (bot.player.recall(pattern) if rec is None else pattern):
        if rec is not None:
            rec.tap(bot.c.time + bot.player.lag, pad)   # the finger sets off here
        up = bot.player.answer(bot.c, pad)
        if bot.lost():
            raise Lost(n)
    end = bot.c.time + 6.0
    while bot.c.time < end:
        bot.c.pump_log()
        if any(f"round {n} done" in l for l in bot.c.log_lines):
            if rec is not None:
                rec.expect(f"round {n} done", bot.c.time)
            return
        if bot.lost():
            raise Lost(n)
        bot.c.step()
    raise Lost(n)   # out of time: the clock beat the hand


def play_seed(seed, rounds, player, rec=None):
    """One seed's run: rounds 1..rounds, or until the hand loses. Returns the rounds
    solved; with `rec`, the exact input is captured for an open-loop replay."""
    c = emu.Console("echo", seed=seed, fresh=True, quiet=True)
    c.run(1.0)
    c.touch = (True, 233, 233)   # the READY screen takes any tap
    c.run(0.08)
    c.touch = (False, 233, 233)
    c.run(0.05)
    if rec is not None:
        rec.words.extend(["wait 1", "tap 233 233"])
        rec.last = c.time
    bot = EchoBot(c, player)
    solved = []
    try:
        for n in range(1, rounds + 1):
            play_round(bot, n, rec=rec)
            solved.append(n)
            bot.sync()
    except Lost:
        pass
    c.close()
    return solved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-20", help="A-B, one run each")
    ap.add_argument("--rounds", type=int, default=16, help="rounds to reach before giving up")
    ap.add_argument("--gate", type=int, default=0,
                    help="fail unless every round <= N solves at least 80%%")
    ap.add_argument("--lag", type=float, default=KID_LAG_S)
    ap.add_argument("--aim", type=float, default=KID_AIM_PX)
    ap.add_argument("--slip-base", type=float, default=KID_SLIP_BASE)
    ap.add_argument("--slip-per-pad", type=float, default=KID_SLIP_PER_PAD)
    ap.add_argument("--perfect", action="store_true", help="no lag, no aim error, no slip")
    ap.add_argument("--record-solutions", type=int, metavar="SEED",
                    help="record a perfect run of this seed as solutions/seedSEED.txt")
    args = ap.parse_args()

    lo, hi = (int(x) for x in args.seeds.split("-"))
    if args.perfect:
        player = Player(lag=0.0, aim=0.0, slip_base=0.0, slip_per_pad=0.0)
    else:
        player = Player(lag=args.lag, aim=args.aim, slip_base=args.slip_base,
                        slip_per_pad=args.slip_per_pad)

    if args.record_solutions is not None:
        path = os.path.join(HERE, "solutions", f"seed{args.record_solutions}.txt")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rec = Recorder()
        solved = play_seed(args.record_solutions, args.rounds, player, rec=rec)
        with open(path, "w", newline="\n") as f:
            f.write(";\n".join(rec.words) + "\n")
        print(f"recorded {os.path.relpath(path, ROOT)}: rounds {solved}")
        return 0

    # The table: per round, the runs that reached it (attempted it - a run that lost
    # on round k played rounds 1..k) and the runs that solved it.
    reached, solved = {}, {}
    for seed in range(lo, hi + 1):
        player.rng = random.Random(seed * 7919)
        won = play_seed(seed, args.rounds, player)
        for n in range(1, min(len(won) + 2, args.rounds + 1)):
            reached[n] = reached.get(n, 0) + 1
        for n in won:
            solved[n] = solved.get(n, 0) + 1

    print(f"the kid's hands ({args.lag:.2f} s late, aim {args.aim:.0f} px, "
          f"slip {args.slip_base:.3f}+{args.slip_per_pad:.3f}/pad), seeds {args.seeds}:")
    gate = args.gate or args.rounds
    worst = 100.0
    for n in range(1, args.rounds + 1):
        r, s = reached.get(n, 0), solved.get(n, 0)
        pct = 100.0 * s / r if r else 100.0
        if n <= gate and r:
            worst = min(worst, pct)
        print(f"  round {n:3d}: {s:4d}/{r:<4d} = {pct:5.1f}% solved")
    if args.gate:
        if worst < 80.0:
            print(f"GATE FAILED: a round <= {args.gate} solves {worst:.1f}% (< 80%)")
            return 1
        print(f"gate passed: every round <= {args.gate} solves >= 80%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
