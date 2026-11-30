# 2–4 minute demonstration script

Record at 1280×800 or the default 1000×625 window. Keep the HUD visible: it
shows level, score, apples, time, projection, FPS, internal resolution, triangle
count and render time.

1. **0:00–0:20 — Start and overview.**
   Launch `python main.py`. The elevated perspective view shows the complete
   3D hedge maze, the worm at the west entrance, four apples, birds and water.
   Point out that the scene is a NumPy software renderer: the HUD reports the
   internal resolution and render milliseconds.

2. **0:20–0:45 — Projection switch.**
   Press `P`. The view changes from perspective to orthographic; distant walls
   keep their size instead of shrinking. Press `P` again. Mention that both
   projections use 4×4 matrices and the same Z-buffer.

3. **0:45–1:15 — Camera.**
   Orbit with the mouse and zoom with the wheel. Press `1`, `2`, `3` for the
   elevated, side and follow presets. In the follow preset, move with `WASD`
   so the camera target smoothly tracks the worm. Press `P` once more in the
   follow view to show orthographic + follow.

4. **1:15–1:50 — Gameplay and minimap.**
   Move through a corridor, press `Space` to jump over a water pool (the worm
   clears it because its feet are above 0.28 world units). Collect an apple:
   the score increases and a 3D firework particle burst appears. Show a bird
   passing; note the collision uses 3D distance with a vertical tolerance.
   Press `M` to show/hide the minimap; point out the worm, apples, birds,
   water and the exit square.

5. **1:50–2:10 — Renderer debug evidence.**
   Press `F1` for the wireframe view (mesh edges and triangle structure), then
   `F3` for the depth-buffer visualisation. Press both again to return.
   Press `F5` to cycle the internal resolution and point out the HUD change.

6. **2:10–2:40 — Extension 1: depth fog.**
   Press `G` to disable fog, then `G` again to enable it. Compare the far walls:
   their colour blends toward the deep-blue fog colour with camera depth. State
   the formula: `f = clamp((z - 12)/(34 - 12), 0, 1) * 0.45`.

7. **2:40–3:10 — Extension 2: follow camera.**
   Switch to preset 3 and walk a short path. Explain the smoothing:
   `target = 0.82 * target + 0.18 * worm_position`, which removes jitter.

8. **3:10–3:40 — Level completion.**
   Collect all four apples, walk to the checkered flag; the level increments,
   the maze and objects regenerate, the score persists. Press `R` to show the
   full reset.

9. **3:40–4:00 — Close.**
   Mention the 18 automated checks (`python tests.py`), the measured performance
   table (about 25.5 fps at 400×250, 31.4 fps at 320×200) and the limitation that
   this is a pure-Python rasterizer with no shadows or anti-aliasing.
