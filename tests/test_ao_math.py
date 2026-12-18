"""Synthetic AO acceptance cases; a CPU model, not shader execution or screenshots."""
import math
import unittest


def saturate(x):
    return min(max(x, 0), 1)


def valid_depth(depth):
    return 0.000002 < depth < 0.999


def smoothstep(lo, hi, x):
    t = saturate((x-lo)/(hi-lo))
    return t*t*(3-2*t)


def directional_ao(normal, rings, radius, bias, depth=0.1, edge=1):
    """Horizon contributions for samples represented by view-space offset vectors."""
    cutoff = 0.18
    if not valid_depth(depth) or depth >= cutoff or edge <= 0:
        return 0
    directions = []
    for taps in rings:
        horizon = 0
        for offset in taps:
            if offset is None:
                continue
            distance = math.sqrt(sum(component*component for component in offset))
            if distance*distance <= 1e-14 or distance >= radius:
                continue
            facing = sum(a*b for a, b in zip(normal, offset))/distance
            angular = saturate((facing-bias)/max(0.001, 1-bias))
            relative = distance/radius
            falloff = smoothstep(0.025, 0.14, relative)*(1-smoothstep(0.35, 1, relative))
            contribution = angular*falloff
            horizon = max(horizon, contribution)
        directions.append(horizon)
    fade = 1-smoothstep(cutoff*0.55, cutoff, depth)
    return saturate(sum(directions)*(1.35/8)*fade*edge)


def gather_ao(center_depth, taps):
    """Depth-rejected bilinear support, with a weight floor to avoid amplifying edges."""
    if not valid_depth(center_depth) or center_depth >= 0.18:
        return 0
    strength = 0
    weight = 0
    for ao, depth, bilinear_weight in taps:
        if not valid_depth(depth):
            continue
        depth_threshold = max(0.00003, (center_depth+1/999)*0.012)
        compatible = 1-smoothstep(0, depth_threshold, abs(depth-center_depth))
        w = compatible*bilinear_weight
        strength += saturate(ao)*w
        weight += w
    return saturate(strength/max(weight, 0.55))


def composite(rgb, ao, strength):
    """Multiplicative display-space proxy; never emits light or changes hue."""
    return tuple(c*(1-saturate(ao)*saturate(strength)) for c in rgb)


class AOMathTests(unittest.TestCase):
    def setUp(self):
        # Front-facing plane in view space; world floors use the same dot-product geometry.
        self.n = (0, 0, -1)
        self.radials = [
            [(r*math.cos(i*math.tau/8), r*math.sin(i*math.tau/8), 0) for r in (0.25, 0.65)]
            for i in range(8)
        ]

    def test_flat_plane_and_small_noise_stay_clean(self):
        self.assertEqual(directional_ao(self.n, self.radials, 1, 0.08), 0)
        jitter = [[(x, y, -0.003) for x, y, _ in taps] for taps in self.radials]
        self.assertEqual(directional_ao(self.n, jitter, 1, 0.08), 0)

    def test_raised_neighbor_gets_contact_occlusion(self):
        self.radials[0] = [(0.23, 0, -0.20), (0.45, 0, -0.29)]
        self.radials[1] = [(0.23, 0.23, -0.23), (0.5, 0.5, -0.28)]
        occlusion = directional_ao(self.n, self.radials, 1, 0.08)
        self.assertGreater(occlusion, 0.05)
        self.assertLess(occlusion, 0.25)

    def test_background_side_and_range_do_not_occlude(self):
        self.radials[0] = [(0.23, 0, 0.20), None, (1.1, 0, -0.8), (0, 0, 0)]
        self.assertEqual(directional_ao(self.n, self.radials, 1, 0.08), 0)
        self.assertEqual(directional_ao(self.n, [[None]*2]*8, 1, 0.08), 0)

    def test_missing_sky_and_invalid_depth_passthrough(self):
        base = (0.12, 0.57, 0.93)
        for depth in (0, 1, -2, math.nan, math.inf):
            occlusion = gather_ao(depth, [(1, 0.12, 1)])
            self.assertEqual(occlusion, 0)
            self.assertEqual(composite(base, occlusion, 0.23), base)
        self.assertEqual(gather_ao(0.12, [(1, 0, 0.5), (1, 1, 0.5)]), 0)

    def test_depth_edge_has_no_occlusion_halo_and_low_support_is_bounded(self):
        hidden_taps = [(1, 0.5, 0.75), (0, 0.12, 0.25)]
        self.assertEqual(gather_ao(0.12, hidden_taps), 0)
        weak_support = gather_ao(0.12, [(1, 0.12, 0.1), (1, 0.5, 0.9)])
        self.assertGreater(weak_support, 0)
        self.assertLessEqual(weak_support, 0.1/0.55)
        self.assertAlmostEqual(gather_ao(0.12, [(0.31, 0.12, 1)]), 0.31)

    def test_contact_fades_in_the_distance_and_at_screen_edges(self):
        self.radials[0] = [(0.23, 0, -0.20), (0.45, 0, -0.29)]
        near = directional_ao(self.n, self.radials, 1, 0.08, depth=0.06)
        far = directional_ao(self.n, self.radials, 1, 0.08, depth=0.17)
        self.assertGreater(near, far)
        self.assertGreater(far, 0)
        self.assertEqual(directional_ao(self.n, self.radials, 1, 0.08, depth=0.18), 0)
        self.assertEqual(directional_ao(self.n, self.radials, 1, 0.08, edge=0), 0)

    def test_zero_strength_passthrough_and_color_bounded(self):
        base = (0.31, 0.47, 0.88)
        self.assertEqual(composite(base, 0.5, 0), base)
        result = composite(base, 0.5, 0.25)
        self.assertTrue(all(0 <= out < ref for out, ref in zip(result, base)))
        self.assertTrue(all(math.isclose(out/ref, 0.875) for out, ref in zip(result, base)))


if __name__ == "__main__":
    unittest.main()
