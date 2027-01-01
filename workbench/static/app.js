"use strict";
const $=id=>document.getElementById(id);
const statusText={draft:"草稿",in_progress:"研究中",review:"待复核",done:"已完成"};
const dispositionText={pending:"待核查",monitor:"纳入监控",request_evidence:"补充证据",reject:"不采用"};
let epoch="",current=null,dirty=false,seq=0,timer=null,saving=null,deleted=false,library=[],linked=new Set();
const fields=["title","question","scope","status","notes"];
function message(value){$("notice").textContent=value||""}
function el(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n}
function button(txt,fn,cls){const b=el("button",txt,cls);b.type="button";b.addEventListener("click",async()=>{try{await fn()}catch(e){message(e.message)}});return b}
async function api(path,method="GET",data){
  const headers={};
  if(method!=="GET"){headers["Content-Type"]="application/json";headers["X-Workbench-Client"]="local-ui";headers["X-Workspace-Epoch"]=epoch}
  let r;try{r=await fetch("/api"+path,{method,headers,body:method==="GET"?undefined:JSON.stringify(data??{})})}
  catch(e){throw Error("无法连接本地服务；未确认保存，请保留页面并重试。")}
  const val=await r.json();if(!r.ok){const err=Error(typeof val.detail==="string"?val.detail:"操作失败");err.status=r.status;throw err}return val
}
async function loadInfo(){const i=await api("/info");epoch=i.epoch;$("connection").textContent="本地数据库已连接 · "+i.source_count+" 条证据";$("dbPath").textContent=i.path;$("backupWarning").textContent=i.backup_warning||""}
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
  current=t;dirty=false;seq++;$("blank").hidden=!!t;$("editor").hidden=!t;$("evidencePanel").hidden=!t;
  if(!t)return;
  for(const k of fields){$(k).value=t[k];$(k).disabled=!!t.deleted}
  $("save").disabled=!!t.deleted;$("history").disabled=!!t.deleted;$("showLibrary").disabled=!!t.deleted;
  $("recycle").textContent=t.deleted?"恢复任务":"移入回收站";
  $("csv").href="/api/tasks/"+t.id+"/export.csv";$("md").href="/api/tasks/"+t.id+"/export.md";
  showSave(t.deleted?"已移入回收站":"已保存 · v"+t.version);$("taskMeta").textContent="版本 "+t.version+" · "+t.updated;
}
async function loadTasks(){const list=await api("/tasks?deleted="+deleted);$("tasks").replaceChildren();if(!list.length)$("tasks").append(el("p",deleted?"回收站为空":"暂无任务","small"));
  for(const t of list){const b=button(t.title,async()=>{if(!await flush())return;renderTask(await api("/tasks/"+t.id));await loadLinks();await loadTasks()}, "task"+(current?.id===t.id?" active":""));b.append(el("small",(statusText[t.status]||t.status)+" · v"+t.version));$("tasks").append(b)}
}
async function selectView(v){if(!await flush())return;for(const id of ["research","library","backups"])$(id).hidden=id!==v;document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("active",b.dataset.view===v));message("");
  if(v==="library"){library=await api("/sources");renderLibrary()}else if(v==="backups"){await loadInfo();await loadBackups()}else await loadTasks();
}
function showNew(){if(deleted){deleted=false;$("live").classList.add("active");$("trash").classList.remove("active")} $("newTaskForm").reset();$("taskDialog").showModal()}
function safeLink(s){try{const u=new URL(s);if(u.protocol!=="https:")return null;return u.href}catch{return null}}
function sourceCard(r){const box=el("article",undefined,"source");box.append(el("h3",r.title),el("span",r.origin+" · "+r.stage,"badge"),el("p",r.company+" · "+r.product_scope+" · "+r.published,"small"),el("p",r.fact||r.evidence),el("p","限制："+r.boundary,"small"));const link=safeLink(r.url);if(link){const a=el("a","原始来源");a.href=link;a.target="_blank";a.rel="noopener noreferrer";box.append(a)}return box}
async function loadLinks(){if(!current)return;const id=current.id,rows=await api("/tasks/"+id+"/sources");if(current?.id!==id)return;linked=new Set(rows.map(r=>r.id));$("links").replaceChildren();if(!rows.length)$("links").append(el("p","尚无关联证据。点击选择证据。","small"));for(const r of rows){const b=sourceCard(r);const label=el("label","处理状态");const sel=el("select");for(const [k,v] of Object.entries(dispositionText)){const o=el("option",v);o.value=k;sel.append(o)}sel.value=r.disposition;sel.disabled=!!current.deleted;label.append(sel);b.append(label);const n=el("textarea");n.rows=2;n.placeholder="复核理由 / 下一步待验证";n.value=r.note;n.disabled=!!current.deleted;const reviewer=el("input");reviewer.placeholder="评审者匿名名称（非身份认证）";reviewer.value=r.reviewer;reviewer.disabled=!!current.deleted;b.append(n,reviewer);const save=button("保存审核记录",async()=>{if(!await flush())return;await api("/tasks/"+id+"/source","PUT",{source_id:r.id,revision:r.revision,disposition:sel.value,note:n.value,reviewer:reviewer.value});await loadLinks();message("审核记录已保存（不自动作为商业模型输入）")});save.disabled=!!current.deleted;b.append(save);$("links").append(b)}}
function renderLibrary(){const q=$("sourceSearch").value.toLowerCase();$("librarySummary").textContent=library.length+" 条独立记录，来源可能重复；V3候选及自建资料均待核查。";$("libraryTask").textContent=current&&!current.deleted?"添加到任务："+current.title:"请在任务页面选定一个进行中的任务后关联证据。";$("sourceList").replaceChildren();for(const r of library.filter(r=>JSON.stringify(r).toLowerCase().includes(q))){const b=sourceCard(r);const btn=button(linked.has(r.id)?"已关联":"添加到当前任务",async()=>{if(!current||current.deleted)return;await api("/tasks/"+current.id+"/sources","POST",{source_id:r.id});await loadLinks();renderLibrary()});btn.disabled=!current||!!current.deleted||linked.has(r.id);b.append(btn);$("sourceList").append(b)}}
async function loadBackups(){const data=await api("/backups");$("backupList").replaceChildren();for(const x of data){const b=el("div",undefined,"row-card");b.append(el("h3",x.reason+" · "+x.created),el("p",x.id+" · "+Math.ceil(x.bytes/1024)+" KiB","small"),button("恢复此快照",async()=>{if(!await flush())return;if(prompt("将替换整个当前工作区；先创建恢复前快照。输入 RESTORE 确认：")!=="RESTORE")return;const r=await api("/backups/"+x.id+"/restore","POST",{confirm:"RESTORE"});epoch=r.epoch;renderTask(null);linked.clear();await loadInfo();await loadTasks();await loadBackups();message("恢复完成；恢复前快照："+r.safety_backup)}));$("backupList").append(b)}}
async function history(){if(!await flush()||!current)return;const versions=await api("/tasks/"+current.id+"/history");$("versionList").replaceChildren();for(const v of versions){const b=el("div",undefined,"row-card");b.append(el("h3","v"+v.version+" · "+v.operation),el("p",v.created,"small"),el("p",v.snapshot.title),el("p",v.snapshot.notes.slice(0,180)||"（无笔记）","small"),button("恢复内容为新版本",async()=>{if(!confirm("此操作将创建新版本，保留当前内容历史。"))return;renderTask(await api("/tasks/"+current.id+"/history/"+v.version+"/restore","POST",{revision:current.revision}));$("historyDialog").close();await loadTasks();await loadLinks()}));$("versionList").append(b)}$("historyDialog").showModal()}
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
(async()=>{try{await loadInfo();await loadTasks()}catch(e){message(e.message);$("connection").textContent="数据库连接失败"}})();
