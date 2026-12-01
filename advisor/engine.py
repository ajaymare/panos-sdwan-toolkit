"""SD-WAN Advisor recommendation engine.

Scores PAN-OS SD-WAN vs Prisma SD-WAN across 13 weighted categories
based on customer requirements and returns a structured recommendation
with executive-grade analysis for CxO / procurement presentations.

This advisor focuses exclusively on comparing Palo Alto's two SD-WAN solutions:
- PAN-OS SD-WAN: Classic (10.x-11.x plugin) + Converged CSDWAN (12.x native)
- Prisma SD-WAN: ION 1000-9200 portfolio, AppFabric, stacked policies, ADEM

For competitor vendor analysis, use the Vendor Comparison tool instead.
"""
from __future__ import annotations


# ---------------------------------------------------------------------------
# Scoring tables -- each maps an input value to (panos_score, prisma_score)
# Scores are 0-10 scale.
# ---------------------------------------------------------------------------

INVESTMENT_SCORES = {
    'yes_panorama': (10, 3),
    'yes_scm':      (6, 8),
    'no':           (5, 7),
}

SECURITY_SCORES = {
    'full_ngfw':        (10, 4),
    'cloud_delivered':  (4, 10),
    'basic':            (6, 7),
}

MANAGEMENT_SCORES = {
    'on_prem':       (10, 2),
    'cloud':         (4, 10),
    'hybrid':        (7, 7),
    'no_preference': (6, 7),
}

SCALE_SCORES = {
    '1-10':    (8, 5),
    '11-50':   (7, 7),
    '51-200':  (6, 8),
    '201-500': (5, 9),
    '500+':    (4, 10),
}

HUB_TOPOLOGY_SCORES = {
    '1':  (8, 6),
    '2':  (7, 7),
    '3+': (5, 9),
}

WAN_ARCHITECTURE_SCORES = {
    'mpls_only':            (7, 5),
    'hybrid_mpls_internet': (8, 7),
    'internet_only':        (5, 9),
    'lte_5g':               (4, 9),
}

APP_MIX_SCORES = {
    'saas_heavy': (5, 9),
    'dc_hosted':  (9, 5),
    'mixed':      (7, 7),
    'real_time':  (6, 8),
}

COMPLIANCE_SCORES = {
    'hipaa':   (8, 6),
    'pci':     (9, 5),
    'fedramp': (7, 6),
    'sox':     (7, 6),
    'gdpr':    (6, 7),
    'none':    (5, 5),
}

IT_STAFFING_SCORES = {
    'large_dedicated': (9, 6),
    'small_team':      (5, 9),
    'outsourced':      (4, 9),
    'msp':             (5, 8),
}

TIMELINE_SCORES = {
    'immediate':   (4, 9),
    '3_6_months':  (6, 8),
    '6_12_months': (7, 6),
    '12_plus':     (8, 5),
}

BUDGET_SCORES = {
    'capex':   (8, 4),
    'opex':    (4, 9),
    'blended': (6, 7),
}

REMOTE_WORKFORCE_SCORES = {
    'minimal':      (8, 5),
    'moderate':     (6, 7),
    'majority':     (4, 9),
    'fully_remote': (3, 10),
}

EXISTING_SDWAN_SCORES = {
    'none':        (6, 6),
    'velocloud':   (5, 8),
    'silver_peak': (5, 8),
    'viptela':     (5, 8),
    'fortinet':    (7, 6),
    'other':       (5, 7),
}

# Priority weights -- (panos_delta, prisma_delta) per priority
PRIORITY_WEIGHTS = {
    'cost':               (0, 2),
    'sase':               (0, 3),
    'rapid_deploy':       (0, 2),
    'leverage_investment': (3, 0),
    'advanced_threat':    (3, 0),
    'iot_security':       (1, 2),
    'multi_cloud':        (0, 2),
    'adem':               (0, 3),
    'branch_consolidation': (3, 0),
    'ai_ops':             (1, 2),
}

# Category definitions -- (key, label, weight)
CATEGORIES = [
    ('investment',       'Existing PA Investment',    3),
    ('security',         'Branch Security Model',     2),
    ('management',       'Management Preference',     2),
    ('scale',            'Deployment Scale',          2),
    ('hub_topology',     'Hub/DC Topology',           2),
    ('wan_architecture', 'WAN Architecture',          2),
    ('app_mix',          'Application Requirements',  2),
    ('compliance',       'Compliance Requirements',   1),
    ('it_staffing',      'IT Staffing Model',         2),
    ('timeline',         'Deployment Timeline',       1),
    ('budget_model',     'Budget Model',              1),
    ('remote_workforce', 'Remote Workforce',          2),
    ('priorities',       'Priority Alignment',        2),
]

# ---------------------------------------------------------------------------
# Feature comparison matrix
# ---------------------------------------------------------------------------

