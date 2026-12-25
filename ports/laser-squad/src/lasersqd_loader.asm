; Laser Squad TVC disk loader (LOADER.CAS).
;
; Replays the original Spectrum BASIC loader in machine code:
;   LOAD LS at 7530H, call 7530H,
;   LOAD LSCODE at 5E28H, call 5E28H.
; TVC BASIC cannot load a named file to an explicit address, so LOAD_BLOCK
; makes both loads through the VT-DOS device API.
;
; The file has three parts, each assembled for the address it runs at:
;
;   1A30H  the loader prefix: this bootstrap, LOAD_BLOCK, save/load and the
;          native-graphics loader. It stays resident; the game calls
;          TVC_SAVELOAD here, and the support image calls into it.
;   ...    TVC_NATIVE_FONT, the converted game font (build/lasersqd_tvc_font.bin).
;   21BCH  the support image (PHASE TVC_SUPPORT_RUN): the TVC replacements
;          for the game's hardware routines, copied down from the CAS
;          after LSCODE has loaded. LSCODE patches call these addresses.
;   BC00H  the hidden code (PHASE TVC_HIDDEN_CODE_RUN): the raw-glyph
;          converter, copied into VID0 3C00H-3FFFH, the part of video RAM
;          the 192-line screen does not show.
;
; The build supplies the converted block sizes with rtvc-asm -d:
;   %FIRST_BLOCK_SIZE%   LS1.CAS, the patched LS block and the CPC picture
;   %SECOND_BLOCK_SIZE%  LS2.CAS, the patched LSCODE block
; and the font with -I build/. lasersqd_lscode_5e28_tvc.asm and
; lasersqd_expansion_menu.asm IMPORT this module's symbols.
;
; Memory names: U0-U3 are the four 16 KiB RAM pages, VID0 the video RAM
; that replaces U2 in page 2 (8000H-BFFFH) when paging bit 5 is clear.
; The game runs with paging B0H: U0, U1, U2, U3.

        INCLUDE "tvc.inc"

TVC_SUPPORT_RUN EQU 21BCH
TVC_LARGE_NATIVE_LOW_RUN EQU 2880H
TVC_LARGE_NATIVE_LOW_SIZE EQU 1640H ; 89 glyphs * 64 bytes
TVC_LARGE_NATIVE_SCRATCH_RUN EQU 3EC0H ; one converted raw-glyph fallback
TVC_LARGE_NATIVE_HIGH_RUN EQU 4000H
TVC_LARGE_NATIVE_HIGH_SIZE EQU 1800H ; 82 tiles + three lookup pages
TVC_MAP_COLUMN_PAGE EQU 55H        ; Gxx pages, see cpc_graphics.py
TVC_TEMP_COLUMN_PAGE EQU 56H
TVC_GLYPH_MAP_PAGE EQU 57H
TVC_GXX_PALETTE EQU 5480H
TVC_CONVERT_TABLE_RUN EQU 0B000H ; hidden VID0 nibble table, see TVC_SET_LARGE_CONVERT_COLOR
TVC_CONVERT_TABLE_PAGE EQU 0B0H
TVC_HIDDEN_CODE_RUN EQU 0BC00H

        BASIC_START

        DI
        ; Switch to the 192-line paper (R6: 48 character rows) before the
        ; first title clear, then install the hidden code before VT-DOS can
        ; reuse its temporary U0 source area.
        SET_CRTC 06H,30H
        LD A,(0003H)
        PUSH AF
        AND 0DFH                ; map VID0 into page 2
        LD (0003H),A
        OUT (02H),A
        LD HL,TVC_HIDDEN_CODE_IMAGE
        LD DE,TVC_HIDDEN_CODE_RUN
        LD BC,TVC_HIDDEN_CODE_SIZE
        LDIR
        POP AF
        LD (0003H),A
        OUT (02H),A
        XOR A
        LD (0B6BH),A            ; non-buffered file access

        LD DE,FIRST_BLOCK_NAME
        LD BC,%FIRST_BLOCK_SIZE%
        LD HL,7530H
        CALL LOAD_BLOCK
        JR NZ,LOADER_DONE
        CALL 7530H

        LD DE,SECOND_BLOCK_NAME
        LD BC,%SECOND_BLOCK_SIZE%
        LD HL,5E28H
        CALL LOAD_BLOCK
        JR NZ,LOADER_DONE

        ; The support image starts just below 21BCH, after the native font,
        ; and overlaps its run address, so copy it backward from the end.
        LD HL,TVC_SUPPORT_IMAGE_END
        DEC HL
        LD DE,TVC_SUPPORT_RUN
        LD BC,TVC_SUPPORT_SIZE
        EX DE,HL
        ADD HL,BC
        DEC HL
        EX DE,HL
        LDDR
        CALL TVC_END_LOADING_SCREEN
        CALL 5E28H

LOADER_DONE:
        EI
        RET

; Input:  DE = length-prefixed TVC filename
;         BC = payload size
;         HL = payload destination
; Output: A = zero on success, nonzero device status on failure
LOAD_BLOCK:
        LD (BLOCK_SIZE),BC
        LD (BLOCK_TARGET),HL

        LD A,0D0H               ; disk device 5, input direction
        LD (1705H),A
        OR 03H                  ; D3H: open for input
        CALL 001BH              ; RAM trampoline to the selected device
        OR A
        RET NZ

        LD BC,0010H
        LD DE,19DFH             ; consume the TVC application header
        DOS_CALL 82H,001BH      ; D2H: block input
        OR A
        JR NZ,.close

        LD BC,(BLOCK_SIZE)
        LD DE,(BLOCK_TARGET)
        DOS_CALL 82H,001BH

.close:
        PUSH AF                 ; preserve read status across close
        DOS_CALL 04H,001BH      ; D4H: close
        DI                      ; LS1 runs before TVC_END_DOS is resident
        POP AF
        OR A
        RET

FIRST_BLOCK_NAME:
        DB 3,"LS1"
SECOND_BLOCK_NAME:
        DB 3,"LS2"

BLOCK_SIZE:
        DW 0000H
BLOCK_TARGET:
        DW 0000H

; Open one Gxx native-graphics file and read its two contiguous glyph
; groups into the safe U0 and U1 regions on either side of the game stack.
; Input DE is a length-prefixed filename. Output A follows LOAD_BLOCK.
LOAD_NATIVE_GRAPHICS:
        LD A,0D0H
        LD (1705H),A
        OR 03H
        CALL TVC_END_DOS
        OR A
        RET NZ

        LD BC,0010H
        LD DE,19DFH
        DOS_CALL 82H,TVC_END_DOS
        OR A
        JR NZ,.close

        LD BC,TVC_LARGE_NATIVE_LOW_SIZE
        LD DE,TVC_LARGE_NATIVE_LOW_RUN
        DOS_CALL 82H,TVC_END_DOS
        OR A
        JR NZ,.close

        LD BC,TVC_LARGE_NATIVE_HIGH_SIZE
        LD DE,TVC_LARGE_NATIVE_HIGH_RUN
        DOS_CALL 82H,TVC_END_DOS

.close:
        PUSH AF
        DOS_CALL 04H,TVC_END_DOS_DRIVE_OFF
        POP AF
        OR A
        RET

