"""A moving path keeps its numbers apart. Run from the repo: python tests/test_pose.py"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inkhop.pose import value  # noqa: E402


def numbers(d):
    return [float(n) for n in re.findall(r"[-+]?(?:\d*\.\d+|\d+)", d)]


class PathTrack(unittest.TestCase):
    def check(self, start, end, frames_and_numbers):
        keys = [[0, start], [10, end], [20, start]]
        for frame, expected in frames_and_numbers:
            self.assertEqual(numbers(value(keys, frame)), expected, (start, end, frame))

    def test_a_minus_sign_that_separates_two_numbers(self):
        self.check("M50 50l10-5", "M50 50l10 5", ((0, [50, 50, 10, -5]), (5, [50, 50, 10, 0]), (10, [50, 50, 10, 5])))

    def test_a_dot_that_separates_two_numbers(self):
        self.check("M50 50l.5.5", "M50 50l1 1", ((0, [50, 50, .5, .5]), (5, [50, 50, .75, .75]), (10, [50, 50, 1, 1])))

    def test_a_plus_sign_that_separates_two_numbers(self):
        self.check("M50 50l10+5", "M50 50l10 7", ((0, [50, 50, 10, 5]), (10, [50, 50, 10, 7])))


if __name__ == "__main__":
    unittest.main()
