/* The game's own music control layer, decompiled to readable C.
 *
 * Reference only: nothing here is linked into the player or a disc. It says what
 * the game expects from whatever plays its music, which is the contract player.c
 * has to keep. It is behaviour-equivalent, not byte-matching:
 * tests/test_vocal_native_control.py runs it against the original machine code
 * of all three games and compares every call and every variable.
 *
 * Function and variable addresses per game are in music_control.json.
 *
 * Left out, because they are not music control: the file part of load_song (three
 * synchronous reads of SQ, HD and BD), the cue-bank states 200-202 and the PCM
 * stream states 300-305 of music_update.
 *
 * One frame of the game: music_update(1). Everything else only leaves a request
 * in a variable and a state number for music_update to act on, except stop() and
 * load_song(), which act at once.
 */
#include "music_control.h"

/* Sequence server commands. A command with 0x8000 set takes or returns 64 bytes. */
enum {
 SEQ_START = 0,         /* also resumes after SEQ_STOP; ignored while playing */
 SEQ_STOP = 0x20,       /* keeps the position; notes ring out */
 SEQ_SET_HD = 0x40,
 SEQ_EFFECT = 0xa0,
 SEQ_VOLUME = 0xb0,     /* 0..255, music only; 0xb1 is the same for cues */
 SEQ_BUSY = 0x8090,
 SEQ_REGISTER = 0x9050, /* SQ/HD, from seq_args */
 SEQ_BD = 0x9060,
 SEQ_READ = 0x90e0,
};

/* A fade works on this scale, not on the volume of the song, so the first step of
 * a fade-out can jump: songs are loaded at 90..220 (song_params[].volume). */
#define FADE_FULL (256.0f * fade_gain)

int music_state_get(void) { return music_state; }
void music_state_set(int state) { music_state = state; }

/* Start a song that was loaded paused, or go on after a pause. */
void music_start(void)
{
 play_state = PLAY_RUNNING;
 seq_rpc(SEQ_START, 0);
}

/* Stop at once and drop pending requests. Waits until the sequence server is idle.
 * It does not touch music_state: a fade that was running stays in STATE_FADE with
 * type 0, and only music_state_set() or the next load ends that. */
void music_stop(void)
{
 if (seq_rpc(SEQ_BUSY, 0)) {
  seq_rpc(SEQ_STOP, 0);
  while (seq_rpc(SEQ_BUSY, 0)) {}
 }
 play_state = PLAY_NONE;
 control_request = 0;
 fade_type = 0;
 fade_left = 0;
 fade_total = 0;
}

/* Requests from the game. They are taken only in STATE_IDLE, except a fade. */
void music_request_control(int request)
{
 if (music_state_get() != STATE_IDLE) return;
 control_request = request;
 music_state = STATE_CONTROL;
}

void music_request_fade(int type, int frames)
{
 fade_type = type;
 fade_left = frames;
 fade_total = frames;
 music_state = STATE_FADE;
}

/* Ask for a song or a cue bank. The song itself is loaded by music_update from
 * STATE_LOAD on. Returns 1 taken, 2 queued, 0 lost (or a cue bank taken). */
int request_song(int song, int paused, int arg, int keep, int kind, int bank)
{
 if (kind == REQUEST_SONG && flag_test(1)) {
  flag_clear(1); /* "leave the music alone once" */
  load_now = 0;
  return 1;
 }
 if (music_state_get() != STATE_IDLE) {
  for (int i = 0; i < 4; i++)
   if (queue[i].kind == REQUEST_NONE) {
    queue[i].song = song;
    queue[i].paused = paused;
    queue[i].arg = arg;
    queue[i].keep = keep;
    queue[i].kind = kind;
    queue[i].bank = bank;
    return 2;
   }
  return 0;
 }
 request_kind = kind;
 if (kind != REQUEST_SONG) {
  cue_bank = bank;
  cue_file = song;
  music_state_set(STATE_CUES);
  return 0; /* Original and Best leave 3 here; nothing depends on it in this layer */
 }
 if (song == -2) song = previous_song;
 /* Asking for the song that is already there does not restart it. */
 if ((scene == 8 || keep) && (play_state == 1 || play_state == PLAY_RUNNING) && current_song == song) {
  load_now = 0;
  return 1;
 }
 music_stop();
 if (scene != SCENE_NOT_HEARD) mark_song_heard((short)song);
 song_arg = arg;
 current_song = song;
 song_paused = paused;
 control_request = 0;
 fade_type = 0;
 fade_left = 0;
 fade_total = 0;
 music_state_set(STATE_LOAD);
 return 1;
}

/* The state machine is idle again: replay the oldest song or cue request that
 * arrived while it was busy, and move the other three up. */
void music_next_request(void)
{
 music_state = STATE_IDLE;
 if (queue[0].kind == REQUEST_NONE) return;
 request_song(queue[0].song, queue[0].paused, queue[0].arg, queue[0].keep, queue[0].kind, queue[0].bank);
 for (int i = 0; i < 3; i++) queue[i] = queue[i + 1];
 queue[3].kind = REQUEST_NONE;
}

