"""Read-only intelligence layer: deterministic briefs/reviews, optional Claude narrative, and ML research."""
from .config import DEFAULT_LLM_MODEL, IntelligenceSettings, load_intelligence_settings
from .llm import AnthropicLLM, LLMError, LLMRefusal, llm_available
from .ml import (
    LogisticModel,
    ModelRegistry,
    evaluate_model,
    generate_signals,
    render_ml_report,
    render_walk_forward_report,
    select_confidence_threshold,
    train_and_evaluate,
    train_model,
    walk_forward,
    write_ml_summary_csv,
    write_walk_forward_csv,
)
from .service import IntelligenceService
from .store import IntelligenceStore

__all__ = [
    "AnthropicLLM",
    "DEFAULT_LLM_MODEL",
    "IntelligenceService",
    "IntelligenceSettings",
    "IntelligenceStore",
    "LLMError",
    "LLMRefusal",
    "LogisticModel",
    "ModelRegistry",
    "evaluate_model",
    "generate_signals",
    "llm_available",
    "load_intelligence_settings",
    "render_ml_report",
    "render_walk_forward_report",
    "select_confidence_threshold",
    "train_and_evaluate",
    "train_model",
    "walk_forward",
    "write_ml_summary_csv",
    "write_walk_forward_csv",
]
