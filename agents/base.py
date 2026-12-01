"""BaseAgent — intent matching + optional LLM dispatch."""

import re
import logging
from agents.llm_provider import get_llm_provider, generate_response

log = logging.getLogger(__name__)


class BaseAgent:
    """Base class for all tool-specific agents.

    Subclasses must set:
        SYSTEM_PROMPT  — LLM system prompt describing the agent's role
        INTENTS        — dict mapping intent_name → (keywords_list, template_fn)

    Template functions receive (self, context) and return a response string.
    """

    SYSTEM_PROMPT = ""
    INTENTS = {}  # Populated by subclasses

    # Minimum keyword hits required to match an intent
    MIN_KEYWORD_HITS = 1

    def __init__(self):
        self._conversations = {}  # session_id → [{"role": ..., "content": ...}]

    # ── Public API ───────────────────────────────────────────────────

    def chat(self, session_id: str, message: str, tool_context: dict) -> dict:
        """Process a user message and return a response.

        Returns {"response": str, "mode": "rule_based"|"llm", "suggestions": list[str]}
        """
        history = self._conversations.setdefault(session_id, [])
        history.append({"role": "user", "content": message})

        # Try LLM first
        if get_llm_provider():
            try:
                context_block = self._format_context(tool_context)
                system = f"{self.SYSTEM_PROMPT}\n\n### Tool Results Context\n{context_block}"
                resp_text = generate_response(system, history[-10:])  # last 10 msgs
                history.append({"role": "assistant", "content": resp_text})
                return {
                    "response": resp_text,
                    "mode": "llm",
                    "suggestions": self._get_suggestions(message, tool_context),
                }
            except Exception as e:
                log.warning("LLM call failed, falling back to rule-based: %s", e)

        # Rule-based fallback
        intent, score = self._match_intent(message)
        if intent and score >= self.MIN_KEYWORD_HITS:
            template_fn = self.INTENTS[intent][1]
            resp_text = template_fn(self, tool_context)
        else:
            resp_text = self._fallback_response(message, tool_context)

        history.append({"role": "assistant", "content": resp_text})
        return {
            "response": resp_text,
            "mode": "rule_based",
            "suggestions": self._get_suggestions(message, tool_context),
        }

    def get_initial_summary(self, tool_context: dict) -> dict:
        """Auto-summary when chat opens. Override in subclasses."""
        return {
            "response": "I can help you understand these results. Ask me anything!",
            "mode": "rule_based",
            "suggestions": self._get_default_suggestions(),
        }

    def clear_history(self, session_id: str):
        """Wipe conversation for session."""
        self._conversations.pop(session_id, None)

    # ── Intent matching ──────────────────────────────────────────────

    def _match_intent(self, message: str) -> tuple:
        """Score each intent by keyword hits. Returns (intent_name, hits) or (None, 0).

        Uses prefix matching so 'alternatives' matches keyword 'alternative', etc.
        """
        words = set(re.findall(r'\w+', message.lower()))
        best_intent = None
        best_hits = 0

        for intent_name, (keywords, _) in self.INTENTS.items():
            kw_set = set(k.lower() for k in keywords)
            if not kw_set:
                continue
            hits = 0
            for word in words:
                for kw in kw_set:
                    if word == kw or word.startswith(kw) or kw.startswith(word):
                        hits += 1
                        break
            if hits > best_hits:
                best_hits = hits
                best_intent = intent_name

        return best_intent, best_hits

    # ── Helpers for subclasses ───────────────────────────────────────

    def _format_context(self, tool_context: dict) -> str:
        """Format tool results as text block for LLM context. Override for richer context."""
        if not tool_context:
            return "No tool results available."
        lines = []
        for k, v in tool_context.items():
            if isinstance(v, (dict, list)):
                import json
                lines.append(f"{k}: {json.dumps(v, default=str)[:2000]}")
            else:
                lines.append(f"{k}: {v}")
        return "\n".join(lines)

    def _fallback_response(self, message: str, tool_context: dict) -> str:
        """Response when no intent matches. Override in subclasses for tool-specific help."""
        available = list(self.INTENTS.keys())
        topics = ", ".join(available[:5])
        return (
            f"I can help with topics like: {topics}. "
            "Try asking about one of these, or rephrase your question."
        )

    def _get_suggestions(self, message: str, tool_context: dict) -> list:
        """Return contextual suggestion chips. Override in subclasses."""
        return self._get_default_suggestions()

    def _get_default_suggestions(self) -> list:
        """Return default suggestion chips based on available intents."""
        suggestions = []
        for intent_name, (keywords, _) in self.INTENTS.items():
            label = intent_name.replace('_', ' ').title()
            suggestions.append(label)
            if len(suggestions) >= 4:
                break
        return suggestions
