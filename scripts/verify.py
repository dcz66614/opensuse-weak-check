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
ck('pilot wilson', r['pilot']['genuine_wilson_95'] == [0.0441, 0.2532])
ck('main F 11/240', (r['main']['F'], r['main']['n']) == (11, 240))
ck('main genuine 7/240', r['main']['genuine'] == 7)
ck('main strict 7/240', r['main']['strict'] == 7)
ck('main wilson', r['main']['genuine_wilson_95'] == [0.0142, 0.059])
ck('census F 1173', r['census']['F'] == 1173)
ck('census genuine 733', r['census']['genuine'] == 733)
ck('census strict 691', r['census']['strict'] == 691)
ck('census n 15746', r['census']['n'] == 15746)
ck('census conditional 4', r['census']['conditional'] == 4)
ck('census genuine-or-conditional 737',
   r['census']['genuine_or_conditional'] == 737)
ck('pilot conditional 0', r['pilot']['conditional'] == 0)
ck('main conditional 0', r['main']['conditional'] == 0)
ck('genuine atoms distinct 1202', len(r['genuine_dead_atoms']) == 1202)
ck('genuine atoms total 1499',
   sum(r['genuine_dead_atoms'].values()) == 1499)
ck('no 64bit plain atom', '64bit' not in r['genuine_dead_atoms'])
ck('no comparator atoms',
   not ({'=', '>=', '<', 'unless', 'if'} & set(r['genuine_dead_atoms'])))
ck('taxonomy plain 1499', r['taxonomy'].get('plain-name') == 1499)
ck('taxonomy modalias 8015', r['taxonomy'].get('modalias') == 8015)
ck('taxonomy packageand 263', r['taxonomy'].get('packageand') == 263)
ck('taxonomy namespace 139', r['taxonomy'].get('namespace') == 139)
ck('taxonomy file 43', r['taxonomy'].get('file-path') == 43)
ck('taxonomy no paren-capability kind',
   'paren-capability' not in r['taxonomy'])
ck('no -32bit plain atom', '-32bit' not in r['genuine_dead_atoms'])
ck('taxonomy declarants modalias 121',
   r['taxonomy_declarants'].get('modalias') == 121)
ck('taxonomy declarants packageand 240',
   r['taxonomy_declarants'].get('packageand') == 240)
ck('taxonomy declarants namespace 102',
   r['taxonomy_declarants'].get('namespace') == 102)
ck('taxonomy soname 1', r['taxonomy'].get('soname') == 1)
ck('entries recommends unsat 1024',
   r['entries'].get('recommends:unsat') == 1024)
ck('entries suggests unsat 543', r['entries'].get('suggests:unsat') == 543)
ck('entries enhances unsat 253', r['entries'].get('enhances:unsat') == 253)
ck('entries supplements unsat 8136',
   r['entries'].get('supplements:unsat') == 8136)
ck('hard plain pilot 0', r['hard_plain']['pilot'] == 0)
ck('hard plain main 0', r['hard_plain']['main'] == 0)
ck('hard plain census 2', r['hard_plain']['census'] == 2)
ck('hard examples sentinel x2',
   [e['name'] for e in r['hard_plain_examples']]
   == ['gettext-tools-mini', 'systemd-mini']
   and all(e['token'] == 'this-is-only-for-build-envs'
           for e in r['hard_plain_examples']))
ck('per-field recommends genuine 408/3144',
   (r['per_field']['recommends']['genuine_declarants'],
    r['per_field']['recommends']['declarants']) == (408, 3144))
ck('per-field suggests genuine 291/6204',
   (r['per_field']['suggests']['genuine_declarants'],
    r['per_field']['suggests']['declarants']) == (291, 6204))
ck('per-field enhances genuine 3/468',
   (r['per_field']['enhances']['genuine_declarants'],
    r['per_field']['enhances']['declarants']) == (3, 468))
ck('per-field supplements genuine 54/6565',
   (r['per_field']['supplements']['genuine_declarants'],
    r['per_field']['supplements']['declarants']) == (54, 6565))
ck('per-field genuine entries',
   [r['per_field'][f]['genuine_entries'] for f in
    ('recommends', 'suggests', 'enhances', 'supplements')]
   == [899, 536, 3, 60])
ck('masked genuine 2/1498, 1 declarant',
   (r['masked_genuine']['no_single_pivotal_entries'],
    r['masked_genuine']['genuine_entries'],
    r['masked_genuine']['declarants_only_no_single_pivotal'])
   == (2, 1498, 1))
# r6: pantheon joint-plain vs suse-prime non-plain-masked; suse-prime
# also directly Recommends nvidia_driver, so no 732 sensitivity.
ck('masked split joint/nonplain 1/1, only-nonplain 0',
   (r['masked_genuine']['joint_plain_entries'],
    r['masked_genuine']['nonplain_masked_entries'],
    r['masked_genuine']['declarants_only_nonplain_masked'])
   == (1, 1, 0)
   and [e[0] for e in r['masked_genuine']['examples']]
   == ['pantheon-sideload', 'suse-prime'])
