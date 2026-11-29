'use strict';
// A diagnosis alone does not establish when a repair occurred or that monitoring continued.
window.DrRepairCheck = {
  render(root) {
    const section = document.createElement('section');
    section.className = 'repair-check';
    const heading = document.createElement('h2');
    heading.textContent = 'Overenie po oprave';
    const status = document.createElement('p');
    status.textContent = 'Porovnanie zatiaľ nie je dostupné.';
    const detail = document.createElement('p');
    detail.textContent = 'K prípadu nie je pripojený overený čas opravy ani úplné merania príznakov po oprave. Bez nich nemožno posúdiť, či problém ustúpil.';
    section.append(heading, status, detail);
    root.append(section);
  }
};
