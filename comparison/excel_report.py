"""Generate Excel comparison report — enterprise, customer-facing, no ratings."""

import os
from datetime import date
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from report.styles import (
    BLUE, WHITE, DARK_TEXT, BORDER_COLOR,
    thin_border, auto_width,
)

# ── Enterprise color palette ──────────────────────────────────────
NAVY = '0C1824'
NAVY_MED = '1A2D3D'
NAVY_LIGHT = '2C4257'
ACCENT_BLUE = '006DCC'
LIGHT_TINT = 'EDF1F7'
WARM_GRAY = 'F7F8FA'
MID_GRAY = '6B7A8D'
BORDER = 'D5DAE0'
ORANGE = 'FA582D'

# Pre-built styles
border_all = Border(
    left=Side(style='thin', color=BORDER),
    right=Side(style='thin', color=BORDER),
    top=Side(style='thin', color=BORDER),
    bottom=Side(style='thin', color=BORDER),
)
border_bottom = Border(bottom=Side(style='thin', color=BORDER))

# Fills
navy_fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type='solid')
navy_med_fill = PatternFill(start_color=NAVY_MED, end_color=NAVY_MED, fill_type='solid')
navy_light_fill = PatternFill(start_color=NAVY_LIGHT, end_color=NAVY_LIGHT, fill_type='solid')
light_fill = PatternFill(start_color=LIGHT_TINT, end_color=LIGHT_TINT, fill_type='solid')
warm_fill = PatternFill(start_color=WARM_GRAY, end_color=WARM_GRAY, fill_type='solid')
white_fill = PatternFill(start_color=WHITE, end_color=WHITE, fill_type='solid')
supported_fill = PatternFill(start_color='EDF5FF', end_color='EDF5FF', fill_type='solid')
unsupported_fill = PatternFill(start_color='F9FAFB', end_color='F9FAFB', fill_type='solid')
cat_fill = PatternFill(start_color='374151', end_color='374151', fill_type='solid')
kpi_fill = PatternFill(start_color=LIGHT_TINT, end_color=LIGHT_TINT, fill_type='solid')
orange_accent = PatternFill(start_color=ORANGE, end_color=ORANGE, fill_type='solid')

# Fonts
title_font = Font(name='Calibri', size=18, bold=True, color=WHITE)
subtitle_font = Font(name='Calibri', size=11, color='B0BEC5')
section_font = Font(name='Calibri', size=13, bold=True, color=NAVY)
subsection_font = Font(name='Calibri', size=11, bold=True, color=NAVY_MED)
header_font = Font(name='Calibri', size=10, bold=True, color=WHITE)
data_font = Font(name='Calibri', size=10, color=DARK_TEXT)
data_bold = Font(name='Calibri', size=10, bold=True, color=DARK_TEXT)
check_font = Font(name='Calibri', size=11, bold=True, color=ACCENT_BLUE)
dash_font = Font(name='Calibri', size=11, color='C4C9D0')
cat_font = Font(name='Calibri', size=10, bold=True, color=WHITE)
kpi_label = Font(name='Calibri', size=9, bold=True, color=MID_GRAY)
kpi_value = Font(name='Calibri', size=16, bold=True, color=NAVY)
vendor_name_font = Font(name='Calibri', size=14, bold=True, color=NAVY)
strength_label = Font(name='Calibri', size=11, bold=True, color=ACCENT_BLUE)
weakness_label = Font(name='Calibri', size=11, bold=True, color='8B6914')
bullet_font = Font(name='Calibri', size=10, color=DARK_TEXT)
footer_font = Font(name='Calibri', size=9, italic=True, color=MID_GRAY)


def generate_comparison_report(result: dict, output_dir: str) -> str:
    """Generate enterprise Excel workbook and return the file path."""
    vendors = result['vendors']
    wb = Workbook()

    _sheet_executive_comparison(wb, result)
    _sheet_vendor_analysis(wb, result)
    _sheet_category_analysis(wb, result)
    _sheet_architecture(wb, result)
    _sheet_migration_guide(wb, result)

    names = '_vs_'.join(v['product'].replace(' ', '_') for v in vendors)
    filename = f"SD-WAN_Comparison_{names}.xlsx"
    filepath = os.path.join(output_dir, filename)
    wb.save(filepath)
    return filepath


