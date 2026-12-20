#include "menu.h"
extern void open_music(s16, s16);
extern int restart_music(int, int, int, int, int, int);
extern s16 selected_track(void);
extern int draw_music(int, int), tick_music(void *), music_busy(void);
typedef struct {
  u8 flags : 2;
  u8 source : 2;
  u8 rest : 4;
} MusicFlags;

/* 0042FD70 */
int music_handler(int cursor) {
  switch (STEP) {
  case 0: {
    s16 unit = -1;
    switch (((MusicFlags *)((u8 *)config + 152))->source) {
    case 0:
      unit = viewer_unit(config, 1, 0).id.unit;
      break;
    case 1:
      unit = viewer_unit(config, 0, 0).id.unit;
      break;
    }
    open_music(unit, ((Settings *)config)->track);
    STEP++;
    break;
  }
  case 1:
    cursor = draw_music(cursor, 40);
    emit_hint(72, 0, 0);
    switch ((s16)tick_music(viewer_input)) {
    case 1:
      set_track(config, selected_track());
      STEP++;
      break;
    case -1:
      STEP++;
      break;
    }
    break;
  case 2:
    if (!music_busy()) {
      restart_music(99, 0, 1, 1, 3, 0);
      reset(1);
    }
    break;
  }
  return cursor;
}
