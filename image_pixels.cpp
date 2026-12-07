// Pixel operations on straight RGBA rows. Qt owns the buffers and their lifetime.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

using Byte = unsigned char;
using Color = std::array<int, 3>;
static Byte channel(double v) { return Byte(std::clamp(std::lround(v), 0L, 255L)); }

extern "C" __declspec(dllexport) void adjust(Byte* data, int count, const int* v) {
    double gamma = 100.0 / v[2], contrast = std::pow(2.0, v[1] / 50.0);
    double angle = v[6] * 3.141592653589793 / 180.0;
    double u = std::cos(angle) * (1 + v[7]/100.0), s = std::sin(angle) * (1 + v[7]/100.0);
    Byte lut[3][256];
    for (int c=0; c<3; ++c) for (int i=0; i<256; ++i) {
        double x = std::pow(i/255.0, gamma)*255;
        lut[c][i] = channel((x-127.5)*contrast+127.5+2.55*v[0]+v[3+c]);
    }
    for (int i=0; i<count; ++i,data+=4) {
        double r=lut[0][data[0]], g=lut[1][data[1]], b=lut[2][data[2]];
        double y=.299*r+.587*g+.114*b;
        double blue=b-y, red=r-y;
        double rr = y+red*u-blue*s*.877;
        double bb = y+blue*u+red*s*1.14;
        double gg = (y-.299*rr-.114*bb)/.587;
        double shadows = (1-y/255.0), highlights = y/255.0;
        double lift = (v[8]*shadows*shadows+v[9]*highlights*highlights)*2.55;
        data[0]=channel(rr+lift); data[1]=channel(gg+lift); data[2]=channel(bb+lift);
    }
}

extern "C" __declspec(dllexport) void oil(const Byte* src, Byte* dst, int w, int h, int radius) {
    constexpr int levels=32;
    for (int y=0; y<h; ++y) {
        int hist[levels]={}, sums[levels][3]={};
        auto column = [&](int x, int sign) {
            if (x<0 || x>=w) return;
            for (int yy=std::max(0,y-radius); yy<=std::min(h-1,y+radius); ++yy) {
                const Byte* px=src+4*(yy*w+x);
                if (!px[3]) continue;
                int bin=(px[0]+px[1]+px[2])*levels/768;
                hist[bin]+=sign;
                for (int c=0;c<3;++c) sums[bin][c]+=sign*px[c];
            }
        };
        for (int x=0;x<radius;++x) column(x,1);
        for (int x=0;x<w;++x) {
            column(x+radius,1);
            int bin=int(std::max_element(hist,hist+levels)-hist);
            Byte* px=dst+4*(y*w+x);
            if (hist[bin]) for (int c=0;c<3;++c) px[c]=Byte(sums[bin][c]/hist[bin]);
            column(x-radius,-1);
        }
    }
}

extern "C" __declspec(dllexport) int count_colors(const Byte* data, int n) {
    std::vector<Byte> used(1<<21);
    int count=0;
    for (int i=0;i<n;++i,data+=4) {
        if (!data[3]) continue;
        unsigned rgb=(unsigned(data[0])<<16)|(unsigned(data[1])<<8)|data[2];
        Byte mask=Byte(1u<<(rgb&7));
        if (!(used[rgb>>3]&mask)) { used[rgb>>3]|=mask; ++count; }
    }
    return count;
}

// Weighted median cut over a compact 5-bit RGB histogram.
struct Bin { int n=0; std::array<int64_t,3> total{}; Color color{}; };
struct Box { std::vector<int> ids; int axis=0; long long weight=0; };
extern "C" __declspec(dllexport) void reduce_colors(Byte* data, int n, int limit) {
    std::vector<Bin> bins(32768);
    auto index=[](const Byte* p){return ((p[0]>>3)<<10)|((p[1]>>3)<<5)|(p[2]>>3);};
    Box first;
    for(int i=0;i<n;++i) {
        Byte* p=data+i*4;
        if(!p[3]) continue;
        int k=index(p); auto& b=bins[k];
        if(!b.n++) first.ids.push_back(k);
        for(int j=0;j<3;++j) b.total[j]+=p[j];
    }
    if(first.ids.empty()) return;
    for(int k:first.ids) for(int c=0;c<3;++c) bins[k].color[c]=int(bins[k].total[c]/bins[k].n);
    auto measure=[&](Box& box) {
        Color low={255,255,255}, high={0,0,0}; long long total=0;
        for(int k:box.ids) {
            total+=bins[k].n;
            for(int c=0;c<3;++c) { low[c]=std::min(low[c],bins[k].color[c]); high[c]=std::max(high[c],bins[k].color[c]); }
        }
        int axis=0;
        for(int c=1;c<3;++c) if(high[c]-low[c]>high[axis]-low[axis]) axis=c;
        box.axis=axis; box.weight=total*(high[axis]-low[axis]);
    };
    measure(first); std::vector<Box> boxes; boxes.push_back(std::move(first));
    while(int(boxes.size())<limit) {
        auto& b=*std::max_element(boxes.begin(),boxes.end(),[](const Box& a,const Box& b){return a.weight<b.weight;});
        if(!b.weight || b.ids.size()<2) break;
        std::sort(b.ids.begin(),b.ids.end(),[&](int a,int z){return bins[a].color[b.axis]<bins[z].color[b.axis];});
        int total=0, partial=0;
        for(int k:b.ids) total+=bins[k].n;
        size_t split=0;
        do {partial+=bins[b.ids[split++]].n;} while(partial<total/2 && split<b.ids.size()-1);
        Box right; right.ids.assign(b.ids.begin()+split,b.ids.end()); b.ids.resize(split);
        measure(b); measure(right); boxes.push_back(std::move(right));
    }
    for(auto& box:boxes) {
        std::array<int64_t,3> sum{}; int count=0;
        for(int k:box.ids) { count+=bins[k].n; for(int c=0;c<3;++c) sum[c]+=bins[k].total[c]; }
        for(int k:box.ids) for(int c=0;c<3;++c) bins[k].color[c]=int(sum[c]/count);
    }
    for(int i=0;i<n;++i) {
        Byte* p=data+i*4;
        if(p[3]) { auto color=bins[index(p)].color; for(int c=0;c<3;++c) p[c]=Byte(color[c]); }
    }
}
