// Open 32-bit DirectShow camera filters and stream top-down BGR frames to the x64 recorder.
#define NOMINMAX
#include <windows.h>
#include <dshow.h>
#include <wrl/client.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
using Microsoft::WRL::ComPtr;
using namespace std::chrono;

// Windows still supplies Sample Grabber; current SDKs omit its old qedit.h declaration.
struct __declspec(uuid("6B652FFF-11FE-4FCE-92AD-0266B5D7C78F")) Grabber : IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SetOneShot(BOOL)=0;
    virtual HRESULT STDMETHODCALLTYPE SetMediaType(const AM_MEDIA_TYPE*)=0;
    virtual HRESULT STDMETHODCALLTYPE GetConnectedMediaType(AM_MEDIA_TYPE*)=0;
    virtual HRESULT STDMETHODCALLTYPE SetBufferSamples(BOOL)=0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentBuffer(long*,long*)=0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentSample(IMediaSample**)=0;
    virtual HRESULT STDMETHODCALLTYPE SetCallback(IUnknown*,long)=0;
};
const CLSID grabberClass={0xc1f400a0,0x3f08,0x11d3,{0x9f,0x0b,0,0x60,0x08,0x03,0x9e,0x37}};
const CLSID nullRenderer={0xc1f400a4,0x3f08,0x11d3,{0x9f,0x0b,0,0x60,0x08,0x03,0x9e,0x37}};

struct __declspec(uuid("0579154A-2B53-4994-B0D0-E773148EFF85")) GrabberCallback : IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SampleCB(double,IMediaSample*)=0;
    virtual HRESULT STDMETHODCALLTYPE BufferCB(double,BYTE*,long)=0;
};

class Frames final : public GrabberCallback {
    volatile LONG refs=1;
    std::mutex lock;
    std::vector<BYTE> latest;
    long w,h,stride;
    bool bottomUp;
public:
    Frames(long width,long height,bool flip):w(width),h(height),stride((width*3+3)&~3),bottomUp(flip) {}
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id,void** out) override {
        if (!out) return E_POINTER;
        *out=nullptr;
        if (id!=IID_IUnknown && id!=__uuidof(GrabberCallback)) return E_NOINTERFACE;
        *out=static_cast<GrabberCallback*>(this); AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&refs); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG count=InterlockedDecrement(&refs); if (!count) delete this; return count;
    }
    HRESULT STDMETHODCALLTYPE SampleCB(double,IMediaSample*) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE BufferCB(double,BYTE* bytes,long size) override {
        if (!bytes || size<stride*h) return S_OK;
        std::lock_guard<std::mutex> guard(lock);
        try { latest.resize(size_t(w)*3*h); } catch (...) { return E_OUTOFMEMORY; }
        for (long y=0;y<h;++y)
            memcpy(latest.data()+size_t(y)*w*3,bytes+size_t(bottomUp?h-1-y:y)*stride,w*3);
        return S_OK;
    }
    bool take(std::vector<BYTE>& dest) {
        std::lock_guard<std::mutex> guard(lock);
        if (latest.empty()) return false;
        dest.swap(latest); latest.clear(); return true;
    }
};

void check(HRESULT result,const char* operation) {
    if (FAILED(result)) {
        fprintf(stderr,"%s: HRESULT 0x%08lX\n",operation,(unsigned long)result);
        throw result;
    }
}

std::string utf8(const std::wstring& s) {
    int len=WideCharToMultiByte(CP_UTF8,0,s.data(),int(s.size()),nullptr,0,nullptr,nullptr);
    std::string out(len,0);
    WideCharToMultiByte(CP_UTF8,0,s.data(),int(s.size()),out.data(),len,nullptr,nullptr);
    return out;
}

