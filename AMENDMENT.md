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
