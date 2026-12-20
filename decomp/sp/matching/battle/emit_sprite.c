#include "ak.h"
#include "ee_math.h"
/* These fields describe bytes 29 to 31 of a type-0 queued sprite. The
 * renderer also reads the two UV endpoints and bank from its 64-byte slot.
 * Keep the GS packet order explicit. The scalar paths truncate Z before
 * scaling, while the VU paths convert all four lanes with VFTOI4. */
typedef struct {
  u8 mode : 2, alongX : 1, reverse : 1, skipTex2 : 1, linear : 1, solid : 1,
      fba : 1;
} SurfaceBits;
typedef struct {
  u8 alphaOff : 1, zAlways : 1, triangle : 2, flipY : 1, flipX : 1, unused : 2;
} ShapeBits;
typedef struct {
  u8 unused : 4, explicitUV : 1, addZ : 1, tint : 1, hidden : 1;
} SourceBits;
#define SURFACE (*(SurfaceBits *)((u8 *)&p->b + 1))
#define SHAPE (*(ShapeBits *)((u8 *)&p->b + 2))
#define SOURCE_BITS (*(SourceBits *)((u8 *)&p->b + 3))

/* FBA_1, ALPHA_1, TEST_1 follow TEXFLUSH and optional texture registers. */
#define SPRITE_STATE(r, p, fb, code)                                           \
  do {                                                                         \
    GsPair *out = (r)->output;                                                 \
    out->value = fb;                                                           \
    out->reg = code;                                                           \
    out++;                                                                     \
    out->value = (u64)(p)->m[0] | ((u64)(p)->m[1] << 32);                      \
    out->reg = 66;                                                             \
    out++;                                                                     \
    out->value = (u64)(u8)!SHAPE.alphaOff | 0x1000eULL |                       \
                 ((u64)(SHAPE.zAlways ? 1 : 2) << 17);                         \
    out->reg = 71;                                                             \
    out++;                                                                     \
    (r)->output = out;                                                         \
  } while (0)

/* TL, TR, BL, BR in local space. The UV fields are independent. */
#define CORNER(i, x, y)                                                        \
  do {                                                                         \
    float yy = (y), xx = (x);                                                  \
    vertex[i].v[0] = xx;                                                       \
    vertex[i].v[1] = yy;                                                       \
    vertex[i].v[2] = 0;                                                        \
    vertex[i].v[3] = 0;                                                        \
    transform_point(&pose->world.m, &vertex[i]);                               \
  } while (0)
#define CORNERS()                                                              \
  do {                                                                         \
    CORNER(0, p->cx, p->cy);                                                   \
    CORNER(1, p->cx + p->u, p->cy);                                            \
    CORNER(2, p->cx, p->cy + p->v);                                            \
    CORNER(3, p->cx + p->u, p->cy + p->v);                                     \
  } while (0)
#define TINT_AT(c, b, i) (c).u[i] = pose->world.rgba.v[i] * (float)(u32)(b)[i]
#define TINT(c, b)                                                             \
  do {                                                                         \
    TINT_AT(c, b, 0);                                                          \
    TINT_AT(c, b, 1);                                                          \
    TINT_AT(c, b, 2);                                                          \
    TINT_AT(c, b, 3);                                                          \
  } while (0)
#define NEUTRAL(c)                                                             \
  do {                                                                         \
    (c).u[0] = 128.0f * pose->world.rgba.v[0];                                 \
    (c).u[1] = 128.0f * pose->world.rgba.v[1];                                 \
    (c).u[2] = 128.0f * pose->world.rgba.v[2];                                 \
    (c).u[3] = 128.0f * pose->world.rgba.v[3];                                 \
  } while (0)
#define SHADE(c)                                                               \
  do {                                                                         \
    if (SOURCE_BITS.tint) {                                                    \
      TINT(c, p->color);                                                       \
    } else {                                                                   \
      NEUTRAL(c);                                                              \
    }                                                                          \
  } while (0)
