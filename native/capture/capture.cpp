// SPDX-License-Identifier: MIT
// Opt-in descriptor-only D3D11 trace. No pixel or constant-buffer readback,
// shader replacement, geometry extraction, game memory scans, or online traffic.
#include <windows.h>
#include <reshade.hpp>
#include <algorithm>
#include <atomic>
#include <cwchar>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <utility>
#include <limits>
#include <mutex>
#include <unordered_map>
#include <unordered_set>
#include <vector>

using namespace reshade::api;

extern "C" __declspec(dllexport) const char *NAME = "F4Enhanced Capture";
extern "C" __declspec(dllexport) const char *DESCRIPTION =
    "F10: opt-in Fallout 4 D3D11 texture binding census; does not modify rendering.";

namespace {
constexpr uint32_t kFrames = 20;
constexpr size_t kMaxEventsPerFrame = 192;
constexpr size_t kMaxUniqueResources = kFrames * kMaxEventsPerFrame;

struct Row {
    uint32_t frame, seq, kind, slot, stage, id, width, height, samples, format, view_format;
    // kind: 1=RTV, 2=DSV, 3=SRV, 4=swapchain extent at present.
};

struct Key {
    uint64_t view;
    uint32_t kind, slot, stage;
    bool operator==(const Key &r) const noexcept {
        return view == r.view && kind == r.kind && slot == r.slot && stage == r.stage;
    }
};
struct KeyHash {
    size_t operator()(const Key &k) const noexcept {
        const auto v = k.view ^ (static_cast<uint64_t>(k.kind) << 54)
            ^ (static_cast<uint64_t>(k.slot) << 29) ^ (static_cast<uint64_t>(k.stage) << 11);
        return std::hash<uint64_t>{}(v);
    }
};
struct Trace {
    device *target = nullptr;
    swapchain *chain = nullptr;
    uint32_t frame = 0, seq = 0, dropped = 0;
    bool pressed = false;
    std::unordered_map<uint64_t, uint32_t> ids;
    std::unordered_set<Key, KeyHash> seen;
    std::vector<Row> rows;
};

std::atomic<bool> active{false};
std::mutex guard;
// Never call graphics methods on stored device/swapchain pointers: use the
// live callback instances and compare these identities only.
Trace trace;

bool is_fallout() noexcept {
    wchar_t path[32768]{};
    const DWORD n = GetModuleFileNameW(nullptr, path, static_cast<DWORD>(sizeof(path) / sizeof(*path)));
    if (n == 0 || n >= sizeof(path) / sizeof(*path))
        return false;
    const auto *name = std::wcsrchr(path, L'\\');
    return name != nullptr && _wcsicmp(name + 1, L"Fallout4.exe") == 0;
}

void record(device *dev, resource_view view, uint32_t kind, uint32_t slot, uint32_t stage) {
    if (!view.handle || !active.load(std::memory_order_relaxed) || !dev) return;
    std::lock_guard<std::mutex> lock(guard);
    if (!active.load(std::memory_order_relaxed) || trace.target != dev) return;
    if (trace.seq >= kMaxEventsPerFrame || trace.seen.size() >= 1024) {
        if (trace.dropped != std::numeric_limits<uint32_t>::max()) ++trace.dropped;
        return;
    }
    const Key key{view.handle, kind, slot, stage};
    if (!trace.seen.insert(key).second) return;
    const resource res = dev->get_resource_from_view(view);
    if (!res.handle) return;
    const auto d = dev->get_resource_desc(res);
    if (d.type != resource_type::texture_2d ||
        d.texture.width < 256 || d.texture.height < 144) return;
    if (trace.ids.size() >= kMaxUniqueResources) return;
    const auto id = trace.ids.try_emplace(res.handle, static_cast<uint32_t>(trace.ids.size() + 1)).first->second;
    const auto v = dev->get_resource_view_desc(view);
    trace.rows.push_back({trace.frame, trace.seq++, kind, slot, stage, id, d.texture.width,
        d.texture.height, d.texture.samples, static_cast<uint32_t>(d.texture.format), static_cast<uint32_t>(v.format)});
}

void render_targets(command_list *cmd, uint32_t count, const resource_view *rtvs, resource_view dsv) noexcept {
    if (!active.load(std::memory_order_relaxed) || !cmd) return;
    try {
        auto *dev = cmd->get_device();
        if (rtvs) for (uint32_t i = 0; i < std::min(count, 8u); ++i) record(dev, rtvs[i], 1, i, 0);
        record(dev, dsv, 2, 0, 0);
    } catch (...) { active.store(false, std::memory_order_relaxed); }
}

void srvs(command_list *cmd, shader_stage stages, pipeline_layout, uint32_t,
          const descriptor_table_update &upd) noexcept {
    if (!active.load(std::memory_order_relaxed) || !cmd || !upd.descriptors ||
        upd.type != descriptor_type::texture_shader_resource_view) return;
    const auto bits = static_cast<uint32_t>(stages);
    if (!(bits & (static_cast<uint32_t>(shader_stage::pixel) | static_cast<uint32_t>(shader_stage::compute)))) return;
    try {
        auto *dev = cmd->get_device();
        const auto *views = static_cast<const resource_view *>(upd.descriptors);
        const auto count = std::min(upd.count, 128u);
        for (uint32_t i = 0; i < count; ++i) record(dev, views[i], 3, upd.binding + i, bits);
    } catch (...) { active.store(false, std::memory_order_relaxed); }
}

bool write_capture(const Trace &finished) {
    wchar_t base[32768]{};
    const DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", base, static_cast<DWORD>(sizeof(base) / sizeof(*base)));
    if (n == 0 || n >= sizeof(base) / sizeof(*base)) return false;
    const auto dir = std::filesystem::path(base) / L"F4Enhanced";
    std::filesystem::create_directories(dir);
    const auto out = dir / (L"bindings-" + std::to_wstring(GetCurrentProcessId()) + L"-" +
                        std::to_wstring(GetTickCount64()) + L".csv");
    std::ofstream file(out, std::ios::binary | std::ios::trunc);
    if (!file) return false;
    file << "# f4enhanced-d3d11-bindings-v1; omitted_after_frame_cap=" << finished.dropped << '\n';
    file << "frame,sequence,kind,slot,stage_mask,local_resource_id,width,height,samples,format,view_format\n";
    for (const auto &r : finished.rows)
        file << r.frame << ',' << r.seq << ',' << r.kind << ',' << r.slot << ',' << r.stage << ',' << r.id << ','
             << r.width << ',' << r.height << ',' << r.samples << ',' << r.format << ',' << r.view_format << '\n';
    file.flush();
    return file.good();
}

void on_present(command_queue *, swapchain *chain, const rect *, const rect *, uint32_t, const rect *) noexcept {
    try {
        if (!chain) return;
        auto *dev = chain->get_device();
        if (!dev || dev->get_api() != device_api::d3d11) return;
        const HWND foreground = GetForegroundWindow();
        const HWND hwnd = static_cast<HWND>(chain->get_hwnd());
        if (!hwnd) return;
        const bool pressed = (GetAsyncKeyState(VK_F10) & 0x8000) != 0;
        Trace finished;
        bool started = false, done = false;
        {
            std::lock_guard<std::mutex> lock(guard);
            if (active.load(std::memory_order_relaxed)) {
                if (trace.chain != chain) return;
                const auto back = chain->get_current_back_buffer();
                if (back.handle) {
                    const auto d = dev->get_resource_desc(back);
                    if (d.type == resource_type::texture_2d)
                        trace.rows.push_back({trace.frame, trace.seq, 4, 0, 0, 0, d.texture.width, d.texture.height,
                            d.texture.samples, static_cast<uint32_t>(d.texture.format), 0});
                }
                trace.seen.clear();
                trace.seq = 0;
                done = ++trace.frame >= kFrames;
                if (done) {
                    active.store(false, std::memory_order_relaxed);
                    finished = std::move(trace);
                    trace = Trace{};
                    trace.pressed = pressed;
                }
            } else if (hwnd == foreground) {
                if (pressed && !trace.pressed) {
                    trace = Trace{};
                    trace.target = dev;
                    trace.chain = chain;
                    trace.rows.reserve(kFrames * (kMaxEventsPerFrame + 1));
                    trace.seen.reserve(256);
                    active.store(true, std::memory_order_relaxed);
                    started = true;
                }
                trace.pressed = pressed;
            }
        }
        if (started) reshade::log::message(reshade::log::level::info, "F4Enhanced: collecting 20 frames of texture binding metadata.");
        if (done) {
            if (write_capture(finished))
                reshade::log::message(reshade::log::level::info, "F4Enhanced: trace written to %LOCALAPPDATA%\\F4Enhanced.");
            else
                reshade::log::message(reshade::log::level::warning, "F4Enhanced: local trace write failed.");
        }
    } catch (...) {
        active.store(false, std::memory_order_relaxed);
    }
}

void on_destroy_swapchain(swapchain *chain, bool resize) noexcept {
    if (!active.load(std::memory_order_relaxed)) return;
    try {
        std::lock_guard<std::mutex> lock(guard);
        if (trace.chain == chain) {
            active.store(false, std::memory_order_relaxed);
            trace = Trace{};
            trace.pressed = true;
            if (resize) reshade::log::message(reshade::log::level::warning,
                "F4Enhanced: resize cancelled the trace; press F10 again.");
        }
    } catch (...) { active.store(false, std::memory_order_relaxed); }
}
}

BOOL APIENTRY DllMain(HMODULE mod, DWORD why, LPVOID) {
    if (why == DLL_PROCESS_ATTACH) {
        if (!is_fallout() || !reshade::register_addon(mod)) return FALSE;
        reshade::register_event<reshade::addon_event::bind_render_targets_and_depth_stencil>(render_targets);
        reshade::register_event<reshade::addon_event::push_descriptors>(srvs);
        reshade::register_event<reshade::addon_event::present>(on_present);
        reshade::register_event<reshade::addon_event::destroy_swapchain>(on_destroy_swapchain);
    } else if (why == DLL_PROCESS_DETACH) {
        active.store(false, std::memory_order_relaxed);
        reshade::unregister_addon(mod);
    }
    return TRUE;
}
