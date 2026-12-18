.set noreorder
.set noat
.text
# Insert at hud_standard, packed battle draws only.
start:
# Only battle PACKED, one loop. Use the tag length before reading its payload.
 xori $t5,$ra,4
 bnez $t5,normal
 xori $t5,$a2,1
 or $t5,$t5,$t2
 bnez $t5,normal
 sll $t6,$a3,4
 addu $t6,$a1,$t6
 sltu $t6,$a0,$t6
 bnez $t6,normal
 nop
 li $t5,0x44441
 beq $t1,$t5,flat13
 nop
 li $t5,0x441441
 beq $t1,$t5,ramp13
 nop
 li $t5,0x43431
 beq $t1,$t5,sprite13
 li $t4,2
 dli $t5,0x4343143431
 beq $t1,$t5,paired13
 nop
 dli $t5,0x434343431
 bne $t1,$t5,edge
 li $t4,4
 lw $t5,40($a1)
 li $t6,0x81980
 bnel $t5,$t6,edge
 nop
 b inset13
 nop
flat13:
 lw $t5,24($a1)
 li $t6,0x80000
 bne $t5,$t6,plane13
 nop
 # In the world plane accept only full white flashes or opaque fills.
 lbu $t5,12($a1)
 sltiu $t5,$t5,128
 beqz $t5,axis13
 lbu $t5,0($a1)
 xori $t5,$t5,255
 bnez $t5,edge
 lbu $t5,4($a1)
 xori $t5,$t5,255
 bnez $t5,edge
 lbu $t5,8($a1)
 xori $t5,$t5,255
 beqz $t5,axis13
 nop
 b edge
 nop
ramp13:
 lw $t5,24($a1)
 li $t6,0x80000
 beq $t5,$t6,deep13
 addiu $t6,$t6,-1600
 bne $t5,$t6,plane13
 lhu $t6,16($a1)
 xori $t6,$t6,0x6c00
 bnez $t6,edge
 lhu $t6,80($a1)
 xori $t6,$t6,0x9400
 beqz $t6,keep
 nop
plane13:
 li $t6,0x81900
 subu $t5,$t5,$t6
 sltiu $t5,$t5,0x321
 beqz $t5,edge
 nop
axis13:
 # Two supported orders. Reject tilted color strips.
 lhu $t5,16($a1)
 lhu $t6,32($a1)
 beq $t5,$t6,rect13
 lhu $t5,20($a1)
 lhu $t6,36($a1)
 bne $t5,$t6,tilt13
 nop
rect13:
 addiu $t8,$a1,16
 addiu $t4,$a1,64
 xori $t5,$a3,6
 beqzl $t5,extent13
 addiu $t4,$t4,16
 b extent13
 nop
