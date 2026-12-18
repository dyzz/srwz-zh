.set noreorder
.set noat
.text
# SP, ordinary quad producer, before its caller consumes the write cursor.
# Original call frame still live. Only use caller saved registers.
entry:
 li $t0,0x68b5c0
 bne $s5,$t0,done
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 beqz $t0,done
 lw $t0,24($s4)
 bnez $t0,done
 nop
 b screen19
 lw $t0,5132($s5)
old19:
 lbu $t0,29($s4)
 andi $t0,$t0,0x40
 beqz $t0,texture
 lw $t0,5132($s5)
 # Require an aligned end in the first 256 KiB of the 512 KiB SP arena.
 li $t1,0x305199c0
 subu $t1,$t0,$t1
 srl $t2,$t1,18
 andi $t1,$t1,15
 or $t1,$t1,$t2
 bnez $t1,done
 ld $t1,-104($t0)
 li $t2,0x441441
 beq $t1,$t2,ramp
 addiu $t3,$t0,-112
 ld $t1,-88($t0)
 li $t2,0x44441
 bne $t1,$t2,done
 addiu $t3,$t0,-96
 dli $t1,0x50a2400000008001
 b shape
 nop
ramp:
 dli $t1,0x60a6400000008001
shape:
 ld $t2,0($t3)
 bne $t1,$t2,done
 lw $t1,40($t3)
 lui $t2,8
 subu $t1,$t1,$t2
 sltiu $t1,$t1,0x1c21
 beqz $t1,done
 lw $t4,32($t3)
 # t4,t5 = original endpoints. t6,t7 = extended endpoints.
 sltiu $t1,$t4,0x6c01
 beqz $t1,done
 lw $t5,-16($t0)
 ori $t1,$zero,0x9400
 sltu $t1,$t5,$t1
 bnez $t1,done
 srl $t1,$t5,16
 bnez $t1,done
 lw $a0,36($t3)
 sltiu $t1,$a0,0x7b81
 beqz $t1,done
 lw $a1,-12($t0)
 ori $t1,$zero,0x8440
 sltu $t1,$a1,$t1
 bnez $t1,done
 li $t6,0x6500
 ori $t7,$zero,0x9b00
 sltu $t1,$t4,$t6
 movn $t6,$t4,$t1
 sltu $t2,$t7,$t5
 movn $t7,$t5,$t2
 and $t1,$t1,$t2
 bnez $t1,done
 lw $a2,48($t3)
 lw $a3,-32($t0)
 lw $t8,52($t3)
 lw $t9,-28($t0)
 beq $a2,$t4,columns
 nop
 # Two rows, both horizontal sides constant along X.
 bne $a2,$t5,done
 nop
 bne $a3,$t4,done
 nop
 bne $t8,$a0,done
 nop
 bne $t9,$a1,done
 nop
 sw $t6,32($t3)
 sw $t7,48($t3)
 sw $t6,-32($t0)
 b done
 sw $t7,-16($t0)
columns:
 bne $a3,$t5,done
 subu $t1,$t0,$t3
 bne $t8,$a1,done
 addiu $t1,$t1,-112
 bne $t9,$a0,done
 nop
 bnez $t1,done
 nop
 # Avoid replacing native coverage already handled by V16. For large
 # world-plane strips the old path preserves tall opaque gradients.
 lw $t1,40($t3)
 lui $t2,8
 bne $t1,$t2,upper
 subu $t2,$a1,$a0
 sltiu $t2,$t2,7168
 bnez $t2,extend
 lbu $t1,28($t3)
 lbu $t2,76($t3)
 or $t1,$t1,$t2
 sltiu $t1,$t1,128
 beqz $t1,done
 nop
 b extend
 nop
upper:
 # Preserve previously stretched upper-plane strips within both margins.
 sltiu $t1,$t4,0x6500
 bnez $t1,extend
 ori $t1,$zero,0x9b00
 sltu $t1,$t1,$t5
 bnez $t1,extend
 sltiu $t1,$a0,0x7a01
 bnez $t1,done
 nop
extend:
 # Horizontal ramp: preserve both stops and duplicate each at the
 # corresponding outer edge. 4 columns, one triangle strip, same EOP.
 lq $a0,64($t3)
 lq $a1,80($t3)
 lq $a2,96($t3)
 sq $a0,112($t3)
 sq $a1,128($t3)
 sq $a2,144($t3)
 sq $a0,160($t3)
 sq $a1,176($t3)
 sq $a2,192($t3)
 lq $a0,16($t3)
 lq $a1,32($t3)
 lq $a2,48($t3)
 sq $a0,64($t3)
 sq $a1,80($t3)
 sq $a2,96($t3)
 sw $t6,32($t3)
 sw $t6,48($t3)
 sw $t7,176($t3)
 sw $t7,192($t3)
 li $t1,0xc0a64000
 sw $t1,4($t3)
 dli $t1,0x441441441441
 sd $t1,8($t3)
 addiu $t0,$t0,96
 sw $t0,5132($s5)
done:
 ld $ra,144($sp)
 j 0x2fb988
 lq $fp,128($sp)

# Background rows. Rephase projected start and U together when reserve on
# the right can cover a left deficit. Do not alter tile count or UV period.
row:
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 beqz $t0,original
 lui $t0,7
 ori $t0,$t0,0xe0c0
 bne $s0,$t0,original
 lw $t0,804($sp)
 lw $t1,784($sp)
 or $t0,$t0,$t1
 sll $t0,$t0,1
 bnez $t0,original
 lw $t0,0($fp)
 lbu $t1,22($t0)
 xori $t1,$t1,128
 bnez $t1,original
 lbu $t1,24($t0)
 sltiu $t1,$t1,8
 bnez $t1,original
 lh $t1,624($sp)
 slti $t2,$t1,-544
 bnez $t2,original
 slti $t2,$t1,-479
 beqz $t2,original
 # Limit to positive scale >= 107 pixels / tile.
 lw $t1,800($sp)
 lui $t0,0x42d6
 subu $t1,$t1,$t0
 li $t0,0x01000000
 sltu $t1,$t1,$t0
 beqz $t1,original
 lw $t1,832($sp)
 li $t0,0x44ca8000
 subu $t1,$t1,$t0
 li $t2,0x000e0000
 sltu $t1,$t1,$t2
 beqz $t1,original
 # projected X - 1620.0, rounded up to whole source pixels
 mtc1 $t0,$f0
 lwc1 $f1,832($sp)
 sub.s $f0,$f1,$f0
 lui $t0,0x4300
 mtc1 $t0,$f1
 lwc1 $f2,800($sp)
 mul.s $f0,$f0,$f1
 div.s $f0,$f0,$f2
 trunc.w.s $f0,$f0
 mfc1 $t1,$f0
 nop
 addiu $t1,$t1,1
 sltiu $t2,$t1,129
 beqz $t2,original
 subu $t0,$v1,$t1
 slti $t2,$t0,-32768
 bnez $t2,original
 mtc1 $t1,$f0
 cvt.s.w $f0,$f0
 div.s $f0,$f0,$f1
 mul.s $f0,$f0,$f2
 lwc1 $f1,832($sp)
 sub.s $f1,$f1,$f0
 move $v1,$t0
 swc1 $f1,832($sp)
 swc1 $f1,864($sp)
original:
 # 2fc1a8 is also the inner-loop branch target. Leave it intact.
 j 0x2fc1a8
 sh $v1,496($sp)

