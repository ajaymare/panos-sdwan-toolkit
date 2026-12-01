"""Sizing algorithm for PA Firewall SD-WAN deployments.

Takes site requirements as input and recommends the best-fit PA model
for both Hub and Branch roles.

Tunnel calculation logic:
- Private ISP links: 1-to-1 tunnels (each branch private link -> matching hub private link)
- Public ISP links: 1-to-many tunnels (each branch public link -> ALL hub public links on ALL hubs)
"""

from .models import PA_MODELS, VM_MODELS, LICENSE_RECOMMENDATIONS, SECURITY_FEATURES, CLOUD_VM_PERFORMANCE


def _format_number(n):
    """Format large numbers with K/M suffixes."""
    if n >= 1_000_000:
        return f'{n / 1_000_000:.1f}M'
    if n >= 1_000:
        return f'{n / 1_000:.0f}K'
    return str(n)


def _get_throughput_key(security_features):
    """Determine which throughput metric to use based on enabled security features.

    Priority (worst-case throughput wins):
    1. SSL Decryption enabled -> ssl_decrypt_throughput (lowest)
    2. Threat Prevention enabled -> threat_throughput
    3. Neither -> ipsec_vpn_throughput (best case)
    """
    if security_features.get('ssl_decryption'):
        return 'ssl_decrypt_throughput'
    if security_features.get('threat_prevention'):
        return 'threat_throughput'
    return 'ipsec_vpn_throughput'


def _throughput_label(security_features):
    """Human-readable label for the throughput metric being used."""
    if security_features.get('ssl_decryption'):
        return 'SSL Decryption'
    if security_features.get('threat_prevention'):
        return 'Threat Prevention'
    return 'IPSec VPN'


def calculate_tunnels(num_hubs, hub_public_isps, hub_private_isps,
                      num_branches, branch_public_isps, branch_private_isps,
                      topology='hub-spoke'):
    """Calculate IPSec tunnel counts based on ISP types and topology.

    Hub-Spoke topology:
        Private links: 1-to-1 mapping -- each branch private link builds
            one tunnel to each hub's private link (per hub).
        Public links: 1-to-many -- each branch public link builds a tunnel
            to every public link on every hub.

    Full Mesh topology:
        Same as hub-spoke PLUS branch-to-branch tunnels -- each branch
        builds tunnels to every other branch via public links.

    Returns dict with per-branch, per-hub, and total tunnel counts + breakdown.
    """
    # Per branch: tunnels to ALL hubs
    branch_private_tunnels = branch_private_isps * hub_private_isps * num_hubs
    branch_public_tunnels = branch_public_isps * hub_public_isps * num_hubs
    tunnels_per_branch = branch_private_tunnels + branch_public_tunnels

    # Per hub: tunnels from ALL branches
    hub_private_tunnels = hub_private_isps * branch_private_isps * num_branches
    hub_public_tunnels = hub_public_isps * branch_public_isps * num_branches
    tunnels_per_hub = hub_private_tunnels + hub_public_tunnels

    # Full mesh: branch-to-branch tunnels via public links
    branch_to_branch_tunnels = 0
    if topology == 'full-mesh' and num_branches > 1:
        # Each branch builds public tunnels to every OTHER branch
        branch_to_branch_tunnels = branch_public_isps * branch_public_isps * (num_branches - 1)
        tunnels_per_branch += branch_to_branch_tunnels

    total_tunnels = (tunnels_per_hub * num_hubs) + (tunnels_per_branch * num_branches)

    breakdown = {
        'hub': {
            'private': f'{hub_private_isps} hub private x {branch_private_isps} branch private x {num_branches} branches = {hub_private_tunnels}',
            'public': f'{hub_public_isps} hub public x {branch_public_isps} branch public x {num_branches} branches = {hub_public_tunnels}',
        },
        'branch': {
            'private': f'{branch_private_isps} branch private x {hub_private_isps} hub private x {num_hubs} hubs = {branch_private_tunnels}',
            'public': f'{branch_public_isps} branch public x {hub_public_isps} hub public x {num_hubs} hubs = {branch_public_tunnels}',
        },
    }

    if topology == 'full-mesh' and num_branches > 1:
        breakdown['branch']['mesh'] = (
            f'{branch_public_isps} local public x {branch_public_isps} remote public x '
            f'{num_branches - 1} other branches = {branch_to_branch_tunnels}'
        )

    return {
        'tunnels_per_branch': tunnels_per_branch,
        'branch_private_tunnels': branch_private_tunnels,
        'branch_public_tunnels': branch_public_tunnels,
        'branch_to_branch_tunnels': branch_to_branch_tunnels,
        'tunnels_per_hub': tunnels_per_hub,
        'hub_private_tunnels': hub_private_tunnels,
        'hub_public_tunnels': hub_public_tunnels,
        'total_tunnels': total_tunnels,
        'topology': topology,
        'breakdown': breakdown,
    }


