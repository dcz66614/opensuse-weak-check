#!/usr/bin/env python3
"""Regenerate summary.json from raw/ (shared code path with CLI)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from opensuse_weak_check import analyze  # noqa: E402

r = analyze(os.path.join(ROOT, 'raw'))
summary = dict(
    binary_pkgs=r['binary_pkgs'], unique=r['unique'],
    universe=r['universe'], eligible=r['eligible'],
    gate_go=r['gate_go'], pilot=r['pilot_rows'], main=r['main_rows'],
    pilot_counts=r['pilot'], main_counts=r['main'],
    census=r['census'], entries=r['entries'], taxonomy=r['taxonomy'],
    examples=r['examples'], hard_plain=r['hard_plain'],
    hard_plain_examples=r['hard_plain_examples'],
    per_field=r['per_field'],
    taxonomy_declarants=r['taxonomy_declarants'],
    masked_genuine=r['masked_genuine'], cluster=r['cluster'],
    audits=r['audits'],
    genuine_dead_atoms=r['genuine_dead_atoms'],
    genuine_declarants=r['genuine_declarants'],
    conditional_declarants=r['conditional_declarants'],
    conditional_examples=r['conditional_examples'])
with open(os.path.join(ROOT, 'summary.json'), 'w') as fh:
    json.dump(summary, fh, indent=1)
print('pilot genuine', r['pilot']['genuine'], '/', r['pilot']['n'],
      'main genuine', r['main']['genuine'], '/', r['main']['n'],
      'census genuine', r['census']['genuine'], '/', r['census']['n'])
