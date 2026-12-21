// The rules of the page. No screen code here. Invented example for testing.
function daysLeft(lastWatered, every, today) {
  var ms = new Date(today) - new Date(lastWatered);
  return every - Math.floor(ms / 86400000);
}
if (typeof module !== 'undefined') { module.exports = { daysLeft: daysLeft }; }
// Story: a plant shows as due on the day it is due, and late after it.
function isDue(lastWatered, every, today) {
  return daysLeft(lastWatered, every, today) < 0;
}
if (typeof module !== 'undefined') { module.exports.isDue = isDue; }
