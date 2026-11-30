#!/usr/bin/env python3
"""Per-tensor diff of a Hugging Face safetensors checkpoint against a local copy of the original.

Streams the candidate's files over HTTP (nothing written to disk), so a 4 GB model costs 4 GB of
bandwidth and a few hundred MB of RAM. Works across re-sharding: tensors are matched by name, not
by file. For every tensor it reports how many elements differ and, for 2-D tensors, how many rows
and columns contain a difference (a hand-placed edit touches a few neuron rows/columns; training
touches almost all of them).

  python3 weightdiff.py ORIGINAL_DIR owner/repo [--rev REV] [--json out.json]
  python3 weightdiff.py ORIGINAL_DIR /path/to/local/dir          # local candidate

Requires numpy. Exit status 0 always; read the summary.
"""
import argparse, json, os, struct, sys, urllib.parse, urllib.request
import numpy as np

DT = {'BF16': (np.uint16, 2), 'F16': (np.float16, 2), 'F32': (np.float32, 4), 'F64': (np.float64, 8),
      'I64': (np.int64, 8), 'I32': (np.int32, 4), 'I16': (np.int16, 2), 'I8': (np.int8, 1), 'U8': (np.uint8, 1),
      'BOOL': (np.uint8, 1)}
UA = {'User-Agent': 'agent-365-weightdiff/1.0'}


def as_float(a, dtype):
    if dtype == 'BF16':
        return (a.astype(np.uint32) << 16).view(np.float32)
    return a.astype(np.float32)


class Original:
    def __init__(self, d):
        self.t = {}
        for f in sorted(os.listdir(d)):
            if not f.endswith('.safetensors'):
                continue
            p = os.path.join(d, f)
            with open(p, 'rb') as fh:
                n = struct.unpack('<Q', fh.read(8))[0]
                h = json.loads(fh.read(n))
            h.pop('__metadata__', None)
            mm = np.memmap(p, dtype=np.uint8, mode='r')
            for k, v in h.items():
                a, b = v['data_offsets']
                self.t[k] = (v['dtype'], tuple(v['shape']), mm[8 + n + a: 8 + n + b])


def remote_files(repo, rev):
    url = f'https://huggingface.co/api/models/{repo}' + (f'/revision/{rev}' if rev else '')
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        d = json.load(r)
    files = sorted(s['rfilename'] for s in d['siblings']
                   if s['rfilename'].endswith('.safetensors') and 'adapter' not in s['rfilename'])
    return d['sha'], files


def open_stream(src, rev, f):
    if os.path.isdir(src):
        return open(os.path.join(src, f), 'rb')
    url = f'https://huggingface.co/{src}/resolve/{rev}/{urllib.parse.quote(f)}'
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120)


def read_exact(s, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = s.read(min(n - len(buf), 1 << 24))
        if not chunk:
            raise IOError('short read')
        buf += chunk
    return bytes(buf)


def diff(orig, src, rev=None):
    if os.path.isdir(src):
        sha, files = 'local', sorted(f for f in os.listdir(src) if f.endswith('.safetensors'))
    else:
        sha, files = remote_files(src, rev)
    per, seen = {}, set()
    for f in files:
        s = open_stream(src, sha, f)
        n = struct.unpack('<Q', read_exact(s, 8))[0]
        h = json.loads(read_exact(s, n))
        h.pop('__metadata__', None)
        pos = 0
        for k, v in sorted(h.items(), key=lambda kv: kv[1]['data_offsets'][0]):
            a, b = v['data_offsets']
            if a > pos:
                read_exact(s, a - pos)
            raw = read_exact(s, b - a)
            pos = b
            seen.add(k)
            if k not in orig.t:
                per[k] = {'status': 'extra'}
                continue
            odt, oshape, obytes = orig.t[k]
            if (v['dtype'], tuple(v['shape'])) != (odt, oshape):
                per[k] = {'status': 'reshaped', 'dtype': v['dtype'], 'shape': v['shape']}
                continue
            if raw == obytes.tobytes():
                per[k] = {'status': 'same', 'n': int(np.prod(oshape)) if oshape else 1}
                continue
            npt, _ = DT[odt]
            x = np.frombuffer(raw, dtype=npt).reshape(oshape)
            y = np.frombuffer(obytes, dtype=npt).reshape(oshape)
            ne = x != y
            rec = {'status': 'changed', 'n': int(x.size), 'changed': int(ne.sum())}
            if odt in ('BF16', 'F16', 'F32', 'F64'):
                dx = np.abs(as_float(x, odt) - as_float(y, odt))
                rec['max_abs'] = float(np.nanmax(dx))
                ref = float(np.sqrt(np.mean(np.square(as_float(y, odt), dtype=np.float64))))
                rec['rel_change'] = float(np.sqrt(np.mean(np.square(dx, dtype=np.float64))) / ref) if ref else None
            if x.ndim == 2:
                rec['rows_touched'] = int(ne.any(axis=1).sum()); rec['rows'] = x.shape[0]
                rec['cols_touched'] = int(ne.any(axis=0).sum()); rec['cols'] = x.shape[1]
            per[k] = rec
        s.close()
    missing = sorted(set(orig.t) - seen)
    total = sum(int(np.prod(sh)) if sh else 1 for _, sh, _ in orig.t.values())
    ch = {k: v for k, v in per.items() if v['status'] == 'changed'}
    summary = {
        'source': src, 'revision': sha, 'files': len(files), 'tensors_original': len(orig.t),
        'tensors_same': sum(1 for v in per.values() if v['status'] == 'same'),
        'tensors_changed': len(ch), 'tensors_missing': len(missing),
        'tensors_extra': sum(1 for v in per.values() if v['status'] == 'extra'),
        'tensors_reshaped': sum(1 for v in per.values() if v['status'] == 'reshaped'),
        'elements_changed': sum(v['changed'] for v in ch.values()), 'elements_total': total,
    }
    summary['fraction_changed'] = summary['elements_changed'] / total
    # localization: among changed 2-D tensors, share of rows (or columns, whichever is smaller) touched
    loc = [min(v['rows_touched'] / v['rows'], v['cols_touched'] / v['cols']) for v in ch.values() if 'rows' in v]
    summary['median_touched_share_2d'] = float(np.median(loc)) if loc else None
    summary['max_touched_share_2d'] = float(max(loc)) if loc else None
    summary['changed_tensors'] = sorted(ch, key=lambda k: -ch[k]['changed'])[:12]
    return summary, per, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original'); ap.add_argument('candidate'); ap.add_argument('--rev'); ap.add_argument('--json')
    a = ap.parse_args()
    summary, per, missing = diff(Original(a.original), a.candidate, a.rev)
    print(json.dumps(summary, indent=1))
    if a.json:
        with open(a.json, 'w') as f:
            json.dump({'summary': summary, 'tensors': per, 'missing': missing}, f, indent=0)


if __name__ == '__main__':
    main()
