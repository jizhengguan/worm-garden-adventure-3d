"""Software 3D engine: math, camera, meshes, textures, z-buffer rasterizer.

World convention: X = east, Y = up, Z = south. One maze cell = 1 world unit.
The renderer writes into a NumPy RGB framebuffer plus a float depth buffer,
then Pygame only presents the finished image and draws the HUD.
"""
import math
import numpy as np
import pygame
from PIL import Image, ImageDraw

# ----------------------------------------------------------------------------
# 4x4 matrix helpers (column vectors, right-handed, +Z forward in camera space)
# ----------------------------------------------------------------------------

def identity():
    return np.eye(4, dtype=float)


def translation(x, y, z):
    m = np.eye(4, dtype=float)
    m[0, 3], m[1, 3], m[2, 3] = x, y, z
    return m


def scaling(x, y, z):
    m = np.eye(4, dtype=float)
    m[0, 0], m[1, 1], m[2, 2] = x, y, z
    return m


def rotation_x(angle):
    c, s = math.cos(angle), math.sin(angle)
    m = np.eye(4, dtype=float)
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    return m


def rotation_y(angle):
    c, s = math.cos(angle), math.sin(angle)
    m = np.eye(4, dtype=float)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def rotation_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    m = np.eye(4, dtype=float)
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
    return m


def matmul(*mats):
    out = mats[0]
    for m in mats[1:]:
        out = out @ m
    return out


def transform_point(m, p):
    v = np.array([p[0], p[1], p[2], 1.0], dtype=float)
    return (m @ v)[:3]


def transform_direction(m, d):
    v = np.array([d[0], d[1], d[2], 0.0], dtype=float)
    return (m @ v)[:3]


def normal_matrix(m):
    return np.linalg.inv(m[:3, :3]).T


def normalize(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    if n < 1e-9:
        raise ValueError("Zero-length vector")
    return v / n


def perspective_matrix(fov_y_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fov_y_deg) / 2.0)
    m = np.zeros((4, 4), dtype=float)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (far - near)
    m[2, 3] = -2.0 * far * near / (far - near)
    m[3, 2] = 1.0
    return m


def orthographic_matrix(half_height, aspect, near, far):
    half_w = half_height * aspect
    m = np.zeros((4, 4), dtype=float)
    m[0, 0] = 1.0 / half_w
    m[1, 1] = 1.0 / half_height
    m[2, 2] = 2.0 / (far - near)
    m[2, 3] = -(far + near) / (far - near)
    m[3, 3] = 1.0
    return m


def look_at(eye, target, up=(0.0, 1.0, 0.0)):
    eye = np.asarray(eye, dtype=float)
    target = np.asarray(target, dtype=float)
    forward = normalize(target - eye)
    right = normalize(np.cross(forward, np.asarray(up, dtype=float)))
    upv = np.cross(right, forward)
    m = np.eye(4, dtype=float)
    m[0, :3] = right
    m[1, :3] = upv
    m[2, :3] = forward
    m[0, 3] = -right @ eye
    m[1, 3] = -upv @ eye
    m[2, 3] = -forward @ eye
    return m


# ----------------------------------------------------------------------------
# Camera
# ----------------------------------------------------------------------------

