import pygame
import math
import random
import sys
import threading
import warnings
import numpy as np
import soundcard as sc

# Chwilowe przerwy w nagraniu (program na moment nie nadążył odebrać dźwięku) są niegroźne — bez spamu w konsoli
warnings.filterwarnings("ignore", message="data discontinuity in recording")

# --- KONFIGURACJA ---
WIDTH, HEIGHT = 1280, 720
FPS = 60

# Parametry audio / FFT
SAMPLE_RATE = 48000
BLOCK_SIZE = 1024

# Pasma: (min_hz, max_hz)
BANDS = [
    (40, 190),      # 0: BAS
    (250, 2200),    # 1: ŚRODEK
    (2500, 12000),  # 2: GÓRA
]

# Parametry kamery i siatki 3D
FOV = 620
GRID_HALF_X = 28      # Zasięg siatki na boki względem kamery
GRID_Z_MIN = 2
GRID_Z_MAX = 32
SCROLL_SPEED = 4.2
NUM_DUST = 65
DUST_COLOR = (170, 220, 255)
DUST_MAX_BRIGHTNESS = 0.32   # jasność najbliższych pyłków (0-1) — mniejsza = subtelniej
DUST_SIZE = 0.16             # średnica rozmytej plamki względem skali perspektywy
DUST_LEVELS = 8              # ile wariantów jasności przygotować (mgła z odległością)

# Sterowanie na żywo: strzałki GÓRA/DÓŁ = czułość audio, LEWO/PRAWO = siła efektu, 0 = reset
SENSITIVITY_DEFAULT = 0.6
SENSITIVITY_RANGE = (0.2, 3.0)
INTENSITY_DEFAULT = 0.6
INTENSITY_RANGE = (0.0, 2.0)
ADJUST_STEP = 0.1

# Charakter wyładowań: migotanie, błyski, poświata (bloom) i rozgałęzienia
ARC_FLICKER = (0.55, 1.0)    # losowa jasność łuku w każdej klatce (min, max)
ARC_FLASH_CHANCE = 0.03      # szansa na błysk na klatkę (rośnie z energią dźwięku)
ARC_BRANCH_CHANCE = 0.35     # szansa na krótką odnogę od łuku
BLOOM_STRENGTH = 0.30        # bazowa jasność rozmytej poświaty wokół piorunów
BLOOM_FLASH_BOOST = 0.45     # dodatkowa poświata w chwili błysku
BLOOM_SIZE = 0.9             # średnica poświaty względem skali perspektywy (rośnie z energią i błyskiem)

# Tryb lekki (domyślny): mniejsza rozdzielczość renderowania (okno i tak skaluje się do ekranu), 30 FPS, mniej pyłków.
# Pełna jakość 1280x720 / 60 FPS: python Wizualizacja.py --pelny
LIGHT_MODE = "--pelny" not in sys.argv
if LIGHT_MODE:
    WIDTH, HEIGHT = 960, 540
    FPS = 30
    NUM_DUST = 40
FOV = FOV * WIDTH / 1280     # perspektywa niezależna od rozdzielczości
FRAME_SCALE = 60 / FPS       # efekty liczone „na klatkę” wyglądają tak samo przy innym FPS

# Paleta atmosferyczna
SKY_TOP_COLOR = (3, 5, 14)
HORIZON_COLOR = (16, 32, 58)
FLOOR_BG_COLOR = (3, 6, 14)
GRID_COLOR = (40, 100, 165)


