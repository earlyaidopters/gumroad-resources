# Prompt 06C: Demo 6 Commercial Vertical Plug-In Briefs (6 Ready-to-Swap Templates)

*Paste any single vertical brief below into Prompt 06A + 06B (swap in your brand name, dimensions, or product) to reproduce all 6 commercial showcases.*

```text
Choose ONE commercial vertical brief below and execute it end-to-end using Prompt 06A (Sculta local 3D + Blender 4.2.3 on Colab) followed by Prompt 06B (GPT Image photoreal + Higgsfield MAGI-2 + Colab 4K 60fps):

[OPTION 1 - TRADE SHOW BOOTH PRE-VIZ (20x20 FT PAVILION)]
Build a 20x20 ft (6.1m x 6.1m) island trade show booth for [BRAND NAME] featuring an overhead suspended black-and-LED rigging banner, a hero curved keynote LED demo wall, 4 freestanding interactive kiosk pedestals with angled displays, a front reception desk, and a slatted warm-oak semi-private VIP meeting lounge in the rear. Shoot 6 plates: aisle approach, keynote LED wall, demo kiosks, VIP lounge interior, rear corner sightline, and high aerial island overview. Render convention-hall polished concrete floors, exposed truss ceiling lighting, and subtle background trade-show booths.

[OPTION 2 - REAL ESTATE FLOOR PLAN TO 4K PROPERTY TOUR]
[Attach 2D floor plan] Build a clean two-level residential home in Sculta preserving every room dimension, stair placement, window opening, and exterior massing from the attached blueprint (zero overlapping walls). Render a 3D architectural dollhouse cutaway hero still PLUS 6 camera plates (front exterior facade, living room, dining room + floating stair, kitchen island, primary bedroom, and backyard patio). Stage all 6 plates in cohesive crisp overcast/daytime architectural photography (natural white oak, travertine, matte black window mullions, real foliage outside every window).

[OPTION 3 - CAFE / RETAIL BUILD-OUT WITH 3 FINISH PACKAGES]
Build a commercial specialty coffee shop lease space in Sculta (fluted service bar, pastry vitrine, dual-group espresso bar, wall menu board, slatted acoustic ceiling, communal oak table, storefront glazing). Render 1 hero camera angle on Colab, then generate 3 distinct photoreal finish configurator packages locked to the exact same camera and geometry: Package A (Warm Oak, Honed Travertine, Exposed Brick), Package B (Smoked Walnut, Verde Marble, Charcoal Plaster), Package C (Gallery White Limewash, Honed Concrete, Brushed Steel), and assemble a 3-up client comparison sheet plus a 4K walkthrough of the winning finish.

[OPTION 4 - FURNITURE CATALOG 4-SKU FINISH CONFIGURATOR]
Model a single architectural lounge chair or furniture piece in Sculta with accurate joinery, angled timber legs, and beveled seat/back cushions. Render 1 studio 3/4 Blender plate plus 5 detail/environment plates on Colab. From the single studio plate, generate 4 catalog SKU finishes with zero studio reshoot (SKU A: Natural White Oak + Oat Boucle, SKU B: American Walnut + Cognac Saddle Leather, SKU C: Ebonized Black Ash + Charcoal Wool, SKU D: Natural Cherry + Moss Olive Linen) arranged into a 2x2 e-commerce configurator sheet plus a 4K turntable ad.

[OPTION 5 - HARDWARE / APPLIANCE EXPLODED 3D COMMERCIAL]
Model a precision countertop espresso machine or hardware product in Sculta with separate modular sub-assemblies (chassis, group head, portafilter, drip tray, steam wand, rotary dials, water reservoir). Render both an assembled studio hero AND an exploded-view 3D hero plate showing internal component separation, then run 6 macro/hero photoreal passes (brushed stainless steel, knurled aluminum, walnut handles, real espresso crema and steam) animated into a 4K 60fps launch commercial.

[OPTION 6 - LUXURY CPG / SKINCARE BOTTLE COMMERCIAL]
Model a minimalist sculptural glass dropper bottle and matching ceramic jar in Sculta with exact cap proportions, glass wall thickness, and embossed label recess. Shoot 6 macro/editorial Blender lighting plates on Colab (travertine plinth, caustic water ripples, backlit frosted amber/botanical glass, editorial flat-lay), convert to luxury campaign photography with tactile condensation droplets and subtle botanical shadows, and animate into a 4K 60fps commercial.
```

