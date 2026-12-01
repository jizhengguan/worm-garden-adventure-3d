# 答辩速查 / Oral defense cheat sheet

> 老师最可能问三类：**这段代码干什么**、**为什么这样做**、**你演示一下**。
> 回答顺序：先一句话说作用 → 再说输入/输出 → 再说公式或步骤 → 最后说为什么这样设计。
> 不确定的代码不要编：**“I need to check that exact line, but its role is …”**，然后打开代码看。

---

## 0. 30 秒项目介绍（背下来）

**English:**
> This is a 2D-to-3D conversion of the supplied worm maze game. The world uses X east, Y up,
> Z south, with one world unit per maze cell. I wrote a software renderer in NumPy:
> 4×4 model/view/projection matrices, near-plane clipping, triangle rasterization with a
> Z-buffer, flat ambient+diffuse lighting, and Pillow-generated textures. Pygame only opens
> the window, handles input and draws the HUD. The gameplay keeps the original apples, birds,
> water, jump, score, timer and level progression. Part B adds depth fog and a smoothed
> third-person follow camera.

**中文意思：** 2D 转 3D；世界坐标 X 东、Y 上、Z 南，一格 1 单位；NumPy 写软件渲染器（4×4 矩阵、近平面裁剪、三角形光栅化 + Z-buffer、ambient+diffuse 光照、Pillow 纹理）；Pygame 只负责窗口/输入/HUD；玩法保留苹果、鸟、水、跳跃、分数、计时、关卡；Part B 是雾和跟随相机。

---

## 1. 两分钟讲清渲染管线

**English:**
> A vertex starts in local space. The model matrix puts it in world space, the view matrix
> puts it in camera space, and the projection matrix produces clip coordinates. After
> perspective division we get NDC and then screen pixels.
>
> For every triangle I first back-face cull it using the world normal and the vector to the
> eye. If it crosses the near plane I clip it with Sutherland–Hodgman. Then I project the
> vertices, compute edge functions and barycentric weights over the screen bounding box,
> interpolate 1/z and UV, and test the Z-buffer. Only the nearest pixel is shaded. Shading is
> ambient + diffuse from the triangle normal; the texture is sampled with nearest or bilinear
> filtering; fog blends toward a deep-blue colour by camera depth. The result is written into
> a NumPy RGB framebuffer and a float Z-buffer. Pygame then presents that framebuffer and draws
> the HUD on top.

**中文要点：** local → model → world → view → camera → projection → NDC → screen；逐三角形背面剔除 → 近平面裁剪 → 投影 → 边函数/重心坐标 → 1/z 与 UV → Z-test → 光照/纹理/雾 → 写 framebuffer；Pygame 只显示。

---

## 2. 最可能被问的 12 个问题

### Q1. “Explain this function / what does this line do?”

**万能回答结构：**
> This is in `engine.py` / `game.py`. It takes … and produces … . The key step is … .
> I use it because … .

**中文：** 先定位文件/函数，说输入输出，再说关键一行，最后说为什么需要它。

如果完全没印象：
> I need to look at the exact line, but I know this part is responsible for … . May I open it?
> （我需要看一下这一行的具体实现，但我知道它负责……，我可以打开确认吗？）

---

### Q2. “Why X/Z for the ground and Y for height?”

**Answer:**
> I use a right-handed world: X east, Y up, Z south. The maze is on the X–Z plane and Y is
> height. One cell is exactly one world unit, so cell (col,row) has centre
> `(col+0.5, 0, row+0.5)`. This also matches the handbook convention and makes the jump a real
> Y coordinate instead of a screen offset.

**代码：** `game.py` 的 `cell_center()`、`Maze.generate()`。

---

### Q3. “How does the camera / look-at matrix work?”

**Answer:**
> The camera has an eye, a target and a world-up vector. I build an orthonormal basis:
> `f = normalize(target − eye)`, `r = normalize(f × up)`, `u = r × f`. The view matrix puts
> r, u, f in its rows and the negative dot products in the translation column, so a world
> point becomes camera-space coordinates.

