// Search kernels for pcbroute's grid router: CUDA C ports of pcbroute/router/sweep.py's Triton kernels, same
// arithmetic in the same order (compiled with fmad off, as the Triton build runs without fused multiply-add),
// so distances and paths are bit-identical. Compiled at first use by NVRTC for the GPU present.

#define INF __int_as_float(0x7f800000)
#define SQRT2 1.4142135623730951f
#define AHEAD 16  // Nvidia: cells of its lane that a thread loads at the same time (see scan_dir)

// Moves (DY, DX) with DY = +-1: one thread per lane (a column, DX = 0, or a diagonal), walking row by row.
// Wt: the cost of entering each cell; a diagonal step costs sqrt 2 times that, and only if both cells beside
// it are passable (no corner cutting). Sets flag[0] if any distance went down; flag is the round state
// [changed, held, stable, done, rounds] and nothing runs once done. Grid: (planes, ceil(NL / 128)).
// One kernel per direction (DY, DX compile-time, as Triton's constexpr), 32-bit in-plane indices stepped by
// addition: each step moves i by DY and col by DX, so the cell offset moves by DY * W + DX.
template <int DY, int DX>
__device__ __forceinline__ void scan_dir(float *D, const float *Wt, int *flag, int H, int W, int NL) {
    if (flag[3]) return;
    const long long base = (long long)blockIdx.x * H * W;
    float *Dp = D + base;
    const float *Wp = Wt + base;
    const int b0 = blockIdx.y * blockDim.x;
    const int lane = b0 + threadIdx.x;
    int t0 = 0, t1 = H;  // diagonals: only the steps where some lane of this block is inside the window
    if (DX == 1) {       // col = lane - (H - 1) + t
        t0 = max(0, H - 1 - (b0 + (int)blockDim.x - 1));
        t1 = min(H, H - 1 - b0 + W);
    } else if (DX == -1) {  // col = lane - t
        t0 = max(0, b0 - W + 1);
        t1 = min(H, b0 + (int)blockDim.x);
    }
    int i = DY == 1 ? t0 : H - 1 - t0;
    int col = DX == 1 ? lane - (H - 1) + t0 : DX == -1 ? lane - t0 : lane;
    const bool in = lane < NL;
    float prev = INF;
    int chg = 0;
#ifdef AFTER_LOADS  // AMD: one cell at a time. Nobody has timed the other loop on an AMD card
    for (int t = t0; t < t1; ++t, i += DY, col += DX) {
        const bool ok = in && col >= 0 && col < W;
        const int off = i * W + col;
        float w = ok ? Wp[off] : INF;
        float a = INF, c = INF;
        if (DX != 0) {  // the cells beside the diagonal step: (i - DY, col) and (i, col - DX)
            const bool oka = ok && i - DY >= 0 && i - DY < H, okc = ok && col - DX >= 0 && col - DX < W;
            a = oka ? Wp[off - DY * W] : INF;
            c = okc ? Wp[off - DX] : INF;
        }
        float d0 = ok ? Dp[off] : INF;
        if (DX != 0) {  // the arithmetic stays behind all four loads, so that they run at the same time
            AFTER_LOADS(w, a, c, d0);
            w = (a < INF && c < INF) ? __fmul_rn(w, SQRT2) : INF;
        }
        const float d = fminf(d0, __fadd_rn(prev, w));
        if (ok && d < d0) {  // (most cells settle after a few rounds: no write)
            Dp[off] = d;
            chg = 1;
        }
        prev = d;
    }
#else
    // Each distance needs the one before it, but the loads do not: only this lane writes its cells in this scan, and the costs stay the
    // same. So load AHEAD cells at once, then walk them in order. One cell at a time, a thread waits for the memory at each step.
    for (int t = t0; t < t1; t += AHEAD) {
        int at[AHEAD];
        float w[AHEAD], a[AHEAD], c[AHEAD], d0[AHEAD];
#pragma unroll
        for (int k = 0; k < AHEAD; ++k) {
            const int y = i + k * DY, x = col + k * DX, off = y * W + x;
            const bool ok = in && t + k < t1 && x >= 0 && x < W;
            at[k] = ok ? off : -1;
            w[k] = ok ? Wp[off] : INF;
            d0[k] = ok ? Dp[off] : INF;
            if (DX != 0) {  // the cells beside the diagonal step: (y - DY, x) and (y, x - DX)
                a[k] = ok && y - DY >= 0 && y - DY < H ? Wp[off - DY * W] : INF;
                c[k] = ok && x - DX >= 0 && x - DX < W ? Wp[off - DX] : INF;
            }
        }
#pragma unroll
        for (int k = 0; k < AHEAD; ++k) {
            float step = w[k];
            if (DX != 0) step = (a[k] < INF && c[k] < INF) ? __fmul_rn(step, SQRT2) : INF;
            prev = fminf(d0[k], __fadd_rn(prev, step));
            if (at[k] >= 0 && prev < d0[k]) {  // (most cells settle after a few rounds: no write)
                Dp[at[k]] = prev;
                chg = 1;
            }
        }
        i += AHEAD * DY;
        col += AHEAD * DX;
    }
#endif
    if (__syncthreads_or(chg) && threadIdx.x == 0) atomicMax(flag, 1);
}

#define SCAN(NAME, DY, DX) \
    extern "C" __global__ void NAME(float *D, const float *Wt, int *flag, int H, int W, int NL) { \
        scan_dir<DY, DX>(D, Wt, flag, H, W, NL); \
    }
SCAN(scan_p0, 1, 0)
SCAN(scan_m0, -1, 0)
SCAN(scan_pp, 1, 1)
SCAN(scan_pm, 1, -1)
SCAN(scan_mp, -1, 1)
SCAN(scan_mm, -1, -1)

// Through vias, in place: each cell on every layer takes min(itself, the best layer here + the via cost).
// Grid: (ceil(HW / blockDim), B): cells on x (up to 2^31 blocks; a big window's HW / 1024 passes y's 65535).
extern "C" __global__ void via(float *D, const float *CV, long long HW, int L, const int *state) {
    if (state[3]) return;
    const long long b = blockIdx.y;
    const long long offs = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (offs >= HW) return;
    const long long base = b * L * HW;
    float m = INF;
    for (int l = 0; l < L; ++l) m = fminf(m, D[base + l * HW + offs]);
    m = __fadd_rn(m, CV[b * HW + offs]);
    for (int l = 0; l < L; ++l) {
        const long long k = base + l * HW + offs;
        if (m < D[k]) D[k] = m;
    }
}

