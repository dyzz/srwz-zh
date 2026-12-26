//! Clean-room SRWZ compressor.
//!
//! The stream grammar is implemented from the repository's independently
//! documented decoder contract. No upstream source is included here.

use std::cmp::min;
use std::fmt;
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::thread;

mod splice;
pub use splice::{copied_ranges, splice_stream};

const NONE: u32 = u32::MAX;
const MAX_MATCH_LENGTH: usize = 0x00ff_ffff;
const MEDIUM_CHAIN_LIMIT: usize = 4096;
const MIN_HASH_HEADS: usize = 1 << 16;
const MAX_HASH_HEADS: usize = 1 << 18;
const MAX_THREADS: usize = 8;

#[derive(Debug, Clone)]
pub struct DecodeError {
    message: String,
    offset: usize,
}

impl DecodeError {
    fn new(message: impl Into<String>, offset: usize) -> Self {
        Self {
            message: message.into(),
            offset,
        }
    }
}

impl fmt::Display for DecodeError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            formatter,
            "{} at input offset 0x{:X}",
            self.message, self.offset
        )
    }
}

impl std::error::Error for DecodeError {}

#[derive(Debug, Clone, Eq, PartialEq)]
pub struct DecodeResult {
    pub output: Vec<u8>,
    pub consumed: usize,
    pub declared_size: usize,
    pub flags: usize,
    pub header_size: usize,
    pub window_size: usize,
    pub header_unknown_0: Option<usize>,
    pub header_unknown_1: usize,
}

struct ByteReader<'a> {
    data: &'a [u8],
    offset: usize,
}

impl<'a> ByteReader<'a> {
    fn new(data: &'a [u8]) -> Self {
        Self { data, offset: 0 }
    }

    fn read_byte(&mut self, context: &str) -> Result<u8, DecodeError> {
        let value = self
            .data
            .get(self.offset)
            .copied()
            .ok_or_else(|| DecodeError::new(format!("truncated {context}"), self.offset))?;
        self.offset += 1;
        Ok(value)
    }

    fn read_bytes(&mut self, count: usize, context: &str) -> Result<&'a [u8], DecodeError> {
        let end = self
            .offset
            .checked_add(count)
            .ok_or_else(|| DecodeError::new(format!("truncated {context}"), self.offset))?;
        if end > self.data.len() {
            return Err(DecodeError::new(
                format!("truncated {context}"),
                self.offset,
            ));
        }
        let value = &self.data[self.offset..end];
        self.offset = end;
        Ok(value)
    }
}

fn decode_coded_integer(
    reader: &mut ByteReader<'_>,
    initial_value: usize,
    max_bytes: usize,
    context: &str,
) -> Result<usize, DecodeError> {
    let mut value = initial_value;
    for _ in 0..max_bytes {
        let current = reader.read_byte(context)?;
        value = value
            .checked_mul(1 << 7)
            .and_then(|shifted| shifted.checked_add((current >> 1) as usize))
            .ok_or_else(|| DecodeError::new(format!("{context} overflow"), reader.offset - 1))?;
        if current & 1 != 0 {
            return Ok(value);
        }
    }
    Err(DecodeError::new(
        format!("{context} exceeds {max_bytes}-byte limit"),
        reader.offset,
    ))
}

