// ECHO's feel: how fast the pattern plays, how long the game waits, what flashes and
// sounds when. Every number a playtest on the watch might retune lives here, with what
// it does and why this value; what is deliberately not here is the look - the pad
// geometry and colours stay beside the code that draws them, and the lose jingle's
// notes stay beside the code that plays it. Seconds unless named otherwise.
#pragma once

// The pattern's step, quickening in tiers every ECHO_TIER_ROUNDS the way the old
// machines did rather than creeping: a tier is something the player notices and braces
// for. 0.80 s reads out comfortably; 0.44 s is where keeping up is the game.
#define ECHO_TIER_ROUNDS 4
static const float ECHO_STEP_TIER[] = {0.80f, 0.66f, 0.54f, 0.44f};

// A pad is lit for this share of its step and dark for the rest, so the same pad twice
// running reads as two flashes and not one long one.
#define ECHO_LIT_PART 0.5f

// How long the player may take over one press: five steps of the current pattern, so
// the clock tightens as the pattern speeds up - but never less than it takes to find
// a pad by eye.
#define ECHO_TURNS_LIMIT_STEPS 5
#define ECHO_TURN_FLOOR_S 3.2f

// A press: the pad lights for this long and sounds this long, then stays lit while the
// finger is still on it, like a real button.
#define ECHO_PRESS_LIGHT_S 0.22f
#define ECHO_PRESS_MS 220
#define ECHO_PRESS_VOL 0.7f

// Losing: the pad it should have been stays lit while the lose jingle plays, and the
// banner waits for that to have been seen before it drops in.
#define ECHO_LOST_LIGHT_S 1.2f
#define ECHO_LOST_BANNER_S 0.9f
#define ECHO_LOST_REPLAY_S 1.0f

// The cheer: the winning pad alone first, then the pads chase round (each sounding its
// own note, up an octave the second time through), then all four flash together. A
// little over a second - a beat between "I did it" and "here is a longer one".
#define ECHO_CHEER_HOLD_S 0.28f
#define ECHO_CHEER_BEAT_S 0.075f
#define ECHO_CHEER_CHASE_LOOPS 2   // times the pads chase round
#define ECHO_CHEER_FLASH_BEATS 6   // on on off, twice
#define ECHO_CHEER_VOL 0.5f
#define ECHO_CHEER_FLASH_MS 120
#define ECHO_CHEER_FLASH_VOL 0.4f

// A breath before the pattern plays: the first one of a game, each round after a
// cheer, and a longer one when the pattern replays after the pause menu - pausing
// during playback would be a way to study it.
#define ECHO_SHOW_LEAD_FIRST_S 0.4f
#define ECHO_SHOW_LEAD_NEXT_S 0.35f
#define ECHO_SHOW_LEAD_PAUSE_S 0.6f

// One slow frame never fast-forwards the pattern: dt past this is thrown away, not
// caught up. This is the knob that trades against the frame budget.
#define ECHO_MAX_DT (1.0f / 20)
