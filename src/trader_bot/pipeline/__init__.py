"""Pipeline live layer — Phase 4 module 19.

Orchestrateur final qui wire broker (modules 15+16) + state (18) +
scheduler (17) + strategy Phase 3a/3b en mode PAPER_TRADING uniquement.

Per ``docs/briefs/brief_pipeline_live_v1_0.md`` v1.0 + Strategist lock
v1.1 §6.1 (approche hybride : L1 Friday signal eval via strategy.*
direct, L2 daily cycle via run_backtest 1-day-window fallback
exit_engine direct, L3 _pending_order_from_trade_record ABANDONNÉ,
L4 brief §3.2 step 6 réécrit).

⚠️ Round 3 livraison = ACCEPTANCE READY CANDIDATE. Audit follow-up
obligatoire avant DEC-020 (pattern Trilogy Bucket A runner.py
Phase 3b). Document ``docs/audits/audit_pipeline_live.md``.
"""

from __future__ import annotations

from trader_bot.pipeline.live import (
    CycleResult,
    CycleStatus,
    CycleType,
    LivePipeline,
    LivePipelineConfig,
    LivePipelineError,
    OperatingMode,
    ReconcileReport,
    ReconcileSeverity,
)
from trader_bot.pipeline.signal_eval_production import (
    SignalEvalError,
    production_signal_eval,
)

__all__ = [
    "CycleResult",
    "CycleStatus",
    "CycleType",
    "LivePipeline",
    "LivePipelineConfig",
    "LivePipelineError",
    "OperatingMode",
    "ReconcileReport",
    "ReconcileSeverity",
    "SignalEvalError",
    "production_signal_eval",
]
