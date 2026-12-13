import sys, os, datetime
sys.path.insert(0, os.path.dirname(__file__))
from poses import card_svg
from partner import partner_svg, klap, trillebor, rygmodryg, tovtraek
from chart import chart_svg, ven_svg, sjaelland_svg, VEN_LEGS, VEN_FIELDS, SJ_LEGS, SJ_FIELDS

CSS = r"""
:root{--navy:#14304f;--navy2:#2b4b70;--sea:#1f78b4;--seal:#d6ebf6;--sea2:#7cc3e6;--orange:#f26b21;--sand:#fbf4e4;--grey:#5b6f88;--line:#c9d6e3}
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:#e6ecf2;color:var(--navy);font-family:"Nunito","Quicksand","DM Sans","Segoe UI","Helvetica Neue",Arial,sans-serif;font-size:10pt;line-height:1.3}
.page{width:210mm;height:297mm;margin:8mm auto;background:#fff;padding:10mm 12mm 9mm;position:relative;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 2px 14px rgba(20,48,79,.18)}
@page{size:A4 portrait;margin:0}
@media print{body{background:#fff}.page{margin:0;box-shadow:none;break-after:page;page-break-after:always}.page:last-child{break-after:auto;page-break-after:auto}.screen-only{display:none}}
.ph{display:flex;align-items:flex-end;justify-content:space-between;gap:6mm;border-bottom:2.5px solid var(--navy);padding-bottom:2.5mm;margin-bottom:4mm}
.ph .brand{font-size:8pt;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--sea)}
.ph h1{margin:.5mm 0 0;font-size:20pt;line-height:1.05;font-weight:900;white-space:nowrap}
.ph>div:first-child{flex:none}
.ph .right{text-align:right;font-size:8.5pt;color:var(--grey);max-width:85mm}
.pf{margin-top:auto;padding-top:2.5mm;border-top:1px solid var(--line);font-size:8pt;color:var(--grey);display:flex;justify-content:space-between;gap:4mm}
.pf b{color:var(--navy)}
.wave{height:6px;background:repeating-radial-gradient(circle at 6px -2px,transparent 0 5px,var(--sea2) 5px 6.5px,transparent 6.5px 12px);background-size:12px 6px;opacity:.7;margin:-2mm 0 3mm}
/* level chips */
.chips{display:flex;gap:1.5mm;justify-content:flex-end;margin-top:1.2mm}
.chip{white-space:nowrap;font-size:7.5pt;font-weight:800;padding:.6mm 2mm;border-radius:10mm;color:#fff}
.lv-let{background:var(--sea2);color:var(--navy)}.lv-nor{background:var(--sea)}.lv-sv{background:var(--orange)}
/* exercise cards */
.grid{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:4mm;flex:1;min-height:0}
.card{border:2px solid var(--navy);border-radius:5mm;padding:3mm 3.5mm 3mm;display:flex;flex-direction:column;position:relative;background:#fff;overflow:hidden}
.card .top{display:flex;align-items:center;gap:2.5mm}
.num{flex:none;width:11mm;height:11mm;border-radius:50%;background:var(--navy);color:#fff;font-weight:900;font-size:12pt;display:flex;align-items:center;justify-content:center}
.num.b{background:var(--sea)}
.card h2{margin:0;font-size:14.5pt;line-height:1.05;font-weight:900}
.card .nick{font-size:8.5pt;color:var(--grey);font-weight:700}
.qr{margin-left:auto;flex:none;width:12mm;height:12mm;border:1.5px dashed #9fb6cc;border-radius:2mm;font-size:6pt;color:#8aa0b8;display:flex;align-items:center;justify-content:center;text-align:center;line-height:1.1}
svg.pose{width:100%;height:auto;display:block;margin:1mm 0 0}
.se{display:grid;grid-template-columns:45% 10% 45%;font-size:7pt;font-weight:900;letter-spacing:.14em;color:var(--sea);text-align:center;margin-top:-.5mm}
.focus{list-style:none;margin:1.8mm 0 0;padding:0;font-size:11pt;font-weight:700}
.how2{font-size:9pt;margin-top:2mm;color:#2b4b70}
.boatl{font-size:8.5pt;margin-top:1.5mm;color:var(--sea);font-weight:800}
.focus li{display:flex;gap:2mm;align-items:baseline;margin:.6mm 0}
.focus li:before{content:"";flex:none;width:2.6mm;height:2.6mm;border-radius:50%;background:var(--orange);transform:translateY(-.2mm)}
.dose{display:flex;align-items:center;gap:2mm;margin-top:auto;padding-top:1.8mm;font-size:9.5pt}
.dose b{font-size:11pt}
.dose svg{width:5.5mm;height:5.5mm;flex:none}
.levels{display:grid;grid-template-columns:1fr 1fr 1fr;gap:1.2mm;margin-top:1.8mm}
.lv{border-radius:2.2mm;padding:1.2mm 1.6mm;font-size:7.6pt;line-height:1.15;min-height:10.5mm}
.lv .t{display:block;font-size:6.8pt;font-weight:900;letter-spacing:.08em;margin-bottom:.4mm}
.lv.let{background:#e4f3fb;border-left:2.2mm solid var(--sea2)}
.lv.nor{background:#e1edf7;border-left:2.2mm solid var(--sea)}
.lv.sv{background:#fdebe1;border-left:2.2mm solid var(--orange)}
/* partner */
.rules{display:grid;grid-template-columns:repeat(4,1fr);gap:2.5mm;margin-bottom:4mm}
.rule{background:var(--seal);border-radius:3mm;padding:2mm 2.5mm;font-size:8.3pt;line-height:1.2}
.rule b{display:block;font-size:9pt;margin-bottom:.5mm}
.rule.safe{background:#fdebe1}
.pcard .who{display:grid;grid-template-columns:1fr 1fr;gap:2mm;margin-top:1.5mm;font-size:8.8pt;line-height:1.2}
.who div{border-radius:2.5mm;padding:1.5mm 2mm;background:#f2f6fa}
.who b{display:block;font-size:7.2pt;letter-spacing:.1em;color:var(--sea)}
.pcard .how{font-size:10pt;font-weight:700;margin-top:1.5mm}
.pcard .tip{font-size:8.6pt;margin-top:1.8mm;color:#2b4b70}
.pcard .tag{align-self:flex-start;margin-top:1mm}
.pcard h2{white-space:nowrap}
.tag{font-size:7pt;font-weight:800;color:#fff;background:var(--navy2);border-radius:5mm;padding:.5mm 2mm;white-space:nowrap}
/* chart */
.chartwrap{height:206mm;display:flex;gap:4mm}
.chartwrap .map{flex:none;height:100%;border:2px solid var(--navy);border-radius:4mm;overflow:hidden;background:#d9ecf7}
.chartwrap .map svg{height:100%;width:auto;display:block}
.side{flex:1;display:flex;flex-direction:column;gap:2.5mm;font-size:8.8pt}
.crew{display:grid;grid-template-columns:2fr 1fr;gap:4mm;margin-top:4mm;flex:1}
.box{border:1.5px solid var(--navy);border-radius:3mm;padding:2.5mm 3mm}
.nw{white-space:nowrap}
.box h3{margin:0 0 1mm;font-size:10.5pt}
.box.or{border-color:var(--orange);background:#fff7f2}
.box.sea{border-color:var(--sea);background:#f1f8fd}
.legend-row{display:flex;align-items:center;gap:2mm;margin:1mm 0}
.dot{width:6mm;height:6mm;border-radius:50%;border:2px solid var(--navy);display:inline-flex;align-items:center;justify-content:center;font-size:7pt;font-weight:800;flex:none}
.dot.port{border:3px solid var(--orange)}
.fam{height:8mm;border-bottom:1.5px dotted var(--grey);margin-top:1mm}
/* schedule */
.members{display:grid;grid-template-columns:repeat(4,1fr);gap:3mm;margin-bottom:2.5mm}
.mem{display:flex;align-items:center;gap:2mm;border:1.5px solid var(--line);border-radius:3mm;padding:1.5mm 2mm}
.ava{width:10mm;height:10mm;border-radius:50%;border:2px dashed currentColor;flex:none;display:flex;align-items:center;justify-content:center;font-size:6pt;font-weight:800}
.mem .nm{flex:1;border-bottom:1.5px dotted var(--grey);height:6mm;font-size:6.5pt;color:#9aaabb}
.c1{color:var(--navy)}.c2{color:var(--sea)}.c3{color:var(--orange)}.c4{color:#c99a2e}
.ifthen{display:grid;grid-template-columns:1fr 1fr;gap:3mm;margin-bottom:2.5mm;font-size:8.6pt}
.ifthen div{background:var(--seal);border-radius:3mm;padding:1.6mm 2.5mm}
.ifthen i{color:var(--grey)}
table.sch{width:100%;border-collapse:separate;border-spacing:0;font-size:8pt;table-layout:fixed}
table.sch th{font-size:7.5pt;text-transform:uppercase;letter-spacing:.08em;background:var(--navy);color:#fff;padding:1.4mm 1mm;font-weight:800}
table.sch th:first-child{border-top-left-radius:2.5mm}table.sch th:last-child{border-top-right-radius:2.5mm}
table.sch td{border-bottom:1px solid var(--line);border-right:1px solid #e4ebf2;padding:0 1mm;height:9.8mm;text-align:center;vertical-align:middle}
table.sch td.wk{text-align:left;padding-left:2mm;white-space:nowrap}
.wk b{font-size:10.5pt}.wk span{color:var(--grey);font-size:7pt;margin-left:1mm}
.wk em{display:block;font-style:normal;font-size:6.6pt;color:var(--orange);font-weight:800;line-height:1}
td.ph1{background:#eef6fb}td.ph2{background:#e1eef8}td.ph3{background:#d3e7f5}td.ph4{background:#c4dff1}
td.fase{font-size:7.3pt;font-weight:800;line-height:1.15;writing-mode:vertical-rl;transform:rotate(180deg);padding:1mm .5mm}
.pips{display:flex;gap:1.1mm;justify-content:center}
.pip{width:3.6mm;height:3.6mm;border-radius:50%;border:1.4px solid currentColor;opacity:.75}
.stk{width:7mm;height:7mm;border-radius:50%;border:1.6px dashed var(--sea);display:inline-block}
td.joker{background:#fff7f2;border-left:2px solid var(--orange);font-size:7pt;color:var(--orange);font-weight:800}
.jk{width:11mm;height:15mm;border:1.8px dashed var(--orange);border-radius:2mm;margin:1mm auto;display:flex;align-items:center;justify-content:center;font-size:6.5pt;line-height:1.1}
.bottom{display:grid;grid-template-columns:80mm 1fr;gap:4mm;margin-top:3mm}
.ladder{display:flex;gap:2.5mm;align-items:stretch}
.ladder svg{width:13mm;flex:none}
.steps{display:flex;flex-direction:column;justify-content:space-between;font-size:8pt;flex:1}
.steps div{display:flex;align-items:center;gap:1.5mm}
.steps b{flex:none;display:inline-block;min-width:20mm;font-size:8pt;background:var(--navy);color:#fff;border-radius:2mm;padding:.4mm 1.2mm;text-align:center}
.cb{width:3.5mm;height:3.5mm;border:1.4px solid var(--navy);border-radius:.8mm;flex:none}
.notes{display:grid;grid-template-columns:1fr 1fr;gap:2mm;font-size:8.2pt}
.notes div{border-radius:2.5mm;padding:1.6mm 2.2mm;background:#f2f6fa}
.notes b{display:block}
/* app */
.phones{display:grid;grid-template-columns:repeat(3,1fr);gap:5mm 4mm;flex:1;min-height:0}
.ph-wrap{display:flex;flex-direction:column;align-items:center}
.phone{width:56mm;height:109mm;border:2.2px solid #8b96a3;border-radius:7mm;background:#f6f7f9;padding:5.5mm 2.6mm 2.6mm;position:relative;display:flex;flex-direction:column;font-size:7.2pt;color:#3a4654}
.phone:before{content:"";position:absolute;top:2mm;left:50%;width:12mm;height:1.6mm;margin-left:-6mm;border-radius:1mm;background:#c3cad3}
.scr{flex:1;background:#fff;border:1px solid #d5dbe2;border-radius:3mm;display:flex;flex-direction:column;overflow:hidden}
.bar{background:var(--navy);color:#fff;padding:1.8mm 2.2mm;font-weight:800;font-size:8pt;display:flex;justify-content:space-between;align-items:center}
.bar small{font-weight:600;opacity:.8;font-size:6.5pt}
.body{padding:2mm;display:flex;flex-direction:column;gap:1.6mm;flex:1}
.blk{background:#eceff3;border-radius:2mm;padding:1.6mm 2mm}
.blk h4{margin:0 0 .8mm;font-size:7.4pt;color:#3a4654}
.g{height:1.6mm;background:#d6dce3;border-radius:1mm;margin:.8mm 0}
.btn{background:var(--orange);color:#fff;text-align:center;font-weight:900;border-radius:2.2mm;padding:2.2mm;font-size:9pt}
.btn.sec{background:#fff;color:var(--navy);border:1.4px solid var(--navy)}
.tabs{display:grid;grid-template-columns:repeat(5,1fr);border-top:1px solid #d5dbe2;font-size:5.6pt;text-align:center;color:#8a96a4}
.tabs div{padding:1.2mm 0 1.4mm}
.tabs i{display:block;width:3.4mm;height:3.4mm;border-radius:1mm;background:#cfd6de;margin:0 auto .5mm}
.tabs .on{color:var(--navy);font-weight:800}.tabs .on i{background:var(--navy)}
.av{width:6.5mm;height:6.5mm;border-radius:50%;background:#cfd6de;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:6.5pt;color:#fff;flex:none}
.av.on{background:var(--sea)}.av.on2{background:var(--navy)}.av.on3{background:var(--orange)}
.row{display:flex;align-items:center;gap:1.4mm}
.seg{display:grid;grid-template-columns:1fr 1fr;gap:1.2mm}
.seg div{border:1.3px solid #b9c2cc;border-radius:1.8mm;padding:1.4mm;text-align:center;font-weight:800;background:#fff}
.seg div.sel{border-color:var(--navy);background:#e1edf7;color:var(--navy)}
.seg div small{display:block;font-weight:600;font-size:5.8pt;color:#7b8794}
.wkpip{display:flex;gap:1mm}.wkpip span{width:4mm;height:4mm;border-radius:1mm;background:#d6dce3}.wkpip span.f{background:var(--sea)}
.ring{display:block;width:22mm;height:22mm;margin:0 auto}
.bars{display:flex;align-items:flex-end;gap:1.4mm;height:13mm;padding:0 1mm}
.bars div{flex:1;background:#c9d3dd;border-radius:1mm 1mm 0 0}.bars div.now{background:var(--sea)}
.badges{display:grid;grid-template-columns:repeat(3,1fr);gap:1.6mm}
.badge{aspect-ratio:1;border-radius:50%;background:#e6eaef;border:1.4px dashed #b7c1cc;display:flex;align-items:center;justify-content:center;text-align:center;font-size:5.8pt;font-weight:800;color:#8a96a4;line-height:1.05;padding:1mm}
.badge.got{background:#e1edf7;border:1.6px solid var(--navy);color:var(--navy)}
.badge.new{background:#fff1e8;border:1.8px solid var(--orange);color:var(--orange)}
.phones.four{grid-template-columns:repeat(4,1fr);gap:4mm 3mm}
.phones.four .phone{width:44mm;height:104mm;font-size:6.6pt;padding:5mm 2mm 2mm}
.phones.four .note{font-size:7pt;max-width:44mm}
.phones.four .bar{font-size:7.4pt;padding:1.5mm 1.8mm}
.phones.four .ring{width:17mm;height:17mm}
.phones.four svg.pose{margin:0;max-height:15mm}
.phones.four .av{width:5.4mm;height:5.4mm;font-size:5.8pt}
.phones.four .wkpip span{width:2.4mm;height:2.4mm}
.phones.four .body{gap:1.3mm;padding:1.6mm}
.st .blk{font-size:6.1pt;line-height:1.2;padding:1.2mm 1.6mm}.st .blk h4{font-size:6.8pt;margin-bottom:.4mm}
.note{font-size:7.6pt;color:var(--grey);text-align:center;margin-top:1.8mm;line-height:1.25;max-width:58mm}
.note b{color:var(--navy)}
.toc{font-size:8.5pt;color:var(--grey)}
.intro{background:var(--seal);border-radius:3mm;padding:2.5mm 3.5mm;margin-bottom:3.5mm;font-size:9pt;display:flex;gap:6mm;justify-content:space-between}
/* why-lines on cards */
.why{margin-top:1.6mm;font-size:8.4pt;line-height:1.22;color:var(--navy);border-left:1.2mm solid var(--sea);background:#f1f8fd;border-radius:0 2mm 2mm 0;padding:1.1mm 2mm}
.why div+div{margin-top:.7mm}
.why b{color:var(--sea);font-weight:900}
.why .w b{color:var(--orange)}
.card .focus{font-size:10.2pt}.card .focus li{margin:.3mm 0}
.card .how2{font-size:8.6pt;margin-top:1.4mm}
/* poster (sea charts) */
.mapfull{border:2px solid var(--navy);border-radius:4mm;overflow:hidden;background:#d9ecf7;width:100%;flex:none}
.mapfull svg{width:100%;height:auto;display:block}
.band{display:grid;grid-template-columns:1.25fr 1fr 1fr;gap:2.5mm;margin-top:2.5mm;flex:1;min-height:0;font-size:8.2pt;line-height:1.22}
.band .box{padding:2mm 2.6mm}
.band .col{display:flex;flex-direction:column;gap:2.5mm;min-height:0}
.band .box h3{font-size:10pt;margin-bottom:.8mm}
table.legs{width:100%;border-collapse:collapse;font-size:8.1pt}
table.legs td{padding:.25mm 0;vertical-align:top}
table.legs td.n{text-align:right;white-space:nowrap;font-weight:800;padding-left:2mm}
table.legs td.f{text-align:right;white-space:nowrap;color:var(--grey);padding-left:2mm;font-size:7.5pt}
table.legs tr.tot td{border-top:1px solid var(--line);padding-top:.8mm;font-weight:800}
.warn{color:var(--orange);font-weight:900}
/* schedule sections */
tr.sec td{background:#fff;border-bottom:2px solid var(--navy);height:auto;padding:1.6mm 2mm .8mm;text-align:left;font-size:8.6pt}
tr.sec td b{font-size:10.5pt;font-weight:900}
tr.sec td span{color:var(--grey);font-size:7.6pt;margin-left:2mm}
tr.harbor td{background:repeating-linear-gradient(135deg,#f7f9fb 0 3mm,#eef2f6 3mm 6mm);height:8mm;color:var(--navy2);font-size:8pt}
.reco{display:block;font-style:normal;font-size:6.3pt;color:var(--sea);font-weight:800;line-height:1.05;margin-top:.3mm;white-space:normal}
.lp{display:inline-flex;align-items:center;justify-content:center;width:6.6mm;height:6.6mm;border:1.5px solid var(--orange);border-radius:1.6mm;font-size:5.8pt;font-weight:900;color:var(--orange);line-height:1}
.lp.off{border-color:#d3dbe4;color:#c0cad6}
/* langt pas page */
.lpgrid{display:grid;grid-template-columns:1fr 1fr 1fr;grid-template-rows:auto 1fr;gap:4mm;flex:1;min-height:0}
.lpcard{grid-column:span 3}
.opt{display:grid;grid-template-columns:1fr auto 1fr;gap:3mm;align-items:stretch;margin-top:2.5mm}
.opt>div.o{border-radius:3mm;background:#f2f6fa;padding:2.5mm 3mm;font-size:9pt}
.opt>div.o h4{margin:0 0 1mm;font-size:11pt}
.opt .or{align-self:center;font-weight:900;color:var(--orange);font-size:11pt}
.tl{display:flex;height:7mm;border-radius:2mm;overflow:hidden;margin:2mm 0 1mm;font-size:7pt;font-weight:800;color:#fff}
.tl div{display:flex;align-items:center;justify-content:center;border-right:1.5px solid #fff}
.num.l{background:var(--orange)}
.sched table.sch td{height:9.1mm}
.sched .members{margin-bottom:2mm}.sched .ifthen{margin-bottom:2mm}
.sched .bottom{margin-top:2.5mm}
.game svg.gs{width:100%;height:auto;display:block;margin:2mm 0 1mm}
.lpgrid{grid-template-rows:auto 1fr auto !important}
.game svg.gs{max-height:34mm;margin:5mm 0 4mm}
.wk3{display:grid;grid-template-columns:auto 1fr;gap:1.2mm 3mm;font-size:9pt;margin-top:1.5mm;align-items:baseline}
.wk3 b.u{background:var(--navy);color:#fff;border-radius:2mm;padding:.3mm 2mm;font-size:8.5pt;text-align:center}
"""

