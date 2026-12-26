#include "ak.h"

/* 002F0470 */
u8 exclude_speaker(SceneData *d, CueArgs *a, CueRule *r) {
  u8 result = 0;
  int i;
  /* The 14-way switch is emitted at SP 0x4B3D50. Key 5 follows
   * the default. Keys 8..13 test flags at ActorInfo +196. */
  switch (r->code) {
  case 0:
    switch (r->index) {
    case 0:
      result = first_pilot_mask(&d->sides[a->bank], r);
      break;
    case 1:
      if (a->member)
        result = previous_pilot_mask(&d->sides[(u8)!a->bank], r);
      else
        result = first_pilot_mask(&d->sides[(u8)!a->bank], r);
      break;
    case 3:
      result = first_pilot_mask(&d->sides[(u8)!a->bank], r);
      break;
    case 2:
      switch (a->side) {
      case 0:
#ifdef SRWZ_MAINLINE
        for (i = 0; i < 6; i++) {
          result = main_pilot_mask(&d->sides[a->bank], r, i + 1);
          if (!result)
            break;
        }
#else
        result = other_pilot_mask(&d->sides[a->bank], r);
#endif
        break;
      case 1:
        for (i = 0; i < 3; i++) {
          result = member_pilot_mask(&d->sides[a->bank], r, i);
          if (!result)
            break;
        }
        break;
      case 2:
        result = previous_pilot_mask(&d->sides[a->bank], r);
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
      result = main_unit_mask(&d->sides[a->bank], r);
      break;
    case 1:
      if (a->member)
        result = previous_unit_mask(&d->sides[(u8)!a->bank], r);
      else
        result = main_unit_mask(&d->sides[(u8)!a->bank], r);
      break;
    case 3:
      result = main_unit_mask(&d->sides[(u8)!a->bank], r);
      break;
    case 2:
      switch (a->side) {
      case 1:
        for (i = 0; i < 3; i++) {
          result = member_unit_mask(&d->sides[a->bank], r, i);
          if (!result)
            break;
        }
        break;
      case 2:
        result = previous_unit_mask(&d->sides[a->bank], r);
        break;
      default:
        return 0;
      }
      break;
    default:
      return 0;
    }
    break;
  case 3:
    switch (r->index) {
    case 0:
      result = exclude_group(&extra_codes[a->a], r);
      break;
    default:
      return 0;
    }
    break;
  case 6:
    switch (r->index) {
    case 0:
      result = exclude_branch(&id_codes[a->e], r);
      break;
    default:
      return 0;
    }
    break;
  case 7:
    switch (r->index) {
    case 0:
      result = exclude_branch(&form_codes[a->c], r);
      break;
    default:
      return 0;
    }
    break;

  case 4:
    switch (r->index) {
    case 0:
      result = team_mask(&d->sides[a->bank], r);
      break;
    case 1:
      result = team_mask(&d->sides[(u8)!a->bank], r);
      break;
    }
    break;
  case 2:
    switch (r->index) {
    case 0:
      result = d->sides[a->bank].main->profile.pilots[0].flag != 0;
      break;
    case 1:
    case 3:
      result = d->sides[(u8)!a->bank].main->profile.pilots[0].flag != 0;
      break;
    case 2:
      switch (a->side) {
      case 0:
        result = d->sides[a->bank].main->profile.pilots[1].flag != 0;
        break;
      case 2:
        result = d->sides[a->bank].previous->profile.pilots[0].flag != 0;
        break;
      default:
        return 0;
      }
      break;
    default:
      return 0;
    }
    break;
  case 8:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 0) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 0) & 1);
      break;
    }
    break;
  case 9:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 1) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 1) & 1);
      break;
    }
    break;
  case 10:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 2) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 2) & 1);
      break;
    }
    break;
  case 11:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 3) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 3) & 1);
      break;
    }
    break;
  case 12:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 4) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 4) & 1);
      break;
    }
    break;
  case 13:
    switch (r->index) {
    case 0:
      result = !((d->sides[a->bank].main->states >> 5) & 1);
      break;
    case 1:
      result = !((d->sides[(u8)!a->bank].main->states >> 5) & 1);
      break;
    }
    break;

  default:
    return 0;
  }
  return result != r->side;
}
