#include "ak.h"

/* 003022D0 */
void set_actor_parts(Actor *a, u8 p, u8 q, u8 r, u8 s, u8 t) {
  a->parts[0] = p;
  a->parts[1] = q;
  a->parts[2] = r;
  a->parts[6] = s;
  a->parts[7] = t;
  a->parts[4] = 1;
}
