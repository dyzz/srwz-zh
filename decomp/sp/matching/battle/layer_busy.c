#include "ak.h"

/* 00303BA0 */
int layer_busy(SceneLayer *l) {
  if (l->first > 0 || l->second > 0)
    return 1;
  return 0;
}
