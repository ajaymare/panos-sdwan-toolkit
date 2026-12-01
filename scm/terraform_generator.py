"""Generate Terraform HCL files from parsed PAN-OS SD-WAN configurations.

Produces a self-contained Terraform project targeting the paloaltonetworks/scm
provider to deploy SD-WAN configuration to Strata Cloud Manager (SCM).
"""
from __future__ import annotations

import io
import os
import re
import zipfile
from typing import Any

from parsers.base import FeatureResult
from scm.mapper import map_results


# ---------------------------------------------------------------------------
# HCL helpers
# ---------------------------------------------------------------------------

def _sanitize_tf_name(name: str) -> str:
    """Convert a resource name to a valid Terraform identifier."""
    s = name.lower().strip()
    s = re.sub(r'[^a-z0-9_]', '_', s)
    s = re.sub(r'_+', '_', s).strip('_')
    if s and s[0].isdigit():
        s = 'r_' + s
    return s or 'unnamed'


# Global per-generation name tracker — reset before each generation run.
_seen_tf_names: dict[str, int] = {}


def _unique_tf_name(name: str) -> str:
    """Return a unique Terraform resource name, appending _2, _3, ... on collision."""
    base = _sanitize_tf_name(name)
    count = _seen_tf_names.get(base, 0) + 1
    _seen_tf_names[base] = count
    return base if count == 1 else f'{base}_{count}'


def _hcl_value(value: Any, indent: int = 2) -> str:
    """Render a Python value as HCL."""
    pad = '  ' * indent
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        escaped = value.replace('\\', '\\\\').replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(value, list):
        if not value:
            return '[]'
        if all(isinstance(v, str) for v in value):
            items = ', '.join(f'"{v}"' for v in value)
            return f'[{items}]'
        # List of objects
        lines = ['[']
        for item in value:
            lines.append(f'{pad}  {{')
            if isinstance(item, dict):
                for k, v in item.items():
                    lines.append(f'{pad}    {k} = {_hcl_value(v, indent + 2)}')
            lines.append(f'{pad}  }},')
        lines.append(f'{pad}]')
        return '\n'.join(lines)
    if isinstance(value, dict):
        if not value:
            return '{}'
        lines = ['{']
        for k, v in value.items():
            lines.append(f'{pad}  {k} = {_hcl_value(v, indent + 1)}')
        lines.append(f'{pad}}}')
        return '\n'.join(lines)
    return f'"{value}"'


def _hcl_block(block_type: str, labels: list[str], attrs: dict[str, Any],
               nested_blocks: dict[str, dict | list] | None = None) -> str:
    """Render a complete HCL block.

    All nested structures use argument (``=``) syntax, which is what the
    ``paloaltonetworks/scm`` Terraform provider expects.  The legacy
    ``nested_blocks`` parameter is merged into ``attrs`` for backwards
    compatibility.
    """
    if nested_blocks:
        attrs = {**attrs, **nested_blocks}

    label_str = ' '.join(f'"{l}"' for l in labels)
    lines = [f'{block_type} {label_str} {{']

    for key, val in attrs.items():
        lines.append(f'  {key} = {_hcl_value(val, 1)}')

    lines.append('}')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Resource mapping: mapper scm_resource_name → Terraform resource type
# ---------------------------------------------------------------------------

_RESOURCE_MAP = {
    'sdwan_path_quality_profiles': 'scm_sdwan_path_quality_profile',
    'sdwan_traffic_distribution_profiles': 'scm_sdwan_traffic_distribution_profile',
    'sdwan_policies': 'scm_sdwan_rule',
    'security_rules': 'scm_security_rule',
    'nat_rules': 'scm_nat_rule',
    'ike_gateways': 'scm_ike_gateway',
    'ipsec_tunnels': 'scm_ipsec_tunnel',
    'bgp_routing_profiles': 'scm_bgp_routing',
    'zones': 'scm_zone',
    'custom_applications': 'scm_application',
    'sdwan_vpn_clusters': 'scm_auto_vpn_cluster',
    'sdwan_devices': 'scm_auto_vpn_cluster',
    'interfaces': 'scm_ethernet_interface',
    'sdwan_interface_profiles': 'scm_sdwan_path_quality_profile',  # placeholder
    'sdwan_bgp_policies': 'scm_bgp_routing',
}

