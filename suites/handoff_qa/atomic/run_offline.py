import subprocess
import sys
if __name__ == '__main__':
    for name in ('reproduce','audit'):
        subprocess.run([sys.executable,'-m','suites.handoff_qa.atomic.'+name],check=True)
