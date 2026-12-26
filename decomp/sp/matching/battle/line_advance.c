#include "ak.h"

/* 002F1760 */
void expand_line(char *dest, const char *text) {
  for (;;) {
    const char *pos = find_string(text, escape_newline);
    int length;
    int done = !pos;
    if (done)
      break;
    length = (u32)pos - (u32)text;
    copy_n(dest, text, length);
    text += length + 2;
    dest += length;
    *dest = '\n';
    dest++;
  }
  copy_string(dest, text);
}

/* 002F1800 */
void advance_line(SceneData *d, u8 index) {
  CueTrack *t;
  Dialogue *line;
  int sound;
  Cue *c = &cues[index];
  t = &d->tracks[c->track];
  if (!t->active) {
    set_cue(c, 0);
    return;
  }
  t->current++;
  if (t->current >= t->count) {
    set_cue(c, 0);
    return;
  }
  line = current_line(t);
  if (!line)
    return;
  sound = line->sound;
  if (sound) {
    int channel = index & 1;
    int side, face;
    char *text;
    clear_channel(channel);
    start_channel(sound, channel, 1);
    set_cue(c, 1);
    side = c->track >= 2;
    text = (char *)AT_INDEX(Bundle, d->sides[(u8)side].bundles,
                            t->sources[t->current])
               ->f +
           line->text;
    face = t->faces[t->current];
    if (!(0 > face)) {
      d->resource = face;
      copy_string(d->header, portraits.params[face]);
    } else
      copy_string(d->header, unknown_name);
    expand_line(d->body, text);
  }
}

/* 002F19C0 */
void prepare_layer_data(SceneData *d, u8 track, s8 row, int layer) {
  CueTrack *t = &d->tracks[track];
  int chosen = -1;
  int i;
  int spare = -1;
  Dialogue *line;
  u16 sound;
  for (i = 0; i < 2; i++) {
    if (!(AT_INDEX(Cue, cues, i))->state) {
      if (!channel_pending(i)) {
        chosen = i;
        break;
      }
      spare = i;
    }
  }
  /* Prefer an unoccupied channel with no pending audio. The last
   * unoccupied one is the fallback if both channels still have audio. */
  if (chosen < 0) {
    if (spare >= 0)
      chosen = spare;
    else
      return;
  }
  if (row < 0) {
    t->active = 1;
    t->current = 0;
  } else {
    t->active = 0;
    t->current = row;
  }
  line = current_line(t);
  if (!line)
    return;
  sound = line->sound;
  if (sound) {
    int channel = chosen & 1;
    int side, face;
    char *text;
    Cue *c;
    clear_channel(channel);
    start_channel(sound, channel, 1);
    c = &cues[chosen];
    c->track = track;
    c->state = 1;
    c->id = layer;
    side = track >= 2;
    text = (char *)AT_INDEX(Bundle, d->sides[(u8)side].bundles,
                            t->sources[t->current])
               ->f +
           line->text;
    face = t->faces[t->current];
    if (!(0 > face)) {
      d->resource = face;
      copy_string(d->header, portraits.params[face]);
    } else
      copy_string(d->header, unknown_name);
    expand_line(d->body, text);
  }
}
