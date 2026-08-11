"""Regresiones del cableado Agenda ↔ Calendario ↔ Perfil ↔ Cotizador."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
HE = (ROOT / "web" / "HE.html").read_text(encoding="utf-8")
SHELL = (ROOT / "web" / "shell.jsx").read_text(encoding="utf-8")
CALENDAR = (ROOT / "web" / "calendar.jsx").read_text(encoding="utf-8")
CLIENT = (ROOT / "web" / "client.jsx").read_text(encoding="utf-8")
SIMULATOR = (ROOT / "web" / "simulator.jsx").read_text(encoding="utf-8")
DATA = (ROOT / "web" / "data.js").read_text(encoding="utf-8")


def run_node(source: str) -> dict:
    result = subprocess.run(
        ["node", "-e", source], cwd=ROOT, check=True, text=True, capture_output=True
    )
    return json.loads(result.stdout)


class AgendaIntegrationStaticTest(unittest.TestCase):
    def test_router_sidebar_and_ai_badges_are_wired(self):
        self.assertIn('src="agenda.jsx"', HE)
        self.assertIn('case "agenda":', HE)
        self.assertIn('<AgendaView navigate={navigate} viewParams={viewParams} />', HE)
        self.assertIn("Inteligencia comercial", SHELL)
        self.assertIn('{ id: "calendar", icon: "calendar", label: "Calendario", badge: "IA" }', SHELL)
        self.assertIn('{ id: "agenda", icon: "clock", label: "Agenda"', SHELL)
        self.assertIn('{ id: "simulator", icon: "gauge", label: "Cotizador", badge: "IA" }', SHELL)
        self.assertIn('Calendario <span className="pill mono"', CALENDAR)

    def test_cross_module_entry_points_are_visible(self):
        self.assertIn("CalendarAgendaSummary", CALENDAR)
        self.assertIn("calAgendaByClientDate", CALENDAR)
        self.assertIn("operationProbability:", CALENDAR)
        self.assertIn('navigate("agenda", calAgendaCreateParams(row))', CALENDAR)
        self.assertIn("Compromiso sin señal predictiva", CALENDAR)
        self.assertIn("item: dayAgenda[0].id, cu: dayAgenda[0].cu", CALENDAR)
        self.assertIn("item: visible[0].id, cu: visible[0].cu", CALENDAR)
        self.assertIn('id: "agenda", label: "Agenda"', CLIENT)
        self.assertIn("ClientAgendaPanel", CLIENT)
        self.assertIn("Agendar contacto", CLIENT)
        self.assertIn("Agendar seguimiento", SIMULATOR)
        self.assertIn('source: "cotizador"', SIMULATOR)
        self.assertIn('source: "cotizacion-guardada"', SIMULATOR)

    def test_calendar_and_profile_accept_canonical_backend_schedule_fields(self):
        self.assertIn("function calAgendaTime(item)", CALENDAR)
        self.assertIn("item?.scheduledTime", CALENDAR)
        self.assertIn("function clientAgendaTime(item)", CLIENT)
        self.assertIn("item?.scheduledTime", CLIENT)
        self.assertNotIn('item.dueTime || "Todo el día"', CALENDAR)
        self.assertNotIn('calAgendaTime(a) || "23:59"', CALENDAR)
        self.assertNotIn('clientAgendaTime(a) || "23:59"', CLIENT)

    def test_data_helpers_and_refresh_event_are_exposed(self):
        for helper in (
            "loadAgendaItems", "loadAgendaItem", "createAgendaItem",
            "updateAgendaItem", "cancelAgendaItem", "addAgendaInteraction",
            "loadAgendaContacts", "saveAgendaContact", "deleteAgendaContact",
            "exportAgendaIcs", "loadAgendaCounts", "agendaOwner",
        ):
            self.assertIn(helper, DATA)
        self.assertIn('new CustomEvent("kyo:agenda-updated"', DATA)
        self.assertIn('window.addEventListener("kyo:agenda-updated"', SHELL)
        self.assertIn('window.addEventListener("kyo:agenda-updated"', CALENDAR)
        self.assertIn('window.addEventListener("kyo:agenda-updated"', CLIENT)

    def test_simulator_client_switch_is_atomic_and_race_guarded(self):
        self.assertIn("simClientSelectionDefaults", SIMULATOR)
        self.assertIn("const selectClient = value =>", SIMULATOR)
        self.assertIn("onChange={selectClient}", SIMULATOR)
        self.assertIn("simControllerRef.current?.abort()", SIMULATOR)
        self.assertIn("const requestId = ++simRequestIdRef.current", SIMULATOR)
        self.assertIn("simIsLatestRequest(simMountedRef.current, requestId, simRequestIdRef.current", SIMULATOR)
        self.assertIn("setTimeout(() => runSim(), 0)", SIMULATOR)

    def test_client_profile_accepts_the_current_curve_contract(self):
        self.assertIn("curveResp.curve || (curveResp.scenarios || [])", CLIENT)
        self.assertIn("expRevenue: row.expRevenue ?? row.expected_revenue", CLIENT)


@unittest.skipUnless(shutil.which("node"), "Node is required for JS regressions")
class AgendaIntegrationRuntimeTest(unittest.TestCase):
    def test_calendar_prefill_and_backend_schedule_fields_execute(self):
        script = r"""
