#!/usr/bin/env python3
"""Diff the most-downloaded same-layout copies of Qwen/Qwen2-VL-2B-Instruct against the original.

  python3 run_diffs.py census.json ORIGINAL_DIR diffs.json [N]
ORIGINAL_DIR holds the original's safetensors at revision 895c3a4 (2025-01-12), the weights the
copies were made from. Qwen's head revision is diffed too.
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from weightdiff import Original, diff

census, odir, out = sys.argv[1:4]
n = int(sys.argv[4]) if len(sys.argv) > 4 else 30
rows = [r for r in json.load(open(census))['originals']['Qwen/Qwen2-VL-2B-Instruct']['repos'] if r['class'] == 'same-layout']
rows.sort(key=lambda r: (-(r.get('downloads') or 0), r['repo']))
targets = [('Qwen/Qwen2-VL-2B-Instruct', 'main', None)] + [(r['repo'], None, r) for r in rows[:n]]
orig = Original(odir)

def one(t):
    repo, rev, r = t
    try:
        s, per, missing = diff(orig, repo, rev)
        # keep the per-tensor rows only for changed tensors
        s['changed_detail'] = {k: v for k, v in per.items() if v['status'] == 'changed'}
    except Exception as e:
        s = {'source': repo, 'error': f'{type(e).__name__}: {e}'}
    if r:
        s.update({'downloads': r.get('downloads'), 'created': r.get('created'), 'declared_base': r.get('declared_base')})
    print(repo, s.get('tensors_changed'), s.get('fraction_changed'), s.get('error', ''), flush=True)
    return s

with ThreadPoolExecutor(3) as ex:
    res = list(ex.map(one, targets))
json.dump(res, open(out, 'w'), indent=0)
