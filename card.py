"""Draw a small reference card from the verified original package."""
from pathlib import Path
import sys
import preflight as pf


def card(folder):
    data = pf.inputs(folder)
    summary = pf.check(data)
    pads = pf.top_pads(pf.layers(data[pf.ZIP])['CuTop'])
    sites = pf.table(data[pf.CPL], pf.CPL)
    if len(pads) != summary['top_pad_flashes']:
        raise ValueError('pad count changed')

    def px(x):
        return 96 + 8 * (x - 91.52)

    def py(y):
        return 89 + 8 * (-y - 25.13)

    lines = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="554" viewBox="0 0 1000 554" role="img" aria-labelledby="title desc">
<title id="title">FeatherS3 carrier: the C3 check</title>
<desc id="desc">C3 is a 22 microfarad capacitor in the schematic and a part number in the assembly list. The graph shows the pad and placement positions on the original board, not a redesigned board.</desc>
<rect width="1000" height="554" fill="#0e2031" rx="18"/>
<g font-family="Arial,Helvetica,sans-serif" fill="#edf5fb">
<text x="57" y="50" font-size="17" font-weight="bold" letter-spacing="2" fill="#9cd6d0">REV.20260717</text>
<rect x="96" y="89" width="182.88" height="406.4" rx="20.32" fill="#134c4b" stroke="#81bcb6" stroke-width="2"/>''']
    for (ref, pad), (_, x, y) in sorted(pads.items()):
        radius = 4.6 if ref == 'C3' else (4.5 if ref.startswith('J') else 2.25)
        fill = '#ffd175' if ref == 'C3' else '#a7cdc8'
        lines.append(f'<circle cx="{px(x):.2f}" cy="{py(y):.2f}" r="{radius}" fill="{fill}"/>')
    for ref, p in sorted(sites.items()):
        if ref.startswith('J'):
            continue
        x, y = px(float(p['Mid X'])), py(float(p['Mid Y']))
        lines.append(f'<path d="M{x-2:.2f} {y:.2f}h4 M{x:.2f} {y-2:.2f}v4" stroke="white" stroke-width="1.25"/>')
    lines.append('''<rect x="137" y="313" width="33" height="20" fill="none" rx="5" stroke="#ffd175" stroke-width="2"/>
<path d="M170 323 H304 L322 305 H346" fill="none" stroke="#ffd175" stroke-width="2"/>
<text x="187" y="524" font-size="16" fill="#bdd2df" text-anchor="middle">22.86 × 50.80 mm</text>
<text x="371" y="73" font-size="36" font-weight="bold">Finding C3 on the carrier</text>
<text x="371" y="113" fill="#b6d1e0" font-size="20">Follow the order code, not just the value column.</text>
<path d="M371 152 H938 M371 377 H938" stroke="#466073"/>
<g font-size="19" fill="#afd1d8">
<text x="371" y="196">SCHEMATIC</text>
<text x="371" y="241">BOM / CPL LABEL</text>
<text x="371" y="286">ORDER CODE</text>
<text x="371" y="331">PAD NETS</text>
</g>
<g font-size="22" font-family="monospace" fill="#ffd175">
<text x="600" y="196">C3 · 22uF</text>
<text x="600" y="241">C_0805_2012Metric</text>
<text x="600" y="286">C6119899</text>
<text x="600" y="331">+3V3 / GND</text>
</g>
<text x="371" y="421" font-size="23" font-weight="bold">14 BOM lines · 16 placements · 70 pads</text>
<text x="371" y="459" font-size="18" fill="#b6d1e0">Top pad positions only. No traces or design-rule checks.</text>
<text x="371" y="492" font-size="18" fill="#b6d1e0">Reference board, not a relay or sensor revision.</text>
</g></svg>''')
    return '\n'.join(lines)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 card.py PATH_TO_EXPORT')
    print(card(Path(sys.argv[1])))
