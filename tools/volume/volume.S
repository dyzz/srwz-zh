# Separate volumes for voice, sound effects and music: three rows in the game's own system settings.
# build.py links this behind the 16:9 battle code and writes the calls and jumps that lead here.
#
# A level goes from 0 to 10; 10 is the game's own volume. Music and effects are commands to the sequence
# server (SEQ_RPC: 0xb0 music, 0xb1 effects), voices start with a volume of their own (VOICE_START).
# The levels lie in LANG.BIN next to the language, as what is missing to 10: voice << 12, effects << 20,
# music << 28. A file without them, and every older disc's reading of a file with them, stays as it was.
        .set noreorder
        .set noat
        .include "volume.inc"           # addresses of the game and of the language program, LAYOUT and LIST0_*
        .equ    VOICE, 0
        .equ    EFFECTS, 1
        .equ    MUSIC, 2
        .equ    FULL, 10
        .equ    PLAYER_FULL, 128        # the music player's own full volume (vocal_bgm/player.c)
        .equ    ROW, 0x80               # our row numbers: 0x80 + level index
        # the settings panel (the game's object)
        .equ    LIST, 8                 # its row numbers
        .equ    KIND, 22                # 0 on the map, 1 in the intermission
        .equ    COUNT, 23
        .equ    CURSOR, 24
        .equ    DIALOG, 25              # 1 while its message box is open
        .text

# ---- sound ----------------------------------------------------------------------------------------------
# scale(value, level index) -> value * level / 10
scale:
        sll     $a1, $a1, 2
        lui     $t9, %hi(levels)
        addu    $t9, $t9, $a1
        lw      $t9, %lo(levels)($t9)
        mult    $a0, $t9
        mflo    $v0
        li      $t8, FULL
        nop
        divu    $zero, $v0, $t8
        jr      $ra
        mflo    $v0

# native_rpc(command, value): SEQ_RPC behind its first two instructions, where the music player sits.
native_rpc:
        addiu   $sp, $sp, -32
        j       SEQ_RPC + 8
        andi    $v0, $a0, 0x8000

# Replaces the calls SEQ_RPC(0xb0, value).
        .globl  volume_music
volume_music:
        lui     $t9, %hi(last_music)
        sw      $a1, %lo(last_music)($t9)
        sltiu   $t8, $a1, PLAYER_FULL
        bnez    $t8, 1f
        move    $t7, $a1
        li      $t7, PLAYER_FULL
1:      lui     $t9, %hi(last_player)
        b       send_music
        sw      $t7, %lo(last_player)($t9)

# Replaces the calls SEQ_RPC(0x40, song): a song of the music player starts at full volume, whatever the
# original song's loudness is.
        .globl  volume_song
volume_song:
        addiu   $sp, $sp, -16
        sd      $ra, 0($sp)
        jal     SEQ_RPC
        nop
        ld      $ra, 0($sp)
        addiu   $sp, $sp, 16
        li      $t8, PLAYER_FULL
        lui     $t9, %hi(last_player)
        sw      $t8, %lo(last_player)($t9)
        lui     $t9, %hi(levels + 4 * MUSIC)
        lw      $t9, %lo(levels + 4 * MUSIC)($t9)
        li      $t8, FULL
        bne     $t8, $t9, send_music
        nop
        jr      $ra
        nop

# send_music(): what the game last asked for, at our level. The player and the sequence server get the same
# command unless their volumes differ; the player takes the first one only.
send_music:
        addiu   $sp, $sp, -32
        sd      $ra, 0($sp)
        sd      $s0, 8($sp)
        lui     $t9, %hi(last_music)
        lw      $a0, %lo(last_music)($t9)
        bltz    $a0, 2f                         # no music yet
        nop
        jal     scale
        li      $a1, MUSIC
        move    $s0, $v0
        lui     $t9, %hi(last_player)
        lw      $a0, %lo(last_player)($t9)
        jal     scale
        li      $a1, MUSIC
        sw      $v0, 16($sp)
        move    $a1, $v0
        jal     SEQ_RPC
        li      $a0, 0xb0
        lw      $t9, 16($sp)
        beq     $t9, $s0, 2f
        move    $a1, $s0
        jal     native_rpc
        li      $a0, 0xb0
