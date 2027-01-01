"""Writes the batch pages that the back-label QR codes open.

QR codes on the labels hold https://aseesfoodsllc.com/b/NM, /b/HM and /b/SKM.
The Shopify store redirects those paths here (order.aseesfoodsllc.com/b/<code>/).
Run: python3 b/build.py   (from the repo root)
Oil: mustard for the jars in stock now (Dec 29, 2026). The next batch has olive oil: change it back then.
"""
import html, os

HERE = os.path.dirname(os.path.abspath(__file__))
STORAGE = 'Keep refrigerated at 40°F or below.'
KITCHEN = 'Made in a shared kitchen that also handles milk, wheat, soy, eggs, peanuts, tree nuts and sesame.'

JARS = [
    dict(code='NM', lot='NM', old='NM', name='Nimbu Mirch', eng='Lemon chilli pickle in mustard oil', img='b/img/nimbu-front.jpg',
         net='8 oz (227 g)', sku='ASEES-NM-08',
         ing='Organic lemon, green chilli, organic mustard oil, mustard seeds, organic spices.',
         story=['Nimbu mirch, lemon and green chilli, is the pickle that sits on the table at every meal in so many Indian homes. Sharp, sour and hot, it wakes up a plain plate of dal and rice.',
                'Ours is made in small batches with organic lemon, fresh green chilli, mustard seeds and our own spice mix, set in organic mustard oil.'],
         enjoy=['With dal, rice and a spoon of ghee', 'Alongside parathas, poori or thepla', 'Chopped into a sandwich, wrap or egg bhurji']),
    dict(code='HM', lot='HM', old='HM', name='Hari Mirch', eng='Green chilli pickle in mustard oil', img='b/img/hari-front.jpg',
         net='8 oz (227 g)', sku='ASEES-HM-08',
         ing='Green chilli, organic mustard oil, organic lemon, mustard seeds, organic spices.',
         story=['Hari mirch is green chilli pickle at its simplest: fresh chillies, spice, oil and a squeeze of lemon.',
                'Ours is made in small batches with organic mustard oil, organic lemon and mustard seeds. It is hot and tangy, the bite that a home-cooked thali is missing without it.'],
         enjoy=['With khichdi, dal-chawal or curd rice', 'Next to aloo paratha and a bowl of dahi', 'Sliced over chaat, eggs or a cheese toastie']),
    dict(code='SKM', lot='SM', old='SK', name='Sardi ka Magic', eng='Cauliflower, turnip and carrot pickle', img='b/img/sardi-front.jpg',
         net='12 oz (340 g)', sku='ASEES-SKM-12',
         ing='Organic carrot, organic turnip, organic cauliflower, organic mustard oil, organic onion, organic garlic, organic ginger, organic jaggery, organic apple cider vinegar, mustard seeds, organic spices.',
         story=['Sardi ka Magic is the winter pickle of North India: gobhi, shalgam and gajar (cauliflower, turnip and carrot), made when the cold months bring the best vegetables.',
                'Ours brings the organic vegetables together with onion, garlic, ginger, mustard seeds and spices in organic mustard oil, with organic jaggery and apple cider vinegar for the sweet and sour balance this pickle is known for.'],
         enjoy=['With makki di roti, parathas or puri', 'Beside rajma-chawal or chole', 'On a cheese board or in a grain bowl']),
]