pub fn decode_stream(
    data: &[u8],
    max_output_size: usize,
    max_coded_integer_bytes: usize,
    max_tokens: usize,
) -> Result<DecodeResult, DecodeError> {
    if max_coded_integer_bytes == 0 {
        return Err(DecodeError::new(
            "coded integer byte limit must be positive",
            0,
        ));
    }
    if max_tokens == 0 {
        return Err(DecodeError::new("token limit must be positive", 0));
    }
    let mut reader = ByteReader::new(data);
    let declared_size = decode_coded_integer(
        &mut reader,
        0,
        max_coded_integer_bytes,
        "declared output size",
    )?;
    if declared_size > max_output_size {
        return Err(DecodeError::new(
            format!("declared output size {declared_size} exceeds limit {max_output_size}"),
            0,
        ));
    }
    let flags = decode_coded_integer(&mut reader, 0, max_coded_integer_bytes, "flags")?;
    let window_size = window_size_from_flags(flags);
    let header_unknown_0 = if uses_conditional_header_value(flags, window_size, declared_size) {
        Some(decode_coded_integer(
            &mut reader,
            0,
            max_coded_integer_bytes,
            "conditional unknown header value",
        )?)
    } else {
        None
    };
    let header_unknown_1 = decode_coded_integer(
        &mut reader,
        0,
        max_coded_integer_bytes,
        "unknown header value",
    )?;
    let header_size = reader.offset;
    let mut output = Vec::with_capacity(declared_size);
    let mut structural_tokens = 0usize;

    let count_token = |offset: usize, count: &mut usize| -> Result<(), DecodeError> {
        *count += 1;
        if *count > max_tokens {
            return Err(DecodeError::new(
                format!("structural token count exceeds limit {max_tokens}"),
                offset,
            ));
        }
        Ok(())
    };

    while output.len() < declared_size {
        let control_offset = reader.offset;
        count_token(control_offset, &mut structural_tokens)?;
        let control = reader.read_byte("block control")?;
        let mut literal_count = (control & 0x0f) as usize;
        let mut match_count = (control >> 4) as usize;
        if literal_count == 0 {
            literal_count =
                decode_coded_integer(&mut reader, 0, max_coded_integer_bytes, "literal count")?;
            if literal_count == 0 {
                return Err(DecodeError::new(
                    "zero literal count is unsupported by the game decompressor",
                    control_offset,
                ));
            }
        }
        if match_count == 0 {
            match_count =
                decode_coded_integer(&mut reader, 0, max_coded_integer_bytes, "match count")?;
        }
        let remaining = declared_size - output.len();
        if literal_count > remaining {
            return Err(DecodeError::new(
                format!(
                    "literal run of {literal_count} bytes exceeds remaining output size {remaining}"
                ),
                control_offset,
            ));
        }
        output.extend_from_slice(reader.read_bytes(literal_count, "literal run")?);
        if output.len() == declared_size {
            break;
        }
        if match_count == 0 {
            return Err(DecodeError::new(
                "zero match count before end of output is unsupported by the game decompressor",
                control_offset,
            ));
        }
        for _ in 0..match_count {
            if output.len() == declared_size {
                return Err(DecodeError::new(
                    "match count continues after declared output size",
                    reader.offset,
                ));
            }
            let token_offset = reader.offset;
            count_token(token_offset, &mut structural_tokens)?;
            let token = reader.read_byte("back-reference token")?;
            let mut distance_value = ((token & 0x0f) >> 1) as usize;
            if token & 1 == 0 {
                distance_value = decode_coded_integer(
                    &mut reader,
                    distance_value,
                    max_coded_integer_bytes,
                    "back-reference distance",
                )?;
            }
            let distance = distance_value + 1;
            if distance > window_size {
                return Err(DecodeError::new(
                    format!("back-reference distance {distance} exceeds window size {window_size}"),
                    token_offset,
                ));
            }
            if distance > output.len() {
                return Err(DecodeError::new(
                    format!(
                        "back-reference distance {distance} exceeds produced output size {}",
                        output.len()
                    ),
                    token_offset,
                ));
            }
            let mut length_value = (token >> 4) as usize;
            if length_value == 0 {
                length_value = decode_coded_integer(
                    &mut reader,
                    0,
                    max_coded_integer_bytes,
                    "back-reference length",
                )?;
            }
            let length = length_value + 1;
            let remaining = declared_size - output.len();
            if length > remaining {
                return Err(DecodeError::new(
                    format!(
                        "back-reference length {length} exceeds remaining output size {remaining}"
                    ),
                    token_offset,
                ));
            }
            for _ in 0..length {
                let value = output[output.len() - distance];
                output.push(value);
            }
        }
    }

    Ok(DecodeResult {
        output,
        consumed: reader.offset,
        declared_size,
        flags,
        header_size,
        window_size,
        header_unknown_0,
        header_unknown_1,
    })
}

#[derive(Clone, Copy, Debug)]
pub struct EncodeOptions {
    pub window_size: usize,
    pub min_match_length: usize,
    pub max_match_chain: usize,
    pub prefix_size: usize,
    /// Select one lazy-match bias for a faster single pass. `None` exhaustively
    /// tries the clean-room reference range 0..=8 and keeps the smallest stream.
    pub lazy_bias: Option<u8>,
}

impl EncodeOptions {
    pub fn validate(&self, size: usize) -> Result<(), EncodeError> {
        if self.window_size == 0 {
            return Err(EncodeError::new("window size must be positive"));
        }
        if self.min_match_length < 2 {
            return Err(EncodeError::new(
                "minimum match length must be at least two",
            ));
        }
        if self.max_match_chain == 0 {
            return Err(EncodeError::new("maximum match chain must be positive"));
        }
        if self.prefix_size > size {
            return Err(EncodeError::new("prefix size is outside the decoded input"));
        }
        if self.lazy_bias.is_some_and(|bias| bias > 8) {
            return Err(EncodeError::new("lazy bias must be between zero and eight"));
        }
        if size > u32::MAX as usize {
            return Err(EncodeError::new(
                "decoded input exceeds the 32-bit compressor limit",
            ));
        }
        Ok(())
    }
}

#[derive(Debug, Clone)]
pub struct EncodeError {
    message: String,
}

impl EncodeError {
    fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl fmt::Display for EncodeError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.message)
    }
}

impl std::error::Error for EncodeError {}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
struct Match {
    distance: u32,
    length: u32,
}

/// For every position, the closest earlier position with the same 2-, 4- or 16-byte key. Which matches exist at a
/// position depends on the data before it only, never on how that data was tokenized, so the chains are built once and
/// shared by every pass and thread.
struct MatchIndex {
    previous2: Vec<u32>,
    previous4: Vec<u32>,
    previous16: Vec<u32>,
}

fn coded_integer_size(mut value: usize) -> usize {
    let mut size = 1;
    while value >= 0x80 {
        value >>= 7;
        size += 1;
    }
    size
}

pub fn encode_coded_integer(mut value: usize) -> Vec<u8> {
    let mut groups = [0u8; 10];
    let mut start = groups.len() - 1;
    groups[start] = (value & 0x7f) as u8;
    value >>= 7;
    while value != 0 {
        start -= 1;
        groups[start] = (value & 0x7f) as u8;
        value >>= 7;
    }
    let mut encoded = Vec::with_capacity(groups.len() - start);
    for (index, group) in groups[start..].iter().enumerate() {
        let terminal = index + 1 == groups.len() - start;
        encoded.push((group << 1) | u8::from(terminal));
    }
    encoded
}

fn compact_match_size(distance: usize, length: usize) -> usize {
    let distance_value = distance - 1;
    let distance_extension_size = if distance_value <= 7 {
        0
    } else {
        let groups = coded_integer_size(distance_value);
        let top_group = distance_value >> (7 * (groups - 1));
        if groups > 1 && top_group < 8 {
            groups - 1
        } else {
            groups
        }
    };
    let length_value = length - 1;
    let length_extension_size = if length_value <= 0x0f {
        0
    } else {
        coded_integer_size(length_value)
    };
    1 + distance_extension_size + length_extension_size
}

