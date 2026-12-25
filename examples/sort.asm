.text

.extern read_int, print_int
    MOV R6, array
    MOV R7, 0
load:
    CALL read_int
    CMP R1, 2
    JZ start
    CMP R1, 0
    JNZ error
    CMP R7, 128
    JZ error
    MOV [R6], R0
    ADD R6, 4
    ADD R7, 1
    JMP load
start:
    MOV R2, R7
    CMP R2, 2
    JL output
outer:
    SUB R2, 1
    MOV R3, R2
    MOV R4, array
inner:
    MOV R5, R4
    ADD R5, 4
    MOV R0, [R4]
    MOV R1, [R5]
    CMP R1, R0
    JL swap
    JMP advance
swap:
    MOV [R4], R1
    MOV [R5], R0
advance:
    ADD R4, 4
    SUB R3, 1
    JNZ inner
    CMP R2, 1
    JNZ outer
output:
    MOV R6, array
emit:
    CMP R7, 0
    JZ end
    MOV R0, [R6]
    CALL print_int
    MOVB [OUTPUT], 10
    ADD R6, 4
    SUB R7, 1
    JMP emit
end:
    MOVB [OUTPUT], 0
    HALT
error:
    MOVB [OUTPUT], 69 ; E
    MOVB [OUTPUT], 82 ; R
    MOVB [OUTPUT], 82 ; R
    MOVB [OUTPUT], 0
    HALT
.data
array:
.org 512
