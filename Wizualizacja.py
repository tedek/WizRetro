import pygame
import math
import random

# --- KONFIGURACJA ---
WIDTH, HEIGHT = 1000, 700
FPS = 60

# Parametry kamery i siatki 3D
FOV = 520
CAM_Y = 5.5          # Wysokość kamery nad szachownicą
GRID_HALF_X = 12     # Szerokość siatki (-12 do 12)
GRID_Z_MIN = 3       # Najbliższa linia siatki
GRID_Z_MAX = 26      # Najdalsza linia siatki

# Kolory
BG_COLOR = (5, 7, 15)
GRID_COLOR = (20, 45, 75)
BOLT_GLOW = (0, 140, 255)
BOLT_CORE = (210, 245, 255)


def project(x, y, z):
    """Rzutowanie perspektywiczne 3D -> 2D."""
    if z <= 0.5:
        return None
    scale = FOV / z
    sx = int(WIDTH / 2 + x * scale)
    sy = int(HEIGHT / 2 - (y - CAM_Y) * scale)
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
        self.z = 10.0

    def update(self, t):
        # Krzywe Lissajous dla płynnego, hipnotycznego ruchu
        self.x = math.sin(t * self.speed + self.phase_x) * (GRID_HALF_X - 2.5)
        self.z = 12.5 + math.cos(t * self.speed * 0.7 + self.phase_z) * 7.5
        self.y = 2.2 + math.sin(t * 2.3 + self.phase_x) * 0.9

    def nearest_grid_node(self):
        gx = max(-GRID_HALF_X, min(GRID_HALF_X, round(self.x)))
        gz = max(GRID_Z_MIN, min(GRID_Z_MAX, round(self.z)))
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

        # Wybór osi ruchu z drobną szansą na losowy „skok w bok” (efekt niestabilnego łuku)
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


def draw_jagged_line_3d(surface, p1, p2, segments=4, jitter=0.25, color_glow=BOLT_GLOW, color_core=BOLT_CORE):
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
        proj = project(x, y, z)
        if proj:
            points_2d.append((proj[0], proj[1]))

    if len(points_2d) >= 2:
        pygame.draw.lines(surface, color_glow, False, points_2d, 4)
        pygame.draw.lines(surface, color_core, False, points_2d, 1)


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Sonique Grid Discharge - Python/Pygame")
    clock = pygame.time.Clock()

    # Powierzchnia do efektu powidoku (smużenia jak na starym CRT)
    fade_surface = pygame.Surface((WIDTH, HEIGHT))
    fade_surface.set_alpha(75)
    fade_surface.fill(BG_COLOR)

    orbs = [
        Orb(0.0, 0.5, 0.9, (0, 220, 255)),
        Orb(2.1, 1.8, 1.15, (255, 80, 180)),
        Orb(4.2, 3.3, 0.75, (120, 255, 140)),
    ]

    t = 0.0
    pulse = 0.0
    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0
        t += dt
        pulse = max(0.0, pulse - dt * 2.5)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    pulse = 1.0  # Ręczny impuls "basu"

        # 1. Lekkie wygaszanie poprzedniej klatki (powidok)
        screen.blit(fade_surface, (0, 0))

        # 2. Rysowanie siatki (szachownicy) w perspektywie
        grid_boost = int(pulse * 50)
        g_col = (
            min(255, GRID_COLOR[0] + grid_boost),
            min(255, GRID_COLOR[1] + grid_boost),
            min(255, GRID_COLOR[2] + grid_boost),
        )

        # Linie równoległe do osi Z (w głąb ekranu)
        for x in range(-GRID_HALF_X, GRID_HALF_X + 1):
            p_start = project(x, 0, GRID_Z_MIN)
            p_end = project(x, 0, GRID_Z_MAX)
            if p_start and p_end:
                pygame.draw.line(screen, g_col, p_start[:2], p_end[:2], 1)

        # Linie równoległe do osi X (poziome)
        for z in range(GRID_Z_MIN, GRID_Z_MAX + 1):
            p_start = project(-GRID_HALF_X, 0, z)
            p_end = project(GRID_HALF_X, 0, z)
            if p_start and p_end:
                pygame.draw.line(screen, g_col, p_start[:2], p_end[:2], 1)

        # 3. Aktualizacja pozycji sfer
        for orb in orbs:
            orb.update(t)

        # 4. Wyładowania przeskakujące po skrzyżowaniach między parami sfer
        pairs = [(0, 1), (1, 2), (2, 0)]
        for i, j in pairs:
            o1, o2 = orbs[i], orbs[j]
            node1 = o1.nearest_grid_node()
            node2 = o2.nearest_grid_node()

            # Łuk ze sfery 1 w dół do skrzyżowania
            draw_jagged_line_3d(screen, (o1.x, o1.y, o1.z), (node1[0], 0, node1[1]), segments=3, jitter=0.18)

            # Przeskoki po skrzyżowaniach siatki
            path = generate_grid_path(node1, node2)
            pts_2d = []
            for gx, gz in path:
                # Lekkie uniesienie pioruna nad samą siatkę przy impulsie
                lift = random.uniform(0.0, 0.15 + pulse * 0.35)
                proj = project(gx, lift, gz)
                if proj:
                    pts_2d.append((proj[0], proj[1]))
                    # Iskra w miejscu skrzyżowania
                    pygame.draw.circle(screen, BOLT_CORE, (proj[0], proj[1]), max(1, int(proj[2] * 0.06)))

            if len(pts_2d) >= 2:
                pygame.draw.lines(screen, BOLT_GLOW, False, pts_2d, 5 if pulse > 0.2 else 3)
                pygame.draw.lines(screen, BOLT_CORE, False, pts_2d, 1)

            # Łuk ze skrzyżowania w górę do sfery 2
            draw_jagged_line_3d(screen, (node2[0], 0, node2[1]), (o2.x, o2.y, o2.z), segments=3, jitter=0.18)

        # 5. Rysowanie sfer (sortowane od najdalszej do najbliższej - algorytm malarza)
        for orb in sorted(orbs, key=lambda o: o.z, reverse=True):
            proj = project(orb.x, orb.y, orb.z)
            if proj:
                sx, sy, scale = proj
                radius = max(4, int(scale * (0.45 + pulse * 0.15)))
                # Poświata + jasny środek sfery
                pygame.draw.circle(screen, orb.color, (sx, sy), radius + 4, 2)
                pygame.draw.circle(screen, orb.color, (sx, sy), radius)
                pygame.draw.circle(screen, (255, 255, 255), (sx - radius // 3, sy - radius // 3), max(2, radius // 3))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()