# Entry stubs for the call sites whose C prototypes need a register the
# original call did not pass. Assembled with the MWCC objects.
.set noreorder
.set noat
.text
# battle_tick 0x30EC30, per layer. a0 = renderer, s2 = the SceneLayer.
# battle_code.py's hooks turn the 16:9 jump of hud.S's battle_layer to
# submit_bins into one to here; its 4:3 jump stays.
.globl wide_layer_entry
wide_layer_entry:
 j submit_wide
 move $a1,$s2
# battle_tick 0x30EFBC, the last pass: no layer.
.globl wide_final_entry
wide_final_entry:
 j submit_wide
 move $a1,$zero
# tick_child, types 128 and 129, 0x300C04: the last 16 bytes of its copy of the
# pose to actor->scripted, the lq in the call's delay slot. s0 = the Actor,
# s1 = the Pass, s2 = the AnimNode.
.globl wide_mounted_entry
wide_mounted_entry:
 sq $v0,656($s0)
 move $a0,$s2
 j push_mounted
 move $a1,$s1
