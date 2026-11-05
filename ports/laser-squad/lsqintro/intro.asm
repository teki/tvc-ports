        ; TVC split-mode intro. rtvc-asm source, assembled with --format cas.
        ; Top 90 lines: 16-color banner. Below: 4-color stars and a bar, then a
        ; 2-color ROM-font scroller that moves one pixel a frame.
        ;
        ; HOW IT WORKS
        ;
        ; Port 06H sets both the video mode (bits 0-1) and a 4-bit DAC sample
        ; (bits 2-5). Two interrupt sources drive it, sharing the IM 1 vector:
        ;
        ; - The CRTC cursor interrupt switches the mode three times a frame.
        ;   Each handler moves the cursor (R14-R15) to the next switch:
        ;
        ;     end of line  91  4-color from line 92 (stars)
        ;     end of line 231  2-color from line 232 (the text)
        ;     end of line 239  16-color for the border and the banner
        ;
        ;   The cursor sits at column 48, so the request comes 98 T into the
        ;   200-T line and the OUT lands in the following horizontal blanking
        ;   however long the interrupted instruction runs. The lines on either
        ;   side of each 4- and 2-color switch are black as well, so a late
        ;   or early switch would not show.
        ;
        ; - The sound timer interrupts every 400 T (two lines) with the next
        ;   sample of the two-voice music, as the old per-line loop did. Each
        ;   cursor handler restarts the timer, so the ticks stay locked to
        ;   the beam, and the tick before a cursor interrupt turns the timer
        ;   interrupt off, so that tick cannot delay the mode switch.
        ;
        ; The main loop is ordinary code. It waits for the frame counter that
        ; the line-239 handler increments, then steps the tune, moves the
        ; stars and shifts the text while the border and banner are shown.
        ;
        ; Space ends the intro: EXIT puts back what START saved and returns
        ; from USR, and the BASIC line goes on to LOAD"LOADER".
        ;
        ; One frame: 157 samples of 400 T (62,800 T, 314 lines).
        ;
        ;   line 239  CUR16: 16-color, load the tune's steps, count the frame; 82 ticks
        ;   line  91  CUR4:  4-color; 69 ticks
        ;   line 231  CUR2:  2-color; 3 ticks
        ;
        ; Registers owned by the interrupt handlers (the main loop must not
        ; touch them):
        ;
        ;   AF'      the last sample and mode written to port 06H
        ;   HL', DE' voice 1, the bass: phase and step (from TUNE)
        ;   IX, BC'  voice 2, the melody: phase and step (from TUNE)
        ;   IYL      the current mode bits, ORed into every sample
        ;   IYH      ticks left before the next cursor interrupt

        BASIC_START

        TEXT EQU 0BA00H            ; video RAM of line 232, the first text row
        LINE90 EQU 9680H           ; video RAM of line 90, below the banner
        SCREEN_END EQU 0BC00H      ; end of the 240-line, 64-byte-a-line screen
        BAR EQU 0B940H             ; line 229; lines 230-231 stay black
        ISR_PAGE EQU 6000H         ; page of the interrupt handlers
        NOTES_HI EQU 61H           ; page of NOTES and FEED
        TUNE_HI EQU 63H            ; page of TUNE
        TEMPO EQU 5                ; frames a TUNE step (a 16th note, 150 bpm)
        TIMER_ON EQU 2FH           ; port 05H: divisor bits 8-11, timer interrupt on
        TIMER_OFF EQU 0FH          ; the same with the timer interrupt off
        STAR_MOVES EQU 35          ; star moves a frame

        ; ------------------------------------------------------------------
        ; Set up the hardware, draw the static picture, then enter the loop.
        ; ------------------------------------------------------------------
