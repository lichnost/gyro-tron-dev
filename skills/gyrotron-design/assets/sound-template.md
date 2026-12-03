# SOUND: <game name>

The sound concept. The device has `tone()` with square, triangle and noise waves, six
voices and one mono PCM stream - no audio files - so every sound here is described, not
recorded. `references/sound-design.md` says how to fill this in.

## Identity
3-5 words, two or three references, one anti-reference.
*Example: bright, round, minimal. A pinball table, not a battle theme.*

## Rules
The loudest event. How many sounds at once. The states with silence. Music or none.
*Example: the win chime is loudest; two sounds at once; menus and the pause are
silent; no music.*

## Sound list
One row per event. This table is the document: every event the game has needs a row,
and priority says what is dropped when sounds overlap.

| Event | Object | Character in words | Duration | Priority | Variations | Paired visual | Starting tone | State |
|---|---|---|---|---|---|---|---|---|

Starting tone: wave, f0, f1, ms, volume - the first `tat_tone_t` to try, checked in the
emulator, not a law. The character in words is the spec; the numbers are where it
starts. Write the character as the sound feels - "a dry tick", "a soft bloom" - not as
the wave that makes it.
