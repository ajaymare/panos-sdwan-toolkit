"""Generate HTML dashboard fragment for SD-WAN Advisor results."""
from __future__ import annotations

from html import escape

from .engine import CATEGORIES


def generate_advisor_dashboard(result: dict) -> str:
    """Generate the SD-WAN Advisor results dashboard HTML fragment."""
    rec = result['recommendation']
    rec_label = result['rec_label']
    rec_summary = result['rec_summary']
    confidence = result['confidence']
    panos_score = result['panos_score']
    prisma_score = result['prisma_score']
    category_scores = result['category_scores']
    feature_comparison = result['feature_comparison']
    next_steps = result['next_steps']
    inputs = result['inputs']

    html = '<div class="sizing-dashboard">'

    # --- 1. Input Summary Banner ---
    html += _section_input_summary(inputs)

    # --- 2. Recommendation Banner ---
    html += _section_recommendation(rec, rec_label, rec_summary, confidence, panos_score, prisma_score)

    # --- 3. Executive Narrative ---
    html += _section_executive_narrative(result)

    # --- 4. Scoring Breakdown ---
    html += _section_scoring(category_scores)

    # --- 5. Architecture Overview ---
    html += _section_architecture(result)

    # --- 6. TCO Comparison ---
    html += _section_tco(result)

    # --- 7. Feature Comparison ---
    html += _section_feature_comparison(feature_comparison)

    # --- 8. Implementation Timeline ---
    html += _section_timeline(result)

    # --- 9. Risk Assessment ---
    html += _section_risk_assessment(result)

    # --- 10. Success Metrics ---
    html += _section_success_metrics(result)

    # --- 11. Compliance Alignment ---
    html += _section_compliance(result)

    # --- 12. Next Steps ---
    html += _section_next_steps(next_steps)

    html += '</div>'
    return html


# ── Section builders ──────────────────────────────────────────

def _section_input_summary(inputs):
    existing_labels = {'yes_panorama': 'Yes — Panorama', 'yes_scm': 'Yes — SCM', 'no': 'No'}
    security_labels = {'full_ngfw': 'Full NGFW', 'cloud_delivered': 'Cloud Security', 'basic': 'Basic Firewall'}
    mgmt_labels = {'on_prem': 'On-Premises', 'cloud': 'Cloud-Managed', 'no_preference': 'No Preference'}
    wan_labels = {'mpls_only': 'MPLS Only', 'hybrid_mpls_internet': 'Hybrid', 'internet_only': 'Internet Only', 'lte_5g': 'LTE/5G'}
    staff_labels = {'large_dedicated': 'Dedicated Team', 'small_team': 'Small Team', 'outsourced': 'Outsourced', 'msp': 'MSP'}

    priorities = inputs.get('priorities', [])

    return f'''
    <div class="sizing-summary-banner">
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{escape(existing_labels.get(inputs.get("existing_pa", "no"), "N/A"))}</div>
            <div class="sizing-summary-label">Existing PA</div>
        </div>
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{escape(inputs.get("branch_count", "N/A"))}</div>
            <div class="sizing-summary-label">Branch Sites</div>
        </div>
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{escape(inputs.get("hub_count", "N/A"))}</div>
            <div class="sizing-summary-label">Hub Sites</div>
        </div>
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{escape(wan_labels.get(inputs.get("wan_architecture", ""), "N/A"))}</div>
            <div class="sizing-summary-label">WAN Type</div>
        </div>
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{escape(staff_labels.get(inputs.get("it_staffing", ""), "N/A"))}</div>
            <div class="sizing-summary-label">IT Staffing</div>
        </div>
        <div class="sizing-summary-item">
            <div class="sizing-summary-value">{len(priorities)}</div>
            <div class="sizing-summary-label">Priorities</div>
        </div>
    </div>
    '''


