"use strict";
const $ = id => document.getElementById(id);
const pair = new URL(location.href).searchParams.get("pair");
const sid = Array.from(crypto.getRandomValues(new Uint8Array(16)), v=>v.toString(16).padStart(2,"0")).join("");
const wait = ms => new Promise(r=>setTimeout(r,ms));
let paused=false, brief={}, lastProbe=0;
const api = v => Office.context.requirements.isSetSupported("PowerPointApi",v);
const translations = {
  "绘舟 FigFerry": "FigFerry",
  "修改当前页": "Edit this slide",
  "发送": "Send",
  "复制指令": "Copy request",
  "撤回": "Cancel",
  "怎样连接智能体？": "How do I connect an agent?",
  "将下方提示发给目标智能体。核对收件方名称后即可发送。": "Send the prompt below to your agent. Check the recipient shown beside Send.",
  "请用绘舟查询窗格，核对目标文稿并调用 powerpoint_inspect 读取当前页，再持续调用 powerpoint_receive 等待我的请求。领取后核对文稿和页面，按要求修改，用 powerpoint_reply 回复并释放控制权。": "List the FigFerry panes, verify the target deck and call powerpoint_inspect. Then keep calling powerpoint_receive for my requests. Check the presentation and slide first, make the requested change, reply with powerpoint_reply and release control.",
  "复制接收提示": "Copy listening prompt",
  "发送会将指令、文稿名、页标识和会话标识交给发送按钮旁显示的智能体。宿主可能将内容交给模型服务。": "The agent shown beside Send receives your message, filename, slide ID and session ID. Its host may share them with its model provider.",
  "等待智能体连接": "Waiting for an agent",
  "请在智能体中启用绘舟并读取当前页。": "Enable FigFerry in your agent and ask it to inspect this slide.",
  "其他在线智能体": "Also online",
  "请让目标智能体读取当前页。": "Ask the intended agent to inspect this slide.",
  "多个智能体在线，请先读取当前页": "Multiple agents online. Inspect this slide first.",
  "发送给": "Send to",
  "尚未开启收件": "Listening is off",
  "例如，将标题改为“航迹规划”": "For example, change the title to Flight planning",
  "等待智能体接入": "Waiting for an agent",
  "等待领取": "Queued",
  "已领取": "Received",
  "已回复": "Answered",
  "已复制": "Copied",
  "请手动复制所选文字": "Copy the selected text manually",
  "请先填写修改要求": "Enter a request first",
  "发送中…": "Sending…",
  "发送失败，请核对页面和接收状态": "Send failed. Check the slide and receiver.",
  "请求已过期或已撤回": "Expired or cancelled",
  "请先恢复接收": "Resume to send a request",
  "暂未连接": "Offline",
  "上一页的请求": "Request from another slide",
  "绘舟 · FigFerry": "FigFerry",
  "PowerPoint 科研绘图": "Scientific figures in PowerPoint",
  "文稿": "Presentation",
  "当前页": "Slide",
  "连接方式": "Connection",
  "默认字体": "Font",
  "微软雅黑": "Microsoft YaHei",
  "上次调用": "Last client",
  "完成后请保存文稿。关闭窗格即可断开连接。": "Save your presentation when done. Close this pane to disconnect.",
  "安全信息": "Security information",
  "作者：KaguraTart": "Author · KaguraTart",
  "查看开源代码": "View source code",
  "此加载项可读写当前文稿。只在受信任的文稿中启用绘舟。": "This add-in can read and write this presentation. Use it only with presentations you trust.",
  "绘舟通过本机服务接收指令。宿主智能体可能将工具结果发送给其模型服务。不要公开配对清单或连接地址。": "Commands arrive through a local service. Your agent may send tool results to its model provider. Keep the pairing manifest and connection URL private.",
  "已连接": "Connected to",
  "尚未连接": "Disconnected",
  "正在核对窗口": "Checking PowerPoint",
  "等待 Office.js": "Loading Office.js",
  "请保持任务窗格打开。": "Keep the task pane open.",
  "尚未执行操作": "No requests yet",
  "暂停接收": "Pause",
  "恢复接收": "Resume",
  "已暂停": "Paused",
  "不再接收新指令。": "New commands are paused.",
  "已读取当前页": "Read selected slide",
  "已修改并读回文本": "Updated and verified text",
  "已插入并核对新页": "Inserted and verified slide",
  "已导出页面预览": "Exported preview",
  "已导出幻灯片": "Exported slide",
  "本机": "Local",
  "等待绘图指令": "Ready for drawing",
  "已移动并核对位置": "Moved and verified position",
  "请选择一个顶层图形或组合。": "Select a top-level shape or group.",
  "正在执行": "Working",
  "请在 PowerPoint 中打开绘舟": "Open FigFerry in PowerPoint",
  "请使用本机生成的加载项清单。": "Use the manifest generated on this computer.",
  "等待本机服务": "Waiting for the local service",
  "Office.js 尚未载入": "Office.js is unavailable",
  "请检查连接并重新打开加载项。": "Check your connection and reopen the add-in.",
  "请选择一页": "Select one slide",
  "未命名演示文稿": "Untitled presentation",
  "当前演示文稿": "Current presentation",
  "请在 PowerPoint 中选中一张幻灯片。": "Select one slide in PowerPoint.",
  "任务窗格已发生变化。": "Task pane changed.",
  "文稿或当前页已变化，请重新检查。": "The presentation or selected slide changed. Inspect again.",
  "当前 PowerPoint 版本不支持此操作。": "This PowerPoint version does not support this operation.",
  "已切换页面。": "Slide selection changed.",
  "绘舟只在 16:9 宽屏文稿中绘制，原文稿未改动。": "FigFerry requires a 16:9 widescreen deck. The presentation is unchanged.",
  "无法确认幻灯片尺寸，已停止写入。": "Cannot verify slide size. No changes were made.",
  "插入结果不明确，请先核对文稿，避免重复。": "Insert result uncertain. Inspect the presentation before retrying.",
  "已插入，请选中新页核对。": "Inserted. Select the new slide to verify it.",
  "请选择单行、单一字体的文本对象。": "Choose a single-line label with one font.",
  "写入尚未确认，请重新检查当前页。": "Write unconfirmed. Inspect the selected slide.",
  "未知操作": "Unknown action",
  "绘舟已暂停。": "FigFerry is paused.",
  "请核对清单与服务。": "Check the manifest and the local service."
};
let lang = "zh";
try { lang = localStorage.getItem("figferry.language") || (/^en/i.test(navigator.language)?"en":"zh"); } catch {}
const tr = label => lang==="en" ? (translations[label] || label) : label;
const display={state:"等待 Office.js",hint:"请保持任务窗格打开。",last:"尚未执行操作",time:null};
let connected=[], currentAgent=null, recipient=null, task=null, online=false, sending=false, note="", noticeTimer;
const names = new Map(Object.entries({
  "workbuddy":"WorkBuddy","dsh":"DSH","dsh-headless":"DSH","opencode":"OpenCode",
  "kimi":"Kimi","minimax":"MiniMax","qoder":"Qoder","claude":"Claude"
}));
function agentName(id){
  const label=id.replace(/-[0-9a-f]{6}$/i,"");
  const name=label.replace(/[-_ ](?:mcp[-_ ]client|cli[-_ ]rs)$/i,"") || label;
  if(name.toLowerCase()==="doubao")return lang==="en"?"Doubao":"豆包";
  return names.get(name.toLowerCase()) || name.replace(/^[a-z]/,c=>c.toUpperCase());
}
function distinguish(id){
  const name=agentName(id);
  return connected.some(other=>other!==id && agentName(other)===name)?name+" · "+id.slice(-6):name;
}
function connection(){
  const active=online && connected.length>0;
  document.body.dataset.active=active?"yes":"no";
  let badge=online?"等待智能体连接":paused?"已暂停":"尚未连接";
  let state=display.state, hint=display.hint;
  if(active){
    const focus=connected.includes(currentAgent)?currentAgent:null;
    const namesOf=ids=>ids.map(distinguish).join(lang==="en"?", ":"、");
    badge=tr("已连接")+" "+namesOf(focus?[focus]:connected);
    if(!focus)hint="请让目标智能体读取当前页。";
    else if(connected.length>1){
      hint=tr("其他在线智能体")+" · "+namesOf(connected.filter(id=>id!==focus));
    }
  }else if(online && state==="等待绘图指令"){
    state="";
    hint="请在智能体中启用绘舟并读取当前页。";
  }else if(paused){
    state="";
  }else if(state==="等待 Office.js"){
    badge="正在核对窗口";
  }
  $("indicator").textContent=active?badge:tr(badge);
  $("state").textContent=tr(state);
  $("hint").textContent=tr(hint);
}
const states={queued:"等待领取",received:"已领取",answered:"已回复"};
function notice(text){
  note=text;clearTimeout(noticeTimer);chat();
  noticeTimer=setTimeout(()=>{note="";chat();},4000);
}
function chat(){
  const busy=task && task.state!=="answered";
  const ready=online && !paused && !!brief.page;
  $("prompt").placeholder=tr("例如，将标题改为“航迹规划”");
  $("send").disabled=!!(sending||busy||!ready||!recipient||!$("prompt").value.trim());
  $("cancel").hidden=!task||task.state!=="queued";
  $("cancel").disabled=sending;
  $("thread").hidden=!task;
  $("question").textContent=task?task.text:"";
  $("answer").textContent=task?.answer||"";
  let status=recipient?"发送给":currentAgent?"尚未开启收件":connected.length?"多个智能体在线，请先读取当前页":"等待智能体接入";
  if(!online)status="暂未连接";
  if(paused)status="请先恢复接收";
  const showTask=task && (busy || !$("prompt").value.trim());
  if(showTask)status=states[task.state];
  if(showTask && task.page!==brief.page)status="上一页的请求";
  if(sending)status="发送中…";
  const target=showTask?task.agent:(ready && !sending?currentAgent:null);
  $("delivery").textContent=note?tr(note):tr(status)+(target?" · "+distinguish(target):"");
}
function refreshMail(data){
  if(!Array.isArray(data.connected))return;
  const previous=task;
  connected=data.connected;currentAgent=data.current;recipient=data.recipient;task=data.request||null;
  connection();
  if(previous && !task && previous.state!=="answered")notice("请求已过期或已撤回");
  chat();
}
async function transmit(cancel){
  if(sending || (!cancel && $("send").disabled))return;
  const text=$("prompt").value.trim();
  const selected=recipient;
  const page=brief.page;
  sending=true;chat();
  try{
    if(!cancel){
      await PowerPoint.run(async ctx=>{await current(ctx);});
      if(!page || page!==brief.page || selected!==recipient || paused)throw Error("page");
    }
    const response=await post("/message",cancel?{cancel:task.id}:{page,document:brief.document,agent:selected,text});
    refreshMail(response);
    if(!cancel && $("prompt").value.trim()===text)$("prompt").value="";
  }catch{notice("发送失败，请核对页面和接收状态");}
  finally{sending=false;chat();}
}
async function copyText(selector){
  const node=$(selector), value=(node.value||node.textContent||"").trim();
  if(!value)return notice("请先填写修改要求");
  try{await navigator.clipboard.writeText(value);notice("已复制");}
  catch{
    if(node.select)node.select();
    else{
      const r=document.createRange();r.selectNodeContents(node);
      const s=window.getSelection();s.removeAllRanges();s.addRange(r);
    }
    notice(document.execCommand("copy")?"已复制":"请手动复制所选文字");
  }
}
$("prompt").oninput=chat;
$("send").onclick=()=>transmit(false);
$("cancel").onclick=()=>transmit(true);
$("copy").onclick=()=>copyText("prompt");
$("copyPair").onclick=()=>copyText("pairHint");

