# Classic mode uses the original display registers. In widescreen mode, fixed
# compositions occupy the central 4:3 area and the tactical map uses the full width.
.include "wide.inc"
.ifdef BITMAP_BEZEL
.ifdef HD_TEXTURE
.equ TEXTURE_FIELD_BYTES,236800
.equ BITMAP_PACKET,64+TEXTURE_FIELD_BYTES
.else
.equ BITMAP_PACKET, 64+16+24*40*112*2
.endif
.endif
.ifdef PNACH
.set noreorder
.set noat
.text
.else
.set WIDE_PANEL, 1
.include "lang_hook.S"
.endif
.align 2

map_projection:
.ifndef PNACH
        # Only the integrated ISO has an in-game aspect toggle. A boot-time
        # PNACH is enabled by installing its hooks and disabled by cold boot.
        lw      $t0,wide_enabled
        li      $t2,0x40266666          # stock compass X = 2.6
        beqz    $t0,compass_origin
        lui     $t3,%hi(COMPASS_VECTOR)
.else
        lui     $t3,%hi(COMPASS_VECTOR)
.endif
        li      $t2,0x406ccccd          # visual shift matching the 80-pixel HUD gutter
compass_origin:
        sw      $t2,%lo(COMPASS_VECTOR)($t3)
.ifndef PNACH
        beqz    $t0,original_projection
.endif
        lui     $t0,%hi(projection_state)
        li      $t1,1
        addiu   $t0,$t0,%lo(projection_state)
        sw      $t1,-4($t0)             # map_drawn immediately precedes the pair
        # An unchanged matrix may be submitted by several layers in one field.
        # Preserve the actual focal length (including a camera reinitialization).
        move    $t7,$ra
        lui     $t1,%hi(TERRAIN_X)
        bal     scale_projection
        addiu   $t1,$t1,%lo(TERRAIN_X)
        li      $t1,UNIT_X
        bal     scale_projection
        addiu   $t0,$t0,8
        j       PROJECTION_UPDATE
        move    $ra,$t7
.ifndef PNACH
original_projection:
        j       PROJECTION_UPDATE
        nop
.endif
scale_projection:
        lw      $t2,0($t1)
        lw      $t3,4($t0)
        beq     $t2,$t3,scaled
        lui     $t4,0x3f40
        mtc1    $t2,$f4
        mtc1    $t4,$f5
        sw      $t2,0($t0)
        mul.s   $f4,$f4,$f5
        mfc1    $t3,$f4
        sw      $t3,4($t0)
scaled: jr      $ra
        sw      $t3,0($t1)              # unchanged when already scaled

.equ MOVIE_PLATE,378                  # pages 378-447
display_output:
        la      $t0,map_drawn
        lw      $t1,0($t0)
        bnez    $t1,stock_display
        sw      $zero,0($t0)
        # Restore both stock matrices when the frame no longer contains a map.
        # The hooked function reloads $ra from its own stack after DISPLAY_RETURN.
        lui     $t1,%hi(TERRAIN_X)
        bal     restore_projection
        addiu   $t1,$t1,%lo(TERRAIN_X)
        li      $t1,UNIT_X
        bal     restore_projection
        addiu   $t0,$t0,8

        andi    $t2,$v0,0x7fff
        lui     $t7,%hi(movie_ready)    # kept until the PMODE choice below
.ifndef PNACH
        lw      $t0,wide_enabled
        beqz    $t0,stock_display
.endif
        li      $t1,0x1800
        beq     $t2,$t1,movie_display
        li      $t1,0x18b4
        bnel    $t2,$t1,stock_display
        sw      $zero,%lo(movie_ready)($t7)
movie_display:
        # Sample RGB from the decoder's macroblock buffer. The RGB OR is
        # sufficient for a near-black test; ignore the constant alpha byte.
        lw      $t0,MOVIE_PIXELS
        beqz    $t0,center_display
        move    $t3,$zero
        lui     $t1,8
        addu    $t1,$t1,$t0
movie_sample:
        lwu     $t2,124($t0)
        addiu   $t0,$t0,4096
        bne     $t0,$t1,movie_sample
        or      $t3,$t3,$t2
        srl     $t1,$t3,16
        or      $t1,$t1,$t3
        srl     $t2,$t3,8
        or      $t1,$t1,$t2
        andi    $t1,$t1,255
        sll     $t1,$t1,2
        sltiu   $t2,$t1,128
        beqzl   $t2,movie_level
        li      $t1,128
