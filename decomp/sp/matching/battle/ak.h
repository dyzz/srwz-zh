#ifndef SRWZ_AK_H
#define SRWZ_AK_H
#include "frame_types.h"

/* Shared battle engine. The two Japanese base releases use the first
 * value, Special Disc uses the second. Source address comments in shared
 * units refer to SP. Both base addresses are in z/matching/layout.tsv. */
#ifdef SRWZ_MAINLINE
#define AK_VERSION(z, sp) z
typedef int BinCursor;
typedef s16 NodeDepth;
#else
#define AK_VERSION(z, sp) sp
typedef u32 BinCursor;
typedef u32 NodeDepth;
#endif
typedef struct {
  u16 code, pad;
  u8 *args;
} Op;
typedef struct {
  Op op[60];
  u8 arena[320];
  u8 count, used, current, pad;
} Program;
/* The HUD view (+16) and actor pose (+208) share translation but
 * only the latter uses scene_scale. At +400 is the camera key track.
 * +672/+864 are inverse transforms, +1056/+1248 side-specific copies.
 * At +2140 there are four bounds measured after transforming the corners.
 * The clip rectangle, in GS coordinates, comes from scene_windows. */
typedef struct {
  u8 tags[8], pad[8];
  Transform view[1], pose[1];
  Keys keys;
  Transform inverse_scale, inverse_view, oriented, transform[1];
  Frame open, close;
  u8 storage[516];
  int speed;
  float facing, reverse;
  void *maps;
  int mode, tick;
  s16 left, right, top, bottom;
  int active;
  float xscale, yscale;
  u8 reset, side;
} LayerInfo;
typedef struct {
  u8 flags, a, b, c;
  u16 d, e;
} BundleData;
/* The live bundle contains a 4-byte list table, weighted 8-byte
 * candidates, tests, overrides, dialogue records and a string bank. */
typedef struct {
  s16 first;
  u8 count;
  u8 fallback : 5, type : 3;
} CueList;
typedef struct {
  u8 first, count, weight, special;
  u16 start;
  u8 length, pad;
} CueEntry;
typedef struct {
  u8 type, side, index, code, group, subgroup;
  u16 value;
} CueRule;
typedef struct {
#ifdef SRWZ_MAINLINE
  u16 id, index;
#else
  u16 id;
  u8 flag, index;
#endif
} CueFilter;
typedef struct {
  BundleData *header;
  u8 *a, *b, *c, *d, *e, *f;
} Bundle;
typedef struct {
  CueEntry *entries[120];
  u16 limits[120], weight;
  u8 count;
} CuePool;
typedef struct ActorInfo ActorInfo;
typedef struct TeamInfo TeamInfo;
typedef struct {
  Bundle bundles[3];
  ActorInfo *main, *previous, *members[3];
  TeamInfo *team;
#ifdef SRWZ_MAINLINE
  u8 mode, reserved[3];
#else
  int pad;
#endif
} CueSide;
typedef struct {
  u8 column, row;
  s16 x, y;
  u16 columns, width, height;
  u8 active, extra;
} CueWindow;
typedef struct {
  u16 sound;
  struct {
    u16 speaker : 10, expression : 4, pad : 2;
  } meta;
  u32 text;
} Dialogue;
/* Four 108-byte tracks at SceneData +0 in Z or +240 in SP.
 * Roles 0 and 1 use the action side, 2 and 3 the opposing side. */
typedef struct {
  Dialogue *entries[16];
  s8 faces[16];
  int count, current;
  u8 active, sources[16], pad[3];
} CueTrack;
#ifdef SRWZ_MAINLINE
typedef struct {
  u8 enabled, id, index;
} CueSelection;
typedef struct {
  CueTrack tracks[4];
  char header[24], body[96];
  int resource;
  u8 pad[4];
  CueSide sides[2];
  CueSelection selection;
  u8 rest[13];
  CueWindow *window;
  u8 reserved[12];
} SceneData;
#else
typedef struct {
  CueSide sides[2];
  u8 gap[16];
  CueTrack tracks[4];
  char header[24], body[96];
  int resource;
  CueWindow *window;
} SceneData;
#endif
typedef struct Part Part;
/* Sprite and ancillary fields together occupy 64 bytes. In a queued
 * type-0 draw, +60 selects the texture bank. Widgets
 * use states 1 through 3, primary numbers 1 through 4 and the
 * target panel 1 through 7. State 0 is idle. */
typedef struct {
  Sprite image;
  s16 right, bottom;
  float value;
  int bank;
} Icon;
typedef struct {
  u8 state, time, ticks[4];
} Widget;
/* The target panel holds two 608-byte meters. HP and EN share the
 * label, six digit slots and a filled strip over an empty strip. */
typedef struct {
  s16 label_u, label_y, right;
  u16 digits;
  u32 limit;
  s16 u;
  u16 width;
  s16 x, y;
} MeterStyle;
typedef struct {
  u8 rgba[4];
} MeterColor;
typedef struct {
  Icon empty, filled, label, digits[6];
  int maximum, from, to, now, kind;
  u8 color[4], pad[8];
} Meter;
typedef struct {
  u8 gap[24];
  int type, pad;
  int unit_id;
  u8 reserved[12];
#ifndef SRWZ_MAINLINE
  u8 ready, flag;
  u8 more[14];
#endif
} NoticeFace;
typedef struct {
  Transform transforms[4];
  Icon base;
  Meter hp, en;
  NoticeFace face;
  float angle, x, y, pad0;
  Icon top[3], middle[3], bottom[3], extra[2];
  u8 active, count, tail[14];
} Notice;
typedef struct {
  Notice *items[3];
  u8 ticks[8], time, state, count, pad[9];
  Icon icon;
} TargetPanel;
typedef struct {
  Widget widget;
  u8 pad[10];
  Transform poses[6];
  Icon digits[6];
  u32 amount;
  u8 pad1, count, kind, tail[9];
} Primary;
typedef struct {
  Widget widget;
  u8 pad[10];
  Transform pose;
  Notice *item;
  u8 tail[12];
} Secondary;
typedef struct {
  Transform pose;
  Icon icon;
  u8 ticks[7], state, time, tail[39];
} Panel;
typedef struct {
  Widget widget;
  u8 pad[10];
  Transform pose;
  Icon icons[2];
  u32 index;
  u8 tail[12];
} Gate;
/* SceneLayer is 4448 bytes in Z, 4432 in SP. The cut-in permission
 * at +1890 (Z) or +1874 (SP) gates commands 7 and 8. The next byte
 * offsets the cut-in file ID. */
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8], state, type, running, pad1[5];
  Program script;
  u8 spare0[4];
  u8 entries[3][28];
  Part *part;
  u8 payload[3][24];
  void *assets[3];
  void *standard, *extra_data, *split;
  u8 part_parent[20];
  Part *other;
  u8 missing, pad0[3];
  LayerInfo *info;
  u8 more[8];
  SceneData data;
  CueWindow window;
  u16 resource;
  u8 variant, attribute, allows_cutin, cutin_offset, extraFlag, omit, mode;
  u8 hidden;
  s8 delay;
  u8 notified;
  s8 locked;
  u8 rest6[5];
  Primary first;
  Secondary second;
  Gate gate;
  Panel panel;
  TargetPanel targets;
} SceneLayer;
/* Source records are 16 bytes. The 32-byte target records share
 * these offsets but add result data, including +20 and +26. */
typedef struct {
  u8 member, mode;
  u16 cost;
  u8 state, extra, mark, form;
  u16 id, bank;
  u8 variant, show, number, alternate;
} AttackInfo;
typedef struct {
  u8 member, mode;
  u16 cost;
  u8 state, extra, mark, form;
  u16 id, bank;
  u8 variant, show, number, alternate, expense, flag, pad3[2];
  u32 amount;
  u8 kind, special, reaction, rest[5];
} HitInfo;
/* Two shots per turn. Each shot contains four source slots, a
 * selected index, a source count and up to three targets. */
