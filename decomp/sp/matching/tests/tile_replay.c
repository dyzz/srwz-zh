/* Host adapter for the Python validator. All pointer-free packed inputs
 * have been range checked there. No guest pointer is dereferenced here. */
#include "ak.h"
#include "init_pages.c"
#include "select_page.c"
#include "transform_point.c"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wpointer-to-int-cast"
#include "resource_data.c"
#pragma clang diagnostic pop

_Static_assert(sizeof(TileData) == 36 && sizeof(MapTile) == 8, "map fields");
_Static_assert(sizeof(PageTable) == 258 && sizeof(Picture) == 32,
               "texture fields");
_Static_assert(sizeof(Transform) == 192 && sizeof(GsPair) == 16,
               "packet fields");

static Renderer r;
static u8 *lookups;
static int page_count, page_limit;

int one_page(PageTable *pages, const u8 *q) {
  assert(pages->current < 32 && pages->next < 32);
  assert(q[3] && q[3] <= 32 && !(q[3] & (q[3] - 1)));
  VramPage *p = select_page(pages, q[0], q[1], q[2], q[3]);
  return p - pages->slot;
}

static VramPage *tracked_page(PageTable *pages, u8 bank, u8 group, u8 id,
                              u8 span) {
  assert(page_count < page_limit);
  u8 *record = lookups + 8 * page_count++;
  record[0] = bank;
  record[1] = group;
  record[2] = id;
  record[3] = span;
  int index = one_page(pages, record);
  VramPage *v = &pages->slot[index];
  record[4] = index;
  record[5] = v->valid;
  memcpy(record + 6, &v->address, 2);
  return v;
}

/* DMA texture upload packets are separate from each map draw packet.
 * The matched caller still marks newly occupied pages as valid. */
void upload_pixels(Renderer *dst, VramPage *v, TextureEntry *item) {
  assert(dst == &r && !v->valid && item->info);
}
void upload_colors(Renderer *dst, VramPage *v, u8 **colors) {
  assert(dst == &r && !v->valid);
}

#define select_page tracked_page
#include "emit_mesh.c"
#undef select_page

/* state, sprite, transform, two page tables, TIM2 headers and a complete
 * map block. The grid and the descriptors stay in the same allocation. */
int play_tiles(const u8 *input, int size, u8 *result, int capacity) {
  if (size < 560 + 40 + 192 + 516 + 8 * 32 + 4 || capacity < 1)
    return -1;
  const u8 *in = input;
  MapState state = {0};
  MapSprite sprite = {0};
  Transform pose;
  Picture pictures[8];
  memcpy(&state, in, 528);
  memcpy(&state.bank, in + 532, 28);
  in += 560;
  if (state.bank != 17)
    return -2;
  memcpy(&sprite, in, 32);
  sprite.state = &state;
  memcpy(&sprite.mask, in + 36, 4);
  in += 40;
  memcpy(&pose, in, 192);
  in += 192;
  memcpy(&r.images, in, 258);
  memcpy(&r.palettes, in + 258, 258);
  in += 516;
  memcpy(pictures, in, sizeof pictures);
  in += sizeof pictures;
  for (int j = 0; j < 2; j++)
    for (int i = 0; i < 8; i++)
      r.textures[state.bank].slot[j].pictures[i].info = &pictures[i];
  int length = size - (in - input);
  void *data = malloc(length);
  Maps *maps = calloc(1, sizeof(Maps) + 64 * sizeof(TileMap));
  GsPair *packets = calloc(capacity, 19 * sizeof(GsPair));
  assert(maps && packets && data && in[1] <= 64);
  memcpy(data, in, length);
  read_maps(maps, data);
  state.maps = maps;
  r.output = packets;
  lookups = result + 520;
  page_count = 0;
  page_limit = capacity * 2;
  emit_mesh(&r, &sprite, &pose);
  int length_bytes = (r.output - packets) * 16;
  assert(length_bytes <= capacity * 19 * 16 && !(page_count & 1));
  memcpy(result, &state, 516);
  memcpy(result + 516, &page_count, 4);
  memcpy(result + 520 + page_count * 8, packets, length_bytes);
  free(packets);
  free(maps);
  free(data);
  return length_bytes;
}
