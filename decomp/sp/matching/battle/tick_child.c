#include "ak.h"

static inline void child_sound(int pan, int bank, int slot) {
#ifdef SRWZ_MAINLINE
  send_channel(pan, bank, slot, 1);
#else
  play_channel(pan, bank, slot);
#endif
}

/* 00300800 */
int tick_child(AnimNode *n, Pass *pass) {
  /* Snapshot the commands before advancing to the next key. Preserve
   * the stores even on paths rejecting any nonempty command list.
   * Eight slots fit in the compiled frame. No bounds check is emitted. */
  KeyCommand *commands[8];
  int i;
  switch (n->keys.header->type) {
  case 128:
  case 129: { /* Tagged actor, with optional placement data. */
    Actor *actor;
    if (!valid_tag(pass->entry, n->tags))
      break;
    actor = AT_INDEX(Actor, actor_groups[n->tags[3]].actors, n->tags[0]);
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        ChildCommand *q = (ChildCommand *)commands[i];
        switch (q->code) {
        case 0:
          set_part_bank(n, pass, q);
          n->tags[0] = q->member;
          n->tags[1] = q->member;
          attach_actor_part(n, q, pass->entry);
          break;
        case 1:
          set_part_bank(n, pass, q);
          attach_actor_part(n, q, pass->entry);
          break;
        case 2:
          attach_actor_part(n, q, pass->entry);
          break;
        case 3:
          if (n->child) {
            release_part((Part *)n->child);
            n->child = 0;
            n->wait = 0;
          }
          break;
        case 11: {
          HitInfo *h =
              AT_INDEX(Target, shot_hits(pass->entry, n->tags[2])->targets,
                       n->tags[1])
                  ->info;
          if (h->form) {
            actor->frames = q->bank;
            if (!actor->frames)
              actor->frames = 30;
            actor->ramp = q->member;
            if (!actor->ramp)
              actor->ramp = 14;
            actor->frame = actor->frames;
            child_sound(-8, 2, 0);
          }
          break;
        }
        default:
          return 1;
        }
      }
    }
    sprite_init(&n->keys.output.image);
    blend_key(&n->keys, pass->c->time, &n->keys.output);
    if (actor->frame > 0)
      tick_shake(actor, &n->keys.output.image);
    child_pose(n, pass);
    copy_transform(&actor->scripted, &n->transform);
    tick_nested(n, pass);
    break;
  }
  case 1: {
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        ChildCommand *q = (ChildCommand *)commands[i];
        switch (q->code) {
        case 0:
          set_part_bank(n, pass, q);
          n->tags[0] = q->member;
          n->tags[1] = q->member;
          attach_other_part(n, q, pass->entry);
          break;
        case 1:
          set_part_bank(n, pass, q);
          attach_other_part(n, q, pass->entry);
          break;
        case 2:
          attach_other_part(n, q, pass->entry);
          break;
        case 3:
          if (n->child) {
            release_part((Part *)n->child);
            n->child = 0;
            n->wait = 0;
          }
          break;
        case 12:
          if (!n->tags[6])
            child_sound(channel_pan[q->member], q->bank, 0);
          break;
        case 13:
          if (!n->tags[6]) {
            /* Command 13 uses the third byte as a sound argument. */
            u8 *v = (u8 *)q;
            Turn *t = pass->entry;
            if (t->kind == 1)
              child_sound(v[2], 0, map_bank(1, n->tags[2]));
            else if (t->action->triple)
              child_sound(v[2], 0, map_bank(2, n->tags[1]));
            else
              child_sound(v[2], 0, map_bank(0, 0));
          }
          break;
        default:
          return 1;
        }
      }
    }
    sprite_init(&n->keys.output.image);
    blend_key(&n->keys, pass->c->time, &n->keys.output);
    child_pose(n, pass);
    tick_nested(n, pass);
    break;
  }
  case 133: { /* Dialogue, optionally holding sequence time. */
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        ChildCommand *q = (ChildCommand *)commands[i];
        switch (q->code) {
        case 9:
#ifdef SRWZ_MAINLINE
          if (!context->show_portrait)
            break;
#endif
          switch (q->bank & 127) {
          case 0:
            prepare_layer_data(&((SceneLayer *)pass->layer)->data, 1,
                               (s8)q->member, n->tags[2]);
            break;
          case 1:
            prepare_layer_data(&((SceneLayer *)pass->layer)->data, 3, -1,
                               n->tags[2]);
            break;
          default:
            script_error(invalid_layer_command, layer_source, AK_VERSION(1044, 894));
          }
          if ((u8) !!(q->bank & 128))
            n->wait = 1;
          break;
        default:
          return 1;
        }
      }
    }
    if (n->wait) {
      if (playback.skip || !cue_by_id(n->tags[2]))
        n->wait = 0;
      else
        pass->delta = 0;
    }
    break;
  }
  case 130:
  case 131: { /* Actor-sized or explicitly sized shadow. */
    Shadow *sh;
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        switch (commands[i]->code) {
        default:
          return 0;
        }
      }
    }
    sprite_init(&n->keys.output.image);
    blend_key(&n->keys, pass->c->time, &n->keys.output);
    child_pose(n, pass);
    sh = (Shadow *)n->child;
    if (sh && (u16)tick_shadow(sh) == 2) {
      detach_shadow(sh);
      n->child = 0;
    }
    break;
  }
  case 132: { /* Scene view and two depth-ordered background passes. */
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        ChildCommand *q = (ChildCommand *)commands[i];
        switch (q->code) {
        case 10:
          ((LayerInfo *)pass->data)->open.effect.extra = q->member;
          ((LayerInfo *)pass->data)->close.effect.extra = q->bank;
          break;
        }
      }
    }
    sprite_init(&n->keys.output.image);
    blend_key(&n->keys, pass->c->time, &n->keys.output);
    child_pose(n, pass);
    if (((LayerInfo *)pass->data)->active) {
      float sign = reverse_side ? -1.0f : 1.0f;
      Image *p;
      if (((Turn *)pass->entry)->side)
        measure_view((LayerInfo *)pass->data,
                     (float)n->keys.output.image.x / 256.0f, sign, -1.0f);
      else
        measure_view((LayerInfo *)pass->data,
                     (float)n->keys.output.image.x / 256.0f, sign, 1.0f);
      p = &((LayerInfo *)pass->data)->open.effect;
      image_tint(p, -500, 7);
      switch (p->extra) {
      case 0:
        p->col[0] = n->keys.output.image.color[0];
        p->col[1] = n->keys.output.image.color[1];
        p->col[2] = n->keys.output.image.color[2];
        p->col[3] = n->keys.output.image.color[3];
        draw_at_depth(&renderer, &((LayerInfo *)pass->data)->inverse_view, p);
        break;
      case 2:
        draw_at_depth(&renderer, &((LayerInfo *)pass->data)->inverse_view, p);
        break;
      }
      p = &((LayerInfo *)pass->data)->close.effect;
      image_tint(p, n->keys.output.image.z + 400, 8);
      switch (p->extra) {
      case 0:
        p->col[0] = n->keys.output.image.color[0];
        p->col[1] = n->keys.output.image.color[1];
        p->col[2] = n->keys.output.image.color[2];
        p->col[3] = n->keys.output.image.color[3];
        draw_at_depth(&renderer, &((LayerInfo *)pass->data)->inverse_view, p);
        break;
      case 2:
        draw_at_depth(&renderer, &((LayerInfo *)pass->data)->inverse_view, p);
        break;
      }
    } else
      script_error(inactive_view, layer_source, AK_VERSION(1274, 1107));
    break;
  }
  default: {
    if (accept_key(&n->keys, pass->c->time)) {
      s8 count = n->keys.commands;
      for (i = 0; i < count; i++)
        ((KeyCommand *volatile *)commands)[i] = skip_keys(&n->keys);
      advance_key(&n->keys);
      for (i = 0; i < count; i++) {
        switch (commands[i]->code) {
        default:
          return 1;
        }
      }
    }
    sprite_init(&n->keys.output.image);
    blend_key(&n->keys, pass->c->time, &n->keys.output);
    child_pose(n, pass);
    draw_node(&renderer, &n->transform, &n->keys.output.image);
    break;
  }
  }
  return 0;
}