const fs=require('fs'),vm=require('vm');
const calendar=fs.readFileSync('web/calendar.jsx','utf8');
const client=fs.readFileSync('web/client.jsx','utf8');
const calStart=calendar.indexOf('function calAgendaDate');
const calEnd=calendar.indexOf('function calWeekStart',calStart);
const clientStart=client.indexOf('function clientAgendaDate');
const clientEnd=client.indexOf('function clientAgendaVisual',clientStart);
const ctx={Date,String,Number,Object,Array}; vm.createContext(ctx);
vm.runInContext(calendar.slice(calStart,calEnd)+'\n'+client.slice(clientStart,clientEnd)+'\nthis.api={calAgendaByDate,calAgendaCreateParams,clientAgendaTime};',ctx);
const grouped=ctx.api.calAgendaByDate([
 {id:'late',scheduledDate:'2026-08-10',scheduledTime:'08:30',status:'pending'},
 {id:'all-day',scheduledDate:'2026-08-10',allDay:true,status:'pending'},
 {id:'early',scheduledDate:'2026-08-10',scheduledTime:'07:15',status:'pending'},
]);
const valid=ctx.api.calAgendaCreateParams({cu:'000123',date:'2026-08-10',probability:.73});
const invalid=ctx.api.calAgendaCreateParams({cu:'000123',date:'2026-08-10',probability:1.2});
console.log(JSON.stringify({order:grouped['2026-08-10'].map(item=>item.id),time:ctx.api.clientAgendaTime({scheduledTime:'09:45'}),valid,invalid}));
"""
        result = run_node(script)
        self.assertEqual(["all-day", "early", "late"], result["order"])
        self.assertEqual("09:45", result["time"])
        self.assertEqual("000123", result["valid"]["cu"])
        self.assertEqual(0.73, result["valid"]["operationProbability"])
        self.assertNotIn("operationProbability", result["invalid"])

    def test_profile_id_migrates_once_and_agenda_helpers_scope_requests(self):
        script = r"""
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('web/data.js','utf8');
const profileStart=source.indexOf('  const DEFAULT_USER =');
const profileEnd=source.indexOf('  function initials',profileStart);
const agendaStart=source.indexOf('  function agendaOwner()');
const agendaEnd=source.indexOf('  window.KYO = {',agendaStart);
const storage=new Map([['kyo_user_profile',JSON.stringify({name:'Ana',team:'Banca Empresa',position:'Trader',portfolioName:'Mesa 1'})]]);
const calls=[],events=[];
const ctx={
  TRADERS:['Mesa 1'], DEFAULT_USER:null, URLSearchParams, Blob,
  localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,String(v)),removeItem:k=>storage.delete(k)},
  CustomEvent:function(type,init){this.type=type;this.detail=init&&init.detail;},
  window:{KYO:{},dispatchEvent:e=>events.push(e.type)},
  fetch:async (url,options={})=>{
    calls.push({url:String(url),method:options.method||'GET',body:options.body?JSON.parse(options.body):null});
    const payload=String(url).includes('/counts')?{ok:true,counts:{pending:2,overdue:1}}:
      options.method==='POST'?{ok:true,item:{id:'A1'}}:{ok:true,items:[],total:0};
    return {ok:true,json:async()=>payload,headers:{get:()=> 'application/json'}};
  },
  console,Math,Date,String,Number,Object,Array,Set,Map,JSON,Promise,globalThis:null,
};
ctx.globalThis=ctx; vm.createContext(ctx);
const extracted=source.slice(profileStart,profileEnd)
  +'\nconst user=loadUserProfile(); window.KYO.user=user;\n'
  +source.slice(agendaStart,agendaEnd)
  +'\nthis.api={loadUserProfile,saveUserProfile,agendaOwner,loadAgendaItems,createAgendaItem,loadAgendaCounts};';