typedef struct {
  int index, member;
  int values[4];
  HitInfo *info;
  u8 flag, more[3];
} Target;
typedef struct {
  Target targets[3];
  int skip;
  u32 count;
} Hits;
typedef struct {
  int index, member;
  int values[4];
  AttackInfo *info;
} Source;
typedef struct {
  Source sources[4];
  int selected;
  u32 count;
  Hits hits;
} Shot;
/* Context +3328 in Z, +3344 in SP, 304-byte stride. The split sources at +160 and
 * their hits at +192 are separate from the regular group. */
typedef struct {
  AttackInfo sources[4];
  HitInfo hits[3];
  AttackInfo split_sources[2];
  HitInfo split_hits[2];
  int selected;
  u32 skip, count, targets, layers;
  int side, mode;
  u8 split, triple, wide, paired, intro;
  s8 charged_member;
  u8 charge, rest[13];
} ActionInfo;
typedef struct {
  ActionInfo *action;
  u32 side;
  u8 pad[4], kind, swap, pad1[2];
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
/* +288 is the scene-relative composite. At +480, actor-type child
 * nodes write back the pose used by the relay layer.
 * The three full transforms at
 * +672, +864 and +1056 hold the source, destination and working pose.
 * Motion flags at +1260 come from set_actor_parts. The working pose is
 * also the value copied back into active by the restore stages. */
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8], state, type, gap[14];
  Transform transform;
  LayerInfo *scene;
  Part *anim;
  Shadow *shadow;
  u8 payload[24];
  void *asset;
  int shadow_ticks;
  u8 layer;
  s8 slot, mark;
  u8 guest, ready, link_now;
  u8 pad2[14];
  Transform combined, scripted, active, staging, defaults;
  float distance, travel, length;
  struct {
    u8 fast_start, coast, no_start_pose, speed, begin;
    s8 step;
    u8 instant, no_end_pose;
  } motion;
  u8 special, gap4[3];
  ActorInfo *member;
  u8 variant, frame, frames, ramp;
  u16 shadow_w, shadow_h;
  u8 gap5[12];
} Actor;
/* The two cut-in selectors are signed halfwords at ActorInfo +12 and +18. */
typedef struct {
  s16 values[3];
} TraitMask;
typedef struct {
  u8 group, subgroup;
  TraitMask masks;
} CueMask;
/* A profile contains seven 24-byte pilot records. The portrait code
 * uses +16 for the face and +20 for the name pointer in each. */
typedef struct {
  s16 standard, pad;
  u16 id;
  s16 split;
  CueMask traits;
  s16 face;
  u8 flag, spare;
  char *data;
} Pilot;
typedef struct {
  Pilot pilots[7];
  u32 max_hp;
  int hp;
  u16 max_en, en;
} Profile;
struct ActorInfo {
  s16 asset;
  u16 id;
  CueMask traits;
  Profile profile;
  s16 unit_id;
  u8 other, pilot_count;
  u16 states;
};
struct TeamInfo {
  CueMask traits;
  ActorInfo members[8];
  u32 flags;
  int background;
  int key;
  u32 count;
  int color;
};
typedef struct {
  ActorInfo *members[8];
  TeamInfo *team;
  u8 pad[12];
  Actor actors[4];
  u8 resources[3][24];
  u8 rest[8];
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
/* These three labels have independent 10/40/10 timers. The separate
 * 640 x 96 bands do not use those timers. */
typedef struct {
  Widget widget;
  u8 gap[10];
  Icon icon;
} InfoBox;
typedef struct {
  Icon icon;
  u8 row, pad[15];
} AltInfo;
typedef struct {
#ifdef SRWZ_MAINLINE
  Icon bg, shade, edge, strip, trim, reserved;
#else
  Icon bg, pattern, shade, edge, strip, trim;
#endif
  u8 hidden, pad[15];
} HudBand;
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8], state, type, pad[14];
  Transform transform;
  HudBand lower, upper;
  Icon nameplate;
  u8 gap[64];
  Icon portrait_back, portrait_front;
  InfoBox info, second, details;
  AltInfo extra;
} Hud;
typedef struct {
  void *block;
  int first, a, b;
  u32 *offset;
  u8 *base;
} DataRef;
/* AK_objbg.cpp. A 1,024-byte node, including the map descriptors. */
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8], state, type, gap[14];
  Transform transform;
  DataRef file;
  u8 maps[776];
} Background;
typedef struct {
  Transform *owner;
  void *live;
  u8 tags[8], state, type, rest0[14];
  Transform transform;
  Program script;
  u8 rest[12];
  Actors sides[2];
  Hud hud;
  Background background;
  Mist overlay;
  Node fade;
  SceneLayer layers[2];
  u32 layerCount;
  u8 rest1[32];
  int sequence, sequence_mode;
} Battle;
typedef struct {
#ifdef SRWZ_MAINLINE
  u8 noExit, waiting, skip, exit, ending, clock, lock, special;
#else
  s8 delta;
  u8 noExit, waiting, skip, exit, ending, clock, lock, special, startKey;
#endif
} Playback;
extern Playback playback;
/* Index and size are signed. The two queue builders look ahead one
 * turn and treat kind 3 as the terminator. */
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
  dst->world.rgba = src->world.rgba;
  dst->world.flags = src->world.flags;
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
/* The eight tags inherited from a parent select slot, member, layer,
 * side, target/source, bank, sound suppression, and an unknown byte.
 * Part +256 contains the sequence cursor. The list begins at +20.
 * The cursor resource at +260 also marks the part pool slot as busy.
 * +280 selects the group. +284 overrides tag 6 on new roots, +285
 * delays advancement, and +286 counts remaining plays (-1 uses the
 * sequence's own rewind policy). */
typedef struct {
  Transform *owner;
  Parent *live;
  u8 tags[8], state, type, pad[2];
  Bin entries;
} Track;
struct Part {
  Track track;
  u8 pad[200];
  Cursor cursor;
  u8 tag_override, delay;
  s8 loops;
  u8 extra;
};
typedef struct {
  Transform *owner;
  Parent *live;
  u8 tags[8], state, type, wait, pad[13];
  Transform transform;
  union {
    u64 all;
    u8 flags[8];
  } status;
  Track *child;
  u8 gap[4];
  Keys keys;
} AnimNode;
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
/* 32 image pages and 32 palette pages. Renderer +516 holds 19 banks
 * of two texture headers, followed by the catalog at +4316.
 * +5132 is the current write pointer to the GS register packet. */