def _find_shortfalls(specs, required_throughput, concurrent_sessions, num_tunnels,
                     throughput_key, tp_label):
    """List the requirements a model cannot meet (empty when it meets all)."""
    shortfalls = []
    if specs[throughput_key] < required_throughput:
        shortfalls.append(
            f'{tp_label} throughput {_format_number(specs[throughput_key])} Mbps '
            f'< required {_format_number(required_throughput)} Mbps')
    if specs['max_sessions'] < concurrent_sessions:
        shortfalls.append(
            f'sessions {_format_number(specs["max_sessions"])} '
            f'< required {_format_number(concurrent_sessions)}')
    if num_tunnels > 0 and specs['max_sdwan_tunnels'] < num_tunnels:
        shortfalls.append(
            f'SD-WAN IPSec tunnels {specs["max_sdwan_tunnels"]:,} '
            f'< required {num_tunnels:,}')
    return shortfalls


def _find_best_model(required_throughput, concurrent_sessions, num_tunnels,
                     role, security_features, platform='hardware', headroom_pct=30):
    """Find the best-fit PA model based on throughput, sessions, and tunnels.

    Two-tier candidate selection:
    1. Models meeting all requirements WITH headroom (ideal)
    2. Models meeting all raw requirements but not full headroom (close fit)

    Picks the smallest model from tier 1 if available, otherwise the closest
    fit from tier 2. This avoids jumping to a massively oversized model when
    a closer-fit device covers the raw requirement with reasonable headroom.

    Returns (model_name, specs, rationale, alternative).
    """
    headroom_factor = 1 + (headroom_pct / 100)  # 1.3 for 30%
    throughput_key = _get_throughput_key(security_features)
    tp_label = _throughput_label(security_features)
    rationale = []

    # Select model catalog
    models = VM_MODELS if platform == 'virtual' else PA_MODELS

    # Sized-up requirements (with headroom baked in)
    sized_throughput = int(required_throughput * headroom_factor)
    sized_sessions = int(concurrent_sessions * headroom_factor)
    sized_tunnels = int(num_tunnels * headroom_factor)

    rationale.append(
        f'Required throughput: {_format_number(required_throughput)} Mbps '
        f'(using {tp_label} throughput)'
    )
    rationale.append(f'Required concurrent sessions: {_format_number(concurrent_sessions)}')
    rationale.append(f'Required SD-WAN IPSec tunnels: {_format_number(num_tunnels)}')
    rationale.append(f'Target headroom: {headroom_pct}%')

    # Security features summary
    enabled = [SECURITY_FEATURES[k]['label'] for k in SECURITY_FEATURES
               if security_features.get(k)]
    if enabled:
        rationale.append(f'Security features: {", ".join(enabled)}')
    else:
        rationale.append('Security features: None (IPSec VPN only)')

    rationale.append(f'Platform: {platform.title()}')
    rationale.append(f'Site role: {role.title()}')

    # Tier 1: meets all requirements WITH full headroom
    full_headroom = []
    # Tier 2: meets raw requirements but not full headroom on every dimension
    close_fit = []

    for model_name, specs in models.items():
        tp = specs[throughput_key]
        sess = specs['max_sessions']
        tun = specs['max_sdwan_tunnels']

        # Must meet raw requirements (no headroom) — hard floor
        if tp < required_throughput or sess < concurrent_sessions:
            continue
        if num_tunnels > 0 and tun < num_tunnels:
            continue

        # Check if full headroom is met on all dimensions
        if (tp >= sized_throughput and sess >= sized_sessions and
                (num_tunnels == 0 or tun >= sized_tunnels)):
            full_headroom.append((model_name, specs))
        else:
            close_fit.append((model_name, specs))

    # Pick from best available tier — but prefer a close_fit model when the
    # full_headroom model is massively oversized.
    # Example: 10K tunnels required -> PA-5430 (12K) is a better fit than
    # PA-5440 (24K) even though PA-5430 only has 20% headroom on tunnels.
    if full_headroom and close_fit:
        fh_name, fh_specs = full_headroom[0]
        # Find the best close-fit: largest model that doesn't exceed the
        # full-headroom model's capacity (i.e. one tier below it)
        best_cf = None
        for cf_name, cf_specs in reversed(close_fit):
            # Only consider close-fit models smaller than the full-headroom pick
            if cf_specs[throughput_key] <= fh_specs[throughput_key]:
                best_cf = (cf_name, cf_specs)
                break
        if best_cf:
            cf_name, cf_specs = best_cf
            fh_tun = fh_specs['max_sdwan_tunnels']
            cf_tun = cf_specs['max_sdwan_tunnels']
            # If full-headroom model has >1.5x the tunnels of the close-fit
            # model, the close-fit is a much better recommendation
            oversized = (num_tunnels > 0 and fh_tun > cf_tun * 1.5)
            if not oversized:
                fh_tp = fh_specs[throughput_key]
                cf_tp = cf_specs[throughput_key]
                oversized = (fh_tp > cf_tp * 2)
            if oversized:
                candidates = [best_cf]
                headroom_met = False
            else:
                candidates = full_headroom
                headroom_met = True
        else:
            candidates = full_headroom
            headroom_met = True
    elif full_headroom:
        candidates = full_headroom
        headroom_met = True
    elif close_fit:
        candidates = close_fit
        headroom_met = False
    else:
        # Closest model = best worst-case coverage across the requirements
        # (not simply the largest -- e.g. PA-5580 has more SD-WAN tunnels than PA-7500)
        def _coverage(item):
            sp = item[1]
            ratios = [sp[throughput_key] / required_throughput if required_throughput else 1,
                      sp['max_sessions'] / concurrent_sessions if concurrent_sessions else 1]
            if num_tunnels > 0:
                ratios.append(sp['max_sdwan_tunnels'] / num_tunnels)
            return min(ratios)
        largest = max(models.items(), key=lambda it: (_coverage(it), it[1][throughput_key]))
        shortfalls = _find_shortfalls(
            largest[1], required_throughput, concurrent_sessions,
            num_tunnels, throughput_key, tp_label)
        rationale.append(
            f'No available model meets the requirements. Closest available model '
            f'({largest[0]}) falls short: {"; ".join(shortfalls)}'
        )
        return largest[0], largest[1], rationale, None

    # Prefer models matching the role, but don't massively oversize
    role_preferred = []
    for model_name, specs in candidates:
        rec_role = specs['recommended_role']
        if rec_role == 'both' or rec_role == role:
            role_preferred.append((model_name, specs))

    smallest = candidates[0]
    smallest_tp = smallest[1][throughput_key]

    if role_preferred:
        rp = role_preferred[0]
        rp_tp = rp[1][throughput_key]
        # If role-preferred model is >2x the smallest candidate's throughput,
        # the smallest candidate is a better fit — avoid massive oversizing
        if rp_tp > smallest_tp * 2 and rp[0] != smallest[0]:
            pick = smallest
            rationale.append(
                f'Selected {pick[0]} -- closest fit meeting requirements '
                f'(role-preferred {rp[0]} at {_format_number(rp_tp)} Mbps would be '
                f'{rp_tp / sized_throughput:.1f}x oversized)'
            )
        else:
            pick = rp
            rationale.append(
                f'Selected {pick[0]} -- best fit for {role} deployments'
            )
    else:
        pick = smallest
        rationale.append(
            f'Selected {pick[0]} -- closest fit meeting requirements '
            f'(no {role}-specific model available at this tier)'
        )

    if not headroom_met:
        rationale.append(
            f'Note: {headroom_pct}% headroom target not fully met on all dimensions — '
            f'this is the closest-fit model without jumping to a significantly larger device'
        )

    # Find alternative (next model up)
    all_models = list(models.keys())
    pick_idx = all_models.index(pick[0])
    alternative = None
    if pick_idx + 1 < len(all_models):
        alt_name = all_models[pick_idx + 1]
        alternative = {'model': alt_name, 'specs': models[alt_name]}

    # Add headroom info
    specs = pick[1]
    tp_headroom = ((specs[throughput_key] - required_throughput) / required_throughput * 100)
    sess_headroom = ((specs['max_sessions'] - concurrent_sessions) / concurrent_sessions * 100)
    tun_headroom = ((specs['max_sdwan_tunnels'] - num_tunnels) / num_tunnels * 100) if num_tunnels > 0 else 100
    rationale.append(
        f'Headroom -- Throughput: {tp_headroom:.0f}%, '
        f'Sessions: {sess_headroom:.0f}%, '
        f'Tunnels: {tun_headroom:.0f}%'
    )

    return pick[0], pick[1], rationale, alternative


