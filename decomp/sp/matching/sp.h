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
extern signed char viewer_state[400];
int exit_requested(void);
int start_requested(void);
int menu_needs_background(u8 n);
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
extern int validate(void *, int);
extern void sync_config(void *), sound(int), error_msg(void), pop(void),
    stop(void *), reset(int);
int viewer_confirm(int cursor);
extern int (*phase)(void);
extern int gfx;
extern int finish(int);
int battle_drive(int cursor, int *status);

void clear_menu(void);
void *viewer_idle(void *cursor);
extern s16 slots[853][21];
typedef struct {
  char bytes[40];
} Weapon;
extern Weapon weapons[];
Weapon *weapon_record(s16 unit, s16 slot);
extern void snapshot(void *), apply_config(void *);
void state_reset(void);
void apply_menu(void);
typedef struct {
  char b[304];
} Team;
typedef struct {
  char b[660];
  Team team[2];
} Settings;
typedef struct {
  s16 unit, variant;
} Unit;
typedef struct {
  Unit key;
  int pilot;
  int aux;
  s16 slot;
} Entry;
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
