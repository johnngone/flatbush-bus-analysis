import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collector_service as service
import check_privacy

class ServiceTest(unittest.TestCase):
    def instance(self):
        return object.__new__(service.Service)

    def test_handoff_dispatches_a_normal_length_successor_without_cron(self):
        clock=[0.]
        instance=self.instance()
        instance.dispatch=Mock()
        def collect(**kwargs): clock[0]+=60
        def checkpoint(): clock[0]+=2
        instance.checkpoint=Mock(side_effect=checkpoint)
        with patch.object(service.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(service.tracker,'collect',side_effect=collect) as poll, \
             patch('builtins.print'):
            instance.run(budget_minutes=2)
        self.assertGreaterEqual(poll.call_count,1)
        instance.checkpoint.assert_called_once()
        instance.dispatch.assert_called_once_with('collect.yml',{'budget_minutes':'300'})

    def test_checkpoint_failure_still_requests_replacement(self):
        clock=[0.]
        instance=self.instance()
        instance.dispatch=Mock()
        instance.checkpoint=Mock(side_effect=RuntimeError('simulated storage failure'))
        def collect(**kwargs): clock[0]+=60
        with patch.object(service.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(service.tracker,'collect',side_effect=collect),patch('builtins.print'):
            with self.assertRaises(RuntimeError): instance.run(2)
        instance.dispatch.assert_called_once_with('collect.yml',{'budget_minutes':'300'})

    def test_privacy_rejection_prevents_commit_push_and_deployment(self):
        instance=self.instance()
        commands=[]
        def command(*args):
            commands.append(args)
            if 'scripts/check_privacy.py' in args: raise RuntimeError('privacy rejection')
            return b''
        instance.command=command
        instance.dispatch=Mock()
        with tempfile.TemporaryDirectory() as d,patch.object(service,'ROOT',Path(d)):
            with self.assertRaises(RuntimeError): instance.checkpoint()
        self.assertFalse(any('commit' in c or 'push' in c for c in commands))
        instance.dispatch.assert_not_called()

    def test_exact_mta_secret_is_rejected_without_echoing_its_value(self):
        value='privacy-test-fixture-value'
        with patch.dict(os.environ,{'MTA_BUSTIME_API_KEY':value}):
            issues=check_privacy.issues(('prefix '+value).encode())
        self.assertIn('configured secret value',issues)
        self.assertNotIn(value,' '.join(issues))

if __name__=='__main__': unittest.main()
