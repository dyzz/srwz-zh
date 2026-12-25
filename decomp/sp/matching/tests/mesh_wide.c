/* Host check of emit_mesh_wide (decomp/sp/wide) against the matched
 * emit_mesh. One synthetic background layer, posed with the identity so the
 * recorded tile corners are map coordinates; the camera sprite only sets the
 * bounds, through the matched measure_view (4:3) and wide_bounds (16:9).
 * Pages are always resident; no packet is decoded, the tile corners and UVs
 * are recorded where emit_mesh sends them. */
#include "wide_geometry.c"

static VramPage resident = {.valid = 1};
static VramPage *resident_page(PageTable *t, u8 bank, u8 group, u8 id,
                               u8 span) {
  return &resident;
}
void upload_pixels(Renderer *r, VramPage *v, TextureEntry *e) {}
void upload_colors(Renderer *r, VramPage *v, u8 **c) {}

#define MAXREC 32768
static float corner_xy[MAXREC][2];
static int uv[MAXREC][2], ncorner, nuv;

/* SCISSOR_1 as set_clip leaves it, recorded with every tile corner. A call
 * with other rows than the scene window, or a rectangle left changed when
 * the mesh returns, fails the probe. */
static const SceneWindow window = {0, 1, 0, 639, 0, 223, 184, 0, 490};
static int clip_now[2], clip_corner[MAXREC][2], clip_rows_ok;
void set_clip(Renderer *r, int left, int right, int top, int bottom) {
  clip_now[0] = left;
  clip_now[1] = right;
  if (top != window.top || bottom != window.bottom)
    clip_rows_ok = 0;
}

#undef SEND_PIXEL
#define SEND_PIXEL(r, v, z)                                                    \
  do {                                                                         \
    if (ncorner < MAXREC) {                                                    \
      corner_xy[ncorner][0] = (v)[0];                                          \
      corner_xy[ncorner][1] = (v)[1];                                          \
      clip_corner[ncorner][0] = clip_now[0];                                   \
      clip_corner[ncorner][1] = clip_now[1];                                   \
    }                                                                          \
    (void)(z);                                                                 \
    ncorner++;                                                                 \
    (r)->output++;                                                             \
  } while (0)
#undef SEND_UV
#define SEND_UV(r, a, b)                                                       \
  do {                                                                         \
    if (nuv < MAXREC) {                                                        \
      uv[nuv][0] = (a);                                                        \
      uv[nuv][1] = (b);                                                        \
    }                                                                          \
    nuv++;                                                                     \
    (r)->output++;                                                             \
  } while (0)

/* Lines that go on past the layer's top and bottom, as its data gives them
 * (WIDE_BAND): 0 the whole depth of an opaque layer, below 0 none. */
static int forced_band[2];
void mesh_band(int top, int bottom) {
  forced_band[0] = top;
  forced_band[1] = bottom;
}

#define select_page resident_page
#include "emit_mesh.c"
#include "../wide/emit_mesh_wide.c"
#undef select_page

static Renderer mesh_renderer;
static int blend = 0x44; /* 0x44 and alpha 128: an opaque backdrop layer */
void mesh_blend(int b) { blend = b; }
/* For real backgrounds: cell UVs step by `stride` (64 by default). */
static int stride = 64;
void mesh_setup(int s) { stride = s; }
static _Alignas(16) GsPair packets[MAXREC * 24];

/* Layer: w x h tiles of width x height at (x, y); tile column c of every row
 * reads source u = 64 c, row r reads v = 64 r, so a UV names its tile. The
 * camera sprite gives the view. half = 0 runs emit_mesh with the 4:3 bounds,
 * otherwise emit_mesh_wide, and half only gives the bounds. Returns the number
 * of tiles; out gets x0, y0, x1, y1, u0, v0, u1, v1 per tile, and bounds the
 * left, right, top, bottom used. */
