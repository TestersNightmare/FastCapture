use crate::{Rect,BlendMode,blend,StrokeTip};
pub struct Region {
    pub rect: Rect,
    pub ch: usize,
    pub data: Vec<f32>,
}
impl Region {
    // A zeroed region.
    pub fn new(rect: Rect, ch: usize) -> Self {
        Self { rect, ch, data: vec![0.0; rect.width() as usize * rect.height() as usize * ch] }
    }
    // Read `rect` from a surface.

    pub fn width(&self) -> usize {
        self.rect.width() as usize
    }
    pub fn height(&self) -> usize {
        self.rect.height() as usize
    }
    // Pixel index of document coordinate `(x, y)` (must lie inside `rect`).
    #[inline]
    pub fn index(&self, x: i32, y: i32) -> usize {
        (y - self.rect.y0) as usize * self.width() + (x - self.rect.x0) as usize
    }
    #[inline]
    pub fn px(&self, x: i32, y: i32) -> &[f32] {
        let i = self.index(x, y) * self.ch;
        &self.data[i..i + self.ch]
    }
    #[inline]
    pub fn px_mut(&mut self, x: i32, y: i32) -> &mut [f32] {
        let i = self.index(x, y) * self.ch;
        let n = self.ch;
        &mut self.data[i..i + n]
    }
    // Copy of the sub-rectangle `r` (clipped to this region).
    pub fn crop(&self, r: Rect) -> Region {
        let r = r.intersect(&self.rect);
        let mut out = Region::new(r, self.ch);
        let (w, n) = (r.width() as usize, self.ch);
        for y in r.y0..r.y1 {
            let s = self.index(r.x0, y) * n;
            let d = (y - r.y0) as usize * w * n;
            out.data[d..d + w * n].copy_from_slice(&self.data[s..s + w * n]);
        }
        out
    }
    // Write this region into a surface.

}
pub fn mix_premultiplied(dst: &mut [f32], src: &[f32], a: usize, k: f32) {
    let (Some(&da), Some(&sa)) = (dst.get(a), src.get(a)) else { return };
    // Weighted, not `d + (s - d) * k`: at k = 1 the destination drops out exactly, even for
    // large 32-bit values (or a tiny alpha next to 1) where the difference would round away the source.
    let oa = da * (1.0 - k) + sa * k;
    for (c, (d, s)) in dst.iter_mut().zip(src).enumerate() {
        if c == a {
            continue;
        }
        *d = if oa > 0.0 { (*d * da * (1.0 - k) + *s * sa * k) / oa } else { *d * (1.0 - k) + *s * k };
    }
    if let Some(d) = dst.get_mut(a) {
        *d = oa;
    }
}
pub struct Smudge {
    /// 0..1: how much carried colour each dab lays down (and keeps).
    pub strength: f32,
    /// Finger painting: start the stroke with this native-channel colour instead of the pixels under
    /// the first dab.
    pub finger: Option<Vec<f32>>,
    radius: i32,
    /// Alpha channel index: when set, the carried colour is premultiplied, so smudging into or out
    /// of transparency never drags in the (meaningless) colour of transparent pixels.
    alpha: Option<usize>,
    /// Carried colour (premultiplied when `alpha` is set).
    carry: Option<Vec<f32>>,
    /// Painting Mode (#12959): how the smudged colour replaces the pixel, see [`Smudge::with_mode`].
    mode: BlendMode,
    /// For a Mode other than Normal: the pixels as they were before the stroke first reached
    /// them, in cells of [`ORIGIN_CELL`]² × (R, G, B, alpha); a NaN red marks a pixel not reached yet.
    origin: std::collections::HashMap<(i32, i32), Vec<f32>>,
}
const ORIGIN_CELL: i32 = 64;
fn lay_down(px: &mut [f32], carried: &[f32], alpha: Option<usize>, k: f32) {
    match alpha {
        Some(a) => {
            // Back to straight for the mix (premultiplied lerp towards the carried colour).
            let ca = carried[a];
            let mut buf = [0.0f32; 16];
            let m = carried.len().min(buf.len());
            buf[..m].copy_from_slice(&carried[..m]);
            let src = &mut buf[..m];
            if ca > 1e-6 {
                for (c, v) in src.iter_mut().enumerate() {
                    if c != a {
                        *v /= ca;
                    }
                }
            }
            mix_premultiplied(px, src, a, k);
        }
        None => {
            for (p, c) in px.iter_mut().zip(carried) {
                *p += (*c - *p) * k;
            }
        }
    }
}
fn premultiply(px: &mut [f32], alpha: Option<usize>) {
    let Some(pa) = alpha.and_then(|a| px.get(a).copied()) else { return };
    for (c, v) in px.iter_mut().enumerate() {
        if Some(c) != alpha {
            *v *= pa;
        }
    }
}
impl Smudge {
    /// Radius of the carried-colour buffer, including pixels outside a pressure-sized dab.
    /// Both the first pickup and every subsequent pickup need this entire neighbourhood.
    pub fn sampling_radius(max_brush_size: f32) -> i32 {
        ((max_brush_size / 2.0).ceil() as i32).saturating_add(2)
    }

