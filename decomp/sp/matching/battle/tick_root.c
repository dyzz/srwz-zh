#include "ak.h"

/* 00300580 */
void tick_root(AnimNode *n, Pass *pass, Transform *t) {
  KeyCommand *commands[8];
  if (accept_key(&n->keys, pass->c->time)) {
    s8 count = n->keys.commands;
    int i;
    for (i = 0; i < count; i++)
      commands[i] = skip_keys(&n->keys);
    advance_key(&n->keys);
    for (i = 0; i < count; i++) {
      switch (commands[i]->code) {
      case 0:
      case 1:
      case 2:
      case 3:
        break;
      case 4: {
        SceneLayer *s = (SceneLayer *)n->live;
        if (s->running > 0)
          s->running--;
        break;
      }
      case 5:
        if (((Turn *)pass->entry)->kind != 1)
          attach_cutin(pass->layer, 7);
        break;
      case 6:
        show_targets(&((SceneLayer *)pass->layer)->targets, 1, 3);
        break;
      case 7: {
        Hits *h;
        HitInfo *hit;
        start_secondary(&((SceneLayer *)pass->layer)->second);
        h = shot_hits(pass->entry, n->tags[2]);
        hit = h->targets[h->skip].info;
        if (hit->flag != 2 && !hit->special)
          start_primary(&((SceneLayer *)pass->layer)->first);
        if (hit->kind) {
          start_panel(&((SceneLayer *)pass->layer)->panel);
          ((SceneLayer *)pass->layer)->notified = 1;
          if (notify_allowed)
            notify_hit(30, 0, 0, 0, 0, 0);
          *notice_flag_a = 0;
          *notice_flag_c = 0;
          *notice_flag_b = 255;
          *notice_flag_d = 255;
        }
        break;
      }
      }
    }
  }
  sprite_init(&n->keys.output.image);
  blend_key(&n->keys, pass->c->time, &n->keys.output);
  sprite_transform(&n->transform, &n->keys.output.image);
  combine_matrix(&n->transform, t);
}