#define COLOR(c) SEND_TINT(r, (c).u[0], (c).u[1], (c).u[2], (c).u[3])
#define DEPTH (32768.0f + (pose->world.m.f[3][2] + p->w))
#define DEPTH_Z (32768.0f + (p->z + (pose->world.m.f[3][2] + p->w)))
#define SET_Z(value)                                                           \
  depth = vertex[0].v[2] = vertex[1].v[2] = vertex[2].v[2] = vertex[3].v[2] =  \
      (value)
#define PIXEL(i)                                                               \
  do {                                                                         \
    ((u32 *)r->output)[0] = 16.0f * vertex[i].v[0];                            \
    ((u32 *)r->output)[1] = 16.0f * vertex[i].v[1];                            \
    ((u32 *)r->output)[2] = (u32)z;                                            \
    ((u32 *)r->output)[3] = 0;                                                 \
    r->output++;                                                               \
  } while (0)
#define IMAGE_PIXEL(i, u, v)                                                   \
  do {                                                                         \
    SEND_UV(r, u, v);                                                          \
    PIXEL(i);                                                                  \
  } while (0)
#define GRADIENT_VU(i)                                                         \
  do {                                                                         \
    tmp.q = vertex[i].q;                                                       \
    tmp.v[2] = depth;                                                          \
    vu_fixed4((Vector *)ptr, &tmp);                                            \
    ptr++;                                                                     \
  } while (0)
#define IMAGE_VU(i, u, v)                                                      \
  do {                                                                         \
    ptr->value = ((u64)(u) << 4) | ((u64)(v) << 36);                           \
    ptr->reg = 0;                                                              \
    ptr++;                                                                     \
    tmp.q = vertex[i].q;                                                       \
    vu_fixed4((Vector *)ptr, &tmp);                                            \
    ptr++;                                                                     \
  } while (0)
/* TEX0_1 combines page base, TIM2 format, texture function and CLUT. */
#define TEXTURE(info, img, pal)                                                \
  do {                                                                         \
    u64 texbits = (u64)(img)->address |                                        \
                  ((info)->tex0 & 0x00f80003fc0fc000ULL) | 0x401300000ULL;     \
    SEND_PAIR(r,                                                               \
              ((u64)((((u8 *)&p->b)[0] & 3U)) << 35) | texbits |               \
                  ((u64)(pal)->address << 37) | 0x2000000000000000ULL,         \
              6);                                                              \
  } while (0)

