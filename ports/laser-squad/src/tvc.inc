; TVC hardware helpers shared by the Laser Squad port sources.
;
; Each macro expands to exactly the instructions written out here, so a
; listing stays byte-for-byte predictable. Only macros live in this file: a
; module that IMPORTs the loader's symbols can include it without duplicate
; names.
;
; Firmware mirrors used below (TVC software notes, knowledge/tvc.md):
;   0003H  paging written to port 02H
;   0B11H  port 03H: keyboard row in bits 0-3
;   0B13H  port 06H: video mode in bits 0-1, sound and control bits above

; Set the paging to value, in the mirror and on port 02H. A = value.
        MACRO SET_PAGING value
        LD A,value
        LD (0003H),A
        OUT (02H),A
        ENDM

; Map VID0 into page 2 (paging bit 5 clear), keeping the other pages. The
; previous paging is stored at save for RESTORE_PAGING.
        MACRO MAP_VID0_SAVING save
        LD A,(0003H)
        LD (save),A
        AND 0DFH
        LD (0003H),A
        OUT (02H),A
        ENDM

; Put back the paging that MAP_VID0_SAVING stored at save.
        MACRO RESTORE_PAGING save
        LD A,(save)
        LD (0003H),A
        OUT (02H),A
        ENDM

; Select the video mode (1 = GRAPHICS 4, 2 = 16 colours) and keep the sound
; and control bits of port 06H.
        MACRO SET_VIDEO_MODE mode
        LD A,(0B13H)
        AND 0FCH
        OR mode
        LD (0B13H),A
        OUT (06H),A
        ENDM

; Read keyboard row 1-15: A = its columns, active low. The top half of
; port 03H keeps the firmware's value.
        MACRO READ_KEY_ROW row
        LD A,(0B11H)
        AND 0F0H
        OR row
        OUT (03H),A
        IN A,(58H)
        ENDM

; Write value to CRTC register reg.
        MACRO SET_CRTC reg, value
        LD A,reg
        OUT (70H),A
        LD A,value
        OUT (71H),A
        ENDM

; VT-DOS device call: function fn (03H open, 04H close, 82H block read)
; on the device selected at 1705H, through entry (001BH, or the loader's
; TVC_END_DOS wrapper once the game runs).
        MACRO DOS_CALL fn, entry
        LD A,(1705H)
        OR fn
        CALL entry
        ENDM
