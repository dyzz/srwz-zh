#include "ak.h"

/* 002EF760 */
int valid_tag(Turn *t, u8 *tags) {
  Shot *s = AT_INDEX(Shot, t->shots, tags[2]);
  int n = tags[1];
  return tags[4] ? n < s->hits.count : n < s->count;
}
