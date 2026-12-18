#!/usr/bin/env python3
"""Checks for BrowGuard privacy hardening: lock detection, alarm, camera release."""
import io
import plistlib
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _install_stubs():
    if "cv2" not in sys.modules:
        cv2 = types.ModuleType("cv2")
        cv2.COLOR_BGR2RGB = 4
        cv2.FONT_HERSHEY_SIMPLEX = 0
        cv2.EVENT_LBUTTONDOWN = 1
        cv2.VideoCapture = mock.Mock()
        cv2.cvtColor = lambda frame, code: frame
        cv2.flip = lambda frame, code: frame
        cv2.imshow = lambda *a, **k: None
        cv2.setMouseCallback = lambda *a, **k: None
        cv2.waitKey = lambda delay=0: -1
        cv2.destroyAllWindows = lambda: None
        cv2.rectangle = lambda *a, **k: None
        cv2.putText = lambda *a, **k: None
        sys.modules["cv2"] = cv2
    if "mediapipe" not in sys.modules:
        mp = types.ModuleType("mediapipe")
        solutions = types.SimpleNamespace()
        face_mesh = types.SimpleNamespace(FaceMesh=lambda **k: types.SimpleNamespace(process=lambda rgb: None))
        hands = types.SimpleNamespace(Hands=lambda **k: types.SimpleNamespace(process=lambda rgb: None))
        solutions.face_mesh = face_mesh
        solutions.hands = hands
        mp.solutions = solutions
        sys.modules["mediapipe"] = mp
    if "numpy" not in sys.modules:
        try:
            import numpy  # noqa: F401
        except ImportError:
            np = types.ModuleType("numpy")
            np.uint8 = int
            np.zeros = lambda shape, dtype=None: [[0] * shape[1] for _ in range(shape[0])]
            sys.modules["numpy"] = np


_install_stubs()
import main  # noqa: E402


class FakeCap:
    def __init__(self, index=0):
        self.index = index
        self._opened = True
        self.release_calls = 0

    def isOpened(self):
        return self._opened

    def release(self):
        self.release_calls += 1
        self._opened = False

    def read(self):
        frame = mock.Mock()
        frame.shape = (480, 640, 3)
        return True, frame


def _reset_lock_cache():
    main._screen_lock_checked_at = 0.0
    main._screen_lock_cached = False


def _guard(**overrides):
    cfg = dict(main.DEFAULTS)
    cfg.update(overrides)
    return main.BrowGuard(cfg)


class DetectionInvariantsTest(unittest.TestCase):
    def test_detection_constants_unchanged(self):
        self.assertEqual(main.LEFT_BROW, [70, 63, 105, 66, 107])
        self.assertEqual(main.RIGHT_BROW, [336, 296, 334, 293, 300])
        self.assertEqual(main.TEMPLES_EARS, [234, 454, 127, 356, 93, 323])
        self.assertEqual(main.BEARD, [152, 176, 400, 172, 397, 148, 377])
        self.assertEqual(
            main.ZONES,
            main.LEFT_BROW + main.RIGHT_BROW + main.TEMPLES_EARS + main.BEARD,
        )
        self.assertEqual(main.HAND_POINTS, [4, 8, 12, 16, 20, 0])
        self.assertEqual(main.DEFAULTS["threshold"], 0.18)
        self.assertEqual(main.DEFAULTS["persist_seconds"], 2.0)
        self.assertEqual(main.DEFAULTS["cooldown_seconds"], 12)
        self.assertEqual(main.DEFAULTS["volume"], 1.0)
        self.assertTrue(hasattr(main.BrowGuard, "min_hand_brow_distance"))

    def test_defaults_and_config(self):
        self.assertIs(main.DEFAULTS["hide_windows"], False)
        self.assertNotIn("sound_file", main.DEFAULTS)
        self.assertFalse(hasattr(main, "Overlay"))
        cfg = main.load_config()
        self.assertIs(cfg["hide_windows"], False)
        self.assertNotIn("sound_file", cfg)
        self.assertEqual(cfg["volume"], 1.0)
        self.assertEqual(cfg["threshold"], 0.18)
        self.assertEqual(cfg["persist_seconds"], 2.0)
        self.assertEqual(cfg["cooldown_seconds"], 12)
        self.assertEqual(cfg["camera_index"], 0)
        self.assertEqual(cfg["fps_limit"], 15)
        self.assertTrue(cfg["show_preview"])
        self.assertEqual(len(cfg["phrases"]), 6)

    def test_min_hand_brow_distance_returns_distance_pinch_pos(self):
        guard = _guard()
        frame = mock.Mock()
        guard.face.process = lambda rgb: types.SimpleNamespace(multi_face_landmarks=None)
        guard.hands.process = lambda rgb: types.SimpleNamespace(multi_hand_landmarks=None)
        self.assertEqual(guard.min_hand_brow_distance(frame), (None, None, None))


