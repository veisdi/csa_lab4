import struct
from enum import IntEnum
from pathlib import Path

from isa import BRANCHES, OPS, SCALAR_ALU, VECTOR_ALU

ROM_PATH = Path(__file__).with_name("microcode.bin")
FETCH_ADDRESS = 0
FIXED_EXT_ADDRESS = 1
SUM_DESC_ADDRESS = 2
SUM_EXT_ADDRESS = 3
DISPATCH_ADDRESS = 4


class Signal(IntEnum):
    FETCH = 1
    FIXED_EXT = 2
    SUM_DESC = 3
    SUM_EXT = 4
    HALT = 5
    MOVE = 6
    WRITE = 7
    ALU = 8
    ALU_LATCHED = 9
    SUM_START = 10
    SUM_MORE = 11
    BRANCH = 12
    CALL_TARGET = 13
    CALL_PUSH = 14
    RET = 15
    VECTOR_ADDR = 16
    VECTOR_READ = 17
    VECTOR_WRITE = 18
    VECTOR_ALU = 19
    DISPATCH = 20


def encode(signal: Signal, arg: int, target: int) -> int:
    if not (0 <= arg < 8 and 0 <= target < 256):
        raise ValueError("microinstruction field overflow")
    return (target << 8) | (arg << 5) | int(signal)


def decode(word: int) -> tuple[Signal, int, int]:
    if not 0 <= word < 65536:
        raise ValueError("invalid microinstruction width")
    return Signal(word & 31), (word >> 5) & 7, word >> 8


def build_rom() -> tuple[tuple[int, ...], tuple[int, ...]]:
    rom: list[int] = []
    entries: list[int] = []

    def emit(s: Signal, a: int = 0, target: int | None = None) -> None:
        rom.append(encode(s, a, len(rom) + 1 if target is None else target))

    emit(Signal.FETCH, target=FIXED_EXT_ADDRESS)
    emit(Signal.FIXED_EXT, target=FIXED_EXT_ADDRESS)
    emit(Signal.SUM_DESC, target=SUM_EXT_ADDRESS)
    emit(Signal.SUM_EXT, target=SUM_DESC_ADDRESS)
    emit(Signal.DISPATCH, target=FETCH_ADDRESS)
    for op in OPS:
        entries.append(len(rom))
        if op == "HALT":
            emit(Signal.HALT, target=0)
        elif op in ("MOV", "MOVB"):
            width = int(op == "MOVB")
            emit(Signal.MOVE, width)
            emit(Signal.WRITE, width, 0)
        elif op in SCALAR_ALU:
            operation = SCALAR_ALU.index(op)
            emit(Signal.ALU, operation)
            emit(Signal.ALU_LATCHED, operation)
            if op != "CMP":
                emit(Signal.WRITE, target=0)
            else:
                rom[-1] = encode(Signal.ALU_LATCHED, operation, 0)
        elif op == "SUM":
            emit(Signal.SUM_START)
            emit(Signal.SUM_MORE)
            emit(Signal.WRITE, target=0)
        elif op in BRANCHES:
            emit(Signal.BRANCH, BRANCHES.index(op), 0)
        elif op == "CALL":
            emit(Signal.CALL_TARGET)
            emit(Signal.CALL_PUSH, target=0)
        elif op == "RET":
            emit(Signal.RET, target=0)
        elif op in ("VLOAD", "VSTORE"):
            emit(Signal.VECTOR_ADDR)
            transfer = Signal.VECTOR_READ if op == "VLOAD" else Signal.VECTOR_WRITE
            for lane in range(4):
                emit(transfer, lane, 0 if lane == 3 else None)
        elif op in VECTOR_ALU:
            emit(Signal.VECTOR_ALU, VECTOR_ALU.index(op), 0)
        else:
            raise ValueError(f"unimplemented opcode: {op}")
    return tuple(rom), tuple(entries)


ROM, DISPATCH = build_rom()


def rom_image() -> bytes:
    return struct.pack(f"<{len(ROM)}H", *ROM)


if __name__ == "__main__":
    ROM_PATH.write_bytes(rom_image())
    print(f"{ROM_PATH.name}: {len(ROM)} × 16 bit, {len(rom_image())} bytes")
