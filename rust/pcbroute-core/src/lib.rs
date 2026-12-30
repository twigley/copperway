//! pcbroute's compiled core: the grid router's search kernels (kernels.cu, compiled for the GPU present by NVRTC on
//! Nvidia, by hipRTC on AMD) launched from Rust on PyTorch's own stream and memory. Tensors cross as raw device
//! pointers (no copies); the stream is PyTorch's current one, so ordering with torch ops is kept.
//! The driver calls are in cuda.rs and hip.rs. CUDA starts at the first use; AMD needs a call of init_hip first.

mod cuda;
mod hip;

use std::ffi::c_void;
use std::sync::{Mutex, OnceLock};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

const SRC: &str = include_str!("kernels.cu");
const SCAN_BLOCK: u32 = 128; // lanes per block, as sweep.BLOCK
const VIA_BLOCK: u32 = 1024;
const TRACE_BLOCK: u32 = 64;

type Function = *mut c_void; // CUfunction or hipFunction_t

enum Driver {
    Cuda(cuda::Cuda),
    Hip(hip::Hip),
}

impl Driver {
    fn function(&self, name: &str) -> Result<Function, String> {
        match self {
            Driver::Cuda(d) => d.function(name),
            Driver::Hip(d) => d.function(name),
        }
    }
    fn launch(&self, f: Function, g: [u32; 3], b: [u32; 3], stream: u64, args: &mut [*mut c_void]) -> Result<(), String> {
        match self {
            Driver::Cuda(d) => d.launch(f, g, b, stream, args),
            Driver::Hip(d) => d.launch(f, g, b, stream, args),
        }
    }
    fn read(&self, dst: *mut c_void, src: u64, n: usize, stream: u64) -> Result<(), String> {
        match self {
            Driver::Cuda(d) => d.read(dst, src, n, stream),
            Driver::Hip(d) => d.read(dst, src, n, stream),
        }
    }
    fn write(&self, dst: u64, src: u64, n: usize, stream: u64) -> Result<(), String> {
        match self {
            Driver::Cuda(d) => d.write(dst, src as *const c_void, n, stream),
            Driver::Hip(_) => Err("no batch calls on this card".into()),
        }
    }
    fn copy(&self, dst: u64, src: u64, n: usize, stream: u64) -> Result<(), String> {
        match self {
            Driver::Cuda(d) => d.copy(dst, src, n, stream),
            Driver::Hip(_) => Err("no batch calls on this card".into()),
        }
    }
    fn zero(&self, dst: u64, n: usize, stream: u64) -> Result<(), String> {
        match self {
            Driver::Cuda(d) => d.zero(dst, n, stream),
            Driver::Hip(_) => Err("no batch calls on this card".into()),
        }
    }
}

struct Core {
    driver: Driver,
    scans: [Function; 6], // (dy, dx): (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)
    via: Function,
    trace: Function,
    transpose: Function,
    targets: Function,
    round_begin: Function,
    round_end: Function,
    own_mark: Function,
    others: Function,
    costs: [Function; 2], // owner maps int16, int32
    foot: Option<[Function; 4]>, // foot_mark (owner maps int16, int32), foot_count, foot_clear: Nvidia only
    tiles: Option<[Function; 3]>, // tile_relax, tile_via, tile_best: Nvidia only
    batch: Option<Batch>, // Nvidia only
    arch: String,
}

/// The kernels of costs_batch, search_tiles and foot_marks.
#[derive(Clone, Copy)]
struct Batch {
    counts: Function,
    own_out: Function,
    pair_grow: Function,
    pair_near: Function,
    no_via: Function,
    near_via: Function,
    start: Function,
    source: Function,
    pick: Function,
    ends: Function,
    wipe: Function,
    bound: Function,
    slack: Function,
    pack: Function,
    lists_count: Function,
    lists_clear: Function,
    lists_out: Function,
    zone_out: Function,
    lists_copy: Function,
    list_count: Function,
    walk: Function,
    lists_hit: Function,
    list_set: Function,
}
// The handles are plain driver handles, valid from any thread: each launch sets the context (CUDA) or device (HIP) there.
unsafe impl Send for Core {}
unsafe impl Sync for Core {}

static CORE: OnceLock<Result<Core, String>> = OnceLock::new();
static MAIL: OnceLock<Result<Mutex<cuda::Mail>, String>> = OnceLock::new();

/// What the host does while the card searches.
type Meanwhile<'a> = &'a mut dyn FnMut() -> PyResult<()>;

fn build(driver: Driver, arch: String) -> Result<Core, String> {
    let func = |name: &str| driver.function(name);
    let scans = [func("scan_p0")?, func("scan_m0")?, func("scan_pp")?, func("scan_pm")?, func("scan_mp")?, func("scan_mm")?];
    let foot = match &driver {
        Driver::Cuda(_) => Some([func("foot_mark_i16")?, func("foot_mark_i32")?, func("foot_count")?, func("foot_clear")?]),
        Driver::Hip(_) => None,
    };
    let tiles = match &driver {
        Driver::Cuda(_) => Some([func("tile_relax")?, func("tile_via")?, func("tile_best")?]),
        Driver::Hip(_) => None,
    };
    let batch = match &driver {
        Driver::Cuda(_) => Some(Batch { counts: func("window_counts")?, own_out: func("own_out")?,
                                        pair_grow: func("pair_grow")?, pair_near: func("pair_near")?, no_via: func("no_via")?, near_via: func("near_via")?, start: func("tile_start")?,
                                        source: func("tile_source")?, pick: func("tile_pick")?, ends: func("tile_ends")?, wipe: func("foot_wipe")?,
                                        bound: func("tile_bound")?, slack: func("tile_slack")?, pack: func("tile_pack")?,
                                        lists_count: func("lists_count")?, lists_clear: func("lists_clear")?, lists_out: func("lists_out")?,
                                        zone_out: func("zone_out")?, lists_copy: func("lists_copy")?, list_count: func("list_count")?,
                                        walk: func("tile_walk")?, lists_hit: func("lists_hit")?, list_set: func("list_set")? }),
        Driver::Hip(_) => None,
    };
    Ok(Core { foot, tiles, batch, scans, via: func("via")?, trace: func("trace")?, transpose: func("transpose")?,
              targets: func("targets")?, round_begin: func("round_begin")?, round_end: func("round_end")?,
              own_mark: func("own_mark")?, others: func("others")?, costs: [func("costs_i16")?, func("costs_i32")?],
              arch, driver })
}

