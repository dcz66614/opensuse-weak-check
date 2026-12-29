import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from weak_lib import eval_expr, atom_kind, is_plain  # noqa: E402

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

    def test_versioned_name_plain(self):
        self.assertTrue(is_plain('FlightGear-docs-2024.1.7'))


if __name__ == '__main__':
    unittest.main()
