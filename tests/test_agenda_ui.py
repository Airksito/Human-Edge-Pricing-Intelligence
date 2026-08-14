"""Regresiones ejecutables y de contrato para la Agenda comercial."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
AGENDA = (ROOT / "web" / "agenda.jsx").read_text(encoding="utf-8")


class AgendaStaticContractTest(unittest.TestCase):
    def test_personal_agenda_uses_only_shared_data_helpers(self):
        for helper in (
            "agendaOwner",
            "loadAgendaItems",
            "loadAgendaItem",
            "createAgendaItem",
            "updateAgendaItem",
            "addAgendaInteraction",
            "loadAgendaContacts",
            "saveAgendaContact",
            "deleteAgendaContact",
            "exportAgendaIcs",
            "simulatePricingBatch",
        ):
            self.assertIn(helper, AGENDA)
        self.assertIn('addEventListener("kyo:agenda-updated"', AGENDA)
        self.assertIn('ownerId: owner.id', AGENDA)
        self.assertIn('cu: form.scope === "bank" ? null : (cu || null)', AGENDA)
        self.assertIn('form.scope === "client" && !cu', AGENDA)

    def test_outlook_snapshot_always_carries_both_spread_views(self):
        self.assertIn("intelligenceSnapshot: {", AGENDA)
        self.assertIn("pricing: normalizedPricing", AGENDA)
        self.assertIn("historicalSpread: historical", AGENDA)
        self.assertIn('recommendedSpread: agendaResult(normalizedPricing, "recommended")', AGENDA)
        self.assertIn("viewParams.operationProbability", AGENDA)
        self.assertIn("operationProbability: agendaFirstFinite(form.operationProbability)", AGENDA)
        self.assertIn("spread histórico y spread recomendado", AGENDA)
        self.assertIn("Sin datos", AGENDA)

    def test_direction_is_canonical_before_render_and_save(self):
        self.assertIn("function agendaDirection", AGENDA)
        self.assertIn("direction: agendaDirection(form.direction)", AGENDA)
        self.assertIn('value={agendaDirection(form.direction)}', AGENDA)
        self.assertIn('<option value="Compra">Compra</option>', AGENDA)
        self.assertIn('<option value="Venta">Venta</option>', AGENDA)

    def test_required_workflows_and_outcomes_are_present(self):
        for text in (
            "Vencidos",
            "Hoy",
            "Próximos",
            "Registrar contacto",
            "Editar compromiso",
            "Eliminar compromiso",
            "Solo esta ocurrencia",
            "Toda la serie",
            "Abrir Cotizador",
            "Guardar y abrir Outlook/Teams",
            "Agregar número",
            "Contactos del cliente",
            "Personas del banco",
        ):
            self.assertIn(text, AGENDA)
        for outcome in (
            "contacted",
            "no_answer",
            "rescheduled",
            "promise_confirmed",
            "will_not_operate",
        ):
            self.assertIn(outcome, AGENDA)

    def test_demo_content_is_explicit_and_cannot_fake_persistence(self):
        self.assertIn('dataStore.mode === "demo"', AGENDA)
        self.assertIn('isDemo: true', AGENDA)
        self.assertIn('" · demo"', AGENDA)
        self.assertIn("El registro demo es solo visual", AGENDA)

    def test_component_is_exported_for_router_and_integration_tests(self):
        self.assertIn("Object.assign(window, {", AGENDA)
        self.assertIn("AgendaView,", AGENDA)
        self.assertIn("AgendaComposer,", AGENDA)

    def test_detail_cards_follow_the_app_visual_identity(self):
        self.assertIn("Pricing de reactivación", AGENDA)
        self.assertIn("agenda-reactivation-note", AGENDA)
        self.assertIn("border-radius:var(--r-lg)", AGENDA)
        self.assertIn("box-shadow:var(--sh-1)", AGENDA)
        self.assertIn("background:var(--surface)", AGENDA)


@unittest.skipUnless(shutil.which("node"), "Node is required for Agenda JSX regressions")
class AgendaRuntimeContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = r"""
const fs = require('fs'), vm = require('vm');
const Babel = require('./web/vendor/babel.min.js');
let source = fs.readFileSync('web/agenda.jsx', 'utf8');
source += '\nwindow.__agendaTest={AgendaView,AgendaComposer,AgendaStatStrip,agendaDemoItems,agendaExtractHistorical,agendaFinite,agendaLimaNowInput,agendaLimaDateTimeParts,agendaOfferSignature};';
const React = {
  Fragment: 'fragment',
  createElement(tag, props, ...children) {
    const next = {...(props || {}), children: children.length <= 1 ? children[0] : children};
    if (typeof tag === 'function') return {component: tag.name, props: next};
    return {tag, props: next};
  },
  useState(initial) { return [typeof initial === 'function' ? initial() : initial, () => {}]; },
  useEffect() {},
  useMemo(fn) { return fn(); },
  useRef(value) { return {current: value}; },
};
function Icon(props) { return {component:'Icon',props}; }
const windowObj = {
  KYO: {
    user: {id:'trader-1',name:'Juan Pérez'},
    dataStore: {mode:'uploaded'},
    clients: [{
      cu:'CU-1', name:'Cliente Uno',
      stats:{avgTicketUSD:250000,medianAccepted:10.5},
      activity:{
        spreadMin3m:{bps:8.1}, spreadAvg3m:{bps:10.2}, spreadMax3m:{bps:12.4}
      }
    }],
    agendaOwner() { return {id:'trader-1',name:'Juan Pérez'}; },
  },
  addEventListener() {}, removeEventListener() {}, dispatchEvent() {},
};
const ctx = {
  React, Icon, window:windowObj,
  Intl, Date, Number, String, Math, Set, URL, AbortController,
  console,
};
vm.createContext(ctx);
vm.runInContext(Babel.transform(source,{presets:['react']}).code,ctx);
const api = windowObj.__agendaTest;
function walk(node, visit) {
  if (node == null || typeof node === 'boolean') return;
  if (Array.isArray(node)) return node.forEach(value => walk(value, visit));
  if (typeof node !== 'object') return;
  visit(node); walk(node.props && node.props.children, visit);
}
function textOf(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  return textOf(node.props && node.props.children);
}
const view = api.AgendaView({navigate(){},viewParams:{action:'create',cu:'CU-1',date:'2026-08-10'}});
const components = [], labels = [];
walk(view,node => { if(node.component) components.push(node.component); if(node.tag==='button') labels.push(textOf(node).trim()); });
const stat = api.AgendaStatStrip({
  item:{cu:'CU-1',operationProbability:.85,volumeUSD:10000000,product:'Spot'},
  pricing:{conservative:8.2,recommended:8.8,aggressive:9.7,recommendedProbability:.78,benchmarkSource:'perfil'},
  client:windowObj.KYO.clients[0],
});
const composer = api.AgendaComposer({item:null,viewParams:{cu:'CU-1',date:'2026-08-10'},contacts:[],owner:{id:'trader-1',name:'Juan Pérez'},pricing:null,onClose(){},onSaved(){},onManageContacts(){}});
console.log(JSON.stringify({components,labels,statText:textOf(stat),composerText:textOf(composer),nullNumbers:[api.agendaFinite(null),api.agendaFinite('')],limaNow:api.agendaLimaNowInput(),utcToLima:api.agendaLimaDateTimeParts('2026-08-10T14:00:00+00:00')}));
"""
        output = subprocess.run(
            ["node", "-e", script],
            cwd=ROOT,
            check=True,
            text=True,
            capture_output=True,
        ).stdout
        cls.result = json.loads(output)

    def test_agenda_view_renders_queue_and_create_composer(self):
        self.assertIn("AgendaListPanel", self.result["components"])
        self.assertIn("AgendaComposer", self.result["components"])
        self.assertIn("Agendar compromiso", self.result["labels"])

    def test_stat_strip_distinguishes_operation_and_acceptance(self):
        text = self.result["statText"]
        self.assertIn("Probabilidad de operación", text)
        self.assertIn("Probabilidad de aceptación", text)
        # Los spreads cotizables van en bps enteros: la mesa no cotiza medios
        # puntos y mostrar 8.2 sugiere una precisión que el spread no tiene.
        self.assertIn("8 / 9 / 10", text)
        # El histórico es un promedio medido, no un spread cotizable: conserva
        # el decimal.
        self.assertIn("10.2 bps", text)
        self.assertEqual([None, None], self.result["nullNumbers"])

    def test_composer_explains_ics_and_optional_participants(self):
        text = self.result["composerText"]
        self.assertIn("Participantes", text)
        self.assertIn("Opcionales; no bloquean el guardado", text)
        self.assertIn("archivo .ics", text)
        self.assertIn("Guardar y abrir Outlook/Teams", text)
        self.assertRegex(self.result["limaNow"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
        self.assertIn("occurredAt: agendaLimaNowInput()", AGENDA)
        self.assertEqual({"date": "2026-08-10", "time": "09:00"}, self.result["utcToLima"])

    def test_late_item_and_contact_responses_cannot_replace_latest_selection(self):
        script = r"""
