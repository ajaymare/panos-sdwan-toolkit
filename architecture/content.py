"""Static technical content for the architecture document.

Source: PAN-OS SD-WAN Administration guide (rev. 2025-11-10) and the PAN-OS SD-WAN
getting-started / activation guides (plugin up to 3.4.x, PAN-OS 12.1), via the
solution architecture template. Re-verify limits, models and release notes when
the guide revision changes.
"""

SOURCE_NOTE = ('Source: PAN-OS SD-WAN Administration guide (rev. 2025-11-10). Limits and version '
               'support are as documented at that revision; confirm against the current release '
               'notes and hardware compatibility documentation before implementation.')

# PAN-OS -> (SD-WAN plugin versions, Panorama plugin support)
PLUGIN_MATRIX = [
    ('10.1', ['2.1.x', '2.2.x'], '2.1.x, 2.2.x'),
    ('10.2', ['3.0.x'], '2.2.x, 3.0.x'),
    ('11.0', ['3.1.x'], '3.0.x, 3.1.x'),
    ('11.1', ['3.2.x'], '3.1.x, 3.2.x'),
    ('11.2', ['3.3.x'], '3.2.x, 3.3.x'),
    ('12.1', ['3.4.x'], '3.3.x, 3.4.x'),
]

MGMT_OPTIONS = [
    ('Plugin', 'SD-WAN plugin installed on Panorama', 'None required'),
    ('Licensing (besides Advanced SD-WAN per firewall)', 'Panorama',
     'AIOps for NGFW Premium or SCM Pro, or SCM Essentials (NGFW only)'),
    ('Grouping of config', 'Templates / template stacks + device groups (hub and branch)',
     'Separate hub and branch folders (and snippets); link tags best created at the All Firewalls folder'),
    ('Zones', 'Pre-create predefined zones (best practice)',
     'Plugin auto-creates zones; pre-provisioning still recommended so existing security rules can reference them'),
    ('Onboarding', 'Managed devices, CSV/bulk import',
     'Cloud Management enabled via account team; onboard and activate firewalls/licenses in SCM'),
]

DESIGN_CONSTRAINTS = [
    'All SD-WAN interfaces on a firewall must be in the same virtual router (logical router with Advanced Routing).',
    'On multi-vsys firewalls, SD-WAN must be configured entirely in vsys1; it cannot span virtual systems.',
    'An SD-WAN interface holds links of one type only (all VPN or all DIA).',
    'The Advanced Routing Engine (logical routers) is supported from PAN-OS 11.0 / SD-WAN plugin 3.1.',
    'Panorama must be reachable by IP address; FQDN is not supported for SD-WAN.',
]

VPN_CLUSTER_RULES = [
    'Topology types: hub-and-spoke (branch-to-branch traffic passes through the hub) or full mesh '
    '(PAN-OS 10.0.3+, plugin 2.0.1+; branches with or without hubs).',
    'Full mesh with dynamic branch IP addresses needs DDNS: ZTP plugin 1.0.1+ on Panorama, device '
    'certificates on all firewalls, all firewalls under one CSP account, Applications & Threats content '
    '8354+, and egress allowed to the ZTP/DDNS FQDNs. If a CPE performs source NAT, enable Upstream NAT '
    '(type DDNS) and create a 1:1 destination NAT (no port translation) on the CPE (customer responsibility).',
    'Cluster authentication is Pre-Shared Key (default) or Certificate (plugin 3.2.0+). One type per cluster; '
    'all member devices must match; neither cluster name nor authentication type can be changed after '
    'creation (delete and recreate). A hub in two clusters needs both clusters on the same type. With PSK, the '
    'Panorama master key must match the managed firewalls\' master key or the push fails.',
    'Cluster names must not contain underscores or spaces (otherwise monitoring data is not displayed).',
    'Define a VPN address pool (IPv4 and/or IPv6, up to 20 ranges); the commit/push fails without it. '
    'IPv6 interfaces/tunnels are supported from plugin 3.2.0; dual-stack forms an IPv4 tunnel.',
    'Up to four hubs in a design (counting PAN-OS hubs in DIA AnyPath and Prisma Access hubs together where applicable).',
    'autogen_hubs_cluster is created automatically when a DIA-link SD-WAN interface is first configured; it '
    'exists only for Panorama monitoring and does not build tunnels.',
]

PQ_PPK_NOTE = ('Post-quantum VPN (PQ PPK): PAN-OS 11.1.8+/plugin 3.2.3+ and PAN-OS 11.2.5+/plugin 3.3.3+; '
               'PSK authentication only; not supported on PA-220; all clusters sharing a hub must be either '
               'PQ PPK or standard PSK; existing clusters are not changed by default.')

