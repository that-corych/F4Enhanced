# Alpha.2: contact ambient occlusion

The alpha.2 preset runs **Fallout 4 | Screen-Space Reflections**, then **Fallout 4 | Contact Ambient Occlusion**. The second technique can be disabled independently. It reconstructs a local surface normal, looks for nearby visible geometry that rises above that surface, and darkens contact points. It does not know light directions, materials, transparency, or off-screen geometry; it is not a shadow-map replacement, RTX, or hardware ray tracing.

- **Strength** (default 0.27): moderate overlay. Set to 0 or disable only Contact AO to return to the SSR-only effect.
- **Radius at 1080p** (17 pixels): lower if small prop silhouettes look too dark. The apparent radius scales with resolution.
- **Normal bias** (0.08): increase a little if sloping or flat walls are darkened by depth noise.
- **Cutoff** (0.18 linear depth): fades occlusion near the distance limit. Lower if only foreground contact is wanted.
- **Diagnostic view**: **Occlusion mask** shows the amount of contact darkening, white strongest. Disable other overlays or inspection passes for an isolated comparison.
- AO reuses **Vertical camera FOV** from the SSR settings even when reflections are disabled. Keep it close to the world camera's actual vertical field of view.

Use the same install steps as alpha.1. On an existing preset, enable the new Contact AO technique in ReShade after installing the updated FX file; the bundled preset enables both. Suggested A/B: shallow walls meeting floors, nearby feet/props in an indoor scene, then a long corridor and a sky view. Look for halos when moving or zooming. No in-game FPS result is implied.
