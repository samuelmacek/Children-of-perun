/* web/static/decision.js */
'use strict';

(() => {
    const STATUS_TEXT = {
        pending: 'zatiaľ nepreverené',
        unavailable: 'meranie nie je dostupné',
        disabled: 'zdroj je vypnutý',
        measured: 'už zmerané'
    };

    function createText(tag, text, className) {
        const el = document.createElement(tag);
        if (className) el.className = className;
        el.textContent = text;
        return el;
    }

    function createTable(headers) {
        const table = document.createElement('table');
        table.className = 'decision-table';
        const thead = document.createElement('thead');
        const tr = document.createElement('tr');
        headers.forEach(h => {
            const th = document.createElement('th');
            th.textContent = h;
            tr.appendChild(th);
        });
        thead.appendChild(tr);
        table.appendChild(thead);
        const tbody = document.createElement('tbody');
        table.appendChild(tbody);
        return {table, tbody};
    }

    function renderOverturn(decision) {
        const block = document.createElement('div');
        block.className = 'decision-block decision-overturn';

        const h2 = createText('h2', 'Vplyv opačného výsledku merania', 'decision-title');
        block.appendChild(h2);

        const intro = createText('p',
            'Ide o hypotetické výsledky podľa modelu, nie merania.',
            'decision-intro');
        block.appendChild(intro);

        const ot = decision.overturn || {};
        const scenarios = (ot.scenarios || []).filter(Boolean);
        if (!ot.any_flip) {
            block.appendChild(createText('p', 'Žiadny jednotlivý výsledok by podľa modelu poradie nezmenil.', 'decision-info'));
        }
        if (scenarios.length === 0) return block;

        const item = sc => {
            const li = document.createElement('li');
            const answer = sc.value ? 'Áno' : 'Nie';
            let main = sc.kind === 'reversed'
                ? `Ak by sa meranie „${sc.question}“ ukázalo opačné (${answer}),`
                : `Ak by na otázku „${sc.question}“ vyšla odpoveď ${answer},`;
            main += sc.flips
                ? ` vedúcou príčinou by sa stala: ${sc.new_leader_name}.`
                : ` vedúca príčina ostane, jej skóre klesne z ${Math.round(sc.leader_before * 100)} % na ${Math.round(sc.leader_after * 100)} %.`;
            li.appendChild(createText('span', main, 'decision-main'));
            let meta = STATUS_TEXT[sc.status] || '';
            if (Array.isArray(sc.sources) && sc.sources.length) meta += ` · zdroje: ${sc.sources.join(', ')}`;
            li.appendChild(createText('small', meta, 'decision-meta'));
            return li;
        };
        const list = createText('ul', '', 'decision-list');
        scenarios.slice(0, 3).forEach(sc => list.appendChild(item(sc)));
        block.appendChild(list);
        if (scenarios.length > 3) {
            const details = document.createElement('details');
            const extra = createText('ul', '', 'decision-list');
            scenarios.slice(3).forEach(sc => extra.appendChild(item(sc)));
            details.append(createText('summary', 'Ďalšie scenáre'), extra);
            block.appendChild(details);
        }
        return block;
    }

    function renderCost(decision) {
        const cost = decision.cost;
        if (!cost || !Array.isArray(cost.options) || cost.options.length === 0) {
            return null;
        }

        const block = document.createElement('div');
        block.className = 'decision-block decision-cost';

        const h2 = createText('h2', 'Cena ďalšieho dôkazu', 'decision-title');
        block.appendChild(h2);

        const {table, tbody} = createTable(['Zdroj', 'Prínos', 'Čas', 'Cena']);
        cost.options.forEach(opt => {
            const tr = document.createElement('tr');

            const tdTitle = document.createElement('td');
            tdTitle.textContent = opt.title || '';
            tr.appendChild(tdTitle);

            const tdGain = document.createElement('td');
            tdGain.textContent = typeof opt.gain === 'number' ? opt.gain.toLocaleString('sk-SK', {maximumFractionDigits: 2}) : '';
            tr.appendChild(tdGain);

            const tdTime = document.createElement('td');
            tdTime.textContent = typeof opt.minutes === 'number' ? `${opt.minutes} min` : '';
            tr.appendChild(tdTime);

            const tdPrice = document.createElement('td');
            tdPrice.textContent = typeof opt.eur === 'number' ? `${opt.eur} €` : '';
            tr.appendChild(tdPrice);

            tbody.appendChild(tr);
        });
        block.appendChild(table);

        if (cost.best_value_title) {
            const p = createText('p',
                `Najlepší pomer prínosu a ceny: ${cost.best_value_title}.`,
                'decision-note');
            block.appendChild(p);
        }

        if (cost.best_gain_title && cost.best_gain_title !== cost.best_value_title) {
            const p = createText('p',
                `Najväčší samotný prínos: ${cost.best_gain_title}.`,
                'decision-note');
            block.appendChild(p);
        }

        const note = createText('p',
            'Časy a ceny sú ukážkové. Poradie vyšetrovania sa tým nemení.',
            'decision-note');
        block.appendChild(note);

        return block;
    }

    function renderAction(decision) {
        const act = decision.action;
        if (!act || act.available !== true) {
            return null;
        }

        const block = document.createElement('div');
        block.className = 'decision-block decision-action';

        const h2 = createText('h2', 'Oplatí sa opravovať hneď?', 'decision-title');
        block.appendChild(h2);

        const recommendation = act.recommendation === 'act' ?
            'Odporúčanie: opraviť hneď' :
            'Odporúčanie: najprv overiť';
        const recP = createText('p', recommendation, 'decision-recommendation');
        block.appendChild(recP);

        if (act.reason === 'not_confirmed') {
            const note = createText('p',
                'Záver nie je potvrdený, preto sa zásah neodporúča.',
                'decision-note');
            block.appendChild(note);
        } else {
            const eur = v => `${Math.round(v).toLocaleString('sk-SK')} €`;
            block.appendChild(createText('p',
                `Ilustračné náklady navyše: opraviť hneď ${eur(act.extra_act_eur)}, najprv overiť ${eur(act.extra_verify_eur)}.`,
                'decision-cost-info'));
            block.appendChild(createText('p',
                `Ak by sme skóre brali ako váhu, oprava hneď vychádza lacnejšie nad hranicou ${Math.round(act.break_even * 100)} %; skóre modelu je ${Math.round(act.probability * 100)} %. Skóre nie je kalibrované.`,
                'decision-note'));
        }

        // Details s predpokladmi
        const details = document.createElement('details');
        const summary = createText('summary', 'Predpoklady výpočtu', 'decision-summary');
        details.appendChild(summary);
        const dl = document.createElement('dl');
        [['fix_eur', 'Cena zásahu (€)'], ['fix_hours', 'Trvanie zásahu (h)'], ['verify_eur', 'Cena overenia výjazdom (€)'],
         ['verify_hours', 'Trvanie overenia (h)'], ['affected', 'Zasiahnuté jednotky'], ['harm_per_hour', 'Škoda na jednotku za hodinu (€)']]
            .forEach(([key, text]) => dl.append(createText('dt', text), createText('dd', Number(act[key]).toLocaleString('sk-SK'))));
        details.appendChild(dl);
        block.appendChild(details);

        const note = createText('p',
            'Ukážkové sadzby, nie údaje operátora.',
            'decision-note');
        block.appendChild(note);

        return block;
    }

    function render(root, decision) {
        if (!root || !decision) return;

        const section = document.createElement('section');
        section.className = 'decision';

        // 1. Overturn
        const overBlock = renderOverturn(decision);
        section.appendChild(overBlock);

        // 2. Cost
        const costBlock = renderCost(decision);
        if (costBlock) section.appendChild(costBlock);

        // 3. Action
        const actBlock = renderAction(decision);
        if (actBlock) section.appendChild(actBlock);

        root.appendChild(section);
    }

    // During the investigation only the price of the next piece of evidence is relevant.
    function renderNextCost(root, decision) {
        const block = decision && renderCost(decision);
        if (!root || !block) return;
        const section = createText('section', '', 'decision');
        section.appendChild(block);
        root.appendChild(section);
    }

    window.DrDecision = {render, renderNextCost};
})();
