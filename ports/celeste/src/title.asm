; Room titles with the time, and the dark sides at the summit.

BOXCOL  EQU 12                  ; rectfill(24,58,104,70,0)
BOXROW  EQU 58
BOXW    EQU 41
BOXH    EQU 13
TIMCOL  EQU 2                   ; "draw_time(4,4)"
TIMROW  EQU 4
TIMW    EQU 17
TIMH    EQU 7

; "room_title.draw". The boxes are prepared once, kept in U2 at TITLEBUF, and
; copied over every composed picture by TITLEDRAW.
ROOMTITLE:
        LD HL,RTT
        LD A,(HL)
        OR A
        RET Z
        DEC (HL)
        LD A,(HL)
        JP Z,TITLEDIRTY         ; gone
        CP 30
        JR Z,.make
        RET NC
        LD A,(SECS)             ; the time goes on
        LD HL,RTSEC
        CP (HL)
        RET Z
.make:  LD A,(SECS)
        LD (RTSEC),A
        LD HL,0E000H+BOXROW*64+BOXCOL
        LD BC,BOXW*256+BOXH
        CALL BLACKBOX
        LD HL,0E000H+TIMROW*64+TIMCOL
        LD BC,TIMW*256+TIMH
        CALL BLACKBOX
        LD A,20H                ; print into the composed picture
        LD (PLOTP),A
        LD A,0FFH
        LD (TCOL),A
        LD DE,5*256+5
        CALL PRINTTIME
        LD A,(ROOM)
        LD HL,OLDSITE
        LD DE,48*256+62
        CP 11
        JR Z,.name
        LD HL,SUMMIT
        LD D,52
        CP NROOMS-1
        JR Z,.name
        LD B,A                  ; (room + 1) * 100
        INC B
        LD HL,0
        LD DE,100
.mul:   ADD HL,DE
        DJNZ .mul
        LD DE,52*256+62
        CP 9
        JR NC,.wide
        LD D,54
.wide:  CALL PRINTN
        LD HL,METRES
.name:  LD A,(HL)
        INC HL
        OR A
        JR Z,.ready
        PUSH HL
        CALL PRINTC
        POP HL
        JR .name
.ready: XOR A
        LD (PLOTP),A
        LD A,MAPU2              ; keep a copy
        OUT (02H),A
        LD DE,TITLEBUF
        LD HL,0E000H+BOXROW*64+BOXCOL
        LD A,BOXH
.r1:    LD BC,BOXW
        LDIR
        LD BC,64-BOXW
        ADD HL,BC
        DEC A
        JR NZ,.r1
        LD HL,0E000H+TIMROW*64+TIMCOL
        LD A,TIMH
.r2:    LD BC,TIMW
        LDIR
        LD BC,64-TIMW
        ADD HL,BC
        DEC A
        JR NZ,.r2
        LD A,MAPVID
        OUT (02H),A
; The boxes' areas change: copy and blit them. Platforms in them have to be
; drawn again.
TITLEDIRTY:
        LD BC,BOXCOL*256+BOXROW
        LD DE,32*256+BOXH
        CALL ADDDIRTY
        LD BC,(BOXCOL+32)*256+BOXROW
        LD DE,(BOXW-32)*256+BOXH
        CALL ADDDIRTY
        LD BC,TIMCOL*256+TIMROW
        LD DE,TIMW*256+TIMH
        CALL ADDDIRTY
        LD HL,PLATS+3
        LD DE,4
        LD B,10
.still: RES 6,(HL)
        ADD HL,DE
        DJNZ .still
        RET
; Black, B bytes wide and C rows high at HL
BLACKBOX:
        LD DE,64
.row:   PUSH HL
        PUSH BC
.byte:  LD (HL),BLACK2
        INC L
        DJNZ .byte
        POP BC
        POP HL
        ADD HL,DE
        DEC C
        JR NZ,.row
        RET
OLDSITE: DB 4FH,4CH,44H,20H,53H,49H,54H,45H,0   ; OLD SITE
SUMMIT: DB 53H,55H,4DH,4DH,49H,54H,0            ; SUMMIT
METRES: DB 20H,4DH,0                            ; M

; A new title for the room. One that is still on the screen goes first.
NEWTITLE:
        LD A,(RTT)
        DEC A
        CP 30
        CALL C,TITLEDIRTY
        LD A,36                 ; it appears after five pictures
        LD (RTT),A
        RET

