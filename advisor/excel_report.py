"""Generate Excel report for SD-WAN Advisor results."""

import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from report.styles import (
    BLUE, WHITE, DARK_TEXT, BORDER_COLOR, GRAY,
    header_font, header_fill, header_align,
    data_font, data_align, thin_border, alt_fill,
    title_font, subtitle_font, kpi_label_font,
    kpi_value_font, style_kpi_cell, auto_width,
)

ORANGE = 'FA582D'
LIGHT_ORANGE = 'FDE8E0'
TEAL = '00C0A3'
LIGHT_TEAL = 'E6F9F5'
GREEN = '28A745'
LIGHT_GREEN = 'D4EDDA'
NAVY = '0C1824'

panos_fill = PatternFill(start_color=LIGHT_ORANGE, end_color=LIGHT_ORANGE, fill_type='solid')
prisma_fill = PatternFill(start_color=LIGHT_TEAL, end_color=LIGHT_TEAL, fill_type='solid')
section_font = Font(name='Calibri', size=12, bold=True, color=BLUE)
severity_fills = {
    'high': PatternFill(start_color='FDEAEA', end_color='FDEAEA', fill_type='solid'),
    'medium': PatternFill(start_color='FFF3CD', end_color='FFF3CD', fill_type='solid'),
    'low': PatternFill(start_color='D4EDDA', end_color='D4EDDA', fill_type='solid'),
}
severity_fonts = {
    'high': Font(name='Calibri', size=10, bold=True, color='E5484D'),
    'medium': Font(name='Calibri', size=10, bold=True, color='B9770E'),
    'low': Font(name='Calibri', size=10, bold=True, color='28A745'),
}


def _write_section_header(ws, row, text, col_count):
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = section_font
    cell.alignment = Alignment(vertical='center')
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=col_count)
    return row + 1


def _write_table(ws, start_row, headers, rows):
    """Write a table with headers and data rows. Returns next row."""
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    for ri, row_data in enumerate(rows):
        r = start_row + 1 + ri
        for ci, val in enumerate(row_data, 1):
            cell = ws.cell(row=r, column=ci, value=val)
            cell.font = data_font
            cell.alignment = data_align
            cell.border = thin_border
            if ri % 2 == 1:
                cell.fill = alt_fill

    return start_row + 1 + len(rows) + 1


def _branded_header(ws, row, title, col_count):
    """Write a branded PANW header bar across columns."""
    navy_fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type='solid')
    cell = ws.cell(row=row, column=1, value=title)
    cell.font = Font(name='Calibri', size=14, bold=True, color=WHITE)
    cell.fill = navy_fill
    cell.alignment = Alignment(horizontal='left', vertical='center')
    for ci in range(2, col_count + 1):
        ws.cell(row=row, column=ci).fill = navy_fill
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=col_count)
    ws.row_dimensions[row].height = 30
    return row + 1


def generate_advisor_report(result: dict, output_dir: str) -> str:
    """Generate the SD-WAN Advisor Excel report.

    Returns path to the generated .xlsx file.
    """
    wb = Workbook()

    _build_executive_summary(wb, result)
    _build_scoring_sheet(wb, result)
    _build_comparison_sheet(wb, result)
    _build_tco_sheet(wb, result)
    _build_timeline_sheet(wb, result)
    _build_risk_sheet(wb, result)
    _build_metrics_sheet(wb, result)
    if result.get('compliance_alignment'):
        _build_compliance_sheet(wb, result)
    _build_next_steps_sheet(wb, result)

    filename = f'SDWAN_Advisor_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    filepath = os.path.join(output_dir, filename)
    wb.save(filepath)
    return filepath


# ---------------------------------------------------------------------------
# Sheet builders
# ---------------------------------------------------------------------------

