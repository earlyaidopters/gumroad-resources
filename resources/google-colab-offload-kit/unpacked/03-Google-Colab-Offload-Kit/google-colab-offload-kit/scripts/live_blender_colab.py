"""
Turnkey Demo 3A: Live 5-Second (120-Frame, 24fps) 3D Blender Animation on Google Colab GPU
Uses battle-tested Blender 5.2.1 LTS Cycles OPTIX setup (no local Mac GPU/CPU needed):
- Boots a starter Google Colab GPU (Tesla T4)
- Installs Blender 5.2.1 LTS if not cached
- Renders 120 animated frames (5s @ 24fps) of a flat architectural blueprint physically rising
  into a warm modern coffee shop with smooth camera dolly-in
- Encodes live_coffee_shop_3d.mp4 on Colab, downloads it locally, stops the GPU cleanly
- Prints a clean Markdown summary table (Prompt | Frames | Render Time | Cost in Cents)
"""
import argparse
import os
import subprocess
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REMOTE_RUNNER = r'''
import os, subprocess, time, json

t_start = time.time()
BLENDER_BIN = "/content/blender-5.2.1-linux-x64/blender"
if not os.path.exists(BLENDER_BIN):
    url = "https://download.blender.org/release/Blender5.2/blender-5.2.1-linux-x64.tar.xz"
    subprocess.run(f"curl -sL {url} -o /tmp/blender.tar.xz && tar -xf /tmp/blender.tar.xz -C /content && rm -f /tmp/blender.tar.xz", shell=True, check=True)

scene_code = r"""
import bpy, math, os

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type in ('OPTIX', 'CUDA'))
scene.cycles.device = 'GPU'
scene.cycles.samples = 16
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.06
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 120
scene.render.image_settings.file_format = 'PNG'
os.makedirs('/content/live_frames', exist_ok=True)
scene.render.filepath = '/content/live_frames/frame_'

# World warm daylight
world = bpy.data.worlds.new('World')
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
bg.inputs[0].default_value = (0.04, 0.08, 0.14, 1.0)
bg.inputs[1].default_value = 0.6

def mat(name, rgba, rough=0.45, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if emit > 0:
        bsdf.inputs['Emission Color'].default_value = rgba
        bsdf.inputs['Emission Strength'].default_value = emit
    return m

m_blue = mat('Blueprint', (0.04, 0.12, 0.28, 1.0), 0.7)
m_line = mat('Line', (0.45, 0.85, 1.0, 1.0), 0.2, emit=3.5)
m_wall = mat('Plaster', (0.86, 0.80, 0.72, 1.0), 0.65)
m_wood = mat('Oak', (0.42, 0.24, 0.12, 1.0), 0.38)
m_marble = mat('Marble', (0.94, 0.92, 0.88, 1.0), 0.18)
m_brass = mat('Brass', (0.85, 0.66, 0.28, 1.0), 0.22, metal=0.92)
m_pastry = mat('Pastry', (0.72, 0.42, 0.14, 1.0), 0.55)

# Blueprint base table
bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
bpy.context.active_object.data.materials.append(m_blue)

# Glowing grid lines on floorplan
for g in range(-4, 5):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(g*1.2, 0, 0.008), scale=(0.015, 5.0, 0.005))
    bpy.context.active_object.data.materials.append(m_line)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, g*1.2, 0.008), scale=(5.0, 0.015, 0.005))
    bpy.context.active_object.data.materials.append(m_line)

def rising_box(name, loc, scale, material, f0, f1):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], 0.005))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (scale[0], scale[1], 0.005)
    obj.data.materials.append(material)
    obj.keyframe_insert('scale', frame=f0)
    obj.keyframe_insert('location', frame=f0)
    obj.scale = scale
    obj.location = loc
    obj.keyframe_insert('scale', frame=f1)
    obj.keyframe_insert('location', frame=f1)
    return obj

# Walls extruding up from blueprint
rising_box('BackWall', (0, 2.6, 1.6), (6.4, 0.18, 3.2), m_wall, 8, 42)
rising_box('LeftWall', (-3.2, 0, 1.6), (0.18, 5.2, 3.2), m_wall, 12, 46)
# Counter + marble top + espresso machine + brass pastry display
rising_box('CounterBase', (0.2, 0.8, 0.48), (3.8, 0.85, 0.96), m_wood, 24, 58)
rising_box('CounterTop', (0.2, 0.8, 1.00), (3.95, 0.96, 0.08), m_marble, 34, 62)
rising_box('EspressoMachine', (-0.9, 0.85, 1.32), (0.78, 0.52, 0.56), m_brass, 44, 72)
rising_box('MenuBoard', (0.4, 2.48, 2.15), (2.2, 0.06, 0.95), m_wood, 40, 68)
# Bar stools & pastries
for i, sx in enumerate([-1.1, -0.2, 0.7, 1.6]):
    rising_box(f'Stool_{i}', (sx, -0.35, 0.34), (0.36, 0.36, 0.68), m_wood, 48+i*3, 76+i*3)
for i, px in enumerate([0.3, 0.7, 1.1, 1.5]):
    rising_box(f'Pastry_{i}', (px, 0.78, 1.12), (0.22, 0.18, 0.14), m_pastry, 56+i*2, 80+i*2)

# Warm golden sun + interior pendant lights
bpy.ops.object.light_add(type='SUN', location=(6, -5, 7), rotation=(math.radians(52), 0, math.radians(38)))
sun = bpy.context.active_object
sun.data.energy = 4.2
sun.data.color = (1.0, 0.86, 0.68)

for lx in [-1.2, 0.3, 1.8]:
    bpy.ops.object.light_add(type='AREA', location=(lx, 0.8, 2.6))
    lt = bpy.context.active_object
    lt.data.energy = 110
    lt.data.color = (1.0, 0.80, 0.55)
    lt.data.size = 0.6

# Camera + smooth look-at target (high blueprint angle -> sweeping interior dolly)
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0.2, 0.8, 0.6))
tgt = bpy.context.active_object
tgt.keyframe_insert('location', frame=1)
tgt.location = (0.35, 0.95, 1.15)
tgt.keyframe_insert('location', frame=120)

bpy.ops.object.camera_add(location=(4.4, -4.6, 4.6))
cam = bpy.context.active_object
scene.camera = cam
cam.data.lens = 32
track = cam.constraints.new(type='TRACK_TO')
track.target = tgt
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

cam.keyframe_insert('location', frame=1)
cam.location = (1.8, -3.2, 1.85)
cam.keyframe_insert('location', frame=65)
cam.location = (-0.4, -1.65, 1.38)
cam.keyframe_insert('location', frame=120)

bpy.ops.render.render(animation=True)
"""
with open("/content/live_scene.py", "w") as f:
    f.write(scene_code)

t_ren = time.time()
subprocess.run([BLENDER_BIN, "-b", "--python-exit-code", "1", "-P", "/content/live_scene.py"], check=True)
ren_s = round(time.time() - t_ren, 1)

subprocess.run(
    "ffmpeg -y -framerate 24 -i /content/live_frames/frame_%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 /content/live_coffee_shop_3d.mp4",
    shell=True, check=True
)
wall_s = round(time.time() - t_start, 1)
cents = round((wall_s / 3600.0) * 1.24 * 9.99, 2)
print("\n| Prompt | Frames Rendered | Render Time | Total Cloud Time | Estimated Cost |")
print("|---|---:|---:|---:|---:|")
print(f"| Blueprint rising into sunlit coffee shop | 120 (5s @ 24fps) | {ren_s}s | {wall_s}s | ~{cents} cents |")
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(BASE_DIR, "live_coffee_shop_3d.mp4"))
    ap.add_argument("--session", default="live-blender-demo")
    args = ap.parse_args()

    subprocess.run(["colab", "new", "-s", args.session, "--gpu", "T4"], check=True)
    try:
        rp = os.path.join(BASE_DIR, "_remote_live_blender.py")
        with open(rp, "w") as f:
            f.write(REMOTE_RUNNER)
        subprocess.run(["colab", "exec", "-s", args.session, "--timeout", "600", "-f", rp], check=True)
        subprocess.run(["colab", "download", "-s", args.session, "/content/live_coffee_shop_3d.mp4", args.out], check=True)
        os.remove(rp)
    finally:
        subprocess.run(["colab", "stop", "-s", args.session], capture_output=True)
        print(f"[colab] Stopped '{args.session}'. Saved: {args.out}")


if __name__ == "__main__":
    main()
