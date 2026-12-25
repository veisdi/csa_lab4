.text
.global read_int, print_int
read_int:
    MOV R0, 0
    MOV R2, 0
    MOV R3, 0
ri_space:
    MOVB R4, [INPUT]
    CMP R4, 0
    JZ ri_nul
    CMP R4, 32
    JZ ri_space
    CMP R4, 9
    JZ ri_space
    CMP R4, 45
    JNZ ri_plus
    MOV R2, 1
    JMP ri_next
ri_plus:
    CMP R4, 43
    JNZ ri_digit
ri_next:
    MOVB R4, [INPUT]
ri_digit:
    CMP R4, 10
    JZ ri_end
    CMP R4, 48
    JL ri_error
    CMP R4, 58
    JL ri_valid
    JMP ri_error
ri_valid:
    SUB R4, 48
    CMP R0, -214748364
    JL ri_error
    JNZ ri_acc
    CMP R4, 8
    JL ri_acc
    JNZ ri_error
    CMP R2, 0
    JZ ri_error
ri_acc:
    MUL R0, 10
    SUB R0, R4
    ADD R3, 1
    JMP ri_next
ri_end:
    CMP R3, 0
    JZ ri_error
    CMP R2, 0
    JNZ ri_ok
    MOV R5, 0
    SUB R5, R0
    MOV R0, R5
ri_ok:
    MOV R1, 0
    RET
ri_error:
    MOV R1, 1
    RET
ri_nul:
    MOV R1, 2
    RET
print_int:
    CMP R0, 0
    JL pi_negative
    MOV R2, 0
    SUB R2, R0
    MOV R0, R2
    JMP pi_start
pi_negative:
    MOVB [OUTPUT], 45
pi_start:
    MOV R2, digits
    MOV R3, 0
pi_collect:
    MOV R4, R0
    MOD R4, 10
    MOV R5, 48
    SUB R5, R4
    MOVB [R2], R5
    ADD R2, 1
    ADD R3, 1
    DIV R0, 10
    CMP R0, 0
    JNZ pi_collect
pi_emit:
    SUB R2, 1
    MOVB R4, [R2]
    MOVB [OUTPUT], R4
    SUB R3, 1
    CMP R3, 0
    JNZ pi_emit
    RET
.data
digits:
.org 12
