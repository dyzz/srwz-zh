.ifdef EXTERNAL_HUD
.section .wide_hud,"awx",@progbits
.endif
# display_output consumes this marker every field, including on the way
# back to the map. Keep the normal HUD transform for actors and dialogue.
battle_layer:
.ifndef PNACH
        lw      $t0,wide_enabled
        beqz    $t0,battle_native
.endif
        li      $t0,4
        lui     $t1,%hi(map_drawn)
        j       BATTLE_DRAW
        sw      $t0,%lo(map_drawn)($t1)
.ifndef PNACH
battle_native:
        j       BATTLE_DRAW
        nop

# The displaced slt in the jump delay slot only clobbers a3. Recompute it
# from the original bounds in classic mode, or the panning bounds in wide.
battle_cull:
        lw      $a3,wide_enabled
        beqz    $a3,battle_classic
        slti    $a3,$t0,-544
        bnez    $a3,battle_skip
        li      $a3,544
        j       BATTLE_CULL+20
        nop
battle_skip:
        j       BATTLE_CULL+0xaa8
        nop
battle_classic:
        lh      $a3,540($t1)
        j       BATTLE_CULL+8
        slt     $a3,$t0,$a3
.endif
# Panning can exhaust a 960-unit wrapping row at x=480. Let the last
# tile finish, then wrap normally up to x=544. t2 stays the UV period.
battle_row:
.ifndef PNACH
        lw      $at,wide_enabled
        beqz    $at,battle_row_done
.endif
        xori    $at,$a0,960
        bnez    $at,battle_row_done
        li      $at,544
        sw      $at,272($sp)
        li      $a0,1120
battle_row_done:
        j       BATTLE_CULL-0x110
        lbu     $a3,22($a3)
# The native UI submits one contiguous GIF stream after the field's world pass.
# Keep world matrices and texture coordinates intact. Map UI vertices and
# horizontal clip intervals to the same centered 4:3 layout.
# Record the native composite draw span, including clipped children and text.
right_menu:
        addiu   $sp,$sp,-16
        sd      $ra,0($sp)
        lui     $v1,%hi(menu_start)
        jalr    $t9
        sw      $a1,%lo(menu_start)($v1)
        lui     $v1,%hi(menu_start)
        lw      $t0,%lo(menu_start)($v1)
        subu    $t0,$v0,$t0
        sw      $t0,%lo(menu_size)($v1)
        ld      $ra,0($sp)
        jr      $ra
        addiu   $sp,$sp,16
        .align 3                       # both words share one adjusted high half
menu_start: .word 0
menu_size: .word 0
.ifdef EFFECT_LOADING
field_wide: .word 0                     # last submitted field: 0 side panels, 1 none, 2 flash or effect
.endif
# The SELECT help layer is a second pass that rebuilds the UI chain after the
# field's main submission (state 2). Center it like the page beneath it. State 1
# redraws a captured full-screen frame, which is already composited.
help_submit:
        lw      $t0,HELP_STATE
        li      $t1,1
        bne     $t0,$t1,hud_submit
        nop
        j       HUD_SUBMIT
        nop
hud_submit:
.ifdef CAPTION_QUAD
        # The late event subtitle pass reads a separate animation quad after
        # HUD submission. Scale its destination only; keep the atlas UVs intact.
        # Vertices are integral, so a 381-pixel span is centered to half a pixel.
.ifndef PNACH
        lw      $t0,wide_enabled
        li      $t1,-254
        beqz    $t0,caption_edges
        li      $t2,254
.endif
        li      $t1,-190
        li      $t2,191
caption_edges:
        la      $t0,CAPTION_QUAD
        sh      $t1,4($t0)
        sh      $t2,8($t0)
        sh      $t2,12($t0)
        sh      $t1,16($t0)
.endif
.ifndef PNACH
        lw      $t0,map_drawn
        bnez    $t0,hud_field
        lui     $t0,%hi(wide_enabled)
        lw      $t0,%lo(wide_enabled)($t0)
        bnez    $t0,hud_field
        lui     $t0,%hi(menu_size)
        j       HUD_SUBMIT
        sw      $zero,%lo(menu_size)($t0)
.endif
hud_field:
        # First finalize the last REF. Uploads can split a single menu into
        # several REF chunks well before the world has drawn for this field.
        addiu   $sp,$sp,-48
        sw      $zero,32($sp)           # DX split portrait active
        sw      $zero,28($sp)             # quick battle: 1 = backdrop, 2 = weapon bar
        sw      $zero,16($sp)           # textured scene geometry seen
.ifdef EFFECT_LOADING
        sw      $zero,40($sp)           # opaque colored fill over the whole field
.endif
        li      $t0,128
        sw      $t0,20($sp)             # native full-screen fade multiplier
        sd      $ra,0($sp)
        jal     HUD_SUBMIT
        sd      $a0,8($sp)
.ifdef EFFECT_LOADING
        jal     gallery_field
        nop
.endif
        li      $v1,HUD_CHAIN
        lw      $v0,8($v1)               # first DMA tag
        lw      $v1,0($v1)               # one past last REF
        # No calls while scanning the REF chain. The caller's return address
        # is saved on the stack. ra = 0 for fixed UI, 1 for map, -1 for
        # a fixed cut-in over a map, 2 for the Mazinger light pass.
        # hud_finish draws rails only for non-positive values.
        lw      $ra,map_drawn
        lui     $t0,%hi(menu_size)
        beqzl   $ra,hud_scan
        sw      $zero,%lo(menu_size)($t0)
hud_scan:
        li      $t9,HUD_ARENA
hud_chunk:
        beq     $v0,$v1,hud_finish
        sw      $zero,36($sp)           # Getter streaks are local to one REF
        lw      $t0,0($v0)
        lw      $a1,4($v0)
        addiu   $v0,$v0,16
        srl     $t1,$t0,28
        li      $t2,3
        bne     $t1,$t2,hud_chunk
        andi    $t0,$t0,0xffff
        sltu    $t1,$a1,$t9
        bnez    $t1,hud_chunk
        sll     $t0,$t0,4
        lui     $t2,0x3000              # same uncached alias as the UI producer
        or      $a1,$a1,$t2
        addu    $a0,$a1,$t0
        lw      $t1,8($sp)
        sltu    $t1,$t1,$a0
        bnez    $t1,hud_chunk           # texture payloads live outside this arena
        nop
        subu    $t9,$a0,$t2             # consume each generated byte at most once