def _section_recommendation(rec, rec_label, rec_summary, confidence, panos_score, prisma_score):
    if rec == 'panos':
        banner_bg = 'linear-gradient(135deg, #fa582d 0%, #e8451c 100%)'
        banner_icon = '&#128737;'
    else:
        banner_bg = 'linear-gradient(135deg, #00c0a3 0%, #008f7a 100%)'
        banner_icon = '&#9729;'

    confidence_pct = int(confidence * 100)

    return f'''
    <div class="advisor-rec-banner" style="background: {banner_bg};">
        <div class="advisor-rec-header">
            <span class="advisor-rec-icon">{banner_icon}</span>
            <div>
                <div class="advisor-rec-title">Recommended: {escape(rec_label)}</div>
                <div class="advisor-rec-confidence">Confidence: {confidence_pct}%</div>
            </div>
        </div>
        <div class="advisor-rec-summary">{escape(rec_summary)}</div>
        <div class="advisor-score-overview">
            <div class="advisor-score-pill advisor-score-panos">
                PAN-OS SD-WAN: <strong>{panos_score:.0f}</strong>/100
            </div>
            <div class="advisor-score-pill advisor-score-prisma">
                Prisma SD-WAN: <strong>{prisma_score:.0f}</strong>/100
            </div>
        </div>
    </div>
    '''


