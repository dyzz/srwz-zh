/* What 16:9 shows beyond the borders of 4:3, decided offline. Nothing here runs
 * in the game: tests/wide_bake.c asks these rules about every frame of the SP
 * scripts, and docs/battle-wide-re1/bake_wide_pieces.py lays the answers down
 * as keys. The layer itself always stays as the script has it.
 *
 * What goes on depends on how a type-0 layer crosses a 4:3 border (crosses):
 *
 *   a backdrop    spans the 4:3 width on some window row, or covers one
 *                 border over nearly the whole height that shows: continued
 *   light         a fill, or additive or subtractive: continued on any row
 *   a picture     anything else is part of a unit and stays, but for art that
 *                 runs straight out of a long, wide picture (runs_out), such
 *                 as speed lines and beams, whose last line is held
 *
 * Two pictures that make up one strip across the whole width count as a
 * backdrop (half_of_strip), and so do the two faces of one gradient laid
 * twice (half_of_wash); a row of one picture repeated across it goes on
 * at its own step (end_of_row).
 *
 * A side that the script has itself continued with another tile (joined) is
 * left alone. A layer is continued past each of its four edges that is a cut:
 * an edge whose part on the window rows lies wholly outside the 4:3 window (or
 * that misses the rows), so 4:3 never shows it. Edges 4:3 does show are part
 * of the picture and stay. Where two neighbouring edges are continued, a
 * corner piece fills between them. What a piece shows follows the layer, as if
 * the edge texel or colour were held out to the border:
 *
 *   solid flat                  the same fill
 *   solid ramp                  the ramp where it runs inside the native
 *                               range; past its end, that end's colour, flat
 *   texture, even edge          that edge's texel line
 *   texture, uneven edge        the texture in mirror image, over and over
 *   texture with a ramp         the ramp beside the edge's line, or past the
 *                               ramp's end, that end's colour
 *   texture, mode-1 repeat      the pattern continues along the repeating axis
 *
 * Holding the texels of an uneven edge would smear them into streaks, so
 * those edges mirror: rays, smoke and flames go on without a seam. So does a
 * backdrop of stripes along the edge (stripes). An even or clear border line
 * or two round the art, in a backdrop up to DEEP where the art stops in a
 * straight cut, and a last line dimmer or brighter than the art, are skipped
 * (edge_plan), unless the overlap of a sheer layer would show more. An object
 * that lies within its picture and only touches the edge (what is there spans
 * less than half of it) keeps the 4:3 cut, for a mirror would show the object
 * twice, unless it is light or as white as light in a backdrop; so do a ring
 * or burst that just touches both sides (closes), the long sides of beams,
 * bars and sparks (is_flank) and edges whose texels or blend cannot be read.
 * A backdrop that shows nothing but writes alpha is a stencil for a later draw
 * and goes on as that draw does (edge_kind). Triangles and explicit UV
 * endpoints are not extended: no full-width layer in the SP scripts uses
 * them. */
#include "ak.h"
#include "wide_rules.h"
#include "wide_texel.h"
#include "shot_keys.h"
#include <math.h>
#include <stdlib.h>

/* Sprite.b, as emit_sprite's SurfaceBits, ShapeBits and SourceBits. */
#define B_MODE(b) (((b) >> 8) & 3)
#define B_ALONGX (1u << 10)
#define B_REVERSE (1u << 11)
#define B_SOLID (1u << 14)
#define B_TRIANGLE(b) (((b) >> 18) & 3)
#define B_FLIPY (1u << 20)
#define B_FLIPX (1u << 21)
#define B_EXPLICIT (1u << 28)
#define B_TINT (1u << 30)
#define B_TFX(b) ((b) & 3)

#define SPREAD 8.0f   /* texel contribution stdev that counts as uneven */
#define MAX_REACH 2048 /* local units: the most one side is extended */

/* One local axis of a sprite: axis 0 is X (cx, u, du, flipX, insets m[4],
 * m[5]), axis 1 is Y (cy, v, dv, flipY, insets m[6], m[7]). */
#define POS(p, k) ((k) ? (p)->cy : (p)->cx)
#define LEN(p, k) ((k) ? (p)->v : (p)->u)
#define SRC(p, k) ((k) ? (p)->dv : (p)->du)
#define SET_POS(p, k, x) ((k) ? ((p)->cy = (x)) : ((p)->cx = (x)))
#define SET_LEN(p, k, x) ((k) ? ((p)->v = (x)) : ((p)->u = (x)))
#define SET_SRC(p, k, x) ((k) ? ((p)->dv = (x)) : ((p)->du = (x)))
#define B_FLIP(k) ((k) ? B_FLIPY : B_FLIPX)
/* Mode 1 per-axis REGION_REPEAT: X reads alongX, Y reads reverse. */
#define B_REPEAT(k) ((k) ? B_REVERSE : B_ALONGX)

/* What a cut edge shows, and so how it is continued. */
enum { EDGE_HOLD, EDGE_MIRROR, EDGE_KEEP, EDGE_CLOSED /* kept, runs_out not asked */ };

#define SAMPLES 64 /* texels read of one line, at most */
#define KEPT 30
#define WHITE 170        /* 0..255: average that only a flash or a beam has */
#define WHITE_PART 0.3f  /* share of the line it must span */

/* A source line's texels under a draw's blend at full vertex colour: the
 * largest standard deviation of its colours and of the change to the
 * destination, the largest change (0..255 scale), its mean red, green and
 * blue added up, and whether the texels
 * that change it spread over half the line. */
typedef struct {
  u32 check;            /* its picture, palette and blend, hashed; 0: none */
  u32 line;
  float spread;
  u32 key;              /* a hash of the colours read */
  u16 most, mean;       /* in sixteenths */
  short lit;            /* texels from the first that changes it to the last */
  u8 first;             /* half the texels before that */
  u8 count;             /* texels kept in shade; */
  u8 flags;             /* EDGE_WIDE... */
  u8 shade[KEPT];       /* change and brightness of every other texel read */
} EdgeLine;
#define EDGE_WIDE 1  /* spreads over half the line */
#define EDGE_WHITE 2 /* a flash or beam drawn as a picture: see WHITE */
#define EDGE_SHEER 4 /* light, or lets through what is behind: overlaps show */
#define SIXTEENTHS 16

#define ADDRESS(p) ((u32)(unsigned long)(p))

/* Lines already read, by hash. bind_pack drops them all: the textures under a
 * name change then. */
#define EDGES (1 << 14)
static EdgeLine known_edges[EDGES];
static int edges_used;
static void forget_edges(void) {
  memset(known_edges, 0, sizeof known_edges);
  edges_used = 0;
}

/* ALPHA_1's A (at 0) or B (at 2). 3 is reserved and reads as 2, zero. */
#define BLEND(p, at)                                                          \
  (((p)->m[0] >> (at) & 2) ? 2 : (int)((p)->m[0] >> (at) & 1))
/* Cd * As + Cs: a shade with a hole. It leaves As of what is there, so it does
 * the most where it is clear. */
#define SHADES(p) ((p)->m[0] == 0x09)

/* The source line at `at` (a column when axis 0, a row when axis 1),
 * from..to-1 along it. Follows RE1-Z's texture_cut: palette colour, then the
 * ALPHA_1 (A-B)*C+D step on the destination. 0 when it cannot be read or the
 * blend does not keep the destination. */