fn maximum_gain_upper_bound(maximum_length: usize) -> i32 {
    if maximum_length < 2 {
        return 0;
    }
    let short_gain = min(maximum_length, 16) - 1;
    if maximum_length <= 16 {
        return short_gain as i32;
    }
    let long_gain = maximum_length - 1 - coded_integer_size(maximum_length - 1);
    short_gain.max(long_gain) as i32
}

fn hash4(data: &[u8], position: usize) -> usize {
    let value = u32::from_le_bytes(
        data[position..position + 4]
            .try_into()
            .expect("four-byte key bounds checked"),
    );
    value.wrapping_mul(0x9e37_79b1) as usize
}

fn hash16(data: &[u8], position: usize) -> usize {
    let first = u64::from_le_bytes(
        data[position..position + 8]
            .try_into()
            .expect("first eight-byte key bounds checked"),
    );
    let second = u64::from_le_bytes(
        data[position + 8..position + 16]
            .try_into()
            .expect("second eight-byte key bounds checked"),
    );
    let mut hash = first ^ second.rotate_left(23);
    hash ^= hash >> 30;
    hash = hash.wrapping_mul(0xbf58_476d_1ce4_e5b9);
    hash ^= hash >> 27;
    hash = hash.wrapping_mul(0x94d0_49bb_1331_11eb);
    (hash ^ (hash >> 31)) as usize
}

fn build_chain(size: usize, start: usize, heads: usize, width: usize, key: impl Fn(usize) -> usize) -> Vec<u32> {
    let mut previous = vec![NONE; size];
    let mut latest = vec![NONE; heads];
    for position in start..(size + 1).saturating_sub(width) {
        let head = &mut latest[key(position)];
        previous[position] = *head;
        *head = position as u32;
    }
    previous
}

impl MatchIndex {
    fn new(data: &[u8], start: usize) -> Self {
        let size = data.len();
        let heads = size
            .div_ceil(2)
            .next_power_of_two()
            .clamp(MIN_HASH_HEADS, MAX_HASH_HEADS);
        let mask = heads - 1;
        Self {
            previous2: build_chain(size, start, 1 << 16, 2, |position| {
                ((data[position] as usize) << 8) | data[position + 1] as usize
            }),
            previous4: build_chain(size, start, heads, 4, |position| hash4(data, position) & mask),
            previous16: build_chain(size, start, heads, 16, |position| hash16(data, position) & mask),
        }
    }
}

/// The best match of each position, searched at most once and shared by every pass. A search is a pure function of the
/// data, so threads that race for a position store the same value.
struct Matches<'a> {
    data: &'a [u8],
    index: MatchIndex,
    options: EncodeOptions,
    history_start: usize,
    found: Vec<AtomicU64>,
}

const UNSEARCHED: u64 = u64::MAX;

impl<'a> Matches<'a> {
    fn new(data: &'a [u8], options: EncodeOptions) -> Self {
        let history_start = options.prefix_size.saturating_sub(options.window_size);
        Self {
            data,
            index: MatchIndex::new(data, history_start),
            options,
            history_start,
            found: (0..data.len()).map(|_| AtomicU64::new(UNSEARCHED)).collect(),
        }
    }

    fn at(&self, position: usize) -> Match {
        let stored = self.found[position].load(Ordering::Relaxed);
        if stored != UNSEARCHED {
            return Match { distance: (stored >> 32) as u32, length: stored as u32 };
        }
        let found = search_position(self.data, &self.index, self.options, self.history_start, position);
        self.found[position].store(
            (u64::from(found.distance) << 32) | u64::from(found.length),
            Ordering::Relaxed,
        );
        found
    }

    /// Walk the input from many starting points at once, so that the passes find nearly every match already searched.
    /// This fills the store only; it decides nothing about the stream.
    fn search_ahead(&self, threads: usize) {
        let start = self.options.prefix_size;
        let step = ((self.data.len() - start) / (threads * 16)).max(4096);
        let next = AtomicUsize::new(0);
        thread::scope(|scope| {
            for _ in 0..threads {
                scope.spawn(|| loop {
                    let mut position = start + next.fetch_add(1, Ordering::Relaxed) * step;
                    let end = min(position + step, self.data.len());
                    if position >= end {
                        return;
                    }
                    while position < end {
                        position = match self.accepted(position, 0) {
                            Some(found) => position + found.length as usize,
                            None => position + 1,
                        };
                    }
                });
            }
        });
    }

    /// The match a pass takes at this position, unless the next position offers one better by more than the bias.
    fn accepted(&self, position: usize, lazy_bias: i32) -> Option<Match> {
        let current = self.at(position);
        let gain = match_gain(current);
        if current.length < 2 || gain <= 0 {
            return None;
        }
        if position + 1 < self.data.len() && match_gain(self.at(position + 1)) > gain + lazy_bias {
            return None;
        }
        Some(current)
    }
}

fn match_gain(found: Match) -> i32 {
    if found.distance == 0 || found.length < 2 {
        0
    } else {
        found.length as i32
            - compact_match_size(found.distance as usize, found.length as usize) as i32
    }
}

fn match_length(
    data: &[u8],
    position: usize,
    candidate: usize,
    known_length: usize,
    maximum_length: usize,
) -> usize {
    let mut length = known_length;
    while length + 8 <= maximum_length {
        let current = u64::from_ne_bytes(
            data[position + length..position + length + 8]
                .try_into()
                .expect("current word bounds checked"),
        );
        let previous = u64::from_ne_bytes(
            data[candidate + length..candidate + length + 8]
                .try_into()
                .expect("candidate word bounds checked"),
        );
        if current != previous {
            break;
        }
        length += 8;
    }
    while length < maximum_length && data[position + length] == data[candidate + length] {
        length += 1;
    }
    length
}

fn consider_candidate(
    data: &[u8],
    position: usize,
    candidate: usize,
    known_length: usize,
    maximum_length: usize,
    min_match_length: usize,
    best: &mut Match,
) {
    let distance = position - candidate;
    let length = match_length(data, position, candidate, known_length, maximum_length);
    if length < min_match_length {
        return;
    }
    let gain = length as i32 - compact_match_size(distance, length) as i32;
    let best_gain = match_gain(*best);
    if gain > best_gain
        || (gain == best_gain
            && (length > best.length as usize
                || (length == best.length as usize
                    && (best.distance == 0 || distance < best.distance as usize))))
    {
        *best = Match {
            distance: distance as u32,
            length: length as u32,
        };
    }
}

#[allow(clippy::too_many_arguments)]
fn search_chain(
    data: &[u8],
    previous: &[u32],
    mut candidate: u32,
    position: usize,
    lower_bound: usize,
    known_length: usize,
    maximum_length: usize,
    min_match_length: usize,
    chain_limit: usize,
    maximum_gain: i32,
    best: &mut Match,
) -> bool {
    let mut remaining = chain_limit;
    while candidate != NONE && candidate as usize >= lower_bound && remaining > 0 {
        let candidate_position = candidate as usize;
        if data[position..position + known_length]
            == data[candidate_position..candidate_position + known_length]
        {
            consider_candidate(
                data,
                position,
                candidate_position,
                known_length,
                maximum_length,
                min_match_length,
                best,
            );
        }
        if match_gain(*best) == maximum_gain && best.length as usize == maximum_length {
            return true;
        }
        candidate = previous[candidate as usize];
        remaining -= 1;
    }
    false
}

fn search_position(
    data: &[u8],
    index: &MatchIndex,
    options: EncodeOptions,
    history_start: usize,
    position: usize,
) -> Match {
    let maximum_length = min(data.len() - position, MAX_MATCH_LENGTH);
    if maximum_length < options.min_match_length {
        return Match::default();
    }
    let lower_bound = history_start.max(position.saturating_sub(options.window_size));
    let maximum_gain = maximum_gain_upper_bound(maximum_length);
    let mut best = Match::default();

    if maximum_length >= 16
        && search_chain(
            data,
            &index.previous16,
            index.previous16[position],
            position,
            lower_bound,
            16,
            maximum_length,
            options.min_match_length,
            options.max_match_chain,
            maximum_gain,
            &mut best,
        )
    {
        return best;
    }
    if maximum_length >= 4
        && search_chain(
            data,
            &index.previous4,
            index.previous4[position],
            position,
            lower_bound,
            4,
            maximum_length,
            options.min_match_length,
            options.max_match_chain.min(MEDIUM_CHAIN_LIMIT),
            maximum_gain,
            &mut best,
        )
    {
        return best;
    }
    if maximum_length >= 2 {
        search_chain(
            data,
            &index.previous2,
            index.previous2[position],
            position,
            lower_bound,
            2,
            maximum_length,
            options.min_match_length,
            options.max_match_chain,
            maximum_gain,
            &mut best,
        );
    }
    best
}

fn distance_encoding(distance: usize) -> (u8, Vec<u8>) {
    let distance_value = distance - 1;
    if distance_value <= 7 {
        return (((distance_value as u8) << 1) | 1, Vec::new());
    }
    let encoded = encode_coded_integer(distance_value);
    if encoded.len() > 1 && encoded[0] >> 1 < 8 {
        return (((encoded[0] >> 1) << 1), encoded[1..].to_vec());
    }
    (0, encoded)
}

fn encode_block(
    literals: &[u8],
    matches: &[(u32, u32)],
    output: &mut Vec<u8>,
) -> Result<(), EncodeError> {
    if literals.is_empty() {
        return Err(EncodeError::new(
            "game-compatible blocks require at least one literal",
        ));
    }
    let literal_nibble = if literals.len() <= 0x0f {
        literals.len() as u8
    } else {
        0
    };
    let match_nibble = if !matches.is_empty() && matches.len() <= 0x0f {
        matches.len() as u8
    } else {
        0
    };
    output.push((match_nibble << 4) | literal_nibble);
    if literal_nibble == 0 {
        output.extend(encode_coded_integer(literals.len()));
    }
    if match_nibble == 0 {
        output.extend(encode_coded_integer(matches.len()));
    }
    output.extend_from_slice(literals);

    for &(distance, length) in matches {
        if distance == 0 || length < 2 {
            return Err(EncodeError::new("invalid match"));
        }
        let (distance_bits, distance_extension) = distance_encoding(distance as usize);
        let length_value = length as usize - 1;
        let (length_bits, length_extension) = if length_value <= 0x0f {
            ((length_value as u8) << 4, Vec::new())
        } else {
            (0, encode_coded_integer(length_value))
        };
        output.push(length_bits | distance_bits);
        output.extend(distance_extension);
        output.extend(length_extension);
    }
    Ok(())
}

