"""Compares BloodDB's JSON reader with Rust's serde_json, which Qdrant uses.

    python3 tests/serde/compare.py [HOW_MANY_RANDOM_TEXTS] [SEED]

Both programs get the texts in cases.txt and random ones, most of them broken, and have to give the
same answers: the same value written the same way, or the same error at the same position.
"""

import json
import random
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
VALUES = [
    "null", "true", "false", "0", "1", "-1", "7", "1.5", "-0", "-0.0", "1e3", "1E-3", "4294967295", "4294967296",
    "18446744073709551615", "18446744073709551616", "-9223372036854775808", "-9223372036854775809", "0.1", "1e400", "01", "1.", "-",
    '""', '"a"', '"blue"', '"pink"', '"vg"', '"dark_red"', r'"\u00e9\n"', r'"\ud83d\ude00"', r'"\ud83d"', r'"\udc00"', '"é"', r'"\x"',
    "[]", "{}", "[1]", '["a","b"]', "[[1,[2]],{}]", '{"size":3}', '{"size":3,"shade":"blue"}', '{"shade":{"blue":null}}', "[null]",
    '{"a":1,"b":2,"a":3}', '{"b":[1],"a":{"a":1},"b":[2],"c":0,"a":5}', "nul", "tru", "", '"', "[", "{", '{"a"', "[1,", " 5 ", "\t[ 1 , 2 ]\n",
]
KEYS = ["names", "with_names", "limit", "small", "either", "is_on", "size", "shade", "a", "b", "c", "name", "shard_key", r"n\u0061mes", "é"]
NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?")
PIECES = list('{}[]",:\\ \n0123456789.eE+-') + ["null", "true", '"a"', '"limit"', "\\u00", "\\n", "\x01", "é", "\U0001f600"]


def value(depth: int = 0) -> str:
    roll = random.random()
    if depth < 3 and roll < 0.2:
        return thing(depth + 1)
    if depth < 3 and roll < 0.3:
        return "[" + ",".join(value(depth + 1) for _ in range(random.randrange(4))) + "]"
    if roll < 0.4:
        return repr(random.choice([random.random(), random.uniform(-1e6, 1e6), random.uniform(-1, 1) * 10.0 ** random.randrange(-300, 300)]))
    if roll < 0.45:
        return str(random.randrange(-(2**66), 2**66) >> random.randrange(66))
    return random.choice(VALUES)


def thing(depth: int = 0) -> str:
    space = random.choice(["", "", "", " ", "\n"])
    pairs = [f'{space}"{random.choice(KEYS)}"{space}:{space}{value(depth)}{space}' for _ in range(random.randrange(6))]
    return "{" + ",".join(pairs) + "}"


def damaged(text: str) -> str:
    for _ in range(random.choice([0, 0, 1, 1, 2, 3])):
        at = random.randrange(len(text) + 1)
        until = min(len(text), at + random.choice([0, 0, 1, 1, 2, 5]))
        text = text[:at] + random.choice(["", random.choice(PIECES)]) + text[until:]
    return text


def date() -> str:
    """Something like a date, in the many forms that chrono takes, and in some that it doesn't."""
    def digits(least: int, most: int) -> str:
        n = str(random.randrange(least, most + 1))
        return n.zfill(random.choice([1, 2, 2, 2, 2, 3])) if random.random() < 0.97 else ""
    space = lambda: random.choice(["", "", "", "", "", "", "", " ", "  ", "\t"])
    year = random.choice([str(random.randrange(1, 9999)).zfill(4), str(random.randrange(1900, 2100)), "0", "99", "-0044", "+12345", "262142", "+262143", "-262144"])
    text = year + space() + "-" + space() + digits(0, 13) + space() + "-" + space() + digits(0, 32)
    if random.random() < 0.85:
        text += random.choice(["T", "T", "T", " ", "t", "  ", "", "x"]) + space() + digits(0, 24) + space() + ":" + space() + digits(0, 60)
        if random.random() < 0.85:
            text += space() + ":" + space() + digits(0, 61)
            if random.random() < 0.5:
                text += "." + "".join(random.choice("0123456789") for _ in range(random.randrange(12)))
        text += space() + random.choice(["", "", "Z", "Z", "z", "UTC", "utc", "+01:00", "-0130", "+01", "+5", "\u221203:00", "+25:00", "+99:59", "+01:60", "+ 01:00", "+01 :00", "+01: 00", "-00:00", "+01:0"])
    return space() + text + space()


def id_text() -> str:
    u = f"{random.getrandbits(128):032x}"
    forms = [u, f"{u[:8]}-{u[8:12]}-{u[12:16]}-{u[16:20]}-{u[20:]}", str(random.getrandbits(random.randrange(1, 70)))]
    text = random.choice(forms)
    return random.choice([text, text, text.upper(), "{" + text + "}", "urn:uuid:" + text, "+" + text, "0" + text, "{" + text, text + "-"])


