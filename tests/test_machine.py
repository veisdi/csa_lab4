import struct

from machine import Machine
from translator import assemble


def test_hello():
    m = Machine(*assemble(["examples/hello.asm"]))
    assert m.run() == b"Hello World!"


def test_cat():
    m = Machine(*assemble(["examples/cat.asm"]), b"abc")
    assert m.run() == b"abc"


def test_vector():
    m = Machine(*assemble(["examples/vector.asm"]))
    m.run()
    assert struct.unpack_from("<4I", m.mem, 32) == (11, 22, 33, 44)


def test_output_sink():
    tokens = iter([255, 0, 65])
    observed = bytearray()
    m = Machine(*assemble(["examples/cat.asm"]), tokens, output_sink=observed.append)
    assert m.run(None) == b""
    assert observed == b"\xff\0A"
    assert m.stop_reason == "INPUT_EOF"


def test_file_input_and_tick_limit_cli(tmp_path):
    import subprocess
    import sys

    from linker import write_images
    from translator import assemble_object

    prefix = tmp_path / "cat"
    write_images([assemble_object("examples/cat.asm")], prefix)
    input_file = tmp_path / "input.bin"
    input_file.write_bytes(b"\xff\0A")
    trace = tmp_path / "trace.txt"
    cmd = [sys.executable, "machine.py", f"{prefix}.code.bin", f"{prefix}.data.bin"]
    process = subprocess.run(
        [*cmd, "--input-file", str(input_file), "--trace-file", str(trace)],
        capture_output=True,
        check=True,
    )
    assert process.stdout == input_file.read_bytes()
    assert b"INPUT_EOF" in process.stderr
    assert "INPUT:ff" in trace.read_text() and "OUTPUT:ff" in trace.read_text()
    process = subprocess.run(
        [*cmd, "--input-file", "-", "--limit", "0"],
        input=b"B",
        capture_output=True,
        check=True,
    )
    assert process.stdout == b"B"
    limited = subprocess.run(
        [*cmd, "--input", "C", "--limit", "1"], capture_output=True
    )
    assert (
        limited.returncode == 2
        and b"TICK_LIMIT" in limited.stderr
        and limited.stdout == b""
    )
