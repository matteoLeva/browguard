#!/usr/bin/env python3
"""
BrowGuard — prototipo locale macOS.
Rileva una mano vicino alle sopracciglia con MediaPipe Face Mesh + Hands.
Nessun dato lascia il Mac: tutto gira in locale.
"""
import json, math, os, plistlib, subprocess, sys, threading, time
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

import cv2
import mediapipe as mp

BASE = Path(__file__).parent
CONFIG_PATH = BASE / "config.json"

PHRASES_DEFAULT = ["Stop! Hands away from your face", "STOP",
                   "Hands down, please", "Mani giù, per favore",
                   "Lascia stare le sopracciglia", "Basta così..."]

DEFAULTS = {
    "camera_index": 0,
    "threshold": 0.18,          # distanza mano-sopracciglia / larghezza viso
    "persist_seconds": 2.0,     # tempo minimo in zona prima dell'allarme
    "cooldown_seconds": 12,     # pausa dopo un allarme
    "volume": 1.0,              # 0..1 (afplay -v)
    "hide_windows": False,      # opt-in: F11 Show Desktop (needs Accessibility)
    "show_preview": True,
    "fps_limit": 15,            # risparmio batteria
    "phrases": PHRASES_DEFAULT, # frasi di allarme (lista di testi)
}

PREVIEW_TITLE = "BrowGuard preview (q to quit)"

# Landmark sopracciglia MediaPipe Face Mesh (468 punti)
LEFT_BROW = [70, 63, 105, 66, 107]
RIGHT_BROW = [336, 296, 334, 293, 300]
# Tempie/orecchie e barba (mento/mascella)
TEMPLES_EARS = [234, 454, 127, 356, 93, 323]
BEARD = [152, 176, 400, 172, 397, 148, 377]
ZONES = LEFT_BROW + RIGHT_BROW + TEMPLES_EARS + BEARD
# Punte dita + polso MediaPipe Hands (21 punti)
HAND_POINTS = [4, 8, 12, 16, 20, 0]

_screen_lock_checked_at = 0.0
_screen_lock_cached = False


def load_config():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _alarm_volume(cfg):
    """Parse volume from config, clamp to [0.0, 1.0], fallback 0.5."""
    try:
        volume = float(cfg.get("volume", 0.5))
    except (TypeError, ValueError):
        volume = 0.5
    return max(0.0, min(1.0, volume))


def _screen_locked_now():
    """True if the macOS screen is locked. False on non-macOS or error."""
    if sys.platform != "darwin":
        return False
    try:
        from Quartz import CGSessionCopyCurrentDictionary
        d = CGSessionCopyCurrentDictionary()
        return bool(d and d.get("CGSSessionScreenIsLocked"))
    except Exception:
        pass
    try:
        raw = subprocess.check_output(
            ["ioreg", "-n", "Root", "-d1", "-a"],
            stderr=subprocess.DEVNULL,
        )
        data = plistlib.loads(raw)
        users = data.get("IOConsoleUsers") or []
        return any(
            isinstance(entry, dict) and entry.get("CGSSessionScreenIsLocked") == True
            for entry in users
        )
    except Exception:
        return False


def screen_locked():
    """True se lo schermo macOS è bloccato. Controllato al massimo ogni 2 secondi."""
    global _screen_lock_checked_at, _screen_lock_cached
    now = time.time()
    if now - _screen_lock_checked_at < 2.0:
        return _screen_lock_cached
    _screen_lock_checked_at = now
    try:
        _screen_lock_cached = bool(_screen_locked_now())
    except Exception:
        _screen_lock_cached = False
    return _screen_lock_cached


def _quit_menu_bar():
    """Quit the optional rumps menu bar app if it is running."""
    try:
        import rumps
    except ImportError:
        return
    try:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(rumps.quit_application)
    except Exception:
        try:
            rumps.quit_application()
        except Exception:
            pass


@dataclass
class State:
    paused_until: float = 0
    in_zone_since: Optional[float] = None
    last_alarm: float = 0
    show_preview: bool = False