    pub fn new(strength: f32, finger: Option<Vec<f32>>, max_brush_size: f32) -> Self {
        Self {
            strength: strength.clamp(0.0, 1.0),
            finger,
            radius: Self::sampling_radius(max_brush_size),
            alpha: None,
            carry: None,
            mode: BlendMode::Normal,
            origin: Default::default(),
        }
    }

    /// Mix in premultiplied space using alpha channel `a` (the format's [`alpha_index`]).
    pub fn with_alpha(mut self, a: Option<usize>) -> Self {
        self.alpha = a;
        self
    }

    /// The options bar's Mode (#12959). The smudged colour (the pixel mixed with the carried colour
    /// at `strength`, as Normal writes it under a full tip) is blended with the pixel as it was
    /// before the stroke, the way a paint colour would be, and laid down through the tip's
    /// coverage: Darken keeps the darker of the two per channel, Hue takes the smudged colour's
    /// hue with the original saturation and luminosity. The next dab picks up what was written.
    /// For working copies whose first three channels are R, G, B; alpha is smudged as in Normal.
    pub fn with_mode(mut self, mode: BlendMode) -> Self {
        self.mode = mode;
        self
    }

    /// Apply one dab to the working copy.
    pub fn dab(&mut self, work: &mut Region, fp: &StrokeTip) {
        let (r, n) = (self.radius, work.ch);
        if n == 0 {
            return;
        }
        let side = (2 * r + 1) as usize;
        let (cx, cy) = (fp.dab.center.x.floor() as i32, fp.dab.center.y.floor() as i32);
        let wr = work.rect;
        let alpha = self.alpha.filter(|a| *a < n);
        let blend = (self.mode != BlendMode::Normal && (3..=16).contains(&n) && alpha.is_none_or(|a| a >= 3)).then_some(self.mode);
        let mut cell: Option<((i32, i32), &mut Vec<f32>)> = None;
        let carry = self.carry.get_or_insert_with(|| {
            let mut c = vec![0.0f32; side * side * n];
            match &self.finger {
                Some(f) => {
                    let mut f = f.clone();
                    f.resize(n, 1.0);
                    premultiply(&mut f, alpha);
                    for dst in c.chunks_exact_mut(n) {
                        dst.copy_from_slice(&f);
                    }
                }
                None => {
                    // Straight into the buffer: no per-pixel allocation.
                    for (qy, row) in c.chunks_exact_mut(side * n).enumerate() {
                        let y = (cy + qy as i32 - r).clamp(wr.y0, wr.y1 - 1);
                        for (qx, dst) in row.chunks_exact_mut(n).enumerate() {
                            let x = (cx + qx as i32 - r).clamp(wr.x0, wr.x1 - 1);
                            dst.copy_from_slice(work.px(x, y));
                            premultiply(dst, alpha);
                        }
                    }
                }
            }
            c
        });
        // Lay down the carried colour.
        for y in fp.rect.y0.max(wr.y0)..fp.rect.y1.min(wr.y1) {
            for x in fp.rect.x0.max(wr.x0)..fp.rect.x1.min(wr.x1) {
                let cov = fp.at(x, y);
                let k = cov * self.strength;
                let (qx, qy) = (x - cx + r, y - cy + r);
                if k <= 0.0 || qx < 0 || qy < 0 || qx >= side as i32 || qy >= side as i32 {
                    continue;
                }
                let q = (qy as usize * side + qx as usize) * n;
                let px = work.px_mut(x, y);
                let Some(mode) = blend else {
                    lay_down(px, &carry[q..q + n], alpha, k);
                    continue;
                };
                let key = (x.div_euclid(ORIGIN_CELL), y.div_euclid(ORIGIN_CELL));
                if cell.as_ref().map(|c| c.0) != Some(key) {
                    cell = Some((key, self.origin.entry(key).or_insert_with(|| vec![f32::NAN; (ORIGIN_CELL * ORIGIN_CELL * 4) as usize])));
                }
                let i = ((y.rem_euclid(ORIGIN_CELL) * ORIGIN_CELL + x.rem_euclid(ORIGIN_CELL)) * 4) as usize;
                let Some(first) = cell.as_mut().and_then(|c| c.1.get_mut(i..i + 4)) else { continue };
                if first[0].is_nan() {
                    // First touch: the working pixel is still the one from before the stroke.
                    first.copy_from_slice(&[px[0], px[1], px[2], alpha.map_or(1.0, |a| px[a])]);
                }
                let (backdrop, backdrop_alpha) = ([first[0], first[1], first[2]], first[3]);
                let mut buf = [0.0f32; 16];
                let smudged = &mut buf[..n];
                smudged.copy_from_slice(px);
                lay_down(smudged, &carry[q..q + n], alpha, self.strength);
                // A transparent pixel has no colour to blend with: there the smudged colour stays.
                let out = blend::blend_rgb(mode, backdrop, [smudged[0], smudged[1], smudged[2]]);
                for c in 0..3 {
                    smudged[c] += (out[c] - smudged[c]) * backdrop_alpha;
                }
                match alpha {
                    Some(a) => mix_premultiplied(px, smudged, a, cov),
                    None => {
                        for c in 0..n {
                            px[c] += (smudged[c] - px[c]) * cov;
                        }
                    }
                }
            }
        }
        // Pick up: the carried colour keeps `strength` of itself. Row by row over the part of the
        // square inside the working copy.
        let keep = self.strength;
        let (qx0, qx1) = (wr.x0.saturating_sub(cx - r).clamp(0, side as i32) as usize, wr.x1.saturating_sub(cx - r).clamp(0, side as i32) as usize);
        if qx0 < qx1 {
            for qy in 0..side {
                let y = cy + qy as i32 - r;
                if y < wr.y0 || y >= wr.y1 {
                    continue;
                }
                let src = &work.data[work.index(cx - r + qx0 as i32, y) * n..][..(qx1 - qx0) * n];
                let dst = &mut carry[(qy * side + qx0) * n..(qy * side + qx1) * n];
                for (px, cv) in src.chunks_exact(n).zip(dst.chunks_exact_mut(n)) {
                    let pa = alpha.map_or(1.0, |a| px[a]);
                    for c in 0..n {
                        let v = if alpha.is_some_and(|a| a != c) { px[c] * pa } else { px[c] };
                        cv[c] = cv[c] * keep + v * (1.0 - keep);
                    }
                }
            }
        }
    }
}