hud_tag:
        sltu    $t0,$a1,$a0
        beqz    $t0,hud_chunk
        lui     $t5,%hi(menu_start)
        lw      $t6,%lo(menu_size)($t5)
        lw      $t5,%lo(menu_start)($t5)
        subu    $t5,$a1,$t5
        sltu    $t6,$t5,$t6             # unsigned range also rejects tags before start
        subu    $t6,$zero,$t6
        andi    $t6,$t6,80              # native right gutter
        sw      $t6,24($sp)
        ld      $t0,0($a1)
        ld      $t1,8($a1)
        andi    $a2,$t0,0x7fff          # NLOOP
        dsrl    $t2,$t0,58
        andi    $t2,$t2,3               # FLG
        addiu   $a1,$a1,16
        beqz    $a2,hud_tag
        dsrl    $a3,$t0,60              # NREG (zero encodes sixteen)
        # Quick battle starts its grid with a four-vertex gradient across
        # (0,0)-(640,16), immediately followed by the middle black strip.
        # Keep its layered background at field width. Unit sprites, hit effects
        # and glyphs are submitted afterwards and retain the normal UI scale.
        li      $t5,0x41
        bne     $t1,$t5,hud_quick_state
        li      $t5,4
        bne     $a2,$t5,hud_quick_state
        addiu   $t5,$a1,224
        sltu    $t6,$a0,$t5
        bnez    $t6,hud_quick_state
        li      $t6,0x7900
        ld      $t5,16($a1)
        dsll32  $t6,$t6,0
        ori     $t6,$t6,0x6c00
        bne     $t5,$t6,hud_quick_state
        ld      $t5,112($a1)
        dli     $t6,0x7a0000009400
        bne     $t5,$t6,hud_quick_state
        daddiu  $t8,$t6,-10240         # same Y, left edge of middle strip
        ld      $t5,136($a1)
        li      $t6,0x44441
        bne     $t5,$t6,hud_quick_state
        li      $t5,1
        # Extend the opaque middle of the three-band matte beneath both
        # gradients. In 4:3 their transparent ends reveal the map at top/bottom.
        ld      $t6,160($a1)
        bne     $t6,$t8,hud_quick_state
        ld      $t6,208($a1)
        dli     $t8,0x848000009400
        bne     $t6,$t8,hud_quick_state
        li      $t6,0x7900
        sh      $t6,164($a1)
        sh      $t6,180($a1)
        li      $t6,0x8700
        sh      $t6,196($a1)
        sh      $t6,212($a1)
        sw      $t5,28($sp)
hud_quick_state:
        lw      $t5,28($sp)
        xori    $t5,$t5,1
        bnez    $t5,hud_quick_bar
        lui     $t6,0x4141
        ori     $t6,$t6,0x4141
        # Last backdrop color strip spans y=184..200. The world-quad path
        # already preserves this strip, so resume normal UI processing here.
        bne     $t1,$t6,hud_quick_background
        li      $t6,0x8580
        lhu     $t5,20($a1)
        bne     $t5,$t6,hud_quick_background
        li      $t6,0x8480
        lhu     $t5,52($a1)
        beql    $t5,$t6,hud_color_quad
        sw      $zero,28($sp)
hud_quick_background:
hud_keep_packed:
        # The backdrop uses packed GIF tags. Advance over the tag without
        # transforming its native vertices or scissor.
        bnez    $t2,hud_format
        multu   $a2,$a3
hud_skip_packed:
        mflo    $a2
hud_image:
        sll     $a2,$a2,4
        b       hud_tag
        addu    $a1,$a1,$a2
hud_quick_bar:
        li      $t5,0x4141
        bne     $t1,$t5,hud_quick_icon
        li      $t5,12
        bne     $a2,$t5,hud_quick_icon
        li      $t6,0x8480
        ld      $t5,16($a1)
        dsll32  $t6,$t6,0
        ori     $t6,$t6,0x9540          # weapon ribbon outer corner (660,184)
        li      $t8,2
        beql    $t5,$t6,hud_quick_icon
        sw      $t8,28($sp)
hud_quick_icon:
        lw      $t5,28($sp)
        xori    $t5,$t5,2
        bnez    $t5,hud_standard
        lui     $t6,0x43
        ori     $t6,$t6,0x4318
        bne     $t1,$t6,hud_standard
        lui     $t6,%hi(quick_label_offset)
        # Anchor the left edge of the weapon icon at its native fractional
        # screen position. Its label follows with the same pixel spacing.
        lhu     $t5,48($a1)
        addiu   $t5,$t5,-32768
        sra     $t5,$t5,6
        sw      $t5,%lo(quick_label_offset)($t6)
hud_standard:
        # Ten adjacent full-height sprites implement the tactical screen fade.
        # Preserve their entire width, including the newly visible map edges.
        li      $t5,0x44
        bne     $t1,$t5,hud_mask_clear
        li      $t5,10
        bne     $a2,$t5,hud_test_scene
        li      $t5,1
        bne     $t2,$t5,hud_test_scene
        lwu     $t5,0($a1)
        li      $t6,0x79006c00
        bne     $t5,$t6,hud_test_scene
        lw      $t5,-24($a1)           # preceding REGLIST PRIM/RGBAQ
        sll     $t6,$t5,8
        # Advance the ten-sprite fill before sharing the black-quad fade.
        bnez    $t6,hud_tag
        addiu   $a1,$a1,160
        b       hud_store_fade
        srl     $t5,$t5,24
