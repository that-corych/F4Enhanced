# F4Enhanced: Wasteland Reflections

Experimental Direct3D 11 graphics add-on for Fallout 4, distributed as an original ReShade effect and preset. The current preview adds screen-space reflections, short-range contact ambient occlusion, and optional SDR color grading. Depth effects fall back cleanly when geometry data is unavailable. It ships no DLLs or Bethesda assets, and does not change saves.

**It is not DXR, path tracing, DLSS, or Ray Reconstruction.** A post-process only sees on-screen color and depth. It cannot reflect geometry outside the frame or infer the game's material roughness precisely.

- [Install and troubleshoot (RU/EN)](INSTALL.md)
- [Technical roadmap](docs/ROADMAP.md)
- [v0.1.0-alpha.2 notes](docs/releases/v0.1.0-alpha.2.md)
- [Contact AO settings](docs/CONTACT-AO.md)
- [Official ReShade](https://reshade.me/)

The workflow validates changes and builds the distribution. A new version in `RELEASE_VERSION` on the default branch, or a pushed version tag, can publish a GitHub **pre-release** after the checks pass. Each version must have its own release notes. Existing releases are never replaced. Automated checks are not a substitute for testing the game on Windows.

## Status

Standalone effect. F4SE is not required for this effect. Compatibility with other render injectors and multiplayer mods is unverified. Report the game version, ReShade version, GPU, resolution, location, depth preview, and comparable before/after screenshots; do not attach saves or private paths.
