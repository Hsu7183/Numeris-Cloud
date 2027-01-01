'use strict';
const zone = document.getElementById('zone');
const hitCount = document.getElementById('hit-count');
const search = document.getElementById('search');
const rows = [...document.querySelectorAll('#hit-rows tr')];
function filter() {
  let count = 0;
  const query = search.value.trim().toLowerCase();
  for (const row of rows) {
    row.hidden = Boolean((zone.value && row.dataset.zone !== zone.value) ||
      (hitCount.value && row.dataset.hits !== hitCount.value) ||
      (query && !row.textContent.toLowerCase().includes(query)));
    if (!row.hidden) count++;
  }
  document.getElementById('visible-count').textContent = `顯示 ${count} / ${rows.length} 筆`;
  document.getElementById('empty').hidden = count > 0;
}
for (const control of [zone, hitCount, search]) control.addEventListener('input', filter);
document.getElementById('reset').addEventListener('click', () => {
  zone.value = ''; hitCount.value = ''; search.value = ''; filter();
});
filter();
