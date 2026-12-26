.set noreorder
.set noat
.text
# V22, on top of V16 and V21. Both entries only act on an ordinary single
# view in 16:9 with a rotated camera. Anything else runs the old path.

# measure_view (002F23B0), case 0: choose the corner table. Upright cameras get
# the same top and bottom from either table, and v4 replaces both X limits.
view22:
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 bnez $t0,wide22
 lui $v1,0x48
 j 0x2f2448
 addiu $v1,$v1,30928
wide22:
 lui $v1,%hi(corners22)
 j 0x2f2448
 addiu $v1,$v1,%lo(corners22)

# emit_mesh (002FBBA0), before the first tile of each row. A row repeats with
# its own width, so start it whole tiles earlier and move the scroll phase by
# the same amount. Every old tile keeps its place, size and UV.
row22:
 lui $t0,0x82
 lw $t0,-0x25b0($t0)
 beqz $t0,ROW21
 lw $t0,804($sp)
 lw $t1,784($sp)
 or $t0,$t0,$t1
 sll $t0,$t0,1
 beqz $t0,ROW21
 lw $t1,764($sp)
 lw $t1,32($t1)
 lbu $t0,560($t1)          # LayerInfo.reset, 0 = single view
 bnez $t0,ROW21
 lh $t2,540($t1)
 lh $t3,542($t1)
 lw $t0,0($fp)
 lbu $t4,22($t0)           # tile width
 lbu $t5,24($t0)           # columns
 beqz $t4,ROW21
 lh $t6,624($sp)           # map x
 subu $t2,$t6,$t2
 blez $t2,ROW21
 mult $t5,$t5,$t4          # period
 addu $t2,$t2,$t4
 addiu $t2,$t2,-1
 divu $zero,$t2,$t4
 mflo $t7                  # whole tiles missing on the left
 nop
 nop
 mult $t2,$t7,$t4
 addu $t6,$t6,$t5
 xori $t0,$t5,960
 bnez $t0,1f
 subu $t0,$t6,$t3          # spare width on the right
 li $t0,544                # v4 already continues this row to 544
 subu $t0,$t0,$t3
1:
 slt $t0,$t0,$t2
 bnez $t0,ROW21
 nop
 subu $v1,$v1,$t2
 slti $t0,$v1,-32768
 beqz $t0,2f
 nop
 addu $v1,$v1,$t5
2:
 mtc1 $t7,$f0
 lwc1 $f1,800($sp)
 cvt.s.w $f0,$f0
 lwc1 $f2,804($sp)
 mul.s $f1,$f1,$f0
 mul.s $f2,$f2,$f0
 lwc1 $f0,832($sp)
 lwc1 $f3,836($sp)
 sub.s $f0,$f0,$f1
 sub.s $f3,$f3,$f2
 swc1 $f0,832($sp)
 swc1 $f3,836($sp)
 lwc1 $f0,864($sp)
 lwc1 $f3,868($sp)
 sub.s $f0,$f0,$f1
 sub.s $f3,$f3,$f2
 swc1 $f0,864($sp)
 swc1 $f3,868($sp)
 j 0x2fc1a8
 sh $v1,496($sp)

# 320 output columns to each side of the centre are 640/3 scene units.
.balign 16
corners22:
 .float -213.333328, -112, 0, 1
 .float 213.333328, -112, 0, 1
 .float -213.333328, 112, 0, 1
 .float 213.333328, 112, 0, 1
.balign 16
