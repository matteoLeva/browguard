# BrowGuard

BrowGuard is a small macOS prototype that watches the webcam and raises an alarm when your hand gets close to your eyebrows, temples/ears, or beard.

It runs entirely on your Mac. Face and hand tracking use [MediaPipe](https://github.com/google-ai-edge/mediapipe) Face Mesh and Hands, and the app makes no network calls.

## What it does

- Reads the built-in (or selected) webcam and mirrors the image like a selfie.
- Tracks one face and up to two hands in each frame.
- Measures the distance between the fingertips/wrist and three zones of the face:
  - **eyebrows**
  - **temples and ears**
  - **beard** (chin and jaw)
- The distance is normalized by the width of the face, so it stays roughly stable when you move closer to or farther from the camera.
- If a hand stays inside the threshold for at least `persist_seconds`, BrowGuard triggers an **alarm**:
  - it shows the desktop, hiding all windows (the macOS "Show Desktop" shortcut, F11);
  - it plays one of the robotic R2-D2-style sounds in [`sounds/`](sounds/) at full volume, rotating through the six files;
  - it prints the next alert phrase in the Terminal, rotating through the configurable `phrases` list.
- After an alarm there is a pause of `cooldown_seconds` before another one can fire.
- A live **preview** window shows the camera feed, the current distance (`dist=...`), and a clickable **ON/OFF** button in the top-right corner.

## Why it exists

Some people repeatedly pull or pluck their eyebrows, eyelashes, hair, or beard, often without noticing. This is known as **trichotillomania** and belongs to the group of body-focused repetitive behaviors (BFRBs).

BrowGuard is an experiment in gentle, immediate awareness: the moment a hand lingers near one of those areas, the screen clears and a sound plays, which can help you notice the habit and interrupt it.

## Privacy

- **100% local.** All video processing happens on your Mac.
- **Zero network.** The app makes no network requests and sends no data anywhere.
- **No recordings.** Camera frames are analyzed in memory and are never saved or uploaded.
- The only file the app writes is `config.json`, and only if you change settings from the optional menu bar (see below).

## Requirements

- **macOS** (the alarm uses `osascript`, `afplay`, and the F11 "Show Desktop" shortcut).
- **Python 3.11** (for example from Homebrew: `brew install python@3.11`).
- A webcam.
- Tkinter is optional and only used for a short red flash overlay; the standard python.org builds include it.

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

Keep the `sounds/` folder next to `main.py`: the alarm plays `sounds/r2d2-0.wav` … `sounds/r2d2-5.wav`.

To quit, press **Ctrl+C** in the Terminal. Pressing **q** in the preview window only closes the preview; detection keeps running.

## macOS permissions

macOS will ask for these the first time they are needed. You can also grant them manually in **System Settings → Privacy & Security**:

1. **Camera** — open **Camera** and enable the app that runs BrowGuard (usually **Terminal**, or iTerm, or your editor's terminal). Without it the preview stays black and nothing is detected.
2. **Accessibility** — open **Accessibility** and enable the same app (Terminal, iTerm, …). This lets BrowGuard send the F11 "Show Desktop" keystroke that hides your windows during an alarm. Without it, the sound still plays but the windows are not hidden.

If macOS asks whether the app may control "System Events", allow it.

## Configuration and threshold tuning

Settings live in [`config.json`](config.json) next to `main.py`. Edit it and restart the app.

| Key | Default in `config.json` | Meaning |
| --- | --- | --- |
| `threshold` | `0.18` | Distance between hand and face zone, divided by face width, below which the hand counts as "in zone". |
| `persist_seconds` | `1.2` | How long the hand must stay in zone before the alarm fires. |
| `cooldown_seconds` | `12` | Minimum pause between two alarms. |
| `phrases` | list of 6 generic English/Italian phrases | Alert phrases printed in the Terminal on each alarm, in rotation. |
| `camera_index` | `0` | Camera to use (`0` is usually the built-in webcam). |
| `fps_limit` | `15` | Maximum processed frames per second, to save battery. |
| `show_preview` | `true` | Open the preview window at startup. |
| `sound_file` | system sound | Kept for compatibility; the alarm currently plays the files in `sounds/`. |
| `volume` | `0.5` | Kept for compatibility; the alarm sounds are currently played at full volume. |

Tuning tips:

- **Too many false alarms** (for example when you adjust glasses or rest your chin on your hand): lower `threshold` to `0.12`–`0.15`, or raise `persist_seconds`.
- **The alarm does not trigger** when your hand is clearly at your eyebrows or beard: raise `threshold` to `0.22`–`0.25`, or lower `persist_seconds`.
- Watch the `dist=` value in the preview to see typical values for your setup.

### Alert phrases

The phrases are generic and can be changed freely, in any language:

```json
"phrases": [
  "Stop! Hands away from your face",
  "Mani giù, per favore"
]
```

If `phrases` is missing or empty, the built-in default list is used.

## ON/OFF toggle

The preview window has an **ON/OFF** button in the top-right corner:

- **ON** (green): detection is active.
- **OFF** (red): click the button to switch off. BrowGuard **releases the camera**, so the green camera LED turns off, and shows a black screen labeled "fotocamera spenta" (camera off) with a red **OFF** button.
- Click the button again to switch back **ON**; the camera is reopened automatically.

## Optional menu bar

If the `rumps` package is installed, BrowGuard also shows a menu bar icon with pause, preview, sensitivity, and cooldown controls. `rumps` is not part of `requirements.txt`; without it the app runs from the Terminal.

## Known limitations

- Prototype quality: thresholds depend on lighting, camera angle, and distance, and need tuning per person and setup.
- Only one face is tracked. Other people in front of the camera can confuse detection.
- A hand passing near the face for other reasons (glasses, drinking, scratching) can trigger a false alarm; `persist_seconds` reduces this.
- Hands or face partly out of frame, strong backlighting, or a covered camera reduce accuracy.
- Zones are approximated from face landmarks; the app does not know whether you are actually pulling hair.
- Showing the desktop depends on the F11 shortcut and Accessibility permission, and on your Mission Control settings.
- If another app (for example a video call) is using the camera, BrowGuard waits and retries.
- macOS only.

## Disclaimer

**BrowGuard is not a medical device.** It is an experimental awareness tool and is not intended to diagnose, treat, cure, or prevent trichotillomania or any other condition. It is not a substitute for professional medical or psychological care. If you struggle with hair pulling or related behaviors, please consult a qualified healthcare professional.

## License

[MIT](LICENSE)
