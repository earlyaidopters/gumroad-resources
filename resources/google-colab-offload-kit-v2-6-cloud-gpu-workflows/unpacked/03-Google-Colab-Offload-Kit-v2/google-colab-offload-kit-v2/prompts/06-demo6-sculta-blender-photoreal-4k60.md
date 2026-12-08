# Prompt 06A: Demo 6 (Stages 1-2): Sculta 3D CAD (Formerly Forma) + Headless Blender 4.2.3 on Colab

*Note: Forma was renamed Sculta (sculta-3d) on GitHub/npm. Exact production recipe avoiding the Colab T4 OptiX denoiser crash. Sculta builds geometry locally in under 40ms; Colab renders 6 plates + 2 hero stills + 6 sweeps for ~2.2 cents.*

```text
Build a 100% original, watermark-free 3D architectural or product scene from my brief or attached floor plan using Sculta (formerly Forma, `sculta-3d`) locally with zero GPU, then render clean 1080p camera plates, hero stills, and animated 3D camera sweeps strictly on my Google Colab GPU using Blender 4.2.3 LTS.

Project Brief / Attached Reference: [DESCRIBE YOUR ROOM, BUILDING, BOOTH, OR PRODUCT, OR ATTACH A 2D FLOOR PLAN / SKETCH]

Follow these non-negotiable engineering rules:

1. Stage 1 (Local, Zero GPU): Watertight Sculta CAD + 2D Blueprint:
   - Author clean parametric CAD source (`work/model_3d.forma`) in real-world meters (`--unit m`) with crisp architectural/industrial proportions, distinct named material groups, and zero intersecting/clipping geometry (verify with `clearance()`).
   - Evaluate with: `npx -y sculta-3d eval --strict --unit m --scene --out output/model_3d.glb --render output/model_4view.png --draw work/model_3view.svg work/model_3d.forma` and record local millisecond execution time.
   - Generate a crisp publication-grade 2D technical blueprint (`output/blueprint.png`) with clean dimension labels and zero overlapping text. Visually inspect `output/model_4view.png` and `output/blueprint.png` before touching Colab.

2. Stage 2 (Colab GPU): Battle-Tested Blender 4.2.3 LTS Cycles Pipeline:
   - Wrap the Colab run with `scripts/colab_slot_lock.py` and an isolated `--config /tmp/colab_demo6_3d.json`, requesting `--gpu L4` first (fallback `--gpu T4`), with `try/finally` guaranteeing `colab stop` and 0 active sessions.
   - Install official Blender 4.2.3 LTS on the Colab VM (`https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz`) using `scripts/blender_colab_423_template.py` as your base.
   - CRITICAL GPU STABILITY RULES (DO NOT DEVIATE):
     a) Enable ONLY ONE Cycles compute device (`CUDA` on T4, or `OPTIX` on L4/A100; explicitly disable all other devices and CPU so devices never contend).
     b) ALWAYS set `sc.cycles.denoiser = "OPENIMAGEDENOISE"`, `sc.cycles.denoising_use_gpu = True`, `sc.cycles.denoising_prefilter = "FAST"`, and `sc.cycles.denoising_input_passes = "RGB_ALBEDO"`. NEVER set `sc.cycles.denoiser = "OPTIX"` (Colab T4 lacks `libnvoptix` denoiser and crashes immediately).
     c) Set color management to `AgX` (`AgX - Medium High Contrast`), enable `use_persistent_data = True` and `use_adaptive_sampling = True`.
   - Import `output/model_3d.glb`, apply clean neutral architectural/studio shaders (warm neutral lighting, crisp glass/wood/stone/metal roughness separation, clean world sky or studio cyclorama), and verify zero wall clipping on every camera frustum.

3. Required 3D Render Outputs:
   - 6 Camera Plates (`plates_3d/plate_01.png` .. `plate_06.png`): `1920x1080` PNG, `64 samples`, `adaptive_threshold = 0.025`, `max_bounces = 5` (covering establishing hero, key interiors/details, and aerial/cutaway angle).
   - 2 Hero 3D Stills (`hero_01.png`, `hero_02.png`): `1920x1080` PNG, `96 samples` (e.g., architectural cutaway dollhouse or exploded product hero).
   - 6 Animated 3D Sweeps (`sweeps_3d/sweep_01.mp4` .. `sweep_06.mp4` + stitched `all_3d_sweeps.mp4`): `1280x720`, 72 frames @ `24fps` (3.0s smooth dolly/orbit per angle matching 3.0s split-screen chapters), `10 samples`, `adaptive_threshold = 0.06`, `max_bounces = 3`.

4. Visual QC Gate & Cost Receipt:
   - Download all plates, hero stills, and sweeps, build a contact sheet (`plates_3d_qc.jpg`), stop the Colab GPU, and inspect EVERY plate for clipping, dark framing, or floating objects before running Prompt 06B.
   - Print a table: Stage | Resolution & Samples | Active Render Time | Total Session Time | Cost in Cents | Active GPUs (0).
```