2:      ld      $ra, 0($sp)
        ld      $s0, 8($sp)
        jr      $ra
        addiu   $sp, $sp, 32

# Replaces the calls SEQ_RPC(0xb1, value).
        .globl  volume_effects
volume_effects:
        lui     $t9, %hi(last_effects)
        sw      $a1, %lo(last_effects)($t9)
send_effects:
        addiu   $sp, $sp, -16
        sd      $ra, 0($sp)
        lui     $t9, %hi(last_effects)
        lw      $a0, %lo(last_effects)($t9)
        bltz    $a0, 1f
        nop
        jal     scale
        li      $a1, EFFECTS
        move    $a1, $v0
        jal     SEQ_RPC
        li      $a0, 0xb1
1:      ld      $ra, 0($sp)
        jr      $ra
        addiu   $sp, $sp, 16

# Replaces the calls VOICE_START(..., a3 = t0 = volume, ...): left and right.
        .globl  volume_voice
volume_voice:
        lui     $t9, %hi(levels + 4 * VOICE)
        lw      $t9, %lo(levels + 4 * VOICE)($t9)
        mult    $a3, $t9
        mflo    $v0
        li      $t8, FULL
        nop
        divu    $zero, $v0, $t8
        mflo    $a3
        j       VOICE_START
        move    $t0, $a3

# ---- rows of the settings panel ---------------------------------------------------------------------------
# Replace the two functions that look up a row: (panel) the one under the cursor, (panel, index) any.
        .globl  row_current
row_current:
        lb      $a1, CURSOR($a0)
        .globl  row_at
row_at:
        lw      $v1, LIST($a0)
        sll     $a1, $a1, 24
        sra     $a1, $a1, 24
        addu    $v1, $v1, $a1
        lbu     $a0, 0($v1)
        andi    $v0, $a0, ROW
        bnez    $v0, 1f
        sll     $v1, $a0, 3
        subu    $v1, $v1, $a0
        sll     $v1, $v1, 2
        lui     $v0, %hi(ROWS)
        addiu   $v0, $v0, %lo(ROWS)
        jr      $ra
        addu    $v0, $v0, $v1
1:      andi    $a0, $a0, 3                     # ours, with the label of this language
        sll     $t0, $a0, 2
        sll     $v0, $t0, 3
        subu    $v0, $v0, $t0                   # index * 28
        lui     $t2, %hi(rows)
        addiu   $t2, $t2, %lo(rows)
        addu    $v0, $v0, $t2
        lui     $t2, LANG_HI
        lw      $t2, LANG_LO($t2)
        beqz    $t2, 2f
        lui     $t3, %hi(labels)
        addiu   $t3, $t3, 12
2:      addu    $t3, $t3, $t0
        lw      $t3, %lo(labels)($t3)
        jr      $ra
        sw      $t3, 0($v0)

# Replaces the TEXT_DRAW call of a row's choices (text, x, y, packet, z, 0; s3 the row) -> packet.
# Our rows get a gauge instead: MIN, ten arrows on a red to blue bar, MAX.
        .globl  choice
choice:
        lui     $t9, %hi(rows)
        addiu   $t9, $t9, %lo(rows)
        subu    $t9, $s3, $t9
        sltiu   $t8, $t9, 3 * 28
        bnez    $t8, gauge
        nop
        j       TEXT_DRAW
        nop
