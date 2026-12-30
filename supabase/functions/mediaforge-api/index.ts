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
  {id:"wechat",label:"微信公众号",connector_status:"direct_api_connector_implemented",authorization:"AppID/AppSecret 服务端加密；不收集微信密码。",publish:"托管 API 支持草稿创建、用户确认后提交发布、状态查询与 Data Cube 分析；受公众号主体和接口权限限制。",notes:"需配置有效 AppID/AppSecret 并满足微信账号认证、IP 白名单和接口权限。"},
  {id:"douyin",label:"抖音",connector_status:"official_oauth_and_image_text_connector_implemented",authorization:"官方 OAuth 用户授权；不收集抖音密码。",publish:"托管 API 支持图文投稿，逐次确认、幂等提交；视频发布和数据分析未实现。",notes:"需配置抖音 Client Key/Secret、HTTPS 回调和已获批的 video.create 权限。"},
  {id:"xiaohongshu",label:"小红书",connector_status:"not_implemented",authorization:"官方开放平台 OAuth；当前公开 API 尚未确认笔记发布能力。",publish:"人工发布/导出。",notes:"未接入自动发布。"},
  {id:"weibo",label:"微博",connector_status:"not_implemented",authorization:"官方 OAuth / API 服务需开发者认证和服务开通。",publish:"权限和配额待核实。",notes:"未接入。"},
  {id:"zhihu",label:"知乎",connector_status:"not_implemented",authorization:"官方 OAuth 2.0。",publish:"未确认文章发布 API。",notes:"未接入。"},
  {id:"toutiao",label:"今日头条",connector_status:"not_implemented",authorization:"关联账号授权；已核方案限短视频。",publish:"不支持头条文章发布。",notes:"未接入。"},
  {id:"baijiahao",label:"百度百家号",connector_status:"not_implemented",authorization:"尚未核实足够权威的官方 API。",publish:"人工发布/导出。",notes:"未接入。"}
];


type SourceTemplate = {id:string;name:string;url:string;category:string;desc:string};
const SOURCE_TEMPLATES: SourceTemplate[] = [
  {id:"tmtpost",name:"钛媒体",url:"https://www.tmtpost.com/rss.xml",category:"科技与商业",desc:"科技产业、公司与商业模式解读"},
  {id:"geekpark",name:"极客公园",url:"https://www.geekpark.net/rss",category:"科技与商业",desc:"科技产品、创业与数字生活"},
  {id:"huxiu",name:"虎嗅",url:"https://www.huxiu.com/rss/0.xml",category:"科技与商业",desc:"商业科技评论与趋势"},
  {id:"ifanr",name:"爱范儿",url:"https://www.ifanr.com/feed",category:"科技与商业",desc:"消费科技与新品"},
  {id:"ithome",name:"IT之家",url:"https://www.ithome.com/rss/",category:"科技与商业",desc:"科技行业快讯"},
  {id:"solidot",name:"Solidot 奇客",url:"https://www.solidot.org/index.rss",category:"科技与商业",desc:"科技新闻聚合与趣闻"},
  {id:"sspai",name:"少数派",url:"https://sspai.com/feed",category:"产品与创作",desc:"效率工具、数字生活与创作"},
  {id:"woshipm",name:"人人都是产品经理",url:"https://www.woshipm.com/feed",category:"产品与创作",desc:"产品方法、运营与用户研究"},
  {id:"oschina",name:"开源中国",url:"https://www.oschina.net/news/rss",category:"产品与创作",desc:"开源与软件开发资讯"},
  {id:"juejin",name:"掘金",url:"https://juejin.cn/rss",category:"产品与创作",desc:"开发者社区技术文章"},
  {id:"infoq",name:"InfoQ",url:"https://feed.infoq.com/",category:"产品与创作",desc:"软件架构与工程技术"},
  {id:"ruanyifeng",name:"阮一峰的网络日志",url:"https://www.ruanyifeng.com/blog/atom.xml",category:"开发与技术",desc:"每周科技动态与编程随笔"},
  {id:"hnrss",name:"Hacker News",url:"https://hnrss.org/frontpage",category:"开发与技术",desc:"黑客新闻首页热帖"},
  {id:"githubblog",name:"GitHub Blog",url:"https://github.blog/feed/",category:"开发与技术",desc:"GitHub 官方产品与工程博客"},
  {id:"csstricks",name:"CSS-Tricks",url:"https://css-tricks.com/feed/",category:"开发与技术",desc:"前端与 CSS 实践"},
  {id:"smashing",name:"Smashing Magazine",url:"https://www.smashingmagazine.com/feed/",category:"开发与技术",desc:"Web 设计与前端"},
  {id:"techcrunch",name:"TechCrunch",url:"https://techcrunch.com/feed/",category:"国际视野",desc:"全球科技创业与投资"},
  {id:"theverge",name:"The Verge",url:"https://www.theverge.com/rss/index.xml",category:"国际视野",desc:"全球科技与数码"},
  {id:"wired",name:"WIRED",url:"https://www.wired.com/feed/rss",category:"国际视野",desc:"科技、商业与文化"},
  {id:"mittr",name:"MIT Technology Review",url:"https://www.technologyreview.com/feed/",category:"国际视野",desc:"MIT 科技评论"},
  {id:"ars",name:"Ars Technica",url:"https://feeds.arstechnica.com/arstechnica/index",category:"国际视野",desc:"深度科技分析与评论"},
  {id:"sciencedaily",name:"ScienceDaily",url:"https://www.sciencedaily.com/rss/top/science.xml",category:"国际视野",desc:"科学研究进展"},
  {id:"marketwatch",name:"MarketWatch",url:"https://feeds.content.dowjones.io/public/rss/mw_topstories",category:"财经与职场",desc:"全球市场与商业头条"},
  {id:"cnbc_business",name:"CNBC Business",url:"https://www.cnbc.com/id/10001147/device/rss/rss.html",category:"财经与职场",desc:"商业、公司与宏观经济"},
  {id:"fortune",name:"Fortune",url:"https://fortune.com/feed/",category:"财经与职场",desc:"商业趋势、领导力与职场"},
  {id:"fastcompany",name:"Fast Company",url:"https://www.fastcompany.com/rss",category:"财经与职场",desc:"创新、设计、职场与创业"},
  {id:"insidehighered",name:"Inside Higher Ed",url:"https://www.insidehighered.com/rss.xml",category:"教育与健康",desc:"高等教育新闻与观点"},
  {id:"neurosciencenews",name:"Neuroscience News",url:"https://neurosciencenews.com/feed/",category:"教育与健康",desc:"脑科学、学习与心理学研究"},
  {id:"npr_health",name:"NPR Health",url:"https://feeds.npr.org/1128/rss.xml",category:"教育与健康",desc:"公共健康与医学科普"},
  {id:"who",name:"WHO News",url:"https://www.who.int/rss-feeds/news-english.xml",category:"教育与健康",desc:"世界卫生组织官方新闻"},
  {id:"nature",name:"Nature",url:"https://www.nature.com/nature.rss",category:"教育与健康",desc:"自然科研要闻与论文亮点"},
  {id:"thekitchn",name:"The Kitchn",url:"https://www.thekitchn.com/main.rss",category:"生活方式与亲子",desc:"家常料理、厨房与饮食灵感"},
  {id:"bonappetit",name:"Bon Appétit",url:"https://www.bonappetit.com/feed/rss",category:"生活方式与亲子",desc:"美食文化、食谱与探店"},
  {id:"nomadicmatt",name:"Nomadic Matt",url:"https://www.nomadicmatt.com/travel-blog/feed/",category:"生活方式与亲子",desc:"旅行攻略与目的地见闻"},
  {id:"tinybuddha",name:"Tiny Buddha",url:"https://tinybuddha.com/feed/",category:"生活方式与亲子",desc:"情绪成长与生活感悟"},
  {id:"fatherly",name:"Fatherly",url:"https://www.fatherly.com/rss",category:"生活方式与亲子",desc:"育儿、亲子关系与家庭生活"},
  {id:"motherly",name:"Motherly",url:"https://mother.ly/feed/",category:"生活方式与亲子",desc:"妈妈视角的育儿与生活"},
  {id:"artofmanliness",name:"The Art of Manliness",url:"https://www.artofmanliness.com/feed/",category:"生活方式与亲子",desc:"自我成长、习惯与生活技能"},
  {id:"variety",name:"Variety",url:"https://variety.com/feed/",category:"影视娱乐与体育",desc:"影视产业、票房与娱乐商业"},
  {id:"hollywoodreporter",name:"The Hollywood Reporter",url:"https://www.hollywoodreporter.com/feed/",category:"影视娱乐与体育",desc:"好莱坞影视与评论"},
  {id:"indiewire",name:"IndieWire",url:"https://www.indiewire.com/feed/",category:"影视娱乐与体育",desc:"电影、剧集与独立影像"},
  {id:"espn",name:"ESPN",url:"https://www.espn.com/espn/rss/news",category:"影视娱乐与体育",desc:"体育赛事与热点"},
  {id:"dezeen",name:"Dezeen",url:"https://www.dezeen.com/feed/",category:"设计·数码·汽车",desc:"建筑与设计"},
  {id:"designboom",name:"designboom",url:"https://www.designboom.com/feed/",category:"设计·数码·汽车",desc:"工业设计与创意"},
  {id:"9to5mac",name:"9to5Mac",url:"https://9to5mac.com/feed/",category:"设计·数码·汽车",desc:"苹果生态与消费数码"},
  {id:"androidcentral",name:"Android Central",url:"https://www.androidcentral.com/feeds.xml",category:"设计·数码·汽车",desc:"安卓设备与智能硬件评测"},
  {id:"petapixel",name:"PetaPixel",url:"https://petapixel.com/feed/",category:"设计·数码·汽车",desc:"摄影技巧、器材与视觉文化"},
  {id:"dpreview",name:"DPReview",url:"https://www.dpreview.com/feed/",category:"设计·数码·汽车",desc:"相机评测与摄影资讯"},
  {id:"electrek",name:"Electrek",url:"https://electrek.co/feed/",category:"设计·数码·汽车",desc:"电动车、新能源与出行"},
  {id:"insideevs",name:"InsideEVs",url:"https://insideevs.com/rss/articles/all/",category:"设计·数码·汽车",desc:"电动汽车与汽车产业"},
  {id:"motor1",name:"Motor1",url:"https://www.motor1.com/rss/news/all/",category:"设计·数码·汽车",desc:"新车发布与汽车文化"},
];
function sourceTemplateCatalog(){
  const categories: Array<{name:string;items:Array<{id:string;name:string;url:string;desc:string;category:string}>}> = [];
  const index: Record<string, {name:string;items:Array<{id:string;name:string;url:string;desc:string;category:string}>}> = {};
  for(const item of SOURCE_TEMPLATES){
    if(!index[item.category]){ index[item.category] = {name:item.category,items:[]}; categories.push(index[item.category]); }
    index[item.category].items.push({id:item.id,name:item.name,url:item.url,desc:item.desc,category:item.category});
  }
  return {categories,count:SOURCE_TEMPLATES.length};
}
const CHECKLIST_COMMON_STEPS = [
  "核对标题、正文中的事实、数字、日期、价格和版本信息；不确定内容先删除或明确标注。",
  "逐条打开来源原文，确认引用上下文、发布时间和来源独立性；保留必要的出处说明。",
  "确认图片、字体、音乐、商标和转载内容具有可用授权；删除未经许可的素材。",
  "检查是否包含个人隐私、联系方式、内部资料或不应公开的信息。",
  "检查标题与正文一致，不使用无法证明的绝对化、保证性或误导性表述。",
  "在目标平台的发布预览中检查排版、换行、链接、图片顺序、封面裁切和移动端可读性。",
  "确认账号、可见范围、定时设置、原创/转载声明及平台要求的内容标识。",
  "发布后回到平台页面确认实际状态；保存作品链接和平台返回的作品标识。"
];
const CHECKLIST_PLATFORM: Record<string,{label:string;steps:string[]}> = {
  wechat:{label:"微信公众号",steps:["检查公众号标题、摘要、封面图和正文首屏在微信移动端预览中的效果。","确认正文图片已按公众号编辑器要求上传，图片清晰且顺序正确。","区分保存草稿、提交发布任务和实际发布成功；以公众号后台状态为准。"]},
  xiaohongshu:{label:"小红书",steps:["逐页检查图卡文字是否清晰、字号是否适合手机阅读，首图能否准确概括内容。","确认笔记标题、正文、地点/商品信息和话题标签真实且彼此一致。","避免把未实际体验的内容写成亲测、测评或个人经历。"]},
  douyin:{label:"抖音",steps:["逐张检查图文图片顺序、清晰度、封面效果及配文与图片的一致性。","确认作品可见范围和账号选择；提交后注意区分审核中与公开可见。","在抖音创作者中心核对最终作品状态，不把提交受理当作审核通过。"]},
  weibo:{label:"微博",steps:["检查主文案是否完整，话题标签是否准确，外链是否可正常打开。","确认转述的实时消息、数字和截图有可追溯来源。"]},
  baijiahao:{label:"百度百家号",steps:["检查标题、导语、正文层级和封面是否匹配，避免关键词堆砌。","核对引用、转载和图片来源，按平台要求填写原创或转载声明。"]},
  zhihu:{label:"知乎",steps:["确认开头直接回答问题，论证、案例、数据和个人观点清楚区分。","检查参考资料是否能支持对应论点，补充必要的限制条件与反例。","避免无关引流、重复营销或把未经验证的经验包装成普遍结论。"]},
  toutiao:{label:"今日头条",steps:["检查标题、导语、封面和正文是否准确对应，避免夸张标题党。","确认图片和引用素材来源，核对平台对内容类型及发布权限的要求。"]}
};
function buildChecklistMarkdown(platform: string): string | null {
  const profile = CHECKLIST_PLATFORM[platform];
  if(!profile) return null;
  const steps = [...CHECKLIST_COMMON_STEPS, ...profile.steps];
  return ["# " + profile.label + "发布前检查清单","",
    "> 这是人工发布辅助清单，不代表平台官方审核规则，也不会代替平台预览、权限检查或发布状态确认。","",
    ...steps.map(step=>"- [ ] " + step),"","---","DSH MediaForge · Manual Publishing Checklist",""].join("\n");
}
const COMPOSE_PROMPTS: Record<string,string> = {
  polish: "你是一名专业中文编辑。请在不改变事实、观点和来源链接的前提下，润色下面的草稿：语言更流畅、逻辑更清晰、段落更紧凑。直接输出润色后的完整 Markdown 正文。",
  shorten: "请把下面的草稿精简到原文约 60% 的长度，保留核心观点、关键事实与来源链接，删除重复和空话。直接输出精简后的完整 Markdown 正文。",
  expand: "请把下面的草稿扩写得更充实：补充解释、例子或过渡句，但不得编造新的事实、数据或引用。直接输出扩写后的完整 Markdown 正文。",
  outline: "请把下面的草稿重排为清晰的大纲结构（使用二级/三级标题与要点列表），保留关键事实和来源链接。直接输出重排后的完整 Markdown 正文。",
  hook: "请为下面的草稿写 3 个更有吸引力的开头段落（每个 80-150 字），分别采用：反常识切入、数据/事实切入、读者痛点切入。直接输出 Markdown，不要输出 JSON，每个版本用三级标题分隔。"
};
const TITLES_PROMPT = "你是资深新媒体标题编辑。根据提供的草稿内容，给出 {count} 个候选标题。\n要求：每个标题不超过 30 个汉字；覆盖不同角度（数字型/悬念型/干货型/共鸣型/对比型）；不夸大、不做标题党、不编造草稿中没有的事实。\n只输出 JSON 数组，例如 [\"标题一\", \"标题二\"]，不要输出其他文字。";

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
const DEFAULT_ORDER: Record<string,string> = {
  mf_creator_profiles: "updated_at.desc",
  mf_connected_accounts: "updated_at.desc",
};
const list=(table: string,accountId: number,params: Record<string,unknown>={}): Promise<any>=>{
  const merged: Record<string,unknown> = {select:"*",...params};
  if (merged.order === undefined && DEFAULT_ORDER[table]) merged.order = DEFAULT_ORDER[table];
  return db(table,"GET",accountId,merged);
};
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