class AudioAnalyzer:
    """Przechwytuje dźwięk systemowy (loopback) i liczy dynamiczną obwiednię w 3 pasmach FFT."""
    def __init__(self):
        self.levels = [0.0, 0.0, 0.0]
        self.sensitivity = SENSITIVITY_DEFAULT  # wzmocnienie sygnału przed progiem
        self.running = True
        self.active = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        try:
            default_speaker = sc.default_speaker()
            mic = sc.get_microphone(id=str(default_speaker.name), include_loopback=True)
        except Exception as e:
            print(f"[Audio] Brak loopback ({e}). Tryb ręczny: SPACJA / 1-3.")
            return

        freqs = np.fft.rfftfreq(BLOCK_SIZE, 1.0 / SAMPLE_RATE)
        masks = [(freqs >= lo) & (freqs <= hi) for lo, hi in BANDS]
        window = np.hanning(BLOCK_SIZE)

        # Peak follower: szybki atak, powolny opad (eliminuje przester na 100%)
        peaks = [1e-3, 1e-3, 1e-3]

        self.active = True
        print(f"[Audio] Nasłuch 3-pasmowy aktywny na: {default_speaker.name}")

        with mic.recorder(samplerate=SAMPLE_RATE, blocksize=BLOCK_SIZE) as recorder:
            while self.running:
                data = recorder.record(numframes=BLOCK_SIZE)
                if data.size == 0:
                    continue

                mono = np.mean(data, axis=1) if data.ndim > 1 else data
                if len(mono) < BLOCK_SIZE:
                    continue

                spectrum = np.abs(np.fft.rfft(mono * window))

                for idx in range(3):
                    energy = float(np.mean(spectrum[masks[idx]]))

                    if energy > peaks[idx]:
                        peaks[idx] = energy
                    else:
                        peaks[idx] = max(peaks[idx] * 0.992, 1e-4)

                    # Normalizacja do lokalnego szczytu + ekspander dynamiki
                    if peaks[idx] > 1e-4:
                        norm = energy / peaks[idx] * self.sensitivity
                        val = max(0.0, min(1.0, (norm - 0.15) / 0.85)) ** 1.65
                    else:
                        val = 0.0

                    # Szybki atak, płynny opad
                    if val > self.levels[idx]:
                        self.levels[idx] = val
                    else:
                        self.levels[idx] *= 0.84

    def stop(self):
        self.running = False


class Camera:
    """Kamera 3D z delikatnym, płynnym kołysaniem."""
    def __init__(self):
        self.x = 0.0
        self.y = 5.2
        self.z = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.roll = 0.0
        self._trig()

    def _trig(self):
        # Sinusy/cosinusy kątów liczone raz na klatkę, nie przy każdym rzutowanym punkcie
        self.cy, self.sy = math.cos(self.yaw), math.sin(self.yaw)
        self.cp, self.sp = math.cos(self.pitch), math.sin(self.pitch)
        self.cr, self.sr = math.cos(self.roll), math.sin(self.roll)

    def update(self, t):
        self.x = math.sin(t * 0.35) * 2.8
        self.y = 5.2 + math.sin(t * 0.55) * 0.6
        self.yaw = math.sin(t * 0.27) * 0.10
        self.pitch = -0.11 + math.sin(t * 0.23) * 0.04
        self.roll = math.sin(t * 0.31) * 0.10
        self._trig()

    def project(self, x, y, z):
        rx = x - self.x
        ry = y - self.y
        rz = z - self.z

        cy, sy = self.cy, self.sy
        x1 = rx * cy - rz * sy
        z1 = rx * sy + rz * cy

        cp, sp = self.cp, self.sp
        y2 = ry * cp - z1 * sp
        z2 = ry * sp + z1 * cp

        if z2 <= 0.5:
            return None

        cr, sr = self.cr, self.sr
        x3 = x1 * cr - y2 * sr
        y3 = x1 * sr + y2 * cr

        scale = FOV / z2
        sx = int(WIDTH / 2 + x3 * scale)
        sy = int(HEIGHT / 2 - y3 * scale)
        return sx, sy, scale


def make_glow_sprite(size, color, core_strength=0.85, halo_power=2.8):
    """Generuje w NumPy gładką teksturę radialnej poświaty (bez schodków) do BLEND_RGB_ADD."""
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    xx, yy = np.meshgrid(coords, coords)
    dist = np.sqrt(xx * xx + yy * yy)

    # Miękka aureola Gaussa schodząca idealnie do 0 na krawędzi
    falloff = np.clip(1.0 - dist, 0.0, 1.0)
    halo = falloff ** halo_power
    core = (np.clip(1.0 - dist * 3.4, 0.0, 1.0) ** 2.2) * core_strength

    r = np.clip(halo * color[0] + core * 255.0, 0, 255)
    g = np.clip(halo * color[1] + core * 255.0, 0, 255)
    b = np.clip(halo * color[2] + core * 255.0, 0, 255)

    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    return pygame.surfarray.make_surface(arr).convert()