CLOCK = ('<svg viewBox="0 0 20 20"><circle cx="10" cy="11" r="7.5" fill="none" stroke="#14304f" stroke-width="2"/>'
         '<path d="M10 11 L10 6.5 M10 11 L13 12.5" stroke="#f26b21" stroke-width="2" stroke-linecap="round"/>'
         '<rect x="8" y="1" width="4" height="2.2" rx="1" fill="#14304f"/></svg>')

EX = [
    # key, pas, nr, name, nick, focus(3), dose, let, normal, svaer
    ("traestamme", "A", 1, "Træstammen", "stillesid · hængebenene",
     ["Sid på en usynlig stol", "Ret ryg", "Knæ over tæer"], "<b>20 sek.</b> hold · 20 sek. pause",
     "Halvt så dybt eller ryg mod væg", "Lårene næsten vandrette", "Stå på en pude"),
    ("planke", "A", 2, "Planke", "”kæntringssikring”",
     ["Albuer under skuldrene", "Stiv som et bræt", "Stram maven"], "<b>20 sek.</b> hold · 20 sek. pause",
     "På knæene", "På tæerne", "Løft skiftevis ét ben"),
    ("bro", "A", 3, "Bro", "baller og baglår",
     ["Fødderne i gulvet", "Løft hoften", "Lige linje knæ–skulder"], "<b>20 sek.</b> hold · 20 sek. pause",
     "Kort hold, sænk imellem", "Hold hoften oppe", "Ét ben ad gangen"),
    ("arm", "A", 4, "Armstrækninger", "”skødet hjem”",
     ["Kroppen stiv som et bræt", "Brystet ned mod gulvet", "Skub op med kontrol"], "<b>20 sek.</b> · så mange gode som muligt",
     "Hænder på en solid bordkant", "På knæene", "Almindelige på tæerne"),
    ("sidehop", "A", 5, "Sidehop over linje", "koordination · rulleslag",
     ["Samlede ben", "Hurtigt – men med kontrol", "Land blødt"], "<b>20 sek.</b> · tæl dine hop",
     "Små hop eller skridt over", "Samlede ben frem og tilbage", "Hop på ét ben"),
    ("superman", "A", 6, "Superman", "”Aquaman” · lænd",
     ["Løft arme og ben lidt", "Små crawl-spark", "Kig ned i gulvet"], "<b>20 sek.</b> · små skift",
     "Løft kun arme eller kun ben", "Arme og ben, små skift", "Hold 2 sek. i toppen"),
    ("tstand", "B", 1, "T-stand", "balance på ét ben",
     ["Stå på ét ben", "Krop og ben bliver et T", "Skift ben efter 10 sek."], "<b>2 × 10 sek.</b> · ét ben ad gangen",
     "Fingrene på en stoleryg", "Frit på ét ben", "Lukkede øjne eller pude"),
    ("udfald", "B", 2, "Baglæns udfald", "ben og balance",
     ["Langt skridt bagud", "Bagerste knæ mod gulvet", "Ret ryg"], "<b>20 sek.</b> · skift ben hver gang",
     "Kort skridt, mindre dybt", "Langt skridt, skift ben", "Langsomt ned på 3 sek."),
    ("sideplanke", "B", 3, "Sideplanke", "”på kanten”",
     ["Albuen under skulderen", "Kroppen lige", "Skift side efter 10 sek."], "<b>2 × 10 sek.</b> · én side ad gangen",
     "På knæene", "På fødderne", "Løft det øverste ben"),
    ("birddog", "B", 4, "Bird dog", "ryg og kontrol",
     ["Stræk modsat arm og ben", "Ryggen flad som et bord", "Hold 2-3 sek. – skift"], "<b>20 sek.</b> · skift side",
     "Kun arm eller kun ben", "Arm + modsat ben", "Hold 5 sek. eller små cirkler"),
    ("bjorn", "B", 5, "Bjørnekravl", "”under bommen”",
     ["Knæene lige over gulvet", "Flad ryg", "Små, rolige skridt"], "<b>20 sek.</b> · frem og tilbage",
     "Kravl på knæene", "Knæene svæver", "Kravl sidelæns og baglæns"),
    ("sideskridt", "B", 6, "Hurtige sideskridt", "koordination · rulleslag",
     ["Lavt tyngdepunkt", "Rør puden", "Små, hurtige skridt"], "<b>20 sek.</b> · tæl berøringer",
     "Langsomt tempo", "Puder ca. 2 m fra hinanden", "Slå din egen rekord"),
]

