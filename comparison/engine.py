"""SD-WAN vendor comparison engine — multi-vendor, no exposed ratings."""

from datetime import date, datetime
from vendor_knowledge.schema import load_vendor, FEATURE_CATEGORIES


def compare_vendors(vendor_names: list, focus_categories: list = None) -> dict:
    """Compare N SD-WAN vendors across all feature categories.

    Args:
        vendor_names: List of vendor IDs (e.g., ['panos_sdwan', 'fortinet_sdwan']).
        focus_categories: Optional list of category names to include.

    Returns a dict with vendor info, category-grouped features showing
    supported/detail per vendor, and per-vendor strengths/weaknesses.
    No numeric ratings or scores are exposed.
    """
    if len(vendor_names) < 2:
        raise ValueError('At least 2 vendors required for comparison')

    # Load all vendors
    vendors_data = {}
    for vid in vendor_names:
        vendors_data[vid] = load_vendor(vid)

    # Build vendor info list
    vendors = []
    for vid in vendor_names:
        v = vendors_data[vid]
        vendors.append({
            'id': vid,
            'vendor': v['vendor'],
            'product': v['product'],
            'version': v['version'],
            'last_updated': v.get('last_updated', ''),
            'architecture': v.get('architecture', ''),
            'licensing': v.get('licensing', ''),
            'strengths': v.get('strengths', []),
            'weaknesses': v.get('weaknesses', []),
            'changelog': v.get('changelog', []),
        })

    # Build categories with feature comparison
    categories = []
    total_features = 0

    for cat_name, cat_meta in FEATURE_CATEGORIES.items():
        if focus_categories and cat_name not in focus_categories:
            continue

        # Collect features per vendor for this category
        vendor_features = {}
        for vid in vendor_names:
            vendor_features[vid] = {
                f['name']: f for f in _get_features(vendors_data[vid], cat_name)
            }

        # Union of all feature names, preserving insertion order
        all_names = list(dict.fromkeys(
            name
            for vid in vendor_names
            for name in vendor_features[vid]
        ))

        cat_features = []
        for fname in all_names:
            per_vendor = {}
            for vid in vendor_names:
                feat = vendor_features[vid].get(fname)
                if feat:
                    diff = feat.get('differentiator', False)
                    # Convert boolean differentiator to string for HTML rendering
                    if diff is True:
                        diff = 'Key differentiator'
                    elif not diff:
                        diff = ''
                    per_vendor[vid] = {
                        'supported': feat.get('supported', False),
                        'detail': feat.get('detail', ''),
                        'differentiator': diff,
                    }
                else:
                    per_vendor[vid] = {
                        'supported': False,
                        'detail': '',
                        'differentiator': '',
                    }
            cat_features.append({
                'name': fname,
                'vendors': per_vendor,
            })

        total_features += len(cat_features)
        categories.append({
            'name': cat_name,
            'description': cat_meta['description'],
            'features': cat_features,
        })

    result = {
        'vendors': vendors,
        'categories': categories,
        'total_features': total_features,
    }

    result['category_coverage'] = _calculate_category_coverage(result)
    result['executive_summary'] = _generate_executive_summary(result)
    result['architecture_comparison'] = _generate_architecture_comparison(vendors)
    result['migration_matrix'] = _generate_migration_matrix(vendors)
    result['vendor_freshness'] = _get_vendor_freshness(vendors)

    return result


def _calculate_category_coverage(result: dict) -> list:
    """Per-category coverage percentage per vendor."""
    vendors = result['vendors']
    coverage = []
    for cat in result['categories']:
        total = len(cat['features'])
        vendor_cov = {}
        for v in vendors:
            supported = sum(
                1 for f in cat['features']
                if f['vendors'].get(v['id'], {}).get('supported')
            )
            vendor_cov[v['id']] = {
                'supported': supported,
                'total': total,
                'pct': round(supported / total * 100) if total else 0,
            }
        coverage.append({
            'name': cat['name'],
            'description': cat['description'],
            'total': total,
            'vendors': vendor_cov,
        })
    return coverage


def _generate_executive_summary(result: dict) -> dict:
    """Executive narrative with coverage stats and differentiator count."""
    vendors = result['vendors']
    total = result['total_features']

    vendor_coverage = []
    for v in vendors:
        supported = sum(
            1 for cat in result['categories']
            for f in cat['features']
            if f['vendors'].get(v['id'], {}).get('supported')
        )
        vendor_coverage.append({
            'id': v['id'],
            'product': v['product'],
            'supported': supported,
            'total': total,
            'pct': round(supported / total * 100) if total else 0,
        })

    diff_count = 0
    for cat in result['categories']:
        for f in cat['features']:
            support_set = {
                f['vendors'].get(v['id'], {}).get('supported', False)
                for v in vendors
            }
            if len(support_set) > 1:
                diff_count += 1

    narrative = (
        f"Comparison of {len(vendors)} SD-WAN solutions across "
        f"{total} capabilities in {len(result['categories'])} categories. "
        f"{diff_count} features show differentiation between vendors."
    )

    return {
        'narrative': narrative,
        'vendor_coverage': vendor_coverage,
        'differentiator_count': diff_count,
    }


def _generate_architecture_comparison(vendors: list) -> list:
    """Side-by-side architecture and licensing rows."""
    aspects = [
        ('Architecture', 'architecture'),
        ('Licensing Model', 'licensing'),
    ]
    rows = []
    for label, key in aspects:
        vendor_vals = {v['id']: v.get(key, '') for v in vendors}
        rows.append({'aspect': label, 'vendors': vendor_vals})
    return rows


def _generate_migration_matrix(vendors: list) -> list:
    """Migration considerations for each vendor pair."""
    pairs = []
    for i, v_from in enumerate(vendors):
        for j, v_to in enumerate(vendors):
            if i == j:
                continue
            pairs.append({
                'from_vendor': v_from['product'],
                'from_id': v_from['id'],
                'to_vendor': v_to['product'],
                'to_id': v_to['id'],
                'considerations': [
                    f"SD-WAN policies require manual translation from {v_from['product']} to {v_to['product']}",
                    "Plan parallel tunnel infrastructure during transition (30-60 day overlap)",
                    "BGP/OSPF routing configurations may differ significantly",
                    f"Security policies need recreation in {v_to['product']} management console",
                    f"Train operations team on {v_to['product']} management platform",
                    "Migrate site-by-site starting with non-critical branches",
                ],
            })
    return pairs


def _get_vendor_freshness(vendors: list) -> list:
    """Vendor data freshness indicators."""
    today = date.today()
    freshness = []
    for v in vendors:
        last_updated = v.get('last_updated', '')
        months_old = 0
        status = 'green'
        if last_updated:
            try:
                updated_date = datetime.strptime(last_updated, '%Y-%m-%d').date()
                delta = (today.year - updated_date.year) * 12 + (today.month - updated_date.month)
                months_old = max(0, delta)
                if months_old > 6:
                    status = 'red'
                elif months_old > 3:
                    status = 'yellow'
            except ValueError:
                status = 'yellow'
        freshness.append({
            'id': v['id'],
            'product': v['product'],
            'last_updated': last_updated,
            'freshness': status,
            'months_old': months_old,
        })
    return freshness


def _get_features(vendor: dict, category: str) -> list:
    """Get features for a category from vendor data."""
    cat_data = vendor.get('categories', {}).get(category, {})
    return cat_data.get('features', [])
