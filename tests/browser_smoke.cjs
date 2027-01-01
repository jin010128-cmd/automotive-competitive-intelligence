const {chromium}=require('playwright');
const {spawn}=require('node:child_process'), fs=require('node:fs'), os=require('node:os'), path=require('node:path');
(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'research-smoke-'));
 const server=spawn(process.env.PYTHON||'python',['run_workbench.py','--port','8876','--no-browser'],{env:{...process.env,CI_WORKBENCH_HOME:tmp},stdio:'inherit'});
 let browser;
 try{
  for(let n=0;n<50;n++){try{if((await fetch('http://127.0.0.1:8876/api/info')).ok)break}catch{}await new Promise(r=>setTimeout(r,200))}
  browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});const errs=[];page.on('pageerror',e=>errs.push(e.message));
  await page.goto('http://127.0.0.1:8876/');await page.locator('#connection').filter({hasText:'31 条证据'}).waitFor();
  await page.locator('#spacesLink').click();await page.getByRole('heading',{name:'选择研究空间'}).waitFor();await page.locator('select[name=preset]').selectOption('semi');await page.locator('input[name=name]').fill('半导体测试空间');await page.getByRole('button',{name:'创建并打开'}).click();await page.locator('#connection').filter({hasText:'6 条证据'}).waitFor();
  await page.locator('#first').click();await page.locator('#newTaskForm input[name=title]').fill('设备情报测试');await page.locator('#newTaskForm textarea[name=question]').fill('ASML 光刻进展');await page.locator('#newTaskForm button[type=submit]').click();await page.locator('#runAgent').click();await page.locator('#agentResult').getByRole('heading',{name:'已完成',exact:true}).waitFor();await page.locator('#agentResult pre').filter({hasText:'semi/S01'}).waitFor();
  await page.locator('nav button[data-view=monitor]').click();await page.getByRole('heading',{name:'ASML 投资者新闻',exact:true}).waitFor();
  await page.locator('nav button[data-view=settings]').click();await page.locator('#profileForm input[name=name]').fill('半导体设备研究测试');await page.locator('#profileForm button[type=submit]').click();await page.getByText('行业配置已保存。',{exact:true}).waitFor();
  await page.locator('nav button[data-view=feedback]').click();await page.locator('#feedbackForm textarea[name=note]').fill('Synthetic browser smoke test');await page.locator('#feedbackForm button[type=submit]').click();await page.getByText('反馈已记录。',{exact:true}).waitFor();
  await page.locator('nav button[data-view=backups]').click();await page.getByText('最近成功备份：',{exact:false}).waitFor();await page.locator('#backup').click();await page.getByText('已创建校验快照：',{exact:false}).waitFor();
  await page.locator('#spacesLink').click();await page.getByRole('heading',{name:'半导体设备研究测试',exact:true}).waitFor();
  await page.locator('select[name=preset]').selectOption('edrive');await page.locator('input[name=name]').fill('电驱动测试空间');await page.getByRole('button',{name:'创建并打开'}).click();await page.locator('#connection').filter({hasText:'28 条证据'}).waitFor();
  await page.locator('nav button[data-view=library]').click();await page.locator('#installRows .installCheck').first().waitFor();
  await page.locator('#sourceSearch').fill('海豚车型八合一');await page.locator('#sourceList').getByRole('button',{name:'核实并更新阶段'}).click();
  await page.locator('#stageForm select[name=stage]').selectOption('待核查');await page.locator('#stageForm textarea[name=reason]').fill('浏览器测试');await page.locator('#stageForm textarea[name=quote]').fill('测试短摘录');await page.locator('#stageForm button[type=submit]').click();
  await page.locator('#stageHistory').getByText('理由：浏览器测试').waitFor();
  page.once('dialog',d=>d.accept());await page.locator('#stageUndo').click();await page.locator('#stageHistory').getByText('理由：撤回核实记录', {exact:false}).waitFor();
  await page.locator('#stageDialog .closeDialog').click();
  const dl=await Promise.all([page.waitForEvent('download'),page.locator('#libraryXlsx').click()]);if(!dl[0].suggestedFilename().endsWith('.xlsx'))throw Error('XLSX download missing');
  if(errs.length)throw Error(errs.join('; '));console.log('Browser smoke completed');
 }finally{if(browser)await browser.close();server.kill();await new Promise(r=>setTimeout(r,300));fs.rmSync(tmp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