# One fixed cut-in rig. Recognize the hidden pivot from its script layout
# and the first two key positions. Translate it before child composition.
portrait:
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 beqz $t0,resume
 lw $t0,480($s2)
 lw $t1,428($s2)
 li $t2,0x130bc
 bne $t1,$t2,resume
 lw $t1,432($s2)
 li $t2,0x80008
 bne $t1,$t2,resume
 nop
 lw $t1,0($t0)
 li $t2,0x000e0200
 bne $t1,$t2,resume
 nop
 lw $t1,24($t0)
 li $t2,0x00c70158
 bne $t1,$t2,resume
 nop
 lw $t1,72($t0)
 li $t2,0x004900a3
 bne $t1,$t2,resume
 lh $t0,400($s2)
 addiu $t0,$t0,-112
 blez $t0,resume
 slti $t1,$t0,142
 li $t2,141
 movz $t0,$t2,$t1
 mtc1 $t0,$f0
 li $t1,0x3ec1aa10
 mtc1 $t1,$f1
 cvt.s.w $f0,$f0
 lwc1 $f2,112($s2)
 mul.s $f0,$f0,$f1
 add.s $f2,$f2,$f0
 swc1 $f2,112($s2)
resume:
 b pivot19
 nop
resume19:
 lbu $v0,430($s2)
 j 0x3016d8
 dsll32 $v0,$v0,25
texture:
 # SP material flag family observed on composited effects.
 lbu $t1,28($s4)
 andi $t1,$t1,0xfc
 xori $t1,$t1,0xbc
 bnez $t1,done
 nop
 li $t1,0x30519a00
 subu $t1,$t0,$t1
 srl $t2,$t1,18
 andi $t1,$t1,15
 or $t1,$t1,$t2
 bnez $t1,done
 ld $t1,-96($t0)
 dli $t2,0x50ab400000008001
 beq $t1,$t2,sprite
 addiu $t3,$t0,-96
 ld $t1,-176($t0)
 dli $t2,0xa0ae400000008001
 bne $t1,$t2,done
 addiu $t3,$t0,-176
 ld $t1,8($t3)
 dli $t2,0x4343143431
 bne $t1,$t2,done
 nop
 li $a2,1
 b bounds
 nop
sprite:
 ld $t1,8($t3)
 li $t2,0x43431
 bne $t1,$t2,done
 move $a2,$zero
bounds:
 lhu $t1,32($s4)
 sltiu $t2,$t1,64
 bnez $t2,done
 lw $t1,56($t3)
 lui $t2,8
 bne $t1,$t2,depth
 lbu $t2,30($s4)
 bnez $a2,depth
 andi $t2,$t2,0x40
 bnez $t2,done
 lhu $t2,32($s4)
 sltiu $t2,$t2,168
 bnez $t2,done
 nop
 # World sprites may already be zoomed in v16. Exclude opaque artwork,
 # tinted backgrounds, and wide source cells except for zero masks.
 # Leave the V16 280 x 176 clear mask and its UV mapping alone.
 lw $t2,32($s4)
 li $t8,0x00b00118
 beq $t2,$t8,done
 lw $t2,28($t3)
 bnez $t2,lit
 lw $t8,16($t3)
 bnez $t8,done
 lw $t8,20($t3)
 bnez $t8,done
 lw $t8,24($t3)
 bnez $t8,done
 nop
 b depth
 nop
lit:
 sltiu $t2,$t2,65
 beqz $t2,done
 lw $t2,20($t3)
 bne $t8,$t2,done
 lw $t2,24($t3)
 bne $t8,$t2,done
 lhu $t8,32($s4)
 lhu $t2,34($s4)
 sltu $t2,$t8,$t2
 beqz $t2,done
 nop
depth:
 li $t2,0x7e000
 subu $t1,$t1,$t2
 sltiu $t1,$t1,0x3c21
 beqz $t1,done
 lw $t4,48($t3)
 lw $t5,-16($t0)
 sltiu $t1,$t4,0x6c01
 beqz $t1,done
 ori $t1,$zero,0x9400
 sltu $t1,$t5,$t1
 beqz $t1,full
 lw $t1,56($t3)
 # Translucent left-half overlay ending near the field center.
 lui $t2,8
 bne $t1,$t2,done
 addiu $t1,$t5,-32768
 addiu $t1,$t1,320
 sltiu $t1,$t1,641
 beqz $t1,done
 lw $t1,28($t3)
 sltiu $t1,$t1,65
 beqz $t1,done
 lw $t1,52($t3)
 sltiu $t1,$t1,0x7901
 beqz $t1,done
 ori $t1,$zero,0x8700
 lw $t2,-12($t0)
 sltu $t1,$t2,$t1
 bnez $t1,done
 nop
full:
 ori $t1,$zero,0xa800
 sltu $t1,$t5,$t1
 beqz $t1,done
 sltiu $t1,$t4,0x5200
 bnez $t1,done
 lw $a0,52($t3)
 sltiu $t1,$a0,0x7f01
 beqz $t1,done
 lw $a1,-12($t0)
 ori $t1,$zero,0x8000
 sltu $t1,$a1,$t1
 bnez $t1,done
 li $t6,0x6500
 ori $t7,$zero,0x9b00
 ori $t1,$zero,0x9400
 sltu $t1,$t5,$t1
 movn $t7,$t5,$t1
 sltu $t1,$t4,$t6
 movn $t6,$t4,$t1
 sltu $t2,$t7,$t5
 movn $t7,$t5,$t2
 and $t1,$t1,$t2
 bnez $t1,done
 # Skip v16 covers on the overlay plane.
 lw $t1,56($t3)
 li $t2,0x81980
 bne $t1,$t2,accept
 sltiu $t1,$t4,0x6500
 bnez $t1,accept
 ori $t1,$zero,0x9b00
 sltu $t1,$t1,$t5
 bnez $t1,accept
 sltiu $t1,$a0,0x7a01
 beqz $t1,accept
 ori $t1,$zero,0x8440
 sltu $t1,$a1,$t1
 beqz $t1,done
 nop
accept:
 lw $v0,32($t3)
 lw $v1,-32($t0)
 beq $v1,$v0,done
 nop
 beqz $a2,spr
 lw $t8,80($t3)
 lw $t9,128($t3)
 beq $t4,$t8,col
 lw $a3,84($t3)
 bne $t5,$t8,done
 nop
 bne $t4,$t9,done
 nop
 bne $a0,$a3,done
 lw $a3,132($t3)
 bne $a1,$a3,done
 nop
 b rows
 nop
col:
 bne $t5,$t9,done
 nop
 bne $a1,$a3,done
 lw $a3,132($t3)
 bne $a0,$a3,done
 nop
 b texcols
 nop
# A clear mask may grow in place. Keep visible sprites unchanged
# and emit up to two narrow strips with reflected U at each edge.
spr:
 lw $t1,56($t3)
 lui $t2,8
 bne $t1,$t2,masktest
 lbu $t1,30($s4)
 andi $t1,$t1,0x20
 bnez $t1,copy
 nop
masktest:
 lw $t1,28($t3)
 bnez $t1,copy
 nop
 sw $t6,48($t3)
 b done
 sw $t7,-16($t0)
