#!/usr/bin/env python3
"""Fail-closed verification: recompute from raw/, compare summary.json
and every frozen headline number. Exit 1 on any mismatch."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from opensuse_weak_check import analyze  # noqa: E402

checks = []


def ck(name, cond):
    checks.append((name, bool(cond)))
    print(('PASS' if cond else 'FAIL'), name)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


ck('raw oss sha256', sha256(os.path.join(ROOT, 'raw/primary-oss.xml.zst'))
   == '8140b521640c1b4667c878b3920b4f30644aaf9e0ae9b799a728c1490a7d05d5')
ck('raw nonoss sha256', sha256(os.path.join(ROOT, 'raw/primary-nonoss.xml.zst'))
   == 'c097c52ad34e7765812b663fbae55db4508fff7b6e9dc6e1e9b9c415f1caaabb')

r = analyze(os.path.join(ROOT, 'raw'))
ck('binary 53074', r['binary_pkgs'] == 53074)
ck('universe 599458', r['universe'] == 599458)
ck('eligible 15746', r['eligible'] == 15746)
ck('gate GO', r['gate_go'] is True)
ck('pilot F 7/36', (r['pilot']['F'], r['pilot']['n']) == (7, 36))
ck('pilot genuine 4/36', r['pilot']['genuine'] == 4)
ck('pilot strict 4/36', r['pilot']['strict'] == 4)
ck('pilot wilson', r['pilot']['genuine_wilson'] == [0.0441, 0.2532])
ck('main F 11/240', (r['main']['F'], r['main']['n']) == (11, 240))
ck('main genuine 7/240', r['main']['genuine'] == 7)
ck('main strict 7/240', r['main']['strict'] == 7)
ck('main wilson', r['main']['genuine_wilson'] == [0.0142, 0.059])
ck('census F 1180', r['census']['F'] == 1180)
ck('census genuine 741', r['census']['genuine'] == 741)
ck('census strict 692', r['census']['strict'] == 692)
ck('census n 15746', r['census']['n'] == 15746)
ck('taxonomy plain 1514', r['taxonomy'].get('plain-name') == 1514)
ck('taxonomy namespace 8345', r['taxonomy'].get('namespace') == 8345)
ck('taxonomy file 43', r['taxonomy'].get('file-path') == 43)
ck('taxonomy paren 79', r['taxonomy'].get('paren-capability') == 79)
ck('entries recommends unsat 1033',
   r['entries'].get('recommends:unsat') == 1033)
ck('entries suggests unsat 542', r['entries'].get('suggests:unsat') == 542)
ck('entries enhances unsat 253', r['entries'].get('enhances:unsat') == 253)
ck('entries supplements unsat 8136',
   r['entries'].get('supplements:unsat') == 8136)
ck('hard plain pilot 0', r['hard_plain']['pilot'] == 0)
ck('hard plain main 0', r['hard_plain']['main'] == 0)
ck('hard plain census 15', r['hard_plain']['census'] == 15)
ck('pilot/main disjoint',
   not ({(x['name'], x['arch']) for x in r['pilot_rows']}
        & {(x['name'], x['arch']) for x in r['main_rows']}))
ck('genuine<=F pilot', r['pilot']['genuine'] <= r['pilot']['F'])
ck('strict<=genuine census', r['census']['strict'] <= r['census']['genuine'])

with open(os.path.join(ROOT, 'summary.json')) as fh:
    s = json.load(fh)
ck('summary eligible', s['eligible'] == r['eligible'])
ck('summary census', s['census'] == r['census'])
ck('summary taxonomy', s['taxonomy'] == r['taxonomy'])
ck('summary entries', s['entries'] == r['entries'])
ck('summary pilot rows', s['pilot'] == r['pilot_rows'])
ck('summary main rows', s['main'] == r['main_rows'])

for doc in ('RESULTS.md', 'BRIEF.md', 'README.md', 'paper.tex'):
    text = open(os.path.join(ROOT, doc)).read()
    ck(f'{doc} genuine census', '741' in text and '15,746' in text)
    ck(f'{doc} pilot 4/36', '4/36' in text)
    ck(f'{doc} main 7/240', '7/240' in text)

failed = [n for n, ok in checks if not ok]
print(f"verify {len(checks) - len(failed)}/{len(checks)}")
raise SystemExit(1 if failed else 0)
