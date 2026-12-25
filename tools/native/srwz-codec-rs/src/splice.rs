//! Re-encode a decoded edit that moves or adds bytes, keeping the original
//! tokens. A stream packed anew shares hardly a byte with the original; one
//! spliced here differs only where the edit is, so a binary patch stays small.

use std::collections::HashMap;

use super::*;

/// Bytes that must agree before a stretch of the edit counts as moved.
const ANCHOR: usize = 24;

/// Literals (distance 0) or one back-reference, producing `length` bytes at
/// `at` of the new output.
#[derive(Clone, Copy)]
struct Op {
    at: usize,
    length: usize,
    distance: usize,
}

/// `new[new_at..new_at + length]` is `old[old_at..old_at + length]`.
struct Moved {
    new_at: usize,
    old_at: usize,
    length: usize,
}

fn operations(blocks: &[PatchBlock]) -> Vec<Op> {
    let mut ops = Vec::new();
    for block in blocks {
        if block.literal_count > 0 {
            ops.push(Op { at: block.output, length: block.literal_count, distance: 0 });
        }
        ops.extend(block.matches.iter().map(|m| Op { at: m.output, length: m.length, distance: m.distance }));
    }
    ops
}

fn common_prefix(a: &[u8], b: &[u8]) -> usize {
    let words = a.chunks_exact(16).zip(b.chunks_exact(16)).take_while(|(x, y)| x == y).count() * 16;
    words + a[words..].iter().zip(&b[words..]).take_while(|(x, y)| x == y).count()
}

/// What the edit takes over from the original, in the order of the new output.
fn moved(old: &[u8], new: &[u8]) -> Vec<Moved> {
    let mut anchors: HashMap<&[u8], Vec<usize>> = HashMap::new();
    if old.len() >= ANCHOR {
        for at in (0..=old.len() - ANCHOR).step_by(4) {
            anchors.entry(&old[at..at + ANCHOR]).or_default().push(at);
        }
    }
    let mut out: Vec<Moved> = Vec::new();
    let (mut at, mut free, mut shift) = (0usize, 0usize, 0isize);
    while at + ANCHOR <= new.len() {
        let near = usize::try_from(at as isize - shift).unwrap_or(0);
        let key = &new[at..at + ANCHOR];
        let found = if old.get(near..near + ANCHOR) == Some(key) {
            Some(near)
        } else {
            // The candidate that changes the shift least.
            anchors.get(key).map(|list| {
                let i = list.partition_point(|&p| p < near);
                [i.checked_sub(1), Some(i)]
                    .into_iter()
                    .flatten()
                    .filter_map(|i| list.get(i).copied())
                    .min_by_key(|p| p.abs_diff(near))
                    .expect("an anchor has a position")
            })
        };
        let Some(old_at) = found else {
            at += 1;
            continue;
        };
        let back = new[free..at].iter().rev().zip(old[..old_at].iter().rev()).take_while(|(x, y)| x == y).count();
        let length = back + common_prefix(&new[at..], &old[old_at..]);
        out.push(Moved { new_at: at - back, old_at: old_at - back, length });
        shift = at as isize - old_at as isize;
        at = at - back + length;
        free = at;
    }
    out
}

/// `moved` as (new position, old position, length) triplets: all that a patch
/// from `old` to `new` can copy.
pub fn copied_ranges(old: &[u8], new: &[u8]) -> Vec<[usize; 3]> {
    moved(old, new).into_iter().map(|m| [m.new_at, m.old_at, m.length]).collect()
}

struct Writer<'a> {
    new: &'a [u8],
    index: MatchIndex,
    indexed: usize,
    options: EncodeOptions,
    ops: Vec<Op>,
}

impl Writer<'_> {
    /// Whether `distance` back from `at` lie the same `length` bytes.
    fn repeats(&self, at: usize, length: usize, distance: usize) -> bool {
        // A stream opens with a literal.
        !self.ops.is_empty()
            && (1..=at.min(self.options.window_size)).contains(&distance)
            && self.new[at - distance..at - distance + length] == self.new[at..at + length]
    }

    fn put(&mut self, at: usize, length: usize, distance: usize) {
        // One byte is always shorter as a literal, and the encoder asks for it.
        self.ops.push(Op { at, length, distance: if length > 1 { distance } else { 0 } });
    }

    /// Pack a stretch that no original token covers.
    fn pack(&mut self, mut at: usize, end: usize) {
        while at < end {
            while self.indexed < at {
                self.index.add_position(self.new, self.indexed);
                self.indexed += 1;
            }
            let found = search_position(&self.new[..end], &self.index, self.options, 0, at);
            let (length, distance) = if match_gain(found) > 0 && !self.ops.is_empty() {
                (found.length as usize, found.distance as usize)
            } else {
                (1, 0)
            };
            self.put(at, length, distance);
            at += length;
        }
    }
}

