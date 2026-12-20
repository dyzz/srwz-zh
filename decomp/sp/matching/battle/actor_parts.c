#include "ak.h"

/* 003022D0 */
void set_actor_parts(Actor *a, u8 p, u8 q, u8 r, u8 s, u8 t) {
  a->motion.fast_start = p;
  a->motion.coast = q;
  a->motion.no_start_pose = r;
  a->motion.instant = s;
  a->motion.no_end_pose = t;
  a->motion.begin = 1;
}