fn encode_payload_for_bias(matches: &Matches, lazy_bias: i32) -> Result<Vec<u8>, EncodeError> {
    let (data, options) = (matches.data, matches.options);
    let mut output = Vec::new();
    let mut literal_start = options.prefix_size;
    let mut match_sequence_start: Option<usize> = None;
    let mut pending_matches: Vec<(u32, u32)> = Vec::new();
    let mut position = options.prefix_size;

    while position < data.len() {
        // a block starts with at least one literal
        let accepted = matches
            .accepted(position, lazy_bias)
            .filter(|_| !(pending_matches.is_empty() && position == literal_start));
        let Some(current) = accepted else {
            if !pending_matches.is_empty() {
                let sequence_start =
                    match_sequence_start.expect("pending matches require a sequence start");
                encode_block(
                    &data[literal_start..sequence_start],
                    &pending_matches,
                    &mut output,
                )?;
                literal_start = position;
                match_sequence_start = None;
                pending_matches.clear();
            }
            position += 1;
            continue;
        };

        if pending_matches.is_empty() {
            match_sequence_start = Some(position);
        }
        pending_matches.push((current.distance, current.length));
        position += current.length as usize;
    }

    if !pending_matches.is_empty() {
        let sequence_start =
            match_sequence_start.expect("pending matches require a sequence start");
        encode_block(
            &data[literal_start..sequence_start],
            &pending_matches,
            &mut output,
        )?;
    } else if literal_start < data.len() {
        encode_block(&data[literal_start..], &[], &mut output)?;
    }
    Ok(output)
}

pub fn encode_payload(data: &[u8], options: EncodeOptions) -> Result<Vec<u8>, EncodeError> {
    options.validate(data.len())?;
    if data.is_empty() || options.prefix_size == data.len() {
        return Ok(Vec::new());
    }
    let matches = Matches::new(data, options);
    let candidates = match options.lazy_bias {
        Some(bias) => vec![encode_payload_for_bias(&matches, i32::from(bias))],
        None => {
            let threads = thread::available_parallelism().map_or(1, |count| count.get().min(MAX_THREADS));
            matches.search_ahead(threads);
            (0..=8).map(|bias| encode_payload_for_bias(&matches, bias)).collect()
        }
    };
    let mut best: Option<Vec<u8>> = None;
    for candidate in candidates {
        let candidate = candidate?;
        let replace = best.as_ref().is_none_or(|current| {
            candidate.len() < current.len()
                || (candidate.len() == current.len() && candidate < *current)
        });
        if replace {
            best = Some(candidate);
        }
    }
    Ok(best.expect("non-empty suffix produces at least one payload"))
}

fn window_size_from_flags(flags: usize) -> usize {
    1usize << (((flags >> 1) & 0x0f) + 8)
}

fn uses_conditional_header_value(flags: usize, window_size: usize, size: usize) -> bool {
    flags & 0x40 != 0 && (window_size <= size || (flags & 0x21) != 1)
}

pub fn flags_for_size(size: usize) -> usize {
    let exponent = if size <= 1 {
        8
    } else {
        (usize::BITS - (size - 1).leading_zeros()) as usize
    }
    .clamp(8, 23);
    ((exponent - 8) << 1) | 1
}

pub fn encode_stream(
    data: &[u8],
    flags: usize,
    header_unknown_0: Option<usize>,
    header_unknown_1: usize,
    min_match_length: usize,
    max_match_chain: usize,
    lazy_bias: Option<u8>,
) -> Result<Vec<u8>, EncodeError> {
    let window_size = window_size_from_flags(flags);
    let needs_conditional = uses_conditional_header_value(flags, window_size, data.len());
    if needs_conditional != header_unknown_0.is_some() {
        return Err(EncodeError::new(
            "conditional header value does not match the selected flags",
        ));
    }
    let mut output = encode_coded_integer(data.len());
    output.extend(encode_coded_integer(flags));
    if let Some(value) = header_unknown_0 {
        output.extend(encode_coded_integer(value));
    }
    output.extend(encode_coded_integer(header_unknown_1));
    output.extend(encode_payload(
        data,
        EncodeOptions {
            window_size,
            min_match_length,
            max_match_chain,
            prefix_size: 0,
            lazy_bias,
        },
    )?);
    Ok(output)
}

struct PatchMatch {
    start: usize,
    end: usize,
    output: usize,
    distance: usize,
    length: usize,
}

fn touches(changed: &[usize], start: usize, length: usize) -> bool {
    let index = changed.partition_point(|&position| position < start);
    index < changed.len() && changed[index] < start + length
}

fn match_token(distance: usize, length: usize) -> Vec<u8> {
    let (distance_bits, distance_extension) = distance_encoding(distance);
    let length_value = length - 1;
    let (length_bits, length_extension) = if (1..=0x0f).contains(&length_value) {
        ((length_value as u8) << 4, Vec::new())
    } else {
        (0, encode_coded_integer(length_value))
    };
    let mut token = vec![length_bits | distance_bits];
    token.extend(distance_extension);
    token.extend(length_extension);
    token
}

/// Offsets inside a back-reference whose output or source byte changed.
fn changed_offsets(changed: &[usize], item: &PatchMatch) -> Vec<usize> {
    let mut offsets = Vec::new();
    for base in [item.output, item.output - item.distance] {
        let first = changed.partition_point(|&position| position < base);
        offsets.extend(
            changed[first..]
                .iter()
                .take_while(|&&position| position < base + item.length)
                .map(|&position| position - base),
        );
    }
    offsets.sort_unstable();
    offsets.dedup();
    offsets
}

fn push_patched_block(output: &mut Vec<u8>, literals: &[u8], tokens: &[Vec<u8>]) {
    let literal_nibble = if literals.len() <= 0x0f { literals.len() as u8 } else { 0 };
    let match_nibble = if !tokens.is_empty() && tokens.len() <= 0x0f { tokens.len() as u8 } else { 0 };
    output.push((match_nibble << 4) | literal_nibble);
    if literal_nibble == 0 {
        output.extend(encode_coded_integer(literals.len()));
    }
    if match_nibble == 0 {
        output.extend(encode_coded_integer(tokens.len()));
    }
    output.extend_from_slice(literals);
    for token in tokens {
        output.extend_from_slice(token);
    }
}

