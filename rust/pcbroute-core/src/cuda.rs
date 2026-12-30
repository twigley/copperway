//! The Nvidia driver layer: NVRTC and the CUDA driver API, through cudarc (libraries loaded at run time).

use std::ffi::{c_void, CStr, CString};
use std::ptr::null_mut;

use cudarc::driver::sys as cu;
use cudarc::nvrtc::{compile_ptx_with_opts, CompileOptions};

pub struct Cuda {
    ctx: cu::CUcontext,
    module: cu::CUmodule,
}

fn ok(r: cu::CUresult, what: &str) -> Result<(), String> {
    if r == cu::CUresult::CUDA_SUCCESS {
        Ok(())
    } else {
        Err(format!("{what}: {r:?}"))
    }
}

/// Compile the kernels to PTX for `arch` ("sm_86"). Needs NVRTC, but no GPU and no driver.
pub fn compile(src: &str, arch: &'static str) -> Result<String, String> {
    // fmad off: the Triton build runs without fused multiply-add, and the sums must round the same way
    let opts = CompileOptions { fmad: Some(false), arch: Some(arch), ..Default::default() };
    Ok(compile_ptx_with_opts(src, opts).map_err(|e| format!("NVRTC: {e:?}"))?.to_src())
}

impl Cuda {
    /// Compile `src` for GPU 0 and load it. Returns the driver and the architecture ("sm_86").
    pub fn new(src: &str) -> Result<(Cuda, String), String> {
        unsafe {
            ok(cu::cuInit(0), "cuInit")?;
            let mut dev: cu::CUdevice = 0;
            ok(cu::cuDeviceGet(&mut dev, 0), "cuDeviceGet")?;
            let (mut major, mut minor) = (0, 0);
            ok(cu::cuDeviceGetAttribute(&mut major, cu::CUdevice_attribute::CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR, dev), "major")?;
            ok(cu::cuDeviceGetAttribute(&mut minor, cu::CUdevice_attribute::CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MINOR, dev), "minor")?;
            let arch: &'static str = Box::leak(format!("sm_{major}{minor}").into_boxed_str());
            let ptx = compile(src, arch)?;
            let mut ctx: cu::CUcontext = null_mut();
            ok(cu::cuDevicePrimaryCtxRetain(&mut ctx, dev), "cuDevicePrimaryCtxRetain")?; // torch's context
            ok(cu::cuCtxSetCurrent(ctx), "cuCtxSetCurrent")?;
            // the module is never unloaded: keep its image as long, whether or not the driver makes a copy (as in hip.rs)
            let image: &'static CStr = Box::leak(CString::new(ptx).map_err(|e| e.to_string())?.into_boxed_c_str());
            let mut module: cu::CUmodule = null_mut();
            ok(cu::cuModuleLoadData(&mut module, image.as_ptr() as *const c_void), "cuModuleLoadData")?;
            Ok((Cuda { ctx, module }, arch.to_string()))
        }
    }

    pub fn function(&self, name: &str) -> Result<*mut c_void, String> {
        let mut f: cu::CUfunction = null_mut();
        let n = CString::new(name).unwrap();
        unsafe { ok(cu::cuModuleGetFunction(&mut f, self.module, n.as_ptr()), name)? };
        Ok(f as *mut c_void)
    }