_TF_FILE_MAP = {
    'sdwan_path_quality_profiles': 'path_quality.tf',
    'sdwan_traffic_distribution_profiles': 'traffic_distribution.tf',
    'sdwan_policies': 'sdwan_rules.tf',
    'security_rules': 'security_rules.tf',
    'nat_rules': 'nat_rules.tf',
    'ike_gateways': 'vpn.tf',
    'ipsec_tunnels': 'vpn.tf',
    'bgp_routing_profiles': 'routing.tf',
    'zones': 'zones.tf',
    'custom_applications': 'applications.tf',
    'sdwan_vpn_clusters': 'auto_vpn.tf',
    'sdwan_devices': 'auto_vpn.tf',
    'interfaces': 'interfaces.tf',
    'sdwan_interface_profiles': 'interface_profiles.tf',
    'sdwan_bgp_policies': 'routing.tf',
}

# Display names for comments
_DISPLAY_NAMES = {
    'sdwan_path_quality_profiles': 'SD-WAN Path Quality Profiles',
    'sdwan_traffic_distribution_profiles': 'SD-WAN Traffic Distribution Profiles',
    'sdwan_policies': 'SD-WAN Policy Rules (App-ID Steering)',
    'security_rules': 'Security Rules',
    'nat_rules': 'NAT Rules',
    'ike_gateways': 'IKE Gateways',
    'ipsec_tunnels': 'IPSec Tunnels',
    'bgp_routing_profiles': 'BGP Routing Profiles',
    'zones': 'Security Zones',
    'custom_applications': 'Custom Applications',
    'sdwan_vpn_clusters': 'SD-WAN VPN Clusters (Auto-VPN)',
    'sdwan_devices': 'SD-WAN Devices',
    'interfaces': 'Network Interfaces',
    'sdwan_interface_profiles': 'SD-WAN Interface Profiles',
    'sdwan_bgp_policies': 'SD-WAN BGP Policies',
}


# ---------------------------------------------------------------------------
# Per-resource HCL converters
# ---------------------------------------------------------------------------

def _convert_path_quality(payload: dict, folder: str) -> str:
    """Convert path quality payload to scm_sdwan_path_quality_profile HCL.

    Schema requires: metric (Required) with jitter (Required) and latency (Required).
    Each sub-object needs sensitivity (String, Required) + threshold (Number, Required).
    pkt_loss is Optional but follows same structure.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    metric = payload.get('metric', {})
    metric_block: dict[str, Any] = {}

    # jitter — Required under metric
    jitter_src = metric.get('jitter', {})
    if isinstance(jitter_src, dict):
        metric_block['jitter'] = {
            'sensitivity': jitter_src.get('sensitivity', 'medium'),
            'threshold': jitter_src.get('threshold', 100),
        }
    else:
        metric_block['jitter'] = {'sensitivity': 'medium', 'threshold': 100}

    # latency — Required under metric
    latency_src = metric.get('latency', {})
    if isinstance(latency_src, dict):
        metric_block['latency'] = {
            'sensitivity': latency_src.get('sensitivity', 'medium'),
            'threshold': latency_src.get('threshold', 250),
        }
    else:
        metric_block['latency'] = {'sensitivity': 'medium', 'threshold': 250}

    # pkt_loss — Optional but include if present
    pkt_loss_src = metric.get('pkt_loss', {})
    if isinstance(pkt_loss_src, dict) and pkt_loss_src:
        metric_block['pkt_loss'] = {
            'sensitivity': pkt_loss_src.get('sensitivity', 'medium'),
            'threshold': pkt_loss_src.get('threshold', 5),
        }

    attrs['metric'] = metric_block

    return _hcl_block('resource', ['scm_sdwan_path_quality_profile', tf_name], attrs)


def _convert_traffic_distribution(payload: dict, folder: str) -> str:
    """Convert traffic distribution payload to scm_sdwan_traffic_distribution_profile HCL."""
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }
    if payload.get('traffic_distribution'):
        attrs['traffic_distribution'] = payload['traffic_distribution']

    # Link tags as list-of-objects (argument syntax)
    link_tags = payload.get('link_tags', [])
    weights_str = payload.get('weights', '')
    if link_tags:
        tag_list = []
        weights = [w.strip() for w in weights_str.split(',')] if weights_str else []
        for i, tag in enumerate(link_tags):
            tag_entry: dict[str, Any] = {'name': tag}
            if i < len(weights):
                try:
                    tag_entry['weight'] = int(weights[i])
                except ValueError:
                    pass
            tag_list.append(tag_entry)
        attrs['link_tags'] = tag_list

    return _hcl_block('resource', ['scm_sdwan_traffic_distribution_profile', tf_name], attrs)


def _convert_sdwan_rule(payload: dict, folder: str) -> str:
    """Convert SD-WAN policy payload to scm_sdwan_rule HCL.

    Schema Required fields: action (with Required traffic_distribution_profile),
    application, destination, from, name, path_quality_profile, position,
    service, source, source_user, to.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    # All Required fields with sensible defaults
    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
        'position': payload.get('position', 'pre'),
        'from': payload.get('from', ['any']),
        'to': payload.get('to', ['any']),
        'source': payload.get('source', ['any']),
        'destination': payload.get('destination', ['any']),
        'source_user': payload.get('source_user', ['any']),
        'application': payload.get('application', ['any']),
        'service': payload.get('service', ['any']),
    }

    # path_quality_profile — Required at top level
    attrs['path_quality_profile'] = payload.get('path_quality_profile', 'Best-Effort')

    # action — Required, with Required traffic_distribution_profile inside
    td = payload.get('traffic_distribution_profile', '')
    if not td:
        # Try extracting from action dict if mapper provided it nested
        action_src = payload.get('action', {})
        if isinstance(action_src, dict):
            td = action_src.get('traffic_distribution_profile', 'Best-Effort')
        else:
            td = 'Best-Effort'
    attrs['action'] = {'traffic_distribution_profile': td}

    # Optional fields
    if payload.get('saas_quality_profile'):
        attrs['saas_quality_profile'] = payload['saas_quality_profile']
    if payload.get('error_correction_profile'):
        attrs['error_correction_profile'] = payload['error_correction_profile']
    if payload.get('description'):
        attrs['description'] = payload['description']
    if payload.get('disabled'):
        attrs['disabled'] = True

    return _hcl_block('resource', ['scm_sdwan_rule', tf_name], attrs)