class Camera:
    def __init__(self, fov_y=55.0, near=0.06, far=120.0):
        self.target = np.array([11.5, 0.0, 7.5])
        self.distance = 19.0
        self.yaw = 0.0          # radians, 0 = looking north (−Z)
        self.pitch = math.radians(52.0)
        self.fov_y = fov_y
        self.near = near
        self.far = far
        self.projection = "perspective"
        self.ortho_height = 9.0
        self.eye = np.zeros(3)
        self.update()

    def update(self):
        cp = math.cos(self.pitch)
        offset = np.array([
            self.distance * cp * math.sin(self.yaw),
            self.distance * math.sin(self.pitch),
            self.distance * cp * math.cos(self.yaw),
        ])
        self.eye = self.target + offset

    def view(self):
        return look_at(self.eye, self.target)

    def projection_matrix(self, aspect):
        if self.projection == "perspective":
            return perspective_matrix(self.fov_y, aspect, self.near, self.far)
        return orthographic_matrix(self.ortho_height, aspect, self.near, self.far)

    def orbit(self, dyaw, dpitch):
        self.yaw += dyaw
        self.pitch = max(math.radians(8.0), min(math.radians(88.0), self.pitch + dpitch))
        self.update()

    def zoom(self, factor):
        self.distance = max(3.0, min(45.0, self.distance * factor))
        self.update()

    def set_preset(self, index, player=None):
        if index == 1:      # elevated overview
            self.target = np.array([5.0, 0.2, 5.0])
            self.distance, self.yaw, self.pitch = 14.5, 0.0, math.radians(80.0)
        elif index == 2:    # low side view
            self.target = np.array([5.0, 0.8, 5.0])
            self.distance, self.yaw, self.pitch = 12.0, math.radians(28.0), math.radians(24.0)
        else:               # follow the worm
            p = player if player is not None else np.array([0.5, 0.0, 7.5])
            self.target = np.array([p[0], 0.9, p[2]])
            self.distance, self.yaw, self.pitch = 5.5, math.radians(0.0), math.radians(38.0)
        self.update()


# ----------------------------------------------------------------------------
# Meshes (local space, counter-clockwise winding when seen from outside)
# ----------------------------------------------------------------------------

class Mesh:
    def __init__(self, vertices, triangles, uvs=None):
        self.vertices = np.asarray(vertices, dtype=float)
        self.triangles = np.asarray(triangles, dtype=np.int32)
        if uvs is None:
            uvs = np.zeros((len(self.vertices), 2), dtype=float)
        self.uvs = np.asarray(uvs, dtype=float)

    @staticmethod
    def cube():
        faces = [
            # +Z
            ([(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)], (1, -1, 1)),
            # -Z
            ([(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)], (1, -1, -1)),
            # +X
            ([(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)], (1, -1, -1)),
            # -X
            ([(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)], (1, -1, -1)),
            # +Y
            ([(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)], (1, -1, -1)),
            # -Y
            ([(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)], (1, -1, -1)),
        ]
        verts, uvs, tris = [], [], []
        for quad, _ in faces:
            base = len(verts)
            verts.extend(quad)
            uvs.extend([(0, 0), (1, 0), (1, 1), (0, 1)])
            tris.extend([(base, base + 1, base + 2), (base, base + 2, base + 3)])
        return Mesh(verts, tris, uvs)

    @staticmethod
    def sphere(segments=12, rings=8):
        verts, uvs, tris = [], [], []
        for i in range(rings + 1):
            v = i / rings
            theta = v * math.pi
            for j in range(segments + 1):
                u = j / segments
                phi = u * 2.0 * math.pi
                verts.append((math.sin(theta) * math.cos(phi),
                              math.cos(theta),
                              math.sin(theta) * math.sin(phi)))
                uvs.append((u, v))
        for i in range(rings):
            for j in range(segments):
                a = i * (segments + 1) + j
                b = a + 1
                c = a + segments + 1
                d = c + 1
                tris.append((a, b, d))
                tris.append((a, d, c))
        return Mesh(verts, tris, uvs)

    @staticmethod
    def quad(size_x=1.0, size_z=1.0):
        verts = [(0, 0, 0), (size_x, 0, 0), (size_x, 0, size_z), (0, 0, size_z)]
        uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
        tris = [(0, 2, 1), (0, 3, 2)]  # normal +Y
        return Mesh(verts, tris, uvs)

    @staticmethod
    def disc(segments=20, radius=1.0):
        verts = [(0, 0, 0)]
        uvs = [(0.5, 0.5)]
        tris = []
        for i in range(segments):
            a = i / segments * 2.0 * math.pi
            verts.append((math.cos(a) * radius, 0.0, math.sin(a) * radius))
            uvs.append((0.5 + math.cos(a) * 0.5, 0.5 + math.sin(a) * 0.5))
        for i in range(segments):
            tris.append((0, 1 + i, 1 + (i + 1) % segments))
        return Mesh(verts, tris, uvs)


class Material:
    def __init__(self, base_color=(200, 200, 200), texture=None, uv_scale=(1.0, 1.0),
                 double_sided=False, emissive=0.0):
        self.base_color = np.array(base_color, dtype=float)
        self.texture = texture
        self.uv_scale = uv_scale
        self.double_sided = double_sided
        self.emissive = emissive


# ----------------------------------------------------------------------------
# Textures
# ----------------------------------------------------------------------------

class Texture:
    def __init__(self, array):
        self.array = np.asarray(array, dtype=np.uint8)

    @staticmethod
    def load(path):
        return Texture(np.asarray(Image.open(path).convert("RGB")))

    def sample(self, u, v, bilinear=False):
        h, w = self.array.shape[:2]
        u = np.mod(u, 1.0) * w
        v = np.mod(v, 1.0) * h
        if not bilinear:
            x = np.clip(u.astype(np.int32), 0, w - 1)
            y = np.clip(v.astype(np.int32), 0, h - 1)
            return self.array[y, x]
        x0 = np.floor(u).astype(np.int32)
        y0 = np.floor(v).astype(np.int32)
        fx = (u - x0)[..., None]
        fy = (v - y0)[..., None]
        x0 %= w
        y0 %= h
        x1 = (x0 + 1) % w
        y1 = (y0 + 1) % h
        c00 = self.array[y0, x0].astype(float)
        c10 = self.array[y0, x1].astype(float)
        c01 = self.array[y1, x0].astype(float)
        c11 = self.array[y1, x1].astype(float)
        top = c00 * (1 - fx) + c10 * fx
        bot = c01 * (1 - fx) + c11 * fx
        return (top * (1 - fy) + bot * fy).astype(np.uint8)


def make_grass_texture(path, size=128):
    rng = np.random.default_rng(7)
    img = Image.new("RGB", (size, size), (52, 118, 66))
    draw = ImageDraw.Draw(img)
    for _ in range(700):
        x, y = rng.integers(0, size, 2)
        tone = [(36, 92, 48), (64, 138, 76), (86, 158, 92)][rng.integers(0, 3)]
        draw.line((x, y, x + rng.integers(-1, 2), y - rng.integers(2, 7)), fill=tuple(int(c) for c in tone), width=1)
    img.save(path)


