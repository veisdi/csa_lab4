import json
import struct
from pathlib import Path

from machine import Machine
from translator import assemble


def run_case(base, suffix, values, stream):
    name = f"examples/{base}_{suffix}"
    if stream:
        code, data = assemble([f"{name}_stream.asm", "examples/numeric.asm"])
        stdin = "".join(f"{n}\n" for n in values).encode("ascii")
    else:
        code, data = assemble([f"{name}.asm"])
        image = bytearray(data)
        struct.pack_into(f"<{len(values)}i", image, 0, *values)
        data, stdin = bytes(image), b""
    machine = Machine(code, data, stdin, record_trace=False)
    output = machine.run(500000)
    if not machine.halted:
        raise RuntimeError(f"Unfinished benchmark: {name}")
    if not stream:
        offset = 4 + 256 * (8 if base == "pairwise_add_sub" else 32)
        count = struct.unpack_from("<I", machine.mem, offset)[0]
        output = struct.unpack_from(f"<{count}i", machine.mem, offset + 4)
    return machine.ticks, len(code), output


def main():
    cases = []
    for base in ("pairwise_add_sub", "four_lane_mac"):
        structure = json.loads(Path(f"golden/vector_{base}_scalar.json").read_text())
        stream = json.loads(Path(f"golden/stream_{base}_scalar.json").read_text())
        cases += [(base, structure["input"], False), (base, stream["values"], True)]
    full = json.loads(Path("golden/stream_pairwise_full_scalar.json").read_text())
    cases.append(("pairwise_add_sub", full["values"], True))
    cases += [
        ("pairwise_add_sub", [64] + [10, 3] * 64, stream) for stream in (False, True)
    ]
    print(
        "Algorithm | data | count | scalar ticks | SIMD ticks | scalar bytes | SIMD bytes"
    )
    for base, values, stream in cases:
        scalar_ticks, scalar_size, scalar_output = run_case(
            base, "scalar", values, stream
        )
        vector_ticks, vector_size, vector_output = run_case(
            base, "vector", values, stream
        )
        assert scalar_output == vector_output
        print(
            f"{base} | {'stream' if stream else 'DMEM'} | {values[0]} | "
            f"{scalar_ticks} | {vector_ticks} | {scalar_size} | {vector_size}"
        )


if __name__ == "__main__":
    main()