def _apply_row(ws, row, col_start, col_end, font=None, fill=None, alignment=None, border=None):
    """Apply styles to a range of cells in a row."""
    for c in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=c)
        if font:
            cell.font = font
        if fill:
            cell.fill = fill
        if alignment:
            cell.alignment = alignment
        if border:
            cell.border = border


def _sheet_executive_comparison(wb, result):
    """Sheet 1: Executive branded header + KPIs + vendor overview + feature matrix."""
    ws = wb.active
    ws.title = 'Vendor Comparison'
    vendors = result['vendors']
    n = len(vendors)
    total_cols = 1 + n
    today = date.today().strftime('%B %d, %Y')

    # --- Print setup ---
    ws.sheet_properties.pageSetUpPr = None
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    # ═══ BRANDED TITLE BANNER ═══
    # Row 1: Orange accent line (2px visual)
    ws.row_dimensions[1].height = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    _apply_row(ws, 1, 1, total_cols, fill=orange_accent)

    # Row 2: Title
    ws.row_dimensions[2].height = 42
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    c = ws.cell(row=2, column=1, value='SD-WAN Vendor Comparison Report')
    c.font = title_font
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 2, 1, total_cols, fill=navy_fill)

    # Row 3: Subtitle with date
    ws.row_dimensions[3].height = 24
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=total_cols)
    vendor_list = ' vs '.join(v['product'] for v in vendors)
    c = ws.cell(row=3, column=1, value=f'  {vendor_list}  |  {today}  |  {result["total_features"]} capabilities evaluated')
    c.font = subtitle_font
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 3, 1, total_cols, fill=navy_med_fill)

    # Row 4: Spacer
    ws.row_dimensions[4].height = 6

    # ═══ EXECUTIVE SUMMARY KPIs ═══
    row = 5
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value='Executive Summary').font = section_font
    ws.cell(row=row, column=1).alignment = Alignment(vertical='center')
    ws.row_dimensions[row].height = 28

    # KPI boxes row
    row = 6
    ws.row_dimensions[row].height = 16
    ws.row_dimensions[row + 1].height = 28

    # Count supported features per vendor
    vendor_counts = {}
    for v in vendors:
        count = 0
        for cat in result['categories']:
            for feat in cat['features']:
                info = feat['vendors'].get(v['id'], {})
                if info.get('supported'):
                    count += 1
        vendor_counts[v['id']] = count

    # KPI: Vendors Compared
    ws.cell(row=row, column=1, value='VENDORS COMPARED').font = kpi_label
    ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')
    ws.cell(row=row, column=1).fill = kpi_fill
    ws.cell(row=row, column=1).border = border_all
    ws.cell(row=row + 1, column=1, value=n).font = kpi_value
    ws.cell(row=row + 1, column=1).alignment = Alignment(horizontal='center', vertical='center')
    ws.cell(row=row + 1, column=1).fill = kpi_fill
    ws.cell(row=row + 1, column=1).border = border_all

    # KPI per vendor: supported count
    for vi, v in enumerate(vendors):
        col = 2 + vi
        count = vendor_counts[v['id']]
        ws.cell(row=row, column=col, value=f'{v["product"].upper()} CAPABILITIES').font = kpi_label
        ws.cell(row=row, column=col).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=col).fill = kpi_fill
        ws.cell(row=row, column=col).border = border_all
        pct = round(count / result['total_features'] * 100) if result['total_features'] else 0
        ws.cell(row=row + 1, column=col, value=f'{count} / {result["total_features"]}  ({pct}%)').font = Font(
            name='Calibri', size=14, bold=True, color=ACCENT_BLUE
        )
        ws.cell(row=row + 1, column=col).alignment = Alignment(horizontal='center', vertical='center')
        ws.cell(row=row + 1, column=col).fill = kpi_fill
        ws.cell(row=row + 1, column=col).border = border_all

    # ═══ VENDOR OVERVIEW ═══
    row = 9
    ws.row_dimensions[row].height = 6  # spacer

    row = 10
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value='Vendor Overview').font = section_font
    ws.row_dimensions[row].height = 26

    row = 11
    overview_headers = [''] + [v['product'] for v in vendors]
    for ci, h in enumerate(overview_headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = 26

    overview_fields = [
        ('Product', 'product'),
        ('Version', 'version'),
        ('Architecture', 'architecture'),
        ('Licensing', 'licensing'),
    ]
    for i, (label, key) in enumerate(overview_fields):
        r = row + 1 + i
        ws.row_dimensions[r].height = max(20, 30 if key == 'architecture' else 20)
        c = ws.cell(row=r, column=1, value=label)
        c.font = data_bold
        c.fill = light_fill if i % 2 == 0 else white_fill
        c.border = border_all
        c.alignment = Alignment(vertical='center')
        for vi, v in enumerate(vendors):
            cell = ws.cell(row=r, column=2 + vi, value=v.get(key, ''))
            cell.font = data_font
            cell.fill = light_fill if i % 2 == 0 else white_fill
            cell.border = border_all
            cell.alignment = Alignment(wrap_text=True, vertical='center')

    # ═══ FEATURE COMPARISON MATRIX ═══
    row = 11 + len(overview_fields) + 2
    ws.row_dimensions[row - 1].height = 6  # spacer

    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value='Detailed Feature Comparison').font = section_font
    ws.row_dimensions[row].height = 26

    row += 1
    feat_headers = ['Capability'] + [v['product'] for v in vendors]
    for ci, h in enumerate(feat_headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal='center' if ci > 1 else 'left', vertical='center', wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = 26

    # Freeze panes below header
    ws.freeze_panes = f'A{row + 1}'

    r = row + 1
    for cat in result['categories']:
        # Category header row
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=total_cols)
        c = ws.cell(row=r, column=1, value=f'  {cat["name"]}')
        c.font = cat_font
        c.fill = cat_fill
        c.alignment = Alignment(horizontal='left', vertical='center')
        _apply_row(ws, r, 1, total_cols, border=border_all)
        ws.row_dimensions[r].height = 24
        r += 1

        for i, feat in enumerate(cat['features']):
            row_fill = warm_fill if i % 2 == 1 else white_fill

            # Feature name
            cell = ws.cell(row=r, column=1, value=feat['name'])
            cell.font = data_font
            cell.fill = row_fill
            cell.border = border_all
            cell.alignment = Alignment(vertical='center', indent=1)

            # Vendor columns
            for vi, v in enumerate(vendors):
                info = feat['vendors'].get(v['id'], {'supported': False, 'detail': ''})
                cell = ws.cell(row=r, column=2 + vi)
                cell.border = border_all
                cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')

                if info['supported']:
                    cell.value = f'\u2713  {info["detail"]}' if info['detail'] else '\u2713'
                    cell.font = check_font
                    cell.fill = supported_fill
                else:
                    cell.value = '\u2014'
                    cell.font = dash_font
                    cell.fill = unsupported_fill

            ws.row_dimensions[r].height = 22
            r += 1

    # Footer
    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=total_cols)
    ws.cell(row=r, column=1, value=f'Generated {today}  |  Confidential — For internal use only').font = footer_font
    ws.cell(row=r, column=1).alignment = Alignment(horizontal='center')

    # Column widths
    ws.column_dimensions['A'].width = 32
    for vi in range(n):
        col_letter = get_column_letter(2 + vi)
        ws.column_dimensions[col_letter].width = 38


