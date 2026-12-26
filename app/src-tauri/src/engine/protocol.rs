#![allow(dead_code)]

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// Wire format of the Engine Worker protocol (line-delimited JSON-RPC 2.0 over
/// stdio, one JSON object per line). The mock engine does not use these frames
/// directly yet, but the shapes are fixed here so the future stdio client and
/// the Python / Rust worker share the exact same contract.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RpcRequest {
    pub jsonrpc: String,
    pub id: u64,
    pub method: String,
    #[serde(default)]
    pub params: Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RpcError {
    pub code: i64,
    pub message: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub data: Option<Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RpcResponse {
    pub jsonrpc: String,
    pub id: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub result: Option<Value>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub error: Option<RpcError>,
}

/// Job event forwarded to the WebView as `engine://event`.
///
/// JSON shape examples:
///   {"event":"job.progress","job_id":"...","stage":"Generating motion","percent":42,"message":"..."}
///   {"event":"job.done","job_id":"...","result":{...}}
///   {"event":"job.error","job_id":"...","error":"..."}
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EngineEvent {
    pub event: String,
    pub job_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stage: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub percent: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub message: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub result: Option<Value>,
}

impl EngineEvent {
    pub fn progress(
        job_id: &str,
        stage: &str,
        percent: u32,
        message: Option<&str>,
    ) -> Self {
        Self {
            event: "job.progress".into(),
            job_id: job_id.to_string(),
            stage: Some(stage.to_string()),
            percent: Some(percent),
            message: message.map(|s| s.to_string()),
            error: None,
            result: None,
        }
    }

    pub fn done(job_id: &str, result: Option<Value>) -> Self {
        Self {
            event: "job.done".into(),
            job_id: job_id.to_string(),
            stage: None,
            percent: None,
            message: None,
            error: None,
            result,
        }
    }

    pub fn error(job_id: &str, error: &str) -> Self {
        Self {
            event: "job.error".into(),
            job_id: job_id.to_string(),
            stage: None,
            percent: None,
            message: None,
            error: Some(error.to_string()),
            result: None,
        }
    }
}

/// Canonical method names on the worker side.
pub const METHOD_STATUS: &str = "engine.status";
pub const METHOD_SPRITE_GENERATE: &str = "sprite.generate";
pub const METHOD_ANIMATE: &str = "solstice.animate";
pub const METHOD_JOB_CANCEL: &str = "job.cancel";
