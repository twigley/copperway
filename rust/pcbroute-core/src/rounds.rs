//! Many batches of a negotiation round in one call (router/rounds.py): for each batch the costs, the search, the footprints and the counts,
//! in the same order and with the same kernels as one batch at a time from Python. Nvidia only.

use std::ffi::c_void;
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::{core, costs_words, cuda, foot_launch, launch, near_vias, search_words, Batch, Core, Driver, Function};

const INF_BITS: i64 = 0x7f80_0000;
const JOB: usize = 28;
const KIND: usize = 10;
const ROW: usize = 9; // of the answer
const CHUNK: i64 = 1 << 20; // cells of footprints in one piece of memory
const POST: usize = 4096; // the most sizes of footprints that come back without a wait
const OUT: usize = 8 << 20; // bytes for each half of the outbox
static POSTS: OnceLock<Result<Mutex<Post>, String>> = OnceLock::new();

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

/// Memory for footprints in pieces that Python owns (`alloc`).
struct Arena { at: u64, left: i64 }

/// The part `k` of the room for words that go to the card, or more memory where it is too small. 0 costs, 1 search, 2 footprints, 3 tables.
fn desk(b: &Board, alloc: &Bound<'_, PyAny>, k: i64, words: usize) -> PyResult<u64> {
    let part = b.desk_words / 4 & !1;
    if words as i64 <= part { Ok(b.desk + 4 * (k * part) as u64) } else { alloc.call1(((words as i64 + 1) / 2,))?.extract() }
}

/// Page-locked memory of the calls: for the sizes that come back, and for the words that go to the card.
struct Post { mail: cuda::Mail, out: std::cell::RefCell<cuda::Outbox> }

fn send<T>(c: &Core, post: &Post, to: u64, words: &[T], stream: u64) -> PyResult<()> {
    let n = std::mem::size_of_val(words);
    if n == 0 { Ok(()) } else { c.driver.write(to, post.out.borrow_mut().keep(words.as_ptr() as *const u8, n) as u64, n, stream).map_err(err) }
}

/// Lists of cells of one net in one of the two maps: their table on the card, how many lists, how many cells.
type Lists = (u64, i32, i64);

/// Adds `by` for each cell of the lists, once for each cell. fresh: lists whose length only the card knows (cells, length, room).
fn count(c: &Core, f: &Batch, lists: Lists, fresh: &[(u64, u64, i64)], occ: u64, bits: u64, by: f32, stream: u64) -> PyResult<()> {
    let ((mut t, mut n, cells), mut occ, mut bits, mut by) = (lists, occ, bits, by);
    foot_launch(c, f.lists_count, cells, stream, args!(t, n, occ, bits, by))?;
    for &(mut a, mut m, mut cap) in fresh {
        foot_launch(c, f.list_count, cap, stream, args!(a, m, cap, occ, bits, by))?;
    }
    foot_launch(c, f.lists_clear, cells, stream, args!(t, n, bits))?;
    for &(mut a, mut m, mut cap) in fresh {
        foot_launch(c, f.wipe, cap, stream, args!(a, m, cap, bits))?;
    }
    Ok(())
}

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

/// Everything about the call that does not change.
struct Call { b: Board, nets: Vec<Net>, kinds: Vec<Kind>, holes: Vec<(usize, usize)>, reach: Vec<i32>, cells: Vec<Cell>, is_partner: Vec<bool>, plane: i64 }

/// A batch that can go to the card: the words for the costs and for the search.
struct Ready {
    n: usize, hb: i64, wb: i64, batch: Vec<usize>, near: Vec<Vec<Cell>>, known: Vec<bool>, live: Vec<(usize, usize)>,
    host: Vec<i32>, lists: Vec<(i64, i64, i64, i64)>, feet: [(i64, i32, i64); 2], zones: i64, pairs: Vec<(i32, i32, i64, i64, i64, i64, u64)>,
    send: Vec<i64>, t: usize, n_src: i64, n_old: i64,
}

