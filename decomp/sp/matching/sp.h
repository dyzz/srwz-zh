#ifndef SRWZ_SP_H
#define SRWZ_SP_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef struct {
  u8 offset, mode;
  u16 pad;
} Group;
typedef struct {
  u8 id, repeat;
} Item;
typedef struct {
  int header;
  Group *groups;
  Item *items;
  u32 *offsets;
  u32 *base;
  int extra;
} Resource;
typedef struct {
  u16 type, duration;
} Seq;
typedef struct {
  u8 bank, actor, id, unk;
  Resource *res;
  Seq *seq;
  u16 time, pad;
  Group *group;
  Item *items;
  u8 groupId, item, left, seqId;
} Cursor;
static inline u8 repeat_count(const Item *item) {
  u8 count;
  if (item->repeat)
    count = item->repeat;
  else
    count = 1;
  return count;
}

void cursor_attach(Cursor *c, Resource *r, u8 id);
int sequence_advance(Cursor *c, u8 dt);
int rewind_seq(Cursor *c);
void bind_seq(Cursor *c);
void reset_seq(Cursor *c);
void cursor_detach(Cursor *c);

int exit_requested(void);
int start_requested(void);
int menu_needs_background(int n);
int menu_top(void);
void menu_push(signed char n);
typedef signed char s8;
typedef short s16;
typedef struct {
  Resource resources[32];
  s8 indices[12][4];
} Catalog;
Resource *resource_lookup(Catalog *t, u8 bank, u8 slot);
typedef struct {
  int pad;
  int unk;
  void **head;
} Queue;
void *queue_front(Queue *q);
void cursor_clear(Cursor *c);
typedef struct {
  Cursor *c;
  int data;
  void *entry;
  void *layer;
  int field, busy;
  u8 delta;
} Pass;
void pass_init(Pass *x, Cursor *c, int *layer, void *entry);
int tick_layer(Pass *p, u8 *layer, u8 *owner);
extern void *config, *audio;
extern int validate(void *, void *);
extern void sync_config(void *), sound(int), error_msg(void), stop(void *),
    reset(s8);
int pop(void);
int viewer_confirm(int cursor);
extern int (*phase)(void);
extern int gfx;
extern int finish(int);
int battle_drive(int cursor, int *status);

void clear_menu(void);
int viewer_idle(int cursor);
extern s16 slots[853][21];
typedef struct {
  char before[10];
  s16 power;
  u8 bytes[14];
  u8 bit0 : 1, wide : 1, tri : 1, other : 1, combo : 1, rest : 3;
  u8 hidden;
  char after[12];
} Weapon;
extern Weapon weapons[];
Weapon *weapon_record(s16 unit, s16 slot);
extern void snapshot(void *), apply_config(void *);
void state_reset(void);
void apply_menu(void);
/* EE copies this key as two halfwords. Its packed value is also compared
 * as a single word. Preserve the 2-byte alignment of the original member. */
#pragma pack(2)
typedef union {
  struct {
    s16 unit, variant;
  } id;
  u32 packed;
} Unit;
#pragma pack()
typedef struct {
  Unit key;
  Unit pilots[2];
  s16 slot;
  char reserved[22];
} Entry;
typedef struct {
  s16 misc[5], count, id;
  Unit units[4], pilots[4];
  u8 from[4];
  u8 reserved[10];
} Combination;
typedef struct {
  u8 attack_side, unknown;
  s16 kind;
  int flags;
  Entry member[6];
  u8 reserved[10];
  u8 member_status, support_status[2], extra_status[2], last_status;
  Combination combo;
  struct {
    u8 a : 1, b : 1, c : 1, selected : 1, active : 1, high : 3;
  } available[2];
  u8 status;
  struct {
    u8 low : 2, support : 2, extra : 2, last : 1, high : 1;
  } active;
} Team;
typedef struct {
  Unit units[2];
} PilotPair;
typedef struct {
  Unit key;
  PilotPair pilots;
} MemberChoice;
typedef struct {
  u8 action[8];
  MemberChoice members[5];
  s8 slot;
  s8 support_slot, second_slot;
  u8 first : 1, second : 1, formation : 2, support : 2, extra : 2;
  u8 last : 1, padding : 7;
  u8 flags;
  s16 team;
} SideCopy;
typedef struct {
  u8 low : 1, attacker : 1, music_mode : 2, top : 4;
  u8 unknown;
  s16 music;
  u8 value, flag;
} OptionCopy;
typedef struct {
  SideCopy side[2];
  OptionCopy opts;
} Snapshot;
typedef struct {
  s16 data[9];
} PackedActor;
typedef struct {
  u8 data[6];
} PackedOrder;
typedef struct {
  s16 id;
  PackedActor actors[3];
  s16 mapping[3];
} PackedCombo;
typedef struct {
  u16 flags[2];
  PackedActor attack[3], defense[3], support[2];
  s8 guard_index, repeat;
  PackedCombo combos[2];
  PackedOrder attack_order[3], squad[2], defend_order[3], support_order;
  s8 formation, reserved;
  u8 icons[2];
  s16 groups[2], music, line;
  u8 attacker, pad;
} BattleRequest;
typedef struct {
  Snapshot choices;
  u8 has_copy, pad;
  Snapshot applied;
  BattleRequest request;
  Team team[2];
  s16 track;
  char unknown[64];
  Snapshot history[16];
  char gap[2];
  int history_count, history_pos;
  s8 unused, direction;
  u8 had_undo, had_redo;
} Settings;
typedef struct {
  s8 step, path[8], top, side, sub, pos, mode;
  s16 reserved;
  Unit saved;
  s8 exit, start;
  u8 stay, commit, units, pilots, weapons, mode_open, actions;
  s8 depth;
  u8 options, pad;
  Snapshot unit_copy;
  u8 units_saved, pad2;
  Snapshot pilot_copy;
  u8 pilots_saved, pad3;
} Viewer;
extern Viewer viewer_state;
extern Entry *member(Team *, s8);
Unit viewer_unit(Settings *cfg, s8 side, s8 pos);
s16 viewer_slot(Settings *cfg, s8 side, s8 pos);
s8 remove_resource(Catalog *t, u8 bank, u8 slot);
typedef struct {
  s16 a, b, c, d;
  float sx, sy, rotation;
  u8 col[4];
  int enabled, aux, src, data, extra;
} Image;
void image_init(Image *x, int src);
void image_tint(Image *x, s16 c, int data);
typedef struct {
  s16 x, y, z, w;
  float sx, sy, rot;
  u8 color[4];
  u32 a, b;
  s16 u, v, du, dv, cx, cy;
  u8 m[8];
} Sprite;
void sprite_init(Sprite *x);
void effect_init(Sprite *x, int sx, int sy, s16 z);
#endif
