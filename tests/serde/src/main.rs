// Says what serde_json does with each text, for comparing with BloodDB's reader. Each line of the
// input is the name of a type and a text, written as a JSON string. `compare.py` runs this and
// `src/tools/json_echo.blood`, which has the same types, on the same lines.
use serde::{Deserialize, Serialize};

#[derive(Deserialize, Serialize, Debug)]
#[serde(rename_all = "snake_case")]
enum Shade { DarkRed, Blue, #[serde(rename = "very-green", alias = "vg", alias = "vgreen")] Green }

#[derive(Deserialize, Serialize, Debug)]
struct Small { size: usize, shade: Option<Shade> }

#[derive(Deserialize, Serialize, Debug)]
#[serde(untagged)]
enum Either { Number(usize), Text(String), Small(Small), List(Vec<Either>) }

fn ten() -> usize { 10 }
fn yes() -> bool { true }

#[derive(Deserialize, Serialize, Debug)]
struct Big {
    #[serde(alias = "with_names")] names: Vec<String>,
    #[serde(default = "ten")] limit: usize,
    #[serde(skip_serializing_if = "Option::is_none")] small: Option<Small>,
    either: Option<Either>,
    #[serde(default = "yes")] is_on: bool,
}

#[derive(Deserialize, Serialize, Debug)]
#[serde(deny_unknown_fields)]
struct Strict {
    #[serde(skip_serializing_if = "Option::is_none")] a: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")] b: Option<f32>,
}

#[derive(Deserialize, Serialize, Debug)]
struct Inner { limit: usize, name: Option<String>, small: Option<Small> }

#[derive(Deserialize, Serialize, Debug)]
struct Flat { #[serde(flatten)] internal: Inner, shard_key: Option<u32> }

fn say<'a, T: Deserialize<'a> + Serialize>(text: &'a str) -> String {
    match serde_json::from_str::<T>(text) {
        Ok(x) => format!("ok {}", serde_json::to_string(&x).unwrap()),
        Err(e) => format!("no {e}"),
    }
}

fn main() {
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        let (kind, quoted) = line.split_once(' ').unwrap();
        let text: String = serde_json::from_str(quoted).unwrap();
        let said = match kind {
            "Big" => say::<Big>(&text),
            "Strict" => say::<Strict>(&text),
            "Either" => say::<Either>(&text),
            "Flat" => say::<Flat>(&text),
            "Any" => say::<serde_json::Value>(&text),
            "Bits64" => serde_json::to_string(&f64::from_bits(u64::from_str_radix(&text, 16).unwrap())).unwrap(),
            "Bits32" => serde_json::to_string(&f32::from_bits(u32::from_str_radix(&text, 16).unwrap())).unwrap(),
            "Quote" => format!("{text:?}"),
            _ => panic!("unknown kind {kind}"),
        };
        println!("{}", serde_json::to_string(&said).unwrap());
    }
}
