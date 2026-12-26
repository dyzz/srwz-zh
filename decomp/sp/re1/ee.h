#ifndef SRWZ_RE1_EE_H
#define SRWZ_RE1_EE_H
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

// Host-side semantic decompilation. EE addresses are byte offsets, never host
// pointers. Unrecovered calls are delegated explicitly. Only pass a valid 32
// MiB SP RAM image.
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int16_t s16;
typedef int8_t s8;
typedef struct {
  u8 *ram;
  u32 (*invoke)(u32 pc, u32 a0, u32 a1, u32 a2, u32 a3, u32 t0, u32 t1);
  float (*opacity)(u32 node);
} EE;
static inline u32 rd32(EE *e, u32 a) {
  u32 v;
  memcpy(&v, e->ram + a, 4);
  return v;
}
static inline u16 rd16(EE *e, u32 a) {
  u16 v;
  memcpy(&v, e->ram + a, 2);
  return v;
}
static inline void wr32(EE *e, u32 a, u32 v) { memcpy(e->ram + a, &v, 4); }
static inline void wr16(EE *e, u32 a, u16 v) { memcpy(e->ram + a, &v, 2); }
#define B(a) (e->ram[(a)])
#define W(a) rd32(e, (a))
#define H(a) rd16(e, (a))
#define CALL(pc, a, b, c) e->invoke((pc), (a), (b), (c), 0, 0, 0)
#define GP(off) (0x4d2870u - (off))
enum {
  ViewerPtr = 0x7633e8,
  Scene = 0x5a2bb8,
  ReturnScene = 0x5a2bc8,
  Battle = 0x685870,
  Step = 0x685840,
  Renderer = 0x68b5c0,
  Input = 0x75a900
};
u32 viewer_tick(EE *, u32);
u32 viewer_transition(EE *);
u32 battle_tick(EE *, u32);
u32 step_playback(EE *);
void init_battle(EE *, u32, u32);
u32 drive_battle(EE *, u32, u32 *);
int gallery_scene(EE *);
int advance(u8 *, u8, u16, u8, u8, u8);
int tick_sequence(EE *, u32, u8);
int tick_layer(EE *, u32, u32, u32);
void reset_sequence(EE *, u32);
int rewind_sequence(EE *, u32);
u32 weapon_record(EE *, s16, s16);
int weapon_slots(EE *, s16, s16[21]);
int slot_allowed(s16, int, const s16 *, const s8 *);
int viewer_list(EE *, u32, u8, u8, s16 *, s8 *, int);
u32 viewer_confirm(EE *, u32);
u32 opcode_label(u32);
u32 opcode_target(u32);
#endif
