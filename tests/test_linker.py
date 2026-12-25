import struct

from linker import link
from machine import Machine
from translator import assemble_object


def test_independent_modules(tmp_path):
    a = tmp_path / "a.asm"
    b = tmp_path / "b.asm"
    a.write_text(".extern emit\nCALL emit\nHALT\n.data\n.byte 99\n")
    b.write_text(
        '.global emit\nemit:\nMOV R0, msg\nMOV R1, [R0]\nMOV [OUTPUT], R1\nRET\n.data\nmsg:\n.string "X"\n'
    )
    oa, ob = assemble_object(a), assemble_object(b)
    code, data = link([oa, ob])
    assert struct.unpack_from("<I", code, 4)[0] == len(oa.text)
    assert data == b"cX\0"
    assert Machine(code, data).run() == b"X"
