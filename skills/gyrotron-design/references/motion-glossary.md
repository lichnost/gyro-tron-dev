# Motion glossary

The one vocabulary for everything a player does by moving the watch. Game documents
(GDD, ART, README), code comments and emulator scripts use these words and no others, so
"a wheel game" or "look, anchored on PWR" means the same thing in every game.

Three layers, kept apart on purpose:

| Layer | What it is | Words |
| :--- | :--- | :--- |
| Motion | what the player's hand does to the device; physics, no game attached | roll, pitch, yaw |
| Control | how a game turns motion into play | wheel, lean, tip, stick, look |
| Verb | what the player achieves; the goal in the player's words | steer, aim, push, brake, climb, dive, re-centre |

A verb is never a motion. "Steer" is the player's goal; the control that delivers it is
named separately.

## Motions

The watch is held face up in front of the player. The three rotations, named as in
aerospace and in the emulator's script words:

| Motion | Emulator word | The hand movement | What the API delivers |
| :--- | :--- | :--- | :--- |
| **Roll** | `turn <deg>` | Turn the watch like a wheel, about an axis through the glass. Right turn positive. | Gravity moves along the screen: `ax > 0` on a right turn. Turn rate `gz > 0`, turn over the frame `rz > 0`. |
| **Pitch** | `pitch <deg>` | Tip the top edge toward you or away from you. Top toward you positive. | Gravity's share through the glass: `az > 0` with the top toward you (the glass to the ground), `az < 0` away (glass to the sky). `gx < 0` / `rx < 0` while tipping toward you. `ay` changes with it. |
| **Yaw** | `yaw <deg>` | Turn about the vertical axis, the way a head turns, keeping the glass facing you. Right turn positive, like roll. | Only the gyro: `gy > 0` on a left turn, and the integrated `ry`. Gravity does not move. |

Those signs are the delivery contract (`components/engine/include/engine/input.h` in the
firmware, `docs/reference/GAME_API.md`): one convention for the emulator's script words,
the watch and every game. A game reads its direction from this table and never re-guesses
a sign; when a built game disagrees with its README, the game is wrong. The look
diagnostic (`games/aimdiag`) checks the three rows on a real watch and names the failing
one.

Two facts decide which control a game can use:

- **Roll and pitch are absolute.** Gravity points at the real floor, so the same pose
  always reads the same, forever, with no reference captured. A game built on them does
  not drift and needs no anchor.
- **Yaw is relative.** Nothing in gravity says which way is north: heading is the gyro
  integrated over time, so it drifts, slowly, and every yaw game captures a reference to
  count from. Turning about the vertical axis while the glass faces the player barely
  moves gravity - which is why a game cannot get yaw from `ax/ay`, and why a wheel game
  ignores yaw for free.

"Tilt" is the umbrella word for all three together - the API's own (`input()->tilt`,
`tilt_sensitivity()`, "a tilt game"). It names the input channel, never a control: write
"wheel" or "lean" in a design, not "tilt", when a specific control is meant.

`flat <1|0>` in the emulator lays the watch on a table; `tilt <ax> <ay> <az>` sets
gravity directly for a pose the three words cannot reach.

## Controls

Each control is one mapping from motion to play. A game names the ones it uses at the
top of the Controls section of its README and in its header comment, in the form
`**Control:** <control>`.

### Wheel

Roll steers: the watch is the wheel, and the picture stays level in the world while the
watch turns under it. **Gravity-locked**: real-world up matters, so the board or the
road is drawn upright and the whole canvas is turned back by the roll with
`canvas_present_rotated`, or the one moving thing (a paddle, a piece) is placed where
real down is while the rest of the screen stays put. Nothing here is relative, so the
player can pick the watch up at any grip.

Two variants change where the wheel counts from, not how it is turned:

- **Anchored wheel.** Aim is the roll from an **anchor** captured at start (and again on
  re-centre), not from real down - the choice when "straight ahead" must be a pose the
  player chooses, not the floor. It is the one wheel that keeps a reference.
- **Wheel as a dial.** A turn about the gravity axis - a wheel turn with the watch lying
  flat - is read as a stepped angle rather than a direction, each step counted from
  where the wrist was a moment ago.

### Lean

Gravity is the joystick: something on the screen rolls, slides or accelerates toward
wherever real down is, on both screen axes (`ax`, `ay`). The screen itself does not
turn. This is the control that makes the watch feel like a physical board with a ball
on it, and the one to reach for when the player should think about slopes, not keys.

