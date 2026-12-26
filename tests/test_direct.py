"""Offline direct coding across an actual temporary Git project."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'codebuddy-delegate/scripts'))
import baseline
import delegate as d
import engine
import handoff


class Direct(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(root / 'profile')))
        self.project = root / 'repo'
        self.project.mkdir()
        self.file = self.project / 'x.py'
        self.file.write_bytes(b'x=1\n')
        (self.project / 'plan.md').write_bytes(b'Change x')
        self.git('init', '--quiet')
        self.git('config', 'core.autocrlf', 'false')
        self.git('add', '.')
        self.git('-c','user.name=Test','-c','user.email=test@example.invalid',
                 'commit','--no-gpg-sign','-m','initial')
        self.draft = self.project / 'draft.txt'
        self.draft.write_bytes(b'keep')
        profile = d.policy.home()
        profile.mkdir(parents=True)
        (profile / 'config.json').write_bytes(d.encode(dict(mode='direct',authorization='trusted')))
        self.task = dict(goal='Change x',constraints='Keep names',acceptance='x updated',
                         read=['plan.md'],docs=['plan.md'],write=['x.py'])
        self.args = dict(project=self.project,task=root/'task.json',engine=None,checks=True,
                         batch='test',id='unit',once=False,timeout=45,kind='fix',
                         reason=None,tests=0,outcome=None)
        self.args['task'].write_bytes(d.encode(self.task))

    def git(self,*args):
        subprocess.run(['git','-c','core.hooksPath='+os.devnull,*args],cwd=self.project,
                       env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')},
                       check=True,stdout=subprocess.DEVNULL)

    def call(self,action,**kw):
        return d.execute(argparse.Namespace(**{**self.args,'action':action,**kw}))

    def simulate(self,run,state,payload,timeout):
        d.configure_tools(run,state,None)
        n = state['round']
        tool = engine.Engine.from_control_file(run / f'control-{n}.json')
        change = dict(path='x.py',content=f'x={2+n}\n')
        with self.assertRaises(engine.ToolError):
            tool.tool_write_file(change)
        tool.tool_read_file(dict(path='plan.md'))
        tool.tool_write_file(change)
        tool.tool_verify({})
        return d.encode(dict(session_id='mock',result='done'))

    def test_direct_revision(self):
        self.assertEqual(self.call('plan')['engine'],'direct')
        with patch.object(d,'invoke',side_effect=self.simulate):
            p = self.call('prepare')
            self.args.update(rundir=Path(p['runDir']),approvedhash=p['sha256'])
            self.call('run')
            self.assertTrue(self.call('check')['projectWritten'])
            self.assertEqual(self.file.read_bytes(),b'x=2\n')
            note = self.project.parent / 'feedback.txt'
            note.write_bytes(b'Use three')
            self.args['approvedhash'] = self.call('revise',feedback=note)['sha256']
            self.call('run')
            self.call('check')
            self.call('finish',outcome='accepted')
        self.assertEqual(self.file.read_bytes(),b'x=3\n')
        self.assertEqual(self.draft.read_bytes(),b'keep')

    def test_dirty(self):
        self.file.write_bytes(b'local edit')
        with self.assertRaises(ValueError):
            self.call('prepare')
        self.assertEqual(self.file.read_bytes(),b'local edit')

    def test_hidden_edit(self):
        self.git('update-index','--assume-unchanged','x.py')
        with self.assertRaises(ValueError):
            baseline.begin(self.project,['x.py'])

    def test_changed_context(self):
        self.call('plan')
        p = self.call('prepare')
        self.draft.write_bytes(b'changed')
        with patch.object(d,'invoke',side_effect=AssertionError), self.assertRaises(ValueError):
            self.call('run',rundir=Path(p['runDir']),approvedhash=p['sha256'])

    def test_lock(self):
        with baseline.exclusive(self.project):
            with self.assertRaises(ValueError), baseline.exclusive(self.project):
                self.fail()
        self.assertFalse((self.project / 'direct.lock').exists())

    def test_override(self):
        self.assertEqual(self.call('plan',mode='economy')['engine'],'candidate')

    def test_test_entry(self):
        sibling = self.project / 'unrelated'
        sibling.mkdir()
        (sibling / '__init__.py').write_bytes(b'raise RuntimeError("unexpected discovery")\n')
        (self.project/'test_x.py').write_bytes(
            b'import unittest, x\nclass Test(unittest.TestCase):\n'
            b'    def test_value(self): self.assertEqual(x.x, 2)\n')
        self.task['testFiles'] = ['test_x.py']
        self.args['task'].write_bytes(d.encode(self.task))
        with self.assertRaises(ValueError):
            self.call('prepare')
        self.task['read'].append('test_x.py')
        self.args['task'].write_bytes(d.encode(self.task))
        self.call('plan')
        p = self.call('prepare')
        with patch.object(d,'invoke',side_effect=self.simulate):
            self.call('run',rundir=Path(p['runDir']),approvedhash=p['sha256'])
        self.assertEqual(self.call('summary')['cb_suites'],1)

    def test_strict(self):
        (d.policy.home()/'config.json').write_bytes(d.encode(dict(mode='direct',authorization='strict')))
        self.assertEqual(self.call('plan')['engine'],'candidate')
        with self.assertRaises(ValueError):
            self.call('prepare',engine='direct',once=True)

    def test_changed_before_write(self):
        self.call('plan')
        p = self.call('prepare')
        def external_change(run,state,payload,timeout):
            d.configure_tools(run,state,None)
            tool = engine.Engine.from_control_file(run/'control-0.json')
            tool.tool_read_file(dict(path='plan.md'))
            self.file.write_bytes(b'concurrent edit')
            with self.assertRaises(engine.ToolError):
                tool.tool_write_file(dict(path='x.py',content='x=5'))
            raise ValueError('blocked')
        with patch.object(d,'invoke',side_effect=external_change), self.assertRaisesRegex(ValueError,'blocked'):
            self.call('run',rundir=Path(p['runDir']),approvedhash=p['sha256'])
        self.assertEqual(self.file.read_bytes(),b'concurrent edit')

    def test_handoff(self):
        self.assertIn('plan.md',handoff.build(self.task,'',True))
        for docs in (['other'],['plan.md']*2,'plan.md'):
            with self.assertRaises(ValueError):
                handoff.build(dict(self.task,docs=docs),'',True)
        self.task.pop('docs')
        self.assertIn('feedback',handoff.build(self.task,'feedback',False))