fn init_cuda() -> Result<Core, String> {
    let (d, arch) = cuda::Cuda::new(SRC)?;
    build(Driver::Cuda(d), arch)
}

fn core() -> PyResult<&'static Core> {
    CORE.get_or_init(init_cuda).as_ref().map_err(|e| PyRuntimeError::new_err(e.clone()))
}

/// Start the core on AMD, before any other call: `arch` is torch's gcnArchName ("gfx942:sramecc+:xnack-"), `device` its
/// GPU number. Returns the architecture, or raises (and then every later call raises the same error).
#[pyfunction]
fn init_hip(arch: String, device: i32) -> PyResult<String> {
    let c = CORE.get_or_init(|| build(Driver::Hip(hip::Hip::new(SRC, &arch, device)?), arch.clone()));
    c.as_ref().map(|c| c.arch.clone()).map_err(|e| PyRuntimeError::new_err(e.clone()))
}

/// Compile the kernels for an AMD architecture and return the code object. Needs hipRTC, but no GPU: for tests.
#[pyfunction]
fn compile_hip(py: Python<'_>, arch: String) -> PyResult<Py<PyBytes>> {
    let code = hip::compile(SRC, &arch).map_err(PyRuntimeError::new_err)?;
    Ok(PyBytes::new(py, &code).unbind())
}

/// Compile the kernels to PTX for an Nvidia architecture ("sm_86"). Needs NVRTC, but no GPU: for tests.
#[pyfunction]
fn compile_cuda(arch: String) -> PyResult<String> {
    cuda::compile(SRC, Box::leak(arch.into_boxed_str())).map_err(PyRuntimeError::new_err)
}

/// FNV-1a over the source files, without carriage returns, computed by the compiler.
#[allow(long_running_const_eval)]
const SOURCE_HASH: u64 = {
    let files = [include_bytes!("lib.rs").as_slice(), include_bytes!("rounds.rs"), include_bytes!("cuda.rs"), include_bytes!("hip.rs"),
                 include_bytes!("hip_prelude.h"), include_bytes!("kernels.cu")];
    let (mut h, mut f) = (0xcbf29ce484222325u64, 0);
    while f < files.len() {
        let mut i = 0;
        while i < files[f].len() {
            if files[f][i] != b'\r' {
                h = (h ^ files[f][i] as u64).wrapping_mul(0x100000001b3);
            }
            i += 1;
        }
        f += 1;
    }
    h
};

/// Identifies the source of this build: scripts/amd_session.py compares it with the files, to refuse an old wheel.
#[pyfunction]
fn source_hash() -> u64 {
    SOURCE_HASH
}

/// Launch f with a 3-d grid and 2-d block (the tiled transpose).
fn launch3(c: &Core, f: Function, grid: (u32, u32, u32), block: (u32, u32), stream: u64, args: &mut [*mut c_void]) -> PyResult<()> {
    c.driver.launch(f, [grid.0, grid.1, grid.2], [block.0, block.1, 1], stream, args).map_err(PyRuntimeError::new_err)
}

/// Launch f on `stream` (a CUstream or hipStream_t handle from torch); args are the kernel's parameters, in order.
fn launch(c: &Core, f: Function, grid: (u32, u32), block: u32, stream: u64, args: &mut [*mut c_void]) -> PyResult<()> {
    c.driver.launch(f, [grid.0, grid.1, 1], [block, 1, 1], stream, args).map_err(PyRuntimeError::new_err)
}

fn scan_fn(c: &Core, dy: i32, dx: i32) -> PyResult<Function> {
    let k = match (dy, dx) {
        (1, 0) => 0,
        (-1, 0) => 1,
        (1, 1) => 2,
        (1, -1) => 3,
        (-1, 1) => 4,
        (-1, -1) => 5,
        _ => return Err(PyRuntimeError::new_err(format!("no scan for ({dy}, {dx})"))),
    };
    Ok(c.scans[k])
}

macro_rules! args {
    ($($v:ident),*) => { &mut [$(&mut $v as *mut _ as *mut c_void),*] };
}

mod rounds; // (after the macro, which it uses)

/// The GPU architecture the kernels were built for (compiles them on first call).
#[pyfunction]
fn arch() -> PyResult<String> {
    Ok(core()?.arch.clone())
}

/// One directional scan (see kernels.cu scan_vertical) over `planes` planes of H x W: D, Wt float32, flag int32.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn scan(d: u64, wt: u64, flag: u64, planes: u32, h: i64, w: i64, nl: i64, dy: i32, dx: i32, stream: u64) -> PyResult<()> {
    let c = core()?;
    let f = scan_fn(c, dy, dx)?;
    let (mut d, mut wt, mut flag, mut h, mut w, mut nl) = (d, wt, flag, h as i32, w as i32, nl as i32);
    let blocks = ((nl + SCAN_BLOCK as i32 - 1) / SCAN_BLOCK as i32) as u32;
    launch(c, f, (planes, blocks), SCAN_BLOCK, stream, args!(d, wt, flag, h, w, nl))
}

/// The via step (see kernels.cu via): D (B, L, HW) float32 in place, CV (B, HW); state: a round state (int32 [5],
/// done = state[3] = 0).
#[pyfunction]
fn via(d: u64, cv: u64, b: u32, hw: i64, l: i32, state: u64, stream: u64) -> PyResult<()> {
    let c = core()?;
    let (mut d, mut cv, mut hw, mut l, mut st) = (d, cv, hw, l, state);
    let blocks = ((hw + VIA_BLOCK as i64 - 1) / VIA_BLOCK as i64) as u32;
    launch(c, c.via, (blocks, b), VIA_BLOCK, stream, args!(d, cv, hw, l, st))
}