hud_mask_clear:
        # Map effects clear destination alpha in ten transparent 64-pixel sprites.
        # A centered clear leaves stale alpha in both widescreen margins, where
        # later overscanned portrait and sky layers then become visible.
        li      $t5,0x441               # packed RGBAQ, XYZF2, XYZF2
        bne     $t1,$t5,hud_test_scene
        dsrl    $t5,$t0,46
        li      $t6,0xc08d              # NREG=3, PACKED, PRE, sprite
        bne     $t5,$t6,hud_test_scene
        li      $t5,10
        bne     $a2,$t5,hud_test_scene
        ld      $t5,0($a1)             # transparent black
        ld      $t6,8($a1)
        or      $t5,$t5,$t6
        bnez    $t5,hud_test_scene
        ld      $t5,16($a1)
        dli     $t6,0x790000006c00      # native upper left and lower right
        bne     $t5,$t6,hud_test_scene
        ld      $t5,464($a1)
        dli     $t6,0x870000009400
        beql    $t5,$t6,hud_tag
        addiu   $a1,$a1,480
hud_test_scene:
.ifdef EFFECT_LOADING
        lw      $t5,gallery_playing
        beqz    $t5,hud_event_tiles
        nop
        j       gallery_quad
        nop
hud_event_tiles:
.endif
        # Impulse launch (273) parks the portrait outside the native viewport.
        # Its black destination-alpha mask uses a 38x40 tile. Clip the mask
        # before centering so the artwork behind it cannot leak into the gutter.
        dli     $t5,0x431431431431
        bne     $t1,$t5,hud_scene_geometry
        addiu   $t5,$a1,192
        sltu    $t5,$a0,$t5
        bnez    $t5,hud_scene_geometry
        li      $t5,1
        bne     $a2,$t5,hud_scene_geometry
        dsrl    $t5,$t0,46
        li      $t6,0x302b9             # packed PRE triangle strip, 12 registers
        bne     $t5,$t6,hud_scene_geometry
        xori    $t7,$ra,2
        bnez    $t7,hud_event_y
        lhu     $t7,160($a1)
        xori    $t7,$t7,0x1000          # 269: follow-up rotating light layers
        beqz    $t7,hud_field_tile
hud_event_y:
        lhu     $t5,36($a1)
        lhu     $t6,180($a1)
        subu    $t6,$t6,$t5
        # SEED / OVER SKILL line and glint. In field coordinates the
        # two eight-pixel strips start at y=43 and y=83 respectively.
        xori    $t7,$t6,128
        beqz    $t7,hud_gold
hud_dx_bands:
        # Scrolling foreground streaks follow the units. Only the paired
        # atlas corners (U=256/512, V=160..224) in this sweep go full width.
        lw      $t7,36($sp)
        beqz    $t7,hud_event_start
        lwu     $t7,20($a1)
        li      $t8,0xa00
        bne     $t7,$t8,hud_event_start
        lwu     $t8,16($a1)
        xori    $t3,$t8,0x1000
        beqz    $t3,hud_streak_end
        xori    $t3,$t8,0x2000
        bnez    $t3,hud_event_start
hud_streak_end:
        ld      $t3,160($a1)
        xori    $t8,$t8,0x3000
        dli     $t4,0xe0000000000
        or      $t8,$t8,$t4
        beql    $t8,$t3,hud_tag
        addiu   $a1,$a1,192
hud_event_start:
        # Event backgrounds share a stencil followed by 352-byte tiles.
        # Stay inside this REF and require the complete group before skipping.
        li      $t8,0x500
        beq     $t7,$t8,hud_getter
        li      $t8,0xd80
        bne     $t7,$t8,hud_dx_width
        addiu   $t4,$a1,8*352
        # God Sigma (266): two columns of three clouds and two lights.
        addiu   $t7,$t4,192
        sltu    $t7,$a0,$t7
        bnez    $t7,hud_dx_width
        li      $t3,6
        lhu     $t7,352+32($a1)
        lhu     $t8,4*352+80($a1)
        bne     $t7,$t8,hud_dx_width
        xori    $t7,$t7,0x8000
        bnez    $t7,hud_dx_width
        ld      $t7,16($t4)
        dli     $t8,0x48000001580
        bne     $t7,$t8,hud_dx_width
        lhu     $t7,7*352+16($a1)
        b       hud_event_group
        xori    $t7,$t7,0x1780
hud_getter:
        # Getter Dragon (267): rotating sweep and two mirrored speed lines.
        # The stencil zooms out. Leave the units after the pair at UI scale.
        addiu   $t4,$a1,3*352
        addiu   $t7,$t4,192
        sltu    $t7,$a0,$t7
        bnez    $t7,hud_dx_width
        lwu     $t7,16($a1)
        xori    $t7,$t7,0x1600
        bnez    $t7,hud_dx_width
        lhu     $t3,32($a1)
        lhu     $t7,2*352+80($a1)
        lhu     $t8,32($t4)
        bne     $t7,$t8,hud_dx_width
        xori    $t7,$t7,0x8000
        bnez    $t7,hud_dx_width
        addiu   $t3,$t3,-0x6b00         # inset from native half-width 336
        sltiu   $t7,$t3,1536            # at 240 px return to normal UI scale
        beqz    $t7,hud_dx_width
        ld      $t7,2*352+16($a1)
        xori    $t7,$t7,0xa00
        bnez    $t7,hud_dx_width
        ld      $t7,160($t4)
        dli     $t8,0x40000000a00
        xor     $t7,$t7,$t8
        move    $t3,$zero
hud_event_group:
        bnez    $t7,hud_dx_width
        addiu   $t7,$a1,352
        beqz    $ra,hud_dx_width
hud_event_tile:
        ld      $t8,-160($t7)
        dli     $t5,0x1000000000000008
        bne     $t8,$t5,hud_dx_width
        lhu     $t5,36($a1)
        ld      $t8,-152($t7)
        xori    $t8,$t8,14
        bnez    $t8,hud_dx_width
        ld      $t8,-16($t7)
        bne     $t8,$t0,hud_dx_width
        ld      $t8,-8($t7)
        bne     $t8,$t1,hud_dx_width
        addiu   $t3,$t3,-1
        bltz    $t3,hud_event_next
        ld      $t8,16($t7)
        bnez    $t8,hud_dx_width
        ld      $t8,160($t7)
        dli     $t5,0x200000001000
        bne     $t8,$t5,hud_dx_width
        lhu     $t5,36($a1)
