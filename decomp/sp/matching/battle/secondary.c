#include "ak.h"

/* 002EDE10 */
void reset_secondary(Secondary *s, int i) {
  s->widget.time = 0;
  s->widget.state = 0;
  s->item = &renderer.notices[i];
  {
    Notice *n = s->item;
    n->active = 0;
    n->count = 0;
  }
}

/* 002EDE50 */
void init_secondary(Secondary *s) {
  s->widget.ticks[1] = 20;
  s->widget.ticks[2] = 35;
  s->widget.ticks[3] = 5;
  s->item = 0;
  s->widget.time = 0;
  s->widget.state = 0;
}

/* 002EDE80 */
void set_small_number(Secondary *s, int n) { draw_small_number(s->item, n); }

/* 002EDE90 */
void set_alt_number(Secondary *s, int n) { draw_alt_number(s->item, n); }

/* 002EDEA0 */
void set_extra_icon(Secondary *s, int row) { extra_notice(s->item, row); }

/* 002EDEB0 */
void set_id_icon(Secondary *s, int row) { id_notice(s->item, row); }

/* 002EDEC0 */
void set_bank_icon(Secondary *s, int row) { bank_notice(s->item, row); }

/* 002EDED0 */
void set_form_icon(Secondary *s, int row) { form_notice(s->item, row); }

/* 002EDEE0 */
void set_special_icon(Secondary *s) { special_notice(s->item); }
