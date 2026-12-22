; "player", "player_spawn", hair, and collision with the room.

SPAWN:
        SFX SFX4
        XOR A
        LD (PST),A
        LD (SPST),A
        LD (SPDL),A
        LD (FLIP),A
        LD HL,0
        LD (VX),HL
        LD HL,10000H-1024
        LD (VY),HL
        LD A,80H
        LD (PRX),A
        LD (PRY),A
        LD A,(SPAWNX)
        LD (PX),A
        LD A,160                ; below the room
        LD (PY),A
        LD A,3
        LD (PSPR),A
        LD A,(MAXDJ)
        LD (DJUMP),A
; "create_hair"
HAIRINIT:
        LD HL,HAIR
        LD B,5
.next:  LD (HL),0
        INC HL
        LD A,(PX)
        LD (HL),A
        INC HL
        LD (HL),0
        INC HL
        LD A,(PY)
        LD (HL),A
        INC HL
        DJNZ .next
        RET

PLAYERUPD:
        LD A,(PST)
        OR A
        JR Z,SPAWNUPD
        DEC A
        RET NZ
        LD A,(PAUSE)
        OR A
        RET NZ
        JP PLAYUPD

SPAWNUPD:
        LD HL,PRY               ; "move": no solids, and only vertical
        LD E,(HL)
        LD D,0
        LD HL,(VY)
        ADD HL,DE
        LD A,L
        LD (PRY),A
        LD A,(PY)
        ADD A,H
        LD (PY),A
        LD A,(SPAWNY)
        LD C,A
        LD A,(SPST)
        OR A
        JR Z,.up
        DEC A
        JR Z,.fall
        LD A,6                  ; landing
        LD (PSPR),A
        LD HL,SPDL
        DEC (HL)
        RET P
        LD A,1                  ; "init_object(player,...)"
        LD (PST),A
        LD (PSPR),A
        LD HL,GRACE
        LD B,INPX-GRACE
        XOR A
.clear: LD (HL),A
        INC HL
        DJNZ .clear
        INC A
        LD (PSPR),A
        LD A,(MAXDJ)
        LD (DJUMP),A
        LD A,80H
        LD (PRX),A
        LD (PRY),A
        JR HAIRINIT
.up:    LD A,C
        ADD A,16
        LD C,A
        LD A,(PY)
        CP C
        RET NC
        LD A,1
        LD (SPST),A
        LD A,3
        LD (SPDL),A
        RET
.fall:  LD HL,(VY)
        LD DE,128
        ADD HL,DE
        LD (VY),HL
        BIT 7,H
        RET NZ
        LD A,H
        OR L
        RET Z
        LD A,(SPDL)
        OR A
        JR Z,.drop
        DEC A
        LD (SPDL),A
        LD HL,0
        LD (VY),HL
        RET
.drop:  LD A,(PY)
        CP C
        RET C
        RET Z
        LD A,C
        LD (PY),A
        LD HL,0
        LD (VY),HL
        LD A,2
        LD (SPST),A
        LD A,5
        LD (SPDL),A
        LD (SHAKE),A
        SFX SFX5
        LD A,(PX)
        LD D,A
        LD A,C
        ADD A,4
        LD E,A
        JP PUFF

; OR of the attributes under the hitbox. D, E = biased left, top of the
; 6 x 5 box. Keeps DE.
TILEOR: LD A,E
        RLCA
        RLCA
        AND 3
        OR ATTR>>8
        LD H,A
        LD A,E
        ADD A,A
        ADD A,A
        AND 0E0H
        LD L,A
        LD A,D
        RRCA
        RRCA
        RRCA
        AND 1FH
        OR L
        LD L,A
        LD C,(HL)
        LD A,D
        AND 7
        CP 3
        LD B,0
        JR C,.narrow
        INC B
        INC L
        LD A,(HL)
        OR C
        LD C,A
        DEC L
.narrow:
        LD A,E
        AND 7
        CP 4
        LD A,C
        RET C
        PUSH DE
        LD DE,32
        ADD HL,DE
        POP DE
        OR (HL)
        DEC B
        RET NZ
        INC L
        OR (HL)
        RET

; "is_solid": D, E = signed offsets. NZ = solid.
SOLID:  LD A,(PX)
        INC A
        ADD A,D
        LD D,A
        LD A,E
        OR A
        JP M,.tiles
        JR Z,.tiles
        LD A,(NPLAT)
        OR A
        JR Z,.tiles
        PUSH DE                 ; on a platform, but not inside one
        LD E,0
        CALL .plats
        POP DE
        JR C,.tiles
        PUSH DE
        CALL .plats
        POP DE
        JR NC,.tiles
        OR 1
        RET
