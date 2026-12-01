"""Game layer: 3D maze world, gameplay, camera presets, HUD, extensions.

World: X = east, Y = up, Z = south. 1 cell = 1 world unit.
"""
import math
import os
import random
import time
import numpy as np
import pygame

from engine import (Camera, Material, Mesh, Renderer, Texture,
                    identity, matmul, rotation_y, rotation_z, scaling,
                    translation, look_at, normalize,
                    make_checker_texture, make_grass_texture,
                    make_stone_texture, make_water_texture)

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
WINDOW_W, WINDOW_H = 1000, 625
MAZE_COLS, MAZE_ROWS = 10, 10
WALL_H, WALL_T = 0.9, 0.18
PLAYER_R = 0.22
PLAYER_SPEED = 4.6
JUMP_SPEED = 4.6
GRAVITY = 10.5
APPLE_COUNT = 4
SILVER_VALUE, GOLD_VALUE = 50, 100
WATER_COUNT = 5
WATER_RADIUS = 0.32
BIRD_RADIUS = 0.24
BIRD_SPEED = 1.5
RES_PRESETS = [(320, 200), (400, 250), (480, 300), (640, 400)]
ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

DIRECTIONS = {"N": (0, -1, "S"), "E": (1, 0, "W"), "S": (0, 1, "N"), "W": (-1, 0, "E")}


def ensure_assets():
    os.makedirs(ASSET_DIR, exist_ok=True)
    for fn, name in ((make_grass_texture, "grass"), (make_stone_texture, "stone"),
                     (make_checker_texture, "checker"), (make_water_texture, "water")):
        path = os.path.join(ASSET_DIR, name + ".png")
        if not os.path.exists(path):
            fn(path)


