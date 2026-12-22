; Springs, balloons, and falling floors.
;
; They rarely change, so they are part of the background: a change redraws a
; few tile cells and notes the area in DIRTY. DRAWALL then copies it to the
; composed picture and the next blit to the screen. All of them sit on tile
; borders. OBJS lists them in the order of the original's object list, which
; ends with the player.

        ; entry, 16 bytes
OTYPE   EQU 0                   ; 18 spring, 22 balloon, 23 falling floor
OX      EQU 1
OY      EQU 2                   ; balloon: "start"
OSTATE  EQU 3                   ; "state", or "spr" of springs and balloons
OTIME   EQU 4                   ; "delay" or "timer"
OHIN    EQU 5                   ; "hide_in"
OHFOR   EQU 6                   ; "hide_for"
OSHOWN  EQU 7                   ; tile drawn; balloon: (y - start + 2) * 4 + string
OSTRIP  EQU 8                   ; balloon: tiles behind it (address)
OBY     EQU 10                  ; balloon: y and its fraction
OBF     EQU 11
OSTRING EQU 12                  ; balloon: string sprite 0-2
OPHASE  EQU 13                  ; balloon: fraction of "offset" (word)

BALROWS EQU 18                  ; rows a balloon and its string can cover

; Make the list for a room whose tiles were just drawn, without clouds.
OBJLOAD:
        XOR A
        LD (NDIRTY),A
        LD (NBAL),A
        LD HL,OBJBUF+NPLATAT    ; skip the platforms
        LD E,(HL)
        INC HL
        LD D,A
        ADD HL,DE
        ADD HL,DE
        ADD HL,DE
        LD A,(HL)
        LD (NOBJ),A
        OR A
        RET Z
        LD B,A
        LD IX,OBJS
        LD DE,STRIPS
.next:  PUSH BC
        INC HL
        LD A,(HL)
        LD (IX+OTYPE),A
        LD (IX+OSHOWN),A
        INC HL
        LD C,(HL)
        LD (IX+OX),C
        INC HL
        LD C,(HL)
        LD (IX+OY),C
        CP 22
        JR NZ,.tile
        LD (IX+OSHOWN),0FEH     ; not drawn yet
        LD A,(NBAL)
        INC A
        LD (NBAL),A
        LD (IX+OSTRIP),E
        LD (IX+OSTRIP+1),D
        PUSH HL
        CALL BALADDR
        LD A,BALROWS
.row:   LDI
        LDI
        LDI
        LDI
        LD BC,60
        ADD HL,BC
        DEC A
        JR NZ,.row
        POP HL
.tile:  LD BC,16
        ADD IX,BC
        POP BC
        DJNZ .next
        RET

; Put all objects back to their first state. Follows LOADROOM or a death.
OBJRESET:
        LD A,(NOBJ)
        OR A
        RET Z
        LD B,A
        LD IX,OBJS
.next:  PUSH BC
        XOR A
        LD (IX+OTIME),A
        LD (IX+OHIN),A
        LD (IX+OHFOR),A
        LD A,(IX+OTYPE)
        CP 22
        JR Z,.balloon
        JR C,.spring
        LD (IX+OSTATE),0
        CALL FLOORATTR
        SET 0,(HL)
        LD A,23
        CALL SHOWTILE
        JR .done
.spring:
        LD (IX+OSTATE),A
        CALL SHOWTILE
        JR .done
.balloon:
        LD (IX+OSTATE),A
        CALL RND                ; "offset" = rnd(1)
        LD (IX+OPHASE),A
        CALL RND
        LD (IX+OPHASE+1),A
        RLCA
        RLCA
        RLCA
        AND 7
.mod:   SUB 3
        JR NC,.mod
        ADD A,3
        LD (IX+OSTRING),A
        CALL BALLOONY
        LD A,0FEH
        LD (IX+OSHOWN),A
        CALL SHOWBALLOON
.done:  LD BC,16
        ADD IX,BC
        POP BC
        DJNZ .next
        RET

OBJUPD: LD A,(NOBJ)
        OR A
        RET Z
        LD B,A
        LD IX,OBJS
.next:  PUSH BC
        LD A,(IX+OTYPE)
        CP 22
        JR Z,.balloon
        JR C,.spring
        CALL FLOORUPD
        JR .done
.spring:
        CALL SPRINGUPD
        JR .done
.balloon:
        CALL BALLOONUPD
.done:  LD BC,16
        ADD IX,BC
        POP BC
        DJNZ .next
        RET