def _section_executive_narrative(result):
    narrative = result.get('executive_narrative', '')
    if not narrative:
        return ''
    paragraphs = narrative.split('\n\n')
    body = ''.join(f'<p style="margin:0 0 12px 0;line-height:1.7;">{escape(p.strip())}</p>' for p in paragraphs if p.strip())
    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:linear-gradient(135deg,#1a3a5c 0%,#2c5282 100%);">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128221;</span>
                <span>Executive Analysis</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:20px;font-size:13px;color:#374151;">
            {body}
        </div>
    </div>
    '''


def _section_scoring(category_scores):
    html = '''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#1a3a5c;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128200;</span>
                <span>Scoring Breakdown</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:16px;">
    '''
    for key, label, weight in CATEGORIES:
        cs = category_scores[key]
        panos_val = cs['panos']
        prisma_val = cs['prisma']
        rationale = cs.get('rationale', '')
        panos_width = int(panos_val * 10)
        prisma_width = int(prisma_val * 10)

        html += f'''
            <div class="advisor-score-row">
                <div class="advisor-score-label">
                    <strong>{escape(label)}</strong>
                    <span class="advisor-weight-badge">x{weight}</span>
                </div>
                <div class="advisor-score-bars">
                    <div class="advisor-bar-row">
                        <span class="advisor-bar-label">PAN-OS</span>
                        <div class="advisor-bar-track">
                            <div class="advisor-bar-fill advisor-bar-panos" style="width:{panos_width}%;"></div>
                        </div>
                        <span class="advisor-bar-value">{panos_val:.0f}</span>
                    </div>
                    <div class="advisor-bar-row">
                        <span class="advisor-bar-label">Prisma</span>
                        <div class="advisor-bar-track">
                            <div class="advisor-bar-fill advisor-bar-prisma" style="width:{prisma_width}%;"></div>
                        </div>
                        <span class="advisor-bar-value">{prisma_val:.0f}</span>
                    </div>
                </div>
                <div class="advisor-score-rationale">{escape(rationale)}</div>
            </div>
        '''
    html += '</div></div>'
    return html


def _section_architecture(result):
    arch = result.get('architecture_overview')
    if not arch:
        return ''
    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#2c5282;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#127959;</span>
                <span>Recommended Architecture</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:20px;">
            <div class="advisor-arch-grid">
                <div class="advisor-arch-item">
                    <div class="advisor-arch-icon">&#128225;</div>
                    <div class="advisor-arch-label">Topology</div>
                    <div class="advisor-arch-value">{escape(arch.get('topology', ''))}</div>
                </div>
                <div class="advisor-arch-item">
                    <div class="advisor-arch-icon">&#128274;</div>
                    <div class="advisor-arch-label">Security Model</div>
                    <div class="advisor-arch-value">{escape(arch.get('security_model', ''))}</div>
                </div>
                <div class="advisor-arch-item">
                    <div class="advisor-arch-icon">&#9881;</div>
                    <div class="advisor-arch-label">Management Plane</div>
                    <div class="advisor-arch-value">{escape(arch.get('management_plane', ''))}</div>
                </div>
                <div class="advisor-arch-item">
                    <div class="advisor-arch-icon">&#128640;</div>
                    <div class="advisor-arch-label">Data Plane</div>
                    <div class="advisor-arch-value">{escape(arch.get('data_plane', ''))}</div>
                </div>
            </div>
        </div>
    </div>
    '''


def _section_tco(result):
    tco = result.get('tco_indicators')
    if not tco:
        return ''

    panos_model = tco.get('panos_model', {})
    prisma_model = tco.get('prisma_model', {})

    def _cost_items(model):
        return ''.join(
            f'<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #f0f0f0;">'
            f'<span>{escape(k)}</span><span style="font-weight:600;">{escape(v)}</span></div>'
            for k, v in model.items()
        )

    horizon_rows = ''
    for period in ['year1', 'year3', 'year5']:
        label = period.replace('year', 'Year ')
        adv = tco.get(period, {})
        winner = adv.get('advantage', '-')
        badge_color = '#fa582d' if winner == 'PAN-OS' else '#00c0a3' if winner == 'Prisma' else '#9ca3af'
        horizon_rows += f'''
        <tr>
            <td style="font-weight:600;">{escape(label)}</td>
            <td>{escape(adv.get('panos', ''))}</td>
            <td>{escape(adv.get('prisma', ''))}</td>
            <td><span style="background:{badge_color};color:#fff;padding:2px 8px;border-radius:4px;font-size:11px;">{escape(winner)}</span></td>
        </tr>'''

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#1a3a5c;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128176;</span>
                <span>TCO Comparison (Directional Indicators)</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:20px;">
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:20px;">
                <div style="border:1px solid #fed7aa;border-radius:8px;padding:16px;">
                    <div style="font-weight:700;color:#fa582d;margin-bottom:12px;font-size:14px;">PAN-OS SD-WAN (CapEx Model)</div>
                    {_cost_items(panos_model)}
                </div>
                <div style="border:1px solid #a7f3d0;border-radius:8px;padding:16px;">
                    <div style="font-weight:700;color:#00c0a3;margin-bottom:12px;font-size:14px;">Prisma SD-WAN (OpEx Model)</div>
                    {_cost_items(prisma_model)}
                </div>
            </div>
            <table class="sizing-table" style="margin:0;">
                <thead><tr><th>Horizon</th><th>PAN-OS</th><th>Prisma</th><th>Advantage</th></tr></thead>
                <tbody>{horizon_rows}</tbody>
            </table>
            <div style="margin-top:12px;font-size:11px;color:#9ca3af;font-style:italic;">
                These are directional cost indicators, not exact dollar amounts. Actual pricing depends on specific models, licensing tiers, and negotiated discounts.
            </div>
        </div>
    </div>
    '''


def _section_feature_comparison(feature_comparison):
    html = '''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#1a3a5c;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128203;</span>
                <span>Feature Comparison</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:0;">
            <table class="sizing-table" style="margin:0;">
                <thead><tr><th>Feature</th><th>PAN-OS SD-WAN</th><th>Prisma SD-WAN</th></tr></thead>
                <tbody>
    '''
    for feat in feature_comparison:
        advantage = feat.get('advantage', 'neutral')
        panos_style = 'background:#fff3e6;font-weight:600;' if advantage == 'panos' else ''
        prisma_style = 'background:#e6f9f5;font-weight:600;' if advantage == 'prisma' else ''
        html += f'''<tr>
            <td><strong>{escape(feat["feature"])}</strong></td>
            <td style="{panos_style}">{escape(feat["panos"])}</td>
            <td style="{prisma_style}">{escape(feat["prisma"])}</td>
        </tr>'''
    html += '</tbody></table></div></div>'
    return html


def _section_timeline(result):
    timeline = result.get('implementation_timeline')
    if not timeline:
        return ''

    phases_html = ''
    colors = ['#2563eb', '#7c3aed', '#059669', '#d97706']
    for i, phase in enumerate(timeline):
        color = colors[i % len(colors)]
        activities = ''.join(f'<li style="margin:2px 0;">{escape(a)}</li>' for a in phase.get('activities', []))
        milestones = ''.join(
            f'<span style="display:inline-block;background:#f3f4f6;border-radius:4px;padding:2px 8px;margin:2px 4px 2px 0;font-size:11px;">{escape(m)}</span>'
            for m in phase.get('milestones', [])
        )
        phases_html += f'''
        <div class="advisor-timeline-phase" style="border-left:3px solid {color};padding-left:16px;margin-bottom:16px;">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                <span style="background:{color};color:#fff;border-radius:50%;width:24px;height:24px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;">{i+1}</span>
                <strong style="font-size:14px;">{escape(phase.get('name', ''))}</strong>
                <span style="color:#6b7280;font-size:12px;">({escape(phase.get('duration', ''))})</span>
            </div>
            <ul style="margin:0 0 8px 16px;padding:0;font-size:13px;color:#374151;">{activities}</ul>
            <div>{milestones}</div>
        </div>'''

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#1e3a5f;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128197;</span>
                <span>Implementation Roadmap</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:20px;">
            {phases_html}
        </div>
    </div>
    '''


def _section_risk_assessment(result):
    risks = result.get('risk_assessment')
    if not risks:
        return ''

    severity_colors = {'high': '#dc2626', 'medium': '#d97706', 'low': '#059669'}
    cards = ''
    for risk in risks:
        sev = risk.get('severity', 'medium')
        color = severity_colors.get(sev, '#6b7280')
        cards += f'''
        <div style="border:1px solid #e5e7eb;border-radius:8px;padding:14px;margin-bottom:10px;">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                <span style="background:{color};color:#fff;padding:1px 8px;border-radius:4px;font-size:11px;font-weight:600;text-transform:uppercase;">{escape(sev)}</span>
                <strong style="font-size:13px;">{escape(risk.get('category', ''))}</strong>
            </div>
            <p style="margin:0 0 10px 0;font-size:13px;color:#4b5563;">{escape(risk.get('description', ''))}</p>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;font-size:12px;">
                <div style="background:#fff7ed;border-radius:6px;padding:8px;">
                    <div style="font-weight:600;color:#fa582d;margin-bottom:4px;">PAN-OS Mitigation</div>
                    <div style="color:#374151;">{escape(risk.get('panos_mitigation', ''))}</div>
                </div>
                <div style="background:#ecfdf5;border-radius:6px;padding:8px;">
                    <div style="font-weight:600;color:#00c0a3;margin-bottom:4px;">Prisma Mitigation</div>
                    <div style="color:#374151;">{escape(risk.get('prisma_mitigation', ''))}</div>
                </div>
            </div>
        </div>'''

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#7f1d1d;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#9888;</span>
                <span>Risk Assessment</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:16px;">
            {cards}
        </div>
    </div>
    '''


def _section_success_metrics(result):
    metrics = result.get('success_metrics')
    if not metrics:
        return ''

    cards = ''
    icons = ['&#128200;', '&#9989;', '&#128176;', '&#128640;', '&#128274;']
    for i, m in enumerate(metrics):
        icon = icons[i % len(icons)]
        cards += f'''
        <div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:8px;padding:14px;text-align:center;">
            <div style="font-size:22px;margin-bottom:6px;">{icon}</div>
            <div style="font-weight:700;font-size:13px;color:#1f2937;margin-bottom:4px;">{escape(m.get('metric', ''))}</div>
            <div style="font-size:18px;font-weight:700;color:#2563eb;margin-bottom:4px;">{escape(m.get('target', ''))}</div>
            <div style="font-size:11px;color:#6b7280;">{escape(m.get('measurement', ''))}</div>
        </div>'''

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#1e40af;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#127919;</span>
                <span>Success Metrics & KPIs</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:16px;">
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;">
                {cards}
            </div>
        </div>
    </div>
    '''


def _section_compliance(result):
    compliance = result.get('compliance_alignment')
    if not compliance:
        return ''

    framework = compliance.get('framework', '')
    items_html = ''
    for item in compliance.get('requirements', []):
        items_html += f'''
        <tr>
            <td style="font-weight:600;">{escape(item.get('requirement', ''))}</td>
            <td>{escape(item.get('panos_approach', ''))}</td>
            <td>{escape(item.get('prisma_approach', ''))}</td>
        </tr>'''

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#5b21b6;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#128220;</span>
                <span>Compliance Alignment — {escape(framework)}</span>
            </div>
        </div>
        <div class="sizing-card-body" style="padding:0;">
            <table class="sizing-table" style="margin:0;">
                <thead><tr><th>Requirement</th><th>PAN-OS SD-WAN</th><th>Prisma SD-WAN</th></tr></thead>
                <tbody>{items_html}</tbody>
            </table>
        </div>
    </div>
    '''


def _section_next_steps(next_steps):
    steps_html = ''
    for i, step in enumerate(next_steps, 1):
        steps_html += f'<strong>{i}.</strong> {escape(step)}<br>\n'

    return f'''
    <div class="sizing-card" style="margin-top:16px;">
        <div class="sizing-card-header" style="background:#2e86c1;">
            <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:18px;">&#9889;</span>
                <span>Recommended Next Steps</span>
            </div>
        </div>
        <div class="sizing-card-body">
            <div style="font-size:13px;line-height:1.8;">
                {steps_html}
            </div>
        </div>
    </div>
    '''
