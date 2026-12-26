#include "ak.h"

/* 00302F70 */
void bind_actor(Actor *a) {
  Part *p;
  Shadow *sh;
  if (a->anim)
    script_error(occupied_actor, robot_source, AK_VERSION(750, 703));
  a->anim = free_part(&renderer);
  p = a->anim;
  {
    u8 slot = a->tags[0];
    p->cursor.bank = a->tags[3];
    p->cursor.actor = slot;
  }
  p->cursor.groupId = 1;
  p = a->anim;
  p->tag_override = 0;
  p->delay = 0;
  a->anim->loops = -1;
  bind_part(a->anim, a, &a->transform, 0);
  a->shadow = free_shadow(&renderer);
  {
    u16 height = a->shadow_h;
    sh = a->shadow;
    sh->w = a->shadow_w;
    sh->h = height;
  }
  a->shadow->z = -32;
  init_shadow(a->shadow, (Parent *)a, &a->transform, 0);
  a->state = 4;
}

/* 00303060 */
void hold_actor(Actor *a) {}

/* 00303070 */
void wait_actor_part(Actor *a) {
  if (!a->anim)
    a->state = 4;
}

/* 00303090 */
void drop_actor(Actor *a) {
  release_actor(a);
  a->state = 0;
}

/* 003030C0 */
Actor *init_actor(Actor *a, Parent *parent, Transform *owner, Actor *self) {
  a->owner = owner;
  a->type = 2;
  a->anim = 0;
  a->shadow = 0;
  a->live = parent;
  a->tags[0] = parent->tags[0];
  a->tags[1] = parent->tags[1];
  a->tags[2] = parent->tags[2];
  a->tags[3] = parent->tags[3];
  a->tags[4] = parent->tags[4];
  a->tags[5] = parent->tags[5];
  a->tags[6] = parent->tags[6];
  a->tags[7] = parent->tags[7];
  a->shadow_ticks = -1;
  return a;
}

/* 00303130 */
int tick_actor(Actor *a) {
  switch (a->state) {
  case 0:
    idle_actor(a);
    break;
  case 2:
    request_actor(a);
    break;
  case 3:
    load_actor(a);
    break;
  case 1:
  case 4:
    hold_actor(a);
    break;
  case 5:
    wait_actor_part(a);
    break;
  case 6:
    drop_actor(a);
    break;
  case 7:
    bind_actor(a);
    break;
  default:
    script_error(bad_actor_state, robot_source, AK_VERSION(886, 835));
  }
  return 0;
}