int mesh_probe(const Sprite *camera, float face, int x, int y, int width,
               int height, int w, int h, float shift_x, float shift_y,
               float half, float *out, int max, short *bounds) {
  static LayerInfo info;
  static TileData tiles;
  static MapTile entries[64];
  static u16 map[64 * 64];
  static u8 header[4];
  static struct {
    u8 *header;
    TileMap maps[1];
  } maps;
  static Picture picture;
  MapState *state = (MapState *)info.storage;
  MapSprite sprite;
  Transform pose;
  int i, n;
  if (w * h > 64 * 64 || w > 64 || h > 64 || w < 1 || h < 1)
    return -1;
  memset(&info, 0, sizeof info);
  memcpy(&info.keys.output.image, camera, sizeof(Sprite));
  for (i = 0; i < 4; i++)
    corners[i] = (Vector){.v = {i & 1 ? 160 : -160, i & 2 ? 112 : -112, 0, 1}};
  measure_view(&info, 1, 1, face);
  state->facing = face;
  state->shift[0].x = shift_x;
  state->shift[0].y = shift_y;
  state->bank = 0;
  memset(&tiles, 0, sizeof tiles);
  tiles.x = x;
  tiles.y = y;
  tiles.width = width;
  tiles.height = height;
  tiles.w = w;
  tiles.h = h;
  tiles.flags = 1;
  tiles.alpha = blend;
  for (i = 0; i < 4; i++)
    tiles.color[i] = 128;
  for (i = 0; i < 2; i++)
    ((u16 *)tiles.tail)[i] = forced_band[i] > 0                     ? forced_band[i]
                             : forced_band[i] || blend != 0x44 ? 0
                                                               : height * h;
  for (i = 0; i < w * h; i++)
    map[i] = (i / w) * w + i % w;
  for (i = 0; i < 64; i++) {
    entries[i].u = 64 * i;
    entries[i].v = 0;
  }
  /* One entry per map cell: column in u, row in v. */
  {
    static MapTile cells[64 * 64];
    for (i = 0; i < w * h; i++) {
      cells[i].u = stride * (i % w);
      cells[i].v = stride * (i / w);
    }
    maps.maps[0].entries = (u8 *)cells;
  }
  header[1] = 1;
  maps.header = header;
  maps.maps[0].tiles = &tiles;
  maps.maps[0].map = (u8 *)map;
  state->maps = (Maps *)&maps;
  picture.width = 4096;
  picture.height = 4096;
  picture.format = 5;
  for (i = 0; i < 2; i++)
    for (n = 0; n < 8; n++)
      mesh_renderer.textures[0].slot[i].pictures[n].info = &picture;
  memset(&sprite, 0, sizeof sprite);
  for (i = 0; i < 4; i++)
    sprite.color[i] = 128;
  sprite.state = state;
  sprite.mask = 15;
  reset_transform(&pose);
  mesh_renderer.output = packets;
  ncorner = nuv = 0;
  clip_now[0] = window.left;
  clip_now[1] = window.right;
  clip_rows_ok = 1;
  if (half == 0) {
    emit_mesh(&mesh_renderer, &sprite, &pose);
    bounds[0] = state->left;
    bounds[1] = state->right;
    bounds[2] = state->top;
    bounds[3] = state->bottom;
  } else {
    emit_mesh_wide(&mesh_renderer, &sprite, &pose);
    wide_bounds(state, half, bounds);
  }
  n = ncorner / 2;
  if (ncorner > MAXREC || nuv != ncorner)
    return -2;
  if (!clip_rows_ok || clip_now[0] != window.left ||
      clip_now[1] != window.right)
    return -3;
  for (i = 0; i < n && i < max; i++) {
    if (corner_xy[2 * i][1] > corner_xy[2 * i + 1][1]) { /* upside down */
      float y = corner_xy[2 * i][1];
      int v = uv[2 * i][1];
      corner_xy[2 * i][1] = corner_xy[2 * i + 1][1];
      corner_xy[2 * i + 1][1] = y;
      uv[2 * i][1] = uv[2 * i + 1][1];
      uv[2 * i + 1][1] = v;
    }
    out[8 * i + 0] = corner_xy[2 * i][0];
    out[8 * i + 1] = corner_xy[2 * i][1];
    out[8 * i + 2] = corner_xy[2 * i + 1][0];
    out[8 * i + 3] = corner_xy[2 * i + 1][1];
    out[8 * i + 4] = uv[2 * i][0];
    out[8 * i + 5] = uv[2 * i][1];
    out[8 * i + 6] = uv[2 * i + 1][0];
    out[8 * i + 7] = uv[2 * i + 1][1];
  }
  return n;
}

/* The SCISSOR_1 columns (left, right) each tile of the last probe was drawn
 * with; a tile's two corners always share them. */
int mesh_clips(int *out, int max) {
  int i, n = ncorner / 2;
  for (i = 0; i < n && i < max; i++) {
    if (clip_corner[2 * i][0] != clip_corner[2 * i + 1][0] ||
        clip_corner[2 * i][1] != clip_corner[2 * i + 1][1])
      return -1;
    out[2 * i] = clip_corner[2 * i][0];
    out[2 * i + 1] = clip_corner[2 * i][1];
  }
  return n;
}

/* cap_piece, for the test: returns the grid row, writes v and part. */
int mesh_cap_piece(int k, int band, int period, int height, int scroll,
                   int top, int *out) {
  return cap_piece(k, band, period, height, scroll, top, &out[0], &out[1]);
}

/* left, right, top, bottom of a scene of that view (LayerInfo.reset): what
 * the game measures for 4:3, and wide_bounds at the given half-width. */
void mesh_bounds(const Sprite *camera, float face, int reset, float half,
                 short *native, short *wide) {
  static LayerInfo info;
  MapState *state = (MapState *)info.storage;
  int i;
  memset(&info, 0, sizeof info);
  memcpy(&info.keys.output.image, camera, sizeof(Sprite));
  for (i = 0; i < 4; i++)
    corners[i] = (Vector){.v = {i & 1 ? 160 : -160, i & 2 ? 112 : -112, 0, 1}};
  info.reset = reset;
  measure_view(&info, 1, 1, face);
  native[0] = info.left;
  native[1] = info.right;
  native[2] = info.top;
  native[3] = info.bottom;
  state->facing = face;
  wide_bounds(state, half, wide);
}

/* Where 16:9 shows a unit of the formation, in units of the scene, which is
 * drawn at `size`. The scene's pose is the game's: compose_scene multiplies
 * its scale by size and combines it with the renderer's, 2 in x. */
int wide_enabled;
#include "../wide/wide_units.c"
float unit_place(int on, float size, float x) {
  Transform root, scene, unit;
  reset_transform(&root);
  root.local.scale.v[0] = WIDE_XSCALE;
  combine_matrix(&root, 0);
  reset_transform(&scene);
  scene.local.scale.v[0] = scene.local.scale.v[1] = size;
  combine_matrix(&scene, &root);
  reset_transform(&unit);
  unit.local.translation.v[0] = x;
  wide_enabled = on;
  place_unit(&unit, &scene);
  return unit.world.m.f[3][0] / (size * WIDE_XSCALE);
}
