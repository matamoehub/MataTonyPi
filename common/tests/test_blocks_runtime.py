"""Tests for blocks_runtime.py -- the Python side of generated block
programs. Ported from MataTurboPi's test_blocks_runtime.py, scoped to
TonyPi's own core catalogue and its ToF distance sensor's
mm/-1-sentinel shape (never None, never raises).

Run manually: python3 common/tests/test_blocks_runtime.py
"""
import io
import sys
import contextlib
from pathlib import Path

_LIB = Path(__file__).resolve().parents[1] / "lib"


def _load_blocks_runtime():
    if str(_LIB) not in sys.path:
        sys.path.insert(0, str(_LIB))
    sys.modules.pop("blocks_runtime", None)
    import importlib
    return importlib.import_module("blocks_runtime")


class _FakeRobot:
    """Minimal stand-in for the real myRobot object."""
    def __init__(self, distance_mm=None, distance_raises=False):
        self.stopped = False
        self.stop_calls = 0
        self._distance_mm = distance_mm
        self._distance_raises = distance_raises
        self.sensors = self

    def stop(self):
        self.stopped = True
        self.stop_calls += 1

    # sensors.distance() -- mm, or -1 when unavailable, per TonyPi's
    # SensorsNamespace docstring ("Returns -1 if unavailable").
    def distance(self):
        if self._distance_raises:
            raise RuntimeError("ToF sensor not initialised")
        return self._distance_mm


def _capture_stdout(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn()
    return buf.getvalue()


def test_blk_prints_marker_with_the_given_id():
    br = _load_blocks_runtime()
    out = _capture_stdout(lambda: br.blk("abc123"))
    assert "\x1eBLK abc123" in out


def test_finish_stops_the_robot_and_prints_done_marker():
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    out = _capture_stdout(lambda: br.finish(robot))
    assert robot.stopped is True
    assert "\x1eDONE" in out


def test_finish_with_no_robot_does_not_crash():
    br = _load_blocks_runtime()
    out = _capture_stdout(lambda: br.finish(None))
    assert "\x1eDONE" in out


def test_guard_stops_the_robot_even_when_the_body_raises():
    br = _load_blocks_runtime()
    robot = _FakeRobot()

    def body():
        with br.guard(robot):
            raise RuntimeError("boom")

    out = _capture_stdout(body)
    assert robot.stopped is True
    assert "\x1eERR " in out
    assert "\x1eDONE" in out


def test_guard_stops_the_robot_on_success_too():
    br = _load_blocks_runtime()
    robot = _FakeRobot()

    def body():
        with br.guard(robot):
            pass

    _capture_stdout(body)
    assert robot.stopped is True
    assert robot.stop_calls == 1


def test_distance_cm_or_converts_mm_to_cm():
    br = _load_blocks_runtime()
    robot = _FakeRobot(distance_mm=420)
    assert br.distance_cm_or(robot) == 42.0


def test_distance_cm_or_returns_default_for_the_minus_one_sentinel():
    """TonyPi's sensors.distance() returns -1 (not None, never raises)
    when the ToF sensor isn't initialised -- this is the one case the
    other two robots' equivalents don't have, so it's its own test."""
    br = _load_blocks_runtime()
    robot = _FakeRobot(distance_mm=-1)
    assert br.distance_cm_or(robot) == 999


def test_distance_cm_or_returns_default_when_sensor_raises():
    br = _load_blocks_runtime()
    robot = _FakeRobot(distance_raises=True)
    assert br.distance_cm_or(robot) == 999


def test_distance_cm_or_returns_default_when_value_is_none():
    br = _load_blocks_runtime()
    robot = _FakeRobot(distance_mm=None)
    assert br.distance_cm_or(robot) == 999


def test_distance_cm_or_custom_default():
    br = _load_blocks_runtime()
    robot = _FakeRobot(distance_mm=-1)
    assert br.distance_cm_or(robot, default=12) == 12


class _DetectionResult:
    """Stand-in for the real DetectionResult dataclass (.found attribute)."""
    def __init__(self, found):
        self.found = found


class _FakeVision:
    def __init__(self, found=True, raises=False, as_dict=False):
        self._found = found
        self._raises = raises
        self._as_dict = as_dict
        self.last_call = None

    def _result(self):
        if self._raises:
            raise RuntimeError("camera not ready")
        if self._as_dict:
            return {"found": self._found}
        return _DetectionResult(self._found)

    def find_color(self, name):
        self.last_call = ("find_color", name)
        return self._result()

    def find_face(self):
        self.last_call = ("find_face", None)
        return self._result()


def test_vision_found_true_from_dataclass_result():
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    robot.vision = _FakeVision(found=True)
    assert br.vision_found(robot, "find_color", "blue") is True
    assert robot.vision.last_call == ("find_color", "blue")


def test_vision_found_false_from_dataclass_result():
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    robot.vision = _FakeVision(found=False)
    assert br.vision_found(robot, "find_color", "blue") is False


def test_vision_found_handles_dict_shaped_result():
    """track_color()'s own unsupported-colour early return is a plain
    dict, not the DetectionResult dataclass every other method returns."""
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    robot.vision = _FakeVision(found=True, as_dict=True)
    assert br.vision_found(robot, "find_color", "blue") is True


def test_vision_found_with_no_argument():
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    robot.vision = _FakeVision(found=True)
    assert br.vision_found(robot, "find_face") is True
    assert robot.vision.last_call == ("find_face", None)


def test_vision_found_false_on_failure():
    br = _load_blocks_runtime()
    robot = _FakeRobot()
    robot.vision = _FakeVision(raises=True)
    assert br.vision_found(robot, "find_color", "blue") is False


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for fn in fns:
        try:
            fn()
            print(f"ok      {fn.__name__}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL    {fn.__name__}: {e}")
        except Exception as e:
            failures += 1
            print(f"ERROR   {fn.__name__}: {e}")
    print(f"{len(fns) - failures}/{len(fns)} passed")
    sys.exit(1 if failures else 0)