ck('cluster shared atoms 126', r['cluster']['atoms_shared_by_2plus_declarants'] == 126)
ck('cluster all-shared declarants 238',
   r['cluster']['declarants_whose_atoms_all_shared'] == 238)
ck('cluster top texlive 87',
   r['cluster']['top_shared_atoms'][0]
   == ['texlive-collection-genericrecommended', 87])
ck('pilot genuine atoms distinct 5', r['pilot']['genuine_atoms_distinct'] == 5)
ck('main genuine atoms distinct 6', r['main']['genuine_atoms_distinct'] == 6)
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

ck('summary genuine atoms', s['genuine_dead_atoms'] == r['genuine_dead_atoms'])
ck('summary pilot counts', s['pilot_counts'] == r['pilot'])
ck('summary main counts', s['main_counts'] == r['main'])
ck('summary hard plain', s['hard_plain'] == r['hard_plain'])
ck('summary per_field', s['per_field'] == r['per_field'])
ck('summary taxonomy_declarants',
   s['taxonomy_declarants'] == r['taxonomy_declarants'])
ck('summary masked_genuine', s['masked_genuine'] == r['masked_genuine'])
ck('summary cluster', s['cluster'] == r['cluster'])
ck('summary audits', s['audits'] == r['audits'])
ck('audit weakremover droplist', r['audits']['weakremover_droplist'] == dict(
    droplist_names=67043, kinit_on_droplist=True, distinct_atoms=248,
    occurrences=285, declarants_any=144, declarants_only=99,
    confirmed_rot_only_droplist_declarants=99))
ck('audit patterns', r['audits']['patterns'] == dict(
    eligible=149, genuine_declarants=70, genuine_atoms=507,
    non_patterns_genuine=663, non_patterns_eligible=15597))
ck('audit cupy', r['audits']['cupy'] == dict(
    distinct_atoms=2, occurrences=8, declarants_any=8,
    declarants_only=6))
ck('audit sphinx', r['audits']['sphinx'] == dict(
    distinct_atoms=24, occurrences=78, declarants_any=46,
    declarants_only=24))
ck('audit 32bit', r['audits']['bit32'] == dict(
    distinct_atoms=246, occurrences=259, declarants_any=26,
    declarants_only=24))
ck('audit packageand framing', r['audits']['packageand'] == dict(
    entries=263, declarants=240, all_live_component_entries=212,
    dead_component_entries=51, dead_component_declarants=51,
    dead_components_distinct=29, malformed_entries=0))
ck('audit python flavor split', r['audits']['python_flavor'] == dict(
    distinct_atoms=380, occurrences=492, declarants_any=262,
    declarants_only=254, genuine_declarants_flavor_deduped=603,
    eligible_flavor_deduped=15074,
    genuine_declarants=733))
ck('summary genuine_declarants 733',
   s['genuine_declarants'] == r['genuine_declarants']
   and len(s['genuine_declarants']) == 733)
ck('summary conditional_declarants 4',
   s['conditional_declarants'] == r['conditional_declarants']
   and len(s['conditional_declarants']) == 4)
ck('summary hard examples',
   s['hard_plain_examples'] == r['hard_plain_examples'])

with open(os.path.join(ROOT, 'EXTERNAL_AUDIT.json')) as fh:
    ea = json.load(fh)
ck('audit genuine declarants 733', ea['genuine_declarants'] == 733)
ck('audit atoms distinct 1202', ea['genuine_dead_atoms_distinct'] == 1202)
ck('audit atoms in packman 16', ea['genuine_dead_atoms_in_packman'] == 16)
ck('audit any-atom declarants 22',
   ea['declarants_with_any_atom_in_packman'] == 22)
ck('audit fully explained 14',
   ea['declarants_fully_explained_by_packman'] == 14)
ck('audit sensitivity 719',
   ea['genuine_excluding_packman_fully_explained'] == 719)
ck('audit atoms subset of genuine',
   set(ea['genuine_dead_atoms_in_packman_list'])
   <= set(r['genuine_dead_atoms']))
ck('audit conditional atoms 5', len(ea['conditional_atoms']) == 5)
ck('audit conditional in packman 0',
   ea['conditional_atoms_in_packman'] == [])
ck('audit conditional atoms match summary examples',
   sorted(ea['conditional_atoms']) == sorted(
       {a for e in s['conditional_examples'] for a in e[3]}))
ck('audit fully explained examples count',
   len(ea['fully_explained_examples'])
   == ea['declarants_fully_explained_by_packman'])
