"""Build the PAN-OS SD-WAN solution architecture document from wizard answers."""

import os
import re
import tempfile
from datetime import date

from architecture import content as C
from architecture import diagrams as D
from architecture.docx_builder import TBC, render
from sizing.calculator import (
    calculate_tunnels, _find_best_model, _find_shortfalls,
    _get_throughput_key, _throughput_label,
)
from sizing.models import PA_MODELS

LINK_NAMES = {
    'broadband': 'Broadband', 'fiber': 'Fiber / DIA', 'mpls': 'MPLS', 'lte': 'LTE / 5G',
    'satellite': 'Satellite', 'p2p': 'Private Link (P2P)', 'cable': 'Cable',
}
PRIVATE_LINKS = {'mpls', 'p2p'}
DRIVERS = {
    'mpls_cost': 'MPLS cost reduction', 'saas': 'SaaS / cloud application performance',
    'consolidation': 'Branch consolidation (one platform for networking and security)',
    'security': 'Unified security policy across sites', 'resilience': 'WAN resilience and availability',
    'agility': 'Faster site onboarding (zero-touch provisioning)', 'visibility': 'Application and WAN visibility',
}
TOPOLOGIES = {
    'hub-spoke': 'Hub-and-spoke',
    'hub-spoke-b2b': 'Hub-and-spoke with branch-to-branch via hub',
    'full-mesh': 'Full mesh',
}
SUBS = {
    'tp': 'Threat Prevention', 'url': 'Advanced URL Filtering', 'dns': 'DNS Security',
    'wf': 'WildFire', 'ssl': 'SSL decryption',
}


# --------------------------------------------------------------------------- helpers

def _s(a, k, default=''):
    v = a.get(k)
    return str(v).strip() if v not in (None, '') else default


def _i(a, k, default):
    try:
        return max(0, int(float(_s(a, k, str(default)))))
    except ValueError:
        return default


def _b(a, k, default=False):
    v = a.get(k)
    if isinstance(v, bool):
        return v
    if v in (None, ''):
        return default
    return str(v).lower() in ('1', 'true', 'yes', 'on')


def _list(a, k):
    v = a.get(k) or []
    return [str(x) for x in v] if isinstance(v, list) else [x for x in str(v).split(',') if x]


def _lines(text):
    return [ln.strip() for ln in str(text or '').splitlines() if ln.strip()]


def _cols(line, n):
    parts = [p.strip() for p in line.split('|')]
    return (parts + [''] * n)[:n]


def tbc(v):
    return v if v else TBC


def _num(x):
    return f'{x:,}'


def normalize(a):
    """Turn raw wizard answers into typed values with defaults."""
    n = dict(a)
    n['customer'] = _s(a, 'customer') or 'Customer'
    n['mgmt'] = 'scm' if _s(a, 'mgmt', 'panorama') == 'scm' else 'panorama'
    n['panorama_ha'] = _b(a, 'panorama_ha', True)
    n['deployment_model'] = _s(a, 'deployment_model', 'classic')
    n['panos_version'] = _s(a, 'panos_version', '11.2')
    n['plugin_version'] = _s(a, 'plugin_version')
    n['topology_type'] = _s(a, 'topology_type', 'hub-spoke')
    n['regions'] = max(1, _i(a, 'regions', 1))
    n['hubs_per_region'] = max(1, _i(a, 'hubs_per_region', 2))
    n['num_branches'] = max(1, _i(a, 'num_branches', 10))
    n['hub_ha'] = _b(a, 'hub_ha', False)
    n['branch_ha_count'] = _i(a, 'branch_ha_count', 0)
    n['hub_bandwidth'] = max(1, _i(a, 'hub_bandwidth', 1000))
    n['branch_bandwidth'] = max(1, _i(a, 'branch_bandwidth', 100))
    n['hub_public'] = _i(a, 'hub_public_isps', 1)
    n['hub_private'] = _i(a, 'hub_private_isps', 0)
    n['branch_public'] = _i(a, 'branch_public_isps', 1)
    n['branch_private'] = _i(a, 'branch_private_isps', 0)
    n['link_types'] = [x for x in _list(a, 'link_types') if x in LINK_NAMES] or ['broadband']
    n['link_labels'] = [LINK_NAMES[x] for x in n['link_types']]
    n['saas_label'] = _s(a, 'saas_apps').split(',')[0].strip() or 'Internet / SaaS'
    n['dia_model'] = _s(a, 'dia_model', 'local')
    n['dia_anypath'] = _b(a, 'dia_anypath')
    n['prisma_access'] = _b(a, 'prisma_access')
    n['adem'] = _b(a, 'adem')
    n['pq_ppk'] = _b(a, 'pq_ppk')
    n['cluster_auth'] = _s(a, 'cluster_auth', 'psk')
    n['path_monitor'] = _s(a, 'path_monitor', 'aggressive')
    n['routing_protocol'] = _s(a, 'routing_protocol', 'bgp')
    n['routing_engine'] = _s(a, 'routing_engine', 'legacy')
    n['segmentation'] = _b(a, 'segmentation')
    n['provisioning'] = _s(a, 'provisioning', 'ztp')
    n['subs'] = [x for x in _list(a, 'subscriptions') if x in SUBS]
    n['sizing_sec'] = {
        'threat_prevention': 'tp' in n['subs'], 'ssl_decryption': 'ssl' in n['subs'],
        'url_filtering': 'url' in n['subs'], 'wildfire': 'wf' in n['subs'],
        'dns_security': 'dns' in n['subs'],
    }
    tiers = []
    for row in _lines(a.get('tiers')):
        name, count, bw, pub, priv = _cols(row, 5)
        try:
            tiers.append({'name': name or 'Branch', 'count': max(1, int(count or 0)),
                          'bandwidth': max(1, int(bw or n['branch_bandwidth'])),
                          'public': int(pub or n['branch_public']), 'private': int(priv or 0)})
        except ValueError:
            continue
    if not tiers:
        tiers = [{'name': 'Branch', 'count': n['num_branches'], 'bandwidth': n['branch_bandwidth'],
                  'public': n['branch_public'], 'private': n['branch_private']}]
    else:
        n['num_branches'] = sum(t['count'] for t in tiers)
    n['tiers'] = tiers
    return n


# --------------------------------------------------------------------------- sizing

