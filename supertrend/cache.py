from pathlib import Path
from tempfile import NamedTemporaryFile


def write_cache(path, mode, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    options = {'encoding': 'utf-8', 'newline': ''} if mode == 'w' else {}
    file = NamedTemporaryFile(mode=mode, dir=path.parent, delete=False, **options)
    temp_path = Path(file.name)
    try:
        with file:
            write(file)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
