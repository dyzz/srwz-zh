#include "menu.h"
extern void stop_stream(void *), stop_effects(void *), stop_channels(void *);

/* 001D83F0 */
void stop(void *ctx) {
  stop_stream(ctx);
  stop_effects(ctx);
  stop_channels(ctx);
}
