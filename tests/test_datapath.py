import pytest

from datapath import INPUT, OUTPUT, DataPath, calculate
from linker import link
from machine import Machine
from translator import assemble_object


def test_flags():
    r, f = calculate("ADD", 0xFFFFFFFF, 1)
    assert r == 0 and f.z and f.c and not f.v
    r, f = calculate("ADD", 0x7FFFFFFF, 1)
    assert r == 0x80000000 and f.n and f.v and not f.c
    r, f = calculate("CMP", 0x80000000, 1)
    assert f.n != f.v and f.c


def test_ports():
    d = DataPath(b"\0" * 4, b"abc", b"Z")
    assert d.fetch_word() == 0
    assert d.read_data(0, 1) == 97
    with pytest.raises(RuntimeError):
        d.write_data(1, 0, 1)
    d.begin_cycle()
    d.write_data(1, 255, 1)
    assert d.mem[:3] == b"a\xffc"
    d.begin_cycle()
    assert d.read_data(INPUT, 1) == 90
    d.begin_cycle()
    d.write_data(OUTPUT, 65, 1)
    assert d.output == b"A"


@pytest.mark.parametrize("address", [-1, INPUT - 3, OUTPUT, 65536])
def test_bounds(address):
    with pytest.raises(ValueError):
        DataPath(b"", b"").read_data(address)


def test_stack():
    d = DataPath(b"", b"")
    with pytest.raises(ValueError):
        d.release_stack()
    d.reserve_stack()
    assert d.sp == INPUT - 4
    d.release_stack()
    assert d.sp == INPUT


def test_byte_and_quotes(tmp_path):
    p = tmp_path / "a.asm"
    p.write_text(r"""MOVB R0, [message]
MOVB [OUTPUT], R0
HALT
.data
message:
.string "A\";B" ; comment
""")
    code, data = link([assemble_object(p)])
    assert data == b'A";B\0'
    assert Machine(code, data).run() == b"A"
