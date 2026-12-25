.text
.extern read_int, print_int
    CALL read_int
    CMP R1, 0
    JNZ invalid
    CMP R0, 1
    JL invalid
    JZ composite
    MOV R2, 2
loop:
    MOV R3, R0
    DIV R3, R2
    CMP R3, R2
    JL prime
    MOV R3, R0
    MOD R3, R2
    CMP R3, 0
    JZ composite
    ADD R2, 1
    JMP loop
prime:
    MOV R0, 1
    JMP finish
composite:
    MOV R0, 0
    JMP finish
invalid:
    MOV R0, -1
finish:
    CALL print_int
    HALT
