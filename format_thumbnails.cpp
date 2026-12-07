// File icons use format artwork. Legacy thumbnail bindings delegate previews to Windows.
#define NOMINMAX
#include <windows.h>
#include <thumbcache.h>
#include <propsys.h>
#include <shlobj.h>
#include <string_view>
#include <string>
#include <new>
#include <wincodec.h>
#include <wrl.h>
#include <algorithm>
#include <atomic>

using namespace Microsoft::WRL;
using Classic = RuntimeClassFlags<ClassicCom>;
static HMODULE module;
static std::atomic<long> objects{0};

// Shared ProgIDs (old installs and Open With) need the actual file's format.
constexpr UINT sharedResource = 100;
static UINT fileResource(const wchar_t* path) {
    if (!path) return 0;
    const wchar_t* ext = wcsrchr(path, L'.');
    if (!ext) return 0;
    const struct { const wchar_t* suffix; UINT resource; } formats[] = {
        {L".bmp",101}, {L".gif",102}, {L".jpg",103}, {L".jpeg",103}, {L".jfif",103},
        {L".png",104}, {L".svg",105}, {L".webp",106}
    };
    for (const auto& format : formats)
        if (_wcsicmp(ext, format.suffix) == 0) return format.resource;
    return 0;
}

static UINT streamResource(IStream* stream) {
    STATSTG stat{};
    if (SUCCEEDED(stream->Stat(&stat, STATFLAG_DEFAULT))) {
        UINT id = fileResource(stat.pwcsName);
        CoTaskMemFree(stat.pwcsName);
        if (id) return id;
    }
    // Isolated thumbnail hosts can provide unnamed streams. Inspect a bounded header.
    LARGE_INTEGER zero{};
    ULARGE_INTEGER saved{};
    if (FAILED(stream->Seek(zero, STREAM_SEEK_CUR, &saved)) ||
        FAILED(stream->Seek(zero, STREAM_SEEK_SET, nullptr))) return 0;
    char data[4096];
    ULONG size = 0;
    HRESULT hr = stream->Read(data, sizeof(data), &size);
    LARGE_INTEGER restore{};
    restore.QuadPart = saved.QuadPart;
    stream->Seek(restore, STREAM_SEEK_SET, nullptr);
    if (FAILED(hr)) return 0;
    std::string_view head(data, size);
    if (head.substr(0,2) == "BM") return 101;
    if (head.substr(0,6) == "GIF87a" || head.substr(0,6) == "GIF89a") return 102;
    if (head.substr(0,3) == "\xff\xd8\xff") return 103;
    if (head.substr(0,8) == "\x89PNG\r\n\x1a\n") return 104;
    if (head.size() >= 12 && head.substr(0,4) == "RIFF" && head.substr(8,4) == "WEBP") return 106;
    if (head.find("<svg") != head.npos || head.find(std::string_view("<\0s\0v\0g\0",8)) != head.npos ||
        head.find(std::string_view("\0<\0s\0v\0g",8)) != head.npos) return 105;
    return 0;
}

class Thumbnail final : public RuntimeClass<Classic, IInitializeWithStream, IThumbnailProvider, IPersistFile, IExtractIconW> {
    UINT resource;
    bool initialized = false;
    ComPtr<IStream> source;
    std::wstring filename;
public:
    explicit Thumbnail(UINT id) : resource(id) { ++objects; }
    ~Thumbnail() { --objects; }
    STDMETHODIMP Initialize(IStream* stream, DWORD) override {
        if (!stream) return E_POINTER;
        if (initialized) return HRESULT_FROM_WIN32(ERROR_ALREADY_INITIALIZED);
        if (resource == sharedResource) {
            UINT detected = streamResource(stream);
            if (detected) resource = detected;
        }
        source = stream;
        initialized = true;
        return S_OK;
    }
    STDMETHODIMP Load(LPCOLESTR path, DWORD) override {
        if (!path) return E_POINTER;
        if (initialized) return HRESULT_FROM_WIN32(ERROR_ALREADY_INITIALIZED);
        try { filename = path; } catch (const std::bad_alloc&) { return E_OUTOFMEMORY; }
        UINT detected = fileResource(path);
        if (resource == sharedResource && detected) resource = detected;
        initialized = true;
        return S_OK;
    }
    STDMETHODIMP GetClassID(CLSID*) override { return E_NOTIMPL; }
    STDMETHODIMP IsDirty() override { return S_FALSE; }
    STDMETHODIMP Save(LPCOLESTR, BOOL) override { return E_NOTIMPL; }
    STDMETHODIMP SaveCompleted(LPCOLESTR) override { return E_NOTIMPL; }
    STDMETHODIMP GetCurFile(LPOLESTR*) override { return E_NOTIMPL; }

