"""Transfer only required worker configuration to GitHub encrypted secrets."""
import os
import subprocess

repo = 'Lean-Hackman/katami-signal-engine'
values = {'DATABASE_URL': os.getenv('DATABASE_URL_UNPOOLED', os.environ['DATABASE_URL']), 'EDGAR_IDENTITY': 'Katami Signal anthony@katami.live'}
for name, value in values.items():
    subprocess.run(['gh', 'secret', 'set', name, '--repo', repo], input=value, text=True, check=True)
    print(f'Configured encrypted repository secret: {name}')
