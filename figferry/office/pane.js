"use strict";
const $ = id => document.getElementById(id);
const pair = new URL(location.href).searchParams.get("pair");
const sid = Array.from(crypto.getRandomValues(new Uint8Array(16)), v=>v.toString(16).padStart(2,"0")).join("");
const wait = ms => new Promise(r=>setTimeout(r,ms));
let paused=false, brief={}, lastProbe=0;
const api = v => Office.context.requirements.isSetSupported("PowerPointApi",v);
function show(ok, state, hint){
  document.body.dataset.active=ok?"yes":"no";
  $("indicator").textContent=ok?"已连接":"尚未连接";
  $("state").textContent=state; $("hint").textContent=hint;
}
function label(){
  const url = Office.context.document.url || "";
  try {return decodeURIComponent(url.split(/[\\/]/).pop().split("?")[0]) || "未命名演示文稿";}
  catch {return "当前演示文稿";}
}
async function post(path, payload){
  const res = await fetch(path,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json","X-FigFerry":pair},body:JSON.stringify({session:sid,...payload})});
  if(!res.ok) throw Error("本机服务返回 "+res.status+"，请核对清单与服务。");
  return res.json();
}
async function current(ctx){
  const deck=ctx.presentation;
  const all=deck.slides, selection=deck.getSelectedSlides();
  all.load("items/id"); selection.load("items/id");
  await ctx.sync();
  const ids=all.items.map(s=>s.id);
  const slide=selection.items.length===1?selection.items[0]:null;
  brief={document:label(),page:slide?slide.id:null,count:ids.length,
    capabilities:{inspect:api("1.4"),edit:api("1.4"),insert:api("1.5"),preview:api("1.8"),export:api("1.8")}};
  $("doc").textContent=brief.document;
  $("page").textContent=slide?(ids.indexOf(slide.id)+1)+" / "+ids.length:"请选择一页";
  lastProbe=Date.now();
  return {slide,ids};
}
const textShape = s=>["TextBox","GeometricShape"].includes(s.type);
async function snapshot(ctx,focus){
  const {slide,ids}=focus;
  if(!slide) throw Error("请在 PowerPoint 中选中一张幻灯片。");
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
  const data=JSON.stringify([sid,brief.document,ids,slide.id,objects]);
  const revision=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(data))),b=>b.toString(16).padStart(2,"0")).join("");
  return {...brief,revision,objects,session:sid};
}
async function execute(cmd){
  if(cmd.session!==sid) throw Error("任务窗格已发生变化。");
  return PowerPoint.run(async ctx=>{
    const focus=await current(ctx);
    const info=await snapshot(ctx,focus);
    if(cmd.action==="inspect") return info;
    if(info.revision!==cmd.revision)throw Error("文稿或当前页已变化，请重新检查。");
    if(!brief.capabilities[cmd.action])throw Error("当前 PowerPoint 版本不支持此操作。");
    const again=await current(ctx);
    if(!again.slide || again.slide.id!==focus.slide.id)throw Error("已切换页面。");
    if(cmd.action==="insert"){
      ctx.presentation.insertSlidesFromBase64(cmd.data,{targetSlideId:focus.slide.id,formatting:"KeepSourceFormatting"});
      await ctx.sync();
      const updated=await current(ctx);
      const added=updated.ids.filter(id=>!focus.ids.includes(id));
      if(added.length!==1)throw Error("插入结果不明确，请先核对文稿，避免重复。");
      ctx.presentation.setSelectedSlides([added[0]]);
      await ctx.sync();
      const read=await current(ctx);
      if(!read.slide || read.slide.id!==added[0]) throw Error("已插入，请选中新页核对。");
      return {...await snapshot(ctx,read),inserted:added[0],saved:false};
    }
    if(cmd.action==="edit"){
      const index=info.objects.findIndex(o=>o.id===cmd.id);
      const found=info.objects[index];
      if(!found || found.text===undefined || !found.font || /[\n\r]/.test(found.text))throw Error("请选择单行、单一字体的文本对象。");
      const range=focus.slide.shapes.items[index].textFrame.textRange;
      range.text=cmd.text;
      range.font.name="Microsoft YaHei";
      await ctx.sync();
      const after=await snapshot(ctx,await current(ctx));
      const item=after.objects.find(o=>o.id===cmd.id);
      if(after.page!==info.page || !item || item.text!==cmd.text || !["Microsoft YaHei","微软雅黑"].includes(item.font))throw Error("写入尚未确认，请重新检查当前页。");
      return {...after,changed:item,saved:false};
    }
    if(cmd.action==="preview" || cmd.action==="export"){
      const value=cmd.action==="export"?focus.slide.exportAsBase64():focus.slide.getImageAsBase64({width:cmd.width || 1920});
      await ctx.sync();
      return {session:sid,page:focus.slide.id,revision:info.revision,data:value.value};
    }
    throw Error("未知操作");
  });
}
$("toggle").onclick=()=>{paused=!paused;$("toggle").textContent=paused?"恢复接收":"暂停接收";
 if(paused)show(false,"已暂停","不再接收新指令。");};
async function start(info){
  if(info.host!==Office.HostType.PowerPoint || !pair) return show(false,"请在 PowerPoint 中打开绘舟","请使用本机生成的加载项清单。");
  while(true){
    if(paused){await wait(500);continue;}
    try{
      if(Date.now()-lastProbe>8000) await PowerPoint.run(async ctx=>{await current(ctx);});
      const {id,command}=await post("/poll",brief);
      if(!paused)show(true,"等待绘图指令","已核对当前窗口，切换页面后请重新检查。");
      if(!command) continue;
      let result;
      try{
        if(paused)throw Error("绘舟已暂停。");
        $("caller").textContent=command.client || "本机";
        $("state").textContent="正在执行";
        const data=await execute(command);
        result={ok:true,backend:"officejs-context-sync",...data};
        $("last").textContent=({inspect:"已读取当前页",edit:"已修改并读回文本",insert:"已插入并核对新页",preview:"已导出页面预览",export:"已导出幻灯片"})[command.action]+" · "+new Date().toLocaleTimeString();
      }catch(e){
        result={error:String(e.message||e)+" "+String(e.debugInfo?.errorLocation||"")};
        $("last").textContent=result.error;
      }
      await post("/finish",{id,result});
    }catch(e){show(false,"等待本机服务",String(e.message||e));await wait(2600);}
  }
}
if(window.Office) Office.onReady(start);
else show(false,"Office.js 尚未载入","请检查连接并重新打开加载项。");
