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
    pub asset_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub status: Option<String>,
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
            asset_id: None,
            status: None,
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
            asset_id: None,
            status: None,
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
            asset_id: None,
            status: None,
            error: Some(error.to_string()),
            result: None,
        }
    }
}

/// Canonical method names on the worker side.
pub const METHOD_STATUS: &str = "engine.status";
pub const METHOD_SPRITE_GENERATE: &str = "sprite.generate";
pub const METHOD_PACK_PLAN: &str = "pack.plan";
pub const METHOD_PACK_GENERATE: &str = "pack.generate";
pub const METHOD_ANIMATE: &str = "solstice.animate";
pub const METHOD_TURNAROUND: &str = "solstice.turnaround";
pub const METHOD_EXPRESSION: &str = "solstice.expression";
pub const METHOD_MOTION_PLAN: &str = "motion.plan";
pub const METHOD_COPYANIM_ANIMATE: &str = "copyanim.animate";
pub const METHOD_JOB_CANCEL: &str = "job.cancel";

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn progress_event_roundtrips_optional_pack_asset_fields() {
        let raw = json!({
            "event": "job.progress",
            "job_id": "p1",
            "stage": "Generating pack",
            "percent": 18,
            "message": "ranger done",
            "asset_id": "ranger",
            "status": "done"
        });
        let event: EngineEvent = serde_json::from_value(raw).unwrap();
        assert_eq!(event.asset_id.as_deref(), Some("ranger"));
        assert_eq!(event.status.as_deref(), Some("done"));
        let out = serde_json::to_value(&event).unwrap();
        assert_eq!(out["asset_id"], "ranger");
        assert_eq!(out["status"], "done");

        let legacy = json!({
            "event": "job.progress",
            "job_id": "p1",
            "stage": "Generating motion",
            "percent": 42
        });
        let legacy_event: EngineEvent = serde_json::from_value(legacy).unwrap();
        assert!(legacy_event.asset_id.is_none());
        assert!(legacy_event.status.is_none());
        let out = serde_json::to_value(&legacy_event).unwrap();
        assert!(out.get("asset_id").is_none());
    }
}