HOW = {
    "traestamme": "Bøj knæene, som om du sidder på en stol. Knæene lidt fra hinanden. Hold stillingen.",
    "planke": "Underarmene i gulvet, kroppen helt lige fra hæl til hoved.",
    "bro": "Lig på ryggen med fødderne i gulvet. Løft hoften, til kroppen er lige fra knæ til skulder.",
    "arm": "Hænderne under skuldrene. Sænk brystet mod gulvet og skub op igen.",
    "sidehop": "Hop frem og tilbage over en tapestreg eller et reb – så hurtigt det går med kontrol.",
    "superman": "Lig på maven. Løft arme og ben lidt, og spark i små skift som crawl-ben.",
    "tstand": "Stå på ét ben, læn overkroppen frem og stræk det andet ben bagud.",
    "udfald": "Træd langt bagud, sænk det bagerste knæ mod gulvet, og skift ben.",
    "sideplanke": "Lig på siden med albuen under skulderen. Løft hoften, så kroppen bliver lige.",
    "birddog": "Stå på alle fire. Stræk modsat arm og ben, hold 2-3 sek., og skift.",
    "bjorn": "Gå på hænder og fødder med knæene lige over gulvet. Kravl frem og tilbage.",
    "sideskridt": "Træd sidelæns mellem to puder ca. 2 m fra hinanden. Rør puden hver gang.",
}
JOLLE = {
    "traestamme": "hængebenene", "planke": "stiv krop, når du hænger", "bro": "stærke baller og baglår skåner knæene",
    "arm": "skødet hjem", "sidehop": "hurtige vægtskift i rulleslag", "superman": "stærk lænd",
    "tstand": "balance, når du bevæger dig i båden", "udfald": "ben og balance", "sideplanke": "hold kroppen ud over siden",
    "birddog": "ryg og kontrol", "bjorn": "lavt gennem båden – under bommen", "sideskridt": "hurtige fødder i rulleslag",
}

