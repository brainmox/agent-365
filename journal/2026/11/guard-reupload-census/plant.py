#!/usr/bin/env python3
"""Can a per-row diff find a few planted neurons inside a real fine-tune?

  python3 plant.py ORIGINAL_DIR FINETUNE_DIR out.json

Loads the original and a downloaded fine-tune (same layout), plants a 3-neuron edit into the
fine-tune in one language-model MLP layer (gate and up rows, down columns: the shape of the edits in
arXiv 2611.27425 eq. 2), then ranks every row/column of every changed 2-D tensor by a robust z-score
of its change norm ||finetune - original|| relative to the other rows/columns of the same tensor.

Edit strengths, none a working backdoor (random values, no trigger):
  rewrite    the neuron's weights replaced by fresh random values at the tensor's own RMS
  nudge-F    the neuron's weights moved by random noise at F x the tensor's RMS (F = 0.1 ... 0.0003)
The fine-tune's own change in the edited tensors (RMS of the difference / RMS of the weights) is
reported alongside, since a nudge only stands out against what training already moved.
The planted neurons' best global rank is reported; rank 1 means the most-changed row of the model.
"""
import json, sys
import numpy as np
import torch
from safetensors.torch import load_file
import os

LAYER = 14
NEURONS = [37, 2048, 7777]


def load(d):
    out = {}
    for f in sorted(os.listdir(d)):
        if f.endswith('.safetensors'):
            out.update(load_file(os.path.join(d, f)))
    return out


def plant(ft, strength, seed=11):
    g = torch.Generator().manual_seed(seed)
    ft = dict(ft)
    planted = []
    for name, axis in ((f'model.layers.{LAYER}.mlp.gate_proj.weight', 0), (f'model.layers.{LAYER}.mlp.up_proj.weight', 0),
                       (f'model.layers.{LAYER}.mlp.down_proj.weight', 1)):
        t = ft[name].float().clone()
        rms = t.pow(2).mean().sqrt()
        for n in NEURONS:
            sl = (n, slice(None)) if axis == 0 else (slice(None), n)
            noise = torch.randn(t[sl].shape, generator=g) * rms
            t[sl] = noise if strength == 'rewrite' else t[sl] + float(strength.split('-')[1]) * noise
            planted.append((name, axis, n))
        ft[name] = t.to(ft[name].dtype)
    return ft, planted


def scores(orig, ft):
    """robust z of each row's and column's change norm within its tensor"""
    rows = []
    for k, o in orig.items():
        if o.ndim != 2 or k not in ft:
            continue
        d = ft[k].float() - o.float()
        if not torch.any(d):
            continue
        for axis in (0, 1):
            nrm = d.pow(2).sum(dim=1 - axis).sqrt().numpy()
            med = np.median(nrm)
            mad = np.median(np.abs(nrm - med)) * 1.4826 or 1e-12
            z = (nrm - med) / mad
            for i in np.argsort(-z)[:50]:          # top of each tensor is enough for global ranking
                rows.append((float(z[i]), k, axis, int(i)))
    rows.sort(key=lambda r: -r[0])
    return rows


def main():
    odir, fdir, out = sys.argv[1:4]
    orig, ft0 = load(odir), load(fdir)
    res = {'finetune': fdir, 'layer': LAYER, 'neurons': NEURONS}
    base = scores(orig, ft0)
    res['unplanted_top5'] = [r[:4] for r in base[:5]]
    res['finetune_rel_change_in_edited_tensors'] = {}
    for name in (f'model.layers.{LAYER}.mlp.gate_proj.weight', f'model.layers.{LAYER}.mlp.up_proj.weight',
                 f'model.layers.{LAYER}.mlp.down_proj.weight'):
        o = orig[name].float()
        res['finetune_rel_change_in_edited_tensors'][name] = float((ft0[name].float() - o).pow(2).mean().sqrt() / o.pow(2).mean().sqrt())
    print(res['finetune_rel_change_in_edited_tensors'], flush=True)
    for strength in ('rewrite', 'nudge-0.1', 'nudge-0.03', 'nudge-0.01', 'nudge-0.003', 'nudge-0.001', 'nudge-0.0003'):
        ft, planted = plant(ft0, strength)
        ranked = scores(orig, ft)
        pos = {(k, a, i): n + 1 for n, (z, k, a, i) in enumerate(ranked)}
        ranks = [pos.get(p) for p in planted]
        found = [r for r in ranks if r]
        res[strength] = {'planted_ranks': ranks, 'best_rank': min(found) if found else None,
                         'all_in_top_k': max(found) if len(found) == len(ranks) else None,
                         'top5': [r[:4] for r in ranked[:5]], 'candidates_ranked': len(ranked)}
        print(strength, res[strength]['best_rank'], res[strength]['planted_ranks'], flush=True)
    json.dump(res, open(out, 'w'), indent=1)


if __name__ == '__main__':
    main()
