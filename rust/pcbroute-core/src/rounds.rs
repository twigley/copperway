//! Many batches of a negotiation round in one call (router/rounds.py): for each batch the costs, the search, the footprints and the counts,
//! in the same order and with the same kernels as one batch at a time from Python. Nvidia only.

use std::ffi::c_void;
use std::time::{Duration, Instant};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::{core, costs_words, foot_copies, foot_launch, foot_marks, near_vias, search_words, Core};

const INF_BITS: i64 = 0x7f80_0000;
const JOB: usize = 28;
const KIND: usize = 10;
const CHUNK: i64 = 1 << 20; // cells of footprints in one piece of memory

/// The board, as addresses: on the card, but for tht_host (H, W) int32.
#[derive(FromPyObject)]
#[pyo3(from_item_all)]
pub struct Board {
    l: i32, h: i32, w: i32, i16: bool, hist: u64, layer_cost: u64, owner_t: u64, owner_n: u64, tht: u64, tht_host: u64, occ_t: u64, occ_v: u64,
    bits: u64, via_cost: f32, pres: f32, tie: f32, stream: u64,
    /// Room on the card for the maps of the largest batch, for what goes to the card (words of 4 bytes), and for the footprints (int64).
    maps: u64, maps_bytes: i64, desk: u64, desk_words: i64, feet: u64, feet_cells: i64,
    /// Seconds from now after which a search does not count as settled.
    deadline: Option<f64>,
}

type Cell = [i32; 3];

#[derive(Clone, Copy)]
struct Foot {
    t: u64, nt: i64, v: u64, nv: i64,
    /// Rows and columns that hold all its cells: first, last, first, last.
    span: [i32; 4],
}

fn meet(a: &[i32; 4], b: &[i32; 4]) -> bool { a[0] <= b[1] && b[0] <= a[1] && a[2] <= b[3] && b[2] <= a[3] }

struct Job {
    net: usize, win: [i32; 4], src: (usize, usize), dst: (usize, usize), old: (usize, usize), via_end: bool, blocked: Option<(usize, usize)>,
    kind: usize, via_cells: i32, owner_v: i64, vias: Vec<Cell>, foot: Option<Foot>,
    path: Vec<Cell>, // (only of a net whose pair keeps a gap)
}

struct Net {
    id: i32, cls: i32, seek: i32, grow: i32, hole: usize, jobs: (usize, usize),
    /// A required width: its cells, and the map of where it does not hold, on the card (H, W) and as bits here (the first cell is the top bit).
    must: i32, zone: i64, zone_bits: u64,
    /// The gap of a pair: the other net (-1: none), the table of offsets, how far it reaches, the map of where it does not hold.
    partner: i64, gap: (usize, usize), far: i32, free: u64,
}
const NET: usize = 15;

/// Offsets of a footprint: address of the table, its longest list, how far it reaches, the lengths of its 7 lists.
struct Kind { head: u64, longest: i64, reach: i32, n: [i64; 7] }

fn i64s(b: &[u8]) -> Vec<i64> { b.chunks_exact(8).map(|x| i64::from_le_bytes(x.try_into().unwrap())).collect() }
fn i32s(b: &[u8]) -> Vec<i32> { b.chunks_exact(4).map(|x| i32::from_le_bytes(x.try_into().unwrap())).collect() }
fn err(e: impl Into<String>) -> PyErr { PyRuntimeError::new_err(e.into()) }

/// A table of lists for the kernels lists_*: address, end when all lie one after the other, job, for each list that is not empty.
fn table(lists: impl Iterator<Item = (u64, i64, i64)>) -> (Vec<i64>, i64) {
    let mut end = 0;
    let rows = lists.filter(|l| l.1 > 0).flat_map(|(a, n, job)| {
        end += n;
        [a as i64, end, job]
    }).collect();
    (rows, end)
}

