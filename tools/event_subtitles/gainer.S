# Best SLPS_732.70. Separate clocks for the three story clips.
.set noreorder
.set noat
.text
.globl arm_voice
arm_voice:
 addiu $sp,$sp,-32
 sd $ra,16($sp)
 sd $a0,0($sp)
 jal 0x209600
 sd $a1,8($sp)
 ld $a1,8($sp)
 ld $a0,0($sp)
 ld $ra,16($sp)
 bnez $a1,return
 addiu $sp,$sp,32
 la $10,state
 sw $zero,0($10)
 beqz $v0,return
 addiu $11,$a0,-31
 sltiu $12,$11,3
 beqz $12,return
 lui $12,0x56
 lhu $12,-0x729c($12)
 xori $12,$12,40
 bnez $12,return
 sll $11,$11,2
 la $12,clips
.ifdef LANG_ID
 li $13,LANG_ID
 lw $13,0($13)
 sltiu $14,$13,3
 beqz $14,return
 sll $14,$13,1
 addu $14,$14,$13
 sll $14,$14,2
 addu $12,$12,$14
.endif
 addu $12,$12,$11
 lw $12,0($12)
 sw $zero,4($10)
 sw $12,0($10)
return:
 jr $ra
 nop

.org 0x100
.globl draw
draw:
 addiu $sp,$sp,-96
 sd $ra,88($sp)
 jal 0x1b79a0
 nop
 sd $v0,80($sp)
 la $10,state
 lw $11,0($10)
 beqz $11,done
 lui $12,0x59
 lbu $12,0x7f1e($12)   # native 188e70(46), 1 playing, 2 pending
 lw $13,4($10)
 beqz $12,clear
 addiu $12,$12,-1
 bnez $12,done
 nop
advance:
 lhu $12,0($11)
 sltu $12,$13,$12
 bnez $12,render
 addiu $14,$11,8
 lw $12,4($14)
 bnez $12,advance
 move $11,$14
clear:
 sw $zero,4($10)
 b done
 sw $zero,0($10)
render:
 sw $11,0($10)
 addiu $13,$13,1
 sw $13,4($10)
 lw $a0,4($11)
 lh $a1,2($11)
 # Queue before the atlas upload and 1432d8 flush. Restore style only.
 li $12,0x46eb30
 ld $13,16($12)
 sd $13,0($sp)
 ld $13,24($12)
 sd $13,8($sp)
 ld $13,32($12)
 sd $13,16($sp)
 lw $13,40($12)
 sw $13,24($sp)
 lw $13,80($12)
 sw $13,28($sp)
 sw $zero,28($12)
 li $13,0x80ffffff
 sw $13,36($12)
 li $13,0x80000000
 sw $13,40($12)
 li $13,1
 sw $13,80($12)
 li $a2,-94
 move $a3,$zero
 li $8,0xffffff
 jal 0x13c5a0
 move $9,$zero
 li $12,0x46eb30
 ld $13,0($sp)
 sd $13,16($12)
 ld $13,8($sp)
 sd $13,24($12)
 ld $13,16($sp)
 sd $13,32($12)
 lw $13,24($sp)
 sw $13,40($12)
 lw $13,28($sp)
 sw $13,80($12)
done:
 ld $v0,80($sp)
 ld $ra,88($sp)
 jr $ra
 addiu $sp,$sp,96
.org 0x300
state: .word 0,0
clips: .word c31,c32,c33
.ifdef LANG_ID
 .word twc31,twc32,twc33,hkc31,hkc32,hkc33
.endif
.include "cues.inc"
