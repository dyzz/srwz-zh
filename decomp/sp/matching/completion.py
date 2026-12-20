"""Function-level coverage for the battle links and their direct shared callees."""

from pathlib import Path

import choice_build as cb
import match
from record import digest
from service_inventory import P, F

INVENTORY = "3991bc1c9ba54d2bf4d589e4f953ee7d1e410006477cbc57c5372292bf5db051"
STATES = ("match", "equivalent", "pending")


def index(rows):
    """Symbols can change between builds. Edition + entry PC is the identity."""
    mapped = {}
    for r in rows:
        key = (r["edition"], int(r["address"], 0))
        if key[0] not in cb.ED or key in mapped:
            raise ValueError("invalid or duplicate function " + str(key))
        mapped[key] = r
    return mapped


def reviewed(r):
    """A reviewed equivalence requires both the implementation and its evidence."""
    result = dict(status="equivalent")
    root = match.HERE.parent.parent.resolve()
    for k in ("src", "proof"):
        path = (P / r[k]).resolve()
        if (
            not path.is_relative_to(root)
            or not path.is_file()
            or not path.stat().st_size
            or digest(path.read_bytes()) != r[k + "_sha256"]
        ):
            raise ValueError("unverified equivalence " + k)
        result[k] = "../" + path.relative_to(root).as_posix()
    if result["src"] == result["proof"] or Path(result["src"]).suffix not in (
        ".c",
        ".cpp",
    ):
        raise ValueError("missing equivalence evidence")
    return result


def classify(r, exact, equiv):
    if exact:
        if (
            exact["original_sha256"] != r["original_sha256"]
            or exact["compiled_sha256"] != r["original_sha256"]
            or exact["size"] != exact["compiled"]
            or exact["size"] != r["size"]
            or exact["status"] != "MATCH"
            or exact["first_difference"] != "-"
        ):
            raise ValueError("conflicting match for " + r["symbol"])
        return dict(status="match", src=exact["src"], alias=exact["symbol"])
    if equiv:
        if equiv["original_sha256"] != r["original_sha256"]:
            raise ValueError("wrong original for equivalence")
        return reviewed(equiv)
    return dict(status="pending")


def annotate(services, inventory, exact, equiv):
    raw = index(inventory)
    mapped = index(services)
    if mapped.keys() != raw.keys():
        raise ValueError("shared coverage boundary")
    if not equiv.keys() <= raw.keys():
        raise ValueError("unknown equivalence record")
    for key, dep in mapped.items():
        r = raw[key]
        if r["symbol"] != dep["symbol"] or int(r["exits"]) < 1:
            raise ValueError("service identity changed")
        dep.update(size=int(r["size"]), **classify(r, exact.get(key), equiv.get(key)))


def counts(rows):
    by_state = {k: [0, 0] for k in STATES}
    for r in rows:
        status = r["status"]
        if status not in STATES:
            raise ValueError("unknown progress status")
        value = by_state[status]
        value[0] += 1
        value[1] += int(r["size"])
    return dict(total=[sum(s) for s in zip(*by_state.values())], **by_state)


def coverage(key, build, services, layout):
    if build["mw"]["result"] != "MATCH":
        raise ValueError("unverified battle link")
    main = [dict(r, status="match") for r in layout]
    shared = [r for r in services if r["edition"] == key]
    combined = main + shared
    previous = 0
    for r in sorted(combined, key=lambda r: int(r["address"], 0)):
        pc, size = int(r["address"], 0), int(r["size"])
        if size < 8 or pc % 4 or size % 4 or pc < previous:
            raise ValueError("invalid or overlapping function: " + r["symbol"])
        previous = pc + size
    result = dict(main=counts(main), shared=counts(shared), all=counts(combined))
    if (
        result["main"]["total"] != [build["mw"]["functions"], build["body"]]
        or len(shared) != build["external"]
        or len({r["symbol"] for r in combined}) != len(combined)
    ):
        raise ValueError("inconsistent battle denominator")
    return result


def report(setup, sp_code, functions):
    """The SP baseline has been validated by progress.inventory and source_hash."""
    match.checked((P / F).read_bytes(), INVENTORY, F)
    by_pc = {f["pc"]: f for f in functions}
    earlier = [dict(r, edition="sp", src=by_pc[r["address"]]["src"]) for r in sp_code]
    services = setup["services"]
    annotate(
        services,
        match.rows(P / F),
        index(earlier),
        index(match.rows(P / "equivalent.tsv")),
    )
    return {
        k: coverage(k, setup["versions"][k], services, cb.settings(k)[0]) for k in cb.ED
    }
