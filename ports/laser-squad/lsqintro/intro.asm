        ; TVC split-mode intro. rtvc-asm source, assembled with --format cas.
        ; Top 90 lines: 16-color banner. Below: 4-color stars, a bar, ROM-font scroller.
        ; One OUT (06H) per scanline sets the DAC sample and the video mode, so every
        ; line, including its video RAM wait states, must take exactly 200 T-states.
        ; The loop is 314 lines (one 62,800-T CRTC frame) less 105 T. FRAME_WAIT spends
        ; those 105 T polling for the frame interrupt request, so the loop resyncs every
        ; frame; half-T video waits make it slip by up to one 28-T poll step, which
        ; keeps every mode write inside horizontal blanking. Check with timing.py.

        BASIC_START

        BASS EQU 549
        TEXT EQU 0BA00H
        LINE90 EQU 9680H
        SCREEN_END EQU 0BC00H
        BAR EQU 0B9C0H
        PATTERN_HI EQU 60H

START:
        DI
        LD SP,7E00H
        LD A,50H
        OUT (02H),A
        XOR A
        OUT (0CH),A
        OUT (00H),A
        OUT (05H),A
        OUT (60H),A
        LD A,55H
        OUT (61H),A
        LD A,01H
        OUT (62H),A
        LD A,41H
        OUT (63H),A
        LD A,1
        OUT (06H),A

        ; Firmware CRTC start and cursor addresses: the display starts at video
        ; address 0 and the frame interrupt request follows the last paper line.
        ; VT-DOS leaves R14-R15 = 0AFFH, which requests it at line 175 instead.
        LD A,12
        OUT (70H),A
        XOR A
        OUT (71H),A
        LD A,13
        OUT (70H),A
        XOR A
        OUT (71H),A
        LD A,14
        OUT (70H),A
        LD A,0EH
        OUT (71H),A
        LD A,15
        OUT (70H),A
        LD A,0FFH
        OUT (71H),A

        LD HL,BANNER
        LD DE,8000H
        LD BC,5760
        LDIR

        LD HL,LINE90
        LD DE,LINE90+1
        LD BC,SCREEN_END-LINE90-1
        XOR A
        LD (HL),A
        LDIR

        LD HL,BAR
        LD DE,BAR+1
        LD BC,63
        LD A,0FFH
        LD (HL),A
        LDIR

        LD HL,STARS
        LD B,32
PLOT_STARS:
        LD E,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD A,80H
        LD (DE),A
        DJNZ PLOT_STARS

        LD HL,STARS
        LD (STAR_P),HL
        LD HL,TEXT+1
        LD (SRC),HL
        LD DE,TEXT
        LD IY,SCROLL
        LD IX,0
        XOR A
        LD (PAT_I),A
        LD A,(PATTERN)
        LD (LSTEP),A
        LD A,(PATTERN+1)
        LD (LSTEP+1),A
        LD A,(PATTERN+2)
        LD (DUR),A
        XOR A
        LD (FRAMES),A
        LD (FRAMES+1),A
        EXX
        LD HL,0
        LD DE,BASS
        LD BC,4000H
        EXX

        XOR A
        OUT (07H),A        ; drop a stale request; FRAME_WAIT syncs to the next one
        LD A,1
        JP BLANK_MUSIC1

BLANK_MUSIC2:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD (SAMP),A
        LD (SCRATCH),A
        JP $+3             ; 10 T: 197 T + 203 T work line (2-3 T VRAM waits) = 400
        JP BLANK_WORK_STAR

BANNER_MUSIC2:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 2
        LD (SAMP),A
        LD (SCRATCH),A
        JP $+3             ; 10 T: 197 T + 203 T work line (2-3 T VRAM waits) = 400
        JP BANNER_WORK

LOWER_MUSIC2:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD (SAMP),A
        LD (SCRATCH),A
        JP $+3             ; 10 T: 197 T + 203 T work line (2-3 T VRAM waits) = 400
        JP LOWER_WORK

BLANK_WORK_PAT:
        OUT (06H),A
        EX AF,AF'
        LD A,(DUR)
        DEC A
        LD (DUR),A
        INC HL
        INC DE
        JR Z,PAT_NEXT
        AND 0FFH
        AND 0FFH
        REPT 27            ; 108 T: same 141 T as the PAT_NEXT path
        NOP
        ENDR
        JR PAT_JOIN
PAT_JOIN:
        EX AF,AF'
        JP BLANK_MUSIC2
PAT_NEXT:
        LD A,(PAT_I)
        ADD A,4
        AND 31
        LD (PAT_I),A
        LD H,PATTERN_HI
        LD L,A
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD (LSTEP),DE
        INC HL
        LD A,(HL)
        LD (DUR),A
        JR PAT_JOIN

BLANK_WORK_STAR:
        OUT (06H),A
        EX AF,AF'
        LD HL,(STAR_P)
        LD E,(HL)
        INC L
        LD D,(HL)
        XOR A
        LD (DE),A
        LD A,E
        AND 63
        JR Z,STAR_WRAP
        DEC E
        NOP
        JR STAR_DRAW
STAR_WRAP:
        LD A,E
        OR 63
        LD E,A
STAR_DRAW:
        LD A,80H
        LD (DE),A
        LD (HL),D
        DEC L
        LD (HL),E
        INC L
        INC L
        LD A,L
        AND 63
        LD L,A
        LD (STAR_P),HL
        LD (SCRATCH),A
        EX AF,AF'
        DEC B
        JP NZ,BLANK_MUSIC2

