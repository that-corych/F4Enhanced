## F4Enhanced Native Lab 0.1.0-alpha.1

This is a **standalone development lab**, not an in-game RTX patch. It does not replace the alpha.2 ReShade graphics release.

### Added

- Windows x64 DXR 1.1 sample that creates a triangle BLAS/TLAS and traces primary rays, shadows and one-bounce reflections. The witness scene checks reflection of real geometry outside the camera frustum. Full and reduced-secondary-ray modes, PPM output and GPU timestamps allow a repeatable comparison on a suitable GPU.
- An optional, capture-only Fallout4.exe D3D11 ReShade add-on. F10 collects up to 20 frames of texture binding descriptors and writes a local CSV. It does not read pixels, write rendering state or go online. Candidate reporting cannot establish motion-vector semantics alone.
- A DLSS input contract and synthetic validator: view formats, extents, pre-TAA/pre-UI order, jitter and history reset, including moving-object and resize cases.
- An offline legacy-to-PBR conversion tool for user-exported maps. Uses explicit channel semantics and material rules, preserves input files and writes a conversion manifest.

### Verified and not verified

- Automated publication requires source tests and Windows x64 toolchain builds, a DXC Shader Model 6.5 compile, and an executable usage smoke test. CPU witness reference verifies the test scene geometry; it is not GPU execution.
- Verified performance figures for Fallout 4, a game-integrated DXR pass, DLSS and Ray Reconstruction are **not included**. No Fallout 4 rendering has been modified by the native lab.
- PBR outputs are offline inputs for future renderer integration. Texture channels and metallic classifications need author review before materials are considered physical.

### Install / run

Extract the ZIP outside Fallout 4. See the included README for the standalone test command and separate optional game diagnostics. Do not copy the whole archive into the game.
