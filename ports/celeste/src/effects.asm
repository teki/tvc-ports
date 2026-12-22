; Snow ("particles") and clouds.
;
; Snow entry: 0 x low, 1 speed low, 2 x high, 3 speed high, 4 phase, 5 phase
; step (bits 0-4), white (bit 6), large (bit 7), 6 y low, 7 y high. Large
; flakes are aligned to whole bytes.
;
; Every byte a flake touches is a cell: its address in the composed picture
; and on the screen. SNCUR lists the cells of the last composed picture and
; SNOLD the ones before it.

SNOWINIT:
        LD IY,SNOW
        LD B,NSNOW
.next:  CALL RND
        AND 7FH
        ADD A,32
        LD (IY+2),A
        CALL RND
        AND 7FH
        ADD A,32
        LD (IY+7),A
        CALL RND                ; speed 0.25-5.25
        LD L,A
        LD H,0
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,DE
        LD DE,64
        ADD HL,DE
        LD (IY+1),L
        LD (IY+3),H
        ADD HL,HL               ; phase step: min(0.05, speed/32)
        ADD HL,HL
        ADD HL,HL
        LD A,H
        CP 13
        JR C,.slow
        LD A,13
.slow:  LD C,A
        CALL RND
        LD (IY+4),A
        CALL RND
        AND 40H
        OR C
        LD C,A
        CALL RND
        CP 51                   ; one in five is large
        JR NC,.small
        SET 7,C
.small: LD (IY+5),C
        LD DE,8
        ADD IY,DE
        DJNZ .next
        LD A,SNLIST1>>8
        LD (SNCUR),A
        LD A,SNLIST2>>8
        LD (SNOLD),A
SNOWFORGET:
        XOR A
        LD (SNCNT),A
        LD (SNOCNT),A
        RET

; Restore the bytes under the flakes and start a new list.
SNOWERASE:
        LD HL,(SNCUR)           ; L = page, H = count
        LD A,H
        LD DE,(SNOLD)
        LD (SNOLD),HL
        LD D,0
        LD (SNCUR),DE
        OR A
        RET Z
        LD B,A
        LD H,L
        ADD A,A
        ADD A,A
        NEG
        LD L,A
.next:  INC L
        INC L
        LD E,(HL)
        INC L
        LD D,(HL)
        INC L
        RES 5,D
        LD A,(DE)
        SET 5,D
        LD (DE),A
        DJNZ .next
        RET

; Push the address of the byte at HL and its address on the screen.
        MACRO CELL
        PUSH HL
        LD A,L
        ADD A,A
        LD E,A
        LD A,H
        ADC A,A
        SUB 40H
        LD D,A
        LD A,E
        AND 80H
        LD E,A
        LD A,L
        AND 3FH
        OR E
        LD E,A
        PUSH DE
        ENDM

SNOWDRAW:
        LD (SNSP),SP
        LD A,(SNCUR)            ; push the cells; an interrupt only uses the
        LD H,A                  ; free space below them
        LD L,0
        INC H
        LD SP,HL
        LD HL,SNOW
        LD A,NSNOW
.next:  LD (SNLEFT),A
        LD A,(HL)               ; x += speed
        INC L
        ADD A,(HL)
        DEC L
        LD (HL),A
        INC L
        INC L
        LD A,(HL)
        INC L
        ADC A,(HL)
        DEC L
        LD (HL),A
        CP 164
        JP NC,.wrap
        LD B,A
        INC L
        INC L
        LD E,(HL)               ; phase
        INC L
        LD A,(HL)
        LD C,A
        AND 1FH
        ADD A,E
        DEC L
        LD (HL),A
        INC L
        INC L
        LD D,SINLO>>8           ; y += sin(phase)
        LD A,(DE)
        ADD A,(HL)
        LD (HL),A
        INC L
        INC D
        LD A,(DE)
        ADC A,(HL)
        LD (HL),A
        INC L
        SUB 32
        CP 128
        JP NC,.skip
        LD E,A
        LD A,B                  ; CURTSNOW changes these numbers
.left:  SUB 32
.width: CP 128
        JP NC,.skip