typedef struct {
  u16 address;
  u8 bank, group, picture, width, valid, pad;
} VramPage;
typedef struct {
  VramPage slot[32];
  u8 current, next;
} PageTable;
typedef struct {
  u8 pad[6];
  u16 count;
} TextureHeader;
typedef struct {
  u8 pad[14];
  u16 colors;
  u8 gap[3], format;
  u16 width, height;
  u64 tex0;
} Picture;
typedef struct {
  Picture *info;
  void *pixels;
} TextureEntry;
typedef struct {
  TextureEntry pictures[8];
  u8 *palettes[8];
  TextureHeader *header;
} Texture;
typedef struct {
  Texture slot[2];
} TextureBank;
typedef struct {
  Transform *t;
  Sprite *p;
} DrawPacket;
typedef struct {
  u64 value, reg;
} GsPair;
typedef struct Context Context;
typedef struct {
  PageTable images, palettes;
  TextureBank textures[19];
  Catalog catalog;
  GsPair *output;
  u8 gap[5328 - 5136];
  Bin bins[1024];
  DrawPacket draw_packets[1280];
  Tag bin_tags[1280];
  Transform overlay, world, spare, panel, hud;
  SpriteBlock sprites[1280];
  AnimNode nodes[1280];
  Tag sprite_tags[1280], node_tags[1280];
  Shadow shadows[9];
  Part parts[32];
  Playback input;
  u8 rest1[16 - sizeof(Playback)];
  u8 node_pool[32], sprite_pool[32], packet_pool[32];
  Context *context;
  u8 indices[16];
  Files files;
  u8 pad_file[4];
  Notice notices[3];
  LayerInfo scenes[2];
  Timeline timeline;
  u8 rest3[48];
  u32 reverse, previous, direction, first_reversal, force_end;
} Renderer;
extern Renderer renderer;
extern Transform world_default, hud_default, overlay_default;
extern void combine_matrix(Transform *, Transform *);
extern char world_error[], world_source[];
extern void script_error(const char *, ...);
extern void clear_bin(Bin *);
extern u16 tick_scene(SceneLayer *);
extern void submit_bins(Renderer *);
extern void set_clip(Renderer *, int, int, int, int);
extern int clip_left, clip_right, clip_top, clip_bottom;
extern int tick_actor(Actor *);
extern int tick_hud(Hud *);
extern int tick_background(Background *);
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
extern void place_previous(Battle *);
extern void configure_scenes(Battle *);
extern void queue_turn(Battle *);
extern void standard_cutin(Battle *);
extern void split_cutin(Battle *);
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
extern void place_pair(Battle *);
extern void place_single(Battle *);
extern void place_idle(Battle *);
extern void retire_actors(Battle *);
extern void retire_side(Battle *);
extern void cache_actor_icons(Battle *);
extern void arrange_formation(Battle *);
extern void pose_actors(Battle *);
extern void copy_actors(Battle *);
extern void await_target(Battle *);
extern void wait_actors(Battle *);
extern void stage_positions(Battle *);
extern void queue_targets(Battle *);
extern void prepare_targets(Battle *);
extern void restore_group(Battle *);
extern void restore_target(Battle *);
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
  u8 state, track, id;
} Cue;
extern Cue cues[2];
#ifndef SRWZ_MAINLINE
extern u8 cue_a, cue_b, cue_c, cue_d;
#endif
extern void stop_cues(void);
extern int channel_pending(int);
#ifndef SRWZ_MAINLINE
extern void set_cue(Cue *, u8);
extern u8 any_cue(Cue *);
extern u8 matching_cue(Cue *, u8);
#endif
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
extern void draw_text_run(const char *, int, int, int);
extern void set_draw_offset(const char *, s16, s16);
extern void mark_text_dirty(void);
extern int draw_end(int, int);
extern void face_actor(Actor *, float);
extern int layer_ready(SceneLayer *);
extern void reset_data(void *), release_actor(Actor *),
    remove_actor(Renderer *, u8, u8), cache_unit_icon(int, int);
extern void setup_screen_info(InfoBox *, int), update_info(InfoBox *),
    setup_actor_info(InfoBox *, int);
extern void prepare_layer_data(SceneData *, u8, s8, int),
    copy_data(void *, void *, int);
extern Actors actor_groups[2];
struct FileIndex {
  int *offsets;
  int id;
};
struct Context {
  struct FileIndex units, assets[2], cutins[2];
  int *offsets;
  int id;
#ifdef SRWZ_MAINLINE
  struct FileIndex backgrounds, bundles;
#else
  struct FileIndex backgrounds, demos[2], bundles;
#endif
  TeamInfo teams[2];
  u8 more[8];
  ActionInfo actions[3];
  u32 action_count;
#ifdef SRWZ_MAINLINE
  u8 side, sequence_mode, show_portrait, show_bands, alternate, show_targets,
      show_panel, cue_a, cue_b, extra;
#else
  u8 side, gap[11], recompute, show_targets, show_gate, show_panel, show_bands,
      pad1, show_portrait, pad2, enabled, cue_d, force_color, rest[5],
      sequence_mode, alternate, show_alt, cue_a, cue_b, extra;
#endif
};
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
  int ids[12], kinds[12];
  char *params[12];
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
extern void release_bank(Renderer *, u8);
extern void init_scene(SceneLayer *, void *, int);
extern u8 scene_a[], scene_b[];

extern char full_shadows[], battle_source[], bad_resource[], cab_source[];
extern int loading(void);
extern void request_data(int, int, int, void *, void *);
extern s8 import_resource(Catalog *, void *, int);
extern void assign_bank(Catalog *, u8, int),
    bind_texture(Renderer *, int, int, void *);
extern Hud *init_hud(Hud *, Battle *, Transform *, int);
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
  s16 x, y;
  float rate, pad, dx, dy;
  u16 count;
  u8 width, height, w, h, alpha, flags;
  u8 color[4], tail[4];
} TileData;
typedef struct {
  u16 u, v;
  u8 group, picture, palette, offset;
} MapTile;
typedef struct {
  TileData *tiles;
  u8 *entries, *map;
} TileMap;
typedef struct {
  u8 *header;
  TileMap maps[];
} Maps;
extern void parse_maps(Maps *);
static inline u8 has_resource(Resource *r) { return r->header != 0; }
static inline u8 add_resource(Resource *r, void *data, int id) {
  if (!has_resource(r)) {
    read_resource(r, data);
    *(s8 *)&r->extra = id;
    return 1;
  }
  return 0;
}

extern void release_part(Part *);
extern void *allocate_bytes(unsigned);
extern void free_bytes(void *);
extern const float portrait_z;
extern void begin_portraits(Portrait *, int *, int *, int);
extern int portrait_status(void);
extern PortraitSlot portrait_slots[4];
extern void init_upload(Upload *, int, int, int, int, int, int, int);
extern void sync_transfer(int), send_upload(Upload *, void *),
    finish_upload(int, int);

/* Fixed placements for both sides. The caller supplies the X sign. */
typedef struct {
  float x, y, z, sx;
} Standby;
extern const Standby standby, positions[];
static inline Hits *shot_hits(Turn *t, u8 n) {
  return (Hits *)(sizeof(Shot) * n + (u8 *)&t->shots[0].hits);
}

extern char no_standard[], no_split[];
extern int map_bank(int, int);
extern int update_tags(Turn *, u8 *);
extern void release_data(void *);

extern u32 reverse_side;
typedef struct {
  int id, bank;
} Mark;
extern Mark marks[];
extern s8 actor_member(Actor *);
/* 108-byte allocation. table[15..16] are the start pointers for
 * the source and cut-in subranges. bytes[3..5] are signed cursors. */
typedef struct {
  void *mem;
  u8 *table[17];
  s8 bytes[6];
  int size, capacity, width, slots, stride, limit, pages;
} Store;
extern Store *world_store;
extern Store *destroy_store(Store *, int);
extern void reset_store(Store *), clear_store(Store *), __dl__FPv(void *);
extern void destroy_actor(Actor *), detach_camera(Hud *),
    detach_effects(Background *), release_scene(SceneLayer *),
    detach_mist(Mist *), detach_mask(Node *), detach_shadow(Shadow *);
extern Part *free_part(Renderer *);
extern Part *bind_part(Part *, void *, Transform *, int);
extern void send_channel(int, int, int, int);
extern volatile float actor_fraction;
extern int next_random(void);
extern float ease_value(float);
static inline u8 attached(void *p) { return p != 0; }
static inline u8 same_mark(Mark *m, u8 bank, u8 id) {
  if (bank == m->bank && id == m->id)
    return 1;
  return 0;
}

extern float sqrtf(float);

/* set_target_info writes directly to the target panel notices. */
typedef Notice TargetInfo;
extern void set_target_info(ActorInfo **, TargetInfo **, Target *, int);

