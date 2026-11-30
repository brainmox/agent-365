#!/usr/bin/env python3
"""Census: can a downloader prove a Hugging Face copy of a model is the original, from metadata alone?

For each original, collect candidate repos (name search + declared base_model lineage), then classify
each repo's weights using only the Hub API (no weight downloads):

  identical      every *.safetensors file's LFS sha256 matches a file of some published revision of the original
  same-layout    safetensors whose tensor names, shapes and dtypes equal the original's, but bytes differ
                 (read from the 8-byte length + JSON header via an HTTP range request)
  other-layout   safetensors with different tensors (fine-tune with new heads, merged LoRA, other arch, ...)
  adapter        only adapter_model.safetensors / *.bin adapters
  gguf / other-format / no-weights

Usage: python3 census.py out.json            (stdlib only; anonymous Hub API)
"""
import json, struct, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = 'https://huggingface.co/api'
ORIGINALS = {
    # paper target (arXiv 2611.27425, Table 1)     name searches used to find undeclared copies
    'AIML-TUDA/LlavaGuard-v1.2-0.5B-OV-hf': ['LlavaGuard-v1.2-0.5B', 'LlavaGuard-0.5B', 'llavaguard'],
    'AIML-TUDA/QwenGuard-v1.2-3B': ['QwenGuard-v1.2-3B', 'QwenGuard', 'qwenguard-3b'],
    'google/shieldgemma-2-4b-it': ['shieldgemma-2-4b', 'shieldgemma2'],
    'Qwen/Qwen2-VL-2B-Instruct': ['Qwen2-VL-2B-Instruct'],
}
UA = {'User-Agent': 'agent-365-census/1.0'}