gauge:
        addiu   $sp, $sp, -80
        sd      $ra, 0($sp)
        sd      $s0, 8($sp)
        sd      $s1, 16($sp)
        sd      $s2, 24($sp)
        sd      $s4, 32($sp)
        sd      $s5, 40($sp)
        move    $s0, $a1                        # x of the row's label
        move    $s1, $a2                        # y
        move    $s2, $t0                        # z
        move    $s4, $a3                        # packet
        li      $t8, 28
        divu    $zero, $t9, $t8
        mflo    $s5                             # level index

        # one GIF tag for the blend, one for all the quads: PRIM, then colour and corner four times
        li      $t0, 0x8001
        li      $t1, 0x10000000
        sw      $t0, 0($s4)
        sw      $t1, 4($s4)
        li      $t0, 14                         # A+D
        sd      $t0, 8($s4)
        li      $t0, 0x44                       # source over destination
        sd      $t0, 16($s4)
        li      $t0, 0x42                       # ALPHA_1
        sd      $t0, 24($s4)
        li      $t0, 0x8000 + BAR_QUADS + 10
        li      $t1, 0xa4264000                 # ten registers, REGLIST
        sw      $t0, 32($s4)
        sw      $t1, 36($s4)
        li      $t0, 0x14141410
        li      $t1, 0xf4
        sw      $t0, 40($s4)
        sw      $t1, 44($s4)
        addiu   $s4, $s4, 48
        addiu   $a1, $s0, 2048
        sll     $a1, $a1, 4
        addiu   $a2, $s1, 2048
        sll     $a2, $a2, 4
        move    $a3, $s2
        lui     $t9, %hi(bar)
        addiu   $t9, $t9, %lo(bar)
        li      $t8, BAR_QUADS
1:      jal     quad
        addiu   $t8, $t8, -1
        bnez    $t8, 1b
        addiu   $t9, $t9, 32
        sll     $t0, $s5, 2
        lui     $t7, %hi(levels)
        addu    $t7, $t7, $t0
        lw      $t7, %lo(levels)($t7)
        li      $t8, 10
2:      lui     $t9, %hi(arrow_on)
        bgtz    $t7, 3f
        addiu   $t9, $t9, %lo(arrow_on)
        addiu   $t9, $t9, arrow_off - arrow_on
3:      jal     quad
        addiu   $t8, $t8, -1
        addiu   $t7, $t7, -1
        bnez    $t8, 2b
        addiu   $a1, $a1, ARROW_PITCH

        jal     TEXT_SLANT
        move    $a0, $zero
        lui     $a0, %hi(text_min)
        addiu   $a0, $a0, %lo(text_min)
        li      $a1, MIN_X
        li      $a2, 0x302c78                   # blue, green, red
        jal     coloured
        nop
        lui     $a0, %hi(text_max)
        addiu   $a0, $a0, %lo(text_max)
        li      $a1, MAX_X
        li      $a2, 0x88581c
        jal     coloured
        nop
        bnez    $s5, 9f
        nop
        # the voice row's label goes on: triangle, what it does, closing bracket
        move    $a0, $s4
        li      $a1, LISTEN_ICON
        addiu   $a2, $s0, LISTEN_ICON_X
        addiu   $a3, $s1, -3
        lui     $t0, 0xff                       # text has the GS's depth, sprites the panel's
        ori     $t0, $t0, 0xff9c
        subu    $t0, $s2, $t0
        li      $t1, 128
        jal     KVP_DRAW
        li      $t2, 128
        move    $s4, $v0
        lui     $t2, LANG_HI
        lw      $t2, LANG_LO($t2)
        lui     $a0, %hi(listen_sc)
        beqz    $t2, 4f
        addiu   $a0, $a0, %lo(listen_sc)
        lui     $a0, %hi(listen_tc)
        addiu   $a0, $a0, %lo(listen_tc)
4:      li      $a1, LISTEN_X
        li      $a2, 0x989848
        jal     coloured
        nop
        lui     $a0, %hi(bracket)
        addiu   $a0, $a0, %lo(bracket)
        li      $a1, BRACKET_X
        li      $a2, 0x808080
        jal     coloured
        nop
9:      move    $v0, $s4
        ld      $ra, 0($sp)
        ld      $s0, 8($sp)
        ld      $s1, 16($sp)
        ld      $s2, 24($sp)
        ld      $s4, 32($sp)
        ld      $s5, 40($sp)
        jr      $ra
        addiu   $sp, $sp, 80

