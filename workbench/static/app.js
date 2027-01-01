"use strict";
const $=id=>document.getElementById(id);
const prefix=location.pathname.startsWith("/w/")?location.pathname.replace(/\/$/,""):"";
const statusText={draft:"草稿",in_progress:"研究中",review:"待复核",done:"已完成"};
const dispositionText={pending:"待核查",monitor:"纳入监控",request_evidence:"补充证据",reject:"不采用"};
let epoch="",current=null,dirty=false,seq=0,timer=null,saving=null,deleted=false,library=[],linked=new Set(),agentBusy=false,modelAvailable=false;
const fields=["title","question","scope","status","notes"];
function message(value){$("notice").textContent=value||""}
function el(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n}
function button(txt,fn,cls){const b=el("button",txt,cls);b.type="button";b.addEventListener("click",async()=>{try{await fn()}catch(e){message(e.message)}});return b}
async function api(path,method="GET",data){
  const headers={};
  if(method!=="GET"){headers["Content-Type"]="application/json";headers["X-Workbench-Client"]="local-ui";headers["X-Workspace-Epoch"]=epoch}
  let r;try{r=await fetch(prefix+"/api"+path,{method,headers,body:method==="GET"?undefined:JSON.stringify(data??{})})}
  catch(e){throw Error("无法连接本地服务；未确认保存，请保留页面并重试。")}
  const val=await r.json();if(!r.ok){const err=Error(typeof val.detail==="string"?val.detail:"操作失败");err.status=r.status;throw err}return val
}
async function loadInfo(){const i=await api("/info");epoch=i.epoch;$("connection").textContent="本地数据库已连接 · "+i.source_count+" 条证据";$("dbPath").textContent=i.path;$("backupPath").textContent=i.backup_path||"";$("backupWarning").textContent=i.backup_warning||"";modelAvailable=!!i.model_planner_configured;$("modelOption").disabled=!modelAvailable;$("modelStatus").textContent=modelAvailable?"模型规划器已配置；仅在逐次授权后调用。":"未配置模型端点：可以正常使用本地规划；不调用外部API。";if(!modelAvailable)$("agentMode").value="local";agentModeChange()}
function values(){return Object.fromEntries(fields.map(k=>[k,$(k).value]))}
function showSave(t){$("saveState").textContent=t}
function markDirty(){if(!current||current.deleted)return;dirty=true;seq++;showSave("有未保存修改");clearTimeout(timer);timer=setTimeout(()=>saveTask().catch(e=>message(e.message)),1100)}
async function saveTask(){
  clearTimeout(timer);
  if(saving){const ok=await saving;if(!ok)return false;if(dirty)return saveTask();return true}
  if(!dirty||!current||current.deleted)return true;
  if(!$("title").value.trim()||!$("question").value.trim()){showSave("请填写标题和问题");return false}
  const localSeq=seq,id=current.id,body={...values(),revision:current.revision};showSave("保存中…");
  const operation=(async()=>{
    try{
      const r=await api("/tasks/"+id,"PUT",body);
      if(!current||current.id!==id)return true;
      current=r;if(localSeq===seq){dirty=false;showSave("已保存 · v"+r.version)}else{showSave("有未保存修改")}
      $("taskMeta").textContent="版本 "+r.version+" · "+r.updated;
      // A failed task-list refresh must not turn a successful database write into a save failure.
      if(!dirty){try{await loadTasks()}catch(err){message("笔记已保存，但列表刷新失败："+err.message)}}
      return true;
    }catch(e){dirty=true;showSave(e.status===409?"版本冲突：未保存":"保存失败：未保存");message(e.message+"。请保留本页内容，不要关闭。");return false}
  })();
  saving=operation;
  try{const ok=await operation;if(ok&&dirty)timer=setTimeout(()=>saveTask().catch(e=>message(e.message)),500);return ok&&!dirty}
  finally{if(saving===operation)saving=null}
}
async function flush(){if(!dirty&&!saving)return true;const ok=await saveTask();if(!ok||dirty){message("有未保存的修改。请先保存，或手动复制笔记并刷新处理冲突。");return false}return true}
function renderTask(t){
  const changed=current?.id!==t?.id;current=t;dirty=false;seq++;$("agentPanel").hidden=!t||!!t.deleted;if(changed){$("agentResult").replaceChildren();$("agentHistory").replaceChildren();$("agentQuestion").value=t?.question||"";$("agentKeywords").value="";$("agentStart").value="";$("agentEnd").value="";$("agentConsent").checked=false;}if(t&&!t.deleted)loadAgentHistory().catch(e=>message(e.message));$("blank").hidden=!!t;$("editor").hidden=!t;$("evidencePanel").hidden=!t;
  if(!t)return;
  for(const k of fields){$(k).value=t[k];$(k).disabled=!!t.deleted}
  $("save").disabled=!!t.deleted;$("history").disabled=!!t.deleted;$("showLibrary").disabled=!!t.deleted;
  $("recycle").textContent=t.deleted?"恢复任务":"移入回收站";
  $("csv").href=prefix+"/api/tasks/"+t.id+"/export.csv";$("xlsx").href=prefix+"/api/tasks/"+t.id+"/export.xlsx";$("md").href=prefix+"/api/tasks/"+t.id+"/export.md";
  showSave(t.deleted?"已移入回收站":"已保存 · v"+t.version);$("taskMeta").textContent="版本 "+t.version+" · "+t.updated;
}
async function loadTasks(){const list=await api("/tasks?deleted="+deleted);$("tasks").replaceChildren();if(!list.length)$("tasks").append(el("p",deleted?"回收站为空":"暂无任务","small"));
  for(const t of list){const b=button(t.title,async()=>{if(!await flush())return;renderTask(await api("/tasks/"+t.id));await loadLinks();await loadTasks()}, "task"+(current?.id===t.id?" active":""));b.append(el("small",(statusText[t.status]||t.status)+" · v"+t.version));$("tasks").append(b)}
}
async function selectView(v){if(!await flush())return;for(const id of ["research","library","backups","monitor","settings","feedback"])$(id).hidden=id!==v;document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("active",b.dataset.view===v));message("");
  if(v==="library"){library=await api("/sources");renderLibrary();await loadInstallations()}else if(v==="backups"){await loadInfo();await loadBackups()}else if(v==="monitor")await loadMonitors();else if(v==="settings")await loadProfile();else if(v==="feedback")await loadFeedback();else await loadTasks();
}
function showNew(){if(deleted){deleted=false;$("live").classList.add("active");$("trash").classList.remove("active")} $("newTaskForm").reset();$("taskDialog").showModal()}
function safeLink(s){try{const u=new URL(s);if(u.protocol!=="https:")return null;return u.href}catch{return null}}
function sourceCard(r){const box=el("article",undefined,"source");box.append(el("h3",r.title),el("span",r.origin+" · "+r.stage,"badge"),el("p",r.company+" · "+r.product_scope+" · "+r.published,"small"),el("p",r.fact||r.evidence),el("p","与本公司关系："+(r.relationship||"待核实"),"small"),el("p","原文："+(r.verified_quote||r.evidence),"small"),el("p","限制："+r.boundary,"small"));const link=safeLink(r.url);if(link){const a=el("a","原始来源");a.href=link;a.target="_blank";a.rel="noopener noreferrer";box.append(a)}box.append(button("核实并更新阶段",()=>showStage(r)),button("编辑与本公司关系",()=>showRelation(r)));return box}
async function loadLinks(){if(!current)return;const id=current.id,rows=await api("/tasks/"+id+"/sources");if(current?.id!==id)return;linked=new Set(rows.map(r=>r.id));$("links").replaceChildren();if(!rows.length)$("links").append(el("p","尚无关联证据。点击选择证据。","small"));for(const r of rows){const b=sourceCard(r);const label=el("label","处理状态");const sel=el("select");for(const [k,v] of Object.entries(dispositionText)){const o=el("option",v);o.value=k;sel.append(o)}sel.value=r.disposition;sel.disabled=!!current.deleted;label.append(sel);b.append(label);const n=el("textarea");n.rows=2;n.placeholder="复核理由 / 下一步待验证";n.value=r.note;n.disabled=!!current.deleted;const reviewer=el("input");reviewer.placeholder="评审者匿名名称（非身份认证）";reviewer.value=r.reviewer;reviewer.disabled=!!current.deleted;b.append(n,reviewer);const save=button("保存审核记录",async()=>{if(!await flush())return;await api("/tasks/"+id+"/source","PUT",{source_id:r.id,revision:r.revision,disposition:sel.value,note:n.value,reviewer:reviewer.value});await loadLinks();message("审核记录已保存（不自动作为商业模型输入）")});save.disabled=!!current.deleted;b.append(save);$("links").append(b)}}
function renderLibrary(){const q=$("sourceSearch").value.toLowerCase();$("librarySummary").textContent=library.length+" 条独立记录，来源可能重复；阶段按证据原文或人工核实登记。";$("libraryTask").textContent=current&&!current.deleted?"添加到任务："+current.title:"请在任务页面选定一个进行中的任务后关联证据。";$("sourceList").replaceChildren();for(const r of library.filter(r=>JSON.stringify(r).toLowerCase().includes(q))){const b=sourceCard(r);const btn=button(linked.has(r.id)?"已关联":"添加到当前任务",async()=>{if(!current||current.deleted)return;await api("/tasks/"+current.id+"/sources","POST",{source_id:r.id});await loadLinks();renderLibrary()});btn.disabled=!current||!!current.deleted||linked.has(r.id);b.append(btn);$("sourceList").append(b)}}
async function loadBackups(){const data=await api("/backups");$("backupSummary").textContent=data.length?"最近成功备份："+data[0].created+" · "+data.length+" 个快照（本机时刻可能与UTC不同）":"尚无快照";$("backupList").replaceChildren();for(const x of data){const b=el("div",undefined,"row-card");b.append(el("h3",x.reason+" · "+x.created),el("p",x.id+" · "+Math.ceil(x.bytes/1024)+" KiB","small"),button("恢复此快照",async()=>{if(!await flush())return;if(prompt("将替换整个当前工作区；先创建恢复前快照。输入 RESTORE 确认：")!=="RESTORE")return;const r=await api("/backups/"+x.id+"/restore","POST",{confirm:"RESTORE"});epoch=r.epoch;renderTask(null);linked.clear();await loadInfo();await loadTasks();await loadBackups();message("恢复完成；恢复前快照："+r.safety_backup)}));const dl=el("a","下载已校验备份包","button");dl.href=prefix+"/api/backups/"+x.id+"/download";b.append(dl);$("backupList").append(b)}}
async function history(){if(!await flush()||!current)return;const versions=await api("/tasks/"+current.id+"/history");$("versionList").replaceChildren();for(const v of versions){const b=el("div",undefined,"row-card");b.append(el("h3","v"+v.version+" · "+v.operation),el("p",v.created,"small"),el("p",v.snapshot.title),el("p",v.snapshot.notes.slice(0,180)||"（无笔记）","small"),button("恢复内容为新版本",async()=>{if(!confirm("此操作将创建新版本，保留当前内容历史。"))return;renderTask(await api("/tasks/"+current.id+"/history/"+v.version+"/restore","POST",{revision:current.revision}));$("historyDialog").close();await loadTasks();await loadLinks()}));$("versionList").append(b)}$("historyDialog").showModal()}
const agentStatuses={planned:"计划待执行",running:"运行中／可能曾中断",completed:"已完成",failed:"失败，可重试"};
const toolNames={stage:"按阶段检索",clarify:"需要澄清检索范围",knowledge:"检索本地知识片段",search:"检索本地证据",linked:"读取已关联证据",all:"读取本地全库",count:"统计证据口径",timeline:"整理同产品时间线",report:"生成带来源研究草稿"};
function agentModeChange(){const remote=$("agentMode").value==="model";$("consentLabel").hidden=!remote; $("agentConsent").checked=false;}
async function loadAgentHistory(){
  if(!current||current.deleted)return;
  const id=current.id,rows=await api("/tasks/"+id+"/agent-runs");
  if(current?.id!==id)return;
  $("agentHistory").replaceChildren();
  if(!rows.length)$("agentHistory").append(el("p","还未执行研究任务。","small"));
  for(const r of rows){
    const box=el("div",undefined,"agent-history"),name=el("span",r.question+" · "+(agentStatuses[r.status]||r.status)+(r.saved_version?" · 已保存v"+r.saved_version:""));
    box.append(name,button("查看",async()=>{const run=await api("/agent-runs/"+r.id);if(current?.id===id)renderAgentRun(run)}));$("agentHistory").append(box)
  }
}
function renderAgentRun(r){
  const host=$("agentResult");host.replaceChildren();host.append(el("h3",agentStatuses[r.status]||r.status),el("p","规划： "+(r.model||r.mode)+" · "+r.created,"small"));
  if(r.error)host.append(el("p","执行失败："+r.error+"。已完成的工具步骤仍保存在数据库中。","warn"));
  for(const [i,p] of r.plan.entries()){
    const observation=r.steps.find(x=>x.step===i+1),line=el("div",undefined,"agent-step");
    line.append(el("strong",(i+1)+". "+(toolNames[p.tool]||p.tool)+" · "+(observation?"已完成":"待执行")));
    if(observation){
      const result=observation.result;
      if(["search","knowledge","all","linked","stage","clarify"].includes(p.tool))line.append(el("p","匹配 "+result.matched+" 条，纳入 "+result.included+" 条；关键词："+(result.filters.keywords.join(", ")||"无"),"small"));
      if(p.tool==="count")line.append(el("p",result.records_in_snapshot+" 条记录，"+result.unique_urls+" 个来源地址","small"));
      if(p.tool==="timeline")line.append(el("p",result.groups.length+" 个公司/产品/范围组合","small"));
    }
    host.append(line)
  }
  if(r.status==="completed"){
    const pre=el("pre",r.report,"agent-report");host.append(pre);
    const actions=el("div",undefined,"actions"),download=el("a","导出草稿 Markdown","button");download.href=prefix+"/api/agent-runs/"+r.id+"/export.md";
    const save=button(r.saved_version?"已保存到任务 v"+r.saved_version:"人工确认，保存草稿到任务笔记",async()=>{
      if(!current||current.id!==r.task_id||!await flush()||!confirm("保存完整研究草稿到笔记？这不代表审核通过，原笔记保留且可恢复。"))return;
      renderTask(await api("/agent-runs/"+r.id+"/save","POST",{revision:current.revision,confirm:true}));await loadTasks();renderAgentRun(await api("/agent-runs/"+r.id));message("草稿已作为新版本写入任务笔记。")
    },"primary");save.disabled=!!r.saved_version;const word=el("a","导出 Word","button");word.href=prefix+"/api/agent-runs/"+r.id+"/export.docx";
    actions.append(save,download,word);host.append(actions);
    const answers=el("div",undefined,"agent-section");host.append(answers);
    const showAnswers=async()=>{const rows=await api("/agent-runs/"+r.id+"/answers");answers.replaceChildren();for(const a of rows){const b=el("div",undefined,"row-card");b.append(el("h3","模型综合草稿 · "+a.model),el("p","仅检查了来源ID与原文摘录；语义、商业判断仍需人工复核。","warn"));for(const c of a.result.claims)b.append(el("p",c.statement+" ["+c.source_id+"]"),el("p","摘录："+c.quote,"small"));for(const q of a.result.unknowns)b.append(el("p","待确认："+q,"small"));answers.append(b)}};
    showAnswers().catch(e=>message(e.message));
    if(modelAvailable){const compose=button("模型综合证据（另行授权）",async()=>{if(!confirm("将本任务问题和最多12条登记的公开证据短摘录、标题、边界发送至配置的模型。确认全部是公开非敏感信息，同意可能产生的费用？不发送任务笔记。"))return;compose.disabled=true;try{await api("/agent-runs/"+r.id+"/answers","POST",{consent:true});await showAnswers()}finally{compose.disabled=false}});if(r.steps[0]?.result?.included>12){host.append(el("p","模型综合仅使用前12条；其余记录仍在完整本地草稿中。需要完整多企业比较请以本地草稿为准。","warn"))}actions.append(compose)}
  }else{
    host.append(button("继续执行（复用已完成步骤）",async()=>{
      if(agentBusy||!current||current.id!==r.task_id)return;
      let consent=false;
      if(r.mode==="model"&&!r.plan.length){consent=confirm("重新规划需要发送此前保存的公开请求及关键词至已配置的模型端点并可能收费。确认没有敏感信息且同意？");if(!consent)return}
      await runOperation(r.task_id,()=>api("/agent-runs/"+r.id+"/resume","POST",{consent}))
    }))
  }
}
async function runOperation(taskId,fn){
  if(agentBusy)return;agentBusy=true;$("runAgent").disabled=true;$("agentState").textContent="执行中…";
  try{
    const r=await fn();if(current?.id===taskId){renderAgentRun(r);await loadAgentHistory();$("agentState").textContent=agentStatuses[r.status]||r.status}
  }catch(e){message(e.message);$("agentState").textContent="请求未确认完成；请检查执行历史";await loadAgentHistory().catch(()=>{})}
  finally{agentBusy=false;$("runAgent").disabled=false;$("agentConsent").checked=false}
}
bind("runAgent",async()=>{
  if(!current||current.deleted||agentBusy||!await flush())return;
  const question=$("agentQuestion").value.trim();if(!question){message("请填写研究问题。");return}
  const mode=$("agentMode").value,consent=$("agentConsent").checked;
  if(mode==="model"&&(!modelAvailable||!consent)){message("外部模型规划需要设置端点并逐次确认公开数据授权。");return}
  const payload={question,keywords:$("agentKeywords").value.split(/[,，、]/).map(x=>x.trim()).filter(Boolean),start:$("agentStart").value,end:$("agentEnd").value,mode,consent};
  const id=current.id;await runOperation(id,()=>api("/tasks/"+id+"/agent-runs","POST",payload))
});
$("agentMode").addEventListener("change",agentModeChange);
fields.forEach(k=>$(k).addEventListener(k==="status"?"change":"input",markDirty));
window.addEventListener("beforeunload",e=>{if(dirty||saving){e.preventDefault();e.returnValue=""}});
function bind(id,fn){$(id).addEventListener("click",async()=>{try{await fn()}catch(e){message(e.message)}})}
document.querySelectorAll("nav button").forEach(b=>b.addEventListener("click",()=>selectView(b.dataset.view).catch(e=>message(e.message))));
document.querySelectorAll(".closeDialog").forEach(b=>b.addEventListener("click",()=>b.closest("dialog").close()));
bind("create",async()=>{if(await flush())showNew()});bind("first",async()=>{if(await flush())showNew()});bind("save",saveTask);bind("history",history);
bind("live",async()=>{if(!await flush())return;deleted=false;renderTask(null);linked.clear();$("live").classList.add("active");$("trash").classList.remove("active");await loadTasks()});
bind("trash",async()=>{if(!await flush())return;deleted=true;renderTask(null);linked.clear();$("trash").classList.add("active");$("live").classList.remove("active");await loadTasks()});
bind("recycle",async()=>{if(!current||!await flush())return;if(!confirm(current.deleted?"恢复任务？":"将任务移入回收站（保留历史及证据）？"))return;await api("/tasks/"+current.id+"/recycle","POST",{deleted:!current.deleted,revision:current.revision});renderTask(null);linked.clear();await loadTasks()});
bind("showLibrary",()=>selectView("library"));
bind("newSource",()=>{$("newSourceForm").reset();$("sourceDialog").showModal()});
bind("backup",async()=>{if(!await flush())return;const b=await api("/backups","POST");await loadBackups();message("已创建校验快照："+b.id)});
$("sourceSearch").addEventListener("input",renderLibrary);
$("newTaskForm").addEventListener("submit",async e=>{e.preventDefault();try{renderTask(await api("/tasks","POST",Object.fromEntries(new FormData(e.target))));$("taskDialog").close();linked.clear();await loadLinks();await loadTasks()}catch(err){message(err.message)}});
$("newSourceForm").addEventListener("submit",async e=>{e.preventDefault();try{await api("/sources","POST",Object.fromEntries(new FormData(e.target)));$("sourceDialog").close();library=await api("/sources");renderLibrary();message("来源已保存，尚未核实。")}catch(err){message(err.message)}});
(async()=>{try{await loadInfo();await loadProfile();await loadTasks()}catch(e){message(e.message);$("connection").textContent="数据库连接失败"}})();

