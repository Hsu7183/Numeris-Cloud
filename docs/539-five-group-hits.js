'use strict';
function setupHitFilter(prefix = '') {
const get = id => document.getElementById(prefix + id);
const zone = get('zone');
const hitCount = get('hit-count');
const search = get('search');
if (!zone || !hitCount || !search) return;
const rows = [...get('hit-rows').querySelectorAll('tr')];
function filter() {
  let count = 0;
  const query = search.value.trim().toLowerCase();
  for (const row of rows) {
    row.hidden = Boolean((zone.value && row.dataset.zone !== zone.value) ||
      (hitCount.value && row.dataset.hits !== hitCount.value) ||
      (query && !row.textContent.toLowerCase().includes(query)));
    if (!row.hidden) count++;
  }
  get('visible-count').textContent = `顯示 ${count} / ${rows.length} 筆`;
  get('empty').hidden = count > 0;
}
for (const control of [zone, hitCount, search]) control.addEventListener('input', filter);
get('reset').addEventListener('click', () => {
  zone.value = ''; hitCount.value = ''; search.value = ''; filter();
});
filter();
}
setupHitFilter();
setupHitFilter('panel-');
