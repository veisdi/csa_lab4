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
    MOV R3, 0
loop:
    CMP R0, 0
    JZ done
    MOV R5, R1
    ADD R5, 16
    MOV R4, [R1]
    MUL R4, [R5]
    JO overflow
    MOV [R2], R4
    ADD R1, 4
    ADD R5, 4
    ADD R2, 4
    MOV R4, [R1]
    MUL R4, [R5]
    JO overflow
    MOV [R2], R4
    ADD R1, 4
    ADD R5, 4
    ADD R2, 4
    MOV R4, [R1]
    MUL R4, [R5]
    JO overflow
    MOV [R2], R4
    ADD R1, 4
    ADD R5, 4
    ADD R2, 4
    MOV R4, [R1]
    MUL R4, [R5]
    JO overflow
    MOV [R2], R4
    ADD R1, 4
    ADD R5, 4
    ADD R2, 4
    ADD R1, 16
    ADD R3, 4
    SUB R0, 1
    JMP loop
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
.org 8196
count:
.word 0
result:
.org 12296
