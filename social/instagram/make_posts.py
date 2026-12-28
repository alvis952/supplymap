import base64,json,subprocess,math,html,sys
from pathlib import Path
L=Path('/home/claude/supplymap/logos')
def uri(p,m): return f"data:{m};base64,"+base64.b64encode(Path(p).read_bytes()).decode()
DOM=dict(Zeiss='zeiss.com',ASML='asml.com',TSMC='tsmc.com',Broadcom='broadcom.com',AMD='amd.com',Marvell='marvell.com',Intel='intel.com',CoreWeave='coreweave.com',Microsoft='microsoft.com',Meta='meta.com',McKesson='mckesson.com',Cencora='cencora.com',Cardinal='cardinalhealth.com',AbbVie='abbvie.com',Amgen='amgen.com',CVS='cvshealth.com',Walgreens='walgreens.com')
nv=Path('package/icons/nvidia.svg').read_text().replace('<svg ','<svg fill="#76B900" ')
Path('icons/nv.svg').write_text(nv)
def logo(n): return uri('icons/nv.svg','image/svg+xml') if n=='NVIDIA' else uri(L/(DOM[n]+'.png'),'image/png')
MARK='<svg viewBox="0 0 30 30" width="{s}" height="{s}"><rect x="7" y="7" width="16" height="16" rx="4" fill="{c}"/><path d="M11 3v4M19 3v4M11 23v4M19 23v4M3 11h4M3 19h4M23 11h4M23 19h4" stroke="{c}" stroke-width="2.4" stroke-linecap="round"/></svg>'
mark=lambda s,c:MARK.format(s=s,c=c)
CSS='''*{box-sizing:border-box;margin:0}body{width:1080px;height:1350px;overflow:hidden;font-family:Poppins;position:relative;color:#1c2333}
.cv{background:linear-gradient(160deg,#141a33,#2a2360 70%)}.art{position:absolute;inset:0 0 520px 0}.curve{position:absolute;left:-560px;right:-560px;bottom:-1250px;height:1830px;border-radius:50%;background:linear-gradient(#6b55d6,#43338f 45%)}
.head{position:absolute;left:60px;right:60px;bottom:120px;height:340px;display:flex;align-items:center;justify-content:center;text-align:center;color:#fff;font-weight:700;font-size:66px;line-height:1.18;text-transform:uppercase}
y{color:#ffc928}.foot{position:absolute;left:0;right:0;bottom:52px;text-align:center;color:#fff;font-weight:600;font-size:30px}
.tile{position:absolute;transform:translate(-50%,-50%);background:#fff;border-radius:34px;display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 14px 40px #0006;font-weight:700;color:#1c2333;gap:12px}
.in{background:#f6f6fc}.top{position:absolute;top:56px;left:64px;right:64px;display:flex;align-items:center;gap:14px;font-weight:700;font-size:32px;color:#6b55d6}.top b{margin-left:auto;color:#6b6880;font-weight:600}
.bd{position:absolute;left:64px;right:64px;top:150px;bottom:210px;display:flex;flex-direction:column;justify-content:center;gap:44px}.big{font-size:180px;font-weight:700;line-height:1;color:#6b55d6;letter-spacing:-4px}
h2{font-size:64px;line-height:1.18;font-weight:700}p{font-size:40px;line-height:1.42;font-weight:500;color:#3d4357}.src{position:absolute;left:64px;right:64px;bottom:62px;font-size:28px;line-height:1.4;color:#5b6076;font-weight:500;border-top:3px solid #dcd8f3;padding-top:22px}
.row{display:flex;align-items:center;gap:26px}.chip{background:#fff;border-radius:28px;padding:24px;display:flex;flex-direction:column;align-items:center;gap:12px;font-weight:600;font-size:30px;flex:1;box-shadow:0 6px 24px #2b236014}.chip img{width:104px;height:104px;object-fit:contain}
.ar{font-size:60px;font-weight:700;color:#6b55d6}.bar{display:flex;align-items:center;gap:22px;font-weight:600;font-size:34px}.bar span{width:270px}.bar i{height:58px;border-radius:14px;background:#6b55d6;display:block}
.end{background:linear-gradient(#6b55d6,#43338f);color:#fff}.end .bd{align-items:center;text-align:center}.end p{color:#fff}.pill{background:#ffc928;color:#1c2333;font-weight:700;font-size:46px;padding:24px 56px;border-radius:60px}'''
def T(n,x,y,s=210): return f'<div class="tile" style="left:{x}px;top:{y}px;width:{s}px;height:{s}px;font-size:{int(s*.125)}px"><img src="{logo(n)}" style="width:{int(s*.52)}px;height:{int(s*.52)}px;object-fit:contain">{n}</div>'
def svg(b): return f'<svg style="position:absolute;inset:0" width="1080" height="1350" viewBox="0 0 1080 1350"><defs><marker id="a" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#ffc928"/></marker></defs>{b}</svg>'
ln=lambda d:f'<path d="{d}" fill="none" stroke="#ffc928" stroke-width="8" stroke-linecap="round" marker-end="url(#a)"/>'
def cover(art,head): return f'<body class="cv">{art}<div class="curve"></div><div style="position:absolute;top:48px;left:0;right:0;text-align:center">{mark(76,"#fff")}</div><div class="head"><div>{head}</div></div><div class="foot">supplymap.app</div></body>'
def inn(i,n,body,src): return f'<body class="in"><div class="top">{mark(46,"#6b55d6")}SupplyMap<b>{i}/{n}</b></div><div class="bd">{body}</div><div class="src">{src}</div></body>'
def end(q,tag="Free. Every link has its source."): return f'<body class="end"><div class="bd">{mark(170,"#fff")}<h2>{q}</h2><p>{tag}</p><div class="pill">supplymap.app</div></div><div class="foot">Information only, not investment advice.</div></body>'
chip=lambda n,t=None:f'<div class="chip"><img src="{logo(n)}">{t or n}</div>'
A='<div class="ar">&rarr;</div>'
P={}
sh=json.load(open('/home/claude/supplymap/ships/latest.json'));by=sh['by_russian_port'];tot=sh['heading_to_russian_oil_ports'];day='Dec 27, 2026'
ship=lambda x,y,s,o=1:f'<g transform="translate({x} {y}) scale({s})" opacity="{o}"><path d="M0 60H400L370 120H40z" fill="#c8452f"/><path d="M0 60H400L395 72H6z" fill="#fff"/><rect x="24" y="0" width="70" height="60" fill="#f2f2f8"/><rect x="34" y="12" width="50" height="12" fill="#2a2360"/><rect x="44" y="-34" width="24" height="34" fill="#6b55d6"/><path d="M120 46H380M160 46v14M220 46v14M280 46v14M340 46v14" stroke="#cfd3e6" stroke-width="8"/></g>'
wave=lambda y,c:f'<path d="M0 {y}'+''.join(f'q45 -26 90 0t90 0' for _ in range(6))+f'V1350H0z" fill="{c}"/>'
P['1-tankers']=[cover(svg('<circle cx="830" cy="230" r="80" fill="#ffc928" opacity=".9"/>'+ship(610,330,.7,.75)+wave(410,'#2c4d8f')+ship(130,395,1.5)+wave(560,'#21407f')+wave(650,'#1a3268')),f'<y>{tot} tankers</y> near Finland are bound for Russian oil ports'),
 inn(2,4,f'<h2>Where they say they are going</h2>'+''.join(f'<div class="bar"><span>{k}</span><i style="width:{int(v/max(by.values())*480)}px"></i>{v}</div>' for k,v in sorted(by.items(),key=lambda t:-t[1]))+'<p>Each ship broadcasts its destination by radio. The crew types it in.</p>',f'Source: Digitraffic (Finland), CC BY 4.0. Snapshot from {day}.'),
 inn(3,4,f'<div class="big">{sh["no_declared_destination"]}</div><h2>more tankers in the area gave no destination at all</h2><p>Some simply report that they are waiting for orders.</p>',f'Source: Digitraffic (Finland), CC BY 4.0. Snapshot from {day}. Shows ships, not whose cargo they carry.'),
 end('See today\'s count on the live tanker tracker')]
