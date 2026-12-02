#!/usr/bin/env python3
"""blocks_runtime.py

Python-side support for programs generated from the Blockly block
catalogue (common/lib/blocks/). Same contract as MataTurboPi's
blocks_runtime.py (see that file's docstring for the full design) --
ported here with TonyPi's own student_robot_v2 API underneath
(myRobot.motion/.head/.emotion/.voice/.sensors, a humanoid's action-group
playback and ToF distance sensor, instead of TurboPi's wheeled
myRobot.move/.eyes/.voice/.sonar).

    from blocks_runtime import start, blk, guard
    myRobot = start()
    with guard(myRobot):
        blk("a1b2")
        myRobot.motion.walk_forward(steps=1)

- start() creates the robot the same way lesson_header.py does
  (bootstrap the ROS domain via common/lib/bootstrap.py's
  setup_ros_env(), then student_robot_v2.bot(), same factory-function
  shape TurboPi's has).
- blk(id) prints a one-line marker so the Blocks page can highlight the
  running block.
- guard(robot) catches any exception, reports a plain-English message,
  and always calls robot.stop() on the way out.
"""
from __future__ import annotations

import os
import re
import sys
import time
import traceback
from contextlib import contextmanager
from typing import Optional

_MARKER = "\x1e"
_BLOCK_MARKER = f"{_MARKER}BLK "
_ERROR_MARKER = f"{_MARKER}ERR "
_READY_MARKER = f"{_MARKER}READY"
_DONE_MARKER = f"{_MARKER}DONE"

_EXIT_SETTLE_S = float(os.environ.get("BLOCKS_EXIT_SETTLE_S", "0.3"))

_last_block_id: Optional[str] = None


def _friendly_message(exc: Exception) -> str:
    text = str(exc)
    name = type(exc).__name__
    if name in ("ConnectionError", "TimeoutError") or "timed out" in text.lower():
        return "The robot lost connection to a sensor or servo. Try again."
    if "camera" in text.lower() or "vision" in text.lower():
        return "I can't see well enough right now. Check the camera and lighting."
    if "emotion" in text.lower():
        return "I can't play that expression right now."
    return f"Something went wrong: {text}"


def _resolve_ros_domain() -> str:
    """Mirrors MataTurboPi's blocks_runtime.py -- every real robot runs
    on a domain derived from its own name, not ROS's default (0)."""
    for key in ("ROS_DOMAIN_ID", "ROBOT_DOMAIN_ID", "ROBOT_NUMBER"):
        value = os.environ.get(key)
        if value and value.strip().isdigit():
            return str(int(value.strip()))
    for key in ("ROBOT_NAME", "ROBOT_ID", "HOSTNAME"):
        value = os.environ.get(key)
        if value:
            match = re.search(r"(\d+)$", value.strip())
            if match:
                return str(int(match.group(1)))
    return "0"


def start(verbose: bool = False):
    """Create and return the shared robot object, printing a ready marker.
    Mirrors lesson_header.py's bot() creation (same bootstrap.setup_ros_env
    shape MataTurboPi's bootstrap.py exposes)."""
    os.environ["ROS_DOMAIN_ID"] = _resolve_ros_domain()
    try:
        import bootstrap
        bootstrap.setup_ros_env(default_domain=os.environ["ROS_DOMAIN_ID"])
    except Exception as exc:
        print(f"[blocks_runtime] bootstrap.setup_ros_env failed: {exc}", file=sys.stderr)

    print(f"ROS_DOMAIN_ID={os.environ.get('ROS_DOMAIN_ID', '0')}", flush=True)

    import student_robot_v2 as srv2
    robot = srv2.bot(verbose=verbose)

    for _mod_name in ("action_group_lib", "head_lib", "tonypi_support"):
        _mod = sys.modules.get(_mod_name)
        _where = getattr(_mod, "__file__", "not loaded") if _mod is not None else "not loaded"
        print(f"module {_mod_name}: {_where}", flush=True)

    print(_READY_MARKER, flush=True)
    return robot