BLANK_MUSIC_RESTORE:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD (SAMP),A
        LD (SCRATCH),A
        LD (SCRATCH),A     ; 200 T: BLANK_WORK_RESTORE has no VRAM access
        JP BLANK_WORK_RESTORE

BLANK_WORK_RESTORE:
        OUT (06H),A
        EX AF,AF'
        LD HL,(FRAMES)
        INC HL
        LD (FRAMES),HL
        LD HL,(SRC)
        LD D,H
        LD E,L
        DEC DE
        EX AF,AF'
        REPT 2             ; 95 T; the other 105 T go to FRAME_WAIT
        NOP
        ENDR

BANNER_MUSIC1:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 2
        LD (SAMP),A
        LD B,45
        AND 0FFH
        REPT 3             ; 12 T
        NOP
        ENDR
        JP BANNER_WORK

BANNER_WORK:
        OUT (06H),A
        EX AF,AF'
        EXX
        DEC B
        EXX
        JR Z,BANNER_WORK_ROW
BANNER_WORK_COPY:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        LD (SRC),HL
        AND 0FFH
        AND 0FFH
        REPT 20            ; 80 T
        NOP
        ENDR
        JR BANNER_WORK_JOIN
BANNER_WORK_ROW:
        LD A,(IY+0)
        LD (DE),A
        INC IYL
        LD D,H
        LD E,L
        INC HL
        LD A,D
        CP 0BCH
        JR NZ,BANNER_WORK_NOWRAP
        LD HL,TEXT+1
        LD DE,TEXT
        JR BANNER_WORK_MERGE
BANNER_WORK_NOWRAP:
        AND 0FFH
        REPT 5             ; 20 T
        NOP
        ENDR
BANNER_WORK_MERGE:
        LD (SRC),HL
        EXX
        LD B,64
        EXX
        AND 0FFH
        AND 0FFH
BANNER_WORK_JOIN:
        EX AF,AF'
        DEC B
        JP NZ,BANNER_MUSIC2

LOWER_MUSIC1:
        OUT (06H),A
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD (SAMP),A
        LD B,75
        AND 0FFH
        REPT 3             ; 12 T
        NOP
        ENDR
        JP LOWER_WORK

LOWER_WORK:
        OUT (06H),A
        EX AF,AF'
        EXX
        DEC B
        EXX
        JR Z,LOWER_WORK_ROW
LOWER_WORK_COPY:
        LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        LD (SRC),HL
        AND 0FFH
        AND 0FFH
        REPT 20            ; 80 T
        NOP
        ENDR
        JR LOWER_WORK_JOIN
LOWER_WORK_ROW:
        LD A,(IY+0)
        LD (DE),A
        INC IYL
        LD D,H
        LD E,L
        INC HL
        LD A,D
        CP 0BCH
        JR NZ,LOWER_WORK_NOWRAP
        LD HL,TEXT+1
        LD DE,TEXT
        JR LOWER_WORK_MERGE
LOWER_WORK_NOWRAP:
        AND 0FFH
        REPT 5             ; 20 T
        NOP
        ENDR
LOWER_WORK_MERGE:
        LD (SRC),HL
        EXX
        LD B,64
        EXX
        AND 0FFH
        AND 0FFH
LOWER_WORK_JOIN:
        EX AF,AF'
        DEC B
        JP NZ,LOWER_MUSIC2

BLANK_MUSIC1:
        EX AF,AF'
FRAME_WAIT:
        IN A,(59H)         ; bit 4 low: frame interrupt request latched
        AND 10H
        JP NZ,FRAME_WAIT
        EX AF,AF'
FRAME_SYNCED:
        OUT (06H),A        ; every later OUT (06H) is a whole number of lines after this
        OUT (07H),A        ; acknowledge the request after the mode write, keeping it in hblank
        EXX
        ADD HL,DE
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        PUSH DE
        LD DE,(LSTEP)
        ADD IX,DE
        POP DE
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD (SAMP),A
        LD B,35
        AND 0FFH           ; 12 T less than the other MUSIC1 lines: BLANK_WORK_PAT is 12 T longer
        JP BLANK_WORK_PAT

SCRATCH:
        DB 0
SAMP:
        DB 0
LSTEP:
        DW 0
DUR:
        DB 0
PAT_I:
        DB 0
SRC:
        DW 0
STAR_P:
        DW 0
FRAMES:
        DW 0

        ASSERT $ <= 6000H, "code and variables overlap PATTERN"
        DS 6000H-$
PATTERN:
        DW 1097
        DB 70
        DB 0
        DW 1644
        DB 70
        DB 0
        DW 2195
        DB 50
        DB 0
        DW 2195
        DB 50
        DB 0
        DW 2195
        DB 12
        DB 0
        DW 2765
        DB 12
        DB 0
        DW 3288
        DB 12
        DB 0
        DW 4389
        DB 24
        DB 0
        ASSERT $ <= 6100H, "PATTERN overlaps STARS"
        DS 6100H-$
STARS:
        ; {{STARS}}
        ASSERT $ <= 6200H, "STARS overlaps SCROLL"
        DS 6200H-$
SCROLL:
        ; {{SCROLL}}
BANNER:
        ; {{BANNER}}
        ASSERT $ <= 7E00H, "intro collides with the stack at 7E00H"
        ASSERT BANNER-SCROLL = 256, "scroll stream must be 256 bytes for INC IYL"
        ASSERT $-BANNER = 5760, "banner must be 90 lines of 64 bytes"