/// Backtrace of every job (see kernels.cu trace): out (B, maxlen) int64, n_out (B,) int64.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn trace(d: u64, c_: u64, cv: u64, start: u64, out: u64, n_out: u64, b: i64, hb: i64, wb: i64, maxlen: i64, tie: f32, l: i32,
         stream: u64) -> PyResult<()> {
    let c = core()?;
    let (mut d, mut cc, mut cv, mut start, mut out, mut n_out, mut bb, mut hb, mut wb, mut maxlen, mut tie, mut l) =
        (d, c_, cv, start, out, n_out, b, hb, wb, maxlen, tie, l);
    let blocks = (b as u32).div_ceil(TRACE_BLOCK);
    launch(c, c.trace, (blocks, 1), TRACE_BLOCK, stream, args!(d, cc, cv, start, out, n_out, bb, hb, wb, maxlen, tie, l))
}

fn transpose_planes(c: &Core, src: u64, dst: u64, planes: u32, h: i64, w: i64, state: u64, stream: u64) -> PyResult<()> {
    let (mut src, mut dst, mut h, mut w, mut st) = (src, dst, h as i32, w as i32, state);
    let grid = (((w + 31) / 32) as u32, ((h + 31) / 32) as u32, planes);
    launch3(c, c.transpose, grid, (32, 8), stream, args!(src, dst, h, w, st))
}

/// grid.relax's scan loop with no Python per round, stopping by the same rule (kernels.cu round_end): a round is the
/// via step (L > 1), the 8 directional scans (+-x on transposed copies), then the target check. Rounds are queued
/// in growing chunks and the host reads the state once per chunk; rounds after the stop do nothing.
/// D (B, L, H, W) float32 in place; C its entering costs; ct, dt scratch of the same size; cv (B, H, W);
/// tgt (B, T) int64 flat cells per job (T = 0: none); prev (B,) float32 set to nan; state (5,) int32 zeros.
/// Returns the rounds used.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn relax(d: u64, c_: u64, ct: u64, dt: u64, cv: u64, tgt: u64, prev: u64, state: u64, b: i64, l: i64, h: i64, w: i64, t: i64,
         max_iter: i64, stream: u64) -> PyResult<i64> {
    let c = core()?;
    let planes = (b * l) as u32;
    transpose_planes(c, c_, ct, planes, h, w, state, stream)?; // the +-x scans walk the transposed costs
    let (blocks_v, blocks_h) = (((w + 127) / 128) as u32, ((h + 127) / 128) as u32);
    let one_round = || -> PyResult<()> {
        let mut st = state;
        launch(c, c.round_begin, (1, 1), 1, stream, args!(st))?;
        if l > 1 {
            let (mut d_, mut cv_, mut hw, mut l_, mut st) = (d, cv, h * w, l as i32, state);
            launch(c, c.via, (((h * w + VIA_BLOCK as i64 - 1) / VIA_BLOCK as i64) as u32, b as u32), VIA_BLOCK, stream,
                   args!(d_, cv_, hw, l_, st))?;
        }
        transpose_planes(c, d, dt, planes, h, w, state, stream)?;
        for dx in [1i32, -1] {  // (0, dx) in D is (dx, 0) in the transposed copy: H and W swap
            let (mut dt_, mut ct_, mut fl, mut hh, mut ww, mut nl) = (dt, ct, state, w as i32, h as i32, h as i32);
            launch(c, scan_fn(c, dx, 0)?, (planes, blocks_h), SCAN_BLOCK, stream, args!(dt_, ct_, fl, hh, ww, nl))?;
        }
        transpose_planes(c, dt, d, planes, w, h, state, stream)?;
        for (dy, dx) in [(1i32, 0i32), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)] {
            let nl = if dx != 0 { w + h - 1 } else { w };
            let blocks = if dx != 0 { ((nl + 127) / 128) as u32 } else { blocks_v };
            let (mut d_, mut c2, mut fl, mut hh, mut ww, mut nl_) = (d, c_, state, h as i32, w as i32, nl as i32);
            launch(c, scan_fn(c, dy, dx)?, (planes, blocks), SCAN_BLOCK, stream, args!(d_, c2, fl, hh, ww, nl_))?;
        }
        if t > 0 {
            let (mut d_, mut tg, mut pv, mut fl, mut bb, mut tt, mut plane) = (d, tgt, prev, state, b, t, l * h * w);
            launch(c, c.targets, (((b + 127) / 128) as u32, 1), 128, stream, args!(d_, tg, pv, fl, bb, tt, plane))?;
        }
        let (mut st, mut use_tgt, mut mi) = (state, (t > 0) as i32, max_iter);
        launch(c, c.round_end, (1, 1), 1, stream, args!(st, use_tgt, mi))
    };
    let mut host = [0i32; 5];
    let (mut queued, mut chunk) = (0i64, 4i64);
    while queued < max_iter {
        for _ in 0..chunk.min(max_iter - queued) {
            one_round()?;
        }
        queued += chunk.min(max_iter - queued);
        c.driver.read(host.as_mut_ptr() as *mut c_void, state, 20, stream).map_err(PyRuntimeError::new_err)?;
        if host[3] != 0 {
            break;
        }
        chunk = (chunk * 2).min(32);
    }
    Ok(host[4] as i64)
}

/// The search in tiles (kernels.cu tile_relax): D to the fixed point, except where no better path can go. Nvidia only.
/// D (B, L, H, W) float32 in place, C, CV (B, H, W); bx (B, 6) float32 (kernels.cu); best (B,) float32 inf; act (2 x tiles,) and
/// col (B x tile rows x tile columns,) uint8 zeros; tgt (B, T) int64 flat cells
/// per job; state (5,) int32 zeros. The host reads the state after `first` passes, then after each `more`, while the next ones are in the
/// queue already (a pass after the end does nothing). Returns the passes used.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn relax_tiles(d: u64, c_: u64, cv: u64, bx: u64, best: u64, act: u64, col: u64, tgt: u64, state: u64, b: i64, l: i64,
               h: i64, w: i64, t: i64, most: i32, first: i64, more: i64, max_iter: i64, stream: u64) -> PyResult<i64> {
    relax_words(d, c_, cv, bx, best, act, col, tgt, state, b, l, h, w, t, most, first, more, max_iter, stream, &mut || Ok(()))
}