def _build_executive_summary(wb, result):
    ws = wb.active
    ws.title = 'Executive Summary'

    inputs = result['inputs']
    rec_label = result['rec_label']
    confidence = result['confidence']
    panos_score = result['panos_score']
    prisma_score = result['prisma_score']

    # Branded header
    row = _branded_header(ws, 1, 'SD-WAN Advisor — Executive Summary', 4)

    cell = ws.cell(row=row, column=1, value=f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    cell.font = Font(name='Calibri', size=10, italic=True, color=GRAY)
    row += 2

    # KPI row
    kpi_data = [
        ('Recommendation', rec_label),
        ('Confidence', f'{int(confidence * 100)}%'),
        ('PAN-OS Score', f'{panos_score:.0f}/100'),
        ('Prisma Score', f'{prisma_score:.0f}/100'),
    ]
    for ci, (label, value) in enumerate(kpi_data):
        label_cell = ws.cell(row=row, column=ci + 1, value=label)
        label_cell.font = kpi_label_font
        label_cell.alignment = Alignment(horizontal='center')

        value_cell = ws.cell(row=row + 1, column=ci + 1, value=value)
        value_cell.font = kpi_value_font
        value_cell.alignment = Alignment(horizontal='center')

        if ci == 0:
            fill_color = ORANGE if result['recommendation'] == 'panos' else TEAL
            value_cell.fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type='solid')
            value_cell.font = Font(name='Calibri', size=14, bold=True, color=WHITE)

    row += 3

    # Summary text
    cell = ws.cell(row=row, column=1, value=result['rec_summary'])
    cell.font = Font(name='Calibri', size=11)
    cell.alignment = Alignment(wrap_text=True, vertical='top')
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
    ws.row_dimensions[row].height = 50
    row += 2

    # Executive narrative
    narrative = result.get('executive_narrative', '')
    if narrative:
        row = _write_section_header(ws, row, 'Executive Analysis', 4)
        cell = ws.cell(row=row, column=1, value=narrative)
        cell.font = Font(name='Calibri', size=11)
        cell.alignment = Alignment(wrap_text=True, vertical='top')
        ws.merge_cells(start_row=row, start_column=1, end_row=row + 3, end_column=4)
        ws.row_dimensions[row].height = 30
        row += 5

    # Architecture overview
    arch = result.get('architecture_overview')
    if arch:
        row = _write_section_header(ws, row, 'Architecture Overview', 4)
        arch_rows = [
            ('Topology', arch.get('topology', 'N/A')),
            ('Security Model', arch.get('security_model', 'N/A')),
            ('Management Plane', arch.get('management_plane', 'N/A')),
            ('Data Plane', arch.get('data_plane', 'N/A')),
        ]
        row = _write_table(ws, row, ['Component', 'Description'], arch_rows)
        row += 1

    # Customer profile
    existing_labels = {'yes_panorama': 'Yes — Panorama', 'yes_scm': 'Yes — SCM', 'no': 'No'}
    security_labels = {'full_ngfw': 'Full NGFW', 'cloud_delivered': 'Cloud Security', 'basic': 'Basic Firewall'}
    mgmt_labels = {'on_prem': 'On-Premises', 'cloud': 'Cloud-Managed', 'no_preference': 'No Preference'}
    wan_labels = {'mpls_only': 'MPLS Only', 'hybrid_mpls_internet': 'Hybrid MPLS + Internet', 'internet_only': 'Internet Only', 'lte_5g': 'LTE/5G Primary'}
    staff_labels = {'large_dedicated': 'Large Dedicated Team', 'small_team': 'Small IT Team', 'outsourced': 'Outsourced', 'msp': 'MSP-Managed'}
    budget_labels = {'capex': 'CapEx (Hardware Purchase)', 'opex': 'OpEx (Subscription)', 'blended': 'Blended'}
    timeline_labels = {'immediate': 'Immediate (< 3 months)', '3_6_months': '3–6 Months', '6_12_months': '6–12 Months', '12_plus': '12+ Months'}
    priority_labels = {
        'cost': 'Cost Optimization', 'sase': 'SASE / Zero Trust',
        'rapid_deploy': 'Rapid Deployment', 'leverage_investment': 'Leverage Investment',
        'advanced_threat': 'Advanced Threat Prevention', 'iot_security': 'IoT Security',
        'multi_cloud': 'Multi-Cloud',
    }

    row = _write_section_header(ws, row, 'Customer Profile', 4)
    profile_rows = [
        ('Existing PA Firewalls', existing_labels.get(inputs.get('existing_pa', ''), 'N/A')),
        ('Branch Sites', inputs.get('branch_count', 'N/A')),
        ('Hub Sites', inputs.get('hub_count', 'N/A')),
        ('Security Requirement', security_labels.get(inputs.get('security', ''), 'N/A')),
        ('Management Preference', mgmt_labels.get(inputs.get('management', ''), 'N/A')),
        ('WAN Architecture', wan_labels.get(inputs.get('wan_architecture', ''), 'N/A')),
        ('IT Staffing', staff_labels.get(inputs.get('it_staffing', ''), 'N/A')),
        ('Budget Model', budget_labels.get(inputs.get('budget_model', ''), 'N/A')),
        ('Deployment Timeline', timeline_labels.get(inputs.get('timeline', ''), 'N/A')),
        ('Priorities', ', '.join(priority_labels.get(p, p) for p in inputs.get('priorities', [])) or 'None'),
    ]
    row = _write_table(ws, row, ['Parameter', 'Value'], profile_rows)

    auto_width(ws)
    ws.column_dimensions['A'].width = max(ws.column_dimensions['A'].width, 25)


