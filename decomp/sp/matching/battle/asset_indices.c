#include "ak.h"

/* 002F2CD0 */
PilotIndex *pilot_index(AssetIndex *db, s16 id) {
  if (id < 0)
    return 0;
  return &db->pilots[id];
}

/* 002F2D00 */
RobotIndex *robot_index(AssetIndex *db, s16 id) {
  RobotIndex *p = 0;
  if (id < 0)
    return p;
  p = &db->robots[id];
  return p;
}

/* 002F2D40 */
WeaponIndex *weapon_index(AssetIndex *db, s16 unit, s8 weapon) {
  if (unit < 0 || weapon < 0)
    return 0;
  return &db->weapons[weapon + unit * 21];
}

/* 002F2D90 */
BackgroundIndex *background_index(AssetIndex *db, u16 id) {
  return &db->backgrounds[id];
}

/* 002F2DB0 */
void load_indices(AssetIndex *db) {
  db->pilots = load_index(pilots_file, 0);
  db->robots = load_index(robots_file, 0);
  db->weapons = load_index(weapons_file, 0);
  db->backgrounds = load_index(backgrounds_file, 0);
}

/* 002F2E20 */
void release_indices(AssetIndex *db) {
  if (db->pilots) {
    free_bytes(db->pilots);
    db->pilots = 0;
  }
  if (db->robots) {
    free_bytes(db->robots);
    db->robots = 0;
  }
  if (db->weapons) {
    free_bytes(db->weapons);
    db->weapons = 0;
  }
  if (db->backgrounds) {
    free_bytes(db->backgrounds);
    db->backgrounds = 0;
  }
}
