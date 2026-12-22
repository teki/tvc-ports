; Tables, room loading, and tile cells.

TABLES: LD L,0
.next:  LD C,0                  ; mask: keep the background where empty
        LD E,L                  ; cloud
        LD D,L                  ; no cloud
        LD A,L
        AND 0AAH
        JR NZ,.l1
        LD C,0AAH
        SET 1,E
.l1:    CP 02H
        JR NZ,.l2
        RES 1,D
.l2:    LD A,L
        AND 55H
        JR NZ,.r1
        PUSH AF
        LD A,C
        OR 55H
        LD C,A
        POP AF
        SET 0,E
.r1:    CP 01H
        JR NZ,.r2
        RES 0,D
.r2:    LD H,MASKT>>8
        LD (HL),C
        INC H
        LD (HL),E
        INC H
        LD (HL),D
        INC L
        JR NZ,.next
        LD DE,SINT              ; two pages: the sine in 8.8
        LD HL,SINLO
.sine:  LD A,(DE)
        INC DE
        LD B,A
        ADD A,A
        LD (HL),A
        LD A,B
        RLCA
        SBC A,A
        INC H
        LD (HL),A
        DEC H
        INC L
        JR NZ,.sine
        RET

; A = prototype room index. "load_room"
LOADROOM:
        LD (ROOM),A
        LD HL,ATTR              ; border tiles have no attributes
        LD DE,ATTR+1
        LD BC,03FFH
        LD (HL),0
        LDIR
        LD A,(ROOM)
        ADD A,ROOMS>>8
        LD D,A
        LD E,ROOMS&0FFH
        LD HL,ATTR+4*32+4
        LD C,0                  ; row
.row:   LD B,0                  ; column
.col:   PUSH BC
        PUSH HL
        LD A,(DE)
        INC DE
        PUSH DE
        PUSH AF
        LD E,A
        LD D,0
        PUSH HL
        LD HL,TILEATTR
        ADD HL,DE
        LD A,(HL)
        POP HL
        LD (HL),A
        POP AF
        CALL DRAWCELL
        POP DE
        POP HL
        POP BC
        INC HL
        INC B
        LD A,B
        CP 16
        JR NZ,.col
        PUSH DE
        LD DE,16
        ADD HL,DE
        POP DE
        INC C
        LD A,C
        CP 16
        JR NZ,.row

        CALL OBJPTR             ; the fake wall is part of the background
        LD DE,4
        ADD HL,DE
        LD C,(HL)
        INC HL
        LD B,(HL)
        LD (WALLT),BC           ; column low, row high
        XOR A
        LD (FWA),A
        LD (FWGONE),A
        LD A,C
        INC A
        JR Z,.nowall
        LD A,1
        LD (FWA),A
        LD A,C
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,32
        LD (FWX),A
        LD A,B
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,32
        LD (FWY),A
        LD A,B
        LD B,C
        LD C,A
        LD A,64
        CALL .cell
        INC B
        LD A,65
        CALL .cell
        INC C
        LD A,81
        CALL .cell
        DEC B
        LD A,80
        CALL .cell
.nowall:
        LD HL,0C000H
        LD DE,0E000H
        LD BC,2000H
        LDIR
        LD HL,7000H
        LD DE,7001H
        LD BC,0FFFH
        LD (HL),0
        LDIR
        LD HL,SLOTS             ; nothing on the screen to erase
        LD B,NSLOT
.slot:  LD DE,NOSLOT
        EX DE,HL
        PUSH BC
        LD BC,8
        LDIR
        POP BC
        EX DE,HL
        DJNZ .slot
        CALL SNOWFORGET
        CALL CLOUDFULL
        LD BC,0
        LD DE,4080H
        CALL BLITRECT
        CALL ROOMOBJS
        XOR A
        LD (PENDING),A
        LD (NEXTRM),A
        LD (FRAMES),A
        RET
.cell:  PUSH BC
        CALL DRAWCELL
        POP BC
        RET

; HL = object list of the current room
OBJPTR: LD A,(ROOM)
        ADD A,A
        LD E,A
        LD D,0
        LD HL,ROOMOBJ
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        RET

; Reset the objects without redrawing the tiles.
ROOMOBJS:
        XOR A
        LD (DASHED),A
        LD (PLFRESH),A          ; the platforms jump back
        LD (DELAYR),A
        LD (DPT),A
        LD HL,SMOKE
        LD DE,8
        LD B,NSMOKE
.smk:   LD (HL),A
        ADD HL,DE
        DJNZ .smk
        CALL OBJPTR
        LD A,(HL)
        LD (SPAWNX),A
        INC HL
        LD A,(HL)
        LD (SPAWNY),A
        INC HL
        LD A,(HL)
        LD (FX),A
        INC HL
        LD A,(HL)
        LD (FY),A
        LD (FSTART),A
        INC HL
        PUSH HL
        LD HL,GOTFR
        LD A,(ROOM)
        ADD A,L
        LD L,A
        LD A,(HL)
        POP HL
        OR A
        LD A,0
        JR NZ,.nofr
        LD A,(FX)
        OR A
        JR Z,.nofr
        LD A,1
.nofr:  LD (FST),A
        XOR A
        LD (FFLY),A
        LD (FVY),A
        LD (FVY+1),A
        LD A,80H
        LD (FRY),A
        LD (FPHASE+1),A         ; step = 0.5
        INC HL
        INC HL
        LD A,(HL)
        INC HL
        LD (NPLAT),A
        OR A
        JP Z,SPAWN
        LD B,A
        LD DE,PLATS
        LD C,0
.plat:  PUSH BC
        LDI
        LDI
        LD A,C                  ; spread the updates in which they move; they
        LD (DE),A               ; all have the same speed
        INC DE
        LDI
        POP BC
        LD A,C
        ADD A,26
        LD C,A
        DJNZ .plat

        LD A,(NPLAT)            ; note where terrain hides each platform
        LD B,A
        LD HL,PLATS+1
        LD DE,PLATT
.terr:  PUSH BC
        LD A,(HL)
        PUSH HL
        DEC A                   ; its first row is in the tile row above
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
        ADD A,4
        LD L,A
        LD B,16
.col:   LD C,(HL)
        PUSH HL
        LD A,L
        ADD A,32
        LD L,A
        JR NC,.same
        INC H
.same:  LD A,(HL)
        POP HL
        PUSH AF                 ; bit 1: some of it hidden, bit 2: all of it
        AND C
        AND 2
        ADD A,A
        LD (.all+1),A
        POP AF
        OR C
        AND 2
.all:   OR 0
        LD (DE),A
        INC DE
        INC L
        DJNZ .col
        POP HL
        LD BC,4
        ADD HL,BC
        POP BC
        DJNZ .terr
        JP SPAWN

; Draw tile A into the background at tile column B, row C.
DRAWCELL:
        LD E,A
        LD D,0
        LD HL,TILEIDX
        ADD HL,DE
        LD A,(HL)
        PUSH AF
        LD A,C
        ADD A,A
        ADD A,0C0H
        LD D,A
        LD A,B
        ADD A,A
        ADD A,A
        LD E,A
        POP AF
        LD HL,BLANK
        OR A
        JR Z,.go
        DEC A
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD BC,TILES
        ADD HL,BC
.go:    LD A,8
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
        RET
BLANK:  DS 32
NOSLOT: DB 0,0,0,0, 0FFH,0FFH,0,0
