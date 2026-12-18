# F4InlineRT: binding and witness contract

Experimental standalone DXR 1.1 compute shader. The executable must create a D3D12 device supporting D3D12_RAYTRACING_TIER_1_1 and Shader Model 6.5, and build valid BLAS and TLAS with real triangle geometry. No use of game internals, screen depth, DLSS or frame reconstruction.

Compile: `dxc -T cs_6_5 -E CSMain -Fo F4InlineRT.dxil F4InlineRT.hlsl`. Dispatch `(ceil(logicalWidth/8), ceil(Height/8), 1)`; logicalWidth is Width in full mode and `(Width+1)/2` rounded down in half mode. Over-dispatch is also safe. `HalfRays` changes the secondary reflection budget only; it retains per-pixel camera and shadow tracing. A primary surface that has zero reflectivity takes no reflection ray regardless of mode.

| Resource | Register | Contract |
|---|---|---|
| Scene | t0 | TLAS with one identity instance, mask nonzero, one indexed or non-indexed triangle geometry in BLAS; all triangles opaque, world units. Insert required AS build barriers. |
| Materials | t1 | One element per triangle, in BLAS primitive index order. Structured SRV with 32-byte stride: float4 normalAndWitness then float4 colorAndReflectivity. Store a nonzero world-space normal, normalized by shader; winding may face either way. Colors are linear in [0,1], witness flag in normal.w, reflectivity in color.w. |
| Output | u0 | RWTexture2D<float4>, at least Width × Height. Use R32G32B32A32_FLOAT or another typed UAV format supported by the adapter. Beauty is linear RGB; viewer may convert to sRGB. Debug is raw linear binary values. Both return alpha 1. |
| Parameters | b0 | 80 bytes, in 16-byte rows, CBV size/offset rounded to 256 on D3D12 if using descriptor. Row 0 is 4 uints Width, Height, HalfRays, DebugMode. Rows 1-4 are float3 CameraPos + TanHalfFov, float3 CameraForward + pad, float3 CameraRight + pad, float3 CameraUp + pad. Camera basis orthonormal, y up, top pixel is positive camera up. |

Only a single geometry and identity instance are supported: no instance transform or geometry/material offsets are implied. Ray origins are shifted along the facing normal before shadow/reflection traversal to avoid self-intersection. Rays are opaque, use no any-hit shaders, and process committed intersections through inline RayQuery.

## Non-image-based witness

Use camera origin (0,0,0), Forward = (0,−sin15°,cos15°), Right = (1,0,0), Up = (0,cos15°,sin15°), vertical FOV 55° (TanHalfFov about 0.520567). Put an opaque reflective plane at y=−0.65, x in [−5,5], z in [0.2,10], with reflectivity .80. Add an opaque witness box x in [−.28,.28], y in [1.10,1.60], z in [3.80,4.20]. Set all witness triangle normals' w component to 1 (0 everywhere else); set box reflectivity 0. At this viewpoint, all points of the box are above the 12.5° top of the primary camera frustum. The virtual mirror image is around pitch −32°, which is visible in the lower middle of the frame.

Set DebugMode to 1, use 320×180 or higher in full-ray mode, and count components directly in UAV readback: R marks primary hits on witness, G marks one-bounce reflection hits on witness, B marks shadowed primary hits. Expected: zero nonzero R pixels and at least one G pixel. Half-ray mode may share a reflection's sample only when the two independently traced primary hits have similar depth, normal, color and reflectivity. No ray is guaranteed at unsupported surfaces or across depth discontinuities.
