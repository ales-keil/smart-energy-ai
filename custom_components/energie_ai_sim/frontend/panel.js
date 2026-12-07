const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(v,u='')=>v==null?'—':Number(v).toLocaleString('cs-CZ',{maximumFractionDigits:2})+' '+u;
const date=t=>t?new Date(t*1000).toLocaleString('cs-CZ',{timeZone:'Europe/Prague',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';
const precise=t=>t?new Date(t*1000).toLocaleString('cs-CZ',{timeZone:'Europe/Prague',hour:'2-digit',minute:'2-digit',second:'2-digit',fractionalSecondDigits:3}):'—';
const act=w=>({charge:'Nabíjení',sell:'Prodej',hold:'Bez obchodu'}[w?.mode]||w?.mode||'—');
const active=(a,t)=>a.find(w=>w.start<=t&&w.end>t);
const table=(cols,rows)=>'<div class="scroll"><table><thead><tr>'+cols.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(rows.length?'':'<p>Zatím bez dat.</p>')+'</div>';
const card=(l,v,h='')=>'<section><small>'+esc(l)+'</small><strong>'+esc(v)+'</strong>'+esc(h)+'</section>';
const block=(l,v)=>'<article><h2>'+esc(l)+'</h2>'+v+'</article>';
class SimPanel extends HTMLElement{
 constructor(){super();this.attachShadow({mode:'open'});this.page=0;this.shadowRoot.innerHTML=`<style>
 :host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color);font:15px/1.55 system-ui}
 main{max-width:1160px;margin:auto;padding:16px 16px 70px}header,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
 header b{color:#16202b;background:#ffc55a;border-radius:16px;padding:4px 12px;font-size:12px}
 h1{font-size:23px;margin:8px 0}h2{font-size:17px;margin:0 0 12px}small,th{color:var(--secondary-text-color)}
 button{border:none;padding:10px 14px;border-radius:12px;background:var(--secondary-background-color);color:inherit;font:inherit;cursor:pointer}
 select,input{font:inherit;box-sizing:border-box;max-width:100%;margin:4px 0;padding:6px;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color)}button:disabled{opacity:.5;cursor:default}button.on{background:#126965;color:white}nav{margin:16px 0}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
 section,article{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:16px;padding:16px;overflow-wrap:anywhere}
 article{margin:14px 0}strong{display:block;font-size:21px;margin:6px 0}.scroll{overflow-x:auto}
 table{border-collapse:collapse;width:100%;white-space:nowrap;text-align:left;font-size:14px}td,th{padding:8px 13px 8px 0;border-bottom:1px solid var(--divider-color)}
 .warn{border-left:4px solid #e49a29;padding:8px 12px;margin:10px 0}svg{width:100%;height:180px;touch-action:pan-y}input{width:100%}output{display:block;min-height:48px}
 @media(max-width:660px){.grid{grid-template-columns:1fr 1fr;gap:8px}section,article{padding:12px}strong{font-size:18px}main{padding:10px}}
 </style><main><header><button aria-label="Menu">☰</button><h1>Smart Energy AI</h1><b>SIM · 1.1.1</b></header><div id="livebar"></div><nav></nav><div id="msg"></div><div id="body">Načítám měření…</div></main>`;
 this.q=s=>this.shadowRoot.querySelector(s);this.q('header button').onclick=()=>this.dispatchEvent(new CustomEvent('hass-toggle-menu',{bubbles:true,composed:true}));
 ['Porovnání','Přehled a plán','Diagnostika','Řízení a nastavení'].forEach((name,i)=>{const b=document.createElement('button');b.textContent=name;b.onclick=()=>{this.page=i;this.draw()};this.q('nav').append(b)});
 }
 set hass(h){this.h=h;if(!this.loaded&&this.isConnected)this.refresh()}
 connectedCallback(){this.refresh();this.timer=setInterval(()=>this.refresh(),15000)}
 disconnectedCallback(){clearInterval(this.timer)}
 async refresh(){if(!this.h||this.busy)return;this.busy=true;try{
 try{this.live=await this.h.callApi('GET','energie_ai_sim/control');this.drawLive()}catch(e){this.q('#msg').textContent='Řadič není dostupný';}
 let d=await this.h.callApi('GET','energie_ai_sim/status');this.loaded=true;
 this.q('#msg').textContent=Date.now()/1000-d.row.ts>120?'Pozor, poslední měření je starší než dvě minuty.':'';
 if(d.row.ts!==this.d?.row.ts){this.d=d;if(this.page!==3||!this.q('#body').querySelector('form'))this.draw()}
 }catch(e){this.q('#msg').textContent='Měření nejsou dostupná. Poslední hodnoty mohou být zastaralé.'}finally{this.busy=false}}
 async control(command,extra={}){if(!this.h||(this.controlling&&command!=='stop'))return;const token=this.controlToken=(this.controlToken||0)+1;this.controlling=true;try{
 const result=await this.h.callApi('POST','energie_ai_sim/control',{command,...extra});if(token!==this.controlToken)return;this.live=result;this.edit=null;this.drawLive();this.draw();
 this.q('#msg').textContent='Příkaz zpracován.';
 }catch(e){if(token!==this.controlToken)return;this.q('#msg').textContent=e?.body?.error||e?.message||'Příkaz nebyl potvrzen. Zkontroluj zámek a podmínky.'}finally{if(token===this.controlToken)this.controlling=false}}
 drawLive(){const l=this.live;if(!l)return;
 this.q('header b').textContent=l.mode+' · '+l.version;this.q('header b').style.background=l.mode==='LIVE'?'#f7b76b':l.mode==='STOP'?'#f29a9a':'#ffc55a';
 const el=this.q('#livebar');el.innerHTML='<article style="padding:12px"><b>'+esc(l.mode)+'</b> · '+esc(l.status)+'<p>Zámek 2.6.3: '+(l.legacy_locked?'aktivní':'nepotvrzen')+' · fáze: '+esc(l.phase)+' · '+(l.recovery_pending?'OBNOVA NEDOKONČENA':'bez aktivní zálohy')+'</p>'+(l.error?'<div class="warn">'+esc(l.error)+'</div><button id="ack">Potvrdit vyřešenou chybu</button>':'')+'<button id="stop" style="background:#9e2929;color:white">STOP / obnovit</button> <button id="sim">SIMULACE</button> <button id="settings">Ostrý provoz / nastavení</button></article>';
 if(el.querySelector('#ack'))el.querySelector('#ack').onclick=()=>this.control('ack_error');
 el.querySelector('#stop').onclick=()=>this.control('stop');el.querySelector('#sim').onclick=()=>this.control('sim');el.querySelector('#settings').onclick=()=>{this.page=3;this.draw()};
 }
 livePage(){const l=this.live;if(!l){this.q('#body').textContent='Řadič není dostupný.';return}
 const busy=l.mode==='LIVE'||l.recovery_pending, disabled=busy?' disabled':'';
 let html=block('Bezpečný režim','<p>SIM pouze čte. LIVE řídí baterii Deye, ne Zappi ani bojler. Před LIVE musí být 2.6.3 s přídavným zámkem, CENTRÁLNÍ STOP aktivní, původní obnova potvrzena a auto odpojeno. Po restartu se LIVE automaticky nespustí.</p><div class="warn">Výstupní limit prodeje není hardwarová časová pojistka. Při výpadku HA může prodej pokračovat do nastaveného SOC. Časový program nabíjení Deye se denně opakuje, dokud není obnoven. Neodemykej 2.6.3 před potvrzenou obnovou.</div>');
 const plan=l.mode==='LIVE'?l.plan:l.preview?.plan;html+=block('Schválený plán / náhled',plan?.windows?.length?table(['Od','Do','Akce','kW','SOC'],plan.windows.map(w=>[date(w.start),date(w.end),act(w),fmt(w.power),fmt(w.end_soc,'%')])):'<p>Nejprve přepočítej náhled. Náhled platí 5 minut.</p>');
 if(!busy)html+=block('Aktivace','<button id="import">Převzít parametry 2.6.3</button> <button id="preview">Vypočítat LIVE náhled</button><p><label>Pro potvrzení napiš OSTRY PROVOZ <input id="confirm" autocomplete="off" style="max-width:220px"></label></p><p><label><input id="risk" type="checkbox" style="width:auto"> Rozumím rizikům při výpadku HA: denní opakování nabíjení a prodej bez hardwarové časové pojistky.</label></p><button id="arm"'+(!l.preview?' disabled':'')+'>Schválit plán a zapnout LIVE</button>');
 const names={kapacita:'Kapacita baterie (kWh)',nabijeni_kw:'Max. nabíjení (kW)',prodej_kw:'Max. prodej (kW)',min_soc:'Min. SOC (%)',nakup_cena:'Cena NT (Kč/kWh)',ucinnost_cyklu:'Účinnost cyklu (%)',min_cena:'Min. cena prodeje (Kč/kWh)',spotreba_kw:'Odhad spotřeby (kW)',dum_rezerva_soc:'Rezerva domu (p. b.)',hystereze_prodeje:'Hystereze prodeje (%)',pred_koncem_nt:'Ukončit před NT (min)',nocni_cil_soc:'Noční cíl (%)',nocni_rezerva_min:'Noční rezerva (min)',min_vysledek_kc:'Min. výsledek (Kč)',ucinnost:'Účinnost směru (%)',prepocet_interval:'Interval (min; rezervováno)',cena_vt:'Cena VT (Kč/kWh)',ekonomika:'Ekonomický režim',vykon_rezim:'Odhad výkonu',strategie_nabijeni:'Strategie nabíjení',strategie_prodeje:'Strategie prodeje',rezerva_rezim:'Rezerva',spotreba_rezim:'Předpověď spotřeby',rezerva_dum:'Rezerva pro dům',bms_plan:'BMS odhad',nt_do99:'Dobíjení v NT',nocni_dve_faze:'Dvoufázové nabíjení',tyden95:'Týdenní 95 %',test_nabijeni:'Pasivní měření nabíjení'};
 const values=this.edit||l.settings, schema=l.settings_schema;let form='<form><div class="grid">';
 for(const [k,v] of Object.entries(schema.number))form+='<label>'+esc(names[k]||k)+'<input data-k="'+esc(k)+'" type="number" step="any" min="'+v[1]+'" max="'+v[2]+'" value="'+esc(values[k])+'"'+disabled+'></label>';
 for(const [k,v] of Object.entries(schema.select))form+='<label>'+esc(names[k]||k)+'<select data-k="'+esc(k)+'"'+disabled+'>'+v.map(x=>'<option'+(x===values[k]?' selected':'')+'>'+esc(x)+'</option>').join('')+'</select></label>';
 for(const k of Object.keys(schema.boolean))form+='<label><input style="width:auto" data-k="'+esc(k)+'" type="checkbox"'+(values[k]?' checked':'')+disabled+'> '+esc(names[k]||k)+'</label>';
 form+='</div><p><button type="submit"'+disabled+'>Uložit vlastní parametry</button></p></form>';html+=block('Vlastní parametry LIVE',form);
 this.q('#body').innerHTML=html;
 const body=this.q('#body');if(!busy){body.querySelector('#import').onclick=()=>this.control('import');body.querySelector('#preview').onclick=()=>this.control('preview');body.querySelector('#arm').onclick=()=>this.control('arm',{id:l.preview?.id,confirm:body.querySelector('#confirm').value,ack_sale_risk:body.querySelector('#risk').checked});}
 const read=()=>Object.fromEntries([...body.querySelectorAll('[data-k]')].map(e=>[e.dataset.k,e.type==='checkbox'?e.checked:e.type==='number'?Number(e.value):e.value]));body.querySelector('form').oninput=()=>{this.edit=read()};body.querySelector('form').onsubmit=e=>{e.preventDefault();this.control('settings',{settings:read()})};
 }
 draw(){
 [...this.q('nav').children].forEach((b,i)=>b.className=i===this.page?'on':'');
 if(this.page===3){this.livePage();return}
 if(!this.d)return;const d=this.d,r=d.row;
 [...this.q('nav').children].forEach((b,i)=>b.className=i===this.page?'on':'');
 let html='<p>'+esc(date(r.ts))+' · '+esc(r.tariff)+' · '+fmt(r.price,'Kč/kWh')+'</p>';
 for(const msg of [...r.notes,r.status!=='SIMULACE'&&r.status,r.guard,r.stop!=='samostatný profil'&&!r.legacy&&'Chybí porovnatelný uložený interval 2.x.',false,r.model?.includes('nedostupný')&&r.model])if(msg)html+='<div class="warn">'+esc(msg)+'</div>';
 const grid=(...a)=>'<div class="grid">'+a.join('')+'</div>';
 const windows=a=>table(['Od','Do','Akce','Výkon','Odhad SOC'],a.filter(w=>w.end>r.ts).map(w=>[date(w.start),date(w.end),act(w),fmt(w.power,'kW'),fmt(w.end_soc,'%')]));
 if(!this.page){
 html+=grid(card('Návrh simulace',r.sim,fmt(r.sim_kw,'kW')),card('Uložený plán 2.x',r.legacy,fmt(r.legacy_kw,'kW')),card('Skutečnost',r.actual,r.owner));
 html+=block('Probíhá plánovaná akce?',grid(card('Provedení plánu 2.x',r.execution,r.legacy_reason||r.phase),card('Podmínky simulace',r.feasibility,'SOC při výpočtu '+fmt(r.soc_at_plan,'%')),card('Bez očekávaného toku',fmt(r.missing_seconds,'s'),'První pozorovaný tok od začátku okna: '+fmt(r.first_flow_delay_s,'s'))));
 if(r.covered_seconds)html+='<p>Tok baterie ve směru plánu v aktuálním okně: '+fmt(r.direction_kwh,'kWh')+' · pokryto '+fmt(r.covered_seconds/60,'min')+'. Odhad z výkonu baterie, bez určení původu energie.</p>';
 if(d.incidents.length)html+=block('Poslední upozornění',table(['Kdy','Co se změnilo'],d.incidents.slice(0,5).map(x=>[date(x.ts),x.message])));
 html+=block('Živá měření',grid(card('SOC',fmt(r.soc,'%'),'BMS '+fmt(r.bms,'kW')),card('Baterie',fmt(r.battery,'kW'),'+ vybíjení'),card('Síť',fmt(r.grid,'kW'),'+ odběr'),card('Dům / UPS',fmt(r.house,'kW')),card('FVE',fmt(r.pv,'kW')),card('Auto',fmt(r.car,'kW'))));
 html+=grid(card('Shoda plánů za 24 h',fmt(r.agreement,'%'),r.paired+' z '+r.count+' vzorků lze porovnat'),card('Odchylka SOC',fmt(r.error,'p. b.'),r.forecast?'Měření '+date(r.forecast[3])+' oproti odhadu '+fmt(r.forecast[2],'%'):'Čekám na konec úseku'),card('Další nebo probíhající akce',r.next_action));
 html+=block('Odchylka skutečného SOC od předpovědi',grid(card('První zachycený plán 2.x',fmt(r.original_error,'p. b.'),r.original_forecast?date(r.original_forecast[1]):'Čekám na měření'),card('První odhad SIM',fmt(r.first_sim_error,'p. b.'),r.forecast?date(r.forecast[1]):''),card('Poslední odhad SIM',fmt(r.error,'p. b.'),r.forecast?date(r.forecast[1]):'')));
 html+='<p>Shoda porovnává plánovanou akci a výkon. Přetok do sítě může pocházet i z FVE. Odchylka je měření minus předpověď. Porovnávej odhady pro stejný konec úseku.</p>';
 if(r.wallbox||r.plug||r.vehicle_soc!=null||r.car!=null)html+=block('Wallbox a auto',grid(card('Wallbox',r.wallbox,r.plug),card('Příkon',fmt(r.car,'kW')),card('SOC auta',fmt(r.vehicle_soc,'%'))));
 if(r.summer!=='Vypnuto')html+=block('Letní režim · pouze odhad',grid(card('Přebytek po rezervě',fmt(r.surplus_kw,'kW')),card('Voda',fmt(r.water,'°C')),card('Bojler',fmt(r.heater_kw,'kW')))+'<p>'+esc(r.summer)+'</p>');
 if(r.stop!=='samostatný profil')html+=block('Stávající řízení',table(['Oblast','Stav'],[['Priorita / rezervace',r.priority_note],['Deye',r.owner],['Baterie',r.controller],['Auto',r.auto],['Domácnost NT',r.home],['Ruční prodej',r.manual_sale],['Ruční nabíjení',r.manual_charge]]));
 if(r.site_stats){const p=r.site_stats.periods;html+=block('Celková finanční bilance domácnosti',table(['Období','Data','Náklady Kč','Tržby Kč','Bilance Kč'],[7,30,60].map(n=>[n+' dní',(p[n]?.days||0)+'/'+n+' · '+fmt(p[n]?.hours,'h'),p[n]?.days?fmt(-p[n].cost):'—',fmt(p[n]?.revenue),fmt(p[n]?.balance)]))+table(['Období','Odběr NT kWh','Odběr VT kWh','Odběr celkem kWh','Dodávka kWh','Neznámý tarif kWh'],[7,30,60].map(n=>[n+' dní',fmt(p[n]?.import_nt_kwh),fmt(p[n]?.import_vt_kwh),fmt(p[n]?.import_kwh),fmt(p[n]?.export_kwh),fmt(p[n]?.import_unknown_tariff_kwh)]))+'<small>Samostatné měření od instalace 1.1, uzavřené dny. Chybějící údaje nejsou nulová spotřeba. Nejde o součet s 2.6.3.</small>');}
 if(r.trade_stats){const x=r.trade_stats;html+=block('Skutečné obchodní cykly LIVE',table(['Období','Nákup kWh','Prodej kWh','Náklad Kč','Tržba Kč','Potvrzená marže Kč'],[['7 dní','7dni'],['Celkem','celkem']].map(([n,k])=>[n,...['buy_kwh','sell_kwh','cost','revenue','profit'].map(f=>fmt(x[k+'_'+f]))]))+'<small>'+esc(x.quality)+'</small>');}
 html+=block('Posledních 60 měření',table(['Čas','SIM','2.x','SOC','Baterie kW','Síť kW','Provedení'],d.recent.map(x=>[precise(x.ts),x.sim,x.legacy,fmt(x.soc,'%'),fmt(x.battery),fmt(x.grid),x.execution])));
 }else if(this.page===1){
 html+=block('Cena a obě plánované akce','<small>Oranžová cena · šedé NT · modré nabíjení · zelený prodej. Horní pás SIM, dolní 2.x. Vyber interval v grafu nebo posuvníkem.</small><div id="chart"></div>');
 html+=block('Simulace · '+date(r.sim_created),'<p>'+esc(r.reason)+'</p>'+windows(d.windows));
 if(r.stop!=='samostatný profil')html+=block('Uložený plán 2.x · '+date(r.legacy_created),windows(d.legacy));
 html+=block('Odhad obchodních cyklů simulace',table(['Den','Nákup Kč','Tržba Kč','Rozdíl Kč'],d.economics.map(x=>[x.day,fmt(x.cost),fmt(x.revenue),fmt(x.net)]))+'<small>Odhad podle pravidel plánovače. Nezahrnuje samostatné rezervní nákupy. Skutečný výdělek se zde nevykazuje.</small>');
 html+=block('Rozvrh HDO',table(['Datum','Nízký tarif'],d.days.map(x=>[x.date,x.intervals])));html+=block('Společná časová osa',table(['Od','Do','Kdo','Akce','Podmínka'],d.timeline.map(x=>[date(x.start),date(x.end),x.owner,x.action,x.condition])));
 }else{
 const summary=x=>[x.state,x.phase,x.plan?x.plan.windows.filter(w=>['charge','sell'].includes(w.mode)).length+' obchodních oken':null].filter(Boolean).join(' · ');
 html+=block('Změny vstupů v pořadí od nejnovější',table(['Čas v Praze','Entita','Před','Po'],d.changes.map(x=>[date(x.ts).split(' ')[0]+' '+precise(x.ts),x.entity,summary(x.before),summary(x.after)])));
 html+=block('Vstupy a výpočet',table(['Údaj','Hodnota'],[['Plánovač','2.6.3 / integrace 1.1.1'],['Učení',r.model],['Stáří NT',fmt(r.nt_age,'s')],['Odpočet NT',r.duration],['Stáří SOC',fmt(r.soc_age,'s')],['Stáří entity plánu 2.x',fmt(r.legacy_age,'s')],['Teplota',fmt(r.temperature,'°C')],['Priorita auta',r.car_priority?'ano':'ne'],['CENTRÁLNÍ STOP 2.x',r.stop],['Poslední export v relaci',r.export||'—']]));
 html+=block('Export pro rozbor','Na zařízení Smart Energy AI v nastavení integrace stiskni „Export porovnání do ZIP“. Soubor najdeš v <code>/config/energie_ai_sim_data/energie_ai_sim_export.zip</code>. Obsahuje soukromé provozní údaje.');
 html+=block('Nenalezené entity profilu ('+d.missing.length+')','Některé jsou volitelné.<p>'+d.missing.map(esc).join('<br>')+'</p>');
 }
 this.q('#body').innerHTML=html;if(this.page===1)this.chart()
 }
 chart(){const d=this.d,a=Object.entries(d.prices).map(([s,v])=>[Date.parse(s)/1000,v/1000]).filter(x=>x[0]>=Math.floor(d.row.ts/900)*900).sort((x,y)=>x[0]-y[0]),el=this.q('#chart');
 if(!a.length){el.textContent='Bez cen';return}
 const lo=Math.min(0,...a.map(x=>x[1])),hi=Math.max(lo+1,...a.map(x=>x[1])),start=a[0][0],end=a.at(-1)[0]+900,X=t=>1000*(t-start)/(end-start),Y=v=>135-125*(v-lo)/(hi-lo);
 let path='',shapes='';a.forEach(([t,v],i)=>{const x=X(t),w=X(t+900)-x;path+=(i&&a[i-1][0]+900===t?'L':'M')+x+' '+Y(v)+'h'+w;
 if(active(d.nt,t+450))shapes+='<rect x="'+x+'" width="'+w+'" height="142" fill="#89939e" opacity=".22"/>'});
 [d.windows,d.legacy].forEach((ws,i)=>ws.filter(w=>w.end>start&&['charge','sell'].includes(w.mode)).forEach(w=>{shapes+='<rect x="'+X(Math.max(start,w.start))+'" y="'+(146+i*16)+'" width="'+Math.max(0,X(w.end)-X(Math.max(w.start,start)))+'" height="12" fill="'+(w.mode==='sell'?'#27ae78':'#328ce5')+'"/>'}));
 el.innerHTML='<svg viewBox="0 0 1000 180" preserveAspectRatio="none">'+shapes+'<path d="'+path+'" stroke="#ef9930" stroke-width="2.5" fill="none" vector-effect="non-scaling-stroke"/><path d="M'+X(d.row.ts)+' 0v180" stroke="#e54848" stroke-width="3"/><line y2="180" stroke="currentColor" stroke-width="2"/></svg><div style="display:flex;justify-content:space-between"><small>'+date(start)+'</small><small>'+date(end)+'</small></div><input aria-label="Čtvrthodina" type="range" min="0" max="'+(a.length-1)+'"><output></output>';
 const slider=el.querySelector('input'),svg=el.querySelector('svg');
 const segment=(ws,t,label)=>{const cuts=[...new Set([t,t+900,...ws.flatMap(w=>[w.start,w.end]).filter(x=>x>t&&x<t+900)])].sort((a,b)=>a-b);return cuts.slice(0,-1).map((x,j)=>date(x).slice(-5)+'–'+date(cuts[j+1]).slice(-5)+' '+label(active(ws,x))).join(', ')};
 const show=i=>{slider.value=i;const [t,v]=a[i];this.selected=t;const line=svg.querySelector('line');for(const k of ['x1','x2'])line.setAttribute(k,X(t+450));el.querySelector('output').textContent=date(t)+' – '+date(t+900).slice(-5)+' · '+fmt(v,'Kč/kWh')+' · '+segment(d.nt,t,w=>w?'NT':'mimo známé NT')+' · SIM '+segment(d.windows,t,act)+' · 2.x '+segment(d.legacy,t,act)};
 slider.oninput=()=>show(+slider.value);svg.onpointerdown=svg.onpointermove=e=>{const b=svg.getBoundingClientRect(),t=start+(e.clientX-b.left)/b.width*(end-start);show(Math.max(0,a.findLastIndex(x=>x[0]<=t)))};
 show(Math.max(0,a.findIndex(x=>x[0]===this.selected)))
 }
}
if(!customElements.get('energie-ai-sim-panel'))customElements.define('energie-ai-sim-panel',SimPanel);
