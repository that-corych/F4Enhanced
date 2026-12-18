// F4InlineRT.hlsl
// SPDX-License-Identifier: MIT
// Standalone DXR 1.1 sample: no game hooks, screen buffers or NVIDIA SDK.
RaytracingAccelerationStructure Scene : register(t0);

struct TriangleMaterial
{
    // Unit world-space normal (renormalized below), plus a witness flag.
    float4 normalAndWitness;
    // Linear base RGB, plus the reflectivity at non-grazing angles.
    float4 colorAndReflectivity;
};
StructuredBuffer<TriangleMaterial> Materials : register(t1);
RWTexture2D<float4> Output : register(u0);

cbuffer Parameters : register(b0)
{
    uint Width;
    uint Height;
    uint HalfRays;  // 0: a reflection ray for every reflective pixel. 1: one per horizontal pair.
    uint DebugMode; // 0: linear beauty. 1: direct witness, reflected witness, primary shadow.
    float3 CameraPos;
    float TanHalfFov;
    float3 CameraForward;
    float Pad0;
    float3 CameraRight;
    float Pad1;
    float3 CameraUp;
    float Pad2;
};

struct Hit
{
    float3 position;
    float3 normal;
    float3 albedo;
    float reflectivity;
    float t;
    uint primitive;
    uint witness;
    bool found;
};

struct Surface
{
    Hit hit;
    float3 viewRay;
    float3 direct;
    float reflectionWeight;
    float primaryShadow;
};

struct Bounce
{
    float3 color;
    float witness;
};

RayDesc MakeRay(float3 origin, float3 direction, float farT)
{
    RayDesc r;
    r.Origin = origin;
    r.Direction = direction;
    r.TMin = 0.00025;
    r.TMax = farT;
    return r;
}

float RayBias(float t)
{
    return min(0.0040, max(0.00050, t * 0.00025));
}

Hit Trace(float3 origin, float3 dir)
{
    RayDesc desc = MakeRay(origin, dir, 120.0);
    RayQuery<RAY_FLAG_FORCE_OPAQUE | RAY_FLAG_SKIP_PROCEDURAL_PRIMITIVES> query;
    query.TraceRayInline(Scene, RAY_FLAG_NONE, 0xFF, desc);
    while (query.Proceed()) {}

    Hit result = (Hit)0;
    if (query.CommittedStatus() != COMMITTED_TRIANGLE_HIT) return result;

    result.primitive = query.CommittedPrimitiveIndex();
    TriangleMaterial material = Materials[result.primitive];
    result.t = query.CommittedRayT();
    result.position = origin + dir * result.t;
    float3 n = material.normalAndWitness.xyz;
    n *= rsqrt(max(dot(n, n), 1e-8));
    result.normal = dot(n, dir) > 0.0 ? -n : n;
    result.albedo = saturate(material.colorAndReflectivity.rgb);
    result.reflectivity = saturate(material.colorAndReflectivity.w);
    result.witness = material.normalAndWitness.w > 0.5 ? 1u : 0u;
    result.found = true;
    return result;
}

bool Occluded(float3 origin, float3 dir)
{
    RayDesc desc = MakeRay(origin, dir, 80.0);
    RayQuery<RAY_FLAG_ACCEPT_FIRST_HIT_AND_END_SEARCH | RAY_FLAG_FORCE_OPAQUE | RAY_FLAG_SKIP_PROCEDURAL_PRIMITIVES> query;
    query.TraceRayInline(Scene, RAY_FLAG_NONE, 0xFF, desc);
    while (query.Proceed()) {}
    return query.CommittedStatus() == COMMITTED_TRIANGLE_HIT;
}

float3 Sky(float3 ray)
{
    float h = saturate(ray.y * 0.45 + 0.46);
    return lerp(float3(0.13, 0.15, 0.18), float3(0.37, 0.45, 0.56), h);
}

float3 Shade(Hit hit, out float blocked)
{
    const float3 toLight = float3(-0.466252404, 0.839254327, -0.279751443);
    float cosine = saturate(dot(hit.normal, toLight));
    blocked = 0.0;
    if (cosine > 0.0)
    {
        float3 start = hit.position + hit.normal * RayBias(hit.t);
        blocked = Occluded(start, toLight) ? 1.0 : 0.0;
    }
    const float3 ambient = float3(0.22, 0.24, 0.27);
    const float3 sunlight = float3(0.73, 0.69, 0.62);
    return hit.albedo * (ambient + (1.0 - blocked) * cosine * sunlight);
}

