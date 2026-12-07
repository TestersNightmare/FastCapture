// Supply the default Windows playback mix to FFmpeg without requiring a recording driver.
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <ksmedia.h>
#include <wrl/client.h>
#include <algorithm>
#include <cstdio>
#include <vector>
using Microsoft::WRL::ComPtr;

static HRESULT capture(const wchar_t* name) {
    ComPtr<IMMDeviceEnumerator> devices;
    ComPtr<IMMDevice> device;
    ComPtr<IAudioClient> client;
    ComPtr<IAudioCaptureClient> input;
    auto check=[](HRESULT hr){ if (FAILED(hr)) throw hr; };
    check(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_ALL,IID_PPV_ARGS(&devices)));
    check(devices->GetDefaultAudioEndpoint(eRender,eConsole,&device));
    check(device->Activate(__uuidof(IAudioClient),CLSCTX_ALL,nullptr,&client));
    WAVEFORMATEX* format=nullptr;
    check(client->GetMixFormat(&format));
    const DWORD rate=format->nSamplesPerSec, stride=format->nBlockAlign, channels=format->nChannels;
    WORD tag=format->wFormatTag;
    if (tag==WAVE_FORMAT_EXTENSIBLE)
        tag=static_cast<WORD>(reinterpret_cast<WAVEFORMATEXTENSIBLE*>(format)->SubFormat.Data1);
    const auto bits=format->wBitsPerSample;
    const char* pcm=tag==WAVE_FORMAT_IEEE_FLOAT && bits==32?"f32le":
        tag!=WAVE_FORMAT_PCM?nullptr:bits==16?"s16le":bits==24?"s24le":bits==32?"s32le":nullptr;
    HRESULT init=client->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK,1000000,0,format,nullptr);
    CoTaskMemFree(format);
    check(init);
    if (!pcm) return AUDCLNT_E_UNSUPPORTED_FORMAT;
    check(client->GetService(IID_PPV_ARGS(&input)));
    HANDLE pipe=CreateNamedPipeW(name,PIPE_ACCESS_OUTBOUND|FILE_FLAG_FIRST_PIPE_INSTANCE,
        PIPE_TYPE_BYTE|PIPE_WAIT|PIPE_REJECT_REMOTE_CLIENTS,1,rate*stride,0,0,nullptr);
    if (pipe==INVALID_HANDLE_VALUE) return HRESULT_FROM_WIN32(GetLastError());
    printf("READY %s %lu %lu\n",pcm,rate,channels);
    fflush(stdout);
    if (!ConnectNamedPipe(pipe,nullptr) && GetLastError()!=ERROR_PIPE_CONNECTED)
        return HRESULT_FROM_WIN32(GetLastError());
    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    auto clock=[&](){ LARGE_INTEGER t; QueryPerformanceCounter(&t);
        return static_cast<long long>(double(t.QuadPart)/freq.QuadPart*10000000); };
    auto start=clock();
    check(client->Start());
    long long written=0;
    std::vector<BYTE> zeros((rate/10+1)*stride,0);
    auto send=[&](const BYTE* data,DWORD frames){
        DWORD count=0;
        if (!WriteFile(pipe,data,frames*stride,&count,nullptr)) throw HRESULT_FROM_WIN32(GetLastError());
        if (count!=frames*stride) throw E_FAIL;
        written+=frames;
    };
    auto silence_until=[&](long long end){
        while (written<end) send(zeros.data(),static_cast<DWORD>(std::min<long long>(end-written,rate/10)));
    };
    for (;;) {
        UINT32 available=0;
        check(input->GetNextPacketSize(&available));
        if (!available) {
            // Some endpoints deliver no packets at all during silence. Keep the audio clock running.
            silence_until((clock()-start)*rate/10000000-rate/16);
            Sleep(5);
            continue;
        }
        BYTE* data=nullptr;
        UINT32 frames; DWORD flags; UINT64 stamp;
        check(input->GetBuffer(&data,&frames,&flags,nullptr,&stamp));
        long long at=(flags&AUDCLNT_BUFFERFLAGS_TIMESTAMP_ERROR)?written:
            (static_cast<long long>(stamp)-start)*rate/10000000;
        if (at>written+2) silence_until(at);
        DWORD skip=static_cast<DWORD>(std::clamp<long long>(written-at,0,frames));
        if (flags&AUDCLNT_BUFFERFLAGS_SILENT) silence_until(written+frames-skip);
        else if (skip<frames) send(data+skip*stride,frames-skip);
        check(input->ReleaseBuffer(frames));
    }
}

int wmain(int argc,wchar_t** argv) {
    if (argc!=2) return 1;
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    if (SUCCEEDED(hr)) {
        try { hr=capture(argv[1]); } catch (HRESULT failure) { hr=failure; }
        CoUninitialize();
    }
    if (hr==HRESULT_FROM_WIN32(ERROR_BROKEN_PIPE) || hr==HRESULT_FROM_WIN32(ERROR_NO_DATA)
        || hr==HRESULT_FROM_WIN32(ERROR_PIPE_NOT_CONNECTED)) return 0;
    if (FAILED(hr)) fprintf(stderr,"WASAPI 0x%08lX\n",static_cast<unsigned long>(hr));
    return FAILED(hr)?1:0;
}
