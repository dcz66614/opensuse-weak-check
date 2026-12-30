#!/usr/bin/env python3
"""P196 CLI: dead weak-dependency names in frozen openSUSE Tumbleweed
primary metadata. Usage: opensuse_weak_check.py [raw_dir]
Prints headline JSON (pilot/main/census) recomputed from raw/."""
import collections
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from weak_lib import (eval_expr, atom_kind, is_plain,  # noqa: E402
                      conditional_dead_plain, packageand_components)

NS = {'c': 'http://linux.duke.edu/metadata/common',
      'rpm': 'http://linux.duke.edu/metadata/rpm'}
FIELDS = ['recommends', 'suggests', 'enhances', 'supplements']


def is_strict_token(tok):
    """Strict = direct non-rich entry: one plain atom, optionally
    with a version constraint (r10). Malformed comparator residue
    (dead>=, dead>=!1, dead<>1, dead==1, dead~>1) and macro
    literals (python3%{_pyalt}) fail closed (r11): the old regex
    absorbed residue into the atom name and is_plain() waved it
    through. Census strict 692 -> 691 (the macro literal).
    r13: RPM version strings may contain ~ and ^ (tilde/caret
    sorting); r14: != is not an RPM dependency comparator
    (<, >, =, <=, >= only) and fails closed, as does a
    rich-dependency
    keyword (and/or/with/without/if/else/unless/not) is never a
    strict plain atom, bare or version-constrained."""
    m = re.fullmatch(
        r'([A-Za-z0-9][A-Za-z0-9._+\-]*)'
        r'(?:\s*(?:>=|<=|>|<|=)\s*'
        r'[A-Za-z0-9][A-Za-z0-9._+\-:~^]*)?', tok)
    return (bool(m) and is_plain(m.group(1))
            and m.group(1) not in ('and', 'or', 'with', 'without',
                                   'if', 'else', 'unless', 'not'))



def _rpmvercmp(a, b):
    """RPM version comparison (rpmvercmp): alphanumeric
    segments, numeric segments compare numerically and
    sort after alpha, ~ sorts before everything including
    end-of-string, ^ sorts after end-of-string."""
    if a == b:
        return 0
    ia = ib = 0
    while ia < len(a) or ib < len(b):
        while ia < len(a) and not a[ia].isalnum() \
                and a[ia] not in '~^':
            ia += 1
        while ib < len(b) and not b[ib].isalnum() \
                and b[ib] not in '~^':
            ib += 1
        ca = a[ia] if ia < len(a) else ''
        cb = b[ib] if ib < len(b) else ''
        if ca == '~' or cb == '~':
            if ca != '~':
                return 1
            if cb != '~':
                return -1
            ia += 1
            ib += 1
            continue
        if ca == '^' or cb == '^':
            if not ca:
                return -1
            if not cb:
                return 1
            if ca != '^':
                return 1
            if cb != '^':
                return -1
            ia += 1
            ib += 1
            continue
        if not ca or not cb:
            break
        if ca.isdigit():
            ja = ia
            while ja < len(a) and a[ja].isdigit():
                ja += 1
            jb = ib
            while jb < len(b) and b[jb].isdigit():
                jb += 1
            if jb == ib:
                return 1  # numeric segment sorts after alpha
            sa = a[ia:ja].lstrip('0')
            sb = b[ib:jb].lstrip('0')
            if len(sa) != len(sb):
                return 1 if len(sa) > len(sb) else -1
            if sa != sb:
                return 1 if sa > sb else -1
            ia, ib = ja, jb
        else:
            ja = ia
            while ja < len(a) and a[ja].isalpha():
                ja += 1
            jb = ib
            while jb < len(b) and b[jb].isalpha():
                jb += 1
            if jb == ib:
                return -1
            if a[ia:ja] != b[ib:jb]:
                return 1 if a[ia:ja] > b[ib:jb] else -1
            ia, ib = ja, jb
    if ia < len(a):
        return 1
    if ib < len(b):
        return -1
    return 0


