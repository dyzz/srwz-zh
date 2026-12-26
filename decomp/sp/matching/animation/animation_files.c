#include "ak.h"

extern int format_path(char *, const char *, ...);
extern int resolve_file(char *);
extern void *read_index(char *, int);
extern const char host_format[];

/* 0030F180. Both entry points prepend "host:" in their own stack frame. */
int animation_file_id(char *name) {
  char path[256];
  format_path(path, host_format, name);
  return resolve_file(path);
}

/* 0030F1B0 */
void *load_index(char *name, int flag) {
  char path[256];
  format_path(path, host_format, name);
  return read_index(path, flag);
}
