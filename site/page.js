const bn = thousand => thousand / 1e6;      // thousand rupees to billion rupees
const india = DATA.share.IND, china = DATA.share.CHN, last = DATA.years.length - 1;

$('intro').textContent = `In ${DATA.year}, India supplied ${fmt(india[last], 1)}% of Nepal's imports and China ${fmt(china[last], 1)}%. ` +
  `${fmt(DATA.one_country_groups)} of ${fmt(DATA.groups)} product groups get at least 80% from one country.`;

DATA.countries.slice(0, 15).forEach(([, name, real], i) => { if (real) $('country').add(new Option(name, i)); });

function simulate(country, blocked, transit, spare) {
  return DATA.products.map(([code, name, chapter, list]) => {
    let target = 0, other = 0, helpers = 0, count = 0;
    for (let i = 0; i < list.length; i += 2) {
      if (list[i] === country) target += list[i + 1];
      else {
        other += list[i + 1];
        if (DATA.countries[list[i]][2]) { helpers += list[i + 1]; count++; }
      }
    }
    const lost = blocked * target + transit * other;
    const covered = Math.min(lost, spare * (1 - transit) * helpers);
    return { code, name, chapter, lost, covered, missing: lost - covered, count };
  });
}

const gapChart = new Chart($('gap-chart'), {
  type: 'bar',
  data: { labels: [], datasets: [
    { label: 'Covered by others', data: [], backgroundColor: '#8fa3ad' },
    { label: 'Still missing', data: [], backgroundColor: css('--second') }] },
  options: { indexAxis: 'y', scales: { x: axis('Rs billion in a year', { stacked: true }), y: { stacked: true } } }
});

function update() {
  const value = id => +$(id).value / 100;
  ['blocked', 'transit', 'spare'].forEach(id => { $(id + '-v').textContent = $(id).value + '%'; });
  const country = +$('country').value, name = DATA.countries[country][1];
  const rows = simulate(country, value('blocked'), value('transit'), value('spare'));
  const sum = key => rows.reduce((a, r) => a + r[key], 0);
  const lost = sum('lost'), covered = sum('covered');
  $('result').textContent = lost === 0 ? 'Nothing is lost with these settings.'
    : `Nepal would lose imports worth Rs ${fmt(bn(lost))} billion in a year. Other countries could cover ${fmt(100 * covered / lost, 1)}% of that.`;
  const alone = rows.filter(r => r.lost > 0 && r.count === 0);
  $('alone').textContent = lost === 0 ? '' : `${fmt(alone.length)} of the products have no other supplier than ${name}.`;

  const byChapter = DATA.chapters.map((chapter, i) => {
    const part = rows.filter(r => r.chapter === i);
    return { chapter, covered: part.reduce((a, r) => a + r.covered, 0), missing: part.reduce((a, r) => a + r.missing, 0) };
  }).filter(c => c.covered + c.missing > 0).sort((a, b) => b.missing - a.missing).slice(0, 12);
  gapChart.data.labels = byChapter.map(c => c.chapter);
  gapChart.data.datasets[0].data = byChapter.map(c => bn(c.covered));
  gapChart.data.datasets[1].data = byChapter.map(c => bn(c.missing));
  gapChart.update();

  const top = rows.filter(r => r.missing > 0).sort((a, b) => b.missing - a.missing).slice(0, 10);
  fill('gaps', ['Product', 'Missing (Rs billion)', 'Other supplier countries'],
    top.map(r => [r.name, fmt(bn(r.missing), 1), r.count]), [1, 2]);
}
['country', 'blocked', 'transit', 'spare'].forEach(id => $(id).addEventListener('input', update));
update();

new Chart($('share-chart'), {
  type: 'line',
  data: { labels: DATA.years, datasets: [
    { label: 'India', data: india, borderColor: css('--main'), backgroundColor: css('--main') },
    { label: 'China', data: china, borderColor: css('--second'), backgroundColor: css('--second') }] },
  options: { scales: { y: axis('Share of imports (%)') } }
});

const h = DATA.history, diesel = DATA.fuel.find(f => f.description === 'Diesel');
$('history').textContent = `The border disruption of 2015 is a real example. Imports from India fell in ${h.groups_that_fell} product groups, and increases ` +
  `from other countries matched only ${fmt(h.replaced_pct)}% of that.` + (diesel ? ` Part of it was price: diesel fell ${fmt(-diesel.value_change_pct)}% in value ` +
  `but ${fmt(-diesel.quantity_change_pct)}% in quantity.` : '') + ' The 2015 earthquake also affected that year.';
const best = DATA.metrics.models[DATA.metrics.best_model];
$('predict').textContent = `Only a little. A model tried to find products whose imports would fall by 30% or more in ${DATA.metrics.test_year}. It found ` +
  `${fmt(100 * best.recall)}% of them, but only ${fmt(100 * best.precision)}% of its warnings were right.`;