LINK_RULES = [
    'Supported WAN link types: ADSL/DSL, cable, Ethernet, fiber, LTE/3G/4G/5G, MPLS, microwave/radio, '
    'satellite, WiFi, or anything that terminates as Ethernet on the firewall interface.',
    'Public link types (Ethernet, ADSL/DSL, cable, fiber, LTE/3G/4G/5G, WiFi, Other) form tunnels with each '
    'other; private types (e.g., MPLS) form tunnels only with the same type.',
    'Point-to-point Private Link1-4 types are available from PAN-OS 11.0.4+/plugin 3.1.3, 11.1.3+/3.2.1 and '
    '11.2.0+/3.3.0 (Panorama, firewalls and plugin must all be at the level). Plain-text traffic from branch '
    'to hub is not supported on these; the hub needs an SD-WAN rule with public link type only for backhauled '
    'internet traffic, or that traffic is dropped.',
    'Aggregate Ethernet interfaces and subinterfaces provide link redundancy; VLAN tags segment SD-WAN traffic.',
    'Up to four IP addresses per SD-WAN interface, but Auto VPN uses only the first IPv4 address for the tunnel.',
    'Link tags: all links with the same tag form a link bundle; group by a common criterion (preference or cost). '
    'Tags are referenced by traffic distribution profiles and must be pushed to hubs and branches first.',
]

TDP_METHODS = [
    ('Best Available Path', 'Cost is not a factor; any path may be used',
     'Brownout: affected sessions move to a better path and stay on a still-qualified path after recovery '
     '(no failback). Blackout: all sessions move to the next best path.'),
    ('Top Down Priority', 'Expensive or low-capacity links should be a last resort',
     'Tags tried in list order. Brownout sessions move to a better path and fail back when the higher-priority '
     'path recovers; blackout moves to the next tag. If no tag qualifies, falls back to Best Available Path.'),
    ('Weighted Session Distribution', 'Static percentage loading for latency-insensitive bulk traffic',
     'Brownout sessions do not fail over; blackout moves traffic to other tags per weights.'),
]

SDWAN_BEHAVIOUR = [
    'Up to four link tags per traffic distribution profile; profile name maximum 31 alphanumeric characters. '
    'Sub-second path selection applies only with default path-monitoring/probe settings.',
    'On link failure the firewall migrates at most 1,000 sessions per minute to the next best path '
    '(for example, 3,000 sessions take about 3 minutes). Factor this into failover expectations.',
    'Sessions that match no SD-WAN rule hit an implied round-robin rule over all links and are not tracked in '
    'SD-WAN reporting. A catch-all SD-WAN rule is placed at the end of the rule list.',
    'Error correction (FEC / packet duplication) applies to VPN tunnels only (not DIA, not Prisma Access hubs); '
    'packets larger than 1,340 bytes bypass it; PAN-OS 10.0.2+/plugin 2.0+ on both ends. Packet duplication '
    'costs more bandwidth than FEC; neither helps with congestion.',
    'SaaS Quality Profile monitors DIA paths to SaaS applications (active probe to up to 4 static IPs or one '
    'FQDN/URL, or passive) on branch NGFWs only, not Prisma Access hubs.',
]

ZONES = [
    ('zone-internet', 'Traffic to/from the untrusted internet'),
    ('zone-to-hub', 'Branch to hub, and hub to hub'),
    ('zone-to-branch', 'Hub to branch, and branch to branch'),
    ('zone-internal', 'Internal traffic at a location'),
    ('zone-to-pa-hub', 'Traffic to a Prisma Access hub (plugin 2.2+; uses one zone of the platform zone budget)'),
]

SCALE_LIMITS = [
    ('Branches per VPN cluster', '256 (hub-and-spoke), 64 (full mesh)'),
    ('Hubs per VPN cluster', '4'),
    ('VPN clusters per Panorama', '32'),
    ('SD-WAN interfaces per firewall', '8'),
    ('Members of the principal virtual interface (DIA AnyPath)', '9'),
    ('SD-WAN policy rules', '64 per device group'),
]

SUPPORTED_PLATFORMS = ('PA-220/220R, PA-400 series, PA-500 series (PA-505, PA-505-5G), PA-800 series, PA-1400, '
                       'PA-3200, PA-3400, PA-5200 series (including PA-5450), PA-7000 series, PA-7500, '
                       'VM-Series, CN-Series.')

HA_NOTES = [
    'Hubs and branches support active/passive HA only. Configure HA before adding the peers as SD-WAN devices '
    'so the same configuration is pushed to both. From PAN-OS 12.1.2 / plugin 3.4.0, HA peers are added with '
    '"Add HA Peer" (auto-discovered, configuration synchronized; mandatory for HA devices).',
    'SD-WAN session-distribution statistics are not synchronized across HA; after failover only new-session '
    'statistics are shown.',
]

