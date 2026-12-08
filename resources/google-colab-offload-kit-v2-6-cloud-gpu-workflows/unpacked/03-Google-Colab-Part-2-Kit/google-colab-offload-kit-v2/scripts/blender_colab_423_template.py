#!/usr/bin/env python3
"""
Proven Blender 4.2.3 LTS Headless Colab GPU Render Template (Demo 6).

Why this template matters:
1. Enables ONLY ONE Cycles compute device (OPTIX on L4/A100, CUDA on T4) so
   devices never contend or silently fall back to CPU.
2. Uses GPU OpenImageDenoise (OPENIMAGEDENOISE) instead of OPTIX denoiser.
   Colab Tesla T4 VMs lack libnvoptix denoiser and crash immediately if
   sc.cycles.denoiser = "OPTIX" is set.
3. Configures AgX Medium High Contrast, persistent data, and adaptive sampling
   for crisp 1080p plates (64 samples) and fast 720p sweeps (10 samples).

Run remotely on Colab VM after installing Blender 4.2.3 LTS:
  /opt/blender/blender -b --python blender_colab_423_template.py -- \
    --glb /content/model_3d.glb --out /content/plates_3d --samples 64
"""
import argparse
import math
import os
import sys
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--glb", required=True, help="Path to watertight Forma GLB file")
    p.add_argument("--out", default="/content/plates_3d", help="Output directory")
    p.add_argument("--samples", type=int, default=64, help="Cycles samples (64 plates, 96 hero, 10 sweeps)")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    return p.parse_args(argv)


def configure_colab_cycles_gpu(scene, samples=64, width=1920, height=1080):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"

    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen_dt = None
    for dt in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dt
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == dt]
            if gpus:
                chosen_dt = dt
                break
        except Exception:
            continue

    if chosen_dt is None:
        raise RuntimeError("No CUDA/OPTIX GPU found in Blender Cycles preferences!")

    # CRITICAL: Enable ONLY the chosen GPU compute device type (never both CUDA + OPTIX)
    for d in prefs.devices:
        d.use = (d.type == chosen_dt)
    print(f"[BLENDER-COLAB] Enabled single compute backend: {chosen_dt}", flush=True)

    # CRITICAL: Always use OPENIMAGEDENOISE (never OPTIX denoiser on Colab T4!)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu = True
    scene.cycles.denoising_prefilter = "FAST"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"

    # Speed + quality defaults verified across all Demo 6 commercials
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025 if samples >= 48 else 0.06
    scene.cycles.max_bounces = 5 if samples >= 48 else 3
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.render.use_persistent_data = True

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Film / color management: AgX Medium High Contrast
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0


def aim_camera(cam_obj, loc, target, lens_mm=28.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens_mm
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def setup_clean_lighting(scene):
    world = bpy.data.worlds.new("StudioDaylight")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.86, 0.89, 0.93, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Soft directional key sun (5500K neutral daylight)
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = 2.8
    sun_data.angle = math.radians(3.5)
    sun_obj = bpy.data.objects.new("KeySun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(48), math.radians(15), math.radians(35))


def main():
    args = parse_args()
    os.makedirs(args.out, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_colab_cycles_gpu(scene, samples=args.samples, width=args.width, height=args.height)
    setup_clean_lighting(scene)

    # Import watertight Forma GLB
    bpy.ops.import_scene.gltf(filepath=args.glb)

    # Compute scene bounding box so the default camera frames cleanly
    meshes = [o for o in scene.objects if o.type == "MESH"]
    pts = [o.matrix_world @ Vector(b) for o in meshes for b in o.bound_box]
    bb_min = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    bb_max = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (bb_min + bb_max) * 0.5
    radius = max((bb_max - bb_min).length * 0.5, 1.0)

    cam_data = bpy.data.cameras.new("PlateCam")
    cam_obj = bpy.data.objects.new("PlateCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # 3 example establishing angles (extend to 6 custom room/product angles per brief)
    angles = [
        ("plate_01_hero_34.png", (center.x + radius * 1.9, center.y - radius * 2.1, center.z + radius * 0.75), 32.0),
        ("plate_02_front_low.png", (center.x, center.y - radius * 2.5, center.z + radius * 0.25), 28.0),
        ("plate_03_aerial.png", (center.x - radius * 1.7, center.y - radius * 1.8, center.z + radius * 1.65), 30.0),
    ]
    for fn, loc, lens in angles:
        aim_camera(cam_obj, loc, center, lens_mm=lens)
        scene.render.filepath = os.path.join(args.out, fn)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDERED] {scene.render.filepath}", flush=True)


if __name__ == "__main__":
    main()