def _convert_security_rule(payload: dict, folder: str) -> str:
    """Convert security rule payload to scm_security_rule HCL.

    Based on official example: requires category, source_user, from, to, etc.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
        'position': 'pre',
    }

    for field in ('from', 'to', 'source', 'destination', 'application', 'service'):
        if payload.get(field):
            attrs[field] = payload[field]

    attrs.setdefault('source', ['any'])
    attrs.setdefault('destination', ['any'])
    attrs.setdefault('source_user', ['any'])
    attrs.setdefault('category', ['any'])
    attrs.setdefault('application', ['any'])
    attrs.setdefault('service', ['any'])
    attrs.setdefault('from', ['any'])
    attrs.setdefault('to', ['any'])

    action = payload.get('action', 'allow')
    attrs['action'] = action

    if payload.get('log_end') is not None:
        attrs['log_end'] = payload['log_end']
    if payload.get('disabled'):
        attrs['disabled'] = True

    return _hcl_block('resource', ['scm_security_rule', tf_name], attrs)


def _convert_nat_rule(payload: dict, folder: str) -> str:
    """Convert NAT rule payload to scm_nat_rule HCL.

    Based on official example: source_translation and destination_translation
    are nested objects with dynamic_ip_and_port, static_ip, or dynamic_ip.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    for field in ('from', 'to', 'source', 'destination'):
        if payload.get(field):
            attrs[field] = payload[field]

    attrs.setdefault('from', ['any'])
    attrs.setdefault('to', ['any'])
    attrs.setdefault('source', ['any'])
    attrs.setdefault('destination', ['any'])

    # service — Required String (not a list) in scm_nat_rule
    svc = payload.get('service')
    if isinstance(svc, list):
        attrs['service'] = svc[0] if svc else 'any'
    elif isinstance(svc, str) and svc:
        attrs['service'] = svc
    else:
        attrs['service'] = 'any'

    if payload.get('disabled'):
        attrs['disabled'] = True

    # Source translation
    src_trans = payload.get('source_translation')
    if src_trans and isinstance(src_trans, dict):
        attrs['source_translation'] = src_trans
    elif src_trans and isinstance(src_trans, str):
        # String description — add as comment
        lines = [f'# source_translation: {src_trans}']
        lines.append(_hcl_block('resource', ['scm_nat_rule', tf_name], attrs))
        return '\n'.join(lines)

    # Destination translation
    dst_trans = payload.get('destination_translation')
    if dst_trans and isinstance(dst_trans, dict):
        attrs['destination_translation'] = dst_trans

    return _hcl_block('resource', ['scm_nat_rule', tf_name], attrs)


