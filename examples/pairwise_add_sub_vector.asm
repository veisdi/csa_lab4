.text
    MOV R0, [n]
    CMP R0, 0
    JL invalid
    CMP R0, 257
    JL valid
    JMP invalid
valid:
    MOV R1, input_words
    MOV R2, result
    MOV R3, R0
    MUL R3, 2         
loop:
    CMP R0, 4
    JL tail

    MOV [scratch_0_0], [R1]
    ADD R1, 4
    MOV [scratch_1_0], [R1]
    ADD R1, 4
    MOV [scratch_0_1], [R1]
    ADD R1, 4
    MOV [scratch_1_1], [R1]
    ADD R1, 4
    MOV [scratch_0_2], [R1]
    ADD R1, 4
    MOV [scratch_1_2], [R1]
    ADD R1, 4
    MOV [scratch_0_3], [R1]
    ADD R1, 4
    MOV [scratch_1_3], [R1]
    ADD R1, 4
    VLOAD V0, scratch_0_0
    VLOAD V1, scratch_1_0
    VADD V2, V0, V1
    JO overflow
    VSUB V3, V0, V1
    JO overflow
    VSTORE V2, scratch_0_0
    VSTORE V3, scratch_1_0
    MOV [R2], [scratch_0_0]
    ADD R2, 4
    MOV [R2], [scratch_1_0]
    ADD R2, 4
    MOV [R2], [scratch_0_1]
    ADD R2, 4
    MOV [R2], [scratch_1_1]
    ADD R2, 4
    MOV [R2], [scratch_0_2]
    ADD R2, 4
    MOV [R2], [scratch_1_2]
    ADD R2, 4
    MOV [R2], [scratch_0_3]
    ADD R2, 4
    MOV [R2], [scratch_1_3]
    ADD R2, 4
    SUB R0, 4
    JMP loop
tail:
    CMP R0, 0
    JZ done
    MOV R4, [R1]
    ADD R1, 4
    MOV R5, [R1]
    ADD R1, 4
    MOV R6, R4
    ADD R4, R5
    JO overflow
    SUB R6, R5
    JO overflow
    MOV [R2], R4
    ADD R2, 4
    MOV [R2], R6
    ADD R2, 4
    SUB R0, 1
    JMP tail
done:
    MOV [count], R3
    HALT
invalid:
    MOV [result], -1
    JMP fail
overflow:
    MOV [result], 0xCCCCCCCC
fail:
    MOV [count], 1
    HALT
.data
n:
.word 0
input_words:
.org 2052
count:
.word 0
result:
.org 4104
scratch_0_0:
.word 0
scratch_0_1:
.word 0
scratch_0_2:
.word 0
scratch_0_3:
.word 0
scratch_1_0:
.word 0
scratch_1_1:
.word 0
scratch_1_2:
.word 0
scratch_1_3:
.word 0