/// Adds `by` to the counts for the footprints of some nets, once for each cell of a net. desk: room on the card for the tables.
fn count(c: &Core, b: &Board, desk: u64, nets: &[Vec<Foot>], by: f32) -> PyResult<()> {
    let f = c.batch.ok_or_else(|| err("no batch calls on this card"))?;
    let (mut all, mut todo): (Vec<i64>, Vec<(u64, i32, i64, u64, u64)>) = (Vec::new(), Vec::new());
    let via_bits = b.bits + 4 * ((b.l as i64 * b.h as i64 * b.w as i64 + 31) / 32) as u64;
    for feet in nets {
        for ((rows, cells), occ, bits) in [(table(feet.iter().map(|f| (f.t, f.nt, 0))), b.occ_t, b.bits),
                                           (table(feet.iter().map(|f| (f.v, f.nv, 0))), b.occ_v, via_bits)] {
            todo.push((desk + 8 * all.len() as u64, rows.len() as i32 / 3, cells, occ, bits));
            all.extend(rows);
        }
    }
    if !all.is_empty() {
        c.driver.write(desk, all.as_ptr() as u64, 8 * all.len(), b.stream).map_err(err)?;
    }
    for (mut t, mut n, cells, mut occ, mut bits) in todo {
        let mut y = by;
        foot_launch(c, f.lists_count, cells, b.stream, args!(t, n, occ, bits, y))?;
        foot_launch(c, f.lists_clear, cells, b.stream, args!(t, n, bits))?;
    }
    Ok(())
}

/// Memory for footprints in pieces that Python owns (`alloc`).
struct Arena { at: u64, left: i64 }

impl Arena {
    fn take(&mut self, alloc: &Bound<'_, PyAny>, n: i64) -> PyResult<u64> {
        if n > self.left {
            self.left = n.max(CHUNK);
            self.at = alloc.call1((self.left,))?.extract()?;
        }
        let a = self.at;
        self.at += 8 * n as u64;
        self.left -= n;
        Ok(a)
    }
}

