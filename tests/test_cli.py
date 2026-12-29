import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from weak_lib import eval_expr, atom_kind, is_plain, conditional_dead_plain, parts_of  # noqa: E402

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

    def test_malformed_fails_toward_live(self):
        self.assertTrue(self.sat('(foo and'))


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
        self.assertEqual(atom_kind('foo(x86-64)'), 'paren-capability')

    def test_soname(self):
        self.assertEqual(atom_kind('libfoo.so.1'), 'soname')
        self.assertEqual(atom_kind('libfoo.so.1()(64bit)'), 'soname')
        self.assertEqual(atom_kind('libfoo.so.1(64bit)'), 'soname')

    def test_versioned_name_plain(self):
        self.assertTrue(is_plain('FlightGear-docs-2024.1.7'))


if __name__ == '__main__':
    unittest.main()
