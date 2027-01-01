// Visit and click counting for the order form, the jar pages and Our Story.
// Visits go to our sheet and Google Analytics. Clicks go only to Google Analytics, each under its own plain name ("tap_add_nimbu_mirch_8_oz"),
// so Reports > Engagement > Events lists them with nothing to set up there. Names come from the page's own fixed words, never from
// what a visitor typed, a link's address or an order number: see tapName before adding a button.
// What is counted here is described to customers in privacy/index.html. Change both together.
//   ?from=wa, ?from=ig, ?from=qr    where a link was shared
//   ?from=p-7k2m9x                  a personal link: a random code. Who it belongs to is only in the private sheet ("Links" tab).
//   no ?from=                       the plain link: fromApp() below looks at which app or site opened it. Most WhatsApp taps don't say, so they stay "direct".
//   ?from=owner                     stops counting this phone or computer
(function(){
 const GA_ID = "G-ZH4BCY0F6Y"; // Google Analytics "ASEES order form". Empty turns it off.
 // Keep "Enhanced measurement" OFF for this stream in Google Analytics: it records link clicks, and the WhatsApp link holds the customer's name and phone.
 const LOG = "https://script.google.com/macros/s/AKfycbxLFuFCvDD8vE55CD4amG4hixsIO0FFGMz8M3fp6m0B-LbXXtCKoyU1xi5kRaj_yLHTxQ/exec";
 const store = (s,k,v) => { try { if(v===undefined) return s().getItem(k); s().setItem(k,v); } catch(e){} return null; };
 const visit = () => sessionStorage, device = () => localStorage;
 const jar = location.pathname.match(/\/b\/(NM|HM|SKM)\b/i);
 const story = /^\/story\b/.test(location.pathname);
 const page = jar ? "jar-"+jar[1].toLowerCase() : story ? "story" : "form";
 const q = (new URLSearchParams(location.search).get("from")||"").toLowerCase();
 const given = /^[a-z0-9][a-z0-9-]{0,19}$/.test(q) ? q : "";
 if(given==="owner") store(device,"asees_owner","1");
 const off = store(device,"asees_owner")==="1";
 // The app or site that opened the plain link, when the browser says so. Only our own short code is kept, never the address it came from.
 const fromApp = () => {
  const ua = navigator.userAgent, r = document.referrer, host = (r.match(/^(?:https?|android-app):\/\/([^\/?#:]+)/i)||["",""])[1].toLowerCase();
  if(host===location.hostname) return "direct";
  const is = d => host===d || host.endsWith("."+d);
  if(/\bInstagram\b/.test(ua) || is("instagram.com") || host==="com.instagram.android") return "ig";
  if(/\bFBA[NV]\b/.test(ua) || is("facebook.com") || is("messenger.com") || /^com\.facebook\./.test(host)) return "fb";
  if(is("whatsapp.com") || /^com\.whatsapp(\.|$)/.test(host)) return "wa";
  if(/(^|\.)google\.[a-z]{2,3}(\.[a-z]{2})?$/.test(host) && !/^(mail|docs|drive|script|accounts)\./.test(host) || host==="com.google.android.googlequicksearchbox") return "google";
  if(is("bing.com") || is("duckduckgo.com") || is("search.yahoo.com")) return "search";
  return is("aseesfoodsllc.com") ? "store" : story ? "story" : "direct";
 };
 const src = given && given!=="owner" ? given : store(visit,"asees_from") || (jar ? "qr" : fromApp());
 store(visit,"asees_from",src);
 const ga = GA_ID && !off && location.hostname==="order.aseesfoodsllc.com"; // tests and previews are not counted
 const count = name => { if(ga) window.gtag("event",name.slice(0,40)); }; // Google's limit is 40 letters
 const FIELDS = {nm:"name",ph:"phone",how:"delivery_choice",ad:"address",sa:"street",sc:"city",sz:"zip",ss:"state",zn:"zelle_name",nt:"notes",lotin:"lot_code",chgSent:"already_sent_tick"};
 window.asees = {src: off ? "owner" : src, sent(){ count("order_sent"); },
  // The form didn't go through because something is missing. field = the id of what is missing, never what is in it.
  stopped(field){ count("stopped_"+(field==="menu" ? "no_jars" : FIELDS[field]||"other")); }};
 if(off) return;
 if(!story && store(visit,"asees_seen_"+page)!=="1"){ // the sheet only knows the form and the jar pages
  store(visit,"asees_seen_"+page,"1");
  try { fetch(LOG,{method:"POST",mode:"no-cors",keepalive:true,body:JSON.stringify({action:"visit",page,src})}).catch(()=>{}); } catch(e){}
 }
 if(!ga) return;
 window.dataLayer = window.dataLayer||[]; window.gtag = function(){ dataLayer.push(arguments); };
 gtag("js",new Date());
 // Google gets "personal", never the personal code, and an address without the original ?from=.
 gtag("config",GA_ID,{page_location:location.origin+location.pathname+"?utm_medium=link&utm_source="+(src.startsWith("p-")?"personal":src), allow_google_signals:false, allow_ad_personalization_signals:false});
 const s = document.createElement("script"); s.async = true; s.src = "https://www.googletagmanager.com/gtag/js?id="+GA_ID; document.head.appendChild(s);

 const plain = t => (t||"").toLowerCase().replace(/[^a-z0-9]+/g,"_").replace(/^_+|_+$/g,"");
 const FIXED = {meClear:"clear_my_details",clink:"pay_now",cardAgain:"card_try_again",walink:"whatsapp_after_order",chgLink:"change_my_order",zlink:"zelle_page"};
 const WORDS = "#go,#chgCancel,#cardBack,#paid,#chgYes,#chgNo,#chgRetry"; // buttons whose words are always our own
 function tapName(at){
  const el = at.closest("a,button,input,select,textarea,summary,label");
  if(!el){
   const item = at.closest(".item"), pic = at.closest(".pic,.about img,img");
   if(pic) return "picture_"+(item ? plain(item.querySelector("h3").textContent) : plain((pic.getAttribute("src")||"").split("/").pop().split(".")[0])||"other");
   const box = at.closest("header,footer,.total,#menu,#f,#sumBox,#done,#chgTop");
   return "nothing_"+(!box ? "page" : {menu:"jars",f:"details",sumBox:"summary",done:"payment",chgTop:"change"}[box.id] || (box.matches(".total") ? "total_bar" : box.localName));
  }
  if(el.localName==="label") return el.control ? "" : "nothing_details"; // the browser sends a second click for the box it belongs to
  if(el.localName==="summary") return "zelle_help";
  if(el.name==="way") return el.value==="Zelle" ? "pay_zelle" : "pay_card";
  if(FIELDS[el.id]) return "field_"+FIELDS[el.id];
  if(FIXED[el.id]) return FIXED[el.id];
  if(el.matches(WORDS)) return plain(el.textContent);
  if(["cz","ca","ce"].includes(el.id)) return "copy_"+{cz:"zelle_tag",ca:"amount",ce:"zelle_email"}[el.id];
  if(el.dataset.k) return plain(el.getAttribute("aria-label").split(" for $")[0].replace(" one "," ")); // "Add one Hari Mirch 8 oz for $12.99"
  if(el.matches(".more")) return (el.getAttribute("aria-expanded")==="true" ? "close_" : "")+plain(el.getAttribute("aria-label"));
  if(el.closest("#surveyBtns")) return "heard_"+plain(el.textContent);
  if(el.localName!=="a") return el.closest("form")?.querySelector("#lotin") ? "check_lot_code" : "other_button";
  if(/(^|\.)wa\.me$/.test(el.hostname)) return "whatsapp";
  if(el.protocol==="mailto:") return "email";
  if(el.origin===location.origin) return "open_"+(plain(el.pathname)||"order_form");
  return "link_"+(/(^|\.)shopify\.com$/.test(el.hostname) ? "shopify" : "other");
 }
 // Before the page's own handlers run, because some of them change the button's words. Clicks made by our own code don't count.
 document.addEventListener("click",e=>{ if(!e.isTrusted || !(e.target instanceof Element)) return;
  try { const n = tapName(e.target); if(n) count("tap_"+n); } catch(err){} },true);
 // Which way of getting the jars was picked: one of our own four choices.
 document.addEventListener("change",e=>{ if(e.target.id==="how") count("choose_"+plain(e.target.value)); },true);
})();
