"""Generate single-page HTML dashboard for multi-vendor SD-WAN comparison."""

from datetime import date
from html import escape


def generate_comparison_dashboard(result: dict) -> str:
    """Return an HTML fragment with the full vendor comparison dashboard.

    Enterprise-grade, customer-facing. No ratings or scores — only
    supported/unsupported with detail text.
    """
    vendors = result['vendors']

    parts = [
        '<div class="compare-dashboard">',
        _header(vendors, result),
        _executive_summary(result),
        _category_heatmap(result),
        _vendor_overview(vendors),
        _feature_matrix(result['categories'], vendors),
        _feature_gap_analysis(result['categories'], vendors),
        _architecture_comparison(result.get('architecture_comparison', []), vendors),
        _strengths_weaknesses(vendors),
        _whats_new(vendors),
        _migration_considerations(result.get('migration_matrix', [])),
        '</div>',
    ]
    return '\n'.join(parts)


def _header(vendors, result):
    vendor_names = ', '.join(v['product'] for v in vendors)
    today = date.today().strftime('%B %d, %Y')
    freshness = result.get('vendor_freshness', [])
    dots = ''
    for f in freshness:
        dots += f'<span class="compare-freshness-dot compare-freshness-{f["freshness"]}" title="{f["product"]}: updated {f["last_updated"]}"></span>'

    return f'''
    <div class="compare-header">
      <h2 class="compare-title">SD-WAN Vendor Comparison</h2>
      <div class="compare-meta">
        <span>{len(vendors)} vendors compared</span>
        <span>{result['total_features']} capabilities evaluated</span>
        <span>{today}</span>
        <span class="compare-freshness">{dots}</span>
      </div>
      <div class="compare-vendor-names">{vendor_names}</div>
    </div>
    '''


def _executive_summary(result):
    summary = result.get('executive_summary')
    if not summary:
        return ''

    pills = []
    for vc in summary.get('vendor_coverage', []):
        pills.append(f'''
        <div class="sizing-card" style="flex:1;min-width:180px;">
          <div class="sizing-card-label">{escape(vc['product'])}</div>
          <div class="sizing-card-value">{vc['supported']}/{vc['total']}</div>
          <div class="sizing-card-sub">{vc['pct']}% coverage</div>
        </div>''')

    return f'''
    <h3 class="compare-section-title">Executive Summary</h3>
    <p style="color:#64748b;margin-bottom:12px;">{escape(summary.get('narrative', ''))}</p>
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px;">
      {''.join(pills)}
      <div class="sizing-card" style="flex:1;min-width:180px;">
        <div class="sizing-card-label">Differentiators</div>
        <div class="sizing-card-value">{summary.get('differentiator_count', 0)}</div>
        <div class="sizing-card-sub">features with variation</div>
      </div>
    </div>
    '''


def _category_heatmap(result):
    coverage = result.get('category_coverage', [])
    vendors = result['vendors']
    if not coverage:
        return ''

    vendor_headers = ''.join(f'<th class="compare-vendor-col">{v["product"]}</th>' for v in vendors)
    rows = []
    for cat in coverage:
        cells = ''
        for v in vendors:
            vc = cat['vendors'].get(v['id'], {})
            pct = vc.get('pct', 0)
            level = 'high' if pct >= 80 else ('mid' if pct >= 50 else 'low')
            cells += f'<td class="compare-heatmap-cell compare-heatmap-{level}">{pct}%</td>'
        rows.append(f'''
        <tr>
          <td class="compare-feat-name">{cat['name']}</td>
          {cells}
        </tr>''')

    return f'''
    <h3 class="compare-section-title">Category Coverage</h3>
    <div class="compare-matrix-wrapper">
    <table class="compare-matrix-table">
      <thead>
        <tr>
          <th class="compare-feat-col">Category</th>
          {vendor_headers}
        </tr>
      </thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    </div>
    '''


def _vendor_overview(vendors):
    rows = []
    for v in vendors:
        rows.append(f'''
        <tr>
          <td class="compare-overview-vendor">{v['product']}</td>
          <td>{v['vendor']}</td>
          <td>{v['version']}</td>
          <td>{v['architecture']}</td>
          <td>{v['licensing']}</td>
        </tr>''')

    return f'''
    <h3 class="compare-section-title">Vendor Overview</h3>
    <div class="compare-overview-wrapper">
    <table class="compare-overview-table">
      <thead>
        <tr>
          <th>Product</th>
          <th>Vendor</th>
          <th>Version</th>
          <th>Architecture</th>
          <th>Licensing</th>
        </tr>
      </thead>
      <tbody>
        {''.join(rows)}
      </tbody>
    </table>
    </div>
    '''


def _supported_cell(info):
    """Render a support indicator cell."""
    diff = info.get('differentiator', '')
    badge = f' <span class="compare-diff-badge" title="{escape(diff)}">&#9733;</span>' if diff else ''
    if info.get('supported'):
        detail = f' <span class="compare-detail">{info["detail"]}</span>' if info.get('detail') else ''
        return f'<td class="compare-supported"><span class="compare-check"></span>{detail}{badge}</td>'
    return '<td class="compare-unsupported"><span class="compare-dash"></span></td>'


