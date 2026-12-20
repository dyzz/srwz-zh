#include "ak.h"

extern int *portrait_ids, *portrait_kinds;
extern int portrait_reads, portrait_copies, portrait_phase, portrait_working;
extern void portrait_request(int, int, int, int, Portrait *, int, int);
extern Portrait *portrait_output;
extern int *portrait_input, portrait_buf0[], portrait_buf1[], decode_src,
    decode_flag;
extern Portrait *decode_dst;

/* 00181FD0. Start one read immediately. The two counters track unread
 * records and outstanding copies separately, including work in flight. */
void begin_portraits(Portrait *pool, int *ids, int *kinds, int count) {
  int id;
  portrait_ids = ids;
  portrait_kinds = kinds;
  portrait_reads = count;
  portrait_copies = count;
  id = (s16)*ids;
  if (id == -1)
    id = 0;
  portrait_request(id, (s16)*kinds, 0, 0, pool, -1, portrait_reads);
  portrait_phase = 0;
  portrait_working = 1;
  portrait_reads--;
}

/* 00182060. Reads overlap decoding. Select the buffer to release by
 * parity and reuse the output stride of one 0x4200-byte portrait. */
int portrait_status(void) {
  switch (portrait_phase) {
  case 0:
    if (loading())
      break;
    decode_src = portrait_input[1];
    decode_dst = portrait_output;
    decode_flag = 1;
    if (portrait_reads) {
      int id;
      portrait_output++;
      portrait_ids++;
      portrait_kinds++;
      id = (s16)*portrait_ids;
      if (id == -1)
        id = 0;
      portrait_request(id, (s16)*portrait_kinds, 0, 0, portrait_output, -1,
                       portrait_reads);
      portrait_reads--;
    }
    portrait_phase = 1;
    return 1;
  case 1:
    if (decode_flag == 2 && !loading()) {
      decode_flag = 0;
      portrait_copies--;
      if (!portrait_copies) {
        portrait_working = 0;
        release_data(portrait_buf0);
        return 0;
      }
      if (portrait_copies) {
        decode_src = portrait_input[1];
        decode_dst = portrait_output;
        decode_flag = 1;
      }
      if (portrait_reads & 1)
        release_data(portrait_buf0);
      else
        release_data(portrait_buf1);
      if (portrait_reads) {
        int id;
        portrait_ids++;
        portrait_kinds++;
        portrait_output++;
        id = (s16)*portrait_ids;
        if (id == -1)
          id = 0;
        portrait_request(id, (s16)*portrait_kinds, 0, 0, portrait_output, -1,
                         portrait_reads);
        portrait_reads--;
      }
    }
    return 1;
  }
  return 1;
}