def evr_cmp(e1, e2):
    """Compare epoch:version-release strings by RPM EVR
    rules (r29: best-package selection previously used
    plain string comparison, which orders e.g. 1.9 after
    1.10 and mishandles ~; on the frozen frame the two
    selections agree for every (name, arch), so the
    census is unchanged)."""
    def parse(e):
        epoch, _, rest = e.partition(':')
        if not rest:
            epoch, rest = '0', e
        ver, _, rel = rest.rpartition('-')
        if not ver:
            ver, rel = rest, ''
        return int(epoch or 0), ver, rel
    a, b = parse(e1), parse(e2)
    if a[0] != b[0]:
        return 1 if a[0] > b[0] else -1
    return _rpmvercmp(a[1], b[1]) or _rpmvercmp(a[2], b[2])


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
        if k not in best or evr_cmp(p['evr'],
                                    best[k]['evr']) > 0:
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
        strict = [e for e in genuine if is_strict_token(e['token'])]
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
            row = dict(name=p['name'], arch=p['arch'], repo=p['repo'],
                       F=bool(de), genuine=bool(g), strict=bool(s),
                       conditional=bool(cond),
                       dead=de[:10], dead_count=len(de),
                       conditional_dead=cond[:10])
            if len(de) > 10:
                row['dead_truncated'] = True
            if len(cond) > 10:
                row['conditional_count'] = len(cond)
            rows.append(row)
        out = {lab: sum(r[lab] for r in rows)
               for lab in ('F', 'genuine', 'strict', 'conditional')}
        out['n'] = len(rows)
        out['genuine_wilson_95'] = wilson(out['genuine'], len(rows))
        # Distinct atoms from the full classification, not the
        # dead[:10]-truncated rows shipped in summary.json (r4:
        # pilot kernel-firmware-iwlwifi has 463 dead entries).
        out['genuine_atoms_distinct'] = len({
            a for p in sample for e in classify(p)[1]
            for a in e['dead_atoms'] if is_plain(a)})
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
    tax_decl = collections.defaultdict(set)
    examples = collections.defaultdict(list)
    per_field = {f: dict(declarants=0, entries=0, F_declarants=0,
                         genuine_declarants=0, strict_declarants=0,
                         F_entries=0, genuine_entries=0,
                         strict_entries=0) for f in FIELDS}
    for p, (de, g, s, cond) in zip(elig, census_rows):
        for f in FIELDS:
            pf = per_field[f]
            if p[f]:
                pf['declarants'] += 1
            pf['entries'] += len(p[f])
            seen = set()
            for tok in p[f]:
                sat, dead, live = eval_expr(tok, universe)
                cnt[(f, 'sat' if sat else 'unsat')] += 1
                if not sat:
                    pf['F_entries'] += 1
                    seen.add('F')
                    if any(is_plain(a) for a in dead):
                        pf['genuine_entries'] += 1
                        seen.add('genuine')
                        if is_strict_token(tok):
                            pf['strict_entries'] += 1
                            seen.add('strict')
            for lab in seen:
                pf[f'{lab}_declarants'] += 1
        for e in de:
            for a in e['dead_atoms']:
                tax[atom_kind(a)] += 1
                tax_decl[atom_kind(a)].add((p['name'], p['arch']))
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

    # Masked-genuine sensitivity (r2, corrected r6): a genuine entry
    # where no single dead plain atom is pivotal (making it live
    # still leaves the entry unsatisfiable). Two different cases
    # must not be conflated: joint-plain (pantheon-sideload: both
    # pantheon-appcenter and pantheon-session dead, jointly
    # pivotal, still genuine) and non-plain-masked (suse-prime
    # Supplements modalias trigger AND version-marked nvidia_driver;
    # but suse-prime also directly Recommends nvidia_driver, so it
    # is genuine regardless -- the old 732 sensitivity was wrong).
    # No declarant is genuine only via a non-plain-masked entry.
    masked_entries = 0
    masked_examples = []
    masked_only_decl = 0
    joint_plain_entries = 0
    nonplain_masked_entries = 0
    nonplain_masked_only_decl = 0
    genuine_entry_n = 0
    for p, (de, g, s, cond) in zip(elig, census_rows):
        pivotal_any = False
        nonplain_masked_only = bool(g)
        for e in g:
            genuine_entry_n += 1
            atoms = [a for a in e['dead_atoms'] if is_plain(a)]
            if any(eval_expr(e['token'], universe,
                             extra_live={a})[0] for a in atoms):
                pivotal_any = True
                nonplain_masked_only = False
            else:
                masked_entries += 1
                if eval_expr(e['token'], universe,
                             extra_live=set(atoms))[0]:
                    joint_plain_entries += 1
                    nonplain_masked_only = False
                elif eval_expr(e['token'], universe,
                               extra_live=set(e['dead_atoms']))[0]:
                    nonplain_masked_entries += 1
                else:
                    nonplain_masked_only = False
                if len(masked_examples) < 10:
                    masked_examples.append(
                        [p['name'], e['field'], e['token'], atoms])
        if g and not pivotal_any:
            masked_only_decl += 1
        if nonplain_masked_only:
            nonplain_masked_only_decl += 1
    # Cluster stats are declarant-based (an atom in two entries of one
    # declarant is still one cluster member).
    decl_atoms = [{a for e in g for a in e['dead_atoms'] if is_plain(a)}
                  for de, g, s, cond in census_rows]
    atom_decl = collections.Counter(
        a for atoms in decl_atoms for a in atoms)
    cluster = dict(
        genuine_atoms_distinct=len(atom_decl),
        atoms_shared_by_2plus_declarants=sum(
            1 for c in atom_decl.values() if c >= 2),
        declarants_whose_atoms_all_shared=sum(
            1 for atoms in decl_atoms
            if atoms and all(atom_decl[a] >= 2 for a in atoms)),
        top_shared_atoms=[list(x) for x in atom_decl.most_common(5)])

    # r3 audits: category sensitivities behind the headline.
    # weakremover(X) provides on the *-release packages are the
    # product droplist (packages dropped from the product); a weak
    # dep still pointing at a droplisted name is confirmed stale
    # rot (the removal is official, the reference was not cleaned),
    # not an excuse to subtract. kinit is on it. patterns-* declarants are meta-pattern bundles whose dead
    # atoms (esp. -32bit pattern variants) inflate atom counts far
    # beyond their declarant count. cupy/sphinx/-32bit are the
    # largest named genuine categories.
    droplist = {x[len('weakremover('):-1]
                for p in pkgs for x in p['provides']
                if x.startswith('weakremover(') and x.endswith(')')}
    genuine_decl_atoms = [
        (p['name'], {a for e in g for a in e['dead_atoms']
                     if is_plain(a)})
        for p, (de, g, s, cond) in zip(elig, census_rows) if g]

    def category(pred):
        ds = [(n, atoms) for n, atoms in genuine_decl_atoms
              if any(pred(a) for a in atoms)]
        atoms = {a for n, ats in genuine_decl_atoms for a in ats
                 if pred(a)}
        return dict(
            distinct_atoms=len(atoms),
            occurrences=sum(genuine_atoms[a] for a in atoms),
            declarants_any=len(ds),
            declarants_only=sum(
                1 for n, ats in ds if all(pred(a) for a in ats)))

    audits = dict(
        weakremover_droplist=dict(
            droplist_names=len(droplist),
            kinit_on_droplist='kinit' in droplist,
            **category(lambda a: a in droplist)),
        patterns=dict(
            eligible=sum(1 for p in elig
                         if p['name'].startswith('patterns-')),
            genuine_declarants=sum(
                1 for n, ats in genuine_decl_atoms
                if n.startswith('patterns-')),
            genuine_atoms=sum(
                len(ats) for n, ats in genuine_decl_atoms
                if n.startswith('patterns-')),
            non_patterns_genuine=sum(
                1 for n, ats in genuine_decl_atoms
                if not n.startswith('patterns-')),
            non_patterns_eligible=sum(
                1 for p in elig
                if not p['name'].startswith('patterns-'))),
        # Segment filters (r4): substring 'sphinx' counted
        # pocketsphinx (speech, unrelated) and missed capitalised
        # Sphinx-doc-man; segment+case-insensitive swaps those and
        # totals coincidentally stay 24/78/46/24.
        cupy=category(lambda a: bool(
            re.search(r'(^|[-_])cupy($|[-_])', a))),
        sphinx=category(lambda a: bool(
            re.search(r'(?i)(^|[-_])sphinx', a))),
        bit32=category(lambda a: a.endswith('-32bit')),
    )
    # r10 packageand framing audit: packageand(a:b) is a
    # conjunction trigger, not a dead atom. Of its census
    # occurrences in unsatisfiable entries, most have every
    # component live (trigger reachable, not rot); only the
    # dead-component subset can never fire. Counted over all
    # eligible entries (the taxonomy 263 is the same set: every
    # packageand entry is unsatisfiable vs the universe).
    # r16 audit consistency: count the same set as the taxonomy
    # (packageand dead atoms of unsatisfiable entries), not a
    # regex sweep over every token, which could count matches
    # inside satisfiable/masked entries and malformed forms the
    # taxonomy classifies elsewhere. Malformed packageand-like
    # dead atoms are counted separately, never as all-live by
    # vacuous all([]) and never in dead_components_distinct.
    pa_entries = pa_all_live = pa_dead_comp = pa_malformed = 0
    pa_decl, pa_dead_decl, pa_dead_atoms = set(), set(), set()
    for p, (de, g, s, cond) in zip(elig, census_rows):
        for e in de:
            for a in e['dead_atoms']:
                if atom_kind(a) == 'packageand':
                    comps = packageand_components(a)
                    pa_entries += 1
                    pa_decl.add((p['name'], p['arch']))
                    dead_comps = [c for c in comps
                                  if c not in universe]
                    if dead_comps:
                        pa_dead_comp += 1
                        pa_dead_decl.add((p['name'], p['arch']))
                        pa_dead_atoms.update(dead_comps)
                    else:
                        pa_all_live += 1
                elif a.startswith('packageand('):
                    pa_malformed += 1
    audits['packageand'] = dict(
        entries=pa_entries, declarants=len(pa_decl),
        all_live_component_entries=pa_all_live,
        dead_component_entries=pa_dead_comp,
        dead_component_declarants=len(pa_dead_decl),
        dead_components_distinct=len(pa_dead_atoms),
        malformed_entries=pa_malformed)
    # r10 python flavor-split caveat: python313-/python314-
    # declarants are flavor copies of one upstream package; the
    # same missing flavor target is counted once per flavor
    # declarant. Deduping flavor in declarant names bounds the
    # double count (headline stays declarant-based, frozen).
    # r11: flavor copies are a declarant-name property, not a
    # dead-atom property. The r10 audit filtered dead atoms
    # (260 declarants with a python-flavor dead atom) while the
    # docs claimed 260/733 declarants ARE flavor copies; the
    # declarant-name count is 262 python313-/314- declarants.
    # Denominator is flavor-deduped too, so the deduped rate
    # compares like with like.
    # distinct_atoms/occurrences below are the dead plain atoms
    # carried by those flavor declarants (380 distinct, 492
    # census-wide occurrences), not flavor-named atoms (r12).
    flavor_decl = [(n, ats) for n, ats in genuine_decl_atoms
                   if re.match(r'python31[34]-', n)]
    flavor_atoms = {a for _n, ats in flavor_decl for a in ats}
    audits['python_flavor'] = dict(
        distinct_atoms=len(flavor_atoms),
        occurrences=sum(genuine_atoms[a] for a in flavor_atoms),
        declarants_any=len(flavor_decl),
        # r29 caliber: declarants_only was set equal to
        # declarants_any (a tautology, unlike every other
        # category audit). It now counts flavor declarants
        # whose dead plain atoms are all flavor-named
        # (python313-/python314-), the subset explained by
        # the flavor split alone.
        declarants_only=sum(
            1 for _n, ats in flavor_decl
            if ats and all(re.match(r'python31[34]-', a)
                           for a in ats)),
        # r33: dedup key is (flavor-normalised name, arch),
        # matching the declarant unit (name, arch) of the
        # headline -- name-only dedup also collapsed the
        # same name on different arches, understating both
        # sides; normalisation is prefix-only, so a
        # python313 substring elsewhere in a name is not
        # rewritten.
        genuine_declarants_flavor_deduped=len({
            (re.sub(r'^python31[34]-', 'python3XX-',
                    p['name']), p['arch'])
            for p, (_de, g, _s, _c) in zip(elig, census_rows)
            if g}),
        eligible_flavor_deduped=len({
            (re.sub(r'^python31[34]-', 'python3XX-',
                    p['name']), p['arch'])
            for p in elig}),
        genuine_declarants=len(genuine_decl_atoms))
    # Confirmed-rot subset, not a sensitivity subtraction (r4).
    audits['weakremover_droplist'][
        'confirmed_rot_only_droplist_declarants'] = (
            audits['weakremover_droplist']['declarants_only'])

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
        per_field=per_field,
        taxonomy_declarants={k: len(v) for k, v in tax_decl.items()},
        masked_genuine=dict(
            genuine_entries=genuine_entry_n,
            no_single_pivotal_entries=masked_entries,
            declarants_only_no_single_pivotal=masked_only_decl,
            joint_plain_entries=joint_plain_entries,
            nonplain_masked_entries=nonplain_masked_entries,
            declarants_only_nonplain_masked=nonplain_masked_only_decl,
            examples=masked_examples),
        cluster=cluster,
        audits=audits,
        hard_plain=dict(
            pilot=sum(1 for p in ordered[:36] if hard_plain(p)),
            main=sum(1 for p in ordered[36:276] if hard_plain(p)),
            census=sum(1 for p in elig if hard_plain(p))),
        hard_plain_examples=[
            dict(name=p['name'], arch=p['arch'], token=tok)
            for p in elig for tok in hard_plain(p)],
    )


def main(argv):
    raw_dir = argv[1] if len(argv) > 1 else 'raw'
    r = analyze(raw_dir)
    headline = {k: r[k] for k in
                ('binary_pkgs', 'universe', 'eligible', 'gate_go',
                 'pilot', 'main', 'census', 'taxonomy',
                 'taxonomy_declarants', 'per_field', 'masked_genuine',
                 'cluster', 'audits', 'hard_plain', 'hard_plain_examples')}
    print(json.dumps(headline, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
