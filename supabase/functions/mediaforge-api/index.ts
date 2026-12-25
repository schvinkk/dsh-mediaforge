// MediaForge account-scoped API for Cloudflare Worker -> Supabase Edge Functions.
// All table access is server-mediated with the service-role key; account_id comes
// exclusively from the signed-in main-site account key validated by ai-auth.
const SB_URL = Deno.env.get("SUPABASE_URL") || "https://kcbnsjcrhnekkltdxuhi.supabase.co";
const SERVICE_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "";
const AUTH_BASE = Deno.env.get("MEDIAFORGE_AUTH_URL") || SB_URL + "/functions/v1/ai-auth/ai";
const KILO_BASE = "https://ai-gateway.kilo.ai/api/v1";
const POLLINATIONS_BASE = "https://text.pollinations.ai/v1";
const MAX_JSON_BYTES = 2_000_000;
const MAX_ARTICLE_CHARS = 300_000;
const ALLOWED_PLATFORMS = new Set(["wechat","xiaohongshu","douyin","weibo","baijiahao","zhihu","toutiao","other"]);
const METRICS: Record<string,string> = {
  impressions:"次",views:"次",reads:"次",readers:"人",likes:"次",comments:"条",
  shares:"次",sharers:"人",saves:"次",followers:"人",profile_visits:"次",clicks:"次"
};
const METRIC_ALIASES: Record<string,string> = {
  "阅读量":"reads","阅读人数":"readers","播放量":"views","播放次数":"views",
  "曝光量":"impressions","曝光次数":"impressions","点赞":"likes","点赞数":"likes",
  "评论":"comments","评论数":"comments","分享":"shares","分享数":"shares",
  "分享人数":"sharers","收藏":"saves","收藏数":"saves","粉丝":"followers",
  "粉丝数":"followers","主页访问":"profile_visits","主页访问量":"profile_visits","点击":"clicks","点击量":"clicks"
};
const PLATFORM_PROFILES = [
  {id:"wechat",label:"微信公众号",format:"长篇公众号文章",structure:"标题候选、摘要、导语、清晰小标题、完整正文、结尾和来源列表。",style:"信息密度高、逻辑完整；避免夸张标题和空洞分段。"},
  {id:"xiaohongshu",label:"小红书",format:"图文笔记与卡片脚本",structure:"封面标题、开头钩子、短段落正文、5至8页图卡脚本、互动问题和话题标签。",style:"具体、易读、有场景感；避免虚假体验和无依据种草。"},
  {id:"douyin",label:"抖音",format:"图文/短视频内容包",structure:"开场钩子、分镜或图卡序列、画面说明、字幕/旁白、发布配文和话题标签。",style:"节奏清楚、开头直接；不制造误导性悬念。"},
  {id:"weibo",label:"微博",format:"短内容与话题",structure:"主文案、补充信息点、话题标签和来源链接。",style:"简洁、重点突出；不要把未经核实的传闻写成事实。"},
  {id:"baijiahao",label:"百度百家号",format:"资讯/观点文章",structure:"标题候选、导语、分段正文、背景说明、结论和来源列表。",style:"事实与评论分开，避免重复堆砌关键词。"},
  {id:"zhihu",label:"知乎",format:"问答式深度内容",structure:"明确问题、结论摘要、分层论证、案例/证据、限制条件和参考来源。",style:"重视论证和反例，不以个人权威替代证据。"},
  {id:"toutiao",label:"今日头条",format:"资讯/解读文章",structure:"标题候选、导语、分段正文、背景和来源说明。",style:"易读、结构清晰，避免标题党和无来源数字。"}
];
const INTEGRATIONS = [
  {id:"wechat",label:"微信公众号",connector_status:"direct_api_connector_needs_redeployment",authorization:"AppID/AppSecret 服务端加密；不收集微信密码。",publish:"草稿与发布流程有独立适配器，但新托管 API 尚未接入，暂不可用。",notes:"迁移完成前不要连接或发布。"},
  {id:"douyin",label:"抖音",connector_status:"oauth_connector_needs_redeployment",authorization:"官方 OAuth 用户授权；不收集抖音密码。",publish:"图文投稿需官方权限、逐次确认和审核状态回查；新托管 API 尚未接入。",notes:"迁移完成前不要连接或发布。"},
  {id:"xiaohongshu",label:"小红书",connector_status:"not_implemented",authorization:"官方开放平台 OAuth；当前公开 API 尚未确认笔记发布能力。",publish:"人工发布/导出。",notes:"未接入自动发布。"},
  {id:"weibo",label:"微博",connector_status:"not_implemented",authorization:"官方 OAuth / API 服务需开发者认证和服务开通。",publish:"权限和配额待核实。",notes:"未接入。"},
  {id:"zhihu",label:"知乎",connector_status:"not_implemented",authorization:"官方 OAuth 2.0。",publish:"未确认文章发布 API。",notes:"未接入。"},
  {id:"toutiao",label:"今日头条",connector_status:"not_implemented",authorization:"关联账号授权；已核方案限短视频。",publish:"不支持头条文章发布。",notes:"未接入。"},
  {id:"baijiahao",label:"百度百家号",connector_status:"not_implemented",authorization:"尚未核实足够权威的官方 API。",publish:"人工发布/导出。",notes:"未接入。"}
];