const fs=require('fs'),vm=require('vm'),Babel=require('./web/vendor/babel.min.js');
let hooks=[],cursor=0,effects=[],dirty=false,tree;
const same=(a,b)=>a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i]));
function useState(init){const i=cursor++;if(!hooks[i])hooks[i]={value:typeof init==='function'?init():init};return[hooks[i].value,v=>{const n=typeof v==='function'?v(hooks[i].value):v;if(!Object.is(n,hooks[i].value)){hooks[i].value=n;dirty=true}}]}
function useRef(init){const i=cursor++;if(!hooks[i])hooks[i]={value:{current:init}};return hooks[i].value}
function useMemo(fn,deps){const i=cursor++;if(!hooks[i]||!same(hooks[i].deps,deps))hooks[i]={deps,value:fn()};return hooks[i].value}
function useEffect(fn,deps){const i=cursor++,old=hooks[i];if(!old||!same(old.deps,deps)){effects.push({i,fn,old});hooks[i]={deps,cleanup:old&&old.cleanup}}}
const React={Fragment:'fragment',createElement(type,props,...children){return{tag:typeof type==='string'?type:null,component:typeof type==='function'?(type.name||'anonymous'):null,props:{...(props||{}),children:children.length<=1?children[0]:children}}},useState,useRef,useMemo,useEffect};
const pendingItems={},pendingContacts={};
const deferred=map=>key=>new Promise(resolve=>{map[key]={resolve}});
const clients=[{cu:'CU-A',name:'Alpha',stats:{}},{cu:'CU-B',name:'Beta',stats:{}}];
const KYO={user:{id:'owner',name:'Trader'},dataStore:{mode:'uploaded'},clients,agendaOwner:()=>({id:'owner',name:'Trader'}),loadAgendaItems:async()=>({items:[{id:'A',cu:'CU-A',clientName:'Alpha',scheduledDate:'2026-08-10',status:'pending'},{id:'B',cu:'CU-B',clientName:'Beta',scheduledDate:'2026-08-11',status:'pending'}]}),loadAgendaCounts:async()=>({counts:{pending:2}}),loadAgendaItem:(id)=>deferred(pendingItems)(id),loadAgendaContacts:({cu})=>deferred(pendingContacts)(cu)};
const win={KYO,addEventListener(){},removeEventListener(){}};
const ctx={React,window:win,Icon(){},Intl,Date,Number,String,Math,Set,URL,AbortController,console,document:{},CustomEvent:function(){}};
vm.createContext(ctx);vm.runInContext(Babel.transform(fs.readFileSync('web/agenda.jsx','utf8'),{presets:['react']}).code,ctx);
function render(){let loops=0;do{dirty=false;cursor=0;effects=[];tree=ctx.AgendaView({navigate(){},viewParams:{item:'A',date:'2026-08-10'}});const run=[...effects];for(const e of run){if(e.old&&e.old.cleanup)e.old.cleanup();hooks[e.i].cleanup=e.fn()}if(++loops>20)throw new Error('loop')}while(dirty)}
function walk(n,visit){if(n==null||typeof n!=='object')return;if(Array.isArray(n))return n.forEach(x=>walk(x,visit));visit(n);walk(n.props&&n.props.children,visit)}
function find(name){let out;walk(tree,n=>{if(!out&&n.component===name)out=n});return out}
const tick=()=>new Promise(r=>setTimeout(r,0));
async function flush(){for(let i=0;i<8;i++){await tick();if(dirty)render();}}
(async()=>{
 render();await flush();
 pendingItems.A.resolve({item:{id:'A',cu:'CU-A',clientName:'Alpha',scheduledDate:'2026-08-10',status:'pending'}});await flush();
 find('AgendaListPanel').props.onSelect({id:'B'});render();await flush();
 pendingItems.B.resolve({item:{id:'B',cu:'CU-B',clientName:'Beta',scheduledDate:'2026-08-11',status:'pending'}});await flush();
 pendingContacts['CU-B'].resolve({contacts:[{id:'CB',scope:'client',cu:'CU-B',name:'Contacto B'}]});await flush();
 pendingContacts['CU-A'].resolve({contacts:[{id:'CA',scope:'client',cu:'CU-A',name:'Contacto A'}]});await flush();
 const detail=find('AgendaDetail');
 console.log(JSON.stringify({id:detail.props.item.id,contacts:detail.props.contacts.map(x=>x.id)}));
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=ROOT, check=True,
            text=True, capture_output=True,
        )
        self.assertEqual({"id": "B", "contacts": ["CB"]}, json.loads(result.stdout))

    def test_editing_offer_recalculates_pricing_before_snapshot_save(self):
        script = r"""
const fs=require('fs'),vm=require('vm'),Babel=require('./web/vendor/babel.min.js');
let hooks=[],cursor=0,effects=[],dirty=false,tree,pricingRequest,savedPayload;
const same=(a,b)=>a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i]));
function useState(init){const i=cursor++;if(!hooks[i])hooks[i]={value:typeof init==='function'?init():init};return[hooks[i].value,v=>{const n=typeof v==='function'?v(hooks[i].value):v;if(!Object.is(n,hooks[i].value)){hooks[i].value=n;dirty=true}}]}
function useRef(init){const i=cursor++;if(!hooks[i])hooks[i]={value:{current:init}};return hooks[i].value}
function useEffect(fn,deps){const i=cursor++,old=hooks[i];if(!old||!same(old.deps,deps)){effects.push({i,fn,old});hooks[i]={deps,cleanup:old&&old.cleanup}}}
const React={Fragment:'fragment',createElement(type,props,...children){return{tag:typeof type==='string'?type:null,component:typeof type==='function'?(type.name||'anonymous'):null,props:{...(props||{}),children:children.length<=1?children[0]:children}}},useState,useEffect,useRef,useMemo:fn=>fn()};
const client={cu:'CU-1',name:'Cliente Uno',activity:{spreadAvg3m:{bps:10}},stats:{medianAccepted:10}};
const KYO={user:{name:'Trader'},clients:[client],simulatePricingBatch:items=>new Promise(resolve=>{pricingRequest={items,resolve}}),updateAgendaItem:async(id,payload)=>{savedPayload=payload;return{item:{id,...payload}}}};
const ctx={React,window:{KYO,addEventListener(){},removeEventListener(){}},Icon(){},Intl,Date,Number,String,Math,Set,URL,AbortController,console,document:{},CustomEvent:function(){}};
vm.createContext(ctx);vm.runInContext(Babel.transform(fs.readFileSync('web/agenda.jsx','utf8'),{presets:['react']}).code,ctx);
const props={item:{id:'I1',cu:'CU-1',clientName:'Cliente Uno',type:'follow_up',dueDate:'2026-08-10',product:'Spot',direction:'Compra',currency:'USD/PEN',volumeUSD:250000,proposedSpread:10,status:'pending'},viewParams:{},contacts:[],owner:{id:'owner',name:'Trader'},pricing:{conservative:9,recommended:10,aggressive:11,recommendedProbability:.8},onClose(){},async onSaved(){},onManageContacts(){},onClientChange(){}};
function render(){let loops=0;do{dirty=false;cursor=0;effects=[];tree=ctx.AgendaComposer(props);const run=[...effects];for(const e of run){if(e.old&&e.old.cleanup)e.old.cleanup();hooks[e.i].cleanup=e.fn()}if(++loops>20)throw new Error('loop')}while(dirty)}
function walk(n,visit){if(n==null||typeof n!=='object')return;if(Array.isArray(n))return n.forEach(x=>walk(x,visit));visit(n);walk(n.props&&n.props.children,visit)}
const tick=()=>new Promise(r=>setTimeout(r,0));
async function flush(){for(let i=0;i<8;i++){await tick();if(dirty)render();}}
(async()=>{
 render();
 let spreadInput;walk(tree,n=>{if(n.tag==='input'&&n.props.step==='0.1')spreadInput=n});
 spreadInput.props.onChange({target:{value:'12'}});render();await flush();
 pricingRequest.resolve([{id:'agenda-composer',cu:'CU-1',conservative:11,recommended:12.5,aggressive:14,recommendedProbability:.76,confidence:.8,benchmark:10,benchmarkSource:'cliente',acceptanceSource:'ml'}]);await flush();
 let form;walk(tree,n=>{if(n.tag==='form')form=n});
 await form.props.onSubmit({preventDefault(){}});await flush();
 console.log(JSON.stringify({requestSpread:pricingRequest.items[0].proposedSpread,savedSpread:savedPayload.intelligenceSnapshot.pricing.recommended,proposed:savedPayload.intelligenceSnapshot.pricing.proposedSpread}));
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=ROOT, check=True,
            text=True, capture_output=True,
        )
        self.assertEqual(
            {"requestSpread": 12, "savedSpread": 12.5, "proposed": 12},
            json.loads(result.stdout),
        )


if __name__ == "__main__":
    unittest.main()