static const EdgeLine *read_edge(Renderer *r, Icon *s, int axis, int at,
                                 int from, int to) {
  Sprite *p = &s->image;
  int group = p->m[3] & 3, n = 0, i, k, step, first = -1, last = -1;
  Texture *tex = &r->textures[s->bank].slot[group];
  TextureEntry *e = &tex->pictures[(p->m[3] >> 2) & 15];
  Picture *info = e->info;
  const u8 *clut = tex->palettes[p->m[2] & 7], *pixels = e->pixels;
  int a = BLEND(p, 0), b = BLEND(p, 2), c = (p->m[0] >> 4) & 3;
  int d = (p->m[0] >> 6) & 3, row = (p->m[2] >> 3) & 31;
  int copies = d == 0 && a == b; /* (Cs - Cs) * C + Cs: an opaque copy */
  /* What the draw does to a texel, all scaled by 128. */
  int light = (a == 2 || b == 2) && (a == 0 || b == 0);
  int shades = SHADES(p), cover = shades || copies || (a == 0 && b == 1) || (a == 1 && b == 0);
  int colours = copies || a == 0 || b == 0;
  int by_colour = copies || !(a == 2 || b == 2 || c == 0);
  int sum[4], most = 0;
  float square[4], spread = 0;
  EdgeLine *known;
  u32 key = 0;
  u32 line = (u32)axis << 31 | (at & 1023) << 20 | (from & 1023) << 10 |
             (to & 1023);
  u32 state = p->m[0] | p->m[1] << 8 | row << 16;
  if (!info || !clut || !pixels || (d != 1 && !copies && !shades) || to <= from)
    return 0;
  if (info->format != 4 && info->format != 5)
    return 0;
  state = ((ADDRESS(pixels) >> 4) * 0x85EBCA6Bu ^
           (ADDRESS(clut) >> 4) * 0xC2B2AE35u ^ state * 0x27D4EB2Fu) | 1;
  known = &known_edges[(line * 0x9E3779B1u ^ state) >> 16 & (EDGES - 1)];
  for (; known->check; known = known + 1 < known_edges + EDGES ? known + 1 : known_edges)
    if (known->check == state && known->line == line)
      return known;
  if (++edges_used == EDGES)
    abort();
  for (i = 0; i < 4; i++)
    sum[i] = 0, square[i] = 0;
  step = (to - from + SAMPLES - 1) / SAMPLES;
  for (i = from; i < to; i += step) {
    int x = axis ? i : at, y = axis ? at : i;
    const u8 *t;
    int coef, out = 0;
    x = x < 0 ? 0 : x >= info->width ? info->width - 1 : x;
    y = y < 0 ? 0 : y >= info->height ? info->height - 1 : y;
    t = texel(info, pixels, clut, row, x, y);
    key = key * 33 + *(const u32 *)t;
    coef = copies ? 128 : shades ? (t[3] < 128 ? 128 - t[3] : 0) : c == 0 ? t[3] : c == 2 ? p->m[1] : 128;
    if (light) {
      out = t[0] > t[1] ? t[0] : t[1];
      out = (out > t[2] ? out : t[2]) * coef;
    } else if (cover)
      out = 255 * coef;
    if (out > SPREAD * 128) {
      if (first < 0)
        first = i;
      last = i;
    }
    if (out > most)
      most = out;
    sum[3] += out;
    square[3] += (float)out * (float)out;
    /* The colours count too: an opaque picture covers evenly whatever it
     * shows. */
    if (colours && coef)
      for (k = 0; k < 3; k++) {
        int value = t[k] * coef;
        sum[k] += value;
        square[k] += (float)value * (float)value;
      }
    if (!(n & 1) && n / 2 < KEPT) {
      /* An opaque picture changes everything alike: its colour tells. */
      int value = by_colour ? (t[0] + t[1] + t[2]) / 3 : out >> 7;
      known->shade[n / 2] = value > 255 ? 255 : value;
    }
    n++;
  }
  known->count = (n + 1) / 2 < KEPT ? (n + 1) / 2 : KEPT;
  for (k = 0; k < 4; k++) {
    float mean = (float)sum[k] / n, var = square[k] / n - mean * mean;
    spread = var > spread ? var : spread;
  }
  known->check = state;
  known->line = line;
  known->spread = spread > 0 ? sqrtf(spread) / 128 : 0;
  known->most = most / (128 / SIXTEENTHS);
  known->key = key;
  known->mean = (sum[0] + sum[1] + sum[2]) / (128 / SIXTEENTHS * n);
  known->lit = first < 0 ? 0 : last - first + step;
  known->first = (first - from) >> 1;
  known->flags =
      (first >= 0 && 2 * known->lit >= to - from ? EDGE_WIDE : 0) |
      (known->lit > WHITE_PART * (to - from) &&
               (sum[0] + sum[1] + sum[2]) / (3 * 128) * step >=
                   WHITE * known->lit
           ? EDGE_WHITE
           : 0) |
      (!cover || sum[3] < 255.0f * 120 * n ? EDGE_SHEER : 0);
  return known;
}

/* How far vertex colour vc (128 = 1.0) scales a line's change. */
static float edge_strength(const Sprite *p, const float *vc) {
  int a = BLEND(p, 0), b = BLEND(p, 2);
  float strength = 1;
  if (B_TFX(p->b) == 1)
    return 1; /* decal: the vertex colour is not used */
  if (a == b || SHADES(p))
    return 1; /* a copy */
  if (a == 2 || b == 2) { /* light: the change is the colour itself */
    strength = vc[0] > vc[1] ? vc[0] : vc[1];
    strength = (strength > vc[2] ? strength : vc[2]) / 128.0f;
  }
  if ((p->m[0] >> 4 & 3) == 0)
    strength *= vc[3] / 128.0f;
  return strength;
}

/* Fills and additive or subtractive light, as against pictures. */
static int is_light(const Sprite *p) {
  return (p->b & B_SOLID) || BLEND(p, 0) == 2 || BLEND(p, 2) == 2;
}

/* The hash of a picture's middle row, by which shots.txt names pictures.
 * 0 for a fill or a picture that cannot be read. */
static u32 picture_key(Renderer *r, Icon *s) {
  const Sprite *p = &s->image;
  int from = p->du & 511;
  const EdgeLine *e;
  if ((p->b & B_SOLID) || p->u <= 0 || p->v <= 0)
    return 0;
  e = read_edge(r, s, 1, (p->dv & 511) + p->v / 2, from, from + p->u);
  return e ? e->key : 0;
}

/* How to continue a source line e under vertex colour vc. The colour scales
 * the line's change; it does not change what the line shows. backdrop: crosses
 * gave 2. A light like that is a pattern of streaks or a glow, however little
 * of it reaches the edge. One that shows nothing at all still writes its zero
 * alpha: it clears a stencil for a later draw that blends by the
 * destination's alpha, and must do so over the same width. Black light with
 * an alpha draws such a stencil: it goes on as the draws that use it do. */
static int edge_kind(const Sprite *p, int axis, const EdgeLine *e,
                     const float *vc, int backdrop) {
  float strength;
  if (!e)
    return EDGE_KEEP;
  strength = edge_strength(p, vc);
  if (e->most * strength < SIXTEENTHS) { /* clear: nothing to continue */
    if (!backdrop || (vc[3] >= 1 && (e->most < SIXTEENTHS || !is_light(p) ||
                                     vc[0] + vc[1] + vc[2] >= 1)))
      return EDGE_KEEP;
    return vc[3] < 1 || e->spread <= SPREAD || LEN(p, axis) < 2 ? EDGE_HOLD
                                                                : EDGE_MIRROR;
  }
  if (e->spread * strength <= SPREAD)
    return EDGE_HOLD;
  return !(e->flags & EDGE_WIDE) && !(backdrop && (is_light(p) || (e->flags & EDGE_WHITE))) ? EDGE_KEEP
         : LEN(p, axis) > 1 ? EDGE_MIRROR
                            : EDGE_HOLD;
}