// dst[p, j, i] = src[p, i, j] over planes of H x W, through a 32 x 32 shared tile so reads and writes are both
// coalesced. Block (32, 8); grid (ceil(W / 32), ceil(H / 32), planes).
extern "C" __global__ void transpose(const float *src, float *dst, int H, int W, const int *state) {
    if (state[3]) return;
    __shared__ float tile[32][33];  // (+1: no bank conflicts on the transposed read)
    const long long base = (long long)blockIdx.z * H * W;
    const int x = blockIdx.x * 32 + threadIdx.x;
    for (int k = threadIdx.y; k < 32; k += 8) {
        const int y = blockIdx.y * 32 + k;
        if (x < W && y < H) tile[k][threadIdx.x] = src[base + (long long)y * W + x];
    }
    __syncthreads();
    const int y = blockIdx.y * 32 + threadIdx.x;  // a row of dst is a column of src
    for (int k = threadIdx.y; k < 32; k += 8) {
        const int xx = blockIdx.x * 32 + k;
        if (xx < W && y < H) dst[base + (long long)xx * H + y] = tile[threadIdx.x][k];
    }
}

// The round's target check, per job b: now = the lowest D over its T target cells (flat in its L x H x W);
// flags[1] is cleared unless every job's `now` is finite and equal to its value last round (prev, then updated).
// Grid: ceil(B / blockDim).
extern "C" __global__ void targets(const float *D, const long long *tgt, float *prev, int *flags, long long B, long long T,
                                   long long plane) {
    if (flags[3]) return;
    const long long b = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (b >= B) return;
    float m = INF;
    for (long long t = 0; t < T; ++t) m = fminf(m, D[b * plane + tgt[b * T + t]]);
    if (!(m == prev[b]) || !(m < INF)) atomicAnd(flags + 1, 0);  // (prev starts as nan: never held in round one)
    prev[b] = m;
}

// Round bookkeeping on the device, so the host can queue many rounds without waiting on each (rounds queued after
// the search stopped do nothing: results equal a round-by-round loop). state: [changed, held, stable, done, rounds].
extern "C" __global__ void round_begin(int *state) {
    if (state[3]) return;
    state[0] = 0;
    state[1] = 1;
}

// grid.relax's stopping rule: no scan lowered a distance, or (with targets) every job's best target distance held
// for two rounds; or the round cap.
extern "C" __global__ void round_end(int *state, int use_tgt, long long max_iter) {
    if (state[3]) return;
    state[4] += 1;
    const bool changed = state[0] != 0;
    bool stop;
    if (!use_tgt) {
        stop = !changed;
    } else {
        state[2] = state[1] ? state[2] + 1 : 0;
        stop = !changed || state[2] >= 2;
    }
    if (stop || state[4] >= max_iter) state[3] = 1;
}

// Candidate predecessor (i - dy, j - dx) on layer l: keep it if D there + the step into here is lower; the last
// step's direction gets `tie` off, so near-equal predecessors keep a straight run.
__device__ __forceinline__ void pred(const float *Db, const float *Cb, long long l, long long i, long long j,
                                     float cc, long long Hb, long long Wb, long long HW, int dy, int dx, float ln,
                                     float &best, long long &nxt, long long pdy, long long pdx, float tie) {
    const long long pi = i - dy, pj = j - dx;
    bool ok = pi >= 0 && pi < Hb && pj >= 0 && pj < Wb;
    if (dy != 0 && dx != 0) {  // no corner cutting: both orthogonal cells passable
        const float a = ok ? Cb[l * HW + (i - dy) * Wb + j] : INF;
        const float c = ok ? Cb[l * HW + i * Wb + (j - dx)] : INF;
        ok = ok && a < INF && c < INF;
    }
    const long long idx = l * HW + pi * Wb + pj;
    float val = __fadd_rn(ok ? Db[idx] : INF, __fmul_rn(ln, cc));
    if (pdy == dy && pdx == dx) val = __fsub_rn(val, tie);
    if (ok && val < best) {
        best = val;
        nxt = idx;
    }
}

// One thread per job: from its target cell, step to the predecessor with the lowest D + step cost until a source
// (D = 0) or no strictly closer cell; cells (flat l, i, j) into out[b], their count into n_out[b].
extern "C" __global__ void trace(const float *D, const float *C, const float *CV, const long long *start,
                                 long long *out, long long *n_out, long long B, long long Hb, long long Wb,
                                 long long MAXLEN, float TIE, int L) {
    const long long b = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (b >= B) return;
    const long long HW = Hb * Wb;
    const float *Db = D + b * L * HW, *Cb = C + b * L * HW, *CVb = CV + b * HW;
    long long cur = start[b];
    float here = Db[cur];
    out[b * MAXLEN] = cur;
    long long n = 1;
    bool go = here > 0 && here < INF;
    long long pdy = 0, pdx = 0;  // the last step's direction (0, 0: none yet, or a via)
    while (go && n < MAXLEN) {
        const long long l = cur / HW, rem = cur % HW, i = rem / Wb, j = rem % Wb;
        const float cc = Cb[cur];
        float best = INF;
        long long nxt = cur;
        const float tie = __fmul_rn(TIE, __fadd_rn(here, 1.0f));
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, 0, 1, 1.0f, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, 0, -1, 1.0f, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, 1, 0, 1.0f, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, -1, 0, 1.0f, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, 1, 1, SQRT2, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, 1, -1, SQRT2, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, -1, 1, SQRT2, best, nxt, pdy, pdx, tie);
        pred(Db, Cb, l, i, j, cc, Hb, Wb, HW, -1, -1, SQRT2, best, nxt, pdy, pdx, tie);
        const float cv = CVb[rem];
        for (int ol = 0; ol < L; ++ol) {
            const float val = __fadd_rn(Db[ol * HW + rem], cv);
            if (ol != l && val < best) {
                best = val;
                nxt = ol * HW + rem;
            }
        }
        const float now = Db[nxt];
        const bool same = nxt / HW == l;
        pdy = same ? i - (nxt % HW) / Wb : 0;
        pdx = same ? j - (nxt % HW) % Wb : 0;
        out[b * MAXLEN + n] = nxt;
        n += 1;
        go = now > 0 && now < here;
        cur = nxt;
        here = now;
    }
    n_out[b] = n;
}

// ---- per-batch cost maps (route.Router._costs): one thread per window cell, all jobs of a batch at once ----
// job rows (int32 x 10): i0, j0, h, w, net k, class ci, extra e (a wider net: cells each side), d (class widening),
// m (required width: cells it adds each side), dv (widening of others' vias)

