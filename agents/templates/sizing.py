"""Rule-based response templates for the Sizing Agent."""


def tmpl_why_model(agent, ctx):
    """Explain why a specific model was recommended."""
    parts = []
    for role in ('hub', 'branch'):
        r = ctx.get(role, {})
        if not r:
            continue
        model = r.get('model', 'N/A')
        rationale = r.get('rationale', [])
        parts.append(f"**{role.title()} — {model}**")
        for line in rationale:
            parts.append(f"- {line}")
        specs = r.get('specs', {})
        if specs:
            parts.append(f"- Throughput: {specs.get('ipsec_vpn_throughput', 'N/A')}")
            parts.append(f"- Max tunnels: {specs.get('max_tunnels', 'N/A')}")
            parts.append(f"- Sessions: {specs.get('sessions', 'N/A')}")
        parts.append("")
    return "\n".join(parts) if parts else "No model recommendation data available."


def tmpl_tunnels(agent, ctx):
    """Explain tunnel calculation."""
    tc = ctx.get('tunnel_calc', {})
    if not tc:
        return "No tunnel calculation data available."
    lines = [
        "**Tunnel Calculation Breakdown**",
        "",
        f"- Topology: **{tc.get('topology', 'N/A')}**",
        f"- Tunnels per branch: **{tc.get('tunnels_per_branch', 0)}**",
        f"  - Private tunnels: {tc.get('branch_private_tunnels', 0)}",
        f"  - Public tunnels: {tc.get('branch_public_tunnels', 0)}",
    ]
    if tc.get('branch_to_branch_tunnels', 0) > 0:
        lines.append(f"  - Branch-to-branch: {tc['branch_to_branch_tunnels']}")
    lines += [
        f"- Tunnels per hub: **{tc.get('tunnels_per_hub', 0)}**",
        f"  - Private tunnels: {tc.get('hub_private_tunnels', 0)}",
        f"  - Public tunnels: {tc.get('hub_public_tunnels', 0)}",
        f"- **Total tunnels across network: {tc.get('total_tunnels', 0)}**",
    ]
    return "\n".join(lines)


def tmpl_alternatives(agent, ctx):
    """Show alternative model options."""
    parts = []
    for role in ('hub', 'branch'):
        options = ctx.get(f'{role}_options', [])
        if not options:
            continue
        parts.append(f"**{role.title()} Options:**")
        rec_model = ctx.get(role, {}).get('model', '')
        for opt in options:
            marker = " (recommended)" if opt.get('model') == rec_model else ""
            specs = opt.get('specs', {})
            parts.append(
                f"- **{opt['model']}**{marker} — "
                f"IPSec: {specs.get('ipsec_vpn_throughput', 'N/A')}, "
                f"Tunnels: {specs.get('max_tunnels', 'N/A')}, "
                f"Sessions: {specs.get('sessions', 'N/A')}"
            )
        parts.append("")

    if ctx.get('hub_virtual'):
        hv = ctx['hub_virtual']
        parts.append(f"**Virtual Hub Option:** {hv['model']}")
        specs = hv.get('specs', {})
        parts.append(f"- IPSec: {specs.get('ipsec_vpn_throughput', 'N/A')}")
        parts.append(f"- Tunnels: {specs.get('max_tunnels', 'N/A')}")

    return "\n".join(parts) if parts else "No alternative options data available."


def tmpl_headroom(agent, ctx):
    """Explain capacity headroom."""
    parts = ["**Capacity Headroom Analysis**", ""]
    for role in ('hub', 'branch'):
        r = ctx.get(role, {})
        if not r:
            continue
        specs = r.get('specs', {})
        inputs = r.get('inputs', {})
        model = r.get('model', 'N/A')

        bw_req = inputs.get('bandwidth_mbps', 0)
        tun_req = inputs.get('tunnels', 0)
        bw_cap = specs.get('ipsec_vpn_throughput', 'N/A')
        tun_cap = specs.get('max_tunnels', 'N/A')

        parts.append(f"**{role.title()} — {model}**")
        parts.append(f"- Bandwidth: {bw_req} Mbps required vs {bw_cap} capacity")
        parts.append(f"- Tunnels: {tun_req} required vs {tun_cap} capacity")
        parts.append("")

    parts.append("Recommended headroom is 30-40% for growth and burst traffic.")
    return "\n".join(parts)