function json(data: any,status: number=200,origin: string="") {
  const headers: Record<string,string>={"content-type":"application/json; charset=utf-8","cache-control":"no-store"};
  if(origin && ["https://xiaokai-useful-box.us.ci","https://schvinkk.github.io"].includes(origin)) {
    headers["access-control-allow-origin"]=origin; headers.vary="Origin";
  }
  return new Response(JSON.stringify(data),{status,headers});
}
function text(value: unknown,max: number=5000){return String(value??"").trim().slice(0,max);}
function asArray(value: unknown): any[]{return Array.isArray(value)?value:[];}
function csvList(value: unknown): string[]{return String(value||"").split(/[,，、\n]/).map(x=>x.trim()).filter(Boolean);}
function clamp(n: unknown,min: number,max: number): number{return Math.max(min,Math.min(max,Number.isFinite(Number(n))?Number(n):min));}
async function sha256(value: unknown): Promise<string>{
  const bytes=new TextEncoder().encode(String(value));
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  return [...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,"0")).join("");
}
function restUrl(table: string,params: Record<string,unknown>={}): URL{
  const url=new URL(SB_URL+"/rest/v1/"+table);
  for(const [key,value] of Object.entries(params)) if(value!==undefined&&value!==null) url.searchParams.set(key,String(value));
  return url;
}
async function db(table: string,method: string,accountId: number,params: Record<string,unknown>={},body: any=null,prefer: string="return=representation"): Promise<any>{
  const scopedParams=method==="POST"?params:{account_id:"eq."+accountId,...params};
  const url=restUrl(table,scopedParams);
  const headers: Record<string,string>={apikey:SERVICE_KEY,authorization:"Bearer "+SERVICE_KEY,accept:"application/json"};
  if(body!==null) headers["content-type"]="application/json";
  if(prefer) headers.prefer=prefer;
  const response=await fetch(url,{method,headers,body:body===null?undefined:JSON.stringify(body),signal:AbortSignal.timeout(25000)});
  const raw=await response.text();
  let data=null; try{data=raw?JSON.parse(raw):null;}catch{}
  if(!response.ok) throw new Error("database_"+method.toLowerCase()+"_"+table+"_"+response.status);
  return data;
}
const list=(table: string,accountId: number,params: Record<string,unknown>={}): Promise<any>=>db(table,"GET",accountId,{select:"*",order:"created_at.desc",...params});
const insert=(table: string,accountId: number,rows: any,params: Record<string,unknown>={},prefer: string="return=representation"): Promise<any>=>{
  const payload=Array.isArray(rows)?rows.map(row=>({...row,account_id:accountId})):{...rows,account_id:accountId};
  return db(table,"POST",accountId,params,payload,prefer);
};
const patch=(table: string,accountId: number,params: Record<string,unknown>,body: any): Promise<any>=>db(table,"PATCH",accountId,params,body);
const remove=(table: string,accountId: number,params: Record<string,unknown>): Promise<any>=>db(table,"DELETE",accountId,params,null,"return=representation");
async function one(table: string,accountId: number,id: string,select: string="*"): Promise<any|null>{
  const rows=await db(table,"GET",accountId,{id:"eq."+id,select,limit:"1"});
  return asArray(rows)[0]||null;
}
async function authenticate(request: Request): Promise<{id:number;identity:any}|null>{
  if(!SERVICE_KEY) throw new Error("server_configuration_missing");
  const authorization=request.headers.get("authorization")||"";
  if(!authorization.startsWith("Bearer ")) return null;
  const response=await fetch(AUTH_BASE+"/auth/me",{headers:{authorization},signal:AbortSignal.timeout(10000)});
  if(!response.ok) return null;
  const identity=await response.json().catch(()=>null);
  const id=Number(identity?.id??identity?.user_id);
  return Number.isSafeInteger(id)&&id>0?{id,identity}:null;
}
async function readJson(request: Request,max: number=MAX_JSON_BYTES): Promise<Record<string,any>>{
  const raw=await request.text();
  if(!raw) return {};
  if(new TextEncoder().encode(raw).byteLength>max) throw new Error("请求体为空或超过大小限制");
  const value=JSON.parse(raw);
  if(!value||typeof value!=="object"||Array.isArray(value)) throw new Error("请求 JSON 必须是对象");
  return value;
}
function isSafeFeedUrl(raw: string): boolean{
  let u; try{u=new URL(raw);}catch{return false;}
  if(!["http:","https:"].includes(u.protocol)||u.username||u.password||!u.hostname) return false;
  const h=u.hostname.toLowerCase();
  if(h==="localhost"||h.endsWith(".localhost")||h.endsWith(".local")||h.endsWith(".internal")||
    h==="metadata.google.internal"||h==="169.254.169.254"||h==="::1"||h==="0.0.0.0"||
    /^127\./.test(h)||/^10\./.test(h)||/^192\.168\./.test(h)||/^172\.(1[6-9]|2\d|3[01])\./.test(h)) return false;
  return true;
}
function canonicalUrl(raw: string): string{
  try{
    const u=new URL(raw); for(const key of [...u.searchParams.keys()]){
      if(/^utm_/i.test(key)||["fbclid","gclid","mc_cid","mc_eid","ref","spm"].includes(key.toLowerCase())) u.searchParams.delete(key);
    }
    u.hash=""; if(u.pathname.length>1)u.pathname=u.pathname.replace(/\/+$/,"");
    return u.toString();
  }catch{return String(raw||"").slice(0,2048);}
}
function decodeXml(value: string): string{
  return String(value||"").replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g,"$1")
    .replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&quot;/g,'"')
    .replace(/&apos;/g,"'").replace(/&amp;/g,"&").replace(/&#(\d+);/g,(_,n)=>String.fromCodePoint(Number(n)))
    .replace(/<[^>]+>/g," ").replace(/\s+/g," ").trim();
}
function tagValue(block: string,name: string): string{
  const re=new RegExp("<"+name+"\\b[^>]*>([\\s\\S]*?)</"+name+"\\s*>","i");
  const match=block.match(re); return match?decodeXml(match[1]):"";
}
function parseFeed(xml: string,source: any): any[]{
  const isAtom=/<feed[\s>]/i.test(xml);
  const blocks=isAtom?[...xml.matchAll(/<entry\b[\s\S]*?<\/entry>/gi)].map(x=>x[0]):
    [...xml.matchAll(/<item\b[\s\S]*?<\/item>/gi)].map(x=>x[0]);
  const out=[];
  for(const block of blocks.slice(0,200)){
    const title=tagValue(block,"title"); if(!title)continue;
    let url="";
    if(isAtom){const m=block.match(/<link\b[^>]*href=["']([^"']+)["'][^>]*>/i);url=m?m[1]:"";}
    else url=tagValue(block,"link")||tagValue(block,"guid");
    if(!url||!/^https?:\/\//i.test(url))continue;
    const summary=tagValue(block,isAtom?"summary":"description")||tagValue(block,"content:encoded");
    const author=tagValue(block,isAtom?"name":"author")||tagValue(block,"dc:creator");
    const published=tagValue(block,"published")||tagValue(block,"updated")||tagValue(block,"pubDate")||tagValue(block,"dc:date");
    const stamp=published?new Date(published):null;
    out.push({title:title.slice(0,500),url:url.slice(0,2048),canonical_url:canonicalUrl(url),
      summary:summary.slice(0,10000),author:author.slice(0,300),
      published_at:stamp&&!Number.isNaN(stamp.getTime())?stamp.toISOString():null,
      fetched_at:new Date().toISOString(),content_hash:""});
  }
  return out;
}
function tokenize(value: string): string[]{
  const textValue=String(value||"").toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]/g," ");
  return [...new Set(textValue.split(/\s+/).filter(x=>x.length>1))];
}
function titleSimilarity(a: string,b: string): number{
  const aa=tokenize(a),bb=tokenize(b);if(!aa.length||!bb.length)return 0;
  const set=new Set(bb);const overlap=aa.filter(x=>set.has(x)).length;
  return overlap/Math.max(1,new Set([...aa,...bb]).size);
}
function markdownEscape(v: unknown): string{return String(v||"").replace(/\\/g,"\\\\").replace(/\|/g,"\\|").replace(/\n/g," ");}
function toBriefMarkdown(brief: any): string{
  const lines=["# "+brief.title,"","**选题角度：** "+brief.suggested_angle,
    "**规则排序分：** "+brief.rule_score+"/100（不是流量预测）",
    "**证据状态：** "+brief.evidence_status,"","## 来源证据",""];
  for(const [i,s] of brief.sources.entries()){
    lines.push("### "+(i+1)+". "+markdownEscape(s.title),"- 来源："+markdownEscape(s.source_name),
      "- 发布时间："+markdownEscape(s.published_at||"未知"),"- 原文："+s.url,
      "- RSS 摘要（可能不完整）："+markdownEscape(s.summary||"无摘要"),"");
  }
  lines.push("## 发布前核查清单","",...brief.verification_checklist.map((x: string)=>"- [ ] "+x),
    "","## 限制与注意事项","",...brief.limitations.map((x: string)=>"- "+x),"","---","MediaForge Research Brief · Source-grounded draft");
  return lines.join("\n")+"\n";
}
async function getTopicBrief(accountId: number,topicId: string): Promise<any|null>{
  const topics=await db("mf_topic_candidates","GET",accountId,{id:"eq."+topicId,select:"*",limit:"1"});
  const topic=asArray(topics)[0];if(!topic)return null;
  const evidence=await db("mf_topic_evidence","GET",accountId,{topic_candidate_id:"eq."+topicId,select:"content_item_id"});
  const ids=asArray(evidence).map(x=>x.content_item_id);
  let items=[];
  if(ids.length){
    const inValue="in.("+ids.map(x=>x).join(",")+")";
    items=asArray(await db("mf_content_items","GET",accountId,{id:inValue,select:"id,title,url,summary,author,published_at,primary_source_id"}));
  }
  const sourceIds=[...new Set(items.map(x=>x.primary_source_id).filter(Boolean))];
  const sourceMap: Record<string,string>={};
  if(sourceIds.length){
    const rows=asArray(await db("mf_sources","GET",accountId,{id:"in.("+sourceIds.join(",")+")",select:"id,name"}));
    for(const row of rows)sourceMap[row.id]=row.name;
  }
  const sources=items.map(item=>({...item,source_name:sourceMap[item.primary_source_id]||"未知来源"}));
  const count=new Set(sources.map(x=>x.primary_source_id).filter(Boolean)).size;
  return {
    topic_id:topic.id,title:topic.title,suggested_angle:topic.suggested_angle,rule_score:topic.score,
    score_breakdown:topic.score_breakdown||{},evidence_status:count<=1?"单一来源：不能视为交叉验证":count+" 个来源出现相似内容：仍需逐条核对原文",
    source_count:count,evidence_count:sources.length,sources,
    verification_checklist:["打开每个来源的原始页面，确认标题、发布时间和上下文。","涉及数字、价格、版本、性能或日期时，找到官方公告或一手资料。","对比不同来源是否独立，避免多个网站转载同一篇稿件被误认为独立证据。","查找反例、限制条件和后续更正，记录仍无法确认的内容。","写作时区分已证实事实、合理推断和个人观点。"],
    limitations:["候选分数是规则排序，不是阅读量、热度或流量预测。","标题相似聚类不等于事实核验；转载内容可能共享同一上游来源。","RSS 摘要可能不完整，必须阅读原文后再引用或作事实判断。"],
    generated_at:new Date().toISOString()
  };
}
async function aiChat(systemPrompt: string,userPrompt: string,opts: {temperature?:number;max_tokens?:number;timeout_ms?:number}={}): Promise<{content:string;provider:string}>{
  const messages=[{role:"system",content:systemPrompt},{role:"user",content:userPrompt}];
  const providers=[
    {id:"kilo",base:KILO_BASE,models:["kilo-auto/free","openrouter/free","nvidia/nemotron-3.5-lightning:free"]},
    {id:"pollinations",base:POLLINATIONS_BASE,models:["openai","searchgpt"]}
  ];
  const errors=[];
  for(const provider of providers){
    for(const model of provider.models){
      try{
        const headers: Record<string,string>={"content-type":"application/json","accept":"application/json"};
        if(provider.id==="kilo"){headers["http-referer"]="https://kilo.ai/";headers["x-title"]="DSH MediaForge";}
        const response=await fetch(provider.base+"/chat/completions",{method:"POST",headers,
          body:JSON.stringify({model,messages,temperature:opts.temperature??0.4,max_tokens:opts.max_tokens??3500}),
          signal:AbortSignal.timeout(opts.timeout_ms??90000)});
        if(response.status===429||response.status===402){errors.push(provider.id+" limited");break;}
        if(!response.ok){errors.push(provider.id+" HTTP "+response.status);continue;}
        const data=await response.json();
        const content=data?.choices?.[0]?.message?.content;
        if(typeof content==="string"&&content.trim())return {content:content.trim(),provider:provider.id};
      }catch{errors.push(provider.id+" unavailable");break;}
    }
  }
  throw new Error("免费 AI 通道暂时不可用："+errors.join("；"));
}
function csvEscape(value: unknown): string{const s=String(value??"");return /[\",\n]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;}
function normalizeAnalytics(raw: any[]): Array<Record<string,any>>{
  if(!Array.isArray(raw)||!raw.length||raw.length>500)throw new Error("records 必须是 1–500 条记录");
  return raw.map((item,i)=>{
    const platform=text(item.platform,32).toLowerCase(),date=text(item.date??item.published_date,10);
    const input=text(item.metric??item.metric_name,40).toLowerCase(),metric=METRIC_ALIASES[input]||input;
    const value=Number(item.value??item.metric_value);
    if(!ALLOWED_PLATFORMS.has(platform)||!/^\d{4}-\d{2}-\d{2}$/.test(date)||!METRICS[metric]||!Number.isFinite(value)||value<0)
      throw new Error("analytics.records["+i+"] 无效");
    const row: Record<string,any>={platform,account_label:text(item.account_label??item.account,128),published_date:date,
      post_id:text(item.post_id,256),post_title:text(item.post_title??item.title,500),metric_name:metric,
      metric_value:value,metric_unit:text(item.unit||METRICS[metric],24),source:text(item.source||"manual_import",128),
      notes:text(item.notes,1000)};
    return row;
  });
}
function performanceReport(records: any[]): any{
  const groups=new Map();
  for(const r of records){
    const key=[r.platform,r.metric_name,r.metric_unit].join("|");
    if(!groups.has(key))groups.set(key,{platform:r.platform,metric_name:r.metric_name,metric_unit:r.metric_unit,records:[],total:0});
    const g=groups.get(key);g.records.push(r);g.total+=Number(r.metric_value);
  }
  return {groups:[...groups.values()].map(g=>({...g,records_count:g.records.length,total:Number(g.total.toFixed(4))})),
    notice:"分析仅基于已导入观测数据；不会跨平台、跨指标或跨单位混算。"};
}
async function handle(request: Request): Promise<Response>{
  const origin=request.headers.get("origin")||"";
  if(request.method==="OPTIONS"){
    const headers: Record<string,string> = {
      "access-control-allow-methods":"GET,POST,PUT,PATCH,DELETE,OPTIONS",
      "access-control-allow-headers":"authorization,content-type",
      "cache-control":"no-store",
      "vary":"Origin"
    };
    if(["https://xiaokai-useful-box.us.ci","https://schvinkk.github.io"].includes(origin)){
      headers["access-control-allow-origin"]=origin;
    }
    return new Response(null,{status:204,headers});
  }
  const url=new URL(request.url),route=url.searchParams.get("route")||"";
  if(!route.startsWith("/api/"))return json({error:"route_not_found"},404,origin);
  if(route==="/api/health"&&request.method==="GET")return json({ok:true,name:"DSH MediaForge",version:"cloudflare-supabase-mvp",stage:"hosted_mvp"},200,origin);
  const account=await authenticate(request).catch(()=>null);
  if(route==="/api/auth/status"&&request.method==="GET")return json({required:true,authenticated:Boolean(account)},200,origin);
  if(!account)return json({error:"请先登录小K的小匣子主站账号，然后重新打开 MediaForge。"},401,origin);
  const accountId=account.id;
  try{
    if(request.method==="GET"){
      if(route==="/api/auth/status")return json({required:true,authenticated:true},200,origin);
      if(route==="/api/sources")return json({sources:await list("mf_sources",accountId,{select:"*",order:"created_at.desc"})},200,origin);
      if(route==="/api/sources/export-opml"){
        const sources=asArray(await list("mf_sources",accountId,{select:"name,url,enabled",order:"created_at.asc"}));
        const opml='<?xml version="1.0" encoding="UTF-8"?>\n<opml version="2.0"><head><title>MediaForge Sources</title></head><body><outline text="MediaForge">'+
          sources.map(x=>'<outline text="'+String(x.name).replace(/&/g,"&amp;").replace(/"/g,"&quot;")+'" title="'+String(x.name).replace(/&/g,"&amp;").replace(/"/g,"&quot;")+'" type="rss" xmlUrl="'+String(x.url).replace(/&/g,"&amp;").replace(/"/g,"&quot;")+'"/>').join("")+
          "</outline></body></opml>";
        return new Response(opml,{headers:{"content-type":"text/x-opml; charset=utf-8","content-disposition":"attachment; filename=mediaforge-sources.opml","cache-control":"no-store"}});
      }
      if(route==="/api/profile"){
        const rows=asArray(await list("mf_creator_profiles",accountId,{select:"*",limit:"1"}));
        return json({profile:rows[0]||{niche:"",audience:"",tone:"",keywords:[],excluded_keywords:[]}},200,origin);
      }
      if(route==="/api/topics"){
        const status=url.searchParams.get("status");
        const params: Record<string,unknown>={select:"*",order:"score.desc,created_at.desc",limit:"100"};
        if(status)params.status="eq."+status;
        return json({topics:await list("mf_topic_candidates",accountId,params)},200,origin);
      }
      if(route==="/api/items"){
        const query=text(url.searchParams.get("q"),200).toLowerCase(),limit=clamp(url.searchParams.get("limit")||30,1,100);
        const rows=asArray(await list("mf_content_items",accountId,{select:"*",order:"published_at.desc.nullslast,fetched_at.desc",limit:String(limit)}));
        const filtered=query?rows.filter(x=>(x.title+" "+x.summary).toLowerCase().includes(query)):rows;
        return json({items:filtered,count:filtered.length},200,origin);
      }
      if(route==="/api/dashboard/summary"){
        const [sources,items,articles,drafts,topics]=await Promise.all([
          list("mf_sources",accountId,{select:"id"}),list("mf_content_items",accountId,{select:"id"}),
          list("mf_creator_articles",accountId,{select:"id"}),list("mf_drafts",accountId,{select:"id"}),
          list("mf_topic_candidates",accountId,{select:"id,status"})]);
        return json({source_count:asArray(sources).length,item_count:asArray(items).length,
          article_count:asArray(articles).length,draft_count:asArray(drafts).length,
          topic_count:asArray(topics).length,open_topics:asArray(topics).filter(x=>x.status==="suggested").length},200,origin);
      }
      if(route==="/api/articles")return json({articles:await list("mf_creator_articles",accountId,{select:"id,title,source_url,platform,character_count,imported_at",order:"imported_at.desc"})},200,origin);
      if(route==="/api/articles/export"){
        const articles=asArray(await list("mf_creator_articles",accountId,{select:"*",order:"imported_at.desc",limit:"100"}));
        const format=url.searchParams.get("format")||"json";
        if(format==="markdown"){
          return new Response(articles.map(x=>"# "+x.title+"\n\n"+x.content_text).join("\n\n---\n\n"),{headers:{"content-type":"text/markdown; charset=utf-8","content-disposition":"attachment; filename=mediaforge-articles.md"}});
        }
        return json({articles:articles.map(x=>({title:x.title,source_url:x.source_url,platform:x.platform,content:x.content_text}))},200,origin);
      }
      if(route==="/api/analytics"){
        const rows=asArray(await list("mf_creator_analytics",accountId,{select:"*",order:"published_date.desc",limit:"500"}));
        const platformFilter=url.searchParams.get("platform")||"";
        const accountFilter=url.searchParams.get("account_label")||"";
        const startDate=url.searchParams.get("start_date")||"";
        const endDate=url.searchParams.get("end_date")||"";
        const filtered=rows.filter((x:any)=>(!platformFilter||x.platform===platformFilter)&&
          (!accountFilter||x.account_label===accountFilter)&&
          (!startDate||x.published_date>=startDate)&&(!endDate||x.published_date<=endDate));
        return json({records:filtered.slice(0,clamp(url.searchParams.get("limit")||200,1,500)),count:filtered.length},200,origin);
      }
      if(route==="/api/analytics/performance"){
        const rows=asArray(await list("mf_creator_analytics",accountId,{select:"*",order:"published_date.desc",limit:"500"}));
        const platformFilter=url.searchParams.get("platform")||"";
        const accountFilter=url.searchParams.get("account_label")||"";
        const startDate=url.searchParams.get("start_date")||"";
        const endDate=url.searchParams.get("end_date")||"";
        const filtered=rows.filter((x:any)=>(!platformFilter||x.platform===platformFilter)&&
          (!accountFilter||x.account_label===accountFilter)&&
          (!startDate||x.published_date>=startDate)&&(!endDate||x.published_date<=endDate));
        return json({...performanceReport(filtered),filters:Object.fromEntries(["platform","account_label","start_date","end_date"].map(k=>[k,url.searchParams.get(k)]))},200,origin);
      }
      if(route==="/api/calendar"){
        const rows=asArray(await list("mf_calendar_entries",accountId,{select:"*",order:"scheduled_at.asc",limit:"500"}));
        const startDate=url.searchParams.get("start_date")||"";
        const endDate=url.searchParams.get("end_date")||"";
        const platformFilter=url.searchParams.get("platform")||"";
        const statusFilter=url.searchParams.get("status")||"";
        const filtered=rows.filter((x:any)=>(!startDate||x.scheduled_at.slice(0,10)>=startDate)&&
          (!endDate||x.scheduled_at.slice(0,10)<=endDate)&&
          (!platformFilter||x.platform===platformFilter)&&(!statusFilter||x.status===statusFilter));
        return json({entries:filtered,count:filtered.length},200,origin);
      }
      if(route==="/api/calendar/export.ics"){
        const rows=asArray(await list("mf_calendar_entries",accountId,{select:"*",order:"scheduled_at.asc",limit:"500"}));
        const stamp=(x: string): string=>new Date(x).toISOString().replace(/[-:]/g,"").replace(/\.\d{3}/,"");
        const escape=(x: unknown): string=>String(x||"").replace(/\\/g,"\\\\").replace(/\n/g,"\\n").replace(/,/g,"\\,").replace(/;/g,"\\;");
        const body=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//DSH MediaForge//CN","CALSCALE:GREGORIAN"];
        for(const row of rows)body.push("BEGIN:VEVENT","UID:"+row.id+"@mediaforge","DTSTAMP:"+stamp(new Date().toISOString()),"DTSTART:"+stamp(row.scheduled_at),"SUMMARY:"+escape(row.title),"DESCRIPTION:"+escape(row.notes),"END:VEVENT");
        body.push("END:VCALENDAR");
        return new Response(body.join("\r\n")+"\r\n",{headers:{"content-type":"text/calendar; charset=utf-8","content-disposition":"attachment; filename=mediaforge-calendar.ics"}});
      }
      if(route==="/api/drafts")return json({drafts:await list("mf_drafts",accountId,{select:"*",order:"updated_at.desc"})},200,origin);
      if(route==="/api/profile/analysis"){
        const articles=asArray(await list("mf_creator_articles",accountId,{select:"content_text,platform",limit:"100"}));
        return json({analysis:analyzeStyle(articles)},200,origin);
      }
      if(route==="/api/ai/status")return json({configured:true,provider:"Kilo free-first with Pollinations fallback",credential_storage:"provider-side free tier",paid_relay:false},200,origin);
      if(route==="/api/platforms")return json({platforms:PLATFORM_PROFILES},200,origin);
      if(route==="/api/integrations")return json({integrations:INTEGRATIONS},200,origin);
      if(route==="/api/publishing/checklist"){
        const platform=url.searchParams.get("platform")||"";
        return json({platform,steps:["核对目标平台的当前官方投稿规则和账号权限。","确认标题、正文、图片、版权与来源。","预览后由账号所有者逐次确认发布。","提交后回查平台状态；审核中不等于已公开。"]},200,origin);
      }
      if(route==="/api/accounts"){
        const rows=asArray(await list("mf_connected_accounts",accountId,{select:"id,provider,platform_account_id,display_name,scopes,token_type,expires_at,connected_at,last_checked_at,revoked_at,status",order:"connected_at.desc"}));
        return json({accounts:rows},200,origin);
      }
      if(route==="/api/items")return json({items:[],count:0},200,origin);
      if(route.startsWith("/api/accounts/")&&route.endsWith("/wechat/analytics")){
        return json({available:false,records:[],notice:"公众号数据分析接口将在官方授权连接器迁移后开放；当前不会虚构指标。"},200,origin);
      }
      if(route.startsWith("/api/accounts/")&&route.endsWith("/wechat/drafts")){
        return json({drafts:[],notice:"公众号草稿箱 API 尚未迁移；当前没有读取或修改远端草稿。"},200,origin);
      }
      if(route.startsWith("/api/accounts/")&&route.endsWith("/publications")){
        const accountUuid=route.split("/")[3];
        const rows=await db("mf_publication_submissions","GET",accountId,{connected_account_id:"eq."+accountUuid,select:"id,provider,idempotency_key,content_hash,status,provider_item_id,provider_response,error_code,error_message,created_at,updated_at",order:"created_at.desc"});
        return json({publications:rows},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/revisions")){
        const id=route.split("/")[3];return json({revisions:await db("mf_draft_revisions","GET",accountId,{draft_id:"eq."+id,select:"*",order:"saved_at.desc",limit:"100"})},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/variants")){
        const id=route.split("/")[3];return json({variants:await db("mf_draft_variants","GET",accountId,{draft_id:"eq."+id,select:"*",order:"created_at.desc"})},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/export")){
        const id=route.split("/")[3],draft=await one("mf_drafts",accountId,id);
        return draft?new Response(draft.body_markdown,{headers:{"content-type":"text/markdown; charset=utf-8","content-disposition":"attachment; filename=mediaforge-draft.md"}}):json({error:"Draft not found"},404,origin);
      }
      if(route.startsWith("/api/drafts/")){
        const id=route.split("/")[3],draft=await one("mf_drafts",accountId,id);
        return draft?json({draft},200,origin):json({error:"Draft not found"},404,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief/analyses")){
        const id=route.split("/")[3];return json({analyses:await db("mf_research_analyses","GET",accountId,{topic_id:"eq."+id,select:"*",order:"created_at.desc"}),count:asArray(await db("mf_research_analyses","GET",accountId,{topic_id:"eq."+id,select:"id"})).length},200,origin);
      }
      if(route.startsWith("/api/research-analyses/")&&route.endsWith("/export.md")){
        const id=route.split("/")[3],record=await one("mf_research_analyses",accountId,id);
        return record?new Response(toBriefMarkdown(record.result),{headers:{"content-type":"text/markdown; charset=utf-8"}}):json({error:"Research analysis not found"},404,origin);
      }
      if(route.startsWith("/api/research-analyses/")){
        const id=route.split("/")[3],record=await one("mf_research_analyses",accountId,id);
        return record?json({record},200,origin):json({error:"Research analysis not found"},404,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief")){
        const id=route.split("/")[3],brief=await getTopicBrief(accountId,id);
        if(!brief)return json({error:"Topic not found"},404,origin);
        if(["md","markdown"].includes(url.searchParams.get("format")||""))return new Response(toBriefMarkdown(brief),{headers:{"content-type":"text/markdown; charset=utf-8"}});
        return json(brief,200,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief/analyses"))return json({analyses:[]},200,origin);
      if(route==="/api/items?")return json({items:[],count:0},200,origin);
    }
    if(request.method==="POST"){
      const body=await readJson(request);
      if(route==="/api/auth/login"||route==="/api/auth/logout")return json({error:"请使用主站账号登录；MediaForge 不再单独收集工作台密码。"},410,origin);
      if(route==="/api/sources"){
        const name=text(body.name,160),feedUrl=text(body.url,2048);
        if(!name||!isSafeFeedUrl(feedUrl))return json({error:"请输入有效的公开 HTTP(S) RSS/Atom 地址。"},400,origin);
        const existing=asArray(await db("mf_sources","GET",accountId,{url:"eq."+feedUrl,select:"id,account_id,url",limit:"1"}));
        if(existing.length)return json({source:existing[0],duplicate:true},200,origin);
        const rows=await insert("mf_sources",accountId,{name,url:feedUrl,kind:"rss",enabled:true});
        return json({source:asArray(rows)[0]},201,origin);
      }
      if(route==="/api/sources/import-opml"){
        const opml=text(body.opml,500000);const matches=[...opml.matchAll(/<outline\b([^>]*)>/gi)];
        const imported=[];
        for(const match of matches){
          const attrs=match[1],get=(name: string): string=>{const m=attrs.match(new RegExp(name+"=[\"']([^\"']+)[\"']","i"));return m?m[1]:"";};
          const feedUrl=get("xmlUrl"),name=get("title")||get("text")||feedUrl;
          if(!feedUrl||!isSafeFeedUrl(feedUrl))continue;
          const rows=await insert("mf_sources",accountId,{name:text(name,160),url:feedUrl,kind:"rss",enabled:true},{on_conflict:"account_id,url"},"resolution=ignore-duplicates,return=representation");
          imported.push(...asArray(rows));
        }
        return json({imported:imported.length,sources:imported},200,origin);
      }
      if(route==="/api/sources/sync"||/^\/api\/sources\/[^/]+\/sync$/.test(route)){
        const id=route==="/api/sources/sync"?null:route.split("/")[3];
        const sources=id?[await one("mf_sources",accountId,id)]:asArray(await list("mf_sources",accountId,{select:"*",enabled:"eq.true",limit:"100"}));
        let checked=0,inserted=0,errors=[];
        for(const source of sources.filter(Boolean)){
          if(!isSafeFeedUrl(source.url)){errors.push({source_id:source.id,error:"Source URL blocked"});continue;}
          checked++;
          try{
            const headers: Record<string,string>={"user-agent":"DSH MediaForge RSS reader/1.0","accept":"application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5"};
            if(source.etag)headers["if-none-match"]=source.etag;if(source.last_modified)headers["if-modified-since"]=source.last_modified;
            const response=await fetch(source.url,{headers,redirect:"follow",signal:AbortSignal.timeout(15000)});
            if(response.status===304){await patch("mf_sources",accountId,{id:"eq."+source.id},{last_fetched_at:new Date().toISOString(),last_error:null});continue;}
            if(!response.ok)throw new Error("RSS HTTP "+response.status);
            const xml=await response.text();if(xml.length>2_000_000)throw new Error("RSS feed exceeds 2 MB");
            const entries=parseFeed(xml,source);const saved=[];
            for(const entry of entries){
              entry.content_hash=await sha256(entry.canonical_url+"\n"+entry.title);
              const row=asArray(await insert("mf_content_items",accountId,{account_id:accountId,primary_source_id:source.id,...entry},
                {on_conflict:"account_id,canonical_url"},"resolution=ignore-duplicates,return=representation"))[0];
              let item=row;
              if(!item){
                const prior=asArray(await db("mf_content_items","GET",accountId,{canonical_url:"eq."+entry.canonical_url,select:"id",limit:"1"}))[0];
                item=prior;
              }
              if(item){
                const relation=await insert("mf_content_item_sources",accountId,{content_item_id:item.id,source_id:source.id,
                  title:entry.title,url:entry.url,summary:entry.summary,author:entry.author,published_at:entry.published_at,
                  fetched_at:new Date().toISOString(),content_hash:entry.content_hash},
                  {on_conflict:"account_id,content_item_id,source_id"},"resolution=ignore-duplicates,return=representation");
                if(asArray(relation).length)inserted++;
              }
            }
            await patch("mf_sources",accountId,{id:"eq."+source.id},{etag:response.headers.get("etag"),last_modified:response.headers.get("last-modified"),
              last_fetched_at:new Date().toISOString(),last_error:null});
          }catch(error){
            const message=String(error).slice(0,240);errors.push({source_id:source.id,error:message});
            await patch("mf_sources",accountId,{id:"eq."+source.id},{last_fetched_at:new Date().toISOString(),last_error:message});
          }
        }
        return json({checked,inserted,errors,status:errors.length?"partial":"ok"},200,origin);
      }
      if(route==="/api/topics/generate"){
        const [profileRows,items,existing]=await Promise.all([
          list("mf_creator_profiles",accountId,{select:"*",limit:"1"}),
          list("mf_content_items",accountId,{select:"*",order:"published_at.desc.nullslast,fetched_at.desc",limit:"300"}),
          list("mf_topic_candidates",accountId,{select:"content_item_id",limit:"1000"})
        ]);
        const profile=asArray(profileRows)[0]||{}, excluded=asArray(profile.excluded_keywords),keywords=[...asArray(profile.keywords),...csvList(profile.niche)];
        const seen=new Set(asArray(existing).map(x=>x.content_item_id)),clusters=[];
        for(const item of asArray(items)){
          const textValue=item.title+" "+item.summary;
          if(excluded.some(x=>x&&textValue.toLowerCase().includes(String(x).toLowerCase())))continue;
          let cluster=clusters.find(c=>titleSimilarity(c[0].title,item.title)>=0.48);
          if(cluster)cluster.push(item);else clusters.push([item]);
        }
        let created=0;
        for(const cluster of clusters){
          const primary=cluster[0];if(seen.has(primary.id))continue;
          const combined=cluster.map(x=>x.title+" "+x.summary).join(" ");
          const matched=keywords.filter(x=>x&&combined.toLowerCase().includes(String(x).toLowerCase()));
          const relevance=keywords.length?Math.round(100*new Set(matched).size/Math.max(1,new Set(keywords).size)):15;
          const latest=cluster.map(x=>new Date(x.published_at||x.fetched_at).getTime()).filter(Number.isFinite).sort((a,b)=>b-a)[0]||Date.now();
          const age=(Date.now()-latest)/3600000, freshness=age<=24?30:age<=168?20:5;
          const sourceIds=[...new Set(cluster.map(x=>x.primary_source_id).filter(Boolean))],sourceEvidence=Math.min(20,10+(sourceIds.length-1)*5);
          const completeness=cluster.some(x=>x.summary)?10:4,score=Math.round(relevance*.45+freshness*.25+sourceEvidence*.20+completeness*.10);
          const suggestedAngle="面向"+(profile.audience||"目标读者")+"，从"+(profile.niche||"你的内容方向")+"视角解读："+primary.title;
          const rationale="账号关键词匹配："+(matched.join("、")||"未命中已设置关键词")+"；时效分："+freshness+"/30；来源证据："+sourceIds.length+" 个来源；摘要完整度："+completeness+"/10。标题相似不等于事实交叉验证。";
          const rows=await insert("mf_topic_candidates",accountId,{content_item_id:primary.id,title:primary.title,suggested_angle:suggestedAngle,
            score,score_breakdown:{relevance,freshness,source_evidence:sourceEvidence,source_count:sourceIds.length,matched_keywords:matched},
            rationale,status:"suggested"},{on_conflict:"account_id,content_item_id"},"resolution=ignore-duplicates,return=representation");
          const topic=asArray(rows)[0];if(!topic)continue;created++;
          await insert("mf_topic_evidence",accountId,cluster.map(x=>({topic_candidate_id:topic.id,content_item_id:x.id})),
            {on_conflict:"account_id,topic_candidate_id,content_item_id"},"resolution=ignore-duplicates,return=minimal");
        }
        return json({generated:clusters.length,inserted:created,skipped_excluded:0,scoring:"transparent_cluster_rules_v2",
          notice:"基于标题相似度聚类与关键词/时效排序；分数不是流量预测，类似报道不等于独立事实核验。"},200,origin);
      }
      if(route==="/api/profile/analyze"){
        const [profileRows,articles]=await Promise.all([
          list("mf_creator_profiles",accountId,{select:"*",limit:"1"}),
          list("mf_creator_articles",accountId,{select:"title,content_text,platform",order:"imported_at.desc",limit:"20"})
        ]);
        const p=asArray(profileRows)[0]||{},samples=asArray(articles);
        if(!samples.length)return json({analysis:{sample_count:0,notice:"尚未导入历史文章。"}},200,origin);
        const prompt="根据创作者主动导入的文章样本，给出可编辑的账号画像建议。只输出 JSON 对象，字段 niche,audience,tone,keywords,excluded_keywords,reasoning。不要推断敏感身份或 demographics；不确定处明确标注。\n当前画像："+JSON.stringify(p)+"\n文章样本："+JSON.stringify(samples.map(x=>({title:x.title,text:x.content_text.slice(0,4000),platform:x.platform}))).slice(0,24000);
        const result=await aiChat("你是谨慎的创作者编辑顾问，不编造文章没有支持的事实。",prompt,{max_tokens:1800});
        let suggestion={};try{suggestion=JSON.parse(result.content.replace(/^\x60\x60\x60(?:json)?/,"").replace(/\x60\x60\x60$/,""));}catch{suggestion={raw:result.content};}
        return json({analysis:{sample_count:samples.length,provider:result.provider,suggestion,notice:"AI 建议需人工确认，不会自动覆盖账号画像。"}},200,origin);
      }
      if(route==="/api/drafts/generate"){
        const topicId=body.topic_id||null;let brief=null;
        if(topicId)brief=await getTopicBrief(accountId,topicId);
        if(topicId&&!brief)return json({error:"Topic not found"},404,origin);
        const profileRows=await list("mf_creator_profiles",accountId,{select:"*",limit:"1"}),profile=asArray(profileRows)[0]||{};
        const prompt="为创作者生成可编辑的 Markdown 文章草稿。只依据研究简报提供的来源信息，不编造数字、日期、排名、引用或阅读量。RSS 摘要是片段而非证据；不确定信息标记 [待核实]，在正文附近保留来源 URL。不得声称相似报道已独立验证事实。\n账号画像："+JSON.stringify(profile)+"\n研究简报："+JSON.stringify(brief||body).slice(0,22000);
        const result=await aiChat("你是谨慎的编辑研究与写作助理。先给出标题，再写正文 Markdown。",prompt,{max_tokens:4500});
        const title=(result.content.split("\n").find(x=>x.trim()&&!x.startsWith("#"))||"MediaForge 创作草稿").replace(/^#+\s*/,"").slice(0,300);
        const rows=await insert("mf_drafts",accountId,{topic_id:topicId,title,body_markdown:result.content,model:result.provider,status:"draft"});
        const draft=asArray(rows)[0];return json({draft,provider:result.provider,notice:"草稿已保存；不会自动发布。"},201,origin);
      }
      if(route==="/api/articles/import"){
        const incoming=asArray(body.articles);if(!incoming.length||incoming.length>20)return json({error:"一次可导入 1–20 篇文章。"},400,origin);
        let total=0,inserted=0;
        for(const item of incoming){
          const title=text(item.title,300),content=text(item.content??item.content_text,MAX_ARTICLE_CHARS);
          if(!title||!content)return json({error:"每篇文章都必须包含标题和正文。"},400,origin);
          total+=content.length;if(total>1_000_000)return json({error:"单批文章总字数不能超过 1,000,000。"},400,origin);
          const hash=await sha256(content);
          const rows=await insert("mf_creator_articles",accountId,{title,source_url:text(item.source_url,2048),
            platform:text(item.platform,50),content_text:content,content_hash:hash,character_count:content.length},
            {on_conflict:"account_id,content_hash"},"resolution=ignore-duplicates,return=representation");
          inserted+=asArray(rows).length;
        }
        return json({received:incoming.length,inserted,duplicates:incoming.length-inserted,analysis:analyzeStyle(await list("mf_creator_articles",accountId,{select:"content_text,platform",limit:"100"}))},200,origin);
      }
      if(route==="/api/analytics/import"){
        const records=normalizeAnalytics(body.records);let inserted=0;
        for(const item of records){
          const typedItem: Record<string,any> = item;
          typedItem.record_hash=await sha256(JSON.stringify(typedItem));
          const rows=await insert("mf_creator_analytics",accountId,item,{on_conflict:"account_id,record_hash"},"resolution=ignore-duplicates,return=representation");
          inserted+=asArray(rows).length;
        }
        return json({received:records.length,inserted,duplicates:records.length-inserted},200,origin);
      }
      if(route==="/api/calendar"){
        const entry={title:text(body.title,300),scheduled_at:new Date(body.scheduled_at).toISOString(),timezone:text(body.timezone||"UTC",80),
          platform:text(body.platform,40),status:body.status||"planned",notes:text(body.notes,3000),topic_id:body.topic_id||null,draft_id:body.draft_id||null};
        if(!entry.title||Number.isNaN(Date.parse(entry.scheduled_at)))return json({error:"Calendar title and valid scheduled_at are required"},400,origin);
        const rows=await insert("mf_calendar_entries",accountId,entry);return json({entry:asArray(rows)[0]},201,origin);
      }
      if(route==="/api/content/diagnose"){
        const title=text(body.title,300),content=text(body.content,300000),platform=text(body.platform,40);
        const findings=[];
        if(!title)findings.push({level:"warning",code:"missing_title",message:"尚未填写作品标题。"});
        if(content.length<100)findings.push({level:"warning",code:"short_body",message:"正文较短；请确认信息是否完整。"});
        if(/保证|百分之百|稳赚|必然|全网第一|史上最强/.test(title+" "+content))findings.push({level:"warning",code:"overclaim",message:"发现绝对化或保证性表达，请核实并降低夸大程度。"});
        if(/\d+(?:\.\d+)?\s*(?:%|万|亿|元|美元|倍)/.test(content))findings.push({level:"review",code:"numeric_claims",message:"正文含数字或指标，请逐项添加可核验来源。"});
        if(/据说|网传|内部消息|有人说/.test(content))findings.push({level:"review",code:"uncited_claim",message:"发现传闻型表达，请寻找原始来源或明确标注未证实。"});
        return json({platform,findings,summary:{checked_chars:content.length,findings:findings.length},
          notice:"这是规则提示，不是平台官方审核，也不等于事实核验。"},200,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief/analyze")){
        const topicId=route.split("/")[3],brief=await getTopicBrief(accountId,topicId);
        if(!brief)return json({error:"Topic not found"},404,origin);
        const prompt="分析以下编辑研究简报。把可由来源片段支持的主张、存在冲突的主张、待核实问题、反例方向分开。每条保留来源 URL，不把 RSS 摘要当作事实证明。输出 JSON 对象 claims,conflicts,unknowns,follow_up_questions。\n"+JSON.stringify(brief).slice(0,18000);
        const result=await aiChat("你是谨慎的研究编辑；不推测、不编造、不把转载视为独立验证。",prompt,{max_tokens:3500});
        let analysis;try{analysis=JSON.parse(result.content.replace(/^\x60\x60\x60(?:json)?/,"").replace(/\x60\x60\x60$/,""));}catch{analysis={raw:result.content};}
        const rows=await insert("mf_research_analyses",accountId,{topic_id:topicId,model:result.provider,
          source_observation_count:brief.evidence_count,claim_count:asArray(analysis.claims).length,result:analysis});
        const record=asArray(rows)[0];return json({record:{...record,result:analysis},provider:result.provider},201,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/variants")){
        const draftId=route.split("/")[3],draft=await one("mf_drafts",accountId,draftId);
        if(!draft)return json({error:"Draft not found"},404,origin);
        const platform=text(body.platform,40),profile=PLATFORM_PROFILES.find(x=>x.id===platform);
        if(!profile)return json({error:"Unsupported platform"},400,origin);
        const result=await aiChat("你是平台内容编辑。不要编造事实；保留来源链接；按平台阅读方式改写，不自动发布。",
          "将以下文章改写为 "+profile.label+" 版本。格式："+profile.structure+" 风格："+profile.style+"\n\n"+draft.body_markdown,
          {max_tokens:3500});
        const rows=await insert("mf_draft_variants",accountId,{draft_id:draftId,platform,body_markdown:result.content,model:result.provider});
        return json({variant:asArray(rows)[0],provider:result.provider},201,origin);
      }
      if(route.startsWith("/api/accounts/")||route.startsWith("/api/wechat/")||route.startsWith("/api/douyin/")){
        return json({error:"该平台授权/发布连接器尚未完成 Supabase 迁移；没有执行发布，也不会收集平台密码。"},501,origin);
      }
      return json({error:"API endpoint not yet ported to the Cloudflare/Supabase runtime",route},501,origin);
    }
    if(request.method==="PUT"){
      const body=await readJson(request);
      if(route==="/api/profile"){
        const row={niche:text(body.niche,500),audience:text(body.audience,500),tone:text(body.tone,500),
          keywords:csvList(body.keywords),excluded_keywords:csvList(body.excluded_keywords),updated_at:new Date().toISOString()};
        const rows=await insert("mf_creator_profiles",accountId,row,{on_conflict:"account_id"},"resolution=merge-duplicates,return=representation");
        return json({profile:asArray(rows)[0]||row},200,origin);
      }
      if(route.startsWith("/api/sources/")){
        const id=route.split("/")[3],enabled=body.enabled;
        if(typeof enabled!=="boolean")return json({error:"enabled must be boolean"},400,origin);
        const rows=await patch("mf_sources",accountId,{id:"eq."+id},{enabled});
        return asArray(rows).length?json({source:rows[0]},200,origin):json({error:"Source not found"},404,origin);
      }
      if(route.startsWith("/api/topics/")){
        const id=route.split("/")[3],status=text(body.status,30);
        if(!["suggested","saved","in_progress","done","dismissed"].includes(status))return json({error:"Unsupported topic status"},400,origin);
        const rows=await patch("mf_topic_candidates",accountId,{id:"eq."+id},{status});
        return asArray(rows).length?json({topic:rows[0]},200,origin):json({error:"Topic not found"},404,origin);
      }
      if(route.startsWith("/api/drafts/")){
        const id=route.split("/")[3],draft=await one("mf_drafts",accountId,id);
        if(!draft)return json({error:"Draft not found"},404,origin);
        await insert("mf_draft_revisions",accountId,{draft_id:id,title:draft.title,body_markdown:draft.body_markdown});
        const rows=await patch("mf_drafts",accountId,{id:"eq."+id},{title:text(body.title,300),body_markdown:text(body.body_markdown,300000),updated_at:new Date().toISOString()});
        return json({draft:asArray(rows)[0],notice:"旧版本已保存在修订历史中。"},200,origin);
      }
      if(route.startsWith("/api/calendar/")){
        const id=route.split("/")[3],fields: Record<string,any> = {};
        for(const key of ["title","scheduled_at","timezone","platform","status","notes","topic_id","draft_id"])if(body[key]!==undefined)fields[key]=body[key];
        fields.updated_at=new Date().toISOString();
        const rows=await patch("mf_calendar_entries",accountId,{id:"eq."+id},fields);
        return asArray(rows).length?json({entry:rows[0]},200,origin):json({error:"Calendar entry not found"},404,origin);
      }
    }
    if(request.method==="DELETE"){
      if(route.startsWith("/api/calendar/")){
        const id=route.split("/")[3],rows=await remove("mf_calendar_entries",accountId,{id:"eq."+id});
        return asArray(rows).length?json({deleted:true,entry_id:id},200,origin):json({error:"Calendar entry not found"},404,origin);
      }
      if(route.startsWith("/api/accounts/")){
        const id=route.split("/")[3],rows=await patch("mf_connected_accounts",accountId,{id:"eq."+id},{status:"revoked",revoked_at:new Date().toISOString(),access_token_ciphertext:"",refresh_token_ciphertext:null});
        return asArray(rows).length?json({revoked:true,account_id:id,notice:"本地令牌已清除；如平台提供远端撤销接口，仍需在平台侧撤销。"},200,origin):json({error:"Connected account not found"},404,origin);
      }
      if(route.startsWith("/api/sources/")){
        const id=route.split("/")[3],rows=await remove("mf_sources",accountId,{id:"eq."+id});
        return asArray(rows).length?json({deleted:true},200,origin):json({error:"Source not found"},404,origin);
      }
      if(route.startsWith("/api/topics/")){
        const id=route.split("/")[3],rows=await remove("mf_topic_candidates",accountId,{id:"eq."+id});
        return asArray(rows).length?json({deleted:true},200,origin):json({error:"Topic not found"},404,origin);
      }
      if(route.startsWith("/api/drafts/")){
        const id=route.split("/")[3],rows=await remove("mf_drafts",accountId,{id:"eq."+id});
        return asArray(rows).length?json({deleted:true},200,origin):json({error:"Draft not found"},404,origin);
      }
    }
    return json({error:"method_not_allowed"},405,origin);
  }catch(error){
    const message=String(error||"").slice(0,240);
    return json({error:message.includes("免费 AI 通道")?message:"MediaForge 请求处理失败，请重试或检查输入。",details:message},500,origin);
  }
}
function analyzeStyle(articles: any[]): any{
  const rows=asArray(articles),texts=rows.map(x=>String(x.content_text||""));
  const lengths=texts.map(x=>x.length),count=texts.length;
  const paragraphs=texts.flatMap(x=>x.split(/\n\s*\n+/).map(p=>p.trim()).filter(Boolean));
  const mean=(a: number[]): number=>a.length?Math.round(a.reduce((x:number,y:number)=>x+y,0)/a.length):0;
  const cta=["欢迎留言","评论区","告诉我","你怎么看","欢迎讨论","记得关注","点赞","收藏","转发","分享给"];
  return {sample_count:count,article_count:count,total_chars:lengths.reduce((a,b)=>a+b,0),
    length:{count,min:lengths.length?Math.min(...lengths):0,median:mean(lengths),average:mean(lengths),max:lengths.length?Math.max(...lengths):0},
    paragraph_count:paragraphs.length,avg_paragraph_chars:mean(paragraphs.map(x=>x.length)),
    cta_signals:cta.filter(x=>texts.join("\n").includes(x)),platforms:[...new Set(rows.map(x=>x.platform).filter(Boolean))],
    notice:"这是基于作者主动导入样本的可复算描述性指标，不推断身份、人口属性或写作质量。"};
}
Deno.serve(handle);