// The net's own footprint is no conflict: mark its cells in the job's window. Entries: flat footprint cells (L x H x W
// for tracks, layered = 1; H x W for vias) with the job each belongs to.
extern "C" __global__ void own_mark(const long long *idx, const long long *who, long long n, const int *jobs,
                                    unsigned char *M, int layered, int L, int H, int W, int Hb, int Wb) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= n) return;
    const long long b = who[e], f = idx[e];
    const int *jb = jobs + b * 10;
    const long long l = layered ? f / ((long long)H * W) : 0, rem = f % ((long long)H * W);
    const int i = (int)(rem / W) - jb[0], j = (int)(rem % W) - jb[1];
    if (i < 0 || i >= jb[2] || j < 0 || j >= jb[3]) return;
    M[((b * (layered ? L : 1) + l) * Hb + i) * Wb + j] = 1;
}

// Others' occupancy in each window: occ minus 1 where our own footprint is. O (B, L, Hb, Wb), Ov (B, Hb, Wb).
extern "C" __global__ void others(const float *occ_t, const float *occ_v, const unsigned char *Mt, const unsigned char *Mv,
                                  const int *jobs, float *O, float *Ov, int B, int L, int H, int W, int Hb, int Wb) {
    const long long c = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    const long long b = blockIdx.y;
    if (c >= (long long)Hb * Wb) return;
    const int *jb = jobs + b * 10;
    const int i = (int)(c / Wb), j = (int)(c % Wb);
    if (i >= jb[2] || j >= jb[3]) return;
    const long long g = (long long)(jb[0] + i) * W + (jb[1] + j);
    for (int l = 0; l < L; ++l) {
        const long long k = (b * L + l) * Hb * Wb + c;
        const float o = occ_t[(long long)l * H * W + g];
        O[k] = Mt[k] ? __fsub_rn(o, 1.0f) : o;
    }
    const float ov = occ_v[g];
    Ov[b * Hb * Wb + c] = Mv[b * Hb * Wb + c] ? __fsub_rn(ov, 1.0f) : ov;
}

template <typename T>
__device__ __forceinline__ bool owned(const T *o, long long at, int k) {
    const int v = (int)o[at];
    return v == -1 || v == k;  // FREE or ours
}

// The cost maps: C (B, L, Hb, Wb) cost of entering each cell (inf: not allowed), CV (B, Hb, Wb) via cost; cells
// beyond a job's own window get inf. Same arithmetic and order as the torch version.
template <typename T>
__device__ void costs_impl(const int *jobs, const float *O, const float *Ov, const float *hist, const float *layer_cost,
                           const T *owner_t, const T *owner_n, const T *owner_v, const T *tht, const unsigned char *Z, float *C, float *CV, int L,
                           int H, int W, int Hb, int Wb, float pres, float via_cost, int hard, const T *const *via_maps) {
    const long long c = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    const long long b = blockIdx.y;
    if (c >= (long long)Hb * Wb) return;
    const int *jb = jobs + b * 10;
    const int i0 = jb[0], j0 = jb[1], h = jb[2], w = jb[3], k = jb[4], ci = jb[5], e = jb[6], d = jb[7], m = jb[8], dv = jb[9];
    const int i = (int)(c / Wb), j = (int)(c % Wb);
    if (i >= h || j >= w) {
        for (int l = 0; l < L; ++l) C[(b * L + l) * Hb * Wb + c] = INF;
        CV[b * Hb * Wb + c] = INF;
        return;
    }
    const long long HW = (long long)H * W, g = (long long)(i0 + i) * W + (j0 + j);
    const long long ot0 = (long long)ci * L * HW;  // this class's owner maps
    // others' occupancy, widened by r (max over the (2r+1)^2 box inside the window) for a larger clearance, track or via
    auto oth = [&](const float *P, int r) -> float {
        if (r <= 0) return P[(long long)i * Wb + j];
        float top = -INF;
        for (int a = max(0, i - r); a <= min(h - 1, i + r); ++a)
            for (int q = max(0, j - r); q <= min(w - 1, j + r); ++q) top = fmaxf(top, P[(long long)a * Wb + q]);
        return top;
    };
    // full eroded by r on layer l: beyond the window counts as not fitting
    auto room = [&](int l, int r) -> bool {
        for (int a = i - r; a <= i + r; ++a)
            for (int q = j - r; q <= j + r; ++q)
                if (a < 0 || a >= h || q < 0 || q >= w ||
                    !owned(owner_t, ot0 + (long long)l * HW + (long long)(i0 + a) * W + (j0 + q), k)) return false;
        return true;
    };
    // a required width holds everywhere but in the zone beside narrow pads
    const bool zone = m > 0 && Z[b * Hb * Wb + c];
    const int rt = m > 0 && !zone ? d + m : d;
    bool all_ok = true, all_fit = true;
    for (int l = 0; l < L; ++l) {
        const long long at = ot0 + (long long)l * HW + g;
        const bool full = owned(owner_t, at, k);
        bool ok_t = owned(owner_n, at, k);  // (a superset of full: the narrow track fits wherever the full one does)
        if (m > 0) {
            const bool fits = zone || room(l, m);
            ok_t = ok_t && fits;
            all_fit = all_fit && fits;
        }
        const float o = oth(O + (b * L + l) * Hb * Wb, rt);
        if (hard) ok_t = ok_t && o <= 0.0f;
        float fac = full ? 1.0f : 2.0f;  // necked: x2
        if (e > 0) {  // a wider net: its own width x1, the normal width x1.5, the neck x2
            fac = room(l, e) ? 1.0f : (full ? 1.5f : 2.0f);
        }
        float ct = __fmul_rn(__fadd_rn(hist[(long long)l * HW + g], 1.0f), __fadd_rn(__fmul_rn(fmaxf(o, 0.0f), pres), 1.0f));
        ct = __fmul_rn(__fmul_rn(ct, fac), layer_cost[l]);
        C[(b * L + l) * Hb * Wb + c] = ok_t ? ct : INF;
        all_ok = all_ok && ok_t;
    }
    const float ov = oth(Ov + b * Hb * Wb, dv);
    bool ok_v = owned(via_maps ? via_maps[b] : owner_v, (long long)ci * HW + g, k) && all_fit;  // the wide track ending at a via fits too
    if (hard) ok_v = ok_v && ov <= 0.0f;
    const float cv = __fmul_rn(__fadd_rn(__fmul_rn(fmaxf(ov, 0.0f), pres), 1.0f), via_cost);
    const bool own_tht = (int)tht[g] == k && all_ok;  // own THT pad: ~free, where a track may sit on every layer
    CV[b * Hb * Wb + c] = own_tht ? 0.5f : (ok_v ? cv : INF);
}