/// The edit in the original's tokens, moved with their bytes; packed anew
/// where there are none.
fn keep(old_ops: &[Op], old_size: usize, moves: &[Moved], new: &[u8], options: EncodeOptions) -> Vec<Op> {
    let mut place = vec![usize::MAX; old_size];
    for m in moves {
        for (i, slot) in place[m.old_at..m.old_at + m.length].iter_mut().enumerate() {
            if *slot == usize::MAX {
                *slot = m.new_at + i;
            }
        }
    }
    let mut out = Writer { new, index: MatchIndex::new(new.len()), indexed: 0, options, ops: Vec::new() };
    let mut at = 0;
    for m in moves {
        // What came by before is one long back-reference, no tokens of its own.
        if place[m.old_at] < m.new_at && place[m.old_at + m.length - 1] < m.new_at {
            continue;
        }
        out.pack(at, m.new_at);
        let (start, end) = (m.old_at, m.old_at + m.length);
        for op in &old_ops[old_ops.partition_point(|op| op.at + op.length <= start)..] {
            if op.at >= end {
                break;
            }
            let (a, b) = (op.at.max(start), (op.at + op.length).min(end));
            let (to, length) = (m.new_at + a - start, b - a);
            if op.distance == 0 {
                out.put(to, length, 0);
                continue;
            }
            let moved = to.saturating_sub(place[a - op.distance]);
            match [op.distance, moved].into_iter().find(|&d| out.repeats(to, length, d)) {
                // What is left of a token cut short may be longer than its bytes.
                Some(d) if length < op.length && length <= compact_match_size(d, length) => out.put(to, length, 0),
                Some(d) => out.put(to, length, d),
                None => out.pack(to, to + length),
            }
        }
        at = m.new_at + m.length;
    }
    out.pack(at, new.len());
    out.ops
}

fn serialize(header: &[u8], ops: impl Iterator<Item = Op>, new: &[u8]) -> Result<Vec<u8>, EncodeError> {
    let mut output = header.to_vec();
    let (mut start, mut end) = (0, 0); // of the literals in hand
    let mut matches = Vec::new();
    for op in ops {
        if op.distance == 0 {
            if !matches.is_empty() {
                encode_block(&new[start..end], &matches, &mut output)?;
                matches.clear();
                start = op.at;
            }
            end = op.at + op.length;
        } else {
            matches.push((op.distance as u32, op.length as u32));
        }
    }
    if start < end || !matches.is_empty() {
        encode_block(&new[start..end], &matches, &mut output)?;
    }
    Ok(output)
}

fn cost(op: &Op) -> usize {
    if op.distance == 0 { op.length } else { compact_match_size(op.distance, op.length) }
}

/// The part of `ops` that makes the output from `start` to `end`.
fn part(ops: &[Op], start: usize, end: usize) -> impl Iterator<Item = Op> + '_ {
    let first = ops.partition_point(|op| op.at + op.length <= start);
    ops[first..].iter().take_while(move |op| op.at < end).map(move |op| {
        let (at, stop) = (op.at.max(start), (op.at + op.length).min(end));
        // One byte left of a back-reference is a literal.
        Op { at, length: stop - at, distance: if stop - at > 1 { op.distance } else { 0 } }
    })
}

/// Encode `new` with as many of `stream`'s tokens as possible. If that is
/// larger than `max_size`, the stretches that gain most by it are packed anew,
/// as few as make it fit.
pub fn splice_stream(
    stream: &[u8],
    new: &[u8],
    max_size: Option<usize>,
    min_match_length: usize,
    max_match_chain: usize,
) -> Result<Vec<u8>, EncodeError> {
    let original = decode_stream(stream, 256 * 1024 * 1024, 10, 10_000_000)
        .map_err(|error| EncodeError::new(format!("splice source: {error}")))?;
    let stream = &stream[..original.consumed];
    let old = &original.output;
    if new == old.as_slice() && max_size.is_none_or(|limit| stream.len() <= limit) {
        return Ok(stream.to_vec());
    }
    let needed = uses_conditional_header_value(original.flags, original.window_size, new.len());
    if needed != original.header_unknown_0.is_some() {
        return Err(EncodeError::new("the new size needs another header"));
    }
    let mut header = encode_coded_integer(new.len());
    for value in [Some(original.flags), original.header_unknown_0, Some(original.header_unknown_1)] {
        header.extend(value.map(encode_coded_integer).unwrap_or_default());
    }
    let options = EncodeOptions {
        window_size: original.window_size,
        min_match_length,
        max_match_chain,
        prefix_size: 0,
        lazy_bias: Some(1),
    };
    options.validate(new.len())?;
    let old_ops = operations(&parse_patch_blocks(stream, original.header_size, old.len())?);
    let kept = keep(&old_ops, old.len(), &moved(old, new), new, options);
    let output = serialize(&header, kept.iter().copied(), new)?;
    let Some(limit) = max_size.filter(|&limit| output.len() > limit) else {
        return Ok(output);
    };
    let packed = operations(&parse_patch_blocks(&encode_payload(new, options)?, 0, new.len())?);
    const STRETCHES: usize = 256;
    let cut = |i: usize| new.len() * i / STRETCHES;
    let mut gains: Vec<(usize, usize)> = (0..STRETCHES)
        .filter_map(|i| {
            let size = |ops| part(ops, cut(i), cut(i + 1)).map(|op| cost(&op)).sum::<usize>();
            Some((size(&kept).checked_sub(size(&packed)).filter(|&gain| gain > 0)?, i))
        })
        .collect();
    gains.sort_unstable_by(|a, b| b.cmp(a));
    let (mut low, mut high, mut best) = (0, gains.len() + 1, None);
    while high - low > 1 {
        let middle = (low + high) / 2;
        let mut anew = [false; STRETCHES];
        gains[..middle].iter().for_each(|&(_, i)| anew[i] = true);
        let mut runs = Vec::new(); // neighbours of one kind stay whole
        for i in 0..STRETCHES {
            match runs.last_mut() {
                Some((kind, _, end)) if *kind == anew[i] => *end = cut(i + 1),
                _ => runs.push((anew[i], cut(i), cut(i + 1))),
            }
        }
        let ops = runs.iter().flat_map(|&(anew, start, end)| part(if anew { &packed } else { &kept }, start, end));
        let output = serialize(&header, ops, new)?;
        if output.len() <= limit {
            high = middle;
            best = Some(output);
        } else {
            low = middle;
        }
    }
    best.ok_or_else(|| EncodeError::new("spliced stream does not fit its allocation"))
}