# coloured(text, x in the row, colour): with the gauge's registers.
coloured:
        addiu   $sp, $sp, -32
        sd      $ra, 0($sp)
        sd      $a0, 8($sp)
        sd      $a1, 16($sp)
        sd      $a2, 24($sp)
        jal     TEXT_COLOUR                     # the game's white, for its shadow and opacity
        li      $a0, 1
        ld      $t0, 24($sp)
        andi    $a0, $t0, 255
        srl     $a1, $t0, 8
        andi    $a1, $a1, 255
        jal     TEXT_RGB
        srl     $a2, $t0, 16
        ld      $a0, 8($sp)
        ld      $a1, 16($sp)
        addu    $a1, $a1, $s0
        move    $a2, $s1
        move    $a3, $s4
        move    $t0, $s2
        jal     TEXT_DRAW
        move    $t1, $zero
        move    $s4, $v0
        ld      $ra, 0($sp)
        jr      $ra
        addiu   $sp, $sp, 32

# quad: t9 = four corners (x, y, colour), a1/a2 = origin, a3 = z, s4 = packet. Changes t0..t3 only.
quad:
        li      $t0, 0x14c                      # triangle strip, shaded, blended
        sd      $t0, 0($s4)
        li      $t3, 4
        move    $t2, $t9
1:      lw      $t0, 4($t2)
        sw      $t0, 8($s4)
        sw      $zero, 12($s4)
        lh      $t0, 0($t2)
        addu    $t0, $t0, $a1
        sh      $t0, 16($s4)
        lh      $t0, 2($t2)
        addu    $t0, $t0, $a2
        sh      $t0, 18($s4)
        sw      $a3, 20($s4)
        addiu   $t3, $t3, -1
        addiu   $t2, $t2, 8
        bnez    $t3, 1b
        addiu   $s4, $s4, 16
        sd      $zero, 8($s4)
        jr      $ra
        addiu   $s4, $s4, 16

# Replaces the call TEXT_WIDTH(help line) in the panel's drawing (s5 panel, s1 the line): our rows have their own.
        .globl  help_width
help_width:
        lw      $t0, LIST($s5)
        lb      $t1, CURSOR($s5)
        addu    $t0, $t0, $t1
        lbu     $t0, 0($t0)
        andi    $t1, $t0, ROW
        beqz    $t1, 1f
        andi    $t0, $t0, 3
        sll     $t0, $t0, 2
        lui     $t2, LANG_HI
        lw      $t2, LANG_LO($t2)
        beqz    $t2, 2f
        lui     $t3, %hi(helps)
        addiu   $t3, $t3, 12
2:      addu    $t3, $t3, $t0
        lw      $s1, %lo(helps)($t3)
        move    $a0, $s1
1:      j       TEXT_WIDTH
        nop

# Replaces the KVP_DRAW call of the D-pad icon in the map panel's header: the L1/R1 icon goes before it.
        .globl  header_icon
header_icon:
        addiu   $sp, $sp, -64
        sd      $ra, 0($sp)
        sd      $a1, 8($sp)
        sd      $a2, 16($sp)
        sd      $a3, 24($sp)
        sd      $t0, 32($sp)
        sd      $t1, 40($sp)
        sd      $t2, 48($sp)
        li      $a1, PAGE_ICON
        addiu   $a2, $a2, PAGE_ICON_X
        jal     KVP_DRAW
        addiu   $a3, $a3, PAGE_ICON_Y
        move    $a0, $v0
        ld      $a1, 8($sp)
        ld      $a2, 16($sp)
        ld      $a3, 24($sp)
        ld      $t0, 32($sp)
        ld      $t1, 40($sp)
        ld      $t2, 48($sp)
        ld      $ra, 0($sp)
        addiu   $a2, $a2, HEADER_SHIFT
        j       KVP_DRAW
        addiu   $sp, $sp, 64

# Replaces the TEXT_DRAW call of the D-pad's caption.
        .globl  header_text
header_text:
        addiu   $sp, $sp, -64
        sd      $ra, 0($sp)
        sd      $a0, 8($sp)
        sd      $a1, 16($sp)
        sd      $a2, 24($sp)
        sd      $t0, 32($sp)
        sd      $t1, 40($sp)
        lui     $t2, LANG_HI
        lw      $t2, LANG_LO($t2)
        lui     $a0, %hi(page_sc)
        beqz    $t2, 1f
        addiu   $a0, $a0, %lo(page_sc)
        lui     $a0, %hi(page_tc)
        addiu   $a0, $a0, %lo(page_tc)
