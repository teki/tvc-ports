; Hardware-specific overlay for the original Laser Squad LSCODE block.
;
; The build starts with the pristine 5E28H-B620H payload from LASERSQD.TAP and
; applies only these patches. Do not place appended code at B621H: the original
; multiload system loads its first overlay there and calls that address.
;
; The TVC_ routines these patches call are in lasersqd_loader.asm, mostly in
; its support image at 21BCH; IMPORT reads their addresses from the
; loader's assembled TOML (build/, passed with -I).

        IMPORT "lasersqd_loader_bootstrap.toml"

; Spectrum speaker bit 4 becomes TVC port 06H amplitude 0 or 15. Both values
; keep the firmware mirror's GRAPHICS 4 mode and bit 7 (0B13H = 81H in play).
TVC_SPEAKER_OFF EQU 81H
TVC_SPEAKER_ON  EQU 0BDH

        ORG 5E28H
        JP TVC_MAIN_ENTRY    ; map the game's U3 and reproduce original entry

        ; B1F7H returns here when the hidden-movement interstitial ends. Restore
        ; tactical colors and reproduce the original XOR / LD (B712H),A pair.
        ORG 5E95H
        CALL TVC_MOVEMENT_COMPLETE
        NOP

        ; Keyboard and TVC joystick are read together, so every control method
        ; uses the same handler and the CONTROLS ? selector is never shown.
        ORG 0B0E8H
        JP TVC_GAME_KEYS     ; Sinclair joystick

        ORG 0B0FDH
        JP TVC_GAME_KEYS     ; Kempston joystick

        ORG 0B117H
        JP TVC_GAME_KEYS     ; Protek/AGF/cursor

        ORG 0B136H
        JP TVC_GAME_KEYS     ; keyboard

        ; B0ADH draws CONTROLS ? and stores the method. It is called at start-up
        ; from 5E4CH and by option 1 of the B1F7H game-options menu.
        ORG 0B0ADH
        JP TVC_CONTROLS_SKIP ; select normal-game profile and return

        ; Drop CHANGE CONTROLS from the game-options menu: three options, with
        ; keys 1-3 dispatching to save, load, and verify (originally keys 2-4).
        ORG 0B205H
        DB 03H                 ; LD A,03H: option count

        ORG 0B20EH
        DB 01H                 ; CP 01H: save

        ORG 0B212H
        DB 02H                 ; CP 02H: load

        ORG 0B216H
        DB 03H                 ; CP 03H: verify

        ; Dictionary word A9H (0B071H-0B0ABH) keeps its 59-byte length; each line
        ; is padded with spaces to at least the original 18-character width.
        ; "1: SAVE GAME/2: LOAD GAME/3: VERIFY GAME"
        ORG 0B071H
        DB 31H,3AH,20H,53H,41H,56H,45H,20H,47H,41H,4DH,45H
        DB 20H,20H,20H,20H,20H,20H,2FH,32H,3AH,20H,4CH,4FH
        DB 41H,44H,20H,47H,41H,4DH,45H,20H,20H,20H,20H,20H
        DB 20H,2FH,33H,3AH,20H,56H,45H,52H,49H,46H,59H,20H
        DB 47H,41H,4DH,45H,20H,20H,20H,20H,20H,20H,20H

        ORG 6A74H
        CALL TVC_KEY_SCAN    ; replace release-loop Spectrum ROM KEY-SCAN

        ORG 0A290H
        CALL TVC_KEY_SCAN    ; replace Spectrum ROM KEY-SCAN at 028EH

        ORG 9D55H
        CALL TVC_TEAM_SETUP_CLEAR ; select team palette before its clear

        ORG 0A370H
        CALL TVC_PLACEMENT_SCREEN_CLEAR ; preserve cyan/yellow deployment teams

        ; Select the firing palette around the original 8495H display. Its
        ; entry calls the non-XOR screen clear with A=45H; its 85C3H exit uses
        ; the normal clear before redrawing the tactical map.
        ORG 8497H
        CALL TVC_FIRE_SCREEN_CLEAR

        ORG 85C3H
        CALL TVC_FIRE_SCREEN_EXIT

        ; Select the setup palette around the original 874DH unit-information
        ; display. Its entry calls the non-XOR screen clear with A=46H; its
        ; 8875H exit uses the normal clear before redrawing the tactical map.
        ORG 875AH
        CALL TVC_UNIT_INFO_SCREEN_CLEAR

        ORG 8875H
        CALL TVC_UNIT_INFO_SCREEN_EXIT

        ORG 0B15CH
        JP TVC_SAVELOAD      ; preserve menu selector, replace tape transport

        ; The Spectrum tape transport after that jump (B15FH-B1C1H) is
        ; unreachable. TVC_SAVE_GAME calls this to write the U3 half of the
        ; save: VT-DOS cannot write from C000H-FFFFH on a plain 64K TVC.
        ; Swap each 1000H-byte chunk with the 2880H native tiles, write it
        ; from there, and swap back, so neither copy changes.
TVC_SAVE_GAME_U3_CODE:
        ASSERT TVC_SAVE_GAME_U3_CODE = TVC_SAVE_GAME_U3, "loader EQU must match"
        LD HL,0C000H