struct PatchBlock {
    start: usize,
    literal_start: usize,
    literal_count: usize,
    end: usize,
    output: usize,
    output_end: usize,
    matches: Vec<PatchMatch>,
}

fn parse_patch_blocks(
    stream: &[u8],
    header_size: usize,
    total: usize,
) -> Result<Vec<PatchBlock>, EncodeError> {
    let error = |error: DecodeError| EncodeError::new(format!("patch parse: {error}"));
    let mut reader = ByteReader::new(stream);
    reader.offset = header_size;
    let mut position = 0usize;
    let mut blocks = Vec::new();
    while position < total {
        let start = reader.offset;
        let control = reader.read_byte("block control").map_err(error)?;
        let mut literal_count = (control & 0x0f) as usize;
        let mut match_count = (control >> 4) as usize;
        if literal_count == 0 {
            literal_count = decode_coded_integer(&mut reader, 0, 10, "literal count").map_err(error)?;
        }
        if match_count == 0 {
            match_count = decode_coded_integer(&mut reader, 0, 10, "match count").map_err(error)?;
        }
        let literal_start = reader.offset;
        reader.read_bytes(literal_count, "literal run").map_err(error)?;
        let output = position;
        position += literal_count;
        let mut matches = Vec::new();
        if position < total {
            for _ in 0..match_count {
                let token_start = reader.offset;
                let token = reader.read_byte("back-reference token").map_err(error)?;
                let mut distance_value = ((token & 0x0f) >> 1) as usize;
                if token & 1 == 0 {
                    distance_value =
                        decode_coded_integer(&mut reader, distance_value, 10, "distance").map_err(error)?;
                }
                let mut length_value = (token >> 4) as usize;
                if length_value == 0 {
                    length_value = decode_coded_integer(&mut reader, 0, 10, "length").map_err(error)?;
                }
                let length = length_value + 1;
                matches.push(PatchMatch {
                    start: token_start,
                    end: reader.offset,
                    output: position,
                    distance: distance_value + 1,
                    length,
                });
                position += length;
            }
        }
        blocks.push(PatchBlock {
            start,
            literal_start,
            literal_count,
            end: reader.offset,
            output,
            output_end: position,
            matches,
        });
    }
    Ok(blocks)
}

/// Append blocks, keeping each original token that still produces the
/// modified bytes. `carry` holds literals that must open the next block.
fn emit_patched_blocks(
    output: &mut Vec<u8>,
    stream: &[u8],
    modified: &[u8],
    changed: &[usize],
    blocks: &[PatchBlock],
    carry: &mut Vec<u8>,
) {
    let total = modified.len();
    for block in blocks {
        let invalid: Vec<bool> = block
            .matches
            .iter()
            .map(|item| {
                touches(changed, item.output, item.length)
                    || touches(changed, item.output - item.distance, item.length)
            })
            .collect();
        let literal_end = block.output + block.literal_count;
        if carry.is_empty() && !invalid.contains(&true) {
            output.extend_from_slice(&stream[block.start..block.literal_start]);
            output.extend_from_slice(&modified[block.output..literal_end]);
            output.extend_from_slice(&stream[block.literal_start + block.literal_count..block.end]);
            continue;
        }
        let mut literals = std::mem::take(carry);
        literals.extend_from_slice(&modified[block.output..literal_end]);
        let mut tokens: Vec<Vec<u8>> = Vec::new();
        let mut add_literals = |literals: &mut Vec<u8>, tokens: &mut Vec<Vec<u8>>, bytes: &[u8]| {
            if !tokens.is_empty() {
                push_patched_block(output, literals, tokens);
                literals.clear();
                tokens.clear();
            }
            literals.extend_from_slice(bytes);
        };
        for (item, bad) in block.matches.iter().zip(invalid) {
            if !bad {
                tokens.push(stream[item.start..item.end].to_vec());
                continue;
            }
            // Keep every still-valid stretch at the same distance; changed
            // offsets and stretches too short for a token become literals.
            let mut cursor = 0usize;
            let mut stops = changed_offsets(changed, item);
            stops.push(item.length);
            for stop in stops {
                if stop > cursor {
                    let run = stop - cursor;
                    let at = item.output + cursor;
                    if run >= 3 {
                        tokens.push(match_token(item.distance, run));
                    } else {
                        add_literals(&mut literals, &mut tokens, &modified[at..at + run]);
                    }
                }
                if stop < item.length {
                    let at = item.output + stop;
                    add_literals(&mut literals, &mut tokens, &modified[at..at + 1]);
                }
                cursor = stop + 1;
            }
        }
        if tokens.is_empty() && block.output_end < total {
            *carry = literals;
        } else {
            push_patched_block(output, &literals, &tokens);
        }
    }
}

