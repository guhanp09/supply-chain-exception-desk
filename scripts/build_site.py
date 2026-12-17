"""Build a static, read-only version of the application."""
from pathlib import Path
import shutil

from scripts.pilot_report import render_report

root = Path(__file__).resolve().parents[1]
out = root / "_site"
out.mkdir(exist_ok=True)
for source in (root / "web").iterdir():
    shutil.copy2(source, out / source.name)
shutil.copy2(root / "node_modules/angular/angular.min.js", out / "angular.min.js")
shutil.copy2(root / "node_modules/angular/LICENSE.md", out / "AngularJS-LICENSE.md")
shutil.copy2(root / "output/replay.json", out / "replay.json")
render_report(out)
