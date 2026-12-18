#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <wrl/client.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;
constexpr UINT W = 320, H = 180, Group = 8;
constexpr float Pitch = 0.261799388f, TanHalf = 0.520567051f;
constexpr float Magnitude = 32768.0f;

void hrcheck(HRESULT hr, const char* what) {
    if (FAILED(hr)) {
        char hex[16]{};
        wsprintfA(hex, "%08X", static_cast<unsigned>(hr));
        throw std::runtime_error(std::string(what) + " (HRESULT 0x" + hex + ")");
    }
}
struct Vec { float x, y, z; };
struct Float4 { float x, y, z, w; };
struct TriInfo { Float4 normal, albedo; };
struct Constants {
    UINT width, height, half, debug;
    Vec pos; float tanHalf;
    Vec forward; float pad0;
    Vec right; float pad1;
    Vec up; float pad2;
};
static_assert(sizeof(Vec) == 12 && sizeof(Float4) == 16 && sizeof(TriInfo) == 32);
static_assert(sizeof(Constants) == 80);
static_assert(offsetof(Constants, tanHalf) == 28 && offsetof(Constants, up) == 64);

enum Root : UINT { Tlas, Primitives, Output, Params, RootCount };

struct Mesh {
    std::vector<Vec> vertices;
    std::vector<TriInfo> metadata;
    void tri(Vec a, Vec b, Vec c, Vec n, Float4 color, bool witness) {
        vertices.insert(vertices.end(), {a, b, c});
        metadata.push_back({{n.x, n.y, n.z, witness ? 1.0f : 0.0f}, color});
    }
    void quad(Vec a, Vec b, Vec c, Vec d, Vec n, Float4 color, bool witness = false) {
        tri(a, b, c, n, color, witness); tri(a, c, d, n, color, witness);
    }
    void box(Vec a, Vec b, Float4 color, bool witness = false) {
        const float u=a.x, v=b.x, m=a.y, n=b.y, p=a.z, q=b.z;
        quad({u,m,p},{u,n,p},{v,n,p},{v,m,p},{0,0,-1},color,witness);
        quad({u,m,q},{v,m,q},{v,n,q},{u,n,q},{0,0,1},color,witness);
        quad({u,m,p},{u,m,q},{u,n,q},{u,n,p},{-1,0,0},color,witness);
        quad({v,m,p},{v,n,p},{v,n,q},{v,m,q},{1,0,0},color,witness);
        quad({u,m,p},{v,m,p},{v,m,q},{u,m,q},{0,-1,0},color,witness);
        quad({u,n,p},{u,n,q},{v,n,q},{v,n,p},{0,1,0},color,witness);
    }
};