    STDMETHODIMP GetIconLocation(UINT, LPWSTR path, UINT count, int* index, UINT* flags) override {
        if (!path || !index || !flags) return E_POINTER;
        if (!initialized) return CO_E_NOTINITIALIZED;
        DWORD length = GetModuleFileNameW(module, path, count);
        if (!length || length >= count) return HRESULT_FROM_WIN32(ERROR_INSUFFICIENT_BUFFER);
        *index = -static_cast<int>(resource);
        *flags = GIL_PERINSTANCE;
        return S_OK;
    }
    STDMETHODIMP Extract(LPCWSTR, UINT, HICON*, HICON*, UINT) override {
        // Explorer can extract and cache the returned DLL resource directly.
        return S_FALSE;
    }
    STDMETHODIMP GetThumbnail(UINT cx, HBITMAP* bitmap, WTS_ALPHATYPE* alpha) override {
        if (!bitmap || !alpha) return E_POINTER;
        *bitmap = nullptr;
        *alpha = WTSAT_UNKNOWN;
        if (!initialized) return CO_E_NOTINITIALIZED;
        if (!cx) return E_INVALIDARG;
        // Old registrations may still be cached. Pass the original image to the Windows Photo
        // Thumbnail Provider directly without asking the shell to resolve this association again.
        static constexpr CLSID photoProvider{0xc7657c4a,0x9f68,0x40fa,{0xa4,0xdf,0x96,0xbc,0x08,0xeb,0x35,0x51}};
        ComPtr<IThumbnailProvider> provider;
        HRESULT hr = CoCreateInstance(photoProvider, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&provider));
        if (FAILED(hr)) return hr;
        if (source) {
            ComPtr<IInitializeWithStream> init;
            hr = provider.As(&init);
            if (SUCCEEDED(hr)) hr = init->Initialize(source.Get(), STGM_READ);
        } else {
            ComPtr<IInitializeWithFile> init;
            hr = provider.As(&init);
            if (SUCCEEDED(hr)) hr = init->Initialize(filename.c_str(), STGM_READ);
        }
        return SUCCEEDED(hr) ? provider->GetThumbnail(cx, bitmap, alpha) : hr;
    }
};

class Factory final : public RuntimeClass<Classic, IClassFactory> {
    UINT resource;
public:
    explicit Factory(UINT id) : resource(id) { ++objects; }
    ~Factory() { --objects; }
    STDMETHODIMP CreateInstance(IUnknown* outer, REFIID iid, void** out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        if (outer) return CLASS_E_NOAGGREGATION;
        auto thumbnail = Make<Thumbnail>(resource);
        return thumbnail ? thumbnail.CopyTo(iid, out) : E_OUTOFMEMORY;
    }
    STDMETHODIMP LockServer(BOOL lock) override {
        objects += lock ? 1 : -1;
        return S_OK;
    }
};

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) module = instance;
    return TRUE;
}
STDAPI DllGetClassObject(REFCLSID clsid, REFIID iid, void** out) {
    if (!out) return E_POINTER;
    *out = nullptr;
    // The last CLSID byte is the icon and PNG resource ID generated from format_art.py.
    CLSID expected{0x73b4e3d6,0x8307,0x418d,{0xbb,0x81,0xae,0x2e,0xdb,0x76,0,clsid.Data4[7]}};
    if (clsid != expected || !FindResourceW(module, MAKEINTRESOURCEW(clsid.Data4[7]), MAKEINTRESOURCEW(14)))
        return CLASS_E_CLASSNOTAVAILABLE;
    auto factory = Make<Factory>(clsid.Data4[7]);
    return factory ? factory.CopyTo(iid, out) : E_OUTOFMEMORY;
}
STDAPI DllCanUnloadNow() {
    return objects == 0 ? S_OK : S_FALSE;
}