def _sheet_vendor_analysis(wb, result):
    """Sheet 2: Per-vendor strengths & weaknesses — executive layout."""
    ws = wb.create_sheet('Vendor Analysis')
    vendors = result['vendors']
    n = len(vendors)
    today = date.today().strftime('%B %d, %Y')
    max_col = 4

    # Print setup
    ws.page_setup.orientation = 'portrait'
    ws.page_setup.fitToWidth = 1

    # ═══ BRANDED HEADER ═══
    ws.row_dimensions[1].height = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    _apply_row(ws, 1, 1, max_col, fill=orange_accent)

    ws.row_dimensions[2].height = 38
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c = ws.cell(row=2, column=1, value='Vendor Analysis — Strengths & Considerations')
    c.font = Font(name='Calibri', size=16, bold=True, color=WHITE)
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 2, 1, max_col, fill=navy_fill)

    ws.row_dimensions[3].height = 22
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=max_col)
    c = ws.cell(row=3, column=1, value=f'  {today}')
    c.font = subtitle_font
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 3, 1, max_col, fill=navy_med_fill)

    row = 5
    for v in vendors:
        # Vendor name banner
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
        c = ws.cell(row=row, column=1, value=f'  {v["product"]}')
        c.font = vendor_name_font
        c.alignment = Alignment(vertical='center')
        c.fill = light_fill
        c.border = border_all
        ws.row_dimensions[row].height = 32
        row += 1

        # Product / version info line
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
        ws.cell(row=row, column=1, value=f'  {v["product"]}  |  Version {v["version"]}').font = Font(
            name='Calibri', size=10, italic=True, color=MID_GRAY
        )
        ws.cell(row=row, column=1).alignment = Alignment(vertical='center')
        ws.row_dimensions[row].height = 20
        row += 1

        # Two-column layout: Strengths | Considerations
        # Header row
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=4)
        strength_hdr_fill = PatternFill(start_color=ACCENT_BLUE, end_color=ACCENT_BLUE, fill_type='solid')
        consider_hdr_fill = PatternFill(start_color='7C6A0A', end_color='7C6A0A', fill_type='solid')

        c1 = ws.cell(row=row, column=1, value='  Key Strengths')
        c1.font = Font(name='Calibri', size=11, bold=True, color=WHITE)
        c1.fill = strength_hdr_fill
        c1.alignment = Alignment(vertical='center')
        c1.border = border_all
        ws.cell(row=row, column=2).fill = strength_hdr_fill
        ws.cell(row=row, column=2).border = border_all

        c2 = ws.cell(row=row, column=3, value='  Areas for Consideration')
        c2.font = Font(name='Calibri', size=11, bold=True, color=WHITE)
        c2.fill = consider_hdr_fill
        c2.alignment = Alignment(vertical='center')
        c2.border = border_all
        ws.cell(row=row, column=4).fill = consider_hdr_fill
        ws.cell(row=row, column=4).border = border_all
        ws.row_dimensions[row].height = 24
        row += 1

        # Bullet rows — side by side
        strengths = v.get('strengths', [])
        weaknesses = v.get('weaknesses', [])
        max_items = max(len(strengths), len(weaknesses), 1)

        for i in range(max_items):
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
            ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=4)

            s_val = f'  \u2022  {strengths[i]}' if i < len(strengths) else ''
            w_val = f'  \u2022  {weaknesses[i]}' if i < len(weaknesses) else ''

            c1 = ws.cell(row=row, column=1, value=s_val)
            c1.font = bullet_font
            c1.alignment = Alignment(wrap_text=True, vertical='center')
            c1.border = border_all
            ws.cell(row=row, column=2).border = border_all

            c2 = ws.cell(row=row, column=3, value=w_val)
            c2.font = bullet_font
            c2.alignment = Alignment(wrap_text=True, vertical='center')
            c2.border = border_all
            ws.cell(row=row, column=4).border = border_all

            row_fill_s = PatternFill(start_color='F0F7FF', end_color='F0F7FF', fill_type='solid')
            row_fill_w = PatternFill(start_color='FBF8EF', end_color='FBF8EF', fill_type='solid')
            ws.cell(row=row, column=1).fill = row_fill_s
            ws.cell(row=row, column=2).fill = row_fill_s
            ws.cell(row=row, column=3).fill = row_fill_w
            ws.cell(row=row, column=4).fill = row_fill_w

            ws.row_dimensions[row].height = 22
            row += 1

        row += 1  # gap between vendors

    # Footer
    row += 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    ws.cell(row=row, column=1, value=f'Generated {today}  |  Confidential — For internal use only').font = footer_font
    ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')

    # Column widths
    ws.column_dimensions['A'].width = 24
    ws.column_dimensions['B'].width = 24
    ws.column_dimensions['C'].width = 24
    ws.column_dimensions['D'].width = 24


