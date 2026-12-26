#include "sp.h"

/* 002E8EA0 */
void *queue_front(Queue *q) { return *q->head; }
