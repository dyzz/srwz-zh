/* The 16:9 background. Not part of SLPS_259.20.
 *
 * Every tile is drawn by the game's own emit_mesh, one layer at a time from a
 * copy of its state: again a whole footprint further left and right as far as
 * 16:9 looks, which keeps the scroll, and past its top and bottom as a
 * mirrored repeat of the lines next to the edge. Its state then moves on as in
 * 4:3. */
#include "ak.h"
#include "wide.h"

/* measure_view with the 16:9 corners. The game's own bounds stay. Paired and
 * split views are drawn at 0.8, so their corner tables hold +-200 by -100..80
 * (reset 1) and by -85..65 (2 and 3, and 4, which is parked); the height is
 * kept and the width scaled alike. b: left, right, top, bottom. */
static void wide_bounds(MapState *state, float half, s16 *b) {
  static const float rows[3][2] = {
      {-WIDE_HALFY, WIDE_HALFY}, {-100, 80}, {-85, 65}};
  LayerInfo *s = (LayerInfo *)((u8 *)state - AK_OFFSET(LayerInfo, storage));
  int view = s->reset > 2 ? 2 : s->reset, k, i;
  Transform t;
  if (view)
    half *= 1.25f;
  facing_transform(&t, &s->keys.output.image, state->facing);
  combine_matrix(&t, 0);
  for (k = 0; k < 4; k++) {
    Vector v;
    v.v[0] = k & 1 ? half : -half;
    v.v[1] = rows[view][k >> 1];
    v.v[2] = 0;
    v.v[3] = 1;
    project_vector(&v, &t.world.m, &v);
    for (i = 0; i < 2; i++) {
      s16 at = v.v[i];
      if (!k || at < b[2 * i])
        b[2 * i] = at;
      if (!k || at > b[2 * i + 1])
        b[2 * i + 1] = at;
    }
  }
}

/* A layer whose colour alpha is 0 shows nothing in 4:3; here it is drawn at
 * full alpha. No original background has one. add_background_sky.py puts a
 * sky behind background 80 this way. */
#define WIDE_ONLY(t) (!(t)->color[3])
/* How many lines at a layer's top (top = 1) or bottom edge go on past it, 0
 * for an edge that ends there. bake_wide_backgrounds.py writes them into the
 * four bytes of the layer's header that the game never reads, all 0 on the
 * disc. */
#define WIDE_BAND(t, top) (((u16 *)(t)->tail)[!(top)])

/* The lines from k past the top (top = 1) or bottom edge on, going outward,
 * that are one piece of one grid row: its row (returned), its first line v
 * within that and its line count part. The band goes upside down, then the
 * right way up, and so on, so every seam joins equal lines. */
static int cap_piece(int k, int band, int period, int height, int scroll,
                     int top, int *v, int *part) {
  int r = k % band, room = band - r, row;
  /* A pass upside down past the top, or upright past the bottom, runs down
   * the layer from line s on; any other runs up it from there. */
  int down = !(k / band & 1) == !!top;
  int s = (top ? (down ? r : room) : period - (down ? room : r)) + scroll;
  s = (s % period + period) % period;
  if (!down && !s)
    s = period;
  row = (down ? s : s - 1) / height;
  s -= row * height;
  *part = down ? height - s : s;
  if (*part > room)
    *part = room;
  *v = down ? s : s - *part;
  return row;
}

/* One layer, a state of its own and room for one grid row. */
#define MOST_CELLS 64
typedef struct {
  MapSprite sprite;
  MapState state;
  TileData tiles;
  u8 count[4];
  u8 *header; /* these two are its Maps */
  TileMap map;
} Layer;
static void own(Layer *l) {
  l->sprite.state = &l->state;
  l->state.maps = (Maps *)&l->header;
  l->header = l->count;
  l->map.tiles = &l->tiles;
}

/* Draw it, once for each footprint that 16:9 sees. */
static void across(Renderer *r, Layer *l, Transform *pose) {
  int period = l->tiles.width * l->tiles.w, x = l->tiles.x, at = x;
  while (at >= l->state.left)
    at -= period;
  while (at + period < l->state.left)
    at += period;
  for (; at <= l->state.right; at += period) {
    l->tiles.x = at;
    emit_mesh(r, &l->sprite, pose);
  }
  l->tiles.x = x;
}

/* A turned view can reach past the top or the bottom of the backdrop. Where
 * 4:3 itself sees past the edge, the caps cover the black it shows there, too,
 * so that no seam forms at the 4:3 border (RE1-Z: 30 animations). */
static void cap(Renderer *r, const Layer *from, Transform *pose, int top) {
  const TileData *t = &from->tiles;
  int height = t->height, period = height * t->h, band = WIDE_BAND(t, top);
  int far = top ? t->y - from->state.top : from->state.bottom - t->y - period;
  int k, i, v, part;
  MapTile cells[MOST_CELLS];
  u16 order[MOST_CELLS];
  Layer l;
  if (!band)
    return;
  l = *from;
  own(&l);
  l.map.entries = (u8 *)cells;
  l.map.map = (u8 *)order;
  l.state.shift[0].y = 0;
  l.state.top = -32768;
  l.state.bottom = 32767;
  l.tiles.h = 1;
  for (k = 0; k < far; k += part) {
    const u16 *row = (const u16 *)from->map.map +
                     t->w * cap_piece(k, band, period, height,
                                      (s16)from->state.shift[0].y, top, &v, &part);
    Transform turned;
    int y = top ? t->y - k - part : t->y + period + k;
    for (i = 0; i < t->w; i++) {
      cells[i] = ((const MapTile *)from->map.entries)[row[i]];
      cells[i].v += v;
      order[i] = i;
    }
    copy_transform(&turned, pose);
    if (!(k / band & 1)) { /* upside down */
      turned.world.m.f[1][0] = -turned.world.m.f[1][0];
      turned.world.m.f[1][1] = -turned.world.m.f[1][1];
      y = -y - part;
    }
    l.tiles.y = y;
    l.tiles.height = part;
    across(r, &l, &turned);
  }
}

/* 16:9 version of 0x2FBBA0. */
void emit_mesh_wide(Renderer *r, MapSprite *p, Transform *pose) {
  MapState *state = p->state;
  s16 top = state->top;
  int i;
  Layer l;
  l.sprite = *p;
  l.state = *state;
  l.state.speed = 0;
  l.count[1] = 1;
  wide_bounds(state, WIDE_HALF169, &l.state.left);
  for (i = 0; i < state->maps->header[1]; i++) {
    l.map = state->maps->maps[i];
    l.tiles = *l.map.tiles;
    own(&l);
    l.state.shift[0] = state->shift[i];
    if (!(l.tiles.flags & 15 & p->mask))
      continue;
    if (WIDE_ONLY(&l.tiles))
      l.tiles.color[3] = 128;
    cap(r, &l, pose, 1);
    across(r, &l, pose);
    cap(r, &l, pose, 0);
  }
  /* The game's own pass moves every layer on. It draws nothing below here. */
  state->top = 32767;
  emit_mesh(r, p, pose);
  state->top = top;
}
