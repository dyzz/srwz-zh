.set noreorder
.set noat
.set mips3
.text
# When 257 feeds the last field back through the screen pass, sample the
# clean background before the native text sprites enter the HUD packet.
.globl caption_backup
caption_backup:
    addiu   $sp,$sp,-0x20
    sd      $ra,0x18($sp)
    sd      $a0,0($sp)
    jal     caption_feedback_active
    sd      $a1,8($sp)
    beqz    $v0,caption_skipped
    nop
    ld      $a0,0($sp)
    lui     $t0,%hi(FRAME_PARITY)
    lw      $t0,%lo(FRAME_PARITY)($t0)
    andi    $t0,$t0,1
    daddu   $a1,$zero,$zero
    ori     $a2,$zero,0x3d00
    ori     $t1,$zero,1
    beq     $t0,$zero,caption_backup_target
    nop
    ori     $a1,$zero,0x08c0
    ori     $a2,$zero,0x3e00
    ori     $t1,$zero,2
caption_backup_target:
    lui     $t0,%hi(PAYLOAD_BASE)
    lw      $t2,0x1f10($t0)
    or      $t2,$t2,$t1
    sw      $t2,0x1f10($t0)
    jal     caption_copy_caption_rect
    daddu   $a3,$zero,$zero

    sd      $v0,0($sp)
caption_skipped:
    ld      $a0,0($sp)
    ld      $a1,8($sp)
    ld      $ra,0x18($sp)
    j       FLUSH_TEXT
    addiu   $sp,$sp,0x20

.org 0x100
caption_final_draw:
    addiu   $sp,$sp,-32
    sd      $ra,24($sp)
    jal     NATIVE_POLL
    nop
    jal     caption_finish_feedback
    sd      $v0,16($sp)
    ld      $v0,16($sp)
    ld      $ra,24($sp)
    jr      $ra
    addiu   $sp,$sp,32

.org 0x200
# Only background pixels are copied. GS blocks 3d00 and 3e00 store
# alternate clean fields, 3f00 saves the source until the late pass retires.
# Each region is 512 x 28 at (64,192) in the 640 x 224 field.
caption_copy_caption_rect:
    ori     $t0,$zero,0x1000
    dsll    $t0,$t0,48
    ori     $t0,$t0,0x8005
    sd      $t0,0($a0)
    addiu   $t0,$zero,14
    sd      $t0,8($a0)
    dsll32  $t0,$a2,0
    or      $t0,$t0,$a1
    bne     $a3,$zero,copy_rect_restore
    nop
    ori     $t1,$zero,8
    dsll    $t1,$t1,48
    lui     $t2,10
    or      $t1,$t1,$t2
    lui     $t2,192
    ori     $t2,$t2,64
    b       copy_rect_fields
    nop
copy_rect_restore:
    ori     $t1,$zero,10
    dsll    $t1,$t1,48
    lui     $t2,8
    or      $t1,$t1,$t2
    lui     $t2,192
    ori     $t2,$t2,64
    dsll32  $t2,$t2,0
copy_rect_fields:
    or      $t0,$t0,$t1
    sd      $t0,16($a0)
    ori     $t0,$zero,0x50
    sd      $t0,24($a0)
    sd      $t2,32($a0)
    ori     $t0,$zero,0x51
    sd      $t0,40($a0)
    ori     $t0,$zero,28
    dsll32  $t0,$t0,0
    ori     $t0,$t0,512
    sd      $t0,48($a0)
    ori     $t0,$zero,0x52
    sd      $t0,56($a0)
    ori     $t0,$zero,2
    sd      $t0,64($a0)
    ori     $t0,$zero,0x53
    sd      $t0,72($a0)
    sd      $zero,80($a0)
    ori     $t0,$zero,0x3f
    sd      $t0,88($a0)
    jr      $ra
    addiu   $v0,$a0,96