/// jobs (n, JOB) int64: net, window, start and length in `cells` of src, dst and the path of now (0: none that limits the search), via_end,
/// footprint (address and length for tracks, for vias; -1: no path), blocked (start, length; -1: none), vias (start, length), kind, via cells,
/// address of the via map, span of the footprint (4), whole path (start, length; only of a net with a partner). The connections of a net are side by side, in the order of the router.
/// nets (n, NET) int64: id, class, seek, grow, table of holes, first job, how many, then as in Net. A net and its partner are both there. kinds (n, KIND). holes: (start, length) in `cells` for each table.
/// batches: Hb, Wb, how many jobs, the jobs, for each. going(): false ends the work before the next batch (not asked for the first one).
/// Returns the batches done, a row (job, state, path cells, vias, tracks and vias of the footprint with their addresses, near vias) for each job
/// of them, the cells of these lists, and (passes, cells searched, searches, seconds for costs, search, footprints).
/// state: 0 known to have no way, 1 a path, 2 none, 3 none and no way exists.
#[pyfunction]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn route_batches(py: Python<'_>, b: Board, jobs: &[u8], nets: &[u8], kinds: &[u8], holes: Vec<(usize, usize)>, cells: &[u8], batches: &[u8],
                     ask_first: bool, going: Bound<'_, PyAny>, alloc: Bound<'_, PyAny>)
                     -> PyResult<(usize, Py<PyBytes>, Py<PyBytes>, (i64, i64, i64, f64, f64, f64))> {
    let c = core()?;
    let start = Instant::now();
    let end = b.deadline.map(|s| start + Duration::from_secs_f64(s.clamp(0.0, 1e8)));
    let cells: Vec<Cell> = i32s(cells).chunks_exact(3).map(|x| [x[0], x[1], x[2]]).collect();
    let mut jobs: Vec<Job> = i64s(jobs).chunks_exact(JOB).map(|r| {
        let at = |k: usize| (r[k] as usize, r[k + 1].max(0) as usize);
        Job {
            net: r[0] as usize, win: [r[1] as i32, r[2] as i32, r[3] as i32, r[4] as i32], src: at(5), dst: at(7), old: at(9), via_end: r[11] != 0,
            foot: (r[13] >= 0).then_some(Foot { t: r[12] as u64, nt: r[13], v: r[14] as u64, nv: r[15], span: [r[22] as i32, r[23] as i32, r[24] as i32, r[25] as i32] }),
            blocked: (r[17] >= 0).then_some(at(16)), vias: cells[r[18] as usize..(r[18] + r[19]) as usize].to_vec(),
            path: cells[r[26] as usize..(r[26] + r[27]) as usize].to_vec(),
            kind: (r[20] & 0xffff_ffff) as usize, via_cells: (r[20] >> 32) as i32, owner_v: r[21],
        }
    }).collect();
    let nets: Vec<Net> = i64s(nets).chunks_exact(NET).map(|r| Net {
        id: r[0] as i32, cls: r[1] as i32, seek: r[2] as i32, grow: r[3] as i32, hole: r[4] as usize, jobs: (r[5] as usize, (r[5] + r[6]) as usize),
        must: r[7] as i32, zone: r[8], zone_bits: r[9] as u64, partner: r[10], gap: (r[11] as usize, r[12] as usize), far: r[13] as i32, free: r[14] as u64,
    }).collect();
    let mut is_partner = vec![false; nets.len()];
    nets.iter().filter(|k| k.partner >= 0).for_each(|k| is_partner[k.partner as usize] = true);
    let kinds: Vec<Kind> = i64s(kinds).chunks_exact(KIND).map(|r| Kind {
        head: r[0] as u64, longest: r[1], reach: r[2] as i32, n: r[3..10].try_into().unwrap(),
    }).collect();
    let reach: Vec<i32> = holes.iter().map(|&(a, n)| cells[a..a + n].iter().map(|o| o[1].abs().max(o[2].abs())).max().unwrap_or(0)).collect();
    // SAFETY: Python keeps this map of H x W int32 for the time of the call
    let tht: &[i32] = unsafe { std::slice::from_raw_parts(b.tht_host as *const i32, b.h as usize * b.w as usize) };
    let (l, plane) = (b.l as i64, b.h as i64 * b.w as i64);
    let owner_size = if b.i16 { 2 } else { 4 };
    let todo = i64s(batches);
    let (mut at, mut done) = (0usize, 0usize);
    let (mut rows, mut out): (Vec<i64>, Vec<Cell>) = (Vec::new(), Vec::new());
    let (mut passes, mut searched, mut searches, mut spent) = (0i64, 0i64, 0i64, [0.0f64; 3]);
    let mut arena = Arena { at: 0, left: 0 };
    let mut host: Vec<i32> = Vec::new();
    while at < todo.len() {
        if (done > 0 || ask_first) && !going.call0()?.is_truthy()? {
            break;
        }
        py.check_signals()?;
        let (hb, wb, n) = (todo[at], todo[at + 1], todo[at + 2] as usize);
        let batch: Vec<usize> = todo[at + 3..at + 3 + n].iter().map(|&x| x as usize).collect();
        at += 3 + n;
        done += 1;
        let t0 = Instant::now();
        // the vias of the other connections of the net whose holes reach the window: no via beside them, and they decide if a way exists
        let near: Vec<Vec<Cell>> = batch.iter().map(|&x| {
            let (j, net) = (&jobs[x], &nets[jobs[x].net]);
            let (r, [i0, i1, j0, j1]) = (reach[net.hole], j.win);
            (net.jobs.0..net.jobs.1).filter(|&o| o != x).flat_map(|o| jobs[o].vias.iter())
                .filter(|v| v[1] >= i0 - r && v[1] < i1 + r && v[2] >= j0 - r && v[2] < j1 + r).copied().collect()
        }).collect();
        let known: Vec<bool> = batch.iter().zip(&near).map(|(&x, v)| jobs[x].blocked.is_some_and(|(a, n)| cells[a..a + n] == v[..])).collect();
        let live: Vec<(usize, usize)> = (0..n).filter(|&q| !known[q]).map(|q| (q, batch[q])).collect();
        let mut found: Vec<Option<Vec<Cell>>> = vec![None; n];
        let mut state: Vec<i64> = known.iter().map(|&k| if k { 0 } else { 2 }).collect();
        if !live.is_empty() {
            let (bn, hw) = (live.len() as i64, hb * wb);
            // the costs
            host.clear();
            for &(_, x) in &live {
                host.extend([jobs[x].owner_v as i32, (jobs[x].owner_v >> 32) as i32]);
            }
            let mut pairs = Vec::new(); // (the job, its d, the cells of the other half in reach)
            for (q, &(_, x)) in live.iter().enumerate() {
                let (j, k) = (&jobs[x], &nets[jobs[x].net]);
                let mut grow = k.grow;
                if k.partner >= 0 {
                    let ([i0, i1, j0, j1], far, (a, z)) = (j.win, k.far, nets[k.partner as usize].jobs);
                    let there: Vec<Cell> = jobs[a..z].iter().flat_map(|o| o.path.iter())
                        .filter(|v| v[1] >= i0 - far && v[1] < i1 + far && v[2] >= j0 - far && v[2] < j1 + far).map(|v| [v[0], v[1] - i0, v[2] - j0]).collect();
                    if !there.is_empty() {
                        pairs.push((q, grow, there, k));
                        grow = 0; // (pair_grow has done it)
                    }
                }
                host.extend([j.win[0], j.win[2], j.win[1] - j.win[0], j.win[3] - j.win[2], k.id, k.cls, k.seek, grow, k.must, k.grow + j.via_cells]);
            }
            let pairs: Vec<_> = pairs.into_iter().map(|(q, d, there, k)| {
                let at = host.len() as i64;
                host.extend(there.iter().flatten());
                let off = host.len() as i64;
                host.extend(cells[k.gap.0..k.gap.0 + k.gap.1].iter().flat_map(|o| [o[1], o[2]]));
                (q as i32, d, at, there.len() as i64, off, k.gap.1 as i64, k.free)
            }).collect();
            let mut zones = 0;
            if live.iter().any(|&(_, x)| nets[jobs[x].net].must > 0) {
                host.resize(host.len().next_multiple_of(2), 0);
                zones = host.len() as i64;
                host.extend(live.iter().map(|&(_, x)| nets[jobs[x].net].zone).flat_map(|z| [z as i32, (z >> 32) as i32]));
            }
            let mut lists = Vec::new();
            for (h, &(a, m)) in holes.iter().enumerate() {
                let first = host.len() as i64;
                for (q, &(p, x)) in live.iter().enumerate().filter(|(_, (_, x))| nets[jobs[*x].net].hole == h) {
                    host.extend(near[p].iter().flat_map(|v| [q as i32, v[1] - jobs[x].win[0], v[2] - jobs[x].win[2]]));
                }
                let have = (host.len() as i64 - first) / 3;
                if have > 0 {
                    lists.push((first, have, host.len() as i64, m as i64));
                    host.extend(cells[a..a + m].iter().flat_map(|o| [o[1], o[2]]));
                }
            }
            let own: Vec<(i64, Foot)> = live.iter().enumerate().flat_map(|(q, &(_, x))| {
                let ((a, z), [i0, i1, j0, j1]) = (nets[jobs[x].net].jobs, jobs[x].win);
                jobs[a..z].iter().filter_map(|o| o.foot).filter(move |f| meet(&f.span, &[i0, i1 - 1, j0, j1 - 1]))
                    .map(move |f| (q as i64, f))
            }).collect();
            host.resize(host.len().next_multiple_of(2), 0);
            let mut feet = [(0, 0, 0); 2];
            for (k, (rows, cells)) in [table(own.iter().map(|(q, f)| (f.t, f.nt, *q))), table(own.iter().map(|(q, f)| (f.v, f.nv, *q)))].into_iter().enumerate() {
                feet[k] = (host.len() as i64, rows.len() as i32 / 3, cells);
                host.extend(rows.iter().flat_map(|&x| [x as i32, (x >> 32) as i32]));
            }
            let desk = |words: i64| -> PyResult<u64> {
                if words <= b.desk_words { Ok(b.desk) } else { alloc.call1(((words + 1) / 2,))?.extract() }
            };
            let maxlen = 8 * (hb + wb) * l;
            let columns = bn * ((hb + 31) / 32) * ((wb + 31) / 32);
            let (big, flat) = ((4 * bn * l * hw + 7) & !7, (4 * bn * hw + 7) & !7);
            let need = 3 * big + 3 * flat + 8 * bn * maxlen + columns * (2 * l + 1);
            if need > b.maps_bytes {
                return Err(err(format!("route_batches: a batch needs {need} bytes, room for {}", b.maps_bytes)));
            }
            let (cc, o) = (b.maps, b.maps + big as u64); // the search uses the room of o again
            let (cv, ov) = (o + big as u64, o + (big + flat) as u64);
            let near_pair = ov + flat as u64;
            let zone = near_pair + big as u64;
            let walks = zone + flat as u64;
            let flags = walks + 8 * (bn * maxlen) as u64;
            let words = host.len() as i64;
            let dev = desk(words)?;
            costs_words(host.as_ptr() as u64, words, dev, bn, 0, vec![], feet, zones, pairs, near_pair, b.occ_t, b.occ_v, o, ov, b.hist, b.layer_cost, b.owner_t, b.owner_n,
                        b.tht, if zones > 0 { zone } else { 0 }, cc, cv, b.l, b.h, b.w, hb as i32, wb as i32, b.pres, b.via_cost, false, b.i16, b.stream)?;
            near_vias(dev, bn, lists, hb as i32, wb as i32, cv, b.stream)?;
            let t1 = Instant::now();
            spent[0] += (t1 - t0).as_secs_f64();
            // the search
            let t = live.iter().map(|&(_, x)| jobs[x].dst.1).max().unwrap_or(1);
            let index = |x: usize, v: &Cell| v[0] as i64 * hw + (v[1] - jobs[x].win[0]) as i64 * wb + (v[2] - jobs[x].win[2]) as i64;
            let part = |(a, n): (usize, usize)| &cells[a..a + n];
            let mut send: Vec<i64> = Vec::new();
            for &(_, x) in &live {
                let d = part(jobs[x].dst);
                send.extend((0..t).map(|e| index(x, d.get(e).unwrap_or(&d[0]))));
            }
            send.extend(std::iter::repeat_n(INF_BITS << 32, bn as usize));
            send.resize(send.len() + 3 * bn as usize, 0);
            let lists = |of: fn(&Job) -> (usize, usize), send: &mut Vec<i64>| {
                let was = send.len();
                for (q, &(_, x)) in live.iter().enumerate() {
                    send.extend(part(of(&jobs[x])).iter().map(|v| index(x, v) + q as i64 * l * hw));
                }
                (send.len() - was) as i64
            };
            let n_src = lists(|j| j.src, &mut send);
            let n_old = lists(|j| j.old, &mut send);
            let mut small: Vec<f32> = vec![0.0; 5];
            small.extend(live.iter().map(|&(_, x)| if jobs[x].old.1 > 0 { 0.0 } else { f32::INFINITY }));
            for &(_, x) in &live {
                let (d, w) = (part(jobs[x].dst), jobs[x].win);
                let span = |k: usize| (d.iter().map(|v| v[k]).min().unwrap(), d.iter().map(|v| v[k]).max().unwrap());
                let ((r0, r1), (c0, c1)) = (span(1), span(2));
                small.extend([(r0 - w[0]) as f32, (r1 - w[0]) as f32, (c0 - w[2]) as f32, (c1 - w[2]) as f32, f32::INFINITY, jobs[x].via_end as i32 as f32]);
            }
            small.resize(small.len().next_multiple_of(2), 0.0);
            send.extend(small.chunks_exact(2).map(|p| (p[0].to_bits() as u64 | (p[1].to_bits() as u64) << 32) as i64));
            let limit = 4 * (hb + wb) * l;
            let dev = desk(2 * send.len() as i64)?;
            let (took, words) = search_words(send.as_ptr() as u64, send.len() as i64, dev, o, cc, cv, flags, walks, bn, l, hb, wb, t as i64, n_src,
                                             n_old, 2, 8, 4, limit, maxlen, b.tie, b.stream)?;
            let settled = took < limit && !end.is_some_and(|e| Instant::now() > e);
            passes += took;
            searches += 1;
            searched += bn * l * hw;
            let (m, mut from) = (bn as usize, 4 * bn as usize);
            for (q, &(p, x)) in live.iter().enumerate() {
                let reached = (words[q] >> 32) < INF_BITS;
                if reached && words[3 * m + q] != 0 {
                    let len = words[2 * m + q] as usize;
                    let w = jobs[x].win;
                    found[p] = Some(words[from..from + len].iter().rev()
                        .map(|&v| [(v / hw) as i32, (v % hw / wb) as i32 + w[0], (v % hw % wb) as i32 + w[2]]).collect());
                    from += len;
                    state[p] = 1;
                } else if settled && !reached {
                    state[p] = 3;
                }
            }
            spent[1] += t1.elapsed().as_secs_f64();
        }
        // the footprints of the new paths, and the counts of the nets that changed
        let t2 = Instant::now();
        let mut changed: Vec<usize> = Vec::new();
        for (p, &x) in batch.iter().enumerate() {
            if (jobs[x].foot.is_some() || found[p].is_some()) && !changed.contains(&jobs[x].net) {
                changed.push(jobs[x].net);
            }
        }
        let mut group: Vec<(usize, i64, [i32; 4])> = Vec::new(); // (place in the batch, room, span)
        let mut moved: Vec<(usize, [i32; 4])> = batch.iter().filter_map(|&x| jobs[x].foot.map(|f| (jobs[x].net, f.span))).collect();
        let mut vias: Vec<Vec<Cell>> = Vec::with_capacity(n);
        for (p, &x) in batch.iter().enumerate() {
            let j = &jobs[x];
            let Some(f) = &found[p] else {
                vias.push(vec![]);
                continue;
            };
            let v: Vec<Cell> = f.windows(2).filter(|s| s[0][0] != s[1][0]).map(|s| s[1]).chain(f.last().copied().filter(|_| j.via_end))
                .filter(|v| tht[v[1] as usize * b.w as usize + v[2] as usize] != nets[j.net].id).collect();
            let k = &kinds[j.kind];
            let mut span = [i32::MAX, i32::MIN, i32::MAX, i32::MIN];
            for c in f.iter().chain(&v) {
                span = [span[0].min(c[1]), span[1].max(c[1]), span[2].min(c[2]), span[3].max(c[2])];
            }
            let span = [span[0] - k.reach, span[1] + k.reach, span[2] - k.reach, span[3] + k.reach];
            let (a, z) = (f.len() as i64, v.len() as i64);
            let cap = (l * (span[1] - span[0] + 1) as i64 * (span[3] - span[2] + 1) as i64)
                .min((a * k.n[..3].iter().max().unwrap() + z * l * k.n[5]).max(a * k.n[3].max(k.n[4]) + z * k.n[6]));
            group.push((p, cap, span));
            moved.push((j.net, span));
            vias.push(v);
        }
        // a footprint of the net that no change comes near would only be taken out and put back
        let lists = |jobs: &[Job]| -> Vec<Vec<Foot>> {
            changed.iter().map(|&k| jobs[nets[k].jobs.0..nets[k].jobs.1].iter().filter_map(|o| o.foot)
                .filter(|f| moved.iter().any(|(n, s)| *n == k && meet(s, &f.span))).collect()).collect()
        };
        count(c, &b, b.desk, &lists(&jobs), -1.0)?;
        for (p, (&x, v)) in batch.iter().zip(vias).enumerate() {
            (jobs[x].foot, jobs[x].vias) = (None, v);
            if is_partner[jobs[x].net] {
                jobs[x].path = found[p].clone().unwrap_or_default();
            }
        }
        let mut made = vec![];
        let mut first = 0;
        while first < group.len() {
            let (mut last, mut room) = (first, 0);
            while last < group.len() && (last == first || room + 2 * group[last].1 <= b.feet_cells) {
                room += 2 * group[last].1;
                last += 1;
            }
            let to: u64 = if room <= b.feet_cells { b.feet } else { alloc.call1((room,))?.extract()? };
            host.clear();
            let (mut list, mut used) = (Vec::new(), 0i64);
            for &(p, cap, _) in &group[first..last] {
                let j = &jobs[batch[p]];
                let (k, net, from) = (&kinds[j.kind], &nets[j.net], host.len() as i64);
                host.extend(found[p].as_ref().unwrap().iter().flat_map(|v| {
                    // a required width: wide everywhere but in the zone
                    let at = v[1] as usize * b.w as usize + v[2] as usize;
                    // SAFETY: Python keeps the bits of H x W cells for the time of the call
                    let wide = net.must > 0 && unsafe { *(net.zone_bits as *const u8).add(at >> 3) } >> (7 - (at & 7)) & 1 == 0;
                    [v[0], v[1], v[2], wide as i32]
                }));
                host.extend(j.vias.iter().flat_map(|v| [v[0], v[1], v[2], 2]));
                let owner = b.owner_t + (net.cls as i64 * l * plane * owner_size) as u64;
                list.push((from, (host.len() as i64 - from) / 4, k.head, k.longest, owner, net.id, to + 8 * used as u64, cap));
                used += 2 * cap;
            }
            let rows = host.len() as i64;
            host.resize(host.len() + 2 * list.len(), 0);
            let words = host.len() as i64;
            let dev: u64 = if words <= b.desk_words { b.desk } else { alloc.call1(((words + 1) / 2,))?.extract()? };
            let sizes = foot_marks(host.as_ptr() as u64, words, dev, rows, list.clone(), b.i16, b.bits, b.l, b.h, b.w, b.stream)?;
            for ((&(p, cap, span), &(nt, nv)), l) in group[first..last].iter().zip(&sizes).zip(&list) {
                let (t, v) = (arena.take(&alloc, nt)?, arena.take(&alloc, nv)?);
                made.extend([(t, l.6, nt), (v, l.6 + 8 * cap as u64, nv)]);
                jobs[batch[p]].foot = Some(Foot { t, nt, v, nv, span });
            }
            foot_copies(std::mem::take(&mut made), b.stream)?;
            first = last;
        }
        count(c, &b, b.desk, &lists(&jobs), 1.0)?;
        for (p, &x) in batch.iter().enumerate() {
            let (j, path) = (&jobs[x], found[p].take().unwrap_or_default());
            let f = j.foot.unwrap_or(Foot { t: 0, nt: 0, v: 0, nv: 0, span: [0; 4] });
            let why: &[Cell] = if state[p] == 3 { &near[p] } else { &[] };
            rows.extend([x as i64, state[p], path.len() as i64, j.vias.len() as i64, f.t as i64, f.nt, f.v as i64, f.nv, why.len() as i64]);
            out.extend(path.iter().chain(&j.vias).chain(why));
        }
        spent[2] += t2.elapsed().as_secs_f64();
    }
    let rows: Vec<u8> = rows.iter().flat_map(|x| x.to_le_bytes()).collect();
    let out: Vec<u8> = out.iter().flatten().flat_map(|x| x.to_le_bytes()).collect();
    Ok((done, PyBytes::new(py, &rows).unbind(), PyBytes::new(py, &out).unbind(), (passes, searched, searches, spent[0], spent[1], spent[2])))
}
