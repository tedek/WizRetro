import pygame
import math
import random

# --- KONFIGURACJA ---
WIDTH, HEIGHT = 1000, 700
FPS = 60

# Parametry kamery i siatki 3D
FOV = 520
GRID_HALF_X = 14     # Lekko poszerzona siatka, żeby przy kołysaniu nie było widać pustych boków
GRID_Z_MIN = 2
GRID_Z_MAX = 28
SCROLL_SPEED = 4.5   # Prędkość przewijania szachownicy w stronę kamery

# Kolory
BG_COLOR = (5, 7, 15)
GRID_COLOR = (25, 60, 100)
BOLT_GLOW = (0, 140, 255)
BOLT_CORE = (210, 245, 255)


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
        self.yaw = math.sin(t * 0.31) * 0.12       # Delikatne rozglądanie lewo/prawo
        self.pitch = -0.10 + math.sin(t * 0.27) * 0.05  # Lekkie pochylenie w dół
        self.roll = math.sin(t * 0.37) * 0.14      # Kołysanie horyzontu (jak na statku)

    def project(self, x, y, z):
        """Transformacja 3D (translacja + obroty kamery) -> rzutowanie 2D."""
        rx = x - self.x
        ry = y - self.y
        rz = z - self.z

        # 1. Obrót wokół osi Y (Yaw)
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        x1 = rx * cy - rz * sy
        z1 = rx * sy + rz * cy

        # 2. Obrót wokół osi X (Pitch)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        y2 = ry * cp - z1 * sp
        z2 = ry * sp + z1 * cp

        if z2 <= 0.5:
            return None

        # 3. Obrót wokół osi Z (Roll)
        cr, sr = math.cos(self.roll), math.sin(self.roll)
        x3 = x1 * cr - y2 * sr
        y3 = x1 * sr + y2 * cr

        scale = FOV / z2
        sx = int(WIDTH / 2 + x3 * scale)
        sy = int(HEIGHT / 2 - y3 * scale)
        return sx, sy, scale


class Orb:
    """Lewitująca sfera poruszająca się płynnie nad szachownicą."""
    def __init__(self, phase_x, phase_z, speed, color):
        self.phase_x = phase_x
        self.phase_z = phase_z
        self.speed = speed
        self.color = color
        self.x = 0.0
        self.y = 2.0
        self.z = 12.0

    def update(self, t):
        self.x = math.sin(t * self.speed + self.phase_x) * (GRID_HALF_X - 4.5)
        self.z = 13.0 + math.cos(t * self.speed * 0.7 + self.phase_z) * 7.0
        self.y = 2.2 + math.sin(t * 2.3 + self.phase_x) * 0.9

    def nearest_grid_node(self, z_offset):
        """Zwraca najbliższe skrzyżowanie z uwzględnieniem aktualnego przesunięcia siatki."""
        gx = max(-GRID_HALF_X, min(GRID_HALF_X, round(self.x)))
        gz = max(GRID_Z_MIN, min(GRID_Z_MAX, round(self.z + z_offset)))
        return gx, gz


def generate_grid_path(start_node, end_node):
    """Generuje ścieżkę wyładowania przeskakującą po skrzyżowaniach siatki."""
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


def draw_jagged_line_3d(surface, camera, p1, p2, segments=4, jitter=0.22):
    """Rysuje poszarpany łuk elektryczny między dwoma punktami 3D."""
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
        pygame.draw.lines(surface, BOLT_GLOW, False, points_2d, 4)
        pygame.draw.lines(surface, BOLT_CORE, False, points_2d, 1)