def _sheet_category_analysis(wb, result):
    """Sheet 3: Per-category feature tables with coverage percentages."""
    ws = wb.create_sheet('Category Analysis')
    vendors = result['vendors']
    n = len(vendors)
    total_cols = 1 + n
    today = date.today().strftime('%B %d, %Y')
    coverage = result.get('category_coverage', [])

    # Branded header
    ws.row_dimensions[1].height = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    _apply_row(ws, 1, 1, total_cols, fill=orange_accent)

    ws.row_dimensions[2].height = 38
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    c = ws.cell(row=2, column=1, value='Category Coverage Analysis')
    c.font = Font(name='Calibri', size=16, bold=True, color=WHITE)
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 2, 1, total_cols, fill=navy_fill)

    ws.row_dimensions[3].height = 22
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=total_cols)
    ws.cell(row=3, column=1, value=f'  {today}').font = subtitle_font
    ws.cell(row=3, column=1).alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 3, 1, total_cols, fill=navy_med_fill)

    # Coverage summary table
    row = 5
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value='Coverage by Category').font = section_font
    ws.row_dimensions[row].height = 26

    row = 6
    headers = ['Category'] + [v['product'] for v in vendors]
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = 26

    row = 7
    high_fill = PatternFill(start_color='DCFCE7', end_color='DCFCE7', fill_type='solid')
    mid_fill = PatternFill(start_color='FEF9C3', end_color='FEF9C3', fill_type='solid')
    low_fill = PatternFill(start_color='FEE2E2', end_color='FEE2E2', fill_type='solid')

    for i, cat in enumerate(coverage):
        row_bg = light_fill if i % 2 == 0 else white_fill
        cell = ws.cell(row=row, column=1, value=cat['name'])
        cell.font = data_bold
        cell.fill = row_bg
        cell.border = border_all
        cell.alignment = Alignment(vertical='center')

        for vi, v in enumerate(vendors):
            vc = cat['vendors'].get(v['id'], {})
            pct = vc.get('pct', 0)
            sup = vc.get('supported', 0)
            tot = vc.get('total', 0)
            cell = ws.cell(row=row, column=2 + vi, value=f'{sup}/{tot} ({pct}%)')
            cell.font = data_font
            cell.border = border_all
            cell.alignment = Alignment(horizontal='center', vertical='center')
            if pct >= 80:
                cell.fill = high_fill
            elif pct >= 50:
                cell.fill = mid_fill
            else:
                cell.fill = low_fill
        ws.row_dimensions[row].height = 22
        row += 1

    # Footer
    row += 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value=f'Generated {today}  |  Confidential').font = footer_font
    ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')

    ws.column_dimensions['A'].width = 32
    for vi in range(n):
        ws.column_dimensions[get_column_letter(2 + vi)].width = 28


