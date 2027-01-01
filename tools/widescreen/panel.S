# The spirit command panel slides in from one side of the map and out at the other.
# The game parks it just past the 4:3 edge and clips the map inside it to 640 pixels.
# At 16:9 the field holds 853 UI pixels: -106..745 in the panel's own coordinates.
.equ WIDE_FIELD,854

# In place of lw t0,16(v0), the panel's width; a1 is 640, the field width.
# A PNACH has no aspect switch and writes the wider field into the game's own li.
.ifndef PNACH
slide_width:
        lw      $at,wide_enabled
        bnezl   $at,1f
        li      $a1,WIDE_FIELD
1:      jr      $ra
        lw      $t0,16($v0)
.endif

# The HD texture PNACH has a fixed 4 KiB for its code: it only slides the full way.
.ifndef HD_TEXTURE
# The longer way in takes one more step. Keep the dimming at its final 64.
# In place of lbu a0,56(v0) / addiu a0,a0,8; the game stores a0.
slide_dim:
        lbu     $a0,56($v0)
        addiu   $a0,$a0,8
        sltiu   $at,$a0,65
        beql    $at,$zero,1f
        li      $a0,64
1:      jr      $ra
        nop

# s3, s1: left and right edge, still with the GS offset. Both modes return past
# the native limits they replace; negative edges go into the 11-bit SCISSOR
# fields, where hud_clip takes them as signed.
panel_clip:
.ifndef PNACH
        lw      $at,wide_enabled
        bnez    $at,1f
        addiu   $s3,$s3,-1726
        j       PANEL_CLIP+8
        slti    $at,$s3,640
1:
.else
        addiu   $s3,$s3,-1726
.endif
        addiu   $v0,$s1,-1731           # right edge, inclusive
        li      $v1,745
        slt     $at,$v1,$s3
        bnezl   $at,2f
        move    $s3,$v1
2:      slt     $at,$v1,$v0
        bnezl   $at,3f
        move    $v0,$v1
3:      li      $v1,-106
        slt     $at,$s3,$v1
        bnezl   $at,4f
        move    $s3,$v1
4:      slt     $at,$v0,$v1
        bnezl   $at,5f
        move    $v0,$v1
5:      andi    $s3,$s3,0x7ff
        j       PANEL_CLIP+0x4c
        andi    $v0,$v0,0x7ff
.endif
