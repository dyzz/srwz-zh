#include "ak.h"

/* 002FD670 */
void prepend_matrix(Matrix *m, Matrix *parent) {
  Matrix *tmp = (Matrix *)0x70000050;
  Matrix *product = (Matrix *)0x70000090;
  typedef struct {
    u32 data[16];
  } Words;
  *(Words *)tmp = *(Words *)m;
  rotation_matrix = parent;
  matrix_product(product, rotation_matrix, tmp);
  *(Words *)m = *(Words *)product;
}