def spans() -> str:
    """An object with lists of values that are sometimes refused after they were read."""
    space = lambda: random.choice(["", "", "", " ", "\n"])
    span = lambda: f'{{"a":{random.randrange(4)}{space()},{space()}"b":{random.choice(["1", "2", "3", "null", VALUES[random.randrange(12)]])}}}'
    many = lambda f: space() + "[" + ",".join(space() + f() + space() for _ in range(random.randrange(4))) + "]" + space()
    pairs = [f'"names":{many(span)}', f'"small":{many(lambda: many(span))}', f'"either":{span()}']
    random.shuffle(pairs)
    return "{" + ",".join(pairs[: random.choice([1, 2, 3, 3])]) + "}"


def number() -> tuple[str, str]:
    """A number as its bits, often one that two short decimals are equally close to."""
    size, form, whole = random.choice([(64, "d", "Q"), (32, "f", "I")])
    bits = random.getrandbits(size)
    if random.random() < 0.5:
        x = random.choice([-1, 1]) * random.randrange(1, 2 ** random.randrange(1, 25)) * 2.0 ** random.randrange(-60, 40)
        bits = struct.unpack(whole, struct.pack(form, x))[0]
    return f"{random.choice(['Bits', 'Plain'])}{size}", f"{bits:x}"


def random_question() -> tuple[str, str]:
    roll = random.random()
    if roll > 0.9:
        return "Date", date() if roll < 0.98 else damaged(date())
    if roll > 0.87:
        return "Id", id_text() if roll < 0.89 else damaged(id_text())
    if roll < 0.2:
        return number()
    if roll < 0.22:
        return "Quote", "".join(random.choice(["a", "é", '"', "'", "\\", "\n", "\t", "\r", "\0", "\x01", "\x1f", "\x7f", "/"]) for _ in range(6))
    if roll < 0.35:
        return "Spans", spans() if roll < 0.28 else damaged(spans())
    kind = random.choice(["Big", "Strict", "Either", "Flat", "Any"])
    return kind, damaged(thing() if kind != "Either" and random.random() < 0.9 else value())


def answers(command: list[str], **more) -> list[str]:
    done = subprocess.run(command, capture_output=True, **more)
    if done.returncode != 0:
        sys.exit(f"{command[0]} failed: {done.stderr.decode()[-2000:]}")
    return [json.loads(line) for line in done.stdout.decode().split("\n") if line]


def is_expected(question: str, text: str, mine: str, theirs: str) -> bool:
    """Whether BloodDB means to differ here."""
    if question[:4] in ("Bits", "Plai"):
        return False
    # serde takes a list of values for an object with fields. Nobody writes that on purpose, and it
    # makes Qdrant take the vectors [[1,2],[3,4]] for a sparse one.
    if "invalid type: sequence, expected struct" in mine or "[" in text and (question == "Either" or "enum Either" in mine):
        return True
    # Rust also escapes characters that can't be printed on their own.
    if "\\u{" in theirs:
        return True
    # Exponents of ten digits: serde_json stops in the middle of them.
    if "number out of range" in mine and "number out of range" in theirs:
        return True
    # serde_json is a bit off when it reads some numbers with many digits.
    a, b = NUMBER.split(mine), NUMBER.split(theirs)
    x, y = NUMBER.findall(mine), NUMBER.findall(theirs)
    return a == b and all(float(p) == float(q) or abs(float(p) / float(q) - 1) < 1e-15 for p, q in zip(x, y))


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 20_000
    random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    fixed = [tuple(line.split(" ", 1)) for line in (HERE / "cases.txt").read_text().split("\n") if line]
    questions = fixed + [random_question() for _ in range(count)]
    lines = "".join(f"{kind} {json.dumps(text)}\n" for kind, text in questions).encode()
    with tempfile.NamedTemporaryFile() as file:
        file.write(lines)
        file.flush()
        mine = answers([str(ROOT / "build/json_echo"), file.name])
    theirs = answers([str(HERE / "target/release/serde-reference")], input=lines)
    assert len(mine) == len(theirs) == len(questions)
    wrong = [(q, a, b) for q, a, b in zip(questions, mine, theirs) if a != b and not is_expected(*q, a, b)]
    # Of several mistakes in an object with a flattened struct, serde finds others first.
    wrong = [(q, a, b) for q, a, b in wrong if q in fixed or q[0] != "Flat" or a.startswith("ok") or b.startswith("ok")]
    for (kind, text), a, b in wrong[:8]:
        print(f"{kind} {text!r}\n   blooddb {a}\n   serde  {b}")
    accepted = sum(b.startswith("ok") for b in theirs)
    print(f"{len(questions)} texts, {accepted} of them accepted: {len(wrong)} differences")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