class BrowGuard:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = State(show_preview=cfg["show_preview"])
        if not hasattr(mp, "solutions"):
            raise SystemExit(
                "MediaPipe troppo nuovo: manca mp.solutions. "
                "Reinstalla con: pip install -r requirements.txt")
        self.face = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1, refine_landmarks=False,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self.hands = mp.solutions.hands.Hands(
            max_num_hands=2, min_detection_confidence=0.5,
            min_tracking_confidence=0.5)
        self.running = True
        self.enabled = True

    # Frasi di allarme predefinite (solo stampate nel Terminale).
    # Sovrascrivibili con la chiave "phrases" in config.json.
    PHRASES = ["Stop! Hands away from your face", "STOP",
               "Hands down, please", "Mani giù, per favore",
               "Lascia stare le sopracciglia", "Basta così..."]

    def alarm(self):
        now = time.time()
        if now - self.state.last_alarm < self.cfg["cooldown_seconds"]:
            return
        self.state.last_alarm = now
        phrases = self.cfg.get("phrases") or self.PHRASES
        phrase = phrases[getattr(self, "_phrase_i", 0) % len(phrases)]
        self._phrase_i = getattr(self, "_phrase_i", 0) + 1
        print("ALLARME:", phrase, flush=True)
        if self.cfg.get("hide_windows", False):
            # Mostra scrivania: nasconde tutte le finestre (Mission Control F11)
            subprocess.Popen(["osascript", "-e",
                'tell application "System Events" to key code 103'])
        volume = _alarm_volume(self.cfg)
        # Voce del Mac a rotazione
        subprocess.Popen(["afplay", "-v", str(volume),
                          str(BASE / "sounds" / ("r2d2-%d.wav" % (self._phrase_i % 6)))])

    def min_hand_brow_distance(self, frame):
        """Distanza minima normalizzata mano->sopracciglia, o None."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        face_res = self.face.process(rgb)
        hand_res = self.hands.process(rgb)
        if not face_res.multi_face_landmarks or not hand_res.multi_hand_landmarks:
            return None, None, None
        lm = face_res.multi_face_landmarks[0].landmark
        brows = [(lm[i].x, lm[i].y) for i in ZONES]
        face_w = dist((lm[234].x, lm[234].y), (lm[454].x, lm[454].y)) or 1e-6
        best = None; pinch = None; pos = None
        for hand in hand_res.multi_hand_landmarks:
            thumb = (hand.landmark[4].x, hand.landmark[4].y)
            index = (hand.landmark[8].x, hand.landmark[8].y)
            pinch = dist(thumb, index) / face_w
            pos = index
            for i in HAND_POINTS:
                p = (hand.landmark[i].x, hand.landmark[i].y)
                d = min(dist(p, b) for b in brows) / face_w
                best = d if best is None else min(best, d)
        return best, pinch, pos

    def run(self):
        print("BrowGuard active. Press q in the preview window or Ctrl+C in Terminal to quit.",
              flush=True)
        cap = cv2.VideoCapture(self.cfg["camera_index"])
        frame_interval = 1.0 / max(1, self.cfg["fps_limit"])
        try:
            while self.running:
                start = time.time()
                if time.time() < self.state.paused_until or screen_locked():
                    if cap.isOpened():
                        cap.release()
                    try:
                        open("/tmp/browguard_frac","w").write("0")
                    except Exception:
                        pass
                    time.sleep(0.5); continue
                if not self.enabled:
                    if cap.isOpened():
                        cap.release()
                    try:
                        open("/tmp/browguard_frac","w").write("0")
                    except Exception:
                        pass
                    import numpy as np
                    frame = np.zeros((480,640,3), dtype=np.uint8)
                    cv2.rectangle(frame, (490,10), (630,60), (0,0,255), -1)
                    cv2.putText(frame, "OFF", (530,45), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,255,255), 3)
                    cv2.putText(frame, "fotocamera spenta", (180,250), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)
                    cv2.imshow(PREVIEW_TITLE, frame)
                    def _click2(event,x,y,flags,param):
                        if event == cv2.EVENT_LBUTTONDOWN and x > 490 and y < 60:
                            self.enabled = True
                            print("BrowGuard ON", flush=True)
                    cv2.setMouseCallback(PREVIEW_TITLE, _click2)
                    if cv2.waitKey(200) & 0xFF == ord("q"):
                        self.running = False
                        break
                    continue
                if not cap.isOpened():
                    cap = cv2.VideoCapture(self.cfg["camera_index"])
                ok, frame = cap.read()
                if not ok:
                    # Fotocamera occupata da un'altra app (call): aspetta.
                    time.sleep(2)
                    cap.release(); cap = cv2.VideoCapture(self.cfg["camera_index"])
                    continue
                frame = cv2.flip(frame, 1)
                d, pinch, pos = self.min_hand_brow_distance(frame)
                now = time.time()
                frac = 0
                suspicious = pinch is not None and pinch < 0.25
                if self.state.in_zone_since and suspicious:
                    frac = min(1.0, (time.time()-self.state.in_zone_since)/self.cfg["persist_seconds"])
                try:
                    open("/tmp/browguard_frac","w").write(str(frac))
                except Exception:
                    pass
                if self.enabled and d is not None and d < self.cfg["threshold"]:
                    if self.state.in_zone_since is None:
                        self.state.in_zone_since = now
                    elif now - self.state.in_zone_since >= self.cfg["persist_seconds"]:
                        hist = getattr(self, "_pos_hist", [])
                        hist.append(pos); self._pos_hist = hist[-15:]
                        reversals = 0
                        for a, b, c in zip(hist, hist[1:], hist[2:]):
                            if a and b and c and (b[0]-a[0])*(c[0]-b[0]) < 0:
                                reversals += 1
                        scratching = reversals >= 4
                        pinching = pinch is not None and pinch < 0.25
                        still_long = now - self.state.in_zone_since >= 2.5
                        if scratching and not pinching:
                            self.state.in_zone_since = now  # è una grattata, reset
                        elif pinching or still_long:
                            self.alarm()
                            self.state.in_zone_since = None
                else:
                    self.state.in_zone_since = None
                if self.state.show_preview:
                    label = f"dist={d:.2f}" if d is not None else "no hand/face"
                    cv2.putText(frame, label, (20, 40), cv2.FONT_HERSHEY_SIMPLEX,
                                1, (0, 0, 255), 2)
                    h, w = frame.shape[:2]
                    color = (0,200,0) if self.enabled else (0,0,255)
                    cv2.rectangle(frame, (w-150,10), (w-10,60), color, -1)
                    cv2.putText(frame, "ON" if self.enabled else "OFF", (w-110,45),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,255,255), 3)
                    cv2.imshow(PREVIEW_TITLE, frame)
                    def _click(event,x,y,flags,param):
                        if event == cv2.EVENT_LBUTTONDOWN and x > w-150 and y < 60:
                            self.enabled = not self.enabled
                            print("BrowGuard", "ON" if self.enabled else "OFF", flush=True)
                    cv2.setMouseCallback(PREVIEW_TITLE, _click)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        self.running = False
                        break
                elapsed = time.time() - start
                time.sleep(max(0, frame_interval - elapsed))
        except KeyboardInterrupt:
            pass
        finally:
            try:
                open("/tmp/browguard_frac","w").write("0")
            except Exception:
                pass
            cap.release()
            cv2.destroyAllWindows()
            _quit_menu_bar()


def run_with_tray(guard):
    """Menu bar macOS con rumps; fallback CLI se rumps manca."""
    try:
        import rumps
    except ImportError:
        print("rumps non installato: avvio senza menu bar. Ctrl+C per uscire.")
        guard.run(); return

    class App(rumps.App):
        def __init__(self):
            super().__init__("👁", quit_button="Esci")
            self.menu = ["Pausa/Riprendi", "Pausa 10 min",
                         "Mostra preview webcam", "Sensibilità +",
                         "Sensibilità -", "Cooldown +5s", "Cooldown -5s"]

        @rumps.clicked("Pausa/Riprendi")
        def toggle(self, _):
            s = guard.state
            s.paused_until = 0 if time.time() < s.paused_until else time.time() + 10**9

        @rumps.clicked("Pausa 10 min")
        def pause10(self, _):
            guard.state.paused_until = time.time() + 600

        @rumps.clicked("Mostra preview webcam")
        def preview(self, _):
            guard.state.show_preview = not guard.state.show_preview

        @rumps.clicked("Sensibilità +")
        def sens_up(self, _):
            guard.cfg["threshold"] = round(guard.cfg["threshold"] + 0.02, 3)
            save_config(guard.cfg)

        @rumps.clicked("Sensibilità -")
        def sens_down(self, _):
            guard.cfg["threshold"] = max(0.05, round(guard.cfg["threshold"] - 0.02, 3))
            save_config(guard.cfg)

        @rumps.clicked("Cooldown +5s")
        def cd_up(self, _):
            guard.cfg["cooldown_seconds"] += 5; save_config(guard.cfg)

        @rumps.clicked("Cooldown -5s")
        def cd_down(self, _):
            guard.cfg["cooldown_seconds"] = max(0, guard.cfg["cooldown_seconds"] - 5)
            save_config(guard.cfg)

    threading.Thread(target=guard.run, daemon=True).start()
    App().run()


if __name__ == "__main__":
    run_with_tray(BrowGuard(load_config()))