class ScreenLockedTest(unittest.TestCase):
    def setUp(self):
        _reset_lock_cache()

    def test_non_macos_returns_false(self):
        with mock.patch.object(main.sys, "platform", "linux"):
            self.assertFalse(main._screen_locked_now())
            self.assertFalse(main.screen_locked())

    def test_quartz_locked(self):
        quartz = types.ModuleType("Quartz")
        quartz.CGSessionCopyCurrentDictionary = lambda: {"CGSSessionScreenIsLocked": True}
        with mock.patch.object(main.sys, "platform", "darwin"), mock.patch.dict(
            sys.modules, {"Quartz": quartz}
        ):
            self.assertTrue(main._screen_locked_now())

    def test_quartz_unlocked(self):
        quartz = types.ModuleType("Quartz")
        quartz.CGSessionCopyCurrentDictionary = lambda: {"CGSSessionScreenIsLocked": False}
        with mock.patch.object(main.sys, "platform", "darwin"), mock.patch.dict(
            sys.modules, {"Quartz": quartz}
        ):
            self.assertFalse(main._screen_locked_now())

    def test_ioreg_fallback_when_pyobjc_missing(self):
        locked_plist = plistlib.dumps(
            {"IOConsoleUsers": [{"CGSSessionScreenIsLocked": True, "kCGSSessionOnConsoleKey": True}]}
        )
        unlocked_plist = plistlib.dumps(
            {"IOConsoleUsers": [{"CGSSessionScreenIsLocked": False}]}
        )

        def fake_import(name, *args, **kwargs):
            if name == "Quartz":
                raise ImportError("pyobjc missing")
            return orig_import(name, *args, **kwargs)

        orig_import = __import__
        with mock.patch.object(main.sys, "platform", "darwin"), mock.patch(
            "builtins.__import__", side_effect=fake_import
        ), mock.patch.object(main.subprocess, "check_output", return_value=locked_plist) as ioreg:
            self.assertTrue(main._screen_locked_now())
            ioreg.assert_called_once()
            self.assertEqual(ioreg.call_args[0][0], ["ioreg", "-n", "Root", "-d1", "-a"])

        with mock.patch.object(main.sys, "platform", "darwin"), mock.patch(
            "builtins.__import__", side_effect=fake_import
        ), mock.patch.object(main.subprocess, "check_output", return_value=unlocked_plist):
            self.assertFalse(main._screen_locked_now())

    def test_ioreg_error_returns_false(self):
        def fake_import(name, *args, **kwargs):
            if name == "Quartz":
                raise ImportError("pyobjc missing")
            return orig_import(name, *args, **kwargs)

        orig_import = __import__
        with mock.patch.object(main.sys, "platform", "darwin"), mock.patch(
            "builtins.__import__", side_effect=fake_import
        ), mock.patch.object(main.subprocess, "check_output", side_effect=OSError("ioreg failed")):
            self.assertFalse(main._screen_locked_now())

    def test_throttled_to_once_every_two_seconds(self):
        calls = {"n": 0}

        def fake_now():
            calls["n"] += 1
            return True

        t = {"now": 1000.0}

        with mock.patch.object(main, "_screen_locked_now", side_effect=fake_now), mock.patch.object(
            main.time, "time", side_effect=lambda: t["now"]
        ):
            self.assertTrue(main.screen_locked())
            self.assertEqual(calls["n"], 1)
            t["now"] = 1001.5
            self.assertTrue(main.screen_locked())
            self.assertEqual(calls["n"], 1)
            t["now"] = 1002.0
            self.assertTrue(main.screen_locked())
            self.assertEqual(calls["n"], 2)


