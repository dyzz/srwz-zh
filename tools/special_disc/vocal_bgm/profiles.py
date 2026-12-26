"""Executable-specific addresses; audio container IDs are shared by Z and SP."""
PROFILES={
 'sp':dict(executable='SLPS_259.20',hooks=[(0x18b1f0,[0x27bdfff0,0x34048090],'hook_stop'),(0x18b7e0,[0x27bdffe0,0xffbf0010],'hook_update'),(0x18b270,[0x27bdff40,0x3c020047],'hook_load'),(0x18c8a0,[0x27bdffe0,0x30828000],'hook_native')]),
 'best':dict(executable='SLPS_732.70',hooks=[(0x189920,[0x27bdfff0,0x34048090],'hook_stop'),(0x189f10,[0x27bdffe0,0xffbf0010],'hook_update'),(0x1899a0,[0x27bdff40,0x3c020041],'hook_load'),(0x18afb0,[0x27bdffe0,0x30828000],'hook_native')]),
 'z':dict(executable='SLPS_258.87',hooks=[(0x189580,[0x27bdfff0,0x34048090],'hook_stop'),(0x189b70,[0x27bdffe0,0xffbf0010],'hook_update'),(0x189600,[0x27bdff40,0x3c020041],'hook_load'),(0x18ac10,[0x27bdffe0,0x30828000],'hook_native')]),
}
Z_PLAYER_RELOCATIONS={0x18c8a0:0x18ac10,0x5dbb98:0x5585d8,0x4ed188:0x46df08,0x11f0b0:0x11f130,0x11eed0:0x11ef50,0x11b260:0x11b2e0,0x11df08:0x11df88,0x11b380:0x11b400,0x123510:0x123590,0x123590:0x123610,0x123b30:0x123bb0}
Z_HOOK_RELOCATIONS={0x18b7e8:0x189b78,0x18b278:0x189608,0x18b7b0:0x189b40,0x18b1f8:0x189588,0x18c8a8:0x18ac18}
BEST_PLAYER_RELOCATIONS={**Z_PLAYER_RELOCATIONS,0x18c8a0:0x18afb0,0x5dbb98:0x558dd8,0x4ed188:0x46e708}
BEST_HOOK_RELOCATIONS={k:v+0x3a0 for k,v in Z_HOOK_RELOCATIONS.items()}
def player_source(text,game='z'):
 # Replace in one pass: e.g. SP free address equals Z alloc address.
 import re
 return re.sub(r'0x[0-9a-f]+',lambda m:hex((BEST_PLAYER_RELOCATIONS if game=='best' else Z_PLAYER_RELOCATIONS).get(int(m[0],16),int(m[0],16))),text)
def hook_source(text,game='z'):
 import re
 text=re.sub(r'0x[0-9a-f]+',lambda m:hex((BEST_HOOK_RELOCATIONS if game=='best' else Z_HOOK_RELOCATIONS).get(int(m[0],16),int(m[0],16))),text)
 return text.replace('lui $2,0x47','lui $2,0x41')

