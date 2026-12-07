// Read composited D3D surfaces, including a player's GPU video surface, into FFmpeg's input pipe.
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>
#include <vector>
using namespace winrt;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
using namespace std::chrono;

static int run(wchar_t** a) {
    init_apartment(apartment_type::multi_threaded);
    if (!GraphicsCaptureSession::IsSupported()) return 2;
    const bool window=wcscmp(a[2],L"window")==0;
    auto handle=reinterpret_cast<HANDLE>(_wcstoui64(a[3],nullptr,10));
    int x=_wtoi(a[4]), y=_wtoi(a[5]), w=_wtoi(a[6]), h=_wtoi(a[7]), fps=_wtoi(a[8]);
    auto factory=get_activation_factory<GraphicsCaptureItem,IGraphicsCaptureItemInterop>();
    GraphicsCaptureItem item{nullptr};
    if (window) check_hresult(factory->CreateForWindow((HWND)handle,guid_of<GraphicsCaptureItem>(),put_abi(item)));
    else check_hresult(factory->CreateForMonitor((HMONITOR)handle,guid_of<GraphicsCaptureItem>(),put_abi(item)));
    auto size=item.Size();
    if (w==0) w=size.Width;
    if (h==0) h=size.Height;
    if (fps<1 || fps>120 || x<0 || y<0 || w<1 || h<1 || int64_t(w)*h>64000000) return 3;
    com_ptr<ID3D11Device> gpu;
    com_ptr<ID3D11DeviceContext> context;
    check_hresult(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
        nullptr,0,D3D11_SDK_VERSION,gpu.put(),nullptr,context.put()));
    com_ptr<::IInspectable> inspect;
    check_hresult(CreateDirect3D11DeviceFromDXGIDevice(gpu.as<IDXGIDevice>().get(),inspect.put()));
    auto device=inspect.as<IDirect3DDevice>();
    auto pool=Direct3D11CaptureFramePool::CreateFreeThreaded(device,DirectXPixelFormat::B8G8R8A8UIntNormalized,2,size);
    auto session=pool.CreateCaptureSession(item);
    if (auto opt=session.try_as<IGraphicsCaptureSession2>()) opt.IsCursorCaptureEnabled(_wtoi(a[9])!=0);
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width=w; desc.Height=h; desc.MipLevels=desc.ArraySize=desc.SampleDesc.Count=1;
    desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM; desc.Usage=D3D11_USAGE_STAGING; desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    com_ptr<ID3D11Texture2D> staging;
    check_hresult(gpu->CreateTexture2D(&desc,nullptr,staging.put()));
    handle_type<handle_traits> pipe{CreateNamedPipeW(a[1],PIPE_ACCESS_OUTBOUND|FILE_FLAG_FIRST_PIPE_INSTANCE,
        PIPE_TYPE_BYTE|PIPE_WAIT|PIPE_REJECT_REMOTE_CLIENTS,1,1<<20,0,0,nullptr)};
    if (!pipe || pipe.get()==INVALID_HANDLE_VALUE) return 4;
    std::vector<BYTE> pixels(size_t(w)*h*4);
    bool ready=false;
    session.StartCapture();
    auto tick=steady_clock::now();
    auto first=tick;
    auto period=nanoseconds(1000000000/fps);
    for (;;) {
        if (window && !IsWindow((HWND)handle)) return 5;
        if (auto frame=pool.TryGetNextFrame()) {
            auto content=frame.ContentSize();
            auto access=frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
            com_ptr<ID3D11Texture2D> texture;
            check_hresult(access->GetInterface(__uuidof(ID3D11Texture2D),texture.put_void()));
            D3D11_TEXTURE2D_DESC src{};
            texture->GetDesc(&src);
            int cw=std::min({w,int(src.Width)-x,content.Width-x});
            int ch=std::min({h,int(src.Height)-y,content.Height-y});
            if (cw<w || ch<h) std::fill(pixels.begin(),pixels.end(),0);
            if (cw>0 && ch>0) {
                D3D11_BOX box{UINT(x),UINT(y),0,UINT(x+cw),UINT(y+ch),1};
                context->CopySubresourceRegion(staging.get(),0,0,0,0,texture.get(),0,&box);
                D3D11_MAPPED_SUBRESOURCE mapped{};
                check_hresult(context->Map(staging.get(),0,D3D11_MAP_READ,0,&mapped));
                for (int row=0;row<ch;++row)
                    memcpy(pixels.data()+size_t(row)*w*4,(BYTE*)mapped.pData+size_t(row)*mapped.RowPitch,cw*4);
                context->Unmap(staging.get(),0);
            }
            frame.Close();
            if (content.Width>0 && content.Height>0 && (content.Width!=size.Width || content.Height!=size.Height)) {
                size=content;
                pool.Recreate(device,DirectXPixelFormat::B8G8R8A8UIntNormalized,2,size);
            }
            if (!ready) {
                printf("READY %d %d\n",w,h); fflush(stdout);
                if (!ConnectNamedPipe(pipe.get(),nullptr) && GetLastError()!=ERROR_PIPE_CONNECTED) return 6;
                ready=true;
                tick=steady_clock::now();
            }
        }
        if (ready) {
            DWORD wrote=0;
            if (!WriteFile(pipe.get(),pixels.data(),DWORD(pixels.size()),&wrote,nullptr)) return GetLastError()==ERROR_BROKEN_PIPE?0:7;
            if (wrote!=pixels.size()) return 7;
        } else if (steady_clock::now()-first>seconds(3)) return 8;
        tick+=period;
        if (tick+period*4<steady_clock::now()) tick=steady_clock::now();
        std::this_thread::sleep_until(tick);
    }
}
int wmain(int argc,wchar_t** argv) {
    // FFmpeg's lavfi input uses the default D3D adapter. Match its output by HMONITOR,
    // as the Windows display number and the DXGI output index need not agree.
    if (argc==2 && wcscmp(argv[1],L"--outputs")==0) {
        com_ptr<IDXGIFactory1> factory;
        com_ptr<IDXGIAdapter1> adapter;
        if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1),factory.put_void())) ||
            FAILED(factory->EnumAdapters1(0,adapter.put()))) return 3;
        for (UINT i=0;;++i) {
            com_ptr<IDXGIOutput> output;
            if (FAILED(adapter->EnumOutputs(i,output.put()))) break;
            DXGI_OUTPUT_DESC desc{};
            if (SUCCEEDED(output->GetDesc(&desc)) && desc.AttachedToDesktop)
                printf("%llu %u\n",(unsigned long long)(uintptr_t)desc.Monitor,i);
        }
        return 0;
    }
    if (argc!=10) return 1;
    try {return run(argv);} catch (hresult_error const& e) {fprintf(stderr,"WGC 0x%08lx\n",long(e.code())); return 9;}
    catch (...) {return 10;}
}
