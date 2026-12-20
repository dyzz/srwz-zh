#include "ak.h"

/* 002FF370 */
void free_children(Part *p) {
  Bin *b = &p->track.entries;
  u16 count = b->count;
  int i;
  for (i = 0; i < count; i++) {
    AnimNode *n = bin_at(b, i);
    if (n->child) {
      switch (n->child->type) {
      case 3:
        release_part((Part *)n->child);
        break;
      case 10:
        detach_shadow((Shadow *)n->child);
        break;
      default:
        script_error(invalid_child, obj_source, AK_VERSION(286, 258));
      }
      n->child = 0;
    }
  }
  clear_track(&p->track);
}

/* 002FF460 */
Part *bind_part(Part *p, void *owner, Transform *pose, int unused) {
  Parent *parent = owner;
  Cursor *c = &p->cursor;
  Resource *r;
  p->track.owner = pose;
  copy_tags(p->track.tags, parent->tags);
  r = resource_lookup(&renderer.catalog, c->bank, c->actor);
  if (!r)
    return 0;
  p->track.type = 3;
  cursor_attach(c, r, *(u8 *)&r->extra);
  reset_seq(c);
  build_children(p, parent);
  return p;
}

/* 002FF530 */
u16 tick_part(Part *p) {
  Pass pass;
  u16 status;
  u8 count;
  AnimNode *root;
  Parent *parent;
  SceneLayer *s;
  int i;
  s = &scene_layers[p->track.tags[2]];
  pass_init(&pass, &p->cursor, (int *)s, &turns[turn_index]);
  /* Only the low byte of the list size is used for playback.
   * Destruction traverses the full 16-bit count. */
  count = (u8)p->track.entries.count;
  root = queue_front((Queue *)&p->track.entries);
  parent = root->live;
  if (((u8 *)pass.c->seq)[1])
    update_view((LayerInfo *)pass.data, pass.c->time,
                ((Turn *)pass.entry)->side);
  if (((u8 *)pass.c->seq)[1])
    tick_root(root, &pass, &((LayerInfo *)pass.data)->inverse_scale);
  else
    tick_root(root, &pass, p->track.owner);
  for (i = 1; i < count; i++) {
    AnimNode *n = bin_at(&p->track.entries, i);
    tick_child(n, &pass);
  }
  if (playback.lock)
    pass.delta = 0;
  if (pass.delta && p->delay > 0) {
    p->delay--;
    pass.delta = 0;
  }
  status = tick_layer(&pass, (u8 *)s, (u8 *)parent);
  switch (status) {
  case 0:
    return 0;
  case 1:
    free_children(p);
    bind_seq(pass.c);
    build_children(p, parent);
    return 0;
  }
  if (p->loops > 0)
    p->loops--;
  if (p->loops > 0) {
    free_children(p);
    reset_seq(pass.c);
    build_children(p, parent);
    return 1;
  }
  if (p->loops == 0)
    return 2;
  if ((u16)rewind_seq(pass.c) == 2) {
    free_children(p);
    reset_seq(pass.c);
    build_children(p, parent);
  }
  return 1;
}

/* 002FF7A0 */
void release_part(Part *p) {
  cursor_detach(&p->cursor);
  free_children(p);
  p->track.live = 0;
}