.tiles: LD A,(PY)
        ADD A,3
        ADD A,E
        LD E,A
        CALL TILEOR
        AND 1
        RET NZ
        LD A,(FWA)
        OR A
        RET Z
        LD A,(FWX)
        LD B,A
        LD A,D
        SUB B
        ADD A,5
        CP 21
        JR NC,.free
        LD A,(FWY)
        LD B,A
        LD A,E
        SUB B
        ADD A,4
        CP 20
        JR NC,.free
        OR 1
        RET
.free:  XOR A
        RET
; Carry = the box at x D, y offset E overlaps a platform
.plats: LD A,(PY)
        ADD A,3+4
        ADD A,E
        LD C,A
        LD A,D
        ADD A,5
        LD D,A
        LD A,(NPLAT)
        LD B,A
        LD HL,PLATS+1
.next:  LD A,C
        SUB (HL)
        CP 12
        JR NC,.no
        DEC L
        LD A,D
        SUB (HL)
        INC L
        CP 21
        RET C
.no:    INC L
        INC L
        INC L
        INC L
        DJNZ .next
        OR A
        RET

; "is_ice": D, E = signed offsets. NZ = ice.
ICE:    LD A,(PX)
        INC A
        ADD A,D
        LD D,A
        LD A,(PY)
        ADD A,3
        ADD A,E
        LD E,A
        CALL TILEOR
        AND 10H
        RET

; HL = "appr"(HL, DE, BC), signed
APPR:   PUSH HL
        XOR A
        SBC HL,DE               ; value - target; the ranges cannot overflow
        JP M,.up
        OR A
        SBC HL,BC
        POP HL
        JR C,.target
        XOR A
        SBC HL,BC
        RET
.up:    ADD HL,BC
        BIT 7,H
        POP HL
        JR Z,.target
        ADD HL,BC
        RET
.target:
        LD H,D
        LD L,E
        RET

; "move_x": C = signed amount, B = 0 for the start value 0, 1 for 1.
; With start 0 the original checks and moves abs(amount)+1 times.
MOVEX:  LD A,C
        OR A
        LD D,0
        JR Z,.count
        INC D
        OR A
        JP P,.count
        NEG
        DEC D
        DEC D
.count: INC A
        SUB B
        RET Z
        LD B,A
.step:  PUSH BC
        PUSH DE
        LD E,0
        CALL SOLID
        POP DE
        POP BC
        JR NZ,.hit
        LD A,(PX)
        ADD A,D
        LD (PX),A
        DJNZ .step
        RET
.hit:   LD HL,0
        LD (VX),HL
        LD A,80H
        LD (PRX),A
        RET

; "move_y": C = signed amount
MOVEY:  LD A,C
        OR A
        LD E,0
        JR Z,.count
        INC E
        OR A
        JP P,.count
        NEG
        DEC E
        DEC E
.count: INC A
        LD B,A
.step:  PUSH BC
        PUSH DE
        LD D,0
        CALL SOLID
        POP DE
        POP BC
        JR NZ,.hit
        LD A,(PY)
        ADD A,E
        LD (PY),A
        DJNZ .step
        RET
.hit:   LD HL,0
        LD (VY),HL
        LD A,80H
        LD (PRY),A
        RET

; HL = speed A (signed, -1, 0, 1) * 256
        MACRO SIGN256
        LD H,A
        LD L,0
        ENDM

PLAYUPD:
        LD A,(PRX)              ; "move"
        LD E,A
        LD D,0
        LD HL,(VX)
        ADD HL,DE
        LD A,L
        LD (PRX),A
        LD C,H
        LD B,0
        CALL MOVEX
        LD A,(PRY)
        LD E,A
        LD D,0
        LD HL,(VY)
        ADD HL,DE
        LD A,L
        LD (PRY),A
        LD C,H
        CALL MOVEY

        LD A,(KEYS)
        LD C,0
        BIT K_L,A
        JR Z,.i1
        DEC C
.i1:    BIT K_R,A
        JR Z,.i2
        LD C,1
.i2:    LD A,C
        LD (INPX),A

        CALL SPIKES
        JP NZ,KILL
        LD A,(PY)               ; "bottom death"
        CP 161
        JP NC,KILL

        LD DE,1
        CALL SOLID
        JR Z,.air
        LD A,1
.air:   LD (ONG),A
        LD B,A
        LD A,(WASG)
        CPL
        AND B
        JR Z,.land
        LD A,(PX)
        LD D,A
        LD A,(PY)
        ADD A,4
        LD E,A
        CALL PUFF
