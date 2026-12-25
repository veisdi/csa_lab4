.text
loop:
    MOVB R0, [INPUT]
    MOVB [OUTPUT], R0
    JMP loop