/// relax_tiles; meanwhile: called once, when the first passes are in the queue.
#[allow(clippy::too_many_arguments)]
fn relax_words(d: u64, c_: u64, cv: u64, bx: u64, best: u64, act: u64, col: u64, tgt: u64, state: u64, b: i64, l: i64, h: i64, w: i64, t: i64,
               most: i32, first: i64, more: i64, max_iter: i64, stream: u64, meanwhile: Meanwhile<'_>) -> PyResult<i64> {
    let c = core()?;
    let f = c.tiles.ok_or_else(|| PyRuntimeError::new_err("no tiles on this card"))?;
    let columns = b * ((h + 31) / 32) * ((w + 31) / 32);
    let (tiles, n) = (columns * l, b * t);
    let Driver::Cuda(driver) = &c.driver else { return Err(PyRuntimeError::new_err("no tiles on this card")) };
    let mail = MAIL.get_or_init(|| driver.mail(16).map(Mutex::new)).as_ref().map_err(|e| PyRuntimeError::new_err(e.clone()))?;
    let mail = mail.lock().unwrap_or_else(|e| e.into_inner());
    let mut host = vec![0i32; 5];
    let (mut it, mut chunk) = (0i64, first);
    let (mut sent, mut seen) = (0usize, 0usize);
    while it < max_iter || seen < sent {
        if it >= max_iter || sent - seen == 2 {
            if seen == 0 {
                meanwhile()?;
            }
            host = mail.wait(seen % 2, 5).map_err(PyRuntimeError::new_err)?;
            seen += 1;
            if host[3] != 0 {
                break;
            }
            continue;
        }
        for _ in 0..chunk.min(max_iter - it) {
            let (mut d_, mut cc, mut cvv, mut bx_, mut be, mut ac, mut co, mut st) = (d, c_, cv, bx, best, act, col, state);
            let (mut l_, mut h_, mut w_, mut nt, mut i_, mut k) = (l as i32, h as i32, w as i32, tiles as i32, it as i32, most);
            launch(c, f[0], (tiles as u32, 1), 128, stream, args!(d_, cc, bx_, be, ac, co, st, l_, h_, w_, nt, i_, k))?;
            if l > 1 {
                launch(c, f[1], (columns as u32, 1), 256, stream, args!(d_, cvv, bx_, be, ac, co, st, l_, h_, w_, nt, i_))?;
            }
            let (mut tg, mut n_, mut t_, mut cells, mut hw) = (tgt, n, t, l * h * w, h * w);
            launch(c, f[2], (((n + 255) / 256) as u32, 1), 256, stream, args!(d_, cvv, bx_, tg, be, st, n_, t_, cells, hw))?;
            it += 1;
        }
        mail.post(sent % 2, state, 5, stream).map_err(PyRuntimeError::new_err)?;
        sent += 1;
        chunk = more;
    }
    Ok(host[4] as i64)
}

/// route.Router._costs for a whole batch (kernels.cu own_mark / others / costs): jobs (B, 10) int32 rows (i0, j0, h, w,
/// net, class, extra, d, m, dv); z (B, Hb, Wb) uint8 zone beside narrow pads (read where m > 0); own footprints as flat cells idx_t (L x H x W) / idx_v (H x W) with the job of each in who_t /
/// who_v; mt (B, L, Hb, Wb) / mv (B, Hb, Wb) uint8 zeros and o / ov float32 scratch; c / cv the outputs, filled with inf.
/// owner_t / owner_n (classes, L, H, W), owner_v (classes, H, W), tht (H, W): int16 (i16 = true) or int32.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn costs(jobs: u64, b: i64, idx_t: u64, who_t: u64, n_t: i64, idx_v: u64, who_v: u64, n_v: i64, mt: u64, mv: u64,
         occ_t: u64, occ_v: u64, o: u64, ov: u64, hist: u64, layer_cost: u64, owner_t: u64, owner_n: u64, owner_v: u64,
         tht: u64, z: u64, c_: u64, cv: u64, l: i32, h: i32, w: i32, hb: i32, wb: i32, pres: f32, via_cost: f32, hard: bool,
         i16: bool, stream: u64) -> PyResult<()> {
    let c = core()?;
    for (idx, who, n, m, layered) in [(idx_t, who_t, n_t, mt, 1i32), (idx_v, who_v, n_v, mv, 0i32)] {
        if n > 0 {
            let (mut idx, mut who, mut n_, mut jb, mut m, mut lay, mut l_, mut h_, mut w_, mut hb_, mut wb_) =
                (idx, who, n, jobs, m, layered, l, h, w, hb, wb);
            launch(c, c.own_mark, (((n + 255) / 256) as u32, 1), 256, stream,
                   args!(idx, who, n_, jb, m, lay, l_, h_, w_, hb_, wb_))?;
        }
    }
    let cells = ((hb as i64 * wb as i64 + 255) / 256) as u32;
    let (mut ot, mut ovv, mut mt_, mut mv_, mut jb, mut o_, mut ov_, mut bb, mut l_, mut h_, mut w_, mut hb_, mut wb_) =
        (occ_t, occ_v, mt, mv, jobs, o, ov, b as i32, l, h, w, hb, wb);
    launch(c, c.others, (cells, b as u32), 256, stream, args!(ot, ovv, mt_, mv_, jb, o_, ov_, bb, l_, h_, w_, hb_, wb_))?;
    let (mut jb, mut o_, mut ov_, mut hi, mut lc, mut otn, mut onn, mut ovw, mut th, mut cc, mut cvv) =
        (jobs, o, ov, hist, layer_cost, owner_t, owner_n, owner_v, tht, c_, cv);
    let mut zz = z;
    let (mut l_, mut h_, mut w_, mut hb_, mut wb_, mut pr, mut vc, mut hd) = (l, h, w, hb, wb, pres, via_cost, hard as i32);
    let mut maps = 0u64; // all jobs use owner_v
    launch(c, c.costs[if i16 { 0 } else { 1 }], (cells, b as u32), 256, stream,
           args!(jb, o_, ov_, hi, lc, otn, onn, ovw, th, zz, cc, cvv, l_, h_, w_, hb_, wb_, pr, vc, hd, maps))
}