def _convert_ike_gateway(payload: dict, folder: str) -> str:
    """Convert IKE gateway payload to scm_ike_gateway HCL.

    Based on official example: peer_address = {ip = "x.x.x.x"},
    authentication = {pre_shared_key = {key = "..."}},
    protocol = {ikev1 = {...}, ikev2 = {...}}.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    # peer_address — ensure correct structure {ip = "x.x.x.x"}
    peer = payload.get('peer_address', {})
    if isinstance(peer, str):
        attrs['peer_address'] = {'ip': peer}
    elif isinstance(peer, dict):
        if not any(k in peer for k in ('ip', 'fqdn', 'dynamic')):
            # Raw IP was passed as value
            ip_val = peer.get('value', peer.get('address', ''))
            attrs['peer_address'] = {'ip': ip_val} if ip_val else {'dynamic': {}}
        else:
            attrs['peer_address'] = peer
    else:
        attrs['peer_address'] = {'dynamic': {}}

    # authentication — Required object {pre_shared_key: {key: "..."}}
    auth = payload.get('authentication', {})
    if isinstance(auth, dict) and auth:
        attrs['authentication'] = auth
    else:
        attrs['authentication'] = {
            'pre_shared_key': {'key': 'CHANGE_ME'},
        }

    # protocol — Required object {version, ikev1, ikev2}
    proto = payload.get('protocol', {})
    if isinstance(proto, dict) and proto:
        attrs['protocol'] = proto
    else:
        attrs['protocol'] = {
            'version': 'ikev2-preferred',
            'ikev2': {
                'dpd': {'enable': True},
            },
        }

    return _hcl_block('resource', ['scm_ike_gateway', tf_name], attrs)


def _convert_ipsec_tunnel(payload: dict, folder: str) -> str:
    """Convert IPSec tunnel payload to scm_ipsec_tunnel HCL.

    Based on official example: auto_key.ike_gateway is a list of objects
    [{name = "gw-name"}], ipsec_crypto_profile is a string.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    if payload.get('tunnel_interface'):
        attrs['tunnel_interface'] = payload['tunnel_interface']
    if payload.get('anti_replay') is not None:
        attrs['anti_replay'] = payload['anti_replay']

    # Build auto_key — required attribute
    auto_key = payload.get('auto_key', {})
    if auto_key:
        ak: dict[str, Any] = {}
        # ike_gateway must be list of objects [{name = "..."}]
        ike_gw = auto_key.get('ike_gateway') or auto_key.get('ike-gateway', [])
        if isinstance(ike_gw, str):
            ak['ike_gateway'] = [{'name': ike_gw}]
        elif isinstance(ike_gw, list):
            gw_list = []
            for g in ike_gw:
                if isinstance(g, str):
                    gw_list.append({'name': g})
                elif isinstance(g, dict):
                    gw_list.append(g)
            ak['ike_gateway'] = gw_list if gw_list else [{'name': name}]
        else:
            ak['ike_gateway'] = [{'name': name}]
        crypto = auto_key.get('ipsec_crypto_profile') or auto_key.get('ipsec-crypto-profile', '') or 'default'
        ak['ipsec_crypto_profile'] = crypto
        attrs['auto_key'] = ak
    else:
        attrs['auto_key'] = {
            'ike_gateway': [{'name': name}],
            'ipsec_crypto_profile': 'default',
        }

    if payload.get('tunnel_monitor', {}).get('enable'):
        tm: dict[str, Any] = {'enable': True}
        if payload['tunnel_monitor'].get('destination_ip'):
            tm['destination_ip'] = payload['tunnel_monitor']['destination_ip']
        attrs['tunnel_monitor'] = tm

    return _hcl_block('resource', ['scm_ipsec_tunnel', tf_name], attrs)


