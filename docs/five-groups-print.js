// The two games have independent draw calendars. Version links by the PDF itself.
async function setPrintLinks(file, datesSelector) {
  const path = 'reports/' + file + '.pdf';
  try {
    const response = await fetch('reports/' + file + '.json', {cache: 'no-store'});
    if (!response.ok) return;
    const {cutoffs, version} = await response.json();
    for (const link of document.querySelectorAll(`a[href="${path}"]`)) {
      link.href = path + '?v=' + encodeURIComponent(version);
    }
    const dates = document.querySelector(datesSelector);
    if (dates) {
      dates.textContent = `第 1 頁　今彩539 開獎至 ${cutoffs.daily539}　｜　第 2 頁　大樂透 開獎至 ${cutoffs.lotto649}`;
    }
  } catch {
    // Direct PDF links still work when opened locally without an HTTP server.
  }
}

setPrintLinks('five-groups', '[data-five-groups-dates]');
setPrintLinks('five-groups-horizontal', '[data-horizontal-dates]');
