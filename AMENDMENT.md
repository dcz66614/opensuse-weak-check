# Amendments

None to protocol/estimand/gate after preregistration
(2026-12-29T14:57Z). Establishment replaced the pilot's eval()-based
evaluator with a recursive-descent parser (same semantics); CLI
reproduced the pilot/main counts exactly, guarded by scripts/verify.py.

r1 review corrections (2026-12-29, semantics bugs, estimand unchanged):
1. `A if B` was approximated as AND. That is stricter than implication
   B -> A (conservative toward UNSAT, inflating F), opposite to the
   protocol's stated direction. Now implication; `A if B else C`
   conditional. Dead plain targets in triggered branches are reported
   as conditional rot (4 census declarants), outside the headline.
2. `A unless B` was unimplemented and fell into the malformed
   fallback. Now (not B) -> A.
3. Version constraints inside rich expressions (`(foo = 7.1 and bar)`,
   `(foo >= 1 with bar < 2)`) broke parsing into the same fallback,
   masking dead atoms. Comparator+version tokens are stripped
   (versions ignored for existence, per protocol).
4. `libfoo.so.1()(64bit)` split into `libfoo.so.1()` + `(64bit)`; the
   dead plain atom `64bit` counted genuine. Capability suffixes are
   now single atoms and soname classification precedes paren.
Effect: pilot 4/36 and main 7/240 unchanged; census F 1,180 -> 1,173,
genuine 741 -> 733, strict 692 unchanged, hard plain census 15 -> 2.
External-repo (Packman) audit added as sensitivity only.

r2 review corrections (2026-12-29, estimand/headline unchanged):
1. Conditional rot counted dead plain atoms masked by a live OR
   alternative in the triggered branch. Now the branch must itself
   be unsatisfiable. Census conditional unchanged (4).
2. `A unless B else C` was unimplemented (malformed fallback). Now
   B -> C else A. Zero occurrences in frame (`unless` total 3).
3. Unspaced version markers (`foo>=1.0`) became part of the atom.
   Comparator+version now stripped spaced or unspaced. Zero
   occurrences in frame; masked/version-marker sensitivity added:
   2/1,498 genuine entries have no single pivotal dead plain atom
   (the 732 sensitivity claimed here was wrong; corrected r6:
   pantheon-sideload is joint-plain, suse-prime also directly
   Recommends nvidia_driver).
4. Taxonomy lumped modalias/packageand triggers into "namespace".
   Split: modalias 8,015/121, packageand 263/240, namespace 80/49,
   paren-capability 58/54 (atoms/declarants).
5. Per-field genuine rates added (Recommends 408/3,144 vs
   Supplements 54/6,565); pooled census diluted the forward-field
   concentration.
6. Hard plain-dead examples named: both are the intentional
   `this-is-only-for-build-envs` sentinel; apparent hard rot 0.
7. kinit pilot case audited (no package/Provide; blanket
   weakremover only); pilot excluding it is 3/36, still at gate.
8. Wilson cluster caveat: declarants share dead atoms (126/1,202
   shared, top x87); intervals understate uncertainty.
9. Rot framing: dead-name rate is an upper bound on unintentional
   rot, with category taxonomy in TAXONOMY_AUDIT.md. Conditional
   trigger reachability caveated (2/4 product/version-gated).
10. tests/test_cli.py now includes a synthetic end-to-end CLI test
    (48 tests total).

r3 review corrections (2026-12-29, estimand/headline unchanged):
1. kinit/weakremover: weakremover(X) on *-release is the product
   droplist (67,043 names), not blanket cover. kinit intentionally
   dropped; census droplist sensitivity 634/15,746 (99 only-droplist
   declarants, 248 atoms/144 declarants any).
2. patterns/product: product(openSUSE) is provided in frame, so
   patterns-base-base conditional trigger is reachable; conditional
   4 is an upper bound with >=3 name-reachable. Patterns audit:
   70/149 eligible patterns genuine, 507 atoms; non-pattern
   663/15,597.
3. Namespace docs/code consistency: one namespace kind for all
   capability namespaces (colon or not); taxonomy namespace
   139/102, paren-capability kind removed.
