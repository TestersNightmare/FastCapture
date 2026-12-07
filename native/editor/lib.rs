//! FastCapture ABI over the compiled PhotoCraft magnetic, segmentation and retouch kernels.
extern crate self as photocraft_geom;
extern crate self as photocraft_raster;
mod geom;
pub use geom::Rect;
mod magnetic;
mod segment;
mod retouch;
mod distance;
mod wand;
mod gradient;
mod carry;
mod patterns;

struct Pattern { width:u32, height:u32, pixels:Vec<u8> }

// Adapter for the upstream built-ins: keep their dimensions and sample functions verbatim.
fn procedural(_name:&str,width:u32,height:u32,sample:impl Fn(u32,u32)->[f32;3])->Pattern {
    let mut pixels=Vec::with_capacity((width*height*4) as usize);
    for y in 0..height {
        for x in 0..width {
            pixels.extend(sample(x,y).map(|v|(v.clamp(0.0,1.0)*255.0).round() as u8));
            pixels.push(255);
        }
    }
    Pattern {width,height,pixels}
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_pattern_tile(index:usize,out:*mut u8,capacity:usize,width:*mut u32,height:*mut u32)->bool {
    static PATTERNS:std::sync::OnceLock<Vec<Pattern>>=std::sync::OnceLock::new();
    let Some(tile)=PATTERNS.get_or_init(patterns::builtin).get(index) else {return false};
    if width.is_null() || height.is_null() {return false}
    unsafe { *width=tile.width; *height=tile.height; }
    if out.is_null() {return true}
    if capacity<tile.pixels.len() {return false}
    unsafe {std::ptr::copy_nonoverlapping(tile.pixels.as_ptr(),out,tile.pixels.len())}
    true
}
#[derive(Clone,Copy,PartialEq)]
pub enum BlendMode {Normal}
mod blend {
    pub fn blend_rgb(_:super::BlendMode,_back:[f32;3],color:[f32;3])->[f32;3]{color}
}
pub struct Center{x:f64,y:f64}
pub struct Dab{center:Center}
pub struct StrokeTip{rect:Rect,dab:Dab,r:f64}
impl StrokeTip{
    fn at(&self,x:i32,y:i32)->f32{
        (self.r+0.5-(x as f64+0.5-self.dab.center.x).hypot(y as f64+0.5-self.dab.center.y)).clamp(0.0,1.0) as f32
    }
}
mod selection_blur;
mod selection {
    pub use super::distance::edt;
    pub struct Region {pub bbox:super::Rect,pub mask:Vec<u8>}
    // Upstream assertions sample the coverage stored in the compact RGBA mask.
    #[cfg(test)]
    impl Region {
    pub fn at(&self, x: i32, y: i32) -> f32 {
        if !self.bbox.contains(x, y) {
            return 0.0;
        }
        let row = (y.abs_diff(self.bbox.y0) as usize).checked_mul(self.bbox.width() as usize);
        let value = row.and_then(|i| i.checked_add(x.abs_diff(self.bbox.x0) as usize)).and_then(|i| self.mask.get(i)).copied().unwrap_or(0);
        f32::from(value) / 255.0
    }
    }
}
mod photo_util {
    pub fn par_map<T>(n:usize,f:impl Fn(usize)->T)->Vec<T>{(0..n).map(f).collect()}
    pub fn par_rows<T:Send+Sync>(buf:&mut [T],stride:usize,_:usize,f:impl Fn(usize,&mut [T])+Send+Sync){
        for (y,row) in buf.chunks_mut(stride).enumerate(){f(y,row);}
    }
}
pub struct Cancelled;
pub struct Interrupt;
impl Interrupt {
    pub const NONE:Self=Self;
    pub fn cancelled(&self)->bool{false}
    pub fn check(&self)->Result<(),Cancelled>{Ok(())}
}

struct Pixels<'a>{rgba:&'a [[u8;4]],width:usize}
impl Pixels<'_>{
    fn read(&self,r:Rect)->Vec<[u8;4]>{
        let mut v=Vec::with_capacity(r.width() as usize*r.height() as usize);
        for y in r.y0..r.y1{
            let row=y as usize*self.width;
            v.extend_from_slice(&self.rgba[row+r.x0 as usize..row+r.x1 as usize]);
        }
        v
    }
}
impl segment::Sampler for Pixels<'_>{
    fn rgba(&self,r:Rect)->Vec<[f32;4]>{self.read(r).iter().map(|p|p.map(|v|v as f32/255.)).collect()}
}