OPS_NOTES = [
    'Provisioning on Panorama: add firewalls by serial number (CSV import supported), associate them to a '
    'device group and template stack, then Commit and Commit-and-Push.',
    'Bulk onboarding: export the empty SD-WAN device CSV and complete per-site IP address, virtual router, site '
    'name, zones and BGP information; Panorama uses it to configure hubs/branches and auto-provision VPN tunnels.',
    'Configuration model: separate template and template stack for hubs and for branches (identical configuration '
    'across all hubs and across all branches; variables limit template count); device groups SD-WAN_Hub and '
    'SD-WAN_Branch (parent: Shared). The first of the two automatic commits on a combined device-group/template '
    'push is expected to fail; verify the second in Tasks.',
    'Out-of-band management: do not rely solely on the overlay for Panorama reachability; provide a dedicated '
    'IPsec tunnel or other path to Panorama outside the SD-WAN overlay.',
    'Log forwarding to Panorama and device monitoring data push are required for SD-WAN monitoring and '
    'reporting. Monitoring is reported on the receiving firewall (hub-to-branch traffic appears on the branch).',
    'If the Advanced SD-WAN license expires: SD-WAN configuration remains but stops functioning, path selection '
    'and link-health monitoring stop, new sessions round-robin across the SD-WAN interface and existing sessions '
    'stay on their link. Plan renewals accordingly.',
]

DIA_NOTES = [
    'Split tunneling: public-IP applications use the DIA interface; private/hub-bound applications use the VPN '
    'interface. Internet and private traffic never share a VPN tunnel.',
    'DIA failover to MPLS: MPLS link type on hub and branch, VPN Data Tunnel Support enabled in the interface '
    'profile (otherwise private data leaves outside the tunnel), a Top Down Priority profile listing the MPLS '
    'tag, and a hub with an internet path and routing.',
]

ANYPATH_NOTE = ('DIA AnyPath (PAN-OS 10.0.3+): DIA links can fail over to VPN tunnels to a hub (or backup hubs) '
                'to reach the internet. The principal virtual interface holds DIA, hub and branch virtual '
                'interfaces (maximum nine members), becomes the default route automatically and is steered with '
                'Top Down Priority profiles. Members should be in the same security zone, with at least one '
                'Ethernet/cable/ADSL/fiber/LTE/WiFi member.')

PRISMA_NOTES = [
    'Prisma Access can act as an SD-WAN hub (plugin 2.2+): hubs are Prisma Access compute nodes, branches are '
    'PAN-OS firewalls, and IKE/IPsec tunnels are created automatically.',
    'Known limitations: no import/export of Prisma Access-related SD-WAN configuration; no load/revert for Prisma '
    'Access configuration; onboarding to an existing RN-SPN is not supported (delete and re-onboard the branch); '
    'no SD-WAN CLI on Prisma Access; no path selection for traffic originating on the compute node; Prisma Access '
    'statistics are not in SD-WAN reporting.',
]

# Initial path-quality thresholds (starting points; validated during pilot)
PQP_DEFAULTS = {
    'rt': ('150 ms / 30 ms / 1%', 'Best Available Path'),
    'bc': ('200 ms / 50 ms / 2%', 'Top Down Priority'),
    'saas': ('250 ms / 75 ms / 3%', 'Best Available Path (DIA)'),
    'bulk': ('400 ms / 100 ms / 5%', 'Weighted Session Distribution'),
}

DEFAULT_TESTS = [
    ('T1', 'Primary link failure at branch', 'Traffic moves to alternate link within the agreed target', 'TR-2'),
    ('T2', 'Path quality degradation (loss / latency)', 'Traffic is steered per the path quality profile', 'TR-1'),
    ('T3', 'Hub failure', 'Failover to secondary hub; session behavior documented', 'TR-2'),
    ('T4', 'DIA steering for SaaS', 'SaaS traffic exits locally at the branch', 'TR-3'),
    ('T5', 'Management-plane outage', 'Data plane behavior documented and acceptable', 'TR-5'),
]

DEFAULT_RACI = [
    ('Design sign-off', 'A', 'R', 'C'),
    ('Circuit procurement', 'A/R', 'C', 'C'),
    ('Config build and deployment', 'A', 'R', 'R'),
    ('Acceptance testing', 'A/R', 'C', 'R'),
    ('Operations / support', 'A/R', 'C', 'C'),
]

GLOSSARY = [
    ('VIF / SD-WAN interface', 'Logical grouping of same-type links (VPN or DIA) on a firewall.'),
    ('Link tag', 'Label applied to a link via an interface profile; links sharing a tag form a bundle.'),
    ('TDP', 'Traffic distribution profile: link tags plus a distribution method.'),
    ('PQP', 'Path quality profile: latency, jitter and loss thresholds with a sensitivity.'),
    ('SQP', 'SaaS quality profile: monitors DIA paths to SaaS applications.'),
    ('FEC', 'Forward error correction, for loss-sensitive applications over VPN tunnels.'),
    ('VPN cluster', 'Set of hubs and branches that automatically build tunnels to each other.'),
    ('Auto VPN', 'Automatic IKE/IPsec tunnel provisioning between cluster members.'),
    ('DIA', 'Direct Internet Access: breakout to the internet at the branch.'),
    ('DIA AnyPath', 'DIA links that can fail over to VPN tunnels to reach the internet via a hub.'),
    ('ZTP', 'Zero Touch Provisioning of firewalls.'),
    ('SCM', 'Strata Cloud Manager.'),
    ('ARE', 'Advanced Routing Engine (logical routers).'),
    ('ADEM', 'Autonomous Digital Experience Management.'),
]