    pub fn launch(&self, f: *mut c_void, g: [u32; 3], b: [u32; 3], stream: u64, args: &mut [*mut c_void]) -> Result<(), String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            let r = cu::cuLaunchKernel(f as cu::CUfunction, g[0], g[1], g[2], b[0], b[1], b[2], 0, stream as cu::CUstream,
                                       args.as_mut_ptr(), null_mut());
            ok(r, "cuLaunchKernel")
        }
    }

    /// Queue a copy of `n` bytes from the host. The driver has read them when this returns.
    pub fn write(&self, dst: u64, src: *const c_void, n: usize, stream: u64) -> Result<(), String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            ok(cu::cuMemcpyHtoDAsync_v2(dst, src, n, stream as cu::CUstream), "copy to the card")
        }
    }

    /// Queue a copy of `n` bytes on the card.
    pub fn copy(&self, dst: u64, src: u64, n: usize, stream: u64) -> Result<(), String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            ok(cu::cuMemcpyDtoDAsync_v2(dst, src, n, stream as cu::CUstream), "copy on the card")
        }
    }

    /// Queue `n` zero bytes.
    pub fn zero(&self, dst: u64, n: usize, stream: u64) -> Result<(), String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            ok(cu::cuMemsetD8Async(dst, 0, n, stream as cu::CUstream), "zeros")
        }
    }

    /// Copy `n` bytes to the host and wait for everything queued on the stream. The buffer is our own, and an error leaks
    /// it: the driver could still write to it later (as in hip.rs).
    pub fn read(&self, dst: *mut c_void, src: u64, n: usize, stream: u64) -> Result<(), String> {
        let buf: *mut [u8] = Box::into_raw(vec![0u8; n].into_boxed_slice());
        unsafe {
            ok(cu::cuMemcpyDtoHAsync_v2(buf as *mut c_void, src, n, stream as cu::CUstream), "copy")?;
            ok(cu::cuStreamSynchronize(stream as cu::CUstream), "sync")?;
            let done = Box::from_raw(buf); // the write is done: ours again, freed at the end
            std::ptr::copy_nonoverlapping(done.as_ptr(), dst as *mut u8, n);
        }
        Ok(())
    }
}

/// Page-locked room for what goes to the card: the driver takes it from there without a stop. Two halves, for two batches in turn.
pub struct Outbox {
    room: *mut u8,
    half: usize,
    at: usize,
    now: usize,
}
unsafe impl Send for Outbox {}

impl Cuda {
    pub fn outbox(&self, half: usize) -> Result<Outbox, String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            let mut room: *mut c_void = null_mut();
            ok(cu::cuMemHostAlloc(&mut room, 2 * half, 0), "cuMemHostAlloc")?; // (kept until the process ends)
            Ok(Outbox { room: room as *mut u8, half, at: 0, now: 0 })
        }
    }
}

impl Outbox {
    /// The next batch: its half is free, because the host waited for the card in the batch between.
    pub fn turn(&mut self) {
        (self.now, self.at) = (1 - self.now, 0);
    }

    /// Where the driver can read these bytes until the turn after the next; the bytes themselves if there is no room.
    pub fn keep(&mut self, src: *const u8, n: usize) -> *const u8 {
        if self.at + n > self.half {
            return src;
        }
        unsafe {
            let to = self.room.add(self.now * self.half + self.at);
            std::ptr::copy_nonoverlapping(src, to, n);
            self.at = (self.at + n).next_multiple_of(64);
            to
        }
    }
}

/// Small copies to the host that do not hold up the work: `post` queues one, `wait` waits for that one only. Two places, used in turn, of `size` int32 each.
pub struct Mail {
    ctx: cu::CUcontext,
    room: *mut i32, // page-locked
    pub size: usize,
    events: [cu::CUevent; 2],
}
unsafe impl Send for Mail {}

impl Cuda {
    pub fn mail(&self, size: usize) -> Result<Mail, String> {
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            let mut room: *mut c_void = null_mut();
            ok(cu::cuMemHostAlloc(&mut room, 8 * size, 0), "cuMemHostAlloc")?; // (kept until the process ends)
            let mut events: [cu::CUevent; 2] = [null_mut(); 2];
            for e in &mut events {
                ok(cu::cuEventCreate(e, 0), "cuEventCreate")?;
            }
            Ok(Mail { ctx: self.ctx, room: room as *mut i32, size, events })
        }
    }
}

impl Mail {
    pub fn post(&self, k: usize, src: u64, n: usize, stream: u64) -> Result<(), String> {
        assert!(k < 2 && n <= self.size);
        unsafe {
            ok(cu::cuCtxSetCurrent(self.ctx), "cuCtxSetCurrent")?;
            ok(cu::cuMemcpyDtoHAsync_v2(self.room.add(k * self.size) as *mut c_void, src, 4 * n, stream as cu::CUstream), "copy")?;
            ok(cu::cuEventRecord(self.events[k], stream as cu::CUstream), "cuEventRecord")
        }
    }

    pub fn wait(&self, k: usize, n: usize) -> Result<Vec<i32>, String> {
        assert!(k < 2 && n <= self.size);
        unsafe {
            ok(cu::cuEventSynchronize(self.events[k]), "cuEventSynchronize")?;
            Ok((0..n).map(|i| self.room.add(k * self.size + i).read_volatile()).collect())
        }
    }
}