def create_sky_background(width, height):
    """Czysty, gładki gradient tła z łuną na horyzoncie (rysowany bez powidoku)."""
    surf = pygame.Surface((width, height)).convert()
    horizon_y = int(height * 0.43)

    for y in range(height):
        if y < horizon_y:
            frac = (y / horizon_y) ** 1.7
            col = fade_color(HORIZON_COLOR, SKY_TOP_COLOR, frac)
        else:
            frac = ((y - horizon_y) / (height - horizon_y)) ** 0.7
            col = fade_color(FLOOR_BG_COLOR, HORIZON_COLOR, frac)
        pygame.draw.line(surf, col, (0, y), (width, y))
    return surf


class Orb:
    """Lewitująca sfera z pre-renderowanymi teksturami światła i odbić."""
    def __init__(self, phase_x, phase_z, speed, base_color, band_idx):
        self.phase_x = phase_x
        self.phase_z = phase_z
        self.speed = speed
        self.base_color = base_color
        self.band_idx = band_idx
        self.x = 0.0
        self.y = 2.0
        self.z = 12.0

        # Tekstury światła generowane raz przy starcie
        self.sprite_orb = make_glow_sprite(128, base_color, core_strength=0.95, halo_power=3.0)
        self.sprite_ref = make_glow_sprite(96, scale_color(base_color, 0.45), core_strength=0.15, halo_power=2.2)
        self.sprite_pool = make_glow_sprite(96, scale_color(base_color, 0.55), core_strength=0.0, halo_power=2.4)

    def update(self, t, band_level):
        self.x = math.sin(t * self.speed + self.phase_x) * 8.5
        self.z = 13.5 + math.cos(t * self.speed * 0.72 + self.phase_z) * 6.5
        self.y = 1.6 + math.sin(t * 2.0 + self.phase_x) * 0.55 + band_level * 2.3

    def nearest_grid_node(self, z_offset):
        gx = round(self.x)
        gz = max(GRID_Z_MIN, min(GRID_Z_MAX, round(self.z + z_offset)))
        return gx, gz


class DustMote:
    """Drobny pyłek lecący w przestrzeni 3D."""
    def __init__(self):
        self.reset(random_z=True)

    def reset(self, random_z=False):
        self.x = random.uniform(-18, 18)
        self.y = random.uniform(0.5, 9.0)
        self.z = random.uniform(GRID_Z_MIN, GRID_Z_MAX) if random_z else GRID_Z_MAX
        self.drift = random.uniform(-0.25, 0.25)

    def update(self, dt, speed):
        self.z -= dt * speed * 0.6
        self.x += dt * self.drift
        if self.z < GRID_Z_MIN:
            self.reset(random_z=False)


def scale_color(color, factor):
    return (
        min(255, max(0, int(color[0] * factor))),
        min(255, max(0, int(color[1] * factor))),
        min(255, max(0, int(color[2] * factor))),
    )


def blend_colors(c1, c2, w1, w2):
    total = w1 + w2
    if total <= 1e-6:
        return c1
    f1, f2 = w1 / total, w2 / total
    return (
        min(255, int(c1[0] * f1 + c2[0] * f2)),
        min(255, int(c1[1] * f1 + c2[1] * f2)),
        min(255, int(c1[2] * f1 + c2[2] * f2)),
    )


def fade_color(color, bg, factor):
    factor = max(0.0, min(1.0, factor))
    return (
        int(bg[0] + (color[0] - bg[0]) * factor),
        int(bg[1] + (color[1] - bg[1]) * factor),
        int(bg[2] + (color[2] - bg[2]) * factor),
    )