FEATURE_COMPARISON = [
    {
        'feature': 'Architecture',
        'panos': 'SD-WAN built into PA-Series NGFW -- Classic (10.x-11.x plugin) or Converged CSDWAN (12.x native)',
        'prisma': 'Cloud-native SD-WAN on ION 1000/1200/2000/3200/5200/9200 appliances + vION virtual',
    },
    {
        'feature': 'Branch Security',
        'panos': 'Full NGFW with IPS, AV, Anti-Spyware, WildFire, DNS Security, DLP at every branch',
        'prisma': 'Zone-based firewall with AppFabric + cloud-delivered security via Prisma Access',
    },
    {
        'feature': 'Management',
        'panos': 'Panorama (on-prem) or Strata Cloud Manager (cloud); CSDWAN 12.x -- SCM native',
        'prisma': 'Cloud-managed via Strata Cloud Manager with AIOps and ADEM integration',
    },
    {
        'feature': 'SD-WAN Intelligence',
        'panos': 'Path quality profiles, traffic distribution, SaaS optimization, Auto VPN, LRE/ARE',
        'prisma': 'AppFabric with stacked policies, application-aware routing, AI-driven path selection',
    },
    {
        'feature': 'Zero-Touch Provisioning',
        'panos': 'ZTP via Panorama or SCM with pre-staged templates',
        'prisma': 'Native auto-provisioning -- plug in and go with cloud claim',
    },
    {
        'feature': 'SASE Integration',
        'panos': 'Prisma Access integration via hub model (service connection)',
        'prisma': 'Native convergence with Prisma Access and SSE -- single-vendor SASE',
    },
    {
        'feature': 'DEM / Monitoring',
        'panos': 'SD-WAN monitoring via Panorama dashboards, Strata Cloud Manager insights',
        'prisma': 'ADEM (Autonomous DEM) -- end-to-end app experience, real-user monitoring, synthetic tests',
    },
    {
        'feature': 'IoT Security',
        'panos': 'Via Enterprise IoT subscription on NGFW -- ML-based discovery and policy',
        'prisma': 'Built-in IoT discovery and security with cloud-delivered policies',
    },
    {
        'feature': 'Deployment Speed',
        'panos': 'Template-based deployment via Panorama or SCM; CSDWAN 12.x streamlines setup',
        'prisma': 'Fastest -- zero-touch cloud provisioning with auto-config from cloud',
    },
    {
        'feature': 'High Availability',
        'panos': 'Active/Passive and Active/Active HA on PA-Series hardware',
        'prisma': 'ION HA with sub-second failover, ECMP, and cloud-managed HA pairs',
    },
    {
        'feature': 'Scalability',
        'panos': 'Panorama manages 10,000+ devices; SCM provides cloud-scale management',
        'prisma': 'Cloud-native -- scales elastically with no controller limits',
    },
    {
        'feature': 'Licensing',
        'panos': 'Per-device SD-WAN license + security subscriptions, or BPLA bundle',
        'prisma': 'Bandwidth-tiered subscription per ION appliance -- predictable OpEx',
    },
    {
        'feature': 'Typical CPE',
        'panos': 'PA-400/800/1400 (branch), PA-3400/5400 (hub), PA-7500 (DC), VM-Series (cloud)',
        'prisma': 'ION 1200 (small), ION 2000/3200 (branch/hub), ION 5200/9200 (DC), vION (cloud)',
    },
    {
        'feature': 'Multi-Cloud',
        'panos': 'VM-Series in AWS/Azure/GCP; CN-Series for Kubernetes',
        'prisma': 'vION in AWS/Azure/GCP with CloudBlades for native cloud integration',
    },
    {
        'feature': 'WAN Optimization',
        'panos': 'Path quality monitoring, FEC, packet duplication; TCP optimization via third-party',
        'prisma': 'Built-in TCP optimization, deduplication, and application-aware WAN optimization',
    },
    {
        'feature': 'Application SLA Monitoring',
        'panos': 'SaaS quality profiles with real-time path monitoring and failover',
        'prisma': 'AppFabric SLA with per-app SLA tracking, alerting, and AI-driven remediation',
    },
    {
        'feature': 'API & Automation',
        'panos': 'PAN-OS XML/REST API, Terraform provider, Ansible collection, SCM API',
        'prisma': 'Full REST API, Terraform provider, Ansible, CloudBlades extensibility framework',
    },
    {
        'feature': 'Segmentation',
        'panos': 'Virtual routers, zones, and NGFW policy-based segmentation',
        'prisma': 'Path-level segmentation with VRF support and policy-based micro-segmentation',
    },
    {
        'feature': 'SD-WAN + ZTNA Convergence',
        'panos': 'Prisma Access service connection for ZTNA; NGFW provides local zero-trust enforcement',
        'prisma': 'Native ZTNA convergence -- SD-WAN + Prisma Access + GlobalProtect as unified platform',
    },
    {
        'feature': 'AIOps & Autonomous Remediation',
        'panos': 'SCM provides AI-driven insights for PAN-OS 12.x CSDWAN deployments',
        'prisma': 'Full AIOps with autonomous path remediation, anomaly detection, and self-healing networks',
    },
]

# ---------------------------------------------------------------------------
# Next steps templates
# ---------------------------------------------------------------------------

PANOS_NEXT_STEPS = [
    'Use the Sizing Calculator to determine the right PA firewall model for each branch and hub site',
    'Generate a POC configuration using the POC Config Generator for rapid proof-of-concept deployment',
    'Schedule a PAN-OS SD-WAN demo focusing on integrated NGFW + SD-WAN capabilities (CSDWAN 12.x for converged or Classic plugin for existing 10.x/11.x)',
    'Review existing PA firewall inventory to identify devices eligible for SD-WAN license activation',
    'Prepare a Bill of Materials with PA hardware, SD-WAN licenses, and security subscriptions (consider BPLA bundle)',
]

PRISMA_NEXT_STEPS = [
    'Schedule a Prisma SD-WAN demo highlighting cloud management, AppFabric, and zero-touch provisioning',
    'Conduct a bandwidth assessment to determine ION appliance sizing per site (ION 1200 for small, 3200 for medium, 5200/9200 for DC)',
    'Present the Prisma SASE story -- SD-WAN + Prisma Access + ADEM + SSE as a unified platform',
    'Prepare a proposal with bandwidth-tiered licensing for the customer\'s branch footprint',
    'Engage Palo Alto SE team for Prisma SD-WAN POC planning and ION appliance provisioning',
]


# ---------------------------------------------------------------------------
# Label maps (reused by engine, dashboard, and report)
# ---------------------------------------------------------------------------

EXISTING_PA_LABELS = {
    'yes_panorama': 'Yes -- Panorama',
    'yes_scm': 'Yes -- SCM',
    'no': 'No',
}

SECURITY_LABELS = {
    'full_ngfw': 'Full NGFW',
    'cloud_delivered': 'Cloud Security',
    'basic': 'Basic Firewall',
}

MANAGEMENT_LABELS = {
    'on_prem': 'On-Premises',
    'cloud': 'Cloud-Managed',
    'hybrid': 'Hybrid',
    'no_preference': 'No Preference',
}

WAN_ARCHITECTURE_LABELS = {
    'mpls_only': 'MPLS Only',
    'hybrid_mpls_internet': 'Hybrid MPLS + Internet',
    'internet_only': 'Internet Only',
    'lte_5g': 'LTE / 5G Primary',
}

APP_MIX_LABELS = {
    'saas_heavy': 'SaaS-Heavy',
    'dc_hosted': 'Data Center Hosted',
    'mixed': 'Mixed Workloads',
    'real_time': 'Real-Time (Voice/Video)',
}

COMPLIANCE_LABELS = {
    'hipaa': 'HIPAA',
    'pci': 'PCI-DSS',
    'fedramp': 'FedRAMP',
    'sox': 'SOX',
    'gdpr': 'GDPR',
    'none': 'None',
}

IT_STAFFING_LABELS = {
    'large_dedicated': 'Large Dedicated Team',
    'small_team': 'Small IT Team',
    'outsourced': 'Outsourced IT',
    'msp': 'Managed Service Provider',
}

TIMELINE_LABELS = {
    'immediate': 'Immediate (< 3 months)',
    '3_6_months': '3-6 Months',
    '6_12_months': '6-12 Months',
    '12_plus': '12+ Months',
}

BUDGET_LABELS = {
    'capex': 'CapEx (Capital Purchase)',
    'opex': 'OpEx (Subscription)',
    'blended': 'Blended CapEx + OpEx',
}

REMOTE_WORKFORCE_LABELS = {
    'minimal': 'Minimal (< 10%)',
    'moderate': 'Moderate (10-40%)',
    'majority': 'Majority (40-80%)',
    'fully_remote': 'Fully Remote (80%+)',
}

EXISTING_SDWAN_LABELS = {
    'none': 'None (Greenfield)',
    'velocloud': 'VMware VeloCloud',
    'silver_peak': 'HPE Aruba (Silver Peak)',
    'viptela': 'Cisco Viptela / Catalyst SD-WAN',
    'fortinet': 'Fortinet SD-WAN',
    'other': 'Other',
}