copy:
 subu $a3,$v1,$v0
 sra $a3,$a3,5
 beq $t4,$t6,spr0
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,16($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 addu $a1,$v0,$a3
 sw $a1,32($t0)
 sw $t6,48($t0)
 sw $v0,64($t0)
 sw $t4,80($t0)
 addiu $t0,$t0,96
spr0:
 beq $t5,$t7,spr1
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,16($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 subu $a1,$v1,$a3
 sw $v1,32($t0)
 sw $t5,48($t0)
 sw $a1,64($t0)
 sw $t7,80($t0)
 addiu $t0,$t0,96
spr1:
 b done
 sw $t0,5132($s5)
# Two horizontal rows. Keep V and both row colors.
rows:
 subu $a3,$v1,$v0
 sra $a3,$a3,5
 beq $t4,$t6,rows0
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,16($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 lq $a0,96($t3)
 sq $a0,96($t0)
 lq $a0,112($t3)
 sq $a0,112($t0)
 lq $a0,128($t3)
 sq $a0,128($t0)
 lq $a0,144($t3)
 sq $a0,144($t0)
 lq $a0,160($t3)
 sq $a0,160($t0)
 addu $a1,$v0,$a3
 sw $a1,32($t0)
 sw $t6,48($t0)
 sw $v0,64($t0)
 sw $t4,80($t0)
 sw $a1,112($t0)
 sw $t6,128($t0)
 sw $v0,144($t0)
 sw $t4,160($t0)
 addiu $t0,$t0,176
rows0:
 beq $t5,$t7,rows1
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,16($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 lq $a0,96($t3)
 sq $a0,96($t0)
 lq $a0,112($t3)
 sq $a0,112($t0)
 lq $a0,128($t3)
 sq $a0,128($t0)
 lq $a0,144($t3)
 sq $a0,144($t0)
 lq $a0,160($t3)
 sq $a0,160($t0)
 subu $a1,$v1,$a3
 sw $v1,32($t0)
 sw $t5,48($t0)
 sw $a1,64($t0)
 sw $t7,80($t0)
 sw $v1,112($t0)
 sw $t5,128($t0)
 sw $a1,144($t0)
 sw $t7,160($t0)
 addiu $t0,$t0,176
rows1:
 b done
 sw $t0,5132($s5)
# Two vertical columns. Duplicate the color of the adjacent column.
texcols:
 subu $a3,$v1,$v0
 sra $a3,$a3,5
 beq $t4,$t6,texcols0
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,16($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 lq $a0,16($t3)
 sq $a0,96($t0)
 lq $a0,112($t3)
 sq $a0,112($t0)
 lq $a0,128($t3)
 sq $a0,128($t0)
 lq $a0,144($t3)
 sq $a0,144($t0)
 lq $a0,160($t3)
 sq $a0,160($t0)
 addu $a1,$v0,$a3
 sw $a1,32($t0)
 sw $t6,48($t0)
 sw $a1,64($t0)
 sw $t6,80($t0)
 sw $v0,112($t0)
 sw $t4,128($t0)
 sw $v0,144($t0)
 sw $t4,160($t0)
 addiu $t0,$t0,176
texcols0:
 beq $t5,$t7,texcols1
 nop
 lq $a0,0($t3)
 sq $a0,0($t0)
 lq $a0,96($t3)
 sq $a0,16($t0)
 lq $a0,32($t3)
 sq $a0,32($t0)
 lq $a0,48($t3)
 sq $a0,48($t0)
 lq $a0,64($t3)
 sq $a0,64($t0)
 lq $a0,80($t3)
 sq $a0,80($t0)
 lq $a0,96($t3)
 sq $a0,96($t0)
 lq $a0,112($t3)
 sq $a0,112($t0)
 lq $a0,128($t3)
 sq $a0,128($t0)
 lq $a0,144($t3)
 sq $a0,144($t0)
 lq $a0,160($t3)
 sq $a0,160($t0)
 subu $a1,$v1,$a3
 sw $v1,32($t0)
 sw $t5,48($t0)
 sw $v1,64($t0)
 sw $t5,80($t0)
 sw $a1,112($t0)
 sw $t7,128($t0)
 sw $a1,144($t0)
 sw $t7,160($t0)
 addiu $t0,$t0,176
texcols1:
 b done
 sw $t0,5132($s5)
# Before parent composition. Match centered image nodes by shape and pivot.
pivot19:
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 beqz $t0,resume19
 lw $t1,428($s2)
 b rig21
 nop
rigold:
 # Preserve the world-space centers of the sky and horizon layers.
 li $t2,0x800130bc
 beq $t1,$t2,bust19
 nop
 li $t2,0x2130bc
 beq $t1,$t2,land19
 nop
 li $t2,0x3120bc
 beq $t1,$t2,slope19
 nop
 li $t2,0x13000
 beq $t1,$t2,plate19
 ori $t2,$t2,0xbc
 bne $t1,$t2,resume19
 lw $t1,432($s2)
 nop
 li $t2,0x01000100
 bne $t1,$t2,resume19
 lw $t1,400($s2)
 li $t2,0xffe80000
 bne $t1,$t2,resume19
 lw $t1,408($s2)
 li $t2,0x45a66000
 bne $t1,$t2,resume19
 lw $t1,412($s2)
 li $t2,0x454cc000
 bne $t1,$t2,resume19
 lui $t0,0x3fa8
 b zoom19
 nop
plate19:
 lw $t1,432($s2)
 li $t2,0xc00100
 bne $t1,$t2,resume19
 lw $t1,436($s2)
 li $t2,-257
 and $t1,$t1,$t2
 bnez $t1,resume19
 lw $t1,400($s2)
 bnez $t1,resume19
 lw $t1,408($s2)
 li $t2,0x45b33000
 bne $t1,$t2,resume19
 lw $t0,4($s2)
 beqz $t0,resume19
 nop
 lwc1 $f0,96($t0)
 lui $t0,0x3fe4
 mtc1 $t0,$f1
 sub.s $f0,$f0,$f1
 mtc1 $zero,$f1
 max.s $f0,$f0,$f1
 lui $t0,0x3fa0
 mtc1 $t0,$f1
 mul.s $f0,$f0,$f1
 lui $t0,0x3f80
 mtc1 $t0,$f1
 add.s $f0,$f0,$f1
 mfc1 $t0,$f0
 nop
zoom19:
 mtc1 $t0,$f2
 lwc1 $f0,96($s2)
 lwc1 $f1,100($s2)
 mul.s $f0,$f0,$f2
 mul.s $f1,$f1,$f2
 swc1 $f0,96($s2)
 b resume19
 swc1 $f1,100($s2)

screen19:
 li $t1,0x30519a00
 subu $t1,$t0,$t1
 srl $t2,$t1,18
 andi $t1,$t1,15
 or $t1,$t1,$t2
 bnez $t1,old19
 lw $t1,28($s4)
 b layer21
 nop
back20:
 li $t2,0x13a3c
 beq $t1,$t2,streak19
 nop
 li $t2,0x1303c
 beq $t1,$t2,outer19
 nop
 li $t2,0x130bc
 beq $t1,$t2,outer19
 nop
 li $t2,0x120bc
 beq $t1,$t2,arm19
 nop

 li $t2,0x41300c
 beq $t1,$t2,back19
 nop
 li $t2,0x13abc
 beq $t1,$t2,streak19
 nop
 li $t2,0x4160bc
 beq $t1,$t2,bar19
 nop
 li $t2,0x1300c
 beq $t1,$t2,sky19
 lw $t1,-72($t0)
 li $t2,0x81a40
 bne $t1,$t2,old19
 ld $t1,-104($t0)
 li $t2,0x441441
 bne $t1,$t2,old19
 lh $t1,2($s4)
 addiu $t1,$t1,64
 bnez $t1,old19
 lh $t1,0($s4)
 subu $t2,$zero,$t1
 slt $t3,$t1,$zero
 movn $t1,$t2,$t3
 xori $t1,$t1,192
 bnez $t1,old19
 lhu $t1,32($s4)
 xori $t1,$t1,420
 bnez $t1,old19
 # Release the extra width as the diagonal panels contract.
 lwc1 $f0,8($s4)
 trunc.w.s $f0,$f0
 mfc1 $t6,$f0
 nop
 addiu $t6,$t6,-2560
 blez $t6,old19
 slti $t5,$t6,512
 li $t7,512
 movz $t6,$t7,$t5
 addiu $t1,$t0,-80
 li $t2,4
ramp19:
 lw $t3,0($t1)
 addiu $t3,$t3,-32768
 mult $t4,$t3,$t6
 sra $t4,$t4,10
 addu $t4,$t4,$t3
 ori $t5,$zero,0x8000
 addu $t4,$t4,$t5
 sw $t4,0($t1)
 addiu $t2,$t2,-1
 xori $t3,$t2,2
 beqzl $t3,ramp19
 addiu $t1,$t1,32
 bnez $t2,ramp19
 addiu $t1,$t1,16
 b done
 nop
sky19:
 lw $t1,-40($t0)
 li $t2,0x7ff60
 bne $t1,$t2,old19
 ld $t1,-88($t0)
 li $t2,0x43431
 bne $t1,$t2,old19
 lw $t1,32($s4)
 li $t2,0x1000100
 bne $t1,$t2,old19
 lw $t1,-48($t0)
 sltiu $t2,$t1,0x6501
 bnez $t2,old19
 li $t1,0x6500
 b done
 sw $t1,-48($t0)
back19:
 lw $t1,-40($t0)
 li $t2,0x81a40
 bne $t1,$t2,old19
 ld $t1,-88($t0)
 li $t2,0x43431
 bne $t1,$t2,old19
 lw $t1,32($s4)
 li $t2,0x1000180
 bne $t1,$t2,old19
 nop
copy19:
 addiu $t3,$t0,-96
 lw $t4,48($t3)
 lw $t5,80($t3)
 sltiu $t1,$t4,0x6c01
 beqz $t1,old19
 ori $t1,$zero,0x9400
 sltu $t1,$t5,$t1
 bnez $t1,old19
 li $t6,0x6500
 ori $t7,$zero,0x9b00
 sltu $t1,$t4,$t6
 movn $t6,$t4,$t1
 sltu $t1,$t7,$t5
 movn $t7,$t5,$t1
 lw $v0,32($t3)
 b copy
 lw $v1,64($t3)
outer19:
 lw $t1,32($s4)
 li $t2,0x1000020
 bne $t1,$t2,old19
 nop
 b sleeve19
 nop
arm19:
 lw $t1,32($s4)
 li $t2,0x1880068
 bne $t1,$t2,reverse19
 nop
sleeve19:
 ld $t1,-88($t0)
 li $t2,0x43431
 bne $t1,$t2,old19
 lw $t1,-40($t0)
 li $t2,0x81ec0
 bne $t1,$t2,old19
 lw $t1,-16($t0)
 ori $t2,$zero,0x9400
 sltu $t2,$t1,$t2
 bnez $t2,old19
 ori $t2,$zero,0x9b00
 sltu $t3,$t1,$t2
 beqz $t3,old19
 nop
 b done
 sw $t2,-16($t0)
reverse19:
 lw $t1,-40($t0)
 li $t2,0x81980
 bne $t1,$t2,old19
 ld $t1,-88($t0)
 li $t2,0x43431
 bne $t1,$t2,old19
 lw $t1,32($s4)
 li $t2,0x1000100
 bne $t1,$t2,old19
 lw $t1,-48($t0)
 lw $t2,-16($t0)
 subu $t3,$t1,$t2
 slti $t3,$t3,10240
 bnez $t3,old19
 ori $t4,$zero,0x9b00
 li $t5,0x6500
 sltu $t3,$t1,$t4
 movn $t1,$t4,$t3
 sltu $t3,$t5,$t2
 movn $t2,$t5,$t3
 sw $t1,-48($t0)
 b done
 sw $t2,-16($t0)
streak19:
 lw $t1,-120($t0)
 li $t2,0x81ea0
 bne $t1,$t2,old19
 ld $t1,-168($t0)
 dli $t2,0x4343143431
 bne $t1,$t2,old19
 lw $t1,-128($t0)
 lw $t2,-96($t0)
 subu $t3,$t1,$t2
 slti $t3,$t3,9600
 bnez $t3,old19
 ori $t4,$zero,0x9b00
 li $t5,0x6500
 sw $t4,-128($t0)
 sw $t4,-48($t0)
 sw $t5,-96($t0)
 b done
 sw $t5,-16($t0)
bar19:
 lw $t1,-56($t0)
 li $t2,0x81980
 bne $t1,$t2,old19
 ld $t1,-88($t0)
 li $t2,0x44441
 bne $t1,$t2,old19
 lw $t1,-80($t0)
 sltiu $t1,$t1,8
 beqz $t1,old19
 lw $t1,-64($t0)
 lw $t2,-48($t0)
 subu $t3,$t2,$t1
 slti $t3,$t3,10240
 bnez $t3,old19
 ori $t4,$zero,0x9b00
 li $t5,0x6500
 sw $t5,-64($t0)
 sw $t4,-48($t0)
 sw $t5,-32($t0)
 b done
 sw $t4,-16($t0)

land19:
 lw $t1,432($s2)
 li $t2,0x1000100
 beq $t1,$t2,cloud19
 nop
 li $t2,0x500100
 bne $t1,$t2,resume19
 lw $t1,436($s2)
 li $t2,0xb00100
 bne $t1,$t2,resume19
 nop
 b landzoom19
 nop
cloud19:
 lw $t1,400($s2)
 li $t2,0xffe60000
 bne $t1,$t2,resume19
 nop
 b landzoom19
 nop
slope19:
 lw $t1,432($s2)
 li $t2,0x2800b8
 bne $t1,$t2,resume19
 lw $t1,436($s2)
 li $t2,0xd80148
 bne $t1,$t2,resume19
 nop
landzoom19:
 lui $t1,0x3fae
 mtc1 $t1,$f1
 lwc1 $f0,96($s2)
 mul.s $f0,$f0,$f1
 b resume19
 swc1 $f0,96($s2)

# One mirrored pilot rig. Its unit-scale pivot owns head, torso and sleeve.
# Shift in local space to preserve joints through the fade and sprite change.
bust19:
 lw $t1,432($s2)
 bnez $t1,resume19
 lw $t0,480($s2)
 lw $t1,0($t0)
 li $t2,0x50202
 bne $t1,$t2,resume19
 lw $t1,24($t0)
 ori $t2,$zero,0xffe6
 bne $t1,$t2,resume19
 lw $t1,56($t0)
 xori $t1,$t1,27
 bnez $t1,resume19
 lw $t1,64($t0)
 xori $t1,$t1,35
 bnez $t1,resume19
 lui $t0,0x4240
 mtc1 $t0,$f1
 lwc1 $f0,112($s2)
 sub.s $f0,$f0,$f1
 b resume19
 swc1 $f0,112($s2)


# v20. At battle_cull the projected right vertices are already computed.
# Only extend column zero if its left edge lies inside the added margin.
# Keep tile pitch, UV, camera and all later columns unchanged.
tile20:
 lui $a3,0x82
 lw $a3,-0x25b0($a3)
 beqz $a3,tileexit
 lh $a3,512($sp)
 bnez $a3,tileexit
 lui $a3,7
 ori $a3,$a3,0xe0c0
 bne $a3,$s0,tileexit
 lw $a3,784($sp)
 sll $a3,$a3,1
 bnez $a3,tileexit
 lw $a3,804($sp)
 sll $a3,$a3,1
 bnez $a3,tileexit
 lw $a3,800($sp)
 srl $a3,$a3,16
 addiu $a3,$a3,-0x42d6
 sltiu $a3,$a3,42
 bnez $a3,tileexit
 lw $a3,832($sp)
 srl $a3,$a3,16
 addiu $a3,$a3,-0x44ca
 sltiu $a3,$a3,12
 beqz $a3,tileexit
 lui $a3,0x44ca
 sw $a3,832($sp)
 sw $a3,864($sp)
tileexit:
 lui $a3,0x82
 j 0x8c8c3c
 lw $a3,-0x25b0($a3)
rig20:
 li $t2,0x8001300c
 beq $t1,$t2,face20
 nop
 li $t2,0x800130bc
 bne $t1,$t2,rigold
 lw $t2,432($s2)
 li $t3,0x80008
 bne $t2,$t3,rigold
 lw $t2,404($s2)
 xori $t2,$t2,408
 bnez $t2,rigold
 lw $t2,436($s2)
 bnez $t2,rigold
 lui $t2,0x4220
 mtc1 $t2,$f0
 lwc1 $f1,112($s2)
 add.s $f1,$f1,$f0
 b resume19
 swc1 $f1,112($s2)
face20:
 lw $t2,432($s2)
 li $t3,0x80008
 bne $t2,$t3,rigold
 lw $t2,400($s2)
 bnez $t2,rigold
 lw $t2,408($s2)
 li $t3,0x454cc000
 bne $t2,$t3,rigold
 lw $t2,412($s2)
 bne $t2,$t3,rigold
 lui $t0,0x3faa
 b zoom19
 nop
layer20:
 # A uniform lower strip is attached to a vertical gradient.
 li $t2,0x17080
 beq $t1,$t2,lower20
 nop
 ld $t2,-104($t0)
 li $t3,0x441441
 beq $t2,$t3,shade20
 ld $t2,-88($t0)
 li $t3,0x43431
 bne $t2,$t3,rot20
 lw $t2,-40($t0)
 lui $t3,8
 bne $t2,$t3,mist20
 lw $t2,32($s4)
 li $t3,0x800100
 beq $t2,$t3,flame20
 nop
 li $t3,0x780078
 beq $t2,$t3,dark20
 nop
 li $t3,0x10000e8
 beq $t2,$t3,sky20
 nop
 li $t3,0xb00088
 bne $t2,$t3,back20
 lw $t3,36($s4)
 xori $t3,$t3,40
 bnez $t3,back20
 nop
 b wide20
 nop
flame20:
 # Same fire cells switch the page and blend bits as the trail moves.
 li $t3,0xffcfffff
 and $t2,$t1,$t3
 li $t3,0x12000
 bne $t2,$t3,back20
 lw $t3,36($s4)
 xori $t3,$t3,256
 bnez $t3,back20
 nop
 b wide20
 nop
dark20:
 li $t3,0x1308c
 bne $t1,$t3,back20
 lw $t3,36($s4)
 li $t2,0x180038
 bne $t3,$t2,back20
 nop
 b wide20
 nop
sky20:
 # Leave opaque character artwork on this page alone.
 lw $t3,-68($t0)
 sltiu $t3,$t3,97
 beqz $t3,back20
 lw $t3,36($s4)
 xori $t3,$t3,280
 bnez $t3,back20
 nop
wide20:
 lw $t2,-48($t0)
 sltiu $t3,$t2,0x7200
 beqz $t3,back20
 lw $t3,-16($t0)
 ori $t4,$zero,0x8e00
 sltu $t4,$t3,$t4
 bnez $t4,back20
 li $t4,0x6500
 ori $t5,$zero,0x9b00
 sltu $t6,$t2,$t4
 movn $t4,$t2,$t6
 sltu $t6,$t5,$t3
 movn $t5,$t3,$t6
 sw $t4,-48($t0)
 b done
 sw $t5,-16($t0)
shade20:
 li $t2,0x17280
 beq $t1,$t2,upper20
 nop
 lw $t2,-72($t0)
 li $t3,0x81c00
 bne $t2,$t3,column20
 lw $t3,32($s4)
 li $t4,0x1000150
 bne $t3,$t4,back20
 lw $t3,-80($t0)
 lw $t4,-32($t0)
 bne $t3,$t4,back20
 lw $t4,-64($t0)
 subu $t4,$t4,$t3
 slti $t4,$t4,7680
 bnez $t4,back20
 li $t4,0x6500
 ori $t5,$zero,0x9b00
 sw $t4,-80($t0)
 sw $t4,-32($t0)
 sw $t5,-64($t0)
 b done
 sw $t5,-16($t0)
column20:
 # Matching outer edges of the upper diagonal fade. Preserve the
 # moving inner vertices while the wipe contracts.
 li $t4,0x81c20
 bne $t2,$t4,other20
 nop
 li $t4,0xa001a4
 bne $t3,$t4,back20
 andi $t4,$t1,0xff00
 xori $t4,$t4,0x7e00
 bnez $t4,otheredge20
 nop
 lw $t4,-64($t0)
 sltiu $t5,$t4,0x6dc1
 beqz $t5,back20
 addiu $t4,$t4,-2048
 sw $t4,-64($t0)
 lw $t4,-80($t0)
 addiu $t4,$t4,-2048
 b done
 sw $t4,-80($t0)
otheredge20:
 xori $t4,$t4,0x800
 bnez $t4,back20
 lw $t4,-16($t0)
 ori $t5,$zero,0x9240
 sltu $t5,$t4,$t5
 bnez $t5,back20
 addiu $t4,$t4,2048
 sw $t4,-16($t0)
 lw $t4,-32($t0)
 addiu $t4,$t4,2048
 b done
 sw $t4,-32($t0)
other20:
 # A short horizontal ramp belongs to one split panel. The inner
 # divider must stay fixed. Only its left edge can reach the margin.
 li $t4,0x81970
 beq $t2,$t4,panel20
 andi $t4,$t1,0xff00
 xori $t4,$t4,0x7600
 beqz $t4,alpha20
 nop
 # Only horizontal fades using source alpha at one edge.
 andi $t3,$t1,0x7200
 xori $t3,$t3,0x6200
 beqz $t3,alpha20
 nop
 li $t3,0x81c10
 bne $t2,$t3,back20
 nop
alpha20:
 lw $t3,-80($t0)
 lw $t4,-64($t0)
 bne $t3,$t4,back20
 lw $t4,-32($t0)
 lw $t5,-16($t0)
 bne $t4,$t5,back20
 lw $t5,-76($t0)
 lw $t6,-60($t0)
 subu $t5,$t6,$t5
 sra $t6,$t5,31
 xor $t5,$t5,$t6
 slti $t5,$t5,3520
 bnez $t5,back20
 lw $t5,-36($t0)
 beqz $t5,reverse20
 lw $t5,-84($t0)
 bnez $t5,back20
 sltiu $t5,$t4,0x7101
 bnez $t5,left20
 ori $t5,$zero,0x8f00
 sltu $t5,$t4,$t5
 bnez $t5,back20
 ori $t5,$zero,0x9b00
 sltu $t6,$t4,$t5
 beqz $t6,back20
 nop
 b fill20
 nop
left20:
 li $t5,0x6500
 sltu $t6,$t5,$t4
 beqz $t6,back20
 nop
fill20:
 sw $t5,-32($t0)
 b done
 sw $t5,-16($t0)

rot20:
 ld $t2,-152($t0)
 dli $t3,0x434343431
 bne $t2,$t3,back20
 lw $t2,-104($t0)
 lui $t3,8
 bne $t2,$t3,back20
 lw $t2,32($s4)
 li $t3,0x10000e8
 beq $t2,$t3,skyrot20
 nop
 li $t3,0xb00080
 beq $t2,$t3,haze20
 nop
 li $t3,0x4000d0
 beq $t2,$t3,stretch20
 nop
 li $t3,0x4800d0
 bne $t2,$t3,back20
 nop
stretch20:
 lw $t3,-80($t0)
 lw $t4,-112($t0)
 subu $t3,$t3,$t4
 slti $t3,$t3,10240
 bnez $t3,back20
 li $t6,256
 b stretchloop20
 addiu $t1,$t0,-112
haze20:
 lw $t3,36($s4)
 xori $t3,$t3,48
 bnez $t3,back20
 li $t6,448
 b stretchloop20
 addiu $t1,$t0,-112

stretchloop20:
 li $t2,4
quad20:
 lw $t3,0($t1)
 addiu $t3,$t3,-32768
 mult $t4,$t3,$t6
 sra $t4,$t4,10
 addu $t4,$t4,$t3
 ori $t5,$zero,0x8000
 addu $t4,$t4,$t5
 sw $t4,0($t1)
 addiu $t2,$t2,-1
 bnez $t2,quad20
 addiu $t1,$t1,32
 b done
 nop

reverse20:
 beqz $t5,back20
 sltiu $t5,$t3,0x7101
 beqz $t5,back20
 sltiu $t5,$t3,0x6500
 bnez $t5,back20
 li $t5,0x6500
 sw $t5,-80($t0)
 b done
 sw $t5,-64($t0)

skyrot20:
 # Only the reversed, near-horizontal companion sky layer.
 lw $t3,-112($t0)
 lw $t4,-80($t0)
 subu $t3,$t3,$t4
 slti $t3,$t3,11200
 bnez $t3,back20
 lw $t3,-108($t0)
 lw $t4,-76($t0)
 subu $t3,$t3,$t4
 addiu $t3,$t3,384
 sltiu $t3,$t3,769
 beqz $t3,back20
 lw $t3,36($s4)
 xori $t3,$t3,280
 bnez $t3,back20
 li $t6,112
 b stretchloop20
 addiu $t1,$t0,-112

panel20:
 li $t4,0x3000b8
 bne $t3,$t4,back20
 lw $t4,-80($t0)
 lw $t5,-32($t0)
 bne $t4,$t5,back20
 lw $t5,-64($t0)
 subu $t5,$t5,$t4
 slti $t5,$t5,7168
 bnez $t5,back20
 sltiu $t5,$t4,0x6c01
 beqz $t5,back20
 sltiu $t5,$t4,0x6500
 bnez $t5,back20
 li $t5,0x6500
 sw $t5,-80($t0)
 b done
 sw $t5,-32($t0)

mist20:
 lw $t3,-40($t0)
 li $t4,0x819a0
 bne $t3,$t4,back20
 nop
 li $t4,0x10000e8
 bne $t2,$t4,back20
 lw $t3,36($s4)
 xori $t3,$t3,280
 bnez $t3,back20
 lw $t3,-68($t0)
 sltiu $t3,$t3,65
 beqz $t3,back20
 nop
 b copy19
 nop
lower20:
 ld $t2,-88($t0)
 li $t3,0x44441
 bne $t2,$t3,back20
 lw $t2,32($s4)
 li $t3,0x400150
 bne $t2,$t3,back20
 addiu $t2,$t0,-64
 b linked20
 nop
upper20:
 lw $t2,32($s4)
 li $t3,0x1000150
 bne $t2,$t3,back20
 addiu $t2,$t0,-80
linked20:
 lw $t3,0($t2)
 lw $t4,-32($t0)
 bne $t3,$t4,back20
 lw $t4,16($t2)
 subu $t4,$t4,$t3
 slti $t4,$t4,11520
 bnez $t4,back20
 li $t4,0x6500
 ori $t5,$zero,0x9b00
 sw $t4,0($t2)
 sw $t4,-32($t0)
 sw $t5,16($t2)
 b done
 sw $t5,-16($t0)

# V21: two fixed composite close-up roots, before child composition.
rig21:
 li $t2,0x80013080
 bne $t1,$t2,rig20
 lw $t2,432($s2)
 li $t3,0x80008
 bne $t2,$t3,rig20
 lw $t2,408($s2)
 li $t3,0x45223000
 bne $t2,$t3,rig20
 lw $t2,412($s2)
 lui $t3,0x4500
 bne $t2,$t3,rig20
 lui $t0,0x3fab
 b zoom19
 nop
# All producers have already passed the battle and arena guards.
layer21:
 ld $t2,-104($t0)
 li $t3,0x441441
 beq $t2,$t3,ramp21
 ld $t2,-88($t0)
 li $t3,0x44441
 beq $t2,$t3,flat21
 nop
 li $t3,0x43431
 beq $t2,$t3,sprite21
 ld $t2,-168($t0)
 dli $t3,0x4343143431
 beq $t2,$t3,paired21
 ld $t2,-152($t0)
 dli $t3,0x434343431
 bne $t2,$t3,layer20
 lw $t2,32($s4)
 li $t3,0xf800f0
 beq $t2,$t3,sleeves21
 nop
 li $t3,0x500100
 beq $t2,$t3,lip21
 nop
 li $t3,0x5800a8
 beq $t2,$t3,leftRay21
 nop
 li $t3,0x6000a8
 beq $t2,$t3,ray21
 nop
 li $t3,0xa80100
 beq $t2,$t3,strip21
 nop
 li $t3,0xb80128
 bne $t2,$t3,layer20
 lw $t2,-104($t0)
 li $t3,0x81980
 bne $t2,$t3,layer20
 li $t6,184
 b stretchloop20
 addiu $t1,$t0,-112
strip21:
 lw $t2,-80($t0)
 lw $t3,-112($t0)
 subu $t2,$t2,$t3
 slti $t2,$t2,10240
 bnez $t2,layer20
 li $t6,438
 b stretchloop20
 addiu $t1,$t0,-112
paired21:
 lw $t2,32($s4)
 li $t3,0x1000200
 beq $t2,$t3,slant21
 nop
 li $t3,0x1000100
 beq $t2,$t3,sky21
 nop
 li $t3,0x8800f8
 beq $t2,$t3,sky21
 nop
 li $t3,0xa80100
 bne $t2,$t3,layer20
 nop
sky21:
 lw $t2,-120($t0)
 lui $t3,8
 bne $t2,$t3,layer20
 lw $t2,-16($t0)
 lw $t3,-128($t0)
 subu $t2,$t2,$t3
 slti $t2,$t2,10240
 bnez $t2,layer20
 li $t6,332
 b pairedscale21
 addiu $t1,$t0,-128
slant21:
 li $t2,0x213abc
 bne $t1,$t2,layer20
 lw $t2,-128($t0)
 lw $t3,-96($t0)
 subu $t3,$t3,$t2
 slti $t3,$t3,12500
 bnez $t3,layer20
 lw $t3,-48($t0)
 addiu $t2,$t2,-2112
 addiu $t3,$t3,-2112
 sw $t2,-128($t0)
 b done
 sw $t3,-48($t0)
sprite21:
 lw $t2,32($s4)
 li $t3,0x10000e8
 beq $t2,$t3,reverseSky21
 nop
 lw $t2,-40($t0)
 lui $t3,8
 bne $t2,$t3,layer20
 lw $t2,32($s4)
 li $t3,0x1000100
 beq $t2,$t3,cell21
 nop
 li $t3,0x500100
 beq $t2,$t3,cell21
 nop
 li $t3,0x8800f8
 beq $t2,$t3,black21
 nop
 li $t3,0x580100
 beq $t2,$t3,black21
 nop
 li $t3,0x9000c8
 bne $t2,$t3,layer20
black21:
 lw $t3,-80($t0)
 bnez $t3,layer20
 nop
 b wide20
 nop
cell21:
 andi $t3,$t1,0xf0ff
 xori $t3,$t3,0x30bc
 bnez $t3,layer20
 lw $t3,36($s4)
 beqz $t3,tall21
 nop
 li $t2,0xb00100
 bne $t2,$t3,layer20
 nop
 b wide20
 nop
tall21:
 lw $t2,-12($t0)
 lw $t3,-44($t0)
 subu $t2,$t2,$t3
 slti $t2,$t2,3024
 bnez $t2,layer20
 nop
 b wide20
 nop
ramp21:
 lw $t2,32($s4)
 li $t3,0xd80150
 beq $t2,$t3,hit21
 nop
 li $t3,0xe80198
 beq $t2,$t3,fade21
 nop
 li $t3,0x1000150
 beq $t2,$t3,tilt21
 nop
 li $t3,0x1000200
 beq $t2,$t3,full21
 nop
 li $t3,0xe00160
 beq $t2,$t3,full21
 nop
 li $t3,0x980198
 beq $t2,$t3,light21
 nop
 li $t3,0x500130
 bne $t2,$t3,layer20
 lw $t2,-72($t0)
 li $t3,0x81980
 bne $t2,$t3,layer20
 lw $t2,-32($t0)
 lw $t3,-16($t0)
 subu $t4,$t2,$t3
 addiu $t4,$t4,480
 sltiu $t4,$t4,961
 beqz $t4,layer20
 sltiu $t4,$t2,0x6e00
 bnez $t4,left21
 ori $t4,$zero,0x9200
 sltu $t4,$t2,$t4
 bnez $t4,layer20
 li $t4,1600
 b ends21
 nop
left21:
 li $t4,-1600
ends21:
 addu $t2,$t2,$t4
 addu $t3,$t3,$t4
 sw $t2,-32($t0)
 b done
 sw $t3,-16($t0)
light21:
 lw $t4,-32($t0)
 ori $t5,$zero,0x9250
 sltu $t4,$t4,$t5
 bnez $t4,layer20
 lw $t4,-16($t0)
 sltu $t4,$t4,$t5
 bnez $t4,layer20
 li $t4,1856
 lw $t2,-32($t0)
 b ends21
 lw $t3,-16($t0)
full21:
 li $t3,0x417600
 beq $t1,$t3,angle21
 nop
 li $t3,0x417e00
 beq $t1,$t3,angle21
 nop
 lw $t4,-72($t0)
 li $t5,0x7ffa0
 beq $t4,$t5,angle21
 nop
 li $t5,0x7ffe0
 beq $t4,$t5,angle21
 nop
 lw $t2,-80($t0)
 lw $t3,-32($t0)
 bne $t2,$t3,reverse21
 lw $t3,-64($t0)
 lw $t4,-16($t0)
 bne $t3,$t4,layer20
 subu $t4,$t3,$t2
 slti $t4,$t4,10240
 bnez $t4,layer20
 li $t4,0x6500
 ori $t5,$zero,0x9b00
 sltu $t6,$t2,$t4
 movn $t4,$t2,$t6
 sltu $t6,$t5,$t3
 movn $t5,$t3,$t6
 sw $t4,-80($t0)
 sw $t4,-32($t0)
 sw $t5,-64($t0)
 b done
 sw $t5,-16($t0)
reverse21:
 bne $t2,$t3,layer20
 lw $t4,-16($t0)
 lw $t5,-32($t0)
 bne $t4,$t5,layer20
 lw $t4,-84($t0)
 beqz $t4,layer20
 lw $t4,-36($t0)
 bnez $t4,layer20
 ori $t4,$zero,0x9400
 sltu $t5,$t2,$t4
 bnez $t5,leftedge21
 ori $t4,$zero,0x9b00
 sltu $t5,$t2,$t4
 beqz $t5,layer20
 nop
 sw $t4,-80($t0)
 b done
 sw $t4,-64($t0)
flat21:
 lw $t2,32($s4)
 li $t3,0x680078
 beq $t2,$t3,wedge21
 nop
 li $t3,0x1000170
 beq $t2,$t3,flash21
 nop
 li $t3,0x1000198
 beq $t2,$t3,flash21
 nop
 li $t3,0xe80198
 bne $t2,$t3,layer20
 lw $t2,-64($t0)
 lw $t3,-48($t0)
 bne $t2,$t3,layer20
 lw $t3,-16($t0)
 subu $t3,$t2,$t3
 slti $t3,$t3,12800
 bnez $t3,layer20
 ori $t3,$zero,0x9b00
 sltu $t4,$t2,$t3
 beqz $t4,layer20
 nop
 sw $t3,-64($t0)
 b done
 sw $t3,-48($t0)
flash21:
 lw $t2,-64($t0)
 lw $t3,-48($t0)
 subu $t4,$t2,$t3
 sra $t5,$t4,31
 xor $t4,$t4,$t5
 slti $t4,$t4,11000
 bnez $t4,layer20
 li $t4,0x6500
 ori $t6,$zero,0x9b00
 beqz $t5,flip21
 nop
 b set21
 nop
flip21:
 move $t3,$t4
 move $t4,$t6
 move $t6,$t3
set21:
 sw $t4,-64($t0)
 sw $t4,-32($t0)
 sw $t6,-48($t0)
 b done
 sw $t6,-16($t0)
pairedscale21:
 li $t2,4
loop21:
 lw $t3,0($t1)
 addiu $t3,$t3,-32768
 mult $t4,$t3,$t6
 sra $t4,$t4,10
 addu $t4,$t4,$t3
 ori $t5,$zero,0x8000
 addu $t4,$t4,$t5
 sw $t4,0($t1)
 addiu $t2,$t2,-1
 xori $t3,$t2,2
 beqzl $t3,loop21
 addiu $t1,$t1,48
 bnez $t2,loop21
 addiu $t1,$t1,32
 b done
 nop

leftedge21:
 sltiu $t5,$t2,0x6c01
 beqz $t5,layer20
 sltiu $t5,$t2,0x6500
 bnez $t5,layer20
 li $t4,0x6500
 sw $t4,-80($t0)
 b done
 sw $t4,-64($t0)
angle21:
 li $t6,448
 li $t2,4
 b ramp19
 addiu $t1,$t0,-80

# Fan of streaks on the foreground plane. Keep near ends fixed.
ray21:
 lw $t3,-104($t0)
 li $t4,0x81980
 bne $t3,$t4,layer20
 lw $t3,36($s4)
 li $t4,0xa00158
 bne $t3,$t4,layer20
 lw $t3,-80($t0)
 lw $t4,-16($t0)
 addu $t3,$t3,$t4
 srl $t3,$t3,1
 ori $t4,$zero,0x9100
 sltu $t4,$t3,$t4
 bnez $t4,layer20
 lw $t3,-80($t0)
 lw $t4,-112($t0)
 subu $t5,$t3,$t4
 slti $t6,$t5,3648
 bnez $t6,layer20
 addiu $t2,$t0,-80
 li $t6,2
rayloop21:
 lw $t3,0($t2)
 lw $t4,-32($t2)
 subu $t5,$t3,$t4
 sra $t5,$t5,1
 addu $t3,$t3,$t5
 sw $t3,0($t2)
 lw $t3,4($t2)
 lw $t4,-28($t2)
 subu $t5,$t3,$t4
 sra $t5,$t5,1
 addu $t3,$t3,$t5
 sw $t3,4($t2)
 addiu $t6,$t6,-1
 bnez $t6,rayloop21
 addiu $t2,$t2,64
 b done
 nop
tilt21:
 li $t3,0x417a80
 beq $t1,$t3,tiltcolor21
 nop
 li $t3,0x417280
 beq $t1,$t3,tiltcolor21
 nop
 li $t3,0x17280
 bne $t1,$t3,layer20
 lw $t3,-80($t0)
 lw $t4,-32($t0)
 beq $t3,$t4,layer20
 lw $t4,-64($t0)
 subu $t4,$t4,$t3
 slti $t4,$t4,11000
 bnez $t4,layer20
 li $t6,448
 li $t2,4
 b ramp19
 addiu $t1,$t0,-80

tiltcolor21:
 lw $t4,-80($t0)
 lw $t5,-64($t0)
 subu $t5,$t5,$t4
 slti $t5,$t5,12800
 bnez $t5,layer20
 li $t6,256
 li $t2,4
 b ramp19
 addiu $t1,$t0,-80
lip21:
 li $t3,0x6130bc
 bne $t1,$t3,layer20
 lw $t3,36($s4)
 li $t4,0xb00100
 bne $t3,$t4,layer20
 lw $t3,-80($t0)
 lw $t4,-112($t0)
 subu $t3,$t3,$t4
 slti $t3,$t3,12288
 bnez $t3,layer20
 li $t6,208
 b stretchloop20
 addiu $t1,$t0,-112
wedge21:
 li $t3,0x17000
 bne $t1,$t3,layer20
 lw $t3,-80($t0)
 bnez $t3,layer20
 lw $t3,36($s4)
 li $t4,0x80180
 bne $t3,$t4,layer20
 addiu $t2,$t0,-64
 li $t6,4
wloop21:
 lw $t3,0($t2)
 addiu $t3,$t3,-32768
 sra $t4,$t3,1
 addu $t4,$t3,$t4
 ori $t3,$zero,0x8000
 addu $t4,$t3,$t4
 sw $t4,0($t2)
 addiu $t6,$t6,-1
 bnez $t6,wloop21
 addiu $t2,$t2,16
 b done
 nop

# Near-full mirrored sky, both axes reversed.
reverseSky21:
 lw $t3,36($s4)
 xori $t3,$t3,280
 bnez $t3,layer20
 lw $t3,-40($t0)
 lui $t4,8
 bne $t3,$t4,layer20
 lw $t3,-48($t0)
 lw $t4,-16($t0)
 subu $t5,$t3,$t4
 slti $t5,$t5,11000
 bnez $t5,layer20
 lw $t5,-44($t0)
 lw $t6,-12($t0)
 subu $t5,$t5,$t6
 slti $t5,$t5,3200
 bnez $t5,layer20
 ori $t5,$zero,0x9b00
 li $t6,0x6500
 sltu $t2,$t5,$t3
 movn $t5,$t3,$t2
 sltu $t2,$t4,$t6
 movn $t6,$t4,$t2
 sw $t5,-48($t0)
 b done
 sw $t6,-16($t0)
fade21:
 lw $t3,-72($t0)
 li $t4,0x81920
 beq $t3,$t4,vignette21
 nop
 li $t4,0x81980
 bne $t3,$t4,layer20
 lw $t3,-80($t0)
 lw $t4,-32($t0)
 bne $t3,$t4,layer20
 lw $t4,-64($t0)
 subu $t5,$t3,$t4
 slti $t5,$t5,12800
 bnez $t5,layer20
 li $t5,0x6500
 sltu $t6,$t5,$t4
 beqz $t6,layer20
 nop
 sw $t5,-64($t0)
 b done
 sw $t5,-16($t0)
vignette21:
 lw $t3,36($s4)
 li $t4,0x80030
 bne $t3,$t4,layer20
 li $t6,496
 li $t2,4
 b ramp19
 addiu $t1,$t0,-80
# Sleeve pair: lengthen only the outside pair of vertices.
sleeves21:
 lw $t3,-104($t0)
 li $t4,0x81ea0
 bne $t3,$t4,layer20
 lw $t3,36($s4)
 xori $t3,$t3,80
 bnez $t3,layer20
 lw $t3,-80($t0)
 lw $t4,-16($t0)
 lw $t5,-112($t0)
 sltiu $t5,$t5,0x70c0
 bnez $t5,lsleeve21
 ori $t5,$zero,0x8f00
 sltu $t5,$t4,$t5
 bnez $t5,layer20
 li $t5,2240
 b cuffs21
 nop
lsleeve21:
 lw $t3,-112($t0)
 lw $t4,-48($t0)
 addiu $t3,$t3,-2240
 addiu $t4,$t4,-2240
 sw $t3,-112($t0)
 b done
 sw $t4,-48($t0)
cuffs21:
 addu $t3,$t3,$t5
 addu $t4,$t4,$t5
 sw $t3,-80($t0)
 b done
 sw $t4,-16($t0)

# Tilted hit vignette: preserve the transition's transparent stop.
hit21:
 lw $t3,-72($t0)
 li $t4,0x81980
 bne $t3,$t4,layer20
 lw $t3,-32($t0)
 sltiu $t4,$t3,0x7000
 beqz $t4,layer20
 lw $t2,-80($t0)
 subu $t2,$t2,$t3
 slti $t2,$t2,8704
 bnez $t2,layer20
 lw $t2,-32($t0)
 lw $t3,-16($t0)
 b ends21
 li $t4,-2304
# Same far-edge extrapolation for rays directed toward the left.
leftRay21:
 lw $t3,-104($t0)
 lui $t4,8
 bne $t3,$t4,layer20
 lw $t3,36($s4)
 li $t4,0xa80050
 bne $t3,$t4,layer20
 lw $t3,-80($t0)
 lw $t4,-16($t0)
 addu $t4,$t4,$t3
 srl $t4,$t4,1
 sltiu $t4,$t4,0x6e80
 beqz $t4,layer20
 lw $t4,-112($t0)
 subu $t4,$t4,$t3
 slti $t4,$t4,3392
 bnez $t4,layer20
 addiu $t2,$t0,-80
 b rayloop21
 li $t6,2
