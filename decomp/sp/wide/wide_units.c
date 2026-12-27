/* Where 16:9 shows units that 4:3 leaves outside. Not part of SLPS_259.20.
 *
 * Two small moves, both only of what is drawn; the positions the game keeps,
 * its clocks and its scripts are the same in both formats. */
#include "ak.h"
#include "wide.h"

/* A unit of the formation (render_actor, in place of its two calls of
 * combine_matrix). Off stage it waits at 256, where the wider picture still
 * shows many of them. What lies beyond 4:3's border goes further out, so that
 * at 256 it is as far from 16:9's border as from 4:3's, and MORE; within the
 * border nothing moves. A scene's scale holds the renderer's WIDE_XSCALE, too.
 * Paired and split turns draw theirs at 0.8, with the border at 200 instead of
 * 160. */
#define OFF_STAGE 256.0f
#define MORE (8.0f / 3.0f)
void place_unit(Transform *t, Transform *scene) {
  if (wide_enabled) {
    float x = t->local.translation.v[0];
    float edge = WIDE_XSCALE * WIDE_HALF43 / scene->local.scale.v[0];
    float spread = 1 + (edge / 3 + MORE) / (OFF_STAGE - edge);
    if (x > edge)
      t->local.translation.v[0] = edge + (x - edge) * spread;
    else if (x < -edge)
      t->local.translation.v[0] = -edge + (x + edge) * spread;
  }
  combine_matrix(t, scene);
}

/* A unit that a script moves (tick_child, types 128 and 129), or a unit's
 * shadow (130 and 131). Such a key draws nothing itself, so its cx and cy are
 * free: with WIDE_OTHER they say how much further out 16:9 has it.
 * bake_wide_pieces.py writes them from unit-pushes.csv and shadow-pushes.csv.
 * wide_mounted_entry calls this once tick_child has kept the pose in
 * actor->scripted: relay_layer takes the unit's next position, and so the
 * length of its walk, from there. wide_shadow_entry calls it before
 * tick_shadow, which draws the shadow at the node. */
void push_mounted(AnimNode *n, Pass *pass) {
  const Sprite *p = &n->keys.output.image;
  if ((p->b & WIDE_OTHER) && wide_enabled) {
    const Transform *parent = ((const IconBits *)&p->b)[2].bit6
                                  ? &((LayerInfo *)pass->data)->oriented
                                  : &((AnimNode *)n->live)->transform;
    int k;
    for (k = 0; k < 2; k++)
      n->transform.world.m.f[3][k] +=
          p->cx * parent->world.m.f[0][k] + p->cy * parent->world.m.f[1][k];
  }
}
