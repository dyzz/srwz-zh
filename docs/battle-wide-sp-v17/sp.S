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
 lbu $t0,29($s4)
 andi $t0,$t0,0x40
 beqz $t0,done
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
 lbu $v0,430($s2)
 j 0x3016d8
 dsll32 $v0,$v0,25
