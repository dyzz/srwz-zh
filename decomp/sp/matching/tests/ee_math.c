/* Exercise the portable scalar branch of the same four battle functions.
 * All inputs are small, exactly representable numbers. No emulator is used. */
#include "frame_types.h"
#include <assert.h>
#include <stddef.h>
#include <string.h>

_Static_assert(sizeof(Transform) == 192 && offsetof(Transform, world) == 96,
               "packed transform");
_Static_assert(sizeof(Frame) == 80 && sizeof(SpriteBlock) == 64, "key frame");
_Static_assert(offsetof(KeyScratch, fraction) == 128, "fraction slot");

/* A diagonal matrix of IEEE-754 ones, columns packed into 128-bit words. */
#define UNIT ((Quad)0x3f800000)
const Basis basis = {
    .one.v = {1, 1, 1, 1},
    .identity.col = {UNIT, UNIT << 32, UNIT << 64, UNIT << 96}};

static Matrix quarter_turn(void) {
  Vector cols[4] = {{.v = {0, 1, 0, 0}},
                    {.v = {-1, 0, 0, 0}},
                    {.v = {0, 0, 1, 0}},
                    {.v = {0, 0, 0, 1}}};
  Matrix m;
  memcpy(&m, cols, sizeof m);
  return m;
}

static void pose_tests(void) {
  Sprite image = {.color = {128, 64, 32, 255}};
  Transform p = {0}, c = {0};
  apply_color(&c, &image);
  for (int i = 0; i < 4; i++)
    assert(c.world.rgba.v[i] == image.color[i] / 128.f);
  p.local.m = quarter_turn();
  p.local.scale = (Vector){.v = {2, 3, 1, 1}};
  p.local.translation = (Vector){.v = {5, -11, 4, 0}};
  p.world.rgba = (Vector){.v = {.5f, .25f, 1, 1}};
  p.world.flags.half[1] = 0x80;
  combine_matrix(&p, NULL);
  Transform old = p;
  c.local.m = quarter_turn();
  c.local.scale = (Vector){.v = {-1, 2, 2, 1}};
  c.local.translation = (Vector){.v = {10, 20, 8, 0}};
  c.world.flags.half[0] = 17;
  c.world.flags.half[1] = 0x11;
  combine_matrix(&c, &p);
  assert(!memcmp(&old, &p, sizeof old));
  assert(c.world.rgba.v[0] == .5f && c.world.rgba.v[1] == .125f);
  assert(c.world.flags.half[0] == 17 && c.world.flags.half[1] == 0x91);
  assert(c.local.translation.v[0] == 15 && c.local.translation.v[1] == 9);
  assert(c.local.scale.v[0] == -2 && c.local.scale.v[1] == 6);
  /* Compare with applying the two rotations/scales/translations analytically.
   * Check all columns, including W forced to one by transform_point. */
  for (int x = -5; x <= 5; x++)
    for (int y = -5; y <= 5; y++)
      for (int z = -2; z <= 2; z++) {
        Vector v = {.v = {x, y, z, 17}};
        transform_point(&c.world.m, &v);
        assert(v.v[0] == 5 - 3 * (20 - x));
        assert(v.v[1] == -11 + 2 * (10 - 2 * y));
        assert(v.v[2] == 12 + 2 * z);
        assert(v.v[3] == 1);
      }
}

static void key_tests(void) {
  Keys k = {0};
  k.from = 3;
  k.to = 19;
  k.current.image = (Sprite){.x = -25,
                             .y = 1,
                             .z = 8,
                             .w = 30,
                             .sx = 32,
                             .sy = 64,
                             .rot = -128,
                             .color = {1, 16, 32, 128},
                             .u = 48,
                             .v = -32,
                             .du = 64,
                             .dv = 48,
                             .cx = -8,
                             .cy = 32,
                             .m = {1, 2, 3, 4, 5, 6, 7, 8}};
  k.next.image = (Sprite){.x = 7,
                          .y = 49,
                          .z = -8,
                          .w = 62,
                          .sx = 16,
                          .sy = 96,
                          .rot = 128,
                          .color = {17, 48, 16, 64},
                          .u = 32,
                          .v = 0,
                          .du = 16,
                          .dv = 64,
                          .cx = 8,
                          .cy = 0,
                          .m = {9, 50, 10, 11, 21, 38, 55, 72}};
  k.current.q[4] = 72;
  Frame result = {0};
  for (unsigned flags = 0; flags < 256; flags++) {
    k.current.image.b = flags;
    for (int step = 0; step <= 16; step++) {
      Frame expected = k.current;
      expected.q[4] = result.q[4] = 320;
      Sprite *s = &expected.image;
      if (flags & 4) {
        s->x += 2 * step;
        s->y += 3 * step;
        s->z -= step;
        s->sx -= step;
        s->sy += 2 * step;
        s->rot += 16 * step;
      }
      if (flags & 8) {
        s->color[0] += step;
        s->color[1] += 2 * step;
        s->color[2] -= step;
        s->color[3] -= 4 * step;
        s->m[1] += 3 * step;
      }
      if (flags & 16) {
        s->cx += step;
        s->cy -= 2 * step;
        s->w += 2 * step;
      }
      if (flags & 32) {
        s->u -= step;
        s->v += 2 * step;
        s->du -= 3 * step;
        s->dv += step;
      }
      if (flags & 128)
        for (int i = 4; i < 8; i++)
          s->m[i] += (i - 3) * step;
      blend_key(&k, k.from + step, &result);
      assert(!memcmp(&expected, &result, sizeof result));
    }
  }
  /* For adjacent, repeated and decreasing times copy all five quadwords. */
  for (int d = -1; d <= 1; d++) {
    k.to = k.from + d;
    result.q[4] = 0;
    blend_key(&k, k.from, &result);
    assert(!memcmp(&k.current, &result, sizeof result));
  }
}

int main(void) {
  pose_tests();
  key_tests();
  return 0;
}