extern void configure_info(InfoBox *, int), prepare_actor(Actor *),
    set_hud_color(Hud *, int);

extern int attach_cutin(SceneLayer *, int);
extern void *alloc_object(unsigned);
extern Store *init_store(Store *);
extern void *cutin_buffer(Store *);
extern void *asset_chunk(void *, int);

extern void *source_buffer(Store *);
extern void init_sources(Store *), init_cutins(Store *),
    configure_store(Store *, int, int);
extern void reset_sources(Store *), reset_cutins(Store *),
    reset_bank_index(Store *);
typedef struct {
  u32 flags;
  u8 attribute, offset;
} SceneHeader;
static inline Store *get_store(void) {
  if (!world_store) {
    Store *s = alloc_object(sizeof(Store));
    if (s)
      s = init_store(s);
    world_store = s;
  }
  return world_store;
}

extern void count_scene(SceneLayer *), set_scene_actors(SceneLayer *);
extern u8 cue_by_id(int);
#ifdef SRWZ_MAINLINE
/* The scene wait command inlines the same two-channel search. */
static inline u8 channel_for_layer(u8 id) {
  u8 result = 0;
  int i;
  Cue *p;
  for (i = 0, p = cues; i < 2; i++, p++) {
    if (id == p->id && p->state > 0) {
      result = 1;
      break;
    }
  }
  return result;
}
#endif
extern void start_gate(Gate *, int);
extern char part_busy[], scene_source[];
extern void start_part(SceneLayer *, u8);

extern u16 extra_index(HitInfo *);
extern int use_attribute(HitInfo *);
extern void *page_buffer(Store *);
extern void load_bank(int, int);
extern int bank_pending(void);
extern void parse_bundle(Bundle *, BundleData *);
static inline u8 *scene_args(SceneLayer *s) {
  return s->script.op[s->script.current].args;
}

/* Five 32-byte rows (SP 0x487830). Rows 2 and 3 use Y ranges
 * 0..111 and 112..223, both with X range 0..639. */
typedef struct {
  float shift, scale;
  int left, right, top, bottom;
  u16 anchor, pad;
  float depth;
} SceneWindow;
extern const SceneWindow scene_windows[];
extern char bad_scene_command[];
extern void compose_scene(LayerInfo *, Transform *, int);
extern u16 tick_part(Part *);
extern void open_view(LayerInfo *), close_view(LayerInfo *),
    render_actor(Actor *);
extern void draw_secondary(Secondary *, Transform *, u8),
    draw_gate(Gate *, Transform *, u8),
    draw_primary(Primary *, Transform *, u8),
    draw_panel(Panel *, Transform *, u8);
extern void draw_target_a(TargetPanel *, Transform *, u8),
    draw_target_b(TargetPanel *, Transform *, u8),
    draw_target_c(TargetPanel *, Transform *, u8);
extern u8 step_widget(Widget *), step_primary(Primary *);
extern void step_targets(TargetPanel *), step_panel(Panel *);
extern int render_cues(SceneData *, int, int, int);
static inline u16 command(SceneLayer *s) {
  return s->script.op[s->script.current].code;
}

extern void scene_idle(SceneLayer *);
extern void await_scene(SceneLayer *);
extern void request_scene(SceneLayer *);
extern void await_triple(SceneLayer *);
extern void request_triple(SceneLayer *);
extern void await_member(SceneLayer *);
extern void request_member(SceneLayer *);
extern void request_extra(SceneLayer *);
extern void await_extra(SceneLayer *);
extern void request_standard(SceneLayer *);
extern void await_standard(SceneLayer *);
extern void request_split(SceneLayer *);
extern void await_split(SceneLayer *);
extern void bind_split(SceneLayer *);
extern void wait_split(SceneLayer *);
extern void clear_parts(SceneLayer *);
extern void clear_scene(SceneLayer *);
extern void start_immediate(SceneLayer *);
extern void start_delayed(SceneLayer *);
extern void scene_cues(SceneLayer *);
extern void wait_scene_cues(SceneLayer *);
extern void trigger_gate(SceneLayer *);
extern void wait_gate(SceneLayer *);
extern void scene_hold(SceneLayer *);
extern void request_bundle(SceneLayer *);
extern void await_bundle(SceneLayer *);
extern void queue_standard_cues(SceneLayer *);
extern void queue_split_cues(SceneLayer *);
extern void request_bank(SceneLayer *);
extern void await_bank(SceneLayer *);
extern void wait_delay(SceneLayer *);
extern void apply_scene_actors(SceneLayer *);

/* append_cue writes the first two bytes and (for role 1) type. */
typedef struct {
  u8 bank, source, side, member, a, b, c, d, e, f, type;
} CueArgs;
extern int append_cue(SceneData *, CueArgs *, u8, u8, s8, u8, s8);
extern int is_pair(Turn *);

extern char bad_hit_type[];

extern void *fill_bytes(void *, int, unsigned);
extern s16 cell_width[], cell_height[], glyph_width[], glyph_height[];
extern void init_cue_window(CueWindow *, u16, u16, u16, u16, u16, u16);
extern void reset_cue_side(CueSide *), reset_cue_data(SceneData *),
    init_cue_data(SceneData *, Portraits *, CueWindow *), init_data(void *);
extern void init_secondary(Secondary *), init_primary(Primary *),
    init_panel(Panel *), init_targets(TargetPanel *), init_gate(Gate *);
extern void reset_targets(TargetPanel *), reset_secondary(Secondary *, int),
    reset_primary(Primary *), reset_panel(Panel *);
extern int find_mark(Actors *, u8, u8), find_empty(Actors *),
    find_extra(Actors *), free_mark(Mark *);
extern int scene_mode;

typedef struct {
  s16 u, v, width, height, cx, pad;
  float angle, x, y;
} NoticePose;
extern const NoticePose notice_poses[];
typedef struct {
  u16 id, icon;
  int uses;
  CueMask traits;
} ExtraCode;
extern const ExtraCode extra_codes[];
extern int extra_icon(HitInfo *);
extern void set_small_number(Secondary *, int),
    set_alt_number(Secondary *, int);
extern void set_extra_icon(Secondary *, int), set_id_icon(Secondary *, int),
    set_bank_icon(Secondary *, int), set_form_icon(Secondary *, int),
    set_special_icon(Secondary *);
extern void draw_small_number(Notice *, int), draw_alt_number(Notice *, int),
    draw_target_number(Notice *, int), draw_other_number(Notice *, int);
extern void extra_notice(Notice *, int), id_notice(Notice *, int),
    bank_notice(Notice *, int), form_notice(Notice *, int),
    special_notice(Notice *);
extern void add_notice(Notice *, int), add_target_notice(Notice *, int),
    place_notice(Notice *, int);
extern void display_amount(Primary *, u32, int);

typedef struct {
  s8 value[6];
} Digits;
extern Digits *init_digits(Digits *);
extern int split_digits(Digits *, u32);
typedef struct {
  s16 x, y;
  u16 width;
  s16 x2, y2, width2;
} GateIcon;
extern const GateIcon gate_icons[];
extern const u8 primary_ticks[][6];
extern void init_digit(Icon *), init_panel_icon(Icon *),
    init_gate_icon(Icon *, int), init_target_icon(Icon *);
extern const float target_depth;
extern const u16 target_uv[][2];
extern int front_side;

extern Dialogue *current_line(CueTrack *);
extern CueEntry *choose_weighted_line(CuePool *);
extern u8 cue_unit_differs(ActorInfo *, CueRule *),
    exclude_unit(ActorInfo *, CueRule *), different_pilot(Pilot *, CueRule *),
    exclude_pilot(Pilot *, CueRule *), exclude_team(TeamInfo *, CueRule *);
