import struct
from pathlib import Path

import pytest

from control_unit import ControlUnit, StopReason
from datapath import DataPath
from isa import OPCODES, Mode, decode_descriptor, descriptor
from linker import link
from machine import Machine
from microcode import DISPATCH, DISPATCH_ADDRESS, ROM, Signal, decode, encode, rom_image
from translator import assemble_object


def machine(tmp_path: Path, source: str) -> Machine:
    p = tmp_path / "micro.asm"
    p.write_text(source)
    return Machine(*link([assemble_object(p)]))


def test_rom() -> None:
    assert len(set(DISPATCH)) == len(DISPATCH)
    assert len(rom_image()) == 2 * len(ROM)
    for word in ROM:
        s, a, target = decode(word)
        assert target < len(ROM)
        assert encode(s, a, target) == word


def test_runtime_obeys_binary_rom() -> None:
    image = bytearray(rom_image())
    struct.pack_into(
        "<H", image, DISPATCH[OPCODES["ADD"]] * 2, encode(Signal.HALT, 0, 0)
    )
    code = struct.pack("<I", OPCODES["ADD"] | 0x40 << 8 | 7 << 16)
    dp = DataPath(code, b"")
    cu = ControlUnit(dp, image=bytes(image))
    cu.tick()
    assert not cu.halted and cu.mpc == DISPATCH_ADDRESS
    cu.tick()
    assert not cu.halted and cu.mpc == DISPATCH[OPCODES["ADD"]]
    assert not dp._ports
    cu.tick()
    assert cu.stop_reason == StopReason.HALT
    assert dp.r[0] == 0


def test_single_tick(tmp_path: Path) -> None:
    m = machine(tmp_path, "MOV R0, 7\nHALT")
    m.tick()
    assert (m.pc, m.ticks, m.cu.mpc, m.r[0]) == (4, 1, DISPATCH_ADDRESS, 0)
    assert m._ports == {"IMEM"}
    m.tick()
    assert (m.pc, m.ticks, m.cu.mpc, m.r[0]) == (4, 2, DISPATCH[OPCODES["MOV"]], 0)
    assert not m._ports
    m.tick()
    assert m.r[0] == 7 and m.cu.mpc == 0
    assert not m._ports
    m.run()
    assert m.stop_reason == StopReason.HALT


def test_memory_to_memory_add(tmp_path: Path) -> None:
    m = machine(
        tmp_path,
        "ADD [0], [4]\nMOV R0, [0]\nMOVB [OUTPUT], R0\nHALT\n.data\n.word 40, 25",
    )
    events: list[str] = []
    port_uses: list[set[str]] = []
    for _ in range(5):
        m.tick()
        events.append(m.bus_event)
        port_uses.append(set(m._ports))
    assert m.cu.mpc == 0 and m.pc == 4 and m.r[15] == 65
    assert events == [
        "IMEM.R32[0000]=00848002",
        "-",
        "DMEM.R32[0000]=28",
        "DMEM.R32[0004]=19",
        "DMEM.W32[0000]=41",
    ]
    assert port_uses == [{"IMEM"}, set(), {"DMEM"}, {"DMEM"}, {"DMEM"}]
    assert m.run() == b"A"


def test_extension_order_and_fetch_cycle(tmp_path: Path) -> None:
    m = machine(tmp_path, "MOV [61], -32\nHALT")
    for pc in (4, 8, 12):
        m.tick()
        assert m.pc == pc and m._ports == {"IMEM"}
        assert m.mem[61:65] == b"\0" * 4
    assert m.cu.mpc == DISPATCH_ADDRESS
    m.tick()
    assert m.pc == 12 and not m._ports and m.mem[61:65] == b"\0" * 4
    m.tick()
    assert m.mem[61:65] == struct.pack("<i", -32)
    assert m.cu.mpc == 0 and m._ports == {"DMEM"}


@pytest.mark.parametrize(
    "value,extension", [(-32, True), (-31, False), (-1, False), (31, False), (32, True)]
)
def test_immediate_encoding_bounds(value: int, extension: bool) -> None:
    code, actual = descriptor(Mode.IMM, value)
    assert actual == extension
    assert decode_descriptor(code) == (
        Mode.IMM,
        None if extension else value & 0xFFFFFFFF,
    )


def test_sum_memory(tmp_path: Path) -> None:
    m = machine(tmp_path, "SUM [0], 1, 2, 3, 4\nADD [0], [0]\nHALT\n.data\n.word 0")
    m.run()
    assert int.from_bytes(m.mem[:4], "little") == 20
    assert sum(" SUM_MORE " in x for x in m.trace) == 4


def test_sum_full_buffer_and_extensions(tmp_path: Path) -> None:
    m = machine(tmp_path, "SUM R0, " + ", ".join(["40"] * 254) + "\nHALT")
    m.run()
    assert m.r[0] == 40 * 254 and m.stop_reason == StopReason.HALT
    assert sum(" SUM_DESC " in x for x in m.trace) == 255
    assert sum(" SUM_EXT " in x for x in m.trace) == 254
    assert " SUM_EXT " in m.trace[509]
    assert " DISPATCH " in m.trace[510]


def test_limit(tmp_path: Path) -> None:
    m = machine(tmp_path, "MOV R0, 7\nHALT")
    m.run(1)
    assert m.ticks == 1 and not m.halted and m.r[0] == 0
    m.run()
    assert m.r[0] == 7 and m.halted


def test_invalid_binary() -> None:
    m = Machine(struct.pack("<I", OPCODES["SUM"]), b"")
    with pytest.raises(ValueError, match="count"):
        m.run()


def test_vector_ports(tmp_path: Path) -> None:
    m = machine(
        tmp_path,
        "VLOAD V0, 0\nVADD V1,V0,V0\nVSTORE V1,16\nHALT\n.data\n.word 1,2,3,4,0,0,0,0",
    )
    m.run()
    assert struct.unpack_from("<4I", m.mem, 16) == (2, 4, 6, 8)
    assert sum(" VECTOR_READ " in x for x in m.trace) == 4
    assert sum(" VECTOR_WRITE " in x for x in m.trace) == 4
    assert sum(" VECTOR_ALU " in x for x in m.trace) == 1


def test_halt_and_eof_latch_distinct_states(tmp_path: Path) -> None:
    for source, reason in [
        ("HALT", StopReason.HALT),
        ("MOVB R0, [INPUT]", StopReason.INPUT_EOF),
    ]:
        m = machine(tmp_path, source)
        m.r[0] = 123
        m.tick()
        m.tick()
        entry = m.cu.mpc
        m.tick()
        assert m.halted and m.stop_reason == reason
        assert m.r[0] == 123 and m.pc == 4
        if reason == StopReason.INPUT_EOF:
            assert m.cu.mpc == entry and m.instructions == 0
        else:
            assert m.cu.mpc == 0 and m.instructions == 1
        state = (m.cu.mpc, m.ticks, m.instructions, m.pc, len(m.trace))
        m.tick()
        assert (m.cu.mpc, m.ticks, m.instructions, m.pc, len(m.trace)) == state
        assert m.halted and m.stop_reason == reason
