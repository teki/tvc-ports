; Platforms, fruit, fake wall, smoke, and death particles.

; "platform.update": 0.65 pixels per update, wrapping outside the room.
PLATUPD:
        LD A,(NPLAT)
        OR A
        RET Z
        LD B,A
        LD IY,PLATS
.next:  PUSH BC
        LD C,(IY+0)             ; "last"
        LD DE,166
        BIT 7,(IY+3)
        JR Z,.move
        LD DE,10000H-166
.move:  LD L,(IY+2)
        LD H,C
        ADD HL,DE
        LD (IY+2),L
        LD A,H
        CP 16
        JR NC,.w1
        LD A,160
.w1:    CP 161
        JR C,.w2
        LD A,16
.w2:    LD (IY+0),A
        SUB C
        JR Z,.still
        RES 6,(IY+3)
        LD C,A                  ; carry the player along
        INC A
        CP 3
        JR NC,.done             ; it wrapped
        LD A,(PST)
        DEC A
        JR NZ,.done
        LD A,(PX)               ; "check(player,0,0)"
        INC A
        SUB (IY+0)
        ADD A,5
        CP 21
        JR NC,.done
        LD A,(PY)
        ADD A,3
        SUB (IY+1)
        ADD A,4
        CP 12
        JR C,.done
        INC A                   ; "collide(player,0,-1)"
        CP 12
        JR NC,.done
        LD B,1
        PUSH IY
        CALL MOVEX
        POP IY
.done:  LD DE,4
        ADD IY,DE
        POP BC
        DEC B
        JP NZ,.next
        XOR A
        LD (PLFRESH),A
        RET
; It did not move: keep its picture, unless the player or the smoke around the
; player may have touched it. A passing snowflake can leave a gap in it until
; it moves again, at most two updates later.
.still: LD A,(PX)
        SUB C
        ADD A,24
        CP 56
        JR NC,.keep
        LD A,(PY)
        SUB (IY+1)
        ADD A,24
        CP 48
        JR NC,.keep
        RES 6,(IY+3)
        JR .done
.keep:  LD A,(PLFRESH)          ; an earlier step may have moved it
        OR A
        JR Z,.done
        SET 6,(IY+3)
        JR .done

; Platforms are behind the terrain but in front of the background tiles.
PLATDRAW:
        LD A,(NPLAT)
        OR A
        RET Z
        LD B,A
        LD IY,S_PF
        LD HL,PLATS
.next:  PUSH BC
        PUSH HL
        LD B,(HL)
        INC L
        LD C,(HL)
        INC L
        INC L
        BIT 6,(HL)
        JP NZ,.skip
        LD A,B                  ; all 16 pixels inside the room?
        SUB 32
        CP 112
        JP NC,.clip
        SRL A                   ; the rectangle: four rows from y - 1
        LD B,A
        LD (IY+4),A
        ADC A,8
        LD (IY+6),A
        LD DE,(PLATSPR)         ; an odd x uses the second, 9-byte image
        SUB B
        CP 9
        JR C,.even
        LD DE,(PLATSPR+2)
.even:  LD A,C
        SUB 33
        LD C,A
        LD (IY+5),A
        ADD A,4
        LD (IY+7),A

        LD A,IYL                ; PLATT + 16 * platform + first tile column
        SUB S_PF&0FFH
        ADD A,A
        LD L,A
        LD A,B
        RRCA
        RRCA
        AND 0FH
        LD H,A
        OR L
        LD L,A
        LD A,(IY+6)
        DEC A
        RRCA
        RRCA
        AND 0FH
        SUB H                   ; it covers this many columns more: 1 or 2
        LD H,PLATT>>8
        DEC A
        LD A,(HL)
        INC L
        JR Z,.two
        OR (HL)
        AND 2
        LD (.terr+1),A
        DEC L
        LD A,(HL)
        INC L
        AND (HL)
        INC L
        AND (HL)
        JR .hidden
.two:   OR (HL)
        AND 2
        LD (.terr+1),A
        DEC L
        LD A,(HL)
        INC L
        AND (HL)
.hidden:
        AND 4
        JR Z,.seen
        LD A,0FFH               ; behind a wall: nothing to draw
        LD (IY+4),A
        LD (IY+5),A
        INC A
        LD (IY+6),A
        LD (IY+7),A
        JR .skip
.seen:  LD HL,4
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        PUSH DE
        POP IX
        SHADOWADDR
        CALL .run
        JR .terr
