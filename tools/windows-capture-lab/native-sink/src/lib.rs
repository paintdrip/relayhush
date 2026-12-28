//! Pixel oracle for the test-owned Win32 pattern. Never emits or writes pixels.
pub const WIDTH: u32 = 512;
pub const HEIGHT: u32 = 320;
pub const PHASE_A: [[u8; 3]; 4] = [[240, 16, 16], [16, 240, 16], [16, 16, 240], [240, 240, 16]];
pub const PHASE_B: [[u8; 3]; 4] = [
    [16, 240, 240],
    [240, 16, 240],
    [240, 240, 16],
    [16, 16, 240],
];

pub fn matches_pattern(width: u32, height: u32, bgra: &[u8], pattern: [[u8; 3]; 4]) -> bool {
    if width != WIDTH || height != HEIGHT || bgra.len() != (WIDTH * HEIGHT * 4) as usize {
        return false;
    }
    for (index, rgb) in pattern.iter().enumerate() {
        let cx = width * (1 + 2 * (index as u32 % 2)) / 4;
        let cy = height * (1 + 2 * (index as u32 / 2)) / 4;
        let mut matched = 0;
        for dy in [-8_i32, -4, 0, 4, 8] {
            for dx in [-8_i32, -4, 0, 4, 8] {
                let x = (cx as i32 + dx) as u32;
                let y = (cy as i32 + dy) as u32;
                let offset = ((y * width + x) * 4) as usize;
                let p = &bgra[offset..offset + 3];
                if p[0].abs_diff(rgb[2]) <= 35
                    && p[1].abs_diff(rgb[1]) <= 35
                    && p[2].abs_diff(rgb[0]) <= 35
                {
                    matched += 1;
                }
            }
        }
        if matched < 22 {
            return false;
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_blank_stale_wrong_geometry_and_swapped_bgra() {
        // Pure verifier fixture only; not used by the native integration test.
        let mut bytes = vec![0; (WIDTH * HEIGHT * 4) as usize];
        assert!(!matches_pattern(WIDTH, HEIGHT, &bytes, PHASE_A));
        for y in 0..HEIGHT {
            for x in 0..WIDTH {
                let i = (x >= WIDTH / 2) as usize + 2 * (y >= HEIGHT / 2) as usize;
                let [r, g, b] = PHASE_A[i];
                let j = ((y * WIDTH + x) * 4) as usize;
                bytes[j..j + 4].copy_from_slice(&[b, g, r, 255]);
            }
        }
        assert!(matches_pattern(WIDTH, HEIGHT, &bytes, PHASE_A));
        assert!(!matches_pattern(WIDTH, HEIGHT, &bytes, PHASE_B));
        assert!(!matches_pattern(WIDTH + 2, HEIGHT, &bytes, PHASE_A));
        for p in bytes.as_chunks_mut::<4>().0 {
            p.swap(0, 2);
        }
        assert!(!matches_pattern(WIDTH, HEIGHT, &bytes, PHASE_A));
    }
}
