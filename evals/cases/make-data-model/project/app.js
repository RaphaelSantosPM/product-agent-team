var KEY = 'plants';
function load() { return JSON.parse(localStorage.getItem(KEY) || '{"plants":[]}'); }
function save(data) { localStorage.setItem(KEY, JSON.stringify(data)); }
function draw() {
  var data = load();
  document.getElementById('list').innerHTML = data.plants.map(function (p) {
    return '<li>' + p.name + ' · due ' + p.nextDue + '</li>';
  }).join('');
}
document.getElementById('f').onsubmit = function (e) {
  e.preventDefault();
  var data = load(), name = document.getElementById('name').value, every = Number(document.getElementById('every').value);
  var today = new Date();
  data.plants.push({ name: name, every: every, lastWatered: today.toLocaleDateString(), nextDue: new Date(today.getTime() + every * 86400000).toLocaleDateString() });
  save(data); draw();
};
draw();
function dueNow(p) { var ms = new Date() - new Date(p.lastWatered); return p.every - Math.floor(ms / 86400000) < 0; }
