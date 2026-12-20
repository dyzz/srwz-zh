#ifndef SRWZ_WIDGETS_H
#define SRWZ_WIDGETS_H
extern "C" {
#include "sp.h"
}
// Only the slots observed through indirect calls are named. Virtual entries
// without definitions bind through the original, externally linked vtables.
class Object {
public:
  virtual void slot0();
  virtual void slot1();
  virtual int music_keys(u16, u16);
  virtual int tick(void *);
};
class Action : public Object {
public:
  u8 state;
  s16 page, b, c;
  s8 pos, d;
  Action() {
    state = 0;
    page = 0;
    b = 0;
    c = 0;
    pos = 0;
    d = 0;
  }
  virtual void slot0();
};
class List : public Action {
public:
  s16 e;
  s8 count, f;
  s16 g, h, i;
  u8 j, k, l, m;
  List() {
    e = 0;
    count = 0;
    f = 0;
    g = 0;
    h = 0;
    i = 0;
    j = 0;
    k = 0;
    l = 0;
    m = 0;
  }
  virtual void slot0();
};
class ModePanel : public Object {
public:
  u8 ext[52];
  virtual int tick(void *);
};
class WeaponPanel : public List {
public:
  u8 unknown[10];
  u8 help;
  u8 rest[1177];
  s16 order[21], slots[21];
  virtual void slot0();
};
class PilotPanel : public List {
public:
  u8 body[0x17468 - 32];
  virtual void slot0();
};
struct UnitLine {
  u8 unknown[88];
  s8 pos;
};
class UnitBase : public List {
public:
  virtual void slot0();
  // The selected-row accessor occupies byte offset 192 of the vtable.
  virtual void slot4();
  virtual void slot5();
  virtual void slot6();
  virtual void slot7();
  virtual void slot8();
  virtual void slot9();
  virtual void slot10();
  virtual void slot11();
  virtual void slot12();
  virtual void slot13();
  virtual void slot14();
  virtual void slot15();
  virtual void slot16();
  virtual void slot17();
  virtual void slot18();
  virtual void slot19();
  virtual void slot20();
  virtual void slot21();
  virtual void slot22();
  virtual void slot23();
  virtual void slot24();
  virtual void slot25();
  virtual void slot26();
  virtual void slot27();
  virtual void slot28();
  virtual void slot29();
  virtual void slot30();
  virtual void slot31();
  virtual void slot32();
  virtual void slot33();
  virtual void slot34();
  virtual void slot35();
  virtual void slot36();
  virtual void slot37();
  virtual void slot38();
  virtual void slot39();
  virtual void slot40();
  virtual void slot41();
  virtual void slot42();
  virtual void slot43();
  virtual void slot44();
  virtual void slot45();
  virtual UnitLine *active();
};
class UnitPanel : public UnitBase {
public:
  u8 info[0xec5c - 32];
  s8 side;
  u8 reserved[0xed2c - 0xec5d];
  s16 group;
  u8 gap[6], entries[0xf034 - 0xed34];
  virtual int tick(void *);
};
class VariantPanel : public UnitBase {
public:
  u8 ext[808 - 32];
  virtual void slot0();
};
#endif