; Replacement for the tape routine at B15CH, same interface: A=0 save,
; A=1 load, A=2 verify; B is the tape block ID (67H is the saved game).
; Keep the original status byte at B15BH, which B1C3H checks after a load:
; 00H success, 01H failure.
TVC_SAVELOAD:
        LD (0B1C2H),A
        LD C,A
        LD A,01H
        LD (0B15BH),A
        LD A,C
        OR A
        JR Z,TVC_SAVE_GAME
        CP 01H
        RET NZ                  ; original verify mode remains unsupported
        LD A,B                  ; scenario IDs stay in A for TVC_MULTILOAD
        CP 67H
        JP NZ,TVC_MULTILOAD

TVC_LOAD_SAVED:
        LD DE,TVC_SAVE_NAME
        CALL TVC_LOAD_GAME_PAYLOAD
        OR A
        RET NZ
        ; SAVE.CAS carries the original Spectrum bytes. Its header records the
        ; scenario ID, which selects the matching Gxx tile file. A save without
        ; an ID keeps the resident tiles.
        LD A,(19DFH+0EH)
        CALL TVC_LOAD_SCENARIO_GRAPHICS
        XOR A
        LD (0B15BH),A
        RET

; Write SAVE.CAS: the 16-byte application header, then the 49DFH-byte game
; payload at B621H. Output A as LOAD_BLOCK, also stored in B15BH on success.
TVC_SAVE_GAME:
        CALL TVC_MAP_GAME_PAYLOAD
        LD A,(TVC_SCENARIO_ID)
        LD (TVC_SAVE_HEADER+0EH),A
        LD A,50H               ; device 5, disk output
        LD (1705H),A
        XOR A
        LD (0B6BH),A           ; non-buffered access
        LD DE,TVC_SAVE_NAME
        LD A,53H               ; open for output
        CALL TVC_END_DOS
        OR A
        RET NZ

        LD HL,TVC_SAVE_HEADER
        LD B,10H
.header_next:
        LD C,(HL)
        PUSH BC
        PUSH HL
        LD A,51H               ; character output
        CALL TVC_END_DOS
        POP HL
        POP BC
        OR A
        JR NZ,.close
        INC HL
        DJNZ .header_next

        ; VT-DOS reads a block that reaches C000H through the 64K+ page-0 U3
        ; alias. A plain 64K TVC has no such alias and would save U0 instead,
        ; so write only up to BFFFH here and the U3 half in chunks below it.
        LD BC,0C000H-0B621H     ; 09DFH, last byte BFFF
        LD DE,0B621H
        LD A,52H               ; block output
        CALL TVC_END_DOS
        OR A
        CALL Z,TVC_SAVE_GAME_U3
.close:
        PUSH AF
        LD A,54H               ; close output file
        CALL TVC_END_DOS_DRIVE_OFF
        LD C,A
        POP AF
        OR C
        RET NZ
        XOR A
        LD (0B15BH),A
        RET

; Writes C000H-FFFFH to the open SAVE.CAS; output A as LOAD_BLOCK. It lives
; in LSCODE's unreachable tape transport (lasersqd_lscode_5e28_tvc.asm),
; which asserts this address: the loader prefix has no room for it.
TVC_SAVE_GAME_U3 EQU 0B15FH

; TVC_END_DOS, then switch the drive off as VT-DOS's own interrupt timer
; would; preserves AF. Also in LSCODE's unreachable tape transport.
TVC_END_DOS_DRIVE_OFF EQU 0B18CH

TVC_MAP_GAME_PAYLOAD:
        SET_PAGING 0B0H         ; U0, U1, U2, and U3, including B621H-FFFFH
        RET

TVC_SAVE_NAME:
        DB 4,"SAVE"
TVC_SAVE_HEADER:
        DB 00H                 ; reserved application-header marker
        DB 00H                 ; data file type
        DW 49DFH               ; original payload length
        DB 00H                 ; no autorun
        DS 9,00H               ; remaining application-header fields
        DB 00H                 ; port use: scenario ID (64H-71H) for Gxx
        DB 00H

; Printable codes 20H-7FH of the original B139H-indexed font, converted
; offline (graphics.extract_main_font): 16 bytes a character, two GRAPHICS 4
; bytes for each of eight rows. The font stays at its load address, in U0,
; so it can be read while VID0 replaces page 2.
TVC_NATIVE_FONT:
        INCBIN "lasersqd_tvc_font.bin"
TVC_NATIVE_FONT_END:
        ASSERT TVC_NATIVE_FONT_END-TVC_NATIVE_FONT = 0600H, "native font must be 96 characters of 16 bytes"

; The support image, assembled for 21BCH, where the bootstrap copies it
; once LSCODE has loaded. Page 0 stays U0 in the game's paging, which
; gives the replacement keyboard, screen and graphics routines room here.
TVC_SUPPORT_IMAGE:
        PHASE TVC_SUPPORT_RUN

; TVC replacement for the hardware-specific 5E28H entry. The game needs U0,
; U1, U2, and U3 together. Firmware interrupts map SYS or the disk ROM over
; page 3, so play stays with interrupts disabled.
TVC_MAIN_ENTRY:
        DI
        SET_PAGING 0B0H         ; U0, U1, U2, U3
        LD HL,5B00H             ; clear the game workspace 5B00H-5E25H
        LD DE,5B01H
        LD (HL),00H
        LD BC,0325H
        LDIR
        XOR A
        OUT (00H),A             ; black border
        NOP
        ; The TVC firmware interrupt path uses a substantially deeper stack
        ; than the Spectrum IM 1 handler. Keep it in U0 so interrupt-time
        ; pushes cannot overwrite the game's live 5B00H-5E25H workspace.
        LD SP,4000H             ; 140H clear below the native low table
        JP 0B1C3H

; LS1 leaves the CPC loading screen up during the LSCODE load in 16-colour
; mode with an 80-byte line (lasersqd_ls_7530_tvc.asm). Blank the displayed
; 12 KiB, then restore the normal R1, R2, and GRAPHICS 4 before the game. It lives in
; the support image because the loader prefix has no room before the font.
TVC_END_LOADING_SCREEN:
        LD A,(0003H)
        PUSH AF
        AND 0DFH                ; map VID0 into page 2
        OUT (02H),A
        LD HL,8000H
        LD DE,8001H
        LD BC,2FFFH
        LD (HL),00H
        LDIR
        POP AF
        OUT (02H),A
        SET_CRTC 01H,40H        ; R1: 64 displayed bytes
        SET_CRTC 02H,4BH        ; R2: firmware sync position 75
        SET_VIDEO_MODE 01H      ; GRAPHICS 4, preserve sound/control bits
        RET

; Replacement for Spectrum ROM KEY-SCAN at 028EH. Return the original Spectrum
; numeric key code in E and FFH when no number is held; D remains FFH as for a
; single/no-key Spectrum scan. This feeds the unchanged A276H menu logic.
TVC_KEY_SCAN:
        LD A,(0B11H)
        AND F0H
        OUT (03H),A
        IN A,(58H)
        LD H,A                  ; TVC keyboard row 0
        LD A,(0B11H)
        AND F0H
        INC A
        OUT (03H),A
        IN A,(58H)
        LD L,A                  ; TVC keyboard row 1
        LD DE,0FFFFH

        BIT 6,H                 ; TVC 1 -> Spectrum KEY-SCAN 24H
        JR Z,.key1
        BIT 2,H                 ; TVC 2 -> 1CH
        JR Z,.key2
        BIT 1,H                 ; TVC 3 -> 14H
        JR Z,.key3
        BIT 7,H                 ; TVC 4 -> 0CH
        JR Z,.key4
        BIT 0,H                 ; TVC 5 -> 04H
        JR Z,.key5
        BIT 3,H                 ; TVC 0 -> 23H
        JR Z,.key0
        BIT 2,L                 ; TVC 9 -> 1BH
        JR Z,.key9
        BIT 1,L                 ; TVC 8 -> 13H
        JR Z,.key8
        BIT 7,L                 ; TVC 7 -> 0BH
        JR Z,.key7
        BIT 4,H                 ; TVC 6 -> 03H
        JR Z,.key6
        RET
