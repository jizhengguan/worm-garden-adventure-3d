import os
os.environ["SDL_VIDEODRIVER"] = "dummy"

import time
import pygame
from game import Game

g = Game(resolution_index=1)
g.update(1 / 60)


def shot(name):
    for _ in range(3):
        g.render()
    t0 = time.perf_counter()
    for _ in range(6):
        g.render()
    avg = (time.perf_counter() - t0) / 6 * 1000
    g.last_render_ms = avg
    g.fps = 1000.0 / max(1.0, avg)
    g.renderer.present(g.screen)
    g.hud()
    pygame.image.save(g.screen, f"screenshots/{name}.png")
    print(name, round(g.last_render_ms, 1), "ms", g.renderer.stats)


shot("final_perspective")
g.fog_enabled = False
shot("final_fog_off")
g.fog_enabled = True

g.camera.projection = "orthographic"
shot("final_orthographic")
g.camera.projection = "perspective"

g.camera.set_preset(2, g.player)
g.camera.preset = 2
shot("final_side")
g.camera.set_preset(3, g.player)
g.camera.preset = 3
g._follow_target = None
shot("final_follow")

g.camera.set_preset(1)
g.camera.preset = 1
g.wireframe = True
shot("final_wireframe")
g.wireframe = False

g.depth_view = True
shot("final_depth")
g.depth_view = False

g.texture_filter = "bilinear"
shot("final_bilinear")
g.texture_filter = "nearest"

# gameplay moment: collect an apple and launch fireworks
g.fps = 1000.0 / max(1.0, g.last_render_ms)
g.score = 0
g.firework((g.player[0], 0.6, g.player[2]))
for _ in range(3):
    g.update(1 / 60)
shot("final_fireworks")

# performance table across internal resolutions
print("\nperformance:")
rows = []
for idx, (w, h) in enumerate([(320, 200), (400, 250), (480, 300), (640, 400)]):
    g.renderer.resize(w, h)
    g.render()
    t0 = time.perf_counter()
    for _ in range(4):
        g.render()
    ms = (time.perf_counter() - t0) / 4 * 1000
    rows.append((w, h, ms, g.renderer.stats["triangles"], g.renderer.stats["rasterized"]))
    print(f"{w}x{h}: {ms:.1f} ms, {1000/ms:.1f} fps, tris {g.renderer.stats['triangles']}, raster {g.renderer.stats['rasterized']}")

with open("performance.txt", "w", encoding="utf-8") as f:
    for w, h, ms, tris, raster in rows:
        f.write(f"{w}x{h} {ms:.2f} {1000/ms:.2f} {tris} {raster}\n")

pygame.quit()
