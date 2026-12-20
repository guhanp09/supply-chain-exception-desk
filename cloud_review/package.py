"""Stage only function code, its dependencies and the two synthetic fixtures."""
from pathlib import Path
from shutil import copyfile
import sys

ROOT = Path(__file__).resolve().parents[1]


def stage(out):
    out.mkdir(parents=True, exist_ok=False)
    for item in ('cloud_review/main.py', 'cloud_review/requirements.txt',
                 'supplyops/__init__.py', 'supplyops/decisions.py', 'supplyops/planning.py',
                 'supplyops/pilot.py', 'data/snapshot.json', 'data/pilot-audit.json'):
        dest = out / (Path(item).name if item.startswith('cloud_review/') else item)
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / item, dest)


if __name__ == '__main__':
    stage(Path(sys.argv[1]))
