// Reads jars, name, phone and ZIP out of a customer's message. Runs on the phone; the message is not sent anywhere.
// It never settles a doubt silently: whatever it had to assume comes back in `ask`, for Geetu to check.
(function(root){
const NUM = {a:1,an:1,one:1,ek:1,two:2,do:2,couple:2,three:3,teen:3,four:4,char:4,chaar:4,five:5,paanch:5,panch:5,six:6,seven:7,eight:8,nine:9,ten:10};
const N = "(\\d{1,2}|"+Object.keys(NUM).join("|")+")";
const JAR = "(?:jars?|bottles?|sets?|packs?|pieces?|pcs?|x|×|\\*|of|the|your|more|each|~\\d+~|\\s|-)*";
const WHAT = [
 ["Nimbu Mirch","(?:nimbu|nimboo|neembu|neemboo|limbu|lemon)(?:\\s+(?:mirchi?|chill?i(?:es)?|chil[ei]s?))?"],
 ["Sardi ka Magic","(?:sardi|sardee|sardiyon)(?:\\s+(?:ka|ki|da|k))?(?:\\s+magic)?|gobh?i(?:[\\s,]+(?:shalgam|gajar))*|shalgam|gajar"],
 ["Hari Mirch","(?:hari|haree|hara)(?:\\s+mirchi?)?|green\\s+(?:chill?i(?:es)?|chil[ei]s?|mirchi?)"],
 ["Butter Tomato","butter(?:\\s+(?:tomato(?:es)?|masala|sauce))?|tomato\\s+(?:butter|sauce)"],
 ["OG Masala","o\\.?g\\.?(?:\\s+masala)?|masala(?:\\s+sauce)?"],
 ["?","mirchi?|chill?i(?:es)?|chil[ei]s?"]
];
const num = s => /^\d/.test(s) ? Number(s) : NUM[s];
function readOrder(text, items){
 const got = {}, ask = [], out = {got, ask, name:"", phone:"", zip:"", how:""};
 const say = m => { if(!ask.includes(m)) ask.push(m); };
 let t = String(text||"").replace(/[\u200e\u200f\u202a-\u202e]/g,"").replace(/\u00a0|\u202f/g," ");
 // Copying several WhatsApp messages at once puts "[12/29, 8:10 PM] Name: " in front of each.
 const who = new Set();
 t = t.replace(/^\s*\[[^\]\n]*\d[^\]\n]*\]\s*([^:\n]{1,40}):\s*/gm,(m,n)=>{ who.add(n.trim().replace(/^~\s*/,"")); return ""; });
 const people = [...who].filter(n=>!/^\+?[\d\s().-]+$/.test(n)), numbers = [...who].filter(n=>/^\+?[\d\s().-]+$/.test(n));
 if(who.size>1) say("More than one person wrote in this text. Check the jars and the name.");
 else if(people.length) out.name = people[0];
 const PH = /(?:\+?1[\s.-]?)?\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b/;
 const ph = t.match(PH) || (numbers[0]||"").match(PH); if(ph) out.phone = ph[0].trim();
 t = t.replace(new RegExp(PH,"g")," ; ");
 const nm = t.match(/\b(?:my name is|name\s*[:\-]|this is)\s*([A-Z][\w'’-]*(?:[ ]+[A-Z][\w'’-]*)?)/i);
 if(nm && !out.name && /^[A-Z]/.test(nm[1])) out.name = nm[1].split(/\s+/).filter((w,i)=>!i||/^[A-Z]/.test(w)).join(" ");
 const zips = [...t.matchAll(/\b(\d{5})(?:-\d{4})?\b/g)]; if(zips.length) out.zip = zips[zips.length-1][1];
 t = t.replace(/\b\d{5}(?:-\d{4})?\b/g," ; ").toLowerCase().replace(/\b(\d{1,2})\s*-?\s*(?:oz|ounces?)\b\.?/g," ~$1~ ");
 out.how = /\b(ship|mail|courier|usps|ups)\b/.test(t) ? "Ship to me" : /\bpick(?:ing|ed)?[\s-]?(?:it |them )?up\b/.test(t) ? "Pickup" : /\bdrop[\s-]?off\b/.test(t) ? "Drop-off (NY and CT)" : /\bdeliver(y|ed)?\b/.test(t) ? "Local delivery" : "";
 if(/\b(no|not|don'?t|cancel|instead|without|except|change|nahi)\b/.test(t)) say("The message takes something back or changes it. Read it again before saving.");
 if(/\bas-\d{4}-[a-z0-9]{4}\b/.test(t)) say("This message has an order number, so it came from the order form and is already in the sheet. Don't add it again.");
 const re = new RegExp("(?<![a-z])(?:"+WHAT.map((w,i)=>`(?<p${i}>${w[1]})`).join("|")+")(?![a-z])","g");
 const hits = [...t.matchAll(re)].map(m=>({at:m.index, end:m.index+m[0].length, i:WHAT.findIndex((w,i)=>m.groups["p"+i]!==undefined), word:m[0]}));
 const before = new RegExp("(?<![\\w~])"+N+"(?![\\w~])"+JAR+"$"), after = new RegExp("^(?:\\s|pickles?|achaa?r|sauce|jars?|bottles?|~\\d+~|[:x×*(=-])*"+N+"(?![\\w~])");
 // "Sardi 2, Nimbu 1" puts numbers after the jar; "2 Sardi, 1 Nimbu" before it. The first jar shows which.
 const lead = hits.length && before.test(t.slice(0,hits[0].at));
 hits.forEach((h,n)=>{
  const pre = t.slice(n?hits[n-1].end:0, h.at), post = t.slice(h.end, hits[n+1]?hits[n+1].at:undefined);
  const a = pre.match(before), b = post.match(after), m = lead ? a : (b || a), name = WHAT[h.i][0];
  if(name==="?") return say("“"+h.word+"” could be Nimbu Mirch or Hari Mirch. Add the right one.");
  const sizes = Object.keys((items.find(x=>x.n===name)||{p:{}}).p); if(!sizes.length) return;
  if(/\b(?:no|not|without|cancel)\s+(?:the\s+|any\s+)?$/.test(pre)) return; // "no sardi": the warning above covers it
  let c = m ? num(m[1]) : 1;
  if(!m) say(`No number for ${name}, so I put 1.`);
  else if(m[1]==="do") say(`I read “do” as two ${name}. Check it.`);
  let size = sizes[0];
  if(sizes.length>1){
   const near = pre.slice(a?a.index:Math.max(0,pre.length-14)) + " " + post.slice(0,24);
   const oz = near.match(/~(\d+)~/), set = /\bsets?\b/.test(near);
   size = sizes.find(s=>oz ? s.startsWith(oz[1]+" oz") : set && /set of/.test(s));
   if(!size) return say(`Which size of ${name}? Add it below.`);
   if(/set of/.test(size) && !set) say(`${name} 6 oz is sold as a set of 2. I put ${c} set${c>1?"s":""}. Check it.`);
  } else { const oz = ((a?pre.slice(a.index):"")+post.slice(0,16)).match(/~(\d+)~/); if(oz && !size.startsWith(oz[1]+" ")) say(`They wrote ${oz[1]} oz, but ${name} comes in ${size}.`); }
  const k = name+"|"+size;
  if(got[k]) say(`${name} is in the message more than once. Check the number.`);
  got[k] = (got[k]||0)+c;
 });
 if(t.trim() && !hits.length) say("I couldn't find a jar in this message. Add them below.");
 return out;
}
root.readOrder = readOrder;
if(typeof module!=="undefined") module.exports = {readOrder};
})(this);
