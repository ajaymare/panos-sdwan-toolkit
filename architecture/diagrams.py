"""Matplotlib diagrams for the architecture document (no external services)."""

import os
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

ORANGE = '#fa582d'
DARK = '#0c1824'
BLUE = '#006dcc'
GREEN = '#2e9e6b'
LIGHT = '#eef1f5'
MID = '#8896a5'
WHITE = '#ffffff'


def _canvas(w, h):
    fig, ax = plt.subplots(figsize=(w / 10.0, h / 10.0))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis('off')
    return fig, ax


def _save(fig, path):
    fig.savefig(path, dpi=170, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    return path


def _wrap(text, width):
    return '\n'.join(textwrap.fill(p, width) for p in str(text).split('\n'))


def _box(ax, cx, cy, w, h, text, fc=WHITE, ec=DARK, color=DARK, fs=8, bold=False, lw=1.4, wrap=None):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                                boxstyle='round,pad=0.4,rounding_size=1.2',
                                fc=fc, ec=ec, lw=lw, zorder=3))
    ax.text(cx, cy, _wrap(text, wrap) if wrap else text, ha='center', va='center',
            fontsize=fs, color=color, fontweight='bold' if bold else 'normal', zorder=4)


def _group(ax, x, y, w, h, title, ec=MID):
    ax.add_patch(Rectangle((x, y), w, h, fc=LIGHT, ec=ec, lw=1.0, ls='--', zorder=1))
    ax.text(x + 1.2, y + h - 1.6, title, fontsize=8, color=MID, fontweight='bold',
            va='top', zorder=2)


def _arrow(ax, p1, p2, color=ORANGE, lw=2.2, ls='-', label=None, rad=0.0, fs=7, both=False):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle='<|-|>' if both else '-|>',
                                 mutation_scale=11, color=color, lw=lw, ls=ls,
                                 connectionstyle=f'arc3,rad={rad}', zorder=2))
    if label:
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 1.4, label, fontsize=fs,
                color=color, ha='center', va='bottom', zorder=5,
                bbox=dict(fc='white', ec='none', pad=0.6))


# ---------------------------------------------------------------------------

def architecture_overview(path, a):
    """Figure 1: management plane, hubs, transports, branches, SaaS."""
    fig, ax = _canvas(100, 66)
    mgmt = 'Strata Cloud Manager' if a['mgmt'] == 'scm' else (
        'Panorama (HA pair)' if a['panorama_ha'] else 'Panorama')
    _box(ax, 50, 59, 30, 7, f'Management plane\n{mgmt}', fc=DARK, color=WHITE, fs=8.5, bold=True)

    _group(ax, 2, 6, 31, 40, 'Data center / hub region')
    hubs = max(1, a['hubs_per_region'])
    _box(ax, 17, 36, 22, 6, 'Hub NGFW 1\n(primary)', ec=ORANGE, fc='#fff3ef')
    if hubs > 1:
        _box(ax, 17, 27, 22, 6, f'Hub NGFW 2\n(secondary)' + (f'  (+{hubs - 2} more)' if hubs > 2 else ''),
             ec=ORANGE, fc='#fff3ef')
    _box(ax, 17, 17, 22, 5, 'DC core / WAN edge', fs=7.5)
    _box(ax, 17, 10, 22, 4.5, 'Data center apps', fs=7.5)

    _group(ax, 67, 6, 31, 40, f'Branch sites ({a["num_branches"]:,})')
    _box(ax, 82, 33, 22, 6, 'Branch NGFW', ec=BLUE, fc='#eaf3fc')
    _box(ax, 82, 22, 22, 5, 'Branch LAN', fs=7.5)

    links = a['link_labels'][:3] or ['ISP-1', 'ISP-2']
    ys = [36, 26, 16][:len(links)]
    for y, lab in zip(ys, links):
        _box(ax, 50, y, 16, 5.5, lab, fc=LIGHT, fs=7.5)
        _arrow(ax, (67, 33 + (y - 26) * 0.2), (58, y), color=ORANGE)
        _arrow(ax, (42, y), (28.5, 36 if y >= 26 else 30), color=ORANGE)
    ax.text(50, 43, 'Transports', ha='center', fontsize=8, color=MID, fontweight='bold')

    saas = a['saas_label'] or 'Internet / SaaS'
    _box(ax, 82, 59, 22, 7, saas, fc=WHITE, ec=BLUE, fs=8)
    _arrow(ax, (86, 38), (84, 55), color=BLUE, lw=1.8, label='DIA')

    for tx, ty in ((28.5, 36), (82, 36.5)):
        _arrow(ax, (50 + (tx - 50) * 0.3, 55.5), (tx, ty + 3.2), color=MID, lw=1.2, ls='--')
    _arrow(ax, (17, 30.5 if hubs > 1 else 33), (17, 20), color=DARK, lw=1.2, both=True)
    _arrow(ax, (17, 14.5), (17, 12.2), color=DARK, lw=1.2, both=True)

    ax.text(2, 1, 'Thick orange: SD-WAN overlay tunnels   |   Blue: direct internet access   |   '
                  'Dashed grey: management', fontsize=7, color=MID)
    return _save(fig, path)


