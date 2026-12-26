/* Runs tools/special_disc/vocal_bgm/native/music_control.c on scripted input.
 * stdin, per case: function a0..a5, busy count, rpc_busy result, flag; then one hex line
 * per variable in VARS order. stdout: calls and results, "=" lines with the variables. */
#include <fenv.h>
#include <stdio.h>
#include <string.h>
#include "music_control.h"
int music_state, play_state, control_request, fade_type, fade_left, fade_total;
int song_paused, song_arg, request_kind, load_now, load_wait, disc_busy, scene;
unsigned char current_song, previous_song;
int song_file, song_entry, iop_sq, iop_hd, seq_client;
short cue_bank, cue_file;
struct request queue[4];
struct seq_args seq_args;
unsigned char song_files[104];
unsigned short song_base;
int seq_offsets[1024];
struct song_param song_params[128];
float fade_gain;
static int busy, rpc_result, flag;
#define V(n) {&n, sizeof(n)}
static struct { void *p; unsigned n; } vars[] = {
 V(music_state), V(play_state), V(control_request), V(fade_type), V(fade_left), V(fade_total),
 V(song_paused), V(song_arg), V(request_kind), V(load_now), V(load_wait), V(disc_busy), V(scene),
 V(current_song), V(previous_song), V(song_file), V(song_entry), V(iop_sq), V(iop_hd), V(cue_bank), V(cue_file),
 V(queue), V(seq_args), V(song_files), V(song_base), V(seq_offsets), V(song_params), V(fade_gain),
};
#define COUNT (sizeof(vars) / sizeof(*vars))
int seq_rpc(int cmd, int arg) { printf("seq %x %x\n", cmd, arg); return cmd == 0x8090 ? (busy ? busy-- : 0) : 0; }
static int args_call(const char *n, int cmd, struct seq_args *a)
{
 printf("%s %x %x %x %x %x %x\n", n, cmd, a->addr, a->spu, a->slot, a->offset, a->size);
 return 0;
}
int seq_rpc_args(int cmd, struct seq_args *a) { return args_call("args", cmd, a); }
int seq_rpc_async(int cmd, struct seq_args *a) { return args_call("async", cmd, a); }
int rpc_busy(void *c) { (void)c; printf("poll\n"); return rpc_result; }
void sd_param(int w, int c, int p, int v) { printf("sd %x %x %x %x\n", w, c, p, v); }
void copy_name(char *n) { (void)n; printf("name\n"); }
void load_song_files(int e) { printf("files %x %x\n", seq_offsets[e], seq_offsets[e + 3] - seq_offsets[e]); }
int flag_test(int f) { printf("flag? %x\n", f); return flag; }
void flag_clear(int f) { printf("flag- %x\n", f); }
void mark_song_heard(int s) { printf("heard %x\n", s); }
int main(void)
{
 char f[32], hex[16384];
 int a[6], r;
 fesetround(FE_TOWARDZERO); /* as the EE FPU */
 while (scanf("%31s %d %d %d %d %d %d %d %d %d", f, a, a + 1, a + 2, a + 3, a + 4, a + 5, &busy, &rpc_result, &flag) == 10) {
  for (unsigned i = 0; i < COUNT; i++) {
   if (scanf("%16383s", hex) != 1 || strlen(hex) != 2 * vars[i].n) return 2;
   for (unsigned k = 0; k < vars[i].n; k++) sscanf(hex + 2 * k, "%2hhx", (unsigned char *)vars[i].p + k);
  }
  r = 0;
  if (!strcmp(f, "music_update")) r = music_update(a[0]);
  else if (!strcmp(f, "music_stop")) music_stop();
  else if (!strcmp(f, "music_start")) music_start();
  else if (!strcmp(f, "load_song")) load_song(a[0]);
  else if (!strcmp(f, "music_next_request")) music_next_request();
  else if (!strcmp(f, "music_request_control")) music_request_control(a[0]);
  else if (!strcmp(f, "music_request_fade")) music_request_fade(a[0], a[1]);
  else if (!strcmp(f, "request_song")) r = request_song(a[0], a[1], a[2], a[3], a[4], a[5]);
  else return 3;
  printf("ret %x\n", r);
  for (unsigned i = 0; i < COUNT; i++) {
   printf("=");
   for (unsigned k = 0; k < vars[i].n; k++) printf("%02x", ((unsigned char *)vars[i].p)[k]);
   printf("\n");
  }
 }
 return 0;
}