hud_event_next:
        bne     $t7,$t4,hud_event_tile
        addiu   $t7,$t7,352
        # Getter ends at -3, Sigma at -2. Interpolate the shrinking
        # window from +/-336 to +/-180 (13/8 times the original inset).
        addiu   $t3,$t3,3
        bnez    $t3,hud_event_done
        lhu     $t7,32($a1)
        sw      $a2,36($sp)
        addiu   $t8,$t7,-0x6b00
        sll     $t3,$t8,2
        addu    $t8,$t8,$t3
        srl     $t8,$t8,3
        addu    $t7,$t7,$t8
        sh      $t7,32($a1)
        sh      $t7,128($a1)
        subu    $t7,$zero,$t7
        sh      $t7,80($a1)
        sh      $t7,176($a1)
hud_event_done:
        b       hud_tag
        addiu   $a1,$t4,192
hud_dx_width:
        # Twin Satellite Cannon. Match only the background tiles, not
        # the independently animated portrait or the 672x104 eye art.
        # Y and tile UVs alone can also describe a local panel. Only
        # field-width strips may bypass scaling or arm the side sprites.
        lhu     $t7,80($a1)
        lhu     $t8,32($a1)
        subu    $t7,$t7,$t8
        slti    $t7,$t7,10240          # 640 pixels in GS subpixels
        bnez    $t7,hud_portrait
        li      $t7,1152               # 72px high, y=-101 or +29
        bne     $t6,$t7,hud_dx_middle
        addiu   $t7,$t5,-0x79b0
        beqz    $t7,hud_dx_outer
        addiu   $t7,$t7,-2080
        bnez    $t7,hud_portrait
hud_dx_outer:
        ld      $t7,16($a1)
        dli     $t8,0xa8000000200
        beql    $t7,$t8,hud_field_tile
        sw      $a2,32($sp)
        b       hud_portrait
        nop
hud_odd_cover:
        # The event renderer rounds odd widths to an extra pixel on
        # the left. Match only these field-wide rectangles and atlas U.
        bnez    $t3,hud_portrait
        sltiu   $t8,$t6,0x7900        # top must reach above visible field
        beqz    $t8,hud_portrait
        lhu     $t7,16($a1)
        xori    $t8,$t5,0x6b30         # 246: -333..332, blue wipe and fade
        bnez    $t8,hud_daitarn
        xori    $t8,$t7,0xa00
        beqz    $t8,hud_field_tile
hud_daitarn:
        xori    $t8,$t5,0x6ac0         # 282 and 239: -340..339
        bnez    $t8,hud_mazinger
        xori    $t8,$t7,0x200
        beqz    $t8,hud_fixed_cut      # Daitarn's framed portrait
        xori    $t8,$t7,0x1a00
        beqz    $t8,hud_field_tile     # BIG-O flash
hud_mazinger:
        xori    $t8,$t7,0x1500         # 269: expanding gold flash
        beqzl   $t8,hud_field_tile
        sll     $ra,$ra,1                # map 1 -> 2 for this submission
        b       hud_portrait
        nop
hud_dx_middle:
        # Great Mazinger (268): the top 640x120 panel and the next
        # shoulder tile belong to a fixed three-way portrait. Keep the
        # map transform on, but finish this field with the normal rails.
        xori    $t7,$t6,0x780
        bnez    $t7,hud_dx_center
        addiu   $t7,$a1,352+192
        sltu    $t7,$a0,$t7
        bnez    $t7,hud_scene_cover
        xori    $t7,$t8,0x6c00         # x=-320 from hud_dx_width
        bnez    $t7,hud_scene_cover
        xori    $t7,$t5,0x7880          # y=-120, height already 120
        bnez    $t7,hud_scene_cover
        lhu     $t7,176($a1)
        xori    $t7,$t7,0x9400
        bnez    $t7,hud_scene_cover
        ld      $t7,160($a1)
        dli     $t8,0x78000001400
        bne     $t7,$t8,hud_scene_cover
        ld      $t7,352+160($a1)
        dli     $t8,0x150000000780
        bne     $t7,$t8,hud_scene_cover
hud_fixed_cut:
        andi    $t7,$ra,1
        b       hud_scene_geometry
        subu    $ra,$zero,$t7          # map 1 -> -1 (fixed rails), 0 stays 0
hud_dx_center:
        xori    $t7,$t6,1696           # 106px high, centered
        bnez    $t7,hud_scene_cover
        xori    $t7,$t5,0x7cb0
        bnez    $t7,hud_portrait
        ld      $t7,16($a1)
        dli     $t8,0xa8000000230
        beq     $t7,$t8,hud_field_tile
        li      $t8,0xc80               # fading matte after the eye flash
        dsll32  $t8,$t8,0
        ori     $t8,$t8,0x1900
        beq     $t7,$t8,hud_field_tile
hud_scene_cover:
.ifdef SP_EFFECTS
        # SP 260/302 share atlas origins with local art. Check both UV
        # endpoints and geometry before bypassing the HUD transform.
        # hud_dx_width already required a top edge >= 640 px.
        ld      $t7,16($a1)
        ld      $t8,160($a1)
        dli     $t3,0x1b0000000000   # 302 sky (0,432)..(64,496)
        beq     $t7,$t3,hud_sp_sky
        nop
        # Everything except the sky must be an axis-aligned rectangle.
        lhu     $t5,32($a1)
        lhu     $t3,128($a1)
        bne     $t3,$t5,hud_sp_done
        lhu     $t3,36($a1)
        lhu     $t6,84($a1)
        bne     $t3,$t6,hud_sp_done
        lhu     $t3,132($a1)
        lhu     $t6,180($a1)
        bne     $t3,$t6,hud_sp_done
        lhu     $t3,80($a1)
        lhu     $t6,176($a1)
        bne     $t3,$t6,hud_sp_done
        addu    $t3,$t5,$t6
        lhu     $t6,36($a1)
        xori    $t5,$t5,0x6800
        bnez    $t5,hud_sp_burst
        lui     $t5,1
        bne     $t3,$t5,hud_sp_done   # -384..384
        nop
        dli     $t3,0x0e0000000000
        bne     $t7,$t3,hud_sp_scroll
        nop
        dli     $t3,0x120000000400   # 302 tint, centered 768x384
        bne     $t8,$t3,hud_sp_done
        xori    $t6,$t6,0x7400
        bnez    $t6,hud_sp_done
        lhu     $t3,180($a1)
        xori    $t3,$t3,0x8c00
        beqz    $t3,hud_field_tile
        nop
        b       hud_sp_done
        nop
