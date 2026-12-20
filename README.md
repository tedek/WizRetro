# WizRetro

*English · [Polski](README.pl.md)*

A retro music visualizer in Python (pygame). Three glowing orbs react to the bass, mid and high bands. Electric discharges jump between them across a neon 3D grid that scrolls into the distance. It listens to whatever is playing on the system (loopback), so it works with any player.

## Requirements

- Python 3.10 or newer
- `pygame`, `numpy`, `soundcard`
- Windows (WASAPI) or Linux with PulseAudio/PipeWire

## Install and run

### Windows

```powershell
pip install pygame numpy soundcard
python Wizualizacja.py
```

### Linux (Debian/Ubuntu)

```bash
sudo apt install python3 python3-venv libpulse0
python3 -m venv .venv
. .venv/bin/activate
pip install pygame numpy soundcard
python Wizualizacja.py
```

It runs in **light mode** by default: it renders at 960×540 and 30 FPS, and the window scales to your screen. For full quality (1280×720, 60 FPS), use:

```bash
python Wizualizacja.py --full
```

## Controls

| Key | Action |
|---|---|
| ↑ / ↓ | audio sensitivity (0.2–3.0) |
| → / ← | effect intensity (0–2.0) |
| 0 | reset sensitivity and intensity to 0.6 |
| Space, 1, 2, 3 | manual pulse (all / bass / mid / high) |
| H | show or hide the HUD |
| F11 | fullscreen |
| Esc | quit |

Other settings, such as colors, dust, and the flicker and glow of the discharges, are constants at the top of `Wizualizacja.py`.

## Inspiration and credits

WizRetro is inspired by **Spec'n'Hopp 1.1**, a visualization plugin for the Sonique media player written in 2000 by **Robert Wenzel (CoR)**. We came across it through [Soniqueviewer](https://github.com/juanmv94/Soniqueviewer) by **juanmv94**, which runs classic Sonique plugins without the player itself.

WizRetro is independent code written from scratch in Python. It contains no code or graphics from the original plugin or from Soniqueviewer, only the general mood. Thanks to both authors for the inspiration.

Sonique is a name owned by its respective owners. This project is not affiliated with them.

## License

MIT, see [LICENSE](LICENSE).
