; Sound effects. sound.py describes the data. The frame interrupt plays them.

; Play effect A. Use the macros SFX and PSFX.
PLAY:   PUSH HL
        PUSH DE
        PUSH BC
        LD L,A
        INC A
        LD (SFXNO),A
        XOR A
        LD (SNDT),A             ; the interrupt leaves the buffer alone
        LD A,MAPU2
        OUT (02H),A
        LD H,0
        ADD HL,HL
        LD DE,SOUNDS
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD DE,SNDBUF
        LD BC,SNDLEN
        LDIR
        LD A,MAPVID
        OUT (02H),A
        LD HL,SNDBUF
        LD (SNDPTR),HL
        LD A,1
        LD (SNDT),A
        POP BC
        POP DE
        POP HL
        RET

; The next entry. Runs in the interrupt; uses A.
SNDNEXT:
        PUSH HL
        LD HL,(SNDPTR)
        LD A,(HL)
        OR A
        JR Z,SNDEND
        LD (SNDT),A
        INC HL
        LD A,(HL)
        OUT (04H),A
        INC HL
        LD A,(HL)
        INC HL
        LD (SNDPTR),HL
        LD L,A
        AND 0FH
        OR 10H
        OUT (05H),A
        LD A,L
        RRCA
        RRCA
        AND 3CH
        OR 82H                  ; 16 colours
        OUT (06H),A
SNDSET: POP HL
        RET
SNDEND: POP HL
SILENCE:
        XOR A
        LD (SNDT),A
        OUT (05H),A
        LD A,82H
        OUT (06H),A
        RET
