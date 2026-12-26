#include "ak.h"

/* 00303BA0 */
int layer_busy(SceneLayer *l) {
  if (l->first.widget.state > 0 || l->second.widget.state > 0)
    return 1;
  return 0;
}
