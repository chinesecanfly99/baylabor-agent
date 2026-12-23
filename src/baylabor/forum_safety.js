/* Offline. Positions in the public response are Unicode offsets into the original
   field, even when NFKC expanded a character or a hidden separator was removed. */
;(() => {
  'use strict';
  const policy=__FORUM_RULES__;
  const pattern=(key,flags='u')=>new RegExp(policy[key],flags);
  const gaps=pattern('gaps','gu'), invisible=pattern('invisible','gu'), figures=pattern('figures','gu');
  const prevent=pattern('prevent','gu'), summoned=pattern('summoned','gu');
  const reporting=pattern('reporting'), attribution=pattern('attribution'), quotedHelp=pattern('quotedHelp');
  const depositQuery=pattern('depositQuery'), demand=pattern('demand');
  const rules=policy.rules.map(([code,mode,view,regex])=>[
    code,mode,mode==='private'&&view==='dense'?'identifiers':view,new RegExp(regex,'gu')
  ]);
  const digits=s=>s.replace(/./gu,c=>policy.digits[c]??c);
  function without([text,origins],regex,replacement=''){
    const parts=[],offsets=[];
    let pos=0;
    for(const m of text.matchAll(regex)){
      parts.push(text.slice(pos,m.index));
      for(let i=pos;i<m.index;i++)offsets.push(origins[i]);
      if(replacement){parts.push(replacement);offsets.push(origins[m.index])}
      pos=m.index+m[0].length;
    }
    parts.push(text.slice(pos));
    for(let i=pos;i<text.length;i++)offsets.push(origins[i]);
    return [parts.join(''),offsets];
  }
  function views(raw){
    const fragments=[],offsets=[];
    let pos=0;
    for(const char of raw){
      const part=char.normalize('NFKC').toLowerCase();
      fragments.push(part);
      for(let j=0;j<part.length;j++)offsets.push(pos);
      pos++;
    }
    const [text,origins]=without([fragments.join(''),offsets],invisible);
    const source=[text.replace(summoned,'喊'),origins];
    const [dense,denseOrigins]=without(source,gaps);
    const [numbers,numberOrigins]=without(without(source,figures,'§'),gaps);
    return {text:source,flat:without(source,/\s+/gu),dense:without([dense,denseOrigins],prevent),
            identifiers:[digits(dense),denseOrigins],numbers:[digits(numbers),numberOrigins]};
  }
  function classify(code,mode,text,match,source,start,reported){
    if(mode==='private')return 2;
    if(mode==='review')return 1;
    if(code==='abuse'){
      const before=Array.from(text.slice(Math.max(0,match.index-220),match.index)).slice(-110);
      const prefix=source.slice(Math.max(0,start-160),start).join('').split(/[。.!！?？;；\n”」』]/u).at(-1)
        .normalize('NFKC').toLowerCase().replace(invisible,'').replace(gaps,'');
      const lead=before.join('');
      const tail=match.index+match[0].length;
      const after=Array.from(text.slice(tail,tail+340)).slice(0,170).join('');
      const quote=quotedHelp.exec(lead+match[0]+after);
      if(attribution.test(prefix)||(quote&&quote.index<lead.length&&lead.length<quote.index+quote[1].length))return 1;
      return 2;
    }
    return reported?1:2;
  }
  window.reviewForumPost=(data,lang='zh-CN')=>{
    if(typeof data==='string')data={situation:data};
    const parts=policy.fields.filter(k=>data[k]).map(k=>[k,data[k]]);
    let pos=0;
    const sections=parts.map(([field,raw])=>{
      const left=pos,right=pos+[...raw].length;
      pos=right+1;
      return [field,left,right];
    });
    if(parts.length>1)parts.push([null,parts.map(pair=>pair[1]).join('\n')]);
    const categories=new Set(),fields=new Set(),markers=new Map();
    let level=0;
    for(const [field,raw] of parts){
      const v=views(raw),dense=v.dense[0],source=Array.from(raw);
      const ordinary=depositQuery.test(dense)&&!demand.test(dense);
      const reported=reporting.test(dense);
      const ranges=field?[[field,0,source.length]]:sections;
      for(const [code,mode,name,rule] of rules){
        if((!field&&categories.has(code))||(code==='deposit_request'&&ordinary))continue;
        const [text,offsets]=v[name];
        for(const match of text.matchAll(rule)){
          const start=offsets[match.index],end=offsets[match.index+match[0].length-1]+1;
          const severity=classify(code,mode,text,match,source,start,reported);
          categories.add(code);
          level=Math.max(level,severity);
          for(const [key,left,right] of ranges){
            if(start>=right||end<=left)continue;
            fields.add(key);
            const id=key+'/'+code;
            if(!markers.has(id)||markers.get(id).level<severity){
              markers.set(id,{field:key,category:code,level:severity,
                              start:Math.max(0,start-left),end:Math.min(end,right)-left});
            }
          }
          if(mode!=='action'||severity===2)break;
        }
      }
    }
    const locale=lang==='en'?2:lang==='zh-HK'?1:0;
    const suggestions=(categories.size?[...categories]:['clear']).map(k=>{
      const label=level===1&&policy.advice['quoted_'+k]?'quoted_'+k:k;
      return policy.advice[label][locale];
    });
    return {decision:['clear','review','block'][level],categories:[...categories],fields:[...fields],
            suggestions,policy_id:policy.policyId,findings:[...markers.values()]};
  };
})();
