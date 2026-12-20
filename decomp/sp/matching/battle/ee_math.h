#ifndef SRWZ_EE_MATH_H
#define SRWZ_EE_MATH_H
#include "frame_types.h"

/* EE scratchpad is shared by the matrix and key interpolation routines.
 * The host branch uses a private object per invocation. */
typedef struct {
  Transform first, parent;
  union {
    Matrix m;
    Vector col[4];
  } scale, shift;
} MatrixScratch;
#if defined(__MWERKS__)
#define EE_SCRATCH(type, ptr) type *ptr = (type *)0x70000000

/* Keep these kernels in terms of operands. The compiler binds EE address
 * registers and handles scheduling, callers, branches and delay slots.
 * copy_pair/copy_tile transfer the first 64 bytes of an 80-byte frame. */
// clang-format off
static inline void vu_fixed4(Vector *dst, const Vector *src) {
 asm volatile {
  lqc2 vf4,0(src)
  vftoi4.xyzw vf5,vf4
  sqc2 vf5,0(dst)
 }
}
static inline void vu_modulate(Vector *dst,const Vector *rhs,const Vector *lhs){
 asm volatile {
  lqc2 vf4,0(lhs)
  lqc2 vf5,0(rhs)
  vmul.xyzw vf6,vf4,vf5
  sqc2 vf6,0(dst)
 }
}
static inline void vu_translate(Vector *dst,const Vector *rhs,const Vector *lhs){
 asm volatile {
  lqc2 vf4,0(lhs)
  lqc2 vf5,0(rhs)
  vadd.xyzw vf6,vf4,vf5
  sqc2 vf6,0(dst)
 }
}
static inline void vu_apply4(Matrix *dst,const Matrix *src,const Matrix *m){ asm volatile {
  lqc2 vf4,0(m)
  lqc2 vf5,16(m)
  lqc2 vf6,32(m)
  lqc2 vf7,48(m)

  lqc2 vf8, 0(src)
  vmulax.xyzw ACC,vf4,vf8x
  vmadday.xyzw ACC,vf5,vf8y
  vmaddaz.xyzw ACC,vf6,vf8z
  vmaddw.xyzw vf9,vf7,vf8w
  sqc2 vf9, 0(dst)

  lqc2 vf8, 16(src)
  vmulax.xyzw ACC,vf4,vf8x
  vmadday.xyzw ACC,vf5,vf8y
  vmaddaz.xyzw ACC,vf6,vf8z
  vmaddw.xyzw vf9,vf7,vf8w
  sqc2 vf9, 16(dst)

  lqc2 vf8, 32(src)
  vmulax.xyzw ACC,vf4,vf8x
  vmadday.xyzw ACC,vf5,vf8y
  vmaddaz.xyzw ACC,vf6,vf8z
  vmaddw.xyzw vf9,vf7,vf8w
  sqc2 vf9, 32(dst)

  lqc2 vf8, 48(src)
  vmulax.xyzw ACC,vf4,vf8x
  vmadday.xyzw ACC,vf5,vf8y
  vmaddaz.xyzw ACC,vf6,vf8z
  vmaddw.xyzw vf9,vf7,vf8w
  sqc2 vf9, 48(dst)

}
}

static inline void vu_rotate2(Matrix *dst,const Matrix *m){
 asm volatile {
  lqc2 vf4,0(m)
  lqc2 vf5,16(m)
  lqc2 vf8,0(dst)
  vmulax.xyzw ACC,vf4,vf8x
  vmaddy.xyzw vf9,vf5,vf8y
  sqc2 vf9,0(dst)
  lqc2 vf8,16(dst)
  vmulax.xyzw ACC,vf4,vf8x
  vmaddy.xyzw vf9,vf5,vf8y
  sqc2 vf9,16(dst)
 }
}
static inline void vu_apply1(Vector *dst,const Matrix *m,const Vector *src){ asm {
  lqc2 vf4,0(m)
  lqc2 vf5,16(m)
  lqc2 vf6,32(m)
  lqc2 vf7,48(m)

  lqc2 vf8, 0(src)
  vmulax.xyzw ACC,vf4,vf8x
  vmadday.xyzw ACC,vf5,vf8y
  vmaddaz.xyzw ACC,vf6,vf8z
  vmaddw.xyzw vf9,vf7,vf8w
  sqc2 vf9, 0(dst)

}
}
static inline void vu_normalize_color(Vector *dst,const int *src,float divisor){
 asm {
  lqc2 vf4,0(src)
  vitof0.xyzw vf5,vf4
  mfc1 t0,divisor
  qmtc2 t0,vf6
  vdiv Q,vf0w,vf6x
  vwaitq
  vmulq.xyzw vf5,vf5,Q
  sqc2 vf5,0(dst)
 }
}
static inline void copy_pair(SpriteBlock *from,SpriteBlock *to,const Frame *source){
asm volatile {
  lq t0, 0(source)
  sq t0, 0(from)
  sq t0, 0(to)
  lq t0, 16(source)
  sq t0, 16(from)
  sq t0, 16(to)
  lq t0, 32(source)
  sq t0, 32(from)
  sq t0, 32(to)
  lq t0, 48(source)
  sq t0, 48(from)
  sq t0, 48(to)
}
}
static inline void copy_tile(Frame *target,const SpriteBlock *source){
asm volatile {
  lq t0, 0(source)
  sq t0, 0(target)
  lq t0, 16(source)
  sq t0, 16(target)
  lq t0, 32(source)
  sq t0, 32(target)
  lq t0, 48(source)
  sq t0, 48(target)
}
}

