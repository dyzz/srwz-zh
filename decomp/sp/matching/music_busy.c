#include "menu.h"
extern int music_status;

/* 0018B110 */
int music_busy(void) { return music_status; }
