.text
    MOV R0, prompt
    CALL print
    MOV R2, buffer
    MOV R3, 0
read:
    MOVB R1, [INPUT]
    CMP R1, 10
    JZ done
    CMP R3, 255
    JZ done
    MOVB [R2], R1
    ADD R2, 1
    ADD R3, 1
    JMP read
done:
    MOVB [R2], 0
    MOV R0, greeting
    CALL print
    MOV R0, buffer
    CALL print
    MOVB [OUTPUT], 33
    MOVB [OUTPUT], 10
    HALT
print:
    MOVB R1, [R0]
    CMP R1, 0
    JZ ret_print
    MOVB [OUTPUT], R1
    ADD R0, 1
    JMP print
ret_print:
    RET
.data
prompt:
.string "What is your name?\n"
greeting:
.string "Hello, "
buffer:
.org 512