P['2-zeiss']=[cover(svg(''.join(f'<circle cx="540" cy="400" r="{r}" fill="none" stroke="#8f7cf0" stroke-width="3" opacity="{.5-r/1400}"/>' for r in range(80,680,60))+ln('M230 385L318 468')+ln('M505 470L585 392')+ln('M770 385L850 468'))+T('Zeiss',150,300,200)+T('ASML',410,555,200)+T('TSMC',675,300,200)+T('NVIDIA',930,555,200),'The AI boom runs through <y>one lens maker</y> in Germany'),
 inn(2,6,'<div class="row">'+chip('Zeiss')+A+chip('ASML')+'</div><h2>Zeiss is the only supplier of the optics in ASML\'s chip machines</h2><p>And ASML is the only customer for them.</p>','Source: ASML annual report (20-F), filed Feb 25, 2026.'),
 inn(3,6,'<div class="big">24.9%</div><h2>ASML owns almost a quarter of the Zeiss unit that makes them</h2><p>The unit is called Carl Zeiss SMT.</p>','Source: ASML annual report (20-F), filed Feb 25, 2026.'),
 inn(4,6,'<div class="row">'+chip('ASML')+A+chip('Intel')+'</div><h2>Intel names ASML as its sole supplier of EUV machines</h2><p>EUV machines use extreme ultraviolet light to print the smallest parts of a chip.</p>','Source: Intel annual report (10-K), filed Jan 23, 2026.'),
 inn(5,6,'<div class="row">'+chip('ASML')+A+chip('TSMC')+A+chip('NVIDIA')+'</div><h2>TSMC buys from ASML too, then makes chips for NVIDIA</h2><p>NVIDIA also uses Samsung as a second chip factory.</p>','Sources: ASML 20-F, filed Feb 25, 2026. NVIDIA 10-K, filed Feb 25, 2026.'),
 end('Follow the chain yourself, company by company')]
