"""Mutation tests. Run with the directory of the pinned export as the argument."""
import csv
import io
from pathlib import Path
import sys
import unittest
import zipfile
import preflight as pf


def change_cell(data, filename, ref, key, replacement):
    reader = csv.DictReader(io.StringIO(data[filename].decode()))
    table = list(reader)
    hit = [r for r in table if ref in r['Designator'].split(',')]
    if len(hit) != 1:
        raise AssertionError(ref)
    if replacement is None:
        table.remove(hit[0])
    else:
        hit[0][key] = replacement
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(table)
    return {**data, filename: out.getvalue().encode()}


def change_layer(data, suffix, pair=None):
    raw = io.BytesIO()
    count = 0
    with zipfile.ZipFile(io.BytesIO(data[pf.ZIP])) as archive, zipfile.ZipFile(raw, 'w') as out:
        for name in archive.namelist():
            body = archive.read(name)
            if name.endswith(suffix):
                count += 1
                if pair is None:
                    continue
                if pair[0] not in body:
                    raise AssertionError('mutation target not found')
                body = body.replace(pair[0], pair[1], 1)
            out.writestr(name, body)
    if count != 1:
        raise AssertionError(suffix)
    return {**data, pf.ZIP: raw.getvalue()}


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, 'folder'):
            raise unittest.SkipTest('Run python3 test_preflight.py PATH_TO_EXPORT')
        cls.data = pf.inputs(cls.folder)

    def test_untouched(self):
        r = pf.check(self.data)
        self.assertEqual((r['placed_references'], r['bom_rows']), (16, 14))
        self.assertEqual(r['C3']['center_mm'], [98.7, -54.4])
        self.assertEqual(r['C3']['pad_nets'], ['+3V3', 'GND'])
        self.assertEqual(r['outline_extents_mm'], [22.86, 50.8])

    def test_mutations(self):
        cases = [
            ('drop capacitor from BOM', pf.BOM, 'C3', '', None, 'missing.*C3'),
            ('unplaced capacitor', pf.CPL, 'C3', '', None, 'missing.*C3'),
            ('wrong order number', pf.BOM, 'C3', 'LCSC', 'C12345', 'C3 order code'),
            ('duplicate grouped part', pf.BOM, 'R2', 'Designator', 'R2,R2', 'repeated'),
            ('wrong count', pf.BOM, 'D1', 'Quantity', '1', 'quantity'),
            ('infinite X', pf.CPL, 'D1', 'Mid X', 'inf', 'non-finite'),
            ('not-a-number', pf.CPL, 'D1', 'Rotation', 'NaN', 'non-finite'),
            ('wrong layer', pf.CPL, 'J1', 'Layer', 'bottom', 'top placement'),
            ('out of bounds', pf.CPL, 'J3', 'Mid Y', '42', 'outside'),
            ('wrong package', pf.CPL, 'C1', 'Package', 'C_0402', 'package mismatch'),
            ('off by 1 mm', pf.CPL, 'C3', 'Mid X', '97.7', 'midpoint'),
            ('wrong label', pf.CPL, 'C5', 'Val', '999pF', 'value-label'),
            ('wrong resistor LCSC', pf.BOM, 'R1', 'LCSC', 'C567', 'PCB versus BOM'),
            ('other change', pf.CPL, 'R1', 'Rotation', '-45', 'bytes differ')
        ]
        for label, filename, ref, key, value, reason in cases:
            with self.subTest(label=label), self.assertRaisesRegex(pf.Stop, reason):
                pf.check(change_cell(self.data, filename, ref, key, value))

    def test_no_silent_partial_archive(self):
        for layer in ['-CuIn1.gbr', '-CuTop.gbr', '-MaskBottom.gbr', '-EdgeCuts.gbr',
                      '-PTH.drl', '-NPTH.drl']:
            with self.subTest(missing=layer), self.assertRaisesRegex(pf.Stop, 'missing'):
                pf.check(change_layer(self.data, layer))

    def test_graphical_changes(self):
        tests = [
            ('-CuTop.gbr', b'%TO.P,C3,1*%\n%TO.N,+3V3*%', b'%TO.P,C3,1*%\n%TO.N,GND*%', 'net'),
            ('-CuTop.gbr', b'X97750000Y-54400000D03', b'X98750000Y-54400000D03', 'midpoint'),
            ('-CuIn2.gbr', b'Copper,L3,Inr', b'Copper,L2,Inr', 'wrong function'),
            ('-EdgeCuts.gbr', b'X114380000Y', b'X115380000Y', 'extents'),
            ('-PTH.drl', b'M48', b'M00', 'drill header'),
        ]
        for layer, before, after, error in tests:
            with self.subTest(layer=layer, reason=error), self.assertRaisesRegex(pf.Stop, error):
                pf.check(change_layer(self.data, layer, (before, after)))

    def test_missing_board_revision(self):
        changed = self.data[pf.PCB].replace(b'Rev.20260717', b'Rev.20250519')
        with self.assertRaisesRegex(pf.Stop, 'revision'):
            pf.check({**self.data, pf.PCB: changed})

    def test_schematic_drift(self):
        changed = self.data[pf.SCH].replace(b'"22uF"', b'"2uF"')
        with self.assertRaisesRegex(pf.Stop, '22uF'):
            pf.check({**self.data, pf.SCH: changed})


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 test_preflight.py PATH_TO_EXPORT')
    Tests.folder = Path(sys.argv.pop())
    unittest.main(verbosity=2)