hud_sp_scroll:
        dli     $t3,0x180000001b00   # 260 scrolling tint, 512..768 tall
        bne     $t7,$t3,hud_sp_done
        nop
        dli     $t3,0x200000001f00
        bne     $t8,$t3,hud_sp_done
        lhu     $t3,180($a1)
        subu    $t3,$t3,$t6
        addiu   $t3,$t3,-8192
        sltiu   $t3,$t3,4097
        bnez    $t3,hud_field_tile
        nop
        b       hud_sp_done
        nop
hud_sp_burst:
        # Odd widths round left by one pixel. All four frames center on Y=0.
        xori    $t3,$t3,0xfff0
        bnez    $t3,hud_sp_done
        lhu     $t3,180($a1)
        addu    $t3,$t3,$t6
        bne     $t3,$t5,hud_sp_done
        lhu     $t3,32($a1)
        dli     $t5,0x060000000000
        bne     $t7,$t5,hud_sp_tall
        sltiu   $t3,$t3,0x68c0       # short frame up to 743 px
        bnez    $t3,hud_sp_done
        addiu   $t6,$t6,-0x7cf0      # 92..98 high
        sltiu   $t6,$t6,49
        beqz    $t6,hud_sp_done
        nop
        dli     $t5,0x098000001000
        beq     $t8,$t5,hud_field_tile
        nop
        b       hud_sp_done
        nop
hud_sp_tall:
        lhu     $t3,32($a1)
        sltiu   $t3,$t3,0x6a60       # up to 691 px
        bnez    $t3,hud_sp_done
        addiu   $t6,$t6,-0x77b0      # 250..266 high
        sltiu   $t6,$t6,129
        beqz    $t6,hud_sp_done
        nop
        dli     $t5,0x060000002000
        bne     $t7,$t5,hud_sp_second
        nop
        dli     $t5,0x0f8000001000
        b       hud_sp_end_uv
        nop
hud_sp_second:
        dli     $t5,0x098000001000
        bne     $t7,$t5,hud_sp_third
        nop
        dli     $t5,0x130000000000
        b       hud_sp_end_uv
        nop
hud_sp_third:
        dli     $t5,0x0f8000001000
        bne     $t7,$t5,hud_sp_done
        nop
        dli     $t5,0x190000002000
hud_sp_end_uv:
        beq     $t8,$t5,hud_field_tile
        nop
        b       hud_sp_done
        nop
hud_sp_sky:
        dli     $t3,0x1f0000000400
        bne     $t8,$t3,hud_sp_done
        lhu     $t3,32($a1)
        xori    $t3,$t3,0x5450       # X = -699, 187, -188, 699
        bnez    $t3,hud_sp_done
        lhu     $t3,80($a1)
        xori    $t3,$t3,0x8bb0
        bnez    $t3,hud_sp_done
        lhu     $t3,128($a1)
        xori    $t3,$t3,0x7440
        bnez    $t3,hud_sp_done
        lhu     $t3,176($a1)
        xori    $t3,$t3,0xabb0
        bnez    $t3,hud_sp_done
        lhu     $t5,36($a1)
        lhu     $t3,84($a1)
        subu    $t3,$t3,$t5
        addiu   $t3,$t3,4096         # top edge rises 255 or 256 px
        sltiu   $t3,$t3,17
        beqz    $t3,hud_sp_done
        lhu     $t3,132($a1)
        subu    $t3,$t3,$t5
        xori    $t3,$t3,0x1bc0       # left edge drops 444 px
        bnez    $t3,hud_sp_done
        lhu     $t3,180($a1)
        subu    $t3,$t3,$t5
        xori    $t3,$t3,0xbc0        # opposite corner drops 188 px
        beqz    $t3,hud_field_tile
        nop
hud_sp_done:
.endif
        # Reject skew and off-centre X before matching maps or letterboxes.
        lhu     $t5,32($a1)
        lhu     $t6,36($a1)
        lhu     $t7,128($a1)
        bne     $t5,$t7,hud_portrait
        lhu     $t7,84($a1)
        bne     $t6,$t7,hud_portrait
        lhu     $t7,176($a1)
        addu    $t7,$t7,$t5
        lui     $t8,1
        bne     $t7,$t8,hud_odd_cover
        xori    $t3,$t7,0xfff0
        lhu     $t7,180($a1)
        # 768-wide masks and bars are checked separately.
        xori    $t8,$t5,0x6800
        beqz    $t8,hud_overscan
        addiu   $t8,$t5,-0x6a00
        sltiu   $t3,$t8,513             # 704, 672 or 640 wide
        beqz    $t3,hud_portrait
        andi    $t8,$t8,255
        bnez    $t8,hud_portrait
        subu    $t3,$t7,$t6
        # Zambot 3 (238) uses matching 672x32 top and bottom strips.
        xori    $t3,$t3,512
        bnez    $t3,hud_center_y
        xori    $t8,$t5,0x6b00
        bnez    $t8,hud_portrait
        lwu     $t3,20($a1)
        xori    $t3,$t3,0xb00
        bnez    $t3,hud_portrait
        xori    $t8,$t6,0x7840
        beqz    $t8,hud_field_tile
        xori    $t8,$t6,0x85c0
        beqz    $t8,hud_field_tile
hud_center_y:
        addiu   $t8,$t6,-0x77c0
        sltiu   $t8,$t8,193
        beqz    $t8,hud_portrait
        addu    $t7,$t7,$t6
        lui     $t8,1
        bne     $t7,$t8,hud_portrait
        nop
