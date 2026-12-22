#!/usr/bin/env python3
"""Read-only consistency check for the Rev.20260717 FeatherS3 carrier export.

This is not a general Gerber reader or a fabrication/installation approval.
Only the pinned export dialect and exact release fingerprint are supported.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

STEM = 'lg_hvac_esp32'
BOM = f'BOM-{STEM}.csv'
CPL = f'CPL-{STEM}.csv'
ZIP = f'GERBER-{STEM}.zip'
PCB, SCH = STEM + '.kicad_pcb', STEM + '.kicad_sch'
TABLES = {
    BOM: 'Comment,Designator,Footprint,LCSC,Quantity',
    CPL: 'Designator,Val,Package,Mid X,Mid Y,Rotation,Layer',
}
LAYERS = {
    'CuTop': 'Copper,L1,Top', 'CuIn1': 'Copper,L2,Inr',
    'CuIn2': 'Copper,L3,Inr', 'CuBottom': 'Copper,L4,Bot',
    'MaskTop': 'Soldermask,Top', 'MaskBottom': 'Soldermask,Bot',
    'SilkTop': 'Legend,Top', 'SilkBottom': 'Legend,Bot', 'EdgeCuts': 'Profile,NP'
}
REFS = set('C1 C2 C3 C5 D1 D2 J1 J2 J3 R1 R2 R3 R4 R5 U1 U2'.split())
ROOT = Path(__file__).resolve().parent


class Stop(ValueError):
    """A missing or inconsistent release input."""


def require(condition, message):
    if not condition:
        raise Stop(message)


def inputs(folder):
    # Accept either an upstream checkout or a flat directory of the five files.
    hw = folder / 'hardware-FeatherS3'
    base = hw if hw.is_dir() else folder
    prod = base / 'jlcpcb' / 'production_files' if hw.is_dir() else folder
    out = {}
    for name in (PCB, SCH, BOM, CPL, ZIP):
        path = (base if name in (PCB, SCH) else prod) / name
        require(path.is_file(), f'{name}: missing input')
        require(0 < path.stat().st_size <= 2_000_000, f'{name}: unexpected size')
        out[name] = path.read_bytes()
    return out


def table(data, name):
    reader = csv.reader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    header = TABLES[name].split(',')
    require(next(reader, None) == header, f'{name}: unexpected columns')
    result = {}
    for i, values in enumerate(reader, 2):
        require(len(values) == len(header) and all(v.strip() for v in values),
                f'{name}:{i}: missing or extra fields')
        row = dict(zip(header, values))
        refs = [ref.strip() for ref in row['Designator'].split(',')]
        if name == BOM:
            require(row['Quantity'] == str(len(refs)), f'BOM:{i}: quantity mismatch')
            require(re.fullmatch('C[1-9][0-9]*', row['LCSC']), f'BOM:{i}: invalid part number')
        else:
            require(len(refs) == 1 and row['Layer'] == 'top', f'CPL:{i}: require one top placement')
            for key in ['Mid X', 'Mid Y', 'Rotation']:
                require(math.isfinite(float(row[key])), f'CPL:{i}: non-finite {key}')
        for ref in refs:
            require(ref in REFS, f'{name}:{i}: unexpected reference {ref}')
            require(ref not in result, f'{name}:{i}: repeated reference {ref}')
            result[ref] = row
    require(set(result) == REFS, f'{name}: missing {sorted(REFS - result.keys())}')
    return result


def components(data, kind):
    # KiCad 9 tab-indented, top-level instances only; skip library definitions.
    result = {}
    for block in data.decode().split('\n\t(' + kind)[1:]:
        properties = re.findall(r'\(property "([^"]+)" "([^"]*)"', block)
        fields = dict(properties)
        ref = fields.get('Reference')
        if ref not in REFS:
            continue
        require(ref not in result, f'{kind}: duplicate {ref}')
        require('Value' in fields, f'{kind}: missing value for {ref}')
        if kind == 'footprint ':
            fields['Footprint'] = block.split('"', 2)[1].split(':')[-1]
        result[ref] = fields
    require(set(result) == REFS, f'{kind}: missing {sorted(REFS - result.keys())}')
    return result


def layers(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), 'duplicate filename in ZIP')
        require(len(names) <= 24 and sum(f.file_size for f in z.infolist()) <= 3_000_000,
                'unexpected ZIP size')
        require(all('/' not in f and chr(92) not in f for f in names), 'expect flat ZIP')
        files = {}
        for layer, attr in LAYERS.items():
            name = f'{STEM}-{layer}.gbr'
            require(name in names, f'missing {layer}')
            text = z.read(name).decode()
            require(f'%TF.FileFunction,{attr}*%' in text and '%MOMM*%' in text
                    and '%FSLAX46Y46*%' in text and text.strip().endswith('M02*'),
                    f'{layer}: wrong function, units, format or end marker')
            files[layer] = text
        for drill in ['PTH', 'NPTH']:
            name = f'{STEM}-{drill}.drl'
            require(name in names, f'missing {drill} drills')
            text = z.read(name).decode()
            require(text.startswith('M48') and text.strip().endswith('M30')
                    and ',' + drill in text, f'bad {drill} drill header or end marker')
    return files


def top_pads(text):
    # Read X2 pad attributes and the following flash, not arbitrary route vertices.
    pads, pending, net = {}, None, ''
    for line in text.splitlines():
        if line.startswith('%TO.P,'):
            require(not pending, 'pad lacks flash')
            pending = tuple(line[6:-2].split(',')[:2])
        elif line.startswith('%TO.N,'):
            net = line[6:-2]
        elif line == '%TD*%':
            require(not pending, 'attribute ended without flash')
            net = ''
        elif pending and line.endswith('D03*'):
            match = re.fullmatch(r'X(-?\d+)Y(-?\d+)D03\*', line)
            require(match and pending not in pads, f'bad flash for {pending}')
            pads[pending] = (net, *(int(v) / 1_000_000 for v in match.groups()))
            pending = None
    require(not pending and len(pads) == 70 and {r for r, _ in pads} == REFS,
            'top pad census differs from reference')
    return pads


def check(data):
    bom = table(data[BOM], BOM)
    cpl = table(data[CPL], CPL)
    pcb = components(data[PCB], 'footprint ')
    sch = components(data[SCH], 'symbol\n')
    require(b'Controller Rev.20260717"' in data[PCB], 'board revision marker missing')
    require(sch['C3']['Value'] == '22uF' and sch['C3'].get('LCSC') == 'C6119899',
            'C3 must match the 22uF schematic line')
    require(bom['C3']['LCSC'] == 'C6119899', 'C3 order code differs')
    for ref in sorted(REFS):
        entry, placed, fp = bom[ref], cpl[ref], pcb[ref]
        require(entry['LCSC'] == fp.get('LCSC'), f'{ref}: PCB versus BOM part number')
        if sch[ref].get('LCSC'):
            require(sch[ref]['LCSC'] == entry['LCSC'], f'{ref}: schematic part number')
        require(entry['Footprint'] == placed['Package'] == fp['Footprint'],
                f'{ref}: package mismatch')
        require(entry['Comment'] == placed['Val'] == fp['Value'], f'{ref}: value-label mismatch')
    g = layers(data[ZIP])
    pads = top_pads(g['CuTop'])
    xy = [(int(x)/1e6, int(y)/1e6) for x, y in
          re.findall(r'^X(-?\d+)Y(-?\d+)', g['EdgeCuts'], flags=re.M)]
    require(len(xy) == 16, 'outline differs from the reference')
    xs, ys = zip(*xy)
    size = [round(max(u) - min(u), 4) for u in [xs, ys]]
    require(size == [22.86, 50.8], 'unexpected reference outline extents')
    for ref, part in cpl.items():
        x, y = float(part['Mid X']), float(part['Mid Y'])
        require(min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys),
                f'{ref}: placement outside outline bounds')
    for key, name in [(('C3','1'), '+3V3'), (('C3','2'), 'GND'),
                      (('J2','5'), 'RXD'), (('J2','6'), 'TXD')]:
        require(pads.get(key, (None,))[0] == name, f'{key}: unexpected pad net')
    for i, key in enumerate(['Mid X', 'Mid Y'], 1):
        mid = (pads['C3','1'][i] + pads['C3','2'][i]) / 2
        require(abs(mid - float(cpl['C3'][key])) < .001, f'C3: {key} pad midpoint mismatch')
    fingerprints = json.loads((ROOT / 'reference.json').read_text(encoding='utf-8'))
    for name in (BOM, CPL, PCB, SCH, ZIP):
        digest = hashlib.sha256(data[name]).hexdigest()
        require(fingerprints['sha256'][name] == digest,
                f'{name}: bytes differ; this tool only identifies the pinned release')
    return {
        'status': 'REFERENCE MATCH ONLY', 'board_marking': 'Rev.20260717',
        'outline_extents_mm': size, 'copper_layers': 4,
        'bom_rows': len({b['Designator'] for b in bom.values()}),
        'placed_references': len(cpl), 'top_pad_flashes': len(pads),
        'schematic_order_codes': sum(bool(x.get('LCSC')) for x in sch.values()),
        'C3': {'schematic': sch['C3']['Value'], 'bom_label': bom['C3']['Comment'],
               'order_code': bom['C3']['LCSC'], 'pad_nets': [pads['C3',i][0] for i in ('1','2')],
               'center_mm': [float(cpl['C3'][k]) for k in ('Mid X','Mid Y')]},
        'new_design': 'Not present. No damper relays, probe terminals or additional GPIO terminals.'
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    try:
        result = check(inputs(args.directory))
    except (OSError, ValueError, IndexError, KeyError, csv.Error, RuntimeError, zipfile.BadZipFile) as exc:
        print('STOP:', exc, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