.add:   ADD A,0
        LD (SNPTR),HL
        SRL A
        LD D,A                  ; byte column
        SBC A,A
        XOR 55H
        LD B,A                  ; bits to keep
        LD A,E
        RRCA
        RRCA
        LD L,A
        AND 3FH
        OR 0E0H
        LD H,A
        LD A,L
        AND 0C0H
        OR D
        LD L,A
        LD A,3FH                ; light grey or white
        BIT 6,C
        JR Z,.grey
        LD A,0FFH
.grey:  BIT 7,C
        JR NZ,.large
        LD C,A
        LD A,(HL)
        XOR C
        AND B
        XOR C
        LD (HL),A
        CELL
        LD HL,(SNPTR)
        JP .skip
.large: LD (HL),A
        LD C,A
        CELL
        LD A,L
        ADD A,64
        LD L,A
        JR NC,.same
        INC H
        JR Z,.bottom            ; below the last row
.same:  LD (HL),C
        CELL
.bottom: LD HL,(SNPTR)
.skip:  LD A,(SNLEFT)
        DEC A
        JP NZ,.next
        LD HL,0
        ADD HL,SP
        LD SP,(SNSP)
        XOR A
        SUB L
        RRCA
        RRCA
        LD (SNCNT),A
        RET
.wrap:  LD (HL),28              ; back to x = -4
        LD A,L
        ADD A,5
        LD L,A
        CALL RND
        AND 7FH
        ADD A,32
        LD (HL),A
        INC L
        JP .skip

SNOWBLIT:
        LD HL,(SNOLD)
        CALL .list
        LD HL,(SNCUR)
.list:  LD A,H
        OR A
        RET Z
        LD IXL,A
        LD H,L
        ADD A,A
        ADD A,A
        NEG
        LD L,A
.next:  LD C,(HL)
        INC L
        LD B,(HL)
        INC L
        LD E,(HL)
        INC L
        LD D,(HL)
        INC L
        LD A,(DE)
        LD (BC),A
        SET 6,C
        LD (BC),A
        DEC IXL
        JP NZ,.next
        RET

; Remember the original speeds of snow and clouds.
SAVESPEED:
        LD IX,SNOW
        LD HL,SNBASE
        LD DE,8
        LD B,NSNOW
.snow:  LD A,(IX+1)
        LD (HL),A
        INC HL
        LD A,(IX+3)
        LD (HL),A
        INC HL
        LD A,(IX+5)
        LD (HL),A
        INC HL
        ADD IX,DE
        DJNZ .snow
        LD IX,CLOUDS
        LD HL,CLDBASE
        LD E,9
        LD B,NCLOUD
.cloud: LD A,(IX+2)
        LD (HL),A
        INC HL
        LD A,(IX+3)
        LD (HL),A
        INC HL
        ADD IX,DE
        DJNZ .cloud
        RET

; Snow and clouds move once a picture. At the original speed they go 1.2
; times as far; they never take the extra step.
SETSPEED:
        LD IX,SNOW
        LD IY,SNBASE
        LD B,NSNOW
.snow:  LD L,(IY+0)
        LD H,(IY+1)
        LD C,(IY+2)
        LD A,(SPD30)
        OR A
        JR Z,.s1
        CALL FASTER
        LD A,C                  ; the phase step too, by a quarter
        AND 1FH
        RRCA
        RRCA
        AND 07H
        ADD A,C
        LD C,A
.s1:    LD (IX+1),L
        LD (IX+3),H
        LD (IX+5),C
        LD DE,8
        ADD IX,DE
        LD E,3
        ADD IY,DE
        DJNZ .snow
        LD IX,CLOUDS
        LD IY,CLDBASE
        LD B,NCLOUD
.cloud: LD L,(IY+0)
        LD H,(IY+1)
        LD A,(SPD30)
        OR A
        CALL NZ,FASTER
        LD (IX+2),L
        LD (IX+3),H
        LD DE,9
        ADD IX,DE
        LD E,2
        ADD IY,DE
        DJNZ .cloud
        RET

; HL = HL * 1.203
FASTER: LD D,H
        LD E,L
        REPT 3
        SRL D
        RR E
        ENDR
        ADD HL,DE               ; + 1/8
        SRL D
        RR E
        ADD HL,DE               ; + 1/16
        SRL D
        RR E
        SRL D
        RR E
        ADD HL,DE               ; + 1/64
        RET

