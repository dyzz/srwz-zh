#include "menu.h"
MenuHandler menu_handlers[16] = {
    settings_handler,  viewer_confirm,        options_handler, load_handler,
    save_handler,      audio_options_handler, music_handler,   partner_handler,
    unit_handler,      pilot_handler,         weapon_handler,  mode_handler,
    formation_handler, actions_handler,       team_handler,    viewer_idle};
Frame *viewer_input = &view_frame;
