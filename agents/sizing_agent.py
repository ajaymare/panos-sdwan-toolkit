"""Sizing Calculator AI Agent."""

from agents.base import BaseAgent
from agents.templates.sizing import (
    tmpl_why_model, tmpl_tunnels, tmpl_alternatives, tmpl_headroom,
    tmpl_security_impact, tmpl_bom, tmpl_ha, tmpl_vm_vs_hw,
)


class SizingAgent(BaseAgent):
    SYSTEM_PROMPT = (
        "You are an SD-WAN sizing expert for Palo Alto Networks. "
        "You help users understand their SD-WAN device sizing results including "
        "model recommendations, tunnel calculations, security feature impact on throughput, "
        "high availability options, and bill of materials. "
        "Use the tool results context to provide specific, data-driven answers. "
        "Reference actual model numbers, throughput values, and tunnel counts from the results."
    )

    INTENTS = {
        'why_model': (
            ['why', 'model', 'recommend', 'chosen', 'selected', 'pick', 'which', 'device', 'appliance'],
            tmpl_why_model,
        ),
        'tunnels': (
            ['tunnel', 'tunnels', 'ipsec', 'vpn', 'calculation', 'how', 'many', 'count'],
            tmpl_tunnels,
        ),
        'alternatives': (
            ['alternative', 'alternatives', 'other', 'options', 'different', 'instead', 'compare', 'models', 'choices'],
            tmpl_alternatives,
        ),
        'headroom': (
            ['headroom', 'capacity', 'overhead', 'growth', 'room', 'utilization', 'buffer'],
            tmpl_headroom,
        ),
        'security_impact': (
            ['security', 'throughput', 'impact', 'threat', 'ssl', 'decrypt', 'performance', 'reduction'],
            tmpl_security_impact,
        ),
        'bom': (
            ['bom', 'bill', 'materials', 'license', 'licensing', 'cost', 'quantity', 'sku', 'order'],
            tmpl_bom,
        ),
        'ha': (
            ['ha', 'high', 'availability', 'redundancy', 'failover', 'active', 'passive', 'cluster'],
            tmpl_ha,
        ),
        'vm_vs_hw': (
            ['vm', 'virtual', 'hardware', 'cloud', 'hypervisor', 'series', 'appliance', 'software'],
            tmpl_vm_vs_hw,
        ),
    }

    def get_initial_summary(self, ctx):
        hub = ctx.get('hub', {})
        branch = ctx.get('branch', {})
        tc = ctx.get('tunnel_calc', {})
        summary = ctx.get('summary', {})

        lines = ["Here's a quick overview of your sizing results:", ""]

        if hub:
            lines.append(f"**Hub:** {hub.get('model', 'N/A')} × {hub.get('device_count', 1)}")
        if branch:
            lines.append(f"**Branch:** {branch.get('model', 'N/A')} × {branch.get('device_count', 1)}")
        if tc:
            lines.append(f"**Tunnels:** {tc.get('total_tunnels', 0)} total ({tc.get('topology', '')})")
        if summary:
            lines.append(f"**Total devices:** {summary.get('total_devices', 0)}")

        lines.append("")
        lines.append("Ask me anything about these results!")

        suggestions = self._get_suggestions(None, ctx)
        return {"response": "\n".join(lines), "mode": "rule_based", "suggestions": suggestions}

    def _get_suggestions(self, message, ctx):
        suggestions = ["Why this model?", "Tunnel breakdown"]
        sf = ctx.get('security_features', {})
        if sf and not sf.get('ssl_decryption'):
            suggestions.append("SSL decryption impact?")
        else:
            suggestions.append("Security impact")
        if ctx.get('hub_options'):
            suggestions.append("Show alternatives")
        else:
            suggestions.append("HA considerations")
        return suggestions[:4]