/// Split a payload's trailing literal-only block off as carried literals.
fn take_trailing_literal_block(payload: &mut Vec<u8>) -> Result<Vec<u8>, EncodeError> {
    let error = |error: DecodeError| EncodeError::new(format!("window parse: {error}"));
    let mut reader = ByteReader::new(payload);
    let mut last = None;
    while reader.offset < payload.len() {
        let start = reader.offset;
        let control = reader.read_byte("block control").map_err(error)?;
        let mut literal_count = (control & 0x0f) as usize;
        let mut match_count = (control >> 4) as usize;
        if literal_count == 0 {
            literal_count = decode_coded_integer(&mut reader, 0, 10, "literal count").map_err(error)?;
        }
        if match_count == 0 {
            match_count = decode_coded_integer(&mut reader, 0, 10, "match count").map_err(error)?;
        }
        let literal_start = reader.offset;
        reader.read_bytes(literal_count, "literal run").map_err(error)?;
        for _ in 0..match_count {
            let token = reader.read_byte("back-reference token").map_err(error)?;
            if token & 1 == 0 {
                decode_coded_integer(&mut reader, 0, 10, "distance").map_err(error)?;
            }
            if token >> 4 == 0 {
                decode_coded_integer(&mut reader, 0, 10, "length").map_err(error)?;
            }
        }
        last = Some((start, literal_start, literal_count, match_count));
    }
    match last {
        Some((start, literal_start, literal_count, 0)) => {
            let literals = payload[literal_start..literal_start + literal_count].to_vec();
            payload.truncate(start);
            Ok(literals)
        }
        _ => Ok(Vec::new()),
    }
}

