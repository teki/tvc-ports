; Keys, chests, the memorial, the big chest with the orb, and the flag.
;
; A room has at most one of each, so they live in variables. Updates that the
; original makes in its "draw" functions are in ITEMSHOW: it does not run
; while the game is frozen.

HASH    EQU 23H                 ; characters
ZERO    EQU 30H
COLON   EQU 3AH
LETTERX EQU 58H

; Carry = the player overlaps the 8 x 8 pixels at B, C. "check(player,0,0)"
; HITROWS takes one more than the last fitting row distance in E.
HIT8:   LD E,12
HITROWS:
        LD A,(PST)
        DEC A
        JR NZ,.no
        LD A,(PX)
        ADD A,6
        SUB B
        CP 13
        RET NC
        LD A,(PY)
        ADD A,7
        SUB C
        CP E
        RET
.no:    OR A
        RET

; "_update": game time, which stops at the summit
COUNTTIME:
        LD HL,FRM30
        INC (HL)
        LD A,(HL)
        CP 30
        RET C
        LD (HL),0
        LD A,(ROOM)
        CP NROOMS-1
        RET NC
        LD HL,SECS
        INC (HL)
        LD A,(HL)
        CP 60
        RET C
        LD (HL),0
        LD HL,(MINS)
        INC HL
        LD (MINS),HL
        RET

; Back to the state after "load_room". HL = the item part of the object list.
ITEMRESET:
        LD DE,FKIND
        LD BC,8
        LDIR
        PUSH HL
        LD A,(PAUSE)
        OR A
        JR Z,.border
        XOR A
        OUT (00H),A
.border:
        LD HL,HASKEY
        LD B,LUT+1-HASKEY
.clear: LD (HL),0
        INC HL
        DJNZ .clear
        LD HL,GOTFR             ; "if_not_fruit"
        LD A,(ROOM)
        ADD A,L
        LD L,A
        LD A,(HL)
        OR A
        JR NZ,.got
        LD A,(KX)
        LD (KST),A
        LD A,(CX0)
        LD (CST),A
        LD (CX),A
        LD A,20
        LD (CHT),A
.got:   POP HL
        RET

ITEMUPD:
        LD A,(CX0)              ; in the order of the object list
        LD HL,KX
        CP (HL)
        JR C,.chest
        CALL KEYUPD
        CALL CHESTUPD
        JR ORBUPD
.chest: CALL CHESTUPD
        CALL KEYUPD
; "obj.move" of the orb
ORBUPD: LD A,(ORBON)
        OR A
        RET Z
        LD HL,(ORBY)
        LD DE,(ORBV)
        ADD HL,DE
        LD (ORBY),HL
        RET

; "key.update"
KEYUPD: LD A,(KST)
        OR A
        RET Z
        LD A,(FRM30)            ; 9.5 + sin(frames/30), rounded down
        LD C,0
        SUB 3
        CP 10
        JR C,.set
        INC C
        SUB 15
        CP 10
        JR NC,.set
        INC C
.set:   LD HL,KSPR
        LD A,(HL)
        LD (HL),C
        CP C
        JR Z,.same
        LD A,C
        CP 2
        JR NZ,.same
        LD HL,KFLIP
        LD A,(HL)
        XOR 1
        LD (HL),A
.same:  LD A,(KX)
        LD B,A
        LD A,(KY)
        LD C,A
        CALL HIT8
        RET NC
        XOR A
        LD (KST),A
        INC A
        LD (HASKEY),A
        SFX SFX23
        LD A,10
        LD (SFXT),A
        RET

; "chest.update"
CHESTUPD:
        LD A,(CST)
        OR A
        RET Z
        LD A,(HASKEY)
        OR A
        RET Z
        CALL RND                ; x = start - 1 + rnd(3)
        LD C,0
        CP 86
        JR C,.x
        INC C
        CP 171
        JR C,.x
        INC C
.x:     LD A,(CX0)
        DEC A
        ADD A,C
        LD (CX),A
        LD HL,CHT
        DEC (HL)
        RET NZ
        LD (FX),A
        LD A,20
        LD (SFXT),A
        SFX SFX16
        LD A,(CY)
        SUB 4
        LD (FY),A
        LD (FSTART),A
        LD HL,0
        LD (FPHASE),HL
        XOR A
        LD (CST),A
        LD A,3
        LD (FST),A
        RET

; "lifeup.update"
LIFEUPD:
        LD HL,LUT
        LD A,(HL)
        OR A
        RET Z
        DEC (HL)
        RET

