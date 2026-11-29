"""Slovak presentation vocabulary. Engine identifiers never become labels."""
import re

TITLES = {'hero_dsl':'Večerné výpadky DSL v štvrti', 'cell_gps':'Ranné zhoršenie mobilnej siete', 'churn_sms':'Náhly odchod zákazníkov'}
SOURCES = {'crm':'Zákaznícke záznamy', 'nms':'Správa siete', 'line':'Diagnostika liniek DSL', 'city':'Kalendár mestských prác', 'env':'Slnko a počasie', 'kpi':'Merania a evidencia buniek', 'load':'Vyťaženie siete PRB', 'oss':'Hlásenia siete', 'changes':'Záznam zmien', 'permits':'Stavebné povolenia', 'sms':'Záznam SMS', 'billing':'Fakturačné úlohy', 'market':'Informácie o trhu'}
NAMES = {'congestion':'Preťaženie prípojky vo večernej špičke', 'card_fault':'Porucha karty DSLAM', 'cpe_firmware':'Chyba programu modemu', 'water_ingress':'Voda v káblovej spojke', 'rein_led':'Elektrické impulzné rušenie z nového pouličného osvetlenia', 'unknown':'Príčina mimo znalostnej bázy', 'commuter_load':'Preťaženie siete rannou špičkou', 'hw_fault':'Porucha rádia alebo antény v sektore', 'sw_regression':'Chyba po aktualizácii programu', 'interference':'Vonkajšie rádiové rušenie', 'gps_timing':'Strata časovania GPS spôsobená stavebným žeriavom', 'competitor_price':'Zľava konkurencie', 'tariff_backlash':'Reakcia na zvýšenie vlastnej ceny', 'network_quality':'Problém kvality siete v regióne', 'false_suspension':'Chybná SMS o pozastavení služby'}
ACTIONS = {'congestion':'Zvýšiť kapacitu prípojky DSLAM-A.', 'card_fault':'Vymeniť kartu DSLAM.', 'cpe_firmware':'Vrátiť predchádzajúcu verziu programu modemu.', 'water_ingress':'Vysušiť a utesniť káblovú spojku.', 'rein_led':'Zapnúť ochranu pred impulzným rušením na dotknutých linkách a oznámiť rušenie mestu.', 'unknown':'Zozbierať ďalšie dáta a prizvať odborníka.', 'commuter_load':'Pridať kapacitu siete.', 'hw_fault':'Vymeniť rádiovú jednotku alebo prívod.', 'sw_regression':'Vrátiť predchádzajúcu verziu programu.', 'interference':'Premerať spektrum s regulátorom.', 'gps_timing':'Premiestniť anténu GPS alebo zálohovať časovanie a dohodnúť obmedzenie pohybu žeriava.', 'competitor_price':'Pripraviť retenčnú ponuku pre cenovo citlivých zákazníkov.', 'tariff_backlash':'Prehodnotiť zmenu ceny.', 'network_quality':'Odstrániť problém regionálnej siete.', 'false_suspension':'Zastaviť úlohu, ospravedlniť sa a poskytnúť kredit pre cyklus C3; kontrolovať aktuálnosť zostatkov.'}
QUESTIONS = dict(zip(('conc_street','conc_card','conc_cpe','util_high','line_errors','onset_sunset','works_electrical','rain','card_alarms','conc_site','conc_sector','midday','prb_high','gps_alarms','hw_alarms','sw_change','crane_permit','exit_price','conc_segment','conc_cycle','conc_tariff','conc_region','competitor_offer','tariff_notice','sms_before','billing_anomaly'),('Sú dotknuté linky sústredené na jednej ulici?','Sú dotknuté linky na jednej karte DSLAM?','Používajú zákazníci rovnaký model modemu?','Je prípojka DSLAM počas ťažkostí preťažená?','Majú dotknuté linky chyby CRC?','Sleduje začiatok chýb západ slnka?','Prebiehali na ulici práce na osvetlení?','Pršalo počas ťažkostí?','Zhodujú sa hlásenia karty s ťažkosťami?','Sú dotknuté bunky na jednom stanovišti?','Sú dotknuté bunky v jednom sektore?','Pokračuje zhoršenie aj na poludnie?','Je vyťaženie PRB vysoké?','Zhodujú sa hlásenia časovania GPS s výpadkami?','Zhodujú sa hlásenia porúch rádia s výpadkami?','Zmenil sa program pred začiatkom?','Bola pri stanovišti povolená stavba?','Uvádzajú odchádzajúci zákazníci cenu?','Sú odchádzajúci zákazníci citliví na cenu?','Sú odchádzajúci v jednom fakturačnom cykle?','Zvýšila sa cena tarify pre odchádzajúcich?','Sú odchádzajúci v jednom regióne?','Spustila konkurencia ponuku pred odchodmi?','Bolo oznámené zvýšenie ceny?','Dostali odchádzajúci varovnú SMS?','Hlásila fakturačná úloha problém?')))
QUESTIONS['persistent_sector_shift'] = 'Zistil sa trvalý nárast miery prerušených hovorov v jednom sektore oproti jeho minulosti a iným bunkám?'
# English questions appear verbatim in the coverage guard's status reason.  The
# UI must stay Slovak, so translate every question the knowledge base can put
# into that line.
COVERAGE_QUESTIONS = {
    'Are the complaining lines concentrated on one street?': 'Sú dotknuté linky sústredené na jednej ulici?',
    'Are the complaining lines concentrated on one DSLAM line card?': 'Sú dotknuté linky na jednej karte DSLAM?',
    'Do the complaining customers share one modem (CPE) model?': 'Používajú zákazníci rovnaký model modemu?',
    'Is the DSLAM uplink saturated (>85 %) while customers complain?': 'Je prípojka DSLAM počas ťažkostí preťažená?',
    'Do the affected copper lines show physical-layer errors (CRC) during complaints?': 'Majú dotknuté linky chyby CRC?',
    'Does the daily start of the errors follow sunset rather than a fixed clock time?': 'Sleduje začiatok chýb západ slnka?',
    'Was there electrical / lighting work on the affected street just before the onset?': 'Prebiehali na ulici práce na osvetlení?',
    'Did it rain while customers complained?': 'Pršalo počas ťažkostí?',
    'Do DSLAM card / port alarms coincide with the complaints?': 'Zhodujú sa hlásenia karty s ťažkosťami?',
    'Are the degraded cells all on one site?': 'Sú dotknuté bunky na jednom stanovišti?',
    'Are the degraded cells limited to one sector (one antenna / radio)?': 'Sú dotknuté bunky v jednom sektore?',
    'Does the degradation continue through midday (10-15 h), outside rush hours?': 'Pokračuje zhoršenie aj na poludnie?',
    'Is the radio load (PRB) saturated (>90 %) while calls drop?': 'Je vyťaženie PRB vysoké?',
    'Do timing / GPS-sync alarms coincide with the drops?': 'Zhodujú sa hlásenia časovania GPS s výpadkami?',
    'Do radio hardware alarms (VSWR / HW) coincide with the drops?': 'Zhodujú sa hlásenia porúch rádia s výpadkami?',
    'Was software changed on this site shortly before the onset?': 'Zmenil sa program pred začiatkom?',
    'Was construction (e.g. a crane) permitted next to the site just before the onset?': 'Bola pri stanovišti povolená stavba?',
    "Do leaving customers say 'price' in the exit survey?": 'Uvádzajú odchádzajúci zákazníci cenu?',
    'Are the leavers mostly price-sensitive customers?': 'Sú odchádzajúci citliví na cenu?',
    'Are the leavers concentrated in one billing cycle?': 'Sú odchádzajúci v jednom fakturačnom cykle?',
    'Are the leavers mostly customers whose tariff price was raised?': 'Zvýšila sa cena tarify pre odchádzajúcich?',
    'Are the leavers concentrated in one region (network problem)?': 'Sú odchádzajúci v jednom regióne?',
    'Did a competitor launch an offer just before the spike?': 'Spustila konkurencia ponuku pred odchodmi?',
    'Was a price increase announced just before the spike?': 'Bolo oznámené zvýšenie ceny?',
    'Did leavers receive a suspension / warning SMS shortly before leaving?': 'Dostali odchádzajúci varovnú SMS?',
    'Did a billing / dunning job report a problem just before the spike?': 'Hlásila fakturačná úloha problém?',
}
REASONS = {'Uncollected or unavailable observations could overturn the leading hypothesis in the worst case.':'Chýbajúce alebo nedostupné merania by mohli zmeniť vedúcu hypotézu.', 'All checks passed; diagnosis is reliable.':'Všetky kontroly prešli; záver je podložený.', 'Uncollected data sources could overturn the leading hypothesis in the worst case.':'Nezozbierané zdroje by v najhoršom prípade mohli zmeniť vedúci záver.', 'The evidence margin between the leading hypothesis and its closest rival is too narrow.':'Rozdiel v dôkazoch oproti najbližšej alternatíve je príliš malý.', 'Base‑rate bias guard: leader only wins because of prior.':'Vedúci záver vedie iba preto, že je taká príčina častá.', 'Open‑set guard failed (key predictions or supporting source).':'Kľúčové predpoklady alebo podporný zdroj sa nepotvrdili; príčina môže byť iná.', 'No hypotheses are available.':'Nie sú dostupné žiadne hypotézy.', 'The leading conclusion is an unspecified cause.':'Vedúcim záverom je neurčená príčina.', 'A decisive measurement separating the leading conclusion from its closest alternative is unavailable.':'Chýba rozhodujúce meranie odlišujúce vedúci záver od najbližšej alternatívy.', 'Decisive measurements separating the leading conclusion from its closest alternatives are unavailable.':'Chýbajú rozhodujúce merania odlišujúce vedúci záver od najbližších alternatív.', 'Multiple strongly contradictory measurements argue against the leading conclusion.':'Viaceré merania výrazne odporujú vedúcemu záveru.', 'The leading conclusion lacks positive support from any measured source.':'Žiadny meraný zdroj nepodporuje vedúci záver.', 'No decisive measurement is missing and the measured facts support the leading conclusion.':'Nechýba rozhodujúce meranie a zistenia podporujú vedúci záver.', 'Dependency: removing one particular source would change the leading hypothesis.':'Odstránenie jedného zdroja by zmenilo vedúcu hypotézu.', 'Needed to evaluate a measurement that would strongly distinguish the leading conclusion from its closest alternative.':'Potrebný na meranie, ktoré výrazne odlíši vedúci záver od najbližšej alternatívy.', 'Needed to evaluate an unmeasured measurement relevant to the leading conclusion.':'Potrebný na vyhodnotenie ďalšieho merania dôležitého pre vedúci záver.', 'Possible second cause; evidence is insufficient to claim two causes.':'Možná druhá príčina; dôkazy nestačia na tvrdenie, že ide o dve príčiny.', 'Two hypotheses have distinct, independently sourced positive evidence; the pair is suspected, not confirmed.':'Dve hypotézy majú odlišné, nezávisle podložené dôkazy; dvojica je podozrivá, nie potvrdená.', 'Uncollected data sources could overturn the leading hypothesis in the worst case.':'Nezozbierané zdroje dát by v najhoršom prípade mohli vedúcu hypotézu prevrátiť.', 'The evidence margin between the leading hypothesis and its closest rival is too narrow.':'Rozdiel v dôkazoch medzi vedúcou hypotézou a jej najbližším rivalom je príliš malý.', 'Open‑set guard failed (key predictions or supporting source).':'Poistka proti neznámej príčine zlyhala (kľúčové predpovede alebo podporný zdroj).', 'Base‑rate bias guard: leader only wins because of prior.':'Poistka proti predsudku: vedúca hypotéza vedie len vďaka východiskovej pravdepodobnosti.', 'One strong contradiction with insufficient confirmed key predictions.':'Jeden silný rozpor a nedostatok potvrdených kľúčových predpovedí.', 'All checks passed; diagnosis is reliable.':'Všetky kontroly prešli; diagnóza je spoľahlivá.', 'Missing observation that could separate leader from rivals.':'Chýba pozorovanie, ktoré by vedúcu hypotézu odlíšilo od rivalov.'}
REASONS['Failed observation could overturn the leading hypothesis.'] = 'Test pozorovania zlyhal a jeho výsledok by mohol zmeniť vedúci záver.'
REASONS['Possible second cause noted; evidence is insufficient to claim it.'] = 'Zaznamenaná možná druhá príčina; dôkazy nestačia na jej potvrdenie.'
def reason(s):
    if s in REASONS: return REASONS[s]
    m = re.fullmatch(r'Only (\d+) of (\d+) key predictions of the leading hypothesis came true; the real cause may be one the knowledge base does not contain\.', s)
    if m: return f'Potvrdilo sa iba {m[1]} z {m[2]} kľúčových predpokladov vedúcej hypotézy; príčina môže chýbať v znalostnej báze.'
    m = re.fullmatch(r'Strong contradictions detected \((\d+) ≥ (\d+)\)\.', s)
    if m: return f'Zistené silné rozpory ({m[1]} ≥ {m[2]}).'
    m = re.fullmatch(r'Observed symptoms explained by no known hypothesis: (.+)\.', s)
    if m:
        questions = []
        for question in m[1].split('; '):
            questions.append(COVERAGE_QUESTIONS.get(question, question))
        text = 'Príznaky nevysvetľuje žiadna známa hypotéza: ' + '; '.join(questions)
        return text if text.endswith(('.', '?', '!')) else text + '.'
    m = re.fullmatch(r'Observation test failed \(value missing\) for observation (.+)\.', s)
    if m: return f'Test pozorovania {m[1]} zlyhal (hodnota chýba).'
    raise ValueError('Untranslated status: '+s)


