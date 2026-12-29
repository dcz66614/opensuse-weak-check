# opensuse-weak-check

Measures dead weak-dependency names (`Recommends`/`Suggests`/
`Enhances`/`Supplements`) in frozen openSUSE Tumbleweed primary
metadata: plain package names that resolve to nothing in the
oss+non-oss universe, so the recommended/supplemental package
silently never arrives.

Pilot genuine-F **4/36**, main genuine-F **7/240**,
census genuine **741/15,746 (4.7%)**, strict 692/15,746,
raw F 1,180/15,746. Hard-Requires plain-name dead census
15/15,746 (0.10%) for contrast.

Run: `python3 src/opensuse_weak_check.py raw`
Verify: `python3 scripts/verify.py` · Tests:
`python3 -m unittest discover -s tests`
See RESULTS.md, TAXONOMY_AUDIT.md, PROTOCOL.md, BRIEF.md.
Pre-review staging, not a passed release.
