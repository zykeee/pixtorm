# Pixel-Art Animation: Technical Concept Primer

A plain-language guide for readers unfamiliar with generative models and animation pipelines. It explains the core concepts behind Pixtorm's 32×32 pixel art, character action expansion, and local offline inference. For system design see [`../ARCHITECTURE.md`](../ARCHITECTURE.md); for model selection and conclusions see [`../RESEARCH.md`](../RESEARCH.md).

## 1. From one sprite to a motion

```text
32×32 static sprite
   │
   ├── Rules: decide which pixels move and how   ← deterministic pixel transforms (shear, shift, rotate, squash)
   │
   ├── Repair: the model only redraws what broke/is occluded  ← Solstice inpainting / FlowEdit
   │
   ├── Lock: snap colors back to the sprite's palette  ← palette lock
   │
   └── Output: frames / strip.png / preview.gif / sheet.json
```

The key insight: **the kinematics of motion come from rules; the model is a retouching assistant.** Every 32×32 approach that keeps identity stable at acceptable speed follows this pattern. Rules alone are too rigid; the model alone turns the character into someone else. The combination is the most practical route today.

## 2. Why pixel art is special

- A 32×32 canvas has 1,024 pixels total, often only a few hundred opaque pixels. An illustration has millions, so a little blur is invisible; in pixel art a single wrong pixel is obvious.
- Colors come from a fixed palette (often 8–32 colors), and transparency is usually binary ("0 or 1"), not feathered semi-transparency.
- Scaling and rotation must use nearest-neighbor sampling, not smooth interpolation, or edges smear into dirty pixels.

So generative models for pixel art should **model the pixel grid directly**:

- Solstice outputs native 32×32 RGBA with no VAE compression (ordinary text-to-image models compress to a latent and decode, which tends to introduce off-palette colors, blurry edges, and semi-transparent fringes).
- Models such as RD Flow and Tessera go further: each pixel predicts a "palette index" instead of a continuous RGB value, eliminating off-palette colors structurally.

## 3. Diffusion, flow matching, steps, guidance

Think of it as wiping a picture out of fog:

1. Start from a purely random noise image.
2. At each step the model answers one question: "which way should this change to look more like the target?"
3. After several steps the image is clear.

Related terms:

- **Flow matching / rectified flow**: what Solstice uses. It treats "noise → image" as a continuous trajectory (flow); the model predicts the velocity at each step. It is close to diffusion in spirit with a more direct training objective.
- **steps**: how many steps to take. Solstice's Regular model uses 30-step Heun; Turbo uses 2/4/8/20 steps. Fewer steps means faster but slightly less detail and stability; training distills a large teacher into few-step Turbo students.
- **Euler / Heun**: numerical solvers for the trajectory; Heun is finer and slower.
- **guidance (CFG)**: controls how strongly the model obeys the prompt. Too low ignores the prompt; too high oversaturates and hardens colors. Solstice defaults to about 4.
- **seed**: the random starting point; the same seed plus prompt is reproducible.

These parameters explain why the same motion takes 2 seconds or 10 seconds, and why different step counts produce slightly different results.

## 4. Text encoders and the limits of prompts

- Text is first encoded into vectors by a **text encoder** (Solstice uses Prism 60M and also supports T5Gemma-2b), then injected into the generator through **cross-attention**.
- Text reliably describes "what character, what material, what view, what style."
- Text struggles to describe "on frame 3 the right leg leads, on frame 4 the body lifts 1 pixel, on frame 5 the eyes close."

That is why asking a model to "draw a walk cycle" often yields four different characters across four frames. Solstice's walk node **positions the legs with rules first, then has the model lightly retouch while looking at the source**.

## 5. The identity-preservation toolbox

Keep a character from becoming someone else when changing view, motion, or equipment:

| Term | Plain explanation | Use in our pipeline |
|---|---|---|
| **reference attention** | Each position of the new image (Query) looks up features of the corresponding position in the source (Key/Value), like drawing while looking at the original | Turnaround side/back views and expressions keep hair, outfit, colors |
| **masked inpainting** | Redraw only the region marked by a mask; all other pixels stay untouched | Redraw only legs; redraw only an arm occluded by a weapon |
| **RePaint** | During each denoising step, put the "must-not-change" pixels back from the source and re-noise, aligning seams repeatedly | Walk's `redraw` mode uses it to blend leg edges |
| **SDEdit** | Add some noise to the original, then denoise with the new prompt; small change, high preservation | Outfit swaps, color tweaks |
| **RF-Inversion** | Invert the image back to noise, then regenerate with the new prompt; large changes | Big pose changes, adding wings |
| **FlowEdit** | No inversion: compare the "original prompt direction" with the "new prompt direction" and move the image by their difference | Blinks, weapon/material swaps; core of Solstice expressions and equipment |
| **DiffEdit / Item Mask** | Run the same image under the original and new prompt; pixels where predictions disagree are the target object → automatic mask | Find sword/hat/staff and separate them as layers (Paper Doll) |
| **palette lock / snap** | Snap colors of every frame back to the source sprite's palette (often by OKLab perceptual distance) | Prevents color flicker and off-palette colors |

Important limit: if a region outside the mask is occluded (e.g. an arm hidden by a sword), the model cannot know what the arm looks like. You still need redraw inside the mask or a layer prior.

## 6. Deterministic pixel transforms and motion recipes

Deterministic transforms move pixels directly in code with no model involved. Take `walk`:

- Treat the bottom ~30% of the sprite as the leg region (28% for quadrupeds).
- Split at the gap between feet and shear the two halves outward proportionally to depth (more at the feet), forming the wide contact pose; close them on intermediate frames for the passing pose.
- Lift the whole body 1 pixel to suggest a step bob; then swap the leading leg.
- Finally, lightly redraw only the legs starting at `t=0.35`, using reference attention on the source to keep colors and shapes faithful.

`idle` works the same way: 1-pixel breathing squash, floating lift, redraw only flame/liquid interiors, and FlowEdit for blinks.

A **motion recipe registry** turns this into a data table: `action → { views, frame count, which regions, transform, redraw region, loop flag, fps }`. Adding run, jump, or slash then means adding a recipe instead of editing a pile of if/else branches.

## 7. Keyframes, in-betweening, extrapolation, loops

- **keyframe**: the decisive pose of a motion, such as a walk's "feet spread wide" contact and "feet together" passing poses.
- **in-betweening**: given the preceding and following frames, generate the middle frame(s).
- **extrapolation**: given two frames, generate the next or the previous frame.
- **contact / passing**: the two key poses of a walk; contact reaches the ground, passing brings the legs under the body.
- **onion skin**: editors overlay previous/next frames at low alpha to help check motion.
- **loop seam**: looping animations must connect head-to-tail; `idle` and `walk` need to wrap from the last frame back to the first without a jump.

The 2026 paper *Neural Controlled Directional Frame Generation for Sprite Animation* splits "in-between + forward extrapolation + backward extrapolation" into three small U-Nets, so two frames can be extended to any neighboring frame. That fits a future "user sets 2–3 key poses → automatic completion" workflow.

## 8. The kinds of "moving models"

| Type | Input → output | Examples | Traits |
|---|---|---|---|
| **Image-to-frame-sequence** | static sprite + action text/id → frames | moviepix, Animgpt, PixelLab | Most direct; needs action-labeled data, identity preservation is hard |
| **Autoregressive** | previous frame + condition → next frame | Animgpt | Frame-by-frame; errors accumulate |
| **Masked diffusion** | known pixels/frames → fill in parallel | Tessera, PICD | All pixels of a frame denoise in parallel, fast |
| **Block-autoregressive** | reference frame + recent frames → current frame block | Tessera-Anim | Attention across frame blocks, improves temporal consistency |
| **Copy model (copy_animator)** | source + action → copy source pixels by position | moviepix main model | Tiny (4.4M params), naturally preserves palette and identity |
| **In-between / extrapolation model** | 2 frames → 1 frame | DeepInterframes | Does not invent motion, only transitions |

More terms:

- **DiT (Diffusion Transformer)**: a diffusion model whose denoiser is a Transformer; Solstice is one.
- **U-Net**: a common encoder-decoder network with skip connections; small in-betweening models often use it.
- **Q/K/V in attention**: Query is "what am I looking for", Key is "what do I have", Value is "actual content". Self-attention looks within the image; cross-attention looks between image and text.
- **RoPE**: a way to inject position into Transformers; Solstice uses 2D rotary embeddings, so it knows pixel row and column.

## 9. LoRA, Adapter, Head, fine-tuning