START:
        ; Save BASIC's state on its own stack, for the return when Space is
        ; pressed: every register (the handlers use the shadow set, IX and
        ; IY), the firmware's IM 1 entry at 0038H and the cursor address,
        ; which places the firmware's 50 Hz cursor interrupt.
        DI
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        PUSH IX
        PUSH IY
        EXX
        PUSH BC
        PUSH DE
        PUSH HL
        EXX
        EX AF,AF'
        PUSH AF
        EX AF,AF'
        LD (BASIC_SP),SP
        LD HL,(0038H)
        LD (SAVED_IRQ),HL
        LD A,(003AH)
        LD (SAVED_IRQ+2),A
        LD A,14
        OUT (70H),A
        IN A,(71H)
        LD (SAVED_CURSOR+1),A      ; R14, the high byte
        LD A,15
        OUT (70H),A
        IN A,(71H)
        LD (SAVED_CURSOR),A        ; R15, the low byte

        LD SP,7E00H
        LD A,50H
        OUT (02H),A                ; paging: RAM at 0000H, video RAM at 8000H-BFFFH
        XOR A
        OUT (0CH),A                ; video page 0
        OUT (00H),A                ; black border
        OUT (60H),A                ; palette 0: black
        LD A,55H
        OUT (61H),A                ; palette 1: white (stars, text)
        LD A,01H
        OUT (62H),A                ; palette 2: dark blue
        LD A,41H
        OUT (63H),A                ; palette 3: blue (the bar)
        LD A,1
        OUT (06H),A                ; 4-color mode, DAC 0

        ; Sound timer divisor 0FE7H: 4096-4071 = 25 T a step, and an
        ; interrupt every 16 steps, 400 T. The oscillator is not routed to
        ; the amplitude (bit 4 off), so bits 2-5 of port 06H drive the DAC.
        LD A,0E7H
        OUT (04H),A
        LD A,TIMER_OFF
        OUT (05H),A

        ; CRTC: display from video address 0; the cursor (the interrupt) is
        ; one raster line high on raster 3 of a character row, at line 239,
        ; column 48 (59 * 64 + 48 = 0EF0H).
        LD A,10
        OUT (70H),A
        LD A,3
        OUT (71H),A                ; R10 = 3
        LD A,11
        OUT (70H),A
        LD A,3
        OUT (71H),A                ; R11 = 3
        LD A,12
        OUT (70H),A
        XOR A
        OUT (71H),A                ; R12 = 0
        LD A,13
        OUT (70H),A
        XOR A
        OUT (71H),A                ; R13 = 0
        LD A,14
        OUT (70H),A
        LD A,0EH
        OUT (71H),A                ; R14 = 0EH
        LD A,15
        OUT (70H),A
        LD A,0F0H
        OUT (71H),A                ; R15 = 0F0H

        ; Copy the banner to lines 0-89.
        LD HL,BANNER
        LD DE,8000H
        LD BC,5760
        LDIR

        ; Clear lines 90-239.
        LD HL,LINE90
        LD DE,LINE90+1
        LD BC,SCREEN_END-LINE90-1
        XOR A
        LD (HL),A
        LDIR

        ; Draw the bar on line 229 in palette color 3.
        LD HL,BAR
        LD DE,BAR+1
        LD BC,63
        LD A,0FFH
        LD (HL),A
        LDIR

        ; Plot the 32 stars, lines 93-227: one left-hand pixel (80H) at each
        ; STARS address.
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

        ; Start the stars, the tune and the frame counter.
        LD HL,STARS
        LD (STAR_P),HL
        LD IX,0                    ; voice 2 phase
        XOR A
        LD (FRAMES),A
        LD HL,FEEDTAB+1
        LD (FEED_P),HL             ; frame 1 reloads from entry 1
        LD A,0FEH
        LD (PAT_I),A               ; the first step moves on to TUNE+0
        LD A,1
        LD (TICKS),A               ; and comes on the first frame
        EXX
        LD HL,0                    ; voice 1 phase
        LD DE,0                    ; voice 1 step: silent until then
        LD BC,0                    ; voice 2 step
        EXX
        XOR A
        EX AF,AF'                  ; no sample yet

        ; IM 1 jumps to 0038H, in RAM here. The first interrupt is line 239's
        ; cursor; CUR16 then starts the timer.
        LD A,0C3H
        LD (0038H),A               ; JP
        LD HL,CUR16
        LD (0039H),HL
        IM 1
        OUT (07H),A                ; drop a stale request
        EI

        ; ------------------------------------------------------------------
        ; The main loop: one pass a frame, from the end of line 239. The
        ; stars move in the vertical border; the text is shifted before the
        ; beam returns to it at line 232.
        ; ------------------------------------------------------------------
MAIN:
        LD HL,FRAMES
        LD A,(HL)
MAIN_WAIT:
        CP (HL)
        JR Z,MAIN_WAIT             ; until CUR16 counts a frame

        ; Space ends the intro: keyboard row 7, bit 5, active low. The top
        ; half of port 03H keeps the firmware's value from its mirror.
        LD A,(0B11H)
        AND 0F0H
        OR 07H
        OUT (03H),A
        IN A,(58H)
        BIT 5,A
        JP Z,EXIT

        ; Load the next scroller feed byte into FEED+(FRAMES & 7) from
        ; FEEDTAB, one entry a frame, round and round. Each FEED byte
        ; supplies eight frames of new pixels to one text row, so one reload
        ; a frame keeps all eight rows fed (see feed_bytes() in build.py).
        ; FEEDTAB's length is a multiple of 8, so entry and FRAMES stay in
        ; step.
        LD HL,(FEED_P)
        LD E,(HL)                  ; E = this frame's feed byte
        INC HL
        PUSH HL
        LD BC,FEEDTAB_END
        OR A
        SBC HL,BC                  ; past the end?
        POP HL
        JR NZ,FEED_NEXT
        LD HL,FEEDTAB              ; yes: from the start of the message