ITEMSHOW:
        LD A,(SPT)
        CP 96
        JR Z,BIGSHOW
        CP 86
        JP Z,MSGSHOW
        CP 118
        JP Z,FLAGSHOW
        RET

; "big_chest.draw"
BIGSHOW:
        LD A,(BST)
        OR A
        JR Z,.closed
        DEC A
        JR Z,.opening
        JP ORBSHOW
.closed:
        LD A,(PST)
        DEC A
        RET NZ
        LD A,(SPX)              ; "collide(player,0,8)", 16 pixels wide
        LD B,A
        LD A,(PX)
        ADD A,6
        SUB B
        CP 21
        RET NC
        LD A,(SPY)
        ADD A,8
        LD C,A
        LD A,(PY)
        ADD A,7
        SUB C
        CP 12
        RET NC
        LD DE,1
        CALL SOLID
        RET Z
        SFX SFX37
        LD HL,0
        LD (VX),HL
        LD (VY),HL
        LD A,1
        LD (PAUSE),A
        LD (BST),A
        LD (FWGONE),A           ; a death has to put the lid back
        LD A,60
        LD (BTIM),A
        LD HL,BEAMS
        LD B,NBEAM*4
.clear: LD (HL),0
        INC HL
        DJNZ .clear
        LD DE,(SPX)
        LD A,E
        LD E,D
        LD D,A
        PUSH DE
        CALL PUFF
        POP DE
        PUSH DE
        LD A,D
        ADD A,8
        LD D,A
        CALL PUFF
        POP DE
        CALL SPCELL             ; the lid is gone
        XOR A
        CALL SETTILE
        INC B
        XOR A
        JP SETTILE

.opening:
        LD A,5
        LD (SHAKE),A
        LD A,(FRM30)            ; "flash_bg": here only the border flashes
        LD B,0FFH
.fifth: INC B
        SUB 5
        JR NC,.fifth
        LD A,B
        LD HL,FLASH
        ADD A,L
        LD L,A
        JR NC,.col
        INC H
.col:   LD A,(HL)
        OUT (00H),A
        LD HL,BTIM
        DEC (HL)
        JP M,.open
        LD A,(HL)
        CP 46
        LD C,0                  ; one new ray a step
        JR NC,.rays
        INC C
.rays:  LD HL,BEAMS             ; x, height, speed, length
        LD B,NBEAM
.ray:   PUSH HL
        INC HL
        INC HL
        LD A,(HL)
        DEC HL
        OR A
        JR Z,.free
        ADD A,(HL)              ; p.y += p.spd
        LD (HL),A
        INC HL
        INC HL
        SUB (HL)
        JR C,.next
        LD E,A
        LD A,(SPY)
        SUB 24
        CP E
        JR NC,.next
        DEC HL
        LD (HL),0               ; above the room
        JR .next
.free:  LD A,C
        OR A
        JR Z,.next
        DEC C
        PUSH BC
        CALL RND
        LD C,A
        AND 0FH                 ; x = 1 + rnd(14)
        CP 14
        JR C,.x
        SUB 8
.x:     INC A
        DEC HL
        LD (HL),A
        INC HL
        CALL RND
        LD B,A
        AND 7
        ADD A,8
        LD (HL),A
        INC HL
        LD (HL),A
        INC HL
        LD A,B
        RRCA
        RRCA
        RRCA
        AND 1FH
        ADD A,32
        LD (HL),A
        POP BC
.next:  POP HL
        LD DE,4
        ADD HL,DE
        DJNZ .ray
        RET
.open:  XOR A
        LD (PAUSE),A
        OUT (00H),A
        LD A,2
        LD (BST),A
        LD A,1
        LD (ORBON),A
        LD A,(SPY)
        ADD A,4
        LD H,A
        LD L,80H
        LD (ORBY),HL
        LD HL,10000H-1024
        LD (ORBV),HL
        RET
FLASH:  DB 0, 02H, 22H, 20H, 0AH, 2AH

; "orb.draw"
ORBSHOW:
        LD A,(ORBON)
        OR A
        RET Z
        LD HL,(ORBV)            ; appr(spd.y, 0, 0.5)
        LD A,H
        OR L
        JR Z,.still
        LD DE,128
        ADD HL,DE
        LD (ORBV),HL
        LD A,H
        OR L
        RET NZ
.still: CALL ORBXY
        CALL HIT8
        RET NC
        SFX SFX51
        LD A,10
        LD (FREEZE),A
        LD (SHAKE),A
        LD A,2
        LD (MAXDJ),A
        LD (DJUMP),A
        XOR A
        LD (ORBON),A
        RET
