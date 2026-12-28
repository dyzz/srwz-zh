"""Prepare SP punctuation before sizing the font slot."""

from srwz.codec import decode_production, reencode_changed_suffix
from srwz.font import GLYPH_SIZE, decode_glyph, encode_glyph, sha256_bytes
from srwz.font_rasterizer import full_width_dash
from srwz.native_parentheses import replace_parenthesis_slots
from install_font import sp_offsets, VT1_TABLE, FONT_CHUNK, JAPANESE_FONT_SHA256


def decoded_font(vt1, exe):
    offsets = sp_offsets(exe, VT1_TABLE, len(vt1))
    start, end = offsets[FONT_CHUNK:FONT_CHUNK + 2]
    return start, end, decode_production(vt1[start:end])


def native_font(vt1, exe):
    original = decoded_font(vt1, exe)[2].output
    if sha256_bytes(original) != JAPANESE_FONT_SHA256:
        raise ValueError("native SP parenthesis source font identity drift")
    return original


def extend_dash(font, assignments):
    """The locked SP baseline predates the full-width localized em dash."""
    targets = [r["glyph_index"] for r in assignments
               if r["character"] == "—" and r["code"] == "8FDD"]
    if len(targets) != 1 or any(r["glyph_index"] in targets and r["character"] != "—"
                                for r in assignments):
        raise ValueError("missing or shared SP em dash slot")
    index, = targets
    pixels = full_width_dash(decode_glyph(font, index))
    if not any(pixels):
        raise ValueError("blank SP em dash")
    start = index * GLYPH_SIZE
    return font[:start] + encode_glyph(pixels) + font[start + GLYPH_SIZE:]


def enlarge_middle_dot(font, assignments):
    """Match the main font in SP's frozen baseline using the localized alias."""
    def slot(character, code):
        indices = [r["glyph_index"] for r in assignments
                   if r["character"] == character and r["code"] == code]
        if len(indices) != 1 or not 0 <= indices[0] < len(font) // GLYPH_SIZE:
            raise ValueError(f"missing or invalid SP dot slot {code}")
        return indices[0]

    target = slot("·", "904B")
    source = slot("・", "8FD5")  # 8145 holds the original Japanese artwork.
    if any(r["glyph_index"] == target and r["character"] != "·" for r in assignments):
        raise ValueError("shared SP middle dot slot")
    start = target * GLYPH_SIZE
    dot = font[source * GLYPH_SIZE:(source + 1) * GLYPH_SIZE]
    if not any(dot):
        raise ValueError("blank SP middle dot")
    return font[:start] + dot + font[start + GLYPH_SIZE:]


def prepare_font(font, expected_sha256, original_vt1, original_exe, assignments, codec):
    before = decode_production(font)
    if sha256_bytes(before.output) != expected_sha256:
        raise ValueError("SP shared font identity drift")
    after, report = replace_parenthesis_slots(
        before.output, native_font(original_vt1, original_exe), assignments)
    extended = extend_dash(after, assignments)
    report["dash_changed"] = extended != after
    after = enlarge_middle_dot(extended, assignments)
    report["middle_dot_changed"] = after != extended
    # Size the existing, guarded audio relocation from the final compressed font.
    packed = reencode_changed_suffix(font, after, **codec, original_result=before)
    if decode_production(packed).output != after:
        raise ValueError("SP punctuation font roundtrip failed")
    report.update(source_decoded_font_sha256=JAPANESE_FONT_SHA256,
                  decoded_font_sha256=sha256_bytes(after),
                  codes_unchanged=True, renderer_widths_unchanged=True)
    return packed, report


def verify_parentheses(vt1, exe, original_vt1, original_exe, assignments, report):
    actual = decoded_font(vt1, exe)[2].output
    expected, copies = replace_parenthesis_slots(
        actual, native_font(original_vt1, original_exe), assignments)
    if actual != extend_dash(actual, assignments):
        raise ValueError("SP em dash does not span its cell")
    if actual != enlarge_middle_dot(actual, assignments):
        raise ValueError("SP middle dot differs from the localized large dot")
    if actual != expected or copies["copies"] != report["copies"]:
        raise ValueError("SP native parenthesis pixels differ in final ISO")
    if (sha256_bytes(actual) != report["decoded_font_sha256"] or
            report["source_decoded_font_sha256"] != JAPANESE_FONT_SHA256):
        raise ValueError("SP native parenthesis font receipt drift")
    return {"all_native_parentheses_byte_exact": True, "copies": copies["copies"]}
