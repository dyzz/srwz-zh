"""Translate the project's own SP wide patches to small native functions.
The captured v4 HUD walker and each revision's .S go through the same path.
Only the local instruction subset used by those patches is accepted."""

import hashlib
import importlib.util
import re
import subprocess
import tempfile
from pathlib import Path

R = Path(__file__).resolve().parents[3]


def dis(code, pc):
    with tempfile.NamedTemporaryFile() as f:
        f.write(code)
        f.flush()
        raw = subprocess.check_output(
            [
                "mipsel-linux-gnu-objdump",
                "-D",
                "-z",
                "-b",
                "binary",
                "-EL",
                "-m",
                "mips:5900",
                "-M",
                "no-aliases",
                "--adjust-vma=" + hex(pc),
                f.name,
            ],
            text=True,
        )
    result = {}
    for row in raw.splitlines()[7:]:
        if not row.strip():
            continue
        addr, word, op, args = row.split()
        result[int(addr[:-1], 16)] = op, args.replace("$", "").split(",")
    assert len(result) == len(code) // 4
    return result


def replay(v):
    s = importlib.util.spec_from_file_location(
        "patch" + str(v), R / f"decomp/battle/offline/inputs/v{v}/replay.py"
    )
    p = importlib.util.module_from_spec(s)
    s.loader.exec_module(p)
    return p


def statement(op, q):
    a, b, c = (q + ["", ""])[:3]
    if a == "zero" and op == "sll" and b == "zero":
        return ""
    if op in (
        "lq",
        "sq",
        "ld",
        "lw",
        "lwu",
        "lhu",
        "lh",
        "lbu",
        "lb",
        "lwc1",
        "swc1",
        "sw",
        "sd",
        "sh",
        "sb",
    ):
        n, r = re.fullmatch(r"(-?\d+)\((\w+)\)", b).groups()
        addr = f"u32({r}+({n}))"
        if op == "lq":
            return f"{a}=ref<u64>({addr}); hi_{a}=ref<u64>({addr}+8);"
        if op == "sq":
            return f"ref<u64>({addr})={a};ref<u64>({addr}+8)=hi_{a};"
        t = dict(
            lwc1="float",
            swc1="float",
            ld="u64",
            sd="u64",
            lw="i32",
            sw="u32",
            lwu="u32",
            lh="i16",
            sh="u16",
            lhu="u16",
            lb="int8_t",
            lbu="u8",
            sb="u8",
        )[op]
        z = f"ref<{t}>({addr})"
        return f"{a}={z};" if op[0] == "l" else f"{z}={a};"
    if op in ["movz", "movn"]:
        return f"if ({c}" + ("==" if op == "movz" else "!=") + f"0){a}={b};"
    if op in ("mult", "multu") and not c:
        return f"lo=ex(u32({a})*u32({b}));"
    if op in ("mult", "multu", "madd"):
        return f"{a}=lo=ex(u32({b})*u32({c})" + ("+lo" if op == "madd" else "") + ");"
    if op in ("slt", "slti"):
        return f"{a}=s64({b})<s64({c});"
    if op in ("sltu", "sltiu"):
        return f"{a}=u64({b})<u64({c});"
    o = {
        "addu": "+",
        "addiu": "+",
        "subu": "-",
        "sll": "<<",
        "srl": ">>",
        "sra": ">>",
        "srlv": ">>",
    }
    if op in o:
        if op == "srlv":
            c = f"({c}&31)"
        x = "i32" if op == "sra" else "u32"
        return f"{a}=ex({x}({b}){o[op]}u32({c}));"
    if op in ("dsrl32", "dsll32"):
        op = op[:-2]
        c = str(int(c, 0) + 32)
    o = dict(
        and_="&",
        andi="&",
        or_="|",
        ori="|",
        xor="^",
        xori="^",
        dsrl=">>",
        dsll="<<",
        daddiu="+",
        dsubu="-",
        **{"mul.s": "*", "div.s": "/", "add.s": "+", "sub.s": "-"},
    )
    if op in ("and", "or"):
        op += "_"
    if op in o:
        return f"{a}={b}{o[op]}{c};"
    x = {
        "neg.s": f"-{b}",
        "abs.s": f"fabsf({b})",
        "min.s": f"std::min({b},{c})",
        "max.s": f"std::max({b},{c})",
        "trunc.w.s": f"std::bit_cast<float>(i32({b}))",
        "cvt.s.w": f"float(std::bit_cast<i32>({b}))",
        "pminw": f"pair_min({b},{c})",
        "pmaxw": f"pair_max({b},{c})",
        "pabsw": f"pair_abs({b})",
        "mflo": "lo",
        "negu": f"ex(0u-u32({b}))",
        "mfc1": f"ex(std::bit_cast<u32>({b}))",
        "dli": b,
        "lui": f"ex({b}u<<16)",
    }
    if op == "mtc1":
        return f"{b}=std::bit_cast<float>(u32({a}));"
    if op in x:
        return f"{a}={x[op]};"
    raise ValueError((op, q))