# Large vertical or slanted fades with their opaque end beyond the field.
deep13:
 lhu $t5,20($a1)
 lhu $t6,36($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 sltiu $t5,$t5,7168
 bnez $t5,edge
 lhu $t5,16($a1)
 lhu $t6,80($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 sltiu $t5,$t5,8704
 bnez $t5,edge
 lbu $t5,12($a1)
 lbu $t6,60($a1)
 or $t5,$t5,$t6
 sltiu $t5,$t5,128
 beqz $t5,keep
 nop
 b edge
 nop
paired13:
 lw $t5,40($a1)
 li $t6,0x81980
 addiu $t8,$t6,32
 beql $t5,$t8,extentPair
 addiu $t8,$a1,32
 bne $t5,$t6,edge
 lw $t5,44($sp)
 xori $t5,$t5,0x4000
 beqz $t5,zoom13
 lbu $t5,12($a1)
 bnez $t5,edge
 addiu $t8,$a1,32
extentPair:
 b extent13
 addiu $t4,$a1,144
sprite13:
 lw $t5,40($a1)
 li $t6,0x81980
 beq $t5,$t6,inset13
 addiu $t6,$t6,32
 beq $t5,$t6,testrect13
 nop
 li $t6,0x81a40
 beq $t5,$t6,testrect13
 li $t6,0x80000
 bne $t5,$t6,edge
 lhu $t5,16($a1)
 lhu $t6,48($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 addiu $t6,$t5,-3968
 sltiu $t6,$t6,129
 beqz $t6,worldsize13
 lhu $t6,52($a1)
 lhu $t8,20($a1)
 subu $t6,$t6,$t8
 pabsw $t6,$t6
 andi $t6,$t6,65535
 sltiu $t6,$t6,3968
 beqz $t6,edge
 nop
worldsize13:
 sltiu $t5,$t5,3584
 bnez $t5,edge
 lhu $t5,52($a1)
 lhu $t6,20($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 sltiu $t5,$t5,2560
 bnez $t5,edge
 nop
 b testrect13
 nop
inset13:
 lw $t5,44($sp)
 xori $t5,$t5,0x4000
 beqz $t5,zoom13
 xori $t5,$a3,5
 bnez $t5,edge
 nop
testrect13:
 addiu $t8,$a1,32
 addiu $t4,$a1,64
# Left/right near both original boundaries. Cover at least the visible field.
extent13:
 lhu $t5,0($t8)
 addiu $t5,$t5,-0x6500
 sltiu $t5,$t5,2049
 beqz $t5,edge
 lhu $t5,4($t8)
 sltiu $t5,$t5,0x7a01
 beqz $t5,edge
 lhu $t5,0($t4)
 ori $t6,$zero,0x9300
 subu $t5,$t5,$t6
 sltiu $t5,$t5,2049
 beqz $t5,edge
 lhu $t5,4($t4)
 ori $t6,$zero,0x8440
 sltu $t5,$t5,$t6
 bnez $t5,edge
 xori $t5,$a3,10
 beqz $t5,frame13
 xori $t5,$a3,5
 bnez $t5,keep
 nop
 li $t5,0x43431
 bne $t1,$t5,keep
 lw $t5,40($a1)
 lui $t6,8
 addiu $t6,$t6,0x1980
 beq $t5,$t6,keep
 lui $t6,8
 bne $t5,$t6,fit13
 lhu $t5,16($a1)
 lhu $t6,48($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 xori $t5,$t5,5632
 bnez $t5,tint13
 lhu $t5,52($a1)
 xori $t5,$t5,4096
 beqz $t5,edge
 nop
tint13:
 # An unlit or tinted backplate can be widened. Protect neutral artwork.
 lbu $t5,0($a1)
 lbu $t6,4($a1)
 bne $t5,$t6,keep
 lbu $t6,8($a1)
 bne $t5,$t6,keep
 nop
 beqz $t5,keep
 nop
fit13:
 li $t4,2
 b zoom13
 nop
frame13:
 lw $t5,40($a1)
 li $t6,0x81980
 bne $t5,$t6,keep
 nop
 # A fully inset transparent double-sprite starts an instrument window.
 # Zoom following pieces on that plane together, not individual dial sprites.
 lhu $t5,32($a1)
 sltiu $t5,$t5,0x6c01
 bnez $t5,keep
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x7901
 bnez $t5,keep
 li $t5,0x4000
 sw $zero,40($sp)
 sw $t5,44($sp)
 li $t4,2
zoom13:
 addiu $t8,$a1,36
zoomloop13:
 lhu $t6,0($t8)
 addiu $t6,$t6,-32768
 li $t5,1365
 mult $t5,$t6,$t5
 sra $t5,$t5,12
 addu $t6,$t6,$t5
 addiu $t6,$t6,-32768
 sh $t6,0($t8)
 addiu $t4,$t4,-1
 xori $t5,$a3,10
 beqz $t5,step13
 addiu $t8,$t8,32
 bnez $t4,zoomloop13
 nop
 b keep
 nop
step13:
 bnez $t4,zoomloop13
 addiu $t8,$t8,48
 b keep
 nop
# Sloping color bands in the transition planes. Both ends of their
# equal-color edges must bracket the field. Extend along those edges
# so that the interpolation inside the original image is unchanged.
tilt13:
 # Do not prolong a scene wipe into the following shot.
 lw $t5,24($a1)
 li $t6,0x81c00
 beq $t5,$t6,edge
 nop
 xori $t5,$a3,6
 bnez $t5,edge
 lhu $t5,16($a1)
 lhu $t6,32($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 sltiu $t5,$t5,9600
 bnez $t5,edge
 lhu $t5,64($a1)
 lhu $t6,80($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,65535
 sltiu $t5,$t5,9600
 bnez $t5,edge
 lbu $t5,12($a1)
 bnez $t5,edge
 lbu $t5,60($a1)
 sltiu $t5,$t5,112
 bnez $t5,edge
 addiu $t8,$a1,16
 li $t4,2
extend13:
 lhu $t5,0($t8)
 lhu $t6,16($t8)
 subu $t6,$t5,$t6
 sra $t6,$t6,2
 addu $t5,$t5,$t6
 sh $t5,0($t8)
 lhu $t5,16($t8)
 subu $t5,$t5,$t6
 sh $t5,16($t8)
 lhu $t5,4($t8)
 lhu $t6,20($t8)
 subu $t6,$t5,$t6
 sra $t6,$t6,2
 addu $t5,$t5,$t6
 sh $t5,4($t8)
 lhu $t5,20($t8)
 subu $t5,$t5,$t6
 sh $t5,20($t8)
 addiu $t4,$t4,-1
 bnez $t4,extend13
 addiu $t8,$t8,48
 b normal
 nop

# a1 points at GIF payload. Keep a submission-local state in stack words
# 40 and 44, zeroed at hud_field. Touch only battle PACKED primitives.
edge:
 lui $t5,4
 ori $t5,$t5,0x3431
 beq $t1,$t5,rectangle
 addiu $t6,$a1,80
 dli $t5,0x434343431
 bne $t1,$t5,old
 nop
 lw $t5,40($a1)
 li $t6,0x80000
 bne $t5,$t6,old
 lhu $t5,16($a1)
 # Tall panels crossing the full height, rotated as a pair.
 lhu $t6,112($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xori $t6,$t5,4480
 beqz $t6,slant
 xori $t5,$t5,3712
 bnez $t5,trail
 lhu $t5,20($a1)
 lhu $t6,116($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xori $t5,$t5,4096
 bnez $t5,old
 lhu $t5,36($a1)
 lhu $t6,68($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 sltiu $t5,$t5,6400
 bnez $t5,old
 lhu $t5,32($a1)
 lhu $t6,96($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 sltiu $t5,$t5,5120
 beqz $t5,keep
 nop
 b old
 nop
rectangle:
 sltu $t5,$a0,$t6
 bnez $t5,normal
 lw $t5,40($a1)
 li $t6,0x80000
 bne $t5,$t6,old
 lw $t5,40($sp)
 bltz $t5,old
 lhu $t5,16($a1)
 lhu $t6,48($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xori $t6,$t5,5632
 beqz $t6,lunar
 xori $t6,$t5,4480
 beqz $t6,mask
 xori $t6,$t5,5248
 beqz $t6,veil
 xori $t5,$t5,3968
 bnez $t5,old
 lhu $t5,20($a1)
 lhu $t6,52($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xori $t5,$t5,4096
 bnez $t5,old
 lbu $t5,12($a1)
 xori $t5,$t5,128
 bnez $t5,old
 lhu $t5,32($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,old
 lhu $t5,64($a1)
 ori $t6,$zero,0x9400
 sltu $t5,$t5,$t6
 bnez $t5,old
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,old
 lhu $t5,68($a1)
 ori $t6,$zero,0x8480
 sltu $t5,$t5,$t6
 bnez $t5,old
 li $t5,-1
 sw $t5,40($sp)
 b keep
 nop


trail:
 # Outside-only curved trail segments on the same fast backdrop.
 lw $t6,40($sp)
 bgez $t6,old
 lhu $t5,16($a1)
 lhu $t6,112($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xori $t6,$t5,2176
 beqz $t6,long_trail
 li $t4,512
 xori $t5,$t5,640
 bnez $t5,old
 li $t4,256
long_trail:
 lhu $t5,20($a1)
 lhu $t6,116($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 xor $t5,$t5,$t4
 bnez $t5,old
 addiu $t8,$a1,32
 lhu $t5,0($t8)
 addiu $t5,$t5,-32768
 sra $t4,$t5,31
 addiu $t6,$a1,160
outside:
 lhu $t5,0($t8)
 addiu $t5,$t5,-32768
 xor $t5,$t5,$t4
 slti $t5,$t5,5120
 bnez $t5,old
 addiu $t8,$t8,32
 bne $t8,$t6,outside
 li $t5,80
 xor $t5,$t5,$t4
 subu $t5,$t5,$t4
 b old
 sw $t5,24($sp)

old:
 addiu $t6,$a1,80
 sltu $t5,$a0,$t6
 bnez $t5,normal
 lui $t5,4
 ori $t5,$t5,0x4441
 beq $t1,$t5,plate
 lui $t5,0x44
 ori $t5,$t5,0x1441
 beq $t1,$t5,plate
 lui $t5,4
 ori $t5,$t5,0x3431
 beq $t1,$t5,sprite
 lui $t5,4
 ori $t5,$t5,0x3434
 dsll $t5,$t5,16
 ori $t5,$t5,0x3431
 bne $t1,$t5,normal
 nop
 lw $t5,40($a1)
 li $t6,0x80000
 subu $t5,$t5,$t6
 addiu $t5,$t5,32
 sltiu $t6,$t5,0x120
 bnez $t6,rotated
 addiu $t5,$t5,-0x1ea0
 sltiu $t5,$t5,0x90
 beqz $t5,normal
 # Paired portrait cut: extend wide moving streaks and backdrops, not faces.
 lhu $t5,16($a1)
 lhu $t6,48($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 addiu $t5,$t5,-0x800
 sltiu $t6,$t5,0x300
 beqz $t6,normal
 lhu $t5,32($a1)
 lhu $t6,64($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 addiu $t5,$t5,-0x2800
 bltz $t5,normal
 nop
keep:
 j hud_keep_packed
 nop
plate:
 lw $t5,24($a1)
 li $t6,0x81a40
 beq $t5,$t6,flash
 li $t6,0x80000
 beq $t5,$t6,shade
 nop
 li $t6,0x81df0
 beq $t5,$t6,plate_xy
 addiu $t6,$t6,0x160
 beq $t5,$t6,plate_xy
 addiu $t6,$t6,-0xb0
 beq $t5,$t6,cover
 lhu $t8,16($a1)
 plate_back: # Reverse full-frame flash from +704 to -64. Do not touch actors.
 li $t6,0x80000
 bne $t5,$t6,normal
 xori $t5,$t8,0x9800
 bnez $t5,normal
 lhu $t5,32($a1)
 b common
 xori $t5,$t5,0x6800
cover:
 sltiu $t5,$t8,0x6c01
 beqz $t5,normal
 lh $t5,32($a1)
 b common
 slti $t5,$t5,-27648
plate_xy:
 lhu $t5,16($a1)
 xori $t5,$t5,0x6c00
 bnez $t5,normal
 lhu $t5,32($a1)
 xori $t5,$t5,0x9400
 bnez $t5,normal
 lh $t5,20($a1)
 slti $t5,$t5,-31680
common:
 beqz $t5,keep
 nop
 b normal
 nop
sprite:
 lw $t5,40($a1)
 li $t6,0x81df0
 bne $t5,$t6,other
 li $t6,0x80000
 lhu $t5,32($a1)
 xori $t5,$t5,0x6c00
 bnez $t5,normal
 lhu $t5,64($a1)
 b common
 xori $t5,$t5,0x9400
other:
 beq $t5,$t6,back
 subu $t5,$t5,$t6
 xori $t6,$t5,0x19a0
 beqz $t6,back
 addiu $t5,$t5,-0x1e80
 sltiu $t5,$t5,0x90
 beqz $t5,normal
 lhu $t5,64($a1)
 lhu $t6,32($a1)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 addiu $t5,$t5,-8000
 bltz $t5,normal
 lhu $t5,16($a1)
 lhu $t6,48($a1)
 subu $t5,$t6,$t5
 # Reversed title veil. Other narrow streaks and character parts stay local.
 pabsw $t6,$t5
 addiu $t6,$t6,-1408
 beqz $t6,keep
 addiu $t6,$t6,-2560
 sltiu $t8,$t6,129
 bnez $t8,keep
 addiu $t6,$t6,-3840
 bnez $t6,normal
 slt $t5,$zero,$t5
 sll $t5,$t5,7
 addiu $t5,$t5,-64
 b normal
 sw $t5,24($sp)
back:
 lhu $t5,32($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,normal
 lh $t5,64($a1)
 slti $t5,$t5,-27648
 bnez $t5,normal
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,normal
 lh $t5,68($a1)
 slti $t5,$t5,-30976
 bnez $t5,normal
 lw $t5,40($a1)
 li $t6,0x80000
 beq $t5,$t6,uvcheck
 addiu $t8,$a1,48
 lhu $t5,48($a1)
 lhu $t6,16($a1)
 subu $t5,$t5,$t6
 b common
 xori $t5,$t5,768
rotated:
 addiu $t8,$a1,112
uvcheck:
 lhu $t5,16($a1)
 lhu $t6,0($t8)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 addiu $t5,$t5,-3968
 sltiu $t5,$t5,129
 beqz $t5,normal
 lhu $t5,20($a1)
 lhu $t6,4($t8)
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 addiu $t5,$t5,-3968
 sltiu $t5,$t5,129
 beqz $t5,normal
 xori $t5,$a3,5
 beqz $t5,keep
 addiu $t8,$a1,32
 # Only enlarge rotated quads which bracket the original screen.
 li $t4,4
check:
 lhu $t5,0($t8)
 lhu $t6,4($t8)
 addiu $t5,$t5,-32768
 addiu $t6,$t6,-32768
 sra $t5,$t5,1
 mult $t5,$t5
 madd $t5,$t6,$t6
 lui $t6,0x84
 sltu $t5,$t5,$t6
 bnez $t5,normal
 addiu $t4,$t4,-1
 bnez $t4,check
 addiu $t8,$t8,32
 addiu $t8,$a1,36
 li $t4,4
zoom:
 lhu $t5,0($t8)
 addiu $t6,$t5,-32768
 sra $t6,$t6,2
 addu $t5,$t5,$t6
 sra $t6,$t6,2
 addu $t5,$t5,$t6
 sh $t5,0($t8)
 addiu $t4,$t4,-1
 bnez $t4,zoom
 addiu $t8,$t8,32
 j hud_keep_packed
 nop
normal:
 li $t5,0x44
 bne $t1,$t5,hud_mask_clear
 li $t5,10
 j hud_standard+12
 nop

# Native full-height flash and its sloped fade. Check both opposing edges.
flash:
 li $t6,0x441441
 beq $t1,$t6,gradient
 lhu $t5,16($a1)
 sltiu $t5,$t5,0x6001
 beqz $t5,normal
 lhu $t5,20($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,normal
 lhu $t5,68($a1)
 ori $t6,$zero,0x8700
 sltu $t5,$t5,$t6
 bnez $t5,normal
 lhu $t5,64($a1)
 b rightbound
 nop
gradient:
 addiu $t6,$a1,96
 sltu $t6,$a0,$t6
 bnez $t6,normal
 sltiu $t5,$t5,0x6001
 beqz $t5,normal
 lhu $t5,84($a1)
 ori $t6,$zero,0x8700
 sltu $t5,$t5,$t6
 bnez $t5,normal
 lhu $t5,68($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,normal
 lhu $t5,80($a1)
rightbound:
 ori $t6,$zero,0x9400
 sltu $t5,$t5,$t6
 beqz $t5,keep
 nop
 b normal
 nop
# Clear masks write depth even at alpha zero. Handle sprite and quad tags.
slant:
 lhu $t5,116($a1)
 b clearcheck
 nop
mask:
 lhu $t5,52($a1)
clearcheck:
 xori $t5,$t5,2816
 bnez $t5,old
 lw $t5,12($a1)
 bnez $t5,old
 lhu $t5,32($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,old
 lhu $t5,64($a1)
 ori $t6,$zero,0x93a0
 sltu $t5,$t5,$t6
 bnez $t5,old
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x79a0
 bnez $t5,keep
 nop
 b old
 nop
veil:
 lhu $t5,52($a1)
 xori $t5,$t5,3200
 bnez $t5,old
 lhu $t5,32($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,old
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,old
 lhu $t5,64($a1)
 b rightbound
 nop
# Preserve aspect of 352x256 plate. Expand by 39/32 before normal projection.
lunar:
 lhu $t5,52($a1)
 xori $t5,$t5,4096
 bnez $t5,old
 lhu $t5,32($a1)
 lhu $t6,64($a1)
 addu $t8,$t5,$t6
 addiu $t8,$t8,64
 andi $t8,$t8,0xffff
 sltiu $t8,$t8,129
 beqz $t8,old
 subu $t5,$t6,$t5
 addiu $t5,$t5,-11232
 sltiu $t5,$t5,2450
 beqz $t5,old
 lhu $t5,36($a1)
 sltiu $t5,$t5,0x7901
 beqz $t5,old
 addiu $t8,$a1,32
 li $t4,2
 b enlarge
 nop
shade:
 li $t6,0x441441
 beq $t1,$t6,diagonal
 lw $t5,12($a1)
 sltiu $t5,$t5,128
 bnez $t5,backplate
 ld $t5,0($a1)
 bnez $t5,backplate
 lw $t5,8($a1)
 bnez $t5,backplate
 lhu $t5,16($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,backplate
 lhu $t5,64($a1)
 ori $t6,$zero,0x9400
 sltu $t5,$t5,$t6
 bnez $t5,backplate
 lhu $t5,20($a1)
 lhu $t6,68($a1)
 addu $t8,$t5,$t6
 addiu $t8,$t8,640
 andi $t8,$t8,0xffff
 sltiu $t8,$t8,1281
 beqz $t8,backplate
 subu $t5,$t5,$t6
 pabsw $t5,$t5
 andi $t5,$t5,0xffff
 sltiu $t5,$t5,3584
 beqz $t5,keep
 nop
backplate:
 li $t5,0x80000
 b plate_back
 lhu $t8,16($a1)
enlarge:
 lhu $t5,0($t8)
 addiu $t5,$t5,-32768
 sll $t6,$t5,3
 subu $t6,$t6,$t5
 sra $t6,$t6,5
 addu $t5,$t5,$t6
 addiu $t5,$t5,-32768
 sh $t5,0($t8)
 lhu $t5,4($t8)
 addiu $t5,$t5,-32768
 sll $t6,$t5,3
 subu $t6,$t6,$t5
 sra $t6,$t6,5
 addu $t5,$t5,$t6
 addiu $t5,$t5,-32768
 sh $t5,4($t8)
 addiu $t4,$t4,-1
 bnez $t4,enlarge
 addiu $t8,$t8,32
 b normal
 nop
diagonal:
 # Two opposing ramps over a white field. Expand only the outer row.
 addiu $t5,$a1,96
 sltu $t5,$a0,$t5
 bnez $t5,normal
 lhu $t5,16($a1)
 sltiu $t5,$t5,0x6c01
 beqz $t5,normal
 lhu $t5,32($a1)
 ori $t6,$zero,0x9c00
 sltu $t5,$t5,$t6
 bnez $t5,normal
 lhu $t5,64($a1)
 sltiu $t5,$t5,0x6800
 beqz $t5,normal
 lhu $t5,80($a1)
 ori $t6,$zero,0x9c00
 sltu $t5,$t5,$t6
 bnez $t5,normal
 lw $t5,12($a1)
 lw $t6,60($a1)
 beqz $t5,lower
 sltiu $t5,$t5,128
 bnez $t5,normal
 nop
 bnez $t6,normal
 lw $t5,0($a1)
 sltiu $t5,$t5,128
 bnez $t5,normal
 lhu $t5,20($a1)
 sltiu $t5,$t5,0x7800
 beqz $t5,normal
 addiu $t8,$a1,20
 b expandrow
 li $t6,-512
lower:
 lw $t5,48($a1)
 sltiu $t5,$t5,128
 bnez $t5,normal
 nop
 sltiu $t5,$t6,128
 bnez $t5,normal
 lhu $t5,84($a1)
 ori $t6,$zero,0x8800
 sltu $t5,$t5,$t6
 bnez $t5,normal
 addiu $t8,$a1,68
 li $t6,512
expandrow:
 lhu $t5,0($t8)
 addu $t5,$t5,$t6
 sh $t5,0($t8)
 lhu $t5,16($t8)
 addu $t5,$t5,$t6
 sh $t5,16($t8)
 b keep
 nop


# Each object pass has an independent set of shadow roots.
.globl pass15,project15
pass15:
 lui $t0,0x8d
 sq $zero,-22272($t0)
 sq $zero,-22256($t0)
 andi $s2,$s3,0xff
 j 0x2ff618
 slti $at,$s2,2
project15:
 addiu $sp,$sp,-16
 sd $ra,0($sp)
 jal 0x2f4c20
 nop
 lw $t0,480($s2)
 lhu $t1,0($t0)
 andi $t2,$t1,0xfdff
 xori $t2,$t2,0x8000
 bnez $t2,done14
 lbu $t2,4($t0)
 sltiu $t3,$t2,2
 beqz $t3,done14
 lbu $t3,5($t0)
 sltiu $t4,$t3,4
 beqz $t4,done14
 sll $t3,$t3,1
 or $t2,$t2,$t3
 sll $t2,$t2,2
 lui $t3,0x8d
 addu $t3,$t3,$t2
 andi $t1,$t1,512
 beqz $t1,actor15
 lw $t7,-22272($t3)
 b done14
 sw $s2,-22272($t3)
actor15:
 sw $zero,-22272($t3)
 lh $t0,400($s2)
 sra $t1,$t0,31
 xor $t2,$t0,$t1
 subu $t2,$t2,$t1
 slti $t3,$t2,96
 bnez $t3,done14
 lw $t3,4($s2)
 lwc1 $f0,176($s2)
 lui $t4,0x4500
 mtc1 $t4,$f1
 sub.s $f2,$f0,$f1
 abs.s $f3,$f2
 lwc1 $f6,128($t3)
 mtc1 $t0,$f4
 cvt.s.w $f4,$f4
 mul.s $f4,$f4,$f6
 mul.s $f4,$f4,$f2
 mfc1 $t4,$f4
 blez $t4,done14
 lw $t4,144($t3)
 sll $t4,$t4,1
 beqz $t4,axis15
 nop
 # Rotated foreground: outside the vertical field. Fade smoothly with Y and X.
 lwc1 $f4,180($s2)
 sub.s $f4,$f4,$f1
 abs.s $f4,$f4
 lui $t4,0x4360
 mtc1 $t4,$f5
 sub.s $f4,$f4,$f5
 min.s $f3,$f3,$f4
 b threshold14
 lui $t4,0x4370
axis15:
 # Move the fade inward only on a short, long-distance arrival to centre.
 # Otherwise retain the original 320-column half-width.
 lui $t4,0x43a0
 lh $t5,320($s2)
 bnez $t5,threshold14
 lh $t5,240($s2)
 addiu $t5,$t5,255
 sltiu $t5,$t5,511
 bnez $t5,threshold14
 lhu $t5,496($s2)
 lhu $t6,494($s2)
 subu $t5,$t5,$t6
 addiu $t5,$t5,-1
 sltiu $t5,$t5,32
 beqz $t5,threshold14
 nop
 lui $t4,0x4350
threshold14:
 mtc1 $t4,$f5
 sub.s $f3,$f3,$f5
 mfc1 $t4,$f3
 blez $t4,done14
 lui $t4,0x42d5
 ori $t4,$t4,0x5555
 mtc1 $t4,$f4
 min.s $f3,$f3,$f4
 # Taper close to the camera-only exclusion zone.
 addiu $t2,$t2,-96
 sll $t2,$t2,2
 mtc1 $t2,$f4
 cvt.s.w $f4,$f4
 abs.s $f6,$f6
 mul.s $f4,$f4,$f6
 min.s $f3,$f3,$f4
 mfc1 $t4,$f2
 bgez $t4,apply15
 nop
 neg.s $f3,$f3
apply15:
 add.s $f0,$f0,$f3
 beqz $t7,done14
 swc1 $f0,176($s2)
 lw $t4,4($t7)
 bne $t4,$t3,done14
 lh $t4,402($t7)
 lh $t5,402($s2)
 subu $t4,$t4,$t5
 addiu $t4,$t4,64
 sltiu $t4,$t4,129
 beqz $t4,done14
 lh $t4,400($t7)
 subu $t4,$t4,$t0
 addiu $t4,$t4,192
 sltiu $t4,$t4,385
 beqz $t4,done14
 lw $t4,232($t7)
 lwc1 $f0,176($t7)
 add.s $f0,$f0,$f3
 beqz $t4,done14
 swc1 $f0,176($t7)
 lw $t5,4($t4)
 bne $t5,$t7,done14
 nop
 lwc1 $f0,176($t4)
 add.s $f0,$f0,$f3
 swc1 $f0,176($t4)
done14:
 ld $ra,0($sp)
 jr $ra
 addiu $sp,$sp,16
.globl signed15
signed15:
 # Preserve the packed 32-bit background X until after aspect scaling.
 bnez $t2,half15
 lhu $t5,0($a1)
 lw $t6,8($a1)
 lui $t8,0x8
 addiu $t8,$t8,-8000
 bne $t6,$t8,half15
 nop
 lw $t5,0($a1)
 # Prevent a second wrap when a distant tile remains outside GS range
 # after 3/4 projection. Keep 512 units of margin in either direction.
 li $t6,-8192
 pmaxw $t5,$t5,$t6
 lui $t6,1
 ori $t6,$t6,8192
 pminw $t5,$t5,$t6
half15:
 lw $t8,28($sp)
 j 0x8c9764
 li $t6,2

.globl panel14
panel14:
 addiu $sp,$sp,-16
 sd $ra,0($sp)
 jal 0x2f4810
 nop
 lw $t0,480($s2)
 lhu $t1,0($t0)
 xori $t1,$t1,0x200
 bnez $t1,done14
 lhu $t1,2($t0)
 addiu $t1,$t1,-1
 bnez $t1,done14
 lw $t1,8($t0)
 xori $t1,$t1,0xfdf
 bnez $t1,done14
 # First child: type 2, translucent instrument window, centered 280x176.
 lbu $t1,57($t0)
 xori $t1,$t1,2
 bnez $t1,done14
 lw $t1,92($t0)
 lui $t2,0xb0
 ori $t2,$t2,280
 bne $t1,$t2,done14
 lbu $t0,430($s2)
 andi $t0,$t0,64
 beqz $t0,done14
 lw $t0,404($s2)
 xori $t0,$t0,408
 bnez $t0,done14
 lh $t0,400($s2)
 bnez $t0,done14
 lw $t0,408($s2)
 lui $t1,0x4580
 bne $t0,$t1,done14
 lw $t0,412($s2)
 bne $t0,$t1,done14
 lui $t0,0x3faa
 ori $t0,$t0,0xaaab
 sw $t0,96($s2)
 b done14
 sw $t0,100($s2)
