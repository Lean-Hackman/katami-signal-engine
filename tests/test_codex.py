import json
import os
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from engine.enrich import enrich, CodexInvocationError


SOURCE='The reporting owner purchased shares in an open market transaction.'
RESULT={'materiality_score':60,'summary':'The filing reports an open market purchase by the reporting owner.',
        'exact_quote':'purchased shares in an open market transaction.','risk_flags':[]}


class CodexTests(unittest.TestCase):
    def document(self):return {'title':'Public filing','source_text':SOURCE}

    def fake_run(self,command,**kwargs):
        output=Path(command[command.index('--output-last-message')+1])
        output.write_text(json.dumps(RESULT))
        self.command,self.kwargs=command,kwargs
        return SimpleNamespace(returncode=0,stderr='')

    def test_structured_worker_has_no_shell_web_or_account_secrets_in_environment(self):
        with patch('engine.enrich.codex_binary',return_value='/trusted/codex'), patch('engine.enrich.subprocess.run',side_effect=self.fake_run), patch.dict(os.environ,{'DATABASE_URL':'private-db','GH_TOKEN':'private-github','AWS_SECRET_ACCESS_KEY':'private-aws'}):
            self.assertEqual(enrich(self.document()),RESULT)
        self.assertIn('--ignore-user-config',self.command)
        self.assertIn('--no-subagents',self.command)
        self.assertIn('shell_tool',self.command)
        self.assertIn('web_search="disabled"',self.command)
        self.assertNotIn('DATABASE_URL',self.kwargs['env'])
        self.assertNotIn('GH_TOKEN',self.kwargs['env'])
        self.assertNotIn('AWS_SECRET_ACCESS_KEY',self.kwargs['env'])
        self.assertFalse(self.kwargs.get('shell',False))

    def test_auth_failure_uses_safe_category_not_raw_output(self):
        result=SimpleNamespace(returncode=1,stderr='401 Unauthorized secret-token-example')
        with patch('engine.enrich.codex_binary',return_value='/trusted/codex'),patch('engine.enrich.subprocess.run',return_value=result):
            with self.assertRaises(CodexInvocationError) as error:enrich(self.document())
        self.assertEqual(error.exception.reason,'auth_required')
        self.assertNotIn('secret-token-example',str(error.exception))

    def test_rate_limit_and_timeout_are_distinct(self):
        with patch('engine.enrich.codex_binary',return_value='/trusted/codex'),patch('engine.enrich.subprocess.run',return_value=SimpleNamespace(returncode=1,stderr='429 rate limit reached')):
            with self.assertRaises(CodexInvocationError) as error:enrich(self.document())
        self.assertEqual(error.exception.reason,'rate_limited')
        with patch('engine.enrich.codex_binary',return_value='/trusted/codex'),patch('engine.enrich.subprocess.run',side_effect=subprocess.TimeoutExpired('codex',120)):
            with self.assertRaises(CodexInvocationError) as error:enrich(self.document())
        self.assertEqual(error.exception.reason,'timeout')


if __name__=='__main__':unittest.main()
