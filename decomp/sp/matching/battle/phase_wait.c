#include "ak.h"

/* 002E95D0 */
int phase_wait(void) {
  if (loading())
    return 0;
  demo_files.offsets = (u32 *)demo_files.base;
  demo_files.data = demo_files.base + demo_files.next - demo_files.start;
  if (context->show_alt)
    bind_demo_texture(&demo_files);
  phase = phase_prepare;
  return 0;
}