/// A batch whose new footprints are in the counts, but not yet in a place of their own: the host does not know how many cells they have.
struct Open {
    batch: Vec<usize>, state: Vec<i64>, paths: Vec<Vec<Cell>>, near: Vec<Vec<Cell>>,
    group: Vec<(usize, i64, [i32; 4], u64)>, // (place in the batch, room, span, where the cells are)
    sizes: u64, posted: bool,
}

fn put(words: &mut Vec<i32>, rows: &[i64]) -> i64 {
    words.resize(words.len().next_multiple_of(2), 0);
    let at = words.len() as i64;
    words.extend(rows.iter().flat_map(|&x| [x as i32, (x >> 32) as i32]));
    at
}

impl Call {
    fn part(&self, (a, n): (usize, usize)) -> &[Cell] { &self.cells[a..a + n] }

    /// The nets that this batch reads or changes.
    fn touches(&self, jobs: &[Job], batch: &[usize]) -> Vec<usize> {
        batch.iter().flat_map(|&x| {
            let p = self.nets[jobs[x].net].partner;
            [Some(jobs[x].net), (p >= 0).then_some(p as usize)]
        }).flatten().collect()
    }

    fn prepare(&self, jobs: &[Job], (hb, wb, batch): (i64, i64, Vec<usize>)) -> Ready {
        let (b, nets, cells, n) = (&self.b, &self.nets, &self.cells, batch.len());
        let (l, hw) = (b.l as i64, hb * wb);
        // the vias of the other connections of the net whose holes reach the window: no via beside them, and they decide if a way exists
        let near: Vec<Vec<Cell>> = batch.iter().map(|&x| {
            let (j, net) = (&jobs[x], &nets[jobs[x].net]);
            let (r, [i0, i1, j0, j1]) = (self.reach[net.hole], j.win);
            (net.jobs.0..net.jobs.1).filter(|&o| o != x).flat_map(|o| jobs[o].vias.iter())
                .filter(|v| v[1] >= i0 - r && v[1] < i1 + r && v[2] >= j0 - r && v[2] < j1 + r).copied().collect()
        }).collect();
        let known: Vec<bool> = batch.iter().zip(&near).map(|(&x, v)| jobs[x].blocked.is_some_and(|k| self.part(k) == v)).collect();
        let live: Vec<(usize, usize)> = (0..n).filter(|&q| !known[q]).map(|q| (q, batch[q])).collect();
        let mut r = Ready { n, hb, wb, batch, near, known, live, host: vec![], lists: vec![], feet: [(0, 0, 0); 2], zones: 0, pairs: vec![], send: vec![],
                            t: 1, n_src: 0, n_old: 0 };
        if r.live.is_empty() {
            return r;
        }
        let (live, near, host) = (&r.live, &r.near, &mut r.host);
        for &(_, x) in live {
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
        r.pairs = pairs.into_iter().map(|(q, d, there, k)| {
            let at = host.len() as i64;
            host.extend(there.iter().flatten());
            let off = host.len() as i64;
            host.extend(cells[k.gap.0..k.gap.0 + k.gap.1].iter().flat_map(|o| [o[1], o[2]]));
            (q as i32, d, at, there.len() as i64, off, k.gap.1 as i64, k.free)
        }).collect();
        if live.iter().any(|&(_, x)| nets[jobs[x].net].must > 0) {
            let zones: Vec<i64> = live.iter().map(|&(_, x)| nets[jobs[x].net].zone).collect();
            r.zones = put(host, &zones);
        }
        for (h, &(a, m)) in self.holes.iter().enumerate() {
            let first = host.len() as i64;
            for (q, &(p, x)) in live.iter().enumerate().filter(|(_, (_, x))| nets[jobs[*x].net].hole == h) {
                host.extend(near[p].iter().flat_map(|v| [q as i32, v[1] - jobs[x].win[0], v[2] - jobs[x].win[2]]));
            }
            let have = (host.len() as i64 - first) / 3;
            if have > 0 {
                r.lists.push((first, have, host.len() as i64, m as i64));
                host.extend(cells[a..a + m].iter().flat_map(|o| [o[1], o[2]]));
            }
        }
        let own: Vec<(i64, Foot)> = live.iter().enumerate().flat_map(|(q, &(_, x))| {
            let ((a, z), [i0, i1, j0, j1]) = (nets[jobs[x].net].jobs, jobs[x].win);
            jobs[a..z].iter().filter_map(|o| o.foot).filter(move |f| meet(&f.span, &[i0, i1 - 1, j0, j1 - 1]))
                .map(move |f| (q as i64, f))
        }).collect();
        for (k, (rows, cells)) in [table(own.iter().map(|(q, f)| (f.t, f.nt, *q))), table(own.iter().map(|(q, f)| (f.v, f.nv, *q)))].into_iter().enumerate() {
            r.feet[k] = (put(host, &rows), rows.len() as i32 / 3, cells);
        }
        // the search
        let t = live.iter().map(|&(_, x)| jobs[x].dst.1).max().unwrap_or(1);
        let index = |x: usize, v: &Cell| v[0] as i64 * hw + (v[1] - jobs[x].win[0]) as i64 * wb + (v[2] - jobs[x].win[2]) as i64;
        let mut send: Vec<i64> = Vec::new();
        let bn = live.len();
        for &(_, x) in live {
            let d = self.part(jobs[x].dst);
            send.extend((0..t).map(|e| index(x, d.get(e).unwrap_or(&d[0]))));
        }
        send.extend(std::iter::repeat_n(INF_BITS << 32, bn));
        send.resize(send.len() + 3 * bn, 0);
        let lists = |of: fn(&Job) -> (usize, usize), send: &mut Vec<i64>| {
            let was = send.len();
            for (q, &(_, x)) in live.iter().enumerate() {
                send.extend(self.part(of(&jobs[x])).iter().map(|v| index(x, v) + q as i64 * l * hw));
            }
            (send.len() - was) as i64
        };
        let n_src = lists(|j| j.src, &mut send);
        let n_old = lists(|j| j.old, &mut send);
        let mut small: Vec<f32> = vec![0.0; 5];
        small.extend(live.iter().map(|&(_, x)| if jobs[x].old.1 > 0 { 0.0 } else { f32::INFINITY }));
        for &(_, x) in live {
            let (d, w) = (self.part(jobs[x].dst), jobs[x].win);
            let span = |k: usize| (d.iter().map(|v| v[k]).min().unwrap(), d.iter().map(|v| v[k]).max().unwrap());
            let ((r0, r1), (c0, c1)) = (span(1), span(2));
            small.extend([(r0 - w[0]) as f32, (r1 - w[0]) as f32, (c0 - w[2]) as f32, (c1 - w[2]) as f32, f32::INFINITY, jobs[x].via_end as i32 as f32]);
        }
        small.resize(small.len().next_multiple_of(2), 0.0);
        send.extend(small.chunks_exact(2).map(|p| (p[0].to_bits() as u64 | (p[1].to_bits() as u64) << 32) as i64));
        (r.send, r.t, r.n_src, r.n_old) = (send, t, n_src, n_old);
        r
    }
}

/// The rows and cells of the answer.
#[derive(Default)]
struct Answer { rows: Vec<i64>, cells: Vec<Cell> }

/// Gives the new footprints of a batch a place of their own, and adds the batch to the answer.
#[allow(clippy::too_many_arguments)]
fn settle(c: &Core, f: &Batch, call: &Call, post: &Post, alloc: &Bound<'_, PyAny>, arena: &mut Arena, jobs: &mut [Job], o: Open,
          answer: &mut Answer) -> PyResult<()> {
    let (b, m) = (&call.b, 2 * o.group.len());
    let sizes = if o.posted {
        post.mail.wait(0, m).map_err(err)?
    } else {
        let mut host = vec![0i32; m];
        if m > 0 {
            c.driver.read(host.as_mut_ptr() as *mut c_void, o.sizes, 4 * m, b.stream).map_err(err)?;
        }
        host
    };
    let total: i64 = sizes.iter().map(|&x| x as i64).sum();
    if total > 0 {
        let mut to = arena.take(alloc, total)?;
        let mut lists = Vec::new();
        for (&(p, cap, span, from), n) in o.group.iter().zip(sizes.chunks(2)) {
            let (nt, nv) = (n[0] as i64, n[1] as i64);
            if nt.max(nv) > cap {
                return Err(err(format!("route_batches: a footprint of {nt} and {nv} cells, room for {cap}")));
            }
            let v = to + 8 * nt as u64;
            jobs[o.batch[p]].foot = Some(Foot { t: to, nt, v, nv, span });
            lists.extend([(from, nt, 0), (from + 8 * cap as u64, nv, 0)]);
            to = v + 8 * nv as u64;
        }
        let (rows, cells) = table(lists.into_iter());
        let (mut t, mut n, mut out) = (desk(b, alloc, 3, 2 * rows.len())?, rows.len() as i32 / 3, to - 8 * total as u64);
        send(c, post, t, &rows, b.stream)?;
        foot_launch(c, f.lists_copy, cells, b.stream, args!(t, n, out))?;
    }
    for (p, &x) in o.batch.iter().enumerate() {
        let (j, path) = (&jobs[x], &o.paths[p]);
        let t = j.foot.unwrap_or(Foot { t: 0, nt: 0, v: 0, nv: 0, span: [0; 4] });
        let why: &[Cell] = if o.state[p] == 3 { &o.near[p] } else { &[] };
        answer.rows.extend([x as i64, o.state[p], path.len() as i64, j.vias.len() as i64, t.t as i64, t.nt, t.v as i64, t.nv, why.len() as i64]);
        answer.cells.extend(path.iter().chain(&j.vias).chain(why));
    }
    Ok(())
}

/// jobs (n, JOB) int64: net, window, start and length in `cells` of src, dst and the path of now (0: none that limits the search), via_end,
/// footprint (address and length for tracks, for vias; -1: no path), blocked (start, length; -1: none), vias (start, length), kind, via cells,
/// address of the via map, span of the footprint (4), whole path (start, length; only of a net with a partner). The connections of a net are side by side, in the order of the router.
/// nets (n, NET) int64: id, class, seek, grow, table of holes, first job, how many, then as in Net. A net and its partner are both there. kinds (n, KIND). holes: (start, length) in `cells` for each table.
/// batches: Hb, Wb, how many jobs, the jobs, for each. going(): false ends the work before the next batch (not asked for the first one).
/// Returns the batches done, a row (job, state, path cells, vias, address and length of the footprint for tracks and for vias, near vias) for each job
/// of them, the cells of these lists, and (passes, cells searched, searches, seconds for costs, search, footprints).
/// state: 0 known to have no way, 1 a path, 2 none, 3 none and no way exists.
#[pyfunction]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn route_batches(py: Python<'_>, b: Board, jobs: &[u8], nets: &[u8], kinds: &[u8], holes: Vec<(usize, usize)>, cells: &[u8], batches: &[u8],
                     ask_first: bool, going: Bound<'_, PyAny>, alloc: Bound<'_, PyAny>)
                     -> PyResult<(usize, Py<PyBytes>, Py<PyBytes>, (i64, i64, i64, f64, f64, f64))> {
    let c = core()?;
    let Driver::Cuda(driver) = &c.driver else { return Err(err("no batch calls on this card")) };
    let (f, marks) = c.batch.zip(c.foot).ok_or_else(|| err("no batch calls on this card"))?;
    let mark: Function = marks[if b.i16 { 0 } else { 1 }];
    let post = POSTS.get_or_init(|| Ok(Mutex::new(Post { mail: driver.mail(POST)?, out: driver.outbox(OUT)?.into() }))).as_ref().map_err(|e| err(e.clone()))?;
    let post = post.lock().unwrap_or_else(|e| e.into_inner());
    let mut waited = false; // since the last turn of the outbox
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
    let via_bits = b.bits + 4 * ((l * plane + 31) / 32) as u64;
    let call = Call { b, nets, kinds, holes, reach, cells, is_partner, plane };
    let (b, nets) = (&call.b, &call.nets);
    let words = i64s(batches);
    let mut todo: Vec<(i64, i64, Vec<usize>)> = Vec::new();
    let mut at = 0;
    while at < words.len() {
        let n = words[at + 2] as usize;
        todo.push((words[at], words[at + 1], words[at + 3..at + 3 + n].iter().map(|&x| x as usize).collect()));
        at += 3 + n;
    }
    let (mut answer, mut arena) = (Answer::default(), Arena { at: 0, left: 0 });
    let (mut passes, mut searched, mut searches, mut spent) = (0i64, 0i64, 0i64, [0.0f64; 3]);
    let (mut next, mut open): (Option<Ready>, Option<Open>) = (None, None);
    let mut done = 0;
    while done < todo.len() {
        if (done > 0 || ask_first) && !going.call0()?.is_truthy()? {
            break;
        }
        py.check_signals()?;
        let t0 = Instant::now();
        let r = match next.take() {
            Some(r) => r,
            None => {
                if let Some(o) = open.take() {
                    settle(c, &f, &call, &post, &alloc, &mut arena, &mut jobs, o, &mut answer)?;
                }
                call.prepare(&jobs, todo[done].clone())
            }
        };
        done += 1;
        let (hb, wb) = (r.hb, r.wb);
        if std::mem::take(&mut waited) {
            post.out.borrow_mut().turn();
        }
        // each net that can change, and where: the new paths stay in their windows. A footprint of the net that no change comes near would only
        // be taken out of the counts and put back
        let mut moved: Vec<(usize, [i32; 4])> = Vec::new();
        for &x in &r.batch {
            let (j, reach) = (&jobs[x], call.kinds[jobs[x].kind].reach);
            moved.push((j.net, [j.win[0] - reach, j.win[1] + reach, j.win[2] - reach, j.win[3] + reach]));
        }
        let mut changed: Vec<usize> = moved.iter().map(|m| m.0).collect();
        changed.sort_unstable();
        changed.dedup();
        let mut stay: Vec<[Lists; 2]> = Vec::new(); // for each net of `changed`: the footprints of its connections outside this batch
        // while the card searches: the last batch gets its sizes, the counts lose this one's old paths, and the next batch gets ready
        let mut meanwhile = || -> PyResult<()> {
            if let Some(o) = open.take() {
                settle(c, &f, &call, &post, &alloc, &mut arena, &mut jobs, o, &mut answer)?;
            }
            for &x in &r.batch {
                if let Some(f) = jobs[x].foot {
                    moved.push((jobs[x].net, f.span));
                }
            }
            let (mut rows, mut all): (Vec<i64>, Vec<[(usize, i32, i64); 2]>) = (Vec::new(), Vec::new());
            for old in [true, false] {
                for &k in &changed {
                    let feet: Vec<Foot> = (nets[k].jobs.0..nets[k].jobs.1).filter(|x| old || !r.batch.contains(x)).filter_map(|x| jobs[x].foot)
                        .filter(|f| moved.iter().any(|(n, s)| *n == k && meet(s, &f.span))).collect();
                    let mut add = |(t, cells): (Vec<i64>, i64)| {
                        rows.extend(&t);
                        (rows.len() - t.len(), t.len() as i32 / 3, cells)
                    };
                    all.push([add(table(feet.iter().map(|f| (f.t, f.nt, 0)))), add(table(feet.iter().map(|f| (f.v, f.nv, 0))))]);
                }
            }
            let to = desk(b, &alloc, 3, 2 * rows.len())?;
            send(c, &post, to, &rows, b.stream)?;
            let mut all = all.into_iter().map(|two| two.map(|(at, n, cells)| (to + 8 * at as u64, n, cells)));
            for [t, v] in all.by_ref().take(changed.len()) {
                count(c, &f, t, &[], b.occ_t, b.bits, -1.0, b.stream)?;
                count(c, &f, v, &[], b.occ_v, via_bits, -1.0, b.stream)?;
            }
            stay = all.collect();
            if let Some(ahead) = todo.get(done) {
                let mine = call.touches(&jobs, &r.batch);
                if !call.touches(&jobs, &ahead.2).iter().any(|k| mine.contains(k)) {
                    next = Some(call.prepare(&jobs, ahead.clone()));
                }
            }
            Ok(())
        };
        let mut state: Vec<i64> = r.known.iter().map(|&k| if k { 0 } else { 2 }).collect();
        let mut paths: Vec<Vec<Cell>> = vec![vec![]; r.n];
        if r.live.is_empty() {
            meanwhile()?;
        } else {
            let (bn, hw) = (r.live.len() as i64, hb * wb);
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
            let dev = desk(b, &alloc, 0, r.host.len())?;
            let dev_search = desk(b, &alloc, 1, 2 * r.send.len())?;
            send(c, &post, dev, &r.host, b.stream)?; // (both before the costs: nothing stops the card then)
            send(c, &post, dev_search, &r.send, b.stream)?;
            costs_words(0, r.host.len() as i64, dev, bn, 0, vec![], r.feet, r.zones, r.pairs.clone(), near_pair, b.occ_t, b.occ_v,
                        o, ov, b.hist, b.layer_cost, b.owner_t, b.owner_n, b.tht, if r.zones > 0 { zone } else { 0 }, cc, cv, b.l, b.h, b.w, hb as i32,
                        wb as i32, b.pres, b.via_cost, false, b.i16, b.stream)?;
            near_vias(dev, bn, r.lists.clone(), hb as i32, wb as i32, cv, b.stream)?;
            let t1 = Instant::now();
            spent[0] += (t1 - t0).as_secs_f64();
            let limit = 4 * (hb + wb) * l;
            let (took, words) = search_words(0, r.send.len() as i64, dev_search, o, cc, cv, flags, walks, bn, l, hb, wb, r.t as i64,
                                             r.n_src, r.n_old, 2, 8, 4, limit, maxlen, b.tie, b.stream, &mut meanwhile)?;
            waited = true; // (search_words reads the paths)
            let settled = took < limit && !end.is_some_and(|e| Instant::now() > e);
            passes += took;
            searches += 1;
            searched += bn * l * hw;
            let (m, mut from) = (bn as usize, 4 * bn as usize);
            for (q, &(p, x)) in r.live.iter().enumerate() {
                let reached = (words[q] >> 32) < INF_BITS;
                if reached && words[3 * m + q] != 0 {
                    let len = words[2 * m + q] as usize;
                    let w = jobs[x].win;
                    paths[p] = words[from..from + len].iter().rev()
                        .map(|&v| [(v / hw) as i32, (v % hw / wb) as i32 + w[0], (v % hw % wb) as i32 + w[2]]).collect();
                    from += len;
                    state[p] = 1;
                } else if settled && !reached {
                    state[p] = 3;
                }
            }
            spent[1] += t1.elapsed().as_secs_f64();
        }
        // the footprints of the new paths go into the counts
        let t2 = Instant::now();
        let (mut group, mut host, mut starts): (Vec<(usize, i64, [i32; 4], u64)>, Vec<i32>, Vec<(i64, i64)>) = (vec![], vec![], vec![]);
        let mut room = 0;
        for (p, &x) in r.batch.iter().enumerate() {
            let (j, f) = (&mut jobs[x], &paths[p]);
            let (net, k) = (&nets[j.net], &call.kinds[j.kind]);
            j.foot = None;
            j.vias = f.windows(2).filter(|s| s[0][0] != s[1][0]).map(|s| s[1]).chain(f.last().copied().filter(|_| j.via_end))
                .filter(|v| tht[v[1] as usize * b.w as usize + v[2] as usize] != net.id).collect();
            if call.is_partner[j.net] {
                j.path = f.clone();
            }
            if f.is_empty() {
                continue;
            }
            let mut span = [i32::MAX, i32::MIN, i32::MAX, i32::MIN];
            for c in f {
                span = [span[0].min(c[1]), span[1].max(c[1]), span[2].min(c[2]), span[3].max(c[2])];
            }
            let span = [span[0] - k.reach, span[1] + k.reach, span[2] - k.reach, span[3] + k.reach];
            let (a, z) = (f.len() as i64, j.vias.len() as i64);
            let cap = (l * (span[1] - span[0] + 1) as i64 * (span[3] - span[2] + 1) as i64)
                .min((a * k.n[..3].iter().max().unwrap() + z * l * k.n[5]).max(a * k.n[3].max(k.n[4]) + z * k.n[6]));
            starts.push((host.len() as i64, a + z));
            host.extend(f.iter().flat_map(|v| {
                // a required width: wide everywhere but in the zone
                let at = v[1] as usize * b.w as usize + v[2] as usize;
                // SAFETY: Python keeps the bits of H x W cells for the time of the call
                let wide = net.must > 0 && unsafe { *(net.zone_bits as *const u8).add(at >> 3) } >> (7 - (at & 7)) & 1 == 0;
                [v[0], v[1], v[2], wide as i32]
            }));
            host.extend(j.vias.iter().flat_map(|v| [v[0], v[1], v[2], 2]));
            group.push((p, cap, span, 8 * room as u64));
            room += 2 * cap;
        }
        let to: u64 = if room <= b.feet_cells { b.feet } else { alloc.call1((room,))?.extract()? };
        group.iter_mut().for_each(|g| g.3 += to);
        let rows = host.len();
        host.resize(rows + 2 * group.len(), 0);
        let dev = desk(b, &alloc, 2, host.len())?;
        send(c, &post, dev, &host, b.stream)?;
        let sizes = dev + 4 * rows as u64;
        for (i, (&(p, mut cap, _, mut out), &(at, n))) in group.iter().zip(&starts).enumerate() {
            let (net, k) = (&nets[jobs[r.batch[p]].net], &call.kinds[jobs[r.batch[p]].kind]);
            let (mut rows, mut head, mut owner) = (dev + 4 * at as u64, k.head, b.owner_t + (net.cls as i64 * l * call.plane * if b.i16 { 2 } else { 4 }) as u64);
            let (mut ct, mut bits, mut id, mut l_, mut h_, mut w_) = (sizes + 8 * i as u64, b.bits, net.id, b.l, b.h, b.w);
            launch(c, mark, (((k.longest + 255) / 256) as u32, n as u32), 256, b.stream, args!(rows, head, owner, out, ct, bits, id, l_, h_, w_, cap))?;
            for (mut a, mut n, mut bits) in [(out, ct, b.bits), (out + 8 * cap as u64, ct + 4, via_bits)] {
                foot_launch(c, f.wipe, cap, b.stream, args!(a, n, cap, bits))?;
            }
        }
        for (&k, [t, v]) in changed.iter().zip(stay) {
            let mine = || group.iter().enumerate().filter(|(_, g)| jobs[r.batch[g.0]].net == k);
            let ft: Vec<_> = mine().map(|(i, g)| (g.3, sizes + 8 * i as u64, g.1)).collect();
            let fv: Vec<_> = mine().map(|(i, g)| (g.3 + 8 * g.1 as u64, sizes + 8 * i as u64 + 4, g.1)).collect();
            count(c, &f, t, &ft, b.occ_t, b.bits, 1.0, b.stream)?;
            count(c, &f, v, &fv, b.occ_v, via_bits, 1.0, b.stream)?;
        }
        let posted = (1..=POST / 2).contains(&group.len());
        if posted {
            post.mail.post(0, sizes, 2 * group.len(), b.stream).map_err(err)?;
        }
        open = Some(Open { batch: r.batch, state, paths, near: r.near, group, sizes, posted });
        spent[2] += t2.elapsed().as_secs_f64();
    }
    if let Some(o) = open.take() {
        settle(c, &f, &call, &post, &alloc, &mut arena, &mut jobs, o, &mut answer)?;
    }
    // all footprints that stay, one after the other in the order of the rows, in the last piece of memory
    let lists = answer.rows.chunks(ROW).flat_map(|r| [(r[4] as u64, r[5], 0), (r[6] as u64, r[7], 0)]);
    let (rows, cells) = table(lists);
    if cells > 0 {
        let (mut t, mut n, mut to): (u64, i32, u64) = (desk(b, &alloc, 3, 2 * rows.len())?, rows.len() as i32 / 3, alloc.call1((cells,))?.extract()?);
        send(c, &post, t, &rows, b.stream)?;
        foot_launch(c, f.lists_copy, cells, b.stream, args!(t, n, to))?;
    }
    let rows: Vec<u8> = answer.rows.iter().flat_map(|x| x.to_le_bytes()).collect();
    let out: Vec<u8> = answer.cells.iter().flatten().flat_map(|x| x.to_le_bytes()).collect();
    Ok((done, PyBytes::new(py, &rows).unbind(), PyBytes::new(py, &out).unbind(), (passes, searched, searches, spent[0], spent[1], spent[2])))
}