pill=lambda x,y,r,c:f'<g transform="translate({x} {y}) rotate({r})"><rect x="-95" y="-38" width="190" height="76" rx="38" fill="#fff"/><path d="M0 -38H57a38 38 0 0 1 0 76H0z" fill="{c}"/></g>'
P['3-medicine']=[cover(svg(''.join(pill(*a) for a in [(150,230,-30,'#ffc928'),(930,210,25,'#8f7cf0'),(330,590,15,'#8f7cf0'),(800,600,-20,'#ffc928'),(540,190,8,'#e5533d'),(90,520,60,'#e5533d'),(1000,500,-60,'#e5533d')]))+T('McKesson',245,400,240)+T('Cencora',540,400,240)+T('Cardinal',835,400,240),'<y>3 companies</y> sit between big drug makers and US pharmacies'),
 inn(2,5,'<div class="row">'+chip('McKesson')+chip('Cencora')+chip('Cardinal','Cardinal Health')+'</div><h2>They are wholesalers</h2><p>They buy medicines from the drug makers and deliver them to pharmacies and hospitals.</p>','Source: AbbVie and Amgen annual reports (10-K), filed Feb 2026.'),
 inn(3,5,'<div class="row"><div style="flex:.6">'+chip('AbbVie')+'</div></div><h2>AbbVie sells "substantially all" of its US medicines through these three</h2>','Source: AbbVie annual report (10-K), filed Feb 20, 2026.'),
 inn(4,5,'<h2>Amgen\'s gross product sales by wholesaler, 2025</h2>'+''.join(f'<div class="bar"><span>{k}</span><i style="width:{int(v/26.3*430)}px"></i>${v}B</div>' for k,v in [('McKesson',26.3),('Cencora',21.0),('Cardinal',12.6)])+'<p>Gross means before discounts and rebates.</p>','Source: Amgen annual report (10-K), filed Feb 13, 2026.'),
 end('Look up any drug maker or wholesaler','Price, results and news are free for every company.')]