def _sheet_architecture(wb, result):
    """Sheet 4: Side-by-side architecture and licensing table."""
    ws = wb.create_sheet('Architecture')
    vendors = result['vendors']
    n = len(vendors)
    total_cols = 1 + n
    today = date.today().strftime('%B %d, %Y')
    arch = result.get('architecture_comparison', [])

    # Branded header
    ws.row_dimensions[1].height = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    _apply_row(ws, 1, 1, total_cols, fill=orange_accent)

    ws.row_dimensions[2].height = 38
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    c = ws.cell(row=2, column=1, value='Architecture & Licensing Comparison')
    c.font = Font(name='Calibri', size=16, bold=True, color=WHITE)
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 2, 1, total_cols, fill=navy_fill)

    ws.row_dimensions[3].height = 22
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=total_cols)
    ws.cell(row=3, column=1, value=f'  {today}').font = subtitle_font
    ws.cell(row=3, column=1).alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 3, 1, total_cols, fill=navy_med_fill)

    row = 5
    headers = ['Aspect'] + [v['product'] for v in vendors]
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=ci, value=h)
        cell.font = header_font
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = 26

    row = 6
    for i, a in enumerate(arch):
        row_bg = light_fill if i % 2 == 0 else white_fill
        cell = ws.cell(row=row, column=1, value=a['aspect'])
        cell.font = data_bold
        cell.fill = row_bg
        cell.border = border_all
        cell.alignment = Alignment(vertical='center')

        for vi, v in enumerate(vendors):
            cell = ws.cell(row=row, column=2 + vi, value=a['vendors'].get(v['id'], ''))
            cell.font = data_font
            cell.fill = row_bg
            cell.border = border_all
            cell.alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[row].height = 40
        row += 1

    # Changelog section
    row += 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value='Recent Updates').font = section_font
    ws.row_dimensions[row].height = 26
    row += 1

    for v in vendors:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
        ws.cell(row=row, column=1, value=f'  {v["product"]}').font = vendor_name_font
        ws.cell(row=row, column=1).fill = light_fill
        ws.cell(row=row, column=1).border = border_all
        ws.row_dimensions[row].height = 28
        row += 1

        for cl in v.get('changelog', []):
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
            changes_text = f'v{cl["version"]} ({cl["date"]}): ' + '; '.join(cl.get('changes', []))
            cell = ws.cell(row=row, column=1, value=f'  {changes_text}')
            cell.font = data_font
            cell.alignment = Alignment(wrap_text=True, vertical='center')
            cell.border = border_all
            ws.row_dimensions[row].height = 28
            row += 1
        row += 1

    # Footer
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=total_cols)
    ws.cell(row=row, column=1, value=f'Generated {today}  |  Confidential').font = footer_font
    ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')

    ws.column_dimensions['A'].width = 20
    for vi in range(n):
        ws.column_dimensions[get_column_letter(2 + vi)].width = 42