#define COSTS(NAME, T) \
    extern "C" __global__ void NAME(const int *jobs, const float *O, const float *Ov, const float *hist, \
                                    const float *layer_cost, const T *owner_t, const T *owner_n, const T *owner_v, \
                                    const T *tht, const unsigned char *Z, float *C, float *CV, int L, int H, int W, int Hb, int Wb, float pres, \
                                    float via_cost, int hard, const T *const *via_maps) { \
        costs_impl<T>(jobs, O, Ov, hist, layer_cost, owner_t, owner_n, owner_v, tht, Z, C, CV, L, H, W, Hb, Wb, pres, \
                      via_cost, hard, via_maps); \
    }
COSTS(costs_i16, short)
COSTS(costs_i32, int)

#ifndef AFTER_LOADS  // Nvidia only: nobody has tried this on an AMD card
// ---- Footprints: the cells where other nets may not put a track or a via, because of one connection. A map with one bit for each
// cell of the board says which cells are in the list already, so nothing needs a sort. The map is zero between the calls.

// Lists the cells of one connection, each once, in no order. rows (n x 4): layer, row, column and kind of a path cell (0 normal, 1 wide,
// 2 a via). head: start and length of 7 lists of offsets (neck, track, wide track; vias near a track, near a wide one; tracks near
// a via, vias near a via), then the offsets (row, column). A normal cell is a neck where the owner map does not let the normal width in.
// out: up to cap cells of tracks, then those of vias. count: how many of each.
// Grid: (ceil(longest list / 256), n).
template <typename T>
__device__ __forceinline__ void foot_mark_impl(const int *rows, const int *head, const T *owner, long long *out, int *count,
                                               unsigned *bits, int net, int L, int H, int W, long long cap) {
    const int *r = rows + 4 * blockIdx.y;
    const int o = blockIdx.x * blockDim.x + threadIdx.x;
    const long long HW = (long long)H * W, words = (L * HW + 31) / 32;
    int lt, lv;
    if (r[3] == 2) {
        lt = 5;
        lv = 6;
    } else {
        const int v = owner[(r[0] * (long long)H + r[1]) * W + r[2]];
        lt = v == -1 || v == net ? (r[3] == 1 ? 2 : 1) : 0;
        lv = lt == 2 ? 4 : 3;
    }
    for (int part = 0; part < 2; ++part) {
        const int *h = head + 2 * (part ? lv : lt);
        if (o >= h[1]) continue;
        const int *d = head + 14 + 2 * (h[0] + o);
        const int i = r[1] + d[0], j = r[2] + d[1];
        if (i < 0 || i >= H || j < 0 || j >= W) continue;
        const bool all = !part && r[3] == 2;  // tracks keep away from a via on every layer
        for (int l = all ? 0 : part ? 0 : r[0]; l < (all ? L : part ? 1 : r[0] + 1); ++l) {
            const long long c = (l * (long long)H + i) * W + j;
            const unsigned bit = 1u << (c & 31);
            unsigned *w = bits + (part ? words : 0) + (c >> 5);
            if ((*w & bit) || (atomicOr(w, bit) & bit)) continue;
            const int at = atomicAdd(count + part, 1);
            if (at < cap) out[(part ? cap : 0) + at] = c;
        }
    }
}
extern "C" __global__ void foot_mark_i16(const int *rows, const int *head, const short *owner, long long *out, int *count,
                                         unsigned *bits, int net, int L, int H, int W, long long cap) {
    foot_mark_impl(rows, head, owner, out, count, bits, net, L, H, W, cap);
}
extern "C" __global__ void foot_mark_i32(const int *rows, const int *head, const int *owner, long long *out, int *count,
                                         unsigned *bits, int net, int L, int H, int W, long long cap) {
    foot_mark_impl(rows, head, owner, out, count, bits, net, L, H, W, cap);
}

// Adds `by` to the count of each cell in the list, once for each cell however often it is there.
extern "C" __global__ void foot_count(const long long *idx, long long n, float *occ, unsigned *bits, float by) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= n) return;
    const long long c = idx[e];
    const unsigned bit = 1u << (c & 31);
    if (!(atomicOr(bits + (c >> 5), bit) & bit)) occ[c] = __fadd_rn(occ[c], by);  // (only one thread gets here for a cell)
}

extern "C" __global__ void foot_clear(const long long *idx, long long n, unsigned *bits) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e < n) bits[idx[e] >> 5] = 0;
}

// foot_clear for a list whose length is only known on the card.
extern "C" __global__ void foot_wipe(const long long *idx, const int *n, long long cap, unsigned *bits) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e < cap && e < *n) bits[idx[e] >> 5] = 0;
}
#endif

#ifndef AFTER_LOADS  // Nvidia only: nobody has tried the tiles on an AMD card
// ---- The search in tiles. A tile is TILE x TILE cells of one layer of one job. In a pass, each active tile is copied to shared memory
// (fast) with a border of one cell, relaxed there with the 8 scans, four at a time, for up to `most` rounds, and written back. It makes the tiles beside
// it active when a cell on that side went down. Tiles where nothing changes cost nothing. The end is a fixed point, so the distance of
// the best target is the lowest one, whatever the order of the tiles.
// The tiles are numbered by job, layer, row, column. act: 2 x NT flags, pass `it` reads act[it & 1] and sets the other. The first pass
// looks at each tile, and works where it finds a source.
// col (jobs x TH x TW): a tile there went down, so the via step has work. state: [changed, -, -, done, passes].
// box (6 floats per job): the first and last row and column of its targets, its least cost of a step, and 1 if it ends in a via. A cell stays as it is when its
// distance, plus the least cost still to go, is not below the best target distance so far: no better path goes through it.
#define TILE 32

__device__ __forceinline__ float to_go(const float *bx, int y, int x) {
    const float a = fmaxf(fmaxf(bx[0] - y, y - bx[1]), 0.0f), b = fmaxf(fmaxf(bx[2] - x, x - bx[3]), 0.0f);
    return bx[4] * 0.99999f * (fmaxf(a, b) + 0.41421354f * fminf(a, b));
}

// The best distance with a little room for rounding: a cell on a path as good as the best one always gets its distance. So the walk back finds
// the same path, whatever the order of the work.
__device__ __forceinline__ float room_for(float best) { return best * 1.00003f; }

#define AT(B, y, x) B[((y) + 1) * (TILE + 2) + (x) + 1]

