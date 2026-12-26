#include "menu.h"
extern void open_load(void);
extern int draw_load(int), tick_load(void *);

/* 0042FB50 */
int load_handler(int cursor) {
  switch (STEP) {
  case 0:
    open_load();
    STEP++;
    break;
  case 1:
    cursor = draw_load(cursor);
    switch ((s16)tick_load(viewer_input)) {
    case 1:
    case -1:
      pop();
      break;
    }
    break;
  }
  return cursor;
}
extern void open_save(void);
extern int draw_save(int), tick_save(void *);

/* 0042FC00 */
int save_handler(int cursor) {
  switch (STEP) {
  case 0:
    open_save();
    STEP++;
    break;
  case 1:
    cursor = draw_save(cursor);
    switch ((s16)tick_save(viewer_input)) {
    case 1:
    case -1:
      pop();
      break;
    }
    break;
  }
  return cursor;
}
extern void close_audio_options(void);
extern void open_audio_options(void);
extern int draw_audio_options(int, int), tick_audio_options(void *);

/* 0042FCB0 */
int audio_options_handler(int cursor) {
  switch (STEP) {
  case 0:
    open_audio_options();
    STEP++;
    break;
  case 1:
    cursor = draw_audio_options(cursor, 40);
    switch ((s16)tick_audio_options(viewer_input)) {
    case 1:
    case -1:
      close_audio_options();
      pop();
      break;
    }
    break;
  }
  return cursor;
}