# Spec afsnit 1d – præcise tekster (Træner / Hvorfor i jollen)
TRAINS = {
    "traestamme": "Forlår og baller, at holde ud",
    "planke": "Mave og hele kroppen som én stiv enhed",
    "bro": "Baller og baglår",
    "arm": "Bryst, skuldre og arme",
    "sidehop": "Hurtige fødder og koordination",
    "superman": "Lænd og ryg",
    "tstand": "Balance på ét ben og kontrol i hoften",
    "udfald": "Ben, balance og knæstyring",
    "sideplanke": "Siden af maven og hoften",
    "birddog": "Ryg, mave og samarbejde mellem arm og ben",
    "bjorn": "Skuldre, mave og koordination",
    "sideskridt": "Fodarbejde og at skifte retning",
    "partner": "Det samme som soloøvelsen + samarbejde",
}
WHY = {
    "traestamme": "Når du hænger ud, er det forlårene, der bærer dig. Jo længere du kan holde, jo længere holder du båden flad.",
    "planke": "En stiv krop flytter vægten længere ud over kanten, så du får mere ud af at hænge.",
    "bro": "Modvægt til de stærke forlår fra hængningen. Det beskytter knæene og ryggen, også når du løfter jollen.",
    "arm": "Giver kræfter til at trække skødet hjem og holde det i pustene.",
    "sidehop": "Ved slag og rulleslag skal du hurtigt og præcist fra den ene side til den anden uden at miste balancen.",
    "superman": "En stærk lænd tåler mange minutters hængning og at bære og løfte båden på land.",
    "tstand": "Båden bevæger sig hele tiden. God balance gør, at du står og bevæger dig sikkert i den.",
    "udfald": "Når du rejser dig og flytter dig i båden, skal benene bære dig stabilt, også i bølger.",
    "sideplanke": "Holder kroppen lige ud over siden, når du hænger, så du ikke ”knækker” i hoften.",
    "birddog": "Lærer kroppen at holde ryggen stabil, mens arme og ben arbejder hver for sig, som når du styrer og skøder samtidig.",
    "bjorn": "Du skal bevæge dig lavt og hurtigt under bommen ved slag og bomning.",
    "sideskridt": "Hurtige, lave skridt fra side til side er præcis, hvad du gør i en vending.",
    "partner": "Sejlads er samarbejde med båden, vejret og hinanden. Det er sjovere at træne sammen.",
}


def why_html(key):
    return (f'<div class="why"><div><b>Træner:</b> {TRAINS[key]}</div>'
            f'<div class="w"><b>Hvorfor i jollen:</b> {WHY[key]}</div></div>')


PASNAME = {"A": "Pas A · ”Hæng ud og hold kursen”", "B": "Pas B · ”Slag og bomning”"}


def card(e):
    key, pas, nr, name, nick, focus, dose, l, n, s = e
    lis = "".join(f"<li>{x}</li>" for x in focus)
    return f"""<div class="card">
  <div class="top"><div class="num {'b' if pas=='B' else ''}">{pas}{nr}</div>
    <div><h2>{name}</h2><div class="nick">{nick}</div></div>
    <div class="qr">QR<br>video</div></div>
  {card_svg(key)}
  <div class="se"><span>START</span><span></span><span>SLUT</span></div>
  <ul class="focus">{lis}</ul>
  <div class="how2">{HOW[key]}</div>
  {why_html(key)}
  <div class="dose">{CLOCK}<span>{dose}</span></div>
  <div class="levels"><div class="lv let"><span class="t">LET</span>{l}</div><div class="lv nor"><span class="t">NORMAL</span>{n}</div><div class="lv sv"><span class="t">SVÆR</span>{s}</div></div>
</div>"""


def header(title, right="", brand="KØS Sejlsport · Familie-hjemmetræning · Ungdomssejlere"):
    return f'<header class="ph"><div><div class="brand">{brand}</div><h1>{title}</h1></div><div class="right">{right}</div></header>'


CHIPS = ('<div class="chips"><span class="chip lv-let">LET · let brise</span><span class="chip lv-nor">NORMAL · frisk brise</span>'
         '<span class="chip lv-sv">SVÆR · kuling</span></div>')


def ex_pages():
    pages = []
    groups = [EX[0:4], EX[4:8], EX[8:12]]
    titles = ["Øvelseskort · A1-A4", "Øvelseskort · A5-A6 · B1-B2", "Øvelseskort · B3-B6"]
    for i, (g, t) in enumerate(zip(groups, titles)):
        right = "Vælg selv niveau – gør det sværere, når teknikken holder." + CHIPS
        foot = ('<div class="pf"><span><b>Sådan:</b> 1 min. opvarmning → 6 stationer × 20 sek. arbejde / 20 sek. pause → stræk til sidst. '
                'Standard ca. 10 min. (2 runder). Langt pas (valgfrit, ca. 15 min.) tæller som 1 pas.</span><span><b>Smerte = stop.</b> Ingen vægte. Teknik før tempo.</span></div>')
        intro = ""
        if i == 0:
            intro = ('<div class="intro"><span><b>Pas A – ”Hæng ud og hold kursen”</b> (ben, krop, skub) · '
                     '<b>Pas B – ”Slag og bomning”</b> (balance, fodarbejde). Tag A og B på hver sin dag med mindst én hviledag imellem.</span>'
                     '<span style="white-space:nowrap">Klip ud · ca. 6-10 min. pr. pas</span></div>')
        cards = "".join(card(e) for e in g)
        pages.append(f'<section class="page">{header(t, right)}{intro}<div class="grid">{cards}</div>{foot}</section>')
    return "".join(pages)