def blk(block_id: str) -> None:
    global _last_block_id
    _last_block_id = block_id
    print(f"{_BLOCK_MARKER}{block_id}", flush=True)


def finish(robot=None) -> None:
    if robot is not None:
        try:
            robot.stop()
        except Exception:
            pass
    if _EXIT_SETTLE_S > 0:
        time.sleep(_EXIT_SETTLE_S)
    print(_DONE_MARKER, flush=True)


@contextmanager
def guard(robot=None):
    try:
        yield
    except Exception as exc:
        _report_error(exc)
    finally:
        finish(robot)


def distance_cm_or(robot, default: float = 999) -> float:
    """sensor_distance_cm block helper. TonyPi's sensors.distance()
    returns millimetres and -1 when the ToF sensor is unavailable/not
    initialised (never raises, never None) -- convert to centimetres and
    map the -1 "unavailable" sentinel to the same large "nothing there"
    default TurboPi's sonar uses for a None reading."""
    try:
        value_mm = robot.sensors.distance()
    except Exception:
        return default
    if value_mm is None or value_mm < 0:
        return default
    return value_mm / 10.0


def vision_found(robot, method_name: str, arg=None) -> bool:
    """sensor_find_* block helper. vision.find_color()/find_object()/
    find_face()/find_tag() return a DetectionResult dataclass (.found);
    vision.track_color()'s own early-return path returns a plain dict
    ({"found": False, ...}) instead for an unsupported colour name --
    handles both shapes rather than assuming one. Missing camera/YOLO
    is the same "feature unavailable" case as a missing sensor
    elsewhere in this file -- caught and reported as False, not a
    crashed program."""
    try:
        method = getattr(robot.vision, method_name)
        result = method(arg) if arg is not None else method()
    except Exception:
        return False
    found = getattr(result, "found", None)
    if found is None and isinstance(result, dict):
        found = result.get("found")
    return bool(found)


def color_x_or(robot, name: str, default: int = -1) -> int:
    """sensor_color_x block helper (lesson06: left/centre/right from pixel
    position). find_color() always returns a DetectionResult, defaulting
    x to 0 when nothing was found -- that's a real pixel column (left
    edge), so "not found" is remapped to -1 here instead, a value no
    legitimate detection can ever produce, rather than reusing 0."""
    try:
        result = robot.vision.find_color(str(name))
    except Exception:
        return default
    if not getattr(result, "found", False):
        return default
    return int(getattr(result, "x", default))


def hand_sign_or(robot, default: str = "") -> str:
    """sensor_player_hand_sign block helper. vision.recognize_hands() returns
    a dict with a "game_moves" list (rock/paper/scissors guesses ranked by
    confidence) -- empty or missing when no hand is read clearly. Returns
    the top guess, or `default` ("" for the block) rather than raising --
    same "feature unavailable isn't a crash" treatment as vision_found."""
    try:
        result = robot.vision.recognize_hands(show=True)
    except Exception:
        return default
    moves = result.get("game_moves") if isinstance(result, dict) else None
    if not moves:
        return default
    return str(moves[0])


def rps_winner(player: str, robot: str) -> str:
    """value_rps_winner block helper. Same rule lesson13's own winner()
    notebook helper used -- kept as one call here instead of a page of
    set/tuple logic a student would otherwise have to assemble themselves
    just to sequence a game whose point is the robot interaction, not
    reimplementing rock-paper-scissors' rules from scratch."""
    if not player:
        return "retry"
    if player == robot:
        return "draw"
    wins = {("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")}
    return "player" if (player, robot) in wins else "robot"


def _report_error(exc: Exception) -> None:
    message = _friendly_message(exc)
    block_id = _last_block_id or ""
    print(f"{_ERROR_MARKER}{block_id}|{message}", flush=True)
    traceback.print_exc(file=sys.stderr)


__all__ = [
    "start",
    "blk",
    "finish",
    "guard",
    "distance_cm_or",
    "vision_found",
    "color_x_or",
    "hand_sign_or",
    "rps_winner",
]