1:      jal     TEXT_DRAW
        addiu   $a1, $a1, PAGE_TEXT_X
        move    $a3, $v0
        ld      $a0, 8($sp)
        ld      $a1, 16($sp)
        ld      $a2, 24($sp)
        ld      $t0, 32($sp)
        ld      $t1, 40($sp)
        ld      $ra, 0($sp)
        addiu   $a1, $a1, HEADER_SHIFT
        j       TEXT_DRAW
        addiu   $sp, $sp, 64

# Replace the calls that draw the help line of the intermission's tab bar, FRAME_DRAW (a3 = y) and TEXT_DRAW
# (a2 = y): over the settings it has to cover the panel's own, which three more rows push down.
        .globl  tab_frame
tab_frame:
        lui     $t9, TABS_HI
        lw      $t9, TABS_LO($t9)
        lb      $t9, 0($t9)                     # the tab: 0 settings, 1 library
        bnez    $t9, 1f
        nop
        addiu   $a3, $a3, TAB_SHIFT
1:      j       FRAME_DRAW
        nop
        .globl  tab_text
tab_text:
        lui     $t9, TABS_HI
        lw      $t9, TABS_LO($t9)
        lb      $t9, 0($t9)
        bnez    $t9, 1f
        nop
        addiu   $a2, $a2, TAB_SHIFT
1:      j       TEXT_DRAW
        nop

# ---- buttons ------------------------------------------------------------------------------------------------
# The panel's button handler comes here once its message box and its slide are out of the way (s0 pad, s1 panel).
        .globl  keys
keys:
        lhu     $t0, 334($s0)                   # pressed
        lhu     $t1, 338($s0)                   # pressed or repeating
        lbu     $t2, KIND($s1)
        bnez    $t2, 1f
        andi    $t3, $t0, 0x000c                # L1 / R1: the map's second page
        bnez    $t3, turn_page
        nop
1:      andi    $t3, $t0, 0x00c0                # cross, square
        beqz    $t3, 2f
        andi    $t3, $t0, 0x0040
        beqz    $t3, keys_native
        lui     $t4, %hi(dirty)
        lw      $t4, %lo(dirty)($t4)
        beqz    $t4, keys_native
        nop
        jal     close
        nop
        b       keys_done
        nop
2:      andi    $t3, $t1, 0x5000                # up, down
        bnez    $t3, keys_native
        nop
        lw      $t4, LIST($s1)
        lb      $t5, CURSOR($s1)
        addu    $t4, $t4, $t5
        lbu     $t4, 0($t4)
        andi    $t5, $t4, ROW
        beqz    $t5, keys_native
        andi    $a0, $t4, 3
        andi    $t3, $t1, 0x2000                # right
        bnez    $t3, change
        li      $a1, 1
        andi    $t3, $t1, 0x8000                # left
        bnez    $t3, change
        li      $a1, -1
        andi    $t3, $t0, 0x0010                # triangle on the voice row
        beqz    $t3, keys_done
        nop
        bnez    $a0, keys_done                  # VOICE = 0
        nop
        jal     CHANNEL_PENDING                 # a line still playing: cut it off
        move    $a0, $zero
        beqz    $v0, 3f
        nop
        jal     CHANNEL_STOP
        move    $a0, $zero
3:      mfc0    $t0, $9                         # the cycle counter: the game's own random numbers stay as they are
        li      $t1, SAMPLES - 1
        divu    $zero, $t0, $t1
        mfhi    $t2
        mflo    $t5
        lui     $t9, %hi(last_sample)
        lw      $t3, %lo(last_sample)($t9)
        addu    $t3, $t3, $t2                   # 1 to SAMPLES - 1 further: another character
        addiu   $t3, $t3, 1
        sltiu   $t4, $t3, SAMPLES
        bnez    $t4, 4f
        nop
        addiu   $t3, $t3, -SAMPLES