def _build_scoring_sheet(wb, result):
    ws = wb.create_sheet('Scoring Breakdown')

    row = _branded_header(ws, 1, 'Scoring Breakdown by Category', 5)
    row += 1

    headers = ['Category', 'Weight', 'PAN-OS Score', 'Prisma Score', 'Rationale']
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
    row += 1

    from .engine import CATEGORIES
    for key, label, weight in CATEGORIES:
        cs = result['category_scores'][key]
        for ci, val in enumerate([label, f'x{weight}', cs['panos'], cs['prisma'], cs.get('rationale', '')], 1):
            cell = ws.cell(row=row, column=ci, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal='left' if ci in (1, 5) else 'center',
                                       vertical='center', wrap_text=(ci == 5))
            cell.border = thin_border
            if ci == 3 and cs['panos'] > cs['prisma']:
                cell.fill = panos_fill
            elif ci == 4 and cs['prisma'] > cs['panos']:
                cell.fill = prisma_fill
        row += 1

    # Totals row
    row += 1
    ws.cell(row=row, column=1, value='TOTAL (Weighted)').font = Font(name='Calibri', size=11, bold=True)
    ws.cell(row=row, column=3, value=f'{result["panos_score"]:.0f}/100').font = Font(name='Calibri', size=11, bold=True, color=ORANGE)
    ws.cell(row=row, column=4, value=f'{result["prisma_score"]:.0f}/100').font = Font(name='Calibri', size=11, bold=True, color=TEAL)

    auto_width(ws)
    ws.column_dimensions['E'].width = 60