.land:
        LD A,(KEYS)             ; jump buffer
        AND 1<<K_J
        LD B,A
        LD A,(PJUMP)
        CPL
        AND B
        LD A,B
        LD (PJUMP),A
        LD HL,JBUF
        JR Z,.nojump
        LD (HL),4
        JR .j1
.nojump:
        LD A,(HL)
        OR A
        JR Z,.j1
        DEC (HL)
.j1:    LD A,(KEYS)             ; C = dash pressed in this update
        AND 1<<K_X
        LD B,A
        LD A,(PDASH)
        CPL
        AND B
        LD C,A
        LD A,B
        LD (PDASH),A
        LD HL,GRACE
        LD A,(ONG)
        OR A
        JR Z,.nogr
        LD (HL),6
        LD A,(DJUMP)
        LD B,A
        LD A,(MAXDJ)
        CP B
        JR Z,.full2
        PSFX SFX54
.full2: LD (DJUMP),A
        JR .g1
.nogr:  LD A,(HL)
        OR A
        JR Z,.g1
        DEC (HL)
.g1:    LD HL,DASHE
        DEC (HL)
        LD A,(HL)               ; stay below zero
        CP 80H
        JR NZ,.g2
        INC (HL)
.g2:    LD A,(DASHT)
        DEC A
        CP 128
        JR NC,.normal

        LD (DASHT),A            ; dashing
        CALL PUFFHERE
        LD HL,(VX)
        LD DE,(DTX)
        LD BC,(DAX)
        CALL APPR
        LD (VX),HL
        LD HL,(VY)
        LD DE,(DTY)
        LD BC,(DAY)
        CALL APPR
        LD (VY),HL
        JP ANIMATE

.normal:
        PUSH BC
        LD HL,(VX)              ; run
        BIT 7,H
        LD DE,256
        JR Z,.pos
        LD DE,10000H-256
        PUSH HL
        ADD HL,DE
        LD BC,512
        ADD HL,BC               ; vx + 256 >= 0: not faster than a run
        BIT 7,H
        POP HL
        JR Z,.run
        JR .brake
.pos:   PUSH HL
        OR A
        SBC HL,DE
        POP HL
        JR C,.run
        JR Z,.run
.brake: LD BC,38
        JR .setx
.run:   LD A,(INPX)
        LD D,A
        LD E,0
        LD BC,102
        LD A,(ONG)
        OR A
        JR Z,.setx
        LD BC,154
        PUSH HL
        PUSH DE
        PUSH BC
        LD DE,1
        CALL ICE
        POP BC
        POP DE
        POP HL
        JR Z,.setx
        LD BC,13
.setx:  CALL APPR
        LD (VX),HL
        LD A,H
        OR L
        JR Z,.face
        LD A,H
        RLCA
        AND 1
        LD (FLIP),A
.face:
        LD DE,512               ; fall, or slide down a wall
        LD A,(INPX)
        OR A
        JR Z,.fall
        LD D,A
        LD E,0
        PUSH DE
        CALL SOLID
        POP DE
        JR Z,.free
        CALL ICE
        JR NZ,.free
        CALL RND
        CP 51
        JR NC,.slide
        LD A,(INPX)
        CALL PUFFSIDE
.slide: LD DE,102
        JR .fall
.free:  LD DE,512
.fall:  LD A,(ONG)
        OR A
        JR NZ,.nofall
        LD HL,(VY)
        LD BC,54                ; 0.21 is 53.76/256: 54, 54, 54, 53
        LD A,(STEPS)
        AND 3
        JR NZ,.g54
        DEC C
.g54:
        PUSH HL
        PUSH DE
        LD DE,38                ; half gravity at the top of a jump
        ADD HL,DE
        LD DE,77
        OR A
        SBC HL,DE
        POP DE
        POP HL
        JR NC,.grav
        LD C,27
.grav:  CALL APPR
        LD (VY),HL
.nofall:
        LD A,(JBUF)
        OR A
        JR Z,.nojmp
        LD A,(GRACE)
        OR A
        JR Z,.wall
        XOR A
        LD (JBUF),A
        LD (GRACE),A
        LD HL,10000H-512
        LD (VY),HL
        LD A,(PX)
        LD D,A
        LD A,(PY)
        ADD A,4
        LD E,A
        CALL PUFF
        PSFX SFX1
        JR .nojmp
.wall:  LD DE,0FD00H            ; "wall_dir"
        CALL SOLID
        LD A,0FFH
        JR NZ,.wj
        LD DE,0300H
        CALL SOLID
        JR Z,.nojmp
        LD A,1