# Exact earlier browser players. Migration accepts only these payloads and
# verifies every installed hook (at that version's addresses) before replacing
# the reserved ELF segment. v1: first browser player (2026-11-05).
# v2: asynchronous loader (2026-11-06); its AutoDMA blocked native core-1
# sound-effect uploads, so v2 images must be upgraded to the current player.
LEGACY_HOOKS=dict(hook_stop=0x8ce8f0,hook_update=0x8ce5e0,hook_load=0x8ce6e0,hook_native=0x8ce9f0)
V2_HOOKS=dict(hook_stop=0x8cea50,hook_update=0x8ce740,hook_load=0x8ce840,hook_native=0x8ceb50)
# v3: yields SPU2 core 1 (2026-11-11); its disc reads still made the game's own
# sound-effect bank reads fail during battle loading, so v3 images must be upgraded too.
# v4 (2026-11-11, disc-read arbitration) kept the v3 hook addresses; it still chopped the
# music at every sound-effect bank upload, so v4 images are upgraded as well.
V3_HOOKS=dict(hook_stop=0x8cef00,hook_update=0x8cebf0,hook_load=0x8cecf0,hook_native=0x8cf000)
# v5 (2026-11-13) moved the stream to the other core during sound-effect uploads; it
# still held the whole song in EE memory (5 MiB reserve), which starved the native
# heap in the Special Disc event gallery, so v5 images are upgraded to v6 as well.
V5_HOOKS=dict(hook_stop=0x8cef20,hook_update=0x8cec10,hook_load=0x8ced10,hook_native=0x8cf020)
# v6 (2026-11-16) ignored the game's fades and restarted the song on a fade-in
# or resume. It already has the small reserve. SP widescreen discs carry it at another base.
V6_HOOKS=dict(hook_stop=0x8cece0,hook_update=0x8ce9d0,hook_load=0x8cead0,hook_native=0x8cede0)
V6_WIDE_HOOKS={k:v+0x20000 for k,v in V6_HOOKS.items()}
LEGACY_PLAYERS={
 'sp':[dict(version=1,sha256='c4aee88978fb199fcc7449cb6ed0a7fc49fab31e900058627ce82b7e06badc2a',size=139460,hooks=LEGACY_HOOKS),
       dict(version=2,sha256='74c00c73c7fc253ce51311b362e160385a6a66732b1a0fad519676ded287f197',size=139780,hooks=V2_HOOKS),
  dict(version=3,sha256='945fed6763ed71d7eeca577b8ef2f4ac7f5b858083164312f3372eb9f6e408f7',size=142916,hooks=V3_HOOKS),  # first v3 build, 2026-11-11 21:52
  dict(version=3,sha256='4d5361fe807f80b52b50611c2ddb990129b6417ef5f5524258f63901a0c86751',size=143300,hooks=V3_HOOKS),
  dict(version=4,sha256='0cfb243310e3da20b8cc08f5ed7b7fc1165c1227e0ab693e05e6cae3dd6b7d53',size=144004,hooks=V3_HOOKS),
  dict(version=5,sha256='587d4c51bce619988e84e39078d014de0c28cbba48f6307de973c8a32df21dd7',size=146756,hooks=V5_HOOKS),
  dict(version=6,sha256='64dc4e0499b69d6a92b36dc480f70a8000e3aceaabea61553f905cc097d6c59e',size=146180,hooks=V6_HOOKS,reserve_end=0xa00000),
  dict(version=6,sha256='d9f0fca47ae5d351de1ec8d103bbd05eaef3033e47de3c794bfce2c378bb9140',size=146180,hooks=V6_WIDE_HOOKS,reserve_end=0xa20000)],
 'z':[dict(version=1,sha256='d93ea0ffb10fa9fb3ee1df83a5bab4a87022094271b6173f55f3286d4d331278',size=139460,hooks=LEGACY_HOOKS),
      dict(version=2,sha256='b9005930bee1360ae82d8713b979cf228c86ff3db79b30e4ec6721e2b282c7ca',size=139780,hooks=V2_HOOKS),
  dict(version=3,sha256='91abb7c79112e35b33bf6987202ebd5f3168f13c2df2e5b9389822cb28062fe2',size=142916,hooks=V3_HOOKS),  # first v3 build, 2026-11-11 21:52
  dict(version=3,sha256='b68e52ab62ba237590d7e63e372bb7f9ae0156534d8c67551db47d106b03520c',size=143300,hooks=V3_HOOKS),
  dict(version=4,sha256='e671687b24924787b22def145120d451ea9e5892ef3eebd669d523f679d65860',size=144004,hooks=V3_HOOKS),
  dict(version=5,sha256='9253029f85ec28ed6da15feb6d058de3478164169a05c474e1e31cc042f043ec',size=146756,hooks=V5_HOOKS),
  dict(version=6,sha256='829deeeaf381b53f37eef7be84d645b7414132445c9c45007cf5ba44188c1d4c',size=146180,hooks=V6_HOOKS,reserve_end=0xa00000)],
 'best':[dict(version=1,sha256='154fe43be30e191437e75d734cadff41680c3d1b0af8921c51331dfae8990ea9',size=139460,hooks=LEGACY_HOOKS),
         dict(version=2,sha256='c9458404c9f1f891f5fb5b04c8d35b42fe62ece0a8c5ecd0b6a5501ad8e3ba08',size=139780,hooks=V2_HOOKS),
  dict(version=3,sha256='cd05effe9e6df6ab8a5e96bcbe1ffe2e2b2078bfdd627dcd3f3426fab9332c0b',size=142916,hooks=V3_HOOKS),  # first v3 build, 2026-11-11 21:52
  dict(version=3,sha256='a2e23dc89fa75e02fa0b5715e10f8a490e1cbc8922796bf8a49c54d84ad58f84',size=143300,hooks=V3_HOOKS),
  dict(version=4,sha256='b385242a4e1166ea27669293b2b2e53b5e55ee3888ea814a0dd440850bce482e',size=144004,hooks=V3_HOOKS),
  dict(version=5,sha256='8f1b1a83fe3a25b71c727e2aaaafc3de5e4e3bd5fa5083d21b315c4ac4297bff',size=146756,hooks=V5_HOOKS),
  dict(version=6,sha256='d832bdd63523ce0c4c66dab2084e297d8594a5a857adb8dd945bf349a5768b41',size=146180,hooks=V6_HOOKS,reserve_end=0xa00000)],
}
