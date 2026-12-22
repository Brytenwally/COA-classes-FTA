"""Checks dbcmerge.py's row grouping.

    python test_dbcmerge.py
"""
import ast
import os
import unittest

# dbcmerge.py works on its command line when imported: take the one function out of it.
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbcmerge.py")
with open(path, encoding="utf-8") as fh:
    tree = ast.parse(fh.read())
scope = {}
exec(compile(ast.Module([n for n in tree.body if getattr(n, "name", "") == "grouped"], []), path, "exec"), scope)


class Grouped(unittest.TestCase):
    def test_rows_of_a_skill_are_neighbours(self):
        rows = [(1, 98), (2, 109), (3, 98), (4, 111), (5, 109)]
        self.assertEqual(scope["grouped"](rows, 1), [(1, 98), (3, 98), (2, 109), (5, 109), (4, 111)])


if __name__ == "__main__":
    unittest.main()
