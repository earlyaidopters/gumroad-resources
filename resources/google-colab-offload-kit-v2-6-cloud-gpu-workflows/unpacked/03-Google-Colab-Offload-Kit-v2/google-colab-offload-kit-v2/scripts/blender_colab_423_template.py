#!/usr/bin/env python3
"""
Proven Blender 4.2.3 LTS Headless Colab GPU Render Template (Demo 6).

Why this template matters:
1. Selects CUDA cleanly on Tesla T4 (and OPTIX on L4/A100/H100) and enables
   ONLY ONE Cycles compute device so backends never contend or fall back to CPU.
2. Uses GPU OpenImageDenoise (OPENIMAGEDENOISE) instead of OPTIX denoiser.
   Colab Tesla T4 VMs lack libnvoptix denoiser and crash immediately if
   sc.cycles.denoiser = "OPTIX" is set.
3. Renders all 6 standard camera plates (plate_01.png .. plate_06.png) matching
   Prompt 06A with AgX Medium High Contrast, persistent data, and adaptive sampling.

Run remotely on Colab VM after installing Blender 4.2.3 LTS:
  /opt/blender/blender -b --python blender_colab_423_template.py -- \
    --glb /content/model_3d.glb --out /content/plates_3d --samples 64
"""
import argparse
import math
import os
import subprocess
import sys
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--glb", required=True, help="Path to watertight Sculta/Forma GLB file")
    p.add_argument("--out", default="/content/plates_3d", help="Output directory")
    p.add_argument("--samples", type=int, default=64, help="Cycles samples (64 plates, 96 hero, 10 sweeps)")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    return p.parse_args(argv)


def detect_gpu_name():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True
        ).strip()
        return out
    except Exception:
        return ""


def configure_colab_cycles_gpu(scene, samples=64, width=1920, height=1080):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"

    gpu_name = detect_gpu_name().upper()
    # Use CUDA directly on Tesla T4; prefer OPTIX on Ada/Ampere/Hopper (L4, A100, H100)
    backend_order = ("CUDA", "OPTIX") if "T4" in gpu_name else ("OPTIX", "CUDA")

    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen_dt = None
    for dt in backend_order:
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
    print(f"[BLENDER-COLAB] GPU={gpu_name or 'UNKNOWN'} | single compute backend={chosen_dt}", flush=True)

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

    # Import watertight Sculta/Forma GLB
    bpy.ops.import_scene.gltf(filepath=args.glb)

    # Compute scene bounding box so the default 6 plates frame cleanly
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

    # 6 standard camera plates matching Prompt 06A (customize coordinates per room/product brief)
    angles = [
        ("plate_01.png", (center.x + radius * 1.9, center.y - radius * 2.1, center.z + radius * 0.70), 32.0),
        ("plate_02.png", (center.x, center.y - radius * 2.4, center.z + radius * 0.25), 28.0),
        ("plate_03.png", (center.x - radius * 1.9, center.y - radius * 1.9, center.z + radius * 0.65), 32.0),
        ("plate_04.png", (center.x + radius * 1.5, center.y + radius * 1.6, center.z + radius * 0.55), 30.0),
        ("plate_05.png", (center.x - radius * 1.6, center.y + radius * 1.8, center.z + radius * 0.60), 30.0),
        ("plate_06.png", (center.x - radius * 1.6, center.y - radius * 1.8, center.z + radius * 1.75), 30.0),
    ]
    for fn, loc, lens in angles:
        aim_camera(cam_obj, loc, center, lens_mm=lens)
        scene.render.filepath = os.path.join(args.out, fn)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDERED] {scene.render.filepath}", flush=True)


if __name__ == "__main__":
    main()
