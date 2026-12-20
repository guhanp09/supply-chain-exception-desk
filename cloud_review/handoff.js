'use strict';
const get = id => document.getElementById(id);
const write = (id, value) => { get(id).textContent = value; };
const buttons = Array.from(document.querySelectorAll('button[data-key]'));
function show(results, key) {
  const r = results[key].response;
  const next = r.actions[0];
  const clear = !r.failures.length;
  buttons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.key === key)));
  document.querySelector('article').classList.toggle('clear', clear);
  write('gate-count', (r.gates.length - r.failures.length) + ' of ' + r.gates.length + ' checks passed');
  write('decision',r.recommendation);
  write('cause', (clear ? '' : next.order + ' · ') + next.cause);
  write('action', next.action);
  write('owner',next.owner);
  write('due',new Date(next.due + 'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}));
  get('checks').replaceChildren(...r.gates.map(gate => {
    const row = document.createElement('div');
    row.className='check';
    const score = document.createElement('span');
    score.textContent=gate.value;
    const flag = document.createElement('b');
    flag.className=gate.passed ? 'ok' : '';
    flag.textContent=gate.passed ? 'Pass' : 'Hold';
    row.append(document.createTextNode(gate.name),score,flag);
    return row;
  }));
  get('result').hidden=false;
  get('status').className='sr';
  write('status', r.recommendation + '. ' + next.cause + ' Next action for ' + next.owner + '.');
}
fetch('handoff.json').then(resp => {
  if (!resp.ok) throw new Error('No audit');
  return resp.json();
}).then(data => {
  show(data, 'missing');
  for (const b of buttons) b.addEventListener('click', () => show(data, b.dataset.key));
}).catch(() => {
  get('status').className='';
  write('status','The saved results could not load. Open the initial audit below.');
  buttons.forEach(b => { b.disabled=true; });
});