def _convert_bgp_routing(payload: dict, folder: str) -> str:
    """Convert BGP routing payload to scm_bgp_routing HCL.

    Note: scm_bgp_routing does not accept ``folder`` — it is a global
    singleton resource. ``backbone_routing`` must be one of:
    no-asymmetric-routing, asymmetric-routing-only, asymmetric-routing-with-load-share.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    lines = [f'# BGP Routing Profile: {name}']
    if payload.get('router_id'):
        lines.append(f'# Router ID: {payload["router_id"]}')
    if payload.get('local_as'):
        lines.append(f'# Local AS: {payload["local_as"]}')

    attrs: dict[str, Any] = {}
    # backbone_routing is an enum, not the ASN value
    attrs['backbone_routing'] = 'no-asymmetric-routing'

    lines.append(_hcl_block('resource', ['scm_bgp_routing', tf_name], attrs))
    return '\n'.join(lines)


def _convert_zone(payload: dict, folder: str) -> str:
    """Convert zone payload to scm_zone HCL."""
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    network = payload.get('network', {})
    if network:
        attrs['network'] = network

    return _hcl_block('resource', ['scm_zone', tf_name], attrs)


def _convert_interface(payload: dict, folder: str) -> str:
    """Convert interface payload to scm_ethernet_interface HCL.

    Based on official example: layer3.ip is a list of objects [{name = "x.x.x.x/y"}].
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    if payload.get('comment'):
        attrs['comment'] = payload['comment']

    # Determine interface mode — layer3 is default for SD-WAN interfaces
    mode = payload.get('mode', 'layer3')
    layer_attrs: dict[str, Any] = {}

    # IP addresses — official format: ip = [{name = "198.18.1.1/24"}]
    ips = payload.get('ip_addresses') or payload.get('ip')
    if ips:
        if isinstance(ips, str):
            ips = [ips]
        layer_attrs['ip'] = [{'name': ip} for ip in ips]

    attrs[mode] = layer_attrs if layer_attrs else {}

    return _hcl_block('resource', ['scm_ethernet_interface', tf_name], attrs)


def _convert_application(payload: dict, folder: str) -> str:
    """Convert custom application payload to scm_application HCL.

    Schema requires: category (String, Required), name (String, Required),
    risk (String, Required — must be a string like "1", not an int).
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
        'folder': folder,
    }

    # category — Required String
    attrs['category'] = payload.get('category') or 'general-internet'
    if payload.get('subcategory'):
        attrs['subcategory'] = payload['subcategory']
    if payload.get('technology'):
        attrs['technology'] = payload['technology']

    # risk — Required String (mapper may produce int, must be str)
    risk = payload.get('risk')
    if risk is not None:
        attrs['risk'] = str(risk)
    else:
        attrs['risk'] = '1'

    return _hcl_block('resource', ['scm_application', tf_name], attrs)


def _convert_vpn_cluster(payload: dict, folder: str) -> str:
    """Convert VPN cluster payload to scm_auto_vpn_cluster HCL.

    Based on official example: gateways and branches are lists of objects
    with name (serial), interfaces [{name, sdwan_link_settings}], etc.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    attrs: dict[str, Any] = {
        'name': name,
    }

    cluster_type = payload.get('type', 'hub-spoke')
    attrs['type'] = cluster_type
    attrs['enable_sdwan'] = True

    # Hubs / gateways
    hubs = payload.get('hubs', [])
    if hubs:
        gw_list = []
        for hub in hubs:
            if isinstance(hub, str):
                gw_list.append({'name': hub})
            elif isinstance(hub, dict):
                gw_entry: dict[str, Any] = {'name': hub.get('name', '')}
                if hub.get('priority'):
                    gw_entry['priority'] = hub['priority']
                if hub.get('bgp_redistribution_profile'):
                    gw_entry['bgp_redistribution_profile'] = hub['bgp_redistribution_profile']
                if hub.get('interfaces'):
                    intf_list = []
                    for intf in hub['interfaces']:
                        intf_entry: dict[str, Any] = {'name': intf.get('name', '')}
                        if intf.get('sdwan_link_settings'):
                            sls = intf['sdwan_link_settings']
                            sls_entry: dict[str, Any] = {}
                            if sls.get('sdwan_interface_profile'):
                                sls_entry['sdwan_interface_profile'] = sls['sdwan_interface_profile']
                            if sls.get('sdwan_gateway'):
                                sls_entry['sdwan_gateway'] = sls['sdwan_gateway']
                            sls_entry['upstream_nat'] = {'enable': bool(sls.get('upstream_nat'))}
                            intf_entry['sdwan_link_settings'] = sls_entry
                        intf_list.append(intf_entry)
                    gw_entry['interfaces'] = intf_list
                gw_list.append(gw_entry)
        attrs['gateways'] = gw_list

    branches = payload.get('branches', [])
    if branches:
        br_list = []
        for branch in branches:
            if isinstance(branch, str):
                br_list.append({'name': branch})
            elif isinstance(branch, dict):
                br_entry: dict[str, Any] = {'name': branch.get('name', '')}
                if branch.get('bgp_redistribution_profile'):
                    br_entry['bgp_redistribution_profile'] = branch['bgp_redistribution_profile']
                if branch.get('interfaces'):
                    intf_list2 = []
                    for intf in branch['interfaces']:
                        intf_entry2: dict[str, Any] = {'name': intf.get('name', '')}
                        if intf.get('sdwan_link_settings'):
                            sls2 = intf['sdwan_link_settings']
                            sls_entry2: dict[str, Any] = {}
                            if sls2.get('sdwan_interface_profile'):
                                sls_entry2['sdwan_interface_profile'] = sls2['sdwan_interface_profile']
                            sls_entry2['upstream_nat'] = {'enable': bool(sls2.get('upstream_nat'))}
                            intf_entry2['sdwan_link_settings'] = sls_entry2
                        intf_list2.append(intf_entry2)
                    br_entry['interfaces'] = intf_list2
                br_list.append(br_entry)
        attrs['branches'] = br_list

    return _hcl_block('resource', ['scm_auto_vpn_cluster', tf_name], attrs)