hud_field_tile:
        bnezl   $ra,hud_tag
        addiu   $a1,$a1,192
hud_portrait:
        # Baldios uses rotated side mattes. Extend only their outer edge,
        # leaving the inner frame and the scene behind it at native scale.
        lhu     $t5,32($a1)
        lhu     $t6,80($a1)
        subu    $t7,$t6,$t5
        addiu   $t7,$t7,-16
        bnez    $t7,hud_impulse
        lhu     $t6,16($a1)
        addiu   $t6,$t6,-640
        bnez    $t6,hud_scene_geometry
        addiu   $t5,$t5,-0x8000
        li      $t7,0x1410
        beq     $t5,$t7,hud_extend_edge
        ori     $t6,$zero,0x9ac0
        li      $t7,-0x1430
        bne     $t5,$t7,hud_scene_geometry
        li      $t6,0x6540
hud_extend_edge:
        sh      $t6,32($a1)
        b       hud_scene_geometry
        sh      $t6,80($a1)
hud_impulse:
        addiu   $t7,$t7,-3632          # 228 pixels in GS subpixels, less 16
        bnez    $t7,hud_scene_geometry
        ld      $t7,0($a1)
        bnez    $t7,hud_scene_geometry
        ld      $t7,160($a1)
        dli     $t8,0x28000000260
        bne     $t7,$t8,hud_scene_geometry
        lhu     $t6,80($a1)
        ori     $t8,$zero,0x9400
        sltu    $t7,$t8,$t6
        beqz    $t7,hud_scene_geometry
        sltu    $t7,$t8,$t5
        sh      $t8,80($a1)
        beqz    $t7,hud_scene_geometry
        sh      $t8,176($a1)
        sh      $t8,32($a1)
        b       hud_scene_geometry
        sh      $t8,128($a1)
hud_overscan:
        # SP 253/256/257/258/259/262 use square 64 or 128 texel masks.
        # Require the exact 768x256 cover or the Neo Genesis edge bands.
        ld      $t3,160($a1)
        ld      $t4,16($a1)
        dsubu   $t3,$t3,$t4
        dli     $t4,0x40000000400
        beq     $t3,$t4,hud_mask_height
        dsll    $t4,$t4,1
        bne     $t3,$t4,hud_portrait
hud_mask_height:
        subu    $t3,$t7,$t6
        xori    $t8,$t3,4096
        beqz    $t8,hud_center_y
        xori    $t8,$t3,1024
        bnez    $t8,hud_portrait
        xori    $t8,$t6,0x7680
        beqz    $t8,hud_field_tile
        xori    $t8,$t6,0x8580
        b       hud_match_exit
        sltiu   $t7,$t8,1
hud_gold:
        xori    $t7,$t5,0x82b0         # y=43
        beqz    $t7,hud_gold_uv
        xori    $t7,$t5,0x8530         # y=83
        bnez    $t7,hud_portrait
hud_gold_uv:
        lhu     $t7,20($a1)
        addiu   $t7,$t7,-512
        sltiu   $t7,$t7,161
hud_match_exit:
        bnez    $t7,hud_field_tile
hud_scene_geometry:
        # UV/ST geometry makes this a visible field. A native black matte
        # submitted BEFORE later scene sprites is a backdrop, not a fade.
        sltiu   $t5,$a3,3
        bnez    $t5,hud_scene_checked
        andi    $t5,$t1,0xff
        li      $t6,0x31
        beq     $t5,$t6,hud_scene_visible
        li      $t6,0x60
        beq     $t5,$t6,hud_text_visible
        li      $t6,0x10
        andi    $t5,$t5,0xf7
        bne     $t5,$t6,hud_scene_checked
hud_scene_visible:
        li      $t5,128
        sw      $t5,20($sp)
hud_text_visible:                       # deferred glyphs can follow an opaque wipe
        sw      $a2,16($sp)
hud_scene_checked:
        # SP menus fade with a black sprite; battle animation uses a strip.
        bnez    $t2,hud_after_matte
        # The battle compositor emits an opaque shutter and a separate
        # gradient at the same depth. Keep them aligned through the wipe.
        xori    $t5,$ra,4
        bnez    $t5,hud_regular_matte
        andi    $t5,$t1,255
        xori    $t5,$t5,0x41
        bnez    $t5,hud_after_matte
        lw      $t5,24($a1)
        li      $t6,0x81ff0
        beq     $t5,$t6,hud_keep_packed
        # Portrait dim (0x81e00) and split-squad hit flash (0x819a0).
        # Keep the native vertical scissor for the two independent halves.
        addiu   $t6,$t6,-0x1f0
        beq     $t5,$t6,hud_keep_packed
        addiu   $t6,$t6,-0x460
        beq     $t5,$t6,hud_skip_packed
        multu   $a2,$a3
hud_regular_matte:
        li      $t5,0x441
        beq     $t1,$t5,hud_check_matte
        lui     $t5,4
        ori     $t5,$t5,0x4441
        bne     $t1,$t5,hud_after_matte
hud_check_matte:
        # Only fixed scenes need bezel opacity. Fields keep a verified
        # full-screen rectangle in native coordinates regardless of tint.
        ld      $t5,16($a1)
        dli     $t6,0x790000006c00
        bne     $t5,$t6,hud_after_matte
        xori    $t5,$a2,1
        bnez    $t5,hud_after_matte
        li      $t8,3
        bnez    $ra,hud_full_field
        ld      $t5,0($a1)
.ifdef EFFECT_LOADING                   # the HD patch has no room for this
        beqz    $t5,hud_black_matte
        lui     $t7,%hi(field_wide)
        # A map-script flash: once it is opaque the map is no longer drawn,
        # and the last field may stay up while the next scene loads.
        lw      $t7,%lo(field_wide)($t7)
        beqz    $t7,hud_after_matte
        nop
        li      $ra,1
        lui     $t7,%hi(map_drawn)
        b       hud_full_field
        sw      $ra,%lo(map_drawn)($t7)
hud_black_matte:
.else
        bnez    $t5,hud_after_matte
