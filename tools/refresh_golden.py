import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from golden_trace import compact_trace, memory_changes
from isa import INPUT, OUTPUT
from linker import link, listing
from machine import Machine
from translator import assemble_object

NUMERIC = frozenset(("sort", "is_prime", "double_precision", "format_string"))
BASE = Path("golden")
LIMIT = 500000


def refresh(path: Path, temp: Path) -> dict[str, Any]:
    golden = json.loads(path.read_text(encoding="utf-8"))
    cls = path.name.split("_", maxsplit=1)[0]
    if path.name == "link.json":
        sources = []
        for i, contents in enumerate(golden["sources"]):
            source = temp / f"part{i}.asm"
            source.write_text(contents, encoding="utf-8")
            sources.append(source)
    elif cls == "stream":
        sources = [
            Path(f"examples/{golden['base']}_{golden['kind']}_stream.asm"),
            Path("examples/numeric.asm"),
        ]
    else:
        name = golden["name"]
        sources = [Path(f"examples/{name}.asm")]
        if name in NUMERIC:
            sources.append(Path("examples/numeric.asm"))

    if path.name != "link.json":
        golden["sources"] = {
            p.as_posix(): p.read_text(encoding="utf-8") for p in sources
        }
    objects = [assemble_object(source) for source in sources]
    code, data = link(objects)
    if cls == "vector":
        image = bytearray(data)
        vals = golden["input"]
        struct.pack_into(f"<{len(vals)}i", image, 0, *vals)
        data, inp = bytes(image), b""
    elif cls == "stream":
        inp = "".join(f"{n}\n" for n in golden["values"]).encode()
    else:
        inp = bytes.fromhex(golden["input"])

    machine = Machine(code, data, inp)
    actual = machine.run(LIMIT)
    if not machine.halted:
        raise ValueError(f"{path}: tick limit exhausted")
    if cls == "vector":
        offset = 4 + 256 * (8 if golden["name"].startswith("pairwise") else 32)
        count = struct.unpack_from("<I", machine.mem, offset)[0]
        result = list(struct.unpack_from(f"<{count}i", machine.mem, offset + 4))
        if result != golden["result"] or actual != b"":
            raise ValueError(f"{path}: unexpected result")
        golden["output"] = ""
    elif actual.hex() != golden["output"]:
        raise ValueError(
            f"{path}: expected {bytes.fromhex(golden['output'])!r}, got {actual!r}"
        )

    golden.update(
        code=code.hex(),
        data=data.hex(),
        listing=listing(objects, code).splitlines(),
        input_text=inp.decode("ascii", errors="backslashreplace"),
        output_text=actual.decode("ascii", errors="backslashreplace"),
        ticks=machine.ticks,
        instructions=machine.instructions,
        parameters={"tick_limit": LIMIT, "input_port": INPUT, "output_port": OUTPUT},
        memory_changes=memory_changes(data, machine.mem),
        stop_reason=str(machine.stop_reason),
        trace=compact_trace(machine.trace),
    )
    if cls == "algorithm":
        size = 12 if golden["name"] == "cisc_memory" else 8
        golden["memory_prefix"] = machine.mem[:size].hex()
    return golden


def main() -> None:
    with TemporaryDirectory() as work:
        reports = {
            path: refresh(path, Path(work)) for path in sorted(BASE.glob("*.json"))
        }
    for path, golden in reports.items():
        path.write_text(
            json.dumps(golden, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(
            f"{path.name}: {golden['ticks']} ticks, {len(golden['code']) // 2} code bytes"
        )


if __name__ == "__main__":
    main()