// Industry settings, discovery and reviewer UX. All collected text rendered as plain text.
let monitorEdit=null,candidateEdit=null,scanBusy=false;
function splitList(str){return str.split(/[,，、]/).map(s=>s.trim()).filter(Boolean)}
function lines(str){return str.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)}
async function loadProfile(){
 const p=await api("/profile"),f=$("profileForm");
 $("workspaceTitle").textContent=p.name;$("workspaceSubtitle").textContent=p.industry+" · 公开证据 · 本地自动保存";
 f.elements.name.value=p.name;f.elements.industry.value=p.industry;f.elements.aliases.value=Object.entries(p.aliases).map(([k,v])=>k+"="+v.join(", ")).join("\n");f.elements.stages.value=p.stages.join("\n");f.elements.checks.value=p.checks.join("\n");
}
$("profileForm").addEventListener("submit",async e=>{e.preventDefault();try{const f=new FormData(e.target),aliases={};for(const l of lines(f.get("aliases"))){const i=l.indexOf("=");if(i<=0)throw Error("每行请使用 名称=别名1,别名2");aliases[l.slice(0,i).trim()]=splitList(l.slice(i+1))}await api("/profile","PUT",{name:f.get("name"),industry:f.get("industry"),aliases,stages:lines(f.get("stages")),checks:lines(f.get("checks"))});await loadProfile();message("行业配置已保存。")}catch(err){message(err.message)}});
function openMonitor(m=null){monitorEdit=m;const f=$("monitorForm");f.reset();f.elements.url.readOnly=!!m;if(m){f.elements.name.value=m.name;f.elements.url.value=m.url;f.elements.keywords.value=m.keywords.join(", ");f.elements.interval_hours.value=String(m.interval_hours)}$("monitorDialog").showModal()}
$("monitorForm").addEventListener("submit",async e=>{e.preventDefault();try{const f=Object.fromEntries(new FormData(e.target));await api("/monitors"+(monitorEdit?"/"+monitorEdit.id:""),monitorEdit?"PUT":"POST",{...f,keywords:splitList(f.keywords),interval_hours:Number(f.interval_hours),consent:f.consent==="on",revision:monitorEdit?.revision});$("monitorDialog").close();await loadMonitors();message("公开来源已配置。")}catch(err){message(err.message)}});
function openCandidate(c){candidateEdit=c;const f=$("candidateForm");f.reset();$("previewState").textContent="";$("candidateTitle").textContent=c.title;$("candidateLink").href=c.url;$("candidateExcerpt").textContent=c.excerpt||"索引未提供正文摘录；请核对原文。";f.elements.title.value=c.title.slice(0,200);f.elements.published.value=c.published||"";$("candidateDialog").showModal()}
$("candidateForm").addEventListener("submit",async e=>{e.preventDefault();try{const f=Object.fromEntries(new FormData(e.target));await api("/candidates/"+candidateEdit.id+"/review","POST",{...f,decision:"register",confirm:f.confirm==="on",revision:candidateEdit.revision});$("candidateDialog").close();await loadMonitors();await loadInfo();message("已登记待核查证据。")}catch(err){message(err.message)}});
async function scan(mid){if(scanBusy)return;if(!confirm("允许向已配置的公开网站发起访问？不会上传研究笔记，不绕过访问限制。"))return;scanBusy=true;$("scanAll").disabled=true;$("scanStatus").textContent="正在检查公开来源，可能需要数十秒…";try{const r=await api("/collect","POST",{monitor_id:mid,consent:true});$("scanStatus").textContent=r.map(x=>x.monitor+"："+x.status+"，新增 "+x.new).join("；")||"没有可检查来源";await loadMonitors()}catch(e){$("scanStatus").textContent=e.message}finally{scanBusy=false;$("scanAll").disabled=false}}
async function loadMonitors(){
 const [ms,cs,rs]=await Promise.all([api("/monitors"),api("/candidates"),api("/collection-runs")]);$("monitors").replaceChildren();$("candidates").replaceChildren();$("collectionHistory").replaceChildren();
 if(!ms.length)$("monitors").append(el("p","还没有来源，先添加模板或自定义官方索引。","small"));
 for(const m of ms){const b=el("div",undefined,"row-card");b.append(el("h3",m.name),el("p",m.url,"small"),el("p",(m.interval_hours?"每"+m.interval_hours+"小时（程序运行时）":"仅手动")+" · 最近尝试 "+(m.last_attempt||"从未")+(m.keywords.length?" · "+m.keywords.join(", "):""),"small"),button("检查此来源",()=>scan(m.id)),button("编辑",()=>openMonitor(m)));$("monitors").append(b)}
 if(!cs.length)$("candidates").append(el("p","没有新候选。采集失败和无新增不同，请查看运行记录。","small"));
 for(const c of cs){const b=el("article",undefined,"source");b.append(el("h3",c.title),el("p",c.published||"发布日期待核实","small"),el("p",c.excerpt||"只有索引标题，必须核对原文。"),el("p",{pending:"待复核",registered:"已登记为待核查证据",dismissed:"不采用"}[c.state]||c.state,"small"));const a=el("a","原始来源");a.href=c.url;a.target="_blank";a.rel="noopener noreferrer";b.append(a);
 if(c.state==="pending"){b.append(button("核实并登记",()=>openCandidate(c),"primary"),button("不采用",async()=>{const note=prompt("不采用的原因");if(!note?.trim())return;await api("/candidates/"+c.id+"/review","POST",{decision:"dismiss",note,revision:c.revision});await loadMonitors()}))}else b.append(el("p",c.review_note,"small"));$("candidates").append(b)}
 for(const r of rs){const b=el("div",undefined,"row-card");b.append(el("strong",r.name+" · "+r.status),el("p",r.created+" · 新增 "+r.discovered+" · "+r.detail,"small"));$("collectionHistory").append(b)}
}
bind("monitorAdd",()=>openMonitor());bind("refreshMonitors",loadMonitors);bind("scanAll",()=>scan(null));bind("presetAuto",async()=>{await api("/monitors/presets/auto","POST");await loadMonitors()});bind("presetSemi",async()=>{await api("/monitors/presets/semi","POST");await loadMonitors()});
bind("weeklyAgent",async()=>{if(!current||!await flush())return;const end=new Date(),start=new Date(end);start.setDate(start.getDate()-6);const fmt=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");$("agentQuestion").value="统计全部证据的本周进展及时间线";$("agentKeywords").value="";$("agentStart").value=fmt(start);$("agentEnd").value=fmt(end);$("agentMode").value="local";agentModeChange();$("runAgent").click()});
$("spacesLink").addEventListener("click",async e=>{e.preventDefault();if(await flush())location.href="/spaces"});
$("feedbackForm").addEventListener("submit",async e=>{e.preventDefault();try{const f=Object.fromEntries(new FormData(e.target));await api("/feedback","POST",{...f,task_id:current?.id||null,manual_minutes:f.manual_minutes===""?null:Number(f.manual_minutes),agent_minutes:f.agent_minutes===""?null:Number(f.agent_minutes)});e.target.reset();await loadFeedback();message("反馈已记录。")}catch(err){message(err.message)}});
async function loadFeedback(){const data=await api("/feedback");$("feedbackList").replaceChildren();for(const r of data){const b=el("div",undefined,"row-card");b.append(el("h3",r.kind+" · "+r.created),el("p",r.note),el("p","人工 "+(r.manual_minutes??"未测")+" 分钟 / Agent+人工 "+(r.agent_minutes??"未测")+" 分钟 · "+r.quality,"small"));$("feedbackList").append(b)}}

bind("fetchPreview",async()=>{if(!candidateEdit||!confirm("读取此公开来源页面的简短段落及明确发布日期？不会发送任务笔记。"))return;const btn=$("fetchPreview");btn.disabled=true;$("previewState").textContent="读取中…";try{let res=await api("/candidates/"+candidateEdit.id+"/preview","POST",{consent:true});if(res.status!=="ok"){$("previewState").textContent=res.message;return}candidateEdit=res.candidate;$("candidateExcerpt").textContent=candidateEdit.excerpt||"没有匹配段落";const f=$("candidateForm");if(!f.elements.published.value&&candidateEdit.published)f.elements.published.value=candidateEdit.published;$("previewState").textContent="已取得候选短摘录，请打开原文验证内容与日期。"}finally{btn.disabled=false}});
bind("usePreview",async()=>{if(!candidateEdit?.excerpt){message("没有可用摘录");return}$("candidateForm").elements.evidence.value=candidateEdit.excerpt;$("previewState").textContent="已填入证据草稿，仍需人工核实。"});

let reviewSource=null,relationSource=null;
async function refreshSources(){library=await api("/sources");if(!document.getElementById("library").hidden)renderLibrary();if(current)await loadLinks()}
async function showStage(r){
 const fresh=(await api("/sources")).find(x=>x.id===r.id);if(!fresh)throw Error("记录不存在");
 reviewSource=fresh;const f=$("stageForm");f.reset();$("stageTitle").textContent=fresh.title+" · "+fresh.stage;$("stageOriginal").textContent="原登记摘录："+fresh.evidence;
 const p=await api("/profile");f.elements.stage.replaceChildren();for(const x of [...new Set([...p.stages,fresh.stage,"实际装车/量产"])]){const o=el("option",x);o.value=x;f.elements.stage.append(o)}f.elements.stage.value=fresh.stage;
 const h=await api("/source-stage/history?source_id="+encodeURIComponent(fresh.id));$("stageHistory").replaceChildren();
 for(const x of h){const b=el("div",undefined,"row-card");b.append(el("p",x.created+" · "+x.operation+" · "+x.old_stage+" → "+x.new_stage),el("p","理由："+x.reason),el("p","原文："+x.quote));$("stageHistory").append(b)}
 $("stageUndo").disabled=!h.length||h[0].operation==="撤回";
 if(!$("stageDialog").open)$("stageDialog").showModal();
}
$("stageForm").addEventListener("submit",async e=>{e.preventDefault();try{const d=Object.fromEntries(new FormData(e.target));const r=await api("/source-stage","PUT",{...d,source_id:reviewSource.id,revision:reviewSource.stage_revision});await refreshSources();await showStage(r);message("阶段已保存，历史保留")}catch(err){message(err.message);alert(err.message)}});
bind("stageUndo",async()=>{if(!confirm("撤回最近核实？原修改记录会保留。"))return;const r=await api("/source-stage/undo","POST",{source_id:reviewSource.id,revision:reviewSource.stage_revision});await refreshSources();await showStage(r)});
async function showRelation(r){relationSource=(await api("/sources")).find(x=>x.id===r.id);const f=$("relationForm");f.elements.relationship.value=relationSource.relationship;f.elements.reason.value=relationSource.relationship_reason;f.elements.url.value=relationSource.relationship_url;$("relationDialog").showModal()}
$("relationForm").addEventListener("submit",async e=>{e.preventDefault();try{await api("/source-relationship","PUT",{...Object.fromEntries(new FormData(e.target)),source_id:relationSource.id});$("relationDialog").close();await refreshSources()}catch(err){alert(err.message)}});
$("libraryXlsx").href=prefix+"/api/sources/export.xlsx";$("installXlsx").href=prefix+"/api/installations/export.xlsx";
async function loadInstallations(){const p=await api("/profile");$("installationPanel").hidden=p.industry!=="电驱动";if($("installationPanel").hidden)return;const rows=await api("/installations");$("installRows").replaceChildren();$("installComparison").textContent="";
 for(const r of rows){const b=el("article",undefined,"row-card"),l=el("label",undefined,"inline-check"),c=el("input");c.type="checkbox";c.value=r.id;c.className="installCheck";l.append(c,el("span",r.company+" · "+r.product_scope+" · "+r.quantity.toLocaleString()+r.unit+" · "+r.share+"%"));b.append(l,el("p",r.period_start+" 至 "+r.period_end+" · "+r.vehicle_scope+" · "+r.geography+" · "+r.basis+" · "+r.series,"small"),el("p",r.boundary,"small"));const href=safeLink(r.source_url);if(href){const a=el("a","原文");a.href=href;a.target="_blank";a.rel="noopener noreferrer";b.append(a)}$("installRows").append(b)}
}
bind("installNew",()=>{$("installForm").reset();$("installDialog").showModal()});
bind("installCompare",async()=>{try{const ids=[...document.querySelectorAll(".installCheck:checked")].map(c=>c.value);const r=await api("/installations/compare","POST",{ids});$("installComparison").textContent="同口径比较："+r.rows.map(x=>x.company+" "+x.quantity.toLocaleString()+x.unit+" / "+x.share+"%").join("；")}catch(e){$("installComparison").textContent=e.message}});
$("installForm").addEventListener("submit",async e=>{e.preventDefault();try{const d=Object.fromEntries(new FormData(e.target));d.quantity=Number(d.quantity);d.share=Number(d.share);await api("/installations","POST",d);$("installDialog").close();await loadInstallations()}catch(err){alert(err.message)}});