4. Wilson in paper abstract for pilot and main; census exact, no
   interval; cluster caveat in abstract.
5. Taxonomy categories quantified in CLI/summary/verify: cupy
   2/8/8/6, sphinx 24/78/46/24 (x22 each, not x19), -32bit
   246/259/26/24 (distinct/occurrences/declarants any/only).
6. SAT guard/comparator truncation: exact backtracking SAT (no
   >16-atom bool(live) guard, malformed fails closed); comparator
   stripping only at paren depth 0 with version-like RHS
   (foo(bar>=1) not truncated); capability suffix attached
   (user(nobody)-32bit single namespace atom, no plain -32bit leak).
   Headline unchanged: pilot 4/36, main 7/240, census 733/15,746.
   Tests 51.

r4 review corrections (2026-12-29, estimand/headline unchanged):
1. Droplist framing reversed: a weak dep on a weakremover droplist
   name is confirmed stale rot (official removal, reference never
   cleaned), not a sensitivity subtraction. The 634/15,746 figure
   is withdrawn; 99 only-droplist declarants are a confirmed-rot
   subset of the 733 upper bound, kinit included in pilot 4/36.
2. cupy category: GPU-optional weak deps (field split corrected
   r5: 4 Suggests + 4 Recommends), unresolved external-CUDA
   category; excluding cupy-only declarants census 727/15,746,
   pilot 3/36 (uproot retains dead hist).
3. Wilson intervals labelled 95% everywhere (genuine_wilson_95).
4. Sphinx/cupy segment filters: pocketsphinx excluded,
   Sphinx-doc-man included; sphinx totals coincidentally unchanged
   24/78/46/24, cupy unchanged 2/8/8/6.
5. eval single live atom: (foo)/foo>=1.0 with live foo was dead.
6. Comparator empty/non-numeric RHS (foo>=, foo=de) stripped at
   depth 0; bare spaced comparator fails closed, never eats the
   next operator.
7. Conditional sat guard: already-unsatisfiable entries are
   headline F, not also conditional rot.
8. Dead-list truncation: genuine_atoms_distinct computed from full
   classification, not dead[:10] summary rows (pilot max 463).
   Headline unchanged: pilot 4/36, main 7/240, census 733/15,746.
   Tests 55.

r5 review corrections (2026-12-29, CONDITIONAL PASS conditions,
estimand/headline unchanged):
1. Parser fail-closed H1-H4: no single-atom shortcut (unbalanced
   parentheses around one atom fail closed); leading/operator-
   adjacent spaced comparator never eats the following atom;
   comparator residue (bare/double comparator, stranded version
   token) is malformed and never a dead plain atom; empty
   expression fails closed.
2. cupy docs: 8 declarants are 4 Suggests + 4 Recommends
   (awkward/pyqtgraph Recommend), not all Suggests.
3. Conditional masked check is per atom: masked dead inside an
   otherwise unsatisfiable branch excluded, jointly dead atoms
   both count. Census conditional unchanged (4).
4. summary.json now ships genuine_declarants (733) and
   conditional_declarants (4) lists, verify-checked for equality.
5. Conditional wording: 4 disjoint from genuine 733 (union 737);
   reachability wording corrected at r7 to all 4 name-reachable,
   exactly 3 version-reachable; python314-urllib3 version
   gate does not fire here (frame 3.14.11), not "may not fire".
   Headline unchanged: pilot 4/36, main 7/240, census 733/15,746.
   Tests 57.

r6 review corrections (2026-12-29, estimand/headline unchanged):
1. Comparator leaks: comparator-like residue (==, <>, !, ~>, split
   > =, attached ==1/>=1 after an operator, foo>=1<2, foo<>bar)
   fails closed and neither the residue nor the stranded
   atom/version token after it (or a juxtaposed atom after a
   stripped version constraint) leaks as a dead plain atom. A real
   dead atom before the residue is kept; foo >=1.0 / (foo)>=1.0
   are valid version constraints. Zero occurrences in frame.
