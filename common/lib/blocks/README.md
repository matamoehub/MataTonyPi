# common/lib/blocks — the TonyPi block catalogue

Ported from `MataTurboPi/common/lib/blocks/` -- same files, same shape
(`manifest.json`, `blocks.json`, `toolbox.json`, `generators.js`,
`lesson_schema.json`), same `blocks_runtime.py` contract (`start()`,
`blk(id)`, `guard(robot)`), adapted to TonyPi's own `student_robot_v2`
API (`myRobot.motion`/`.head`/`.emotion`/`.voice`/`.sensors` instead of
TurboPi's wheeled `myRobot.move`/`.eyes`/`.voice`/`.sonar`).

Two real differences from TurboPi/SpiderPi, not glossed over: TonyPi
is a humanoid that walks by playing action-group recordings, so move
blocks take a `steps` count, not a duration in seconds; its distance
sensor is a ToF sensor returning millimetres and `-1` when
unavailable, never `None`, so `distance_cm_or()` handles that
differently from both other robots.

Core block set only (walk/turn, head gestures, emotion expressions,
say, distance) — arms, pickup, vision, and navigation blocks are a
follow-up, not in this first catalogue. See
`docs/blockly_multi_robot_strategy.md` in MataTurboPi for the overall
plan this is part of.

## Files

- `manifest.json` — catalogue version, min library version, which files to read
- `blocks.json` — block definitions + their Python generator templates
- `toolbox.json` — default toolbox categories
- `generators.js` — generic template-substitution interpreter (robot-agnostic, unmodified from TurboPi)
- `lesson_schema.json` — what a `*.blocks.json` lesson template must contain

## Adding a block

Same process as TurboPi: add an entry to `blocks.json` with a `type`,
`category`, a declarative `python` template (placeholders like
`{STEPS}` get substituted from the block's own field/input values),
and a Blockly JSON `json` definition. Add the type to a category in
`toolbox.json` to make it appear in the palette.