; Clouds move right only, so each update adds bytes at the right edge and
; removes bytes at the left edge. Rows and heights are even: the coverage
; count at 7000H has one byte for each byte column and pair of rows.
;
; This runs before the objects are erased. A byte that is the same in the
; background and the composed picture has no object on it and goes straight to
; the screen; the others follow when their object is erased and copied.
;
; Entry: 0 x + 64, 2 speed, 4 width, 5 row, 6 height, 7 first and 8 last
; byte column on the screen (exclusive).

CLOUDINIT:
        LD IY,CLOUDS
        LD B,NCLOUD
.next:  PUSH BC
        CALL RND
        AND 7FH
        ADD A,64
        LD (IY+1),A
        CALL RND                ; speed 1-5
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        INC H
        LD (IY+2),L
        LD (IY+3),H
        CALL RND                ; width 32-63
        AND 1FH
        ADD A,32
        LD (IY+4),A
        NEG                     ; height 5 + (64-w)*3/16
        ADD A,64
        LD C,A
        ADD A,A
        ADD A,C
        RRCA
        RRCA
        RRCA
        RRCA
        AND 0FH
        ADD A,6
        AND 0FEH
        LD (IY+6),A
        CALL RND
        AND 7EH
        LD (IY+5),A
        CALL CLOUDEDGES
        LD (IY+7),B
        LD (IY+8),C
        LD DE,9
        ADD IY,DE
        POP BC
        DJNZ .next
        RET

; B, C = first and last byte column of the cloud at IY
CLOUDEDGES:
        LD A,(IY+1)
        LD C,A
        SRL A
        SUB 32
        JR NC,.b
        XOR A
.b:     CP 65
        JR C,.b2
        LD A,64
.b2:    LD B,A
        LD A,C
        ADD A,(IY+4)
        RRA
        SUB 31
        JR NC,.c
        XOR A
.c:     CP 65
        JR C,.c2
        LD A,64
.c2:    LD C,A
        RET

; Add every cloud to a freshly drawn room.
CLOUDFULL:
        CALL OBJPTR
        LD DE,NPLATAT
        ADD HL,DE
        LD A,(HL)               ; number of platforms
        CP CROWDED
        LD A,NCLOUD
        JR C,.count
        LD A,NCROWD
.count: LD (NCLOUDS),A
        LD B,A
        LD IY,CLOUDS
.next:  PUSH BC
        LD B,(IY+7)
        LD A,(IY+8)
        SUB B
        JR Z,.skip
        LD D,A
        CALL CLOUDADD
.skip:  LD DE,9
        ADD IY,DE
        POP BC
        DJNZ .next
        RET

CLOUDUPD:
        LD A,(NCLOUDS)          ; clouds give way when there is much to draw
        SUB NCLOUD
        LD B,A                  ; 0 = not crowded
        LD A,(NBAL)
        CP MANYBAL
        JR NC,.busy
        LD A,(PUFFS)
        CP BUSY
        LD A,B
        JR C,.calm
.busy:  LD A,B
        OR A
        RET NZ                  ; crowded and smoke: the clouds wait
        INC A
.calm:  LD (CLDHALF),A
        LD IY,CLOUDS
        LD A,(NCLOUDS)
        LD B,A
.next:  PUSH BC
        LD L,(IY+0)
        LD H,(IY+1)
        LD E,(IY+2)
        LD D,(IY+3)
        LD A,(CLDHALF)          ; move in every second update, twice as far
        OR A
        JR Z,.all
        LD A,(TICKS)
        XOR B
        RRCA
        JP C,.stay
        ADD HL,DE
.all:   ADD HL,DE
        LD (IY+0),L
        LD (IY+1),H
        CALL CLOUDEDGES
        LD A,(IY+8)             ; removed: old left to min(new left, old right)
        CP B
        JR C,.r1
        LD A,B
.r1:    SUB (IY+7)
        JR Z,.norem
        PUSH BC
        LD D,A
        LD B,(IY+7)
        CALL CLOUDREM
        POP BC