class AlarmTest(unittest.TestCase):
    def _run_alarm(self, **cfg):
        guard = _guard(**cfg)
        pops = []

        def fake_popen(args, *a, **k):
            pops.append(list(args))
            return mock.Mock()

        with mock.patch.object(main.subprocess, "Popen", side_effect=fake_popen), mock.patch(
            "sys.stdout", new=io.StringIO()
        ):
            guard.alarm()
        return pops

    def test_hide_windows_false_skips_osascript(self):
        pops = self._run_alarm(hide_windows=False, volume=0.5)
        self.assertFalse(any(cmd and cmd[0] == "osascript" for cmd in pops))
        afplay = [cmd for cmd in pops if cmd and cmd[0] == "afplay"]
        self.assertEqual(len(afplay), 1)
        self.assertEqual(afplay[0][1:3], ["-v", "0.5"])

    def test_hide_windows_default_skips_osascript(self):
        guard = _guard()
        guard.cfg.pop("hide_windows", None)
        pops = []
        with mock.patch.object(main.subprocess, "Popen", side_effect=lambda args, *a, **k: pops.append(list(args))), mock.patch(
            "sys.stdout", new=io.StringIO()
        ):
            guard.alarm()
        self.assertFalse(any(cmd and cmd[0] == "osascript" for cmd in pops))

    def test_hide_windows_true_runs_osascript(self):
        pops = self._run_alarm(hide_windows=True, volume=0.25)
        osa = [cmd for cmd in pops if cmd and cmd[0] == "osascript"]
        self.assertEqual(len(osa), 1)
        self.assertEqual(osa[0][1], "-e")
        self.assertIn("key code 103", osa[0][2])
        afplay = [cmd for cmd in pops if cmd and cmd[0] == "afplay"][0]
        self.assertEqual(afplay[2], "0.25")

    def test_volume_clamped_and_fallback(self):
        self.assertEqual(main._alarm_volume({"volume": 0.5}), 0.5)
        self.assertEqual(main._alarm_volume({"volume": 2}), 1.0)
        self.assertEqual(main._alarm_volume({"volume": -3}), 0.0)
        self.assertEqual(main._alarm_volume({"volume": "0.8"}), 0.8)
        self.assertEqual(main._alarm_volume({"volume": "loud"}), 0.5)
        self.assertEqual(main._alarm_volume({}), 0.5)

        pops = self._run_alarm(hide_windows=False, volume=4)
        afplay = [cmd for cmd in pops if cmd and cmd[0] == "afplay"][0]
        self.assertEqual(afplay[2], "1.0")

        pops = self._run_alarm(hide_windows=False, volume=-1)
        afplay = [cmd for cmd in pops if cmd and cmd[0] == "afplay"][0]
        self.assertEqual(afplay[2], "0.0")

        pops = self._run_alarm(hide_windows=False, volume="nope")
        afplay = [cmd for cmd in pops if cmd and cmd[0] == "afplay"][0]
        self.assertEqual(afplay[2], "0.5")


