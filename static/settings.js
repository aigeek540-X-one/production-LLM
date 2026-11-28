'use strict';
const M={data:null,busy:false,editing:''};
function settingsStatus(text){UI.setText($('settingsStatus'),text);}
function canDiscover(){const p=M.data?.profiles.find(x=>x.id===M.editing);return Boolean($('apiKeyInput').value||(p?.has_key&&p.provider===$('providerInput').value&&p.endpoint===$('endpointInput').value));}
function profileFormDirty(){$('testProfile').disabled=true;$('fetchModels').disabled=!canDiscover();settingsStatus('設定已變更，請先儲存再測試；可先取得模型清單。');}
function providerFields(endpoint){
  const p=M.data.providers[$('providerInput').value];
  $('thinkingRow').hidden=$('providerInput').value!=='alibaba';$('thinkingMode').value='default';
  $('endpointInput').replaceChildren();
  for(const value of p.endpoints)option($('endpointInput'),value,value);
  if(endpoint)$('endpointInput').value=endpoint;
  $('availableModels').replaceChildren();
  for(const model of p.suggestions||[])option($('availableModels'),model,model);
}
function editProfile(id=''){
  const p=M.data.profiles.find(x=>x.id===id);
  M.editing=id;
  $('modelSettingsForm').reset();
  $('profileId').value=id;
  $('providerInput').value=p?.provider||'anthropic';
  providerFields(p?.endpoint);$('thinkingMode').value=p?.thinking_mode||'default';
  $('profileLabel').value=p?.label||'';
  $('modelNameInput').value=p?.model||'';
  $('apiKeyInput').value='';$('apiKeyInput').type='password';UI.setText($('toggleKey'),'顯示');
  UI.attr($('apiKeyInput'),'placeholder',p?.has_key?'已儲存金鑰；留空保留，輸入新值可更換':'貼上 API Key');
  $('defaultProfile').checked=p?.is_default||!M.data.profiles.length;
  UI.setText($('profileKeyStatus'),p?.has_key?'金鑰已設定；不會回傳原始內容。':'尚未設定 API Key。');
  $('testProfile').disabled=!p?.enabled;$('fetchModels').disabled=!canDiscover();$('deleteProfile').disabled=!p;
  settingsStatus('');renderProfiles();
}
function renderProfiles(){
  $('profileList').replaceChildren();
  if(!M.data.profiles.length)$('profileList').append(node('p','尚無設定。新增一個模型後，即可開始語意查詢。','subtle'));
  for(const p of M.data.profiles){
    const b=node('button',undefined,'profile-item'+(p.id===M.editing?' selected':''));b.type='button';
    b.append(node('strong',p.label+(p.is_default?' · '+UI.t('預設'):'')),node('small',M.data.providers[p.provider].label),node('small',`${p.model} · ${UI.t(p.has_key?'已設定金鑰':'待填金鑰')}`));
    b.addEventListener('click',()=>{if(!M.busy)editProfile(p.id);});$('profileList').append(b);
  }
  UI.setText($('keyStorage'),`金鑰保存：${UI.t(M.data.key_storage)}。設定由此本機服務共用；不寫入瀏覽器 storage。`);UI.prune();
}
async function openModelSettings(){
  if(S.chatBusy){toast('請等待目前模型請求完成，再修改設定。');return;}
  try{
    M.data=await api('/api/settings/models');
    $('providerInput').replaceChildren();
    for(const [id,p]of Object.entries(M.data.providers))option($('providerInput'),id,p.label,true);
    editProfile(M.data.default_id||'');
    if(!$('settingsDialog').open)$('settingsDialog').showModal();
  }catch(e){toast(e.message);}
}
function setSettingsBusy(value){
  M.busy=value;
  $('modelSettingsForm').querySelectorAll('input,select,button').forEach(e=>e.disabled=value);
  $('newProfile').disabled=value;$('closeSettings').disabled=value;
  if(!value){const p=M.data.profiles.find(x=>x.id===M.editing);$('testProfile').disabled=!p?.enabled;$('fetchModels').disabled=!canDiscover();$('deleteProfile').disabled=!p;}
}
async function savedModelsChanged(){
  applyModelList(await api('/api/models'));
  S.epoch++;
  await api('/api/chat/reset',{});
  $('messages').replaceChildren();message('assistant','模型設定已套用，請重新提問；每次外送前會顯示客戶遮罩預覽。');
  UI.setText($('memoryInfo'),'僅保留最近 4 組完成的問答');
}
$('openSettings').addEventListener('click',openModelSettings);
$('chatSettings').addEventListener('click',openModelSettings);
$('closeSettings').addEventListener('click',()=>{if(!M.busy){$('apiKeyInput').value='';$('settingsDialog').close();}});
$('settingsDialog').addEventListener('cancel',e=>{if(M.busy)e.preventDefault();else $('apiKeyInput').value='';});
$('newProfile').addEventListener('click',()=>editProfile());
$('providerInput').addEventListener('change',()=>{providerFields();$('modelNameInput').value='';$('apiKeyInput').value='';UI.setText($('profileKeyStatus'),'供應商已變更，請重新輸入此供應商金鑰。');profileFormDirty();});
$('endpointInput').addEventListener('change',()=>{$('apiKeyInput').value='';UI.setText($('profileKeyStatus'),'地區已變更，請重新輸入對應地區的金鑰。');profileFormDirty();});
$('toggleKey').addEventListener('click',()=>{const show=$('apiKeyInput').type==='password';$('apiKeyInput').type=show?'text':'password';UI.setText($('toggleKey'),show?'隱藏':'顯示');});
for(const id of ['profileLabel','modelNameInput','apiKeyInput','defaultProfile','clearProfileKey','thinkingMode'])$(id).addEventListener('input',profileFormDirty);
$('modelSettingsForm').addEventListener('submit',async e=>{
  e.preventDefault();if(M.busy)return;
  const data={provider:$('providerInput').value,label:$('profileLabel').value,model:$('modelNameInput').value,
    endpoint:$('endpointInput').value,api_key:$('apiKeyInput').value,is_default:$('defaultProfile').checked,clear_key:$('clearProfileKey').checked,thinking_mode:$('thinkingMode').value};
  if($('profileId').value)data.id=$('profileId').value;
  setSettingsBusy(true);settingsStatus('正在安全保存設定…');
  try{
    const before=new Set(M.data.profiles.map(p=>p.id));
    M.data=await api('/api/settings/models/save',data);
    const id=data.id||M.data.profiles.find(p=>!before.has(p.id))?.id;
    $('apiKeyInput').value='';data.api_key='';
    await savedModelsChanged();editProfile(id);settingsStatus('設定已儲存並立即生效。可按「測試連線」檢查。');
  }catch(error){settingsStatus(error.message);}
  finally{data.api_key='';$('apiKeyInput').value='';setSettingsBusy(false);}
});
async function settingsProbe(route){
  if(M.busy||(!M.editing&&route==='test'))return;
  const data=route==='list'?{provider:$('providerInput').value,endpoint:$('endpointInput').value,api_key:$('apiKeyInput').value,...(M.editing?{profile_id:M.editing}:{})}:{id:M.editing};
  setSettingsBusy(true);settingsStatus(route==='test'?'正在測試連線與工具呼叫…':'正在讀取供應商模型清單…');
  try{
    const d=await api(`/api/settings/models/${route}`,data);
    if(route==='list'){
      $('availableModels').replaceChildren();for(const id of d.models)option($('availableModels'),id,id);
      settingsStatus(d.models.length?`已讀取 ${d.models.length} 個模型 ID，點選模型欄位可選擇；仍需確認模型支援工具呼叫。${d.has_more||d.truncated?'清單可能有其他頁，亦可手動輸入。':''}`:'未取得模型清單，請手動輸入帳號可用 ID。');
    }else settingsStatus(d.message);
  }catch(e){settingsStatus(e.message);}finally{if('api_key' in data)data.api_key='';setSettingsBusy(false);}
}
$('testProfile').addEventListener('click',()=>settingsProbe('test'));
$('fetchModels').addEventListener('click',()=>settingsProbe('list'));
$('deleteProfile').addEventListener('click',async()=>{
  if(M.busy||!M.editing)return;
  const p=M.data.profiles.find(x=>x.id===M.editing);
  if(!window.confirm(UI.t(`移除「${p.label}」及其已儲存金鑰？`)))return;
  setSettingsBusy(true);
  try{M.data=await api('/api/settings/models/delete',{id:M.editing});await savedModelsChanged();editProfile(M.data.default_id||'');settingsStatus('設定已移除。');}
  catch(e){settingsStatus(e.message);}finally{setSettingsBusy(false);}
});