def topology_diagram(path, a):
    """Figure 2/3: hub-and-spoke (single/multi region) or full mesh."""
    regions = max(1, min(a['regions'], 3))
    if a['topology_type'] == 'full-mesh':
        import math
        fig, ax = _canvas(100, 70)
        n = 6
        pts = []
        for i in range(n):
            ang = 2 * math.pi * i / n + math.pi / 2
            pts.append((50 + 28 * math.cos(ang), 36 + 24 * math.sin(ang)))
        for i in range(n):
            for j in range(i + 1, n):
                ax.plot([pts[i][0], pts[j][0]], [pts[i][1], pts[j][1]], color=ORANGE, lw=1.2, zorder=1)
        for i, (x, y) in enumerate(pts):
            lab = f'Branch {i + 1}' if i < n - 1 else f'Branch ..N\n({a["num_branches"]:,} total)'
            _box(ax, x, y, 15, 6, lab, ec=BLUE, fc='#eaf3fc', fs=7.5)
        if a['hubs_per_region'] >= 1:
            _box(ax, 50, 36, 14, 6, 'Hub(s)\n(optional)', ec=ORANGE, fc='#fff3ef', fs=7.5)
        ax.text(2, 2, 'Full mesh: branches (with or without hubs) build direct IPsec tunnels. '
                      'Max 64 branches per full-mesh cluster.', fontsize=7, color=MID)
        return _save(fig, path)

    h = 4 + regions * 30
    fig, ax = _canvas(100, h)
    tops = []
    for r in range(regions):
        top = h - 2 - r * 30
        tops.append(top)
        _group(ax, 2, top - 27, 96, 27, f'Region {r + 1} — VPN cluster {r + 1}')
        hubs = max(1, min(a['hubs_per_region'], 3))
        hx = [26, 48, 70][:hubs]
        for i, x in enumerate(hx):
            _box(ax, x, top - 9, 18, 6, f'Hub {r + 1}{chr(65 + i)}\n' + ('primary' if i == 0 else 'secondary'),
                 ec=ORANGE, fc='#fff3ef', fs=7.5)
        per_region = max(1, a['num_branches'] // regions)
        for lab, x in (('Branch 1', 22), ('Branch 2', 48), ('Branch ..N', 74)):
            txt = lab if lab != 'Branch ..N' else f'Branch ..N\n({per_region:,} in region)'
            _box(ax, x, top - 22, 18, 6.5, txt, ec=BLUE, fc='#eaf3fc', fs=7.5)
            for i, hxp in enumerate(hx):
                _arrow(ax, (x, top - 18.7), (hxp, top - 12.2),
                       color=ORANGE if i == 0 else MID, lw=2.0 if i == 0 else 1.1,
                       ls='-' if i == 0 else '--')
    for r in range(regions - 1):
        _arrow(ax, (93, tops[r] - 9), (93, tops[r + 1] - 9), color=BLUE, lw=2, both=True)
        ax.text(91.5, (tops[r] + tops[r + 1]) / 2 - 9, 'Inter-cluster\nhub mesh', fontsize=6.5,
                color=BLUE, ha='right', va='center', zorder=5, bbox=dict(fc='white', ec='none', pad=0.6))
    return _save(fig, path)


def config_model(path):
    """Figure 4a: SD-WAN configuration elements."""
    fig, ax = _canvas(100, 46)
    _box(ax, 10, 38, 17, 8, 'Link tag\ne.g. Low Cost,\nMPLS, Backup', fs=7)
    _box(ax, 33, 38, 22, 8, 'SD-WAN interface profile\n1 tag + link type +\nmax up/down + monitor mode', fs=6.8)
    _box(ax, 58, 38, 20, 7, 'Physical interface (L3)\nSD-WAN enabled', fs=7)
    _box(ax, 84, 38, 22, 8, 'SD-WAN interface\n(VPN or DIA)\ngroups same-type links', fs=7)
    _arrow(ax, (18.8, 38), (21.4, 38), color=DARK, lw=1.4)
    _arrow(ax, (44.6, 38), (47.5, 38), color=DARK, lw=1.4)
    _arrow(ax, (68.5, 38), (72.5, 38), color=DARK, lw=1.4)
    _box(ax, 48, 21, 24, 8, 'Path quality profile\nlatency · jitter · loss\n+ sensitivity', fs=7)
    _box(ax, 48, 7, 24, 7, 'Traffic distribution profile\nlink tags + method', fs=7)
    _box(ax, 84, 14, 22, 9, 'SD-WAN policy rule\napp / service / zone / user\n(+ SaaS & error-correction)',
         ec=ORANGE, fc='#fff3ef', fs=6.8)
    _arrow(ax, (60.5, 21), (72.8, 15.5), color=DARK, lw=1.4)
    _arrow(ax, (60.5, 7), (72.8, 12.5), color=DARK, lw=1.4)
    _arrow(ax, (84, 18.8), (84, 33.2), color=ORANGE, lw=1.8)
    return _save(fig, path)


def branch_vif_layout(path, a):
    """Figure 4: branch interface / VIF layout."""
    fig, ax = _canvas(100, 56)
    _group(ax, 2, 4, 72, 48, 'Branch NGFW')
    _box(ax, 14, 28, 16, 6, 'LAN zone', fs=7.5)
    _box(ax, 36, 28, 16, 6, 'SD-WAN\npolicy', fs=7.5, ec=ORANGE, fc='#fff3ef')
    _box(ax, 58, 40, 15, 6, 'Hub VIF\n(VPN)', fs=7.5, ec=ORANGE)
    _box(ax, 58, 16, 15, 6, 'DIA VIF', fs=7.5, ec=BLUE)
    l1 = a['link_labels'][0] if a['link_labels'] else 'ISP-1'
    l2 = a['link_labels'][1] if len(a['link_labels']) > 1 else 'ISP-2'
    _box(ax, 92, 40, 12, 6, f'eth1/1\n{l1}', fs=7)
    _box(ax, 92, 16, 12, 6, f'eth1/2\n{l2}', fs=7)
    _arrow(ax, (22.5, 28), (27.5, 28), color=DARK, lw=1.3)
    _arrow(ax, (44.5, 29.5), (50, 39), color=DARK, lw=1.3)
    _arrow(ax, (44.5, 26.5), (50, 17), color=DARK, lw=1.3)
    _arrow(ax, (66, 41), (85, 41), color=ORANGE, lw=1.8)
    _arrow(ax, (66, 39), (85, 18), color=ORANGE, lw=1.4, ls='--')
    _arrow(ax, (66, 17), (85, 15), color=BLUE, lw=1.8)
    _arrow(ax, (66, 19), (85, 38.5), color=BLUE, lw=1.4, ls='--')
    ax.text(2, 0.5, 'Each VIF member carries an interface profile (bandwidth, link type, probe settings).',
            fontsize=7, color=MID)
    return _save(fig, path)


def packet_pipeline(path):
    """Figure 5: order of evaluation."""
    fig, ax = _canvas(100, 22)
    steps = ['Packet in\n(LAN zone)', 'Security policy\nApp-ID permit/deny', 'NAT',
             'SD-WAN policy\napp/zone/user/URL', 'VIF\nselection', 'Path selection\nTDP + PQP',
             'Session created\nVR_ID, egress, tunnel', 'Egress\nIPsec / DIA']
    n = len(steps)
    xs = [7 + i * (86 / (n - 1)) for i in range(n)]
    for i, (x, s) in enumerate(zip(xs, steps)):
        hl = i in (3, 5)
        _box(ax, x, 11, 10.2, 11, s, fs=6, ec=ORANGE if hl else DARK, fc='#fff3ef' if hl else WHITE, wrap=14)
        if i < n - 1:
            _arrow(ax, (x + 5.3, 11), (xs[i + 1] - 5.3, 11), color=DARK, lw=1.2)
    return _save(fig, path)


def sequence(path, participants, messages, title=None):
    """Generic sequence diagram.

    participants: [(key, label)]; messages: ('msg', from, to, text[, 'dashed']) or
    ('note', from, to, text).
    """
    n = len(participants)
    width = 100
    step = 11.5
    h = 14 + step * len(messages) * 0.62
    fig, ax = _canvas(width, h)
    xs = {k: 12 + i * (76 / max(n - 1, 1)) for i, (k, _) in enumerate(participants)}
    top = h - 3
    for k, label in participants:
        _box(ax, xs[k], top - 3, 15, 6, label, fs=7.5, fc=DARK, color=WHITE, bold=True, wrap=16)
        ax.plot([xs[k], xs[k]], [top - 7, 2], color=MID, lw=0.9, ls=':', zorder=1)
    y = top - 12
    dy = step * 0.62
    for m in messages:
        kind = m[0]
        if kind == 'note':
            _, a_, b_, text = m
            x1, x2 = xs[a_], xs[b_]
            ax.add_patch(FancyBboxPatch((min(x1, x2) - 5, y - 2.4), abs(x2 - x1) + 10, 4.8,
                                        boxstyle='round,pad=0.2', fc='#fff8e1', ec='#e0c060', lw=0.8, zorder=3))
            ax.text((x1 + x2) / 2, y, _wrap(text, int(abs(x2 - x1) * 0.85 + 14)), ha='center', va='center', fontsize=6.6, zorder=4)
        else:
            _, a_, b_, text = m[:4]
            dashed = len(m) > 4 and m[4] == 'dashed'
            if a_ == b_:
                ax.text(xs[a_] + 2, y, _wrap(text, 40), fontsize=6.6, va='center', zorder=5,
                        bbox=dict(fc='#eaf3fc', ec=BLUE, pad=2, lw=0.6))
            else:
                _arrow(ax, (xs[a_], y), (xs[b_], y), color=ORANGE if not dashed else MID,
                       lw=1.5, ls='--' if dashed else '-')
                ax.text((xs[a_] + xs[b_]) / 2, y + 0.9, _wrap(text, 48), fontsize=6.6,
                        ha='center', va='bottom', zorder=5)
        y -= dy
    return _save(fig, path)
