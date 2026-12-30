// Geetu's page for adding an order that came by WhatsApp, text or phone. It goes to the same order sheet as the order form.
// Jars, prices, towns and the sheet's address are read from the order form itself, so they are kept in one place.
(async function(){
const $ = id => document.getElementById(id);
const money = v => Number.isInteger(v) ? String(v) : v.toFixed(2), cents = v => Math.round(v*100)/100;
const PICKUP="Pickup", LOCAL="Local delivery", DROP="Drop-off (NY and CT)", SHIPPED="Ship to me", ASK="Not decided yet";
let F;
try {
 const page = await (await fetch("../index.html",{cache:"no-cache"})).text();
 const take = (n,end) => { const a = page.indexOf(`\nconst ${n} = `), b = page.indexOf(end,a); if(a<0||b<0) throw Error(n); return page.slice(a,b+end.length); };
 F = Function(take("LOG",'";')+take("ITEMS","\n];")+take("SOLD_OUT","];")+take("LOCAL_FEE",";")+take("LOCAL_TOWNS","};")+take("SHIP_ZIPS",'=>x.split(" ")));')+"\nreturn {LOG,ITEMS,SOLD_OUT,LOCAL_FEE,LOCAL_TOWNS,SHIP_ZIPS};")();
 if(!F.ITEMS.length || !/^https:\/\/script\.google\.com\//.test(F.LOG)) throw Error("form");
} catch(e){ $("err").textContent = "I couldn't load the jars and prices. Check your connection and open this again."; return; }
const jars = F.ITEMS.flatMap(it=>Object.keys(it.p).map(s=>({k:it.n+"|"+s, t:`${it.n} ${s}`, n:it.n, s, p:it.p[s], c:Number((s.match(/set of (\d+)/)||[0,1])[1]), out:F.SOLD_OUT.includes(it.n)})));
const q = {};
$("jars").innerHTML = jars.map((j,i)=>`<div class="jar" id="j${i}"><span>${j.n}<small>${j.s} · $${money(j.p)}${j.out?" · sold out on the form":""}</small></span><button type="button" data-i="${i}" data-d="-1" aria-label="One less ${j.t}">−</button><output>0</output><button type="button" data-i="${i}" data-d="1" aria-label="One more ${j.t}">+</button></div>`).join("");
[PICKUP,LOCAL,DROP,SHIPPED,ASK].forEach(h=>$("how").add(new Option(h===SHIPPED?"Ship it":h,h))); $("how").value = ASK;
$("ss").add(new Option("Choose","")); Object.keys(F.SHIP_ZIPS).forEach(s=>$("ss").add(new Option(s)));
const zip = () => /^\d{5}$/.test($("zp").value.trim()) ? $("zp").value.trim() : "";
const states = () => zip() ? Object.keys(F.SHIP_ZIPS).filter(s=>F.SHIP_ZIPS[s].split(",").some(r=>{ const [a,b]=r.split("-").map(Number), n=Number(zip().slice(0,3)); return n>=a&&n<=b; })) : [];
const state = () => states().length===1 ? states()[0] : states().includes($("ss").value) ? $("ss").value : "";
const lines = () => jars.filter(j=>q[j.k]>0).map(j=>({t:`${q[j.k]} x ${j.t}`, v:cents(j.p*q[j.k]), c:q[j.k]*j.c, out:j.out, n:j.n}));
const items = () => lines().map(l=>l.t).join("; ");
let quote = null, asking = "", quoteErr = "", timer = 0, busy = false, oid = "";
const key = () => [items(),state(),zip()].join("|");
const ready = () => quote && quote.key===key() && Date.now()-quote.at<6e5;
function fee(){ const h = $("how").value; return h===LOCAL ? F.LOCAL_FEE : h===SHIPPED ? (ready() ? quote.price : null) : 0; }
function show(){
 const h = $("how").value, L = lines(), f = fee();
 jars.forEach((j,i)=>{ $("j"+i).querySelector("output").textContent = q[j.k]||0; $("j"+i).classList.toggle("on",q[j.k]>0); });
 $("addr").hidden = h!==LOCAL && h!==SHIPPED; $("cityBox").hidden = h!==SHIPPED; $("stateBox").hidden = h!==SHIPPED || states().length<2;
 $("zl").querySelector("small").hidden = h===LOCAL || h===SHIPPED;
 $("ship").textContent = h===LOCAL ? `Delivery is $${money(F.LOCAL_FEE)}.` : h===ASK ? "Saved without a delivery charge. Delivery or shipping would be extra." : h!==SHIPPED ? "" : f ? `Shipping is $${money(f)} (${quote.service}).` : asking ? "Getting the shipping price..." : quoteErr || "Add the jars and ZIP code to get the shipping price.";
 $("tot").textContent = "$"+money(cents(L.reduce((a,l)=>a+l.v,0)+(L.length?f||0:0)));
 $("save").disabled = busy;
}
function price(){
 clearTimeout(timer); quoteErr = "";
 if($("how").value===SHIPPED && items() && state() && !ready()) timer = setTimeout(()=>{
  const k = asking = key(); show();
  const stop = new AbortController(), t = setTimeout(()=>stop.abort(),25000);
  fetch(F.LOG,{method:"POST",signal:stop.signal,body:JSON.stringify({action:"shipQuote",items:items(),state:state(),zip:zip()})}).then(r=>r.json())
   .then(d=>{ if(asking!==k) return; if(d&&d.ok&&Number(d.price)>0) quote={key:k,at:Date.now(),price:cents(Number(d.price)),service:String(d.service||"")}; else quoteErr=(d&&d.error)||"I couldn't get a shipping price."; })
   .catch(()=>{ if(asking===k) quoteErr="I couldn't get a shipping price."; })
   .finally(()=>{ clearTimeout(t); if(asking===k){ asking=""; show(); } });
 },500);
 show();
}
$("jars").addEventListener("click",e=>{ const b=e.target.closest("button"); if(!b) return; const k=jars[b.dataset.i].k; q[k]=Math.max(0,(q[k]||0)+Number(b.dataset.d)); $("err").textContent=""; price(); });
["how","zp","ss"].forEach(id=>$(id).addEventListener("input",price));
let filled = {}; // what the last message filled in, so a new message replaces it but never what Geetu typed
function read(){
 const r = readOrder($("msg").value, F.ITEMS);
 Object.keys(q).forEach(k=>delete q[k]); Object.assign(q, r.got);
 [["nm",r.name],["ph",r.phone],["zp",r.zip],["how",r.how||ASK]].forEach(([id,v])=>{ const now=$(id).value; if(!now || now===filled[id] || (id==="how"&&now===ASK)) { $(id).value=v; filled[id]=v; } });
 jars.filter(j=>j.out&&q[j.k]).forEach(j=>r.ask.push(`${j.n} is marked sold out on the form.`));
 $("warn").replaceChildren(...r.ask.map(x=>{ const li=document.createElement("li"); li.textContent=x; return li; })); $("warn").hidden = !r.ask.length;
 $("err").textContent = ""; price();
}
$("msg").addEventListener("input",read);
$("paste").addEventListener("click",async()=>{
 try { const t = await navigator.clipboard.readText(); if(!t.trim()) throw 0; $("msg").value = t; read(); }
 catch(e){ $("msg").focus(); $("err").textContent = "Hold your finger on the white box, then tap Paste."; }
});
const newId = () => { const d=new Date(); return "AS-"+String(d.getMonth()+1).padStart(2,"0")+String(d.getDate()).padStart(2,"0")+"-"+Math.random().toString(36).slice(2,6).toUpperCase().padEnd(4,"0"); };
$("save").addEventListener("click",()=>{
 if(busy) return;
 const L=lines(), h=$("how").value, z=zip(), nm=$("nm").value.trim(), ph=$("ph").value.trim(), st=$("st").value.trim(), ci=$("ci").value.trim();
 const bad = !L.length ? ["Add at least one jar.","msg"] : !nm ? ["Add the customer's name.","nm"] : ph && ph.replace(/\D/g,"").length<10 ? ["That phone number is too short. Fix it or leave it empty.","ph"]
  : $("zp").value.trim() && !z ? ["The ZIP code needs 5 digits.","zp"] : (h===LOCAL||h===SHIPPED) && !st ? ["Add the street address.","st"] : h===SHIPPED && !ci ? ["Add the city.","ci"] : (h===LOCAL||h===SHIPPED) && !z ? ["Add the ZIP code.","zp"]
  : h===LOCAL && !F.LOCAL_TOWNS[z] ? ["That ZIP code is outside local delivery. Choose shipping or pickup.","how"] : h===SHIPPED && !state() ? [states().length?"Choose the state.":"We don't ship to that ZIP code.",states().length?"ss":"zp"] : h===SHIPPED && !ready() ? ["Wait for the shipping price, then tap Save again.","how"] : null;
 if(bad){ if(bad[0].startsWith("Wait")) price(); $("err").textContent=bad[0]; $(bad[1]).scrollIntoView({block:"center"}); $(bad[1]).focus({preventScroll:true}); return; }
 const f = fee(), total = cents(L.reduce((a,l)=>a+l.v,0)+f);
 const address = h===LOCAL ? `${st}, ${F.LOCAL_TOWNS[z]}, NJ ${z}` : h===SHIPPED ? `${st}, ${ci}, ${state()} ${z}` : z;
 oid = oid || newId(); busy = true; show(); $("err").textContent = "";
 // The same fields the order form sends.
 const body = {oid, name:nm, phone:ph, items:items(), jars:L.reduce((a,l)=>a+l.c,0), total, due:money(total), zelleName:"", how:h, address, pay:"Zelle", notes:["Added by Geetu",$("nt").value.trim()].filter(Boolean).join(". "), src:"geetu"};
 fetch(F.LOG,{method:"POST",mode:"no-cors",keepalive:true,body:JSON.stringify(body)}).then(()=>{
  $("what").textContent = `${nm}: ${L.map(l=>l.t).join(", ")}. Total $${money(total)}. Order ${oid}.`;
  $("replyText").value = [`Hi ${nm.split(" ")[0]}, I have your order:`, ...L.map(l=>`${l.t}: $${money(l.v)}`), f?`${h===LOCAL?"Delivery":"Shipping"}: $${money(f)}`:"", `Total: $${money(total)}`, h===ASK?"Would you like pickup, delivery or shipping? Delivery and shipping are extra.":"", "You can pay by Zelle to orders@aseesfoodsllc.com (ASEES FOODS LLC). Thank you!"].filter(Boolean).join("\n");
  $("reply").textContent = "Copy a reply for the customer"; $("edit").hidden = $("bar").hidden = true; $("done").hidden = false; scrollTo(0,0); oid = "";
 }).catch(()=>{ $("err").textContent = "Not saved: no connection. Your order is still here. Tap Save again."; }).finally(()=>{ busy=false; show(); });
});
$("reply").addEventListener("click",async e=>{ const b=e.currentTarget; try { await navigator.clipboard.writeText($("replyText").value); b.textContent="Copied. Paste it in the chat"; } catch(x){ $("replyText").select(); } });
$("again").addEventListener("click",()=>{ ["msg","nm","ph","st","ci","zp","nt","ss"].forEach(id=>$(id).value=""); $("how").value=ASK; filled={}; read(); $("edit").hidden=$("bar").hidden=false; $("done").hidden=true; scrollTo(0,0); });
show();
})();
