/* Names for the game's music variables and the functions music_control.c calls.
 * Addresses: music_control.json. */
#ifndef MUSIC_CONTROL_H
#define MUSIC_CONTROL_H

/* music_state. 200-202 load a cue bank, 300-305 run the PCM stream server. */
enum {
 STATE_IDLE = 0,
 STATE_LOAD = 1, STATE_LOAD_HD = 2, STATE_LOAD_BD = 3, STATE_REGISTER = 4,
 STATE_CONTROL = 5, STATE_FADE = 6, STATE_LOADED = 7,
 STATE_CUES = 200,
};
/* play_state. Only for the game's own questions; 1 is tested but never set here. */
enum { PLAY_NONE = 0, PLAY_RUNNING = 2, PLAY_PAUSED = 3 };
/* Only CONTROL_START_SILENT has a known caller. */
enum { CONTROL_START = 1, CONTROL_PAUSE = 2, CONTROL_START_SILENT = 3 };
enum { FADE_IN = 1, FADE_OUT = 2 };
enum { REQUEST_SONG = 3, REQUEST_NONE = 4 };

#ifndef SCENE_NOT_HEARD
#define SCENE_NOT_HEARD 61  /* 57 in Original and Best; the only difference in this layer */
#endif

struct seq_args {
 int addr;       /* 00 IOP address of the file part */
 int ee_addr;    /* 04 BD upload only */
 int ee_size;    /* 08 BD upload only */
 int spu;        /* 0c SPU2 address of the samples */
 int slot;       /* 10 0 music, 1-6 cues */
 int offset;     /* 14 position in the sound archive */
 int size;       /* 18 */
 int drive;      /* 1c */
 char name[32];  /* 20 archive name */
};
struct request { short song, paused, arg, keep, kind, bank; };
struct song_param { unsigned char reverb, volume, other[10]; };

extern int music_state, play_state;
extern int control_request, fade_type, fade_left, fade_total;
extern int song_paused, song_arg, request_kind, load_now, load_wait, disc_busy, scene;
extern unsigned char current_song, previous_song;
extern int song_file, song_entry;
extern short cue_bank, cue_file;
extern struct request queue[4];
extern struct seq_args seq_args;
extern int iop_sq, iop_hd;                /* IOP buffers for the two small parts */
extern unsigned char song_files[];        /* song number -> file number */
extern unsigned short song_base;          /* first song entry in seq_offsets */
extern int seq_offsets[];                 /* three parts per song: SQ, HD, BD */
extern struct song_param song_params[];
extern float fade_gain;                   /* 0.5 */
extern int seq_client;                    /* RPC client of the sequence server */

int seq_rpc(int cmd, int arg);
int seq_rpc_args(int cmd, struct seq_args *args);   /* same function, 64 bytes */
int seq_rpc_async(int cmd, struct seq_args *args);  /* same without waiting */
int rpc_busy(void *client);                         /* 1 busy, 0 done, -1 error */
void sd_param(int wait, int cmd, int param, int value);
void copy_name(char *name);
void load_song_files(int entry);
int flag_test(int flag);
void flag_clear(int flag);
void mark_song_heard(int song);

int music_state_get(void);
void music_state_set(int state);
void music_start(void);
void music_stop(void);
void music_request_control(int request);
void music_request_fade(int type, int frames);
int request_song(int song, int paused, int arg, int keep, int kind, int bank);
void music_next_request(void);
int music_update(int active);
void load_song(int paused);
#endif