def tmpl_security_impact(agent, ctx):
    """Explain how security features affect throughput."""
    sf = ctx.get('security_features', {})
    if not sf:
        return "No security feature data available."

    enabled = [k.replace('_', ' ').title() for k, v in sf.items() if v]
    disabled = [k.replace('_', ' ').title() for k, v in sf.items() if not v]

    lines = [
        "**Security Features & Throughput Impact**",
        "",
        "Each security feature reduces effective throughput:",
        "- **Threat Prevention**: ~40-60% reduction (IPS/IDS inspection)",
        "- **SSL Decryption**: ~60-70% reduction (decrypt/re-encrypt overhead)",
        "- **URL Filtering**: ~5-10% reduction (URL lookup)",
        "- **WildFire**: ~5-10% reduction (file forwarding)",
        "- **DNS Security**: ~2-5% reduction (DNS query inspection)",
        "",
    ]
    if enabled:
        lines.append(f"**Enabled:** {', '.join(enabled)}")
    if disabled:
        lines.append(f"**Not enabled:** {', '.join(disabled)}")
        lines.append("")
        lines.append("Enabling additional features may require a higher-capacity model.")
    return "\n".join(lines)


def tmpl_bom(agent, ctx):
    """Full bill of materials."""
    summary = ctx.get('summary', {})
    licensing = ctx.get('licensing', [])
    if not summary:
        return "No BOM data available."

    lines = [
        "**Bill of Materials**",
        "",
        f"| Component | Details |",
        f"|-----------|---------|",
        f"| Topology | {summary.get('topology', 'N/A')} |",
        f"| Total Devices | {summary.get('total_devices', 0)} |",
        f"| Hub Devices | {summary.get('hub_devices', 0)} |",
        f"| Branch Devices | {summary.get('branch_devices', 0)} |",
        f"| Hub HA | {'Yes' if summary.get('hub_ha') else 'No'} |",
        f"| Branch HA Sites | {summary.get('branch_ha_count', 0)} |",
    ]
    if summary.get('vm_series'):
        lines.append(f"| VM-Series Hub | Yes |")

    if licensing:
        lines += ["", "**Licensing:**"]
        for lic in licensing:
            lines.append(f"- {lic.get('item', 'N/A')}: {lic.get('quantity', '')} × {lic.get('sku', '')}")

    return "\n".join(lines)


def tmpl_ha(agent, ctx):
    """High availability considerations."""
    summary = ctx.get('summary', {})
    lines = [
        "**High Availability Considerations**",
        "",
        f"- Hub HA: **{'Enabled' if summary.get('hub_ha') else 'Not enabled'}**",
        f"- Branch HA sites: **{summary.get('branch_ha_count', 0)}** of {summary.get('num_branches', 0)}",
        "",
        "**Hub HA** is recommended for production deployments to ensure branch connectivity.",
        "Hub HA doubles the hub device count but provides seamless failover.",
        "",
        "**Branch HA** is typically deployed at critical sites.",
        "Consider HA for branches with revenue-impacting applications.",
    ]
    return "\n".join(lines)


def tmpl_vm_vs_hw(agent, ctx):
    """VM-Series vs hardware tradeoffs."""
    has_vm = ctx.get('vm_series', False)
    hv = ctx.get('hub_virtual')

    lines = [
        "**VM-Series vs Hardware Appliance**",
        "",
        "| Factor | Hardware | VM-Series |",
        "|--------|----------|-----------|",
        "| Throughput | Higher, dedicated ASICs | Software-based, depends on vCPUs |",
        "| Deployment | Rack-and-stack | Deploy on any hypervisor/cloud |",
        "| Scaling | Buy new hardware | Add vCPUs or instances |",
        "| Cost | CapEx upfront | OpEx, flexible licensing |",
        "| Best for | High-throughput hubs | Cloud hubs, elastic scaling |",
        "",
    ]
    if has_vm and hv:
        lines.append(f"Your configuration includes a **VM-Series hub option: {hv['model']}**")
    elif not has_vm:
        lines.append("VM-Series was not selected for this sizing. Enable it to see virtual hub options.")

    return "\n".join(lines)
