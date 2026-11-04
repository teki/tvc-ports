        ; TVC split-mode intro. rtvc-asm source, assembled with --format cas.
        ; Top 90 lines: 16-color banner. Below: 4-color stars and a bar, then a
        ; 2-color ROM-font scroller that moves one pixel a frame.
        ; One OUT (06H) per scanline sets the DAC sample and the video mode, so every
        ; line, including its video RAM wait states, must take 200 T-states; a line
        ; pair must take exactly 400. The loop is 314 lines (one 62,800-T CRTC
        ; frame) less 92 T. FRAME_WAIT spends them polling for the frame interrupt
        ; request, so the loop resyncs every frame; half-T video waits make it slip
        ; by up to one 28-T poll step, which keeps every mode write inside
        ; horizontal blanking. Check with timing.py.

        BASIC_START

        BASS EQU 549
        TEXT EQU 0BA00H
        LINE90 EQU 9680H
        SCREEN_END EQU 0BC00H
        BAR EQU 0B9C0H
        PATTERN_HI EQU 60H
        FEEDTAB_HI EQU 62H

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
        LD IX,0
        XOR A
        LD (PAT_I),A
        LD (FRAMES),A
        LD A,(PATTERN+2)
        LD (DUR),A
        EXX
        LD HL,0
        LD DE,BASS
        LD BC,(PATTERN)
        EXX

        XOR A
        OUT (07H),A        ; drop a stale request; FRAME_WAIT syncs to the next one
        LD A,1
        JP BLANK_MUSIC1

        ; Each music line starts with OUT (06H),A and computes the next sample,
        ; which the following work line writes again. A two-voice square-wave
        ; mix goes to DAC bits 2-5, the video mode to bits 0-1.

        ; Lines 242-311: move one star a line pair.
BLANK_MUSIC2:
        OUT (06H),A
        EXX
        ADD HL,DE          ; voice 1: BASS step in DE'
        ADD IX,BC          ; voice 2: pattern step in BC'
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        AND 0FFH
        REPT 20            ; 87 T: 197 T + 203 T star line (VRAM waits) = 400
        NOP
        ENDR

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
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        AND 0FFH
        AND 0FFH
        REPT 19            ; 90 T
        NOP
        ENDR

        ; Load the next scroller feed byte, FEED+(FRAMES & 7), from FEEDTAB.
BLANK_WORK_RESTORE:
        OUT (06H),A
        EX AF,AF'
        LD A,(FRAMES)
        INC A
        LD (FRAMES),A
        LD L,A
        LD H,FEEDTAB_HI
        LD E,(HL)
        AND 7
        OR FEED-PATTERN
        LD L,A
        LD H,PATTERN_HI
        LD (HL),E
        EX AF,AF'
        LD D,0             ; 106 T: with the 202-T last line, FRAME_WAIT gets 92 T

        ; Lines 0-89: the 16-color banner.
BANNER_MUSIC1:
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 2
        LD B,45
        LD (SCRATCH),A
        REPT 15            ; 73 T
        NOP
        ENDR
        JP BANNER_WORK

BANNER_MUSIC2:
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 2
        AND 0FFH
        AND 0FFH
        REPT 19            ; 90 T
        NOP
        ENDR

BANNER_WORK:
        OUT (06H),A
        AND 0FFH
        REPT 42            ; 175 T
        NOP
        ENDR
        DEC B
        JP NZ,BANNER_MUSIC2

        ; Lines 90-219: 4-color stars. 64 line pairs shift the 8 text rows left
        ; one pixel, 8 bytes a pair, right to left. RL (HL) moves each byte's top
        ; bit into the next byte through the carry, which F' keeps across the
        ; music code. Each row starts with the carry from SLA on its feed byte.
LOWER_MUSIC1:
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD B,8
        LD HL,TEXT+511     ; last byte of the bottom text row
        LD IY,FEED
        AND 0FFH
        REPT 13            ; 59 T
        NOP
        ENDR

LOWER_WORK:
        OUT (06H),A
        AND 0FFH
        AND 0FFH
        REPT 47            ; 202 T: ROW_MUSIC starts as late as after SCROLL_WORK
        NOP
        ENDR

ROW_MUSIC:
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        SLA (IY+0)         ; carry = the row's next pixel
        INC IYL
        RL (HL)
        DEC L
        LD D,0
        LD D,0
        NOP                ; 22 T: 186 T with VRAM waits
        NOP