template <int DY, int DX>
__device__ __forceinline__ int tile_scan(float *S, const float *C, const float *bx, float best, int y0, int x0, int me) {
    int chg = 0;
    float prev = INF;
    if (DY == 0) prev = AT(S, me, DX == 1 ? -1 : TILE);  // a row for each thread
    else if (DX == 0) prev = AT(S, DY == 1 ? -1 : TILE, me);  // a column
    for (int t = 0; t < TILE; ++t) {
        const int y = DY == 0 ? me : DY == 1 ? t : TILE - 1 - t;
        int x = DY == 0 ? (DX == 1 ? t : TILE - 1 - t) : me;
        if (DY != 0 && DX != 0) {  // a diagonal that comes back in at the other side: each cell once, no two threads on one cell
            x = (me + DX * t) & (TILE - 1);
            if (t == 0 || x == (DX == 1 ? 0 : TILE - 1)) prev = AT(S, y - DY, x - DX);
        }
        float w = AT(C, y, x);
        if (DY != 0 && DX != 0) w = (AT(C, y - DY, x) < INF && AT(C, y, x - DX) < INF) ? __fmul_rn(w, SQRT2) : INF;
        const float d0 = AT(S, y, x), v = __fadd_rn(prev, w);
        prev = d0;
        if (v < d0 && v + to_go(bx, y0 + y, x0 + x) < best) {
            AT(S, y, x) = v;
            prev = v;
            chg = 1;
        }
    }
    return chg;
}

// One block of 4 x TILE threads for each tile.
extern "C" __global__ void tile_relax(float *D, const float *C, const float *box, const float *best, unsigned char *act,
                                      unsigned char *col, int *state, int L, int H, int W, int NT, int it, int most) {
    __shared__ float S[(TILE + 2) * (TILE + 2)], Cs[(TILE + 2) * (TILE + 2)], was[TILE * TILE];
    const int t = blockIdx.x, me = threadIdx.x, lane = me % TILE, team = me / TILE;
    unsigned char *now = act + (long long)(it & 1) * NT, *next = act + (long long)((it + 1) & 1) * NT;
    if (state[3] || (it > 0 && !now[t])) return;
    const int TH = (H + TILE - 1) / TILE, TW = (W + TILE - 1) / TILE;
    const int tx = t % TW, ty = t / TW % TH, plane = t / TW / TH, b = plane / L, y0 = ty * TILE, x0 = tx * TILE;
    float *Dp = D + (long long)plane * H * W;
    const float *Cp = C + (long long)plane * H * W, *bx = box + 6 * b;
    const float bst = room_for(best[b]);
    __syncthreads();  // (every thread has read `now`)
    if (me == 0) now[t] = 0;
    int some = 0;
    for (int k = me; k < (TILE + 2) * (TILE + 2); k += blockDim.x) {
        const int y = y0 + k / (TILE + 2) - 1, x = x0 + k % (TILE + 2) - 1;
        const bool ok = y >= 0 && y < H && x >= 0 && x < W;
        S[k] = ok ? Dp[y * W + x] : INF;
        Cs[k] = ok ? Cp[y * W + x] : INF;
        some |= S[k] < INF;
    }
    if (!__syncthreads_or(some)) return;
    for (int k = me; k < TILE * TILE; k += blockDim.x) was[k] = AT(S, k / TILE, k % TILE);
    __syncthreads();
    int left = 0;
    for (int k = 0; k < most; ++k) {
        // four scans at the same time. One can undo a gain of another in a cell that both improve, but then there is one more round: the
        // scans end with a round in which no cell gets better
        int chg = team == 0 ? tile_scan<0, 1>(S, Cs, bx, bst, y0, x0, lane) : team == 1 ? tile_scan<0, -1>(S, Cs, bx, bst, y0, x0, lane)
            : team == 2 ? tile_scan<1, 0>(S, Cs, bx, bst, y0, x0, lane) : tile_scan<-1, 0>(S, Cs, bx, bst, y0, x0, lane);
        __syncthreads();
        chg |= team == 0 ? tile_scan<1, 1>(S, Cs, bx, bst, y0, x0, lane) : team == 1 ? tile_scan<1, -1>(S, Cs, bx, bst, y0, x0, lane)
            : team == 2 ? tile_scan<-1, 1>(S, Cs, bx, bst, y0, x0, lane) : tile_scan<-1, -1>(S, Cs, bx, bst, y0, x0, lane);
        left = __syncthreads_or(chg);
        if (!left) break;
    }
    int side = 0;  // 1 up, 2 down, 4 left, 8 right, 16 any. In the first pass a source counts as a change: its neighbours must see it
    for (int k = me; k < TILE * TILE; k += blockDim.x) {
        const int y = k / TILE, x = k % TILE, yy = y0 + y, xx = x0 + x;
        if (yy >= H || xx >= W) continue;
        const float v = AT(S, y, x);
        if (v < was[k]) Dp[yy * W + xx] = v;
        else if (!(it == 0 && v == 0.0f)) continue;
        side |= 16 | (y == 0 ? 1 : 0) | (y == TILE - 1 ? 2 : 0) | (x == 0 ? 4 : 0) | (x == TILE - 1 ? 8 : 0);
    }
    if (side & 16) {
        col[(b * TH + ty) * TW + tx] = 1;
        if (state[0] == 0) state[0] = 1;
        const bool up = (side & 1) && ty > 0, dn = (side & 2) && ty < TH - 1, lf = (side & 4) && tx > 0, rt = (side & 8) && tx < TW - 1;
        if (up) next[t - TW] = 1;
        if (dn) next[t + TW] = 1;
        if (lf) next[t - 1] = 1;
        if (rt) next[t + 1] = 1;
        if (up && lf) next[t - TW - 1] = 1;  // (the thread of a side column knows its corners)
        if (up && rt) next[t - TW + 1] = 1;
        if (dn && lf) next[t + TW - 1] = 1;
        if (dn && rt) next[t + TW + 1] = 1;
    }
    if (left && me == 0) {  // stopped at `most` rounds: go on in the next pass
        next[t] = 1;
        if (state[0] == 0) state[0] = 1;
    }
}
// Through vias where a tile went down. One block of 256 threads for each job, tile row and tile column.
extern "C" __global__ void tile_via(float *D, const float *CV, const float *box, const float *best, unsigned char *act,
                                    unsigned char *col, int *state, int L, int H, int W, int NT, int it) {
    const int c = blockIdx.x;
    if (state[3] || !col[c]) return;
    __syncthreads();
    if (threadIdx.x == 0) col[c] = 0;
    const int TH = (H + TILE - 1) / TILE, TW = (W + TILE - 1) / TILE, tx = c % TW, ty = c / TW % TH, b = c / TW / TH;
    unsigned char *next = act + (long long)((it + 1) & 1) * NT;
    const long long HW = (long long)H * W;
    float *Dp = D + b * L * HW;
    const float *V = CV + b * HW, *bx = box + 6 * b;
    for (int k = threadIdx.x; k < TILE * TILE; k += blockDim.x) {
        const int y = ty * TILE + k / TILE, x = tx * TILE + k % TILE;
        if (y >= H || x >= W) continue;
        const long long o = (long long)y * W + x;
        const float cv = V[o];
        if (!(cv < INF)) continue;
        float m = INF;
        for (int l = 0; l < L; ++l) m = fminf(m, Dp[l * HW + o]);
        m = __fadd_rn(m, cv);
        if (!(m + to_go(bx, y, x) < room_for(best[b]))) continue;
        for (int l = 0; l < L; ++l)
            if (m < Dp[l * HW + o]) {
                Dp[l * HW + o] = m;
                // the tile itself, and the ones that have this cell in their border
                const int t = ((b * L + l) * TH + ty) * TW + tx, r = k / TILE, q = k % TILE;
                for (int dy = r == 0 && ty > 0 ? -1 : 0; dy <= (r == TILE - 1 && ty < TH - 1 ? 1 : 0); ++dy)
                    for (int dx = q == 0 && tx > 0 ? -1 : 0; dx <= (q == TILE - 1 && tx < TW - 1 ? 1 : 0); ++dx) next[t + dy * TW + dx] = 1;
                if (state[0] == 0) state[0] = 1;
            }
    }
}

