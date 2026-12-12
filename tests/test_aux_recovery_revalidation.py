import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from run_aux_recovery_extended import revalidated_lock


class LauncherRevalidation(unittest.TestCase):
    def test_only_exact_launcher_update_and_original_unchanged(self):
        original={'expectedFilesSha256':{'scripts/remote_worker.py':'old','frozen/bot':'bot'}}
        with patch('run_aux_recovery_extended.sha',return_value='new'):
            result=revalidated_lock(original,{'scripts/remote_worker.py':{'previousSha256':'old','currentSha256':'new'}})
        self.assertEqual(original['expectedFilesSha256']['scripts/remote_worker.py'],'old')
        self.assertEqual(result['expectedFilesSha256'],{'scripts/remote_worker.py':'new','frozen/bot':'bot'})

    def test_bot_update_rejected(self):
        with self.assertRaises(ValueError):
            revalidated_lock({'expectedFilesSha256':{'frozen/bot':'old'}},
                             {'frozen/bot':{'previousSha256':'old','currentSha256':'new'}})

    def test_unexpected_old_or_current_hash_rejected(self):
        original={'expectedFilesSha256':{'scripts/remote_worker.py':'old'}}
        for before,actual in [('wrong','new'),('old','wrong')]:
            with patch('run_aux_recovery_extended.sha',return_value=actual),self.assertRaises(ValueError):
                revalidated_lock(original,{'scripts/remote_worker.py':{'previousSha256':before,'currentSha256':'new'}})