; "fall_floor.update"
FLOORUPD:
        LD A,(IX+OSTATE)
        DEC A
        JP Z,FLOORSHAKE
        DEC A
        JP Z,FLOORGONE
        LD A,(PST)              ; does the player stand on it or touch a side?
        DEC A
        RET NZ
        LD A,(PX)
        ADD A,7
        SUB (IX+OX)
        CP 15
        RET NC
        LD B,A
        LD A,(PY)
        ADD A,8
        SUB (IX+OY)
        CP 13
        RET NC
        OR A
        JR NZ,BREAKFLOOR
        LD A,B                  ; on top, it has to be above the tile
        DEC A
        CP 13
        RET NC
; "break_fall_floor" of the idle floor IX. Keeps IX.
BREAKFLOOR:
        LD (IX+OSTATE),1
        LD (IX+OTIME),15
        PSFX SFX15
        LD D,(IX+OX)
        LD E,(IX+OY)
        CALL PUFF
        LD A,(IX+OY)            ; "break_spring" above it
        SUB 8
        LD E,A
        LD A,18
        CALL FINDOBJ
        RET NZ
        LD (IY+OHIN),15
        RET
FLOORSHAKE:
        DEC (IX+OTIME)
        JR Z,.fall
        LD A,(IX+OTIME)
        LD B,23
        CP 11
        JR NC,.show
        INC B
        CP 6
        JR NC,.show
        INC B
.show:  LD A,B
        JP SHOWTILE
.fall:  LD (IX+OSTATE),2
        LD (IX+OTIME),60
        CALL FLOORATTR
        RES 0,(HL)
        XOR A
        JP SHOWTILE
FLOORGONE:
        LD A,(IX+OTIME)
        DEC A
        JR Z,.back
        LD (IX+OTIME),A
        RET
.back:  CALL TOUCH              ; not while the player is there
        RET C
        PSFX SFX7
        LD (IX+OSTATE),0
        CALL FLOORATTR
        SET 0,(HL)
        LD D,(IX+OX)
        LD E,(IX+OY)
        CALL PUFF
        LD A,23
        JP SHOWTILE

; "spring.update"
SPRINGUPD:
        LD A,(IX+OHFOR)
        OR A
        JR Z,.shown
        DEC (IX+OHFOR)
        JR NZ,.hide
        LD (IX+OSTATE),18
        LD (IX+OTIME),0
        JR .hide
.shown: LD A,(IX+OSTATE)
        CP 18
        JR NZ,.delay
        LD A,(VY+1)
        RLCA
        JR C,.hide
        CALL TOUCH
        JR NC,.hide
        LD (IX+OSTATE),19
        LD A,(IX+OY)
        SUB 4
        LD (PY),A
        CALL FIFTH
        LD HL,10000H-768
        LD (VY),HL
        LD A,(MAXDJ)
        LD (DJUMP),A
        PSFX SFX8
        LD (IX+OTIME),10
        LD D,(IX+OX)
        LD E,(IX+OY)
        CALL PUFF
        LD A,(IX+OY)            ; a floor below breaks
        ADD A,8
        LD E,A
        LD A,23
        CALL FINDOBJ
        JR NZ,.hide
        LD A,(IY+OSTATE)
        OR A
        JR NZ,.hide
        PUSH IX
        PUSH IY
        POP IX
        CALL BREAKFLOOR
        POP IX
        JR .hide
.delay: LD A,(IX+OTIME)
        OR A
        JR Z,.hide
        DEC (IX+OTIME)
        JR NZ,.hide
        LD (IX+OSTATE),18
.hide:  LD A,(IX+OHIN)
        OR A
        JR Z,.show
        DEC (IX+OHIN)
        JR NZ,.show
        LD (IX+OHFOR),60
        LD (IX+OSTATE),0
.show:  LD A,(IX+OSTATE)
        JP SHOWTILE

; VX = VX * 0.2, rounded
FIFTH:  LD HL,(VX)
        BIT 7,H
        PUSH AF
        JR Z,.pos
        CALL .neg
.pos:   INC HL
        INC HL
        XOR A
        LD B,16
.bit:   ADD HL,HL
        RLA
        CP 5
        JR C,.no
        SUB 5
        INC L
.no:    DJNZ .bit
        POP AF
        CALL NZ,.neg
        LD (VX),HL
        RET
.neg:   EX DE,HL
        LD HL,0
        OR A
        SBC HL,DE
        RET

; "balloon.update"
BALLOONUPD:
        LD A,(IX+OSTATE)
        OR A
        JR Z,.popped
        LD L,(IX+OPHASE)        ; offset += 0.01
        LD H,(IX+OPHASE+1)
        LD A,H
        LD DE,655
        ADD HL,DE
        LD (IX+OPHASE),L
        LD (IX+OPHASE+1),H
        XOR H                   ; the string changes every 1/8
        AND 0E0H
        JR Z,.same
        LD A,(IX+OSTRING)
        INC A
        CP 3
        JR C,.str
        XOR A