def _sheet_migration_guide(wb, result):
    """Sheet 5: Migration considerations per vendor pair."""
    ws = wb.create_sheet('Migration Guide')
    migration = result.get('migration_matrix', [])
    today = date.today().strftime('%B %d, %Y')
    max_col = 3

    # Branded header
    ws.row_dimensions[1].height = 4
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    _apply_row(ws, 1, 1, max_col, fill=orange_accent)

    ws.row_dimensions[2].height = 38
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c = ws.cell(row=2, column=1, value='Migration Planning Guide')
    c.font = Font(name='Calibri', size=16, bold=True, color=WHITE)
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 2, 1, max_col, fill=navy_fill)

    ws.row_dimensions[3].height = 22
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=max_col)
    ws.cell(row=3, column=1, value=f'  {today}').font = subtitle_font
    ws.cell(row=3, column=1).alignment = Alignment(horizontal='left', vertical='center', indent=1)
    _apply_row(ws, 3, 1, max_col, fill=navy_med_fill)

    row = 5
    for pair in migration:
        # Pair header
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
        title = f'{pair["from_vendor"]}  \u2192  {pair["to_vendor"]}'
        cell = ws.cell(row=row, column=1, value=f'  {title}')
        cell.font = vendor_name_font
        cell.fill = light_fill
        cell.border = border_all
        cell.alignment = Alignment(vertical='center')
        ws.row_dimensions[row].height = 32
        row += 1

        for i, con in enumerate(pair.get('considerations', [])):
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
            cell = ws.cell(row=row, column=1, value=f'  {i + 1}. {con}')
            cell.font = bullet_font
            cell.alignment = Alignment(wrap_text=True, vertical='center')
            cell.border = border_all
            cell.fill = white_fill if i % 2 == 0 else warm_fill
            ws.row_dimensions[row].height = 24
            row += 1
        row += 1

    # Footer
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    ws.cell(row=row, column=1, value=f'Generated {today}  |  Confidential').font = footer_font
    ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')

    ws.column_dimensions['A'].width = 32
    ws.column_dimensions['B'].width = 32
    ws.column_dimensions['C'].width = 32
