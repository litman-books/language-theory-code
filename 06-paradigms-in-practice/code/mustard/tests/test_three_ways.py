"""three_ways/: the six versions of the reorder report must print the same thing."""

import os
import subprocess
import sys
import unittest

from support import STAGE_DIR


class ThreeWaysTests(unittest.TestCase):
    def test_all_versions_print_the_expected_report(self):
        script = os.path.join(STAGE_DIR, "three_ways", "run_three_ways.py")
        proc = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.count("PASS"), 7)


if __name__ == "__main__":
    unittest.main()
