#include "ak.h"

/* 002FDE90 */
void configure_store(Store *s, int a, int b) {
  s->bytes[0] = a;
  s->bytes[1] = b;
  if (s->bytes[0]) {
    switch (s->bytes[1]) {
    case 2:
      s->width = 0x116000;
      s->slots = 2;
      s->stride = 0x14400;
      s->limit = 2;
      break;
    case 1:
      s->width = 0x1b9000;
      s->slots = 1;
      s->stride = 0xb3000;
      s->limit = 1;
      break;
    case 3:
      s->width = 0xbc000;
      s->slots = 3;
      break;
    case 0:
    default:
      s->width = 0x1b9000;
      s->slots = 1;
      s->stride = 0xb3000;
      s->limit = 1;
      break;
    }
  } else {
    s->stride = 0;
    s->limit = 0;
    switch (s->bytes[1]) {
    case 2:
      s->width = 0x116000;
      s->slots = 2;
      s->stride = 0x14400;
      s->limit = 2;
      break;
    case 1:
      s->width = 0x261000;
      s->slots = 1;
      break;
    case 3:
      s->width = 0xbc000;
      s->slots = 3;
      break;
    case 0:
    default:
      s->width = 0x261000;
      s->slots = 1;
      break;
    }
  }
}
