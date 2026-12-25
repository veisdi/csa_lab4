import json
import struct
from pathlib import Path

import pytest

from golden_trace import compact_trace, memory_changes
from linker import listing
from machine import Machine
from microcode import ROM
from translator import assemble, assemble_object

CASES = [
    ("pairwise_add_sub", [3, -5, 2, 100, -40, 7, 7], [-3, -7, 60, 140, 14, 0]),
    ("four_lane_mac", [1, 1, 2, 3, 4, 5, 6, 7, 8], [5, 12, 21, 32]),
    ("pairwise_add_sub", [0], []),
    ("four_lane_mac", [-1], [-1]),
    ("pairwise_add_sub", [1, 2147483647, 1], [-858993460]),
    ("four_lane_mac", [257], [-1]),
]


def run_stream(base, kind, values):
    paths = [f"examples/{base}_{kind}_stream.asm", "examples/numeric.asm"]
    code, data = assemble(paths)
    inp = "".join(f"{v}\n" for v in values).encode()
    m = Machine(code, data, inp)
    output = m.run(500000)
    assert m.halted
    return m, output, code, data


@pytest.mark.parametrize("base,values,expected", CASES)
@pytest.mark.parametrize("kind", ["scalar", "vector"])
def test_stream(base, values, expected, kind):
    _, output, _, _ = run_stream(base, kind, values)
    assert output == "".join(f"{v}\n" for v in expected).encode()


@pytest.mark.parametrize("path", sorted(Path("golden").glob("stream_*.json")))
def test_stream_golden(path):
    g = json.loads(path.read_text())
    m, output, code, data = run_stream(g["base"], g["kind"], g["values"])
    assert output.hex() == g["output"]
    assert code.hex() == g["code"] and data.hex() == g["data"]
    paths = [f"examples/{g['base']}_{g['kind']}_stream.asm", "examples/numeric.asm"]
    assert {p: Path(p).read_text() for p in paths} == g["sources"]
    assert (
        listing([assemble_object(p) for p in paths], code).splitlines() == g["listing"]
    )
    assert str(m.stop_reason) == g["stop_reason"]
    assert m.ticks == g["ticks"] and compact_trace(m.trace) == g["trace"]
    assert m.instructions == g["instructions"]
    assert memory_changes(data, m.mem) == g["memory_changes"]
    assert g["parameters"] == {
        "tick_limit": 500000,
        "input_port": 0xFFF0,
        "output_port": 0xFFF4,
    }


def test_rom_binary():
    assert Path("microcode.bin").read_bytes() == struct.pack(f"<{len(ROM)}H", *ROM)


def test_whitespace():
    m = Machine(
        *assemble(["examples/is_prime.asm", "examples/numeric.asm"]), b" \t283\n"
    )
    assert m.run() == b"1" and m.halted