vm.runInContext(extracted,ctx);
(async()=>{
 const first=ctx.api.loadUserProfile(); const second=ctx.api.loadUserProfile();
 const saved=ctx.api.saveUserProfile({...second,email:'ana@banco.pe'});
 await ctx.api.loadAgendaItems({cu:'00000123',date:'2026-08-10',includeCompleted:true});
 await ctx.api.createAgendaItem({cu:'00000123',title:'Llamar'});
 await ctx.api.loadAgendaCounts();
 console.log(JSON.stringify({first:first.profileId,second:second.profileId,saved:saved.profileId,email:saved.email,calls,events,stored:JSON.parse(storage.get('kyo_user_profile'))}));
})();
"""
        result = run_node(script)
        self.assertRegex(result["first"], r"^[0-9a-f-]{36}$")
        self.assertEqual(result["first"], result["second"])
        self.assertEqual(result["first"], result["saved"])
        self.assertEqual("ana@banco.pe", result["stored"]["email"])
        self.assertIn("ownerId=" + result["first"], result["calls"][0]["url"])
        self.assertIn("cu=00000123", result["calls"][0]["url"])
        self.assertEqual("00000123", result["calls"][1]["body"]["cu"])
        self.assertEqual(result["first"], result["calls"][1]["body"]["ownerId"])
        self.assertEqual(["kyo:agenda-updated"], result["events"])

    def test_client_a_b_a_restores_each_clients_own_spread(self):
        script = r"""
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('web/simulator.jsx','utf8');
const start=source.indexOf('function simQuoteSpread');
const end=source.indexOf('function simObservedSpreadRange',start);
const dataSource=fs.readFileSync('web/data.js','utf8');
const tStart=dataSource.indexOf('function typicalTicket');
const tEnd=dataSource.indexOf('/* SQLite quote row',tStart);
const typicalTicketSrc=dataSource.slice(tStart,tEnd);
const ctx={window:{KYO:{}},Date,Math,Number,String};
vm.createContext(ctx);
vm.runInContext(typicalTicketSrc+'\nwindow.KYO.typicalTicket=typicalTicket;',ctx);
vm.runInContext(source.slice(start,end)+'\nthis.api={simClientSelectionDefaults};',ctx);
const client=(cu,spread,ticket,product)=>({cu,quotes:[],stats:{medianAccepted:spread,avgTicketUSD:ticket,mainProduct:product||'Spot'}});
const a=client('A',9,100000),b=client('B',15.4,200000,'Forward');
const first=ctx.api.simClientSelectionDefaults(a,'Compra');
const middle=ctx.api.simClientSelectionDefaults(b,'Venta');
const last=ctx.api.simClientSelectionDefaults(a,'Venta');
console.log(JSON.stringify({first,middle,last}));
"""
        result = run_node(script)
        self.assertEqual(9, result["first"]["spread"])
        # La mediana llega con un decimal desde el backend; la mesa cotiza enteros.
        self.assertEqual(15, result["middle"]["spread"])
        self.assertEqual("Forward", result["middle"]["product"])
        self.assertEqual("Venta", result["middle"]["tipo"])
        self.assertEqual(9, result["last"]["spread"])

    def test_simulator_renders_b_immediately_and_rejects_late_a_response(self):
        script = r"""
