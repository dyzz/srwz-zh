# The full-screen effects of the stage events (SP: the event gallery) in 16:9.
# gallery_data.py has made a second chunk for every one of them, whose layers reach across the wider field. It lies at the
# end of EFF/VEFF2DX.BIN and is read in place of the 4:3 chunk. While such an
# effect plays there are no side panels, and its quads get no other treatment
# than the narrower X of the 16:9 output.
# EFFECT_LOADING, from build.py: number of the effect being loaded.
.equ EFFECT_POOL,EFFECT_LOADING-0xed0
.equ NATIVE_ALLOC,0x1003d0
.ifndef EXTERNAL_HUD
.section .wide_hud,"awx",@progbits     # its own page behind the side panels
.endif
.align 2
.include "gallery.inc"                  # effect, offset, size, decoded size; 0 ends it

# $v0 effect: $v1 its entry, or 0. Uses $t8.
gallery_find:
        la      $v1,gallery_chunks
1:      lw      $t8,0($v1)
        beql    $t8,$zero,2f
        move    $v1,$zero
        bnel    $t8,$v0,1b
        addiu   $v1,$v1,16
2:      jr      $ra
        nop

# In place of the two calls that allocate the decoded chunk and start reading it.
# The reader has more than four arguments, which go on in $t0.
gallery_alloc:
        move    $t9,$ra
        lw      $t8,wide_enabled
        lw      $v0,EFFECT_LOADING
        beqz    $t8,1f
        nop
        jal     gallery_find
        nop
        beqz    $v1,1f
        nop
        lw      $a0,12($v1)
1:      j       NATIVE_ALLOC
        move    $ra,$t9
gallery_read:
        move    $t9,$ra
        lw      $t8,wide_enabled
        lw      $v0,EFFECT_LOADING
        beqz    $t8,1f
        nop
        jal     gallery_find
        nop
        beqz    $v1,1f
        nop
        lw      $a1,4($v1)
        lw      $a2,8($v1)
1:      j       ARCHIVE_READ
        move    $ra,$t9

# Called once per field, before the packets are scanned.
gallery_field:
        move    $t9,$ra
        lui     $t6,%hi(gallery_playing)
        sw      $zero,%lo(gallery_playing)($t6)
        li      $t4,EFFECT_POOL
        addiu   $t5,$t4,40*80
1:      lw      $t0,0($t4)
        beqz    $t0,2f
        lbu     $t0,60($t4)
        xori    $t0,$t0,1               # 1: playing
        bnez    $t0,2f
        lhu     $v0,44($t4)
        jal     gallery_find
        nop
        beqz    $v1,2f
        li      $t0,1
        sw      $t0,%lo(gallery_playing)($t6)
        lui     $t6,%hi(map_drawn)      # a field of its own: no side panels
        jr      $t9
        sw      $t0,%lo(map_drawn)($t6)
2:      addiu   $t4,$t4,80
        bne     $t4,$t5,1b
        nop
        jr      $t9
        nop
gallery_playing: .word 0

# One GIF packet: $a1 data, $a0 end of the REF, $a2 NLOOP, $t1 registers, $t2 FLG.
# The quads of an effect are single strips with four XYZF2 at 32 + 48 * corner.
gallery_quad:
        xori    $t5,$a2,1
        or      $t5,$t5,$t2
        bnez    $t5,1f
        addiu   $t7,$a1,192
        sltu    $t5,$a0,$t7
        bnez    $t5,1f
        nop
        dli     $t5,0x431431431431      # RGBAQ, UV, XYZF2: screen coordinates
        beq     $t1,$t5,2f
        nop
1:      j       hud_scene_geometry
        nop
2:      lhu     $t5,32($a1)
        addiu   $t5,$t5,-0x8000
        sll     $t6,$t5,1
        addu    $t5,$t5,$t6
        addiu   $t5,$t5,2
        sra     $t5,$t5,2
        addiu   $t5,$t5,-0x8000
        sh      $t5,32($a1)
        addiu   $a1,$a1,48
        bne     $a1,$t7,2b
        nop
        j       hud_tag
        nop