/* 002F5810 */
void emit_sprite(Renderer *r, Sprite *p, Transform *pose) {
  Vector vertex[4];
  if (SURFACE.solid) {
    Vector ramp[2];
    u64 fbaRegister;
    Quad *head;
    Quad *tags;
    fbaRegister = 73;
    tags = (Quad *)packet_templates;
    head = (Quad *)r->output;
    *head++ = tags[3];
    *head++ = tags[4];
    r->output = (GsPair *)head;
    SPRITE_STATE(r, p, SURFACE.fba, fbaRegister);
    CORNERS();
    /* Both colors are computed before selecting gradient vs flat fill. */
    if (SURFACE.reverse) {
      SHADE(ramp[0]);
      TINT(ramp[1], p->m + 4);
    } else {
      TINT(ramp[0], p->m + 4);
      SHADE(ramp[1]);
    }
    if (SURFACE.mode == 2) {
      float depth;
      u64 z;
      if (SOURCE_BITS.addZ)
        depth = DEPTH_Z;
      else
        depth = DEPTH;
      z = (u32)depth << 4;
      /* Half 1 uses the first three corners, half 2 the final three.
       * Switching gradient axis exchanges the two middle corners. */
      if (SURFACE.alongX) {
        switch (SHAPE.triangle) {
        case 1:
          SEND_PAIR(r, 0x50a6400000008001ULL, 0x41441ULL);
          COLOR(ramp[0]);
          PIXEL(0);
          PIXEL(2);
          COLOR(ramp[1]);
          PIXEL(1);
          break;
        case 2:
          SEND_PAIR(r, 0x50a6400000008001ULL, 0x44141ULL);
          COLOR(ramp[0]);
          PIXEL(2);
          COLOR(ramp[1]);
          PIXEL(1);
          PIXEL(3);
          break;
        default: {
          Vector tmp;
          GsPair *ptr;
          Quad header;
          tags = (Quad *)packet_templates;
          ptr = r->output;
          header = tags[1];
          *(Quad *)ptr = header;
          ptr++;
          *(Quad *)ptr = ramp[0].q;
          ptr++;
          GRADIENT_VU(0);
          GRADIENT_VU(2);
          *(Quad *)ptr = ramp[1].q;
          ptr++;
          GRADIENT_VU(1);
          GRADIENT_VU(3);
          r->output = ptr;
          break;
        }
        }
      } else {
        switch (SHAPE.triangle) {
        case 1:
          SEND_PAIR(r, 0x50a6400000008001ULL, 0x41441ULL);
          COLOR(ramp[0]);
          PIXEL(0);
          PIXEL(1);
          COLOR(ramp[1]);
          PIXEL(2);
          break;
        case 2:
          SEND_PAIR(r, 0x50a6400000008001ULL, 0x44141ULL);
          COLOR(ramp[0]);
          PIXEL(1);
          COLOR(ramp[1]);
          PIXEL(2);
          PIXEL(3);
          break;
        default:
          SEND_PAIR(r, 0x60a6400000008001ULL, 0x441441ULL);
          COLOR(ramp[0]);
          PIXEL(0);
          PIXEL(1);
          COLOR(ramp[1]);
          PIXEL(2);
          PIXEL(3);
          break;
        }
      }
    } else {
      Vector flat;
      float depth;
      u64 z;
      if (SOURCE_BITS.addZ)
        SET_Z(DEPTH_Z);
      else
        SET_Z(DEPTH);
      z = (u32)depth << 4;
      SHADE(flat);
      switch (SHAPE.triangle) {
      case 1:
        SEND_PAIR(r, 0x40a2400000008001ULL, 0x4441ULL);
        COLOR(flat);
        PIXEL(0);
        PIXEL(1);
        PIXEL(2);
        break;
      case 2:
        SEND_PAIR(r, 0x40a2400000008001ULL, 0x4441ULL);
        COLOR(flat);
        PIXEL(1);
        PIXEL(2);
        PIXEL(3);
        break;
      default:
        SEND_PAIR(r, 0x50a2400000008001ULL, 0x44441ULL);
        COLOR(flat);
        PIXEL(0);
        PIXEL(1);
        PIXEL(2);
        PIXEL(3);
        break;
      }
    }
  } else {
    u16 left, top, right, bottom, u0, v0, u1, v1;
    u64 bit, filter, clamp;
    int group;
    Texture *tex;
    TextureEntry *e;
    Picture *info;
    VramPage *img, *pal;
    u8 **clut;
    Icon *full = (Icon *)p;

    left = p->du & 511;
    top = p->dv & 511;
    /* Explicit endpoints bypass both flips. Otherwise flip the UVs only,
     * keeping the CLAMP bounds in their original order. */
    if (SOURCE_BITS.explicitUV) {
      right = full->right;
      bottom = full->bottom;
      u0 = left;
      u1 = right;
      v0 = top;
      v1 = bottom;
    } else {
      right = left + p->u;
      bottom = top + p->v;
      if (SHAPE.flipX) {
        u0 = right;
        u1 = left;
      } else {
        u0 = left;
        u1 = right;
      }
      if (SHAPE.flipY) {
        v0 = bottom;
        v1 = top;
      } else {
        v0 = top;
        v1 = bottom;
      }
    }
    bit = SURFACE.linear;
    filter = (bit << 5) | (bit << 6);
    /* Mode 1 uses the last four bytes for region clamp/repeat parameters.
     * Mode 2 reads that same space as the second RGBA value. */
    if (SURFACE.mode == 1) {
      u64 bx = SURFACE.alongX, by = SURFACE.reverse;
      if (bx) {
        left = (u8)(p->m[4] - 1);
        right = p->m[5];
      } else {
        left += p->m[4];
        right -= p->m[5];
      }
      if (by) {
        top = (u8)(p->m[6] - 1);
        bottom = p->m[7];
      } else {
        top += p->m[6];
        bottom -= p->m[7];
      }
      clamp = (2ULL | bx) | ((2ULL | by) << 2) | ((u64)left << 4) |
              ((u64)right << 14) | ((u64)top << 24) | ((u64)bottom << 34);
    } else {
      clamp = 10ULL | ((u64)left << 4) | ((u64)(right - 1) << 14) |
              ((u64)top << 24) | ((u64)(bottom - 1) << 34);
    }
    group = p->m[3] & 3;
    tex = &r->textures[full->bank].slot[group];
    e = &tex->pictures[(p->m[3] >> 2) & 15];
    info = e->info;
    /* The texture lookup takes the full index. Page keys use one byte. */
    {
      u32 w = (u32)info->width >> 8, h = (u32)info->height >> 8;
      img = select_page(&r->images, ((u8 *)&full->bank)[0], group,
                        (p->m[3] >> 2) & 15,
                        (info->format == 5 ? 2 : 1) * (w * h));
    }
    if (!img->valid) {
      upload_pixels(r, img, e);
      img->valid = 1;
    }
    clut = &tex->palettes[p->m[2] & 7];
    pal = select_page(&r->palettes, full->bank, group, p->m[2] & 7, 2);
    if (!pal->valid) {
      upload_colors(r, pal, clut);
      pal->valid = 1;
    }
    {
      Quad *tags = (Quad *)packet_templates;
      Quad *ptr = (Quad *)r->output;
      if (SURFACE.skipTex2) {
        *ptr++ = tags[5];
        *ptr++ = tags[4];
        r->output = (GsPair *)ptr;
        TEXTURE(info, img, pal);
      } else {
        *ptr++ = tags[6];
        *ptr++ = tags[4];
        r->output = (GsPair *)ptr;
        TEXTURE(info, img, pal);
        {
          u64 base;
          u32 offset;
          offset = (u8)((p->m[2] >> 3) & 31);
          base =
              ((u64)pal->address << 37) | (info->tex0 & 0x00f8001fffffffffULL);
          SEND_PAIR(r, base | ((u64)offset << 56), 22);
        }
      }
    }
    SEND_PAIR(r, filter, 20);
    SEND_PAIR(r, clamp, 8);
    SPRITE_STATE(r, p, SURFACE.fba, 73);
    CORNERS();
    if (SURFACE.mode == 2) {
      Vector ramp[2];
      float depth;
      u64 z;
      if (SOURCE_BITS.addZ)
        depth = DEPTH_Z;
      else
        depth = DEPTH;
      z = (u32)depth << 4;
      if (SURFACE.reverse) {
        NEUTRAL(ramp[0]);
        TINT(ramp[1], p->m + 4);
      } else {
        TINT(ramp[0], p->m + 4);
        NEUTRAL(ramp[1]);
      }
      if (SURFACE.alongX) {
        switch (SHAPE.triangle) {
        case 1:
          SEND_PAIR(r, (Quad)0x80ae400000008001ULL, 0x43143431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(0, u0, v0);
          IMAGE_PIXEL(2, u0, v1);
          COLOR(ramp[1]);
          IMAGE_PIXEL(1, u1, v0);
          break;
        case 2:
          SEND_PAIR(r, (Quad)0x80ae400000008001ULL, 0x43431431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(2, u0, v1);
          COLOR(ramp[1]);
          IMAGE_PIXEL(1, u1, v0);
          IMAGE_PIXEL(3, u1, v1);
          break;
        default:
          SEND_PAIR(r, (Quad)0xa0ae400000008001ULL, 0x4343143431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(0, u0, v0);
          IMAGE_PIXEL(2, u0, v1);
          COLOR(ramp[1]);
          IMAGE_PIXEL(1, u1, v0);
          IMAGE_PIXEL(3, u1, v1);
          break;
        }
      } else {
        switch (SHAPE.triangle) {
        case 1:
          SEND_PAIR(r, (Quad)0x80ae400000008001ULL, 0x43143431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(0, u0, v0);
          IMAGE_PIXEL(1, u1, v0);
          COLOR(ramp[1]);
          IMAGE_PIXEL(2, u0, v1);
          break;
        case 2:
          SEND_PAIR(r, (Quad)0x80ae400000008001ULL, 0x43431431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(1, u1, v0);
          COLOR(ramp[1]);
          IMAGE_PIXEL(2, u0, v1);
          IMAGE_PIXEL(3, u1, v1);
          break;
        default:
          SEND_PAIR(r, (Quad)0xa0ae400000008001ULL, 0x4343143431ULL);
          COLOR(ramp[0]);
          IMAGE_PIXEL(0, u0, v0);
          IMAGE_PIXEL(1, u1, v0);
          COLOR(ramp[1]);
          IMAGE_PIXEL(2, u0, v1);
          IMAGE_PIXEL(3, u1, v1);
          break;
        }
      }
    } else {
      Vector flat, tmp;
      Quad *tags;
      GsPair *ptr;
      float depth;
      int triangle = SHAPE.triangle;
      u64 z;
      if (!SOURCE_BITS.addZ)
        SET_Z(DEPTH);
      else
        SET_Z(DEPTH_Z);
      z = (u32)depth << 4;
      /* The rectangle shortcut checks the left edge only. Triangle selector 3
       * forces a two-corner rectangle even for a non-axis-aligned transform. */
      if (vertex[0].v[0] == vertex[2].v[0] && triangle == 0)
        triangle = 3;
      if (!SOURCE_BITS.tint) {
        NEUTRAL(flat);
      } else {
        TINT(flat, p->color);
      }
      switch (triangle) {
      case 1:
        SEND_PAIR(r, 0x70aa400000008001ULL, 0x4343431ULL);
        COLOR(flat);
        IMAGE_PIXEL(0, u0, v0);
        IMAGE_PIXEL(1, u1, v0);
        IMAGE_PIXEL(2, u0, v1);
        break;
      case 2:
        SEND_PAIR(r, 0x70aa400000008001ULL, 0x4343431ULL);
        COLOR(flat);
        IMAGE_PIXEL(1, u1, v0);
        IMAGE_PIXEL(2, u0, v1);
        IMAGE_PIXEL(3, u1, v1);
        break;
      case 3: {
        tags = (Quad *)packet_templates;
        ptr = r->output;
        *(Quad *)ptr = tags[2];
        ptr++;
        *(Quad *)ptr = flat.q;
        ptr++;
        IMAGE_VU(0, u0, v0);
        IMAGE_VU(3, u1, v1);
        r->output = ptr;
        break;
      }
      default: {
        tags = (Quad *)packet_templates;
        ptr = r->output;
        *(Quad *)ptr = tags[0];
        ptr++;
        *(Quad *)ptr = flat.q;
        ptr++;
        IMAGE_VU(0, u0, v0);
        IMAGE_VU(1, u1, v0);
        IMAGE_VU(2, u0, v1);
        IMAGE_VU(3, u1, v1);
        r->output = ptr;
        break;
      }
      }
    }
  }
}

#undef SURFACE
#undef SHAPE
#undef SOURCE_BITS
#undef SPRITE_STATE
#undef CORNER
#undef CORNERS
#undef TINT_AT
#undef TINT
#undef NEUTRAL
#undef SHADE
#undef COLOR
#undef DEPTH
#undef DEPTH_Z
#undef SET_Z
#undef PIXEL
#undef IMAGE_PIXEL
#undef GRADIENT_VU
#undef IMAGE_VU
#undef TEXTURE