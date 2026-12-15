# Create-Map-IDW

**Buat peta iklim BMKG siap terbit melalui Google Colab, tanpa perlu mahir pemrograman.** Upload file prakiraan atau analisis, lalu pilih jenis peta. Peta akan dibuat menggunakan template resmi BMKG. Laporan Word juga bisa dibuat, lengkap dengan narasi AI dan tabel per kabupaten/kota.

Dibuat untuk Stasiun Klimatologi [BMKG](https://www.bmkg.go.id/) Papua Barat dan Papua Barat Daya. Peta bisa dibuat dari file untuk provinsi atau kabupaten/kota mana pun di Indonesia. Data normal bawaan periode 1991–2020 hanya mencakup Papua Barat dan Papua Barat Daya.

![Peta prakiraan curah hujan, Januari 2026](docs/images/prakiraan_ch.jpg)

**Daftar isi:** [Contoh hasil](#contoh-hasil) · [Cara pakai](#cara-pakai-langkah-demi-langkah) · [Aturan menulis pengaturan](#aturan-menulis-pengaturan) · [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta) · [Penjelasan pengaturan](#penjelasan-setiap-pengaturan) · [File yang perlu di-upload](#file-yang-perlu-di-upload) · [Jika terjadi masalah](#jika-terjadi-masalah) · [Fitur](#fitur) · [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan) · [Menjalankan dari command line](#menjalankan-dari-command-line)

## Contoh hasil

Semua gambar berikut dibuat oleh package ini menggunakan file BMKG asli, tanpa edit manual.

| | |
|---|---|
| ![Analisis Curah Hujan](docs/images/analisis_ch.jpg) **Analisis Curah Hujan**: curah hujan bulanan hasil pengamatan, dibagi menjadi 9 kelas dari *Rendah* hingga *Sangat Tinggi* | ![Analisis Sifat Hujan](docs/images/analisis_sh.jpg) **Analisis Sifat Hujan**: curah hujan sebagai persentase terhadap normal, dengan kategori *Bawah Normal* / *Normal* / *Atas Normal* |
| ![Verifikasi](docs/images/verifikasi.jpg) **Verifikasi**: membandingkan prakiraan dengan hasil pengamatan. Nilai akurasi (PC), HSS, dan PSS tercetak pada peta | ![SPI](docs/images/spi.jpg) **SPI**: Standardized Precipitation Index untuk 1 bulan, dengan palet resmi BMKG yang terdiri atas 7 kelas |
| ![Normal](docs/images/normal.jpg) **Normal**: normal iklim 1991–2020 untuk bulan yang dipilih, tanpa perlu meng-upload file | ![HTH](docs/images/hth.jpg) **HTH**: Hari Tanpa Hujan berturut-turut untuk setiap pos hujan |

![Probabilistik](docs/images/probabilistik.jpg)
**Probabilistik**: enam panel peluang (< 50, < 100, < 150, > 50, > 100, > 150 mm) dalam satu lembar.

## Cara pakai (langkah demi langkah)

Siapkan akun Google dan file data. Tidak ada yang perlu di-install di komputer.

**Cara tercepat: notebook siap pakai.** Buka [Prakiraan.ipynb di Colab](https://colab.research.google.com/github/nashathur/Create-Map-IDW/blob/main/Prakiraan.ipynb). Notebook ini hanya berisi satu cell:

1. Ubah pengaturan di cell (jenis peta, wilayah, periode, versi, opsi). Setiap baris punya penjelasan singkat.
2. Jalankan cell. Pengaturan diperiksa dulu, lalu tombol **Browse** muncul untuk upload file (peta Verifikasi dan Bias meminta dua file; peta Normal tidak meminta file).
3. Peta ditampilkan di bawah cell, lalu semua file hasil (PNG, serta CSV dan Word jika dipilih) di-download dengan nama yang mudah dibaca. Jika browser bertanya apakah situs boleh men-download beberapa file, pilih **Izinkan**.

Cell itu memanggil `create_map(...)` dengan pengaturan yang ditulis langsung; tahun, bulan, dasarian dan versi selalu diisi sendiri, tidak dibaca dari nama file. Langkah 1–5 di bawah ini adalah cara lama dengan `cfg` dan `execute()`, dan masih bisa dipakai.

### Langkah 1: Buka Google Colab

Buka [colab.research.google.com](https://colab.research.google.com) dan login dengan akun Google. Lalu, klik **New notebook**.

Notebook terdiri atas kotak-kotak yang disebut **cell**. Untuk menjalankan cell, klik tombol ▶ di sebelah kiri cell. Cell juga bisa dijalankan dengan mengeklik bagian dalamnya, lalu menekan **Ctrl + Enter**. Untuk menambah cell, klik **+ Code** di bagian atas.

### Langkah 2: Install package (cell pertama)

Copy baris berikut ke cell pertama, lalu jalankan cell itu. Prosesnya perlu sekitar setengah menit. Ulangi langkah ini setiap kali membuka Colab.

```python
!pip install git+https://github.com/nashathur/Create-Map-IDW.git -q
```

### Langkah 3: Isi pengaturan dan jalankan (cell kedua)

Tambahkan cell baru, lalu copy kode berikut ke dalamnya. Ubah nilai pengaturan di bagian atas sesuai peta yang ingin dibuat, lalu jalankan cell. Jika belum yakin cara mengubahnya, baca [Aturan menulis pengaturan](#aturan-menulis-pengaturan) atau copy contoh dari [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta).

Contoh berikut membuat **peta Prakiraan Curah Hujan untuk Januari 2026** di Papua Barat dan Papua Barat Daya:

```python
from IPython.display import clear_output
from Main import cfg, execute

# ===== 1. PETA YANG DIBUAT =====
cfg.jenis_peta = 'Prakiraan'        # Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, atau HTH
cfg.tipe_peta  = ['Curah Hujan']    # 'Curah Hujan', 'Sifat Hujan', atau 'SPI'
cfg.skala_peta = 'Bulanan'          # 'Bulanan' atau 'Dasarian'

# ===== 2. WILAYAH DAN NAMA STASIUN =====
cfg.provinsi     = 'Papua Barat, Papua Barat Daya'
cfg.kabupaten    = None
cfg.wilayah      = None                   # deprecated; gunakan provinsi/kabupaten
cfg.nama_stasiun = 'Stasiun Klimatologi Papua Barat'

# ===== 3. PERIODE YANG DIPETAKAN (muncul di judul) =====
cfg.year     = 2026
cfg.month    = 1                    # bulan: 1 = Januari ... 12 = Desember
cfg.dasarian = 1                    # 1, 2, atau 3 (hanya dipakai peta Dasarian)

# ===== 4. TANGGAL VERSI (tanggal peta diterbitkan) =====
cfg.year_ver     = 2025
cfg.month_ver    = 12
cfg.dasarian_ver = 1

# ===== 5. OPSI TAMBAHAN =====
cfg.hgt         = True              # True = latar laut berwarna kedalaman
cfg.create_word = True              # True = buat juga laporan Word
cfg.png_only    = False             # biarkan False
cfg.export_csv  = False             # True = simpan juga data dalam CSV
cfg.verif_mode  = 'kuantitatif'     # khusus Verifikasi: 'kuantitatif' atau 'kualitatif'

# ===== JANGAN UBAH BARIS DI BAWAH INI =====
for tipe in cfg.tipe_peta:
    clear_output()
    map_data = execute(cfg.jenis_peta, tipe, cfg.skala_peta, cfg.month)
```

### Langkah 4: Upload file data

Setelah cell selesai dijalankan, tombol **Choose Files** akan muncul di bawahnya. Klik tombol itu, lalu pilih file data. File yang diminta bergantung pada jenis peta. Lihat tabel [File yang perlu di-upload](#file-yang-perlu-di-upload) untuk mengetahui file yang perlu disiapkan.

- Peta **Verifikasi** dan **Bias** meminta dua file secara berurutan: file **prakiraan** dulu, lalu file **analisis**.
- Peta **Normal** tidak perlu file.

### Langkah 5: Ambil hasilnya

- **Peta** akan tampil di bawah cell. Untuk menyimpannya, klik kanan gambar, lalu pilih **Save image as**.
- **Laporan Word** (jika `cfg.create_word = True`) tersimpan di panel file Colab. Klik ikon folder 📁 di sisi kiri, klik kanan file `.docx`, lalu pilih **Download**.

Saat pertama kali dijalankan, package mengunduh batas kabupaten yang diminta dengan detail penuh dan satu file kecil untuk wilayah tetangga berwarna abu-abu. Untuk Papua Barat dan Papua Barat Daya, unduhan ini sekitar 22,4 MB; dengan data kedalaman laut, totalnya sekitar 27 MB. Template, tabel normal, template Word, dan font sudah termasuk di package. Di Colab baru, instalasi perlu sekitar 31–33 detik. Pembuatan satu peta raster setelah unduhan awal perlu sekitar 13–15 detik; peta probabilistik sekitar 74 detik. Waktu dapat berbeda menurut runtime.

Untuk membuat peta lain, ubah pengaturan di cell kedua, lalu jalankan kembali. Cell pertama tidak perlu dijalankan ulang.

## Aturan menulis pengaturan

Kode pengaturan di atas menggunakan Python. Yang perlu diubah hanya nilai di sebelah kanan tanda `=`. Ikuti aturan berikut:

| Jenis nilai | Cara menulis | Contoh |
|---|---|---|
| Teks | diapit tanda kutip `'...'` | `cfg.skala_peta = 'Bulanan'` |
| Angka | tanpa tanda kutip | `cfg.month = 1` |
| Ya / tidak | `True` atau `False`, huruf depan kapital, tanpa kutip | `cfg.hgt = True` |
| Daftar | diapit kurung siku `[...]`, isi dipisah koma | `cfg.tipe_peta = ['Curah Hujan', 'Sifat Hujan']` |

- Teks setelah tanda `#` hanya berfungsi sebagai catatan dan tidak dijalankan.
- Tulis pilihan teks dengan ejaan dan huruf kapital yang tepat. Contohnya, gunakan `'Curah Hujan'`, bukan `'curah hujan'`. Untuk `cfg.provinsi` dan `cfg.kabupaten`, nama harus cocok setelah dibersihkan; nama yang tidak dikenal akan menampilkan saran, tetapi tidak dipilih otomatis. `cfg.wilayah` lama masih memakai pencocokan fuzzy selama satu rilis dan menampilkan `FutureWarning`.
- Jangan menghapus tanda kutip, kurung siku, atau spasi di awal baris `clear_output()` dan `map_data = ...`.
- Jika mengisi lebih dari satu tipe, misalnya `['Curah Hujan', 'Sifat Hujan']`, program akan membuat satu peta untuk setiap tipe secara berurutan.

## Pengaturan siap pakai untuk setiap jenis peta

Pada cell kedua, ganti bagian **1. PETA YANG DIBUAT** dengan baris yang sesuai pada tabel berikut. Isi bagian lainnya (wilayah, periode, tanggal versi, dan opsi) seperti biasa.

| Peta yang ingin dibuat | Isi bagian 1 dengan |
|---|---|
| Prakiraan Curah Hujan bulanan | `cfg.jenis_peta = 'Prakiraan'`<br>`cfg.tipe_peta = ['Curah Hujan']`<br>`cfg.skala_peta = 'Bulanan'` |
| Prakiraan Sifat Hujan dasarian | `cfg.jenis_peta = 'Prakiraan'`<br>`cfg.tipe_peta = ['Sifat Hujan']`<br>`cfg.skala_peta = 'Dasarian'` |
| Analisis Curah Hujan **dan** Sifat Hujan bulanan | `cfg.jenis_peta = 'Analisis'`<br>`cfg.tipe_peta = ['Curah Hujan', 'Sifat Hujan']`<br>`cfg.skala_peta = 'Bulanan'` |
| Analisis SPI | `cfg.jenis_peta = 'Analisis'`<br>`cfg.tipe_peta = ['SPI']`<br>`cfg.skala_peta = 'Bulanan'` |
| Verifikasi prakiraan curah hujan | `cfg.jenis_peta = 'Verifikasi'`<br>`cfg.tipe_peta = ['Curah Hujan']`<br>`cfg.skala_peta = 'Bulanan'` |
| Prakiraan Probabilistik | `cfg.jenis_peta = 'Probabilistik'`<br>`cfg.tipe_peta = ['Curah Hujan']`<br>`cfg.skala_peta = 'Bulanan'` |
| Normal curah hujan | `cfg.jenis_peta = 'Normal'`<br>`cfg.tipe_peta = ['Curah Hujan']`<br>`cfg.skala_peta = 'Bulanan'` |
| Monitoring HTH | `cfg.jenis_peta = 'HTH'`<br>`cfg.tipe_peta = ['Curah Hujan']`<br>`cfg.skala_peta = 'Dasarian'` |

Untuk peta **Dasarian**, isi juga `cfg.dasarian` dengan 1, 2, atau 3. Pada peta **HTH**, tanggal "Update" diambil dari pengaturan `cfg.dasarian_ver`, `cfg.month_ver`, dan `cfg.year_ver`.

## Penjelasan setiap pengaturan

| Pengaturan | Artinya | Contoh |
|---|---|---|
| `cfg.jenis_peta` | Jenis peta | `'Prakiraan'` |
| `cfg.tipe_peta` | Besaran yang akan dipetakan. Tulis dalam kurung siku | `['Curah Hujan']` |
| `cfg.skala_peta` | Bulanan atau Dasarian (periode sepuluh hari). Normal dan SPI hanya tersedia bulanan | `'Bulanan'` |
| `cfg.provinsi` | Satu atau beberapa provinsi. Dapat berupa teks dipisahkan koma atau list. Cocokkan nama persis setelah pembersihan | `'Papua Barat, Papua Barat Daya'` |
| `cfg.kabupaten` | Satu atau beberapa kabupaten/kota. Dapat berupa teks dipisahkan koma atau list. Bisa digunakan bersama `cfg.provinsi`; hasilnya gabungan. Awalan `Kab`/`Kabupaten` diabaikan, tetapi `Kota` tetap | `['Raja Ampat', 'Kota Sorong']` |
| `cfg.wilayah` | Deprecated; untuk satu rilis lagi tetap berfungsi dengan pencocokan fuzzy lama dan mengeluarkan `FutureWarning`. Bedanya: jika dua nama sama-sama cocok (misalnya `'Sorong Selatan'`), proses berhenti dengan error, tidak lagi memilih acak; pindahkan nama itu ke `cfg.kabupaten` atau `cfg.provinsi`. Tidak boleh digabung dengan `cfg.provinsi` atau `cfg.kabupaten` | `'Papua Barat, Papua Barat Daya'` |
| `cfg.nama_stasiun` | Nama kantor yang dicetak dengan huruf kapital di bawah logo BMKG | `'Stasiun Klimatologi Papua Barat'` |
| `cfg.year`, `cfg.month`, `cfg.dasarian` | Tahun, bulan (1–12), dan Dasarian (1–3) untuk peta. Informasi ini muncul pada judul | `2026`, `1`, `1` |
| `cfg.year_ver`, `cfg.month_ver`, `cfg.dasarian_ver` | Tanggal versi atau tanggal terbit peta. Tanggal ini ditampilkan sebagai "Versi" atau "Update" pada HTH | `2025`, `12`, `1` |
| `cfg.hgt` | `True`: laut diberi warna sesuai kedalamannya. `False`: laut ditampilkan polos | `True` |
| `cfg.create_word` | `True`: buat laporan Word juga | `True` |
| `cfg.export_csv` | `True`: simpan data titik grid di dalam wilayah ke file CSV | `False` |
| `cfg.verif_mode` | Khusus Verifikasi: `'kuantitatif'` (9 kelas curah hujan) atau `'kualitatif'` (4 kelas) | `'kuantitatif'` |
| `cfg.png_only` | `True`: buat peta mentah tanpa template, latar laut, dan laporan Word. Biasanya, biarkan pengaturan ini tetap `False` | `False` |

## File yang perlu di-upload

File bisa berupa CSV atau Excel (`.csv`, `.xls`, `.xlsx`). Nama kolom koordinat bisa berupa `LON`/`BUJUR`/`LONGITUDE` dan `LAT`/`LINTANG`/`LATITUDE`. Data BMKG 0,05° dengan kolom `NOGRID, LON, LAT, ...` adalah input yang biasa digunakan. Grid diinterpolasi ke grid yang lebih rapat menggunakan *PCHIP* (*Piecewise Cubic Hermite Interpolating Polynomial*), lalu hasilnya dipotong mengikuti wilayah peta. Peta HTH tetap menampilkan setiap pos hujan sebagai titik.

| Peta | File yang di-upload | Kolom nilai yang harus tersedia |
|---|---|---|
| Prakiraan Curah Hujan | prakiraan | `VAL` (bulanan) atau `CH` (dasarian) |
| Prakiraan Sifat Hujan | prakiraan | `VAL` (bulanan) atau `SH` (dasarian), dalam % terhadap normal |
| Analisis Curah Hujan | analisis | `CH` |
| Analisis Sifat Hujan | analisis | `SH%` |
| SPI (Prakiraan atau Analisis) | prakiraan atau analisis | `SPI` / `VALSPI` / `VAL_SPI` / `NILAI_SPI` |
| Probabilistik | prakiraan | `b50, b100, b150, a50, a100, a150` (%) |
| Verifikasi, Bias | prakiraan **dan** analisis, pada titik grid yang sama | prakiraan `CH` atau `VAL`; analisis `CH` (khusus curah hujan) |
| Normal | tidak ada (data normal bawaan periode 1991–2020 untuk Papua Barat dan Papua Barat Daya) | |
| HTH | daftar pos hujan | `INDEKS_HTH`, kode 0–6 (pemisah `;` atau `,`) |

## Jika terjadi masalah

| Pesan atau gejala | Penyebab | Yang perlu dilakukan |
|---|---|---|
| `ModuleNotFoundError: No module named 'Main'` | Package belum ter-install atau Colab baru dibuka kembali | Jalankan lagi cell pertama (Langkah 2) |
| `SyntaxError` atau `NameError` | Pengaturan salah ditulis, misalnya tanda kutip terhapus atau `true` ditulis dengan huruf kecil | Periksa baris yang disebutkan dalam pesan. Lihat [Aturan menulis pengaturan](#aturan-menulis-pengaturan) |
| `Kolom 'VAL' atau 'CH' tidak ditemukan ...` (atau kolom lain) | File tidak memiliki kolom yang diperlukan untuk peta, atau file yang di-upload tidak sesuai | Pesan akan menampilkan kolom yang tersedia. Bandingkan dengan tabel [File yang perlu di-upload](#file-yang-perlu-di-upload) |
| `RegionError: NOT_FOUND: no kabupaten "..."` (atau `no provinsi "..."`), diikuti saran `did you mean ...?` | Nama pada `cfg.provinsi` atau `cfg.kabupaten` tidak cocok setelah pembersihan dan alias | Pakai salah satu nama yang disarankan. Daftar lengkap: `from Main.static import list_regions; list_regions()` |
| `Nilai bulan tidak valid` / `Nilai dasarian tidak valid` | Bulan di luar 1–12 atau Dasarian di luar 1–3 | Perbaiki nilai `cfg.month` atau `cfg.dasarian` |
| `Format file tidak didukung` | File bukan CSV atau Excel | Simpan ulang file dalam format `.csv` atau `.xlsx` |
| Pembuatan peta pertama berlangsung lama | Package sedang mengunduh batas kabupaten yang diminta dan file wilayah tetangga abu-abu. Papua Barat dan Papua Barat Daya sekitar 22,4 MB; Raja Ampat sekitar 13,7 MB. Kedalaman laut menambah 4,5 MB | Tunggu sampai unduhan selesai. File tetangga abu-abu sendiri sekitar 8,1 MB dan hanya digambar, tidak dihitung |
| Narasi laporan Word terasa kaku | Layanan AI Gemini mungkin sedang tidak tersedia sehingga program menggunakan narasi template | Jalankan kembali nanti jika ingin mencoba membuat narasi AI |

## Fitur

- **Jenis peta**: Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, HTH, dan SPI. Prakiraan, Analisis, Verifikasi, dan Probabilistik tersedia dalam skala *Bulanan* atau *Dasarian*. Normal dan SPI hanya tersedia bulanan.
- **Pilihan wilayah**: gunakan `cfg.provinsi` dan/atau `cfg.kabupaten` untuk memilih gabungan wilayah. Nama dicocokkan tepat setelah pembersihan dan alias; nama tidak dikenal hanya diberi saran, tidak dipilih otomatis. Peta berfokus pada wilayah pilihan, menampilkan nama setiap kabupaten/kota, dan menggambar wilayah tetangga dengan satu file sederhana berwarna abu-abu. Wilayah yang diminta tetap memakai batas detail penuh.
- **Tampilan resmi**: peta menggunakan template BMKG dan menampilkan legenda, logo, tanggal versi, mata angin, skala, sumber data, serta nama stasiun di bawah logo. Peta Bias menjadi pengecualian: tampilannya polos dengan *colour bar*, tanpa template dan laporan Word.
- **Warna kedalaman laut**: tampilkan arsiran batimetri/elevasi jika diperlukan. Peta Bias mengikuti pengaturan kedalaman seperti peta lainnya; tampilan Bias tetap polos dengan *colour bar*, tanpa template dan laporan Word.
- **Nilai verifikasi**: Proportion Correct, Heidke Skill Score, dan Peirce Skill Score. Verifikasi tersedia dengan 9 kelas kuantitatif atau 4 kelas kualitatif.
- **Laporan Word**: laporan memuat peta, narasi berbahasa Indonesia dari Google Gemini, serta tabel per provinsi yang menunjukkan kelas dominan di setiap kabupaten/kota. Program memeriksa agar narasi menyebut setiap kabupaten/kota dan kategorinya. Jika narasi AI tidak tersedia, program menggunakan narasi template. Laporan HTH memuat daftar pos hujan yang sudah tidak hujan (pos berstatus *Masih Ada Hujan* tidak dicantumkan), sedangkan laporan Probabilistik hanya memuat peta.
- **Export CSV**: simpan titik grid di dalam wilayah beserta nilainya, provinsi, dan kabupaten/kota.
- **Proses**: pada pengukuran manual di Colab baru (8 Desember 2026), enam peta dalam batch pertama perlu sekitar 166 detik dan batch kedua sekitar 143 detik. Setelah unduhan awal, satu peta raster perlu sekitar 13–15 detik dan peta probabilistik sekitar 74 detik. Waktu bergantung pada runtime.

### Yang baru

- **Interpolasi PCHIP**: semua peta raster menggunakan *PCHIP* (*Piecewise Cubic Hermite Interpolating Polynomial*), interpolasi kubik monoton yang halus dan tepat pada titik data tanpa melewati nilai grid di sekitarnya, sehingga curah hujan tidak menjadi negatif dan probabilitas tetap 0–100%; tidak ada pengaturan metode. Metode ini dipilih setelah diuji pada 20 file data nyata (prakiraan, SPI, probabilistik, normal), dengan kategori yang dibangun ulang paling akurat (sekitar 94,5%, dibandingkan 93,8% untuk bilinear dan 89,8% untuk IDW). Peta kategori dengan maksimal 10 nilai berbeda, seperti Verifikasi, menggunakan nilai grid terdekat.
- **Peta SPI**: Standardized Precipitation Index untuk 1 bulan, dari file prakiraan atau analisis. Peta menggunakan palet BMKG dengan 7 kelas dan dilengkapi narasi laporan.
- **Nama stasiun di template**: `cfg.nama_stasiun` mencetak nama kantor di bawah logo BMKG, dengan ukuran font yang menyesuaikan.
- **Pembuatan peta lebih cepat**: program menggambar setiap peta sekali, bukan empat kali. Grid dan *clip mask* disimpan di cache, dan program hanya menggambar bagian raster kedalaman laut yang terlihat.
- **Laporan Word ditingkatkan**: narasi dan tabel menggunakan definisi kelas yang sama. Tabel pos hujan HTH menggabungkan cell provinsi dan kabupaten yang berulang. Program memeriksa teks AI untuk memastikan setiap kabupaten dan kategori disebutkan sebelum teks digunakan.
- **Bisa dijalankan di luar Colab**: lihat [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan).
- **Command line**: jalankan `create_map` langsung dari terminal atau cell Colab setelah instalasi.
- **Pilihan wilayah**: `cfg.provinsi` dan `cfg.kabupaten` mencocokkan nama setelah pembersihan; keduanya dapat dipakai bersama sebagai gabungan wilayah.
- **Unduhan lebih kecil**: hanya wilayah yang diminta dan satu file tetangga abu-abu yang diunduh; kedalaman laut diunduh saat digunakan.
- **Font Liberation Sans**: teks pada peta memakai Liberation Sans (lisensi SIL Open Font License) yang sudah termasuk di package, sehingga font tidak perlu di-download. Ukuran hurufnya sama dengan Arial; nama kabupaten/kota sedikit lebih tipis dari sebelumnya. Laporan Word tetap memakai Times New Roman.
- **Bias dan kedalaman**: peta Bias mengikuti pengaturan kedalaman laut seperti peta lain.
- **Bug fix**: program kini menangani file HTH dengan pemisah `;` dan batas wilayah SPI. Judul HTH juga tidak lagi mengulang kata "Provinsi".

## Untuk pengguna lanjutan

Bagian ini bisa dilewati kalau hanya pakai Colab.

### Hasil `execute()`

Fungsi `execute()` mengembalikan sebuah dict. Peta jadi tersedia sebagai gambar PIL pada `map_data['image']`; gunakan `map_data['image'].save('peta.png')` untuk menyimpannya ke disk. (Dengan `png_only` pada peta Probabilistik, keenam panel ada di `map_data['result_b50']['image']` hingga `map_data['result_a150']['image']`.)

### Pengaturan tambahan

| Opsi | Default | Keterangan |
|---|---|---|
| `cfg.kolom`, `cfg.kolom_pembanding` | `None` (otomatis) | Memilih kolom nilai pada file utama atau file pembanding jika file memiliki beberapa kolom. Berlaku untuk Prakiraan, Analisis, Verifikasi, dan Bias. Probabilistik, Normal, dan HTH selalu membaca kolom yang tercantum pada tabel [File yang perlu di-upload](#file-yang-perlu-di-upload) |
| `cfg.ask_upload` | `True` | Jika diatur ke `False`, program menggunakan file yang ditentukan melalui `cfg.file_prakiraan`, `cfg.file_analisis`, dan `cfg.file_hth`, tanpa membuka jendela upload |
| `cfg.output_dir` | `None` | Folder yang sudah tersedia untuk menyimpan hasil Word dan CSV (gambar peta tetap dikembalikan oleh `execute()`); `None` berarti `/content` di Colab atau folder kerja di tempat lain |
| `cfg.skip_logging` | `False` | Jika diatur ke `True`, program tidak mencatat penggunaan ke `execution_log.csv` (lihat di bawah) |

### Nama fungsi `create_map`

`from Main import create_map` membuat satu peta dari pengaturan biasa: `create_map(jenis_peta, tipe_peta='Curah Hujan', skala_peta='Bulanan', provinsi='', kabupaten='', nama_stasiun=None, year=None, month=None, dasarian=None, year_ver=None, month_ver=None, dasarian_ver=None, hgt=True, png_only=False, create_word=False, export_csv=False, verif_mode='kuantitatif', file_prakiraan=None, file_analisis=None, file_hth=None, out_dir='hasil_peta')`. Nama pengaturannya sama dengan field `cfg`. File yang tidak diberikan diminta lewat upload; fungsi ini mengembalikan daftar file yang dibuat, dan di notebook menampilkan peta serta men-download file-nya. Fungsi untuk menjalankan satu entri hasil `resolve_inputs` (dipakai command line) sekarang bernama `Main.run.run_entry(entry, paths, provinsi, kabupaten, out_dir, taken=())`. Fungsi penggambar di `Main.map_creation` berganti nama menjadi `draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200)` dan `draw_scatter_map(df, value, jenis, colors, info)`. Nama lama `Main.map_creation.create_map(*args, **kwargs)` dan `create_scatter_map(*args, **kwargs)` masih berfungsi sementara dan mengeluarkan `DeprecationWarning`.

### Menjalankan dari command line

Install package:

```bash
pip install git+https://github.com/nashathur/Create-Map-IDW.git
```

Satu wilayah provinsi:

```bash
create_map pch_ensMean.2026.01_ver_2025.12.01.csv --provinsi "Papua Barat, Papua Barat Daya"
```

Satu kabupaten, atau gabungan provinsi dan kabupaten:

```bash
create_map pch_ensMean.2026.01_ver_2025.12.01.csv --kabupaten "Raja Ampat"
create_map pch_ensMean.2026.01_ver_2025.12.01.csv --provinsi "Papua Barat" --kabupaten "Raja Ampat"
```

Nama wilayah wajib diberikan saat membuat peta. `--list-regions` menampilkan nama yang tersedia. Nama dicocokkan persis setelah pembersihan (huruf besar/kecil dan tanda baca diabaikan; awalan `Kab` atau `Kabupaten` diabaikan, sedangkan `Kota` tetap dipakai). Alias pendek dari tabel alias juga dikenali, misalnya `Pangkep`. Nama yang tidak dikenal menghentikan proses dengan baris `ERROR` yang memberi saran nama; program tidak memilih saran secara otomatis.

Nama file yang dikenali akan dideteksi otomatis. File prakiraan dan analisis CH untuk tahun, bulan, dan dasarian yang sama juga menyediakan peta VER dan BIAS. `--list` menampilkan peta yang terdeteksi; `--maps` memilih kode peta, dan `--all-versions` menyertakan versi cadangan.

Untuk file dengan nama bebas, tentukan perannya dengan `--forecast FILE` (prakiraan) atau `--analysis FILE` (analisis), atau dengan `--jenis`. File HTH diberikan sebagai file biasa (tanpa `--forecast` atau `--analysis`) dengan `--jenis HTH`; file probabilistik `--jenis Probabilistik`, dan Sifat Hujan atau SPI memerlukan `--tipe`. Isi juga `--year` dan `--month` (ditambah `--dasarian` untuk peta dasarian); file prakiraan, probabilistik, dan HTH juga memerlukan `--version YYYY-MM-DD`. Peta Normal dapat dibuat tanpa file dengan `--jenis Normal` serta `--year` dan `--month`.

Opsi lain: `--station`, `--out`, `--png-only`, `--no-depth`, `--word`, `--csv`, dan `--verif-mode`. `--word` bersama Bias tidak membuat laporan Word untuk Bias dan menampilkan baris `WARN`; jika hanya Bias yang dipilih, atau jika dipakai bersama `--png-only`, perintah berhenti dengan error.

Saat membuat peta, stdout hanya berisi path file yang dibuat. `--list` dan `--list-regions` menampilkan daftar ke stdout. Kode keluar `0` berarti semua berhasil, `1` berarti ada peta yang gagal dibuat atau terjadi error internal (baris error-nya menyebut file log), dan `2` berarti argumen tidak valid atau file masukan tidak ditemukan. Error ditulis dalam satu baris `ERROR create_map <CODE>: ... | fix: ...`. Atur `CREATE_MAP_IDW_NO_LOG=1` untuk menonaktifkan execution log.

Di Colab, setelah cell instalasi, jalankan perintah dalam cell seperti berikut. Upload file terlebih dahulu ke `/content` melalui panel **Files**:

```bash
!create_map pch_ensMean.2026.01_ver_2025.12.01.csv --provinsi "Papua Barat, Papua Barat Daya"
```

### Menjalankan di komputer sendiri

```bash
pip install git+https://github.com/nashathur/Create-Map-IDW.git
```

Di luar Colab, `execute()` membuka jendela untuk memilih file. Untuk menjalankannya melalui script, atur `cfg` agar menunjuk ke file yang akan digunakan:

```python
from Main import cfg, execute

cfg.ask_upload = False
cfg.file_prakiraan = 'pch_ensMean.2026.01_ver_2025.12.01.csv'
cfg.output_dir = '.'               # folder harus sudah ada
cfg.jenis_peta, cfg.tipe_peta, cfg.skala_peta = 'Prakiraan', ['Curah Hujan'], 'Bulanan'
cfg.wilayah = None
cfg.provinsi = 'Papua Barat, Papua Barat Daya'
cfg.kabupaten = None
cfg.year, cfg.month, cfg.dasarian = 2026, 1, 1
cfg.year_ver, cfg.month_ver, cfg.dasarian_ver = 2025, 12, 1
cfg.hgt = True

map_data = execute('Prakiraan', 'Curah Hujan', 'Bulanan', 1)
map_data['image'].save('prakiraan_ch.png')
```

Data batas wilayah yang diminta dan file tetangga abu-abu disimpan di `~/.create_map_idw/static_data` (kecuali cache diarahkan ulang; jika folder itu tidak dapat ditulis, package memakai folder sementara). Papua Barat dan Papua Barat Daya beserta file abu-abunya sekitar 22,4 MB; Raja Ampat beserta file abu-abunya sekitar 13,7 MB. Raster kedalaman laut `hgt_v2.tif` berukuran 4,5 MB dan diunduh hanya jika kedalaman diaktifkan. Template, tabel normal, template Word, dan font sudah termasuk dalam package. Atur `CREATE_MAP_IDW_CACHE_DIR` untuk memilih folder cache lain. Atur `GEMINI_API_KEY` jika ingin menggunakan API key Gemini sendiri untuk membuat narasi.

### Development

```bash
pip install -e .[dev]
python -m pytest tests
```

Test mencakup interpolasi PCHIP yang dibandingkan dengan PCHIP SciPy (`RegularGridInterpolator` dengan `method="pchip"`), pemeriksaan nilai dalam rentang nilai grid di sekitarnya dan nilai terdekat untuk peta kategori, cache, penanganan versi library lama, nama file, label stasiun, serta narasi dan tabel Word dengan Gemini mock. Secara default, setiap proses yang berhasil menambahkan satu baris ke `execution_log.csv` di repository GitHub ini.

Dependencies: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