/* Vertex colour emit_sprite's SHADE or TINT(bytes) gives, 128 = 1.0. */
static void tint(Transform *pose, const u8 *bytes, float *out) {
  int k;
  for (k = 0; k < 4; k++)
    out[k] = pose->world.rgba.v[k] * (bytes ? bytes[k] : 128);
}

/* The plan for one sprite. out[k] is -1 inside the native range on axis k,
 * else the side (0 low, 1 high) a piece lies beyond; reach[k][side] is how
 * far, in local units, 0 for a side that is not extended. */
typedef struct {
  int reach[2][2];
  int line[2][2];     /* texture line the clamp repeats on each side */
  int inset[2][2];    /* lines of border the pieces cover on each side */
  int mirror[2][2];   /* continue in mirror image instead of the clamp */
} Plan;

static void copy_color(Sprite *p, const u8 *from) {
  p->color[0] = from[0];
  p->color[1] = from[1];
  p->color[2] = from[2];
  p->color[3] = from[3];
}

/* Mode 2: the ramp runs along axis ramp_axis(b). ramp[0], the low corners,
 * is the second colour m[4..7] unless reversed; is `side`'s end that one? */
#define RAMP_AXIS(b) (((b) & B_ALONGX) ? 0 : 1)
#define SECOND_END(b, side) ((side) ? ((b) & B_REVERSE) != 0 : ((b) & B_REVERSE) == 0)

/* How a piece is laid out along one axis. */
enum { FIT, HOLD, MIRROR };

/* Point axis k's source at copy `copy` of the mirrored texture, counted from
 * the native edge on side `side`, `size` texels deep. Odd copies run the
 * native way again. Each fold shows its texel once: many pictures end in a
 * faint border line, which would otherwise double. inset: border lines left
 * out at the low and the high side. Insets are bytes, so a last copy that
 * lies wholly within the native ones shows its own nearest texel. */
static void mirror_source(Sprite *p, const Sprite *src, int k, int side,
                          int copy, int size, const int *inset) {
  u32 b = src->b;
  int flip = (b & B_FLIP(k)) != 0, turned = !(copy & 1);
  int first = (SRC(src, k) & 511) + inset[flip];
  int last = (SRC(src, k) & 511) + LEN(src, k) - inset[!flip];
  int low = first, high = last - 1; /* the native clamp */
  /* The texel at the copy's near side: an even copy starts where the
   * previous one ended. */
  int from_high = side ^ flip ^ !turned;
  int start = from_high ? last - 1 - size : first + 1;
  SET_SRC(p, k, (SRC(src, k) & ~511) | start);
  p->b &= ~B_FLIP(k);
  if (flip ^ turned)
    p->b |= B_FLIP(k);
  if (B_MODE(p->b) == 1) {
    int end = start + size;
    p->m[4 + 2 * k] = low > start ? low - start : 0;
    p->m[5 + 2 * k] = high < end - 1 ? end - high : 1;
  }
}

/* The sprites that the pieces of one picture come to. */
#define DRAWN 256
static Icon drawn[DRAWN];
static Transform drawn_at[DRAWN];
static int ndrawn;

/* Position one piece along every axis. A mirrored axis goes out in copies of
 * the native length. */
static void place(Icon *s, Transform *pose, const Sprite *src,
                  const int *out, const Plan *plan, const int *how) {
  Sprite *p = &s->image;
  int start[2], len[2], unit[2], k, n[2], i[2];
  for (k = 0; k < 2; k++) {
    if (out[k] < 0) {
      start[k] = POS(src, k);
      len[k] = LEN(src, k);
      n[k] = 1;
    } else {
      const int *inset = plan->inset[k];
      len[k] = plan->reach[k][out[k]];
      start[k] = out[k] ? POS(src, k) + LEN(src, k) - inset[1]
                        : POS(src, k) + inset[0] - len[k];
      unit[k] = LEN(src, k) - inset[0] - inset[1] - 1;
      n[k] = how[k] == MIRROR ? (len[k] + unit[k] - 1) / unit[k] : 1;
    }
  }
  for (i[1] = 0; i[1] < n[1]; i[1]++)
    for (i[0] = 0; i[0] < n[0]; i[0]++) {
      for (k = 0; k < 2; k++) {
        /* A split axis goes out in pieces from the shared edge. */
        int size = len[k], from = start[k];
        if (n[k] > 1) {
          int done = unit[k] * i[k];
          size = len[k] - done > unit[k] ? unit[k] : len[k] - done;
          from = out[k] ? start[k] + done : start[k] + len[k] - done - size;
        }
        SET_POS(p, k, from);
        SET_LEN(p, k, size);
        if (out[k] >= 0 && how[k] == HOLD)
          p->m[5 + 2 * k] = size;
        if (out[k] >= 0 && how[k] == MIRROR)
          mirror_source(p, src, k, out[k], i[k], size, plan->inset[k]);
      }
      if (ndrawn < DRAWN) {
        drawn[ndrawn] = *s;
        drawn_at[ndrawn] = *pose;
      }
      ndrawn++;
    }
}

/* Draw the piece beyond the native quad that `out` names (see Plan). */
static void piece(Icon *src, Transform *pose, const int *out,
                  const Plan *plan) {
  Icon s = *src;
  Sprite *p = &s.image;
  const Sprite *o = &src->image;
  u32 b = o->b;
  int mode = B_MODE(b), k, how[2] = {FIT, FIT};
  int ramp = mode == 2 ? RAMP_AXIS(b) : -1;
  if (b & B_SOLID) {
    /* A ramp held beyond its end becomes that end's colour, flat. SHADE
     * keeps its own tint bit. */
    if (ramp >= 0 && out[ramp] >= 0) {
      int second = SECOND_END(b, out[ramp]);
      p->b = (b & ~0x300u) | (second ? B_TINT : 0u);
      if (second)
        copy_color(p, o->m + 4);
    }
    place(&s, pose, o, out, plan, how);
    return;
  }
  for (k = 0; k < 2; k++)
    if (out[k] >= 0 && plan->mirror[k][out[k]])
      how[k] = MIRROR;
  if (ramp >= 0 && out[ramp] < 0 && how[!ramp] == MIRROR) {
    /* A mirrored texture keeps the ramp as it is. */
    place(&s, pose, o, out, plan, how);
    return;
  }
  if (ramp >= 0 && out[ramp] < 0) {
    /* The ramp goes on beside the held line: a source one line wide, which
     * bake_pieces stretches. */
    int a = !ramp;
    SET_SRC(p, a, (SRC(o, a) & ~511) | plan->line[a][out[a]]);
    place(&s, pose, o, out, plan, how);
    return;
  }
  /* Everything else becomes mode 1: REGION_REPEAT continues a repeating
   * axis, a one-line REGION_CLAMP holds each even axis that is out, a
   * mirrored one brings its own source, and an axis inside keeps the native
   * clamp (mode 0 and 2 clamp to [first, last - 1]: insets 0 and 1). The
   * flat colour is SHADE, so a ramp end's colour moves into color[]. */
  if (ramp >= 0) {
    if (SECOND_END(b, out[ramp])) {
      copy_color(p, o->m + 4);
      b |= B_TINT;
    } else
      b &= ~B_TINT; /* NEUTRAL end */
  }
  for (k = 0; k < 2; k++) {
    if (mode == 1 && (b & B_REPEAT(k))) {
      if (out[k] >= 0) {
        int first = SRC(o, k) & 511, flip = (b & B_FLIP(k)) != 0;
        int from = out[k] ^ flip ? first + LEN(o, k)
                                 : first - plan->reach[k][out[k]];
        SET_SRC(p, k, (SRC(o, k) & ~511) | (from & 511));
      }
      continue;
    }
    if (how[k] == MIRROR)
      b &= ~B_REPEAT(k); /* mirror_source sets the source and insets */
    else if (out[k] >= 0) {
      SET_SRC(p, k, (SRC(o, k) & ~511) | plan->line[k][out[k]]);
      p->m[4 + 2 * k] = 0;
      b &= ~B_REPEAT(k);
      how[k] = HOLD;
    } else if (mode != 1) {
      p->m[4 + 2 * k] = 0;
      p->m[5 + 2 * k] = 1;
      b &= ~B_REPEAT(k);
    }
  }
  p->b = (b & ~0x300u) | 0x100u;
  place(&s, pose, o, out, plan, how);
}