def codegen(name, C, entry, override=None):
    override = override or {}
    code = []
    pending = list(entry.values())
    seen = set()

    def go(pc):
        if pc in [0x8C97DC, 0x3016D8, 0x2FB988, 0x8C8C3C, 0x2FC1A8, 0x2FF618]:
            return "return v1;"
        pending.append(pc)
        return f"goto L{pc:x};"

    for n, p in entry.items():
        code.append(f"case {n}: " + go(p))
    code.append("default:abort();}")
    while pending:
        p = pending.pop()
        if p in seen:
            continue
        seen.add(p)
        code.append(f"L{p:x}:")
        op, q = C[p]
        if p in override:
            code.append(override[p])
        if op in ("jr", "jal", "j") or op.startswith("b"):
            slot = statement(*C[p + 4])
            if op == "jr":
                code.append(slot + "return v1;")
                continue
            t = int(q[-1], 0)
            if op == "jal":
                assert t in (0x2F4C20, 0x2F4810)
                code.append(slot + go(p + 8))
                continue
            if op == "j":
                code.append(slot + go(t))
                continue
            a, b = q[:2]
            if op == "beq" and a == b:
                code.append(slot + go(t))
                continue
            cond = {
                "beq": f"{a}=={b}",
                "bne": f"{a}!={b}",
                "blez": f"s64({a})<=0",
                "bgez": f"s64({a})>=0",
                "bltz": f"s64({a})<0",
            }[op.removesuffix("l")]
            code.append(
                "if("
                + cond
                + "){"
                + slot
                + go(t)
                + "}"
                + ("" if op.endswith("l") else slot)
                + go(p + 8)
            )
        else:
            code.append(statement(op, q) + go(p + 4))
    regs = "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 t8 t9 s0 s1 s2 s3 s4 s5 s6 s7 s8 sp ra gp k0 k1 lo".split()
    setup = (
        "u64 "
        + ",".join([r + "=0,hi_" + r + "=0" for r in regs])
        + ";\nfloat "
        + ",".join("f%d=0" % i for i in range(32))
        + ";"
    )
    return (
        f"""
static u32 {name}(u32 kind,u32 p=0,u32 q=0,u32 data=0){{
{setup}
sp=spare;s2=s4=p;s5=0x68b5c0;s8=q;s0=0x7e0c0;
v1=ex(data);
if(kind==0){{ra=4;v0=p;v1=q;t9=0x519950;}}
switch(kind){{
"""
        + "\n".join(code)
        + "\n}\n"
    )


def gen(path):
    b = path.read_bytes()
    code = b[0x8C8D58:0x8C97DC]
    if (
        hashlib.sha256(code).hexdigest()
        != "911fb13a21b12a7f3e1d17bd81f6053d0d0f933cf7eaf5d71ffe984e8a342f15"
    ):
        raise ValueError("Expected a v4 SP start image")
    hud = dis(code, 0x8C8D58)
    base = replay(16)
    blob, syms = base.build()
    hud.update(dis(blob, base.ENTRY))
    over = {
        0x8C8F28: "if(mode>=16)goto L8c9900;",
        0x8C975C: "if(mode>=16)goto L8ca820;",
    }
    out = codegen(
        "hudcode",
        hud,
        {
            0: 0x8C8D58,
            1: syms["project15"],
            2: syms["panel14"],
            3: syms["pass15"],
            4: 0x8C9900,
            5: syms["signed15"],
        },
        over,
    )
    for v in (19, 20, 21):
        p = replay(v)
        blob, labels = p.build()
        entry = {
            idx: labels[k]
            for idx, k in enumerate(["entry", "portrait", "row", "tile20"], 1)
            if k in labels
        }
        out += codegen("effect" + str(v), dis(blob, p.ENTRY), entry)
    Path("wide.inc").write_text(out)


if __name__ == "__main__":
    gen(Path("start2/init.mem"))