Surface Primary(uint2 pixel)
{
    Surface s = (Surface)0;
    float2 ndc = ((float2(pixel) + 0.5) / float2(Width, Height)) * 2.0 - 1.0;
    float aspect = float(Width) / float(Height);
    s.viewRay = normalize(CameraForward + ndc.x * aspect * TanHalfFov * CameraRight
                                       - ndc.y * TanHalfFov * CameraUp);
    s.hit = Trace(CameraPos, s.viewRay);
    if (!s.hit.found)
    {
        s.direct = Sky(s.viewRay);
        return s;
    }

    s.direct = Shade(s.hit, s.primaryShadow);
    if (s.hit.reflectivity > 0.0001)
    {
        float cosNV = saturate(dot(s.hit.normal, -s.viewRay));
        float oneMinus = 1.0 - cosNV;
        float grazing = oneMinus * oneMinus * oneMinus * oneMinus * oneMinus;
        s.reflectionWeight = min(0.94, s.hit.reflectivity * (0.65 + 0.35 * grazing));
    }
    return s;
}

Bounce Reflection(Surface s)
{
    Bounce result = (Bounce)0;
    float3 dir = normalize(reflect(s.viewRay, s.hit.normal));
    float3 start = s.hit.position + s.hit.normal * RayBias(s.hit.t);
    Hit h = Trace(start, dir);
    if (h.found)
    {
        float shadow;
        result.color = Shade(h, shadow);
        result.witness = float(h.witness);
    }
    else
    {
        result.color = Sky(dir);
    }
    return result;
}

bool SameSurface(Surface a, Surface b)
{
    return a.hit.found && b.hit.found
        && a.reflectionWeight > 0.0 && b.reflectionWeight > 0.0
        && a.hit.witness == b.hit.witness
        && dot(a.hit.normal, b.hit.normal) > 0.995
        && abs(a.hit.reflectivity - b.hit.reflectivity) < 0.01
        && max(abs(a.hit.albedo.r - b.hit.albedo.r), max(abs(a.hit.albedo.g - b.hit.albedo.g), abs(a.hit.albedo.b - b.hit.albedo.b))) < 0.01
        && abs(a.hit.t - b.hit.t) < max(0.004, min(a.hit.t, b.hit.t) * 0.035);
}

void WriteOutput(uint2 pixel, Surface s, bool reflected, Bounce b)
{
    if (DebugMode == 1u)
    {
        Output[pixel] = float4(float(s.hit.witness), reflected ? b.witness : 0.0, s.primaryShadow, 1.0);
        return;
    }
    float3 radiance = reflected ? lerp(s.direct, b.color, s.reflectionWeight) : s.direct;
    Output[pixel] = float4(radiance, 1.0);
}

[numthreads(8, 8, 1)]
void CSMain(uint3 tid : SV_DispatchThreadID)
{
    uint2 pixel = uint2(tid.x * (HalfRays != 0u ? 2u : 1u), tid.y);
    if (pixel.x >= Width || pixel.y >= Height) return;

    Surface a = Primary(pixel);
    Bounce bounce = (Bounce)0;
    bool traceA = a.reflectionWeight > 0.0;
    if (traceA) bounce = Reflection(a);
    WriteOutput(pixel, a, traceA, bounce);

    // Every pixel still has an independent primary ray and shadow query.
    // In half mode at most one reflection is traced per horizontal pair;
    // avoid copying it to unrelated surfaces or across a discontinuity.
    if (HalfRays == 0u || pixel.x + 1u >= Width) return;
    uint2 other = pixel + uint2(1u, 0u);
    Surface b = Primary(other);
    bool reflectB = false;
    if (!traceA && b.reflectionWeight > 0.0)
    {
        bounce = Reflection(b);
        reflectB = true;
    }
    else if (traceA && SameSurface(a, b))
    {
        reflectB = true;
    }
    WriteOutput(other, b, reflectB, bounce);
}
