#include "ak.h"

/* 002F3F30 */
Resource *resource_at(Catalog *c, u8 n) {
  if (n >= 32)
    script_error(bad_resource, cab_source, 43);
  return &c->resources[n];
}

/* 002F3FA0 */
s8 import_resource(Catalog *c, void *data, int id) {
  u8 i;
  for (i = 0; i < 32; i++)
    if (add_resource(&c->resources[i], data, id))
      return i;
  return -1;
}

/* 002F4050 */
void assign_slot(Catalog *c, u8 bank, u8 slot, int value) {
  s8(*indices)[4] = c->indices;
  indices[bank][slot] = value;
}

/* 002F4070 */
void assign_bank(Catalog *c, u8 bank, int value) {
  int i;
  for (i = 0; i < 4; i++)
    assign_slot(c, bank, i, value);
}
