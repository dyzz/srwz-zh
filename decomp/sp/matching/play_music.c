#include "menu.h"
extern int music_disabled(int), music_busy(void), playback_state(void);
extern void clear_music(int), reset_music(void), record_song(s16),
    begin_music(int);
extern int song_pending, song_kind, song_fade, song_volume, song_clock,
    song_step, song_final, song_queue_index, scene;
extern u8 requested_song[], playing_song[];
extern s16 song_aux, song_id;
typedef struct {
  s16 id, level, fade, repeat, kind, aux;
} Song;
extern Song song_queue[4];

/* 00182FC0 */
int restart_music(int id, int level, int fade, int repeat, int kind, int aux) {
  if (kind == 3 && music_disabled(1)) {
    clear_music(1);
    song_pending = 0;
    return 1;
  }
  if (!music_busy()) {
    song_kind = kind;
    if (kind == 3) {
      if (id == -2)
        id = requested_song[0];
      if (scene == 8 || repeat) {
        int state = playback_state();
        if ((state == 1 || state == 2) && playing_song[0] == id) {
          song_pending = 0;
          return 1;
        }
      }
      reset_music();
      if (scene != 61)
        record_song(id);
      song_fade = fade;
      playing_song[0] = id;
      song_volume = level;
      song_clock = 0;
      song_step = 0;
      song_final = 0;
      song_queue_index = 0;
      begin_music(1);
      return 1;
    }
    song_aux = aux;
    song_id = id;
    begin_music(200);
  } else {
    int i;
    for (i = 0; i < 4; i++) {
      if (song_queue[i].kind == 4) {
        song_queue[i].id = id;
        song_queue[i].level = level;
        song_queue[i].fade = fade;
        song_queue[i].repeat = repeat;
        song_queue[i].kind = kind;
        song_queue[i].aux = aux;
        return 2;
      }
    }
    return 0;
  }
  return 0;
}