.endif
        lwu     $t5,8($a1)
        bnez    $t5,hud_after_matte
        lhu     $t5,32($a1)
        xori    $t5,$t5,0x9400
        bnez    $t5,hud_after_matte
        lbu     $t5,12($a1)
        li      $t6,128
        subu    $t6,$t6,$t5
        bltzl   $t6,hud_store_matte
        move    $t6,$zero
hud_store_matte:
        b       hud_after_matte
        sw      $t6,20($sp)
hud_full_field:
.ifdef EFFECT_LOADING
        beqz    $t5,hud_full_corners
        lw      $t7,12($a1)
        xori    $t7,$t7,128
        li      $t5,1
        beqzl   $t7,hud_full_corners
        sw      $t5,40($sp)
hud_full_corners:
.endif
        addiu   $t7,$a1,32
        beq     $a3,$t8,hud_matte_bottom   # packed two-corner sprite
        li      $t8,0x8700
        ld      $t5,32($a1)
        daddiu  $t6,$t6,10240          # upper right
        bne     $t5,$t6,hud_after_matte
        li      $t5,5
        bne     $a3,$t5,hud_after_matte
        dsll32  $t6,$t8,0
        ld      $t5,48($a1)
        ori     $t6,$t6,0x6c00         # lower left
        bne     $t5,$t6,hud_after_matte
        addiu   $t7,$a1,64
hud_matte_bottom:
        ld      $t5,0($t7)
        dsll32  $t6,$t8,0
        ori     $t6,$t6,0x9400         # lower right
        beql    $t5,$t6,hud_tag
        addiu   $a1,$t7,16
hud_after_matte:
        # Map-script screen effects (zoom trail, wave) redraw the framebuffer
        # as seven UV strips. Each row starts with a two-vertex head at the
        # left field edge, then twenty column pairs ending at the right edge;
        # inner vertices carry the warp. The texture is the whole widened
        # frame, so the destination keeps the full field width too.
        li      $t5,0x4343              # UV, XYZF2, UV, XYZF2
        bne     $t1,$t5,hud_world_strip
        xori    $t5,$a3,4
        or      $t5,$t5,$t2
        bnez    $t5,hud_world_strip
        xori    $t5,$a2,1
        beqz    $ra,hud_world_strip
        li      $t6,0x6c00
        beqz    $t5,hud_fx_edge
        xori    $t5,$a2,20
        bnez    $t5,hud_world_strip
        li      $t6,0x9400
hud_fx_edge:
        sll     $t8,$a2,6
        addu    $t8,$a1,$t8
        sltu    $t5,$a0,$t8
        bnez    $t5,hud_world_strip
        nop
        lhu     $t5,-48($t8)
        bne     $t5,$t6,hud_world_strip
        lhu     $t5,-16($t8)
        beql    $t5,$t6,hud_tag
        move    $a1,$t8
hud_world_strip:
        # Movement, attack and roster previews share this colored world quad.
        # Their corners already use the tactical camera. Applying the UI
        # transform here would move their edges off the corresponding tiles.
        # Projected shadows and unit-attached support labels use STQ/color/XYZF2
        # strips. These share the UI DMA chain but already track the world.
        li      $t5,0x412
        bne     $t1,$t5,hud_color_quad
        dsrl    $t5,$t0,46
        li      $t6,0xc0b9             # NREG=3, PACKED, PRE + PRIM=92
        beq     $t5,$t6,hud_skip_packed
        multu   $a2,$a3
hud_color_quad:
        li      $t5,0x41414141          # RGBAQ/XYZF2 pairs for four corners
        bne     $t1,$t5,hud_format
        dsrl    $t5,$t0,46
        li      $t6,0x20099            # NREG=8, PACKED, PRE + PRIM=76
        bne     $t5,$t6,hud_format
        sll     $t6,$a2,7               # eight packed registers per iteration
        # Read relative to the old pointer while advancing the whole quad.
        move    $t8,$a1
        addu    $a1,$a1,$t6
        lwu     $t5,0($t8)
        sltiu   $t5,$t5,2
        beqz    $t5,hud_tag
        lhu     $t5,16($t8)
        li      $t6,0x6800
        bne     $t5,$t6,hud_tag
        lhu     $t5,48($t8)
        li      $t6,0x9800
        bne     $t5,$t6,hud_tag
        lbu     $t5,12($t8)
hud_store_fade:
        li      $t6,128
        subu    $t6,$t6,$t5
        bltzl   $t6,hud_fade_store          # saturate GS alpha above 0x80
        move    $t6,$zero
hud_fade_store:
        b       hud_tag
        sw      $t6,20($sp)
hud_format:
        sltiu   $t3,$t2,2
        beqz    $t3,hud_image
        li      $t7,16
        beqzl   $a3,hud_loop
        li      $a3,16
hud_loop:
        beqz    $t2,hud_registers
        move    $t3,$t1
        li      $t7,8
hud_registers:
        move    $t4,$a3
hud_register:
        sltu    $t5,$a1,$a0
        beqz    $t5,hud_chunk
        andi    $t5,$t3,15
        li      $t6,14
        bne     $t5,$t6,hud_xyz_test
        dsrl    $t3,$t3,4
        bnez    $t2,hud_next
        li      $t8,32                  # SCISSOR_1 / SCISSOR_2
        lbu     $t5,8($a1)             # packed A+D
        srl     $t6,$t5,1
        bne     $t6,$t8,hud_xyz_test
        lhu     $t6,2($a1)
        lhu     $t5,0($a1)
        sll     $t5,$t5,21             # retail packets also set reserved bit 11
        sra     $t5,$t5,21             # panel_clip: left of the 4:3 field is negative
        sll     $t6,$t6,21
        sra     $t6,$t6,21
        bnez    $t5,hud_clip
        sltiu   $t8,$t6,639
        beqz    $t8,hud_next            # full-screen clip also serves the world
hud_clip:
        sll     $t8,$t5,1
        addu    $t8,$t8,$t5
        sra     $t8,$t8,2
        lw      $t5,24($sp)
        addiu   $t5,$t5,80
        addu    $t8,$t8,$t5
        sh      $t8,0($a1)
        sll     $t8,$t6,1
        addu    $t8,$t8,$t6
        addiu   $t8,$t8,2               # transform inclusive right boundary
        sra     $t8,$t8,2
        addu    $t8,$t8,$t5
        b       hud_next
        sh      $t8,2($a1)