extern s16 main_face(CueSide *, u16, u16 *, char **),
    member_face(CueSide *, u16, u16 *, char **, int),
    resolve_face(CueSide *, u16, u16 *, char **);

typedef struct {
  u16 pad;
  CueMask traits;
  u8 gap[6];
} TraitBranch;

extern unsigned byte_length(const char *);
extern char *copy_string(char *, const char *),
    *copy_n(char *, const char *, unsigned),
    *find_string(const char *, const char *);
extern char blank_name[], escape_newline[], unknown_name[], bad_cue_class[],
    service_source[], bad_channel[];
extern u8 hide_dialogue[];
extern void clear_channel(int), start_channel(int, int, int),
    expand_line(char *, const char *), advance_line(SceneData *, u8),
    draw_dialogue(SceneData *);
extern void cue_text(CueWindow *, const char *, s8, s8, int),
    next_row(CueWindow *);
extern u8 exclude_speaker(SceneData *, CueArgs *, CueRule *),
    exclude_context(SceneData *, CueArgs *, CueRule *),
    exclude_situation(SceneData *, CueArgs *, CueRule *);
#ifdef SRWZ_MAINLINE
extern u8 consider_cue(SceneData *, CueArgs *, CuePool *, CueEntry *,
                       const CueSelection *);
#else
extern u8 consider_cue(SceneData *, CueArgs *, CuePool *, CueEntry *);
#endif
extern u8 register_face(SceneData *, Dialogue *, int),
    register_member_face(SceneData *, Dialogue *, int, int);

extern const TraitBranch id_codes[], form_codes[];
extern u8 exclude_group(const ExtraCode *, CueRule *),
    exclude_branch(const TraitBranch *, CueRule *);

extern u8 member_unit_id(CueSide *s, CueRule *r, int i);

extern u8 previous_unit_id(CueSide *s, CueRule *r);

extern u8 main_unit_id(CueSide *s, CueRule *r);

extern u8 member_pilot_id(CueSide *s, CueRule *r, int i);

extern u8 previous_pilot_id(CueSide *s, CueRule *r);

#ifdef SRWZ_MAINLINE
extern u8 main_pilot_id(CueSide *s, CueRule *r, int i);
static inline u8 first_pilot_id(CueSide *s, CueRule *r) {
  return main_pilot_id(s, r, 0);
}
#else
extern u8 main_pilot_id(CueSide *s, CueRule *r);

extern u8 other_pilot_id(CueSide *s, CueRule *r);
#define first_pilot_id main_pilot_id
#endif

extern u8 member_unit_mask(CueSide *s, CueRule *r, int i);

extern u8 previous_unit_mask(CueSide *s, CueRule *r);

extern u8 main_unit_mask(CueSide *s, CueRule *r);

extern u8 member_pilot_mask(CueSide *s, CueRule *r, int i);

extern u8 previous_pilot_mask(CueSide *s, CueRule *r);

#ifdef SRWZ_MAINLINE
extern u8 main_pilot_mask(CueSide *s, CueRule *r, int i);
static inline u8 first_pilot_mask(CueSide *s, CueRule *r) {
  return main_pilot_mask(s, r, 0);
}
#else
extern u8 main_pilot_mask(CueSide *s, CueRule *r);

extern u8 other_pilot_mask(CueSide *s, CueRule *r);
#define first_pilot_mask main_pilot_mask
#endif

extern u8 team_mask(CueSide *s, CueRule *r);

extern Battle active_battle;
extern SceneLayer scene_layers[];
/* Aliases for scene_layers[0].other and the sprite at portraits +160.
 * Their absolute loads and stores are emitted separately by MWCC. */
extern Part *hud_part;
extern Icon portrait_icon;
extern const float hud_depth, name_depth;
extern char occupied_actor[], robot_source[], bad_actor_state[], robot_header[],
    missing_actor[];
extern void sprite_transform(Transform *, Sprite *);
extern Actors *facing_side(Battle *, int);
extern Shadow *free_shadow(Renderer *),
    *init_shadow(Shadow *, Parent *, Transform *, int);
extern void *get_store_slot(Store *, int);
extern void idle_actor(Actor *), request_actor(Actor *), load_actor(Actor *),
    bind_actor(Actor *), hold_actor(Actor *), wait_actor_part(Actor *),
    drop_actor(Actor *);
extern void init_actor_info(InfoBox *), init_screen_info(InfoBox *),
    init_details(InfoBox *), init_alt_info(AltInfo *, u8);
extern void draw_actor_info(InfoBox *, Transform *),
    draw_screen_info(InfoBox *, Transform *),
    draw_details(InfoBox *, Transform *), draw_alt_info(AltInfo *, Transform *);
extern void init_nameplate(Icon *, int);
typedef struct {
  u8 bit0 : 1, unused : 7;
} IconFirst;

typedef struct {
  u32 flags;
  u8 width, height, kind, offset;
} ActorHeader;
typedef struct {
  float step, remaining;
} TravelStep;
extern const TravelStep travel_steps[];
extern void interpolate_pose(Actor *, Transform *), measure_travel(Actor *);
extern int tick_shadow(Shadow *);

extern void init_portrait_back(Icon *, s16, s16),
    init_portrait_front(Icon *, s16, s16);
extern void init_hud_bg(Icon *, s16, s16), init_hud_strip(Icon *, s16, s16),
    init_hud_trim(Icon *, s16, int);
extern void init_hud_pattern(Icon *, s16, s16, int),
    init_hud_shade(Icon *, s16, s16, int), init_hud_edge(Icon *, s16, s16, int);
extern void color_band(HudBand *, int), init_lower_band(HudBand *),
    init_upper_band(HudBand *);

typedef struct {
  u8 pad[29];
  IconBits attr;
} SpriteAttr;

extern const s16 actor_uv[][2], screen_uv[][2], details_uv[][2];

extern void init_notice_base(Icon *, int, int),
    init_notice_center(Icon *, int, int), init_notice_end(Icon *, int, int);
extern void reset_transform(Transform *), apply_color(Transform *, Sprite *);
extern void facing_transform(Transform *, Sprite *, float),
    inverse_scale_transform(Transform *, Sprite *, float),
    inverse_view_transform(Transform *, Sprite *, float);
extern void unit_matrix(Matrix *), matrix_product(Matrix *, Matrix *, Matrix *);
extern void vector_product(Vector *, Vector *, Vector *),
    vector_add(Vector *, Vector *, Vector *),
    vector_translate(Matrix *, Matrix *, Vector *);
extern void sincos_xy(float, float *, float *);
extern Vector *volatile lhs_vector, *volatile rhs_vector,
                                        *volatile offset_vector;
extern Matrix *volatile rotation_matrix;
extern volatile float scratch_angle, scratch_period, scratch_turns;
extern volatile int scratch_count;
extern void clear_transform(Transform *), half_transform(Transform *, float),
    screen_transform(Transform *);
extern void multiply_vector(Vector *, Vector *), add_vector(Vector *, Vector *),
    rotate_xy(Matrix *, float), translate_basis(Matrix *, Vector *),
    scale_basis(Matrix *, Vector *), prepend_matrix(Matrix *, Matrix *);
extern void append_transform(Transform *, Transform *),
    transform_point(Matrix *, Vector *);
extern Tag *reserve_tags(Bin *, u16);
extern void init_bin(Bin *, Bin *),
    materialize_pool(Bin *, void *, int, int, void *);
extern int init_pages(PageTable *, int, int);
extern void clear_catalog(Catalog *), reset_texture_state(Renderer *);
extern void draw_at_depth(Renderer *, Transform *, void *);
typedef struct MapSprite MapSprite;
extern void emit_sprite(Renderer *, Sprite *, Transform *),
    emit_mesh(Renderer *, MapSprite *, Transform *),
    emit_tile(Renderer *, Sprite *, Transform *),
    emit_portrait(Renderer *, Sprite *, Transform *);
