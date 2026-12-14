"""Confidence-based routing on top of an intent model.

The classifier never takes an action by itself: it only decides which handler should see
the message. Below the confidence threshold the message falls back to the RAG path, which is
the safest general handler (it answers only from documents and can abstain).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from enterprisemind.intent.dataset import LABELS
from enterprisemind.observability.tracing import span

ROUTES = {
    "knowledge_question": "rag",
    "it_troubleshooting": "rag",  # IT agent arrives in Phase 6; until then, troubleshooting docs
    "it_action": "it_agent",  # Phase 6; until then RAG explains the procedure
    "hr_action": "hr_agent",  # Phase 6; until then RAG explains the procedure
    "escalation": "human",
    "smalltalk": "smalltalk",
    "out_of_scope": "decline",
}
FALLBACK_ROUTE = "rag"

SMALLTALK_REPLY = (
    "Hi! I can answer questions about company policies and IT procedures, with citations to "
    "the source documents. What would you like to know?"
)
DECLINE_REPLY = (
    "I can only help with questions about the company's policies, IT and HR procedures. "
    "That request is outside what I can answer."
)
ESCALATION_NOTE = (
    "This may need a person. If anyone is in danger, contact emergency services first. "
    "For misconduct, harassment, security incidents or urgent HR issues, use the reporting "
    "channels below or contact HR directly."
)


@dataclass
class IntentResult:
    label: str
    confidence: float
    route: str
    low_confidence: bool
    escalation_flag: bool = False  # p(escalation) above the safety floor, even if not top
    probabilities: dict[str, float] = field(default_factory=dict)
    model: str = ""
    latency_ms: float = 0.0


SHORT_CIRCUIT = {"smalltalk", "decline"}


class IntentRouter:
    """Thresholds (chosen on dev, D-030):
    * below ``threshold`` → fall back to RAG;
    * routes that skip retrieval entirely (smalltalk, decline) need ``shortcircuit_threshold``,
      because a wrong short-circuit leaves the user with no help at all;
    * ``escalation_floor``: if p(escalation) reaches it, flag the message so the reply carries
      the escalation notice, even when another label wins. A false flag only adds a notice.
    """

    def __init__(
        self,
        model,
        threshold: float = 0.5,
        shortcircuit_threshold: float = 0.6,
        escalation_floor: float = 0.15,
    ) -> None:
        self.model = model
        self.threshold = threshold
        self.shortcircuit_threshold = shortcircuit_threshold
        self.escalation_floor = escalation_floor

    def classify(self, text: str) -> IntentResult:
        t0 = time.perf_counter()
        with span("intent.classify", model=self.model.name) as s:
            proba = self.model.predict_proba([text])[0]
        i = int(proba.argmax())
        label, conf = LABELS[i], float(proba[i])
        low = conf < self.threshold
        route = FALLBACK_ROUTE if low else ROUTES[label]
        if route in SHORT_CIRCUIT and conf < self.shortcircuit_threshold:
            route = FALLBACK_ROUTE
        p_esc = float(proba[LABELS.index("escalation")])
        s.set(label=label, confidence=round(conf, 4), route=route)
        return IntentResult(
            label=label,
            confidence=round(conf, 4),
            route=route,
            low_confidence=low,
            escalation_flag=route == "human" or p_esc >= self.escalation_floor,
            probabilities={lab: round(float(p), 4) for lab, p in zip(LABELS, proba, strict=True)},
            model=self.model.name,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )
