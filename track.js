// Visit counting for the order form and the jar pages.
// It sends the page and the link used. It never sends anything a visitor types.
//   ?from=wa, ?from=ig, ?from=qr    where a link was shared
//   ?from=p-7k2m9x                  a personal link: a random code. Who it belongs to is only in the private sheet ("Links" tab).
//   ?from=owner                     stops counting this phone or computer
(function(){
 const GA_ID = "G-ZH4BCY0F6Y"; // Google Analytics "ASEES order form". Empty turns it off.
 // Keep "Enhanced measurement" OFF for this stream in Google Analytics: it records link clicks, and the WhatsApp link holds the customer's name and phone.
 const LOG = "https://script.google.com/macros/s/AKfycbxLFuFCvDD8vE55CD4amG4hixsIO0FFGMz8M3fp6m0B-LbXXtCKoyU1xi5kRaj_yLHTxQ/exec";
 const store = (s,k,v) => { try { if(v===undefined) return s().getItem(k); s().setItem(k,v); } catch(e){} return null; };
 const visit = () => sessionStorage, device = () => localStorage;
 const jar = location.pathname.match(/\/b\/(NM|HM|SKM)\b/i);
 const page = jar ? "jar-"+jar[1].toLowerCase() : "form";
 const q = (new URLSearchParams(location.search).get("from")||"").toLowerCase();
 const given = /^[a-z0-9][a-z0-9-]{0,19}$/.test(q) ? q : "";
 if(given==="owner") store(device,"asees_owner","1");
 const off = store(device,"asees_owner")==="1";
 const src = given && given!=="owner" ? given : store(visit,"asees_from") || (jar ? "qr" : "direct");
 store(visit,"asees_from",src);
 const ga = GA_ID && !off && location.hostname==="order.aseesfoodsllc.com"; // tests and previews are not counted
 window.asees = {src: off ? "owner" : src, sent(){ if(ga) window.gtag("event","order_sent"); }};
 const note = document.getElementById("trackNote");
 if(note) note.textContent = "We count visits and which link was used" + (GA_ID ? ". Google Analytics also shows us the approximate city and type of device." : ".") + (jar ? "" : " Your name and number reach us only when you tap Send.");
 if(off) return;
 if(store(visit,"asees_seen_"+page)!=="1"){
  store(visit,"asees_seen_"+page,"1");
  try { fetch(LOG,{method:"POST",mode:"no-cors",keepalive:true,body:JSON.stringify({action:"visit",page,src})}).catch(()=>{}); } catch(e){}
 }
 if(!ga) return;
 window.dataLayer = window.dataLayer||[]; window.gtag = function(){ dataLayer.push(arguments); };
 gtag("js",new Date());
 // Google gets "personal", never the personal code, and an address without the original ?from=.
 gtag("config",GA_ID,{page_location:location.origin+location.pathname+"?utm_medium=link&utm_source="+(src.startsWith("p-")?"personal":src), allow_google_signals:false, allow_ad_personalization_signals:false});
 const s = document.createElement("script"); s.async = true; s.src = "https://www.googletagmanager.com/gtag/js?id="+GA_ID; document.head.appendChild(s);
})();
