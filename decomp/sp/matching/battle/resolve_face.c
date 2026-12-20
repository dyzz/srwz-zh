#include "ak.h"

/* 002EFD90 */
s16 main_face(CueSide *s, u16 id, u16 *face, char **data) {
  ActorInfo *a;
  int i;
  Pilot *p;
  a = s->main;
  p = &a->profile.pilots[0];
  if (p->id == id) {
    *face = p->face;
    *data = p->data;
    return 0;
  }
  for (i = 1; i < 7; i++) {
    p = &a->profile.pilots[i];
    if (p->face >= 0 && p->id == id) {
      *face = p->face;
      *data = p->data;
      return i;
    }
  }

  return -1;
}

/* 002EFE20 */
s16 member_face(CueSide *s, u16 id, u16 *face, char **data, int i) {
  ActorInfo *a = s->members[i];
  Pilot *p;
  if (!a)
    return -1;
  p = &a->profile.pilots[0];
  if (p->id == id) {
    *face = p->face;
    *data = p->data;
    return 0;
  }
  return -1;
}

/* 002EFE80 */
s16 resolve_face(CueSide *s, u16 id, u16 *face, char **data) {
  int i;
  ActorInfo *a;
  Pilot *p;
  ActorInfo *b;
  int target = id;
  a = s->main;
  p = &a->profile.pilots[0];
  if (p->id == target) {
    *face = p->face;
    *data = p->data;
    return 0;
  }
  for (i = 1; i < 7; i++) {
    p = &s->main->profile.pilots[i];
    if (p->face >= 0 && p->id == target) {
      *face = p->face;
      *data = p->data;
      return i;
    }
  }

  for (i = 0; i < 3; i++) {
    b = s->members[i];
    if (b) {
      p = &b->profile.pilots[0];
      if (p->id == target) {
        *face = p->face;
        *data = p->data;
        return 0;
      }
    }
  }
  /* The fallback rechecks main with the loop's final index (3). */
  if (a) {
    p = &a->profile.pilots[0];
    if (p->id == target) {
      *face = p->face;
      *data = p->data;
      return i;
    }
  }
  return -1;
}