Constants camera(UINT debug, bool half) {
    return {W, H, half ? 1u : 0u, debug,
        {0,0,0}, TanHalf, {0,-std::sin(Pitch),std::cos(Pitch)}, 0,
        {1,0,0}, 0, {0,std::cos(Pitch),std::sin(Pitch)}, 0};
}
Mesh scene() {
    Mesh m;
    m.quad({-5,-.65f,.2f},{-5,-.65f,10},{5,-.65f,10},{5,-.65f,.2f},
           {0,1,0},{.17f,.24f,.27f,.80f});
    m.box({-.28f,1.10f,3.80f},{.28f,1.60f,4.20f},{.94f,.10f,.04f,0},true);
    m.box({-.95f,-.64f,2.4f},{-.52f,-.13f,2.92f},{.21f,.54f,.80f,.05f});
    m.box({.81f,-.64f,3.24f},{1.32f,.22f,3.73f},{.68f,.53f,.25f,.10f});
    return m;
}
bool outsidePrimaryFrustum() {
    // All witness corners are beyond the top clip plane. Half-spaces are
    // convex, so all triangles within the box lie beyond it too.
    const auto c = camera(0, false);
    for (float y : {1.10f, 1.60f}) for (float z : {3.80f, 4.20f}) {
        const float up = y*c.up.y+z*c.up.z;
        const float fwd = y*c.forward.y+z*c.forward.z;
        if (!(fwd > 0 && up > TanHalf*fwd)) return false;
    }
    return true;
}
std::vector<uint8_t> readBlob(const fs::path& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) throw std::runtime_error("Cannot open compiled shader");
    const auto size = f.tellg();
    if (size <= 4 || size > 16 * 1024 * 1024)
        throw std::runtime_error("Invalid compiled shader length");
    std::vector<uint8_t> result(static_cast<size_t>(size));
    f.seekg(0);
    if (!f.read(reinterpret_cast<char*>(result.data()), static_cast<std::streamsize>(result.size())) ||
        std::memcmp(result.data(), "DXBC", 4) != 0)
        throw std::runtime_error("Shader is not a DXIL/DXBC container");
    return result;
}
struct Hardware {
    ComPtr<ID3D12Device5> device;
    DXGI_ADAPTER_DESC1 desc{};
};
Hardware selectHardware() {
    ComPtr<IDXGIFactory6> factory;
    hrcheck(CreateDXGIFactory2(0, IID_PPV_ARGS(&factory)), "CreateDXGIFactory2");
    for (UINT i = 0; ; ++i) {
        ComPtr<IDXGIAdapter1> adapter;
        const HRESULT get = factory->EnumAdapterByGpuPreference(i, DXGI_GPU_PREFERENCE_HIGH_PERFORMANCE,
                                                              IID_PPV_ARGS(&adapter));
        if (get == DXGI_ERROR_NOT_FOUND) break;
        hrcheck(get, "EnumAdapterByGpuPreference");
        DXGI_ADAPTER_DESC1 desc{};
        hrcheck(adapter->GetDesc1(&desc), "GetDesc1");
        if (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) continue;
        ComPtr<ID3D12Device5> dev;
        if (FAILED(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_12_0, IID_PPV_ARGS(&dev)))) continue;
        D3D12_FEATURE_DATA_D3D12_OPTIONS5 options{};
        D3D12_FEATURE_DATA_SHADER_MODEL model{D3D_SHADER_MODEL_6_5};
        if (FAILED(dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS5, &options, sizeof(options))) ||
            options.RaytracingTier < D3D12_RAYTRACING_TIER_1_1 ||
            FAILED(dev->CheckFeatureSupport(D3D12_FEATURE_SHADER_MODEL, &model, sizeof(model))) ||
            model.HighestShaderModel < D3D_SHADER_MODEL_6_5) continue;
        return {dev, desc};
    }
    return {};
}
D3D12_RESOURCE_DESC bufferDesc(UINT64 bytes, D3D12_RESOURCE_FLAGS flags) {
    D3D12_RESOURCE_DESC d{};
    d.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    d.Width = std::max<UINT64>(bytes, 256);
    d.Height = 1; d.DepthOrArraySize = 1; d.MipLevels = 1;
    d.SampleDesc.Count = 1; d.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR; d.Flags = flags;
    return d;
}
ComPtr<ID3D12Resource> resource(ID3D12Device5* dev, D3D12_RESOURCE_DESC d,
                               D3D12_HEAP_TYPE type, D3D12_RESOURCE_STATES state) {
    D3D12_HEAP_PROPERTIES heap{};
    heap.Type = type; heap.CreationNodeMask = 1; heap.VisibleNodeMask = 1;
    ComPtr<ID3D12Resource> out;
    hrcheck(dev->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &d, state, nullptr,
                                         IID_PPV_ARGS(&out)), "CreateCommittedResource");
    return out;
}
ComPtr<ID3D12Resource> buf(ID3D12Device5* dev, UINT64 bytes, D3D12_HEAP_TYPE type,
                          D3D12_RESOURCE_STATES state, D3D12_RESOURCE_FLAGS flags = D3D12_RESOURCE_FLAG_NONE) {
    return resource(dev, bufferDesc(bytes, flags), type, state);
}
ComPtr<ID3D12Resource> upload(ID3D12Device5* dev, const void* src, size_t size) {
    auto out = buf(dev, size, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    void* dst = nullptr;
    D3D12_RANGE noRead{0,0};
    hrcheck(out->Map(0, &noRead, &dst), "Map upload");
    std::memcpy(dst, src, size);
    D3D12_RANGE bytes{0,size};
    out->Unmap(0,&bytes);
    return out;
}
void uavBarrier(ID3D12GraphicsCommandList4* cmd, ID3D12Resource* resourcePtr) {
    D3D12_RESOURCE_BARRIER b{};
    b.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV; b.UAV.pResource = resourcePtr;
    cmd->ResourceBarrier(1,&b);
}
void transition(ID3D12GraphicsCommandList4* cmd, ID3D12Resource* ptr,
                D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after) {
    D3D12_RESOURCE_BARRIER b{};
    b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    b.Transition.pResource=ptr; b.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    b.Transition.StateBefore=before; b.Transition.StateAfter=after;
    cmd->ResourceBarrier(1,&b);
}
struct AS { ComPtr<ID3D12Resource> result, scratch; };
AS acceleration(ID3D12Device5* dev, ID3D12GraphicsCommandList4* list,
                const D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS& in) {
    D3D12_RAYTRACING_ACCELERATION_STRUCTURE_PREBUILD_INFO sizes{};
    dev->GetRaytracingAccelerationStructurePrebuildInfo(&in,&sizes);
    if (sizes.ResultDataMaxSizeInBytes == 0 || sizes.ScratchDataSizeInBytes == 0)
        throw std::runtime_error("Acceleration-structure build not available");
    AS result;
    result.result = buf(dev,sizes.ResultDataMaxSizeInBytes,D3D12_HEAP_TYPE_DEFAULT,
                        D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    result.scratch = buf(dev,sizes.ScratchDataSizeInBytes,D3D12_HEAP_TYPE_DEFAULT,
                         D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_DESC build{};
    build.Inputs = in;
    build.DestAccelerationStructureData = result.result->GetGPUVirtualAddress();
    build.ScratchAccelerationStructureData = result.scratch->GetGPUVirtualAddress();
    list->BuildRaytracingAccelerationStructure(&build,0,nullptr);
    uavBarrier(list,result.result.Get());
    return result;
}
ComPtr<ID3D12RootSignature> makeRoot(ID3D12Device5* dev) {
    D3D12_DESCRIPTOR_RANGE u{};
    u.RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_UAV;
    u.NumDescriptors = 1;
    std::array<D3D12_ROOT_PARAMETER,RootCount> p{};
    p[Tlas].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV;
    p[Tlas].Descriptor.ShaderRegister = 0;
    p[Primitives].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV;
    p[Primitives].Descriptor.ShaderRegister = 1;
    p[Output].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
    p[Output].DescriptorTable.NumDescriptorRanges = 1;
    p[Output].DescriptorTable.pDescriptorRanges = &u;
    p[Params].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
    p[Params].Descriptor.ShaderRegister = 0;
    D3D12_ROOT_SIGNATURE_DESC d{};
    d.NumParameters = static_cast<UINT>(p.size()); d.pParameters = p.data();
    ComPtr<ID3DBlob> blob,error;
    const auto hr=D3D12SerializeRootSignature(&d,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error);
    if (FAILED(hr) && error) std::cerr << static_cast<const char*>(error->GetBufferPointer()) << "\n";
    hrcheck(hr,"D3D12SerializeRootSignature");
    ComPtr<ID3D12RootSignature> root;
    hrcheck(dev->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&root)),
            "CreateRootSignature");
    return root;
}
struct Frame {
    ComPtr<ID3D12Resource> texture, readback, constants;
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT layout{};
    UINT64 total = 0;
    bool half = false;
};
Frame frame(ID3D12Device5* dev, UINT debug, bool half) {
    Frame f;
    f.half=half;
    D3D12_RESOURCE_DESC d{};
    d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D; d.Width=W; d.Height=H;
    d.DepthOrArraySize=1; d.MipLevels=1; d.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;
    d.SampleDesc.Count=1; d.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;
    d.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    f.texture=resource(dev,d,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    dev->GetCopyableFootprints(&d,0,1,0,&f.layout,nullptr,nullptr,&f.total);
    f.readback=buf(dev,f.total,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    auto c=camera(debug,half);
    f.constants=upload(dev,&c,sizeof(c));
    return f;
}
uint8_t channel(float linear,bool gammaCorrect) {
    if (!std::isfinite(linear)) return 0;
    const float v=std::clamp(linear,0.0f,1.0f);
    const float out=gammaCorrect?std::pow(v,1.0f/2.2f):v;
    return static_cast<uint8_t>(std::lround(out*255.0f));
}
struct Stats { size_t direct, reflected, shadows; bool finite; };
Stats save(const Frame& f,const fs::path& path,bool debug) {
    std::ofstream file(path,std::ios::binary);
    if (!file) throw std::runtime_error("Cannot create PPM output");
    file<<"P6\n"<<W<<" "<<H<<"\n255\n";
    void* raw=nullptr;
    D3D12_RANGE read{0,static_cast<SIZE_T>(f.total)};
    hrcheck(f.readback->Map(0,&read,&raw),"Map readback");
    Stats s{0,0,0,true};
    for (UINT y=0;y<H;++y) {
        const auto* row=static_cast<const std::byte*>(raw)+f.layout.Offset+y*f.layout.Footprint.RowPitch;
        for (UINT x=0;x<W;++x) {
            Float4 px{};
            std::memcpy(&px,row+x*sizeof(px),sizeof(px));
            s.finite &= std::isfinite(px.x)&&std::isfinite(px.y)&&std::isfinite(px.z)&&std::isfinite(px.w)&&
                        std::abs(px.x)<Magnitude&&std::abs(px.y)<Magnitude&&std::abs(px.z)<Magnitude;
            if (debug) {
                s.direct+=px.x>.5f; s.reflected+=px.y>.5f; s.shadows+=px.z>.5f;
            }
            const char rgb[]{static_cast<char>(channel(px.x,!debug)),static_cast<char>(channel(px.y,!debug)),
                             static_cast<char>(channel(px.z,!debug))};
            file.write(rgb,sizeof(rgb));
        }
    }
    D3D12_RANGE noWrite{0,0};
    f.readback->Unmap(0,&noWrite);
    if (!file) throw std::runtime_error("Could not write complete PPM output");
    return s;
}
struct Event {
    HANDLE value = CreateEventW(nullptr,FALSE,FALSE,nullptr);
    ~Event(){if(value) CloseHandle(value);}
};

int test(const fs::path& shader,const fs::path& output) {
    if (!outsidePrimaryFrustum()) throw std::runtime_error("CPU frustum witness failed");
    const auto hw=selectHardware();
    if (!hw.device) {
        std::cout<<"SKIP: no hardware D3D12 adapter exposes DXR tier 1.1 and SM 6.5\n";
        return 77;
    }
    const auto dxil=readBlob(shader);
    fs::create_directories(output);
    auto* dev=hw.device.Get();
    D3D12_FORMAT_SUPPORT2 required=D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE;
    D3D12_FEATURE_DATA_FORMAT_SUPPORT format{DXGI_FORMAT_R32G32B32A32_FLOAT,
                                           D3D12_FORMAT_SUPPORT1_NONE,D3D12_FORMAT_SUPPORT2_NONE};
    hrcheck(dev->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&format,sizeof(format)),"Float UAV format query");
    if ((format.Support2 & required) != required)
        throw std::runtime_error("Adapter does not support R32G32B32A32_FLOAT UAV stores");
    D3D12_COMMAND_QUEUE_DESC qd{};
    qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> queue;
    hrcheck(dev->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)),"CreateCommandQueue");
    ComPtr<ID3D12CommandAllocator> alloc;
    hrcheck(dev->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&alloc)),"CreateCommandAllocator");
    ComPtr<ID3D12GraphicsCommandList4> cmd;
    hrcheck(dev->CreateCommandList(0,qd.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&cmd)),"CreateCommandList4");
    ComPtr<ID3D12Fence> fence;
    hrcheck(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"CreateFence");
    Event event;
    if (!event.value) throw std::runtime_error("CreateEvent failed");

    auto mesh=scene();
    auto vertices=upload(dev,mesh.vertices.data(),mesh.vertices.size()*sizeof(Vec));
    auto metadata=upload(dev,mesh.metadata.data(),mesh.metadata.size()*sizeof(TriInfo));
    D3D12_RAYTRACING_GEOMETRY_DESC geo{};
    geo.Type=D3D12_RAYTRACING_GEOMETRY_TYPE_TRIANGLES; geo.Flags=D3D12_RAYTRACING_GEOMETRY_FLAG_OPAQUE;
    geo.Triangles.IndexFormat=DXGI_FORMAT_UNKNOWN; geo.Triangles.VertexFormat=DXGI_FORMAT_R32G32B32_FLOAT;
    geo.Triangles.VertexCount=static_cast<UINT>(mesh.vertices.size());
    geo.Triangles.VertexBuffer.StartAddress=vertices->GetGPUVirtualAddress();
    geo.Triangles.VertexBuffer.StrideInBytes=sizeof(Vec);
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS bi{};
    bi.Type=D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL;
    bi.Flags=D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE;
    bi.DescsLayout=D3D12_ELEMENTS_LAYOUT_ARRAY; bi.NumDescs=1; bi.pGeometryDescs=&geo;
    auto blas=acceleration(dev,cmd.Get(),bi);
    D3D12_RAYTRACING_INSTANCE_DESC inst{};
    inst.Transform[0][0]=inst.Transform[1][1]=inst.Transform[2][2]=1.0f;
    inst.InstanceMask=0xff;
    inst.AccelerationStructure=blas.result->GetGPUVirtualAddress();
    auto instances=upload(dev,&inst,sizeof(inst));
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS ti{};
    ti.Type=D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL;
    ti.Flags=D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE;
    ti.DescsLayout=D3D12_ELEMENTS_LAYOUT_ARRAY; ti.NumDescs=1;
    ti.InstanceDescs=instances->GetGPUVirtualAddress();
    auto tlas=acceleration(dev,cmd.Get(),ti);

    auto root=makeRoot(dev);
    D3D12_COMPUTE_PIPELINE_STATE_DESC pipeline{};
    pipeline.pRootSignature=root.Get();
    pipeline.CS={dxil.data(),dxil.size()};
    ComPtr<ID3D12PipelineState> pso;
    hrcheck(dev->CreateComputePipelineState(&pipeline,IID_PPV_ARGS(&pso)),"Create RayQuery pipeline");

    std::array<Frame,3> frames{frame(dev,0,false),frame(dev,0,true),frame(dev,1,false)};
    D3D12_DESCRIPTOR_HEAP_DESC hd{};
    hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
    hd.NumDescriptors=static_cast<UINT>(frames.size()); hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
    ComPtr<ID3D12DescriptorHeap> heap;
    hrcheck(dev->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)),"Create UAV heap");
    const UINT increment=dev->GetDescriptorHandleIncrementSize(hd.Type);
    auto cpu=heap->GetCPUDescriptorHandleForHeapStart();
    auto gpu=heap->GetGPUDescriptorHandleForHeapStart();
    D3D12_UNORDERED_ACCESS_VIEW_DESC view{};
    view.Format=DXGI_FORMAT_R32G32B32A32_FLOAT; view.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;
    for (const auto& f:frames) {
        dev->CreateUnorderedAccessView(f.texture.Get(),nullptr,&view,cpu);
        cpu.ptr+=increment;
    }
    UINT64 frequency=0;
    const bool timestamps=SUCCEEDED(queue->GetTimestampFrequency(&frequency))&&frequency>0;
    ComPtr<ID3D12QueryHeap> queries;
    ComPtr<ID3D12Resource> times;
    if (timestamps) {
        D3D12_QUERY_HEAP_DESC d{};
        d.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP; d.Count=static_cast<UINT>(frames.size()*2);
        hrcheck(dev->CreateQueryHeap(&d,IID_PPV_ARGS(&queries)),"Create timestamp query heap");
        times=buf(dev,sizeof(UINT64)*d.Count,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    }
    ID3D12DescriptorHeap* descriptorHeaps[]{heap.Get()};
    cmd->SetDescriptorHeaps(1,descriptorHeaps);
    cmd->SetComputeRootSignature(root.Get());
    cmd->SetPipelineState(pso.Get());
    cmd->SetComputeRootShaderResourceView(Tlas,tlas.result->GetGPUVirtualAddress());
    cmd->SetComputeRootShaderResourceView(Primitives,metadata->GetGPUVirtualAddress());
    for (UINT i=0;i<frames.size();++i) {
        const auto& f=frames[i];
        cmd->SetComputeRootDescriptorTable(Output,gpu);
        cmd->SetComputeRootConstantBufferView(Params,f.constants->GetGPUVirtualAddress());
        if (timestamps) cmd->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,i*2);
        const UINT logicalWidth=f.half?(W+1)/2:W;
        cmd->Dispatch((logicalWidth+Group-1)/Group,(H+Group-1)/Group,1);
        if (timestamps) cmd->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,i*2+1);
        transition(cmd.Get(),f.texture.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
        D3D12_TEXTURE_COPY_LOCATION src{}, dst{};
        src.pResource=f.texture.Get(); src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dst.pResource=f.readback.Get(); dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        dst.PlacedFootprint=f.layout;
        cmd->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
        gpu.ptr+=increment;
    }
    if (timestamps) cmd->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,
                                          static_cast<UINT>(frames.size()*2),times.Get(),0);
    hrcheck(cmd->Close(),"Close DXR command list");
    ID3D12CommandList* batch[]{cmd.Get()};
    queue->ExecuteCommandLists(1,batch);
    hrcheck(queue->Signal(fence.Get(),1),"Signal DXR test fence");
    hrcheck(fence->SetEventOnCompletion(1,event.value),"SetEventOnCompletion");
    const auto wait=WaitForSingleObject(event.value,30'000);
    if (wait != WAIT_OBJECT_0) {
        hrcheck(dev->GetDeviceRemovedReason(),"DXR device lost");
        throw std::runtime_error("GPU completion not observed within 30 seconds");
    }
    hrcheck(dev->GetDeviceRemovedReason(),"DXR device lost");

    const auto full=save(frames[0],output/"beauty-full.ppm",false);
    const auto half=save(frames[1],output/"beauty-half.ppm",false);
    const auto witness=save(frames[2],output/"witness.ppm",true);
    std::array<double,3> duration{};
    bool timerValid=timestamps;
    if (timestamps) {
        void* raw=nullptr;
        std::array<UINT64,6> values{};
        D3D12_RANGE read{0,sizeof(values)};
        hrcheck(times->Map(0,&read,&raw),"Read GPU timestamps");
        std::memcpy(values.data(),raw,sizeof(values));
        D3D12_RANGE notWritten{0,0};
        times->Unmap(0,&notWritten);
        for (size_t i=0;i<duration.size();++i) {
            if (values[2*i+1]<values[2*i]) timerValid=false;
            else duration[i]=1000.0*static_cast<double>(values[2*i+1]-values[2*i])/static_cast<double>(frequency);
        }
    }
    const bool pass=full.finite&&half.finite&&witness.finite&&witness.direct==0&&witness.reflected>0;
    std::ofstream report(output/"report.json");
    if (!report) throw std::runtime_error("Cannot create report.json");
    report<<"{\n  \"test\": \"standalone-dxr-inline-witness\",\n  \"result\": \""<<(pass?"pass":"fail")
          <<"\",\n  \"vendor_id\": "<<hw.desc.VendorId<<",\n  \"device_id\": "<<hw.desc.DeviceId
          <<",\n  \"width\": "<<W<<",\n  \"height\": "<<H<<",\n  \"triangles\": "<<mesh.metadata.size()
          <<",\n  \"direct_witness_pixels\": "<<witness.direct
          <<",\n  \"reflected_witness_pixels\": "<<witness.reflected
          <<",\n  \"primary_shadow_pixels\": "<<witness.shadows<<",\n  \"dispatch_gpu_ms\": ";
    if (timerValid) report<<"{\"full\": "<<duration[0]<<", \"half\": "<<duration[1]<<", \"debug\": "<<duration[2]<<"}";
    else report<<"null";
    report<<"\n}\n";
    if (!report) throw std::runtime_error("Could not write complete report.json");
    std::cout<<(pass?"PASS":"FAIL")<<": direct witness "<<witness.direct<<", reflected witness "<<witness.reflected
             <<", shadowed "<<witness.shadows<<" (standalone scene)\n";
    return pass?0:1;
}

int wmain(int argc,wchar_t**argv) {
    if (argc != 3) {
        std::wcerr<<L"Usage: F4DxrSmoke.exe <F4InlineRT.dxil> <output-directory>\n";
        return 2;
    }
    try {return test(argv[1],argv[2]);}
    catch (const std::exception& ex) {
        std::cerr<<"FAIL: "<<ex.what()<<"\n";
        return 1;
    }
}
