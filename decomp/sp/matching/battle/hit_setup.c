#include "ak.h"

/* 00303380 */
void setup_hit(SceneLayer *s, Turn *t) {
  Hits *hits = shot_hits(t, s->tags[2]);
  Target *hit = &hits->targets[hits->skip];
  HitInfo *info = hit->info;
  Notice *n;
  switch (info->flag) {
  case 0:
    if (!hit->flag && s->extraFlag)
      s->variant = 4;
    else
      s->variant = 1;
    break;
  case 1:
    if (info->special)
      s->variant = 3;
    else if (((u8 *)&info->id)[0])
      s->variant = 1;
    else if (info->extra)
      s->variant = 3;
    else
      s->variant = 1;
    break;
  case 2:
    s->variant = 2;
    break;
  default:
    s->variant = 1;
    break;
  }
  s->variant += (u8)(5 * scene_mode);
  n = &renderer.notices[s->tags[2]];
  s->targets.items[0] = n;
  place_notice(n, 0);
#ifndef SRWZ_MAINLINE
  if (info->kind)
    n->face.flag = 1;
  else
    n->face.flag = 0;
#endif
  if (info->extra)
    set_extra_icon(&s->second, extra_icon(info));
  if (((u8 *)&info->id)[0])
    set_id_icon(&s->second, ((u8 *)&info->id)[1]);
  if (info->variant)
    set_bank_icon(&s->second, ((u8 *)&info->bank)[1]);
  if (info->form)
    set_form_icon(&s->second, info->mark);
  if (info->special)
    set_special_icon(&s->second);
  if (info->show) {
    if (info->alternate)
      set_alt_number(&s->second, info->number);
    else
      set_small_number(&s->second, info->number);
  }
  {
    int val = info->amount;
    int kind = info->kind;
    Primary *p = &s->first;
    display_amount(p, val, kind);
  }
}

/* 003035D0 */
void setup_hit_member(SceneLayer *s, Turn *t, int i) {
  Shot *shot = AT_INDEX(Shot, t->shots, s->tags[2]);
  HitInfo *info = AT_INDEX(Target, shot->hits.targets, i)->info;
  Notice *n = &renderer.notices[i];
  s->targets.items[i] = n;
  place_notice(n, i);
#ifndef SRWZ_MAINLINE
  if (info->kind)
    n->face.flag = 1;
  else
    n->face.flag = 0;
#endif
  if (info->extra)
    add_target_notice(n, 2);
  else if (info->special)
    add_target_notice(n, 3);
  if (((u8 *)&info->id)[0])
    add_target_notice(n, 1);
  if (info->variant)
    add_target_notice(n, 0);
  if (info->flag == 2) {
    if (info->form)
      add_target_notice(n, 5);
    else
      add_target_notice(n, 4);
  }
  if (info->show) {
    if (info->alternate)
      draw_other_number(n, info->number);
    else
      draw_target_number(n, info->number);
  }
}