extern Picture *texture_picture(TextureHeader *, int);
extern void *texture_address(Picture *, int);
extern u8 *texture_palette(Picture *);
extern GsPair *upload_block(GsPair *, int, int, int, void *, int, int, int, int,
                            int);

static inline void forget_pages(Renderer *r, int bank) {
  int i;
  VramPage *p;
  u32 id;
  VramPage *q;
  u32 off;
  id = (u8)bank;
  for (i = 0; i < 32; i++) {
    off = sizeof(VramPage) * i;
    p = (VramPage *)((u8 *)r + off);
    if (p->bank == id)
      p->valid = 0;
    q = (VramPage *)(off + (u8 *)&r->palettes);
    if (q->bank == id)
      q->valid = 0;
  }
}
/* MWCC folds both loops to a single store each. The original clears
 * +96, +68, +96 in that order, not all eight palette entries. The
 * trip count cannot be identified from the optimized output. */
static inline void forget_textures(Renderer *r, int i) {
  int j;
  for (j = 0; j < 2; j++) {
    int k;
    r->textures[i].slot[j].header = 0;
    for (k = 0; k < 8; k++) {
      r->textures[i].slot[j].palettes[1] = 0;
    }
    for (k = 0; k < 8; k++) {
      r->textures[i].slot[j].header = 0;
    }
  }
}

typedef struct {
  s16 standard;
  u16 pad, id;
  s16 split;
  u8 group, subgroup;
  TraitMask masks;
} PilotIndex;
typedef struct {
  u16 asset, id;
  u8 group, subgroup;
  TraitMask masks;
} RobotIndex;
typedef struct {
  u16 id, bank;
  u8 variant, show, number, alternate;
} WeaponIndex;
typedef struct {
  u8 group, subgroup;
  TraitMask masks;
} BackgroundIndex;
typedef struct {
  PilotIndex *pilots;
  RobotIndex *robots;
  WeaponIndex *weapons;
  BackgroundIndex *backgrounds;
} AssetIndex;
extern char pilots_file[], robots_file[], weapons_file[], backgrounds_file[];
extern void *load_index(char *, int);
extern PilotIndex *pilot_index(AssetIndex *, s16);
extern RobotIndex *robot_index(AssetIndex *, s16);
extern WeaponIndex *weapon_index(AssetIndex *, s16, s8);
extern BackgroundIndex *background_index(AssetIndex *, u16);
extern void load_indices(AssetIndex *), release_indices(AssetIndex *);
typedef struct {
  u8 code, words;
  u16 value;
} KeyCommand;
extern KeyCommand *skip_keys(Keys *);
extern void bind_keys(Keys *, KeyHeader *), start_keys(Keys *),
    advance_key(Keys *), blend_key(Keys *, u16, Frame *);
extern int accept_key(Keys *, u16);
extern void init_view(LayerInfo *, void *, int),
    measure_view(LayerInfo *, float, float, float),
    update_view(LayerInfo *, u16, int), bind_view_keys(LayerInfo *, u8 *);
extern float scene_shift(LayerInfo *), scene_scale(LayerInfo *),
    scene_depth(LayerInfo *);
extern void project_vector(Vector *, Matrix *, Vector *);
extern const Vector single_corners[], paired_corners[], split_corners[];
extern u8 view_enabled[];

extern void setup_text_window(CueWindow *, s16, s16, s16, s16, u8);
extern void init_track(Track *, Bin *), clear_track(Track *);
extern void allocate_store(Store *);
extern VramPage *select_page(PageTable *, u8, u8, u8, u8);

extern char obj_source[], invalid_child[];
extern void *bin_at(Bin *, u16);
extern void build_children(Part *, Parent *), free_children(Part *);
extern void tick_root(AnimNode *, Pass *, Transform *);
extern int tick_child(AnimNode *, Pass *);
extern void bind_node_keys(AnimNode *, Seq *, int);
static inline void copy_tags(u8 *dst, const u8 *src) {
  dst[0] = src[0];
  dst[1] = src[1];
  dst[2] = src[2];
  dst[3] = src[3];
  dst[4] = src[4];
  dst[5] = src[5];
  dst[6] = src[6];
  dst[7] = src[7];
}

extern int valid_tag(Turn *, u8 *);
typedef struct {
  u8 target, index;
  s16 z, x, y;
} NodeTarget;

extern char background_source[], invalid_background[];
extern u8 background_bank;
extern void *background_base;
extern void read_maps(Maps *, void *);
extern void request_background(Background *), load_background(Background *),
    background_ready(Background *), background_idle(Background *),
    reset_background(Background *);
extern Background *init_battle_background(Background *, void *, Transform *,
                                          int);
extern void start_secondary(Secondary *), start_primary(Primary *),
    start_panel(Panel *), show_targets(TargetPanel *, int, int);
extern int notify_allowed;
extern u8 notice_flag_a[], notice_flag_b[], notice_flag_c[], notice_flag_d[];
extern void notify_hit(int, int, int, int, int, int);

typedef struct {
  u16 x, right, y, width, height, extra, base, palette, offset;
  u8 attr, columns, format, tw, th, pad2;
} Tile;
extern GsPair *gif_tag(GsPair *, u64, int, int, int, int, int, int);
extern GsPair *gif_ad(GsPair *, u64, u64);
extern GsPair *gif_rgba(GsPair *, int, int, int, int),
    *gif_xyz(GsPair *, int, int, int, int), *gif_uv(GsPair *, int, int);
extern int upload_portrait(Portraits *);
extern int get_tile(int, Tile *);
extern GsPair *draw_portrait(Portraits *, GsPair *, u32, u32, u32),
    *draw_tile(GsPair *, int, u32, u32);

extern char no_secondary_index[], invalid_hit_class[];
typedef struct {
  u8 code, words, bank, member, group, wait, loops, flags;
} ChildCommand;
extern void attach_actor_part(AnimNode *, ChildCommand *, Turn *),
    attach_other_part(AnimNode *, ChildCommand *, Turn *);
extern int has_extra(HitInfo *);
static inline int hit_class(HitInfo *h) {
  switch (h->flag) {
  case 0:
    return 1;
  case 1:
    if (h->special)
      return 3;
    else if (((u8 *)&h->id)[0])
      return 1;
    else if (h->extra)
      return 4;
    else
      return 1;
  case 2:
    return 2;
  default:
    script_error(invalid_hit_class, h->flag);
    return 1;
  }
}
static inline void replace_child(AnimNode *n, ChildCommand *q, int bank,
                                 s8 slot) {
  if (n->child) {
    release_part((Part *)n->child);
    n->child = 0;
  }
  if (!n->child) {
    Cursor *c;
    Part *p = free_part(&renderer);
    c = &p->cursor;
    if (slot < 0)
      script_error(no_secondary_index);
    c->bank = bank;
    c->actor = slot;
    c->groupId = q->group;
    n->wait = q->wait;
    if (q->loops)
      p->loops = q->loops;
    else
      p->loops = -1;
    p->tag_override = !!(q->flags & 1);
    p->delay = 0;
    n->child = (Track *)bind_part(p, n, &n->transform, 0);
    if (!n->child)
      n->wait = 0;
  }
}

extern const int channel_pan[];
extern char invalid_layer_command[], layer_source[], inactive_view[];
extern void play_channel(int, int, int), tick_shake(Actor *, Sprite *);
static inline void set_part_bank(AnimNode *n, Pass *pass, ChildCommand *q) {
  int other;
  n->tags[5] = q->bank;
  switch (q->bank) {
  case 1:
  case 10:
    other = 1;
    break;
  default:
    other = 0;
    break;
  }
  n->tags[4] = other;
  n->tags[3] = ((Turn *)pass->entry)->side ^ n->tags[4];
}
/* Byte 30 bit 6 bypasses the parent and selects the oriented pose
 * at scene info +1056. The output at node +400 has a bank at +60. */