// clang-format on
#else
#define EE_SCRATCH(type, ptr)                                                  \
  type storage;                                                                \
  type *ptr = &storage
static inline void vu_fixed4(Vector *dst, const Vector *src) {
  for (int i = 0; i < 4; i++)
    dst->i[i] = (int)(16.0f * src->v[i]);
}

/* Scalar equivalents for tests on finite inputs in the normal animation
 * range. They do not model VU saturation, denormals or rounding. */
static inline void vu_modulate(Vector *dst, const Vector *rhs,
                               const Vector *lhs) {
  for (int i = 0; i < 4; i++)
    dst->v[i] = lhs->v[i] * rhs->v[i];
}
static inline void vu_translate(Vector *dst, const Vector *rhs,
                                const Vector *lhs) {
  for (int i = 0; i < 4; i++)
    dst->v[i] = lhs->v[i] + rhs->v[i];
}
static inline void vu_apply1(Vector *dst, const Matrix *m, const Vector *src) {
  const Vector *col = (const Vector *)m;
  Vector result;
  for (int j = 0; j < 4; j++) {
    float sum = col[0].v[j] * src->v[0];
    for (int k = 1; k < 4; k++)
      sum += col[k].v[j] * src->v[k];
    result.v[j] = sum;
  }
  *dst = result;
}
static inline void vu_apply4(Matrix *dst, const Matrix *src, const Matrix *m) {
  Matrix left = *m;
  for (int i = 0; i < 4; i++)
    vu_apply1(&((Vector *)dst)[i], &left, &((const Vector *)src)[i]);
}
static inline void vu_rotate2(Matrix *dst, const Matrix *m) {
  Vector *v = (Vector *)dst;
  const Vector *col = (const Vector *)m;
  Vector x = col[0], y = col[1];
  for (int i = 0; i < 2; i++) {
    float sx = v[i].v[0], sy = v[i].v[1];
    for (int j = 0; j < 4; j++)
      v[i].v[j] = x.v[j] * sx + y.v[j] * sy;
  }
}
static inline void vu_normalize_color(Vector *dst, const int *src,
                                      float divisor) {
  for (int i = 0; i < 4; i++)
    dst->v[i] = (float)src[i] / divisor;
}
static inline void copy_pair(SpriteBlock *from, SpriteBlock *to,
                             const Frame *source) {
  for (int i = 0; i < 4; i++)
    to->q[i] = from->q[i] = source->q[i];
}
static inline void copy_tile(Frame *target, const SpriteBlock *source) {
  for (int i = 0; i < 4; i++)
    target->q[i] = source->q[i];
}
#endif

static inline void copy_pose(Transform *dst, const Transform *src) {
  ((Quad *)dst)[0] = ((const Quad *)src)[0];
  ((Quad *)dst)[1] = ((const Quad *)src)[1];
  ((Quad *)dst)[2] = ((const Quad *)src)[2];
  ((Quad *)dst)[3] = ((const Quad *)src)[3];
  ((Quad *)dst)[4] = ((const Quad *)src)[4];
  ((Quad *)dst)[5] = ((const Quad *)src)[5];
  ((Quad *)dst)[6] = ((const Quad *)src)[6];
  ((Quad *)dst)[7] = ((const Quad *)src)[7];
  ((Quad *)dst)[8] = ((const Quad *)src)[8];
  ((Quad *)dst)[9] = ((const Quad *)src)[9];
  ((Quad *)dst)[10] = ((const Quad *)src)[10];
  ((Quad *)dst)[11] = ((const Quad *)src)[11];
}

#endif