PARTNER = [
    (klap, "Klap på hænder", "Pas A · 2 – i stedet for planke", "Tæl klap: hvor mange når I på 20 sek.? Den voksne lader barnet ramme ca. hver anden gang.",
     "Begge i høj planke ansigt til ansigt. Prøv at klappe den andens hånd.",
     "Må stå på knæ. Prøver at ”fange” den voksnes hånd.", "Altid på tæerne. Kun én hånd må forsvare."),
    (trillebor, "Trillebør", "Pas B · 5 – i stedet for bjørnekravl", "Korte ture på blødt underlag. Ryggen lige – ingen svaj. Stop ved ”STOP”.",
     "Barnet går på hænderne. Trillebøren bestemmer tempoet og holder ryggen lige.",
     "Er trillebør og bestemmer farten.", "Holder om knæene – ikke anklerne. Kan selv være trillebør med barnet holdende om knæene."),
    (rygmodryg, "Ryg mod ryg-sid", "Pas A · 1 – i stedet for træstammen", "Tal sammen undervejs. Den voksne giver efter, hvis barnet glider.",
     "Sid ryg mod ryg, begge i ”stol”. Pres let mod hinanden og hold.",
     "Halv dybde – sid kun så dybt, det føles godt.", "Lårene vandrette, eller løft ét ben."),
    (tovtraek, "Tovtrækning med håndklæde", "Bonusleg – alle størrelser kan være med", "Træk langsomt op. Den voksne doserer, så barnet vinder ca. hver anden runde.",
     "Hold i hver sin ende af et håndklæde. Træk roligt – ingen slipper pludseligt.",
     "Står op og trækker med hele kroppen.", "Sidder på knæ (handicap) og doserer kraften."),
]


def partner_page():
    rules = ('<div class="rules">'
             '<div class="rule"><b>Samme tid – eget niveau</b>Begge arbejder 20 sek.: barnet i let version, den voksne i den svære.</div>'
             '<div class="rule"><b>Handicap</b>Den voksne står på knæ, bruger én arm eller ét ben.</div>'
             '<div class="rule"><b>Den voksne doserer</b>Barnet vinder ca. hver anden runde – aldrig hver gang, aldrig sjældent.</div>'
             '<div class="rule safe"><b>”Klar?” – ”JA!” · ”STOP”</b>Spørg altid først. Begge kan sige STOP – så stopper legen med det samme.</div>'
             '</div>')
    cards = ""
    for fn, name, tag, tip, how, kid, adult in PARTNER:
        cards += f"""<div class="card pcard">
  <h2>{name}</h2><span class="tag">{tag}</span>
  {partner_svg(fn)}
  <div class="how">{how}</div>
  <div class="who"><div><b>BARNET</b>{kid}</div><div><b>DEN VOKSNE</b>{adult}</div></div>
  <div class="tip"><b>Tip:</b> {tip}</div>
  {why_html("partner")}
  <div class="dose">{CLOCK}<span><b>20 sek.</b> · byt roller · 20 sek. pause</span></div>
</div>"""
    foot = ('<div class="pf"><span><b>Tip:</b> ”Jeg arbejder, du tæller” – skift mellem arbejde og hvile. Lad barnet tælle, dømme eller vælge rækkefølgen.</span>'
            '<span>Skubbe- og trækkelege på blødt underlag.</span></div>')
    return (f'<section class="page">{header("Partnerkort · voksen + barn", "Samme øvelser – nu som dueller. Det er samvær, ikke en opgave.<br><b style=\'color:#14304f\'>Mørkeblå = voksen</b> · <b style=\'color:#1f78b4\'>lyseblå = barn</b>")}'
            f'{rules}<div class="grid">{cards}</div>{foot}</section>')


def legs_table(rows, total_nm, total_fields):
    r = "".join(f'<tr><td>{a}</td><td class="n">ca. {nm} sm</td><td class="f">{f} felt{"er" if f != 1 else ""}</td></tr>'
                for a, nm, f in rows)
    r += f'<tr class="tot"><td>I alt</td><td class="n">ca. {total_nm} sm</td><td class="f" style="color:#14304f">{total_fields} felter</td></tr>'
    return f'<table class="legs">{r}</table>'


def poster(title, right, svg, legs, total_nm, nfields, weeks, per_field, extra_box, crewtxt):
    band = f"""<div class="band">
  <div class="col">
    <div class="box sea"><h3>Ruten</h3>{legs_table(legs, total_nm, nfields)}
      <div style="margin-top:1.2mm;font-size:7.8pt"><span class="warn">Distancer måles på søkort før tryk.</span> Alle tal er ca.</div></div>
  </div>
  <div class="col">
    <div class="box"><h3>Sådan sejler I</h3>
      <div class="legend-row"><span class="dot">5</span><span><b>1 felt = 1 aktivt pas</b> (ca. {per_field} sm). Farv feltet.</span></div>
      <div class="legend-row"><span class="dot port">7</span><span><b>Havn</b> – havnefest og ugens knob.</span></div>
      <div style="font-size:7.6pt;color:var(--grey);margin-top:.6mm">{nfields} felter = {weeks} uger × 3 (pas 1, pas 2, bonus). Hellere i uger? Så er 1 felt = 1 familieuge med 2 pas.</div>
    </div>
    <div class="box or"><h3>Hul i ruten? Sejl videre</h3>En havnedag (joker) er en del af turen – ikke et nederlag.</div>
    {extra_box}
  </div>
  <div class="col">
    <div class="box"><h3>Klubbens fælles tur</h3>Hver familieuge med 2 pas sender også klubbens fælles båd frem. Kun samlet distance – ingen navne, ingen rangliste.</div>
    <div class="box" style="flex:1"><h3>Besætningen</h3>{crewtxt}<div class="fam"></div><div class="fam"></div></div>
  </div>
</div>"""
    return (f'<section class="page">{header(title, right)}'
            f'<div class="mapfull">{svg}</div>{band}</section>')


def chart_pages():
    ven_legs = [(a, nm, f) for a, nm, f in VEN_LEGS]
    ven_extra = ('<div class="box" style="font-size:8pt"><h3>Godt at vide</h3>Stiliseret kort – <b>ikke til navigation</b>. '
                 'Tuborg Havn er første flag og har intet felt.</div>')
    p1 = poster("KØS sejler Ven Rundt",
                "<b>Pilottur · ons 16.12.2026 – tir 5.1.2027</b><br>3 måleuger · 1 joker til hele turen. Hæng plakaten på køleskabet.",
                ven_svg(), ven_legs, 30, sum(VEN_FIELDS), 3, "3", ven_extra,
                '<span style="font-size:7.5pt;color:var(--grey)">Skriv jeres navne – eller tegn jeres båd.</span>')
    sj_legs = [(a, nm, f) for (a, nm), f in zip(SJ_LEGS, SJ_FIELDS)]
    sj_extra = ('<div class="box" style="font-size:8pt"><h3>Godt at vide</h3>Stiliseret kort – <b>ikke til navigation</b>. '
                'Forenklet kystlinje. Genstart i uge 7.</div>')
    p2 = poster("KØS sejler Sjælland Rundt",
                "<b>søn 10.1. – ons 31.3.2027</b> · med uret fra Svaneknoppen<br>11 måleuger · 10 havne · 1 joker pr. måned.",
                sjaelland_svg(), sj_legs, 220, sum(SJ_FIELDS), 11, "6-7", sj_extra,
                '<span style="font-size:7.5pt;color:var(--grey)">Skriv jeres navne – eller tegn jeres båd.</span>')
    return p1 + p2


GAMES = [
    ("Knobløb", "Læg et tov i hver ende af stuen. Løb hen, slå ugens knob, løb tilbage. Et forkert knob = 5 squat.",
     "knob", "<b>Sværere:</b> slå knobet med lukkede øjne. <b>Lettere:</b> den voksne viser knobet først."),
    ("Port / styrbord", "Den voksne råber: ”Bagbord!” – løb til venstre. ”Styrbord!” – til højre. ”Bom!” – dyk ned. Den sidste vælger næste råb.",
     "ps", "<b>Flere råb:</b> ”Mand over bord!” – læg dig ned. ”Hæng ud!” – træstammen i 5 sek."),
    ("Trillebør-stafet", "Trillebør hen til puden, byt roller, trillebør tilbage. Korte ture, blødt underlag, ryggen lige.",
     "tb", "<b>Sværere:</b> bjørnekravl tilbage. <b>Lettere:</b> kortere stræk, flere pauser."),
]