FEED_NEXT:
        LD (FEED_P),HL
        LD A,(FRAMES)
        AND 7
        OR FEED-NOTES
        LD L,A
        LD H,NOTES_HI              ; HL = FEED+(FRAMES & 7)
        LD (HL),E

        CALL TUNE_STEP

        ; Erase a star, move it one byte (four pixels) left, wrapping within
        ; its line, and draw it again. STAR_P walks round the 32 stars.
        LD HL,(STAR_P)
        LD B,STAR_MOVES
STAR_MOVE:
        LD E,(HL)
        INC L
        LD D,(HL)                  ; DE = the star's video RAM address
        XOR A
        LD (DE),A                  ; erase it
        LD A,E
        AND 63                     ; at the left edge?
        JR Z,STAR_WRAP
        DEC E                      ; no: one byte left
        JR STAR_DRAW
STAR_WRAP:
        LD A,E
        OR 63                      ; yes: to the right edge of the same line
        LD E,A
STAR_DRAW:
        LD A,80H
        LD (DE),A                  ; draw it
        LD (HL),D
        DEC L
        LD (HL),E                  ; store the new address
        INC L
        INC L
        LD A,L
        AND 63                     ; next star, wrapping after 32
        LD L,A
        DJNZ STAR_MOVE
        LD (STAR_P),HL

        ; Shift the text one pixel left. It is 8 rows of 64 bytes at TEXT,
        ; shown in 2-color mode: 8 pixels a byte, bit 7 on the left. RL (HL)
        ; on each byte from right to left moves the byte's top bit through
        ; the carry into the bottom bit of the byte on its left. The
        ; rightmost byte's carry comes from SLA on the row's FEED byte.
        ; The interrupt handlers keep their flags in AF', so the carry
        ; survives them.
        LD HL,TEXT+511             ; last byte of the bottom text row
        LD DE,FEED                 ; FEED+0 feeds row 7, FEED+7 row 0
        LD B,8
SCROLL_ROW:
        EX DE,HL
        SLA (HL)                   ; carry = the row's next pixel
        INC L                      ; the next row's FEED byte
        EX DE,HL
        REPT 64
        RL (HL)
        DEC HL                     ; DEC HL also crosses BB00H to BAFFH
        ENDR
        DEC B
        JP NZ,SCROLL_ROW
        JP MAIN

        ; Step the tune, once a frame from the main loop. Every TEMPO
        ; frames, take the next 2-byte TUNE entry: the melody's and the
        ; bass's offsets in NOTES, a table of phase steps. 128 entries, 8 bars
        ; of 16th notes, then round again. The steps go to NEXT_MELODY and
        ; NEXT_BASS, which CUR16 loads into BC' and DE' at the next frame.
TUNE_STEP:
        LD HL,TICKS
        DEC (HL)
        RET NZ
        LD (HL),TEMPO
        LD A,(PAT_I)
        ADD A,2                    ; next entry; after the last, the first
        LD (PAT_I),A
        LD L,A
        LD H,TUNE_HI
        LD E,(HL)                  ; the melody note's offset in NOTES
        INC L
        LD L,(HL)                  ; the bass note's
        LD H,NOTES_HI
        LD C,(HL)
        INC L
        LD B,(HL)
        LD (NEXT_BASS),BC
        LD L,E
        LD C,(HL)
        INC L
        LD B,(HL)
        LD (NEXT_MELODY),BC
        RET

        ; Space: put the machine back as BASIC left it and return from
        ; USR. The BASIC line then goes on to LOAD"LOADER" (see build.py).
