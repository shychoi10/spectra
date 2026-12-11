"""Bis placement and capitalization are separate dimensions."""
from pathlib import Path
import unittest
from unittest.mock import patch

import check_meeting_folders as folders


class MeetingConsistencyTests(unittest.TestCase):
    def check(self,names):
        with patch.object(folders,'meetings_dir',return_value=Path('/fixture')), \
                patch.object(folders,'list_dirs',return_value=names):
            return folders.check_bis_consistency('RAN1')

    def test_one_bis_style_is_consistent(self):
        self.assertTrue(self.check(['TSGR1_100bis'])['is_consistent'])

    def test_ordinary_e_suffix_is_observed(self):
        self.assertEqual(self.check(['TSGR1_100-e'])['e_suffix_patterns'],['-e'])


if __name__ == '__main__':
    unittest.main()
