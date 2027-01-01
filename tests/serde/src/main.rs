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

#[derive(Deserialize)]
struct SpanText { a: usize, b: Option<usize> }

/// A value whose fields can contradict each other.
#[derive(Deserialize, Serialize, Debug)]
#[serde(try_from = "SpanText")]
struct Span { a: usize, b: Option<usize> }

impl TryFrom<SpanText> for Span {
    type Error = String;
    fn try_from(s: SpanText) -> Result<Span, String> {
        if s.b.is_some_and(|b| s.a > b) { Err(format!("{} is after {}", s.a, s.b.unwrap())) } else { Ok(Span { a: s.a, b: s.b }) }
    }
}

#[derive(Deserialize, Serialize, Debug)]
struct Spans { names: Vec<Span>, small: Option<Vec<Vec<Span>>>, either: Option<Span> }

fn say<'a, T: Deserialize<'a> + Serialize>(text: &'a str) -> String {
    match serde_json::from_str::<T>(text) {
        Ok(x) => format!("ok {}", serde_json::to_string(&x).unwrap()),
        Err(e) => format!("no {e}"),
    }
}

/// How Qdrant reads a date (`DateTimePayloadType::from_str` in `lib/segment/src/types.rs`).
fn date(s: &str) -> String {
    use chrono::{DateTime, NaiveDate, NaiveDateTime, SubsecRound, Utc};
    let with_offset = DateTime::parse_from_rfc3339(s)
        .or_else(|_| s.parse())
        .or_else(|_| DateTime::parse_from_str(s, "%Y-%m-%dT%H:%M:%S%.f%#z"))
        .or_else(|_| DateTime::parse_from_str(s, "%Y-%m-%d %H:%M:%S%.f%#z"));
    let without = || {
        NaiveDateTime::parse_from_str(s, "%Y-%m-%dT%H:%M:%S%.f")
            .or_else(|_| NaiveDateTime::parse_from_str(s, "%Y-%m-%d %H:%M:%S%.f"))
            .or_else(|_| NaiveDateTime::parse_from_str(s, "%Y-%m-%dT%H:%M"))
            .or_else(|_| NaiveDateTime::parse_from_str(s, "%Y-%m-%d %H:%M"))
            .or_else(|_| NaiveDate::parse_from_str(s, "%Y-%m-%d").map(Into::into))
    };
    let found: Option<DateTime<Utc>> = with_offset.map(DateTime::<Utc>::from).ok().or_else(|| without().ok().map(|d| d.and_utc()));
    match found {
        // As Qdrant's date index does, which makes 23:59:60 the start of the next minute.
        Some(d) => { let d = DateTime::<Utc>::from_timestamp_micros(d.trunc_subsecs(6).timestamp_micros()).unwrap(); format!("ok {} {}", d.timestamp_micros(), serde_json::to_string(&d.to_rfc3339_opts(chrono::SecondsFormat::AutoSi, true)).unwrap()) }
        None => "no".into(),
    }
}

/// How Qdrant reads an id in a path (`ExtendedPointId::from_str`).
fn id(s: &str) -> String {
    if let Ok(n) = s.parse::<u64>() { return format!("ok {n}"); }
    match s.parse::<uuid::Uuid>() { Ok(u) => format!("ok {u}"), Err(_) => "no".into() }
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
            "Spans" => say::<Spans>(&text),
            "Span" => say::<Span>(&text),
            "Flat" => say::<Flat>(&text),
            "Date" => date(&text),
            "Id" => id(&text),
            "Any" => say::<serde_json::Value>(&text),
            "Bits64" => serde_json::to_string(&f64::from_bits(u64::from_str_radix(&text, 16).unwrap())).unwrap(),
            "Bits32" => serde_json::to_string(&f32::from_bits(u32::from_str_radix(&text, 16).unwrap())).unwrap(),
            "Plain64" => f64::from_bits(u64::from_str_radix(&text, 16).unwrap()).to_string(),
            "Plain32" => f32::from_bits(u32::from_str_radix(&text, 16).unwrap()).to_string(),
            "Quote" => format!("{text:?}"),
            _ => panic!("unknown kind {kind}"),
        };
        println!("{}", serde_json::to_string(&said).unwrap());
    }
}
