document.querySelectorAll('[data-progress]').forEach(function (bar) {
  bar.style.width = bar.dataset.progress + '%';
});

document.querySelectorAll('[data-height]').forEach(function (bar) {
  bar.style.height = bar.dataset.height + '%';
});