/// `costs` with the host work of a batch in one call; it writes every cell of c and cv. host: `words` int32 words, copied to dev: the address of
/// the owner_v map of each job (B,) int64, the rows of jobs (B, 10), the n_no cells of cv where no via may be, then the tables of `pairs`.
/// own: (job, cells of tracks, how many, cells of vias, how many) of the footprint of each job's net. pairs: (job, its d, word where the cells of
/// the other half start, how many, word where the offsets start, how many, address of `free`) for each job whose pair has a gap (kernels.cu
/// pair_near); the row of such a job has d = 0. o, ov: scratch as in costs; p: the same size as o where there are pairs. Nvidia only.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn costs_batch(host: u64, words: i64, dev: u64, b: i64, n_no: i64, own: Vec<(i32, u64, i64, u64, i64)>,
               pairs: Vec<(i32, i32, i64, i64, i64, i64, u64)>, p: u64, occ_t: u64, occ_v: u64, o: u64, ov: u64,
               hist: u64, layer_cost: u64, owner_t: u64, owner_n: u64, tht: u64, z: u64, c_: u64, cv: u64, l: i32, h: i32,
               w: i32, hb: i32, wb: i32, pres: f32, via_cost: f32, hard: bool, i16: bool, stream: u64) -> PyResult<()> {
    costs_words(host, words, dev, b, n_no, own, [(0, 0, 0); 2], 0, pairs, p, occ_t, occ_v, o, ov, hist, layer_cost, owner_t, owner_n, tht, z, c_, cv,
                l, h, w, hb, wb, pres, via_cost, hard, i16, stream)
}

/// costs_batch; lists: the footprints as tables for lists_out (kernels.cu) in the words, for tracks and for vias: (word, how many lists, cells);
/// host 0: the words are on the card already. zones: the word where the addresses of the zones start (kernels.cu zone_out), which then fills z; 0: z is there already.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn costs_words(host: u64, words: i64, dev: u64, b: i64, n_no: i64, own: Vec<(i32, u64, i64, u64, i64)>, lists: [(i64, i32, i64); 2], zones: i64,
               pairs: Vec<(i32, i32, i64, i64, i64, i64, u64)>, p: u64, occ_t: u64, occ_v: u64, o: u64, ov: u64,
               hist: u64, layer_cost: u64, owner_t: u64, owner_n: u64, tht: u64, z: u64, c_: u64, cv: u64, l: i32, h: i32,
               w: i32, hb: i32, wb: i32, pres: f32, via_cost: f32, hard: bool, i16: bool, stream: u64) -> PyResult<()> {
    let c = core()?;
    let f = c.batch.ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    if host != 0 {
        c.driver.write(dev, host, 4 * words as usize, stream).map_err(PyRuntimeError::new_err)?;
    }
    let cells = ((hb as i64 * wb as i64 + 255) / 256) as u32;
    let (mut ot, mut ovv, mut jb, mut o_, mut ov_) = (occ_t, occ_v, dev + 8 * b as u64, o, ov);
    let (mut l_, mut h_, mut w_, mut hb_, mut wb_) = (l, h, w, hb, wb);
    launch(c, f.counts, (cells, b as u32), 256, stream, args!(ot, ovv, jb, o_, ov_, l_, h_, w_, hb_, wb_))?;
    for (job, it, nt, iv, nv) in own {
        for (mut idx, mut n, mut occ, mut out, mut planes) in [(it, nt, occ_t, o, l), (iv, nv, occ_v, ov, 1)] {
            let mut job_ = job;
            foot_launch(c, f.own_out, n, stream, args!(idx, n, jb, occ, out, job_, planes, h_, w_, hb_, wb_))?;
        }
    }
    if zones > 0 {
        let (mut t, mut zz) = (dev + 4 * zones as u64, z);
        launch(c, f.zone_out, (cells, b as u32), 256, stream, args!(jb, t, zz, w_, hb_, wb_))?;
    }
    for ((at, mut n, total), mut occ, mut out, mut planes) in [(lists[0], occ_t, o, l), (lists[1], occ_v, ov, 1)] {
        let mut t = dev + 4 * at as u64;
        foot_launch(c, f.lists_out, total, stream, args!(t, n, jb, occ, out, planes, h_, w_, hb_, wb_))?;
    }
    for (mut job, d, at, n, off, m, mut free) in pairs {
        let (mut p_, mut from, mut to, mut grow) = (p, o, p, d);
        launch(c, f.pair_grow, (cells, l as u32), 256, stream, args!(jb, from, to, job, grow, l_, hb_, wb_))?;
        if d > 0 { // the grown counts, also where the other half is not near
            (from, to, grow) = (p, o, 0);
            launch(c, f.pair_grow, (cells, l as u32), 256, stream, args!(jb, from, to, job, grow, l_, hb_, wb_))?;
        }
        let (mut a, mut of, mut n_, mut m_) = (dev + 4 * at as u64, dev + 4 * off as u64, n, m);
        foot_launch(c, f.pair_near, n * m, stream, args!(jb, a, of, free, p_, o_, n_, m_, job, l_, w_, hb_, wb_))?;
    }
    let (mut hi, mut lc, mut otn, mut onn, mut ovw, mut th, mut zz, mut cc, mut cvv, mut maps) =
        (hist, layer_cost, owner_t, owner_n, 0u64, tht, z, c_, cv, dev);
    let (mut pr, mut vc, mut hd) = (pres, via_cost, hard as i32);
    launch(c, c.costs[if i16 { 0 } else { 1 }], (cells, b as u32), 256, stream,
           args!(jb, o_, ov_, hi, lc, otn, onn, ovw, th, zz, cc, cvv, l_, h_, w_, hb_, wb_, pr, vc, hd, maps))?;
    let (mut at, mut n) = (dev + 48 * b as u64, n_no);
    foot_launch(c, f.no_via, n_no, stream, args!(at, n, cvv))
}