**代码：** `engine.py` 的 `look_at()`、`Camera.view()`。

**为什么 `r = f × up` 而不是 `up × f`：** 我们相机看向 +Z；`f × up` 才得到 +X 的 right，否则场景左右镜像。这是调试时实际踩过的坑。

---

### Q4. “Perspective vs orthographic — what is the difference in the code?”

**Answer:**
> Perspective divides by depth: `f = 1/tan(fov/2)`, `sx = W/2 + (f/aspect)·x/z`,
> `sy = H/2 − f·y/z`. Distant objects shrink.
> Orthographic uses a fixed half-height: `sx = W/2 + x·(H/(2·half_height))`, no division by z,
> so size is independent of depth. The same Z-buffer and clipping code is reused, but for
> orthographic the depth interpolation is linear in screen space; for perspective it is
> perspective-correct through 1/z.

**代码：** `perspective_matrix()`、`orthographic_matrix()`、`_project()`、`_raster()`。
**演示：** 按 `P`，比较远处墙的大小。

---

### Q5. “How does the Z-buffer / rasterizer work?”

**Answer:**
> For a projected triangle I compute the signed area with edge functions. A pixel inside has
> all three edge values with the same sign. The barycentric weights are the edge values divided
> by the area. Under perspective I interpolate `1/z`, `u/z`, `v/z` linearly, then divide by the
> interpolated `1/z`; this gives the correct depth and texture coordinates. A pixel is written
> only if its depth is smaller than the value already in the Z-buffer. That is why a nearer
> wall hides a farther one independent of drawing order.

**代码：** `engine.py` 的 `_raster()`。
**公式：**
```
A = (x1−x0)(y2−y0) − (y1−y0)(x2−x0)
1/z = w0/z0 + w1/z1 + w2/z2      (w = edge values)
z = A / (1/z)
```
**测试：** `tests.py` 先画 z=5 的蓝色三角形，再画 z=3 的红色三角形，检查中心像素是红色。

---

### Q6. “Why near-plane clipping? What happens without it?”

**Answer:**
> If a vertex is behind the camera, its camera-space z is negative. Perspective division by a
> negative or near-zero depth produces huge inverted triangles, or division by zero. I clip the
> triangle against z = near in camera space using Sutherland–Hodgman, interpolating position
> and UV along the cut edge, then triangulate the resulting polygon as a fan.

**代码：** `engine.py` 的 `_clip_near()`、`draw_mesh()`。
**测试：** `test_clip_and_zbuffer()` 检查一个顶点在近平面后的三角形仍返回合法多边形。

---

### Q7. “Where is the lighting? How do you compute it?”

**Answer:**
> It is flat per-triangle shading. I compute the world-space normal from the transformed
> triangle edges. With a unit light direction L, `I = ka + kd·max(0, n·L)`, with ka = 0.34 and
> kd = 0.70. I multiply the material or texture colour by I. The top faces are brighter because
> their normal points up toward the light.

**代码：** `engine.py` 的 `draw_mesh()` 中 `intensity = …`。
**公式：** `I = 0.34 + 0.70·max(0, n·L)`。

---

### Q8. “How are textures generated and mapped?”

**Answer:**
> They are generated procedurally with Pillow: grass, stone bricks, checker and water. Each
> mesh vertex has UV coordinates; the material has a UV scale (for example the wall texture
> repeats along the wall length). In the rasterizer I interpolate UV perspective-correctly and
> sample the texture, either nearest-neighbour or bilinear with the T key.

**代码：** `engine.py` 的 `make_grass_texture()`、`make_stone_texture()`、`Texture.sample()`。
**演示：** 按 `T` 对比 nearest / bilinear。

---

### Q9. “How does jumping work? How high can the worm jump?”

**Answer:**
> It is a real vertical simulation, not a screen offset. On Space, if grounded, `vy = 4.6`.
> Every frame `vy -= 10.5·dt` and `player_y += vy·dt`; when `player_y <= 0` I clamp to 0 and set
> grounded. The ideal peak is `v0²/(2g) = 4.6²/(2·10.5) ≈ 1.01` world units. Water only catches
> the worm when its feet are below 0.28, and bird collision uses a vertical tolerance of 0.38,
> so a high jump clears both.

