/* Local CNY worksheet. Matches annual_audit.audit; no files, storage or requests. */
;(() => {
  'use strict';

  const limit = 1024 * 1024;
  const fields = ['base', 'hours', 'rate', 'ot_paid', 'allowed', 'deducted', 'bank'];
  const statuses = ['pending', 'paid', 'reversed'];
  const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const get = (object, key) => Object.prototype.hasOwnProperty.call(object, key) ? object[key] : undefined;

  function requireValid(valid, message) {
    if (!valid) throw new Error(message);
  }

  // The built-in parser validates syntax but forgets repeated keys. Scan the
  // original token boundaries too, decoding escapes before comparing names.
  function checkKeys(text) {
    const scopes = [];
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (ch === '{' || ch === '[') {
        requireValid(scopes.length < 64, '工资表的 JSON 嵌套层数过多。');
        scopes.push(ch === '{' ? new Set() : null);
      } else if (ch === '}' || ch === ']') {
        scopes.pop();
      } else if (ch === '"') {
        const start = i;
        while (text[++i] !== '"') {
          if (text[i] === '\\') i++;
        }
        let next = i + 1;
        while (next < text.length && /\s/.test(text[next])) next++;
        if (text[next] === ':') {
          const keys = scopes[scopes.length - 1];
          const key = JSON.parse(text.slice(start, i + 1));
          requireValid(!keys.has(key), '工资表存在重复的 JSON 字段，请检查原始文件。');
          keys.add(key);
        }
      }
    }
  }

  function parse(text) {
    requireValid(typeof text === 'string', '请提供 JSON 文本。');
    requireValid(text.length <= limit && new TextEncoder().encode(text).length <= limit,
      '工资表文件不能超过 1 MiB。');
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error('工资表不是有效的 JSON 文本。');
    }
    checkKeys(text);
    requireValid(record(data), '工资表应为 JSON 对象。');
    return data;
  }

  function cents(value) {
    requireValid(typeof value === 'string' && /^[0-9]{1,18}(?:\.[0-9]{1,2})?$/.test(value),
      '金额与工时须为非负数字字符串，整数最多 18 位，小数最多 2 位。');
    const [whole, fraction = ''] = value.split('.');
    return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'));
  }

  function fixed(value) {
    const unsigned = value < 0n ? -value : value;
    return (value < 0n ? '-' : '') + String(unsigned / 100n) + '.' + String(unsigned % 100n).padStart(2, '0');
  }

  function reference(value) {
    // Count Unicode code points and allow ordinary spaces only inside a reference.
    requireValid(typeof value === 'string' && value.length > 0 && value.length <= 512 &&
      value.trim() === value && [...value].length <= 256 &&
      !/[\p{C}\p{Z}]/u.test(value.replace(/ /g, '')),
      '凭证编号须为 1 至 256 个可打印字符，首尾不能有空格。');
    return value;
  }

  function months(input) {
    requireValid(Array.isArray(input) && input.length >= 1 && input.length <= 36,
      '请提供 1 至 36 个月的工资记录。');
    const result = new Map();
    let previous;
    for (const row of input) {
      const month = record(row) && get(row, 'month');
      requireValid(typeof month === 'string' && /^[0-9]{4}-(0[1-9]|1[0-2])$/.test(month) &&
        !month.startsWith('0000'), '工资月份格式应为有效的年和月（YYYY-MM）。');
      const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5));
      requireValid(previous === undefined || index === previous + 1,
        '请按时间连续排列工资月份，检查是否有重复或遗漏。');
      previous = index;
      const values = Object.fromEntries(fields.map(k => [k, cents(get(row, k))]));
      const refs = new Set(['slip', 'clock', 'flow'].map(k => reference(get(row, k))));
      result.set(month, {month, values, refs, events: [], confirmed: 0n});
    }
    return result;
  }

  function applyReceipts(rows, events = []) {
    requireValid(Array.isArray(events) && events.length <= 10000,
      '补发记录须为数组，最多 10000 条。');
    const latest = new Map();
    for (const event of events) {
      requireValid(record(event), '补发记录格式有误。');
      const month = get(event, 'month');
      const status = get(event, 'status');
      requireValid(rows.has(month), '补发所属月份不在工资表内。');
      requireValid(statuses.includes(status), '补发状态无效。');
      const id = reference(get(event, 'id'));
      const amount = cents(get(event, 'amount'));
      requireValid(amount > 0n, '补发金额必须大于零。');
      const previous = latest.get(id);
      if (previous) {
        requireValid(previous.month === month && previous.amount === amount,
          '相同补发编号对应的月份或金额不一致。');
        requireValid(statuses.indexOf(status) >= statuses.indexOf(previous.status),
          '同一笔补发的状态不能倒退，请检查顺序。');
      }
      latest.set(id, {month, amount, status});
    }
    // Updating a Map entry preserves the first appearance of the receipt ID.
    for (const [id, event] of latest) {
      const row = rows.get(event.month);
      row.refs.add(id);
      row.events.push({id, amount: fixed(event.amount), status: event.status});
      if (event.status === 'paid') row.confirmed += event.amount;
    }
  }

  function reconcile({month, values, confirmed, refs, events}) {
    // Hours and hourly rate both have scale 100. Round once, half up, to cents.
    const ot_due = (values.hours * values.rate + 50n) / 100n;
    const due = values.base + ot_due - values.allowed;
    const slip = values.base + values.ot_paid - values.deducted;
    const received = values.bank + confirmed;
    const gap = due - received;
    const flags = [];
    if (values.ot_paid < ot_due) flags.push('OT');
    if (values.deducted > values.allowed) flags.push('DED');
    if (values.bank !== slip) flags.push('BANK');
    if (events.some(e => e.status === 'pending')) flags.push('PEND');
    if (events.some(e => e.status === 'reversed')) flags.push('REV');
    if (gap > 0n) flags.push('SHORT');
    if (gap < 0n) flags.push('OVER');
    const amounts = {...values, ot_due, due, confirmed, received, gap};
    const formatted = Object.fromEntries(Object.entries(amounts).map(([k, value]) => [k, fixed(value)]));
    return {month, ...formatted, flags, refs: [...refs], events};
  }

  window.auditPayrollText = function auditPayrollText(text) {
    const data = parse(text);
    const rows = months(get(data, 'months'));
    applyReceipts(rows, get(data, 'events'));
    return Array.from(rows.values(), reconcile);
  };
})();
