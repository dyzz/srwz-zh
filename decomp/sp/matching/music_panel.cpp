#include "widgets.h"
extern "C" {
#include "menu.h"
}
struct TrackEntry {
  s16 id;
  u8 rest[10];
};
struct UnitRecord {
  u8 bytes[68];
};
struct MusicContext {
  u8 reserved[168];
  UnitRecord *unit;
};
class MusicPanel : public List {
public:
  u8 header[20];
  TrackEntry items[167];
  u8 tail[8];
  MusicPanel();
  ~MusicPanel();
  virtual int music_keys(u16, u16);
};
inline MusicPanel::MusicPanel() {}
extern "C" {
extern MusicPanel *music_panel;
extern MusicContext music_context;
extern UnitRecord unit_catalog[];
extern s16 track;
extern void setup_music(MusicPanel *, MusicContext *, s16, int);
extern int paint_music(MusicPanel *, int, int);

/* 00340B40 */
void open_music(s16 unit, s16 selected) {
  music_panel = new MusicPanel;
  if (unit < 0)
    setup_music(music_panel, 0, selected, 1);
  else {
    music_context.unit = &unit_catalog[unit];
    setup_music(music_panel, &music_context, selected, 1);
  }
}

/* 00340C60 */
int draw_music(int cursor, int z) {
  return paint_music(music_panel, cursor, z);
}

/* 00340C80 */
int tick_music(void *p) {
  Frame *input = (Frame *)p;
  switch (music_panel->music_keys(input->ids.data[1], input->ids.data[3])) {
  case -1:
    return -1;
  case 1: {
    MusicPanel *p = music_panel;
    int t = (int)p->count * p->page;
    s16 index = t + p->pos; /* EE items start at +52. Keep the scaled index on
                               the left of the address addition. */
    track = *(s16 *)(index * sizeof(TrackEntry) + (u8 *)p + 52);
    return 1;
  }
  case 2:
    track = 102;
    return 1;
  }
  return 0;
}

/* 00340D50 */
s16 selected_track(void) { return track; }

/* 00340D60 */
void stop_music(void) {
  if (music_panel)
    delete music_panel;
  music_panel = 0;
}
}
