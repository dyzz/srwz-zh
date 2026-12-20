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
  u8 pad[2148];
  int active;
  u8 gap[8], reset;
} LayerInfo;
typedef struct {
  u8 pad[672], header[24], body[96];
  int resource, tail;
} SceneData;
typedef struct {
  u8 gap[4];
  void *live;
  u8 gap2[16];
  Program script;
  u8 spare0[4];
  u8 entries[3][28];
  void *part;
  u8 payload[3][24], rest[44];
  void *other;
  u8 pad0[4];
  LayerInfo *info;
  u8 more[8];
  SceneData data;
  u8 gap5[21], omit, spare;
  u8 hidden;
  u8 gap6[8];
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
  u8 pad[276];
  int side;
} ActionInfo;
typedef struct {
  ActionInfo *action;
  u32 side;
  u8 pad[4], kind, pad1[3];
  Shot shots[2];
  u32 count;
} Turn;
typedef struct {
  void *base, *live;
  u8 tags[8];
} Parent;
typedef struct {
  void *owner;
  Parent *live;
  u8 tags[8];
  u8 state, type, gap[14];
  Transform transform;
  Sprite sprite;
  u8 gap2[8];
  int bank;
  u16 w, h;
  s16 z;
  u8 spare[10];
} Shadow;
typedef struct {
  u8 pad[16], state, gap[211];
  void *anim;
  Shadow *shadow;
  u8 payload[32];
  u8 pad1;
  s8 slot;
  u8 mark, guest, ready;
  u8 pad2[271];
  Vector scale;
  Matrix data;
  Vector position;
  u8 gap2[32];
  Transform active, staging, defaults;
  float distance;
  u8 gap4[8];
  u8 parts[8];
  u8 gap5[28];
} Actor;
typedef struct {
  u8 pad[16];
  u16 face, pad2;
  u8 data[160];
} Profile;
typedef struct {
  u8 pad[12];
  Profile profile;
  s16 voice;
} ActorInfo;
typedef struct {
  u8 pad[1616];
  int key;
} TeamInfo;
typedef struct {
  ActorInfo *members[8];
  TeamInfo *team;
  u8 pad[12];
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
  u8 state, body[79];
} InfoBox;
typedef struct {
  u8 pad[8];
  u8 tags[8];
  u8 rest0[16];
  Transform transform;
  Program script;
  u8 rest[12];
  Actors sides[2];
  Node camera;
  u8 cam_rest[288];
  u8 view0;
  u8 gapv[399];
  u8 view1;
  u8 gapw[271];
  InfoBox info;
  InfoBox second;
  u8 rem[160];
  Node effects;
  u8 eff_rest[704];
  Mist overlay;
  Node fade;
  SceneLayer layers[2];
  u32 layerCount;
} Battle;
typedef struct {
  s8 delta;
  u8 noExit, waiting, skip, exit, ending, clock, lock, special, startKey;
} Playback;
extern Playback playback;
typedef struct {
  Turn turns[6];
  int size, index;
} Timeline;
extern Turn turns[];
extern int turn_index;
extern const float offscale, offheight, offdepth;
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
  int unused;
  u8 *base;
  int start, next;
  u32 *offsets;
  u8 *data;
} Files;
/* AK_btlinfo: the renderer base is also used for resources, turn order
 * and the nine shadow nodes. Some callers address fields directly.
 * The turns and turn_index externs alias timeline.turns and timeline.index. */
