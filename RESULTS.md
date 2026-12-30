# P196 pilot+main — openSUSE weak-dependency dead names: GO

Date: 2026-12-29. Free models only, no Codex. Preregistered in
PROTOCOL.md before downloading metadata (fresh pilot after P195 Fedora
NO-GO 2/36, which explicitly required this). r1-r34 review corrections
applied (see AMENDMENT.md): rich-dependency semantics, conditional
rot reported separately, Packman external-repo audit, per-field
rates, modalias/packageand taxonomy split, masked/version-marker
sensitivity, cluster caveat. Pilot/main/census headline unchanged
by r2: genuine 4/36, 7/240, 733/15,746.

Framing: "genuine" is a dead plain name against the default
oss+non-oss universe. It is an upper bound on unintentional
plain-name rot and simultaneously a lower bound on all dead-name
rot (plain names only; file/capability/soname rot and conditional
rot are additional). Strict (691/15,746) is the subset whose dead
plain atom is a direct non-rich entry (one plain atom, optionally
version-constrained); genuine-minus-strict is rich-entry rot plus the one
macro-literal declarant below, not a different estimand. Strict excludes the one macro-literal
genuine declarant (qbittorrent, `python3%{_pyalt}`: an
unexpanded RPM macro, not a plain package name; r11 fail-closed
is_strict_token, census strict 692 -> 691), which stays in
genuine. A dead plain name is not proof of rot: dead names
include renamed/removed targets,
versioned names, legacy/binary names, names that resolve only in
external repos (Packman) or other products (Leap/SLES/Aeon/Kalpa),
unresolved external-CUDA targets (cupy: not recognisable or
renamed/removed rot on present evidence), and
conditional/version-gated targets. Sensitivities below bound
each of those.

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
capability / namespace / modalias / packageand / soname dead atoms
excluded, since primary metadata does not enumerate all
files/capabilities); strict = genuine in a direct non-rich entry.
Sampling SHA256("P196|name|arch").
Rich semantics: `A if B` = B -> A, `A if B else C` = conditional,
`A unless B` = (not B) -> A, `A unless B else C` = B -> C else A
(0 occurrences in frame; `unless` total 3), `without` = AND NOT.
Version constraints inside rich expressions are stripped spaced or
unspaced (`foo >= 1.0`, `foo>=1.0`); a version marker never becomes
part of a dead atom. A dead plain target in a triggered
if/unless/else branch is conditional rot (entry satisfiable, target
silently absent when the condition holds), reported separately, not
in the headline; a dead atom masked by a live OR alternative in the
same branch (`(dead or foo) if bar`) is not conditional rot, while
dead OR alternatives with no live cover (`(dead or dead2) if bar`)
count both. r15: conditional rot is a semantic root witness, not
a syntactic branch visit -- a minimal dead-plain revival set makes
the whole entry true in a scenario where it is false in reality
and still false under every installation subset of available
alternatives. Available alternatives are live/native atoms with a
positive outside-condition occurrence, even if they also occur
negatively or in a condition elsewhere (a redundant `(baz if foo)`
conjunct cannot unmask `((dead or foo) if bar)`); monotone
alternatives (positive only) are all-installed, mixed-role
alternatives are subset-checked exactly. Invariance is claimed only for the tested role-preserving
forms (left/right association, cross-if nesting, negated
without with the target in without-position (not (cond without dead)),
unless/unless-else, partition-DNF ite including
compound-condition and ternary decision-tree DNF,
ite-with-positive-sibling), judged by the same truth function
and atom roles; arbitrary equivalent rewrites (e.g.
non-partition DNF) are not claimed invariant. Role-changing
rewrites differ by design: a plain
live OR alternative (`dead or foo`) masks because foo is
installable there; in `dead unless foo` / `dead if not foo` foo
is the observed condition -- same truth function, different
dependency role, and condition-only atoms are not installable
targets. `!=` is not an RPM dependency comparator: never strict
and comparator residue failing closed in the evaluator too
(0 entry occurrences in frame). packageand must be well-formed
`packageand(comp(:comp)*)`; truncated/empty forms are not
solver-native reachable by vacuous all([]); the packageand
audit counts the same unsatisfiable-entry dead-atom set as the
taxonomy (263 entries, malformed_entries 0), not a regex sweep
over all tokens. The else-branch ite DNF writing
`((foo and bar) or (not foo and dead))` is role-normalised to
`(bar if foo else dead)`: foo is the observed condition, not an
installable alternative. Search witnesses are recorded per scenario (minimal under
that scenario, shrink checked against installable
alternatives, no global subset suppression), counted-union
early-stop bounds coexisting witnesses, mixed-role
alternatives positive-only in the masked AST are promoted
to monotone to a fixed point, strictly nested partition
cubes are ordinary DNF, wider ORs over 12 branches try
connected-component partition subsets, and without keeps
its target role in the AST (not (cond without dead)
counts). Atom-disjoint AND components are decided from
the NNF AST (decomposition cannot turn an observed
unless-condition into an installable alternative),
distributive-split same-rest branches (three-way and
compound splits included) do not hijack an installable
atom as a condition, partition subsets are tried largest
first with candidate atom sets derived from branch
mention sets (mention-union derived atom sets capped at 200 sets / 8 atoms, connected candidate sets of three to six atoms capped at 800 sets per size past 16 candidates; exhaustive size-3/4 combinations only up to 16 candidates, sizes 1-2 beyond), and a compound
without branch rhs is negated in NNF with the negated
rhs flattened into condition/rest conjuncts. Modalias must be
well-formed `modalias(<nonempty>)`; empty/truncated forms are
not solver-native reachable and do not mask. Modalias atoms
are excluded from the genuine headline, but a modalias trigger is
solver-native reachable for conditional rot; a packageand trigger
is reachable only when every component is live (below); dead
file/soname/namespace triggers are not reachable. Multi-mixed single-component entries decide by specialized SAT and guard-cut decomposition, dead-rest split groups (within-branch compound splits and live-conjunct rest variants included) do not hijack a condition atom while fully expanded decision trees repeating live rests still count, subset stealing requires the both-polarity atom in every subset branch, a condition atom absent from the dead branch group is not split evidence, invariant split evidence requires the live cube to be contained in the dead-group union so exact decision trees sharing a secondary variable count, partition subsets are tried largest first (subset size primary), connected candidate sets of three to six atoms are tried past 16 candidates each recorded once (cross-seed duplicates do not consume the 800/32,000 caps), guard-cut components inherit the whole entry's available substitutes and revival eligibility (inherited_revival; flat n-ary and/or nodes keep every child in roles/nnf/cond-cubes) and keep solver-native modalias/packageand atoms free in revival checks without promoting pure condition atoms to installable or condition-only dead atoms to revival candidates (component availability and revival eligibility capped at the whole entry's, available_cap, revival_cap and inherited_revival, plan revival-satisfiability capped likewise), an available shared guard is cut with exact CEGIS verification of the counted superset, CEGIS and record shrink revival sets to subset-minimal sets by SAT before counting/blocking (greedy deletion kept jointly-inessential atoms), essentiality blocking must add a new clause each round or fail closed, and CEGIS round exhaustion fails closed (r34). Superseded historical rules (not operative): the r28 subset-stealing rule requiring only a both-polarity outside atom, r28 six-condition-atom-only connected sets, pre-r31 CEGIS single-deletion essentiality, pre-r31 subset ordering before subset size, and pre-r31 invariant rejection without containment, pre-r32 greedy single-deletion revival shrink, and pre-r32 guard-cut revival promotion, and pre-r33 guard-cut revival erasure without inherited_revival.

