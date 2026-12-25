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
.org 2052
count:
.word 0
result:
.org 4104
