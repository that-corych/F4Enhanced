// Fallout4ScreenReflections.fx
// SPDX-License-Identifier: MIT
// Screen-space reflections, not hardware ray tracing.
#include "ReShade.fxh"

uniform float F4SSR_Strength <
    ui_type = "slider"; ui_label = "Reflection strength";
    ui_min = 0.0; ui_max = 0.5; ui_step = 0.01;
> = 0.18;
uniform float F4SSR_Fov <
    ui_type = "slider"; ui_label = "Vertical camera FOV (degrees)";
    ui_min = 35.0; ui_max = 100.0; ui_step = 1.0;
    ui_tooltip = "Tune against the main world camera, not the first-person weapon camera.";
> = 58.0;
uniform int F4SSR_Steps <
    ui_type = "slider"; ui_label = "Ray steps"; ui_min = 12; ui_max = 64;
> = 32;
uniform float F4SSR_Distance <
    ui_type = "slider"; ui_label = "Ray reach (relative to surface distance)";
    ui_min = 0.10; ui_max = 2.00; ui_step = 0.01;
> = 0.75;
uniform float F4SSR_Thickness <
    ui_type = "slider"; ui_label = "Intersection thickness";
    ui_min = 0.002; ui_max = 0.075; ui_step = 0.001;
> = 0.016;
uniform float F4SSR_FarFade <
    ui_type = "slider"; ui_label = "Trace cutoff (linear depth)";
    ui_min = 0.025; ui_max = 0.80; ui_step = 0.005;
> = 0.25;
uniform int F4SSR_View <
    ui_type = "combo"; ui_label = "Diagnostic view";
    ui_items = "Composite\0Reflection coverage\0Linear depth\0";
> = 0;

texture2D F4SSR_RayTexture
{
    Width = BUFFER_WIDTH / 2;
    Height = BUFFER_HEIGHT / 2;
    Format = RGBA16F;
};
sampler2D F4SSR_Rays
{
    Texture = F4SSR_RayTexture;
    MinFilter = POINT;
    MagFilter = POINT;
    MipFilter = POINT;
};

bool F4SSR_Inside(float2 uv)
{
    return all(uv > BUFFER_PIXEL_SIZE) && all(uv < 1.0 - BUFFER_PIXEL_SIZE);
}
float F4SSR_Depth(float2 uv)
{
    return ReShade::GetLinearizedDepth(uv);
}
bool F4SSR_Valid(float d)
{
    return (d > 0.000002) && (d < 0.999);
}
float F4SSR_Z(float d)
{
    // ReShade linearization returns (z - near) / (far - near).
    // Restore the near-plane offset in the same dimensionless space.
    return d + rcp(max(RESHADE_DEPTH_LINEARIZATION_FAR_PLANE - 1.0, 1.0));
}
float2 F4SSR_Lens()
{
    float y = tan(F4SSR_Fov * 0.00872664626);
    return float2(y * BUFFER_ASPECT_RATIO, y);
}
float3 F4SSR_Unproject(float2 uv, float d, float2 lens)
{
    float z = F4SSR_Z(d);
    return float3((uv * 2.0 - 1.0) * lens * z, z);
}
float2 F4SSR_Project(float3 p, float2 lens)
{
    return p.xy / (lens * p.z) * 0.5 + 0.5;
}
float F4SSR_Edge(float2 uv)
{
    float2 e = min(uv, 1.0 - uv);
    return smoothstep(0.005, 0.09, min(e.x, e.y));
}
bool F4SSR_Normal(float2 uv, float d, float2 lens, out float3 n)
{
    float2 px = float2(BUFFER_RCP_WIDTH, 0.0);
    float2 py = float2(0.0, BUFFER_RCP_HEIGHT);
    float a = F4SSR_Depth(uv - px);
    float b = F4SSR_Depth(uv + px);
    float c = F4SSR_Depth(uv - py);
    float e = F4SSR_Depth(uv + py);
    bool va = F4SSR_Valid(a);
    bool vb = F4SSR_Valid(b);
    bool vc = F4SSR_Valid(c);
    bool ve = F4SSR_Valid(e);
    n = float3(0.0, 0.0, -1.0);
    if ((!va && !vb) || (!vc && !ve)) return false;

    bool left = va && (!vb || abs(a - d) < abs(b - d));
    bool up = vc && (!ve || abs(c - d) < abs(e - d));
    float dx = left ? a : b;
    float dy = up ? c : e;
    float cap = max(0.00008, F4SSR_Z(d) * 0.08);
    if (max(abs(dx - d), abs(dy - d)) > cap) return false;

    float3 p = F4SSR_Unproject(uv, d, lens);
    float3 tx = left ? p - F4SSR_Unproject(uv - px, a, lens)
                     : F4SSR_Unproject(uv + px, b, lens) - p;
    float3 ty = up ? p - F4SSR_Unproject(uv - py, c, lens)
                   : F4SSR_Unproject(uv + py, e, lens) - p;
    // Scale tangents first so near-plane derivatives do not underflow.
    float3 nn = cross(tx / p.z, ty / p.z);
    float l2 = dot(nn, nn);
    // Flat constant planes do not have a usable motion/depth signal; they
    // naturally produce no intersection unless another surface is visible.
    if (l2 < 1e-16) return false;
    n = nn * rsqrt(l2);
    if (dot(n, p) > 0.0) n = -n;
    return true;
}