const TOKEN_AAD = new TextEncoder().encode("dsh-mediaforge:account-token:v1");
let mediaforgeTokenKeyCache: CryptoKey | null = null;
function encodeBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}
function decodeBase64Url(value: string): Uint8Array {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized + "=".repeat((4 - normalized.length % 4) % 4);
  return Uint8Array.from(atob(padded), ch => ch.charCodeAt(0));
}
async function mediaforgeTokenKey(): Promise<CryptoKey> {
  if (mediaforgeTokenKeyCache) return mediaforgeTokenKeyCache;
  const response = await fetch(SB_URL + "/rest/v1/rpc/get_mediaforge_token_encryption_key", {
    method: "POST",
    headers: { apikey: SERVICE_KEY, authorization: "Bearer " + SERVICE_KEY, "content-type": "application/json" },
    body: "{}",
    signal: AbortSignal.timeout(10000)
  });
  if (!response.ok) throw new Error("mediaforge_token_vault_unavailable");
  const encoded = await response.json().catch(() => null);
  if (typeof encoded !== "string") throw new Error("mediaforge_token_vault_unavailable");
  const raw = decodeBase64Url(encoded);
  if (raw.length !== 32) throw new Error("mediaforge_token_vault_key_invalid");
  mediaforgeTokenKeyCache = await crypto.subtle.importKey("raw", new Uint8Array(raw), { name: "AES-GCM" }, false, ["encrypt", "decrypt"]);
  return mediaforgeTokenKeyCache;
}
async function encryptProviderSecret(value: string): Promise<string> {
  if (!value) throw new Error("credential_empty");
  const key = await mediaforgeTokenKey();
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const cipher = new Uint8Array(await crypto.subtle.encrypt(
    { name: "AES-GCM", iv: nonce, additionalData: TOKEN_AAD }, key, new TextEncoder().encode(value)
  ));
  const packed = new Uint8Array(nonce.length + cipher.length);
  packed.set(nonce, 0); packed.set(cipher, nonce.length);
  return "v1." + encodeBase64Url(packed);
}
async function decryptProviderSecret(envelope: string): Promise<string> {
  if (!envelope || !envelope.startsWith("v1.")) throw new Error("credential_ciphertext_invalid");
  const packed = decodeBase64Url(envelope.slice(3));
  if (packed.length < 29) throw new Error("credential_ciphertext_invalid");
  const key = await mediaforgeTokenKey();
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: packed.slice(0, 12), additionalData: TOKEN_AAD },
    key, packed.slice(12)
  );
  return new TextDecoder().decode(plain);
}
async function tokenVaultConfigured(): Promise<boolean> {
  try {
    const probe = "dsh-mediaforge-vault-health";
    const encrypted = await encryptProviderSecret(probe);
    return (await decryptProviderSecret(encrypted)) === probe;
  } catch (error) {
    const message = String(error || "unknown").slice(0, 120);
    console.error("mediaforge_vault_health_check_failed", message);
    return false;
  }
}
async function dbGlobal(table: string, method: string, params: Record<string,unknown> = {}, body: any = null, prefer: string = "return=representation"): Promise<any> {
  const url = restUrl(table, params);
  const headers: Record<string,string> = { apikey: SERVICE_KEY, authorization: "Bearer " + SERVICE_KEY, accept: "application/json" };
  if (body !== null) headers["content-type"] = "application/json";
  if (prefer) headers.prefer = prefer;
  const response = await fetch(url, { method, headers, body: body === null ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(15000) });
  const raw = await response.text();
  let data: any = null; try { data = raw ? JSON.parse(raw) : null; } catch {}
  if (!response.ok) throw new Error("database_global_" + method.toLowerCase() + "_" + response.status);
  return data;
}
async function getConnectedAccount(accountId: number, connectedId: string): Promise<any|null> {
  const rows = asArray(await list("mf_connected_accounts", accountId, { id: "eq." + connectedId, select: "*", limit: "1" }));
  return rows[0] || null;
}
async function upsertConnectedAccount(accountId: number, provider: string, platformId: string, displayName: string, scopes: string[], accessToken: string, refreshToken: string|null, expiresAt: string|null): Promise<any> {
  const rows = await insert("mf_connected_accounts", accountId, {
    provider, platform_account_id: platformId, display_name: text(displayName, 200),
    scopes: [...new Set(scopes)], access_token_ciphertext: await encryptProviderSecret(accessToken),
    refresh_token_ciphertext: refreshToken ? await encryptProviderSecret(refreshToken) : null,
    token_type: "Bearer", expires_at: expiresAt, status: "connected", revoked_at: null,
    last_checked_at: new Date().toISOString()
  }, { on_conflict: "account_id,provider,platform_account_id" }, "resolution=merge-duplicates,return=representation");
  const row = asArray(rows)[0];
  if (!row?.id) throw new Error("connected_account_save_failed");
  return row;
}
async function getConnectedTokens(accountId: number, connectedId: string): Promise<any|null> {
  const account = await getConnectedAccount(accountId, connectedId);
  if (!account || account.status !== "connected" || !account.access_token_ciphertext) return null;
  return {
    access_token: await decryptProviderSecret(account.access_token_ciphertext),
    refresh_token: account.refresh_token_ciphertext ? await decryptProviderSecret(account.refresh_token_ciphertext) : null
  };
}
async function updateConnectedTokens(accountId: number, connectedId: string, accessToken: string, refreshToken: string|null, expiresAt: string|null): Promise<any> {
  const current = await getConnectedAccount(accountId, connectedId);
  if (!current) throw new Error("connected_account_not_found");
  const patchBody: Record<string,any> = {
    access_token_ciphertext: await encryptProviderSecret(accessToken),
    expires_at: expiresAt, status: "connected", revoked_at: null, last_checked_at: new Date().toISOString()
  };
  if (refreshToken) patchBody.refresh_token_ciphertext = await encryptProviderSecret(refreshToken);
  const rows = await patch("mf_connected_accounts", accountId, { id: "eq." + connectedId }, patchBody);
  if (!asArray(rows).length) throw new Error("connected_account_update_failed");
  return asArray(rows)[0];
}
async function saveProviderCredential(accountId: number, connectedId: string, name: string, value: string): Promise<void> {
  await insert("mf_provider_credentials", accountId, {
    connected_account_id: connectedId, credential_name: name, encrypted_value: await encryptProviderSecret(value),
    updated_at: new Date().toISOString()
  }, { on_conflict: "account_id,connected_account_id,credential_name" }, "resolution=merge-duplicates,return=minimal");
}
async function getProviderCredential(accountId: number, connectedId: string, name: string): Promise<string|null> {
  const rows = asArray(await db("mf_provider_credentials", "GET", accountId, {
    connected_account_id: "eq." + connectedId, credential_name: "eq." + name, select: "encrypted_value", limit: "1"
  }));
  return rows[0]?.encrypted_value ? await decryptProviderSecret(rows[0].encrypted_value) : null;
}
async function deleteProviderCredentials(accountId: number, connectedId: string): Promise<void> {
  await remove("mf_provider_credentials", accountId, { connected_account_id: "eq." + connectedId });
}
async function getDouyinConfig(): Promise<any> {
  const clientKey = Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_KEY") || "";
  const clientSecret = Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_SECRET") || "";
  const redirectUri = Deno.env.get("MEDIAFORGE_DOUYIN_REDIRECT_URI") || "";
  if (!clientKey || !clientSecret || !redirectUri) throw new Error("douyin_app_not_configured");
  const parsed = new URL(redirectUri);
  if (parsed.protocol !== "https:" || parsed.pathname !== "/mediaforge/oauth/douyin/callback" || parsed.search || parsed.hash || parsed.username || parsed.password) {
    throw new Error("douyin_redirect_uri_invalid");
  }
  const scopes = [...new Set((Deno.env.get("MEDIAFORGE_DOUYIN_SCOPES") || "user_info").split(",").map(x => x.trim()).filter(Boolean))];
  if (!scopes.length || scopes.some(x => !["user_info", "video.create"].includes(x))) throw new Error("douyin_scopes_invalid");
  return { clientKey, clientSecret, redirectUri, scopes };
}
async function douyinRequest(url: string, payload: Record<string,any>, mode: "json"|"form" = "json", headersExtra: Record<string,string> = {}): Promise<any> {
  const headers: Record<string,string> = { ...headersExtra };
  let body: BodyInit;
  if (mode === "form") {
    headers["content-type"] = "application/x-www-form-urlencoded";
    body = new URLSearchParams(Object.entries(payload).map(([k,v]) => [k, String(v)]));
  } else {
    headers["content-type"] = "application/json";
    body = JSON.stringify(payload);
  }
  const response = await fetch(url, { method: "POST", headers, body, redirect: "manual", signal: AbortSignal.timeout(20000) });
  if (response.status >= 300 && response.status < 400) throw new Error("douyin_redirect_rejected");
  const data = await response.json().catch(() => null);
  if (!response.ok || !data || typeof data !== "object") throw new Error("douyin_http_" + response.status);
  const detail = data.data && typeof data.data === "object" ? data.data : {};
  const extra = data.extra && typeof data.extra === "object" ? data.extra : {};
  const errorCode = Number(detail.error_code || extra.error_code || 0);
  if (errorCode !== 0) throw Object.assign(new Error("douyin_api_error_" + errorCode), { providerCode: errorCode });
  return detail;
}
async function wechatRequest(path: string, payload: Record<string,any>, accessToken: string|null = null): Promise<any> {
  const allowed = new Set([
    "/cgi-bin/stable_token", "/cgi-bin/draft/add", "/cgi-bin/freepublish/submit", "/cgi-bin/freepublish/get",
    "/cgi-bin/material/add_material", "/cgi-bin/media/uploadimg",
    "/datacube/getarticleread", "/datacube/getarticleshare", "/datacube/getbizsummary", "/datacube/getarticletotaldetail"
  ]);
  if (!allowed.has(path)) throw new Error("wechat_endpoint_not_allowed");
  const target = new URL("https://api.weixin.qq.com" + path);
  if (accessToken) target.searchParams.set("access_token", accessToken);
  const response = await fetch(target, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload),
    redirect: "manual", signal: AbortSignal.timeout(20000)
  });
  if (response.status >= 300 && response.status < 400) throw new Error("wechat_redirect_rejected");
  const result = await response.json().catch(() => null);
  if (!response.ok || !result || typeof result !== "object") throw new Error("wechat_http_" + response.status);
  const code = Number(result.errcode || 0);
  if (code) throw Object.assign(new Error("wechat_api_error_" + code), { providerCode: code });
  return result;
}
async function wechatToken(accountId: number, connectedId: string): Promise<string> {
  const account = await getConnectedAccount(accountId, connectedId);
  if (!account || account.provider !== "wechat_official_account" || account.status !== "connected") throw new Error("wechat_account_not_found");
  const expiry = account.expires_at ? Date.parse(account.expires_at) : 0;
  if (account.access_token_ciphertext && expiry > Date.now() + 300000) return await decryptProviderSecret(account.access_token_ciphertext);
  const appSecret = await getProviderCredential(accountId, connectedId, "app_secret");
  if (!appSecret) throw new Error("wechat_app_secret_missing");
  const result = await wechatRequest("/cgi-bin/stable_token", {
    grant_type: "client_credential", appid: account.platform_account_id, secret: appSecret, force_refresh: false
  });
  if (typeof result.access_token !== "string" || !result.access_token) throw new Error("wechat_token_missing");
  const expiresIn = Math.max(300, Math.min(Number(result.expires_in) || 7200, 86400));
  await updateConnectedTokens(accountId, connectedId, result.access_token, null, new Date(Date.now() + expiresIn * 1000).toISOString());
  return result.access_token;
}
async function douyinToken(accountId: number, connectedId: string): Promise<any> {
  const account = await getConnectedAccount(accountId, connectedId);
  if (!account || account.provider !== "douyin" || account.status !== "connected") throw new Error("douyin_account_not_found");
  const tokens = await getConnectedTokens(accountId, connectedId);
  if (!tokens) throw new Error("douyin_token_missing");
  const expiry = account.expires_at ? Date.parse(account.expires_at) : 0;
  if (expiry > Date.now() + 300000) return { ...tokens, account };
  if (!tokens.refresh_token) {
    await patch("mf_connected_accounts", accountId, { id:"eq."+connectedId }, { status:"expired", last_checked_at:new Date().toISOString() });
    throw new Error("douyin_refresh_token_missing_reconnect_required");
  }
  const config = await getDouyinConfig();
  const refreshed = await douyinRequest("https://open.douyin.com/oauth/refresh_token/", {
    client_key: config.clientKey, grant_type: "refresh_token", refresh_token: tokens.refresh_token
  }, "form");
  if (typeof refreshed.access_token !== "string" || !refreshed.access_token) throw new Error("douyin_refresh_missing_token");
  const refresh = typeof refreshed.refresh_token === "string" && refreshed.refresh_token ? refreshed.refresh_token : tokens.refresh_token;
  const expiresIn = Math.max(0, Number(refreshed.expires_in) || 0);
  const expiresAt = expiresIn ? new Date(Date.now() + expiresIn * 1000).toISOString() : null;
  await updateConnectedTokens(accountId, connectedId, refreshed.access_token, refresh, expiresAt);
  return { access_token: refreshed.access_token, refresh_token: refresh, account };
}
async function saveUploadedMedia(accountId: number, connectedId: string, imageId: string, filename: string, contentType: string, digest: string): Promise<any> {
  const rows = await insert("mf_uploaded_media", accountId, {
    connected_account_id: connectedId, provider_image_id: imageId, filename: text(filename,255),
    content_type: text(contentType,100), sha256: digest
  }, { on_conflict: "account_id,connected_account_id,provider_image_id" }, "resolution=ignore-duplicates,return=representation");
  if (asArray(rows)[0]) return asArray(rows)[0];
  const existing = asArray(await db("mf_uploaded_media", "GET", accountId, {
    connected_account_id: "eq." + connectedId, provider_image_id: "eq." + imageId, select: "*", limit: "1"
  }));
  return existing[0] || null;
}
async function mediaOwned(accountId: number, connectedId: string, ids: string[], contentType?: string): Promise<boolean> {
  if (!ids.length || new Set(ids).size !== ids.length) return false;
  const rows = asArray(await db("mf_uploaded_media", "GET", accountId, {
    connected_account_id: "eq." + connectedId,
    ...(contentType ? { content_type: "eq." + contentType } : {}), select: "provider_image_id", limit: "500"
  }));
  const owned = new Set(rows.map(row => String(row.provider_image_id)));
  return ids.every(id => owned.has(id));
}
async function beginPublication(accountId: number, connectedId: string, provider: string, key: string, digest: string): Promise<{row:any,created:boolean}> {
  if (!key || key.length > 128 || !/^[a-f0-9]{64}$/.test(digest)) throw new Error("invalid_idempotency_request");
  const existing = asArray(await db("mf_publication_submissions", "GET", accountId, {
    connected_account_id: "eq." + connectedId, provider: "eq." + provider, idempotency_key: "eq." + key, select: "*", limit: "1"
  }))[0];
  if (existing) {
    if (existing.content_hash !== digest) throw new Error("idempotency_key_reused_for_different_content");
    return { row: existing, created: false };
  }
  try {
    const rows = await insert("mf_publication_submissions", accountId, {
      connected_account_id: connectedId, provider, idempotency_key: key, content_hash: digest,
      status: "submitting", provider_response: {}
    }, {}, "return=representation");
    return { row: asArray(rows)[0], created: true };
  } catch {
    const raced = asArray(await db("mf_publication_submissions", "GET", accountId, {
      connected_account_id: "eq." + connectedId, provider: "eq." + provider, idempotency_key: "eq." + key, select: "*", limit: "1"
    }))[0];
    if (!raced || raced.content_hash !== digest) throw new Error("idempotency_key_conflict");
    return { row: raced, created: false };
  }
}
async function updatePublication(accountId: number, connectedId: string, id: string, fields: Record<string,any>): Promise<any> {
  const rows = await patch("mf_publication_submissions", accountId, { id: "eq." + id, connected_account_id: "eq." + connectedId }, {
    ...fields, updated_at: new Date().toISOString()
  });
  return asArray(rows)[0] || null;
}
async function oauthCallback(request: Request, origin: string, url: URL): Promise<Response> {
  const state = url.searchParams.get("state") || "";
  const code = url.searchParams.get("code") || "";
  const providerError = url.searchParams.get("error") || "";
  if (!state || state.length > 128) return json({ error: "oauth_state_invalid" }, 400, origin);
  const config = await getDouyinConfig();
  const stateHash = await sha256(state);
  const now = new Date().toISOString();
  const transactions = asArray(await dbGlobal("mf_oauth_transactions", "GET", {
    state_hash: "eq." + stateHash, provider: "eq.douyin", consumed_at: "is.null",
    expires_at: "gte." + now, select: "*", limit: "1"
  }));
  const tx = transactions[0];
  if (!tx || tx.redirect_uri !== config.redirectUri) return json({ error: "oauth_state_expired_or_invalid" }, 400, origin);
  const consumed = asArray(await dbGlobal("mf_oauth_transactions", "PATCH", {
    state_hash: "eq." + stateHash, provider: "eq.douyin", consumed_at: "is.null"
  }, { consumed_at: now }));
  if (!consumed.length) return json({ error: "oauth_state_already_used" }, 400, origin);
  const publicBase = new URL(config.redirectUri).origin;
  if (providerError) return Response.redirect(publicBase + "/mediaforge/?douyin=cancelled", 303);
  if (!code || code.length > 2048) return json({ error: "oauth_code_invalid" }, 400, origin);
  const tokenData = await douyinRequest("https://open.douyin.com/oauth/access_token/", {
    client_key: config.clientKey, client_secret: config.clientSecret, code, grant_type: "authorization_code"
  }, "form");
  const accessToken = tokenData.access_token, openId = tokenData.open_id;
  if (typeof accessToken !== "string" || !accessToken || typeof openId !== "string" || !openId) throw new Error("douyin_oauth_identity_missing");
  const profile = await douyinRequest("https://open.douyin.com/oauth/userinfo/", { access_token: accessToken, open_id: openId });
  if (profile.open_id !== openId) throw new Error("douyin_oauth_identity_mismatch");
  const rawScopes = typeof tokenData.scope === "string" && tokenData.scope ? tokenData.scope.split(",").map((x:string)=>x.trim()).filter(Boolean) : config.scopes;
  const expiresIn = Math.max(0, Number(tokenData.expires_in) || 0);
  const expiresAt = expiresIn ? new Date(Date.now() + expiresIn * 1000).toISOString() : null;
  await upsertConnectedAccount(Number(tx.account_id), "douyin", openId, String(profile.nickname || openId), rawScopes, accessToken,
    typeof tokenData.refresh_token === "string" ? tokenData.refresh_token : null, expiresAt);
  return Response.redirect(publicBase + "/mediaforge/?douyin=connected", 303);
}


