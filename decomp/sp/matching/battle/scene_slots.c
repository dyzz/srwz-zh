#include "ak.h"

/* 00303760 */
int reuse_slot(SceneLayer *s, int *index, int bank, int id, int slot) {
  Actors *side = &actor_groups[bank];
  int i = find_mark(side, bank, id);
  if (i > -1) {
    Actor *a = &side->actors[i];
    int layer = s->tags[2];
    a->slot = slot;
    a->layer = layer;
    *index = i;
    return i;
  }
  return -1;
}

/* 00303810 */
int acquire_slot(SceneLayer *s, int *index, int bank, int id, int slot) {
  /* At most six marks back eight possible actors. A mark can migrate
   * from an idle opponent. The old owner remains flagged for cleanup. */
  int i;
  Actor *a;
  Actors *side;
  int mark;
  side = &actor_groups[bank];
  if (*index > -1)
    return *index;
  i = find_empty(side);
  if (i >= 0) {
    a = &side->actors[i];
    mark = free_mark(marks);
    if (mark >= 0) {
      {
        Mark *m = &marks[mark];
        m->id = id;
        m->bank = bank;
      }
      {
        int layer = s->tags[2];
        a->slot = slot;
        a->layer = layer;
      }
      a->mark = mark;
      *index = i;
      a->ready = 1;
      a->member = side->members[id];
      return i;
    } else {
      Actors *other = &actor_groups[(u8)!bank];
      int j = find_extra(other);
      if (j >= 0) {
        Actor *donor = &other->actors[j];
        a->mark = donor->mark;
        donor->mark = -1;
        {
          Mark *m = &marks[a->mark];
          m->id = id;
          m->bank = bank;
        }
        {
          int layer = s->tags[2];
          a->slot = slot;
          a->layer = layer;
        }
        *index = i;
        a->ready = 1;
        donor->guest = 1;
        a->member = side->members[id];
        return i;
      }
    }
  }
  i = find_extra(side);
  if (i > -1) {
    a = &side->actors[i];
    {
      Mark *m = &marks[a->mark];
      m->id = id;
      m->bank = bank;
    }
    {
      int layer = s->tags[2];
      a->slot = slot;
      a->layer = layer;
    }
    *index = i;
    a->guest = 1;
    a->ready = 1;
    a->member = side->members[id];
    return i;
  }
  return -1;
}

/* 00303A60 */
int reuse_source(SceneLayer *s, Turn *t, int i) {
  Shot *q = AT_INDEX(Shot, t->shots, s->tags[2]);
  Source *p = AT_INDEX(Source, q->sources, i);
  return reuse_slot(s, &p->index, t->side, (u8)p->member, i);
}

/* 00303AA0 */
int reuse_target(SceneLayer *s, Turn *t, int i) {
  Shot *q = AT_INDEX(Shot, t->shots, s->tags[2]);
  Target *p = AT_INDEX(Target, q->hits.targets, i);
  return reuse_slot(s, &p->index, t->side ^ 1, (u8)p->member, i);
}

/* 00303AE0 */
int acquire_source(SceneLayer *s, Turn *t, int i) {
  Shot *q = AT_INDEX(Shot, t->shots, s->tags[2]);
  Source *p = AT_INDEX(Source, q->sources, i);
  return acquire_slot(s, &p->index, t->side, (u8)p->member, i);
}

/* 00303B20 */
int acquire_target(SceneLayer *s, Turn *t, int i) {
  Shot *q = AT_INDEX(Shot, t->shots, s->tags[2]);
  Target *p = AT_INDEX(Target, q->hits.targets, i);
  return acquire_slot(s, &p->index, t->side ^ 1, (u8)p->member, i);
}

/* 00303B60 */
int acquire_index(SceneLayer *s, Turn *t, int i) {
  Shot *q = AT_INDEX(Shot, t->shots, s->tags[2]);
  Source *p = AT_INDEX(Source, q->sources, i);
  return acquire_slot(s, &p->index, t->side, i, i);
}