hud_xyz_test:
        # XYZF2, XYZ2, XYZF3, XYZ3 all store GS X in the low halfword.
        andi    $t6,$t5,0xf6
        li      $t8,4
        bne     $t6,$t8,hud_next
        lw      $t8,28($sp)
        lhu     $t5,0($a1)
        li      $t6,2
        bne     $t8,$t6,hud_scale_x
        addiu   $t8,$t5,-0x6c01
        sltiu   $t8,$t8,0x27ff
        beqz    $t8,hud_next
        lui     $t6,0x43
        ori     $t6,$t6,0x4318
        beq     $t1,$t6,hud_weapon_anchor
        andi    $t8,$t1,0xffff
        li      $t6,0x3160             # deferred weapon-name glyphs
        bne     $t8,$t6,hud_scale_x
hud_weapon_anchor:
        lui     $t6,%hi(quick_label_offset)
        lw      $t6,%lo(quick_label_offset)($t6)
        sw      $t6,24($sp)
hud_scale_x:
        ori     $t6,$zero,0x8002
        subu    $t6,$t6,$t5
        sra     $t6,$t6,2
        addu    $t5,$t5,$t6
        lw      $t6,24($sp)
        sll     $t6,$t6,4
        addu    $t5,$t5,$t6
        sh      $t5,0($a1)
hud_next:
        addiu   $t4,$t4,-1
        bnez    $t4,hud_register
        addu    $a1,$a1,$t7
        addiu   $a2,$a2,-1
        bnez    $a2,hud_loop
        li      $t6,-16
        addiu   $a1,$a1,15
        b       hud_tag
        and     $a1,$a1,$t6
hud_finish:
.ifdef EFFECT_LOADING
        lui     $t3,%hi(field_wide)
        lw      $t1,%lo(field_wide)($t3)
        slt     $t0,$zero,$ra
        bnez    $t0,hud_finish_state
        lw      $t2,16($sp)
        beqz    $t1,hud_finish_state
        lw      $t4,20($sp)
        xori    $t4,$t4,128
        or      $t2,$t2,$t4
        # A field that draws nothing leaves the last picture on screen while the
        # next scene loads: keep its sides as well. Behind a flash or an effect
        # (2) the first field that draws does not clear it either.
        beqzl   $t2,hud_finish_hold
        move    $t0,$t1
        addiu   $t0,$t1,-1
        beqz    $t0,hud_finish_state
hud_finish_hold:
        lui     $t1,%hi(map_drawn)
        li      $ra,1
        sw      $ra,%lo(map_drawn)($t1)
hud_finish_state:
        lw      $t1,40($sp)
        lw      $t2,gallery_playing
        or      $t1,$t1,$t2
        addu    $t0,$t0,$t1
        sw      $t0,%lo(field_wide)($t3)
.endif
        blez    $ra,hud_fixed
        ld      $a0,8($sp)
        lui     $t3,%hi(bezel_age)
        sw      $zero,%lo(bezel_age)($t3)
        lw      $t0,32($sp)
        beqz    $t0,hud_done
        lui     $t0,%hi(HUD_ARENA+0x30080000-64)
        # Leave the eye texture untouched. Close the gaps on both sides
        # with two untextured sprites only while the split cut-in is up.
        addiu   $t0,$t0,%lo(HUD_ARENA+0x30080000-64)
        sltu    $t0,$a0,$t0
        beqz    $t0,hud_done
        lui     $t0,%hi(dx_matte)
        addiu   $t0,$t0,%lo(dx_matte)
.ifdef HD_TEXTURE
        # The HD patch has a 4 KiB code slot. Reuse its packet copier.
        bal     texture_loop
        addiu   $t1,$t0,64
.else
        addiu   $t1,$a0,64
hud_dx_copy:
        ld      $t2,0($t0)
        addiu   $t0,$t0,8
        sd      $t2,0($a0)
        addiu   $a0,$a0,8
        bne     $a0,$t1,hud_dx_copy
        nop
.endif
        b       hud_resubmit
        nop
        .align 3
dx_matte:
        .dword  0x6400000000008001,0x555510
        .dword  6,0x80000000
        .dword  0x0fffffff7e306c00,0x0fffffff81d07040
        .dword  0x0fffffff7e308fc0,0x0fffffff81d09400
hud_fixed:
.ifdef BITMAP_BEZEL
        li      $t0,HUD_ARENA+0x30080000-BITMAP_PACKET-16
.else
        li      $t0,HUD_ARENA+0x30080000-4096
.endif
        sltu    $t0,$a0,$t0
        beqz    $t0,hud_done
        lw      $t0,16($sp)
        beqzl   $t0,hud_plate
        sw      $zero,20($sp)
hud_plate:
        lw      $t0,20($sp)
        lui     $t3,%hi(bezel_age)
        lw      $t1,%lo(bezel_age)($t3)
        beqz    $t0,hud_age_store
        move    $t2,$zero
        sltiu   $t2,$t1,24
        addu    $t2,$t2,$t1
hud_age_store:
        sw      $t2,%lo(bezel_age)($t3)
        addiu   $t2,$t2,-8              # skip fleeting load/transition fields
        bltzl   $t2,hud_ramp
        move    $t2,$zero
hud_ramp:
        sll     $t2,$t2,3
        sltu    $t1,$t2,$t0
        bnezl   $t1,hud_plate_draw
        sw      $t2,20($sp)
hud_plate_draw:
        jal     bezel_append
        move    $v0,$zero
hud_resubmit:
        jal     HUD_SUBMIT
        nop
hud_done:
        lui     $t0,%hi(menu_size)
        sw      $zero,%lo(menu_size)($t0)
        ld      $ra,0($sp)
        ld      $a0,8($sp)
        jr      $ra
        addiu   $sp,$sp,48

.align 2
quick_label_offset: .word 0

.text
