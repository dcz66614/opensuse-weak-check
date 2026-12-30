# P196 brief — openSUSE weak-dependency dead names

Mechanism: libzypp weak deps never fail installation when the target
name no longer exists; renamed/removed targets silently stop firing.
Distinct from P195 Fedora Enhances/Supplements NO-GO (2/36): P196 is a
fresh preregistered pilot widened to all four weak fields on openSUSE.
"Genuine" = dead plain name vs default repos: an upper bound on
unintentional rot (external-repo, other-product, versioned-name,
legacy-name and unresolved external-CUDA cupy cases included; cupy
is not recognisable/renamed rot on present evidence; sensitivities
in RESULTS.md).

Frozen frame: Tumbleweed 20261227 oss+non-oss primary metadata
(SHA256 in RESULTS.md), universe 599,458 names+Provides, eligible
15,746 declarants. Estimand per PROTOCOL.md (rich-dep aware,
versions ignored; genuine = dead plain name only).

Pilot genuine-F 4/36 (Wilson 95% 4.4-25.3%), gate >=3/36 GO.
kinit is on the release weakremover droplist: the removal is
official, the weak reference was never cleaned — confirmed rot,
not a sensitivity subtraction. Census confirmed-rot subset:
99 only-droplist declarants (144 any-droplist).
Main240 genuine-F 7/240 (2.9%, Wilson 95% 1.4-5.9%). Wilson 95%
intervals
ignore declarant clustering on shared dead atoms (census top atom
x87 declarants), so they understate generalisation uncertainty.
Census genuine 733/15,746 (4.7%), strict 691/15,746, F 1,173/15,746.
Per-field genuine declarants: Recommends 408/3,144 (13.0%),
Suggests 291/6,204 (4.7%), Enhances 3/468, Supplements 54/6,565 —
rot is a forward-field phenomenon.
Modalias (8,015 atoms/121 declarants) and packageand (263 entries/
240 declarants) Supplements triggers are solver-native and excluded
from the genuine headline by design; never quote raw F without that
exclusion. Packageand is not a dead atom: 212/263 entries have
every component live (reachable, not rot), 51 entries from 51 declarants have a
dead component and can never fire (trigger rot, excluded from
genuine and conditional). A modalias trigger is solver-native
reachable for conditional rot; a packageand trigger only when
every component is live; dead file/soname/namespace triggers are
not. Genuine is an upper bound on unintentional plain-name rot, a
lower bound on all dead-name rot; strict 691 is its direct
non-rich subset (excluding the one macro-literal genuine
declarant qbittorrent, `python3%{_pyalt}`). Python flavor-split:
262/733 genuine declarants are python313-/314- flavor copies (254 only flavor-named dead atoms);
deduped 603/15,074 (4.0%) vs headline 733/15,746 (4.7%), so the
declarant rate double-counts flavor pairs. Namespace atoms
(139/102) are ordinary capability namespaces, one kind colon or not.
Patterns declarants: 70/149 genuine, 507 declarant-atom pairs (not distinct atoms); non-pattern genuine
663/15,597. Categories: cupy 8 declarants (6 only; GPU-optional, 4 Suggests +
4 Recommends,
unresolved external-CUDA category, census sensitivity excluding
cupy-only 727/15,746), sphinx 46 (segment filter: pocketsphinx
excluded, Sphinx-doc-man included), -32bit 246
atoms but only 26 declarants.
Hard plain-name dead census 2/15,746, both the intentional
`this-is-only-for-build-envs` sentinel (apparent hard rot 0).
Conditional rot (dead plain target in triggered if/unless/else
branch, live-masked alternatives excluded by the semantic
root witness; dead OR alternatives count): 4/15,746 census
upper bound, disjoint from genuine 733 (union 737); all 4
name-reachable in snapshot, exactly 3 version-reachable
(python314 version gate does not fire)
(frame 3.14.11), 0 pilot/main, separate.
Packman audit: 14/733 genuine declarants fully explained;
sensitivity 719/15,746 (4.6%). See RESULTS.md/EXTERNAL_AUDIT.json.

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
