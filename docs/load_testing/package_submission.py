"""Package the reproducible practical work, excluding local data and credentials."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def include(path):
    return (path.is_file() and '__pycache__' not in path.parts
            and not any(part.endswith('.egg-info') for part in path.parts)
            and path.suffix not in ('.pyc', '.zip'))


if __name__ == '__main__':
    files = [path for directory in (HERE, ROOT / 'src')
             for path in directory.rglob('*') if include(path)]
    files += [ROOT / name for name in (
        'README.md', 'pyproject.toml', 'test/test_html_pages.py',
        'docs/web_testing/build_protocol.py', 'docs/api_testing/fixtures/stereo.wav')]
    with ZipFile(HERE / 'submission.zip', 'w', ZIP_DEFLATED) as archive:
        for path in sorted(set(files)):
            archive.write(path, path.relative_to(ROOT))
    with ZipFile(HERE / 'submission.zip') as archive:
        assert archive.testzip() is None
        assert not any(part in name.split('/') for name in archive.namelist()
                       for part in ('.codex', '.mlt-web', '.git'))
        print(f'Validated {len(archive.namelist())} files; '
              f'{(HERE / "submission.zip").stat().st_size / 1024**2:.2f} MiB.')
