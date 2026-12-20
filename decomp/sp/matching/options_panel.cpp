#include "widgets.h"
struct SystemFlags {
  u8 low : 3, vibration : 1, high : 4;
};
struct Option {
  s16 id;
  u8 description[40];
};
class Options {
public:
  virtual int draw(int cursor, int x, int y, int z);
  virtual void slot1();
  virtual void slot2();
  virtual void slot3();
  virtual int cancel();
  u8 start[36];
  Option entries[15];
  u8 middle[19];
  s8 selected;
  u8 rest[38];
};
struct Focus;
extern "C" {
extern SystemFlags system_options[];
extern Options *options_panel;
extern int option_result;
extern Focus *get_focus(), *saved_focus;
extern void set_focus(Focus *), begin_options(Options *),
    option_label(Options *, int, void *), release_input();
extern void *option_on, *option_off, *option_help[];
extern u8 options_active;
extern int draw_help(int, void *, int, int, int, int), option_ready(Options *),
    option_moving(Options *), confirm_option(Options *);
extern void previous_option(Options *), next_option(Options *),
    dismiss_options(Options *);

/* 00417DD0 */
void refresh_options();

/* 00417D30 */
void free_options() {
  if (options_panel)
    delete options_panel;
  options_panel = 0;
}

/* 00417D70 */
void open_options(int) {
  saved_focus = get_focus();
  set_focus(0);
  refresh_options();
  if (!options_active)
    begin_options(options_panel);
  options_active = 1;
}

/* 00417DD0 */
void refresh_options() {
  if (system_options[0].vibration)
    option_label(options_panel, 5, option_on);
  else
    option_label(options_panel, 5, option_off);
}

/* 00417E40 */
int draw_options(int cursor, int z) {
  release_input();
  cursor = options_panel->draw(cursor, -86, -64, 60);
  return draw_help(
      cursor, option_help[options_panel->entries[options_panel->selected].id],
      0, 0, 20, 0);
}

/* 00417EE0 */
int tick_options(void *p) {
  u16 *keys = (u16 *)p;
  if (option_ready(options_panel)) {
    options_active = 0;
    switch (option_result) {
    case -1:
      return -1;
    case 1:
      return -1;
    case 2:
    case 3:
    case 4:
    case 6:
      return (s16)option_result;
    }
  }
  if ((u8)option_moving(options_panel) == 1)
    return 0;
  if (keys[169] & 0x1000)
    previous_option(options_panel);
  else if (keys[169] & 0x4000)
    next_option(options_panel);
  else if (keys[167] & 64) {
    option_result = options_panel->cancel();
    dismiss_options(options_panel);
  } else if (keys[167] & 32) {
    switch (option_result = confirm_option(options_panel)) {
    case 1:
      dismiss_options(options_panel);
      break;
    case 5:
      system_options[0].vibration ^= 1;
      refresh_options();
      sound(5);
      break;
    case 2:
    case 3:
      return (s16)option_result;
    case 4:
    case 6:
      dismiss_options(options_panel);
      break;
    }
  }
  return 0;
}

/* 004180E0 */
void close_options() { set_focus(saved_focus); }
}
