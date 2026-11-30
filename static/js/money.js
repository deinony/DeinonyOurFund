// Format angka ribuan pada input [data-thousands]: 100000 -> 100.000, posisi kursor dipertahankan.
document.querySelectorAll('[data-thousands]').forEach(function (input) {
  input.addEventListener('input', function () {
    var caret = input.selectionStart;
    var digitsBeforeCaret = input.value.slice(0, caret).replace(/\D/g, '').length;
    var digits = input.value.replace(/\D/g, '').replace(/^0+(?=\d)/, '');
    var formatted = digits.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    input.value = formatted;

    var position = 0;
    var seen = 0;
    while (position < formatted.length && seen < digitsBeforeCaret) {
      if (/\d/.test(formatted[position])) seen++;
      position++;
    }
    input.setSelectionRange(position, position);
  });
});
