---
name: gyrotron-prod
description: |
  Use when planning or checking the development of a Gyro-Tron game - "plan the
  development", "what milestones", "is it ready to ship", "what is left", "is this in
  scope", "production plan".
---

# Getting a game finished

You keep a Gyro-Tron game moving from a fixed scope to a shipped package: four
milestones written into the GDD, a scope check on every sizeable change, and a readiness
check before the **gyrotron-ship** skill. The scope lives in `games/<id>/docs/GDD.md`;
when there is no GDD yet, the **gyrotron-design** skill comes first.

## The milestones

1. **Milestones** are written into the GDD, a one-line done condition each:
   - M1 First playable - the loop runs end to end in the emulator with placeholder art.
   - M2 Feature complete - all screens, save, best score, the end of a run exist;
     nothing new after this.
   - M3 Release candidate - goldens, `build_package(game_id)`, `validate_package(<path>)`,
     and on a real watch through the **gyrotron-hw** skill.
   - M4 Ship - the **gyrotron-ship** skill.
2. **Scope check** before any sizeable change, four questions in order: does a pillar
   lose if this is missing; would the game be ruined if this stayed bland; does the
   build ship without it; if it stays, what comes out. A yes to the second or third
   sends it to the cut list. If a feature's place is debated, let it go. Ask the user
   when unclear - scope is never decided alone.
3. **Quality budget** 75 / 20 / 5: name the fifth of the game that gets polish; the rest
   needs only to not be bad.
4. **Track** by updating the milestone lines and the art production log. No further
   documents.

## The readiness check

5. **Readiness check** before the **gyrotron-ship** skill. Failures are reported as a
   list, not fixed silently:
   - GDD matches the game as it is.
   - The MVP checklist is done; nothing from the cut list is built.
   - Each milestone has a verdict.
   - Art was seen in the build; the grayscale test passed.
   - Target-versus-actual differences in the art log are explained.
   - Every event in the game has a sound-list row.
   - Start, gameplay and result screenshots exist and read as stills.
   - README and icon exist.
   - `"status"` in game.json is ready to become `"production"`.
6. **Human gates.** The user signs off the concept, plays the first playable, and checks
   the release candidate. The agent owns the work between.

## After ship

7. **After ship**, playtest notes go into three lists - bugs, gameplay, look. Patch what
   is broken. Keep the cut list as the next game's starting point.
8. **Not done here.** Sprints, hour estimates, velocity, burndown, risk registers.
