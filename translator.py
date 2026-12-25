import argparse
import ast
import re
import struct
from pathlib import Path

from isa import (
    INPUT,
    MASK,
    MAX_OPERANDS,
    OPCODES,
    OPS,
    OUTPUT,
    VECTOR_ALU,
    WRITES_OPERAND,
    Mode,
    descriptor,
    operand_count,
)
from linker import ObjectFile, link, write_images
from preprocessor import NAME, preprocess


def validate_operands(op: str, operands: list[str]) -> None:
    n = len(operands)
    expected = 0 if op == "SUM" else operand_count(op)
    if (op == "SUM" and not 3 <= n <= MAX_OPERANDS) or (op != "SUM" and n != expected):
        raise ValueError(f"{op}: invalid operand count")
    for i, token in enumerate(operands):
        vector = op in VECTOR_ALU or op in ("VLOAD", "VSTORE") and i == 0
        if vector:
            if not re.fullmatch(r"V[0-7]", token):
                raise ValueError("expected vector register")
            continue
        memory = token.startswith("[") and token.endswith("]")
        inner = token[1:-1].strip() if memory else token
        register = bool(re.fullmatch(r"R(?:[0-9]|1[0-4])", inner))
        if re.fullmatch(r"[RV][0-9]+", inner) and not register:
            raise ValueError("invalid scalar register")
        if not register:
            try:
                int(inner, 0)
            except ValueError:
                if not re.fullmatch(NAME, inner):
                    raise ValueError(f"invalid operand: {token}") from None
        if i == 0 and op in WRITES_OPERAND and not (register or memory):
            raise ValueError("destination must be writable")


def encode_operand(token: str) -> tuple[int, bool, int, str | None]:
    memory = token.startswith("[") and token.endswith("]")
    spelling = token[1:-1].strip() if memory else token
    symbol: str | None = None
    if spelling == "R15":
        raise ValueError("invalid scalar register")
    if re.fullmatch(r"(?:R(?:[0-9]|1[0-4])|V[0-7])", spelling):
        mode = Mode.INDIRECT if memory else Mode.REG
        value: int | None = int(spelling[1:])
    else:
        mode = Mode.DIRECT if memory else Mode.IMM
        if spelling == "INPUT":
            value = INPUT
        elif spelling == "OUTPUT":
            value = OUTPUT
        else:
            try:
                value = int(spelling, 0)
            except ValueError:
                value, symbol = None, spelling
            if value is not None and not -(2**31) <= value <= MASK:
                raise ValueError("operand outside word")
    encoded, extends = descriptor(mode, value)
    return encoded, extends, (value or 0) & MASK, symbol


def emit_extension(obj: ObjectFile, value: int, relocation: str | None) -> None:
    if relocation is not None:
        obj.relocations.append(("text", len(obj.text), relocation))
    obj.text.extend(struct.pack("<I", value))


def assemble_object(path: str | Path) -> ObjectFile:
    obj = ObjectFile()
    section = "text"
    for line in preprocess(Path(path).read_text(encoding="utf-8")):
        if not line:
            continue
        if line in (".text", ".data"):
            section = line[1:]
            continue
        buf = getattr(obj, section)
        if line.endswith(":"):
            name = line[:-1]
            if (
                name in obj.symbols
                or not re.fullmatch(NAME, name)
                or name in ("INPUT", "OUTPUT")
            ):
                raise ValueError(f"duplicate symbol: {name}")
            obj.symbols[name] = (section, len(buf))
            continue
        parts = line.split(None, 1)
        op, args = parts[0], parts[1] if len(parts) == 2 else ""
        if op == ".equ":
            name, value = args.split(",")
            name = name.strip()
            if (
                name in obj.symbols
                or not re.fullmatch(NAME, name)
                or name in ("INPUT", "OUTPUT")
            ):
                raise ValueError(f"duplicate symbol: {name}")
            obj.symbols[name] = ("absolute", int(value, 0))
        elif op == ".org":
            n = int(args, 0)
            if n > 65520 or n < len(buf) or (section == "text" and n % 4):
                raise ValueError("invalid org")
            buf.extend(bytes(n - len(buf)))
        elif op == ".string" and section == "data":
            value = ast.literal_eval(args)
            if not isinstance(value, str):
                raise ValueError("expected string literal")
            buf.extend(value.encode("ascii") + b"\0")
        elif op in (".word", ".byte") and section == "data":
            for token in args.split(","):
                buf.extend(
                    struct.pack(
                        "<I" if op == ".word" else "<B",
                        int(token, 0) & (0xFFFFFFFF if op == ".word" else 255),
                    )
                )
        elif op == ".global":
            obj.exports.update(x.strip() for x in args.split(","))
        elif op == ".extern":
            obj.imports.update(x.strip() for x in args.split(","))
        elif section == "text" and op in OPS:
            operands = [x.strip() for x in args.split(",")] if args else []
            validate_operands(op, operands)
            start = len(buf)
            args_encoded = [encode_operand(token) for token in operands]
            if op == "SUM":
                buf.extend(struct.pack("<I", OPCODES[op] | len(operands) << 8))
                for desc, extends, encoded_value, relocation in args_encoded:
                    buf.extend(struct.pack("<I", desc))
                    if extends:
                        emit_extension(obj, encoded_value, relocation)
            else:
                header = OPCODES[op]
                for i, (desc, _, _, _) in enumerate(args_encoded):
                    header |= desc << (8 * (i + 1))
                buf.extend(struct.pack("<I", header))
                for _, extends, encoded_value, relocation in args_encoded:
                    if extends:
                        emit_extension(obj, encoded_value, relocation)
            obj.instructions.append((start, len(buf) - start, line))
        else:
            raise ValueError(f"invalid statement: {line}")
    if obj.imports & obj.symbols.keys() or not obj.exports <= obj.symbols.keys():
        raise ValueError("invalid import/export")
    for _, _, name in obj.relocations:
        if (
            name not in obj.symbols
            and name not in obj.imports
            and name not in ("INPUT", "OUTPUT")
        ):
            raise ValueError(f"undeclared symbol: {name}")
    return obj


def assemble(paths: list[str]) -> tuple[bytes, bytes]:
    return link([assemble_object(path) for path in paths])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sources", nargs="+")
    p.add_argument("-c", action="store_true", help="assemble one relocatable object")
    p.add_argument("--out", default="program")
    a = p.parse_args()
    if a.c:
        if len(a.sources) != 1:
            p.error("-c requires exactly one source")
        assemble_object(a.sources[0]).save(Path(a.out))
        raise SystemExit(0)
    write_images([assemble_object(path) for path in a.sources], Path(a.out))