/* Screen footprint of local point (x, y): transform_point's sums, in its
 * order. This runs thousands of times a frame, so without the call. */
static void at(Transform *pose, float x, float y, float *gx, float *gy) {
  *gx = x * pose->world.m.f[0][0] + y * pose->world.m.f[1][0] +
        pose->world.m.f[3][0];
  *gy = x * pose->world.m.f[0][1] + y * pose->world.m.f[1][1] +
        pose->world.m.f[3][1];
}

/* Least and greatest of four numbers. */
static void range4(const float *v, float *lo, float *hi) {
  int i;
  *lo = *hi = v[0];
  for (i = 1; i < 4; i++) {
    *lo = v[i] < *lo ? v[i] : *lo;
    *hi = v[i] > *hi ? v[i] : *hi;
  }
}

/* Row span of polygon (x, y) at screen row `row`; 0 when it misses it. */
static int span4(const float *x, const float *y, float row, float *lo,
                 float *hi) {
  int i, found = 0;
  for (i = 0; i < 4; i++) {
    int j = (i + 1) & 3;
    float t, xs;
    if ((y[i] > row) == (y[j] > row) && y[i] != row)
      continue;
    t = y[j] == y[i] ? 0 : (row - y[i]) / (y[j] - y[i]);
    xs = x[i] + (x[j] - x[i]) * t;
    if (!found || xs < *lo)
      *lo = xs;
    if (!found || xs > *hi)
      *hi = xs;
    found = 1;
  }
  return found;
}

/* GS units by which a turned layer's edge may show inside the 4:3 window, in
 * a corner, and still be continued. */
#define SLACK 16.0f
/* The dialogue band hides the rows below this one. A side edge that enters
 * the 4:3 window only there is a cut too. */
#define SHOWN_BOTTOM (WIDE_CENTRE + 68.0f)
#define JOIN 2.0f /* GS units between two corners that meet */

/* Does polygon (x, y) overlap the window by more than `eps`? Separating axes:
 * the window's own two, then the parallelogram's two edge normals. */
static int overlaps(const float *x, const float *y, float left, float right,
                    float top, float bottom, float eps) {
  float wx[4] = {left, right, right, left}, wy[4] = {top, top, bottom, bottom};
  for (int side = 0; side < 4; side++) {
    float nx = side, ny = 1 - side, a[4], b[4], a0, a1, b0, b1, e = eps;
    if (side > 1) {
      nx = -(y[side - 1] - y[side - 2]), ny = x[side - 1] - x[side - 2];
      e *= sqrtf(nx * nx + ny * ny);
    }
    for (int i = 0; i < 4; i++)
      a[i] = nx * x[i] + ny * y[i], b[i] = nx * wx[i] + ny * wy[i];
    range4(a, &a0, &a1);
    range4(b, &b0, &b1);
    if (a1 <= b0 + e || a0 >= b1 - e)
      return 0;
  }
  return 1;
}
/* The 4:3 window less SLACK at both sides, down to row `bottom`. */
static int touches_43(const float *x, const float *y, float bottom) {
  return overlaps(x, y, WIDE_INNER_LEFT + SLACK, WIDE_INNER_RIGHT - SLACK,
                  WIDE_CENTRE - WIDE_HALFY, bottom, 0);
}

/* Local rectangle [x0, x1] x [y0, y1] on screen, corners in drawing order. */
static void footprint(Transform *pose, float x0, float y0, float x1, float y1,
                      float *x, float *y) {
  int i;
  for (i = 0; i < 2; i++) {
    float *c = i ? y : x;
    float l = x0 * pose->world.m.f[0][i], r = x1 * pose->world.m.f[0][i];
    float t = y0 * pose->world.m.f[1][i], b = y1 * pose->world.m.f[1][i];
    float o = pose->world.m.f[3][i];
    c[0] = l + t + o;
    c[1] = r + t + o;
    c[2] = r + b + o;
    c[3] = l + b + o;
  }
}

/* The footprint of the picture in draw `tag`. */
static void laid_at(const Tag *tag, float *x, float *y) {
  const DrawPacket *q = (const DrawPacket *)tag->packet;
  const Sprite *o = q->p;
  footprint(q->t, o->cx, o->cy, o->cx + o->u, o->cy + o->v, x, y);
}

/* An edge flatter than 1 in 5 is a top or bottom edge: all rows count. */
#define LEVEL 25

/* The corners at the ends of side `side` of axis k, in footprint's order: 0
 * (x0,y0) 1 (x1,y0) 2 (x1,y1) 3 (x0,y1). */
static const int ends[2][2][2] = {{{0, 3}, {1, 2}}, {{0, 1}, {3, 2}}};

/* The baker sets this for light in the files it names: there a level edge that
 * 4:3 has behind the message window only is a cut too. */
static int above_box;

/* Is the native edge on side `side` of axis k a cut? Its part on the
 * window rows lies beyond one 4:3 border, give or take SLACK, or it misses
 * the rows. *bottom_row is the last row that counts. */
static int hidden(const float *x, const float *y, int k, int side,
                  float *bottom_row) {
  int i = ends[k][side][0], j = ends[k][side][1];
  float t0 = 0, t1 = 1, a, b;
  float top = WIDE_CENTRE - WIDE_HALFY, bottom;
  float across = x[i] - x[j], down = y[i] - y[j];
  if (above_box || LEVEL * down * down >= across * across)
    bottom = SHOWN_BOTTOM;
  else
    bottom = WIDE_CENTRE + WIDE_HALFY;
  *bottom_row = bottom;
  if (y[i] != y[j]) {
    float ta = (top - y[i]) / (y[j] - y[i]), tb = (bottom - y[i]) / (y[j] - y[i]);
    if (ta > tb) {
      float t = ta;
      ta = tb;
      tb = t;
    }
    t0 = ta > 0 ? ta : 0;
    t1 = tb < 1 ? tb : 1;
    if (t0 > t1)
      return 1;
  } else if (y[i] < top || y[i] > bottom)
    return 1;
  a = x[i] + (x[j] - x[i]) * t0;
  b = x[i] + (x[j] - x[i]) * t1;
  return (a >= WIDE_INNER_RIGHT - SLACK && b >= WIDE_INNER_RIGHT - SLACK) ||
         (a <= WIDE_INNER_LEFT + SLACK && b <= WIDE_INNER_LEFT + SLACK);
}

