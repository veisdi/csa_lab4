import json
import struct
from pathlib import Path

import pytest

from golden_trace import compact_trace, memory_changes
from linker import listing
from machine import Machine
from translator import assemble, assemble_object


def execute(name, values):
    path = f"examples/{name}.asm"
    code, data = assemble([path])
    initial = bytearray(data)
    struct.pack_into("<" + "i" * len(values), initial, 0, *values)
    m = Machine(code, bytes(initial))
    m.run(500000)
    assert m.halted
    offset = 4 + 256 * (8 if name.startswith("pairwise") else 32)
    count = struct.unpack_from("<I", m.mem, offset)[0]
    result = list(struct.unpack_from("<" + "i" * count, m.mem, offset + 4))
    return result, m, code, bytes(initial)


@pytest.mark.parametrize(
    "base,values,expected",
    [
        ("pairwise_add_sub", [0], []),
        ("pairwise_add_sub", [-1], [-1]),
        ("pairwise_add_sub", [3, -5, 2, 100, -40, 7, 7], [-3, -7, 60, 140, 14, 0]),
        ("pairwise_add_sub", [5] + [10, 3] * 5, [13, 7] * 5),
        ("pairwise_add_sub", [4] + [1, 2] * 3 + [2147483647, 1], [-858993460]),
        ("pairwise_add_sub", [1, -2147483648, 1], [-858993460]),
        ("pairwise_add_sub", [5] + [1, 2] * 4 + [2147483647, 1], [-858993460]),
        ("four_lane_mac", [0], []),
        ("four_lane_mac", [-1], [-1]),
        ("four_lane_mac", [1, 1, 2, 3, 4, 5, 6, 7, 8], [5, 12, 21, 32]),
        (
            "four_lane_mac",
            [2] + [1, 2, 3, 4, 10, 20, 30, 40, -1, -2, -3, -4, 5, 6, 7, 8],
            [10, 40, 90, 160, -5, -12, -21, -32],
        ),
        ("four_lane_mac", [1, 1, 2, 3, 2147483647, 1, 1, 1, 2], [-858993460]),
    ],
)
def test_algorithms(base, values, expected):
    for suffix in ("scalar", "vector"):
        assert execute(base + "_" + suffix, values)[0] == expected


@pytest.mark.parametrize(
    "op,expected",
    [
        ("VADD", [9, 9, 9, 9]),
        ("VSUB", [-7, -5, -3, -1]),
        ("VMUL", [8, 14, 18, 20]),
        ("VDIV", [0, 0, 0, 0]),
        ("VCMP", [0, 0, 0, 0]),
    ],
)
def test_vector_ops(tmp_path, op, expected):
    p = tmp_path / "v.asm"
    p.write_text(
        f".text\nVLOAD V0, 0\nVLOAD V1, 16\n{op} V0, V0, V1\nVSTORE V0, 32\nHALT\n.data\n.word 1,2,3,4,8,7,6,5\n.org 48\n"
    )
    m = Machine(*assemble([str(p)]))
    accesses = []
    while not m.halted:
        m.tick()
        if "DMEM" in m._ports:
            accesses.append(m.ticks)
    assert len(accesses) == 12
    assert list(struct.unpack_from("<4i", m.mem, 32)) == expected


@pytest.mark.parametrize(
    "op,first,second,expected",
    [
        ("VDIV", [-9, 9, -9, 9], [2, -2, -2, 2], [-4, -4, 4, 4]),
        ("VCMP", [3, -4, -1, 0], [3, 0, -1, 1], [-1, 0, -1, 0]),
    ],
)
def test_mixed_signed_lanes(tmp_path, op, first, second, expected):
    program = tmp_path / "mixed.asm"
    words = ", ".join(map(str, first + second))
    program.write_text(
        f".text\nVLOAD V0, 0\nVLOAD V1, 16\n{op} V0, V0, V1\n"
        f"VSTORE V0, 32\nHALT\n.data\n.word {words}\n.org 48\n"
    )
    machine = Machine(*assemble([str(program)]))
    machine.run()
    assert machine.halted
    assert list(struct.unpack_from("<4i", machine.mem, 32)) == expected


@pytest.mark.parametrize(
    "base,values,expected",
    [
        ("pairwise_add_sub", [64] + [10, 3] * 64, [13, 7] * 64),
        ("four_lane_mac", [8] + [1, 2, 3, 4, 5, 6, 7, 8] * 8, [5, 12, 21, 32] * 8),
    ],
)
def test_simd_speedup_on_complete_blocks(base, values, expected):
    scalar, scalar_machine, *_ = execute(f"{base}_scalar", values)
    vector, vector_machine, *_ = execute(f"{base}_vector", values)
    assert scalar == vector == expected
    assert vector_machine.ticks < scalar_machine.ticks


@pytest.mark.parametrize("path", sorted(Path("golden").glob("vector_*.json")))
def test_vector_golden(path):
    g = json.loads(path.read_text())
    result, m, code, data = execute(g["name"], g["input"])
    assert result == g["result"]
    assert code.hex() == g["code"] and data.hex() == g["data"]
    source = f"examples/{g['name']}.asm"
    assert {source: Path(source).read_text()} == g["sources"]
    assert listing([assemble_object(source)], code).splitlines() == g["listing"]
    assert str(m.stop_reason) == g["stop_reason"]
    assert bytes(m.output).hex() == g["output"]
    assert m.ticks == g["ticks"] and compact_trace(m.trace) == g["trace"]
    assert m.instructions == g["instructions"]
    assert memory_changes(data, m.mem) == g["memory_changes"]
    assert g["parameters"] == {
        "tick_limit": 500000,
        "input_port": 0xFFF0,
        "output_port": 0xFFF4,
    }