ROW_WORK:
        OUT (06H),A
        REPT 7
        RL (HL)
        DEC L
        ENDR
        LD E,7
        REPT 7             ; 28 T: 200 T with VRAM waits
        NOP
        ENDR

SCROLL_MUSIC:
        OUT (06H),A
        EX AF,AF'          ; keep the carry in F'
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD C,A
        EX AF,AF'          ; carry back, A = the old sample
        LD A,C
        REPT 3
        RL (HL)
        DEC L
        ENDR
        LD D,0             ; 200 T with VRAM waits

SCROLL_WORK:
        OUT (06H),A
        REPT 4
        RL (HL)
        DEC L
        ENDR
        RL (HL)
        DEC HL             ; row 4 starts a page
        LD D,0
        REPT 14            ; 63 T: 200 T with VRAM waits
        NOP
        ENDR
        DEC E
        JP NZ,SCROLL_MUSIC
        DEC B              ; 14 T more on the way to the next row
        JP NZ,ROW_MUSIC

        ; Lines 220-231: 4-color stars and the bar.
TAIL_MUSIC:
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        REPT 19            ; 76 T: 186 T after the 14-T loop exit
        NOP
        ENDR
        OUT (06H),A
        LD (SCRATCH),A
        REPT 44            ; 189 T
        NOP
        ENDR

        REPT 5
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        AND 0FFH
        AND 0FFH
        REPT 19            ; 90 T
        NOP
        ENDR
        OUT (06H),A
        LD (SCRATCH),A
        REPT 44            ; 189 T
        NOP
        ENDR
        ENDR

        ; Lines 232-239: the scroller in 2-color mode.
TEXT_MUSIC:
        REPT 3
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 0
        AND 0FFH
        AND 0FFH
        REPT 19            ; 90 T
        NOP
        ENDR
        OUT (06H),A
        LD (SCRATCH),A
        REPT 44            ; 189 T
        NOP
        ENDR
        ENDR
        OUT (06H),A
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 0
        AND 0FFH
        AND 0FFH
        REPT 19            ; 90 T
        NOP
        ENDR
        OUT (06H),A
        AND 0FFH
        REPT 46            ; 191 T: FRAME_WAIT starts 62,708 T after FRAME_SYNCED
        NOP
        ENDR

BLANK_MUSIC1:
        EX AF,AF'
FRAME_WAIT:
        IN A,(59H)         ; bit 4 low: frame interrupt request latched
        AND 10H
        JP NZ,FRAME_WAIT
        EX AF,AF'

        ; Lines 240-241: sync to the frame and step the tune.
FRAME_SYNCED:
        OUT (06H),A        ; every later OUT (06H) is a whole number of lines after this
        OUT (07H),A        ; acknowledge the request after the mode write, keeping it in hblank
        EXX
        ADD HL,DE
        ADD IX,BC
        LD A,H
        EXX
        RLCA
        SBC A,A
        AND 7
        LD C,A
        LD A,IXH
        RLCA
        SBC A,A
        AND 7
        ADD A,C
        ADD A,A
        ADD A,A
        OR 1
        LD B,35
        LD (SCRATCH),A
        REPT 11            ; 57 T: 195 T + 205 T pattern line = 400
        NOP
        ENDR
        JP BLANK_WORK_PAT

BLANK_WORK_PAT:
        OUT (06H),A
        EX AF,AF'
        LD A,(DUR)
        DEC A
        LD (DUR),A
        JR Z,PAT_NEXT
        AND 0FFH
        REPT 30            ; 127 T: same 146 T as the PAT_NEXT path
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
        INC L
        LD D,(HL)
        INC L
        LD A,(HL)
        LD (DUR),A
        PUSH DE
        EXX
        POP BC
        EXX
        JR PAT_JOIN

SCRATCH:
        DB 0
DUR:
        DB 0
PAT_I:
        DB 0
STAR_P:
        DW 0
FRAMES:
        DB 0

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
FEED:
        DS 8
        ASSERT $ <= 6100H, "PATTERN and FEED overlap STARS"
        DS 6100H-$
STARS:
        ; {{STARS}}
        ASSERT $ <= 6200H, "STARS overlaps FEEDTAB"
        DS 6200H-$
FEEDTAB:
        ; {{FEED}}
BANNER:
        ; {{BANNER}}
        ASSERT $ <= 7E00H, "intro collides with the stack at 7E00H"
        ASSERT BANNER-FEEDTAB = 256, "the feed table is indexed by the 8-bit frame counter"
        ASSERT $-BANNER = 5760, "banner must be 90 lines of 64 bytes"
