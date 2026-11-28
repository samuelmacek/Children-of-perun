"""Slovak presentation vocabulary. Engine identifiers never become labels."""
import re

TITLES = {'hero_dsl':'Večerné výpadky DSL v štvrti', 'cell_gps':'Ranné zhoršenie mobilnej siete', 'churn_sms':'Náhly odchod zákazníkov'}
SOURCES = {'crm':'Zákaznícke záznamy', 'nms':'Správa siete', 'line':'Diagnostika liniek DSL', 'city':'Kalendár mestských prác', 'env':'Slnko a počasie', 'kpi':'Merania a evidencia buniek', 'load':'Vyťaženie siete PRB', 'oss':'Hlásenia siete', 'changes':'Záznam zmien', 'permits':'Stavebné povolenia', 'sms':'Záznam SMS', 'billing':'Fakturačné úlohy', 'market':'Informácie o trhu'}
NAMES = {'congestion':'Preťaženie prípojky vo večernej špičke', 'card_fault':'Porucha karty DSLAM', 'cpe_firmware':'Chyba programu modemu', 'water_ingress':'Voda v káblovej spojke', 'rein_led':'Elektrické impulzné rušenie z nového pouličného osvetlenia', 'unknown':'Príčina mimo znalostnej bázy', 'commuter_load':'Preťaženie siete rannou špičkou', 'hw_fault':'Porucha rádia alebo antény v sektore', 'sw_regression':'Chyba po aktualizácii programu', 'interference':'Vonkajšie rádiové rušenie', 'gps_timing':'Strata časovania GPS spôsobená stavebným žeriavom', 'competitor_price':'Zľava konkurencie', 'tariff_backlash':'Reakcia na zvýšenie vlastnej ceny', 'network_quality':'Problém kvality siete v regióne', 'false_suspension':'Chybná SMS o pozastavení služby'}
ACTIONS = {'congestion':'Zvýšiť kapacitu prípojky DSLAM-A.', 'card_fault':'Vymeniť kartu DSLAM.', 'cpe_firmware':'Vrátiť predchádzajúcu verziu programu modemu.', 'water_ingress':'Vysušiť a utesniť káblovú spojku.', 'rein_led':'Zapnúť ochranu pred impulzným rušením na dotknutých linkách a oznámiť rušenie mestu.', 'unknown':'Zozbierať ďalšie dáta a prizvať odborníka.', 'commuter_load':'Pridať kapacitu siete.', 'hw_fault':'Vymeniť rádiovú jednotku alebo prívod.', 'sw_regression':'Vrátiť predchádzajúcu verziu programu.', 'interference':'Premerať spektrum s regulátorom.', 'gps_timing':'Premiestniť anténu GPS alebo zálohovať časovanie a dohodnúť obmedzenie pohybu žeriava.', 'competitor_price':'Pripraviť retenčnú ponuku pre cenovo citlivých zákazníkov.', 'tariff_backlash':'Prehodnotiť zmenu ceny.', 'network_quality':'Odstrániť problém regionálnej siete.', 'false_suspension':'Zastaviť úlohu, ospravedlniť sa a poskytnúť kredit pre cyklus C3; kontrolovať aktuálnosť zostatkov.'}
QUESTIONS = dict(zip(('conc_street','conc_card','conc_cpe','util_high','line_errors','onset_sunset','works_electrical','rain','card_alarms','conc_site','conc_sector','midday','prb_high','gps_alarms','hw_alarms','sw_change','crane_permit','exit_price','conc_segment','conc_cycle','conc_tariff','conc_region','competitor_offer','tariff_notice','sms_before','billing_anomaly'),('Sú dotknuté linky sústredené na jednej ulici?','Sú dotknuté linky na jednej karte DSLAM?','Používajú zákazníci rovnaký model modemu?','Je prípojka DSLAM počas ťažkostí preťažená?','Majú dotknuté linky chyby CRC?','Sleduje začiatok chýb západ slnka?','Prebiehali na ulici práce na osvetlení?','Pršalo počas ťažkostí?','Zhodujú sa hlásenia karty s ťažkosťami?','Sú dotknuté bunky na jednom stanovišti?','Sú dotknuté bunky v jednom sektore?','Pokračuje zhoršenie aj na poludnie?','Je vyťaženie PRB vysoké?','Zhodujú sa hlásenia časovania GPS s výpadkami?','Zhodujú sa hlásenia porúch rádia s výpadkami?','Zmenil sa program pred začiatkom?','Bola pri stanovišti povolená stavba?','Uvádzajú odchádzajúci zákazníci cenu?','Sú odchádzajúci zákazníci citliví na cenu?','Sú odchádzajúci v jednom fakturačnom cykle?','Zvýšila sa cena tarify pre odchádzajúcich?','Sú odchádzajúci v jednom regióne?','Spustila konkurencia ponuku pred odchodmi?','Bolo oznámené zvýšenie ceny?','Dostali odchádzajúci varovnú SMS?','Hlásila fakturačná úloha problém?')))
REASONS = {'All checks passed; diagnosis is reliable.':'Všetky kontroly prešli; záver je podložený.', 'Uncollected data sources could overturn the leading hypothesis in the worst case.':'Nezozbierané zdroje by v najhoršom prípade mohli zmeniť vedúci záver.', 'The evidence margin between the leading hypothesis and its closest rival is too narrow.':'Rozdiel v dôkazoch oproti najbližšej alternatíve je príliš malý.', 'Base‑rate bias guard: leader only wins because of prior.':'Vedúci záver vedie iba preto, že je taká príčina častá.', 'Open‑set guard failed (key predictions or supporting source).':'Kľúčové predpoklady alebo podporný zdroj sa nepotvrdili; príčina môže byť iná.', 'No hypotheses are available.':'Nie sú dostupné žiadne hypotézy.', 'The leading conclusion is an unspecified cause.':'Vedúcim záverom je neurčená príčina.', 'A decisive measurement separating the leading conclusion from its closest alternative is unavailable.':'Chýba rozhodujúce meranie odlišujúce vedúci záver od najbližšej alternatívy.', 'Decisive measurements separating the leading conclusion from its closest alternatives are unavailable.':'Chýbajú rozhodujúce merania odlišujúce vedúci záver od najbližších alternatív.', 'Multiple strongly contradictory measurements argue against the leading conclusion.':'Viaceré merania výrazne odporujú vedúcemu záveru.', 'The leading conclusion lacks positive support from any measured source.':'Žiadny meraný zdroj nepodporuje vedúci záver.', 'No decisive measurement is missing and the measured facts support the leading conclusion.':'Nechýba rozhodujúce meranie a zistenia podporujú vedúci záver.', 'Dependency: removing one particular source would change the leading hypothesis.':'Odstránenie jedného zdroja by zmenilo vedúcu hypotézu.', 'Needed to evaluate a measurement that would strongly distinguish the leading conclusion from its closest alternative.':'Potrebný na meranie, ktoré výrazne odlíši vedúci záver od najbližšej alternatívy.', 'Needed to evaluate an unmeasured measurement relevant to the leading conclusion.':'Potrebný na vyhodnotenie ďalšieho merania dôležitého pre vedúci záver.', 'Possible second cause; evidence is insufficient to claim two causes.':'Možná druhá príčina; dôkazy nestačia na tvrdenie, že ide o dve príčiny.', 'Two hypotheses have distinct, independently sourced positive evidence; the pair is suspected, not confirmed.':'Dve hypotézy majú odlišné, nezávisle podložené dôkazy; dvojica je podozrivá, nie potvrdená.', 'Uncollected data sources could overturn the leading hypothesis in the worst case.':'Nezozbierané zdroje dát by v najhoršom prípade mohli vedúcu hypotézu prevrátiť.', 'The evidence margin between the leading hypothesis and its closest rival is too narrow.':'Rozdiel v dôkazoch medzi vedúcou hypotézou a jej najbližším rivalom je príliš malý.', 'Open‑set guard failed (key predictions or supporting source).':'Poistka proti neznámej príčine zlyhala (kľúčové predpovede alebo podporný zdroj).', 'Base‑rate bias guard: leader only wins because of prior.':'Poistka proti predsudku: vedúca hypotéza vedie len vďaka východiskovej pravdepodobnosti.', 'One strong contradiction with insufficient confirmed key predictions.':'Jeden silný rozpor a nedostatok potvrdených kľúčových predpovedí.', 'All checks passed; diagnosis is reliable.':'Všetky kontroly prešli; diagnóza je spoľahlivá.', 'Missing observation that could separate leader from rivals.':'Chýba pozorovanie, ktoré by vedúcu hypotézu odlíšilo od rivalov.', 'Failed observation could overturn the leading hypothesis.':'Test pozorovania zlyhal a jeho výsledok by mohol zmeniť vedúci záver.', 'Possible second cause noted; evidence is insufficient to claim it.':'Zaznamenaná možná druhá príčina; dôkazy nestačia na jej potvrdenie.'}
def reason(s):
    if s in REASONS: return REASONS[s]
    m = re.fullmatch(r'Only (\d+) of (\d+) key predictions of the leading hypothesis came true; the real cause may be one the knowledge base does not contain\.', s)
    if m: return f'Potvrdilo sa iba {m[1]} z {m[2]} kľúčových predpokladov vedúcej hypotézy; príčina môže chýbať v znalostnej báze.'
    m = re.fullmatch(r'Strong contradictions detected \((\d+) ≥ (\d+)\)\.', s)
    if m: return f'Zistené silné rozpory ({m[1]} ≥ {m[2]}).'
    m = re.fullmatch(r'Observation test failed \(value missing\) for observation (.+)\.', s)
    if m: return f'Test pozorovania {m[1]} zlyhal (hodnota chýba).'
    raise ValueError('Untranslated status: '+s)

