# Worm's Garden Adventure 3D — Software Renderer

A 2D-to-3D conversion of the supplied *Worm's Garden Adventure* game for
**GEIAL31L-B2a Computer Graphics Programming**. Everything is rendered by a
small software rasterizer built with **NumPy**, presented through **Pygame**;
textures are generated with **Pillow**. No 3D engine or GPU renderer is used.

## What the program does

- A procedurally generated 3D hedge maze (10 x 10 cells by default, easy to resize).
- A segmented worm that moves in world space, jumps with real gravity and collides with walls.
- Four apples to collect (three 50-point, one 100-point), a locked checkered exit flag, a timer and score.
- Bird enemies that fly from cell to cell, and water hazards that only catch the worm when its feet are low.
- Real 3D particles (sparks, fireworks) projected through the camera.
- Three camera presets, a perspective/orthographic toggle, orbit and zoom.
- Two original extensions: **depth fog** and a **smoothed third-person follow camera**.
- A screen-space **minimap** (M) showing the maze, apples, birds, water, exit and the worm.
- A **start screen** and a **pause menu** (Enter/Space to start, Esc to pause, Q to quit).
- **Three transform skins**: press **C** to cycle worm -> car -> plane -> worm.

## Demo video

[Watch the updated 2–4 minute demo on OneDrive](https://1drv.ms/v/c/289c0460b4eb4223/IQDzlUwaPSPsTLUxn3Pap_MvAbxQpKdpxYsT3u5ej5GBIY8?e=CoBMiP)

The recording shows the start screen, the C-key worm/car/plane skins, the pause menu,
both projections, all three camera presets, jumping over water and birds, the minimap,
the fog toggle, the follow camera and the wireframe/depth debug views.

## Requirements

- Python 3.10+ (tested with **3.14.7**)
- `pygame-ce` (or `pygame`), `numpy`, `pillow`

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install pygame-ce pillow numpy
```

## Run

```powershell
python main.py
```

A 1000 x 625 window opens. The 3D scene is rendered at 400 x 250 by default
and scaled to the window; this is disclosed in the performance section.

Headless check (renders a few frames and exits):

```powershell
$env:SDL_VIDEODRIVER="dummy"
python main.py --frames 5
```

## Controls

| Key | Action |
|---|---|
| Enter / Space (start screen) | start the game |
| Esc | pause / resume (on the start screen: quit) |
| Q | quit from the pause menu |
| W A S D / arrows | move the worm in world space |
| Space | jump (real world Y, gravity, height-aware hazards) |
| C | transform: worm -> car -> plane -> worm |
| R | restart (score and level reset) |
| P | toggle perspective / orthographic projection |
| 1 / 2 / 3 | top-down overview / low side view / follow camera |
| Mouse drag | orbit the camera |
| Mouse wheel | zoom |
| F | launch 3D fireworks at the worm |
| G | toggle depth fog (Part B comparison) |
| T | toggle nearest / bilinear texture filtering |
| F1 | wireframe debug view |
| F3 | depth-buffer debug view |
| M | toggle the minimap |
| F5 | cycle internal render resolution |
| Esc | quit |

## Rendering pipeline (short)

1. `engine.py` builds 4x4 model / view / projection matrices; meshes are transformed
   from local space to world space and then camera space in NumPy.
2. Triangles are clipped against the near plane, projected (perspective or orthographic)
   and rasterized with edge functions and barycentric coordinates.
3. The renderer keeps a NumPy RGB framebuffer and a float Z-buffer; a pixel wins only
   when its interpolated camera depth is nearer.
4. Flat shading uses ambient + diffuse lighting from the triangle normal.
5. Textures are Pillow-generated PNGs sampled with nearest or bilinear filtering,
   with perspective-correct UV interpolation.
6. Pygame presents the finished framebuffer and draws the HUD on top.

## Project layout

```
main.py          entry point, frame loop, optional --frames smoke run
engine.py        math, camera, meshes, textures, software rasterizer
game.py          maze, world objects, physics, gameplay, HUD, extensions
tests.py         numerical + gameplay checks (18 assertions)
assets/          Pillow-generated textures
screenshots/     evidence screenshots (perspective, ortho, wireframe, depth, fog, follow)
performance.txt  measured render times for the report
REPORT.docx      technical report (also REPORT.pdf if exported)
video_script.md  2–4 minute demonstration script
```

## Tests

```powershell
python tests.py
```

The suite checks matrix composition, normal matrices, perspective and orthographic
projection, near-plane clipping, Z-buffer ordering, cell centres, circle/AABB
collision, movement, jumping, apple collection, water height rules and level completion.

## Performance (measured on the development machine)

Internal resolution vs. render time for the full 10 x 10 scene (about 750 submitted
triangles, 280-310 rasterized after the ground became a 10 x 10 textured island):

| Resolution | Render time | Implied render rate |
|---|---|---|
| 320 x 200 | ~32 ms | ~31 fps |
| 400 x 250 (default) | ~39 ms | ~25.5 fps |
| 480 x 300 | ~37 ms | ~27 fps |
| 640 x 400 | ~45 ms | ~22 fps |

This is pure-Python/NumPy software rasterization; the handbook explicitly allows
low internal resolutions if the measured cost is disclosed. The game runs at roughly 25 fps at the default resolution;
F5 selects 320 x 200 for a little more headroom.

## Extensions (Part B)

1. **Depth fog** (`G` toggles): per-pixel blending toward a deep-blue fog colour based on
   interpolated camera depth; compare `screenshots/final_perspective.png` and
   `screenshots/final_fog_off.png`.
2. **Smoothed third-person follow camera** (preset 3): the camera target lerps toward the
   worm each frame (`0.82 / 0.18` smoothing), giving a stable tracking shot.

Bonus: bilinear texture filtering (`T`) for the floor and walls.

## Assets and external code

All textures are generated procedurally by `make_*_texture()` in `engine.py` using Pillow.
No external images, models or code libraries beyond pygame-ce, NumPy and Pillow are used.