def game_svg(kind):
    N, O, S = "#14304f", "#f26b21", "#1f78b4"
    if kind == "knob":
        return (f'<svg class="gs" viewBox="0 0 200 60"><path d="M10,40 C40,10 60,55 90,30 S130,10 120,35 S90,52 110,45 C140,35 160,40 190,22" '
                f'fill="none" stroke="{O}" stroke-width="5" stroke-linecap="round"/><circle cx="108" cy="36" r="14" fill="none" stroke="{N}" stroke-width="1.5" stroke-dasharray="3 3"/></svg>')
    if kind == "ps":
        return (f'<svg class="gs" viewBox="0 0 200 60"><path d="M70,30 L30,30 M30,30 l10,-8 M30,30 l10,8" stroke="{S}" stroke-width="4" stroke-linecap="round" fill="none"/>'
                f'<path d="M130,30 L170,30 M170,30 l-10,-8 M170,30 l-10,8" stroke="{O}" stroke-width="4" stroke-linecap="round" fill="none"/>'
                f'<text x="50" y="54" font-size="11" font-weight="800" fill="{S}" text-anchor="middle">BAGBORD</text>'
                f'<text x="150" y="54" font-size="11" font-weight="800" fill="{O}" text-anchor="middle">STYRBORD</text>'
                f'<circle cx="100" cy="18" r="6" fill="none" stroke="{N}" stroke-width="2.5"/><path d="M100,24 L100,40 M100,40 l-7,12 M100,40 l7,12 M90,30 L110,30" stroke="{N}" stroke-width="2.5" stroke-linecap="round"/></svg>')
    return (f'<svg class="gs" viewBox="0 0 200 60"><rect x="8" y="40" width="22" height="8" rx="3" fill="{S}" opacity=".5"/><rect x="170" y="40" width="22" height="8" rx="3" fill="{S}" opacity=".5"/>'
            f'<path d="M40,44 C80,20 120,20 160,44" fill="none" stroke="{N}" stroke-width="2" stroke-dasharray="5 5"/>'
            f'<path d="M150,40 l10,4 l-8,6" fill="none" stroke="{O}" stroke-width="3" stroke-linecap="round"/></svg>')


def langt_pas_page():
    tl = ('<div class="tl"><div style="flex:1;background:#7cc3e6;color:#14304f">Opv.</div><div style="flex:4;background:#1f78b4">Runde 1</div>'
          '<div style="flex:4;background:#1f78b4">Runde 2</div><div style="flex:4;background:#14304f">Runde 3</div><div style="flex:1;background:#7cc3e6;color:#14304f">Stræk</div></div>')
    tl2 = ('<div class="tl"><div style="flex:1;background:#7cc3e6;color:#14304f">Opv.</div><div style="flex:4;background:#1f78b4">Runde 1</div>'
           '<div style="flex:4;background:#1f78b4">Runde 2</div><div style="flex:5;background:#f26b21">Sejlerleg 5 min.</div><div style="flex:1;background:#7cc3e6;color:#14304f">Stræk</div></div>')
    lp = f"""<div class="card lpcard">
  <div class="top"><div class="num l">L</div>
    <div><h2>Langt pas <span style="font-size:10pt;color:#5b6f88">(valgfrit)</span></h2><div class="nick">ca. 15 min. · når I har lyst og tid</div></div>
    <div class="qr">QR<br>video</div></div>
  <div class="opt">
    <div class="o"><h4>3 runder af pas A eller B</h4>Opvarmning → 3 × 6 stationer (20 sek. arbejde / 20 sek. pause) → stræk.{tl}</div>
    <div class="or">eller</div>
    <div class="o"><h4>2 runder + 5 min. sejlerleg</h4>Knobløb, port/styrbord eller trillebør-stafet – se nedenfor.{tl2}</div>
  </div>
  <div class="why" style="font-size:9pt;margin-top:3mm"><div><b>Tæller som:</b> ét almindeligt pas – ikke mere. Ingen ekstra felter, ingen ekstra point.</div>
    <div class="w"><b>Hvorfor så?</b> Et tilbud til dem, der har lyst og tid. Standard er stadig ca. 10 min., så ingen skal føle sig presset. Første lange pas giver mærket ”Lang kurs”, tre lange pas på samme tur giver ”Langtur ×3”.</div></div>
  <div class="dose">{CLOCK}<span><b>ca. 15 min.</b> · I Ven Rundt fra uge 53+1 · marker med <span class="lp">L</span> på køleskabsskemaet</span></div>
</div>"""
    games = "".join(f"""<div class="card game"><div class="top"><div class="num" style="background:#f26b21;width:9mm;height:9mm;font-size:10pt">{i+1}</div><h2 style="font-size:13pt">{n}</h2></div>
  {game_svg(k)}<div class="how2" style="font-size:9pt">{t}</div><div class="why" style="font-size:8.6pt">{v}</div>
  <div class="dose">{CLOCK}<span><b>5 min.</b> · sejlerleg</span></div></div>""" for i, (n, t, k, v) in enumerate(GAMES))
    extra = f"""<div class="card"><div class="top"><div class="num b" style="width:9mm;height:9mm;font-size:10pt">M</div><h2 style="font-size:13pt">Mikropas</h2></div>
  <div class="how2" style="font-size:9pt">Travl dag? Vælg 3 stationer og tag 1 min. på hver. Tæller som 1 pas.<br><i style="color:#5b6f88">Forslag: Træstammen · Planke · Sidehop</i></div>
  <div class="dose">{CLOCK}<span><b>3 × 1 min.</b></span></div></div>
<div class="card"><div class="top"><div class="num" style="background:#2b4b70;width:9mm;height:9mm;font-size:10pt">F</div><h2 style="font-size:13pt">Familieudgave</h2></div>
  <div class="how2" style="font-size:9pt">Partnerkortene: voksen og barn sammen, hver på sit niveau. Tæller som 1 pas – også som bonus.</div>
  <div class="dose">{CLOCK}<span><b>ca. 10 min.</b></span></div></div>
<div class="card" style="border-color:#1f78b4"><h2 style="font-size:13pt">Ven Rundt · anbefaling</h2>
  <div class="wk3"><b class="u">51</b><span>1 runde – lær øvelserne</span><b class="u">52</b><span>Familieudgave eller mikropas (jul)</span>
  <b class="u">53+1</b><span>2 runder · <b style="color:#f26b21">langt pas fra nu</b></span></div>
  <div class="how2" style="font-size:8.4pt">Sjælland Rundt: 2 runder som standard, langt pas når I har lyst.</div></div>"""
    foot = ('<div class="pf"><span><b>Smerte = stop.</b> Ingen vægte. Teknik før tempo. Sejlerlege på blødt underlag og med plads omkring jer.</span>'
            '<span>Standard er stadig ca. 10 min.</span></div>')
    return (f'<section class="page">{header("Pastyper · langt pas", "Et tilbud – ikke et krav. Det lange pas tæller som ét pas, ligesom A og B.")}'
            f'<div class="lpgrid">{lp}{games}{extra}</div>{foot}</section>')


PIPS = '<div class="pips"><span class="pip c1"></span><span class="pip c2"></span><span class="pip c3"></span><span class="pip c4"></span></div>'