/// Re-encode a same-size decoded edit without recompressing the stream.
///
/// Original tokens are kept byte for byte wherever they still produce the
/// modified bytes. When the patched stream does not fit `max_size`, a
/// growing window around the edit is re-encoded with the fit profile, using
/// the preceding output as history, until it fits. The result decodes to
/// `modified` by construction; callers still verify it.
pub fn patch_stream(
    stream: &[u8],
    modified: &[u8],
    max_size: Option<usize>,
    min_match_length: usize,
    max_match_chain: usize,
) -> Result<Vec<u8>, EncodeError> {
    let original = decode_stream(stream, 256 * 1024 * 1024, 10, 10_000_000)
        .map_err(|error| EncodeError::new(format!("patch source: {error}")))?;
    if original.output.len() != modified.len() {
        return Err(EncodeError::new("patch requires the same decoded size"));
    }
    let changed: Vec<usize> = original
        .output
        .iter()
        .zip(modified)
        .enumerate()
        .filter_map(|(index, (before, after))| (before != after).then_some(index))
        .collect();
    let stream = &stream[..original.consumed];
    if changed.is_empty() {
        return Ok(stream.to_vec());
    }
    let total = modified.len();
    let blocks = parse_patch_blocks(stream, original.header_size, total)?;
    let fits = |candidate: &Vec<u8>| max_size.is_none_or(|limit| candidate.len() <= limit);
    let first = changed[0];
    let last = *changed.last().unwrap();
    for margin in [0usize, 16 << 10, 64 << 10, 256 << 10, 1 << 20, 4 << 20] {
        let mut output = stream[..original.header_size].to_vec();
        let mut carry = Vec::new();
        if margin == 0 {
            emit_patched_blocks(&mut output, stream, modified, &changed, &blocks, &mut carry);
        } else {
            let window_start = first.saturating_sub(margin);
            let window_end = (last + 1 + margin).min(total);
            let left = blocks.partition_point(|block| block.output <= window_start) - 1;
            let right = blocks.partition_point(|block| block.output_end < window_end);
            let right = right.min(blocks.len() - 1);
            output.extend_from_slice(&stream[blocks[0].start..blocks[left].start]);
            let mut window = encode_payload(
                &modified[..blocks[right].output_end],
                EncodeOptions {
                    window_size: original.window_size,
                    prefix_size: blocks[left].output,
                    min_match_length,
                    max_match_chain,
                    lazy_bias: Some(1),
                },
            )?;
            if blocks[right].output_end < total {
                carry = take_trailing_literal_block(&mut window)?;
            }
            output.extend(window);
            emit_patched_blocks(
                &mut output,
                stream,
                modified,
                &changed,
                &blocks[right + 1..],
                &mut carry,
            );
        }
        if !carry.is_empty() {
            return Err(EncodeError::new("patch left literal bytes without a block"));
        }
        if fits(&output) {
            return Ok(output);
        }
    }
    Err(EncodeError::new("patched stream does not fit its allocation"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn coded_integer_known_boundaries() {
        assert_eq!(encode_coded_integer(0), vec![0x01]);
        assert_eq!(encode_coded_integer(42), vec![0x55]);
        assert_eq!(encode_coded_integer(127), vec![0xff]);
        assert_eq!(encode_coded_integer(128), vec![0x02, 0x01]);
        assert_eq!(encode_coded_integer(16_383), vec![0xfe, 0xff]);
    }

    #[test]
    fn literal_only_fixture_is_game_compatible() {
        let encoded = encode_stream(b"abc", 1, None, 0, 2, 64, None).unwrap();
        assert_eq!(
            encoded,
            vec![0x07, 0x03, 0x01, 0x03, 0x01, b'a', b'b', b'c']
        );
        let decoded = decode_stream(&encoded, 1024, 10, 1024).unwrap();
        assert_eq!(decoded.output, b"abc");
        assert_eq!(decoded.consumed, encoded.len());
        assert_eq!(decoded.declared_size, 3);
        assert_eq!(decoded.flags, 1);
        assert_eq!(decoded.header_size, 3);
        assert_eq!(decoded.window_size, 256);
        assert_eq!(decoded.header_unknown_0, None);
        assert_eq!(decoded.header_unknown_1, 0);
    }

    #[test]
    fn decoder_rejects_coded_integer_overflow() {
        let mut encoded = vec![0xfe; 9];
        encoded.push(0xff);
        let error = decode_stream(&encoded, usize::MAX, 10, 1024).unwrap_err();
        assert!(error.to_string().contains("declared output size overflow"));
    }

    #[test]
    fn decoder_rejects_truncated_literal_run() {
        let encoded = vec![0x07, 0x03, 0x01, 0x03, 0x01, b'a'];
        let error = decode_stream(&encoded, 1024, 10, 1024).unwrap_err();
        assert!(error.to_string().contains("truncated literal run"));
    }

    #[test]
    fn repetitive_input_uses_an_overlap_match() {
        let encoded = encode_stream(&vec![b'A'; 4096], 9, None, 0, 2, 65_535, None).unwrap();
        assert!(encoded.len() < 32);
    }

    #[test]
    fn prefix_payload_still_starts_with_a_literal() {
        let data = b"abcdabcdabcdabcd";
        let payload = encode_payload(
            data,
            EncodeOptions {
                window_size: 256,
                min_match_length: 2,
                max_match_chain: 65_535,
                prefix_size: 4,
                lazy_bias: None,
            },
        )
        .unwrap();
        assert!(!payload.is_empty());
        assert_ne!(payload[0] & 0x0f, 0);
    }

    #[test]
    fn single_lazy_bias_is_a_valid_deterministic_profile() {
        let data = b"literal-abcdabcdabcdabcd-tail";
        let options = EncodeOptions {
            window_size: 256,
            min_match_length: 2,
            max_match_chain: 65_535,
            prefix_size: 0,
            lazy_bias: Some(4),
        };
        let first = encode_payload(data, options).unwrap();
        let second = encode_payload(data, options).unwrap();
        assert_eq!(first, second);
    }

    #[test]
    fn lazy_bias_outside_the_portfolio_is_rejected() {
        let error = EncodeOptions {
            window_size: 256,
            min_match_length: 2,
            max_match_chain: 64,
            prefix_size: 0,
            lazy_bias: Some(9),
        }
        .validate(16)
        .unwrap_err();
        assert_eq!(
            error.to_string(),
            "lazy bias must be between zero and eight"
        );
    }
    fn sample_text() -> Vec<u8> {
        let words: [&[u8]; 12] = [
            b"plain ", b"forest ", b"mountain ", b"sea ", b"city ", b"base ",
            b"desert ", b"space ", b"river ", b"road ", b"bridge ", b"ruins ",
        ];
        let mut state = 0x2545_f491u32;
        let mut data = Vec::new();
        while data.len() < 400_000 {
            state = state.wrapping_mul(1_103_515_245).wrapping_add(12_345);
            data.extend_from_slice(words[(state >> 16) as usize % words.len()]);
            if state & 0x700 == 0 {
                data.extend_from_slice(&state.to_le_bytes());
            }
        }
        data
    }

    fn decoded(stream: &[u8]) -> Vec<u8> {
        let result = decode_stream(stream, 256 * 1024 * 1024, 10, 10_000_000).unwrap();
        assert_eq!(result.consumed, stream.len());
        result.output
    }

    #[test]
    fn splice_stream_keeps_tokens_around_added_bytes() {
        let data = sample_text();
        let flags = flags_for_size(data.len());
        let native = encode_stream(&data, flags, None, 0, 6, 2, None).unwrap();
        let new = [&data[..70_000], &b"a new track, "[..], &data[1000..3000], &data[70_000..]].concat();
        let kept = splice_stream(&native, &new, None, 2, 64).unwrap();
        assert_eq!(decoded(&kept), new);
        assert!(kept.len() < native.len() + 200, "{} of {}", kept.len(), native.len());
        // In the native allocation: some stretches are packed anew.
        let tight = splice_stream(&native, &new, Some(native.len()), 2, 64).unwrap();
        assert!(tight.len() <= native.len());
        assert_eq!(decoded(&tight), new);
        assert_eq!(splice_stream(&native, &data, None, 2, 64).unwrap(), native);
        assert_eq!(decoded(&splice_stream(&native, &data[5..200_001], None, 2, 64).unwrap()), data[5..200_001]);
        assert!(splice_stream(&native, &new, Some(100), 2, 64).is_err());
        // Unchanged data in less room.
        let less = splice_stream(&native, &data, Some(native.len() - 1000), 2, 64).unwrap();
        assert!(less.len() <= native.len() - 1000);
        assert_eq!(decoded(&less), data);
        let mut end = 0;
        for [at, from, length] in copied_ranges(&data, &new) {
            assert!(at >= end && new[at..at + length] == data[from..from + length]);
            end = at + length;
        }
        assert_eq!(end, new.len());
    }

    #[test]
    fn patch_stream_keeps_tokens_and_decodes_to_the_edit() {
        let data = sample_text();
        let flags = flags_for_size(data.len());
        let stream = encode_stream(&data, flags, None, 0, 3, 64, None).unwrap();
        let mut modified = data.clone();
        modified[7..12].copy_from_slice(b"99999");
        modified[40_000..40_004].copy_from_slice(b"SEA!");
        let patched = patch_stream(&stream, &modified, None, 2, 1024).unwrap();
        let reread = decode_stream(&patched, 256 * 1024 * 1024, 10, 10_000_000).unwrap();
        assert_eq!(reread.output, modified);
        assert_eq!(reread.consumed, patched.len());
        assert!(patched.len() <= stream.len() + 256);
        assert_eq!(patch_stream(&stream, &data, None, 2, 1024).unwrap(), stream);
        // A weaker native stream with no spare allocation: the edit only fits
        // once a window around it is re-encoded with the fit profile.
        let native = encode_stream(&data, flags, None, 0, 6, 2, None).unwrap();
        assert!(patch_stream(&native, &modified, None, 2, 1024).unwrap().len() > native.len());
        let tight = patch_stream(&native, &modified, Some(native.len()), 2, 1024).unwrap();
        assert!(tight.len() <= native.len());
        assert_eq!(decode_stream(&tight, 256 * 1024 * 1024, 10, 10_000_000).unwrap().output, modified);
    }
}