/* Is the edge a side of something narrow and not its cut end? Two of: it faces
 * up or down, it is the longer side, it would need more than one more copy.
 * The sides of a beam's outer end, a spark or an upright bar lie beyond the
 * border too. Not asked of plain fills. */
static int is_flank(const float *x, const float *y, int k, int reach,
                    int len) {
  int i = k ? 1 : 3, j = k ? 3 : 1; /* the edge runs 0 to i, axis k 0 to j */
  float across = x[i] - x[0], down = y[i] - y[0];
  float w = x[j] - x[0], h = y[j] - y[0];
  return (down * down < across * across) + (reach > len) +
             (across * across + down * down >= w * w + h * h) >=
         2;
}

/* Window rows sampled, 8 lines apart, how many of them lie above the dialogue
 * band, and how many of those a picture must cover at one border to count as
 * a backdrop. */
#define SPAN_ROWS 29
#define SHOWN_ROWS 23
#define MOST_ROWS 20

/* Does the 4:3 border cut a layer that 16:9 should continue? See the top. 2
 * when the layer spans the whole width on a row, or is a backdrop at one
 * border; it may then end up to SLACK short of the border. 1 for light, 3
 * for a picture, of which only art that runs straight out goes on.
 * The layer's own middle row is looked at first: a sweep line of a few rows
 * can fall between the sampled ones. */
static int crosses(const Sprite *p, const float *x, const float *y) {
  int row, any = 0, left = 0, right = 0;
  float low, high, top, bottom;
  range4(x, &low, &high);
  range4(y, &top, &bottom);
  /* Most sprites lie clear of both borders. */
  if ((low > WIDE_INNER_LEFT + SLACK && high < WIDE_INNER_RIGHT - SLACK) ||
      high <= WIDE_INNER_LEFT + 0.5f || low >= WIDE_INNER_RIGHT - 0.5f)
    return 0;
  for (row = -1; row < SPAN_ROWS; row++) {
    float lo, hi, line = WIDE_CENTRE - WIDE_HALFY + 8 * row;
    int l, h;
    if (row < 0) {
      line = (y[0] + y[2]) * 0.5f;
      if (line < WIDE_CENTRE - WIDE_HALFY || line > WIDE_CENTRE + WIDE_HALFY)
        continue;
    }
    if (line < top || line > bottom || !span4(x, y, line, &lo, &hi))
      continue;
    l = lo <= WIDE_INNER_LEFT + 0.5f && hi > WIDE_INNER_LEFT + 0.5f;
    h = hi >= WIDE_INNER_RIGHT - 0.5f && lo < WIDE_INNER_RIGHT - 0.5f;
    if (l && h)
      return 2;
    any |= l || h;
    if (row < 0 || row >= SHOWN_ROWS)
      continue;
    left += lo <= WIDE_INNER_LEFT + SLACK && hi > WIDE_INNER_LEFT + SLACK;
    right += hi >= WIDE_INNER_RIGHT - SLACK && lo < WIDE_INNER_RIGHT - SLACK;
  }
  return left >= MOST_ROWS || right >= MOST_ROWS ? 2
         : !any                                  ? 0
         : is_light(p)                           ? 1
                                                 : 3;
}

/* The texture line shown at side `side` of axis k, and the range it covers
 * across that axis, across[0] to across[1] - 1. */
static int edge_line(const Sprite *p, int k, int side, int *across) {
  u32 b = p->b;
  int o = !k, first = SRC(p, k) & 511, last = first + LEN(p, k);
  int low = first, high = last - 1, flip = (b & B_FLIP(k)) != 0;
  across[0] = SRC(p, o) & 511;
  across[1] = across[0] + LEN(p, o);
  if (B_MODE(b) == 1 && !(b & B_REPEAT(k))) {
    low = first + p->m[4 + 2 * k];
    high = last - p->m[5 + 2 * k];
  }
  if (B_MODE(b) == 1 && !(b & B_REPEAT(o))) {
    across[0] += p->m[4 + 2 * o];
    across[1] -= p->m[5 + 2 * o] - 1;
  }
  return side ^ flip ? high : low;
}

/* Vertex colour at side `side` of axis k. */
static void edge_tint(const Sprite *p, Transform *pose, int k, int side,
                      float *vc) {
  u32 b = p->b;
  if (B_MODE(b) != 2)
    tint(pose, b & B_TINT ? p->color : 0, vc);
  else /* the ramp runs along the edge, or ends there */
    tint(pose, RAMP_AXIS(b) == k && SECOND_END(b, side) ? p->m + 4 : 0, vc);
}

#define BORDER 2     /* lines of border looked behind */
#define DEEP 24      /* the same in a backdrop, for a straight cut only: */
#define DEEP_PART 0.6f /* the first line of art shows on this share of it */
#define ODD 8        /* percent of the art's brightness a last line is off by */
#define BORDER_STEP (96 * SIXTEENTHS) /* summed colour change: a border */
#define RUN_BORDER 6 /* even lines looked behind for streaks, in a backdrop */
#define END_BORDER 8 /* empty lines round the cut end of something long: */
#define END_LONG 5   /* so many times its width, */
#define END_WIDE 48  /* and that not a rope's */

/* Does the art close within the picture, as a ring does that just touches
 * both sides of axis k? Its last lines show a short stretch that widens
 * inward, on both sides alike. Mirrored, it would be a second ring. */
#define CLOSES_PART 0.6f /* share of the line that the stretch spans, at most */
#define CLOSES_MORE 0.12f /* what it gains an eighth of the way in, at least */
#define CLOSES_WIDE 0.3f  /* and what it spans there: not an arc of lightning */
static int closes(Renderer *r, Icon *s, int k) {
  const Sprite *p = &s->image;
  int across[2], side, first = SRC(p, k) & 511, len = LEN(p, k);
  for (side = 0; side < 2; side++) {
    int line = edge_line(p, k, side, across), all = across[1] - across[0];
    int in = line < first + len / 2 ? 1 : -1, i, lit = 0;
    const EdgeLine *e = 0;
    for (i = 0; i <= BORDER && !lit; i++) {
      e = read_edge(r, s, k, line + in * i, across[0], across[1]);
      lit = e ? e->lit : 0;
    }
    /* Of a flat streak the long sides only look so. */
    if (!lit || lit > CLOSES_PART * all || 2 * len < all)
      return 0;
    line += in * (len / 8);
    e = read_edge(r, s, k, line, across[0], across[1]);
    if (!e || e->lit < lit + CLOSES_MORE * all || e->lit < CLOSES_WIDE * all)
      return 0;
  }
  return 1;
}

/* Is a backdrop with an even last line one of stripes along that line? Then
 * the lines behind it get both lighter and darker. Returns the line to go on
 * from, counted inwards, or -1. */
#define STRIPE (32 * SIXTEENTHS) /* summed colour that makes one */
static int stripes(Renderer *r, Icon *s, int k, int line, int in, int from,
                   int to) {
  const EdgeLine *e = read_edge(r, s, k, line, from, to);
  int mean = e ? e->mean : 0, up = 0, down = 0;
  int i, start = -1;
  for (i = 1; i <= DEEP; i++) {
    e = read_edge(r, s, k, line + in * i, from, to);
    if (!e || e->spread > SPREAD)
      return -1;
    if (e->mean > mean)
      up += e->mean - mean;
    else
      down += mean - e->mean;
    mean = e->mean;
    if (start < 0 && up + down > STRIPE / 2)
      start = i > BORDER ? i : 0;
  }
  return up > STRIPE && down > STRIPE ? start : -1;
}

