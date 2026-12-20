#include "ak.h"

/* 00301A60 */
void detach_mask(Node *n) { n->live = 0; }

/* 00301A70 */
void reset_mist(Mist *m) {
  m->left = -160.0f;
  m->right = 160.0f;
  m->direction = -1;
  m->scale = 1;
  m->duration = 5;
  m->elapsed = 0;
  init_surface(&m->first);
  init_strip(&m->second);
}

/* 00301AD0 */
void render_mist(Mist *m) {
  copy_transform(&m->transform, &overlay_default);
  m->transform.local.scale.v[0] = (float)m->scale;
  m->transform.local.scale.v[1] = 1.0f;
  m->transform.local.scale.v[2] = 1.0f;
  m->transform.local.scale.v[3] = 0.0f;
  combine_matrix(&m->transform, m->owner);
  m->first.offset = -240;
  m->first.width = 400 * m->elapsed / m->duration;
  draw_node(&renderer, &m->transform, &m->first);
  m->second.offset = m->first.offset + m->first.width;
  draw_node(&renderer, &m->transform, &m->second);
}

/* 00301C30 */
void mist_idle(Mist *m) { render_mist(m); }

/* 00301C40 */
void step_mist(Mist *m) {
  render_mist(m);
  if (m->direction == 1) {
    m->elapsed += (u8)!playback.lock;
    if (m->elapsed == m->duration)
      m->state = 0;
  } else {
    m->elapsed -= (u8)!playback.lock;
    if (!m->elapsed)
      m->state = 0;
  }
}

/* 00301CE0 */
Mist *init_mist(Mist *n, Battle *parent, Transform *owner, int mode) {
  n->owner = owner;
  reset_mist(n);
  n->type = 8;
  n->live = parent;
  n->tags[0] = parent->tags[0];
  n->tags[1] = parent->tags[1];
  n->tags[2] = parent->tags[2];
  n->tags[3] = parent->tags[3];
  n->tags[4] = parent->tags[4];
  n->tags[5] = parent->tags[5];
  n->tags[6] = parent->tags[6];
  n->tags[7] = parent->tags[7];
  return n;
}

/* 00301D70 */
int tick_overlay(Mist *m) {
  switch (m->state) {
  case 0:
    mist_idle(m);
    break;
  case 1:
    step_mist(m);
    break;
  default:
    script_error(mist_error, mist_source, AK_VERSION(187, 183));
    break;
  }
  return 0;
}

/* 00301DE0 */
void detach_mist(Mist *m) { m->live = 0; }

/* 00301DF0 */
void set_mist(Mist *m, s8 scale, s8 dir) {
  m->state = 1;
  m->direction = dir;
  m->scale = scale;
}
