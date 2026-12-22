; Slots, sprite drawing, and copies between the three pictures.
;
; A slot holds the rectangle its object covered on the screen (offsets 0-3:
; left, top, right, bottom in bytes and rows, right and bottom exclusive) and
; the one it covers in the composed picture (offsets 4-7). Right = 0 means
; empty.

; HL = E000H picture address of byte column B, row C. Uses A.
        MACRO SHADOWADDR
        LD A,C
        RRCA
        RRCA
        LD L,A
        AND 3FH
        OR 0E0H
        LD H,A
        LD A,L
        AND 0C0H
        OR B
        LD L,A
        ENDM

; NZ = the slot at IY is a platform that keeps its picture in this update
STILL:  LD A,IYL
        SUB S_PF&0FFH
        CP 80
        JR NC,.no
        RRCA                    ; eight bytes a slot, four a platform
        ADD A,(PLATS+3)&0FFH
        LD L,A
        LD H,PLATS>>8
        BIT 6,(HL)
        RET
.no:    XOR A
        RET

; B = slots to look at. The last ones are only used after a death or when the
; fake wall breaks.
SLOTCOUNT:
        LD B,NSLOT
        LD A,(DELAYR)
        LD C,A
        LD A,(FWGONE)
        OR C
        LD C,A
        LD A,(S_DP+2)           ; the last particles still have to go
        OR C
        RET NZ
        LD B,NSLOT-9
        RET

; Restore everything drawn in the last update from the background.
ERASEALL:
        LD IY,SLOTS
        CALL SLOTCOUNT
.slot:  LD A,(IY+2)
        OR A
        JR Z,.skip
        CALL STILL
        JR NZ,.skip
        LD A,(IY+2)
        PUSH BC
        LD B,(IY+0)
        LD C,(IY+1)
        SUB B
        LD D,A
        LD A,(IY+3)
        SUB C
        LD E,A
        CALL COPYRECT
        POP BC
        LD A,0FFH
        LD (IY+4),A
        LD (IY+5),A
        INC A
        LD (IY+6),A
        LD (IY+7),A
.skip:  LD DE,8                 ; empty before: both rectangles are empty
        ADD IY,DE
        DJNZ .slot
        JP SNOWERASE

; Copy everything that changed to the screen.
BLITALL:
        LD IY,SLOTS
        CALL SLOTCOUNT
.slot:  LD A,(IY+2)
        OR (IY+6)
        JP Z,.empty
        PUSH BC
        LD B,(IY+4)
        LD C,(IY+5)
        LD D,(IY+6)
        LD E,(IY+7)
        LD A,(IY+2)
        OR A
        JR Z,.cur               ; not on the screen yet
        LD A,D
        OR A
        JR NZ,.both
        LD B,(IY+0)             ; gone
        LD C,(IY+1)
        LD D,(IY+2)
        LD E,(IY+3)
        JR .blit
.both:  CALL STILL
        JP NZ,.next
.moved: LD A,(IY+0)
        CP B
        JR NC,.b1
        LD B,A
.b1:    LD A,(IY+1)
        CP C
        JR NC,.b2
        LD C,A
.b2:    LD A,(IY+2)
        CP D
        JR C,.b3
        LD D,A
.b3:    LD A,(IY+3)
        CP E
        JR C,.blit
        LD E,A
        JR .blit
.cur:   LD A,D
        OR A
        JR Z,.next
.blit:  LD A,D
        SUB B
        LD D,A
        LD A,E
        SUB C
        LD E,A
        CALL BLITRECT
        LD A,(IY+4)
        LD (IY+0),A
        LD A,(IY+5)
        LD (IY+1),A
        LD A,(IY+6)
        LD (IY+2),A
        LD A,(IY+7)
        LD (IY+3),A
.next:  POP BC
.empty: LD DE,8
        ADD IY,DE
        DEC B
        JP NZ,.slot
        CALL SNOWBLIT
        XOR A
        LD (PENDING),A
        RET

; Background to composed picture. B, C = column, row; D, E = width (1-32
; bytes), height.
COPYRECT:
        PUSH IY
        LD A,E
        LD IYL,A
        LD A,64
        SUB D
        LD (.gap+1),A
        LD A,D
        ADD A,A
        NEG
        ADD A,.end&0FFH
        LD IXL,A
        LD A,.end>>8
        ADC A,0FFH
        LD IXH,A
        SHADOWADDR
        RES 5,H
.row:   LD D,H
        LD E,L
        SET 5,D
        JP (IX)
        REPT 32
        LDI
        ENDR
.end:
.gap:   LD BC,0
        ADD HL,BC
        DEC IYL
        JP NZ,.row
        POP IY
        RET

