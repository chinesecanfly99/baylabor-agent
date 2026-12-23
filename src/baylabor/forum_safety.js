/* No storage, network calls or HTML interpolation of draft values. */
;(() => {
  'use strict';
  const policy = __FORUM_RULES__;
  const gaps = new RegExp(policy.gaps, 'gu');
  const invisible = new RegExp(policy.invisible, 'gu');
  const figures = new RegExp(policy.figures, 'gu');
  const prevent = new RegExp(policy.prevent, 'gu');
  const reporting = new RegExp(policy.reporting, 'u');
  const rules = policy.rules.map(([code, mode, view, pattern]) => [
    code, mode, mode==='private' && view==='dense' ? 'identifiers' : view, new RegExp(pattern, 'u')
  ]);
  const digits = s => s.replace(/./gu, c => policy.digits[c] ?? c);
  function views(raw) {
    const text = raw.normalize('NFKC').replace(invisible, '').toLowerCase();
    const dense = text.replace(gaps, '');
    return {text, dense:dense.replace(prevent,''), flat:text.replace(/\s+/gu, ''), identifiers:digits(dense),
            numbers:digits(text.replace(figures, '§').replace(gaps, ''))};
  }
  window.reviewForumPost = (data, lang='zh-CN') => {
    if(typeof data==='string') data={situation:data};
    const keys = policy.fields.filter(k=>data[k]);
    const parts = keys.map(k=>[k,data[k]]);
    if(parts.length>1) parts.push([null,parts.map(pair=>pair[1]).join('\n')]);
    const categories = new Set(), fields = new Set();
    let level=0;
    for(const [field,raw] of parts) {
      const v=views(raw), report=reporting.test(v.dense);
      for(const [code,mode,name,rule] of rules) {
        if((!field && categories.has(code)) || !rule.test(v[name])) continue;
        categories.add(code);
        for(const key of field ? [field] : keys) fields.add(key);
        level=Math.max(level, mode==='private' || (mode==='action' && !report) ? 2 : 1);
      }
    }
    const locale=lang==='en'?2:lang==='zh-HK'?1:0;
    const suggestions=(categories.size?[...categories]:['clear']).map(k=>{
      const label=level===1 && policy.advice['quoted_'+k] ? 'quoted_'+k : k;
      return policy.advice[label][locale];
    });
    return {decision:['clear','review','block'][level],categories:[...categories],fields:[...fields],suggestions};
  };
})();