/* Song number (current_song) to file number. A song without a file becomes 84 or
 * 85, and current_song is changed to match. */
static void pick_song_file(void)
{
 song_file = song_files[current_song];
 if (current_song != 0 && song_file == 0) {
  current_song = load_now != 0 ? 85 : 84;
  song_file = song_files[current_song];
 }
}

/* Registers the uploaded song and starts it, or leaves it ready but silent.
 * Common tail of load_song() and STATE_REGISTER; params is the song whose
 * loudness is used (the two callers index it differently, see below). */
static void play_loaded(int paused, int params)
{
 seq_rpc(SEQ_VOLUME, song_params[params].volume);
 seq_rpc(SEQ_SET_HD, iop_sq);
 if (paused == 0) {
  play_state = PLAY_RUNNING;
  seq_rpc(SEQ_START, 0);
 } else if (paused == 1) {
  play_state = PLAY_PAUSED;
  seq_rpc(SEQ_STOP, 0);
 }
}

static void set_reverb(int level)
{
 sd_param(1, 0x8010, 0x0b80, level);
 sd_param(1, 0x8010, 0x0c80, level);
 sd_param(1, 0x8010, 0x0b81, level);
 sd_param(1, 0x8010, 0x0c81, level);
}

static void register_song(void)
{
 seq_args.addr = iop_hd;
 seq_args.spu = 0x5010;
 seq_args.slot = 0;
 seq_rpc_args(SEQ_REGISTER, &seq_args);
 seq_rpc(SEQ_EFFECT, 11280);
}

/* Queue the asynchronous read of one part of the song (0 SQ, 1 HD, 2 BD). */
static void read_part(int part, int cmd, int addr, int spu)
{
 song_entry = song_base + song_file * 3;
 copy_name(seq_args.name);
 seq_args.offset = seq_offsets[song_entry + part];
 seq_args.size = seq_offsets[song_entry + part + 1] - seq_offsets[song_entry + part];
 if (addr) seq_args.addr = addr;
 if (spu) seq_args.spu = spu;
 seq_rpc_async(cmd, &seq_args);
}

/* States 1-7 of the original function (0x18b7e0). active == 0 freezes it. */
int music_update(int active)
{
 int busy;
 if (!active) return 0;
 switch (music_state) {
 case STATE_LOAD:
  if (disc_busy) break;
  if (load_now == 1) { load_song(0); break; }
  pick_song_file();
  read_part(0, SEQ_READ, iop_sq, 0);
  music_state = STATE_LOAD_HD;
  break;

 case STATE_LOAD_HD:
 case STATE_LOAD_BD:
 case STATE_REGISTER:
  busy = rpc_busy(&seq_client);
  if (busy == 0) {
   if (music_state == STATE_LOAD_HD) {
    read_part(1, SEQ_READ, iop_hd, 0);
    music_state = STATE_LOAD_BD;
   } else if (music_state == STATE_LOAD_BD) {
    read_part(2, SEQ_BD, 0, 0x5010);
    music_state = STATE_REGISTER;
   } else {
    register_song();
    set_reverb(song_params[song_file].reverb << 8);
    load_now = 0;
    play_loaded(song_paused, song_file);
    music_state = STATE_LOADED;
   }
   load_wait = 0;
  } else if (busy == -1) {
   music_state = 100; /* no case for it: the game never recovers from this */
  }
  load_wait++;
  break;

 case STATE_CONTROL:
  if (control_request == CONTROL_START) {
   play_state = PLAY_RUNNING;
   seq_rpc(SEQ_START, 0);
  } else if (control_request == CONTROL_PAUSE) {
   play_state = PLAY_PAUSED;
   seq_rpc(SEQ_STOP, 0);
  } else if (control_request == CONTROL_START_SILENT) {
   /* The caller asks for a fade-in next. */
   play_state = PLAY_RUNNING;
   seq_rpc(SEQ_VOLUME, 0);
   seq_rpc(SEQ_START, 0);
  }
  music_state = STATE_IDLE;
  break;

 case STATE_FADE:
  if (fade_type == FADE_OUT) {
   fade_left--;
   seq_rpc(SEQ_VOLUME, (int)(FADE_FULL / (float)fade_total * (float)fade_left));
  } else if (fade_type == FADE_IN) {
   fade_left--;
   seq_rpc(SEQ_VOLUME, (int)(FADE_FULL / (float)fade_total * (float)(fade_total - fade_left)));
  } else {
   break;
  }
  if (fade_left == 0) music_state = STATE_IDLE;
  break;

 case STATE_LOADED:
  music_next_request();
  break;
 }
 return 0;
}

/* Synchronous load of current_song. The original looks the loudness up through
 * song_files a second time here (song_files[song_file]); STATE_REGISTER does not. */
void load_song(int paused)
{
 pick_song_file();
 load_song_files(song_base + song_file * 3);
 register_song();
 set_reverb(song_params[song_file].reverb << 8);
 play_loaded(paused ? 1 : 0, song_files[song_file]);
 load_now = 0;
 music_state = STATE_IDLE;
}
