# Taxonomy audit (census dead atoms, unsatisfiable entries)

Atoms/declarants: plain-name 1,499/733 · modalias 8,015/121 ·
packageand 263/240 · namespace 139/102 · file-path 43/22 ·
soname 1/1. Modalias (hardware-match Supplements triggers) and
packageand (conjunction triggers) are solver-native and excluded
from genuine; packageand 263 is trigger entries, not dead atoms:
212 all-components-live (reachable, not rot), 51 entries/51
declarants dead-component (29 distinct, never fire, trigger rot
excluded from genuine and conditional); namespace is one kind for every capability namespace
(perl(Foo::Bar), rubygem(foo), autoyast(add-on), filesystem(btrfs),
product(openSUSE), user(nobody)-32bit), ordinary capability
namespaces, not triggers. Genuine counts only dead plain names
(733/15,746 census, 4/36 pilot, 7/240 main): an upper bound on
unintentional plain-name rot, a lower bound on all dead-name rot;
strict 691 is the direct non-rich subset (excluding the one
macro-literal genuine declarant qbittorrent,
`python3%{_pyalt}`, an unexpanded RPM macro; strict 692 -> 691
at r11). Python flavor-split: 262/733 genuine declarants are
python313-/314- flavor copies (254 only flavor-named dead atoms), carrying 380 distinct dead plain
atoms between them (492 census-wide occurrences of those atoms);
deduping flavor in declarant names gives 603/15,074 (4.0%)
against the headline 733/15,746 (4.7%), so the declarant rate
double-counts flavor pairs. File/capability/soname dead atoms
are F but not genuine because
primary metadata does not enumerate every file/capability. The
single dead soname is libyaml-cpp.so.0.8()(64bit) (kailee
Recommends); the tokenizer keeps `(64bit)` attached so it no longer
leaks a plain `64bit` atom.
Per-field genuine declarants: Recommends 408/3,144 (13.0%),
Suggests 291/6,204 (4.7%), Enhances 3/468 (0.6%),
Supplements 54/6,565 (0.8%). Entry unsat: Recommends 1,024/8,983;
Suggests 543/8,563; Enhances 253/733; Supplements 8,136/14,387
(modalias/packageand-inflated).
Rot framing: a dead plain name is not automatically unintentional
rot. Categories seen: renamed/removed
(texlive-collection-genericrecommended x87 declarants),
unresolved external-CUDA (python313/314-cupy: not recognisable or
renamed/removed rot on present evidence),
versioned-name (FlightGear-docs-2024.1.7), confirmed droplist rot
(kinit is on the release weakremover droplist of 67,043 names —
officially removed, weak reference never cleaned; census 248
genuine atoms/144 declarants on droplist, 99 only-droplist
confirmed-rot declarants inside the 733 upper bound, not a
subtraction),
external-repo (Packman
fully explains 14/733), other-product (openSUSE-repos-Aeon/Kalpa),
conditional/version-gated (below), joint-plain masked
(pantheon-sideload: pantheon-appcenter + pantheon-session both
dead, jointly pivotal) and hardware-triggered non-plain-masked
(suse-prime modalias + nvidia_driver version marker, but suse-prime
also directly Recommends nvidia_driver; no declarant is genuine
only via a non-plain-masked entry, 732 sensitivity withdrawn).
Named categories (distinct/occurrences/declarants any/only):
cupy 2/8/8/6 (GPU-optional, 4 Suggests + 4 Recommends,
unresolved external-CUDA
category; excluding cupy-only census 727/15,746); sphinx
24/78/46/24 (segment filter: pocketsphinx excluded, Sphinx-doc-man
included, totals unchanged; python313/314-sphinx x22 occurrences across 19 declarants each,
python3-Sphinx exists); -32bit 246/259/26/24 (patterns-*-32bit
bundles inflate atoms). Patterns: 70/149 eligible genuine, 507
declarant-atom pairs (not distinct atoms); non-pattern genuine 663/15,597.
Conditional rot (satisfiable if/unless/else entries with dead plain
triggered target, live-masked alternatives excluded by the
semantic root witness; dead OR alternatives count): 4 census
declarants, 5 atoms (appmenu-gtk2-module, appmenu-gtk3-module,
libcontainers-policy-openSUSE, python314-backports.zstd,
system-group-trusted), 0 in pilot/main; none in Packman.
patterns-base-base trigger reachable (product(openSUSE) provided
in frame); python314-urllib3 version gate does not fire in this
snapshot (python314-base < 3.14 vs frame 3.14.11): 4 is an upper
bound, all 4 name-reachable and exactly 3 version-reachable here,
disjoint from genuine 733.
Hard plain-name dead: 2/15,746, both the intentional sentinel
`this-is-only-for-build-envs` (gettext-tools-mini, systemd-mini);
apparent hard rot 0.
External audit: 16/1,202 distinct genuine dead atoms in Packman,
14/733 declarants fully explained, sensitivity 719/15,746.
Examples in summary.json; audit in EXTERNAL_AUDIT.json.