.wj:    LD B,A
        PSFX SFX2
        XOR A
        LD (JBUF),A
        LD HL,10000H-512
        LD (VY),HL
        LD A,B
        ADD A,A
        NEG
        SIGN256
        LD (VX),HL
        LD A,B
        ADD A,A
        ADD A,B
        LD D,A
        LD E,0
        PUSH BC
        CALL ICE
        POP BC
        LD A,B
        CALL Z,PUFFSIDE
.nojmp:
        POP BC
        LD A,C
        OR A
        JP Z,ANIMATE
        LD HL,DJUMP
        LD A,(HL)
        OR A
        JR NZ,.dash
        PSFX SFX9
        CALL PUFFHERE
        JP ANIMATE
.dash:  DEC (HL)
        PSFX SFX3
        CALL PUFFHERE
        LD A,4
        LD (DASHT),A
        LD A,1
        LD (DASHED),A
        LD A,10
        LD (DASHE),A
        LD A,2
        LD (FREEZE),A
        LD A,6
        LD (SHAKE),A
        LD A,(KEYS)
        LD C,0
        BIT K_D,A
        JR Z,.v1
        INC C
.v1:    BIT K_U,A
        JR Z,.v2
        LD C,0FFH
.v2:    LD A,(INPX)
        LD B,A
        OR C
        JR NZ,.dir
        LD A,(FLIP)             ; no direction: one pixel forward
        OR A
        LD A,1
        JR Z,.fwd
        LD A,0FFH
.fwd:   SIGN256
        LD (VX),HL
        LD HL,0
        LD (VY),HL
        JR .target
.dir:   LD DE,1280
        LD A,B
        OR A
        JR Z,.full
        LD A,C
        OR A
        JR Z,.full
        LD DE,905
.full:  LD A,B
        CALL SIGNED
        LD (VX),HL
        LD A,C
        CALL SIGNED
        LD (VY),HL
.target:
        LD DE,512
        LD HL,(VX)
        CALL SIGNOF
        CALL SIGNED
        LD (DTX),HL
        LD HL,(VY)
        CALL SIGNOF
        CP 0FFH
        JR NZ,.t1
        LD DE,384
.t1:    CALL SIGNED
        LD (DTY),HL
        LD DE,384
        LD HL,(VY)
        LD A,H
        OR L
        JR Z,.t2
        LD DE,272
.t2:    LD (DAX),DE
        LD DE,384
        LD HL,(VX)
        LD A,H
        OR L
        JR Z,.t3
        LD DE,272
.t3:    LD (DAY),DE

ANIMATE:
        LD HL,SOFF
        INC (HL)
        LD A,(ONG)
        OR A
        JR NZ,.ground
        LD A,(INPX)
        LD D,A
        LD E,0
        CALL SOLID
        LD A,5
        JR NZ,.set
        LD A,3
        JR .set
.ground:
        LD A,(KEYS)
        LD B,A
        LD A,6
        BIT K_D,B
        JR NZ,.set
        INC A
        BIT K_U,B
        JR NZ,.set
        LD HL,(VX)
        LD A,H
        OR L
        LD A,1
        JR Z,.set
        LD A,B
        AND 1<<K_L | 1<<K_R
        LD A,1
        JR Z,.set
        LD A,(SOFF)
        RRCA
        RRCA
        AND 3
        INC A
.set:   LD (PSPR),A
        LD A,(PY)               ; next room above the top
        CP 28
        JR NC,.stay
        LD A,(ROOM)
        CP NROOMS-1
        JR NC,.stay
        ADD A,2
        LD (NEXTRM),A
.stay:  LD A,(ONG)
        LD (WASG),A
        RET

; HL = DE with sign A (-1, 0, 1)
SIGNED: LD HL,0
        OR A
        RET Z
        JP M,.neg
        LD H,D
        LD L,E
        RET
.neg:   OR A
        SBC HL,DE
        RET

; A = sign of HL
SIGNOF: LD A,H
        OR L
        RET Z
        LD A,H
        RLCA
        LD A,1
        RET NC
        LD A,0FFH
        RET

PUFFHERE:
        LD A,(PX)
        LD D,A
        LD A,(PY)
        LD E,A
        PUSH BC
        CALL PUFF
        POP BC
        RET
; Smoke beside the player; A = direction
PUFFSIDE:
        LD B,A
        ADD A,A
        ADD A,B
        ADD A,A
        LD B,A
        LD A,(PX)
        ADD A,B
        LD D,A
        LD A,(PY)
        LD E,A
        JP PUFF

