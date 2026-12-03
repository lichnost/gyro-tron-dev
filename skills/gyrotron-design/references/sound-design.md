# Sound design

The sound list in SOUND.md is the document: one row per event, the character in words
first, the starting tone second. An event that has no row does not exist.

## Answer everything

Every input gets an immediate visual and sound answer; a silent input feels broken.
The watch has no vibration motor - on-screen motion and sound are the whole answer.

## Jitter

Repeated events get pitch and volume jitter, or the chain becomes a buzzer within
seconds.

## Priority

The list carries a priority per event: what is dropped when sounds overlap. The win
chime and a hit are never dropped; a footstep is.

## Silence

The states with silence are named: menus, the pause, the space between runs. Silence
is what makes the next chime land.

## Waves

Square is a punchy blip; triangle is soft; noise is for hits and texture. `delay_ms`
chains little melodies, and the synth never blocks the game loop.

## Words first

The character in words - "a dull knock", "a bright chime" - is the spec: how the sound
feels, not what it is. A metaphor is welcome when it names a feeling ("a coin on
glass") as long as the phrase stays one breath; a description that only names the wave
("a long square beep") has not described the sound yet. The starting tone in the row
is the first thing to try in the emulator, not a law; its numbers map onto the
`tat_tone_t` fields - wave, f0, f1, ms, volume.
