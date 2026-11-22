; Laser Squad expansion scenario chooser (EXP.CAS).
;
; On the Spectrum, menu option 5 loads whichever ID-68H block comes next on
; the tape, so the player chose an expansion by positioning the tape. On disk,
; TVC_MULTILOAD reads this file to B621H-BFFFH, which the chosen scenario's
; payload overwrites immediately afterwards, and calls it. The list is printed
; through the original message printer at 6557H with the double-height
; settings that 675EH uses for the scenario menu; keys follow A276H.
;
; Output A = scenario block ID 68H-71H for keys 1-9 and 0, or 00H for X,
; which TVC_MULTILOAD reports as a failed load so B1C3H shows its menu again.
; TVC_KEY_SCAN comes from the loader's assembled TOML (build/, passed with -I).

        INCLUDE "tvc.inc"
        IMPORT "lasersqd_loader_bootstrap.toml"

        ORG 0B621H

EXPANSION_MENU:
        CALL 602CH              ; clear the screen as B1C3H does
        LD HL,5D09H
        LD (HL),08H             ; double-height text, as 675EH
        LD HL,4606H             ; prompt attribute, as 675EH
        LD (5D00H),HL
        LD HL,0AC06H            ; main dictionary, as 6774H
        LD (5D07H),HL
        LD HL,EXPANSION_TEXT
        LD (5D1FH),HL
        LD A,01H                ; first message after the leading separator
        CALL 6557H
        CALL 6A6DH              ; wait until the menu key is released

EXPANSION_KEY:
        CALL TVC_KEY_SCAN
        LD A,E
        LD HL,EXPANSION_KEYS
        LD BC,000AH
        CPIR
        JR Z,EXPANSION_DIGIT
        READ_KEY_ROW 06H        ; TVC keyboard row 6: X at column 2
        BIT 2,A
        JR NZ,EXPANSION_KEY
        XOR A
        JR EXPANSION_CHOSEN
EXPANSION_DIGIT:
        LD A,68H+9              ; C counts the keys after the match
        SUB C
EXPANSION_CHOSEN:
        PUSH AF
        XOR A
        CALL 0B5BEH             ; key click, as A2AAH
        POP AF
        RET

; Spectrum KEY-SCAN codes for 1-9 and 0, extending the A2B3H table.
EXPANSION_KEYS:
        DB 24H,1CH,14H,0CH,04H,03H,0BH,13H,1BH,23H

; Message codes: F5H row,column; F6H ink,paper attribute pair while double
; height is on; FBH/FCH literal characters on/off; "/" starts a new line.
; The attributes are those of scenario-menu message 6CH. Ten double-height
; lines fill rows 4-23, so the LASER SQUAD heading that message 53H draws
; above the scenario list is left out.
EXPANSION_TEXT:
        DB 7CH
        DB 0F5H,01H,05H
        DB 0FBH
        DB "WHICH EXPANSION ?"
        DB 0F6H,45H,05H         ; list attribute, as message 6CH
        DB "  X: BACK"
        DB 0F5H,04H,05H
        DB 0F6H,45H,05H         ; list attribute, as message 6CH
        DB "1: THE CYBER HORDES/"
        DB "2: PARADISE VALLEY/"
        DB "3: THE STARDRIVE/"
        DB "4: LASER PLATOON/"
        DB "5: DEAD CITY/"
        DB "6: SABOTEURS/"
        DB "7: THE MELTER SQUAD/"
        DB "8: THE ASSASSINS 2/"
        DB "9: HOSTILE TAKEOVER/"
        DB "0: RETURN TO THE MOONBASE"
        DB 0FCH
        DB 7CH
EXPANSION_MENU_END:
        ASSERT EXPANSION_MENU_END <= 0C000H, "menu exceeds the B621H-BFFFH read that loads it"
