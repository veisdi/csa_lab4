.text
.extern read_int, print_int
    CALL read_int
    CMP R1, 0
    JNZ invalid
    MOV [n], R0
    CMP R0, 0
    JL invalid
    CMP R0, 257
    JL stream_load
    JMP invalid
stream_load:
    MOV R6, input_words
    MOV R7, R0
    MUL R7, 8
stream_read:
    CMP R7, 0
    JZ kernel
    CALL read_int
    CMP R1, 0
    JNZ invalid
    MOV [R6], R0
    ADD R6, 4
    SUB R7, 1
    JMP stream_read
kernel:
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
    JMP stream_output
invalid:
    MOV [result], -1
    JMP fail
overflow:
    MOV [result], 0xCCCCCCCC
fail:
    MOV [count], 1
    JMP stream_output
stream_output:
    MOV R6, result
    MOV R7, [count]
stream_print:
    CMP R7, 0
    JZ stream_end
    MOV R0, [R6]
    CALL print_int
    MOVB [OUTPUT], 10
    ADD R6, 4
    SUB R7, 1
    JMP stream_print
stream_end:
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
