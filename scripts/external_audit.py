#!/usr/bin/env python3
"""External-repo audit (r1): how many genuine dead plain names exist in
Packman (the main third-party Tumbleweed repo), i.e. would resolve for
a user who adds Packman? Headline universe stays frozen oss+non-oss;
this is a sensitivity bound, not a redefinition. OBS project repos are
unbounded and not audited, so external availability here is a lower
bound on all external availability.

Usage: external_audit.py <dir-with-*-primary.xml.gz>
Writes EXTERNAL_AUDIT.json in repo root and prints it.
Packman primary files fetched 2026-12-29 from
https://ftp.gwdg.de/pub/linux/misc/packman/suse/openSUSE_Tumbleweed/
{Essentials,Multimedia,Extra,Games}/repodata/primary.xml.gz
"""
import glob
import gzip
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from opensuse_weak_check import analyze, NS  # noqa: E402


def external_universe(directory):
    universe = set()
    files = []
    for path in sorted(glob.glob(os.path.join(directory,
                                               '*-primary.xml.gz'))):
        h = hashlib.sha256(open(path, 'rb').read()).hexdigest()
        files.append(dict(file=os.path.basename(path), sha256=h))
        with gzip.open(path, 'rb') as fh:
            for _ev, el in ET.iterparse(fh, events=('end',)):
                if el.tag.endswith('}package'):
                    if el.findtext('c:arch', namespaces=NS) not in (
                            'src', 'nosrc'):
                        universe.add(el.findtext('c:name', namespaces=NS))
                        fmt = el.find('c:format', NS)
                        node = fmt.find('rpm:provides', NS) \
                            if fmt is not None else None
                        if node is not None:
                            universe.update(
                                e.get('name')
                                for e in node.findall('rpm:entry', NS))
                    el.clear()
    return universe, files


def main(argv):
    directory = argv[1] if len(argv) > 1 else '/tmp/packman'
    ext, files = external_universe(directory)
    r = analyze(os.path.join(ROOT, 'raw'))
    genuine_atoms = set(r['genuine_dead_atoms'])
    found = sorted(genuine_atoms & ext)
    decl = r['genuine_declarants']
    any_found = [d for d in decl if set(d['atoms']) & ext]
    all_found = [d for d in decl if set(d['atoms']) <= ext]
    cond_atoms = {a for d in r['conditional_declarants']
                  for a in d['atoms']}
    out = dict(
        scope='Packman Essentials+Multimedia+Extra+Games (Tumbleweed), '
              'fetched 2026-12-29; OBS not audited',
        files=files,
        external_universe=len(ext),
        genuine_dead_atoms_distinct=len(genuine_atoms),
        genuine_dead_atoms_in_packman=len(found),
        genuine_dead_atoms_in_packman_list=found,
        genuine_declarants=len(decl),
        declarants_with_any_atom_in_packman=len(any_found),
        declarants_fully_explained_by_packman=len(all_found),
        fully_explained_examples=[
            dict(name=d['name'], atoms=d['atoms'])
            for d in all_found[:20]],
        genuine_excluding_packman_fully_explained=(
            len(decl) - len(all_found)),
        conditional_atoms=sorted(cond_atoms),
        conditional_atoms_in_packman=sorted(cond_atoms & ext),
    )
    with open(os.path.join(ROOT, 'EXTERNAL_AUDIT.json'), 'w') as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps({k: v for k, v in out.items()
                      if k != 'files'}, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
