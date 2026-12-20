#include "ak.h"

/* 00309ED0 */
void configure_scenes(Battle *b) {
  int i;
  int j;
  Turn *t;
  Actors *side;
  t = &turns[turn_index];
  if (b->layerCount > 1) {
    init_scene(&b->layers[0], scene_a, 2);
    {
      SceneLayer *next = &b->layers[1];
      init_scene(next, scene_b, 3);
      b->layers[0].hidden = 0;
      next->hidden = 0;
    }
    b->view0 = 1;
    b->view1 = 1;
    configure_info(&b->details, 1);
    update_info(&b->details);
  } else {
    if (t->kind == 1) {
      init_scene(&b->layers[0], scene_a, 1);
      b->layers[0].hidden = 0;
      b->layers[1].hidden = 1;
      b->view1 = 0;
      configure_info(&b->details, 1);
      update_info(&b->details);
    } else {
      SceneLayer *l = &b->layers[0];
      int allowed;
      init_scene(l, scene_a, 0);
      b->layers[0].hidden = 0;
      b->layers[1].hidden = 1;
      b->view1 = 1;
      allowed = !l->locked;
      if (allowed) {
        if (t->action->wide) {
          configure_info(&b->details, 4);
          update_info(&b->details);
        } else if (t->action->paired) {
          configure_info(&b->details, 2);
          update_info(&b->details);
        } else if (t->action->triple) {
          configure_info(&b->details, 3);
          update_info(&b->details);
        } else {
          configure_info(&b->details, 0);
          update_info(&b->details);
        }
      }
    }
    b->view0 = 0;
  }
  for (i = 0; i < 2; i++) {
    side = SIDE(b, i);
    for (j = 0; j < 4; j++)
      prepare_actor(&side->actors[j]);
  }
  side = &actor_groups[t->side];
  set_camera(&b->camera, side->team->camera);
  if (t->action->intro) {
    setup_screen_info(&b->second, 0);
    update_info(&b->second);
  } else {
    switch (t->action->mode) {
    case 2:
      setup_screen_info(&b->second, 1);
      update_info(&b->second);
      break;
    case 3:
      setup_screen_info(&b->second, 2);
      update_info(&b->second);
      break;
    }
  }
  b->script.current++;
}
