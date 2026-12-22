; Celeste Classic for the TVC: two-room prototype.
;
; Translated by hand from the Lua in the PICO-8 cartridge. Names in quotes
; refer to its functions. Coordinates are biased by 32 so that positions just
; outside the room stay unsigned; speeds and remainders are 8.8 fixed point.
;
; Memory while the game runs (port 02H = 90H: U0, U1, VID, U3)
;   0038H  interrupt handler      0100H  lookup tables     0400H  variables
;   19EFH  program and graphics   7000H  cloud coverage    8000H  video RAM
;   C000H  background + clouds    E000H  composed picture

MASKT   EQU 0100H               ; bits of the background a sprite byte keeps
CLOUDT  EQU 0200H               ; byte with empty pixels turned to cloud
UNCLT   EQU 0300H               ; byte with cloud pixels emptied
VARS    EQU 0400H
SLOTS   EQU 0500H               ; screen rectangles, 8 bytes each
SNOW    EQU 0600H               ; 8 bytes each
SNLIST1 EQU 0700H               ; cell lists
SNLIST2 EQU 1200H
SINLO   EQU 1000H               ; sine * 256, low and high bytes
CLOUDS  EQU 0800H               ; 9 bytes each
PLATT   EQU 0900H               ; per platform: 16 tile columns with terrain
CLDBASE EQU 0B00H               ; cloud speeds as in the original
SNBASE  EQU 0B40H               ; snow speed and phase step, three bytes each
PLATS   EQU 0A00H               ; x, y, remainder, flags (7 left, 6 still)
SMOKE   EQU 0A40H               ; age, x, y, rem x, rem y, speed x, flip, -
DEADP   EQU 0A80H               ; x, y, speed x, speed y (words)
ATTR    EQU 0C00H               ; 32 x 32 tile attributes with a border
STACK   EQU 1900H

NSNOW   EQU 25
NCLOUD  EQU 17
CROWDED EQU 4                   ; platforms that make a room crowded
NCROWD  EQU 8                   ; clouds in a crowded room
BUSY    EQU 2                   ; puffs that make the clouds give way
NSMOKE  EQU 8
NSLOT   EQU 29
S_PL    EQU SLOTS               ; player and hair
S_PF    EQU SLOTS+8             ; ten platforms
S_FR    EQU SLOTS+88
S_SM    EQU SLOTS+96
S_DP    EQU SLOTS+160           ; eight death particles
S_FW    EQU SLOTS+224           ; broken fake wall

FRAMES  EQU VARS+0              ; TV frames since the last update started
ROOM    EQU VARS+1
PENDING EQU VARS+2              ; a composed picture waits for the blit
NEXTRM  EQU VARS+3
FREEZE  EQU VARS+4
SHAKE   EQU VARS+5
DELAYR  EQU VARS+6              ; "delay_restart"
SEED    EQU VARS+7
KEYS    EQU VARS+9              ; bits: 0 L, 1 R, 2 U, 3 D, 4 jump, 5 dash
TESTKEY EQU VARS+10             ; ORed into KEYS by the test scripts
DASHED  EQU VARS+11             ; "has_dashed"
NPLAT   EQU VARS+12
SNLEFT  EQU VARS+13
DPT     EQU VARS+14             ; death particle time
SMKNEXT EQU VARS+15
TICKS   EQU VARS+16             ; update counter for the tests (word)
SLIPS   EQU VARS+18             ; updates that missed their two frames (word)
SPAWNX  EQU VARS+20
SPAWNY  EQU VARS+21
GOTFR   EQU VARS+22             ; fruit taken, one byte per room
; Player
PST     EQU VARS+32             ; 0 spawning, 1 playing, 2 dead
PX      EQU VARS+33
PY      EQU VARS+34
PRX     EQU VARS+35             ; remainder + 0.5
PRY     EQU VARS+36
VX      EQU VARS+37
VY      EQU VARS+39
FLIP    EQU VARS+41
GRACE   EQU VARS+42
JBUF    EQU VARS+43
DJUMP   EQU VARS+44
DASHT   EQU VARS+45
DASHE   EQU VARS+46
DTX     EQU VARS+47
DTY     EQU VARS+49
DAX     EQU VARS+51
DAY     EQU VARS+53
ONG     EQU VARS+55
WASG    EQU VARS+56
PJUMP   EQU VARS+57
PDASH   EQU VARS+58
SOFF    EQU VARS+59
PSPR    EQU VARS+60             ; sprite number 1-7
SPST    EQU VARS+61             ; "player_spawn" state and delay
SPDL    EQU VARS+62
INPX    EQU VARS+63
HAIR    EQU VARS+64             ; five x, y pairs (words)
LASTX   EQU VARS+84
LASTY   EQU VARS+86
; Fruit
FST     EQU VARS+88             ; 0 none, 1 flying fruit, 2 fruit
FX      EQU VARS+89
FY      EQU VARS+90
FSTART  EQU VARS+91
FRY     EQU VARS+92
FVY     EQU VARS+93
FFLY    EQU VARS+95
FPHASE  EQU VARS+96             ; word, high byte is the sine index
; Fake wall
FWA     EQU VARS+98
FWX     EQU VARS+99
FWY     EQU VARS+100
FWGONE  EQU VARS+101
WALLT   EQU VARS+102            ; tile column, row

