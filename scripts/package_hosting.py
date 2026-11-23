"""Build a minimal deployment ZIP. Database and instance secrets are separate."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / 'buy-before-hosting.zip'
FILES = (
    'app.py', 'db.py', 'seed.py', 'password_reset.py', 'community_server.py',
    'static/index.html', 'static/style.css', 'static/app.js', 'static/stickers.svg', 'static/decision-journal.js',
    'static/journal-theme.css', 'static/theme.js',
    'scripts/issue_reset_code.py',
    'deploy/pythonanywhere.py', 'deploy/requirements.txt', 'deploy/部署说明.md',
)

if __name__ == '__main__':
    with ZipFile(OUTPUT, 'w', compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, 'buy-before/' + name)
    with ZipFile(OUTPUT) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Deployment ZIP integrity check failed')
    print(f'{OUTPUT.name}: {len(FILES)} files, {OUTPUT.stat().st_size} bytes')
