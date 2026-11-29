'use strict';
// Expected observations describe the model's assumptions, not measured facts.
window.DrDiscriminators = {
  render(root, observations) {
    const make = (tag, text, cls) => {
      const el = document.createElement(tag);
      if (text != null) el.textContent = text;
      if (cls) el.className = cls;
      return el;
    };
    const section = make('section', null, 'discriminators');
    section.append(make('h2', 'Čo môže rozlíšiť hypotézy'));
    if (!observations?.length) {
      section.append(make('p', 'Model pri dvoch vedúcich hypotézach neuvádza ďalšie výrazne rozdielne nepreverené meranie.'));
    } else {
      section.append(make('p', 'Model porovnáva dve aktuálne vedúce hypotézy. Percentá sú jeho predpoklady pre odpoveď áno, nie namerané hodnoty ani potvrdenie príčiny.'));
      const list = make('ol');
      observations.forEach(observation => {
        const item = make('li');
        item.append(make('strong', observation.question));
        const status = {pending:'Zatiaľ nepreverené', disabled:'Zdroj je vypnutý', unavailable:'Meranie nie je dostupné'}[observation.status] || 'Stav nie je dostupný';
        item.append(make('p', status + ' · ' + observation.sources.join(', ')));
        const comparison = make('p');
        comparison.textContent = observation.hypotheses.map(h => h.name + ': ' + h.expected_yes + ' %').join(' · ');
        item.append(comparison);
        list.append(item);
      });
      section.append(list);
    }
    root.append(section);
  }
};