async function sha256Bytes(bytes: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new Uint8Array(bytes));
  return [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2,"0")).join("");
}
function escapeHtml(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function sanitizeWeChatHtml(input: string, uploadedImages: Set<string>): string {
  const allowed = new Set(["p","br","strong","b","em","i","u","s","h1","h2","h3","h4","h5","h6","blockquote","ul","ol","li","div","section","span","table","thead","tbody","tr","td","th","hr","pre","code","a","img"]);
  const blocked = new Set(["script","style","iframe","object","embed","form","svg","video","audio"]);
  const voidTags = new Set(["br","hr","img"]);
  const tokens = input.match(/<[^>]*>|[^<]+/g) || [];
  const stack: string[] = [];
  let output = "";
  for (const token of tokens) {
    if (!token.startsWith("<")) {
      if (!stack.length) output += escapeHtml(token);
      continue;
    }
    if (/^<!--/.test(token)) continue;
    const close = token.match(/^<\s*\/\s*([a-z0-9]+)\s*>$/i);
    const open = token.match(/^<\s*([a-z0-9]+)([\s\S]*?)\/?\s*>$/i);
    if (!close && !open) { if (!stack.length) output += escapeHtml(token); continue; }
    const tag = String((close || open)![1]).toLowerCase();
    if (blocked.has(tag)) {
      if (close) { const index = stack.lastIndexOf(tag); if (index >= 0) stack.splice(index, 1); }
      else stack.push(tag);
      continue;
    }
    if (stack.length || !allowed.has(tag)) continue;
    if (close) { if (!voidTags.has(tag)) output += "</" + tag + ">"; continue; }
    const attrsText = open![2] || "";
    const attrs: Record<string,string> = {};
    const attrPattern = /([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*("([^"]*)"|'([^']*)'|([^\s"'=<>]+))/g;
    let match: RegExpExecArray | null;
    while ((match = attrPattern.exec(attrsText)) !== null) {
      const name = match[1].toLowerCase();
      const value = match[2] ?? match[3] ?? match[4] ?? "";
      if (value.length > 256 || /[\r\n]/.test(value)) continue;
      if (tag === "a" && name === "href") {
        try { const u = new URL(value); if (u.protocol === "https:" && !u.username && !u.password) attrs.href = value; } catch {}
      } else if (tag === "img" && name === "src") {
        if (!uploadedImages.has(value)) throw new Error("公众号正文图片必须先通过 MediaForge 上传，不能引用外部图片。");
        attrs.src = value;
      } else if (["alt","title","width","height","align","colspan","rowspan","border"].includes(name)) {
        attrs[name] = value;
      }
    }
    if (tag === "img" && !attrs.src) throw new Error("公众号正文包含未上传或无效的图片。");
    const rendered = Object.entries(attrs).map(([k,v]) => " " + k + '="' + escapeHtml(v) + '"').join("");
    output += "<" + tag + rendered + ">";
  }
  if (stack.length) throw new Error("正文包含未闭合的危险 HTML 标签。");
  return output;
}
function imageSignature(bytes: Uint8Array, contentType: string): boolean {
  if (contentType === "image/jpeg") return bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff;
  if (contentType === "image/png") return bytes.length >= 8 && [137,80,78,71,13,10,26,10].every((v,i)=>bytes[i]===v);
  if (contentType === "image/webp") return bytes.length >= 12 && String.fromCharCode(...bytes.slice(0,4)) === "RIFF" && String.fromCharCode(...bytes.slice(8,12)) === "WEBP";
  return false;
}
function safeUploadFilename(request: Request): string {
  let name = request.headers.get("x-file-name") || "image";
  try { name = decodeURIComponent(name); } catch {}
  return name.split(/[\\/]/).pop()!.replace(/[^A-Za-z0-9._-]/g, "_").slice(0,120) || "image";
}
async function uploadWeChatMedia(accountId: number, connectedId: string, request: Request, kind: "cover"|"inline"): Promise<any> {
  const contentType = (request.headers.get("content-type") || "").split(";")[0].toLowerCase();
  const max = kind === "cover" ? 64 * 1024 : 1024 * 1024 - 1;
  const length = Number(request.headers.get("content-length") || 0);
  if (length > max) throw new Error(kind === "cover" ? "公众号封面 JPEG 不得超过 64 KiB。" : "公众号正文图片必须小于 1 MiB。");
  const bytes = new Uint8Array(await request.arrayBuffer());
  if (!bytes.length || bytes.length > max || !imageSignature(bytes, contentType)) throw new Error("图片格式或大小不符合微信公众号接口要求。");
  if (kind === "cover" && contentType !== "image/jpeg") throw new Error("公众号永久封面仅接受 JPEG。");
  if (kind === "inline" && !["image/jpeg","image/png"].includes(contentType)) throw new Error("公众号正文图片仅接受 JPEG 或 PNG。");
  const accessToken = await wechatToken(accountId, connectedId);
  const path = kind === "cover" ? "/cgi-bin/material/add_material" : "/cgi-bin/media/uploadimg";
  const target = new URL("https://api.weixin.qq.com" + path);
  target.searchParams.set("access_token", accessToken);
  if (kind === "cover") target.searchParams.set("type", "thumb");
  const form = new FormData();
  form.append("media", new Blob([bytes], { type: contentType }), safeUploadFilename(request));
  const response = await fetch(target, { method:"POST", body:form, redirect:"manual", signal:AbortSignal.timeout(30000) });
  if (response.status >= 300 && response.status < 400) throw new Error("wechat_media_redirect_rejected");
  const result = await response.json().catch(()=>null);
  if (!response.ok || !result || Number(result.errcode || 0)) throw new Error("wechat_media_api_error_" + Number(result?.errcode || response.status));
  const id = kind === "cover" ? result.media_id : result.url;
  if (typeof id !== "string" || !id) throw new Error("wechat_media_response_missing_id");
  if (kind === "inline") {
    const parsed = new URL(id);
    if (!["mmbiz.qpic.cn","mmbiz.qlogo.cn"].includes(parsed.hostname) || !["https:","http:"].includes(parsed.protocol)) throw new Error("wechat_inline_image_url_invalid");
  }
  const digest = await sha256Bytes(bytes);
  await saveUploadedMedia(accountId, connectedId, id, safeUploadFilename(request),
    kind === "cover" ? "wechat_thumb_jpeg" : "wechat_inline_image", digest);
  return kind === "cover" ? { media_id:id, filename:safeUploadFilename(request) } : { url:id, filename:safeUploadFilename(request) };
}
async function uploadDouyinImage(accountId: number, connectedId: string, request: Request): Promise<any> {
  const contentType = (request.headers.get("content-type") || "").split(";")[0].toLowerCase();
  const length = Number(request.headers.get("content-length") || 0);
  if (length > 20 * 1024 * 1024) throw new Error("抖音单张图片不得超过 20 MiB。");
  const bytes = new Uint8Array(await request.arrayBuffer());
  if (!bytes.length || bytes.length > 20 * 1024 * 1024 || !imageSignature(bytes, contentType)) throw new Error("仅支持有效的 JPEG、PNG 或 WebP 图片，单张不超过 20 MiB。");
  const { account, access_token } = await douyinToken(accountId, connectedId);
  if (!(account.scopes || []).includes("video.create")) throw new Error("该抖音账号尚未授权 video.create 发布权限，请重新授权。");
  const form = new FormData();
  form.append("image", new Blob([bytes], { type:contentType }), safeUploadFilename(request));
  const response = await fetch("https://open.douyin.com/image/upload/", {
    method:"POST", headers:{ "access-token":access_token }, body:form, redirect:"manual", signal:AbortSignal.timeout(30000)
  });
  if (response.status >= 300 && response.status < 400) throw new Error("douyin_image_redirect_rejected");
  const result = await response.json().catch(()=>null);
  const detail = result?.data || {};
  const extra = result?.extra || {};
  const errorCode = Number(detail.error_code || extra.error_code || 0);
  if (!response.ok || !result || errorCode) throw new Error("douyin_image_api_error_" + (errorCode || response.status));
  const image = detail.image || {};
  if (typeof image.image_id !== "string" || !image.image_id) throw new Error("douyin_image_id_missing");
  const digest = await sha256Bytes(bytes);
  const stored = await saveUploadedMedia(accountId, connectedId, image.image_id, safeUploadFilename(request), contentType, digest);
  return { media:stored, width:image.width || null, height:image.height || null, notice:"图片已上传至抖音素材服务，尚未发布。" };
}
async function connectWeChatAccount(accountId: number, body: any): Promise<any> {
  const appId = text(body.app_id,128), appSecret = text(body.app_secret,512), displayName = text(body.display_name,128);
  if (!/^[A-Za-z0-9_-]{1,128}$/.test(appId) || !appSecret) throw new Error("请输入有效的微信公众号 AppID 和 AppSecret。");
  const token = await wechatRequest("/cgi-bin/stable_token", {
    grant_type:"client_credential", appid:appId, secret:appSecret, force_refresh:false
  });
  if (typeof token.access_token !== "string" || !token.access_token) throw new Error("微信未返回 access_token。");
  const expiresIn = Math.max(300,Math.min(Number(token.expires_in)||7200,86400));
  const account = await upsertConnectedAccount(accountId,"wechat_official_account",appId,displayName||("微信公众号 "+appId),["direct_api"],token.access_token,null,new Date(Date.now()+expiresIn*1000).toISOString());
  try { await saveProviderCredential(accountId,account.id,"app_secret",appSecret); }
  catch (error) {
    await patch("mf_connected_accounts",accountId,{id:"eq."+account.id},{status:"error",access_token_ciphertext:"",refresh_token_ciphertext:null});
    throw error;
  }
  return {account,notice:"微信公众号 AppID 已验证；AppSecret 与 access_token 已使用 Supabase Vault 派生密钥加密保存。实际草稿/发布/统计权限仍由微信账号主体、认证和接口权限决定。"};
}
async function wechatAnalytics(accountId: number, connectedId: string, url: URL): Promise<any> {
  const type = url.searchParams.get("report_type") || "";
  const begin = url.searchParams.get("begin_date") || "";
  const end = url.searchParams.get("end_date") || "";
  const endpoints: Record<string,string> = {
    daily_read:"/datacube/getarticleread", daily_share:"/datacube/getarticleshare",
    account_summary:"/datacube/getbizsummary", article_detail:"/datacube/getarticletotaldetail"
  };
  if (!endpoints[type] || !/^\d{4}-\d{2}-\d{2}$/.test(begin) || !/^\d{4}-\d{2}-\d{2}$/.test(end)) throw new Error("请选择有效的微信统计类型和日期。");
  const startDate = new Date(begin+"T00:00:00Z"), endDate = new Date(end+"T00:00:00Z");
  if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime()) || end < begin) throw new Error("微信统计日期无效。");
  const todayChina = new Date(Date.now()+8*3600000); todayChina.setUTCHours(0,0,0,0);
  const yesterday = new Date(todayChina.getTime()-86400000).toISOString().slice(0,10);
  if (end > yesterday) throw new Error("微信统计仅能查询到中国标准时间的昨天。");
  if (type !== "account_summary" && begin !== end) throw new Error("该微信统计接口每次只能查询一天。");
  if (type === "account_summary" && (endDate.getTime()-startDate.getTime())/86400000 >= 30) throw new Error("公众号概况统计日期范围不得超过 30 天。");
  if (begin < "2025-11-01") throw new Error("该组微信公众号已发布内容统计接口从 2025-11-01 起可查询。");
  const token = await wechatToken(accountId,connectedId);
  const result = await wechatRequest(endpoints[type],{begin_date:begin,end_date:end},token);
  return {report_type:type,begin_date:begin,end_date:end,list:Array.isArray(result.list)?result.list:[],is_delay:result.is_delay,
    notice:"微信统计可能延迟；空 list 不等于零阅读，也不等于账号无权限。请结合 is_delay 和微信后台判断。"};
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

/* ================= v0.4 workbench helpers (hosted parity) ================= */
function htmlEscape(value: unknown): string {
  return String(value ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#x27;");
}
function safeHttpLink(url: string): boolean {
  try { const u = new URL(url); return (u.protocol === "http:" || u.protocol === "https:") && Boolean(u.hostname); } catch { return false; }
}
function renderInlineMarkdown(value: string): string {
  let escaped = htmlEscape(value);
  const slots: string[] = [];
  const hold = (html: string): string => { slots.push(html); return "@@MFHOLD" + (slots.length - 1) + "@@"; };
  escaped = escaped.replace(/`([^`]+)`/g, (_m, code) => hold('<code style="background:#f2f4f7;padding:2px 4px;border-radius:3px">' + code + "</code>"));
  escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, rawUrl) => {
    const url = String(rawUrl).replace(/&amp;/g, "&");
    if (!safeHttpLink(url)) return label;
    return hold('<a href="' + htmlEscape(url) + '" style="color:#1677ff;text-decoration:none">' + label + "</a>");
  });
  escaped = escaped.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  escaped = escaped.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1<em>$2</em>");
  for (let i = 0; i < slots.length; i++) escaped = escaped.split("@@MFHOLD" + i + "@@").join(slots[i]);
  return escaped;
}
function renderWechatHtml(markdown: string, title: string = ""): string {
  let lines = String(markdown || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
  if (title) {
    for (let i = 0; i < lines.length; i++) {
      const candidate = lines[i].trim();
      if (!candidate) continue;
      if (candidate.startsWith("#") && candidate.replace(/^#+/, "").trim() === title.trim()) { lines = lines.slice(0, i).concat(lines.slice(i + 1)); }
      break;
    }
  }
  const output: string[] = [];
  let paragraph: string[] = [];
  let listOpen = false, quoteOpen = false, codeOpen = false, codeLines: string[] = [];
  const flushParagraph = () => {
    if (paragraph.length) {
      output.push('<p style="margin:0 0 1.2em;line-height:1.85;color:#303133">' + renderInlineMarkdown(paragraph.join(" ")) + "</p>");
      paragraph = [];
    }
  };
  const closeList = () => { if (listOpen) { output.push("</ul>"); listOpen = false; } };
  const closeQuote = () => { if (quoteOpen) { output.push("</blockquote>"); quoteOpen = false; } };
  for (const raw of lines) {
    const line = raw.trim();
    if (line.startsWith("```")) {
      flushParagraph(); closeList(); closeQuote();
      if (codeOpen) { output.push('<pre style="white-space:pre-wrap;background:#f6f8fa;padding:12px;border-radius:6px;line-height:1.6"><code>' + htmlEscape(codeLines.join("\n")) + "</code></pre>"); codeLines = []; codeOpen = false; }
      else codeOpen = true;
      continue;
    }
    if (codeOpen) { codeLines.push(raw); continue; }
    if (!line) { flushParagraph(); closeList(); closeQuote(); continue; }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph(); closeList(); closeQuote();
      const level = heading[1].length, tag = level === 1 ? "h1" : level === 2 ? "h2" : "h3";
      const size = level === 1 ? "24px" : level === 2 ? "20px" : "17px";
      output.push("<" + tag + ' style="font-size:' + size + ';line-height:1.45;margin:1.4em 0 .7em;color:#202124;font-weight:700">' + renderInlineMarkdown(heading[2]) + "</" + tag + ">");
      continue;
    }
    if (/^[-*_]{3,}$/.test(line)) { flushParagraph(); closeList(); closeQuote(); output.push('<hr style="border:0;border-top:1px solid #e5e7eb;margin:24px 0">'); continue; }
    if (line.startsWith(">")) {
      flushParagraph(); closeList();
      if (!quoteOpen) { output.push('<blockquote style="margin:16px 0;padding:10px 14px;border-left:3px solid #cbd5e1;background:#f8fafc;color:#475569">'); quoteOpen = true; }
      output.push('<p style="margin:0;line-height:1.8">' + renderInlineMarkdown(line.slice(1).trim()) + "</p>");
      continue;
    }
    const bullet = line.match(/^(?:[-*+] |\d+\. )(.+)$/);
    if (bullet) {
      flushParagraph(); closeQuote();
      if (!listOpen) { output.push('<ul style="padding-left:1.5em;margin:0 0 1.2em;line-height:1.8">'); listOpen = true; }
      output.push('<li style="margin:.3em 0">' + renderInlineMarkdown(bullet[1]) + "</li>");
      continue;
    }
    closeList(); closeQuote(); paragraph.push(line);
  }
  flushParagraph(); closeList(); closeQuote();
  if (codeOpen) output.push('<pre style="white-space:pre-wrap;background:#f6f8fa;padding:12px;border-radius:6px"><code>' + htmlEscape(codeLines.join("\n")) + "</code></pre>");
  const articleTitle = htmlEscape(title);
  const headingHtml = title ? '<h1 style="font-size:26px;line-height:1.4;margin:0 0 24px;color:#202124">' + articleTitle + "</h1>" : "";
  return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    "<title>" + (articleTitle || "MediaForge Article") + "</title></head>" +
    '<body style="margin:0;padding:24px 16px;background:#fff">' +
    '<article style="max-width:760px;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Segoe UI, sans-serif">' +
    headingHtml + output.join("\n") + "</article></body></html>";
}
function parseJsonLoose(raw: string): any {
  let value = String(raw || "").trim();
  if (value.startsWith("```")) value = value.replace(/^```(?:json)?/i, "").replace(/```\s*$/, "").trim();
  try { return JSON.parse(value); } catch {}
  const start = value.indexOf("["), end = value.lastIndexOf("]");
  if (start >= 0 && end > start) { try { return JSON.parse(value.slice(start, end + 1)); } catch {} }
  return null;
}
function parseTitleList(raw: string, max = 10): string[] {
  const data = parseJsonLoose(raw);
  if (!Array.isArray(data)) return [];
  return data.map(x => String(x ?? "").trim().slice(0, 120)).filter(Boolean).slice(0, max);
}
async function fetchSourceNames(accountId: number, ids: string[]): Promise<Record<string, string>> {
  const unique = [...new Set(ids.map(x => String(x || "")).filter(Boolean))];
  const map: Record<string, string> = {};
  if (!unique.length) return map;
  const rows = asArray(await db("mf_sources", "GET", accountId, { id: "in.(" + unique.join(",") + ")", select: "id,name" }));
  for (const row of rows) map[String(row.id)] = String(row.name || "未知来源");
  return map;
}
async function enrichItems(accountId: number, items: any[]): Promise<any[]> {
  if (!items.length) return [];
  const ids = items.map(item => String(item.id));
  const links = asArray(await db("mf_content_item_sources", "GET", accountId, { content_item_id: "in.(" + ids.join(",") + ")", select: "content_item_id,source_id" }));
  const linksByItem = new Map<string, Set<string>>();
  for (const link of links) {
    const key = String(link.content_item_id);
    if (!linksByItem.has(key)) linksByItem.set(key, new Set());
    if (link.source_id) linksByItem.get(key)!.add(String(link.source_id));
  }
  const sourceIds = new Set<string>();
  for (const item of items) if (item.primary_source_id) sourceIds.add(String(item.primary_source_id));
  for (const set of linksByItem.values()) for (const id of set) sourceIds.add(id);
  const names = await fetchSourceNames(accountId, [...sourceIds]);
  return items.map(item => {
    const set = new Set<string>(linksByItem.get(String(item.id)) || []);
    if (item.primary_source_id) set.add(String(item.primary_source_id));
    const sourceIdsList = [...set];
    return {
      ...item,
      source_name: names[String(item.primary_source_id)] || names[sourceIdsList[0]] || "未知来源",
      source_ids: sourceIdsList,
      source_count: Math.max(1, sourceIdsList.length)
    };
  });
}
async function enrichTopics(accountId: number, topics: any[]): Promise<any[]> {
  if (!topics.length) return [];
  const topicIds = topics.map(topic => String(topic.id));
  const evidence = asArray(await db("mf_topic_evidence", "GET", accountId, { topic_candidate_id: "in.(" + topicIds.join(",") + ")", select: "topic_candidate_id,content_item_id" }));
  const evidenceByTopic = new Map<string, Set<string>>();
  const allItemIds = new Set<string>();
  for (const row of evidence) {
    const key = String(row.topic_candidate_id);
    if (!evidenceByTopic.has(key)) evidenceByTopic.set(key, new Set());
    if (row.content_item_id) { evidenceByTopic.get(key)!.add(String(row.content_item_id)); allItemIds.add(String(row.content_item_id)); }
  }
  for (const topic of topics) if (topic.content_item_id) allItemIds.add(String(topic.content_item_id));
  const itemIds = [...allItemIds];
  const items = itemIds.length ? asArray(await db("mf_content_items", "GET", accountId, { id: "in.(" + itemIds.join(",") + ")", select: "id,url,primary_source_id,published_at,fetched_at" })) : [];
  const itemMap = new Map<string, any>(items.map(item => [String(item.id), item]));
  const links = itemIds.length ? asArray(await db("mf_content_item_sources", "GET", accountId, { content_item_id: "in.(" + itemIds.join(",") + ")", select: "content_item_id,source_id" })) : [];
  const linkSources = new Map<string, Set<string>>();
  for (const link of links) {
    const key = String(link.content_item_id);
    if (!linkSources.has(key)) linkSources.set(key, new Set());
    if (link.source_id) linkSources.get(key)!.add(String(link.source_id));
  }
  const sourceIds = new Set<string>();
  for (const item of items) if (item.primary_source_id) sourceIds.add(String(item.primary_source_id));
  for (const set of linkSources.values()) for (const id of set) sourceIds.add(id);
  const names = await fetchSourceNames(accountId, [...sourceIds]);
  const sourcesOf = (itemId: string): string[] => {
    const item = itemMap.get(itemId);
    const set = new Set<string>(linkSources.get(itemId) || []);
    if (item && item.primary_source_id) set.add(String(item.primary_source_id));
    return [...set];
  };
  return topics.map(topic => {
    let breakdown = topic.score_breakdown;
    if (typeof breakdown === "string") { try { breakdown = JSON.parse(breakdown); } catch { breakdown = {}; } }
    const evIds = evidenceByTopic.get(String(topic.id)) || new Set<string>();
    const sourceSet = new Set<string>();
    for (const itemId of evIds) for (const sourceId of sourcesOf(itemId)) sourceSet.add(sourceId);
    const primary = topic.content_item_id ? itemMap.get(String(topic.content_item_id)) : null;
    const primarySources = primary ? sourcesOf(String(primary.id)) : [];
    const sourceNames = [...sourceSet].map(id => names[id]).filter(Boolean);
    return {
      ...topic,
      score_breakdown: breakdown || {},
      source_url: primary ? primary.url : null,
      published_at: primary ? (primary.published_at || primary.fetched_at || null) : null,
      source_name: (primary && names[String(primary.primary_source_id)]) || sourceNames[0] || "未知来源",
      evidence_count: evIds.size || (topic.content_item_id ? 1 : 0),
      evidence_source_count: sourceSet.size || (primarySources.length ? primarySources.length : 0),
      evidence_sources: sourceNames.join("、")
    };
  });
}
async function getTopicDetailHosted(accountId: number, topicId: string): Promise<any | null> {
  const topic = asArray(await db("mf_topic_candidates", "GET", accountId, { id: "eq." + topicId, select: "*", limit: "1" }))[0];
  if (!topic) return null;
  const [enriched] = await enrichTopics(accountId, [topic]);
  const evRows = asArray(await db("mf_topic_evidence", "GET", accountId, { topic_candidate_id: "eq." + topicId, select: "content_item_id" }));
  const itemIds = [...new Set([...evRows.map(row => String(row.content_item_id)), ...(topic.content_item_id ? [String(topic.content_item_id)] : [])])].filter(Boolean);
  const evidence: any[] = [];
  if (itemIds.length) {
    const items = asArray(await db("mf_content_items", "GET", accountId, { id: "in.(" + itemIds.join(",") + ")", select: "id,title,url,summary,author,published_at,fetched_at,primary_source_id" }));
    const links = asArray(await db("mf_content_item_sources", "GET", accountId, { content_item_id: "in.(" + itemIds.join(",") + ")", select: "content_item_id,source_id,title,url,summary,author,published_at,fetched_at" }));
    const linksByItem = new Map<string, any[]>();
    for (const link of links) {
      const key = String(link.content_item_id);
      if (!linksByItem.has(key)) linksByItem.set(key, []);
      linksByItem.get(key)!.push(link);
    }
    const sourceIds = new Set<string>();
    for (const item of items) if (item.primary_source_id) sourceIds.add(String(item.primary_source_id));
    for (const link of links) if (link.source_id) sourceIds.add(String(link.source_id));
    const names = await fetchSourceNames(accountId, [...sourceIds]);
    for (const item of items) {
      const itemLinks = linksByItem.get(String(item.id)) || [];
      if (itemLinks.length) {
        for (const link of itemLinks) {
          evidence.push({ id: item.id, title: link.title || item.title, url: link.url || item.url, summary: link.summary || item.summary || "",
            author: link.author || item.author || "", published_at: link.published_at || item.published_at || null,
            fetched_at: link.fetched_at || item.fetched_at || null, source_id: link.source_id, source_name: names[String(link.source_id)] || "未知来源" });
        }
      } else {
        evidence.push({ id: item.id, title: item.title, url: item.url, summary: item.summary || "", author: item.author || "",
          published_at: item.published_at || null, fetched_at: item.fetched_at || null, source_id: item.primary_source_id,
          source_name: names[String(item.primary_source_id)] || "未知来源" });
      }
    }
    evidence.sort((a, b) => String(b.published_at || b.fetched_at || "").localeCompare(String(a.published_at || a.fetched_at || "")));
  }
  return { ...enriched, evidence };
}
async function buildOverviewHosted(accountId: number): Promise<any> {
  const [sourceRows, itemRows, articleRows, draftRows, topicRows, variantRows, analysisRows, calendarRows] = await Promise.all([
    list("mf_sources", accountId, { select: "id,name,enabled", limit: "500" }),
    list("mf_content_items", accountId, { select: "id,primary_source_id,published_at,fetched_at", limit: "2000" }),
    list("mf_creator_articles", accountId, { select: "id", limit: "1000" }),
    list("mf_drafts", accountId, { select: "id", limit: "1000" }),
    list("mf_topic_candidates", accountId, { select: "id,title,score,status,content_item_id,created_at", order: "score.desc,created_at.desc", limit: "500" }),
    list("mf_draft_variants", accountId, { select: "id", limit: "1000" }),
    list("mf_research_analyses", accountId, { select: "id", limit: "1000" }),
    list("mf_calendar_entries", accountId, { select: "id,title,platform,scheduled_at,status", order: "scheduled_at.asc", limit: "500" })
  ]);
  const sources = asArray(sourceRows), items = asArray(itemRows), topics = asArray(topicRows), calendar = asArray(calendarRows);
  const byStatus: Record<string, number> = {};
  for (const topic of topics) { const key = topic.status || "suggested"; byStatus[key] = (byStatus[key] || 0) + 1; }
  const now = new Date();
  const dayKeys: string[] = [];
  for (let offset = 13; offset >= 0; offset--) dayKeys.push(new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - offset)).toISOString().slice(0, 10));
  const dayCounts: Record<string, number> = {};
  let latestFetched: string | null = null;
  for (const item of items) {
    const raw = item.published_at || item.fetched_at;
    if (raw) { const key = String(raw).slice(0, 10); if (dayKeys.includes(key)) dayCounts[key] = (dayCounts[key] || 0) + 1; }
    if (item.fetched_at && (!latestFetched || String(item.fetched_at) > latestFetched)) latestFetched = String(item.fetched_at);
  }
  const trend = dayKeys.map(date => ({ date, count: dayCounts[date] || 0 }));
  const perSource: Record<string, number> = {};
  for (const source of sources) perSource[String(source.id)] = 0;
  for (const item of items) if (item.primary_source_id && String(item.primary_source_id) in perSource) perSource[String(item.primary_source_id)] += 1;
  const top_sources = sources.map(source => ({ id: source.id, name: source.name, item_count: perSource[String(source.id)] || 0 }))
    .sort((a, b) => (b.item_count - a.item_count) || String(a.name || "").localeCompare(String(b.name || ""))).slice(0, 6);
  const pendingEntries = calendar.filter(entry => ["planned", "ready"].includes(entry.status))
    .sort((a, b) => String(a.scheduled_at || "").localeCompare(String(b.scheduled_at || "")));
  const upcoming_calendar = pendingEntries.slice(0, 6);
  const recentItemsRaw = asArray(await list("mf_content_items", accountId, { select: "*", order: "published_at.desc.nullslast,fetched_at.desc", limit: "6" }));
  const recentTopicsRaw = asArray(await list("mf_topic_candidates", accountId, { select: "*", order: "score.desc,created_at.desc", limit: "5" }));
  const [recent_items, recent_topics] = await Promise.all([enrichItems(accountId, recentItemsRaw), enrichTopics(accountId, recentTopicsRaw)]);
  return {
    sources_total: sources.length,
    sources_enabled: sources.filter(source => source.enabled === true).length,
    items_total: items.length,
    latest_item_fetched_at: latestFetched,
    articles_imported: asArray(articleRows).length,
    drafts_saved: asArray(draftRows).length,
    topics_by_status: byStatus,
    variants_total: asArray(variantRows).length,
    research_analyses_total: asArray(analysisRows).length,
    calendar_pending: pendingEntries.length,
    upcoming_calendar,
    top_sources,
    trend,
    recent_items,
    recent_topics
  };
}
async function buildBackupHosted(accountId: number): Promise<any> {
  const mapping: Array<[string, string]> = [
    ["sources", "mf_sources"], ["content_items", "mf_content_items"], ["content_item_sources", "mf_content_item_sources"],
    ["creator_profile", "mf_creator_profiles"], ["creator_articles", "mf_creator_articles"],
    ["topic_candidates", "mf_topic_candidates"], ["topic_evidence", "mf_topic_evidence"],
    ["drafts", "mf_drafts"], ["draft_variants", "mf_draft_variants"], ["draft_revisions", "mf_draft_revisions"],
    ["creator_analytics", "mf_creator_analytics"], ["calendar_entries", "mf_calendar_entries"],
    ["research_analyses", "mf_research_analyses"]
  ];
  const data: Record<string, any[]> = {};
  for (const [name, table] of mapping) {
    let rows: any[] = [];
    try { rows = asArray(await db(table, "GET", accountId, { select: "*", limit: "5000" })); } catch { rows = []; }
    data[name] = rows;
  }
  return {
    app: "MediaForge",
    format_version: 1,
    exported_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    counts: Object.fromEntries(Object.entries(data).map(([name, rows]) => [name, rows.length])),
    data
  };
}
function normalizeHookOutput(raw: string): string {
  const text = String(raw || "").trim();
  let candidate = text;
  if (candidate.startsWith("```")) {
    candidate = candidate.replace(/^```[a-zA-Z]*\s*/, "").replace(/```\s*$/, "").trim();
  }
  if (candidate.startsWith("[")) {
    try {
      const data = JSON.parse(candidate);
      if (Array.isArray(data)) {
        const items = data.map((x) => String(x || "").trim()).filter(Boolean);
        if (items.length) return items.map((item, i) => `### 开头方案 ${i + 1}\n\n${item}`).join("\n\n");
      }
    } catch (_) { /* keep raw text */ }
  }
  return text;
}
async function composeDraftHosted(accountId: number, draftId: string, body: Record<string, any>, origin: string): Promise<Response> {
  const draft = await one("mf_drafts", accountId, draftId);
  if (!draft) return json({ error: "Draft not found" }, 404, origin);
  const action = String(body.action || "").trim().toLowerCase();
  const title = String(draft.title || ""), markdown = String(draft.body_markdown || "");
  try {
    if (action === "titles") {
      const count = clamp(body.count ?? 5, 1, 10);
      const prompt = TITLES_PROMPT.replace("{count}", String(count)) + "\n\n当前标题：" + title + "\n\n草稿正文：\n" + markdown.slice(0, 6000);
      const result = await aiChat("你是严谨的中文新媒体编辑，只输出 JSON。", prompt, { temperature: 0.7, max_tokens: 800 });
      return json({ action: "titles", titles: parseTitleList(result.content, count), notice: "标题由 AI 生成，请核对是否夸大或偏离正文；不会自动覆盖当前标题。" }, 200, origin);
    }
    if (!(action in COMPOSE_PROMPTS)) return json({ error: "action 支持 titles / polish / shorten / expand / outline / hook" }, 400, origin);
    const result = await aiChat(COMPOSE_PROMPTS[action], "标题：" + title + "\n\n" + markdown.slice(0, 12000), { temperature: 0.4, max_tokens: 4500 });
    const rawResult = String(result.content || "").trim();
    return json({ action, result: action === "hook" ? normalizeHookOutput(rawResult) : rawResult, notice: "AI 改写结果不会自动保存；请在编辑器中确认后再应用并保存修订。" }, 200, origin);
  } catch (error) {
    return json({ error: "AI 生成暂时不可用：" + String(error).slice(0, 180) }, 502, origin);
  }
}
function safeFilterId(value: string): string {
  return /^[A-Za-z0-9_-]{1,64}$/.test(value) ? value : "";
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
  if(route==="/oauth/douyin/callback"&&request.method==="GET") {
    try { return await oauthCallback(request, origin, url); }
    catch (error) { return json({error:"douyin_oauth_failed",details:String(error).slice(0,180)},400,origin); }
  }
  if(!route.startsWith("/api/"))return json({error:"route_not_found"},404,origin);
  if(route==="/api/health"&&request.method==="GET"){
    const vaultConfigured=await tokenVaultConfigured();
    const douyinConfigured=Boolean(Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_KEY")&&Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_SECRET")&&Deno.env.get("MEDIAFORGE_DOUYIN_REDIRECT_URI"));
    return json({ok:true,name:"DSH MediaForge",version:"0.5.0",stage:"hosted",token_vault_configured:vaultConfigured,douyin_app_configured:douyinConfigured,capabilities:["rss_atom_ingestion","opml_import_export","supabase_persistence","creator_profile","creator_article_import","ai_profile_suggestions","rule_based_topics","topic_lifecycle","research_briefs","free_ai_gateway","platform_variants","wechat_html_export","draft_revisions","content_diagnostics","platform_integration_catalog","wechat_published_content_analytics","normalized_creator_analytics_import","manual_publishing_checklists","overview_dashboard","source_templates","item_to_topic","draft_compose","full_backup_export"]},vaultConfigured?200:503,origin);
  }
  const account=await authenticate(request).catch(()=>null);
  if(route==="/api/auth/status"&&request.method==="GET")return json({required:true,authenticated:Boolean(account)},200,origin);
  if(!account)return json({error:"请先登录小K的小匣子主站账号，然后重新打开 MediaForge。"},401,origin);
  const accountId=account.id;
  try{
    if(request.method==="GET"){
      if(route==="/api/auth/status")return json({required:true,authenticated:true},200,origin);
      if(route==="/api/overview")return json(await buildOverviewHosted(accountId),200,origin);
      if(route==="/api/sources/templates")return json(sourceTemplateCatalog(),200,origin);
      if(route==="/api/calendar/upcoming"){
        const rawDays=url.searchParams.get("days")??"7";
        if(!/^-?\d+$/.test(rawDays.trim()))return json({error:"days must be an integer"},400,origin);
        const days=clamp(rawDays,1,60);
        const rows=asArray(await list("mf_calendar_entries",accountId,{select:"*",order:"scheduled_at.asc",limit:"500"}));
        const now=Date.now(),end=now+days*86400000;
        const entries=rows.filter((entry:any)=>["planned","ready"].includes(entry.status)).filter((entry:any)=>{
          const stamp=Date.parse(entry.scheduled_at);return Number.isFinite(stamp)&&stamp>=now-12*3600000&&stamp<=end;
        }).sort((a:any,b:any)=>String(a.scheduled_at).localeCompare(String(b.scheduled_at)));
        return json({entries,count:entries.length,days},200,origin);
      }
      if(route==="/api/backup"){
        const backup=await buildBackupHosted(accountId);
        return new Response(JSON.stringify(backup),{headers:{"content-type":"application/json; charset=utf-8","content-disposition":'attachment; filename="mediaforge-backup-'+(backup.exported_at||"").slice(0,10)+'.json"',"cache-control":"no-store"}});
      }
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
        return json({topics:await enrichTopics(accountId,asArray(await list("mf_topic_candidates",accountId,params)))},200,origin);
      }
      if(route==="/api/items"){
        const query=text(url.searchParams.get("q"),100);
        const limit=clamp(url.searchParams.get("limit")||50,1,100);
        const offset=Math.max(0,Math.floor(Number(url.searchParams.get("offset")||0))||0);
        const sourceRaw=(url.searchParams.get("source_id")||"").trim();
        if(sourceRaw&&!safeFilterId(sourceRaw))return json({error:"source_id 无效"},400,origin);
        const filters: Record<string,unknown>={};
        if(sourceRaw)filters.primary_source_id="eq."+sourceRaw;
        let searchTerm="";
        if(query){ searchTerm=query.replace(/[(),.*"\\:]/g," ").replace(/\s+/g," ").trim(); if(searchTerm)filters.or="(title.ilike.*"+searchTerm+"*,summary.ilike.*"+searchTerm+"*)"; }
        const [rows,totalRows]=await Promise.all([
          list("mf_content_items",accountId,{select:"*",order:"published_at.desc.nullslast,fetched_at.desc",limit:String(limit),offset:String(offset),...filters}),
          db("mf_content_items","GET",accountId,{select:"id",limit:"2000",...filters})
        ]);
        return json({items:await enrichItems(accountId,asArray(rows)),count:asArray(totalRows).length,limit,offset},200,origin);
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
      if(route==="/api/ai/status")return json({configured:true,provider:"Kilo free-first with Pollinations fallback",model:"免费 AI 通道（Kilo / Pollinations 自动回退）",credential_storage:"provider-side free tier",paid_relay:false},200,origin);
      if(route==="/api/platforms")return json({platforms:PLATFORM_PROFILES},200,origin);
      if(route==="/api/integrations"){
        const tokenConfigured=await tokenVaultConfigured();
        const douyinConfigured=Boolean(Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_KEY")&&Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_SECRET")&&Deno.env.get("MEDIAFORGE_DOUYIN_REDIRECT_URI"));
        const integrations=INTEGRATIONS.map(item=>item.id==="wechat"
          ? {...item,connector_status:"direct_api_publish_and_analytics_implemented",account_read:"documented",content_read:"documented",analytics_read:"documented_with_account_permissions",draft_create:"documented",media_upload:"documented",publish:"documented_account_eligibility_required",notes:tokenConfigured?"微信公众号直连接口已接入；需填写 AppID/AppSecret 并满足微信账号认证、IP 白名单和接口权限。":"Supabase Vault 加密服务不可用。"}
          : item.id==="douyin"
          ? {...item,connector_status:douyinConfigured&&tokenConfigured?"account_and_image_text_publish_implemented":"configuration_required",account_read:"documented_basic_profile",content_read:"not_confirmed",analytics_read:"not_confirmed",draft_create:"not_confirmed",media_upload:"documented_application_permission_and_user_consent",publish:"documented_application_permission_and_user_consent",notes:douyinConfigured?"抖音 OAuth 与图文投稿适配器已接入；发布需 video.create 应用审核与用户授权。":"需配置抖音 Client Key、Client Secret、HTTPS 回调地址及 Vault 加密服务。"}
          : item);
        return json({integrations},200,origin);
      }
      if(route==="/api/publishing/checklist"){
        const platform=text(url.searchParams.get("platform"),40);
        if(!platform)return json({error:"platform is required"},400,origin);
        const body=buildChecklistMarkdown(platform);
        if(body===null)return json({error:"Unsupported platform"},400,origin);
        return new Response(body,{headers:{"content-type":"text/markdown; charset=utf-8","content-disposition":"attachment; filename=mediaforge-"+platform+"-publishing-checklist.md","cache-control":"no-store"}});
      }
      if(route==="/api/accounts"){
        const rows=asArray(await list("mf_connected_accounts",accountId,{select:"id,provider,platform_account_id,display_name,scopes,token_type,expires_at,connected_at,last_checked_at,revoked_at,status",order:"connected_at.desc"}));
        const tokenConfigured=await tokenVaultConfigured();
        const douyinConfigured=Boolean(Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_KEY")&&Deno.env.get("MEDIAFORGE_DOUYIN_CLIENT_SECRET")&&Deno.env.get("MEDIAFORGE_DOUYIN_REDIRECT_URI"));
        return json({accounts:rows,token_encryption_configured:tokenConfigured,douyin_app_configured:douyinConfigured,
          notice:"平台令牌由 Supabase Vault 派生密钥以 AES-256-GCM 加密保存；不会向浏览器返回平台令牌或 AppSecret。"},200,origin);
      }
      if(route.startsWith("/api/accounts/")&&route.endsWith("/wechat/analytics")){
        const connectedId=route.split("/")[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="wechat_official_account")return json({error:"WeChat account not found"},404,origin);
        try { return json({analytics:await wechatAnalytics(accountId,connectedId,url)},200,origin); }
        catch(error){return json({error:String(error).slice(0,220)},502,origin);}
      }
      if(route.startsWith("/api/accounts/")&&route.endsWith("/wechat/drafts")){
        const connectedId=route.split("/")[3];
        const account=await getConnectedAccount(accountId,connectedId);
        if(!account||account.provider!=="wechat_official_account")return json({error:"WeChat account not found"},404,origin);
        const drafts=await list("mf_wechat_drafts",accountId,{connected_account_id:"eq."+connectedId,select:"*",order:"created_at.desc",limit:"100"});
        return json({drafts},200,origin);
      }
      if(route.startsWith("/api/accounts/")&&route.endsWith("/publications")){
        const accountUuid=route.split("/")[3];
        const rows=await db("mf_publication_submissions","GET",accountId,{connected_account_id:"eq."+accountUuid,select:"*",order:"created_at.desc"});
        return json({submissions:rows},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/revisions")){
        const id=route.split("/")[3];return json({revisions:await db("mf_draft_revisions","GET",accountId,{draft_id:"eq."+id,select:"*",order:"saved_at.desc",limit:"100"})},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/variants")){
        const id=route.split("/")[3];return json({variants:await db("mf_draft_variants","GET",accountId,{draft_id:"eq."+id,select:"*",order:"created_at.desc"})},200,origin);
      }
      if(route.startsWith("/api/drafts/")&&route.endsWith("/export")){
        const id=route.split("/")[3],draft=await one("mf_drafts",accountId,id);
        if(!draft)return json({error:"Draft not found"},404,origin);
        if((url.searchParams.get("format")||"markdown")==="html"){
          return new Response(renderWechatHtml(String(draft.body_markdown||""),String(draft.title||"")),{headers:{"content-type":"text/html; charset=utf-8","content-disposition":"attachment; filename=mediaforge-draft-"+id+".html","cache-control":"no-store"}});
        }
        let bodyMd=String(draft.body_markdown||"");
        const draftTitle=String(draft.title||"").trim();
        const firstLine=(bodyMd.split(/\r?\n/).find((line)=>line.trim())||"").trim();
        if(draftTitle&&firstLine.replace(/^#+/,"").trim()!==draftTitle)bodyMd="# "+draftTitle+"\n\n"+bodyMd;
        return new Response(bodyMd,{headers:{"content-type":"text/markdown; charset=utf-8","content-disposition":"attachment; filename=mediaforge-draft-"+id+".md","cache-control":"no-store"}});
      }
      if(route.startsWith("/api/draft-variants/")&&route.endsWith("/export")){
        const id=route.split("/")[3],variant=await one("mf_draft_variants",accountId,id);
        if(!variant)return json({error:"Variant not found"},404,origin);
        if((url.searchParams.get("format")||"markdown")==="html"){
          if(variant.platform!=="wechat")return json({error:"HTML export is currently available for WeChat variants only"},400,origin);
          return new Response(renderWechatHtml(String(variant.body_markdown||"")),{headers:{"content-type":"text/html; charset=utf-8","content-disposition":"attachment; filename=mediaforge-"+variant.platform+"-variant-"+id+".html","cache-control":"no-store"}});
        }
        return new Response(String(variant.body_markdown||""),{headers:{"content-type":"text/markdown; charset=utf-8","content-disposition":"attachment; filename=mediaforge-"+variant.platform+"-variant-"+id+".md","cache-control":"no-store"}});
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
      if(/^\/api\/topics\/[^/]+$/.test(route)){
        const id=route.split("/")[3],detail=await getTopicDetailHosted(accountId,id);
        return detail?json({topic:detail},200,origin):json({error:"Topic not found"},404,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief")){
        const id=route.split("/")[3],brief=await getTopicBrief(accountId,id);
        if(!brief)return json({error:"Topic not found"},404,origin);
        if(["md","markdown"].includes(url.searchParams.get("format")||""))return new Response(toBriefMarkdown(brief),{headers:{"content-type":"text/markdown; charset=utf-8"}});
        return json(brief,200,origin);
      }
      if(route.startsWith("/api/topics/")&&route.endsWith("/brief/analyses"))return json({analyses:[]},200,origin);
    }
    if(request.method==="POST"){
      // Handle binary uploads before JSON parsing; connected account IDs are UUID strings.
      const routeParts=route.split("/");
      if(routeParts.length===6&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="wechat"&&["covers","images"].includes(routeParts[5])){
        const connectedId=routeParts[3],kind=routeParts[5]==="covers"?"cover":"inline";
        const connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="wechat_official_account"||connected.status!=="connected")return json({error:"WeChat account not found"},404,origin);
        try{return json(kind==="cover"?{cover:await uploadWeChatMedia(accountId,connectedId,request,"cover")}:{image:await uploadWeChatMedia(accountId,connectedId,request,"inline")},201,origin);}
        catch(error){return json({error:String(error).slice(0,220)},502,origin);}
      }
      if(routeParts.length===5&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="images"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="douyin"||connected.status!=="connected")return json({error:"Douyin account not found"},404,origin);
        try{return json(await uploadDouyinImage(accountId,connectedId,request),201,origin);}
        catch(error){return json({error:String(error).slice(0,220)},502,origin);}
      }
      const body=await readJson(request);
      if(route==="/api/accounts/douyin/oauth/start"){
        if(!(await tokenVaultConfigured()))return json({error:"Supabase Vault token encryption is unavailable."},503,origin);
        const config=await getDouyinConfig();
        const state=encodeBase64Url(crypto.getRandomValues(new Uint8Array(32)));
        const verifier=encodeBase64Url(crypto.getRandomValues(new Uint8Array(32)));
        const stateHash=await sha256(state),expiresAt=new Date(Date.now()+10*60*1000).toISOString();
        await dbGlobal("mf_oauth_transactions","POST",{},{
          state_hash:stateHash,account_id:accountId,provider:"douyin",redirect_uri:config.redirectUri,
          code_verifier_ciphertext:await encryptProviderSecret(verifier),expires_at:expiresAt
        });
        const authUrl=new URL("https://open.douyin.com/platform/oauth/connect/");
        authUrl.searchParams.set("client_key",config.clientKey);
        authUrl.searchParams.set("response_type","code");
        authUrl.searchParams.set("scope",config.scopes.join(","));
        authUrl.searchParams.set("redirect_uri",config.redirectUri);
        authUrl.searchParams.set("state",state);
        return json({authorization_url:authUrl.toString(),notice:"即将跳转到抖音官方授权页；MediaForge 不会收集抖音密码。"},200,origin);
      }
      if(route==="/api/accounts/wechat/connect"){
        if(!(await tokenVaultConfigured()))return json({error:"Supabase Vault token encryption is unavailable."},503,origin);
        try{return json(await connectWeChatAccount(accountId,body),201,origin);}
        catch(error){return json({error:String(error).slice(0,220)},502,origin);}
      }
      if(routeParts.length===5&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="refresh"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected)return json({error:"Connected account not found"},404,origin);
        if(connected.provider==="wechat_official_account"){
          const token=await wechatToken(accountId,connectedId);
          return json({account:await getConnectedAccount(accountId,connectedId),refreshed:Boolean(token),notice:"微信公众号 access_token 已刷新。"},200,origin);
        }
        if(connected.provider==="douyin"){
          const refreshed=await douyinToken(accountId,connectedId);
          return json({account:await getConnectedAccount(accountId,connectedId),refreshed:Boolean(refreshed.access_token),notice:"抖音授权令牌已刷新。"},200,origin);
        }
        return json({error:"Unsupported connected-account provider"},400,origin);
      }
      if(routeParts.length===6&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="wechat"&&routeParts[5]==="drafts"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="wechat_official_account")return json({error:"WeChat account not found"},404,origin);
        const title=text(body.title,64),author=text(body.author,16),digest=text(body.digest,120),content=String(body.content||"");
        const mediaId=text(body.thumb_media_id,512),sourceUrl=text(body.content_source_url,2048);
        if(!title||!content.trim()||content.length>=20000||new TextEncoder().encode(content).length>=1024*1024)return json({error:"标题需为 1–64 字，正文需小于 20,000 字且小于 1 MiB。"},400,origin);
        if(body.author!=null&&String(body.author).length>16)return json({error:"作者名称不得超过 16 字。"},400,origin);
        if(body.digest!=null&&String(body.digest).length>120)return json({error:"摘要不得超过 120 字。"},400,origin);
        if(sourceUrl){try{const parsed=new URL(sourceUrl);if(parsed.protocol!=="https:"||parsed.username||parsed.password)return json({error:"原文链接必须是无凭据的 HTTPS 地址。"},400,origin);}catch{return json({error:"原文链接无效。"},400,origin);}}
        const covers=asArray(await db("mf_uploaded_media","GET",accountId,{connected_account_id:"eq."+connectedId,provider_image_id:"eq."+mediaId,content_type:"eq.wechat_thumb_jpeg",select:"id",limit:"1"}));
        if(!mediaId||!covers.length)return json({error:"请先为当前公众号上传 JPEG 封面。"},400,origin);
        const imageRows=asArray(await list("mf_uploaded_media",accountId,{connected_account_id:"eq."+connectedId,content_type:"eq.wechat_inline_image",select:"provider_image_id",limit:"500"}));
        const safeContent=sanitizeWeChatHtml(content,new Set(imageRows.map(x=>String(x.provider_image_id))));
        if(!safeContent.trim()||new TextEncoder().encode(safeContent).length>=1024*1024)return json({error:"正文清理后为空或超过 1 MiB。"},400,origin);
        const needOpenComment=Number(body.need_open_comment||0),fansOnly=Number(body.only_fans_can_comment||0);
        if(![0,1].includes(needOpenComment)||![0,1].includes(fansOnly))return json({error:"评论设置值无效。"},400,origin);
        const token=await wechatToken(accountId,connectedId);
        const article:any={title,author,digest,content:safeContent,thumb_media_id:mediaId,need_open_comment:needOpenComment,only_fans_can_comment:fansOnly};
        if(sourceUrl)article.content_source_url=sourceUrl;
        const result=await wechatRequest("/cgi-bin/draft/add",{articles:[article]},token);
        if(typeof result.media_id!=="string"||!result.media_id)return json({error:"微信未返回草稿 media_id，不能确认草稿已创建。"},502,origin);
        const saved=await insert("mf_wechat_drafts",accountId,{connected_account_id:connectedId,media_id:result.media_id,title},
          {on_conflict:"account_id,connected_account_id,media_id"},"resolution=merge-duplicates,return=representation");
        return json({draft:{media_id:result.media_id,title,created_at:asArray(saved)[0]?.created_at||new Date().toISOString()},
          notice:"微信草稿已创建；尚未发布。"},201,origin);
      }
      if(routeParts.length===6&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="wechat"&&routeParts[5]==="publish"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="wechat_official_account")return json({error:"WeChat account not found"},404,origin);
        if(body.confirm_publish!==true)return json({error:"需要明确确认发布。"},400,origin);
        const mediaId=text(body.media_id,512),key=text(body.idempotency_key,128);
        const drafts=asArray(await db("mf_wechat_drafts","GET",accountId,{connected_account_id:"eq."+connectedId,media_id:"eq."+mediaId,select:"media_id",limit:"1"}));
        if(!mediaId||!drafts.length)return json({error:"只能提交当前 MediaForge 账号创建并跟踪的微信草稿。"},400,origin);
        const digest=await sha256(mediaId),started=await beginPublication(accountId,connectedId,"wechat_official_account",key,digest);
        if(!started.created){
          if(started.row.status==="submitted_for_review")return json({submission:started.row,status:started.row.status,notice:"该草稿已提交过；为避免重复发布，不会再次提交。"},200,origin);
          return json({submission:started.row,status:started.row.status,error:"该发布请求已有记录，请先核对微信后台。"},409,origin);
        }
        try{
          const token=await wechatToken(accountId,connectedId);
          const result=await wechatRequest("/cgi-bin/freepublish/submit",{media_id:mediaId},token);
          if(typeof result.publish_id!=="string"||!result.publish_id)throw Object.assign(new Error("wechat_publish_id_missing"),{outcomeUnknown:true});
          const submission=await updatePublication(accountId,connectedId,started.row.id,{
            status:"submitted_for_review",provider_item_id:mediaId,provider_video_id:result.publish_id,
            provider_response:{publish_id:result.publish_id,msg_data_id:result.msg_data_id||null}
          });
          return json({submission,notice:"微信已受理发布任务；请继续查询 publish_status。提交受理不代表文章已经公开。"},202,origin);
        }catch(error){
          const status=(error as any)?.providerCode?"failed":"unknown";
          const submission=await updatePublication(accountId,connectedId,started.row.id,{
            status,error_code:(error as any)?.providerCode?String((error as any).providerCode):null,
            error_message:String(error).slice(0,220)
          });
          return json({submission,status,error:String(error).slice(0,220)},502,origin);
        }
      }
      if(routeParts.length===6&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="wechat"&&routeParts[5]==="publish-status"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="wechat_official_account")return json({error:"WeChat account not found"},404,origin);
        const publishId=text(body.publish_id,256);
        if(!publishId)return json({error:"publish_id is required"},400,origin);
        const token=await wechatToken(accountId,connectedId);
        const result=await wechatRequest("/cgi-bin/freepublish/get",{publish_id:publishId},token);
        const status=Number(result.publish_status);
        const labels:Record<number,string>={0:"published",1:"publishing",2:"originality_review_failed",3:"publish_failed",4:"platform_review_rejected",5:"deleted",6:"system_blocked"};
        const urls:string[]=[];
        if(result.article_detail&&Array.isArray(result.article_detail.item))for(const item of result.article_detail.item)if(typeof item.article_url==="string")urls.push(item.article_url);
        return json({publish:{publish_id:publishId,publish_status:status,status_label:labels[status]||"unknown",article_urls:urls,fail_idx:result.fail_idx||[]}},200,origin);
      }
      if(routeParts.length===6&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="douyin"&&routeParts[5]==="publish-image-text"){
        const connectedId=routeParts[3],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected||connected.provider!=="douyin")return json({error:"Douyin account not found"},404,origin);
        if(body.confirm_publish!==true)return json({error:"需要明确确认发布。"},400,origin);
        const caption=text(body.text,1000),imageIds=Array.isArray(body.image_ids)?body.image_ids.map(x=>String(x)):[],key=text(body.idempotency_key,128);
        if(!caption||!imageIds.length||imageIds.length>30||imageIds.some(x=>!x||x.length>4096)||new Set(imageIds).size!==imageIds.length)return json({error:"图文正文需为 1–1000 字，并选择 1–30 张唯一图片。"},400,origin);
        if(!(connected.scopes||[]).includes("video.create"))return json({error:"当前抖音账号没有 video.create 发布授权。"},403,origin);
        if(!(await mediaOwned(accountId,connectedId,imageIds)))return json({error:"所有图片都必须先上传到当前抖音账号。"},400,origin);
        const digest=await sha256(JSON.stringify({caption,imageIds})),started=await beginPublication(accountId,connectedId,"douyin",key,digest);
        if(!started.created){
          if(started.row.status==="submitted_for_review")return json({submission:started.row,status:started.row.status,notice:"该图文已提交过；为避免重复投稿，不会再次提交。"},200,origin);
          return json({submission:started.row,status:started.row.status,error:"该投稿请求已有记录，请先核对抖音创作中心。"},409,origin);
        }
        try{
          const {account:linked,access_token}=await douyinToken(accountId,connectedId);
          const target=new URL("https://open.douyin.com/image_text/create/");
          target.searchParams.set("open_id",linked.platform_account_id);
          const result=await douyinRequest(target.toString(),{text:caption,image_list:imageIds},"json",{"access-token":access_token});
          const itemId=typeof result.item_id==="string"?result.item_id:(typeof result.video_id==="string"?result.video_id:"");
          if(!itemId)throw Object.assign(new Error("douyin_item_id_missing"),{outcomeUnknown:true});
          const submission=await updatePublication(accountId,connectedId,started.row.id,{
            status:"submitted_for_review",provider_item_id:itemId,provider_response:{item_id:itemId}
          });
          return json({submission,notice:"抖音已受理图文投稿；审核期间仅自己可见，最终展示状态以抖音平台为准。该接口不提供可控可见范围。"},202,origin);
        }catch(error){
          const status=(error as any)?.providerCode?"failed":"unknown";
          const submission=await updatePublication(accountId,connectedId,started.row.id,{
            status,error_code:(error as any)?.providerCode?String((error as any).providerCode):null,
            error_message:String(error).slice(0,220)
          });
          return json({submission,status,error:String(error).slice(0,220)},502,origin);
        }
      }
      if(routeParts.length===7&&routeParts[1]==="api"&&routeParts[2]==="accounts"&&routeParts[4]==="publications"&&routeParts[6]==="resolve"){
        if(body.confirmed_not_published!==true)return json({error:"需要明确确认该内容未发布。"},400,origin);
        const connectedId=routeParts[3],submissionId=routeParts[5],connected=await getConnectedAccount(accountId,connectedId);
        if(!connected)return json({error:"Connected account not found"},404,origin);
        const existing=asArray(await db("mf_publication_submissions","GET",accountId,{id:"eq."+submissionId,connected_account_id:"eq."+connectedId,select:"*",limit:"1"}))[0];
        if(!existing||!["unknown","submitting"].includes(existing.status))return json({error:"只有状态不确定的发布记录可以人工解除保护。"},409,origin);
        const updated=await updatePublication(accountId,connectedId,submissionId,{status:"failed",error_code:"MANUAL_NOT_PUBLISHED",error_message:"User confirmed the item is absent from the provider account."});
        return json({resolved:true,submission:updated},200,origin);
      }
      if(route==="/api/auth/login"||route==="/api/auth/logout")return json({error:"请使用主站账号登录；MediaForge 不再单独收集工作台密码。"},410,origin);
      {
        const itemTopicMatch=route.match(/^\/api\/items\/([^/]+)\/topic$/);
        if(itemTopicMatch){
          const item=await one("mf_content_items",accountId,itemTopicMatch[1]);
          if(!item)return json({error:"Item not found"},404,origin);
          const profileRows=asArray(await list("mf_creator_profiles",accountId,{select:"*",limit:"1"})),profile=profileRows[0]||{};
          const excluded=asArray(profile.excluded_keywords).map((x:any)=>String(x||"").toLowerCase()).filter(Boolean);
          const combinedText=String(item.title||"")+" "+String(item.summary||"");
          if(excluded.some((word:string)=>word&&combinedText.toLowerCase().includes(word))){
            return json({error:"该条目命中账号的排除关键词，已跳过；可在账号画像中调整排除词"},400,origin);
          }
          const existingTopic=asArray(await db("mf_topic_candidates","GET",accountId,{content_item_id:"eq."+item.id,select:"id",limit:"1"}))[0];
          if(existingTopic){
            const detail=await getTopicDetailHosted(accountId,String(existingTopic.id));
            return json({topic:detail,notice:"该条目已存在选题候选；选题分数为规则打分，不是流量预测，单一来源仍需交叉核实。"},200,origin);
          }
          const rawKeywords=[...asArray(profile.keywords),...csvList(profile.niche)].map((x:any)=>String(x||"").trim()).filter(Boolean);
          const preferred=[...new Set(rawKeywords.map(x=>x.toLowerCase()))];
          const matched=preferred.filter(word=>combinedText.toLowerCase().includes(word));
          const relevance=preferred.length?Math.round(100*matched.length/Math.max(1,preferred.length)):15;
          const latestRaw=item.published_at||item.fetched_at;
          const latestMs=latestRaw?Date.parse(latestRaw):NaN;
          const ageHours=Number.isFinite(latestMs)?Math.max(0,(Date.now()-latestMs)/3600000):9999;
          const freshness=ageHours<=24?30:ageHours<=168?20:5;
          const completeness=item.summary?10:4;
          const score=Math.max(0,Math.min(100,Math.round(relevance*0.45+freshness*0.25+10*0.20+completeness*0.10)));
          const audience=String(profile.audience||"目标读者"),niche=String(profile.niche||"你的内容方向"),tone=String(profile.tone||"");
          let angle="面向"+audience+"，从"+niche+"视角解读："+item.title;
          if(tone)angle+="；表达风格："+tone;
          const rows=await insert("mf_topic_candidates",accountId,{content_item_id:item.id,title:item.title,suggested_angle:angle,score,
            score_breakdown:{relevance,freshness,source_evidence:10,source_count:1,evidence_count:1,matched_keywords:matched},
            rationale:"手动从热点条目转化；账号关键词匹配："+(matched.join("、")||"未命中")+"；时效分："+freshness+"/30；单一来源，尚未交叉验证",status:"suggested"},
            {on_conflict:"account_id,content_item_id"},"resolution=ignore-duplicates,return=representation");
          let topic=asArray(rows)[0];
          if(!topic){
            const prior=asArray(await db("mf_topic_candidates","GET",accountId,{content_item_id:"eq."+item.id,select:"id",limit:"1"}))[0];
            topic=prior||null;
          }
          if(!topic)return json({error:"选题生成失败，请稍后重试"},500,origin);
          await insert("mf_topic_evidence",accountId,{topic_candidate_id:topic.id,content_item_id:item.id},
            {on_conflict:"account_id,topic_candidate_id,content_item_id"},"resolution=ignore-duplicates,return=minimal");
          const detail=await getTopicDetailHosted(accountId,String(topic.id));
          return json({topic:detail,notice:"已从该热点生成选题候选；选题分数为规则打分，不是流量预测，单一来源仍需交叉核实。"},201,origin);
        }
      }
      {
        const composeMatch=route.match(/^\/api\/drafts\/([^/]+)\/compose$/);
        if(composeMatch)return await composeDraftHosted(accountId,composeMatch[1],body,origin);
      }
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
        const stamp=Date.parse(String(body.scheduled_at||""));
        const title=text(body.title,300);
        if(!title||!Number.isFinite(stamp))return json({error:"Calendar title and valid scheduled_at are required"},400,origin);
        const entry={title,scheduled_at:new Date(stamp).toISOString(),timezone:text(body.timezone||"UTC",80),
          platform:text(body.platform,40),status:body.status||"planned",notes:text(body.notes,3000),topic_id:body.topic_id||null,draft_id:body.draft_id||null};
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
        return json({error:"该平台接口路径或请求方法不受支持。"},404,origin);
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
        if(asArray(rows).length){await deleteProviderCredentials(accountId,id);return json({revoked:true,account_id:id,notice:"本地访问令牌与 AppSecret 已清除；请按平台要求在对应后台撤销授权。"},200,origin);}
        return json({error:"Connected account not found"},404,origin);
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