typedef struct {
  u8 data[0x10dc];
  Catalog catalog;
  u8 gap[5328 - 0x10dc - sizeof(Catalog)];
  Bin bins[1024];
  u8 rest[0xcc490 - 5328 - 1024 * sizeof(Bin)];
  Shadow shadows[9];
  u8 rest1[0xcf3c4 - 0xcc490 - 9 * sizeof(Shadow)];
  Files files;
  u8 rest2[0xd2640 - 0xcf3c4 - sizeof(Files)];
  Timeline timeline;
  u8 rest3[0xd3170 - 0xd2640 - sizeof(Timeline)];
  u32 reverse, pad, direction;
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
extern void orient_actors(Battle *);
extern void start_actors(Battle *);
extern void release_guests(Battle *);
extern void await_actor(Battle *);
extern void request_world(Battle *);
extern void load_world(Battle *);
extern void reset_scenes(Battle *);
extern void stage_08(Battle *);
extern void stage_09(Battle *);
extern void stage_10(Battle *);
extern void stage_11(Battle *);
extern void stage_12(Battle *);
extern void begin_overlay(Battle *);
extern void finish_overlay(Battle *);
extern void queue_portrait(Battle *);
extern void start_layers(Battle *);
extern void wait_layers(Battle *);
extern void await_cues(Battle *);
extern void cache_portraits(Battle *);
extern void await_portraits(Battle *);
extern void show_actor_info(Battle *);
extern void await_info(Battle *);
extern void setup_screen(Battle *);
extern void fade_command(Battle *);
extern void await_fade(Battle *);
extern void mist_command(Battle *);
extern void await_mist(Battle *);
extern void setup_layers(Battle *);
extern void stage_29(Battle *);
extern void stage_30(Battle *);
extern void stage_31(Battle *);
extern void retire_actors(Battle *);
extern void retire_side(Battle *);
extern void silence_actors(Battle *);
extern void stage_35(Battle *);
extern void pose_actors(Battle *);
extern void copy_actors(Battle *);
extern void await_target(Battle *);
extern void wait_actors(Battle *);
extern void stage_40(Battle *);
extern void stage_41(Battle *);
extern void stage_42(Battle *);
extern void stage_43(Battle *);
extern void stage_44(Battle *);
extern void exchange_layers(Battle *);
extern void relay_layer(Battle *);
extern void drop_layers(Battle *);
extern void terminate_battle(Battle *);
extern void queue_followup(Battle *);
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
extern void refresh_direction(Renderer *);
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

typedef struct {
  u16 held, pressed;
} PadPair;
extern PadPair battle_keys;
extern void read_normal_keys(Playback *), read_special_keys(Playback *);
extern u16 draw_x[], draw_y[];
extern void set_palette(int, int, int, int);
extern void mark_text_dirty(void);
extern int draw_end(int, int);
extern void face_actor(Actor *, float);
extern int layer_ready(SceneLayer *);
extern void reset_data(void *), release_actor(Actor *),
    remove_actor(Renderer *, u8, u8), reset_voice(int, int);
extern void setup_screen_info(InfoBox *, int), update_info(InfoBox *),
    setup_actor_info(InfoBox *, int);
extern void prepare_layer_data(SceneData *, int, int, int),
    copy_data(void *, void *, int);
extern Actors actor_groups[2];
typedef struct {
  u8 pad[40];
  int *offsets;
  int id;
  u8 more[4212];
  u8 side;
} Context;
extern Context *context;
/* Twelve source portraits feed four slots. Each upload below transfers
 * one 16x16 palette followed by a 64x64 image. */
typedef struct {
  u8 palette[512];
  u8 pixels[64 * 64 * 4];
} Portrait;
typedef struct {
  Portrait *pool;
  u8 current, next;
  s8 index;
  u8 count;
  int ids[12], kinds[12], params[12];
  u8 dirty, display, gap[6];
  s16 x, y, z;
  u8 pad[18];
  int mode;
  union {
    u32 all;
    u8 bytes[4];
    struct {
      u8 low[3];
      u8 spare : 5, enabled : 1, other : 2;
    } b;
  } flags;
} Portraits;
typedef struct {
  s16 image, palette, x, y;
} PortraitSlot;
typedef struct {
  Quad q[6];
} Upload;
extern Portraits portraits;
extern void start_portraits(Portraits *, int);
extern u8 add_portrait(Portraits *, u16, u8, void *);
extern int portraits_busy(Portraits *);
extern Actors *turn_side(Battle *, int);
extern void release_bank(Renderer *, int);
extern void init_scene(SceneLayer *, void *, int);
extern u8 scene_a[], scene_b[];

extern char full_shadows[], battle_source[], bad_resource[], cab_source[];
extern int loading(void);
extern void request_data(int, int, int, Files *, int);
extern s8 import_resource(Catalog *, void *, int);
extern void assign_bank(Catalog *, u8, int),
    bind_texture(Renderer *, int, int, void *),
    init_camera(Node *, Battle *, Transform *, int);
static inline u8 *params(Battle *b) {
  return b->script.op[b->script.current].args;
}
static inline u8 has_anim(Actor *a) { return a->anim != 0; }

extern void set_actor_parts(Actor *, u8, u8, u8, u8, u8);
extern void select_direction(Renderer *, int);

extern void assign_slot(Catalog *, u8, u8, int);
extern void parse_resource(Resource *), read_resource(Resource *, void *);
extern Resource *resource_at(Catalog *, u8);
typedef struct {
  u8 pad[20];
  u16 count;
  u8 pad2[2];
  u8 w, h;
  u8 pad3[10];
} TileData;
typedef struct {
  TileData *tiles;
  u8 *entries, *map;
} TileMap;
typedef struct {
  u8 *header;
  TileMap maps[];
} Maps;
extern void parse_maps(Maps *);
typedef struct {
  u8 flags, a, b, c;
  u16 d, e;
} BundleData;
typedef struct {
  BundleData *header;
  u8 *a, *b, *c, *d, *e, *f;
} Bundle;
static inline u8 has_resource(Resource *r) { return r->header != 0; }
static inline u8 add_resource(Resource *r, void *data, int id) {
  if (!has_resource(r)) {
    read_resource(r, data);
    *(s8 *)&r->extra = id;
    return 1;
  }
  return 0;
}

extern void release_part(void *);
extern void *allocate_bytes(unsigned);
extern void free_bytes(void *);
extern const float portrait_z;
extern void begin_portraits(Portrait *, int *, int *, u8);
extern int portrait_status(void);
extern PortraitSlot portrait_slots[4];
extern void init_upload(Upload *, int, int, int, int, int, int, int);
extern void sync_transfer(int), send_upload(Upload *, void *),
    finish_upload(int, int);

#endif