// The best target distance of each job, with the cost of the via at its end where it needs one. T targets for each job.
// The first thread also ends the pass. A pass that changed nothing ends the search: no tile is active then, and no target is nearer.
extern "C" __global__ void tile_best(const float *D, const float *CV, const float *box, const long long *tgt, float *best, int *state,
                                     long long n, long long T, long long cells, long long HW) {
    const long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (state[3] || i >= n) return;
    const long long b = i / T;
    float v = D[b * cells + tgt[i]];
    if (box[6 * b + 5] > 0.0f) v = __fadd_rn(v, CV[b * HW + tgt[i] % HW]);
    if (v < best[b]) atomicMin((int *)best + b, __float_as_int(v));  // (floats from 0 up have the order of their bits)
    if (i) return;
    state[4] += 1;
    if (!state[0]) state[3] = 1;
    state[0] = 0;
}
#endif

#ifndef AFTER_LOADS  // Nvidia only: one call for all the costs of a batch, and one for its search
// `others` without the marks: the counts in each window. own_out then takes the net's own footprint out of them.
extern "C" __global__ void window_counts(const float *occ_t, const float *occ_v, const int *jobs, float *O, float *Ov, int L, int H, int W,
                                         int Hb, int Wb) {
    const long long c = (long long)blockIdx.x * blockDim.x + threadIdx.x, b = blockIdx.y;
    if (c >= (long long)Hb * Wb) return;
    const int *jb = jobs + b * 10;
    const int i = (int)(c / Wb), j = (int)(c % Wb);
    if (i >= jb[2] || j >= jb[3]) return;
    const long long g = (long long)(jb[0] + i) * W + (jb[1] + j);
    for (int l = 0; l < L; ++l) O[(b * L + l) * Hb * Wb + c] = occ_t[(long long)l * H * W + g];
    Ov[b * Hb * Wb + c] = occ_v[g];
}

// The n footprint cells idx of job b's net: the count without them. A cell that is in the list twice counts once.
extern "C" __global__ void own_out(const long long *idx, long long n, const int *jobs, const float *occ, float *O, int b, int planes, int H,
                                   int W, int Hb, int Wb) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x, HW = (long long)H * W;
    if (e >= n) return;
    const int *jb = jobs + b * 10;
    const long long f = idx[e], l = f / HW, rem = f % HW;
    const int i = (int)(rem / W) - jb[0], j = (int)(rem % W) - jb[1];
    if (i < 0 || i >= jb[2] || j < 0 || j >= jb[3]) return;
    O[(((long long)b * planes + l) * Hb + i) * Wb + j] = __fsub_rn(occ[f], 1.0f);
}

// Many lists of cells in one launch (rounds.rs). A row of `lists`: address, end when all lists lie one after the other, job.
__device__ __forceinline__ long long listed(const long long *lists, int n, long long e, int *job) {
    int a = 0, z = n - 1;
    while (a < z) {
        const int m = (a + z) / 2;
        if (e < lists[3 * m + 1]) z = m; else a = m + 1;
    }
    *job = (int)lists[3 * a + 2];
    return ((const long long *)lists[3 * a])[e - (a ? lists[3 * a - 2] : 0)];
}

// foot_count and foot_clear for the lists of one net: a cell counts once, also when two lists have it.
extern "C" __global__ void lists_count(const long long *lists, int n, float *occ, unsigned *bits, float by) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= lists[3 * n - 2]) return;
    int job;
    const long long c = listed(lists, n, e, &job);
    const unsigned bit = 1u << (c & 31);
    if (!(atomicOr(bits + (c >> 5), bit) & bit)) occ[c] = __fadd_rn(occ[c], by);
}

extern "C" __global__ void lists_clear(const long long *lists, int n, unsigned *bits) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    int job;
    if (e < lists[3 * n - 2]) bits[listed(lists, n, e, &job) >> 5] = 0;
}

// flags[job] = 1 for each list with a cell whose bit is set. list_set sets the bits of one list.
extern "C" __global__ void lists_hit(const long long *lists, int n, const unsigned *bits, int *flags) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= lists[3 * n - 2]) return;
    int job;
    const long long c = listed(lists, n, e, &job);
    if (bits[c >> 5] >> (c & 31) & 1) flags[job] = 1;
}

extern "C" __global__ void list_set(const long long *idx, long long n, unsigned *bits) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e < n) atomicOr(bits + (idx[e] >> 5), 1u << (idx[e] & 31));
}

// All lists one after the other, in one place.
extern "C" __global__ void lists_copy(const long long *lists, int n, long long *out) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    int job;
    if (e < lists[3 * n - 2]) out[e] = listed(lists, n, e, &job);
}

// lists_count for one list whose length only the card knows.
extern "C" __global__ void list_count(const long long *idx, const int *n, long long cap, float *occ, unsigned *bits, float by) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= cap || e >= *n) return;
    const long long c = idx[e];
    const unsigned bit = 1u << (c & 31);
    if (!(atomicOr(bits + (c >> 5), bit) & bit)) occ[c] = __fadd_rn(occ[c], by);
}

