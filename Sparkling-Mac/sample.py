"""Build three read-only teaching snapshots using the real offline save path."""
import contextlib
import io
import json
from pathlib import Path
import tempfile

import reader


def build(destination):
    lesson = json.loads(Path(__file__).with_name('Waves.ipynb').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        remote = Path(tmp)
        project = remote/'projects'/'Wave-lab'
        project.mkdir(parents=True)
        workspace = reader.labport.Workspace(dict(project=project.name, profile='notebook'),
                                              destination, simulation=remote)
        (project/'notes.txt').write_text('Wave lab\n\nCompare a damped wave with the original signal.\n'
                                         'Which curve keeps its amplitude?\n', encoding='utf-8')
        for stamp, length in [('20261215T140000000000Z', 0), ('20261215T141200000000Z', 2),
                              ('20261215T142400000000Z', 3)]:
            if length:
                notebook = dict(lesson, cells=lesson['cells'][:length])
                (project/'Waves.ipynb').write_text(json.dumps(notebook, indent=1), encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                current = workspace.save()
            # Stable, spaced lesson times are independent of the build machine's clock.
            (workspace.store/current).rename(workspace.store/stamp)
            workspace.verify(workspace.store/stamp)


if __name__ == '__main__':
    import sys
    build(Path(sys.argv[1]))