/* Choose how side `side` of axis k goes on, and from which texture line. Some
 * pictures have a border: an even or clear line or two round the art. Held,
 * it would fill the margin; the art behind it is continued instead, from
 * *inset lines in, deep at most. The border is told from the texture alone,
 * so a layer that fades keeps its choice. */
static int edge_plan(Renderer *r, Icon *s, int k, int side, const float *vc,
                     int backdrop, int deep, int *line, int *inset) {
  const Sprite *p = &s->image;
  int across[2], i, kind, in, first = SRC(p, k) & 511, flat = 1;
  /* The first line of the art is half border when filtered. */
  int half = 0, sheer;
  const EdgeLine *e;
  int mean;
  *inset = 0;
  *line = edge_line(p, k, side, across);
  e = read_edge(r, s, k, *line, across[0], across[1]);
  kind = edge_kind(p, k, e, vc, backdrop);
  if (!e || LEN(p, k) < 8 || (*line != first && *line != first + LEN(p, k) - 1))
    return kind;
  if (backdrop && is_light(p) && closes(r, s, k))
    return EDGE_CLOSED;
  mean = e->mean;
  sheer = (e->flags & EDGE_SHEER) || vc[3] < 120;
  half = deep > BORDER && !sheer;
  in = *line == first ? 1 : -1;
  if (e->spread > SPREAD) {
    /* A last line dimmer than the art, filtered against nothing, or brighter
     * would show as a seam where the mirror image folds. */
    const EdgeLine *next = read_edge(r, s, k, *line + in, across[0], across[1]);
    int near = next ? next->mean : 0, far;
    int off = near > mean ? near - mean : mean - near;
    if (kind == EDGE_KEEP || !next || off * 100 < ODD * near ||
        (sheer && mean > 2 * off)) /* the overlap would show */
      return kind;
    next = read_edge(r, s, k, *line + 2 * in, across[0], across[1]);
    far = next ? next->mean : 0;
    if (next && off > 3 * (far > near ? far - near : near - far)) {
      *inset = 1 + half;
      *line += in * *inset;
    }
    return kind;
  }
  if (LEN(p, k) < 4 * deep)
    deep = BORDER;
  if (deep > BORDER) {
    i = stripes(r, s, k, *line, in, across[0], across[1]);
    if (i >= 0) {
      *inset = i;
      *line += in * i;
      return EDGE_MIRROR;
    }
  }
  for (i = 1; i <= deep && flat; i++) {
    int change, inner;
    e = read_edge(r, s, k, *line + in * i, across[0], across[1]);
    if (!e)
      return kind;
    inner = edge_kind(p, k, e, vc, backdrop);
    change = e->mean > mean ? e->mean - mean : mean - e->mean;
    flat = i < BORDER || e->spread <= SPREAD;
    if (inner != EDGE_KEEP &&
        (e->spread > 3 * SPREAD || (i <= BORDER && change > BORDER_STEP) ||
         (i <= RUN_BORDER && change > STRIPE && !is_light(p))) &&
        (i <= BORDER || e->lit >= DEEP_PART * (across[1] - across[0]))) {
      i += half;
      *inset = i;
      *line += in * i;
      return inner;
    }
  }
  return kind;
}

/* Does the art run straight out of the picture at source line `line`, the one
 * at side `side` of axis k? Then the lines behind it show the same, as in
 * speed lines and beams that end where 4:3 no longer looks. */
#define RUN_WIDE 24 /* texels: a rope or a gun barrel is not a pattern */
#define RUN_LONG 128 /* GS units the picture must run: not a unit's limb */
#define RUN_DEEP 16
#define RUN_ALIKE 0.9f
#define RUN_LIT 16 /* light: texels it must span instead of half the line, */
#define RUN_LIT_ALIKE 0.75f /* and its likeness: a beam's core flickers */
static int runs_out(Renderer *r, Icon *s, int k, int side, int line,
                    const float *vc, int trunk) {
  const Sprite *p = &s->image;
  int across[2], i, n;
  int first = SRC(p, k) & 511, deep = LEN(p, k) / 4;
  u8 shade[KEPT];
  const EdgeLine *e;
  float ma = 0, mb = 0, aa = 0, bb = 0, ab = 0;
  int light = is_light(p);
  float alike = light ? RUN_LIT_ALIKE : RUN_ALIKE;
  /* Black light draws a stencil: its alpha is what later draws show. */
  float strength = light && vc[0] + vc[1] + vc[2] < 1 ? vc[3] / 128.0f
                                                      : edge_strength(p, vc);
  edge_line(p, k, side, across);
  e = read_edge(r, s, k, line, across[0], across[1]);
  if (!e || deep < 4 || (light ? e->lit < RUN_LIT : !(e->flags & EDGE_WIDE)) ||
      across[1] - across[0] < RUN_WIDE ||
      e->most * strength < SIXTEENTHS)
    return 0;
  if (deep > RUN_DEEP)
    deep = RUN_DEEP;
  if (trunk) /* it bends and tapers: just sawn off, not the tips of fins */
    deep = 4;
  n = e->count;
  for (i = 0; i < n; i++)
    shade[i] = e->shade[i];
  line += line < first + LEN(p, k) / 2 ? deep : -deep;
  e = read_edge(r, s, k, line, across[0], across[1]);
  if (!e || e->count != n)
    return 0;
  for (i = 0; i < n; i++) {
    ma += shade[i];
    mb += e->shade[i];
  }
  ma /= n;
  mb /= n;
  for (i = 0; i < n; i++) {
    float a = shade[i] - ma, b = e->shade[i] - mb;
    aa += a * a;
    bb += b * b;
    ab += a * b;
  }
  return ab > 0 && ab * ab >= alike * alike * aa * bb;
}

/* Does the picture show anything at side `side` of axis k and at no other?
 * Rays that spread from a point do, and that side is their cut end however
 * the picture is turned or squeezed. Mirrored, they would narrow again. */
#define SOLE_LONG 255 /* longer ones are beams and masks for them */
#define SOLE_PART 16 /* one part in so many may be lit at the others */
static int sole_edge(Renderer *r, Icon *s, Transform *pose, const float *x,
                     const float *y, int k, int side) {
  float vc[4];
  int i = k ? 1 : 3, across[2];
  float wide = x[i] - x[0], down = y[i] - y[0];
  int len = LEN(&s->image, k);
  if (len > SOLE_LONG || 2 * len < 3 * LEN(&s->image, !k) ||
      LEVEL * down * down < wide * wide) /* it leaves over the top or bottom */
    return 0;
  for (i = 0; i < 4; i++) {
    int line = edge_line(&s->image, i >> 1, i & 1, across);
    const EdgeLine *e = read_edge(r, s, i >> 1, line, across[0], across[1]);
    if (!e || (i == 2 * k + side
                   ? !(e->flags & EDGE_WIDE)
                   : e->lit * SOLE_PART > across[1] - across[0]))
      return 0;
  }
  edge_tint(&s->image, pose, k, side, vc);
  return runs_out(r, s, k, side, edge_line(&s->image, k, side, across), vc, 0);
}

/* Draw how the rays of such a picture go on: its last line again and again, a
 * little wider each time, by what it widens within the picture. */