ComPtr<IMoniker> find_device(const wchar_t* wanted) {
    ComPtr<ICreateDevEnum> devices;
    check(CoCreateInstance(CLSID_SystemDeviceEnum,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&devices)),"SystemDeviceEnum");
    ComPtr<IEnumMoniker> list;
    check(devices->CreateClassEnumerator(CLSID_VideoInputDeviceCategory,&list,0),"VideoInputDeviceCategory");
    ComPtr<IMoniker> item;
    while (list && list->Next(1,item.ReleaseAndGetAddressOf(),nullptr)==S_OK) {
        ComPtr<IBindCtx> ctx;
        check(CreateBindCtx(0,&ctx),"CreateBindCtx");
        LPOLESTR display=nullptr;
        if (FAILED(item->GetDisplayName(ctx.Get(),nullptr,&display))) continue;
        std::wstring id(display);
        CoTaskMemFree(display);
        // Match FFmpeg's DirectShow alternative name without losing the original moniker.
        std::replace(id.begin(),id.end(),L':',L'_');
        if (wanted) {
            if (!_wcsicmp(wanted,id.c_str())) return item;
        } else {
            ComPtr<IPropertyBag> bag;
            VARIANT value;
            VariantInit(&value);
            if (SUCCEEDED(item->BindToStorage(ctx.Get(),nullptr,IID_PPV_ARGS(&bag))) &&
                SUCCEEDED(bag->Read(L"FriendlyName",&value,nullptr)) && value.vt==VT_BSTR) {
                printf("%s\t%s\n",utf8(id).c_str(),utf8(value.bstrVal).c_str());
            }
            VariantClear(&value);
        }
    }
    return {};
}

struct Graph {
    ComPtr<IGraphBuilder> graph;
    ComPtr<IMediaControl> control;
    ComPtr<Grabber> grab;
    long width=0,height=0;
    ComPtr<Frames> frames;
    std::vector<BYTE> sample;

    Graph() {
        check(CoCreateInstance(CLSID_FilterGraph,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&graph)),"FilterGraph");
    }
    void connect(IBaseFilter* source,const GUID* pin) {
        ComPtr<IBaseFilter> sampler,sink;
        ComPtr<ICaptureGraphBuilder2> builder;
        check(CoCreateInstance(CLSID_CaptureGraphBuilder2,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&builder)),"CaptureGraphBuilder2");
        check(builder->SetFiltergraph(graph.Get()),"SetFiltergraph");
        check(CoCreateInstance(grabberClass,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&sampler)),"SampleGrabber");
        check(CoCreateInstance(nullRenderer,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&sink)),"NullRenderer");
        check(graph->AddFilter(sampler.Get(),L"Sample Grabber"),"Add Sample Grabber");
        check(graph->AddFilter(sink.Get(),L"Null Renderer"),"Add Null Renderer");
        check(sampler.As(&grab),"ISampleGrabber");
        AM_MEDIA_TYPE rgb{};
        rgb.majortype=MEDIATYPE_Video;
        rgb.subtype=MEDIASUBTYPE_RGB24;
        rgb.formattype=FORMAT_VideoInfo;
        check(grab->SetMediaType(&rgb),"RGB24");
        check(builder->RenderStream(pin,&MEDIATYPE_Video,source,sampler.Get(),sink.Get()),"RenderStream");
        AM_MEDIA_TYPE format{};
        check(grab->GetConnectedMediaType(&format),"Connected format");
        BITMAPINFOHEADER bitmap{};
        if (format.formattype==FORMAT_VideoInfo && format.cbFormat>=sizeof(VIDEOINFOHEADER))
            bitmap=reinterpret_cast<VIDEOINFOHEADER*>(format.pbFormat)->bmiHeader;
        CoTaskMemFree(format.pbFormat);
        if (format.pUnk) format.pUnk->Release();
        check(bitmap.biWidth>0 && bitmap.biWidth<=16384 && bitmap.biHeight!=0 &&
              bitmap.biHeight>=-16384 && bitmap.biHeight<=16384 && bitmap.biBitCount==24 &&
              (long long)bitmap.biWidth*abs(bitmap.biHeight)<=32000000 ? S_OK:E_INVALIDARG,"Frame dimensions");
        width=bitmap.biWidth;
        height=abs(bitmap.biHeight);
        frames.Attach(new Frames(width,height,bitmap.biHeight>0));
        check(grab->SetCallback(frames.Get(),1),"SetCallback");
        check(graph.As(&control),"IMediaControl");
    }
    ~Graph() { if (control) control->Stop(); if (grab) grab->SetCallback(nullptr,1); }
};