.run:   JP (IX)
.clip:  LD HL,PLATSPR
        CALL DRAW
        LD A,(IY+6)
        OR A
        CALL NZ,TERRAIN
        JR .skip
.terr:  LD A,0
        OR A
        CALL NZ,TERRAIN
.skip:  POP HL
        LD DE,4
        ADD HL,DE
        LD DE,8
        ADD IY,DE
        POP BC
        DEC B
        JP NZ,.next
        RET

; Put terrain tiles back over the slot at IY. The platform sprite covers the
; last row of one tile row and the first rows of the next.
TERRAIN:
        LD C,(IY+5)
        LD E,1
        CALL .part
        LD A,(IY+5)
        INC A
        LD C,A
        LD A,(IY+7)
        SUB C
        LD E,A
.part:  LD A,C                  ; HL = attribute of the first tile
        ADD A,32
        LD L,A
        RLCA
        RLCA
        AND 3
        OR ATTR>>8
        LD H,A
        LD A,L
        ADD A,A
        ADD A,A
        AND 0E0H
        LD L,A
        LD A,(IY+4)
        RRCA
        RRCA
        AND 0FH
        LD B,A                  ; tile column
        ADD A,4
        OR L
        LD L,A
        LD A,B
        ADD A,A
        ADD A,A
        LD B,A                  ; byte column
.tile:  BIT 1,(HL)
        JR Z,.clear
        PUSH HL
        PUSH BC
        PUSH DE
        LD D,4
        CALL COPYRECT
        POP DE
        POP BC
        POP HL
.clear: INC L
        LD A,B
        ADD A,4
        LD B,A
        CP (IY+6)
        JR C,.tile
        RET

; "fly_fruit" and the "fruit" left by the fake wall.
FRUITUPD:
        LD A,(FST)
        OR A
        RET Z
        DEC A
        JR NZ,.fruit
        LD A,(FRY)              ; "move": no solids
        LD L,A
        LD H,0
        LD DE,(FVY)
        ADD HL,DE
        LD A,L
        LD (FRY),A
        LD A,(FY)
        ADD A,H
        LD (FY),A
        LD A,(FFLY)
        OR A
        JR Z,.wait
        LD HL,(FVY)
        LD DE,10000H-896
        LD BC,64
        CALL APPR
        LD (FVY),HL
        LD A,(FY)
        CP 16
        JR NC,.hit
        XOR A
        LD (FST),A
        RET
.wait:  LD A,(DASHED)
        LD (FFLY),A
        LD HL,(FPHASE)          ; step += 0.05
        LD DE,3277
        ADD HL,DE
        LD (FPHASE),HL
        LD E,H
        CALL SINE
        LD (FVY),HL
        JR .hit
.fruit: LD HL,(FPHASE)          ; y = start + sin(off/40)*2.5
        LD DE,1638
        ADD HL,DE
        LD (FPHASE),HL
        LD E,H
        CALL SINE
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,DE
        LD A,(FSTART)
        ADD A,H
        LD (FY),A
.hit:   LD A,(PST)
        DEC A
        RET NZ
        LD A,(FX)
        LD B,A
        LD A,(PX)
        INC A
        SUB B
        ADD A,5
        CP 13
        RET NC
        LD A,(FY)
        LD B,A
        LD A,(PY)
        ADD A,3
        SUB B
        ADD A,4
        CP 12
        RET NC
        LD A,1
        LD (DJUMP),A
        LD HL,GOTFR
        LD A,(ROOM)
        ADD A,L
        LD L,A
        LD (HL),1
        XOR A
        LD (FST),A
        RET

; HL = "sin" of phase E, signed, 127 = 1
SINE:   LD D,0
        LD HL,SINT
        ADD HL,DE
        LD A,(HL)
        LD L,A
        RLCA
        SBC A,A
        LD H,A
        RET

FRUITDRAW:
        LD A,(FST)
        OR A
        RET Z
        LD IY,S_FR
        LD BC,(FX)              ; C = x, B = y
        LD A,B
        LD B,C
        LD C,A
        LD A,(FST)
        LD HL,FRUITSPR+4
        DEC A
        JP NZ,DRAW
        PUSH BC
        LD HL,FRUITSPR
        CALL DRAW
        LD A,(FFLY)
        OR A
        LD C,0
        JR NZ,.wing
        LD A,(FPHASE+1)
        LD E,A
        CALL SINE
        BIT 7,H
        JR Z,.wing
        INC C
        LD A,(FSTART)
        LD B,A
        LD A,(FY)
        CP B
        JR C,.wing
        JR Z,.wing
        INC C
