#include "ak.h"

/* 002FBBA0 */
void emit_mesh(Renderer *r, MapSprite *p, Transform *pose) {
  Vector vertex[4], origin, dx, dy, next;

  MapState *state = p->state;
  u16 count = state->maps->header[1];
  int rotated, i;
  /* Local off-diagonal terms select strip or rectangle packets. Each zero
   * comparison occurs twice in the original. */
  if (pose->local.m.f[1][0] == 0.0f && pose->local.m.f[1][0] == 0.0f &&
      pose->local.m.f[0][1] == 0.0f && pose->local.m.f[0][1] == 0.0f)
    rotated = 0;
  else
    rotated = 1;
  for (i = 0; i < count; i++) {
    TileMap *m = &state->maps->maps[i];
    /* A single open/close pair shares the same shifts. The low nibble selects
     * which layers each pass can draw. */
    if ((m->tiles->flags & 15) & p->mask) {
      u32 red, green, blue, alpha;
      u16 z, restY;
      u8 firstY;
      u16 partY, offsetY;
      s16 startX, y, right, bottom;
      u64 filter;
      u64 bit;
      s16 scrollY;
      red = (u32)(p->color[0] * m->tiles->color[0]) >> 7;
      green = (u32)(p->color[1] * m->tiles->color[1]) >> 7;
      blue = (u32)(p->color[2] * m->tiles->color[2]) >> 7;
      alpha = (u32)(p->color[3] * m->tiles->color[3]) >> 7;
      {
        float xx = m->tiles->x, yy = m->tiles->y;
        origin.v[0] = xx;
        origin.v[1] = yy;
        origin.v[2] = 0;
        origin.v[3] = 0;
      }
      transform_point(&pose->world.m, &origin);
      dx.v[0] = (float)(u32)m->tiles->width;
      dx.v[1] = 0;
      dx.v[2] = 0;
      dx.v[3] = 0;
      transform_point(&pose->world.m, &dx);
      dx.v[0] -= pose->world.m.f[3][0];
      dx.v[1] -= pose->world.m.f[3][1];
      {
        float h = (float)(u32)m->tiles->height;
        dy.v[0] = 0;
        dy.v[1] = h;
      }
      dy.v[2] = 0;
      dy.v[3] = 0;
      transform_point(&pose->world.m, &dy);
      dy.v[0] -= pose->world.m.f[3][0];
      dy.v[1] -= pose->world.m.f[3][1];
      z = 32768 + p->z;
      /* The first and last fragments split a single source tile. The fixed map
       * footprint does not grow when the offset wraps. */
      firstY = 1;
      offsetY = 0;
      startX = m->tiles->x;
      y = m->tiles->y;
      right = startX + (u16)(m->tiles->width * m->tiles->w);
      bottom = y + (u16)(m->tiles->height * m->tiles->h);
      bit = ((IconBits *)&m->tiles->flags)->bit4;
      filter = (bit << 5) | (bit << 6);
      vertex[0].v[0] = origin.v[0];
      vertex[0].v[1] = origin.v[1];
      scrollY = p->state->shift[i].y;
      do {
        s16 sy = (s16)(offsetY + scrollY) %
                 (s16)(u16)(m->tiles->height * m->tiles->h);
        int row;
        s16 v;
        float fy;
        if (sy < 0)
          sy += (s16)(u16)(m->tiles->height * m->tiles->h);
        row = sy / m->tiles->height;
        v = 0;
        if (firstY) {
          restY = sy % m->tiles->height;
          if (restY) {
            partY = m->tiles->height - restY;
            v = restY;
          } else
            partY = m->tiles->height;
          firstY = 0;
        } else if (offsetY + m->tiles->height >
                   (u16)(m->tiles->height * m->tiles->h))
          partY = restY;
        else
          partY = m->tiles->height;
        fy = (float)partY / (float)m->tiles->height;
        vertex[2].v[0] = vertex[0].v[0] + dy.v[0] * fy;
        vertex[2].v[1] = vertex[0].v[1] + dy.v[1] * fy;
        next = vertex[2];
        if ((int)y + partY < p->state->top)
          goto next_row;
        if ((int)y > p->state->bottom)
          break;
        {
          u8 firstX = 1;
          s16 x = startX;
          u16 offsetX = 0, partX, restX;
          s16 scrollX = p->state->shift[i].x;
          do {
            s16 sx = (s16)(offsetX + scrollX) %
                     (s16)(u16)(m->tiles->width * m->tiles->w);
            int col;
            s16 u;
            float fx;
            if (sx < 0)
              sx += (s16)(u16)(m->tiles->width * m->tiles->w);
            col = sx / m->tiles->width;
            u = 0;
            if (firstX) {
              restX = sx % m->tiles->width;
              if (restX) {
                u = restX;
                partX = m->tiles->width - restX;
              } else
                partX = m->tiles->width;
              firstX = 0;
            } else if (offsetX + m->tiles->width >
                       (u16)(m->tiles->width * m->tiles->w))
              partX = restX;
            else
              partX = m->tiles->width;
            fx = (float)partX / (float)m->tiles->width;
            vertex[1].v[0] = vertex[0].v[0] + dx.v[0] * fx;
            vertex[1].v[1] = vertex[0].v[1] + dx.v[1] * fx;
            vertex[3].v[0] = vertex[1].v[0] + dy.v[0] * fy;
            vertex[3].v[1] = vertex[1].v[1] + dy.v[1] * fy;
            /* Bounds are inclusive. Touching either edge still emits a packet.
             */
            if (x + partX < p->state->left)
              goto next_tile;
            if (x > p->state->right)
              break;
            {
              /* Original code trusts the index. At index == count the address
               * coincides with the start of the grid. */
              MapTile *tile = (MapTile *)m->entries +
                              ((u16 *)m->map)[col + row * m->tiles->w];
              u16 u0 = tile->u + u, u1 = u0 + partX, v0 = tile->v + (s16)v,
                  v1 = v0 + partY;
              Texture *tex = &r->textures[state->bank].slot[tile->group];
              TextureEntry *e = &tex->pictures[tile->picture];
              Picture *info = e->info;
              u8 **clut;
              VramPage *img, *pal;
              {
                u32 w = (u32)info->width >> 8, h = (u32)info->height >> 8;
                img = select_page(&r->images, state->bank, tile->group,
                                  tile->picture,
                                  (info->format == 5 ? 2 : 1) * (w * h));
              }
              if (!img->valid) {
                upload_pixels(r, img, e);
                img->valid = 1;
              }
              clut = &tex->palettes[tile->palette];
              pal = select_page(&r->palettes, state->bank, tile->group,
                                tile->palette, 2);
              if (!pal->valid) {
                upload_colors(r, pal, clut);
                pal->valid = 1;
              }
              {
                Quad *ptr = (Quad *)r->output, *tags = (Quad *)packet_templates;
                if (tile->group) {
                  ptr[0] = tags[6];
                  ptr[1] = tags[4];
                  r->output = (GsPair *)(ptr + 2);
                  SEND_TEX_BASE(r, info, img, pal);
                  SEND_TEX_OFFSET(r, info, pal, tile->offset);
                } else {
                  ptr[0] = tags[5];
                  ptr[1] = tags[4];
                  r->output = (GsPair *)(ptr + 2);
                  SEND_TEX_BASE(r, info, img, pal);
                }
              }
              SEND_PAIR(r, filter, 20);
              SEND_CLAMP(r, u0, u1, v0, v1);
              {
                u8 blend = m->tiles->alpha;
                GsPair *out = r->output;
                out[0].value = 0;
                out[0].reg = 73;
                out[1].value = blend;
                out[1].reg = 66;
                out[2].value = 0x5000f;
                out[2].reg = 71;
                r->output = out + 3;
              }
              if (rotated) {
                SEND_PAIR(r, (Quad)0x90aa400000008001ULL, 0x434343431ULL);
                SEND_TINT(r, red, green, blue, alpha);
                SEND_UV(r, u0, v0);
                SEND_PIXEL(r, vertex[0].v, z);
                SEND_UV(r, u1, v0);
                SEND_PIXEL(r, vertex[1].v, z);
                SEND_UV(r, u0, v1);
                SEND_PIXEL(r, vertex[2].v, z);
                SEND_UV(r, u1, v1);
                SEND_PIXEL(r, vertex[3].v, z);
              } else {
                SEND_PAIR(r, 0x50ab400000008001ULL, 0x43431ULL);
                SEND_TINT(r, red, green, blue, alpha);
                SEND_UV(r, u0, v0);
                SEND_PIXEL(r, vertex[0].v, z);
                SEND_UV(r, u1, v1);
                SEND_PIXEL(r, vertex[3].v, z);
              }
            }
          next_tile:
            vertex[0].v[0] = vertex[1].v[0];
            vertex[0].v[1] = vertex[1].v[1];
            vertex[2].v[0] = vertex[3].v[0];
            vertex[2].v[1] = vertex[3].v[1];
            offsetX += partX;
            x += (s16)partX;
          } while (x < right);
        }
      next_row:
        offsetY += partY;
        y += (s16)partY;
        vertex[0] = next;
      } while (y < bottom);
      {
        /* The first scroll axis combines parallax and drift. Only the drift
         * term follows reverse. */
        MapShift *delta = &p->state->shift[i];
        delta->x +=
            p->state->facing * (float)p->state->speed *
            (m->tiles->rate * p->state->xscale + m->tiles->dx * state->reverse);
        delta->y += m->tiles->dy * (float)p->state->speed;
      }
    }
  }
  p->state->elapsed += p->state->tick;
}

/* 00487A10. Packed drawing tags followed by three AD block headers and the
 * texture flush pair. */
PacketTemplate packet_templates[7] = {{{0x90aa400000008001ULL, 0x434343431ULL}},
                                      {{0x60a6400000008001ULL, 0x441441ULL}},
                                      {{0x50ab400000008001ULL, 0x43431ULL}},
                                      {{0x1000000000000004ULL, 14}},
                                      {{0, 63}},
                                      {{0x1000000000000007ULL, 14}},
                                      {{0x1000000000000008ULL, 14}}};
