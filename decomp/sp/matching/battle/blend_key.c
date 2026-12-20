#include "ee_math.h"

/* Keep the two 64-byte scratchpad addresses separate. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 002F3360 */
void blend_key(Keys *k, u16 time, Frame *dst) {
  /* Only the interpolated path leaves the last 16 bytes of dst intact. */
  if (k->from + 1 < k->to) {

    EE_SCRATCH(KeyScratch, tmp);
    Sprite *a = &tmp->from.image;
    copy_pair(&tmp->from, &tmp->to, &k->current);
    tmp->fraction = (float)(time - k->from) / (float)(k->to - k->from);
    if (((IconBits *)&k->current.image.b)->bit2) {
      tmp->to.image.x = a->x + tmp->fraction * (k->next.image.x - a->x);
      tmp->to.image.y = a->y + tmp->fraction * (k->next.image.y - a->y);
      tmp->to.image.z = a->z + tmp->fraction * (k->next.image.z - a->z);
      {
        float v = k->next.image.sx;
        tmp->to.image.sx = a->sx + tmp->fraction * (v - a->sx);
      }
      {
        float v = k->next.image.sy;
        tmp->to.image.sy = a->sy + tmp->fraction * (v - a->sy);
      }
      {
        float v = k->next.image.rot;
        tmp->to.image.rot = a->rot + tmp->fraction * (v - a->rot);
      }
    }
    if (((IconBits *)&k->current.image.b)->bit4) {
      tmp->to.image.cx = a->cx + tmp->fraction * (k->next.image.cx - a->cx);
      tmp->to.image.cy = a->cy + tmp->fraction * (k->next.image.cy - a->cy);
      tmp->to.image.w = a->w + tmp->fraction * (k->next.image.w - a->w);
    }
    if (((IconBits *)&k->current.image.b)->bit5) {
      tmp->to.image.u = a->u + tmp->fraction * (k->next.image.u - a->u);
      tmp->to.image.v = a->v + tmp->fraction * (k->next.image.v - a->v);
      tmp->to.image.du = a->du + tmp->fraction * (k->next.image.du - a->du);
      tmp->to.image.dv = a->dv + tmp->fraction * (k->next.image.dv - a->dv);
    }
    if (((IconBits *)&k->current.image.b)->bit3) {
      {
        u8 v = k->next.image.color[0];
        tmp->to.image.color[0] =
            a->color[0] + tmp->fraction * (v - a->color[0]);
      }
      {
        u8 v = k->next.image.color[1];
        tmp->to.image.color[1] =
            a->color[1] + tmp->fraction * (v - a->color[1]);
      }
      {
        u8 v = k->next.image.color[2];
        tmp->to.image.color[2] =
            a->color[2] + tmp->fraction * (v - a->color[2]);
      }
      {
        u8 v = k->next.image.color[3];
        tmp->to.image.color[3] =
            a->color[3] + tmp->fraction * (v - a->color[3]);
      }
      {
        u8 v = k->next.image.m[1];
        tmp->to.image.m[1] = a->m[1] + tmp->fraction * (v - a->m[1]);
      }
    }
    if (((IconBits *)&k->current.image.b)->high) {
      {
        u8 v = k->next.image.m[4];
        tmp->to.image.m[4] = a->m[4] + tmp->fraction * (v - a->m[4]);
      }
      {
        u8 v = k->next.image.m[5];
        tmp->to.image.m[5] = a->m[5] + tmp->fraction * (v - a->m[5]);
      }
      {
        u8 v = k->next.image.m[6];
        tmp->to.image.m[6] = a->m[6] + tmp->fraction * (v - a->m[6]);
      }
      {
        u8 v = k->next.image.m[7];
        tmp->to.image.m[7] = a->m[7] + tmp->fraction * (v - a->m[7]);
      }
    }

    copy_tile(dst, &tmp->to);
  } else
    *dst = k->current;
}

#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation reset
#endif
