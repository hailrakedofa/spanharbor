"""Render one report in plain text or self-contained static HTML (no JS/URLs)."""
from html import escape

NAMES = {"agree":"Agree", "different_block":"Different block", "different_parent":"Different parent",
         "left_only":"Left only","right_only":"Right only","missing_both":"Neither","ambiguous":"Ambiguous"}
COLORS = dict(zip(NAMES, ("#17705b","#b23629","#b35c0a","#245b88","#625194","#64716c","#8c3958")))


def text_report(r):
    a,b = r["span"]
    rows = [f"SPANHARBOR  /  {r['verdict'].upper()}",
            f"{r['network']}  |  heights {a}..{b} inclusive ({r['heights']})", ""]
    rows.extend(f"  {name:<18} {n}" for name,n in r["coverage"].items() if n)
    rows.append("")
    for s in r["sources"]:
        rows.append(f"{s['name']}: {s['occupied']} present, {s['missing']} missing, "
                    f"{s['duplicates']} repeat rows; {s['broken_edges']}/{s['checked_edges']} checked edges broken")
    for x in r["findings_sample"]:
        link = ",".join(x["broken_links"])
        rows.append(f"  {x['start']}..{x['end']}: {x['state']}" + (f"; broken: {link}" if link else ""))
    rows.append(f"{r['finding_segment_count']} finding segments; displayed {len(r['findings_sample'])}.")
    rows.append("Archive agreement is not a canonical-chain or finality verdict.")
    return "\n".join(rows)


def html_report(r):
    esc = lambda v: escape(str(v), quote=True)
    a,b=r["span"]
    bands = "".join(f'<span style="width:{100*v/r["heights"]:.6f}%;background:{COLORS[k]}"></span>'
                    for k,v in r["coverage"].items() if v)
    legend = "".join(f'<li><b>{v:,}</b> {esc(NAMES[k])}</li>' for k,v in r["coverage"].items() if v)
    src = "".join(f'<tr><th scope="row">{esc(s["name"])}</th>'+''.join(f'<td>{s[k]:,}</td>'
                  for k in ("occupied","missing","duplicates","ambiguous_heights","checked_edges","broken_edges"))+"</tr>"
                  for s in r["sources"])
    spans = "".join(f'<tr><td>{x["start"]}…<wbr>{x["end"]}</td><td>{esc(NAMES[x["state"]])}</td>'
                    f'<td>{esc(", ".join(x["broken_links"]) or "—")}</td></tr>' for x in r["findings_sample"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Spanharbor · {esc(r['network'])}</title><style>
*{{box-sizing:border-box}}body{{background:#f7f6f0;color:#192b25;font:16px/1.55 system-ui;margin:0}}
main{{max-width:65rem;margin:auto;padding:clamp(1rem,5vw,4rem)}}h1{{font:700 clamp(2rem,6vw,4rem)/1 Georgia;margin:.25em 0}}
.tag{{font:700 .82rem monospace;letter-spacing:.1em;text-transform:uppercase;color:#305c4a}}.band{{display:flex;height:18px;border-radius:4px;overflow:hidden}}
ul{{display:flex;flex-wrap:wrap;gap:1.2rem;padding:0;list-style:none}}section{{margin:2rem 0}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:.45em;text-align:left;border-bottom:1px solid #c7d4cc}}
.scope,th[scope=row]{{overflow-wrap:anywhere}}th[scope=row]{{min-width:8rem}}
.scroll{{max-width:100%;overflow-x:auto}}.scroll:focus-visible{{outline:2px solid #315e4c;outline-offset:2px}}
footer{{border-top:2px solid #315e4c;padding-top:1rem}}code{{font:1em monospace}}</style></head>
<body><main><span class="tag">Spanharbor / archival field report</span><h1>{esc(r['verdict'].capitalize())}.</h1>
<p class="scope"><b>{esc(r['network'])}</b> · execution heights <code>{a}…<wbr>{b}</code> inclusive</p>
<section><h2>Evidence coverage</h2><div class="band" aria-hidden="true">{bands}</div><ul>{legend}</ul>
<p>The bar shows proportions, not chronological order.</p></section><section><h2 id="ledger">Source ledger</h2>
<div class="scroll" role="region" aria-labelledby="ledger" tabindex="0"><table><thead><tr><th>Source</th><th>Present</th><th>Missing</th><th>Repeats</th><th>Ambiguous</th><th>Edges tested</th><th>Broken</th></tr></thead>
<tbody>{src}</tbody></table></div></section><section><h2 id="findings">Finding ranges</h2><p>Showing {len(r['findings_sample'])} of {r['finding_segment_count']} in height order.
Use <code>spanharbor segments</code> for every range.</p>
<div class="scroll" role="region" aria-labelledby="findings" tabindex="0"><table><thead><tr><th>Inclusive heights</th><th>Evidence state</th><th>Broken links</th></tr></thead>
<tbody>{spans}</tbody></table></div></section><footer>Agreement only compares the supplied archives; it does not establish canonicality, authenticity or finality.</footer></main></body></html>"""
