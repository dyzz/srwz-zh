#include "ak.h"

/* 002F1570 */
u8 register_face(SceneData *d, Dialogue *line, int side) {
  u16 face;
  char *name;
  if (resolve_face(&d->sides[side], line->meta.speaker, &face, &name) > -1)
    return add_portrait(&portraits, face, line->meta.expression, &name);
  name = blank_name;
  return add_portrait(&portraits, 0, 0, &name);
}

/* 002F1620 */
u8 register_member_face(SceneData *d, Dialogue *line, int side, int slot) {
  u16 face;
  char *name;
  switch (slot) {
  case 0:
  case 3:
    if (main_face(&d->sides[side], line->meta.speaker, &face, &name) > -1)
      return add_portrait(&portraits, face, line->meta.expression, &name);
    break;
  case 1:
  case 2:
    if (member_face(&d->sides[side], line->meta.speaker, &face, &name,
                    slot - 1) > -1)
      return add_portrait(&portraits, face, line->meta.expression, &name);
    break;
  }
  name = blank_name;
  return add_portrait(&portraits, 0, 0, &name);
}