NEXT_ACTIONS = {
    'Collect the remaining sources before acting on the conclusion.':
        'Pred záverom preverte zostávajúce zdroje.',
    'No decisive measurement is available; escalate for expert review.':
        'Chýba rozhodujúce meranie; eskalujte na odborné posúdenie.',
    'All available sources were used and no hypothesis is confirmed; escalate.':
        'Všetky dostupné zdroje boli použité a žiadna hypotéza sa nepotvrdila; eskalujte.',
    'The conclusion is provisional; confirm it with the missing measurement.':
        'Záver je predbežný; potvrďte ho chýbajúcim meraním.',
    'Verified against all available sources.':
        'Overené všetkými dostupnými zdrojmi.',
}


def next_action(s):
    """Localize the open-world next step; the core keeps English."""
    if s is None:
        return None
    if s in NEXT_ACTIONS:
        return NEXT_ACTIONS[s]
    m = re.fullmatch(r'Order the missing measurement: (.+)\.', s)
    if m:
        return f'Objednajte chýbajúce meranie: {m[1]}.'
    raise ValueError('Untranslated next action: '+s)

ATTRIBUTES = {
    'street': 'ulicu', 'card': 'kartu DSLAM', 'cpe_model': 'model modemu',
    'site': 'stanovište', 'sector': 'sektor', 'segment': 'segment',
    'bill_cycle': 'fakturačný cyklus', 'tariff_changed': 'zmenu tarify', 'region': 'región',
}
METRIC_GENITIVE = {
    'rain_mm': 'zrážok', 'crc_errors': 'chýb CRC', 'uplink_util_pct': 'vyťaženia uplinku',
    'prb_util_pct': 'vyťaženia PRB',
}
METRIC_NOMINATIVE = {
    'rain_mm': 'zrážky', 'crc_errors': 'chyby CRC', 'uplink_util_pct': 'vyťaženie uplinku',
    'prb_util_pct': 'vyťaženie PRB', 'crc': 'chyby CRC',
}
AGGREGATES = {'mean': 'Priemer', 'median': 'Medián', 'max': 'Maximum', 'min': 'Minimum'}
REFERENCES = {'sunset': 'západom slnka', 'sunrise': 'východom slnka'}


