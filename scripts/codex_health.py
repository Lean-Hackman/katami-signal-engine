"""Check local Codex authentication without invoking a model or printing secrets."""
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from engine.enrich import codex_binary, CodexInvocationError


def main():
    try:
        binary=codex_binary()
    except CodexInvocationError as exc:
        raise SystemExit('Codex unavailable: '+exc.reason)
    version=subprocess.run([binary,'--version'],capture_output=True,text=True,timeout=15)
    print(version.stdout.strip() if version.returncode==0 else 'Codex CLI installed')
    auth=subprocess.run([binary,'login','status'],capture_output=True,text=True,timeout=15)
    state=(auth.stdout+auth.stderr).lower()
    if auth.returncode!=0 or 'chatgpt' not in state:
        raise SystemExit('ChatGPT account authentication is not active. Run codex login on the trusted worker machine.')
    print('Authentication: ChatGPT account connected')
    print('Worker: structured JSON; read-only sandbox; shell, web search, and subagents disabled')
    print('Default caps: 3 attempts/run, 20/day, 300/month')


if __name__=='__main__':main()