function paint(){
  document.documentElement.lang=lang==="en"?"en":"zh-CN";
  document.title=tr("绘舟 · FigFerry");
  $("language").value=lang;
  for(const node of document.querySelectorAll("[data-label]"))node.textContent=tr(node.dataset.label);
  connection();
  $("last").textContent=tr(display.last);
  chat();
  if(display.time)$("last").textContent+=" · "+display.time.toLocaleTimeString(document.documentElement.lang);
  $("toggle").textContent=tr(paused?"恢复接收":"暂停接收");
  if(brief.document) $("doc").textContent=tr(brief.document);
  if(brief.document&&!brief.page)$("page").textContent=tr("请选择一页");
}
$("language").onchange=event=>{
  lang=event.target.value==="en"?"en":"zh";
  try{localStorage.setItem("figferry.language",lang);}catch{}
  paint();
};
function show(ok, state, hint=""){
  online=ok;
  Object.assign(display,{state,hint});
  paint();
}
paint();
function label(){
  const url = Office.context.document.url || "";
  try {return decodeURIComponent(url.split(/[\\/]/).pop().split("?")[0]) || "未命名演示文稿";}
  catch {return "当前演示文稿";}
}
async function post(path, payload){
  const res = await fetch(path,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json","X-FigFerry":pair},body:JSON.stringify({session:sid,...payload})});
  if(!res.ok) throw Error("HTTP "+res.status+" · "+tr("请核对清单与服务。"));
  return res.json();
}
async function current(ctx){
  const deck=ctx.presentation;
  const all=deck.slides, selection=deck.getSelectedSlides();
  const setup=api("1.10")?deck.pageSetup:null;
  if(setup)setup.load("slideWidth,slideHeight");
  all.load("items/id"); selection.load("items/id");
  await ctx.sync();
  const ids=all.items.map(s=>s.id);
  const slide=selection.items.length===1?selection.items[0]:null;
  const pageSize=setup?[setup.slideWidth,setup.slideHeight]:null;
  brief={document:label(),page:slide?slide.id:null,count:ids.length,pageSize,
    capabilities:{wideGuard:true,inspect:api("1.4"),edit:api("1.4"),move:api("1.4"),insert:api("1.5"),preview:api("1.8"),export:api("1.8")}};
  $("doc").textContent=tr(brief.document);
  $("page").textContent=slide?(ids.indexOf(slide.id)+1)+" / "+ids.length:tr("请选择一页");
  lastProbe=Date.now();
  return {slide,ids,pageSize,slides:all.items};
}
async function requireWide(ctx,focus){
  let size=focus.pageSize, tolerance=0.01;
  if(!size && api("1.8")){
    // Older hosts can confirm the aspect using the full slide PNG, in memory.
    const png=focus.slide.getImageAsBase64({width:1600});
    await ctx.sync();
    const bytes=Uint8Array.from(atob(png.value.slice(0,32)),c=>c.charCodeAt(0));
    const view=new DataView(bytes.buffer);
    if(bytes.length===24 && view.getUint32(0)===0x89504e47 && view.getUint32(12)===0x49484452){
      size=[view.getUint32(16),view.getUint32(20)];
      tolerance=1;
    }
  }
  if(!size || !size.every(v=>Number.isFinite(v)&&v>0))throw Error(tr("无法确认幻灯片尺寸，已停止写入。"));
  if(Math.abs(size[0]-size[1]*16/9)>tolerance)throw Error(tr("绘舟只在 16:9 宽屏文稿中绘制，原文稿未改动。"));
}
const textShape = s=>["TextBox","GeometricShape"].includes(s.type);
async function snapshot(ctx,focus){
  const {slide,ids}=focus;
  if(!slide) throw Error(tr("请在 PowerPoint 中选中一张幻灯片。"));
  const shapes=slide.shapes;
  shapes.load("items/id,items/name,items/type,items/left,items/top,items/width,items/height");
  await ctx.sync();
  const items=shapes.items;
  for(const shape of items){
    if(textShape(shape))shape.textFrame.load("hasText,textRange/text,textRange/font/name");
  }
  await ctx.sync();
  const objects=items.map(s=>{
    const item={id:String(s.id),name:s.name,type:s.type,bounds:[s.left,s.top,s.width,s.height]};
    if(textShape(s) && s.textFrame.hasText){
      item.text=s.textFrame.textRange.text; item.font=s.textFrame.textRange.font.name;
    }
    return item;
  });
  const data=JSON.stringify([sid,brief.document,ids,slide.id,focus.pageSize,objects]);
  const revision=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(data))),b=>b.toString(16).padStart(2,"0")).join("");
  return {...brief,page:slide.id,revision,objects,session:sid};
}
async function execute(cmd){
  if(cmd.session!==sid) throw Error(tr("任务窗格已发生变化。"));
  return PowerPoint.run(async ctx=>{
    const focus=await current(ctx);
    // Only the follow-up preview can read an unselected page. Verify its revision below.
    const background=cmd.action==="preview" && cmd.inserted && cmd.inserted===execute.lastInserted;
    if(background)focus.slide=focus.slides.find(s=>s.id===cmd.inserted);
    const info=await snapshot(ctx,focus);
    if(cmd.action==="inspect") return info;
    if(info.revision!==cmd.revision)throw Error(tr("文稿或当前页已变化，请重新检查。"));
    if(!brief.capabilities[cmd.action])throw Error(tr("当前 PowerPoint 版本不支持此操作。"));
    const again=await current(ctx);
    if(!background && (!again.slide || again.slide.id!==focus.slide.id))throw Error(tr("已切换页面。"));
    if(["insert","edit","move"].includes(cmd.action))await requireWide(ctx,again);
    if(cmd.action==="insert"){
      ctx.presentation.insertSlidesFromBase64(cmd.data,{targetSlideId:focus.slide.id,formatting:"KeepSourceFormatting"});
      await ctx.sync();
      const updated=await current(ctx);
      const added=updated.ids.filter(id=>!focus.ids.includes(id));
      if(added.length!==1)throw Error(tr("插入结果不明确，请先核对文稿，避免重复。"));
      const slide=updated.slides.find(s=>s.id===added[0]);
      if(!slide)throw Error(tr("已插入，请选中新页核对。"));
      execute.lastInserted=slide.id;
      const read=await snapshot(ctx,{...updated,slide});
      return {...read,inserted:slide.id,selectedPage:updated.slide?.id,saved:false};
    }
    if(cmd.action==="move"){
      const index=info.objects.findIndex(o=>o.id===cmd.id);
      const item=info.objects[index];
      if(!item || !["TextBox","GeometricShape","Group","Table","Image"].includes(item.type) ||
        ![cmd.x,cmd.y].every(v=>Number.isFinite(v)&&v>=0&&v<=4032))
        throw Error(tr("请选择一个顶层图形或组合。"));
      const shape=focus.slide.shapes.items[index];
      shape.left=cmd.x;
      shape.top=cmd.y;
      await ctx.sync();
      const after=await snapshot(ctx,await current(ctx));
      const changed=after.objects.find(o=>o.id===cmd.id);
      if(after.page!==info.page || !changed || Math.abs(changed.bounds[0]-cmd.x)>0.05 ||
         Math.abs(changed.bounds[1]-cmd.y)>0.05)throw Error(tr("写入尚未确认，请重新检查当前页。"));
      return {...after,changed,saved:false};
    }
    if(cmd.action==="edit"){
      const index=info.objects.findIndex(o=>o.id===cmd.id);
      const found=info.objects[index];
      if(!found || found.text===undefined || !found.font || /[\n\r]/.test(found.text))throw Error(tr("请选择单行、单一字体的文本对象。"));
      const range=focus.slide.shapes.items[index].textFrame.textRange;
      range.text=cmd.text;
      range.font.name="Microsoft YaHei";
      await ctx.sync();
      const after=await snapshot(ctx,await current(ctx));
      const item=after.objects.find(o=>o.id===cmd.id);
      if(after.page!==info.page || !item || item.text!==cmd.text || !["Microsoft YaHei","微软雅黑"].includes(item.font))throw Error(tr("写入尚未确认，请重新检查当前页。"));
      return {...after,changed:item,saved:false};
    }
    if(cmd.action==="preview" || cmd.action==="export"){
      const value=cmd.action==="export"?focus.slide.exportAsBase64():focus.slide.getImageAsBase64({width:cmd.width || 1920});
      await ctx.sync();
      return {session:sid,page:focus.slide.id,revision:info.revision,data:value.value};
    }
    throw Error(tr("未知操作"));
  });
}
$("toggle").onclick=()=>{paused=!paused;paint();
 if(paused)show(false,"已暂停","不再接收新指令。");else show(false,"正在核对窗口","请保持任务窗格打开。");};