2. cupy docs grep: historical r4 wording "GPU-optional Suggests"
   annotated with the r5 field split (4 Suggests + 4 Recommends:
   awkward/pyqtgraph Recommend, dask-image/uproot Suggest);
   verify.py now greps docs for the split and stale phrases.
3. Masked suse-prime/pantheon: the 732/15,746 sensitivity is
   withdrawn. pantheon-sideload is joint-plain (both atoms dead,
   jointly pivotal); suse-prime's Supplements entry is
   non-plain-masked but it also directly Recommends
   nvidia_driver, so no declarant is genuine only via a
   non-plain-masked entry (masked_genuine now splits
   joint_plain_entries=1, nonplain_masked_entries=1,
   declarants_only_nonplain_masked=0).
4. Conditional OR-branch regression: minimal-subset masking
   replaces the r5 per-atom test, which masked every dead OR
   alternative by assuming all other dead atoms live.
   (dead or dead2) if/unless/else counts both; (dead or foo)
   still masked; (dead or modalias(x)) masked, (dead and
   modalias(x)) counts dead. Census conditional unchanged (4).
   Headline unchanged: pilot 4/36, main 7/240, census 733/15,746.
   Tests 59.

r7 review corrections (2026-12-29, estimand/headline unchanged):
1. Chained comparator: a second comparator after a stripped
   version constraint (foo >= 1 <= 2 in any spacing, including
   ((foo >= 1) <= 2)) is residue and fails closed; only the first
   comparator+version is stripped. A real dead atom before the
   residue is kept. Zero occurrences in frame.
2. Conditional shared/nested: masked checks are context-aware.
   Shared atoms are judged under the trigger value
   (((dead or not foo) if foo) counts, ((dead and not foo) if foo)
   does not; else-branch mirror counts), nested conditionals
   inherit outer trigger constraints, AND/OR siblings constrain
   the traced scenario, and negated/condition-position dead atoms
   are not conditional targets. Census conditional unchanged (4).
3. Conditional wording: all 4 census declarants are
   name-reachable in this snapshot; exactly 3 are
   version-reachable (python314-urllib3's python314-base < 3.14
   gate does not fire against frame 3.14.11). Earlier "exactly 3
   name-reachable" wording in every doc is corrected.
4. cupy docs grep (all docs): cupy is an unresolved external-CUDA
   category, not recognisable or renamed/removed rot on present
   evidence. The paper's "pilot genuine cases are recognisable
   rot" (which listed the cupy cases) and the taxonomy's
   renamed/removed cupy example are removed; verify.py greps for
   the stale phrases. Pilot excluding cupy-only declarants is
   3/36, still at gate; census sensitivity 727/15,746 unchanged.
   Headline unchanged: pilot 4/36, main 7/240, census 733/15,746.
   Tests 61.

r8-r9 review corrections (2026-12-29, estimand/headline unchanged):
r8: empty comparator RHS and attached ! residue fail closed;
boolean-group comparator is residue; shared trigger conjunction
and non-plain trigger reachability (modalias/packageand only).
r9: conditional collect is a two-assignment check sharing one
live/non-plain assignment -- context must hold in reality (shared
same-atom conjunction (dead if (dead and foo)) cannot fire, but
(dead if ((dead and foo) or bar)) counts via bar), branch must not
be reality-satisfiable under context (masked), and a minimal
revival set must make branch+context hold together (tautology
trigger counts only when genuinely required; (dead if not dead)
never counts). Spaced comparator RHS embedded residue
(foo >= 1<2) fails closed without leaks; mixed spacing foo>= 1 is
one valid constraint. Modalias docs clarified in RESULTS/paper/
BRIEF: excluded from genuine headline, solver-native reachable as
conditional trigger, unlike file/soname/namespace triggers.
Census conditional unchanged (4). Headline unchanged: pilot 4/36,
main 7/240, census 733/15,746. Tests 63.

