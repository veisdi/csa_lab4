import json
import subprocess
import sys
from pathlib import Path

import pytest

from golden_trace import memory_changes
from linker import ObjectFile, link
from machine import Machine
from translator import assemble_object


def test_golden(tmp_path):
    g = json.loads(Path("golden/link.json").read_text())
    objects = []
    for i, source in enumerate(g["sources"]):
        src = tmp_path / f"{i}.asm"
        obj = tmp_path / f"{i}.obj"
        src.write_text(source)
        subprocess.run(
            [sys.executable, "translator.py", "-c", str(src), "--out", str(obj)],
            check=True,
        )
        objects.append(str(obj))
    out = tmp_path / "program"
    subprocess.run(
        [sys.executable, "linker.py", *objects, "--out", str(out)], check=True
    )
    code = out.with_suffix(".code.bin").read_bytes()
    data = out.with_suffix(".data.bin").read_bytes()
    assert code.hex() == g["code"]
    assert data.hex() == g["data"]
    m = Machine(code, data, bytes.fromhex(g["input"]))
    assert m.run(g["parameters"]["tick_limit"]).hex() == g["output"]
    assert out.with_suffix(".lst").read_text().splitlines() == g["listing"]
    assert m.ticks == g["ticks"] and str(m.stop_reason) == g["stop_reason"]
    assert m.instructions == g["instructions"]
    assert memory_changes(data, m.mem) == g["memory_changes"]
    assert g["parameters"] == {
        "tick_limit": 500000,
        "input_port": 0xFFF0,
        "output_port": 0xFFF4,
    }
    assert m.trace == g["trace"]


@pytest.mark.parametrize(
    "source",
    [
        "MOV 1, R0",
        "ADD R0",
        "MOV R16, 1",
        "VADD R0,V1,V2",
        "JMP unknown",
        ".if 1\nHALT",
        ".else",
        ".global missing",
        "HALT 1",
    ],
)
def test_invalid(tmp_path, source):
    p = tmp_path / "bad.asm"
    p.write_text(source)
    with pytest.raises(ValueError):
        assemble_object(p)


def test_roundtrip(tmp_path):
    p = tmp_path / "a.asm"
    p.write_text(".text\n.org 8\nHALT\n.data\n.org 3\n.byte 5")
    obj = assemble_object(p)
    f = tmp_path / "a.obj"
    obj.save(f)
    assert ObjectFile.load(f) == obj
    assert link([obj]) == (bytes(12), b"\0\0\0\x05")


def test_unresolved(tmp_path):
    p = tmp_path / "a.asm"
    p.write_text(".extern missing\nCALL missing\nHALT")
    with pytest.raises(ValueError, match="unresolved"):
        link([assemble_object(p)])
