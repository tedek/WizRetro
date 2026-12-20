import pygame
import math
import random
import threading
from collections import deque
import numpy as np
import soundcard as sc

# --- KONFIGURACJA ---
WIDTH, HEIGHT = 1000, 700
FPS = 60

# Parametry audio / FFT
SAMPLE_RATE = 48000
BLOCK_SIZE = 1024

# Pasma: (min_hz, max_hz, czułość_AGC)
BANDS = [
    (40, 190, 1.30),      # 0: BAS
    (250, 2200, 1.25),    # 1: ŚRODEK
    (2500, 12000, 1.25),  # 2: GÓRA
]

# Parametry kamery i siatki 3D
FOV = 520
GRID_HALF_X = 14
GRID_Z_MIN = 2
GRID_Z_MAX = 28
SCROLL_SPEED = 4.5

# Kolory bazowe
BG_COLOR = (5, 7, 15)
GRID_COLOR = (25, 60, 100)


class AudioAnalyzer:
    """Przechwytuje dźwięk systemowy (loopback) i liczy znormalizowaną energię w 3 pasmach FFT."""
    def __init__(self):
        self.levels = [0.0, 0.0, 0.0]  # [bas, środek, góra] w zakresie 0.0 - 1.0
        self.running = True
        self.active = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        try:
            default_speaker = sc.default_speaker()
            mic = sc.get_microphone(id=str(default_speaker.name), include_loopback=True)
        except Exception as e:
            print(f"[Audio] Nie udało się otworzyć loopback: {e}. Działa tryb ręczny (SPACJA / 1-3).")
            return

        freqs = np.fft.rfftfreq(BLOCK_SIZE, 1.0 / SAMPLE_RATE)
        masks = [(freqs >= lo) & (freqs <= hi) for lo, hi, _ in BANDS]
        sensitivities = [sens for _, _, sens in BANDS]
        histories = [deque(maxlen=45) for _ in BANDS]
        window = np.hanning(BLOCK_SIZE)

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
                    hist = histories[idx]
                    hist.append(energy)
                    avg_energy = sum(hist) / len(hist)

                    threshold = avg_energy * sensitivities[idx]
                    if avg_energy > 1e-5 and energy > threshold:
                        strength = (energy / threshold) - 1.0
                        val = min(1.0, strength * 1.4 + 0.30)
                        self.levels[idx] = max(self.levels[idx], val)
                    else:
                        self.levels[idx] *= 0.84

    def stop(self):
        self.running = False


class Camera:
    """Kamera 3D z płynnym kołysaniem (yaw, pitch, roll) i ruchem na boki."""
    def __init__(self):
        self.x = 0.0
        self.y = 5.5
        self.z = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.roll = 0.0

    def update(self, t):
        self.x = math.sin(t * 0.42) * 2.4
        self.y = 5.5 + math.sin(t * 0.65) * 0.7
        self.yaw = math.sin(t * 0.31) * 0.12
        self.pitch = -0.10 + math.sin(t * 0.27) * 0.05
        self.roll = math.sin(t * 0.37) * 0.14

    def project(self, x, y, z):
        rx = x - self.x
        ry = y - self.y
        rz = z - self.z

        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        x1 = rx * cy - rz * sy
        z1 = rx * sy + rz * cy

        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        y2 = ry * cp - z1 * sp
        z2 = ry * sp + z1 * cp

        if z2 <= 0.5:
            return None

        cr, sr = math.cos(self.roll), math.sin(self.roll)
        x3 = x1 * cr - y2 * sr
        y3 = x1 * sr + y2 * cr

        scale = FOV / z2
        sx = int(WIDTH / 2 + x3 * scale)
        sy = int(HEIGHT / 2 - y3 * scale)
        return sx, sy, scale


class Orb:
    """Lewitująca sfera przypisana do konkretnego pasma częstotliwości."""
    def __init__(self, phase_x, phase_z, speed, base_color, band_idx, label):
        self.phase_x = phase_x
        self.phase_z = phase_z
        self.speed = speed
        self.base_color = base_color
        self.band_idx = band_idx
        self.label = label
        self.x = 0.0
        self.y = 2.0
        self.z = 12.0

    def update(self, t, band_level):
        self.x = math.sin(t * self.speed + self.phase_x) * (GRID_HALF_X - 4.5)
        self.z = 13.0 + math.cos(t * self.speed * 0.7 + self.phase_z) * 7.0
        # Wysokość bezpośrednio napędzana energią przypisanego pasma
        self.y = 1.6 + math.sin(t * 2.1 + self.phase_x) * 0.6 + band_level * 2.4

    def nearest_grid_node(self, z_offset):
        gx = max(-GRID_HALF_X, min(GRID_HALF_X, round(self.x)))
        gz = max(GRID_Z_MIN, min(GRID_Z_MAX, round(self.z + z_offset)))
        return gx, gz