movie_level:
        addiu   $t3,$t1,1
        lw      $t2,%lo(movie_ready)($t7)
        beq     $t2,$t3,center_display
        sw      $t3,%lo(movie_ready)($t7)
        # The MPEG player exclusively owns two 768x480 RGBA surfaces at GS
        # pages 0 and 180. Pages 361-377 hold the resident map-effect texture
        # (explosions, unit entrances), uploaded only once at boot. Draw circuit
        # 2's plate behind it in dithered 16-bit colour (70 pages): 32-bit would
        # not fit. Dithering has no effect on the game's 32-bit surfaces.
        addiu   $sp,$sp,-64
        sw      $t1,20($sp)
        li      $t9,0x1000a000          # GIF base; bezel_append leaves t9 alone
        lui     $t2,%hi(HUD_ARENA+0x30000000)
movie_wait_gif:
        lw      $t1,0($t9)
        andi    $t1,$t1,256
        bnez    $t1,movie_wait_gif
        addiu   $a0,$t2,%lo(HUD_ARENA+0x30000000)
        la      $t0,movie_plate
        ld      $t3,56($t0)              # movie_plate_regs
movie_plate_copy:                       # one packed A+D pair per register byte
        ld      $t1,0($t0)
        addiu   $t0,$t0,8
        andi    $t2,$t3,255
        dsrl    $t3,$t3,8
        sd      $t1,0($a0)
        sd      $t2,8($a0)
        bnez    $t3,movie_plate_copy
        addiu   $a0,$a0,16
        bal     bezel_append
        li      $v0,1                   # movie reads 448 rows per frame
        li      $t2,HUD_ARENA
        sw      $t2,16($t9)
.ifdef BITMAP_BEZEL
        li      $t2,(112+BITMAP_PACKET)/16
.else
        li      $t2,(160+128*((bezel_shapes_end-bezel_shapes)/7))/16
.endif
        sw      $t2,32($t9)
        sync
        li      $t2,257
        sw      $t2,0($t9)
        ld      $v0,16($s0)
.ifndef HD_TEXTURE
        ld      $v1,24($s0)
        li      $a1,0x120000a0
        addiu   $a2,$a1,-16
        lui     $t7,%hi(movie_ready)    # the HD packet copier leaves it alone
.endif
        addiu   $a0,$a1,64
        addiu   $sp,$sp,64
center_display:
        # Circuit 2 defines the original timing. Circuit 1 reads the same full
        # framebuffer at MAGH=2, leaving 80 native pixels on each side.
        # The movie plate uses circuit 2.
        dsll    $t0,$v1,20              # DISPLAY2 bits 23-43: DW, MAGV, MAGH
        dsrl32  $t0,$t0,11
        li      $t1,2559<<9|3
        bne     $t0,$t1,stock_display
        lui     $t0,0xfffa              # -(640<<9|1): DW minus 640, MAGH minus one
        sd      $v0,-32($a2)           # DISPFB1
        ori     $t0,$t0,0xffff
        dsll    $t0,$t0,23
        daddiu  $t0,$t0,320             # DX plus 320 dot clocks
        daddu   $t0,$t0,$v1
        sd      $t0,-32($a1)           # DISPLAY1
        ori     $t0,$zero,0xffe7        # opaque circuit 1 over black BGCOLOR
        lw      $t1,%lo(movie_ready)($t7)
        beqz    $t1,center_pmode
        lui     $t1,1                   # DISPFB2: PSMCT16, FBW=10
        ori     $t1,$t1,MOVIE_PLATE|0x1400
        sd      $t1,0($a2)
        ori     $t0,$zero,0xff67
center_pmode:
        sd      $t0,-160($a1)          # PMODE
stock_display:
        sd      $v1,0($a1)
        j       DISPLAY_RETURN
        ld      $v0,32($s0)
restore_projection:
        lw      $t2,8($t0)              # t0: one word before the pair
        beqz    $t2,restored
        lw      $t3,0($t1)
        bne     $t2,$t3,restored
        sw      $zero,8($t0)
        lw      $t2,4($t0)
        sw      $t2,0($t1)
restored:
        jr      $ra
        nop
.align 3
movie_plate:
        .dword  0x1000000000008006              # GIFtag: six A+D writes
        .dword  MOVIE_PLATE|0x020a0000          # FRAME_1: PSMCT16, FBW=10
        .dword  0x0000790000006c00              # XYOFFSET_1: this blit's own native origin
        .dword  0x3425160743526170              # DIMX: ordered 4x4, -4..3
        .dword  1                               # DTHE
        .dword  1                               # COLCLAMP: dithered black must not wrap
        .dword  1                               # PRMODECONT: the HD plate is textured
movie_plate_regs:
        .dword  0x1a464544184c0e
.align 2
movie_ready: .word 0
.ifndef PNACH
wide_enabled:
        .word 0
.endif
map_drawn: .word 0
projection_state: .space 16
.ifndef PNACH
.include "aspect_text.inc"
.endif
.align 2
.include "panel.S"

.include "hud.S"

.include "bezel.S"
.ifdef EFFECT_LOADING
.include "gallery.S"
.endif
