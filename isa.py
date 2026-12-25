from enum import IntEnum

OPS = "HALT MOV ADD SUB MUL DIV MOD CMP JMP JZ JNZ JL CALL RET SUM VLOAD VSTORE VADD VSUB VMUL VDIV VCMP MOVB JC JO".split()
OPCODES = {op: i for i, op in enumerate(OPS)}
MASK = 0xFFFFFFFF
INPUT, OUTPUT = 0xFFF0, 0xFFF4
WORD_BYTES = 4
SCALAR_REGS = 16
R15 = SCALAR_REGS - 1
USER_REGS = R15
VECTOR_REGS = 8
MAX_OPERANDS = 255
BRANCHES = ("JMP", "JZ", "JNZ", "JL", "JC", "JO")
SCALAR_ALU = ("ADD", "SUB", "MUL", "DIV", "MOD", "CMP")
VECTOR_ALU = ("VADD", "VSUB", "VMUL", "VDIV", "VCMP")
WRITES_OPERAND = frozenset(("MOV", "MOVB", "ADD", "SUB", "MUL", "DIV", "MOD", "SUM"))


class Mode(IntEnum):
    IMM = 0
    REG = 1
    DIRECT = 2
    INDIRECT = 3


def operand_count(op: str) -> int:
    if op in ("HALT", "RET"):
        return 0
    if op in (*BRANCHES, "CALL"):
        return 1
    if op in VECTOR_ALU:
        return 3
    if op == "SUM":
        raise ValueError("SUM count is in its header")
    return 2


def descriptor(mode: Mode, value: int | None) -> tuple[int, bool]:
    """Return one descriptor byte and whether a whole extension word follows."""
    if mode in (Mode.REG, Mode.INDIRECT):
        if value is None or not 0 <= value < USER_REGS:
            raise ValueError("invalid register")
        field, extension = value, False
    elif mode == Mode.IMM:
        extension = value is None or not -31 <= value <= 31
        field = 32 if extension else int(value or 0) & 63
    elif value == INPUT:
        field, extension = 61, False
    elif value == OUTPUT:
        field, extension = 62, False
    else:
        extension = value is None or not 0 <= value <= 60
        field = 63 if extension else int(value or 0)
    return (int(mode) << 6) | field, extension


def decode_descriptor(encoded: int) -> tuple[Mode, int | None]:
    mode, raw = Mode(encoded >> 6), encoded & 63
    if mode in (Mode.REG, Mode.INDIRECT):
        if raw >= USER_REGS:
            raise ValueError("invalid register")
        return mode, raw
    if mode == Mode.IMM:
        return mode, None if raw == 32 else (raw - 64 if raw > 32 else raw) & MASK
    if raw == 63:
        return mode, None
    return mode, INPUT if raw == 61 else OUTPUT if raw == 62 else raw
