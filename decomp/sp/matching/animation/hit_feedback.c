#include "ak.h"

extern s16 hit_enabled, hit_on_a, hit_off_a, hit_on_b, hit_off_b;
extern s16 hit_duration[], hit_a[], hit_b[], hit_c[], hit_d[];

/* 0018F930. The two channels keep their initial timing and their
 * running values. The caller in tick_root then updates the level bytes. */
void notify_hit(int on_b, int off_b, int level_b, int on_a, int off_a,
                int level_a) {
  notice_flag_a[0] = level_a;
  notice_flag_c[0] = level_a;
  hit_duration[0] = -1;
  notice_flag_b[0] = level_b;
  notice_flag_d[0] = level_b;
  hit_enabled = 1;
  hit_on_a = on_a;
  hit_off_a = off_a;
  hit_on_b = on_b;
  hit_off_b = off_b;
  hit_a[0] = on_a;
  hit_b[0] = off_a;
  hit_c[0] = on_b;
  hit_d[0] = off_b;
}
