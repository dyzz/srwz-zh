#ifndef SRWZ_AK_H
#define SRWZ_AK_H
#include "sp.h"

/* Partial EE types. Unknown ranges retain the offsets used by the original.
 * MWCC's 128-bit type gives the transform the required 16-byte alignment. */
typedef __int128 Quad;
typedef struct {
  Quad col[4];
} Matrix;
typedef union {
  Quad q;
  float v[4];
} Vector;
typedef struct {
  Matrix m;
  Vector scale, translation;
} Pose;
typedef struct {
  Pose local, world;
} Transform;
typedef struct {
  u16 code, pad;
  u8 *args;
} Op;
typedef struct {
  Op op[60];
  u8 arena[320];
  u8 count, used, current, pad;
} Program;
typedef struct {
  u8 gap[4];
  void *live;
  u8 gap2[16];
  Program script;
  u8 rest[1060];
  u8 first;
  u8 gap3[1567];
  u8 second;
  u8 gap4[975];
} SceneLayer;
typedef struct {
  u8 pad[17], flag;
} HitInfo;
typedef struct {
  int index;
  u8 pad[20];
  HitInfo *info;
  u8 flag, more[3];
} Target;
typedef struct {
  Target targets[3];
  int skip;
  u32 count;
} Hits;
typedef struct {
  u8 pad[120];
  Hits hits;
} Shot;
typedef struct {
  int flags;
  u32 side;
  u8 pad[8];
  Shot shots[2];
  u32 count;
} Turn;
typedef struct {
  u8 pad[16], state, gap[527];
  Vector scale;
  Matrix data;
  Vector position;
  u8 gap2[32];
  Transform active;
  u8 gap3[192];
  Transform defaults;
  float distance;
  u8 gap4[44];
} Actor;
typedef struct {
  u8 pad[48];
  Actor actors[4];
  u8 rest[80];
} Actors;
typedef struct {
  void *owner;
  void *live;
  u8 tags[8];
  u8 state, type, gap[14];
  Transform transform;
  u8 surface[64];
  float color[3], from, to;
  u16 duration, elapsed;
} Node;
typedef struct {
  u8 pad[32];
  s16 width;
  u8 middle[6];
  s16 offset;
  u8 tail[22];
} Strip;
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8];
  u8 state, type, gap[14];
  Transform transform;
  Strip first, second;
  float left, right;
  u16 duration, elapsed;
  s8 direction, scale;
} Mist;
typedef struct {
  u8 pad[8];
  u8 tags[8];
  u8 rest0[16];
  Transform transform;
  Program script;
  u8 rest[12];
  Actors sides[2];
  Node camera;
  u8 cam_rest[1280];
  Node effects;
  u8 eff_rest[704];
  Mist overlay;
  Node fade;
  SceneLayer layers[2];
} Battle;
typedef struct {
  u8 a, b, waiting, skip, exit, ending, pad, lock;
} Playback;
extern Playback playback;
extern Turn turns[];
extern int turn_index;
extern const float offscale, offheight;
extern int layer_busy(SceneLayer *);
extern void release_cues(void);
extern u8 cues_busy(void);
extern u8 *queue_op(Program *, u16, u16);
extern void end_cue(void);
/* The original performs six aligned assignments, not a 192-byte copy loop. */
static inline void copy_transform(Transform *dst, const Transform *src) {
  dst->local.m = src->local.m;
  dst->local.scale = src->local.scale;
  dst->local.translation = src->local.translation;
  dst->world.m = src->world.m;
  dst->world.scale = src->world.scale;
  dst->world.translation = src->world.translation;
}

/* Keep the byte displacement on the left. In these loops changing to an
 * array subscript can change the base register and strength reduction. */
#define AT_INDEX(type, array, i)                                               \
  ((type *)((u32)(i) * sizeof(type) + (u8 *)&(array)))
#define LAYER(b, i) AT_INDEX(SceneLayer, (b)->layers, i)
#define SIDE(b, i) AT_INDEX(Actors, (b)->sides, i)

