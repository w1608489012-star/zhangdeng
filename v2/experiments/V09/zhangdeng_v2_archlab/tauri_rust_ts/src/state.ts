// Pure, side-effect-free (except in-memory state) sample domain contract.
// No Tauri, DOM, filesystem, process, network or database API here.
export type FileItem={name:string;folder:string;size:string};
export type Fixture={notice:string;workspace:{id:string;name:string;targets:string[]};files:FileItem[];rename_prefix:string;cancel_case:{succeeded:number;unknown:number;not_attempted:number};settings:{theme:'light'|'dark';density:'standard'|'compact'}};
export type Page='首页'|'工作空间'|'文件工具'|'设置中心';
export type Theme='light'|'dark';
export type Density='standard'|'compact';

// V06 laboratory-only, conservative cross-model filename preview gate.
// Checks all synthetic names because the demo does not yet bind folders.
// This is NOT a production Windows path or authorization validator.
const RESERVED=new Set(['CON','PRN','AUX','NUL',...Array.from({length:9},(_,i)=>`COM${i+1}`),
  ...Array.from({length:9},(_,i)=>`LPT${i+1}`)]);
const INVALID=/[<>:"/\\|?*\x00-\x1f]/;
function safeComponent(s:string):boolean{
  return !!s && s.length<=200 && !/[. ]$/.test(s) && !INVALID.test(s)
    && !RESERVED.has(s.split('.')[0].toUpperCase());
}
function validPreview(prefix:string,sources:string[],occupied:string[]):boolean{
  if(!prefix.trim() || prefix.length>40 || INVALID.test(prefix))return false;
  const sourceKeys=new Set<string>();const targetKeys=new Set<string>();
  const occupiedKeys=new Set(occupied.map(s=>s.toUpperCase()));
  for(const source of sources){const target=prefix+source;
    if(!safeComponent(source) || !safeComponent(target))return false;
    const sk=source.toUpperCase(),tk=target.toUpperCase();
    if(sk===tk || sourceKeys.has(sk) || targetKeys.has(tk) || occupiedKeys.has(tk))return false;
    sourceKeys.add(sk);targetKeys.add(tk);
  }
  return true;
}

export class DemoModel {
  saved:string;
  draft:string;
  version=1;
  query='';
  results:string[]=[];
  plan:[string,string][]=[];
  confirmed=false;
  theme:Theme;
  density:Density;
  status='准备就绪：全部操作仅为内存模拟。';
  result='';
  private previewBinding:{prefix:string;results:string[];plan:[string,string][];occupied:string[]}|null=null;
  constructor(public readonly fixture:Fixture){
    this.saved=fixture.workspace.name;
    this.draft=this.saved;
    this.theme=fixture.settings.theme;
    this.density=fixture.settings.density;
  }
  get dirty(){return this.saved!==this.draft;}
  edit(value:string){this.draft=value;this.status=this.dirty?'存在未保存草稿。':'草稿与已保存版本一致。';}
  save(){const value=this.draft.trim();if(!value){this.status='名称不能为空，未保存。';return false;}
    // Increment only if the canonical saved value actually changes.
    if(value!==this.saved)this.version++;this.saved=value;this.draft=value;
    this.status=`已保存版本 v${this.version}（仅内存）。`;return true;}
  previewWorkspace(){this.result=`预览已保存版本 v${this.version}：${this.saved}｜目标：浏览器、文档目录${this.dirty?'；注意：未保存修改不在本次预览内':''}。不执行。`;return this.result;}
  search(query:string){this.query=query;const q=query.trim();
    this.results=this.fixture.files.filter(f=>q&&f.name.includes(q)).map(f=>f.name);this.plan=[];this.confirmed=false;this.previewBinding=null;
    this.status=this.results.length?`找到 ${this.results.length} 个合成结果。`:'无匹配；不会生成重命名计划。';
    this.result=this.results.length?this.results.join('、'):'无匹配';return this.results;}
  previewRename(prefix:string=this.fixture.rename_prefix){this.plan=[];this.confirmed=false;this.previewBinding=null;
    if(!this.results.length){this.status='未选择任何结果，无法预览。';return this.plan;}
    if(!validPreview(prefix,this.results,this.fixture.files.map(f=>f.name))){
      this.status='重命名预览已拒绝：名称不安全或目标冲突；未写入文件。';
      this.result='';return this.plan;
    }
    this.plan=this.results.map(s=>[s,prefix+s] as [string,string]);
    // V07: confirmation only applies to the exact previewed fixture snapshot.
    this.previewBinding={prefix,results:[...this.results],plan:this.plan.map(p=>[...p] as [string,string]),
      occupied:this.fixture.files.map(f=>f.name)};
    this.status=`仅预览 ${this.plan.length} 条重命名计划；未写入文件。`;
    this.result=this.plan.map(([a,b])=>`${a} → ${b}`).join('\n');return this.plan;}
  confirmRename(){if(!this.plan.length){this.status='没有有效预览，禁止模拟确认。';return false;}
    if(this.confirmed){this.status='该模拟计划已经确认过，拒绝重复提交。';return false;}
    const b=this.previewBinding;const occupied=this.fixture.files.map(f=>f.name);
    if(!b || JSON.stringify(b.results)!==JSON.stringify(this.results) ||
       JSON.stringify(b.plan)!==JSON.stringify(this.plan) ||
       JSON.stringify(b.occupied)!==JSON.stringify(occupied) ||
       !validPreview(b.prefix,this.results,occupied)){
      this.plan=[];this.previewBinding=null;this.result='';
      this.status='预览已失效：文件列表或计划发生变化，请重新预览。';return false;
    }
    this.confirmed=true;this.status='已记录一次模拟确认；未执行任何真实文件操作。';return true;}
  cancelDemo(){const c=this.fixture.cancel_case;
    this.status=this.result=`停止后续项目（演示）：${c.succeeded} 成功、${c.unknown} 未知、${c.not_attempted} 未执行。未知项禁止自动重试。`;
    return this.status;}
  setTheme(v:Theme){this.theme=v;this.status='主题演示设置已调整（仅内存）。';}
  setDensity(v:Density){this.density=v;this.status='密度演示设置已调整（仅内存）。';}
  resetSettings(){this.theme=this.fixture.settings.theme;this.density=this.fixture.settings.density;
    this.status='界面偏好已恢复演示默认（仅内存），未触及业务数据。';}
  snapshot(){return {saved:this.saved,draft:this.draft,dirty:this.dirty,version:this.version,query:this.query,
    results:this.results,plan:this.plan,confirmed:this.confirmed,theme:this.theme,density:this.density,
    status:this.status,result:this.result};}
}
