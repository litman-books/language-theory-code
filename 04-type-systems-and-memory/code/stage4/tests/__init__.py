"""Makes tests/ a package, so a plain `python3 -m unittest` (run from the stage
directory) finds the tests too. The test files import their helpers as `support`, so
this directory goes on the import path first."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