EXIT:
        DI
        LD A,(0B12H)
        OUT (05H),A                ; sound port: the timer interrupt off
        LD A,(0B13H)
        OUT (06H),A                ; BASIC's mode, DAC silent
        OUT (07H),A                ; drop a pending request
        LD A,14
        OUT (70H),A
        LD A,(SAVED_CURSOR+1)
        OUT (71H),A
        LD A,15
        OUT (70H),A
        LD A,(SAVED_CURSOR)
        OUT (71H),A                ; the firmware's cursor interrupt again
        ; The firmware keeps no copy of the palette: BASIC's boot colors.
        XOR A
        OUT (60H),A                ; black
        LD A,50H
        OUT (61H),A                ; bright green
        LD A,44H
        OUT (62H),A                ; bright red
        LD A,41H
        OUT (63H),A                ; bright blue
        ; Blank the screen in BASIC's paper color 0.
        LD HL,8000H
        LD DE,8001H
        LD BC,SCREEN_END-8000H-1
        XOR A
        LD (HL),A
        LDIR
        LD HL,(SAVED_IRQ)
        LD (0038H),HL
        LD A,(SAVED_IRQ+2)
        LD (003AH),A               ; the firmware's IM 1 entry
        ; Wait for Space to be released, so BASIC does not read it.
EXIT_RELEASE:
        LD A,(0B11H)
        AND 0F0H
        OR 07H
        OUT (03H),A
        IN A,(58H)
        BIT 5,A
        JR Z,EXIT_RELEASE
        LD A,(0B11H)
        OUT (03H),A
        LD A,(0003H)
        OUT (02H),A                ; BASIC's paging
        LD SP,(BASIC_SP)
        EX AF,AF'
        POP AF
        EX AF,AF'
        EXX
        POP HL
        POP DE
        POP BC
        EXX
        POP IY
        POP IX
        POP HL
        POP DE
        POP BC
        POP AF
        EI
        RET

BASIC_SP:                          ; BASIC's stack, with its registers
        DW 0
SAVED_IRQ:                         ; the firmware's 3 bytes at 0038H
        DS 3
SAVED_CURSOR:                      ; the firmware's CRTC cursor address
        DW 0
STAR_P:                            ; the next star's entry in STARS
        DW 0
TICKS:                             ; frames left in the current tune step
        DB 0
PAT_I:                             ; offset of the current TUNE entry
        DB 0
NEXT_MELODY:                       ; voice 2's step from the next frame
        DW 0
NEXT_BASS:                         ; voice 1's step from the next frame
        DW 0
FRAMES:                            ; frame counter
        DB 0
NEXT_CUR:                          ; low byte of the next cursor handler
        DB 0
FEED_P:                            ; the next FEEDTAB entry
        DW 0

        ; FEED reloads by frame, built from MESSAGE and the ROM font by
        ; build.py.
FEEDTAB:
        ; {{FEED}}
FEEDTAB_END:

        ; ------------------------------------------------------------------
        ; The interrupt handlers, in one page so that the JP at 0038H can be
        ; switched between them by writing its low byte at 0039H.
        ; ------------------------------------------------------------------
        ASSERT $ <= ISR_PAGE, "code and variables overlap the handlers"
        DS ISR_PAGE-$

        ; Sound timer tick: write the next sample of the music. Two voices
        ; are phase accumulators, a 16-bit phase plus a step a sample. The
        ; top bit of each phase is a square wave, worth 0 or 7; the sum,
        ; 0-14, goes to DAC bits 2-5 with the current mode in bits 0-1.
TICK:
        EX AF,AF'                  ; main AF kept in AF'
        OUT (07H),A                ; acknowledge the request
        CALL SAMPLE
        DEC IYH
        JR Z,TICK_LAST
        EX AF,AF'
        EI
        RET

SAMPLE:
        EXX
        ADD HL,DE                  ; voice 1: the bass step in DE'
        ADD IX,BC                  ; voice 2: the melody step in BC'
        LD A,IXH
        RLCA                       ; carry = voice 2's top phase bit
        SBC A,A                    ; 0 or 0FFH
        AND 1CH                    ; 0 or 7, in DAC bits 2-5
        BIT 7,H                    ; voice 1's top phase bit
        JR Z,SAMPLE_MODE
        ADD A,1CH                  ; mix: 0, 7 or 14
SAMPLE_MODE:
        OR IYL                     ; the current mode
        OUT (06H),A
        EXX
        RET

        ; The last tick before a cursor interrupt: send the next interrupt
        ; to that cursor handler, and turn the timer interrupt off so that
        ; no tick can run when the cursor interrupt is due.
TICK_LAST:
        LD IYH,A                   ; keep the sample (IYH is free until then)
        LD A,(NEXT_CUR)
        LD (0039H),A
        LD A,TIMER_OFF
        OUT (05H),A
        LD A,IYH
        EX AF,AF'
        EI
        RET

        ; Cursor interrupt at the end of line 91: 4-color from line 92.
        ; Every cursor handler starts the same way: the last sample with the
        ; new mode; a timer restart, so the next tick is 400 T on, with the
        ; timer interrupt back on at once; and this interrupt's sample, about
        ; as long after the restart as a tick's sample is after its timer
        ; request, so samples stay 400 T apart.