class CameraReleaseTest(unittest.TestCase):
    def _run_until(self, guard, predicate, timeout=2.0):
        thread = threading.Thread(target=guard.run, daemon=True)
        thread.start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                break
            time.sleep(0.02)
        guard.running = False
        thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive(), "guard.run() did not exit")

    def test_pause_releases_camera(self):
        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)
        guard.state.paused_until = time.time() + 30
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            self._run_until(guard, lambda: cap.release_calls >= 1)
        self.assertGreaterEqual(cap.release_calls, 1)
        self.assertFalse(cap.isOpened())

    def test_lock_releases_camera(self):
        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=True), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            self._run_until(guard, lambda: cap.release_calls >= 1)
        self.assertGreaterEqual(cap.release_calls, 1)
        self.assertFalse(cap.isOpened())

    def test_off_releases_camera(self):
        cap = FakeCap()
        guard = _guard(show_preview=True, fps_limit=30)
        guard.enabled = False
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main.cv2, "waitKey", return_value=-1), mock.patch.object(
            main, "screen_locked", return_value=False
        ), mock.patch.object(main, "_quit_menu_bar"), mock.patch("sys.stdout", new=io.StringIO()):
            self._run_until(guard, lambda: cap.release_calls >= 1)
        self.assertGreaterEqual(cap.release_calls, 1)
        self.assertFalse(cap.isOpened())

    def test_q_in_on_state_quits_and_releases(self):
        cap = FakeCap()
        guard = _guard(show_preview=True, fps_limit=30)
        guard.min_hand_brow_distance = lambda frame: (None, None, None)
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ) as destroy, mock.patch.object(main.cv2, "waitKey", return_value=ord("q")), mock.patch.object(
            main.cv2, "imshow"
        ) as imshow, mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ) as quit_bar, mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive())
        self.assertFalse(guard.running)
        self.assertGreaterEqual(cap.release_calls, 1)
        destroy.assert_called()
        quit_bar.assert_called()
        titles = [call.args[0] for call in imshow.call_args_list]
        self.assertIn("BrowGuard preview (q to quit)", titles)

    def test_q_in_off_state_quits_and_releases(self):
        cap = FakeCap()
        guard = _guard(show_preview=True, fps_limit=30)
        guard.enabled = False
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ) as destroy, mock.patch.object(main.cv2, "waitKey", return_value=ord("q")), mock.patch.object(
            main.cv2, "imshow"
        ) as imshow, mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive())
        self.assertFalse(guard.running)
        self.assertGreaterEqual(cap.release_calls, 1)
        destroy.assert_called()
        titles = [call.args[0] for call in imshow.call_args_list]
        self.assertIn("BrowGuard preview (q to quit)", titles)

    def test_keyboardinterrupt_releases_camera(self):
        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)

        def boom(*a, **k):
            raise KeyboardInterrupt()

        cap.read = boom
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ) as destroy, mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            guard.run()
        self.assertGreaterEqual(cap.release_calls, 1)
        destroy.assert_called()


FRAC_PATH = "/tmp/browguard_frac"


def _read_frac():
    try:
        return Path(FRAC_PATH).read_text()
    except OSError:
        return None


def _write_frac(value):
    Path(FRAC_PATH).write_text(str(value))


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t
        self._real_sleep = time.sleep

    def time(self):
        return self.t

    def sleep(self, seconds):
        self.t += max(0.0, float(seconds))
        self._real_sleep(0)


