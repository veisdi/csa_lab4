import struct
from pathlib import Path
from xml.etree import ElementTree

import pytest

from datapath import INPUT, OUTPUT, DataPath, calculate
from golden_trace import compact_trace
from machine import Machine
from microcode import ROM
from translator import assemble


def test_runtime_rom():
    m = Machine(*assemble(["examples/hello.asm"]))
    assert m.cu.rom == ROM
    assert struct.pack(f"<{len(ROM)}H", *m.cu.rom) == Path("microcode.bin").read_bytes()


def test_trace_compaction():
    trace = list(map(str, range(205)))
    assert (
        compact_trace(trace)
        == trace[:100] + ["... 5 microticks omitted ..."] + trace[-100:]
    )
    assert compact_trace(trace[:200]) == trace[:200]


def test_memory_ports():
    d = DataPath(b"\0" * 4, b"", b"A")
    assert d.fetch_word() == 0
    assert d.read_data(INPUT) == 65
    with pytest.raises(RuntimeError):
        d.write_data(OUTPUT, 65)
    d.begin_cycle()
    d.write_data(OUTPUT, 65)
    assert d.output == b"A"
    d.begin_cycle()
    with pytest.raises(StopIteration):
        d.read_data(INPUT)


@pytest.mark.parametrize(
    "op,a,b,result,overflow",
    [
        ("ADD", 2147483647, 1, 0x80000000, True),
        ("SUB", 0x80000000, 1, 2147483647, True),
        ("MUL", 0x80000000, -1, 0x80000000, True),
        ("DIV", -7, 3, 0xFFFFFFFE, False),
        ("MOD", -7, 3, 0xFFFFFFFF, False),
    ],
)
def test_arithmetic_edges(op, a, b, result, overflow):
    actual, flags = calculate(op, a, b)
    assert (actual, flags.v) == (result, overflow)


def test_only_two_diagrams():
    assert {p.name for p in Path("diagrams").iterdir()} == {
        "control_unit.drawio",
        "datapath.drawio",
        "control_unit.png",
        "datapath.png",
    }


@pytest.mark.parametrize("name", ["control_unit", "datapath"])
def test_diagram_xml(name):
    root = ElementTree.parse(Path("diagrams") / f"{name}.drawio").getroot()
    assert root.tag == "mxfile"
    assert len(root.findall("diagram")) == 1
    cells = root.findall(".//mxCell")
    ids = {cell.get("id") for cell in cells}
    assert len(ids) == len(cells)
    assert any("dashed=1" in cell.get("style", "") for cell in cells)
    for cell in cells:
        for role in ("source", "target"):
            assert cell.get(role) is None or cell.get(role) in ids
        for style in cell.get("style", "").split(";"):
            if style.startswith(("fillColor=", "strokeColor=", "fontColor=")):
                value = style.split("=")[1].strip("#")
                assert len(value) == 6 and value[:2] == value[2:4] == value[4:6]