.chunk:
        PUSH HL
        CALL .swap
        LD B,10H             ; .swap leaves BC=0000H and DE=3880H
        LD D,TVC_LARGE_NATIVE_LOW_RUN >> 8
        LD A,52H             ; block output
        CALL TVC_END_DOS
        POP HL
        PUSH AF
        CALL .swap           ; restores both, HL to the next chunk
        POP AF
        OR A
        RET NZ
        LD A,H               ; 00H after FFFFH
        OR A
        JR NZ,.chunk
        RET
.swap:
        LD DE,TVC_LARGE_NATIVE_LOW_RUN
        LD BC,1000H
.swap_next:
        LD A,(DE)
        LDI
        DEC HL
        LD (HL),A
        INC HL
        JP PE,.swap_next
        RET

        ; Each VT-DOS driver call sets the motor timer at D036H to 6EH, and the
        ; HBF interrupt service counts it down and then calls the page 2
        ; driver at CB49H with A=0, B=0: drive register 00H, DFFBH and the
        ; selected-drive copy cleared. Laser Squad keeps interrupts disabled,
        ; so after each close do that here, with page 3 on the card.
TVC_END_DOS_DRIVE_OFF_CODE:
        ASSERT TVC_END_DOS_DRIVE_OFF_CODE = TVC_END_DOS_DRIVE_OFF, "loader EQU must match"
        CALL TVC_END_DOS
        PUSH AF
        LD A,0F0H            ; B0H with page 3 = EXT (HBF ROM and RAM)
        OUT (02H),A
        XOR A
        LD B,A
        CALL 0DB2EH          ; HBF far call: ROM page 2, CB49H
        DW 0EB49H
        XOR A                ; CB49H rearms the timer; the interrupt
        LD (0D036H),A        ; service clears it after this call too
        LD A,0B0H            ; TVC_END_DOS paging, still in (0003H)
        OUT (02H),A
        POP AF
        RET
        ASSERT $ <= 0B1A5H, "keep the unreachable OUT (FEH) checked by verify.py"

        ORG 0B1F7H
        CALL TVC_MOVEMENT_SCREEN_CLEAR ; hidden-movement phase palette

        ORG 602DH
        JP TVC_CLEAR_SCREEN  ; 602CH retains its original XOR A entry

        ORG 6072H
        JP TVC_DRAW_NORMAL   ; original normal glyph entry L6067_0

        ORG 64F7H
        JP TVC_DRAW_DOUBLE   ; original double-height text renderer

        ; The original selection highlighter transforms and stores attributes
        ; directly. Preserve the transform through OR C, then replace its
        ; OR 40H / store / increment sequence with a native TVC recolor.
        ORG 693FH
        CALL TVC_STORE_ATTRIBUTE_AND_REDRAW
        NOP

        ORG 60AFH
        JP TVC_DRAW_LARGE    ; original four-quadrant glyph renderer

        ; The original 11-by-11 map loop is U1-resident and consumes U3 map
        ; data. Map VID0 once around that loop and use its mapped-only lookup.
        ORG 612AH
        JP TVC_DRAW_LARGE_GRID
        NOP

        ORG 6150H
        CALL TVC_DRAW_LARGE_LOOKUP_MAPPED

        ; Single descriptor draws and the other three scroll redraws.
        ORG 616EH
        JP TVC_DRAW_TILE

        ; Translate the common direct pixel plotter itself. This covers the
        ; firing cross plus every later set/clear/XOR and collision test.
        ORG 844CH
        JP TVC_PLOT_PIXEL

        ; B1C3H reloads the selected scenario and then restores the Spectrum
        ; stack before entering the game. Keep the post-multiload stack in U0
        ; too; otherwise the next TVC firmware interrupt overwrites 5Dxx state.
        ORG 0B1E8H
        LD SP,4000H

        ; Effect player: B5BDH now holds the TVC speaker level instead of the
        ; Spectrum port FEH value. Same bytes and T-states per toggle.
        ORG 0B5F3H
        XOR TVC_SPEAKER_ON-TVC_SPEAKER_OFF ; 3CH: amplitude bits only

        ORG 0B5F8H
        OUT (06H),A

        ORG 0B5BDH
        DB TVC_SPEAKER_OFF

        ; Projectile chirp: retain its period and accumulator logic; translate
        ; the on, off, and random speaker writes.
        ORG 8F47H
        LD A,TVC_SPEAKER_ON
        OUT (06H),A

        ORG 8F52H
        LD A,TVC_SPEAKER_OFF
        OUT (06H),A
        LD A,(5D7BH)
        LD B,A
TVC_CHIRP_LOW:
        NOP
        DJNZ TVC_CHIRP_LOW
        CALL TVC_RANDOM_BEEP
        NOP
        NOP

        ; Explosion particle noise. L9517H jumps to 94E0H, so keep that entry.
        ORG 94E0H
        CALL TVC_RANDOM_BEEP
        NOP
        NOP
        NOP

        ; The unreferenced gap before the B621H multiload overlay.
        ORG 0B614H
TVC_RANDOM_BEEP:
        LD A,R
        AND 10H
        LD A,TVC_SPEAKER_OFF
        JR Z,.out
        LD A,TVC_SPEAKER_ON
.out:
        OUT (06H),A
        RET
