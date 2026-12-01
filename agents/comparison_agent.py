"""Vendor Comparison AI Agent."""

from agents.base import BaseAgent
from agents.templates.comparison import (
    tmpl_strengths, tmpl_weaknesses, tmpl_category_detail,
    tmpl_feature_gaps, tmpl_overall_summary, tmpl_migration,
    tmpl_architecture_comparison, tmpl_coverage_analysis,
    tmpl_licensing_comparison, tmpl_whats_new,
)


class ComparisonAgent(BaseAgent):
    SYSTEM_PROMPT = (
        "You are an SD-WAN vendor comparison expert. "
        "You help users understand how different SD-WAN vendors compare "
        "across features, strengths, weaknesses, and migration considerations. "
        "Use the comparison results to provide specific, balanced analysis. "
        "Present facts without bias toward any vendor."
    )

    INTENTS = {
        'strengths': (
            ['strength', 'strengths', 'advantage', 'good', 'best', 'strong', 'pro', 'pros'],
            tmpl_strengths,
        ),
        'weaknesses': (
            ['weakness', 'weaknesses', 'consideration', 'concern', 'gap', 'lacking', 'con', 'cons', 'issue'],
            tmpl_weaknesses,
        ),
        'category_detail': (
            ['category', 'detail', 'deep', 'dive', 'specific', 'features', 'list', 'all'],
            tmpl_category_detail,
        ),
        'feature_gaps': (
            ['gap', 'gaps', 'differ', 'difference', 'unique', 'only', 'exclusive', 'missing'],
            tmpl_feature_gaps,
        ),
        'overall_summary': (
            ['summary', 'executive', 'overview', 'overall', 'high', 'level', 'compare', 'total'],
            tmpl_overall_summary,
        ),
        'migration': (
            ['migration', 'migrate', 'switch', 'transition', 'move', 'replace', 'change', 'from'],
            tmpl_migration,
        ),
        'architecture': (
            ['architecture', 'deployment', 'model', 'design', 'topology', 'platform'],
            tmpl_architecture_comparison,
        ),
        'coverage': (
            ['coverage', 'percentage', 'score', 'category', 'how much', 'percent'],
            tmpl_coverage_analysis,
        ),
        'licensing': (
            ['licensing', 'license', 'cost', 'pricing', 'subscription', 'capex', 'opex', 'bundle'],
            tmpl_licensing_comparison,
        ),
        'whats_new': (
            ['new', 'update', 'updates', 'changelog', 'release', 'version', 'latest', 'recent'],
            tmpl_whats_new,
        ),
    }

    def get_initial_summary(self, ctx):
        vendors = ctx.get('vendors', [])
        total = ctx.get('total_features', 0)
        categories = ctx.get('categories', [])

        vendor_names = [v['vendor'] for v in vendors]
        lines = [
            f"**Comparing {' vs '.join(vendor_names)}**",
            f"Evaluated across {total} capabilities in {len(categories)} categories.",
            "",
        ]
        for v in vendors:
            count = 0
            for cat in categories:
                for feat in cat.get('features', []):
                    if feat['vendors'].get(v['id'], {}).get('supported'):
                        count += 1
            pct = round(count / total * 100) if total else 0
            lines.append(f"- {v['vendor']}: {count}/{total} ({pct}%)")

        lines.append("")
        lines.append("Ask me about strengths, gaps, or specific categories!")

        return {
            "response": "\n".join(lines),
            "mode": "rule_based",
            "suggestions": self._get_suggestions(None, ctx),
        }

    def _get_suggestions(self, message, ctx):
        return ["Feature gaps", "Vendor strengths", "Executive summary", "Migration tips", "Architecture comparison", "Coverage analysis", "What's new", "Licensing models"]
