"""Rule-based response templates for the Comparison Agent."""


def tmpl_strengths(agent, ctx):
    """Vendor strengths summary."""
    vendors = ctx.get('vendors', [])
    if not vendors:
        return "No vendor data available."

    lines = ["**Vendor Strengths**", ""]
    for v in vendors:
        lines.append(f"**{v['product']}**")
        for s in v.get('strengths', []):
            lines.append(f"- {s}")
        lines.append("")
    return "\n".join(lines)


def tmpl_weaknesses(agent, ctx):
    """Vendor considerations."""
    vendors = ctx.get('vendors', [])
    if not vendors:
        return "No vendor data available."

    lines = ["**Areas for Consideration**", ""]
    for v in vendors:
        lines.append(f"**{v['product']}**")
        for w in v.get('weaknesses', []):
            lines.append(f"- {w}")
        lines.append("")
    return "\n".join(lines)


def tmpl_category_detail(agent, ctx):
    """Deep dive on a specific category."""
    categories = ctx.get('categories', [])
    vendors = ctx.get('vendors', [])
    if not categories:
        return "No category data available."

    lines = ["**Feature Categories**", ""]
    for cat in categories:
        lines.append(f"### {cat['name']}")
        if cat.get('description'):
            lines.append(f"_{cat['description']}_")
        lines.append("")

        for feat in cat.get('features', []):
            vendor_status = []
            for v in vendors:
                info = feat['vendors'].get(v['id'], {})
                status = "✓" if info.get('supported') else "—"
                detail = f" ({info['detail']})" if info.get('detail') else ""
                vendor_status.append(f"{v['product']}: {status}{detail}")
            lines.append(f"- **{feat['name']}**: {' | '.join(vendor_status)}")
        lines.append("")
    return "\n".join(lines)


def tmpl_feature_gaps(agent, ctx):
    """Where vendors differ (supported vs not)."""
    categories = ctx.get('categories', [])
    vendors = ctx.get('vendors', [])
    if not categories or not vendors:
        return "No comparison data available."

    lines = ["**Feature Gaps — Where Vendors Differ**", ""]
    gap_count = 0

    for cat in categories:
        cat_gaps = []
        for feat in cat.get('features', []):
            support = {}
            for v in vendors:
                info = feat['vendors'].get(v['id'], {})
                support[v['product']] = info.get('supported', False)

            if len(set(support.values())) > 1:
                supported = [name for name, s in support.items() if s]
                unsupported = [name for name, s in support.items() if not s]
                cat_gaps.append(f"- **{feat['name']}**: Supported by {', '.join(supported)} | Not by {', '.join(unsupported)}")
                gap_count += 1

        if cat_gaps:
            lines.append(f"**{cat['name']}**")
            lines.extend(cat_gaps)
            lines.append("")

    if gap_count == 0:
        lines.append("All vendors support the same features — no gaps found.")
    else:
        lines.append(f"**Total differentiating features: {gap_count}**")

    return "\n".join(lines)


def tmpl_overall_summary(agent, ctx):
    """Executive narrative summary."""
    vendors = ctx.get('vendors', [])
    total = ctx.get('total_features', 0)
    categories = ctx.get('categories', [])

    if not vendors:
        return "No comparison data available."

    lines = ["**Executive Summary**", ""]
    lines.append(f"Comparison of **{len(vendors)} vendors** across **{total} capabilities** in **{len(categories)} categories**.")
    lines.append("")

    for v in vendors:
        count = 0
        for cat in categories:
            for feat in cat.get('features', []):
                info = feat['vendors'].get(v['id'], {})
                if info.get('supported'):
                    count += 1
        pct = round(count / total * 100) if total else 0
        lines.append(f"- **{v['product']}**: {count}/{total} capabilities ({pct}%)")

    lines += [
        "",
        "See the detailed feature matrix for per-category breakdowns.",
    ]
    return "\n".join(lines)


def tmpl_migration(agent, ctx):
    """Migration considerations between vendors."""
    vendors = ctx.get('vendors', [])
    names = [v['product'] for v in vendors]

    lines = [
        "**Migration Considerations**",
        "",
        f"When migrating between {' and '.join(names)}, consider:",
        "",
        "1. **Configuration Compatibility**: SD-WAN policies and traffic rules need manual translation",
        "2. **Tunnel Migration**: Plan for parallel tunnel infrastructure during transition",
        "3. **Routing Protocols**: BGP/OSPF configurations may differ significantly",
        "4. **Security Policies**: Firewall rules and security profiles need recreation",
        "5. **Management Platform**: Training for the new management console",
        "6. **Phased Rollout**: Migrate site-by-site, starting with non-critical branches",
        "",
        "Recommended: Run both solutions in parallel during transition with a 30-60 day overlap.",
    ]
    return "\n".join(lines)


def tmpl_architecture_comparison(agent, ctx):
    """Architecture and deployment model comparison."""
    vendors = ctx.get('vendors', [])
    if not vendors:
        return "No vendor data available."

    lines = ["**Architecture Comparison**", ""]
    for v in vendors:
        lines.append(f"### {v['product']}")
        lines.append(f"- **Architecture**: {v.get('architecture', 'N/A')}")
        lines.append(f"- **Licensing**: {v.get('licensing', 'N/A')}")
        lines.append(f"- **Version**: {v.get('version', 'N/A')}")
        lines.append("")
    return "\n".join(lines)


def tmpl_coverage_analysis(agent, ctx):
    """Per-category coverage percentage analysis."""
    coverage = ctx.get('category_coverage', [])
    vendors = ctx.get('vendors', [])
    if not coverage or not vendors:
        return "No coverage data available."

    lines = ["**Category Coverage Analysis**", ""]
    header = "| Category | " + " | ".join(v['product'] for v in vendors) + " |"
    sep = "|---|" + "|".join("---:" for _ in vendors) + "|"
    lines.extend([header, sep])

    for cat in coverage:
        cells = []
        for v in vendors:
            vc = cat['vendors'].get(v['id'], {})
            cells.append(f"{vc.get('pct', 0)}%")
        lines.append(f"| {cat['name']} | {' | '.join(cells)} |")

    lines.append("")
    lines.append("Coverage = percentage of features supported in each category.")
    return "\n".join(lines)


def tmpl_licensing_comparison(agent, ctx):
    """Licensing model comparison."""
    vendors = ctx.get('vendors', [])
    if not vendors:
        return "No vendor data available."

    lines = ["**Licensing Model Comparison**", ""]
    for v in vendors:
        lines.append(f"### {v['product']}")
        lines.append(f"- **Model**: {v.get('licensing', 'N/A')}")
        lines.append(f"- **Vendor**: {v.get('vendor', 'N/A')}")
        lines.append("")
    lines.append("Contact each vendor for current pricing and bundling options.")
    return "\n".join(lines)


def tmpl_whats_new(agent, ctx):
    """Recent changelog and version updates."""
    vendors = ctx.get('vendors', [])
    if not vendors:
        return "No vendor data available."

    has_changelog = any(v.get('changelog') for v in vendors)
    if not has_changelog:
        return "No changelog data available for the compared vendors."

    lines = ["**What's New — Recent Updates**", ""]
    for v in vendors:
        changelog = v.get('changelog', [])
        if not changelog:
            continue
        lines.append(f"### {v['product']}")
        for entry in changelog:
            lines.append(f"**v{entry['version']}** ({entry['date']})")
            for change in entry.get('changes', []):
                lines.append(f"- {change}")
            lines.append("")
    return "\n".join(lines)
