#ifndef WIDE_H
#define WIDE_H
/* 16:9 drawing parameters. Not part of SLPS_259.20; nothing in the matched
 * build includes this file.
 *
 * Units. screen_transform puts the scene origin at GS (2048, 2048) and doubles
 * scene X. measure_view projects the scene corners (+-160, +-112), so the 4:3
 * window is GS X 2048 -+ 320. The 16:9 window keeps the height and widens the
 * scene half-width to 640 / 3, GS X 2048 -+ 1280 / 3. The output squeezes that
 * into the same framebuffer columns about their centre (the v4 projection,
 * 320 + 0.75 (x - 320)), so the 4:3 window is the middle 3/4: columns 80..559
 * of 0..639. Every 16:9 draw uses the pass's own SCISSOR_1. */
#define WIDE_CENTRE 2048.0f
#define WIDE_XSCALE 2.0f
#define WIDE_HALF43 160.0f
#define WIDE_HALF169 (640.0f / 3.0f)
#define WIDE_HALFY 112.0f
/* From a side of 4:3 to that side of 16:9: 1280 / 3 - 320 GS units. */
#define WIDE_SHIFT (WIDE_XSCALE * (WIDE_HALF169 - WIDE_HALF43))

/* What bake_wide_pieces.py writes into the scripts. Sprite.b bit 31 hides a
 * sprite, in 4:3 as on the disc. Bit 23, which the disc never sets, turns
 * that round for 16:9: hidden with it, only 16:9 draws the sprite; shown with
 * it, only 4:3 does. So a script can add to, take from or replace anything
 * for one format. */
#define WIDE_HIDDEN 0x80000000u
#define WIDE_OTHER (1u << 23)
#define WIDE_SHOWS(p) (!((p)->b >> 31) == !((p)->b & WIDE_OTHER))
/* The note view_note reads: such a sprite without width. v: the enlargement
 * in 1/4096; cx, cy: the move, in 1/16 GS unit. */
#define WIDE_NOTE(p)                                                           \
  (!(p)->u && ((p)->b & (WIDE_HIDDEN | WIDE_OTHER)) == (WIDE_HIDDEN | WIDE_OTHER))
/* await_standard and await_split bind a close-up's textures to these banks. */
#define WIDE_CUTIN(p)                                                          \
  (((const Icon *)(p))->bank == 14 || ((const Icon *)(p))->bank == 15)

/* Set by the options code; 0 = 4:3. */
extern int wide_enabled;
extern void emit_mesh_wide(Renderer *, MapSprite *, Transform *);
#endif