def generate_grid_path(start_node, end_node, min_x, max_x):
    cx, cz = start_node
    tx, tz = end_node
    path = [(cx, cz)]
    steps = 0
    max_steps = 55

    while (cx, cz) != (tx, tz) and steps < max_steps:
        steps += 1
        dx = tx - cx
        dz = tz - cz

        if random.random() < 0.14:
            if random.random() < 0.5:
                cx += random.choice([-1, 1])
            else:
                cz += random.choice([-1, 1])
        else:
            if dx != 0 and dz != 0:
                if random.random() < 0.5:
                    cx += 1 if dx > 0 else -1
                else:
                    cz += 1 if dz > 0 else -1
            elif dx != 0:
                cx += 1 if dx > 0 else -1
            elif dz != 0:
                cz += 1 if dz > 0 else -1

        cx = max(min_x, min(max_x, cx))
        cz = max(GRID_Z_MIN, min(GRID_Z_MAX, cz))
        path.append((cx, cz))

    return path


def draw_jagged_line_3d(surface, camera, p1, p2, glow_col, core_col, thickness=2, segments=4, jitter=0.18, branches=True):
    """Rysuje poszarpany łuk; zwraca rzutowane punkty [(x, y, skala)] (np. pod poświatę)."""
    points_2d = []
    projected = []
    for i in range(segments + 1):
        frac = i / segments
        x = p1[0] + (p2[0] - p1[0]) * frac
        y = p1[1] + (p2[1] - p1[1]) * frac
        z = p1[2] + (p2[2] - p1[2]) * frac
        if 0 < i < segments:
            x += random.uniform(-jitter, jitter)
            y += random.uniform(-jitter, jitter)
            z += random.uniform(-jitter, jitter)
        proj = camera.project(x, y, z)
        if proj:
            points_2d.append((proj[0], proj[1]))
            projected.append(proj)

    if len(points_2d) >= 2:
        if thickness > 1:
            pygame.draw.lines(surface, glow_col, False, points_2d, thickness)
        pygame.draw.aalines(surface, core_col, False, points_2d)
        if branches and len(points_2d) >= 3 and random.random() < ARC_BRANCH_CHANCE:
            draw_branch(surface, points_2d, glow_col)
    return projected


def draw_branch(surface, points_2d, color):
    """Krótka, przygaszona odnoga odchodząca od środka łuku (2D)."""
    i = random.randint(1, len(points_2d) - 2)
    (x0, y0), (x1, y1) = points_2d[i], points_2d[i + 1]
    seg_len = math.hypot(x1 - x0, y1 - y0) or 1.0
    ang = math.atan2(y1 - y0, x1 - x0) + random.choice((-1, 1)) * random.uniform(0.5, 1.1)
    length = seg_len * random.uniform(0.25, 0.6)
    pts = [(x0, y0)]
    for _ in range(2):
        a = ang + random.uniform(-0.45, 0.45)
        pts.append((pts[-1][0] + math.cos(a) * length / 2, pts[-1][1] + math.sin(a) * length / 2))
    pygame.draw.aalines(surface, scale_color(color, 0.7), False, pts)


