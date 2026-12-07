use crate::{Rect,selection::Region};
const FRINGE_LEVELS: f32 = 216.0;
fn fringe_coverage(over: f32, alpha: f32) -> u8 {
    let k = (1.0 - over.max(0.0) / FRINGE_LEVELS).clamp(0.0, 1.0) * (alpha / 255.0).clamp(0.0, 1.0);
    (k * 255.0).round() as u8
}
fn touches_region(x: usize, y: usize, w: usize, h: usize, selected: impl Fn(usize, usize) -> bool) -> bool {
    (-1i32..=1).any(|dy| {
        (-1i32..=1).any(|dx| {
            let (nx, ny) = (x as i32 + dx, y as i32 + dy);
            (dx, dy) != (0, 0) && nx >= 0 && ny >= 0 && (nx as usize) < w && (ny as usize) < h && selected(nx as usize, ny as usize)
        })
    })
}
#[derive(Clone, Copy)]
pub enum ColorDistance {
    /// The largest difference in any one of R, G and B.
    LargestChannel,
    /// The spread of `{0, dR, dG, dB}`: changes in the same direction count once, opposite
    /// changes add up. Only opaque colours were measured, so a partly transparent seed or pixel
    /// uses [`Self::LargestChannel`].
    Spread,
}
impl ColorDistance {
    fn rgb(self, p: [u8; 4], seed: [u8; 4]) -> i32 {
        let d = [0, 1, 2].map(|c| p[c] as i32 - seed[c] as i32);
        match self {
            Self::Spread if p[3] == 255 && seed[3] == 255 => d.iter().fold(0, |m, v| m.max(*v)) - d.iter().fold(0, |m, v| m.min(*v)),
            Self::LargestChannel | Self::Spread => d.iter().fold(0, |m, v| m.max(v.abs())),
        }
    }
}
pub fn wand_region(img: &[[u8; 4]], area: Rect, seed: (i32, i32), tolerance: f32, contiguous: bool, anti_alias: bool) -> Option<Region> {
    wand_region_within(img, area, seed, tolerance, contiguous, anti_alias, None)
}
pub fn wand_region_within(
    img: &[[u8; 4]],
    area: Rect,
    seed: (i32, i32),
    tolerance: f32,
    contiguous: bool,
    anti_alias: bool,
    within: Option<&[f32]>,
) -> Option<Region> {
    wand_region_by(img, area, seed, tolerance, contiguous, anti_alias, within, ColorDistance::LargestChannel)
}
pub fn wand_region_by(
    img: &[[u8; 4]],
    area: Rect,
    seed: (i32, i32),
    tolerance: f32,
    contiguous: bool,
    anti_alias: bool,
    within: Option<&[f32]>,
    distance: ColorDistance,
) -> Option<Region> {
    region_by_rule(img, area, seed, None, tolerance, contiguous, anti_alias, within, distance, MatchRule::Wand)
}
#[derive(Clone, Copy)]
enum MatchRule {
    /// The Magic Wand / Magic Eraser rule: colour and alpha each within Tolerance, except that
    /// two fully transparent pixels always match.
    Wand,
    /// The Paint Bucket rule, see [`wand_region_bucket`].
    Bucket,
}
pub(crate) fn wand_region_bucket(img: &[[u8; 4]], area: Rect, seed: (i32, i32), tolerance: f32, contiguous: bool, anti_alias: bool) -> Option<Region> {
    region_by_rule(img, area, seed, None, tolerance, contiguous, anti_alias, None, ColorDistance::LargestChannel, MatchRule::Bucket)
}
fn region_by_rule(
    img: &[[u8; 4]],
    area: Rect,
    seed: (i32, i32),
    reference: Option<[u8; 4]>,
    tolerance: f32,
    contiguous: bool,
    anti_alias: bool,
    within: Option<&[f32]>,
    distance: ColorDistance,
    rule: MatchRule,
) -> Option<Region> {
    if !area.contains(seed.0, seed.1) {
        return None;
    }
    let (w, h) = (area.width() as usize, area.height() as usize);
    if w.checked_mul(h).is_none_or(|n| n > img.len()) {
        return None;
    }
    let within = within.filter(|_| contiguous).filter(|m| m.len() >= w * h);
    let inside = |i: usize| within.is_none_or(|m| m.get(i).is_some_and(|v| *v >= 0.5));
    if !inside((seed.1 - area.y0) as usize * w + (seed.0 - area.x0) as usize) {
        return None;
    }
    let seed_px = img[(seed.1 - area.y0) as usize * w + (seed.0 - area.x0) as usize];
    let target = reference.unwrap_or(seed_px);
    let tol = (tolerance + 1e-3).floor().max(0.0) as i32;
    // Copying a selection can leave RGB under zero alpha. Those invisible colours must not
    // split a transparent region into pieces, as if the copied source were still visible.
    let similar = |p: [u8; 4]| match rule {
        MatchRule::Wand => (target[3] == 0 && p[3] == 0) || (distance.rgb(p, target) <= tol && (p[3] as i32 - target[3] as i32).abs() <= tol),
        MatchRule::Bucket => match target[3] {
            0 => p[3] == 0,
            255 => distance.rgb(p, target) <= tol && (p[3] as i32 - 255).abs() <= tol,
            _ => p[3] != 0 && distance.rgb(p, target) <= tol && (p[..3] == target[..3] || (p[3] as i32 - target[3] as i32).abs() <= tol),
        },
    };
    // A clicked pixel that is not similar to the reference starts no region. Without a separate
    // reference it is the reference, so this holds for every rule.
    if !similar(seed_px) {
        return None;
    }
    let mut marks = vec![0u8; w * h];
    let (mut bx0, mut by0, mut bx1, mut by1) = (usize::MAX, usize::MAX, 0usize, 0usize);
    if contiguous {
        // Span fill: fill a run, then scan the rows above and below it for new seeds.
        let mut stack = vec![((seed.0 - area.x0) as usize, (seed.1 - area.y0) as usize)];
        while let Some((x, y)) = stack.pop() {
            let row = y * w;
            if marks[row + x] != 0 {
                continue;
            }
            let (mut l, mut r) = (x, x);
            while l > 0 && marks[row + l - 1] == 0 && similar(img[row + l - 1]) && inside(row + l - 1) {
                l -= 1;
            }
            while r + 1 < w && marks[row + r + 1] == 0 && similar(img[row + r + 1]) && inside(row + r + 1) {
                r += 1;
            }
            marks[row + l..=row + r].fill(255);
            (bx0, bx1, by0, by1) = (bx0.min(l), bx1.max(r), by0.min(y), by1.max(y));
            for ny in [y.wrapping_sub(1), y + 1] {
                if ny >= h {
                    continue;
                }
                let nrow = ny * w;
                let mut in_run = false;
                for nx in l..=r {
                    let ok = marks[nrow + nx] == 0 && similar(img[nrow + nx]) && inside(nrow + nx);
                    if ok && !in_run {
                        stack.push((nx, ny));
                    }
                    in_run = ok;
                }
            }
        }
    } else {
        let scan = |y: usize, row: &mut [u8]| -> Option<(usize, usize)> {
            let mut span: Option<(usize, usize)> = None;
            for (x, m) in row.iter_mut().enumerate() {
                if similar(img[y * w + x]) {
                    *m = 255;
                    span = Some(span.map_or((x, x), |(a, _)| (a, x)));
                }
            }
            span
        };
        #[cfg(any())]
        let spans: Vec<Option<(usize, usize)>> = {
            use rayon::prelude::*;
            marks.par_chunks_mut(w).enumerate().map(|(y, row)| scan(y, row)).collect()
        };
        #[cfg(all())]
        let spans: Vec<Option<(usize, usize)>> = marks.chunks_mut(w).enumerate().map(|(y, row)| scan(y, row)).collect();
        for (y, sp) in spans.iter().enumerate() {
            if let Some((a, b)) = sp {
                (bx0, bx1, by0, by1) = (bx0.min(*a), bx1.max(*b), by0.min(y), by1.max(y));
            }
        }
    }
    if bx0 == usize::MAX {
        return None;
    }
    // One pixel of fringe for anti-aliasing, clamped to the area.
    let pad = anti_alias as usize;
    let (x0, y0) = (bx0.saturating_sub(pad), by0.saturating_sub(pad));
    let (x1, y1) = ((bx1 + 1 + pad).min(w), (by1 + 1 + pad).min(h));
    let bw = x1 - x0;
    let at = |x: usize, y: usize| marks[y * w + x];
    let mut mask = vec![0u8; bw * (y1 - y0)];
    let fill_row = |yy: usize, out: &mut [u8]| {
        let y = y0 + yy;
        for (xx, o) in out.iter_mut().enumerate() {
            let x = x0 + xx;
            let v = at(x, y);
            *o = v;
            // Same rule as `magic_wand`: the region stays fully selected; a pixel just outside
            // it gets a fringe by how far its colour is past the tolerance.
            if anti_alias && v == 0 && touches_region(x, y, w, h, |nx, ny| at(nx, ny) != 0) {
                let p = img[y * w + x];
                *o = fringe_coverage((distance.rgb(p, target) - tol) as f32, f32::from(p[3].min(target[3])));
            }
        }
    };
    #[cfg(any())]
    {
        use rayon::prelude::*;
        mask.par_chunks_mut(bw).enumerate().for_each(|(yy, row)| fill_row(yy, row));
    }
    #[cfg(all())]
    mask.chunks_mut(bw).enumerate().for_each(|(yy, row)| fill_row(yy, row));
    let bbox = Rect::new(area.x0 + x0 as i32, area.y0 + y0 as i32, area.x0 + x1 as i32, area.y0 + y1 as i32);
    Some(Region { bbox, mask })
}