static inline void child_pose(AnimNode *n, Pass *pass) {
  sprite_transform(&n->transform, &n->keys.output.image);
  if (((IconBits *)&n->keys.output.image.b)[2].bit6)
    combine_matrix(&n->transform, &((LayerInfo *)pass->data)->oriented);
  else
    combine_matrix(&n->transform, &((AnimNode *)n->live)->transform);
  n->keys.output.draw.bank = pass->c->id;
}
static inline void tick_nested(AnimNode *n, Pass *pass) {
  Part *p = (Part *)n->child;
  if (p) {
    switch (tick_part(p)) {
    case 2:
      release_part(p);
      n->child = 0;
      n->wait = 0;
      break;
    case 1:
      if (n->wait > 0)
        n->wait--;
      break;
    }
    if (p->loops > 0)
      pass->busy = 1;
    if (n->wait)
      pass->delta = 0;
  }
}

extern const float offstage_x;
extern int previous_side;
extern void queue_scene_reset(SceneLayer *), prepare_turn(Battle *);
static inline u8 active_scene(Battle *b) {
  int i;
  for (i = 0; i < 2; i++) {
    if (!b->layers[i].locked ? 1 : 0)
      return 1;
  }
  return 0;
}

extern void clear_shake(Actor *), reset_scene_data(SceneLayer *);
extern int reuse_source(SceneLayer *, Turn *, int),
    reuse_target(SceneLayer *, Turn *, int),
    acquire_source(SceneLayer *, Turn *, int),
    acquire_target(SceneLayer *, Turn *, int);

static inline void clear_cache(Cache *c) {
  int i;
  for (i = 0; i < 64u; i++) {
    c->entries[i].b = 0;
    c->entries[i].a = 0;
  }
  c->count = 0;
  c->cursor = 0;
}

static inline void copy_target(Target *dst, const Target *src) {
  dst->index = src->index;
  dst->member = src->member;
  dst->values[0] = src->values[0];
  dst->values[1] = src->values[1];
  dst->values[2] = src->values[2];
  dst->values[3] = src->values[3];
  dst->info = src->info;
  dst->flag = src->flag;
}

extern void setup_hit(SceneLayer *, Turn *),
    setup_hit_member(SceneLayer *, Turn *, int);
extern void locate_target_icon(TargetPanel *, int, int);

static inline int restore_hit(Target *h) {
  return h->flag == 0 && h->info->flag == 0;
}

extern Battle *start_battle(Battle *, void *, Transform *, int);
extern int first_reversal;
extern void bind_scene(Actor *, LayerInfo *, u8);
extern Actor *init_actor(Actor *, Parent *, Transform *, Actor *);
extern SceneLayer *construct_layer(SceneLayer *, void *, Transform *, int);
extern int acquire_index(SceneLayer *, Turn *, int);

typedef struct {
  int hp, en, other, pad;
} Status;
typedef struct {
  Status members[8];
} Values;
extern void source_cost(Source *, Values *),
    target_cost(Target *, Values *, int),
    target_reaction(Target *, ActorInfo *, int);
extern u8 build_split(Turn *, Values *, int, int *);
extern void build_targets(Turn *, Values *, int *),
    build_target(Turn *, Values *, int, int, int *);
extern void setup_hud(Hud *, int), reset_sequence_state(void),
    init_scene_data(SceneLayer *);
#ifndef SRWZ_MAINLINE
extern void cue_params(u8, u8, u8, u8);
#endif
extern void build_timeline(Battle *);

static inline void set_source_group(Shot *q, u32 count, int selected) {
  q->count = count;
  q->selected = selected;
  q->sources[0].index = -1;
  q->sources[1].index = -1;
  q->sources[2].index = -1;
  q->sources[3].index = -1;
}
static inline void set_target_group(Shot *q, u32 count, int selected) {
  q->hits.count = count;
  q->hits.skip = selected;
  q->hits.targets[0].index = -1;
  q->hits.targets[1].index = -1;
  q->hits.targets[2].index = -1;
}
/* At most one hit pays the extra cost across both parts of an
 * action. SP also accepts a reaction supplied by the caller. */
static inline void resolve_hit(Turn *t, Target *p, HitInfo *info, Actors *other,
                               Values *data, int *charged) {
#ifndef SRWZ_MAINLINE
  int supplied;
#endif
  if (*charged > -1 && *charged == p->member) {
    target_cost(p, &data[(u8)!t->side], t->action->charge);
    *charged = -1;
  } else
    target_cost(p, &data[(u8)!t->side], 0);
#ifndef SRWZ_MAINLINE
  supplied = !context->recompute;
  if (supplied)
    p->flag = info->reaction;
  else
#endif
    target_reaction(p, other->members[p->member], t->side ^ 1);
}

static inline void clear_node_tags(u8 *tags, u8 *state, u8 *type) {
  tags[1] = 0;
  tags[4] = 0;
  tags[2] = 0;
  tags[3] = 0;
  tags[0] = 0;
  tags[6] = 0;
  *state = 0;
  *type = 0;
}
static inline Turn *new_turn(Timeline *line, u8 kind) {
  Turn *entry = line->turns + line->size;
  entry->kind = kind;
  line->size++;
  return &line->turns[line->size - 1];
}

/* Keep the running byte displacement separate from the field offset. */
#if defined(__MWERKS__)
#define AK_OFFSET(type, member) ((u32) & ((type *)0)->member)
#else
#define AK_OFFSET(type, member) __builtin_offsetof(type, member)
#endif

/* Alternate playback stores the texture offset at +4 and record
 * offsets at +8. Z loads separate index and payload files. */
typedef struct {
  int count;
} DemoTable;
typedef struct {
  u8 side, extra, actions, sound, pad[12];
} Demo;
typedef struct {
  u16 count, background, key, color, flags, rest[3];
} DemoTeam;
typedef struct {
  int unit_id;
  u32 pilots;
  int hp, en;
} DemoMember;
typedef struct {
  int face;
  u8 pad[8];
  char text[20];
} DemoPilot;
typedef struct {
  u8 flags, mode, selected, weapon;
  u16 damage;
#ifdef SRWZ_MAINLINE
  u8 targets, state, bank, mark, reactions[3], types[3];
#else
  u8 sources, state, bank, mark, reactions[3], types[3];
#endif
} DemoAction;
typedef struct {
  u8 side, mode, pad[14];
} DemoMode;
typedef struct {
  u8 flag, special, extra, form, pad[12];
} DemoHit;
extern DemoMode demo_modes[];
extern DemoHit demo_hits[];
#ifdef SRWZ_MAINLINE
extern int playback_phase;
extern u32 demo_cursor;
typedef struct {
  u8 gap[16];
  u32 *offsets;
  u8 *data;
  int first;
} DemoFiles;
extern DemoFiles demo_files;
extern char op0_seg[], op0_bin[], op1_seg[], op1_bin[], op2_seg[], op2_bin[];
#else
extern int last_demo_sound, demo_cursor;
extern Files demo_files;
#endif
extern CueWindow text_window;
extern AssetIndex asset_db;
extern void play_demo_sound(int, int, int, int, int, int),
    stop_demo_sound(void), wait_sound(int);
extern void bind_animation(Renderer *, Context *, int),
    init_animation(Renderer *), close_animation(Renderer *),
    load_animation_files(Context *);
