#!/usr/bin/env python3
"""Rerun both 2026-12-22 name rounds on records whose Japanese name is split by a row break."""
import apply_name_leftovers_20261222 as engine

first, keep = list(engine.RULES), set(engine.KEEP)
import apply_name_decisions_20261222 as decisions  # noqa: E402  (replaces engine.RULES)

one = engine.one
engine.KEEP = keep
engine.RECEIPT = engine.ROOT / "config/editorial/name-wrapped-20261222.json"
engine.RULES = first + list(engine.RULES) + [
    *one(("hk",), "ムーン・アタック", ("桑波特·月環攻擊", "珍寶·月環攻擊")),
    *one(("hk",), "ザンボ・グラップ", ("桑波特雙鐵尺", "珍寶雙鐵尺")),
]

if __name__ == "__main__":
    engine.main()
