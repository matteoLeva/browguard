# BrowGuard

BrowGuard is a small macOS prototype that watches the webcam and raises an alarm when a thumb-index pinch, or a still hand, stays near your eyebrows, temples, or beard.

It runs entirely on your Mac. Face and hand tracking use [MediaPipe](https://github.com/google-ai-edge/mediapipe) Face Mesh and Hands, and the app makes no network calls.

## What it does

- Reads the built-in (or selected) webcam and mirrors the image like a selfie.
- Tracks one face and up to two hands in each frame.
- Measures the distance between the fingertips/wrist and three zones of the face:
  - **eyebrows**
  - **temples and ears**
  - **beard** (chin and jaw)
- The distance is normalized by the width of the face, so it stays roughly stable when you move closer to or farther from the camera.
- After a hand stays inside the threshold for `persist_seconds`, BrowGuard decides whether the gesture looks like pulling:
  - a **thumb-index pinch** (`pinch < 0.25`) held in zone triggers the alarm;
  - a **still hand** in zone for **2.5 seconds** also triggers the alarm;
  - **scratching** (four or more horizontal reversals) resets the timer instead of alarming, unless a pinch is also present.
- On alarm, BrowGuard:
  - plays one of the robotic R2-D2-style sounds in [`sounds/`](sounds/) at the configured `volume`, rotating through the six files;
  - prints the next alert phrase in the Terminal, rotating through the configurable `phrases` list;
  - if `"hide_windows": true` is set in `config.json`, it also shows the desktop, hiding all windows (the macOS "Show Desktop" shortcut, F11). This is off by default.
- After an alarm there is a pause of `cooldown_seconds` before another one can fire.
- A live **preview** window shows the camera feed, the current distance (`dist=...`), and a clickable **ON/OFF** button in the top-right corner.
- An optional companion overlay (`notch.py`) can show a countdown under the MacBook notch while a suspicious pinch is held.

## Why it exists

Some people repeatedly pull or pluck their eyebrows, eyelashes, hair, or beard, often without noticing. This is known as **trichotillomania** and belongs to the group of body-focused repetitive behaviors (BFRBs).

BrowGuard is an experiment in gentle, immediate awareness: when a pinch or a lingering still hand is detected near those areas, a sound plays, which can help you notice the habit and interrupt it.

## Dynamic Island notch overlay (`notch.py`)

`notch.py` is a companion process that draws a black pill just below the MacBook notch. While a suspicious thumb-index pinch is held in the target zone, the pill shows **GIU LE MANI!** and a red countdown bar. If you pull your hand away before the bar fills, the overlay disappears and the alarm does not fire. When the bar is full, the label switches to **STOP!**.

`main.py` writes the current countdown fraction to `/tmp/browguard_frac`. `notch.py` reads that file with Tkinter and hides itself when the value is `0`. Start the overlay in a second terminal:

```bash
python notch.py
```

Keep `main.py` running in the first terminal. The overlay uses Tkinter; the standard python.org builds include it. Homebrew Python may need `brew install python-tk@3.11`.

On pause, lock, OFF, or exit, `main.py` writes `0` so the overlay does not stay stuck on screen.

## Smart pinch and anti-scratch detection

The alarm is meant to fire on pulling, not on every hand that happens to be near the face.

- A hand is **in zone** when the normalized distance is below `threshold` (default `0.18`).
- A **pinch** is a thumb-index distance below `0.25` of the face width.
- After the hand has been in zone for `persist_seconds` (default `2.0` s), BrowGuard alarms if a pinch is held.
- If the hand stays still in zone for **2.5 seconds**, BrowGuard also alarms, even without a pinch.
- **Scratching** is detected when the index finger reverses horizontal direction at least four times in the recent position history. If that happens and the hand is not pinching, the in-zone timer resets.

This reduces false positives from resting your cheek on your fist, thinking with your chin on your hand, covering your mouth, or adjusting glasses.

## ON/OFF toggle

The preview window has an **ON/OFF** button in the top-right corner:

- **ON** (green): detection is active.
- **OFF** (red): click the button to switch off. BrowGuard **releases the camera**, so the green camera LED turns off, and shows a black screen labeled "fotocamera spenta" (camera off) with a red **OFF** button.
- Click the button again to switch back **ON**; the camera is reopened automatically.

The same camera release happens while BrowGuard is paused or the screen is locked.

## Robotic R2-D2 alarm sounds

On each alarm, BrowGuard plays one of `sounds/r2d2-0.wav` … `sounds/r2d2-5.wav` with `afplay`. The default volume is full (`"volume": 1.0`). You can set `volume` anywhere from `0.0` (silent) to `1.0` (full). Keep the `sounds/` folder next to `main.py`.

## Personal profile training (`train.py`)

`train.py` builds a local profile from example clips of the pulling gesture:

1. Create a `dataset/` folder next to `train.py`.
2. Put short `.mov`, `.mp4`, or `.m4v` clips of the gesture in `dataset/`.
3. Run `python train.py`.

The script extracts hand and face landmark features (hand-to-zone distance, thumb-index pinch, hand position relative to the face, and finger curl) and writes `profile.json`. All of this stays on your Mac. Both `dataset/` and `profile.json` are listed in `.gitignore` because they are personal data.

`train.py` currently generates `profile.json`. `main.py` does not yet load that file automatically; live detection still uses the pinch, still-hand, and anti-scratch rules above.

## Privacy

- **100% local.** All video processing happens on your Mac.
- **Zero network.** The app makes no network requests and sends no data anywhere.
- **No recordings.** Camera frames are analyzed in memory and are never saved or uploaded.
- **Webcam released when idle.** The camera is closed (green LED off) when BrowGuard is switched **OFF**, paused, the screen is locked, or the app is quit.
- **Camera permission only, by default.** BrowGuard does not need Accessibility permission unless you opt in to hiding windows.
- `main.py` writes `/tmp/browguard_frac`, a single number used by the optional notch overlay. It does not contain images or landmarks.
- `config.json` is written only if you change settings from the optional menu bar (see below).
- Training clips in `dataset/` and the generated `profile.json` stay on disk only if you create them, and they are gitignored.

## Requirements

- **macOS** (the alarm uses `afplay`; hiding windows, when enabled, uses `osascript` and the F11 "Show Desktop" shortcut).
- **Python 3.11** (for example from Homebrew: `brew install python@3.11`).
- A webcam.
- **Tkinter**, if you run `notch.py`.

## Installation

```bash
git clone https://github.com/matteoLeva/browguard.git
cd browguard

python3.11 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
# equivalent minimum: pip install mediapipe==0.10.21 opencv-python

python main.py
```

Alternatively, `bash run.sh` creates the virtual environment, installs `requirements.txt`, and starts the app. `run.sh` uses whatever `python3` is on your PATH, so make sure it is Python 3.11.

To show the notch overlay, run `python notch.py` in a second terminal while `main.py` is running.

To quit, press **q** in the preview window or **Ctrl+C** in the Terminal. Either action stops the app and releases the camera.

## macOS permissions

macOS will ask for these the first time they are needed. You can also grant them manually in **System Settings → Privacy & Security**:

1. **Camera** (required) — open **Camera** and enable the app that runs BrowGuard (usually **Terminal**, or iTerm, or your editor's terminal). Without it the preview stays black and nothing is detected.
2. **Accessibility** (optional) — needed only if you set `"hide_windows": true` in `config.json`. Open **Accessibility** and enable the same app (Terminal, iTerm, …). This lets BrowGuard send the F11 "Show Desktop" keystroke that hides your windows during an alarm.

`hide_windows` is off by default because granting Accessibility to Terminal (or iTerm) gives broad control of your Mac to any script you run there. Leave it off unless you specifically want windows hidden on each alarm and accept that permission.

If you enable window hiding and macOS asks whether the app may control "System Events", allow it.

## Configuration and tuning

Settings live in [`config.json`](config.json) next to `main.py`. Edit it and restart the app.

| Key | Default in `config.json` | Meaning |
| --- | --- | --- |
| `threshold` | `0.18` | Distance between hand and face zone, divided by face width, below which the hand counts as "in zone". |
| `persist_seconds` | `2.0` | How long a pinch must stay in zone before the alarm can fire. |
| `cooldown_seconds` | `12` | Minimum pause between two alarms. |
| `phrases` | list of 6 generic English/Italian phrases | Alert phrases printed in the Terminal on each alarm, in rotation. |
| `camera_index` | `0` | Camera to use (`0` is usually the built-in webcam). |
| `fps_limit` | `15` | Maximum processed frames per second, to save battery. |
| `show_preview` | `true` | Open the preview window at startup. |
| `hide_windows` | `false` | If `true`, hide all windows (F11 Show Desktop) on each alarm. Requires Accessibility permission. |
| `volume` | `1.0` | Alarm playback volume from `0.0` (silent) to `1.0` (full). Passed to `afplay -v`. |

Tuning tips:

- **Too many false alarms** (for example when you adjust glasses or rest your chin on your hand): lower `threshold` to `0.12`–`0.15`, or raise `persist_seconds`.
- **The alarm does not trigger** when you are clearly pinching at your eyebrows or beard: raise `threshold` to `0.22`–`0.25`, or lower `persist_seconds`.
- Watch the `dist=` value in the preview to see typical values for your setup.
- A still, open hand in zone still alarms after 2.5 seconds, even if `persist_seconds` is shorter.

### Alert phrases

The phrases are generic and can be changed freely, in any language:

```json
"phrases": [
  "Stop! Hands away from your face",
  "Mani giù, per favore"
]
```

If `phrases` is missing or empty, the built-in default list is used.

## Quitting

Press **q** in the preview window (whether BrowGuard is ON or OFF) or **Ctrl+C** in the Terminal. The app exits and releases the camera. If the optional menu bar is running, it quits as well.

## Optional menu bar

If the `rumps` package is installed, BrowGuard also shows a menu bar icon with pause, preview, sensitivity, and cooldown controls. `rumps` is not part of `requirements.txt`; without it the app runs from the Terminal.

## Known limitations

- Prototype quality: thresholds depend on lighting, camera angle, and distance, and need tuning per person and setup.
- Only one face is tracked. Other people in front of the camera can confuse detection.
- Pinch detection uses a fixed thumb-index threshold (`0.25`). A tight grip that is not a pull can still look like a pinch.
- The still-hand fallback (2.5 seconds) can alarm if a hand rests near the face without scratching or pinching.
- Scratching is inferred from horizontal reversals of the index finger; other repetitive motions may not reset the timer.
- `train.py` writes `profile.json`, but `main.py` does not load that profile yet.
- The notch overlay is a separate Tkinter process and only updates while `main.py` is writing `/tmp/browguard_frac`.
- Hands or face partly out of frame, strong backlighting, or a covered camera reduce accuracy.
- Zones are approximated from face landmarks; the app does not know whether you are actually pulling hair.
- Showing the desktop is optional (`hide_windows`) and depends on the F11 shortcut, Accessibility permission, and your Mission Control settings.
- If another app (for example a video call) is using the camera, BrowGuard waits and retries.
- macOS only.

## Disclaimer

**BrowGuard is not a medical device.** It is an experimental awareness tool and is not intended to diagnose, treat, cure, or prevent trichotillomania or any other condition. It is not a substitute for professional medical or psychological care. If you struggle with hair pulling or related behaviors, please consult a qualified healthcare professional.

## License

[MIT](LICENSE)