def compute_sizing(n):
    """Size hubs and branch tiers with the sizing engine; returns a dict."""
    tp_key = _get_throughput_key(n['sizing_sec'])
    tp_lbl = _throughput_label(n['sizing_sec'])
    hub_tunnels = 0
    tier_results = []
    for t in n['tiers']:
        per_region = max(1, -(-t['count'] // n['regions']))
        tc = calculate_tunnels(
            num_hubs=n['hubs_per_region'], hub_public_isps=n['hub_public'],
            hub_private_isps=n['hub_private'], num_branches=per_region,
            branch_public_isps=t['public'], branch_private_isps=t['private'],
            topology='full-mesh' if n['topology_type'] == 'full-mesh' else 'hub-spoke')
        hub_tunnels += tc['tunnels_per_hub']
        sessions = t['bandwidth'] * 500
        model, specs, rationale, _ = _find_best_model(
            t['bandwidth'], sessions, tc['tunnels_per_branch'], 'branch', n['sizing_sec'], 'hardware')
        override = _s(n, 'branch_model_' + re.sub(r'\W', '', t['name']).lower())
        if override in PA_MODELS:
            model, specs = override, PA_MODELS[override]
        shortfalls = _find_shortfalls(specs, t['bandwidth'], sessions, tc['tunnels_per_branch'], tp_key, tp_lbl)
        tier_results.append({**t, 'tunnels': tc['tunnels_per_branch'], 'model': model, 'specs': specs,
                             'sessions': sessions, 'shortfalls': shortfalls})
    hub_sessions = n['hub_bandwidth'] * 500
    hub_model, hub_specs, _, _ = _find_best_model(
        n['hub_bandwidth'], hub_sessions, hub_tunnels, 'hub', n['sizing_sec'], 'hardware')
    if _s(n, 'hub_model') in PA_MODELS:
        hub_model, hub_specs = n['hub_model'], PA_MODELS[n['hub_model']]
    hub_shortfalls = _find_shortfalls(hub_specs, n['hub_bandwidth'], hub_sessions, hub_tunnels, tp_key, tp_lbl)
    hubs_total = n['regions'] * n['hubs_per_region'] * (2 if n['hub_ha'] else 1)
    branch_sites = sum(t['count'] for t in tier_results)
    return {
        'hub': {'model': hub_model, 'specs': hub_specs, 'tunnels': hub_tunnels, 'sessions': hub_sessions,
                'shortfalls': hub_shortfalls, 'devices': hubs_total},
        'tiers': tier_results,
        'branch_devices': branch_sites + min(n['branch_ha_count'], branch_sites),
        'tp_key': tp_key,
    }


# --------------------------------------------------------------------------- validation

def _ver(v):
    m = re.match(r'(\d+)\.(\d+)', v or '')
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def validate(n, sz):
    """Design checks against documented limits. Returns [(severity, text)]."""
    out = []
    per_cluster = -(-n['num_branches'] // n['regions'])
    if n['hubs_per_region'] > 4:
        out.append(('High', f'{n["hubs_per_region"]} hubs per region exceeds the limit of 4 hubs per VPN cluster.'))
    limit = 64 if n['topology_type'] == 'full-mesh' else 256
    if per_cluster > limit:
        out.append(('High', f'About {_num(per_cluster)} branches per VPN cluster exceeds the limit of {limit} '
                            f'for {TOPOLOGIES[n["topology_type"]].lower()}; add regions/clusters.'))
    if n['regions'] > 32:
        out.append(('High', 'More than 32 VPN clusters per Panorama is not supported.'))
    if n['pq_ppk'] and n['cluster_auth'] == 'cert':
        out.append(('High', 'Post-quantum VPN (PQ PPK) requires Pre-Shared Key authentication; '
                            'certificate authentication cannot be combined with it.'))
    pv = _ver(n['panos_version'])
    if n['pq_ppk'] and pv not in ((11, 1), (11, 2), (12, 1)):
        out.append(('High', 'PQ PPK requires PAN-OS 11.1.8+, 11.2.5+ or 12.1.'))
    pl = _ver(n['plugin_version'])
    if n['cluster_auth'] == 'cert' and pl != (0, 0) and pl < (3, 2):
        out.append(('High', 'Certificate authentication for VPN clusters requires SD-WAN plugin 3.2.0 or later.'))
    if n['routing_engine'] == 'are' and pv < (11, 0):
        out.append(('High', 'The Advanced Routing Engine requires PAN-OS 11.0 or later.'))
    if n['deployment_model'] == 'converged' and pv < (12, 1):
        out.append(('High', 'Converged SD-WAN requires PAN-OS 12.x.'))
    if n['adem'] and pv < (12, 1):
        out.append(('Medium', 'ADEM requires PAN-OS 12.1.3+, ADEM plugin 1.1.0-h3+ and SD-WAN plugin 3.4.0+.'))
    if n['topology_type'] == 'full-mesh':
        out.append(('Medium', 'Full mesh with dynamic branch IP addresses requires DDNS prerequisites '
                              '(ZTP plugin, device certificates, one CSP account, content 8354+).'))
    if n['dia_anypath']:
        out.append(('Medium', 'DIA AnyPath principal virtual interface supports a maximum of nine members.'))
    if n['mgmt'] == 'scm' and n['topology_type'] == 'full-mesh':
        out.append(('Low', 'Confirm full-mesh support for the selected SCM release before committing to this topology.'))
    if sz['hub']['shortfalls']:
        out.append(('High', f'Hub sizing: no available device meets the requirements. Closest model '
                            f'({sz["hub"]["model"]}) falls short - {"; ".join(sz["hub"]["shortfalls"])}.'))
    for t in sz['tiers']:
        if t['shortfalls']:
            out.append(('High', f'Branch tier "{t["name"]}": closest model ({t["model"]}) falls short - '
                                f'{"; ".join(t["shortfalls"])}.'))
    return out


# --------------------------------------------------------------------------- document

def build_blocks(n, sz, findings, figs):
    cust = n['customer']
    today = _s(n, 'doc_date') or date.today().isoformat()
    mgmt_name = 'Strata Cloud Manager' if n['mgmt'] == 'scm' else (
        'Panorama (HA pair)' if n['panorama_ha'] else 'Panorama')
    topo = TOPOLOGIES.get(n['topology_type'], n['topology_type'])
    hubs_total = sz['hub']['devices']
    B = []

    # ---- cover, document control
    doc_ver = _s(n, 'doc_version', '0.1')
    conf = _s(n, 'confidentiality', 'Customer Confidential - shared under NDA')
    project = _s(n, 'project_name')
    B.append(('title', f'{cust}', 'PAN-OS SD-WAN Solution Architecture'))
    if n.get('_logo_path'):
        B.append(('logo', n['_logo_path']))
    if project:
        B.append(('p', f'**Project:** {project}'))
    B.append(('meta', [
        ('Customer', cust + (f' ({_s(n, "industry")})' if _s(n, 'industry') else '')),
        ('Customer location / region', tbc(_s(n, 'customer_location'))),
        ('Project / engagement', tbc(project)),
        ('Document ID', tbc(_s(n, 'doc_id'))),
        ('Document version', doc_ver), ('Date', today),
        ('Status', _s(n, 'doc_status', 'Draft')), ('Confidentiality', conf),
        ('Prepared by', tbc(_s(n, 'prepared_by') and
                            f'{_s(n, "prepared_by")}, {_s(n, "prepared_role", "Palo Alto Networks")}')),
        ('Prepared for', tbc(_s(n, 'stakeholders') or cust))]))
    B += [('pagebreak',), ('h1', 'Document control'), ('h2', 'Revision history'),
          ('table', ['Version', 'Date', 'Author', 'Change'],
           [[doc_ver, today, tbc(_s(n, 'prepared_by')), 'Initial draft']]),
          ('h2', 'Customer contacts'),
          ('table', ['Name', 'Title', 'Role in project'],
           [_cols(ln, 3) for ln in _lines(n.get('customer_contacts'))] or [[TBC, TBC, TBC]]),
          ('h2', 'Palo Alto Networks team'),
          ('table', ['Name', 'Role'],
           [_cols(ln, 2) for ln in _lines(n.get('pan_team'))] or [[TBC, TBC]]),
          ('h2', 'Review and approval'),
          ('table', ['Name', 'Role', 'Organization', 'Approval status / date'],
           [_cols(ln, 4) for ln in _lines(n.get('approvers'))] or [[TBC, TBC, TBC, 'Pending']]),
          ('h2', 'Distribution'),
          ('p', _s(n, 'distribution') or TBC),
          ('pagebreak',), ('toc',)]

    # ---- about this document
    B += [('h1', 'About this document'),
          ('p', '**Purpose:** ' + (_s(n, 'doc_purpose') or
                f'This document describes the proposed PAN-OS SD-WAN solution architecture for {cust}: the '
                f'requirements it addresses, the design and the reasons behind key choices, how it will be '
                f'validated, and how it will be rolled out.')),
          ('p', '**Audience:** ' + (_s(n, 'doc_audience') or
                f'{cust} architecture, network and security teams, project stakeholders and delivery partners.')),
          ('p', 'Sections 1 to 4 give the business context and requirements. Section 5 is the technical design. '
                'Sections 6 to 10 cover design decisions, migration, acceptance testing, risks and responsibilities.')]

    # ---- 1 exec summary
    drivers = [DRIVERS[d] for d in _list(n, 'drivers') if d in DRIVERS] + _lines(n.get('drivers_other'))
    B += [('h1', '1. Executive summary'),
          ('p', f'{cust} is deploying PAN-OS SD-WAN on Palo Alto Networks next-generation firewalls to connect '
                f'{_num(n["num_branches"])} branch site{"s" if n["num_branches"] != 1 else ""} to '
                f'{hubs_total} hub firewall{"s" if hubs_total != 1 else ""} across {n["regions"]} '
                f'region{"s" if n["regions"] != 1 else ""}, managed through {mgmt_name}. This document describes the '
                f'proposed architecture, the design decisions behind it, and how the solution will be validated '
                f'and rolled out.'),
          ('bullets', [
              '**Business drivers:** ' + ('; '.join(drivers) if drivers else TBC),
              f'**Proposed solution:** PAN-OS SD-WAN ({"Converged" if n["deployment_model"] == "converged" else "Classic"}), '
              f'{topo.lower()}, {mgmt_name}, {hubs_total} hub device(s) and {_num(sz["branch_devices"])} branch device(s).',
              '**Key outcomes:** ' + tbc(_s(n, 'outcomes')),
              '**Decisions / inputs needed:** ' + tbc(_s(n, 'decisions_needed'))])]

    # ---- 2 scope
    B += [('h1', '2. Scope and objectives'), ('h2', '2.1 In scope'),
          ('bullets', _lines(n.get('in_scope')) or [TBC]), ('h2', '2.2 Out of scope'),
          ('bullets', _lines(n.get('out_scope')) or [TBC]), ('h2', '2.3 Success criteria')]
    sc = [(f'S{i + 1}',) + tuple(_cols(ln, 2)) for i, ln in enumerate(_lines(n.get('success')))]
    B.append(('table', ['#', 'Criterion', 'How measured'], [list(r) for r in sc] or [['S1', TBC, TBC]]))

    # ---- 3 requirements
    B += [('h1', '3. Requirements'), ('h2', '3.1 Business requirements')]
    br = [(f'BR-{i + 1}',) + tuple(_cols(ln, 2)) for i, ln in enumerate(_lines(n.get('business_reqs')))]
    B.append(('table', ['ID', 'Requirement', 'Priority (Must/Should/Could)'],
              [list(r) for r in br] or [['BR-1', TBC, TBC]]))
    tr = [
        ('TR-1', f'Application-aware path selection for {_s(n, "rt_apps") or _s(n, "bc_apps") or TBC}', 'Must'),
        ('TR-2', 'Dual-ISP / multi-link resilience at branches' if n['branch_public'] + n['branch_private'] > 1
         else 'Link resilience at branches', 'Must'),
        ('TR-3', f'Direct Internet Access (DIA) for {_s(n, "saas_apps") or TBC}', 'Should'),
        ('TR-4', f'Routing integration with {n["routing_protocol"].upper()} at DC/WAN edge', 'Must'),
        ('TR-5', 'Centralized management and zero-touch provisioning', 'Should')]
    B += [('h2', '3.2 Technical requirements'), ('table', ['ID', 'Requirement', 'Priority'], [list(r) for r in tr]),
          ('h2', '3.3 Assumptions, constraints, dependencies'),
          ('bullets', ['**Assumptions:** ' + tbc(_s(n, 'assumptions')),
                       '**Constraints:** ' + tbc(_s(n, 'constraints')),
                       '**Dependencies:** ' + tbc(_s(n, 'dependencies'))])]

    # ---- 4 current state
    B += [('h1', '4. Current state'),
          ('bullets', ['**Topology summary:** ' + tbc(_s(n, 'cur_topology')),
                       '**Existing WAN / security stack:** ' + tbc(_s(n, 'cur_stack')),
                       '**Pain points:** ' + tbc(_s(n, 'cur_pain'))])]

    # ---- 5 design
    B += [('h1', '5. Solution design'), ('h2', '5.1 Architecture overview'),
          ('image', figs['overview'], 'Figure 1 - Solution architecture. Thick orange lines are overlay tunnels; '
                                      'dashed lines are management.', 6.3),
          ('h3', 'Solution components')]
    comp = [['Branch NGFW', 'SD-WAN branch; local security, DIA',
             '; '.join(f'{_num(t["count"])} x {t["model"]} ({t["name"]})' for t in sz['tiers'])],
            ['Hub NGFW', 'SD-WAN hub; DC / regional aggregation',
             f'{hubs_total} x {sz["hub"]["model"]}' + (' (HA pairs)' if n['hub_ha'] else '')],
            [mgmt_name, 'Configuration, SD-WAN orchestration, monitoring', '1']]
    if n['prisma_access']:
        comp.append(['Prisma Access', 'Optional SD-WAN hub / cloud security', TBC])
    B.append(('table', ['Component', 'Role in this design', 'Qty / model'], comp, [1.6, 3.0, 2.2]))

    # 5.2 deployment model
    ver = next((r for r in C.PLUGIN_MATRIX if r[0] == n['panos_version']), None)
    plugin_txt = n['plugin_version'] or (ver[1][-1] if ver else TBC)
    B += [('h2', '5.2 Deployment model'),
          ('bullets', [
              f'**SD-WAN model:** {"Converged SD-WAN (PAN-OS 12.x+)" if n["deployment_model"] == "converged" else "Classic SD-WAN (plugin-based)"}',
              f'**Management plane:** {mgmt_name}' + (' - ' + _s(n, 'mgmt_rationale') if _s(n, 'mgmt_rationale') else ''),
              f'**Selected versions:** PAN-OS {n["panos_version"]} / SD-WAN plugin {plugin_txt}' +
              (f' / Panorama plugin support {ver[2]}' if ver and n['mgmt'] == 'panorama' else '')]),
          ('h3', 'Prerequisites'),
          ('bullets', ['Advanced SD-WAN license on each firewall (one auth code per firewall; for VM-Series the '
                       'code is bound to the specific VM and can be moved to another VM of the same model after '
                       'deactivation).',
                       'Panorama with the SD-WAN plugin (Classic), or Strata Cloud Manager with Cloud Management enabled.',
                       'Panorama reachable by IP address (FQDN is not supported for SD-WAN).'] +
           (['ADEM: PAN-OS 12.1.3+, ADEM plugin 1.1.0-h3+, SD-WAN plugin 3.4.0+.'] if n['adem'] else [])),
          ('h3', 'Version compatibility'),
          ('table', ['PAN-OS', 'SD-WAN plugin', 'Panorama plugin support'],
           [[r[0] + (' (selected)' if r[0] == n['panos_version'] else ''), ', '.join(r[1]), r[2]]
            for r in C.PLUGIN_MATRIX if r[0] == n['panos_version']] or
           [[r[0], ', '.join(r[1]), r[2]] for r in C.PLUGIN_MATRIX]),
          ('h3', 'Design constraints that apply to every deployment'),
          ('bullets', C.DESIGN_CONSTRAINTS),
          ('h3', 'Management options'),
          ('table', ['', 'Panorama', 'Strata Cloud Manager (SCM)'], [list(r) for r in C.MGMT_OPTIONS]),
          ('note', f'Selected: {mgmt_name}. Every transport/interface participating in SD-WAN must be in the same '
                   f'security zone.')]

    # 5.3 topology
    B += [('h2', '5.3 Topology'),
          ('bullets', [
              f'**Topology type:** {topo}',
              f'**VPN clusters:** {n["regions"]} cluster{"s" if n["regions"] != 1 else ""}; '
              f'{n["hubs_per_region"]} hub{"s" if n["hubs_per_region"] != 1 else ""} per cluster '
              f'(priority primary/secondary)' + (', inter-cluster hub mesh' if n['regions'] > 1 else ''),
              '**Hub placement:** ' + tbc(_s(n, 'hub_locations')),
              '**Branch tiers:** ' + '; '.join(f'{t["name"]} ({_num(t["count"])} sites, {_num(t["bandwidth"])} Mbps)'
                                               for t in sz['tiers']),
              f'**Cluster authentication:** {"Certificate" if n["cluster_auth"] == "cert" else "Pre-Shared Key"}'
              + (' with post-quantum PPK' if n['pq_ppk'] else ''),
              '**VPN address pool:** ' + tbc(_s(n, 'vpn_pool'))]),
          ('h3', 'VPN cluster design rules'), ('bullets', C.VPN_CLUSTER_RULES)]
    if n['pq_ppk']:
        B.append(('note', C.PQ_PPK_NOTE))
    B.append(('image', figs['topology'], 'Figure 2 - Topology. Branches establish tunnels to hubs automatically '
                                         'when they join the VPN cluster.', 6.3))
    b2b = {'hub-spoke': 'Branch-to-branch traffic is not a design requirement; any inter-branch traffic follows the hub.',
           'hub-spoke-b2b': 'Via hub: branch-to-branch traffic traverses the hub, which applies security inspection.',
           'full-mesh': 'Direct: branches establish tunnels to each other (full mesh).'}[n['topology_type']]
    B.append(('p', '**Branch-to-branch model:** ' + b2b))

    # 5.4 WAN
    B += [('h2', '5.4 WAN transports and link design')]
    rows = [[t['name'], _num(t['count']), f'{t["public"]} public / {t["private"]} private',
             f'{_num(t["bandwidth"])} Mbps'] for t in sz['tiers']]
    rows.insert(0, ['Hub', str(hubs_total), f'{n["hub_public"]} public / {n["hub_private"]} private',
                    f'{_num(n["hub_bandwidth"])} Mbps'])
    B += [('table', ['Site tier', 'Sites / devices', 'Links per site', 'Bandwidth'], rows),
          ('bullets', ['**Link types in scope:** ' + ', '.join(n['link_labels'])] + C.LINK_RULES +
           [f'**Path monitoring:** {"Aggressive (continuous probes)" if n["path_monitor"] == "aggressive" else "Relaxed (probe sets separated by Probe Idle Time)"}']),
          ('image', figs['config_model'], 'Figure 3 - SD-WAN configuration elements and their relationships.', 6.0),
          ('image', figs['vif'], 'Figure 4 - Branch link and VIF layout.', 5.8),
          ('p', '**Terminology:** the Administration guide calls the logical grouping of links an SD-WAN interface '
                '(VPN or DIA); this document also refers to it as a VIF. Links are classified with tags, one tag '
                'per link, via SD-WAN interface profiles.')]

    # 5.5 app-aware
    pqp = C.PQP_DEFAULTS
    cls = [['Real-time', tbc(_s(n, 'rt_apps')), pqp['rt'][0], pqp['rt'][1]],
           ['Business-critical', tbc(_s(n, 'bc_apps')), pqp['bc'][0], pqp['bc'][1]],
           ['SaaS', tbc(_s(n, 'saas_apps')), pqp['saas'][0], pqp['saas'][1]],
           ['Bulk / default', tbc(_s(n, 'bulk_apps')), pqp['bulk'][0], pqp['bulk'][1]]]
    B += [('h2', '5.5 Application-aware path selection'),
          ('table', ['Traffic class', 'Applications', 'Initial PQP (latency / jitter / loss)', 'Traffic distribution'], cls),
          ('note', 'Path quality thresholds are proposed starting values to be validated against measured link '
                   'baselines during the pilot.'),
          ('p', 'Order of evaluation on the firewall is Security policy, then NAT, then SD-WAN policy.'),
          ('image', figs['pipeline'], 'Figure 5 - Order of evaluation on an SD-WAN-enabled firewall.', 6.5),
          ('h3', 'Choosing a traffic distribution method'),
          ('table', ['Method', 'Use when', 'Failover behavior'], [list(r) for r in C.TDP_METHODS], [1.5, 2.0, 3.3]),
          ('bullets', C.SDWAN_BEHAVIOUR),
          ('bullets', ['**Error correction (FEC / duplication) applied to:** ' + tbc(_s(n, 'fec_apps')),
                       '**SaaS Quality Profile used for:** ' + tbc(_s(n, 'saas_apps'))])]

    # 5.6 routing
    B += [('h2', '5.6 Routing design'),
          ('bullets', [
              f'**Routing protocol:** {n["routing_protocol"].upper()}; AS numbering: ' + tbc(_s(n, 'as_scheme')),
              '**Branch to hub:** ' + tbc(_s(n, 'branch_hub_routing')),
              '**Hub to DC / WAN edge:** ' + tbc(_s(n, 'hub_dc_routing')),
              '**Path preference control:** ' + tbc(_s(n, 'path_pref')),
              f'**Routing engine:** {"Advanced Routing Engine" if n["routing_engine"] == "are" else "Legacy"}',
              '**Overlapping subnets / segmentation:** ' + ('Required - multiple virtual routers; ' + tbc(_s(n, 'segmentation_notes'))
                                                            if n['segmentation'] else 'Not required'),
              '**Asymmetric routing and session ownership:** ' +
              (tbc(_s(n, 'symmetry')) if hubs_total > 1 else 'Single hub - not applicable')])]

    # 5.7 DIA
    dia = {'local': 'Local DIA at branch', 'backhaul': 'Backhaul via hub', 'hybrid': 'Hybrid by application category'}
    B += [('h2', '5.7 Internet breakout (DIA) and cloud/SaaS access'),
          ('bullets', [f'**Breakout model:** {dia.get(n["dia_model"], n["dia_model"])}',
                       '**Applications steered to DIA:** ' + tbc(_s(n, 'saas_apps')),
                       '**Branch security posture for DIA traffic:** ' + tbc(_s(n, 'dia_posture')),
                       f'**DIA AnyPath:** {"Yes - " + tbc(_s(n, "anypath_order")) if n["dia_anypath"] else "Not used"}'] + C.DIA_NOTES)]
    if n['dia_anypath']:
        B.append(('note', C.ANYPATH_NOTE))
    if n['prisma_access']:
        B += [('h3', 'Prisma Access integration'), ('bullets', C.PRISMA_NOTES)]

    # 5.8 security
    B += [('h2', '5.8 Security architecture'),
          ('bullets', ['**Subscriptions in use:** ' + (', '.join(SUBS[s] for s in n['subs']) or TBC),
                       '**Decryption approach:** ' + tbc(_s(n, 'decrypt')),
                       '**Existing zones mapping:** ' + tbc(_s(n, 'existing_zones')),
                       '**IKE/IPsec parameters and key/certificate strategy:** ' + tbc(_s(n, 'ike_strategy'))]),
          ('h3', 'Predefined SD-WAN zones'),
          ('table', ['Zone', 'Purpose'], [list(z) for z in C.ZONES]),
          ('note', 'Zone names are case-sensitive and must match exactly or the commit fails. Existing customer '
                   'zones remain in use for security, QoS and User-ID policy; the predefined zones are for SD-WAN '
                   'forwarding. The hub device group allows zone-internal and zone-to-branch; the branch device '
                   'group allows zone-internal and zone-to-hub. Allow BGP if used.')]

    # 5.9 HA
    B += [('h2', '5.9 High availability and resiliency'), ('bullets', C.HA_NOTES),
          ('table', ['Layer', 'Mechanism', 'Failure scenario -> expected behavior'], [
              ['Branch link', 'Multi-link VIF, path monitoring',
               'Link failure or degradation: new sessions steered to the next qualifying link'],
              ['Branch device', f'{_num(min(n["branch_ha_count"], n["num_branches"]))} HA pair(s), rest single',
               'Active/passive HA failover for HA sites; single-device sites lose connectivity until restored'],
              ['Hub', f'{n["hubs_per_region"]} hub(s) per cluster' + (', HA pairs' if n['hub_ha'] else ''),
               'Hub failure: branches use the secondary hub; session behavior to be validated (T3)'],
              ['Management plane', mgmt_name,
               'Data plane continues operating; configuration changes unavailable during outage']])]

    # 5.10 ops
    B += [('h2', '5.10 Management, onboarding and operations'),
          ('bullets', [f'**Provisioning workflow:** {dict(ztp="Zero Touch Provisioning", staged="Staged", manual="Manual").get(n["provisioning"], n["provisioning"])}'] +
           C.OPS_NOTES +
           ['**Digital experience monitoring (ADEM):** ' + ('In scope' if n['adem'] else 'Not in scope'),
            '**Monitoring and visibility:** ' + tbc(_s(n, 'monitoring')),
            '**Change and upgrade process:** ' + tbc(_s(n, 'upgrade')),
            '**Device replacement (RMA) process:** ' + tbc(_s(n, 'rma'))])]

    # 5.11 capacity
    cap = [['Hub (' + str(hubs_total) + ' device(s))', sz['hub']['model'], f'{_num(n["hub_bandwidth"])} Mbps',
            _num(sz['hub']['tunnels']), _num(sz['hub']['sessions']),
            'Yes' if not sz['hub']['shortfalls'] else 'No']]
    for t in sz['tiers']:
        cap.append([f'{t["name"]} ({_num(t["count"])} sites)', t['model'], f'{_num(t["bandwidth"])} Mbps',
                    _num(t['tunnels']), _num(t['sessions']), 'Yes' if not t['shortfalls'] else 'No'])
    sd_rows = [['Hub', sz['hub']['model'], _num(sz['hub']['specs'].get('max_sdwan_tunnels', 0)),
                _num(sz['hub']['specs'].get('sdwan_rules', 0)),
                _num(sz['hub']['specs'].get('sdwan_virtual_interfaces', 0))]]
    for t in sz['tiers']:
        sd_rows.append([t['name'], t['model'], _num(t['specs'].get('max_sdwan_tunnels', 0)),
                        _num(t['specs'].get('sdwan_rules', 0)), _num(t['specs'].get('sdwan_virtual_interfaces', 0))])
    B += [('h2', '5.11 Capacity and sizing'),
          ('table', ['Site / role', 'Model', 'Expected throughput', 'SD-WAN tunnels required', 'Sessions',
                     'Within platform limit'], cap),
          ('table', ['Role', 'Model', 'Max SD-WAN IPsec tunnels', 'SD-WAN policy rules', 'Max SD-WAN virtual interfaces'],
           sd_rows),
          ('note', 'Required tunnels are calculated from the number of hubs, branches and ISP links; sessions are '
                   'estimated from throughput. Platform limits are taken from the Palo Alto Networks product '
                   'comparison. Validate throughput with App-ID and threat prevention enabled for the selected '
                   'release.'),
          ('h3', 'Platform scale limits'),
          ('table', ['Item', 'Limit', 'This design'], [
              ['Branches per VPN cluster', '256 (hub-and-spoke), 64 (full mesh)',
               _num(-(-n['num_branches'] // n['regions']))],
              ['Hubs per VPN cluster', '4', str(n['hubs_per_region'])],
              ['VPN clusters per Panorama', '32', str(n['regions'])],
              ['SD-WAN interfaces per firewall', '8', TBC],
              ['SD-WAN policy rules', '64 per device group', TBC]]),
          ('p', '**Supported platforms (SD-WAN):** ' + C.SUPPORTED_PLATFORMS)]

    # 5.12 IP
    B += [('h2', '5.12 IP addressing and naming'),
          ('bullets', ['**Overlay / tunnel addressing:** ' + tbc(_s(n, 'vpn_pool')),
                       '**Site IDs, VIF and zone naming convention:** ' + tbc(_s(n, 'naming')),
                       '**Detailed IP plan:** ' + tbc(_s(n, 'ip_plan_ref'))])]

    # 5.13 flows
    B.append(('h2', '5.13 Traffic and packet flows'))
    for title, key in (('Flow A - Branch to data center via hub', 'A'), ('Flow B - Branch to internet / SaaS via DIA', 'B'),
                       ('Flow C - Branch to branch via hub', 'C'), ('Flow D - Link failure and path steering', 'D'),
                       ('Flow E - Multi-hub return path (symmetry)', 'E'),
                       ('Flow F - Branch onboarding', 'F'), ('Flow G - DIA failover with DIA AnyPath', 'G')):
        if key in figs['flows']:
            B += [('h3', title), ('image', figs['flows'][key], f'Figure - {title}.', 6.3)]

    # ---- 6 decisions
    dec = [[f'D{i + 1}'] + _cols(ln, 4) for i, ln in enumerate(_lines(n.get('decisions')))] or [
        ['D1', f'{mgmt_name} as management plane', 'Panorama vs Strata Cloud Manager', TBC, TBC],
        ['D2', topo, 'Other topologies', TBC, TBC]]
    B += [('h1', '6. Design decisions and alternatives'),
          ('table', ['#', 'Decision', 'Alternatives considered', 'Rationale', 'Trade-offs'], dec)]

    # ---- 7 migration
    B += [('h1', '7. Migration and rollout plan'),
          ('bullets', ['**Approach:** ' + tbc(_s(n, 'migration_approach')),
                       '**Coexistence and interworking:** ' + tbc(_s(n, 'coexistence'))]),
          ('table', ['Phase', 'Scope', 'Entry criteria', 'Exit criteria', 'Rollback'], [
              ['0 - Prep', 'Licensing, IP plan, circuits', TBC, TBC, 'n/a'],
              ['1 - Pilot', tbc(_s(n, 'pilot_sites')), TBC, TBC, TBC],
              ['2 - Waves', tbc(_s(n, 'waves')), TBC, TBC, TBC]])]

    # ---- 8 validation
    B += [('h1', '8. Validation and acceptance testing'),
          ('table', ['ID', 'Test', 'Expected result', 'Maps to'], [list(t) for t in C.DEFAULT_TESTS])]

    # ---- 9 risks
    risks = [[f'R{i + 1}'] + _cols(ln, 5) for i, ln in enumerate(_lines(n.get('risks')))]
    auto = [[f'R{len(risks) + i + 1}', f['text'] if isinstance(f, dict) else f[1], f[0], 'Resolve in design', TBC, TBC]
            for i, f in enumerate(findings)]
    B += [('h1', '9. Risks, open items and dependencies'),
          ('table', ['ID', 'Risk / open item', 'Impact', 'Mitigation / action', 'Owner', 'Due'],
           risks + auto or [['R1', TBC, TBC, TBC, TBC, TBC]])]

    # ---- 10 RACI
    B += [('h1', '10. Responsibilities (RACI)'),
          ('table', ['Activity', 'Customer', 'Palo Alto Networks', 'Partner / SI'], [list(r) for r in C.DEFAULT_RACI]),
          ('note', 'R = Responsible, A = Accountable, C = Consulted. Adjust to the engagement.')]

    # ---- appendix
    inv = []
    for t in sz['tiers']:
        inv.append([t['name'], _num(t['count']), 'Branch', f'{t["public"]} public / {t["private"]} private',
                    t['model']])
    inv.insert(0, ['Hub', str(hubs_total), 'Hub', f'{n["hub_public"]} public / {n["hub_private"]} private',
                   sz['hub']['model']])
    bom = [[r[4], r[1], 'Advanced SD-WAN license + selected security subscriptions'] for r in inv]
    B += [('h1', 'Appendix'),
          ('h2', 'A. Glossary'), ('table', ['Term', 'Meaning'], [list(g) for g in C.GLOSSARY]),
          ('h2', 'B. Bill of materials'), ('table', ['Model', 'Quantity', 'Licensing'], bom),
          ('note', 'Subscriptions: ' + (', '.join(SUBS[s] for s in n['subs']) or TBC) +
                   '. Quantities include HA peers where selected.'),
          ('h2', 'C. Site inventory'),
          ('table', ['Site tier', 'Count', 'Role', 'Links', 'Model'], inv),
          ('h2', 'D. Reference documentation'),
          ('bullets', ['PAN-OS SD-WAN Administration guide - docs.paloaltonetworks.com/sd-wan/administration',
                       'Palo Alto Networks product comparison - paloaltonetworks.com/products/product-comparison']),
          ('note', C.SOURCE_NOTE)]
    return B


# --------------------------------------------------------------------------- diagrams

def make_figures(n, sz, outdir):
    p = lambda name: os.path.join(outdir, name)
    figs = {
        'overview': D.architecture_overview(p('overview.png'), n),
        'topology': D.topology_diagram(p('topology.png'), n),
        'config_model': D.config_model(p('config_model.png')),
        'vif': D.branch_vif_layout(p('vif.png'), n),
        'pipeline': D.packet_pipeline(p('pipeline.png')),
        'flows': {},
    }
    isp1 = n['link_labels'][0]
    isp2 = n['link_labels'][1] if len(n['link_labels']) > 1 else isp1
    dc_app = _s(n, 'dc_apps') or 'DC application'
    saas = _s(n, 'saas_apps').split(',')[0].strip() or 'SaaS'
    tdp = 'Top Down Priority' if n['link_labels'] and len(n['link_labels']) > 1 else 'Best Available Path'
    fl = figs['flows']
    fl['A'] = D.sequence(p('flow_a.png'), [('u', 'Branch user'), ('b', 'Branch NGFW'), ('w', 'WAN'),
                                           ('h', 'Hub NGFW'), ('d', dc_app)], [
        ('msg', 'u', 'b', f'1. Request to {dc_app}'),
        ('msg', 'b', 'b', '2. Security policy (App-ID), NAT'),
        ('msg', 'b', 'b', f'3. SD-WAN policy -> Hub VIF; TDP + PQP pick {isp1}'),
        ('msg', 'b', 'w', '4. Encrypted in IPsec tunnel to hub'),
        ('msg', 'w', 'h', '5. Tunnel terminates on hub'),
        ('msg', 'h', 'h', '6. Security policy, route lookup'),
        ('msg', 'h', 'd', '7. Forward to DC'),
        ('msg', 'd', 'h', '8. Return traffic', 'dashed'),
        ('msg', 'h', 'b', '9. Return via same hub / tunnel', 'dashed'),
        ('msg', 'b', 'u', '10. Delivered to user', 'dashed')])
    fl['B'] = D.sequence(p('flow_b.png'), [('u', 'Branch user'), ('b', 'Branch NGFW'), ('i', 'ISP'), ('s', saas)], [
        ('msg', 'u', 'b', f'1. Request to {saas}'),
        ('msg', 'b', 'b', f'2. Security policy (App-ID), source NAT to ISP address'),
        ('msg', 'b', 'b', '3. SD-WAN policy -> DIA VIF'),
        ('msg', 'b', 'b', '4. SaaS quality / PQP pick best ISP'),
        ('msg', 'b', 'i', '5. Direct to internet (no hub backhaul)'),
        ('msg', 'i', 's', f'6. {saas}'),
        ('msg', 's', 'u', '7. Return via same ISP and branch NGFW', 'dashed')])
    if n['topology_type'] != 'full-mesh':
        fl['C'] = D.sequence(p('flow_c.png'), [('u1', 'Branch 1 user'), ('b1', 'Branch 1 NGFW'), ('h', 'Hub NGFW'),
                                               ('b2', 'Branch 2 NGFW'), ('u2', 'Branch 2 host')], [
            ('msg', 'u1', 'b1', '1. Request to Branch 2 subnet'),
            ('msg', 'b1', 'b1', '2. Security, NAT, SD-WAN policy -> Hub VIF'),
            ('msg', 'b1', 'h', '3. IPsec tunnel to hub'),
            ('msg', 'h', 'h', '4. Security policy, route lookup'),
            ('msg', 'h', 'b2', '5. IPsec tunnel to Branch 2'),
            ('msg', 'b2', 'u2', '6. Delivered'),
            ('msg', 'u2', 'u1', '7. Return via same hub', 'dashed')])
    fl['D'] = D.sequence(p('flow_d.png'), [('b', 'Branch NGFW'), ('p1', f'{isp1} path'), ('p2', f'{isp2} path'),
                                           ('h', 'Hub NGFW')], [
        ('msg', 'b', 'h', f'1. Traffic on {isp1} (path within PQP)'),
        ('note', 'b', 'p1', '2. Probes detect latency / jitter / loss above PQP threshold, or link down'),
        ('msg', 'b', 'b', '3. Path marked non-compliant'),
        ('msg', 'b', 'p2', f'4. New sessions steered to {isp2} per {tdp}'),
        ('msg', 'p2', 'h', '5. Tunnel on alternate link to hub'),
        ('note', 'b', 'h', '6. Existing sessions: behavior validated in acceptance testing (T1)'),
        ('note', 'b', 'p1', f'7. {isp1} recovers -> eligible again per profile')])
    if n['hubs_per_region'] > 1 or n['regions'] > 1:
        fl['E'] = D.sequence(p('flow_e.png'), [('b', 'Branch NGFW'), ('h1', 'Hub 1'), ('h2', 'Hub 2'),
                                               ('d', 'DC server')], [
            ('msg', 'b', 'h1', '1. Session created via Hub 1'),
            ('msg', 'h1', 'd', '2. Forward to DC'),
            ('msg', 'd', 'h2', '3. Return arrives at Hub 2 (asymmetric)', 'dashed'),
            ('note', 'h1', 'h2', '4. Hub 2 has no session state (no cross-hub session sync): drop / split session'),
            ('msg', 'd', 'h1', '3b. Intended: return routed to Hub 1', 'dashed'),
            ('msg', 'h1', 'b', '4b. Return via original tunnel', 'dashed')])
    prov = {'ztp': 'Day-0 bootstrap / ZTP', 'staged': 'Staged configuration', 'manual': 'Manual registration'}
    mgr = 'Strata Cloud Manager' if n['mgmt'] == 'scm' else 'Panorama'
    fl['F'] = D.sequence(p('flow_f.png'), [('b', 'New branch NGFW'), ('m', mgr), ('h', 'Hub NGFW')], [
        ('msg', 'b', 'm', f'1. {prov.get(n["provisioning"], "Registration")}'),
        ('msg', 'm', 'b', '2. Push configuration and SD-WAN settings'),
        ('msg', 'm', 'm', '3. Branch added to VPN cluster'),
        ('msg', 'm', 'h', '4. Hub updated with branch peer information'),
        ('msg', 'b', 'h', '5. Auto VPN: IKE/IPsec tunnel(s) per transport'),
        ('msg', 'b', 'h', f'6. {n["routing_protocol"].upper()} adjacency + path monitoring'),
        ('note', 'b', 'h', '7. Branch operational; verification per Section 8')])
    if n['dia_anypath']:
        fl['G'] = D.sequence(p('flow_g.png'), [('u', 'Branch user'), ('b', 'Branch NGFW'), ('i', 'ISP (DIA)'),
                                               ('h', 'Hub 1'), ('n', 'Internet')], [
            ('msg', 'u', 'b', '1. Request to internet application'),
            ('msg', 'b', 'b', '2. SD-WAN rule -> principal virtual interface (Top Down Priority)'),
            ('msg', 'b', 'i', '3. Normal case: out the DIA link'),
            ('msg', 'i', 'n', '4. Direct to internet'),
            ('note', 'b', 'i', '5. DIA blackout/brownout detected'),
            ('msg', 'b', 'h', '6. New sessions fail over: VPN tunnel to hub'),
            ('msg', 'h', 'n', '7. Hub breakout (internet path, routing, NAT)'),
            ('note', 'b', 'h', '8. If Hub 1 unqualified -> next hub per tag order; max 1,000 sessions/min migrate')])
    return figs


# --------------------------------------------------------------------------- entry point

def generate_architecture_doc(answers, output_dir):
    """Generate the .docx. Returns (path, summary)."""
    n = normalize(answers)
    sz = compute_sizing(n)
    findings = validate(n, sz)
    with tempfile.TemporaryDirectory() as tmp:
        n['_logo_path'] = _save_logo(answers.get('customer_logo'), tmp)
        figs = make_figures(n, sz, tmp)
        blocks = build_blocks(n, sz, findings, figs)
        safe = re.sub(r'[^A-Za-z0-9_-]+', '_', n['customer']).strip('_') or 'Customer'
        path = os.path.join(output_dir, f'{safe}_PAN-OS_SDWAN_Architecture.docx')
        render(blocks, path, n['customer'], _s(n, 'confidentiality', 'Customer Confidential - shared under NDA'),
               _s(n, 'doc_id'))
    tbc_count = sum(1 for b in blocks for x in _flatten(b) if TBC in x)
    return path, {
        'customer': n['customer'], 'hub_model': sz['hub']['model'], 'hub_devices': sz['hub']['devices'],
        'tiers': [{'name': t['name'], 'count': t['count'], 'model': t['model'], 'tunnels': t['tunnels']}
                  for t in sz['tiers']],
        'hub_tunnels': sz['hub']['tunnels'], 'findings': [{'severity': s, 'text': t} for s, t in findings],
        'tbc_count': tbc_count, 'sections': 10,
    }


def _save_logo(data_url, tmp):
    """Decode an uploaded PNG/JPEG data URL; returns a file path or None."""
    import base64
    if not data_url or ',' not in str(data_url):
        return None
    try:
        raw = base64.b64decode(str(data_url).split(',', 1)[1], validate=False)
    except Exception:
        return None
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('Customer logo must be 2 MB or smaller')
    if raw[:8] == b'\x89PNG\r\n\x1a\n':
        ext = 'png'
    elif raw[:3] == b'\xff\xd8\xff':
        ext = 'jpg'
    else:
        raise ValueError('Customer logo must be a PNG or JPEG image')
    path = os.path.join(tmp, f'logo.{ext}')
    with open(path, 'wb') as f:
        f.write(raw)
    return path


def _flatten(block):
    for item in block[1:]:
        if isinstance(item, str):
            yield item
        elif isinstance(item, (list, tuple)):
            for sub in item:
                if isinstance(sub, str):
                    yield sub
                elif isinstance(sub, (list, tuple)):
                    for x in sub:
                        if isinstance(x, str):
                            yield x


def summary_html(summary):
    """Small results panel shown after generation."""
    from html import escape
    rows = ''.join(
        f'<tr><td>{escape(t["name"])}</td><td>{t["count"]:,}</td><td>{escape(t["model"])}</td>'
        f'<td>{t["tunnels"]:,}</td></tr>' for t in summary['tiers'])
    if summary['findings']:
        finds = ''.join(f'<li><span class="arch-sev-{f["severity"]}">{f["severity"]}</span> - '
                        f'{escape(f["text"])}</li>' for f in summary['findings'])
        finds = f'<ul>{finds}</ul>'
    else:
        finds = '<p>No design issues found against the documented limits.</p>'
    return f'''
    <div class="arch-summary-card">
        <h3>Document ready: {escape(summary["customer"])}</h3>
        <p>The Word document has {summary["sections"]} sections, calculated sizing and diagrams.
        <b>{summary["tbc_count"]}</b> items are highlighted <b>[To be confirmed]</b> in yellow for you to complete
        before sharing. Right-click the table of contents in Word and choose Update Field.</p>
        <h4>Sizing</h4>
        <table><tr><th>Role</th><th>Sites</th><th>Model</th><th>Tunnels needed per device</th></tr>
        <tr><td>Hub</td><td>{summary["hub_devices"]}</td><td>{escape(summary["hub_model"])}</td><td>{summary["hub_tunnels"]:,}</td></tr>
        {rows}</table>
        <h4 style="margin-top:14px;">Design checks (also listed in Section 9 of the document)</h4>
        {finds}
    </div>'''