## Result
- **Pilot genuine-F 4/36 (11.1%, Wilson 95% 4.4-25.3%) — gate >=3/36 GO.**
  Pilot F 7/36, strict 4/36, conditional 0/36, 5 distinct dead atoms.
  Genuine cases: python313-dask-image Suggests python313-cupy and
  python314-uproot Suggests python314-cupy (cupy is the unresolved
  external-CUDA category below, not recognisable/renamed rot);
  python314-uproot also Suggests python314-hist;
  kio Recommends kinit; FlightGear-data Recommends
  FlightGear-docs-2024.1.7 (only unversioned FlightGear-docs exists
  — versioned-name rot).
  kinit audit: no package or Provide named kinit exists in the frame.
  weakremover(kinit) on the *-release packages is the product
  droplist (67,043 dropped names; libzypp Product::droplist). The
  removal is official and the weak reference was never cleaned:
  that is confirmed stale rot, not an intentional-target excuse
  and not a sensitivity to subtract (r4 framing correction; the
  earlier 634/15,746 subtraction is withdrawn). Census-wide, 248
  distinct genuine atoms (285 occurrences, 144 declarants) are on
  the droplist and 99 declarants have only droplist atoms: at
  least 99/15,746 (0.63%) census declarants are confirmed rot on
  this evidence alone, inside the 733 upper bound.