class DetectionLogicTest(unittest.TestCase):
    def setUp(self):
        _write_frac("0")

    def tearDown(self):
        _write_frac("0")

    def _run_with_detector(self, detector, stop_when, timeout=2.0, **cfg):
        clock = FakeClock()
        guard = _guard(show_preview=False, fps_limit=30, persist_seconds=2.0, **cfg)
        guard.min_hand_brow_distance = detector
        alarms = []

        def fake_alarm():
            alarms.append(clock.t)
            guard.running = False

        guard.alarm = fake_alarm
        cap = FakeCap()
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch.object(main.time, "time", side_effect=clock.time), mock.patch.object(
            main.time, "sleep", side_effect=clock.sleep
        ), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if stop_when(guard, clock, alarms):
                    break
                time.sleep(0.01)
            guard.running = False
            thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive(), "guard.run() did not exit")
        return guard, clock, alarms

    def test_pinch_in_zone_triggers_alarm_after_persist(self):
        def detector(frame):
            return 0.10, 0.10, (0.50, 0.40)

        guard, clock, alarms = self._run_with_detector(
            detector,
            lambda g, c, a: bool(a) or c.t >= 1003.0,
        )
        self.assertTrue(alarms, "pinch held in zone should alarm")
        self.assertGreaterEqual(alarms[0] - 1000.0, 2.0)
        self.assertLess(alarms[0] - 1000.0, 2.5)

    def test_scratching_oscillation_resets_timer(self):
        xs = [0.40, 0.55]

        def detector(frame):
            detector.n = getattr(detector, "n", 0) + 1
            return 0.10, 0.40, (xs[detector.n % 2], 0.40)

        guard, clock, alarms = self._run_with_detector(
            detector,
            lambda g, c, a: bool(a) or c.t >= 1004.0,
        )
        self.assertFalse(alarms, "scratching should not alarm")
        self.assertIsNotNone(guard.state.in_zone_since)
        self.assertGreater(guard.state.in_zone_since, 1002.0)

    def test_still_hand_alarms_after_two_point_five_seconds(self):
        def detector(frame):
            return 0.10, 0.40, (0.50, 0.40)

        guard, clock, alarms = self._run_with_detector(
            detector,
            lambda g, c, a: bool(a) or c.t >= 1003.2,
        )
        self.assertTrue(alarms, "still hand in zone should alarm after 2.5s")
        self.assertGreaterEqual(alarms[0] - 1000.0, 2.5)
        self.assertLess(alarms[0] - 1000.0, 2.8)

    def test_frac_written_during_suspicious_pinch(self):
        seen = {"max": 0.0}

        def detector(frame):
            try:
                seen["max"] = max(seen["max"], float(_read_frac() or 0))
            except ValueError:
                pass
            return 0.10, 0.10, (0.50, 0.40)

        self._run_with_detector(
            detector,
            lambda g, c, a: seen["max"] > 0 or bool(a) or c.t >= 1001.5,
        )
        self.assertGreater(seen["max"], 0.0)

    def test_frac_reset_on_pause_lock_off_and_exit(self):
        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)
        guard.state.paused_until = time.time() + 30
        _write_frac("0.8")
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            deadline = time.time() + 2.0
            while time.time() < deadline and _read_frac() != "0":
                time.sleep(0.02)
            guard.running = False
            thread.join(timeout=2.0)
        self.assertEqual(_read_frac(), "0")

        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)
        _write_frac("0.8")
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=True), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            deadline = time.time() + 2.0
            while time.time() < deadline and _read_frac() != "0":
                time.sleep(0.02)
            guard.running = False
            thread.join(timeout=2.0)
        self.assertEqual(_read_frac(), "0")

        cap = FakeCap()
        guard = _guard(show_preview=True, fps_limit=30)
        guard.enabled = False
        _write_frac("0.8")
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main.cv2, "waitKey", return_value=-1), mock.patch.object(
            main, "screen_locked", return_value=False
        ), mock.patch.object(main, "_quit_menu_bar"), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            deadline = time.time() + 2.0
            while time.time() < deadline and _read_frac() != "0":
                time.sleep(0.02)
            guard.running = False
            thread.join(timeout=2.0)
        self.assertEqual(_read_frac(), "0")

        cap = FakeCap()
        guard = _guard(show_preview=False, fps_limit=30)
        guard.min_hand_brow_distance = lambda frame: (None, None, None)
        _write_frac("0.8")
        with mock.patch.object(main.cv2, "VideoCapture", return_value=cap), mock.patch.object(
            main.cv2, "destroyAllWindows"
        ), mock.patch.object(main, "screen_locked", return_value=False), mock.patch.object(
            main, "_quit_menu_bar"
        ), mock.patch("sys.stdout", new=io.StringIO()):
            thread = threading.Thread(target=guard.run, daemon=True)
            thread.start()
            time.sleep(0.1)
            guard.running = False
            thread.join(timeout=2.0)
        self.assertEqual(_read_frac(), "0")


if __name__ == "__main__":
    unittest.main()
