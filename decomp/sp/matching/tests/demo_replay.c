/* Rebuild the EE output from the original packed record and pre-decode RAM.
 * The runner passes the expected result only to the independent comparator. */
#include "ak.h"
#include "decode_demo.c"
#include "demo_target.c"
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

_Static_assert(sizeof(ActionInfo) == 304 && sizeof(DemoAction) == 16 &&
                   sizeof(DemoMember) == 16 && sizeof(DemoPilot) == 32 &&
                   sizeof(DemoTeam) == 16 && sizeof(Demo) == 16,
               "packed structures");

/* Only run the native typed implementation when every array access fits.
 * The fourth target found in one ST record is checked separately with the
 * original EE addresses. Widening the struct would move the split fields. */
static int supported(const Demo *demo, size_t len) {
  const u8 *p = (const u8 *)(demo + 1), *end = (const u8 *)demo + len;
  unsigned counts[2];
  if (len < sizeof(Demo) || demo->actions > 3 || demo->side > 1)
    return 0;
  for (int i = 0; i < 2; i++) {
    if (end - p < (ptrdiff_t)sizeof(DemoTeam))
      return 0;
    counts[i] = ((const DemoTeam *)p)->count;
    p += sizeof(DemoTeam);
    for (int j = 0; j < 8; j++) {
      if (end - p < (ptrdiff_t)sizeof(DemoMember))
        return 0;
      u32 pilots = ((const DemoMember *)p)->pilots;
      p += sizeof(DemoMember);
      if (pilots > 7 || (size_t)(end - p) < pilots * sizeof(DemoPilot))
        return 0;
      p += pilots * sizeof(DemoPilot);
    }
  }
  if ((size_t)(end - p) != demo->actions * sizeof(DemoAction))
    return 0;
  for (int i = 0; i < demo->actions; i++) {
    const DemoAction *a = ((const DemoAction *)p) + i;
    if (a->mode >= 7 || a->sources > 4 || a->selected >= 4)
      return 0;
    int other = !(demo->side ^ demo_modes[a->mode].side);
    u32 hits = a->flags & 0x60 ? counts[other] : a->flags & 8 ? 2 : 1;
    if (hits > 3 || !hits)
      return 0;
    for (u32 k = 0; k < hits; k++)
      if (a->types[k] >= 7)
        return 0;
  }
  return 1;
}

static void store32(u8 *out, u32 val) { memcpy(out, &val, 4); }

int main(void) {
  u32 base, length;
  u8 ctx[4296];
  _Alignas(16) u8 raw[2048];
  Context c = {0};
  if (fread(&base, 4, 1, stdin) != 1 || fread(&length, 4, 1, stdin) != 1 ||
      length > sizeof(raw) || !base || base > 0x2000000 - length ||
      fread(raw, 1, length, stdin) != length ||
      fread(ctx, 1, sizeof(ctx), stdin) != sizeof(ctx) || fgetc(stdin) != EOF ||
      !supported((Demo *)raw, length))
    return 2;
  /* Leave the bytes not written by decode_demo intact. EE pointers stay in
   * ctx. Only freshly decoded pilot strings can have native addresses. */
  memcpy(c.actions, ctx + 3344, sizeof(c.actions));
  decode_demo((Demo *)raw, &c);
  memcpy(ctx + 3344, c.actions, sizeof(c.actions));
  store32(ctx + 4256, c.action_count);
  ctx[4260] = c.side;
  ctx[4293] = c.extra;
  for (int i = 0; i < 2; i++) {
    const TeamInfo *team = &c.teams[i];
    u8 *t = ctx + 80 + 1628 * i;
    store32(t + 1608, team->flags);
    store32(t + 1612, team->background);
    store32(t + 1616, team->key);
    store32(t + 1620, team->count);
    store32(t + 1624, team->color);
    for (int j = 0; j < 8; j++) {
      const ActorInfo *m = &team->members[j];
      u8 *a = t + 8 + 200 * j;
      store32(a + 180, m->profile.max_hp);
      store32(a + 184, m->profile.hp);
      memcpy(a + 188, &m->profile.max_en, 2);
      memcpy(a + 190, &m->profile.en, 2);
      memcpy(a + 192, &m->unit_id, 2);
      a[194] = m->other;
      a[195] = m->pilot_count;
      memcpy(a + 196, &m->states, 2);
      for (int k = 0; k < m->pilot_count; k++) {
        const Pilot *p = &m->profile.pilots[k];
        u8 *dest = a + 12 + k * 24;
        uintptr_t off = (uintptr_t)p->data - (uintptr_t)raw;
        if (off >= length)
          return 3;
        memcpy(dest + 16, &p->face, 2);
        dest[18] = p->flag;
        store32(dest + 20, base + (u32)off);
      }
    }
  }
  return fwrite(ctx, sizeof(ctx), 1, stdout) == 1 ? 0 : 1;
}
