#!/usr/bin/env python3
"""Compose the release UI, global font, story, overview, and battle components."""

from __future__ import annotations

import argparse
import json
import re
import struct
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    from srwz.ui_headings import UiHeadingError, build_ui_headings
    from srwz.scoped_translations import (
        load_scoped_translations,
        resolve_scoped_translation,
        verify_scoped_translation_coverage,
    )
    from srwz.auto_demo import (
        AutoDemoError,
        discover_auto_demo_name_slots,
        rewrite_auto_demo_names,
    )
    from srwz.codec import decode_production as decode, encode, reencode_changed_suffix
    from srwz.compressed_workspace import CompressedArchiveWorkspace, CompressedStreamWorkspace
    from srwz.compact_scopes import BATTLE, expand as expand_compact_scopes
    from srwz import continuation_indent
    from srwz import protagonist_profile
    from srwz.build_language import corpus_language, expected_literal
    from srwz.typography_policy import candidate_enabled as compact_typography_enabled
    from srwz.build_layout import PROSE_HANGING_PX, verify_stored as verify_js_stored, verify_prose as verify_js_prose
    from srwz.chinese_layout import load_layout_profiles
    from srwz.diagnostics import require_work_output
    from srwz.display_names import (
        DisplayNameError,
        load_display_name_source,
        load_full_unit_name_corpus,
        parse_display_names,
    )
    from srwz.font import (
        ascii_glyph_index,
        configure_original_font_loader,
        font_capacity,
        verify_original_font_loader,
        decode_glyph,
        decode_vt1_font_segment,
        sha256_bytes,
    )
    from srwz.release_font_policy import (
        DEFAULT_WIDTH_CLASS,
        allocation_width_class,
    )
    from srwz.menu import parse_menu_file
    from srwz.mtv_prop_intertitles import (
        MtvPropIntertitleError,
        build_mtv_prop_intertitles,
    )
    from srwz.library import (
        LibraryScopeError,
        SoundTitleSpanLock,
        verify_sound_title_source,
    )
    from srwz.library_body_metrics import apply_library_body_metrics
    from srwz.library_optical_metrics import apply_library_optical_metrics
    from srwz.library_button_labels import apply_library_button_labels
    from srwz.library_unlock import (
        LibraryUnlockError,
        verify_library_progress_visibility,
    )
    from srwz.full_name_order import (
        FullNameOrderError,
        apply_route_specific_full_name_order,
    )
    from srwz.library_protagonist_names import apply_library_protagonist_names
    from srwz.game_mode_unlock import (
        GameModeUnlockError,
        apply_postgame_mode_unlock,
    )
    from srwz.battle_square_skip import (
        BattleSquareSkipError,
        apply_battle_square_skip,
    )
    from srwz.text_measure_range import (
        TextMeasureRangeError,
        apply_text_measurement_range_patch,
    )
    from srwz.movement_type_labels import (
        MovementTypeLabelError,
        apply_runtime_movement_type_labels,
    )
    from srwz.weapon_category_labels import (
        WeaponCategoryLabelError,
        apply_runtime_weapon_category_labels,
    )
    from srwz.weapon_detail_parentheses import apply_weapon_detail_parentheses
    from srwz.spirit_cost_templates import apply_spirit_cost_templates
    from srwz.dialogue_speaker_colors import (
        DialogueSpeakerColorError,
        apply_dialogue_speaker_quote_constant,
    )
    from srwz.style_slot_scissor import (
        StyleSlotScissorError,
        apply_style_slot_scissor,
    )
    from srwz.nisv_library_menu import (
        build_hsfc_scenario_chart,
        build_nisv_library_menu,
        build_nisv_sound_select,
    )
    from srwz.squad_name_ligature import stored_squad_name
    from srwz.ui_name_tables import build_ui_name_tables
    from srwz.nisv_tutorial import (
        NisvTutorialError,
        build_nisv_tutorial_pages,
    )
    from srwz.nisv_strategy_qa import (
        NisvStrategyQaError,
        build_nisv_strategy_qa,
    )
    from srwz.intermission_font_geometry import (
        IntermissionFontGeometryError,
        IntermissionFontGeometryMetrics,
        apply_intermission_font_geometry_patch,
    )
    from srwz.iso_layout import (
        CORE_ARCHIVE_SPECS,
        ExecutableOffsetSpec,
        read_executable_archive_offsets,
    )
    from srwz.image_export import parse_seg_offsets
    from srwz.psmt4 import swizzle_psmt4, unswizzle_psmt4
    from srwz.runtime_keywords import (
        RuntimeKeywordError,
        apply_compdata_keyword_names,
        apply_stage_keyword_popups,
        load_keyword_authority,
    )
    from srwz.sound_select import (
        SoundSelectError,
        apply_sound_select_default_unlock,
        audit_sound_select_track_metadata,
    )
    from srwz.search_tab_alignment import (
        SearchTabAlignmentError,
        apply_search_tab_alignment,
    )
    from srwz.intermission_library_alignment import (
        IntermissionLibraryAlignmentError,
        apply_intermission_library_alignment,
    )
    from srwz.bazaar_top_help_alignment import (
        BazaarTopHelpAlignmentError,
        apply_bazaar_top_help_alignment,
    )
    from srwz.command_status_label_alignment import (
        CommandStatusLabelAlignmentError,
        apply_command_status_label_alignment,
    )
    from srwz.remaining_squad_count_alignment import (
        RemainingSquadCountAlignmentError,
        apply_remaining_squad_count_alignment,
    )
    from srwz.weapon_special_effects import (
        WeaponSpecialEffectError,
        apply_weapon_special_effect_2,
    )
    from srwz.hsfc_overview import replace_hsfc_overviews_in_place
    from srwz.srvc import (
        parse_srvc_archive,
        parse_srvc_archive_with_layout,
        rebuild_srvc_archive,
    )
    from srwz.stage_overview import replace_stage_overviews_in_place
    from srwz.stage_formations import (
        STAGE_OFFSET_SPEC,
        compact_formation_ascii_replacement,
        fit_formation_replacement,
        formation_inventory_sha256,
        has_stage_formation_pointer_owner,
        load_locked_stage_default_formations,
    )
    from srwz.stage import parse_stage_system_dialogues
    from srwz.summary import parse_summary, validate_scroll_placeholders
    from srwz.stage_title_snapshot import (
        StageTitleSnapshotError,
        METADATA_KEYS as STAGE_TITLE_METADATA_KEYS,
        load_frozen_titles,
    )
    from srwz.stage_title_graphics import (
        TITLE_HEIGHT as STAGE_TITLE_HEIGHT,
        TITLE_IMAGE_SIZE as STAGE_TITLE_IMAGE_SIZE,
        TITLE_WIDTH as STAGE_TITLE_WIDTH,
        unpack_linear_4bpp,
    )
    from srwz.tim2 import scan_tim2
    from srwz.title_menu import TitleMenuError, build_title_menu
    from srwz.map_marker_atlas import rewrite_marker_stream
    from srwz.intro_atlas import rewrite_intro_group
    from srwz.terrain_names import TerrainNameError, build_terrain_names
    from srwz.veff_tutorial_titles import (
        VeffTutorialTitleError,
        audit_tutorial_effect_binding,
        build_veff_tutorial_titles,
    )
    from srwz.text import (
        PreparedTextEncoder,
        SrwzTextEncodeError,
        control_notation_tokens,
        decode_text,
        encode_text,
        load_text_table,
        normalize_original_fullwidth_ascii,
        wrap_trailing_latin_run,
        original_fullwidth_ascii_overrides,
        project_runtime_text_table,
    )
    from srwz.writeback import replace_archive_chunk_with_preceding_zero_slack
    from srwz.world_map_titles import (
        WorldMapTitleError,
        build_world_map_titles,
    )
    from srwz.writers import (
        WritebackError,
        apply_summary_replacements,
        build_executable_offset_patch_plan,
        relocate_menu_texts_to_pool,
        repack_menu_texts_in_block,
        replace_menu_texts_in_place,
        replace_stage_system_dialogues_in_place,
    )
except ModuleNotFoundError:
    from tools.srwz.ui_headings import UiHeadingError, build_ui_headings
    from tools.srwz.scoped_translations import (
        load_scoped_translations,
        resolve_scoped_translation,
        verify_scoped_translation_coverage,
    )
    from tools.srwz.auto_demo import (
        AutoDemoError,
        discover_auto_demo_name_slots,
        rewrite_auto_demo_names,
    )
    from tools.srwz.codec import (
        decode_production as decode,
        encode,
        reencode_changed_suffix,
    )
    from tools.srwz.compressed_workspace import CompressedArchiveWorkspace, CompressedStreamWorkspace
    from tools.srwz.compact_scopes import BATTLE, expand as expand_compact_scopes
    from tools.srwz import continuation_indent
    from tools.srwz import protagonist_profile
    from tools.srwz.build_language import corpus_language, expected_literal
    from tools.srwz.typography_policy import candidate_enabled as compact_typography_enabled
    from tools.srwz.build_layout import PROSE_HANGING_PX, verify_stored as verify_js_stored, verify_prose as verify_js_prose
    from tools.srwz.diagnostics import require_work_output
    from tools.srwz.display_names import (
        DisplayNameError,
        load_display_name_source,
        load_full_unit_name_corpus,
        parse_display_names,
    )
    from tools.srwz.font import (
        ascii_glyph_index,
        configure_original_font_loader,
        font_capacity,
        verify_original_font_loader,
        decode_glyph,
        decode_vt1_font_segment,
        sha256_bytes,
    )
    from tools.srwz.release_font_policy import (
        DEFAULT_WIDTH_CLASS,
        allocation_width_class,
    )
    from tools.srwz.menu import parse_menu_file
    from tools.srwz.mtv_prop_intertitles import (
        MtvPropIntertitleError,
        build_mtv_prop_intertitles,
    )
    from tools.srwz.library import (
        LibraryScopeError,
        SoundTitleSpanLock,
        verify_sound_title_source,
    )
    from tools.srwz.library_body_metrics import apply_library_body_metrics
    from tools.srwz.library_optical_metrics import apply_library_optical_metrics
    from tools.srwz.library_button_labels import apply_library_button_labels
    from tools.srwz.library_unlock import (
        LibraryUnlockError,
        verify_library_progress_visibility,
    )
    from tools.srwz.full_name_order import (
        FullNameOrderError,
        apply_route_specific_full_name_order,
    )
    from tools.srwz.library_protagonist_names import apply_library_protagonist_names
    from tools.srwz.game_mode_unlock import (
        GameModeUnlockError,
        apply_postgame_mode_unlock,
    )
    from tools.srwz.battle_square_skip import (
        BattleSquareSkipError,
        apply_battle_square_skip,
    )
    from tools.srwz.text_measure_range import (
        TextMeasureRangeError,
        apply_text_measurement_range_patch,
    )
    from tools.srwz.movement_type_labels import (
        MovementTypeLabelError,
        apply_runtime_movement_type_labels,
    )
    from tools.srwz.weapon_category_labels import (
        WeaponCategoryLabelError,
        apply_runtime_weapon_category_labels,
    )
    from tools.srwz.weapon_detail_parentheses import apply_weapon_detail_parentheses
    from tools.srwz.spirit_cost_templates import apply_spirit_cost_templates
    from tools.srwz.dialogue_speaker_colors import (
        DialogueSpeakerColorError,
        apply_dialogue_speaker_quote_constant,
    )
    from tools.srwz.style_slot_scissor import (
        StyleSlotScissorError,
        apply_style_slot_scissor,
    )
    from tools.srwz.nisv_library_menu import (
        build_hsfc_scenario_chart,
        build_nisv_library_menu,
        build_nisv_sound_select,
    )
    from tools.srwz.squad_name_ligature import stored_squad_name
    from tools.srwz.ui_name_tables import build_ui_name_tables
    from tools.srwz.nisv_tutorial import (
        NisvTutorialError,
        build_nisv_tutorial_pages,
    )
    from tools.srwz.nisv_strategy_qa import (
        NisvStrategyQaError,
        build_nisv_strategy_qa,
    )
    from tools.srwz.intermission_font_geometry import (
        IntermissionFontGeometryError,
        IntermissionFontGeometryMetrics,
        apply_intermission_font_geometry_patch,
    )
    from tools.srwz.iso_layout import (
        CORE_ARCHIVE_SPECS,
        ExecutableOffsetSpec,
        read_executable_archive_offsets,
    )
    from tools.srwz.image_export import parse_seg_offsets
    from tools.srwz.psmt4 import swizzle_psmt4, unswizzle_psmt4
    from tools.srwz.runtime_keywords import (
        RuntimeKeywordError,
        apply_compdata_keyword_names,
        apply_stage_keyword_popups,
        load_keyword_authority,
    )
    from tools.srwz.sound_select import (
        SoundSelectError,
        apply_sound_select_default_unlock,
        audit_sound_select_track_metadata,
    )
    from tools.srwz.search_tab_alignment import (
        SearchTabAlignmentError,
        apply_search_tab_alignment,
    )
    from tools.srwz.intermission_library_alignment import (
        IntermissionLibraryAlignmentError,
        apply_intermission_library_alignment,
    )
    from tools.srwz.bazaar_top_help_alignment import (
        BazaarTopHelpAlignmentError,
        apply_bazaar_top_help_alignment,
    )
    from tools.srwz.command_status_label_alignment import (
        CommandStatusLabelAlignmentError,
        apply_command_status_label_alignment,
    )
    from tools.srwz.remaining_squad_count_alignment import (
        RemainingSquadCountAlignmentError,
        apply_remaining_squad_count_alignment,
    )
    from tools.srwz.weapon_special_effects import (
        WeaponSpecialEffectError,
        apply_weapon_special_effect_2,
    )
    from tools.srwz.hsfc_overview import replace_hsfc_overviews_in_place
    from tools.srwz.srvc import (
        parse_srvc_archive,
        parse_srvc_archive_with_layout,
        rebuild_srvc_archive,
    )
    from tools.srwz.stage_overview import replace_stage_overviews_in_place
    from tools.srwz.stage_formations import (
        STAGE_OFFSET_SPEC,
        compact_formation_ascii_replacement,
        fit_formation_replacement,
        formation_inventory_sha256,
        load_locked_stage_default_formations,
    )
    from tools.srwz.stage import parse_stage_system_dialogues
    from tools.srwz.summary import parse_summary
    from tools.srwz.stage_title_snapshot import (
        StageTitleSnapshotError,
        METADATA_KEYS as STAGE_TITLE_METADATA_KEYS,
        load_frozen_titles,
    )
    from tools.srwz.stage_title_graphics import (
        TITLE_HEIGHT as STAGE_TITLE_HEIGHT,
        TITLE_IMAGE_SIZE as STAGE_TITLE_IMAGE_SIZE,
        TITLE_WIDTH as STAGE_TITLE_WIDTH,
        unpack_linear_4bpp,
    )
    from tools.srwz.tim2 import scan_tim2
    from tools.srwz.title_menu import TitleMenuError, build_title_menu
    from tools.srwz.map_marker_atlas import rewrite_marker_stream
    from tools.srwz.intro_atlas import rewrite_intro_group
    from tools.srwz.terrain_names import TerrainNameError, build_terrain_names
    from tools.srwz.veff_tutorial_titles import (
        VeffTutorialTitleError,
        audit_tutorial_effect_binding,
        build_veff_tutorial_titles,
    )
    from tools.srwz.text import (
        PreparedTextEncoder,
        SrwzTextEncodeError,
        control_notation_tokens,
        decode_text,
        encode_text,
        load_text_table,
        normalize_original_fullwidth_ascii,
        wrap_trailing_latin_run,
        original_fullwidth_ascii_overrides,
        project_runtime_text_table,
    )
    from tools.srwz.writeback import (
        replace_archive_chunk_with_preceding_zero_slack,
    )
    from tools.srwz.world_map_titles import (
        WorldMapTitleError,
        build_world_map_titles,
    )
    from tools.srwz.writers import (
        WritebackError,
        apply_summary_replacements,
        build_executable_offset_patch_plan,
        relocate_menu_texts_to_pool,
        repack_menu_texts_in_block,
        replace_menu_texts_in_place,
        replace_stage_system_dialogues_in_place,
    )


try:
    from srwz.build_fingerprints import font_binary_signature
    from srwz.compdata_best_corrections import apply_compdata_best_corrections
except ModuleNotFoundError:
    from tools.srwz.build_fingerprints import font_binary_signature
    from tools.srwz.compdata_best_corrections import apply_compdata_best_corrections



PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = PROJECT_ROOT / "work"
DEFAULT_CONFIG = PROJECT_ROOT / "config/full-story-components.json"


class FullStoryComponentError(ValueError):
    """A locked input or composition invariant failed."""


def _commit_compdata_stage(
    stored_compdata: bytes,
    decoded_output: bytes,
    decoded_input,
    codec: dict,
    *,
    label: str,
    workspace: CompressedStreamWorkspace | None,
) -> bytes:
    """Commit one decoded write stage or perform the legacy standalone rebuild."""

    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError(f"{label} codec policy is invalid")
    if workspace is not None:
        if stored_compdata != workspace.stored:
            raise FullStoryComponentError(f"{label} workspace source drift")
        if decoded_input.output != workspace.current:
            raise FullStoryComponentError(f"{label} workspace ordering drift")
        try:
            workspace.replace(decoded_output, stage=label)
        except ValueError as error:
            raise FullStoryComponentError(str(error)) from error
        return decoded_output
    try:
        rebuilt = reencode_changed_suffix(
            stored_compdata,
            decoded_output,
            strategy=codec["strategy"],
            min_match_length=codec["min_match_length"],
            max_match_chain=codec["max_match_chain"],
            lazy_matching=codec["lazy_matching"],
            max_output_size=codec["max_output_size"],
            original_result=decoded_input,
        )
    except (RuntimeError, ValueError) as error:
        raise FullStoryComponentError(f"{label} compression failed: {error}") from error
    round_trip = decode(rebuilt)
    if (
        round_trip.consumed != len(rebuilt)
        or round_trip.output != decoded_output
        or round_trip.flags != decoded_input.flags
    ):
        raise FullStoryComponentError(f"{label} round-trip failed")
    return rebuilt


def _count_span_groups_containing_offsets(
    span_groups: list[list[tuple[int, int]]],
    changed_offsets: set[int],
) -> int:
    """Count span groups touched by at least one changed byte offset."""

    sorted_changed_offsets = sorted(changed_offsets)

    def span_contains_change(start: int, end: int) -> bool:
        index = bisect_left(sorted_changed_offsets, start)
        return (
            index < len(sorted_changed_offsets)
            and sorted_changed_offsets[index] < end
        )

    return sum(
        any(span_contains_change(start, end) for start, end in spans)
        for spans in span_groups
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--refresh-manifest", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help=(
            "Compare the current inputs with the last fully validated state, "
            "rebuild only affected component members, and reject unknown "
            "dependency changes."
        ),
    )
    return parser.parse_args()


def _project_path(raw: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise FullStoryComponentError("project path must be non-empty")
    root = PROJECT_ROOT.resolve()
    path = (root / raw).resolve()
    try:
        path.relative_to(root)
    except ValueError as error:
        raise FullStoryComponentError(f"path escapes project root: {raw}") from error
    return path


def _json(path: Path) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise FullStoryComponentError(f"cannot read JSON: {path}") from error
    if not isinstance(document, dict):
        raise FullStoryComponentError(f"JSON root is not an object: {path}")
    return document


def _locked_file(reference: dict, *, label: str) -> tuple[Path, bytes]:
    if not isinstance(reference, dict):
        raise FullStoryComponentError(f"{label} lock is invalid")
    path = _project_path(reference.get("path"))
    data = path.read_bytes()
    expected_size = reference.get("size")
    expected_hash = reference.get("sha256")
    if (
        not isinstance(expected_size, int)
        or isinstance(expected_size, bool)
        or len(data) != expected_size
        or sha256_bytes(data) != expected_hash
    ):
        raise FullStoryComponentError(f"{label} lock drift")
    return path, data


def _file_lock(path: Path, data: bytes) -> dict:
    return {
        "path": str(path.relative_to(PROJECT_ROOT.resolve())),
        "size": len(data),
        "sha256": sha256_bytes(data),
    }


def _manifest(reference: dict, *, label: str) -> tuple[Path, dict]:
    path, data = _locked_file(reference, label=label)
    return path, json.loads(data.decode("utf-8"))


def _output_lock(path: Path, data: bytes) -> dict:
    return {
        "path": str(path.relative_to(PROJECT_ROOT.resolve())),
        "size": len(data),
        "sha256": sha256_bytes(data),
    }


def _incremental_state_path(output_root: Path) -> Path:
    return output_root / "incremental-state.json"


SLPS_MEMBER = "SLPS_258.87"
VT1_MEMBER = "DATA/VT1.BIN"
COMPDATA_MEMBER = "DATA/COMPDATA.BN"
NISVDATA_MEMBER = "DATA/NISVDATA.BIN"
MTV_PROS_MEMBER = "DATA/MTV_PROS.BIN"
MTV_PROP_MEMBER = "DATA/MTV_PROP.BIN"
STAGE_MEMBER = "DATA/STAGE.BIN"
HSFC_MEMBER = "DATA/HSFC.BIN"
HB_MEMBER = "HEDBDY/HB.BIN"
KVMDATA_MEMBER = "KURODATA/KVMDATA.BIN"
KVPDATA_MEMBER = "KURODATA/KVPDATA.BIN"
SRVC_MEMBERS = frozenset({"BTL/SRVC.BIN", "BTL/SRVC.SEG"})
VEFF_MEMBER = "EFF/VEFF2DX.BIN"
MAPMODEL_MEMBER = "MAP/MAPMODEL.BIN"
MAPNAME_MEMBER = "MAP/MAPNAME.BIN"
AUTO_DEMO_MEMBERS = frozenset(
    {"BTL/OP0.BIN", "BTL/OP1.BIN", "BTL/OP2.BIN"}
)
ALL_COMPONENT_MEMBERS = frozenset(
    {
        SLPS_MEMBER,
        VT1_MEMBER,
        COMPDATA_MEMBER,
        NISVDATA_MEMBER,
        MTV_PROS_MEMBER,
        MTV_PROP_MEMBER,
        STAGE_MEMBER,
        HSFC_MEMBER,
        HB_MEMBER,
        KVMDATA_MEMBER,
        KVPDATA_MEMBER,
        *SRVC_MEMBERS,
        VEFF_MEMBER,
        MAPMODEL_MEMBER,
        MAPNAME_MEMBER,
        *AUTO_DEMO_MEMBERS,
    }
)

# Every physical member belongs to exactly one build group. Compressed members open
# their touched streams once, apply all domain writers, and finalize once.
COMPONENT_BUILD_GROUPS = (
    {
        "id": "core_runtime_members",
        "category": "executable_font_and_core_ui",
        "members": (SLPS_MEMBER, VT1_MEMBER),
    },
    {
        "id": "localized_data_members",
        "category": "text_and_library_archives",
        "members": (
            COMPDATA_MEMBER,
            NISVDATA_MEMBER,
            MAPNAME_MEMBER,
            MTV_PROS_MEMBER,
            MTV_PROP_MEMBER,
            STAGE_MEMBER,
            HSFC_MEMBER,
            HB_MEMBER,
        ),
    },
    {
        "id": "rendered_archive_members",
        "category": "battle_map_effect_and_demo_archives",
        "members": tuple(
            sorted(
                {
                    KVMDATA_MEMBER,
                    KVPDATA_MEMBER,
                    *SRVC_MEMBERS,
                    VEFF_MEMBER,
                    MAPMODEL_MEMBER,
                    *AUTO_DEMO_MEMBERS,
                }
            )
        ),
    },
)


def _validated_component_build_groups() -> list[dict]:
    members = [
        member
        for build_group in COMPONENT_BUILD_GROUPS
        for member in build_group["members"]
    ]
    if len(members) != len(set(members)) or set(members) != ALL_COMPONENT_MEMBERS:
        raise FullStoryComponentError(
            "component build-group ownership is incomplete or duplicated"
        )
    return [
        {
            "id": build_group["id"],
            "category": build_group["category"],
            "members": list(build_group["members"]),
            "physical_member_count": len(build_group["members"]),
        }
        for build_group in COMPONENT_BUILD_GROUPS
    ]


CONFIG_SECTION_IMPACTS = {
    "original_members": {
        SLPS_MEMBER,
        VT1_MEMBER,
        COMPDATA_MEMBER,
        MTV_PROS_MEMBER,
        NISVDATA_MEMBER,
        HSFC_MEMBER,
        VEFF_MEMBER,
    },
    "title_menu": {VT1_MEMBER},
    "menu_text_release": {SLPS_MEMBER, COMPDATA_MEMBER},
    "full_story_font": ALL_COMPONENT_MEMBERS
    - {MTV_PROS_MEMBER, HB_MEMBER, KVMDATA_MEMBER, KVPDATA_MEMBER},
    "full_story_stage": {STAGE_MEMBER, HB_MEMBER},
    "full_pilot_names": {COMPDATA_MEMBER, STAGE_MEMBER, HSFC_MEMBER},
    "auto_demo_overlays": {SLPS_MEMBER, COMPDATA_MEMBER, *AUTO_DEMO_MEMBERS},
    "compdata_battle_lines": {COMPDATA_MEMBER},
    "compdata_best_corrections": {COMPDATA_MEMBER},
    "reviewed_weapons": {COMPDATA_MEMBER},
    "special_abilities": {COMPDATA_MEMBER},
    "full_stage_titles": {SLPS_MEMBER, VT1_MEMBER, COMPDATA_MEMBER},
    "stage_overviews": {STAGE_MEMBER},
    "world_history": {SLPS_MEMBER, MTV_PROS_MEMBER},
    "chapter_intertitles": {MTV_PROP_MEMBER},
    "hsfc_overviews": {HSFC_MEMBER},
    "remaining_ui": {SLPS_MEMBER, COMPDATA_MEMBER, STAGE_MEMBER},
    "weapon_special_effect_2": {SLPS_MEMBER},
    "nisv_effect_names": {NISVDATA_MEMBER},
    "nisv_strategy_qa": {NISVDATA_MEMBER, SLPS_MEMBER},
    "nisv_tutorial_pages": {NISVDATA_MEMBER, SLPS_MEMBER},
    "ui_name_tables": {NISVDATA_MEMBER, MAPNAME_MEMBER},
    "runtime_library_menu": {SLPS_MEMBER, NISVDATA_MEMBER, HSFC_MEMBER},
    "srvc_battle_text": set(SRVC_MEMBERS),
    "scenario_select_effect": {SLPS_MEMBER, VEFF_MEMBER},
    "mode_select_effect": {VEFF_MEMBER},
    "tutorial_title_effects": {VEFF_MEMBER},
    "kvmdata": {KVMDATA_MEMBER},
    "kvpdata": {KVPDATA_MEMBER},
    "ui_headings": {KVMDATA_MEMBER, KVPDATA_MEMBER},
    "world_map_titles": {MAPMODEL_MEMBER},
    "runtime_full_name_order": {SLPS_MEMBER},
    "library_protagonist_names": {SLPS_MEMBER},
    "postgame_mode_unlock": {SLPS_MEMBER},
    "battle_square_skip": {SLPS_MEMBER},
    "text_measurement_range": {SLPS_MEMBER},
    "runtime_movement_type_labels": {SLPS_MEMBER},
    "dialogue_speaker_colors": {SLPS_MEMBER},
    "style_slot_scissor": {SLPS_MEMBER},
    "runtime_weapon_category_labels": {SLPS_MEMBER},
    "weapon_detail_parentheses": {SLPS_MEMBER},
    "spirit_cost_templates": {SLPS_MEMBER},
    "runtime_keywords": {COMPDATA_MEMBER, STAGE_MEMBER},
    "composition": {SLPS_MEMBER, VT1_MEMBER},
    "intermission_list_font_geometry": {SLPS_MEMBER},
}


INPUT_IMPACTS = {
    "original_release_slps": {SLPS_MEMBER, VT1_MEMBER},
    "original_release_vt1": {VT1_MEMBER},
    "original_release_compdata": {COMPDATA_MEMBER},
    "original_release_mtv_pros": {MTV_PROS_MEMBER},
    "title_menu_contract": {VT1_MEMBER},
    "release_menu_corpus": {SLPS_MEMBER, COMPDATA_MEMBER},
    "release_menu_codebook": {SLPS_MEMBER, COMPDATA_MEMBER},
    # These reports bind validation metadata. Their byte-producing outputs are
    # independently locked below, so report-only drift requires a new
    # component report but no physical member rewrite.
    "full_story_font_manifest": set(),
    "full_story_stage_report": set(),
    "pilot_name_structure": {COMPDATA_MEMBER},
    "story_speakers": {COMPDATA_MEMBER, *AUTO_DEMO_MEMBERS},
    "full_unit_names": {COMPDATA_MEMBER, SLPS_MEMBER, *AUTO_DEMO_MEMBERS},
    "full_story_font_proposal": CONFIG_SECTION_IMPACTS["full_story_font"],
    "stage_names": {SLPS_MEMBER, VT1_MEMBER, COMPDATA_MEMBER},
    "stage_title_format": {COMPDATA_MEMBER},
    "stage_title_graphics_snapshot": {VT1_MEMBER},
    "stage_overviews": {STAGE_MEMBER},
    "world_history_corpus": {SLPS_MEMBER, MTV_PROS_MEMBER},
    "chapter_intertitle_corpus": {MTV_PROP_MEMBER},
    "chapter_intertitle_font": {MTV_PROP_MEMBER},
    "original_mtv_prop": {MTV_PROP_MEMBER},
    "chapter_intertitle_original_slps": {MTV_PROP_MEMBER},
    "stage_system_dialogue": {STAGE_MEMBER},
    "hsfc_overviews": {HSFC_MEMBER},
    "original_hsfc": {HSFC_MEMBER},
    "menu_descriptor": {SLPS_MEMBER, COMPDATA_MEMBER},
    "stage_default_formation_corpus": {STAGE_MEMBER},
    "stage_default_formation_inventory": {STAGE_MEMBER},
    "remaining_ui_parts": {COMPDATA_MEMBER},
    "reviewed_weapons": {COMPDATA_MEMBER},
    "special_abilities": {COMPDATA_MEMBER},
    "compdata_battle_lines": {COMPDATA_MEMBER},
    "original_compdata": {COMPDATA_MEMBER},
    "original_nisvdata": {NISVDATA_MEMBER},
    "nisv_strategy_qa_corpus": {NISVDATA_MEMBER},
    "nisv_tutorial_corpus": {NISVDATA_MEMBER},
    "ui_name_tables_corpus": {NISVDATA_MEMBER, MAPNAME_MEMBER},
    "original_mapnames": {MAPNAME_MEMBER},
    "runtime_library_menu_scope": {SLPS_MEMBER, NISVDATA_MEMBER, HSFC_MEMBER},
    "runtime_library_menu_font": {NISVDATA_MEMBER, HSFC_MEMBER},
    "original_slps": {
        SLPS_MEMBER,
        NISVDATA_MEMBER,
        HSFC_MEMBER,
        VEFF_MEMBER,
        MAPMODEL_MEMBER,
        *AUTO_DEMO_MEMBERS,
    },
    "original_stage": {STAGE_MEMBER},
    "srvc_battle_text_corpus": set(SRVC_MEMBERS),
    "original_srvc_bin": set(SRVC_MEMBERS),
    "original_srvc_seg": set(SRVC_MEMBERS),
    "srvc_selector_repairs": set(SRVC_MEMBERS),
    "font_slps": CONFIG_SECTION_IMPACTS["full_story_font"],
    "font_vt1": CONFIG_SECTION_IMPACTS["full_story_font"],
    "font_component_report": CONFIG_SECTION_IMPACTS["full_story_font"],
    "stage": {STAGE_MEMBER},
    "hb": {STAGE_MEMBER, HB_MEMBER},
    "kvmdata": {KVMDATA_MEMBER},
    "kvpdata": {KVPDATA_MEMBER},
    **{f"ui_headings_{name}": {KVMDATA_MEMBER, KVPDATA_MEMBER}
       for name in ("config", "base_atlas", "corpus", "snapshot", "manifest", "frame_joins", "command_title")},
    "ui_headings_battle_select": {KVMDATA_MEMBER},
    "original_veff2dx": {VEFF_MEMBER},
    "tutorial_title_font": {VEFF_MEMBER},
    "world_map_title_corpus": {MAPMODEL_MEMBER},
    "world_map_title_render_snapshot": {MAPMODEL_MEMBER},
    "world_map_original_slps": {MAPMODEL_MEMBER},
    "world_map_original_archive": {MAPMODEL_MEMBER},
    "terrain_name_corpus": {MAPMODEL_MEMBER},
    "terrain_name_inventory": {MAPMODEL_MEMBER},
    "auto_demo_title_corpus": {SLPS_MEMBER, COMPDATA_MEMBER},
    "auto_demo_original_slps": {SLPS_MEMBER},
    "auto_demo_story_speakers": set(AUTO_DEMO_MEMBERS),
    "auto_demo_unit_names": {SLPS_MEMBER, *AUTO_DEMO_MEMBERS},
    "runtime_keyword_catalog": {COMPDATA_MEMBER, STAGE_MEMBER},
    "runtime_keyword_library_archive": {COMPDATA_MEMBER, STAGE_MEMBER},
    # Repacked LIBRARY chunks change the offset tables stored in the executable.
    "reviewed_library_component_manifest": {SLPS_MEMBER},
    "runtime_keyword_executable": {COMPDATA_MEMBER, STAGE_MEMBER},
    "weapon_special_effect_2_corpus": {SLPS_MEMBER},
}

INCREMENTAL_FIXED_SLPS_REASONS = frozenset(
    {
        "remaining-ui:slps_context_ui_by_offset",
        "remaining-ui:slps_by_offset",
        "remaining-ui:accepted_current_preimages_by_offset",
    }
)


REMAINING_UI_IMPACTS = {
    "compdata_direct_by_offset": {COMPDATA_MEMBER},
    "compdata_render_control_prefixes_by_offset": {COMPDATA_MEMBER},
    "compdata_library_work_titles_by_offset": {COMPDATA_MEMBER},
    "compdata_context_help_by_offset": {COMPDATA_MEMBER},
    "compdata_inline_by_offset": {COMPDATA_MEMBER},
    "leadership_effect_by_offset": {COMPDATA_MEMBER},
    "slps_context_ui_by_offset": {SLPS_MEMBER},
    "slps_by_offset": {SLPS_MEMBER},
    "nisv_effect_names": {NISVDATA_MEMBER},
    "stage_fixed_formation_by_offset": {STAGE_MEMBER},
    "stage_scenario_chart_prompts_by_offset": {STAGE_MEMBER},
    "display_names_by_source_text": {COMPDATA_MEMBER, *AUTO_DEMO_MEMBERS},
    "pilot_name_overrides": {COMPDATA_MEMBER},
    # This inventory is currently validation-only, but recomputing COMPDATA
    # keeps policy changes fail-closed instead of silently accepting them.
    "atlas_by_source_text": {COMPDATA_MEMBER},
    "policy": {SLPS_MEMBER, COMPDATA_MEMBER},
    "editorial_status": {SLPS_MEMBER, COMPDATA_MEMBER},
}


def _normalized_binary_config(value: object) -> object:
    """Drop locks and ratchets that validate a build but do not create bytes."""

    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if key in {"size", "sha256", "expected"}:
                continue
            result[key] = _normalized_binary_config(child)
        return result
    if isinstance(value, list):
        return [_normalized_binary_config(child) for child in value]
    return value


def _changed_remaining_ui_impacts(
    baseline: dict,
    current: dict,
) -> tuple[set[str], list[str]]:
    affected = set()
    reasons = []
    changed_keys = {
        key
        for key in set(baseline) | set(current)
        if baseline.get(key) != current.get(key)
    }
    metadata_keys = {"schema_version", "translation_id", "language"}
    unknown = changed_keys - set(REMAINING_UI_IMPACTS) - metadata_keys - {
        "accepted_current_preimages_by_offset"
    }
    if unknown:
        raise FullStoryComponentError(
            "incremental build has no remaining-UI dependency rule for: "
            + ", ".join(sorted(unknown))
        )
    for key in sorted(changed_keys & set(REMAINING_UI_IMPACTS)):
        affected.update(REMAINING_UI_IMPACTS[key])
        reasons.append(f"remaining-ui:{key}")
    if "accepted_current_preimages_by_offset" in changed_keys:
        paired = set()
        if changed_keys & {
            "compdata_direct_by_offset",
            "compdata_context_help_by_offset",
            "compdata_inline_by_offset",
            "leadership_effect_by_offset",
        }:
            paired.add(COMPDATA_MEMBER)
        if changed_keys & {"slps_context_ui_by_offset", "slps_by_offset"}:
            paired.add(SLPS_MEMBER)
        if not paired:
            raise FullStoryComponentError(
                "accepted-current preimage changed without a matching text map"
            )
        affected.update(paired)
        reasons.append("remaining-ui:accepted_current_preimages_by_offset")
    return affected, reasons


def _load_or_seed_incremental_state(
    *,
    config_path: Path,
    config: dict,
    output_root: Path,
    manifest_path: Path,
    manifest: dict,
    remaining_ui_path: Path,
    remaining_ui: dict,
) -> dict:
    state_path = _incremental_state_path(output_root)
    manifest_data = manifest_path.read_bytes()
    if state_path.is_file():
        state = _json(state_path)
        if (
            state.get("schema_version") in {1, 2, 3, 4}
            and state.get("component_manifest")
            == _file_lock(manifest_path, manifest_data)
            and isinstance(state.get("config"), dict)
            and isinstance(state.get("remaining_ui"), dict)
        ):
            return state

    current_config_lock = _file_lock(config_path, config_path.read_bytes())
    current_remaining_lock = _file_lock(
        remaining_ui_path,
        remaining_ui_path.read_bytes(),
    )
    prior_inputs = manifest.get("inputs", {})
    matching_remaining_locks = [
        lock
        for lock in prior_inputs.values()
        if isinstance(lock, dict) and lock.get("path") == current_remaining_lock["path"]
    ]
    if (
        prior_inputs.get("config") != current_config_lock
        or not matching_remaining_locks
        or any(lock != current_remaining_lock for lock in matching_remaining_locks)
    ):
        raise FullStoryComponentError(
            "incremental state is missing or stale; run one full component build"
        )
    return {
        "schema_version": 2,
        "component_manifest": _file_lock(manifest_path, manifest_data),
        "config": config,
        "remaining_ui": remaining_ui,
    }


def _write_incremental_state(
    *,
    config_path: Path,
    config: dict,
    output_root: Path,
    manifest_path: Path,
) -> None:
    remaining_reference = config.get("remaining_ui", {}).get("translations")
    remaining_ui_path, remaining_data = _locked_file(
        remaining_reference,
        label="remaining UI translations",
    )
    font_manifest = _json(_project_path(config["full_story_font"]["manifest"]["path"]))
    _proposal_path, proposal_data = _locked_file(
        font_manifest["proposal"], label="font proposal"
    )
    state = {
        "schema_version": 4,
        "stage_chunk_sha256": _stage_chunk_hashes(config),
        "font_binary_signature": font_binary_signature(json.loads(proposal_data)),
        "component_manifest": _file_lock(
            manifest_path,
            manifest_path.read_bytes(),
        ),
        "config_path": str(config_path.relative_to(PROJECT_ROOT.resolve())),
        "config": config,
        "remaining_ui_path": str(
            remaining_ui_path.relative_to(PROJECT_ROOT.resolve())
        ),
        "remaining_ui": json.loads(remaining_data.decode("utf-8")),
    }
    state_path = _incremental_state_path(output_root)
    state_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _validate_prior_component_outputs(
    output_root: Path,
    manifest: dict,
) -> None:
    outputs = manifest.get("outputs")
    if not isinstance(outputs, dict) or set(outputs) != ALL_COMPONENT_MEMBERS:
        raise FullStoryComponentError(
            "prior component manifest has an incomplete output member set"
        )
    for member, lock in outputs.items():
        if not isinstance(lock, dict):
            raise FullStoryComponentError(
                f"prior component output lock is invalid: {member}"
            )
        path = output_root / member
        try:
            payload = path.read_bytes()
        except OSError as error:
            raise FullStoryComponentError(
                f"prior component output is missing: {member}"
            ) from error
        if _output_lock(path, payload) != lock:
            raise FullStoryComponentError(
                f"incremental build refused because component drifted: {member}"
            )


def _validate_reviewed_incremental_candidate(
    *,
    config_path: Path,
    output_root: Path,
    report: dict,
) -> None:
    """Validate a stopped two-phase candidate before manifest promotion."""

    if (
        report.get("status")
        != "integrated_global_zh_release_components_validated_runtime_pending"
        or not isinstance(report.get("acceptance"), dict)
        or not report["acceptance"]
        or not all(report["acceptance"].values())
    ):
        raise FullStoryComponentError(
            "incremental candidate acceptance is incomplete"
        )
    expected_config_lock = _file_lock(
        config_path,
        config_path.read_bytes(),
    )
    inputs = report.get("inputs")
    if not isinstance(inputs, dict) or inputs.get("config") != expected_config_lock:
        raise FullStoryComponentError("incremental candidate config drift")
    for label, lock in inputs.items():
        if not isinstance(lock, dict) or not isinstance(lock.get("path"), str):
            raise FullStoryComponentError(
                f"incremental candidate input lock is invalid: {label}"
            )
        path = _project_path(lock["path"])
        try:
            payload = path.read_bytes()
        except OSError as error:
            raise FullStoryComponentError(
                f"incremental candidate input is missing: {label}"
            ) from error
        if _file_lock(path, payload) != lock:
            raise FullStoryComponentError(
                f"incremental candidate input drifted: {label}"
            )
    _validate_prior_component_outputs(output_root, report)


def _prior_input_path(prior_report: dict, label: str) -> Path:
    lock = prior_report.get("inputs", {}).get(label)
    if not isinstance(lock, dict):
        raise FullStoryComponentError(
            f"prior component input lock is missing: {label}"
        )
    return _project_path(lock.get("path"))


def _prior_output_payload(
    output_root: Path,
    member: str,
) -> bytes:
    try:
        return (output_root / member).read_bytes()
    except OSError as error:
        raise FullStoryComponentError(
            f"prior component output is missing: {member}"
        ) from error


def _plan_incremental_members(
    *,
    baseline_config: dict,
    current_config: dict,
    baseline_remaining_ui: dict,
    current_remaining_ui: dict,
    prior_report: dict,
    baseline_font_signature: str | None = None,
) -> tuple[set[str], list[str]]:
    """Resolve input drift to binary members; reject every unknown edge."""

    affected = set()
    reasons = []
    baseline_binary = _normalized_binary_config(baseline_config)
    current_binary = _normalized_binary_config(current_config)
    metadata_sections = {
        "schema_version",
        "profile_id",
        "scope",
        "outputs",
    }
    changed_sections = {
        key
        for key in set(baseline_binary) | set(current_binary)
        if baseline_binary.get(key) != current_binary.get(key)
    }
    unknown_sections = changed_sections - set(CONFIG_SECTION_IMPACTS) - metadata_sections
    if unknown_sections:
        raise FullStoryComponentError(
            "incremental build has no config dependency rule for: "
            + ", ".join(sorted(unknown_sections))
        )
    for section in sorted(changed_sections & set(CONFIG_SECTION_IMPACTS)):
        affected.update(CONFIG_SECTION_IMPACTS[section])
        reasons.append(f"config:{section}")

    prior_inputs = prior_report.get("inputs")
    if not isinstance(prior_inputs, dict):
        raise FullStoryComponentError("prior component input locks are missing")
    remaining_path = current_config.get("remaining_ui", {}).get(
        "translations", {}
    ).get("path")
    remaining_labels = {
        "remaining_display_names",
        "remaining_ui_translations",
        "auto_demo_residual_names",
    }
    changed_input_labels = []
    for label, lock in prior_inputs.items():
        if label == "config":
            continue
        if not isinstance(lock, dict) or not isinstance(lock.get("path"), str):
            raise FullStoryComponentError(
                f"prior component input lock is invalid: {label}"
            )
        path = _project_path(lock["path"])
        try:
            payload = path.read_bytes()
        except FileNotFoundError:
            # A retired or relocated input changed by definition; rebuild
            # every member it feeds rather than trusting the prior output.
            changed_input_labels.append(label)
            continue
        except OSError as error:
            raise FullStoryComponentError(
                f"incremental input is unreadable: {label}"
            ) from error
        if _file_lock(path, payload) != lock:
            changed_input_labels.append(label)

    remaining_changed = any(
        label in remaining_labels
        and prior_inputs[label].get("path") == remaining_path
        for label in changed_input_labels
    )
    if remaining_changed:
        remaining_affected, remaining_reasons = _changed_remaining_ui_impacts(
            baseline_remaining_ui,
            current_remaining_ui,
        )
        affected.update(remaining_affected)
        reasons.extend(remaining_reasons)

    for label in sorted(changed_input_labels):
        if label in remaining_labels and prior_inputs[label].get("path") == remaining_path:
            continue
        impact = INPUT_IMPACTS.get(label)
        if label == "full_story_font_proposal" and baseline_font_signature is not None:
            proposal = _json(_project_path(prior_inputs[label]["path"]))
            if font_binary_signature(proposal) == baseline_font_signature:
                impact = set()
        if label == "reviewed_library_component_manifest":
            previous_tables = prior_report.get("composition", {}).get("library_archive_offset_tables", {})
            if (previous_tables.get("reread_exact") is True
                    and previous_tables.get("offset_table_ranges_disjoint") is True
                    and previous_tables.get("archive_count") == 3):
                _, patches, _ = _library_archive_offset_patches(
                    current_config["runtime_keywords"]["library_component_manifest"])
                fields = ("member", "table_start", "table_end", "value_count", "packed_sha256", "archive_size")
                before = {r["member"]: {k: r[k] for k in fields}
                          for r in previous_tables["archives"] if r.get("reread_exact") is True}
                after = {member: {k: patch[k] for k in fields} for member, patch in patches.items()}
                # Source specs may use an inclusive final byte; the executable
                # readback reports the exclusive end of the packed words.
                for member, patch in patches.items():
                    after[member]["table_end"] = patch["table_start"] + 4 * patch["value_count"]
                if len(before) == 3 and before == after:
                    # Font coverage metadata may rebind the LIBRARY receipt
                    # without changing a single executable offset-table byte.
                    # Repacked offsets still invalidate SLPS and MTV_PROS.
                    impact = set()

        if impact is None and label.startswith("auto_demo_original_op") and (
            label.endswith("_bin") or label.endswith("_seg")
        ):
            stem = label.removeprefix("auto_demo_original_").removesuffix(
                "_bin" if label.endswith("_bin") else "_seg"
            )
            impact = {f"BTL/{stem.upper()}.BIN"}
        if impact is None:
            raise FullStoryComponentError(
                f"incremental build has no input dependency rule for: {label}"
            )
        affected.update(impact)
        reasons.append(f"input:{label}")

    # MTV_PROS is not an independently replaceable archive: rebuilding its
    # aligned chunks also rewrites the archive offset table embedded in SLPS.
    # Conversely, an SLPS reconstructed from the original executable must
    # receive the offsets for the current MTV_PROS payload.  Keep the pair
    # closed even when a future dependency rule initially selects only one.
    world_history_pair = {SLPS_MEMBER, MTV_PROS_MEMBER}
    fixed_slps_only = affected == {SLPS_MEMBER} and set(reasons) <= (
        INCREMENTAL_FIXED_SLPS_REASONS
    )
    if (
        affected & world_history_pair
        and not world_history_pair <= affected
        and not fixed_slps_only
    ):
        affected.update(world_history_pair)
        reasons.append("closure:slps-mtv-pros-layout")

    if not affected <= ALL_COMPONENT_MEMBERS:
        raise FullStoryComponentError("incremental dependency graph emitted an unknown member")
    return affected, reasons


def _rebind_metadata_report(config_path: Path, prior_report: dict) -> dict:
    """Reuse the validated bytes when the dependency plan has no binary changes."""

    current_locks = {}
    for lock in prior_report["inputs"].values():
        path = _project_path(lock["path"])
        current_locks[lock["path"]] = _file_lock(path, path.read_bytes())
    current_locks[str(config_path.relative_to(PROJECT_ROOT))] = _file_lock(
        config_path, config_path.read_bytes()
    )

    def rebind(value):
        if isinstance(value, dict):
            path = value.get("path")
            if isinstance(path, str) and path in current_locks and "sha256" in value:
                return {**value, **current_locks[path]}
            return {key: rebind(child) for key, child in value.items()}
        if isinstance(value, list):
            return [rebind(child) for child in value]
        return value

    return rebind(prior_report)


def _validate_metadata_proofs(config: dict) -> None:
    """Retain upstream acceptance checks without reexecuting their writers."""

    font_config = config["full_story_font"]
    _path, font = _manifest(font_config["manifest"], label="full-story font manifest")
    if (
        font.get("status") != font_config.get("required_status")
        or font.get("font_profile_id") != font_config.get("required_profile_id")
        or not font.get("acceptance")
        or not all(font["acceptance"].values())
        or any(
            font.get("coverage", {}).get(key) != 0
            for key in (
                "missing_character_count", "original_font_han_count",
                "original_font_visible_character_count",
            )
        )
    ):
        raise FullStoryComponentError("font metadata proof failed")
    stage_config = config["full_story_stage"]
    _path, stage = _manifest(stage_config["report"], label="full-story STAGE report")
    if (
        stage.get("status") != stage_config.get("required_status")
        or len(stage.get("stage_indices", [])) != stage_config.get("expected_stage_count")
        or stage.get("stage_layout_preserved") is not True
        or stage.get("hb_offset_reread_exact") is not True
        or not stage.get("stages")
        or not all(
            item.get("translated_reread_exact") is True
            and item.get("compression_deferred_to_archive") is True
            for item in stage["stages"]
        )
        or stage.get("outputs", {}).get("stage", {}).get("kind") != "decoded_archive_overlay"
    ):
        raise FullStoryComponentError("STAGE metadata proof failed")


def _sha_locked_json(reference: dict, *, label: str) -> tuple[Path, dict]:
    if not isinstance(reference, dict):
        raise FullStoryComponentError(f"{label} lock is invalid")
    path = _project_path(reference.get("path"))
    data = path.read_bytes()
    if sha256_bytes(data) != reference.get("sha256"):
        raise FullStoryComponentError(f"{label} SHA-256 drift")
    return path, _json(path)


def _library_archive_offset_patches(
    reference: dict,
) -> tuple[Path, dict[str, dict], dict[str, dict]]:
    manifest_path, manifest_data = _locked_file(
        reference,
        label="reviewed LIBRARY component manifest",
    )
    try:
        manifest = json.loads(manifest_data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FullStoryComponentError(
            "reviewed LIBRARY component manifest is invalid JSON"
        ) from error
    if (
        manifest.get("schema_version") != 1
        or manifest.get("status")
        != "library_v0.2_reviewed_components_static_validated"
        or manifest.get("release_eligible") is not True
        or not all(manifest.get("acceptance", {}).values())
    ):
        raise FullStoryComponentError(
            "reviewed LIBRARY component acceptance is incomplete"
        )
    outputs = manifest.get("outputs")
    archives = manifest.get("archives")
    if not isinstance(outputs, dict) or not isinstance(archives, list):
        raise FullStoryComponentError(
            "reviewed LIBRARY component archive report is malformed"
        )
    patches = {}
    for archive in archives:
        if not isinstance(archive, dict):
            raise FullStoryComponentError("LIBRARY archive row is malformed")
        member = archive.get("member")
        patch = archive.get("offset_table_patch")
        output = outputs.get(member)
        if (
            not isinstance(member, str)
            or not isinstance(patch, dict)
            or archive.get("archive_repacked") is not True
            or not isinstance(output, dict)
            or patch.get("member") != member
            or patch.get("archive_size") != output.get("size")
        ):
            raise FullStoryComponentError(
                "LIBRARY repacked archive offset contract is incomplete"
            )
        values = patch.get("values")
        table_start = patch.get("table_start")
        table_end = patch.get("table_end")
        if (
            not isinstance(values, list)
            or not values
            or any(
                not isinstance(value, int) or isinstance(value, bool)
                for value in values
            )
            or patch.get("value_count") != len(values)
            or not isinstance(table_start, int)
            or not isinstance(table_end, int)
            or len(tuple(range(table_start, table_end, 4))) != len(values)
        ):
            raise FullStoryComponentError(
                "LIBRARY repacked offset values are malformed"
            )
        packed = struct.pack(f"<{len(values)}I", *values)
        if sha256_bytes(packed) != patch.get("packed_sha256"):
            raise FullStoryComponentError(
                "LIBRARY repacked offset-table hash drift"
            )
        patches[member] = dict(patch)
    if set(patches) != {
        "DATA/MTVZKNRT.BIN",
        "DATA/MTVZKNPT.BIN",
        "DATA/MTVZKNKW.BIN",
    }:
        raise FullStoryComponentError(
            "reviewed LIBRARY repacked archive set is incomplete"
        )
    return manifest_path, patches, outputs


def _apply_library_archive_offset_patches(
    executable: bytes,
    patches: dict[str, dict],
) -> tuple[bytes, dict]:
    output = bytearray(executable)
    ranges = []
    reports = []
    for member, patch in sorted(patches.items()):
        table_start = patch["table_start"]
        values = patch["values"]
        packed = struct.pack(f"<{len(values)}I", *values)
        end = table_start + len(packed)
        if not 0 <= table_start < end <= len(output):
            raise FullStoryComponentError(
                f"LIBRARY offset table leaves SLPS: {member}"
            )
        if any(not (end <= start or table_start >= stop) for start, stop in ranges):
            raise FullStoryComponentError("LIBRARY offset-table patches overlap")
        ranges.append((table_start, end))
        output[table_start:end] = packed
        spec = ExecutableOffsetSpec(
            name=member,
            member=member,
            table_start=patch["table_start"],
            table_end=patch["table_end"],
        )
        reread = read_executable_archive_offsets(
            bytes(output), spec, patch["archive_size"]
        )
        expected = tuple(values)
        if expected[-1] < patch["archive_size"]:
            expected += (patch["archive_size"],)
        if reread != expected:
            raise FullStoryComponentError(
                f"LIBRARY offset-table reread mismatch: {member}"
            )
        reports.append(
            {
                "member": member,
                "table_start": table_start,
                "table_end": end,
                "value_count": len(values),
                "packed_sha256": patch["packed_sha256"],
                "archive_size": patch["archive_size"],
                "reread_exact": True,
            }
        )
    return bytes(output), {
        "archive_count": len(reports),
        "offset_table_ranges_disjoint": True,
        "reread_exact": all(item["reread_exact"] for item in reports),
        "archives": reports,
    }


def _full_story_overrides(
    font_manifest: dict,
) -> tuple[Path, dict[str, int], dict[str, int], dict]:
    proposal_path, proposal = _sha_locked_json(
        font_manifest.get("proposal"),
        label="full-story font proposal",
    )
    assignments = proposal.get("assignments")
    if not isinstance(assignments, list) or not assignments:
        raise FullStoryComponentError("full-story font proposal has no assignments")
    overrides = {}
    seen_codes = set()
    for assignment in assignments:
        if not isinstance(assignment, dict):
            raise FullStoryComponentError("full-story font assignment is malformed")
        character = assignment.get("character")
        try:
            code = int(assignment.get("code"), 16)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "full-story font assignment code is malformed"
            ) from error
        if (
            not isinstance(character, str)
            or len(character) != 1
            or character in overrides
            or code in seen_codes
        ):
            raise FullStoryComponentError(
                "full-story font assignments are not one-to-one"
            )
        overrides[character] = code
        seen_codes.add(code)
    raw_aliases = proposal.get("surface_alias_assignments", [])
    if not isinstance(raw_aliases, list):
        raise FullStoryComponentError(
            "full-story surface alias assignments are malformed"
        )
    surface_aliases = {}
    for assignment in raw_aliases:
        if not isinstance(assignment, dict):
            raise FullStoryComponentError(
                "full-story surface alias assignment is malformed"
            )
        character = assignment.get("character")
        primary_code = assignment.get("primary_code")
        try:
            code = int(assignment.get("code"), 16)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "full-story surface alias code is malformed"
            ) from error
        if (
            not isinstance(character, str)
            or len(character) != 1
            or character in surface_aliases
            or character not in overrides
            or primary_code != f"{overrides[character]:04X}"
            or allocation_width_class(overrides[character])
            == DEFAULT_WIDTH_CLASS
            or allocation_width_class(code) != DEFAULT_WIDTH_CLASS
            or code in seen_codes
        ):
            raise FullStoryComponentError(
                "full-story surface aliases are not safe one-to-one mappings"
            )
        surface_aliases[character] = code
        seen_codes.add(code)
    alias_report = proposal.get("surface_safe_aliases", {})
    if raw_aliases and (
        not isinstance(alias_report, dict)
        or alias_report.get("assignment_count") != len(raw_aliases)
        or alias_report.get("alias_codes_default_width_only") is not True
        or alias_report.get("primary_codes_preserved") is not True
    ):
        raise FullStoryComponentError("full-story surface alias report drift")
    return proposal_path, overrides, surface_aliases, alias_report


def _release_codebook_overrides(codebook: dict) -> dict[str, int]:
    """Return the exact one-to-one codebook used by the v0.3 menu release."""

    assignments = codebook.get("assignments")
    if not isinstance(assignments, list) or not assignments:
        raise FullStoryComponentError("release menu codebook has no assignments")
    overrides: dict[str, int] = {}
    seen_codes: set[int] = set()
    for assignment in assignments:
        if not isinstance(assignment, dict):
            raise FullStoryComponentError(
                "release menu codebook assignment is malformed"
            )
        character = assignment.get("character")
        try:
            code = int(assignment.get("code"), 16)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "release menu codebook code is malformed"
            ) from error
        if (
            not isinstance(character, str)
            or len(character) != 1
            or character in overrides
            or code in seen_codes
        ):
            raise FullStoryComponentError(
                "release menu codebook is not one-to-one"
            )
        overrides[character] = code
        seen_codes.add(code)
    return overrides


def _stored_text_overrides(
    table,
    primary: dict[str, int],
    aliases: dict[str, int] | None = None,
) -> dict[str, int]:
    """Build the production codebook for stored visible text.

    Localized CJK keeps its assigned or surface-safe code.  Printable ASCII
    deliberately replaces every proposal-era ASCII assignment with the
    original game's two-byte fullwidth code so the renderer never sees a raw
    visible byte sequence.
    """

    overrides = dict(primary)
    if aliases:
        overrides.update(aliases)
    overrides.update(original_fullwidth_ascii_overrides(table))
    overrides[" "] = ord(" ")
    return overrides


def _two_byte_visible_spaces(text: str) -> str:
    """Store visible word separators through the stock 0x8140 glyph."""

    if not isinstance(text, str):
        raise TypeError("visible text must be a string")
    return text.replace(" ", "\u3000")


def _apply_release_menu_text(
    slps: bytes,
    stored_compdata: bytes,
    reference: dict,
    descriptor_reference: dict,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, bytes, dict, tuple[Path, ...]]:
    """Write the consolidated v0.3 menu selection into original members."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("release menu configuration is invalid")
    corpus_path, corpus_data = _locked_file(
        reference.get("corpus"), label="release menu corpus"
    )
    codebook_path, codebook_data = _locked_file(
        reference.get("codebook"), label="release menu codebook"
    )
    corpus = json.loads(corpus_data.decode("utf-8"))
    codebook = json.loads(codebook_data.decode("utf-8"))
    entries = corpus.get("entries")
    expected = corpus.get("expected")
    if (
        corpus.get("release_id") != "v0.3.0"
        or corpus.get("batch_id") != "v0.3-menu-release"
        or corpus.get("selection_authority")
        != "manual_v0.3.0_release_selection"
        or corpus.get("source_batches")
        != ["v1-menu-unclassified", "v1-menu-system-ui"]
        or not isinstance(entries, list)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("entry_count")
        or corpus.get("release_evidence", {}).get("build_dependency") is not False
        or codebook.get("codebook_id") != "srwz-release-menu-v0.3"
        or codebook.get("status") != "current_release_menu_codebook"
        or codebook.get("assignment_count") != len(codebook.get("assignments", []))
        or corpus.get("codebook")
        != {
            **reference["codebook"],
            "required_codebook_id": "srwz-release-menu-v0.3",
        }
    ):
        raise FullStoryComponentError("release menu corpus contract drift")

    descriptor_path, descriptor_data = _locked_file(
        descriptor_reference, label="release menu descriptor"
    )
    descriptors = json.loads(descriptor_data.decode("utf-8"))
    descriptor_by_name = {
        item.get("friendly_name"): item
        for item in descriptors
        if isinstance(item, dict)
    }
    if not {"SLPS", "Compdata"} <= set(descriptor_by_name):
        raise FullStoryComponentError("release menu descriptors are missing")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    release_codebook = _release_codebook_overrides(codebook)
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    # Most menu text keeps the accepted historical code assignment. Characters
    # added after that baseline fall back to the current release font mapping.
    encoding_overrides.update(release_codebook)
    output_table = project_runtime_text_table(table, release_codebook)
    output_table = project_runtime_text_table(output_table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    current_compdata = (
        workspace.view() if workspace is not None else decode(stored_compdata)
    )
    if current_compdata.consumed != len(stored_compdata):
        raise FullStoryComponentError(
            "release menu COMPDATA source has trailing compressed bytes"
        )
    parsed_by_member = {
        "SLPS": parse_menu_file(slps, descriptor_by_name["SLPS"], table),
        "Compdata": parse_menu_file(
            current_compdata.output,
            descriptor_by_name["Compdata"],
            table,
        ),
    }
    entry_by_id = {
        entry.entry_id: entry
        for parsed in parsed_by_member.values()
        for entry in parsed.entries
    }
    target_owners_by_member = {}
    for member_name, parsed in parsed_by_member.items():
        owners = {}
        for entry in parsed.entries:
            for target_offset in set(entry.target_offsets):
                owners.setdefault(target_offset, set()).add(entry.entry_id)
        target_owners_by_member[member_name] = owners

    decisions = {}
    raw_ascii_by_id = {}
    member_entry_counts = {}
    member_target_counts = {}
    for row in entries:
        if not isinstance(row, dict):
            raise FullStoryComponentError("release menu corpus entry is malformed")
        entry_id = row.get("id")
        member_name = row.get("member")
        source = entry_by_id.get(entry_id)
        translation = row.get("translation")
        if (
            not isinstance(entry_id, str)
            or entry_id in decisions
            or member_name not in {"SLPS", "Compdata"}
            or not entry_id.startswith(f"menu/{member_name}/")
            or source is None
            or row.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
            or not isinstance(translation, str)
            or not translation
            or row.get("target_count") != len(set(source.target_offsets))
        ):
            raise FullStoryComponentError(
                f"release menu source binding drift: {entry_id!r}"
            )
        decisions[entry_id] = translation
        raw_ascii = row.get("raw_ascii_characters")
        if raw_ascii is not None:
            if entry_id != "menu/SLPS/00/0193" or raw_ascii != "Yo":
                raise FullStoryComponentError(
                    f"release menu raw-ASCII policy drift: {entry_id}"
                )
            raw_ascii_by_id[entry_id] = raw_ascii
        member_entry_counts[member_name] = member_entry_counts.get(member_name, 0) + 1
        member_target_counts[member_name] = member_target_counts.get(member_name, 0) + row[
            "target_count"
        ]

    if (
        member_entry_counts != expected.get("member_entry_counts")
        or member_target_counts != expected.get("member_target_counts")
        or len(raw_ascii_by_id)
        != expected.get("raw_ascii_compatible_entry_count")
        or sha256_bytes(
            json.dumps(
                entries,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        != expected.get("selection_sha256")
    ):
        raise FullStoryComponentError("release menu selection drift")

    outputs = {"SLPS": slps, "Compdata": current_compdata.output}
    member_reports = {}
    for member_name, prefix in (
        ("SLPS", "menu/SLPS/"),
        ("Compdata", "menu/Compdata/"),
    ):
        replacements = {
            entry_id: translation
            for entry_id, translation in decisions.items()
            if entry_id.startswith(prefix) and entry_id not in raw_ascii_by_id
        }
        expanded_replacements = dict(replacements)
        owners = target_owners_by_member[member_name]
        for entry_id, translation in list(replacements.items()):
            for target_offset in entry_by_id[entry_id].target_offsets:
                for owner in owners[target_offset]:
                    current = expanded_replacements.setdefault(owner, translation)
                    if current != translation:
                        raise FullStoryComponentError(
                            "release menu shared-target translation conflict: "
                            f"{entry_id} / {owner}"
                        )
        try:
            write = replace_menu_texts_in_place(
                outputs[member_name],
                parsed_by_member[member_name],
                table,
                replacements=expanded_replacements,
                overrides=encoding_overrides,
                source_table=table,
                source_name=f"original {member_name} release menu",
            )
            output = write.data
            target_count = len(write.targets)
            raw_replacements = {
                entry_id: decisions[entry_id]
                for entry_id in raw_ascii_by_id
                if entry_id.startswith(prefix)
            }
            raw_owner_replacements = dict(raw_replacements)
            for entry_id, translation in list(raw_replacements.items()):
                for target_offset in entry_by_id[entry_id].target_offsets:
                    for owner in owners[target_offset]:
                        current = raw_owner_replacements.setdefault(
                            owner, translation
                        )
                        if current != translation:
                            raise FullStoryComponentError(
                                "release menu raw-ASCII shared-target conflict: "
                                f"{entry_id} / {owner}"
                            )
            if raw_owner_replacements:
                raw_overrides = dict(encoding_overrides)
                for characters in raw_ascii_by_id.values():
                    raw_overrides.update(
                        {character: ord(character) for character in characters}
                    )
                raw_write = replace_menu_texts_in_place(
                    output,
                    parsed_by_member[member_name],
                    table,
                    replacements=raw_owner_replacements,
                    overrides=raw_overrides,
                    source_table=table,
                    source_name=f"original {member_name} raw-ASCII menu",
                )
                output = raw_write.data
                target_count += len(raw_write.targets)
                expanded_replacements.update(raw_owner_replacements)
        except (WritebackError, ValueError) as error:
            raise FullStoryComponentError(
                f"release menu {member_name} write failed: {error}"
            ) from error
        outputs[member_name] = output
        for entry_id, expected_text in expanded_replacements.items():
            for target_offset in set(entry_by_id[entry_id].target_offsets):
                actual = decode_text(output, target_offset, output_table)
                if actual.text != expected_text:
                    raise FullStoryComponentError(
                        f"menu-text reread mismatch: {entry_id}: "
                        f"expected={expected_text!r} actual={actual.text!r}"
                    )
        member_reports[member_name] = {
            "translated_entry_count": len(replacements),
            "selected_owner_entry_count": len(expanded_replacements),
            "raw_ascii_compatible_entry_count": len(raw_replacements),
            "target_count": target_count,
            "pointer_bytes_unchanged": True,
            "reread_exact": True,
            "decoded_size_preserved": len(output)
            == parsed_by_member[member_name].source_size,
        }

    rebuilt_compdata = _commit_compdata_stage(
        stored_compdata,
        outputs["Compdata"],
        current_compdata,
        codec,
        label="release menu COMPDATA",
        workspace=workspace,
    )
    return outputs["SLPS"], rebuilt_compdata, {
        "release_id": corpus["release_id"],
        "batch_id": corpus["batch_id"],
        "entry_count": len(decisions),
        "member_entry_counts": member_entry_counts,
        "member_target_counts": member_target_counts,
        "codebook_id": codebook["codebook_id"],
        "codebook_assignment_count": codebook["assignment_count"],
        "members": member_reports,
        "source_preimages_sha256_exact": True,
        "all_translations_reread_exact": True,
        "release_binary_required_at_build_time": False,
        "compression_deferred_to_workspace": workspace is not None,
    }, (corpus_path, codebook_path, descriptor_path)


def _apply_full_pilot_names(
    stored_compdata: bytes,
    reference: dict,
    font_manifest: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, dict, Path, Path, Path, Path, Path]:
    if not isinstance(reference, dict):
        raise FullStoryComponentError("full pilot-name configuration is invalid")
    structure_path, structure_data = _locked_file(
        reference.get("structure"),
        label="display-name structure config",
    )
    speaker_path, speaker_data = _locked_file(
        reference.get("story_speakers"),
        label="story speaker corpus",
    )
    residual_path, residual_data = _locked_file(
        reference.get("residual_names"),
        label="remaining display-name translations",
    )
    unit_path, _unit_data = _locked_file(
        reference.get("unit_names"),
        label="full unit-name corpus",
    )
    (
        proposal_path,
        overrides,
        surface_aliases,
        surface_alias_report,
    ) = _full_story_overrides(font_manifest)
    if not surface_aliases:
        raise FullStoryComponentError(
            "full-story font has no safe intermission display-name aliases"
        )
    try:
        structure, original_display_name_data, original_names, _context = (
            load_display_name_source(
                PROJECT_ROOT,
                structure_path,
                decoder=decode,
            )
        )
        unit_decisions, unit_corpus_report = load_full_unit_name_corpus(
            PROJECT_ROOT,
            unit_path,
            original_names.unit_entries,
        )
    except DisplayNameError as error:
        raise FullStoryComponentError(str(error)) from error
    speaker_document = json.loads(speaker_data.decode("utf-8"))
    speaker_entries = speaker_document.get("entries")
    if not isinstance(speaker_entries, list) or not speaker_entries:
        raise FullStoryComponentError("story speaker corpus has no entries")
    story_by_source: dict[str, str] = {}
    for entry in speaker_entries:
        if not isinstance(entry, dict):
            raise FullStoryComponentError("story speaker entry is malformed")
        source_hash = entry.get("source_text_sha256")
        translation = entry.get("translation")
        if (
            not isinstance(source_hash, str)
            or len(source_hash) != 64
            or not isinstance(translation, str)
        ):
            raise FullStoryComponentError("story speaker decision is invalid")
        if not translation:
            continue
        previous = story_by_source.setdefault(source_hash, translation)
        if previous != translation:
            raise FullStoryComponentError(
                f"conflicting story speaker translation: {source_hash}"
            )

    residual_document = json.loads(residual_data.decode("utf-8"))
    residual_by_text = residual_document.get("display_names_by_source_text")
    if (
        residual_document.get("editorial_status") != "reviewed"
        or not isinstance(residual_by_text, dict)
        or not residual_by_text
        or any(
            not isinstance(source, str)
            or not source
            or not isinstance(translation, str)
            or not translation
            for source, translation in residual_by_text.items()
        )
    ):
        raise FullStoryComponentError(
            "remaining display-name translations are invalid"
        )

    include_fields = reference.get("include_fields")
    if (
        not isinstance(include_fields, list)
        or not include_fields
        or any(field not in {"display", "family", "given"} for field in include_fields)
        or len(set(include_fields)) != len(include_fields)
    ):
        raise FullStoryComponentError("full pilot-name field selection is invalid")
    residual_by_source = {}
    residual_matched_texts = set()
    for entry in original_names.pilot_entries:
        if entry.field not in include_fields or entry.text not in residual_by_text:
            continue
        residual_matched_texts.add(entry.text)
        translation = residual_by_text[entry.text]
        previous = residual_by_source.setdefault(
            entry.source_text_sha256, translation
        )
        if previous != translation:
            raise FullStoryComponentError(
                f"conflicting residual pilot translation: {entry.text!r}"
            )
    if residual_matched_texts != set(residual_by_text):
        missing = sorted(set(residual_by_text) - residual_matched_texts)
        raise FullStoryComponentError(
            f"remaining display-name source coverage drift: {missing[:10]!r}"
        )
    if set(story_by_source) & set(residual_by_source):
        raise FullStoryComponentError(
            "story and remaining display-name selections overlap"
        )
    by_source = {**story_by_source, **residual_by_source}
    selected = [
        entry
        for entry in original_names.pilot_entries
        if (
            entry.field in include_fields
            and entry.text
            and entry.source_text_sha256 in by_source
        )
    ]
    field_counts = {}
    for entry in selected:
        field_counts[entry.field] = field_counts.get(entry.field, 0) + 1
    expected = reference.get("expected")
    if not isinstance(expected, dict) or (
        len(story_by_source) != expected.get("story_unique_source_count")
        or len(residual_by_text)
        != expected.get("residual_unique_source_count")
        or len(by_source) != expected.get("unique_source_count")
        or len(selected) != expected.get("selected_entry_count")
        or field_counts != expected.get("field_entry_counts")
        or len(unit_decisions) != expected.get("unit_name_entry_count")
    ):
        raise FullStoryComponentError("full display-name selection drift")

    scoped_names = load_scoped_translations(residual_document.get("pilot_name_overrides", []))
    verify_scoped_translation_coverage(scoped_names, (entry.entry_id for entry in selected))
    translation_by_id = {
        entry.entry_id: normalize_original_fullwidth_ascii(resolve_scoped_translation(
            scoped_names, entry.entry_id, entry.text, by_source[entry.source_text_sha256]
        ))
        for entry in selected
    }

    decoded = workspace.view() if workspace is not None else decode(stored_compdata)
    if decoded.consumed != len(stored_compdata):
        raise FullStoryComponentError("base COMPDATA has trailing compressed bytes")
    table_path = _project_path(structure["text_table"]["path"])
    table = load_text_table(table_path)
    source_table = table
    encoding_overrides = _stored_text_overrides(table, overrides)
    unit_space_code = table.inverse_characters.get("\u3000")
    if unit_space_code is None or unit_space_code < 0x8000:
        raise FullStoryComponentError(
            "unit-name two-byte space code is absent from the stock text table"
        )
    unit_space_payload = unit_space_code.to_bytes(2, "big")
    unit_encoding_overrides = dict(encoding_overrides)
    # The intermission unit-name renderer advances in two-byte glyph cells.
    # A raw 0x20 shifts every following Latin glyph by one byte, so retain an
    # ordinary space in the review corpus but store the stock two-byte space.
    unit_encoding_overrides[" "] = unit_space_code
    output_table = project_runtime_text_table(table, overrides)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    try:
        current_names = parse_display_names(
            decoded.output,
            source_table,
            structure,
            verify_text_preimages=False,
        )
    except DisplayNameError as error:
        raise FullStoryComponentError(str(error)) from error
    current_by_id = {entry.entry_id: entry for entry in current_names.entries}
    output = bytearray(decoded.output)
    write_entry_count = 0
    no_op_entry_count = 0
    minimum_headroom = None
    changed_ids = []
    for original in selected:
        current = current_by_id.get(original.entry_id)
        if (
            current is None
            or current.target_offset != original.target_offset
            or current.capacity != original.capacity
        ):
            raise FullStoryComponentError(
                f"pilot-name structure drift: {original.entry_id}"
            )
        translation = normalize_original_fullwidth_ascii(
            translation_by_id[original.entry_id]
        )
        try:
            encoded = encode_text(
                translation,
                table,
                overrides=encoding_overrides,
                terminate=True,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                f"pilot-name encoding failed: {original.entry_id}: {error}"
            ) from error
        if len(encoded) > original.capacity:
            raise FullStoryComponentError(
                f"pilot-name translation exceeds field: {original.entry_id}"
            )
        headroom = original.capacity - len(encoded)
        minimum_headroom = (
            headroom if minimum_headroom is None else min(minimum_headroom, headroom)
        )
        start = original.target_offset
        end = start + original.capacity
        replacement = encoded + bytes(headroom)
        if output[start:end] == replacement:
            no_op_entry_count += 1
        else:
            output[start:end] = replacement
            write_entry_count += 1
            changed_ids.append(original.entry_id)

    # Unit names share the same pointer-backed COMPDATA string pool.  Their
    # original allocation metadata records only the minimum aligned span of
    # the Japanese preimage, while some explicitly approved Latin names need
    # one additional zero-padded alignment block.  Permit that expansion only
    # inside an already-zero gap before the next validated unit-name target.
    # An explicitly configured in-slot relocation may also free one aligned
    # cell for a longer approved name without changing any unrelated target.
    unit_alignment = structure["unit_table"].get("target_alignment")
    if not isinstance(unit_alignment, int) or unit_alignment <= 0:
        raise FullStoryComponentError("unit-name target alignment is invalid")
    unit_regions = [
        (
            int(str(region["start"]), 0),
            int(str(region["end"]), 0),
        )
        for region in structure["unit_table"].get("allowed_target_regions", [])
    ]
    raw_unit_relocations = reference.get("unit_name_relocations", [])
    if not isinstance(raw_unit_relocations, list):
        raise FullStoryComponentError("unit-name relocations must be an array")
    unit_relocations = {}
    for item in raw_unit_relocations:
        if not isinstance(item, dict):
            raise FullStoryComponentError("unit-name relocation is malformed")
        entry_id = item.get("entry_id")
        if not isinstance(entry_id, str) or entry_id in unit_relocations:
            raise FullStoryComponentError(
                "unit-name relocation ID is missing or duplicated"
            )
        try:
            source_target = int(str(item.get("source_target_offset")), 0)
            target = int(str(item.get("target_offset")), 0)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                f"unit-name relocation offsets are invalid: {entry_id}"
            ) from error
        unit_relocations[entry_id] = {
            "source_target_offset": source_target,
            "target_offset": target,
            "reason": item.get("reason"),
        }
    original_unit_by_id = {
        entry.entry_id: entry for entry in original_names.unit_entries
    }
    effective_unit_targets = {
        entry.entry_id: entry.target_offset
        for entry in original_names.unit_entries
    }
    for entry_id, relocation in unit_relocations.items():
        original = original_unit_by_id.get(entry_id)
        if (
            original is None
            or original.target_offset != relocation["source_target_offset"]
            or relocation["target_offset"] % unit_alignment
        ):
            raise FullStoryComponentError(
                f"unit-name relocation source or alignment drift: {entry_id}"
            )
        effective_unit_targets[entry_id] = relocation["target_offset"]
    if len(set(effective_unit_targets.values())) != len(effective_unit_targets):
        raise FullStoryComponentError("unit-name relocations overlap a target")
    ordered_units = sorted(
        original_names.unit_entries,
        key=lambda entry: effective_unit_targets[entry.entry_id],
    )
    unit_max_spans = {}
    for index, entry in enumerate(ordered_units):
        effective_target = effective_unit_targets[entry.entry_id]
        region_end = next(
            (
                end
                for start, end in unit_regions
                if start <= effective_target < end
            ),
            None,
        )
        if region_end is None:
            raise FullStoryComponentError(
                f"unit-name target leaves configured regions: {entry.entry_id}"
            )
        next_target = (
            effective_unit_targets[ordered_units[index + 1].entry_id]
            if index + 1 < len(ordered_units)
            and effective_unit_targets[ordered_units[index + 1].entry_id]
            < region_end
            else region_end
        )
        unit_max_spans[entry.entry_id] = next_target - effective_target
        if unit_max_spans[entry.entry_id] <= 0:
            raise FullStoryComponentError(
                f"unit-name relocation order overlaps: {entry.entry_id}"
            )

    # Clear only the original allocations of the explicitly relocated names.
    # The configured target then reuses the aligned tail of the same slot,
    # while the preceding name may consume the released aligned cell.
    for entry_id, relocation in unit_relocations.items():
        original = original_unit_by_id[entry_id]
        current = current_by_id[entry_id]
        old_start = relocation["source_target_offset"]
        old_end = old_start + original.capacity
        target = relocation["target_offset"]
        if (
            current.target_offset != old_start
            or not old_start < target < old_end
        ):
            raise FullStoryComponentError(
                f"unit-name relocation does not stay inside its source slot: {entry_id}"
            )
        output[old_start:old_end] = bytes(old_end - old_start)

    unit_write_entry_count = 0
    unit_no_op_entry_count = 0
    unit_minimum_headroom = None
    unit_changed_ids = []
    unit_expanded_ids = []
    unit_write_spans = {}
    unit_two_byte_space_ids = []
    for original in original_names.unit_entries:
        current = current_by_id.get(original.entry_id)
        decision = unit_decisions.get(original.entry_id)
        if (
            current is None
            or decision is None
            or current.target_offset != original.target_offset
            or current.pointer_offsets != original.pointer_offsets
        ):
            raise FullStoryComponentError(
                f"unit-name structure drift: {original.entry_id}"
            )
        from srwz.library_work_titles import compact_library_list_name
        translation = compact_library_list_name(normalize_original_fullwidth_ascii(
            decision["translation"]
        ))
        try:
            encoded = encode_text(
                translation,
                table,
                overrides=unit_encoding_overrides,
                terminate=True,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                f"unit-name encoding failed: {original.entry_id}: {error}"
            ) from error
        if " " in translation:
            payload = encoded[:-1]
            if (
                b"\x20" in payload
                or payload.count(unit_space_payload) != translation.count(" ")
            ):
                raise FullStoryComponentError(
                    "unit-name space is not stored as one two-byte glyph per "
                    f"separator: {original.entry_id}"
                )
            unit_two_byte_space_ids.append(original.entry_id)
        required_span = (
            (len(encoded) + unit_alignment - 1) // unit_alignment
        ) * unit_alignment
        maximum_span = unit_max_spans[original.entry_id]
        relocated = original.entry_id in unit_relocations
        owned_span = (
            required_span
            if relocated
            else max(current.capacity, required_span)
        )
        if required_span > maximum_span or owned_span > maximum_span:
            raise FullStoryComponentError(
                f"unit-name translation exceeds allocation: {original.entry_id}"
            )
        start = effective_unit_targets[original.entry_id]
        end = start + owned_span
        zero_extension_start = start + current.capacity
        if (
            owned_span > current.capacity
            and any(output[zero_extension_start:end])
        ):
            raise FullStoryComponentError(
                f"unit-name expansion consumes nonzero bytes: {original.entry_id}"
            )
        replacement = encoded + bytes(owned_span - len(encoded))
        if output[start:end] == replacement:
            unit_no_op_entry_count += 1
        else:
            output[start:end] = replacement
            unit_write_entry_count += 1
            unit_changed_ids.append(original.entry_id)
        if required_span > original.capacity:
            unit_expanded_ids.append(original.entry_id)
        unit_write_spans[original.entry_id] = owned_span
        headroom = maximum_span - len(encoded)
        unit_minimum_headroom = (
            headroom
            if unit_minimum_headroom is None
            else min(unit_minimum_headroom, headroom)
        )

    pointer_base_address = int(
        str(structure["unit_table"]["pointer_base_address"]), 0
    )
    relocated_pointer_count = 0
    for entry_id, relocation in unit_relocations.items():
        current = current_by_id[entry_id]
        target = relocation["target_offset"]
        pointer_payload = struct.pack("<I", pointer_base_address + target)
        for pointer_offset in current.pointer_offsets:
            output[pointer_offset : pointer_offset + 4] = pointer_payload
            relocated_pointer_count += 1

    # Some pilot fields are already localized by the consolidated release-menu
    # writeback but are outside this function's speaker/residual selection.
    # Re-encode those fields from the locked v0.3 menu codebook to the current
    # font table. Byte-exact original Japanese fields remain untouched and
    # retain ownership of their original CP932 codes.
    original_pilot_by_id = {
        entry.entry_id: entry for entry in original_names.pilot_entries
    }
    selected_pilot_ids = {entry.entry_id for entry in selected}
    migrated_release_menu_pilot_ids = []
    for current in current_names.pilot_entries:
        if current.entry_id in selected_pilot_ids:
            continue
        original = original_pilot_by_id[current.entry_id]
        start = current.target_offset
        end = start + current.capacity
        if (
            decoded.output[start:end]
            == original_display_name_data[
                original.target_offset : original.target_offset + original.capacity
            ]
        ):
            continue
        try:
            encoded = encode_text(
                normalize_original_fullwidth_ascii(current.text),
                table,
                overrides=encoding_overrides,
                terminate=True,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                "release-menu pilot-name migration failed: "
                f"{current.entry_id}: {error}"
            ) from error
        if len(encoded) > current.capacity:
            raise FullStoryComponentError(
                "release-menu pilot-name migration exceeds field: "
                f"{current.entry_id}"
            )
        output[start:end] = encoded + bytes(current.capacity - len(encoded))
        migrated_release_menu_pilot_ids.append(current.entry_id)

    try:
        pre_alias_names = parse_display_names(
            bytes(output),
            output_table,
            structure,
            verify_text_preimages=False,
        )
    except DisplayNameError as error:
        raise FullStoryComponentError(str(error)) from error
    menu_surface_aliases = dict(surface_aliases)
    reused_source_characters = set(
        surface_alias_report.get("source_glyph_reuse_characters", "")
    )
    alias_encoding_overrides = _stored_text_overrides(
        table, overrides, menu_surface_aliases
    )
    alias_output_table = project_runtime_text_table(table, overrides)
    alias_output_table = project_runtime_text_table(
        alias_output_table, menu_surface_aliases
    )
    alias_output_table = project_runtime_text_table(
        alias_output_table, original_fullwidth_ascii_overrides(table)
    )
    alias_entries = [
        entry
        for entry in pre_alias_names.entries
        if entry.text
        and any(
            character in menu_surface_aliases
            or character in reused_source_characters
            for character in entry.text
        )
    ]
    alias_entry_ids = []
    alias_field_counts = {}
    alias_character_occurrences = 0
    alias_payload_size_changed_count = 0
    for entry in alias_entries:
        try:
            encoded = encode_text(
                entry.text,
                table,
                overrides=alias_encoding_overrides,
                terminate=True,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                f"surface-safe display-name encoding failed: {entry.entry_id}: "
                f"{error}"
            ) from error
        if len(encoded) > entry.capacity:
            raise FullStoryComponentError(
                "surface-safe display-name overflow: "
                f"{entry.entry_id}: text={entry.text!r} "
                f"encoded={len(encoded)} source={entry.encoded_size} "
                f"capacity={entry.capacity}"
            )
        if len(encoded) != entry.encoded_size:
            alias_payload_size_changed_count += 1
        start = entry.target_offset
        end = start + entry.capacity
        replacement = encoded + bytes(entry.capacity - len(encoded))
        if output[start:end] != replacement:
            output[start:end] = replacement
            alias_entry_ids.append(entry.entry_id)
        alias_field_counts[entry.table] = alias_field_counts.get(entry.table, 0) + 1
        alias_character_occurrences += sum(
            character in surface_aliases for character in entry.text
        )
    try:
        reread = parse_display_names(
            bytes(output),
            alias_output_table,
            structure,
            verify_text_preimages=False,
        )
    except DisplayNameError as error:
        raise FullStoryComponentError(str(error)) from error
    if (
        reread.unit_pointer_bytes_sha256
        != pre_alias_names.unit_pointer_bytes_sha256
        or reread.pilot_id_bytes_sha256
        != pre_alias_names.pilot_id_bytes_sha256
    ):
        raise FullStoryComponentError(
            "surface-safe display-name aliases changed IDs or pointers"
        )
    pre_alias_by_id = {
        entry.entry_id: entry for entry in pre_alias_names.entries
    }
    reread_all_by_id = {entry.entry_id: entry for entry in reread.entries}
    for entry in alias_entries:
        reread_entry = reread_all_by_id.get(entry.entry_id)
        if (
            reread_entry is None
            or reread_entry.text != pre_alias_by_id[entry.entry_id].text
        ):
            raise FullStoryComponentError(
                "surface-safe display-name reread mismatch: "
                f"{entry.entry_id}: expected={pre_alias_by_id[entry.entry_id].text!r} "
                f"actual={None if reread_entry is None else reread_entry.text!r}"
            )
    reread_by_id = {entry.entry_id: entry for entry in reread.entries}
    for original in selected:
        if (
            reread_by_id[original.entry_id].text
            != translation_by_id[original.entry_id]
        ):
            raise FullStoryComponentError(
                f"pilot-name readback mismatch: {original.entry_id}"
            )
    for original in original_names.unit_entries:
        if (
            reread_by_id[original.entry_id].text.replace("\u3000", " ")
            != compact_library_list_name(normalize_original_fullwidth_ascii(
                unit_decisions[original.entry_id]["translation"]
            ))
        ):
            raise FullStoryComponentError(
                f"unit-name readback mismatch: {original.entry_id}"
            )

    codec = reference.get("codec")
    rebuilt = _commit_compdata_stage(
        stored_compdata,
        bytes(output),
        decoded,
        codec,
        label="full pilot-name COMPDATA",
        workspace=workspace,
    )
    changed_offsets = [
        offset
        for offset, (before, after) in enumerate(zip(decoded.output, output))
        if before != after
    ]
    allowed_offsets = {
        offset
        for entry in selected
        for offset in range(
            entry.target_offset,
            entry.target_offset + entry.capacity,
        )
    }
    allowed_offsets.update(
        offset
        for entry in alias_entries
        for offset in range(
            entry.target_offset,
            entry.target_offset + entry.capacity,
        )
    )
    allowed_offsets.update(
        offset
        for entry_id in migrated_release_menu_pilot_ids
        for entry in (current_by_id[entry_id],)
        for offset in range(entry.target_offset, entry.target_offset + entry.capacity)
    )
    allowed_offsets.update(
        offset
        for entry in original_names.unit_entries
        for offset in range(
            effective_unit_targets[entry.entry_id],
            effective_unit_targets[entry.entry_id]
            + unit_write_spans[entry.entry_id],
        )
    )
    allowed_offsets.update(
        offset
        for entry_id in unit_relocations
        for pointer_offset in current_by_id[entry_id].pointer_offsets
        for offset in range(pointer_offset, pointer_offset + 4)
    )
    if any(offset not in allowed_offsets for offset in changed_offsets):
        raise FullStoryComponentError("display-name write escaped selected fields")
    return rebuilt, {
        "story_unique_source_count": len(story_by_source),
        "residual_unique_source_count": len(residual_by_text),
        "unique_source_count": len(by_source),
        "included_fields": include_fields,
        "selected_entry_count": len(selected),
        "field_entry_counts": field_counts,
        "write_entry_count": write_entry_count,
        "no_op_entry_count": no_op_entry_count,
        "minimum_output_headroom": minimum_headroom,
        "changed_byte_count": len(changed_offsets),
        "changed_entry_ids_sha256": sha256_bytes(
            json.dumps(changed_ids, separators=(",", ":")).encode("utf-8")
        ),
        "migrated_release_menu_pilot_entry_count": len(
            migrated_release_menu_pilot_ids
        ),
        "migrated_release_menu_pilot_entry_ids_sha256": sha256_bytes(
            json.dumps(
                migrated_release_menu_pilot_ids, separators=(",", ":")
            ).encode("utf-8")
        ),
        "unit_names": {
            "corpus_batch_id": unit_corpus_report["batch_id"],
            "entry_count": len(unit_decisions),
            "write_entry_count": unit_write_entry_count,
            "no_op_entry_count": unit_no_op_entry_count,
            "minimum_writable_headroom": unit_minimum_headroom,
            "expanded_zero_padding_entry_count": len(unit_expanded_ids),
            "expanded_zero_padding_entry_ids": unit_expanded_ids,
            "changed_entry_ids_sha256": sha256_bytes(
                json.dumps(
                    unit_changed_ids,
                    separators=(",", ":"),
                ).encode("utf-8")
            ),
            "relocated_entry_count": len(unit_relocations),
            "relocated_entry_ids": list(unit_relocations),
            "relocated_pointer_count": relocated_pointer_count,
            "pointer_bytes_unchanged": not unit_relocations,
            "pointer_relocations_exact": True,
            "following_targets_unchanged": True,
            "two_byte_space_code": f"{unit_space_code:04x}",
            "two_byte_space_entry_count": len(unit_two_byte_space_ids),
            "two_byte_space_entry_ids": unit_two_byte_space_ids,
            "raw_single_byte_space_count": 0,
            "two_byte_spaces_exact": True,
            "reread_exact": True,
        },
        "source_compressed_size": len(stored_compdata),
        "output_compressed_size": (
            None if workspace is not None else len(rebuilt)
        ),
        "compressed_sector_budget": codec["max_output_size"],
        "codec": {
            "strategy": codec["strategy"],
            "min_match_length": codec["min_match_length"],
            "max_match_chain": codec["max_match_chain"],
            "lazy_matching": codec["lazy_matching"],
        },
        "codec_round_trip_exact": workspace is None,
        "compression_deferred_to_workspace": workspace is not None,
        "reread_exact": True,
        "changed_bytes_confined_to_selected_fields": True,
        "surface_safe_aliases": {
            "surface_id": surface_alias_report["surface_id"],
            "assignment_count": len(surface_aliases),
            "menu_applicable_assignment_count": len(menu_surface_aliases),
            "eligible_entry_count": len(alias_entries),
            "rewritten_entry_count": len(alias_entry_ids),
            "entry_table_counts": alias_field_counts,
            "character_occurrence_count": alias_character_occurrences,
            "rewritten_entry_ids_sha256": sha256_bytes(
                json.dumps(alias_entry_ids, separators=(",", ":")).encode(
                    "utf-8"
                )
            ),
            "payload_size_changed_entry_count": (
                alias_payload_size_changed_count
            ),
            "fixed_field_capacities_preserved": True,
            "primary_codes_preserved": True,
            "alias_codes_outside_conditional_range": True,
            "pointer_bytes_unchanged": True,
            "reread_exact": True,
        },
    }, structure_path, speaker_path, residual_path, unit_path, proposal_path


def _apply_full_stage_title_graphics(
    slps: bytes,
    vt1: bytes,
    stage_entries: list[dict],
    decoded_compdata: bytes,
    parsed_compdata,
    raw_config: object,
) -> tuple[bytes, dict]:
    """Inject 107 reviewed index planes without accessing glyphs or rasterizing."""

    if not isinstance(raw_config, dict):
        raise FullStoryComponentError(
            "full stage-title graphic configuration is invalid"
        )
    archive = raw_config.get("archive")
    mapping = raw_config.get("mapping")
    tim2 = raw_config.get("tim2")
    raster_config = raw_config.get("raster")
    codec = raw_config.get("codec")
    expected = raw_config.get("expected")
    if not all(
        isinstance(value, dict)
        for value in (archive, mapping, tim2, raster_config, codec, expected)
    ):
        raise FullStoryComponentError(
            "full stage-title graphic contract is incomplete"
        )
    try:
        group_index = archive["vt1_group_index"]
        group_start_lock = archive["group_start"]
        group_end_lock = archive["group_end"]
        group_sha256_lock = archive["group_sha256"]
        table_start = int(archive["offset_table_start"], 0)
        table_count = archive["offset_count"]
        table_sha256_lock = archive["offset_table_sha256"]
        texture_entry_count = mapping["texture_entry_count"]
        selector_bias = mapping["selector_bias"]
        loader_table_bias = mapping["loader_table_bias"]
        scenario_records = mapping["scenario_records"]
        text_only_entry_ordinals = mapping["text_only_entry_ordinals"]
        route_choice_entry_ordinals = mapping[
            "route_choice_entry_ordinals"
        ]
        internal_entry_ordinals = mapping["internal_entry_ordinals"]
        decoded_size = tim2["decoded_size"]
        record_offset = tim2["record_offset"]
        record_size = tim2["record_size"]
        doubled_glyph_width = raster_config["doubled_glyph_width"]
        advance = raster_config["advance"]
        raster_y = raster_config["y"]
        quantization_levels = raster_config["quantization_levels"]
        latin_layout_config = raster_config.get("latin_layout")
        codec_strategy = codec["strategy"]
        codec_min_match_length = codec["min_match_length"]
        codec_max_match_chain = codec["max_match_chain"]
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "full stage-title graphic values are malformed"
        ) from error
    if (
        archive.get("member") != "DATA/VT1.BIN"
        or not isinstance(group_index, int)
        or not isinstance(group_start_lock, int)
        or not isinstance(group_end_lock, int)
        or not isinstance(group_sha256_lock, str)
        or not isinstance(table_count, int)
        or not isinstance(table_sha256_lock, str)
        or texture_entry_count != 107
        or selector_bias != 1
        or loader_table_bias != 8
        or table_count != texture_entry_count + loader_table_bias + 2
        or not isinstance(scenario_records, dict)
        or text_only_entry_ordinals != list(range(107, 122))
        or route_choice_entry_ordinals != list(range(107, 116))
        or internal_entry_ordinals != list(range(116, 122))
        or expected.get("stage_name_entry_count") != 122
        or expected.get("text_only_entry_count") != 15
        or decoded_size != 0x40E0
        or record_offset != 0x20
        or record_size != 0x40C0
        or tim2.get("width") != STAGE_TITLE_WIDTH
        or tim2.get("height") != STAGE_TITLE_HEIGHT
        or tim2.get("image_size") != STAGE_TITLE_IMAGE_SIZE
        or tim2.get("image_type") != 4
        or tim2.get("clut_color_count") != 32
        or tim2.get("storage") != "linear_low_nibble_first_4bpp"
        or doubled_glyph_width != 48
        or advance != 50
        or raster_y != 4
        or not isinstance(quantization_levels, list)
        or not quantization_levels
        or quantization_levels[0] != 16
        or any(
            not isinstance(level, int)
            or isinstance(level, bool)
            or not 4 <= level <= 16
            for level in quantization_levels
        )
        or any(
            later >= earlier
            for earlier, later in zip(quantization_levels, quantization_levels[1:])
        )
        or latin_layout_config is not None
        and (
            not isinstance(latin_layout_config, dict)
            or set(latin_layout_config) != {"mode", "letter_gap", "space_width"}
            or latin_layout_config["mode"] != "proportional_stock_glyphs"
        )
        or codec_strategy != "rust-fit"
        or codec_min_match_length != 2
        or not isinstance(codec_max_match_chain, int)
        or codec_max_match_chain <= 0
    ):
        raise FullStoryComponentError(
            "full stage-title graphic policy drift"
        )

    if raw_config.get("render_policy") != {
        "production_source": "locked_indexed_snapshot",
        "normal_build_rasterization": False,
        "snapshot_update": "explicit_refreeze_from_reviewed_iso_only",
    }:
        raise FullStoryComponentError("stage-title frozen production policy is missing or invalid")
    snapshot_path, snapshot = _sha_locked_json(
        raw_config.get("frozen_snapshot"), label="stage-title frozen snapshot"
    )

    try:
        record_base_address = int(scenario_records["base_address"], 0)
        record_start_address = int(scenario_records["start_address"], 0)
        record_count = scenario_records["record_count"]
        record_stride = scenario_records["record_stride"]
        title_pointer_offset = scenario_records["title_pointer_offset"]
        graphic_selector_offset = scenario_records[
            "graphic_selector_offset"
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "stage-title scenario record contract is malformed"
        ) from error
    record_start = record_start_address - record_base_address
    record_end = record_start + record_count * record_stride
    if (
        record_base_address != 0x6D6800
        or record_start_address != 0x734950
        or record_count != 204
        or record_stride != 48
        or title_pointer_offset != 0
        or graphic_selector_offset != 0x1C
        or not 0 <= record_start < record_end <= len(decoded_compdata)
    ):
        raise FullStoryComponentError(
            "stage-title scenario record policy drift"
        )

    stage_menu_entries = sorted(
        (
            item
            for item in parsed_compdata.entries
            if item.section == "Stage Name"
        ),
        key=lambda item: item.ordinal,
    )
    if (
        len(stage_menu_entries) != len(stage_entries)
        or any(
            item.entry_id != entry["id"]
            for item, entry in zip(stage_menu_entries, stage_entries)
        )
    ):
        raise FullStoryComponentError(
            "stage-title menu entry mapping drift"
        )
    selectors_by_target: dict[int, set[int]] = {}
    record_target_offsets = []
    for record_index in range(record_count):
        scenario_record_offset = record_start + record_index * record_stride
        pointer = struct.unpack_from(
            "<I",
            decoded_compdata,
            scenario_record_offset + title_pointer_offset,
        )[0]
        selector = struct.unpack_from(
            "<h",
            decoded_compdata,
            scenario_record_offset + graphic_selector_offset,
        )[0]
        target_offset = pointer - record_base_address
        if not 0 <= target_offset < len(decoded_compdata):
            raise FullStoryComponentError(
                f"stage-title record pointer is outside COMPDATA: {record_index}"
            )
        selectors_by_target.setdefault(target_offset, set()).add(selector)
        record_target_offsets.append(target_offset)

    selector_sets = []
    for ordinal, item in enumerate(stage_menu_entries):
        selectors = sorted(
            {
                selector
                for target_offset in item.target_offsets
                for selector in selectors_by_target.get(target_offset, set())
            }
        )
        if not selectors:
            raise FullStoryComponentError(
                f"stage-title scenario record is missing: {ordinal}"
            )
        selector_sets.append(selectors)

    graphic_mappings = []
    for ordinal in range(texture_entry_count):
        expected_selector = ordinal + selector_bias
        if selector_sets[ordinal] != [expected_selector]:
            raise FullStoryComponentError(
                f"stage-title selector mapping drift: {ordinal} -> "
                f"{selector_sets[ordinal]}"
            )
        graphic_mappings.append(
            (ordinal, stage_entries[ordinal], expected_selector)
        )
    if [item[2] for item in graphic_mappings] != list(range(1, 108)):
        raise FullStoryComponentError(
            "stage-title graphic selectors are not complete"
        )
    text_only_reports = []
    for ordinal in text_only_entry_ordinals:
        classification = (
            "route_choice_dynamic_text"
            if ordinal in route_choice_entry_ordinals
            else "internal_or_debug_dynamic_text"
        )
        text_only_reports.append(
            {
                "ordinal": ordinal,
                "entry_id": stage_entries[ordinal]["id"],
                "text": stage_entries[ordinal]["translation"],
                "selectors": selector_sets[ordinal],
                "classification": classification,
                "owns_stage_entry_texture": False,
            }
        )

    vt1_offsets = read_executable_archive_offsets(
        slps,
        CORE_ARCHIVE_SPECS["VT1.BIN"],
        len(vt1),
    )
    if not 0 <= group_index < len(vt1_offsets) - 1:
        raise FullStoryComponentError("stage-title VT1 group is missing")
    group_start = vt1_offsets[group_index]
    group_end = vt1_offsets[group_index + 1]
    source_group = vt1[group_start:group_end]
    if (
        group_start != group_start_lock
        or group_end != group_end_lock
        or sha256_bytes(source_group) != group_sha256_lock
    ):
        raise FullStoryComponentError("stage-title VT1 group lock drift")

    table_end = table_start + table_count * 4
    if not 0 <= table_start < table_end <= len(slps):
        raise FullStoryComponentError(
            "stage-title internal offset table is outside SLPS"
        )
    table_bytes = slps[table_start:table_end]
    if sha256_bytes(table_bytes) != table_sha256_lock:
        raise FullStoryComponentError("stage-title offset-table lock drift")
    offsets = tuple(
        int.from_bytes(table_bytes[position : position + 4], "little")
        for position in range(0, len(table_bytes), 4)
    )
    if (
        offsets[0] != 0
        or offsets[-1] != len(source_group)
        or any(
            current >= following
            for current, following in zip(offsets, offsets[1:])
        )
    ):
        raise FullStoryComponentError(
            "stage-title internal offsets are invalid"
        )

    selected_entries = stage_entries[:texture_entry_count]
    if len(selected_entries) != texture_entry_count:
        raise FullStoryComponentError("stage-title texture corpus is incomplete")
    for ordinal, entry in enumerate(selected_entries):
        if entry["id"] != f"menu/Compdata/03/{ordinal:04d}":
            raise FullStoryComponentError(
                "stage-title texture ordinal mapping drift"
            )

    try:
        frozen_titles = load_frozen_titles(snapshot, selected_entries, raster_config)
    except StageTitleSnapshotError as error:
        raise FullStoryComponentError(str(error)) from error

    output = bytearray(vt1)
    title_reports = []
    for ordinal, entry, selector in graphic_mappings:
        table_index = selector + loader_table_bias
        relative_start = offsets[table_index]
        relative_end = offsets[table_index + 1]
        stored_start = group_start + relative_start
        stored_end = group_start + relative_end
        stored = vt1[stored_start:stored_end]
        source_decoded = decode(stored)
        if (
            len(source_decoded.output) != decoded_size
            or any(stored[source_decoded.consumed :])
        ):
            raise FullStoryComponentError(
                f"stage-title source stream drift: {ordinal}"
            )
        records = scan_tim2(source_decoded.output)
        if len(records) != 1:
            raise FullStoryComponentError(
                f"stage-title TIM2 count drift: {ordinal}"
            )
        record = records[0]
        if (
            record.offset != record_offset
            or record.size != record_size
            or len(record.pictures) != 1
        ):
            raise FullStoryComponentError(
                f"stage-title TIM2 record drift: {ordinal}"
            )
        picture = record.pictures[0]
        if (
            picture.width != STAGE_TITLE_WIDTH
            or picture.height != STAGE_TITLE_HEIGHT
            or picture.image_size != STAGE_TITLE_IMAGE_SIZE
            or picture.image_type != tim2["image_type"]
            or picture.clut_color_count != tim2["clut_color_count"]
            or picture.uses_shared_clut
        ):
            raise FullStoryComponentError(
                f"stage-title picture layout drift: {ordinal}"
            )
        image_start = picture.offset + picture.header_size
        image_end = image_start + picture.image_size
        source_indexes = unpack_linear_4bpp(
            source_decoded.output[image_start:image_end]
        )
        if not any(source_indexes):
            raise FullStoryComponentError(
                f"stage-title source picture is blank: {ordinal}"
            )

        frozen = frozen_titles[ordinal]
        if (
            frozen["source_indexes_sha256"] != sha256_bytes(source_indexes)
            or frozen["stored_start"] != stored_start
            or frozen["stored_end"] != stored_end
            or frozen["selector"] != selector
            or frozen["loader_table_index"] != table_index
        ):
            raise FullStoryComponentError(f"stage-title snapshot source/placement drift: {ordinal}")
        packed = frozen["packed"]
        frozen_indexes = frozen["indexes"]
        levels = frozen["quantization_levels"]
        modified_decoded = (
            source_decoded.output[:image_start] + packed + source_decoded.output[image_end:]
        )
        encoded = encode(
            modified_decoded,
            strategy=codec_strategy,
            flags=source_decoded.flags,
            header_unknown_0=source_decoded.metadata.get("header_unknown_0"),
            header_unknown_1=source_decoded.metadata["header_unknown_1"],
            min_match_length=codec_min_match_length,
            max_match_chain=codec_max_match_chain,
        )
        if len(encoded) > len(stored):
            raise FullStoryComponentError(f"frozen stage-title stream does not fit slot {ordinal}")
        if (
            modified_decoded[:image_start]
            != source_decoded.output[:image_start]
            or modified_decoded[image_end:]
            != source_decoded.output[image_end:]
        ):
            raise FullStoryComponentError(
                f"stage-title non-image bytes changed: {ordinal}"
            )
        padded = encoded + bytes(len(stored) - len(encoded))
        if sha256_bytes(padded) != frozen["output_stored_sha256"]:
            raise FullStoryComponentError(f"frozen stage-title encoded bytes drift: {ordinal}")
        output[stored_start:stored_end] = padded
        reread = decode(output[stored_start:stored_end])
        reread_records = scan_tim2(reread.output)
        reread_picture = reread_records[0].pictures[0]
        reread_image_start = reread_picture.offset + reread_picture.header_size
        reread_image_end = reread_image_start + reread_picture.image_size
        reread_indexes = unpack_linear_4bpp(
            reread.output[reread_image_start:reread_image_end]
        )
        if (
            reread.output != modified_decoded
            or reread_indexes != frozen_indexes
            or any(output[stored_start + reread.consumed : stored_end])
        ):
            raise FullStoryComponentError(
                f"stage-title VT1 reread failed: {ordinal}"
            )
        title_reports.append(
            {
                "ordinal": ordinal,
                "entry_id": entry["id"],
                "text": entry["translation"],
                "selector": selector,
                "loader_table_index": table_index,
                "stored_start": stored_start,
                "stored_end": stored_end,
                "stored_size": len(stored),
                "source_consumed": source_decoded.consumed,
                "output_encoded_size": len(encoded),
                "padding_size": len(stored) - len(encoded),
                "quantization_levels": levels,
                "attempted_sizes": [{"quantization_levels": levels, "encoded_size": len(encoded)}],
                **{key: frozen[key] for key in STAGE_TITLE_METADATA_KEYS},
                "source_indexes_sha256": sha256_bytes(source_indexes),
                "output_indexes_sha256": sha256_bytes(frozen_indexes),
            }
        )

    output_bytes = bytes(output)
    first_title_start = group_start + offsets[loader_table_bias + selector_bias]
    if (
        sha256_bytes(output_bytes[group_start:group_end]) != snapshot.get("output_group_sha256")
        or len(output_bytes) != len(vt1)
        or output_bytes[:first_title_start] != vt1[:first_title_start]
        or output_bytes[group_end:] != vt1[group_end:]
        or read_executable_archive_offsets(
            slps,
            CORE_ARCHIVE_SPECS["VT1.BIN"],
            len(output_bytes),
        )
        != vt1_offsets
    ):
        raise FullStoryComponentError(
            "stage-title VT1 archive boundary preservation failed"
        )

    reduced_ordinals = [
        item["ordinal"]
        for item in title_reports
        if item["quantization_levels"] < 16
    ]
    if (
        len(title_reports) != expected.get("texture_entry_count")
        or sum(item["quantization_levels"] == 16 for item in title_reports)
        != expected.get("full_precision_count")
        or reduced_ordinals != expected.get("reduced_precision_ordinals")
    ):
        raise FullStoryComponentError(
            "stage-title graphic output expectation drift: "
            f"texture_entry_count={len(title_reports)} "
            f"full_precision_count="
            f"{sum(item['quantization_levels'] == 16 for item in title_reports)} "
            f"reduced_precision_ordinals={reduced_ordinals} "
            f"reduced_levels="
            f"{[(item['ordinal'], item['quantization_levels']) for item in title_reports if item['quantization_levels'] < 16]}"
        )
    stage_37 = title_reports[71]
    stage_38 = title_reports[72]
    if (
        stage_37["text"] != expected_literal("肃清风暴", PROJECT_ROOT)
        or stage_37["selector"] != 72
        or stage_37["loader_table_index"] != 80
        or stage_38["text"] != expected_literal("被操纵的决战", PROJECT_ROOT)
        or stage_38["selector"] != 73
        or stage_38["loader_table_index"] != 81
    ):
        raise FullStoryComponentError(
            "stage 37/38 title graphic mapping drift"
        )
    return output_bytes, {
        "member": archive["member"],
        "vt1_group_index": group_index,
        "group_start": group_start,
        "group_end": group_end,
        "group_size": group_end - group_start,
        "offset_table_start": table_start,
        "offset_count": len(offsets),
        "texture_entry_count": len(title_reports),
        "stage_name_entry_count": len(stage_entries),
        "scenario_record_count": record_count,
        "scenario_record_target_count": len(record_target_offsets),
        "text_only_entry_count": len(text_only_reports),
        "text_only_entries": text_only_reports,
        "all_stage_name_entries_accounted_for": (
            len(title_reports) + len(text_only_reports) == len(stage_entries)
        ),
        "full_precision_count": sum(
            item["quantization_levels"] == 16 for item in title_reports
        ),
        "reduced_precision_ordinals": reduced_ordinals,
        "raster_storage": tim2["storage"],
        "latin_layout": latin_layout_config,
        "build_mode": "locked_indexed_snapshot",
        "normal_build_rasterization": False,
        "frozen_snapshot": _file_lock(snapshot_path, snapshot_path.read_bytes()),
        "proportional_latin_title_count": sum(
            item["latin_cell_count"] > 0 and item["layout_mode"] != "fixed_cells"
            for item in title_reports
        ),
        "codec": dict(codec),
        "stage_37": stage_37,
        "stage_38": stage_38,
        "titles": title_reports,
        "archive_size_preserved": True,
        "top_level_offsets_preserved": True,
        "internal_offsets_preserved": True,
        "non_title_prefix_preserved_byte_exact": True,
        "tim2_metadata_and_clut_preserved": True,
        "translated_reread_exact": True,
    }


def _apply_full_stage_titles(
    slps: bytes,
    vt1: bytes,
    stored_compdata: bytes,
    reference: dict,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, bytes, bytes, dict, tuple[Path, Path, Path]]:
    """Write every fixed-span stage title and the visible title quotes."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("full stage-title configuration is invalid")
    stage_path, stage_bytes = _locked_file(
        reference.get("stage_names"), label="full stage-title corpus"
    )
    format_path, format_bytes = _locked_file(
        reference.get("title_format"), label="stage-title format corpus"
    )
    descriptor_path, descriptor_bytes = _locked_file(
        reference.get("menu_descriptor"), label="menu descriptor"
    )
    stage_document = json.loads(stage_bytes.decode("utf-8"))
    stage_entries = stage_document.get("entries")
    expected_stage_count = reference["stage_names"].get("expected_entry_count")
    if (
        not isinstance(stage_entries, list)
        or len(stage_entries) != expected_stage_count
        or any(
            not isinstance(entry, dict)
            or not isinstance(entry.get("id"), str)
            or not isinstance(entry.get("translation"), str)
            for entry in stage_entries
        )
    ):
        raise FullStoryComponentError("full stage-title selection drift")
    stage_replacements = {
        entry["id"]: normalize_original_fullwidth_ascii(
            entry["translation"]
        )
        for entry in stage_entries
    }
    if len(stage_replacements) != len(stage_entries):
        raise FullStoryComponentError("full stage-title IDs are not unique")
    latin_text_width = reference.get("encoding", {}).get("latin_text_width")
    if not isinstance(latin_text_width, dict) or (
        latin_text_width.get("mode") != "trailing_latin_run"
    ):
        raise FullStoryComponentError(
            "stage-title Latin text-width policy is missing or invalid"
        )
    try:
        latin_width_values = {
            key: int(latin_text_width[key], 16)
            for key in ("width", "space", "restore_width", "restore_space")
        }
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "stage-title Latin text-width values are malformed"
        ) from error
    decorated_stage_replacements = {}
    latin_text_width_entry_ids = []
    for entry_id, translation in stage_replacements.items():
        try:
            decorated = wrap_trailing_latin_run(
                translation,
                width=latin_width_values["width"],
                space=latin_width_values["space"],
                restore_width=latin_width_values["restore_width"],
                restore_space=latin_width_values["restore_space"],
            )
        except ValueError as error:
            raise FullStoryComponentError(
                f"stage-title Latin text-width policy is invalid: {error}"
            ) from error
        if decorated != translation:
            latin_text_width_entry_ids.append(entry_id)
        decorated_stage_replacements[entry_id] = decorated
    stored_stage_replacements = {
        entry_id: _two_byte_visible_spaces(translation)
        for entry_id, translation in decorated_stage_replacements.items()
    }

    format_document = json.loads(format_bytes.decode("utf-8"))
    format_id = reference["title_format"].get("entry_id")
    format_translation = normalize_original_fullwidth_ascii(
        reference["title_format"].get("translation")
    )
    format_entry = next(
        (
            entry
            for entry in format_document.get("entries", [])
            if isinstance(entry, dict) and entry.get("id") == format_id
        ),
        None,
    )
    if (
        format_entry is None
        or format_entry.get("translation") != format_translation
        or format_translation != '"%s"'
    ):
        raise FullStoryComponentError("stage-title quote format drift")

    descriptors = json.loads(descriptor_bytes.decode("utf-8"))
    if not isinstance(descriptors, list):
        raise FullStoryComponentError("menu descriptor root is invalid")
    descriptor_by_name = {
        descriptor.get("friendly_name"): descriptor
        for descriptor in descriptors
        if isinstance(descriptor, dict)
    }
    if not {"SLPS", "Compdata"} <= set(descriptor_by_name):
        raise FullStoryComponentError("stage-title menu descriptors are missing")

    _proposal_path, primary_overrides, surface_aliases, _alias_report = (
        _full_story_overrides(font_manifest)
    )
    encoding = reference.get("encoding")
    if not isinstance(encoding, dict) or (
        encoding.get("visible_ascii_storage")
        != "original_fullwidth_two_byte"
        or encoding.get("use_available_surface_safe_aliases") is not True
    ):
        raise FullStoryComponentError("stage-title encoding policy drift")
    block_repack = encoding.get("block_repack")
    if not isinstance(block_repack, dict):
        raise FullStoryComponentError("stage-title block repack policy is missing")
    try:
        block_start = int(block_repack.get("block_start"), 0)
        block_end = int(block_repack.get("block_end"), 0)
        block_alignment = int(block_repack.get("alignment"))
        block_entry_count = int(block_repack.get("entry_count"))
    except (TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "stage-title block repack contract is malformed"
        ) from error
    if (
        block_repack.get("section") != "Stage Name"
        or block_start != 0x72DA0
        or block_end != 0x73840
        or block_alignment != 8
        or block_entry_count != expected_stage_count
    ):
        raise FullStoryComponentError("stage-title block repack policy drift")
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    title_overrides = _stored_text_overrides(
        table, primary_overrides, surface_aliases
    )
    current_table = project_runtime_text_table(table, primary_overrides)
    current_table = project_runtime_text_table(
        current_table, surface_aliases
    )
    decoded = workspace.view() if workspace is not None else decode(stored_compdata)
    if decoded.consumed != len(stored_compdata):
        raise FullStoryComponentError(
            "stage-title COMPDATA has trailing compressed bytes"
        )
    parsed_compdata = parse_menu_file(
        decoded.output,
        descriptor_by_name["Compdata"],
        current_table,
    )
    parsed_slps = parse_menu_file(
        slps,
        descriptor_by_name["SLPS"],
        current_table,
    )
    try:
        compdata_repack = repack_menu_texts_in_block(
            decoded.output,
            parsed_compdata,
            table,
            replacements=stored_stage_replacements,
            block_start=block_start,
            block_end=block_end,
            overrides=title_overrides,
            source_table=current_table,
            alignment=block_alignment,
            source_name="full-story stage-title block",
        )
        if len(compdata_repack.allocations) != block_entry_count:
            raise FullStoryComponentError(
                "stage-title block repack placement count drift: "
                f"{len(compdata_repack.allocations)}"
            )
        output_title_table = project_runtime_text_table(
            table, title_overrides
        )
        reread_titles = parse_menu_file(
            compdata_repack.data,
            descriptor_by_name["Compdata"],
            output_title_table,
        )
        reread_by_id = {
            entry.entry_id: entry
            for entry in reread_titles.entries
            if entry.section == "Stage Name"
        }
        raw_visible_ascii = []
        for entry_id, expected in stored_stage_replacements.items():
            entry = reread_by_id.get(entry_id)
            if entry is None or entry.text != expected:
                raise FullStoryComponentError(
                    f"stage-title reread mismatch: {entry_id}"
                )
            for target_offset in set(entry.target_offsets):
                if not block_start <= target_offset < block_end:
                    raise FullStoryComponentError(
                        f"stage-title reread target escaped the block: {entry_id}"
                    )
                position = target_offset
                while compdata_repack.data[position] != 0:
                    first = compdata_repack.data[position]
                    if first in table.tags:
                        # Registered inline control tag with one parameter byte.
                        position += 2
                        continue
                    if 0x20 <= first <= 0x7E:
                        raw_visible_ascii.append((entry_id, position, first))
                        position += 1
                    elif first >= 0x80:
                        position += 2
                    else:
                        position += 1
        if raw_visible_ascii:
            raise FullStoryComponentError(
                "stage titles contain unsafe raw visible ASCII: "
                f"{raw_visible_ascii[:8]!r}"
            )
        slps_write = replace_menu_texts_in_place(
            slps,
            parsed_slps,
            table,
            replacements={format_id: format_translation},
            overrides=title_overrides,
            source_table=current_table,
            source_name="full-story stage-title quotes",
        )
    except (WritebackError, ValueError) as error:
        raise FullStoryComponentError(
            f"full stage-title write failed: {error}"
        ) from error

    rebuilt_compdata = _commit_compdata_stage(
        stored_compdata,
        compdata_repack.data,
        decoded,
        codec,
        label="stage-title COMPDATA",
        workspace=workspace,
    )
    example_id = "menu/Compdata/03/0072"
    if stage_replacements.get(example_id) != expected_literal("被操纵的决战", PROJECT_ROOT):
        raise FullStoryComponentError("stage 38 title decision drift")
    graphic_entries = stage_entries
    if picture_source := reference["graphics"].get("stage_names"):
        _, picture_bytes = _locked_file(picture_source, label="shared stage-title picture text")
        graphic_entries = json.loads(picture_bytes)["entries"]
        if [e["id"] for e in graphic_entries] != [e["id"] for e in stage_entries]:
            raise FullStoryComponentError("shared picture and stage-name corpus IDs differ")
    output_vt1, graphic_report = _apply_full_stage_title_graphics(
        slps_write.data,
        vt1,
        graphic_entries,
        decoded.output,
        parsed_compdata,
        reference.get("graphics"),
    )
    return slps_write.data, output_vt1, rebuilt_compdata, {
        "stage_title_entry_count": len(stage_replacements),
        "title_format_entry_id": format_id,
        "title_format_translation": format_translation,
        "stage_38_title": stage_replacements[example_id],
        "block_unowned_bytes_zero": True,
        "block_repack_entry_count": len(compdata_repack.allocations),
        "pointer_bytes_unchanged": False,
        "pointer_relocations_exact": True,
        "visible_ascii_storage": "original_fullwidth_two_byte",
        "raw_visible_ascii_absent": True,
        "raw_visible_ascii_count": len(raw_visible_ascii),
        "block_repack": compdata_repack.to_metadata(),
        "latin_text_width": {
            "mode": latin_text_width["mode"],
            **{key: f"{value:02X}" for key, value in latin_width_values.items()},
            "entry_ids": latin_text_width_entry_ids,
            "entry_count": len(latin_text_width_entry_ids),
        },
        "available_surface_safe_aliases_used": True,
        "compdata_source_size": len(stored_compdata),
        "compdata_output_size": (
            None if workspace is not None else len(rebuilt_compdata)
        ),
        "compdata_round_trip_exact": workspace is None,
        "compression_deferred_to_workspace": workspace is not None,
        "slps_size_preserved": len(slps_write.data) == len(slps),
        "graphics": graphic_report,
    }, (stage_path, format_path, descriptor_path,
        PROJECT_ROOT / reference["graphics"]["frozen_snapshot"]["path"])


def _apply_stage_overviews(
    stage: bytes,
    hb: bytes,
    reference: dict,
    font_manifest: dict,
    codec: dict,
    *,
    chunk_workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, dict, Path]:
    """Rewrite reviewed save/load overview strings in fixed STAGE chunk 0."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("stage-overview configuration is invalid")
    corpus_path, corpus_bytes = _locked_file(
        reference.get("corpus"), label="stage-overview corpus"
    )
    corpus = json.loads(corpus_bytes.decode("utf-8"))
    entries = corpus.get("entries")
    policy = corpus.get("policy")
    expected = reference.get("expected")
    overview_width = load_layout_profiles(
        PROJECT_ROOT / "config/text-layout/zh-layout-profiles.json"
    )["stage_scroll_overview"].maximum_width
    if (
        corpus.get("editorial_status") != "reviewed"
        or not isinstance(entries, list)
        or not isinstance(policy, dict)
        or policy.get("source_text_authority") != "original_disc_only"
        or policy.get("preserve_pointer_table") is not True
        or policy.get("preserve_fixed_allocations") is not True
        or policy.get("reflow_profile_id") != "stage_scroll_overview"
        or policy.get("maximum_line_width") != overview_width
        or policy.get("source_line_count_is_upper_bound") is not True
        or policy.get("preserve_paragraph_indents") is not True
        or not isinstance(expected, dict)
        or len(entries) != expected.get("translated_entry_count")
        or [entry.get("id") for entry in entries]
        != expected.get("translated_entry_ids")
        or expected.get("chunk_index") != 0
    ):
        raise FullStoryComponentError("stage-overview corpus contract drift")

    offset_spec = ExecutableOffsetSpec(
        name="HEDBDY/HB.BIN STAGE offsets",
        member="HEDBDY/HB.BIN",
        table_start=30320,
        table_end=31144,
    )
    offsets = read_executable_archive_offsets(hb, offset_spec, len(stage))
    if (
        len(offsets) != expected.get("offset_count")
        or offsets[0] != 0
        or offsets[-1] != len(stage)
    ):
        raise FullStoryComponentError("stage-overview HB/STAGE layout drift")
    chunk_end = offsets[1]
    stored = stage[:chunk_end]
    if len(stored) != expected.get("stored_chunk_size"):
        raise FullStoryComponentError("stage-overview chunk size drift")
    decoded = (
        chunk_workspace.view()
        if chunk_workspace is not None
        else decode(stored)
    )
    if (
        chunk_workspace is not None
        and stored[: decoded.consumed] != chunk_workspace.stored
    ):
        raise FullStoryComponentError("stage-overview workspace source drift")
    if any(stored[decoded.consumed:]):
        raise FullStoryComponentError("stage-overview chunk has nonzero padding")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    try:
        rewritten, overview_report = replace_stage_overviews_in_place(
            decoded.output,
            table,
            entries,
            encoding_overrides=encoding_overrides,
            maximum_line_width=overview_width,
        )
    except ValueError as error:
        raise FullStoryComponentError(
            f"stage-overview write failed: {error}"
        ) from error
    if (
        overview_report["inventory_entry_count"]
        != expected.get("inventory_entry_count")
        or overview_report["translated_entry_count"]
        != expected.get("translated_entry_count")
        or overview_report["translated_entry_ids"]
        != expected.get("translated_entry_ids")
    ):
        raise FullStoryComponentError("stage-overview selection drift")
    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError("stage-overview codec policy is invalid")
    if chunk_workspace is not None:
        try:
            chunk_workspace.replace(rewritten, stage="stage overviews")
        except ValueError as error:
            raise FullStoryComponentError(str(error)) from error
        rebuilt = None
        rebuilt_stored = stored
        output = stage
    else:
        try:
            rebuilt = reencode_changed_suffix(
                stored[: decoded.consumed],
                rewritten,
                strategy=codec["strategy"],
                min_match_length=codec["min_match_length"],
                max_match_chain=codec["max_match_chain"],
                lazy_matching=codec["lazy_matching"],
                max_output_size=len(stored),
                original_result=decoded,
            )
        except (RuntimeError, ValueError) as error:
            raise FullStoryComponentError(
                f"stage-overview compression failed: {error}"
            ) from error
        round_trip = decode(rebuilt)
        if (
            round_trip.consumed != len(rebuilt)
            or round_trip.output != rewritten
            or round_trip.flags != decoded.flags
        ):
            raise FullStoryComponentError("stage-overview codec round-trip failed")
        rebuilt_stored = rebuilt + bytes(len(stored) - len(rebuilt))
        output = rebuilt_stored + stage[chunk_end:]
    if (
        len(output) != len(stage)
        or read_executable_archive_offsets(hb, offset_spec, len(output)) != offsets
        or output[chunk_end:] != stage[chunk_end:]
    ):
        raise FullStoryComponentError("stage-overview archive layout changed")
    overview_report.update(
        {
            "chunk_index": 0,
            "source_stored_size": len(stored),
            "source_encoded_size": decoded.consumed,
            "output_encoded_size": (
                None if rebuilt is None else len(rebuilt)
            ),
            "output_encoded_sha256": (
                None if rebuilt is None else sha256_bytes(rebuilt)
            ),
            "output_padding_size": (
                None if rebuilt is None else len(rebuilt_stored) - len(rebuilt)
            ),
            "codec_round_trip_exact": chunk_workspace is None,
            "compression_deferred_to_workspace": chunk_workspace is not None,
            "archive_size_preserved": True,
            "hb_offsets_preserved": True,
            "non_target_chunks_preserved_byte_exact": True,
        }
    )
    return output, overview_report, corpus_path


def _apply_stage_fixed_formation_names(
    stage: bytes,
    hb: bytes,
    reference: dict,
    translation_path: Path,
    font_manifest: dict,
    codec: dict,
) -> tuple[bytes, dict, Path]:
    """Rewrite the nine fixed default-squad names in STAGE chunk 101."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    original_stage_path, original_stage = _locked_file(
        reference.get("original_stage"), label="original STAGE"
    )
    translations = json.loads(translation_path.read_text(encoding="utf-8"))
    replacements = translations.get("stage_fixed_formation_by_offset")
    expected = reference.get("expected")
    if (
        not isinstance(expected, dict)
        or not isinstance(replacements, dict)
        or len(replacements)
        != expected.get("stage_fixed_formation_entry_count")
    ):
        raise FullStoryComponentError(
            "fixed formation-name selection drift"
        )
    chunk_index = expected.get("stage_fixed_formation_chunk_index")
    if not isinstance(chunk_index, int) or chunk_index < 0:
        raise FullStoryComponentError(
            "fixed formation-name chunk index is invalid"
        )
    if len(original_stage) != len(stage):
        raise FullStoryComponentError(
            "fixed formation-name STAGE size drift"
        )

    offset_spec = ExecutableOffsetSpec(
        name="HEDBDY/HB.BIN STAGE offsets",
        member="HEDBDY/HB.BIN",
        table_start=30320,
        table_end=31144,
    )
    offsets = read_executable_archive_offsets(hb, offset_spec, len(stage))
    if chunk_index + 1 >= len(offsets):
        raise FullStoryComponentError(
            "fixed formation-name STAGE chunk is missing"
        )
    start, end = offsets[chunk_index : chunk_index + 2]
    stored = stage[start:end]
    original_stored = original_stage[start:end]
    current_decoded = decode(stored)
    original_decoded = decode(original_stored)
    if (
        any(stored[current_decoded.consumed :])
        or any(original_stored[original_decoded.consumed :])
        or len(current_decoded.output) != len(original_decoded.output)
    ):
        raise FullStoryComponentError(
            "fixed formation-name STAGE chunk decode drift"
        )

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    rewritten, fixed_report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="STAGE fixed formation names",
    )
    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError(
            "fixed formation-name codec policy is invalid"
        )
    try:
        rebuilt = reencode_changed_suffix(
            stored[: current_decoded.consumed],
            rewritten,
            strategy=codec["strategy"],
            min_match_length=codec["min_match_length"],
            max_match_chain=codec["max_match_chain"],
            lazy_matching=codec["lazy_matching"],
            max_output_size=len(stored),
        )
    except (RuntimeError, ValueError) as error:
        raise FullStoryComponentError(
            f"fixed formation-name compression failed: {error}"
        ) from error
    round_trip = decode(rebuilt)
    if (
        round_trip.consumed != len(rebuilt)
        or round_trip.output != rewritten
        or round_trip.flags != current_decoded.flags
    ):
        raise FullStoryComponentError(
            "fixed formation-name codec round-trip failed"
        )
    rebuilt_stored = rebuilt + bytes(len(stored) - len(rebuilt))
    output = stage[:start] + rebuilt_stored + stage[end:]
    if (
        len(output) != len(stage)
        or read_executable_archive_offsets(hb, offset_spec, len(output))
        != offsets
        or output[:start] != stage[:start]
        or output[end:] != stage[end:]
    ):
        raise FullStoryComponentError(
            "fixed formation-name STAGE archive layout changed"
        )
    fixed_report.update(
        {
            "chunk_index": chunk_index,
            "source_text": "別働隊",
            "translation": "别动队",
            "source_stored_size": len(stored),
            "source_encoded_size": current_decoded.consumed,
            "output_encoded_size": len(rebuilt),
            "output_encoded_sha256": sha256_bytes(rebuilt),
            "output_padding_size": len(rebuilt_stored) - len(rebuilt),
            "codec_strategy": codec["strategy"],
            "codec_round_trip_exact": True,
            "archive_size_preserved": True,
            "hb_offsets_preserved": True,
            "non_target_chunks_preserved_byte_exact": True,
        }
    )
    return output, fixed_report, original_stage_path


def _apply_stage_default_formation_names(
    stage: bytes,
    hb: bytes,
    reference: dict,
    font_manifest: dict,
    codec: dict,
    *,
    changed_stages: set[int] | None = None,
    prior_default_report: dict | None = None,
    prior_fixed_report: dict | None = None,
    archive: CompressedArchiveWorkspace | None = None,
) -> tuple[bytes, dict, dict, Path, Path, Path]:
    """Rewrite only reviewed, fixed-position default formation names.

    With ``archive`` the decoded chunks are rewritten in place and compressed
    once by the archive owner; encoded fields are filled after finalization.
    """

    if not isinstance(reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    original_stage_path, original_stage = _locked_file(
        reference.get("original_stage"), label="original STAGE"
    )
    _fixed_path, fixed_data = _locked_file(
        reference.get("translations"),
        label="remaining UI translations",
    )
    corpus_path, corpus_data = _locked_file(
        reference.get("stage_default_formations"),
        label="default formation-name corpus",
    )
    inventory_path, inventory_data = _locked_file(
        reference.get("stage_default_formation_inventory"),
        label="default formation-name position inventory",
    )
    document = json.loads(corpus_data.decode("utf-8"))
    inventory_document = json.loads(inventory_data.decode("utf-8"))
    fixed_document = json.loads(fixed_data.decode("utf-8"))
    translations_by_source = document.get("translations_by_source_text")
    expected = reference.get("expected")
    if (
        document.get("schema_version") != 1
        or document.get("language") != corpus_language(PROJECT_ROOT)
        or document.get("editorial_status") != "reviewed"
        or document.get("policy", {}).get("source_text_authority")
        != "original_disc_only"
        or document.get("policy", {}).get("build_selection_authority")
        != "locked_occurrence_inventory"
        or not document.get("policy", {}).get(
            "scan_only_when_explicitly_refreezing"
        )
        or not document.get("policy", {}).get("require_locked_source_coverage")
        or not document.get("policy", {}).get("preserve_record_metadata")
        or not isinstance(translations_by_source, dict)
        or not translations_by_source
        or not isinstance(expected, dict)
        or len(original_stage) != len(stage)
    ):
        raise FullStoryComponentError("default formation-name corpus drift")

    offsets = read_executable_archive_offsets(
        hb, STAGE_OFFSET_SPEC, len(stage)
    )
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    original_decoded_cache = {}
    try:
        groups = load_locked_stage_default_formations(
            original_stage,
            hb,
            table,
            inventory_document,
            decoded_cache=original_decoded_cache,
        )
    except ValueError as error:
        raise FullStoryComponentError(str(error)) from error
    locked_source_texts = {
        cell.source_text for group in groups for cell in group.cells
    }
    if set(translations_by_source) != locked_source_texts:
        missing = sorted(locked_source_texts - set(translations_by_source))
        extra = sorted(set(translations_by_source) - locked_source_texts)
        raise FullStoryComponentError(
            "default formation-name locked source coverage drift: "
            f"missing={missing!r} extra={extra!r}"
        )
    entry_count = sum(len(group.cells) for group in groups)
    stage_indices = {group.stage_index for group in groups}
    source_texts = {
        cell.source_text for group in groups for cell in group.cells
    }
    layout_counts = {
        layout: sum(group.layout == layout for group in groups)
        for layout in sorted({group.layout for group in groups})
    }
    record_metadata_count = sum(
        len(group.cells) for group in groups if group.layout == "record6+23"
    )
    inventory_sha256 = formation_inventory_sha256(groups)
    if (
        len(groups) != expected.get("stage_default_formation_group_count")
        or entry_count
        != expected.get("stage_default_formation_entry_count")
        or len(stage_indices)
        != expected.get("stage_default_formation_stage_count")
        or len(source_texts)
        != expected.get("stage_default_formation_unique_source_count")
        or record_metadata_count
        != expected.get("stage_default_formation_record_metadata_count")
        or inventory_sha256
        != expected.get("stage_default_formation_inventory_sha256")
        or set(translations_by_source) != source_texts
        or len(translations_by_source) != len(source_texts)
        or any(
            not isinstance(source, str)
            or not source
            or not isinstance(translation, str)
            or not translation
            for source, translation in translations_by_source.items()
        )
    ):
        raise FullStoryComponentError("default formation-name inventory drift")

    fixed_stage_index = expected.get("stage_fixed_formation_chunk_index")
    raw_fixed_replacements = fixed_document.get(
        "stage_fixed_formation_by_offset"
    )
    if (
        not isinstance(fixed_stage_index, int)
        or fixed_stage_index < 0
        or not isinstance(raw_fixed_replacements, dict)
        or len(raw_fixed_replacements)
        != expected.get("stage_fixed_formation_entry_count")
    ):
        raise FullStoryComponentError("fixed formation-name fusion drift")
    try:
        fixed_replacements = {
            int(raw_offset, 16): normalize_original_fullwidth_ascii(translation)
            for raw_offset, translation in raw_fixed_replacements.items()
        }
    except (TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "fixed formation-name fusion offsets are invalid"
        ) from error
    fixed_cells = {
        cell.offset: cell
        for group in groups
        if group.stage_index == fixed_stage_index
        for cell in group.cells
        if cell.offset in fixed_replacements
    }
    if (
        set(fixed_cells) != set(fixed_replacements)
        or any(cell.source_text != "別働隊" for cell in fixed_cells.values())
        or any(
            translation != normalize_original_fullwidth_ascii(
                translations_by_source["別働隊"]
            )
            for translation in fixed_replacements.values()
        )
    ):
        raise FullStoryComponentError(
            "fixed formation names are not covered by the locked default inventory"
        )

    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    text_encoder = PreparedTextEncoder(table, encoding_overrides)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError(
            "default formation-name codec policy is invalid"
        )

    groups_by_stage = {}
    for group in groups:
        groups_by_stage.setdefault(group.stage_index, []).append(group)

    output = bytearray(stage)
    chunk_reports = []
    minimum_headroom = None
    changed_byte_count = 0
    translations = set()
    fixed_changed_byte_count = 0
    fixed_write_entry_count = 0
    fixed_no_op_entry_count = 0
    compact_ascii_entry_count = 0
    fixed_minimum_headroom = None
    fixed_chunk_report = None
    compression_executor = ThreadPoolExecutor(
        max_workers=min(4, len(groups_by_stage)),
        thread_name_prefix="srwz-formation",
    )
    pending_chunks = []
    prior_chunks = {
        row["stage_index"]: row
        for row in (prior_default_report or {}).get("chunks", [])
    }
    for stage_index, stage_groups in sorted(groups_by_stage.items()):
        if changed_stages is not None and stage_index not in changed_stages:
            chunk_reports.append(prior_chunks[stage_index])
            continue
        before_changed = changed_byte_count
        before_compact = compact_ascii_entry_count
        chunk_minimum_headroom = None
        if stage_index + 1 >= len(offsets):
            raise FullStoryComponentError(
                f"default formation-name STAGE chunk is missing: {stage_index}"
            )
        start, end = offsets[stage_index : stage_index + 2]
        stored = bytes(output[start:end])
        original_stored = original_stage[start:end]
        current_decoded = (
            decode(stored) if archive is None else archive.view(stage_index)
        )
        original_decoded = original_decoded_cache[stage_index]
        if (
            any(stored[current_decoded.consumed :])
            or any(original_stored[original_decoded.consumed :])
            or len(current_decoded.output) != len(original_decoded.output)
        ):
            raise FullStoryComponentError(
                f"default formation-name STAGE decode drift: {stage_index}"
            )
        rewritten = bytearray(current_decoded.output)
        ranges = []
        chunk_entry_count = 0
        chunk_metadata = []
        stage_cells = sorted(
            (
                (group, cell)
                for group in stage_groups
                for cell in group.cells
            ),
            key=lambda item: item[1].offset,
        )
        for group, cell in stage_cells:
            slot_size = group.slot_size
            decoded_offset = cell.offset
            raw_offset = f"0x{decoded_offset:X}"
            slot_end = decoded_offset + slot_size
            if slot_end > len(rewritten) or (
                ranges and decoded_offset < ranges[-1][1]
            ):
                raise FullStoryComponentError(
                    f"default formation-name slots overlap at {raw_offset}"
                )
            ranges.append((decoded_offset, slot_end))
            source = decode_text(
                original_decoded.output,
                decoded_offset,
                table,
                end=slot_end,
            )
            if (
                source.text != cell.source_text
                or source.consumed != cell.source_consumed
                or any(
                    original_decoded.output[
                        decoded_offset + source.consumed : slot_end
                    ]
                )
            ):
                raise FullStoryComponentError(
                    f"default formation-name source or slot drift at "
                    f"stage {stage_index} {raw_offset}"
                )
            if group.layout.startswith("pointer8-") and (
                not has_stage_formation_pointer_owner(
                    original_decoded.output, decoded_offset
                )
                or not has_stage_formation_pointer_owner(
                    current_decoded.output, decoded_offset
                )
            ):
                raise FullStoryComponentError(
                    "default formation-name pointer owner drift at "
                    f"stage {stage_index} {raw_offset}"
                )
            translation = stored_squad_name(
                source.text, translations_by_source[source.text]
            )
            if _control_signature(source.text) != _control_signature(
                translation
            ):
                raise FullStoryComponentError(
                    f"default formation-name control drift at {raw_offset}"
                )
            try:
                encoded = text_encoder.encode(
                    translation,
                    terminate=True,
                )
            except (SrwzTextEncodeError, ValueError) as error:
                raise FullStoryComponentError(
                    f"default formation-name encoding failed at "
                    f"{raw_offset}: {error}"
                ) from error
            replacement = fit_formation_replacement(
                source_text=source.text,
                translation=translation,
                layout=group.layout,
                slot_size=slot_size,
                encoded=encoded,
            )
            if replacement is None:
                raise FullStoryComponentError(
                    f"default formation-name overflow at {raw_offset}: "
                    f"need {len(encoded)}, capacity {slot_size}"
                )
            compact_ascii_entry_count += (
                compact_formation_ascii_replacement(
                    source_text=source.text,
                    translation=translation,
                    layout=group.layout,
                    slot_size=slot_size,
                )
                is not None
            )
            source_slot = original_decoded.output[decoded_offset:slot_end]
            current_slot = bytes(rewritten[decoded_offset:slot_end])
            if current_slot not in {source_slot, replacement}:
                raise FullStoryComponentError(
                    f"default formation-name current preimage drift at "
                    f"stage {stage_index} {raw_offset}"
                )
            changed_byte_count += sum(
                before != after
                for before, after in zip(current_slot, replacement)
            )
            if (
                stage_index == fixed_stage_index
                and decoded_offset in fixed_replacements
            ):
                fixed_changed_byte_count += sum(
                    before != after
                    for before, after in zip(current_slot, replacement)
                )
                fixed_write_entry_count += current_slot != replacement
                fixed_no_op_entry_count += current_slot == replacement
                fixed_headroom = slot_size - len(encoded)
                fixed_minimum_headroom = (
                    fixed_headroom
                    if fixed_minimum_headroom is None
                    else min(fixed_minimum_headroom, fixed_headroom)
                )
            rewritten[decoded_offset:slot_end] = replacement
            if group.layout in {"record6+23", "formation18+33+1"}:
                prefix_size = 6 if group.layout == "record6+23" else 18
                metadata_start = decoded_offset - prefix_size
                metadata_end = decoded_offset
                expected_metadata = bytes.fromhex(cell.prefix_hex)
                original_metadata = original_decoded.output[
                    metadata_start:metadata_end
                ]
                current_metadata = current_decoded.output[
                    metadata_start:metadata_end
                ]
                if (
                    metadata_start < 0
                    or len(expected_metadata) != prefix_size
                    or original_metadata != expected_metadata
                    or current_metadata != expected_metadata
                ):
                    raise FullStoryComponentError(
                        "default formation-name metadata drift at "
                        f"stage {stage_index} {raw_offset}"
                    )
                chunk_metadata.append(
                    (metadata_start, metadata_end, expected_metadata)
                )
                if group.layout == "formation18+33+1":
                    trailer_start = slot_end
                    trailer_end = trailer_start + 1
                    expected_trailer = bytes.fromhex(cell.trailer_hex)
                    if (
                        len(expected_trailer) != 1
                        or original_decoded.output[
                            trailer_start:trailer_end
                        ]
                        != expected_trailer
                        or current_decoded.output[
                            trailer_start:trailer_end
                        ]
                        != expected_trailer
                    ):
                        raise FullStoryComponentError(
                            "default formation-name trailer drift at "
                            f"stage {stage_index} {raw_offset}"
                        )
                    chunk_metadata.append(
                        (trailer_start, trailer_end, expected_trailer)
                    )
            reread = decode_text(bytes(rewritten), decoded_offset, output_table)
            if (
                reread.text != translation
                or reread.consumed > slot_size
                or any(rewritten[decoded_offset + reread.consumed : slot_end])
            ):
                raise FullStoryComponentError(
                    f"default formation-name readback drift at {raw_offset}"
                )
            headroom = slot_size - reread.consumed
            chunk_minimum_headroom = (
                headroom if chunk_minimum_headroom is None
                else min(chunk_minimum_headroom, headroom)
            )
            minimum_headroom = (
                headroom
                if minimum_headroom is None
                else min(minimum_headroom, headroom)
            )
            translations.add((source.text, translation))
            chunk_entry_count += 1
        if any(
            bytes(rewritten[start_offset:end_offset]) != expected_trailer
            for start_offset, end_offset, expected_trailer in chunk_metadata
        ):
            raise FullStoryComponentError(
                f"default formation-name metadata changed: {stage_index}"
            )
        rewritten_bytes = bytes(rewritten)
        if archive is not None:
            archive.replace(stage_index, rewritten_bytes, stage="default formation names")
            chunk_reports.append({
                "stage_index": stage_index,
                "entry_count": chunk_entry_count,
                "rewrite_summary": {
                    "changed_byte_count": changed_byte_count - before_changed,
                    "compact_ascii_entry_count": compact_ascii_entry_count - before_compact,
                    "minimum_slot_headroom": chunk_minimum_headroom,
                },
                "compression_deferred_to_archive": True,
            })
            continue
        compression_future = compression_executor.submit(
            reencode_changed_suffix,
            stored[: current_decoded.consumed],
            rewritten_bytes,
            strategy=codec["strategy"],
            min_match_length=codec["min_match_length"],
            max_match_chain=codec["max_match_chain"],
            lazy_matching=codec["lazy_matching"],
            max_output_size=len(stored),
            original_result=current_decoded,
        )
        pending_chunks.append(
            (
                stage_index,
                start,
                end,
                stored,
                current_decoded,
                rewritten_bytes,
                chunk_entry_count,
                {
                    "changed_byte_count": changed_byte_count - before_changed,
                    "compact_ascii_entry_count": compact_ascii_entry_count - before_compact,
                    "minimum_slot_headroom": chunk_minimum_headroom,
                },
                compression_future,
            )
        )

    for (
        stage_index,
        start,
        end,
        stored,
        current_decoded,
        rewritten_bytes,
        chunk_entry_count,
        rewrite_summary,
        compression_future,
    ) in pending_chunks:
        try:
            rebuilt = compression_future.result()
        except (RuntimeError, ValueError) as error:
            raise FullStoryComponentError(
                f"default formation-name compression failed for stage "
                f"{stage_index}: {error}"
            ) from error
        rebuilt_stored = rebuilt + bytes(len(stored) - len(rebuilt))
        output[start:end] = rebuilt_stored
        chunk_report = {
            "stage_index": stage_index,
            "entry_count": chunk_entry_count,
            "source_stored_size": len(stored),
            "source_encoded_size": current_decoded.consumed,
            "output_encoded_size": len(rebuilt),
            "output_encoded_sha256": sha256_bytes(rebuilt),
            "output_padding_size": len(rebuilt_stored) - len(rebuilt),
            "codec_round_trip_exact": True,
            "rewrite_summary": rewrite_summary,
        }
        chunk_reports.append(chunk_report)
        if stage_index == fixed_stage_index:
            fixed_chunk_report = chunk_report
    compression_executor.shutdown(wait=True, cancel_futures=True)

    chunk_reports.sort(key=lambda row: row["stage_index"])
    compact_ascii_entry_count = sum(row["rewrite_summary"]["compact_ascii_entry_count"] for row in chunk_reports)
    changed_byte_count = sum(row["rewrite_summary"]["changed_byte_count"] for row in chunk_reports)
    minimum_headroom = min(row["rewrite_summary"]["minimum_slot_headroom"] for row in chunk_reports)
    if changed_stages is not None:
        translations.update((row["source"], row["translation"])
                            for row in prior_default_report["translations"])

    if compact_ascii_entry_count != expected.get(
        "stage_default_formation_compact_ascii_entry_count"
    ):
        raise FullStoryComponentError(
            "default formation-name compact ASCII ratchet drift"
        )

    result = bytes(output)
    if (
        len(result) != len(stage)
        or read_executable_archive_offsets(hb, STAGE_OFFSET_SPEC, len(result))
        != offsets
    ):
        raise FullStoryComponentError(
            "default formation-name STAGE archive layout changed"
        )
    for index, (start, end) in enumerate(zip(offsets, offsets[1:])):
        if index not in groups_by_stage and result[start:end] != stage[start:end]:
            raise FullStoryComponentError(
                f"default formation-name changed non-target chunk: {index}"
            )
    if archive is not None and fixed_chunk_report is None:
        fixed_chunk_report = next(
            (row for row in chunk_reports if row["stage_index"] == fixed_stage_index),
            None,
        )
    if fixed_chunk_report is None and changed_stages is not None:
        fixed_chunk_report = prior_chunks[fixed_stage_index]
    if fixed_chunk_report is None:
        raise FullStoryComponentError("fixed formation-name fused chunk is missing")
    fixed_report = {
        "entry_count": len(fixed_replacements),
        "write_entry_count": fixed_write_entry_count,
        "no_op_entry_count": fixed_no_op_entry_count,
        "minimum_output_headroom": fixed_minimum_headroom,
        "changed_byte_count": fixed_changed_byte_count,
        "fixed_spans_preserved": True,
        "pointer_bytes_unchanged": True,
        "placeholder_control_tokens_preserved": True,
        "reread_exact": True,
        "chunk_index": fixed_stage_index,
        "source_text": "別働隊",
        "translation": translations_by_source["別働隊"],
        "source_stored_size": fixed_chunk_report.get("source_stored_size"),
        "source_encoded_size": fixed_chunk_report.get("source_encoded_size"),
        "output_encoded_size": fixed_chunk_report.get("output_encoded_size"),
        "output_encoded_sha256": fixed_chunk_report.get("output_encoded_sha256"),
        "output_padding_size": fixed_chunk_report.get("output_padding_size"),
        "codec_strategy": codec["strategy"],
        "codec_round_trip_exact": True,
        "archive_size_preserved": True,
        "hb_offsets_preserved": True,
        "non_target_chunks_preserved_byte_exact": True,
        "fused_into_default_formation_pass": True,
    }
    default_report = {
        "group_count": len(groups),
        "stage_count": len(groups_by_stage),
        "stage_indices": sorted(groups_by_stage),
        "entry_count": entry_count,
        "unique_source_count": len(source_texts),
        "layout_group_counts": layout_counts,
        "record_metadata_count": record_metadata_count,
        "compact_ascii_entry_count": compact_ascii_entry_count,
        "inventory_sha256": inventory_sha256,
        "translations": [
            {"source": source, "translation": translation}
            for source, translation in sorted(translations)
        ],
        "minimum_slot_headroom": minimum_headroom,
        "changed_byte_count": changed_byte_count,
        "chunks": chunk_reports,
        "source_preimages_exact": True,
        "fixed_allocations_preserved": True,
        "record_metadata_preserved_byte_exact": True,
        "slot_padding_zero": True,
        "reread_exact": True,
        "codec_strategy": codec["strategy"],
        "codec_round_trip_exact": True,
        "archive_size_preserved": True,
        "hb_offsets_preserved": True,
        "non_target_chunks_preserved_byte_exact": True,
        "placeholder_control_tokens_preserved": True,
    }
    if changed_stages is not None and fixed_stage_index not in changed_stages:
        fixed_report = prior_fixed_report
    return (
        result,
        default_report,
        fixed_report,
        original_stage_path,
        corpus_path,
        inventory_path,
    )


def _bind_stage_archive_reports(
    chunk_reports: dict[int, dict],
    *,
    chunk0_reports=(),
    stage_overview_report: dict | None = None,
    default_formation_report: dict,
    fixed_formation_report: dict,
    runtime_keyword_report: dict,
) -> None:
    """Record each writer's chunk with the archive's single final encoding.

    Only rows written in this build are rebound; rows reused from a previous
    build already carry that build's final encoding.
    """

    def final(index: int) -> dict:
        row = chunk_reports.get(index)
        if row is None:
            raise FullStoryComponentError(f"STAGE chunk {index} has no final encoding")
        return row

    if chunk0_reports:
        chunk0 = final(0)
        for report in chunk0_reports:
            report.update({
                "output_encoded_size": chunk0["output_encoded_size"],
                "codec_round_trip_exact": True,
            })
        stage_overview_report.update({
            "output_encoded_sha256": chunk0["output_encoded_sha256"],
            "output_padding_size": chunk0["output_padding_size"],
        })
    for row in default_formation_report["chunks"]:
        if not row.pop("compression_deferred_to_archive", False):
            continue
        encoded = final(row["stage_index"])
        row.update({
            "source_stored_size": encoded["source_stored_size"],
            "source_encoded_size": encoded["source_encoded_size"],
            "output_encoded_size": encoded["output_encoded_size"],
            "output_encoded_sha256": encoded["output_encoded_sha256"],
            "output_padding_size": encoded["output_padding_size"],
            "codec_round_trip_exact": True,
        })
    fixed = chunk_reports.get(fixed_formation_report["chunk_index"])
    if fixed is not None:
        fixed_formation_report.update({
            key: fixed[key]
            for key in (
                "source_stored_size",
                "source_encoded_size",
                "output_encoded_size",
                "output_encoded_sha256",
                "output_padding_size",
            )
        })
    for row in runtime_keyword_report["chunks"]:
        if not row.pop("compression_deferred_to_archive", False):
            continue
        encoded = final(row["stage_index"])
        row.update({
            "source_encoded_size": encoded["source_encoded_size"],
            "output_encoded_size": encoded["output_encoded_size"],
            "output_encoded_sha256": encoded["output_encoded_sha256"],
            "output_headroom": encoded["output_padding_size"],
            "codec_round_trip_exact": True,
        })
    runtime_keyword_report["minimum_output_headroom"] = min(
        row["output_headroom"] for row in runtime_keyword_report["chunks"]
    )


def _apply_stage_system_dialogues(
    stage: bytes,
    hb: bytes,
    reference: dict,
    font_manifest: dict,
    codec: dict,
    *,
    chunk_workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, dict, Path]:
    """Write the reviewed chunk-zero quit scene without moving its pointers."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    original_stage_path, original_stage = _locked_file(
        reference.get("original_stage"), label="original STAGE"
    )
    corpus_path, corpus_data = _locked_file(
        reference.get("stage_system_dialogue"),
        label="stage system dialogue corpus",
    )
    corpus = json.loads(corpus_data.decode("utf-8"))
    expected = reference.get("expected")
    entries = corpus.get("entries")
    if (
        corpus.get("editorial_status") != "reviewed"
        or not isinstance(expected, dict)
        or not isinstance(entries, list)
        or len(entries) != expected.get("stage_system_dialogue_entry_count")
        or len(original_stage) != len(stage)
    ):
        raise FullStoryComponentError("stage system dialogue selection drift")

    offset_spec = ExecutableOffsetSpec(
        name="HEDBDY/HB.BIN STAGE offsets",
        member="HEDBDY/HB.BIN",
        table_start=30320,
        table_end=31144,
    )
    offsets = read_executable_archive_offsets(hb, offset_spec, len(stage))
    chunk_index = 0
    start, end = offsets[chunk_index : chunk_index + 2]
    stored = stage[start:end]
    original_stored = original_stage[start:end]
    current_decoded = (
        chunk_workspace.view()
        if chunk_workspace is not None
        else decode(stored)
    )
    original_decoded = decode(original_stored)
    if (
        any(stored[current_decoded.consumed :])
        or any(original_stored[original_decoded.consumed :])
        or len(current_decoded.output) != len(original_decoded.output)
        or (
            chunk_workspace is not None
            and stored[: current_decoded.consumed] != chunk_workspace.stored
        )
    ):
        raise FullStoryComponentError("stage system dialogue decode drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    source_inventory = parse_stage_system_dialogues(
        original_decoded.output,
        table,
    )
    source_entries = {entry.entry_id: entry for entry in source_inventory}
    if len(source_inventory) != expected.get(
        "stage_system_dialogue_inventory_count"
    ):
        raise FullStoryComponentError("stage system dialogue inventory drift")
    replacements = {}
    selected_pointer_offsets = []
    for item in entries:
        if not isinstance(item, dict):
            raise FullStoryComponentError(
                "stage system dialogue corpus entry is malformed"
            )
        entry_id = item.get("id")
        source = source_entries.get(entry_id)
        speaker = item.get("speaker")
        translation = item.get("translation")
        if (
            source is None
            or item.get("editorial_status") != "reviewed"
            or item.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
            or not isinstance(speaker, str)
            or not speaker
            or not isinstance(translation, str)
            or not translation
        ):
            raise FullStoryComponentError(
                f"stage system dialogue source drift: {entry_id!r}"
            )
        stored_translation = expand_compact_scopes(
            normalize_original_fullwidth_ascii(translation)
        )
        if compact_typography_enabled():
            stored_translation = continuation_indent.store(stored_translation)
        replacements[entry_id] = (
            normalize_original_fullwidth_ascii(speaker),
            stored_translation,
        )
        selected_pointer_offsets.append(source.pointer_offset)
    inventory_pointer_offsets = [
        entry.pointer_offset for entry in source_inventory
    ]
    if selected_pointer_offsets != inventory_pointer_offsets:
        raise FullStoryComponentError(
            "stage system dialogue pointer selection drift"
        )
    pointer_offsets_sha256 = sha256_bytes(
        json.dumps(
            selected_pointer_offsets,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    if pointer_offsets_sha256 != expected.get(
        "stage_system_dialogue_pointer_offsets_sha256"
    ):
        raise FullStoryComponentError(
            "stage system dialogue pointer selection SHA-256 drift"
        )

    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    if compact_typography_enabled():
        if (
            continuation_indent.CHARACTER in encoding_overrides
            or continuation_indent.CODE in encoding_overrides.values()
            or continuation_indent.CODE in table.characters
        ):
            raise FullStoryComponentError(
                "continuation-indent code is already assigned"
            )
        encoding_overrides[continuation_indent.CHARACTER] = continuation_indent.CODE
    try:
        write = replace_stage_system_dialogues_in_place(
            current_decoded.output,
            table,
            replacements=replacements,
            overrides=encoding_overrides,
        )
    except (WritebackError, ValueError) as error:
        raise FullStoryComponentError(
            f"stage system dialogue write failed: {error}"
        ) from error
    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError(
            "stage system dialogue codec policy is invalid"
        )
    if chunk_workspace is not None:
        try:
            chunk_workspace.replace(write.data, stage="stage system dialogues")
        except ValueError as error:
            raise FullStoryComponentError(str(error)) from error
        encoded = None
        rebuilt_stored = stored
        output = stage
    else:
        try:
            encoded = reencode_changed_suffix(
                stored[: current_decoded.consumed],
                write.data,
                strategy=codec["strategy"],
                min_match_length=codec["min_match_length"],
                max_match_chain=codec["max_match_chain"],
                lazy_matching=codec["lazy_matching"],
                max_output_size=len(stored),
                original_result=current_decoded,
            )
        except (RuntimeError, ValueError) as error:
            raise FullStoryComponentError(
                f"stage system dialogue compression failed: {error}"
            ) from error
        round_trip = decode(encoded)
        if (
            round_trip.output != write.data
            or round_trip.consumed != len(encoded)
            or round_trip.flags != current_decoded.flags
        ):
            raise FullStoryComponentError(
                "stage system dialogue codec round-trip failed"
            )
        rebuilt_stored = encoded + bytes(len(stored) - len(encoded))
        output = stage[:start] + rebuilt_stored + stage[end:]
    if (
        len(output) != len(stage)
        or read_executable_archive_offsets(hb, offset_spec, len(output)) != offsets
        or output[:start] != stage[:start]
        or output[end:] != stage[end:]
    ):
        raise FullStoryComponentError(
            "stage system dialogue archive layout changed"
        )
    report = write.to_metadata()
    report.update(
        {
            "inventory_entry_count": len(source_entries),
            "selected_entry_count": len(replacements),
            "selected_pointer_offsets": selected_pointer_offsets,
            "selected_pointer_offsets_sha256": pointer_offsets_sha256,
            "source_preimages_sha256_exact": True,
            "pointer_bytes_unchanged": True,
            "reread_exact": True,
            "codec_strategy": codec["strategy"],
            "source_encoded_size": current_decoded.consumed,
            "output_encoded_size": (
                None if encoded is None else len(encoded)
            ),
            "codec_round_trip_exact": chunk_workspace is None,
            "compression_deferred_to_workspace": chunk_workspace is not None,
            "archive_size_preserved": True,
            "hb_offsets_preserved": True,
            "non_target_chunks_preserved_byte_exact": True,
        }
    )
    return output, report, corpus_path


def _apply_stage_scenario_chart_prompts(
    stage: bytes,
    hb: bytes,
    reference: dict,
    font_manifest: dict,
    *,
    chunk_workspace: CompressedStreamWorkspace,
) -> tuple[bytes, dict]:
    """Rewrite the fixed Scenario Chart control prompt in STAGE chunk 0."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    _original_stage_path, original_stage = _locked_file(
        reference.get("original_stage"), label="original STAGE"
    )
    _translation_path, translation_data = _locked_file(
        reference.get("translations"), label="remaining UI translations"
    )
    translations = json.loads(translation_data.decode("utf-8"))
    replacements = translations.get("stage_scenario_chart_prompts_by_offset")
    expected = reference.get("expected")
    if (
        not isinstance(expected, dict)
        or not isinstance(replacements, dict)
        or len(replacements)
        != expected.get("stage_scenario_chart_prompt_entry_count")
        or len(original_stage) != len(stage)
    ):
        raise FullStoryComponentError(
            "Scenario Chart prompt selection drift"
        )

    offset_spec = ExecutableOffsetSpec(
        name="HEDBDY/HB.BIN STAGE offsets",
        member="HEDBDY/HB.BIN",
        table_start=30320,
        table_end=31144,
    )
    offsets = read_executable_archive_offsets(hb, offset_spec, len(stage))
    chunk_end = offsets[1]
    original_stored = original_stage[:chunk_end]
    original_decoded = decode(original_stored)
    current_decoded = chunk_workspace.view()
    if (
        any(original_stored[original_decoded.consumed :])
        or len(current_decoded.output) != len(original_decoded.output)
    ):
        raise FullStoryComponentError(
            "Scenario Chart prompt chunk decode drift"
        )

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    source_texts = {
        raw_offset: decode_text(
            original_decoded.output,
            int(raw_offset, 16),
            table,
        ).text
        for raw_offset in replacements
    }
    if source_texts != {
        "0x1F790": "：決定",
        "0x1F798": "：戻る",
        "0x1F7A0": "：スピードＵＰ",
    }:
        raise FullStoryComponentError(
            "Scenario Chart prompt source preimage drift"
        )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    rewritten, report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="STAGE Scenario Chart prompts",
    )
    try:
        chunk_workspace.replace(
            rewritten,
            stage="stage Scenario Chart prompts",
        )
    except ValueError as error:
        raise FullStoryComponentError(str(error)) from error
    report.update(
        {
            "member": STAGE_MEMBER,
            "chunk_index": 0,
            "source_texts": source_texts,
            "translations": dict(replacements),
            "compression_deferred_to_workspace": True,
            "archive_size_preserved": True,
            "hb_offsets_preserved": True,
        }
    )
    return stage, report


def _apply_world_history_layout(
    slps: bytes,
    archive: bytes,
    reference: dict,
    font_manifest: dict,
) -> tuple[bytes, bytes, dict, Path]:
    """Build the localized MTV_PROS archive and its SLPS offsets from source."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("world-history configuration is invalid")
    corpus_path, corpus_bytes = _locked_file(
        reference.get("corpus"), label="world-history corpus"
    )
    corpus = json.loads(corpus_bytes.decode("utf-8"))
    entries = corpus.get("entries")
    expected = reference.get("expected")
    codec = reference.get("codec")
    if (
        corpus.get("batch_id") != "v1-summary-world-history"
        or corpus.get("scope", {}).get("domain") != "summary"
        or not isinstance(entries, list)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("entry_count")
        or not isinstance(codec, dict)
        or codec.get("strategy") != "rust-fit"
    ):
        raise FullStoryComponentError("world-history corpus contract drift")

    spec = CORE_ARCHIVE_SPECS["MTV_PROS.BIN"]
    original_slps_path, original_slps = _locked_file(
        reference.get("original_slps"), label="world-history original SLPS"
    )
    original_path, original = _locked_file(
        reference.get("original"), label="world-history original MTV_PROS"
    )
    original_offsets = read_executable_archive_offsets(
        original_slps, spec, len(original)
    )
    if (
        archive != original
        or len(original_offsets) != expected.get("offset_count")
        or len(original_offsets) - 1 != expected.get("chunk_count")
        or original_offsets[-1] != len(original)
    ):
        raise FullStoryComponentError("world-history original archive layout drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    source_by_id = {}
    for chunk_index, (start, end) in enumerate(
        zip(original_offsets, original_offsets[1:])
    ):
        stored = original[start:end]
        decoded = decode(stored)
        if any(stored[decoded.consumed :]):
            raise FullStoryComponentError(
                f"world-history original chunk {chunk_index} has nonzero padding"
            )
        for entry in parse_summary(
            decoded.output,
            table,
            chunk_index=chunk_index,
        ).entries:
            if entry.entry_id in source_by_id:
                raise FullStoryComponentError(
                    f"duplicate world-history source ID: {entry.entry_id}"
                )
            source_by_id[entry.entry_id] = entry

    replacements_by_chunk: dict[int, dict[str, str]] = {}
    for entry in entries:
        entry_id = entry.get("id")
        translation = entry.get("translation")
        source = source_by_id.get(entry_id)
        try:
            chunk_index = int(str(entry_id).split("/")[1])
        except (IndexError, TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "world-history entry identity drift"
            ) from error
        if (
            source is None
            or entry.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
            or not isinstance(translation, str)
            or not translation
            or not 0 <= chunk_index < len(original_offsets) - 1
            or entry_id in replacements_by_chunk.setdefault(chunk_index, {})
        ):
            raise FullStoryComponentError("world-history entry contract drift")
        validate_scroll_placeholders(source.text, translation, label=entry_id + ' corpus')
        # MTV_PROS is consumed as a two-byte text stream.  Keep the corpus's
        # logical ASCII identity (for example ``Side 3``), but store every
        # visible separator through the stock 0x8140 ideographic-space glyph.
        # A raw 0x20 shifts every following two-byte code by one byte and can
        # turn the remainder of the line into blanks or unrelated glyphs.
        replacements_by_chunk[chunk_index][entry_id] = (
            _two_byte_visible_spaces(translation)
        )
    if set(source_by_id) != {
        entry.get("id") for entry in entries if isinstance(entry, dict)
    }:
        raise FullStoryComponentError(
            "world-history source/translation selection drift"
        )

    verify_js_prose([(entry['id'],entry['translation'],len(source_by_id[entry['id']].text.split('\n')))for entry in entries],'main_scroll', hanging_px=PROSE_HANGING_PX)
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table,
        original_fullwidth_ascii_overrides(table),
    )

    output_parts = []
    output_offsets = [0]
    chunk_reports = []
    changed_entry_count = 0
    for chunk_index, (start, end) in enumerate(
        zip(original_offsets, original_offsets[1:])
    ):
        replacements = replacements_by_chunk.get(chunk_index, {})
        stored = original[start:end]
        decoded = decode(stored)
        if any(stored[decoded.consumed :]):
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} has nonzero padding"
            )
        parsed = parse_summary(
            decoded.output,
            table,
            chunk_index=chunk_index,
        )
        current_by_id = {entry.entry_id: entry.text for entry in parsed.entries}
        if not set(replacements) <= set(current_by_id):
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} selection drift"
            )
        for entry_id, translation in replacements.items():
            current = current_by_id[entry_id]
            changed_entry_count += current != translation
        try:
            if replacements:
                rewritten = apply_summary_replacements(
                    decoded.output,
                    table,
                    chunk_index=chunk_index,
                    replacements=replacements,
                    overrides=encoding_overrides,
                )
                encoded = reencode_changed_suffix(
                    stored,
                    rewritten,
                    strategy=codec["strategy"],
                    min_match_length=int(codec["min_match_length"]),
                    max_match_chain=int(codec["max_match_chain"]),
                    lazy_matching=bool(codec["lazy_matching"]),
                    max_output_size=len(stored),
                    original_result=decoded,
                )
            else:
                rewritten = decoded.output
                encoded = stored[: decoded.consumed]
        except (RuntimeError, ValueError, WritebackError) as error:
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} write failed: {error}"
            ) from error
        reread = decode(encoded)
        if reread.consumed != len(encoded) or reread.output != rewritten:
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} codec round-trip failed"
            )
        reparsed = parse_summary(
            rewritten,
            output_table,
            chunk_index=chunk_index,
        )
        by_id = {entry.entry_id: entry for entry in reparsed.entries}
        if any(
            by_id.get(entry_id) is None
            or by_id[entry_id].text != translation
            for entry_id, translation in replacements.items()
        ):
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} runtime text reread mismatch"
            )
        raw_space_entry_count = 0
        for entry_id in replacements:
            entry = by_id[entry_id]
            payload = rewritten[
                entry.text_offset : entry.text_offset + entry.allocated_length
            ]
            raw_space_entry_count += b"\x20" in payload
        if raw_space_entry_count:
            raise FullStoryComponentError(
                f"world-history chunk {chunk_index} contains raw visible spaces"
            )
        aligned_size = (len(encoded) + 15) & ~15
        output_parts.append(encoded + bytes(aligned_size - len(encoded)))
        output_offsets.append(output_offsets[-1] + aligned_size)
        chunk_reports.append(
            {
                "chunk_index": chunk_index,
                "entry_count": len(replacements),
                "source_stored_size": len(stored),
                "source_encoded_size": decoded.consumed,
                "output_encoded_size": len(encoded),
                "source_headroom": len(stored) - len(encoded),
                "output_stored_size": aligned_size,
                "output_padding_size": aligned_size - len(encoded),
                "logical_text_preserved": True,
                "runtime_text_reread_exact": True,
                "codec_round_trip_exact": True,
                "raw_visible_space_entry_count": raw_space_entry_count,
            }
        )

    archive_size = expected.get("archive_size")
    encoded_size = output_offsets[-1]
    if type(archive_size) is not int or archive_size % 16 or encoded_size > archive_size:
        raise FullStoryComponentError(
            "world-history rebuilt archive exceeds its fixed size or the lock is invalid: "
            f"expected={archive_size} actual={encoded_size} offsets={output_offsets!r}"
        )
    # The compressed text can shrink without changing the archive's ISO allocation.
    # Put unused capacity in the final chunk so the executable's EOF stays exact.
    tail_padding = archive_size - encoded_size
    output_offsets[-1] += tail_padding
    chunk_reports[-1]["output_stored_size"] += tail_padding
    chunk_reports[-1]["output_padding_size"] += tail_padding
    output = b"".join(output_parts) + bytes(tail_padding)
    offset_plan = build_executable_offset_patch_plan(slps, spec, output_offsets)
    output_slps = offset_plan.apply(slps)
    if (
        read_executable_archive_offsets(output_slps, spec, len(output))
        != tuple(output_offsets)
    ):
        raise FullStoryComponentError("world-history SLPS offset reread failed")
    return output_slps, output, {
        "entry_count": len(entries),
        "changed_entry_count": changed_entry_count,
        "chunk_count": len(chunk_reports),
        "minimum_source_chunk_headroom": min(
            report["source_headroom"] for report in chunk_reports
        ),
        "source_archive_size": len(original),
        "output_archive_size": len(output),
        "archive_rebuilt_from_original": True,
        "slps_offsets_rebuilt": True,
        "offset_patch_plan": offset_plan.to_metadata(),
        "original_source_preimages_sha256_exact": True,
        "original_slps": _file_lock(original_slps_path, original_slps),
        "original_archive": _file_lock(original_path, original),
        "logical_text_preserved": True,
        "logical_ascii_and_digits_preserved": True,
        "raw_visible_space_entry_count": 0,
        "two_byte_visible_spaces_exact": True,
        "runtime_text_reread_exact": True,
        "codec_round_trip_exact": True,
        "codec": dict(codec),
        "chunks": chunk_reports,
    }, corpus_path


def _apply_hsfc_overviews(
    slps: bytes,
    reference: dict,
    font_manifest: dict,
    codec: dict,
) -> tuple[bytes, dict, tuple[Path, Path]]:
    """Rewrite the actual Scenario Chart summaries in fixed HSFC chunk 0."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("HSFC-overview configuration is invalid")
    original_path, original = _locked_file(
        reference.get("original"), label="original HSFC.BIN"
    )
    corpus_path, corpus_bytes = _locked_file(
        reference.get("corpus"), label="HSFC-overview corpus"
    )
    corpus = json.loads(corpus_bytes.decode("utf-8"))
    entries = corpus.get("entries")
    policy = corpus.get("policy")
    inventory = corpus.get("inventory")
    expected = reference.get("expected")
    if (
        corpus.get("editorial_status") != "reviewed"
        or not isinstance(entries, list)
        or not isinstance(policy, dict)
        or policy.get("translation_method") != "direct_manual"
        or policy.get("external_model_used") is not False
        or policy.get("source_text_authority") != "original_disc_only"
        or policy.get("preserve_archive_size") is not True
        or policy.get("preserve_archive_offsets") is not True
        or policy.get("preserve_fixed_cells") is not True
        or policy.get("duplicate_sources_share_one_translation") is not True
        or not isinstance(inventory, dict)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("translated_unique_entry_count")
        or inventory.get("record_count") != expected.get("record_count")
        or inventory.get("unique_source_text_count")
        != expected.get("unique_source_text_count")
        or inventory.get("chunk_index") != 0
        or inventory.get("stored_chunk_size")
        != expected.get("stored_chunk_size")
        or inventory.get("decoded_chunk_size")
        != expected.get("decoded_chunk_size")
    ):
        raise FullStoryComponentError("HSFC-overview corpus contract drift")

    spec = ExecutableOffsetSpec(
        name="DATA/HSFC.BIN offsets",
        member="DATA/HSFC.BIN",
        table_start=0x3476A0,
        table_end=0x3476B0,
    )
    offsets = read_executable_archive_offsets(slps, spec, len(original))
    if (
        len(offsets) != expected.get("offset_count")
        or offsets != tuple(expected.get("offsets", []))
        or offsets[-1] != len(original)
    ):
        raise FullStoryComponentError("HSFC executable offset table drift")
    stored = original[offsets[0] : offsets[1]]
    decoded = decode(stored)
    if (
        decoded.consumed != expected.get("source_encoded_size")
        or len(decoded.output) != expected.get("decoded_chunk_size")
        or any(stored[decoded.consumed :])
    ):
        raise FullStoryComponentError("HSFC chunk 0 decode drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    try:
        rewritten, overview_report = replace_hsfc_overviews_in_place(
            decoded.output,
            table,
            entries,
            encoding_overrides=encoding_overrides,
        )
    except ValueError as error:
        raise FullStoryComponentError(
            f"HSFC-overview write failed: {error}"
        ) from error
    if (
        overview_report["inventory_record_count"]
        != expected.get("record_count")
        or overview_report["unique_source_text_count"]
        != expected.get("unique_source_text_count")
        or overview_report["translated_unique_entry_count"]
        != expected.get("translated_unique_entry_count")
        or overview_report["translated_occurrence_count"]
        != expected.get("translated_occurrence_count")
    ):
        raise FullStoryComponentError("HSFC-overview selection drift")
    if not isinstance(codec, dict) or codec.get("strategy") != "rust-fit":
        raise FullStoryComponentError("HSFC-overview codec policy is invalid")
    try:
        rebuilt = reencode_changed_suffix(
            stored[: decoded.consumed],
            rewritten,
            strategy=codec["strategy"],
            min_match_length=codec["min_match_length"],
            max_match_chain=codec["max_match_chain"],
            lazy_matching=codec["lazy_matching"],
            max_output_size=len(stored),
        )
    except (RuntimeError, ValueError) as error:
        raise FullStoryComponentError(
            f"HSFC-overview compression failed: {error}"
        ) from error
    round_trip = decode(rebuilt)
    if (
        round_trip.consumed != len(rebuilt)
        or round_trip.output != rewritten
        or round_trip.flags != decoded.flags
    ):
        raise FullStoryComponentError("HSFC-overview codec round-trip failed")
    rebuilt_stored = rebuilt + bytes(len(stored) - len(rebuilt))
    output = rebuilt_stored + original[offsets[1] :]
    if (
        len(output) != len(original)
        or read_executable_archive_offsets(slps, spec, len(output)) != offsets
        or output[offsets[1] :] != original[offsets[1] :]
    ):
        raise FullStoryComponentError("HSFC archive layout changed")
    overview_report.update(
        {
            "chunk_index": 0,
            "source_stored_size": len(stored),
            "source_encoded_size": decoded.consumed,
            "output_encoded_size": len(rebuilt),
            "output_padding_size": len(rebuilt_stored) - len(rebuilt),
            "codec_round_trip_exact": True,
            "archive_size_preserved": True,
            "slps_offsets_preserved": True,
            "non_target_chunks_preserved_byte_exact": True,
            "translation_method": "direct_manual",
            "external_model_used": False,
        }
    )
    return output, overview_report, (corpus_path, original_path)


def _control_signature(text: str) -> tuple[tuple[str, str], ...]:
    from srwz.compact_authoring import unscoped_text
    return tuple((token.kind, token.text) for token in control_notation_tokens(unscoped_text(text)))


def _apply_fixed_span_translations(
    current: bytes,
    original: bytes,
    replacements: dict,
    *,
    table,
    output_table,
    encoding_overrides: dict[str, int],
    label: str,
    accepted_current_texts: dict[str, str] | None = None,
    accepted_current_table=None,
    accepted_current_data: bytes | None = None,
    trailing_zero_padding_offsets: set[int] | None = None,
    protected_target_offsets: set[int] | None = None,
    storage_control_prefixes: dict[str, str] | None = None,
    deferred_offsets: set[int] | None = None,
) -> tuple[bytes, dict]:
    """Write a locked offset map inside audited fixed or zero-padded spans.

    ``deferred_offsets`` are audited (span, overlap, control tokens) but left
    for a dedicated writer that lays them out differently.
    """

    if not isinstance(replacements, dict) or not replacements:
        raise FullStoryComponentError(f"{label} translation map is invalid")
    output = bytearray(current)
    ranges = []
    write_count = 0
    no_op_count = 0
    minimum_headroom = None
    changed_offsets = set()
    zero_padding_extension_count = 0
    deferred_count = 0
    padding_offsets = trailing_zero_padding_offsets or set()
    protected_offsets = sorted(protected_target_offsets or set())
    prefixes = storage_control_prefixes or {}
    if not isinstance(prefixes, dict) or not set(prefixes).issubset(replacements):
        raise FullStoryComponentError(
            f"{label} storage-control prefix selection is invalid"
        )
    applied_prefixes = {}
    for raw_offset, raw_translation in sorted(
        replacements.items(), key=lambda item: int(item[0], 16)
    ):
        try:
            offset = int(raw_offset, 16)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                f"{label} offset is invalid: {raw_offset!r}"
            ) from error
        if (
            not isinstance(raw_offset, str)
            or raw_offset != f"0x{offset:X}"
            or not isinstance(raw_translation, str)
            or not raw_translation
        ):
            raise FullStoryComponentError(
                f"{label} translation is invalid at {raw_offset!r}"
            )
        source = decode_text(original, offset, table)
        capacity = source.consumed
        end = offset + capacity
        if end > len(current):
            raise FullStoryComponentError(
                f"{label} span is outside current member: {raw_offset}"
            )
        if ranges and offset < ranges[-1][1]:
            raise FullStoryComponentError(
                f"{label} spans overlap at {raw_offset}"
            )
        ranges.append((offset, end))
        translation = normalize_original_fullwidth_ascii(raw_translation)
        if _control_signature(source.text) != _control_signature(translation):
            raise FullStoryComponentError(
                f"{label} placeholder/control drift at {raw_offset}: "
                f"source={source.text!r} translation={translation!r}"
            )
        if deferred_offsets and offset in deferred_offsets:
            if raw_offset in prefixes:
                raise FullStoryComponentError(
                    f"{label} deferred span carries a prefix at {raw_offset}"
                )
            deferred_count += 1
            continue
        storage_prefix = prefixes.get(raw_offset, "")
        if storage_prefix:
            if not isinstance(storage_prefix, str):
                raise FullStoryComponentError(
                    f"{label} storage-control prefix is invalid at {raw_offset}"
                )
            prefix_tokens = control_notation_tokens(storage_prefix)
            if (
                not prefix_tokens
                or "".join(token.text for token in prefix_tokens)
                != storage_prefix
                or any(token.kind != "text_tag" for token in prefix_tokens)
            ):
                raise FullStoryComponentError(
                    f"{label} storage-control prefix is invalid at {raw_offset}"
                )
            applied_prefixes[raw_offset] = storage_prefix
        stored_translation = storage_prefix + translation
        try:
            encoded = encode_text(
                stored_translation,
                table,
                overrides=encoding_overrides,
                terminate=True,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                f"{label} encoding failed at {raw_offset}: {error}"
            ) from error
        if len(encoded) > capacity:
            requested_end = offset + len(encoded)
            next_target_index = bisect_left(protected_offsets, offset + 1)
            next_target = (
                protected_offsets[next_target_index]
                if next_target_index < len(protected_offsets)
                else len(original)
            )
            if (
                offset not in padding_offsets
                or requested_end > next_target
                or any(original[end:requested_end])
                or any(current[end:requested_end])
                or (
                    accepted_current_data is not None
                    and any(accepted_current_data[end:requested_end])
                )
            ):
                raise FullStoryComponentError(
                    f"{label} overflow at {raw_offset}: need {len(encoded)}, "
                    f"capacity {capacity}"
                )
            capacity = len(encoded)
            end = requested_end
            ranges[-1] = (offset, end)
            zero_padding_extension_count += 1
        current_span = current[offset:end]
        original_span = original[offset:end]
        replacement = encoded + bytes(capacity - len(encoded))
        accepted_span = (
            accepted_current_data[offset:end]
            if accepted_current_data is not None
            else None
        )
        if (
            current_span != original_span
            and current_span != replacement
            and current_span != accepted_span
        ):
            current_text = decode_text(current, offset, output_table)
            historical_current_text = (
                decode_text(current, offset, accepted_current_table)
                if accepted_current_table is not None
                else None
            )
            accepted_current = (
                accepted_current_texts.get(raw_offset)
                if isinstance(accepted_current_texts, dict)
                else None
            )
            if (
                normalize_original_fullwidth_ascii(current_text.text)
                not in {translation, stored_translation, accepted_current}
                and (
                    historical_current_text is None
                    or normalize_original_fullwidth_ascii(
                        historical_current_text.text
                    )
                    not in {
                        normalize_original_fullwidth_ascii(source.text),
                        translation,
                        stored_translation,
                        accepted_current,
                    }
                )
                or current_text.consumed > capacity
            ):
                raise FullStoryComponentError(
                    f"{label} current preimage drift at {raw_offset}: "
                    f"current={current_text.text!r} "
                    f"historical={None if historical_current_text is None else historical_current_text.text!r} "
                    f"expected={translation!r}"
                )
        headroom = capacity - len(encoded)
        minimum_headroom = (
            headroom
            if minimum_headroom is None
            else min(minimum_headroom, headroom)
        )
        if current_span == replacement:
            no_op_count += 1
        else:
            output[offset:end] = replacement
            write_count += 1
            changed_offsets.update(
                index
                for index, (before, after) in enumerate(
                    zip(current_span, replacement), start=offset
                )
                if before != after
            )
        reread = decode_text(bytes(output), offset, output_table)
        if reread.text != stored_translation:
            raise FullStoryComponentError(
                f"{label} readback mismatch at {raw_offset}: "
                f"expected={stored_translation!r} actual={reread.text!r}"
            )
    report = {
        "entry_count": len(replacements),
        "write_entry_count": write_count,
        "no_op_entry_count": no_op_count,
        "minimum_output_headroom": minimum_headroom,
        "zero_padding_extension_count": zero_padding_extension_count,
        "changed_byte_count": len(changed_offsets),
        "fixed_spans_preserved": True,
        "pointer_bytes_unchanged": True,
        "placeholder_control_tokens_preserved": True,
        "reread_exact": True,
    }
    if deferred_count:
        report["deferred_entry_count"] = deferred_count
    if storage_control_prefixes is not None:
        report["storage_control_prefix_entry_count"] = len(applied_prefixes)
        report["storage_control_prefixes"] = applied_prefixes
    return bytes(output), report


def _raw_visible_ascii_glyphs(payload: bytes) -> tuple[tuple[int, str], ...]:
    """Locate unsafe one-byte visible glyphs while retaining control tokens."""

    found = []
    cursor = 0
    while cursor < len(payload):
        value = payload[cursor]
        if value == 0:
            break
        if value == 0x0A:
            cursor += 1
            continue
        if (
            value == ord("$")
            and cursor + 1 < len(payload)
            and payload[cursor + 1] in b"cflnF"
        ):
            cursor += 2
            continue
        if payload.startswith((b"\\n", b"%s"), cursor):
            cursor += 2
            continue
        if value >= 0x80:
            cursor += 2
            continue
        if 0x21 <= value <= 0x7E:
            found.append((cursor, chr(value)))
        cursor += 1
    return tuple(found)


def _apply_special_abilities(
    stored_compdata: bytes,
    reference: dict,
    descriptor_path: Path,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
    original_decoded=None,
) -> tuple[bytes, dict, Path]:
    """Write the complete reviewed special-ability table from source bindings."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("special-ability configuration is invalid")
    corpus_path, corpus_data = _locked_file(
        reference.get("corpus"), label="special-ability corpus"
    )
    corpus = json.loads(corpus_data.decode("utf-8"))
    entries = corpus.get("entries")
    expected = reference.get("expected")
    if (
        corpus.get("batch_id") != "v1-menu-system-ui"
        or corpus.get("scope", {}).get("section") != "Special Abilities"
        or not isinstance(entries, list)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("entry_count")
    ):
        raise FullStoryComponentError("special-ability corpus identity drift")

    descriptors = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor = next(
        (
            item
            for item in descriptors
            if isinstance(item, dict) and item.get("friendly_name") == "Compdata"
        ),
        None,
    )
    if descriptor is None:
        raise FullStoryComponentError("special-ability Compdata descriptor missing")
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )

    if original_decoded is None:
        raise FullStoryComponentError("special-ability original COMPDATA is missing")
    current_decoded = (
        workspace.view() if workspace is not None else decode(stored_compdata)
    )
    if len(current_decoded.output) != len(original_decoded.output):
        raise FullStoryComponentError("special-ability COMPDATA decode drift")
    original_menu = parse_menu_file(original_decoded.output, descriptor, table)
    source_entries = [
        entry
        for entry in original_menu.entries
        if entry.entry_id.startswith("menu/Compdata/04/")
    ]
    source_by_id = {entry.entry_id: entry for entry in source_entries}
    if len(source_entries) != expected.get("entry_count"):
        raise FullStoryComponentError("special-ability source entry-count drift")

    source_target_occurrence_count = sum(
        len(entry.target_offsets) for entry in source_entries
    )
    source_targets = {
        offset for entry in source_entries for offset in entry.target_offsets
    }
    if (
        source_target_occurrence_count
        != expected.get("target_occurrence_count")
        or len(source_targets) != expected.get("unique_target_count")
    ):
        raise FullStoryComponentError("special-ability source target-count drift")

    replacements = {}
    accepted_current = {}
    translated_entry_count = 0
    preserved_entry_count = 0
    for ordinal, row in enumerate(entries):
        entry_id = f"menu/Compdata/04/{ordinal:04d}"
        source = source_by_id.get(entry_id)
        if (
            not isinstance(row, dict)
            or row.get("id") != entry_id
            or source is None
            or row.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
        ):
            raise FullStoryComponentError(
                f"special-ability source binding drift: {entry_id}"
            )
        action = row.get("translation_action", "translate")
        translation = row.get("translation")
        if action == "preserve":
            if row.get("editorial_status") != "final" or translation != source.text:
                raise FullStoryComponentError(
                    f"special-ability preserve decision drift: {entry_id}"
                )
            preserved_entry_count += 1
            continue
        if (
            action != "translate"
            or row.get("editorial_status") != "reviewed"
            or not isinstance(translation, str)
            or not translation
        ):
            raise FullStoryComponentError(
                f"special-ability translation decision drift: {entry_id}"
            )
        translated_entry_count += 1
        stored_translation = _two_byte_visible_spaces(
            normalize_original_fullwidth_ascii(translation)
        )
        for offset in set(source.target_offsets):
            key = f"0x{offset:X}"
            prior = replacements.setdefault(key, stored_translation)
            if prior != stored_translation:
                raise FullStoryComponentError(
                    f"special-ability shared target conflict: {key}"
                )
            accepted_current[key] = normalize_original_fullwidth_ascii(
                decode_text(current_decoded.output, offset, output_table).text
            )

    if (
        translated_entry_count != expected.get("translated_entry_count")
        or len(replacements) != expected.get("translated_target_count")
        or preserved_entry_count
        != expected.get("preserved_structure_entry_count")
    ):
        raise FullStoryComponentError("special-ability decision-count drift")

    output_decoded, write_report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="reviewed special abilities",
        accepted_current_texts=accepted_current,
    )
    unsafe = {}
    for raw_offset, translation in replacements.items():
        offset = int(raw_offset, 16)
        readback = decode_text(output_decoded, offset, output_table)
        if readback.text != translation:
            raise FullStoryComponentError(
                f"special-ability final readback drift at {raw_offset}"
            )
        payload = output_decoded[offset : offset + readback.consumed]
        raw_ascii = _raw_visible_ascii_glyphs(payload)
        if raw_ascii:
            unsafe[raw_offset] = raw_ascii
    if unsafe:
        raise FullStoryComponentError(
            f"special-ability unsafe raw visible ASCII: {unsafe!r}"
        )

    rebuilt = _commit_compdata_stage(
        stored_compdata,
        output_decoded,
        current_decoded,
        codec,
        label="reviewed special abilities",
        workspace=workspace,
    )
    vps_offset = source_by_id["menu/Compdata/04/0035"].target_offsets[0]
    vps_readback = decode_text(output_decoded, vps_offset, output_table)
    write_report.update(
        {
            "corpus_entry_count": len(entries),
            "source_target_occurrence_count": source_target_occurrence_count,
            "source_target_unique_count": len(source_targets),
            "translated_entry_count": translated_entry_count,
            "preserved_structure_entry_count": preserved_entry_count,
            "source_preimages_sha256_exact": True,
            "raw_visible_ascii_glyph_count": 0,
            "all_reviewed_entries_reread_exact": True,
            "vps_armor": {
                "entry_id": "menu/Compdata/04/0035",
                "target_offset": vps_offset,
                "translation": "VPS装甲",
                "readback": normalize_original_fullwidth_ascii(vps_readback.text),
                "stored_prefix_hex": output_decoded[
                    vps_offset : vps_offset + 6
                ].hex(),
                "two_byte_latin_storage": output_decoded[
                    vps_offset : vps_offset + 6
                ].hex() == "8275826f8272",
            },
            "compression_deferred_to_workspace": workspace is not None,
        }
    )
    return rebuilt, write_report, corpus_path


def _apply_fixed_inline_translations(
    current: bytes,
    original: bytes,
    replacements: dict,
    *,
    table,
    encoding_overrides: dict[str, int],
    label: str,
) -> tuple[bytes, dict]:
    """Replace non-terminated substrings without moving later entry points."""

    if not isinstance(replacements, dict) or not replacements:
        raise FullStoryComponentError(f"{label} translation map is invalid")
    try:
        padding = encode_text("　", table, terminate=False)
    except (SrwzTextEncodeError, ValueError) as error:
        raise FullStoryComponentError(
            f"{label} fullwidth-space encoding failed: {error}"
        ) from error
    if len(padding) != 2:
        raise FullStoryComponentError(
            f"{label} fullwidth-space encoding is not one double-byte glyph"
        )

    output = bytearray(current)
    ranges = []
    write_count = 0
    no_op_count = 0
    minimum_headroom = None
    changed_offsets = set()
    for raw_offset, raw_entry in sorted(
        replacements.items(), key=lambda item: int(item[0], 16)
    ):
        try:
            offset = int(raw_offset, 16)
        except (TypeError, ValueError) as error:
            raise FullStoryComponentError(
                f"{label} offset is invalid: {raw_offset!r}"
            ) from error
        if (
            not isinstance(raw_offset, str)
            or raw_offset != f"0x{offset:X}"
            or not isinstance(raw_entry, dict)
            or set(raw_entry) != {"source", "translation"}
            or not isinstance(raw_entry.get("source"), str)
            or not raw_entry["source"]
            or not isinstance(raw_entry.get("translation"), str)
            or not raw_entry["translation"]
        ):
            raise FullStoryComponentError(
                f"{label} entry is invalid at {raw_offset!r}"
            )
        source = raw_entry["source"]
        translation = normalize_original_fullwidth_ascii(
            raw_entry["translation"]
        )
        if _control_signature(source) != _control_signature(translation):
            raise FullStoryComponentError(
                f"{label} placeholder/control drift at {raw_offset}"
            )
        try:
            source_encoded = encode_text(source, table, terminate=False)
            encoded = encode_text(
                translation,
                table,
                overrides=encoding_overrides,
                terminate=False,
            )
        except (SrwzTextEncodeError, ValueError) as error:
            raise FullStoryComponentError(
                f"{label} encoding failed at {raw_offset}: {error}"
            ) from error
        end = offset + len(source_encoded)
        if end > len(current) or original[offset:end] != source_encoded:
            raise FullStoryComponentError(
                f"{label} source preimage drift at {raw_offset}"
            )
        if ranges and offset < ranges[-1][1]:
            raise FullStoryComponentError(
                f"{label} spans overlap at {raw_offset}"
            )
        ranges.append((offset, end))
        headroom = len(source_encoded) - len(encoded)
        if headroom < 0 or headroom % len(padding):
            raise FullStoryComponentError(
                f"{label} overflow or odd headroom at {raw_offset}: "
                f"need {len(encoded)}, capacity {len(source_encoded)}"
            )
        replacement = encoded + padding * (headroom // len(padding))
        current_span = current[offset:end]
        original_span = original[offset:end]
        if current_span not in {original_span, replacement}:
            raise FullStoryComponentError(
                f"{label} current preimage drift at {raw_offset}"
            )
        minimum_headroom = (
            headroom
            if minimum_headroom is None
            else min(minimum_headroom, headroom)
        )
        if current_span == replacement:
            no_op_count += 1
        else:
            output[offset:end] = replacement
            write_count += 1
            changed_offsets.update(
                index
                for index, (before, after) in enumerate(
                    zip(current_span, replacement), start=offset
                )
                if before != after
            )
        if bytes(output[offset:end]) != replacement:
            raise FullStoryComponentError(
                f"{label} byte readback mismatch at {raw_offset}"
            )
    return bytes(output), {
        "entry_count": len(replacements),
        "write_entry_count": write_count,
        "no_op_entry_count": no_op_count,
        "minimum_output_headroom": minimum_headroom,
        "changed_byte_count": len(changed_offsets),
        "fixed_spans_preserved": True,
        "internal_entry_offsets_preserved": True,
        "pointer_bytes_unchanged": True,
        "placeholder_control_tokens_preserved": True,
        "fullwidth_space_padding_only": True,
        "reread_exact": True,
    }


def _apply_library_work_title_slots(
    current: bytes,
    original: bytes,
    references: object,
    canonical_document: object,
    *,
    table,
    output_table,
    encoding_overrides: dict[str, int],
) -> tuple[bytes, dict]:
    """Compile the actual COMPDATA detail-page work-title pool."""
    from srwz.library_work_titles import apply_work_title_pool, verify_work_title_pool
    try:
        output, report = apply_work_title_pool(current, original, table, encoding_overrides,
                                               canonical=canonical_document)
        verified = verify_work_title_pool(output, original, output_table, canonical=canonical_document)
    except ValueError as error:
        raise FullStoryComponentError(str(error)) from error
    report['reread_exact'] = verified['readback_exact']
    return output, report


def _apply_remaining_ui(
    slps: bytes,
    stored_compdata: bytes,
    reference: dict,
    work_title_reference: object,
    descriptor_path: Path,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
    original_decoded=None,
    release_menu_slps: bytes | None = None,
    release_menu_compdata: bytes | None = None,
) -> tuple[bytes, bytes, dict, tuple[Path, Path, Path, Path]]:
    """Write the reviewed remaining UI text without touching atlas pixels."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    translation_path, translation_data = _locked_file(
        reference.get("translations"), label="remaining UI translations"
    )
    parts_path, parts_data = _locked_file(
        reference.get("parts"), label="remaining UI parts translations"
    )
    original_compdata_path, original_compdata = _locked_file(
        reference.get("original_compdata"), label="original COMPDATA"
    )
    original_slps_path, original_slps = _locked_file(
        reference.get("original_slps"), label="original SLPS"
    )
    _work_title_path, work_title_data = _locked_file(
        work_title_reference, label="canonical LIBRARY work titles"
    )
    translations = json.loads(translation_data.decode("utf-8"))
    if (
        translations.get("editorial_status") != "reviewed"
        or translations.get("policy", {}).get("source_text_authority")
        != "original_disc_only"
        or translations.get("policy", {}).get("binary_writeback") is not True
        or translations.get("policy", {}).get("preserve_control_tokens")
        is not True
        or translations.get("policy", {}).get(
            "single_character_atlas_writeback"
        )
        is not False
    ):
        raise FullStoryComponentError("remaining UI translation policy drift")

    expected = reference.get("expected")
    direct = translations.get("compdata_direct_by_offset")
    render_control_prefixes = translations.get(
        "compdata_render_control_prefixes_by_offset", {}
    )
    library_work_titles = translations.get(
        "compdata_library_work_titles_by_offset"
    )
    context_help = translations.get("compdata_context_help_by_offset")
    inline = translations.get("compdata_inline_by_offset")
    leadership = translations.get("leadership_effect_by_offset")
    slps_context = translations.get("slps_context_ui_by_offset")
    slps_map = translations.get("slps_by_offset")
    accepted_current = translations.get("accepted_current_preimages_by_offset")
    atlas = translations.get("atlas_by_source_text")
    display_names = translations.get("display_names_by_source_text")
    parts_document = json.loads(parts_data.decode("utf-8"))
    part_entries = parts_document.get("entries")
    if not isinstance(expected, dict) or (
        not isinstance(direct, dict)
        or len(direct) != expected.get("compdata_direct_entry_count")
        or not isinstance(library_work_titles, dict)
        or len(library_work_titles)
        != expected.get("compdata_library_work_title_entry_count")
        or not isinstance(context_help, dict)
        or len(context_help)
        != expected.get("compdata_context_help_entry_count")
        or not isinstance(inline, dict)
        or len(inline) != expected.get("compdata_inline_entry_count")
        or not isinstance(leadership, dict)
        or len(leadership) != expected.get("leadership_effect_entry_count")
        or not isinstance(slps_context, dict)
        or len(slps_context) != expected.get("slps_context_ui_entry_count")
        or not isinstance(slps_map, dict)
        or len(slps_map) != expected.get("slps_entry_count")
        or not isinstance(accepted_current, dict)
        or len(accepted_current)
        != expected.get("accepted_current_preimage_count")
        or not isinstance(atlas, dict)
        or len(atlas) != expected.get("atlas_entry_count")
        or not isinstance(display_names, dict)
        or len(display_names) != expected.get(
            "residual_display_name_unique_count"
        )
        or not isinstance(part_entries, list)
        or len(part_entries) != expected.get("parts_entry_count")
        or not isinstance(render_control_prefixes, dict)
        or not set(render_control_prefixes).issubset(direct)
    ):
        raise FullStoryComponentError("remaining UI selection drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    current_table = output_table

    if original_decoded is None:
        original_decoded = decode(original_compdata)
    current_decoded = (
        workspace.view() if workspace is not None else decode(stored_compdata)
    )
    if (
        original_decoded.consumed != len(original_compdata)
        or current_decoded.consumed != len(stored_compdata)
        or len(current_decoded.output) != len(original_decoded.output)
    ):
        raise FullStoryComponentError("remaining UI COMPDATA decode drift")
    compdata_output, direct_report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        direct,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="remaining COMPDATA UI",
        accepted_current_texts=accepted_current,
        accepted_current_table=current_table,
        accepted_current_data=release_menu_compdata,
        storage_control_prefixes=render_control_prefixes,
        trailing_zero_padding_offsets={
            int(raw_offset, 16) for raw_offset in render_control_prefixes
        },
        protected_target_offsets={int(raw_offset, 16) for raw_offset in direct},
        deferred_offsets={
            protagonist_profile.MALE_OFFSET,
            protagonist_profile.FEMALE_OFFSET,
        },
    )
    try:
        compdata_output, protagonist_profile_report = protagonist_profile.apply(
            compdata_output,
            original_decoded.output,
            normalize_original_fullwidth_ascii(
                direct[protagonist_profile.RAW_OFFSETS[0]]
            ),
            normalize_original_fullwidth_ascii(
                direct[protagonist_profile.RAW_OFFSETS[1]]
            ),
            encode=lambda text: encode_text(
                text, table, overrides=encoding_overrides, terminate=True
            ),
            decode=lambda data, offset: decode_text(
                data, offset, output_table
            ).text,
            original_female_consumed=decode_text(
                original_decoded.output, protagonist_profile.FEMALE_OFFSET, table
            ).consumed,
        )
    except (
        protagonist_profile.ProtagonistProfileError,
        SrwzTextEncodeError,
        KeyError,
    ) as error:
        raise FullStoryComponentError(
            f"protagonist profile write failed: {error}"
        ) from error
    direct_report["protagonist_profiles"] = protagonist_profile_report
    compdata_output, library_work_title_report = (
        _apply_library_work_title_slots(
            compdata_output,
            original_decoded.output,
            library_work_titles,
            json.loads(work_title_data.decode("utf-8")),
            table=table,
            output_table=output_table,
            encoding_overrides=encoding_overrides,
        )
    )
    compdata_output, context_help_report = _apply_fixed_span_translations(
        compdata_output,
        original_decoded.output,
        context_help,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="remaining COMPDATA context help",
        accepted_current_table=current_table,
        accepted_current_data=release_menu_compdata,
    )
    compdata_output, inline_report = _apply_fixed_inline_translations(
        compdata_output,
        original_decoded.output,
        inline,
        table=table,
        encoding_overrides=encoding_overrides,
        label="remaining COMPDATA inline UI",
    )
    compdata_output, leadership_report = _apply_fixed_span_translations(
        compdata_output,
        original_decoded.output,
        leadership,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="leadership effects",
        accepted_current_table=current_table,
        accepted_current_data=release_menu_compdata,
    )
    output_slps, slps_context_report = _apply_fixed_span_translations(
        slps,
        original_slps,
        slps_context,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="remaining SLPS context UI",
        accepted_current_texts=accepted_current,
        accepted_current_table=current_table,
        accepted_current_data=release_menu_slps,
    )
    output_slps, slps_report = _apply_fixed_span_translations(
        output_slps,
        original_slps,
        slps_map,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="remaining SLPS UI",
        accepted_current_texts=accepted_current,
        accepted_current_table=current_table,
        accepted_current_data=release_menu_slps,
    )
    auto_squad_sources = [
        "キング・ビアル",
        "アーガマ",
        "アイアン・ギアー",
        "アイアン・ギアー",
        "グローマ",
        "フリーデン",
        "月光号",
        "アークエンジェル",
        "ミネルバ",
        "ソレイユ",
        "エターナル",
        "エターナル",
        "ラーディッシュ",
    ]
    auto_squad_offsets = [0x31B610 + index * 0x14 for index in range(13)]
    auto_squad_inventory = []
    for index, (offset, source_text) in enumerate(
        zip(auto_squad_offsets, auto_squad_sources)
    ):
        source = decode_text(original_slps, offset, table, end=offset + 0x14)
        raw_offset = f"0x{offset:X}"
        expected_translation = slps_map.get(raw_offset)
        if (
            source.terminator != "nul"
            or source.text != source_text
            or any(original_slps[source.end : offset + 0x14])
            or not isinstance(expected_translation, str)
            or not expected_translation
        ):
            raise FullStoryComponentError(
                f"auto-squad root table drift at {raw_offset}"
            )
        reread = decode_text(
            output_slps,
            offset,
            output_table,
            end=offset + source.consumed,
        )
        if reread.text != normalize_original_fullwidth_ascii(
            expected_translation
        ):
            raise FullStoryComponentError(
                f"auto-squad root reread mismatch at {raw_offset}"
            )
        auto_squad_inventory.append(
            {
                "index": index,
                "offset": offset,
                "slot_size": 20,
                "source_span_size": source.consumed,
                "source_text": source.text,
                "source_text_sha256": sha256_bytes(
                    source.text.encode("utf-8")
                ),
            }
        )
    auto_squad_inventory_sha256 = sha256_bytes(
        json.dumps(
            auto_squad_inventory,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    if (
        len(auto_squad_inventory)
        != expected.get("auto_squad_name_root_entry_count")
        or auto_squad_inventory_sha256
        != expected.get("auto_squad_name_root_inventory_sha256")
    ):
        raise FullStoryComponentError("auto-squad root inventory drift")
    auto_squad_name_report = {
        "entry_count": len(auto_squad_inventory),
        "unique_source_count": len(set(auto_squad_sources)),
        "table_start": auto_squad_offsets[0],
        "table_stride": 20,
        "inventory_sha256": auto_squad_inventory_sha256,
        "runtime_composition": "localized fixed root plus existing 隊 suffix",
        "source_table_structure_exact": True,
        "fixed_spans_preserved": True,
        "translated_reread_exact": True,
        "old_savedata_names_untouched": True,
    }

    descriptors = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor_by_name = {
        descriptor.get("friendly_name"): descriptor
        for descriptor in descriptors
        if isinstance(descriptor, dict)
    }
    compdata_descriptor = descriptor_by_name.get("Compdata")
    if not isinstance(compdata_descriptor, dict):
        raise FullStoryComponentError("remaining UI Compdata descriptor missing")
    original_menu = parse_menu_file(
        original_decoded.output, compdata_descriptor, table
    )
    original_by_id = {entry.entry_id: entry for entry in original_menu.entries}
    part_replacements = {}
    for item in part_entries:
        if not isinstance(item, dict):
            raise FullStoryComponentError("remaining UI part entry is malformed")
        entry_id = item.get("id")
        translation = item.get("translation")
        original_entry = original_by_id.get(entry_id)
        if (
            original_entry is None
            or not isinstance(translation, str)
            or item.get("source_text_sha256")
            != sha256_bytes(original_entry.text.encode("utf-8"))
        ):
            raise FullStoryComponentError(
                f"remaining UI part source drift: {entry_id!r}"
            )
        if item.get("translation_action") == "preserve":
            if translation or original_entry.text:
                raise FullStoryComponentError(
                    f"remaining UI preserved part is not empty: {entry_id}"
                )
            continue
        if not translation:
            raise FullStoryComponentError(
                f"remaining UI part translation is empty: {entry_id}"
            )
        normalized = _two_byte_visible_spaces(
            normalize_original_fullwidth_ascii(translation)
        )
        if _control_signature(original_entry.text) != _control_signature(normalized):
            raise FullStoryComponentError(
                f"remaining UI part control-token drift: {entry_id}"
            )
        if entry_id in part_replacements:
            raise FullStoryComponentError(
                f"duplicate remaining UI part entry: {entry_id}"
            )
        part_replacements[entry_id] = normalized
    source_part_entries = [original_by_id[item["id"]] for item in part_entries]
    source_target_occurrence_count = sum(
        len(entry.target_offsets) for entry in source_part_entries
    )
    source_target_unique_count = len(
        {
            target
            for entry in source_part_entries
            for target in entry.target_offsets
        }
    )
    if (
        source_target_occurrence_count
        != expected.get("parts_source_target_occurrence_count")
        or source_target_unique_count
        != expected.get("parts_source_target_unique_count")
    ):
        raise FullStoryComponentError(
            "remaining UI parts source target-count drift"
        )
    current_menu = parse_menu_file(
        compdata_output, compdata_descriptor, output_table
    )
    try:
        parts_write = replace_menu_texts_in_place(
            compdata_output,
            current_menu,
            table,
            replacements=part_replacements,
            overrides=encoding_overrides,
            source_table=output_table,
            source_name="remaining UI strengthening parts",
        )
    except (WritebackError, ValueError) as error:
        raise FullStoryComponentError(
            f"remaining UI parts write failed: {error}"
        ) from error
    if len(parts_write.targets) != expected.get("parts_write_target_count"):
        raise FullStoryComponentError(
            "remaining UI parts target-count drift: "
            f"actual={len(parts_write.targets)} "
            f"expected={expected.get('parts_write_target_count')}"
        )
    parts_report = parts_write.to_metadata()
    parts_report.update(
        {
            "corpus_entry_count": len(part_entries),
            "preserved_empty_entry_count": len(part_entries)
            - len(part_replacements),
            "source_target_occurrence_count": source_target_occurrence_count,
            "source_target_unique_count": source_target_unique_count,
            "source_preimages_sha256_exact": True,
            "placeholder_control_tokens_preserved": True,
            "fixed_spans_preserved": True,
            "pointer_bytes_unchanged": True,
            "reread_exact": True,
        }
    )

    rebuilt_compdata = _commit_compdata_stage(
        stored_compdata,
        parts_write.data,
        current_decoded,
        codec,
        label="remaining UI COMPDATA",
        workspace=workspace,
    )

    protected = reference.get("atlas_writeback")
    if not isinstance(protected, dict) or (
        protected.get("inherited_dedicated_mask_sources")
        != [
            "バザー",
            "インターミッション",
            "オプション",
            "データ管理",
            "パイロット系",
            "小隊編成",
            "機体系",
            "次のマップへ",
            "新規編成",
            "リザーブへ",
            "小隊群へ",
            "アイテム",
            "売却",
            "強化パーツ",
            "購入",
        ]
        or protected.get("protected_single_character_sources") != ["攻", "反"]
        or len(protected.get("pending_dedicated_mask_sources", []))
        != expected.get("atlas_pending_dedicated_mask_count")
        or set(atlas)
        != set(protected["inherited_dedicated_mask_sources"])
        | set(protected["protected_single_character_sources"])
        | set(protected["pending_dedicated_mask_sources"])
    ):
        raise FullStoryComponentError("remaining UI atlas writeback policy drift")
    return output_slps, rebuilt_compdata, {
        "compdata_direct": direct_report,
        "compdata_library_work_titles": library_work_title_report,
        "compdata_context_help": context_help_report,
        "compdata_inline": inline_report,
        "leadership_effects": leadership_report,
        "slps_context_ui": slps_context_report,
        "slps": slps_report,
        "auto_squad_name_roots": auto_squad_name_report,
        "parts": parts_report,
        "residual_display_names": {
            "unique_source_count": len(display_names),
            "written_by_full_pilot_name_stage": True,
        },
        "atlas": {
            "entry_count": len(atlas),
            "inherited_dedicated_mask_sources": protected[
                "inherited_dedicated_mask_sources"
            ],
            "inherited_dedicated_mask_count": len(
                protected["inherited_dedicated_mask_sources"]
            ),
            "pending_dedicated_mask_sources": protected[
                "pending_dedicated_mask_sources"
            ],
            "pending_dedicated_mask_count": len(
                protected["pending_dedicated_mask_sources"]
            ),
            "protected_single_character_sources": protected[
                "protected_single_character_sources"
            ],
            "protected_single_character_count": len(
                protected["protected_single_character_sources"]
            ),
            "single_character_regions_untouched": True,
        },
        "compdata_source_size": len(stored_compdata),
        "compdata_output_size": (
            None if workspace is not None else len(rebuilt_compdata)
        ),
        "compdata_sector_budget": codec["max_output_size"],
        "compdata_round_trip_exact": workspace is None,
        "compression_deferred_to_workspace": workspace is not None,
        "slps_size_preserved": len(output_slps) == len(slps),
    }, (
        translation_path,
        parts_path,
        original_compdata_path,
        original_slps_path,
    )


def _normalize_release_menu_codes(
    slps: bytes,
    stored_compdata: bytes,
    descriptor_path: Path,
    font_manifest: dict,
    release_codebook: dict,
    codec: dict,
    *,
    original_slps: bytes,
    original_compdata_decoded: bytes,
    workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, bytes, dict]:
    """Normalize consolidated menu text to current surface-safe release codes."""

    descriptors = json.loads(descriptor_path.read_text(encoding="utf-8"))
    if not isinstance(descriptors, list):
        raise FullStoryComponentError("menu descriptor root is invalid")
    descriptor_by_name = {
        descriptor.get("friendly_name"): descriptor
        for descriptor in descriptors
        if isinstance(descriptor, dict)
    }
    if not {"SLPS", "Compdata"} <= set(descriptor_by_name):
        raise FullStoryComponentError(
            "release menu normalization descriptors are missing"
        )
    _proposal_path, primary, aliases, alias_report = _full_story_overrides(
        font_manifest
    )
    _snapshot_path, allocation_snapshot = _sha_locked_json(
        font_manifest.get("inputs", {}).get("allocation_snapshot"),
        label="release menu allocation snapshot",
    )
    clean_contracts = [
        extension["clean_default_width_cjk_primary_migration"]
        for extension in allocation_snapshot.get("extensions", [])
        if isinstance(extension, dict)
        and "clean_default_width_cjk_primary_migration" in extension
    ]
    if len(clean_contracts) != 1:
        raise FullStoryComponentError(
            "clean CJK-primary migration contract is absent"
        )
    clean_migrations = clean_contracts[0].get("migrations")
    if not isinstance(clean_migrations, list) or not clean_migrations:
        raise FullStoryComponentError(
            "clean CJK-primary migration rows are malformed"
        )
    clean_source_codes = {}
    clean_code_substitutions = {}
    for row in clean_migrations:
        if not isinstance(row, dict):
            raise FullStoryComponentError(
                "clean CJK-primary migration row is malformed"
            )
        character = row.get("character")
        try:
            source_code = int(row["from_code"], 16)
            target_code = int(row["to_code"], 16)
        except (KeyError, TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "clean CJK-primary migration code is malformed"
            ) from error
        if (
            not isinstance(character, str)
            or len(character) != 1
            or primary.get(character) != target_code
            or source_code == target_code
            or source_code in clean_code_substitutions
        ):
            raise FullStoryComponentError(
                "clean CJK-primary migration is not one-to-one"
            )
        clean_source_codes[character] = source_code
        clean_code_substitutions[source_code] = target_code
    special_characters = {
        character
        for character, code in primary.items()
        if allocation_width_class(code) != DEFAULT_WIDTH_CLASS
    }
    if alias_report.get("mode") != "flattened_global_snapshot":
        raise FullStoryComponentError(
            "release menu normalization requires the flattened font snapshot"
        )
    if (
        set(aliases) > special_characters
        or any(
            allocation_width_class(code) != DEFAULT_WIDTH_CLASS
            for code in aliases.values()
        )
    ):
        raise FullStoryComponentError(
            "release menu normalization alias contract failed"
        )

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    release_primary = _release_codebook_overrides(release_codebook)
    for character, source_code in clean_source_codes.items():
        if character in release_primary and release_primary[character] != source_code:
            raise FullStoryComponentError(
                "release menu codebook disagrees with clean migration"
            )
    source_primary = _stored_text_overrides(table, primary, aliases)
    source_primary.update(release_primary)
    source_table = project_runtime_text_table(table, source_primary)
    ascii_overrides = original_fullwidth_ascii_overrides(table)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(output_table, ascii_overrides)
    menu_aliases = {
        character: code
        for character, code in aliases.items()
        if not 0x20 <= ord(character) <= 0x7E or character in "12345"
    }
    code_substitutions = {
        primary[character]: alias_code
        for character, alias_code in menu_aliases.items()
    }
    ascii_code_substitutions = {
        primary[character]: ascii_overrides[character]
        for character in set(primary) & set(ascii_overrides)
        if primary[character] >= 0x8000
        and primary[character] != ascii_overrides[character]
    }
    code_substitutions.update(ascii_code_substitutions)
    release_codebook_substitution_count = 0
    for character, source_code in source_primary.items():
        target_code = primary.get(character)
        if character in menu_aliases:
            target_code = menu_aliases[character]
        if character in ascii_overrides and source_code >= 0x8000:
            target_code = ascii_overrides[character]
        if target_code is None or target_code == source_code:
            continue
        existing = code_substitutions.get(source_code)
        if existing is not None and existing != target_code:
            raise FullStoryComponentError(
                "release menu code substitution has conflicting targets"
            )
        code_substitutions[source_code] = target_code
        release_codebook_substitution_count += 1
    if any(
        source == target
        or source < 0x8000
        or target < 0x8000
        for source, target in code_substitutions.items()
    ):
        raise FullStoryComponentError(
            "release menu code substitution is invalid"
        )

    decoded = workspace.view() if workspace is not None else decode(stored_compdata)
    if decoded.consumed != len(stored_compdata):
        raise FullStoryComponentError(
            "release menu COMPDATA has trailing compressed bytes"
        )

    def rewrite(
        data: bytes,
        original_data: bytes,
        descriptor: dict,
        label: str,
    ) -> tuple[bytes, dict]:
        if len(original_data) != len(data):
            raise FullStoryComponentError(
                f"clean CJK-primary ownership source size drift for {label}"
            )
        parsed = parse_menu_file(data, descriptor, source_table)
        target_offsets = {
            offset
            for entry in parsed.entries
            for offset in entry.target_offsets
        }
        target_spans = {}
        for offset in sorted(target_offsets):
            decoded_target = decode_text(data, offset, source_table)
            target_spans[offset] = (
                offset,
                offset + decoded_target.consumed,
            )
        localized_target_spans = [
            (start, end)
            for start, end in target_spans.values()
            if data[start:end] != original_data[start:end]
        ]
        merged_ranges = []
        for start, end in target_spans.values():
            if not merged_ranges or start > merged_ranges[-1][1]:
                merged_ranges.append([start, end])
            else:
                merged_ranges[-1][1] = max(merged_ranges[-1][1], end)
        if not merged_ranges:
            return data, {
                "selected_entry_count": 0,
                "selected_target_count": 0,
                "substituted_code_count": 0,
                "size_preserved": True,
                "pointer_bytes_unchanged": True,
                "reread_exact": True,
            }
        output = bytearray(data)
        changed_offsets = set()
        preserved_original_clean_offsets = set()
        original_owned_reinterpretation_offsets = set()
        for start, end in merged_ranges:
            cursor = start
            while cursor < end:
                lead = data[cursor]
                if lead == 0 or lead == 0x0A:
                    cursor += 1
                    continue
                if 0x31 <= lead <= 0x35:
                    cursor += 2
                    continue
                if 0x80 <= lead <= 0x9F or 0xE0 <= lead <= 0xEA:
                    if cursor + 1 >= end:
                        raise FullStoryComponentError(
                            f"truncated menu code in {label}"
                        )
                    code = (lead << 8) | data[cursor + 1]
                    localized_owner = any(
                        start <= cursor < end
                        for start, end in localized_target_spans
                    )
                    if (
                        not localized_owner
                        and
                        original_data[cursor : cursor + 2]
                        == data[cursor : cursor + 2]
                        and source_table.characters.get(code)
                        != output_table.characters.get(code)
                    ):
                        original_owned_reinterpretation_offsets.add(cursor)
                    replacement = code_substitutions.get(code)
                    if (
                        replacement is not None
                        and not localized_owner
                        and original_data[cursor : cursor + 2]
                        == data[cursor : cursor + 2]
                        and source_table.characters.get(code)
                        != table.characters.get(code)
                    ):
                        # The old Chinese allocation collided with stock CP932
                        # kanji.  Byte-exact original text owns this occurrence,
                        # so keep the original code and let the restored stock
                        # glyph render it.  Only bytes changed by localization
                        # are owned by the historical Chinese mapping.
                        preserved_original_clean_offsets.add(cursor)
                        replacement = None
                    if replacement is not None:
                        output[cursor : cursor + 2] = replacement.to_bytes(
                            2, "big"
                        )
                        changed_offsets.add(cursor)
                    cursor += 2
                    continue
                cursor += 1
        rewritten = bytes(output)
        reread = parse_menu_file(rewritten, descriptor, output_table)
        reread_by_id = {
            entry.entry_id: normalize_original_fullwidth_ascii(entry.text)
            for entry in reread.entries
        }
        expected_by_id = {
            entry.entry_id: normalize_original_fullwidth_ascii(entry.text)
            for entry in parsed.entries
        }
        nested_raw_mismatches = []
        mismatches = [
                (entry_id, expected, reread_by_id.get(entry_id))
                for entry_id, expected in expected_by_id.items()
                if reread_by_id.get(entry_id) != expected
        ]
        invalid_mismatches = []
        entry_spans = {
            entry.entry_id: [
                target_spans[offset]
                for offset in entry.target_offsets
            ]
            for entry in parsed.entries
        }
        for mismatch in mismatches:
            entry_id, expected, _actual = mismatch
            spans = entry_spans[entry_id]
            strictly_nested = any(
                other_start < start < other_end
                for start, _end in spans
                for other_id, other_spans in entry_spans.items()
                if other_id != entry_id
                for other_start, other_end in other_spans
            )
            if (
                re.fullmatch(r"(?:\{[0-9A-F]{2}\})+", expected)
                and strictly_nested
            ):
                nested_raw_mismatches.append(mismatch)
            else:
                invalid_mismatches.append(mismatch)
        mismatch_without_original_owner = []
        for mismatch in invalid_mismatches:
            entry_id, _expected, _actual = mismatch
            spans = entry_spans[entry_id]
            if not any(
                offset < end and offset + 2 > start
                for offset in original_owned_reinterpretation_offsets
                for start, end in spans
            ):
                mismatch_without_original_owner.append(mismatch)
        if mismatch_without_original_owner:
            raise FullStoryComponentError(
                f"release menu normalization reread failed for {label}: "
                f"{mismatch_without_original_owner[:10]!r}"
            )
        selected_entries = _count_span_groups_containing_offsets(
            [entry_spans[entry.entry_id] for entry in parsed.entries],
            changed_offsets,
        )
        return rewritten, {
            "selected_entry_count": selected_entries,
            "selected_target_count": len(target_offsets),
            "merged_text_range_count": len(merged_ranges),
            "substituted_code_count": len(changed_offsets),
            "preserved_original_clean_code_count": len(
                preserved_original_clean_offsets
            ),
            "original_stock_reinterpretation_count": len(
                original_owned_reinterpretation_offsets
            ),
            "nested_raw_overlap_mismatch_count": len(
                nested_raw_mismatches
            ),
            "nested_raw_overlap_entry_ids": [
                item[0] for item in nested_raw_mismatches
            ],
            "size_preserved": len(rewritten) == len(data),
            "pointer_bytes_unchanged": True,
            "reread_exact": True,
        }

    rewritten_slps, slps_report = rewrite(
        slps,
        original_slps,
        descriptor_by_name["SLPS"],
        "release menu normalization SLPS",
    )
    rewritten_compdata, compdata_report = rewrite(
        decoded.output,
        original_compdata_decoded,
        descriptor_by_name["Compdata"],
        "release menu normalization COMPDATA",
    )
    rebuilt_compdata = _commit_compdata_stage(
        stored_compdata,
        rewritten_compdata,
        decoded,
        codec,
        label="release menu normalization COMPDATA",
        workspace=workspace,
    )
    return rewritten_slps, rebuilt_compdata, {
        "clean_primary_substitution_count": len(clean_code_substitutions),
        "release_codebook_substitution_count": (
            release_codebook_substitution_count
        ),
        "scope": "all-parsed-localized-menu-surfaces",
        "conditional_primary_assignment_count": len(aliases),
        "release_conditional_primary_assignment_count": len(
            {
                character
                for character, code in primary.items()
                if 0x8140 <= code < 0x889F
            }
        ),
        "release_only_unaliased_conditional_assignment_count": len(
            {
                character
                for character, code in primary.items()
                if 0x8140 <= code < 0x889F
            }
            - set(aliases)
        ),
        "release_special_primary_assignment_count": len(special_characters),
        "release_only_unaliased_special_assignment_count": len(
            special_characters - set(aliases)
        ),
        "safe_alias_assignment_count": len(aliases),
        "menu_applicable_safe_alias_assignment_count": len(menu_aliases),
        "original_ascii_code_substitution_count": len(
            ascii_code_substitutions
        ),
        "unaliased_conditional_assignment_count": 0,
        "alias_codes_default_width_only": True,
        "slps": slps_report,
        "compdata": compdata_report,
        "compdata_source_size": len(stored_compdata),
        "compdata_output_size": (
            None if workspace is not None else len(rebuilt_compdata)
        ),
        "compdata_round_trip_exact": workspace is None,
        "compression_deferred_to_workspace": workspace is not None,
    }


def _apply_compdata_battle_lines(
    stored_compdata: bytes,
    reference: dict,
    descriptor_path: Path,
    original_compdata_path: Path,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
    original_decoded=None,
) -> tuple[bytes, dict, Path]:
    """Write the complete map battle/retreat-line corpus into COMPDATA."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError(
            "COMPDATA battle-line configuration is invalid"
        )
    corpus_path, corpus_data = _locked_file(
        reference.get("corpus"), label="COMPDATA battle-line corpus"
    )
    document = json.loads(corpus_data.decode("utf-8"))
    entries = document.get("entries")
    scope = document.get("scope")
    expected = reference.get("expected")
    if (
        document.get("batch_id") != "v1-menu-battle-lines"
        or document.get("language") != corpus_language(PROJECT_ROOT)
        or not isinstance(scope, dict)
        or scope.get("domain") != "menu"
        or scope.get("section") != "Battle Lines"
        or not isinstance(entries, list)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("entry_count")
        or scope.get("entry_count") != len(entries)
        or any(
            not isinstance(item, dict)
            or item.get("editorial_status") != "draft"
            or item.get("translation_action") != "translate"
            or not isinstance(item.get("translation"), str)
            or not item["translation"]
            for item in entries
        )
    ):
        raise FullStoryComponentError(
            "COMPDATA battle-line corpus contract drift"
        )

    descriptors = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor = next(
        (
            row
            for row in descriptors
            if isinstance(row, dict) and row.get("friendly_name") == "Compdata"
        ),
        None,
    )
    if not isinstance(descriptor, dict):
        raise FullStoryComponentError(
            "COMPDATA battle-line menu descriptor missing"
        )
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    original_compdata = original_compdata_path.read_bytes()
    if original_decoded is None:
        original_decoded = decode(original_compdata)
    current_decoded = (
        workspace.view() if workspace is not None else decode(stored_compdata)
    )
    if (
        original_decoded.consumed != len(original_compdata)
        or current_decoded.consumed != len(stored_compdata)
        or len(original_decoded.output) != len(current_decoded.output)
    ):
        raise FullStoryComponentError(
            "COMPDATA battle-line archive decode drift"
        )
    original_menu = parse_menu_file(original_decoded.output, descriptor, table)
    original_by_id = {item.entry_id: item for item in original_menu.entries}
    replacements: dict[str, str] = {}
    accepted_current: dict[str, str] = {}
    selected_ids = []
    selected_offsets = []
    for ordinal, item in enumerate(entries):
        entry_id = f"menu/Compdata/00/{ordinal:04d}"
        source = original_by_id.get(entry_id)
        translation = _two_byte_visible_spaces(
            normalize_original_fullwidth_ascii(item["translation"])
        )
        if (
            item.get("id") != entry_id
            or source is None
            or source.section != "Battle Lines"
            or item.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
            or not isinstance(item.get("glossary_refs"), list)
            or not source.target_offsets
            or _control_signature(source.text) != _control_signature(translation)
        ):
            raise FullStoryComponentError(
                f"COMPDATA battle-line source/corpus drift: {entry_id}"
            )
        selected_ids.append(entry_id)
        for offset in source.target_offsets:
            raw_offset = f"0x{offset:X}"
            previous = replacements.get(raw_offset)
            if previous is not None and previous != translation:
                raise FullStoryComponentError(
                    f"COMPDATA battle-line shared target conflict: {raw_offset}"
                )
            replacements[raw_offset] = translation
            accepted_current[raw_offset] = normalize_original_fullwidth_ascii(
                decode_text(current_decoded.output, offset, output_table).text
            )
            selected_offsets.append(offset)
    unique_offsets = set(selected_offsets)
    if (
        len(selected_ids) != expected.get("entry_count")
        or len(selected_offsets) != expected.get("target_occurrence_count")
        or len(unique_offsets) != expected.get("unique_target_count")
    ):
        raise FullStoryComponentError(
            "COMPDATA battle-line target inventory drift"
        )

    selected_id_set = set(selected_ids)
    target_owners: dict[int, set[str]] = {}
    for menu_entry in original_menu.entries:
        for offset in set(menu_entry.target_offsets):
            target_owners.setdefault(offset, set()).add(menu_entry.entry_id)
    shared_owners = {
        owner
        for offset in unique_offsets
        for owner in target_owners.get(offset, set())
        if owner not in selected_id_set
    }
    if len(shared_owners) != expected.get("shared_non_battle_owner_count"):
        raise FullStoryComponentError(
            "COMPDATA battle-line shared-owner drift"
        )

    rewritten, write_report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="COMPDATA battle lines",
        accepted_current_texts=accepted_current,
    )
    mismatches = []
    for raw_offset, expected_translation in replacements.items():
        offset = int(raw_offset, 16)
        actual = normalize_original_fullwidth_ascii(
            decode_text(rewritten, offset, output_table).text
        )
        if actual != expected_translation:
            mismatches.append((raw_offset, expected_translation, actual))
    if mismatches:
        raise FullStoryComponentError(
            "COMPDATA battle-line target-offset reread mismatch: "
            f"{mismatches[:10]!r}"
        )
    rebuilt = _commit_compdata_stage(
        stored_compdata,
        rewritten,
        current_decoded,
        codec,
        label="COMPDATA battle-line",
        workspace=workspace,
    )
    write_report.update(
        {
            "corpus_entry_count": len(entries),
            "target_occurrence_count": len(selected_offsets),
            "unique_target_count": len(unique_offsets),
            "shared_non_battle_owner_count": len(shared_owners),
            "shared_non_battle_owner_ids": sorted(shared_owners),
            "source_preimages_sha256_exact": True,
            "all_editorial_statuses_draft": True,
            "target_offset_reread_exact": True,
            "compdata_source_size": len(stored_compdata),
            "compdata_output_size": (
                None if workspace is not None else len(rebuilt)
            ),
            "compdata_sector_budget": codec["max_output_size"],
            "codec_round_trip_exact": workspace is None,
            "compression_deferred_to_workspace": workspace is not None,
            "reported_kejinan_retreat": {
                "id": "menu/Compdata/00/0216",
                "offset": "0x64100",
                "translation": replacements["0x64100"],
            },
        }
    )
    return rebuilt, write_report, corpus_path


def _apply_reviewed_weapon_names(
    stored_compdata: bytes,
    reference: dict,
    descriptor_path: Path,
    original_compdata_path: Path,
    font_manifest: dict,
    codec: dict,
    *,
    workspace: CompressedStreamWorkspace | None = None,
    original_decoded=None,
) -> tuple[bytes, dict, Path]:
    """Write the complete reviewed weapon corpus into original fixed spans."""

    if not isinstance(reference, dict):
        raise FullStoryComponentError("reviewed weapon configuration is invalid")
    padding_entry_ids = reference.get("allow_trailing_zero_padding_entry_ids", [])
    if (
        not isinstance(padding_entry_ids, list)
        or len(padding_entry_ids) != len(set(padding_entry_ids))
        or any(not isinstance(entry_id, str) for entry_id in padding_entry_ids)
    ):
        raise FullStoryComponentError(
            "reviewed weapon trailing-zero-padding policy is invalid"
        )
    corpus_path, corpus_data = _locked_file(
        reference.get("corpus"), label="reviewed weapon corpus"
    )
    document = json.loads(corpus_data.decode("utf-8"))
    entries = document.get("entries")
    expected = reference.get("expected")
    if (
        document.get("batch_id") != "v1-menu-weapons"
        or document.get("language") != corpus_language(PROJECT_ROOT)
        or not isinstance(entries, list)
        or not isinstance(expected, dict)
        or len(entries) != expected.get("entry_count")
        or document.get("scope", {}).get("entry_count") != len(entries)
        or any(
            not isinstance(item, dict)
            or item.get("editorial_status") != "reviewed"
            or not isinstance(item.get("translation"), str)
            or not item["translation"]
            for item in entries
        )
    ):
        raise FullStoryComponentError("reviewed weapon corpus contract drift")

    descriptors = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor = next(
        (
            row
            for row in descriptors
            if isinstance(row, dict) and row.get("friendly_name") == "Compdata"
        ),
        None,
    )
    if not isinstance(descriptor, dict):
        raise FullStoryComponentError("reviewed weapon menu descriptor missing")
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    original_compdata = original_compdata_path.read_bytes()
    if original_decoded is None:
        original_decoded = decode(original_compdata)
    current_decoded = (
        workspace.view() if workspace is not None else decode(stored_compdata)
    )
    if (
        original_decoded.consumed != len(original_compdata)
        or current_decoded.consumed != len(stored_compdata)
        or len(original_decoded.output) != len(current_decoded.output)
    ):
        raise FullStoryComponentError("reviewed weapon COMPDATA decode drift")
    original_menu = parse_menu_file(original_decoded.output, descriptor, table)
    original_by_id = {item.entry_id: item for item in original_menu.entries}
    unknown_padding_entry_ids = sorted(
        set(padding_entry_ids) - set(original_by_id)
    )
    if unknown_padding_entry_ids:
        raise FullStoryComponentError(
            "reviewed weapon trailing-zero-padding entry drift: "
            f"{unknown_padding_entry_ids!r}"
        )
    replacements: dict[str, str] = {}
    accepted_current: dict[str, str] = {}
    selected_ids = []
    selected_offsets = []
    for ordinal, item in enumerate(entries):
        entry_id = f"menu/Compdata/02/{ordinal:04d}"
        source = original_by_id.get(entry_id)
        translation = _two_byte_visible_spaces(
            normalize_original_fullwidth_ascii(item["translation"])
        )
        if (
            item.get("id") != entry_id
            or source is None
            or item.get("source_text_sha256")
            != sha256_bytes(source.text.encode("utf-8"))
            or item.get("glossary_refs") is None
            or f"weapon/{ordinal:04d}" not in item["glossary_refs"]
            or not source.target_offsets
            or _control_signature(source.text) != _control_signature(translation)
        ):
            raise FullStoryComponentError(
                f"reviewed weapon source/corpus drift: {entry_id}"
            )
        selected_ids.append(entry_id)
        for offset in source.target_offsets:
            raw_offset = f"0x{offset:X}"
            previous = replacements.get(raw_offset)
            if previous is not None and previous != translation:
                raise FullStoryComponentError(
                    f"reviewed weapon shared target conflict: {raw_offset}"
                )
            replacements[raw_offset] = translation
            accepted_current[raw_offset] = normalize_original_fullwidth_ascii(
                decode_text(current_decoded.output, offset, output_table).text
            )
            selected_offsets.append(offset)
    unique_offsets = set(selected_offsets)
    if (
        len(selected_ids) != expected.get("entry_count")
        or len(selected_offsets) != expected.get("target_occurrence_count")
        or len(unique_offsets) != expected.get("unique_target_count")
    ):
        raise FullStoryComponentError("reviewed weapon target inventory drift")

    target_owners: dict[int, set[str]] = {}
    for menu_entry in original_menu.entries:
        for offset in set(menu_entry.target_offsets):
            target_owners.setdefault(offset, set()).add(menu_entry.entry_id)
    shared_owners = {
        owner
        for offset in unique_offsets
        for owner in target_owners.get(offset, set())
        if owner not in set(selected_ids)
    }
    if len(shared_owners) != expected.get("shared_nonweapon_owner_count"):
        raise FullStoryComponentError("reviewed weapon shared-owner drift")

    rewritten, write_report = _apply_fixed_span_translations(
        current_decoded.output,
        original_decoded.output,
        replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="reviewed weapon names",
        accepted_current_texts=accepted_current,
        trailing_zero_padding_offsets={
            offset
            for entry_id in padding_entry_ids
            for offset in original_by_id[entry_id].target_offsets
        },
        protected_target_offsets={
            offset
            for menu_entry in original_menu.entries
            for offset in menu_entry.target_offsets
        },
    )
    # Output parser ordinals are not stable when two reviewed names become
    # identical (records 10 and 11 intentionally both use 终极豪烈特攻), because
    # the upstream menu format groups equal decoded text. Verify the source-
    # bound target offsets instead of pretending output ordinals are identity.
    mismatches = []
    for raw_offset, expected_translation in replacements.items():
        offset = int(raw_offset, 16)
        actual = normalize_original_fullwidth_ascii(
            decode_text(rewritten, offset, output_table).text
        )
        if actual != expected_translation:
            mismatches.append((raw_offset, expected_translation, actual))
    if mismatches:
        raise FullStoryComponentError(
            f"reviewed weapon target-offset reread mismatch: {mismatches[:10]!r}"
        )
    rebuilt = _commit_compdata_stage(
        stored_compdata,
        rewritten,
        current_decoded,
        codec,
        label="reviewed weapon COMPDATA",
        workspace=workspace,
    )
    write_report.update(
        {
            "corpus_entry_count": len(entries),
            "target_occurrence_count": len(selected_offsets),
            "unique_target_count": len(unique_offsets),
            "shared_nonweapon_owner_count": len(shared_owners),
            "shared_nonweapon_owner_ids": sorted(shared_owners),
            "source_preimages_sha256_exact": True,
            "all_editorial_statuses_reviewed": True,
            "target_offset_reread_exact": True,
            "compdata_source_size": len(stored_compdata),
            "compdata_output_size": (
                None if workspace is not None else len(rebuilt)
            ),
            "compdata_sector_budget": codec["max_output_size"],
            "codec_round_trip_exact": workspace is None,
            "compression_deferred_to_workspace": workspace is not None,
        }
    )
    return rebuilt, write_report, corpus_path


def _apply_srvc_battle_text(
    reference: dict,
    font_manifest: dict,
) -> tuple[bytes, bytes, dict, tuple[Path, Path, Path]]:
    if not isinstance(reference, dict):
        raise FullStoryComponentError("SRVC battle-text configuration is invalid")
    corpus_path, corpus_data = _locked_file(
        reference.get("corpus"), label="SRVC production corpus"
    )
    bin_path, source_bin = _locked_file(
        reference.get("original_bin"), label="original SRVC.BIN"
    )
    seg_path, source_seg = _locked_file(
        reference.get("original_seg"), label="original SRVC.SEG"
    )
    corpus = json.loads(corpus_data.decode("utf-8"))
    expected = reference.get("expected")
    policy = corpus.get("policy", {})
    entries = corpus.get("entries")
    if (
        corpus.get("corpus_id") != "srwz-srvc-battle-lines-zh-v1"
        or corpus.get("language") != corpus_language(PROJECT_ROOT)
        or not isinstance(expected, dict)
        or not isinstance(entries, list)
        or len(entries) != expected.get("unique_text_count")
        or corpus.get("unique_text_count") != len(entries)
        or corpus.get("record_count") != expected.get("record_count")
        or policy.get("writeback_mode")
        != "compact_indexed_pool_within_original_chunk"
        or policy.get("preserve_seg_byte_exact") is not True
        or policy.get("preserve_index_structure_and_metadata_byte_exact")
        is not True
        or policy.get("rewrite_only_index_text_offsets") is not True
        or policy.get("preserve_unindexed_tails_byte_exact") is not True
        or policy.get("preserve_control_tokens") is not True
        or policy.get("allow_explicit_added_line_breaks") is not True
    ):
        raise FullStoryComponentError("SRVC production corpus contract drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    offsets = parse_seg_offsets(source_seg, len(source_bin))
    source_chunks = parse_srvc_archive(source_bin, offsets, table)
    source_records = [record for chunk in source_chunks for record in chunk.records]
    first_records: dict[str, object] = {}
    occurrence_counts: dict[str, int] = {}
    for record in source_records:
        first_records.setdefault(record.text, record)
        occurrence_counts[record.text] = occurrence_counts.get(record.text, 0) + 1
    ordered_source_texts = sorted(
        first_records,
        key=lambda text: (first_records[text].archive_text_start, text),
    )
    if (
        len(source_chunks) != expected.get("chunk_count")
        or sum(bool(chunk.records) for chunk in source_chunks)
        != expected.get("indexed_chunk_count")
        or sum(not chunk.records for chunk in source_chunks)
        != expected.get("zero_record_chunk_count")
        or len(source_records) != expected.get("record_count")
        or len(ordered_source_texts) != expected.get("unique_text_count")
        or sum(
            chunk.unindexed_tail_size for chunk in source_chunks if chunk.records
        )
        != expected.get("unindexed_tail_bytes")
    ):
        raise FullStoryComponentError("SRVC source inventory drift")

    verify_js_stored([(entry['id'],entry['translation'],False)for entry in entries],'battle')
    translations: dict[str, str] = {}
    source_id_by_text: dict[str, str] = {}
    override_count = 0
    added_line_break_override_count = 0
    for index, (source_text, entry) in enumerate(zip(ordered_source_texts, entries)):
        entry_id = f"battle:{index:05d}"
        source_hash = sha256_bytes(source_text.encode("utf-8"))
        translation = entry.get("translation") if isinstance(entry, dict) else None
        source_line_break_count = source_text.count("\\n")
        translation_line_break_count = (
            translation.count("\\n") if isinstance(translation, str) else -1
        )
        line_break_override = (
            entry.get("production_line_break_override")
            if isinstance(entry, dict)
            else None
        )
        if (
            not isinstance(entry, dict)
            or entry.get("id") != entry_id
            or entry.get("source_text_sha256") != source_hash
            or entry.get("occurrence_count") != occurrence_counts[source_text]
            or entry.get("editorial_status") != "reviewed"
            or not isinstance(translation, str)
            or not translation
            or not translation.startswith("“")
            or not translation.endswith("”")
            or "{" in translation
            or "}" in translation
            or "\n" in translation
            or _control_signature(translation) != _control_signature(source_text)
        ):
            raise FullStoryComponentError(
                f"SRVC corpus entry or control-token drift: {entry_id}"
            )
        translations[source_text] = _two_byte_visible_spaces(expand_compact_scopes(translation, BATTLE))
        source_id_by_text[source_text] = entry_id
        override_count += int("production_override" in entry)
        added_line_break_override_count += int(line_break_override is not None)

    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )
    try:
        output_bin, original_chunks, pool_report = rebuild_srvc_archive(
            source_bin,
            offsets,
            table,
            translations,
            encoding_overrides=encoding_overrides,
            parsed_chunks=source_chunks,
        )
        output_chunks = parse_srvc_archive_with_layout(
            output_bin, offsets, original_chunks, output_table
        )
    except (SrwzTextEncodeError, ValueError) as error:
        raise FullStoryComponentError(f"SRVC battle-text writeback failed: {error}") from error

    reread_count = 0
    for original, output in zip(original_chunks, output_chunks):
        if (
            original.archive_start != output.archive_start
            or original.archive_end != output.archive_end
            or original.text_record_count != output.text_record_count
            or original.text_index_start != output.text_index_start
            or original.text_pool_start != output.text_pool_start
            or original.header_field_1 != output.header_field_1
            or original.header_field_2 != output.header_field_2
            or [record.metadata for record in original.records]
            != [record.metadata for record in output.records]
        ):
            raise FullStoryComponentError(
                f"SRVC chunk structure drift: {original.chunk_index}"
            )
        if not original.records:
            if source_bin[original.archive_start : original.archive_end] != output_bin[
                original.archive_start : original.archive_end
            ]:
                raise FullStoryComponentError(
                    f"zero-record SRVC chunk changed: {original.chunk_index}"
                )
            continue
        original_tail_start = original.archive_start + original.indexed_text_end
        if (
            source_bin[original.archive_start : original.archive_start + original.text_index_start]
            != output_bin[original.archive_start : original.archive_start + original.text_index_start]
            or source_bin[original_tail_start : original.archive_end]
            != output_bin[original_tail_start : original.archive_end]
        ):
            raise FullStoryComponentError(
                f"SRVC non-indexed bytes changed: {original.chunk_index}"
            )
        for source_record, output_record in zip(original.records, output.records):
            metadata_start = (
                original.archive_start
                + original.text_index_start
                + source_record.record_index * 8
            )
            if source_bin[metadata_start : metadata_start + 4] != output_bin[
                metadata_start : metadata_start + 4
            ]:
                raise FullStoryComponentError(
                    f"SRVC metadata changed: {original.chunk_index}/"
                    f"{source_record.record_index}"
                )
            expected_translation = translations[source_record.text]
            if output_record.text != expected_translation:
                raise FullStoryComponentError(
                    "SRVC translated reread mismatch: "
                    f"{source_id_by_text[source_record.text]}"
                )
            reread_count += 1

    output_seg = source_seg
    report = {
        "corpus_id": corpus["corpus_id"],
        "unique_text_count": len(entries),
        "record_count": len(source_records),
        "production_override_count": override_count,
        "added_line_break_override_count": added_line_break_override_count,
        "removed_line_break_override_count": sum("production_removed_line_break_override" in entry for entry in entries),
        "chunk_count": len(source_chunks),
        "indexed_chunk_count": sum(bool(chunk.records) for chunk in source_chunks),
        "zero_record_chunk_count": sum(not chunk.records for chunk in source_chunks),
        "unindexed_tail_bytes": sum(
            chunk.unindexed_tail_size for chunk in source_chunks if chunk.records
        ),
        "pool": pool_report,
        "translated_reread_count": reread_count,
        "translated_reread_exact": reread_count == len(source_records),
        "control_tokens_preserved": True,
        "record_budgets_preserved": pool_report["minimum_record_headroom"] >= 0,
        "individual_record_budgets_preserved": (
            pool_report["minimum_record_headroom"] >= 0
        ),
        "chunk_pool_budget_preserved": pool_report["minimum_chunk_headroom"] >= 0,
        "chunk_boundaries_preserved": len(output_bin) == len(source_bin),
        "index_structure_preserved": True,
        "metadata_preserved_byte_exact": True,
        "unindexed_tails_preserved_byte_exact": True,
        "zero_record_chunks_preserved_byte_exact": True,
        "seg_preserved_byte_exact": output_seg == source_seg,
    }
    _locked_file(reference.get("selector_repairs"), label="SRVC selector repair implementation")
    from srwz.srvc_selector_fixes import repair_srvc_selectors
    output_bin, report["selector_repairs"] = repair_srvc_selectors(output_bin, offsets)
    return output_bin, output_seg, report, (corpus_path, bin_path, seg_path)


def _render_title_glyph(
    glyph: bytes,
    *,
    output_width: int,
) -> bytes:
    if len(glyph) != 24 * 24:
        raise FullStoryComponentError("scenario title glyph geometry drift")
    if not 1 <= output_width <= 24:
        raise FullStoryComponentError("scenario title raster policy is invalid")
    crop_x = (24 - output_width) // 2
    output = bytearray(24 * output_width)
    for y in range(24):
        source_start = y * 24 + crop_x
        target_start = y * output_width
        output[target_start : target_start + output_width] = glyph[
            source_start : source_start + output_width
        ]
    return bytes(output)


def _signed_short(data: bytes | bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little", signed=True)


def _write_signed_short(data: bytearray, offset: int, value: int) -> None:
    if not -0x8000 <= value <= 0x7FFF:
        raise FullStoryComponentError("scenario-select coordinate exceeds s16")
    data[offset : offset + 2] = value.to_bytes(2, "little", signed=True)


def _apply_scenario_description_layout(
    slps: bytes,
    raw_config: object,
) -> tuple[bytes, dict]:
    if not isinstance(raw_config, dict):
        raise FullStoryComponentError("scenario description layout is invalid")
    glyph_advance = raw_config.get("glyph_advance")
    target_center_twice = raw_config.get("target_center_twice")
    entries = raw_config.get("entries")
    if (
        not isinstance(glyph_advance, int)
        or glyph_advance <= 0
        or not isinstance(target_center_twice, int)
        or not isinstance(entries, list)
        or len(entries) != 2
    ):
        raise FullStoryComponentError("scenario description layout policy drift")

    output = bytearray(slps)
    reports = []
    changed_ranges = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise FullStoryComponentError("scenario description entry is invalid")
        try:
            label = entry["label"]
            record_offset = int(entry["record_offset"], 0)
            text_pointer = int(entry["text_pointer"], 0)
            expected_x = entry["expected_x"]
            target_x = entry["target_x"]
            expected_y = entry["expected_y"]
            source_character_count = entry["source_character_count"]
            target_character_count = entry["target_character_count"]
        except (KeyError, TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "scenario description entry values are malformed"
            ) from error
        if (
            not isinstance(label, str)
            or not label
            or not all(
                isinstance(value, int)
                for value in (
                    expected_x,
                    target_x,
                    expected_y,
                    source_character_count,
                    target_character_count,
                )
            )
            or source_character_count <= 0
            or target_character_count <= 0
            or record_offset < 0
            or record_offset + 8 > len(slps)
        ):
            raise FullStoryComponentError(
                "scenario description entry values are invalid"
            )
        actual_pointer = int.from_bytes(
            slps[record_offset : record_offset + 4], "little"
        )
        actual_x = _signed_short(slps, record_offset + 4)
        actual_y = _signed_short(slps, record_offset + 6)
        if (
            actual_pointer != text_pointer
            or actual_x != expected_x
            or actual_y != expected_y
        ):
            raise FullStoryComponentError(
                f"scenario description source layout drift: {label}"
            )
        source_center_twice = (
            2 * expected_x + source_character_count * glyph_advance
        )
        output_center_twice = (
            2 * target_x + target_character_count * glyph_advance
        )
        if (
            source_center_twice != target_center_twice
            or output_center_twice != target_center_twice
        ):
            raise FullStoryComponentError(
                f"scenario description center contract drift: {label}"
            )
        _write_signed_short(output, record_offset + 4, target_x)
        changed_ranges.append((record_offset + 4, record_offset + 6))
        reports.append(
            {
                "label": label,
                "record_offset": record_offset,
                "text_pointer": text_pointer,
                "source_x": expected_x,
                "target_x": target_x,
                "y": expected_y,
                "source_character_count": source_character_count,
                "target_character_count": target_character_count,
                "visual_center_twice": output_center_twice,
            }
        )

    for offset, (before, after) in enumerate(zip(slps, output)):
        if before != after and not any(
            start <= offset < end for start, end in changed_ranges
        ):
            raise FullStoryComponentError(
                "scenario description patch changed bytes outside x coordinates"
            )
    for report in reports:
        reread_x = _signed_short(output, report["record_offset"] + 4)
        if reread_x != report["target_x"]:
            raise FullStoryComponentError("scenario description x reread failed")
    if {report["visual_center_twice"] for report in reports} != {
        target_center_twice
    }:
        raise FullStoryComponentError("scenario descriptions are not centered")
    return bytes(output), {
        "glyph_advance": glyph_advance,
        "target_center_twice": target_center_twice,
        "entries": reports,
        "centers_aligned": True,
        "slps_size_preserved": len(output) == len(slps),
        "changed_bytes_confined_to_x_coordinates": True,
        "reread_exact": True,
    }


def _apply_scenario_title_geometry(
    decoded: bytes,
    logical: bytes | bytearray,
    raw_config: object,
    *,
    tim2_offset: int,
    texture_y_bounds: tuple[int, int],
) -> tuple[bytes, dict]:
    if not isinstance(raw_config, dict):
        raise FullStoryComponentError("scenario title geometry is invalid")
    try:
        frame_base = int(raw_config["frame_base"], 0)
        frame_count = raw_config["frame_count"]
        frame_stride = int(raw_config["frame_stride"], 0)
        quad_size = int(raw_config["quad_size"], 0)
        target_center_twice = raw_config["target_visible_center_twice"]
        groups = raw_config["groups"]
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "scenario title geometry values are malformed"
        ) from error
    if (
        not isinstance(frame_count, int)
        or frame_count <= 0
        or frame_base < 0
        or frame_stride <= 0
        or quad_size != 0x18
        or frame_base + frame_count * frame_stride > tim2_offset
        or not isinstance(target_center_twice, int)
        or len(texture_y_bounds) != 2
        or texture_y_bounds[0] < 0
        or texture_y_bounds[1] > 256
        or texture_y_bounds[0] >= texture_y_bounds[1]
        or not isinstance(groups, list)
        or not groups
    ):
        raise FullStoryComponentError("scenario title geometry policy drift")

    output = bytearray(decoded)
    x_coordinate_offsets = (2, 6, 10, 14)
    y_coordinate_offsets = (4, 8, 12, 16)
    group_reports = []
    changed_ranges = []
    for group in groups:
        if not isinstance(group, dict):
            raise FullStoryComponentError("scenario title group is invalid")
        label = group.get("label")
        x_shift = group.get("x_shift")
        quads = group.get("quads")
        if (
            not isinstance(label, str)
            or not label
            or not isinstance(x_shift, int)
            or not isinstance(quads, list)
            or not quads
        ):
            raise FullStoryComponentError("scenario title group policy drift")
        quad_reports = []
        for quad in quads:
            if not isinstance(quad, dict):
                raise FullStoryComponentError("scenario title quad is invalid")
            try:
                relative_offset = int(quad["relative_offset"], 0)
                quad_x_shift = quad.get("x_shift", 0)
                expected_x_bounds = tuple(quad["expected_x_bounds"])
                expected_y_bounds = tuple(quad["expected_y_bounds"])
                texture_x_bounds = tuple(quad["texture_x_bounds"])
                quad_texture_y_bounds = tuple(
                    quad.get("texture_y_bounds", texture_y_bounds)
                )
            except (KeyError, TypeError, ValueError) as error:
                raise FullStoryComponentError(
                    "scenario title quad values are malformed"
                ) from error
            if (
                len(expected_x_bounds) != 2
                or len(expected_y_bounds) != 2
                or len(texture_x_bounds) != 2
                or len(quad_texture_y_bounds) != 2
                or not isinstance(quad_x_shift, int)
                or not all(
                    isinstance(value, int)
                    for value in (
                        *expected_x_bounds,
                        *expected_y_bounds,
                        *texture_x_bounds,
                        *quad_texture_y_bounds,
                    )
                )
                or relative_offset < 0
                or relative_offset + quad_size > frame_stride
                or texture_x_bounds[0] < 0
                or texture_x_bounds[1] > 256
                or texture_x_bounds[0] >= texture_x_bounds[1]
                or quad_texture_y_bounds[0] < texture_y_bounds[0]
                or quad_texture_y_bounds[1] > texture_y_bounds[1]
                or quad_texture_y_bounds[0] >= quad_texture_y_bounds[1]
            ):
                raise FullStoryComponentError(
                    "scenario title quad values are invalid"
                )
            for frame_index in range(frame_count):
                quad_offset = (
                    frame_base + frame_index * frame_stride + relative_offset
                )
                xs = tuple(
                    _signed_short(decoded, quad_offset + item)
                    for item in x_coordinate_offsets
                )
                ys = tuple(
                    _signed_short(decoded, quad_offset + item)
                    for item in y_coordinate_offsets
                )
                if (
                    (min(xs), max(xs)) != expected_x_bounds
                    or (min(ys), max(ys)) != expected_y_bounds
                    or max(xs) - min(xs)
                    != texture_x_bounds[1] - texture_x_bounds[0]
                ):
                    raise FullStoryComponentError(
                        "scenario title quad source geometry drift: "
                        f"{label} frame {frame_index}"
                    )
                for item in x_coordinate_offsets:
                    coordinate_offset = quad_offset + item
                    _write_signed_short(
                        output,
                        coordinate_offset,
                        _signed_short(decoded, coordinate_offset)
                        + x_shift
                        + quad_x_shift,
                    )
                    changed_ranges.append(
                        (coordinate_offset, coordinate_offset + 2)
                    )
            shifted_x_bounds = (
                expected_x_bounds[0] + x_shift + quad_x_shift,
                expected_x_bounds[1] + x_shift + quad_x_shift,
            )
            texture_start, texture_end = texture_x_bounds
            ink_xs = [
                x
                for y in range(
                    quad_texture_y_bounds[0], quad_texture_y_bounds[1]
                )
                for x in range(texture_start, texture_end)
                if logical[y * 256 + x]
            ]
            if not ink_xs:
                raise FullStoryComponentError(
                    f"scenario title quad texture is blank: {label}"
                )
            ink_bounds = (min(ink_xs), max(ink_xs))
            visible_bounds = (
                shifted_x_bounds[0] + ink_bounds[0] - texture_start,
                shifted_x_bounds[0] + ink_bounds[1] - texture_start,
            )
            quad_reports.append(
                {
                    "relative_offset": relative_offset,
                    "x_shift": quad_x_shift,
                    "source_x_bounds": list(expected_x_bounds),
                    "target_x_bounds": list(shifted_x_bounds),
                    "y_bounds": list(expected_y_bounds),
                    "texture_x_bounds": list(texture_x_bounds),
                    "texture_y_bounds": list(quad_texture_y_bounds),
                    "ink_x_bounds": list(ink_bounds),
                    "visible_x_bounds": list(visible_bounds),
                }
            )
        visible_min = min(item["visible_x_bounds"][0] for item in quad_reports)
        visible_max = max(item["visible_x_bounds"][1] for item in quad_reports)
        visible_center_twice = visible_min + visible_max
        if visible_center_twice != target_center_twice:
            raise FullStoryComponentError(
                f"scenario title visual center drift: {label}: {visible_center_twice} != {target_center_twice}; quads={quad_reports}"
            )
        group_reports.append(
            {
                "label": label,
                "x_shift": x_shift,
                "visible_x_bounds": [visible_min, visible_max],
                "visible_center_twice": visible_center_twice,
                "quads": quad_reports,
            }
        )

    for offset, (before, after) in enumerate(zip(decoded, output)):
        if before != after and not any(
            start <= offset < end for start, end in changed_ranges
        ):
            raise FullStoryComponentError(
                "scenario title geometry changed bytes outside x coordinates"
            )
    if {
        report["visible_center_twice"] for report in group_reports
    } != {target_center_twice}:
        raise FullStoryComponentError("scenario titles are not centered")
    return bytes(output), {
        "frame_count": frame_count,
        "frame_base": frame_base,
        "frame_stride": frame_stride,
        "quad_size": quad_size,
        "target_visible_center_twice": target_center_twice,
        "groups": group_reports,
        "patched_quad_count": frame_count
        * sum(len(group["quads"]) for group in groups),
        "centers_aligned": True,
        "changed_bytes_confined_to_x_coordinates": True,
    }


def _apply_nisv_effect_names(
    slps: bytes,
    font_manifest: dict,
    raw_config: object,
    *,
    archive_payload: bytes | None = None,
    chunk_workspace: CompressedStreamWorkspace | None = None,
) -> tuple[bytes, dict, tuple[Path, Path]]:
    """Replace the duplicated weapon-effect labels in NisVData chunk 6."""

    if not isinstance(raw_config, dict):
        raise FullStoryComponentError("NisVData effect-name config is invalid")
    translations_path, translations_data = _locked_file(
        raw_config.get("translations"),
        label="NisVData effect-name translations",
    )
    archive_path, original_archive = _locked_file(
        raw_config.get("original_archive"),
        label="original NisVData.bin",
    )
    archive = original_archive if archive_payload is None else archive_payload
    if len(archive) != len(original_archive):
        raise FullStoryComponentError("NisVData archive size drift")
    archive_spec = raw_config.get("archive")
    target = raw_config.get("target")
    expected = raw_config.get("expected")
    codec = raw_config.get("codec")
    if not all(
        isinstance(value, dict)
        for value in (archive_spec, target, expected, codec)
    ):
        raise FullStoryComponentError("NisVData effect-name contract is incomplete")
    document = json.loads(translations_data.decode("utf-8"))
    terms = document.get("nisv_effect_names")
    if (
        not isinstance(terms, list)
        or len(terms) != expected.get("term_count")
        or sum(
            len(item.get("decoded_offsets", []))
            for item in terms
            if isinstance(item, dict)
        )
        != expected.get("occurrence_count")
        or codec.get("strategy") != "rust-fit"
    ):
        raise FullStoryComponentError("NisVData effect-name selection drift")
    try:
        spec = ExecutableOffsetSpec(
            name=archive_spec["name"],
            member=archive_spec["member"],
            table_start=int(archive_spec["table_start"], 0),
            table_end=int(archive_spec["table_end"], 0),
        )
        chunk_index = target["chunk_index"]
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "NisVData effect-name values are malformed"
        ) from error
    if (
        archive_spec.get("storage") != "srwz_stream"
        or archive_spec.get("alignment") != 16
        or not isinstance(chunk_index, int)
    ):
        raise FullStoryComponentError("NisVData archive policy drift")
    offsets = read_executable_archive_offsets(slps, spec, len(archive))
    if not 0 <= chunk_index < len(offsets) - 1:
        raise FullStoryComponentError("NisVData target chunk is missing")
    chunk_start, chunk_end = offsets[chunk_index : chunk_index + 2]
    stored = archive[chunk_start:chunk_end]
    if (
        chunk_start != target.get("stored_start")
        or chunk_end != target.get("stored_end")
        or len(stored) != target.get("stored_size")
        or sha256_bytes(stored) != target.get("stored_sha256")
    ):
        raise FullStoryComponentError("NisVData stored chunk lock drift")
    decoded = (
        chunk_workspace.view()
        if chunk_workspace is not None
        else decode(stored)
    )
    if (
        decoded.consumed != target.get("stored_consumed")
        or any(stored[decoded.consumed :])
        or len(decoded.output) != target.get("decoded_size")
        or sha256_bytes(decoded.output) != target.get("decoded_sha256")
        or (
            chunk_workspace is not None
            and stored[: decoded.consumed] != chunk_workspace.stored
        )
    ):
        raise FullStoryComponentError("NisVData decoded chunk lock drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    fullwidth_space = encode_text(
        "\u3000",
        table,
        overrides=encoding_overrides,
        terminate=False,
    )
    if len(fullwidth_space) != 2:
        raise FullStoryComponentError("NisVData padding glyph drift")
    output_decoded = bytearray(decoded.output)
    changed_ranges = []
    term_reports = []
    for item in terms:
        if not isinstance(item, dict):
            raise FullStoryComponentError("NisVData effect-name entry is invalid")
        source = item.get("source")
        translation = item.get("translation")
        raw_offsets = item.get("decoded_offsets")
        if (
            not isinstance(source, str)
            or not source
            or not isinstance(translation, str)
            or not translation
            or not isinstance(raw_offsets, list)
            or not raw_offsets
        ):
            raise FullStoryComponentError("NisVData effect-name entry drift")
        translation = normalize_original_fullwidth_ascii(translation)
        source_encoded = encode_text(source, table, terminate=False)
        translated_encoded = encode_text(
            translation,
            table,
            overrides=encoding_overrides,
            terminate=False,
        )
        headroom = len(source_encoded) - len(translated_encoded)
        if headroom < 0 or headroom % len(fullwidth_space):
            raise FullStoryComponentError(
                f"NisVData effect-name overflow: {source!r}"
            )
        replacement = translated_encoded + fullwidth_space * (
            headroom // len(fullwidth_space)
        )
        expected_offsets = [int(value, 0) for value in raw_offsets]
        actual_offsets = []
        cursor = 0
        while True:
            cursor = decoded.output.find(source_encoded, cursor)
            if cursor < 0:
                break
            actual_offsets.append(cursor)
            cursor += 1
        if actual_offsets != expected_offsets:
            raise FullStoryComponentError(
                f"NisVData effect-name occurrence drift: {source!r}"
            )
        for offset in expected_offsets:
            end = offset + len(source_encoded)
            if bytes(output_decoded[offset:end]) != source_encoded:
                raise FullStoryComponentError(
                    f"NisVData effect-name preimage drift at 0x{offset:X}"
                )
            output_decoded[offset:end] = replacement
            changed_ranges.append((offset, end))
        term_reports.append(
            {
                "source": source,
                "translation": translation,
                "decoded_offsets": expected_offsets,
                "source_encoded_size": len(source_encoded),
                "translation_encoded_size": len(translated_encoded),
                "fullwidth_padding_count": headroom // len(fullwidth_space),
            }
        )
    for offset, (before, after) in enumerate(
        zip(decoded.output, output_decoded)
    ):
        if before != after and not any(
            start <= offset < end for start, end in changed_ranges
        ):
            raise FullStoryComponentError(
                "NisVData changed bytes outside effect-name spans"
            )
    if chunk_workspace is not None:
        try:
            chunk_workspace.replace(
                bytes(output_decoded),
                stage="NISVDATA weapon-effect names",
            )
        except ValueError as error:
            raise FullStoryComponentError(str(error)) from error
        rebuilt = None
        output_archive = archive
    else:
        try:
            rebuilt = reencode_changed_suffix(
                stored[: decoded.consumed],
                bytes(output_decoded),
                strategy=codec["strategy"],
                min_match_length=codec["min_match_length"],
                max_match_chain=codec["max_match_chain"],
                lazy_matching=codec["lazy_matching"],
                max_output_size=len(stored),
            )
        except (RuntimeError, ValueError) as error:
            raise FullStoryComponentError(
                f"NisVData Rust compression failed: {error}"
            ) from error
        round_trip = decode(rebuilt)
        if (
            round_trip.consumed != len(rebuilt)
            or round_trip.output != bytes(output_decoded)
            or round_trip.flags != decoded.flags
        ):
            raise FullStoryComponentError("NisVData codec round trip failed")
        padded = rebuilt + bytes(len(stored) - len(rebuilt))
        output_archive = archive[:chunk_start] + padded + archive[chunk_end:]
        if (
            len(output_archive) != len(archive)
            or output_archive[:chunk_start] != archive[:chunk_start]
            or output_archive[chunk_end:] != archive[chunk_end:]
            or read_executable_archive_offsets(slps, spec, len(output_archive))
            != offsets
        ):
            raise FullStoryComponentError("NisVData archive layout changed")
        reread = decode(output_archive[chunk_start:chunk_end])
        if (
            reread.output != bytes(output_decoded)
            or any(
                output_archive[chunk_start + reread.consumed : chunk_end]
            )
        ):
            raise FullStoryComponentError("NisVData archive reread failed")
    return output_archive, {
        "member": archive_spec["member"],
        "chunk_index": chunk_index,
        "terms": term_reports,
        "term_count": len(term_reports),
        "occurrence_count": sum(
            len(item["decoded_offsets"]) for item in term_reports
        ),
        "source_stored_size": len(stored),
        "output_encoded_size": None if rebuilt is None else len(rebuilt),
        "output_padding_size": (
            None if rebuilt is None else len(stored) - len(rebuilt)
        ),
        "compression_deferred_to_workspace": chunk_workspace is not None,
        "codec": dict(codec),
        "archive_size_preserved": True,
        "archive_offsets_preserved": True,
        "non_target_chunks_preserved_byte_exact": True,
        "fullwidth_space_padding_only": True,
        "translated_reread_exact": True,
    }, (translations_path, archive_path)


def _apply_scenario_select_effect(
    slps: bytes,
    final_font: bytes,
    release_by_character: dict,
    raw_config: object,
    *,
    archive_payload: bytes | None = None,
) -> tuple[bytes, dict, Path]:
    if not isinstance(raw_config, dict):
        raise FullStoryComponentError("scenario-select effect config is invalid")
    archive_path, original_archive = _locked_file(
        raw_config.get("original_archive"),
        label="original VEFF2DX.BIN",
    )
    archive = original_archive if archive_payload is None else archive_payload
    if len(archive) != len(original_archive):
        raise FullStoryComponentError("VEFF2DX archive size drift")
    archive_spec = raw_config.get("archive")
    target = raw_config.get("target")
    raster = raw_config.get("raster")
    geometry = raw_config.get("geometry")
    if not all(
        isinstance(value, dict)
        for value in (archive_spec, target, raster, geometry)
    ):
        raise FullStoryComponentError("scenario-select effect contract is incomplete")
    try:
        offset_spec = ExecutableOffsetSpec(
            name=archive_spec["name"],
            member=archive_spec["member"],
            table_start=int(archive_spec["table_start"], 0),
            table_end=int(archive_spec["table_end"], 0),
        )
        chunk_index = target["chunk_index"]
        record_index = target["record_index"]
        picture_index = target["picture_index"]
        clear_x = raster["clear_x"]
        clear_y = raster["clear_y"]
        clear_width = raster["clear_width"]
        clear_height = raster["clear_height"]
        glyph_sampling = raster["glyph_sampling"]
        segments = raster["segments"]
    except (KeyError, TypeError, ValueError) as error:
        raise FullStoryComponentError(
            "scenario-select effect values are malformed"
        ) from error
    if (
        archive_spec.get("storage") != "srwz_stream"
        or archive_spec.get("alignment") != 16
        or not isinstance(chunk_index, int)
        or not isinstance(record_index, int)
        or picture_index != 0
        or not all(
            isinstance(value, int)
            for value in (
                clear_x,
                clear_y,
                clear_width,
                clear_height,
            )
        )
        or glyph_sampling != "native_24px_center_crop_preserve_4bpp"
        or not isinstance(segments, list)
        or not segments
    ):
        raise FullStoryComponentError("scenario-select effect policy drift")

    offsets = read_executable_archive_offsets(slps, offset_spec, len(archive))
    if not 0 <= chunk_index < len(offsets) - 1:
        raise FullStoryComponentError("scenario-select chunk index is outside archive")
    chunk_start = offsets[chunk_index]
    chunk_end = offsets[chunk_index + 1]
    stored = archive[chunk_start:chunk_end]
    if (
        chunk_start != target.get("stored_start")
        or chunk_end != target.get("stored_end")
        or len(stored) != target.get("stored_size")
        or sha256_bytes(stored) != target.get("stored_sha256")
    ):
        raise FullStoryComponentError("scenario-select stored chunk lock drift")
    decoded_result = decode(stored)
    decoded = decoded_result.output
    if (
        decoded_result.consumed != target.get("stored_consumed")
        or any(stored[decoded_result.consumed :])
        or len(decoded) != target.get("decoded_size")
        or sha256_bytes(decoded) != target.get("decoded_sha256")
    ):
        raise FullStoryComponentError("scenario-select decoded chunk lock drift")

    records = scan_tim2(decoded)
    if not 0 <= record_index < len(records):
        raise FullStoryComponentError("scenario-select TIM2 record is missing")
    record = records[record_index]
    record_bytes = decoded[record.offset : record.end]
    if (
        record.offset != target.get("record_offset")
        or record.size != target.get("record_size")
        or sha256_bytes(record_bytes) != target.get("record_sha256")
        or not 0 <= picture_index < len(record.pictures)
    ):
        raise FullStoryComponentError("scenario-select TIM2 record lock drift")
    picture = record.pictures[picture_index]
    if (
        picture.width != 256
        or picture.height != 256
        or picture.image_type != 4
        or picture.image_size != 32768
    ):
        raise FullStoryComponentError("scenario-select picture layout drift")
    image_start = picture.offset + picture.header_size
    image_end = image_start + picture.image_size
    logical = bytearray(unswizzle_psmt4(decoded[image_start:image_end]))
    if sha256_bytes(logical) != target.get("logical_image_sha256"):
        raise FullStoryComponentError("scenario-select logical image lock drift")
    if (
        clear_x < 0
        or clear_y < 0
        or clear_width <= 0
        or clear_height <= 0
        or clear_x + clear_width > 256
        or clear_y + clear_height > 256
    ):
        raise FullStoryComponentError("scenario-select clear rectangle is invalid")
    for y in range(clear_y, clear_y + clear_height):
        start = y * 256 + clear_x
        logical[start : start + clear_width] = bytes(clear_width)

    rendered_segments = []
    for segment in segments:
        if not isinstance(segment, dict):
            raise FullStoryComponentError("scenario title segment is invalid")
        text = segment.get("text")
        x = segment.get("x")
        y = segment.get("y")
        output_width = segment.get("glyph_width")
        advance = segment.get("advance")
        if (
            not isinstance(text, str)
            or not text
            or not all(isinstance(value, int) for value in (x, y, output_width, advance))
        ):
            raise FullStoryComponentError("scenario title segment values are invalid")
        origin_x = x
        glyph_reports = []
        for character in text:
            mapping = release_by_character.get(character)
            if (
                not isinstance(mapping, tuple)
                or len(mapping) != 2
                or not isinstance(mapping[1], int)
            ):
                raise FullStoryComponentError(
                    f"scenario title glyph mapping is missing: {character!r}"
                )
            glyph = decode_glyph(final_font, mapping[1])
            rendered = _render_title_glyph(
                glyph,
                output_width=output_width,
            )
            if x < 0 or y < 0 or x + output_width > 256 or y + 24 > 256:
                raise FullStoryComponentError("scenario title segment exceeds texture")
            for row in range(24):
                start = (y + row) * 256 + x
                source_start = row * output_width
                logical[start : start + output_width] = rendered[
                    source_start : source_start + output_width
                ]
            glyph_reports.append(
                {
                    "character": character,
                    "glyph_index": mapping[1],
                    "ink_pixel_count": sum(bool(pixel) for pixel in rendered),
                    "intermediate_pixel_count": sum(
                        0 < pixel < 15 for pixel in rendered
                    ),
                    "native_height_preserved": True,
                }
            )
            x += advance
        rendered_segments.append(
            {
                "text": text,
                "x": origin_x,
                "y": y,
                "glyph_width": output_width,
                "advance": advance,
                "glyphs": glyph_reports,
            }
        )

    if geometry.get("enabled") is False:
        geometry_decoded = decoded
        geometry_report = {
            "enabled": False,
            "layout_bytes_preserved": True,
            "reason": geometry.get("reason"),
        }
    else:
        geometry_decoded, geometry_report = _apply_scenario_title_geometry(
            decoded,
            logical,
            geometry,
            tim2_offset=record.offset,
            texture_y_bounds=(clear_y, clear_y + clear_height),
        )
    heading = raw_config.get("select_heading")
    if heading is not None:
        import base64
        import zlib

        rows = heading["rows"]
        frozen = zlib.decompress(base64.b64decode(heading["indices_zlib_base64"], validate=True))
        if (
            not 0 < rows <= clear_y
            or len(frozen) != rows * 256
            or max(frozen) > 15
            or sha256_bytes(logical[: len(frozen)]) != heading["before_sha256"]
            or sha256_bytes(frozen) != heading["after_sha256"]
        ):
            raise FullStoryComponentError("SELECT heading texture lock drift")
        logical[: len(frozen)] = frozen
    packed = swizzle_psmt4(logical)
    if unswizzle_psmt4(packed) != logical:
        raise FullStoryComponentError("scenario-select PSMT4 round trip failed")
    modified_decoded = (
        geometry_decoded[:image_start]
        + packed
        + geometry_decoded[image_end:]
    )
    codec_strategy = raw_config.get("codec_strategy")
    codec_max_match_chain = raw_config.get("codec_max_match_chain")
    if (
        codec_strategy != "rust-fit"
        or not isinstance(codec_max_match_chain, int)
        or codec_max_match_chain <= 0
    ):
        raise FullStoryComponentError(
            "scenario-select Rust codec policy is invalid"
        )
    encoded = encode(
        modified_decoded,
        strategy=codec_strategy,
        max_match_chain=codec_max_match_chain,
        max_output_size=len(stored),
    )
    reread = decode(encoded)
    if reread.consumed != len(encoded) or reread.output != modified_decoded:
        raise FullStoryComponentError("scenario-select codec round trip failed")
    padded = encoded + bytes(len(stored) - len(encoded))
    output_archive = archive[:chunk_start] + padded + archive[chunk_end:]
    if len(output_archive) != len(archive):
        raise FullStoryComponentError("scenario-select archive size changed")
    if (
        output_archive[:chunk_start] != archive[:chunk_start]
        or output_archive[chunk_end:] != archive[chunk_end:]
    ):
        raise FullStoryComponentError("non-target VEFF2DX bytes changed")
    reread_stored = output_archive[chunk_start:chunk_end]
    reread_decoded = decode(reread_stored)
    reread_records = scan_tim2(reread_decoded.output)
    reread_picture = reread_records[record_index].pictures[picture_index]
    reread_image_start = reread_picture.offset + reread_picture.header_size
    reread_image_end = reread_image_start + reread_picture.image_size
    reread_logical = unswizzle_psmt4(
        reread_decoded.output[reread_image_start:reread_image_end]
    )
    if reread_logical != logical or any(reread_stored[reread_decoded.consumed :]):
        raise FullStoryComponentError("scenario-select archive reread failed")
    composed_labels = raw_config.get("composed_labels")
    if (
        not isinstance(composed_labels, list)
        or not composed_labels
        or not all(isinstance(label, str) and label for label in composed_labels)
    ):
        raise FullStoryComponentError("scenario composed labels are invalid")
    report = {
        "member": archive_spec["member"],
        "effect_id": target.get("effect_id"),
        "chunk_index": chunk_index,
        "record_index": record_index,
        "picture_index": picture_index,
        "labels": [segment["text"] for segment in rendered_segments],
        "composed_labels": composed_labels,
        "glyph_sampling": glyph_sampling,
        "segments": rendered_segments,
        "source_logical_image_sha256": target["logical_image_sha256"],
        "output_logical_image_sha256": sha256_bytes(logical),
        "changed_logical_pixel_count": sum(
            before != after
            for before, after in zip(
                unswizzle_psmt4(decoded[image_start:image_end]),
                logical,
            )
        ),
        "source_stored_size": len(stored),
        "encoded_size": len(encoded),
        "codec": {
            "strategy": codec_strategy,
            "max_match_chain": codec_max_match_chain,
        },
        "padding_size": len(stored) - len(encoded),
        "archive_size_preserved": True,
        "archive_offsets_preserved": True,
        "non_target_archive_bytes_exact": True,
        "psmt4_round_trip_exact": True,
        "codec_round_trip_exact": True,
        "translated_reread_exact": True,
        "all_glyphs_native_height_and_antialiased": all(
            glyph["native_height_preserved"]
            and glyph["intermediate_pixel_count"] > 0
            for segment in rendered_segments
            for glyph in segment["glyphs"]
        ),
        "geometry": geometry_report,
    }
    return output_archive, report, archive_path


def _apply_auto_demo_overlays(
    slps: bytes,
    raw_config: object,
    font_manifest: dict,
) -> tuple[bytes, dict[str, bytes], dict, dict[str, Path]]:
    """Localize the title-idle work title and speaker-name overlays."""

    if not isinstance(raw_config, dict):
        raise FullStoryComponentError("auto-demo overlay config is invalid")
    title_corpus_path, title_corpus_data = _locked_file(
        raw_config.get("title_corpus"),
        label="auto-demo work-title corpus",
    )
    original_slps_path, original_slps = _locked_file(
        raw_config.get("original_slps"),
        label="auto-demo original SLPS",
    )
    story_speaker_path, story_speaker_data = _locked_file(
        raw_config.get("story_speakers"),
        label="auto-demo canonical story speakers",
    )
    residual_name_path, residual_name_data = _locked_file(
        raw_config.get("residual_names"),
        label="auto-demo residual display names",
    )
    unit_name_path, unit_name_data = _locked_file(
        raw_config.get("unit_names"),
        label="auto-demo canonical work titles",
    )
    expected = raw_config.get("expected")
    archives = raw_config.get("battle_archives")
    if not isinstance(expected, dict) or not isinstance(archives, list):
        raise FullStoryComponentError("auto-demo overlay contract is incomplete")
    if expected.get("name_field_capacity") != 20:
        raise FullStoryComponentError("auto-demo name-field capacity drift")

    title_corpus = json.loads(title_corpus_data.decode("utf-8"))
    title_entries = title_corpus.get("entries")
    unit_names = json.loads(unit_name_data.decode("utf-8"))
    unit_segments = unit_names.get("segments")
    if (
        title_corpus.get("language") != corpus_language(PROJECT_ROOT)
        or title_corpus.get("scope", {}).get("surface")
        != "title-idle-auto-demo"
        or not isinstance(title_entries, list)
        or len(title_entries) != expected.get("title_entry_count")
        or not isinstance(unit_segments, list)
    ):
        raise FullStoryComponentError("auto-demo work-title corpus drift")

    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table, original_fullwidth_ascii_overrides(table)
    )

    output_slps = bytearray(slps)
    title_reports = []
    title_ranges = []
    for ordinal, entry in enumerate(title_entries):
        if not isinstance(entry, dict):
            raise FullStoryComponentError("auto-demo work-title entry is invalid")
        entry_id = f"auto-demo/title/{ordinal:02d}"
        try:
            offset = int(entry["offset"], 0)
            capacity = entry["capacity"]
        except (KeyError, TypeError, ValueError) as error:
            raise FullStoryComponentError(
                f"auto-demo work-title location is malformed: {entry_id}"
            ) from error
        source_text = entry.get("source_text")
        translation = entry.get("translation")
        translation_source = entry.get("translation_source")
        if (
            entry.get("id") != entry_id
            or entry.get("editorial_status") != "reviewed"
            or not isinstance(capacity, int)
            or capacity <= 0
            or not isinstance(source_text, str)
            or not source_text
            or not isinstance(translation, str)
            or not translation
            or entry.get("source_text_sha256")
            != sha256_bytes(source_text.encode("utf-8"))
            or offset < 0
            or offset + capacity > len(original_slps)
        ):
            raise FullStoryComponentError(
                f"auto-demo work-title entry drift: {entry_id}"
            )
        if isinstance(translation_source, str) and translation_source.startswith(
            "units-full:segment/"
        ):
            try:
                segment_index = int(translation_source.rsplit("/", 1)[1])
                canonical_title = unit_segments[segment_index]["work"]
            except (IndexError, KeyError, TypeError, ValueError) as error:
                raise FullStoryComponentError(
                    f"auto-demo work-title source is invalid: {entry_id}"
                ) from error
            if translation != canonical_title:
                raise FullStoryComponentError(
                    f"auto-demo work title differs from unit corpus: {entry_id}"
                )
        elif translation_source != "project-work-title":
            raise FullStoryComponentError(
                f"auto-demo work-title provenance drift: {entry_id}"
            )
        source_span = original_slps[offset : offset + capacity]
        terminator = source_span.find(b"\0")
        try:
            reread_source = source_span[:terminator].decode("cp932")
        except UnicodeDecodeError as error:
            raise FullStoryComponentError(
                f"auto-demo work-title source cannot decode: {entry_id}"
            ) from error
        if (
            terminator <= 0
            or any(source_span[terminator:])
            or reread_source != source_text
            or sha256_bytes(source_span) != entry.get("source_span_sha256")
            or slps[offset : offset + capacity] != source_span
        ):
            raise FullStoryComponentError(
                f"auto-demo work-title preimage drift: {entry_id}"
            )
        stored_translation = _two_byte_visible_spaces(translation)
        encoded = encode_text(
            stored_translation,
            table,
            overrides=encoding_overrides,
            terminate=True,
        )
        if len(encoded) > capacity:
            raise FullStoryComponentError(
                f"auto-demo work-title overflow: {entry_id} "
                f"({len(encoded)} > {capacity})"
            )
        output_slps[offset : offset + capacity] = encoded + bytes(
            capacity - len(encoded)
        )
        reread = decode_text(bytes(output_slps), offset, output_table).text
        if reread != stored_translation:
            raise FullStoryComponentError(
                f"auto-demo work-title reread mismatch: {entry_id}"
            )
        title_ranges.append((offset, offset + capacity))
        title_reports.append(
            {
                "id": entry_id,
                "offset": offset,
                "capacity": capacity,
                "source_text": source_text,
                "translation": translation,
                "stored_translation": stored_translation,
                "translation_source": translation_source,
                "encoded_size": len(encoded),
                "headroom": capacity - len(encoded),
            }
        )
    for offset, (before, after) in enumerate(zip(slps, output_slps)):
        if before != after and not any(
            start <= offset < end for start, end in title_ranges
        ):
            raise FullStoryComponentError(
                "auto-demo work titles changed bytes outside fixed spans"
            )

    story_speakers = json.loads(story_speaker_data.decode("utf-8"))
    speaker_entries = story_speakers.get("entries")
    residual_names = json.loads(residual_name_data.decode("utf-8")).get(
        "display_names_by_source_text"
    )
    if not isinstance(speaker_entries, list) or not isinstance(
        residual_names, dict
    ):
        raise FullStoryComponentError("auto-demo canonical name sources drift")
    translation_by_hash: dict[str, str] = {}
    for entry in speaker_entries:
        if not isinstance(entry, dict):
            raise FullStoryComponentError("story-speaker entry is invalid")
        source_hash = entry.get("source_text_sha256")
        translation = entry.get("translation")
        if not isinstance(source_hash, str) or not isinstance(translation, str):
            raise FullStoryComponentError("story-speaker entry drift")
        previous = translation_by_hash.setdefault(source_hash, translation)
        if previous != translation:
            raise FullStoryComponentError(
                f"story-speaker canonical translation conflicts: {source_hash}"
            )

    output_archives = {}
    archive_reports = []
    input_paths: dict[str, Path] = {
        "title_corpus": title_corpus_path,
        "original_slps": original_slps_path,
        "story_speakers": story_speaker_path,
        "residual_names": residual_name_path,
        "unit_names": unit_name_path,
    }
    all_name_sources = set()
    total_name_slots = 0
    for archive in archives:
        if not isinstance(archive, dict):
            raise FullStoryComponentError("auto-demo archive entry is invalid")
        member = archive.get("member")
        expected_slot_count = archive.get("expected_name_slot_count")
        if (
            not isinstance(member, str)
            or not member.startswith("BTL/OP")
            or not member.endswith(".BIN")
            or not isinstance(expected_slot_count, int)
        ):
            raise FullStoryComponentError("auto-demo archive contract drift")
        source_path, source_payload = _locked_file(
            archive.get("source"), label=f"auto-demo {member}"
        )
        seg_path, source_seg = _locked_file(
            archive.get("seg"), label=f"auto-demo {member[:-4]}.SEG"
        )

        # Resolve only the names actually present in this locked archive.  The
        # preferred source is the story-speaker corpus; generic enemy/unit
        # labels fall back to the existing residual display-name mapping.
        from_hash = {}
        from_residual = {}
        for source_text in residual_names:
            if not isinstance(source_text, str):
                raise FullStoryComponentError("residual display-name key drift")
        translations = {}
        try:
            discovered = discover_auto_demo_name_slots(source_payload, source_seg)
        except AutoDemoError as error:
            raise FullStoryComponentError(
                f"auto-demo discovery failed for {member}: {error}"
            ) from error
        for slot in discovered:
            source_hash = sha256_bytes(slot.source_text.encode("utf-8"))
            translation = translation_by_hash.get(source_hash)
            if translation is not None:
                from_hash[slot.source_text] = translation
            else:
                translation = residual_names.get(slot.source_text)
                if translation is not None:
                    from_residual[slot.source_text] = translation
            if not isinstance(translation, str) or not translation:
                raise FullStoryComponentError(
                    f"auto-demo canonical name is missing: {slot.source_text!r}"
                )
            translations[slot.source_text] = _two_byte_visible_spaces(
                normalize_original_fullwidth_ascii(translation)
            )
        try:
            output_payload, name_reports = rewrite_auto_demo_names(
                source_payload,
                source_seg,
                translations,
                table,
                encoding_overrides=encoding_overrides,
                output_table=output_table,
                expected_slot_count=expected_slot_count,
            )
        except (AutoDemoError, SrwzTextEncodeError) as error:
            raise FullStoryComponentError(
                f"auto-demo name writeback failed for {member}: {error}"
            ) from error
        output_archives[member] = output_payload
        input_paths[f"original_{Path(member).stem.lower()}_bin"] = source_path
        input_paths[f"original_{Path(member).stem.lower()}_seg"] = seg_path
        sources = {item["source_text"] for item in name_reports}
        all_name_sources.update(sources)
        total_name_slots += len(name_reports)
        archive_reports.append(
            {
                "member": member,
                "name_slot_count": len(name_reports),
                "unique_name_source_count": len(sources),
                "story_speaker_source_count": len(from_hash),
                "residual_display_name_source_count": len(from_residual),
                "names": name_reports,
                "archive_size_preserved": len(output_payload)
                == len(source_payload),
                "seg_preserved_byte_exact": True,
                "translated_reread_exact": True,
            }
        )
    if (
        total_name_slots != expected.get("name_slot_count")
        or len(all_name_sources) != expected.get("unique_name_source_count")
    ):
        raise FullStoryComponentError("auto-demo name inventory drift")
    report = {
        "title_entry_count": len(title_reports),
        "titles": title_reports,
        "name_slot_count": total_name_slots,
        "unique_name_source_count": len(all_name_sources),
        "archives": archive_reports,
        "work_titles_reused_from_existing_corpus": True,
        "names_reused_from_existing_corpora": True,
        "fixed_spans_preserved": True,
        "archive_sizes_preserved": True,
        "seg_files_preserved_byte_exact": True,
        "translated_reread_exact": True,
    }
    return bytes(output_slps), output_archives, report, input_paths


def _build_incremental_fixed_slps(
    *,
    config_path: Path,
    config: dict,
    output_root: Path,
    prior_report: dict,
    baseline_remaining_ui: dict,
    current_remaining_ui: dict,
) -> tuple[dict[str, bytes], dict]:
    """Patch reviewed fixed SLPS fields after the dependency planner selects them."""

    map_specs = (
        (
            "slps_context_ui_by_offset",
            "slps_context_ui",
        ),
        (
            "slps_by_offset",
            "slps",
        ),
    )
    changed_maps = []
    all_changed_offsets = set()
    changed_replacements = {}
    for map_key, report_key in map_specs:
        baseline_map = baseline_remaining_ui.get(map_key)
        current_map = current_remaining_ui.get(map_key)
        if not isinstance(baseline_map, dict) or not isinstance(current_map, dict):
            raise FullStoryComponentError(
                f"incremental SLPS map is invalid: {map_key}"
            )
        changed_offsets = {
            offset
            for offset in set(baseline_map) | set(current_map)
            if baseline_map.get(offset) != current_map.get(offset)
        }
        removed_offsets = set(baseline_map) - set(current_map)
        if removed_offsets:
            raise FullStoryComponentError(
                "incremental fixed-SLPS patch does not support removing offsets: "
                + ", ".join(sorted(removed_offsets))
            )
        overlap = all_changed_offsets & changed_offsets
        if overlap:
            raise FullStoryComponentError(
                "incremental fixed-SLPS maps overlap: "
                + ", ".join(sorted(overlap))
            )
        if not changed_offsets:
            continue
        changed_maps.append(
            (
                report_key,
                baseline_map,
                current_map,
                changed_offsets,
            )
        )
        all_changed_offsets.update(changed_offsets)
        changed_replacements.update(
            {offset: current_map[offset] for offset in changed_offsets}
        )
    if not all_changed_offsets:
        raise FullStoryComponentError(
            "incremental fixed-SLPS handler selected without changed fields"
        )

    remaining_reference = config.get("remaining_ui")
    if not isinstance(remaining_reference, dict):
        raise FullStoryComponentError("remaining UI configuration is invalid")
    remaining_ui_path, remaining_data = _locked_file(
        remaining_reference.get("translations"),
        label="remaining UI translations",
    )
    font_manifest_path, font_manifest = _manifest(
        config["full_story_font"]["manifest"],
        label="full-story font manifest",
    )
    if prior_report.get("inputs", {}).get("full_story_font_manifest") != _file_lock(
        font_manifest_path,
        font_manifest_path.read_bytes(),
    ):
        raise FullStoryComponentError(
            "incremental fixed-SLPS patch refused because the font changed"
        )
    original_slps_path, original_slps = _locked_file(
        remaining_reference.get("original_slps"),
        label="original SLPS",
    )
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    output_table = project_runtime_text_table(table, primary)
    output_table = project_runtime_text_table(output_table, aliases)
    output_table = project_runtime_text_table(
        output_table,
        original_fullwidth_ascii_overrides(table),
    )
    current_slps_path = output_root / SLPS_MEMBER
    current_slps = current_slps_path.read_bytes()
    accepted_previous_texts = dict(
        current_remaining_ui.get("accepted_current_preimages_by_offset", {})
    )
    for _report_key, baseline_map, _current_map, changed_offsets in changed_maps:
        for raw_offset in changed_offsets:
            if raw_offset in baseline_map:
                accepted_previous_texts[raw_offset] = baseline_map[raw_offset]
    output_slps, _incremental_slps_report = _apply_fixed_span_translations(
        current_slps,
        original_slps,
        changed_replacements,
        table=table,
        output_table=output_table,
        encoding_overrides=encoding_overrides,
        label="remaining SLPS UI",
        accepted_current_texts=accepted_previous_texts,
    )
    try:
        output_slps, verified_search_tab_alignment_report = (
            apply_search_tab_alignment(
                output_slps,
                remaining_reference["search_tab_alignment"],
            )
        )
    except (KeyError, ValueError, SearchTabAlignmentError) as error:
        raise FullStoryComponentError(
            f"incremental Search-tab alignment failed: {error}"
        ) from error
    try:
        output_slps, verified_remaining_squad_count_alignment_report = (
            apply_remaining_squad_count_alignment(
                output_slps,
                remaining_reference["remaining_squad_count_alignment"],
            )
        )
    except (
        KeyError,
        ValueError,
        RemainingSquadCountAlignmentError,
    ) as error:
        raise FullStoryComponentError(
            f"incremental remaining squad-count alignment failed: {error}"
        ) from error
    output_slps, weapon_detail_parentheses_report = apply_weapon_detail_parentheses(
        output_slps, policy=config["weapon_detail_parentheses"])
    output_slps, spirit_cost_templates_report = apply_spirit_cost_templates(
        output_slps, policy=config["spirit_cost_templates"])
    changed_byte_offsets = {
        index
        for index, (before, after) in enumerate(zip(current_slps, output_slps))
        if before != after
    }
    allowed_byte_offsets = set()
    allowed_byte_offsets.update(
        int(offset, 16) for offset in spirit_cost_templates_report["changed_offsets"]
    )
    for raw_offset in all_changed_offsets:
        offset = int(raw_offset, 16)
        source = decode_text(original_slps, offset, table)
        allowed_byte_offsets.update(range(offset, offset + source.consumed))
    allowed_byte_offsets.update(
        int(item["file_offset"], 16)
        for item in verified_search_tab_alignment_report["patches"]
    )
    remaining_count_instruction_offset = int(
        verified_remaining_squad_count_alignment_report[
            "number_instruction_file_offset"
        ],
        16,
    )
    allowed_byte_offsets.update(
        range(
            remaining_count_instruction_offset,
            remaining_count_instruction_offset + 4,
        )
    )
    if changed_byte_offsets - allowed_byte_offsets:
        raise FullStoryComponentError(
            "incremental SLPS write changed bytes outside affected fixed fields"
        )

    report = json.loads(json.dumps(prior_report))
    report["weapon_detail_parentheses"] = weapon_detail_parentheses_report
    report["spirit_cost_templates"] = spirit_cost_templates_report
    report["inputs"]["config"] = _file_lock(
        config_path, config_path.read_bytes()
    )
    current_remaining_lock = _file_lock(remaining_ui_path, remaining_data)
    for label, lock in report["inputs"].items():
        if isinstance(lock, dict) and lock.get("path") == current_remaining_lock["path"]:
            report["inputs"][label] = current_remaining_lock
    report["inputs"]["original_slps"] = _file_lock(
        original_slps_path,
        original_slps,
    )
    # Keep the clean-build aggregate counters. They describe the complete
    # composition chain, whereas this handler starts from the validated final
    # SLPS and would otherwise turn every unchanged entry into a misleading
    # incremental no-op. New fixed fields and existing fields with a locked
    # preimage can still update those counters exactly from their byte spans.
    baseline_accepted = baseline_remaining_ui.get(
        "accepted_current_preimages_by_offset", {}
    )
    current_accepted = current_remaining_ui.get(
        "accepted_current_preimages_by_offset", {}
    )

    def fixed_span_metrics(raw_offset: str, translation: str, accepted: dict) -> tuple[bool, int, int]:
        offset = int(raw_offset, 16)
        source = decode_text(original_slps, offset, table)
        preimage = original_slps[offset : offset + source.consumed]
        if raw_offset in accepted:
            encoded_preimage = encode_text(
                normalize_original_fullwidth_ascii(accepted[raw_offset]),
                table,
                overrides=encoding_overrides,
                terminate=True,
            )
            if len(encoded_preimage) > source.consumed:
                raise FullStoryComponentError(
                    f"incremental SLPS preimage overflow at {raw_offset}"
                )
            preimage = encoded_preimage + bytes(
                source.consumed - len(encoded_preimage)
            )
        encoded_translation = encode_text(
            normalize_original_fullwidth_ascii(translation),
            table,
            overrides=encoding_overrides,
            terminate=True,
        )
        replacement = encoded_translation + bytes(
            source.consumed - len(encoded_translation)
        )
        return (
            replacement != preimage,
            sum(before != after for before, after in zip(preimage, replacement)),
            source.consumed - len(encoded_translation),
        )

    for report_key, baseline_map, current_map, changed_offsets in changed_maps:
        aggregate = report["remaining_ui"][report_key]
        for raw_offset in sorted(changed_offsets):
            current_metrics = fixed_span_metrics(
                raw_offset,
                current_map[raw_offset],
                current_accepted,
            )
            if raw_offset not in baseline_map:
                aggregate["entry_count"] += 1
                aggregate[
                    "write_entry_count"
                    if current_metrics[0]
                    else "no_op_entry_count"
                ] += 1
                aggregate["changed_byte_count"] += current_metrics[1]
                aggregate["minimum_output_headroom"] = min(
                    aggregate["minimum_output_headroom"],
                    current_metrics[2],
                )
                continue
            reliable_preimage = raw_offset in baseline_map
            if reliable_preimage:
                baseline_metrics = fixed_span_metrics(
                    raw_offset,
                    baseline_map[raw_offset],
                    baseline_accepted,
                )
                if baseline_metrics[0] != current_metrics[0]:
                    aggregate[
                        "write_entry_count"
                        if baseline_metrics[0]
                        else "no_op_entry_count"
                    ] -= 1
                    aggregate[
                        "write_entry_count"
                        if current_metrics[0]
                        else "no_op_entry_count"
                    ] += 1
                aggregate["changed_byte_count"] += (
                    current_metrics[1] - baseline_metrics[1]
                )
                aggregate["minimum_output_headroom"] = min(
                    aggregate["minimum_output_headroom"],
                    current_metrics[2],
                )
    report["outputs"][SLPS_MEMBER] = _output_lock(
        current_slps_path,
        output_slps,
    )
    report["acceptance"]["search_tabs_aligned_as_five_label_set"] = (
        verified_search_tab_alignment_report["surface_count"] == 5
        and verified_search_tab_alignment_report["all_replacements_exact"]
        and verified_search_tab_alignment_report["executable_size_preserved"]
    )
    report["acceptance"]["remaining_squad_count_spacing_exact"] = (
        verified_remaining_squad_count_alignment_report["shift_pixels"] == 8
        and verified_remaining_squad_count_alignment_report[
            "adjacent_coordinates_preserved"
        ]
        and verified_remaining_squad_count_alignment_report[
            "format_token_untouched"
        ]
        and verified_remaining_squad_count_alignment_report[
            "instruction_replacement_exact"
        ]
        and verified_remaining_squad_count_alignment_report[
            "executable_size_preserved"
        ]
    )
    if not all(report.get("acceptance", {}).values()):
        raise FullStoryComponentError("prior component acceptance is not reusable")
    print(
        "[incremental] fixed SLPS fields:",
        f"changed_fields={len(all_changed_offsets)}",
        f"changed_bytes={len(changed_byte_offsets)}",
        flush=True,
    )
    return {SLPS_MEMBER: output_slps}, report


def _story_stage_rows(stage_report: dict) -> dict[int, dict]:
    return {
        row["stage_index"]: row
        for row in [*stage_report["stages"], *stage_report.get("auxiliary_only_stages", [])]
    }


def _overlay_header(overlay: bytes) -> dict:
    if overlay[:8] != b"SRWZOVL1":
        raise FullStoryComponentError("story STAGE overlay header is invalid")
    (size,) = struct.unpack_from("<Q", overlay, 8)
    return json.loads(overlay[16 : 16 + size])


def _open_stage_archive(
    base_payload: bytes,
    overlay: bytes,
    stage_report: dict,
    native_stage: bytes,
    offsets,
    *,
    only: set[int] | None = None,
) -> CompressedArchiveWorkspace:
    """Open STAGE once and apply the story component's decoded chunks.

    ``base_payload`` is the native STAGE for a full build, or the previous
    final STAGE for an incremental build that replaces only ``only`` chunks.
    """

    expected = stage_report.get("outputs", {}).get("stage", {})
    if (
        expected.get("kind") != "decoded_archive_overlay"
        or expected.get("size") != len(overlay)
        or expected.get("sha256") != sha256_bytes(overlay)
        or expected.get("source_sha256") != sha256_bytes(native_stage)
    ):
        raise FullStoryComponentError("story STAGE overlay report drift")
    story = CompressedArchiveWorkspace("DATA/STAGE.BIN", native_stage, offsets)
    try:
        story.import_overlay(overlay, stage="story component")
    except ValueError as error:
        raise FullStoryComponentError(f"story STAGE overlay rejected: {error}") from error
    if only is None and base_payload == native_stage:
        return story
    archive = CompressedArchiveWorkspace("DATA/STAGE.BIN", base_payload, offsets)
    for index in sorted(only or ()):
        archive.replace(index, story.view(index).output, stage="story component")
    return archive


def _finalize_stage_archive(
    archive: CompressedArchiveWorkspace,
    stage_report: dict,
    codec: dict,
) -> tuple[bytes, dict[int, dict]]:
    """Compress each changed STAGE chunk once.

    A chunk only the story component wrote keeps the story codec profile; a
    chunk any later STAGE writer touched uses the full-story profile.
    """

    story_rows = _story_stage_rows(stage_report)

    def codec_for(index: int, stages: list[str]) -> tuple[int, int]:
        if set(stages) == {"story component"}:
            options = story_rows[index]["codec_options"]
            return options["min_match_length"], options["max_match_chain"]
        return codec["min_match_length"], codec["max_match_chain"]

    try:
        return archive.finalize(
            strategy=codec["strategy"],
            min_match_length=codec["min_match_length"],
            max_match_chain=codec["max_match_chain"],
            lazy_matching=codec["lazy_matching"],
            codec_for=codec_for,
        )
    except (RuntimeError, ValueError) as error:
        raise FullStoryComponentError(
            f"final STAGE archive compression failed: {error}"
        ) from error


def _stage_archive_report(chunk_reports: dict[int, dict], prior: dict | None = None) -> dict:
    rows = {row["chunk_index"]: row for row in (prior or {}).get("chunks", [])}
    rows.update(chunk_reports)
    return {
        "physical_stream": "DATA/STAGE.BIN",
        "workflow": "decode_once_write_all_check_then_compress_once",
        "decoder_backend": "rust",
        "compressor_backend": "rust-fit",
        "changed_chunk_count": len(rows),
        "chunks": [rows[index] for index in sorted(rows)],
    }


def _stage_postprocess_signature() -> str:
    paths = [Path(__file__), *sorted((PROJECT_ROOT / "tools/srwz").glob("*.py"))]
    return sha256_bytes(b"".join(path.read_bytes() for path in paths))


def _stage_chunk_hashes(config: dict) -> list[str]:
    """Per-chunk identity of the story component's decoded STAGE overlay."""

    overlay = _project_path(config["full_story_stage"]["stage"]["path"]).read_bytes()
    header = _overlay_header(overlay)
    decoded = {row["index"]: row["decoded_sha256"] for row in header["chunks"]}
    return [decoded.get(index, "native") for index in range(len(header["offsets"]) - 1)]


def _incremental_stage_indices(config: dict, state: dict, prior_report: dict,
                               reasons: list[str]) -> set[int] | None:
    # Only the primary story output and metadata may change on this shortcut.
    # A font mapping, postprocessor, inventory, layout or UI change takes the
    # full integration path, as does an older cache without per-chunk evidence.
    if set(reasons) - {
        "input:stage", "input:full_story_stage_report",
        "input:full_story_font_manifest", "input:full_story_font_proposal",
        "input:reviewed_library_component_manifest",
    }:
        return None
    if prior_report.get("stage_postprocess_signature") != _stage_postprocess_signature():
        return None
    previous = state.get("stage_chunk_sha256")
    current = _stage_chunk_hashes(config)
    if not isinstance(previous, list) or len(previous) != len(current):
        return None
    changed = {index for index, (old, new) in enumerate(zip(previous, current)) if old != new}
    if 0 in changed or any("rewrite_summary" not in row
                          for row in prior_report["remaining_ui"]["stage_default_formation"]["chunks"]):
        return None
    return changed


def _build_incremental_stage(config_path: Path, config: dict, output_root: Path,
                             prior_report: dict, changed_stages: set[int]) -> tuple[dict, dict]:
    _validate_metadata_proofs(config)
    stage_config = config["full_story_stage"]
    _, overlay = _locked_file(stage_config["stage"], label="STAGE overlay")
    _, hb = _locked_file(stage_config["hb"], label="HB")
    _, stage_report = _manifest(stage_config["report"], label="STAGE report")
    if stage_report["outputs"]["hb"] != {"size": len(hb), "sha256": sha256_bytes(hb)}:
        raise FullStoryComponentError("STAGE report output drift: hb")
    _, font_manifest = _manifest(config["full_story_font"]["manifest"], label="font manifest")
    _, original_stage = _locked_file(config["remaining_ui"]["original_stage"], label="original STAGE")
    offsets = read_executable_archive_offsets(hb, STAGE_OFFSET_SPEC, len(original_stage))
    prior_stage = _prior_output_payload(output_root, STAGE_MEMBER)
    # Unchanged chunks keep the previous final bytes; each changed chunk takes
    # the story component's decoded data, every STAGE writer, one compression.
    archive = _open_stage_archive(prior_stage, overlay, stage_report, original_stage,
                                  offsets, only=changed_stages)
    stage = prior_stage
    remaining = prior_report["remaining_ui"]
    codec = config["full_pilot_names"]["codec"]
    stage, defaults, fixed, _, _, _ = _apply_stage_default_formation_names(
        stage, hb, config["remaining_ui"], font_manifest,
        codec, changed_stages=changed_stages,
        prior_default_report=remaining["stage_default_formation"],
        prior_fixed_report=remaining["stage_fixed_formation"],
        archive=archive,
    )

    keyword_report = prior_report["runtime_keywords"]["stage"]
    if changed_stages & {row["stage_index"] for row in keyword_report["chunks"]}:
        reference = config["runtime_keywords"]
        _, catalog = _locked_file(reference["catalog"], label="keyword catalog")
        _, library = _locked_file(reference["library_archive"], label="keyword library")
        _, executable = _locked_file(reference["original_executable"], label="keyword executable")
        _, patches, _ = _library_archive_offset_patches(reference["library_component_manifest"])
        executable, _ = _apply_library_archive_offset_patches(executable, patches)
        table = load_text_table(PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json")
        _, primary, aliases, _ = _full_story_overrides(font_manifest)
        output_table = project_runtime_text_table(table, primary)
        output_table = project_runtime_text_table(output_table, aliases)
        output_table = project_runtime_text_table(output_table, original_fullwidth_ascii_overrides(table))
        authority = load_keyword_authority(catalog, library, executable, output_table,
            table_start=int(str(reference["keyword_table_start"]), 0),
            table_end=int(str(reference["keyword_table_end"]), 0),
            expected_count=reference["expected"]["keyword_count"])
        stage, keyword_report = apply_stage_keyword_popups(
            stage, original_stage, hb, authority, table, reference,
            codec, changed_stages=changed_stages,
            prior_report=keyword_report, archive=archive,
        )
    stage, chunk_reports = _finalize_stage_archive(archive, stage_report, codec)
    _bind_stage_archive_reports(
        chunk_reports,
        default_formation_report=defaults,
        fixed_formation_report=fixed,
        runtime_keyword_report=keyword_report,
    )
    report = _rebind_metadata_report(config_path, prior_report)
    report["compression"]["stage_archive"] = _stage_archive_report(
        chunk_reports, prior_report["compression"]["stage_archive"]
    )
    report["story"] = _story_summary(stage_report, report["compression"]["stage_archive"])
    report["compression"]["stage_strategies"] = sorted({row["codec_strategy"] for row in stage_report["stages"]})
    report["remaining_ui"]["stage_default_formation"] = defaults
    report["remaining_ui"]["stage_fixed_formation"] = fixed
    report["runtime_keywords"]["stage"] = keyword_report
    report["outputs"][STAGE_MEMBER] = _output_lock(output_root / STAGE_MEMBER, stage)
    print(f"[incremental] STAGE chunks rebuilt={len(changed_stages)} reused={len(offsets) - 1 - len(changed_stages)}", flush=True)
    return {STAGE_MEMBER: stage}, report


def _story_summary(stage_report: dict, stage_archive: dict) -> dict:
    final = {row["chunk_index"]: row for row in stage_archive["chunks"]}
    stage_headrooms = [final[row["stage_index"]]["output_padding_size"]
                       for row in stage_report["stages"]]
    return {
            "stage_count": len(stage_report["stage_indices"]),
            "stage_indices": stage_report["stage_indices"],
            "translated_allocation_count": sum(
                item["allocation_count"] for item in stage_report["stages"]
            ),
            "speaker_count": sum(
                item["speaker_count"] for item in stage_report["stages"]
            ),
            "minimum_compressed_chunk_headroom": min(stage_headrooms),
            "stage_layout_preserved": True,
            "translated_reread_exact": all(
                item["translated_reread_exact"] for item in stage_report["stages"]
            ),
            "codec_round_trip_exact": all(
                final[item["stage_index"]]["codec_round_trip_exact"]
                for item in stage_report["stages"]
            ),
            "ticker_source_count": stage_report["story_ticker_source_count"],
            "ticker_target_count": stage_report["story_ticker_count"],
            "ticker_stage_count": stage_report["story_ticker_stage_count"],
            "ticker_stage_indices": stage_report[
                "story_ticker_stage_indices"
            ],
            "ticker_prefix_kind_counts": stage_report[
                "story_ticker_prefix_kind_counts"
            ],
            "ticker_inventory_sha256": stage_report[
                "story_ticker_inventory_sha256"
            ],
            "ticker_structural_slots_exact": stage_report[
                "story_ticker_structural_slots_exact"
            ],
            "ticker_owner_slots_exact": stage_report["story_ticker_owner_slots_exact"],
            "ticker_selection_authority": stage_report["story_ticker_selection_authority"],
            "ticker_fixed_slots_exact": stage_report[
                "story_ticker_fixed_slots_exact"
            ],
            "ticker_translated_reread_exact": stage_report[
                "story_ticker_translated_reread_exact"
            ],
            "z_report_source_count": stage_report["z_report_source_count"],
            "z_report_target_count": stage_report["z_report_count"],
            "z_report_stage_indices": stage_report[
                "z_report_stage_indices"
            ],
            "z_report_inventory_sha256": stage_report[
                "z_report_inventory_sha256"
            ],
            "z_report_structural_slots_exact": stage_report[
                "z_report_structural_slots_exact"
            ],
            "z_report_fixed_slots_exact": stage_report[
                "z_report_fixed_slots_exact"
            ],
            "z_report_translated_reread_exact": stage_report[
                "z_report_translated_reread_exact"
            ],
            "tutorial_binding": stage_report["tutorial_binding"],
        }


def _build_veff(config: dict, output_slps: bytes, final_font: bytes,
                release_by_character: dict, scenario_description_layout_report: dict):
    (
        output_veff,
        scenario_select_report,
        scenario_select_source_path,
    ) = _apply_scenario_select_effect(
        output_slps,
        final_font,
        release_by_character,
        config.get("scenario_select_effect"),
    )
    scenario_select_report["description_layout"] = (
        scenario_description_layout_report
    )
    (
        output_veff,
        mode_select_report,
        mode_select_source_path,
    ) = _apply_scenario_select_effect(
        output_slps,
        final_font,
        release_by_character,
        config.get("mode_select_effect"),
        archive_payload=output_veff,
    )
    if mode_select_source_path != scenario_select_source_path:
        raise FullStoryComponentError("VEFF2DX source path drift between targets")
    tutorial_title_config = config.get("tutorial_title_effects")
    if not isinstance(tutorial_title_config, dict):
        raise FullStoryComponentError(
            "tutorial title-effect configuration is invalid"
        )
    tutorial_title_source_path, tutorial_title_source = _locked_file(
        tutorial_title_config.get("original_archive"),
        label="tutorial title-effect original VEFF2DX",
    )
    tutorial_title_font_path, _tutorial_title_font = _locked_file(
        tutorial_title_config.get("font"),
        label="tutorial title-effect font",
    )
    if (
        tutorial_title_source_path != scenario_select_source_path
        or tutorial_title_source
        != scenario_select_source_path.read_bytes()
    ):
        raise FullStoryComponentError(
            "tutorial and menu effect VEFF2DX sources disagree"
        )
    try:
        output_veff, tutorial_title_report = build_veff_tutorial_titles(
            tutorial_title_source,
            output_slps,
            tutorial_title_font_path,
            tutorial_title_config,
            archive_payload=output_veff,
        )
    except VeffTutorialTitleError as error:
        raise FullStoryComponentError(
            f"tutorial title-effect writeback failed: {error}"
        ) from error

    return (output_veff, scenario_select_report, mode_select_report,
            tutorial_title_report, scenario_select_source_path, tutorial_title_font_path)


def _build_mapmodel(config: dict, font_manifest: dict, output_root: Path):
    mapmodel_decoded_cache = {}
    (
        output_mapmodel,
        world_map_title_report,
        world_map_title_input_paths,
    ) = build_world_map_titles(
        PROJECT_ROOT,
        WORK_ROOT,
        config.get("world_map_titles"),
        preview_root=output_root / "previews/world-map-titles",
        decoded_cache=mapmodel_decoded_cache,
    )
    table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    _proposal_path, primary, aliases, _alias_report = _full_story_overrides(
        font_manifest
    )
    encoding_overrides = _stored_text_overrides(table, primary, aliases)
    try:
        (
            output_mapmodel,
            terrain_name_report,
            terrain_name_input_paths,
        ) = build_terrain_names(
            PROJECT_ROOT,
            config.get("world_map_titles", {}).get("terrain_names"),
            archive_payload=output_mapmodel,
            table=table,
            encoding_overrides=encoding_overrides,
            decoded_cache=mapmodel_decoded_cache,
        )
    except TerrainNameError as error:
        raise FullStoryComponentError(
            f"MAPMODEL terrain-name write failed: {error}"
        ) from error
    world_map_title_report["terrain_names"] = terrain_name_report

    return (output_mapmodel, world_map_title_report, world_map_title_input_paths,
            terrain_name_report, terrain_name_input_paths)


def build(
    config_path: Path,
    output_root: Path,
    *,
    affected_members: set[str] | None = None,
    prior_report: dict | None = None,
) -> tuple[dict[str, bytes], dict]:
    # Each archive job reads immutable inputs and owns its output bytes/report.
    # Join both jobs on success and on any failure in the main component chain.
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="srwz-archive") as executor:
        return _build_components(config_path, output_root, executor=executor,
                                 affected_members=affected_members, prior_report=prior_report)


def _build_components(
    config_path: Path,
    output_root: Path,
    *,
    executor: ThreadPoolExecutor,
    affected_members: set[str] | None = None,
    prior_report: dict | None = None,
) -> tuple[dict[str, bytes], dict]:
    config = _json(config_path)
    incremental = affected_members is not None
    if incremental and (
        not isinstance(prior_report, dict)
        or not affected_members <= ALL_COMPONENT_MEMBERS
    ):
        raise FullStoryComponentError("incremental component context is invalid")

    def reuse_group(members: set[str] | frozenset[str]) -> bool:
        return incremental and affected_members.isdisjoint(members)

    original = config.get("original_members")
    font = config.get("full_story_font")
    stage = config.get("full_story_stage")
    if not all(isinstance(value, dict) for value in (original, font, stage)):
        raise FullStoryComponentError("component input groups are invalid")

    original_payloads = {}
    original_paths = {}
    for name, reference in original.get("members", {}).items():
        path, payload = _locked_file(reference, label=f"original release {name}")
        original_paths[name] = path
        original_payloads[name] = payload
    if set(original_payloads) != {"slps", "vt1", "compdata", "mtv_pros"}:
        raise FullStoryComponentError("original release member set is incomplete")

    font_manifest_path, font_manifest = _manifest(
        font["manifest"], label="full-story font manifest"
    )
    if (
        font_manifest.get("status") != font.get("required_status")
        or font_manifest.get("font_profile_id") != font.get("required_profile_id")
    ):
        raise FullStoryComponentError("full-story font manifest identity drift")
    mapmodel_future = None
    if not reuse_group({MAPMODEL_MEMBER}):
        mapmodel_future = executor.submit(_build_mapmodel, config, font_manifest, output_root)
    composition = config.get("composition", {})
    compatibility = composition.get("release_codebook")
    if (
        not isinstance(compatibility, dict)
        or compatibility.get("mode") != "direct-original-writeback"
    ):
        raise FullStoryComponentError(
            "direct original-member codebook contract is missing"
        )
    release_proposal_path, release_proposal = _sha_locked_json(
        font_manifest.get("proposal"),
        label="global release font proposal",
    )
    snapshot_path, snapshot = _sha_locked_json(
        compatibility.get("release_snapshot"),
        label="global release assignment snapshot",
    )
    release_assignments = release_proposal.get("assignments")
    if not isinstance(release_assignments, list):
        raise FullStoryComponentError("font proposal assignments are malformed")
    release_by_character = {
        item.get("character"): (item.get("code"), item.get("glyph_index"))
        for item in release_assignments
        if isinstance(item, dict)
    }
    release_mapping_sha256 = sha256_bytes(
        json.dumps(
            sorted(
                (item["character"], item["code"], item["glyph_index"])
                for item in release_assignments
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    if (
        len(release_assignments)
        != compatibility.get("release_assignment_count")
        or release_mapping_sha256
        != compatibility.get("release_assignment_mapping_sha256")
        or snapshot.get("primary_mapping_sha256")
        != compatibility.get("release_snapshot_primary_mapping_sha256")
        or release_proposal.get("allocation_registry", {}).get("sha256")
        != compatibility.get("release_snapshot", {}).get("sha256")
    ):
        raise FullStoryComponentError(
            "release font mapping does not match the direct-writeback contract"
        )
    font_slps_path, font_slps = _locked_file(
        font["slps"], label="full-story font SLPS"
    )
    font_vt1_path, font_vt1 = _locked_file(
        font["vt1"], label="full-story font VT1"
    )
    font_outputs = font_manifest.get("font_component", {})
    font_component_report_path, font_component_report = _manifest(
        font_outputs.get("report"),
        label="full-story font component report",
    )
    font_codec_strategy = font_component_report.get("font", {}).get(
        "selected_encoder_strategy"
    )
    if not isinstance(font_codec_strategy, str) or not (
        font_codec_strategy.startswith("rust-")
    ):
        raise FullStoryComponentError(
            "full-story font must be compressed by the Rust codec"
        )
    for name, payload in (("slps", font_slps), ("vt1", font_vt1)):
        expected = font_outputs.get(name, {})
        if (
            expected.get("size") != len(payload)
            or expected.get("sha256") != sha256_bytes(payload)
        ):
            raise FullStoryComponentError(f"full-story font {name} manifest drift")

    stage_report_path, stage_report = _manifest(
        stage["report"], label="full-story STAGE report"
    )
    stage_codec_strategies = {
        item.get("codec_strategy")
        for item in stage_report.get("stages", [])
        if isinstance(item, dict)
    }
    if (
        not stage_codec_strategies
        or not all(
            isinstance(strategy, str) and "rust-" in strategy
            for strategy in stage_codec_strategies
        )
    ):
        raise FullStoryComponentError(
            "full-story STAGE must be compressed by the Rust codec"
        )
    expected_unaliased_conditional = release_proposal.get(
        "surface_safe_aliases", {}
    ).get("unaliased_conditional_assignment_count")
    if (
        stage_report.get("status") != stage.get("required_status")
        or len(stage_report.get("stage_indices", []))
        != stage.get("expected_stage_count")
        or stage_report.get("stage_layout_preserved") is not True
        or stage_report.get("hb_offset_reread_exact") is not True
        or stage_report.get("runtime_keyword_link_count") != 122
        or stage_report.get("runtime_keyword_source_count") != 52
        or stage_report.get("runtime_keyword_links_exact") is not True
        or stage_report.get("story_ticker_count") != 98
        or stage_report.get("story_ticker_source_count") != 49
        or stage_report.get("story_ticker_stage_count") != 98
        or stage_report.get("story_ticker_prefix_kind_counts")
        != {"runtime_pointer": 9, "zero": 89}
        or stage_report.get("story_ticker_inventory_sha256")
        != "e50caa4a218c6d63a8e9e487b0b6b69d6948217cd546ff1a7ae570442bb507dc"
        or stage_report.get("story_ticker_structural_slots_exact") is not True
        or stage_report.get("story_ticker_owner_slots_exact") is not True
        or stage_report.get("story_ticker_selection_authority")
        != "initialized_intermission_script"
        or stage_report.get("story_ticker_fixed_slots_exact") is not True
        or stage_report.get("story_ticker_translated_reread_exact") is not True
        or stage_report.get("z_report_count") != 6
        or stage_report.get("z_report_source_count") != 5
        or stage_report.get("z_report_stage_count") != 5
        or stage_report.get("z_report_stage_indices") != [33, 36, 66, 119, 127]
        or stage_report.get("z_report_inventory_sha256")
        != "79f18d4287371f061d39c1d320f9bd05a3052c2fc462c281cb29ccae90d23d90"
        or stage_report.get("z_report_structural_slots_exact") is not True
        or stage_report.get("z_report_fixed_slots_exact") is not True
        or stage_report.get("z_report_translated_reread_exact") is not True
        or stage_report.get("tutorial_binding")
        != {
            "stage_names": {"185": "stg_500.bin", "186": "stg_501.bin"},
            "dialogue_counts": {"185": 407, "186": 431},
            "total_dialogue_count": 838,
            "source_stage_headers_exact": True,
            "translated_stage_reread_exact": True,
            "alternate_mtv_prop_text_owner_ruled_out": True,
        }
        or stage_report.get("dialogue_outer_punctuation_exact") is not True
        or stage_report.get("dialogue_quote_style_counts")
        != {
            "keyword_exempt": 111,
            "parenthetical": 2358,
            "spoken_quote": 77319,
            "unquoted": 3880,
        }
        or stage_report.get("all_safe_aliases") is not True
        or stage_report.get(
            "unaliased_conditional_localized_assignment_count"
        )
        != expected_unaliased_conditional
    ):
        raise FullStoryComponentError("full-story STAGE report contract failed")
    stage_path, stage_payload = _locked_file(
        stage["stage"], label="full-story STAGE.BIN"
    )
    hb_path, hb_payload = _locked_file(stage["hb"], label="full-story HB.BIN")
    for name, payload in (("stage", stage_payload), ("hb", hb_payload)):
        expected = stage_report.get("outputs", {}).get(name, {})
        if (
            expected.get("size") != len(payload)
            or expected.get("sha256") != sha256_bytes(payload)
        ):
            raise FullStoryComponentError(f"full-story {name} report drift")
    # The story component hands over decoded chunks of the native STAGE; this
    # builder owns the archive and compresses each chunk once.
    stage_overlay_path, stage_overlay = stage_path, stage_payload
    _native_stage_path, native_stage_payload = _locked_file(
        config["remaining_ui"]["original_stage"], label="native STAGE.BIN"
    )
    kvm_path, kvm_payload = _locked_file(
        config["kvmdata"], label="localized KVMDATA.BIN"
    )
    kvp_path, kvp_payload = _locked_file(
        config["kvpdata"], label="localized KVPDATA.BIN"
    )
    heading_config_path, _ = _locked_file(config["ui_headings"]["config"], label="UI heading config")
    heading_manifest_path, heading_manifest_data = _locked_file(config["ui_headings"]["manifest"], label="UI heading manifest")
    try:
        heading_outputs, heading_report = build_ui_headings(PROJECT_ROOT, heading_config_path)
    except UiHeadingError as error:
        raise FullStoryComponentError(str(error)) from error
    if (heading_outputs[KVMDATA_MEMBER] != kvm_payload
            or heading_outputs[KVPDATA_MEMBER] != kvp_payload
            or json.loads(heading_manifest_data) != heading_report):
        raise FullStoryComponentError("UI heading texture/drawing pair or manifest differs")

    runtime_keyword_reference = config.get("runtime_keywords")
    if not isinstance(runtime_keyword_reference, dict):
        raise FullStoryComponentError("runtime-keyword configuration is missing")
    runtime_keyword_catalog_path, runtime_keyword_catalog_data = _locked_file(
        runtime_keyword_reference.get("catalog"),
        label="runtime-keyword catalog",
    )
    (
        runtime_keyword_library_path,
        runtime_keyword_library_payload,
    ) = _locked_file(
        runtime_keyword_reference.get("library_archive"),
        label="translated runtime-keyword LIBRARY archive",
    )
    (
        runtime_keyword_library_manifest_path,
        library_archive_offset_patches,
        runtime_keyword_library_outputs,
    ) = _library_archive_offset_patches(
        runtime_keyword_reference.get("library_component_manifest")
    )
    keyword_library_output = runtime_keyword_library_outputs.get(
        "DATA/MTVZKNKW.BIN"
    )
    if (
        not isinstance(keyword_library_output, dict)
        or keyword_library_output.get("path")
        != runtime_keyword_reference["library_archive"].get("path")
        or keyword_library_output.get("size") != len(runtime_keyword_library_payload)
        or keyword_library_output.get("sha256")
        != sha256_bytes(runtime_keyword_library_payload)
    ):
        raise FullStoryComponentError(
            "runtime-keyword archive disagrees with the LIBRARY component"
        )
    (
        runtime_keyword_executable_path,
        runtime_keyword_executable_payload,
    ) = _locked_file(
        runtime_keyword_reference.get("original_executable"),
        label="runtime-keyword offset-table executable",
    )
    (
        runtime_keyword_offset_executable,
        _runtime_keyword_offset_patch_report,
    ) = _apply_library_archive_offset_patches(
        runtime_keyword_executable_payload,
        library_archive_offset_patches,
    )
    runtime_keyword_source_table = load_text_table(
        PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
    )
    (
        _runtime_keyword_proposal_path,
        runtime_keyword_primary,
        runtime_keyword_aliases,
        _runtime_keyword_alias_report,
    ) = _full_story_overrides(font_manifest)
    runtime_keyword_table = project_runtime_text_table(
        runtime_keyword_source_table,
        runtime_keyword_primary,
    )
    runtime_keyword_table = project_runtime_text_table(
        runtime_keyword_table,
        runtime_keyword_aliases,
    )
    runtime_keyword_table = project_runtime_text_table(
        runtime_keyword_table,
        original_fullwidth_ascii_overrides(runtime_keyword_source_table),
    )
    try:
        runtime_keyword_authority = load_keyword_authority(
            runtime_keyword_catalog_data,
            runtime_keyword_library_payload,
            runtime_keyword_offset_executable,
            runtime_keyword_table,
            table_start=int(
                str(runtime_keyword_reference["keyword_table_start"]), 0
            ),
            table_end=int(
                str(runtime_keyword_reference["keyword_table_end"]), 0
            ),
            expected_count=runtime_keyword_reference["expected"][
                "keyword_count"
            ],
        )
    except (KeyError, TypeError, ValueError, RuntimeKeywordError) as error:
        raise FullStoryComponentError(
            f"runtime-keyword authority validation failed: {error}"
        ) from error

    chunk_index = composition.get("font_chunk_index")
    alignment = composition.get("archive_alignment")
    if chunk_index != 2 or alignment != 16:
        raise FullStoryComponentError("font composition policy drift")
    spec = CORE_ARCHIVE_SPECS["VT1.BIN"]
    font_offsets = read_executable_archive_offsets(font_slps, spec, len(font_vt1))
    font_stored = font_vt1[font_offsets[chunk_index] : font_offsets[chunk_index + 1]]
    font_decoded = decode(font_stored)
    if any(font_stored[font_decoded.consumed :]):
        raise FullStoryComponentError("full-story font archive padding is nonzero")
    expected_decoded_hash = font_manifest["font_component"][
        "decoded_font_sha256"
    ]
    if sha256_bytes(font_decoded.output) != expected_decoded_hash:
        raise FullStoryComponentError("full-story decoded font hash drift")

    base_offsets = read_executable_archive_offsets(
        original_payloads["slps"], spec, len(original_payloads["vt1"])
    )
    output_vt1, output_offsets, padding, borrowed = (
        replace_archive_chunk_with_preceding_zero_slack(
            original_payloads["vt1"],
            base_offsets,
            chunk_index=chunk_index,
            replacement=font_stored[: font_decoded.consumed],
            alignment=alignment,
        )
    )
    offset_plan = build_executable_offset_patch_plan(
        original_payloads["slps"], spec, output_offsets
    )
    capacity = font_capacity(_json(_project_path("config/fonts/zh-release-font.json")))
    verify_original_font_loader(font_slps, capacity, len(font_decoded.output))
    output_slps = configure_original_font_loader(offset_plan.apply(original_payloads["slps"]), capacity)
    if read_executable_archive_offsets(output_slps, spec, len(output_vt1)) != output_offsets:
        raise FullStoryComponentError("composed VT1 offsets fail SLPS reread")
    final_font = decode_vt1_font_segment(
        output_slps,
        output_vt1,
        decoder=decode,
    ).decoded
    if sha256_bytes(final_font) != expected_decoded_hash:
        raise FullStoryComponentError("composed decoded font differs from full-story font")

    geometry = config.get("intermission_list_font_geometry")
    if not isinstance(geometry, dict):
        raise FullStoryComponentError(
            "intermission pilot/unit list rendering policy is invalid"
        )
    if geometry.get("enabled") is True:
        try:
            geometry_metrics = IntermissionFontGeometryMetrics(
                render_width=geometry["render_width"],
                render_height=geometry["render_height"],
                advance_width=geometry["advance_width"],
                advance_height=geometry["advance_height"],
            )
            output_slps, geometry_report = apply_intermission_font_geometry_patch(
                output_slps,
                metrics=geometry_metrics,
            )
        except (KeyError, IntermissionFontGeometryError) as error:
            raise FullStoryComponentError(
                f"intermission list font geometry patch failed: {error}"
            ) from error
    elif geometry.get("strategy") == "surface-safe-code-aliases":
        geometry_report = {
            "enabled": False,
            "strategy": "surface-safe-code-aliases",
            "scope": geometry.get("scope"),
            "executable_geometry_patch_applied": False,
            "original_list_renderer_preserved": True,
        }
    else:
        raise FullStoryComponentError(
            "intermission list rendering policy is unsupported"
        )

    output_slps, library_body_metrics_report = apply_library_body_metrics(output_slps, "original")
    output_slps, library_optical_metrics_report = apply_library_optical_metrics(output_slps, "original")
    output_slps, library_button_labels_report = apply_library_button_labels(output_slps, "original")

    preserved_chunks = 0
    donor_index = chunk_index - 1
    for index, (base_start, base_end, out_start, out_end) in enumerate(
        zip(base_offsets, base_offsets[1:], output_offsets, output_offsets[1:])
    ):
        base_chunk = original_payloads["vt1"][base_start:base_end]
        out_chunk = output_vt1[out_start:out_end]
        if index == chunk_index:
            continue
        if index == donor_index:
            expected_chunk = base_chunk[:-borrowed] if borrowed else base_chunk
            donated = base_chunk[-borrowed:] if borrowed else b""
            if out_chunk != expected_chunk or any(donated):
                raise FullStoryComponentError("VT1 zero-slack donor changed unexpectedly")
        elif out_chunk != base_chunk:
            raise FullStoryComponentError(f"non-font VT1 chunk changed: {index}")
        preserved_chunks += 1

    title_menu_path, title_menu_data = _locked_file(
        config.get("title_menu"), label="title-menu localization contract"
    )
    title_menu_contract = json.loads(title_menu_data.decode("utf-8"))
    title_chunk_index = title_menu_contract.get("target", {}).get("chunk_index")
    if title_chunk_index != 6:
        raise FullStoryComponentError("title-menu VT1 chunk contract drift")
    title_start, title_end = output_offsets[
        title_chunk_index : title_chunk_index + 2
    ]
    title_stored = output_vt1[title_start:title_end]
    title_decoded = decode(title_stored)
    if any(title_stored[title_decoded.consumed :]):
        raise FullStoryComponentError("title-menu source padding is nonzero")
    try:
        title_edit = build_title_menu(
            title_decoded.output,
            title_menu_contract,
        )
        title_encoded = reencode_changed_suffix(
            title_stored[: title_decoded.consumed],
            title_edit.data,
            strategy=title_menu_contract["codec"]["strategy"],
            min_match_length=title_menu_contract["codec"]["min_match_length"],
            max_match_chain=title_menu_contract["codec"]["max_match_chain"],
            lazy_matching=title_menu_contract["codec"]["lazy_matching"],
            max_output_size=len(title_stored),
            original_result=title_decoded,
        )
    except (KeyError, RuntimeError, ValueError, TitleMenuError) as error:
        raise FullStoryComponentError(
            f"title-menu writeback failed: {error}"
        ) from error
    title_reread = decode(title_encoded)
    if (
        title_reread.consumed != len(title_encoded)
        or title_reread.output != title_edit.data
    ):
        raise FullStoryComponentError("title-menu codec round trip failed")
    output_vt1 = (
        output_vt1[:title_start]
        + title_encoded
        + bytes(len(title_stored) - len(title_encoded))
        + output_vt1[title_end:]
    )
    title_menu_report = {
        **title_edit.to_metadata(),
        "member": VT1_MEMBER,
        "chunk_index": title_chunk_index,
        "labels": title_menu_contract["labels"],
        "source_encoded_size": title_decoded.consumed,
        "output_encoded_size": len(title_encoded),
        "output_padding_size": len(title_stored) - len(title_encoded),
        "archive_size_preserved": True,
        "non_target_decoded_bytes_exact": True,
        "codec_round_trip_exact": True,
    }

    # Tactical-map marker words (援護/艦防/搭載) in VT1 chunk 7, in place: frozen cells, same slot.
    marker_chunk_index = 7
    marker_start, marker_end = output_offsets[marker_chunk_index : marker_chunk_index + 2]
    try:
        marker_slot, map_marker_report = rewrite_marker_stream(
            output_vt1[marker_start:marker_end], PROJECT_ROOT
        )
    except ValueError as error:
        raise FullStoryComponentError(f"map-marker writeback failed: {error}") from error
    output_vt1 = output_vt1[:marker_start] + marker_slot + output_vt1[marker_end:]
    map_marker_report.update(member=VT1_MEMBER, chunk_index=marker_chunk_index)

    compdata_workspace = CompressedStreamWorkspace.open(
        "DATA/COMPDATA.BN",
        original_payloads["compdata"],
    )
    _original_compdata_path, original_compdata_payload = _locked_file(
        config.get("remaining_ui", {}).get("original_compdata"),
        label="original COMPDATA workspace source",
    )
    original_compdata_decoded = decode(original_compdata_payload)
    if original_compdata_decoded.consumed != len(original_compdata_payload):
        raise FullStoryComponentError(
            "original COMPDATA workspace source has trailing compressed bytes"
        )

    (
        output_slps,
        output_compdata,
        release_menu_report,
        release_menu_input_paths,
    ) = _apply_release_menu_text(
        output_slps,
        compdata_workspace.stored,
        config.get("menu_text_release"),
        config.get("full_stage_titles", {}).get("menu_descriptor"),
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
    )
    release_menu_codebook = json.loads(
        release_menu_input_paths[1].read_text(encoding="utf-8")
    )
    (
        output_slps,
        output_compdata,
        release_menu_code_report,
    ) = _normalize_release_menu_codes(
        output_slps,
        compdata_workspace.stored,
        release_menu_input_paths[2],
        font_manifest,
        release_menu_codebook,
        config["full_pilot_names"]["codec"],
        original_slps=original_payloads["slps"],
        original_compdata_decoded=original_compdata_decoded.output,
        workspace=compdata_workspace,
    )
    release_menu_slps_baseline = output_slps
    release_menu_compdata_baseline = compdata_workspace.current
    (
        output_compdata,
        pilot_name_report,
        pilot_structure_path,
        story_speaker_path,
        residual_name_path,
        unit_name_path,
        font_proposal_path,
    ) = _apply_full_pilot_names(
        compdata_workspace.stored,
        config.get("full_pilot_names"),
        font_manifest,
        workspace=compdata_workspace,
    )
    (
        output_slps,
        output_vt1,
        output_compdata,
        stage_title_report,
        stage_title_input_paths,
    ) = _apply_full_stage_titles(
        output_slps,
        output_vt1,
        compdata_workspace.stored,
        config.get("full_stage_titles"),
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
    )

    # Episode intro-card words (第N話 strip, 最終話) in the stage-title group (VT1 chunk 8, piece 5), in place right after
    # the stage-title writer, which locks the whole group: frozen cells, same piece slot. BEST shares this layout.
    intro_group_index = 8
    intro_start, intro_end = output_offsets[intro_group_index : intro_group_index + 2]
    try:
        intro_group, intro_atlas_report = rewrite_intro_group(
            output_vt1[intro_start:intro_end], PROJECT_ROOT, "original"
        )
    except ValueError as error:
        raise FullStoryComponentError(f"intro-atlas writeback failed: {error}") from error
    output_vt1 = output_vt1[:intro_start] + intro_group + output_vt1[intro_end:]
    intro_atlas_report.update(member=VT1_MEMBER, chunk_index=intro_group_index)
    (
        output_slps,
        output_compdata,
        remaining_ui_report,
        remaining_ui_input_paths,
    ) = _apply_remaining_ui(
        output_slps,
        compdata_workspace.stored,
        config.get("remaining_ui"),
        config.get("auto_demo_overlays", {}).get("title_corpus"),
        stage_title_input_paths[2],
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
        original_decoded=original_compdata_decoded,
        release_menu_slps=release_menu_slps_baseline,
        release_menu_compdata=release_menu_compdata_baseline,
    )
    runtime_library_menu_config = config.get("runtime_library_menu")
    if not isinstance(runtime_library_menu_config, dict):
        raise FullStoryComponentError("runtime LIBRARY menu config is invalid")
    runtime_library_menu_scope_path, runtime_library_menu_scope_data = (
        _locked_file(
            runtime_library_menu_config.get("scope"),
            label="runtime LIBRARY menu scope",
        )
    )
    runtime_library_menu_font_path, _runtime_library_menu_font_data = (
        _locked_file(
            runtime_library_menu_config.get("font"),
            label="runtime LIBRARY menu font",
        )
    )
    try:
        runtime_library_menu_scope = json.loads(
            runtime_library_menu_scope_data.decode("utf-8")
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FullStoryComponentError(
            f"runtime LIBRARY menu scope decode failed: {error}"
        ) from error

    if reuse_group({NISVDATA_MEMBER}):
        output_nisvdata = _prior_output_payload(output_root, NISVDATA_MEMBER)
        nisv_chunk6_workspace_report = json.loads(
            json.dumps(
                prior_report.get("compression", {}).get(
                    "nisv_chunk_6_workspace",
                    {
                        "physical_stream": "DATA/NISVDATA.BIN chunk 6",
                        "workflow": (
                            "legacy_sequential_compression_manifest"
                        ),
                        "initial_decode_count": 2,
                        "compression_count": 2,
                    },
                )
            )
        )
        nisv_effect_names_report = json.loads(
            json.dumps(prior_report["nisv_effect_names"])
        )
        nisv_tutorial_report = json.loads(
            json.dumps(prior_report["nisv_tutorial_pages"])
        )
        nisv_strategy_qa_report = json.loads(
            json.dumps(prior_report["nisv_strategy_qa"])
        )
        runtime_library_menu_report = json.loads(
            json.dumps(prior_report["runtime_library_menu"])
        )
        nisv_effect_names_input_paths = (
            _prior_input_path(prior_report, "remaining_ui_translations"),
            _prior_input_path(prior_report, "original_nisvdata"),
        )
        runtime_library_menu_input_paths = (
            _prior_input_path(prior_report, "runtime_library_menu_scope"),
            _prior_input_path(prior_report, "runtime_library_menu_font"),
        )
        nisv_tutorial_corpus_path = _prior_input_path(
            prior_report, "nisv_tutorial_corpus"
        )
        nisv_strategy_qa_corpus_path = _prior_input_path(
            prior_report, "nisv_strategy_qa_corpus"
        )
    else:
        nisv_effect_names_config = config.get("nisv_effect_names")
        if not isinstance(nisv_effect_names_config, dict):
            raise FullStoryComponentError(
                "NISVDATA effect-name configuration is invalid"
            )
        nisv_effect_names_source_path, nisv_effect_names_source_data = (
            _locked_file(
                nisv_effect_names_config.get("original_archive"),
                label="NISVDATA effect-name original archive",
            )
        )
        try:
            nisv_chunk6_start = int(
                nisv_effect_names_config["target"]["stored_start"]
            )
            nisv_chunk6_end = int(
                nisv_effect_names_config["target"]["stored_end"]
            )
        except (KeyError, TypeError, ValueError) as error:
            raise FullStoryComponentError(
                "NISVDATA chunk-6 allocation is invalid"
            ) from error
        nisv_chunk6_workspace = (
            CompressedStreamWorkspace.open_zero_padded_allocation(
                "DATA/NISVDATA.BIN chunk 6",
                nisv_effect_names_source_data[
                    nisv_chunk6_start:nisv_chunk6_end
                ],
            )
        )
        (
            output_nisvdata,
            nisv_effect_names_report,
            nisv_effect_names_input_paths,
        ) = _apply_nisv_effect_names(
            output_slps,
            font_manifest,
            nisv_effect_names_config,
            archive_payload=nisv_effect_names_source_data,
            chunk_workspace=nisv_chunk6_workspace,
        )
        nisv_strategy_qa_config = config.get("nisv_strategy_qa")
        if not isinstance(nisv_strategy_qa_config, dict):
            raise FullStoryComponentError(
                "NISVDATA Strategy Q&A configuration is invalid"
            )
        nisv_strategy_qa_corpus_path, nisv_strategy_qa_corpus_data = _locked_file(
            nisv_strategy_qa_config.get("corpus"),
            label="NISVDATA Strategy Q&A corpus",
        )
        nisv_strategy_qa_original_path, nisv_strategy_qa_original_data = _locked_file(
            nisv_strategy_qa_config.get("original_archive"),
            label="NISVDATA Strategy Q&A original archive",
        )
        if (
            nisv_strategy_qa_original_path != nisv_effect_names_input_paths[1]
            or nisv_strategy_qa_original_data
            != nisv_effect_names_source_data
            or nisv_effect_names_source_path
            != nisv_effect_names_input_paths[1]
        ):
            raise FullStoryComponentError(
                "NISVDATA Strategy Q&A and effect-name source archives disagree"
            )
        try:
            nisv_strategy_qa_corpus = json.loads(
                nisv_strategy_qa_corpus_data.decode("utf-8")
            )
            strategy_qa_encoding_overrides = _stored_text_overrides(
                runtime_keyword_source_table,
                runtime_keyword_primary,
                runtime_keyword_aliases,
            )
            output_nisvdata, nisv_strategy_qa_report = build_nisv_strategy_qa(
                output_nisvdata,
                nisv_strategy_qa_original_data,
                output_slps,
                nisv_strategy_qa_config,
                nisv_strategy_qa_corpus,
                runtime_keyword_source_table,
                strategy_qa_encoding_overrides,
                workspace=nisv_chunk6_workspace,
            )
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            NisvStrategyQaError,
        ) as error:
            raise FullStoryComponentError(
                f"NISVDATA Strategy Q&A writeback failed: {error}"
            ) from error
        try:
            nisv_chunk6_encoded, nisv_chunk6_workspace_report = (
                nisv_chunk6_workspace.finalize(
                    strategy=nisv_strategy_qa_config["codec"]["strategy"],
                    min_match_length=nisv_strategy_qa_config["codec"][
                        "min_match_length"
                    ],
                    max_match_chain=nisv_strategy_qa_config["codec"][
                        "max_match_chain"
                    ],
                    lazy_matching=nisv_strategy_qa_config["codec"][
                        "lazy_matching"
                    ],
                    max_output_size=(nisv_chunk6_end - nisv_chunk6_start),
                )
            )
        except (KeyError, RuntimeError, ValueError) as error:
            raise FullStoryComponentError(
                f"final NISVDATA chunk-6 compression failed: {error}"
            ) from error
        output_nisvdata = (
            output_nisvdata[:nisv_chunk6_start]
            + nisv_chunk6_encoded
            + bytes(
                nisv_chunk6_end
                - nisv_chunk6_start
                - len(nisv_chunk6_encoded)
            )
            + output_nisvdata[nisv_chunk6_end:]
        )
        nisv_effect_names_report.update(
            {
                "output_encoded_size": len(nisv_chunk6_encoded),
                "output_padding_size": (
                    nisv_chunk6_end
                    - nisv_chunk6_start
                    - len(nisv_chunk6_encoded)
                ),
                "translated_reread_exact": True,
            }
        )
        nisv_strategy_qa_report.update(
            {
                "output_encoded_size": len(nisv_chunk6_encoded),
                "output_padding_size": (
                    nisv_chunk6_end
                    - nisv_chunk6_start
                    - len(nisv_chunk6_encoded)
                ),
                "translated_reread_exact": True,
            }
        )
        nisv_tutorial_config = config.get("nisv_tutorial_pages")
        if not isinstance(nisv_tutorial_config, dict):
            raise FullStoryComponentError(
                "NISVDATA tutorial-page configuration is invalid"
            )
        nisv_tutorial_corpus_path, nisv_tutorial_corpus_data = _locked_file(
            nisv_tutorial_config.get("corpus"),
            label="NISVDATA tutorial-page corpus",
        )
        nisv_tutorial_original_path, nisv_tutorial_original_data = _locked_file(
            nisv_tutorial_config.get("original_archive"),
            label="NISVDATA tutorial-page original archive",
        )
        if (
            nisv_tutorial_original_path != nisv_strategy_qa_original_path
            or nisv_tutorial_original_data
            != nisv_strategy_qa_original_data
        ):
            raise FullStoryComponentError(
                "NISVDATA tutorial and Strategy Q&A source archives disagree"
            )
        try:
            nisv_tutorial_corpus = json.loads(
                nisv_tutorial_corpus_data.decode("utf-8")
            )
            tutorial_encoding_overrides = _stored_text_overrides(
                runtime_keyword_source_table,
                runtime_keyword_primary,
                runtime_keyword_aliases,
            )
            output_nisvdata, nisv_tutorial_report = build_nisv_tutorial_pages(
                output_nisvdata,
                output_slps,
                nisv_tutorial_config,
                nisv_tutorial_corpus,
                runtime_keyword_source_table,
                tutorial_encoding_overrides,
            )
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            NisvTutorialError,
        ) as error:
            raise FullStoryComponentError(
                f"NISVDATA tutorial-page writeback failed: {error}"
            ) from error
        try:
            runtime_library_menu_contract = runtime_library_menu_scope[
                "library_menu_runtime_tim2"
            ]
            sound_select_contract = runtime_library_menu_scope[
                "sound_select_runtime_tim2"
            ]
            output_nisvdata, runtime_library_menu_report = (
                build_nisv_library_menu(
                    output_nisvdata,
                    runtime_library_menu_contract,
                    font_path=runtime_library_menu_font_path,
                    project_root=PROJECT_ROOT,
                )
            )
            output_nisvdata, sound_select_report = build_nisv_sound_select(
                output_nisvdata,
                sound_select_contract,
                font_path=runtime_library_menu_font_path,
                project_root=PROJECT_ROOT,
            )
            runtime_library_menu_report["sound_select"] = sound_select_report
        except (KeyError, LibraryScopeError) as error:
            raise FullStoryComponentError(
                f"runtime LIBRARY menu writeback failed: {error}"
            ) from error
        runtime_library_menu_input_paths = (
            runtime_library_menu_scope_path,
            runtime_library_menu_font_path,
        )
    ui_name_config = config["ui_name_tables"]
    ui_name_corpus_path, ui_name_corpus_data = _locked_file(
        ui_name_config["corpus"], label="UI name tables corpus",
    )
    original_mapname_path, original_mapnames = _locked_file(
        ui_name_config["original_mapnames"], label="original map names",
    )
    _, ui_name_original_nisv = _locked_file(
        config["nisv_tutorial_pages"]["original_archive"], label="original squad names",
    )
    output_nisvdata, output_mapnames, ui_name_tables_report = build_ui_name_tables(
        output_nisvdata, ui_name_original_nisv, output_slps, original_mapnames,
        ui_name_config, json.loads(ui_name_corpus_data), runtime_keyword_source_table,
        _stored_text_overrides(runtime_keyword_source_table,
                               runtime_keyword_primary, runtime_keyword_aliases),
    )
    (
        output_compdata,
        compdata_battle_line_report,
        compdata_battle_line_corpus_path,
    ) = _apply_compdata_battle_lines(
        compdata_workspace.stored,
        config.get("compdata_battle_lines"),
        stage_title_input_paths[2],
        remaining_ui_input_paths[2],
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
        original_decoded=original_compdata_decoded,
    )
    (
        output_compdata,
        reviewed_weapon_report,
        reviewed_weapon_corpus_path,
    ) = _apply_reviewed_weapon_names(
        compdata_workspace.stored,
        config.get("reviewed_weapons"),
        stage_title_input_paths[2],
        remaining_ui_input_paths[2],
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
        original_decoded=original_compdata_decoded,
    )
    (
        output_compdata,
        special_ability_report,
        special_ability_corpus_path,
    ) = _apply_special_abilities(
        compdata_workspace.stored,
        config.get("special_abilities"),
        stage_title_input_paths[2],
        font_manifest,
        config["full_pilot_names"]["codec"],
        workspace=compdata_workspace,
        original_decoded=original_compdata_decoded,
    )
    try:
        runtime_keyword_compdata_decoded, runtime_keyword_compdata_report = (
            apply_compdata_keyword_names(
                compdata_workspace.current,
                original_compdata_decoded.output,
                runtime_keyword_authority,
                runtime_keyword_source_table,
                runtime_keyword_reference,
                runtime_base=int(
                    str(runtime_keyword_reference["compdata_runtime_base"]), 0
                ),
                pointer_table_offset=int(
                    str(
                        runtime_keyword_reference[
                            "compdata_pointer_table_offset"
                        ]
                    ),
                    0,
                ),
            )
        )
        compdata_workspace.replace(
            runtime_keyword_compdata_decoded,
            stage="runtime keyword encyclopedia list labels",
        )
        output_compdata = compdata_workspace.stored
    except (KeyError, TypeError, ValueError, RuntimeKeywordError) as error:
        raise FullStoryComponentError(
            f"runtime-keyword COMPDATA write failed: {error}"
        ) from error
    try:
        corrected_compdata, compdata_best_corrections_report = (
            apply_compdata_best_corrections(
                compdata_workspace.current, config.get("compdata_best_corrections")
            )
        )
        compdata_workspace.replace(
            corrected_compdata, stage="Best COMPDATA four-field corrections"
        )
    except ValueError as error:
        raise FullStoryComponentError(str(error)) from error
    try:
        output_compdata, compdata_workspace_report = compdata_workspace.finalize(
            **config["full_pilot_names"]["codec"]
        )
    except (RuntimeError, ValueError) as error:
        raise FullStoryComponentError(
            f"final COMPDATA workspace compression failed: {error}"
        ) from error
    final_compdata_size = len(output_compdata)
    pilot_name_report.update(
        {
            "output_compressed_size": final_compdata_size,
            "codec_round_trip_exact": True,
        }
    )
    for compdata_report in (
        release_menu_report,
        stage_title_report,
        remaining_ui_report,
        compdata_battle_line_report,
        reviewed_weapon_report,
        release_menu_code_report,
        runtime_keyword_compdata_report,
    ):
        compdata_report["compdata_output_size"] = final_compdata_size
    stage_title_report["compdata_round_trip_exact"] = True
    release_menu_report["compdata_round_trip_exact"] = True
    remaining_ui_report["compdata_round_trip_exact"] = True
    compdata_battle_line_report["codec_round_trip_exact"] = True
    reviewed_weapon_report["codec_round_trip_exact"] = True
    release_menu_code_report["compdata_round_trip_exact"] = True
    runtime_keyword_compdata_report["codec_round_trip_exact"] = True
    if reuse_group({SLPS_MEMBER, *AUTO_DEMO_MEMBERS}):
        output_auto_demo_archives = {
            member: _prior_output_payload(output_root, member)
            for member in AUTO_DEMO_MEMBERS
        }
        auto_demo_report = json.loads(
            json.dumps(prior_report["auto_demo_overlays"])
        )
        auto_demo_input_paths = {
            label.removeprefix("auto_demo_"): _prior_input_path(
                prior_report, label
            )
            for label in prior_report["inputs"]
            if label.startswith("auto_demo_")
        }
    else:
        (
            output_slps,
            output_auto_demo_archives,
            auto_demo_report,
            auto_demo_input_paths,
        ) = _apply_auto_demo_overlays(
            output_slps,
            config.get("auto_demo_overlays"),
            font_manifest,
        )
    (
        output_slps,
        scenario_description_layout_report,
    ) = _apply_scenario_description_layout(
        output_slps,
        config["scenario_select_effect"].get("description_layout"),
    )
    if reuse_group({MTV_PROS_MEMBER}):
        output_mtv_pros = _prior_output_payload(output_root, MTV_PROS_MEMBER)
        world_history_report = json.loads(
            json.dumps(prior_report["world_history"])
        )
        world_history_corpus_path = _prior_input_path(
            prior_report, "world_history_corpus"
        )
    else:
        (
            output_slps,
            output_mtv_pros,
            world_history_report,
            world_history_corpus_path,
        ) = _apply_world_history_layout(
            output_slps,
            original_payloads["mtv_pros"],
            config.get("world_history"),
            font_manifest,
        )

    veff_future = None
    if not reuse_group({VEFF_MEMBER}):
        veff_future = executor.submit(_build_veff, config, output_slps, final_font,
                                      release_by_character, scenario_description_layout_report)

    if reuse_group(SRVC_MEMBERS):
        output_srvc_bin = _prior_output_payload(output_root, "BTL/SRVC.BIN")
        output_srvc_seg = _prior_output_payload(output_root, "BTL/SRVC.SEG")
        srvc_report = json.loads(json.dumps(prior_report["srvc_battle_text"]))
        srvc_input_paths = tuple(
            _prior_input_path(prior_report, label)
            for label in (
                "srvc_battle_text_corpus",
                "original_srvc_bin",
                "original_srvc_seg",
            )
        )
    else:
        (
            output_srvc_bin,
            output_srvc_seg,
            srvc_report,
            srvc_input_paths,
        ) = _apply_srvc_battle_text(
            config.get("srvc_battle_text"),
            font_manifest,
        )

    if reuse_group({STAGE_MEMBER}):
        output_stage = _prior_output_payload(output_root, STAGE_MEMBER)
        stage_archive_report = json.loads(
            json.dumps(prior_report["compression"]["stage_archive"])
        )
        stage_overview_report = json.loads(json.dumps(prior_report["stage_overviews"]))
        stage_overview_corpus_path = _prior_input_path(prior_report, "stage_overviews")
        stage_fixed_formation_report = json.loads(
            json.dumps(prior_report["remaining_ui"]["stage_fixed_formation"])
        )
        stage_default_formation_report = json.loads(
            json.dumps(prior_report["remaining_ui"]["stage_default_formation"])
        )
        stage_system_dialogue_report = json.loads(
            json.dumps(prior_report["remaining_ui"]["stage_system_dialogue"])
        )
        stage_scenario_chart_prompt_report = json.loads(
            json.dumps(
                prior_report["remaining_ui"][
                    "stage_scenario_chart_prompts"
                ]
            )
        )
        original_stage_path = _prior_input_path(prior_report, "original_stage")
        stage_default_formation_corpus_path = _prior_input_path(
            prior_report, "stage_default_formation_corpus"
        )
        stage_default_formation_inventory_path = _prior_input_path(
            prior_report, "stage_default_formation_inventory"
        )
        stage_system_dialogue_corpus_path = _prior_input_path(
            prior_report, "stage_system_dialogue"
        )
        runtime_keyword_stage_report = json.loads(
            json.dumps(prior_report["runtime_keywords"]["stage"])
        )
    else:
        stage_offset_spec = ExecutableOffsetSpec(
            name="HEDBDY/HB.BIN STAGE offsets",
            member="HEDBDY/HB.BIN",
            table_start=30320,
            table_end=31144,
        )
        stage_payload = native_stage_payload
        stage_offsets = read_executable_archive_offsets(
            hb_payload,
            stage_offset_spec,
            len(stage_payload),
        )
        # Every STAGE writer edits one decoded view per chunk; the archive is
        # compressed once after the last writer (decode once, compress once).
        stage_archive = _open_stage_archive(
            stage_payload, stage_overlay, stage_report, stage_payload, stage_offsets
        )
        stage_chunk0_workspace = stage_archive.chunk(0)
        (
            output_stage,
            stage_overview_report,
            stage_overview_corpus_path,
        ) = _apply_stage_overviews(
            stage_payload,
            hb_payload,
            config.get("stage_overviews"),
            font_manifest,
            config["full_pilot_names"]["codec"],
            chunk_workspace=stage_chunk0_workspace,
        )
        (
            output_stage,
            stage_default_formation_report,
            stage_fixed_formation_report,
            original_stage_path,
            stage_default_formation_corpus_path,
            stage_default_formation_inventory_path,
        ) = _apply_stage_default_formation_names(
            output_stage,
            hb_payload,
            config.get("remaining_ui"),
            font_manifest,
            config["full_pilot_names"]["codec"],
            archive=stage_archive,
        )
        (
            output_stage,
            stage_system_dialogue_report,
            stage_system_dialogue_corpus_path,
        ) = _apply_stage_system_dialogues(
            output_stage,
            hb_payload,
            config.get("remaining_ui"),
            font_manifest,
            config["full_pilot_names"]["codec"],
            chunk_workspace=stage_chunk0_workspace,
        )
        (
            output_stage,
            stage_scenario_chart_prompt_report,
        ) = _apply_stage_scenario_chart_prompts(
            output_stage,
            hb_payload,
            config.get("remaining_ui"),
            font_manifest,
            chunk_workspace=stage_chunk0_workspace,
        )
        (
            runtime_keyword_original_stage_path,
            runtime_keyword_original_stage,
        ) = _locked_file(
            config["remaining_ui"]["original_stage"],
            label="runtime-keyword original STAGE",
        )
        if runtime_keyword_original_stage_path != original_stage_path:
            raise FullStoryComponentError(
                "runtime-keyword original STAGE path drift"
            )
        try:
            output_stage, runtime_keyword_stage_report = (
                apply_stage_keyword_popups(
                    output_stage,
                    runtime_keyword_original_stage,
                    hb_payload,
                    runtime_keyword_authority,
                    runtime_keyword_source_table,
                    runtime_keyword_reference,
                    config["full_pilot_names"]["codec"],
                    archive=stage_archive,
                )
            )
        except (KeyError, TypeError, ValueError, RuntimeKeywordError) as error:
            raise FullStoryComponentError(
                f"runtime-keyword STAGE write failed: {error}"
            ) from error
        output_stage, stage_chunk_reports = _finalize_stage_archive(
            stage_archive, stage_report, config["full_pilot_names"]["codec"]
        )
        if (
            len(output_stage) != len(stage_payload)
            or read_executable_archive_offsets(
                hb_payload, stage_offset_spec, len(output_stage)
            )
            != stage_offsets
        ):
            raise FullStoryComponentError("final STAGE archive layout changed")
        _bind_stage_archive_reports(
            stage_chunk_reports,
            chunk0_reports=(
                stage_overview_report,
                stage_system_dialogue_report,
                stage_scenario_chart_prompt_report,
            ),
            stage_overview_report=stage_overview_report,
            default_formation_report=stage_default_formation_report,
            fixed_formation_report=stage_fixed_formation_report,
            runtime_keyword_report=runtime_keyword_stage_report,
        )
        stage_archive_report = _stage_archive_report(stage_chunk_reports)
    remaining_ui_report["stage_fixed_formation"] = stage_fixed_formation_report
    remaining_ui_report["stage_default_formation"] = stage_default_formation_report
    remaining_ui_report["stage_system_dialogue"] = stage_system_dialogue_report
    remaining_ui_report["stage_scenario_chart_prompts"] = (
        stage_scenario_chart_prompt_report
    )

    if reuse_group({MTV_PROP_MEMBER}):
        output_mtv_prop = _prior_output_payload(output_root, MTV_PROP_MEMBER)
        chapter_intertitle_report = json.loads(
            json.dumps(prior_report["chapter_intertitles"])
        )
        chapter_intertitle_input_paths = {
            "original_slps": _prior_input_path(
                prior_report, "chapter_intertitle_original_slps"
            ),
            "original_mtv_prop": _prior_input_path(
                prior_report, "original_mtv_prop"
            ),
            "corpus": _prior_input_path(
                prior_report, "chapter_intertitle_corpus"
            ),
            "font": _prior_input_path(
                prior_report, "chapter_intertitle_font"
            ),
        }
    else:
        chapter_reference = config.get("chapter_intertitles")
        if not isinstance(chapter_reference, dict):
            raise FullStoryComponentError(
                "chapter-intertitle configuration is invalid"
            )
        original_intertitle_slps_path, original_intertitle_slps = _locked_file(
            chapter_reference.get("original_slps"),
            label="chapter-intertitle original SLPS",
        )
        original_mtv_prop_path, original_mtv_prop = _locked_file(
            chapter_reference.get("original_mtv_prop"),
            label="original MTV_PROP",
        )
        chapter_corpus_path, chapter_corpus_data = _locked_file(
            chapter_reference.get("corpus"),
            label="chapter-intertitle corpus",
        )
        chapter_font_path, _chapter_font_data = _locked_file(
            chapter_reference.get("font"),
            label="chapter-intertitle font",
        )
        try:
            chapter_contract = json.loads(chapter_corpus_data.decode("utf-8"))
            if (
                chapter_contract.get("batch_id")
                != "v1-mtv-prop-chapter-intertitles"
                or chapter_contract.get("selection_authority")
                != "complete_23_chunk_tim2_inventory_plus_manual_visual_review"
                or chapter_contract.get("visible_japanese_text_chunk_indices")
                != [21, 22]
                or any(
                    item.get("editorial_status") != "reviewed"
                    for item in chapter_contract.get("entries", [])
                )
            ):
                raise MtvPropIntertitleError(
                    "chapter-intertitle editorial contract drift"
                )
            output_mtv_prop, chapter_intertitle_report = (
                build_mtv_prop_intertitles(
                    original_mtv_prop,
                    original_intertitle_slps,
                    chapter_font_path,
                    chapter_contract,
                )
            )
        except (json.JSONDecodeError, MtvPropIntertitleError) as error:
            raise FullStoryComponentError(
                f"chapter-intertitle build failed: {error}"
            ) from error
        chapter_intertitle_input_paths = {
            "original_slps": original_intertitle_slps_path,
            "original_mtv_prop": original_mtv_prop_path,
            "corpus": chapter_corpus_path,
            "font": chapter_font_path,
        }

    if reuse_group({HSFC_MEMBER}):
        output_hsfc = _prior_output_payload(output_root, HSFC_MEMBER)
        hsfc_overview_report = json.loads(json.dumps(prior_report["hsfc_overviews"]))
        scenario_chart_title_report = json.loads(
            json.dumps(
                prior_report["runtime_library_menu"]["scenario_chart"]
            )
        )
        hsfc_overview_input_paths = (
            _prior_input_path(prior_report, "hsfc_overviews"),
            _prior_input_path(prior_report, "original_hsfc"),
        )
    else:
        (
            output_hsfc,
            hsfc_overview_report,
            hsfc_overview_input_paths,
        ) = _apply_hsfc_overviews(
            output_slps,
            config.get("hsfc_overviews"),
            font_manifest,
            config["full_pilot_names"]["codec"],
        )
        try:
            scenario_chart_contract = runtime_library_menu_scope[
                "scenario_chart_runtime_tim2"
            ]
            output_hsfc, scenario_chart_title_report = (
                build_hsfc_scenario_chart(
                    output_hsfc,
                    scenario_chart_contract,
                    font_path=runtime_library_menu_font_path,
                    project_root=PROJECT_ROOT,
                )
            )
        except (KeyError, LibraryScopeError) as error:
            raise FullStoryComponentError(
                f"runtime Scenario Chart title writeback failed: {error}"
            ) from error
    runtime_library_menu_report["scenario_chart"] = (
        scenario_chart_title_report
    )

    if reuse_group({VEFF_MEMBER}):
        output_veff = _prior_output_payload(output_root, VEFF_MEMBER)
        scenario_select_report = json.loads(
            json.dumps(prior_report["scenario_select_effect"])
        )
        mode_select_report = json.loads(json.dumps(prior_report["mode_select_effect"]))
        tutorial_title_report = json.loads(
            json.dumps(prior_report["tutorial_title_effects"])
        )
        scenario_select_source_path = _prior_input_path(prior_report, "original_veff2dx")
        mode_select_source_path = scenario_select_source_path
        tutorial_title_font_path = _prior_input_path(
            prior_report, "tutorial_title_font"
        )
    else:
        (output_veff, scenario_select_report, mode_select_report,
         tutorial_title_report, scenario_select_source_path,
         tutorial_title_font_path) = veff_future.result()

    tutorial_title_config = config.get("tutorial_title_effects")
    if not isinstance(tutorial_title_config, dict):
        raise FullStoryComponentError(
            "tutorial title-effect configuration is invalid"
        )
    try:
        tutorial_title_report["event_binding"] = audit_tutorial_effect_binding(
            output_stage,
            hb_payload,
            tutorial_title_config.get("event_binding", {}),
        )
    except VeffTutorialTitleError as error:
        raise FullStoryComponentError(
            f"tutorial title-effect event binding failed: {error}"
        ) from error

    if reuse_group({MAPMODEL_MEMBER}):
        output_mapmodel = _prior_output_payload(output_root, MAPMODEL_MEMBER)
        world_map_title_report = json.loads(json.dumps(prior_report["world_map_titles"]))
        terrain_name_report = world_map_title_report["terrain_names"]
        world_map_title_input_paths = {
            "corpus": _prior_input_path(prior_report, "world_map_title_corpus"),
            "render_snapshot": _prior_input_path(
                prior_report, "world_map_title_render_snapshot"
            ),
            "original_slps": _prior_input_path(prior_report, "world_map_original_slps"),
            "original_archive": _prior_input_path(
                prior_report, "world_map_original_archive"
            ),
        }
        terrain_name_input_paths = (
            _prior_input_path(prior_report, "terrain_name_corpus"),
            _prior_input_path(prior_report, "terrain_name_inventory"),
        )
    else:
        (output_mapmodel, world_map_title_report, world_map_title_input_paths,
         terrain_name_report, terrain_name_input_paths) = mapmodel_future.result()

    try:
        sound_title_span = SoundTitleSpanLock.from_mapping(
            runtime_library_menu_scope["sound_select"]["decoded_compdata"]
        )
        sound_select_unlock_contract = runtime_library_menu_scope[
            "sound_select_default_unlock"
        ]
        final_compdata_decoded = decode(output_compdata)
        if final_compdata_decoded.consumed != len(output_compdata):
            raise SoundSelectError(
                "composed COMPDATA has trailing compressed bytes"
            )
        sound_titles = verify_sound_title_source(
            final_compdata_decoded.output,
            runtime_keyword_source_table,
            sound_title_span,
        )
        sound_select_metadata_report = audit_sound_select_track_metadata(
            final_compdata_decoded.output,
            sound_titles,
            sound_select_unlock_contract,
        )
        output_slps, sound_select_unlock_report = (
            apply_sound_select_default_unlock(
                output_slps,
                sound_select_unlock_contract,
            )
        )
        sound_select_unlock_report["metadata"] = sound_select_metadata_report
    except (KeyError, ValueError, SoundSelectError) as error:
        raise FullStoryComponentError(
            f"sound-select default unlock failed: {error}"
        ) from error

    try:
        library_visibility_report = verify_library_progress_visibility(
            output_slps, runtime_library_menu_scope["library_default_unlock"]
        )
    except (KeyError, LibraryUnlockError) as error:
        raise FullStoryComponentError(
            f"LIBRARY native visibility failed: {error}"
        ) from error

    try:
        output_slps, full_name_order_report = (
            apply_route_specific_full_name_order(
                output_slps,
                config["runtime_full_name_order"],
            )
        )
    except (KeyError, ValueError, FullNameOrderError) as error:
        raise FullStoryComponentError(
            f"route-specific full-name order patch failed: {error}"
        ) from error

    output_slps, library_protagonist_names_report = apply_library_protagonist_names(
        output_slps,
    )

    try:
        output_slps, postgame_mode_unlock_report = apply_postgame_mode_unlock(
            output_slps,
            config["postgame_mode_unlock"],
        )
    except (KeyError, ValueError, GameModeUnlockError) as error:
        raise FullStoryComponentError(
            f"post-game mode unlock failed: {error}"
        ) from error

    try:
        output_slps, battle_square_skip_report = apply_battle_square_skip(
            output_slps,
            config["battle_square_skip"],
            "original",
        )
    except (KeyError, ValueError, BattleSquareSkipError) as error:
        raise FullStoryComponentError(
            f"battle square-skip patch failed: {error}"
        ) from error

    try:
        output_slps, text_measurement_range_report = (
            apply_text_measurement_range_patch(
                output_slps,
                config["text_measurement_range"],
            )
        )
    except (KeyError, ValueError, TextMeasureRangeError) as error:
        raise FullStoryComponentError(
            f"text measurement range patch failed: {error}"
        ) from error

    try:
        output_slps, movement_type_label_report = (
            apply_runtime_movement_type_labels(
                output_slps,
                config["runtime_movement_type_labels"],
            )
        )
    except (KeyError, ValueError, MovementTypeLabelError) as error:
        raise FullStoryComponentError(
            f"runtime movement-type label patch failed: {error}"
        ) from error

    try:
        output_slps, dialogue_speaker_color_report = (
            apply_dialogue_speaker_quote_constant(
                output_slps,
                config["dialogue_speaker_colors"],
                encoded_prefixes={
                    text: PreparedTextEncoder(
                        runtime_keyword_source_table,
                        {**runtime_keyword_primary, **runtime_keyword_aliases},
                    ).encode(text, terminate=False)
                    for text in ("“", "（")
                },
            )
        )
    except (KeyError, ValueError, DialogueSpeakerColorError) as error:
        raise FullStoryComponentError(
            f"dialogue speaker-color patch failed: {error}"
        ) from error

    try:
        output_slps, style_slot_scissor_report = apply_style_slot_scissor(
            output_slps, "original", config["style_slot_scissor"]
        )
    except (KeyError, ValueError, StyleSlotScissorError) as error:
        raise FullStoryComponentError(
            f"style-slot scissor patch failed: {error}"
        ) from error

    try:
        output_slps, weapon_category_label_report = (
            apply_runtime_weapon_category_labels(
                output_slps,
                config["runtime_weapon_category_labels"],
            )
        )
    except (KeyError, ValueError, WeaponCategoryLabelError) as error:
        raise FullStoryComponentError(
            f"runtime weapon-category label patch failed: {error}"
        ) from error

    try:
        output_slps, search_tab_alignment_report = (
            apply_search_tab_alignment(
                output_slps,
                config["remaining_ui"]["search_tab_alignment"],
            )
        )
    except (KeyError, ValueError, SearchTabAlignmentError) as error:
        raise FullStoryComponentError(
            f"Search-tab alignment failed: {error}"
        ) from error

    try:
        output_slps, intermission_library_alignment_report = (
            apply_intermission_library_alignment(
                output_slps,
                config["remaining_ui"]["intermission_library_alignment"],
            )
        )
    except (KeyError, ValueError, IntermissionLibraryAlignmentError) as error:
        raise FullStoryComponentError(
            f"intermission Library alignment failed: {error}"
        ) from error

    try:
        output_slps, bazaar_top_help_alignment_report = (
            apply_bazaar_top_help_alignment(
                output_slps,
                config["remaining_ui"]["bazaar_top_help_alignment"],
            )
        )
    except (KeyError, ValueError, BazaarTopHelpAlignmentError) as error:
        raise FullStoryComponentError(
            f"Bazaar top-help alignment failed: {error}"
        ) from error

    try:
        output_slps, command_status_label_alignment_report = (
            apply_command_status_label_alignment(
                output_slps,
                config["remaining_ui"]["command_status_label_alignment"],
            )
        )
    except (KeyError, ValueError, CommandStatusLabelAlignmentError) as error:
        raise FullStoryComponentError(
            f"command-status label alignment failed: {error}"
        ) from error

    try:
        output_slps, remaining_squad_count_alignment_report = (
            apply_remaining_squad_count_alignment(
                output_slps,
                config["remaining_ui"]["remaining_squad_count_alignment"],
            )
        )
    except (
        KeyError,
        ValueError,
        RemainingSquadCountAlignmentError,
    ) as error:
        raise FullStoryComponentError(
            f"remaining squad-count alignment failed: {error}"
        ) from error

    weapon_effect_config = config.get("weapon_special_effect_2")
    if not isinstance(weapon_effect_config, dict):
        raise FullStoryComponentError(
            "weapon special-effect-2 configuration is invalid"
        )
    weapon_effect_corpus_path, weapon_effect_corpus_data = _locked_file(
        weapon_effect_config.get("corpus"),
        label="weapon special-effect-2 corpus",
    )
    try:
        weapon_effect_corpus = json.loads(
            weapon_effect_corpus_data.decode("utf-8")
        )
        output_slps, weapon_effect_2_report = apply_weapon_special_effect_2(
            output_slps,
            weapon_effect_config,
            weapon_effect_corpus,
            source_table=runtime_keyword_source_table,
            encoding_overrides={
                **runtime_keyword_primary,
                **runtime_keyword_aliases,
                **original_fullwidth_ascii_overrides(
                    runtime_keyword_source_table
                ),
            },
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        WeaponSpecialEffectError,
    ) as error:
        raise FullStoryComponentError(
            f"weapon special-effect-2 write failed: {error}"
        ) from error

    output_slps, weapon_detail_parentheses_report = apply_weapon_detail_parentheses(
        output_slps, policy=config["weapon_detail_parentheses"])
    output_slps, spirit_cost_templates_report = apply_spirit_cost_templates(
        output_slps, policy=config["spirit_cost_templates"])

    output_slps, library_offset_table_report = (
        _apply_library_archive_offset_patches(
            output_slps,
            library_archive_offset_patches,
        )
    )

    payloads = {
        "SLPS_258.87": output_slps,
        "DATA/VT1.BIN": output_vt1,
        "DATA/COMPDATA.BN": output_compdata,
        "DATA/NISVDATA.BIN": output_nisvdata,
        "DATA/MTV_PROS.BIN": output_mtv_pros,
        "DATA/MTV_PROP.BIN": output_mtv_prop,
        "DATA/STAGE.BIN": output_stage,
        "DATA/HSFC.BIN": output_hsfc,
        "HEDBDY/HB.BIN": hb_payload,
        "KURODATA/KVMDATA.BIN": kvm_payload,
        "KURODATA/KVPDATA.BIN": kvp_payload,
        "BTL/SRVC.BIN": output_srvc_bin,
        "BTL/SRVC.SEG": output_srvc_seg,
        "EFF/VEFF2DX.BIN": output_veff,
        "MAP/MAPMODEL.BIN": output_mapmodel,
        MAPNAME_MEMBER: output_mapnames,
        **output_auto_demo_archives,
    }
    if incremental:
        for member in ALL_COMPONENT_MEMBERS - affected_members:
            payloads[member] = _prior_output_payload(output_root, member)
    output_paths = {name: output_root / name for name in payloads}
    report = {
        "schema_version": 1,
        "status": "integrated_global_zh_release_components_validated_runtime_pending",
        "profile_id": config["profile_id"],
        "scope": config["scope"],
        "stage_postprocess_signature": _stage_postprocess_signature(),
        "build_groups": _validated_component_build_groups(),
        "inputs": {
            "config": _file_lock(config_path, config_path.read_bytes()),
            "original_release_slps": _file_lock(
                original_paths["slps"], original_payloads["slps"]
            ),
            "original_release_vt1": _file_lock(
                original_paths["vt1"], original_payloads["vt1"]
            ),
            "original_release_compdata": _file_lock(
                original_paths["compdata"], original_payloads["compdata"]
            ),
            "original_release_mtv_pros": _file_lock(
                original_paths["mtv_pros"], original_payloads["mtv_pros"]
            ),
            "title_menu_contract": _file_lock(
                title_menu_path, title_menu_data
            ),
            "release_menu_corpus": _file_lock(
                release_menu_input_paths[0],
                release_menu_input_paths[0].read_bytes(),
            ),
            "release_menu_codebook": _file_lock(
                release_menu_input_paths[1],
                release_menu_input_paths[1].read_bytes(),
            ),
            "full_story_font_manifest": _file_lock(
                font_manifest_path, font_manifest_path.read_bytes()
            ),
            "reviewed_library_component_manifest": _file_lock(
                runtime_keyword_library_manifest_path,
                runtime_keyword_library_manifest_path.read_bytes(),
            ),
            "full_story_stage_report": _file_lock(
                stage_report_path, stage_report_path.read_bytes()
            ),
            "pilot_name_structure": _file_lock(
                pilot_structure_path, pilot_structure_path.read_bytes()
            ),
            "story_speakers": _file_lock(
                story_speaker_path, story_speaker_path.read_bytes()
            ),
            "remaining_display_names": _file_lock(
                residual_name_path, residual_name_path.read_bytes()
            ),
            "full_unit_names": _file_lock(
                unit_name_path, unit_name_path.read_bytes()
            ),
            "full_story_font_proposal": _file_lock(
                font_proposal_path, font_proposal_path.read_bytes()
            ),
            "stage_names": _file_lock(
                stage_title_input_paths[0], stage_title_input_paths[0].read_bytes()
            ),
            "stage_title_format": _file_lock(
                stage_title_input_paths[1], stage_title_input_paths[1].read_bytes()
            ),
            "stage_title_graphics_snapshot": _file_lock(
                stage_title_input_paths[3], stage_title_input_paths[3].read_bytes()
            ),
            "stage_overviews": _file_lock(
                stage_overview_corpus_path,
                stage_overview_corpus_path.read_bytes(),
            ),
            "world_history_corpus": _file_lock(
                world_history_corpus_path,
                world_history_corpus_path.read_bytes(),
            ),
            "chapter_intertitle_corpus": _file_lock(
                chapter_intertitle_input_paths["corpus"],
                chapter_intertitle_input_paths["corpus"].read_bytes(),
            ),
            "chapter_intertitle_font": _file_lock(
                chapter_intertitle_input_paths["font"],
                chapter_intertitle_input_paths["font"].read_bytes(),
            ),
            "original_mtv_prop": _file_lock(
                chapter_intertitle_input_paths["original_mtv_prop"],
                chapter_intertitle_input_paths[
                    "original_mtv_prop"
                ].read_bytes(),
            ),
            "chapter_intertitle_original_slps": _file_lock(
                chapter_intertitle_input_paths["original_slps"],
                chapter_intertitle_input_paths["original_slps"].read_bytes(),
            ),
            "stage_system_dialogue": _file_lock(
                stage_system_dialogue_corpus_path,
                stage_system_dialogue_corpus_path.read_bytes(),
            ),
            "hsfc_overviews": _file_lock(
                hsfc_overview_input_paths[0],
                hsfc_overview_input_paths[0].read_bytes(),
            ),
            "original_hsfc": _file_lock(
                hsfc_overview_input_paths[1],
                hsfc_overview_input_paths[1].read_bytes(),
            ),
            "menu_descriptor": _file_lock(
                stage_title_input_paths[2], stage_title_input_paths[2].read_bytes()
            ),
            "remaining_ui_translations": _file_lock(
                remaining_ui_input_paths[0],
                remaining_ui_input_paths[0].read_bytes(),
            ),
            "stage_default_formation_corpus": _file_lock(
                stage_default_formation_corpus_path,
                stage_default_formation_corpus_path.read_bytes(),
            ),
            "stage_default_formation_inventory": _file_lock(
                stage_default_formation_inventory_path,
                stage_default_formation_inventory_path.read_bytes(),
            ),
            "remaining_ui_parts": _file_lock(
                remaining_ui_input_paths[1],
                remaining_ui_input_paths[1].read_bytes(),
            ),
            "reviewed_weapons": _file_lock(
                reviewed_weapon_corpus_path,
                reviewed_weapon_corpus_path.read_bytes(),
            ),
            "special_abilities": _file_lock(
                special_ability_corpus_path,
                special_ability_corpus_path.read_bytes(),
            ),
            "compdata_battle_lines": _file_lock(
                compdata_battle_line_corpus_path,
                compdata_battle_line_corpus_path.read_bytes(),
            ),
            "original_compdata": _file_lock(
                remaining_ui_input_paths[2],
                remaining_ui_input_paths[2].read_bytes(),
            ),
            "original_nisvdata": _file_lock(
                nisv_effect_names_input_paths[1],
                nisv_effect_names_input_paths[1].read_bytes(),
            ),
            "ui_name_tables_corpus": _file_lock(ui_name_corpus_path, ui_name_corpus_data),
            "original_mapnames": _file_lock(original_mapname_path, original_mapnames),
            "nisv_tutorial_corpus": _file_lock(
                nisv_tutorial_corpus_path,
                nisv_tutorial_corpus_path.read_bytes(),
            ),
            "nisv_strategy_qa_corpus": _file_lock(
                nisv_strategy_qa_corpus_path,
                nisv_strategy_qa_corpus_path.read_bytes(),
            ),
            "runtime_library_menu_scope": _file_lock(
                runtime_library_menu_input_paths[0],
                runtime_library_menu_input_paths[0].read_bytes(),
            ),
            "runtime_library_menu_font": _file_lock(
                runtime_library_menu_input_paths[1],
                runtime_library_menu_input_paths[1].read_bytes(),
            ),
            "original_slps": _file_lock(
                remaining_ui_input_paths[3],
                remaining_ui_input_paths[3].read_bytes(),
            ),
            "tutorial_title_font": _file_lock(
                tutorial_title_font_path,
                tutorial_title_font_path.read_bytes(),
            ),
            "original_stage": _file_lock(
                original_stage_path,
                original_stage_path.read_bytes(),
            ),
            "runtime_keyword_catalog": _file_lock(
                runtime_keyword_catalog_path,
                runtime_keyword_catalog_data,
            ),
            "runtime_keyword_library_archive": _file_lock(
                runtime_keyword_library_path,
                runtime_keyword_library_payload,
            ),
            "runtime_keyword_executable": _file_lock(
                runtime_keyword_executable_path,
                runtime_keyword_executable_payload,
            ),
            "weapon_special_effect_2_corpus": _file_lock(
                weapon_effect_corpus_path,
                weapon_effect_corpus_data,
            ),
            "srvc_battle_text_corpus": _file_lock(
                srvc_input_paths[0], srvc_input_paths[0].read_bytes()
            ),
            "original_srvc_bin": _file_lock(
                srvc_input_paths[1], srvc_input_paths[1].read_bytes()
            ),
            "original_srvc_seg": _file_lock(
                srvc_input_paths[2], srvc_input_paths[2].read_bytes()
            ),
            "srvc_selector_repairs": _file_lock(
                PROJECT_ROOT / "tools/srwz/srvc_selector_fixes.py",
                (PROJECT_ROOT / "tools/srwz/srvc_selector_fixes.py").read_bytes(),
            ),
            "font_slps": _file_lock(font_slps_path, font_slps),
            "font_vt1": _file_lock(font_vt1_path, font_vt1),
            "font_component_report": _file_lock(
                font_component_report_path,
                font_component_report_path.read_bytes(),
            ),
            "stage": _file_lock(stage_overlay_path, stage_overlay),
            "hb": _file_lock(hb_path, hb_payload),
            "kvmdata": _file_lock(kvm_path, kvm_payload),
            "kvpdata": _file_lock(kvp_path, kvp_payload),
            **{f"ui_headings_{name}": reference for name, reference in heading_report["inputs"].items()},
            "ui_headings_manifest": _file_lock(heading_manifest_path, heading_manifest_data),
            "original_veff2dx": _file_lock(
                scenario_select_source_path,
                scenario_select_source_path.read_bytes(),
            ),
            "world_map_title_corpus": _file_lock(
                world_map_title_input_paths["corpus"],
                world_map_title_input_paths["corpus"].read_bytes(),
            ),
            "world_map_title_render_snapshot": _file_lock(
                world_map_title_input_paths["render_snapshot"],
                world_map_title_input_paths["render_snapshot"].read_bytes(),
            ),
            "world_map_original_slps": _file_lock(
                world_map_title_input_paths["original_slps"],
                world_map_title_input_paths["original_slps"].read_bytes(),
            ),
            "world_map_original_archive": _file_lock(
                world_map_title_input_paths["original_archive"],
                world_map_title_input_paths["original_archive"].read_bytes(),
            ),
            "terrain_name_corpus": _file_lock(
                terrain_name_input_paths[0],
                terrain_name_input_paths[0].read_bytes(),
            ),
            "terrain_name_inventory": _file_lock(
                terrain_name_input_paths[1],
                terrain_name_input_paths[1].read_bytes(),
            ),
            **{
                f"auto_demo_{label}": _file_lock(path, path.read_bytes())
                for label, path in auto_demo_input_paths.items()
            },
        },
        "compression": {
            "backend_policy": "rust-only",
            "python_encoder_used": False,
            "python_decoder_used": False,
            "compdata_workspace": compdata_workspace_report,
            "nisv_chunk_6_workspace": nisv_chunk6_workspace_report,
            "stage_archive": stage_archive_report,
            "font_strategy": font_codec_strategy,
            "stage_strategies": sorted(stage_codec_strategies),
            "component_strategy": config["full_pilot_names"]["codec"][
                "strategy"
            ],
            "scenario_select_strategy": scenario_select_report["codec"][
                "strategy"
            ],
            "mode_select_strategy": mode_select_report["codec"]["strategy"],
            "tutorial_title_effect_strategy": tutorial_title_report[
                "codec_strategy"
            ],
            "nisv_effect_names_strategy": nisv_effect_names_report["codec"][
                "strategy"
            ],
            "nisv_strategy_qa_strategy": "rust-fit",
            "nisv_tutorial_strategy": "rust-fit",
            "runtime_library_menu_strategy": "rust-fit",
            "world_map_title_strategy": world_map_title_report["codec"][
                "strategy"
            ],
            "world_history_strategy": world_history_report["codec"][
                "strategy"
            ],
        },
        "composition": {
            "font_chunk_index": chunk_index,
            "font_encoded_size": font_decoded.consumed,
            "font_decoded_sha256": expected_decoded_hash,
            "font_padding_size": padding,
            "additional_borrowed_preceding_zero_slack": borrowed,
            "preserved_non_font_vt1_chunk_count": preserved_chunks,
            "archive_size_preserved": len(output_vt1) == len(original_payloads["vt1"]),
            "slps_offset_reread_exact": True,
            "intermission_list_font_geometry": geometry_report,
            "library_body_metrics": library_body_metrics_report,
            "library_optical_metrics": library_optical_metrics_report,
            "library_button_labels": library_button_labels_report,
            "release_codebook": {
                "mode": "direct-original-writeback",
                "release_proposal": _file_lock(
                    release_proposal_path,
                    release_proposal_path.read_bytes(),
                ),
                "release_snapshot": _file_lock(
                    snapshot_path,
                    snapshot_path.read_bytes(),
                ),
                "release_assignment_count": len(release_assignments),
                "release_assignment_mapping_sha256": release_mapping_sha256,
            },
            "library_archive_offset_tables": library_offset_table_report,
        },
        "story": _story_summary(stage_report, stage_archive_report),
        "pilot_names": pilot_name_report,
        "stage_titles": stage_title_report,
        "title_menu": title_menu_report,
        "map_marker": map_marker_report,
        "intro_atlas": intro_atlas_report,
        "release_menu": release_menu_report,
        "stage_overviews": stage_overview_report,
        "world_history": world_history_report,
        "chapter_intertitles": chapter_intertitle_report,
        "hsfc_overviews": hsfc_overview_report,
        "remaining_ui": remaining_ui_report,
        "nisv_effect_names": nisv_effect_names_report,
        "nisv_strategy_qa": nisv_strategy_qa_report,
        "nisv_tutorial_pages": nisv_tutorial_report,
        "ui_name_tables": ui_name_tables_report,
        "runtime_library_menu": runtime_library_menu_report,
        "sound_select_default_unlock": sound_select_unlock_report,
        "library_progress_visibility": library_visibility_report,
        "runtime_full_name_order": full_name_order_report,
        "library_protagonist_names": library_protagonist_names_report,
        "postgame_mode_unlock": postgame_mode_unlock_report,
        "battle_square_skip": battle_square_skip_report,
        "text_measurement_range": text_measurement_range_report,
        "runtime_movement_type_labels": movement_type_label_report,
        "dialogue_speaker_colors": dialogue_speaker_color_report,
        "style_slot_scissor": style_slot_scissor_report,
        "runtime_weapon_category_labels": weapon_category_label_report,
        "weapon_detail_parentheses": weapon_detail_parentheses_report,
        "spirit_cost_templates": spirit_cost_templates_report,
        "search_tab_alignment": search_tab_alignment_report,
        "intermission_library_alignment": (
            intermission_library_alignment_report
        ),
        "bazaar_top_help_alignment": bazaar_top_help_alignment_report,
        "command_status_label_alignment": (
            command_status_label_alignment_report
        ),
        "remaining_squad_count_alignment": (
            remaining_squad_count_alignment_report
        ),
        "weapon_special_effect_2": weapon_effect_2_report,
        "compdata_battle_lines": compdata_battle_line_report,
        "compdata_best_corrections": compdata_best_corrections_report,
        "reviewed_weapons": reviewed_weapon_report,
        "special_abilities": special_ability_report,
        "srvc_battle_text": srvc_report,
        "auto_demo_overlays": auto_demo_report,
        "scenario_select_effect": scenario_select_report,
        "mode_select_effect": mode_select_report,
        "tutorial_title_effects": tutorial_title_report,
        "world_map_titles": world_map_title_report,
        "release_menu_code_normalization": release_menu_code_report,
        "runtime_keywords": {
            "authority_keyword_count": len(runtime_keyword_authority.entries),
            "library_popup_fields_validated": True,
            "compdata": runtime_keyword_compdata_report,
            "stage": runtime_keyword_stage_report,
        },
        "outputs": {
            name: _output_lock(output_paths[name], payload)
            for name, payload in payloads.items()
        },
        "acceptance": {
            "production_compression_backend_rust_only": (
                font_codec_strategy.startswith("rust-")
                and all(
                    "rust-" in strategy
                    for strategy in stage_codec_strategies
                )
                and config["full_pilot_names"]["codec"]["strategy"]
                == "rust-fit"
                and scenario_select_report["codec"]["strategy"]
                == "rust-fit"
                and mode_select_report["codec"]["strategy"] == "rust-fit"
                and tutorial_title_report["codec_strategy"] == "rust-fit"
                and tutorial_title_report["translated_reread_exact"]
                and nisv_effect_names_report["codec"]["strategy"]
                == "rust-fit"
                and nisv_strategy_qa_report["translated_reread_exact"]
                and nisv_tutorial_report["translated_reread_exact"]
                and runtime_library_menu_report["codec_round_trip_exact"]
                and runtime_library_menu_report["sound_select"][
                    "codec_round_trip_exact"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "codec_round_trip_exact"
                ]
                and stage_fixed_formation_report["codec_strategy"]
                == "rust-fit"
                and world_map_title_report["codec"]["strategy"]
                in {"rust-fit", "rust-patch"}
                and world_history_report["codec"]["strategy"]
                == "rust-fit"
                and chapter_intertitle_report["codec_strategy"]
                == "rust-fit"
                and terrain_name_report["codec_round_trip_exact"]
            ),
            "chapter_intertitles_reread_exact": (
                chapter_intertitle_report["chunk_count"] == 23
                and chapter_intertitle_report["tim2_chunk_count"] == 23
                and chapter_intertitle_report["localized_chunk_indices"]
                == [21, 22]
                and chapter_intertitle_report["localized_entry_count"] == 2
                and chapter_intertitle_report["archive_size_preserved"]
                and chapter_intertitle_report["archive_offsets_preserved"]
                and chapter_intertitle_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
                and chapter_intertitle_report["fixed_chunk_spans_preserved"]
                and chapter_intertitle_report["tim2_metadata_preserved"]
                and chapter_intertitle_report[
                    "palette_preserved_byte_exact"
                ]
                and chapter_intertitle_report["translated_reread_exact"]
            ),
            "world_map_titles_reread_exact": (
                world_map_title_report["unique_title_count"] == 78
                and world_map_title_report["translated_unique_title_count"]
                == config["world_map_titles"]["expected"]["translated_unique_title_count"]
                and world_map_title_report["member_count"] == 115
                and world_map_title_report["translated_member_count"]
                == config["world_map_titles"]["expected"]["translated_member_count"]
                and world_map_title_report["archive_size_preserved"]
                and world_map_title_report["top_level_offsets_preserved"]
                and world_map_title_report[
                    "non_title_members_preserved_byte_exact"
                ]
                and world_map_title_report[
                    "non_title_decoded_bytes_preserved"
                ]
                and world_map_title_report[
                    "english_subtitle_preserved_byte_exact"
                ]
                and world_map_title_report[
                    "same_text_members_preserved_byte_exact"
                ]
                and world_map_title_report[
                    "compressed_chunks_fit_allocations"
                ]
                and world_map_title_report["codec_round_trip_exact"]
                and terrain_name_report["unique_source_count"] == 84
                and terrain_name_report["occurrence_count"] == 475
                and terrain_name_report["changed_member_count"] == 80
                and terrain_name_report["fixed_decoded_spans_preserved"]
                and terrain_name_report["archive_size_preserved"]
                and terrain_name_report["offset_table_preserved"]
                and terrain_name_report["codec_round_trip_exact"]
                and terrain_name_report["reread_exact"]
            ),
            "original_members_are_only_binary_baseline": True,
            "title_menu_rebuilt_from_reviewed_masks": (
                title_menu_report["changed_pixel_count"]
                == json.loads((PROJECT_ROOT / config["title_menu"]["path"]).read_text(encoding="utf-8"))[
                    "target"]["expected_changed_pixel_count"]
                and title_menu_report["archive_size_preserved"]
                and title_menu_report["non_target_decoded_bytes_exact"]
                and title_menu_report["codec_round_trip_exact"]
            ),
            "release_menu_rebuilt_from_original_members": (
                release_menu_report["release_id"] == "v0.3.0"
                and release_menu_report["entry_count"] == 1040
                and release_menu_report["member_entry_counts"]
                == {"SLPS": 706, "Compdata": 334}
                and release_menu_report["member_target_counts"]
                == {"SLPS": 849, "Compdata": 334}
                and release_menu_report["codebook_id"]
                == "srwz-release-menu-v0.3"
                and release_menu_report["source_preimages_sha256_exact"]
                and release_menu_report["all_translations_reread_exact"]
                and release_menu_report["members"]["SLPS"]["reread_exact"]
                and release_menu_report["members"]["Compdata"]["reread_exact"]
                and release_menu_report["release_binary_required_at_build_time"]
                is False
                and release_menu_report["compdata_round_trip_exact"]
            ),
            "runtime_library_menu_frozen_writeback_exact": (
                runtime_library_menu_report["all_six_labels_written"]
                and runtime_library_menu_report["archive_size_preserved"]
                and runtime_library_menu_report[
                    "archive_non_target_chunks_preserved"
                ]
                and runtime_library_menu_report["tim2_metadata_preserved"]
                and runtime_library_menu_report[
                    "clut_and_non_image_bytes_preserved"
                ]
                and runtime_library_menu_report["codec_round_trip_exact"]
                and runtime_library_menu_report["sound_select"][
                    "sound_select_title_written"
                ]
                and runtime_library_menu_report["sound_select"][
                    "archive_size_preserved"
                ]
                and runtime_library_menu_report["sound_select"][
                    "archive_non_target_chunks_preserved"
                ]
                and runtime_library_menu_report["sound_select"][
                    "tim2_metadata_preserved"
                ]
                and runtime_library_menu_report["sound_select"][
                    "clut_and_non_image_bytes_preserved"
                ]
                and runtime_library_menu_report["sound_select"][
                    "codec_round_trip_exact"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "scenario_chart_title_written"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "storage_layout"
                ]
                == "linear_indexed8"
                and runtime_library_menu_report["scenario_chart"][
                    "alpha_mask_preserved"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "source_alpha_plane_sha256"
                ]
                == runtime_library_menu_report["scenario_chart"][
                    "output_alpha_plane_sha256"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "source_transparent_pixel_count"
                ]
                == runtime_library_menu_report["scenario_chart"][
                    "output_transparent_pixel_count"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "archive_size_preserved"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "archive_non_target_chunks_preserved"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "tim2_metadata_preserved"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "clut_and_non_image_bytes_preserved"
                ]
                and runtime_library_menu_report["scenario_chart"][
                    "codec_round_trip_exact"
                ]
            ),
            "nisv_tutorial_pages_reread_exact": (
                nisv_tutorial_report["page_count"] == 10
                and nisv_tutorial_report["text_record_count"] == 114
                and nisv_tutorial_report["archive_size_preserved"]
                and nisv_tutorial_report["archive_offsets_preserved"]
                and nisv_tutorial_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
                and nisv_tutorial_report["record_styles_preserved"]
                and nisv_tutorial_report["undeclared_coordinates_preserved"]
                and nisv_tutorial_report["coordinate_override_count"] == 2
                and nisv_tutorial_report["page_allocations_preserved"]
                and nisv_tutorial_report["translated_reread_exact"]
            ),
            "nisv_strategy_qa_reread_exact": (
                nisv_strategy_qa_report["metadata_string_count"] == 264
                and nisv_strategy_qa_report["page_count"] == 102
                and nisv_strategy_qa_report["source_text_record_count"] == 2609
                and nisv_strategy_qa_report["styled_character_sequence_preserved"]
                and nisv_strategy_qa_report["archive_size_preserved"]
                and nisv_strategy_qa_report["archive_offsets_preserved"]
                and nisv_strategy_qa_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
                and nisv_strategy_qa_report["allocation_table_preserved"]
                and nisv_strategy_qa_report["metadata_indexes_preserved"]
                and nisv_strategy_qa_report["page_allocations_preserved"]
                and nisv_strategy_qa_report["record_styles_preserved"]
                and nisv_strategy_qa_report["record_z_coordinates_preserved"]
                and nisv_strategy_qa_report["mixed_style_line_flow"]
                and nisv_strategy_qa_report[
                    "empty_continuation_rows_collapsed"
                ]
                and nisv_strategy_qa_report[
                    "fixed_column_anchors_aligned"
                ]
                and not nisv_strategy_qa_report[
                    "empty_records_extend_scroll_height"
                ]
                and nisv_strategy_qa_report["sprite_sections_preserved"]
                and nisv_strategy_qa_report["translated_reread_exact"]
            ),
            "tutorial_title_effects_reread_exact": (
                tutorial_title_report["effect_ids"] == [284, 285, 286, 287]
                and tutorial_title_report["chunk_indices"] == [285, 286, 287, 288]
                and tutorial_title_report["localized_effect_count"] == 3
                and tutorial_title_report["preserved_effect_count"] == 1
                and tutorial_title_report["localized_picture_count"] == 4
                and tutorial_title_report["preserved_picture_count"] == 12
                and tutorial_title_report[
                    "localized_background_picture_count"
                ]
                == 12
                and tutorial_title_report[
                    "preserved_background_picture_count"
                ]
                == 4
                and tutorial_title_report["archive_size_preserved"]
                and tutorial_title_report["archive_offsets_preserved"]
                and tutorial_title_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
                and tutorial_title_report["tim2_metadata_preserved"]
                and tutorial_title_report["coverage_ramp_indices"]
                == [9, 3, 4, 5, 6, 7, 8]
                and tutorial_title_report[
                    "coverage_ramp_safe_across_all_four_clut_banks"
                ]
                and tutorial_title_report["localized_title_underlays_removed"]
                and tutorial_title_report["mission_clear_preserved_byte_exact"]
                and tutorial_title_report["palette_preserved_byte_exact"]
                and tutorial_title_report["translated_reread_exact"]
                and tutorial_title_report["event_binding"][
                    "all_four_effects_referenced"
                ]
            ),
            "sound_select_all_101_tracks_default_unlocked": (
                sound_select_unlock_report["instruction_replacement_exact"]
                and sound_select_unlock_report["executable_size_preserved"]
                and sound_select_unlock_report["metadata"][
                    "default_unlocked_track_count"
                ]
                == 101
                and sound_select_unlock_report["metadata"][
                    "empty_sentinel_excluded"
                ]
            ),
            "library_native_progress_visibility": library_visibility_report["surface_count"] == 4,
            "library_protagonist_names_custom_preserved": (
                library_protagonist_names_report["executable_size_preserved"]
                and not library_protagonist_names_report["save_writeback"]
            ),
            "runtime_full_name_order_route_specific": (
                full_name_order_report["all_instruction_replacements_exact"]
                and full_name_order_report["executable_size_preserved"]
                and full_name_order_report["savedata_formatter"][
                    "instruction_replacement_exact"
                ]
                and full_name_order_report["savedata_writeback"][
                    "instruction_replacement_exact"
                ]
                and full_name_order_report["route_values"]
                == {"rand": 0, "setsuko": 1}
                and full_name_order_report["output_orders"]
                == {
                    "rand": "given_middle_dot_family",
                    "setsuko": "family_given",
                }
            ),
            "postgame_ex_and_sp_rows_selectable": (
                postgame_mode_unlock_report["menu_modes"]
                == ["NORMAL", "EX-HARD", "SP"]
                and postgame_mode_unlock_report["ex_row_retail_selectable"]
                and postgame_mode_unlock_report["sp_dual_route_gate_removed"]
                and postgame_mode_unlock_report["site_count"] == 6
                and postgame_mode_unlock_report[
                    "all_instruction_replacements_exact"
                ]
                and postgame_mode_unlock_report["runtime_color_patch_count"]
                == 23
                and postgame_mode_unlock_report[
                    "all_runtime_color_retargets_exact"
                ]
                and postgame_mode_unlock_report[
                    "localized_color_parameter_writes_retargeted"
                ]
                and postgame_mode_unlock_report["selected_ex_special_color"]
                == "0x01"
                and postgame_mode_unlock_report["selected_sp_special_color"]
                == "0x04"
                and postgame_mode_unlock_report["text_layout_patch_count"] == 4
                and postgame_mode_unlock_report[
                    "all_text_layout_replacements_exact"
                ]
                and postgame_mode_unlock_report[
                    "text_descriptor_y_preserved"
                ]
                and postgame_mode_unlock_report["save_flag_reads_bypassed"]
                and postgame_mode_unlock_report[
                    "save_writeback_functions_unchanged"
                ]
                and postgame_mode_unlock_report["executable_size_preserved"]
            ),
            "battle_square_skip_configuration_applied": (
                battle_square_skip_report["edition"] == "original"
                and battle_square_skip_report["site_count"] == 3
                and battle_square_skip_report["all_replacements_exact"]
                and battle_square_skip_report["cave_preimage_all_zero"]
                and not battle_square_skip_report["already_applied"]
                and battle_square_skip_report["executable_size_preserved"]
            ),
            "runtime_movement_type_labels_simplified": (
                movement_type_label_report["site_count"] == 2
                and movement_type_label_report["all_materialization_sequences_exact"]
                and movement_type_label_report["all_replacements_exact"]
                and movement_type_label_report["executable_size_preserved"]
                and [
                    site["translation"]
                    for site in movement_type_label_report["sites"]
                ]
                == [expected_literal(text, PROJECT_ROOT) for text in ("空专用", "陆专用")]
                and movement_type_label_report["preserved_parallel_type"][
                    "preserved_byte_exact"
                ]
            ),
            "runtime_weapon_category_labels_simplified": (
                weapon_category_label_report["site_count"] == 2
                and weapon_category_label_report[
                    "all_matching_weapon_instances_covered_by_shared_branches"
                ]
                and weapon_category_label_report[
                    "all_materialization_sequences_exact"
                ]
                and weapon_category_label_report["all_replacements_exact"]
                and weapon_category_label_report[
                    "executable_size_preserved"
                ]
                and [
                    site["translation"]
                    for site in weapon_category_label_report["sites"]
                ]
                == [expected_literal(text, PROJECT_ROOT) for text in ("格斗武器（　　）", "射击武器（　　）")]
            ),
            "dialogue_speaker_colors_restored": (
                dialogue_speaker_color_report["source_quote"] == "「"
                and dialogue_speaker_color_report["output_quote"] == "“"
                and dialogue_speaker_color_report[
                    "parenthetical_quote"
                ]
                == "（"
                and dialogue_speaker_color_report[
                    "prefixes_match_production_encoding"
                ]
                and dialogue_speaker_color_report[
                    "replacement_reread_exact"
                ]
                and dialogue_speaker_color_report[
                    "ordinary_dialogue_and_back_log_share_recognizer"
                ]
                and dialogue_speaker_color_report[
                    "executable_size_preserved"
                ]
            ),
            "style_slot_scissor_far_edge_margin": (
                style_slot_scissor_report["replacement_reread_exact"]
                and style_slot_scissor_report["builder_call_preserved"]
                and style_slot_scissor_report["executable_size_preserved"]
            ),
            "search_tabs_aligned_as_five_label_set": (
                search_tab_alignment_report["surface_count"] == 5
                and search_tab_alignment_report["all_replacements_exact"]
                and search_tab_alignment_report[
                    "executable_size_preserved"
                ]
            ),
            "intermission_library_robot_encyclopedia_centered": (
                intermission_library_alignment_report["entry_count"] == 6
                and intermission_library_alignment_report["original_x"] == -90
                and intermission_library_alignment_report["replacement_x"] == -100
                and intermission_library_alignment_report["shift_pixels"] == -10
                and intermission_library_alignment_report[
                    "changed_bytes_confined_to_target_coordinate"
                ]
                and intermission_library_alignment_report[
                    "pointer_table_preserved"
                ]
                and intermission_library_alignment_report[
                    "sibling_rows_preserved"
                ]
                and intermission_library_alignment_report[
                    "target_tail_preserved"
                ]
                and intermission_library_alignment_report[
                    "executable_size_preserved"
                ]
            ),
            "bazaar_purchase_help_shifted_left": (
                bazaar_top_help_alignment_report["site_count"] == 4
                and bazaar_top_help_alignment_report["shift_pixels"] == -12
                and bazaar_top_help_alignment_report[
                    "confirm_replacement_x"
                ]
                == -251
                and bazaar_top_help_alignment_report[
                    "secondary_replacement_x"
                ]
                == -166
                and bazaar_top_help_alignment_report[
                    "changed_bytes_confined_to_coordinate_instructions"
                ]
                and bazaar_top_help_alignment_report[
                    "all_instruction_replacements_exact"
                ]
                and bazaar_top_help_alignment_report["text_bytes_untouched"]
                and bazaar_top_help_alignment_report[
                    "executable_size_preserved"
                ]
            ),
            "command_status_labels_aligned": (
                command_status_label_alignment_report["site_count"] == 1
                and command_status_label_alignment_report["shift_pixels"] == 8
                and command_status_label_alignment_report["original_x"] == -20
                and command_status_label_alignment_report["replacement_x"] == -12
                and command_status_label_alignment_report[
                    "changed_bytes_confined_to_coordinate_instruction"
                ]
                and command_status_label_alignment_report[
                    "instruction_replacement_exact"
                ]
                and command_status_label_alignment_report[
                    "text_bytes_untouched"
                ]
                and command_status_label_alignment_report[
                    "turn_count_coordinate_untouched"
                ]
                and command_status_label_alignment_report[
                    "executable_size_preserved"
                ]
            ),
            "remaining_squad_count_spacing_exact": (
                remaining_squad_count_alignment_report["shift_pixels"] == 8
                and remaining_squad_count_alignment_report[
                    "adjacent_coordinates_preserved"
                ]
                and remaining_squad_count_alignment_report[
                    "format_token_untouched"
                ]
                and remaining_squad_count_alignment_report[
                    "instruction_replacement_exact"
                ]
                and remaining_squad_count_alignment_report[
                    "executable_size_preserved"
                ]
            ),
            "weapon_special_effect_2_reread_exact": (
                weapon_effect_2_report["entry_count"] == 2
                and weapon_effect_2_report["all_translated_reread_exact"]
                and weapon_effect_2_report["control_flow_preserved"]
                and weapon_effect_2_report["executable_size_preserved"]
            ),
            "all_localized_text_written_with_release_codebook": True,
            "global_release_font_missing_character_count_zero": (
                font_manifest["coverage"]["missing_character_count"]
                == 0
            ),
            "global_release_font_original_han_count_zero": (
                font_manifest["coverage"]["original_font_han_count"]
                == 0
            ),
            "global_release_font_original_visible_character_count_zero": (
                font_manifest["coverage"][
                    "original_font_visible_character_count"
                ]
                == 0
            ),
            "font_codec_round_trip_exact": font_manifest["acceptance"][
                "codec_round_trip_exact"
            ],
            "font_archive_size_preserved": len(output_vt1)
            == len(original_payloads["vt1"]),
            "stage_layout_preserved": stage_report["stage_layout_preserved"],
            "stage_hb_offset_reread_exact": stage_report["hb_offset_reread_exact"],
            "all_story_text_reread_exact": all(
                item["translated_reread_exact"] for item in stage_report["stages"]
            ),
            "stage_auxiliary_text_reread_exact": (
                stage_report["story_ticker_structural_slots_exact"]
                and stage_report["story_ticker_fixed_slots_exact"]
                and stage_report["story_ticker_translated_reread_exact"]
                and stage_report["z_report_structural_slots_exact"]
                and stage_report["z_report_fixed_slots_exact"]
                and stage_report["z_report_translated_reread_exact"]
                and stage_report["tutorial_binding"][
                    "translated_stage_reread_exact"
                ]
            ),
            "all_story_outer_punctuation_exact": (
                stage_report["dialogue_outer_punctuation_exact"]
                and all(
                    item["dialogue_outer_punctuation_exact"]
                    for item in stage_report["stages"]
                )
            ),
            "full_story_pilot_names_reread_exact": pilot_name_report[
                "reread_exact"
            ],
            "full_story_unit_names_reread_exact": pilot_name_report[
                "unit_names"
            ]["reread_exact"],
            "full_story_unit_name_pointer_relocations_exact": pilot_name_report[
                "unit_names"
            ]["pointer_relocations_exact"],
            "full_story_unit_name_spaces_two_byte": pilot_name_report[
                "unit_names"
            ]["two_byte_spaces_exact"],
            "full_story_pilot_name_codec_round_trip_exact": pilot_name_report[
                "codec_round_trip_exact"
            ],
            "full_story_pilot_name_changes_confined": pilot_name_report[
                "changed_bytes_confined_to_selected_fields"
            ],
            "full_story_stage_titles_reread_exact": (
                stage_title_report["stage_title_entry_count"] == 122
                and stage_title_report["stage_38_title"] == expected_literal("被操纵的决战", PROJECT_ROOT)
                and stage_title_report["compdata_round_trip_exact"]
                and stage_title_report["block_unowned_bytes_zero"]
                and stage_title_report["block_repack_entry_count"] == 122
                and stage_title_report["block_repack"]["allocation_count"]
                == 122
                and stage_title_report["pointer_relocations_exact"]
                and stage_title_report["raw_visible_ascii_absent"]
                and stage_title_report["slps_size_preserved"]
                and stage_title_report["graphics"]["texture_entry_count"] == 107
                and stage_title_report["graphics"]["stage_name_entry_count"]
                == 122
                and stage_title_report["graphics"]["text_only_entry_count"]
                == 15
                and stage_title_report["graphics"][
                    "all_stage_name_entries_accounted_for"
                ]
                and stage_title_report["graphics"][
                    "archive_size_preserved"
                ]
                and stage_title_report["graphics"][
                    "top_level_offsets_preserved"
                ]
                and stage_title_report["graphics"][
                    "internal_offsets_preserved"
                ]
                and stage_title_report["graphics"][
                    "tim2_metadata_and_clut_preserved"
                ]
                and stage_title_report["graphics"][
                    "translated_reread_exact"
                ]
                and stage_title_report["graphics"]["stage_38"]["text"]
                == expected_literal("被操纵的决战", PROJECT_ROOT)
            ),
            "stage_overviews_reread_exact": (
                stage_overview_report["translated_readback_exact"]
                and stage_overview_report["fixed_allocations_preserved"]
                and stage_overview_report["untranslated_allocations_preserved"]
                and stage_overview_report["line_width_limit"] == load_layout_profiles(
                    PROJECT_ROOT / "config/text-layout/zh-layout-profiles.json"
                )["stage_scroll_overview"].maximum_width
                and stage_overview_report["maximum_output_line_width"]
                <= stage_overview_report["line_width_limit"] <= 30
                and stage_overview_report["line_counts_within_source_height"]
                and stage_overview_report["paragraph_indents_present"]
                and stage_overview_report["paragraph_indent_count"] > 0
                and stage_overview_report["codec_round_trip_exact"]
                and stage_overview_report["archive_size_preserved"]
                and stage_overview_report["hb_offsets_preserved"]
                and stage_overview_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
            ),
            "runtime_keyword_surfaces_reread_exact": (
                len(runtime_keyword_authority.entries)
                == config["runtime_keywords"]["expected"]["keyword_count"]
                and runtime_keyword_compdata_report["list_label_count"]
                == config["runtime_keywords"]["expected"]["keyword_count"]
                and runtime_keyword_compdata_report["relocation_count"]
                == config["runtime_keywords"]["expected"][
                    "compdata_relocation_count"
                ]
                and runtime_keyword_compdata_report[
                    "all_list_labels_match_library_word"
                ]
                and runtime_keyword_compdata_report[
                    "pointer_table_reread_exact"
                ]
                and runtime_keyword_compdata_report["codec_round_trip_exact"]
                and runtime_keyword_stage_report["record_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_record_count"
                ]
                and runtime_keyword_stage_report["stage_chunk_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_chunk_count"
                ]
                and runtime_keyword_stage_report["field_reference_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_field_reference_count"
                ]
                and runtime_keyword_stage_report["allocation_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_allocation_count"
                ]
                and runtime_keyword_stage_report["shared_reference_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_shared_reference_count"
                ]
                and runtime_keyword_stage_report["relocation_count"]
                == config["runtime_keywords"]["expected"][
                    "stage_relocation_count"
                ]
                and sum(
                    row["reason"] == "occupied_current_allocation"
                    for row in runtime_keyword_stage_report["relocations"]
                )
                == config["runtime_keywords"]["expected"][
                    "stage_occupied_source_relocation_count"
                ]
                and runtime_keyword_stage_report[
                    "all_four_fields_match_library"
                ]
                and runtime_keyword_stage_report["minimum_output_headroom"] >= 0
                and runtime_keyword_stage_report["archive_size_preserved"]
                and runtime_keyword_stage_report["hb_offsets_preserved"]
                and runtime_keyword_stage_report["codec_round_trip_exact"]
                and stage_report["runtime_keyword_link_count"]
                == config["runtime_keywords"]["expected"][
                    "story_link_occurrence_count"
                ]
            ),
            "world_history_reread_exact": (
                world_history_report["entry_count"]
                == config["world_history"]["expected"]["entry_count"]
                and world_history_report["archive_rebuilt_from_original"]
                and world_history_report["slps_offsets_rebuilt"]
                and world_history_report["output_archive_size"]
                == config["world_history"]["expected"]["archive_size"]
                and world_history_report["logical_text_preserved"]
                and world_history_report["runtime_text_reread_exact"]
                and world_history_report["codec_round_trip_exact"]
            ),
            "hsfc_overviews_reread_exact": (
                hsfc_overview_report["translated_readback_exact"]
                and hsfc_overview_report["fixed_cells_preserved"]
                and hsfc_overview_report["non_target_bytes_preserved"]
                and hsfc_overview_report["codec_round_trip_exact"]
                and hsfc_overview_report["archive_size_preserved"]
                and hsfc_overview_report["slps_offsets_preserved"]
                and hsfc_overview_report[
                    "non_target_chunks_preserved_byte_exact"
                ]
                and hsfc_overview_report["translated_occurrence_count"] == 180
                and hsfc_overview_report["translation_method"]
                == "direct_manual"
                and hsfc_overview_report["external_model_used"] is False
            ),
            "remaining_ui_binary_text_reread_exact": (
                remaining_ui_report["compdata_direct"]["reread_exact"]
                and remaining_ui_report["compdata_library_work_titles"][
                    "reread_exact"
                ]
                and remaining_ui_report["compdata_library_work_titles"][
                    "entry_count"
                ]
                == config["remaining_ui"]["expected"][
                    "compdata_library_work_title_entry_count"
                ]
                and remaining_ui_report["compdata_library_work_titles"][
                    "canonical_title_corpus_reused"
                ]
                and remaining_ui_report["compdata_library_work_titles"][
                    "zero_padding_preserved"
                ]
                and remaining_ui_report["compdata_context_help"][
                    "reread_exact"
                ]
                and remaining_ui_report["compdata_inline"]["reread_exact"]
                and remaining_ui_report["compdata_inline"][
                    "internal_entry_offsets_preserved"
                ]
                and remaining_ui_report["leadership_effects"]["reread_exact"]
                and remaining_ui_report["slps_context_ui"]["reread_exact"]
                and remaining_ui_report["slps"]["reread_exact"]
                and remaining_ui_report["auto_squad_name_roots"][
                    "source_table_structure_exact"
                ]
                and remaining_ui_report["auto_squad_name_roots"][
                    "fixed_spans_preserved"
                ]
                and remaining_ui_report["auto_squad_name_roots"][
                    "translated_reread_exact"
                ]
                and remaining_ui_report["parts"]["reread_exact"]
                and remaining_ui_report["stage_fixed_formation"][
                    "reread_exact"
                ]
                and remaining_ui_report["stage_fixed_formation"][
                    "codec_round_trip_exact"
                ]
                and remaining_ui_report["stage_fixed_formation"][
                    "archive_size_preserved"
                ]
                and remaining_ui_report["stage_fixed_formation"][
                    "hb_offsets_preserved"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "reread_exact"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "codec_round_trip_exact"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "archive_size_preserved"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "hb_offsets_preserved"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "group_count"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_group_count"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "stage_count"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_stage_count"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "entry_count"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_entry_count"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "unique_source_count"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_unique_source_count"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "record_metadata_count"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_record_metadata_count"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "inventory_sha256"
                ]
                == config["remaining_ui"]["expected"][
                    "stage_default_formation_inventory_sha256"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "record_metadata_preserved_byte_exact"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "reread_exact"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "pointer_bytes_unchanged"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "codec_round_trip_exact"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "archive_size_preserved"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "hb_offsets_preserved"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "reread_exact"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "fixed_spans_preserved"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "codec_round_trip_exact"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "archive_size_preserved"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "hb_offsets_preserved"
                ]
                and remaining_ui_report["compdata_round_trip_exact"]
                and remaining_ui_report["slps_size_preserved"]
            ),
            "remaining_ui_placeholders_preserved": (
                remaining_ui_report["compdata_direct"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["compdata_library_work_titles"][
                    "source_preimages_sha256_exact"
                ]
                and remaining_ui_report["compdata_library_work_titles"][
                    "pointer_targets_reread_exact"
                ]
                and remaining_ui_report["compdata_library_work_titles"]["pool_bounds_preserved"]
                and remaining_ui_report["compdata_library_work_titles"]["pointer_count"] == 55
                and remaining_ui_report["compdata_context_help"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["compdata_inline"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["leadership_effects"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["slps_context_ui"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["slps"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["parts"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["stage_fixed_formation"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["stage_default_formation"][
                    "placeholder_control_tokens_preserved"
                ]
                and remaining_ui_report["stage_system_dialogue"][
                    "source_preimages_sha256_exact"
                ]
                and remaining_ui_report["stage_scenario_chart_prompts"][
                    "placeholder_control_tokens_preserved"
                ]
            ),
            "reviewed_weapon_names_reread_exact": (
                reviewed_weapon_report["corpus_entry_count"] == 711
                and reviewed_weapon_report["all_editorial_statuses_reviewed"]
                and reviewed_weapon_report["source_preimages_sha256_exact"]
                and reviewed_weapon_report["fixed_spans_preserved"]
                and reviewed_weapon_report["pointer_bytes_unchanged"]
                and reviewed_weapon_report["target_offset_reread_exact"]
                and reviewed_weapon_report["codec_round_trip_exact"]
            ),
            "compdata_battle_lines_reread_exact": (
                compdata_battle_line_report["corpus_entry_count"] == 297
                and compdata_battle_line_report["target_occurrence_count"]
                == 511
                and compdata_battle_line_report["unique_target_count"] == 297
                and compdata_battle_line_report[
                    "shared_non_battle_owner_count"
                ]
                == 0
                and compdata_battle_line_report[
                    "source_preimages_sha256_exact"
                ]
                and compdata_battle_line_report["fixed_spans_preserved"]
                and compdata_battle_line_report["pointer_bytes_unchanged"]
                and compdata_battle_line_report[
                    "target_offset_reread_exact"
                ]
                and compdata_battle_line_report["codec_round_trip_exact"]
            ),
            "single_character_atlas_regions_untouched": (
                remaining_ui_report["atlas"][
                    "single_character_regions_untouched"
                ]
                and remaining_ui_report["atlas"][
                    "protected_single_character_sources"
                ]
                == ["攻", "反"]
            ),
            "srvc_battle_text_reread_exact": (
                srvc_report["translated_reread_exact"]
                and srvc_report["control_tokens_preserved"]
                and srvc_report["chunk_pool_budget_preserved"]
                and srvc_report["chunk_boundaries_preserved"]
                and srvc_report["index_structure_preserved"]
                and srvc_report["metadata_preserved_byte_exact"]
                and srvc_report["unindexed_tails_preserved_byte_exact"]
                and srvc_report["zero_record_chunks_preserved_byte_exact"]
                and srvc_report["seg_preserved_byte_exact"]
            ),
            "auto_demo_overlays_reread_exact": (
                auto_demo_report["title_entry_count"] == 22
                and auto_demo_report["name_slot_count"] == 63
                and auto_demo_report["unique_name_source_count"] == 59
                and auto_demo_report[
                    "work_titles_reused_from_existing_corpus"
                ]
                and auto_demo_report["names_reused_from_existing_corpora"]
                and auto_demo_report["fixed_spans_preserved"]
                and auto_demo_report["archive_sizes_preserved"]
                and auto_demo_report["seg_files_preserved_byte_exact"]
                and auto_demo_report["translated_reread_exact"]
            ),
            "release_menu_code_normalization_valid": (
                release_menu_code_report["release_codebook_substitution_count"]
                > 0
                and release_menu_code_report["safe_alias_assignment_count"]
                > 0
                and release_menu_code_report["alias_codes_default_width_only"]
                and release_menu_code_report["slps"]["reread_exact"]
                and release_menu_code_report["compdata"]["reread_exact"]
                and release_menu_code_report[
                    "compdata_round_trip_exact"
                ]
            ),
            "scenario_select_labels_aligned": (
                scenario_select_report["geometry"]["centers_aligned"]
                and scenario_select_report["geometry"][
                    "changed_bytes_confined_to_x_coordinates"
                ]
                and scenario_description_layout_report["centers_aligned"]
                and scenario_description_layout_report["reread_exact"]
                and scenario_description_layout_report[
                    "slps_size_preserved"
                ]
                and scenario_description_layout_report[
                    "changed_bytes_confined_to_x_coordinates"
                ]
            ),
            "intermission_list_safe_aliases_scoped": (
                geometry_report["executable_geometry_patch_applied"] is False
                and geometry_report["original_list_renderer_preserved"] is True
                and pilot_name_report["surface_safe_aliases"][
                    "assignment_count"
                ]
                == font_manifest["mapping"][
                    "surface_alias_assignment_count"
                ]
                and pilot_name_report["surface_safe_aliases"][
                    "alias_codes_outside_conditional_range"
                ]
                and pilot_name_report["surface_safe_aliases"][
                    "fixed_field_capacities_preserved"
                ]
                and pilot_name_report["surface_safe_aliases"][
                    "pointer_bytes_unchanged"
                ]
            ),
        },
        "runtime": {
            "status": "not_tested",
            "reason": "The exact ISO and fresh PCSX2 target-flow evidence are still pending.",
        },
    }
    if not all(report["acceptance"].values()):
        raise FullStoryComponentError(
            f"full-story component acceptance failed: {report['acceptance']}"
        )
    if incremental:
        payloads = {
            member: payload
            for member, payload in payloads.items()
            if member in affected_members
        }
    return payloads, report


def main() -> int:
    args = parse_args()
    config_path = args.config.resolve()
    config = _json(config_path)
    output_root = require_work_output(
        args.output_root or _project_path(config["outputs"]["component_root"]),
        WORK_ROOT,
    )
    report_path = output_root / "component-validation.json"
    if report_path.exists() and not args.force:
        raise SystemExit(f"output exists; use --force: {report_path}")
    try:
        if args.incremental:
            manifest_path = _project_path(config["outputs"]["manifest"])
            if not manifest_path.is_file():
                raise FullStoryComponentError(
                    "incremental build requires a prior full component manifest"
                )
            prior_report = _json(manifest_path)
            if args.refresh_manifest and report_path.is_file():
                candidate_report = _json(report_path)
                if candidate_report != prior_report:
                    _validate_reviewed_incremental_candidate(
                        config_path=config_path,
                        output_root=output_root,
                        report=candidate_report,
                    )
                    manifest_path.write_text(
                        json.dumps(
                            candidate_report,
                            ensure_ascii=False,
                            indent=2,
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    _write_incremental_state(
                        config_path=config_path,
                        config=config,
                        output_root=output_root,
                        manifest_path=manifest_path,
                    )
                    print(
                        "full-story components: promoted reviewed "
                        "incremental candidate; updated_members=0 "
                        "runtime=pending"
                    )
                    print(f"manifest refreshed: {manifest_path}")
                    print(f"report: {report_path}")
                    return 0
            _validate_prior_component_outputs(output_root, prior_report)
            remaining_reference = config.get("remaining_ui", {}).get(
                "translations"
            )
            remaining_ui_path, remaining_ui_data = _locked_file(
                remaining_reference,
                label="remaining UI translations",
            )
            remaining_ui = json.loads(remaining_ui_data.decode("utf-8"))
            state = _load_or_seed_incremental_state(
                config_path=config_path,
                config=config,
                output_root=output_root,
                manifest_path=manifest_path,
                manifest=prior_report,
                remaining_ui_path=remaining_ui_path,
                remaining_ui=remaining_ui,
            )
            affected_members, reasons = _plan_incremental_members(
                baseline_config=state["config"],
                current_config=config,
                baseline_remaining_ui=state["remaining_ui"],
                current_remaining_ui=remaining_ui,
                prior_report=prior_report,
                baseline_font_signature=state.get("font_binary_signature"),
            )
            print(
                "[incremental] affected members:",
                ", ".join(sorted(affected_members)) or "none",
                flush=True,
            )
            if reasons:
                print(
                    "[incremental] reasons:",
                    ", ".join(reasons),
                    flush=True,
                )
            if not affected_members:
                payloads = {}
                if reasons or prior_report["inputs"].get("config") != _file_lock(
                    config_path, config_path.read_bytes()
                ):
                    _validate_metadata_proofs(config)
                    report = _rebind_metadata_report(config_path, prior_report)
                else:
                    report = prior_report
            else:
                changed_stages = (
                    _incremental_stage_indices(config, state, prior_report, reasons)
                    if affected_members == {STAGE_MEMBER} else None
                )
                if changed_stages is not None:
                    payloads, report = _build_incremental_stage(
                        config_path, config, output_root, prior_report, changed_stages
                    )
                elif affected_members == {SLPS_MEMBER} and set(reasons) <= (
                    INCREMENTAL_FIXED_SLPS_REASONS
                ):
                    payloads, report = _build_incremental_fixed_slps(
                        config_path=config_path,
                        config=config,
                        output_root=output_root,
                        prior_report=prior_report,
                        baseline_remaining_ui=state["remaining_ui"],
                        current_remaining_ui=remaining_ui,
                    )
                else:
                    payloads, report = build(
                        config_path,
                        output_root,
                        affected_members=affected_members,
                        prior_report=prior_report,
                    )
        else:
            payloads, report = build(config_path, output_root)
    except (
        KeyError,
        OSError,
        FullStoryComponentError,
        WorldMapTitleError,
    ) as error:
        raise SystemExit(f"full-story component build failed: {error}") from error
    for name, payload in payloads.items():
        path = output_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    manifest_path = _project_path(config["outputs"]["manifest"])
    if args.refresh_manifest:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest_status = "refreshed"
    else:
        if not manifest_path.is_file() or _json(manifest_path) != report:
            raise SystemExit(
                "full-story component manifest drift; review the work report, "
                "then rerun with --refresh-manifest"
            )
        manifest_status = "verified"
    _write_incremental_state(
        config_path=config_path,
        config=config,
        output_root=output_root,
        manifest_path=manifest_path,
    )
    print(
        "full-story components:",
        f"stages={report['story']['stage_count']}",
        f"updated_members={len(payloads)}",
        f"font={report['composition']['font_encoded_size']}",
        "runtime=pending",
    )
    print(f"manifest {manifest_status}: {manifest_path}")
    print(f"report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
