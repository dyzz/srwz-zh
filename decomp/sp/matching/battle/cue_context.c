#include "ak.h"

/* 002F0E60 */
u8 exclude_context(SceneData *d, CueArgs *a, CueRule *r) {
  u8 result = 1;
  int i;
  switch (r->code) {
  case 0:
    switch (r->index) {
    case 0:
      result = first_pilot_id(&d->sides[a->bank], r);
      break;
    case 1:
      if (a->member)
        result = previous_pilot_id(&d->sides[(u8)!a->bank], r);
      else
        result = first_pilot_id(&d->sides[(u8)!a->bank], r);
      break;
    case 3:
      result = first_pilot_id(&d->sides[(u8)!a->bank], r);
      break;
    case 2:
      switch (a->side) {
      case 0:
#ifdef SRWZ_MAINLINE
        for (i = 0; i < 6; i++) {
          result = main_pilot_id(&d->sides[a->bank], r, i + 1);
          if (!result)
            break;
        }
#else
        result = other_pilot_id(&d->sides[a->bank], r);
#endif
        break;
      case 1:
        for (i = 0; i < 3; i++) {
          result = member_pilot_id(&d->sides[a->bank], r, i);
          if (!result)
            break;
        }
        break;
      case 2:
        result = previous_pilot_id(&d->sides[a->bank], r);
        break;
      default:
        return 0;
      }
      break;
    default:
      return 0;
    }
    break;
  case 1:
    switch (r->index) {
    case 0:
      result = main_unit_id(&d->sides[a->bank], r);
      break;
    case 1:
      if (a->member)
        result = previous_unit_id(&d->sides[(u8)!a->bank], r);
      else
        result = main_unit_id(&d->sides[(u8)!a->bank], r);
      break;
    case 3:
      result = main_unit_id(&d->sides[(u8)!a->bank], r);
      break;
    case 2:
      switch (a->side) {
      case 1:
        for (i = 0; i < 3; i++) {
          result = member_unit_id(&d->sides[a->bank], r, i);
          if (!result)
            break;
        }
        break;
      case 2:
        result = previous_unit_id(&d->sides[a->bank], r);
        break;
      default:
        return 0;
      }
      break;
    default:
      return 0;
    }
    break;

  default:
    return 1;
  }
  return result != r->side;
}
