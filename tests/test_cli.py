import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from opensuse_weak_check import evr_cmp, is_strict_token  # noqa: E402
from weak_lib import (eval_expr, atom_kind, is_plain,  # noqa: E402
                      conditional_dead_plain, parts_of,
                      packageand_components)

U = {'foo', 'bar', 'baz', 'foo(x86-64)', '/usr/bin/foo', 'pattern:base',
     'libfoo.so.1()(64bit)', 'modalias(pci:v0000)'}


class EvalTest(unittest.TestCase):
    def sat(self, expr):
        return eval_expr(expr, U)[0]

    def test_live_plain(self):
        self.assertTrue(self.sat('foo'))

    def test_dead_plain(self):
        sat, dead, live = eval_expr('deadpkg', U)
        self.assertFalse(sat)
        self.assertEqual(dead, ['deadpkg'])

    def test_and_dead(self):
        self.assertFalse(self.sat('(foo and deadpkg)'))

    def test_or_masked(self):
        self.assertTrue(self.sat('(foo or deadpkg)'))

    def test_without_dead(self):
        self.assertTrue(self.sat('(foo without deadpkg)'))

    def test_with_dead(self):
        self.assertFalse(self.sat('(foo with deadpkg)'))

    def test_nested_and_dead(self):
        self.assertFalse(self.sat('((foo or bar) and deadpkg)'))

    def test_nested_or_masked(self):
        self.assertTrue(self.sat('((foo or deadpkg) and bar)'))

    def test_arch_capability(self):
        self.assertTrue(self.sat('foo(x86-64)'))

    def test_file_path_live(self):
        self.assertTrue(self.sat('/usr/bin/foo'))

    def test_file_path_dead(self):
        self.assertFalse(self.sat('/usr/bin/dead'))

    def test_namespace_live(self):
        self.assertTrue(self.sat('pattern:base'))

    def test_namespace_dead(self):
        self.assertFalse(self.sat('pattern:dead'))

    def test_soname_live(self):
        self.assertTrue(self.sat('libfoo.so.1()(64bit)'))

    def test_if_else(self):
        self.assertTrue(self.sat('(foo if bar else deadpkg)'))

    def test_not_dead(self):
        self.assertTrue(self.sat('(not deadpkg)'))

    def test_modalias_live(self):
        self.assertTrue(self.sat('modalias(pci:v0000)'))

    def test_packageand_dead_plain(self):
        # packageand(...) is one atom in primary metadata form only when
        # written without spaces; spaced rich form evaluates atoms.
        self.assertFalse(self.sat('(foo and deadpkg and bar)'))

    def test_precedence_or_and(self):
        # or binds looser than and: foo or (dead and dead2) is sat.
        self.assertTrue(self.sat('(foo or deadpkg and dead2)'))

    def test_if_dead_target_live_cond_sat_but_conditional(self):
        # A if B is implication: avoid B and the entry is satisfiable,
        # but dead A is conditional rot when B is present.
        self.assertTrue(self.sat('(deadpkg if foo)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg if foo)', U), ['deadpkg'])

    def test_if_live_target_dead_cond_no_rot(self):
        # Dead condition never triggers; live target is not rot.
        self.assertTrue(self.sat('(foo if deadpkg)'))
        self.assertEqual(conditional_dead_plain('(foo if deadpkg)', U), [])

    def test_if_both_dead_no_conditional(self):
        self.assertTrue(self.sat('(deadpkg if alsodead)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg if alsodead)', U), [])

    def test_if_else_dead_alt_conditional(self):
        self.assertTrue(self.sat('(foo if bar else deadpkg)'))
        self.assertEqual(
            conditional_dead_plain('(foo if bar else deadpkg)', U),
            ['deadpkg'])

    def test_unless_live_cond_masks_dead_target_sat(self):
        self.assertTrue(self.sat('(deadpkg unless foo)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg unless foo)', U), ['deadpkg'])

    def test_unless_both_dead_unsat(self):
        self.assertFalse(self.sat('(deadpkg unless alsodead)'))

    def test_unless_live_target(self):
        self.assertTrue(self.sat('(foo unless deadpkg)'))

    def test_versioned_rich_eq_dead_masked_no_longer(self):
        # (live = ver and dead) must not fall into malformed fallback.
        self.assertFalse(self.sat('(foo = 7.1 and deadpkg)'))
        sat, dead, live = eval_expr('(foo = 7.1 and deadpkg)', U)
        self.assertEqual(dead, ['deadpkg'])

    def test_versioned_rich_ge_lt_with(self):
        self.assertTrue(self.sat('(foo >= 2.6.0 with foo < 22)'))
        self.assertFalse(self.sat('(foo >= 1 with deadpkg < 2)'))

    def test_versioned_rich_if(self):
        self.assertTrue(self.sat('(deadpkg >= 3.6 if foo < 3.8)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg >= 3.6 if foo < 3.8)', U),
            ['deadpkg'])

    def test_soname64_single_atom_dead_not_genuine(self):
        sat, dead, live = eval_expr('libyaml-cpp.so.0.8()(64bit)', U)
        self.assertFalse(sat)
        self.assertEqual(dead, ['libyaml-cpp.so.0.8()(64bit)'])
        self.assertEqual(atom_kind(dead[0]), 'soname')
        self.assertFalse(is_plain(dead[0]))

    def test_soname64_live(self):
        self.assertTrue(self.sat('libfoo.so.1()(64bit)'))

    def test_capability_suffix_single_atom(self):
        self.assertEqual(parts_of('(foo(x86-64) and bar)'),
                         ['(', 'foo(x86-64)', 'and', 'bar', ')'])

    def test_unless_else_dead_alt_conditional(self):
        # A unless B else C: B -> C, (not B) -> A.
        self.assertTrue(self.sat('(foo unless bar else deadpkg)'))
        self.assertEqual(
            conditional_dead_plain('(foo unless bar else deadpkg)', U),
            ['deadpkg'])
        self.assertTrue(self.sat('(deadpkg unless foo else bar)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg unless foo else bar)', U),
            ['deadpkg'])

    def test_unless_else_both_dead_unsat(self):
        self.assertFalse(self.sat('(deadpkg unless foo else alsodead)'))
        self.assertFalse(self.sat('(deadpkg unless deadcond else alsodead)'))

    def test_conditional_masked_by_live_alternative(self):
        # Dead atom masked by live OR alternative: nothing is lost
        # when the condition fires, so no conditional rot.
        self.assertEqual(
            conditional_dead_plain('((deadpkg or foo) if bar)', U), [])
        self.assertEqual(
            conditional_dead_plain('(foo if bar else (deadpkg or baz))', U),
            [])
        self.assertEqual(
            conditional_dead_plain(
                '((deadpkg or foo) unless bar else baz)', U), [])

    def test_conditional_unmasked_and_branch_counts(self):
        self.assertEqual(
            conditional_dead_plain('((deadpkg and foo) if bar)', U),
            ['deadpkg'])

    def test_unspaced_version_marker_stripped(self):
        self.assertEqual(parts_of('(foo>=1.0 and deadpkg<2)'),
                         ['(', 'foo', 'and', 'deadpkg', ')'])
        self.assertFalse(self.sat('(foo>=1.0 and deadpkg)'))
        self.assertTrue(self.sat('(deadpkg>=3.6 if foo<3.8)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg>=3.6 if foo<3.8)', U),
            ['deadpkg'])
        sat, dead, live = eval_expr('deadpkg=7.1', U)
        self.assertEqual(dead, ['deadpkg'])

    def test_malformed_fails_closed(self):
        # r3: malformed must not mask dead atoms behind a live atom.
        self.assertFalse(self.sat('(foo and'))

    def test_wide_expression_exact_no_sat_guard(self):
        # r3: no >16-atom guard returning bool(live).
        wide_and = '(' + ' and '.join(
            ['foo'] + [f'dead{i}' for i in range(20)]) + ')'
        wide_or = '(' + ' or '.join(
            ['foo'] + [f'dead{i}' for i in range(20)]) + ')'
        self.assertFalse(self.sat(wide_and))
        self.assertTrue(self.sat(wide_or))
        self.assertEqual(
            conditional_dead_plain(
                '((' + ' and '.join(f'dead{i}' for i in range(20))
                + ') if foo)', U),
            [f'dead{i}' for i in range(20)])

    def test_capability_suffix_not_split(self):
        # user(nobody)-32bit is one namespace atom; -32bit must not
        # leak as a dead plain (genuine) atom.
        self.assertEqual(parts_of('user(nobody)-32bit'),
                         ['user(nobody)-32bit'])
        sat, dead, live = eval_expr('user(nobody)-32bit', U)
        self.assertFalse(sat)
        self.assertEqual(dead, ['user(nobody)-32bit'])
        self.assertFalse(is_plain(dead[0]))

    def test_comparator_inside_capability_not_truncated(self):
        # r3: comparator regex must not truncate foo(bar>=1) to foo(bar.
        self.assertEqual(parts_of('(foo(bar>=1) and deadpkg)'),
                         ['(', 'foo(bar>=1)', 'and', 'deadpkg', ')'])
        sat, dead, live = eval_expr('(foo(bar>=1) and deadpkg)', U)
        self.assertFalse(sat)
        self.assertIn('foo(bar>=1)', dead)
        self.assertEqual(atom_kind('foo(bar>=1)'), 'namespace')


    def test_single_live_atom_paren_and_version(self):
        # r4: (foo) / foo>=1.0 with live foo was returned dead.
        for expr in ('(foo)', 'foo>=1.0', 'foo >= 1.0', '((foo))'):
            sat, dead, live = eval_expr(expr, U)
            self.assertTrue(sat, expr)
            self.assertEqual(dead, [], expr)
            self.assertEqual(live, ['foo'], expr)
        self.assertFalse(self.sat('(deadpkg)'))
        self.assertFalse(self.sat('deadpkg>=1.0'))

    def test_comparator_empty_and_nonversion_rhs(self):
        # r8: empty RHS (foo>=) is residue and fails closed (r4
        # stripped it); non-numeric RHS (foo=de) still strips.
        self.assertEqual(parts_of('foo>='), ['foo', '>='])
        self.assertEqual(parts_of('foo=de'), ['foo'])
        self.assertFalse(self.sat('foo>='))
        sat, dead, live = eval_expr('deadpkg>=', U)
        self.assertEqual(dead, ['deadpkg'])

    def test_bare_spaced_comparator_fails_closed(self):
        # r4: comparator must not eat the following operator/atom.
        self.assertFalse(self.sat('(foo >= and bar)'))
        self.assertFalse(self.sat('foo >='))
        self.assertEqual(parts_of('(foo = x11 if bar)'),
                         ['(', 'foo', 'if', 'bar', ')'])
        self.assertEqual(parts_of('(foo >= and bar)'),
                         ['(', 'foo', '>=', 'and', 'bar', ')'])

    def test_conditional_sat_guard_no_double_count(self):
        # r4: already-unsatisfiable entry is headline F, not also
        # conditional rot.
        self.assertFalse(self.sat('(deadpkg unless alsodead)'))
        self.assertEqual(
            conditional_dead_plain('(deadpkg unless alsodead)', U), [])
        self.assertEqual(
            conditional_dead_plain(
                '((deadpkg if foo) and dead2)', U), [])
        self.assertEqual(
            conditional_dead_plain('(deadpkg if foo)', U), ['deadpkg'])


    def test_r5_parser_fail_closed_h1_h4(self):
        # H1 unbalanced parens around single live atom; H2 leading
        # comparator must not eat atom; H3 comparator residue is not
        # a dead plain atom; H4 empty/double-comparator malformed.
        for expr in ('(foo', 'foo)', '((foo)', '(foo))', '', '()',
                     '>= foo', 'foo >= >= 1', 'foo>=1.0>=2', '>=1.0'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
            self.assertNotIn('>=', dead, expr)
            self.assertFalse(any(is_plain(a) and a[0].isdigit()
                                 for a in dead), expr)
        self.assertEqual(eval_expr('deadpkg >=', U)[1], ['deadpkg'])
        # r6: stranded atom after residue is excluded entirely.
        self.assertEqual(eval_expr('>= foo', U)[2], [])

    def test_r5_conditional_masked_per_atom(self):
        # Masked dead inside unsat branch excluded; joint dead count.
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or foo) and dead2) if bar', U), ['dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and dead2) if bar)', U), ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or foo) and modalias(x)) if bar', U), [])

    def test_r6_comparator_residue_no_leaks(self):
        # Comparator-like residue (==, <>, !, ~>, split > =, attached
        # residue) fails closed; the stranded atom/version after it
        # and juxtaposed atoms never leak as dead plain atoms. A real
        # dead atom before the residue is kept.
        for expr in ('>= deadpkg', 'foo > = deadpkg', 'foo >= >= deadpkg',
                     'foo == 1', 'foo == deadpkg', 'foo <> 1',
                     'foo ! = 1', 'foo ~> 1', 'foo ===1', 'foo >>=1',
                     'foo<>deadpkg', 'foo >= (1)',
                     'foo >= (deadpkg and bar)', 'foo >=1 deadpkg',
                     'foo >= 1 deadpkg', 'foo deadpkg'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
            self.assertEqual(dead, [], expr)
        self.assertEqual(eval_expr('deadpkg>=1<2', U)[1], ['deadpkg'])
        self.assertEqual(eval_expr('foo>=1<2', U)[2], ['foo'])
        # Attached comparator+version after an atom is valid.
        for expr in ('foo >=1.0', '(foo)>=1.0', 'foo >=1.0 and bar'):
            self.assertTrue(self.sat(expr), expr)

    def test_r6_conditional_or_branch_counts_both(self):
        # Regression: r5 per-atom masking assumed all other dead
        # atoms live, so (dead or dead2) counted neither. Minimal
        # subsets count both OR alternatives and both AND atoms,
        # while a live alternative still masks.
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or dead2) if foo)', U), ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or dead2) and bar) if baz', U),
            ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or dead2) unless foo)', U), ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or dead2) if foo else bar)', U),
            ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or foo) if bar)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or modalias(x)) if foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and modalias(x)) if foo)', U), ['deadpkg'])

    def test_r7_chained_comparator_fails_closed(self):
        # A second comparator after a stripped version constraint is
        # chained residue in any spacing, including after a
        # parenthesised versioned atom; a real dead atom before it
        # is kept, the residue/version never leaks as dead plain.
        for expr in ('foo >= 1 <= 2', 'foo>=1 <= 2', 'foo >=1 <=2',
                     'foo >= 1 <=2', '(foo >= 1 < 2 and bar)',
                     '((foo >= 1) <= 2)', '(((foo>=1))<=2)',
                     'foo = 1 = 2'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
            self.assertEqual(dead, [], expr)
        self.assertEqual(eval_expr('deadpkg >= 1 <= 2', U)[1],
                         ['deadpkg'])
        # Single constraints, and separate atoms each constrained,
        # stay valid.
        for expr in ('foo >= 1', '(foo) >= 1', 'foo>=1',
                     'foo >= 1 and bar <= 2'):
            self.assertTrue(self.sat(expr), expr)

    def test_r7_conditional_shared_nested_context(self):
        # Shared atoms are judged under the trigger value.
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or not foo) if foo)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and not foo) if foo)', U), [])
        # r15: bar is both condition and else-branch target and
        # foo is the then-branch target; installing foo+bar
        # satisfies the entry, so deadpkg is masked (the old
        # cond-occurrence exclusion counted it).
        self.assertEqual(conditional_dead_plain(
            '(foo if bar else (deadpkg or bar))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and foo) unless foo)', U), [])
        # Nested conditionals inherit outer trigger constraints.
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) if bar)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if not foo) if foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) if not foo)', U), [])
        # Sibling context: AND sibling true, OR sibling false.
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) and not foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) or foo)', U), [])
        # r11: live OR sibling bar is available to install and
        # masks in every writing (OR-associativity invariance:
        # (deadpkg or bar or not foo) agrees).
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) or bar)', U), [])
        # Negated / condition-position dead atoms are not targets.
        self.assertEqual(conditional_dead_plain(
            '(not (deadpkg if foo))', U), [])
        self.assertEqual(conditional_dead_plain(
            '(foo if (deadpkg if bar))', U), [])

    def test_r8_residue_and_conditional_trigger(self):
        # Empty RHS / attached ! residue / boolean-group comparator
        # fail closed, no plain leaks, real dead atom kept.
        for expr in ('foo>=', 'foo>=!', 'foo!', '!foo', 'foo ! bar',
                     '(foo or bar) >= 1', '((foo and bar))>=1',
                     '(not foo) >= 1'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
            self.assertEqual(dead, [], expr)
        self.assertEqual(eval_expr('deadpkg!', U)[1], ['deadpkg'])
        for expr in ('foo>=1', '(foo) >= 1', '((foo))>=1'):
            self.assertTrue(self.sat(expr), expr)
        # Shared trigger conjunction: dead atom cannot revive to
        # fire its own trigger.
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if (deadpkg and foo))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or not foo) if (foo and bar))', U),
            ['deadpkg'])
        # Non-plain trigger: only solver-native modalias/packageand
        # dead triggers are reachable.
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if modalias(x))', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if packageand(foo:bar))', U), ['deadpkg'])
        for expr in ('(deadpkg if /usr/bin/dead)',
                     '(deadpkg if libdead.so.1)',
                     '(deadpkg if perl(Dead))'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)


    def test_r9_shared_tautology_neg_comparator_modalias(self):
        # Shared conjunction same atom: trigger reachable only via
        # an alternative live path, never by reviving the target.
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if ((deadpkg and foo) or bar))', U),
            ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or dead2) if ((deadpkg and foo) or bar))', U),
            ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and dead2) if (deadpkg and foo))', U), [])
        # Tautology trigger: headline-unsat alone, conditional only
        # in a genuinely required branch; negated self-implication
        # never counts (revival breaks its own trigger).
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if (foo or not foo))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if (foo or not foo)) or bar)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if not deadpkg) or foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and not foo) if (foo or deadpkg))', U), [])
        # Spaced comparator embedded residue fails closed, no leak;
        # mixed spacing foo>= 1 is one valid constraint.
        for expr in ('foo >= 1<2', 'foo>= 1<2', 'foo >= 1<=2',
                     'foo >= deadpkg<2', 'foo bar>= 1'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
            self.assertEqual(dead, [], expr)
        self.assertEqual(eval_expr('deadpkg >= 1<2', U)[1],
                         ['deadpkg'])
        for expr in ('foo>= 1', '(foo>= 1 and bar)', 'foo >= 1'):
            self.assertTrue(self.sat(expr), expr)
        # Modalias/packageand: excluded from genuine headline, but
        # solver-native reachable as conditional trigger; branch
        # modalias alternative still masks.
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if modalias(x))', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or modalias(x)) if foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and modalias(x)) if foo)', U), ['deadpkg'])

    def test_r10_same_trigger_demorgan_packageand(self):
        # Same-trigger duplicate branches count (or and and);
        # a negated sibling still masks.
        for expr in ('((deadpkg if foo) or (deadpkg if foo))',
                     '((deadpkg if foo) and (deadpkg if foo))',
                     '((deadpkg if foo) or (deadpkg if bar))',
                     'not (not (deadpkg if foo) and '
                     'not (deadpkg if foo))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        for expr in ('((deadpkg if foo) or (not deadpkg))',
                     '((deadpkg if foo) and '
                     '(not deadpkg or not foo))'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)
        # DeMorgan / implication writings are the same conditional.
        for expr in ('(not foo or deadpkg)', '(deadpkg or not foo)',
                     'not (foo and not deadpkg)',
                     '((not foo or deadpkg) or '
                     '(not foo or deadpkg))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        for expr in ('(foo or not deadpkg)',
                     'not (deadpkg and not foo)',
                     '(foo or deadpkg)'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)
        # Packageand is a conjunction trigger: reachable only
        # when every component is live, in context and as mask.
        self.assertEqual(packageand_components(
            'packageand(foo:bar)'), ['foo', 'bar'])
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if packageand(foo:bar))', U), ['deadpkg'])
        for expr in ('(deadpkg if packageand(foo:dead2))',
                     '(deadpkg if packageand(deadpkg:foo))'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or packageand(foo:dead2)) if bar)', U),
            ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or packageand(foo:baz)) if bar)', U), [])


    def test_r11_conditional_conjunction_associativity(self):
        # Same-trigger conjunction counts both targets.
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and (dead2 if foo))', U),
            ['dead1', 'dead2'])
        # OR writings agree: live sibling masks.
        for expr in ('((deadpkg if foo) or bar)',
                     '(deadpkg or bar or not foo)',
                     '((deadpkg or bar) or not foo)',
                     'not (foo and not deadpkg and not bar)'):
            self.assertEqual(conditional_dead_plain(expr, U), [], expr)
        # AND writings agree.
        for expr in ('((deadpkg if foo) and bar)',
                     '(bar and (not foo or deadpkg))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        # Tautology trigger alone is headline-unsat, not conditional.
        self.assertEqual(conditional_dead_plain(
            '(deadpkg if (foo or not foo))', U), [])

    def test_r12_root_pivotal_conditional(self):
        U = {'foo', 'bar', 'baz', 'qux'}  # qux live (r16: the
        # global U has no qux, so the else-ite case below was
        # silently testing a dead condition atom)
        # Tautology / self-masking writings never count.
        for expr in ('((deadpkg if foo) or ((deadpkg or foo) if bar))',
                     '((deadpkg or foo) if (bar or not bar))',
                     '(deadpkg or foo)',
                     '((deadpkg if foo) or (bar and baz))'):
            self.assertEqual(conditional_dead_plain(expr, U), [], expr)
        # Compound DeMorgan condition is the same conditional.
        for expr in ('not ((foo or bar) and not deadpkg)',
                     '((not foo and not bar) or deadpkg)',
                     'not (foo and (not deadpkg or bar))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        # without/not siblings do not block: the scenario leaves
        # the sibling atom absent, and installing it would not
        # satisfy the root entry.
        for expr in ('((deadpkg if foo) without bar)',
                     '((deadpkg if foo) and not bar)',
                     '(((deadpkg or bar) if foo) without bar)',
                     '((not foo or deadpkg) without bar)',
                     '((deadpkg if foo else baz) without bar)'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        # Sibling search is root-wide: an impossible sibling
        # trigger path does not block the other target, and a
        # negated sibling conditional is judged by the root.
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and (dead2 if bar) and not bar)', U),
            ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) and (not bar if baz))', U),
            ['deadpkg'])
        # OR/ite siblings: live alternative masks, conditional
        # alternatives count jointly.
        for expr in ('((deadpkg if foo else bar) or baz)',
                     '((foo if bar else deadpkg) or baz)',
                     '((deadpkg if foo else dead2) or bar)'):
            self.assertEqual(conditional_dead_plain(expr, U), [], expr)
        self.assertEqual(conditional_dead_plain(
            '((bar if foo else deadpkg) or '
            '(baz if qux else dead2))', U), ['deadpkg', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo else bar) or (dead2 if baz))', U),
            ['deadpkg', 'dead2'])

    def test_r13_syntax_invariance_and_strict(self):
        U = {'foo', 'bar', 'baz'}
        # ite DNF expansion == ite, either OR order
        for expr in ('(deadpkg if foo else bar)',
                     '((foo and deadpkg) or ((not foo) and bar))',
                     '((not foo and bar) or (foo and deadpkg))',
                     '((deadpkg and foo) or (bar and not foo))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        # OR commutativity of negative condition side; top atom
        for expr in ('(not foo or deadpkg)', '(deadpkg or not foo)',
                     'deadpkg if foo'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        self.assertEqual(conditional_dead_plain('deadpkg', U), [])
        self.assertEqual(conditional_dead_plain('(foo or deadpkg)', U), [])
        # negated without DeMorgan
        self.assertEqual(conditional_dead_plain(
            'not (foo without deadpkg)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            'not (deadpkg without foo)', U), [])
        # non-plain branch: native free, other dead non-plain False
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or modalias(x)) if foo)', U), [])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and modalias(x)) if foo)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or /usr/bin/x) if foo)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg and /usr/bin/x) if foo)', U), [])
        # is_strict ~ ^ valid; keywords never strict
        for tok in ('deadpkg >= 1~rc1', 'deadpkg >= 1^git1'):
            self.assertTrue(is_strict_token(tok), tok)
        for tok in ('and', 'or >= 1', 'if', 'without', 'not >= 1'):
            self.assertFalse(is_strict_token(tok), tok)

    def test_r14_semantic_syntax_invariance(self):
        U = {'foo', 'bar', 'baz', 'qux'}
        # Every equivalent writing, same answer: left/right
        # association multi-dead, cross-if, negated without,
        # unless/unless-else, compound-condition DNF, ite with
        # positive siblings (r14 semantic root witness; no
        # syntactic branch visit remains to disagree).
        pairs = [
            ('(((dead1 if foo) and (dead2 if foo)) and '
             '(dead3 if foo))',
             '((dead1 if foo) and ((dead2 if foo) and '
             '(dead3 if foo)))', ['dead1', 'dead2', 'dead3']),
            ('(((dead1 or dead2) or dead3) if foo)',
             '((dead1 or (dead2 or dead3)) if foo)',
             ['dead1', 'dead2', 'dead3']),
            ('((dead1 if foo) if bar)', '(dead1 if (foo and bar))',
             ['dead1']),
            ('not (foo without dead1)', '(dead1 if foo)',
             ['dead1']),
            ('not ((foo and bar) without (dead1 or dead2))',
             '((dead1 or dead2) if (foo and bar))',
             ['dead1', 'dead2']),
            ('(dead1 unless foo)', '(dead1 if not foo)',
             ['dead1']),
            ('(dead1 unless foo else bar)',
             '(bar if foo else dead1)', ['dead1']),
            ('((dead1 unless foo) unless bar)',
             '(dead1 unless (foo or bar))', ['dead1']),
            ('(((foo and bar) and dead1) or '
             '(not (foo and bar) and baz))',
             '(dead1 if (foo and bar) else baz)', ['dead1']),
            ('(((foo or bar) and dead1) or '
             '((not foo and not bar) and baz))',
             '(dead1 if (foo or bar) else baz)', ['dead1']),
            ('((foo and (dead1 and dead2)) or (not foo and baz))',
             '((dead1 and dead2) if foo else baz)',
             ['dead1', 'dead2']),
            ('((dead1 if foo else bar) and baz)',
             '(((foo and dead1) or (not foo and bar)) and baz)',
             ['dead1']),
            ('((dead1 if foo else bar) or baz)',
             '(((foo and dead1) or (not foo and bar)) or baz)', []),
            ('(foo and (dead1 if bar else baz))',
             '((foo and bar and dead1) or '
             '(foo and not bar and baz))', ['dead1']),
            # test_r9 family under the semantic witness:
            # tautology/self-masking still never counts.
            ('(dead1 if (foo or not foo))', 'dead1', []),
            ('((dead1 if foo) or ((dead1 or foo) if bar))',
             '((dead1 or foo) if (bar or not bar))', []),
        ]
        for a, b, want in pairs:
            self.assertEqual(conditional_dead_plain(a, U), want, a)
            self.assertEqual(conditional_dead_plain(b, U), want, b)
        # Masked check is monotone all-installed evaluation,
        # not subset enumeration: 30 live OR alternatives and
        # a 25-way live AND alternative decide immediately.
        live = [f'live{i}' for i in range(30)]
        U2 = set(live) | {'foo'}
        self.assertEqual(conditional_dead_plain(
            '((dead1 or ' + ' or '.join(live) + ') if foo)', U2),
            [])
        self.assertEqual(conditional_dead_plain(
            '((dead1 or (' + ' and '.join(live[:25]) +
            ')) if foo)', U2), [])
        # is_strict: != is not an RPM comparator, fail closed.
        for tok in ('deadpkg != 1', 'deadpkg!=1', 'deadpkg != 1.0'):
            self.assertFalse(is_strict_token(tok), tok)

    def test_r15_roles_neq_packageand_envs3(self):
        U = {'foo', 'bar', 'baz', 'qux'}
        # Roles: a redundant condition/negative occurrence of a
        # live alternative no longer unmasks it (mixed-role
        # subset installation check).
        for expr in ('((deadpkg or foo) if bar)',
                     '(((deadpkg or foo) if bar) and (baz if foo))',
                     '(((deadpkg or foo) if bar) and '
                     '(baz or not foo))',
                     '((deadpkg if bar) or foo)',
                     '(((deadpkg if bar) or foo) and (baz if foo))',
                     '((deadpkg or foo) and (baz or not foo))',
                     '(foo if bar else (deadpkg or bar))'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)
        # Role-changing rewrites differ by design, disclosed:
        # condition-only foo is not an installable target.
        for expr in ('(deadpkg unless foo)', '(deadpkg if not foo)'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['deadpkg'], expr)
        self.assertEqual(conditional_dead_plain(
            '(foo or deadpkg)', U), [])
        # != is not an RPM comparator anywhere: fail closed in
        # the evaluator too, no dead-plain leak from residue.
        for expr in ('foo!=1', 'foo != 1', '(foo != 1 and bar)',
                     '((deadpkg or foo!=1) if bar)'):
            sat, dead, live = eval_expr(expr, U)
            self.assertFalse(sat, expr)
        self.assertEqual(eval_expr('deadpkg!=1', U)[1], ['deadpkg'])
        self.assertEqual(eval_expr('foo != deadpkg', U)[1], [])
        # packageand must be well-formed: truncated/empty forms
        # are not solver-native reachable by vacuous all([]).
        for a in ('packageand(', 'packageand()', 'packageand(:)',
                  'packageand(foo:)', 'packageand(:foo)',
                  'packageand(foo)extra'):
            self.assertEqual(packageand_components(a), [], a)
            self.assertNotEqual(atom_kind(a), 'packageand', a)
        self.assertEqual(packageand_components(
            'packageand(foo)'), ['foo'])
        # Malformed packageand trigger is unreachable, and as a
        # branch alternative it does not mask.
        for expr in ('(deadpkg if packageand())',
                     '(deadpkg if packageand(foo:))'):
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or packageand()) if foo)', U), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg or packageand(foo:bar)) if baz)', U), [])
        # envs3 pruning: irrelevant tautology/contradiction
        # conjuncts and non-candidate dead atoms do not blow up
        # the search (25 live atoms decide immediately).
        live = [f'live{i}' for i in range(25)]
        U2 = set(live) | {'foo'}
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) and not dead2 and '
            + ' and '.join(f'({a} or not {a})' for a in live)
            + ')', U2), ['deadpkg'])
        self.assertEqual(conditional_dead_plain(
            '((deadpkg if foo) or '
            + ' or '.join(f'({a} and not {a})' for a in live)
            + ')', U2), ['deadpkg'])

    def test_r16_search_else_dnf_modalias_empty(self):
        U = {'foo', 'bar', 'baz', 'qux'}
        # Search early return: a partial-node witness must not
        # prune smaller/different minimal sets (random-search
        # counterexamples vs brute-force semantic definition).
        self.assertEqual(conditional_dead_plain(
            '(((qux if dead1) if (foo without dead2) else '
            '(bar without qux)) if baz else '
            '((dead1 or baz) if (baz if dead1)))', U), ['dead1'])
        # (A second random counterexample is now [] under the
        # r16 DNF-ite role normalisation below, brute-force
        # checked; not asserted as a witness.)
        # Else-branch ite == its DNF writing, either order:
        # the condition atom is observed, not installable.
        for expr in ('(bar if foo else dead1)',
                     '((foo and bar) or (not foo and dead1))',
                     '((not foo and dead1) or (foo and bar))',
                     '(dead1 if foo else bar)',
                     '((foo and dead1) or (not foo and bar))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Tautology scenario atoms do not explode the search:
        # 25 irrelevant live tautology conjuncts decide at once.
        live = [f'live{i}' for i in range(25)]
        U2 = set(live) | {'foo'}
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and '
            + ' and '.join(f'({a} or not {a})' for a in live)
            + ')', U2), ['dead1'])
        # modalias must be well-formed modalias(<nonempty>):
        # empty/truncated forms are not solver-native reachable
        # and do not mask as a branch alternative.
        for a in ('modalias()', 'modalias(', 'modalias(x)extra'):
            self.assertNotEqual(atom_kind(a), 'modalias', a)
        self.assertEqual(atom_kind('modalias(pci:v0000)'),
                         'modalias')
        self.assertEqual(conditional_dead_plain(
            '(dead1 if modalias())', U), [])
        self.assertEqual(conditional_dead_plain(
            '((dead1 or modalias()) if foo)', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((dead1 or modalias(pci:v0000)) if foo)', U), [])
        # Empty expression fails closed, no atoms leak.
        for expr in ('', '()', '   '):
            self.assertEqual(eval_expr(expr, U),
                             (False, [], []), expr)
            self.assertEqual(conditional_dead_plain(expr, U), [],
                             expr)

    def test_r17_compound_ternary_dnf_negated_without_tautology(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y'}
        # Compound-condition DNF == ite writing, both duals and
        # either OR order; extra branch conjuncts included.
        for expr in ('(baz if (foo and bar) else dead1)',
                     '(((foo and bar) and baz) or '
                     '((not foo or not bar) and dead1))',
                     '(((not foo or not bar) and dead1) or '
                     '(baz and foo and bar))',
                     '(baz if (foo or bar) else dead1)',
                     '(((foo or bar) and baz) or '
                     '(not foo and not bar and dead1))',
                     '((foo and baz) or (not foo and bar and dead1))',
                     '((foo and baz and x) or (not foo and dead1))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Ternary / nested decision-tree DNF == nested ite.
        for expr in ('(baz if foo else (qux if bar else dead1))',
                     '((foo and baz) or (not foo and bar and qux) '
                     'or (not foo and not bar and dead1))',
                     '((not foo and not bar and dead1) or '
                     '(foo and baz) or (bar and qux and not foo))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Negated-without: target in without-position, incl.
        # compound and partition-DNF conditions.
        for expr in ('not (foo without dead1)',
                     'not ((foo and bar) without dead1)',
                     'not (((foo and bar) or (not foo and baz)) '
                     'without dead1)'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Non-partition DNF is not normalised (narrow claim):
        # no complementary condition, live alternatives mask.
        self.assertEqual(conditional_dead_plain(
            '((foo and baz) or (bar and dead1))', U), [])
        self.assertEqual(conditional_dead_plain(
            '(foo or dead1)', U), [])
        # Tautology/factored conjuncts do not explode: each
        # ((live and x) or (not live and x)) equals x.
        live = [f'live{i}' for i in range(25)]
        U2 = set(live) | {'foo', 'x', 'y'}
        for conj in ('((%s and x) or (not %s and x))',
                     '((%s and x and y) or (not %s and x and y))',
                     '(%s or not %s)'):
            self.assertEqual(conditional_dead_plain(
                '((dead1 if foo) and '
                + ' and '.join(conj % (a, a) for a in live) + ')',
                U2), ['dead1'], conj)

    def test_r18_ite_hijack_negated_without_revival_freq(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y'}
        # _ite_dnf hijack guard: overlapping/incomplete DNF and
        # condition atoms reused in a branch rest are ordinary
        # DNF (installable targets), not ite writings; the
        # exact partitions still count.
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (not foo and bar) or '
            '(foo and baz))', U), [])
        for expr in ('(dead1 if foo else bar)',
                     '((foo and dead1) or (not foo and bar))',
                     '(((foo and bar) and baz) or '
                     '((not foo or not bar) and dead1))',
                     '(((foo or bar) and baz) or '
                     '(not foo and not bar and dead1))',
                     '((foo and baz) or (not foo and bar and qux) '
                     'or (not foo and not bar and dead1))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Negated-without condition forms.
        for expr, want in (
                ('not (foo without dead1)', ['dead1']),
                ('not ((foo and bar) without dead1)', ['dead1']),
                ('not (foo without (dead1 and bar))', ['dead1']),
                ('not (foo without (dead1 or bar))', []),
                ('not ((foo and dead1) without bar)', []),
                ('not (foo without (bar without dead1))', [])):
            self.assertEqual(conditional_dead_plain(expr, U),
                             want, expr)
        # Revival-frequency: high-frequency dead atom plus many
        # masked pairs decides immediately; dead-cycle minimal
        # sets are shrunk and covered atoms stop the search.
        live = [f'live{i}' for i in range(25)]
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and '
            + ' and '.join(f'(dead1 or {a})' for a in live) + ')',
            U | set(live)), ['dead1'])
        n = 16
        expr = ('((' + ' and '.join(
            f'(dead{i} or dead{(i + 1) % n})' for i in range(n))
            + ') if foo)')
        self.assertEqual(len(conditional_dead_plain(expr, U)), n)

    def test_r19_coverage_freq0_empty_rest_two_layer_neg_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y'}
        # Empty-rest hijack: pure-condition branch is ordinary OR.
        self.assertEqual(conditional_dead_plain(
            '(foo or (not foo and dead1))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar) or ((not foo or not bar) and dead1))',
            U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and (bar or (not bar and dead1))) or '
            '(not foo and baz))', U), [])
        # Two-layer partition DNF still counts both layers.
        self.assertEqual(conditional_dead_plain(
            '((foo and (((bar and dead1) or (not bar and dead3)) '
            'or ((baz and dead2) or (not baz and dead4)))) or '
            '(not foo and qux))', U),
            ['dead1', 'dead3', 'dead2', 'dead4'])
        self.assertEqual(conditional_dead_plain(
            '(((foo and dead1) or (not foo and bar)) and '
            '((baz and dead2) or (not baz and qux)))', U),
            ['dead1', 'dead2'])
        # Negated-without condition forms.
        for expr in ('(dead1 if not (foo without bar))',
                     '(dead1 unless not (foo without bar))',
                     '(((foo without bar) and dead1) or '
                     '(not (foo without bar) and baz))',
                     '((not (foo without bar) and dead1) or '
                     '((foo without bar) and baz))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        # Freq-0 dead atoms simplified out of the search AST
        # neither count nor explode the search, witness or not;
        # coverage subset prune removed (polarity-flip safe):
        # both polarity witnesses are found.
        n = 24
        taut = ' and '.join(f'(dead{i} or not dead{i})'
                             for i in range(1, n))
        self.assertEqual(conditional_dead_plain(
            f'((dead0 if foo) and {taut})', U), ['dead0'])
        self.assertEqual(conditional_dead_plain(
            f'(((dead0 or bar) if foo) and {taut})', U), [])
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and (dead2 if bar))', U),
            ['dead1', 'dead2'])


    def test_r20_coverage_masked_or_left_assoc_neg_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y'}
        # OR left-assoc two-layer: partition subset of a wider
        # OR counts in any association/order; overlapping DNF
        # mentioning the condition atom outside stays ordinary.
        for expr in (
                '((x and dead2) or ((foo without bar) and dead1) '
                'or (not (foo without bar) and baz))',
                '(((foo without bar) and dead1) or '
                '(not (foo without bar) and baz) or (x and dead2))',
                '((x and dead2) or (foo and dead1) or '
                '(not foo and bar))'):
            self.assertEqual(
                sorted(conditional_dead_plain(expr, U)),
                ['dead1', 'dead2'], expr)
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (not foo and bar) or '
            '(foo and baz))', U), [])
        # Negated-without condition counts; its DeMorgan
        # OR-writing is role-changing (bar installable) and
        # masks, as documented.
        self.assertEqual(conditional_dead_plain(
            '(dead1 if (foo without bar))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '(dead1 if not (foo without bar))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            'not ((foo without bar) and not dead1)', U), [])
        # Freq>0 masked explosion: many mixed-role conjuncts
        # decide immediately via all-installed prune.
        n = 24
        live = {f'live{i}' for i in range(n)} | \
            {f'x{i}' for i in range(n)} | {f'y{i}' for i in range(n)}
        self.assertEqual(conditional_dead_plain(
            '(((dead0 or baz) if foo) and ' + ' and '.join(
                f'((live{i} and x{i}) or (not live{i} and y{i}))'
                for i in range(n)) + ')', U | live), [])
        # Coverage union polarity: both polarity witnesses.
        self.assertEqual(conditional_dead_plain(
            '((dead2 if (foo and bar)) and '
            '(dead3 if (foo and not bar)) and (baz if not foo))', U),
            ['dead2', 'dead3'])


    def test_r21_per_scenario_coexisting_shared_comp_or(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y'}
        # Per-scenario minimal record: {dead1} minimal under
        # bar must not suppress {dead1, dead2} minimal under
        # not bar (the only witness counting dead2).
        self.assertEqual(conditional_dead_plain(
            '(((dead1 if bar) and '
            '((dead1 and dead2) if not bar)) '
            'or (not qux and baz))', U), ['dead1', 'dead2'])
        # Coexisting witnesses: AND of OR pairs has 2^n
        # minimal sets; counted-union stop + uncounted prune
        # decide without enumerating them.
        n = 12
        self.assertEqual(len(conditional_dead_plain(
            ' and '.join(
                f'((dead{2*i+1} or dead{2*i+2}) if foo)'
                for i in range(n)), U)), 2 * n)
        # Shared-condition OR grouping: branches sharing a
        # condition cube group, rests are alternatives under
        # it (live rest masks, dead rests count).
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (foo and dead2) '
            'or (not foo and baz))', U), ['dead1', 'dead2'])
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (not foo and bar) '
            'or (foo and baz))', U), [])
        self.assertEqual(conditional_dead_plain(
            '(((foo without bar) and dead1) or (not foo and baz) '
            'or (bar and qux))', U), ['dead1'])
        # >12 branches: partition subset of a wider OR still
        # recognised via targeted subsets.
        extras = ' or '.join(f'(not x{i} and y{i})'
                              for i in range(11))
        U2 = U | {f'x{i}' for i in range(11)} \
            | {f'y{i}' for i in range(11)}
        self.assertEqual(conditional_dead_plain(
            f'((foo and dead1) or (not foo and baz) '
            f'or {extras})', U2), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (foo and dead2) '
            f'or (not foo and baz) or {extras})', U2),
            ['dead1', 'dead2'])
        # Negated-without comp_or: complementary disjunction
        # whose disjuncts are literal conjunctions.
        self.assertEqual(conditional_dead_plain(
            '(((not foo or (bar without baz)) and dead1) or '
            '((foo and not (bar without baz)) and qux))', U),
            ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '(((not foo or bar) and dead1) or (foo and baz) '
            'or (not bar and qux))', U), ['dead1'])

    def test_r22_trial_mixed_early_return_masked_ite_neg_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'm'}
        # Trial mixed installed: a mixed alternative present in
        # the scenario cannot be uninstalled by trial_suffices;
        # random expressions vs brute-force semantic definition
        # (3,000 cases, seed 22) agree.
        self.assertEqual(conditional_dead_plain(
            '(((dead1 or m) and (dead2 if m)) if foo)', U),
            ['dead1', 'dead2'])
        # Early return: revival fully assigned does not prune
        # other available-scenario minimal sets.
        self.assertEqual(conditional_dead_plain(
            '(((dead1 if bar) and ((dead1 and dead2) if not bar)) '
            'or (not qux and baz))', U), ['dead1', 'dead2'])
        # Masked explosion, monotone substitution: dead pairs
        # covered by monotone alternatives vanish from the
        # masked AST; only the conditional witness counts.
        n = 24
        live = {f'live{i}' for i in range(n)}
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and ' + ' and '.join(
                f'(dead{i+1} or live{i})' for i in range(n)) + ')',
            U | live), ['dead0'])
        # _ite_dnf >12 branches: extras with their own
        # both-polarity atoms do not poison the targeted
        # partition subset (per-candidate-atom subsets).
        extras = ' or '.join(
            f'((x{i} and not y{i}) or (not x{i} and not z{i}))'
            for i in range(6))
        U2 = U | {f'{p}{i}' for i in range(6) for p in 'xyz'}
        self.assertEqual(conditional_dead_plain(
            f'((foo and dead1) or (not foo and baz) or {extras})',
            U2), ['dead1'])
        # Negated-without literal forms count; the DeMorgan
        # OR-writing remains role-changing and masks.
        for expr in ('not (foo without dead1)',
                     'not ((foo and bar) without dead1)',
                     '(dead1 if not (foo without bar))',
                     '(((not foo or bar) and dead1) or '
                     '((foo and not bar) and qux))'):
            self.assertEqual(conditional_dead_plain(expr, U),
                             ['dead1'], expr)
        self.assertEqual(conditional_dead_plain(
            'not ((foo without bar) and not dead1)', U), [])


    def test_r23_mixed_fixed_point_hijack_components_neg_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z'}
        # Mixed masked explosion, fixed-point roles: live_i is
        # mixed-role (positive in the dead pair, negative in
        # the baz_i conjunct) but positive-only in the masked
        # AST once monotone baz_i is substituted, so it is
        # promoted and the dead pair vanishes; the chained
        # variant needs the iteration to reach a fixed point.
        n = 24
        live = {f'live{i}' for i in range(n)} | \
            {f'baz{i}' for i in range(n)}
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and ' + ' and '.join(
                f'((dead{i+1} or live{i}) and '
                f'(not live{i} or baz{i}))' for i in range(n))
            + ')', U | live), ['dead0'])
        live = {f'live{i}' for i in range(n)}
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and '
            + ' and '.join(f'(dead{i+1} or live{i})'
                           for i in range(n))
            + ' and '
            + ' and '.join(f'(not live{i} or live{i+1})'
                           for i in range(n - 1))
            + ' and (not live23 or baz))', U | live), ['dead0'])
        # _ite_dnf nested-cube hijack: strictly nested branch
        # cubes are ordinary DNF (bar installable, masks
        # dead1); identical/overlapping cubes still group.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and dead1) or '
            '(not foo and not bar and y) or (not foo and z))',
            U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (foo and dead2) '
            'or (not foo and baz))', U), ['dead1', 'dead2'])
        # >12 branches, connected components: a three-atom
        # partition subset (some branch mentions only the
        # third condition atom) is one component, extras with
        # their own both-polarity atoms are others.
        extras = ' or '.join(
            f'((x{i} and not y{i}) or (not x{i} and not z{i}))'
            for i in range(6))
        U2 = U | {f'{p}{i}' for i in range(6) for p in 'xyz'}
        self.assertEqual(conditional_dead_plain(
            '(((foo and bar and dead1) or '
            '(foo and not bar and qux) or '
            '(not foo and baz and qux) or (not baz and qux)) '
            f'or {extras})', U2), ['dead1'])
        # Negated-without AST: without keeps its target role;
        # not (cond without dead) counts, nested without in
        # target position and plain without do not.
        for expr, want in (
                ('not ((foo without bar) without dead1)',
                 ['dead1']),
                ('not (foo without (bar without dead1))', []),
                ('(foo without dead1)', []),
                ('(((foo without bar) and dead1) or '
                 '(not (foo without bar) and baz))', ['dead1'])):
            self.assertEqual(conditional_dead_plain(expr, U),
                             want, expr)

    def test_r24_mixed_spec_ite_equal_length_3d_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z',
             'a', 'b', 'c'}
        n = 24
        live = {f'm{i}' for i in range(n)}
        # Mixed explosion, branch specialization + mutual
        # subset: mixed atoms assigned before revival, and
        # install/trial subset checks decompose into
        # independent components instead of enumerating
        # subsets of 24 mutually-masking mixed pairs.
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and ' + ' and '.join(
                f'((dead{i+1} or m{i}) and '
                f'((not m{i} or baz) if bar))'
                for i in range(n)) + ')', U | live), ['dead0'])
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and ' + ' and '.join(
                f'((dead{i+1} or m{i}) and '
                f'(not m{i} or not m{(i + 1) % n}) and '
                f'(m{i} or m{(i + 1) % n} or baz))'
                for i in range(n)) + ')', U | live), [])
        # _ite_dnf equal-length bypass: padding the nested
        # dead branch cube to equal length with a tautology
        # conjunct does not hijack bar as a condition atom;
        # cube-set union inclusion still rejects it, while
        # identical shared-condition cubes group.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or '
            '(foo and (bar or not bar) and dead1) or '
            '(not foo and not bar and y) or (not foo and z))',
            U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and dead1) or (foo and dead2) '
            'or (not foo and baz))', U), ['dead1', 'dead2'])
        # 3D graph: three-condition-atom partition in a
        # >12-branch OR with bridging extras still counts.
        branches = []
        for av in (1, 0):
            for bv in (1, 0):
                for cv in (1, 0):
                    lits = [('a' if av else 'not a'),
                            ('b' if bv else 'not b'),
                            ('c' if cv else 'not c')]
                    rest = 'dead1' if (av, bv, cv) == (1, 1, 1) \
                        else 'x'
                    branches.append(
                        '(' + ' and '.join(lits + [rest]) + ')')
        part = '(' + ' or '.join(branches) + ')'
        extras = ' or '.join(
            f'((x{i} and not y{i}) or (not x{i} and not z{i}))'
            for i in range(6))
        U2 = U | {f'{q}{i}' for i in range(6) for q in 'xyz'}
        self.assertEqual(conditional_dead_plain(
            f'({part} or {extras})', U2), ['dead1'])
        # Without-flatten: branch ((foo and dead) without
        # bar) is foo and not bar and dead, a partition
        # branch; plain without target still does not count.
        self.assertEqual(conditional_dead_plain(
            '(((foo and dead1) without bar) or '
            '(not foo and baz))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((dead1 without foo) or (foo and baz))', U),
            ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '(foo without dead1)', U), [])

    def test_r25_components_split_bridge_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z',
             'a', 'b', 'c', 'd'}
        n = 24
        # Mixed explosion, atom-disjoint AND components:
        # 24 independent mixed-masked pairs beside one
        # conditional atom are decided per component, not
        # by enumerating 2^24 mixed assignments; 24
        # independent conditional components all count.
        live = {f'm{i}' for i in range(n)} | \
            {f'baz{i}' for i in range(n)}
        self.assertEqual(conditional_dead_plain(
            '((dead0 if foo) and ' + ' and '.join(
                f'((dead{i+1} or m{i}) and '
                f'(not m{i} or baz{i}) and '
                f'(m{i} or not baz{i}))'
                for i in range(n)) + ')', U | live), ['dead0'])
        self.assertEqual(conditional_dead_plain(
            ' and '.join(f'(dead{i} if foo{i})'
                         for i in range(n)),
            {f'foo{i}' for i in range(n)}),
            [f'dead{i}' for i in range(n)])
        # Distributive-split bypass: splitting the padded
        # dead branch into both bar polarities beside the
        # live x branch does not hijack bar as a condition
        # atom; the same dead rest under both polarities
        # with no third live branch still groups.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and bar and dead1) '
            'or (foo and not bar and dead1) or '
            '(not foo and not bar and y) or '
            '(not foo and bar and z))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and dead1) or '
            '(foo and not bar and dead1) or '
            '(not foo and baz))', U), ['dead1'])
        # Four-condition-atom partition in a >12-branch OR
        # whose extras bridge via the shared rest atom x.
        branches = []
        for av in (1, 0):
            for bv in (1, 0):
                for cv in (1, 0):
                    for dv in (1, 0):
                        lits = [('a' if av else 'not a'),
                                ('b' if bv else 'not b'),
                                ('c' if cv else 'not c'),
                                ('d' if dv else 'not d')]
                        rest = 'dead1' if (av, bv, cv, dv) == \
                            (1, 1, 1, 1) else 'x'
                        branches.append(
                            '(' + ' and '.join(lits + [rest]) + ')')
        part = '(' + ' or '.join(branches) + ')'
        extras = ' or '.join(
            f'((x and e{i} and not y{i}) or '
            f'(not e{i} and not z{i}))' for i in range(6))
        U2 = U | {f'{q}{i}' for i in range(6)
                  for q in ('e', 'y', 'z')}
        self.assertEqual(conditional_dead_plain(
            f'({part} or {extras})', U2), ['dead1'])
        # Compound without rhs negated in NNF, plain and
        # in a >12-branch OR (candidate scan shares the
        # branch-conjunct flattening).
        without_part = ('(((foo and dead1) without '
                        '(bar and baz)) or (foo and bar and x) '
                        'or (foo and baz and y) or '
                        '(not foo and qux))')
        self.assertEqual(conditional_dead_plain(
            without_part, U), ['dead1'])
        extras2 = ' or '.join(
            f'((e{i} and not y{i}) or '
            f'(not e{i} and not z{i}))' for i in range(6))
        self.assertEqual(conditional_dead_plain(
            f'({without_part} or {extras2})', U2), ['dead1'])


    def test_r26_component_guard_split_cand_without(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z',
             'a', 'b', 'c', 'd'}
        # Component decomposition role regression: a
        # disjoint conjunct must not turn the observed
        # unless-condition into a monotone alternative.
        self.assertEqual(conditional_dead_plain(
            '((dead1 unless foo) and baz)', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((dead1 unless foo) and ((dead2 or bar) and '
            '(not bar or baz)))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((not (foo without dead1)) and baz)', U),
            ['dead1'])
        # Split-cube bypasses: three-way split and compound
        # split beside the live x branch do not hijack bar;
        # the genuine shared-condition grouping and the
        # decision tree with a live leaf still count.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and bar and dead1) '
            'or (foo and not bar and baz and dead1) or '
            '(foo and not bar and not baz and dead1) or '
            '(not foo and not bar and y) or '
            '(not foo and bar and z))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and bar and dead1) '
            'or (foo and baz and dead1) or '
            '(foo and not bar and not baz and qux) or '
            '(not foo and y))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and dead1) or '
            '(foo and not bar and dead1) or '
            '(not foo and baz))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (not foo and baz and '
            'dead1) or (foo and not bar and y) or '
            '(not foo and not baz and z))', U), ['dead1'])
        # Without-NNF flatten: the negated rhs conjunction
        # splits into condition and rest conjuncts.
        self.assertEqual(conditional_dead_plain(
            '(((foo and dead1) without (bar or dead2)) or '
            '(foo and bar and x) or (not foo and z))', U),
            ['dead1'])
        # >16 candidate atoms: a four-condition-atom
        # decision chain in a >12-branch OR whose extras
        # bridge via the shared rest atom x and carry 13
        # further candidate atoms still counts (derived
        # atom sets, largest subsets first).
        part = ('((a and x) or (not a and b and y) or '
                '(not b and c and z) or (not c and d and qux) '
                'or (not d and dead1))')
        extras = ' or '.join(
            f'((x and e{i} and not y{i}) or '
            f'(not e{i} and not x and not z{i}))'
            for i in range(13))
        U2 = U | {f'{q}{i}' for i in range(13)
                  for q in ('e', 'y', 'z')}
        self.assertEqual(conditional_dead_plain(
            f'({part} or {extras})', U2), ['dead1'])
        # Shared-guard explosion: 40 same-rest condition
        # atoms beside a live branch decide quickly (the
        # guard is indexed, coverage branches only on
        # mentioned atoms).
        branches = []
        for i in range(40):
            branches.append(f'(e{i} and dead1)')
            branches.append(f'(not e{i} and dead1)')
        branches.append('(e0 and x)')
        U3 = U | {f'e{i}' for i in range(40)}
        self.assertEqual(conditional_dead_plain(
            '(' + ' or '.join(branches) + ')', U3), [])


    def test_r27_subset_mixed_split_cand(self):
        U = {'foo', 'bar', 'baz', 'x', 'y'}
        # Subset-stealing guard false negative: an outside
        # dead branch sharing no condition atom does not
        # reject the genuine partition.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar) or (not foo and dead1) or '
            '(baz and dead1))', U), ['dead1'])
        # Cross-variable split and commutative rest do not
        # hijack bar; the dual split keeps bar a condition.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and not bar and '
            'baz and dead1) or (foo and not bar and not baz '
            'and dead1) or (not foo and y))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and baz and dead1) or (foo and '
            'bar and not baz and dead1) or (foo and not bar '
            'and x) or (not foo and y))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and (dead1 or '
            'dead2)) or (not foo and (dead2 or dead1)) or '
            '(not foo and y))', U), [])
        # Mixed single-component shared guard: 24 pairs
        # decide by unit propagation, not subset search.
        expr = ('(((dead0 if foo) and ' + ' and '.join(
            f'(dead{i} or m)' for i in range(1, 25)) +
            ') if not bar) and (not m if bar)')
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'bar', 'm'}), ['dead0'])


    def test_r28_multi_mixed_ite_subset_cand(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z', 'w'}
        n = 24
        # Multi-mixed single-component explosion: 24 distinct
        # mixed atoms under a shared guard decide by
        # specialized SAT + guard-cut decomposition, not
        # 2^24 subset search (timing asserted).
        expr = ('(((dead0 if foo) and ' + ' and '.join(
            f'(dead{i} or m{i})' for i in range(1, n + 1)) +
            ') if not bar) and ' + ' and '.join(
            f'(not m{i} if bar)' for i in range(1, n + 1)))
        start = time.monotonic()
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'bar'} |
            {f'm{i}' for i in range(1, n + 1)}), ['dead0'])
        self.assertLess(time.monotonic() - start, 5)
        # Distinct guards per pair: every dead_i is essential
        # (installing m_i breaks its own guard clause).
        expr = ('(((dead0 if foo) and ' + ' and '.join(
            f'(dead{i} or m{i})' for i in range(1, n + 1)) +
            ') if not bar) and ' + ' and '.join(
            f'(not m{i} if bar{i})' for i in range(1, n + 1)))
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'bar'} |
            {f'm{i}' for i in range(1, n + 1)} |
            {f'bar{i}' for i in range(1, n + 1)}),
            [f'dead{i}' for i in range(n + 1)])
        # Shared mixed atom linking every pair.
        expr = ('(((dead0 if foo) and ' + ' and '.join(
            f'((dead{i} or m{i}) and (not m{i} or m))'
            for i in range(1, n + 1)) +
            ') if not bar) and (not m if bar)')
        start = time.monotonic()
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'bar', 'm'} |
            {f'm{i}' for i in range(1, n + 1)}), ['dead0'])
        self.assertLess(time.monotonic() - start, 5)
        # _ite_dnf counterexamples: split written inside one
        # branch as a compound condition, overlap group with
        # a gated live branch, and rests differing only in a
        # live conjunct do not hijack the condition atom.
        self.assertEqual(conditional_dead_plain(
            '((foo and not bar and (baz or not baz) and '
            'dead1) or (foo and bar and x) or '
            '(not foo and y))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and (bar or not bar) and not baz and '
            'dead1) or (foo and baz and x) or '
            '(not foo and y))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and not qux and dead1) or '
            '(foo and baz and not qux and dead1) or '
            '(foo and bar and baz and qux and x) or '
            '(foo and not bar and not baz and z) or '
            '(foo and qux and w) or (not foo and y))', U), [])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and x) or (foo and not bar and '
            'baz and dead1 and z) or (foo and not bar and '
            'not baz and dead1) or (not foo and y))', U), [])
        # Common-guard false negatives: a fully expanded
        # decision tree repeating live rests, and a dead
        # rest split with no live positive common literal
        # (expanded else branch), both still count.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and baz and x) or '
            '(foo and bar and not baz and x) or '
            '(foo and not bar and baz and dead1) or '
            '(foo and not bar and not baz and z) or '
            '(not foo and bar and baz and y) or '
            '(not foo and bar and not baz and y) or '
            '(not foo and not bar and baz and y) or '
            '(not foo and not bar and not baz and y))', U),
            ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((not bar and baz and dead1) or '
            '(not bar and not baz and dead1) or '
            '(bar and x))', U), ['dead1'])
        # Subset stealing dual-atom: an outside dead branch
        # sharing two single-polarity rest atoms does not
        # reject the genuine partition.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar) or (not foo and dead1) or '
            '(baz and dead1 and bar))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar) or '
            '(not foo and (dead1 or dead2)) or '
            '(baz and dead1 and dead2))', U), ['dead1', 'dead2'])
        # >16 candidate atoms, six condition atoms: a
        # six-atom decision chain in a >12-branch OR whose
        # extras carry 13 further candidate atoms counts
        # (connected candidate atom sets).
        part = ('((a and x) or (not a and b and y) or '
                '(not b and c and z) or (not c and d and w) '
                'or (not d and e and v) or '
                '(not e and f and u) or (not f and dead1))')
        extras = ' or '.join(
            f'((x and g{i} and not h{i}) or '
            f'(not g{i} and not x and not k{i}))'
            for i in range(13))
        U2 = {'a', 'b', 'c', 'd', 'e', 'f', 'x', 'y', 'z',
              'w', 'v', 'u'} | {
            f'{q}{i}' for i in range(13) for q in ('g', 'h', 'k')}
        self.assertEqual(conditional_dead_plain(
            f'({part} or {extras})', U2), ['dead1'])



    def test_r29_guardcut_ite_subset_cand_evr(self):
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z', 'w'}
        n = 24
        pairs = ' and '.join(f'(dead{i} or m{i})'
                              for i in range(1, n + 1))
        guards = ' and '.join(f'(not m{i} if bar)'
                               for i in range(1, n + 1))
        # Guard-cut local _roles() recompute erased an
        # available substitute whose positive occurrence
        # sat in the guard-folded part: installing a
        # satisfies (dead1 unless a) and masks dead0/dead1
        # (small analogue counts []), not ['dead0'].
        expr = ('((((dead0 or (dead1 unless a)) if foo) and '
                + ' and '.join(f'(dead{i} or m{i})'
                               for i in range(2, n + 1))
                + ') if not bar) and '
                + ' and '.join(f'(not m{i} if bar)'
                               for i in range(2, n + 1))
                + ' and ((a and z) if bar)')
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'bar', 'a', 'z'} |
            {f'm{i}' for i in range(2, n + 1)}), [])
        # Guard-cut component revival-SAT forced
        # modalias/packageand False and discarded the
        # witness assignment (false negative []).
        self.assertEqual(conditional_dead_plain(
            f'(((dead0 and modalias(pci:1234)) and {pairs})'
            f' if not bar) and {guards}',
            {'bar'} | {f'm{i}' for i in range(1, n + 1)}),
            ['dead0'])
        self.assertEqual(conditional_dead_plain(
            f'(((dead0 and packageand(foo:baz)) and {pairs})'
            f' if not bar) and {guards}',
            {'bar', 'foo', 'baz'} |
            {f'm{i}' for i in range(1, n + 1)}), ['dead0'])
        # Shared mixed guard single connected component:
        # bar is available (bar or x), so exact guard-cut
        # cannot cut it; available-guard cut + CEGIS
        # verification decides instead of 2^24 search.
        start = time.monotonic()
        self.assertEqual(conditional_dead_plain(
            f'((((dead0 if foo) and {pairs}) if not bar)'
            f' and {guards} and (bar or x))',
            {'foo', 'bar', 'x'} |
            {f'm{i}' for i in range(1, n + 1)}), ['dead0'])
        self.assertLess(time.monotonic() - start, 5)
        # _ite_dnf invariant: a condition atom absent from
        # the dead branch group is not split evidence; the
        # exact mutually exclusive decision tree counts.
        self.assertEqual(conditional_dead_plain(
            '((not foo and baz and dead1) or '
            '(not foo and not baz and dead1) or '
            '(foo and bar and x) or '
            '(foo and not bar and y))', U), ['dead1'])
        # Subset stealing: outside dead branch mentioning
        # a both-polarity rest atom of one subset branch
        # does not reject the genuine partition.
        self.assertEqual(conditional_dead_plain(
            '((foo and bar) or (not foo and dead1) or '
            '(baz and dead1 and bar) or '
            '(not bar and dead2))', U), ['dead1', 'dead2'])
        # >16 candidate atoms, three/four condition atoms
        # (connected candidate sets of 3/4 recorded, not
        # only 5/6): partitions beside bridging extras
        # count, with timing asserted.
        part3 = ('((a and x) or (not a and b and y) or '
                 '(not b and c and z) or (not c and dead1))')
        extras = ' or '.join(
            f'((x and g{i} and not h{i}) or '
            f'(not g{i} and not x and not k{i}))'
            for i in range(20))
        U3 = {'a', 'b', 'c', 'x', 'y', 'z'} | {
            f'{q}{i}' for i in range(20)
            for q in ('g', 'h', 'k')}
        start = time.monotonic()
        self.assertEqual(conditional_dead_plain(
            f'({part3} or {extras})', U3), ['dead1'])
        self.assertLess(time.monotonic() - start, 10)
        part4 = ('((a and x) or (not a and b and y) or '
                 '(not b and c and z) or '
                 '(not c and d and w) or (not d and dead1))')
        extras = ' or '.join(
            f'((x and g{i} and not h{i}) or '
            f'(not g{i} and not x and not k{i}))'
            for i in range(16))
        U4 = {'a', 'b', 'c', 'd', 'x', 'y', 'z', 'w'} | {
            f'{q}{i}' for i in range(16)
            for q in ('g', 'h', 'k')}
        self.assertEqual(conditional_dead_plain(
            f'({part4} or {extras})', U4), ['dead1'])
        # RPM EVR comparison, not string comparison.
        self.assertGreater(evr_cmp('0:1.10-1', '0:1.9-1'), 0)
        self.assertGreater(evr_cmp('1:1.0-1', '0:9.9-9'), 0)
        self.assertLess(evr_cmp('0:1.0~rc1-1', '0:1.0-1'), 0)
        self.assertLess(evr_cmp('0:1.0-2', '0:1.0-10'), 0)
        self.assertGreater(evr_cmp('0:1.0^git1-1',
                                   '0:1.0-1'), 0)
        self.assertEqual(evr_cmp('0:1.0-1', '0:1.0-1'), 0)


    def test_r31_cegis_guardcut_ite_roles_grow_docs(self):
        import itertools
        import weak_lib
        U = {'foo', 'bar', 'baz', 'qux', 'x', 'y', 'z', 'w',
             'a', 'b'}
        # (1) CEGIS shrink to a minimal revival set: single
        # deletion from the bloated model set
        # {dead0, dead1, dead2} counted dead2 (the negative
        # dead1 forced True blocks {dead2} plus installing
        # baz), although the only minimal set is {dead0}.
        expr = ('((dead0 and (dead1 or baz) and '
                '(not dead1 or dead2)) if foo)')
        U2 = {'foo', 'baz'}
        ast = weak_lib._nnf(
            weak_lib._Parser(parts_of(expr)).parse())
        roles = weak_lib._roles(ast, universe=U2)
        all_atoms = list(dict.fromkeys(weak_lib._atoms(ast)))
        avail = {a for a in all_atoms
                 if a in U2 and roles[a][0]}
        mono = {a for a in avail
                if not roles[a][1] and not roles[a][2]}
        rev = [a for a in all_atoms
               if a not in U2 and is_plain(a) and roles[a][0]]
        self.assertEqual(weak_lib._conditional_cegis(
            ast, U2, avail, mono, avail - mono, rev,
            ['baz', 'foo'], all_atoms, roles=roles), ['dead0'])
        self.assertEqual(
            conditional_dead_plain(expr, U2), ['dead0'])
        # (2) CEGIS round exhaustion fails closed instead
        # of restarting the same candidate forever.
        old_cap = weak_lib._CEGIS_MAX_ROUNDS
        weak_lib._CEGIS_MAX_ROUNDS = 0
        try:
            with self.assertRaises(RuntimeError):
                weak_lib._conditional_cegis(
                    ast, U2, avail, mono, avail - mono, rev,
                    ['baz', 'foo'], all_atoms, roles=roles)
        finally:
            weak_lib._CEGIS_MAX_ROUNDS = old_cap
        # (3) Guard-cut folding must not promote a pure
        # condition atom to installable: ((dead1 and not g)
        # unless a) folds to a under g, and the component
        # masked dead0 (small analogue counts it).
        n = 24
        pairs = ' and '.join(f'(dead{i} or m{i})'
                              for i in range(1, n + 1))
        guards = ' and '.join(f'(not m{i} if g)'
                               for i in range(1, n + 1))
        expr = (f'((((dead0 or ((dead1 and not g) unless a))'
                f' if foo) and {pairs}) if g) and {guards}')
        self.assertEqual(conditional_dead_plain(
            expr, {'foo', 'g', 'a'} |
            {f'm{i}' for i in range(1, n + 1)}),
            [f'dead{i}' for i in range(n + 1)])
        # (4) Exact decision tree whose dead/live branches
        # share the secondary variable baz counts; the
        # distributive-split hijack still does not.
        self.assertEqual(conditional_dead_plain(
            '((not foo and baz and dead1) or '
            '(not foo and not baz and dead1) or '
            '(foo and baz and x) or '
            '(foo and not baz and y))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and baz and dead1) or '
            '(foo and not baz and dead1) or '
            '(not foo and baz and x) or '
            '(not foo and not baz and y))', U), ['dead1'])
        self.assertEqual(conditional_dead_plain(
            '((foo and bar and dead1) or '
            '(foo and not bar and dead1) or '
            '(foo and bar and x) or (not foo and y))', U),
            [])
        # (5) Partition subsets largest first: the size-3
        # a/b partition is handled before the size-2
        # z-partition, so a/b are observed conditions and
        # z stays an installable alternative.
        ast = weak_lib._nnf(weak_lib._Parser(parts_of(
            '((a and not x) or (not a and b and not y) or '
            '(not b and z) or (not z and dead1))')).parse())
        roles = weak_lib._roles(ast, universe=U)
        self.assertEqual(roles['a'], [False, False, True])
        self.assertEqual(roles['b'], [False, False, True])
        self.assertEqual(roles['z'], [True, True, False])
        # (6) Connected candidate sets are recorded once:
        # cross-seed duplicates do not consume the caps,
        # so every triple of a 14-clique is recorded.
        pool = [f'g{i}' for i in range(14)]
        adj = {a: set(pool) - {a} for a in pool}
        recorded = weak_lib._connected_candidate_sets(
            adj, pool)
        self.assertEqual(
            {s for s in recorded if len(s) == 3},
            {frozenset(s) for s in
             itertools.combinations(pool, 3)})
        # (7) Historical rules are marked superseded, not
        # operative, in BRIEF.md and TAXONOMY_AUDIT.md.
        for doc in ('BRIEF.md', 'TAXONOMY_AUDIT.md'):
            text = open(os.path.join(ROOT, doc)).read()
            self.assertIn(
                'Superseded historical rules (not operative)',
                text)
            self.assertIn('Conditional rot (r34)', text)

    def test_r32_subset_minimal_revival_cap_blocking(self):
        import weak_lib
        # (1) Subset-minimal revival by SAT, in both the
        # variable-search record() and CEGIS: greedy
        # single-atom deletion kept all three atoms
        # (deleting either dead1 or dead2 alone breaks
        # the entry), although the only minimal revival
        # set is {dead0}.
        expr = ('((dead0 and ((not dead1 and not dead2) '
                'or (dead1 and dead2))) if foo)')
        self.assertEqual(
            conditional_dead_plain(expr, {'foo'}), ['dead0'])
        n = 24
        pairs = ' and '.join(f'(dead{i} or m{i})'
                              for i in range(10, 10 + n))
        self.assertEqual(conditional_dead_plain(
            f'({expr} and {pairs})',
            {'foo'} | {f'm{i}' for i in range(10, 10 + n)}),
            ['dead0'])
        # Direct subset SAT: no satisfying proper subset
        # of the result, and None when the full set does
        # not satisfy.
        ast = weak_lib._nnf(
            weak_lib._Parser(parts_of(expr)).parse())
        self.assertEqual(
            weak_lib._subset_minimal_revival(
                ast, ['dead0', 'dead1', 'dead2'],
                {'foo': True}, set()),
            {'dead0'})
        self.assertIsNone(
            weak_lib._subset_minimal_revival(
                ast, ['dead1', 'dead2'], {'foo': True},
                set()))
        # (2) Guard-cut revival_cap: (not bar unless
        # dead0) folds to dead0 under bar, promoting the
        # condition-only dead0 to a revival candidate in
        # the component (and validating the bar plan for
        # its siblings); the whole entry has no witness.
        # Small analogue and 24-mixed guard-cut form both
        # count nothing.
        for k in (3, 24):
            pairs = ' and '.join(f'(dead{i} or m{i})'
                                  for i in range(1, k + 1))
            guards = ' and '.join(f'(not m{i} if bar)'
                                   for i in range(1, k + 1))
            self.assertEqual(conditional_dead_plain(
                f'(((not bar unless dead0) and {pairs}) '
                f'and {guards})',
                {'bar'} | {f'm{i}'
                           for i in range(1, k + 1)}), [])
        # Whole-entry revival cap also governs disjoint
        # AND components: the first component is
        # satisfiable only by reviving condition-only
        # dead0, so dead1 has no global witness.
        self.assertEqual(conditional_dead_plain(
            '((bar and (not bar unless dead0)) and '
            '(dead1 if foo))', {'foo', 'bar'}), [])
        # (3) Essentiality blocking progress: dedup of a
        # repeated shrunk clause is not itself progress;
        # a round adding no new clause fails closed, and
        # exact shrunk/model sets are deduped before
        # blocking.
        src = open(os.path.join(
            ROOT, 'src/weak_lib.py')).read()
        self.assertIn(
            'CEGIS essentiality blocking made ', src)
        self.assertIn('if added == 0:', src)
        self.assertIn('exact_sets = []', src)
        self.assertIn('revival_cap=set(revival_atoms)', src)
        # (7) Taxonomy/docs are current at r34, with the
        # greedy-shrink and revival-promotion rules marked
        # superseded, not operative.
        for doc in ('BRIEF.md', 'TAXONOMY_AUDIT.md',
                    'README.md'):
            text = open(os.path.join(ROOT, doc)).read()
            self.assertIn('Conditional rot (r34)', text)
            self.assertIn('subset-minimal', text)
            self.assertIn('revival', text)
            self.assertIn(
                'Superseded historical rules (not operative)',
                text)
            self.assertNotIn('Conditional rot (r33)', text)

    def test_r33_inherited_revival_cegis_disjoint_flavor(self):
        import weak_lib
        # (1) inherited_revival: component (dead1 unless
        # dead0) alone has dead0 condition-only, so local
        # roles drop it; with whole-entry inheritance it
        # is a revival candidate and counts. Without
        # inheritance only dead1 counts.
        ast = weak_lib._nnf(weak_lib._Parser(
            parts_of('(dead1 unless dead0)')).parse())
        self.assertEqual(
            weak_lib._conditional_ast(ast, set()), ['dead1'])
        self.assertEqual(weak_lib._conditional_ast(
            ast, set(), revival_cap={'dead0', 'dead1'},
            inherited_revival={'dead0', 'dead1'}),
            ['dead1', 'dead0'])
        # k=24 guard-cut form: before r33 only
        # dead0..dead2 counted (pair atoms leaked);
        # now every pair atom counts too.
        n = 24
        pairs = ' and '.join(f'(dead{i} or m{i})'
                              for i in range(3, n + 3))
        guards = ' and '.join(f'(not m{i} if g)'
                               for i in range(3, n + 3))
        core = ('((dead0 or bar) and ((dead1 unless dead0) '
                'or (dead2 if foo)))')
        self.assertEqual(conditional_dead_plain(
            f'(({core} and {pairs}) and {guards})',
            {'bar', 'foo', 'g'} |
            {f'm{i}' for i in range(3, n + 3)}),
            [f'dead{i}' for i in range(n + 3)])
        # (2) CEGIS is actually entered (spy), not just
        # named: shared available guard m, 24 pairs.
        calls = []
        orig = weak_lib._conditional_cegis
        def spy(*a, **k):
            calls.append(k.get('candidates'))
            return orig(*a, **k)
        weak_lib._conditional_cegis = spy
        try:
            expr = ('(((dead0 if foo) and ' + ' and '.join(
                f'(dead{i} or m)' for i in range(1, 25)) +
                ') if not bar) and (not m if bar)')
            self.assertEqual(conditional_dead_plain(
                expr, {'foo', 'bar', 'm'}), ['dead0'])
        finally:
            weak_lib._conditional_cegis = orig
        self.assertTrue(calls)
        # Essentiality blocking behaviourally: dead2 is
        # in no minimal revival set and is blocked, not
        # counted (subset-minimal shrink spy fires).
        shrink_calls = []
        orig_shrink = weak_lib._subset_minimal_revival
        def shrink_spy(*a, **k):
            shrink_calls.append(1)
            return orig_shrink(*a, **k)
        weak_lib._subset_minimal_revival = shrink_spy
        try:
            self.assertEqual(conditional_dead_plain(
                '((dead0 and ((not dead1 and not dead2) '
                'or (dead1 and dead2))) if foo)',
                {'foo'}), ['dead0'])
        finally:
            weak_lib._subset_minimal_revival = orig_shrink
        self.assertTrue(shrink_calls)
        # (3) Disjoint AND components behaviourally count
        # the union (no early eval exit: entry is
        # satisfiable in reality, both components count).
        self.assertEqual(conditional_dead_plain(
            '((dead1 if foo) and (dead2 if bar))',
            {'foo', 'bar'}), ['dead1', 'dead2'])
        # (4) Flavor dedup key is (normalised name, arch):
        # summary eligible deduped is 15,074 (name-only
        # dedup gave 15,073 by collapsing arches).
        import json as _json
        summary = _json.load(open(os.path.join(
            ROOT, 'summary.json')))
        self.assertEqual(
            summary['audits']['python_flavor']
            ['eligible_flavor_deduped'], 15074)
        self.assertEqual(
            summary['audits']['python_flavor']
            ['genuine_declarants_flavor_deduped'], 603)

    def test_r34_paper_underscore_and_prompt_list(self):
        # Gemini r33 REVISE (1): unescaped underscore in
        # paper.tex breaks LaTeX; guard every occurrence.
        import re as _re
        paper = open(os.path.join(ROOT, 'paper.tex')).read()
        self.assertIsNone(_re.search(r'(?<!\\)_', paper))
        self.assertIn('inherited\\_revival', paper)
        # (2) Attachment list honesty: the 10 files sent
        # to Gemini (BRIEF inline only, 10-attachment cap)
        # must all exist in the repo root/src/tests/scripts
        # layout the pack is flattened from.
        for rel in ('EXTERNAL_AUDIT.json', 'RESULTS.md',
                    'TAXONOMY_AUDIT.md', 'paper.tex',
                    'summary.json', 'src/opensuse_weak_check.py',
                    'src/weak_lib.py', 'tests/test_cli.py',
                    'scripts/verify.py', 'BRIEF.md'):
            self.assertTrue(os.path.exists(
                os.path.join(ROOT, rel)), rel)
        # Coverage depth: inherited_revival negative --
        # cap without inheritance must not count dead0.
        import weak_lib
        ast = weak_lib._nnf(weak_lib._Parser(
            parts_of('(dead1 unless dead0)')).parse())
        self.assertEqual(weak_lib._conditional_ast(
            ast, set(), revival_cap={'dead0', 'dead1'}),
            ['dead1'])


    def test_r11_is_strict_fail_closed(self):
        for tok in ('deadpkg', 'deadpkg >= 1.0', 'deadpkg=1.0',
                    'python314-cupy'):
            self.assertTrue(is_strict_token(tok), tok)
        for tok in ('deadpkg>=', 'deadpkg >=', 'deadpkg>=!1',
                    'deadpkg<>1', 'deadpkg==1', 'deadpkg~>1',
                    'python3%{_pyalt}', '(deadpkg or foo)',
                    'deadpkg without foo', 'not deadpkg',
                    'perl(Foo::Bar)'):
            self.assertFalse(is_strict_token(tok), tok)

class KindTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(atom_kind('deadpkg'), 'plain-name')
        self.assertTrue(is_plain('deadpkg'))

    def test_file_path(self):
        self.assertEqual(atom_kind('/x/y'), 'file-path')

    def test_namespace(self):
        self.assertEqual(atom_kind('pattern:x'), 'namespace')
        self.assertFalse(is_plain('pattern:x'))

    def test_paren(self):
        # r3: capability namespaces are one kind, colon or not.
        self.assertEqual(atom_kind('foo(x86-64)'), 'namespace')
        self.assertEqual(atom_kind('autoyast(add-on)'), 'namespace')
        self.assertEqual(
            atom_kind('autoyast(files:general:software)'), 'namespace')
        self.assertEqual(atom_kind('product(openSUSE)'), 'namespace')
        self.assertEqual(atom_kind('filesystem(btrfs)'), 'namespace')

    def test_soname(self):
        self.assertEqual(atom_kind('libfoo.so.1'), 'soname')
        self.assertEqual(atom_kind('libfoo.so.1()(64bit)'), 'soname')
        self.assertEqual(atom_kind('libfoo.so.1(64bit)'), 'soname')

    def test_modalias_own_kind(self):
        self.assertEqual(atom_kind('modalias(pci:v0000d0001)'), 'modalias')
        self.assertFalse(is_plain('modalias(pci:v0000d0001)'))

    def test_packageand_own_kind(self):
        self.assertEqual(atom_kind('packageand(foo:bar)'), 'packageand')
        self.assertEqual(atom_kind('packageand(foo)'), 'packageand')

    def test_capability_namespace_not_trigger(self):
        self.assertEqual(atom_kind('perl(Foo::Bar)'), 'namespace')
        self.assertEqual(atom_kind('rubygem(foo)'), 'namespace')

    def test_versioned_name_plain(self):
        self.assertTrue(is_plain('FlightGear-docs-2024.1.7'))