**代码：** `game.py` 的 `update()` 垂直部分、`_check_collisions()`。
**演示：** 跳过水坑和鸟。

---

### Q10. “How does collision work?”

**Answer:**
> Movement is split into small substeps (max 0.08 units) and X and Z are resolved separately.
> For each axis I test a circle of radius 0.22 against the wall AABBs built from the same wall
> runs as the rendered geometry. If the circle hits, that axis is rejected, so the worm slides
> along the wall instead of tunnelling. Apples use a 3D distance test (0.42); water and birds
> add height rules.

**代码：** `game.py` 的 `_move()`、`_hits_wall()`、`circle_hits_aabb()`、`_check_collisions()`。

---

### Q11. “Why do the walls look flat / why only the top at the default view?”

**Answer:**
> It is a deliberate level-of-detail choice. At the default near-top-down pitch (80°) the side
> faces are almost edge-on, so I submit only the 2-triangle top quad. At lower camera angles
> (preset 2, preset 3, or orbiting) the code automatically adds one 2-triangle side face facing
> the camera. This keeps the maze readable and cuts the wall triangle count by about two thirds
> compared with a 12-triangle box.

**代码：** `game.py` 的 `make_wall_mesh()`、`wall_entities()` 中的 `top_down = pitch > 60°`。
**演示：** 按 `1` 俯视，按 `2` 侧视，对比墙的高度。

---

### Q12. “What are the two Part B extensions?”

**Answer:**
> First, depth fog: per pixel I compute
> `f = clamp((z−12)/(34−12), 0, 1)·0.45` and blend the shaded colour toward a deep-blue fog
> colour. `G` toggles it for a before/after comparison.
> Second, a smoothed third-person follow camera: every frame the camera target is
> `0.82·target + 0.18·worm_position`, which removes jitter. Preset 3 uses it.

**代码：** `engine.py` 的 fog blend；`game.py` 的 `_follow_target`。
**演示：** `G` 开关雾；`3` 跟随。

### Q13. “What extra features did you add?”

**Answer:**
> A start screen and a pause menu, plus three transform skins. The game has a small state
> machine: `start`, `playing`, `paused`. Enter or Space starts; Esc pauses and resumes; R
> restarts; Q quits from the pause menu. Press C to cycle the player model: worm, car, plane.
> The skins only change the geometry; collision still uses the same 0.22 circle, so they do
> not change the gameplay.

**中文：** 开始界面、暂停菜单、C 键变形（虫子/汽车/飞机）；皮肤只是视觉，碰撞不变。
**演示：** 开始界面按 Enter，游戏中按 C，按 Esc 暂停。

---

## 3. 其他高频问题（一句话回答）

- **Why NumPy/Pygame/Pillow?** NumPy for matrices/rasterization; Pygame for window, input, presenting the framebuffer and HUD; Pillow for procedural textures. No game engine or GPU renderer.
- **Is this a real 3D pipeline?** Yes: 4×4 matrices, camera basis, near clipping, triangle rasterization, Z-buffer. Pygame does not do the 3D math.
- **Why is the maze 10×10?** A pure-Python software rasterizer is CPU-bound; 10×10 keeps ~25 fps. The constants `MAZE_COLS/MAZE_ROWS` can be changed, but a 23×15 maze is much slower; the handbook explicitly allows starting with a small maze.
- **Biggest limitation?** Pure-Python performance, no shadows/anti-aliasing, the follow camera can clip a wall, and fog is one uniform layer.
- **How did you test?** `tests.py`, 18 checks: matrix composition, normal matrix, both projections, near clip, Z-buffer, cell centres, circle/AABB, movement, jump > 0.8, apple, water height rule, bird height rule, finish.
- **How did you measure performance?** `time.perf_counter()` around repeated renders; average/best of runs; table in the report; about 25 fps at 400×250, ~31 fps at 320×200.
- **Why does the report say walls are 0.9 high?** `WALL_H = 0.9`, `WALL_T = 0.18` in `game.py`.
- **What is the fog formula?** `f = clamp((z−12)/(34−12),0,1)·0.45`.
- **What is the jump peak?** `v0²/(2g) = 4.6²/(2·10.5) ≈ 1.01` units.
- **Where is the start/finish?** Inside the closed boundary: start cell (0, row), finish cell (cols−1, row); the outer boundary has no openings, so the player cannot leave the maze.