extern void read_playback(Playback *);
extern void destroy_world(Battle *);
extern u16 battle_tick(Battle *);
#ifdef SRWZ_MAINLINE
extern void request_demo(DemoFiles *, char *, char *);
extern void decode_demo(Demo *, Context *);
#else
extern void bind_demo_texture(Files *),
    request_demo(Files *, struct FileIndex *);
extern void decode_hit(Demo *, ActionInfo *, DemoAction *, int),
    decode_extra_hit(Demo *, ActionInfo *, DemoAction *, int),
    decode_demo(Demo *, Context *);
extern int phase_wait(void), phase_prepare(void), phase_play(void);
#endif

extern int animation_file_id(char *);

extern char srvc_seg[], srvc_bin[];

extern char twp_seg[], twp_bin[];

extern char tbg_seg[], tbg_bin[];

extern char trb_seg[], trb_bin[];

extern char tci_seg[], tci_bin[];

extern char tba_seg[], tba_bin[];

extern char tici_seg[], tici_bin[];

extern char tricmn_seg[], tricmn_bin[];

extern char op_seg[], op_bin[];

extern char st_seg[], st_bin[];

typedef struct {
#ifdef SRWZ_MAINLINE
  u8 show_portrait, show_bands, show_targets, show_panel, alternate, pad1, cue_a,
      reserved[9];
#else
  u8 recompute, show_targets, show_gate, show_panel, show_bands, pad1,
      show_portrait, pad2, enabled, cue_d, force_color, pad[5];
#endif
} AnimationMode;
extern const AnimationMode animation_modes[];

#ifdef SRWZ_MAINLINE
extern void init_notice(Notice *), reset_playback(Playback *, u8),
    init_bins(Renderer *, Bin *, int);
#else
extern void init_notice(Notice *), reset_playback(Playback *, u8, u8),
    init_bins(Renderer *, Bin *, int);
#endif
extern void init_portraits(Portraits *), release_portraits(Portraits *);

extern float battle_depth;
extern const float panel_depth;

typedef struct {
  float y, damage_y;
} NoticeOffset;
extern const MeterStyle meter_styles[];
extern const MeterColor meter_colors[];
extern NoticeOffset notice_offsets[];
extern Transform panel_default;
extern void init_meter(Meter *, int), tick_meter(Meter *, float),
    draw_meter(Meter *, Transform *);
extern Icon *copy_sprite_base(Icon *, Icon *);
extern void draw_meter_digit(Meter *, Transform *, int, int),
    draw_meter_overflow(Meter *, Transform *, int);
extern void init_notice_face(NoticeFace *),
    draw_notice_face(Notice *, Transform *, u8);

typedef struct {
  u16 u, v;
  u8 color, pad;
} NoticeBadge;
extern const NoticeBadge notice_badges[];
extern void draw_notice_base(Notice *, Transform *, u8, float),
    draw_notice_meters(Notice *, Transform *, u8, float);

/* Keep the exact field accesses after copy_sprite_base. The secondary
 * number uses the same icon as source and destination at SP 0x2EE3E8. */
#define COPY_ICON_FIELDS(dst, src)                                             \
  do {                                                                         \
    volatile Icon *out_ = (dst);                                               \
    const Icon *in_ = (src);                                                   \
    volatile Sprite *p = &out_->image;                                         \
    const Sprite *q = &in_->image;                                             \
    p->u = q->u;                                                               \
    p->v = q->v;                                                               \
    p->du = q->du;                                                             \
    p->dv = q->dv;                                                             \
    p->cx = q->cx;                                                             \
    p->cy = q->cy;                                                             \
    p->m[0] = q->m[0];                                                         \
    p->m[1] = q->m[1];                                                         \
    p->m[2] = q->m[2];                                                         \
    p->m[3] = q->m[3];                                                         \
    p->m[4] = q->m[4];                                                         \
    p->m[5] = q->m[5];                                                         \
    p->m[6] = q->m[6];                                                         \
    p->m[7] = q->m[7];                                                         \
    out_->right = in_->right;                                                  \
    out_->bottom = in_->bottom;                                                \
    out_->value = in_->value;                                                  \
    out_->bank = in_->bank;                                                    \
  } while (0)
static inline void copy_icon(Icon *dst, Icon *src) {
  copy_sprite_base(dst, src);
  COPY_ICON_FIELDS(dst, src);
}
static inline void duplicate_number(Notice *n) {
  Icon *src = &n->extra[0];
  copy_sprite_base(&n->extra[1], src);
  COPY_ICON_FIELDS(&n->extra[1], src);
}

extern const u32 number_shift;
extern void draw_notice_effects(Notice *, Transform *, u8, float, u8, u8);
extern void draw_target_marker(TargetPanel *, Transform *, u8, float),
    update_meters(TargetPanel *, u8, float);

extern void init_pilot_info(Pilot *, int), init_member_info(ActorInfo *),
    init_attack_info(AttackInfo *), init_hit_info(HitInfo *);

extern const u32 secondary_shift;

typedef struct {
  float x, y;
} MapShift;
/* The open and close layer sprites share one block starting at LayerInfo +1600.
 */
typedef struct {
  MapShift shift[64];
  u32 elapsed, speed;
  float facing, reverse;
  Maps *maps;
  int bank;
  u32 tick;
  s16 left, right, top, bottom;
  int active;
  float xscale, yscale;
} MapState;
struct MapSprite {
  s16 x, y, z, w;
  float sx, sy, rot;
  u8 color[4];
  u32 mode, b;
  MapState *state;
  u32 mask;
};
extern void upload_pixels(Renderer *, VramPage *, TextureEntry *),
    upload_colors(Renderer *, VramPage *, u8 **);
typedef union {
  GsPair data;
  Quad q;
} PacketTemplate;
extern PacketTemplate packet_templates[7];

#define SEND_PAIR(r, lo, hi)                                                   \
  do {                                                                         \
    (r)->output->value = (lo);                                                 \
    (r)->output->reg = (hi);                                                   \
    (r)->output++;                                                             \
  } while (0)
#define SEND_PIXEL(r, v, z)                                                    \
  do {                                                                         \
    ((u32 *)(r)->output)[0] = 16.0f * (v)[0];                                  \
    ((u32 *)(r)->output)[1] = 16.0f * (v)[1];                                  \
    ((u32 *)(r)->output)[2] = (u32)(z) << 4;                                   \
    ((u32 *)(r)->output)[3] = 0;                                               \
    (r)->output++;                                                             \
  } while (0)
#define SEND_UV(r, u, v) SEND_PAIR(r, ((u64)(u) << 4) | ((u64)(v) << 36), 0)
#define SEND_TINT(r, a, b, c, d)                                               \
  SEND_PAIR(r, (u64)(a) | ((u64)(b) << 32), (u64)(c) | ((u64)(d) << 32))
#define SEND_TEX_BASE(r, p, img, pal)                                          \
  SEND_PAIR(r,                                                                 \
            (u64)(img)->address | ((p)->tex0 & 0x00f80003fc0fc000ULL) |        \
                0x401300000ULL | ((u64)(pal)->address << 37) |                 \
                0x2000000000000000ULL,                                         \
            6)
#define SEND_TEX_OFFSET(r, info, pal, offset)                                  \
  do {                                                                         \
    u64 word =                                                                 \
        ((u64)(pal)->address << 37) | ((info)->tex0 & 0x00f8001fffffffffULL);  \
    SEND_PAIR(r, word | ((u64)(offset) << 56), 22);                            \
  } while (0)
#define SEND_CLAMP(r, u0, u1, v0, v1)                                          \
  SEND_PAIR(r,                                                                 \
            10ULL | ((u64)(u0) << 4) | ((u64)((u1) - 1) << 14) |               \
                ((u64)(v0) << 24) | ((u64)((v1) - 1) << 34),                   \
            8)

#endif