4:      sw      $t3, %lo(last_sample)($t9)
        sll     $t3, $t3, 2
        andi    $t5, $t5, 1                     # one of the two lines
        sll     $t5, $t5, 1
        addu    $t3, $t3, $t5
        lui     $t9, %hi(samples)
        addu    $t9, $t9, $t3
        lhu     $a0, %lo(samples)($t9)
        move    $a1, $zero
        jal     CHANNEL_START
        li      $a2, 1
keys_done:
        j       KEYS_RETURN
        move    $v0, $zero
keys_native:
        lhu     $v1, 338($s0)
        j       KEYS + 8
        andi    $v0, $v1, 0x1000

turn_page:
        lui     $t9, %hi(page_list)
        addiu   $t9, $t9, %lo(page_list)
        lw      $t0, LIST($s1)
        lui     $t8, %hi(first_cursor)
        beq     $t0, $t9, 1f
        lbu     $t1, CURSOR($s1)
        sw      $t1, %lo(first_cursor)($t8)
        move    $t1, $zero
        b       2f
        li      $t2, 3
1:      lui     $t9, LIST0_HI
        addiu   $t9, $t9, LIST0_LO
        lw      $t1, %lo(first_cursor)($t8)
        li      $t2, LIST0_COUNT
2:      sw      $t9, LIST($s1)
        sb      $t2, COUNT($s1)
        sb      $t1, CURSOR($s1)
        jal     PLAY_EFFECT
        li      $a0, 5
        b       keys_done
        nop

# change(level index, +1 / -1)
change:
        sll     $t0, $a0, 2
        lui     $t9, %hi(levels)
        addiu   $t9, $t9, %lo(levels)
        addu    $t9, $t9, $t0
        lw      $t1, 0($t9)
        addu    $t1, $t1, $a1
        sltiu   $t2, $t1, FULL + 1
        beqz    $t2, keys_done
        nop
        sw      $t1, 0($t9)
        li      $t1, 1
        lui     $t9, %hi(dirty)
        sw      $t1, %lo(dirty)($t9)
        li      $t1, MUSIC
        beq     $a0, $t1, 1f
        li      $t1, EFFECTS
        bne     $a0, $t1, 2f
        nop
        jal     send_effects
        nop
        b       2f
        nop
1:      jal     send_music
        nop
2:      jal     PLAY_EFFECT
        li      $a0, 5
        b       keys_done
        nop

# close(): cross after a change. Save, then the game's own "settings changed" box, or ours if the card refused.
close:
        addiu   $sp, $sp, -32
        sd      $ra, 0($sp)
        sd      $s0, 8($sp)
        jal     APPLY_SETTINGS                  # the game's own rows
        nop
        jal     save
        nop
        move    $s0, $v0
        lui     $t9, %hi(dirty)
        sw      $zero, %lo(dirty)($t9)
        li      $a0, 1
        li      $a1, 1
        li      $a2, 30
        jal     BOX_OPEN
        li      $a3, 97
        lui     $a0, CHANGED_HI
        bnez    $s0, 1f
        addiu   $a0, $a0, CHANGED_LO
        lui     $t2, LANG_HI
        lw      $t2, LANG_LO($t2)
        lui     $a0, %hi(failed_sc)
        beqz    $t2, 1f
        addiu   $a0, $a0, %lo(failed_sc)
        lui     $a0, %hi(failed_tc)
        addiu   $a0, $a0, %lo(failed_tc)
1:      li      $a1, 1
        li      $a2, -1
        jal     BOX_TEXT
        li      $a3, -1
        li      $t0, 1
        sb      $t0, DIALOG($s1)
        ld      $ra, 0($sp)
        ld      $s0, 8($sp)
        jr      $ra
        addiu   $sp, $sp, 32

# ---- LANG.BIN -----------------------------------------------------------------------------------------------
# save() -> 1 when the card holds the levels: the title panel's own writer, given what is in force now.
save:
        addiu   $sp, $sp, -16
        sd      $ra, 0($sp)
        jal     card_format_status              # v1: 1 = a formatted card
        nop
        li      $t0, 1
        bne     $v1, $t0, 1f
        move    $v0, $zero
        lui     $t9, %hi(panel)
        addiu   $t9, $t9, %lo(panel)
        lui     $t0, %hi(pending)               # a language saved for the next start, or else the one running
        lw      $t1, %lo(pending)($t0)
        bgez    $t1, 2f
        lui     $t0, LANG_HI
        lw      $t1, LANG_LO($t0)