def _build_comparison_sheet(wb, result):
    ws = wb.create_sheet('Feature Comparison')

    row = _branded_header(ws, 1, 'PAN-OS SD-WAN vs Prisma SD-WAN — Feature Comparison', 4)
    row += 1

    headers = ['Feature', 'PAN-OS SD-WAN', 'Prisma SD-WAN', 'Advantage']
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
    row += 1

    for feat in result['feature_comparison']:
        advantage = feat.get('advantage', 'neutral')
        adv_label = 'PAN-OS' if advantage == 'panos' else ('Prisma' if advantage == 'prisma' else '-')

        for ci, val in enumerate([feat['feature'], feat['panos'], feat['prisma'], adv_label], 1):
            cell = ws.cell(row=row, column=ci, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
            cell.border = thin_border

            if ci == 2 and advantage == 'panos':
                cell.fill = panos_fill
            elif ci == 3 and advantage == 'prisma':
                cell.fill = prisma_fill
        row += 1

    auto_width(ws)
    ws.column_dimensions['B'].width = 45
    ws.column_dimensions['C'].width = 45


def _build_tco_sheet(wb, result):
    """TCO Comparison sheet — directional cost model indicators."""
    tco = result.get('tco_indicators')
    if not tco:
        return

    ws = wb.create_sheet('TCO Comparison')
    row = _branded_header(ws, 1, 'Total Cost of Ownership — Directional Indicators', 4)

    # Disclaimer
    cell = ws.cell(row=row, column=1,
                   value='Note: These are directional indicators based on deployment profile, not dollar estimates. '
                         'Contact your Palo Alto Networks account team for a formal quote.')
    cell.font = Font(name='Calibri', size=10, italic=True, color='6B7A8D')
    cell.alignment = Alignment(wrap_text=True)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
    row += 2

    # Cost model overview
    row = _write_section_header(ws, row, 'Cost Model Overview', 4)
    panos_model = tco.get('panos_model', {})
    prisma_model = tco.get('prisma_model', {})

    model_rows = []
    for key in ['hardware', 'licensing', 'support', 'deployment', 'training']:
        p_val = panos_model.get(key, 'N/A')
        pr_val = prisma_model.get(key, 'N/A')
        model_rows.append((key.replace('_', ' ').title(), p_val, pr_val))

    row = _write_table(ws, row, ['Cost Component', 'PAN-OS SD-WAN', 'Prisma SD-WAN'], model_rows)
    row += 1

    # Year-over-year comparison
    row = _write_section_header(ws, row, 'Cost Horizon Analysis', 4)
    horizon_rows = []
    for period in ['year1', 'year3', 'year5']:
        label = period.replace('year', 'Year ')
        info = tco.get(period, {})
        advantage = info.get('advantage', 'neutral')
        adv_text = 'PAN-OS' if advantage == 'panos' else ('Prisma' if advantage == 'prisma' else 'Even')
        horizon_rows.append((label, info.get('panos', 'N/A'), info.get('prisma', 'N/A'), adv_text))

    headers = ['Period', 'PAN-OS Relative Cost', 'Prisma Relative Cost', 'Cost Advantage']
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
    row += 1

    for ri, (period, p_cost, pr_cost, adv) in enumerate(horizon_rows):
        for ci, val in enumerate([period, p_cost, pr_cost, adv], 1):
            cell = ws.cell(row=row, column=ci, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = thin_border
            if ci == 4:
                if 'PAN-OS' in str(val):
                    cell.fill = panos_fill
                elif 'Prisma' in str(val):
                    cell.fill = prisma_fill
        row += 1

    auto_width(ws)
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 30


def _build_timeline_sheet(wb, result):
    """Implementation Roadmap sheet."""
    timeline = result.get('implementation_timeline')
    if not timeline:
        return

    ws = wb.create_sheet('Implementation Roadmap')
    row = _branded_header(ws, 1, 'Implementation Roadmap', 4)
    row += 1

    phases = timeline if isinstance(timeline, list) else timeline.get('phases', timeline)
    if isinstance(phases, dict):
        phases = list(phases.values()) if not isinstance(list(phases.values())[0], str) else [phases]

    for phase in phases:
        if not isinstance(phase, dict):
            continue
        phase_name = phase.get('name', phase.get('phase', ''))
        duration = phase.get('duration', '')

        # Phase header
        cell = ws.cell(row=row, column=1, value=phase_name)
        cell.font = Font(name='Calibri', size=12, bold=True, color=ORANGE)
        cell.alignment = Alignment(vertical='center')
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)

        cell = ws.cell(row=row, column=4, value=duration)
        cell.font = Font(name='Calibri', size=11, bold=True, color=BLUE)
        cell.alignment = Alignment(horizontal='right', vertical='center')
        row += 1

        # Activities
        activities = phase.get('activities', [])
        if activities:
            cell = ws.cell(row=row, column=1, value='Activities')
            cell.font = Font(name='Calibri', size=10, bold=True, color='6B7A8D')
            row += 1
            for act in activities:
                cell = ws.cell(row=row, column=1, value=f'  • {act}')
                cell.font = data_font
                cell.alignment = Alignment(wrap_text=True)
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
                row += 1

        # Milestones
        milestones = phase.get('milestones', [])
        if milestones:
            cell = ws.cell(row=row, column=1, value='Milestones')
            cell.font = Font(name='Calibri', size=10, bold=True, color=GREEN)
            row += 1
            for ms in milestones:
                cell = ws.cell(row=row, column=1, value=f'  ✓ {ms}')
                cell.font = Font(name='Calibri', size=10, color=GREEN)
                cell.alignment = Alignment(wrap_text=True)
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
                row += 1

        row += 1

    auto_width(ws)
    ws.column_dimensions['A'].width = 60


def _build_risk_sheet(wb, result):
    """Risk Assessment sheet."""
    risks = result.get('risk_assessment')
    if not risks:
        return

    ws = wb.create_sheet('Risk Assessment')
    row = _branded_header(ws, 1, 'Risk Assessment', 5)
    row += 1

    headers = ['Category', 'Severity', 'Description', 'PAN-OS Mitigation', 'Prisma Mitigation']
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
    row += 1

    risk_list = risks if isinstance(risks, list) else risks.get('risks', [])
    for ri, risk in enumerate(risk_list):
        if not isinstance(risk, dict):
            continue
        severity = risk.get('severity', 'medium').lower()
        vals = [
            risk.get('category', ''),
            severity.upper(),
            risk.get('description', ''),
            risk.get('panos_mitigation', ''),
            risk.get('prisma_mitigation', ''),
        ]
        for ci, val in enumerate(vals, 1):
            cell = ws.cell(row=row, column=ci, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
            cell.border = thin_border
            if ci == 2:
                cell.fill = severity_fills.get(severity, alt_fill)
                cell.font = severity_fonts.get(severity, data_font)
                cell.alignment = Alignment(horizontal='center', vertical='center')
        row += 1

    auto_width(ws)
    ws.column_dimensions['C'].width = 45
    ws.column_dimensions['D'].width = 40
    ws.column_dimensions['E'].width = 40


def _build_metrics_sheet(wb, result):
    """Success Metrics sheet."""
    metrics = result.get('success_metrics')
    if not metrics:
        return

    ws = wb.create_sheet('Success Metrics')
    row = _branded_header(ws, 1, 'Success Metrics & KPIs', 4)
    row += 1

    headers = ['Metric', 'Target', 'Measurement', 'Category']
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border
    row += 1

    metric_list = metrics if isinstance(metrics, list) else metrics.get('metrics', [])
    for ri, metric in enumerate(metric_list):
        if not isinstance(metric, dict):
            continue
        vals = [
            metric.get('name', metric.get('metric', '')),
            metric.get('target', ''),
            metric.get('measurement', metric.get('how_to_measure', '')),
            metric.get('category', ''),
        ]
        for ci, val in enumerate(vals, 1):
            cell = ws.cell(row=row, column=ci, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
            cell.border = thin_border
            if ri % 2 == 1:
                cell.fill = alt_fill
        row += 1

    auto_width(ws)
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 45


def _build_compliance_sheet(wb, result):
    """Compliance Alignment sheet — only built if compliance data exists."""
    compliance = result.get('compliance_alignment')
    if not compliance:
        return

    ws = wb.create_sheet('Compliance Alignment')
    framework = result.get('inputs', {}).get('compliance', 'N/A').upper()
    row = _branded_header(ws, 1, f'Compliance Alignment — {framework}', 4)
    row += 1

    if isinstance(compliance, list):
        headers = ['Requirement', 'PAN-OS Alignment', 'Prisma Alignment', 'Notes']
        for ci, h in enumerate(headers, 1):
            cell = ws.cell(row=row, column=ci, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin_border
        row += 1

        for ri, item in enumerate(compliance):
            if not isinstance(item, dict):
                continue
            vals = [
                item.get('requirement', item.get('area', '')),
                item.get('panos_alignment', item.get('panos', '')),
                item.get('prisma_alignment', item.get('prisma', '')),
                item.get('notes', item.get('detail', '')),
            ]
            for ci, val in enumerate(vals, 1):
                cell = ws.cell(row=row, column=ci, value=val)
                cell.font = data_font
                cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
                cell.border = thin_border
                if ri % 2 == 1:
                    cell.fill = alt_fill
            row += 1
    elif isinstance(compliance, dict):
        for key, value in compliance.items():
            cell = ws.cell(row=row, column=1, value=key.replace('_', ' ').title())
            cell.font = Font(name='Calibri', size=11, bold=True)
            cell.border = thin_border
            cell = ws.cell(row=row, column=2, value=str(value))
            cell.font = data_font
            cell.alignment = Alignment(wrap_text=True)
            cell.border = thin_border
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
            row += 1

    auto_width(ws)
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 40
    ws.column_dimensions['D'].width = 35


def _build_next_steps_sheet(wb, result):
    ws = wb.create_sheet('Next Steps')

    row = _branded_header(ws, 1, 'Recommended Next Steps', 2)
    row += 1

    for i, step in enumerate(result['next_steps'], 1):
        cell = ws.cell(row=row, column=1, value=i)
        cell.font = Font(name='Calibri', size=11, bold=True, color=BLUE)
        cell.alignment = Alignment(horizontal='center', vertical='center')

        cell = ws.cell(row=row, column=2, value=step)
        cell.font = Font(name='Calibri', size=11)
        cell.alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[row].height = 30
        row += 1

    auto_width(ws)
    ws.column_dimensions['A'].width = 5
    ws.column_dimensions['B'].width = 80