int stream(Graph& graph,const wchar_t* pipeName,int fps,bool& announced) {
    check(graph.control->Run(),"Run");
    auto until=steady_clock::now()+seconds(3);
    while (!graph.frames->take(graph.sample)) {
        if (steady_clock::now()>until) check(VFW_E_TIMEOUT,"First camera frame");
        Sleep(20);
    }
    HANDLE pipe=CreateNamedPipeW(pipeName,PIPE_ACCESS_OUTBOUND|FILE_FLAG_FIRST_PIPE_INSTANCE,
                                 PIPE_TYPE_BYTE|PIPE_WAIT|PIPE_REJECT_REMOTE_CLIENTS,1,1<<20,0,0,nullptr);
    check(pipe!=INVALID_HANDLE_VALUE?S_OK:HRESULT_FROM_WIN32(GetLastError()),"Camera pipe");
    printf("READY %ld %ld\n",graph.width,graph.height);
    fflush(stdout);
    announced=true;
    bool connected=ConnectNamedPipe(pipe,nullptr) || GetLastError()==ERROR_PIPE_CONNECTED;
    auto next=steady_clock::now();
    auto lastFrame=next;
    const auto period=microseconds(1000000/fps);
    while (connected) {
        DWORD count=0;
        if (!WriteFile(pipe,graph.sample.data(),DWORD(graph.sample.size()),&count,nullptr) || count!=graph.sample.size()) break;
        next=std::max(next+period,steady_clock::now());
        std::this_thread::sleep_until(next);
        if (graph.frames->take(graph.sample)) lastFrame=steady_clock::now();
        else if (steady_clock::now()-lastFrame>seconds(5)) {
            CloseHandle(pipe); check(VFW_E_TIMEOUT,"Camera stopped delivering frames");
        }
    }
    CloseHandle(pipe);
    return 0;
}

int open_camera(IBaseFilter* camera,const GUID& pin,const wchar_t* pipeName,int fps,bool& announced) {
    Graph graph;
    check(graph.graph->AddFilter(camera,L"Camera"),"Add Camera");
    graph.connect(camera,&pin);
    return stream(graph,pipeName,fps,announced);
}

int wmain(int argc,wchar_t** argv) {
    if (FAILED(CoInitializeEx(nullptr,COINIT_MULTITHREADED))) return 1;
    int result=1;
    try {
        if (argc==2 && !wcscmp(argv[1],L"--list")) { find_device(nullptr); result=0; }
        if (argc==4 && _wtoi(argv[3])>=1 && _wtoi(argv[3])<=120) {
            auto device=find_device(argv[1]);
            check(device?S_OK:HRESULT_FROM_WIN32(ERROR_NOT_FOUND),"Selected camera");
            ComPtr<IBaseFilter> camera;
            check(device->BindToObject(nullptr,nullptr,IID_PPV_ARGS(&camera)),"BindToObject");
            bool announced=false;
            // FSRecorder's video RenderStream uses the capture pin and an RGB24 grabber.
            // Retry on the preview pin for drivers that cannot connect the capture path.
            try { result=open_camera(camera.Get(),PIN_CATEGORY_CAPTURE,argv[2],_wtoi(argv[3]),announced); }
            catch (HRESULT) {
                if (announced) throw;
                result=open_camera(camera.Get(),PIN_CATEGORY_PREVIEW,argv[2],_wtoi(argv[3]),announced);
            }
        }
    } catch (HRESULT) {} catch (const std::exception& err) { fprintf(stderr,"%s\n",err.what()); }
    CoUninitialize();
    return result;
}
