#include "widgets.h"
class TeamPanel : public List {
public:
  u8 ext[590];
  u8 enabled;
  virtual void slot0();
};
extern "C" {
extern void setup_team(TeamPanel *, s8, s16);
extern TeamPanel *team_panel;
extern s16 *selected_team(TeamPanel *);
extern int preview_team(int, int, s16, int, int),
    paint_team(TeamPanel *, int, int, int, int);
extern int draw_summary(int, int, int);

/* 0042B2C0 */
void open_team(s8 side, s16 id) {
  team_panel = new TeamPanel;
  setup_team(team_panel, side, id);
}

/* 0042B390 */
int draw_team(int cursor, int x, int y, int z) {
  if (team_panel->enabled == 1)
    cursor = preview_team(cursor, 2, *selected_team(team_panel), -1, 0);
  cursor = draw_summary(cursor, 0, 0);
  return paint_team(team_panel, cursor, x, y, z);
}

/* 0042B440 */
int tick_team(void *input) { return (s16)team_panel->tick(input); }

/* 0042B480 */
s16 team_choice(void) { return *selected_team(team_panel); }

/* 0042B4B0 */
void close_team(void) {
  if (team_panel)
    delete team_panel;
  team_panel = 0;
}
}
