import json
import struct
from pathlib import Path

import pytest

from datapath import DataPath
from isa import OPCODES, Mode, decode_descriptor, descriptor
from machine import Machine
from translator import assemble, assemble_object


def test_scalar_register_file(tmp_path):
    src = tmp_path / "regs.asm"
    src.write_text(
        "MOV R12, 4\nMOV R8, 41\nMOV [R12], R8\n"
        "ADD R8, [R12]\nSUM R14, R8, 5\nMOV R13, R14\nHALT\n.data\n.org 8"
    )
    m = Machine(*assemble([src]))
    m.run()
    assert len(m.r) == 16
    assert (m.r[8], m.r[13], m.r[14], m.r[12]) == (82, 87, 87, 4)
    assert m.mem[4:8] == struct.pack("<I", 41)
    assert m.instructions == 7
    for reg in range(15):
        for mode in (Mode.REG, Mode.INDIRECT):
            byte, extension = descriptor(mode, reg)
            assert not extension and decode_descriptor(byte) == (mode, reg)


@pytest.mark.parametrize("operand", ["R15", "[R15]"])
def test_r15_not_encoded(tmp_path, operand):
    src = tmp_path / "bad.asm"
    for instruction in (f"MOV {operand},1", f"MOV R0,{operand}"):
        src.write_text(instruction)
        with pytest.raises(ValueError, match="register"):
            assemble_object(src)


@pytest.mark.parametrize("mode", [Mode.REG, Mode.INDIRECT])
def test_r15_descriptor(mode):
    with pytest.raises(ValueError, match="register"):
        descriptor(mode, 15)
    byte = int(mode) << 6 | 15
    with pytest.raises(ValueError, match="register"):
        decode_descriptor(byte)
    word = OPCODES["MOV"] | byte << 8 | 1 << 16
    with pytest.raises(ValueError, match="register"):
        Machine(struct.pack("<I", word), b"").run()


def test_vector_register_bounds(tmp_path):
    src = tmp_path / "bad.asm"
    src.write_text("VADD V8,V0,V0")
    with pytest.raises(ValueError):
        assemble_object(src)
    # An invalid vector number is rejected even in a hand-built binary.
    word = OPCODES["VADD"] | 0x48 << 8 | 0x40 << 16 | 0x40 << 24
    with pytest.raises(ValueError, match="vector"):
        Machine(struct.pack("<I", word), b"").run()


@pytest.mark.parametrize("offset", range(4))
def test_unaligned_single_request(offset):
    d = DataPath(b"", b"")
    d.write_data(offset, 0xA1B2C3D4)
    assert d._ports == {"DMEM"}
    d.begin_cycle()
    assert d.read_data(offset) == 0xA1B2C3D4
    with pytest.raises(RuntimeError):
        d.read_data(offset, 1)


def test_eof_does_not_commit_instruction():
    m = Machine(*assemble(["examples/cat.asm"]), b"A")
    assert m.run() == b"A"
    assert m.stop_reason == "INPUT_EOF"
    assert m.instructions == 3  # read, write, jump; second read did not commit
    assert m.trace[-1].endswith("bus=INPUT EOF")


def test_largest_prime():
    m = Machine(
        *assemble(["examples/is_prime.asm", "examples/numeric.asm"]),
        b"2147483647\n",
        record_trace=False,
    )
    assert m.run() == b"1" and m.halted


def test_golden_contains_vector_and_carry_instructions():
    for path, required in [
        (
            "vector_pairwise_add_sub_vector",
            ("VECTOR_READ", "VECTOR_ALU", "VECTOR_WRITE", "VADD", "VSUB"),
        ),
        (
            "vector_four_lane_mac_vector",
            ("VECTOR_READ", "VECTOR_ALU", "VECTOR_WRITE", "VMUL"),
        ),
        ("algorithm_double_precision", ("JC",)),
    ]:
        trace = "\n".join(json.loads(Path(f"golden/{path}.json").read_text())["trace"])
        assert all(f" {token} " in trace for token in required)


@pytest.mark.parametrize(
    "op,result",
    [("ADD", 24), ("SUB", 18), ("MUL", 63), ("DIV", 7), ("MOD", 0), ("CMP", 21)],
)
@pytest.mark.parametrize("destination", ["R11", "[0]", "[R14]"])
@pytest.mark.parametrize("source", ["3", "R13", "[4]", "[R12]"])
def test_mode_matrix_and_tick_cost(tmp_path, op, result, destination, source):
    src = tmp_path / "matrix.asm"
    src.write_text(f"{op} {destination}, {source}\nHALT\n.data\n.word 21,3")
    code, data = assemble([src])
    m = Machine(code, data)
    m.r[11], m.r[14], m.r[13], m.r[12] = 21, 0, 3, 4
    m.step()
    memory_dest = destination.startswith("[")
    memory_source = source.startswith("[")
    expected = struct.pack("<I", result if memory_dest else 21)
    assert m.mem[:4] == expected
    assert m.r[11] == (21 if memory_dest else result)
    assert struct.unpack_from("<I", m.mem, 4)[0] == 3
    assert m.instructions == 1
    execution = 1
    if memory_dest:
        if op == "CMP":
            execution = 2 if memory_source else 1
        else:
            execution = 3 if memory_source else 2
    assert m.ticks == len(code) // 4 - 1 + 1 + execution
    if op == "CMP":
        assert not m.flags.z and not m.flags.n and m.flags.c
    assert m.cu.mpc == 0
    m.step()
    assert m.halted and m.instructions == 2


@pytest.mark.parametrize("name", ["datapath", "control_unit"])
def test_diagram_render_exists(name):
    data = Path(f"diagrams/{name}.png").read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack_from(">II", data, 16)
    assert width >= 1500 and height >= 700