A lean may be read as a **d-pad** instead of as a slope: the stronger axis past a
threshold names one of four directions and the amount is ignored.

### Tip

Pitch alone, on one axis: tip the top edge away for one thing, toward you for the
opposite. Never direction on the screen - speed, height, a gear, a throttle.

### Stick

Roll and pitch together as a two-axis stick read from gravity (`ax` against `az`/`ay`):
one axis for direction, the other for speed or height. Absolute like its parts, so no
drift and no anchor; the game captures the player's grip once as **level**, because a
hand holding a watch "straight" is rarely plumb.

### Look

The watch is a phone filming with its **back camera**: the view is where the back cover
faces, opposite to the glass. Yaw turns the view, pitch raises and lowers it, and the
screen is a window into a world that stays where it is while the player turns. Tip the
top edge toward you (glass to the ground, back to the sky) and the camera films the sky.
**Roll is ignored** - a horizon that tilts with the wrist makes the player seasick - so
a look game runs an orientation filter (gravity corrects pitch and roll absolutely,
heading is integrated from the gyro) and reads heading and elevation from it. This is
the only control that uses yaw, and so the only one that drifts and must anchor.

Look signs are hardware facts, not derivations - do not re-derive them, and keep the
golden shots that pin them:

- The view azimuth is `wrap360(psi_offset - psi)`: turning right raises the view
  azimuth, because the filter's heading falls on a rightward turn.
- The view elevation is the back camera's, `theta = asinf(+vy)`. Top edge toward you:
  glass to the ground, back to the sky, films the sky, positive. Top edge away: films the
  ground, negative. So emulator `pitch +` shows the sky.

Full statement: `kits/ambush/docs/SPEC.md` §7.1.

### Touch only

No motion is read; the fingers do everything. A legitimate choice, not a missing
control - say **touch only** so nobody goes looking for a tilt that is not there.

## Reference: where zero is

Every control has an answer to "zero relative to what?", and the answer is one of three
different things that must not be mixed up in a design or a README:

| Word | What it is | Who does it | Controls |
| :--- | :--- | :--- | :--- |
| **Level** | The player's grip, captured as the neutral pose. Reads zero while the watch is held the way it was captured. | The game, at start and whenever the grip may have changed (a new life, the menu's recenter). | stick; a lean or tip game that rests on one axis or a chosen pose |
| **Anchor** | The pose the player is pointing at: for look, `psi_offset`, and `theta_ref` where pitch is anchored too - all heading and elevation count from it; for the anchored wheel, the roll that reads "straight ahead". | The game, at start, at a calm moment after a break in play, and on an explicit **re-centre**. | look, anchored wheel |
| **Calibration** | The console's own correction of the sensor's zero error and scale. | The console: Settings > CALIBRATE. A game never calibrates and never shows a calibration screen. | all |

A game that stores "wherever you are pointing now" is anchoring, not calibrating. Say
"re-centre" for the verb, "anchor" for the stored pose.

## Verbs

The player's words. A GDD lists verbs in its Pitch and Controls; the header comment of
the game maps each to its control.

| Verb | Means | Delivered by |
| :--- | :--- | :--- |
| **steer** | choose a direction of travel | wheel or lean |
| **aim** | point the sight or the barrel at a target | look; stick; anchored wheel; dial |
| **look** / **turn the body** | scan the world | look |
| **push** / **brake** | gain or shed speed by turning | wheel |
| **climb** / **dive** | gain or lose height | tip or stick |
| **re-centre** | make the current pose the anchor | look and the anchored wheel |
| **twist** | step by one notch | dial |

## Choosing, in one breath

- Something should roll, slide or fall because of a slope: **lean**.
- The player should hold a wheel, or a board that turns under the wrist: **wheel** -
  anchored when "straight ahead" is the player's choice rather than the floor.
- One axis is speed or height: **tip**; both are used: **stick**.
- The player should find a target by turning around: **look** - and with it an anchor,
  a re-centre action and the pinned signs.
- Motion that needs yaw for anything else is a look game in disguise.
- No motion at all: **touch only**.

Whatever the control, the player's SENSITIVITY setting applies: divide whatever the game
treats as full deflection (`FULL_TILT`, `FULL_PITCH`, a threshold) by
`tilt_sensitivity()`; a direction-only control may ignore it.