typedef struct Tag Tag;
struct Tag {
  void *packet;
  Tag *prev, *next;
};
typedef struct Bin Bin;
struct Bin {
  Tag head, tail;
  Bin *pool;
  union {
    u32 free;
    Tag *cursor;
  } cache;
  u16 index, count;
};
typedef struct {
  u8 data[5328];
  Bin bins[1024];
} Renderer;
extern Renderer renderer;
extern Transform world_default, camera_default, overlay_default;
extern void combine_matrix(Transform *, Transform *);
extern char world_error[], world_source[];
extern void script_error(const char *, ...);
extern void clear_bin(Bin *);
extern void tick_scene(SceneLayer *), submit_bins(Renderer *);
extern void set_clip(Renderer *, int, int, int, int);
extern int clip_left, clip_right, clip_top, clip_bottom;
extern void tick_actor(Actor *);
extern void tick_camera(Node *), tick_effects(Node *);
extern int tick_overlay(Mist *);
extern int tick_fade(Node *);
extern float opacity(Node *);
extern void tween_opacity(Node *, float, float, u16);
extern int force_end;
extern void stage_00(Battle *);
extern void stage_01(Battle *);
extern void stage_02(Battle *);
extern void stage_03(Battle *);
extern void stage_05(Battle *);
extern void stage_06(Battle *);
extern void stage_07(Battle *);
extern void stage_08(Battle *);
extern void stage_09(Battle *);
extern void stage_10(Battle *);
extern void stage_11(Battle *);
extern void stage_12(Battle *);
extern void begin_overlay(Battle *);
extern void finish_overlay(Battle *);
extern void stage_15(Battle *);
extern void start_layers(Battle *);
extern void wait_layers(Battle *);
extern void stage_18(Battle *);
extern void stage_19(Battle *);
extern void stage_20(Battle *);
extern void stage_21(Battle *);
extern void stage_22(Battle *);
extern void setup_screen(Battle *);
extern void fade_command(Battle *);
extern void await_fade(Battle *);
extern void mist_command(Battle *);
extern void await_mist(Battle *);
extern void stage_28(Battle *);
extern void stage_29(Battle *);
extern void stage_30(Battle *);
extern void stage_31(Battle *);
extern void stage_32(Battle *);
extern void stage_33(Battle *);
extern void stage_34(Battle *);
extern void stage_35(Battle *);
extern void stage_36(Battle *);
extern void stage_37(Battle *);
extern void stage_38(Battle *);
extern void wait_actors(Battle *);
extern void stage_40(Battle *);
extern void stage_41(Battle *);
extern void stage_42(Battle *);
extern void stage_43(Battle *);
extern void stage_44(Battle *);
extern void stage_45(Battle *);
extern void relay_layer(Battle *);
extern void stage_47(Battle *);
extern void terminate_battle(Battle *);
extern void stage_49(Battle *);
extern void hold_stage(Battle *);

extern void init_surface(void *);
extern void draw_node(Renderer *, Transform *, void *);
/* EE scratchpad at 0x70000000, used for the intermediate time fraction. */
extern volatile float scratch_fraction;
extern char fade_error[], fade_source[];
extern void reset_fade(Node *);
extern void step_fade(Node *);
extern void fade_idle(Node *);
typedef struct {
  u8 state, pad, id;
} Cue;
extern Cue cues[2];
extern u8 cue_a, cue_b, cue_c, cue_d;
extern void stop_cues(void);
extern int channel_pending(int);
extern void set_cue(Cue *, u8);
extern u8 any_cue(Cue *);
extern u8 matching_cue(Cue *, u8);
extern int prime_scene(SceneLayer *, Turn *, int);
extern void clear_draw_state(Renderer *);
extern char bad_tag[], tag_source[], no_tags[];

extern void init_strip(Strip *);
extern void reset_mist(Mist *);
extern void render_mist(Mist *);
extern void mist_idle(Mist *);
extern void step_mist(Mist *);
extern void set_mist(Mist *, s8, s8);
extern Mist *init_mist(Mist *, Battle *, Transform *, int);
extern Node *init_fade(Node *, Battle *, Transform *, int);
extern char mist_error[], mist_source[];
typedef struct {
  struct {
    int a, b;
  } entries[64];
  int count;
  u8 gap[32];
  int cursor;
} Cache;
extern Cache cache_a, cache_b;

#endif