def _convert_sdwan_device(payload: dict, folder: str) -> str:
    """Convert SD-WAN device payload to a comment block (devices are part of auto_vpn_cluster)."""
    name = payload.get('name', 'unnamed')
    dev_type = payload.get('type', 'branch')
    bgp = payload.get('bgp', {})

    lines = [f'# SD-WAN Device: {name} (type: {dev_type})']
    if payload.get('router_name'):
        lines.append(f'#   Router Name: {payload["router_name"]}')
    if payload.get('site'):
        lines.append(f'#   Site: {payload["site"]}')
    if bgp.get('router_id'):
        lines.append(f'#   BGP Router ID: {bgp["router_id"]}')
    if bgp.get('as_number'):
        lines.append(f'#   BGP AS: {bgp["as_number"]}')
    if bgp.get('loopback_address'):
        lines.append(f'#   Loopback: {bgp["loopback_address"]}')
    lines.append(f'# Note: Add this device to the appropriate scm_auto_vpn_cluster resource above')
    return '\n'.join(lines)


def _convert_bgp_policy(payload: dict, folder: str) -> str:
    """Convert BGP policy payload to a comment block."""
    name = payload.get('name', 'unnamed')
    rules = payload.get('rules', [])
    lines = [f'# BGP Policy: {name}']
    if rules:
        lines.append(f'#   Security Rules: {", ".join(rules)}')
    return '\n'.join(lines)


def _convert_interface_profile(payload: dict, folder: str) -> str:
    """Convert SD-WAN interface profile to a comment + variable block.

    Interface profiles don't have a direct Terraform resource in the SCM provider.
    They are configured as part of Auto-VPN cluster link settings.
    """
    name = payload.get('name', 'unnamed')
    tf_name = _unique_tf_name(name)

    lines = [f'# SD-WAN Interface Profile: {name}']
    lines.append(f'# Note: Interface profiles are applied via scm_auto_vpn_cluster sdwan_link_settings')

    props = []
    for key in ('link_type', 'link_tag', 'path_monitoring', 'probe_frequency',
                'probe_idle_time', 'failback_hold_time', 'maximum_upload', 'maximum_download'):
        if payload.get(key) is not None:
            props.append(f'#   {key}: {payload[key]}')
    if props:
        lines.extend(props)

    # Generate a local value for reference
    lines.append(f'')
    lines.append(f'locals {{')
    lines.append(f'  interface_profile_{tf_name} = {{')
    for key in ('link_type', 'link_tag', 'path_monitoring', 'probe_frequency',
                'probe_idle_time', 'failback_hold_time', 'maximum_upload', 'maximum_download'):
        if payload.get(key) is not None:
            lines.append(f'    {key} = {_hcl_value(payload[key], 2)}')
    lines.append(f'  }}')
    lines.append(f'}}')

    return '\n'.join(lines)


# Converter dispatch
_CONVERTERS = {
    'sdwan_path_quality_profiles': _convert_path_quality,
    'sdwan_traffic_distribution_profiles': _convert_traffic_distribution,
    'sdwan_policies': _convert_sdwan_rule,
    'security_rules': _convert_security_rule,
    'nat_rules': _convert_nat_rule,
    'ike_gateways': _convert_ike_gateway,
    'ipsec_tunnels': _convert_ipsec_tunnel,
    'bgp_routing_profiles': _convert_bgp_routing,
    'zones': _convert_zone,
    'custom_applications': _convert_application,
    'sdwan_vpn_clusters': _convert_vpn_cluster,
    'sdwan_devices': _convert_sdwan_device,
    'interfaces': _convert_interface,
    'sdwan_interface_profiles': _convert_interface_profile,
    'sdwan_bgp_policies': _convert_bgp_policy,
}


# ---------------------------------------------------------------------------
# Static file generators
# ---------------------------------------------------------------------------

