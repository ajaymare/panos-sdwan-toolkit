"""Rule-based response templates for the Advisor Agent."""


def tmpl_why_recommendation(agent, ctx):
    """Explain why PAN-OS or Prisma was recommended."""
    rec = ctx.get('rec_label', 'N/A')
    summary = ctx.get('rec_summary', '')
    panos = ctx.get('panos_score', 0)
    prisma = ctx.get('prisma_score', 0)
    conf = ctx.get('confidence', 0)

    lines = [
        f"**Recommendation: {rec}**",
        "",
        summary,
        "",
        f"**Scores:** PAN-OS SD-WAN: {panos:.1f}/10  |  Prisma SD-WAN: {prisma:.1f}/10",
        f"**Confidence:** {conf:.0%}",
    ]
    return "\n".join(lines)


def tmpl_category_detail(agent, ctx):
    """Deep dive on scoring categories."""
    cats = ctx.get('category_scores', {})
    if not cats:
        return "No category scoring data available."

    lines = ["**Category Score Breakdown**", ""]
    for key, scores in cats.items():
        label = key.replace('_', ' ').title()
        lines.append(f"**{label}**")
        lines.append(f"- PAN-OS: {scores.get('panos', 0):.1f}  |  Prisma: {scores.get('prisma', 0):.1f}")
        if scores.get('rationale'):
            lines.append(f"- {scores['rationale']}")
        lines.append("")
    return "\n".join(lines)


def tmpl_feature_compare(agent, ctx):
    """PAN-OS vs Prisma feature comparison."""
    features = ctx.get('feature_comparison', [])
    if not features:
        return "No feature comparison data available."

    lines = [
        "**Feature Comparison: PAN-OS SD-WAN vs Prisma SD-WAN**",
        "",
        "| Feature | PAN-OS | Prisma | Advantage |",
        "|---------|--------|--------|-----------|",
    ]
    for f in features:
        lines.append(f"| {f['feature']} | {f['panos']} | {f['prisma']} | {f['advantage']} |")

    return "\n".join(lines)


def tmpl_next_steps(agent, ctx):
    """Implementation next steps."""
    steps = ctx.get('next_steps', [])
    if not steps:
        return "No next steps data available."

    lines = ["**Recommended Next Steps**", ""]
    for i, step in enumerate(steps, 1):
        lines.append(f"{i}. {step}")
    return "\n".join(lines)


def tmpl_what_if(agent, ctx):
    """What inputs would change the recommendation."""
    rec = ctx.get('recommendation', '')
    inputs = ctx.get('inputs', {})

    lines = [
        "**What Would Change the Recommendation?**",
        "",
        f"Current recommendation: **{ctx.get('rec_label', 'N/A')}**",
        "",
        "Key factors that could shift the recommendation:",
        "",
    ]
    if rec == 'panos':
        lines += [
            "- **Fewer branches (< 10)**: Prisma becomes more cost-effective at small scale",
            "- **Cloud-first strategy**: If workloads are primarily in public cloud",
            "- **No existing Palo Alto investment**: Removes the integration advantage",
            "- **Managed service preference**: Prisma's SaaS model may be preferred",
        ]
    else:
        lines += [
            "- **Existing PA firewalls**: Strong integration with current infrastructure",
            "- **Full NGFW at branch**: Need for on-prem security inspection",
            "- **Complex routing needs**: Advanced BGP/OSPF requirements",
            "- **Large scale (100+ sites)**: Hardware appliance economics improve",
        ]

    lines += [
        "",
        "Your current inputs:",
        f"- Existing PA: {inputs.get('existing_pa', 'N/A')}",
        f"- Branches: {inputs.get('branch_count', 'N/A')}",
        f"- Security: {inputs.get('security', 'N/A')}",
        f"- WAN Architecture: {inputs.get('wan_architecture', 'N/A')}",
        f"- IT Staffing: {inputs.get('it_staffing', 'N/A')}",
        f"- Budget Model: {inputs.get('budget_model', 'N/A')}",
    ]
    return "\n".join(lines)


def tmpl_both_products(agent, ctx):
    """When to consider both platforms."""
    return "\n".join([
        "**When to Consider Both PAN-OS SD-WAN and Prisma SD-WAN**",
        "",
        "Some organizations deploy both products for different use cases:",
        "",
        "- **PAN-OS SD-WAN** for large campus/DC hubs with full NGFW + SD-WAN",
        "- **Prisma SD-WAN** for lightweight branches via cloud-managed ION devices",
        "",
        "**Hybrid scenarios:**",
        "- Large enterprise with mixed site types (campus + retail)",
        "- Migration path: start with Prisma for new sites, keep PAN-OS at existing",
        "- Regional requirements: on-prem security in some regions, cloud in others",
        "",
        "Contact your Palo Alto Networks account team for hybrid architecture guidance.",
    ])