PRIORITY_LABELS = {
    'cost': 'Cost Optimization',
    'sase': 'SASE / Zero Trust',
    'rapid_deploy': 'Rapid Deployment',
    'leverage_investment': 'Leverage Existing Investment',
    'advanced_threat': 'Advanced Threat Prevention',
    'iot_security': 'IoT Security',
    'multi_cloud': 'Multi-Cloud Connectivity',
    'adem': 'Digital Experience Monitoring',
    'branch_consolidation': 'Branch Device Consolidation',
    'ai_ops': 'AI-Driven Operations',
}


# ---------------------------------------------------------------------------
# Scoring engine
# ---------------------------------------------------------------------------

def _score_priorities(priorities: list[str]) -> tuple[int, int]:
    """Score priority alignment. Returns (panos_raw, prisma_raw) on 0-10 scale."""
    if not priorities:
        return (5, 5)

    panos_raw = 0
    prisma_raw = 0
    for p in priorities:
        deltas = PRIORITY_WEIGHTS.get(p, (0, 0))
        panos_raw += deltas[0]
        prisma_raw += deltas[1]

    max_possible = max(
        sum(d[0] for d in PRIORITY_WEIGHTS.values()),
        sum(d[1] for d in PRIORITY_WEIGHTS.values()),
    )
    if max_possible == 0:
        return (5, 5)

    panos_score = round(panos_raw / max_possible * 10, 1)
    prisma_score = round(prisma_raw / max_possible * 10, 1)

    panos_score = max(panos_score, 1)
    prisma_score = max(prisma_score, 1)

    return (panos_score, prisma_score)


def generate_recommendation(inputs: dict) -> dict:
    """Run the SD-WAN Advisor scoring engine.

    Args:
        inputs: dict with keys for all 13 scoring dimensions plus priorities list.

    Returns:
        dict with recommendation, scores, analysis, executive content, and next steps.
    """
    existing_pa = inputs.get('existing_pa', 'no')
    branch_count = inputs.get('branch_count', '11-50')
    hub_count = inputs.get('hub_count', '1')
    security = inputs.get('security', 'full_ngfw')
    management = inputs.get('management', 'no_preference')
    wan_architecture = inputs.get('wan_architecture', 'hybrid_mpls_internet')
    app_mix = inputs.get('app_mix', 'mixed')
    compliance = inputs.get('compliance', 'none')
    it_staffing = inputs.get('it_staffing', 'small_team')
    timeline = inputs.get('timeline', '3_6_months')
    budget_model = inputs.get('budget_model', 'blended')
    remote_workforce = inputs.get('remote_workforce', 'minimal')
    existing_sdwan = inputs.get('existing_sdwan', 'none')
    priorities = inputs.get('priorities', [])

    # --- Score each category ---
    category_scores = {}

    inv = INVESTMENT_SCORES.get(existing_pa, (5, 7))
    category_scores['investment'] = {
        'panos': inv[0], 'prisma': inv[1],
        'rationale': _investment_rationale(existing_pa),
    }

    sec = SECURITY_SCORES.get(security, (6, 7))
    category_scores['security'] = {
        'panos': sec[0], 'prisma': sec[1],
        'rationale': _security_rationale(security),
    }

    mgmt = MANAGEMENT_SCORES.get(management, (6, 7))
    category_scores['management'] = {
        'panos': mgmt[0], 'prisma': mgmt[1],
        'rationale': _management_rationale(management),
    }

    scale = SCALE_SCORES.get(branch_count, (7, 7))
    category_scores['scale'] = {
        'panos': scale[0], 'prisma': scale[1],
        'rationale': _scale_rationale(branch_count),
    }

    hub = HUB_TOPOLOGY_SCORES.get(hub_count, (7, 7))
    category_scores['hub_topology'] = {
        'panos': hub[0], 'prisma': hub[1],
        'rationale': _hub_topology_rationale(hub_count),
    }

    wan = WAN_ARCHITECTURE_SCORES.get(wan_architecture, (7, 7))
    category_scores['wan_architecture'] = {
        'panos': wan[0], 'prisma': wan[1],
        'rationale': _wan_architecture_rationale(wan_architecture),
    }

    app = APP_MIX_SCORES.get(app_mix, (7, 7))
    category_scores['app_mix'] = {
        'panos': app[0], 'prisma': app[1],
        'rationale': _app_mix_rationale(app_mix),
    }

    comp = COMPLIANCE_SCORES.get(compliance, (5, 5))
    category_scores['compliance'] = {
        'panos': comp[0], 'prisma': comp[1],
        'rationale': _compliance_rationale(compliance),
    }

    staff = IT_STAFFING_SCORES.get(it_staffing, (5, 9))
    category_scores['it_staffing'] = {
        'panos': staff[0], 'prisma': staff[1],
        'rationale': _it_staffing_rationale(it_staffing),
    }

    tl = TIMELINE_SCORES.get(timeline, (6, 8))
    category_scores['timeline'] = {
        'panos': tl[0], 'prisma': tl[1],
        'rationale': _timeline_rationale(timeline),
    }

    bm = BUDGET_SCORES.get(budget_model, (6, 7))
    category_scores['budget_model'] = {
        'panos': bm[0], 'prisma': bm[1],
        'rationale': _budget_rationale(budget_model),
    }

    rw = REMOTE_WORKFORCE_SCORES.get(remote_workforce, (6, 7))
    category_scores['remote_workforce'] = {
        'panos': rw[0], 'prisma': rw[1],
        'rationale': _remote_workforce_rationale(remote_workforce),
    }

    pri = _score_priorities(priorities)
    category_scores['priorities'] = {
        'panos': pri[0], 'prisma': pri[1],
        'rationale': _priorities_rationale(priorities),
    }

    # --- Weighted totals ---
    panos_weighted = 0.0
    prisma_weighted = 0.0
    total_weight = 0

    for key, label, weight in CATEGORIES:
        cs = category_scores[key]
        panos_weighted += cs['panos'] * weight
        prisma_weighted += cs['prisma'] * weight
        total_weight += weight

    panos_score = round(panos_weighted / total_weight * 10, 1)
    prisma_score = round(prisma_weighted / total_weight * 10, 1)

    # --- Recommendation ---
    if panos_score > prisma_score:
        recommendation = 'panos'
        rec_label = 'PAN-OS SD-WAN'
        rec_summary = _panos_summary(inputs)
    elif prisma_score > panos_score:
        recommendation = 'prisma'
        rec_label = 'Prisma SD-WAN'
        rec_summary = _prisma_summary(inputs)
    else:
        recommendation = 'prisma'
        rec_label = 'Prisma SD-WAN'
        rec_summary = 'Both solutions are strong fits. Prisma SD-WAN is recommended as the cloud-first industry trend, but PAN-OS SD-WAN is equally viable.'

    # --- Confidence ---
    score_diff = abs(panos_score - prisma_score)
    max_score = max(panos_score, prisma_score, 1)
    confidence = min(0.5 + (score_diff / max_score) * 0.5, 0.95)
    confidence = round(confidence, 2)

    # --- Feature comparison with dynamic advantage ---
    feature_comparison = []
    for feat in FEATURE_COMPARISON:
        advantage = _determine_advantage(feat['feature'], inputs)
        feature_comparison.append({**feat, 'advantage': advantage})

    # --- Next steps ---
    next_steps = PANOS_NEXT_STEPS[:] if recommendation == 'panos' else PRISMA_NEXT_STEPS[:]

    # --- Executive content generators ---
    executive_narrative = _generate_executive_narrative(inputs, recommendation, panos_score, prisma_score)
    tco_indicators = _generate_tco_indicators(inputs, recommendation)
    risk_assessment = _generate_risk_assessment(inputs)
    implementation_timeline = _generate_implementation_timeline(inputs, recommendation)
    success_metrics = _generate_success_metrics(inputs)
    compliance_alignment = _generate_compliance_alignment(inputs)
    architecture_overview = _generate_architecture_overview(inputs, recommendation)

    return {
        'recommendation': recommendation,
        'rec_label': rec_label,
        'rec_summary': rec_summary,
        'confidence': confidence,
        'panos_score': panos_score,
        'prisma_score': prisma_score,
        'category_scores': category_scores,
        'categories': CATEGORIES,
        'feature_comparison': feature_comparison,
        'next_steps': next_steps,
        'inputs': inputs,
        'executive_narrative': executive_narrative,
        'tco_indicators': tco_indicators,
        'risk_assessment': risk_assessment,
        'implementation_timeline': implementation_timeline,
        'success_metrics': success_metrics,
        'compliance_alignment': compliance_alignment,
        'architecture_overview': architecture_overview,
    }