def _make_provider_tf() -> str:
    return '''terraform {
  required_providers {
    scm = {
      source  = "paloaltonetworks/scm"
      version = ">= 0.9.0"
    }
  }
}

provider "scm" {
  host          = var.scm_host
  auth_url      = var.scm_auth_url
  client_id     = var.scm_client_id
  client_secret = var.scm_client_secret
  scope         = var.scm_tsg_id
  logging       = "quiet"
}
'''


def _make_variables_tf(folder: str) -> str:
    return f'''variable "scm_host" {{
  description = "SCM API hostname (without https://)"
  type        = string
  default     = "api.sase.paloaltonetworks.com"
}}

variable "scm_auth_url" {{
  description = "SCM OAuth2 token endpoint"
  type        = string
  default     = "https://auth.apps.paloaltonetworks.com/auth/v1/oauth2/access_token"
}}

variable "scm_client_id" {{
  description = "SCM OAuth2 Client ID"
  type        = string
}}

variable "scm_client_secret" {{
  description = "SCM OAuth2 Client Secret"
  type        = string
  sensitive   = true
}}

variable "scm_tsg_id" {{
  description = "SCM Tenant Service Group ID"
  type        = string
}}

variable "scm_folder" {{
  description = "SCM folder for resource placement"
  type        = string
  default     = "{folder}"
}}
'''


def _make_tfvars(credentials: dict[str, str] | None = None) -> str:
    creds = credentials or {}
    host = creds.get('host', 'api.sase.paloaltonetworks.com')
    auth_url = creds.get('auth_url', 'https://auth.apps.paloaltonetworks.com/auth/v1/oauth2/access_token')
    cid = creds.get('client_id', 'YOUR_CLIENT_ID_HERE')
    csec = creds.get('client_secret', 'YOUR_CLIENT_SECRET_HERE')
    tsg = creds.get('tsg_id', 'YOUR_TSG_ID_HERE')

    return f'''# SCM Credentials — update with your values
# For production, use environment variables or a .tfvars file NOT checked into git
#   export TF_VAR_scm_client_id="..."
#   export TF_VAR_scm_client_secret="..."
#   export TF_VAR_scm_tsg_id="..."

# SCM API endpoints (change for QA/staging environments)
scm_host          = "{host}"
scm_auth_url      = "{auth_url}"

scm_client_id     = "{cid}"
scm_client_secret = "{csec}"
scm_tsg_id        = "{tsg}"
'''


def _make_outputs_tf(mapped: dict[str, dict]) -> str:
    lines = ['# Outputs — resource IDs for reference', '']
    for resource_name, info in mapped.items():
        tf_type = _RESOURCE_MAP.get(resource_name)
        if not tf_type or resource_name in ('sdwan_devices', 'sdwan_bgp_policies',
                                             'sdwan_interface_profiles'):
            continue
        display = _DISPLAY_NAMES.get(resource_name, resource_name)
        safe_name = _sanitize_tf_name(resource_name)
        lines.append(f'# output "{safe_name}_ids" {{')
        lines.append(f'#   description = "IDs of created {display}"')
        lines.append(f'#   value       = [for r in {tf_type}.* : r.id]')
        lines.append(f'# }}')
        lines.append('')
    return '\n'.join(lines)