Census: F 1,173/15,746, genuine 733/15,746, strict 691/15,746.

Conditional rot (r34) is a semantic root witness: minimal
dead-plain revival, entry false in reality and under every
installation subset of available alternatives (live/native
atoms with a positive outside-condition occurrence, even if
also negative or in a condition elsewhere; monotone ones
all-installed, mixed-role ones subset-checked). Invariance is claimed only for the tested
role-preserving forms (association/cross-if/negated-without/
unless/partition-DNF ite incl. compound-condition and ternary
decision-tree DNF); arbitrary equivalent rewrites are
not claimed invariant, and role-changing rewrites differ by
design: (dead unless foo) counts, (foo or dead) masks, because
condition-only foo is not an installable target. Partition-DNF subsets of a wider OR count in any association/order when no outside branch mentions a condition atom; the DeMorgan OR-writing of a negated-without condition (not ((foo without bar) and not dead)) is role-changing and masks. Witness sets are recorded per scenario (subset-minimal under that scenario by SAT, checked against installable alternatives; no global subset suppression across scenarios), counted-union early-stop and uncounted-subtree prune bound coexisting witnesses, and masked entries prune via the cached all-available-installed state. Shared-condition OR branches group by condition cube (jointly exhaustive, overlap allowed), partition subsets of wider ORs over 12 branches are tried as targeted subsets (up to four condition atoms, bridging extras included), negated-without complementary disjunctions of literal conjunctions are recognised, atom-disjoint AND components are decided independently from the NNF AST, so decomposition cannot turn an observed unless-condition into an installable alternative, distributive-split same-rest branches (three-way and compound splits included) do not hijack an installable atom as a condition, partition subsets are tried largest first (subset size is the primary ordering key) with candidate atom sets derived from branch mention sets (mention-union derived atom sets capped at 200 sets / 8 atoms, connected candidate sets of three to six atoms capped at 800 sets per size past 16 candidates, each recorded once so cross-seed duplicates do not consume the 800/32,000 caps; exhaustive size-3/4 combinations only up to 16 candidates, sizes 1-2 beyond), and compound without branch conditions are negated in NNF with the negated rhs flattened into conjuncts. Subset stealing requires the both-polarity atom in every subset branch; a condition atom absent from the dead branch group is not split evidence, and invariant split evidence requires the live cube to be contained in the dead-group union, so exact decision trees sharing a secondary variable count. Multi-mixed single-component entries decide by specialized SAT and guard-cut decomposition; guard-cut components inherit the whole entry's available substitutes and revival eligibility (inherited_revival; flat n-ary and/or nodes keep every child in roles/nnf/cond-cubes), keep solver-native modalias/packageand atoms free in revival checks, and cannot promote pure condition atoms to installable or condition-only dead atoms to revival candidates (component availability and revival eligibility are both capped at the whole entry's -- available_cap, revival_cap and inherited_revival -- preserving the counted-superset invariant, and guard-cut plan revival-satisfiability is capped likewise), an available shared guard is cut with exact CEGIS verification of the counted superset, CEGIS and the variable-search record shrink revival sets to subset-minimal sets by SAT before counting or blocking (greedy single-atom deletion kept jointly-inessential atoms: ((dead0 and ((not dead1 and not dead2) or (dead1 and dead2))) if foo) counted all three although the only minimal set is {dead0}), essentiality blocking must add a new clause each round or fail closed (dedup of a repeated shrunk clause is not progress), and CEGIS round exhaustion fails closed instead of restarting a candidate. Superseded historical rules (not operative): the r28 subset-stealing rule requiring only a both-polarity outside atom (replaced at r29 by the every-subset-branch rule above), the r28 six-condition-atom-only connected candidate sets (replaced at r29 by three-to-six), the r27 subset-stealing narrowing phrasing, pre-r31 CEGIS single-deletion essentiality, pre-r31 partition-subset ordering by dead-containing/candidate-set size before subset size, pre-r31 invariant split rejection without live-cube containment, pre-r32 greedy single-deletion revival shrink in CEGIS/record, and pre-r32 guard-cut revival promotion of condition-only dead atoms, and pre-r33 guard-cut revival erasure without inherited_revival. Census conditional 4/15,746, genuine 733/15,746,
strict 691, pilot 4/36, main 7/240, F 1,173; Packman
sensitivity 719/15,746.
