/* Written by docs/battle-wide-re1/write_wide_shots.py from shots.txt. */

/* Pictures whose face or machine ends at a 4:3 border, and FIGURE_FADES_* of
 * each. */
#define FIGURES 96
static const u32 figure_keys[FIGURES] = {
    0x01dfd831, 0x0590e11a, 0x077602d7, 0x11e18bb2, 0x158b59d3, 0x1712df4e,
    0x1b002e20, 0x1b00fbe1, 0x1bafcd21, 0x1d16a8ee, 0x2176754b, 0x24ff8956,
    0x25ada7cd, 0x2880c622, 0x28d38e25, 0x2ccb6301, 0x2f127f4c, 0x30491754,
    0x356ef95b, 0x3593994e, 0x35e88ec2, 0x37be6707, 0x394c1154, 0x3ac6e33b,
    0x3b3bb423, 0x3dd90e28, 0x3e8a1385, 0x40eb8b6f, 0x43765cc5, 0x442ec6a3,
    0x444bb87e, 0x45426289, 0x46a11edf, 0x495a9ec5, 0x4c2527bf, 0x4cebd77f,
    0x4fce0d38, 0x55241855, 0x5ed3123c, 0x6028caf8, 0x606ca510, 0x60ff0013,
    0x6853eb34, 0x728b6970, 0x73fb737d, 0x760f0373, 0x784e03f6, 0x7cfdbd4b,
    0x7f5a2dae, 0x80ab5fb4, 0x82684872, 0x8278917b, 0x8a193add, 0x9aa4d834,
    0x9bc3e3aa, 0x9e147f0e, 0x9f0615bd, 0xa0f1fbdc, 0xa68c8d88, 0xa8b67fe3,
    0xa989b805, 0xaa8a306f, 0xaaf854d8, 0xab37c45e, 0xabc21a9e, 0xaea421fe,
    0xb055d25b, 0xb8540073, 0xb9fea53b, 0xbb63f637, 0xbc5a0919, 0xbe85f783,
    0xc2c0c483, 0xc6c2be1d, 0xc8039fc4, 0xcabfd85b, 0xcc1e59ae, 0xd1092319,
    0xd179bce5, 0xd25f4ec8, 0xd48b0af4, 0xd60cb6d8, 0xd753ee55, 0xda5da490,
    0xdc083cc6, 0xe111b39f, 0xe92936d4, 0xea1bc995, 0xec4ba87b, 0xf2780cfe,
    0xf55c13e3, 0xf8aa4153, 0xfa4c5579, 0xfc714510, 0xfd84a10f, 0xff74f35b};
static const u8 figure_fades[FIGURES] = {
    0, 0, 0, 0, 0, 0, 0, 0, 2, 3, 1, 0, 0, 0, 0, 3, 0, 2, 0, 0, 0, 0, 0, 0,
    1, 0, 0, 0, 0, 0, 1, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 3, 2, 0, 0,
    0, 0, 1, 2, 0, 0, 0, 0, 0, 1, 0, 3, 0, 0, 2, 0, 0, 0, 1, 2, 2, 0, 0, 0,
    0, 0, 0, 1, 0, 0, 0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 2, 0, 0, 0};

/* Pictures whose eyes or mouth say which rows an enlarged shot shows: the
 * highest and lowest row to keep, in fours of the picture's rows; or
 * FOCUS_FIXED + 60 (zoom - 1) and the shot's first row in halves. At no
 * enlargement: 0 to move this picture right, 1 to stretch the backdrops. */
#define FOCUSES 30
static const u32 focus_keys[FOCUSES] = {
    0x19615557, 0x1b002e20, 0x2050ce58, 0x21a3a978, 0x2880c622, 0x2f127f4c,
    0x3f86385f, 0x444bb87e, 0x4fa5a869, 0x4fce0d38, 0x72506105, 0x7c8c5f0f,
    0x7cfdbd4b, 0x828aba22, 0x9324e8e0, 0xade0b32a, 0xaea421fe, 0xbaf73cb5,
    0xc2c0c483, 0xc2d3c727, 0xc3c7ab56, 0xc8039fc4, 0xc9b2dfdf, 0xd5d98f7b,
    0xdb537bb5, 0xe05390eb, 0xe111b39f, 0xecdef849, 0xf2914540, 0xff74f35b};
#define FOCUS_FIXED -128
static const s8 focus_rows[FOCUSES][2] = {
    {-108, 68}, {-128, 1}, {-108, 28}, {23, 47}, {-108, 92}, {-108, 92},
    {-108, 0}, {-128, 0}, {-108, 92}, {-108, 64}, {127, 30}, {-125, 17},
    {-116, 39}, {127, 45}, {-108, 90}, {14, 52}, {-108, 84}, {127, 38},
    {17, 50}, {-108, 64}, {18, 50}, {-108, 92}, {13, 34}, {127, 62},
    {127, 45}, {-108, 68}, {-108, 88}, {-108, 60}, {-108, 88}, {14, 62}};
