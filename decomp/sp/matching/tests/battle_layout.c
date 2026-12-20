/* Layout assertions are compiled for a 32-bit little-endian MIPS target.
 * Host tests below use native pointer sizes and explicitly serialize EE data.
 */
#include "ak.h"

#define SIZE(T, n) _Static_assert(sizeof(T) == n, #T)
#define OFF(T, field, n) _Static_assert(AK_OFFSET(T, field) == n, #T "." #field)

SIZE(void *, 4);
SIZE(ActorInfo, 200);
OFF(ActorInfo, profile.max_hp, 180);
OFF(ActorInfo, profile.hp, 184);
OFF(ActorInfo, profile.max_en, 188);
OFF(ActorInfo, profile.en, 190);
OFF(ActorInfo, other, 194);
SIZE(TeamInfo, 1628);
OFF(TeamInfo, members, 8);
OFF(TeamInfo, flags, 1608);
OFF(TeamInfo, count, 1620);
SIZE(AttackInfo, 16);
SIZE(HitInfo, 32);
OFF(HitInfo, amount, 20);
OFF(HitInfo, reaction, 26);
SIZE(ActionInfo, 304);
OFF(ActionInfo, hits, 64);
OFF(ActionInfo, split_sources, 160);
OFF(ActionInfo, split_hits, 192);
OFF(ActionInfo, selected, 256);
OFF(ActionInfo, layers, 272);
OFF(ActionInfo, side, 276);
OFF(ActionInfo, split, 284);
OFF(ActionInfo, charged_member, 289);
OFF(ActionInfo, charge, 290);
SIZE(Context, 4296);
OFF(Context, teams, 80);
OFF(Context, actions, 3344);
OFF(Context, action_count, 4256);
OFF(Context, side, 4260);
OFF(Context, recompute, 4272);
OFF(Context, sequence_mode, 4288);
SIZE(Status, 16);
SIZE(Values, 128);
SIZE(Source, 28);
SIZE(Target, 32);
OFF(Source, info, 24);
OFF(Target, info, 24);
OFF(Target, flag, 28);
SIZE(Shot, 224);
OFF(Shot, hits, 120);
OFF(Shot, hits.count, 220);
SIZE(Turn, 468);
OFF(Turn, shots, 16);
OFF(Turn, count, 464);
SIZE(Timeline, 2816);
OFF(Timeline, size, 2808);
OFF(Timeline, index, 2812);
SIZE(LayerInfo, 2176);
SIZE(Actors, 5312);
SIZE(Actor, 1296);
OFF(Actor, active.local.translation, 752);
OFF(Actor, staging.local.translation, 944);
OFF(Actor, distance, 1248);
OFF(Actor, scripted.world.m.col[3], 624);
SIZE(Battle, 23888);
OFF(Battle, script, 224);
OFF(Battle, sides, 1040);
OFF(Battle, layers, 14976);
OFF(Battle, layerCount, 23840);
OFF(Battle, sequence_mode, 23880);
OFF(Renderer, scenes, 0xd1540);
OFF(Renderer, timeline, 0xd2640);
OFF(Renderer, direction, 0xd3178);