CUR4:
        EX AF,AF'
        AND 3CH                    ; the last sample...
        OR 1                       ; ...in 4-color mode
        OUT (06H),A
        IN A,(5BH)                 ; restart the timer
        OUT (07H),A                ; acknowledge the request
        LD A,TIMER_ON
        OUT (05H),A                ; timer interrupts on: the next tick may come
                                   ; before this handler ends
        LD IYL,1                   ; ticks keep 4-color mode
        CALL SAMPLE
        LD IYH,69                  ; ticks to line 231
        LD A,(CUR2_LO)
        LD (NEXT_CUR),A
        LD A,14
        OUT (70H),A
        LD A,0EH
        OUT (71H),A
        LD A,15
        OUT (70H),A
        LD A,70H
        OUT (71H),A                ; cursor: line 231, column 48 (0E70H)
        JR CUR_END

        ; Cursor interrupt at the end of line 239, the last paper line:
        ; 16-color for the border and the banner. Also the frame's work:
        ; count the frame for the main loop and load the tune's next steps.
CUR16:
        EX AF,AF'
        AND 3CH
        OR 2                       ; the last sample in 16-color mode
        OUT (06H),A
        IN A,(5BH)
        OUT (07H),A
        LD A,TIMER_ON
        OUT (05H),A                ; timer interrupts on: the next tick may come
                                   ; before this handler ends
        LD IYL,2
        CALL SAMPLE
        LD IYH,82                  ; ticks to line 91
        LD A,CUR4-ISR_PAGE
        LD (NEXT_CUR),A
        LD A,14
        OUT (70H),A
        LD A,05H
        OUT (71H),A
        LD A,15
        OUT (70H),A
        LD A,0B0H
        OUT (71H),A                ; cursor: line 91, column 48 (05B0H)
        LD A,(FRAMES)
        INC A
        LD (FRAMES),A              ; the main loop's signal

        EXX
        LD BC,(NEXT_MELODY)        ; the steps TUNE_STEP left for this frame
        LD DE,(NEXT_BASS)
        EXX

        ; Ticks again.
CUR_END:
        LD A,TICK-ISR_PAGE
        LD (0039H),A
        EX AF,AF'
        EI
        RET

        ; Cursor interrupt at the end of line 231: 2-color from line 232.
CUR2:
        EX AF,AF'
        AND 3CH                    ; the last sample in 2-color mode
        OUT (06H),A
        IN A,(5BH)
        OUT (07H),A
        LD A,TIMER_ON
        OUT (05H),A                ; timer interrupts on: the next tick may come
                                   ; before this handler ends
        LD IYL,0
        CALL SAMPLE
        LD IYH,3                   ; ticks to line 239
        LD A,CUR16-ISR_PAGE
        LD (NEXT_CUR),A
        LD A,14
        OUT (70H),A
        LD A,0EH
        OUT (71H),A
        LD A,15
        OUT (70H),A
        LD A,0F0H
        OUT (71H),A                ; cursor: line 239, column 48 (0EF0H)
        JR CUR_END

CUR2_LO:                           ; CUR2's low byte, for CUR4 (the assembler
        DB CUR2-ISR_PAGE           ; takes no forward references in a byte)


        ASSERT $ <= ISR_PAGE+256, "the handlers must share one page"
        DS ISR_PAGE+256-$

NOTES:                             ; the tune's phase steps, from build.py; offset 0 is a rest
        ; {{NOTES}}
        ASSERT $ <= 6180H, "NOTES overlaps FEED"
        DS 6180H-$
FEED:                              ; per-row bits waiting to enter the text, row 7 first
        DS 8
        ASSERT $ <= 6200H, "FEED overlaps STARS"
        DS 6200H-$
STARS:                             ; 32 star addresses in video RAM, from build.py
        ; {{STARS}}
        ASSERT $ <= 6300H, "STARS overlaps TUNE"
        DS 6300H-$
TUNE:                              ; 128 steps of melody and bass, from build.py
        ; {{TUNE}}
        ASSERT $ = 6400H, "TUNE must fill its page"
BANNER:                            ; banner.tvc: 90 lines of 16-color pixels
        ; {{BANNER}}
        ASSERT $ <= 7E00H, "intro collides with the stack at 7E00H"
        ASSERT NOTES = 6100H, "NOTES_HI names NOTES' page"
        ASSERT TUNE = 6300H, "TUNE_HI names TUNE's page"
        ASSERT $-BANNER = 5760, "banner must be 90 lines of 64 bytes"