.wing:  LD A,C
        ADD A,A
        ADD A,A
        LD E,A
        LD D,0
        LD HL,WINGSPR
        ADD HL,DE
        POP BC
        PUSH BC
        PUSH HL
        CALL DRAW
        POP HL
        POP BC
        LD DE,12
        ADD HL,DE
        JP DRAW

; "fake_wall": breaks when the player dashes into it.
WALLUPD:
        LD A,(FWA)
        OR A
        RET Z
        LD A,(PST)
        DEC A
        RET NZ
        LD A,(DASHE)
        DEC A
        CP 128                  ; dash_effect_time > 0
        RET NC
        LD A,(FWX)              ; hitbox 18 x 18 from -1, -1
        LD B,A
        LD A,(PX)
        INC A
        SUB B
        ADD A,6
        CP 23
        RET NC
        LD A,(FWY)
        LD B,A
        LD A,(PY)
        ADD A,3
        SUB B
        ADD A,5
        CP 22
        RET NC
        LD HL,(VX)
        LD A,H
        OR L
        JR Z,.vx
        LD DE,10000H-384
        BIT 7,H
        JR Z,.neg
        LD DE,384
.neg:   LD (VX),DE
.vx:    LD HL,10000H-384
        LD (VY),HL
        LD A,0FFH
        LD (DASHT),A
        XOR A
        LD (FWA),A
        INC A
        LD (FWGONE),A
        LD A,(FWX)
        LD D,A
        LD A,(FWY)
        LD E,A
        PUSH DE
        CALL PUFF
        POP DE
        PUSH DE
        LD A,D
        ADD A,8
        LD D,A
        CALL PUFF
        POP DE
        PUSH DE
        LD A,E
        ADD A,8
        LD E,A
        CALL PUFF
        POP DE
        PUSH DE
        LD A,D
        ADD A,8
        LD D,A
        LD A,E
        ADD A,8
        LD E,A
        CALL PUFF
        POP DE
        LD A,(ROOM)
        LD HL,GOTFR
        ADD A,L
        LD L,A
        LD A,(HL)
        OR A
        JR NZ,.tiles
        LD A,D
        ADD A,4
        LD (FX),A
        LD A,E
        ADD A,4
        LD (FY),A
        LD (FSTART),A
        LD HL,0
        LD (FPHASE),HL
        LD A,2
        LD (FST),A
.tiles: LD BC,(WALLT)           ; show the tiles behind it
        LD A,B
        LD B,C
        LD C,A
        CALL .cell
        INC B
        CALL .cell
        INC C
        CALL .cell
        DEC B
        CALL .cell
        LD IY,S_FW              ; have the slot refresh the area
        LD A,B
        ADD A,A
        ADD A,A
        LD (IY+0),A
        ADD A,8
        LD (IY+2),A
        LD A,C
        DEC A
        ADD A,A
        ADD A,A
        ADD A,A
        LD (IY+1),A
        ADD A,16
        LD (IY+3),A
        RET
.cell:  PUSH BC
        LD A,(ROOM)
        ADD A,ROOMS>>8
        LD H,A
        LD A,C
        RRCA
        RRCA
        RRCA
        RRCA
        OR B
        LD E,A
        LD D,0
        LD L,ROOMS&0FFH
        ADD HL,DE
        LD A,(HL)
        PUSH BC
        CALL DRAWCELL
        POP BC
        LD A,C                  ; clouds behind the new tile
        ADD A,A
        ADD A,0C0H
        LD H,A
        LD A,B
        ADD A,A
        ADD A,A
        LD L,A
        LD B,CLOUDT>>8
        LD E,8
.row:   LD D,4
.col:   LD A,H
        XOR 0A0H
        LD H,A
        LD A,(HL)
        OR A
        LD A,H
        JR Z,.none
        XOR 0A0H
        LD H,A
        LD C,(HL)
        LD A,(BC)
        LD (HL),A
        JR .step
.none:  XOR 0A0H
        LD H,A
.step:  INC HL
        DEC D
        JR NZ,.col
        LD A,L
        ADD A,60
        LD L,A
        JR NC,.same
        INC H
.same:  DEC E
        JR NZ,.row
        POP BC
        RET

; "init_object(smoke,x,y)": D, E = biased x, y
PUFF:   LD A,(NPLAT)            ; half as many in a crowded room
        CP CROWDED
        LD C,NSMOKE-1
        JR C,.all
        LD C,NSMOKE/2-1
