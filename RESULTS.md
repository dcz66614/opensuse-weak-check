# P196 pilot+main — openSUSE weak-dependency dead names: GO

Date: 2026-12-29. Free models only, no Codex. Preregistered in
PROTOCOL.md before downloading metadata (fresh pilot after P195 Fedora
NO-GO 2/36, which explicitly required this). r1 review corrections
applied (see AMENDMENT.md): `if` implication direction, `unless`,
versioned rich dependencies, soname `(64bit)` atoms, conditional rot
reported separately, Packman external-repo audit. Pilot/main headline
unchanged; census genuine 741 -> 733.

## Frame (frozen)
openSUSE Tumbleweed 20261227, official oss + non-oss primary metadata.
- oss primary SHA256 8140b521640c1b4667c878b3920b4f30644aaf9e0ae9b799a728c1490a7d05d5
  (SHA512 matches repomd.xml; fetched via downloadcontent.opensuse.org
  after mirror lag 404 on download.opensuse.org redirect)
- non-oss primary SHA256 c097c52ad34e7765812b663fbae55db4508fff7b6e9dc6e1e9b9c415f1caaabb
  (SHA512 matches repomd.xml)
- Binary packages 53,074; resolution universe (names+Provides, both
  repos) 599,458; eligible declarants (any of
  Recommends/Suggests/Enhances/Supplements) 15,746.
  Declarants/entries: Recommends 3,144/8,983; Suggests 6,204/8,563;
  Enhances 468/733; Supplements 6,565/14,387.

## Estimand
Per PROTOCOL.md: entry unsatisfiable against universe (rich-dep aware,
versions ignored); genuine = dead plain package name (file-path /
capability / namespace / soname dead atoms excluded, since primary
metadata does not enumerate all files/capabilities); strict = genuine
in a direct non-rich entry. Sampling SHA256("P196|name|arch").
Rich semantics: `A if B` = B -> A, `A if B else C` = conditional,
`A unless B` = (not B) -> A, `without` = AND NOT. A dead plain target
in a triggered if/unless/else branch is conditional rot (entry
satisfiable, target silently absent when the condition holds),
reported separately, not in the headline.

## Result
- **Pilot genuine-F 4/36 (11.1%, Wilson 4.4-25.3%) — gate >=3/36 GO.**
  Pilot F 7/36, strict 4/36, conditional 0/36.
  Genuine cases: python313-dask-image Suggests python313-cupy;
  python314-uproot Suggests python314-cupy + python314-hist;
  kio Recommends kinit (binary name, no such package/provide);
  FlightGear-data Recommends FlightGear-docs-2024.1.7 (only unversioned
  FlightGear-docs exists — versioned-name rot).
- **Main240 genuine-F 7/240 (2.9%, Wilson 1.4-5.9%)**, F 11/240,
  strict 7/240, conditional 0/240. Cases: gap-hap->gap-homology,
  texlive-bibtexperllibs-bin + texlive-latex-bin->
  texlive-collection-genericrecommended,
  python313-versioningit->python313-dataclasses,
  xfce4-session->xfce4-session-doc, python314-photutils->python314-rasterio,
  suse-xsl-stylesheets->agfa-fonts.
- Census (exploratory): F 1,173/15,746 (7.4%), genuine 733/15,746
  (4.7%), strict 692/15,746 (4.4%), conditional 4/15,746,
  genuine-or-conditional 737/15,746.

## Controls / taxonomy / context
Tests 39/39 PASS (tests/test_cli.py), including r1 regressions for
if-direction, unless, versioned rich (`=`, `>=`, `<` inside rich
expressions), and soname `(64bit)` single atoms.
Dead-atom taxonomy (census, unsatisfiable entries): plain-name 1,499;
namespace 8,341; file-path 43; paren-capability 75; soname 1.
Namespace mass is libzypp special Supplements — modalias(...)
hardware triggers and packageand(a:b) — which the solver handles
natively; they inflate raw F/entry-unsat (Supplements unsat
8,136/14,387) and are excluded from genuine by design. Entry unsat:
Recommends 1,023/8,983; Suggests 543/8,563; Enhances 253/733.
Conditional rot census: 4 declarants (libcontainers-common,
patterns-base-base, plasma6-workspace x2 entries,
python314-urllib3), 5 dead plain conditional atoms; none in pilot/main.
Hard-Requires context: raw unsat is dominated by file-path requires
that primary Provides does not enumerate — not comparable. Plain-name
hard-dead: pilot 0/36, main 0/240, census 2/15,746 (0.01%), vs
genuine weak census 733/15,746 (4.7%).

## External-repo audit (Packman)
Genuine dead atoms distinct: 1,202. In Packman (Essentials+Multimedia+
Extra+Games, fetched 2026-12-29, external universe 8,993): 16 atoms;
22 genuine declarants have at least one atom there, 14 are fully
explained (e.g. MozillaFirefox->libavcodec-full, kaffeine->vlc-codecs,
soundconverter->gstreamer-plugins-*-orig-addon). Sensitivity:
genuine excluding Packman-fully-explained = 719/15,746 (4.6%).
No pilot/main genuine atom is in Packman. OBS project repos are
unbounded and not audited; external availability is a lower bound.
Headline universe remains the frozen default oss+non-oss set.
Detail: EXTERNAL_AUDIT.json, scripts/external_audit.py.

## Verdict
GO. Pilot passed the frozen gate and main240 confirms a real, if
modest, genuine rate (2.9% main, 4.7% census, 4.6% after Packman
sensitivity). Caveats: F headline must never be quoted without the
modalias/packageand exclusion; genuine is plain-name only (lower
bound, conditional rot additional); Tumbleweed rolling snapshot, not
Leap; static resolvability, not measured install impact.

Files: PROTOCOL.md, AMENDMENT.md, BRIEF.md, TAXONOMY_AUDIT.md,
NOVELTY.md, paper.tex, summary.json, EXTERNAL_AUDIT.json,
src/weak_lib.py, src/opensuse_weak_check.py, scripts/run_main.py,
scripts/verify.py, scripts/external_audit.py, tests/test_cli.py,
raw/repomd-{oss,nonoss}.xml, raw/primary-{oss,nonoss}.xml.zst.
Reproduce: `python3 -m unittest discover -s tests &&
python3 src/opensuse_weak_check.py raw && python3 scripts/verify.py`
