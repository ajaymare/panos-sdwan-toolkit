"""SD-WAN Advisor AI Agent."""

from agents.base import BaseAgent
from agents.templates.advisor import (
    tmpl_why_recommendation, tmpl_category_detail,
    tmpl_feature_compare, tmpl_next_steps, tmpl_what_if, tmpl_both_products,
)


class AdvisorAgent(BaseAgent):
    SYSTEM_PROMPT = (
        "You are a Palo Alto Networks SD-WAN product advisor. "
        "You help users understand whether PAN-OS SD-WAN or Prisma SD-WAN is right for them "
        "based on their specific requirements. You can explain scoring categories, "
        "competitive positioning against other vendors, feature comparisons, "
        "and next steps. Use the tool results to give specific, data-driven advice."
    )

    INTENTS = {
        'why_recommendation': (
            ['why', 'recommend', 'panos', 'prisma', 'which', 'better', 'chose', 'result', 'score'],
            tmpl_why_recommendation,
        ),
        'category_detail': (
            ['category', 'categories', 'scoring', 'breakdown', 'investment', 'security', 'management', 'scale'],
            tmpl_category_detail,
        ),
        'feature_compare': (
            ['feature', 'features', 'compare', 'comparison', 'difference', 'capabilities', 'matrix'],
            tmpl_feature_compare,
        ),
        'next_steps': (
            ['next', 'steps', 'implementation', 'deploy', 'start', 'action', 'plan', 'roadmap'],
            tmpl_next_steps,
        ),
        'what_if': (
            ['what', 'if', 'change', 'different', 'scenario', 'would', 'inputs', 'adjust'],
            tmpl_what_if,
        ),
        'both_products': (
            ['both', 'hybrid', 'together', 'combine', 'dual', 'mixed', 'two'],
            tmpl_both_products,
        ),
    }

    def get_initial_summary(self, ctx):
        rec = ctx.get('rec_label', 'N/A')
        panos = ctx.get('panos_score', 0)
        prisma = ctx.get('prisma_score', 0)
        conf = ctx.get('confidence', 0)

        lines = [
            f"**Recommendation: {rec}**",
            f"PAN-OS: {panos:.1f}/10  |  Prisma: {prisma:.1f}/10  |  Confidence: {conf:.0%}",
            "",
            "I can explain the reasoning, compare features, or discuss alternatives.",
        ]
        return {
            "response": "\n".join(lines),
            "mode": "rule_based",
            "suggestions": self._get_suggestions(None, ctx),
        }

    def _get_suggestions(self, message, ctx):
        suggestions = ["Why this recommendation?", "Category breakdown", "Feature comparison", "Next steps"]
        return suggestions[:4]
