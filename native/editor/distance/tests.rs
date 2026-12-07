use super::*;

fn brute(inside: &[bool], w: usize, h: usize) -> Vec<f32> {
    let sites: Vec<_> = inside.iter().enumerate().filter(|(_, b)| **b).map(|(i, _)| (i % w, i / w)).collect();
    (0..w * h)
        .map(|i| {
            sites
                .iter()
                .map(|&(x, y)| {
                    let dx = (i % w) as f64 - x as f64;
                    let dy = (i / w) as f64 - y as f64;
                    (dx * dx + dy * dy).sqrt() as f32
                })
                .fold(EMPTY_DISTANCE, f32::min)
        })
        .collect()
}

#[test]
fn matches_brute_force_for_every_small_mask() {
    for (w, h) in [(1, 1), (1, 8), (8, 1), (3, 3), (4, 3)] {
        for bits in 0u64..1 << (w * h) {
            let inside: Vec<_> = (0..w * h).map(|i| bits & (1 << i) != 0).collect();
            assert_eq!(edt(&inside, w, h), brute(&inside, w, h), "{w}x{h}: {bits}");
        }
    }
}

#[test]
fn rectangular_and_partial_bands_match_the_previous_transform() {
    for (w, h) in [(1, 101), (101, 1), (17, 33), (73, 65), (9, 255), (513, 137)] {
        for kind in 0..4 {
            let inside: Vec<_> = (0..w * h)
                .map(|i| match kind {
                    0 => false,
                    1 => true,
                    2 => i == 0 || i == w * h - 1,
                    _ => (i * 101 + i / w * 37) % 29 == 0,
                })
                .collect();
            assert_eq!(edt(&inside, w, h), old_edt(&inside, w, h));
        }
    }
}

#[test]
fn large_coordinates_keep_nearby_parabolas_distinct() {
    // Adjacent sites late in a PSB-sized row lost their half-pixel boundaries when
    // the previous transform subtracted f32 coordinate squares.
    for (w, h) in [(65_537, 2), (2, 65_537)] {
        let mut inside = vec![false; w * h];
        if w > h {
            inside[w - 3] = true;
            inside[w - 2] = true;
            inside[2 * w - 1] = true;
        } else {
            inside[(h - 3) * w] = true;
            inside[(h - 2) * w] = true;
            inside[h * w - 1] = true;
        }
        assert_eq!(edt(&inside, w, h), brute(&inside, w, h));
    }
}

#[test]
fn selected_pixels_stay_at_zero_past_coordinate_4096() {
    let inside = vec![true; 6000];
    assert_eq!(edt(&inside, 6000, 1), vec![0.0; 6000]);
    assert!(old_edt(&inside, 6000, 1).iter().any(|d| *d != 0.0), "the previous transform reproduces the regression");
}

#[test]
fn inconsistent_and_empty_dimensions_do_not_panic() {
    for (mask, w, h) in
        [(&[][..], 0, 0), (&[][..], 1, 0), (&[][..], 0, 1), (&[][..], 1, 1), (&[true][..], 2, 1), (&[true, false][..], 1, 1), (&[][..], usize::MAX, 2)]
    {
        assert!(edt(mask, w, h).is_empty());
    }
}

/// 1D squared distance transform (Felzenszwalb & Huttenlocher).
fn old_dt1(f: &[f32], out: &mut [f32], v: &mut [usize], z: &mut [f32]) {
    let n = f.len();
    let mut k = 0usize;
    v[0] = 0;
    z[0] = f32::NEG_INFINITY;
    z[1] = f32::INFINITY;
    for q in 1..n {
        loop {
            let p = v[k];
            let s = ((f[q] + (q * q) as f32) - (f[p] + (p * p) as f32)) / (2.0 * (q as f32 - p as f32));
            if s <= z[k] && k > 0 {
                k -= 1;
                continue;
            }
            if s <= z[k] {
                v[0] = q;
                z[0] = f32::NEG_INFINITY;
                z[1] = f32::INFINITY;
                break;
            }
            k += 1;
            v[k] = q;
            z[k] = s;
            z[k + 1] = f32::INFINITY;
            break;
        }
    }
    k = 0;
    for (q, o) in out.iter_mut().enumerate() {
        while z[k + 1] < q as f32 {
            k += 1;
        }
        let d = q as f32 - v[k] as f32;
        *o = d * d + f[v[k]];
    }
}

/// Euclidean distance to the nearest `true` pixel.
fn old_edt(inside: &[bool], w: usize, h: usize) -> Vec<f32> {
    let mut g: Vec<f32> = inside.iter().map(|&b| if b { 0.0 } else { 1e20 }).collect();
    let n = w.max(h).max(1);
    let (mut f, mut o, mut v, mut z) = (vec![0.0; n], vec![0.0; n], vec![0usize; n], vec![0.0f32; n + 1]);
    for x in 0..w {
        for y in 0..h {
            f[y] = g[y * w + x];
        }
        old_dt1(&f[..h], &mut o[..h], &mut v, &mut z);
        for y in 0..h {
            g[y * w + x] = o[y];
        }
    }
    for y in 0..h {
        f[..w].copy_from_slice(&g[y * w..(y + 1) * w]);
        old_dt1(&f[..w], &mut o[..w], &mut v, &mut z);
        for x in 0..w {
            g[y * w + x] = o[x].sqrt();
        }
    }
    g
}
