import argparse
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

from isa import INPUT, MASK, OUTPUT


@dataclass
class ObjectFile:
    text: bytearray = field(default_factory=bytearray)
    data: bytearray = field(default_factory=bytearray)
    symbols: dict[str, tuple[str, int]] = field(default_factory=dict)
    exports: set[str] = field(default_factory=set)
    imports: set[str] = field(default_factory=set)
    relocations: list[tuple[str, int, str]] = field(default_factory=list)
    instructions: list[tuple[int, int, str]] = field(default_factory=list)

    def save(self, path: Path) -> None:
        path.write_text(
            json.dumps(
                {
                    "version": 2,
                    "text": self.text.hex(),
                    "data": self.data.hex(),
                    "symbols": self.symbols,
                    "exports": sorted(self.exports),
                    "imports": sorted(self.imports),
                    "relocations": self.relocations,
                    "instructions": self.instructions,
                },
                indent=2,
                sort_keys=True,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path) -> "ObjectFile":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw["version"] != 2:
            raise ValueError("unsupported object version")
        return cls(
            bytearray.fromhex(raw["text"]),
            bytearray.fromhex(raw["data"]),
            {k: tuple(v) for k, v in raw["symbols"].items()},
            set(raw["exports"]),
            set(raw["imports"]),
            [tuple(v) for v in raw["relocations"]],
            [tuple(v) for v in raw["instructions"]],
        )


def link(objects: list[ObjectFile]) -> tuple[bytes, bytes]:
    images = {"text": bytearray(), "data": bytearray()}
    bases: list[dict[str, int]] = []
    globals_: dict[str, int] = {"INPUT": INPUT, "OUTPUT": OUTPUT}
    for obj in objects:
        base = {s: len(b) for s, b in images.items()}
        bases.append(base)
        for s in images:
            images[s].extend(getattr(obj, s))
        for name in obj.exports:
            if name in globals_:
                raise ValueError(f"duplicate export: {name}")
            section, offset = obj.symbols[name]
            globals_[name] = base.get(section, 0) + offset
    for obj, base in zip(objects, bases):
        if not obj.imports <= globals_.keys():
            raise ValueError(f"unresolved imports: {obj.imports - globals_.keys()}")
        for section, offset, name in obj.relocations:
            if name in obj.symbols:
                target, value = obj.symbols[name]
                value += base.get(target, 0)
            elif name in obj.imports or name in ("INPUT", "OUTPUT"):
                value = globals_[name]
            else:
                raise ValueError(f"undeclared symbol: {name}")
            struct.pack_into(
                "<I", images[section], base[section] + offset, value & MASK
            )
    if len(images["data"]) > INPUT:
        raise ValueError("data overlaps MMIO")
    return bytes(images["text"]), bytes(images["data"])


def listing(objects: list[ObjectFile], code: bytes) -> str:
    lines: list[str] = []
    base = 0
    for obj in objects:
        for relative, size, mnemonic in obj.instructions:
            address = base + relative
            words = " ".join(
                code[i : i + 4].hex().upper() for i in range(address, address + size, 4)
            )
            lines.append(f"{address:04X} - {words} - {mnemonic}")
        base += len(obj.text)
    return "\n".join(lines) + ("\n" if lines else "")


def write_images(objects: list[ObjectFile], prefix: Path) -> None:
    code, data = link(objects)
    Path(f"{prefix}.code.bin").write_bytes(code)
    Path(f"{prefix}.data.bin").write_bytes(data)
    Path(f"{prefix}.lst").write_text(listing(objects, code), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Link independently assembled objects")
    parser.add_argument("objects", nargs="+", type=Path)
    parser.add_argument("--out", default="program")
    args = parser.parse_args()
    write_images([ObjectFile.load(path) for path in args.objects], Path(args.out))
