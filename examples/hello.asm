.text
    MOV R0, message
    CALL print_cstr
    HALT

print_cstr:
    MOVB R1, [R0]
    CMP R1, 0
    JZ print_done
    MOVB [OUTPUT], R1
    ADD R0, 1
    JMP print_cstr
print_done:
    RET

.data
message:
    .string "Hello World!"