def make_stone_texture(path, size=96):
    """A light brick pattern with dark mortar lines: walls read as solid barriers."""
    rng = np.random.default_rng(11)
    img = Image.new("RGB", (size, size), (188, 146, 116))
    draw = ImageDraw.Draw(img)
    brick_h = 16
    for row in range(0, size, brick_h):
        draw.line((0, row, size, row), fill=(92, 60, 48), width=2)
        offset = 0 if (row // brick_h) % 2 == 0 else 16
        for x in range(-offset, size, 32):
            draw.line((x, row, x, row + brick_h), fill=(96, 62, 50), width=2)
            tone = [(204, 160, 126), (184, 138, 108), (214, 172, 138)][rng.integers(0, 3)]
            draw.rectangle((x + 2, row + 2, x + 30, row + brick_h - 2),
                           fill=tuple(int(c) for c in tone))
    for _ in range(160):
        x, y = rng.integers(0, size, 2)
        tone = (176, 126, 98) if rng.random() < 0.5 else (210, 168, 132)
        draw.point((x, y), fill=tone)
    img.save(path)


def make_checker_texture(path, size=64):
    img = Image.new("RGB", (size, size), (235, 245, 250))
    draw = ImageDraw.Draw(img)
    cell = size // 4
    for y in range(4):
        for x in range(4):
            if (x + y) % 2 == 0:
                draw.rectangle((x * cell, y * cell, (x + 1) * cell, (y + 1) * cell), fill=(8, 20, 34))
    img.save(path)


def make_water_texture(path, size=96):
    img = Image.new("RGB", (size, size), (32, 110, 175))
    draw = ImageDraw.Draw(img)
    for r in range(8, size // 2, 9):
        draw.ellipse((size // 2 - r, size // 2 - r // 2, size // 2 + r, size // 2 + r // 2),
                     outline=(120, 210, 250), width=2)
    img.save(path)


# ----------------------------------------------------------------------------
# Renderer
# ----------------------------------------------------------------------------

class Renderer:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.fb = np.zeros((height, width, 3), dtype=np.uint8)
        self.zbuf = np.full((height, width), np.inf, dtype=np.float32)
        self.light_dir = normalize((0.35, 0.9, 0.3))
        self.ambient = 0.34
        self.diffuse = 0.70
        self.fog_color = np.array([18, 58, 88], dtype=float)
        self.fog_start = 12.0
        self.fog_end = 34.0
        self.fog_strength = 0.45
        self.texture_filter = "nearest"
        self.wireframe = False
        self.show_depth = False
        self.stats = {"triangles": 0, "rasterized": 0, "pixels": 0}
        self._mesh_cache = {}

    def resize(self, width, height):
        self.width, self.height = width, height
        self.fb = np.zeros((height, width, 3), dtype=np.uint8)
        self.zbuf = np.full((height, width), np.inf, dtype=np.float32)

    def clear(self, top=(10, 40, 62), bottom=(3, 14, 26)):
        t = np.linspace(0.0, 1.0, self.height)[:, None]
        colors = (np.array(top, float)[None, :] * (1 - t) + np.array(bottom, float)[None, :] * t)
        self.fb[:] = colors.astype(np.uint8)[:, None, :]
        self.zbuf.fill(np.inf)

    def present(self, surface):
        img = pygame_image_from_array(self.fb)
        sw, sh = surface.get_size()
        iw, ih = img.get_size()
        scale = min(sw / iw, sh / ih)
        size = (max(1, int(iw * scale)), max(1, int(ih * scale)))
        img = pygame.transform.scale(img, size)
        surface.fill((0, 0, 0))
        surface.blit(img, ((sw - size[0]) // 2, (sh - size[1]) // 2))

    # -- geometry helpers ---------------------------------------------------
    @staticmethod
    def _edge(ax, ay, bx, by, px, py):
        return (bx - ax) * (py - ay) - (by - ay) * (px - ax)

    def _clip_near(self, poly):
        """Clip a camera-space polygon [(x,y,z,u,v)] against z >= near."""
        near = self.camera.near
        out = []
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            ain = a[2] >= near
            bin_ = b[2] >= near
            if ain:
                out.append(a)
            if ain != bin_:
                t = (near - a[2]) / (b[2] - a[2])
                out.append((a[0] + (b[0] - a[0]) * t,
                            a[1] + (b[1] - a[1]) * t,
                            near,
                            a[3] + (b[3] - a[3]) * t,
                            a[4] + (b[4] - a[4]) * t))
        return out

    def _project(self, cam_pt, proj, aspect):
        clip = proj @ np.array([cam_pt[0], cam_pt[1], cam_pt[2], 1.0])
        w = clip[3]
        if abs(w) < 1e-9:
            return None
        ndc = clip[:3] / w
        sx = (ndc[0] * 0.5 + 0.5) * self.width
        sy = (1.0 - (ndc[1] * 0.5 + 0.5)) * self.height
        return sx, sy

    def draw_mesh(self, mesh, model, material, camera, double_sided=False):
        self.camera = camera
        self._ortho = camera.projection == "orthographic"
        self.stats["triangles"] += len(mesh.triangles)
        view = camera.view()
        aspect = self.width / self.height
        proj = camera.projection_matrix(aspect)
        mvp = proj @ view @ model

        # transform all vertices once
        ones = np.ones((len(mesh.vertices), 1))
        world = (model @ np.hstack([mesh.vertices, ones]).T).T[:, :3]
        cams = (view @ np.hstack([world, ones]).T).T[:, :3]
        uvs = mesh.uvs

        eye = camera.eye
        light = self.light_dir
        for tri in mesh.triangles:
            a, b, c = int(tri[0]), int(tri[1]), int(tri[2])
            wa, wb, wc = world[a], world[b], world[c]
            ux, uy, uz = wb[0] - wa[0], wb[1] - wa[1], wb[2] - wa[2]
            vx, vy, vz = wc[0] - wa[0], wc[1] - wa[1], wc[2] - wa[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln < 1e-9:
                continue
            nx, ny, nz = nx / ln, ny / ln, nz / ln
            cx = (wa[0] + wb[0] + wc[0]) / 3.0
            cy = (wa[1] + wb[1] + wc[1]) / 3.0
            cz = (wa[2] + wb[2] + wc[2]) / 3.0
            if not (double_sided or material.double_sided):
                if nx * (eye[0] - cx) + ny * (eye[1] - cy) + nz * (eye[2] - cz) <= 0.0:
                    continue
            intensity = self.ambient + self.diffuse * max(0.0, nx * light[0] + ny * light[1] + nz * light[2])
            intensity = min(1.25, intensity)

            cam_tri = [
                (cams[a, 0], cams[a, 1], cams[a, 2], uvs[a, 0], uvs[a, 1]),
                (cams[b, 0], cams[b, 1], cams[b, 2], uvs[b, 0], uvs[b, 1]),
                (cams[c, 0], cams[c, 1], cams[c, 2], uvs[c, 0], uvs[c, 1]),
            ]
            if cam_tri[0][2] < camera.near and cam_tri[1][2] < camera.near and cam_tri[2][2] < camera.near:
                continue
            if cam_tri[0][2] < camera.near or cam_tri[1][2] < camera.near or cam_tri[2][2] < camera.near:
                poly = self._clip_near(cam_tri)
                if len(poly) < 3:
                    continue
                fans = [(poly[0], poly[i], poly[i + 1]) for i in range(1, len(poly) - 1)]
            else:
                fans = [cam_tri]

            for t0, t1, t2 in fans:
                p0 = self._project(t0, proj, aspect)
                p1 = self._project(t1, proj, aspect)
                p2 = self._project(t2, proj, aspect)
                if p0 is None or p1 is None or p2 is None:
                    continue
                self._raster(p0, p1, p2, t0[2], t1[2], t2[2],
                             (t0[3], t0[4]), (t1[3], t1[4]), (t2[3], t2[4]),
                             material, intensity)

    def _raster(self, p0, p1, p2, z0, z1, z2, uv0, uv1, uv2, material, intensity):
        x0, y0 = p0
        x1, y1 = p1
        x2, y2 = p2
        area = self._edge(x0, y0, x1, y1, x2, y2)
        if abs(area) < 1e-7:
            return
        if area < 0:
            x1, y1, z1, uv1, x2, y2, z2, uv2 = x2, y2, z2, uv2, x1, y1, z1, uv1
            area = -area
        minx = max(0, int(math.floor(min(x0, x1, x2))))
        maxx = min(self.width - 1, int(math.ceil(max(x0, x1, x2))))
        miny = max(0, int(math.floor(min(y0, y1, y2))))
        maxy = min(self.height - 1, int(math.ceil(max(y0, y1, y2))))
        if minx > maxx or miny > maxy:
            return
        if (maxx - minx + 1) * (maxy - miny + 1) < 3:
            return
        xs = (np.arange(minx, maxx + 1, dtype=np.float32) + 0.5)[None, :]
        ys = (np.arange(miny, maxy + 1, dtype=np.float32) + 0.5)[:, None]

        # edge functions as scalar coefficients: E(x,y) = a*x + b*y + c
        a0, b0 = y1 - y2, x2 - x1
        c0 = x1 * y2 - x2 * y1
        a1, b1 = y2 - y0, x0 - x2
        c1 = x2 * y0 - x0 * y2
        a2, b2 = y0 - y1, x1 - x0
        c2 = x0 * y1 - x1 * y0
        w0 = a0 * xs + b0 * ys + c0
        w1 = a1 * xs + b1 * ys + c1
        w2 = a2 * xs + b2 * ys + c2
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            return

        iz0, iz1, iz2 = 1.0 / z0, 1.0 / z1, 1.0 / z2
        if self._ortho:
            z = (w0 * z0 + w1 * z1 + w2 * z2) / area
        else:
            invz = w0 * iz0 + w1 * iz1 + w2 * iz2
            z = area / invz
        sub = self.zbuf[miny:maxy + 1, minx:maxx + 1]
        inside &= z < sub
        if not inside.any():
            return
        self.stats["rasterized"] += 1
        yy, xx = np.nonzero(inside)
        self.stats["pixels"] += int(yy.size)
        zi = z[yy, xx]
        if self._ortho:
            b0 = w0[yy, xx] / area
            b1 = w1[yy, xx] / area
            b2 = w2[yy, xx] / area
        else:
            iz = 1.0 / zi
            b0 = w0[yy, xx] * iz0 * iz
            b1 = w1[yy, xx] * iz1 * iz
            b2 = w2[yy, xx] * iz2 * iz
        u = (b0 * uv0[0] + b1 * uv1[0] + b2 * uv2[0]) * material.uv_scale[0]
        v = (b0 * uv0[1] + b1 * uv1[1] + b2 * uv2[1]) * material.uv_scale[1]

        if material.texture is not None:
            tex = material.texture.array
            th, tw = tex.shape[:2]
            if self.texture_filter == "bilinear":
                sampled = material.texture.sample(u, v, True).astype(np.float32)
            else:
                tx = (np.mod(u, 1.0) * tw).astype(np.int32) % tw
                ty = (np.mod(v, 1.0) * th).astype(np.int32) % th
                sampled = tex[ty, tx].astype(np.float32)
        else:
            sampled = np.empty((u.size, 3), dtype=np.float32)
            sampled[:] = material.base_color

        color = sampled * intensity + material.emissive * 255.0
        f = np.clip((zi - self.fog_start) / (self.fog_end - self.fog_start), 0.0, 1.0) * self.fog_strength
        color = color * (1.0 - f[:, None]) + self.fog_color[None, :] * f[:, None]
        self.fb[miny + yy, minx + xx] = np.clip(color, 0, 255).astype(np.uint8)
        sub[yy, xx] = zi

    def draw_point(self, pos, camera, size=2, color=(180, 230, 255)):
        """A small 3D particle: project, z-test, fill a small square."""
        view = camera.view()
        proj = camera.projection_matrix(self.width / self.height)
        c = (view @ np.array([pos[0], pos[1], pos[2], 1.0]))[:3]
        if c[2] < camera.near:
            return
        p = self._project((c[0], c[1], c[2]), proj, self.width / self.height)
        if p is None:
            return
        sx, sy = int(p[0]), int(p[1])
        for dy in range(-size, size + 1):
            for dx in range(-size, size + 1):
                x, y = sx + dx, sy + dy
                if 0 <= x < self.width and 0 <= y < self.height and c[2] < self.zbuf[y, x]:
                    self.fb[y, x] = color

    def draw_wireframe(self, camera):
        """Overlay mesh edges: cheap debug pass over the depth buffer."""
        # We do not keep the geometry list here; wireframe is drawn by the game
        # through draw_line3d calls instead.
        pass

    def draw_line3d(self, a, b, camera, color=(235, 245, 250)):
        view = camera.view()
        proj = camera.projection_matrix(self.width / self.height)
        ca = (view @ np.array([a[0], a[1], a[2], 1.0]))[:3]
        cb = (view @ np.array([b[0], b[1], b[2], 1.0]))[:3]
        if ca[2] < camera.near and cb[2] < camera.near:
            return
        if ca[2] < camera.near or cb[2] < camera.near:
            t = (camera.near - ca[2]) / (cb[2] - ca[2])
            c = ca + (cb - ca) * t
            if ca[2] < camera.near:
                ca = c
            else:
                cb = c
        pa = self._project((ca[0], ca[1], ca[2]), proj, self.width / self.height)
        pb = self._project((cb[0], cb[1], cb[2]), proj, self.width / self.height)
        if pa is None or pb is None:
            return
        x0, y0 = pa
        x1, y1 = pb
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for i in range(steps + 1):
            t = i / steps
            x = int(x0 + (x1 - x0) * t)
            y = int(y0 + (y1 - y0) * t)
            if 0 <= x < self.width and 0 <= y < self.height:
                self.fb[y, x] = color

    def depth_image(self):
        finite = np.isfinite(self.zbuf)
        if not finite.any():
            return
        mx = np.max(self.zbuf[finite])
        img = np.clip(1.0 - self.zbuf / mx, 0, 1) * 255
        img = np.nan_to_num(img, nan=0).astype(np.uint8)
        self.fb[:] = img[:, :, None]


def pygame_image_from_array(rgb):
    import pygame
    rgb = np.ascontiguousarray(rgb)
    return pygame.image.frombuffer(rgb.tobytes(), (rgb.shape[1], rgb.shape[0]), "RGB")