/// Which connections one connection touches. host: `words` int64, copied to dev. tests: (cells of the one, how many, 1 for the map of vias, word where the
/// table of lists starts (kernels.cu lists_hit), how many lists, their cells) with an address, or a word below 2^32, for the cells of the one; the
/// addresses in the tables may be words too. Returns n int32: 1 for each connection of which a list has a cell of the one. bits as in foot_mark.
#[pyfunction]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn touching(host: Vec<i64>, dev: u64, tests: Vec<(u64, i64, i32, i64, i32, i64)>, n: usize, bits: u64, l: i32, h: i32, w: i32, stream: u64)
            -> PyResult<Vec<i32>> {
    let c = core()?;
    let (f, marks) = c.batch.zip(c.foot).ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    let place = |a: u64| if a < 1 << 32 { dev + 8 * a } else { a };
    let mut host = host;
    for t in &tests {
        for k in 0..t.4 as usize {
            let at = t.3 as usize + 3 * k;
            host[at] = place(host[at] as u64) as i64;
        }
    }
    let flags = dev + 8 * host.len() as u64; // (dev has room for n more words)
    c.driver.write(dev, host.as_ptr() as u64, 8 * host.len(), stream).map_err(PyRuntimeError::new_err)?;
    c.driver.zero(flags, 4 * n, stream).map_err(PyRuntimeError::new_err)?;
    let vias = bits + 4 * ((l as i64 * h as i64 * w as i64 + 31) / 32) as u64;
    for (cells, mut m, layer, at, mut k, total) in tests {
        let (mut a, mut b, mut t, mut fl) = (place(cells), if layer == 1 { vias } else { bits }, dev + 8 * at as u64, flags);
        if m == 0 || total == 0 {
            continue;
        }
        foot_launch(c, f.list_set, m, stream, args!(a, m, b))?;
        foot_launch(c, f.lists_hit, total, stream, args!(t, k, b, fl))?;
        foot_launch(c, marks[3], m, stream, args!(a, m, b))?;
    }
    let mut out = vec![0i32; n];
    c.driver.read(out.as_mut_ptr() as *mut c_void, flags, 4 * n, stream).map_err(PyRuntimeError::new_err)?;
    Ok(out)
}

/// The counts in one window without the footprint of one net: o (L, h, w) and ov (h, w) float32, any content. row: 10 int32 on the host (i0, j0, h, w,
/// then anything), copied to dev; idx_t, idx_v: the net's cells for tracks and for vias (a cell may be there twice). Nvidia only.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn others_window(row: u64, dev: u64, occ_t: u64, occ_v: u64, idx_t: u64, n_t: i64, idx_v: u64, n_v: i64, o: u64, ov: u64, l: i32, h: i32, w: i32,
                 hb: i32, wb: i32, stream: u64) -> PyResult<()> {
    let c = core()?;
    let f = c.batch.ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    c.driver.write(dev, row, 40, stream).map_err(PyRuntimeError::new_err)?;
    let (mut ot, mut ovv, mut jb, mut o_, mut ov_, mut l_, mut h_, mut w_, mut hb_, mut wb_) = (occ_t, occ_v, dev, o, ov, l, h, w, hb, wb);
    launch(c, f.counts, (((hb as i64 * wb as i64 + 255) / 256) as u32, 1), 256, stream, args!(ot, ovv, jb, o_, ov_, l_, h_, w_, hb_, wb_))?;
    for (mut idx, mut n, mut occ, mut out, mut planes) in [(idx_t, n_t, occ_t, o, l), (idx_v, n_v, occ_v, ov, 1)] {
        let mut job = 0i32;
        foot_launch(c, f.own_out, n, stream, args!(idx, n, jb, occ, out, job, planes, h_, w_, hb_, wb_))?;
    }
    Ok(())
}

/// After costs_batch, with the words it copied to dev: no via near these other vias of the same net. b as there; lists: (word where the vias
/// start, how many, word where the offsets start, how many) for each size of hole (kernels.cu near_via). Nvidia only.
#[pyfunction]
fn near_vias(dev: u64, b: i64, lists: Vec<(i64, i64, i64, i64)>, hb: i32, wb: i32, cv: u64, stream: u64) -> PyResult<()> {
    let c = core()?;
    let f = c.batch.ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    for (at, n, off, m) in lists {
        let (mut jb, mut a, mut o, mut n_, mut m_, mut h, mut w, mut v) =
            (dev + 8 * b as u64, dev + 4 * at as u64, dev + 4 * off as u64, n, m, hb, wb, cv);
        foot_launch(c, f.near_via, n * m, stream, args!(jb, a, o, n_, m_, h, w, v))?;
    }
    Ok(())
}

/// The search of a batch in one call: relax_tiles, with what comes before it and the walk back after it. Nvidia only. host: `words` 8-byte words,
/// copied to dev: tgt (B, T) int64 (relax_tiles), head (4, B) int64 (kernels.cu tile_ends; its first row holds inf x 2^32), src (n_src,) int64
/// flat cells of the whole batch, old (n_old,) int64 the same for the paths that jobs have now (kernels.cu tile_bound), state (5,) int32 zeros,
/// best (B,) float32: 0 for a job with such a path, else inf, box (B, 6) float32 with inf as the least cost.
/// d (B, L, H, W) and out (B, maxlen) int64: any content, and d has no distances afterwards; flags: B x tile rows x tile columns x (2 L + 1) bytes, any content.
/// Returns the passes, head (4, B) and the cells of each path, one after the other, for the jobs that have one.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn search_tiles(py: Python<'_>, host: u64, words: i64, dev: u64, d: u64, c_: u64, cv: u64, flags: u64, out: u64, b: i64, l: i64, h: i64, w: i64,
                t: i64, n_src: i64, n_old: i64, most: i32, first: i64, more: i64, max_iter: i64, maxlen: i64, tie: f32, stream: u64)
                -> PyResult<(i64, Py<PyBytes>, Py<PyBytes>)> {
    let (passes, words) = search_words(host, words, dev, d, c_, cv, flags, out, b, l, h, w, t, n_src, n_old, most, first, more, max_iter, maxlen, tie, stream, &mut || Ok(()))?;
    let raw: Vec<u8> = words.iter().flat_map(|x| x.to_le_bytes()).collect();
    let (raw, paths) = raw.split_at(32 * b as usize);
    Ok((passes, PyBytes::new(py, raw).unbind(), PyBytes::new(py, paths).unbind()))
}