// All buffers are supplied by the Python binding as contiguous RGBA8888, and borrowed only during the call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_select(src:*const [u8;4],w:i32,h:i32,points:*const [f64;2],n:usize,tool:i32,size:f64,contrast:f64,out:*mut u8)->i32{
    let len=w as usize*h as usize;
    if src.is_null()||points.is_null()||out.is_null()||w<=0||h<=0||n==0{return 0;}
    let pix=Pixels{rgba:unsafe{std::slice::from_raw_parts(src,len)},width:w as usize};
    let pts=unsafe{std::slice::from_raw_parts(points,n)};
    let dst=unsafe{std::slice::from_raw_parts_mut(out,len)};
    let bounds=Rect::new(0,0,w,h);
    let [ax,ay]=pts[0];let [bx,by]=pts[n-1];
    let x=ax.clamp(0.,(w-1) as f64) as usize;let y=ay.clamp(0.,(h-1) as f64) as usize;
    let region=if tool==0 || tool==3{
        if tool==3{wand::wand_region_bucket(pix.rgba,bounds,(x as i32,y as i32),contrast as f32,true,true)}
        else{wand::wand_region(pix.rgba,bounds,(x as i32,y as i32),contrast as f32,true,true)}
    }else if tool==1 {
        let p:Vec<_>=pts.iter().map(|p|(p[0] as f32,p[1] as f32)).collect();
        segment::quick::quick_select(&pix,bounds,&p,size as f32)
    } else if (bx-ax).abs()+(by-ay).abs()<3. {
        segment::grabcut::object_at(&pix,bounds,ax as f32,ay as f32,segment::grabcut::OBJECT_AT_WORK_PX)
    } else{
        let rect=Rect::new(ax.min(bx) as i32,ay.min(by) as i32,ax.max(bx) as i32+1,ay.max(by) as i32+1).intersect(&bounds);
        segment::grabcut::object_select(&pix,bounds,rect,60_000)
    };
    if let Some(region)=region{
        let r=region.bbox;
        for y in r.y0..r.y1{
            let from=(y-r.y0) as usize*r.width() as usize;
            let to=y as usize*w as usize+r.x0 as usize;
            dst[to..to+r.width() as usize].copy_from_slice(&region.mask[from..from+r.width() as usize]);
        }
        1
    }else{0}
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_trace(src:*const [u8;4],w:i32,h:i32,points:*const [f64;2],n:usize,width:f64,contrast:f32,frequency:i32,count:*mut usize)->*mut [f64;2]{
    if w<=0||h<=0||n<2{return std::ptr::null_mut();}
    let pix=Pixels{rgba:unsafe{std::slice::from_raw_parts(src,w as usize*h as usize)},width:w as usize};
    let pts=unsafe{std::slice::from_raw_parts(points,n)};
    let settings=magnetic::Settings::new(width,contrast);
    let mut tracer=magnetic::Tracer::new(Rect::new(0,0,w,h));
    let mut fetch=|r|pix.read(r);
    let start=tracer.snap(&mut fetch,pts[0],settings).unwrap_or(pts[0]);
    // Higher fastening frequency places more anchors along the actual pointer guide.
    let spacing=128.0/(1.0+frequency.clamp(1,100) as f64/10.0);
    let mut traced=vec![start];
    let mut segment=0;
    let mut distance=0.0;
    let mut last=start;
    for i in 1..n{
        distance+=(pts[i][0]-pts[i-1][0]).hypot(pts[i][1]-pts[i-1][1]);
        if distance>=spacing || i+1==n{
            let end=tracer.snap(&mut fetch,pts[i],settings).unwrap_or(pts[i]);
            traced.extend(tracer.trace(&mut fetch,last,end,&pts[segment..=i],settings));
            segment=i;last=end;distance=0.0;
        }
    }
    let mut result=magnetic::simplify(&traced,0.6).into_boxed_slice();
    unsafe{*count=result.len();}
    let ptr=result.as_mut_ptr();std::mem::forget(result);ptr
}
#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_free_trace(p:*mut [f64;2],n:usize){
    if !p.is_null(){drop(unsafe{Box::from_raw(std::ptr::slice_from_raw_parts_mut(p,n))});}
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_retouch(data:*mut [u8;4],w:usize,h:usize,tool:i32,amount:f32,radius:f32,range:i32,protect:bool){
    if data.is_null()||w==0||h==0{return;}
    let pixels=unsafe{std::slice::from_raw_parts_mut(data,w*h)};
    if tool<=1{
        let floats:Vec<f32>=pixels.iter().flatten().map(|v|*v as f32/255.).collect();
        let win=(0,0,w,h);
        let result=if tool==0{retouch::local_blur(&floats,w,h,4,Some(3),win,(radius/6.).clamp(0.6,10.))}else{retouch::local_sharpen(&floats,w,h,4,Some(3),win,amount,protect)};
        for (p,q) in pixels.iter_mut().zip(result.chunks_exact(4)){
            for i in 0..3{let v=p[i] as f32; p[i]=(v+(q[i]*255.-v)*if tool==0{amount}else{1.}).round() as u8;}
        }
    }else{
        let tone=match range{0=>retouch::ToneRange::Shadows,2=>retouch::ToneRange::Highlights,_=>retouch::ToneRange::Midtones};
        for p in pixels{
            let rgb=[p[0],p[1],p[2]].map(|v|v as f32/255.);
            let out=if tool==4{retouch::sponge_rgb(rgb,amount,0.25,range==2,protect)}else{retouch::dodge_burn(rgb,amount,tone,tool==3,protect)};
            for i in 0..3{p[i]=(out[i]*255.).round() as u8;}
        }
    }
}


