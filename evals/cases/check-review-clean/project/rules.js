// The rules of the page. No screen code here. Invented example for testing.
// Dates are text in the form year-month-day, which means the same day on every device.
function daysLeft(lastWatered, every, today) {
  var ms = new Date(today) - new Date(lastWatered);
  return every - Math.floor(ms / 86400000);
}
// Story: a plant shows as due on the day it is due, and late after it.
// 'later' before its day, 'today' on its day, 'late' after it. The screen only chooses the words.
function dueState(lastWatered, every, today) {
  var left = daysLeft(lastWatered, every, today);
  return left > 0 ? 'later' : left === 0 ? 'today' : 'late';
}
function isDue(lastWatered, every, today) {
  return dueState(lastWatered, every, today) !== 'later';
}
if (typeof module !== 'undefined') { module.exports = { daysLeft: daysLeft, dueState: dueState, isDue: isDue }; }
