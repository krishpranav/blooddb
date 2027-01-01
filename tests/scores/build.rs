//! Compiles Qdrant's own C code for 16-bit floats, from the unmodified checkout.
fn main() {
    let folder = std::env::var("QDRANT").unwrap_or_else(|_| "../../../reference/qdrant".into());
    let folder = std::fs::canonicalize(folder).expect("Qdrant's sources").display().to_string();
    println!("cargo:rustc-env=QDRANT={folder}");
    let file = format!("{folder}/lib/segment/src/spaces/metric_f16/cpp/neon.c");
    println!("cargo:rerun-if-changed={file}");
    cc::Build::new().file(file).opt_level(3).flag("-march=armv8.2-a+fp16").compile("halves");
}
