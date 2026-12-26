#include "ak.h"

/* 002FEEA0 */
void build_children(Part *part, Parent *owner) {
  u16 count;
  Parent *parent;
  u16 *dimensions;
  Actor *actor;
  Turn *t;
  SceneLayer *s;
  NodeTarget *arg;
  Part *p;
  Bin *b;
  int i;
  AnimNode *root;
  /* Keep the incoming parent and part separate from the two working
   * pointers. These locals and the placement of the target, actor and
   * dimension pointers affect MWCC's register assignment. */
  parent = owner;
  p = (Part *)part;
  b = &p->track.entries;
  count = *(u8 *)p->cursor.seq;
  t = &turns[turn_index];
  reserve_tags(b, count);
  root = queue_front((Queue *)b);
  s = &scene_layers[p->track.tags[2]];
  /* When a camera track is present it inherits the owner's tags.
   * The per-part override below belongs only to the root's tag 6. */
  if (((u8 *)p->cursor.seq)[1]) {
    bind_view_keys(s->info, (u8 *)p->cursor.seq);
    copy_tags(s->info->tags, parent->tags);
    start_keys(&s->info->keys);
  }
  i = 0;
  bind_node_keys(root, p->cursor.seq, i);
  root->live = parent;
  copy_tags(root->tags, parent->tags);
  if (p->tag_override)
    root->tags[6] = p->tag_override;
  start_keys(&root->keys);
  for (i++; i < count; i++) {
    AnimNode *n = bin_at(b, i);
    bind_node_keys(n, p->cursor.seq, i);
    /* The node parent is an index in this same part, independent of
     * the source / target tag pair in a type-specific argument. */
    n->live = bin_at(b, n->keys.header->parent);
    copy_tags(n->tags, n->live->tags);
    switch (n->keys.header->type) {
    case 2:
      break;
    case 3:
      break;
    case 0:
      break;
    case 1:
      break;
    case 128: {
      NodeTarget *q = (NodeTarget *)n->keys.cursor++;
      {
        u8 ix = q->index;
        n->tags[4] = q->target;
        n->tags[1] = ix;
      }
      update_tags(t, n->tags);
      break;
    }
    case 129: {
      /* Explicit actor placement. Data order is Z, X, Y.
       * Only X is reflected for the opposite side. */
      arg = (NodeTarget *)n->keys.cursor;
      n->keys.cursor += 2;
      {
        u8 ix = arg->index;
        n->tags[4] = arg->target;
        n->tags[1] = ix;
      }
      update_tags(t, n->tags);
      if (valid_tag(t, n->tags)) {
        Actor *a = AT_INDEX(Actor, actor_groups[n->tags[3]].actors, n->tags[0]);
        a->staging.local.translation.v[0] =
            (float)arg->x * (n->tags[3] ? -1.0f : 1.0f);
        a->staging.local.translation.v[1] = arg->y;
        a->staging.local.translation.v[2] = arg->z;
      }
      break;
    }
    case 132: /* Clear the two pending scene images. */
      s->info->open.effect.extra = 0;
      s->info->close.effect.extra = 0;
      break;
    case 130: {
      /* Shadow sized from the resolved actor. */
      NodeTarget *q = (NodeTarget *)n->keys.cursor++;
      {
        u8 ix = q->index;
        n->tags[4] = q->target;
        n->tags[1] = ix;
      }
      update_tags(t, n->tags);
      if (valid_tag(t, n->tags)) {
        Shadow *sh;
        u16 height, width;
        actor = AT_INDEX(Actor, actor_groups[n->tags[3]].actors, n->tags[0]);
        sh = free_shadow(&renderer);
        height = actor->shadow_h;
        width = actor->shadow_w;
        sh->w = width;
        sh->h = height;
        sh->z = 0;
        n->child = (Track *)init_shadow(sh, (Parent *)n, &n->transform, 0);
      }
      break;
    }
    case 131: {
      /* Shadow sized from the two inline halfwords. */
      Shadow *sh;
      u16 height, width;
      dimensions = (u16 *)n->keys.cursor++;
      sh = free_shadow(&renderer);
      height = dimensions[1];
      width = dimensions[0];
      sh->w = width;
      sh->h = height;
      sh->z = 0;
      n->child = (Track *)init_shadow(sh, (Parent *)n, &n->transform, 0);
      break;
    }
    case 133:
      break;
    }
    start_keys(&n->keys);
  }
}
