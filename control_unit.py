import struct
from enum import StrEnum

from datapath import DataPath, Flags, InputEOF, calculate
from isa import (
    BRANCHES,
    MASK,
    OPCODES,
    OPS,
    R15,
    SCALAR_ALU,
    VECTOR_ALU,
    decode_descriptor,
    operand_count,
)
from microcode import (
    DISPATCH,
    DISPATCH_ADDRESS,
    FETCH_ADDRESS,
    ROM_PATH,
    SUM_DESC_ADDRESS,
    Signal,
    decode,
)


class StopReason(StrEnum):
    HALT = "HALT"
    INPUT_EOF = "INPUT_EOF"


class ControlUnit:
    def __init__(
        self, dp: DataPath, *, record_trace: bool = True, image: bytes | None = None
    ) -> None:
        self.dp = dp
        image = ROM_PATH.read_bytes() if image is None else image
        if len(image) % 2 or not max(DISPATCH) < len(image) // 2 <= 256:
            raise ValueError("invalid microcode image size")
        self.rom = struct.unpack(f"<{len(image) // 2}H", image)
        self.mpc = FETCH_ADDRESS
        self.ticks = 0
        self.instructions = 0
        self.stop_reason: StopReason | None = None
        self.record_trace = record_trace
        self.trace: list[str] = []

    @property
    def halted(self) -> bool:
        return self.stop_reason is not None

    def tick(self) -> None:
        if self.halted:
            return
        d = self.dp
        address = self.mpc
        if not 0 <= address < len(self.rom):
            raise ValueError(f"invalid microaddress: {address}")
        word = self.rom[address]
        signal, arg, target = decode(word)
        d.begin_cycle()
        self.ticks += 1
        old_pc = d.pc
        try:
            next_mpc = self.apply(signal, arg, target)
        except InputEOF:
            self.stop_reason = StopReason.INPUT_EOF
        else:
            self.mpc = next_mpc
            if self.mpc == FETCH_ADDRESS or self.stop_reason == StopReason.HALT:
                self.instructions += 1
        if self.record_trace:
            flags = "".join(
                name if val else "-"
                for name, val in zip(
                    "ZNCV", (d.flags.z, d.flags.n, d.flags.c, d.flags.v)
                )
            )
            vectors = ""
            if signal in (Signal.VECTOR_ALU, Signal.VECTOR_READ, Signal.VECTOR_WRITE):
                dst = d.operand(0)[1]
                vectors = f" V{dst}={d.v[dst]}"
            decode_state = ""
            if signal in (Signal.FETCH, Signal.FIXED_EXT):
                decode_state = f" OB={d.operands} ext={d.extension_cursor}/{d.count}"
            elif signal in (Signal.SUM_DESC, Signal.SUM_EXT):
                decode_state = (
                    f" OB[{len(d.operands) - 1}]={d.operands[-1]} count={d.count}"
                )
            elif signal in (Signal.SUM_START, Signal.SUM_MORE):
                decode_state = f" idx={d.index}/{d.count}"
            self.trace.append(
                f"{self.ticks}: mPC={address:02x} {word:04x} {signal.name} "
                f"a={arg} ->{self.mpc:02x} PC={old_pc:04x}->{d.pc:04x} "
                f"IR={d.ir:08x} {OPS[d.ir & 255]} SP={d.sp:04x} {flags} "
                f"R={d.r}{vectors}{decode_state} bus={d.bus_event}"
            )

    def dispatch(self) -> int:
        self.dp.validate_instruction()
        return DISPATCH[self.dp.ir & 255]

    def _after_fixed_fetch(self, default: int) -> int:
        d = self.dp
        while d.extension_cursor < d.count:
            if d.operands[d.extension_cursor][1] is None:
                return default
            d.extension_cursor += 1
        return DISPATCH_ADDRESS

    def _fetch_header(self, extension_target: int) -> int:
        d = self.dp
        d.ir = d.fetch_word()
        d.operands.clear()
        d.extension_cursor = 0
        opcode = d.ir & 255
        if opcode >= len(OPS):
            raise ValueError("invalid opcode")
        if opcode == OPCODES["SUM"]:
            d.count = (d.ir >> 8) & 255
            if d.count < 3 or d.ir >> 16:
                raise ValueError("invalid SUM operand count")
            return SUM_DESC_ADDRESS
        d.count = operand_count(OPS[opcode])
        if d.ir >> (8 * (d.count + 1)):
            raise ValueError("invalid operand count or reserved header bits")
        for i in range(d.count):
            d.operands.append(decode_descriptor((d.ir >> (8 * (i + 1))) & 255))
        return self._after_fixed_fetch(extension_target)

    def _alu_finish(
        self, op: str, left: int, right: int, defer_write: bool, target: int
    ) -> int:
        d = self.dp
        result, d.flags = calculate(op, left, right)
        if op != "CMP":
            if defer_write:
                d.write_register(R15, result)
                return target
            d.operand_write(0, result)
        return FETCH_ADDRESS

    def apply(self, signal: Signal, arg: int, target: int) -> int:
        d = self.dp
        if signal == Signal.DISPATCH:
            return self.dispatch()
        if signal == Signal.FETCH:
            return self._fetch_header(target)
        if signal == Signal.FIXED_EXT:
            pos = d.extension_cursor
            mode, _ = d.operands[pos]
            d.operands[pos] = mode, d.fetch_word()
            d.extension_cursor += 1
            return self._after_fixed_fetch(target)
        if signal == Signal.SUM_DESC:
            word = d.fetch_word()
            if word >> 8:
                raise ValueError("reserved bits in SUM descriptor")
            d.operands.append(decode_descriptor(word))
            if d.operands[-1][1] is None:
                return target
            return self.mpc if len(d.operands) < d.count else DISPATCH_ADDRESS
        if signal == Signal.SUM_EXT:
            mode, _ = d.operands[-1]
            d.operands[-1] = mode, d.fetch_word()
            return target if len(d.operands) < d.count else DISPATCH_ADDRESS
        if signal == Signal.MOVE:
            width = 1 if arg else 4
            value = d.operand_read(1, width)
            if d.operand_in_memory(0) and d.operand_in_memory(1):
                d.write_register(R15, value)
                return target
            d.operand_write(0, value, width)
            return FETCH_ADDRESS
        if signal == Signal.WRITE:
            d.operand_write(0, d.r[R15], 1 if arg else 4)
        elif signal == Signal.ALU:
            op = SCALAR_ALU[arg]
            if d.operand_in_memory(0) and (d.operand_in_memory(1) or op != "CMP"):
                d.write_register(R15, d.operand_read(0))
                return target
            return self._alu_finish(
                op, d.operand_read(0), d.operand_read(1), False, target
            )
        elif signal == Signal.ALU_LATCHED:
            op = SCALAR_ALU[arg]
            return self._alu_finish(
                op, d.r[R15], d.operand_read(1), d.operand_in_memory(1), target
            )
        elif signal == Signal.SUM_START:
            d.write_register(R15, 0)
            d.index = 1
        elif signal == Signal.SUM_MORE:
            result, d.flags = calculate("ADD", d.r[R15], d.operand_read(d.index))
            d.write_register(R15, result)
            d.index += 1
            if d.index < d.count:
                return self.mpc
        elif signal == Signal.BRANCH:
            branch = BRANCHES[arg]
            f = d.flags
            if (
                branch == "JMP"
                or branch == "JZ"
                and f.z
                or branch == "JNZ"
                and not f.z
                or branch == "JL"
                and f.n != f.v
                or branch == "JC"
                and f.c
                or branch == "JO"
                and f.v
            ):
                d.pc = d.operand_read(0)
        elif signal == Signal.CALL_TARGET:
            d.write_register(R15, d.operand_read(0))
        elif signal == Signal.CALL_PUSH:
            d.reserve_stack()
            d.write_data(d.sp, d.pc)
            d.pc = d.r[R15]
        elif signal == Signal.RET:
            if d.sp >= d.stack_top:
                raise ValueError("stack underflow")
            d.pc = d.read_data(d.sp)
            d.release_stack()
        elif signal == Signal.VECTOR_ADDR:
            d.write_register(R15, d.operand_read(1))
        elif signal == Signal.VECTOR_READ:
            d.v[d.operand(0)[1]][arg] = d.read_data(d.r[R15] + 4 * arg)
        elif signal == Signal.VECTOR_WRITE:
            d.write_data(d.r[R15] + 4 * arg, d.v[d.operand(0)[1]][arg])
        elif signal == Signal.VECTOR_ALU:
            op = VECTOR_ALU[arg]
            dst, left, right = (d.operand(i)[1] for i in range(3))
            lanes = [
                calculate("CMP" if op == "VCMP" else op[1:], x, y)
                for x, y in zip(d.v[left], d.v[right], strict=True)
            ]
            d.v[dst] = (
                [MASK if flags.z else 0 for _, flags in lanes]
                if op == "VCMP"
                else [val for val, _ in lanes]
            )
            d.flags = Flags(
                z=all(val == 0 for val in d.v[dst]),
                v=op != "VCMP" and any(f.v for _, f in lanes),
            )
        elif signal == Signal.HALT:
            self.stop_reason = StopReason.HALT
        else:
            raise ValueError(f"unknown signal: {signal}")
        return target