# ---------------------------------------------------------------------------
# Rationale helpers
# ---------------------------------------------------------------------------

def _investment_rationale(existing_pa: str) -> str:
    if existing_pa == 'yes_panorama':
        return 'Existing PA firewalls managed by Panorama -- SD-WAN is a license activation, maximizing ROI. CSDWAN 12.x or Classic plugin options.'
    if existing_pa == 'yes_scm':
        return 'Strata Cloud Manager already in use -- aligns with both Prisma SD-WAN and PAN-OS CSDWAN 12.x cloud management.'
    return 'No existing Palo Alto investment -- both solutions start on equal footing; Prisma offers simpler cloud onboarding.'


def _security_rationale(security: str) -> str:
    if security == 'full_ngfw':
        return 'Full NGFW at every branch is PAN-OS SD-WAN\'s core value -- integrated IPS, AV, WildFire, DNS Security, DLP.'
    if security == 'cloud_delivered':
        return 'Cloud-delivered security aligns with Prisma SD-WAN + Prisma Access for unified SASE with ZTNA 2.0.'
    return 'Basic firewall needs met by either solution; Prisma offers cost advantage with simpler branch CPE.'


def _management_rationale(management: str) -> str:
    if management == 'on_prem':
        return 'On-premises management preference strongly favors PAN-OS SD-WAN with Panorama.'
    if management == 'cloud':
        return 'Cloud management aligns with Prisma SD-WAN\'s Strata Cloud Manager and AIOps capabilities.'
    if management == 'hybrid':
        return 'Hybrid management works with both -- PAN-OS CSDWAN 12.x supports SCM, Panorama supports cloud-connected mode.'
    return 'No management preference -- both options viable; cloud trend slightly favors Prisma.'


def _scale_rationale(branch_count: str) -> str:
    if branch_count in ('1-10', '11-50'):
        return 'Smaller deployments well-served by PAN-OS SD-WAN with manageable Panorama overhead.'
    if branch_count == '51-200':
        return 'Mid-size deployments work with either -- consider operational model as differentiator.'
    return 'Large-scale deployments benefit from Prisma\'s cloud-native auto-provisioning and AIOps.'


def _hub_topology_rationale(hub_count: str) -> str:
    if hub_count == '1':
        return 'Single hub/DC topology is straightforward -- PAN-OS SD-WAN\'s simpler setup is advantageous.'
    if hub_count == '2':
        return 'Dual hub/DC topology works well with either solution for redundancy.'
    return 'Multi-hub complex topology benefits from Prisma\'s cloud-based orchestration and mesh capabilities.'


def _wan_architecture_rationale(wan: str) -> str:
    if wan == 'mpls_only':
        return 'MPLS-only WAN is a traditional model; PAN-OS provides strong overlay integration.'
    if wan == 'hybrid_mpls_internet':
        return 'Hybrid MPLS + Internet is the most common transition path -- both solutions handle it well.'
    if wan == 'internet_only':
        return 'Internet-only WAN strongly favors Prisma\'s cloud-native architecture and global backbone.'
    return 'LTE/5G primary connectivity benefits from Prisma ION\'s flexible cellular support and cloud management.'


def _app_mix_rationale(app_mix: str) -> str:
    if app_mix == 'saas_heavy':
        return 'SaaS-heavy workloads benefit from Prisma\'s AppFabric SLA optimization and direct cloud breakout.'
    if app_mix == 'dc_hosted':
        return 'Data center-hosted applications benefit from PAN-OS inline inspection and backhauling efficiency.'
    if app_mix == 'mixed':
        return 'Mixed workloads are well-served by either solution -- balanced across SaaS and DC traffic.'
    return 'Real-time applications (voice/video) benefit from Prisma\'s application-aware routing and jitter optimization.'


def _compliance_rationale(compliance: str) -> str:
    if compliance == 'hipaa':
        return 'HIPAA compliance favors PAN-OS for on-premises data inspection and logging with full audit trail.'
    if compliance == 'pci':
        return 'PCI-DSS strongly favors PAN-OS NGFW inline inspection for cardholder data environment segmentation.'
    if compliance in ('fedramp', 'sox'):
        label = 'FedRAMP' if compliance == 'fedramp' else 'SOX'
        return f'{label} compliance benefits from PAN-OS\'s on-premises control plane and audit capabilities.'
    if compliance == 'gdpr':
        return 'GDPR data residency considerations -- Prisma\'s regional cloud presence can align with EU requirements.'
    return 'No compliance requirements -- neutral impact on solution selection.'


def _it_staffing_rationale(it_staffing: str) -> str:
    if it_staffing == 'large_dedicated':
        return 'Large dedicated IT team can fully leverage PAN-OS/Panorama\'s deep configuration capabilities.'
    if it_staffing == 'small_team':
        return 'Small IT team benefits significantly from Prisma\'s cloud automation and simplified operations.'
    if it_staffing == 'outsourced':
        return 'Outsourced IT operations prefer cloud-managed simplicity -- Prisma\'s portal-based approach reduces overhead.'
    return 'MSP model favors Prisma\'s cloud-native multi-tenant management and API-driven automation.'


def _timeline_rationale(timeline: str) -> str:
    if timeline == 'immediate':
        return 'Urgent deployment timeline strongly favors Prisma\'s zero-touch provisioning -- sites can be live in hours.'
    if timeline == '3_6_months':
        return '3-6 month timeline gives some advantage to Prisma for faster ramp-up via cloud provisioning.'
    if timeline == '6_12_months':
        return '6-12 month timeline allows thorough planning -- PAN-OS provides deeper customization during design phase.'
    return 'Extended timeline (12+ months) allows full PAN-OS template design and staged pilot deployment.'