.all:   LD A,(SMKNEXT)
        INC A
        AND C
        LD (SMKNEXT),A
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,SMOKE&0FFH
        LD L,A
        LD H,SMOKE>>8
        LD (HL),1
        INC L
        CALL RND
        LD C,A
        RRCA
        SBC A,A                 ; -1 or 0
        ADD A,D
        LD (HL),A
        INC L
        LD A,C
        RLCA
        SBC A,A
        ADD A,E
        LD (HL),A
        INC L
        LD (HL),80H
        INC L
        LD (HL),80H
        INC L
        LD A,C
        RRCA
        RRCA
        AND 1FH
        ADD A,86
        LD (HL),A
        INC L
        LD A,C
        RRCA
        AND 1
        LD (HL),A
        RET

SMOKEUPD:
        LD IY,SMOKE
        LD B,NSMOKE
        LD C,0
.next:  LD A,(IY+0)
        OR A
        JR Z,.skip
        LD A,(IY+3)
        ADD A,(IY+5)
        LD (IY+3),A
        JR NC,.x
        INC (IY+1)
.x:     LD A,(IY+4)
        SUB 26
        LD (IY+4),A
        JR NC,.y
        DEC (IY+2)
.y:     INC (IY+0)
        LD A,(IY+0)
        INC C
        CP 16
        JR C,.skip
        LD (IY+0),0
        DEC C
.skip:  LD DE,8
        ADD IY,DE
        DJNZ .next
        LD A,C
        LD (PUFFS),A
        RET

SMOKEDRAW:
        LD IX,SMOKE
        LD IY,S_SM
        LD B,NSMOKE
.next:  LD A,(IX+0)
        OR A
        JR Z,.skip
        PUSH BC
        PUSH IX
        LD HL,SMKSPR
        DEC A
        LD DE,4
.stage: SUB 5
        JR C,.ok
        ADD HL,DE
        JR .stage
.ok:    BIT 0,(IX+6)
        JR Z,.flip
        LD E,12
        ADD HL,DE
.flip:  LD B,(IX+1)
        LD C,(IX+2)
        CALL DRAW
        POP IX
        POP BC
.skip:  LD DE,8
        ADD IX,DE
        ADD IY,DE
        DJNZ .next
        RET

; "kill_player"
KILL:   LD A,2
        LD (PST),A
        LD A,10
        LD (SHAKE),A
        INC A
        LD (DPT),A
        LD A,15
        LD (DELAYR),A
        LD HL,DEADV
        LD DE,DEADP
        LD B,8
.next:  PUSH BC
        XOR A
        LD (DE),A
        INC DE
        LD A,(PX)
        ADD A,4
        LD (DE),A
        INC DE
        XOR A
        LD (DE),A
        INC DE
        LD A,(PY)
        ADD A,4
        LD (DE),A
        INC DE
        LD BC,4
        LDIR
        POP BC
        DJNZ .next
        RET
DEADV:  DW 0,768, 10000H-543,543, 10000H-768,0, 10000H-543,10000H-543, 0,10000H-768, 543,10000H-543, 768,0, 543,543

; Death particles: DPT is the time left + 1, 0 = none
DEADUPD:
        LD A,(DPT)
        OR A
        RET Z
        DEC A
        LD (DPT),A
        LD IX,DEADP
        LD B,16                 ; x and y of eight particles
.next:  LD L,(IX+0)
        LD H,(IX+1)
        LD E,(IX+4)
        LD D,(IX+5)
        ADD HL,DE
        LD (IX+0),L
        LD (IX+1),H
        LD DE,2
        ADD IX,DE
        BIT 0,B
        JR Z,.more
        LD E,4
        ADD IX,DE
.more:  DJNZ .next
        RET

DEADDRAW:
        LD A,(DPT)
        OR A
        RET Z
        DEC A
        LD HL,DEADSPR
        BIT 0,A
        JR Z,.even
        LD DE,4
        ADD HL,DE
.even:  CP 5
        JR C,.small
        LD DE,8
        ADD HL,DE
.small: LD IX,DEADP
        LD IY,S_DP
        LD B,8
.next:  PUSH BC
        PUSH HL
        LD B,(IX+1)
        LD C,(IX+3)
        PUSH IX
        CALL DRAW
        POP IX
        LD DE,8
        ADD IX,DE
        ADD IY,DE
        POP HL
        POP BC
        DJNZ .next
        RET
