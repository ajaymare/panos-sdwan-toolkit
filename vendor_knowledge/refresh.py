"""Auto-refresh logic for vendor knowledge base files.

Fetches vendor documentation pages, extracts feature release notes,
and tracks refresh metadata. Similar to sizing/rag/refresh.py but
tailored for vendor comparison JSON files.
"""

import json
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)

KNOWLEDGE_DIR = os.path.join(os.path.dirname(__file__))
METADATA_FILE = os.path.join(KNOWLEDGE_DIR, '.refresh_metadata.json')

# Documentation URLs for each vendor knowledge file.
# Keys must match the JSON filename (without .json extension).
VENDOR_DOC_URLS = {
    'panos_sdwan': {
        'vendor': 'Palo Alto Networks',
        'urls': [
            {
                'label': 'PAN-OS SD-WAN Admin Guide',
                'url': 'https://docs.paloaltonetworks.com/sd-wan',
            },
            {
                'label': 'PAN-OS Release Notes',
                'url': 'https://docs.paloaltonetworks.com/pan-os/11-2/pan-os-release-notes',
            },
            {
                'label': 'SD-WAN Plugin Release Notes',
                'url': 'https://docs.paloaltonetworks.com/plugins/sd-wan',
            },
        ],
    },
    'prisma_sdwan': {
        'vendor': 'Palo Alto Networks',
        'urls': [
            {
                'label': 'Prisma SD-WAN Admin Guide',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/get-started-with-prisma-sd-wan',
            },
            {
                'label': 'Prisma SD-WAN Key Elements',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/key-elements-of-a-prisma-sd-wan-deployment',
            },
            {
                'label': 'Prisma SD-WAN Network Policy',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/policy/network-policy',
            },
            {
                'label': 'Prisma SD-WAN QoS Policy',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/policy/qos-policy',
            },
            {
                'label': 'Prisma SD-WAN Dynamic Path Selection',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/dynamic-path-selection',
            },
            {
                'label': 'Prisma SD-WAN High Availability',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/administration/high-availability',
            },
            {
                'label': 'Prisma SD-WAN Release Notes',
                'url': 'https://docs.paloaltonetworks.com/prisma-sd-wan/release-notes',
            },
        ],
    },
    'fortinet_sdwan': {
        'vendor': 'Fortinet',
        'urls': [
            {
                'label': 'FortiOS SD-WAN Admin Guide',
                'url': 'https://docs.fortinet.com/document/fortigate/8.0.0/administration-guide/431448/sd-wan-overview',
            },
            {
                'label': 'FortiOS Release Notes',
                'url': 'https://docs.fortinet.com/product/fortigate/8.0',
            },
        ],
    },
}

FETCH_TIMEOUT = 30
USER_AGENT = 'Mozilla/5.0 (compatible; SD-WAN-Toolkit/1.0)'


def _load_metadata():
    """Load refresh metadata from disk."""
    try:
        if os.path.exists(METADATA_FILE):
            with open(METADATA_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        logger.warning("Failed to load vendor refresh metadata: %s", e)
    return {}


def _save_metadata(meta):
    """Save refresh metadata to disk."""
    try:
        with open(METADATA_FILE, 'w') as f:
            json.dump(meta, f, indent=2)
    except Exception as e:
        logger.warning("Failed to save vendor refresh metadata: %s", e)


def _fetch_doc_page(url):
    """Fetch a documentation page and return the text content.
    Returns (content, content_type) or (None, None) on failure."""
    try:
        import requests
        resp = requests.get(url, timeout=FETCH_TIMEOUT, headers={
            'User-Agent': USER_AGENT,
        })
        resp.raise_for_status()
        content_type = resp.headers.get('Content-Type', '')
        if 'text/html' in content_type:
            return resp.text, 'html'
        return resp.text, 'text'
    except Exception as e:
        logger.warning("Failed to fetch vendor doc %s: %s", url, e)
        return None, None


def refresh_vendor_docs():
    """Fetch all vendor documentation pages and store locally.
    Returns summary dict with per-vendor results."""
    docs_dir = os.path.join(KNOWLEDGE_DIR, '.docs_cache')
    os.makedirs(docs_dir, exist_ok=True)

    results = {}
    total_fetched = 0

    for vendor_id, vendor_info in VENDOR_DOC_URLS.items():
        vendor_results = []
        for doc in vendor_info['urls']:
            content, ctype = _fetch_doc_page(doc['url'])
            if content:
                # Save to cache
                safe_label = doc['label'].replace(' ', '_').replace('/', '_')
                cache_file = os.path.join(docs_dir, f'{vendor_id}_{safe_label}.{ctype}')
                with open(cache_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                vendor_results.append({
                    'label': doc['label'],
                    'url': doc['url'],
                    'status': 'fetched',
                    'size': len(content),
                    'cached_file': os.path.basename(cache_file),
                })
                total_fetched += 1
            else:
                vendor_results.append({
                    'label': doc['label'],
                    'url': doc['url'],
                    'status': 'failed',
                })
        results[vendor_id] = {
            'vendor': vendor_info['vendor'],
            'docs': vendor_results,
        }

    # Update metadata
    meta = _load_metadata()
    meta['last_refresh'] = datetime.utcnow().isoformat()
    meta['total_docs_fetched'] = total_fetched
    meta['refresh_count'] = meta.get('refresh_count', 0) + 1
    _save_metadata(meta)

    logger.info("Vendor docs refresh complete: %d docs fetched", total_fetched)
    return {
        'status': 'complete',
        'total_fetched': total_fetched,
        'total_sources': sum(len(v['urls']) for v in VENDOR_DOC_URLS.values()),
        'timestamp': meta['last_refresh'],
        'vendors': results,
    }


def get_vendor_doc_status():
    """Return current vendor knowledge status."""
    meta = _load_metadata()
    docs_dir = os.path.join(KNOWLEDGE_DIR, '.docs_cache')

    # Count cached files
    cached_files = []
    if os.path.exists(docs_dir):
        cached_files = [f for f in os.listdir(docs_dir)
                        if f.endswith(('.html', '.text'))]

    # Count vendor JSON files and features
    from vendor_knowledge.schema import list_vendors
    vendors = list_vendors()

    return {
        'vendors': vendors,
        'total_vendors': len(vendors),
        'total_sources': sum(len(v['urls']) for v in VENDOR_DOC_URLS.values()),
        'cached_docs': len(cached_files),
        'last_refresh': meta.get('last_refresh'),
        'refresh_count': meta.get('refresh_count', 0),
    }