- **Fine-tune**: update the original weights directly; expensive and prone to forgetting prior capabilities.
- **LoRA**: freeze the base model and train two small matrices A and B as an increment `ΔW = B·A·α/rank`. Small, stackable, toggleable. Solstice LoRAs can be trained on a 4 GB GPU and a small dataset produces one in minutes. Limitation: LoRA mainly adds concepts, styles, or pose biases; it does not grant temporal "image to multi-frame" conditioning.
- **Adapter**: broadly, a small set of trainable layers inserted into a model; LoRA is one kind.
- **Head**: a small network attached to a frozen base model for a larger output. For example, Solstice's 64px head (2.5M params) lets the 32px model set the design, then the head adds 64×64 detail while staying anchored to that design; the 16px head works similarly.
- Note: LoRA/head artifacts are tied to a specific model release (e.g. d62-1211 and d62-1224 are not interchangeable).

## 10. Skeletal rigging (rig)

- **Bone**: a joint in a parent-child hierarchy.
- **Mesh**: a triangle grid laid over the pixel image.
- **Weight**: which bones influence each mesh vertex and by how much.
- **IK (inverse kinematics)**: given where the foot must land, solve knee and hip angles.
- **Skinning / deformation**: as bones move, the mesh stretches and the image follows its texture coordinates.
- **Pixel snapping**: render at 1:1 pixel alignment, disable texture filtering, and scale up by integers; otherwise rotated pixels go soft.

For 32×32, automatic part separation is very hard: an arm may be only 3–4 pixels wide and fused to the body, so it is hard to tell which pixels belong to the arm. The project previously tried template-based AutoRig and removed it because of its fixed action library and weak results on quadrupeds and organic shapes. Any future attempt should use "mesh + weights + pixel snapping", with semi-automatic or user-edited parts.

## 11. Engineering and deployment terms

- **Sidecar**: a separate Python subprocess that loads models and runs inference; the Rust `pixtorm-engine` speaks JSON-RPC to it over stdin/stdout. Models stay resident, so repeat generations are faster.
- **JSON-RPC + notify**: request/response protocol; `notify` reports progress (`job.progress` → frontend progress bar).
- **ONNX**: a cross-framework model exchange format, convenient for quantization (fp16/int8) and non-PyTorch inference; suitable for making action models small and offline.
- **MPS**: PyTorch's Apple Silicon GPU backend; CPU is the fallback. CUDA-only optimizations (Triton kernels, CUDA Graph in Flare) are unavailable on Mac.
- **Weights and licenses**: code and weights are separate; weights are downloaded explicitly by the user under their own licenses. The project requires local offline operation, so it only accepts approaches that run on-device with compatible licenses (Apache/MIT/CC0, etc.).

## 12. How to evaluate a motion objectively

- **identity diff**: pixels outside the moving region should be almost identical to the source.
- **palette usage**: the share of output pixels in the source sprite's palette should be near 100%.
- **silhouette IoU**: intersection-over-union of the new frame's silhouette with the source, measuring runaway deformation.
- **loop seam**: whether the first and last frames connect naturally.
- **subjective checks**: foot sliding, sensible head/body bob, no spurious flicker.
- Papers often use **LPIPS / FLIP** for perceptual difference, but they are less direct than the metrics above for "is the pixel art clean?"

## 13. Glossary

1. **Pixel-native model**: generates directly on the 32×32 grid without compressing to a latent.
2. **Flow matching / diffusion**: going from noise to image step by step.
3. **steps / guidance**: steps trade quality for speed; guidance controls prompt adherence.
4. **reference attention**: drawing a new view "while looking at" the source.
5. **masked inpainting / RePaint**: change only the pixels that should change; put the rest back.
6. **FlowEdit / SDEdit / RF-Inversion**: three strengths of editing an existing image.
7. **palette lock**: use only the source palette; prevents color drift and flicker.
8. **deterministic transform**: code moves pixels directly to create motion rules.
9. **recipe**: encoding motion rules as a data table.
10. **in-between / extrapolate**: fill frames between two frames, or continue forward/backward.
11. **LoRA / head**: small patch-style tuning for concept or resolution, not temporal capability.
12. **sidecar / ONNX / MPS**: local inference plumbing, cross-platform model format, Apple GPU backend.

---

English | [简体中文](./TECHNICAL_PRIMER.zh-CN.md)