def _make_readme(mapped: dict[str, dict]) -> str:
    features = []
    for rn in mapped:
        display = _DISPLAY_NAMES.get(rn, rn)
        count = len(mapped[rn]['payloads'])
        folder = mapped[rn]['folder']
        tf_type = _RESOURCE_MAP.get(rn, 'N/A')
        features.append(f'| {display} | {count} | `{tf_type}` | {folder} |')

    features_table = '\n'.join(features) if features else '| (none detected) | | | |'

    return f"""# SCM Terraform Configuration — PAN-OS SD-WAN

Auto-generated Terraform configuration to deploy PAN-OS SD-WAN settings
to Palo Alto Networks Strata Cloud Manager (SCM).

## Prerequisites

- Terraform >= 1.5
- SCM service account with API access (client_id, client_secret, tsg_id)
- `paloaltonetworks/scm` Terraform provider

## Quick Start

1. Update credentials in `terraform.tfvars` (or use environment variables):
   ```bash
   export TF_VAR_scm_client_id="your-client-id"
   export TF_VAR_scm_client_secret="your-client-secret"
   export TF_VAR_scm_tsg_id="your-tsg-id"
   ```

2. Initialize Terraform:
   ```bash
   terraform init
   ```

3. Preview changes:
   ```bash
   terraform plan
   ```

4. Apply configuration:
   ```bash
   terraform apply
   ```

5. To destroy all managed resources:
   ```bash
   terraform destroy
   ```

## Extracted Features

| Feature | Count | Terraform Resource | SCM Folder |
|---------|-------|--------------------|------------|
{features_table}

## Folder Mapping

SCM folders are auto-detected from PAN-OS source containers:
- PAN-OS `shared` -> SCM `Shared`
- PAN-OS `device-group` / `template` / `NGFW` -> SCM `Remote Networks`

Override the default folder via the `scm_folder` variable.

## File Structure

```
provider.tf              - Provider configuration
variables.tf             - Variable declarations
terraform.tfvars         - Credential values (DO NOT commit to git)
path_quality.tf          - SD-WAN Path Quality Profiles
traffic_distribution.tf  - SD-WAN Traffic Distribution Profiles
sdwan_rules.tf           - SD-WAN Policy Rules
security_rules.tf        - Security Rules
nat_rules.tf             - NAT Rules
vpn.tf                   - IKE Gateways & IPSec Tunnels
routing.tf               - BGP Routing
zones.tf                 - Security Zones
interfaces.tf            - Network Interfaces
applications.tf          - Custom Applications
auto_vpn.tf              - Auto-VPN Clusters
interface_profiles.tf    - SD-WAN Interface Profiles (as locals)
outputs.tf               - Output values
```

## Notes

- Terraform state tracks all managed resources — use `terraform plan` to preview changes
- The SCM provider handles OAuth2 authentication automatically
- Interface profiles are stored as `locals` since there is no dedicated Terraform resource;
  they are applied via `scm_auto_vpn_cluster` sdwan_link_settings
- Review all generated resources before applying to production

---
Generated by PAN-OS SD-WAN Configuration Analyzer
"""


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def generate_terraform_zip(
    results: list[FeatureResult],
    output_dir: str,
    filename: str = 'scm-terraform.zip',
    selected_features: list[str] | None = None,
    credentials: dict[str, str] | None = None,
) -> str:
    """Generate a Terraform project ZIP from parsed FeatureResults.

    Args:
        results: List of FeatureResult objects from the parser pipeline.
        output_dir: Directory to write the ZIP file into.
        filename: Name of the ZIP file.
        selected_features: Optional list of scm_resource_names to include.
            If None, all features are included.
        credentials: Optional SCM credentials dict with keys
            'client_id', 'client_secret', 'tsg_id'.

    Returns:
        Full path to the generated ZIP file.
    """
    # Reset name tracker for this generation run
    _seen_tf_names.clear()

    mapped = map_results(results)

    if selected_features is not None:
        mapped = {k: v for k, v in mapped.items() if k in selected_features}

    # Determine default folder from mapped data
    default_folder = 'Shared'
    for info in mapped.values():
        default_folder = info.get('folder', 'Shared')
        break

    # Group HCL blocks by output file
    file_blocks: dict[str, list[str]] = {}

    for resource_name, info in mapped.items():
        converter = _CONVERTERS.get(resource_name)
        if not converter:
            continue

        tf_file = _TF_FILE_MAP.get(resource_name, f'{resource_name}.tf')
        display = _DISPLAY_NAMES.get(resource_name, resource_name)
        folder = info.get('folder', default_folder)

        blocks = file_blocks.setdefault(tf_file, [])
        if not blocks:
            blocks.append(f'# {display}')
            blocks.append(f'# Auto-generated from PAN-OS configuration')
            blocks.append('')
        else:
            blocks.append('')
            blocks.append(f'# --- {display} ---')
            blocks.append('')

        for payload in info['payloads']:
            hcl = converter(payload, folder)
            blocks.append(hcl)
            blocks.append('')

    # Assemble ZIP
    buf = io.BytesIO()
    prefix = 'scm-terraform'

    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f'{prefix}/provider.tf', _make_provider_tf())
        zf.writestr(f'{prefix}/variables.tf', _make_variables_tf(default_folder))
        zf.writestr(f'{prefix}/terraform.tfvars', _make_tfvars(credentials))

        for tf_file, blocks in file_blocks.items():
            content = '\n'.join(blocks)
            zf.writestr(f'{prefix}/{tf_file}', content)

        zf.writestr(f'{prefix}/outputs.tf', _make_outputs_tf(mapped))
        zf.writestr(f'{prefix}/README.md', _make_readme(mapped))

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, filename)
    with open(out_path, 'wb') as f:
        f.write(buf.getvalue())

    return out_path