def _feature_matrix(categories, vendors):
    vendor_headers = ''.join(
        f'<th class="compare-vendor-col">{v["product"]}</th>' for v in vendors
    )

    rows = []
    for cat in categories:
        col_count = 1 + len(vendors)
        rows.append(f'''
        <tr class="compare-matrix-cat-header">
          <td colspan="{col_count}"><strong>{cat['name']}</strong><span class="compare-cat-desc">{cat['description']}</span></td>
        </tr>''')

        for feat in cat['features']:
            vendor_cells = ''
            for v in vendors:
                info = feat['vendors'].get(v['id'], {'supported': False, 'detail': '', 'differentiator': ''})
                vendor_cells += _supported_cell(info)

            rows.append(f'''
            <tr>
              <td class="compare-feat-name">{feat['name']}</td>
              {vendor_cells}
            </tr>''')

    return f'''
    <h3 class="compare-section-title">Feature Comparison</h3>
    <div class="compare-matrix-wrapper">
    <table class="compare-matrix-table">
      <thead>
        <tr>
          <th class="compare-feat-col">Capability</th>
          {vendor_headers}
        </tr>
      </thead>
      <tbody>
        {''.join(rows)}
      </tbody>
    </table>
    </div>
    '''


def _feature_gap_analysis(categories, vendors):
    """Show features where vendors differ."""
    rows = []
    gap_count = 0
    for cat in categories:
        cat_gaps = []
        for feat in cat['features']:
            support = {}
            for v in vendors:
                info = feat['vendors'].get(v['id'], {})
                support[v['product']] = info.get('supported', False)
            if len(set(support.values())) > 1:
                supported = [n for n, s in support.items() if s]
                unsupported = [n for n, s in support.items() if not s]
                cat_gaps.append(f'''
                <tr>
                  <td class="compare-feat-name">{feat['name']}</td>
                  <td class="compare-supported">{', '.join(supported)}</td>
                  <td class="compare-unsupported">{', '.join(unsupported)}</td>
                </tr>''')
                gap_count += 1
        if cat_gaps:
            col_count = 3
            rows.append(f'''
            <tr class="compare-matrix-cat-header">
              <td colspan="{col_count}"><strong>{cat['name']}</strong></td>
            </tr>''')
            rows.extend(cat_gaps)

    if not rows:
        return ''

    return f'''
    <h3 class="compare-section-title">Feature Gap Analysis <span style="color:#64748b;font-weight:normal;font-size:0.85em;">({gap_count} differentiators)</span></h3>
    <div class="compare-matrix-wrapper">
    <table class="compare-matrix-table">
      <thead>
        <tr>
          <th class="compare-feat-col">Feature</th>
          <th>Supported By</th>
          <th>Not Supported By</th>
        </tr>
      </thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    </div>
    '''


def _architecture_comparison(arch_rows, vendors):
    if not arch_rows:
        return ''

    cards = []
    for v in vendors:
        arch_val = ''
        lic_val = ''
        for row in arch_rows:
            val = row['vendors'].get(v['id'], '')
            if row['aspect'] == 'Architecture':
                arch_val = val
            elif row['aspect'] == 'Licensing Model':
                lic_val = val
        cards.append(f'''
        <div class="compare-arch-card">
          <h4>{v['product']}</h4>
          <div class="compare-arch-row"><strong>Architecture</strong><p>{escape(arch_val)}</p></div>
          <div class="compare-arch-row"><strong>Licensing</strong><p>{escape(lic_val)}</p></div>
        </div>''')

    return f'''
    <h3 class="compare-section-title">Architecture & Licensing</h3>
    <div class="compare-arch-grid">{''.join(cards)}</div>
    '''


def _strengths_weaknesses(vendors):
    cards = []
    for v in vendors:
        strengths = ''.join(f'<li>{s}</li>' for s in v.get('strengths', [])) or '<li>-</li>'
        weaknesses = ''.join(f'<li>{w}</li>' for w in v.get('weaknesses', [])) or '<li>-</li>'
        cards.append(f'''
        <div class="compare-sw-card">
          <h4 class="compare-sw-vendor">{v['product']}</h4>
          <div class="compare-sw-section">
            <h5 class="compare-sw-plus">Strengths</h5>
            <ul>{strengths}</ul>
          </div>
          <div class="compare-sw-section">
            <h5 class="compare-sw-minus">Areas for Improvement</h5>
            <ul>{weaknesses}</ul>
          </div>
        </div>''')

    return f'''
    <h3 class="compare-section-title">Vendor Analysis</h3>
    <div class="compare-sw-grid">
      {''.join(cards)}
    </div>
    '''


def _whats_new(vendors):
    """Changelog timeline per vendor."""
    has_changelog = any(v.get('changelog') for v in vendors)
    if not has_changelog:
        return ''

    cards = []
    for v in vendors:
        entries = ''
        for cl in v.get('changelog', []):
            changes = ''.join(f'<li>{c}</li>' for c in cl.get('changes', []))
            entries += f'''
            <div class="compare-version-entry">
              <span class="compare-version-badge">v{cl['version']}</span>
              <span class="compare-version-date">{cl['date']}</span>
              <ul>{changes}</ul>
            </div>'''
        cards.append(f'''
        <div class="compare-sw-card">
          <h4 class="compare-sw-vendor">{v['product']}</h4>
          {entries}
        </div>''')

    return f'''
    <h3 class="compare-section-title">What's New</h3>
    <div class="compare-sw-grid">{''.join(cards)}</div>
    '''


def _migration_considerations(migration_matrix):
    """Migration pair cards."""
    if not migration_matrix:
        return ''

    cards = []
    for pair in migration_matrix:
        items = ''.join(f'<li>{c}</li>' for c in pair.get('considerations', []))
        cards.append(f'''
        <div class="compare-migration-pair">
          <h4>{pair['from_vendor']} &rarr; {pair['to_vendor']}</h4>
          <ul>{items}</ul>
        </div>''')

    return f'''
    <h3 class="compare-section-title">Migration Considerations</h3>
    <div class="compare-migration-grid">{''.join(cards)}</div>
    '''