#define RAY_STEP 6 /* lines at a time, */
#define RAY_STEPS 12 /* or more than that in so many steps */
static void spread_rays(Renderer *r, Icon *s, Transform *pose, const int *out,
                        Plan *plan, int k, int side) {
  const Sprite *p = &s->image;
  int o = !k, across[2], half = LEN(p, k) / 2, d, i;
  int need = plan->reach[k][side];
  int step = need > RAY_STEP * RAY_STEPS ? need / RAY_STEPS + 1 : RAY_STEP;
  int line = edge_line(p, k, side, across);
  const EdgeLine *e = read_edge(r, s, k, line, across[0], across[1]);
  float a = 2 * e->first, lit = e->lit, wider, centre;
  Transform next;
  line += line < (SRC(p, k) & 511) + half ? half : -half;
  e = read_edge(r, s, k, line, across[0], across[1]);
  wider = e && e->lit < lit ? (lit - e->lit) / (half * lit) : 0;
  centre = wider > 0 ? a - (a - 2 * e->first) / (half * wider) : 0;
  if (p->b & B_FLIP(o))
    centre = LEN(p, o) - centre;
  centre += POS(p, o);
  plan->reach[k][side] = step;
  for (d = 0; d < need; d += step) {
    float grow = (d + step / 2) * wider;
    copy_transform(&next, pose);
    for (i = 0; i < 2; i++) {
      float *m = &next.world.m.f[0][i];
      m[12] += (side ? d : -d) * m[4 * k] - centre * grow * m[4 * o];
      m[4 * o] *= 1 + grow;
    }
    piece(s, &next, out, plan);
  }
  plan->reach[k][side] = 0; /* no corners */
}

/* Has the script itself laid another picture against the edge on side `side`
 * of axis k, one that reaches the output border? Backdrops made of tiles run
 * on by themselves; a continuation would draw over the next tile, or under
 * it leave an alpha it must not have. */
static int joined(const WideShot *view, const Sprite *p, const float *x,
                  const float *y, int k, int side) {
  int i = ends[k][side][0], j = ends[k][side][1], c;
  float mx = (x[i] + x[j]) * 0.5f, my = (y[i] + y[j]) * 0.5f;
  float sx = (x[0] + x[2]) * 0.5f - mx, sy = (y[0] + y[2]) * 0.5f - my;
  float across = x[i] - x[j], down = y[i] - y[j];
  Tag *tag;
  if (!view->bin)
    return 0;
  for (tag = view->bin->head.next; tag != &view->bin->tail; tag = tag->next) {
    DrawPacket *q = (DrawPacket *)tag->packet;
    const Sprite *o = q->p;
    float ox[4], oy[4], lo, hi;
    int met = 0;
    if (o->a != 0 || (o->b & 0x80000000u) || o->m[0] != p->m[0] ||
        o->m[1] != p->m[1] || B_TRIANGLE(o->b))
      continue;
    at(q->t, o->cx + o->u * 0.5f, o->cy + o->v * 0.5f, &lo, &hi);
    if ((lo - mx) * sx + (hi - my) * sy >= 0)
      continue; /* on this picture's own side, or the picture itself */
    laid_at(tag, ox, oy);
    for (c = 0; c < 4; c++) {
      float dx = ox[c] - x[i], dy = oy[c] - y[i];
      float ex = ox[c] - x[j], ey = oy[c] - y[j];
      if (dx * dx + dy * dy < JOIN * JOIN)
        met |= 1;
      if (ex * ex + ey * ey < JOIN * JOIN)
        met |= 2;
    }
    if (met != 3)
      continue;
    if (down * down >= across * across) {
      range4(ox, &lo, &hi);
      if (sx > 0 ? lo <= WIDE_OUTER_LEFT(view) : hi >= WIDE_OUTER_RIGHT(view))
        return 1;
    } else {
      range4(oy, &lo, &hi);
      if (sy > 0 ? lo <= WIDE_CENTRE - WIDE_HALFY : hi >= SHOWN_BOTTOM)
        return 1;
    }
  }
  return 0;
}

/* The next draw after `tag` in the bin that shows a plain picture with p's
 * blend from p's picture page, p itself left out. */
static const Sprite *alike(const WideShot *view, Tag **tag, const Icon *s) {
  const Sprite *p = &s->image;
  for (*tag = (*tag)->next; *tag != &view->bin->tail; *tag = (*tag)->next) {
    DrawPacket *q = (DrawPacket *)(*tag)->packet;
    const Sprite *o = q->p;
    if (o == p || o->a != 0 || (o->b & 0x80000000u) || o->m[0] != p->m[0] ||
        o->m[1] != p->m[1] || o->m[3] != p->m[3] || B_TRIANGLE(o->b) ||
        (o->b & B_SOLID) || ((const Icon *)o)->bank != s->bank)
      continue;
    return o;
  }
  return 0;
}

/* Is picture s, which crosses one 4:3 border, one half of a strip that spans
 * the whole width? The other half lies right beside it in the texture too,
 * meets it and crosses the other border at the same height. */
#define HALF_ROWS 0.8f /* rows the halves share, of the higher one's */
#define STRIP_WIDE 320 /* texels across both: not two puffs of a sheet */
static int half_of_strip(const WideShot *view, const Icon *s, const float *x,
                         const float *y) {
  const Sprite *p = &s->image, *o;
  Tag *tag;
  float x0, x1, y0, y1, ox[4], oy[4];
  if (!view->bin)
    return 0;
  range4(x, &x0, &x1);
  range4(y, &y0, &y1);
  tag = (Tag *)&view->bin->head;
  while ((o = alike(view, &tag, s)) != 0) {
    float a, b, c, d, shared, high;
    if (o->dv != p->dv || o->v != p->v || o->m[2] != p->m[2] ||
        (o->du + o->u != p->du && p->du + p->u != o->du) ||
        o->u + p->u < STRIP_WIDE)
      continue;
    laid_at(tag, ox, oy);
    range4(ox, &a, &b);
    range4(oy, &c, &d);
    shared = (d < y1 ? d : y1) - (c > y0 ? c : y0);
    high = d - c > y1 - y0 ? d - c : y1 - y0;
    if (shared >= HALF_ROWS * high && a <= x1 && b >= x0 &&
        (x0 <= WIDE_INNER_LEFT ? b >= WIDE_INNER_RIGHT && a > x0
                               : a <= WIDE_INNER_LEFT && b < x1))
      return 1;
  }
  return 0;
}

/* Is the same picture also laid as a backdrop, its colour ramp the other way?
 * Some washes are one gradient laid twice, face to face. */
static int half_of_wash(const WideShot *view, const Icon *s) {
  const Sprite *p = &s->image, *o;
  Tag *tag;
  float ox[4], oy[4];
  if (!view->bin || B_MODE(p->b) != 2)
    return 0;
  tag = (Tag *)&view->bin->head;
  while ((o = alike(view, &tag, s)) != 0)
    if (o->du == p->du && o->dv == p->dv && o->u == p->u && o->v == p->v &&
        o->m[2] == p->m[2] && B_MODE(o->b) == 2 &&
        ((o->b ^ p->b) & B_REVERSE)) {
      laid_at(tag, ox, oy);
      if (crosses(o, ox, oy) == 2)
        return 1;
    }
  return 0;
}

/* Is picture s the last on side `side` (0 left, 1 right) of a row of the same
 * picture, one beside the other, that spans the 4:3 width? *dx, *dy: the step
 * to the next place on that side. */