# ----------------------------------------------------------------------------
# Maze (world units)
# ----------------------------------------------------------------------------
class Maze:
    def __init__(self, cols, rows):
        self.cols = cols
        self.rows = rows
        self.cells = None
        self.runs = []
        self.colliders = []

    def generate(self):
        cols, rows = self.cols, self.rows
        self.cells = [[{"N": True, "E": True, "S": True, "W": True} for _ in range(cols)]
                      for _ in range(rows)]
        start = (0, rows // 2)
        stack = [start]
        visited = [[False] * cols for _ in range(rows)]
        visited[start[1]][start[0]] = True
        while stack:
            x, y = stack[-1]
            options = []
            for d, (dx, dy, opp) in DIRECTIONS.items():
                nx, ny = x + dx, y + dy
                if 0 <= nx < cols and 0 <= ny < rows and not visited[ny][nx]:
                    options.append((nx, ny, d, opp))
            if options:
                nx, ny, d, opp = random.choice(options)
                self.cells[y][x][d] = False
                self.cells[ny][nx][opp] = False
                visited[ny][nx] = True
                stack.append((nx, ny))
            else:
                stack.pop()
        # The boundary stays closed: start and finish are cells inside the maze.
        self._build_runs()
        return self

    def _build_runs(self):
        cols, rows = self.cols, self.rows
        self.runs = []
        # horizontal runs (N walls) + bottom boundary (S of last row)
        for y in range(rows + 1):
            x = 0
            while x < cols:
                if y < rows and self.cells[y][x]["N"]:
                    x0 = x
                    while x < cols and self.cells[y][x]["N"]:
                        x += 1
                    self.runs.append(("H", x0, y, x - x0, 1))
                elif y == rows and self.cells[rows - 1][x]["S"]:
                    x0 = x
                    while x < cols and self.cells[rows - 1][x]["S"]:
                        x += 1
                    self.runs.append(("H", x0, y, x - x0, 1))
                else:
                    x += 1
        # vertical runs (W walls) + right boundary (E of last col)
        for x in range(cols + 1):
            y = 0
            while y < rows:
                if x < cols and self.cells[y][x]["W"]:
                    y0 = y
                    while y < rows and self.cells[y][x]["W"]:
                        y += 1
                    self.runs.append(("V", x, y0, y - y0, 1))
                elif x == cols and self.cells[y][cols - 1]["E"]:
                    y0 = y
                    while y < rows and self.cells[y][cols - 1]["E"]:
                        y += 1
                    self.runs.append(("V", x, y0, y - y0, 1))
                else:
                    y += 1

        self.colliders = []
        for kind, x, y, lx, lz in self.runs:
            if kind == "H":
                self.colliders.append((x - WALL_T / 2, y - WALL_T / 2,
                                       x + lx + WALL_T / 2, y + WALL_T / 2))
            else:
                self.colliders.append((x - WALL_T / 2, y - WALL_T / 2,
                                       x + WALL_T / 2, y + lx + WALL_T / 2))

    def neighbors(self, cell):
        x, y = cell
        out = []
        for d, (dx, dy, opp) in DIRECTIONS.items():
            if not self.cells[y][x][d]:
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.cols and 0 <= ny < self.rows:
                    out.append((nx, ny))
        return out


def cell_center(col, row):
    return np.array([col + 0.5, 0.0, row + 0.5], dtype=float)


def circle_hits_aabb(x, z, radius, box):
    x0, z0, x1, z1 = box
    nx = max(x0, min(x, x1))
    nz = max(z0, min(z, z1))
    dx, dz = x - nx, z - nz
    return dx * dx + dz * dz < radius * radius


# ----------------------------------------------------------------------------
# Scene objects
# ----------------------------------------------------------------------------

def make_wall_mesh(horizontal, side):
    """4 triangles: the top of a wall run plus the side facing the camera."""
    t, h = WALL_T, WALL_H
    verts, uvs, tris = [], [], []

    def quad(pts, uv):
        base = len(verts)
        verts.extend(pts)
        uvs.extend(uv)
        tris.extend([(base, base + 1, base + 2), (base, base + 2, base + 3)])

    if horizontal:
        quad([(0, h, -t / 2), (0, h, t / 2), (1, h, t / 2), (1, h, -t / 2)],
             [(0, 0), (0, 1), (1, 1), (1, 0)])
        if side == 0:
            return Mesh(verts, tris, uvs)
        if side > 0:      # south face, normal +Z
            quad([(0, 0, t / 2), (1, 0, t / 2), (1, h, t / 2), (0, h, t / 2)],
                 [(0, 0), (1, 0), (1, 1), (0, 1)])
        else:             # north face, normal -Z
            quad([(1, 0, -t / 2), (0, 0, -t / 2), (0, h, -t / 2), (1, h, -t / 2)],
                 [(0, 0), (1, 0), (1, 1), (0, 1)])
    else:
        quad([(-t / 2, h, 0), (-t / 2, h, 1), (t / 2, h, 1), (t / 2, h, 0)],
             [(0, 0), (0, 1), (1, 1), (1, 0)])
        if side == 0:
            return Mesh(verts, tris, uvs)
        if side > 0:      # east face, normal +X
            quad([(t / 2, 0, 1), (t / 2, 0, 0), (t / 2, h, 0), (t / 2, h, 1)],
                 [(0, 0), (1, 0), (1, 1), (0, 1)])
        else:             # west face, normal -X
            quad([(-t / 2, 0, 0), (-t / 2, 0, 1), (-t / 2, h, 1), (-t / 2, h, 0)],
                 [(0, 0), (1, 0), (1, 1), (0, 1)])
    return Mesh(verts, tris, uvs)

class Entity:
    def __init__(self, mesh, model, material, double_sided=False):
        self.mesh = mesh
        self.model = model
        self.material = material
        self.double_sided = double_sided


class Bird:
    def __init__(self, cell, speed):
        self.cell = cell
        self.pos = cell_center(*cell)
        self.target = None
        self.prev = cell
        self.speed = speed
        self.heading = 0.0
        self.phase = random.uniform(0, 2 * math.pi)


class Game:
    def __init__(self, resolution_index=1):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H), pygame.RESIZABLE)
        pygame.display.set_caption("Worm's Garden Adventure 3D - software renderer")
        self.clock = pygame.time.Clock()
        ensure_assets()
        self.font = pygame.font.SysFont("consolas", 18)
        self.big_font = pygame.font.SysFont("consolas", 26, bold=True)
        self.small_font = pygame.font.SysFont("consolas", 15)
        self.title_font = pygame.font.SysFont("consolas", 42, bold=True)
        self.resolution_index = resolution_index
        rw, rh = RES_PRESETS[self.resolution_index]
        self.renderer = Renderer(rw, rh)
        self.camera = Camera()
        self.camera.set_preset(1)
        self.camera.preset = 1
        self._follow_target = None
        self.dragging = False
        self.camera.projection = "perspective"

        self.maze = Maze(MAZE_COLS, MAZE_ROWS)
        self.floor_tex = Texture.load(os.path.join(ASSET_DIR, "grass.png"))
        self.stone_tex = Texture.load(os.path.join(ASSET_DIR, "stone.png"))
        self.checker_tex = Texture.load(os.path.join(ASSET_DIR, "checker.png"))
        self.water_tex = Texture.load(os.path.join(ASSET_DIR, "water.png"))

        self.sphere = Mesh.sphere(6, 4)
        self.sphere_small = Mesh.sphere(5, 3)
        self.cube = Mesh.cube()
        self.floor_mesh = Mesh.quad(MAZE_COLS, MAZE_ROWS)
        self.disc = Mesh.disc(10, WATER_RADIUS)
        self.cap_mesh = Mesh.quad(1, 1)
        self.flag_mesh = Mesh([(0, 0, 0), (0.48, 0, 0), (0.48, 0.3, 0), (0, 0.3, 0)],
                              [(0, 2, 1), (0, 3, 2)],
                              [(0, 1), (1, 1), (1, 0), (0, 0)])

        self.particles = []
        self.trail = []
        self.player = np.array([0.5, 0.0, MAZE_ROWS // 2 + 0.5], dtype=float)
        self.player_y = 0.0
        self.vy = 0.0
        self.grounded = True
        self.facing = np.array([1.0, 0.0])   # x, z
        self.score = 0
        self.apples = []
        self.birds = []
        self.water = []
        self.level = 1
        self.start_time = time.time()
        self.wireframe = False
        self.depth_view = False
        self.fog_enabled = True
        self.show_minimap = True
        self.texture_filter = "nearest"
        self.show_help = True
        self.paused = False
        self.state = "start"      # start / playing / paused
        self.form = 0             # 0 = worm, 1 = car, 2 = plane
        self.last_render_ms = 0.0
        self.fps = 0.0
        self.frame_count = 0
        self.fps_timer = time.time()
        self.new_level()

    # -- level -------------------------------------------------------------
    def new_level(self, reset_score=False):
        if reset_score:
            self.score = 0
            self.level = 1
        self.maze.generate()
        self.player = np.array([0.5, 0.0, MAZE_ROWS // 2 + 0.5], dtype=float)
        self.player_y = 0.0
        self.vy = 0.0
        self.grounded = True
        self.facing = np.array([1.0, 0.0])
        self.trail = [self.player.copy()]
        self.particles = []
        self._follow_target = None
        self.form = 0
        self.start_time = time.time()
        self._spawn_collectibles()
        self._spawn_birds()
        self._spawn_water()
        self._build_scene()

    def _spawn_collectibles(self):
        cells = [(x, y) for y in range(MAZE_ROWS) for x in range(MAZE_COLS)
                 if (x, y) not in ((0, MAZE_ROWS // 2), (MAZE_COLS - 1, MAZE_ROWS // 2))]
        random.shuffle(cells)
        self.apples = []
        for i, cell in enumerate(cells[:APPLE_COUNT]):
            kind = "silver" if i < 3 else "gold"
            self.apples.append({"cell": cell, "pos": cell_center(*cell),
                                "type": kind, "value": SILVER_VALUE if kind == "silver" else GOLD_VALUE,
                                "collected": False})

    def _spawn_birds(self):
        cells = [(x, y) for y in range(MAZE_ROWS) for x in range(MAZE_COLS)
                 if (x, y) not in ((0, MAZE_ROWS // 2), (MAZE_COLS - 1, MAZE_ROWS // 2))]
        random.shuffle(cells)
        count = min(2 + self.level, 6)
        self.birds = []
        for cell in cells[:count]:
            bird = Bird(cell, BIRD_SPEED + random.uniform(-0.2, 0.4))
            self._pick_bird_target(bird)
            self.birds.append(bird)

    def _pick_bird_target(self, bird):
        options = self.maze.neighbors(bird.cell)
        options = [c for c in options if c != bird.prev] or options
        if not options:
            bird.target = bird.cell
            return
        bird.target = random.choice(options)
        tgt = cell_center(*bird.target)
        d = tgt - bird.pos
        if abs(d[0]) + abs(d[2]) > 1e-6:
            bird.heading = math.atan2(d[0], -d[2])

    def _spawn_water(self):
        cells = [(x, y) for y in range(MAZE_ROWS) for x in range(MAZE_COLS)
                 if (x, y) not in ((0, MAZE_ROWS // 2), (MAZE_COLS - 1, MAZE_ROWS // 2))]
        random.shuffle(cells)
        self.water = [{"cell": c, "pos": cell_center(*c), "phase": random.uniform(0, 2 * math.pi)}
                      for c in cells[:WATER_COUNT]]

    def _build_scene(self):
        self.wall_meshes = {
            ("H", 0): make_wall_mesh(True, 0),
            ("H", 1): make_wall_mesh(True, 1),
            ("H", -1): make_wall_mesh(True, -1),
            ("V", 0): make_wall_mesh(False, 0),
            ("V", 1): make_wall_mesh(False, 1),
            ("V", -1): make_wall_mesh(False, -1),
        }
        self.wall_materials = []
        for kind, x, y, lx, lz in self.maze.runs:
            length = lx
            self.wall_materials.append(
                Material(texture=self.stone_tex, uv_scale=(max(0.5, length * 1.6), 1.4)))
        self.walls = []
        self.floor_entity = Entity(self.floor_mesh, identity(),
                                   Material(texture=self.floor_tex,
                                            uv_scale=(MAZE_COLS, MAZE_ROWS)))
        caps = []
        # Start / finish flags sit on free cells inside the closed boundary.
        row = MAZE_ROWS // 2
        self.start_flag = Entity(self.flag_mesh,
                                 matmul(translation(0.15, 1.35, row + 0.35), identity()),
                                 Material(base_color=(60, 230, 190), double_sided=True))
        self.finish_flag = Entity(self.flag_mesh,
                                  matmul(translation(MAZE_COLS - 0.63, 1.35, row + 0.35), identity()),
                                  Material(texture=self.checker_tex, double_sided=True))
        self.mat_pole = Material(base_color=(120, 85, 45))
        pole_a = Entity(self.cube,
                        matmul(translation(0.15, 0.7, row + 0.35),
                               scaling(0.04, 1.4, 0.04)), self.mat_pole)
        pole_b = Entity(self.cube,
                        matmul(translation(MAZE_COLS - 0.63, 0.7, row + 0.35),
                               scaling(0.04, 1.4, 0.04)), self.mat_pole)
        self.static_entities = ([self.floor_entity] + caps
                                + [self.start_flag, self.finish_flag, pole_a, pole_b])
        self.mat_water = Material(texture=self.water_tex, double_sided=True, emissive=0.12)
        self.mat_apple = {
            "silver": Material(base_color=(255, 165, 200), emissive=0.25),
            "gold": Material(base_color=(255, 210, 90), emissive=0.3),
        }
        self.mat_bird_body = Material(base_color=(20, 24, 32))
        self.mat_bird_head = Material(base_color=(30, 34, 44))
        self.mat_bird_wing = Material(base_color=(40, 44, 58))
        self.mat_worm_head = Material(base_color=(70, 210, 170), emissive=0.15)
        self.mat_worm_body = Material(base_color=(45, 165, 135))
        self.mat_eye = Material(base_color=(245, 250, 255))
        self.mat_pupil = Material(base_color=(10, 12, 18))
        # transform skins
        self.mat_car_body = Material(base_color=(220, 70, 60), emissive=0.05)
        self.mat_car_glass = Material(base_color=(80, 170, 220), emissive=0.1)
        self.mat_car_dark = Material(base_color=(30, 30, 36))
        self.mat_car_light = Material(base_color=(255, 230, 120), emissive=0.5)
        self.mat_plane_body = Material(base_color=(210, 220, 235))
        self.mat_plane_wing = Material(base_color=(155, 180, 210))
        self.mat_plane_dark = Material(base_color=(40, 50, 70))
        self.mat_prop = Material(base_color=(90, 90, 100))

    # -- helpers -----------------------------------------------------------
    def world_player(self):
        return np.array([self.player[0], self.player_y + PLAYER_R, self.player[2]])

    def add_particle(self, particle):
        self.particles.append(particle)
        if len(self.particles) > 220:
            del self.particles[:len(self.particles) - 220]

    def spark(self, pos, color=(255, 190, 80)):
        angle = random.uniform(0, 2 * math.pi)
        speed = random.uniform(0.2, 1.0)
        self.add_particle({
            "pos": np.array([pos[0], pos[1], pos[2]]),
            "vel": np.array([math.cos(angle) * speed, random.uniform(0.4, 1.2), math.sin(angle) * speed]),
            "life": random.uniform(0.4, 0.9), "max_life": 1.0,
            "size": random.choice([1, 1, 2]), "color": color,
        })

    def firework(self, pos):
        for _ in range(random.randint(50, 80)):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(0.8, 2.5)
            self.add_particle({
                "pos": np.array([pos[0], pos[1], pos[2]]),
                "vel": np.array([math.cos(angle) * speed, random.uniform(0.5, 2.0), math.sin(angle) * speed]),
                "life": random.uniform(0.7, 1.4), "max_life": 1.4,
                "size": random.choice([1, 2]), "color": random.choice([(255, 80, 120), (255, 200, 60), (90, 220, 255)]),
            })

    # -- update ------------------------------------------------------------
    def update(self, dt):
        keys = pygame.key.get_pressed()
        direction = np.array([0.0, 0.0])
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            direction[1] -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            direction[1] += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            direction[0] -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            direction[0] += 1
        moving = np.linalg.norm(direction) > 0
        if moving:
            direction /= np.linalg.norm(direction)
            self.facing = direction.copy()
            self._move(direction[0] * PLAYER_SPEED * dt, direction[1] * PLAYER_SPEED * dt)
            if random.random() < 0.7:
                p = self.world_player()
                self.spark(p)
        # vertical motion: real world Y, gravity, landing
        if not self.grounded or self.vy > 0:
            self.vy -= GRAVITY * dt
            self.player_y += self.vy * dt
            if self.player_y <= 0:
                self.player_y = 0.0
                self.vy = 0.0
                self.grounded = True
        self._update_trail()
        self._update_birds(dt)
        self._update_particles(dt)
        self._check_collisions()
        # follow camera
        if self.camera.preset == 3:
            target = np.array([self.player[0], self.player_y + 0.9, self.player[2]])
            if self._follow_target is None:
                self._follow_target = target
            self._follow_target = self._follow_target * 0.82 + target * 0.18
            self.camera.target = self._follow_target
            self.camera.update()
        self.frame_count += 1
        if time.time() - self.fps_timer > 0.5:
            self.fps = self.frame_count / (time.time() - self.fps_timer)
            self.frame_count = 0
            self.fps_timer = time.time()

    def _move(self, dx, dz):
        max_step = 0.08
        steps = max(1, int(math.ceil(max(abs(dx), abs(dz)) / max_step)))
        sx, sz = dx / steps, dz / steps
        for _ in range(steps):
            nx = self.player[0] + sx
            if not self._hits_wall(nx, self.player[2]):
                self.player[0] = nx
            nz = self.player[2] + sz
            if not self._hits_wall(self.player[0], nz):
                self.player[2] = nz

    def _hits_wall(self, x, z):
        for box in self.maze.colliders:
            if circle_hits_aabb(x, z, PLAYER_R, box):
                return True
        return False

    def _update_trail(self):
        self.trail.append(self.player.copy())
        if len(self.trail) > 24:
            self.trail.pop(0)

    def _update_birds(self, dt):
        for bird in self.birds:
            target = cell_center(*bird.target)
            d = target - bird.pos
            dist = np.linalg.norm(d)
            if dist < 0.04:
                bird.prev = bird.cell
                bird.cell = bird.target
                self._pick_bird_target(bird)
            else:
                bird.pos += d / dist * min(bird.speed * dt, dist)

    def _update_particles(self, dt):
        alive = []
        for p in self.particles:
            p["vel"][1] -= 4.0 * dt
            p["pos"] += p["vel"] * dt
            if p["pos"][1] < 0.02:
                p["pos"][1] = 0.02
                p["vel"][1] *= -0.35
            p["life"] -= dt
            if p["life"] > 0:
                alive.append(p)
        self.particles = alive

    def _check_collisions(self):
        # water: only when feet are low (height-aware rule)
        for w in self.water:
            if self.player_y < 0.28:
                d = self.player[[0, 2]] - w["pos"][[0, 2]]
                if d[0] * d[0] + d[1] * d[1] < (PLAYER_R + WATER_RADIUS) ** 2:
                    self._respawn()
                    return
        # birds: 3D distance with a vertical tolerance
        for b in self.birds:
            d = self.world_player() - np.array([b.pos[0], 0.55, b.pos[2]])
            if d[0] * d[0] + d[2] * d[2] < (PLAYER_R + BIRD_RADIUS) ** 2 and abs(d[1]) < 0.38:
                self._respawn()
                return
        # apples: 3D distance
        for apple in self.apples:
            if apple["collected"]:
                continue
            p = apple["pos"]
            bob = 0.05 * math.sin(time.time() * 2.2 + p[0])
            d = self.world_player() - np.array([p[0], 0.28 + bob, p[2]])
            if d @ d < 0.42 * 0.42:
                apple["collected"] = True
                self.score += apple["value"]
                self.firework((p[0], 0.4, p[2]))
        # finish
        if abs(self.player[0] - (MAZE_COLS - 0.5)) < 0.5 and abs(self.player[2] - (MAZE_ROWS // 2 + 0.5)) < 0.5:
            if sum(1 for a in self.apples if a["collected"]) >= APPLE_COUNT:
                self.level += 1
                self.new_level()

    def _respawn(self):
        self.player = np.array([0.5, 0.0, MAZE_ROWS // 2 + 0.5], dtype=float)
        self.player_y = 0.0
        self.vy = 0.0
        self.grounded = True
        self.trail = [self.player.copy()]
        self.firework((self.player[0], 0.4, self.player[2]))

    # -- render ------------------------------------------------------------
    def wall_entities(self):
        eye = self.camera.eye
        top_down = self.camera.pitch > math.radians(60.0)
        out = []
        for (kind, x, y, lx, lz), mat in zip(self.maze.runs, self.wall_materials):
            if kind == "H":
                side = 0 if top_down else (1 if eye[2] > y else -1)
                mesh = self.wall_meshes[("H", side)]
                model = matmul(translation(x, 0, y), scaling(lx, 1, 1))
            else:
                side = 0 if top_down else (1 if eye[0] > x else -1)
                mesh = self.wall_meshes[("V", side)]
                model = matmul(translation(x, 0, y), scaling(1, 1, lx))
            out.append(Entity(mesh, model, mat))
        return out

    def dynamic_entities(self):
        ents = []
        # water rings
        for w in self.water:
            scale = 1.0 + 0.06 * math.sin(time.time() * 3.0 + w["phase"])
            ents.append(Entity(self.disc,
                               matmul(translation(w["pos"][0], 0.015, w["pos"][2]),
                                      scaling(scale, 1.0, scale)),
                               self.mat_water))
        # apples
        for apple in self.apples:
            if apple["collected"]:
                continue
            p = apple["pos"]
            bob = 0.05 * math.sin(time.time() * 2.2 + p[0])
            ents.append(Entity(self.sphere_small,
                               matmul(translation(p[0], 0.28 + bob, p[2]),
                                      scaling(0.22, 0.22, 0.22)),
                               self.mat_apple[apple["type"]]))
        # birds
        for bird in self.birds:
            bx, bz = bird.pos[0], bird.pos[2]
            yaw = bird.heading
            body = matmul(translation(bx, 0.55, bz),
                          matmul(rotation_y(yaw), scaling(0.30, 0.18, 0.24)))
            ents.append(Entity(self.sphere_small, body, self.mat_bird_body))
            head = matmul(translation(bx + math.sin(yaw) * 0.2, 0.62,
                                      bz - math.cos(yaw) * 0.2),
                          scaling(0.14, 0.14, 0.14))
            ents.append(Entity(self.sphere_small, head, self.mat_bird_head))
            flap = math.sin(time.time() * 9.0 + bird.phase) * 0.6
            for side in (-1, 1):
                wing = matmul(translation(bx, 0.58, bz),
                              matmul(rotation_y(yaw),
                                     matmul(translation(side * 0.18, 0, 0),
                                            matmul(rotation_z(side * flap),
                                                   scaling(0.30, 0.03, 0.16)))))
                ents.append(Entity(self.cube, wing, self.mat_bird_wing))
        # player (worm, car or plane skin)
        ents.extend(self.player_entities())
        return ents

    def player_entities(self):
        ents = []
        head = self.world_player()
        yaw = math.atan2(self.facing[0], self.facing[1])
        if self.form == 0:
            # classic worm: head + trailing body segments + eyes
            ents.append(Entity(self.sphere,
                               matmul(translation(head[0], head[1], head[2]),
                                      scaling(0.34, 0.34, 0.34)), self.mat_worm_head))
            for i in range(1, 4):
                idx = max(0, len(self.trail) - 1 - i * 4)
                p = self.trail[idx]
                ents.append(Entity(self.sphere_small,
                                   matmul(translation(p[0], self.player_y + 0.2 - i * 0.01, p[2]),
                                          scaling(0.24, 0.24, 0.24)), self.mat_worm_body))
            for sx in (-0.08, 0.08):
                eye = matmul(translation(head[0] + sx, head[1] + 0.08, head[2] + 0.19),
                             scaling(0.045, 0.045, 0.045))
                ents.append(Entity(self.cube, eye, self.mat_eye))
                pupil = matmul(translation(head[0] + sx, head[1] + 0.08, head[2] + 0.235),
                               scaling(0.02, 0.02, 0.02))
                ents.append(Entity(self.cube, pupil, self.mat_pupil))
            return ents

        base = matmul(translation(self.player[0], self.player_y, self.player[2]),
                      rotation_y(yaw))
        if self.form == 1:
            # little car: body, cabin, four wheels and headlights
            ents.append(Entity(self.cube,
                               matmul(base, matmul(translation(0, 0.24, 0),
                                                   scaling(0.46, 0.18, 0.76))),
                               self.mat_car_body))
            ents.append(Entity(self.cube,
                               matmul(base, matmul(translation(0, 0.39, -0.05),
                                                   scaling(0.32, 0.16, 0.34))),
                               self.mat_car_glass))
            for sx in (-0.27, 0.27):
                for sz in (-0.25, 0.25):
                    ents.append(Entity(self.cube,
                                       matmul(base, matmul(translation(sx, 0.10, sz),
                                                           scaling(0.12, 0.16, 0.20))),
                                       self.mat_car_dark))
            for sx in (-0.13, 0.13):
                ents.append(Entity(self.cube,
                                   matmul(base, matmul(translation(sx, 0.24, 0.39),
                                                       scaling(0.08, 0.06, 0.03))),
                                   self.mat_car_light))
        else:
            # little plane: fuselage, wings, tail, cockpit and spinning propeller
            hover = 0.35 + 0.04 * math.sin(time.time() * 3.0)
            base = matmul(translation(self.player[0], self.player_y + hover, self.player[2]),
                          rotation_y(yaw))
            ents.append(Entity(self.sphere_small,
                               matmul(base, scaling(0.16, 0.14, 0.55)), self.mat_plane_body))
            ents.append(Entity(self.cube,
                               matmul(base, matmul(translation(0, 0, 0),
                                                   scaling(0.95, 0.05, 0.22))),
                               self.mat_plane_wing))
            ents.append(Entity(self.cube,
                               matmul(base, matmul(translation(0, 0, -0.42),
                                                   scaling(0.34, 0.05, 0.14))),
                               self.mat_plane_wing))
            ents.append(Entity(self.cube,
                               matmul(base, matmul(translation(0, 0.12, -0.42),
                                                   scaling(0.05, 0.22, 0.18))),
                               self.mat_plane_dark))
            ents.append(Entity(self.sphere_small,
                               matmul(base, matmul(translation(0, 0.10, 0.10),
                                                   scaling(0.10, 0.08, 0.16))),
                               self.mat_plane_dark))
            spin = time.time() * 22.0
            for ang in (0.0, math.pi / 2):
                ents.append(Entity(self.cube,
                                   matmul(base, matmul(translation(0, 0, 0.55),
                                                       matmul(rotation_z(spin + ang),
                                                              scaling(0.04, 0.34, 0.04)))),
                                   self.mat_prop))
        return ents

    def render(self):
        t0 = time.perf_counter()
        r = self.renderer
        r.stats = {"triangles": 0, "rasterized": 0, "pixels": 0}
        r.clear((8, 48, 78), (2, 10, 20))
        r.texture_filter = self.texture_filter
        r.fog_strength = 0.45 if self.fog_enabled else 0.0
        ents = self.static_entities + self.wall_entities() + self.dynamic_entities()
        for e in ents:
            r.draw_mesh(e.mesh, e.model, e.material, self.camera, e.double_sided)
        for p in self.particles:
            r.draw_point(p["pos"], self.camera, size=p["size"], color=p["color"])
        if self.wireframe:
            for e in ents:
                self._wire_entity(e)
        if self.depth_view:
            r.depth_image()
        self.last_render_ms = (time.perf_counter() - t0) * 1000

    def _wire_entity(self, entity):
        mesh = entity.mesh
        r = self.renderer
        for tri in mesh.triangles:
            pts = [mesh.vertices[i] for i in tri]
            for i in range(3):
                a = entity.model @ np.array([*pts[i], 1.0])
                b = entity.model @ np.array([*pts[(i + 1) % 3], 1.0])
                r.draw_line3d(a[:3], b[:3], self.camera)

    def draw_minimap(self):
        if not self.show_minimap:
            return
        screen = self.screen
        size = 172
        cell = (size - 20) / max(MAZE_COLS, MAZE_ROWS)
        x0, y0 = WINDOW_W - size - 12, 70
        panel = pygame.Surface((size, size), pygame.SRCALPHA)
        panel.fill((4, 16, 28, 218))
        pygame.draw.rect(panel, (90, 180, 210), panel.get_rect(), 1)
        screen.blit(panel, (x0, y0))
        ox, oy = x0 + 10, y0 + 10
        for kind, x, y, lx, lz in self.maze.runs:
            if kind == "H":
                rect = (ox + x * cell, oy + y * cell, max(2, lx * cell), 2)
            else:
                rect = (ox + x * cell, oy + y * cell, 2, max(2, lx * cell))
            pygame.draw.rect(screen, (150, 100, 85), rect)
        for w in self.water:
            cx, cy = w["cell"]
            pygame.draw.circle(screen, (60, 150, 220),
                               (int(ox + (cx + 0.5) * cell), int(oy + (cy + 0.5) * cell)),
                               max(2, int(cell * 0.18)))
        for a in self.apples:
            if a["collected"]:
                continue
            cx, cy = a["cell"]
            color = (255, 170, 200) if a["type"] == "silver" else (255, 210, 90)
            pygame.draw.circle(screen, color,
                               (int(ox + (cx + 0.5) * cell), int(oy + (cy + 0.5) * cell)),
                               max(2, int(cell * 0.2)))
        for b in self.birds:
            cx, cy = b.cell
            pygame.draw.circle(screen, (40, 44, 58),
                               (int(ox + (cx + 0.5) * cell), int(oy + (cy + 0.5) * cell)),
                               max(2, int(cell * 0.18)))
        pygame.draw.rect(screen, (235, 245, 250),
                         (ox + (MAZE_COLS - 1) * cell, oy + (MAZE_ROWS // 2) * cell, cell, cell), 1)
        px = int(ox + self.player[0] * cell)
        pz = int(oy + self.player[2] * cell)
        pygame.draw.circle(screen, (70, 230, 190), (px, pz), max(3, int(cell * 0.22)))
        pygame.draw.line(screen, (255, 255, 255), (px, pz),
                         (int(px + self.facing[0] * cell * 0.8), int(pz + self.facing[1] * cell * 0.8)), 2)
        screen.blit(self.small_font.render("MAP  M", True, (170, 220, 235)), (x0 + 6, y0 + size - 16))

    def hud(self):
        screen = self.screen
        overlay = pygame.Surface((WINDOW_W, 64), pygame.SRCALPHA)
        overlay.fill((4, 16, 28, 220))
        screen.blit(overlay, (0, 0))
        screen.blit(self.font.render(f"LEVEL {self.level}", True, (235, 245, 250)), (14, 10))
        screen.blit(self.font.render(f"SCORE {self.score}", True, (255, 210, 90)), (150, 10))
        remaining = sum(1 for a in self.apples if a["collected"])
        screen.blit(self.font.render(f"APPLES {remaining}/{APPLE_COUNT}", True, (255, 170, 190)), (300, 10))
        elapsed = time.time() - self.start_time
        screen.blit(self.font.render(f"TIME {int(elapsed // 60):02}:{int(elapsed % 60):02}", True, (235, 245, 250)), (470, 10))
        screen.blit(self.font.render(f"{self.camera.projection.upper()}", True, (120, 240, 230)), (650, 10))
        form_name = ("WORM", "CAR", "PLANE")[self.form]
        screen.blit(self.font.render(f"FORM {form_name}", True, (255, 190, 120)), (790, 10))
        screen.blit(self.font.render(f"{self.fps:4.1f} FPS", True, (180, 220, 235)), (910, 10))
        info = (f"res {self.renderer.width}x{self.renderer.height} | render {self.last_render_ms:5.1f} ms | "
                f"tris {self.renderer.stats['triangles']} | P projection | C transform | 1/2/3 camera")
        screen.blit(self.small_font.render(info, True, (170, 200, 215)), (14, 38))
        self.draw_minimap()
        if self.show_help:
            panel = pygame.Surface((WINDOW_W, 96), pygame.SRCALPHA)
            panel.fill((4, 16, 28, 210))
            screen.blit(panel, (0, WINDOW_H - 96))
            lines = [
                "WASD / arrows: move    SPACE: jump    C: transform    R: restart    F: fireworks",
                "Mouse drag: orbit      Wheel: zoom      P: perspective/ortho      ESC: pause",
                "1 top-down   2 side   3 follow     M: minimap    T: texture filter    F5: resolution",
                "Collect all 4 apples, then reach the checkered flag.",
            ]
            y = WINDOW_H - 90
            for line in lines:
                screen.blit(self.small_font.render(line, True, (200, 225, 235)), (14, y))
                y += 20

    def draw_start_screen(self):
        overlay = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        overlay.fill((2, 8, 16, 245))
        self.screen.blit(overlay, (0, 0))
        title = self.title_font.render("WORM'S GARDEN ADVENTURE 3D", True, (235, 245, 250))
        self.screen.blit(title, ((WINDOW_W - title.get_width()) // 2, 90))
        sub = self.big_font.render("A NumPy software renderer  -  GEIAL31L-B2a", True, (120, 220, 235))
        self.screen.blit(sub, ((WINDOW_W - sub.get_width()) // 2, 150))
        lines = [
            "WASD / arrows: move    SPACE: jump    C: transform (worm / car / plane)",
            "P: perspective / orthographic    1 / 2 / 3: top-down / side / follow",
            "G: fog    T: texture filter    M: minimap    F: fireworks    F5: resolution",
            "Collect FOUR apples, then reach the checkered flag.",
        ]
        y = 250
        for line in lines:
            text = self.font.render(line, True, (200, 225, 235))
            self.screen.blit(text, ((WINDOW_W - text.get_width()) // 2, y))
            y += 38
        prompt = self.big_font.render("PRESS ENTER OR SPACE TO START", True, (255, 210, 90))
        self.screen.blit(prompt, ((WINDOW_W - prompt.get_width()) // 2, 470))
        small = self.small_font.render("ESC: quit    During play ESC opens the pause menu", True, (160, 190, 210))
        self.screen.blit(small, ((WINDOW_W - small.get_width()) // 2, 525))

    def draw_pause_screen(self):
        overlay = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        overlay.fill((2, 8, 16, 190))
        self.screen.blit(overlay, (0, 0))
        title = self.title_font.render("PAUSED", True, (255, 245, 220))
        self.screen.blit(title, ((WINDOW_W - title.get_width()) // 2, 130))
        form_name = ("WORM", "CAR", "PLANE")[self.form]
        info = self.big_font.render(
            f"LEVEL {self.level}    SCORE {self.score}    FORM {form_name}", True, (200, 230, 240))
        self.screen.blit(info, ((WINDOW_W - info.get_width()) // 2, 230))
        lines = [
            "ESC / ENTER: resume",
            "R: restart from level 1",
            "Q: quit",
        ]
        y = 320
        for line in lines:
            text = self.font.render(line, True, (210, 230, 240))
            self.screen.blit(text, ((WINDOW_W - text.get_width()) // 2, y))
            y += 40

    def run(self):
        running = True
        while running:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode((max(640, event.w), max(400, event.h)),
                                                          pygame.RESIZABLE)
                elif event.type == pygame.KEYDOWN:
                    if self.state == "start":
                        if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                            self.state = "playing"
                            self.start_time = time.time()
                            self.fps_timer = time.time()
                            self.frame_count = 0
                        elif event.key == pygame.K_ESCAPE:
                            running = False
                        continue
                    if self.state == "paused":
                        if event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                            if getattr(self, "_pause_started", None):
                                self.start_time += time.time() - self._pause_started
                            self._pause_started = None
                            self.state = "playing"
                        elif event.key == pygame.K_r:
                            self.new_level(reset_score=True)
                            self.state = "playing"
                        elif event.key == pygame.K_q:
                            running = False
                        continue
                    # playing
                    if event.key == pygame.K_ESCAPE:
                        self.state = "paused"
                        self._pause_started = time.time()
                    elif event.key == pygame.K_r:
                        self.new_level(reset_score=True)
                    elif event.key == pygame.K_c:
                        self.form = (self.form + 1) % 3
                        self.firework(self.world_player())
                    elif event.key == pygame.K_p:
                        self.camera.projection = ("orthographic" if self.camera.projection == "perspective"
                                                  else "perspective")
                    elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                        self.camera.set_preset(event.key - pygame.K_0, self.player)
                        self.camera.preset = event.key - pygame.K_0
                        self._follow_target = None
                    elif event.key == pygame.K_m:
                        self.show_minimap = not self.show_minimap
                    elif event.key == pygame.K_g:
                        self.fog_enabled = not self.fog_enabled
                    elif event.key == pygame.K_t:
                        self.texture_filter = "bilinear" if self.texture_filter == "nearest" else "nearest"
                    elif event.key == pygame.K_F1:
                        self.wireframe = not self.wireframe
                    elif event.key == pygame.K_F3:
                        self.depth_view = not self.depth_view
                    elif event.key == pygame.K_F5:
                        self.resolution_index = (self.resolution_index + 1) % len(RES_PRESETS)
                        self.renderer.resize(*RES_PRESETS[self.resolution_index])
                    elif event.key == pygame.K_f:
                        self.firework(self.world_player())
                    elif event.key == pygame.K_SPACE:
                        if self.grounded:
                            self.vy = JUMP_SPEED
                            self.grounded = False
                elif self.state == "playing" and event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 4:
                        self.camera.zoom(0.92)
                    elif event.button == 5:
                        self.camera.zoom(1.08)
                    elif event.button == 1:
                        self.dragging = True
                        self.last_mouse = event.pos
                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 1:
                        self.dragging = False
                elif self.state == "playing" and event.type == pygame.MOUSEMOTION and getattr(self, "dragging", False):
                    dx = event.pos[0] - self.last_mouse[0]
                    dy = event.pos[1] - self.last_mouse[1]
                    self.last_mouse = event.pos
                    self.camera.orbit(dx * 0.006, -dy * 0.004)

            if self.state == "playing":
                self.update(dt)
                self.render()
                self.renderer.present(self.screen)
                self.hud()
            else:
                self.render()
                self.renderer.present(self.screen)
                if self.state == "start":
                    self.draw_start_screen()
                else:
                    self.draw_pause_screen()
            pygame.display.flip()
        pygame.quit()