def schedule_page():
    # (label, dates, note, reco, phase-cell or None, joker-cell or None, long-pass allowed)
    ven = [("51", "16.-20.12.", "Opstart · testpas", "Anbefalet: 1 runde – lær øvelserne", (1, 3, "Ven Rundt · pilot"), (3, "Ven Rundt", "1 stk. til hele turen"), False),
           ("52", "21.-27.12.", "Jul – ”før julefilmen”", "Anbefalet: familieudgave eller mikropas", None, None, False),
           ("53+1", "28.12.-5.1.", "Nytår · 9 dage", "Anbefalet: 2 runder · langt pas muligt", None, None, True)]
    sj = [("2", "10.-17.1.", "Start · inkl. søn 10.1.", "", (2, 5, "Etape 1 · Nytårsstart"), (3, "Januar", "1 stk."), True),
          ("3", "18.-24.1.", "Besætninger starter", "", None, None, True),
          ("4", "25.-31.1.", "", "", None, None, True),
          ("5", "1.-7.2.", "", "", None, (4, "Februar", "1 stk."), True),
          ("6", "8.-14.2.", "", "", None, None, True),
          ("7", "15.-21.2.", "Vinterferie · genstart", "", (3, 6, "Etape 2 · Genstart i vinterferien"), None, True),
          ("8", "22.-28.2.", "Prøv 30/15", "", None, None, True),
          ("9", "1.-7.3.", "", "", None, (4, "Marts", "1 stk."), True),
          ("10", "8.-14.3.", "", "", None, None, True),
          ("11", "15.-21.3.", "Testpas igen", "", None, None, True),
          ("12+13", "22.-31.3.", "Påske · afslutning i klubben", "", None, None, True)]

    def rows(lst):
        out = ""
        cur = 1
        for lab, dates, note, reco, phase, joker, lp_ok in lst:
            r = "<tr>"
            r += (f'<td class="wk"><b>{lab}</b><span>{dates}</span>' + (f"<em>{note}</em>" if note else "")
                  + (f'<i class="reco">{reco}</i>' if reco else "") + "</td>")
            if phase:
                cur, span, lbl = phase
                r += f'<td class="fase ph{cur}" rowspan="{span}">{lbl}</td>'
            r += f'<td class="ph{cur}">{PIPS}</td><td class="ph{cur}">{PIPS}</td><td class="ph{cur}">{PIPS}</td>'
            r += f'<td class="ph{cur}"><span class="lp{"" if lp_ok else " off"}">L</span></td>'
            r += f'<td class="ph{cur}"><span class="stk"></span></td>'
            if joker:
                span, mname, txt = joker
                r += f'<td class="joker" rowspan="{span}">{mname}<div class="jk">JOKER<br>{txt}</div></td>'
            out += r + "</tr>"
        return out
    sec = lambda b, sp: f'<tr class="sec"><td colspan="8"><b>{b}</b><span>{sp}</span></td></tr>'
    harbor = ('<tr class="harbor"><td class="wk"><b style="font-size:9pt">Havneophold</b><span>6.-9.1.</span></td>'
              '<td colspan="7" style="text-align:left;padding-left:3mm">Ingen felter. Log pas er slået fra, streaken er frosset – den hverken stiger eller falder. '
              '<b>Sjælland Rundt starter søndag 10. januar.</b></td></tr>')
    table = f"""<table class="sch">
<colgroup><col style="width:33mm"><col style="width:8mm"><col><col><col><col style="width:11mm"><col style="width:15mm"><col style="width:19mm"></colgroup>
<thead><tr><th style="text-align:left;padding-left:2mm">Måleuge</th><th></th><th>Pas 1</th><th>Pas 2</th><th>Bonus</th><th title="langt pas">Langt</th><th>Ugens mærke</th><th>Joker</th></tr></thead>
<tbody>{sec("Ven Rundt", "pilot · ons 16.12.2026 – tir 5.1.2027 · 3 måleuger · 9 felter")}{rows(ven)}
{harbor}
{sec("Sjælland Rundt", "søn 10.1. – ons 31.3.2027 · 11 måleuger · 33 felter · ny tur = ny streak")}{rows(sj)}</tbody></table>"""
    members = '<div class="members">' + "".join(
        f'<div class="mem c{i}"><div class="ava">tegn<br>mig</div><div class="nm">navn</div></div>' for i in range(1, 5)) + '</div>'
    ifthen = ('<div class="ifthen"><div><b>Hverdag:</b> Når <i>opvasken er sat over</i>, tager vi pas A, før skærmen tændes.</div>'
              '<div><b>Lørdag:</b> Når <i>morgenmaden er spist</i>, tager vi pas B.</div></div>')
    ladder_svg = ('<svg viewBox="0 0 30 100" preserveAspectRatio="none"><line x1="5" y1="2" x2="5" y2="98" stroke="#14304f" stroke-width="3" stroke-linecap="round"/>'
                  '<line x1="25" y1="2" x2="25" y2="98" stroke="#14304f" stroke-width="3" stroke-linecap="round"/>'
                  + "".join(f'<line x1="5" y1="{y}" x2="25" y2="{y}" stroke="#f26b21" stroke-width="3" stroke-linecap="round"/>' for y in (12, 37, 62, 87))
                  + '</svg>')
    bottom = f"""<div class="bottom">
  <div class="box" style="padding:2mm 2.5mm"><h3 style="font-size:9.5pt">Niveaustigen</h3>
   <div class="ladder">{ladder_svg}<div class="steps">
    <div><span class="cb"></span><b>KAN</b>holde planken 20 sek. med lige ryg</div>
    <div><span class="cb"></span><b>VED</b>hvorfor balance hjælper i rulleslag</div>
    <div><span class="cb"></span><b>TØR</b>stå i T-stand med lukkede øjne</div>
    <div><span class="cb"></span><b>HAR PRØVET</b>alle 12 øvelser</div>
   </div></div></div>
  <div class="notes">
    <div><b>Sæt en prik</b>i jeres egen farve, når I har været med til et pas. Mikropas tæller også.</div>
    <div><b>Langt pas <span class="lp" style="width:4.6mm;height:4.6mm">L</span></b>Farv L, hvis et pas var langt (ca. 15 min.). Det tæller stadig som ét pas.</div>
    <div><b>Joker</b>Ven Rundt: 1 til hele turen. Sjælland Rundt: 1 pr. måned. Bruges først <i>efter</i> en misset uge.</div>
    <div><b>Ingen røde kryds.</b> Tomme felter er bare tomme – ingen ”brudt”. Sejl videre.</div>
    <div style="grid-column:span 2;background:var(--seal)"><b>Søndagstjek (2 min.)</b>Kig på arket sammen, ros konkret, og lad barnet vælge, hvilken station der bliver sværere næste uge.</div>
  </div>
</div>"""
    return (f'<section class="page sched">{header("Køleskabsskemaet", "<b>Vinter 2026/27 · Ven Rundt + Sjælland Rundt.</b><br>Én række pr. måleuge – farv en prik for hver, der var med.")}'
            f'{members}{ifthen}{table}{bottom}</section>')


def phone(title, sub, body, tab):
    tabs = "".join(f'<div class="{"on" if t == tab else ""}"><i></i>{t}</div>' for t in ["Hjem", "Log", "Holdet", "Søkort", "Mærker"])
    return f'<div class="phone"><div class="scr"><div class="bar">{title}<small>{sub}</small></div><div class="body">{body}</div><div class="tabs">{tabs}</div></div></div>'


