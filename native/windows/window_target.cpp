// Cache provider geometry once for the frozen window so fast mouse movements can be replayed.
#include <windows.h>
#include <UIAutomation.h>
#include <wrl/client.h>
using Microsoft::WRL::ComPtr;
using Report = void (__cdecl *)(RECT*, int);

extern "C" __declspec(dllexport) void collect_targets(HWND window, Report report) {
    if (!IsWindow(window) || !report || FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) return;
    {
        ComPtr<IUIAutomation> automation;
        ComPtr<IUIAutomationElement> root;
        ComPtr<IUIAutomationCondition> controls;
        ComPtr<IUIAutomationCacheRequest> cache;
        ComPtr<IUIAutomationElementArray> nodes;
        HRESULT hr=CoCreateInstance(CLSID_CUIAutomation8,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&automation));
        if (SUCCEEDED(hr)) {
            ComPtr<IUIAutomation2> options;
            if (SUCCEEDED(automation.As(&options))) {
                options->put_ConnectionTimeout(900);
                options->put_TransactionTimeout(1200);
            }
        }
        if (automation && SUCCEEDED(automation->ElementFromHandle(window,&root)) &&
            SUCCEEDED(automation->get_ControlViewCondition(&controls)) &&
            SUCCEEDED(automation->CreateCacheRequest(&cache)) &&
            SUCCEEDED(cache->AddProperty(UIA_ControlTypePropertyId)) &&
            SUCCEEDED(cache->AddProperty(UIA_BoundingRectanglePropertyId)) &&
            SUCCEEDED(cache->AddProperty(UIA_IsOffscreenPropertyId)) &&
            SUCCEEDED(root->FindAllBuildCache(TreeScope_Descendants,controls.Get(),cache.Get(),&nodes)) && nodes) {
            int count=0;
            nodes->get_Length(&count);
            for (int i=0;i<count;++i) {
                ComPtr<IUIAutomationElement> item;
                RECT box{};
                BOOL hidden=FALSE;
                CONTROLTYPEID type=0;
                if (FAILED(nodes->GetElement(i,&item)) || !item ||
                    FAILED(item->get_CachedBoundingRectangle(&box)) || IsRectEmpty(&box) ||
                    (SUCCEEDED(item->get_CachedIsOffscreen(&hidden)) && hidden) ||
                    FAILED(item->get_CachedControlType(&type))) continue;
                const bool bar=type==UIA_MenuBarControlTypeId || type==UIA_TitleBarControlTypeId;
                const bool container=type==UIA_PaneControlTypeId || type==UIA_GroupControlTypeId ||
                    type==UIA_WindowControlTypeId || type==UIA_DocumentControlTypeId;
                report(&box,bar ? 2 : type==UIA_MenuItemControlTypeId ? 3 : container ? 0 : 1);
            }
        }
    }
    CoUninitialize();
}