ck('audit packman list count',
   len(ea['genuine_dead_atoms_in_packman_list'])
   == ea['genuine_dead_atoms_in_packman'])
ck('audit sensitivity arithmetic',
   ea['genuine_declarants']
   - ea['declarants_fully_explained_by_packman']
   == ea['genuine_excluding_packman_fully_explained'])

REQUIRED = ('733', '15,746', '4/36', '7/240', '691', '1,173', '719')
STALE = ('741', '1,180', '1,514', '8,345', '8,341', 'namespace 8,341',
         'analyze.py',
         'test_controls.py', 'Establishment next', 'controls.out',
         'analyze.out', '81 tests', 'Tests 81', 'r1-r26', 'r1--r26', 'no 16-candidate cap')
for doc in ('RESULTS.md', 'BRIEF.md', 'README.md', 'paper.tex',
            'TAXONOMY_AUDIT.md'):
    text = open(os.path.join(ROOT, doc)).read()
    for needle in REQUIRED:
        ck(f'{doc} contains {needle}', needle in text)
    for stale in STALE:
        # RESULTS.md legitimately records the r1 census change 741->733
        if doc in ('RESULTS.md', 'paper.tex') and stale == '741':
            continue
        ck(f'{doc} no stale {stale}', stale not in text)

for doc, needles in {
        'RESULTS.md': ('408/3,144', '291/6,204', '3/468', '54/6,565',
                       '8,015', 'this-is-only-for-build-envs', 'kinit',
                       'Wilson', 'cluster', '4 Suggests', '4 Recommends',
                       'pantheon-sideload', 'suse-prime',
                       'directly Recommends nvidia_driver',
                       'solver-native reachable for conditional rot',
                       'Tests 88/88','semantic root witness','r1-r34', '212/263', '262/733',
                       '603/15,074', 'python3%{_pyalt}',
                       'deduped 603', 'upper bound on unintentional',
                       'not claimed invariant'),
        'paper.tex': ('408/3,144', '54/6,565', '8,015',
                      'this-is-only-for-build-envs', 'kinit', 'cluster',
                      '4 Suggests and 4 Recommends', 'pantheon-sideload',
                      'semantic root witness', 'role-changing',
                      '88 tests', 'r1--r34', '212 have every component',
                      '262/733', 'deduped'),
        'BRIEF.md': ('4 Suggests', '4 Recommends',
                     'all 4\nname-reachable', 'exactly 3 version-reachable',
                     'not recognisable/renamed rot',
                     'solver-native\nreachable for conditional rot',
                     '212/263', '262/733'),
        'README.md': ('all 4 name-reachable, exactly 3',
                      'version-reachable', 'not recognisable/renamed rot'),
        'TAXONOMY_AUDIT.md': ('8,015', '263', '139', 'weakremover',
                              'patterns', 'cupy', 'sphinx', '32bit',
                              '4 Suggests + 4 Recommends',
                              'pantheon-sideload', 'suse-prime'),
        }.items():
    text = open(os.path.join(ROOT, doc)).read()
    for needle in needles:
        ck(f'{doc} contains {needle}', needle in text)


for doc in ('RESULTS.md', 'BRIEF.md', 'README.md', 'paper.tex',
            'TAXONOMY_AUDIT.md'):
    text = open(os.path.join(ROOT, doc)).read()
    for stale in ('GPU-optional Suggests', 'GPU-optional, Suggests',
                  'masked alternatives excluded per atom',
                  'per-atom masking', 'genuine only\nthat way',
                  'a 732/15,746 sensitivity.',
                  # r7: cupy is unresolved external-CUDA, never
                  # recognisable/renamed rot; conditional reachability
                  # is all 4 name-reachable, exactly 3 version-.
                  'recognisable rot', 'renamed/removed (python',
                  'exactly 3 name-reachable',
                  'exactly 3 are name-reachable'):
        ck(f'{doc} no stale wording {stale!r}', stale not in text)

# r10: paper/RESULTS test count guarded against live unittest
# count; r15: verify runs the tests, not only counts/greps them.
import io
import unittest
_suite = unittest.TestLoader().discover(os.path.join(ROOT, 'tests'))
_n_tests = _suite.countTestCases()
ck(f'live test count {_n_tests}', _n_tests == 88)
_result = unittest.TextTestRunner(stream=io.StringIO()).run(_suite)
ck(f'unit tests run {_result.testsRun}/{_n_tests}',
   _result.testsRun == _n_tests and _result.wasSuccessful())
for doc, needle in (('paper.tex', f'({_n_tests} tests'),
                    ('RESULTS.md', f'Tests {_n_tests}/{_n_tests}')):
    ck(f'{doc} test count current',
       needle in open(os.path.join(ROOT, doc)).read())