---

# Prompt 06B: Demo 6 (Stages 3-4): Photoreal Stills + Higgsfield MAGI-2 + Colab 4K60

*Run after approving the 6 Blender 3D plates from Prompt 06A. Keeps Colab compute (~2.1c for 4K60) clearly separated from paid image/video API credits.*

```text
Take the 6 approved 1080p Blender 3D camera plates (`plates_3d/plate_01.png` .. `plate_06.png`) and 3D sweeps from Prompt 06A and finish the commercial pipeline: hyper-photoreal image conversion, Higgsfield MCP video animation, Colab GPU 4K 60fps upscaling, and a 3D-vs-Photoreal split-screen showcase reel.

Execute Stages 3 and 4 with strict visual QC gates:

1. Stage 3: Hyper-Photoreal Stills (Anti-CGI Realism Contract):
   - Convert each 3D plate (`plate_01.png` .. `plate_06.png`) into an editorial photograph via OpenAI image edits (`POST https://api.openai.com/v1/images/edits`, `model="gpt-image-2.6-sunburst"`, `size="1536x1024"`, `quality="high"`, `output_format="png"`, `n=1`; do NOT send `input_fidelity` on Sunburst).
   - Anchor Consistency Lock: Generate and inspect `photoreal_01.png` first. Once approved, pass BOTH `plate_0X.png` AND `photoreal_01.png` as `image[]` references for shots 02 through 06 so daylight color temperature, wood/stone/metal finishes, and brand atmosphere remain 100% cohesive across every angle.
   - Enforce the Anti-CGI Realism Contract in every image prompt: real full-frame camera optics (Canon EOS R5 with 24mm TS-E tilt-shift for architecture or 85mm macro for hardware/CPG), neutral 5200K to 5600K natural light or authentic softbox lighting, subtle real sensor grain, tactile surface micro-texture (natural wood pores, brushed metal grain, travertine pits, real linen weave, authentic glass reflections). ZERO golden-hour orange wash, ZERO HDR halos, ZERO synthetic CGI gloss, ZERO watermarks, and strict 1-to-1 preservation of the 3D plate's geometry and camera framing.
   - Build `3d_to_photoreal_sheet.jpg` (all 6 side-by-side pairs) and `photoreal_grid.jpg` (2x3 grid). Visually inspect every still against its 3D plate; regenerate any shot that looks CGI or drifts from the geometry (max 1 retry per shot).

2. Stage 4A: Parallel Motion Animation via Higgsfield MCP (`magi_2`):
   - Using my connected Higgsfield MCP, upload all 6 approved photoreal PNGs unaltered as `start_image` and submit 6 parallel `magi_2` jobs (`duration: 5`, `resolution: "1080p"`, `aspect_ratio: "16:9"`, `generate_audio: false`, prompt enhancement off).
   - Prompt subtle, physically grounded camera motion matching each corresponding Blender sweep (gentle forward dolly, slow architectural parallax pan, subtle steam/foliage/light-shimmer motion; zero morphing walls or warped typography).
   - Extract start (`0.05s`), mid (`2.60s`), and end (`5.10s`) frames into `video_clips/photoreal_clips_qc.jpg` and visually inspect all 6 clips before stitching. Stitch verified clips with `0.35s` crossfades into `photoreal_tour_raw.mp4` (`1920x1080`, `25fps`, ~29.4s).

3. Stage 4B: Colab GPU 4K 60fps Master + 3D-vs-Photoreal Split-Screen Reel:
   - Upload `photoreal_tour_raw.mp4` and `scripts/shared_upscale_4k60.py` to my Google Colab GPU (wrapped in `scripts/colab_slot_lock.py` + `--config /tmp/colab_demo6_4k60.json`, `--gpu L4` or `T4`, guaranteed `finally: colab stop`).
   - Run `shared_upscale_4k60.py` to interpolate 25fps -> 60fps via PyTorch RAFT optical flow, sharpen/upscale cleanly to `3840x2160` preserving aspect ratio, and encode `master_4k_60fps.mp4` with `h264_nvenc` (`-preset p5 -cq 18`). Download, verify with `ffprobe`, and confirm 0 active Colab sessions.
   - Build a clean dark-mode `1920x1080` side-by-side comparison reel (`3d_vs_photoreal_split.mp4`, 18s = 6 chapters x 3.0s) pairing each 3.0s Blender 3D sweep on the left with the first 3.0s of its matching photoreal `MAGI-2` clip on the right, with clean chapter titles and zero aspect cropping.

Finish with a transparent receipt separating bundled Google Colab cost (cents) from external paid API usage (GPT Image stills + Higgsfield credits used).
```