2:      sw      $t1, 4($t9)
        lui     $t0, %hi(disp)
        lw      $t1, %lo(disp)($t0)
        andi    $t2, $t1, 1
        sw      $t2, 8($t9)
        srl     $t2, $t1, 1
        andi    $t2, $t2, 1
        sw      $t2, 12($t9)
        lui     $t0, %hi(wide_enabled)
        lw      $t1, %lo(wide_enabled)($t0)
        jal     write_setting
        sw      $t1, 16($t9)
1:      ld      $ra, 0($sp)
        jr      $ra
        addiu   $sp, $sp, 16

# In write_setting: t1 = ~value, t0 = the file's 16 bytes. Add the levels. Only t1, t3..t7 change.
        .globl  merge
merge:
        nor     $t1, $t1, $zero
        lui     $t3, %hi(levels)
        addiu   $t3, $t3, %lo(levels)
        li      $t4, FULL
        lw      $t5, 4 * VOICE($t3)
        subu    $t5, $t4, $t5
        sll     $t5, $t5, 12
        or      $t1, $t1, $t5
        lw      $t5, 4 * EFFECTS($t3)
        subu    $t5, $t4, $t5
        sll     $t5, $t5, 20
        or      $t1, $t1, $t5
        lw      $t5, 4 * MUSIC($t3)
        subu    $t5, $t4, $t5
        sll     $t5, $t5, 28
        or      $t1, $t1, $t5
        sw      $t1, 8($t0)
        jr      $ra
        nor     $t1, $t1, $zero

# Replaces the boot call of lang_hook, which leaves the file's 16 bytes in `setting`.
        .globl  boot
boot:
        addiu   $sp, $sp, -16
        sd      $ra, 0($sp)
        jal     lang_hook
        nop
        lui     $t0, %hi(setting)
        addiu   $t0, $t0, %lo(setting)
        lui     $t1, 0x2000                     # as the card's DMA left it
        or      $t0, $t0, $t1
        lw      $t1, 0($t0)
        li      $t2, 0x474c485a                 # 'ZHLG'
        bne     $t1, $t2, 9f
        lw      $t1, 4($t0)
        li      $t2, 2
        bne     $t1, $t2, 9f
        lw      $t1, 8($t0)
        lw      $t2, 12($t0)
        nor     $t2, $t2, $zero
        bne     $t1, $t2, 9f
        li      $t6, FULL
        srl     $t3, $t1, 12
        andi    $t3, $t3, 15
        srl     $t4, $t1, 20
        andi    $t4, $t4, 15
        srl     $t5, $t1, 28
        subu    $t3, $t6, $t3
        subu    $t4, $t6, $t4
        subu    $t5, $t6, $t5
        or      $t7, $t3, $t4
        or      $t7, $t7, $t5
        bltz    $t7, 9f                         # more missing than there is
        lui     $t9, %hi(levels)
        addiu   $t9, $t9, %lo(levels)
        sw      $t3, 4 * VOICE($t9)
        sw      $t4, 4 * EFFECTS($t9)
        sw      $t5, 4 * MUSIC($t9)
9:      ld      $ra, 0($sp)
        jr      $ra
        addiu   $sp, $sp, 16

# ---- data -----------------------------------------------------------------------------------------------------
        .align  4
        .globl  levels
levels: .word   FULL, FULL, FULL                # voice, effects, music
dirty:  .word   0                               # changed since the last save
last_music:
        .word   -1                              # what the game last asked for
last_player:
        .word   -1                              # the same for the music player
last_effects:
        .word   -1
last_sample:
        .word   0                               # whose line was heard last
first_cursor:
        .word   0                               # the cursor of the map's first page
samples:                                        # two lines for each character
        .include "voices.inc"
        .align  2
rows:                                           # as the game's: label, choice, choices, icons, -, texts, x, colour
        .rept   3
        .word   0
        .byte   0, 1, 0, 0
        .word   0, 0, 0                         # `choice` draws the gauge
        .half   0, -1, -1
        .byte   1, 0
        .endr
