/* Host-only entry for a type-0 draw. Use the same texture-page code and
 * no-DMA upload hooks as the tile renderer. The 64-byte Icon is pointer-free. */
#include <fenv.h>
#pragma STDC FENV_ACCESS ON
#include "tile_replay.c"

_Static_assert(sizeof(Icon) == 64 && sizeof(Vector) == 16, "sprite inputs");

static Vector actual[4];
static int count;

/* Observe the four transformed corners before the sprite overrides Z.
 * Captured EE vertices and GS packets are never supplied to the C side. */
static void observe_corner(Matrix *m, Vector *v) {
  assert(count < 4);
  transform_point(m, v);
  actual[count] = *v;
  count++;
}

#define select_page tracked_page
#define transform_point observe_corner
#include "emit_sprite.c"
#undef transform_point
#undef select_page

_Static_assert(sizeof(ShapeBits) == 1 && sizeof(SurfaceBits) == 1 &&
                   sizeof(SourceBits) == 1,
               "type-0 packed flags");

int play_sprite(const u8 *input, int size, u8 *result, int capacity, int chop) {
  if (size != 64 + 192 + 516 + 32 || capacity != 64 + 516 + 16 + 512)
    return -1;
  Icon icon;
  Transform pose;
  Picture pic;
  _Alignas(16) GsPair buffer[34];
  memcpy(&icon, input, sizeof icon);
  memcpy(&pose, input + 64, sizeof pose);
  memcpy(&r.images, input + 256, sizeof r.images);
  memcpy(&r.palettes, input + 514, sizeof r.palettes);
  memcpy(&pic, input + 772, sizeof pic);
  const u8 key = icon.image.m[3];
  if (!(input[29] & 64)) {
    unsigned bank = icon.bank, group = key & 3, id = (key >> 2) & 15;
    if (bank >= 19 || group >= 2 || id >= 8)
      return -1;
    r.textures[bank].slot[group].pictures[id].info = &pic;
  }
  memset(buffer, 0xa5, sizeof buffer);
  memset(result, 0, capacity);
  count = page_count = 0;
  page_limit = 2;
  lookups = result + 580;
  r.output = buffer + 1;
  fenv_t previous;
  if (fegetenv(&previous))
    return -1;
  if (fesetround(chop ? FE_TOWARDZERO : FE_TONEAREST))
    return -1;
  emit_sprite(&r, &icon.image, &pose);
  if (fesetenv(&previous))
    return -1;
  assert(count == 4 && page_count == (input[29] & 64 ? 0 : 2));
  int len = (r.output - (buffer + 1)) * 16;
  assert(len > 0 && len <= 512);
  for (int i = 0; i < 16; i++) {
    assert(((const u8 *)buffer)[i] == 0xa5);
    assert(((const u8 *)r.output)[i] == 0xa5);
  }
  memcpy(result, actual, 64);
  memcpy(result + 64, &r.images, 258);
  memcpy(result + 322, &r.palettes, 258);
  memcpy(result + 596, buffer + 1, len);
  return len;
}