# Series in preference order for each role
_BRANCH_SERIES = ['PA-400', 'PA-500', 'PA-1400']
_HUB_SERIES = ['PA-400', 'PA-500', 'PA-1400', 'PA-3400', 'PA-5400', 'PA-5500', 'PA-7500']

# Maximum number of alternative options to show per role
_MAX_OPTIONS = 2


def _find_series_options(required_throughput, concurrent_sessions, num_tunnels,
                         security_features, series_list, headroom_pct=30,
                         max_options=_MAX_OPTIONS):
    """Find the best model from each hardware series that meets requirements.

    Uses two-tier selection per series:
    1. Smallest model meeting all requirements WITH headroom
    2. Smallest model meeting raw requirements (close fit)

    Returns up to max_options dicts, one per qualifying series:
        [{'model': str, 'specs': dict, 'rationale': list, 'alternative': dict|None, 'series': str}, ...]
    """
    headroom_factor = 1 + (headroom_pct / 100)
    throughput_key = _get_throughput_key(security_features)

    sized_throughput = int(required_throughput * headroom_factor)
    sized_sessions = int(concurrent_sessions * headroom_factor)
    sized_tunnels = int(num_tunnels * headroom_factor)

    options = []
    for series in series_list:
        # Collect models in this series
        series_models = [(name, specs) for name, specs in PA_MODELS.items()
                         if specs['series'] == series]
        if not series_models:
            continue

        # Two-tier: collect full headroom and close fit candidates
        full_hr = []
        close_cf = []
        for model_name, specs in series_models:
            tp = specs[throughput_key]
            sess = specs['max_sessions']
            tun = specs['max_sdwan_tunnels']
            if tp < required_throughput or sess < concurrent_sessions:
                continue
            if num_tunnels > 0 and tun < num_tunnels:
                continue
            if (tp >= sized_throughput and sess >= sized_sessions and
                    (num_tunnels == 0 or tun >= sized_tunnels)):
                full_hr.append((model_name, specs))
            else:
                close_cf.append((model_name, specs))

        # Pick best: prefer close-fit when full-headroom would be oversized
        best = None
        headroom_met = True
        if full_hr and close_cf:
            fh = full_hr[0][1]
            cf = close_cf[-1][1]  # largest close-fit in series
            fh_tun = fh['max_sdwan_tunnels']
            cf_tun = cf['max_sdwan_tunnels']
            if (num_tunnels > 0 and fh_tun > cf_tun * 1.5) or (fh[throughput_key] > cf[throughput_key] * 2):
                best = close_cf[-1]
                headroom_met = False
            else:
                best = full_hr[0]
        elif full_hr:
            best = full_hr[0]
        elif close_cf:
            best = close_cf[-1]  # largest close-fit
            headroom_met = False

        if not best:
            continue

        model_name, specs = best
        tp_label = _throughput_label(security_features)
        rationale = [
            f'Required throughput: {_format_number(required_throughput)} Mbps (using {tp_label} throughput)',
            f'Required concurrent sessions: {_format_number(concurrent_sessions)}',
            f'Required SD-WAN IPSec tunnels: {_format_number(num_tunnels)}',
            f'Target headroom: {headroom_pct}%',
            f'Series: {series}',
            f'Selected {model_name} -- best-fit {series} model for requirements',
        ]

        if not headroom_met:
            rationale.append(
                f'Note: {headroom_pct}% headroom target not fully met — '
                f'closest fit without jumping to a significantly larger device'
            )

        tp_headroom = ((specs[throughput_key] - required_throughput) / required_throughput * 100)
        sess_headroom = ((specs['max_sessions'] - concurrent_sessions) / concurrent_sessions * 100)
        tun_headroom = ((specs['max_sdwan_tunnels'] - num_tunnels) / num_tunnels * 100) if num_tunnels > 0 else 100
        rationale.append(
            f'Headroom -- Throughput: {tp_headroom:.0f}%, '
            f'Sessions: {sess_headroom:.0f}%, Tunnels: {tun_headroom:.0f}%'
        )

        # Find alternative within same series
        alt = None
        idx = series_models.index((model_name, specs))
        if idx + 1 < len(series_models):
            alt_name, alt_specs = series_models[idx + 1]
            alt = {'model': alt_name, 'specs': alt_specs}

        options.append({
            'model': model_name,
            'specs': specs,
            'rationale': rationale,
            'alternative': alt,
            'series': series,
        })

        if len(options) >= max_options:
            break

    return options


