import json
import struct
from pathlib import Path

import pytest

from golden_trace import compact_trace, memory_changes
from linker import listing
from machine import Machine
from translator import assemble, assemble_object


def execute(name, data):
    paths = [f"examples/{name}.asm"]
    if name in ("sort", "is_prime", "double_precision", "format_string"):
        paths.append("examples/numeric.asm")
    code, initial = assemble(paths)
    m = Machine(code, initial, data)
    output = m.run(500000)
    assert m.halted
    return m, output, paths, code, initial


@pytest.mark.parametrize(
    "name,data,expected",
    [
        ("hello_user_name", b"Alice\n", b"What is your name?\nHello, Alice!\n"),
        ("hello_user_name", b"\n", b"What is your name?\nHello, !\n"),
        ("sort", b"3\n-2\n1\n3\n0\n\0", b"-2\n0\n1\n3\n3\n\0"),
        ("sort", b"\0", b"\0"),
        ("sort", b"0\n\0", b"0\n\0"),
        ("sort", b"x\n\0", b"ERR\0"),
        ("sort", b"2147483647\n-2147483648\n\0", b"-2147483648\n2147483647\n\0"),
        ("is_prime", b"-1\n", b"-1"),
        ("is_prime", b"0\n", b"-1"),
        ("is_prime", b"1\n", b"0"),
        ("is_prime", b"2\n", b"1"),
        ("is_prime", b"283\n", b"1"),
        ("is_prime", b"284\n", b"0"),
        ("is_prime", b"2147483648\n", b"-1"),
        ("format_string", b"Foo %d bar %d\n232\n43\n", b"Foo 232 bar 43"),
        ("format_string", b"%5d\n42\n", b"   42"),
        ("format_string", b"%-5d\n42\n", b"42   "),
        ("format_string", b"%d\n-2147483648\n", b"-2147483648"),
        ("format_string", b"%d\n2147483648\n", b"-1"),
        ("format_string", b"%d\nx\n", b"-1"),
        ("format_string", b"before %d after %d\n11\nx\n", b"-1"),
        ("format_string", b"%07d%%%d\n-42\n0\n", b"-000042%0"),
        ("format_string", b"%d" * 16 + b"\n" + b"1\n" * 16, b"1" * 16),
        ("format_string", b"%5000d\n42\n", b" " * 4998 + b"42"),
        ("format_string", b"%2147483648d\n42\n", b"-1"),
        ("format_string", b"Just text\n", b"Just text"),
        ("format_string", b"100%\n", b"100%"),
        ("format_string", b"%%\n", b"%%"),
        ("format_string", b"%q\n", b"%q"),
        ("format_string", b"%%d\n12\n", b"-1"),
        ("format_string", b"%%%d\n12\n", b"%12"),
        ("format_string", b"%d\n", b""),
        ("format_string", b"a" * 33 + b"\n", b"-1"),
    ],
)
def test_program(name, data, expected):
    assert execute(name, data)[1] == expected


@pytest.mark.parametrize(
    "data,words,expected",
    [
        (b"2147483647\n2147483647\n2\n0\n", (0, 1), b"0000000100000000\n"),
        (b"-1\n0\n", (0xFFFFFFFF, 0xFFFFFFFF), b"ffffffffffffffff\n"),
        (b"1\n-1\n0\n", (0, 0), b"0000000000000000\n"),
        (
            b"-2147483648\n-2147483648\n-1\n0\n",
            (0xFFFFFFFF, 0xFFFFFFFE),
            b"fffffffeffffffff\n",
        ),
    ],
)
def test_double(data, words, expected):
    m, output, *_ = execute("double_precision", data)
    assert struct.unpack_from("<II", m.mem) == words
    assert output == expected


@pytest.mark.parametrize("path", sorted(Path("golden").glob("algorithm_*.json")))
def test_golden(path):
    g = json.loads(path.read_text())
    m, output, paths, code, initial = execute(g["name"], bytes.fromhex(g["input"]))
    assert {p: Path(p).read_text() for p in paths} == g["sources"]
    assert code.hex() == g["code"]
    assert initial.hex() == g["data"]
    assert output.hex() == g["output"]
    assert (
        listing([assemble_object(p) for p in paths], code).splitlines() == g["listing"]
    )
    assert str(m.stop_reason) == g["stop_reason"]
    assert m.ticks == g["ticks"]
    assert m.instructions == g["instructions"]
    assert memory_changes(initial, m.mem) == g["memory_changes"]
    assert g["parameters"] == {
        "tick_limit": 500000,
        "input_port": 0xFFF0,
        "output_port": 0xFFF4,
    }
    assert compact_trace(m.trace) == g["trace"]
    assert m.mem[: len(bytes.fromhex(g["memory_prefix"]))].hex() == g["memory_prefix"]
