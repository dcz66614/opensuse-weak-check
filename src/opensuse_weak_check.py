#!/usr/bin/env python3
"""P196 CLI: dead weak-dependency names in frozen openSUSE Tumbleweed
primary metadata. Usage: opensuse_weak_check.py [raw_dir]
Prints headline JSON (pilot/main/census) recomputed from raw/."""
import collections
import hashlib
import json
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from weak_lib import eval_expr, atom_kind, is_plain, conditional_dead_plain  # noqa: E402

NS = {'c': 'http://linux.duke.edu/metadata/common',
      'rpm': 'http://linux.duke.edu/metadata/rpm'}
FIELDS = ['recommends', 'suggests', 'enhances', 'supplements']


def load(raw_dir):
    pkgs = []
    for repo in ['oss', 'nonoss']:
        proc = subprocess.Popen(
            ['zstd', '-dc', os.path.join(raw_dir, f'primary-{repo}.xml.zst')],
            stdout=subprocess.PIPE)
        for _ev, el in ET.iterparse(proc.stdout, events=('end',)):
            if el.tag.endswith('}package'):
                name = el.findtext('c:name', namespaces=NS)
                arch = el.findtext('c:arch', namespaces=NS)
                ver = el.find('c:version', NS)
                evr = (f"{ver.get('epoch') or '0'}:{ver.get('ver')}-"
                       f"{ver.get('rel')}") if ver is not None else ''
                fmt = el.find('c:format', NS)

                def entries(tag, fmt=fmt):
                    node = fmt.find(f'rpm:{tag}', NS) if fmt is not None else None
                    return ([e.get('name') for e in node.findall('rpm:entry', NS)]
                            if node is not None else [])

                if arch not in ('src', 'nosrc'):
                    p = dict(name=name, arch=arch, evr=evr, repo=repo,
                             provides=entries('provides'),
                             requires=entries('requires'))
                    for f in FIELDS:
                        p[f] = entries(f)
                    pkgs.append(p)
                el.clear()
        proc.wait()
        if proc.returncode:
            raise SystemExit(f'zstd failed for {repo}')
    return pkgs