ORBXY:  LD A,(SPX)
        ADD A,4
        LD B,A
        LD A,(ORBY+1)
        LD C,A
        RET

; B, C = tile column and row of the special object
SPCELL: LD HL,(SPX)
        LD A,L
        CALL .tile
        LD B,A
        LD A,H
        CALL .tile
        LD C,A
        RET
.tile:  RRCA
        RRCA
        RRCA
        AND 1FH
        SUB 4
        RET

; "message.draw": a letter every other step, straight into the background
MSGSHOW:
        LD A,(MWCOL)
        OR A
        JR NZ,.wipe
        LD BC,(SPX)
        LD A,C
        LD C,B
        ADD A,4
        LD B,A
        CALL HIT8
        JR NC,.off
        LD HL,MIDX
        LD A,(HL)
        CP MSGLEN*2
        RET NC
        INC A
        LD (HL),A
        RRCA
        RET C
        SFX SFX35
        LD B,A                  ; find the place of letter B
        LD HL,MSGTEXT
        LD DE,8*256+96
.find:  LD A,(HL)
        INC HL
        DEC B
        JR Z,.letter
        CP HASH
        JR Z,.line
        LD A,D
        ADD A,5
        LD D,A
        JR .find
.line:  LD D,8
        LD A,E
        ADD A,7
        LD E,A
        JR .find
.letter:
        CP HASH
        RET Z
        PUSH AF
        PUSH DE
        DEC D
        DEC D
        DEC E
        DEC E
        LD A,D
        SRL A
        LD B,A
        LD C,E
        PUSH DE
        LD DE,6*256+9
        CALL ADDDIRTY
        POP DE
        LD A,0FFH               ; a white box, 10 x 9
        LD (TCOL),A
        LD C,9
.row:   LD B,10
        PUSH DE
.dot:   CALL PLOT
        INC D
        DJNZ .dot
        POP DE
        INC E
        DEC C
        JR NZ,.row
        LD A,BLACK2
        LD (TCOL),A
        POP DE
        POP AF
        JP PRINTC
.off:   LD A,(MIDX)
        OR A
        RET Z
        XOR A
        LD (MIDX),A
        LD A,16
.wipe:  PUSH AF                 ; the tiles come back, two columns a step
        CALL .column
        POP AF
        DEC A
        PUSH AF
        CALL .column
        POP AF
        DEC A
        LD (MWCOL),A
        RET
.column:
        LD B,A
        LD A,16
        SUB B
        LD B,A
        LD C,11
.cell:  LD A,C
        RRCA
        RRCA
        RRCA
        RRCA
        OR B
        LD L,A
        LD H,MAPBUF>>8
        LD A,(HL)
        CALL SETTILE
        INC C
        LD A,C
        CP 15
        JR NZ,.cell
        RET

; "flag.draw": touching it shows the result
FLAGSHOW:
        LD A,(FSHOW)
        OR A
        RET NZ
        LD A,(SPX)
        ADD A,5
        LD B,A
        LD A,(SPY)
        LD C,A
        CALL HIT8
        RET NC
        LD A,1
        LD (FSHOW),A
        LD (FWGONE),A           ; a death has to take it away
        SFX SFX55
        LD A,30
        LD (SFXT),A
        LD HL,0C000H+2*64+16    ; rectfill(32,2,96,31,0)
        LD C,30
.row:   LD B,33
.byte:  LD (HL),BLACK2
        INC HL
        DJNZ .byte
        LD DE,31
        ADD HL,DE
        DEC C
        JR NZ,.row
        LD BC,16*256+2
        LD DE,17*256+30
        CALL ADDDIRTY
        LD BC,33*256+2
        LD DE,16*256+30
        CALL ADDDIRTY
        LD A,0FFH
        LD (TCOL),A
        LD DE,64*256+9
        LD A,LETTERX
        CALL PRINTC
        LD HL,GOTFR
        LD BC,32*256
.score: LD A,(HL)
        ADD A,C
        LD C,A
        INC HL
        DJNZ .score
        LD L,C
        LD H,0
        CALL PRINTN
        LD DE,50*256+17         ; "draw_time"
        CALL PRINTTIME
        LD DE,48*256+24
        LD HL,DEATHTXT
.txt:   LD A,(HL)
        INC HL
        PUSH HL
        CALL PRINTC
        POP HL
        LD A,D                  ; seven letters
        CP 48+7*4
        JR NZ,.txt
        LD HL,(DEATHS)
; Print HL without leading zeros.
PRINTN: LD A,D
        LD (.first+1),A
        LD BC,10000
        CALL .digit
        LD BC,1000
        CALL .digit
        LD BC,100
        CALL .digit
        LD BC,10
        CALL .digit
        LD A,L
        ADD A,ZERO
        JR PRINTC