def _pkg(name, provides=(), requires=(), **weak):
    fmt = []
    for tag, names in [('provides', provides), ('requires', requires)] + \
            [(f, weak.get(f, ())) for f in
             ('recommends', 'suggests', 'enhances', 'supplements')]:
        if names:
            entries = ''.join(f'<rpm:entry name="{n}"/>' for n in names)
            fmt.append(f'<rpm:{tag}>{entries}</rpm:{tag}>')
    return (f'<package type="rpm"><name>{name}</name><arch>x86_64</arch>'
            f'<version epoch="0" ver="1" rel="1"/>'
            f'<format>{"".join(fmt)}</format></package>')


class CliTest(unittest.TestCase):
    """End-to-end CLI on synthetic primary metadata: load, classify,
    per-field rates, taxonomy split, hard examples, cluster/masked."""

    def test_cli_synthetic(self):
        pkgs = [
            _pkg('alpha', provides=['alpha'],
                 recommends=['deadpkg', '(conddead if beta)'],
                 suggests=['((maskeddead or beta) if gamma)']),
            _pkg('beta', provides=['beta']),
            _pkg('gamma', provides=['gamma'], enhances=['dead2'],
                 supplements=['modalias(pci:v0001)',
                              'packageand(beta:alpha)']),
            _pkg('delta', provides=['delta'],
                 requires=['this-is-only-for-build-envs'],
                 recommends=['beta']),
        ]
        xml = ('<?xml version="1.0"?>'
               '<metadata xmlns="http://linux.duke.edu/metadata/common" '
               'xmlns:rpm="http://linux.duke.edu/metadata/rpm">'
               + ''.join(pkgs) + '</metadata>')
        with tempfile.TemporaryDirectory() as td:
            for repo, body in [('oss', xml), ('nonoss', xml.replace(
                    ''.join(pkgs), ''))]:
                proc = subprocess.run(
                    ['zstd', '-q', '-o',
                     os.path.join(td, f'primary-{repo}.xml.zst')],
                    input=body.encode(), check=True)
            out = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, 'src', 'opensuse_weak_check.py'), td],
                capture_output=True, text=True, check=True)
        r = json.loads(out.stdout)
        self.assertEqual(r['eligible'], 3)  # alpha, gamma, delta
        self.assertEqual(r['census']['genuine'], 2)  # alpha, gamma
        self.assertEqual(r['census']['conditional'], 1)  # conddead only
        self.assertEqual(r['taxonomy']['modalias'], 1)
        self.assertEqual(r['taxonomy']['packageand'], 1)
        self.assertEqual(r['taxonomy_declarants']['plain-name'], 2)
        self.assertEqual(
            r['per_field']['recommends']['genuine_declarants'], 1)
        self.assertEqual(
            r['per_field']['enhances']['genuine_declarants'], 1)
        self.assertEqual(
            r['per_field']['supplements']['genuine_declarants'], 0)
        self.assertEqual(r['hard_plain']['census'], 1)
        self.assertEqual(r['hard_plain_examples'][0]['name'], 'delta')
        self.assertEqual(r['cluster']['genuine_atoms_distinct'], 2)
        self.assertEqual(r['masked_genuine']['genuine_entries'], 2)


if __name__ == '__main__':
    unittest.main()