def _decimal(value):
    return str(value).replace('.', ',')


def _pct(value):
    return _decimal(str(value).replace('%', '').strip()) + ' %'


def _date(value):
    value = re.sub(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', r'\1. \2. \3', str(value))
    return re.sub(r'(\d{1,2})\.(\d{1,2})\.(?!\d)', r'\1. \2.', value)


def _unit(metric):
    if str(metric).endswith('_pct'):
        return ' %'
    if str(metric).endswith('_mm'):
        return ' mm'
    return ''


def _relation(op):
    return 'nad' if op == '>' else 'pod'


def _with_reference(ref):
    word = REFERENCES.get(ref, ref)
    return ('so ' if word.lower().startswith(('z', 's')) else 's ') + word


def _alarm_name(name):
    return EVENTS.get(name, name)


def _pattern(value):
    parts = [p for p in str(value).split('|') if p]
    if len(parts) < 2:
        return str(value)
    return ', '.join(parts[:-1]) + ' alebo ' + parts[-1]


def evidence(obs, measured):
    if measured is None or measured.result.value is None:
        return QUESTIONS[obs] + ' Zatiaľ nepreverené.'
    if obs == 'persistent_sector_shift' and measured.result.value is not None:
        d = measured.result.details
        finding = 'Áno' if measured.result.value else 'Nie'
        return (f"{QUESTIONS[obs]} {finding}. Sektor {d['sector']}, zmena od {d['onset'][:10]}; "
                f"najmenšia zmena oproti minulosti a ostatným bunkám {d['minimum_change_pp']:.2f} percentuálneho bodu.")
    raw = measured.result.evidence
    prefix = QUESTIONS[obs] + (' Áno. ' if measured.result.value else ' Nie. ')

    # concentration: share of affected entities sharing one inventory value
    m = re.fullmatch(r"(\d+%) of (\d+) affected \w+ share (\w+) = '([^']+)' \(vs (\d+%) of all; lift (x[\d.]+)\)\.", raw)
    if m:
        share, count, attribute, top, population, lift = m.groups()
        group = {'False': 'nie', 'True': 'áno', 'price_sensitive': 'cenovo citliví',
                 'standard': 'štandardní'}.get(top, top)
        label = ATTRIBUTES.get(attribute, attribute)
        return prefix + (f'{_pct(share)} z {count} opakovane dotknutých (aspoň 2 záznamy v čase ťažkostí) má {label} „{group}“; '
                         f'v celej populácii {_pct(population)}, násobok {_decimal(lift)}.')

    # metric_in_windows, window_share: how often a metric crosses a threshold
    m = re.fullmatch(r"(\w+) (peaked above|dropped below) ([\d.]+) in (\d+)/(\d+) complaint windows "
                     r"\((\d+%)\); median daily peak during complaints ([\d.]+)\.", raw)
    if m:
        metric, direction, threshold, hits, windows, frac, median = m.groups()
        unit = _unit(metric)
        crossed = 'bola prekročená' if direction == 'peaked above' else 'nebola dosiahnutá'
        return prefix + (f'Hranica {_decimal(threshold)}{unit} {crossed} v {hits} z {windows} okien '
                         f'({_pct(frac)}); medián denného maxima počas sťažností bol {_decimal(median)}{unit}.')

    # metric_in_windows, vs_control: affected entities vs natural control in the same hours
    m = re.fullmatch(r"during complaint windows (\w+) on affected entities is (x[\d.]+) that of unaffected ones "
                     r"in the same hours \(([\d.]+) vs ([\d.]+)\); threshold ([<>]) ([\d.]+)\.", raw)
    if m:
        metric, ratio, inside, outside, op, threshold = m.groups()
        label = METRIC_GENITIVE.get(metric, metric)
        return prefix + (f'V tých istých hodinách bola hodnota {label} na dotknutých {_decimal(ratio)} '
                         f'oproti nedotknutým ({_decimal(inside)} oproti {_decimal(outside)}); '
                         f'hranica {_relation(op)} {_decimal(threshold)}.')

    # alarm_overlap: matching alarms in symptom windows plus other alarm types
    m = re.fullmatch(r"(\d+)/(\d+) complaint windows \((\d+%)\) have a matching '([^']+)' alarm\."
                     r"(?: Other alarms present: (\{.*\})\.)?", raw)
    if m:
        hits, windows, frac, _regex, others = m.groups()
        text = f'Zhoda v {hits} z {windows} okien ({_pct(frac)})'
        if others:
            counts = re.findall(r"'([^']+)':\s*(\d+)", others)
            if counts:
                text += '; iné alarmy: ' + ', '.join(f'{_alarm_name(name)} {count}' for name, count in counts)
        return prefix + text + '.'

    # onset_tracks_reference: daily onset vs sunset (or another reference)
    m = re.fullmatch(r"Daily onset moved from (\d\d:\d\d) to (\d\d:\d\d) over (\d+) days "
                     r"\(span ([\d.]+) min\); correlation with (\w+) r=([\d.-]+), slope ([\d.-]+), "
                     r"median offset ([+\-]?[\d.]+) min\.(?: A pattern tied to (\w+) would need r>=([\d.]+)\.)?", raw)
    if m:
        first, last, days, span, ref, r, slope, offset, need_ref, need_r = m.groups()
        text = (f'Začiatok chýb sa posunul z {first} na {last} počas {days} sledovaných dní '
                f'(rozpätie {_decimal(span)} min); korelácia {_with_reference(ref)} r = {_decimal(r)}, '
                f'sklon {_decimal(slope)}, mediánový posun {_decimal(offset)} min.')
        if need_ref:
            text += f' Vzor viazaný na {REFERENCES.get(need_ref, need_ref)} by potreboval r ≥ {_decimal(need_r)}.'
        return prefix + text

    m = re.fullmatch(r"No recurring (\w+) episodes above ([\d.]+) - nothing whose onset could track (\w+)\.", raw)
    if m:
        metric, threshold, ref = m.groups()
        return prefix + (f'Nezistili sa opakované epizódy ({METRIC_NOMINATIVE.get(metric, metric)}) '
                         f'nad hranicou {_decimal(threshold)}; nie je čo porovnávať {_with_reference(ref)}.')

    m = re.fullmatch(r"Only (\d+) days with an error episode - too few to establish a pattern\.", raw)
    if m:
        return prefix + f'Iba {m[1]} dní s výskytom chyby – príliš málo na spoľahlivý vzor.'

    # metric_in_windows, absolute level inside vs outside the symptom windows
    m = re.fullmatch(r"(mean|median|max|min) (\w+) inside complaint windows = ([\d.]+) "
                     r"\(outside ([\d.]+)\); threshold ([<>]) ([\d.]+)\.", raw)
    if m:
        agg, metric, inside, outside, op, threshold = m.groups()
        unit = _unit(metric)
        label = METRIC_GENITIVE.get(metric, metric)
        return prefix + (f'{AGGREGATES.get(agg, agg)} {label} počas sťažností {_decimal(inside)}{unit} '
                         f'(mimo {_decimal(outside)}{unit}), hranica {_relation(op)} {_decimal(threshold)}{unit}.')

    # metric_in_windows, ratio mode
    m = re.fullmatch(r"(\w+) inside complaint windows is (x[\d.]+) the level outside "
                     r"\(([\d.]+) vs ([\d.]+)\); threshold ([<>]) ([\d.]+)\.", raw)
    if m:
        metric, ratio, inside, outside, op, threshold = m.groups()
        label = METRIC_NOMINATIVE.get(metric, metric)
        return prefix + (f'Hodnota {label} počas sťažností je {_decimal(ratio)} oproti obdobiu mimo '
                         f'({_decimal(inside)} vs {_decimal(outside)}); hranica {_relation(op)} {_decimal(threshold)}.')

    # time_of_day_share: share of symptom occurrences inside a time band
    m = re.fullmatch(r"(\d+%) of (\d+) symptom occurrences fall between (\d\d:\d\d) and (\d\d:\d\d) "
                     r"\(busiest hours: ([^)]+)\)\.", raw)
    if m:
        share, count, start, end, busiest = m.groups()
        hours = busiest.replace('h', ' h')
        return prefix + (f'{_pct(share)} z {count} výskytov príznaku je medzi {start} a {end} '
                         f'(najčastejšie hodiny: {hours}).')

    # symptom_value_share: a self-reported field value (e.g. exit survey reason)
    m = re.fullmatch(r"(\d+%) of (\d+) records have (\w+) ~ '([^']+)' \(top: ([^)]+)\)\.", raw)
    if m:
        share, count, column, pattern, top = m.groups()
        top = re.sub(r'(\d+)%', r'\1 %', top)
        label = FIELDS.get(column, column)
        label = label[0].lower() + label[1:]
        return prefix + (f'{_pct(share)} z {count} záznamov má {label} s obsahom '
                         f'„{_pattern(pattern)}“ (najčastejšie: {top}).')

    # entity_event_precedes: event received shortly before the symptom
    m = re.fullmatch(r"(\d+%) of (\d+) affected entities received '([^']+)' within ([\d.]+) h "
                     r"before the symptom \(base rate in population (\d+%)\)\.", raw)
    if m:
        share, count, pattern, hours, base = m.groups()
        return prefix + (f'{_pct(share)} z {count} dotknutých entít dostalo udalosť '
                         f'„{_pattern(pattern)}“ do {_decimal(hours)} h pred príznakom '
                         f'(v populácii {_pct(base)}).')

    # event_near_onset, no matching event
    m = re.fullmatch(r"No matching event(?: at (.+?))? between (\d+\.\d+\.) and (\d+\.\d+\.) "
                     r"\(onset (\d+\.\d+\. \d\d:\d\d)\)\.", raw)
    if m:
        where, start, end, onset = m.groups()
        place = f' v lokalite {where}' if where else ''
        return prefix + (f'Nenašla sa zodpovedajúca udalosť{place} medzi {_date(start)} a {_date(end)} '
                         f'(začiatok {_date(onset)}).')

    # event_near_onset, matching event with its lag before onset
    m = re.fullmatch(r"'([^']+)'(?: at (.*?))? on (\d+\.\d+\.\d+) - (.*?) \((.*?)\)\.", raw)
    if m:
        detail = event(m[1])
        place = f' v lokalite {m[2]}' if m[2] else ''
        lag = re.match(r'([\d.]+) days before onset', m[4])
        when = f'{_decimal(lag[1])} dní pred začiatkom' if lag else 'v deň začiatku'
        return prefix + (f'{detail}{place}, {_date(m[3])}, {when} '
                         f'(začiatok {_date(m[5])}).')

    # Unknown engine wording: never leak raw numbers; the source record holds them.
    return prefix + 'Meranie je dostupné; podrobnosti sú v zdrojovom zázname.'

FIELDS = {'ticket_id':'Číslo záznamu', 'category':'Kategória', 'text':'Opis', 'drop_rate_pct':'Podiel prerušených hovorov (%)', 'exit_reason':'Dôvod odchodu'}
def field(s):
    if s not in FIELDS: raise ValueError('Untranslated field: '+s)
    return FIELDS[s]
EVENTS = {'FAN_FAILURE':'Porucha ventilátora', 'FAN_REPLACED':'Výmena ventilátora', 'LOGIN_FAIL':'Neúspešné prihlásenie', 'PSU_WARN':'Výstraha napájania', 'TEMP_HIGH':'Vysoká teplota', 'city works':'Mestské práce', 'Fan tray 2 failure':'Porucha ventilátora 2', 'Fan tray replaced by field tech':'Technik vymenil ventilátor', 'auto-cleared':'Automaticky odstránené', 'BATTERY_TEST':'Skúška batérie', 'DOOR_OPEN':'Otvorené dvere', 'GPS_SYNC_LOSS':'Strata synchronizácie GPS', 'LINK_FLAP':'Kolísanie spojenia', 'Timing reference lost, holdover':'Strata časovej referencie, záložný režim', 'VSWR_CLEARED':'Porucha antény odstránená', 'VSWR_HIGH':'Porucha antény', 'Connector re-tightened':'Konektor opäť dotiahnutý', 'Sector B antenna VSWR 1.6':'Anténa sektora B, hodnota 1.6', 'Parameter change: A3 offset':'Zmena parametra A3', 'SW upgrade 23.Q4 -> 24.Q1':'Aktualizácia programu 23.Q4 → 24.Q1', 'New residential block handed over (marketing note)':'Odovzdaný nový obytný blok', 'permit':'Povolenie', 'OK':'V poriadku', 'WARN':'Výstraha', 'processed':'Spracované', 'balance snapshot stale (replica lag 26h)':'Neaktuálny stav zostatkov (oneskorenie 26 h)', 'market':'Trh', 'tariff notice':'Oznámenie o tarife', 'vypadok':'výpadok', 'pomaly':'pomalé pripojenie'}
def event(s):
    if s in EVENTS: return EVENTS[s]
    m = re.fullmatch(r'DUNNING_RUN (C\d+) WARN balance snapshot stale \(replica lag (\d+)h\)', s)
    if m: return f'Upomínacia úloha {m[1]}: neaktuálny stav zostatkov (oneskorenie {m[2]} h)'

    # Generator descriptions and proper names are already Slovak; reject English machine labels.
    if re.search(r'\b(?:FAN|FAIL|WARN|ERROR|RUN|BATCH|processed|stale|upgrade|change|auto-cleared)\b', s, re.I):
        return 'Záznam udalosti'
    return s


ANCHOR_FIRST = 'Prvý dojem: {name} ({p:.0f} %)'
ANCHOR_FINAL = 'Záver: {name} ({p:.0f} %)'
ANCHOR_CHANGED = (
    '{k} rozhodujúcich zistení vyvrátilo prvý dojem',
    '{k} rozhodujúce zistenie vyvrátilo prvý dojem',
    '{k} rozhodujúce zistenia vyvrátili prvý dojem',
    '{k} rozhodujúce zistenia vyvrátili prvý dojem',
)
ANCHOR_STOOD = 'Prvý dojem zostal na čele. To samo ho ešte nepotvrdzuje'
ANCHOR_WARNINGS = {
    'HIGH': 'Prvý dojem stál najmä na tom, že je táto príčina bežná',
    'MEDIUM': 'Prvý dojem vyvrátili dôkazy',
    'LOW': '',
}