def _unsupported_warnings(hub_model, hub_shortfalls, branch_model, branch_shortfalls,
                          hub_vm_result):
    """Human-readable warnings for roles where no available device fits."""
    warnings = []
    for label, model, shortfalls in (
            ('Hub', hub_model, hub_shortfalls),
            ('Branch', branch_model, branch_shortfalls),
            ('Hub (VM-Series)', hub_vm_result['model'] if hub_vm_result else None,
             hub_vm_result['shortfalls'] if hub_vm_result else [])):
        if shortfalls:
            warnings.append(
                f'{label}: no available device supports these requirements. '
                f'Closest available ({model}) falls short -- {"; ".join(shortfalls)}.'
            )
    return warnings


def calculate_sizing(inputs):
    """Run the sizing calculator.

    Args:
        inputs: dict with keys:
            num_hubs: int
            num_branches: int
            hub_public_isps: int
            hub_private_isps: int
            branch_public_isps: int
            branch_private_isps: int
            hub_bandwidth_mbps: int
            branch_bandwidth_mbps: int
            hub_sessions: int
            branch_sessions: int
            threat_prevention: bool
            ssl_decryption: bool
            url_filtering: bool
            wildfire: bool
            dns_security: bool
            hub_ha: bool
            branch_ha_count: int
            vm_series: bool (include VM-Series hub recommendation)

    Returns:
        dict with hub, branch, (optional hub_virtual), tunnel_calc,
        licensing, summary.
    """
    num_hubs = inputs.get('num_hubs', 1)
    num_branches = inputs.get('num_branches', 1)
    hub_public_isps = inputs.get('hub_public_isps', 1)
    hub_private_isps = inputs.get('hub_private_isps', 1)
    branch_public_isps = inputs.get('branch_public_isps', 1)
    branch_private_isps = inputs.get('branch_private_isps', 0)
    hub_bandwidth = inputs.get('hub_bandwidth_mbps', 1000)
    branch_bandwidth = inputs.get('branch_bandwidth_mbps', 100)
    topology = inputs.get('topology', 'hub-spoke')
    hub_ha = inputs.get('hub_ha', False)
    branch_ha_count = inputs.get('branch_ha_count', 0)
    vm_series = inputs.get('vm_series', False)

    # Auto-derive concurrent sessions from throughput
    # Rule of thumb: ~500 sessions per Mbps of throughput
    hub_sessions = inputs.get('hub_sessions', hub_bandwidth * 500)
    branch_sessions = inputs.get('branch_sessions', branch_bandwidth * 500)

    # Security features dict
    security_features = {
        'threat_prevention': inputs.get('threat_prevention', False),
        'ssl_decryption': inputs.get('ssl_decryption', False),
        'url_filtering': inputs.get('url_filtering', False),
        'wildfire': inputs.get('wildfire', False),
        'dns_security': inputs.get('dns_security', False),
    }

    # --- Calculate tunnels from ISP links ---
    tunnel_calc = calculate_tunnels(
        num_hubs=num_hubs,
        hub_public_isps=hub_public_isps,
        hub_private_isps=hub_private_isps,
        num_branches=num_branches,
        branch_public_isps=branch_public_isps,
        branch_private_isps=branch_private_isps,
        topology=topology,
    )

    hub_tunnels = tunnel_calc['tunnels_per_hub']
    branch_tunnels = tunnel_calc['tunnels_per_branch']

    # --- Hub sizing (Hardware) ---
    hub_model, hub_specs, hub_rationale, hub_alt = _find_best_model(
        required_throughput=hub_bandwidth,
        concurrent_sessions=hub_sessions,
        num_tunnels=hub_tunnels,
        role='hub',
        security_features=security_features,
        platform='hardware',
    )

    # --- Hub sizing (VM-Series) — only when VM-Series enabled ---
    hub_vm_result = None
    if vm_series:
        vm_model, vm_specs, vm_rationale, vm_alt = _find_best_model(
            required_throughput=hub_bandwidth,
            concurrent_sessions=hub_sessions,
            num_tunnels=hub_tunnels,
            role='hub',
            security_features=security_features,
            platform='virtual',
        )
        hub_vm_result = {
            'model': vm_model,
            'specs': vm_specs,
            'rationale': vm_rationale,
            'alternative': vm_alt,
            'platform': 'virtual',
            'inputs': {
                'bandwidth_mbps': hub_bandwidth,
                'tunnels': hub_tunnels,
                'sessions': hub_sessions,
            },
            'isps': {
                'public': hub_public_isps,
                'private': hub_private_isps,
                'total': hub_public_isps + hub_private_isps,
            },
        }

    # --- Branch sizing (always Hardware) ---
    branch_model, branch_specs, branch_rationale, branch_alt = _find_best_model(
        required_throughput=branch_bandwidth,
        concurrent_sessions=branch_sessions,
        num_tunnels=branch_tunnels,
        role='branch',
        security_features=security_features,
        platform='hardware',
    )

    # --- Flag roles that no single device can support ---
    tp_key = _get_throughput_key(security_features)
    tp_lbl = _throughput_label(security_features)
    hub_shortfalls = _find_shortfalls(hub_specs, hub_bandwidth, hub_sessions,
                                      hub_tunnels, tp_key, tp_lbl)
    branch_shortfalls = _find_shortfalls(branch_specs, branch_bandwidth, branch_sessions,
                                         branch_tunnels, tp_key, tp_lbl)
    vm_shortfalls = []
    if hub_vm_result:
        vm_shortfalls = _find_shortfalls(hub_vm_result['specs'], hub_bandwidth, hub_sessions,
                                         hub_tunnels, tp_key, tp_lbl)
        hub_vm_result['shortfalls'] = vm_shortfalls
        hub_vm_result['supported'] = not vm_shortfalls

    # --- Hub options from multiple series ---
    hub_options = _find_series_options(
        required_throughput=hub_bandwidth,
        concurrent_sessions=hub_sessions,
        num_tunnels=hub_tunnels,
        security_features=security_features,
        series_list=_HUB_SERIES,
    )

    # --- Branch options from multiple series ---
    branch_options = _find_series_options(
        required_throughput=branch_bandwidth,
        concurrent_sessions=branch_sessions,
        num_tunnels=branch_tunnels,
        security_features=security_features,
        series_list=_BRANCH_SERIES,
    )

    # --- Licensing ---
    licenses = []
    licenses.append({
        **LICENSE_RECOMMENDATIONS['sdwan'],
        'applies_to': 'All devices',
    })

    # Count enabled security features
    sec_count = sum(1 for v in security_features.values() if v)

    if sec_count >= 3:
        # Recommend BPLA bundle when 3+ features enabled
        licenses.append({
            **LICENSE_RECOMMENDATIONS['bpla'],
            'applies_to': 'All devices',
            'note': 'Recommended bundle — includes Threat Prevention, WildFire, URL Filtering, DNS Security, and SD-WAN',
        })
    else:
        if security_features['threat_prevention']:
            licenses.append({
                **LICENSE_RECOMMENDATIONS['threat_prevention'],
                'applies_to': 'All devices',
            })
        if security_features['url_filtering']:
            licenses.append({
                **LICENSE_RECOMMENDATIONS['url_filtering'],
                'applies_to': 'All devices',
            })
        if security_features['wildfire']:
            licenses.append({
                **LICENSE_RECOMMENDATIONS['wildfire'],
                'applies_to': 'All devices',
            })
        if security_features['dns_security']:
            licenses.append({
                **LICENSE_RECOMMENDATIONS['dns_security'],
                'applies_to': 'All devices',
            })
        if not security_features['threat_prevention']:
            licenses.append({
                **LICENSE_RECOMMENDATIONS['threat_prevention'],
                'applies_to': 'Optional',
                'note': 'Consider enabling for branch security',
            })

    if security_features['ssl_decryption']:
        licenses.append({
            **LICENSE_RECOMMENDATIONS['ssl_decryption'],
            'applies_to': 'All devices',
            'note': 'No additional license required — included in PAN-OS. Ensure sufficient throughput headroom.',
        })

    licenses.append({
        **LICENSE_RECOMMENDATIONS['adem'],
        'applies_to': 'Optional',
        'note': 'Recommended for SD-WAN visibility and monitoring',
    })

    # --- Device counts ---
    hub_devices = num_hubs * (2 if hub_ha else 1)
    branch_ha_count = min(branch_ha_count, num_branches)
    branch_non_ha = num_branches - branch_ha_count
    branch_devices = (branch_ha_count * 2) + branch_non_ha
    total_devices = hub_devices + branch_devices

    result = {
        'hub': {
            'model': hub_model,
            'specs': hub_specs,
            'rationale': hub_rationale,
            'alternative': hub_alt,
            'supported': not hub_shortfalls,
            'shortfalls': hub_shortfalls,
            'device_count': hub_devices,
            'platform': 'hardware',
            'inputs': {
                'bandwidth_mbps': hub_bandwidth,
                'tunnels': hub_tunnels,
                'sessions': hub_sessions,
            },
            'isps': {
                'public': hub_public_isps,
                'private': hub_private_isps,
                'total': hub_public_isps + hub_private_isps,
            },
        },
        'branch': {
            'model': branch_model,
            'specs': branch_specs,
            'rationale': branch_rationale,
            'alternative': branch_alt,
            'supported': not branch_shortfalls,
            'shortfalls': branch_shortfalls,
            'device_count': branch_devices,
            'platform': 'hardware',
            'inputs': {
                'bandwidth_mbps': branch_bandwidth,
                'tunnels': branch_tunnels,
                'sessions': branch_sessions,
            },
            'isps': {
                'public': branch_public_isps,
                'private': branch_private_isps,
                'total': branch_public_isps + branch_private_isps,
            },
        },
        'tunnel_calc': tunnel_calc,
        'warnings': _unsupported_warnings(hub_model, hub_shortfalls, branch_model,
                                          branch_shortfalls, hub_vm_result),
        'licensing': licenses,
        'security_features': security_features,
        'vm_series': vm_series,
        'summary': {
            'num_hubs': num_hubs,
            'num_branches': num_branches,
            'topology': topology,
            'hub_ha': hub_ha,
            'branch_ha_count': branch_ha_count,
            'threat_prevention': security_features['threat_prevention'],
            'ssl_decryption': security_features['ssl_decryption'],
            'url_filtering': security_features['url_filtering'],
            'wildfire': security_features['wildfire'],
            'dns_security': security_features['dns_security'],
            'total_devices': total_devices,
            'hub_devices': hub_devices,
            'branch_devices': branch_devices,
            'vm_series': vm_series,
        },
        'inputs': inputs,
    }

    if hub_vm_result:
        hub_vm_result['device_count'] = hub_devices
        # Enrich with cloud-specific performance data
        vm_model_name = hub_vm_result['model']
        cloud_perf = {}
        for provider, pdata in CLOUD_VM_PERFORMANCE.items():
            if vm_model_name in pdata['models']:
                cloud_perf[provider] = {
                    'label': pdata['label'],
                    'note': pdata['note'],
                    **pdata['models'][vm_model_name],
                }
        hub_vm_result['cloud_performance'] = cloud_perf
        result['hub_virtual'] = hub_vm_result

    # Enrich hub options with shared fields
    for opt in hub_options:
        opt['device_count'] = hub_devices
        opt['platform'] = 'hardware'
        opt['inputs'] = {
            'bandwidth_mbps': hub_bandwidth,
            'tunnels': hub_tunnels,
            'sessions': hub_sessions,
        }
        opt['isps'] = {
            'public': hub_public_isps,
            'private': hub_private_isps,
            'total': hub_public_isps + hub_private_isps,
        }
    result['hub_options'] = hub_options

    # Enrich branch options with shared fields
    for opt in branch_options:
        opt['device_count'] = branch_devices
        opt['platform'] = 'hardware'
        opt['inputs'] = {
            'bandwidth_mbps': branch_bandwidth,
            'tunnels': branch_tunnels,
            'sessions': branch_sessions,
        }
        opt['isps'] = {
            'public': branch_public_isps,
            'private': branch_private_isps,
            'total': branch_public_isps + branch_private_isps,
        }
    result['branch_options'] = branch_options

    return result
