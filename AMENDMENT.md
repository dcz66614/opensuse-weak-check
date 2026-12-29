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
   2/1,498 genuine entries have no single pivotal dead plain atom,
   1 declarant (suse-prime, modalias + nvidia_driver version
   marker) genuine only that way (732 sensitivity).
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
