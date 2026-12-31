"""Draws the pretend home in 3D, seen from the robot. Nothing here comes from a real home.
Usage: blender -b --factory-startup -P demo/scenes.py -- OUT_DIR [scale %] [scene ...]"""
import math
import random
import sys

import bpy

ARGS = sys.argv[sys.argv.index("--") + 1:]
OUT, SCALE, ONLY = ARGS[0], int(ARGS[1]) if len(ARGS) > 1 else 100, ARGS[2:]
MATS = {}


def mat(color, rough=0.6, metal=0.0, glow=0.0, kind=None):
    key = (color, rough, metal, glow, kind)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links
    p = n["Principled BSDF"]
    rgb = [((int(color[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4)] + [1]
    p.inputs["Base Color"].default_value = rgb
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if glow:
        p.inputs["Emission Color"].default_value = rgb
        p.inputs["Emission Strength"].default_value = glow
    if kind == "planks":
        at, b = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexBrick")
        turn = n.new("ShaderNodeMapping")
        turn.inputs["Rotation"].default_value[2] = math.pi / 2
        b.inputs["Color1"].default_value = rgb
        b.inputs["Color2"].default_value = [c * 0.72 for c in rgb[:3]] + [1]
        b.inputs["Mortar"].default_value = [c * 0.25 for c in rgb[:3]] + [1]
        for k, v in {"Scale": 1, "Mortar Size": 0.003, "Brick Width": 1.3, "Row Height": 0.13}.items():
            b.inputs[k].default_value = v
        link.new(at.outputs["Object"], turn.inputs[0])
        link.new(turn.outputs[0], b.inputs["Vector"])
        link.new(b.outputs["Color"], p.inputs["Base Color"])
    if kind == "cloth":
        noise, bump = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeBump")
        noise.inputs["Scale"].default_value = 90
        bump.inputs["Strength"].default_value = 0.25
        link.new(noise.outputs[0], bump.inputs["Height"])
        link.new(bump.outputs[0], p.inputs["Normal"])
    MATS[key] = m
    return m


def done(m, bevel=0.0, turn=(0, 0, 0)):
    o = bpy.context.object
    o.data.materials.append(m)
    o.rotation_euler = [math.radians(t) for t in turn]
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bevel, 5
    if o.type == "MESH":
        bpy.ops.object.shade_smooth()
        if bevel:
            o.modifiers.new("w", "WEIGHTED_NORMAL")
    return o


def box(x, y, z, w, d, h, m, bevel=0.01, turn=(0, 0, 0)):
    """x, y: the middle. z: the underside."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + h / 2))
    bpy.context.object.scale = (w, d, h)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return done(m, min(bevel, min(w, d, h) * 0.49), turn)


def ball(x, y, z, w, d, h, m, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.5, location=(x, y, z))
    bpy.context.object.scale = (w, d, h)
    return done(m, 0, turn)


def can(x, y, z, r, h, m, bevel=0.006, turn=(0, 0, 0), top=None):
    bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=r, radius2=r if top is None else top, depth=h, location=(x, y, z + h / 2))
    return done(m, bevel, turn)


def rod(a, b, r, m):
    d = [q - p for p, q in zip(a, b)]
    size = math.sqrt(sum(v * v for v in d))
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=size, location=[(p + q) / 2 for p, q in zip(a, b)])
    o = done(m)
    o.rotation_euler = (0, math.acos(d[2] / size), math.atan2(d[1], d[0]))
    for e in (a, b):
        ball(*e, 2 * r, 2 * r, 2 * r, m)


WHITE, OAK, DARK, BRASS = mat("f3eee4", 0.5), mat("b98a5b", 0.45), mat("2b2b2e", 0.4), mat("c9a050", 0.25, 1.0)
WALNUT, GREEN, LEAF, CREAM = mat("7a5236", 0.45), mat("3f6b52", 0.5), mat("3d7a4a", 0.45), mat("efe6d3", 0.9, kind="cloth")


def lamp(kind, at, power, size=1.0, color=(1, 1, 1), turn=(0, 0, 0)):
    bpy.ops.object.light_add(type=kind, location=at, rotation=[math.radians(t) for t in turn])
    o = bpy.context.object.data
    o.energy, o.color = power, color
    if kind == "AREA":
        o.size = size
    if kind == "SUN":
        o.angle = math.radians(2)
    bpy.context.object.visible_camera = False


def shell(wall, w=5.4, far=2.6, near=-2.9, h=2.6, floor="b07b4f", hole=None):
    """Floor, ceiling and walls. hole: (x, width, z, height) of a window or glass door in the far wall."""
    m, mid, deep = mat(wall, 0.9), (far + near) / 2, far - near
    box(0, mid, -0.1, w, deep, 0.1, mat(floor, 0.32, kind="planks"), 0)
    box(0, mid, h, w + 1, deep + 1, 0.1, mat("f6f3ec", 0.9), 0)
    for s in (-1, 1):
        box(s * (w / 2 + 0.15), mid, 0, 0.3, deep + 0.6, h + 0.02, m, 0)
        box(s * (w / 2 - 0.01), mid, 0, 0.03, deep, 0.11, WHITE, 0.006)
    box(0, near - 0.05, 0, w, 0.1, h, m, 0)
    if not hole:
        box(0, far + 0.05, 0, w, 0.1, h, m, 0)
        box(0, far - 0.01, 0, w, 0.03, 0.11, WHITE, 0.006)
        return
    x, hw, z, hh = hole
    for a, b in ((-w / 2, x - hw / 2), (x + hw / 2, w / 2)):
        box((a + b) / 2, far + 0.05, 0, b - a, 0.1, h, m, 0)
        box((a + b) / 2, far - 0.01, 0, b - a, 0.03, 0.11, WHITE, 0.006)
    if z:
        box(x, far + 0.05, 0, hw, 0.1, z, m, 0)
        box(x, far - 0.01, 0, hw, 0.03, 0.11, WHITE, 0.006)
        box(x, far - 0.05, z - 0.04, hw + 0.2, 0.2, 0.04, WHITE)
    box(x, far + 0.05, z + hh, hw, 0.1, h - z - hh, m, 0)
    for s in (-1, 1):
        box(x + s * hw / 2, far, z, 0.07, 0.14, hh, WHITE)
    for zz in (z, z + hh - 0.05):
        box(x, far, zz, hw, 0.14, 0.06, WHITE)
    box(x, far + 0.02, z, 0.035, 0.05, hh, WHITE)
    if z:
        box(x, far + 0.02, z + hh * 0.55, hw, 0.05, 0.035, WHITE)
    box(0, far + 9, -0.3, 40, 17, 0.1, mat("7fae5e", 0.9), 0)
    random.seed(4)
    for i in range(16):
        s = random.uniform(1.4, 2.8)
        ball(-10 + i * 1.35, far + random.uniform(6, 9), s * 0.35, s, s, s, mat(random.choice(("4f8a4d", "62994f", "3f7646")), 0.9))
    lamp("AREA", (x, far + 0.5, z + hh / 2), 90 * hw * hh, max(hw, hh), (0.9, 0.96, 1), (-90, 0, 0))


def plant(x, y, size=1.0, pot="c96f4a"):
    can(x, y, 0, 0.13 * size, 0.28 * size, mat(pot, 0.7), 0.01, top=0.17 * size)
    can(x, y, 0.265 * size, 0.15 * size, 0.02 * size, mat("3a2a20", 0.9))
    random.seed(int(x * 10) + 7)
    for i in range(15):
        a, lean, long = i * 2.4, 12 + i * 3.6, (0.62 + random.random() * 0.25) * size
        r = math.radians(lean)
        ball(x + math.cos(a) * math.sin(r) * long * 0.55, y + math.sin(a) * math.sin(r) * long * 0.55, 0.28 * size + math.cos(r) * long * 0.55, 0.13 * size, 0.02 * size, long, LEAF if i % 3 else mat("5b9a57", 0.45)).rotation_euler = (0, r, a)


def art(x, y, z, w, h, back, shapes, side=0):
    """A framed print. side: 0 on the far wall, -1 left, 1 right."""
    def put(dx, dz, ww, hh, out, m, round_=False):
        if side:
            box(x - side * out, y + dx, z + dz - hh / 2, 0.02, ww, hh, m, ww * 0.49 if round_ else 0.004)
        elif round_:
            can(x + dx, y - out, z + dz - 0.005, ww / 2, 0.012, m, 0.001, (90, 0, 0))
        else:
            box(x + dx, y - out, z + dz - hh / 2, ww, 0.02, hh, m, 0.004)
    put(0, 0, w + 0.06, h + 0.06, 0.01, WALNUT)
    put(0, 0, w, h, 0.018, mat(back, 0.8))
    for i, (dx, dz, s, c) in enumerate(shapes):
        put(dx, dz, s, s, 0.03 + i * 0.004, mat(c, 0.8), True)


def pendant(x, y, z, color="e9b44c"):
    rod((x, y, z + 0.2), (x, y, 2.6), 0.006, DARK)
    can(x, y, z, 0.17, 0.2, mat(color, 0.4), 0.004, top=0.04)
    ball(x, y, z + 0.02, 0.1, 0.1, 0.1, mat("fff0cf", glow=9))
    lamp("POINT", (x, y, z - 0.08), 14, color=(1, 0.82, 0.6))


def floor_lamp(x, y):
    can(x, y, 0, 0.15, 0.025, BRASS)
    rod((x, y, 0.02), (x, y, 1.45), 0.011, BRASS)
    can(x, y, 1.42, 0.2, 0.26, mat("fbe9c8", 0.9, glow=1.6), 0.004, top=0.14)
    lamp("POINT", (x, y, 1.4), 18, color=(1, 0.8, 0.55))


def rug(x, y, rx, ry, a="efe6d3", b="4f8580"):
    for i, (k, c) in enumerate(((1, b), (0.93, a), (0.72, b), (0.68, a))):
        can(x, y, 0.001 + i * 0.003, 1, 0.012, mat(c, 0.95, kind="cloth"), 0).scale = (rx * k, ry * k, 1)


def door(x, y, color, glass=False, side=0):
    c, w, h = mat(color, 0.4), 0.92, 2.05
    turn = lambda dx, out: (x - side * out, y + dx) if side else (x + dx, y - out)
    def put(dx, z, ww, hh, out, m, b=0.012):
        px, py = turn(dx, out)
        box(px, py, z, 0.05 if side else ww, ww if side else 0.05, hh, m, b)
    for s in (-1, 1):
        put(s * 0.51, 0, 0.1, h + 0.08, 0.015, WHITE)
    put(0, h, 1.12, 0.1, 0.015, WHITE)
    put(0, 0.01, w, h - 0.01, 0.005, c)
    for dx in (-0.2, 0.2):
        put(dx, 0.2, 0.3, 0.72, 0.02, c, 0.02)
        put(dx, 1.08, 0.3, 0.75, 0.02, mat("eaf5ff", 0.1, glow=2.2) if glass else c, 0.02)
    px, py = turn(0.38, 0.07)
    ball(px, py, 1.0, 0.06, 0.06, 0.06, BRASS)


def person(x, y):
    red, jeans, skin, hair = mat("c8392e", 0.85, kind="cloth"), mat("33507c", 0.85, kind="cloth"), mat("d9a27c", 0.55), mat("3b2519", 0.7)
    for s in (-1, 1):
        rod((x + s * 0.1, y, 0.12), (x + s * 0.09, y, 0.86), 0.082, jeans)
        ball(x + s * 0.11, y - 0.07, 0.05, 0.13, 0.3, 0.12, WHITE)
        rod((x + s * 0.21, y, 1.36), (x + s * 0.3, y - 0.03, 1.08), 0.058, red)
    rod((x + 0.3, y - 0.03, 1.08), (x + 0.2, y - 0.26, 1.2), 0.05, red)
    ball(x + 0.18, y - 0.31, 1.22, 0.1, 0.1, 0.1, skin)
    rod((x - 0.3, y - 0.03, 1.08), (x - 0.31, y - 0.08, 0.86), 0.05, red)
    ball(x - 0.31, y - 0.09, 0.79, 0.1, 0.1, 0.12, skin)
    can(x + 0.17, y - 0.38, 1.18, 0.045, 0.1, mat("f2c14e", 0.4), 0.008)
    box(x, y, 0.84, 0.42, 0.26, 0.62, red, 0.12)
    can(x, y, 1.44, 0.055, 0.12, skin)
    ball(x, y - 0.01, 1.63, 0.21, 0.23, 0.27, skin)
    ball(x, y + 0.005, 1.715, 0.25, 0.27, 0.2, hair, (-14, 0, 0))
    ball(x, y - 0.125, 1.62, 0.035, 0.04, 0.045, skin)
    for s in (-1, 1):
        ball(x + s * 0.045, y - 0.115, 1.655, 0.022, 0.014, 0.026, DARK)


def dog(x, y, z):
    """Asleep on its side, head to the right."""
    data = bpy.data.metaballs.new("dog")
    data.resolution = data.render_resolution = 0.012
    o = bpy.data.objects.new("dog", data)
    bpy.context.collection.objects.link(o)
    data.materials.append(mat("f4e9d6", 0.9))
    for dx, dy, dz, sx, sy, sz in (
        (-0.12, 0, 0.14, 0.27, 0.17, 0.15), (0.1, 0, 0.14, 0.24, 0.16, 0.14), (-0.27, -0.03, 0.12, 0.17, 0.17, 0.14),
        (0.28, -0.03, 0.17, 0.14, 0.13, 0.12), (0.41, -0.07, 0.16, 0.13, 0.12, 0.105), (0.52, -0.1, 0.12, 0.1, 0.075, 0.065),
        (0.26, -0.19, 0.05, 0.19, 0.055, 0.05), (0.32, -0.12, 0.05, 0.19, 0.055, 0.05), (-0.16, -0.2, 0.05, 0.18, 0.055, 0.05),
        (-0.42, -0.1, 0.06, 0.1, 0.05, 0.045), (-0.44, -0.2, 0.05, 0.1, 0.045, 0.04), (-0.36, -0.27, 0.045, 0.1, 0.04, 0.035),
    ):
        e = data.elements.new(type="ELLIPSOID")
        e.co, e.size_x, e.size_y, e.size_z, e.radius, e.stiffness = (dx, dy, dz), sx, sy, sz, 1.35, 3
    o.location = (x, y, z)
    brown = mat("6b4630", 0.9)
    ball(x + 0.36, y - 0.16, z + 0.17, 0.1, 0.035, 0.17, brown, (0, 14, 12))
    ball(x + 0.4, y + 0.04, z + 0.25, 0.1, 0.05, 0.12, brown, (0, 30, 0))
    ball(x + 0.605, y - 0.115, z + 0.135, 0.045, 0.045, 0.035, DARK)
    for k in range(7):
        a = math.radians(200 + k * 23)
        ball(x + 0.46 + math.cos(a) * 0.022, y - 0.172, z + 0.185 + math.sin(a) * 0.012, 0.01, 0.01, 0.01, DARK)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.112, minor_radius=0.016, location=(x + 0.285, y - 0.03, z + 0.165), rotation=(0, math.radians(78), math.radians(-12)))
    done(mat("e0218a", 0.4))


def couch(x, y, w=2.3, color="d8823f"):
    c = mat(color, 0.95, kind="cloth")
    for s in (-1, 1):
        box(x + s * (w / 2 - 0.12), y, 0.12, 0.24, 0.92, 0.5, c, 0.09)
        for d in (-0.36, 0.36):
            can(x + s * (w / 2 - 0.14), y + d, 0, 0.018, 0.13, WALNUT, top=0.028)
    box(x, y, 0.12, w - 0.3, 0.88, 0.17, c, 0.04)
    box(x, y + 0.34, 0.2, w - 0.34, 0.24, 0.62, c, 0.1)
    n = (w - 0.5) / 2
    for s in (-1, 1):
        box(x + s * n / 2, y - 0.1, 0.27, n - 0.01, 0.72, 0.17, c, 0.06)
        box(x + s * n / 2, y + 0.2, 0.42, n - 0.03, 0.2, 0.42, c, 0.09, (-10, 0, 0))


def living(pet=False):
    shell("c9d6cf", hole=(-1.35, 1.7, 0.75, 1.35))
    rug(0.1, 0.2, 1.75, 1.05)
    couch(0.75, 1.75)
    box(-0.03, 1.72, 0.43, 0.42, 0.15, 0.4, mat("2f6f6d", 0.95, kind="cloth"), 0.07, (-16, 0, 14))
    plant(-1.0, 1.95, 1.35)
    floor_lamp(2.3, 1.95)
    art(0.45, 2.6, 1.6, 0.62, 0.8, "f4ecdc", ((-0.06, 0.08, 0.34, "e9b44c"), (0.1, -0.12, 0.22, "c9503c")))
    art(1.22, 2.6, 1.6, 0.62, 0.8, "f4ecdc", ((0.05, -0.05, 0.38, "2f6f6d"), (-0.1, 0.18, 0.16, "d8823f")))
    can(-0.75, 0.35, 0.34, 0.42, 0.04, OAK)
    for i in range(3):
        a = i * 2.09 + 0.5
        rod((-0.75 + math.cos(a) * 0.16, 0.35 + math.sin(a) * 0.16, 0.34), (-0.75 + math.cos(a) * 0.32, 0.35 + math.sin(a) * 0.32, 0.02), 0.016, OAK)
    box(-0.84, 0.36, 0.38, 0.26, 0.19, 0.03, mat("c9503c", 0.7), 0.004, (0, 0, 12))
    box(-0.83, 0.36, 0.41, 0.23, 0.17, 0.028, mat("2f6f6d", 0.7), 0.004, (0, 0, -8))
    can(-0.55, 0.28, 0.38, 0.04, 0.09, WHITE, 0.01)
    ball(-1.75, 0.1, 0.06, 0.12, 0.12, 0.12, mat("e9b44c", 0.6))
    if pet:
        dog(0.72, 1.6, 0.44)


def kitchen(someone=False):
    shell("f0e9dc", hole=(-1.3, 1.3, 1.12, 0.95), floor="a9764c")
    sage, stone = mat("6f9484", 0.5), mat("f1efea", 0.2)
    for i in range(8):
        x = -2.38 + i * 0.68
        if i == 5:
            box(x, 2.28, 0.05, 0.64, 0.62, 0.85, mat("c9cdd0", 0.28, 0.9), 0.012)
            box(x, 1.965, 0.17, 0.5, 0.02, 0.42, mat("15171a", 0.08), 0.02)
            rod((x - 0.24, 1.93, 0.66), (x + 0.24, 1.93, 0.66), 0.012, BRASS)
            for k in range(4):
                can(x - 0.21 + k * 0.14, 1.955, 0.775, 0.024, 0.03, DARK, 0.004, (90, 0, 0))
            box(x, 2.28, 0.915, 0.58, 0.5, 0.012, mat("15171a", 0.08))
            box(x, 2.38, 1.62, 0.62, 0.42, 0.13, mat("c9cdd0", 0.28, 0.9), 0.01)
            box(x, 2.45, 1.74, 0.28, 0.28, 0.9, mat("c9cdd0", 0.28, 0.9), 0.01)
            continue
        box(x, 2.3, 0.1, 0.66, 0.58, 0.79, sage, 0.004)
        box(x, 2.0, 0.13, 0.6, 0.025, 0.73, sage, 0.012)
        box(x, 1.985, 0.2, 0.44, 0.02, 0.59, mat("7da294", 0.5), 0.008)
        rod((x + 0.22, 1.955, 0.68), (x + 0.22, 1.955, 0.8), 0.008, BRASS)
        if i > 2:
            box(x, 2.42, 1.55, 0.66, 0.34, 0.8, sage, 0.004)
            box(x, 2.24, 1.58, 0.6, 0.025, 0.74, mat("7da294", 0.5), 0.012)
    box(-0.9, 2.28, 0.89, 3.7, 0.66, 0.04, stone)
    box(2.05, 2.28, 0.89, 1.3, 0.66, 0.04, stone)
    box(0, 2.32, 0, 5.4, 0.5, 0.1, DARK, 0)
    rod((-1.3, 2.45, 0.93), (-1.3, 2.45, 1.2), 0.013, BRASS)
    rod((-1.3, 2.45, 1.2), (-1.3, 2.25, 1.16), 0.013, BRASS)
    can(0.0, 2.3, 0.93, 0.07, 0.2, mat("d8823f", 0.4), 0.012)
    for k, c in enumerate(("e9b44c", "c9503c", "e9b44c")):
        ball(-0.42 + k * 0.09, 2.2 + (k % 2) * 0.07, 0.98, 0.1, 0.1, 0.1, mat(c, 0.4))
    box(-1.55, 0.95, 0.72, 1.25, 0.72, 0.05, OAK, 0.015)
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((-1.55 + sx * 0.53, 0.95 + sy * 0.27, 0.02), (-1.55 + sx * 0.5, 0.95 + sy * 0.25, 0.72), 0.022, OAK)
    for sx in (-1.85, -1.2):
        can(sx, 0.25, 0.43, 0.17, 0.04, mat("c9503c", 0.5), 0.012)
        for k in range(4):
            a = k * math.pi / 2 + 0.78
            rod((sx + math.cos(a) * 0.1, 0.25 + math.sin(a) * 0.1, 0.43), (sx + math.cos(a) * 0.17, 0.25 + math.sin(a) * 0.17, 0.015), 0.012, WALNUT)
    pendant(-1.55, 0.95, 1.6)
    box(0.95, 1.2, 0, 1.3, 0.6, 0.012, mat("2f6f6d", 0.95, kind="cloth"), 0.004)
    if someone:
        person(0.42, 1.35)


def front():
    shell("d5dbe0")
    door(0.1, 2.58, "2f5d50", glass=True)
    lamp("AREA", (0.1, 2.3, 1.5), 25, 0.7, (0.9, 0.96, 1), (-80, 0, 0))
    box(0.1, 1.95, 0, 1.0, 0.6, 0.02, mat("a5673f", 0.95, kind="cloth"), 0.006)
    box(0.1, 0.1, 0, 1.25, 2.2, 0.012, mat("c9503c", 0.95, kind="cloth"), 0.004)
    box(0.1, 0.1, 0.004, 1.05, 2.0, 0.012, CREAM, 0.004)
    box(0.1, 0.1, 0.008, 0.9, 1.85, 0.012, mat("c9503c", 0.95, kind="cloth"), 0.004)
    box(-1.65, 2.32, 0.42, 1.25, 0.42, 0.05, OAK, 0.012)
    for sx in (-2.2, -1.1):
        box(sx, 2.32, 0, 0.05, 0.38, 0.42, OAK)
    for k, c in enumerate(("c9503c", "e9b44c", "2f6f6d")):
        for s in (0, 0.13):
            ball(-2.02 + k * 0.36 + s, 2.24, 0.05, 0.1, 0.27, 0.11, mat(c, 0.7))
    box(-1.65, 2.56, 1.5, 1.3, 0.04, 0.1, OAK)
    for k, c in enumerate(("e9b44c", "35557f", "c9503c")):
        x = -2.05 + k * 0.4
        rod((x, 2.5, 1.55), (x, 2.42, 1.57), 0.01, BRASS)
        box(x, 2.43, 0.78, 0.3, 0.13, 0.78, mat(c, 0.95, kind="cloth"), 0.06)
    box(1.75, 2.36, 0.76, 1.15, 0.36, 0.04, WALNUT, 0.01)
    for sx in (1.24, 2.26):
        for sy in (2.24, 2.48):
            rod((sx, sy, 0.02), (sx, sy, 0.76), 0.014, DARK)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.36, depth=0.03, location=(1.75, 2.57, 1.55), rotation=(math.pi / 2, 0, 0))
    done(BRASS, 0.004)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.33, depth=0.034, location=(1.75, 2.565, 1.55), rotation=(math.pi / 2, 0, 0))
    done(mat("dfe7ec", 0.02, 1.0))
    can(2.05, 2.36, 0.8, 0.06, 0.2, mat("c9503c", 0.4), 0.02, top=0.035)
    for k in range(6):
        ball(2.05 + math.cos(k) * 0.07, 2.36 + math.sin(k) * 0.07, 1.12 + (k % 3) * 0.05, 0.09, 0.09, 0.09, mat(("e9b44c", "f3eee4", "d8823f")[k % 3], 0.8))
    can(1.4, 2.32, 0.8, 0.1, 0.035, WHITE, 0.01, top=0.13)
    plant(2.25, 1.35, 1.25, "e8dfcf")
    pendant(0.1, 0.9, 1.95, "f3eee4")


def back():
    shell("e8dcc8", hole=(0.15, 1.9, 0.0, 2.1), floor="9c6b45")
    box(0.15, 1.95, 0, 1.3, 0.65, 0.02, mat("3f6b52", 0.95, kind="cloth"), 0.006)
    rod((0.23, 2.52, 0.95), (0.23, 2.52, 1.15), 0.012, BRASS)
    for i in range(7):
        box(0.15, 3.0 + i * 0.32, -0.12, 3.4, 0.29, 0.05, OAK, 0.008)
    can(-0.55, 3.9, -0.07, 0.2, 0.32, mat("c96f4a", 0.7), 0.01, top=0.26)
    for k in range(14):
        ball(-0.55 + math.cos(k * 2.4) * 0.17, 3.9 + math.sin(k * 2.4) * 0.17, 0.38 + (k % 4) * 0.08, 0.15, 0.15, 0.15, mat(("d9477a", "e9b44c", "3d7a4a")[k % 3], 0.8))
    plant(-1.75, 2.0, 1.6)
    plant(-1.2, 2.3, 0.8, "e8dfcf")
    box(1.9, 2.3, 0.4, 1.1, 0.42, 0.05, WALNUT, 0.012)
    for sx in (1.42, 2.38):
        box(sx, 2.3, 0, 0.05, 0.38, 0.4, WALNUT)
    for s in (0, 0.18):
        can(1.6 + s, 2.28, 0.02, 0.062, 0.3, mat("e9b44c", 0.3), 0.015)
        ball(1.6 + s, 2.2, 0.06, 0.12, 0.27, 0.11, mat("e9b44c", 0.3))
    can(2.15, 2.3, 0.45, 0.13, 0.22, mat("b98a5b", 0.95, kind="cloth"), 0.02, top=0.16)
    art(1.9, 2.6, 1.6, 0.8, 0.6, "f4ecdc", ((-0.14, 0.02, 0.32, "3f6b52"), (0.16, 0.08, 0.2, "e9b44c")))
    rug(0.0, -0.1, 1.2, 0.8, "efe6d3", "c96f4a")


def hall():
    shell("e6e1d6", w=2.0, far=4.6, hole=(0, 0.9, 0.95, 1.15))
    box(0, 1.0, 0, 0.95, 5.6, 0.012, mat("35557f", 0.95, kind="cloth"), 0.004)
    for s in (-1, 1):
        box(s * 0.4, 1.0, 0.003, 0.05, 5.5, 0.012, CREAM, 0.003)
    for y, s in ((0.5, -1), (2.9, 1)):
        door(s * 0.98, y, "f3eee4", side=s)
    art(0.995, 0.6, 1.5, 0.5, 0.65, "f4ecdc", ((0, 0.06, 0.28, "c9503c"), (0.06, -0.12, 0.16, "35557f")), side=1)
    art(0.995, 1.45, 1.5, 0.5, 0.65, "f4ecdc", ((0.03, -0.04, 0.32, "e9b44c"),), side=1)
    art(-0.995, 1.75, 1.5, 0.5, 0.65, "f4ecdc", ((0, 0.02, 0.3, "2f6f6d"), (-0.08, -0.14, 0.14, "e9b44c")), side=-1)
    box(-0.02, 4.38, 0.4, 0.95, 0.34, 0.05, OAK, 0.012)
    for sx in (-0.43, 0.39):
        box(sx, 4.38, 0, 0.05, 0.3, 0.4, OAK)
    box(-0.25, 4.38, 0.45, 0.34, 0.28, 0.09, mat("e9b44c", 0.95, kind="cloth"), 0.04)
    plant(0.72, 4.15, 0.95)
    for y in (0.2, 2.6):
        pendant(0, y, 2.15, "f3eee4")


def office():
    shell("cfd6de", hole=(-1.45, 1.4, 0.85, 1.25))
    rug(-0.1, 0.55, 1.5, 0.95, "efe6d3", "35557f")
    box(0.05, 2.1, 0.72, 1.75, 0.75, 0.045, OAK, 0.012)
    for sx in (-0.75, 0.85):
        for sy in (1.8, 2.4):
            rod((sx, sy, 0.02), (sx, sy, 0.72), 0.018, DARK)
    box(0.1, 2.3, 0.88, 0.78, 0.035, 0.45, DARK, 0.012)
    box(0.1, 2.279, 0.9, 0.745, 0.008, 0.41, mat("2f6f9f", 0.3, glow=1.1), 0.002)
    for k, c in enumerate(("e9b44c", "f3eee4", "d8823f")):
        box(-0.09 + k * 0.03, 2.272, 1.2 - k * 0.09, 0.28 + k * 0.06, 0.006, 0.035, mat(c, glow=1.0), 0.001)
    can(0.1, 2.3, 0.765, 0.03, 0.14, DARK)
    can(0.1, 2.28, 0.765, 0.13, 0.012, DARK)
    box(0.1, 1.95, 0.765, 0.42, 0.14, 0.018, WHITE)
    can(-0.55, 2.0, 0.765, 0.042, 0.095, mat("c9503c", 0.4), 0.01)
    can(0.72, 2.3, 0.765, 0.08, 0.02, BRASS)
    rod((0.72, 2.3, 0.78), (0.8, 2.3, 1.12), 0.01, BRASS)
    rod((0.8, 2.3, 1.12), (0.6, 2.2, 1.25), 0.01, BRASS)
    can(0.57, 2.18, 1.16, 0.09, 0.11, mat("e9b44c", 0.4), 0.004, top=0.04)
    lamp("POINT", (0.57, 2.17, 1.12), 6, color=(1, 0.8, 0.55))
    seat = mat("2f6f6d", 0.95, kind="cloth")
    box(-0.05, 1.3, 0.46, 0.5, 0.48, 0.09, seat, 0.04)
    box(-0.05, 1.07, 0.6, 0.46, 0.08, 0.5, seat, 0.04, (6, 0, 0))
    rod((-0.05, 1.3, 0.1), (-0.05, 1.3, 0.46), 0.025, DARK)
    for k in range(5):
        a = k * 1.257 + 0.3
        end = (-0.05 + math.cos(a) * 0.29, 1.3 + math.sin(a) * 0.29, 0.065)
        rod((-0.05, 1.3, 0.12), end, 0.016, DARK)
        ball(end[0], end[1], 0.03, 0.055, 0.055, 0.055, DARK)
    for sx in (1.28, 2.52):
        box(sx, 2.42, 0, 0.04, 0.32, 2.1, WALNUT)
    box(1.9, 2.57, 0, 1.24, 0.02, 2.1, WALNUT)
    random.seed(11)
    for r in range(6):
        box(1.9, 2.42, 0.04 + r * 0.41, 1.22, 0.32, 0.03, WALNUT)
        x = 1.33
        while r < 5 and x < (2.42 if r % 2 else 2.1):
            w, h = random.uniform(0.025, 0.055), random.uniform(0.2, 0.31)
            box(x + w / 2, 2.4, 0.07 + r * 0.41, w, 0.2, h, mat(random.choice(("c9503c", "e9b44c", "2f6f6d", "35557f", "f3eee4", "d8823f")), 0.8), 0.004)
            x += w + 0.004
    ball(2.32, 2.4, 0.18, 0.2, 0.2, 0.2, mat("e9b44c", 0.4))
    can(2.32, 2.4, 0.89, 0.07, 0.17, mat("c96f4a", 0.6), 0.02, top=0.04)
    plant(-0.95, 2.2, 1.0)
    box(-2.3, 0.9, 0, 0.42, 0.42, 0.3, mat("b98a5b", 0.95, kind="cloth"), 0.05)


CAMERA = {"living_room": (0.45, -0.55), "living_room_pet": (0.45, -0.55), "kitchen": (0.2, -0.85), "kitchen_person": (0.2, -0.85), "office": (0.35, -0.75), "hallway": (0, -1.6), "back_door": (0.15, -1.0), "front_door": (0.1, -1.0)}
SCENES = {
    "front_door": front, "kitchen": kitchen, "kitchen_person": lambda: kitchen(True), "back_door": back,
    "hallway": hall, "living_room": living, "living_room_pet": lambda: living(True), "office": office,
}


# One turn in the living room for the view all around: eight photos, each 45 degrees further to the left.
for step in range(8):
    SCENES[f"look_{step}"], CAMERA[f"look_{step}"] = living, (0.45, -0.55)


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def shoot(name):
    clear()
    SCENES[name]()
    lamp("AREA", (0, -0.6, 2.5), 60, 2.6, (1, 0.93, 0.84))
    lamp("SUN", (0, 0, 5), 3.2, color=(1, 0.93, 0.8), turn=(-52, 0, 24))
    x, y = CAMERA[name]
    turn = math.radians(45 * int(name[5:])) if name.startswith("look_") else 0
    ball(x - 0.08 * math.sin(turn), y + 0.08 * math.cos(turn), 0.1, 0.36, 0.36, 0.13, mat("f7f7f5", 0.25))  # the robot's own nose
    bpy.ops.object.camera_add(location=(x, y, 0.3), rotation=(math.radians(90 if name.startswith("look_") else 98), 0, turn))
    scene, cam = bpy.context.scene, bpy.context.object.data
    scene.camera, cam.type = bpy.context.object, "PANO"
    where = cam if hasattr(cam, "panorama_type") else cam.cycles
    where.panorama_type, where.fisheye_fov, where.fisheye_lens = "FISHEYE_EQUISOLID", math.pi, 19.5
    if name.startswith("look_"):  # the lens that www/page/around.js expects: 598 pixels for one radian
        where.panorama_type, where.fisheye_fov = "FISHEYE_EQUIDISTANT", 1360 / 598
    scene.render.resolution_y = 1360 if name.startswith("look_") else 1120  # square, or the lens is stretched. finish.py cuts it
    cam.clip_start = 0.01
    scene.render.filepath = f"{OUT}/{name}.png"
    bpy.ops.render.render(write_still=True)
    print("made", name, flush=True)


def main():
    scene, r = bpy.context.scene, bpy.context.scene.render
    r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage = "CYCLES", 1360, 1120, SCALE
    c = scene.cycles
    c.samples, c.use_denoising, c.max_bounces = 160 if SCALE > 50 else 48, True, 7
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            c.device = "GPU"
            break
        except TypeError:
            continue
    world = bpy.data.worlds.new("sky")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.62, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.3
    scene.view_settings.look = "AgX - Medium High Contrast"
    for name in ONLY or SCENES:
        shoot(name)


main()
