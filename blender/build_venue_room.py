"""
Ongoing Events — virtual venue room (gala hall).

Builds the room procedurally in Blender, saves a .blend and renders the camera views.

Run (Blender app):   blender -b -P blender/build_venue_room.py -- [--quick] [--no-render]
Run (bpy module):    python blender/build_venue_room.py [--quick] [--no-render]

Design notes
- Palette is the Ongoing identity: ink #121014, gold #E0A94E, deep gold #7A5718,
  sand #EFE9DD, champagne #F3E3BE. No sixth colour (metal grey of the truss aside).
- The floor plan carries the brand motif, 1 : 1 : 2 — a line that ends in a dot.
  The runway from the entrance is the line (width W), it stops a gap of W short of a
  round floor of diameter 2W in front of the stage: the line is the plan, the dot is
  the live moment. The same mark, at the same ratio, sits on the LED wall.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_BLEND = os.path.join(HERE, "ongoing_venue_room.blend")
OUT_RENDERS = os.path.join(HERE, "renders")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
QUICK = "--quick" in argv
NO_RENDER = "--no-render" in argv

# Room extents (metres): x across, y from entrance (-) to stage wall (+), z up
RX, RY, RZ = 12.0, 10.0, 7.0
STAGE_FRONT, STAGE_H = 5.5, 0.8


# --------------------------------------------------------------------------- helpers
def srgb_to_linear(hexstr):
    hexstr = hexstr.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(hexstr[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def material(name, hexc, rough=0.5, metal=0.0, emit=None, strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb_to_linear(hexc), 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*srgb_to_linear(emit), 1.0)
        b.inputs["Emission Strength"].default_value = strength
    return m


def coll(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def link(obj, c):
    for uc in obj.users_collection:
        uc.objects.unlink(obj)
    c.objects.link(obj)
    return obj


def box(name, size, loc, mat, c, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(mat)
    return link(o, c)


def cyl(name, r, h, loc, mat, c, verts=48, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return link(o, c)


def disc(name, r, loc, mat, c, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=r, fill_type="NGON", location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    return link(o, c)


def plane(name, sx, sy, loc, mat, c, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = (sx, sy, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(mat)
    return link(o, c)


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    return o


def instance(src, name, loc, rot_z, c):
    o = src.copy()  # shares mesh data (linked duplicate)
    o.name = name
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    c.objects.link(o)
    return o


def aim(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def spot(name, loc, target, energy, size_deg, c, blend=0.35, color=(1.0, 0.80, 0.60), radius=0.05):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy = energy
    ld.spot_size = math.radians(size_deg)
    ld.spot_blend = blend
    ld.color = color
    ld.shadow_soft_size = radius
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    c.objects.link(o)
    aim(o, target)
    return o


def motif(prefix, origin, t, length, mat, c, plane_axis="XZ", z_off=0.0):
    """Ongoing mark: line (thickness t, round caps) — gap t — dot diameter 2t.
    Dot at the right end (English reading direction). origin = left tip of the line.
    plane_axis XZ: drawn on a wall facing -Y.  XY: drawn on the floor."""
    ox, oy, oz = origin
    parts = []
    r = t / 2.0
    body = length - t  # straight part between the two round caps
    if plane_axis == "XZ":
        rot = (math.radians(90), 0, 0)
        cx = ox + r + body / 2
        parts.append(plane(f"{prefix}_line", body, t, (cx, oy, oz), mat, c, rot))
        parts.append(disc(f"{prefix}_capL", r, (ox + r, oy, oz), mat, c, rot))
        parts.append(disc(f"{prefix}_capR", r, (ox + length - r, oy, oz), mat, c, rot))
        parts.append(disc(f"{prefix}_dot", t, (ox + length + t + t, oy, oz), mat, c, rot))
    else:  # floor, reading direction = +Y (entrance -> stage)
        cy = oy + r + body / 2
        parts.append(plane(f"{prefix}_line", t, body, (ox, cy, z_off), mat, c))
        parts.append(disc(f"{prefix}_capS", r, (ox, oy + r, z_off), mat, c))
        parts.append(disc(f"{prefix}_capE", r, (ox, oy + length - r, z_off), mat, c))
        parts.append(disc(f"{prefix}_dot", t, (ox, oy + length + t + t, z_off), mat, c))
    return parts


# --------------------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"

C_ARCH = coll("Architecture")
C_STAGE = coll("Stage")
C_FURN = coll("Furniture")
C_LIGHT = coll("Lighting")
C_CAM = coll("Cameras")

M = {
    "ink": material("Ink matte", "#121014", rough=0.85),
    "ceiling": material("Ceiling ink", "#0c0b0d", rough=0.95),
    "carpet": material("Carpet ink", "#1a1719", rough=0.97),
    "stage": material("Stage deck ink gloss", "#121014", rough=0.22, coat=0.4),
    "runway": material("Runway sand polished", "#EFE9DD", rough=0.18, coat=0.6),
    "dot": material("Live dot gold floor", "#E0A94E", rough=0.2, metal=0.9),
    "slat": material("Slat deep gold", "#7A5718", rough=0.45),
    "gold": material("Gold metal", "#E0A94E", rough=0.25, metal=1.0),
    "cloth": material("Tablecloth champagne", "#F3E3BE", rough=0.9),
    "seat": material("Seat sand", "#EFE9DD", rough=0.8),
    "truss": material("Truss metal", "#2b2a2c", rough=0.4, metal=0.85),
    "screen": material("LED wall base", "#121014", rough=0.3, emit="#1d1813", strength=1.2),
    "led_gold": material("LED gold", "#E0A94E", emit="#E0A94E", strength=7.0),
    "led_text": material("LED text champagne", "#F3E3BE", emit="#F3E3BE", strength=4.0),
    "edge": material("Stage edge strip", "#E0A94E", emit="#E0A94E", strength=12.0),
    "candle": material("Tealight", "#F3E3BE", emit="#FFC98A", strength=18.0),
    "flower": material("Floral sand", "#EFE9DD", rough=0.95),
}

# --- shell
plane("Floor", 2 * RX, 2 * RY, (0, 0, 0), M["carpet"], C_ARCH)
plane("Ceiling", 2 * RX, 2 * RY, (0, 0, RZ), M["ceiling"], C_ARCH, rot=(math.pi, 0, 0))
box("Wall_Stage", (2 * RX, 0.2, RZ), (0, RY + 0.1, RZ / 2), M["ink"], C_ARCH)
box("Wall_Entrance", (2 * RX, 0.2, RZ), (0, -RY - 0.1, RZ / 2), M["ink"], C_ARCH)
box("Wall_Left", (0.2, 2 * RY, RZ), (-RX - 0.1, 0, RZ / 2), M["ink"], C_ARCH)
box("Wall_Right", (0.2, 2 * RY, RZ), (RX + 0.1, 0, RZ / 2), M["ink"], C_ARCH)

# entrance doors (deep gold leaves, gold rule above each)
for i, x in enumerate((-6.0, 6.0)):
    box(f"Door_{i}", (2.2, 0.08, 2.8), (x, -RY + 0.04, 1.4), M["slat"], C_ARCH)
    box(f"Door_rule_{i}", (2.2, 0.03, 0.03), (x, -RY + 0.05, 3.0), M["edge"], C_ARCH)

# --- vertical slat walls (deep gold) on both side walls
slat_src = box("Slat_src", (0.12, 0.08, 5.2), (0, 0, 0), M["slat"], C_ARCH)
y = -9.0
k = 0
while y <= 9.0:
    for side, x in (("L", -RX + 0.12), ("R", RX - 0.12)):
        instance(slat_src, f"Slat_{side}_{k:03d}", (x, y, 0.3 + 2.6), 0.0, C_ARCH)
    y += 0.28
    k += 1
# stage wall slats either side of the LED wall
x = -RX + 0.3
k = 0
while x <= RX - 0.3:
    if abs(x) > 6.6:
        o = instance(slat_src, f"Slat_S_{k:03d}", (x, RY - 0.08, 0.3 + 2.6), math.pi / 2, C_ARCH)
    x += 0.28
    k += 1
bpy.data.objects.remove(slat_src)

# --- floor motif: runway (line) -> gap -> round live floor (dot), ratio 1:1:2
W = 1.5
dot_center_y = 3.6
dot_r = W
line_end_y = dot_center_y - dot_r - W           # gap of W before the dot
line_start_y = -RY
for o in motif("Runway", (0, line_start_y, 0), W, line_end_y - line_start_y, M["runway"], C_ARCH,
               plane_axis="XY", z_off=0.004):
    pass
# make the dot gold instead of sand
bpy.data.objects["Runway_dot"].data.materials[0] = M["dot"]

# --- stage
box("Stage_deck", (18, RY - STAGE_FRONT, STAGE_H), (0, (RY + STAGE_FRONT) / 2, STAGE_H / 2), M["stage"], C_STAGE)
box("Stage_step", (2.4, 0.4, STAGE_H / 2), (0, STAGE_FRONT - 0.2, STAGE_H / 4), M["stage"], C_STAGE)
box("Stage_edge_LED", (18, 0.03, 0.03), (0, STAGE_FRONT - 0.015, STAGE_H - 0.03), M["edge"], C_STAGE)

# lectern (stage right)
box("Lectern", (0.65, 0.5, 1.15), (6.0, 7.0, STAGE_H + 0.575), M["ink"], C_STAGE)
box("Lectern_face", (0.65, 0.02, 0.5), (6.0, 6.74, STAGE_H + 0.75), M["gold"], C_STAGE)

# LED wall
SW, SH, SZ0 = 12.0, 4.6, 1.5
box("LED_frame", (SW + 0.2, 0.15, SH + 0.2), (0, RY - 0.12, SZ0 + SH / 2), M["ink"], C_STAGE)
plane("LED_wall", SW, SH, (0, RY - 0.2, SZ0 + SH / 2), M["screen"], C_STAGE, rot=(math.radians(90), 0, 0))
# the mark on screen: line ends in a dot, dot on the right (English)
t = 0.11
mark_len = 6.0
mark_total = mark_len + t + 2 * t
motif("LED_mark", (-mark_total / 2, RY - 0.21, SZ0 + SH * 0.42), t, mark_len, M["led_gold"], C_STAGE)
bpy.ops.object.text_add(location=(0, RY - 0.21, SZ0 + SH * 0.58), rotation=(math.radians(90), 0, 0))
txt = bpy.context.active_object
txt.name = "LED_title"
txt.data.body = "Ongoing Events"
txt.data.align_x = "CENTER"
txt.data.size = 0.75
txt.data.materials.append(M["led_text"])
link(txt, C_STAGE)

# truss with fixtures
TRUSS_Y, TRUSS_Z = 4.4, 6.2
box("Truss_front", (20, 0.4, 0.4), (0, TRUSS_Y, TRUSS_Z), M["truss"], C_STAGE)
box("Truss_mid", (20, 0.4, 0.4), (0, -2.5, TRUSS_Z + 0.2), M["truss"], C_STAGE)

# --- furniture: gala rounds of 10
# chair (back on local -Y, seated person faces +Y)
parts = [
    box("c_seat", (0.44, 0.44, 0.07), (0, 0, 0.47), M["seat"], C_FURN),
    box("c_back", (0.42, 0.04, 0.48), (0, -0.21, 0.78), M["gold"], C_FURN),
]
for i, (lx, ly) in enumerate(((-0.19, -0.19), (0.19, -0.19), (-0.19, 0.19), (0.19, 0.19))):
    parts.append(cyl(f"c_leg{i}", 0.015, 0.45, (lx, ly, 0.225), M["gold"], C_FURN, verts=12))
chair_src = join(parts, "Chair_src")

TR = 0.9
parts = [
    cyl("t_cloth", TR, 0.76, (0, 0, 0.38), M["cloth"], C_FURN, verts=64),
    cyl("t_vase", 0.05, 0.55, (0, 0, 0.76 + 0.275), M["gold"], C_FURN, verts=24),
]
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(0, 0, 0.76 + 0.6), segments=32, ring_count=16)
fl = bpy.context.active_object
fl.data.materials.append(M["flower"])
bpy.ops.object.shade_smooth()
parts.append(link(fl, C_FURN))
for i in range(3):
    a = i * 2 * math.pi / 3
    parts.append(cyl(f"t_candle{i}", 0.025, 0.05, (0.28 * math.cos(a), 0.28 * math.sin(a), 0.785),
                     M["candle"], C_FURN, verts=16))
table_src = join(parts, "Table_src")

table_xy = [(x, y) for y in (1.6, -2.6, -6.8) for x in (-8.6, -4.6, 4.6, 8.6)]
for ti, (tx, ty) in enumerate(table_xy):
    instance(table_src, f"Table_{ti:02d}", (tx, ty, 0), 0.0, C_FURN)
    for ci in range(10):
        a = ci * 2 * math.pi / 10 + math.pi / 10
        cx, cy = tx + 1.28 * math.cos(a), ty + 1.28 * math.sin(a)
        rz = math.atan2(-math.sin(a), -math.cos(a)) - math.pi / 2
        instance(chair_src, f"Chair_{ti:02d}_{ci}", (cx, cy, 0), rz, C_FURN)
    # pin-spot over every table
    spot(f"Pin_{ti:02d}", (tx, ty, RZ - 0.15), (tx, ty, 0.76), 650, 22, C_LIGHT, blend=0.5)
bpy.data.objects.remove(chair_src)
bpy.data.objects.remove(table_src)

# --- lighting
WARM = (1.0, 0.80, 0.60)
for i, x in enumerate((-7.5, -4.5, -1.5, 1.5, 4.5, 7.5)):
    cyl(f"Fixture_{i}", 0.12, 0.3, (x, TRUSS_Y, TRUSS_Z - 0.35), M["truss"], C_STAGE, verts=16)
    spot(f"Stage_wash_{i}", (x, TRUSS_Y, TRUSS_Z - 0.5), (x * 0.8, 7.5, STAGE_H), 2200, 34, C_LIGHT, blend=0.4)
spot("Key_lectern", (6.0, -2.5, TRUSS_Z), (6.0, 7.0, 1.7), 2500, 9, C_LIGHT, blend=0.3)
spot("Live_dot", (0, -2.5, TRUSS_Z), (0, dot_center_y, 0), 2500, 16, C_LIGHT, blend=0.25)

# wall washers grazing the slats
for side, x in (("L", -RX + 0.45), ("R", RX - 0.45)):
    ld = bpy.data.lights.new(f"Wash_{side}", "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = 18.0, 0.15
    ld.energy = 900
    ld.color = WARM
    o = bpy.data.objects.new(f"Wash_{side}", ld)
    o.location = (x, 0, 0.08)
    o.rotation_euler = (0, math.radians(180 + (-25 if side == "L" else 25)), math.radians(90))
    C_LIGHT.objects.link(o)
# LED wall spill on stage and a low ambient fill
ld = bpy.data.lights.new("LED_spill", "AREA")
ld.shape, ld.size, ld.size_y, ld.energy, ld.color = "RECTANGLE", SW, SH, 350, (1.0, 0.85, 0.6)
o = bpy.data.objects.new("LED_spill", ld)
o.location = (0, RY - 0.5, SZ0 + SH / 2)
o.rotation_euler = (math.radians(-90), 0, 0)
C_LIGHT.objects.link(o)
ld = bpy.data.lights.new("Ambient_fill", "AREA")
ld.shape, ld.size, ld.size_y, ld.energy, ld.color = "RECTANGLE", 20, 16, 450, (1.0, 0.9, 0.8)
o = bpy.data.objects.new("Ambient_fill", ld)
o.location = (0, 0, RZ - 0.3)
C_LIGHT.objects.link(o)

# light haze so beams read
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, RZ / 2))
haze = bpy.context.active_object
haze.name = "Haze"
haze.scale = (2 * RX - 0.1, 2 * RY - 0.1, RZ - 0.05)
hm = bpy.data.materials.new("Haze")
hm.use_nodes = True
nt = hm.node_tree
nt.nodes.remove(nt.nodes["Principled BSDF"])
vol = nt.nodes.new("ShaderNodeVolumePrincipled")
vol.inputs["Density"].default_value = 0.012
nt.links.new(vol.outputs["Volume"], nt.nodes["Material Output"].inputs["Volume"])
haze.data.materials.append(hm)
link(haze, C_LIGHT)

# world: near black
world = bpy.data.worlds.new("World")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.004, 0.0035, 0.003, 1)
scene.world = world


# --------------------------------------------------------------------------- cameras
def camera(name, loc, target, lens=24, ortho=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 200
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    o = bpy.data.objects.new(name, cd)
    o.location = loc
    C_CAM.objects.link(o)
    aim(o, target)
    return o


CAMS = [
    ("01_hero_entrance", camera("CAM_01_hero_entrance", (0, -9.4, 1.9), (0, 6.0, 2.4), lens=20), {}),
    ("02_high_corner", camera("CAM_02_high_corner", (-10.8, -9.2, 6.2), (1.0, 2.5, 0.6), lens=18), {}),
    ("03_from_stage", camera("CAM_03_from_stage", (5.2, 8.6, 2.6), (-1.0, -4.0, 0.6), lens=20), {}),
    ("04_table_detail", camera("CAM_04_table_detail", (-2.3, -0.4, 1.35), (-4.6, 1.6, 0.85), lens=35), {}),
    ("05_plan_top", camera("CAM_05_plan_top", (0, 0, 30), (0, 0, 0), lens=50, ortho=24.6),
     {"hide": ["Ceiling", "Haze", "Truss_front", "Truss_mid", "Ambient_fill"]}),
]
scene.camera = CAMS[0][1]

# --------------------------------------------------------------------------- render settings
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 24 if QUICK else 160
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.cycles.volume_bounces = 0
scene.cycles.volume_step_rate = 4.0
scene.render.resolution_x = 800 if QUICK else 1920
scene.render.resolution_y = 450 if QUICK else 1080
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
scene.view_settings.exposure = 0.0

os.makedirs(OUT_RENDERS, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("saved", OUT_BLEND)

if not NO_RENDER:
    only = [a.split("=", 1)[1] for a in argv if a.startswith("--only=")]
    for key, cam, opts in CAMS:
        if only and not any(key.startswith(o) for o in only):
            continue
        hidden = [bpy.data.objects[n] for n in opts.get("hide", [])]
        for h in hidden:
            h.hide_render = True
        scene.camera = cam
        if opts.get("square"):
            scene.render.resolution_y = scene.render.resolution_x
        if key == "05_plan_top":
            scene.render.resolution_y = int(scene.render.resolution_x * (2 * RY) / (2 * RX + 0.0)) + 0
        suffix = "_quick" if QUICK else ""
        scene.render.filepath = os.path.join(OUT_RENDERS, f"{key}{suffix}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", scene.render.filepath)
        for h in hidden:
            h.hide_render = False
        scene.render.resolution_y = 450 if QUICK else 1080