.str:   LD (IX+OSTRING),A
.same:  CALL BALLOONY
        LD A,(PST)              ; hitbox 10 x 10 from -1, -1
        DEC A
        JR NZ,SHOWBALLOON
        LD HL,MAXDJ
        LD A,(DJUMP)
        CP (HL)
        JR NC,SHOWBALLOON
        LD A,(PX)
        ADD A,7
        SUB (IX+OX)
        CP 15
        JR NC,SHOWBALLOON
        LD A,(PY)
        LD B,A
        LD A,(IX+OBY)
        ADD A,6
        SUB B
        CP 15
        JR NC,SHOWBALLOON
        OR A
        JR NZ,.pop
        LD A,(IX+OBF)
        OR A
        JR Z,SHOWBALLOON
.pop:
        PSFX SFX6
        LD A,(MAXDJ)
        LD (DJUMP),A
        LD (IX+OSTATE),0
        LD (IX+OTIME),60
.puff:  LD D,(IX+OX)
        LD E,(IX+OBY)
        CALL PUFF
        JR SHOWBALLOON
.popped:
        LD A,(IX+OTIME)
        OR A
        JR Z,.back
        DEC (IX+OTIME)
        RET
.back:
        PSFX SFX7
        LD (IX+OSTATE),22
        JR .puff

; y = start + sin(offset) * 2
BALLOONY:
        LD E,(IX+OPHASE+1)
        CALL SINE
        ADD HL,HL
        ADD HL,HL
        LD (IX+OBF),L
        LD A,(IX+OY)
        ADD A,H
        LD (IX+OBY),A
        RET

; Draw the balloon IX if it looks different now. A changed position can wait
; for a later picture when BALQ is used up.
SHOWBALLOON:
        LD A,(IX+OSTATE)
        OR A
        LD A,0FFH
        JR Z,.code
        LD A,(IX+OBY)
        SUB (IX+OY)
        ADD A,2
        ADD A,A
        ADD A,A
        OR (IX+OSTRING)
.code:  LD C,(IX+OSHOWN)
        LD B,A
        XOR C                   ; a new string waits for the next move
        AND 0FCH
        RET Z
        LD A,B
        INC A                   ; pops, returns, and first pictures at once
        JR Z,.now
        LD A,C
        CP 0FEH
        JR NC,.now
        LD A,(BALQ)
        DEC A
        RET M
        LD (BALQ),A
.now:   LD (IX+OSHOWN),B
        PUSH IY
        PUSH BC
        LD L,(IX+OSTRIP)
        LD H,(IX+OSTRIP+1)
        LD DE,BALBUF
        LD BC,4*BALROWS
        LDIR
        POP BC
        LD A,B
        INC A
        JR Z,.empty
        LD A,MAPU2
        OUT (02H),A
        PUSH BC
        LD A,B                  ; the string, six rows below
        AND 3
        RRCA
        RRCA
        RRCA
        LD E,A
        LD D,0
        LD HL,STRINGT
        ADD HL,DE
        LD A,B
        AND 0FCH
        ADD A,(BALBUF+24)&0FFH
        CALL .over
        POP BC
        LD HL,BALLOONT
        LD A,B
        AND 0FCH
        ADD A,BALBUF&0FFH
        CALL .over
        LD A,MAPVID
        OUT (02H),A
.empty: CALL BALADDR
        EX DE,HL
        LD HL,BALBUF
        LD A,BALROWS
.row:   LDI
        LDI
        LDI
        LDI
        EX DE,HL
        LD BC,60
        ADD HL,BC
        EX DE,HL
        DEC A
        JR NZ,.row
        CALL BALCELL
        LD E,BALROWS
        CALL CLOUDRECT
        POP IY
        RET
; Tile HL over the buffer at A
.over:  LD E,A
        LD D,BALBUF>>8
        LD B,MASKT>>8
        LD IYL,32
.byte:  LD A,(HL)
        OR A
        JR Z,.clear
        LD C,A
        LD A,(BC)
        EX DE,HL
        AND (HL)
        OR C
        LD (HL),A
        EX DE,HL
.clear: INC HL
        INC E
        DEC IYL
        JR NZ,.byte
        RET

; B, C = byte column and first row of the balloon IX
BALCELL:
        LD A,(IX+OX)
        SUB 32
        SRL A
        LD B,A
        LD A,(IX+OY)
        SUB 34
        LD C,A
        RET
; HL = its address in the background. Keeps DE.
BALADDR:
        CALL BALCELL
        SHADOWADDR
        RES 5,H
        RET

; Carry = the player overlaps the tile IX. "collide(player,0,0)"
TOUCH:  LD A,(PST)
        DEC A
        JR NZ,.no
        LD A,(PX)
        ADD A,6
        SUB (IX+OX)
        CP 13
        RET NC
        LD A,(PY)
        ADD A,7
        SUB (IX+OY)
        CP 12
        RET
