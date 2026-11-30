# Submission checklist and rubric map

Course: GEIAL31L-B2a Computer Graphics Programming — Worm's Garden Adventure 3D.

## Part A (70 points)

| Rubric criterion | Where it is demonstrated |
|---|---|
| World/data conversion and architecture (10) | `game.py` (`MAZE_COLS`, `cell_center`, wall runs, colliders); report §2 |
| Geometry and transformations (12) | `engine.py` (Mesh, translation/rotation/scale, `normal_matrix`); `tests.py` matrix checks; report §3 |
| Camera and both projections (12) | `engine.py` (`Camera`, `perspective_matrix`, `orthographic_matrix`, `look_at`), `P` key; report §4; screenshots `final_perspective.png`, `final_orthographic.png` |
| Visibility / rasterization (12) | `engine.py` (`_clip_near`, `_raster`, Z-buffer, back-face culling); report §5; screenshot `final_depth.png`, `final_wireframe.png` |
| Lighting and texture mapping (10) | `engine.py` (ambient+diffuse, `Texture.sample`, Pillow texture generators); report §6; screenshot `final_perspective.png` |
| 3D gameplay and animation (10) | `game.py` (world XZ movement, jump with gravity, water/bird/apple 3D collisions, birds, apples, flags, level system), particles, screen-space minimap; report §7; screenshot `final_fireworks.png` |
| Tests, code clarity, documentation (4) | `tests.py` (17 checks), `README.md`, `REPORT.pdf`/`REPORT.docx`, `screenshots/` |

## Part B (30 points)

| Criterion | Evidence |
|---|---|
| Graphics extension (15): depth fog | `game.py` (`fog_enabled`, `renderer.fog_strength`), `engine.py` (depth blend); `G` key; before/after `final_fog_off.png` vs `final_perspective.png`; report §8 |
| Second original feature (10): smoothed follow camera | `game.py` preset 3 (`_follow_target` 0.82/0.18 smoothing); `final_follow.png`; report §8 |
| Evidence and evaluation (5) | Tests, measured performance table (`performance.txt`), limitations in report §9 |

## Before you submit

1. Fill in your **name and Neptun code** on the report cover (open `REPORT.docx`).
2. Record the 2–4 minute video using `video_script.md`.
3. Upload the `worm_garden_3d` folder to GitHub (README explains install/run/controls).
4. Check the `screenshots/` folder is included and the report embeds the same images.
5. Run `python tests.py` once on the machine you will demo on; it must print
   `ALL 18 CHECKS PASSED`.
6. Note the measured performance honestly: about 25.5 fps at 400×250, 31.4 fps at
   320×200, 22.3 fps at 640×400 (pure Python/NumPy, no Numba).