---

## 4. 代码热点地图（被问到就打开这里）

| 文件 / 函数 | 作用 | 一句话 |
|---|---|---|
| `engine.py` `look_at` | 视图矩阵 | 由 eye/target/up 构造相机基 |
| `engine.py` `perspective_matrix` / `orthographic_matrix` | 投影 | 透视除以 z；正交固定比例 |
| `engine.py` `Mesh` / `Texture` | 网格与纹理 | 顶点、三角形、UV；Pillow 纹理采样 |
| `engine.py` `_clip_near` | 近平面裁剪 | Sutherland–Hodgman，插值 UV |
| `engine.py` `draw_mesh` | 逐三角形管线 | 变换、背面剔除、光照、裁剪、投影 |
| `engine.py` `_raster` | 光栅化 + Z-buffer | 边函数、重心、1/z、UV、雾 |
| `game.py` `Maze.generate` / `_build_runs` | 迷宫 | 递归回溯；合并墙段；碰撞 AABB |
| `game.py` `make_wall_mesh` / `wall_entities` | 墙体 LOD | 俯视只画顶；低角度加侧面 |
| `game.py` `_move` / `_hits_wall` | 移动碰撞 | 子步 + 圆 vs AABB，分轴滑动 |
| `game.py` `update` / `_check_collisions` | 跳跃与危险 | 重力；水 0.28；鸟 0.38；苹果 3D |
| `game.py` `draw_minimap` | 小地图 | 屏幕空间 2D 绘制，不参与 3D |
| `tests.py` | 自动测试 | 18 项，数学 + 玩法 |

---

## 5. 数字速记

- 网格：10×10，1 格 = 1 世界单位
- 墙：高 0.9，厚 0.18
- 虫子：半径 0.22，速度 4.6
- 跳跃：v0 = 4.6，g = 10.5，峰值 ≈ 1.01，滞空 ≈ 0.88 s
- 水：脚低于 0.28 才判定
- 鸟：垂直容差 0.38
- 相机：FOV 55°，near 0.06，far 120；默认俯视 pitch 80°，distance 14.5
- 雾：12 到 34，强度 0.45
- 默认渲染：400×250，约 750 三角形，约 25 fps；320×200 约 31 fps

---

## 6. 如果被问住

不要说“我不知道”就结束，也不要用编的。用这三句：

1. **定位**：“This is in `engine.py`, in the rasterizer / in `game.py`, in the movement code.”
2. **作用**：“Its job is to …; it takes … and produces ….”
3. **确认**：“I would like to open the exact line to be precise — may I?”

中文：先说文件/模块 → 说它负责什么、输入输出 → 请求打开代码确认。老师通常接受这种诚实且有条理的回答。

---

## 7. 演示顺序（老师让你“演示一下”时）

1. 启动：`python main.py`，默认俯视，指 HUD + 小地图。
2. `P`：透视 ↔ 正交。
3. `1 / 2 / 3`：俯视、侧视、跟随。
4. `M`：小地图开关。
5. `Space`：跳水坑/鸟。
6. 捡苹果 → 烟花；`F` 也可放烟花。
7. `G`：雾 before/after。
8. `F1`：线框；`F3`：深度图。
9. `F5`：分辨率切换，指 HUD 的 ms/tris。
10. 收齐苹果到终点，升关。

演示前先跑：

```powershell
python tests.py
```

看到 `ALL 18 CHECKS PASSED` 再开始。