; "spikes_at": NZ = dead
SPIKES: LD A,(PX)
        INC A
        LD D,A
        LD A,(PY)
        ADD A,3
        LD E,A
        CALL TILEOR
        AND 0E8H
        RET Z
        LD C,A
        BIT 5,C                 ; 17, pointing up
        JR Z,.s1
        LD A,(VY+1)
        RLCA
        JR C,.s1
        LD A,E
        ADD A,4
        AND 7
        CP 6
        JR NC,.dead
.s1:    BIT 6,C                 ; 27, pointing down
        JR Z,.s2
        LD HL,(VY)
        CALL SIGNOF
        DEC A
        JR Z,.s2
        LD A,E
        AND 7
        CP 3
        JR C,.dead
.s2:    BIT 7,C                 ; 43, on a wall to the left
        JR Z,.s3
        LD HL,(VX)
        CALL SIGNOF
        DEC A
        JR Z,.s3
        LD A,D
        AND 7
        CP 3
        JR C,.dead
.s3:    BIT 3,C                 ; 59, on a wall to the right
        JR Z,.live
        LD A,(VX+1)
        RLCA
        JR C,.live
        LD A,D
        ADD A,5
        AND 7
        CP 6
        JR NC,.dead
.live:  XOR A
        RET
.dead:  OR 1
        RET

; The part of "player.draw" that changes the game: screen limits and hair.
HAIRUPD:
        LD A,(PST)
        CP 2
        RET Z
        LD A,(PX)               ; "clamp in screen"
        CP 31
        LD B,31
        JR C,.clamp
        CP 154
        JR C,.inside
        LD B,153
.clamp: LD A,B
        LD (PX),A
        LD HL,0
        LD (VX),HL
.inside:
        LD A,(FLIP)             ; "draw_hair"
        OR A
        LD B,2
        JR Z,.right
        LD B,6
.right: LD A,(PX)
        ADD A,B
        LD H,A
        LD L,0
        LD (LASTX),HL
        LD A,(KEYS)
        BIT K_D,A
        LD B,3
        JR Z,.up
        INC B
.up:    LD A,(PY)
        ADD A,B
        LD H,A
        LD (LASTY),HL
        LD IX,HAIR
        LD B,5
.hair:  PUSH BC
        LD HL,(LASTX)
        LD E,(IX+0)
        LD D,(IX+1)
        CALL FOLLOW
        LD (IX+0),L
        LD (IX+1),H
        LD (LASTX),HL
        LD HL,(LASTY)
        LD DE,128
        ADD HL,DE
        LD E,(IX+2)
        LD D,(IX+3)
        CALL FOLLOW
        LD (IX+2),L
        LD (IX+3),H
        LD (LASTY),HL
        LD DE,4
        ADD IX,DE
        POP BC
        DJNZ .hair
        RET

PLAYERDRAW:
        LD A,(PST)
        CP 2
        RET Z
        LD IY,S_PL
        LD IX,HAIR
        CALL HAIRCOL
        ADD A,A
        ADD A,A
        ADD A,A
        LD (.colour+1),A
        LD B,5
.hair:  PUSH BC
        PUSH IX
        LD A,B                  ; the first two are large
        LD HL,HAIRSPR
        CP 4
        JR NC,.big
        LD HL,HAIRSPR+4
.big:
.colour: LD DE,0                ; 8 bytes for each colour
        ADD HL,DE
        LD B,(IX+1)
        LD C,(IX+3)
        CALL DRAW
        POP IX
        LD DE,4
        ADD IX,DE
        POP BC
        DJNZ .hair
        CALL HAIRCOL
        LD C,A
        CP 1
        LD A,0
        JR NZ,.red
        LD A,14
.red:   LD B,A
        LD A,(FLIP)
        OR A
        LD A,B
        JR Z,.noflip
        ADD A,7
.noflip:
        LD B,A
        LD A,(PSPR)
        DEC A
        ADD A,B
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        LD DE,PLSPR
        ADD HL,DE
        LD A,(PX)
        LD B,A
        LD A,C
        SUB 2
        JR C,.ready
        LD A,HAIRWHITE
        JR Z,.other
        LD A,HAIRGREEN
.other: CALL RECOLOUR
.ready: LD A,(PY)
        LD C,A
        JP DRAW

; HL = DE + (HL - DE)/1.5
FOLLOW: OR A
        SBC HL,DE
        PUSH DE
        SRA H                   ; 1/2 + 1/8 + 1/32 + 1/128 = 0.664
        RR L
        LD D,H
        LD E,L
        REPT 3
        SRA D
        RR E
        SRA D
        RR E
        ADD HL,DE
        ENDR
        POP DE
        ADD HL,DE
        RET