def tmpl_tco_analysis(agent, ctx):
    """TCO breakdown narrative."""
    tco = ctx.get('tco_indicators')
    if not tco:
        return "No TCO data available. Complete the advisor wizard to generate cost indicators."

    lines = [
        "**Total Cost of Ownership — Directional Analysis**",
        "",
        "*Note: These are directional indicators, not dollar estimates.*",
        "",
    ]

    panos_model = tco.get('panos_model', {})
    prisma_model = tco.get('prisma_model', {})

    lines.append("**PAN-OS SD-WAN Cost Model (CapEx-Heavy):**")
    for key, val in panos_model.items():
        lines.append(f"- {key.replace('_', ' ').title()}: {val}")
    lines.append("")

    lines.append("**Prisma SD-WAN Cost Model (OpEx-Heavy):**")
    for key, val in prisma_model.items():
        lines.append(f"- {key.replace('_', ' ').title()}: {val}")
    lines.append("")

    lines.append("**Cost Horizon:**")
    for period in ['year1', 'year3', 'year5']:
        info = tco.get(period, {})
        label = period.replace('year', 'Year ')
        adv = info.get('advantage', 'neutral')
        adv_text = 'PAN-OS' if adv == 'panos' else ('Prisma' if adv == 'prisma' else 'Even')
        lines.append(f"- {label}: Advantage → **{adv_text}**")

    return "\n".join(lines)


def tmpl_risk_assessment(agent, ctx):
    """Risk discussion."""
    risks = ctx.get('risk_assessment')
    if not risks:
        return "No risk assessment data available. Complete the advisor wizard to generate risk analysis."

    risk_list = risks if isinstance(risks, list) else risks.get('risks', [])
    lines = ["**Risk Assessment**", ""]

    for risk in risk_list:
        if not isinstance(risk, dict):
            continue
        severity = risk.get('severity', 'medium').upper()
        lines.append(f"**[{severity}] {risk.get('category', 'General')}**")
        lines.append(f"- {risk.get('description', '')}")
        if risk.get('panos_mitigation'):
            lines.append(f"- PAN-OS mitigation: {risk['panos_mitigation']}")
        if risk.get('prisma_mitigation'):
            lines.append(f"- Prisma mitigation: {risk['prisma_mitigation']}")
        lines.append("")

    return "\n".join(lines)


def tmpl_implementation_plan(agent, ctx):
    """Timeline discussion."""
    timeline = ctx.get('implementation_timeline')
    if not timeline:
        return "No implementation timeline available. Complete the advisor wizard to generate a roadmap."

    phases = timeline if isinstance(timeline, list) else timeline.get('phases', [timeline])
    lines = ["**Implementation Roadmap**", ""]

    for phase in phases:
        if not isinstance(phase, dict):
            continue
        name = phase.get('name', phase.get('phase', ''))
        duration = phase.get('duration', '')
        lines.append(f"### {name} ({duration})")

        for act in phase.get('activities', []):
            lines.append(f"- {act}")

        milestones = phase.get('milestones', [])
        if milestones:
            lines.append("**Milestones:**")
            for ms in milestones:
                lines.append(f"- ✓ {ms}")
        lines.append("")

    return "\n".join(lines)


def tmpl_compliance(agent, ctx):
    """Compliance alignment discussion."""
    compliance = ctx.get('compliance_alignment')
    if not compliance:
        return "No compliance data available. Select a compliance framework in the advisor wizard."

    framework = ctx.get('inputs', {}).get('compliance', 'N/A').upper()
    lines = [f"**Compliance Alignment — {framework}**", ""]

    if isinstance(compliance, list):
        for item in compliance:
            if not isinstance(item, dict):
                continue
            req = item.get('requirement', item.get('area', ''))
            lines.append(f"**{req}**")
            panos = item.get('panos_alignment', item.get('panos', ''))
            prisma = item.get('prisma_alignment', item.get('prisma', ''))
            if panos:
                lines.append(f"- PAN-OS: {panos}")
            if prisma:
                lines.append(f"- Prisma: {prisma}")
            lines.append("")
    elif isinstance(compliance, dict):
        for key, value in compliance.items():
            lines.append(f"- **{key.replace('_', ' ').title()}**: {value}")

    return "\n".join(lines)