- **Main240 genuine-F 7/240 (2.9%, Wilson 95% 1.4-5.9%)**, F 11/240,
  strict 7/240, conditional 0/240, 6 distinct dead atoms
  (texlive-collection-genericrecommended appears for 2 declarants).
  Cases: gap-hap->gap-homology,
  texlive-bibtexperllibs-bin + texlive-latex-bin->
  texlive-collection-genericrecommended,
  python313-versioningit->python313-dataclasses,
  xfce4-session->xfce4-session-doc, python314-photutils->python314-rasterio,
  suse-xsl-stylesheets->agfa-fonts.
- Census (exploratory): F 1,173/15,746 (7.4%), genuine 733/15,746
  (4.7%), strict 691/15,746 (4.4%), conditional 4/15,746,
  genuine-or-conditional 737/15,746.
- Wilson 95% caveat (cluster): intervals treat declarants as independent.
  They are not: declarants cluster on shared dead atoms and source
  families (main: one atom x2; census: 126/1,202 genuine atoms are
  shared by >=2 declarants, 238/733 genuine declarants have only
  shared atoms, top atom texlive-collection-genericrecommended x87,
  python313/314-sphinx x22 occurrences across 19 declarants each). Effective sample
  size is smaller than n, so Wilson 95% intervals understate
  generalisation uncertainty.
  The census proportion itself is exact for this snapshot.

## Per-field rates (census)
Rot is concentrated in the forward fields; reverse fields are
near-clean on genuine dead plain names. Declarant denominators
overlap (a declarant can appear in several fields).

| Field | Genuine declarants | Genuine entries | F declarants | F entries |
|---|---|---|---|---|
| Recommends | 408/3,144 (13.0%) | 899/8,983 (10.0%) | 477/3,144 | 1,024/8,983 |
| Suggests | 291/6,204 (4.7%) | 536/8,563 (6.3%) | 297/6,204 | 543/8,563 |
| Enhances | 3/468 (0.6%) | 3/733 (0.4%) | 6/468 | 253/733 |
| Supplements | 54/6,565 (0.8%) | 60/14,387 (0.4%) | 439/6,565 | 8,136/14,387 |

Enhances/Supplements F-entry rates are inflated by solver-native
triggers (below), not genuine rot: Supplements genuine-strict is
only 10/6,565 declarants.

