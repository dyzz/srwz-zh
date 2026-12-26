#include "menu.h"
typedef struct {
  u8 low : 3, vibration : 1, high : 4;
} SystemFlags;
typedef struct {
  u8 low : 4, vibration : 4;
} SaveFlags;
extern SystemFlags system_options[];
extern void begin_card(void), end_card(void), start_save(void),
    start_load(void), close_card(void);
extern int paint_card(int), step_card(void *);

/* 00417890 */
void open_save(void) {
  ((SaveFlags *)((u8 *)config + 152))->vibration = system_options[0].vibration;
  begin_card();
  start_save();
}

/* 004178F0 */
int draw_save(int cursor) { return paint_card(cursor); }

/* 00417900 */
int tick_save(void *input) { return step_card(input); }

/* 00417910 */
void close_save(void) {
  end_card();
  close_card();
}

/* 00417940 */
void open_load(void) {
  begin_card();
  start_load();
}

/* 00417970 */
int draw_load(int cursor) { return paint_card(cursor); }

/* 00417980 */
int tick_load(void *input) { return step_card(input); }

/* 00417990 */
void close_load(void) {
  end_card();
  close_card();
}