.digit: LD A,ZERO-1
.sub:   INC A
        OR A
        SBC HL,BC
        JR NC,.sub
        ADD HL,BC
        CP ZERO
        JR NZ,.show
        LD A,D                  ; a zero: only after another digit
.first: CP 0
        RET Z
        LD A,ZERO
.show:  PUSH HL
        CALL PRINTC
        POP HL
        RET
DEATHTXT: DB 68,69,65,84,72,83,58   ; "DEATHS:"

; "draw_time" at D, E
PRINTTIME:
        LD HL,(MINS)
        LD BC,60
        LD A,0FFH
.hour:  INC A
        OR A
        SBC HL,BC
        JR NC,.hour
        ADD HL,BC
        PUSH HL
        CALL PRINT2
        LD A,COLON
        CALL PRINTC
        POP HL
        LD A,L
        CALL PRINT2
        LD A,COLON
        CALL PRINTC
        LD A,(SECS)
; Print A with two digits.
PRINT2: LD C,ZERO-1
.tens:  INC C
        SUB 10
        JR NC,.tens
        ADD A,10+ZERO
        PUSH AF
        LD A,C
        CALL PRINTC
        POP AF
; Print character A at D, E in colour TCOL into the background; D += 4.
PRINTC: PUSH DE
        PUSH BC
        SUB 45                  ; the font starts with -
        JR C,.done              ; a space
        LD L,A
        LD H,0
        ADD HL,HL
        LD BC,GLYPHS
        ADD HL,BC
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD C,5
.row:   LD B,3
.dot:   ADD HL,HL
        CALL C,PLOT
        INC D
        DJNZ .dot
        DEC D
        DEC D
        DEC D
        INC E
        DEC C
        JR NZ,.row
.done:  POP BC
        POP DE
        LD A,D
        ADD A,4
        LD D,A
        RET

; Set pixel D, E of the background or, with PLOTP = 20H, of the composed
; picture to TCOL. Keeps BC, DE, HL.
PLOT:   PUSH BC
        PUSH HL
        LD A,D
        SRL A
        LD B,A
        LD C,E
        SHADOWADDR
        LD A,(PLOTP)
        XOR 20H
        XOR H
        LD H,A
        LD B,0AAH
        BIT 0,D
        JR Z,.left
        LD B,55H
.left:  LD A,(TCOL)
        XOR (HL)
        AND B
        XOR (HL)
        LD (HL),A
        POP HL
        POP BC
        RET

ITEMDRAW:
        LD A,(KST)
        OR A
        JR Z,.nokey
        LD A,(KFLIP)
        LD B,A
        ADD A,A
        ADD A,B
        LD HL,KSPR
        ADD A,(HL)
        LD HL,KEYSPR
        LD BC,(KX)
        LD IY,S_KY
        CALL .image
.nokey: LD A,(CST)
        OR A
        JR Z,.nochest
        LD A,(CX)
        LD C,A
        LD A,(CY)
        LD B,A
        XOR A
        LD HL,CHESTSPR
        LD IY,S_CH
        CALL .image
.nochest:
        LD A,(LUT)
        OR A
        JR Z,.nolife
        LD E,A
        LD A,31                 ; it rises a pixel in four steps
        SUB E
        RRCA
        RRCA
        AND 0FH
        LD C,A
        LD A,(LUY)
        SUB C
        LD B,A
        LD A,(LUX)
        LD C,A
        LD A,E
        RRCA
        AND 1
        LD HL,LIFESPR
        LD IY,S_LU
        CALL .image
.nolife:
        LD A,(SPT)
        CP 118
        JR Z,.flag
        CP 96
        RET NZ
        LD A,(BST)
        DEC A
        JP Z,BEAMDRAW
        LD A,(ORBON)
        OR A
        JP NZ,ORBDRAW
        RET
.flag:  LD A,(FRM30)            ; 118 + (frames/5) % 3
.mod:   SUB 15
        JR NC,.mod
        ADD A,15
        LD B,0FFH
.fifth: INC B
        SUB 5
        JR NC,.fifth
        LD A,B
        LD BC,(SPX)
        INC C
        INC C
        INC C
        INC C
        INC C
        LD HL,FLAGSPR
        LD IY,S_KY
        CALL .image
        LD A,(FSHOW)
        OR A
        RET Z
        LD A,1
        LD BC,(6+32)*256+55+32
        LD HL,FRUITSPR
        LD IY,S_CH