def app_page():
    fam = ('<div class="row" style="justify-content:space-between">'
           + "".join(f'<div style="text-align:center"><span class="av {c}">{n}</span><div class="wkpip" style="margin-top:.8mm"><span class="{"f" if c else ""}"></span><span></span></div></div>'
                     for n, c in [("S", "on2"), ("M", "on"), ("A", "on3"), ("J", "")]) + '</div>')
    hjem = (f'<div class="blk"><h4>Ven Rundt · uge 52</h4>{fam}<div style="margin-top:1.2mm"><b>1 af 2 pas</b> denne uge</div></div>'
            '<div class="row" style="gap:1.4mm"><div class="blk" style="flex:1"><h4>Streak</h4><b style="font-size:10pt">1</b> uge</div>'
            '<div class="blk" style="flex:1"><h4>Joker</h4>1 til hele turen</div></div>'
            '<div class="blk"><h4>Næste havn</h4>Ven – Kyrkbacken om 4 sm</div>'
            '<div style="margin-top:auto" class="btn">+ Log pas</div>')
    log = ('<div class="blk" style="background:none;padding:0"><h4>Hvilket pas?</h4><div class="seg">'
           '<div>Pas A<small>Hæng ud</small></div><div class="sel">Pas B<small>Slag og bomning</small></div>'
           '<div>Familiepas<small>partnerdueller</small></div><div>Mikropas<small>3 × 1 min.</small></div>'
           '<div style="grid-column:span 2;border-color:#f26b21">Langt pas<small>ca. 15 min. · tæller som 1 pas</small></div></div></div>'
           '<div class="blk"><h4>Hvem var med?</h4><div class="row" style="justify-content:space-between">'
           '<span class="av on2">S</span><span class="av on">M</span><span class="av on3">A</span><span class="av">J</span></div></div>'
           '<div class="blk"><h4>Hvordan var det?</h4><div class="row" style="justify-content:space-around;font-size:8pt;font-weight:800"><span>glad</span><span>ok</span><span>svært</span></div></div>'
           '<div style="margin-top:auto" class="btn">Gem pas</div>')
    from poses import card_svg
    station = (f'<div class="blk" style="padding:1mm;background:#fff;border:1px solid #e1e6ec">{card_svg("traestamme")}</div>'
               f'<div class="blk"><h4>Sådan gør du</h4>{HOW["traestamme"]}</div>'
               f'<div class="blk" style="background:#f1f8fd;border-left:1.2mm solid #1f78b4"><h4 style="color:#1f78b4">Træner</h4>{TRAINS["traestamme"]}</div>'
               f'<div class="blk" style="background:#fff7f2;border-left:1.2mm solid #f26b21"><h4 style="color:#f26b21">Hvorfor i jollen</h4>{WHY["traestamme"]}</div>'
               '<div class="row" style="gap:1mm;font-size:6pt;font-weight:800;text-align:center"><div class="blk" style="flex:1;padding:1mm">LET</div><div class="blk" style="flex:1;padding:1mm">SVÆR</div><div class="blk" style="flex:1;padding:1mm">VIDEO</div></div>')
    ring = ('<svg class="ring" viewBox="0 0 40 40"><circle cx="20" cy="20" r="15" fill="none" stroke="#d6dce3" stroke-width="6"/>'
            '<circle cx="20" cy="20" r="15" fill="none" stroke="#1f78b4" stroke-width="6" stroke-dasharray="73.5 94.2" transform="rotate(-90 20 20)" stroke-linecap="round"/>'
            '<text x="20" y="22.5" text-anchor="middle" font-size="8" font-weight="800" fill="#14304f">78 %</text></svg>')
    holdet = (f'<div class="blk" style="text-align:center"><h4>Sjælland Rundt · uge 3</h4>{ring}<b>14 af 18 familier</b> har været aktive</div>'
              '<div class="blk"><h4>Andel aktive familier</h4><div class="bars"><div style="height:55%"></div><div style="height:70%"></div>'
              '<div style="height:62%"></div><div style="height:58%"></div><div style="height:74%"></div><div class="now" style="height:78%"></div></div></div>'
              '<div class="blk"><h4>Ugens udfordring</h4>Knobløb: et forkert knob = 5 squat</div>'
              '<div style="font-size:6pt;color:#7b8794;text-align:center">Vi tæller familier – ingen navne, ingen rangliste.</div>')
    mini = chart_svg(mini=True).replace('class="chart"', 'style="height:100%;width:auto;display:block;margin:0 auto"')
    sokort = (f'<div class="blk" style="padding:1mm"><div style="height:30mm;overflow:hidden;border-radius:1.5mm;background:#d9ecf7">{mini}</div></div>'
              '<div class="blk"><h4>Klubbens fælles båd · Ven Rundt</h4><b>ca. 10 af ca. 30 sm</b><div class="g" style="background:linear-gradient(90deg,#1f78b4 33%,#d6dce3 33%);height:2.2mm"></div>Næste havn: <b>Ven – Kyrkbacken</b> om 4 sm</div>'
              '<div class="blk"><h4>Jeres familie</h4>3 felter sejlet · seneste flag: Tuborg Havn</div>')
    maerker = ('<div class="blk" style="background:#fff1e8;border:1.4px solid #f26b21"><h4 style="color:#f26b21">Overraskelse!</h4>'
               'I fik mærket <b>Lang kurs</b> – jeres første lange pas.</div>'
               '<div class="badges"><div class="badge got">Første pas</div><div class="badge got">Havn: Tuborg</div><div class="badge new">Lang kurs</div>'
               '<div class="badge">Langtur ×3</div><div class="badge">Ven Rundt</div><div class="badge">?</div></div>'
               '<div class="blk"><h4>Langtur ×3</h4>3 lange pas på samme tur<div class="g" style="background:linear-gradient(90deg,#14304f 33%,#d6dce3 33%);height:2.2mm"></div>1 af 3</div>'
               '<div style="font-size:6pt;color:#7b8794;text-align:center">Mærker er en overraskelse – ikke betaling for pas.</div>')
    anchor = ('<svg viewBox="0 0 40 40" style="width:9mm;height:9mm;display:block;margin:.5mm auto"><circle cx="20" cy="8" r="3.5" fill="none" stroke="#14304f" stroke-width="2.4"/>'
              '<path d="M20,11.5 V34 M12,17 H28 M7,25 C8,32 14,35 20,35 C26,35 32,32 33,25" fill="none" stroke="#14304f" stroke-width="2.6" stroke-linecap="round"/>'
              '<path d="M4,27 l3,-3 l3,3 M30,27 l3,-3 l3,3" fill="none" stroke="#f26b21" stroke-width="2.4" stroke-linecap="round"/></svg>')
    havn = (f'<div class="blk" style="text-align:center;background:#e1edf7">{anchor}<b style="font-size:8.4pt">Havneophold</b><br>'
            'Sjælland Rundt starter <b>søndag 10. januar</b></div>'
            '<div class="blk"><h4>Ven Rundt er i mål</h4>I fik turmærket <b>Ven Rundt</b>. 3 måleuger i alt.</div>'
            '<div class="blk"><h4>Streaken hviler</h4>Frosset til søndag. Ny tur – ny streak.</div>'
            '<div class="blk"><h4>Pilotspørgsmål (voksne)</h4>6 korte spørgsmål om appen</div>'
            '<div style="margin-top:auto;background:#d6dce3;color:#7b8794" class="btn">Log pas åbner 10/1</div>')
    items = [
        (phone("Hjem", "Ven Rundt", hjem, "Hjem"), "<b>Hjem</b> – familiens uge på ét blik. Ugen tæller, ikke dagen."),
        (phone("Log pas", "10 sek.", log, "Log"), "<b>Log pas</b> – fem typer. Langt pas tæller som ét pas."),
        (phone("Station", "Træstammen", '<div class="st" style="display:contents">' + station + '</div>', ""), "<b>Station</b> – tegning, Sådan gør du, Træner og Hvorfor i jollen."),
        (phone("Søkortet", "Ven Rundt", sokort, "Søkort"), "<b>Søkortet</b> – klubbens fælles tur rundt om Ven, opdateres mandag."),
        (phone("Mærker", "Overraskelser", maerker, "Mærker"), "<b>Mærker</b> – fx Lang kurs og Langtur ×3. Fejring, ikke betaling."),
        (phone("Holdet", "Sjælland Rundt", holdet, "Holdet"), "<b>Holdet</b> – først fra uge 3 på Sjælland Rundt. Ingen børn rangeres."),
        (phone("Hjem", "6.-9. januar", havn, "Hjem"), "<b>Havneophold</b> – mellem turene. Log pas er slået fra."),
    ]
    cells = "".join(f'<div class="ph-wrap">{p}<div class="note">{n}</div></div>' for p, n in items)
    cells += ('<div class="ph-wrap" style="justify-content:center"><div class="box" style="font-size:7.8pt">'
              '<h3>Designregler</h3>• Uger frem for dage – ingen røde kryds<br>• Joker efter en misset uge<br>• Kun fælles tal på holdet<br>'
              '• Mærker som overraskelse, aldrig som løfte<br>• Langt pas giver ingen ekstra point<br>• Lukket for klubbens medlemmer<br>'
              '• Telefonen kun til timer, video og log</div></div>')
    return (f'<section class="page">{header("App-skitser · wireframes", "Simple skitser – ikke et færdigt design. Grå = pladsholder.<br>Aktiv tur i skitserne: Ven Rundt.")}'
            f'<div class="phones four">{cells}</div></section>')


def build():
    html = f"""<!DOCTYPE html>
<html lang="da">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KØS Vinterpas – familie-hjemmetræning for ungdomssejlere: skitser og tegninger</title>
<style>{CSS}</style>
</head>
<body>
{ex_pages()}
{partner_page()}
{langt_pas_page()}
{chart_pages()}
{schedule_page()}
{app_page()}
</body>
</html>"""
    out = "/home/claude/sketches/index.html"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(out, len(html))


if __name__ == "__main__":
    build()
