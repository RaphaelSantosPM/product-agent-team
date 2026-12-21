// The screen. Every rule about dates lives in rules.js. Invented example for testing.
var KEY = 'plants';
function load() {
  try {
    var data = JSON.parse(localStorage.getItem(KEY));
    return data && Array.isArray(data.plants) ? data : { version: 1, plants: [] };
  } catch (e) { return { version: 1, plants: [] }; }
}
function save(data) { localStorage.setItem(KEY, JSON.stringify(data)); }
function isoDay(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
function draw() {
  var list = document.getElementById('list'), today = isoDay(new Date());
  list.textContent = '';
  load().plants.forEach(function (p) {
    var item = document.createElement('li');
    var left = daysLeft(p.lastWatered, p.every, today), words = { later: 'in ' + left + ' days', today: 'due today', late: -left + ' days late' };
    item.textContent = p.name + ' · ' + words[dueState(p.lastWatered, p.every, today)];
    list.appendChild(item);
  });
}
document.getElementById('f').onsubmit = function (e) {
  e.preventDefault();
  var name = document.getElementById('name').value.trim(), every = Number(document.getElementById('every').value);
  var msg = document.getElementById('msg');
  if (!name) { msg.textContent = 'Give the plant a name.'; return; }
  if (!Number.isInteger(every) || every < 1) { msg.textContent = 'Days must be a whole number, 1 or more.'; return; }
  msg.textContent = '';
  var data = load();
  data.plants.push({ name: name, every: every, lastWatered: isoDay(new Date()) });
  save(data); draw();
};
draw();
