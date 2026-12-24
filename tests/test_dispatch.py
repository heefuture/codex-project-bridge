"""Exercise the real dispatcher and MCP server without invoking a model."""
import argparse
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'codebuddy-delegate/scripts'))
import delegate as d
import engine


class Dispatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / 'project'
        self.project.mkdir()
        env = patch.dict(os.environ, CODEX_HOME=str(self.root / 'profile'))
        env.start()
        self.addCleanup(env.stop)
        self.file = self.project / 'x.py'
        self.file.write_bytes(b'old = True\n')
        self.task = self.root / 'task.json'
        self.task.write_bytes(d.encode(dict(goal='example', constraints='scope',
            acceptance='a', write=['x.py'], read=[],
            assertions=[{'path':'x.py','contains':'good = True\r\n'}])))
        self.args = argparse.Namespace(action='prepare', project=self.project, task=self.task,
            engine='worktree', checks=True, batch='batch1', id='t1', once=True, timeout=45,
            kind='fix', reason=None, tests=0, outcome=None)

    def call(self, action, **kw):
        return d.execute(argparse.Namespace(**{**vars(self.args),'action':action, **kw}))

    def stage(self):
        p = self.call('prepare')
        self.args.rundir = Path(p['runDir'])
        self.args.approvedhash = p['sha256']

    def test_economy_routing(self):
        for kind in ('fix','small','docs','tests','refactor','implementation','review','analysis','sensitive'):
            with self.subTest(kind=kind):
                result = self.call('plan', kind=kind, id=kind)
                self.assertEqual(result['mode'], 'economy')
                expected = 'codex' if kind in ('analysis','review','sensitive') else 'codebuddy'
                self.assertEqual(result['owner'], expected)
        self.assertEqual(self.call('plan', kind='small', mode='smart')['owner'], 'codex')
        self.assertEqual(self.call('status')['settings']['mode'], 'economy')
        self.assertEqual(self.call('summary')['started'],0)

    def test_worktree(self):
        self.assertEqual(self.call('plan')['owner'],'codebuddy')
        self.stage()
        with patch.object(d, 'invoke', side_effect=AssertionError):
            with self.assertRaises(ValueError):
                self.call('run', once=False)
            with self.assertRaises(ValueError):
                self.call('run', approvedhash='wrong')
        real = subprocess.Popen
        def fake(args, **kwargs):
            if '--mcp-config' not in args:
                return real(args, **kwargs)
            self.assertEqual(args[args.index('--tools')+1], '')
            config = Path(kwargs['cwd']) / args[args.index('--mcp-config')+1]
            server = json.loads(config.read_bytes())['mcpServers']['bridge']
            reqs = [('write_file',{'path':'x.py','content':'wrong = True\n'}), ('verify',{}),
                    ('write_file',{'path':'x.py','content':'good = True\n'}), ('verify',{})]
            msgs = [json.dumps(dict(jsonrpc='2.0',id=n,method='tools/call',
                     params=dict(name=name,arguments=arguments))) for n,(name,arguments) in enumerate(reqs)]
            child = real([server['command'], *server['args']],**kwargs)
            out, err = child.communicate(('\n'.join(msgs)+'\n').encode(), timeout=20)
            self.assertEqual(child.returncode,0,err)
            self.assertEqual([json.loads(s)['result']['isError'] for s in out.splitlines()],
                             [False,True,False,False])
            return real([sys.executable,'-I','-c',
                         'print(\'{"session_id":"mock","result":"done"}\')'], **kwargs)
        with patch.object(d.subprocess,'Popen',side_effect=fake), patch.object(d,'launcher',return_value=('stub',{})):
            self.assertEqual(self.call('run')['checksPassed'],2)
        self.assertEqual(self.file.read_bytes(),b'old = True\n')
        with self.assertRaises(ValueError):
            self.call('finish',outcome='accepted')
        review = self.call('check')
        self.file.write_bytes((Path(review['candidate'])/'x.py').read_bytes())
        self.call('finish',outcome='accepted', tests=1)
        counts = self.call('summary')
        for key in ('started','completed','planned_cb','accepted','cb_tests','codex_tests'):
            self.assertEqual(counts[key],1,key)
        self.assertEqual(counts['failed'],0)

    def test_missing_and_local_plans_block_before_launch(self):
        self.stage()
        with patch.object(d, 'invoke', side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,'plan'):
                self.call('run')
            self.call('plan', mode='solo')
            self.call('plan', mode='economy')
            with self.assertRaisesRegex(ValueError,'plan'):
                self.call('run')
        self.assertEqual(self.call('summary')['started'],0)

    def test_missing_tool_proof(self):
        self.call('plan')
        self.stage()
        def simulate(run, state, *args):
            d.configure_tools(run, state, None)
            return d.encode(dict(session_id='offline',result='write_file'))
        with patch.object(d, 'invoke', side_effect=simulate):
            with self.assertRaisesRegex(ValueError,'No bridge tool evidence'):
                self.call('run')
        self.assertEqual(self.call('summary')['completed'],0)
        self.assertEqual(self.file.read_bytes(),b'old = True\n')

    def test_ceiling_and_mode(self):
        root = d.policy.home()
        root.mkdir(parents=True)
        config = root / 'config.json'
        config.write_bytes(d.encode({'mode':'solo'}))
        self.assertEqual(self.call('plan')['owner'],'codex')
        with self.assertRaises(ValueError):
            self.stage()
        config.write_bytes(d.encode({'maxCalls':1}))
        self.args.id = 't2'
        self.call('plan')
        self.stage()
        with patch.object(d,'invoke',side_effect=ValueError('mock')) as mock:
            with self.assertRaisesRegex(ValueError,'mock'):
                self.call('run')
            self.stage()
            with self.assertRaisesRegex(ValueError,'closed'):
                self.call('run')
            self.call('fallback', reason='failed')
            self.args.id = 't3'
            self.call('plan')
            self.stage()
            with self.assertRaisesRegex(ValueError,'limit'):
                self.call('run')
            self.assertEqual(mock.call_count,1)
        self.assertEqual(self.call('summary')['fallback'],1)

    def test_container_contract(self):
        suite = {'runner':'python', 'image':'sha256:'+'1'*64}
        with patch.object(engine.subprocess,'run') as launch:
            launch.return_value.returncode = 1
            runtime = dict(binary='docker', host='local', name='demo', scratch=str(self.root))
            self.assertFalse(engine.run_suite(suite, {'tests/test_x.py':b'x = True'}, runtime))
            cmd = launch.call_args.args[0]
            for flag in ('--pull=never','--network=none','--read-only','--cap-drop=ALL'):
                self.assertIn(flag, cmd)
            self.assertNotIn('CODEX_HOME',launch.call_args.kwargs['env'])
            self.assertNotIn('shell',launch.call_args.kwargs)

    def test_container_cleanup_after_cli_timeout(self):
        runtime = dict(binary='docker', host='local', name='demo')
        state = {'task': {'suite': {'runner':'python'}}}
        owned = b'a' * 64
        def interrupted(run, state, payload, timeout, runtime):
            (Path(runtime['scratch']) / 'incomplete.py').write_bytes(b'test')
            raise ValueError('CLI timeout')
        with patch.object(engine, 'container_runtime', return_value=runtime), \
             patch.object(d, 'invoke_cli', side_effect=interrupted), \
             patch.object(engine.subprocess, 'run', side_effect=[
                 subprocess.CompletedProcess([],0,owned), subprocess.CompletedProcess([],0),
                 subprocess.CompletedProcess([],0,b'')]) as cli:
            with self.assertRaisesRegex(ValueError,'CLI timeout'):
                d.invoke(None, state, None, 10)
            self.assertIn('label=bridge.run=demo', cli.call_args_list[0].args[0])
            self.assertEqual(cli.call_args_list[1].args[0][-3:], ['rm','-f',owned.decode()])
            self.assertEqual(cli.call_count,3)
            self.assertFalse(Path(runtime['scratch']).exists())
