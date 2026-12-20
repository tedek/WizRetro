# WizRetro

*[English](README.md) · Polski*

Retro wizualizacja muzyki w Pythonie (pygame). Trzy świecące kule reagują na bas, środek i górę pasma. Między nimi przeskakują wyładowania elektryczne po neonowej siatce 3D, która przesuwa się w głąb ekranu. Program słucha dźwięku, który właśnie gra w systemie (loopback), więc działa z każdym odtwarzaczem.

## Wymagania

- Python 3.10 lub nowszy
- `pygame`, `numpy`, `soundcard`
- Windows (WASAPI) albo Linux z PulseAudio/PipeWire

## Instalacja i uruchomienie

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

Domyślnie program działa w **trybie lekkim**: renderuje w 960×540 i 30 FPS, a okno skaluje się do ekranu. Pełną jakość (1280×720, 60 FPS) włącza flaga `--full` (działa też `--pelny`):

```bash
python Wizualizacja.py --full
```

## Sterowanie

| Klawisz | Działanie |
|---|---|
| ↑ / ↓ | czułość na dźwięk (0,2–3,0) |
| → / ← | siła efektu (0–2,0) |
| 0 | reset czułości i siły do 0,6 |
| Spacja, 1, 2, 3 | ręczny impuls (wszystkie / bas / środek / góra) |
| H | pokaż lub ukryj HUD |
| F11 | pełny ekran |
| Esc | wyjście |

Pozostałe parametry, takie jak kolory, pyłki, migotanie i poświata wyładowań, są opisane w stałych na początku pliku `Wizualizacja.py`.

## Inspiracja i podziękowania

Wizualizacja jest inspirowana wtyczką **Spec'n'Hopp 1.1** do odtwarzacza Sonique, którą w 2000 roku napisał **Robert Wenzel (CoR)**. Poznaliśmy ją dzięki projektowi [Soniqueviewer](https://github.com/juanmv94/Soniqueviewer) autorstwa **juanmv94**, który pozwala uruchamiać dawne wtyczki Sonique bez samego odtwarzacza.

WizRetro to niezależny kod napisany od zera w Pythonie. Nie zawiera kodu ani plików graficznych z oryginalnej wtyczki ani z Soniqueviewer. Wzięliśmy z nich tylko ogólny klimat. Dziękujemy autorom za inspirację.

Nazwa Sonique należy do jej właścicieli. Ten projekt nie jest z nimi powiązany.

## Licencja

MIT — zobacz plik [LICENSE](LICENSE).