r10 review corrections (2026-12-29, estimand/headline unchanged):
paper reproducibility was stale (62 tests, r1--r7); now 64 tests,
r1--r10, and verify.py guards the paper/RESULTS test count against
the live unittest count. Conditional: same-trigger duplicate
branches ((dead if foo) or/and (dead if foo)) count, and DeMorgan
writings ((not foo or dead), not (foo and not dead)) are the same
conditional as (dead if foo); a negated sibling still masks.
Packageand framing: 263 trigger entries, not dead atoms -- 212
all-components-live (reachable, not rot), 51 entries/declarants
dead-component (29 distinct, never fire); a packageand conditional
trigger/mask is reachable only when every component is live.
Genuine/strict framing: genuine is an upper bound on unintentional
plain-name rot and a lower bound on all dead-name rot; strict is
its direct non-rich subset (exact single-plain-atom definition in
code, census strict unchanged 692). Python flavor-split caveat:
260/733 genuine declarants are python313-/314- flavor copies
(382 atoms, 490 occurrences, deduped 599 declarant names), so the
declarant rate double-counts flavor pairs. Audits for packageand
and python_flavor ship in summary.json. Headline unchanged:
pilot 4/36, main 7/240, census 733/15,746, conditional 4. Tests 64.

r11 review corrections (2026-12-29, headline genuine unchanged):
conditional same-trigger conjunction ((dead1 if foo) and
(dead2 if foo)) counts both; live OR siblings mask in every
writing (OR-associativity invariance). Python flavor audit is
declarant-name based: 262/733 python313-/314- declarants (r10
260 was a dead-atom filter), deduped 603/15,073. is_strict_token
fails closed on comparator residue and the python3%{_pyalt}
macro literal: census strict 692 -> 691. Tests 66.

r12 review corrections (2026-12-29, headline genuine unchanged):
conditional detection rewritten as a root-pivotal witness
(trigger holds in reality and revival, root False in reality /
True after minimal revival, no subset of available positive
alternatives installs instead under the trigger). Fixes
tautology self-masking ((dead if foo) or ((dead or foo) if bar)
no longer counts), compound DeMorgan conditions
((not foo and not bar) or dead counts), without/not siblings
blocking via forced-available atoms, root-wide sibling search,
and OR/ite conditional siblings counting jointly while live
alternatives mask. RESULTS/TAXONOMY line-20 broken sentences
restored. Strict macro-literal exclusion disclosed everywhere
(qbittorrent python3%{_pyalt}, strict 692 -> 691). Python
flavor dedup now always quoted with denominator and ratio
(603/15,073, 4.0%, vs 733/15,746, 4.7%) and atom labels
corrected (380 distinct dead plain atoms carried by the 262
flavor declarants, 492 census-wide occurrences). Tests 67.

r13 (Gemini FAIL): conditional syntax invariance extended to DNF
ite expansion ((foo and dead) or ((not foo) and bar)) in either
OR order, OR commutativity of the negative condition side, and
negated-without DeMorgan (not (foo without dead)); top-level dead
atom alone remains headline, not conditional. Non-plain branch
spec aligned: only solver-native modalias / all-live packageand
free in branch, dead file/soname/namespace branch atoms false.
Paper LaTeX escape for python3%{_pyalt} underscore fixed.
RESULTS genuine-minus-strict wording corrected (rich-entry rot
plus the one macro-literal declarant). is_strict_token accepts
RPM ~ ^ version characters and !=, rejects rich keywords as
atoms. Tests 68.
r14 (Gemini FAIL): conditional rot rewritten as a semantic root
witness (no syntactic branch/trigger visit): minimal revival set,
entry false in reality and with every available alternative
installed (monotone all-installed masked check, replacing subset
enumeration), true after revival. Left/right-assoc multi-dead,
cross-if, negated-without, unless/unless-else, compound-condition
DNF, ite+positive and test_r9 tautology writings agree. is_strict
rejects != (not an RPM comparator; 0 occurrences in frame, census
unchanged: genuine 733, strict 691, conditional 4). Tests 69.