.key1:
        LD E,24H
        RET
.key2:
        LD E,1CH
        RET
.key3:
        LD E,14H
        RET
.key4:
        LD E,0CH
        RET
.key5:
        LD E,04H
        RET
.key0:
        LD E,23H
        RET
.key9:
        LD E,1BH
        RET
.key8:
        LD E,13H
        RET
.key7:
        LD E,0BH
        RET
.key6:
        LD E,03H
        RET

; B0ADH originally draws the CONTROLS ? selector. Keyboard and joystick are
; read together, so the selector is skipped: keep the original 00H method and
; select the normal-game green profile for the next screen clear.
TVC_CONTROLS_SKIP:
        LD A,01H
        LD (TVC_PALETTE_ID),A
        RET

; The team/armour setup routine begins at 9D55H with a common screen clear.
; Select its dedicated green/cyan/yellow profile before tail-calling that clear.
TVC_TEAM_SETUP_CLEAR:
        LD A,02H
        LD (TVC_PALETTE_ID),A
        JP 602CH

; A370H is the common deployment-screen clear for both players. Use a
; placement profile that keeps the original cyan and yellow team fields distinct.
TVC_PLACEMENT_SCREEN_CLEAR:
        LD A,03H
        LD (TVC_PALETTE_ID),A
        JP 602CH

; B1F7H constructs the hidden-movement interstitial. Give that temporary
; screen its cyan/yellow/magenta profile before tail-calling the original
; clear. Every internal return to B1F7H passes through this hook. The
; 875AH unit-information clear shares the same table-preservation helper.
TVC_MOVEMENT_SCREEN_CLEAR:
        LD A,04H
        CALL TVC_BEGIN_TEMP_SCREEN
        CALL 602CH
        JR TVC_END_TEMP_SCREEN

; 8495H enters the firing display by supplying attribute 45H to the original
; non-XOR clear entry at 602DH. Preserve that attribute while selecting the
; neutral-wall/yellow-shot/cyan-crosshair profile. The firing view is plotted
; pixel by pixel and never draws the resident tactical tiles.
TVC_FIRE_SCREEN_CLEAR:
        PUSH AF
        LD A,06H
        JR TVC_TEMP_SCREEN_CLEAR

; 875AH enters unit information by supplying attribute 46H to the original
; non-XOR clear entry at 602DH. Preserve that attribute while selecting the
; existing setup profile. Suppress the map-glyph rebuild; this screen is
; text and bars, not the resident tactical tiles.
TVC_UNIT_INFO_SCREEN_CLEAR:
        PUSH AF
        LD A,01H
TVC_TEMP_SCREEN_CLEAR:
        CALL TVC_BEGIN_TEMP_SCREEN
        POP AF
        CALL 602DH
TVC_END_TEMP_SCREEN:
        PUSH AF
        LD A,(TVC_TEMP_LARGE_LOADED)
        LD (TVC_LARGE_TABLE_LOADED),A
        POP AF
        RET

; Select A as the next palette and mark the large table unloaded so the
; following clear cannot recolor it. Restore the saved loaded flag with
; TVC_END_TEMP_SCREEN after that clear returns.
TVC_BEGIN_TEMP_SCREEN:
        LD (TVC_PALETTE_ID),A
        LD A,(TVC_LARGE_TABLE_LOADED)
        LD (TVC_TEMP_LARGE_LOADED),A
        XOR A
        LD (TVC_LARGE_TABLE_LOADED),A
        RET

; B1F7H returns to 5E95H immediately before normal tactical play begins.
; Apply the tactical profile now so the resident large-glyph table is rebuilt
; before the first map draw, then reproduce the overwritten XOR/store pair.
TVC_MOVEMENT_COMPLETE:
        PUSH BC
        PUSH DE
        PUSH HL
        LD A,05H
        LD (TVC_PALETTE_ID),A
        CALL TVC_APPLY_PALETTE
        POP HL
        POP DE
        POP BC
        XOR A
        LD (0B712H),A
        RET

; 85C3H leaves the firing display through a normal clear and map redraw.
; 8875H leaves unit information the same way. Restore tactical colors
; before either operation.
TVC_FIRE_SCREEN_EXIT:
TVC_UNIT_INFO_SCREEN_EXIT:
        LD A,05H
        LD (TVC_PALETTE_ID),A
        JP 602CH

; Replacement for the original 693FH-6942H attribute-store sequence used by
; the selection highlighter. Preserve OR 40H, the attribute write, registers,
; flags, and the final HL increment, while recoloring the native TVC cell.
TVC_STORE_ATTRIBUTE_AND_REDRAW:
        OR 40H
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        LD B,(HL)                ; old Spectrum attribute
        LD (HL),A
        LD E,A                   ; new Spectrum attribute
        LD A,L
        AND 1FH
        LD C,A                  ; attribute column
        LD A,H
        SUB 58H
        ADD A,A
        ADD A,A
        ADD A,A
        LD D,A                  ; attribute row bits 3-4
        LD A,L
        RRCA
        RRCA
        RRCA
        RRCA
        RRCA
        AND 07H
        OR D                    ; complete attribute row 0-23
        CALL TVC_RECOLOR_ATTRIBUTE_CELL
        POP HL
        POP DE
        POP BC
        POP AF
        INC HL
        RET

; Replacement for all four control-method handlers (B0E8H, B0FDH, B117H, and
; B136H). Preserve their active-low action byte: bit 0 fire, bit 1 up, bit 2
; down, bit 3 right, bit 4 left. The keyboard handler reads Space, Q, A, P,
; and O from Spectrum rows FDH, FBH, DFH, and 7FH; the Spectrum joysticks
; return the same bits. Read those five keys and the TVC joystick on keyboard
; row 8 together, so no control method needs to be selected.
TVC_GAME_KEYS:
        LD E,0FFH

        READ_KEY_ROW 02H        ; row 2: Q at column 6
        BIT 6,A
        JR NZ,.a
        RES 1,E

.a:
        READ_KEY_ROW 04H        ; row 4: A at column 6
        BIT 6,A
        JR NZ,.op
        RES 2,E

.op:
        READ_KEY_ROW 03H        ; row 3: O at column 2, P at column 6
        BIT 2,A
        JR NZ,.p
        RES 4,E
.p:
        BIT 6,A
        JR NZ,.space
        RES 3,E

.space:
        READ_KEY_ROW 07H        ; row 7: Space at column 5
        BIT 5,A
        JR NZ,.joystick
        RES 0,E

.joystick:
        READ_KEY_ROW 08H        ; row 8: fire/up/down/right/left
        BIT 3,A                 ; external joystick fire
        JR NZ,.up
        RES 0,E
