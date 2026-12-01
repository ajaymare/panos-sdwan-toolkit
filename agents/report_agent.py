"""Config Report AI Agent."""

from agents.base import BaseAgent
from agents.templates.report import (
    tmpl_maturity, tmpl_gaps, tmpl_category, tmpl_recommendation,
    tmpl_panorama, tmpl_feature_detail, tmpl_compare_configs,
)


class ReportAgent(BaseAgent):
    SYSTEM_PROMPT = (
        "You are a PAN-OS SD-WAN configuration analyst. "
        "You help users understand their SD-WAN deployment maturity, "
        "identify feature gaps, and prioritize remediation steps. "
        "You can explain Panorama-managed features, compare multiple configs, "
        "and provide category-specific analysis. Use the parsed configuration data "
        "to give specific, actionable advice."
    )

    INTENTS = {
        'maturity': (
            ['maturity', 'level', 'score', 'rating', 'deployment', 'health', 'status', 'grade'],
            tmpl_maturity,
        ),
        'gaps': (
            ['gap', 'gaps', 'missing', 'disabled', 'not', 'configured', 'lacking', 'absent'],
            tmpl_gaps,
        ),
        'category': (
            ['category', 'categories', 'breakdown', 'section', 'group', 'area'],
            tmpl_category,
        ),
        'recommendation': (
            ['recommend', 'recommendation', 'fix', 'improve', 'remediate', 'priority', 'action', 'next'],
            tmpl_recommendation,
        ),
        'panorama': (
            ['panorama', 'managed', 'centralized', 'central', 'template', 'device', 'group'],
            tmpl_panorama,
        ),
        'feature_detail': (
            ['feature', 'detail', 'specific', 'status', 'enabled', 'list', 'all', 'features'],
            tmpl_feature_detail,
        ),
        'compare_configs': (
            ['compare', 'comparison', 'difference', 'differ', 'versus', 'configs', 'devices', 'both'],
            tmpl_compare_configs,
        ),
    }

    def get_initial_summary(self, ctx):
        scorer = ctx.get('scorer', {})
        configs = ctx.get('configs_data', [])

        lines = []
        if scorer:
            level = scorer.get('maturity_level', 'N/A')
            enabled = scorer.get('enabled_count', 0)
            total = scorer.get('total_features', 38)
            lines.append(f"**Deployment Maturity: {level}** — {enabled}/{total} features enabled")

        if configs:
            lines.append(f"**Configs analyzed:** {len(configs)}")
            for cfg in configs:
                lines.append(f"- {cfg.get('device_name', 'Unknown')}")

        if not lines:
            lines.append("Configuration analysis complete. Ask me about your deployment!")

        lines.append("")
        lines.append("I can explain gaps, maturity level, or provide recommendations.")

        return {
            "response": "\n".join(lines),
            "mode": "rule_based",
            "suggestions": self._get_suggestions(None, ctx),
        }

    def _get_suggestions(self, message, ctx):
        suggestions = ["Maturity level", "Feature gaps"]
        configs = ctx.get('configs_data', [])
        if configs and len(configs) > 1:
            suggestions.append("Compare configs")
        else:
            suggestions.append("Recommendations")
        scorer = ctx.get('scorer', {})
        if scorer.get('panorama_managed_features'):
            suggestions.append("Panorama features")
        else:
            suggestions.append("Category breakdown")
        return suggestions[:4]
