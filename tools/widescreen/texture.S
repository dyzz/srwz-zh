.equ bitmap_pixels,map_projection+4096

        # Third A+D register supplies the fade modulation for both rails.
        lw $t0,20($sp)
        li $t1,0x010101
        multu $t0,$t1
        mflo $t0
        lui $t1,0x8000
        or $t0,$t0,$t1
        sd $t0,-16($a0)
        li $t1,1
        sd $t1,-8($a0)
        la $t0,bitmap_pixels
        li $t1,TEXTURE_FIELD_BYTES
        bnezl $v0,texture_copy
        addu $t0,$t0,$t1
texture_copy:
        move $t8,$ra
        addu $t1,$t0,$t1
        bal texture_loop
        addiu $t6,$a0,1120+15712 # CLUT plus first strip

        # Each 320x48 strip ends in two sprites. Rebase only their four
        # XYZ2 writes in the copy, leaving the zero-based web template,
        # texture data and the field's alternating XYOFFSET_1 intact.
        ori $t5,$t5,NATIVE_X
texture_rebase:
        addiu $t4,$t6,-160       # two 80-byte sprite packets
texture_sprite:
        lw $t2,32($t4)
        lw $t3,64($t4)
        addu $t2,$t2,$t5
        addu $t3,$t3,$t5
        sw $t2,32($t4)
        addiu $t4,$t4,80
        bne $t4,$t6,texture_sprite
        sw $t3,-16($t4)
        bne $t4,$a0,texture_rebase
        addiu $t6,$t4,15712
        jr $t8
        nop

# Also used independently by the DX matte in hud.S.
texture_loop:
        ld $t2,0($t0)
        ld $t3,8($t0)
        sd $t2,0($a0)
        sd $t3,8($a0)
        addiu $t0,$t0,16
        bne $t0,$t1,texture_loop
        addiu $a0,$a0,16
        jr $ra
        lui $t5,NATIVE_Y          # preload the HD vertex origin, unused by DX
