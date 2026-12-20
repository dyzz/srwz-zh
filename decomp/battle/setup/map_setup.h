#ifndef SRWZ_MAP_SETUP_H
#define SRWZ_MAP_SETUP_H
#include "ak.h"

/* Views reached by the battle animation converter only. A field name describes
 * its use here. Gaps preserve observed EE offsets, not full map object sizes.
 */

typedef struct MapUnit MapUnit;
typedef struct {
  int count;
  MapUnit *members[4];
} BackupList;
typedef struct {
  int count, unused[4];
  MapUnit *members[4];
  int more[4];
  int forms[4];
  int weapons[4];
} CombinedList;
typedef struct {
  u8 pad[10];
  u16 active;
  u8 extra[14];
  u8 one : 1, paired : 1, multi : 1, preferred : 1, other : 4;
  u8 group;
} WeaponBits;
typedef struct {
  WeaponBits *info;
  u8 extra[4];
} FormSlot;
typedef struct {
  s16 id;
} UnitIdentity;
typedef struct {
  u16 id;
  char text[84];
  u8 special;
  u8 more[AK_VERSION(176, 178) - 87];
} PilotEntry;
typedef struct {
  PilotEntry *entry;
} MapPilot;
struct MapUnit {
  FormSlot weapons[21];
  UnitIdentity *model;
  u8 pad[4];
  MapPilot *pilots[6];
  u8 pad2[12];
  int max_hp, hp;
  u8 pad3[20];
  s16 max_en, en;
};

typedef struct {
  u8 head[8];
  MapUnit *members[3];
  u8 more[5], key, pad[11], faction;
  u8 reserved[70], x, y, pad2[7], layer;
} Squad;
typedef struct {
  int count;
  int unused[3];
  MapUnit *members[4];
} PartnerList;
typedef struct {
  u8 data[8];
  Squad *source;
  u8 extension[96];
  s8 kinds[1136];
  Squad *target;
  u8 tail[3120];
  s16 playback_id;
  u8 option;
} Encounter;
typedef struct {
  u8 mode, pad;
  s16 index;
  MapUnit *member;
  Squad *squad;
  u8 arg, kind;
  s16 cost, weapon;
  WeaponBits **weapon_info;
  PartnerList *partners;
  BackupList *backup;
  int other;
  CombinedList *combined;
} SourceOrder;
typedef struct {
  u8 mode, head[3];
  MapUnit *member;
  Squad *squad;
  int amount;
  u8 effect, pad[2], flags;
  u8 rest[2];
  s8 response, barrier;
  MapUnit *payer;
  s16 modifier;
  u8 pad2[6];
  MapUnit *cover;
} TargetOrder;
typedef struct {
  u32 flags;
  SourceOrder *source;
  TargetOrder *target;
} Result;
/* The regular and extra-member passes read different per-action counts. */
typedef struct {
  s16 counts[3];
  u8 gap[234];
  Result *results[3][3];
  u8 more[6960 - 276];
  s16 active[3];
  u8 extra[10084 - 6966];
  int actions, counter;
} Resolutions;
/* 68-byte work record. Fields through intro are packed into the tail of the
 * corresponding 304-byte ActionInfo. The payer is resolved to a slot last. */
typedef struct {
  int selected, skip, count, targets, layers, side, mode;
  int split, triple, wide, paired, intro;
  MapUnit *guard;
  int special, charged;
  MapUnit *payer;
  int charge;
} TurnWork;
typedef struct {
  u8 id, more[47];
} MapInfo;
typedef struct {
  u8 padding : 3, sequence : 1, rest : 4;
} StageBits;
extern Context map_animation;
extern Context *setup_output;
extern Encounter *encounter;
extern Resolutions *resolved;
extern int first_side, side_count[2];
extern MapUnit *side_members[2][8];
extern TurnWork action_work[3];
extern u8 cost_history[];
extern s16 stage_id[];
extern MapInfo stage_info[];
extern StageBits stage_bits[];
extern void init_battle_info(Context *);
#ifdef SRWZ_MAINLINE
extern void select_animation_mode(Context *, u8, u8, u8, u8);
#else
extern void select_animation_mode(Context *, u8, u8, u8, u8, u8);
#endif
extern void clear_costs(void *);
typedef struct {
  u8 attack[16], source[16], effect[16], response[16], barrier[16];
} ActionCodes;
extern const ActionCodes action_codes;
extern int choose_form(MapUnit *, int *);
extern int secondary_form(MapUnit *);
extern u8 combined_cost(MapUnit *, int);
extern int link_id(int, int);
extern int link_slot(int, int);

typedef struct {
  u8 gap[8];
  s16 cost;
} HitEffect;

extern int use_response(void *, MapUnit *, s8);
extern int use_barrier(void *, MapUnit *, s8);
extern int response_cost(MapUnit *, Squad *, s8);
extern int barrier_cost(MapUnit *, Squad *, s8);
extern HitEffect *get_effect(s8);
typedef struct {
  u8 pad, tile, other[6];
} MapCell;
typedef struct {
  u8 pad[25], surface, upper, lower;
} Terrain;
extern MapCell (*map_grid)[44];
extern Terrain *terrain;
extern int redirect_squad(Squad *);
extern Squad *resolve_squad(Squad *, int);
extern int squad_layer(Squad *);
typedef struct {
  u8 bit0 : 1, bit1 : 1, bit2 : 1, bit3 : 1, bit4 : 1, bit5 : 1, more : 2;
} FlagByte;
typedef struct {
  FlagByte lo, hi;
} FlagPair;
extern int has_variants(Squad *, Squad *);
extern void list_variants(Squad *, int, Squad *, s16 *, s16 *, FlagPair *);

#ifdef SRWZ_MAINLINE
extern s16 pilot_groups[];
#else
extern s16 pilot_groups[][8];
#endif
extern PilotEntry pilot_entries[];
extern u8 stage_variant[];
extern int pilot_portrait(s16, int), story_flag(int);
extern int pilot_state_a(MapPilot *), pilot_state_b(MapPilot *);
extern int unit_state_a(MapUnit *), unit_state_b(MapUnit *),
    unit_state_c(MapUnit *), unit_state_d(MapUnit *);

extern void begin_battle_setup(Encounter *, Resolutions *);
extern void prepare_animation(void);
#endif