SNCUR   EQU VARS+104            ; page of the cell list, then its length
SNCNT   EQU VARS+105
SNOLD   EQU VARS+106
SNOCNT  EQU VARS+107
SNSP    EQU VARS+108
SNPTR   EQU VARS+110
NCLOUDS EQU VARS+112
PUFFS   EQU VARS+113            ; smoke puffs on the screen
CLDHALF EQU VARS+114            ; clouds move in alternate updates
SYNCX   EQU VARS+115            ; CRTC R2 for the next picture
SPD30   EQU VARS+116            ; 1 = original speed, 0 = one step a picture
PSPEED  EQU VARS+117            ; the speed key was down
BORDT   EQU VARS+118            ; time left for the border to show the choice
STEPC   EQU VARS+119            ; time owed to the game, in fifths of a step
DRAWF   EQU VARS+120            ; a step wants a new picture
PLFRESH EQU VARS+121            ; no platform step since the last picture
STEPS   EQU VARS+122            ; logic steps, for gravity and tests (word)

K_L     EQU 0
K_R     EQU 1
K_U     EQU 2
K_D     EQU 3
K_J     EQU 4
K_X     EQU 5

        BASIC_START
        DI
        LD SP,STACK
        LD A,90H
        LD (0003H),A
        OUT (02H),A
        LD A,82H                ; 16 colours, no sound
        OUT (06H),A
        XOR A
        OUT (05H),A
        OUT (00H),A
        LD HL,0400H             ; clear variables
        LD DE,0401H
        LD BC,0BFFH
        LD (HL),A
        LDIR
        LD HL,CRTC
        LD B,(CRTCEND-CRTC)/2
.crtc:  LD A,(HL)
        INC HL
        OUT (70H),A
        LD A,(HL)
        INC HL
        OUT (71H),A
        DJNZ .crtc
        LD HL,INTSRC
        LD DE,0038H
        LD BC,INTEND-INTSRC
        LDIR
        CALL TABLES
        LD HL,1234H
        LD (SEED),HL
        LD A,75
        LD (SYNCX),A
        CALL SNOWINIT
        CALL CLOUDINIT
        CALL SAVESPEED
        LD A,1
        LD (SPD30),A
        CALL SETSPEED
        IM 1
        OUT (07H),A
        EI
        XOR A
        CALL LOADROOM

; One pass per game update. The blit starts right after the frame interrupt
; at the end of the picture.
MAIN:   LD HL,FRAMES
        LD A,(HL)
        CP 3
        JR C,.wait
        PUSH HL
        LD HL,(SLIPS)
        INC HL
        LD (SLIPS),HL
        POP HL
.wait:  LD A,(HL)
        CP 2
        JR C,.wait
        LD (HL),0
        LD B,A                  ; a TV frame is worth 3/5 of a step
        ADD A,A
        ADD A,B
        LD HL,STEPC
        ADD A,(HL)
        CP 15                   ; two steps a picture at most
        JR C,.owed
        LD A,14
.owed:  LD (HL),A
FRAME:  LD A,2                  ; shake between two pictures
        OUT (70H),A
        LD A,(SYNCX)
        OUT (71H),A
        LD A,(PENDING)
        OR A
        CALL NZ,BLITALL
BLITTED: CALL READKEYS
        CALL TICK
        LD HL,(TICKS)
        INC HL
        LD (TICKS),HL
DONE:   JP MAIN

INTSRC: PUSH AF
        OUT (07H),A
        LD A,(FRAMES)
        INC A
        LD (FRAMES),A
        POP AF
        EI
        RET
INTEND:

; 256 visible lines: 64 rows of 4, sync two rows later than the firmware,
; interrupt on the last visible character.
CRTC:   DB 0,99, 1,64, 2,75, 3,32H, 4,77, 5,2, 6,64, 7,68, 8,0, 9,3
        DB 10,3, 11,3, 12,0, 13,0, 14,0FH, 15,0FFH
CRTCEND:

READKEYS:
        LD C,0
        LD A,8                  ; cursor keys and joystick
        CALL .row
        LD B,A
        LD A,9
        CALL .row
        OR B
        LD B,A
        BIT 6,B
        JR Z,.k1
        SET K_L,C
.k1:    BIT 5,B
        JR Z,.k2
        SET K_R,C
.k2:    BIT 1,B
        JR Z,.k3
        SET K_U,C
