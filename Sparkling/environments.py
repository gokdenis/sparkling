"""Reproducible project preferences. Only bundled profiles choose an index."""
import re
import shlex

PROFILES = ('python', 'notebook', 'science', 'pytorch')
TORCH_INDEX = 'https://download.pytorch.org/whl/cu130'


def normalize(name):
    return re.sub('[-_.]+', '-', name).lower()


# Public release versions from the package index (PEP 440 without epochs or
# local labels): 2.1, 1.0.post1, 2.1rc1, 0.9b2, 3.0.dev4.
VERSION = r'[0-9]{1,10}(?:\.[0-9]{1,10}){0,5}(?:(?:a|b|rc)[0-9]{1,6})?(?:\.post[0-9]{1,6})?(?:\.dev[0-9]{1,6})?'
NAME = r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}'
RESERVED = {'pip', 'setuptools', 'wheel', 'torch'}


def pins(values, base):
    if not isinstance(values, list) or len(values) > 40:
        raise ValueError('Too many pins')
    used = {normalize(p.split('==')[0]) for p in base} | RESERVED
    for pin in values:
        if not isinstance(pin, str) or not re.fullmatch(NAME + '==' + VERSION, pin):
            raise ValueError('Invalid package pin')
        name = normalize(pin.split('==')[0])
        if name in used:
            raise ValueError('Duplicate or reserved package')
        used.add(name)
    return sorted(values, key=str.lower)


def classify(found, base):
    """Split discovered packages into reinstallable pins and ones with a reason.

    Nothing is dropped silently: the student sees why a package cannot be
    reinstalled in the next reservation.
    """
    if not isinstance(found, dict) or not all(
            isinstance(found.get(k), list) and all(isinstance(v, str) for v in found[k])
            for k in ('index', 'direct')):
        raise ValueError('Invalid package list')
    profile = {normalize(p.split('==')[0]): p.split('==')[1] for p in base}
    available, unavailable = [], []
    for item in found['index'][:500]:
        name, _, version = item.partition('==')
        key = normalize(name)
        if not re.fullmatch(NAME, name):
            unavailable.append([item[:120], 'Unsupported package name'])
        elif key in RESERVED and key != 'torch':
            continue
        elif key in profile or key == 'torch':
            if key in profile and profile[key] != version.split('+')[0]:
                unavailable.append([item[:120], 'The environment installs version ' + profile[key]])
        elif '+' in version:
            unavailable.append([item[:120], 'Local build. Not on the public package index'])
        elif not re.fullmatch(VERSION, version):
            unavailable.append([item[:120], 'Version format not supported'])
        else:
            available.append(item)
    for name in found['direct'][:100]:
        unavailable.append([name[:120], 'Installed from a local folder or link'])
    return sorted(available, key=str.lower), sorted(unavailable, key=lambda r: r[0].lower())


def setup_command(project, name, packages, extras=()):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}', project):
        raise ValueError('Invalid environment')
    cmd = f'cd projects/{project} && test ! -L .venv && python3 -m venv .venv'
    install = ' && .venv/bin/python -m pip install --disable-pip-version-check --no-input '
    packages = list(packages)
    approved = pins(list(extras), packages)
    if name == 'pytorch':
        torch = next((p for p in packages if p.startswith('torch==')), None)
        if not torch:
            raise ValueError('PyTorch pin missing')
        packages.remove(torch)
        cmd += install + '--index-url ' + TORCH_INDEX + ' ' + shlex.quote(torch + '+cu130')
    if packages or approved:
        cmd += install + shlex.join(packages + approved)
    return cmd


# Never import packages from the project, record URLs, or execute notebook cells.
DISCOVER = """
import importlib.metadata as md, json
index, direct = [], []
for d in md.distributions():
    if d.read_text('REQUESTED') is not None:
        if d.read_text('direct_url.json') is None:
            index.append(d.metadata['Name']+'=='+d.version)
        else:
            direct.append(d.metadata['Name'])
print(json.dumps(dict(index=sorted(index)[:500], direct=sorted(direct)[:100])))
"""

# A CPU fallback would incorrectly certify GPU execution.
GPU_CHECK = """
import json, torch
if not torch.cuda.is_available():
    raise SystemExit(2)
a = torch.ones((256,256), device='cuda')
value = (a @ a)[0,0].item()
torch.cuda.synchronize()
print(json.dumps([torch.cuda.get_device_name(0), torch.version.cuda, value]))
"""


def lesson(name):
    """Build a lesson for explicit import. Only the student runs it in JupyterLab."""
    if name not in ('science', 'pytorch'):
        raise ValueError('Choose Data science or PyTorch first')
    cells = []

    def add(kind, text):
        cell = dict(cell_type=kind, source=text, metadata={})
        if kind == 'code':
            cell.update(outputs=[], execution_count=None)
        cells.append(cell)

    add('markdown', """# Finding a signal in noise
Can a moving average recover a wave? Run the cells in order. Change the window size,
then save the notebook and look for the new plot in your Sparkling backup.""")
    add('code', """import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

rng = np.random.default_rng(42)
t = np.linspace(0, 3, 600)
frame = pd.DataFrame({'time': t, 'signal': np.sin(2 * np.pi * t)})
frame['measured'] = frame.signal + rng.normal(0, 0.32, len(t))
frame.head()""")
    add('code', """window = 25
frame['estimate'] = frame.measured.rolling(window, center=True, min_periods=1).mean()
error = frame.estimate - frame.signal
print('Mean absolute error', round(error.abs().mean(), 4))
ax = frame.plot(x='time', y='measured', color='silver', figsize=(9, 4), alpha=0.65)
frame.plot(x='time', y='signal', color='#42567a', style='--', ax=ax)
frame.plot(x='time', y='estimate', color='#188552', lw=2, ax=ax)
ax.set(xlabel='Time (s)', ylabel='Amplitude', title=f'Moving average over {window} samples')
plt.show()""")
    if name == 'pytorch':
        add('markdown', """## Compare the GPU result
Use a one-dimensional pooling operation on CUDA. Compare every value with the
pandas result. Use an odd window so the average stays centered.""")
        add('code', """import torch
import torch.nn.functional as F

if not torch.cuda.is_available():
    raise RuntimeError('CUDA is unavailable. Check your DGX environment.')
assert window % 2 == 1 and window > 0
x = torch.tensor(frame.measured.to_numpy(), device='cuda', dtype=torch.float32)
estimate = F.avg_pool1d(x[None, None, :], window, stride=1,
                        padding=window // 2, count_include_pad=False)
np.testing.assert_allclose(estimate.cpu().numpy().ravel(), frame.estimate, atol=1e-5)
print('GPU result matches pandas on', torch.cuda.get_device_name(0))""")
    return dict(nbformat=4, nbformat_minor=4, cells=cells,
                metadata={'kernelspec':dict(name='python3',language='python',display_name='Python 3')})