def _budget_rationale(budget: str) -> str:
    if budget == 'capex':
        return 'CapEx budget model favors PA hardware purchase with perpetual SD-WAN licensing.'
    if budget == 'opex':
        return 'OpEx subscription model strongly aligns with Prisma\'s bandwidth-tiered licensing -- predictable monthly costs.'
    return 'Blended CapEx/OpEx model works with either -- PAN-OS BPLA bundle provides hybrid procurement flexibility.'


def _remote_workforce_rationale(remote: str) -> str:
    if remote == 'minimal':
        return 'Minimal remote workforce -- focus on branch office optimization where PAN-OS NGFW excels.'
    if remote == 'moderate':
        return 'Moderate remote workforce -- consider Prisma Access integration for remote users alongside SD-WAN.'
    if remote == 'majority':
        return 'Majority remote workforce strongly favors Prisma\'s SASE convergence -- SD-WAN + Prisma Access as unified platform.'
    return 'Fully remote workforce makes Prisma the clear choice -- native SASE with GlobalProtect + ZTNA integration.'


def _priorities_rationale(priorities: list[str]) -> str:
    if not priorities:
        return 'No specific priorities selected -- neutral impact on recommendation.'
    selected = [PRIORITY_LABELS.get(p, p) for p in priorities]
    panos_favored = [p for p in priorities if PRIORITY_WEIGHTS.get(p, (0, 0))[0] > 0]
    prisma_favored = [p for p in priorities if PRIORITY_WEIGHTS.get(p, (0, 0))[1] > 0]

    if len(panos_favored) > len(prisma_favored):
        return f'Priorities ({", ".join(selected)}) lean toward PAN-OS SD-WAN strengths.'
    if len(prisma_favored) > len(panos_favored):
        return f'Priorities ({", ".join(selected)}) align with Prisma SD-WAN capabilities.'
    return f'Priorities ({", ".join(selected)}) are balanced across both solutions.'


def _determine_advantage(feature: str, inputs: dict) -> str:
    """Determine which product has the advantage for a given feature."""
    security = inputs.get('security', 'full_ngfw')
    management = inputs.get('management', 'no_preference')
    priorities = inputs.get('priorities', [])
    budget = inputs.get('budget_model', 'blended')
    remote = inputs.get('remote_workforce', 'minimal')

    if feature == 'Branch Security':
        return 'panos' if security == 'full_ngfw' else 'prisma'
    if feature == 'Management':
        return 'panos' if management == 'on_prem' else ('prisma' if management == 'cloud' else 'neutral')
    if feature == 'SASE Integration':
        return 'prisma' if 'sase' in priorities else 'neutral'
    if feature == 'IoT Security':
        return 'prisma' if 'iot_security' in priorities else 'neutral'
    if feature == 'Deployment Speed':
        return 'prisma' if 'rapid_deploy' in priorities else 'neutral'
    if feature == 'Zero-Touch Provisioning':
        return 'prisma'
    if feature == 'Licensing':
        return 'prisma' if budget == 'opex' else ('panos' if budget == 'capex' else 'neutral')
    if feature == 'DEM / Monitoring':
        return 'prisma' if 'adem' in priorities else 'neutral'
    if feature == 'Multi-Cloud':
        return 'prisma' if 'multi_cloud' in priorities else 'neutral'
    if feature == 'SD-WAN + ZTNA Convergence':
        return 'prisma' if remote in ('majority', 'fully_remote') else 'neutral'
    if feature == 'AIOps & Autonomous Remediation':
        return 'prisma' if 'ai_ops' in priorities else 'neutral'
    if feature == 'WAN Optimization':
        return 'prisma'
    if feature == 'Application SLA Monitoring':
        return 'prisma'
    return 'neutral'


def _panos_summary(inputs: dict) -> str:
    parts = ['PAN-OS SD-WAN is the recommended solution for this customer profile.']
    if inputs.get('existing_pa') == 'yes_panorama':
        parts.append('The existing Palo Alto firewall investment can be extended with SD-WAN license activation, minimizing new hardware costs.')
    if inputs.get('security') == 'full_ngfw':
        parts.append('Full NGFW security at every branch is PAN-OS SD-WAN\'s core strength -- integrated IPS, AV, WildFire, and DNS Security.')
    if inputs.get('management') == 'on_prem':
        parts.append('On-premises Panorama management aligns with the operational model.')
    if inputs.get('compliance') in ('pci', 'hipaa'):
        parts.append(f'{COMPLIANCE_LABELS.get(inputs["compliance"], "")} compliance requirements favor on-premises data inspection.')
    if 'branch_consolidation' in inputs.get('priorities', []):
        parts.append('Branch device consolidation onto PA-Series NGFW eliminates separate router/firewall stacks.')
    parts.append('Consider Converged CSDWAN (PAN-OS 12.x) for native SD-WAN or Classic plugin (10.x/11.x) for existing deployments.')
    return ' '.join(parts)


def _prisma_summary(inputs: dict) -> str:
    parts = ['Prisma SD-WAN is the recommended solution for this customer profile.']
    if inputs.get('management') == 'cloud':
        parts.append('Cloud-managed operations via Strata Cloud Manager matches the preference for cloud-first infrastructure.')
    if inputs.get('security') == 'cloud_delivered':
        parts.append('Cloud-delivered security through Prisma Access provides comprehensive SASE protection with ZTNA 2.0.')
    if inputs.get('budget_model') == 'opex':
        parts.append('OpEx subscription model aligns with Prisma\'s predictable bandwidth-tiered licensing.')
    if inputs.get('remote_workforce') in ('majority', 'fully_remote'):
        parts.append('Large remote workforce benefits from native SASE convergence -- SD-WAN + Prisma Access + GlobalProtect.')
    if 'sase' in inputs.get('priorities', []):
        parts.append('SASE/Zero Trust priority aligns with Prisma\'s native Prisma Access convergence.')
    branch = inputs.get('branch_count', '')
    if branch in ('201-500', '500+'):
        parts.append('Zero-touch auto-provisioning simplifies deployment across the large branch footprint.')
    return ' '.join(parts)


# ---------------------------------------------------------------------------
# Executive content generators
# ---------------------------------------------------------------------------

