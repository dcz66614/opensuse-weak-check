# P196 pilot+main — openSUSE weak-dependency dead names: GO

Date: 2026-12-29. Free models only, no Codex. Preregistered in PROTOCOL.md
before downloading metadata (fresh pilot after P195 Fedora NO-GO 2/36,
which explicitly required this).

## Frame (frozen)
openSUSE Tumbleweed 20261227, official oss + non-oss primary metadata.
- oss primary SHA256 8140b521640c1b4667c878b3920b4f30644aaf9e0ae9b799a728c1490a7d05d5
  (SHA512 matches repomd.xml; fetched via downloadcontent.opensuse.org
  after mirror lag 404 on download.opensuse.org redirect)
- non-oss primary SHA256 c097c52ad34e7765812b663fbae55db4508fff7b6e9dc6e1e9b9c415f1caaabb
  (SHA512 matches repomd.xml)
- Binary packages 53,074; resolution universe (names+Provides, both
  repos) 599,458; eligible declarants (any of Recommends/Suggests/
  Enhances/Supplements) 15,746.
  Declarants/entries: Recommends 3,144/8,983; Suggests 6,204/8,563;
  Enhances 468/733; Supplements 6,565/14,387.

## Estimand
Per PROTOCOL.md: entry unsatisfiable against universe (rich-dep aware,
versions ignored); genuine = dead plain package name (file-path /
capability / namespace / soname dead atoms excluded, since primary
metadata does not enumerate all files/capabilities); strict = genuine in
a direct non-rich entry. Sampling SHA256("P196|name|arch").

## Result
- **Pilot genuine-F 4/36 (11.1%, Wilson 4.4–25.3%) — gate >=3/36 GO.**
  Pilot F 7/36, strict 4/36.
  Genuine cases: python313-dask-image Suggests python313-cupy;
  python314-uproot Suggests python314-cupy + python314-hist;
  kio Recommends kinit (binary name, no such package/provide);
  FlightGear-data Recommends FlightGear-docs-2024.1.7 (only unversioned
  FlightGear-docs exists — versioned-name rot).
- **Main240 genuine-F 7/240 (2.9%, Wilson 1.4–5.9%)**, F 11/240,
  strict 7/240. Cases: gap-hap→gap-homology,
  texlive-bibtexperllibs-bin + texlive-latex-bin→
  texlive-collection-genericrecommended,
  python313-versioningit→python313-dataclasses,
  xfce4-session→xfce4-session-doc, python314-photutils→python314-rasterio,
  suse-xsl-stylesheets→agfa-fonts.
- Census (exploratory): F 1,180/15,746 (7.5%), genuine 741/15,746
  (4.7%), strict 692/15,746 (4.4%).

## Controls / taxonomy / context
Controls 21/21 PASS (test_controls.py).
Dead-atom taxonomy (census): plain-name 1,514; namespace 8,345;
file-path 43; paren-capability 79. Namespace mass is libzypp special
Supplements — modalias(...) hardware triggers and packageand(a:b) —
which the solver handles natively; they inflate raw F/entry-unsat
(Supplements unsat 8,136/14,387) and are excluded from genuine by
design. Entry unsat: Recommends 1,033/8,983; Suggests 542/8,563;
Enhances 253/733.
Hard-Requires context: raw unsat is dominated by file-path requires
(/usr/bin/python3 etc., 1,927 of 2,030 dead atoms) that primary
Provides does not enumerate — not comparable. Plain-name hard-dead:
pilot 0/36, main 0/240, census 15/15,746 (0.10%), vs genuine weak
census 4.7% — weak names rot ~49x the hard plain-name rate.

## Verdict
GO. Pilot passed the frozen gate and main240 confirms a real, if modest,
genuine rate (2.9% main, 4.7% census). Establishment next: CLI +
verify + paper, public GitHub staging, Gemini Neon High review.
Caveats to carry: F headline must never be quoted without the
modalias/packageand exclusion; genuine is plain-name only (lower
bound); Tumbleweed rolling snapshot, not Leap.

Files: PROTOCOL.md, weak_lib.py, analyze.py, analyze.out, summary.json,
test_controls.py, controls.out, raw/repomd-{oss,nonoss}.xml,
raw/primary-{oss,nonoss}.xml.zst (17M).
Reproduce: `python3 test_controls.py && python3 analyze.py`.