.norem: LD A,(IY+8)             ; added: max(old right, new left) to new right
        LD (IY+7),B
        LD (IY+8),C
        CP B
        JR NC,.a1
        LD A,B
.a1:    LD B,A
        LD A,C
        SUB B
        JR Z,.noadd
        LD D,A
        CALL CLOUDADD
.noadd: LD A,(IY+1)
        CP 193
        JR C,.stay
        LD A,64                 ; start again left of the room
        SUB (IY+4)
        LD (IY+1),A
        XOR A
        LD (IY+7),A
        LD (IY+8),A
        CALL RND
        CP 240
        JR C,.y
        SUB 120
.y:     SRL A
        AND 7EH
        LD (IY+5),A
.stay:  LD DE,9
        ADD IY,DE
        POP BC
        DJNZ .next
        RET

; Add or remove coverage for byte column B, width D of the cloud at IY.
CLOUDADD:
        CALL STRIP
.row:   LD A,IXH
        LD IXL,A
.col:   LD A,(DE)
        INC A
        LD (DE),A
        DEC A
        CALL Z,CLOUDBYTE
        INC HL
        INC DE
        DEC IXL
        JR NZ,.col
        LD A,L                  ; next pair of rows
.hl:    ADD A,0
        LD L,A
        JR NC,.cnt
        INC H
.cnt:   LD A,E
.de:    ADD A,0
        LD E,A
        JR NC,.same
        INC D
.same:        DEC IYL
        JR NZ,.row
        POP IY
        RET

CLOUDREM:
        CALL STRIP
        INC B                   ; UNCLT
.row:   LD A,IXH
        LD IXL,A
.col:   LD A,(DE)
        DEC A
        LD (DE),A
        CALL Z,CLOUDBYTE
        INC HL
        INC DE
        DEC IXL
        JR NZ,.col
        LD A,L                  ; next pair of rows
.hl:    ADD A,0
        LD L,A
        JR NC,.cnt
        INC H
.cnt:   LD A,E
.de:    ADD A,0
        LD E,A
        JR NC,.same
        INC D
.same:        DEC IYL
        JR NZ,.row
        POP IY
        RET

; Change the background bytes at HL and HL+64 through table B.
        MACRO CLOUDROW flip
        LD C,(HL)
        LD A,(BC)
        CP C
        JR Z,.same              ; nothing empty in this byte
        LD (HL),A
        SET 5,H
        LD A,C
        CP (HL)
        JR NZ,.covered
        LD A,(BC)
        LD (HL),A
        LD (DE),A
        flip 6,E
        LD (DE),A
.covered:
        RES 5,H
.same:
        ENDM

CLOUDBYTE:
        PUSH DE
        LD A,L                  ; DE = 8000H + row*128 + column
        ADD A,A
        LD A,H
        ADC A,A
        LD D,A
        LD A,L
        AND 3FH
        LD E,A
        CLOUDROW SET
        SET 6,L
        LD A,E
        OR 0C0H
        LD E,A
        CLOUDROW RES
        RES 6,L
        POP DE
        RET

; Leaves IY on the stack; returns HL = background, DE = coverage,
; IXH = width, IYL = row pairs, B = CLOUDT page.
STRIP:  LD C,(IY+5)
        LD A,C
        ADD A,(IY+6)
        LD E,(IY+6)
        SUB 128
        JR C,.fits
        LD E,A
        LD A,(IY+6)
        SUB E
        LD E,A
.fits:  LD A,D
        LD IXH,A
        LD A,64
        SUB D
        LD (CLOUDADD.de+1),A
        LD (CLOUDREM.de+1),A
        ADD A,64
        LD (CLOUDADD.hl+1),A
        LD (CLOUDREM.hl+1),A
        POP HL
        PUSH IY
        PUSH HL
        LD A,E
        SRL A
        LD IYL,A
        LD A,C                  ; DE = 7000H + row/2*64 + column
        RRCA
        RRCA
        RRCA
        LD E,A
        AND 1FH
        OR 70H
        LD D,A
        LD A,E
        AND 0C0H
        OR B
        LD E,A
        SHADOWADDR
        RES 5,H
        LD B,CLOUDT>>8
        RET