r15 (Gemini CONDITIONAL): roles syntax-dependence counterexamples
fixed -- available alternatives are live/native atoms with a
positive outside-condition occurrence even if also negative or
in a condition elsewhere (redundant (baz if foo) conjunct no
longer unmasks ((dead or foo) if bar); (foo if bar else
(dead or bar)) is masked by installing foo+bar); monotone
alternatives all-installed, mixed-role subset-checked exactly.
Role-changing rewrites disclosed as differing by design
((dead unless foo) counts, (foo or dead) masks). != fails
closed in the evaluator too, not only is_strict (0 entry
occurrences). packageand must be well-formed
packageand(comp(:comp)*); truncated/empty packageand( /
packageand() not reachable by vacuous all([]), audit counts
malformed as never-fire. envs3 pruning: non-candidate dead
plain atoms False in revival environment, simplified AST
(tautology/contradiction/absorption, also in eval_expr SAT),
trigger-first variable order, all-False revival pruned.
Paper section 2.2 rewritten to the semantic root witness
(was minimal-subset/two-assignment era); RESULTS r1-r15.
verify.py runs the unit tests, not only counts/greps them.
Census unchanged: genuine 733, strict 691, conditional 4.
Tests 70.

r16 (Gemini FAIL): search early-return witness recording fixed
(revival fully assigned; masked prune only once available
scenario atoms assigned/simplified away); else-branch ite DNF
role-normalised; tautology conjuncts simplify; modalias()
well-formed only; packageand audit same-source counts; empty
expressions fail closed. Tests 71.

r17 (Gemini CONDITIONAL): partition-DNF role normalisation
generalised -- compound conditions (DeMorgan disjunctive
conjunct), extra branch conjuncts, ternary/nested
decision-tree DNF; negated-without with compound/partition
conditions; tautology explosion via complementary factoring
in _simplify ((live and x) or (not live and x) == x) and
never branching on simplified-away scenario atoms. Docs
version r17 and invariance claim narrowed: only tested
role-preserving forms, arbitrary equivalent rewrites not
claimed invariant. Census unchanged: genuine 733, strict 691,
conditional 4. Tests 72.

r18 (Gemini CONDITIONAL): _ite_dnf hijack guard -- branch
conditions must form an exact partition (pairwise disjoint,
jointly exhaustive over condition atoms) and condition atoms
must not recur inside a branch rest; overlapping/incomplete
DNF is ordinary DNF with installable targets. Negated-without
condition forms tested. Revival variables ordered by
descending frequency, witness sets shrunk to minimal subsets,
search stops once every revival candidate is covered.
Verify stale guards updated (r17/72) and EXTERNAL_AUDIT
cross-checked against summary (conditional atoms, example
counts, sensitivity arithmetic). Census unchanged: genuine
733, strict 691, conditional 4. Tests 73.

r19-r20: coverage subset prune removed, freq-0 filter,
empty-rest hijack guard, two-layer partition DNF,
negated-without condition forms, verified coverage union,
all-installed masked prune, OR left-assoc partition subsets.
Tests 75.

r21 (Gemini FAIL): per-scenario minimal record (no global
subset suppression across scenarios; shrink to fixpoint
checked against installable alternatives), coexisting
witness explosion bounded by counted-union early-stop,
uncounted-subtree prune and cached all-installed prune,
shared-condition OR grouping by condition cube (jointly
exhaustive, overlap allowed) with targeted partition
subsets for wider ORs over 12 branches, negated-without
comp_or complementary disjunctions of literal conjunctions.
Census unchanged: genuine 733, strict 691, conditional 4.
Tests 76.

r22 (Gemini FAIL): trial_suffices fixes mixed alternatives
present in the scenario (cannot uninstall), early return
only when every revived atom counted in that scenario,
monotone substitution masked AST (dead pairs covered by
monotone alternatives vanish; masked explosion), >12-branch
partition subsets per candidate atom/pair (extras with own
both-polarity atoms no longer poison the targeted subset),
negated-without literal forms. Census unchanged: genuine
733, strict 691, conditional 4. Tests 77.

r23 (Gemini FAIL): mixed masked explosion fixed-point roles
(mixed alternatives positive-only in the masked AST promoted
to monotone iteratively), _ite_dnf strictly-nested-cube
hijack guard and >12-branch connected-component partition
subsets, negated-without AST node (without keeps target
role; not (cond without dead) counts), docs wording
(target, not condition, in without-position). Census
unchanged: genuine 733, strict 691, conditional 4.
Tests 78.

r24 (Gemini FAIL): mixed explosion branch specialization
(mixed available scenario atoms assigned before revival;
install/trial subset checks use specialized component SAT,
not free-atom subset enumeration), _ite_dnf equal-length
bypass (branch cube-set union inclusion guard) and 3D
graph >12-branch subsets (triple mention, component
unions, mention-contained subsets), without-flatten
branch conjunct expansion. Census unchanged: genuine
733, strict 691, conditional 4. Tests 79.

r25 (Gemini FAIL): mixed explosion atom-disjoint AND-component
decomposition (independent mixed-masked pairs decided locally,
pure-literal elimination in specialized SAT), _ite_dnf
distributive-split duplicate-rest hijack guard, >12-branch
four-condition-atom mention subsets with bridging extras,
compound without branch rhs negated in NNF shared by _ite_dnf
and the _roles candidate scan, docs patterns/sphinx units
(507 is declarant-atom pairs, not distinct atoms;
python313/314-sphinx x22 occurrences across 19 declarants
each). Census unchanged: genuine 733, strict 691,
conditional 4. Tests 80.

r26 (Gemini FAIL): component decomposition taken from the
NNF AST, not the simplified AST (a disjoint conjunct no
longer turns an observed unless-condition into a monotone
installable alternative), shared-guard explosion fixed
(coverage branches only on mentioned atoms with memoised
cube sets, guard indexed by mentioned atom, branch
condition cube cross product capped), distributive-split
guard generalised to three-way and compound same-rest
splits (cube-union invariance / overlapping-group
containment, rest normalised by simplification, subset
partitions rejected when an outside branch mentions a
dead plain rest atom), >16-candidate partition subsets
(candidate atom sets derived from branch mention sets,
largest subsets first), without branch rhs negated in
NNF and flattened into condition/rest conjuncts, docs
synced. Census unchanged: genuine 733, strict 691,
conditional 4. Tests 81.

r27 (Gemini FAIL): subset-stealing guard narrowed (outside
dead branch sharing no condition atom and at most one rest
atom no longer rejects a genuine partition), mixed
single-component shared-guard explosion fixed (unit
propagation, revival absence prune, OR-disjunct SAT),
cross-variable split and commutative-rest split guards,
>12-branch candidate truncation disclosed (derived atom
sets uncapped, exhaustive size-3/4 combinations only up
to 16 candidates), docs synced. Census unchanged:
genuine 733, strict 691, conditional 4. Tests 82.

r28 (Gemini FAIL): multi-mixed single-component explosion
fixed (eval_expr satisfiability by specialized SAT, not
free-atom backtracking; guard-cut decomposition fixing
non-available guard atoms into strictly smaller components
for large revival+mixed problems), _ite_dnf distributive-
split guard generalised to dead-rest groups (grouped by
dead atom set, within-branch compound splits and
live-conjunct rest variants included, multi-flip install
reachability) with the common-guard false negatives fixed
(fully expanded decision trees repeating live rests and
dead rests split with no live positive common literal
still count), subset-stealing guard requires a
both-polarity outside atom (dual-atom single-polarity
outside branches count), >16-candidate six-condition-atom
partitions tried as connected candidate atom sets, docs
caps corrected (mention-union derived sets capped at 200
sets / 8 atoms, connected sets capped at 800, not
uncapped), test_r28 assertions incl. timing. Census
unchanged: genuine 733, strict 691, conditional 4.
Tests 83.

r29 (Gemini FAIL): three severe guard-cut/_ite_dnf
regressions fixed (guard-cut components inherit the
whole entry's available substitutes instead of local
_roles() recompute erasing install eligibility;
component revival-SAT keeps solver-native
modalias/packageand atoms free instead of forcing
False; _ite_dnf split invariant requires the flipped
atom to occur in the dead branch group, so exact
decision trees count). Shared mixed guard single
connected component decides by available-guard cut
plus exact CEGIS verification of the counted superset
(shared install blocking clauses, subset-minimised
counterexamples, guard-assignment preference hints);
>16-candidate connected candidate sets record three
and four atoms as well as five/six (800 per size);
subset-stealing guard requires the both-polarity atom
in every subset branch; rest_group_key keeps native
atoms free and in the group key. Best-package
selection uses full RPM EVR comparison (epoch +
rpmvercmp; same selection as string comparison on
every (name, arch) in the frame). python_flavor
declarants_only is now the 254 flavor declarants
carrying only flavor-named dead atoms, not a copy of
declarants_any=262. Dead code removed (_eval, unused
free lists, _can_be value parameter). Census
unchanged: genuine 733, strict 691, conditional 4.
Tests 84.

r31 (Gemini r30 FAIL): CEGIS shrinks model revival sets
to a minimal set before counting/blocking (negative
revival atoms no longer make non-minimal atoms
essential) and round exhaustion fails closed instead
of restarting the same candidate; guard-cut component
availability is capped at the whole entry's so folding
cannot promote pure condition atoms to installable
(counted-superset invariant restored); _ite_dnf
invariant split evidence requires the live cube to be
contained in the dead-group union, so exact decision
trees sharing a secondary variable count;
partition subsets are tried largest first (subset size
primary); connected candidate sets are recorded once
per earliest seed so cross-seed duplicates do not
consume the 800/32,000 caps; BRIEF/TAXONOMY historical
rules reconciled with superseded rules marked not
operative; test_r31 and verify assertions anchored to
each fix. Census unchanged: genuine 733/15,746,
strict 691, conditional 4, union 737, pilot 4/36,
main 7/240, F 1,173. Tests 85, verify 745/745.

r32 (Gemini r31 FAIL): CEGIS and record shrink revival
sets to subset-minimal sets by SAT (_subset_minimal_
revival: proper-subset SAT rounds), not greedy
single-atom deletion -- ((dead0 and ((not dead1 and
not dead2) or (dead1 and dead2))) if foo) counted all
three although the only minimal set is {dead0};
guard-cut revival_cap caps component revival
eligibility at the whole entry's (and plan revival-
satisfiability likewise), so (not bar unless dead0)
plus 24 mixed pairs no longer promotes condition-only
dead0 under bar; essentiality blocking dedups exact
shrunk/model sets and must add a new clause each round
or fail closed (repeated-clause dedup is not progress);
BRIEF/TAXONOMY/README/RESULTS/paper updated to r32
with greedy-shrink and revival-promotion rules marked
superseded; test_r32 and verify assertions anchored to
each fix. Census unchanged: genuine 733/15,746,
strict 691, conditional 4, union 737, pilot 4/36,
main 7/240, F 1,173. Tests 86, verify 786/786.