const fs=require('fs'),vm=require('vm'),Babel=require('./web/vendor/babel.min.js');
let hooks=[],cursor=0,pendingEffects=[],dirty=false;
let params={cu:'A',product:'Spot',tipo:'Compra',spread:'17',volume:'777000'},output;
const depsEqual=(a,b)=>a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i]));
function useState(init){const i=cursor++;if(!hooks[i])hooks[i]={value:typeof init==='function'?init():init};const set=v=>{const next=typeof v==='function'?v(hooks[i].value):v;if(!Object.is(next,hooks[i].value)){hooks[i].value=next;dirty=true}};return[hooks[i].value,set]}
function useRef(init){const i=cursor++;if(!hooks[i])hooks[i]={value:{current:init}};return hooks[i].value}
function useMemo(fn,deps){const i=cursor++;if(!hooks[i]||!depsEqual(hooks[i].deps,deps))hooks[i]={deps,value:fn()};return hooks[i].value}
function useCallback(fn,deps){return useMemo(()=>fn,deps)}
function useEffect(fn,deps){const i=cursor++,prev=hooks[i];if(!prev||!depsEqual(prev.deps,deps)){pendingEffects.push({i,fn,prev});hooks[i]={deps,cleanup:prev&&prev.cleanup}}}
const React={Fragment:'fragment',createElement(type,props,...children){return{tag:typeof type==='string'?type:null,component:typeof type==='function'?(type.name||'anonymous'):null,props:{...(props||{}),children}}},useState,useRef,useMemo,useCallback,useEffect};
const clients=[
 {cu:'A',name:'Alpha',pair:'USD/PEN',sector:'X',quotes:[],stats:{medianAccepted:9,avgTicketUSD:100000,mainProduct:'Spot',mainTrader:'T'}},
 {cu:'B',name:'Beta',pair:'USD/PEN',sector:'Y',quotes:[],stats:{medianAccepted:21,avgTicketUSD:250000,mainProduct:'Forward',mainTrader:'T'}},
];
const requests={};
const dataSource2=fs.readFileSync('web/data.js','utf8');
const t2=dataSource2.indexOf('function typicalTicket');
const typicalTicket=new Function('return '+dataSource2.slice(t2,dataSource2.indexOf('/* SQLite quote row',t2)).replace(/^function typicalTicket/,'function'))();
const context={React,window:{KYO:{typicalTicket,getVisibleClients:()=>clients,clients,dataStore:{mode:'uploaded'},fmt:{usd:String,tc:String,date:String},fx:{impliedTc:()=>3.5},market:{spot:3.5},user:{}},addEventListener(){},removeEventListener(){}},fetch:(url,options)=>{const body=JSON.parse(options.body);return new Promise(resolve=>{requests[body.cu]={resolve,signal:options.signal,body}})},AbortController,setTimeout,clearTimeout,console,Icon(){},Avatar(){},ActivityHeatmap(){},ProbGauge(){},DecisionChip(){},alert(){},document:{addEventListener(){},removeEventListener(){}}};
vm.createContext(context);vm.runInContext(Babel.transform(fs.readFileSync('web/simulator.jsx','utf8'),{presets:['react']}).code,context);
function navigate(view,next){params={...next};dirty=true}
function render(){let loops=0;do{dirty=false;cursor=0;pendingEffects=[];output=context.SimulatorView({navigate,initialCU:params.cu||'',viewParams:params});const effects=[...pendingEffects];for(const effect of effects){if(effect.prev&&effect.prev.cleanup)effect.prev.cleanup();hooks[effect.i].cleanup=effect.fn()}if(++loops>20)throw new Error('render loop')}while(dirty)}
function walk(node,visit){if(!node||typeof node!=='object')return;if(Array.isArray(node))return node.forEach(value=>walk(value,visit));visit(node);walk(node.props&&node.props.children,visit)}
function find(name){let found;walk(output,node=>{if(!found&&node.component===name)found=node});return found}
const pause=()=>new Promise(resolve=>setTimeout(resolve,4));
async function waitFor(predicate,label){
 const started=Date.now();
 while(!predicate()){
   await pause();
   if(dirty)render();
   if(Date.now()-started>150)throw new Error('Timeout esperando '+label);
 }
}
(async()=>{
 render();await waitFor(()=>requests.A,'request A');
 const deepLinkOffer={...requests.A.body};
 find('ClientCombo').props.onChange('B');render();await waitFor(()=>requests.B,'request B');
 const bRoute={...params},aWasAborted=requests.A.signal.aborted;
 requests.B.resolve({ok:true,json:async()=>({ok:true,result:{recommended:22,conservative:20,aggressive:24,probability:.8,confidence:.7}})});
 await pause();if(dirty)render();
 const recommendedB=find('LiveSpreadPicker').props.result.recommended;
 requests.A.resolve({ok:true,json:async()=>({ok:true,result:{recommended:8,conservative:7,aggressive:9,probability:.8,confidence:.7}})});
 await pause();if(dirty)render();
 const afterLateA=find('LiveSpreadPicker').props.result.recommended;
 find('ClientCombo').props.onChange('A');render();
 console.log(JSON.stringify({deepLinkOffer,bRoute,aWasAborted,recommendedB,afterLateA,backA:{...params}}));
})();
"""
        result = run_node(script)
        self.assertEqual(17, result["deepLinkOffer"]["spread"])
        self.assertEqual(777000, result["deepLinkOffer"]["volumeUSD"])
        self.assertEqual(21, result["bRoute"]["spread"])
        self.assertEqual(250000, result["bRoute"]["volume"])
        self.assertTrue(result["aWasAborted"])
        self.assertEqual(22, result["recommendedB"])
        self.assertEqual(22, result["afterLateA"])
        self.assertEqual(9, result["backA"]["spread"])
        self.assertEqual(100000, result["backA"]["volume"])


if __name__ == "__main__":
    unittest.main()