def _generate_executive_narrative(inputs: dict, recommendation: str, panos_score: float, prisma_score: float) -> str:
    """Generate 3-4 paragraph executive narrative for CxO presentation."""
    rec_label = 'PAN-OS SD-WAN' if recommendation == 'panos' else 'Prisma SD-WAN'
    alt_label = 'Prisma SD-WAN' if recommendation == 'panos' else 'PAN-OS SD-WAN'
    branch = inputs.get('branch_count', '11-50')
    hub = inputs.get('hub_count', '1')

    para1 = (
        f'Based on a comprehensive analysis of 13 decision criteria spanning infrastructure, '
        f'security, operations, compliance, and business requirements, {rec_label} emerges as the '
        f'recommended SD-WAN solution with a score of {max(panos_score, prisma_score):.0f}/100 '
        f'versus {min(panos_score, prisma_score):.0f}/100 for {alt_label}.'
    )

    # Build context paragraph
    context_parts = [f'The customer environment includes {branch} branch sites and {hub} hub/DC location(s)']
    wan = inputs.get('wan_architecture', 'hybrid_mpls_internet')
    context_parts.append(f'with a {WAN_ARCHITECTURE_LABELS.get(wan, wan).lower()} WAN architecture')
    staff = inputs.get('it_staffing', 'small_team')
    context_parts.append(f'managed by a {IT_STAFFING_LABELS.get(staff, staff).lower()}')
    para2 = '. '.join([', '.join(context_parts) + '.'])

    # Differentiators paragraph
    if recommendation == 'panos':
        para3 = (
            'PAN-OS SD-WAN\'s key differentiators for this profile include integrated NGFW security at every branch, '
            'deep policy customization through Panorama, and the ability to leverage existing Palo Alto infrastructure. '
            'The Converged CSDWAN (PAN-OS 12.x) provides native SD-WAN capabilities without requiring a separate plugin.'
        )
    else:
        para3 = (
            'Prisma SD-WAN\'s key differentiators for this profile include cloud-native operations with zero-touch provisioning, '
            'AppFabric application-aware routing, and native SASE convergence with Prisma Access. '
            'AIOps and ADEM provide autonomous network optimization and end-to-end digital experience monitoring.'
        )

    para4 = (
        'This recommendation should be validated through a proof-of-concept deployment. '
        'The following report sections provide TCO indicators, implementation timeline, '
        'risk assessment, and success metrics to support the procurement decision.'
    )

    return f'{para1}\n\n{para2}\n\n{para3}\n\n{para4}'


def _generate_tco_indicators(inputs: dict, recommendation: str) -> dict:
    """Generate directional TCO indicators (not dollar amounts)."""
    budget = inputs.get('budget_model', 'blended')
    branch = inputs.get('branch_count', '11-50')
    existing = inputs.get('existing_pa', 'no')

    # Relative cost model descriptions (flat string dicts for renderers)
    panos_model = {
        'model': 'CapEx-Heavy',
        'hardware': 'PA-Series branch + hub appliances',
        'licensing': 'SD-WAN license per device + security subscriptions',
        'management': 'Panorama (hardware or VM)',
        'support': 'Annual support and maintenance',
        'note': 'BPLA bundle simplifies procurement with single SKU per device',
    }

    prisma_model = {
        'model': 'OpEx Subscription',
        'hardware': 'ION appliance (purchase or lease)',
        'licensing': 'Bandwidth-tiered subscription per site',
        'management': 'Cloud management included in subscription',
        'support': 'Included in subscription',
        'note': 'Predictable monthly costs, no upfront management infrastructure',
    }

    # Directional indicators (include 'advantage' key for renderers)
    if existing == 'yes_panorama':
        year1 = {'panos': 'Lower', 'prisma': 'Higher', 'advantage': 'panos', 'reason': 'Existing PA hardware requires only license activation'}
        year3 = {'panos': 'Lower', 'prisma': 'Comparable', 'advantage': 'panos', 'reason': 'Subscription costs converge over time'}
        year5 = {'panos': 'Comparable', 'prisma': 'Comparable', 'advantage': 'neutral', 'reason': 'Hardware refresh cycle equalizes costs'}
    elif budget == 'opex':
        year1 = {'panos': 'Higher', 'prisma': 'Lower', 'advantage': 'prisma', 'reason': 'No upfront CapEx for Prisma; PA requires hardware purchase'}
        year3 = {'panos': 'Comparable', 'prisma': 'Lower', 'advantage': 'prisma', 'reason': 'Prisma subscription includes management and updates'}
        year5 = {'panos': 'Comparable', 'prisma': 'Comparable', 'advantage': 'neutral', 'reason': 'Long-term costs normalize across solutions'}
    else:
        year1 = {'panos': 'Comparable', 'prisma': 'Comparable', 'advantage': 'neutral', 'reason': 'Both require initial CPE investment'}
        year3 = {'panos': 'Comparable', 'prisma': 'Comparable', 'advantage': 'neutral', 'reason': 'Ongoing costs depend on site count and bandwidth'}
        year5 = {'panos': 'Comparable', 'prisma': 'Comparable', 'advantage': 'neutral', 'reason': 'Hardware refresh and subscription renewals'}

    return {
        'panos_model': panos_model,
        'prisma_model': prisma_model,
        'year1': year1,
        'year3': year3,
        'year5': year5,
    }


def _generate_risk_assessment(inputs: dict) -> list[dict]:
    """Generate risk assessment with per-solution mitigations."""
    risks = []

    risks.append({
        'category': 'Deployment Complexity',
        'description': 'Risk of deployment delays due to configuration complexity and site readiness.',
        'panos_mitigation': 'Use Panorama templates and device groups for standardized, repeatable deployments. CSDWAN 12.x simplifies initial setup.',
        'prisma_mitigation': 'Zero-touch provisioning and cloud-based configuration minimize on-site complexity. Sites can be pre-staged entirely from cloud.',
        'severity': 'medium',
    })

    risks.append({
        'category': 'Operational Readiness',
        'description': 'Risk that IT staff lack expertise to operate and troubleshoot the chosen solution.',
        'panos_mitigation': 'Leverage existing PAN-OS expertise if customer has PA firewalls. Extensive training and certification programs available.',
        'prisma_mitigation': 'Cloud-managed simplicity reduces operational burden. AIOps provides automated troubleshooting and remediation suggestions.',
        'severity': 'high' if inputs.get('it_staffing') in ('outsourced', 'msp') else 'medium',
    })

    risks.append({
        'category': 'Vendor Lock-in',
        'description': 'Risk of dependency on a single vendor ecosystem for networking and security.',
        'panos_mitigation': 'Standard IPSec tunnels and BGP routing enable interoperability. Multi-vendor support in Panorama.',
        'prisma_mitigation': 'API-driven architecture and CloudBlades allow third-party integration. Standard routing protocols maintained.',
        'severity': 'low',
    })

    risks.append({
        'category': 'Security Posture',
        'description': 'Risk of security gaps during migration or from insufficient branch security.',
        'panos_mitigation': 'Full NGFW security maintained at every branch throughout migration. No security compromise during transition.',
        'prisma_mitigation': 'Prisma Access provides cloud-delivered security during and after migration. ZTNA 2.0 for comprehensive protection.',
        'severity': 'high' if inputs.get('compliance') not in ('none', None) else 'medium',
    })

    risks.append({
        'category': 'Application Performance',
        'description': 'Risk of degraded application performance during and after SD-WAN deployment.',
        'panos_mitigation': 'Path quality profiles and traffic distribution ensure SLA compliance. FEC and packet duplication for critical apps.',
        'prisma_mitigation': 'AppFabric provides application-aware SLA management. ADEM monitors end-to-end experience with real-time alerting.',
        'severity': 'medium',
    })

    if inputs.get('existing_sdwan', 'none') != 'none':
        risks.append({
            'category': 'Migration from Existing SD-WAN',
            'description': f'Risk of disruption when migrating from {EXISTING_SDWAN_LABELS.get(inputs.get("existing_sdwan", ""), "existing SD-WAN")}.',
            'panos_mitigation': 'Parallel deployment with phased site migration. Standard routing protocols enable coexistence.',
            'prisma_mitigation': 'Cloud orchestration enables gradual site cutover. ION appliances can run alongside existing equipment.',
            'severity': 'high',
        })

    return risks