; Put the boxes over the composed picture.
TITLEDRAW:
        LD A,(RTT)
        DEC A
        CP 30
        RET NC
        LD A,MAPU2
        OUT (02H),A
        LD HL,TITLEBUF
        LD DE,0E000H+BOXROW*64+BOXCOL
        LD A,BOXH
.r1:    REPT BOXW
        LDI
        ENDR
        EX DE,HL
        LD BC,64-BOXW
        ADD HL,BC
        EX DE,HL
        DEC A
        JR NZ,.r1
        LD DE,0E000H+TIMROW*64+TIMCOL
        LD A,TIMH
.r2:    REPT TIMW
        LDI
        ENDR
        EX DE,HL
        LD BC,64-TIMW
        ADD HL,BC
        EX DE,HL
        DEC A
        JR NZ,.r2
        LD A,MAPVID
        OUT (02H),A
        RET

; The end of "_draw": near the middle of the summit the sides go dark. They
; are black columns in the background, CURT bytes wide; one is added or
; removed on each side in a step.
CURTAIN:
        LD A,(ROOM)
        CP NROOMS-1
        RET NZ
        LD C,0
        LD A,(PST)
        DEC A
        JR NZ,.want
        LD A,(PX)               ; min(24, 40 - abs(p.x + 4 - 64))
        SUB 92
        JR NC,.abs
        NEG
.abs:   LD B,A
        LD A,40
        SUB B
        JR C,.want
        CP 25
        JR C,.near
        LD A,24
.near:  INC A
        SRL A
        LD C,A
.want:  LD HL,CURT
        LD A,(HL)
        CP C
        RET Z
        JR NC,.open
        INC (HL)
        LD B,A
        CALL COLDARK
        LD A,63
        SUB B
        LD B,A
        CALL COLDARK
        JR CURTSNOW
.open:  DEC (HL)
        DEC A
        LD B,A
        PUSH BC
        CALL COLLIGHT
        POP BC
        LD A,63
        SUB B
        LD B,A
        CALL COLLIGHT
; Keep the snow out of the dark columns.
CURTSNOW:
        LD A,(CURT)
        ADD A,A
        LD C,A
        LD (SNOWDRAW.add+1),A
        ADD A,32
        LD (SNOWDRAW.left+1),A
        LD A,128
        SUB C
        SUB C
        LD (SNOWDRAW.width+1),A
        RET
; Byte column B goes black. Keeps B.
COLDARK:
        LD L,B
        LD H,0C0H
        LD DE,64
        LD C,128
.row:   LD (HL),BLACK2
        ADD HL,DE
        DEC C
        JR NZ,.row
        JR COLDIRTY
; Byte column B gets its tiles and clouds back.
COLLIGHT:
        LD E,B                  ; DE = background
        LD D,0C0H
        LD IXL,B                ; IX = coverage
        LD IXH,70H
        LD A,B
        AND 3
        LD (.sub+1),A
        LD A,B
        PUSH BC
        RRCA
        RRCA
        AND 0FH
        LD L,A
        LD H,MAPBUF>>8
        LD A,MAPU2
        OUT (02H),A
        LD B,16
.tile:  PUSH BC
        PUSH HL
        LD C,(HL)
        LD B,0
        LD HL,TILEIDX
        ADD HL,BC
        LD A,(HL)
        LD HL,BLANK
        OR A
        JR Z,.sub
        DEC A
        LD L,A
        LD H,B
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD BC,TILES
        ADD HL,BC
.sub:   LD BC,0
        ADD HL,BC
        LD B,8
.row2:  PUSH BC
        LD A,(IX+0)
        OR A
        LD A,(HL)
        JR Z,.clear
        LD C,A
        LD B,CLOUDT>>8
        LD A,(BC)
.clear: LD (DE),A
        INC HL
        INC HL
        INC HL
        INC HL
        LD A,E
        ADD A,64
        LD E,A
        JR NC,.same
        INC D
.same:  POP BC
        BIT 0,B
        JR Z,.next
        PUSH BC
        LD BC,64
        ADD IX,BC
        POP BC
.next:  DJNZ .row2
        POP HL
        LD BC,16
        ADD HL,BC
        POP BC
        DJNZ .tile
        LD A,MAPVID
        OUT (02H),A
        POP BC
COLDIRTY:
        PUSH BC
        LD C,0
        LD DE,1*256+128
        CALL ADDDIRTY
        POP BC
        RET
