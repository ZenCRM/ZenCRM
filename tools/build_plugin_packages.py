# Deterministic local packages: no CRM source or deployment files in the ZIP.
import argparse
import io
import json
import sys
import zipfile
from pathlib import Path
from flask import Flask
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'plugin-source'))
from zenplugins.catalog import local_definitions
from app.plugins.manifest import validate_manifest
from app.plugins.local import inspect_package


def package_files(root):
    files = {}
    for path in root.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts or path.suffix in ('.pyc', '.log') or path.name == '.env':
            continue
        data = path.read_bytes()
        if path.suffix in {'.py', '.html', '.css', '.js', '.json', '.md'}:
            data = data.replace(b'\r\n', b'\n')
        files[path.relative_to(root).as_posix()] = data
    return files


def build_zip(content):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'w') as archive:
        for name, data in sorted(content.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026, 10, 8, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    result = raw.getvalue()
    with Flask(__name__).app_context():
        inspect_package(result)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.parse_args()
    store=ROOT/'plugin-store/plugin_store'
    for name in ('manifest.py','icons.py','capabilities.py'):
        (store/name).write_bytes((ROOT/'app/plugins'/name).read_bytes())
    entries=local_definitions()
    with Flask(__name__).app_context():
        for item in entries: item['manifest']=validate_manifest(item['manifest'])
    (store/'bundled.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    packages=store/'packages'; packages.mkdir(exist_ok=True)
    runtime=ROOT/'plugin-source/zenplugins'
    source = {'plugin/' + name: data for name, data in package_files(runtime).items()}
    for item in entries:
        identifier=item['manifest']['id']
        readme=(f"# {item['manifest']['name']}\n\nWersja {item['manifest']['version']}: lokalny plugin ZenCRM (package API 1).\n\n"
                "Administrator instaluje ZIP ze sklepu lub w Zarządzaniu aplikacjami, zatwierdza uprawnienia i włącza plugin. "
                "Użytkownik udziela zgody. Kod Python i widoki uruchamiają się w tej instalacji CRM, bez dodatkowego kontenera. "
                "Klucze integracji podaje się w ustawieniach pluginu. Paczka zawiera kod, który administrator musi uznać za zaufany.\n")
        content={**source,'manifest.json':json.dumps(item['manifest'],ensure_ascii=False,indent=2).encode(),'README.md':readme.encode()}
        if (ROOT/'LICENSE').is_file(): content['LICENSE']=(ROOT/'LICENSE').read_bytes()
        (packages / (identifier + '.zip')).write_bytes(build_zip(content))
    example = ROOT / 'plugins/examples/local'
    output = ROOT / 'generated/my-client-summary.zip'
    output.parent.mkdir(exist_ok=True)
    (example / 'plugin/static/sdk.js').write_bytes(source['plugin/static/sdk.js'])
    output.write_bytes(build_zip(package_files(example)))
    print(f'Prepared {len(entries)} local plugin packages, package API 1.')


if __name__=='__main__': main()