def _generate_implementation_timeline(inputs: dict, recommendation: str) -> list[dict]:
    """Generate phased implementation timeline."""
    timeline_pref = inputs.get('timeline', '3_6_months')
    branch = inputs.get('branch_count', '11-50')

    # Adjust durations based on timeline preference and scale
    if timeline_pref == 'immediate':
        multiplier = 0.5
    elif timeline_pref == '3_6_months':
        multiplier = 1.0
    elif timeline_pref == '6_12_months':
        multiplier = 1.5
    else:
        multiplier = 2.0

    if branch in ('201-500', '500+'):
        multiplier *= 1.5

    def weeks(base):
        return max(1, round(base * multiplier))

    phases = [
        {
            'phase': 'Phase 1: Planning & Design',
            'name': 'Phase 1: Planning & Design',
            'duration': f'{weeks(2)}-{weeks(3)} weeks',
            'activities': [
                'Network assessment and site survey',
                'SD-WAN architecture design (hub/spoke/mesh)',
                'Security policy framework design',
                'WAN circuit inventory and readiness check',
                'Configuration template development',
            ],
            'milestones': [
                'Architecture design document approved',
                'Site readiness assessment complete',
                'Lab validation environment ready',
            ],
        },
        {
            'phase': 'Phase 2: Pilot Deployment',
            'name': 'Phase 2: Pilot Deployment',
            'duration': f'{weeks(2)}-{weeks(4)} weeks',
            'activities': [
                'Deploy 2-3 pilot sites (1 hub + 2 branches)',
                'Validate SD-WAN overlay connectivity',
                'Test application SLA policies',
                'Security policy validation and tuning',
                'Performance baseline measurement',
            ],
            'milestones': [
                'Pilot sites operational with SD-WAN overlay',
                'Application SLA targets validated',
                'Stakeholder sign-off on pilot results',
            ],
        },
        {
            'phase': 'Phase 3: Production Rollout',
            'name': 'Phase 3: Production Rollout',
            'duration': f'{weeks(4)}-{weeks(8)} weeks',
            'activities': [
                'Phased site deployment (batches of 5-10 sites)',
                'Automated provisioning for new sites',
                'Monitoring dashboard setup and alerting',
                'Documentation and runbook creation',
                'Staff training and knowledge transfer',
            ],
            'milestones': [
                'All sites migrated to SD-WAN',
                'Legacy WAN decommission plan approved',
                'Operations team fully trained',
            ],
        },
        {
            'phase': 'Phase 4: Optimization',
            'name': 'Phase 4: Optimization',
            'duration': f'{weeks(3)}-{weeks(6)} weeks',
            'activities': [
                'Application SLA fine-tuning',
                'WAN circuit optimization (MPLS reduction if applicable)',
                'Security policy hardening',
                'Performance reporting and KPI dashboards',
                'Continuous improvement process establishment',
            ],
            'milestones': [
                'KPI targets achieved',
                'Cost savings realized from WAN optimization',
                'Operational handover complete',
            ],
        },
    ]

    return phases


def _generate_success_metrics(inputs: dict) -> list[dict]:
    """Generate KPIs for measuring SD-WAN deployment success."""
    metrics = [
        {
            'category': 'Application Performance',
            'kpi': 'Application SLA Achievement',
            'metric': 'Application SLA Achievement',
            'name': 'Application SLA Achievement',
            'target': '> 99.5% of time within defined SLA thresholds',
            'measurement': 'Path quality monitoring and ADEM/Panorama dashboards',
        },
        {
            'category': 'Application Performance',
            'kpi': 'Latency Reduction',
            'metric': 'Latency Reduction',
            'name': 'Latency Reduction',
            'target': '20-40% reduction for SaaS and cloud applications',
            'measurement': 'Before/after latency comparison per application',
        },
        {
            'category': 'Network Availability',
            'kpi': 'WAN Uptime',
            'metric': 'WAN Uptime',
            'name': 'WAN Uptime',
            'target': '99.99% availability with automatic failover',
            'measurement': 'Link health monitoring and failover event logs',
        },
        {
            'category': 'Network Availability',
            'kpi': 'Failover Time',
            'metric': 'Failover Time',
            'name': 'Failover Time',
            'target': '< 1 second for path failover on critical applications',
            'measurement': 'Sub-second failover validation during testing',
        },
        {
            'category': 'Cost Optimization',
            'kpi': 'WAN Cost Reduction',
            'metric': 'WAN Cost Reduction',
            'name': 'WAN Cost Reduction',
            'target': '20-40% reduction through MPLS offload to broadband/LTE',
            'measurement': 'Monthly WAN circuit cost comparison',
        },
        {
            'category': 'Deployment Velocity',
            'kpi': 'Site Deployment Time',
            'metric': 'Site Deployment Time',
            'name': 'Site Deployment Time',
            'target': '< 4 hours for zero-touch branch activation',
            'measurement': 'Time from hardware arrival to full SD-WAN operation',
        },
        {
            'category': 'Security Posture',
            'kpi': 'Security Policy Coverage',
            'metric': 'Security Policy Coverage',
            'name': 'Security Policy Coverage',
            'target': '100% of branches with enforced security policies',
            'measurement': 'Policy compliance audit across all sites',
        },
        {
            'category': 'Operational Efficiency',
            'kpi': 'Mean Time to Resolution (MTTR)',
            'metric': 'Mean Time to Resolution (MTTR)',
            'name': 'Mean Time to Resolution (MTTR)',
            'target': '50% reduction in network incident resolution time',
            'measurement': 'Ticketing system MTTR before/after comparison',
        },
    ]
    return metrics


