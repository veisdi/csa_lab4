import struct
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from isa import (
    INPUT,
    MASK,
    MAX_OPERANDS,
    OPS,
    OUTPUT,
    SCALAR_REGS,
    VECTOR_ALU,
    VECTOR_REGS,
    WRITES_OPERAND,
    Mode,
    operand_count,
)


def signed(x: int) -> int:
    x &= MASK
    return x if x < 2**31 else x - 2**32


@dataclass(frozen=True)
class Flags:
    z: bool = False
    n: bool = False
    c: bool = False
    v: bool = False


def calculate(op: str, a: int, b: int) -> tuple[int, Flags]:
    a, b = a & MASK, b & MASK
    sa, sb = signed(a), signed(b)
    carry = False
    if op == "ADD":
        raw = sa + sb
        carry = a + b > MASK
    elif op in ("SUB", "CMP"):
        raw = sa - sb
        carry = a >= b  # no borrow
    elif op == "MUL":
        raw = sa * sb
        carry = a * b > MASK
    elif op in ("DIV", "MOD"):
        q = (abs(sa) // abs(sb)) * (-1 if (sa < 0) != (sb < 0) else 1)
        raw = q if op == "DIV" else sa - q * sb
    else:
        raise ValueError(op)
    result = raw & MASK
    return result, Flags(
        result == 0, bool(result & 2**31), carry, not -(2**31) <= raw < 2**31
    )


class DataPath:
    def __init__(
        self,
        code: bytes,
        data: bytes,
        input_data: Iterable[int] = b"",
        *,
        output_sink: Callable[[int], None] | None = None,
    ) -> None:
        if len(data) > INPUT or len(code) % 4:
            raise ValueError("invalid image size")
        self.code = code
        self.mem = bytearray(65536)
        self.mem[: len(data)] = data
        self.data_end = len(data)
        self.r = [0] * SCALAR_REGS
        self.v = [[0] * 4 for _ in range(VECTOR_REGS)]
        self.pc = 0
        self.stack_top = INPUT
        self.sp = INPUT
        self.ir = 0
        self.flags = Flags()
        # Logically a 255-entry 34-bit operand buffer (mode + 32-bit value).
        # None is an unfilled extension; decoder bookkeeping is separate.
        self.operands: list[tuple[Mode, int | None]] = []
        self.count = self.index = self.extension_cursor = 0
        self.bus_event = "-"
        self.input = iter(input_data)
        self.output = bytearray()
        self.output_sink = output_sink
        self._ports: set[str] = set()

    def begin_cycle(self) -> None:
        self._ports.clear()
        self.bus_event = "-"

    def _claim(self, port: str) -> None:
        if port in self._ports:
            raise RuntimeError(f"{port}: second access in cycle")
        self._ports.add(port)

    def fetch_word(self) -> int:
        self._claim("IMEM")
        if self.pc < 0 or self.pc % 4 or self.pc + 4 > len(self.code):
            raise ValueError("invalid PC")
        value = int(struct.unpack_from("<I", self.code, self.pc)[0])
        self.bus_event = f"IMEM.R32[{self.pc:04x}]={value:08x}"
        self.pc += 4
        return value

    def read_data(self, addr: int, width: int = 4) -> int:
        self._claim("DMEM")
        if width not in (1, 4):
            raise ValueError("invalid width")
        if addr == INPUT:
            self.bus_event = "INPUT EOF"
            value = next(self.input)
            if not 0 <= value <= 255:
                raise ValueError("input token is not a byte")
            self.bus_event = f"INPUT:{value:02x}"
            return value
        if not 0 <= addr <= INPUT - width:
            raise ValueError("invalid read address")
        value = int.from_bytes(self.mem[addr : addr + width], "little")
        self.bus_event = f"DMEM.R{width * 8}[{addr:04x}]={value:x}"
        return value

    def write_data(self, addr: int, value: int, width: int = 4) -> None:
        self._claim("DMEM")
        if width not in (1, 4):
            raise ValueError("invalid width")
        if addr == OUTPUT:
            token = value & 255
            if self.output_sink is None:
                self.output.append(token)
            else:
                self.output_sink(token)
            self.bus_event = f"OUTPUT:{token:02x}"
            return
        if not 0 <= addr <= INPUT - width:
            raise ValueError("invalid write address")
        value &= (1 << (8 * width)) - 1
        self.mem[addr : addr + width] = value.to_bytes(width, "little")
        self.bus_event = f"DMEM.W{width * 8}[{addr:04x}]={value:x}"

    def write_register(self, index: int, value: int) -> None:
        if not 0 <= index < SCALAR_REGS:
            raise ValueError("invalid register")
        self.r[index] = value & MASK

    def reserve_stack(self) -> None:
        if self.sp - 4 < self.data_end:
            raise ValueError("stack overflow")
        self.sp -= 4

    def release_stack(self) -> None:
        if self.sp >= INPUT:
            raise ValueError("stack underflow")
        self.sp += 4

    def operand(self, index: int) -> tuple[Mode, int]:
        mode, value = self.operands[index]
        if value is None:
            raise ValueError("operand extension not loaded")
        return mode, value

    def operand_in_memory(self, index: int) -> bool:
        return self.operand(index)[0] in (Mode.DIRECT, Mode.INDIRECT)

    def operand_read(self, index: int, width: int = 4) -> int:
        mode, value = self.operand(index)
        if mode == Mode.REG:
            value = self.r[value]
        elif mode in (Mode.DIRECT, Mode.INDIRECT):
            value = self.read_data(
                self.r[value] if mode == Mode.INDIRECT else value, width
            )
        return value & (255 if width == 1 else MASK)

    def operand_write(self, index: int, value: int, width: int = 4) -> None:
        mode, address = self.operand(index)
        value &= 255 if width == 1 else MASK
        if mode == Mode.REG:
            self.write_register(address, value)
        elif mode in (Mode.DIRECT, Mode.INDIRECT):
            self.write_data(
                self.r[address] if mode == Mode.INDIRECT else address, value, width
            )
        else:
            raise ValueError("invalid destination")

    def validate_instruction(self) -> None:
        op = OPS[self.ir & 255]
        n = len(self.operands)
        if not (3 <= n <= MAX_OPERANDS if op == "SUM" else n == operand_count(op)):
            raise ValueError("invalid operand count")
        # SUM descriptors and extensions were checked as they were fetched.
        # Only the destination mode needs an extra check.
        for i in range(1 if op == "SUM" else n):
            mode, value = self.operand(i)
            if (op in VECTOR_ALU or op in ("VLOAD", "VSTORE") and i == 0) and (
                mode != Mode.REG or value >= VECTOR_REGS
            ):
                raise ValueError("invalid vector operand")
        if op in WRITES_OPERAND and self.operand(0)[0] == Mode.IMM:
            raise ValueError("invalid destination")
