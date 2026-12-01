"""Vendor knowledge base schema and utilities for SD-WAN vendor comparison."""

import json
import os
from collections import OrderedDict

KNOWLEDGE_DIR = os.path.join(os.path.dirname(__file__))

# 10 categories with weights summing to 100
FEATURE_CATEGORIES = OrderedDict([
    ('SD-WAN Core', {
        'weight': 12,
        'description': 'Core SD-WAN functionality including interface profiles, path quality, traffic distribution, and policies',
    }),
    ('Traffic Steering', {
        'weight': 10,
        'description': 'Application-aware traffic steering strategies and SLA-based path selection',
    }),
    ('VPN & Overlay', {
        'weight': 12,
        'description': 'VPN topology, overlay orchestration, dynamic mesh, and tunnel management',
    }),
    ('Routing', {
        'weight': 10,
        'description': 'Dynamic routing protocols, multi-VR/VRF, BFD, and advanced routing features',
    }),
    ('Security Integration', {
        'weight': 15,
        'description': 'NGFW capabilities, threat prevention, SSL inspection, and zero trust',
    }),
    ('Management & Orchestration', {
        'weight': 10,
        'description': 'Central management, automation, templates, ZTP, and multi-tenancy',
    }),
    ('Analytics & Monitoring', {
        'weight': 8,
        'description': 'Real-time monitoring, SLA dashboards, telemetry, and AIOps',
    }),
    ('HA & Reliability', {
        'weight': 8,
        'description': 'High availability, failover, FEC, packet duplication, and resilience',
    }),
    ('Cloud Integration', {
        'weight': 8,
        'description': 'SASE convergence, cloud on-ramp, SaaS optimization, and multi-cloud',
    }),
    ('Licensing & Deployment', {
        'weight': 7,
        'description': 'Licensing model, form factors, deployment flexibility, and TCO',
    }),
])


def load_vendor(name: str) -> dict:
    """Load a vendor knowledge JSON file by name (e.g., 'panos_sdwan')."""
    filepath = os.path.join(KNOWLEDGE_DIR, f'{name}.json')
    if not os.path.exists(filepath):
        raise FileNotFoundError(f'Vendor knowledge file not found: {name}.json')
    with open(filepath, 'r') as f:
        data = json.load(f)
    _validate_vendor(data, name)
    return data


def list_vendors() -> list:
    """List all available vendor knowledge files with metadata."""
    vendors = []
    for filename in sorted(os.listdir(KNOWLEDGE_DIR)):
        if not filename.endswith('.json'):
            continue
        filepath = os.path.join(KNOWLEDGE_DIR, filename)
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            vendors.append({
                'id': filename.replace('.json', ''),
                'vendor': data.get('vendor', ''),
                'product': data.get('product', ''),
                'version': data.get('version', ''),
                'last_updated': data.get('last_updated', ''),
                'feature_count': _count_features(data),
            })
        except (json.JSONDecodeError, KeyError):
            continue
    return vendors


def _count_features(data: dict) -> int:
    """Count total features across all categories."""
    total = 0
    for cat_data in data.get('categories', {}).values():
        total += len(cat_data.get('features', []))
    return total


def _validate_vendor(data: dict, name: str):
    """Basic validation of vendor JSON structure."""
    required_keys = ['vendor', 'product', 'version', 'categories']
    for key in required_keys:
        if key not in data:
            raise ValueError(f'Vendor {name} missing required key: {key}')
    for cat_name in data['categories']:
        if cat_name not in FEATURE_CATEGORIES:
            raise ValueError(f'Vendor {name} has unknown category: {cat_name}')
        features = data['categories'][cat_name].get('features', [])
        for feat in features:
            if 'name' not in feat or 'rating' not in feat:
                raise ValueError(
                    f'Vendor {name}, category {cat_name}: feature missing name or rating'
                )
            if not (0 <= feat['rating'] <= 5):
                raise ValueError(
                    f'Vendor {name}: rating must be 0-5, got {feat["rating"]} for {feat["name"]}'
                )
