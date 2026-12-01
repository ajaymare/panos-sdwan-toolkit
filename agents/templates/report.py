"""Rule-based response templates for the Report Agent."""


def tmpl_maturity(agent, ctx):
    """Explain deployment maturity level."""
    scorer = ctx.get('scorer', {})
    if not scorer:
        return "No scoring data available."

    level = scorer.get('maturity_level', 'N/A')
    score = scorer.get('overall_score', 0)
    total = scorer.get('total_features', 38)
    enabled = scorer.get('enabled_count', 0)

    lines = [
        f"**Deployment Maturity: {level}**",
        "",
        f"Your SD-WAN deployment scored **{score}** with **{enabled}/{total}** features enabled.",
        "",
    ]
    if level == 'Basic':
        lines += [
            "A **Basic** deployment has foundational SD-WAN configured but is missing key features.",
            "Focus on enabling core SD-WAN capabilities like path quality profiles and traffic distribution.",
        ]
    elif level == 'Advanced':
        lines += [
            "An **Advanced** deployment has solid SD-WAN coverage with room for optimization.",
            "Consider enabling advanced features like link remediation, sub-second failover, and SaaS monitoring.",
        ]
    else:
        lines += [
            "A **Full** deployment leverages most SD-WAN capabilities.",
            "Review remaining gaps for optimization opportunities.",
        ]
    return "\n".join(lines)


def tmpl_gaps(agent, ctx):
    """What's missing and why it matters."""
    scorer = ctx.get('scorer', {})
    gaps = scorer.get('gaps', [])

    if not gaps:
        return "No feature gaps detected — your deployment is fully configured!"

    lines = ["**Feature Gaps**", ""]
    for gap in gaps[:10]:
        lines.append(f"- **{gap.get('feature', 'N/A')}** ({gap.get('category', '')})")
        if gap.get('impact'):
            lines.append(f"  Impact: {gap['impact']}")
    if len(gaps) > 10:
        lines.append(f"  ...and {len(gaps) - 10} more gaps")

    return "\n".join(lines)


def tmpl_category(agent, ctx):
    """Category-specific analysis."""
    scorer = ctx.get('scorer', {})
    categories = scorer.get('category_scores', {})

    if not categories:
        return "No category score data available."

    lines = ["**Category Breakdown**", ""]
    for cat_name, info in categories.items():
        enabled = info.get('enabled', 0)
        total = info.get('total', 0)
        pct = round(enabled / total * 100) if total else 0
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        lines.append(f"**{cat_name}**: {enabled}/{total} ({pct}%) {bar}")

    return "\n".join(lines)


def tmpl_recommendation(agent, ctx):
    """Prioritized remediation steps."""
    scorer = ctx.get('scorer', {})
    recs = scorer.get('recommendations', [])

    if not recs:
        return "No specific recommendations — your deployment looks good!"

    lines = ["**Prioritized Recommendations**", ""]
    for i, rec in enumerate(recs[:8], 1):
        priority = rec.get('priority', 'Medium')
        lines.append(f"{i}. **[{priority}]** {rec.get('text', '')}")
        if rec.get('impact'):
            lines.append(f"   _{rec['impact']}_")

    return "\n".join(lines)


def tmpl_panorama(agent, ctx):
    """Panorama-managed features explanation."""
    scorer = ctx.get('scorer', {})
    pano_features = scorer.get('panorama_managed_features', [])

    lines = [
        "**Panorama-Managed Features**",
        "",
        "Some SD-WAN features are configured at the Panorama level, not on individual firewalls.",
        "These include SD-WAN policies, interface profiles, path quality profiles, and VPN topology.",
        "",
    ]
    if pano_features:
        lines.append(f"**{len(pano_features)} features managed by Panorama:**")
        for f in pano_features:
            lines.append(f"- {f}")
        lines.append("")
        lines.append("Upload the Panorama config alongside the NGFW config for a complete view.")
    else:
        lines.append("No Panorama-managed features detected in this configuration.")

    return "\n".join(lines)


def tmpl_feature_detail(agent, ctx):
    """Deep dive on specific feature status."""
    configs = ctx.get('configs_data', [])
    if not configs:
        return "No parsed configuration data available."

    lines = ["**Feature Status Summary**", ""]
    for cfg in configs:
        device = cfg.get('device_name', 'Unknown')
        lines.append(f"**Device: {device}**")
        results = cfg.get('results', [])
        enabled = [r for r in results if r.get('enabled')]
        disabled = [r for r in results if not r.get('enabled')]
        lines.append(f"- Enabled: {len(enabled)} features")
        lines.append(f"- Not configured: {len(disabled)} features")
        lines.append("")

    return "\n".join(lines)


def tmpl_compare_configs(agent, ctx):
    """Differences between uploaded configs."""
    configs = ctx.get('configs_data', [])
    if not configs or len(configs) < 2:
        return "Upload multiple configurations to see a comparison."

    lines = ["**Configuration Comparison**", ""]
    all_features = set()
    per_device = {}

    for cfg in configs:
        device = cfg.get('device_name', 'Unknown')
        per_device[device] = {}
        for r in cfg.get('results', []):
            fname = r.get('feature_name', '')
            all_features.add(fname)
            per_device[device][fname] = r.get('enabled', False)

    devices = list(per_device.keys())
    lines.append(f"Comparing: {' vs '.join(devices)}")
    lines.append("")

    diffs = []
    for feat in sorted(all_features):
        statuses = [per_device[d].get(feat, False) for d in devices]
        if len(set(statuses)) > 1:
            status_strs = []
            for d, s in zip(devices, statuses):
                status_strs.append(f"{d}: {'✓' if s else '✗'}")
            diffs.append(f"- **{feat}**: {' | '.join(status_strs)}")

    if diffs:
        lines.append(f"**{len(diffs)} differences found:**")
        lines.extend(diffs)
    else:
        lines.append("No differences found — configurations match!")

    return "\n".join(lines)
