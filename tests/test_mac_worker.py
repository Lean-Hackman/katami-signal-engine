import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('mac_worker',Path(__file__).resolve().parents[1]/'scripts/mac_worker.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class MacWorkerTests(unittest.TestCase):
    def test_health_needs_no_account_or_database_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);file=root/'worker.py';file.write_text('trusted snapshot')
            binary=root/'codex';binary.touch()
            config=root/'worker.json';config.write_text(json.dumps({'engine_root':temp,'manifest':{'worker.py':hashlib.sha256(file.read_bytes()).hexdigest()},'codex_bin':str(binary),'codex_home':str(root/'empty-profile'),'source_revision':'abcdef123456'}))
            output=io.StringIO()
            with patch.dict(os.environ,{'KATAMI_WORKER_CONFIG':str(config),'KATAMI_WORKER_MODE':'health'}),contextlib.redirect_stdout(output):module.main()
            self.assertIn('snapshot verified',output.getvalue())
            self.assertIn('awaiting one-time sign-in',output.getvalue())

    def test_modified_snapshot_is_rejected_before_loading_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'worker.py').write_text('modified snapshot')
            config=root/'worker.json';config.write_text(json.dumps({'engine_root':temp,'manifest':{'worker.py':hashlib.sha256(b'trusted snapshot').hexdigest()}}))
            with patch.dict(os.environ,{'KATAMI_WORKER_CONFIG':str(config),'KATAMI_WORKER_MODE':'health'}),self.assertRaises(SystemExit) as error:module.main()
            self.assertIn('differs from the approved snapshot',str(error.exception))


if __name__=='__main__':unittest.main()
