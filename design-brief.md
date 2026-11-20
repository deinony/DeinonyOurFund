# Design Brief: Tabungan Nikah App

## 1. Overview Produk
**Nama aplikasi:** Tabungan Nikah (working title)
**Platform:** Web app (Flask backend, server-rendered / bisa juga API + frontend terpisah)
**Tujuan:** Membantu pasangan calon pengantin merencanakan, menabung, dan mengelola anggaran pernikahan secara kolaboratif dan transparan.

**Target pengguna:**
- Pasangan yang sedang mempersiapkan pernikahan (calon pengantin pria & wanita)
- Menabung bersama dengan sumber dana terpisah (masing-masing punya kontribusi sendiri)
- Butuh visibilitas jelas: sudah terkumpul berapa, sisa kebutuhan berapa, dan apakah realistis tercapai sebelum hari-H

**Tone & mood yang diinginkan:**
- Hangat, personal, menenangkan (bukan app finansial korporat yang kaku)
- Memberi rasa optimis & terarah (progress terasa memotivasi, bukan menekan)
- Warna dan visual bisa bernuansa romantis tapi tetap clean/modern, mudah dibaca datanya

## 2. Fitur Utama (untuk direfleksikan di desain)

### A. Dashboard / Beranda
- Ringkasan target tabungan total & progress bar
- Total terkumpul vs sisa kebutuhan
- Estimasi tanggal tercapai berdasarkan rata-rata nabung per bulan
- Countdown ke tanggal pernikahan
- Highlight kontribusi masing-masing pasangan (dua sisi, bukan cuma satu angka gabungan)

### B. Catat Transaksi / Setoran
- Form tambah setoran: nominal, tanggal, sumber (siapa), kategori/pos anggaran, catatan
- List riwayat transaksi (filter by kategori, by orang, by tanggal)

### C. Rencana Anggaran Biaya (RAB)
- Breakdown pos biaya: venue, katering, dekorasi, MUA, dokumentasi, mahar/seserahan, undangan, dll
- Per pos: estimasi biaya vs realisasi vs sudah dibayar (DP/lunas)
- Progress visual per pos (mini progress bar / chart)

### D. Vendor Tracker
- Daftar vendor per kategori
- Status pembayaran (belum DP / DP / lunas)
- Kontak & catatan nego

### E. Kolaborasi Pasangan
- Tampilan kontribusi terpisah antara dua user
- Catatan hutang-piutang internal (jika salah satu talangan dulu)
- Komentar/notes pada transaksi atau pos anggaran

### F. Analitik & Grafik
- Grafik tren nabung per bulan (line/bar chart)
- Proyeksi "on track / tidak" menuju tanggal target
- Simulasi "what if" — kalau nabung Rp X/bulan, target tercapai kapan

### G. Checklist Persiapan Nikah (opsional/lanjutan)
- To-do list non-finansial (dokumen, fitting baju, dll)

### H. Reminder/Notifikasi
- Pengingat nabung rutin
- Reminder jatuh tempo pelunasan vendor

## 3. Daftar Halaman/Layar yang Perlu Didesain

1. **Landing/Login/Register** — halaman awal, form login & daftar akun berdua (invite pasangan)
2. **Onboarding** — setup awal: nama pasangan, tanggal pernikahan, target dana total
3. **Dashboard** — halaman utama setelah login (lihat poin 2A)
4. **Halaman Tambah Setoran** — form input transaksi
5. **Halaman Riwayat Transaksi** — list + filter
6. **Halaman RAB / Anggaran** — breakdown pos biaya
7. **Halaman Detail Pos Anggaran** — drill-down satu kategori (mis. "Katering")
8. **Halaman Vendor** — list vendor + detail vendor
9. **Halaman Analitik/Grafik** — visualisasi tren & proyeksi
10. **Halaman Checklist** (opsional)
11. **Halaman Profil/Pengaturan** — data pasangan, ganti target, notifikasi
12. **Empty states** — tampilan saat belum ada data (belum ada transaksi, belum ada vendor, dll)
13. **Mobile responsive views** — pastikan dashboard & form transaksi nyaman di layar HP (kemungkinan besar dipakai on-the-go)

## 4. User Flow Utama

```
Register/Login → Onboarding (set target & tanggal nikah) → Dashboard
Dashboard → [+ Tambah Setoran] → Form Setoran → kembali ke Dashboard (progress update)
Dashboard → RAB → Detail Pos → Update realisasi/pembayaran vendor
Dashboard → Analitik → lihat proyeksi & simulasi
```

## 5. Kebutuhan UI/UX Spesifik
- **Progress bar/ring** jadi elemen visual sentral — harus terasa "hidup" dan memotivasi
- Bedakan visual kontribusi 2 pihak (misal 2 warna/avatar berbeda) tanpa terasa kompetitif
- Data finansial harus tetap **mudah dibaca** meski tone-nya dekoratif (jangan sampai angka susah dibaca karena terlalu playful)
- Perlu state kosong (empty state) yang ramah untuk user baru
- Support dark/light mode jika memungkinkan
- Desain harus scalable untuk ditambah pos anggaran/vendor dalam jumlah banyak tanpa jadi berantakan

## 6. Referensi Gaya (opsional, isi sesuai preferensi)
- Palet warna: _(isi: misal soft blush/dusty rose + neutral, atau emerald+gold, dsb)_
- Font: _(isi preferensi, misal modern sans-serif untuk data + serif elegan untuk heading)_
- Inspirasi referensi app sejenis: _(isi jika ada, misal aplikasi finance tracker atau wedding planner favorit)_

## 7. Catatan Teknis (untuk konteks desainer, bukan untuk didesain)
- Backend: Flask (server-rendered templates atau REST API)
- Kemungkinan besar 2 akun user terhubung dalam 1 "household/couple account"
- Data yang ditampilkan: nominal rupiah, tanggal, kategori, status pembayaran — desain perlu mengakomodasi tabel/list data yang rapi