.no:    OR A
        RET

; Find the object of type A at D, E. Z = found, IY = entry.
FINDOBJ:
        LD C,A
        LD A,(NOBJ)
        LD B,A
        LD IY,OBJS
.next:  LD A,(IY+OTYPE)
        CP C
        JR NZ,.no
        LD A,(IY+OX)
        CP D
        JR NZ,.no
        LD A,(IY+OY)
        CP E
        RET Z
.no:    PUSH DE
        LD DE,16
        ADD IY,DE
        POP DE
        DJNZ .next
        OR 1
        RET

; HL = attribute of the tile under the floor IX
FLOORATTR:
        LD A,(IX+OY)
        RLCA
        RLCA
        AND 3
        OR ATTR>>8
        LD H,A
        LD A,(IX+OY)
        ADD A,A
        ADD A,A
        AND 0E0H
        LD L,A
        LD A,(IX+OX)
        RRCA
        RRCA
        RRCA
        AND 1FH
        OR L
        LD L,A
        RET

; Show tile A in place of the object IX.
SHOWTILE:
        CP (IX+OSHOWN)
        RET Z
        LD (IX+OSHOWN),A
        LD E,A
        LD A,(IX+OX)
        RRCA
        RRCA
        RRCA
        AND 1FH
        SUB 4
        LD B,A
        LD A,(IX+OY)
        RRCA
        RRCA
        RRCA
        AND 1FH
        SUB 4
        LD C,A
        LD A,E
; Put tile A at tile column B, row C. Keeps BC.
SETTILE:
        PUSH BC
        PUSH AF
        LD A,C
        RRCA
        RRCA
        RRCA
        RRCA
        OR B
        LD L,A
        LD H,MAPBUF>>8
        POP AF
        LD (HL),A
        PUSH BC
        CALL DRAWCELL
        POP BC
        LD A,B
        ADD A,A
        ADD A,A
        LD B,A
        LD A,C
        ADD A,A
        ADD A,A
        ADD A,A
        LD C,A
        LD E,8
        CALL CLOUDRECT
        POP BC
        RET

; Put the clouds back into a new part of the background and note it in DIRTY.
; B, C = byte column, even row; E = height, even. It is four bytes wide.
CLOUDRECT:
        LD D,4
        CALL ADDDIRTY
        JR CLOUDBACK
; Note a changed rectangle: B, C, D, E = column, row, width, height.
ADDDIRTY:
        LD A,(NDIRTY)
        CP MAXDIRTY
        RET NC
        INC A
        LD (NDIRTY),A
        DEC A
        ADD A,A
        ADD A,A
        ADD A,DIRTY&0FFH
        LD L,A
        LD H,DIRTY>>8
        LD (HL),B
        INC L
        LD (HL),C
        INC L
        LD (HL),D
        INC L
        LD (HL),E
        RET
CLOUDBACK:
        PUSH IY
        LD A,E
        LD IYL,A
        SHADOWADDR
        RES 5,H
        LD A,C                  ; DE = its cloud coverage
        SRL A
        RRCA
        RRCA
        LD E,A
        AND 3FH
        OR 70H
        LD D,A
        LD A,E
        AND 0C0H
        OR B
        LD E,A
        LD B,CLOUDT>>8
.row:   LD IYH,4
.byte:  LD A,(DE)
        OR A
        JR Z,.clear
        LD C,(HL)
        LD A,(BC)
        LD (HL),A
.clear: INC HL
        INC DE
        DEC IYH
        JR NZ,.byte
        LD A,L
        ADD A,60
        LD L,A
        JR NC,.h
        INC H
.h:     LD A,IYL                ; two rows share one coverage row
        RRCA
        LD A,E
        JR C,.second
        SUB 4
        LD E,A
        JR NC,.d
        DEC D
        JR .d
.second:
        ADD A,60
        LD E,A
        JR NC,.d
        INC D
.d:     DEC IYL
        JR NZ,.row
        POP IY
        RET

; The dirty areas go to the composed picture after the objects were erased ...
DIRTYCOPY:
        LD HL,COPYRECT
        JR DIRTYALL
; ... and to the screen with the next blit.
DIRTYBLIT:
        LD HL,BLITRECT
        CALL DIRTYALL
        XOR A
        LD (NDIRTY),A
        RET
DIRTYALL:
        LD (.call+1),HL
        LD A,(NDIRTY)
        OR A
        RET Z
        LD HL,DIRTY
.next:  PUSH AF
        LD B,(HL)
        INC HL
        LD C,(HL)
        INC HL
        LD D,(HL)
        INC HL
        LD E,(HL)
        INC HL
        PUSH HL
.call:  CALL 0
        POP HL
        POP AF
        DEC A
        JR NZ,.next
        RET