def scale_color(color, factor):
    return (
        min(255, max(0, int(color[0] * factor))),
        min(255, max(0, int(color[1] * factor))),
        min(255, max(0, int(color[2] * factor))),
    )


def blend_colors(c1, c2, w1, w2):
    """Miesza dwa kolory proporcjonalnie do wag (energii pasm)."""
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


def generate_grid_path(start_node, end_node):
    cx, cz = start_node
    tx, tz = end_node
    path = [(cx, cz)]
    steps = 0
    max_steps = 60

    while (cx, cz) != (tx, tz) and steps < max_steps:
        steps += 1
        dx = tx - cx
        dz = tz - cz

        if random.random() < 0.15:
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

        cx = max(-GRID_HALF_X, min(GRID_HALF_X, cx))
        cz = max(GRID_Z_MIN, min(GRID_Z_MAX, cz))
        path.append((cx, cz))

    return path


def draw_jagged_line_3d(surface, camera, p1, p2, glow_col, core_col, thickness=4, segments=4, jitter=0.22):
    points_2d = []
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

    if len(points_2d) >= 2:
        pygame.draw.lines(surface, glow_col, False, points_2d, thickness)
        pygame.draw.lines(surface, core_col, False, points_2d, 1)


def draw_hud(surface, orbs, pulses):
    """Dyskretny wskaźnik 3 pasm w lewym dolnym rogu (przełączany klawiszem H)."""
    bar_w, bar_max_h = 14, 70
    start_x, base_y = 20, HEIGHT - 20
    for idx, orb in enumerate(orbs):
        x = start_x + idx * (bar_w + 8)
        h = max(3, int(pulses[idx] * bar_max_h))
        pygame.draw.rect(surface, (30, 35, 50), (x, base_y - bar_max_h, bar_w, bar_max_h), 1)
        pygame.draw.rect(surface, orb.base_color, (x, base_y - h, bar_w, h))


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Sonique Grid Discharge 3D - 3-Band FFT")
    clock = pygame.time.Clock()

    fade_surface = pygame.Surface((WIDTH, HEIGHT))
    fade_surface.set_alpha(75)
    fade_surface.fill(BG_COLOR)

    audio = AudioAnalyzer()
    camera = Camera()
    orbs = [
        Orb(0.0, 0.5, 0.90, (0, 200, 255), 0, "BAS"),       # Cyjan
        Orb(2.1, 1.8, 1.15, (255, 60, 180), 1, "ŚRODEK"),   # Magenta
        Orb(4.2, 3.3, 0.75, (100, 255, 130), 2, "GÓRA"),    # Neonowa zieleń
    ]

    t = 0.0
    scroll_z = 0.0
    pulses = [0.0, 0.0, 0.0]
    show_hud = True
    running = True

    try:
        while running:
            dt = clock.tick(FPS) / 1000.0
            t += dt

            # Wygaszanie i pobieranie poziomów z 3 pasm FFT
            for idx in range(3):
                pulses[idx] = max(0.0, pulses[idx] - dt * 3.2)
                if audio.levels[idx] > pulses[idx]:
                    pulses[idx] = audio.levels[idx]

            bass_pulse = pulses[0]
            scroll_z += dt * (SCROLL_SPEED + bass_pulse * 5.5)
            z_offset = scroll_z % 1.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_h:
                        show_hud = not show_hud
                    elif event.key == pygame.K_SPACE:
                        pulses = [1.0, 0.8, 0.8]  # Test wszystkich pasm
                    elif event.key == pygame.K_1:
                        pulses[0] = 1.0           # Test basu
                    elif event.key == pygame.K_2:
                        pulses[1] = 1.0           # Test środka
                    elif event.key == pygame.K_3:
                        pulses[2] = 1.0           # Test góry

            camera.update(t)
            screen.blit(fade_surface, (0, 0))

            # Siatka sterowana basem
            grid_boost = int(bass_pulse * 75)
            base_grid_col = (
                min(255, GRID_COLOR[0] + grid_boost),
                min(255, GRID_COLOR[1] + grid_boost),
                min(255, GRID_COLOR[2] + grid_boost),
            )

            # 1. Linie podłużne
            for x in range(-GRID_HALF_X, GRID_HALF_X + 1):
                p_start = camera.project(x, 0, GRID_Z_MIN)
                p_end = camera.project(x, 0, GRID_Z_MAX)
                if p_start and p_end:
                    pygame.draw.line(screen, fade_color(base_grid_col, BG_COLOR, 0.75), p_start[:2], p_end[:2], 1)

            # 2. Linie poprzeczne z mgłą
            for z in range(GRID_Z_MIN, GRID_Z_MAX + 1):
                z_pos = z - z_offset
                if z_pos < GRID_Z_MIN:
                    continue
                depth_factor = 1.0 - (z_pos - GRID_Z_MIN) / (GRID_Z_MAX - GRID_Z_MIN)
                col = fade_color(base_grid_col, BG_COLOR, depth_factor)

                p_start = camera.project(-GRID_HALF_X, 0, z_pos)
                p_end = camera.project(GRID_HALF_X, 0, z_pos)
                if p_start and p_end:
                    pygame.draw.line(screen, col, p_start[:2], p_end[:2], 1)

            # 3. Aktualizacja pozycji sfer wg ich pasm
            for orb in orbs:
                orb.update(t, pulses[orb.band_idx])

            # 4. Wyładowania z kolorem mieszanym z obu połączonych pasm
            pairs = [(0, 1), (1, 2), (2, 0)]
            for i, j in pairs:
                o1, o2 = orbs[i], orbs[j]
                e1, e2 = pulses[o1.band_idx], pulses[o2.band_idx]
                arc_energy = max(e1, e2)

                # Kolor łuku przechyla się w stronę pasma, które akurat mocniej uderza
                mixed_col = blend_colors(o1.base_color, o2.base_color, e1 + 0.15, e2 + 0.15)
                glow_col = scale_color(mixed_col, 0.45 + arc_energy * 0.55)
                core_col = blend_colors(mixed_col, (255, 255, 255), 0.35, 0.65 + arc_energy * 0.35)
                thickness = 2 + int(arc_energy * 5)

                node1 = o1.nearest_grid_node(z_offset)
                node2 = o2.nearest_grid_node(z_offset)
                n1_z = node1[1] - z_offset
                n2_z = node2[1] - z_offset

                jitter = 0.14 + arc_energy * 0.22
                draw_jagged_line_3d(screen, camera, (o1.x, o1.y, o1.z), (node1[0], 0, n1_z),
                                    glow_col, core_col, thickness=thickness, segments=3, jitter=jitter)

                path = generate_grid_path(node1, node2)
                pts_2d = []
                for gx, gz in path:
                    lift = random.uniform(0.0, 0.10 + arc_energy * 0.45)
                    proj = camera.project(gx, lift, gz - z_offset)
                    if proj:
                        pts_2d.append((proj[0], proj[1]))
                        spark_r = max(1, int(proj[2] * (0.05 + arc_energy * 0.05)))
                        pygame.draw.circle(screen, core_col, (proj[0], proj[1]), spark_r)

                if len(pts_2d) >= 2:
                    pygame.draw.lines(screen, glow_col, False, pts_2d, thickness)
                    pygame.draw.lines(screen, core_col, False, pts_2d, 1)

                draw_jagged_line_3d(screen, camera, (node2[0], 0, n2_z), (o2.x, o2.y, o2.z),
                                    glow_col, core_col, thickness=thickness, segments=3, jitter=jitter)

            # 5. Rysowanie sfer (jasność i rozmiar sterowane energią własnego pasma)
            for orb in sorted(orbs, key=lambda o: o.z, reverse=True):
                proj = camera.project(orb.x, orb.y, orb.z)
                if proj:
                    sx, sy, scale = proj
                    lvl = pulses[orb.band_idx]
                    radius = max(4, int(scale * (0.40 + lvl * 0.28)))

                    # Od przygaszonej bazy (35%) do pełnej jasności + rozbłysk ku bieli
                    body_col = scale_color(orb.base_color, 0.35 + lvl * 0.65)
                    rim_col = blend_colors(orb.base_color, (255, 255, 255), 1.0 - lvl * 0.6, lvl * 0.6)
                    spec_col = scale_color((255, 255, 255), 0.45 + lvl * 0.55)

                    pygame.draw.circle(screen, rim_col, (sx, sy), radius + 3 + int(lvl * 4), 2)
                    pygame.draw.circle(screen, body_col, (sx, sy), radius)
                    pygame.draw.circle(screen, spec_col, (sx - radius // 3, sy - radius // 3), max(2, radius // 3))

            if show_hud:
                draw_hud(screen, orbs, pulses)

            pygame.display.flip()
    finally:
        audio.stop()
        pygame.quit()


if __name__ == "__main__":
    main()