def evidence(obs, measured):
    if measured is None or measured.result.value is None:
        return QUESTIONS[obs] + ' Zatiaľ nepreverené.'
    raw = measured.result.evidence
    prefix = QUESTIONS[obs] + (' Áno. ' if measured.result.value else ' Nie. ')
    m = re.fullmatch(r"(\d+%) of (\d+) affected \w+ share \w+ = '([^']+)' \(vs (\d+%) of all; lift (x[\d.]+)\)\.", raw)
    if m:
        group = {'False':'nie', 'True':'áno', 'price_sensitive':'cenovo citliví', 'standard':'štandardní'}.get(m[3], m[3])
        return prefix + f'{m[1]} zo {m[2]} dotknutých patrí do skupiny {group}; v celej populácii {m[4]}, násobok {m[5]}.'
    m = re.fullmatch(r".*? peaked above ([\d.]+) in (\d+/\d+) complaint windows \((\d+%)\); median daily peak during complaints ([\d.]+)\.", raw)
    if m:
        return prefix + f'Hranica {m[1]} bola prekročená v {m[2]} časových oknách ({m[3]}); medián denného maxima bol {m[4]}.'
    m = re.fullmatch(r"during complaint windows .*? is (x[\d.]+) that of unaffected ones in the same hours \(([\d.]+) vs ([\d.]+)\); threshold ([<>]) ([\d.]+)\.", raw)
    if m:
        return prefix + f'V rovnakom čase bola hodnota dotknutých {m[1]} oproti ostatným ({m[2]} oproti {m[3]}); hranica {m[4]} {m[5]}.'
    m = re.fullmatch(r"'([^']+)'(?: at (.*?))? on (\d+\.\d+\.\d+) - (.*?) \((.*?)\)\.", raw)
    if m:
        detail = event(m[1])
        lag = re.match(r'([\d.]+) days before onset', m[4])
        when = f'{lag[1]} dní pred začiatkom' if lag else 'v deň začiatku'
        return prefix + f'{detail}' + (f' – {m[2]}' if m[2] else '') + f', {m[3]}, {when} ({m[5]}).'
    numbers = re.findall(r'(?<![\w.])(?:x)?[-+]?\d+(?:[.:/]\d+)*(?:%|h)?', raw)
    return prefix + (('Namerané hodnoty: ' + ', '.join(numbers) + '.') if numbers else 'Meranie je dostupné.')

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
ANCHOR_STOOD = 'Prvý dojem obstál vo všetkých rozhodujúcich testoch'
ANCHOR_WARNINGS = {
    'HIGH': 'Prvý dojem stál najmä na tom, že je táto príčina bežná',
    'MEDIUM': 'Prvý dojem vyvrátili dôkazy',
    'LOW': '',
}