#define ROW_GAP 1.1f /* step over width, at most */
#define ROW_TILE 96 /* texels each way: a chain or a string of shots ends */
static int end_of_row(const WideShot *view, const Icon *s, const float *x,
                      const float *y, int side, float *dx, float *dy) {
  const Sprite *p = &s->image, *o;
  Tag *tag;
  float x0, x1, ox[4], oy[4], near = 0, far = 0;
  float wide = x[1] - x[0], other = x[2] - x[1], slope;
  int seen = 0, i; /* bit i: one stands i steps in; layers may repeat it */
  if (!view->bin || p->u < ROW_TILE || p->v < ROW_TILE)
    return 0;
  range4(x, &x0, &x1);
  /* The row runs along its own edge: a slanted picture's box is wider. */
  slope = y[1] - y[0];
  if (other * other > wide * wide) {
    wide = other;
    slope = y[2] - y[1];
  }
  slope /= wide;
  wide = wide < 0 ? -wide : wide;
  tag = (Tag *)&view->bin->head;
  while ((o = alike(view, &tag, s)) != 0) {
    float step, down, off;
    if (o->b != p->b || o->u != p->u || o->v != p->v || o->du != p->du ||
        o->dv != p->dv || o->m[2] != p->m[2])
      continue;
    laid_at(tag, ox, oy);
    step = side ? x[0] - ox[0] : ox[0] - x[0];
    down = y[0] - oy[0];
    off = down - (x[0] - ox[0]) * slope;
    for (i = 1; i < 4; i++) {
      float ex = x[i] - ox[i] - (x[0] - ox[0]), ey = y[i] - oy[i] - down;
      if (ex * ex + ey * ey > 1)
        break;
    }
    if (i < 4 || off * 8 > wide || off * -8 > wide)
      continue;
    if (step < 0.5f && step > -0.5f)
      continue; /* this one, or another over it */
    if (step < 0)
      return 0; /* one stands further out */
    i = (int)(step / wide + 0.5f);
    seen |= 1 << (i > 30 ? 30 : i);
    if (!near || step < near) {
      near = step;
      *dy = down;
    }
    far = step > far ? step : far;
  }
  /* At least two, with none missing. */
  if (seen < 6 || ((seen + 2) & seen) || near < wide / ROW_GAP ||
      near > wide * ROW_GAP ||
      (side ? x0 - far > WIDE_INNER_LEFT + SLACK
            : x1 + far < WIDE_INNER_RIGHT - SLACK))
    return 0;
  *dx = side ? near : -near;
  return 1;
}

/* Where a shot with picture k of shots.txt starts. The highest row to keep
 * goes before the lowest. */
static void find_focus(const Sprite *p, Transform *pose, int k, Aim *s) {
  int high = focus_rows[k][0], low = focus_rows[k][1];
  float x, y;
  s->focus = k + 1;
  if (high == FOCUS_FIXED)
    s->layer = low ? AIM_STRETCH : k + 1;
  if (high < FOCUS_FIXED + 21) {
    s->zoom = 1 + (high - FOCUS_FIXED) / 60.0f;
    s->top = low * 0.5f;
    return;
  }
  at(pose, p->cx + p->u / 2, p->cy + 4 * low, &x, &y);
  y -= WIDE_CENTRE - WIDE_HALFY + WIDE_CLEAR;
  if (y > s->top)
    s->top = y;
  at(pose, p->cx + p->u / 2, p->cy + 4 * high, &x, &y);
  y -= WIDE_CENTRE - WIDE_HALFY;
  if (y < s->top)
    s->top = y;
  if (s->top < 0)
    s->top = 0;
  if (s->top > WIDE_TOP_MOST)
    s->top = WIDE_TOP_MOST;
}

/* A new drawing is shown in its place at once. Otherwise the view follows, a
 * quarter of the way each field, so that it does not shake with the figure. */
static void aim_view(Aim *last, const Aim *now, WideShot *view) {
  if (now->figure) {
    float top = last->top;
    int cut = now->figure != last->figure ||
              (now->focus && now->focus != last->focus);
    *last = *now;
    view->layer = now->layer;
    if (!cut)
      last->top = top + (now->top - top) * 0.25f;
  }
  if (last->zoom > 1)
    last->row = WIDE_CENTRE - WIDE_HALFY +
                last->top * last->zoom / (last->zoom - 1);
}
static void aim_zoom(const Aim *aim, float zoom, WideShot *view) {
  view->at.zoom = zoom;
  view->at.shift = 0;
  view->at.lift = zoom == 1 ? 0 : (aim->row - WIDE_CENTRE) * (1 - zoom);
}

/* The shot changes at once where the animation cuts; where the picture fades
 * or slides in or out within one, the change takes SHOT_STEPS fields, as if
 * the camera moved. -1 starts a sequence. */
#define SHOT_STEPS 16
static float shot_zoom(int figure, float zoom) {
  static int step, before;
  float t;
  if (figure < 0)
    step = before = 0;
  else if (figure) {
    step = figure_fades[figure - 1] & FIGURE_FADES_IN ? step + 1 : SHOT_STEPS;
    if (step > SHOT_STEPS)
      step = SHOT_STEPS;
    before = figure;
  } else if (step)
    step = figure_fades[before - 1] & FIGURE_FADES_OUT ? step - 1 : 0;
  t = (float)step / SHOT_STEPS;
  return 1 + (zoom - 1) * t * t * (3 - 2 * t);
}

/* Does the queue show a picture listed in shots.txt? Its face or machine
 * ends in a straight cut at a 4:3 border: held or in mirror image it would be
 * a second one, left alone it shows the cut. The caller then enlarges the
 * whole shot until 4:3's width fills the screen. Only pictures at least
 * FIGURE_WIDE by FIGURE_HIGH texels are listed. The first picture of
 * shots.txt says which rows to show. */
#define FIGURE_WIDE 80
#define FIGURE_HIGH 96
#define FIGURE_CLEAR 16 /* alpha, of 128, up to which it does not count */
static void wide_figure(Renderer *r, const Bin *bins, Aim *s) {
  int stays = 0;
  BinCursor i;
  s->figure = s->focus = s->layer = 0;
  s->top = WIDE_TOP;
  s->zoom = WIDE_ZOOM;
  for (i = 0; i < 1024; i++) {
    const Tag *tag;
    for (tag = bins[i].head.next; tag != &bins[i].tail; tag = tag->next) {
      DrawPacket *q = (DrawPacket *)tag->packet;
      Sprite *p = q->p;
      float x[4], y[4], vc[4], alpha = 0;
      Aim before;
      u32 key;
      int k;
      if (p->a != 0 || (p->b & 0x80000000u) || p->u < FIGURE_WIDE ||
          p->v < FIGURE_HIGH)
        continue;
      for (k = 0; k < 4; k++) { /* one end of it may be clear */
        edge_tint(p, q->t, k >> 1, k & 1, vc);
        if (vc[3] > alpha)
          alpha = vc[3];
      }
      if (alpha < 1)
        continue;
      footprint(q->t, p->cx, p->cy, p->cx + p->u, p->cy + p->v, x, y);
      if (!touches_43(x, y, SHOWN_BOTTOM))
        continue;
      key = picture_key(r, (Icon *)p);
      if (!key)
        continue;
      before = *s;
      for (k = 0; k < FIGURES && !stays; k++)
        if (figure_keys[k] == key) {
          stays = alpha > FIGURE_CLEAR && !(figure_fades[k] & FIGURE_FADES_IN);
          s->figure = k + 1;
        }
      for (k = 0; k < FOCUSES && !s->focus; k++)
        if (focus_keys[k] == key)
          find_focus(p, q->t, k, s);
      /* Where nothing is enlarged, nothing else jumps. */
      if (alpha <= FIGURE_CLEAR && !s->layer)
        *s = before;
      if (stays && s->focus)
        return;
    }
  }
}