#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_feather(mask:*mut u8,w:usize,h:usize,r:f32){
    let bytes=unsafe{std::slice::from_raw_parts_mut(mask,w*h)};
    let m:Vec<f32>=bytes.iter().map(|v|*v as f32/255.).collect();
    for (v,f) in bytes.iter_mut().zip(selection_blur::feather(&m,w,h,r)){*v=(f*255.).round() as u8;}
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_gradient(data:*mut [u8;4],w:usize,h:usize,ends:*const [f64;2],kind:usize,colors:*const [u8;4]){
    use gradient::GradientShape::*;
    let out=unsafe{std::slice::from_raw_parts_mut(data,w*h)};
    let pts=unsafe{std::slice::from_raw_parts(ends,2)};
    let colors=unsafe{std::slice::from_raw_parts(colors,2)};
    let stops=[(0.,colors[0].map(|v|v as f32/255.)),(1.,colors[1].map(|v|v as f32/255.))];
    let shape=[Linear,Radial,Angle,Reflected,Diamond][kind.min(4)];
    let point=|i:usize|(pts[i][0] as f32,pts[i][1] as f32);
    for (i,p) in out.iter_mut().enumerate(){
        let t=gradient::tool_gradient_t(shape,point(0),point(1),(i%w) as f32+0.5,(i/w) as f32+0.5);
        *p=gradient::sample_stops(&stops,t).map(|v|(v*255.).round() as u8);
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn craft_smudge(data:*mut [u8;4],w:usize,h:usize,points:*const [f64;2],n:usize,size:f32,strength:f32,finger:*const [f32;4]){
    if n==0{return;}
    let pixels=unsafe{std::slice::from_raw_parts_mut(data,w*h)};
    let pts=unsafe{std::slice::from_raw_parts(points,n)};
    let mut work=carry::Region{rect:Rect::new(0,0,w as i32,h as i32),ch:4,data:pixels.iter().flatten().map(|&v|v as f32/255.).collect()};
    // PhotoCraft takes the foreground at stroke start when finger painting is active.
    let color=unsafe{finger.as_ref()}.map(|rgba|rgba.to_vec());
    let mut smudge=carry::Smudge::new(strength,color,size).with_alpha(Some(3));
    let radius=f64::from(size.max(1.0))/2.0;
    let mut dab=|x:f64,y:f64|{
        let rect=Rect::new((x-radius-1.).floor() as i32,(y-radius-1.).floor() as i32,(x+radius+1.).ceil() as i32,(y+radius+1.).ceil() as i32);
        smudge.dab(&mut work,&StrokeTip{dab:Dab{center:Center{x,y}},rect,r:radius});
    };
    dab(pts[0][0],pts[0][1]);
    for pair in pts.windows(2){
        let dx=pair[1][0]-pair[0][0];let dy=pair[1][1]-pair[0][1];
        let steps=(dx.hypot(dy)/(radius/2.).max(1.)).ceil() as usize;
        for i in 1..=steps{let f=i as f64/steps as f64;dab(pair[0][0]+dx*f,pair[0][1]+dy*f);}
    }
    for (p,chunk) in pixels.iter_mut().zip(work.data.chunks_exact(4)){for i in 0..4{p[i]=(chunk[i]*255.).round() as u8;}}
}
