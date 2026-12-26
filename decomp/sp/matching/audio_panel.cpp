#include "widgets.h"
class AudioPanel : public Object {
public:
  s8 line;
  u8 ext[7];
  AudioPanel();
  ~AudioPanel();
  virtual int tick(void *);
};
extern "C" {
extern AudioPanel *audio_panel;
extern int paint_audio_menu(AudioPanel *, int, int),
    draw_help(int, void *, int, int, int, int);
extern void *audio_help[];

/* 00418540 */
void open_audio_options(void) { audio_panel = new AudioPanel; }

/* 00418580 */
int draw_audio_options(int cursor, int z) {
  cursor = paint_audio_menu(audio_panel, cursor, z);
  return draw_help(cursor, audio_help[audio_panel->line], 0, 0, 20, 0);
}

/* 004185F0 */
int tick_audio_options(void *input) { return (s16)audio_panel->tick(input); }

/* 00418630 */
void close_audio_options(void) {
  if (audio_panel)
    delete audio_panel;
  audio_panel = 0;
}
}