P['4-coreweave']=[cover(svg(ln('M400 300C480 190 600 190 680 295')+ln('M680 520C600 630 480 630 400 525')+'<text x="540" y="180" fill="#fff" font-family="Poppins" font-weight="700" font-size="40" text-anchor="middle">$2B investment</text><text x="540" y="672" fill="#fff" font-family="Poppins" font-weight="700" font-size="40" text-anchor="middle">pays for GPUs</text>')+T('NVIDIA',270,410,270)+T('CoreWeave',810,410,270),'NVIDIA put <y>$2 billion</y> into one of its own customers'),
 inn(2,5,'<div class="row">'+chip('NVIDIA')+A+chip('CoreWeave')+'</div><h2>CoreWeave rents out computers for AI</h2><p>It says every GPU it runs today is made by NVIDIA.</p>','Source: CoreWeave quarterly report (10-Q), filed Nov 12, 2026.'),
 inn(3,5,'<div class="big">$2B</div><h2>In January 2026, NVIDIA bought CoreWeave shares</h2><p>It paid $87.20 a share. So NVIDIA is both a supplier and a shareholder.</p>','Source: CoreWeave annual report (10-K), filed Mar 2, 2026.'),
 inn(4,5,'<div class="row">'+chip('CoreWeave')+A+chip('Microsoft')+'</div><div class="big">67%</div><h2>of CoreWeave\'s 2025 revenue came from Microsoft</h2><p>Microsoft buys chips from NVIDIA directly as well.</p>','Source: CoreWeave annual report (10-K), filed Mar 2, 2026.'),
 end('See who owns, supplies and buys from whom in AI')]
sp=[('Broadcom',150,310),('AMD',540,240),('Marvell',930,310),('Intel',170,620),('NVIDIA',910,620)]
P['5-tsmc']=[cover(svg(''.join(f'<path d="M540 540L{x} {y}" stroke="#ffc928" stroke-width="7" stroke-dasharray="4 18" stroke-linecap="round"/>' for _,x,y in sp))+''.join(T(n,x,y,175) for n,x,y in sp)+T('TSMC',540,540,250),'5 chip giants rely on <y>one company</y> in Taiwan'),
 inn(2,6,'<div class="row"><div style="flex:.6">'+chip('Broadcom')+'</div></div><div class="big">95%</div><h2>of the wafers its manufacturers made in fiscal 2025 came from TSMC</h2>','Source: Broadcom annual report (10-K), filed Dec 18, 2025.'),
 inn(3,6,'<div class="row"><div style="flex:.6">'+chip('AMD')+'</div></div><h2>TSMC makes every AMD processor and GPU wafer at 7 nanometers or smaller</h2><p>Those are its most advanced chips.</p>','Source: AMD quarterly report (10-Q), filed Nov 4, 2026.'),
 inn(4,6,'<div class="row"><div style="flex:.6">'+chip('Marvell')+'</div></div><h2>TSMC is its only factory for advanced chips</h2><p>Marvell lists this as a risk in its own filing.</p>','Source: Marvell quarterly report (10-Q), filed Dec 1, 2026.'),
 inn(5,6,'<div class="row">'+chip('NVIDIA')+chip('Intel')+'</div><h2>NVIDIA uses TSMC and Samsung. Intel has its own factories and still buys from TSMC.</h2>','Sources: NVIDIA 10-K, filed Feb 25, 2026. Intel 10-K, filed Jan 23, 2026.'),
 end('Look up any chip company and see who makes its chips')]
shot=uri('/home/claude/shots/map.png','image/png')
P['6-product-hunt']=[cover(f'<div style="position:absolute;top:165px;left:90px;right:90px;height:520px;border-radius:30px;overflow:hidden;box-shadow:0 20px 60px #0009;border:8px solid #fff"><img src="{shot}" style="width:100%"></div>','SupplyMap is live on <y>Product Hunt</y> today')]
sel=sys.argv[1:]
for k,sl in P.items():
    for i,b in enumerate(sl,1):
        n=f'{k}-{i}'
        if sel and not any(n.startswith(s) for s in sel):continue
        Path(f'/tmp/{n}.html').write_text(f'<!doctype html><meta charset=utf-8><style>{CSS}</style>{b}')
        subprocess.run(['google-chrome','--headless=new','--no-sandbox','--hide-scrollbars','--window-size=1080,1350','--virtual-time-budget=1500',f'--screenshot=out/{n}.png',f'/tmp/{n}.html'],stderr=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