.org 0x300
caption_submit_copy:
    addiu   $sp,$sp,-0x20
    sd      $ra,0x18($sp)
    li      $a0,PACKET_BASE
    jal     caption_copy_caption_rect
    nop
    jal     FLUSH_CACHE
    daddu   $a0,$zero,$zero
    lui     $t0,0x1001
    li      $t1,PACKET_BASE
    sw      $t1,-0x5ff0($t0)
    addiu   $t1,$zero,6
    sw      $t1,-0x5fe0($t0)
    addiu   $t1,$zero,0x101
    sw      $t1,-0x6000($t0)
    jal     WAIT_GIF
    nop
    ld      $ra,0x18($sp)
    jr      $ra
    addiu   $sp,$sp,0x20

.org 0x400
caption_prepare_feedback:
    addiu   $sp,$sp,-0x40
    sd      $ra,0x38($sp)
    sd      $s0,0x30($sp)
    sd      $s1,0x28($sp)
    sd      $s2,0x20($sp)
    jal     FRAME_INFO
    nop
    daddu   $s0,$v0,$zero
    jal     caption_feedback_active
    nop
    lui     $t0,%hi(PAYLOAD_BASE)
    bne     $v0,$zero,prepare_feedback_enabled
    nop
    sw      $zero,0x1f10($t0)
    sw      $zero,0x1f18($t0)
    b       prepare_feedback_return
    nop
prepare_feedback_enabled:
    lw      $t1,0x1f10($t0)
    beq     $t1,$zero,prepare_feedback_return
    nop
    lw      $t2,0($s0)
    andi    $t2,$t2,1
    ori     $s1,$zero,0x08c0
    ori     $s2,$zero,0x3e00
    ori     $t3,$zero,2
    beq     $t2,$zero,prepare_feedback_source
    nop
    daddu   $s1,$zero,$zero
    ori     $s2,$zero,0x3d00
    ori     $t3,$zero,1
prepare_feedback_source:
    and     $t1,$t1,$t3
    beq     $t1,$zero,prepare_feedback_return
    nop
    sw      $s1,0x1f14($t0)
    ori     $t1,$zero,1
    sw      $t1,0x1f18($t0)
    daddu   $a1,$s1,$zero
    ori     $a2,$zero,0x3f00
    jal     caption_submit_copy
    daddu   $a3,$zero,$zero
    daddu   $a1,$s2,$zero
    daddu   $a2,$s1,$zero
    jal     caption_submit_copy
    ori     $a3,$zero,1
prepare_feedback_return:
    daddu   $v0,$s0,$zero
    ld      $s2,0x20($sp)
    ld      $s1,0x28($sp)
    ld      $s0,0x30($sp)
    ld      $ra,0x38($sp)
    jr      $ra
    addiu   $sp,$sp,0x40

.org 0x600
caption_finish_feedback:
    addiu   $sp,$sp,-0x20
    sd      $ra,0x18($sp)
    lui     $t0,%hi(PAYLOAD_BASE)
    lw      $t1,0x1f18($t0)
    beq     $t1,$zero,finish_return
    nop
    sw      $zero,0x1f18($t0)
    ori     $a1,$zero,0x3f00
    lw      $a2,0x1f14($t0)
    jal     caption_submit_copy
    ori     $a3,$zero,1
finish_return:
    ld      $ra,0x18($sp)
    jr      $ra
    addiu   $sp,$sp,0x20


.org 0x700
caption_feedback_active:
    lui     $t0,%hi(SCREEN_EFFECT_ENABLED)
    lbu     $t0,%lo(SCREEN_EFFECT_ENABLED)($t0)
    beqz    $t0,feedback_off
    nop
    lui     $t4,%hi(EFFECT_POOL)
    addiu   $t4,$t4,%lo(EFFECT_POOL)
    ori     $t5,$zero,40
feedback_scan:
    lbu     $t6,0x3c($t4)
    beq     $t6,$zero,feedback_next
    nop
    lbu     $t6,0x3f($t4)
    xori    $t6,$t6,1
    bnez    $t6,feedback_next
    nop
    lhu     $t6,0x2c($t4)
    ori     $t8,$zero,257
    beq     $t6,$t8,feedback_found
    nop
feedback_next:
    addiu   $t4,$t4,0x50
    addiu   $t5,$t5,-1
    bne     $t5,$zero,feedback_scan
    nop
feedback_off:
    jr      $ra
    daddu   $v0,$zero,$zero
feedback_found:
    jr      $ra
    ori     $v0,$zero,1
