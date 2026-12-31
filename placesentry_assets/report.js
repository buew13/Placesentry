
(() => {
  const el = id => document.getElementById(id);
  const bar = el('controls'), search = el('search'), rule = el('rule'), sev = el('severity');
  const rows = Array.from(document.querySelectorAll('#findings-list > li'));
  if (!rows.length) return;
  const indexed = rows.map(row => [row, row.textContent.toLowerCase()]);
  function apply() {
    const q = search.value.trim().toLowerCase();
    let n = 0;
    for (const [row, text] of indexed) {
      const match = (!rule.value || row.dataset.rule === rule.value) &&
                    (!sev.value || row.dataset.severity === sev.value) && text.includes(q);
      row.hidden = !match;
      if (match) ++n;
    }
    const count = el('count');
    count.textContent = count.dataset.template.replace('{shown}', String(n)).replace('{total}', String(rows.length));
    el('no-match').hidden = n !== 0;
  }
  bar.hidden = false;
  search.addEventListener('input', apply);
  rule.addEventListener('change', apply);
  sev.addEventListener('change', apply);
  el('reset').addEventListener('click', () => {
    search.value = rule.value = sev.value = ''; apply(); search.focus();
  });
  let printClosed = [];
  window.addEventListener('beforeprint', () => {
    printClosed = Array.from(document.querySelectorAll('details:not([open])'));
    printClosed.forEach(d => {d.open = true;});
  });
  window.addEventListener('afterprint', () => {
    printClosed.forEach(d => {d.open = false;}); printClosed = [];
  });
  apply();
})();