def analyze(raw_dir):
    pkgs = load(raw_dir)
    universe = set()
    for p in pkgs:
        universe.add(p['name'])
        universe.update(p['provides'])
    best = {}
    for p in pkgs:
        k = (p['name'], p['arch'])
        if k not in best or p['evr'] > best[k]['evr']:
            best[k] = p
    elig = [p for p in best.values() if any(p[f] for f in FIELDS)]

    def classify(p):
        de = []
        cond = []
        for f in FIELDS:
            for tok in p[f]:
                sat, dead, live = eval_expr(tok, universe)
                if not sat:
                    de.append(dict(field=f, token=tok, dead_atoms=dead,
                                   live_atoms=live))
                cda = conditional_dead_plain(tok, universe)
                if cda:
                    cond.append(dict(field=f, token=tok, dead_atoms=cda))
        genuine = [e for e in de if any(is_plain(a) for a in e['dead_atoms'])]
        strict = [e for e in genuine
                  if not any(op in e['token'] for op in ('(', ' and ', ' or '))]
        return de, genuine, strict, cond

    def key(p):
        return hashlib.sha256(
            f"P196|{p['name']}|{p['arch']}".encode()).hexdigest()

    ordered = sorted(elig, key=key)

    def wilson(k, n):
        if not n:
            return [0, 0]
        z = 1.96
        ph = k / n
        d = 1 + z * z / n
        c = ph + z * z / (2 * n)
        m = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))
        return [round((c - m) / d, 4), round((c + m) / d, 4)]

    def summarize(sample):
        rows = []
        for p in sample:
            de, g, s, cond = classify(p)
            rows.append(dict(name=p['name'], arch=p['arch'], repo=p['repo'],
                             F=bool(de), genuine=bool(g), strict=bool(s),
                             conditional=bool(cond),
                             dead=de[:10], dead_count=len(de),
                             conditional_dead=cond[:10]))
        out = {lab: sum(r[lab] for r in rows)
               for lab in ('F', 'genuine', 'strict', 'conditional')}
        out['n'] = len(rows)
        out['genuine_wilson'] = wilson(out['genuine'], len(rows))
        out['rows'] = rows
        return out

    pilot = summarize(ordered[:36])
    gate = pilot['genuine'] >= 3
    main = summarize(ordered[36:276]) if gate and len(ordered) >= 276 else None
    census_rows = [classify(p) for p in elig]
    census = dict(F=sum(1 for de, g, s, c in census_rows if de),
                  genuine=sum(1 for de, g, s, c in census_rows if g),
                  strict=sum(1 for de, g, s, c in census_rows if s),
                  conditional=sum(1 for de, g, s, c in census_rows if c),
                  genuine_or_conditional=sum(
                      1 for de, g, s, c in census_rows if g or c),
                  n=len(elig))
    cnt = collections.Counter()
    tax = collections.Counter()
    examples = collections.defaultdict(list)
    for p, (de, g, s, cond) in zip(elig, census_rows):
        for f in FIELDS:
            for tok in p[f]:
                sat, dead, live = eval_expr(tok, universe)
                cnt[(f, 'sat' if sat else 'unsat')] += 1
        for e in de:
            for a in e['dead_atoms']:
                tax[atom_kind(a)] += 1
                if len(examples[atom_kind(a)]) < 12:
                    examples[atom_kind(a)].append(
                        (p['name'], e['field'], e['token'], a))

    genuine_atoms = collections.Counter()
    conditional_examples = []
    for p, (de, g, s, cond) in zip(elig, census_rows):
        for e in g:
            for a in e['dead_atoms']:
                if is_plain(a):
                    genuine_atoms[a] += 1
        for e in cond:
            if len(conditional_examples) < 20:
                conditional_examples.append(
                    (p['name'], e['field'], e['token'], e['dead_atoms']))

    def hard_dead(p):
        return [t for t in p['requires'] if not t.startswith('rpmlib(')
                and not eval_expr(t, universe)[0]]

    def hard_plain(p):
        return [t for t in hard_dead(p)
                if any(is_plain(a) for a in eval_expr(t, universe)[1])]

    return dict(
        binary_pkgs=len(pkgs), unique=len(best), universe=len(universe),
        eligible=len(elig), gate_go=gate,
        pilot={k: v for k, v in pilot.items() if k != 'rows'},
        pilot_rows=pilot['rows'],
        main=({k: v for k, v in main.items() if k != 'rows'} if main else None),
        main_rows=main['rows'] if main else [],
        census=census,
        entries={f"{k[0]}:{k[1]}": v for k, v in sorted(cnt.items())},
        taxonomy=dict(tax),
        examples={k: v for k, v in examples.items()},
        genuine_dead_atoms=dict(genuine_atoms.most_common()),
        genuine_declarants=[
            dict(name=p['name'], arch=p['arch'],
                 atoms=sorted({a for e in g for a in e['dead_atoms']
                               if is_plain(a)}))
            for p, (de, g, s, cond) in zip(elig, census_rows) if g],
        conditional_declarants=[
            dict(name=p['name'], arch=p['arch'],
                 atoms=sorted({a for e in cond for a in e['dead_atoms']}))
            for p, (de, g, s, cond) in zip(elig, census_rows) if cond],
        conditional_examples=conditional_examples,
        hard_plain=dict(
            pilot=sum(1 for p in ordered[:36] if hard_plain(p)),
            main=sum(1 for p in ordered[36:276] if hard_plain(p)),
            census=sum(1 for p in elig if hard_plain(p))),
    )


def main(argv):
    raw_dir = argv[1] if len(argv) > 1 else 'raw'
    r = analyze(raw_dir)
    headline = {k: r[k] for k in
                ('binary_pkgs', 'universe', 'eligible', 'gate_go',
                 'pilot', 'main', 'census', 'taxonomy', 'hard_plain')}
    print(json.dumps(headline, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
