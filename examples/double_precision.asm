.text
.extern read_int
    MOV R6, 0                  
    MOV R7, 0                  
loop:
    CALL read_int
    CMP R1, 0
    JNZ error
    CMP R0, 0
    JZ finish
    JL negative
    JMP accumulate
negative:
    SUB R7, 1              
accumulate:
    ADD R6, R0
    JC carry
    JMP loop
carry:
    ADD R7, 1             
    JMP loop
finish:
    MOV [low], R6
    MOV [high], R7
    MOV R0, R7
    CALL print_hex_word
    MOV R0, R6
    CALL print_hex_word
    MOVB [OUTPUT], 10
    HALT
error:
    MOV [low], -1
    MOV [high], -1
    MOVB [OUTPUT], 69      ; E
    MOVB [OUTPUT], 82      ; R
    MOVB [OUTPUT], 82      ; R
    MOVB [OUTPUT], 10
    HALT

print_hex_word:
    MOV R2, hex_end
hex_collect:
    MOV R3, R0
    MOD R3, 16
    CMP R3, 0
    JL hex_adjust
    JMP hex_quotient
hex_adjust:
    ADD R3, 16
hex_quotient:
    SUB R0, R3
    DIV R0, 16
    CMP R3, 10
    JL hex_numeric
    ADD R3, 87             ; 'a' - 10
    JMP hex_store
hex_numeric:
    ADD R3, 48
hex_store:
    SUB R2, 1
    MOVB [R2], R3
    CMP R2, hex_buffer
    JNZ hex_collect
hex_emit:
    MOVB R3, [R2]
    MOVB [OUTPUT], R3
    ADD R2, 1
    CMP R2, hex_end
    JNZ hex_emit
    RET

.data
low:
    .word 0
high:
    .word 0
hex_buffer:
    .org 16
hex_end:
