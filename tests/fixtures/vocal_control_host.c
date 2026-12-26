/* The game's music layer (native/music_control.c) driving the control part of player.c.
 * Around them: a model of the sequence server, as measured in the emulator, and of the
 * disc (a song opens when opens() is called). */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "music_control.h"

/* ---- game variables and services ---- */
int music_state, play_state, control_request, fade_type, fade_left, fade_total;
int song_paused, song_arg, request_kind, load_now, load_wait, disc_busy, scene = 20;
unsigned char current_song, previous_song, song_files[104];
int song_file, song_entry, iop_sq, iop_hd, seq_client, seq_offsets[1024];
short cue_bank, cue_file;
struct request queue[4] = {{.kind = REQUEST_NONE}, {.kind = REQUEST_NONE}, {.kind = REQUEST_NONE}, {.kind = REQUEST_NONE}};
struct seq_args seq_args;
unsigned short song_base;
struct song_param song_params[104];
float fade_gain = 0.5f;
int seq_rpc_args(int c, struct seq_args *a) { (void)c; (void)a; return 0; }
int seq_rpc_async(int c, struct seq_args *a) { (void)c; (void)a; return 0; }
int rpc_busy(void *c) { (void)c; return 0; }
void sd_param(int w, int c, int p, int v) { (void)w; (void)c; (void)p; (void)v; }
void copy_name(char *n) { (void)n; }
int flag_test(int f) { (void)f; return 0; }
void flag_clear(int f) { (void)f; }
void mark_song_heard(int s) { (void)s; }

/* ---- sequence server ---- */
static int seq_playing, seq_volume, seq_position;
static int server(int cmd, int arg)
{
 if (cmd == 0) seq_playing = 1;
 if (cmd == 0x20) seq_playing = 0;
 if (cmd == 0xb0) seq_volume = arg;
 if (cmd == 0x8090) return seq_playing;
 return 0;
}

/* ---- player.c around its control part ---- */
typedef struct { int x; } OggVorbis_File;
static OggVorbis_File vf;
static void ov_clear(OggVorbis_File *v) { (void)v; }
static unsigned telemetry[32], load_track, load_stage, requested_volume;
static int ready = 1, wanted, fill, opened, close_pending;
static int pcm_playing, pcm_volume = -1, pcm_starts, pcm_pauses, polls;
static int call(int cmd, void *data, int n)
{
 (void)n;
 polls++;
 if (cmd == 5) pcm_volume = *(unsigned *)data;
 if (cmd == 7) { pcm_playing = 0; pcm_pauses++; }
 if (cmd == 4) pcm_playing = 0;
 return 0;
}
/* The game's file table: a few rows, then an empty one. */
static char table_rows[4][48] = {"\\\\BGM\\\\BGM.BIN;1", "\\\\DATA\\\\VOCAL.BIN;1", "\\\\BGM\\\\VOCAL.BIN;1"};
static const char *file_table = table_rows[0];
static int native(int cmd, int arg);
#define NATIVE native
static void fallback(unsigned reason);
#include "control-under-test.inc"
static int native(int cmd, int arg) { return player_native(cmd, arg) ? 0 : server(cmd, arg); }
int seq_rpc(int cmd, int arg) { return native(cmd, arg); }
void load_song_files(int e) { (void)e; player_stop(); seq_playing = 0; }

static void opens(void) { requested_volume = 0x4800; load_stage = 3; opened = 1; pcm_starts++; sent_volume = ~0u; poll(); }
/* One frame: the hook on music_update runs the player first. */
static void frame(void)
{
 if (wanted && opened && !paused) { poll(); pcm_playing = 1; }
 music_update(1);
 assert(!(seq_playing && pcm_playing));
 if (seq_playing) seq_position++;
}
static void frames(int n) { while (n--) frame(); }
static void stop(void) { player_stop(); music_stop(); } /* hook_stop runs first */
static void play(int song, int silent)
{
 stop();
 music_state = STATE_IDLE;
 assert(request_song(song, silent, 0, 0, REQUEST_SONG, 0) == 1);
 frames(6);
 assert(music_state == STATE_IDLE);
}

static void test_fade_out(void)
{
 play(9, 0); opens(); frames(3);
 assert(pcm_playing && !seq_playing && pcm_volume == 0x4800);
 music_request_fade(FADE_OUT, 32);
 for (int i = 31, last = 0x4800; i >= 0; i--) {
  frame(); poll();
  assert(pcm_volume == 0x4800 * (128 * i / 32) / 128 && pcm_volume < last);
  last = pcm_volume;
 }
 assert(pcm_volume == 0 && music_state == STATE_IDLE);
 /* A new song starts at full volume again, however quiet its original is. */
 song_params[3].volume = 90;
 play(3, 0); opens(); frame();
 assert(pcm_playing && pcm_volume == 0x4800 && pcm_starts == 2);
}
static void test_fade_in(void)
{
 play(9, 1); /* loaded, not started */
 assert(!wanted && !seq_playing && play_state == PLAY_PAUSED);
 music_request_control(CONTROL_START_SILENT); frame();
 assert(wanted); opens(); frame(); assert(pcm_playing && pcm_volume == 0);
 music_request_fade(FADE_IN, 60); frames(30); poll();
 assert(pcm_volume == 0x4800 / 2);
 frames(30); poll(); assert(pcm_volume == 0x4800);
 /* While it plays, "start silent" neither restarts it nor loads it again. */
 music_request_control(CONTROL_START_SILENT); frames(2);
 assert(pcm_volume == 0 && pcm_playing && pcm_starts == 1 && telemetry[6] == 1);
}
static void test_pause(void)
{
 play(9, 0); opens(); frames(3);
 music_request_control(CONTROL_PAUSE); frame();
 assert(!pcm_playing && pcm_pauses == 1 && wanted && opened);
 frames(100); assert(!pcm_playing && !seq_playing);
 music_request_control(CONTROL_PAUSE); frames(2); assert(pcm_pauses == 1);
 music_request_control(CONTROL_START); frames(2);
 assert(pcm_playing && !seq_playing && pcm_starts == 1 && telemetry[6] == 1);
 music_start(); frames(2); assert(pcm_playing && telemetry[6] == 1); /* ignored while playing */
 /* Stop ends the pause: the same song then starts from the beginning. */
 music_request_control(CONTROL_PAUSE); frame(); stop(); assert(!paused && !wanted);
 music_start(); assert(wanted && !paused && telemetry[6] == 2);
}
static void test_pause_while_loading(void)
{
 play(9, 0); assert(wanted && !opened);
 music_request_control(CONTROL_PAUSE); frame(); assert(paused && !pcm_pauses);
 opens(); frames(5); assert(!pcm_playing);
 music_request_control(CONTROL_START); frames(2); assert(pcm_playing && pcm_starts == 1);
}
static void test_fallback(void)
{
 play(9, 0); fallback(4); assert(seq_playing && !wanted);
 frames(50);
 int at = seq_position;
 music_request_control(CONTROL_PAUSE); frames(5); assert(!seq_playing);
 music_request_control(CONTROL_START); frames(5);
 assert(seq_playing && !wanted && telemetry[6] == 1 && seq_position > at); /* the game's own song resumes */
 music_request_fade(FADE_OUT, 10); frames(10); assert(seq_volume == 0);
 /* Falling back during a pause stays silent until the game resumes. */
 play(3, 0); music_request_control(CONTROL_PAUSE); frame();
 fallback(2); frames(5); assert(!seq_playing);
 music_request_control(CONTROL_START); frames(2); assert(seq_playing && !wanted);
 /* The next song is tried again. */
 play(9, 0); assert(wanted);
}
static void test_cues(void)
{
 /* Volume, registration and status of the cue bank never reach the player. */
 play(9, 0); opens(); frames(2);
 int before = pcm_volume;
 seq_rpc(0xb1, 0); seq_rpc(0x9051, 0); seq_rpc(0xa1, 2112); seq_rpc(0x21, 0); frames(2);
 assert(pcm_playing && pcm_volume == before && !pcm_pauses && telemetry[6] == 1);
}
/* A release disc without a music pack: the game keeps everything. */
static void test_no_music_file(void)
{
 table_rows[2][0] = 0;
 play(9, 0); frames(5);
 assert(seq_playing);
 music_request_fade(FADE_OUT, 10); frames(10); assert(seq_volume == 0);
 music_request_control(CONTROL_PAUSE); frames(3); assert(!seq_playing);
 int at = seq_position;
 music_request_control(CONTROL_START); frames(3); assert(seq_playing && seq_position > at);
 play(3, 1); music_request_control(CONTROL_START_SILENT); frames(3); assert(seq_playing);
 stop(); play(5, 0); frames(3); assert(seq_playing);
 assert(!wanted && !paused && !load_stage && !close_pending && !telemetry[6] && !telemetry[27]);
}
/* Nothing is decided before the game has read its file table. */
static void test_late_file_table(void)
{
 file_table = 0; play(9, 0); assert(seq_playing && !wanted);
 file_table = table_rows[0]; play(9, 0); assert(wanted && !seq_playing);
}
int main(int argc, char **argv)
{
 assert(argc == 2);
 for (int i = 0; i < 104; i++) { song_files[i] = i; song_params[i].volume = 155; }
#define TEST(name) if (!strcmp(argv[1], #name)) { test_##name(); puts("PASS " #name); return 0; }
 TEST(fade_out) TEST(fade_in) TEST(pause) TEST(pause_while_loading) TEST(fallback) TEST(cues)
 TEST(no_music_file) TEST(late_file_table)
 return 2;
}