def _generate_compliance_alignment(inputs: dict) -> dict | None:
    """Generate compliance alignment details. Returns None if no compliance selected."""
    compliance = inputs.get('compliance', 'none')
    if compliance == 'none':
        return None

    frameworks = {
        'hipaa': {
            'framework': 'HIPAA',
            'full_name': 'Health Insurance Portability and Accountability Act',
            'requirements': [
                'Encryption of ePHI data in transit',
                'Access controls and audit logging',
                'Network segmentation for healthcare data',
                'Incident detection and response',
            ],
            'panos_alignment': [
                'IPSec encryption on all SD-WAN tunnels with FIPS 140-2 validated modules',
                'Panorama provides centralized audit logging and access controls',
                'Zone-based segmentation with NGFW policies isolates ePHI networks',
                'Integrated IPS/AV provides real-time threat detection at each branch',
            ],
            'prisma_alignment': [
                'IPSec encryption on ION tunnels with cloud-managed key rotation',
                'Cloud-based centralized logging and RBAC via Strata Cloud Manager',
                'Path-level segmentation and VRF support for network isolation',
                'Cloud-delivered security via Prisma Access for comprehensive threat prevention',
            ],
        },
        'pci': {
            'framework': 'PCI-DSS',
            'full_name': 'Payment Card Industry Data Security Standard',
            'requirements': [
                'Network segmentation of cardholder data environment (CDE)',
                'Encryption of cardholder data in transit',
                'Firewall at every network perimeter',
                'Continuous monitoring and logging',
            ],
            'panos_alignment': [
                'NGFW zone-based segmentation provides CDE isolation at every branch',
                'IPSec tunnels with AES-256 encryption for all SD-WAN traffic',
                'Full NGFW at every branch satisfies perimeter firewall requirement',
                'Panorama centralized logging with compliance-ready reporting',
            ],
            'prisma_alignment': [
                'Policy-based micro-segmentation with VRF for CDE isolation',
                'IPSec encryption on all ION tunnels with automated key management',
                'Zone-based firewall on ION appliances; Prisma Access for cloud security',
                'Cloud-based centralized logging with automated compliance dashboards',
            ],
        },
        'fedramp': {
            'framework': 'FedRAMP',
            'full_name': 'Federal Risk and Authorization Management Program',
            'requirements': [
                'FIPS 140-2 validated cryptographic modules',
                'Continuous monitoring and reporting',
                'Access control and identity management',
                'Incident response capabilities',
            ],
            'panos_alignment': [
                'PAN-OS supports FIPS 140-2 mode for all cryptographic operations',
                'Panorama provides continuous monitoring with government-grade logging',
                'RBAC and multi-factor authentication for management access',
                'Integrated threat prevention with automated incident response playbooks',
            ],
            'prisma_alignment': [
                'ION appliances support FIPS 140-2 validated encryption',
                'Cloud-based continuous monitoring with FedRAMP-authorized cloud infrastructure',
                'SAML/SCIM integration for enterprise identity management',
                'AIOps-driven incident detection with automated remediation workflows',
            ],
        },
        'sox': {
            'framework': 'SOX',
            'full_name': 'Sarbanes-Oxley Act',
            'requirements': [
                'Internal controls over financial reporting systems',
                'Audit trail and change management',
                'Access controls and segregation of duties',
                'Data integrity and availability',
            ],
            'panos_alignment': [
                'NGFW policies enforce access controls for financial systems',
                'Panorama provides comprehensive audit trail and config versioning',
                'Role-based access with approval workflows for policy changes',
                'HA and redundancy ensure availability of financial applications',
            ],
            'prisma_alignment': [
                'Cloud-based policy enforcement with centralized compliance management',
                'Strata Cloud Manager maintains full change log and configuration history',
                'RBAC with cloud-native identity integration and MFA',
                'Cloud-native HA with automatic failover for business continuity',
            ],
        },
        'gdpr': {
            'framework': 'GDPR',
            'full_name': 'General Data Protection Regulation',
            'requirements': [
                'Data protection by design and default',
                'Data residency and cross-border transfer controls',
                'Right to access and data portability',
                'Breach notification within 72 hours',
            ],
            'panos_alignment': [
                'DLP integration at NGFW level for data-at-rest and in-transit protection',
                'On-premises Panorama ensures data stays within geographic boundaries',
                'Granular logging and reporting for data access audits',
                'Real-time threat detection enables rapid breach identification and notification',
            ],
            'prisma_alignment': [
                'Cloud-delivered DLP via Prisma Access for comprehensive data protection',
                'Regional cloud presence with EU-specific deployment options',
                'Centralized reporting via SCM for data access transparency',
                'AIOps anomaly detection accelerates breach identification within GDPR timelines',
            ],
        },
    }

    data = frameworks.get(compliance)
    if not data:
        return None

    # Zip parallel lists into list-of-dicts for renderers
    reqs = data.get('requirements', [])
    panos = data.get('panos_alignment', [])
    prisma = data.get('prisma_alignment', [])
    merged = []
    for i, req in enumerate(reqs):
        merged.append({
            'requirement': req,
            'panos_approach': panos[i] if i < len(panos) else '',
            'prisma_approach': prisma[i] if i < len(prisma) else '',
            'panos_alignment': panos[i] if i < len(panos) else '',
            'prisma_alignment': prisma[i] if i < len(prisma) else '',
        })

    return {
        'framework': data['framework'],
        'full_name': data['full_name'],
        'requirements': merged,
    }


def _generate_architecture_overview(inputs: dict, recommendation: str) -> dict:
    """Generate structured architecture description."""
    wan = inputs.get('wan_architecture', 'hybrid_mpls_internet')
    hub = inputs.get('hub_count', '1')
    branch = inputs.get('branch_count', '11-50')
    security = inputs.get('security', 'full_ngfw')
    management = inputs.get('management', 'no_preference')

    # Topology description
    if hub == '1':
        topology = 'Hub-and-Spoke'
        topology_desc = 'Single hub/DC with all branches connecting via SD-WAN overlay tunnels.'
    elif hub == '2':
        topology = 'Dual-Hub Hub-and-Spoke'
        topology_desc = 'Dual hub/DC sites for redundancy with branches connecting to nearest hub.'
    else:
        topology = 'Multi-Hub Mesh'
        topology_desc = 'Multiple hub/DC sites with intelligent mesh connectivity and regional affinity.'

    # WAN description
    wan_desc = WAN_ARCHITECTURE_LABELS.get(wan, 'Hybrid')

    # Security model
    if security == 'full_ngfw':
        security_desc = 'Full NGFW at every site -- IPS, AV, WildFire, URL Filtering, DNS Security'
    elif security == 'cloud_delivered':
        security_desc = 'Cloud-delivered security via Prisma Access -- ZTNA 2.0, SWG, CASB, DLP'
    else:
        security_desc = 'Basic stateful firewall with zone-based policy enforcement'

    # Management plane
    if recommendation == 'panos':
        if management == 'on_prem':
            mgmt_desc = 'Panorama (on-premises) for centralized policy management and monitoring'
        elif management == 'cloud':
            mgmt_desc = 'Strata Cloud Manager for cloud-native management of PAN-OS CSDWAN 12.x'
        else:
            mgmt_desc = 'Panorama or Strata Cloud Manager (based on operational preference)'
    else:
        mgmt_desc = 'Strata Cloud Manager with AIOps for cloud-native management and automation'

    return {
        'topology': topology,
        'topology_description': topology_desc,
        'wan_type': wan_desc,
        'branch_count': branch,
        'hub_count': hub,
        'security_model': security_desc,
        'management_plane': mgmt_desc,
        'data_plane': 'IPSec overlay tunnels with path quality monitoring, FEC, and sub-second failover',
    }