; Composed picture to the screen, each row on two lines. B, C = column, row;
; D, E = width in bytes, height.
BLITRECT:
        LD A,D
        CP 17
        JR C,.fits
        PUSH BC
        PUSH DE
        LD D,16
        CALL .fits
        POP DE
        POP BC
        LD A,B
        ADD A,16
        LD B,A
        LD A,D
        SUB 16
        LD D,A
        JR BLITRECT
.fits:  PUSH IY
        LD A,E
        LD IYL,A
        LD L,D
        LD H,0
        ADD HL,HL
        LD DE,BLITTAB-2
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        PUSH DE                 ; the loop to run
        LD A,C                  ; DE = 8000H + row*128 + column
        SRL A
        LD D,A
        SET 7,D
        LD A,0
        RRA
        OR B
        LD E,A
        SHADOWADDR
        POP IX
        CALL .run
        POP IY
        RET
.run:   JP (IX)

; Draw a sprite into the composed picture, clipped to the room.
; HL = pointer-table entry, B, C = biased x, y in pixels, IY = slot.
DRAW:   BIT 0,B
        JR Z,.even
        INC HL
        INC HL
.even:  LD E,(HL)
        INC HL
        LD D,(HL)
        LD A,B
        SRL A
        SUB 16
        LD H,A
        LD A,(DE)
        INC DE
        ADD A,H
        LD B,A                  ; signed byte column
        LD A,(DE)
        INC DE
        ADD A,C
        LD C,A                  ; row + 32
        LD A,(DE)
        INC DE
        LD H,A                  ; width
        LD IXH,A
        LD A,(DE)
        INC DE
        LD L,A                  ; height
        LD IXL,A
        LD A,(DE)               ; compiled code or 0
        LD (.code+1),A
        INC DE
        LD A,(DE)
        LD (.code+2),A
        INC DE
        LD A,C
        SUB 32
        JR NC,.top
        NEG                     ; rows above the room
        CP L
        RET NC
        LD C,A
        LD A,L
        SUB C
        LD L,A
        LD A,E
.above: ADD A,H
        JR NC,.a1
        INC D
.a1:    DEC C
        JR NZ,.above
        LD E,A
        XOR A
.top:   LD C,A
        CP 128
        RET NC
        ADD A,L
        SUB 129
        JR C,.bot
        INC A
        NEG
        ADD A,L
        LD L,A
.bot:   LD A,B
        OR A
        JP P,.left
        NEG
        CP H
        RET NC
        LD B,A
        ADD A,E
        LD E,A
        JR NC,.l1
        INC D
.l1:    LD A,H
        SUB B
        LD H,A
        LD B,0
.left:  LD A,B
        CP 64
        RET NC
        ADD A,H
        SUB 65
        JR C,.right
        INC A
        NEG
        ADD A,H
        LD H,A
.right: LD A,IXH
        SUB H
        LD (.gap+1),A
        LD A,B                  ; grow the slot's rectangle
        CP (IY+4)
        JR NC,.g1
        LD (IY+4),A
.g1:    ADD A,H
        CP (IY+6)
        JR C,.g2
        LD (IY+6),A
.g2:    LD A,C
        CP (IY+5)
        JR NC,.g3
        LD (IY+5),A
.g3:    ADD A,L
        CP (IY+7)
        JR C,.g4
        LD (IY+7),A
.g4:    LD A,(.code+2)
        OR A
        JR Z,.mask
        LD A,IXH                ; whole sprite visible: run its code
        CP H
        JR NZ,.mask
        LD A,IXL
        CP L
        JR NZ,.mask
        SHADOWADDR
.code:  JP 0
.mask:  PUSH IY
        LD A,L
        LD IYL,A
        LD A,64
        SUB H
        LD (.next+1),A
        LD A,H
        ADD A,A
        ADD A,A
        ADD A,A
        NEG
        ADD A,.end&0FFH
        LD IXL,A
        LD A,.end>>8
        ADC A,0FFH
        LD IXH,A
        SHADOWADDR
        LD B,MASKT>>8
        JP (IX)
        REPT 10
        LD A,(DE)
        INC DE
        LD C,A
        LD A,(BC)
        AND (HL)
        OR C
        LD (HL),A
        INC HL
        ENDR
.end:
.gap:   LD A,0
        ADD A,E
        LD E,A
        JR NC,.next
        INC D
.next:  LD A,0
        ADD A,L
        LD L,A
        JR NC,.n1
        INC H
.n1:    DEC IYL
        JP Z,.done
        JP (IX)
.done:  POP IY
        RET
