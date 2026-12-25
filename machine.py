import argparse
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import BinaryIO

from control_unit import ControlUnit, StopReason
from datapath import DataPath

DEFAULT_LIMIT = 2_000_000


class Machine(DataPath):
    def __init__(
        self,
        code: bytes,
        data: bytes,
        input_data: Iterable[int] = b"",
        *,
        record_trace: bool = True,
        output_sink: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(code, data, input_data, output_sink=output_sink)
        self.cu = ControlUnit(self, record_trace=record_trace)

    @property
    def ticks(self) -> int:
        return self.cu.ticks

    @property
    def instructions(self) -> int:
        return self.cu.instructions

    @property
    def trace(self) -> list[str]:
        return self.cu.trace

    @property
    def halted(self) -> bool:
        return self.cu.halted

    @property
    def stop_reason(self) -> StopReason | None:
        return self.cu.stop_reason

    def tick(self) -> None:
        self.cu.tick()

    def step(self) -> None:
        self.tick()
        while not self.halted and self.cu.mpc != 0:
            self.tick()

    def run(self, limit: int | None = DEFAULT_LIMIT) -> bytes:
        while not self.halted and (limit is None or self.ticks < limit):
            self.tick()
        return bytes(self.output)


def stream_tokens(handle: BinaryIO) -> Iterator[int]:
    read = getattr(handle, "read1", handle.read)
    while chunk := read(8192):
        yield from chunk


def main() -> int:
    parser = argparse.ArgumentParser(description="Run linked Harvard images")
    parser.add_argument("code", type=Path)
    parser.add_argument("data", type=Path)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--input", default="", help="literal UTF-8 input (default: empty)"
    )
    inputs.add_argument(
        "--input-file", metavar="PATH", help="read raw bytes from a file (- for stdin)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help="maximum number of microticks (0 = unlimited)",
    )
    parser.add_argument(
        "--trace", action="store_true", help="write the microtick trace to stderr"
    )
    parser.add_argument(
        "--trace-file", type=Path, help="save the microtick trace to a text file"
    )
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit must not be negative")

    code, data = args.code.read_bytes(), args.data.read_bytes()
    record = args.trace or args.trace_file is not None

    def send_byte(token: int) -> None:
        sys.stdout.buffer.write(bytes((token,)))
        if args.input_file == "-" or sys.stdout.isatty():
            sys.stdout.buffer.flush()

    def run(tokens: Iterable[int]) -> Machine:
        cpu = Machine(code, data, tokens, record_trace=record, output_sink=send_byte)
        cpu.run(args.limit or None)
        return cpu

    if args.input_file == "-":
        machine = run(stream_tokens(sys.stdin.buffer))
    elif args.input_file is not None:
        with Path(args.input_file).open("rb") as handle:
            machine = run(stream_tokens(handle))
    else:
        machine = run(args.input.encode())

    sys.stdout.buffer.flush()
    if record:
        trace = "\n".join(machine.trace) + ("\n" if machine.trace else "")
        if args.trace:
            sys.stderr.write(trace)
        if args.trace_file:
            args.trace_file.write_text(trace, encoding="utf-8")
    reason = machine.stop_reason.value if machine.stop_reason else "TICK_LIMIT"
    print(
        f"ticks: {machine.ticks}; stop: {reason}; instructions: {machine.instructions}",
        file=sys.stderr,
    )
    return 0 if machine.halted else 2


if __name__ == "__main__":
    raise SystemExit(main())
