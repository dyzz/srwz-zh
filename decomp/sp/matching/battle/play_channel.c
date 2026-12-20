#include "ak.h"

/* 002F2FA0 */
void play_channel(int a, int b, int c) {
  if (context->enabled)
    send_channel(a, b, c, 1);
}