def fade_color(color, bg, factor):
    """Interpolacja koloru do tła (efekt mgły na horyzoncie)."""
    factor = max(0.0, min(1.0, factor))
    return (
        int(bg[0] + (color[0] - bg[0]) * factor),
        int(bg[1] + (color[1] - bg[1]) * factor),
        int(bg[2] + (color[2] - bg[2]) * factor),
    )


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Sonique Grid Discharge 3D - Infinite Scroll")
    clock = pygame.time.Clock()

    fade_surface = pygame.Surface((WIDTH, HEIGHT))
    fade_surface.set_alpha(75)
    fade_surface.fill(BG_COLOR)

    camera = Camera()
    orbs = [
        Orb(0.0, 0.5, 0.9, (0, 220, 255)),
        Orb(2.1, 1.8, 1.15, (255, 80, 180)),
        Orb(4.2, 3.3, 0.75, (120, 255, 140)),
    ]

    t = 0.0
    scroll_z = 0.0
    pulse = 0.0
    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0
        t += dt
        scroll_z += dt * (SCROLL_SPEED + pulse * 4.0)  # Impuls chwilowo przyspiesza lot
        z_offset = scroll_z % 1.0
        pulse = max(0.0, pulse - dt * 2.5)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    pulse = 1.0

        camera.update(t)
        screen.blit(fade_surface, (0, 0))

        # Kolor bazowy siatki z impulsem
        grid_boost = int(pulse * 55)
        base_grid_col = (
            min(255, GRID_COLOR[0] + grid_boost),
            min(255, GRID_COLOR[1] + grid_boost),
            min(255, GRID_COLOR[2] + grid_boost),
        )

        # 1. Linie podłużne (w głąb ekranu)
        for x in range(-GRID_HALF_X, GRID_HALF_X + 1):
            p_start = camera.project(x, 0, GRID_Z_MIN)
            p_end = camera.project(x, 0, GRID_Z_MAX)
            if p_start and p_end:
                pygame.draw.line(screen, fade_color(base_grid_col, BG_COLOR, 0.75), p_start[:2], p_end[:2], 1)

        # 2. Linie poprzeczne (przewijające się w stronę kamery + mgła na końcu)
        for z in range(GRID_Z_MIN, GRID_Z_MAX + 1):
            z_pos = z - z_offset
            if z_pos < GRID_Z_MIN:
                continue
            # Wygaszanie linii zbliżających się do horyzontu
            depth_factor = 1.0 - (z_pos - GRID_Z_MIN) / (GRID_Z_MAX - GRID_Z_MIN)
            col = fade_color(base_grid_col, BG_COLOR, depth_factor)

            p_start = camera.project(-GRID_HALF_X, 0, z_pos)
            p_end = camera.project(GRID_HALF_X, 0, z_pos)
            if p_start and p_end:
                pygame.draw.line(screen, col, p_start[:2], p_end[:2], 1)

        # 3. Aktualizacja pozycji sfer
        for orb in orbs:
            orb.update(t)

        # 4. Wyładowania po przesuwających się skrzyżowaniach
        pairs = [(0, 1), (1, 2), (2, 0)]
        for i, j in pairs:
            o1, o2 = orbs[i], orbs[j]
            node1 = o1.nearest_grid_node(z_offset)
            node2 = o2.nearest_grid_node(z_offset)

            # Rzeczywiste współrzędne Z skrzyżowań na przewijającej się siatce
            n1_z = node1[1] - z_offset
            n2_z = node2[1] - z_offset

            draw_jagged_line_3d(screen, camera, (o1.x, o1.y, o1.z), (node1[0], 0, n1_z), segments=3, jitter=0.18)

            path = generate_grid_path(node1, node2)
            pts_2d = []
            for gx, gz in path:
                lift = random.uniform(0.0, 0.15 + pulse * 0.35)
                proj = camera.project(gx, lift, gz - z_offset)
                if proj:
                    pts_2d.append((proj[0], proj[1]))
                    pygame.draw.circle(screen, BOLT_CORE, (proj[0], proj[1]), max(1, int(proj[2] * 0.06)))

            if len(pts_2d) >= 2:
                pygame.draw.lines(screen, BOLT_GLOW, False, pts_2d, 5 if pulse > 0.2 else 3)
                pygame.draw.lines(screen, BOLT_CORE, False, pts_2d, 1)

            draw_jagged_line_3d(screen, camera, (node2[0], 0, n2_z), (o2.x, o2.y, o2.z), segments=3, jitter=0.18)

        # 5. Rysowanie sfer (od najdalszej do najbliższej)
        for orb in sorted(orbs, key=lambda o: o.z, reverse=True):
            proj = camera.project(orb.x, orb.y, orb.z)
            if proj:
                sx, sy, scale = proj
                radius = max(4, int(scale * (0.45 + pulse * 0.15)))
                pygame.draw.circle(screen, orb.color, (sx, sy), radius + 4, 2)
                pygame.draw.circle(screen, orb.color, (sx, sy), radius)
                pygame.draw.circle(screen, (255, 255, 255), (sx - radius // 3, sy - radius // 3), max(2, radius // 3))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()