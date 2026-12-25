.text
    VLOAD V0, a
    VLOAD V1, b
    VADD V2, V0, V1
    VSTORE V2, c
    HALT
.data
a:
.word 1
.word 2
.word 3
.word 4
b:
.word 10
.word 20
.word 30
.word 40
c:
.word 0
.word 0
.word 0
.word 0
