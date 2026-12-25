.text
.extern read_int
    MOV R6, fmt
    MOV R7, 0
load:
    MOVB R0, [INPUT]
    CMP R0, 10
    JZ loaded
    CMP R0, 0
    JZ error
    CMP R7, 32
    JZ error
    MOVB [R6], R0
    ADD R6, 1
    ADD R7, 1
    JMP load
loaded:
    MOVB [R6], 0
    MOV R6, fmt
    MOV R7, 0
count_scan:
    MOVB R0, [R6]
    CMP R0, 0
    JZ counted
    ADD R6, 1
    CMP R0, 37
    JNZ count_scan
    MOV R2, R6
    MOVB R0, [R2]
    CMP R0, 45
    JNZ count_digits
    ADD R2, 1
count_digits:
    MOVB R0, [R2]
    CMP R0, 100
    JZ count_decimal
    CMP R0, 48
    JL count_scan
    CMP R0, 58
    JL count_next
    JMP count_scan
count_next:
    ADD R2, 1
    JMP count_digits
count_decimal:
    ADD R7, 1
    MOV R6, R2
    ADD R6, 1
    JMP count_scan
counted:
    CMP R7, 0
    JZ verbatim
    MUL R7, 4
    ADD R7, values
    MOV [values_end], R7
    MOV [pass], 0
    JMP begin_scan
verbatim:
    MOV R6, fmt
verbatim_next:
    MOVB R0, [R6]
    CMP R0, 0
    JZ finish
    MOVB [OUTPUT], R0
    ADD R6, 1
    JMP verbatim_next
begin_scan:
    MOV R6, fmt
    MOV R7, values
scan:
    MOVB R0, [R6]
    CMP R0, 0
    JZ finish_scan
    ADD R6, 1
    CMP R0, 37             ; %
    JZ spec
literal:
    CMP [pass], 0
    JZ scan
    MOVB [OUTPUT], R0
    JMP scan
spec:
    MOVB R0, [R6]
    CMP R0, 37
    JNZ width_init
    ADD R6, 1              ; %% consumes no integer
    JMP literal
width_init:
    MOV [left], 0
    MOV [zero_pad], 0
    MOV [width], 0
    CMP R0, 45             ; -
    JZ left_init
    CMP R0, 48             ; initial 0 requests zero padding
    JNZ width_loop
    MOV [zero_pad], 1
    JMP width_loop
left_init:
    MOV [left], 1
    ADD R6, 1
width_loop:
    MOVB R0, [R6]
    CMP R0, 100            ; d
    JZ integer
    CMP R0, 48
    JL error
    CMP R0, 58
    JL width_digit
    JMP error
width_digit:
    SUB R0, 48
    CMP [width], 214748364
    JL width_commit
    JNZ error
    CMP R0, 8
    JL width_commit
    JMP error
width_commit:
    MUL [width], 10
    ADD [width], R0
    ADD R6, 1
    JMP width_loop
integer:
    ADD R6, 1
    CMP [pass], 0
    JNZ format_value
    CALL read_int
    CMP R1, 0
    JNZ error
    MOV [R7], R0
    ADD R7, 4
    JMP scan
format_value:
    MOV R0, [R7]
    ADD R7, 4
    MOV [negative], 0
    CMP R0, 0
    JL neg
    MOV R2, 0
    SUB R2, R0
    MOV R0, R2
    JMP collect_start
neg:
    MOV [negative], 1
collect_start:
    MOV R2, digits
    MOV R3, 0
collect:
    MOV R4, R0
    MOD R4, 10
    MOV R5, 48
    SUB R5, R4
    MOVB [R2], R5
    ADD R2, 1
    ADD R3, 1
    DIV R0, 10
    CMP R0, 0
    JNZ collect
    SUB [width], R3
    SUB [width], [negative]
    CMP [left], 0
    JNZ emit_sign
    CMP [zero_pad], 0
    JNZ emit_sign
    MOV R0, 32
    CALL pad
emit_sign:
    CMP [negative], 0
    JZ pad_zero
    MOVB [OUTPUT], 45
pad_zero:
    CMP [zero_pad], 0
    JZ emit_digits
    MOV R0, 48
    CALL pad
emit_digits:
    SUB R2, 1
    MOVB R0, [R2]
    MOVB [OUTPUT], R0
    SUB R3, 1
    CMP R3, 0
    JNZ emit_digits
    CMP [left], 0
    JZ scan
    MOV R0, 32
    CALL pad
    JMP scan
pad:
    CMP [width], 1
    JL pad_done
    MOVB [OUTPUT], R0
    SUB [width], 1
    JMP pad
pad_done:
    RET
finish_scan:
    CMP [pass], 0
    JNZ finish
    CMP R7, [values_end]
    JNZ error
    MOV [pass], 1
    JMP begin_scan
finish:
    HALT
error:
    MOVB [OUTPUT], 45
    MOVB [OUTPUT], 49
    HALT

.data
fmt:
    .org 36              
values:
    .org 100             
pass:
    .word 0
left:
    .word 0
zero_pad:
    .word 0
width:
    .word 0
negative:
    .word 0
digits:
    .org 132              
values_end:
    .word 0