// own_out for all jobs of a batch.
extern "C" __global__ void lists_out(const long long *lists, int n, const int *jobs, const float *occ, float *O, int planes, int H, int W, int Hb,
                                     int Wb) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x, HW = (long long)H * W;
    if (e >= lists[3 * n - 2]) return;
    int b;
    const long long f = listed(lists, n, e, &b), l = f / HW, rem = f % HW;
    const int *jb = jobs + b * 10;
    const int i = (int)(rem / W) - jb[0], j = (int)(rem % W) - jb[1];
    if (i < 0 || i >= jb[2] || j < 0 || j >= jb[3]) return;
    O[(((long long)b * planes + l) * Hb + i) * Wb + j] = __fsub_rn(occ[f], 1.0f);
}

// The part of a board map that each job sees: Z (B, Hb, Wb) from zones[b] (H, W), 0 where a job has none.
extern "C" __global__ void zone_out(const int *jobs, const unsigned char *const *zones, unsigned char *Z, int W, int Hb, int Wb) {
    const long long c = (long long)blockIdx.x * blockDim.x + threadIdx.x, b = blockIdx.y;
    if (c >= (long long)Hb * Wb) return;
    const int *jb = jobs + b * 10;
    const int i = (int)(c / Wb), j = (int)(c % Wb);
    Z[b * Hb * Wb + c] = zones[b] && i < jb[2] && j < jb[3] ? zones[b][(long long)(jb[0] + i) * W + jb[1] + j] : 0;
}

// A differential pair with a gap: the other half is one more net near each cell `at` (n rows: layer, row, column in the window of job b) of
// its path, at the m offsets `off`, but not on `free` (H, W: beside the pads of the pair). pair_grow first puts the counts, grown by d cells, in P.
// pair_near reads P and writes O, so a cell counts once.
extern "C" __global__ void pair_grow(const int *jobs, const float *O, float *P, int b, int d, int L, int Hb, int Wb) {
    const long long c = (long long)blockIdx.x * blockDim.x + threadIdx.x, base = (b * (long long)L + blockIdx.y) * Hb * Wb;
    if (c >= (long long)Hb * Wb) return;
    const int *jb = jobs + b * 10;
    const int i = (int)(c / Wb), j = (int)(c % Wb);
    if (i >= jb[2] || j >= jb[3]) return;
    float top = O[base + c];
    for (int a = max(0, i - d); d > 0 && a <= min(jb[2] - 1, i + d); ++a)
        for (int q = max(0, j - d); q <= min(jb[3] - 1, j + d); ++q) top = fmaxf(top, O[base + (long long)a * Wb + q]);
    P[base + c] = top;
}

extern "C" __global__ void pair_near(const int *jobs, const int *at, const int *off, const unsigned char *free, const float *P, float *O,
                                     long long n, long long m, int b, int L, int W, int Hb, int Wb) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= n * m) return;
    const int *jb = jobs + b * 10, *a = at + 3 * (e / m), *o = off + 2 * (e % m);
    const int i = a[1] + o[0], j = a[2] + o[1];
    if (i < 0 || i >= jb[2] || j < 0 || j >= jb[3] || free[(long long)(jb[0] + i) * W + jb[1] + j]) return;
    const long long k = ((b * (long long)L + a[0]) * Hb + i) * Wb + j;
    O[k] = __fadd_rn(P[k], 1.0f);
}

// No via at these cells of CV.
extern "C" __global__ void no_via(const int *at, long long n, float *CV) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e < n) CV[at[e]] = INF;
}

// No via at the m offsets `off` around each of the n vias `at` (job, row and column in its window; a via can lie outside it).
extern "C" __global__ void near_via(const int *jobs, const int *at, const int *off, long long n, long long m, int Hb, int Wb, float *CV) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= n * m) return;
    const int *a = at + 3 * (e / m), *o = off + 2 * (e % m), *jb = jobs + 10 * a[0];
    const int i = a[1] + o[0], j = a[2] + o[1];
    if (i >= 0 && i < jb[2] && j >= 0 && j < jb[3]) CV[((long long)a[0] * Hb + i) * Wb + j] = INF;
}

// `trace` with one block for each job: it copies the cells around the walk to shared memory (fast) and walks there until it leaves them or
// changes its layer. The same sums in the same order, so the same walk.
#define NEAR 32
extern "C" __global__ void tile_walk(const float *D, const float *C, const float *CV, const long long *start, long long *out, long long *n_out,
                                     long long Hb, long long Wb, long long MAXLEN, float TIE, int L) {
    __shared__ float S[(NEAR + 2) * (NEAR + 2)], Cs[(NEAR + 2) * (NEAR + 2)], V[NEAR * NEAR];  // V: the best way in through a via
    __shared__ int Vl[NEAR * NEAR];
    __shared__ long long at;  // the cell of now, -1 at the end
    const long long b = blockIdx.x, HW = Hb * Wb;
    const float *Db = D + b * L * HW, *Cb = C + b * L * HW, *CVb = CV + b * HW;
    const int me = threadIdx.x;
    long long n = 1, pdy = 0, pdx = 0;
    if (me == 0) {
        const float here = Db[start[b]];
        out[b * MAXLEN] = start[b];
        at = here > 0 && here < INF && MAXLEN > 1 ? start[b] : -1;
    }
    __syncthreads();
    while (at >= 0) {
        const long long l = at / HW, y0 = at % HW / Wb - NEAR / 2, x0 = at % HW % Wb - NEAR / 2;
        __syncthreads();  // (every thread has read `at`)
        for (int k = me; k < (NEAR + 2) * (NEAR + 2); k += blockDim.x) {
            const long long y = y0 + k / (NEAR + 2) - 1, x = x0 + k % (NEAR + 2) - 1;
            const bool ok = y >= 0 && y < Hb && x >= 0 && x < Wb;
            S[k] = ok ? Db[l * HW + y * Wb + x] : INF;
            Cs[k] = ok ? Cb[l * HW + y * Wb + x] : INF;
        }
        for (int k = me; k < NEAR * NEAR; k += blockDim.x) {
            const long long y = y0 + k / NEAR, x = x0 + k % NEAR;
            float v = INF;
            int vl = -1;
            if (y >= 0 && y < Hb && x >= 0 && x < Wb) {
                const float cv = CVb[y * Wb + x];
                for (int ol = 0; ol < L; ++ol) {
                    const float val = __fadd_rn(Db[ol * HW + y * Wb + x], cv);
                    if (ol != l && val < v) {
                        v = val;
                        vl = ol;
                    }
                }
            }
            V[k] = v;
            Vl[k] = vl;
        }
        __syncthreads();
        if (me == 0) {
            int i = NEAR / 2, j = NEAR / 2;
            float here = S[(i + 1) * (NEAR + 2) + j + 1];
            while (true) {
                const float *s = S + (i + 1) * (NEAR + 2) + j + 1, *c = Cs + (i + 1) * (NEAR + 2) + j + 1;
                const float tie = __fmul_rn(TIE, __fadd_rn(here, 1.0f));
                float best = INF;
                int dy = 0, dx = 0;
                auto look = [&](int y, int x, float ln) {  // (a cell beyond the window: infinite)
                    if (y && x && !(c[-y * (NEAR + 2)] < INF && c[-x] < INF)) return;
                    float val = __fadd_rn(s[-y * (NEAR + 2) - x], __fmul_rn(ln, *c));
                    if (pdy == y && pdx == x) val = __fsub_rn(val, tie);
                    if (val < best) {
                        best = val;
                        dy = y;
                        dx = x;
                    }
                };
                look(0, 1, 1.0f);
                look(0, -1, 1.0f);
                look(1, 0, 1.0f);
                look(-1, 0, 1.0f);
                look(1, 1, SQRT2);
                look(1, -1, SQRT2);
                look(-1, 1, SQRT2);
                look(-1, -1, SQRT2);
                const int k = i * NEAR + j;
                const bool via = V[k] < best;
                const long long nxt = (via ? Vl[k] : l) * HW + (y0 + i - (via ? 0 : dy)) * Wb + x0 + j - (via ? 0 : dx);
                const float now = via ? Db[nxt] : s[-dy * (NEAR + 2) - dx];
                pdy = via ? 0 : dy;
                pdx = via ? 0 : dx;
                out[b * MAXLEN + n] = nxt;
                n += 1;
                const bool go = now > 0 && now < here && n < MAXLEN;
                here = now;
                i -= (int)pdy;
                j -= (int)pdx;
                if (!go || via || i < 0 || i >= NEAR || j < 0 || j >= NEAR) {
                    at = go ? nxt : -1;
                    break;
                }
            }
        }
        __syncthreads();
    }
    if (me == 0) n_out[b] = n;
}

