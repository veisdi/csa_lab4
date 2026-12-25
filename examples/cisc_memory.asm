.text
    ADD [0], [4]            ; two reads and one write through the same port
    MOV R0, [0]
    MOVB [OUTPUT], R0       ; 'A'
    SUM [8], [0], -2, 4, 33 ; variable arity, CISC and a long immediate
    HALT
.data
    .word 40, 25, 0
