#ifndef WIDE_TEXEL_H
#define WIDE_TEXEL_H
/* Reading texels as bind_texture leaves them in EE memory (the TIM2 image
 * bytes as stored, GS-swizzled), for the 16:9 drawing decisions. */

/* GS CSM1 order of a 256-entry palette. */
static int csm1(int i) { return (i & 0xe7) | ((i & 8) << 1) | ((i & 16) >> 1); }

/* Stored byte of logical PSMT8 texel (x, y). */
static int psmt8_offset(int x, int y, int width) {
  int block = (y & ~15) * width + (x & ~15) * 2;
  int swap = (((y + 2) >> 2) & 1) * 4;
  int py = (((y & ~3) >> 1) + (y & 1)) & 7;
  int column = py * width * 2 + ((x + swap) & 7) * 4;
  return block + column + ((y >> 1) & 1) + ((x >> 2) & 2);
}

/* Stored byte and nibble of logical PSMT4 texel (x, y), row-major pages. */
static int psmt4_offset(int x, int y, int width, int *nibble) {
  int at = (y >> 7) * 64 * width + (x >> 7) * 256;
  int lx = x & 127, ly = y & 127;
  int block = ((lx & ~31) >> 1) * width + (ly & ~15) * 2;
  int swap = (((y + 2) >> 2) & 1) * 4;
  int py = (((y & ~3) >> 1) + (y & 1)) & 7;
  int column = py * width * 2 + ((x + swap) & 7) * 4;
  *nibble = (y >> 1) & 1;
  return at + block + column + ((x >> 3) & 3);
}

/* Palette entry of texel (x, y); row: the palette's row, for PSMT4. */
static const u8 *texel(const Picture *info, const u8 *pixels, const u8 *clut,
                       int row, int x, int y) {
  int index, nibble;
  if (info->format == 5)
    index = pixels[psmt8_offset(x, y, info->width)];
  else {
    index = pixels[psmt4_offset(x, y, info->width, &nibble)];
    index = (row * 16 + (index >> (4 * nibble) & 15)) & 255;
  }
  return clut + 4 * csm1(index);
}
#endif