.up:
        BIT 1,A                 ; Up
        JR NZ,.down
        RES 1,E
.down:
        BIT 2,A                 ; Down
        JR NZ,.right
        RES 2,E
.right:
        BIT 5,A                 ; Right
        JR NZ,.left
        RES 3,E
.left:
        BIT 6,A                 ; Left
        JR NZ,.done
        RES 4,E

.done:
        LD BC,7FFEH            ; match the original handler's return state
        LD D,00H
        LD A,E
        RET

; Replacement for B15CH mode 1 scenario IDs. TVC_SAVELOAD already rejected
; save/verify and ID 67H; A and B both hold the selected block ID.
; ID 68H is the original EXPANSION option, which on tape loaded whichever
; expansion block came next. EXP.CAS, read into the B621H-BFFFH half of the
; payload area, asks which one and returns its ID 68H-71H, or 00H for X; the
; failure flag then makes B1C3H redraw the scenario menu.
TVC_MULTILOAD:
        CP 68H
        JR NZ,.id
        LD DE,TVC_EXPANSION_NAME
        LD HL,0000H             ; no U3 half
        CALL TVC_LOAD_PAYLOAD
        OR A
        JP NZ,TVC_MULTILOAD_FAIL
        CALL 0B621H
        OR A                    ; 00H: X, back to the scenario menu
        JP Z,TVC_MULTILOAD_FAIL
.id:
        LD (TVC_SCENARIO_ID),A
        CALL TVC_SCENARIO_NAMES
        JP NZ,TVC_MULTILOAD_FAIL
        CALL TVC_LOAD_GAME_PAYLOAD
        OR A
        JP NZ,TVC_MULTILOAD_FAIL
        LD A,(TVC_SCENARIO_ID)
        CALL TVC_LOAD_SCENARIO_GRAPHICS
        OR A
        JP NZ,TVC_MULTILOAD_FAIL
        LD (0B15BH),A           ; original success flag
        RET

; Input A = scenario block ID 64H-66H or 68H-71H. Output Z with
; DE = Lxx payload name and HL = Gxx graphics name, xx being the ID in hex;
; NZ for any other ID.
TVC_SCENARIO_NAMES:
        CP 67H                  ; saved game
        JR Z,.bad
        CP 64H
        JR C,.bad
        CP 72H
        JR NC,.bad
        LD C,A
        RRCA
        RRCA
        RRCA
        RRCA
        LD HL,TVC_BLOCK_NAME+2
        CALL TVC_SCENARIO_NAME_DIGIT
        LD A,C
        CALL TVC_SCENARIO_NAME_DIGIT
        LD DE,TVC_BLOCK_NAME
        LD HL,TVC_GRAPHICS_NAME
        XOR A
        RET
.bad:
        OR A                    ; every rejected ID is nonzero
        RET

; Store the hex digit for the low nibble of A at (HL) in both names.
TVC_SCENARIO_NAME_DIGIT:
        AND 0FH
        ADD A,90H
        DAA
        ADC A,40H
        DAA
        LD (HL),A
        LD DE,TVC_GRAPHICS_NAME-TVC_BLOCK_NAME
        PUSH HL
        ADD HL,DE
        LD (HL),A
        POP HL
        INC HL
        RET

; Load the pre-coloured Gxx tile file for scenario ID A. Output A follows
; LOAD_BLOCK, or is nonzero without loading for an unknown ID.
TVC_LOAD_SCENARIO_GRAPHICS:
        LD (TVC_SCENARIO_ID),A
        CALL TVC_SCENARIO_NAMES
        LD A,01H
        RET NZ
        EX DE,HL
        CALL LOAD_NATIVE_GRAPHICS
        OR A
        RET NZ
        ; Adopt the scenario's CPC-derived pens 1-3; the next clear applies them.
        LD HL,TVC_GXX_PALETTE+1
        LD DE,TVC_PALETTES+1
        LD BC,0003H
        LDIR
        ; The Stardrive writes JP B897H, into its own payload, over the engine
        ; at 6F60H on each computer turn. Put the original JR NC,6F09H /
        ; LD (HL),A back so it does not reach the next scenario. A stays 00H.
        LD HL,0A730H
        LD (6F60H),HL
        LD HL,6F62H
        LD (HL),77H
        RET

TVC_MULTILOAD_FAIL:
        LD A,0B0H               ; U0, U1, U2, U3
        LD (0003H),A
        OUT (02H),A
        XOR A
        OUT (0CH),A
        LD A,01H
        LD (0B15BH),A
        RET

TVC_BLOCK_NAME:
        DB 3,"L00"              ; digits filled in by TVC_SCENARIO_NAMES
TVC_GRAPHICS_NAME:
        DB 3,"G00"
TVC_EXPANSION_NAME:
        DB 3,"EXP"
TVC_SCENARIO_ID:
        DB 00H                 ; last loaded scenario block ID, saved in SAVE.CAS

; Write the four values for ports 60H-63H. The CPC-derived presentation uses
; one palette on every screen, so the profile ID in A no longer selects
; colors; the profile hooks remain at their original transitions.
TVC_APPLY_PALETTE:
        LD HL,TVC_PALETTES
        LD BC,0060H
        LD E,04H
.next:
        LD A,(HL)
        OUT (C),A
        INC HL
        INC C
        DEC E
        JR NZ,.next
        JP TVC_BUILD_ATTRIBUTE_TABLE

TVC_PALETTES:
        ; CPC pens 0-3 as TVC colors. Starts as scenario 1's black, bright
        ; red (pink), bright magenta (pastel magenta), and bright white; each
        ; Gxx load replaces pens 1-3 with that scenario's CPC colors.
        DB 00H,44H,45H,55H

TVC_PALETTE_ID:
        DB 00H                 ; start with the scenario-menu profile
TVC_ATTRIBUTE_TABLE_PALETTE:
        DB 0FFH                ; B239H still holds the original font
TVC_CLEAR_SP:
        DW 0000H

; Build 64 delta/paper byte pairs at B239H, retiring the original Spectrum
; font after its printable glyphs have been converted offline. Dynamic text
; draws can then reduce an attribute to one lookup instead of mapping colors.
TVC_BUILD_ATTRIBUTE_TABLE:
        LD A,(TVC_PALETTE_ID)
        LD HL,TVC_ATTRIBUTE_TABLE_PALETTE
        CP (HL)
        RET Z
        LD (HL),A
        XOR A
.next:
        PUSH AF
        CALL TVC_SELECT_INK
        LD A,(TVC_INK_SLOT)
        CALL TVC_SLOT_PATTERN
        LD B,A
        LD A,(TVC_PAPER_SLOT)
        CALL TVC_SLOT_PATTERN
        LD C,A
        XOR B
        LD B,A
        POP AF
        PUSH AF
        ADD A,A
        LD E,A
        LD D,00H
        LD HL,0B239H
        ADD HL,DE
        LD (HL),B
        INC HL
        LD (HL),C
        POP AF
        INC A
        CP 40H
        JR NZ,.next
        RET