## r33
Guard-cut inherited_revival (symmetric to inherited_available):
folding could erase whole-entry revival eligibility inside a
component; root cause was flat n-ary and/or nodes from
disjoint/guard-cut decomposition losing children past the
second in _roles/_nnf/_cond_cubes (k=24 form counted only
dead0..dead2 before, all 27 atoms after; DPLL also returned
bogus models when only Tseitin variables remained in
unsatisfied clauses). Component revival set now inherits the whole
entry's, still bounded by revival_cap. CEGIS-entry, disjoint-AND
and essentiality tests are behavioural (spies), not source-only.
Python flavor dedup key is (flavor-normalised name, arch):
eligible deduped 15,073 -> 15,074, genuine deduped 603 unchanged.
Tests 87/87. Census unchanged: genuine 733/15,746, strict 691,
conditional 4, union 737, pilot 4/36, main 7/240, F 1,173.

## r34
Gemini r33 REVISE: paper.tex superseded sentence had an
unescaped underscore (inherited_revival) breaking LaTeX;
escaped, with verify + test_r34 guards against any
unescaped underscore in paper.tex. Prompt attachment list
now states 10 attachments sent (BRIEF.md inline only,
10-attachment cap) instead of listing 11. Negative
inherited_revival coverage added (cap without inheritance
does not count the condition-only atom). Tests 88/88.
Census unchanged: genuine 733/15,746, strict 691,
conditional 4, union 737, pilot 4/36, main 7/240, F 1,173.