class HaloPainter:
    """Rozmyta poświata wzdłuż piorunów: miękkie plamki (gotowe sprite'y) zamiast rozmywania całego ekranu."""
    def __init__(self):
        self.base = make_glow_sprite(64, (255, 255, 255), core_strength=0.0, halo_power=2.0)
        self.gray = {}   # średnica -> przeskalowany szary sprite
        self.tinted = {} # (kolor zaokrąglony, średnica) -> gotowy sprite (cache między klatkami)

    def _sprite(self, color, d):
        q = tuple(min(255, (c + 6) // 12 * 12) for c in color)
        spr = self.tinted.get((q, d))
        if spr is None:
            if len(self.tinted) > 1500:
                self.tinted.clear()
            g = self.gray.get(d)
            if g is None:
                g = self.gray[d] = pygame.transform.smoothscale(self.base, (d, d))
            spr = g.copy()
            spr.fill(q, special_flags=pygame.BLEND_RGB_MULT)
            self.tinted[(q, d)] = spr
        return spr

    def stroke(self, target, color, points, size_factor):
        """points: [(x, y, skala)] — plamki w punktach i w połowie między nimi, żeby poświata była ciągła."""
        if len(points) < 2 or max(color) == 0:
            return
        dense = []
        for a, b in zip(points, points[1:]):
            dense.append(a)
            dense.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2))
        dense.append(points[-1])
        for x, y, sc in dense:
            d = max(8, int(sc * size_factor) // 8 * 8)
            spr = self._sprite(color, d)
            target.blit(spr, (int(x) - d // 2, int(y) - d // 2), special_flags=pygame.BLEND_RGB_ADD)


_scaled_cache = {}


def blit_additive_scaled(target, sprite, center_pos, w, h):
    """Skaluje miękki sprite i nakłada go addytywnie w punkcie center_pos (przeskalowane wersje w cache)."""
    w, h = max(4, int(w) // 2 * 2), max(4, int(h) // 2 * 2)
    key = (id(sprite), w, h)
    scaled = _scaled_cache.get(key)
    if scaled is None:
        if len(_scaled_cache) > 3000:
            _scaled_cache.clear()
        scaled = _scaled_cache[key] = pygame.transform.smoothscale(sprite, (w, h))
    target.blit(scaled, (center_pos[0] - w // 2, center_pos[1] - h // 2), special_flags=pygame.BLEND_RGB_ADD)


def draw_hud(surface, orbs, pulses, font=None, sensitivity=1.0, intensity=1.0):
    bar_w, bar_max_h = 12, 64
    start_x, base_y = 20, HEIGHT - 20
    if font:
        text = f"Czułość {sensitivity:.1f}  (↑/↓)    Siła {intensity:.1f}  (←/→)    0 = reset"
        surface.blit(font.render(text, True, (120, 160, 200)), (start_x + 3 * (bar_w + 7) + 10, base_y - 16))
    for idx, orb in enumerate(orbs):
        x = start_x + idx * (bar_w + 7)
        h = max(2, int(pulses[idx] * bar_max_h))
        pygame.draw.rect(surface, (35, 50, 75), (x, base_y - bar_max_h, bar_w, bar_max_h), 1)
        pygame.draw.rect(surface, orb.base_color, (x, base_y - h, bar_w, h))


def main():
    pygame.init()
    fullscreen = False
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED)
    pygame.display.set_caption("Sonique Grid Discharge 3D - Additive Glow")
    clock = pygame.time.Clock()

    # 1. Czyste tło z gradientem horyzontu (zero brudnych artefaktów)
    sky_bg = create_sky_background(WIDTH, HEIGHT)

    # 2. Warstwa powidoku dla piorunów (wygaszana dokładnie do (0,0,0) przez BLEND_RGB_SUB)
    trail_surface = pygame.Surface((WIDTH, HEIGHT)).convert()
    trail_surface.fill((0, 0, 0))
    decay_surface = pygame.Surface((WIDTH, HEIGHT)).convert()
    decay_surface.fill(tuple(min(255, round(c * FRAME_SCALE)) for c in (14, 15, 18)))  # Prędkość zanikania śladu (wyższa = krótszy powidok)

    audio = AudioAnalyzer()
    camera = Camera()
    orbs = [
        Orb(0.0, 0.5, 0.85, (0, 210, 255), 0),    # BAS - cyjan
        Orb(2.1, 1.8, 1.10, (255, 55, 175), 1),   # ŚRODEK - magenta
        Orb(4.2, 3.3, 0.72, (90, 255, 130), 2),   # GÓRA - neonowa zieleń
    ]
    dust = [DustMote() for _ in range(NUM_DUST)]
    # Miękkie, rozmyte plamki pyłu (bez twardego rdzenia), w kilku poziomach jasności dla mgły
    dust_sprites = [
        make_glow_sprite(48, scale_color(DUST_COLOR, DUST_MAX_BRIGHTNESS * (i + 1) / DUST_LEVELS),
                         core_strength=0.0, halo_power=1.6)
        for i in range(DUST_LEVELS)
    ]

    t = 0.0
    scroll_z = 0.0
    pulses = [0.0, 0.0, 0.0]
    intensity = INTENSITY_DEFAULT
    flash = 0.0  # chwilowy błysk wyładowań (szybko gaśnie)
    halos = HaloPainter()
    halo_strokes = []  # (kolor, punkty, rozmiar) zbierane w trakcie rysowania łuków
    hud_font = pygame.font.SysFont("consolas,dejavusansmono,monospace", 15)
    show_hud = True
    running = True

    try:
        while running:
            dt = clock.tick(FPS) / 1000.0
            t += dt

            for idx in range(3):
                pulses[idx] = max(0.0, pulses[idx] - dt * 3.4)
                if audio.levels[idx] > pulses[idx]:
                    pulses[idx] = audio.levels[idx]

            # Siła efektu skaluje to, co widać; HUD pokazuje surowy poziom audio
            eff = [v * intensity for v in pulses]
            bass_pulse = eff[0]
            current_speed = SCROLL_SPEED + bass_pulse * 5.0
            scroll_z += dt * current_speed
            z_offset = scroll_z % 1.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_h:
                        show_hud = not show_hud
                    elif event.key == pygame.K_F11:
                        fullscreen = not fullscreen
                        flags = (pygame.FULLSCREEN | pygame.SCALED) if fullscreen else pygame.SCALED
                        screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
                    elif event.key == pygame.K_SPACE:
                        pulses = [1.0, 0.8, 0.8]
                    elif event.key == pygame.K_1:
                        pulses[0] = 1.0
                    elif event.key == pygame.K_2:
                        pulses[1] = 1.0
                    elif event.key == pygame.K_3:
                        pulses[2] = 1.0
                    elif event.key in (pygame.K_UP, pygame.K_DOWN):
                        step = ADJUST_STEP if event.key == pygame.K_UP else -ADJUST_STEP
                        lo, hi = SENSITIVITY_RANGE
                        audio.sensitivity = round(min(hi, max(lo, audio.sensitivity + step)), 2)
                    elif event.key in (pygame.K_RIGHT, pygame.K_LEFT):
                        step = ADJUST_STEP if event.key == pygame.K_RIGHT else -ADJUST_STEP
                        lo, hi = INTENSITY_RANGE
                        intensity = round(min(hi, max(lo, intensity + step)), 2)
                    elif event.key in (pygame.K_0, pygame.K_KP0):
                        audio.sensitivity = SENSITIVITY_DEFAULT
                        intensity = INTENSITY_DEFAULT

            camera.update(t)
            for orb in orbs:
                orb.update(t, eff[orb.band_idx])
            for mote in dust:
                mote.update(dt, current_speed)

            # --- KROK 1: Czyste tło z mgłą na horyzoncie ---
            screen.blit(sky_bg, (0, 0))

            # --- KROK 2: Nieskończona siatka z wygaszaniem w głąb (Z) i na boki (X) ---
            grid_boost = int(bass_pulse * 65)
            base_grid_col = (
                min(255, GRID_COLOR[0] + grid_boost),
                min(255, GRID_COLOR[1] + grid_boost),
                min(255, GRID_COLOR[2] + grid_boost),
            )

            cam_ix = int(round(camera.x))
            min_x, max_x = cam_ix - GRID_HALF_X, cam_ix + GRID_HALF_X

            # Linie podłużne (w głąb Z)
            z_slices = (GRID_Z_MIN, 7, 13, 20, 26, GRID_Z_MAX)
            for x in range(min_x, max_x + 1):
                x_fade = max(0.0, 1.0 - (abs(x - camera.x) / GRID_HALF_X) ** 1.8)
                if x_fade <= 0.02:
                    continue
                for k in range(len(z_slices) - 1):
                    z0, z1 = z_slices[k], z_slices[k + 1]
                    p_start = camera.project(x, 0, z0)
                    p_end = camera.project(x, 0, z1)
                    if p_start and p_end:
                        mid_z = (z0 + z1) * 0.5
                        z_fade = (1.0 - (mid_z - GRID_Z_MIN) / (GRID_Z_MAX - GRID_Z_MIN)) ** 1.5
                        col = scale_color(base_grid_col, x_fade * z_fade)
                        if col[2] > 4:
                            pygame.draw.line(screen, col, p_start[:2], p_end[:2], 1)

            # Linie poprzeczne (po X) podzielone na segmenty, żeby boki też rozpływały się w mgle
            x_step = 4
            for z in range(GRID_Z_MIN, GRID_Z_MAX + 1):
                z_pos = z - z_offset
                if z_pos < GRID_Z_MIN:
                    continue
                z_fade = (1.0 - (z_pos - GRID_Z_MIN) / (GRID_Z_MAX - GRID_Z_MIN)) ** 1.5
                if z_fade <= 0.02:
                    continue
                for x0 in range(min_x, max_x, x_step):
                    x1 = min(max_x, x0 + x_step)
                    mid_x = (x0 + x1) * 0.5
                    x_fade = max(0.0, 1.0 - (abs(mid_x - camera.x) / GRID_HALF_X) ** 1.8)
                    if x_fade <= 0.02:
                        continue
                    p_start = camera.project(x0, 0, z_pos)
                    p_end = camera.project(x1, 0, z_pos)
                    if p_start and p_end:
                        col = scale_color(base_grid_col, x_fade * z_fade)
                        if col[2] > 4:
                            pygame.draw.line(screen, col, p_start[:2], p_end[:2], 1)

            # --- KROK 3: Odbicia sfer pod podłogą i plamy światła na tafli (BLEND_RGB_ADD) ---
            for orb in sorted(orbs, key=lambda o: o.z, reverse=True):
                lvl = eff[orb.band_idx]

                # Plama światła na podłodze bezpośrednio pod sferą
                floor_proj = camera.project(orb.x, 0, orb.z)
                if floor_proj:
                    fx, fy, fscale = floor_proj
                    fw = fscale * (2.6 + lvl * 1.4)
                    fh = fw * 0.30
                    blit_additive_scaled(screen, orb.sprite_pool, (fx, fy), fw, fh)

                # Lustrzane odbicie sfery pod taflą (y -> -y)
                ref_proj = camera.project(orb.x, -orb.y, orb.z)
                if ref_proj:
                    rx, ry, rscale = ref_proj
                    size = rscale * (2.1 + lvl * 0.9)
                    blit_additive_scaled(screen, orb.sprite_ref, (rx, ry), size, size)

            # --- KROK 4: Warstwa wyładowań (czysty powidok przez odejmowanie RGB) ---
            trail_surface.blit(decay_surface, (0, 0), special_flags=pygame.BLEND_RGB_SUB)

            flash = max(0.0, flash - dt * 9.0)
            if random.random() < ARC_FLASH_CHANCE * FRAME_SCALE * (0.3 + max(eff) * 1.7) * min(1.0, intensity):
                flash = random.uniform(0.6, 1.0)

            halo_strokes.clear()
            halo_gain = (BLOOM_STRENGTH + flash * BLOOM_FLASH_BOOST) * min(1.5, intensity)

            pairs = [(0, 1), (1, 2), (2, 0)]
            for i, j in pairs:
                o1, o2 = orbs[i], orbs[j]
                e1, e2 = eff[o1.band_idx], eff[o2.band_idx]
                arc_energy = max(e1, e2)
                # Migotanie: każdy łuk w każdej klatce ma trochę inną jasność, błysk rozjaśnia wszystkie
                flick = random.uniform(*ARC_FLICKER) + flash * 0.45

                mixed_col = blend_colors(o1.base_color, o2.base_color, e1 + 0.15, e2 + 0.15)
                glow_col = scale_color(mixed_col, (0.28 + arc_energy * 0.55) * flick)
                core_col = scale_color(blend_colors(mixed_col, (255, 255, 255), 0.4, 0.6), (0.50 + arc_energy * 0.50) * flick)
                ref_col = scale_color(mixed_col, (0.14 + arc_energy * 0.22) * flick)
                halo_col = scale_color(mixed_col, halo_gain * (0.45 + arc_energy * 0.55) * flick)
                halo_size = BLOOM_SIZE * (0.8 + arc_energy * 0.7 + flash * 0.6)
                thickness = 1 + int(arc_energy * 2)

                node1 = o1.nearest_grid_node(z_offset)
                node2 = o2.nearest_grid_node(z_offset)
                n1_z = node1[1] - z_offset
                n2_z = node2[1] - z_offset

                jitter = 0.12 + arc_energy * 0.18
                # Łuki pionowe (sfera -> siatka) + ich odbicia pod taflą
                arc_a = draw_jagged_line_3d(trail_surface, camera, (o1.x, o1.y, o1.z), (node1[0], 0, n1_z),
                                            glow_col, core_col, thickness=thickness, segments=3, jitter=jitter)
                draw_jagged_line_3d(trail_surface, camera, (o1.x, -o1.y, o1.z), (node1[0], 0, n1_z),
                                    ref_col, ref_col, thickness=1, segments=2, jitter=jitter * 0.6, branches=False)

                # Wyładowanie pełzające po węzłach szachownicy
                path = generate_grid_path(node1, node2, min_x + 2, max_x - 2)
                pts_2d = []
                grid_proj = []
                for gx, gz in path:
                    lift = random.uniform(0.0, 0.08 + arc_energy * 0.32)
                    proj = camera.project(gx, lift, gz - z_offset)
                    if proj:
                        pts_2d.append((proj[0], proj[1]))
                        grid_proj.append(proj)
                        spark_r = max(1, int(proj[2] * (0.025 + arc_energy * 0.025)))
                        pygame.draw.circle(trail_surface, core_col, (proj[0], proj[1]), spark_r)

                if len(pts_2d) >= 2:
                    if thickness > 1:
                        pygame.draw.lines(trail_surface, glow_col, False, pts_2d, thickness)
                    pygame.draw.aalines(trail_surface, core_col, False, pts_2d)

                arc_b = draw_jagged_line_3d(trail_surface, camera, (node2[0], 0, n2_z), (o2.x, o2.y, o2.z),
                                            glow_col, core_col, thickness=thickness, segments=3, jitter=jitter)
                draw_jagged_line_3d(trail_surface, camera, (node2[0], 0, n2_z), (o2.x, -o2.y, o2.z),
                                    ref_col, ref_col, thickness=1, segments=2, jitter=jitter * 0.6, branches=False)
                for pts in (arc_a, grid_proj, arc_b):
                    halo_strokes.append((halo_col, pts, halo_size))

            # Addytywne nałożenie warstwy piorunów na scenę
            screen.blit(trail_surface, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            for col, pts, size in halo_strokes:
                halos.stroke(screen, col, pts, size)

            # --- KROK 5: Pyłki w powietrzu (bez brudzenia nieba) ---
            for mote in dust:
                proj = camera.project(mote.x, mote.y, mote.z)
                if proj:
                    mx, my, mscale = proj
                    fog = max(0.0, 1.0 - (mote.z - GRID_Z_MIN) / (GRID_Z_MAX - GRID_Z_MIN))
                    level = min(DUST_LEVELS - 1, int((0.1 + fog * 0.9) * DUST_LEVELS))
                    d = mscale * DUST_SIZE
                    blit_additive_scaled(screen, dust_sprites[level], (mx, my), d, d)

            # --- KROK 6: Sfery (gładki radialny glow Gaussa + BLEND_RGB_ADD) ---
            for orb in sorted(orbs, key=lambda o: o.z, reverse=True):
                proj = camera.project(orb.x, orb.y, orb.z)
                if proj:
                    sx, sy, scale = proj
                    lvl = eff[orb.band_idx]
                    size = scale * (2.2 + lvl * 1.35)
                    blit_additive_scaled(screen, orb.sprite_orb, (sx, sy), size, size)

            if show_hud:
                draw_hud(screen, orbs, pulses, hud_font, audio.sensitivity, intensity)

            pygame.display.flip()
    finally:
        audio.stop()
        pygame.quit()


if __name__ == "__main__":
    main()