; Replacement for the hardware-specific body at 602DH. The retired Spectrum
; bitmap area now holds native glyph data, so preserve only the game's 768-byte
; attribute state and clear VID0 directly.
TVC_CLEAR_SCREEN:
        PUSH AF
        LD HL,5AFFH
        LD DE,5AFEH
        LD BC,02FFH
        LD (HL),A
        LDDR
        SET_VIDEO_MODE 01H      ; GRAPHICS 4, preserve sound/control bits
        XOR A
        OUT (0CH),A             ; page 2 and display both select VID0
        LD A,(0003H)
        PUSH AF
        AND 0DFH                ; map VID0 into page 2
        LD (0003H),A
        OUT (02H),A
        ; Play keeps interrupts disabled, so the stack can fill the displayed
        ; 12 KiB with paper black and preserve the hidden native assets.
        DI
        LD (TVC_CLEAR_SP),SP
        LD SP,0B000H
        LD HL,0000H
        LD B,00H                ; 256 passes of 48 bytes
.fill:
        REPT 24
        PUSH HL
        ENDR
        DJNZ .fill
        LD SP,(TVC_CLEAR_SP)
        POP AF
        LD (0003H),A
        OUT (02H),A             ; restore U2 while leaving U3 mapped
        LD A,(TVC_PALETTE_ID)
        CALL TVC_APPLY_PALETTE
        POP AF                  ; original clear preserved its input attribute
        RET

; Input A is a Spectrum attribute. Select GRAPHICS 4 slots for both ink and
; paper through the active profile's eight-entry color map. This preserves
; reverse-video attributes such as 70H (black ink on bright-yellow paper).
TVC_SELECT_INK:
        PUSH AF
        AND 07H
        CALL TVC_MAP_COLOR
        LD (TVC_INK_SLOT),A
        POP AF
        RRCA
        RRCA
        RRCA
        AND 07H
        CALL TVC_MAP_COLOR
        LD (TVC_PAPER_SLOT),A
        OR A
        RET Z                   ; black paper needs no collision fallback
        LD C,A
        LD A,(TVC_INK_SLOT)
        CP C
        RET NZ
        XOR A
        LD (TVC_INK_SLOT),A  ; same non-black slot: use black ink
        RET

; Input A is a Spectrum color index 0-7. Output A is the active profile's
; GRAPHICS 4 palette slot.
TVC_MAP_COLOR:
        LD E,A
        LD A,(TVC_PALETTE_ID)
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,E
        LD E,A
        LD D,00H
        LD HL,TVC_INK_PALETTE_MAPS
        ADD HL,DE
        LD A,(HL)
        RET
TVC_INK_PALETTE_MAPS:
        ; Spectrum inks: black, blue, red, magenta, green, cyan, yellow, white
        ; Matches the CPC release: green/cyan/blue labels in pastel magenta,
        ; red/magenta prompts in pink, yellow/white text and highlights white.
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 0
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 1
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 2
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 3
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 4
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 5
        DB 00H,02H,01H,01H,02H,02H,03H,03H ; profile 6

; Convert a GRAPHICS 4 palette slot to the byte pattern for four pixels.
; Input A = slot 0-3, output A = 00H/F0H/0FH/FFH.
TVC_SLOT_PATTERN:
        LD E,A
        LD D,00H
        LD HL,TVC_SLOT_PATTERNS
        ADD HL,DE
        LD A,(HL)
        RET
TVC_SLOT_PATTERNS:
        DB 00H,0F0H,0FH,0FFH

; Input L = character row, H = byte column. Output BC = 5800H attribute and
; HL = VID0 cell address. DE is preserved.
TVC_CELL_ADDRESS:
        LD A,L
        RRCA
        RRCA
        RRCA
        LD B,A
        AND 0E0H
        OR H
        LD C,A
        LD A,B
        AND 03H
        OR 58H
        LD B,A
        LD A,L
        ADD A,A
        ADD A,80H
        LD L,H
        SLA L
        LD H,A
        RET

; Input A is the original character code. Printable codes 20H-7FH were
; converted offline into the loader-resident TVC_NATIVE_FONT table. Like the
; original, preserve HL and DE, return B=0 and A=(5D00H), and keep C.
TVC_DRAW_NORMAL:
        PUSH HL
        PUSH DE
        PUSH BC
        CALL TVC_TEXT_FONT
        LD HL,(5CFEH)
        LD A,(5D00H)
        CALL TVC_TEXT_CELL
.row:
        LD A,(DE)
        AND B
        XOR C
        LD (HL),A
        INC L
        INC DE
        LD A,(DE)
        AND B
        XOR C
        LD (HL),A
        INC DE
        LD A,L                  ; next raster; the cell ends on an even page
        ADD A,3FH
        LD L,A
        JR NC,.row
        INC H
        BIT 0,H
        JR NZ,.row
        CALL TVC_TEXT_DONE
        POP BC
        LD B,00H
        LD A,(5D00H)
        POP DE
        POP HL
        RET

; Original 64F7H contract: draw one character as two cells, rows (5CFEH)
; and (5CFEH)+1, attributes (5D00H) and (5D01H); preserve all registers.
TVC_DRAW_DOUBLE:
        PUSH HL
        PUSH DE
        PUSH BC
        PUSH AF
        CALL TVC_TEXT_FONT
        LD HL,(5CFEH)
        LD A,(5D00H)
        CALL TVC_DRAW_DOUBLE_HALF
        LD HL,(5CFEH)
        INC L
        LD A,(5D01H)
        CALL TVC_DRAW_DOUBLE_HALF
        POP AF
        POP BC
        POP DE
        POP HL
        RET

; Draw four native source rows at DE twice each into one cell. Input A is
; the attribute, L the row, H the column. DE advances by eight bytes.
TVC_DRAW_DOUBLE_HALF:
        CALL TVC_TEXT_CELL
.row:
        LD A,(DE)
        AND B
        XOR C
        LD (HL),A
        SET 6,L                 ; source rows start on even rasters
        LD (HL),A
        RES 6,L
        INC L
        INC DE
        LD A,(DE)
        AND B
        XOR C
        LD (HL),A
        SET 6,L
        LD (HL),A
        INC DE
        LD A,L
        ADD A,3FH
        LD L,A
        JR NC,.row
        INC H
        BIT 0,H
        JR NZ,.row
TVC_TEXT_DONE:
        RESTORE_PAGING TVC_NATIVE_MAPPER
        RET

; Input A = character code. Output DE = its slot-3 native font rows.
TVC_TEXT_FONT:
        SUB 20H
        LD L,A
        LD H,00H
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD DE,TVC_NATIVE_FONT
        ADD HL,DE
        EX DE,HL
        RET

; Input A = attribute, L = character row, H = byte column. Store the
; attribute, return its B239H pair as B=ink XOR paper and C=paper, return
; HL as the VID0 cell, and map VID0 into page 2.
TVC_TEXT_CELL:
        PUSH AF
        CALL TVC_CELL_ADDRESS
        POP AF
        LD (BC),A
        AND 3FH
        ADD A,A
        ADD A,39H
        LD C,A
        LD B,0B2H
        LD A,(BC)
        INC C
        PUSH AF
        LD A,(BC)
        LD C,A
        POP AF
        LD B,A
        MAP_VID0_SAVING TVC_NATIVE_MAPPER
        RET