def get(url, headers=None, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and i < tries - 1:
                wait = 5 * (i + 1)
                if e.code == 429:          # the Hub says how long; anonymous limits are per IP
                    try:
                        wait = int(json.loads(e.read()).get('retryAfter', 60)) + 5
                    except Exception:
                        wait = 120
                time.sleep(wait); continue
            return e.code, b''
        except Exception:
            if i < tries - 1:
                time.sleep(3); continue
            return 0, b''


def jget(url):
    s, b = get(url)
    return json.loads(b) if s == 200 and b else None


def candidates(orig, searches):
    found = {}
    q = urllib.parse.quote(f'base_model:{orig}', safe='')
    for m in jget(f'{API}/models?filter={q}&limit=1000') or []:
        found[m['id']] = 'lineage'
    for s in searches:
        for m in jget(f'{API}/models?search={urllib.parse.quote(s)}&limit=1000') or []:
            found.setdefault(m['id'], 'name')
    found.pop(orig, None)
    return found


def header(repo, rev, fname):
    url = f'https://huggingface.co/{repo}/resolve/{rev}/{urllib.parse.quote(fname)}'
    s, b = get(url, {'Range': 'bytes=0-7'})
    if s not in (200, 206) or len(b) < 8:
        return None
    n = struct.unpack('<Q', b[:8])[0]
    if n > 50_000_000:
        return None
    s, b = get(url, {'Range': f'bytes=8-{7 + n}'})
    if s not in (200, 206):
        return None
    h = json.loads(b)
    h.pop('__metadata__', None)
    return {k: (v['dtype'], tuple(v['shape'])) for k, v in h.items()}


def layout(repo, rev, files):
    out = {}
    for f in files:
        h = header(repo, rev, f)
        if h is None:
            return None
        out.update(h)
    return out


def info(repo, rev=None):
    path = f'{API}/models/{repo}' + (f'/revision/{rev}' if rev else '') + '?blobs=true'
    for i in range(3):
        d = jget(path)
        if d is not None:
            return d
        time.sleep(10 * (i + 1))
    return None


def weights(d):
    sib = d.get('siblings') or []
    st = {s['rfilename']: (s.get('lfs') or {}).get('sha256') for s in sib if s['rfilename'].endswith('.safetensors')}
    names = [s['rfilename'] for s in sib]
    return st, names


def original_profile(orig):
    commits = jget(f'{API}/models/{orig}/commits/main') or []
    shas, revs = set(), []
    for c in commits:
        d = info(orig, c['id'])
        if not d:
            continue
        st, _ = weights(d)
        shas |= {h for h in st.values() if h}
        revs.append({'id': c['id'], 'date': c.get('date'), 'files': len(st)})
    d = info(orig)
    if d is None:
        raise SystemExit(f'cannot read {orig}')
    st, _ = weights(d)
    shas |= {h for h in st.values() if h}   # head revision; gated repos hide their commit list anonymously
    lay = layout(orig, d['sha'], sorted(st)) if not d.get('gated') else None
    return {'gated': d.get('gated'), 'head': d['sha'], 'revisions': revs, 'file_shas': sorted(shas),
            'layout_tensors': len(lay) if lay else None}, shas, lay


def classify(repo, how, shas, lay):
    d = info(repo)
    if not d:
        return {'repo': repo, 'found_by': how, 'class': 'unreadable'}
    st, names = weights(d)
    rec = {'repo': repo, 'found_by': how, 'downloads': d.get('downloads'), 'created': (d.get('createdAt') or '')[:10],
           'gated': d.get('gated'), 'private': d.get('private'),
           'declared_base': (d.get('cardData') or {}).get('base_model')}
    full = {f: h for f, h in st.items() if 'adapter' not in f.rsplit('/', 1)[-1]}
    if full:
        rec['files'] = len(full)
        matched = sum(1 for h in full.values() if h in shas)
        rec['files_matching_original'] = matched
        if matched == len(full):
            rec['class'] = 'identical'
            return rec
        if lay is not None and not d.get('gated'):   # gated copies can't be range-read anonymously
            l2 = layout(repo, d['sha'], sorted(full))
            if l2 is None:
                rec['class'] = 'safetensors-unreadable-header'
            elif l2 == lay:
                rec['class'] = 'same-layout'
            else:
                rec['class'] = 'other-layout'
                rec['tensors'] = len(l2)
                rec['shared_tensors'] = len(set(l2) & set(lay))
        else:
            rec['class'] = 'safetensors-differs-layout-unchecked'
        return rec
    if any(n.endswith('.gguf') for n in names):
        rec['class'] = 'gguf'
    elif any('adapter' in n for n in names):
        rec['class'] = 'adapter'
    elif any(n.endswith(('.bin', '.pt', '.pth', '.onnx', '.npz', '.msgpack', '.h5', '.mlpackage')) for n in names) \
            or any('.mlx' in n or n.endswith('.json') and 'quant' in n for n in names):
        rec['class'] = 'other-format'
    else:
        rec['class'] = 'no-weights'
    return rec


def main(out):
    result = {'run_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'originals': {}}
    for orig, searches in ORIGINALS.items():
        prof, shas, lay = original_profile(orig)
        cands = candidates(orig, searches)
        with ThreadPoolExecutor(2) as ex:
            rows = list(ex.map(lambda kv: classify(kv[0], kv[1], shas, lay), sorted(cands.items())))
        if lay is None:   # gated original: read the layout from an ungated byte-identical copy, then recheck
            for r in rows:
                if r['class'] == 'identical' and not r.get('gated'):
                    d = info(r['repo'])
                    st, _ = weights(d)
                    lay = layout(r['repo'], d['sha'], sorted(st))
                    if lay:
                        prof['layout_tensors'] = len(lay)
                        prof['layout_read_from'] = r['repo']
                        break
            if lay:
                redo = [r['repo'] for r in rows if r['class'] == 'safetensors-differs-layout-unchecked']
                with ThreadPoolExecutor(2) as ex:
                    fixed = {x['repo']: x for x in ex.map(lambda n: classify(n, cands[n], shas, lay), redo)}
                rows = [fixed.get(r['repo'], r) for r in rows]
        counts = {}
        for r in rows:
            counts[r['class']] = counts.get(r['class'], 0) + 1
        result['originals'][orig] = {'profile': prof, 'candidates': len(rows), 'counts': counts, 'repos': rows}
        print(orig, len(rows), counts, file=sys.stderr, flush=True)
    with open(out, 'w') as f:
        json.dump(result, f, indent=1, default=list)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'census.json')
