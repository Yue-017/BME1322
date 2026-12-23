(function(){
const root = document.querySelector('main');
const labels={candidate:'候选',planned:'正式申请',submitted:'已提交',decided:'已出结果'};
const blank=()=>({profile:{},projects:[],tasks:[],watches:[],alerts:[],version:0});
let transcriptFormDraft=null;
let model=blank(), ready=false, focus='', screen='', polling=false, pendingCourses=[];
const query=new URLSearchParams(location.search);
const mk=(tag,text)=>{const el=document.createElement(tag);if(text!=null)el.textContent=text;return el;};
const link=(url,text)=>{const el=mk('a',text);try{const a=new URL(url);if(/^https?:$/.test(a.protocol)){el.href=a.href;el.target='_blank';el.rel='noopener noreferrer';}}catch{}return el;};
const text=(id,value)=>{$(id).textContent=value};
const service=(path,body)=>postLocal('workspace/'+path,body);
const get=()=>fetch('/api/workspace',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('工作台读取失败。');return r.json()});
function button(label, action, css='secondary'){
    const el=mk('button',label);el.type='button';el.className=css;
    el.onclick=async()=>{el.disabled=true;try{await action()}catch(e){notice(el,e.message)}finally{el.disabled=false}};
    return el;
}
function notice(el,message){
    const line=mk('p',message);line.className='hint';line.setAttribute('role','status');
    if(el.nextElementSibling?.dataset.workspaceNotice==='true')el.nextElementSibling.remove();
    line.dataset.workspaceNotice='true';el.after(line);
}
function selected(){return model.projects.find(p=>p.id===focus)||model.projects[0];}
function refresh(force=true){
    return get().then(data=>{
        const changed=data.version!==model.version||!ready;
        model=data;
        state.goals=data.projects.map(p=>({...p}));
        state.profile={...state.profile,college:data.profile.institution,major:data.profile.major,goals:data.profile.goals};
        ready=true;
        if(force||changed){
            if(screen==='profile')renderProfile();
            if(screen==='tasks')renderTasks();
            if(screen==='calendar')renderCalendar();
            if(screen==='chat')renderChatProjects();
            if(screen==='search')renderProjects();
            if(screen==='advice')renderAdvice();
        }
        return data;
    });
}
const scalar={institution:'college',gpa_scale:'scale',gpa:'gpa',name:'name',timezone:'timezone',language:'language',
    major:'major',cv:'cv',ps:'ps',recommendations:'recommendations',research:'research',internships:'internships',goals:'goals',
    coursework:'coursework',course_descriptions:'course_descriptions',recognized_courses:'recognized_courses',recognized_ap:'recognized_ap',
    career:'career',interests:'interests',practice:'practice',budget:'budget',currency:'currency',months:'months',mode:'mode'};
const flagNames={english_first:'英语是第一语言',english_degree:'学位全程英语授课',english_only:'唯一授课语言为英语',
    english_country:'院校所在国家或地区的主要通用语言是英语',bme_degree:'本科专业属于 BME',
    waiver_excluded_program:'联合培养或合作办学'};
const extra=$('exam-extra');
function inputLabel(label,name,type,values,container=extra){
    const wrap=mk('label',label);
    const input=mk(values?'select':'input');input.name=name;
    if(values)for(const [value,caption] of Object.entries(values))input.add(new Option(caption,value));
    else{input.type=type;if(type==='number'){input.min='0';input.step='any';}}
    wrap.append(input);container.append(wrap);
}
const tri={'':'待补充','yes':'是','no':'否'};
for(const [name,label] of Object.entries(flagNames))inputLabel(label,name,null,tri);
for(const [name,label] of [['english_fulltime_months','英语全日制学习月数'],['research_months','科研月数'],['internships_months','实习月数']])inputLabel(label,name,'number');
for(const exam of ['toefl','ielts']){
    const fields=$(exam+'Fields');
    for(const [field,label] of [['listening','听力'],['speaking','口语'],['reading','阅读'],['writing','写作']])
        inputLabel(label,exam+'_'+field,'number',null,fields);
    inputLabel('分数是否来自同一场考试',exam+'_single_sitting',null,tri,fields);
    form.elements[exam].addEventListener('input',()=>syncExamDetails(exam));
}
for(const [field,label] of [['verbal','语文'],['quantitative','数学'],['writing','写作']])inputLabel('GRE '+label,'gre_'+field,'number');
const decimal=v=>{const s=String(v??'').trim();return /^[0-9]+(?:\.\d+)?$/.test(s)?Number(s):null;};
const toFlag=v=>v==='yes'?true:v==='no'?false:null;
function syncExamDetails(exam){
    const visible=decimal(form.elements[exam].value)!==null;
    const details=$(exam+'Details');
    details.hidden=!visible;
    details.disabled=!visible;
}
function fill(){
    const p=model.profile;
    for(const [key,name] of Object.entries(scalar))if(form.elements[name])form.elements[name].value=p[key]??(key==='timezone'?localZone:'');
    for(const name of Object.keys(flagNames))form.elements[name].value=p[name]==null?'':p[name]?'yes':'no';
    for(const name of ['english_fulltime_months','research_months','internships_months'])form.elements[name].value=p[name]??'';
    form.elements.coursework_complete.checked=!!p.coursework_complete;
    for(const exam of ['toefl','ielts','gre']){
        form.elements[exam].value=p[exam]?.total??'';
        for(const [key,value] of Object.entries(p[exam]||{})){
            const field=form.elements[exam+'_'+key];
            if(field)field.value=typeof value==='boolean'?value?'yes':'no':value??'';
        }
    }
    for(const exam of ['toefl','ielts'])syncExamDetails(exam);
}
function collect(){
    const data=new FormData(form), p={};
    for(const [key,name] of Object.entries(scalar))p[key]=['gpa','gpa_scale','budget','months'].includes(key)?decimal(data.get(name)):String(data.get(name)||'').trim();
    if(!p.gpa&&String(data.get('gpa')||'').includes('/'))[p.gpa,p.gpa_scale]=String(data.get('gpa')).split('/').map(decimal);
    for(const name of Object.keys(flagNames))p[name]=toFlag(data.get(name));
    for(const name of ['english_fulltime_months','research_months','internships_months'])p[name]=decimal(data.get(name));
    p.coursework_complete=data.has('coursework_complete');
    for(const exam of ['toefl','ielts','gre']){
        const total=decimal(data.get(exam));
        p[exam]={total,applicable:total!==null};
        for(const metric of exam==='gre'?['verbal','quantitative','writing']:['reading','listening','speaking','writing'])
            p[exam][metric]=decimal(data.get(exam+'_'+metric));
        if(exam==='gre'&&p[exam].total===null){
            const raw=String(data.get('gre')||'').split('/').map(decimal);
            if(raw.length>=2&&raw[0]!==null&&raw[1]!==null)Object.assign(p.gre,{total:raw[0]+raw[1],verbal:raw[0],quantitative:raw[1],writing:raw[2]??null,applicable:true});
        }
        if(exam!=='gre'){
            for(const field of ['version','test_date','report_date'])p[exam][field]=String(data.get(exam+'_'+field)||'');
            p[exam].single_sitting=toFlag(data.get(exam+'_single_sitting'));
        }
    }
    p.toefl.scale=decimal(data.get('toefl_scale'));
    return p;
}
form.onsubmit=async e=>{
    e.preventDefault();
    text('profileSaveStatus','正在保存并重新评估已收藏项目…');
    try{await service('profile',collect());await refresh();text('profileSaveStatus','已保存申请档案。');go('profile')}
    catch(error){text('profileSaveStatus',error.message)}
};
function renderProfile(){
    const p=model.profile, box=$('profileView');box.replaceChildren();
    const mapping={institution:'本科院校',gpa_scale:'GPA 满分',career:'职业目标',interests:'技术方向',practice:'实践需求',
        budget:'学费预算',currency:'币种',months:'就读月数上限',mode:'培养类型',coursework:'已修课程',course_descriptions:'已确认的课程描述'};
    const entries={...p};
    for(const exam of ['toefl','ielts','gre']){
        const result=p[exam];
        entries[exam]='';
        if(result?.total==null)continue;
        const version=form.elements[exam+'_version'];
        const caption=version&&Array.from(version.options).find(option=>option.value===result.version&&result.version)?.text;
        const sections=[['listening','听力'],['speaking','口语'],['reading','阅读'],['writing','写作']]
            .filter(([field])=>exam!=='gre'&&result[field]!=null).map(([field,label])=>label+' '+result[field]);
        entries[exam]=[String(result.total)+(result.scale?'/'+result.scale:''),caption,result.test_date,...sections].filter(Boolean).join(' · ');
    }
    for(const [key,value] of Object.entries(entries)){
        if((!mapping[key]&&!names[key])||typeof value==='object'||!value)continue;
        const row=mk('div');row.className='profileline';row.append(mk('b',mapping[key]||names[key]),String(value));box.append(row);
    }
    if(!box.children.length)box.append(mk('p','暂无已保存档案。'));
    renderPending();
}
function renderPending(){
    const box=$('profilePending');box.replaceChildren();
    if(!pendingCourses.length)return;
    const card=mk('div');card.className='panel';card.append(mk('h3','确认从成绩单提取的课程'));
    const candidates=[];
    const courseStatuses={in_progress:'在修',planned:'计划修读',not_completed:'未完成'};
    const completed=pendingCourses.filter(course=>!courseStatuses[course.status]).length;
    card.append(mk('p','识别 '+pendingCourses.length+' 门课程，可加入已修课程 '+completed+' 门。'));
    for(const course of pendingCourses){
        const label=mk('label');label.className='transcript-course';
        const check=mk('input');check.type='checkbox';
        const status=courseStatuses[course.status];
        check.checked=!status;check.disabled=!!status;
        candidates.push({check,course});
        label.append(check,mk('span',[course.code,course.title,course.description].filter(Boolean).join(' · ')));
        if(status)label.append(statusBadge(status));
        card.append(label);
    }
    card.append(button('确认加入申请档案',async()=>{
        const chosen=candidates.filter(x=>x.check.checked).map(x=>x.course);
        if(!chosen.length)return;
        await service('courses',{coursework:chosen.map(c=>c.title).join('\n'),
            course_descriptions:chosen.filter(c=>c.description).map(c=>c.title+' | '+c.description.replace(/\s+/g,' ')).join('\n')});
        const merged=await refresh();
        if(transcriptFormDraft){
            transcriptFormDraft.set('coursework',merged.profile.coursework||'');
            transcriptFormDraft.set('course_descriptions',merged.profile.course_descriptions||'');
        }
        pendingCourses=[];renderPending();
    },'primary'),button('取消',()=>{pendingCourses=[];renderPending()}));
    card.querySelector('button.primary').disabled=completed===0;
    box.append(card);
}
async function extractCourses(id){
    try{
        const data=await postLocal('course-document',{id});
        pendingCourses=data.courses;
        renderPending();
        if(!pendingCourses.length){text('materialStatus','未能识别出课程，可在填写信息中手动填写。');return;}
        go('profile');
    }catch(e){text('materialStatus',e.message)}
}
$('profileTranscriptUpload').onclick=async()=>{
    const file=$('profileTranscript').files[0];
    const status=$('profileTranscriptStatus'), submit=$('profileTranscriptUpload');
    if(!file||file.size===0||file.size>10*1024*1024){
        status.textContent='请选择大于 0 且不超过 10 MB 的成绩单。';return;
    }
    transcriptFormDraft=new FormData(form);
    submit.disabled=true;status.textContent='正在本机保存和提取课程…';
    try{
        const upload=await materialRequest('/api/materials',{method:'POST',headers:{
            'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name),'X-Material-Type':'transcript',
        },body:file});
        const data=await postLocal('course-document',{id:upload.id});
        pendingCourses=data.courses;
        renderPending();
        if(!pendingCourses.length){
            status.textContent='成绩单已保存，未识别出课程。可在已修课程栏手动填写。';return;
        }
        status.textContent='提取完成，请在个人已知情况确认课程。';
        $('profileTranscript').value='';
        go('profile');
    }catch(error){status.textContent=error.message}
    finally{submit.disabled=false}
};

async function shortlist(program,term,known){
    try{
        if(!term)throw Error('请填写申请季。');
        const p=known||await service('project',{program_id:program,term});
        focus=p.id; await refresh();
        go('search');
        text('planStatus','已收藏，正在核对官网和档案。');
        try{
            const checked=await service('check',{id:p.id});
            text('planStatus',checked.audit_failure?'候选项目已保存。本轮未能读取官网，结果可在项目卡片中查看。':'候选项目已评估，尚未生成待办。');
        }
        catch(error){text('planStatus','候选项目已保存。'+error.message);}
        await refresh();
    }catch(error){text('planStatus',error.message)}
}
async function shortlistUrl(url,title,term){
    const name=window.prompt('请确认这个官网对应的具体学位项目名称',title);
    if(!name)return;
    try{
        const project=await service('project-url',{url,name,term});
        await shortlist(project.program_id,term,project);
    }catch(error){text('planStatus',error.message)}
}
async function changeStage(project,target){
    let outcome='';
    if(target==='decided'){
        outcome=window.prompt('填写校方公布的结果（录取、拒绝、候补等）')||'';
        if(!outcome.trim())return;
    }
    const question=target==='planned'?'确认加入正式申请？确认后才会生成材料待办与申请日程。':'确认将项目标为「'+labels[target]+'」？';
    if(!window.confirm(question))return;
    await service('transition',{id:project.id,stage:target,confirmed:true,outcome});await refresh();
}
function renderProjects(){
    const box=$('workspaceProjects');box.replaceChildren(mk('h3','已收藏项目与官网核查'));
    if(!model.projects.length){box.append(mk('p','尚未收藏项目。'));return;}
    for(const p of model.projects){
        const detail=mk('details');detail.open=p.id===focus;detail.append(mk('summary',p.name+' · '+p.term+' · '+labels[p.stage]));
        detail.ontoggle=()=>{if(detail.open)focus=p.id};
        detail.append(link(p.url,'项目官网 ↗'),mk('p',p.decision?'资格评估：'+p.decision.overall:'尚未完成核查。'));
        detail.append(button('核查官网',async()=>{await service('check',{id:p.id});await refresh()}));
        if(p.sources?.length){
            const sources=mk('details');sources.append(mk('summary','本次核查的官网来源'));
            for(const url of p.sources){const line=mk('p');line.append(link(url,url));sources.append(line);}
            detail.append(sources);
        }
        detail.append(button('查看项目卡片',()=>{
            focus=p.id;go('advice');
            const card=[...$('projectCards').querySelectorAll('[data-project-id]')].find(item=>item.dataset.projectId===p.id);
            card?.scrollIntoView({block:'start'});
            if(!p.decision&&!p.audit_failure)card?.querySelector('[data-project-check]')?.click();
        }));
        const watch=model.watches.find(item=>item.id===p.id);
        detail.append(button(watch?'关闭监测':'开启监测',async()=>{await postLocal('decisions/watch',{id:p.id,enabled:!watch});await refresh()}));
        if(watch){
            detail.append(mk('p',watch.message),button('立即检查变更',async()=>{await postLocal('decisions/check',{id:p.id});await refresh()}));
        }
        for(const item of model.alerts.filter(x=>x.project_id===p.id).slice(0,5)){
            const notice=mk('details');notice.append(mk('summary',item.seen?'已读变更':'官网变更提醒'));
            for(const change of item.changes){
                notice.append(mk('p',change.label+' · '+change.impact),link(change.after.url,'最新官网依据 ↗'));
            }
            if(!item.seen)notice.append(button('标为已读',async()=>{await postLocal('decisions/seen',{id:item.id});await refresh()}));
            detail.append(notice);
        }
        box.append(detail);
    }
}
function statusBadge(status){
    const badge=mk('span',status);badge.className='project-badge';badge.dataset.status=status;
    return badge;
}
function qualificationRow(row){
    const block=mk('div');block.className='project-check';
    const heading=mk('div');heading.className='row';
    heading.append(mk('strong',row.label),statusBadge(row.display_status||row.status));
    block.append(heading,mk('p',row.reason));
    if(row.official_threshold)block.append(mk('p',(row.threshold_label||'官网总分线')+'：'+row.official_threshold));
    if(row.sources?.length||row.question||row.evidence_status||row.course_evidence?.length){
        const evidence=mk('details');evidence.append(mk('summary','核查依据'));
        if(row.evidence_status)evidence.append(mk('p',row.evidence_status));
        if(row.question)evidence.append(mk('p',row.question));
        for(const url of row.sources||[])evidence.append(link(url,'官网依据 ↗'),' ');
        for(const item of row.course_evidence||[]){
            const rule=mk('p',item.name+(item.policy==='preferred'?' · 建议准备':item.policy==='required'?' · 必需':'')+' · '+item.quote+' ');
            rule.append(link(item.url,'官网原文 ↗'));evidence.append(rule);
        }
        block.append(evidence);
    }
    return block;
}
function projectLanguage(rows){
    const overall=rows.find(row=>row.field==='language');
    if(!overall)return null;
    const block=qualificationRow({...overall,label:'语言要求'});
    const exams=mk('div');exams.className='project-language-exams';
    for(const field of ['toefl','ielts']){
        const row=rows.find(result=>result.field===field);
        if(!row)continue;
        const exam=model.profile[field]||{};
        const version=form.elements[field+'_version'];
        const parts=[exam.total==null?'未填写总分':String(exam.total)+(exam.scale?'/'+exam.scale:''),
                     exam.version?Array.from(version.options).find(option=>option.value===exam.version)?.text:'',exam.test_date];
        const detail=qualificationRow({...row,question:null});
        detail.children[0].after(mk('p','档案成绩 · '+parts.filter(Boolean).join(' · ')));
        if(row.input_required){
            detail.append(button('到档案补充 '+row.label,()=>{
                go('form');
                const missing=['reading','listening','speaking','writing'].find(part=>exam[part]==null);
                const suffix=exam.total==null?'':!exam.version?'_version':!exam.test_date?'_test_date':!exam.scale?'_scale':missing?'_'+missing:'_report_date';
                const target=form.elements[field+suffix];
                if(target.closest('details'))target.closest('details').open=true;
                target.focus();
            }));
        }
        exams.append(detail);
    }
    block.append(exams);
    return block;
}

function interestComparison(fit){
    const dimension=fit.dimensions['课程与兴趣'];
    const box=mk('div',dimension.score==null?dimension.reason:dimension.score+'/100 · '+dimension.reason);
    for(const source of dimension.evidence||[]){
        const row=mk('p');row.append(link(source.url,source.text+' ↗'));box.append(row);
    }
    return box;
}

function completedCourseComparison(fit){
    const {total,related,has_project_topics,evidence=[]}=fit.course_background;
    if(!total)return mk('p','档案尚无已确认的课程。上传成绩单后可确认加入。');
    if(!has_project_topics)return mk('p','已读取 '+total+' 门已修课，缺少可对照的官网课程主题。');
    const box=mk('div','已读取 '+total+' 门已修课，'+related.length+' 门与已核实的项目课程主题相关。');
    if(evidence.length){
        const details=mk('details');details.append(mk('summary','查看已修课与官网条目的对应依据'));
        for(const match of evidence){
            const entry=mk('p',match.title+' · '+match.topics.join('、')+' ');
            entry.append(link(match.url,match.text+' ↗'));details.append(entry);
        }
        box.append(details);
    }else if(related.length)box.append(mk('p',related.join('、')));
    return box;
}

async function checkProject(id){
    const result=await service('check',{id});
    await refresh();
    return result;
}
function projectMaterials(project){
    const pane=mk('div');pane.className='project-materials';pane.append(mk('h4','材料完成情况'));
    pane.append(recommendationCell((project.official_materials||[]).find(item=>item.key==='recommendations')));
    const tasks=model.tasks.filter(task=>task.project===project.id&&task.kind==='material');
    const covered=new Set();
    const materialTitle=(title,key)=>key==='sop'?title+'（PS/SOP）':key==='resume'?title+'（CV）':title;
    for(const task of tasks){
        const key=task.id.split(':material:')[1]?.split(':')[0];
        if(key)covered.add(key);
        const line=mk('div');line.className='task'+(task.status==='done'?' done':'');
        const title=materialTitle(task.title,key);
        const checked=mk('input');checked.type='checkbox';checked.checked=task.status==='done';
        checked.setAttribute('aria-label','完成 '+title+' · '+project.name);
        checked.onchange=async()=>{
            checked.disabled=true;
            try{await service('task',{id:task.id,status:checked.checked?'done':'open'});await refresh()}
            catch(error){checked.checked=!checked.checked;notice(line,error.message)}
            finally{checked.disabled=false}
        };
        line.append(checked,mk('span',title),statusBadge(task.status==='done'?'已完成':'待准备'));
        if(task.total>1&&!task.group_total)line.append(mk('small',task.count+'/'+task.total));
        if(task.url)line.append(link(task.url,'来源 ↗'));
        pane.append(line);
    }
    const policyPriority={required:0,preferred:1,optional:2};
    const official=(project.official_materials||[]).filter(item=>item.key!=='recommendations')
        .sort((a,b)=>policyPriority[a.policy]-policyPriority[b.policy]);
    for(const material of official){
        if(covered.has(material.key))continue;
        covered.add(material.key);
        const status=material.policy==='required'
            ? (project.stage==='candidate'?'官网必交 · 候选未排计划':'尚未列入待办')
            : material.policy==='preferred'?'官网建议提交':'官网可选';
        const line=mk('div');line.className='task';
        const title=materialTitle(material.name,material.key);
        line.append(mk('span',title+(material.count>1?' · '+material.count+' 份':'')),statusBadge(status));
        if(material.url)line.append(link(material.url,'来源 ↗'));
        pane.append(line);
    }
    if(pane.children.length===2)pane.append(mk('p',project.stage==='candidate'?'确认正式申请后可跟踪材料进度。':'暂无其他已确认的材料事项。'));
    return pane;
}

function evidenceDates(project){
    const box=mk('div'), seen=new Set();
    const raw=project.official_dates||project.deadlines||[];
    const rows=raw.length?raw:project.date_hints||[];
    if(!rows.length)return mk('p','截止日期待核实 · 请查看项目官网');
    if(project.date_conflict)box.append(mk('strong','同轮日期冲突，请核对官网'));
    for(const r of [...rows].sort((a,b)=>a.date.localeCompare(b.date))){
        const label=r.round||({priority:'优先轮',regular:'常规轮',final:'最终截止',unknown:'轮次待核实'})[r.kind]||'截止日期';
        const status=!raw.length?'目录线索'+(r.checked?' · '+r.checked+' 记录':'')+'，待复核':
            r.applicable===false?'适用范围待核对':r.reviewed_on?'历史记录 · '+r.reviewed_on:
            r.recovered?'官网原文提取':'官网核查';
        const title=[r.category,label,r.date,status].filter(Boolean).join(' · ');
        if(seen.has(title))continue;
        seen.add(title);
        const line=mk('p'); line.append(link(r.url,title+' ↗'));
        if(r.quote||r.note)line.title=r.quote||r.note;
        box.append(line);
    }
    if(!raw.length||raw.some(r=>r.applicable===false))box.append(mk('small','目录线索及适用范围待核对的日期不会自动写入日历。'));
    return box;
}
function recommendationCell(rule){
    const row=mk('div','推荐信 · ');
    if(!rule){row.append('尚未核实官网要求');return row;}
    if(rule.conflict){row.append('适用来源冲突'+(rule.alternatives?.length?'（'+rule.alternatives.join('／')+' 封）':''));}
    else{
        const count=rule.count==null?(rule.maximum?'最多 '+rule.maximum+' 封':'份数待核对'):
            rule.count_kind==='range'?(rule.count+'–'+rule.maximum+' 封'):
            (rule.count_kind==='minimum'?'至少 ':'')+rule.count+' 封';
        if(rule.policy==='required')row.append('必交 · '+count);
        else if(rule.policy==='not_accepted')row.append('官网不接收');
        else if(rule.policy==='not_required')row.append('官网明确无需提交');
        else if(['preferred','optional'].includes(rule.policy))row.append('可选'+((rule.maximum||rule.count)?' · '+count:''));
        else row.append('官网是否必交待核对'+(rule.count?' · '+count:''));
    }
    if(rule.reviewed_on)row.append(' · 历史记录 '+rule.reviewed_on);
    if(rule.url)row.append(' ',link(rule.url,'官网依据 ↗'));
    if(rule.quote)row.title=rule.quote;
    return row;
}
let lastComparison=null, comparisonRequest=0, evidenceBatch=null;
function projectsWithEvidenceGaps(){
    return model.projects.filter(project=>['candidate','planned'].includes(project.stage)&&
        (!project.decision||project.audit_failure||Object.keys(project.audit?.evidence_gaps||{}).length));
}

async function recheckEvidenceGaps(){
    if(evidenceBatch?.running)return;
    const projects=projectsWithEvidenceGaps();
    evidenceBatch={running:true,message:''};
    let read=0,failed=0;
    for(const [index,project] of projects.entries()){
        evidenceBatch.message=`正在补查 ${index+1}/${projects.length} · ${project.name}`;
        if(screen==='advice')renderAdvice();
        try{
            const result=await service('check',{id:project.id});
            if(result.audit_failure)failed++;
            else read++;
        }catch{failed++;}
    }
    evidenceBatch={running:false,message:`已完成 ${projects.length} 个项目的核查尝试，${read} 个返回核查结果，${failed} 个未能完成。剩余缺项可展开各项目的核查记录。`};
    await refresh();
}

function renderAdvice(){
    const choices=$('compareChoices');
    const ids=new Set([...choices.querySelectorAll(':checked')].map(el=>el.value));
    choices.replaceChildren();
    const cards=$('projectCards');
    const unfinished=model.tasks.filter(t=>t.project&&t.status!=='done').length;
    const summary=mk('div');summary.className='project-summary';
    summary.append(mk('strong',model.projects.length+' 个项目 · '+unfinished+' 项待办'));
    if(model.profile.interests)summary.append(mk('p','课程兴趣：'+model.profile.interests));
    const suggestions=mk('div');
    summary.append(button('根据档案推荐项目',async()=>{
        const result=await service('agent',{question:'根据我的背景推荐项目',term:$('cycle').value});
        const body=mk('p');write(body,result.answer);suggestions.replaceChildren(body);
        for(const id of result.ids||[])suggestions.append(button('收藏 '+(catalogPrograms.find(p=>p.program_id===id)?.name||id),()=>shortlist(id,$('cycle').value)));
    }),suggestions);
    const pending=projectsWithEvidenceGaps().length;
    if(pending||evidenceBatch?.running){
        const repair=button('批量补查官网缺项'+(pending?'（'+pending+' 个项目）':''),recheckEvidenceGaps);
        repair.disabled=!!evidenceBatch?.running;
        summary.append(repair);
    }
    if(evidenceBatch){
        const feedback=mk('p',evidenceBatch.message);feedback.setAttribute('role','status');summary.append(feedback);
    }
    cards.replaceChildren(summary);
    if(!model.projects.length)cards.append(mk('p','从项目搜索收藏后，可以在这里查看资格和材料进度。'));
    for(const item of model.projects){
        const card=mk('article');card.className='project-card';card.dataset.projectId=item.id;
        const top=mk('div');top.className='row';top.append(mk('h3',item.name),link(item.url,'项目官网 ↗'));
        const overview=mk('p');overview.append(statusBadge(labels[item.stage]),'　'+item.term+
            (item.stage==='candidate'?'':' · 材料 '+item.progress.done+'/'+item.progress.total));
        card.append(top,overview);
        const dates=model.tasks.filter(t=>t.project===item.id&&t.kind==='deadline'&&t.due).sort((a,b)=>a.due.localeCompare(b.due));
        if(dates.length)card.append(mk('p',dates.map(t=>t.due+' '+t.title).join(' · ')));
        if(!dates.length||item.date_conflict||item.official_dates?.some(r=>r.applicable===false)){
            card.append(evidenceDates(item));
        }
        if(item.feature_highlights?.length){
            const topics=mk('p','培养方向与课程　');
            for(const feature of item.feature_highlights)topics.append(link(feature.url,feature.value+' ↗'),'　');
            card.append(topics);
        }
        if(item.decision){
            const group=mk('div');const title=mk('div');title.className='row project-check';
            const outcome=item.decision.overall==='待确认'?'部分条款待核对':item.decision.overall;
            title.append(mk('strong','申请条件'),statusBadge(outcome));group.append(title);
            const lower=mk('details');lower.append(mk('summary','其他申请条件'));
            for(const key of ['gpa','language','gre']){
                if(key==='language'){
                    const language=projectLanguage(item.decision.rows);
                    if(language)group.append(language);
                    continue;
                }
                const row=item.decision.rows.find(result=>result.field===key);
                if(row)group.append(qualificationRow(row));
            }
            for(const row of item.decision.rows){
                if(row.field==='background')lower.append(qualificationRow(row));
            }
            if(lower.children.length>1)group.append(lower);
            card.append(group);
            const label=mk('label'), field=mk('input');field.type='checkbox';field.value=item.id;field.checked=ids.has(item.id);
            label.append(field,' '+item.name);choices.append(label);
        } else card.append(mk('p','官网核查尚未完成。'));
        if(item.course_fit){
            const courseGroup=mk('details');courseGroup.append(mk('summary','课程匹配与入学先修课'));
            for(const [label,view] of [['课程与兴趣',interestComparison],['已修课程关联',completedCourseComparison]]){
                const block=mk('div');block.className='project-check';block.append(mk('strong',label),view(item.course_fit));courseGroup.append(block);
            }
            const prerequisite=item.decision?.rows.find(row=>row.field==='prerequisites');
            if(prerequisite)courseGroup.append(qualificationRow({...prerequisite,label:'入学先修课'}));
            card.append(courseGroup);
        }
        card.append(projectMaterials(item));
        const actions=mk('div');actions.className='project-actions';
        const transitions={candidate:['planned','确认加入正式申请'],planned:['submitted','标记已提交'],submitted:['decided','记录结果']};
        if(transitions[item.stage]){
            const [next,label]=transitions[item.stage];
            actions.append(button(label,()=>changeStage(item,next),'primary'));
        }
        const check=button(item.audit?.checked||item.audit_failure?'重新核查官网':'核查官网',()=>checkProject(item.id));
        check.dataset.projectCheck='true';
        actions.append(check);
        if(item.sources?.length||item.audit?.unavailable?.length||item.audit_failure){
            const trace=mk('details');trace.append(mk('summary','官网核查记录'));
            if(item.audit?.checked)trace.append(mk('p','上次核查 · '+new Date(item.audit.checked*1000).toLocaleString('zh-CN')));
            if(item.audit?.reviewed)trace.append(mk('p','包含已有官网复核资料。'));
            if(item.audit?.rounds)trace.append(mk('p','本轮已按主题补查 '+item.audit.rounds+' 轮。'));
            if(item.audit?.search_failed)trace.append(mk('p','部分检索请求失败，已保留可读取的官网证据。'));
            if(item.audit?.extraction_failed)trace.append(mk('p','模型未完成提取。请核对已有原文和历史记录。'));
            const gapLabels={deadlines:'截止日期',toefl:'TOEFL',ielts:'IELTS',features:'课程',prerequisites:'入学先修课',materials:'申请材料',recommendations:'推荐信'};
            const resolved=(item.audit?.resolved||[]).filter(k=>gapLabels[k]).map(k=>gapLabels[k]);
            if(resolved.length)trace.append(mk('p','补查已解决 · '+resolved.join('、')));
            for(const [field,reason] of Object.entries(item.audit?.evidence_gaps||{}))trace.append(mk('p',gapLabels[field]+' · '+reason));
            for(const url of item.sources||[]){
                const row=mk('p',item.audit?.tavily_sources?.includes(url)?'Tavily 读取 · ':'');
                row.append(link(url,url));trace.append(row);
            }
            for(const url of item.audit_failure?.unavailable||item.audit?.unavailable||[]){const row=mk('p','未能读取 · ');row.append(link(url,url));trace.append(row);}
            for(const [field,label] of [['deadlines','补查截止日期'],['recommendations','补查推荐信'],['features','补查培养方向与课程'],['prerequisites','补查入学先修课'],['toefl','补查语言政策']]){
                const urls=item.audit?.search_topics?.[field]||[];
                if(!urls.length)continue;
                const row=mk('p',label+' · ');
                urls.forEach((url,index)=>row.append(link(url,'候选来源 '+(index+1)+' ↗'),' '));trace.append(row);
            }
            card.append(trace);
        }
        if(item.audit_failure)actions.append(mk('p',item.decision?'本轮未能读取官网，当前显示已有证据。':'本轮未能读取官网。可打开核查记录查看来源，再重试。'));
        if(item.result)actions.append(mk('p','校方结果：'+item.result));
        card.append(actions);
        cards.append(card);
    }
    if(lastComparison&&lastComparison.version!==model.version&&lastComparison.ids.every(id=>ids.has(id))){
        renderComparison(lastComparison.ids);
    }
}
async function renderComparison(ids){
    const request=++comparisonRequest;
    const view=$('compareView');view.replaceChildren();
    lastComparison={ids,version:model.version};
    try{
        const data=await postLocal('decisions/compare',{ids});
        if(request!==comparisonRequest)return;
        const table=mk('table'), heading=mk('tr');heading.append(mk('th','比较维度'));
        for(const row of data.programs)heading.append(mk('th',row.target.name));
        table.append(heading);
        for(const [label,value] of [
            ['资格状态',p=>p.decision.overall],['推荐信',p=>recommendationCell(p.recommendations[0])],
            ['GRE',p=>p.gre.map(x=>({preferred:'建议提交，非必需',optional:'可选',required:'必交',not_required:'无需提交',not_accepted:'不接收'})[x.policy]||'待确认').join('、')||'待确认'],
            ...[['toefl','TOEFL'],['ielts','IELTS'],['language','语言要求（替代路径）']].map(([field,label])=>[label,p=>{
                const item=p.decision.rows?.find(row=>row.field===field);
                if(!item)return '待核查';
                const cell=mk('div',(item.display_status||item.status)+' · '+item.reason);
                if(item.official_threshold)cell.append(mk('p',(item.threshold_label||'官网总分线')+'：'+item.official_threshold));
                if(item.evidence_status)cell.append(mk('p',item.evidence_status));
                for(const url of (item.sources||[]).slice(0,2))cell.append(' ',link(url,'官网依据 ↗'));
                return cell;
            }]),
            ['日期',p=>evidenceDates(p)],
            ['综合匹配度',p=>p.fit.score==null
                ? (p.fit.coverage===1?'已有 1 项可对照，见下方分项':'目前没有可评分的维度，见下方原因')
                :p.fit.score+'/100（'+p.fit.coverage+' 项有证据）'],
            ['课程与兴趣',p=>interestComparison(p.fit)],
            ['已修课程关联',p=>completedCourseComparison(p.fit)],
            ['入学先修课',p=>{
                const item=p.decision.rows?.find(row=>row.field==='prerequisites');
                return item?qualificationRow({...item,label:'入学先修课'}):'尚未核实入学先修课。';
            }],
            ['匹配依据',p=>{
                const box=mk('div');
                for(const [name,dimension] of Object.entries(p.fit.dimensions)){
                    if(name==='课程与兴趣'||(name!=='本科知识储备'&&dimension.score==null&&!dimension.evidence?.length))continue;
                    const line=mk('p',name+'：'+(dimension.score==null?dimension.reason:dimension.score+' · '+dimension.reason));
                    for(const source of (dimension.evidence||[]).slice(0,3))line.append(' ',link(source.url,source.text+' ↗'));
                    box.append(line);
                }
                return box.children.length?box:'其他维度暂无可对照的证据。';
            }],
            ['材料进度',p=>p.progress==null?'待确认':p.progress+'%'],
        ]){
            const tr=mk('tr');tr.append(mk('th',label));for(const p of data.programs){const td=mk('td');td.append(value(p));tr.append(td);}table.append(tr);
        }
        view.append(table);
    }catch(error){if(request===comparisonRequest)view.append(mk('p',error.message));}
}
$('compareForm').onsubmit=e=>{
    e.preventDefault();
    renderComparison([...$('compareChoices').querySelectorAll(':checked')].map(field=>field.value));
};

function taskCard(task, calendar=false){
    const row=mk('div');row.className='task'+(task.status==='done'?' done':'');
    const p=model.projects.find(p=>p.id===task.project);
    const check=mk('input');check.type='checkbox';check.checked=task.status==='done';check.setAttribute('aria-label','完成 '+task.title);
    check.onchange=async()=>{try{await service('task',{id:task.id,status:check.checked?'done':'open'});await refresh()}catch(error){check.checked=!check.checked;notice(row,error.message)}};
    const title=mk('span',(p?p.name+' · ':calendar?'个人事项 · ':'')+task.title);
    if(task.risk)title.append(mk('small',' · '+task.risk));
    if(task.blocked&&task.status!=='done')title.append(mk('small',' · 有未完成前置任务'));
    if(task.url)title.append(' ',link(task.url,'来源 ↗'));
    const date=mk('input');date.type='date';date.value=task.due||'';date.style.width='auto';date.setAttribute('aria-label',task.title+' 计划日期');
    date.onchange=async()=>{try{await service('task',{id:task.id,due:date.value});await refresh()}catch(e){notice(row,e.message)}};
    const priority=mk('select');priority.setAttribute('aria-label',task.title+' 优先级');
    for(const [key,label] of [['low','低'],['normal','普通'],['high','高']])priority.add(new Option(label,key));
    priority.value=task.priority;
    priority.onchange=async()=>{try{await service('task',{id:task.id,priority:priority.value});await refresh()}catch(e){notice(row,e.message)}};
    row.append(check,title,date,priority);
    if(task.kind==='material'&&task.total!=null&&!task.group_total){
        const count=mk('input');count.type='number';count.min='0';count.max='100';count.value=task.count;count.style.width='60px';
        count.setAttribute('aria-label',task.title+' 已准备份数');
        count.onchange=async()=>{try{await service('task',{id:task.id,count:Number(count.value)});await refresh()}catch(e){notice(row,e.message)}};
        row.append(count,mk('small','/ '+task.total));
    }
    if(task.kind==='manual')row.append(button('删除',async()=>{if(window.confirm('确认删除该手动事项？')){await service('task',{id:task.id,remove:true});await refresh();}}));
    return row;
}
function renderTasks(){
    const list=$('taskList');list.replaceChildren();
    const ranking={high:0,normal:1,low:2};
    for(const task of [...model.tasks].sort((a,b)=>(a.status==='done')-(b.status==='done')||ranking[a.priority]-ranking[b.priority]||(a.due||'9999').localeCompare(b.due||'9999'))){
        list.append(taskCard(task));
    }
    if(!list.children.length)list.append(mk('p','暂无任务。候选项目确认加入正式申请后会生成材料清单。'));
}
function renderCalendar(){
    const y=current.getFullYear(),m=current.getMonth();text('month',y+' 年 '+(m+1)+' 月');
    const grid=$('calendarGrid'), list=$('eventList');
    grid.replaceChildren(); list.replaceChildren();
    for(const d of ['日','一','二','三','四','五','六']){const el=mk('div',d);el.className='week';grid.append(el);}
    for(let i=0;i<new Date(y,m,1).getDay();i++)grid.append(mk('div'));
    for(let d=1;d<=new Date(y,m+1,0).getDate();d++){
        const day=y+'-'+String(m+1).padStart(2,'0')+'-'+String(d).padStart(2,'0');
        const items=model.tasks.filter(t=>t.due===day);
        const cell=mk('div',d);cell.className=items.length?'day event':'day';
        for(const task of items){
            const label=mk('div');label.className='calendar-task';
            const project=model.projects.find(p=>p.id===task.project);
            label.append(mk('b',project?.name.split(' · ')[0]||'个人事项'),(task.status==='done'?'✓ ':'')+task.title);
            cell.append(label);
        }
        grid.append(cell);
    }
    for(const task of model.tasks.filter(t=>t.due).sort((a,b)=>a.due.localeCompare(b.due)))list.append(taskCard(task,true));
    const unscheduled=model.tasks.filter(t=>!t.due&&t.project&&t.status!=='done');
    if(unscheduled.length){
        list.append(mk('h3','尚未安排日期'));
        for(const task of unscheduled)list.append(taskCard(task,true));
    }
    const projects=$('calendarProject'), selectedId=projects.value;
    projects.replaceChildren(new Option('个人事项',''));
    for(const p of model.projects.filter(p=>p.stage!=='candidate'))projects.add(new Option(p.name,p.id));
    projects.value=[...projects.options].some(option=>option.value===selectedId)?selectedId:'';

}
$('taskForm').onsubmit=async e=>{
    e.preventDefault();try{await service('manual-task',{title:e.target.elements.text.value});e.target.reset();await refresh()}
    catch(error){notice(e.target,error.message)}
};
$('eventForm').onsubmit=async e=>{
    e.preventDefault();
    const due=e.target.elements.date.value;
    try{await service('manual-task',{title:e.target.elements.title.value,due,project:e.target.elements.project.value||null});current=new Date(due.slice(0,7)+'-01T12:00:00');e.target.reset();await refresh()}
    catch(error){notice(e.target,error.message)}
};
function renderChatProjects(){
    const box=$('targets');box.replaceChildren();
    for(const p of model.projects)box.append(button(p.name,()=>{focus=p.id;renderChatProjects()},selected()?.id===p.id?'primary':'secondary'));
    const p=selected();text('summaryStatus',p?p.name+' · '+labels[p.stage]:'可以提问，或先在项目搜索收藏一个项目。');
}
$('chatForm').onsubmit=async e=>{
    e.preventDefault();const input=e.target.elements.message, question=input.value.trim(), submit=e.target.querySelector('button');
    if(!question||submit.disabled)return;
    submit.disabled=true;
    try{
        const data=await service('agent',{question,project:selected()?.id,term:$('cycle').value,experience:$('experience').checked});
        state.messages.push({program:selected()?.name||'申请助手',question,answer:data.answer,ids:data.ids});
        save();renderChat();input.value='';
        const log=$('chatlog');
        if(data.check) log.append(button('确认执行官网核查',async()=>{await service('check',{id:data.check});await refresh();go('advice')}));
        if(data.proposal){
            const p=data.proposal;
            if(p.action==='plan')log.append(button('确认加入正式申请计划',()=>changeStage(model.projects.find(x=>x.id===p.project),'planned')));
            else if(p.action==='manual')log.append(button('确认：新增 '+p.title,async()=>{if(window.confirm('确认创建任务：'+p.title+'？'))await service('manual-task',p);await refresh();go('tasks')}));
            else if(p.action==='reschedule')log.append(button('确认改期至 '+p.due,async()=>{if(window.confirm('确认改期 '+p.title+'？'))await service('task',{id:p.id,due:p.due});await refresh()}));
            else log.append(button('到待办核对并调整',()=>go('tasks')));
        }
    }catch(error){notice(e.target,error.message)}
    finally{submit.disabled=false}
};
function open(id){
    screen=id;
    if(!ready)return;
    if(id==='form'){
        fill();
        if(transcriptFormDraft){
            for(const field of form.elements){
                if(!field.name||field.type==='file')continue;
                if(field.type==='checkbox')field.checked=transcriptFormDraft.has(field.name);
                else if(transcriptFormDraft.has(field.name))field.value=transcriptFormDraft.get(field.name);
            }
            transcriptFormDraft=null;
        }
        for(const exam of ['toefl','ielts'])syncExamDetails(exam);
    }
    if(id==='search')renderProjects();
    if(id==='advice')renderAdvice();
    if(id==='chat')renderChatProjects();
}
window.Workspace={shortlist,shortlistUrl,renderTasks,renderCalendar,renderProfile,renderChatProjects,open,extractCourses};
(async()=>{
    try{
        let modelNow=await get();
        if(!modelNow.migrated){
            const legacy={profile:state.profile,advancedProfile:state.advancedProfile,goals:state.goals,tasks:state.tasks,events:state.events,target:state.target};
            await service('migrate',legacy);
        }
        await refresh();
        const section=query.get('section')||'home';
        if(document.querySelector('.section#'+(['form','profile','tasks','calendar','search','advice','chat','materials','home'].includes(section)?section:'home')))go(['form','profile','tasks','calendar','search','advice','chat','materials','home'].includes(section)?section:'home');
        const wanted=query.get('program');
        if(wanted){$('catalogFilter').value=wanted;$('catalogFilter').dispatchEvent(new Event('input'));}
    }catch(error){root.prepend(mk('p',error.message));}
})();
setInterval(async()=>{
    if(!ready||polling||document.hidden||screen==='form')return;
    polling=true;try{await refresh(false)}catch{}finally{polling=false}
},5000);
})();