; All 185 scenario-specific large descriptors are converted offline. Entries
; 0-88 live in U0 at 2880H and entries 89-184 in U1 at 4000H.
; The original 612AH 11-by-11 map loop runs entirely from U1 and reads its map
; and descriptor data from U3. Cache the U2-resident descriptor pointer, map
; VID0 once, then let the original loop call the hidden mapped-only renderer.
TVC_DRAW_LARGE_GRID:
        XOR A
        LD (0B715H),A
        LD HL,612EH
        JR TVC_DRAW_DESCRIPTORS

; Replacement for the original 616EH single-descriptor draw used by the
; cursor restore and the 6181H/646CH/64B0H scroll redraws. A indexes the
; table at B716H; E79FH entries come from the precolored cache.
TVC_DRAW_TILE:
        LD HL,TVC_DRAW_LARGE_LOOKUP_MAPPED
TVC_DRAW_DESCRIPTORS:
        LD DE,(0B716H)
        LD (TVC_LARGE_DESCRIPTOR_PTR),DE
        LD C,A
        MAP_VID0_SAVING TVC_NATIVE_MAPPER
        LD A,C
        CALL TVC_JP_HL
        RESTORE_PAGING TVC_NATIVE_MAPPER
        RET
TVC_JP_HL:                      ; CALL TVC_JP_HL calls the routine at HL
        JP (HL)

; Replacement for the original 60AFH glyph draw. A is a Spectrum glyph; the
; Gxx glyph map selects its CPC tile, or the raw converter when none matches.
TVC_DRAW_LARGE:
        LD C,A
        MAP_VID0_SAVING TVC_NATIVE_MAPPER
        CALL TVC_DRAW_LARGE_GLYPH_MAPPED
        RESTORE_PAGING TVC_NATIVE_MAPPER
        RET

; Native replacement for the common 844CH Spectrum pixel plotter. It keeps
; the original contract: Y=(5DA3H) and X=(5DA4H) before the 0808H inset;
; mode (5DA6H) 1 clears, 2 inverts, and any other value sets and stores the
; logical collision mask at 5DA5H. A pixel is "set" when it is not the cell's
; paper. Set writes the cell's ink, clear writes paper, and invert XORs the
; pixel with ink XOR paper. Patterns come from the cell's B239H delta/paper
; pair. A returns the updated VID0 byte; C is clobbered.
TVC_PLOT_PIXEL:
        LD DE,(5DA3H)
        LD HL,0808H
        ADD HL,DE               ; L=Y, H=X
        LD A,L                  ; attribute 5800H + (Y AND F8H)*4 + X/8
        RLCA
        RLCA
        LD E,A
        AND 03H
        OR 58H
        LD D,A
        LD A,H
        RRCA
        RRCA
        RRCA
        XOR E
        AND 1FH
        XOR E
        LD E,A
        LD A,(DE)
        AND 3FH
        ADD A,A
        ADD A,39H               ; B239H + 2*attribute stays inside B2xxH
        LD E,A
        LD D,0B2H
        LD A,(DE)               ; ink XOR paper
        INC E
        EX DE,HL
        XOR (HL)
        LD L,(HL)               ; paper pattern
        LD H,A                  ; ink pattern
        EX DE,HL                ; D=ink, E=paper, H=X, L=Y
        LD A,H                  ; B = 88H >> (X AND 3)
        RRCA
        LD A,88H
        JR NC,.mask_bit1
        RRCA
.mask_bit1:
        BIT 1,H
        JR Z,.mask_done
        RRCA
        RRCA
.mask_done:
        LD B,A
        LD A,L                  ; HL = 8000H + Y*64 + X/4
        RRCA
        RRCA
        LD L,A
        LD A,H
        RRCA
        RRCA
        XOR L
        AND 3FH
        XOR L
        LD H,L
        LD L,A
        LD A,H
        AND 3FH
        OR 80H
        LD H,A
        LD A,(0003H)
        LD C,A
        AND 0DFH
        LD (0003H),A
        OUT (02H),A
        LD A,(5DA6H)
        CP 01H
        JR Z,.clear
        CP 02H
        JR Z,.invert
        ; A Spectrum bit is set wherever the pixel is not paper, whatever ink
        ; drew it: the cell's attribute may have changed since (wall pixels
        ; under a trajectory or crosshair attribute still block shots).
        LD A,(HL)
        XOR E
        AND B
        JR Z,.store_collision
        LD A,0F0H               ; L bit 0 is X bit 2: select 80H >> (X AND 7)
        BIT 0,L
        JR Z,.collision
        LD A,0FH
.collision:
        AND B
.store_collision:
        LD (5DA5H),A
        LD A,(HL)
        XOR D
        AND B
        JR .write
.invert:
        LD A,D                  ; toggle by ink XOR paper: paper and ink swap,
        XOR E                   ; any other color changes reversibly, so a
        AND B                   ; second XOR restores walls under the cross
        JR .write
.clear:
        LD A,(HL)
        XOR E
        AND B
.write:
        XOR (HL)
        LD (HL),A
        LD E,A
.restore:
        LD A,C
        LD (0003H),A
        OUT (02H),A
        LD A,E
        RET

; Recolor one cell after the game changes only its Spectrum attribute. Input
; A=row, C=column, B=old attribute, E=new attribute.
TVC_RECOLOR_ATTRIBUTE_CELL:
        LD (TVC_NATIVE_ROW),A
        LD A,C
        LD (TVC_NATIVE_COLUMN),A
        LD A,E
        LD (TVC_RECOLOR_NEW_ATTRIBUTE),A
        LD A,B
        CALL TVC_SELECT_INK
        LD A,(TVC_INK_SLOT)
        LD (TVC_OLD_INK_SLOT),A
        LD A,(TVC_PAPER_SLOT)
        LD (TVC_OLD_PAPER_SLOT),A
        LD A,(TVC_RECOLOR_NEW_ATTRIBUTE)
        CALL TVC_SELECT_INK
        LD A,(TVC_INK_SLOT)
        LD C,A
        LD A,(TVC_OLD_PAPER_SLOT)
        CP C
        JR NZ,.no_swap
        LD A,(TVC_PAPER_SLOT)
        LD C,A
        LD A,(TVC_OLD_INK_SLOT)
        CP C
        JR NZ,.no_swap
        CALL TVC_SLOT_PATTERN
        LD C,A
        LD A,(TVC_OLD_PAPER_SLOT)
        CALL TVC_SLOT_PATTERN
        XOR C
        JR .set_xor
.no_swap:
        XOR A                    ; collision fallback keeps the rendered pair
.set_xor:
        LD (TVC_RECOLOR_DELTA),A
        MAP_VID0_SAVING TVC_NATIVE_MAPPER
        LD HL,(TVC_NATIVE_ROW)
        CALL TVC_CELL_ADDRESS
        LD A,(TVC_RECOLOR_DELTA)
        LD C,A
        LD B,08H
.row:
        LD A,(HL)
        XOR C
        LD (HL),A
        INC HL
        LD A,(HL)
        XOR C
        LD (HL),A
        LD A,L
        ADD A,3FH
        LD L,A
        JR NC,.next
        INC H
.next:
        DJNZ .row
        RESTORE_PAGING TVC_NATIVE_MAPPER
        RET