PAGE = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} – meet your batch | Asees Foods</title>
<meta name="description" content="{name}, {eng_l}. Ingredients, storage and how to read the batch number on your jar.">
<link rel="canonical" href="https://aseesfoodsllc.com/b/{code}">
<meta property="og:title" content="{name} – meet your batch">
<meta property="og:description" content="{eng}. Small batch, made fresh, kept cold.">
<meta property="og:image" content="https://order.aseesfoodsllc.com/{img}">
<meta property="og:type" content="website">
<link rel="icon" href="/logo.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:ital,wght@1,600;1,700&family=Montserrat:wght@400;600;700&display=swap">
<style>
:root{{color-scheme:light;--ink:#2e2a24;--mute:#6b6258;--gold:#c9a227;--chi:#b5211b;--grn:#2f5e35;--line:#e8e2d6}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:#fff;color:var(--ink);font:16px/1.6 Montserrat,system-ui,sans-serif;overflow-x:clip}}
.wrap{{max-width:720px;margin:0 auto;padding:0 18px}}
header{{padding:18px 0 14px;border-bottom:4px solid var(--gold)}}
header img{{display:block;width:min(340px,80%);height:auto;margin:0 auto}}
.band{{background:var(--grn);color:#fbf6ea;text-align:center;padding:10px 12px;font-weight:700;letter-spacing:.1em;font-size:13px}}
main{{padding:22px 0 30px}}
h1,h2{{font-family:Fraunces,Georgia,serif;font-style:italic;line-height:1.08;margin:0;color:var(--chi)}}
h1{{font-size:clamp(2.3rem,9vw,3.2rem)}}
.eng{{color:var(--grn);font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-size:14px;margin:6px 0 18px}}
.hero{{display:block;width:100%;height:auto;border-radius:12px;border:1px solid var(--line)}}
section{{margin-top:28px}}
h2{{font-size:26px;margin-bottom:10px}}
p{{margin:0 0 12px}}
ul{{margin:0;padding-left:20px}}
.card{{border:1px solid var(--line);border-radius:14px;padding:14px 16px}}
.facts{{display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;margin:0}}
.facts dt{{font-weight:700}}
.facts dd{{margin:0}}
.cold{{background:var(--grn);color:#fff;border:2px solid var(--gold);border-radius:10px;padding:12px 14px;font-weight:600}}
.cold b{{letter-spacing:.14em}}
.lot{{font:700 clamp(1.15rem,5.5vw,1.5rem) ui-monospace,Menlo,Consolas,monospace;letter-spacing:.04em;display:flex;flex-wrap:wrap;gap:4px;margin:6px 0 12px}}
.lot span{{border:1.5px solid var(--ink);border-radius:6px;padding:2px 8px}}
.key{{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;margin:0 0 14px}}
.key dt{{font-family:ui-monospace,Menlo,Consolas,monospace;font-weight:700}}
.key dd{{margin:0}}
label{{display:block;font-weight:600;margin-bottom:4px}}
.row{{display:flex;gap:8px}}
input{{flex:1;font:inherit;font-size:16px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;text-transform:uppercase}}
button{{font:inherit;font-weight:700;min-height:44px;padding:0 18px;border:0;border-radius:10px;background:var(--grn);color:#fff;cursor:pointer}}
#out{{margin-top:10px;font-weight:600}}
#out.bad{{color:var(--chi)}}
.contact a{{color:var(--grn);font-weight:700}}
.others{{display:flex;flex-wrap:wrap;gap:10px}}
.others a{{color:var(--chi);font:italic 700 18px Fraunces,Georgia,serif}}
footer{{font-size:.85rem;color:var(--mute);text-align:center;padding:18px;border-top:4px solid var(--gold)}}
:focus-visible{{outline:3px solid var(--chi);outline-offset:2px}}
</style>
</head>
<body>
<header><div class="wrap"><img src="/logo.png" alt="Asees Foods – A blessing in every jar" width="900" height="281"></div></header>
<div class="band">SMALL BATCH · MADE FRESH, KEPT COLD</div>
<main class="wrap">
<h1>{name}</h1>
<p class="eng">{eng}</p>
<img class="hero" src="/{img}" alt="{name} jar label" width="1200" height="600">

<section>
<h2>Meet your batch</h2>
{story}
</section>

<section>
<h2>What's in the jar</h2>
<div class="card">
<p><b>Ingredients:</b> {ing}</p>
<dl class="facts">
<dt>Net weight</dt><dd>{net}</dd>
<dt>SKU</dt><dd>{sku}</dd>
</dl>
<p style="margin:12px 0 0;color:var(--mute)">{kitchen}</p>
</div>
</section>

<section>
<div class="cold"><b>KEEP REFRIGERATED</b><br>{storage} Use a clean, dry spoon each time, keep the pickle under the oil, and enjoy it by the best-by date on your jar.</div>
</section>

<section>
<h2>Read your batch number</h2>
<p>Look under the jar. The sticker on the bottom shows your batch number, after the word LOT, and your best-by date. The batch number looks like this:</p>
<div class="lot" aria-label="Example batch number {lot}-261228-1"><span>{lot}</span>-<span>261228</span>-<span>1</span></div>
<dl class="key">
<dt>{lot}</dt><dd>{name}</dd>
<dt>261228</dt><dd>The day it was made: year, month, day (December 28, 2026)</dd>
<dt>1</dt><dd>Batch made that day (1 is the first, 2 the second)</dd>
</dl>
<p>Does your jar have a label on the back instead? Its lot looks like L-{old}-26353-A, and you can check that here too.</p>
<form id="f" class="card" novalidate>
<label for="lotin">Type the batch number from your jar</label>
<div class="row"><input id="lotin" name="lot" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="{lot}-261228-1"><button>Check</button></div>
<div id="out" role="status" aria-live="polite"></div>
</form>
</section>

<section>
<h2>How to enjoy it</h2>
<ul>{enjoy}</ul>
</section>

<section class="contact">
<h2>Questions about your jar?</h2>
<p>We'd love to hear from you. Tell us your batch number and we can look up your batch.</p>
<p>Email <a href="mailto:orders@aseesfoodsllc.com">orders@aseesfoodsllc.com</a><br>WhatsApp <a href="https://wa.me/15512976601">551-297-6601</a></p>
<p style="color:var(--mute)">Made by ASEES Foods LLC, Allendale, NJ 07401</p>
</section>

<section>
<h2>Our other pickles</h2>
<div class="others">{others}</div>
</section>
</main>
<footer>© 2026 Asees Foods LLC · A blessing in every jar<br><a href="/privacy/" target="_blank" rel="opener" style="display:inline-block;padding:10px 14px;color:inherit">Privacy policy</a></footer>
<script src="/track.js"></script>
<script>
(function(){{
var NAMES={names};
var f=document.getElementById('f'),inp=document.getElementById('lotin'),out=document.getElementById('out');
function check(v){{
  var t=String(v).toUpperCase().replace(/[\\u2010-\\u2015]/g,'-').replace(/\\s+/g,'').replace(/^LOT[:#]?/,'');
  var m=t.match(/^([A-Z]{{2}})-?(\\d{{2}})(\\d{{2}})(\\d{{2}})-?([1-9]\\d?)$/),old=m?null:t.match(/^L-?([A-Z]{{2,3}})-?(\\d{{2}})(\\d{{3}})-?([A-Z])$/),d,n,ok;
  if(m){{d=new Date(Date.UTC(2000+ +m[2],m[3]-1,+m[4]));ok=d.getUTCMonth()===m[3]-1&&d.getUTCDate()===+m[4];n=+m[5];}}
  else if(old){{m=old;d=new Date(Date.UTC(2000+ +m[2],0,+m[3]));ok=+m[3]>0&&d.getUTCFullYear()===2000+ +m[2];n=m[4].charCodeAt(0)-64;}}
  else{{out.className='bad';out.textContent='That doesn\\u2019t look like a batch number. It looks like {lot}-261228-1.';return;}}
  if(!ok){{out.className='bad';out.textContent='The date in that number isn\\u2019t a real date. Please check your jar again.';return;}}
  var p=NAMES[m[1]],when=d.toLocaleDateString('en-US',{{timeZone:'UTC',weekday:'long',month:'long',day:'numeric',year:'numeric'}});
  var ord=['first','second','third','fourth','fifth'][n-1]||('number '+n);
  out.className='';
  out.textContent=(p?p:'Asees jar ('+m[1]+')')+', made on '+when+', the '+ord+' batch that day.'+(p&&p!=='{name}'?' This page is for {name}.':'');
}}
f.addEventListener('submit',function(e){{e.preventDefault();check(inp.value);}});
var q=new URLSearchParams(location.search).get('lot');if(q){{inp.value=q;check(q);}}
}})();
</script>
</body>
</html>
'''

names = {k: j['name'] for j in JARS for k in (j['lot'], j['old'])}
names.update(OG='OG Masala', BT='Butter Tomato')
for j in JARS:
    e = html.escape
    others = ''.join(f'<a href="/b/{o["code"]}/">{e(o["name"])}</a>' for o in JARS if o is not j)
    page = PAGE.format(
        code=j['code'], lot=j['lot'], old=j['old'], name=e(j['name']), eng=e(j['eng']), eng_l=e(j['eng'].lower()),
        img=j['img'], net=e(j['net']), sku=j['sku'], ing=e(j['ing']), kitchen=e(KITCHEN), storage=e(STORAGE),
        story=''.join(f'<p>{e(s)}</p>' for s in j['story']),
        enjoy=''.join(f'<li>{e(s)}</li>' for s in j['enjoy']),
        others=others, names=repr(names).replace("'", '"'))
    d = os.path.join(HERE, j['code'])
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w').write(page)
print('wrote', ', '.join(j['code'] for j in JARS))
