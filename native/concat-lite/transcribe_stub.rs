// CS lightweight Android profile: transcription is delegated to CS backend services.
use concat_core::Halt;
use concat_host::AppDirs;
use serde::{Deserialize, Serialize};

use crate::words::Word;
use crate::{DownloadProgress, JobStage};

/// A model entry retained for API compatibility; the lightweight profile offers none.
#[derive(Serialize, Clone, Debug)]
#[serde(rename_all = "camelCase")]
pub struct ModelStatus {
    pub id: String,
    pub label: String,
    pub blurb: String,
    pub english_only: bool,
    pub size_bytes: u64,
    pub downloaded: bool,
}

/// Empty model inventory for the lightweight Android profile.
#[derive(Serialize, Clone, Debug)]
#[serde(rename_all = "camelCase")]
pub struct TranscriberStatus {
    pub models_dir: String,
    pub models: Vec<ModelStatus>,
}

/// A transcription request, kept wire-compatible with the full Concat API.
#[derive(Serialize, Deserialize, Clone, Debug)]
#[serde(rename_all = "camelCase")]
pub struct TranscribeRequest {
    pub path: String,
    pub audio_stream: Option<u32>,
    pub source_start: f64,
    pub window: f64,
    pub model_id: String,
    #[serde(default)]
    pub language: Option<String>,
    #[serde(default)]
    pub speech: Option<Vec<(f64, f64)>>,
}

/// A caption segment, kept compatible with Concat's word-layout pipeline.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Segment {
    pub start: f64,
    pub end: f64,
    pub text: String,
    #[serde(default)]
    pub words: Vec<Word>,
}

/// Whether a model is English-only. No local transcription models are shipped in this profile.
pub fn english_only(_id: &str) -> bool {
    false
}

/// Explicitly unavailable local transcriber; CS backend owns transcription and caption analysis.
pub struct Transcriber;

impl Transcriber {
    pub fn new() -> Self {
        Self
    }

    pub fn cancel(&self) {}

    pub fn status(dirs: &AppDirs) -> Result<TranscriberStatus, String> {
        Ok(TranscriberStatus {
            models_dir: dirs.data.join("whisper-models").to_string_lossy().into_owned(),
            models: Vec::new(),
        })
    }

    pub fn transcribe<F>(
        &self,
        _dirs: &AppDirs,
        _request: &TranscribeRequest,
        _progress: F,
    ) -> Result<Vec<Segment>, Halt>
    where
        F: FnMut(JobStage),
    {
        Err("Local transcription is excluded from the lightweight Android engine; use CS backend services.".into())
    }

    pub fn download_model<F>(
        &self,
        _dirs: &AppDirs,
        _id: &str,
        _progress: F,
    ) -> Result<(), Halt>
    where
        F: FnMut(DownloadProgress),
    {
        Err("Local transcription models are not included in the lightweight Android engine.".into())
    }

    pub fn delete_model(&self, _dirs: &AppDirs, _id: &str) -> Result<(), String> {
        Err("Local transcription models are not included in the lightweight Android engine.".to_owned())
    }
}
