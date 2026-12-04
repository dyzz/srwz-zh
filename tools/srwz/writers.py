"""Fail-closed text and compressed-archive writers for SRWZ resources."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .codec import decode_production as decode, encode
from .iso_layout import ExecutableOffsetSpec
from .menu import MenuParseResult
from .stage import (
    STAGE_BASE_ADDRESS,
    StageParseResult,
    parse_stage,
    parse_stage_system_dialogues,
)
from .summary import parse_summary, validate_scroll_placeholders
from .text import PreparedTextEncoder, TextTable, decode_text, encode_text
from .writeback import (
    AllocationPool,
    PatchOperation,
    PatchPlan,
    WritebackError,
    fit_fixed_allocation,
    rebuild_aligned_archive,
    sha256_bytes,
)


STAGE_KEYWORD_CODES = {"《": 0x8173, "》": 0x8174}
STAGE_RUNTIME_NAME_PLACEHOLDER = ":"
STAGE_RUNTIME_NAME_PLACEHOLDER_CODE = 0x3A


def _stage_keyword_span_count(text: str, *, label: str) -> int:
    """Count balanced STAGE glossary-link spans in decoded source notation."""

    opened_at = None
    count = 0
    for index, character in enumerate(text):
        if character == "《":
            if opened_at is not None:
                raise WritebackError(
                    f"{label} has nested STAGE keyword markers at character {index}"
                )
            opened_at = index
        elif character == "》":
            if opened_at is None:
                raise WritebackError(
                    f"{label} has an unmatched STAGE keyword end at character {index}"
                )
            if index == opened_at + 1:
                raise WritebackError(f"{label} has an empty STAGE keyword span")
            opened_at = None
            count += 1
    if opened_at is not None:
        raise WritebackError(
            f"{label} has an unmatched STAGE keyword start at character {opened_at}"
        )
    return count


def _stage_message_variant(
    table: TextTable,
    *,
    entry_id: str,
    source_text: str,
    replacement: str,
) -> tuple[bool, bool]:
    """Validate STAGE-only tokens and select the required encoder variant."""

    runtime_name_placeholder = (
        "/condition/" in entry_id
        and STAGE_RUNTIME_NAME_PLACEHOLDER in source_text
    )
    if runtime_name_placeholder:
        source_placeholder_count = source_text.count(
            STAGE_RUNTIME_NAME_PLACEHOLDER
        )
        replacement_placeholder_count = replacement.count(
            STAGE_RUNTIME_NAME_PLACEHOLDER
        )
        if replacement_placeholder_count != source_placeholder_count:
            raise WritebackError(
                f"{entry_id} runtime-name placeholder count mismatch: "
                f"source={source_placeholder_count}, "
                f"replacement={replacement_placeholder_count}"
            )

    source_keyword_count = _stage_keyword_span_count(
        source_text,
        label=f"{entry_id} source text",
    )
    if source_keyword_count == 0:
        return runtime_name_placeholder, False

    replacement_keyword_count = _stage_keyword_span_count(
        replacement,
        label=f"{entry_id} replacement",
    )
    if replacement_keyword_count != source_keyword_count:
        raise WritebackError(
            f"{entry_id} STAGE keyword marker count mismatch: "
            f"source={source_keyword_count}, "
            f"replacement={replacement_keyword_count}"
        )
    for character, code in STAGE_KEYWORD_CODES.items():
        if table.characters.get(code) != character:
            raise WritebackError(
                f"{entry_id} source table does not map STAGE keyword code "
                f"0x{code:04X} to {character!r}"
            )
    return runtime_name_placeholder, True


@dataclass(frozen=True)
class PreparedStageMessageEncoders:
    """Reusable validated encoders for the four STAGE token variants."""

    table: TextTable
    overrides: Mapping[str, int] | None = field(
        default=None,
        repr=False,
        compare=False,
    )
    standard: PreparedTextEncoder = field(init=False, repr=False)
    runtime_name: PreparedTextEncoder = field(init=False, repr=False)
    keyword: PreparedTextEncoder = field(init=False, repr=False)
    runtime_name_keyword: PreparedTextEncoder = field(init=False, repr=False)

    def __post_init__(self) -> None:
        standard = PreparedTextEncoder(self.table, self.overrides)

        def derived(extra: Mapping[str, int]) -> PreparedTextEncoder:
            combined = dict(standard.overrides)
            combined.update(extra)
            return PreparedTextEncoder(self.table, combined)

        object.__setattr__(self, "standard", standard)
        object.__setattr__(
            self,
            "runtime_name",
            derived(
                {
                    STAGE_RUNTIME_NAME_PLACEHOLDER: (
                        STAGE_RUNTIME_NAME_PLACEHOLDER_CODE
                    )
                }
            ),
        )
        object.__setattr__(self, "keyword", derived(STAGE_KEYWORD_CODES))
        object.__setattr__(
            self,
            "runtime_name_keyword",
            derived(
                {
                    **STAGE_KEYWORD_CODES,
                    STAGE_RUNTIME_NAME_PLACEHOLDER: (
                        STAGE_RUNTIME_NAME_PLACEHOLDER_CODE
                    ),
                }
            ),
        )

    def encode(
        self,
        *,
        entry_id: str,
        source_text: str,
        replacement: str,
        terminate: bool = False,
    ) -> bytes:
        runtime_name_placeholder, keyword = _stage_message_variant(
            self.table,
            entry_id=entry_id,
            source_text=source_text,
            replacement=replacement,
        )
        if runtime_name_placeholder and keyword:
            encoder = self.runtime_name_keyword
        elif runtime_name_placeholder:
            encoder = self.runtime_name
        elif keyword:
            encoder = self.keyword
        else:
            encoder = self.standard
        return encoder.encode(replacement, terminate=terminate)


def stage_display_text(entry_id: str, replacement: str) -> str:
    # Keep the approved note in the corpus. On the two-byte STAGE surface
    # render its ASCII brackets with the localized parenthesis glyphs.
    if entry_id == "story/016/dialogue/02.01/0042":
        replacement = replacement.replace("(日本棒球梗，都是队伍名)", "（日本棒球梗，都是队伍名）")
    return replacement


def encode_stage_message(
    table: TextTable,
    overrides: Mapping[str, int] | None,
    *,
    entry_id: str,
    source_text: str,
    replacement: str,
    terminate: bool = False,
    prepared_encoders: PreparedStageMessageEncoders | None = None,
) -> bytes:
    """Encode one STAGE message while preserving source glossary links.

    In STAGE dialogue, source codes 0x8173/0x8174 are semantic keyword-link
    delimiters.  They decode as ``《``/``》`` but are not ordinary visible book
    title brackets.  Localized font overrides may assign those Unicode
    characters to unrelated drawable slots, so keyword-bearing source records
    must force the original codes back into the translated message.
    """

    replacement = stage_display_text(entry_id, replacement)

    if prepared_encoders is not None:
        return prepared_encoders.encode(
            entry_id=entry_id,
            source_text=source_text,
            replacement=replacement,
            terminate=terminate,
        )

    runtime_name_placeholder, keyword = _stage_message_variant(
        table,
        entry_id=entry_id,
        source_text=source_text,
        replacement=replacement,
    )
    message_overrides = dict(overrides or {})
    if runtime_name_placeholder:
        # A raw ASCII colon is a runtime pilot-name substitution token in
        # STAGE condition strings.  The release-wide visible-ASCII mapping
        # normally projects ':' to a two-byte glyph, which looks similar but
        # disables the substitution.  Preserve 0x3A only on this surface.
        message_overrides[STAGE_RUNTIME_NAME_PLACEHOLDER] = (
            STAGE_RUNTIME_NAME_PLACEHOLDER_CODE
        )

    if not keyword:
        return PreparedTextEncoder(table, message_overrides).encode(
            replacement,
            terminate=terminate,
        )
    keyword_overrides = dict(message_overrides)
    keyword_overrides.update(STAGE_KEYWORD_CODES)
    return PreparedTextEncoder(table, keyword_overrides).encode(
        replacement,
        terminate=terminate,
    )


def _table_with_overrides(
    table: TextTable,
    overrides: Mapping[str, int] | None,
) -> TextTable:
    if not overrides:
        return table
    return TextTable(
        characters={
            **table.characters,
            **{encoded: character for character, encoded in overrides.items()},
        },
        tags=table.tags,
    )


@dataclass(frozen=True)
class CodecArchiveRebuild:
    data: bytes
    offsets: tuple
    encoded_sizes: tuple
    padding_sizes: tuple
    decoded_sha256: tuple
    strategy: str

    @property
    def chunk_count(self) -> int:
        return len(self.encoded_sizes)

    def to_metadata(self) -> dict:
        return {
            "strategy": self.strategy,
            "chunk_count": self.chunk_count,
            "archive_size": len(self.data),
            "archive_sha256": sha256_bytes(self.data),
            "offset_count": len(self.offsets),
            "offsets_aligned_16": all(offset % 16 == 0 for offset in self.offsets),
            "encoded_size": sum(self.encoded_sizes),
            "padding_size": sum(self.padding_sizes),
            "decoded_sha256": list(self.decoded_sha256),
        }


@dataclass(frozen=True)
class StageArenaWrite:
    data: bytes
    entry_id: str
    source_text_offset: int
    pointer_offset: int
    arena_offset: int
    arena_padding_size: int
    arena_tail_padding_size: int
    payload_size: int
    source_message_size: int
    source_decoded_size: int
    used_source_tail: bool
    used_source_allocation: bool

    @property
    def decoded_growth(self) -> int:
        return len(self.data) - self.source_decoded_size

    def to_metadata(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "source_text_offset": self.source_text_offset,
            "pointer_offset": self.pointer_offset,
            "arena_offset": self.arena_offset,
            "arena_padding_size": self.arena_padding_size,
            "arena_tail_padding_size": self.arena_tail_padding_size,
            "payload_size": self.payload_size,
            "source_message_size": self.source_message_size,
            "source_decoded_size": self.source_decoded_size,
            "output_decoded_size": len(self.data),
            "decoded_growth": self.decoded_growth,
            "pointer_address": STAGE_BASE_ADDRESS + self.arena_offset,
            "used_source_tail": self.used_source_tail,
            "used_source_allocation": self.used_source_allocation,
        }


@dataclass(frozen=True)
class StageBatchAllocation:
    entry_id: str
    pointer_offset: int
    source_text_offset: int
    arena_offset: int
    payload_size: int

    def to_metadata(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "pointer_offset": self.pointer_offset,
            "source_text_offset": self.source_text_offset,
            "arena_offset": self.arena_offset,
            "payload_size": self.payload_size,
        }


@dataclass(frozen=True)
class StageExactAddressContract:
    """Typed ownership for a word equal to one parsed STAGE text address."""

    pointer_offset: int
    target_offset: int
    owner: str
    action: str

    def to_metadata(self) -> dict:
        return {
            "pointer_offset": self.pointer_offset,
            "target_offset": self.target_offset,
            "owner": self.owner,
            "action": self.action,
        }


@dataclass(frozen=True)
class StageBatchWrite:
    data: bytes
    stage_index: int
    source_size: int
    alignment: int
    allocations: tuple[StageBatchAllocation, ...]
    mode: str = "appended_arena"
    owned_regions: tuple[tuple[int, int], ...] = ()
    unique_payload_count: int = 0
    source_dialogue_count: int = 0
    exact_address_contracts: tuple[StageExactAddressContract, ...] = ()

    @property
    def decoded_growth(self) -> int:
        return len(self.data) - self.source_size

    def to_metadata(self) -> dict:
        return {
            "stage_index": self.stage_index,
            "source_size": self.source_size,
            "output_size": len(self.data),
            "decoded_growth": self.decoded_growth,
            "alignment": self.alignment,
            "mode": self.mode,
            "owned_regions": [
                {
                    "start": start,
                    "end": end,
                    "size": end - start,
                }
                for start, end in self.owned_regions
            ],
            "owned_capacity": sum(end - start for start, end in self.owned_regions),
            "unique_payload_count": self.unique_payload_count,
            "exact_address_contracts": [
                contract.to_metadata()
                for contract in self.exact_address_contracts
            ],
            "exact_address_contract_count": len(self.exact_address_contracts),
            "allocation_count": len(self.allocations),
            "allocations": [
                allocation.to_metadata() for allocation in self.allocations
            ],
        }


@dataclass(frozen=True)
class TextPoolAllocation:
    entry_id: str
    pool_offset: int
    pointer_address: int
    payload_size: int
    direct_pointer_offsets: tuple
    embedded_hi_offsets: tuple
    embedded_lo_offsets: tuple

    def to_metadata(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "pool_offset": self.pool_offset,
            "pointer_address": self.pointer_address,
            "payload_size": self.payload_size,
            "direct_pointer_offsets": list(self.direct_pointer_offsets),
            "embedded_hi_offsets": list(self.embedded_hi_offsets),
            "embedded_lo_offsets": list(self.embedded_lo_offsets),
        }


@dataclass(frozen=True)
class FixedMenuTargetWrite:
    entry_ids: tuple[str, ...]
    target_offset: int
    capacity: int
    payload_size: int

    def to_metadata(self) -> dict:
        return {
            "entry_ids": list(self.entry_ids),
            "target_offset": self.target_offset,
            "capacity": self.capacity,
            "payload_size": self.payload_size,
        }


@dataclass(frozen=True)
class FixedMenuWrite:
    data: bytes
    source_size: int
    source_sha256: str
    entry_count: int
    targets: tuple[FixedMenuTargetWrite, ...]
    patch_plan: PatchPlan

    def to_metadata(self) -> dict:
        return {
            "source_size": self.source_size,
            "output_size": len(self.data),
            "source_sha256": self.source_sha256,
            "output_sha256": sha256_bytes(self.data),
            "entry_count": self.entry_count,
            "target_count": len(self.targets),
            "payload_size": sum(target.payload_size for target in self.targets),
            "owned_capacity": sum(target.capacity for target in self.targets),
            "targets": [target.to_metadata() for target in self.targets],
            "patch_plan": self.patch_plan.to_metadata(),
        }


@dataclass(frozen=True)
class TextPoolWrite:
    data: bytes
    source_size: int
    source_sha256: str
    pool_start: int
    pool_end: int
    pool_used: int
    alignment: int
    allocations: tuple
    patch_plan: PatchPlan

    def to_metadata(self) -> dict:
        return {
            "source_size": self.source_size,
            "source_sha256": self.source_sha256,
            "output_size": len(self.data),
            "output_sha256": sha256_bytes(self.data),
            "pool_start": self.pool_start,
            "pool_end": self.pool_end,
            "pool_capacity": self.pool_end - self.pool_start,
            "pool_used": self.pool_used,
            "alignment": self.alignment,
            "allocation_count": len(self.allocations),
            "allocations": [
                allocation.to_metadata() for allocation in self.allocations
            ],
            "patch_plan": self.patch_plan.to_metadata(),
        }


def _split_mips_address(address: int) -> tuple:
    if not 0 <= address <= 0xFFFFFFFF:
        raise WritebackError("text pool pointer exceeds 32 bits")
    return ((address + 0x8000) >> 16) & 0xFFFF, address & 0xFFFF


def replace_menu_texts_in_place(
    data: bytes,
    parsed: MenuParseResult,
    table: TextTable,
    *,
    replacements: Mapping[str, str],
    overrides: Mapping[str, int] | None = None,
    source_table: TextTable | None = None,
    source_name: str | None = None,
    allow_trailing_zero_padding: bool = False,
) -> FixedMenuWrite:
    """Replace menu strings only inside their original terminated spans.

    Pointer bytes never change. A target shared by multiple parsed entries is
    writable only when every owner is selected and resolves to one identical
    payload. An opted-in caller may consume immediate zero padding up to the
    next parsed text target; other overflows must use an explicit pool.
    """

    if parsed.source_size != len(data):
        raise WritebackError(f"{parsed.friendly_name} parse/source size mismatch")
    entries = {entry.entry_id: entry for entry in parsed.entries}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(f"unknown menu replacement ids: {unknown!r}")
    target_owners: dict[int, set[str]] = {}
    for entry in parsed.entries:
        for target_offset in set(entry.target_offsets):
            target_owners.setdefault(target_offset, set()).add(entry.entry_id)
    ordered_target_offsets = sorted(target_owners)

    payloads = {}
    for entry_id, replacement in replacements.items():
        entry = entries[entry_id]
        if not entry.target_offsets:
            raise WritebackError(f"{entry_id} has no writable text target")
        payloads[entry_id] = encode_text(
            replacement,
            table,
            overrides=overrides,
            terminate=True,
        )

    operations = []
    target_reports = []
    for target_offset in sorted(
        {
            target
            for entry_id in replacements
            for target in entries[entry_id].target_offsets
        }
    ):
        owners = target_owners[target_offset]
        missing_owners = sorted(owners - set(replacements))
        if missing_owners:
            raise WritebackError(
                f"menu target 0x{target_offset:X} is shared with "
                f"unselected entries: {missing_owners!r}"
            )
        owner_payloads = {payloads[entry_id] for entry_id in owners}
        if len(owner_payloads) != 1:
            raise WritebackError(
                f"menu target 0x{target_offset:X} has conflicting replacement payloads"
            )
        payload = owner_payloads.pop()
        decoded = decode_text(
            data,
            target_offset,
            source_table or table,
        )
        for entry_id in owners:
            if decoded.text != entries[entry_id].text:
                raise WritebackError(f"{entry_id} source text preimage mismatch")
        capacity = decoded.consumed
        if len(payload) > capacity and allow_trailing_zero_padding:
            target_index = ordered_target_offsets.index(target_offset)
            next_target = (
                ordered_target_offsets[target_index + 1]
                if target_index + 1 < len(ordered_target_offsets)
                else len(data)
            )
            requested_end = target_offset + len(payload)
            padding = data[target_offset + capacity : requested_end]
            if requested_end <= next_target and not any(padding):
                capacity = len(payload)
        if len(payload) > capacity:
            raise WritebackError(
                f"menu target 0x{target_offset:X} "
                f"({', '.join(sorted(owners))}) overflow: need "
                f"{len(payload)}, capacity {capacity}"
            )
        before = data[target_offset : target_offset + capacity]
        after = payload + bytes(capacity - len(payload))
        operations.append(
            PatchOperation(
                owner=" / ".join(sorted(owners)),
                offset=target_offset,
                before=before,
                after=after,
            )
        )
        target_reports.append(
            FixedMenuTargetWrite(
                entry_ids=tuple(sorted(owners)),
                target_offset=target_offset,
                capacity=capacity,
                payload_size=len(payload),
            )
        )

    plan = PatchPlan(
        source_name=source_name or parsed.friendly_name,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        operations=tuple(operations),
    )
    output = plan.apply(data)
    output_table = _table_with_overrides(table, overrides)
    for target in target_reports:
        decoded = decode_text(
            output,
            target.target_offset,
            output_table,
        )
        expected = replacements[target.entry_ids[0]]
        if decoded.text != expected:
            raise WritebackError(
                f"menu target 0x{target.target_offset:X} "
                f"({', '.join(target.entry_ids)}) reparse mismatch: "
                f"expected={expected!r} actual={decoded.text!r}"
            )

    return FixedMenuWrite(
        data=output,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        entry_count=len(replacements),
        targets=tuple(target_reports),
        patch_plan=plan,
    )


def relocate_menu_texts_to_pool(
    data: bytes,
    parsed: MenuParseResult,
    table: TextTable,
    *,
    replacements: Mapping[str, str],
    pool_start: int,
    pool_end: int,
    overrides: Mapping[str, int] | None = None,
    source_table: TextTable | None = None,
    alignment: int = 2,
    source_name: str | None = None,
) -> TextPoolWrite:
    """Relocate SLPS/COMPDATA menu strings into a verified empty pool.

    Every selected record is encoded once, then all ordinary 32-bit pointers
    and all recorded MIPS HI/LO immediate pairs are redirected to the new
    allocation. Inline ``T`` records are deliberately rejected because they
    have no pointer semantics that can safely be changed by this writer.
    """

    if parsed.source_size != len(data):
        raise WritebackError(f"{parsed.friendly_name} parse/source size mismatch")
    if alignment <= 0 or alignment & (alignment - 1):
        raise ValueError("text pool alignment must be a power of two")
    if not 0 <= pool_start <= pool_end <= len(data):
        raise WritebackError("text pool is outside source")
    if any(data[pool_start:pool_end]):
        raise WritebackError("text pool is not zero-filled")

    entries = {entry.entry_id: entry for entry in parsed.entries}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(f"unknown menu replacement ids: {unknown!r}")

    pool = AllocationPool(
        f"{parsed.friendly_name} text",
        pool_start,
        pool_end,
    )
    operations = []
    allocations = []
    output_table = _table_with_overrides(table, overrides)

    for entry_id in sorted(replacements):
        entry = entries[entry_id]
        if not entry.pointer_offsets and not entry.embedded_hi:
            raise WritebackError(f"{entry_id} has no relocatable pointer references")
        if len(entry.embedded_hi) != len(entry.embedded_lo):
            raise WritebackError(f"{entry_id} has unmatched MIPS HI/LO references")
        if len(entry.pointer_offsets) > len(entry.target_offsets):
            raise WritebackError(f"{entry_id} pointer provenance is incomplete")

        source_addresses = {
            parsed.base_offset + target for target in entry.target_offsets
        }
        for target_offset in entry.target_offsets:
            source = decode_text(
                data,
                target_offset,
                source_table or table,
            )
            if source.text != entry.text:
                raise WritebackError(f"{entry_id} source text preimage mismatch")

        direct_sites = []
        for pointer_offset, target_offset in zip(
            entry.pointer_offsets,
            entry.target_offsets,
        ):
            if not 0 <= pointer_offset <= len(data) - 4:
                raise WritebackError(f"{entry_id} direct pointer is outside source")
            before = data[pointer_offset : pointer_offset + 4]
            actual_address = struct.unpack("<I", before)[0]
            expected_address = parsed.base_offset + target_offset
            if actual_address != expected_address:
                raise WritebackError(f"{entry_id} direct pointer preimage mismatch")
            direct_sites.append((pointer_offset, before))

        embedded_sites = []
        for hi_address, lo_address in zip(
            entry.embedded_hi,
            entry.embedded_lo,
        ):
            hi_offset = hi_address - parsed.base_offset
            lo_offset = lo_address - parsed.base_offset
            if not (
                0 <= hi_offset <= len(data) - 2 and 0 <= lo_offset <= len(data) - 2
            ):
                raise WritebackError(f"{entry_id} embedded pointer is outside source")
            before_hi = data[hi_offset : hi_offset + 2]
            before_lo = data[lo_offset : lo_offset + 2]
            old_hi = struct.unpack("<H", before_hi)[0]
            old_lo = struct.unpack("<h", before_lo)[0]
            actual_address = (old_hi << 16) + old_lo
            if actual_address not in source_addresses:
                raise WritebackError(f"{entry_id} embedded pointer preimage mismatch")
            embedded_sites.append((hi_offset, lo_offset, before_hi, before_lo))

        payload = encode_text(
            replacements[entry_id],
            table,
            overrides=overrides,
            terminate=True,
        )
        allocation_offset = pool.allocate(
            len(payload),
            alignment=alignment,
        )
        pointer_address = parsed.base_offset + allocation_offset
        new_hi, new_lo = _split_mips_address(pointer_address)
        operations.append(
            PatchOperation(
                owner=f"{entry_id} pool allocation",
                offset=allocation_offset,
                before=data[allocation_offset : allocation_offset + len(payload)],
                after=payload,
            )
        )
        for pointer_offset, before in direct_sites:
            operations.append(
                PatchOperation(
                    owner=f"{entry_id} direct pointer",
                    offset=pointer_offset,
                    before=before,
                    after=struct.pack("<I", pointer_address),
                )
            )
        for hi_offset, lo_offset, before_hi, before_lo in embedded_sites:
            operations.extend(
                (
                    PatchOperation(
                        owner=f"{entry_id} MIPS HI",
                        offset=hi_offset,
                        before=before_hi,
                        after=struct.pack("<H", new_hi),
                    ),
                    PatchOperation(
                        owner=f"{entry_id} MIPS LO",
                        offset=lo_offset,
                        before=before_lo,
                        after=struct.pack("<H", new_lo),
                    ),
                )
            )

        allocations.append(
            TextPoolAllocation(
                entry_id=entry_id,
                pool_offset=allocation_offset,
                pointer_address=pointer_address,
                payload_size=len(payload),
                direct_pointer_offsets=tuple(site[0] for site in direct_sites),
                embedded_hi_offsets=tuple(site[0] for site in embedded_sites),
                embedded_lo_offsets=tuple(site[1] for site in embedded_sites),
            )
        )

    plan = PatchPlan(
        source_name=source_name or parsed.friendly_name,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        operations=tuple(operations),
    )
    output = plan.apply(data)

    for allocation in allocations:
        replacement = replacements[allocation.entry_id]
        decoded = decode_text(
            output,
            allocation.pool_offset,
            output_table,
        )
        if decoded.text != replacement:
            raise WritebackError(f"{allocation.entry_id} pool text reparse mismatch")
        for pointer_offset in allocation.direct_pointer_offsets:
            actual = struct.unpack_from("<I", output, pointer_offset)[0]
            if actual != allocation.pointer_address:
                raise WritebackError(
                    f"{allocation.entry_id} direct pointer reread mismatch"
                )
        for hi_offset, lo_offset in zip(
            allocation.embedded_hi_offsets,
            allocation.embedded_lo_offsets,
        ):
            hi = struct.unpack_from("<H", output, hi_offset)[0]
            lo = struct.unpack_from("<h", output, lo_offset)[0]
            if (hi << 16) + lo != allocation.pointer_address:
                raise WritebackError(
                    f"{allocation.entry_id} MIPS pointer reread mismatch"
                )

    return TextPoolWrite(
        data=output,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        pool_start=pool_start,
        pool_end=pool_end,
        pool_used=pool.cursor - pool_start,
        alignment=alignment,
        allocations=tuple(allocations),
        patch_plan=plan,
    )


@dataclass(frozen=True)
class TextBlockAllocation:
    entry_ids: tuple
    source_target_offset: int
    block_offset: int
    pointer_address: int
    payload_size: int
    direct_pointer_offsets: tuple
    embedded_hi_offsets: tuple
    embedded_lo_offsets: tuple

    def to_metadata(self) -> dict:
        return {
            "entry_ids": list(self.entry_ids),
            "source_target_offset": self.source_target_offset,
            "block_offset": self.block_offset,
            "pointer_address": self.pointer_address,
            "payload_size": self.payload_size,
            "direct_pointer_offsets": list(self.direct_pointer_offsets),
            "embedded_hi_offsets": list(self.embedded_hi_offsets),
            "embedded_lo_offsets": list(self.embedded_lo_offsets),
        }


@dataclass(frozen=True)
class TextBlockRepackWrite:
    data: bytes
    source_size: int
    source_sha256: str
    block_start: int
    block_end: int
    block_used: int
    alignment: int
    source_owned_bytes: int
    allocations: tuple
    patch_plan: PatchPlan

    def to_metadata(self) -> dict:
        return {
            "source_size": self.source_size,
            "source_sha256": self.source_sha256,
            "output_size": len(self.data),
            "output_sha256": sha256_bytes(self.data),
            "block_start": self.block_start,
            "block_end": self.block_end,
            "block_capacity": self.block_end - self.block_start,
            "block_used": self.block_used,
            "source_owned_bytes": self.source_owned_bytes,
            "alignment": self.alignment,
            "allocation_count": len(self.allocations),
            "moved_allocation_count": sum(
                allocation.block_offset != allocation.source_target_offset
                for allocation in self.allocations
            ),
            "allocations": [
                allocation.to_metadata() for allocation in self.allocations
            ],
            "patch_plan": self.patch_plan.to_metadata(),
        }


def repack_menu_texts_in_block(
    data: bytes,
    parsed: MenuParseResult,
    table: TextTable,
    *,
    replacements: Mapping[str, str],
    block_start: int,
    block_end: int,
    overrides: Mapping[str, int] | None = None,
    source_table: TextTable | None = None,
    alignment: int = 8,
    source_name: str | None = None,
) -> TextBlockRepackWrite:
    """Re-lay out every pointer-owned menu string of one contiguous block.

    The block must be exactly the union of the selected entries' terminated
    source strings plus zero padding: any other non-zero byte, any selected
    target outside the block, or any unselected entry targeting the block
    fails closed.  Every reference must be an ordinary 32-bit pointer or a
    recorded MIPS HI/LO pair whose preimage resolves to the source string;
    inline ``T`` records have no pointer semantics and are rejected.  Strings
    are placed in their original order with the requested alignment, the
    freed remainder is zeroed, and overflow fails instead of truncating.
    Bytes outside the block and the pointer sites never change.
    """

    if parsed.source_size != len(data):
        raise WritebackError(f"{parsed.friendly_name} parse/source size mismatch")
    if alignment <= 0 or alignment & (alignment - 1):
        raise ValueError("text block alignment must be a power of two")
    if not 0 <= block_start < block_end <= len(data):
        raise WritebackError("text block is outside source")

    entries = {entry.entry_id: entry for entry in parsed.entries}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(f"unknown menu replacement ids: {unknown!r}")

    def in_block(offset: int) -> bool:
        return block_start <= offset < block_end

    selected = {}
    for entry_id in sorted(replacements):
        entry = entries[entry_id]
        if not entry.target_offsets:
            raise WritebackError(f"{entry_id} has no writable text target")
        if not all(in_block(target) for target in entry.target_offsets):
            raise WritebackError(f"{entry_id} owns a text target outside the block")
        if len(entry.pointer_offsets) != len(entry.target_offsets):
            raise WritebackError(f"{entry_id} pointer provenance is incomplete")
        if len(entry.embedded_hi) != len(entry.embedded_lo):
            raise WritebackError(f"{entry_id} has unmatched MIPS HI/LO references")
        selected[entry_id] = entry
    for entry in parsed.entries:
        if entry.entry_id in selected:
            continue
        if any(in_block(target) for target in entry.target_offsets):
            raise WritebackError(
                f"{entry.entry_id} targets the block but is not selected"
            )

    decode_table = source_table or table
    owners_by_target: dict[int, set] = {}
    for entry_id, entry in selected.items():
        for target in set(entry.target_offsets):
            owners_by_target.setdefault(target, set()).add(entry_id)

    payloads = {
        entry_id: encode_text(
            replacement,
            table,
            overrides=overrides,
            terminate=True,
        )
        for entry_id, replacement in replacements.items()
    }

    source_spans = []
    previous_end = block_start
    for target in sorted(owners_by_target):
        owners = owners_by_target[target]
        source = decode_text(data, target, decode_table)
        for entry_id in sorted(owners):
            if source.text != selected[entry_id].text:
                raise WritebackError(f"{entry_id} source text preimage mismatch")
        if target < previous_end or source.end > block_end:
            raise WritebackError(
                f"block string at 0x{target:X} overlaps or escapes the block"
            )
        owner_payloads = {payloads[entry_id] for entry_id in owners}
        if len(owner_payloads) != 1:
            raise WritebackError(
                f"block target 0x{target:X} has conflicting replacement payloads"
            )
        source_spans.append((target, source.end, owners, owner_payloads.pop()))
        previous_end = source.end

    covered = bytearray(block_end - block_start)
    for start, end, _owners, _payload in source_spans:
        covered[start - block_start : end - block_start] = b"\x01" * (end - start)
    stray = [
        block_start + index
        for index, flag in enumerate(covered)
        if not flag and data[block_start + index]
    ]
    if stray:
        raise WritebackError(
            "text block contains unowned non-zero bytes at "
            f"0x{stray[0]:X} ({len(stray)} bytes)"
        )

    direct_sites_by_entry = {}
    embedded_sites_by_entry = {}
    for entry_id, entry in selected.items():
        source_addresses = {
            parsed.base_offset + target for target in entry.target_offsets
        }
        direct_sites = []
        for pointer_offset, target_offset in zip(
            entry.pointer_offsets,
            entry.target_offsets,
        ):
            if not 0 <= pointer_offset <= len(data) - 4:
                raise WritebackError(f"{entry_id} direct pointer is outside source")
            if in_block(pointer_offset):
                raise WritebackError(
                    f"{entry_id} pointer site lies inside the text block"
                )
            before = data[pointer_offset : pointer_offset + 4]
            if struct.unpack("<I", before)[0] != parsed.base_offset + target_offset:
                raise WritebackError(f"{entry_id} direct pointer preimage mismatch")
            direct_sites.append((pointer_offset, target_offset, before))
        embedded_sites = []
        for hi_address, lo_address in zip(entry.embedded_hi, entry.embedded_lo):
            hi_offset = hi_address - parsed.base_offset
            lo_offset = lo_address - parsed.base_offset
            if not (
                0 <= hi_offset <= len(data) - 2 and 0 <= lo_offset <= len(data) - 2
            ):
                raise WritebackError(f"{entry_id} embedded pointer is outside source")
            if in_block(hi_offset) or in_block(lo_offset):
                raise WritebackError(
                    f"{entry_id} embedded pointer site lies inside the text block"
                )
            before_hi = data[hi_offset : hi_offset + 2]
            before_lo = data[lo_offset : lo_offset + 2]
            old_hi = struct.unpack("<H", before_hi)[0]
            old_lo = struct.unpack("<h", before_lo)[0]
            actual_address = (old_hi << 16) + old_lo
            if actual_address not in source_addresses:
                raise WritebackError(f"{entry_id} embedded pointer preimage mismatch")
            embedded_sites.append(
                (hi_offset, lo_offset, actual_address, before_hi, before_lo)
            )
        direct_sites_by_entry[entry_id] = direct_sites
        embedded_sites_by_entry[entry_id] = embedded_sites

    pool = AllocationPool(
        f"{parsed.friendly_name} text block",
        block_start,
        block_end,
    )
    new_block = bytearray(block_end - block_start)
    placements = {}
    allocations = []
    for target, _end, owners, payload in source_spans:
        block_offset = pool.allocate(len(payload), alignment=alignment)
        new_block[
            block_offset - block_start : block_offset - block_start + len(payload)
        ] = payload
        pointer_address = parsed.base_offset + block_offset
        placements[target] = (block_offset, pointer_address)
        allocations.append(
            (target, block_offset, pointer_address, len(payload), tuple(sorted(owners)))
        )

    operations = [
        PatchOperation(
            owner=f"{parsed.friendly_name} text block repack",
            offset=block_start,
            before=data[block_start:block_end],
            after=bytes(new_block),
        )
    ]
    pointer_reports = {}
    for entry_id in sorted(selected):
        direct_offsets = []
        for pointer_offset, target_offset, before in direct_sites_by_entry[entry_id]:
            _block_offset, pointer_address = placements[target_offset]
            operations.append(
                PatchOperation(
                    owner=f"{entry_id} direct pointer",
                    offset=pointer_offset,
                    before=before,
                    after=struct.pack("<I", pointer_address),
                )
            )
            direct_offsets.append(pointer_offset)
        hi_offsets = []
        lo_offsets = []
        for hi_offset, lo_offset, actual_address, before_hi, before_lo in (
            embedded_sites_by_entry[entry_id]
        ):
            _block_offset, pointer_address = placements[
                actual_address - parsed.base_offset
            ]
            new_hi, new_lo = _split_mips_address(pointer_address)
            operations.extend(
                (
                    PatchOperation(
                        owner=f"{entry_id} MIPS HI",
                        offset=hi_offset,
                        before=before_hi,
                        after=struct.pack("<H", new_hi),
                    ),
                    PatchOperation(
                        owner=f"{entry_id} MIPS LO",
                        offset=lo_offset,
                        before=before_lo,
                        after=struct.pack("<H", new_lo),
                    ),
                )
            )
            hi_offsets.append(hi_offset)
            lo_offsets.append(lo_offset)
        pointer_reports[entry_id] = (
            tuple(direct_offsets),
            tuple(hi_offsets),
            tuple(lo_offsets),
        )

    plan = PatchPlan(
        source_name=source_name or parsed.friendly_name,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        operations=tuple(operations),
    )
    output = plan.apply(data)
    output_table = _table_with_overrides(table, overrides)

    results = []
    for target, block_offset, pointer_address, payload_size, owners in allocations:
        decoded = decode_text(output, block_offset, output_table)
        expected = replacements[owners[0]]
        if decoded.text != expected or decoded.consumed != payload_size:
            raise WritebackError(
                f"block text reparse mismatch at 0x{block_offset:X}: "
                f"expected={expected!r} actual={decoded.text!r}"
            )
        direct_offsets = []
        hi_offsets = []
        lo_offsets = []
        for entry_id in owners:
            entry_direct, entry_hi, entry_lo = pointer_reports[entry_id]
            for pointer_offset, target_offset, _before in direct_sites_by_entry[entry_id]:
                if target_offset != target:
                    continue
                if struct.unpack_from("<I", output, pointer_offset)[0] != pointer_address:
                    raise WritebackError(f"{entry_id} direct pointer reread mismatch")
                direct_offsets.append(pointer_offset)
            for hi_offset, lo_offset, actual_address, _hi, _lo in (
                embedded_sites_by_entry[entry_id]
            ):
                if actual_address - parsed.base_offset != target:
                    continue
                hi = struct.unpack_from("<H", output, hi_offset)[0]
                lo = struct.unpack_from("<h", output, lo_offset)[0]
                if (hi << 16) + lo != pointer_address:
                    raise WritebackError(f"{entry_id} MIPS pointer reread mismatch")
                hi_offsets.append(hi_offset)
                lo_offsets.append(lo_offset)
            del entry_direct, entry_hi, entry_lo
        results.append(
            TextBlockAllocation(
                entry_ids=owners,
                source_target_offset=target,
                block_offset=block_offset,
                pointer_address=pointer_address,
                payload_size=payload_size,
                direct_pointer_offsets=tuple(sorted(direct_offsets)),
                embedded_hi_offsets=tuple(sorted(hi_offsets)),
                embedded_lo_offsets=tuple(sorted(lo_offsets)),
            )
        )
    if any(output[pool.cursor:block_end]):
        raise WritebackError("text block tail was not zeroed")

    return TextBlockRepackWrite(
        data=output,
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        block_start=block_start,
        block_end=block_end,
        block_used=pool.cursor - block_start,
        alignment=alignment,
        source_owned_bytes=sum(end - start for start, end, _o, _p in source_spans),
        allocations=tuple(results),
        patch_plan=plan,
    )


def build_summary_patch_plan(
    data: bytes,
    table: TextTable,
    *,
    chunk_index: int,
    replacements: Mapping[str, str],
    overrides: Mapping[str, int] | None = None,
) -> PatchPlan:
    """Plan fixed-allocation MTV_PROS text writes without truncation."""

    parsed = parse_summary(data, table, chunk_index=chunk_index)
    entries = {entry.entry_id: entry for entry in parsed.entries}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(f"unknown summary replacement ids: {unknown!r}")

    operations = []
    for entry_id in sorted(replacements):
        entry = entries[entry_id]
        validate_scroll_placeholders(entry.text, replacements[entry_id], label=entry_id)
        payload = encode_text(
            replacements[entry_id],
            table,
            overrides=overrides,
        )
        validate_scroll_placeholders(entry.text, replacements[entry_id], label=entry_id, payload=payload)
        after = fit_fixed_allocation(
            payload,
            entry.allocated_length,
            terminator=(b"\x00" if entry.terminator == "nul" else b""),
        )
        before = data[entry.text_offset : entry.text_offset + entry.allocated_length]
        operations.append(
            PatchOperation(
                owner=entry_id,
                offset=entry.text_offset,
                before=before,
                after=after,
            )
        )

    return PatchPlan(
        source_name=f"MTV_PROS decoded chunk {chunk_index:02d}",
        source_size=len(data),
        source_sha256=sha256_bytes(data),
        operations=tuple(operations),
    )


def apply_summary_replacements(
    data: bytes,
    table: TextTable,
    *,
    chunk_index: int,
    replacements: Mapping[str, str],
    overrides: Mapping[str, int] | None = None,
) -> bytes:
    """Apply and reparse a fixed-allocation MTV_PROS text plan."""

    plan = build_summary_patch_plan(
        data,
        table,
        chunk_index=chunk_index,
        replacements=replacements,
        overrides=overrides,
    )
    output = plan.apply(data)
    reparsed = parse_summary(
        output,
        _table_with_overrides(table, overrides),
        chunk_index=chunk_index,
    )
    actual = {entry.entry_id: entry.text for entry in reparsed.entries}
    for entry_id, expected in replacements.items():
        if actual.get(entry_id) != expected:
            raise WritebackError(f"{entry_id} reparse mismatch after summary write")
    return output


def relocate_stage_text_to_arena(
    data: bytes,
    table: TextTable,
    *,
    stage_index: int,
    function_address: int,
    entry_id: str,
    replacement: str,
    overrides: Mapping[str, int] | None = None,
    alignment: int = 16,
    base_address: int = STAGE_BASE_ADDRESS,
) -> StageArenaWrite:
    """Relocate one direct-pointer STAGE string to an aligned arena.

    Dialogue records point to a combined ``speaker\\nmessage\\0`` string.
    Preserve the speaker prefix byte-exact and encode only the replacement
    message. Conditions contain no speaker prefix. Prefer aligned, contiguous
    zero slack following the source allocation; otherwise use a verified
    zero-filled source tail or append an aligned arena.
    """

    if alignment <= 0 or alignment & (alignment - 1):
        raise ValueError("stage arena alignment must be a power of two")
    parsed = parse_stage(
        data,
        table,
        stage_index=stage_index,
        function_address=function_address,
        base_address=base_address,
    )
    matches = tuple(entry for entry in parsed.entries if entry.entry_id == entry_id)
    if len(matches) != 1:
        raise WritebackError(f"stage entry {entry_id!r} has {len(matches)} matches")
    entry = matches[0]
    if entry.pointer_offset is None or entry.text_offset is None:
        raise WritebackError(
            f"stage entry {entry_id!r} has no relocatable direct pointer"
        )
    pointer_offset = entry.pointer_offset
    text_offset = entry.text_offset
    expected_address = base_address + text_offset
    actual_address = struct.unpack_from("<I", data, pointer_offset)[0]
    if actual_address != expected_address:
        raise WritebackError(f"stage entry {entry_id!r} pointer preimage mismatch")

    if entry.kind == "dialogue":
        speaker = decode_text(
            data,
            text_offset,
            table,
            stop_at_newline=True,
        )
        if speaker.terminator == "newline":
            message = decode_text(data, speaker.end, table)
            prefix = data[text_offset : speaker.end]
        else:
            message = speaker
            prefix = b""
    else:
        message = decode_text(data, text_offset, table)
        prefix = b""
    if message.text != entry.text:
        raise WritebackError(f"stage entry {entry_id!r} parser/source text mismatch")

    encoded_message = encode_stage_message(
        table,
        overrides,
        entry_id=entry.entry_id,
        source_text=message.text,
        replacement=replacement,
        terminate=True,
    )
    payload = prefix + encoded_message
    source_payload_size = len(prefix) + message.consumed
    source_payload_end = text_offset + source_payload_size
    source_slack_end = source_payload_end
    while source_slack_end < len(data) and data[source_slack_end] == 0:
        source_slack_end += 1
    used_source_allocation = (
        text_offset % alignment == 0 and text_offset + len(payload) <= source_slack_end
    )

    last_nonzero = max(
        (index for index, value in enumerate(data) if value),
        default=-1,
    )
    source_tail_start = last_nonzero + 1
    source_tail_arena = (source_tail_start + alignment - 1) & ~(alignment - 1)
    used_source_tail = (
        not used_source_allocation
        and source_tail_arena + len(payload) <= len(data)
        and not any(data[source_tail_start:])
    )
    arena_offset = (
        text_offset
        if used_source_allocation
        else (
            source_tail_arena
            if used_source_tail
            else (len(data) + alignment - 1) & ~(alignment - 1)
        )
    )
    arena_padding = (
        0
        if used_source_allocation
        else (
            arena_offset - source_tail_start
            if used_source_tail
            else arena_offset - len(data)
        )
    )
    pointer_address = base_address + arena_offset
    if pointer_address > 0xFFFFFFFF:
        raise WritebackError("stage arena pointer exceeds 32 bits")

    output = bytearray(data)
    if used_source_allocation:
        output[arena_offset : arena_offset + len(payload)] = payload
        arena_tail_padding = source_slack_end - arena_offset - len(payload)
    elif used_source_tail:
        output[arena_offset : arena_offset + len(payload)] = payload
        arena_tail_padding = len(output) - arena_offset - len(payload)
    else:
        output.extend(bytes(arena_padding))
        output.extend(payload)
        arena_tail_padding = (-len(output)) & (alignment - 1)
        output.extend(bytes(arena_tail_padding))
    struct.pack_into("<I", output, pointer_offset, pointer_address)
    rebuilt = bytes(output)

    expected = bytearray(data)
    if used_source_allocation or used_source_tail:
        expected[arena_offset : arena_offset + len(payload)] = payload
    else:
        expected.extend(bytes(arena_padding))
        expected.extend(payload)
        expected.extend(bytes(arena_tail_padding))
    struct.pack_into("<I", expected, pointer_offset, pointer_address)
    if rebuilt != bytes(expected):
        raise WritebackError(
            f"stage entry {entry_id!r} changed outside its pointer and arena"
        )
    reparsed = parse_stage(
        rebuilt,
        _table_with_overrides(table, overrides),
        stage_index=stage_index,
        function_address=function_address,
        base_address=base_address,
    )
    rematches = tuple(item for item in reparsed.entries if item.entry_id == entry_id)
    if (
        len(rematches) != 1
        or rematches[0].text != replacement
        or rematches[0].text_offset != arena_offset
    ):
        raise WritebackError(
            f"stage entry {entry_id!r} reparse mismatch after relocation"
        )
    return StageArenaWrite(
        data=rebuilt,
        entry_id=entry_id,
        source_text_offset=text_offset,
        pointer_offset=pointer_offset,
        arena_offset=arena_offset,
        arena_padding_size=arena_padding,
        arena_tail_padding_size=arena_tail_padding,
        payload_size=len(payload),
        source_message_size=message.consumed,
        source_decoded_size=len(data),
        used_source_tail=used_source_tail,
        used_source_allocation=used_source_allocation,
    )


def relocate_stage_texts_to_arena(
    data: bytes,
    table: TextTable,
    *,
    stage_index: int,
    function_address: int,
    replacements: Mapping[str, str],
    speaker_replacements: Mapping[int, str] | None = None,
    speaker_entry_replacements: Mapping[str, str] | None = None,
    overrides: Mapping[str, int] | None = None,
    alignment: int = 16,
    base_address: int = STAGE_BASE_ADDRESS,
) -> StageBatchWrite:
    """Relocate a fail-closed batch of dialogue/condition strings.

    Every selected record receives its own aligned arena allocation. Dialogue
    speaker prefixes may be translated by their parsed stage-local speaker ID;
    message-only records and conditions have no synthetic prefix added.
    """

    if alignment <= 0 or alignment & (alignment - 1):
        raise ValueError("stage arena alignment must be a power of two")
    if not replacements:
        raise WritebackError("stage batch replacements are empty")
    parsed = parse_stage(
        data,
        table,
        stage_index=stage_index,
        function_address=function_address,
        base_address=base_address,
    )
    entries = {entry.entry_id: entry for entry in parsed.entries}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(f"unknown stage replacement ids: {unknown!r}")
    selected = [entries[entry_id] for entry_id in sorted(replacements)]
    if any(
        entry.pointer_offset is None or entry.text_offset is None for entry in selected
    ):
        raise WritebackError("stage batch contains a non-relocatable record")
    pointer_offsets = [entry.pointer_offset for entry in selected]
    if len(pointer_offsets) != len(set(pointer_offsets)):
        raise WritebackError("stage batch contains duplicate pointer sites")

    speaker_replacements = speaker_replacements or {}
    known_speakers = {
        entry.speaker_id for entry in parsed.entries if entry.speaker_id is not None
    }
    unknown_speakers = sorted(set(speaker_replacements) - known_speakers)
    if unknown_speakers:
        raise WritebackError(f"unknown stage speaker ids: {unknown_speakers!r}")
    speaker_entry_replacements = dict(speaker_entry_replacements or {})
    used_speaker_entries: set[str] = set()

    output = bytearray(data)
    allocations = []
    expected_speakers = {}
    for entry in selected:
        assert entry.pointer_offset is not None
        assert entry.text_offset is not None
        actual_address = struct.unpack_from("<I", data, entry.pointer_offset)[0]
        if actual_address != base_address + entry.text_offset:
            raise WritebackError(f"{entry.entry_id} pointer preimage mismatch")

        prefix = b""
        expected_speaker = None
        if entry.kind == "dialogue":
            speaker = decode_text(
                data,
                entry.text_offset,
                table,
                stop_at_newline=True,
            )
            if speaker.terminator == "newline":
                message = decode_text(data, speaker.end, table)
                expected_speaker = speaker_replacements.get(
                    entry.speaker_id,
                    speaker.text,
                )
                if entry.entry_id in speaker_entry_replacements:
                    expected_speaker = speaker_entry_replacements[entry.entry_id]
                    used_speaker_entries.add(entry.entry_id)
                prefix = (
                    encode_text(
                        expected_speaker,
                        table,
                        overrides=overrides,
                    )
                    + b"\n"
                )
            else:
                message = speaker
        else:
            message = decode_text(data, entry.text_offset, table)
        if message.text != entry.text:
            raise WritebackError(f"{entry.entry_id} parser/source text mismatch")
        replacement = replacements[entry.entry_id]
        payload = prefix + encode_stage_message(
            table,
            overrides,
            entry_id=entry.entry_id,
            source_text=message.text,
            replacement=replacement,
            terminate=True,
        )
        arena_offset = (len(output) + alignment - 1) & -alignment
        output.extend(bytes(arena_offset - len(output)))
        output.extend(payload)
        struct.pack_into(
            "<I",
            output,
            entry.pointer_offset,
            base_address + arena_offset,
        )
        allocations.append(
            StageBatchAllocation(
                entry_id=entry.entry_id,
                pointer_offset=entry.pointer_offset,
                source_text_offset=entry.text_offset,
                arena_offset=arena_offset,
                payload_size=len(payload),
            )
        )
        expected_speakers[entry.entry_id] = expected_speaker

    output.extend(bytes((-len(output)) & (alignment - 1)))
    rebuilt = bytes(output)
    output_table = _table_with_overrides(table, overrides)
    reparsed = parse_stage(
        rebuilt,
        output_table,
        stage_index=stage_index,
        function_address=function_address,
        base_address=base_address,
    )
    actual_messages = {entry.entry_id: entry.text for entry in reparsed.entries}
    for allocation in allocations:
        expected_message = replacements[allocation.entry_id]
        if actual_messages.get(allocation.entry_id) != expected_message:
            raise WritebackError(
                f"{allocation.entry_id} reparse mismatch after batch "
                f"relocation: expected {expected_message!r}, got "
                f"{actual_messages.get(allocation.entry_id)!r}"
            )
        expected_speaker = expected_speakers[allocation.entry_id]
        if expected_speaker is not None:
            actual_speaker = decode_text(
                rebuilt,
                allocation.arena_offset,
                output_table,
                stop_at_newline=True,
            )
            if (
                actual_speaker.terminator != "newline"
                or actual_speaker.text != expected_speaker
            ):
                raise WritebackError(f"{allocation.entry_id} speaker reparse mismatch")

    unused_speaker_entries = sorted(set(speaker_entry_replacements) - used_speaker_entries)
    if unused_speaker_entries:
        raise WritebackError(f"unused stage line speaker overrides: {unused_speaker_entries!r}")
    return StageBatchWrite(
        data=rebuilt,
        stage_index=stage_index,
        source_size=len(data),
        alignment=alignment,
        allocations=tuple(allocations),
        unique_payload_count=len(allocations),
    )


def repack_stage_texts_in_place(
    data: bytes,
    table: TextTable,
    *,
    stage_index: int,
    function_address: int,
    replacements: Mapping[str, str],
    parsed_source: StageParseResult | None = None,
    speaker_replacements: Mapping[int, str] | None = None,
    speaker_entry_replacements: Mapping[str, str] | None = None,
    overrides: Mapping[str, int] | None = None,
    message_encoders: PreparedStageMessageEncoders | None = None,
    exact_address_contracts: Iterable[StageExactAddressContract] = (),
    alignment: int = 16,
    base_address: int = STAGE_BASE_ADDRESS,
) -> StageBatchWrite:
    """Repack every direct-pointer STAGE text into owned source regions.

    The game loads a decoded stage into a fixed memory region, so production
    batches must remain size-preserving. Ownership is derived only from each
    parsed source payload plus its immediately following zero slack. Every
    relocatable dialogue and condition must be selected before those regions
    can be cleared and reused.
    """

    if alignment <= 0 or alignment & (alignment - 1):
        raise ValueError("stage pool alignment must be a power of two")
    if not replacements:
        raise WritebackError("stage in-place replacements are empty")
    if parsed_source is None:
        parsed = parse_stage(
            data,
            table,
            stage_index=stage_index,
            function_address=function_address,
            base_address=base_address,
        )
    else:
        if (
            parsed_source.stage_index != stage_index
            or parsed_source.decoded_size != len(data)
        ):
            raise ValueError("parsed STAGE source context mismatch")
        parsed = parsed_source
    relocatable = {
        entry.entry_id: entry
        for entry in parsed.entries
        if entry.kind in {"dialogue", "condition"}
        and entry.pointer_offset is not None
        and entry.text_offset is not None
    }
    non_relocatable = sorted(
        entry.entry_id
        for entry in parsed.entries
        if entry.kind in {"dialogue", "condition"}
        and (entry.pointer_offset is None or entry.text_offset is None)
    )
    if non_relocatable:
        raise WritebackError(
            "stage in-place batch contains non-relocatable records: "
            f"{non_relocatable!r}"
        )
    selected_ids = set(replacements)
    expected_ids = set(relocatable)
    if selected_ids != expected_ids:
        missing = sorted(expected_ids - selected_ids)
        unknown = sorted(selected_ids - expected_ids)
        raise WritebackError(
            "stage in-place repack requires every relocatable record; "
            f"missing={missing!r}, unknown={unknown!r}"
        )
    selected = [relocatable[entry_id] for entry_id in sorted(replacements)]
    pointer_offsets = [entry.pointer_offset for entry in selected]
    if len(pointer_offsets) != len(set(pointer_offsets)):
        raise WritebackError("stage in-place batch contains duplicate pointer sites")

    speaker_replacements = speaker_replacements or {}
    known_speakers = {
        entry.speaker_id for entry in parsed.entries if entry.speaker_id is not None
    }
    unknown_speakers = sorted(set(speaker_replacements) - known_speakers)
    if unknown_speakers:
        raise WritebackError(f"unknown stage speaker ids: {unknown_speakers!r}")
    speaker_entry_replacements = dict(speaker_entry_replacements or {})
    used_speaker_entries: set[str] = set()

    if message_encoders is None:
        message_encoders = PreparedStageMessageEncoders(table, overrides)
    elif message_encoders.table is not table or message_encoders.overrides is not overrides:
        raise ValueError("prepared STAGE message encoder context mismatch")
    encoder = message_encoders.standard
    records = []
    source_regions = []
    for entry in selected:
        assert entry.pointer_offset is not None
        assert entry.text_offset is not None
        actual_address = struct.unpack_from("<I", data, entry.pointer_offset)[0]
        if actual_address != base_address + entry.text_offset:
            raise WritebackError(f"{entry.entry_id} pointer preimage mismatch")

        prefix = b""
        expected_speaker = None
        if entry.kind == "dialogue":
            speaker = decode_text(
                data,
                entry.text_offset,
                table,
                stop_at_newline=True,
            )
            if speaker.terminator == "newline":
                message = decode_text(data, speaker.end, table)
                expected_speaker = speaker_replacements.get(
                    entry.speaker_id,
                    speaker.text,
                )
                if entry.entry_id in speaker_entry_replacements:
                    expected_speaker = speaker_entry_replacements[entry.entry_id]
                    used_speaker_entries.add(entry.entry_id)
                prefix = (
                    encoder.encode(
                        expected_speaker,
                    )
                    + b"\n"
                )
                source_end = message.end
            else:
                message = speaker
                source_end = speaker.end
        else:
            message = decode_text(data, entry.text_offset, table)
            source_end = message.end
        if message.text != entry.text:
            raise WritebackError(f"{entry.entry_id} parser/source text mismatch")
        replacement = replacements[entry.entry_id]
        payload = prefix + encode_stage_message(
            table,
            overrides,
            entry_id=entry.entry_id,
            source_text=message.text,
            replacement=replacement,
            terminate=True,
            prepared_encoders=message_encoders,
        )
        # A parsed string owns only the zero padding in its original aligned
        # slot.  A longer run of zeroes can belong to an adjacent table or an
        # unparsed runtime structure and must not silently become text-pool
        # capacity.
        aligned_end = min(
            len(data),
            (source_end + alignment - 1) & ~(alignment - 1),
        )
        slack_end = source_end
        while slack_end < aligned_end and data[slack_end] == 0:
            slack_end += 1
        source_regions.append((entry.text_offset, slack_end))
        records.append(
            {
                "entry": entry,
                "payload": payload,
                "expected_speaker": expected_speaker,
            }
        )

    owned_regions = []
    for start, end in sorted(source_regions):
        if not owned_regions or start > owned_regions[-1][1]:
            owned_regions.append([start, end])
        else:
            owned_regions[-1][1] = max(owned_regions[-1][1], end)
    if not owned_regions:
        raise WritebackError("stage in-place repack has no owned regions")

    # Do not infer pointer ownership from a matching 32-bit value.  Real
    # cross-owner aliases may be rewritten only through an exact typed contract;
    # proven non-pointer words may be preserved through the same mechanism.
    # Anything else remains a fail-closed error.
    selected_pointer_offsets = set(pointer_offsets)
    selected_source_offsets = {entry.text_offset for entry in selected}
    contracts_by_offset = {}
    for contract in exact_address_contracts:
        if not isinstance(contract, StageExactAddressContract):
            raise WritebackError("stage exact-address contract has invalid type")
        if (
            contract.pointer_offset < 0
            or contract.pointer_offset % 4
            or contract.pointer_offset + 4 > len(data)
            or contract.target_offset not in selected_source_offsets
            or not contract.owner
            or contract.action not in {"rewrite_alias", "preserve_nonpointer"}
            or contract.pointer_offset in selected_pointer_offsets
            or any(
                start <= contract.pointer_offset < end
                for start, end in owned_regions
            )
        ):
            raise WritebackError(
                f"stage {stage_index:03d} exact-address contract is invalid at "
                f"0x{contract.pointer_offset:X}"
            )
        actual_target = (
            struct.unpack_from("<I", data, contract.pointer_offset)[0]
            - base_address
        )
        if actual_target != contract.target_offset:
            raise WritebackError(
                f"stage {stage_index:03d} exact-address contract preimage "
                f"mismatch at 0x{contract.pointer_offset:X}"
            )
        if contract.pointer_offset in contracts_by_offset:
            raise WritebackError(
                f"stage {stage_index:03d} has duplicate exact-address "
                f"contract at 0x{contract.pointer_offset:X}"
            )
        contracts_by_offset[contract.pointer_offset] = contract

    untyped_alias_candidates = []
    observed_contract_offsets = set()
    for pointer_offset in range(0, len(data) - 3, 4):
        if any(start <= pointer_offset < end for start, end in owned_regions):
            continue
        if pointer_offset in selected_pointer_offsets:
            continue
        target_offset = (
            struct.unpack_from("<I", data, pointer_offset)[0] - base_address
        )
        if target_offset in selected_source_offsets:
            contract = contracts_by_offset.get(pointer_offset)
            if contract is None or contract.target_offset != target_offset:
                untyped_alias_candidates.append((pointer_offset, target_offset))
            else:
                observed_contract_offsets.add(pointer_offset)
    if untyped_alias_candidates:
        detail = ", ".join(
            f"0x{pointer_offset:X}->0x{target_offset:X}"
            for pointer_offset, target_offset in untyped_alias_candidates
        )
        raise WritebackError(
            f"stage {stage_index:03d} has untyped exact-address candidates: "
            f"{detail}; automatic STAGE alias rewriting is disabled"
        )
    unused_contract_offsets = sorted(
        set(contracts_by_offset) - observed_contract_offsets
    )
    if unused_contract_offsets:
        detail = ", ".join(f"0x{offset:X}" for offset in unused_contract_offsets)
        raise WritebackError(
            f"stage {stage_index:03d} exact-address contracts were not "
            f"observed: {detail}"
        )
    pools = [
        AllocationPool(
            owner=f"stage {stage_index:03d} text region {index}",
            start=start,
            end=end,
        )
        for index, (start, end) in enumerate(owned_regions)
    ]

    grouped = {}
    for record in records:
        entry = record["entry"]
        key = (entry.text_offset, record["payload"])
        grouped.setdefault(key, []).append(record)
    placements = {}
    for key, group in sorted(
        grouped.items(),
        key=lambda item: min(record["entry"].entry_id for record in item[1]),
    ):
        payload = key[1]
        for pool in pools:
            position = (pool.cursor + alignment - 1) & ~(alignment - 1)
            if position + len(payload) <= pool.end:
                placements[key] = pool.allocate(
                    len(payload),
                    alignment=alignment,
                )
                break
        else:
            capacity = sum(end - start for start, end in owned_regions)
            used = sum(len(group_key[1]) for group_key in placements)
            raise WritebackError(
                f"stage {stage_index:03d} owned text regions overflow: "
                f"capacity {capacity}, placed payload bytes {used}, "
                f"next payload {len(payload)}"
            )

    output = bytearray(data)
    for start, end in owned_regions:
        output[start:end] = bytes(end - start)
    for key, position in placements.items():
        payload = key[1]
        output[position : position + len(payload)] = payload

    placements_by_source: dict[int, set[int]] = {}
    for (source_offset, _payload), position in placements.items():
        placements_by_source.setdefault(source_offset, set()).add(position)
    for contract in contracts_by_offset.values():
        if contract.action != "rewrite_alias":
            continue
        source_placements = placements_by_source.get(
            contract.target_offset,
            set(),
        )
        if len(source_placements) != 1:
            raise WritebackError(
                f"stage {stage_index:03d} typed alias {contract.owner!r} has "
                f"ambiguous replacement for source 0x{contract.target_offset:X}"
            )
        struct.pack_into(
            "<I",
            output,
            contract.pointer_offset,
            base_address + next(iter(source_placements)),
        )

    allocations = []
    for record in records:
        entry = record["entry"]
        key = (entry.text_offset, record["payload"])
        arena_offset = placements[key]
        struct.pack_into(
            "<I",
            output,
            entry.pointer_offset,
            base_address + arena_offset,
        )
        allocations.append(
            StageBatchAllocation(
                entry_id=entry.entry_id,
                pointer_offset=entry.pointer_offset,
                source_text_offset=entry.text_offset,
                arena_offset=arena_offset,
                payload_size=len(record["payload"]),
            )
        )
    rebuilt = bytes(output)
    if len(rebuilt) != len(data):
        raise WritebackError("stage in-place repack changed decoded size")
    output_table = _table_with_overrides(table, overrides)
    for allocation in allocations:
        actual_address = struct.unpack_from(
            "<I",
            rebuilt,
            allocation.pointer_offset,
        )[0]
        if actual_address != base_address + allocation.arena_offset:
            raise WritebackError(
                f"{allocation.entry_id} pointer reread mismatch after "
                "in-place repack"
            )

    # The full STAGE parser already established the source structure above.
    # Reread only each unique allocation written by this transform: this still
    # proves the pointer, speaker, message, terminator, and payload boundary,
    # without rediscovering every untouched block in the stage a second time.
    for key, group in grouped.items():
        position = placements[key]
        payload = key[1]
        representative = group[0]
        entry = representative["entry"]
        expected_speaker = representative["expected_speaker"]
        message_offset = position
        if expected_speaker is not None:
            actual_speaker = decode_text(
                rebuilt,
                position,
                output_table,
                stop_at_newline=True,
            )
            if (
                actual_speaker.terminator != "newline"
                or actual_speaker.text != expected_speaker
            ):
                raise WritebackError(f"{entry.entry_id} speaker reread mismatch")
            message_offset = actual_speaker.end
        actual_message = decode_text(
            rebuilt,
            message_offset,
            output_table,
        )
        expected_message = replacements[entry.entry_id]
        if (
            actual_message.terminator != "nul"
            or actual_message.end != position + len(payload)
            or actual_message.text != expected_message
        ):
            raise WritebackError(
                f"{entry.entry_id} message reread mismatch after in-place "
                f"repack: expected {expected_message!r}, got "
                f"{actual_message.text!r}"
            )

    unused_speaker_entries = sorted(set(speaker_entry_replacements) - used_speaker_entries)
    if unused_speaker_entries:
        raise WritebackError(f"unused stage line speaker overrides: {unused_speaker_entries!r}")
    return StageBatchWrite(
        data=rebuilt,
        stage_index=stage_index,
        source_size=len(data),
        alignment=alignment,
        allocations=tuple(allocations),
        mode="in_place_owned_regions",
        owned_regions=tuple((start, end) for start, end in owned_regions),
        unique_payload_count=len(placements),
        source_dialogue_count=parsed.dialogue_count,
        exact_address_contracts=tuple(
            contracts_by_offset[offset]
            for offset in sorted(contracts_by_offset)
        ),
    )


def replace_stage_system_dialogues_in_place(
    data: bytes,
    table: TextTable,
    *,
    replacements: Mapping[str, tuple[str, str]],
    overrides: Mapping[str, int] | None = None,
    base_address: int = STAGE_BASE_ADDRESS,
) -> StageBatchWrite:
    """Replace selected chunk-zero quit dialogue inside owned source slots.

    Unlike ordinary stage dialogue, the chunk-zero system scenes have direct
    pointer rows and no stage block-reference graph.  Keep every pointer and
    the decoded chunk size unchanged; a translated speaker/message pair must
    fit in the source string plus its immediately following zero alignment.
    """

    if not replacements:
        raise WritebackError("stage system dialogue replacements are empty")
    parsed = parse_stage_system_dialogues(
        data,
        table,
        base_address=base_address,
    )
    entries = {entry.entry_id: entry for entry in parsed}
    unknown = sorted(set(replacements) - set(entries))
    if unknown:
        raise WritebackError(
            f"unknown stage system dialogue ids: {unknown!r}"
        )

    regions: dict[int, tuple[int, bytes]] = {}
    selected = []
    for entry_id in sorted(replacements):
        entry = entries[entry_id]
        replacement = replacements[entry_id]
        if (
            not isinstance(replacement, tuple)
            or len(replacement) != 2
            or not all(isinstance(value, str) and value for value in replacement)
        ):
            raise WritebackError(
                f"invalid stage system dialogue replacement: {entry_id}"
            )
        speaker_text, message_text = replacement
        speaker = decode_text(
            data,
            entry.text_offset,
            table,
            stop_at_newline=True,
        )
        message = decode_text(data, speaker.end, table)
        if (
            speaker.terminator != "newline"
            or speaker.text != entry.speaker
            or message.terminator != "nul"
            or message.text != entry.text
        ):
            raise WritebackError(
                f"stage system dialogue source drift: {entry_id}"
            )
        payload = (
            encode_text(speaker_text, table, overrides=overrides)
            + b"\n"
            + encode_stage_message(
                table,
                overrides,
                entry_id=entry.entry_id,
                source_text=message.text,
                replacement=message_text,
                terminate=True,
            )
        )
        region_end = message.end
        while region_end < len(data) and data[region_end] == 0:
            region_end += 1
        existing = regions.get(entry.text_offset)
        region = (region_end, payload)
        if existing is not None and existing != region:
            raise WritebackError(
                f"conflicting shared stage system dialogue: {entry_id}"
            )
        if len(payload) > region_end - entry.text_offset:
            raise WritebackError(
                f"stage system dialogue overflow: {entry_id}; "
                f"need {len(payload)}, capacity {region_end - entry.text_offset}"
            )
        regions[entry.text_offset] = region
        selected.append(entry)

    ordered_regions = sorted(
        (start, end, payload)
        for start, (end, payload) in regions.items()
    )
    for left, right in zip(ordered_regions, ordered_regions[1:]):
        if left[1] > right[0]:
            raise WritebackError("stage system dialogue source regions overlap")

    output = bytearray(data)
    for start, end, payload in ordered_regions:
        output[start:end] = payload + bytes(end - start - len(payload))
    rebuilt = bytes(output)
    if len(rebuilt) != len(data):
        raise WritebackError("stage system dialogue changed decoded size")

    reparsed = {
        entry.entry_id: entry
        for entry in parse_stage_system_dialogues(
            rebuilt,
            _table_with_overrides(table, overrides),
            base_address=base_address,
        )
    }
    for entry in selected:
        actual = reparsed.get(entry.entry_id)
        expected_speaker, expected_text = replacements[entry.entry_id]
        if (
            actual is None
            or actual.pointer_offset != entry.pointer_offset
            or actual.text_offset != entry.text_offset
            or actual.speaker != expected_speaker
            or actual.text != expected_text
        ):
            raise WritebackError(
                f"stage system dialogue reread mismatch: {entry.entry_id}"
            )

    allocations = tuple(
        StageBatchAllocation(
            entry_id=entry.entry_id,
            pointer_offset=entry.pointer_offset,
            source_text_offset=entry.text_offset,
            arena_offset=entry.text_offset,
            payload_size=len(regions[entry.text_offset][1]),
        )
        for entry in selected
    )
    return StageBatchWrite(
        data=rebuilt,
        stage_index=0,
        source_size=len(data),
        alignment=1,
        allocations=allocations,
        mode="fixed_source_allocations",
        owned_regions=tuple((start, end) for start, end, _ in ordered_regions),
        unique_payload_count=len(ordered_regions),
    )


def rebuild_codec_archive(
    decoded_chunks: Iterable[bytes],
    *,
    strategy: str = "greedy",
    alignment: int = 16,
) -> CodecArchiveRebuild:
    """Encode, align and independently decode every rebuilt archive chunk."""

    sources = tuple(bytes(chunk) for chunk in decoded_chunks)
    encoded = tuple(encode(chunk, strategy=strategy) for chunk in sources)
    archive, offsets = rebuild_aligned_archive(
        encoded,
        alignment=alignment,
    )
    encoded_sizes = tuple(len(chunk) for chunk in encoded)
    padding_sizes = tuple(
        offsets[index + 1] - offsets[index] - encoded_sizes[index]
        for index in range(len(encoded))
    )

    decoded_hashes = []
    for index, expected in enumerate(sources):
        start = offsets[index]
        end = offsets[index + 1]
        rebuilt_slice = archive[start:end]
        result = decode(rebuilt_slice)
        if result.consumed != encoded_sizes[index]:
            raise WritebackError(
                f"rebuilt chunk {index} consumed {result.consumed}, "
                f"expected {encoded_sizes[index]}"
            )
        if result.output != expected:
            raise WritebackError(f"rebuilt chunk {index} decoded content mismatch")
        trailing = rebuilt_slice[result.consumed :]
        if any(trailing):
            raise WritebackError(f"rebuilt chunk {index} has nonzero archive padding")
        decoded_hashes.append(sha256_bytes(result.output))

    return CodecArchiveRebuild(
        data=archive,
        offsets=offsets,
        encoded_sizes=encoded_sizes,
        padding_sizes=padding_sizes,
        decoded_sha256=tuple(decoded_hashes),
        strategy=strategy,
    )


def build_executable_offset_patch_plan(
    executable: bytes,
    spec: ExecutableOffsetSpec,
    archive_offsets: Iterable[int],
    *,
    source_name: str = "SLPS_258.87",
) -> PatchPlan:
    """Plan an exact in-memory update of one SLPS archive offset table.

    Observed tables use both shapes: some contain every chunk start and rely
    on the external archive size, while MTV_PROS stores the terminal archive
    size in the table as well.  Preserve the source table's entry count.
    """

    offsets = tuple(archive_offsets)
    positions = tuple(range(spec.table_start, spec.table_end, 4))
    if len(positions) == len(offsets):
        stored_offsets = offsets
    elif len(positions) + 1 == len(offsets):
        stored_offsets = offsets[:-1]
    else:
        raise WritebackError(
            f"{spec.name} table has {len(positions)} entries but rebuilt "
            f"layout has {len(offsets)} offsets"
        )
    if offsets[0] != 0 or any(
        current >= following for current, following in zip(offsets, offsets[1:])
    ):
        raise WritebackError(f"{spec.name} rebuilt offsets are invalid")
    if spec.table_start < 0 or spec.table_start + len(positions) * 4 > len(executable):
        raise WritebackError(f"{spec.name} SLPS table is outside source")

    before = executable[spec.table_start : spec.table_start + len(positions) * 4]
    after = b"".join(struct.pack("<I", offset) for offset in stored_offsets)
    return PatchPlan(
        source_name=source_name,
        source_size=len(executable),
        source_sha256=sha256_bytes(executable),
        operations=(
            PatchOperation(
                owner=f"{spec.name} offset table",
                offset=spec.table_start,
                before=before,
                after=after,
            ),
        ),
    )


__all__ = [
    "CodecArchiveRebuild",
    "FixedMenuTargetWrite",
    "FixedMenuWrite",
    "PreparedStageMessageEncoders",
    "StageArenaWrite",
    "TextPoolAllocation",
    "TextPoolWrite",
    "apply_summary_replacements",
    "build_executable_offset_patch_plan",
    "build_summary_patch_plan",
    "rebuild_codec_archive",
    "replace_menu_texts_in_place",
    "replace_stage_system_dialogues_in_place",
    "relocate_menu_texts_to_pool",
    "relocate_stage_text_to_arena",
]