; Image A of table HL at x = C, y = B
.image: ADD A,A
        ADD A,A
        ADD A,L
        LD L,A
        JR NC,.h
        INC H
.h:     LD A,B
        LD B,C
        LD C,A
        JP DRAW

ORBDRAW:
        CALL ORBXY
        PUSH BC
        LD HL,ORBSPR
        LD IY,S_CH
        CALL DRAW
        LD A,(FRM30)            ; eight dots around it: frames/30 + i/8
        LD E,A
        ADD A,A
        ADD A,A
        ADD A,A
        SRL E
        ADD A,E
        POP BC
        LD E,8
.dot:   PUSH AF
        PUSH DE
        PUSH BC
        LD E,A
        PUSH DE
        CALL .eight             ; sin
        ADD A,C
        LD C,A
        POP DE
        LD A,E
        ADD A,192
        LD E,A
        CALL .eight             ; cos
        ADD A,B
        LD B,A
        LD HL,DOTSPR
        CALL DRAW
        POP BC
        POP DE
        POP AF
        ADD A,32
        DEC E
        JR NZ,.dot
        RET
.eight: CALL SINE               ; 4 + 8 * sine
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD A,H
        ADD A,4
        RET

; White rays, only where the background is empty: the terrain is in front.
BEAMDRAW:
        LD IX,BEAMS
        LD B,NBEAM
.ray:   PUSH BC
        LD A,(IX+2)
        OR A
        JR Z,.next
        LD A,(SPY)
        SUB 24                  ; the chest's middle in rows of the room
        LD E,A
        SUB (IX+1)
        LD C,A                  ; top
        JR NC,.top
        LD C,0
.top:   LD A,E                  ; bottom = min(middle, middle - y + length)
        SUB (IX+1)
        JR C,.above
        ADD A,(IX+3)
        JR .bot
.above: ADD A,(IX+3)
        JR NC,.next
.bot:   CP E
        JR C,.b1
        LD A,E
.b1:    SUB C
        JR Z,.next
        JR C,.next
        LD D,A                  ; rows
        LD A,(SPX)
        SUB 32
        ADD A,(IX+0)
        SRL A
        LD B,A
        LD E,0AAH
        JR NC,.left
        LD E,55H
.left:  SHADOWADDR
        LD B,D
.dot:   LD A,(HL)
        AND E
        CP 3                    ; empty, or one pixel of cloud
        JR NC,.hidden
        LD A,(HL)
        OR E
        LD (HL),A
.hidden:
        LD A,L
        ADD A,64
        LD L,A
        JR NC,.h
        INC H
.h:     DJNZ .dot
.next:  LD DE,4
        ADD IX,DE
        POP BC
        DJNZ .ray
        LD A,(SPX)
        SUB 32
        SRL A
        LD (S_CH+4),A
        ADD A,8
        LD (S_CH+6),A
        XOR A
        LD (S_CH+5),A
        LD A,(SPY)
        SUB 24
        LD (S_CH+7),A
        RET

; A = the look of the hair: 0 red, 1 blue, 2 white, 3 green. "set_hair_color"
HAIRCOL:
        LD A,(DJUMP)
        OR A
        LD A,1
        RET Z
        LD A,(DJUMP)
        DEC A
        RET Z
        LD A,(FRM30)            ; 7 + flr((frames/3)%2)*4
.mod:   SUB 6
        JR NC,.mod
        ADD A,3
        LD A,2
        RET NC
        INC A
        RET

; Copy the red player image at table entry HL with the hair in colour A;
; returns HL = its table entry. B = x.
RECOLOUR:
        PUSH BC
        LD C,A
        AND 0AAH
        LD (.newl+1),A
        LD A,C
        AND 55H
        LD (.newr+1),A
        BIT 0,B
        JR Z,.even
        INC HL
        INC HL
.even:  LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        LD DE,BALBUF
        LDI
        LDI
        LD A,(HL)               ; width * height bytes
        LDI
        LD C,(HL)
        LDI
        LDI
        LDI
        LD B,A
        XOR A
.size:  ADD A,C
        DJNZ .size
        LD B,A
.byte:  PUSH BC
        LD A,(HL)
        LD C,A
        AND 0AAH
        CP HAIRRED&0AAH
        JR NZ,.l
.newl:  LD A,0
.l:     LD B,A
        LD A,C
        AND 55H
        CP HAIRRED&55H
        JR NZ,.r
.newr:  LD A,0
.r:     OR B
        LD (DE),A
        INC HL
        INC DE
        POP BC
        DJNZ .byte
        POP BC
        LD HL,RECTAB
        RET
RECTAB: DW BALBUF,BALBUF
