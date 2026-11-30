"""Numerical and gameplay tests for the software 3D game.

Run:  python tests.py
"""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"

import math
import random
import numpy as np
import pygame

import engine as E
from engine import Camera, Material, Mesh, Renderer, perspective_matrix, orthographic_matrix
from game import Game, MAZE_COLS, MAZE_ROWS, JUMP_SPEED, PLAYER_R, circle_hits_aabb, cell_center


passed = 0


def check(name, condition):
    global passed
    if not condition:
        raise AssertionError("FAILED: " + name)
    passed += 1
    print(f"  ok  {name}")


# ---------------------------------------------------------------- math
def test_matrices():
    m = E.matmul(E.translation(2, 0, 3), E.rotation_y(math.pi / 2))
    p = E.transform_point(m, (1.0, 0.0, 0.0))
    check("translation + 90deg Y rotation", np.allclose(p, (2, 0, 2), atol=1e-6))

    d = E.transform_direction(E.translation(5, 5, 5), (1, 0, 0))
    check("translation does not move directions", np.allclose(d, (1, 0, 0)))

    n = E.normal_matrix(E.scaling(2.0, 1.0, 1.0))
    check("normal matrix inverse-transpose", np.allclose(n @ np.array([1.0, 0, 0]), (0.5, 0, 0)))


def test_projection():
    aspect = 4 / 3
    p = perspective_matrix(70, aspect, 0.1, 100)
    clip = p @ np.array([1.0, 2.0, 5.0, 1.0])
    ndc = clip[:3] / clip[3]
    f = 1 / math.tan(math.radians(35))
    sx = (ndc[0] * 0.5 + 0.5) * 640
    sy = (1 - (ndc[1] * 0.5 + 0.5)) * 480
    check("perspective projection formula",
          abs(sx - (320 + 640 * 0.5 * (f / aspect) * 1 / 5)) < 1e-6 and
          abs(sy - (240 - 480 * 0.5 * f * 2 / 5)) < 1e-6)

    o = orthographic_matrix(9.0, aspect, 0.1, 100)
    c = o @ np.array([0.0, 0.0, 5.0, 1.0])
    check("orthographic keeps scale at any depth",
          abs(c[0]) < 1e-6 and abs(c[1]) < 1e-6 and -1 < c[2] < 1)


def test_clip_and_zbuffer():
    cam = Camera()
    r = Renderer(64, 64)
    r.camera = cam
    r._ortho = False
    poly = [(0, 0, 1, 0, 0), (0, 0, -1, 0, 0), (1, 0, 2, 0, 0)]
    clipped = r._clip_near(poly)
    check("near clipping rejects z < near", len(clipped) == 4 and all(p[2] >= cam.near for p in clipped))

    r.clear((0, 0, 0))
    tri = ((0, 0), (64, 0), (0, 64))
    r._raster(tri[0], tri[1], tri[2], 5, 5, 5, (0, 0), (0, 0), (0, 0), Material((255, 0, 0)), 1.0)
    r._raster(tri[0], tri[1], tri[2], 3, 3, 3, (0, 0), (0, 0), (0, 0), Material((0, 0, 255)), 1.0)
    pixel = r.fb[20, 20]
    check("z-buffer keeps the nearer triangle", pixel[2] > 200 and pixel[0] < 50)


# ---------------------------------------------------------------- world / physics
def test_world():
    check("cell center", np.allclose(cell_center(2, 1), (2.5, 0.0, 1.5)))
    check("circle vs AABB inside", circle_hits_aabb(0.5, 0.5, 0.2, (0.4, 0.4, 0.6, 0.6)))
    check("circle vs AABB outside", not circle_hits_aabb(2.0, 2.0, 0.2, (0.4, 0.4, 0.6, 0.6)))


class Keys:
    def __init__(self, pressed=()):
        self.pressed = set(pressed)

    def __getitem__(self, key):
        return key in self.pressed


def test_game():
    random.seed(4)
    game = Game(resolution_index=0)
    checker = Keys()
    pygame.key.get_pressed = lambda: checker

    # all cell centers are free of walls
    ok = True
    for y in range(MAZE_ROWS):
        for x in range(MAZE_COLS):
            cx, cz = x + 0.5, y + 0.5
            if game._hits_wall(cx, cz):
                ok = False
    check("all cell centers are walkable", ok)

    # movement changes position
    game.player = np.array([0.5, 0.0, 5.5])
    game.player_y = 0
    start_x = game.player[0]
    checker.pressed = {pygame.K_d}
    for _ in range(5):
        game.update(1 / 60)
    check("WASD movement moves the worm", game.player[0] > start_x + 0.05)

    # jump uses world Y and gravity, then lands
    checker.pressed = set()
    game.player = np.array([0.5, 0.0, 5.5])
    game.player_y = 0
    game.vy = JUMP_SPEED
    game.grounded = False
    peak = 0
    for _ in range(120):
        game.update(1 / 60)
        peak = max(peak, game.player_y)
    check("jump rises above 0.8 and lands", peak > 0.8 and game.player_y == 0 and game.grounded)

    # apple collection uses 3D distance
    apple = next(a for a in game.apples if not a["collected"])
    game.player = np.array([apple["pos"][0], 0.0, apple["pos"][2]])
    game.player_y = 0
    before = game.score
    game.update(1 / 60)
    check("apple collection and score", apple["collected"] and game.score >= before + 50)

    # water respawns the player (feet low)
    w = game.water[0]
    game.player = np.array([w["pos"][0], 0.0, w["pos"][2]])
    game.player_y = 0.0
    game.update(1 / 60)
    check("water hazard respawns", abs(game.player[0] - 0.5) < 1e-6)

    # jumping over water is allowed
    w = game.water[0]
    game.player = np.array([w["pos"][0], 0.0, w["pos"][2]])
    game.player_y = 0.6
    game.grounded = False
    game.vy = 0
    game.update(1 / 60)
    check("water is height-aware", abs(game.player[0] - w["pos"][0]) < 0.2)

    # bird collision is height-aware: a high jump clears it, ground contact does not
    bird = game.birds[0]
    game.water = []
    game.player = np.array([bird.pos[0], 0.0, bird.pos[2]])
    game.player_y = 1.0
    game.vy = 0
    game.grounded = False
    game.update(1 / 60)
    jumped = abs(game.player[0] - bird.pos[0]) < 0.3
    game.player = np.array([bird.pos[0], 0.0, bird.pos[2]])
    game.player_y = 0.0
    game.grounded = True
    game.update(1 / 60)
    hit = abs(game.player[0] - 0.5) < 1e-6
    check("bird is cleared by a high jump but hits at ground", jumped and hit)

    # finish only after all apples, then level increments
    for a in game.apples:
        a["collected"] = True
    game.player = np.array([MAZE_COLS - 0.5, 0.0, MAZE_ROWS // 2 + 0.5])
    game.player_y = 0
    old_level = game.level
    game.update(1 / 60)
    check("finish increments level", game.level == old_level + 1)

    pygame.quit()


if __name__ == "__main__":
    print("Math / projection / rasterizer")
    test_matrices()
    test_projection()
    test_clip_and_zbuffer()
    print("World / physics / gameplay")
    test_world()
    test_game()
    print(f"\nALL {passed} CHECKS PASSED")
