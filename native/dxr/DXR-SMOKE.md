# Standalone DirectX Raytracing smoke test for Windows x64

This is a renderer proof, not an installed Fallout 4 upgrade. It does not read or modify the game, load its geometry, or implement NVIDIA DLSS or Ray Reconstruction.

## Build and run

Use 64-bit Windows 10/11 with a hardware driver exposing D3D12 DXR tier 1.1 and Shader Model 6.5. Install Visual Studio 2022 Build Tools (Desktop development with C++), a current Windows SDK, CMake, and Microsoft's [DirectX Shader Compiler](https://github.com/microsoft/DirectXShaderCompiler/releases) if your SDK does not have DXC.

From the directory containing `DxrSmoke.cpp`, `F4InlineRT.hlsl`, and `CMakeLists.txt`:

```powershell
cmake -S . -B build -A x64 -DDXC_EXECUTABLE=C:/Tools/dxc/bin/x64/dxc.exe
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

If `dxc.exe` is on PATH, omit `-DDXC_EXECUTABLE`. The process does not need administrator privileges. Results are in `build/output/`: full and half-ray beauty PPMs, a witness PPM (red=direct witness, green=reflected witness, blue=shadow), and `report.json`. To run outside CTest, use `build/Release/F4DxrSmoke.exe build/F4InlineRT.dxil build/output`.

## Pass criteria and timing

The harness selects a hardware adapter (not WARP), builds one BLAS with triangle primitives, creates an identity TLAS instance, and dispatches the same Shader Model 6.5 code in full, half, and full debug modes. Pass requires finite output in all modes, zero primary hits on the off-screen witness, and at least one reflected witness hit. The camera/frustum check runs on CPU before submitting work; actual witness counts come from GPU readback. A non-DXR adapter produces CTest **Skipped** (exit 77), not a pass. GPU timestamps, if supported, time only the three dispatches, not BLAS/TLAS construction, resource copies, or a full frame. Cold-start dispatch results are smoke diagnostics, not performance or Fallout 4 FPS benchmarks.

A successful build, a DXIL compile, or a CPU synthetic geometry check does not establish a hardware pass. Report each separately.