async function start(info){
  if(info.host!==Office.HostType.PowerPoint || !pair) return show(false,"请在 PowerPoint 中打开绘舟","请使用本机生成的加载项清单。");
  while(true){
    if(paused){await wait(500);continue;}
    try{
      if(Date.now()-lastProbe>8000) await PowerPoint.run(async ctx=>{await current(ctx);});
      const packet=await post("/poll",brief);
      if(!sending)refreshMail(packet);
      const {id,command}=packet;
      if(!paused)show(true,"等待绘图指令");
      if(!command) continue;
      let result;
      try{
        if(paused)throw Error(tr("绘舟已暂停。"));
        $("caller").textContent=command.client ? distinguish(command.client) : tr("本机");
        display.state="正在执行";paint();
        const data=await execute(command);
        result={ok:true,backend:"officejs-context-sync",...data};
        display.last=({inspect:"已读取当前页",move:"已移动并核对位置",edit:"已修改并读回文本",insert:"已插入并核对新页",preview:"已导出页面预览",export:"已导出幻灯片"})[command.action];display.time=new Date();paint();
      }catch(e){
        result={error:String(e.message||e)+" "+String(e.debugInfo?.errorLocation||"")};
        display.last=result.error;display.time=null;paint();
      }
      const update=await post("/finish",{id,result});
      if(!sending)refreshMail(update);
      if(!paused)show(true,"等待绘图指令");
    }catch(e){show(false,"等待本机服务",String(e.message||e));await wait(2600);}
  }
}
if(window.Office) Office.onReady(start);
else show(false,"Office.js 尚未载入","请检查连接并重新打开加载项。");
