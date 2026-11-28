'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../static/i18n.js'),'utf8');
function runtime(saved=null,blocked=false){
  const storage=new Map(saved?[['production_ui_language',saved]]:[]);
  const context={window:{},Node:{TEXT_NODE:3},CustomEvent:class{},
    document:{documentElement:{},addEventListener(){},dispatchEvent(){},querySelectorAll(){return [];}},
    localStorage:{getItem(k){if(blocked)throw Error('Unavailable');return storage.get(k)||null;},setItem(k,v){if(blocked)throw Error('Unavailable');storage.set(k,v);}}};
  vm.runInNewContext(source,context);
  return {ui:context.window.UI,storage,document:context.document};
}
test('all three languages translate fixed UI copy and preserve unknown source names',()=>{
  const {ui}=runtime();assert.equal(ui.t('全部客戶'),'全部客戶');
  ui.change('zh-Hans');assert.equal(ui.t('全部客戶'),'全部客户');
  ui.change('en');assert.equal(ui.t('全部客戶'),'All customers');
  assert.equal(ui.t('DEMO-客戶-A / 規格-S1'),'DEMO-客戶-A / 規格-S1');
});
test('dynamic templates keep dates, amounts and captured source text exact',()=>{
  const {ui}=runtime('en');
  assert.equal(ui.t('來源涵蓋 7 / 31 天'),'Source coverage: 7 / 31 days');
  assert.equal(ui.t('最新週 · 2026-W35'),'Latest week · 2026-W35');
  assert.equal(ui.t('外送預覽 · DEMO-$&-客戶'),'Outbound preview · DEMO-$&-客戶');
  assert.equal(ui.t('期間共 31 天，來源僅涵蓋 26 天；缺日期不視為零產量。'),'The range has 31 days; the source covers 26. Missing dates are not zero output.');
});
test('language preference is allowlisted and storage holds no query or secret data',()=>{
  const {ui,storage,document}=runtime('en');
  assert.equal(ui.language,'en');ui.change('zh-Hans');
  assert.equal(document.documentElement.lang,'zh-Hans');
  assert.deepEqual([...storage.entries()],[['production_ui_language','zh-Hans']]);
  ui.change('invalid');assert.equal(ui.language,'zh-Hans');
  assert.equal(runtime('invalid').ui.language,'zh-Hant');
});
test('blocked browser storage does not prevent language switching',()=>{
  const {ui}=runtime(null,true);ui.change('en');assert.equal(ui.t('儲存設定'),'Save settings');
});
test('bindings switch language without changing input values or replacing newer content',()=>{
  const {ui}=runtime();
  const el={isConnected:true,value:'synthetic-key-not-real'};
  Object.defineProperty(el,'textContent',{get(){return this.firstChild?.nodeValue||'';},set(value){this.firstChild={nodeType:3,nodeValue:value,parentNode:this};}});
  ui.setText(el,'正在讀取來源…');ui.change('en');
  assert.equal(el.textContent,'Reading source…');assert.equal(el.value,'synthetic-key-not-real');
  ui.change('zh-Hans');assert.equal(el.textContent,'正在读取数据源…');
  el.textContent='new raw data';ui.change('zh-Hant');assert.equal(el.textContent,'new raw data');
});
