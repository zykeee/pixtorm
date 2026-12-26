pub mod protocol;
pub mod worker;

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub use protocol::EngineEvent;

/// Error returned by an EngineClient call. The `code` mirrors JSON-RPC error
/// codes/messages the real worker will send back.
#[derive(Debug, Clone)]
pub struct EngineError {
    pub code: String,
    pub message: String,
}

impl EngineError {
    pub fn new(code: &str, message: impl Into<String>) -> Self {
        Self {
            code: code.to_string(),
            message: message.into(),
        }
    }
}

impl std::fmt::Display for EngineError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}: {}", self.code, self.message)
    }
}

impl std::error::Error for EngineError {}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModelSlot {
    pub slot: String,
    pub id: String,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EngineStatus {
    pub connected: bool,
    pub kind: String,
    pub label: String,
    pub version: String,
    pub protocol: String,
    pub transport: String,
    pub models: Vec<ModelSlot>,
    pub notes: String,
}

/// Sink used by EngineClient implementations to push `job.*` notifications.
pub type EventSink<'a> = &'a (dyn Fn(EngineEvent) + Send + Sync);

/// Transport-agnostic engine boundary.
///
/// `StdioWorkerClient` implements this trait: `call` writes one line-delimited
/// JSON-RPC request to the worker's stdin, reads notifications on a background
/// thread and forwards them through `emit`, then resolves the matching response
/// by `id`. Everything above this trait (Tauri commands, frontend EngineClient)
/// stays unchanged.
pub trait EngineClient: Send + Sync {
    fn status(&self) -> EngineStatus;

    /// Blocking request/response call. Should be invoked from a blocking
    /// thread (Tauri commands use `spawn_blocking`).
    fn call(&self, method: &str, params: Value, emit: EventSink<'_>) -> Result<Value, EngineError>;

    /// Request cancellation of an in-flight job (`job.cancel {job_id}`).
    fn cancel(&self, job_id: &str) -> bool;
}