## Controls / taxonomy / context
Tests 88/88 PASS (tests/test_cli.py, incl. synthetic end-to-end CLI),
including r1/r2 regressions for if-direction, unless/unless-else,
versioned rich (spaced and unspaced), soname `(64bit)`, conditional
masking, and modalias/packageand kinds.
Dead-atom taxonomy (census, unsatisfiable entries; atoms/declarants):
plain-name 1,499/733; modalias 8,015/121; packageand 263/240;
namespace 139/102; file-path 43/22; soname 1/1. Modalias
(hardware-match Supplements triggers) and packageand (conjunction
triggers) are solver-native and excluded from genuine by design;
they inflate raw F/entry-unsat (Supplements unsat 8,136/14,387).
Packageand framing (r10): 263 is trigger entries, not dead atoms:
212/263 have every component live (trigger reachable, not rot);
51 entries / 51 declarants have a dead component (29 distinct
dead components) and can never fire -- trigger rot, excluded from
genuine and from conditional (whose target is a plain branch
atom), so genuine understates that slice.
Namespace is one kind for every capability namespace, colon or not
(perl(Foo::Bar), rubygem(foo), autoyast(add-on), filesystem(btrfs),
product(openSUSE), user(nobody)-32bit): ordinary capability
namespaces, not triggers. Raw F must never be quoted without the
modalias/packageand exclusion.
Named genuine categories (distinct atoms/occurrences/declarants
any/only; segment filters, r4): cupy 2/8/8/6 (python313/314-cupy,
GPU-optional weak deps (4 Suggests, 4 Recommends: awkward/
  pyqtgraph Recommend, dask-image/uproot Suggest), no cupy in universe or
Packman — unresolved category: possibly intentional external-CUDA
targeting rather than rot; excluding cupy-only declarants census
genuine is 727/15,746, and pilot genuine excluding the cupy-only
python313-dask-image is 3/36, still at gate, since
python314-uproot also has dead python314-hist); sphinx 24/78/46/24
(segment+case-insensitive filter: pocketsphinx-python excluded as
unrelated speech software, capitalised Sphinx-doc-man included —
totals coincidentally unchanged from the substring filter;
python313/314-sphinx x22 occurrences across 19 declarants each — python3-Sphinx exists,
the per-flavor names do not); -32bit 246/259/26/24, atom-inflated
by patterns-*-32bit meta-bundles. Patterns declarants overall:
70/149 eligible patterns are genuine with 507 declarant-atom pairs
(not distinct atoms);
excluding patterns, genuine is 663/15,597 non-pattern declarants
(4.3%), so patterns inflate atom counts, not the declarant rate.
Python flavor-split caveat (r10, labels corrected r12): 262/733
genuine declarants are python313-/python314- flavor copies, 254 of
them carrying only flavor-named dead plain atoms (r29 caliber:
declarants_only is that subset, not a copy of declarants_any).
Those 262 declarants carry 380 distinct dead plain atoms between
them (not all flavor-named atoms), with 492 census-wide
occurrences of those atoms; the same missing flavor target is
counted once per flavor declarant. Deduping flavor in declarant
names gives 603 distinct genuine declarant names vs 733
declarants, on a likewise deduped eligible denominator of
15,074 vs 15,746: a deduped rate of 603/15,074 (4.0%) against
the headline 733/15,746 (4.7%), so the declarant rate
double-counts flavor pairs; pilot/main flavor
cases (cupy/hist, dataclasses/rasterio) are the same phenomenon
in miniature. Headline stays declarant-based (frozen).
Masked/version-marker sensitivity (corrected r6): of 1,498 genuine
entries, 2 have no single pivotal dead plain atom, for different
reasons. One is joint-plain (pantheon-sideload Supplements
`(pantheon-appcenter and pantheon-session)`: both dead, jointly
pivotal, still genuine; it is the 1 declarant whose only genuine
entry has no single pivotal atom). The other is non-plain-masked
(suse-prime Supplements `(modalias(pci:...) and (nvidia_driver <
550.54.14))`, a hardware-triggered version-marked entry), but
suse-prime also directly Recommends nvidia_driver, so it is
genuine regardless. No declarant is genuine only via a
non-plain-masked entry; the earlier 732/15,746 sensitivity is
withdrawn. Headline keeps the frozen definition.
Conditional rot census: 4 declarants (libcontainers-common,
patterns-base-base, plasma6-workspace x2 entries,
python314-urllib3), 5 dead plain conditional atoms; none in
pilot/main. Trigger reachability: 2 declarants
have a plain live trigger (openSUSE-release, libgtk-2_0-0/libgtk-3-0);
patterns-base-base's trigger is reachable on Tumbleweed:
product(openSUSE) is provided in the frame (Leap-release and the
SLES product atoms are absent, but the OR needs only one). Only
python314-urllib3 is version-gated (`python314-base < 3.14`, but
frame python314-base is 3.14.11, so that trigger does not fire in
this snapshot). Conditional 4/15,746 is an upper bound: all 4 declarants are
name-reachable in this snapshot, but exactly 3 are
version-reachable (actually fire), because the python314-urllib3
version gate does not fire here (frame python314-base 3.14.11);
the 4 conditional declarants are disjoint from the 733 genuine
(genuine-or-conditional 737).
Hard-Requires context: raw unsat is dominated by file-path requires
that primary Provides does not enumerate — not comparable. Plain-name
hard-dead: pilot 0/36, main 0/240, census 2/15,746 (0.01%), vs
genuine weak census 733/15,746 (4.7%). Both hard cases are the same
intentional sentinel: gettext-tools-mini and systemd-mini require
`this-is-only-for-build-envs`, a deliberate build-environment guard,
not rot — apparent hard plain-name rot is 0/15,746.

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
GO. Pilot passed the frozen gate (kinit is confirmed droplist
rot, not a contested exclusion) and main240 confirms a real, if modest,
genuine rate (2.9% main, 4.7% census, 4.6% after Packman
sensitivity), concentrated in Recommends (13.0% of declarants).
Caveats: dead-name rate is an upper bound on unintentional rot;
F headline must never be quoted without the modalias/packageand
exclusion; genuine is an upper bound on unintentional plain-name
rot and a lower bound on all dead-name rot (conditional and
dead-component packageand trigger rot additional); Wilson 95%
intervals ignore clustering and python flavor-split double
counting (262/733, deduped 603 names); Tumbleweed rolling
snapshot, not Leap; static resolvability, not measured install
impact.

Files: PROTOCOL.md, AMENDMENT.md, BRIEF.md, TAXONOMY_AUDIT.md,
NOVELTY.md, paper.tex, summary.json, EXTERNAL_AUDIT.json,
src/weak_lib.py, src/opensuse_weak_check.py, scripts/run_main.py,
scripts/verify.py, scripts/external_audit.py, tests/test_cli.py,
raw/repomd-{oss,nonoss}.xml, raw/primary-{oss,nonoss}.xml.zst.
Reproduce: `python3 -m unittest discover -s tests &&
python3 src/opensuse_weak_check.py raw && python3 scripts/verify.py`
