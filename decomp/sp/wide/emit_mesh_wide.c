/* The 16:9 background. Not part of SLPS_259.20.
 *
 * Every tile is drawn by the game's own emit_mesh, one layer at a time from a
 * copy of its state: again a whole footprint further left and right as far as
 * 16:9 looks, which keeps the scroll. Where the picture looks past its top or
 * bottom, the lines next to that edge are drawn higher, to go on past it. How
 * far is kept through a shake (hold). Its state then moves on as in 4:3. */
#include "ak.h"
#include "wide.h"

/* measure_view with the 16:9 corners. The game's own bounds stay. Paired and
 * split views are drawn at 0.8, so their corner tables hold +-200 by -100..80
 * (reset 1) and by -85..65 (2 and 3, and 4, which is parked); the height is
 * kept and the width scaled alike. low: the last row of a single view.
 * b: left, right, top, bottom. */
static void wide_bounds(MapState *state, float half, float low, s16 *b) {
  const float rows[3][2] = {{-WIDE_HALFY, low}, {-100, 80}, {-85, 65}};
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
/* How many lines at a layer's top (top = 1) or bottom edge are drawn higher
 * past it, 0 for an edge that ends there. bake_wide_backgrounds.py writes them
 * into the four bytes of the layer's header that the game never reads, all 0 on
 * the disc. */
#define WIDE_BAND(t, top) (((u16 *)(t)->tail)[!(top)])
/* The last row above the text box, which begins at 69. 4:3 itself looks past
 * the ground behind the box in most battles: nothing is missing there, and the
 * ground that does show must not move. */
#define WIDE_SEEN 72.0f

/* How far up and down the picture has looked of late. With the camera's every
 * shake the lines next to an edge would be drawn higher and lower again, and
 * slide against all that ends elsewhere. So what a shake has shown stays for
 * REST frames and then goes back by a line or two a frame, which does not show
 * under a camera at rest; after a long way back, more than MOST, that begins
 * SOONER. A cut starts anew. Not for
 * the game, which never sees it: one for each sprite that draws a map, the
 * close and the open half of each scene. */
#define REST 16
#define MOST 32
#define SOONER 10
#define CUT_TURN 70000.0f /* of 1474560 to a turn: 0.3; a camera can spin */
#define CUT_ZOOM 0.25f
#define CUT_MOVE 160
typedef struct {
  const MapSprite *of;
  float rot, zoom, facing;
  s16 x, y;
  s16 far[2], rest[2];
} Held;
static Held held[8];
static u32 held_next;

static float apart(float a, float b) { return a < b ? b - a : a - b; }

/* seen: left, right, top, bottom of what shows; top and bottom get the kept.
 * Returns whether this is a cut. */
static int hold(const MapSprite *p, s16 *seen) {
  const MapState *state = p->state;
  const LayerInfo *s =
      (const LayerInfo *)((const u8 *)state - AK_OFFSET(LayerInfo, storage));
  const Sprite *view = &s->keys.output.image;
  int x = (seen[0] + seen[1]) / 2, y = (seen[2] + seen[3]) / 2, i, cut;
  Held *h;
  for (i = 0; i < 8 && held[i].of != p; i++)
    ;
  cut = i == 8;
  if (cut)
    i = held_next++ & 7;
  h = &held[i];
  cut = cut || h->facing != state->facing ||
        apart(h->rot, view->rot) > CUT_TURN ||
        apart(h->zoom, view->sx) > CUT_ZOOM * h->zoom ||
        apart(h->x, x) > CUT_MOVE || apart(h->y, y) > CUT_MOVE;
  h->of = p;
  h->facing = state->facing;
  h->rot = view->rot;
  h->zoom = view->sx;
  h->x = x;
  h->y = y;
  for (i = 0; i < 2; i++) {
    int now = i ? seen[3] : -seen[2];
    if (cut || now >= h->far[i]) {
      h->far[i] = now;
      h->rest[i] = REST;
    } else if (state->tick) { /* the battle does not stand still */
      int over = h->far[i] - now;
      if (h->rest[i] > (over > MOST ? SOONER : 0))
        h->rest[i]--;
      else
        h->far[i] -= over > 16 ? 2 : 1;
    }
  }
  seen[2] = -h->far[0];
  seen[3] = h->far[1];
  return cut;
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

/* A turned view can reach past the top or the bottom of the backdrop. Its last
 * lines there lie over themselves, drawn higher from the innermost on and only
 * by what is missing, so that they start from where they are. Also where 4:3
 * itself sees past the edge and shows black (RE1-Z: 27 animations).
 * seen: the top or the bottom of what the picture shows. */
static void cap(Renderer *r, const Layer *from, const Transform *pose, int top,
                int seen) {
  const TileData *t = &from->tiles;
  int height = t->height, period = height * t->h, band = WIDE_BAND(t, top);
  int far = 1 + (top ? t->y - seen : seen - t->y - period); /* seen is cut */
  int k, i, s, part, first = top ? 0 : period - band;
  int inner = t->y + (top ? band : first);
  float higher;
  MapTile cells[MOST_CELLS];
  u16 order[MOST_CELLS];
  Layer l;
  Transform high;
  if (!band || far <= 0)
    return;
  higher = (float)(band + far) / band;
  copy_transform(&high, pose);
  for (i = 0; i < 2; i++) {
    high.world.m.f[3][i] += high.world.m.f[1][i] * inner * (1 - higher);
    high.world.m.f[1][i] *= higher;
  }
  l = *from;
  own(&l);
  l.map.entries = (u8 *)cells;
  l.map.map = (u8 *)order;
  l.state.shift[0].y = 0;
  l.state.top = -32768;
  l.state.bottom = 32767;
  l.tiles.h = 1;
  for (k = first; k < first + band; k += part) { /* a piece of one grid row */
    const u16 *row;
    s = ((k + (s16)from->state.shift[0].y) % period + period) % period;
    row = (const u16 *)from->map.map + t->w * (s / height);
    s %= height;
    part = height - s;
    if (part > first + band - k)
      part = first + band - k;
    for (i = 0; i < t->w; i++) {
      cells[i] = ((const MapTile *)from->map.entries)[row[i]];
      cells[i].v += s;
      order[i] = i;
    }
    l.tiles.y = t->y + k;
    l.tiles.height = part;
    across(r, &l, &high);
  }
}

/* 16:9 version of 0x2FBBA0. */
void emit_mesh_wide(Renderer *r, MapSprite *p, Transform *pose) {
  MapState *state = p->state;
  s16 top = state->top, seen[4];
  int i;
  Layer l;
  l.sprite = *p;
  l.state = *state;
  l.state.speed = 0;
  l.count[1] = 1;
  wide_bounds(state, WIDE_HALF169, WIDE_HALFY, &l.state.left);
  wide_bounds(state, WIDE_HALF169, WIDE_SEEN, seen);
  hold(p, seen);
  for (i = 0; i < state->maps->header[1]; i++) {
    l.map = state->maps->maps[i];
    l.tiles = *l.map.tiles;
    own(&l);
    l.state.shift[0] = state->shift[i];
    if (!(l.tiles.flags & 15 & p->mask))
      continue;
    if (WIDE_ONLY(&l.tiles))
      l.tiles.color[3] = 128;
    across(r, &l, pose);
    cap(r, &l, pose, 1, seen[2]);
    cap(r, &l, pose, 0, seen[3]);
  }
  /* The game's own pass moves every layer on. It draws nothing below here. */
  state->top = 32767;
  emit_mesh(r, p, pose);
  state->top = top;
}