; Batch-only replacement for the original 616EH tile descriptor lookup; VID0
; must already be mapped. The Gxx file supplies three lookup pages: E79FH
; descriptor -> tile, E65FH descriptor -> tile, and Spectrum glyph -> tile.
; A descriptor column value of FEH defers to the live glyph (E65FH unit
; sprites rewritten by 6D10H), and FDH does the same with pens 1 and 3
; swapped (a derived scenario's unit kind that shares another kind's CPC
; sprites); a glyph map value of FFH, or any other descriptor table, uses
; the raw Spectrum converter.
TVC_DRAW_LARGE_LOOKUP_MAPPED:
        LD B,A
        LD L,A
        LD H,00H
        ADD HL,HL
        LD DE,(TVC_LARGE_DESCRIPTOR_PTR)
        ADD HL,DE
        LD A,(HL)
        LD (5D00H),A
        INC HL
        LD C,(HL)
        LD HL,0E79FH
        OR A
        SBC HL,DE
        LD H,TVC_MAP_COLUMN_PAGE
        JR Z,.column
        LD HL,0E65FH
        OR A
        SBC HL,DE
        JR NZ,TVC_DRAW_LARGE_GLYPH_MAPPED
        LD H,TVC_TEMP_COLUMN_PAGE
.column:
        LD L,B
        LD A,(HL)
        CP 0FDH
        JR C,TVC_DRAW_LARGE_TILE
        JR NZ,TVC_DRAW_LARGE_GLYPH_MAPPED
        LD (TVC_PEN_SWAP),A     ; nonzero: swap this draw's pens 1 and 3
; Input C = Spectrum glyph and (5D00H) = attribute; VID0 mapped.
TVC_DRAW_LARGE_GLYPH_MAPPED:
        LD H,TVC_GLYPH_MAP_PAGE
        LD L,C
        LD A,(HL)
        INC A
        JR Z,TVC_DRAW_LARGE_LOOKUP_RAW
        DEC A
TVC_DRAW_LARGE_TILE:
        LD DE,TVC_LARGE_NATIVE_LOW_RUN
        CP 59H
        JR C,.low
        SUB 59H
        LD DE,TVC_LARGE_NATIVE_HIGH_RUN
.low:
        RRCA                    ; HL = A*64 for A below 60H
        RRCA
        LD H,A
        AND 0C0H
        LD L,A
        XOR H
        LD H,A
        ADD HL,DE
        JR TVC_DRAW_LARGE_SOURCE_MAPPED
TVC_DRAW_LARGE_LOOKUP_RAW:
        LD A,C
        CALL TVC_CONVERT_RAW_LARGE_MAPPED
        LD HL,TVC_LARGE_NATIVE_SCRATCH_RUN

; Draw one final-color 16x16 native source at HL. VID0 must already be mapped.
TVC_DRAW_LARGE_SOURCE_MAPPED:
        PUSH HL
        LD HL,(5CFEH)
        CALL TVC_CELL_ADDRESS
        LD A,(5D00H)
        LD (BC),A
        INC C
        LD (BC),A
        LD A,C
        ADD A,20H
        LD C,A
        LD A,(5D00H)
        JR NC,.lower_attribute
        INC B
.lower_attribute:
        LD (BC),A
        DEC C
        LD (BC),A
        EX DE,HL
        POP HL
        LD A,(TVC_PEN_SWAP)
        OR A
        JP NZ,TVC_COPY_LARGE_SWAPPED

; Copy one scanline-ordered 16x16 tile. HL is 64 contiguous source bytes and
; DE is the first VID0 byte. Keep this hot loop in U0: opcode fetches from
; VID0 incur video wait states. LDI's BC count ends the tile.
TVC_COPY_LARGE_SCANLINES:
        LD BC,0040H
.row:
        LDI
        LDI
        LDI
        LDI
        RET PO
        LD A,E
        ADD A,3CH
        LD E,A
        JR NC,.row
        INC D
        JR .row

; Writable state kept inside the support image. The native large table
; begins at 2880H; an ASSERT at the end of the image rejects any overlap.
TVC_INK_SLOT:
        DB 00H                  ; TVC_SELECT_INK result: ink palette slot 0-3
TVC_PAPER_SLOT:
        DB 00H                  ; and paper palette slot 0-3
TVC_LARGE_SOURCE_PTR:
        DW 0000H                ; unused; kept so the image layout is unchanged
TVC_LARGE_DESCRIPTOR_PTR:
        DW 0000H                ; the descriptor table (B716H) of this draw
TVC_LARGE_TABLE_LOADED:
        DB 00H                  ; nonzero: the large-glyph table is built
TVC_TEMP_LARGE_LOADED:
        DB 00H                  ; its value saved across a temporary screen
TVC_RAW_LARGE_GLYPH:
        DB 00H                  ; glyph TVC_CONVERT_RAW_LARGE_MAPPED converts
TVC_PEN_SWAP:
        DB 00H                  ; nonzero: the next tile copy swaps pens 1 and 3
TVC_LARGE_CONVERT_DEST:
        DW 0000H                ; TVC_CONVERT_LARGE_SOURCE destination
TVC_NATIVE_ROW:
        DB 00H                  ; TVC_RECOLOR_ATTRIBUTE_CELL row; loaded with
TVC_NATIVE_COLUMN:
        DB 00H                  ; the column as L, H for TVC_CELL_ADDRESS
TVC_NATIVE_MAPPER:
        DB 00H                  ; paging saved by MAP_VID0_SAVING
TVC_OLD_INK_SLOT:
        DB 00H                  ; recolor: the old attribute's slots
TVC_OLD_PAPER_SLOT:
        DB 00H
TVC_RECOLOR_DELTA:
        DB 00H                  ; recolor: the XOR applied to the cell's bytes
TVC_RECOLOR_NEW_ATTRIBUTE:
        DB 00H                  ; recolor: the new Spectrum attribute

; Read the 49DFH game payload to B621H-FFFFH. VT-DOS selects the 64K+ page-0
; alias for any transfer that reaches C000H, so every device read stays at or
; below BFFFH. The U3 half is staged at 2880H. A scenario load replaces that
; area from Gxx immediately; a saved-game load rebuilds it from E8DFH.
; Input DE is the length-prefixed filename. Output A matches LOAD_BLOCK.
; TVC_LOAD_PAYLOAD takes HL = C000H for the whole payload, or 0000H to stop
; after B621H-BFFFH (EXP.CAS).
TVC_LOAD_GAME_PAYLOAD:
        LD HL,0C000H
TVC_LOAD_PAYLOAD:
        LD (TVC_LOAD_PAYLOAD_U3),HL
        LD A,0B0H               ; U0, U1, U2, U3
        LD (0003H),A
        OUT (02H),A
        LD A,0D0H
        LD (1705H),A
        OR 03H
        CALL TVC_END_DOS
        OR A
        RET NZ

        LD BC,0010H
        LD DE,19DFH
        CALL TVC_READ_OPEN_BLOCK
        OR A
        JR NZ,.close

        LD BC,0C000H-0B621H     ; 09DFH, last byte BFFF
        LD DE,0B621H
        CALL TVC_READ_OPEN_BLOCK
        OR A
        JR NZ,.close

        LD DE,(TVC_LOAD_PAYLOAD_U3)
.chunk:
        LD A,D                  ; zero: past FFFFH, or no U3 half requested
        OR E
        JR Z,.close
        PUSH DE
        LD BC,1000H
        LD DE,TVC_LARGE_NATIVE_LOW_RUN
        CALL TVC_READ_OPEN_BLOCK
        POP HL
        OR A
        JR NZ,.close
        ; TVC_END_DOS already restored B0H, so C000H is U3 for this copy.
        LD D,H
        LD E,L
        LD HL,TVC_LARGE_NATIVE_LOW_RUN
        LD BC,1000H
        LDIR
        JR .chunk

