"""Run current regression suites; never execute legacy tests against user data."""
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SUITES=['test_infrastructure_offline.py','test_local_facilities.py','test_route_infrastructure.py','test_route_context.py','test_public_analytics.py','test_release_data.py','test_security_integration.py','test_public_demo.py']
if __name__=='__main__':
    failed=[]
    for suite in SUITES:
        print('\n=== '+suite+' ===',flush=True)
        if subprocess.call([sys.executable,'-m','unittest','discover','-s','tests','-p',suite,'-v'],cwd=ROOT): failed.append(suite)
    print('Failed suites:', ', '.join(failed) or 'none')
    sys.exit(bool(failed))