/// search_tiles: the passes, then the head and the cells of the paths in one list.
#[allow(clippy::too_many_arguments)]
fn search_words(host: u64, words: i64, dev: u64, d: u64, c_: u64, cv: u64, flags: u64, out: u64, b: i64, l: i64, h: i64, w: i64, t: i64, n_src: i64,
                n_old: i64, most: i32, first: i64, more: i64, max_iter: i64, maxlen: i64, tie: f32, stream: u64, meanwhile: Meanwhile<'_>)
                -> PyResult<(i64, Vec<i64>)> {
    let c = core()?;
    let f = c.batch.ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    let columns = b * ((h + 31) / 32) * ((w + 31) / 32);
    let (n, cells) = (b * t, l * h * w);
    let head = dev + 8 * n as u64;
    let src = head + 32 * b as u64;
    let old = src + 8 * n_src as u64;
    let state = old + 8 * n_old as u64;
    let best = state + 20;
    let bx = best + 4 * b as u64;
    if host != 0 { // (0: the words are there already)
        c.driver.write(dev, host, 8 * words as usize, stream).map_err(PyRuntimeError::new_err)?;
    }
    c.driver.zero(flags, (columns * (2 * l + 1)) as usize, stream).map_err(PyRuntimeError::new_err)?;
    let (mut d_, mut cc, mut cvv, mut bx_, mut tg, mut hd, mut o_) = (d, c_, cv, bx, dev, head, out);
    let (mut n_, mut t_, mut cl, mut hw, mut bb, mut ml) = (n, t, cells, h * w, b, maxlen);
    launch(c, f.start, (((cells + 65535) / 65536) as u32, b as u32), 256, stream, args!(cc, d_, bx_, cl))?;
    let (mut s, mut ns) = (src, n_src);
    foot_launch(c, f.source, n_src, stream, args!(s, ns, cc, d_))?;
    if n_old > 0 {
        let (mut a, mut no, mut be, mut w_) = (old, n_old, best, w as i32);
        foot_launch(c, f.bound, n_old, stream, args!(a, no, cc, cvv, bx_, be, cl, hw, w_))?;
        foot_launch(c, f.slack, b, stream, args!(be, bb))?;
    }
    let passes = relax_words(d, c_, cv, bx, best, flags, flags + (2 * l * columns) as u64, dev, state, b, l, h, w, t, most, first, more,
                             max_iter, stream, meanwhile)?;
    foot_launch(c, f.pick, n, stream, args!(d_, cvv, bx_, tg, hd, n_, t_, cl, hw))?;
    let mut last = 0i32;
    foot_launch(c, f.ends, b, stream, args!(d_, o_, hd, bb, cl, ml, last))?;
    let (mut from, mut count, mut hh, mut ww, mut ti, mut l_) = (head + 8 * b as u64, head + 16 * b as u64, h, w, tie, l as i32);
    launch(c, f.walk, (b as u32, 1), 128, stream, args!(d_, cc, cvv, from, o_, count, hh, ww, ml, ti, l_))?;
    last = 1;
    foot_launch(c, f.ends, b, stream, args!(d_, o_, hd, bb, cl, ml, last))?;
    // one wait for the head and the paths, in the room of d, which nobody needs any more. Long paths take a second one
    let (k, room) = (4 * b, b * cells / 2);
    let mut words = vec![0i64; (k + 512 * b).min(room).max(k) as usize];
    let whole = room >= k;
    if whole {
        let (mut pk, mut cap) = (d, room);
        launch(c, f.pack, (b as u32, 1), 256, stream, args!(o_, hd, pk, bb, ml, cap))?;
    }
    c.driver.read(words.as_mut_ptr() as *mut c_void, if whole { d } else { head }, 8 * words.len(), stream).map_err(PyRuntimeError::new_err)?;
    let n = b as usize;
    let lens: Vec<usize> = (0..n).map(|j| if (words[j] >> 32) < 0x7f80_0000 && words[3 * n + j] == 1 { words[2 * n + j] as usize } else { 0 }).collect();
    let (have, all) = (words.len(), 4 * n + lens.iter().sum::<usize>());
    words.resize(all, 0);
    if all > have {
        if whole && all as i64 <= room {
            c.driver.read(words[have..].as_mut_ptr() as *mut c_void, d + 8 * have as u64, 8 * (all - have), stream).map_err(PyRuntimeError::new_err)?;
        } else {
            let mut at = 4 * n;
            for (j, &m) in lens.iter().enumerate().filter(|(_, &m)| m > 0) {
                c.driver.read(words[at..].as_mut_ptr() as *mut c_void, out + (8 * maxlen * j as i64) as u64, 8 * m, stream).map_err(PyRuntimeError::new_err)?;
                at += m;
            }
        }
    }
    Ok((passes, words))
}

fn foot_launch(c: &Core, f: Function, n: i64, stream: u64, args: &mut [*mut c_void]) -> PyResult<()> {
    if n > 0 { launch(c, f, (((n + 255) / 256) as u32, 1), 256, stream, args) } else { Ok(()) }
}

/// The footprint of one connection (kernels.cu foot_mark): rows (n, 4) int32, head int32 with `longest` = its longest list, owner (L, H, W)
/// of the net's class, out (2 x cap,) int64, count (2,) int32 zeros, bits: one bit for each cell, first L x H x W, then H x W, zero
/// before and after. Returns the number of cells for tracks and for vias.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn foot_mark(rows: u64, n: i64, head: u64, longest: i64, owner: u64, i16: bool, out: u64, cap: i64, count: u64, bits: u64, net: i32,
             l: i32, h: i32, w: i32, stream: u64) -> PyResult<(i64, i64)> {
    let c = core()?;
    let f = c.foot.ok_or_else(|| PyRuntimeError::new_err("no footprints on this card"))?;
    let (mut r, mut hd, mut ow, mut o, mut ct, mut b, mut k, mut l_, mut h_, mut w_, mut cp) =
        (rows, head, owner, out, count, bits, net, l, h, w, cap);
    launch(c, f[if i16 { 0 } else { 1 }], (((longest + 255) / 256) as u32, n as u32), 256, stream,
           args!(r, hd, ow, o, ct, b, k, l_, h_, w_, cp))?;
    let mut host = [0i32; 2];
    c.driver.read(host.as_mut_ptr() as *mut c_void, count, 8, stream).map_err(PyRuntimeError::new_err)?;
    let (nt, nv) = (host[0] as i64, host[1] as i64);
    if nt > cap || nv > cap {
        return Err(PyRuntimeError::new_err(format!("foot_mark: {nt} and {nv} cells, room for {cap}")));
    }
    let words = (l as i64 * h as i64 * w as i64 + 31) / 32;
    for (at, m, bt) in [(out, nt, bits), (out + 8 * cap as u64, nv, bits + 4 * words as u64)] {
        let (mut i, mut m_, mut b) = (at, m, bt);
        foot_launch(c, f[3], m, stream, args!(i, m_, b))?;
    }
    Ok((nt, nv))
}