# The gauge. Corners in the order of a triangle strip; x and y in pixels from the row's label (a line of the
# picture counts one, so y is half as fine), colours red, green, blue and opacity (128 = full).
        .macro  corner x, y, r, g, b, a
        .half   \x * 16, \y * 16 / 2
        .byte   \r, \g, \b, \a
        .endm
        .equ    BAR_L, 252                      # left tip, shoulders, middle, right shoulder, tip
        .equ    BAR_A, 266
        .equ    BAR_M, 352
        .equ    BAR_B, 436
        .equ    BAR_R, 454
        .equ    ARROW_PITCH, 18 * 16
bar:
        corner  214, 11, 0x60, 0x10, 0x20, 0    # the glow under the whole row
        corner  214, 22, 0xa0, 0x28, 0x38, 0x60
        corner  352, 11, 0x38, 0x20, 0x60, 0
        corner  352, 22, 0x50, 0x38, 0x90, 0x60
        corner  352, 11, 0x38, 0x20, 0x60, 0
        corner  352, 22, 0x50, 0x38, 0x90, 0x60
        corner  494, 11, 0x10, 0x50, 0x90, 0
        corner  494, 22, 0x20, 0x70, 0xc8, 0x60
        corner  BAR_L, 9, 0x50, 0x04, 0x18, 0x80
        corner  BAR_A, -1, 0x58, 0x08, 0x20, 0x80
        corner  BAR_A, 19, 0x78, 0x08, 0x30, 0x80
        corner  BAR_A, 19, 0x78, 0x08, 0x30, 0x80
        corner  BAR_A, -1, 0x58, 0x08, 0x20, 0x80
        corner  BAR_A, 19, 0x78, 0x08, 0x30, 0x80
        corner  BAR_M, -1, 0x38, 0x18, 0x50, 0x80
        corner  BAR_M, 19, 0x40, 0x28, 0x78, 0x80
        corner  BAR_M, -1, 0x38, 0x18, 0x50, 0x80
        corner  BAR_M, 19, 0x40, 0x28, 0x78, 0x80
        corner  BAR_B, -1, 0x08, 0x50, 0x98, 0x80
        corner  BAR_B, 19, 0x08, 0x60, 0xb8, 0x80
        corner  BAR_B, -1, 0x08, 0x50, 0x98, 0x80
        corner  BAR_B, 19, 0x08, 0x60, 0xb8, 0x80
        corner  BAR_R, 9, 0x10, 0x78, 0xd8, 0x80
        corner  BAR_R, 9, 0x10, 0x78, 0xd8, 0x80
        .equ    BAR_QUADS, (. - bar) / 32
arrow_on:                                       # upper barb, notch, point, lower barb
        corner  262, 0, 0xc8, 0x98, 0xb0, 0x40
        corner  270, 9, 0xd8, 0xb8, 0xcc, 0x60
        corner  291, 9, 0xf4, 0xe8, 0xf4, 0x80
        corner  262, 18, 0xc8, 0x98, 0xb0, 0x40
arrow_off:
        corner  262, 0, 0xa0, 0x90, 0xb0, 0x0c
        corner  270, 9, 0xa0, 0x98, 0xb8, 0x1c
        corner  291, 9, 0xb0, 0xa8, 0xc8, 0x3c
        corner  262, 18, 0xa0, 0x90, 0xb0, 0x0c
page_list:
        .byte   ROW + VOICE, ROW + EFFECTS, ROW + MUSIC, LIST_END
        .globl  intermission_list
intermission_list:                              # the game's six rows (checked by build.py), then ours
        .include "intermission.inc"
        .byte   ROW + VOICE, ROW + EFFECTS, ROW + MUSIC, LIST_END
        .align  2
labels: .word   label_sc_0, label_sc_1, label_sc_2, label_tc_0, label_tc_1, label_tc_2
helps:  .word   help_sc_0, help_sc_1, help_sc_2, help_tc_0, help_tc_1, help_tc_2
        .include "text.inc"
        .align  4
