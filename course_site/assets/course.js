(() => {
  const input = document.getElementById('lecture-search');
  const clear = document.getElementById('clear-search');
  const rows = [...document.querySelectorAll('[data-lecture]')];
  const breaks = [...document.querySelectorAll('[data-break]')];
  const count = document.getElementById('lecture-count');
  const empty = document.getElementById('empty-search');
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  if (input && rows.length) {
    const update = () => {
      const terms = normalize(input.value.trim()).split(/\s+/).filter(Boolean);
      let matches = 0;
      rows.forEach(row => {
        const iso = row.querySelector('time')?.dateTime || '';
        const parts = iso.split('-');
        const shortDate = parts.length === 3 ? `${Number(parts[1])}/${Number(parts[2])}` : '';
        const text = normalize(`${row.textContent} ${iso} ${shortDate}`);
        row.hidden = !terms.every(term => text.includes(term));
        if (!row.hidden) matches++;
      });
      breaks.forEach(row => { row.hidden = terms.length > 0; });
      count.textContent = terms.length ? `${matches} of ${rows.length} lectures` : `${rows.length} lectures`;
      empty.hidden = matches !== 0;
      clear.hidden = !input.value;
    };
    input.addEventListener('input', update);
    clear.addEventListener('click', () => { input.value = ''; update(); input.focus(); });
    input.addEventListener('keydown', event => { if (event.key === 'Escape') { input.value = ''; update(); } });
    update();
  }
  const guidelines = [...document.querySelectorAll('.course-guideline')];
  let openedForPrint = [];
  window.addEventListener('beforeprint', () => {
    openedForPrint = guidelines.filter(item => !item.open);
    openedForPrint.forEach(item => { item.open = true; });
  });
  window.addEventListener('afterprint', () => {
    openedForPrint.forEach(item => { item.open = false; });
    openedForPrint = [];
  });
})();
