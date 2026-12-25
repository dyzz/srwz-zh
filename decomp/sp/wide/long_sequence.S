# Animation sequences of more than 255 tracks. Data that bake_wide_pieces.py
# wrote needs these in 4:3 as in 16:9; the disc's own data plays as before.
#
# The game shifts the top two bits of a track offset out. They hold what does
# not fit a byte: in the first track's offset the hundreds of 256 of the track
# count, in any other's those of its parent's number.
.set noreorder
.set noat
.text

# In place of bind_node_keys (SP 0x2FFCA0): a0 = node, a1 = sequence, a2 =
# track. bind_view_keys (SP 0x2F2CB0) joins at the label with a0 = its keys
# and v0 = 0.
.globl long_bind, long_bind_view
long_bind:
 sll $v0,$a2,2
 addu $v0,$v0,$a1
 lw $v0,4($v0)
 sw $zero,232($a0)
 sd $zero,224($a0)
 addiu $a0,$a0,240
long_bind_view:
 lw $v1,4($a1)
 lbu $t0,0($a1)
 srl $v1,$v1,30
 sll $v1,$v1,8
 or $v1,$v1,$t0
 addu $v0,$v0,$v1
 sll $v0,$v0,2
 addu $a1,$v0,$a1
 j 0x2F2FE0            # bind_keys
 addiu $a1,$a1,8

# build_children's reserve_tags (SP 0x2FEEFC). s3 = part, s7 = the count's low
# byte, which the caller goes on to use.
.globl long_count
long_count:
 lw $v0,264($s3)
 lw $v0,4($v0)
 srl $v0,$v0,30
 sll $v0,$v0,8
 or $s7,$s7,$v0
 j 0x2E8D20            # reserve_tags
 move $a1,$s7

# build_children's bin_at for the parent (SP 0x2FF040). s1 = track.
.globl long_parent
long_parent:
 lw $v0,264($s3)
 sll $v1,$s1,2
 addu $v0,$v0,$v1
 lw $v0,4($v0)
 srl $v0,$v0,30
 sll $v0,$v0,8
 j 0x2E8EB0            # bin_at
 or $a1,$a1,$v0