// Before the passes: every distance is infinite, and box[4] of each job is its least cost of a step. Grid: (ceil(cells / 65536), jobs), 256 threads.
extern "C" __global__ void tile_start(const float *C, float *D, float *box, long long cells) {
    __shared__ float M[256];
    const int me = threadIdx.x, b = blockIdx.y;
    float m = INF;
    for (int r = 0; r < 256; ++r) {
        const long long k = blockIdx.x * 65536LL + 256 * r + me;
        if (k >= cells) break;
        D[b * cells + k] = INF;
        m = fminf(m, C[b * cells + k]);
    }
    M[me] = m;
    for (int half = 128; half > 0; half >>= 1) {
        __syncthreads();
        if (me < half) M[me] = fminf(M[me], M[me + half]);
    }
    if (me == 0) atomicMin((int *)(box + 6 * b + 4), __float_as_int(M[0]));
}

// The sources: distance 0, but a cell that is not passable is no start.
extern "C" __global__ void tile_source(const long long *src, long long n, const float *C, float *D) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e < n && C[src[e]] < INF) D[src[e]] = 0.0f;
}

// An upper limit for `best` before the search: what the path that a job has now costs in these maps. at: the n cells of all these paths, in
// order from the source, flat in the batch; best holds 0 for a job with a path. A step that is not allowed any more makes it infinite.
extern "C" __global__ void tile_bound(const long long *at, long long n, const float *C, const float *CV, const float *box, float *best,
                                      long long cells, long long HW, int W) {
    const long long e = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (e >= n) return;
    const long long c = at[e], b = c / cells, rem = c % cells % HW;
    float v = 0.0f;
    if (e + 1 == n || at[e + 1] / cells != b) {  // the last cell: the via at the end
        if (box[6 * b + 5] > 0.0f) v = CV[b * HW + rem];
    } else {
        const long long q = at[e + 1], d = q - c;
        if (d == 1 || d == -1 || d == W || d == -W) v = C[q];
        else if (d == W + 1 || d == W - 1 || d == -W + 1 || d == -W - 1) {
            const int dy = d > 1 ? W : -W, dx = (int)d - dy;
            v = C[c + dy] < INF && C[c + dx] < INF ? __fmul_rn(C[q], SQRT2) : INF;
        } else v = q % cells % HW == rem ? CV[b * HW + rem] : INF;
    }
    atomicAdd(best + b, v);
}

// A little room over the limit, for the rounding of the sums: a path as good as the one of now must stay in reach.
extern "C" __global__ void tile_slack(float *best, long long B) {
    const long long b = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (b < B) best[b] = best[b] * 1.001f;
}

// The target where each path ends: the lowest distance, and of equal ones the first cell. key: the bits of the distance, then the cell.
extern "C" __global__ void tile_pick(const float *D, const float *CV, const float *box, const long long *tgt, unsigned long long *key,
                                     long long n, long long T, long long cells, long long HW) {
    const long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    const long long b = i / T;
    float v = D[b * cells + tgt[i]];
    if (box[6 * b + 5] > 0.0f) v = __fadd_rn(v, CV[b * HW + tgt[i] % HW]);
    if (v < INF) atomicMin(key + b, ((unsigned long long)__float_as_uint(v) << 32) | (unsigned)tgt[i]);
}

// head (4 x B): the keys of tile_pick, the first cell of each walk, its length, 1 if it ends at a source. last = 0: before the walk, 1: after it.
extern "C" __global__ void tile_ends(const float *D, const long long *out, long long *head, long long B, long long cells, long long maxlen,
                                     int last) {
    const long long b = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (b >= B) return;
    if (!last) head[B + b] = head[b] & 0xffffffffLL;
    else head[3 * B + b] = D[b * cells + out[b * maxlen + head[2 * B + b] - 1]] == 0.0f;
}

// The head of tile_ends and the cells of all paths that end at a source, one after the other, so that the host reads them with one wait. pack
// has room for cap words. One block of 256 threads for each job.
extern "C" __global__ void tile_pack(const long long *out, const long long *head, long long *pack, long long B, long long maxlen, long long cap) {
    const long long b = blockIdx.x, me = threadIdx.x;
    if (b == 0)
        for (long long i = me; i < 4 * B; i += 256) pack[i] = head[i];
    long long at = 4 * B;
    for (long long q = 0; q <= b; ++q) {
        const bool there = (head[q] >> 32) < 0x7f800000LL && head[3 * B + q] == 1;
        if (q < b) at += there ? head[2 * B + q] : 0;
        else if (there)
            for (long long i = me; i < head[2 * B + b] && at + i < cap; i += 256) pack[at + i] = out[b * maxlen + i];
    }
}
#endif
