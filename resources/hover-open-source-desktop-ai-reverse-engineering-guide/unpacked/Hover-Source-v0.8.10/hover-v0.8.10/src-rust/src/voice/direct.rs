//! A direct microphone belongs to one live local call. The widget can only
//! read it for that call, with the existing OS grant and explicit opt-in.
use super::*;
use base64::{engine::general_purpose::STANDARD, Engine};
use std::{ffi::c_void, ptr::NonNull, time::Instant};

extern "C" {
    fn hv_direct_permission() -> bool;
    fn hv_direct_start(rate: *mut u32) -> *mut c_void;
    fn hv_direct_read(session: *mut c_void, samples: *mut i16, capacity: u32) -> i32;
    fn hv_direct_end(session: *mut c_void);
}

pub(super) struct Input {
    source: NonNull<c_void>,
    last_read: Instant,
}
// The owned engine is accessed serially under the call mutex. The audio
// thread writes to a separate bounded buffer and never accesses Rust memory.
unsafe impl Send for Input {}
impl Drop for Input {
    fn drop(&mut self) {
        // SAFETY: start returns a retained handle, released once here.
        unsafe { hv_direct_end(self.source.as_ptr()) }
    }
}

impl Voice {
    pub(crate) async fn direct_permission(&self, rt: &Runtime) -> Result<Value> {
        let prefs = rt.preferences();
        ensure!(
            prefs.direct_mic
                && prefs.mic.is_empty()
                && prefs.voice != Speech::Text
                && !prefs.local_only
                && self.call.lock().unwrap().is_none(),
            "Select Direct input before starting a new call"
        );
        // SAFETY: no borrowed state crosses the FFI or the blocking task.
        // Permission alone never starts a device or the voice provider.
        let allowed = tokio::task::spawn_blocking(|| unsafe { hv_direct_permission() }).await?;
        Ok(json!(allowed))
    }
    pub(crate) async fn start_direct(&self, rt: &Runtime, id: &str) -> Result<Value> {
        let prefs = rt.preferences();
        ensure!(
            self.current(id) && prefs.direct_mic && prefs.mic.is_empty(),
            "Direct input needs an active call and the system default microphone"
        );
        let (input, rate) = tokio::task::spawn_blocking(|| -> Result<_> {
            let mut rate = 0;
            // SAFETY: rate is out-only for the duration of the call.
            let source = NonNull::new(unsafe { hv_direct_start(&mut rate) }).context(
                "Direct microphone unavailable. Check the input or switch off Direct input.",
            )?;
            Ok((
                Input {
                    source,
                    last_read: Instant::now(),
                },
                rate,
            ))
        })
        .await??;
        {
            let mut active = self.call.lock().unwrap();
            let call = active
                .as_mut()
                .filter(|c| c.id == id && c.direct.is_none())
                .context("This call cannot open a second microphone")?;
            call.direct = Some(input);
        }
        // A crashed or suspended webview cannot leave capture running.
        let weak = Arc::downgrade(&self.call);
        let key = id.to_string();
        tokio::spawn(async move {
            loop {
                tokio::time::sleep(Duration::from_secs(1)).await;
                let Some(state) = weak.upgrade() else { break };
                let mut active = state.lock().unwrap();
                let Some(c) = active.as_mut().filter(|c| c.id == key) else {
                    break;
                };
                if c.direct
                    .as_ref()
                    .is_none_or(|input| input.last_read.elapsed() > Duration::from_secs(3))
                {
                    c.direct.take();
                    c.life.cancel();
                    if c.send.is_none() {
                        active.take();
                    }
                    break;
                }
            }
        });
        Ok(json!({"rate":rate}))
    }
    pub(crate) fn pull_direct(&self, id: &str, muted: bool) -> Result<Value> {
        let mut active = self.call.lock().unwrap();
        let input = active
            .as_mut()
            .filter(|c| c.id == id)
            .and_then(|c| c.direct.as_mut())
            .context("Direct input closed")?;
        let mut samples = [0i16; 16384];
        // SAFETY: the handle is pinned by this guard. The capacity matches the array.
        let count = unsafe {
            hv_direct_read(
                input.source.as_ptr(),
                samples.as_mut_ptr(),
                samples.len() as u32,
            )
        };
        ensure!(
            count >= 0 && count as usize <= samples.len(),
            "Microphone disconnected"
        );
        input.last_read = Instant::now();
        if count == 0 || muted {
            return Ok(Value::Null);
        }
        let bytes: Vec<_> = samples[..count as usize]
            .iter()
            .flat_map(|s| s.to_le_bytes())
            .collect();
        Ok(json!(STANDARD.encode(bytes)))
    }
}