.k3:    BIT 2,B
        JR Z,.k4
        SET K_D,C
.k4:    BIT 3,B                 ; fire
        JR Z,.k5
        SET K_J,C
.k5:    BIT 4,B                 ; accelerator
        JR Z,.k6
        SET K_X,C
.k6:    LD A,6                  ; C jumps, X dashes, as on PICO-8
        CALL .row
        LD B,A
        BIT 1,B
        JR Z,.k7
        SET K_J,C
.k7:    BIT 2,B
        JR Z,.k8
        SET K_X,C
.k8:    LD A,(TESTKEY)
        OR C
        LD (KEYS),A

        LD HL,BORDT             ; end of the border signal
        LD A,(HL)
        OR A
        JR Z,.speed
        DEC (HL)
        JR NZ,.speed
        XOR A
        OUT (00H),A
.speed: LD A,2                  ; T changes the speed
        CALL .row
        AND 1
        LD HL,PSPEED
        LD B,(HL)
        LD (HL),A
        RET Z
        DEC B
        RET Z
        LD HL,SPD30
        LD A,(HL)
        XOR 1
        LD (HL),A
        LD A,88H                ; red: slower
        JR Z,.border
        LD A,0A0H               ; green: original speed
.border:
        OUT (00H),A
        LD A,12
        LD (BORDT),A
        JP SETSPEED
.row:   OUT (03H),A
        IN A,(58H)
        CPL
        RET

; Logic steps for one picture, then the picture. The original makes 30 steps
; a second and there are 49.8 TV frames, so at the original speed each frame
; is worth 3/5 of a step: every fifth picture gets two, and a late picture
; is made up for.
TICK:   XOR A
        LD (DRAWF),A
        CALL STEP
        RET C
        LD A,(SPD30)
        OR A
        JR Z,.draw
        LD HL,STEPC
        LD A,(HL)
        SUB 5
        LD (HL),A
        CP 5
        JR C,.draw
        SUB 5
        LD (HL),A
        CALL STEP
        RET C
.draw:  LD A,(DRAWF)
        OR A
        RET Z
        JP DRAWALL

; "_update" and the parts of "_draw" that change the game. Carry = a room was
; loaded and is already on the screen.
STEP:   LD HL,(STEPS)
        INC HL
        LD (STEPS),HL
        LD A,(FREEZE)
        OR A
        JR Z,.run
        DEC A
        LD (FREEZE),A
        RET NZ
        JR .shown
.run:   LD HL,SHAKE
        LD A,(HL)
        OR A
        JR Z,.still
        DEC (HL)
        LD C,75
        JR Z,.setx
        CALL RND                ; one byte is two pixels: -1, 0, or 1
        AND 3
        CP 3
        JR NZ,.sh
        LD A,1
.sh:    ADD A,74
        LD C,A
.setx:  LD A,C
        LD (SYNCX),A
.still: LD HL,DELAYR
        LD A,(HL)
        OR A
        JR Z,.objs
        DEC (HL)
        JR NZ,.objs
        LD A,(FWGONE)           ; a broken wall has to be put back
        OR A
        JR Z,.reset
        LD A,(ROOM)
        JR .load
.reset: CALL ROOMOBJS
.objs:  CALL PLATUPD
        CALL FRUITUPD
        CALL WALLUPD
        CALL PLAYERUPD
        CALL SMOKEUPD
        LD A,(NEXTRM)
        OR A
        JR Z,.same
        LD A,(ROOM)
        XOR 1
.load:  CALL LOADROOM
        SCF
        RET
.same:  LD A,(FREEZE)
        OR A
        RET NZ
.shown: CALL HAIRUPD
        CALL DEADUPD
        LD A,1
        LD (DRAWF),A
        OR A
        RET

DRAWALL:
        CALL CLOUDUPD
        CALL ERASEALL
        CALL PLATDRAW
        CALL FRUITDRAW
        CALL PLAYERDRAW
        CALL SMOKEDRAW
        CALL SNOWDRAW
        CALL DEADDRAW
        LD A,1
        LD (PENDING),A
        LD (PLFRESH),A
        RET

RND:    PUSH HL
        LD HL,(SEED)            ; 16-bit xorshift
        LD A,H
        RRA
        LD A,L
        RRA
        XOR H
        LD H,A
        LD A,L
        RRA
        LD A,H
        RRA
        XOR L
        LD L,A
        XOR H
        LD H,A
        LD (SEED),HL
        POP HL
        RET

        INCLUDE "room.asm"
        INCLUDE "render.asm"
        INCLUDE "effects.asm"
        INCLUDE "player.asm"
        INCLUDE "objects.asm"
        INCLUDE "blit.inc"
        INCLUDE "data.inc"
END:
        ASSERT END <= 7000H, "program overlaps the cloud coverage"
