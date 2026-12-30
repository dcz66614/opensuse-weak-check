# opensuse-weak-check

Measures dead weak-dependency names (`Recommends`/`Suggests`/
`Enhances`/`Supplements`) in frozen openSUSE Tumbleweed primary
metadata: plain package names that resolve to nothing in the
oss+non-oss universe, so the recommended/supplemental package
silently never arrives. Dead-name rate is an upper bound on
unintentional rot; see RESULTS.md for category sensitivities.

Pilot genuine-F **4/36** (Wilson 95% 4.4-25.3%; kinit is on the
release weakremover droplist — a confirmed stale reference, not an
exclusion), main genuine-F **7/240** (Wilson 95% 1.4-5.9%),
census genuine **733/15,746 (4.7%)**, strict 691/15,746,
raw F 1,173/15,746. Per-field genuine declarants: Recommends
408/3,144 (13.0%), Suggests 291/6,204, Enhances 3/468,
Supplements 54/6,565. Hard-Requires plain-name dead census
2/15,746 (both the intentional `this-is-only-for-build-envs`
sentinel) for contrast. Modalias (8,015 atoms) and packageand
(263 trigger entries: 212 all-components-live/reachable, 51
dead-component/never-fire) Supplements triggers are solver-native
and excluded from genuine. Genuine is an upper bound on
unintentional plain-name rot, a lower bound on all dead-name rot;
strict is its direct non-rich subset. Python flavor-split:
262/733 genuine declarants are flavor copies (254 only flavor-named dead atoms) (deduped
603/15,074, 4.0%, vs headline 733/15,746, 4.7%). Strict excludes
the one macro-literal genuine declarant (qbittorrent,
`python3%{_pyalt}`).

Run: `python3 src/opensuse_weak_check.py raw`
Verify: `python3 scripts/verify.py` · Tests:
`python3 -m unittest discover -s tests`
Conditional rot 4/15,746 census upper bound, disjoint from
genuine (union 737; all 4 name-reachable, exactly 3
version-reachable in snapshot); Packman-fully-explained 14/733,
sensitivity 719/15,746. Cupy (8 declarants, 6 only) is an
unresolved external-CUDA category, not recognisable/renamed rot;
excluding cupy-only declarants census genuine is 727/15,746.
See RESULTS.md, TAXONOMY_AUDIT.md, PROTOCOL.md, BRIEF.md,
EXTERNAL_AUDIT.json.
Pre-review staging, not a passed release.

Conditional rot (r33) is a semantic root witness: minimal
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