/// foot_mark for many connections, with one copy to the card and one wait. host: `words` int32 words, copied to dev: the rows of all connections,
/// then 2 zeros for each connection, from word `counts`. jobs: (word where its rows start, rows, head, longest, owner, net, out, cap) for
/// each, as in foot_mark. Returns the number of cells for tracks and for vias of each.
#[pyfunction]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn foot_marks(host: u64, words: i64, dev: u64, counts: i64, jobs: Vec<(i64, i64, u64, i64, u64, i32, u64, i64)>, i16: bool, bits: u64, l: i32,
              h: i32, w: i32, stream: u64) -> PyResult<Vec<(i64, i64)>> {
    let c = core()?;
    let (f, g) = c.foot.zip(c.batch).ok_or_else(|| PyRuntimeError::new_err("no batch calls on this card"))?;
    c.driver.write(dev, host, 4 * words as usize, stream).map_err(PyRuntimeError::new_err)?;
    let all = dev + 4 * counts as u64;
    let vias = bits + 4 * ((l as i64 * h as i64 * w as i64 + 31) / 32) as u64;
    for (i, &(at, n, head, longest, owner, net, out, cap)) in jobs.iter().enumerate() {
        let (mut r, mut hd, mut ow, mut o, mut ct, mut b, mut k, mut l_, mut h_, mut w_, mut cp) =
            (dev + 4 * at as u64, head, owner, out, all + 8 * i as u64, bits, net, l, h, w, cap);
        launch(c, f[if i16 { 0 } else { 1 }], (((longest + 255) / 256) as u32, n as u32), 256, stream,
               args!(r, hd, ow, o, ct, b, k, l_, h_, w_, cp))?;
        for (mut idx, mut m, mut b) in [(out, ct, bits), (out + 8 * cap as u64, ct + 4, vias)] {
            foot_launch(c, g.wipe, cap, stream, args!(idx, m, cp, b))?;
        }
    }
    let mut n = vec![0i32; 2 * jobs.len()];
    c.driver.read(n.as_mut_ptr() as *mut c_void, all, 8 * jobs.len(), stream).map_err(PyRuntimeError::new_err)?;
    let got: Vec<(i64, i64)> = n.chunks(2).map(|x| (x[0] as i64, x[1] as i64)).collect();
    match got.iter().zip(&jobs).find(|(g, j)| g.0.max(g.1) > j.7) {
        Some((g, j)) => Err(PyRuntimeError::new_err(format!("foot_marks: {} and {} cells, room for {}", g.0, g.1, j.7))),
        None => Ok(got),
    }
}

/// Copies lists of cells: (to, from, how many int64) for each.
#[pyfunction]
fn foot_copies(lists: Vec<(u64, u64, i64)>, stream: u64) -> PyResult<()> {
    let c = core()?;
    for (dst, src, n) in lists {
        if n > 0 {
            c.driver.copy(dst, src, 8 * n as usize, stream).map_err(PyRuntimeError::new_err)?;
        }
    }
    Ok(())
}

/// foot_count for many lists, in this order: (idx, n, occ, bits, by) for each.
#[pyfunction]
fn foot_counts(lists: Vec<(u64, i64, u64, u64, f32)>, stream: u64) -> PyResult<()> {
    lists.into_iter().try_for_each(|(idx, n, occ, bits, by)| foot_count(idx, n, occ, bits, by, stream))
}

/// Adds `by` to occ for each cell in idx (n,) int64, once for each cell also when the list has it more than once. bits as in foot_mark.
#[pyfunction]
fn foot_count(idx: u64, n: i64, occ: u64, bits: u64, by: f32, stream: u64) -> PyResult<()> {
    let c = core()?;
    let f = c.foot.ok_or_else(|| PyRuntimeError::new_err("no footprints on this card"))?;
    let (mut i, mut m, mut o, mut b, mut y) = (idx, n, occ, bits, by);
    foot_launch(c, f[2], n, stream, args!(i, m, o, b, y))?;
    foot_launch(c, f[3], n, stream, args!(i, m, b))
}

/// The version of these functions' arguments: router/core.py refuses a build that does not match.
#[pyfunction]
fn abi() -> u32 {
    2
}

#[pymodule]
fn pcbroute_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(abi, m)?)?;
    m.add_function(wrap_pyfunction!(arch, m)?)?;
    m.add_function(wrap_pyfunction!(init_hip, m)?)?;
    m.add_function(wrap_pyfunction!(compile_hip, m)?)?;
    m.add_function(wrap_pyfunction!(compile_cuda, m)?)?;
    m.add_function(wrap_pyfunction!(source_hash, m)?)?;
    m.add_function(wrap_pyfunction!(scan, m)?)?;
    m.add_function(wrap_pyfunction!(via, m)?)?;
    m.add_function(wrap_pyfunction!(trace, m)?)?;
    m.add_function(wrap_pyfunction!(relax, m)?)?;
    m.add_function(wrap_pyfunction!(relax_tiles, m)?)?;
    m.add_function(wrap_pyfunction!(costs, m)?)?;
    m.add_function(wrap_pyfunction!(costs_batch, m)?)?;
    m.add_function(wrap_pyfunction!(near_vias, m)?)?;
    m.add_function(wrap_pyfunction!(others_window, m)?)?;
    m.add_function(wrap_pyfunction!(touching, m)?)?;
    m.add_function(wrap_pyfunction!(search_tiles, m)?)?;
    m.add_function(wrap_pyfunction!(foot_mark, m)?)?;
    m.add_function(wrap_pyfunction!(foot_count, m)?)?;
    m.add_function(wrap_pyfunction!(foot_marks, m)?)?;
    m.add_function(wrap_pyfunction!(foot_copies, m)?)?;
    m.add_function(wrap_pyfunction!(foot_counts, m)?)?;
    m.add_function(wrap_pyfunction!(rounds::route_batches, m)?)?;
    Ok(())
}
