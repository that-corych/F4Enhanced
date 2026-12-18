# Rendering roadmap

| Milestone | What it requires | Status |
| --- | --- | --- |
| D3D11 screen-space reflections | ReShade color/depth, depth-aware ray march, and explicit miss behavior | Experimental first implementation; assess runtime quality in Fallout 4. |
| Fallout 4 DLSS Super Resolution | Native render integration: samples before TAA/HUD, per-object motion vectors, depth, camera jitter, frame reset and exposure | Not implemented here. |
| True scene ray tracing | Reproducible capture of game meshes, transforms, materials, skinned objects, terrain and particle policy; acceleration structures and an appropriate ray-tracing backend | Not implemented. |
| DLSS Ray Reconstruction | A genuinely ray-traced, noisy signal before denoising; material guides, roughness/normals, depth, motion and specular guidance | Not implemented. |
| Frame Generation or newer neural rendering | Separate runtime integration, graphics API support, frame resources and validation of UI, latency and license | Not implemented. |

A possible prior-art comparison for the native upscaling step is the independently maintained [F4R Upscaling](https://github.com/Tpiac/F4R_Upscaling). It is not bundled, and is not validated with this effect. Benchmarks must compare the same save, camera, time of day, resolution, and post-processing stack, using GPU frame times when available.

Primary technical references: [Microsoft DXR](https://microsoft.github.io/DirectX-Specs/d3d/Raytracing.html), [NVIDIA Streamline DLSS](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md), and [NVIDIA Streamline Ray Reconstruction](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS_RR.md).

The first native DLSS integration step is documented in [DLSS-SPIKE.md](DLSS-SPIKE.md). This is a validation plan, not an enabled feature.
