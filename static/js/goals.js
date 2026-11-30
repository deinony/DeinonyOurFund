document.querySelectorAll('[data-progress]').forEach(function (bar) {
  bar.style.width = bar.dataset.progress + '%';
});

(function () {
  var dialog = document.getElementById('goalDialog');
  if (!dialog) return;

  var form = dialog.querySelector('form');
  var fileInput = form.querySelector('input[type="file"]');
  var preview = form.querySelector('[data-role="preview"]');
  var previewHint = form.querySelector('[data-role="hint"]');
  var imageError = form.querySelector('[data-role="image-error"]');
  var removeImage = form.querySelector('[data-role="remove-image"]');
  var colorInput = form.querySelector('input[type="color"]');
  var colorValue = form.querySelector('[data-role="color-value"]');
  var originalPreview = preview.dataset.original || '';
  var maxBytes = parseInt(fileInput.dataset.maxBytes, 10);
  var MAX_DIMENSION = 1024;

  function resetPreview() {
    imageError.hidden = true;
    if (originalPreview) {
      preview.src = originalPreview;
      preview.hidden = false;
      previewHint.hidden = true;
    } else {
      preview.hidden = true;
      preview.removeAttribute('src');
      previewHint.hidden = false;
    }
  }

  function showImageError(message) {
    fileInput.value = '';
    resetPreview();
    imageError.textContent = message;
    imageError.hidden = false;
  }

  document.querySelectorAll('[data-open-dialog="goalDialog"]').forEach(function (button) {
    button.addEventListener('click', function () { dialog.showModal(); });
  });
  form.querySelector('[data-role="close"]').addEventListener('click', function () { dialog.close(); });
  dialog.addEventListener('click', function (event) {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', function () {
    form.reset();
    colorValue.textContent = colorInput.value;
    resetPreview();
  });

  colorInput.addEventListener('input', function () {
    colorValue.textContent = colorInput.value;
  });

  // Kecilkan gambar di browser supaya hemat penyimpanan database dan kuota upload.
  function shrinkImage(file) {
    if (!/^image\/(jpeg|png|webp)$/.test(file.type) || !window.createImageBitmap) {
      return Promise.resolve(file);
    }
    return createImageBitmap(file).then(function (bitmap) {
      var scale = Math.min(1, MAX_DIMENSION / Math.max(bitmap.width, bitmap.height));
      var canvas = document.createElement('canvas');
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      var context = canvas.getContext('2d');
      context.fillStyle = '#fff';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          if (!blob || blob.size >= file.size) return resolve(file);
          resolve(new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' }));
        }, 'image/jpeg', 0.82);
      });
    }).catch(function () { return file; });
  }

  fileInput.addEventListener('change', function () {
    var file = fileInput.files[0];
    if (!file) {
      resetPreview();
      return;
    }
    if (!/^image\//.test(file.type)) {
      showImageError('File harus berupa gambar.');
      return;
    }
    shrinkImage(file).then(function (result) {
      if (result.size > maxBytes) {
        showImageError('Gambar terlalu besar. Maksimal ' + Math.round(maxBytes / 1024 / 1024) + ' MB.');
        return;
      }
      if (result !== file) {
        var transfer = new DataTransfer();
        transfer.items.add(result);
        fileInput.files = transfer.files;
      }
      imageError.hidden = true;
      preview.src = URL.createObjectURL(result);
      preview.hidden = false;
      previewHint.hidden = true;
      if (removeImage) removeImage.checked = false;
    });
  });
})();
