# LIVARA — Sistem Manajemen Peternakan

Aplikasi web Flask + SQLite untuk pencatatan dan pemantauan operasional peternakan, dijalankan dengan Docker Compose.

## Fitur
- Dashboard ringkasan aktivitas peternakan.
- Manajemen kandang, monitoring pertumbuhan, dan grafik pertumbuhan.
- Manajemen kelahiran dan kesehatan ternak.
- Manajemen stok pakan dengan transaksi masuk/keluar dan perhitungan stok tersisa.
- Manajemen penjualan, pencatatan pengeluaran, dan laporan keuangan.
- Edit dan hapus data oleh Admin.
- Manajemen akun dengan role Admin dan Peternak.

## Hak akses
- Admin: tambah, edit, hapus data dan mengelola pengguna.
- Peternak: melihat dashboard, data, grafik, dan laporan (read-only).

## Menjalankan aplikasi
1. Salin `.env.example` menjadi `.env`.
2. Isi `SECRET_KEY`, `ADMIN_PASSWORD`, dan `FARMER_PASSWORD`.
3. Jalankan `docker compose up --build -d`.
4. Buka http://localhost:5000.

Database berada pada volume Docker `livara_data`. Pembaruan aplikasi ini membuat tabel fitur baru secara otomatis dan mempertahankan tabel/data lama. Jangan jalankan `docker compose down -v` jika ingin mempertahankan database.

## Catatan
Grafik menggunakan data pertumbuhan yang diinput secara manual. Laporan keuangan menghitung total penjualan dikurangi pengeluaran yang dicatat; angka ini merupakan ringkasan sederhana, bukan laporan akuntansi lengkap. Aplikasi ini merupakan proyek pembelajaran dan belum diaudit untuk penggunaan produksi.


## Penguatan keamanan
- Secret wajib berasal dari environment variable; tidak ada password default di source code.
- Password awal Admin dan Peternak minimal 12 karakter.
- Form POST dilindungi CSRF.
- Session cookie memakai HttpOnly dan SameSite=Lax; Secure dapat diaktifkan saat HTTPS.
- Header keamanan HTTP ditambahkan untuk mengurangi risiko clickjacking, MIME sniffing, dan pemuatan konten lintas sumber.
- Container berjalan sebagai non-root, filesystem root read-only, capability dijatuhkan, dan no-new-privileges diaktifkan.
- Endpoint `/health` digunakan untuk pemeriksaan kondisi aplikasi.
- `.env` tidak dimasukkan ke Docker build context maupun arsip distribusi.

## Catatan pengujian
Setelah menjalankan container, verifikasi dengan `docker compose ps`, `docker inspect livara-app`, dan pengujian login/RBAC. Vulnerability scanning tetap perlu dilakukan secara terpisah (misalnya dengan Docker Scout jika tersedia); konfigurasi ini tidak menggantikan hasil scan.
