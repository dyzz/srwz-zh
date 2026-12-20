#ifndef SRWZ_FRAME_TYPES_H
#define SRWZ_FRAME_TYPES_H
#include "sp.h"

/* Partial EE types. Unknown ranges retain the offsets used by the original.
 * MWCC's 128-bit type gives the transform the required 16-byte alignment. */
typedef __int128 Quad;
typedef unsigned long long u64;
typedef union {
  Quad col[4];
  float f[4][4];
} Matrix;
typedef union {
  Quad q;
  float v[4];
  u64 half[2];
  int i[4];
  u32 u[4];
} Vector;
typedef struct {
  Matrix m;
  Vector scale, translation;
} Pose;
/* +96 holds a composed matrix, then the multiplicative color and flags. */
typedef struct {
  Matrix m;
  Vector rgba, flags;
} Composite;
typedef struct {
  Pose local;
  Composite world;
} Transform;
typedef union {
  Sprite image;
  Image effect;
  struct {
    Sprite sprite;
    u8 gap[8];
    int bank;
  } draw;
  Quad q[5];
} Frame;
typedef struct {
  u16 time;
  u8 commands, pad;
} Key;
typedef struct {
  u8 parent, type;
  u16 count;
} KeyHeader;
typedef struct {
  Frame current, next, output;
  KeyHeader *header;
  Key *base, *cursor;
  u16 index, from, to;
  s8 commands;
} Keys;
typedef struct {
  u8 pair : 2, bit2 : 1, bit3 : 1, bit4 : 1, bit5 : 1, bit6 : 1, high : 1;
} IconBits;
typedef struct {
  Vector zero, one;
  Matrix identity;
} Basis;
extern const Basis basis;
typedef union {
  Quad q[4];
  Sprite image;
} SpriteBlock;
typedef struct {
  SpriteBlock from, to;
  float fraction;
} KeyScratch;
extern void apply_color(Transform *, Sprite *),
    transform_point(Matrix *, Vector *),
    combine_matrix(Transform *, Transform *), blend_key(Keys *, u16, Frame *);
#endif