float4 F4SSR_Trace(float4 sv : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
    if (F4SSR_View == 2 || F4SSR_Strength <= 0.0 || !F4SSR_Inside(uv)) return 0.0;
    float d = F4SSR_Depth(uv);
    if (!F4SSR_Valid(d) || d >= F4SSR_FarFade) return 0.0;

    float2 lens = F4SSR_Lens();
    float3 n;
    if (!F4SSR_Normal(uv, d, lens, n)) return 0.0;
    float3 p = F4SSR_Unproject(uv, d, lens);
    float3 view = normalize(p);
    float grazing = 1.0 - saturate(dot(n, -view));
    // With no material data, suppress mirror-like reflections on face-on geometry.
    float fresnel = 0.08 + 0.92 * pow(grazing, 4.0);
    float3 ray = reflect(view, n);
    float3 origin = p + n * max(0.000012, p.z * 0.004) + ray * max(0.00001, p.z * 0.008);
    float reach = p.z * F4SSR_Distance;
    float prev = 0.0;
    bool front = false;
    float nearZ = F4SSR_Z(0.0);
    int count = min(max(F4SSR_Steps, 12), 64);

    [loop]
    for (int i = 1; i <= count; ++i)
    {
        float s = (float)i / (float)count;
        float t = reach * (s * (0.32 + 0.68 * s));
        float3 q = origin + ray * t;
        if (q.z <= nearZ) break;
        float2 h = F4SSR_Project(q, lens);
        if (!F4SSR_Inside(h)) break;
        float2 pixelSeparation = abs(h - uv) / BUFFER_PIXEL_SIZE;
        float scene = F4SSR_Depth(h);
        if (!F4SSR_Valid(scene) || max(pixelSeparation.x, pixelSeparation.y) <= 3.0)
        {
            front = false;
            prev = t;
            continue;
        }
        float delta = q.z - F4SSR_Z(scene);
        if (front && delta >= 0.0)
        {
            float lo = prev;
            float hi = t;
            bool validHit = true;
            [unroll]
            for (int r = 0; r < 4; ++r)
            {
                float m = (lo + hi) * 0.5;
                float3 qm = origin + ray * m;
                float2 um = F4SSR_Project(qm, lens);
                float dm = F4SSR_Depth(um);
                if (!F4SSR_Valid(dm)) validHit = false;
                if (qm.z >= F4SSR_Z(dm)) hi = m; else lo = m;
            }
            float3 hit = origin + ray * hi;
            float2 hituv = F4SSR_Project(hit, lens);
            float hz = F4SSR_Depth(hituv);
            float mismatch = abs(hit.z - F4SSR_Z(hz));
            float allowance = max(0.000009, hit.z * F4SSR_Thickness);
            if (validHit && F4SSR_Valid(hz) && mismatch < allowance)
            {
                float fade = F4SSR_Edge(hituv) * F4SSR_Edge(uv);
                fade *= 1.0 - smoothstep(F4SSR_FarFade * 0.55, F4SSR_FarFade, d);
                fade *= 1.0 - smoothstep(0.60, 1.00, s);
                fade *= 1.0 - smoothstep(allowance * 0.25, allowance, mismatch);
                float coverage = saturate(fade * fresnel);
                float3 color = tex2Dlod(ReShade::BackBuffer, float4(hituv, 0.0, 0.0)).rgb;
                return float4(color * coverage, coverage);
            }
        }
        front = delta < 0.0;
        prev = t;
    }
    return 0.0;
}

float4 F4SSR_Composite(float4 sv : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
    float4 base = tex2D(ReShade::BackBuffer, uv);
    if (F4SSR_Strength <= 0.0 && F4SSR_View == 0) return base;
    float d = F4SSR_Depth(uv);
    if (F4SSR_View == 2)
    {
        float v = F4SSR_Valid(d) ? pow(saturate(d), 0.30) : 1.0;
        return float4(v, v, v, base.a);
    }
    if (!F4SSR_Valid(d) || d >= F4SSR_FarFade)
        return F4SSR_View == 1 ? float4(0.0, 0.0, 0.0, base.a) : base;

    float2 rs = float2(BUFFER_WIDTH / 2, BUFFER_HEIGHT / 2);
    float2 loc = uv * rs - 0.5;
    float2 cell = floor(loc);
    float2 w = frac(loc);
    float4 accum = 0.0;
    float weight = 0.0;
    [unroll]
    for (int y = 0; y < 2; ++y)
    {
        [unroll]
        for (int x = 0; x < 2; ++x)
        {
            float2 tc = (cell + float2(x, y) + 0.5) / rs;
            if (F4SSR_Inside(tc))
            {
                float sd = F4SSR_Depth(tc);
                float closeDepth = 1.0 - smoothstep(0.0, max(0.00005, F4SSR_Z(d) * 0.018), abs(sd - d));
                float a = (x == 0 ? 1.0 - w.x : w.x) * (y == 0 ? 1.0 - w.y : w.y);
                a *= F4SSR_Valid(sd) ? closeDepth : 0.0;
                accum += a * tex2Dlod(F4SSR_Rays, float4(tc, 0.0, 0.0));
                weight += a;
            }
        }
    }
    // Do not amplify weak support around depth discontinuities.
    accum /= max(weight, 0.55);
    if (F4SSR_View == 1) return float4(accum.aaa, base.a);
    // Conservative screen-space mix; leave misses and depth failures untouched.
    return float4(lerp(base.rgb, base.rgb * (1.0 - accum.a) + accum.rgb, F4SSR_Strength), base.a);
}

technique Fallout4ScreenReflections <
    ui_label = "Fallout 4 | Screen-Space Reflections";
    ui_tooltip = "Experimental screen-space ray marching. No hardware RT, DLSS or Ray Reconstruction.";
>
{
    pass Trace
    {
        VertexShader = PostProcessVS;
        PixelShader = F4SSR_Trace;
        RenderTarget = F4SSR_RayTexture;
    }
    pass Composite
    {
        VertexShader = PostProcessVS;
        PixelShader = F4SSR_Composite;
    }
}