.close:
        PUSH AF
        DOS_CALL 04H,TVC_END_DOS_DRIVE_OFF
        POP AF
        OR A
        RET

TVC_LOAD_PAYLOAD_U3:
        DW 0000H

; Block-read BC bytes to DE from the open input file. Output A as LOAD_BLOCK.
TVC_READ_OPEN_BLOCK:
        LD A,(1705H)
        OR 82H
        JP TVC_END_DOS

; VT-DOS returns with interrupts enabled. The firmware IM 1 stub then selects
; SYS or the disk ROM in page 3, and the command line can run and return to
; its caller. Laser Squad has no EI of its own. Restore U0/U1/U2/U3 and DI
; before the next game instruction fetches C000H-FFFFH.
TVC_END_DOS:
        CALL 001BH
        PUSH AF
        DI
        SET_PAGING 0B0H
        POP AF
        RET

TVC_SUPPORT_RUN_END:
        DEPHASE
TVC_SUPPORT_IMAGE_END:
TVC_SUPPORT_SIZE EQU TVC_SUPPORT_RUN_END-TVC_SUPPORT_RUN
        ASSERT TVC_SUPPORT_IMAGE <= TVC_SUPPORT_RUN, "the bootstrap's backward copy needs the image at or below its run address"
        ASSERT TVC_SUPPORT_RUN_END <= TVC_LARGE_NATIVE_LOW_RUN, "support image overlaps the native graphics at 2880H"

; The hidden code, assembled for BC00H. The bootstrap copies it into VID0
; before any VT-DOS call can reuse its U0 source range, freeing scarce U0
; support space. It runs only while VID0 is mapped into page 2.
TVC_HIDDEN_CODE_IMAGE:
        PHASE TVC_HIDDEN_CODE_RUN

; TVC_COPY_LARGE_SCANLINES with pens 1 and 3 swapped, for a unit drawn
; through a FDH descriptor column entry; clears TVC_PEN_SWAP. A pen-1 pixel
; has only its high-nibble bit set (F0H pattern) and pen 3 both, so toggle
; the low-nibble bit wherever the high one is set. Runs from VID0, but only
; for those units.
TVC_COPY_LARGE_SWAPPED:
        XOR A
        LD (TVC_PEN_SWAP),A
        LD B,10H
.row:
        LD C,04H
.byte:
        LD A,(HL)
        RLCA
        RLCA
        RLCA
        RLCA
        AND 0FH
        XOR (HL)
        LD (DE),A
        INC HL
        INC E                   ; a 4-byte cell never crosses a 64-byte line
        DEC C
        JR NZ,.byte
        LD A,E
        ADD A,3CH
        LD E,A
        JR NC,.next
        INC D
.next:
        DJNZ .row
        RET

; Convert one original Spectrum glyph to the 64-byte U0 scratch buffer using
; its current attribute. This is only for non-map callers and temporary
; descriptor tables; the main E79FH map never executes it.
TVC_CONVERT_RAW_LARGE_MAPPED:
        LD (TVC_RAW_LARGE_GLYPH),A
        LD A,(5D00H)
        CALL TVC_SET_LARGE_CONVERT_COLOR
        LD A,(TVC_RAW_LARGE_GLYPH)
        LD L,A
        LD H,00H
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD DE,0E8DFH
        ADD HL,DE
        LD DE,TVC_LARGE_NATIVE_SCRATCH_RUN
        JP TVC_CONVERT_LARGE_SOURCE

; Build the converter's nibble table for one Spectrum attribute. Entry n and
; entry n*16 of the B000H page hold the final byte for Spectrum nibble n:
; paper XOR ((n*11H) AND (ink XOR paper)). Skip the rebuild when the
; delta/paper pair is unchanged.
TVC_SET_LARGE_CONVERT_COLOR:
        CALL TVC_SELECT_INK
        LD A,(TVC_INK_SLOT)
        CALL TVC_SLOT_PATTERN
        LD C,A
        LD A,(TVC_PAPER_SLOT)
        CALL TVC_SLOT_PATTERN
        LD B,A
        XOR C
        LD C,A
        LD HL,(TVC_CONVERT_PAIR)
        OR A
        SBC HL,BC
        RET Z
        LD (TVC_CONVERT_PAIR),BC
        LD D,TVC_CONVERT_TABLE_PAGE
        LD HL,TVC_CONVERT_TABLE_RUN+0FH
.entry:
        LD A,L
        RLCA
        RLCA
        RLCA
        RLCA
        LD E,A
        OR L
        AND C
        XOR B
        LD (HL),A
        LD (DE),A
        DEC L
        JP P,.entry
        RET

; Expand four quadrant-ordered Spectrum blocks into sixteen contiguous
; four-byte native scanlines. Input HL=Spectrum source, DE=native destination.
TVC_CONVERT_LARGE_SOURCE:
        LD (TVC_LARGE_CONVERT_DEST),DE
        CALL TVC_CONVERT_LARGE_QUADRANT
        LD DE,(TVC_LARGE_CONVERT_DEST)
        INC DE
        INC DE
        CALL TVC_CONVERT_LARGE_QUADRANT
        LD DE,(TVC_LARGE_CONVERT_DEST)
        LD A,E
        ADD A,20H
        LD E,A
        JR NC,.bottom_left
        INC D
.bottom_left:
        CALL TVC_CONVERT_LARGE_QUADRANT
        LD DE,(TVC_LARGE_CONVERT_DEST)
        LD A,E
        ADD A,22H
        LD E,A
        JR NC,.bottom_right
        INC D
.bottom_right:
        CALL TVC_CONVERT_LARGE_QUADRANT
        LD DE,(TVC_LARGE_CONVERT_DEST)
        LD A,E
        ADD A,40H
        LD E,A
        RET NC
        INC D
        RET

; Convert eight Spectrum bytes into one quadrant column of two native bytes per
; row. DE starts inside a 64-aligned destination, so its row offsets never
; carry and the quadrant ends when the row field (E AND 1CH) wraps to zero.
TVC_CONVERT_LARGE_QUADRANT:
        LD B,TVC_CONVERT_TABLE_PAGE
.byte:
        LD A,(HL)
        AND 0F0H
        LD C,A
        LD A,(BC)
        LD (DE),A
        INC E
        LD A,(HL)
        AND 0FH
        LD C,A
        LD A,(BC)
        LD (DE),A
        INC HL
        LD A,E
        ADD A,03H
        LD E,A
        AND 1CH
        JR NZ,.byte
        RET

; Last delta/paper pair in the B000H table. A delta of 01H is impossible, so
; the first conversion always builds the table.
TVC_CONVERT_PAIR:
        DB 01H                  ; delta
        DB 00H                  ; paper

TVC_HIDDEN_CODE_RUN_END:
        DEPHASE
TVC_HIDDEN_CODE_IMAGE_END:
TVC_HIDDEN_CODE_SIZE EQU TVC_HIDDEN_CODE_RUN_END-TVC_HIDDEN_CODE_RUN
        ASSERT TVC_HIDDEN_CODE_SIZE <= 0400H, "hidden code exceeds VID0 3C00H-3FFFH"
