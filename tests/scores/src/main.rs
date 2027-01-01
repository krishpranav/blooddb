//! Prints the scores that Qdrant's own functions give for repeatable vectors.
//!
//! The functions are Qdrant's files, included as they are. Only what they import is replaced by small
//! stand-ins. `src/tools/scores_echo.blood` prints the same table for BloodDB, and the two must be equal.
#![allow(dead_code, unused_imports)]
use half::f16;

mod data_types { pub mod vectors { pub type DenseVector = Vec<f32>; pub type VectorElementType = f32; } }
mod spaces {
    pub mod tools {
        // From lib/segment/src/spaces/tools.rs.
        pub fn is_length_zero_or_normalized(length: f32) -> bool { length < f32::EPSILON || (length - 1.0).abs() <= 1.0e-6 }
        pub fn normalize_with_f64(mut vector: Vec<f32>) -> Vec<f32> {
            let length = vector.iter().map(|&x| f64::from(x).powi(2)).sum::<f64>().sqrt();
            for x in &mut vector { *x = (f64::from(*x) / length) as f32; }
            vector
        }
    }
    pub mod simple {
        // From lib/segment/src/spaces/simple.rs, used for fewer than 16 numbers.
        pub fn euclid_similarity(v1: &[f32], v2: &[f32]) -> f32 { -v1.iter().zip(v2).map(|(a, b)| (a - b).powi(2)).sum::<f32>() }
        pub fn manhattan_similarity(v1: &[f32], v2: &[f32]) -> f32 { -v1.iter().zip(v2).map(|(a, b)| (a - b).abs()).sum::<f32>() }
        pub fn dot_similarity(v1: &[f32], v2: &[f32]) -> f32 { v1.iter().zip(v2).map(|(a, b)| a * b).sum() }
        pub fn cosine_preprocess(vector: Vec<f32>) -> Vec<f32> {
            let mut length: f32 = vector.iter().map(|x| x * x).sum();
            if length.is_infinite() { return super::tools::normalize_with_f64(vector); }
            if super::tools::is_length_zero_or_normalized(length) { return vector; }
            length = length.sqrt();
            vector.iter().map(|x| x / length).collect()
        }
    }
    pub mod simple_neon { include!(concat!(env!("QDRANT"), "/lib/segment/src/spaces/simple_neon.rs")); }
    pub mod whole {
        pub mod cosine { include!(concat!(env!("QDRANT"), "/lib/segment/src/spaces/metric_uint/neon/cosine.rs")); }
        pub mod dot { include!(concat!(env!("QDRANT"), "/lib/segment/src/spaces/metric_uint/neon/dot.rs")); }
        pub mod euclid { include!(concat!(env!("QDRANT"), "/lib/segment/src/spaces/metric_uint/neon/euclid.rs")); }
        pub mod manhattan { include!(concat!(env!("QDRANT"), "/lib/segment/src/spaces/metric_uint/neon/manhattan.rs")); }
    }
}
use spaces::{simple, simple_neon, whole};

unsafe extern "C" {
    fn dotProduct_half_4x4(a: *const f16, b: *const f16, n: u32) -> f32;
    fn euclideanDist_half_4x4(a: *const f16, b: *const f16, n: u32) -> f32;
    fn manhattanDist_half_4x4(a: *const f16, b: *const f16, n: u32) -> f32;
}

fn numbers(seed: u64, count: usize) -> Vec<f32> {
    let mut state = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
    (0..count)
        .map(|_| {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            ((state >> 40) as f64 / 8388608.0 - 1.0) as f32
        })
        .collect()
}

fn show(kind: &str, n: usize, x: f32) { println!("{kind} {n} {:08x}", x.to_bits()); }

fn main() {
    for n in (1..=130).chain([200, 256, 384, 768, 1000, 1024, 1536]) {
        let (a, b) = (numbers(n as u64 * 2 + 1, n), numbers(n as u64 * 2 + 2, n));
        let long = n >= 16;
        unsafe {
            show("dot", n, if long { simple_neon::dot_similarity_neon(&a, &b) } else { simple::dot_similarity(&a, &b) });
            show("euclid", n, if long { simple_neon::euclid_similarity_neon(&a, &b) } else { simple::euclid_similarity(&a, &b) });
            show("manhattan", n, if long { simple_neon::manhattan_similarity_neon(&a, &b) } else { simple::manhattan_similarity(&a, &b) });
            for scale in [1.0f32, 1.0e-9, 9.0e24, 0.0] {
                let v: Vec<f32> = a.iter().map(|x| x * scale).collect();
                let v = if long { simple_neon::cosine_preprocess_neon(v) } else { simple::cosine_preprocess(v) };
                let sum = v.iter().fold(0u32, |sum, x| sum.wrapping_mul(31).wrapping_add(x.to_bits()));
                println!("scaled {n} {sum:08x}");
            }
            let (x, y): (Vec<f16>, Vec<f16>) = (a.iter().map(|x| f16::from_f32(*x)).collect(), b.iter().map(|x| f16::from_f32(*x)).collect());
            let plain = |f: fn(f32, f32) -> f32| x.iter().zip(&y).map(|(a, b)| f(a.to_f32(), b.to_f32())).sum::<f32>();
            show("half dot", n, if long { dotProduct_half_4x4(x.as_ptr(), y.as_ptr(), n as u32) } else { plain(|a, b| a * b) });
            show("half euclid", n, if long { -euclideanDist_half_4x4(x.as_ptr(), y.as_ptr(), n as u32) } else { -plain(|a, b| (a - b).powi(2)) });
            show("half manhattan", n, if long { -manhattanDist_half_4x4(x.as_ptr(), y.as_ptr(), n as u32) } else { -plain(|a, b| (a - b).abs()) });
            let (x, y): (Vec<u8>, Vec<u8>) = (a.iter().map(|x| ((x + 1.0) * 140.0) as u8).collect(), b.iter().map(|x| ((x + 1.0) * 140.0) as u8).collect());
            show("whole dot", n, whole::dot::neon_dot_similarity_bytes(&x, &y));
            show("whole euclid", n, whole::euclid::neon_euclid_similarity_bytes(&x, &y));
            show("whole manhattan", n, whole::manhattan::neon_manhattan_similarity_bytes(&x, &y));
            show("whole cosine", n, whole::cosine::neon_cosine_similarity_bytes(&x, &y));
        }
    }
}
