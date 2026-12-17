# Queue one native subtitle before the font atlas upload. The regional donor
# carries the gallery lines. SP's two BSW effects use a separate tri-language
# table at the following call site. Neither path keeps state across frames.
.ifdef LANG_IMPORT
 .equ ORIGINAL,0x1bb330
 .equ POOL,0x629bb0
 .equ STYLE,0x4ed5b0
 .equ PRINT,0x13d050
 .equ STRIDE,32
.else
 .equ STRIDE,12
.endif
.set noreorder
.set noat
.text
.globl draw
draw:
 addiu $sp,$sp,-96
 sd $ra,88($sp)
 jal ORIGINAL
 nop
 sd $v0,80($sp)
 # Active, loaded, playing slots only.
 li $10,POOL
 li $11,40
slot:
 lbu $12,0x3c($10)
 beqz $12,next
 lbu $12,0x3f($10)
 xori $12,$12,1
 bnez $12,next
 lw $12,0($10)
 beqz $12,next
 lhu $12,0x2c($10)
.ifdef LANG_IMPORT
 li $13,260
 beq $12,$13,match
 li $13,302
 bne $12,$13,next
 nop
.else
 addiu $13,$12,-255
 sltiu $13,$13,28
 beqz $13,next
 nop
.endif
match:
 lhu $13,0x32($10)
 la $14,cues
line:
 lhu $15,0($14)
 beqz $15,next
 nop
 bne $15,$12,advance
 lhu $15,2($14)
 sltu $15,$13,$15
 bnez $15,advance
 lhu $15,4($14)
 sltu $15,$13,$15
 bnez $15,render
 nop
advance:
 b line
 addiu $14,$14,STRIDE
next:
 addiu $11,$11,-1
 bnez $11,slot
 addiu $10,$10,80
 b done
 nop
render:
.ifdef LANG_IMPORT
 li $12,LANG_IMPORT
 lw $12,0($12)
 lw $13,0($12)
 sltiu $12,$13,3
 beqz $12,done
 sll $13,$13,3
 addu $14,$14,$13
 lw $a0,8($14)
 lw $a1,12($14)
.else
 lw $a0,8($14)
 lh $a1,6($14)
.endif
 # Save the native text style, but retain the queued glyphs.
 li $12,STYLE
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
 li $a2,90
 move $a3,$zero
 li $8,0xffffff
 jal PRINT
 move $9,$zero
 li $12,STYLE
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
.balign 4
cues:
.include "cues.inc"