for doc in ('RESULTS.md', 'BRIEF.md', 'README.md', 'paper.tex',
            'TAXONOMY_AUDIT.md'):
    text = open(os.path.join(ROOT, doc)).read()
    for stale in ('62 tests', '64 tests', '65 tests', 'r1--r7', 'r1--r10', '263 dead atoms', '260/733', '51/51',
                  '8,015/263 dead', 'Tests 63', 'r1--r11', '66 tests',
                  'dead modalias/packageand trigger is solver-native',
                  'dead modalias/\npackageand trigger', '68 tests',
                  'r1--r13', 'Tests 68', '69 tests', 'Tests 69',
                  'r1--r14', 'r1-r13', 'minimal-subset check', '71 tests',
                  'Tests 71', 'r1--r16', 'r1-r16', '72 tests',
                  'Tests 72', 'r1--r17', 'r1-r17', '73 tests',
                  'Tests 73', 'r1--r18', 'r1-r18', '75 tests',
                  'Tests 75', 'r1--r20', 'r1-r20',
                  'verified-minimal sets', '77 tests',
                  'Tests 77', 'r1--r22', 'r1-r22',
                  'condition in without-position', '79 tests',
                  'Tests 79', 'r1--r24', 'r1-r24',
                  '507 dead atoms', '507 dead plain atoms',
                  '507 atoms', '80 tests', 'Tests 80',
                  'r1--r25', 'r1-r25',
                  'Conditional rot (r25)', '82 tests', 'Tests 82',
                  'r1--r27', 'r1-r27', 'Conditional rot (r26)',
                  'derived atom sets uncapped',
                  '83 tests', 'Tests 83', 'r1--r28', 'r1-r28',
                  'Conditional rot (r28)',
                  'connected candidate sets of five/six',
                  'highest EVR string',
                  'declarants_only=262',
                  '84 tests', 'Tests 84', 'r1--r29', 'r1-r29',
                  'Conditional rot (r29)',
                  'subset stealing requires a both-polarity outside atom, and six-condition-atom',
                  '85 tests', 'Tests 85', 'r1--r31', 'r1-r31',
                  'Conditional rot (r31)', '86 tests', 'Tests 86', 'r1--r32', 'r1-r32', 'Conditional rot (r32)', '15,073',
                  '87 tests', 'Tests 87', 'r1--r33', 'r1-r33', 'Conditional rot (r33)'):
        ck(f'{doc} no stale r10 {stale!r}', stale not in text)
    for needle in ('212', '51', '262/733', '603'):
        ck(f'{doc} contains r10 {needle}', needle in text)

# r33: each fix anchored in source and docs.
_src = open(os.path.join(ROOT, 'src/weak_lib.py')).read()
for _needle in ('_CEGIS_MAX_ROUNDS = 100000',
                'CEGIS round limit exhausted',
                '_subset_minimal_revival',
                'Subset-minimal subset of subset_atoms',
                'available_cap=available',
                'revival_cap=set(revival_atoms)',
                'revival_cap=revival_cap',
                'inherited_revival',
                'inherited_revival=set(',
                'CEGIS essentiality blocking made ',
                'if added == 0:',
                'exact_sets = []',
                'union_covers(\n                            group_cubes, [cube])',
                '_connected_candidate_sets',
                'each set is recorded once, by its',
                '-len(sub),'):
    ck(f'r33 source contains {_needle[:40]!r}', _needle in _src)
for doc in ('BRIEF.md', 'TAXONOMY_AUDIT.md', 'README.md',
            'RESULTS.md', 'paper.tex'):
    _text = open(os.path.join(ROOT, doc)).read()
    ck(f'{doc} r33 superseded marked',
       'Superseded historical rules (not operative)' in _text)
    ck(f'{doc} r33 subset-minimal stated',
       'subset-minimal' in _text)
    ck(f'{doc} r33 revival_cap stated',
       'revival_cap' in _text or 'revival\\_cap' in _text)
    ck(f'{doc} r33 greedy superseded',
       'greedy single-deletion' in _text)

# r34: paper.tex must compile -- no unescaped underscore
# in text mode (Gemini r33 REVISE: inherited_revival).
import re as _re
_paper = open(os.path.join(ROOT, 'paper.tex')).read()
ck('paper.tex no unescaped underscore',
   _re.search(r'(?<!\\)_', _paper) is None)
ck('paper.tex escaped inherited_revival',
   'inherited\\_revival' in _paper)
for doc in ('BRIEF.md', 'README.md', 'TAXONOMY_AUDIT.md'):
    ck(f'{doc} Conditional rot (r34)',
       'Conditional rot (r34)' in open(os.path.join(ROOT, doc)).read())

failed = [n for n, ok in checks if not ok]
print(f"verify {len(checks) - len(failed)}/{len(checks)}")
raise SystemExit(1 if failed else 0)