---

# Prompt 06D: Demo 6 Bonus: Flat-Pack Cabinet Manual to 4K 3D Assembly Video

*Attach a photo of any flat-pack furniture manual (modeled on the verified ALEX-style 5-drawer cabinet run: 86 CAD parts, 0 collisions, 14s 4K 60fps on Colab L4 for 4.59 cents, separate from the ~18c 6-demo total).*

```text
[Attach photo or PDF page of flat-pack cabinet / furniture assembly instructions]

Turn the attached flat-pack assembly manual into a crystal-clear, collision-free, step-by-step 3D animated assembly video rendered in 4K at 60fps strictly on my Google Colab GPU.

Execute this exact 4-stage pipeline:

1. Manual Spec Extraction & Watertight Sculta CAD (Local, Zero GPU):
   - Read the attached instructions image and extract a structured JSON specification (`spec.json`) listing exact outer dimensions (width, depth, height, panel thickness in mm), every panel, drawer box, steel runner rail, wooden dowel, cam-lock fastener, and the exact physical assembly order.
   - Build the complete multi-part model in Sculta (`npx -y sculta-3d eval --strict --unit m --scene --out output/model_3d.glb --render output/model_4view.png work/model_3d.forma`) organizing every movable piece into named assembly groups (e.g., base panel, dowels, left/right side panels, steel drawer runners, back panel in dado slot, top panel, individual drawers 1 to 5).
   - Verify zero clipping in the assembled state and render `output/model_4view.png` locally to confirm proportions before rendering.

2. Collision-Free Step-by-Step Keyframe Animation (Blender 4.2.3 on Colab GPU):
   - Wrap Colab execution with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo6_assembly.json` (`--gpu L4`, fallback `--gpu T4`, guaranteed `finally: colab stop`).
   - Install official Blender 4.2.3 LTS on the Colab VM, enable ONE compute device (`CUDA` on T4 or `OPTIX` on L4), and strictly use `sc.cycles.denoiser = "OPENIMAGEDENOISE"` (`denoising_use_gpu = True`, `FAST`, `RGB_ALBEDO`) with `AgX - Medium High Contrast`.
   - Place the cabinet on a clean bright studio cyclorama with soft three-point + backdrop wash lighting (avoid dark corner vignette) and realistic matte melamine, raw birch plywood drawer edges, and brushed steel runner shaders.
   - Animate a 14-second (`350 frames @ 25fps`, `1920x1080`, `28 samples`) step-by-step build sequence using ease-out slide trajectories:
     - `0.0s - 2.0s`: Clean exploded flat-pack layout showing every component clearly.
     - `2.0s - 4.5s`: Base panel anchors -> wooden dowels drop vertically -> side panels slide inward onto dowels.
     - `4.5s - 6.0s`: Steel drawer runners snap inward onto inner side walls (CRITICAL: animate inward-to-outward clearance paths so runners and cam-locks NEVER pass through solid wood panels).
     - `6.0s - 8.5s`: Back panel slides vertically into rear dado grooves -> upper dowels drop -> top panel seats flush.
     - `8.5s - 12.0s`: Drawers glide smoothly shut one by one from bottom to top.
     - `12.0s - 14.0s`: Smooth hero 3/4 orbit showcasing the finished assembled cabinet.

3. Visual Collision Audit Gate:
   - Generate an 8-frame step-by-step contact sheet (`assembly_qc_sheet.jpg`) sampling every assembly beat and visually inspect every frame for panel pass-through, floating hardware, or lighting vignettes. Fix any trajectory clipping before final upscale.

4. Colab 4K 60fps Upscale & Receipt:
   - Run `scripts/shared_upscale_4k60.py` on the same Colab GPU session to interpolate `25fps -> 60fps` (RAFT optical flow) and output `assembly_4k_60fps.mp4` (`3840x2160`, `h264_nvenc cq18`).
   - Download `assembly_4k_60fps.mp4` and `assembly_qc_sheet.jpg` into `workspace-folders/finished/demo6_assembly/`, stop the Colab GPU, and verify 0 active sessions.

Embed `assembly_qc_sheet.jpg` inline and print a receipt table: Part Count | Source Frames & Samples | Blender Time | 4K60 Upscale Time | Total Cost in Cents | Active GPUs (0).
```
