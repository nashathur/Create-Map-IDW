# Create-Map-IDW

**Buat peta iklim BMKG siap terbit melalui Google Colab, tanpa perlu mahir pemrograman.** Unggah berkas prakiraan atau analisis, lalu pilih jenis peta. Peta akan dibuat menggunakan templat resmi BMKG. Anda juga dapat membuat laporan Word yang berisi narasi AI dan tabel per kabupaten/kota.

Dibuat untuk Stasiun Klimatologi [BMKG](https://www.bmkg.go.id/) Papua Barat dan Papua Barat Daya. Anda dapat membuat peta dari berkas untuk provinsi atau kabupaten/kota mana pun di Indonesia. Namun, data normal bawaan periode 1991–2020 hanya mencakup Papua Barat dan Papua Barat Daya.

![Peta prakiraan curah hujan, Januari 2026](docs/images/prakiraan_ch.jpg)

**Daftar isi:** [Contoh hasil](#contoh-hasil) · [Cara pakai](#cara-pakai-langkah-demi-langkah) · [Aturan menulis pengaturan](#aturan-menulis-pengaturan) · [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta) · [Penjelasan pengaturan](#penjelasan-setiap-pengaturan) · [Berkas yang perlu diunggah](#berkas-yang-perlu-diunggah) · [Jika terjadi masalah](#jika-terjadi-masalah) · [Fitur](#fitur) · [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan)

## Contoh hasil

Semua gambar berikut dibuat oleh paket ini menggunakan berkas BMKG asli, tanpa penyuntingan manual.

| | |
|---|---|
| ![Analisis Curah Hujan](docs/images/analisis_ch.jpg) **Analisis Curah Hujan**: curah hujan bulanan hasil pengamatan, dibagi menjadi 9 kelas dari *Rendah* hingga *Sangat Tinggi* | ![Analisis Sifat Hujan](docs/images/analisis_sh.jpg) **Analisis Sifat Hujan**: curah hujan sebagai persentase terhadap normal, dengan kategori *Bawah Normal* / *Normal* / *Atas Normal* |
| ![Verifikasi](docs/images/verifikasi.jpg) **Verifikasi**: membandingkan prakiraan dengan hasil pengamatan. Nilai akurasi (PC), HSS, dan PSS tercetak pada peta | ![SPI](docs/images/spi.jpg) **SPI**: Standardized Precipitation Index untuk 1 bulan, dengan palet resmi BMKG yang terdiri atas 7 kelas |
| ![Normal](docs/images/normal.jpg) **Normal**: normal iklim 1991–2020 untuk bulan yang dipilih, tanpa perlu mengunggah berkas | ![HTH](docs/images/hth.jpg) **HTH**: Hari Tanpa Hujan berturut-turut untuk setiap pos hujan |

![Probabilistik](docs/images/probabilistik.jpg)
**Probabilistik**: enam panel peluang (< 50, < 100, < 150, > 50, > 100, > 150 mm) dalam satu lembar.

## Cara pakai (langkah demi langkah)

Siapkan akun Google dan berkas data. Anda tidak perlu memasang apa pun di komputer.

### Langkah 1: Buka Google Colab

Buka [colab.research.google.com](https://colab.research.google.com) dan masuk dengan akun Google. Setelah itu, klik **New notebook** (Buat notebook baru).

Notebook terdiri atas kotak-kotak yang disebut **sel**. Untuk menjalankan sel, klik tombol ▶ di sebelah kiri sel. Anda juga dapat mengeklik bagian dalam sel, lalu menekan **Ctrl + Enter**. Untuk menambah sel, klik **+ Code** (Tambah kode) di bagian atas.

### Langkah 2: Pasang paket (sel pertama)

Salin baris berikut ke sel pertama, lalu jalankan sel tersebut. Prosesnya memerlukan sekitar satu menit. Ulangi langkah ini setiap kali membuka Colab.

```python
!pip install git+https://github.com/nashathur/Create-Map-IDW.git -q
```

### Langkah 3: Isi pengaturan dan jalankan (sel kedua)

Tambahkan sel baru, lalu salin kode berikut ke dalamnya. Ubah nilai pengaturan di bagian atas sesuai peta yang ingin dibuat, kemudian jalankan sel. Jika belum yakin cara mengubahnya, baca [Aturan menulis pengaturan](#aturan-menulis-pengaturan) atau salin contoh dari [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta).

Contoh berikut membuat **peta Prakiraan Curah Hujan untuk Januari 2026** di Papua Barat dan Papua Barat Daya:

```python
from IPython.display import clear_output
from Main import cfg, execute

# ===== 1. PETA YANG DIBUAT =====
cfg.jenis_peta = 'Prakiraan'        # Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, atau HTH
cfg.tipe_peta  = ['Curah Hujan']    # 'Curah Hujan', 'Sifat Hujan', atau 'SPI'
cfg.skala_peta = 'Bulanan'          # 'Bulanan' atau 'Dasarian'

# ===== 2. WILAYAH DAN NAMA STASIUN =====
cfg.wilayah      = 'Papua Barat, Papua Barat Daya'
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

### Langkah 4: Unggah berkas data

Setelah sel selesai dijalankan, tombol **Choose Files** (Pilih berkas) akan muncul di bawahnya. Klik tombol tersebut, lalu pilih berkas data. Berkas yang diminta bergantung pada jenis peta. Lihat tabel [Berkas yang perlu diunggah](#berkas-yang-perlu-diunggah) untuk mengetahui berkas yang perlu disiapkan.

- Peta **Verifikasi** dan **Bias** meminta dua berkas secara berurutan: berkas **prakiraan** terlebih dahulu, lalu berkas **analisis**.
- Peta **Normal** tidak memerlukan berkas.

### Langkah 5: Ambil hasilnya

- **Peta** akan tampil di bawah sel. Untuk menyimpannya, klik kanan gambar, lalu pilih **Save image as** (Simpan gambar sebagai).
- **Laporan Word** (jika `cfg.create_word = True`) tersimpan di panel berkas Colab. Klik ikon folder 📁 di sisi kiri, klik kanan berkas `.docx`, lalu pilih **Download** (Unduh).

Pembuatan peta pertama memerlukan beberapa menit karena paket mengunduh peta dasar, templat, dan font (sekitar 330 MB). Peta berikutnya dalam sesi Colab yang sama selesai dalam beberapa detik.

Untuk membuat peta lain, ubah pengaturan di sel kedua, lalu jalankan kembali. Anda tidak perlu menjalankan ulang sel pertama.

## Aturan menulis pengaturan

Kode pengaturan di atas menggunakan Python. Anda hanya perlu mengubah nilai di sebelah kanan tanda `=`. Ikuti aturan berikut:

| Jenis nilai | Cara menulis | Contoh |
|---|---|---|
| Teks | diapit tanda kutip `'...'` | `cfg.skala_peta = 'Bulanan'` |
| Angka | tanpa tanda kutip | `cfg.month = 1` |
| Ya / tidak | `True` atau `False`, huruf depan kapital, tanpa kutip | `cfg.hgt = True` |
| Daftar | diapit kurung siku `[...]`, isi dipisah koma | `cfg.tipe_peta = ['Curah Hujan', 'Sifat Hujan']` |

- Teks setelah tanda `#` hanya berfungsi sebagai catatan dan tidak dijalankan.
- Tulis pilihan teks dengan ejaan dan huruf kapital yang tepat. Contohnya, gunakan `'Curah Hujan'`, bukan `'curah hujan'`. Nama wilayah boleh memiliki sedikit kesalahan ejaan.
- Jangan menghapus tanda kutip, kurung siku, atau spasi di awal baris `clear_output()` dan `map_data = ...`.
- Jika mengisi lebih dari satu tipe, misalnya `['Curah Hujan', 'Sifat Hujan']`, program akan membuat satu peta untuk setiap tipe secara berurutan.

## Pengaturan siap pakai untuk setiap jenis peta

Pada sel kedua, ganti bagian **1. PETA YANG DIBUAT** dengan baris yang sesuai pada tabel berikut. Isi bagian lainnya (wilayah, periode, tanggal versi, dan opsi) seperti biasa.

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
| `cfg.wilayah` | Satu atau beberapa provinsi, **atau** satu atau beberapa kabupaten/kota. Pisahkan nama dengan koma. Jangan mencampur provinsi dengan kabupaten/kota | `'Papua Barat, Papua Barat Daya'`<br>`'Kota Sorong, Sorong'` |
| `cfg.nama_stasiun` | Nama kantor yang dicetak dengan huruf kapital di bawah logo BMKG | `'Stasiun Klimatologi Papua Barat'` |
| `cfg.year`, `cfg.month`, `cfg.dasarian` | Tahun, bulan (1–12), dan Dasarian (1–3) untuk peta. Informasi ini muncul pada judul | `2026`, `1`, `1` |
| `cfg.year_ver`, `cfg.month_ver`, `cfg.dasarian_ver` | Tanggal versi atau tanggal terbit peta. Tanggal ini ditampilkan sebagai "Versi" atau "Update" pada HTH | `2025`, `12`, `1` |
| `cfg.hgt` | `True`: laut diberi warna sesuai kedalamannya. `False`: laut ditampilkan polos | `True` |
| `cfg.create_word` | `True`: buat laporan Word juga | `True` |
| `cfg.export_csv` | `True`: simpan data titik grid di dalam wilayah ke berkas CSV | `False` |
| `cfg.verif_mode` | Khusus Verifikasi: `'kuantitatif'` (9 kelas curah hujan) atau `'kualitatif'` (4 kelas) | `'kuantitatif'` |
| `cfg.png_only` | `True`: buat peta mentah tanpa templat, latar laut, dan laporan Word. Biasanya, biarkan pengaturan ini tetap `False` | `False` |

## Berkas yang perlu diunggah

Berkas dapat berformat CSV atau Excel (`.csv`, `.xls`, `.xlsx`). Nama kolom koordinat dapat berupa `LON`/`BUJUR`/`LONGITUDE` dan `LAT`/`LINTANG`/`LATITUDE`. Program menginterpolasi data yang tersusun pada titik-titik berjarak teratur (grid), misalnya data BMKG 0,05° dengan kolom `NOGRID, LON, LAT, ...`, ke grid yang lebih rapat, lalu membatasi peta sesuai wilayah. Peta HTH menampilkan setiap pos hujan sebagai titik.

| Peta | Berkas yang diunggah | Kolom nilai yang harus tersedia |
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
| `ModuleNotFoundError: No module named 'Main'` | Paket belum terpasang atau Colab baru dibuka kembali | Jalankan kembali sel pertama (Langkah 2) |
| `SyntaxError` atau `NameError` | Pengaturan salah ditulis, misalnya tanda kutip terhapus atau `true` ditulis dengan huruf kecil | Periksa baris yang disebutkan dalam pesan. Lihat [Aturan menulis pengaturan](#aturan-menulis-pengaturan) |
| `Kolom 'VAL' atau 'CH' tidak ditemukan ...` (atau kolom lain) | Berkas tidak memiliki kolom yang diperlukan untuk peta, atau berkas yang diunggah tidak sesuai | Pesan akan menampilkan kolom yang tersedia. Bandingkan dengan tabel [Berkas yang perlu diunggah](#berkas-yang-perlu-diunggah) |
| `None of the specified wilayah ... found` | Nama wilayah tidak dikenali | Periksa ejaan nama wilayah dan pisahkan setiap nama dengan koma. Jangan mencampur provinsi dengan kabupaten/kota |
| `Nilai bulan tidak valid` / `Nilai dasarian tidak valid` | Bulan di luar 1–12 atau Dasarian di luar 1–3 | Perbaiki nilai `cfg.month` atau `cfg.dasarian` |
| `Format file tidak didukung` | Berkas bukan CSV atau Excel | Simpan ulang berkas dalam format `.csv` atau `.xlsx` |
| Pembuatan peta pertama berlangsung lama | Paket sedang mengunduh peta dasar dan templat (sekitar 330 MB) | Tunggu sampai proses selesai. Pembuatan peta berikutnya akan lebih cepat |
| Narasi laporan Word terasa kaku | Layanan AI Gemini mungkin sedang tidak tersedia sehingga program menggunakan narasi templat | Jalankan kembali nanti jika ingin mencoba membuat narasi AI |

## Fitur

- **Jenis peta**: Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, HTH, dan SPI. Prakiraan, Analisis, Verifikasi, dan Probabilistik tersedia dalam skala *Bulanan* atau *Dasarian*. Normal dan SPI hanya tersedia bulanan.
- **Pilihan wilayah**: pilih satu atau beberapa provinsi, atau satu atau beberapa kabupaten/kota. Program dapat mencocokkan nama yang sedikit berbeda ejaannya. Peta akan berfokus pada wilayah pilihan, menampilkan nama setiap kabupaten/kota, dan memberi warna abu-abu pada wilayah sekitarnya.
- **Tampilan resmi**: peta menggunakan templat BMKG dan menampilkan legenda, logo, tanggal versi, mata angin, skala, sumber data, serta nama stasiun di bawah logo. Peta Bias menjadi pengecualian: tampilannya polos dengan *colour bar*, tanpa templat dan laporan Word.
- **Warna kedalaman laut**: tampilkan arsiran batimetri/elevasi jika diperlukan. Fitur ini selalu aktif untuk peta Bias.
- **Nilai verifikasi**: Proportion Correct, Heidke Skill Score, dan Peirce Skill Score. Verifikasi tersedia dengan 9 kelas kuantitatif atau 4 kelas kualitatif.
- **Laporan Word**: laporan memuat peta, narasi berbahasa Indonesia dari Google Gemini, serta tabel per provinsi yang menunjukkan kelas dominan di setiap kabupaten/kota. Program memeriksa agar narasi menyebut setiap kabupaten/kota dan kategorinya. Jika narasi AI tidak tersedia, program menggunakan narasi templat. Laporan HTH memuat daftar semua pos hujan, sedangkan laporan Probabilistik hanya memuat peta.
- **Ekspor CSV**: simpan titik grid di dalam wilayah beserta nilainya, provinsi, dan kabupaten/kota.
- **Proses cepat**: setelah peta pertama selesai, pembuatan satu peta biasanya hanya memerlukan beberapa detik.

### Yang baru

- **Peta SPI**: Standardized Precipitation Index untuk 1 bulan, dari berkas prakiraan atau analisis. Peta menggunakan palet BMKG dengan 7 kelas dan dilengkapi narasi laporan.
- **Nama stasiun di templat**: `cfg.nama_stasiun` mencetak nama kantor Anda di bawah logo BMKG, dengan ukuran huruf yang menyesuaikan.
- **Pembuatan peta lebih cepat**: program menggambar setiap peta sekali, bukan empat kali. Grid dan *clip mask* disimpan di cache, dan program hanya menggambar bagian raster kedalaman laut yang terlihat. Pengujian memastikan hasil interpolasi sama persis dengan metode sebelumnya.
- **Laporan Word ditingkatkan**: narasi dan tabel menggunakan definisi kelas yang sama. Tabel pos hujan HTH menggabungkan sel provinsi dan kabupaten yang berulang. Program memeriksa teks AI untuk memastikan setiap kabupaten dan kategori disebutkan sebelum teks digunakan.
- **Bisa dijalankan di luar Colab**: lihat [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan).
- **Perbaikan**: program kini menangani berkas HTH dengan pemisah `;` dan batas wilayah SPI. Judul HTH juga tidak lagi mengulang kata "Provinsi".

## Untuk pengguna lanjutan

Bagian ini tidak perlu diikuti jika Anda hanya menggunakan Colab.

### Hasil `execute()`

Fungsi `execute()` mengembalikan sebuah dict. Peta jadi tersedia sebagai gambar PIL pada `map_data['image']`; gunakan `map_data['image'].save('peta.png')` untuk menyimpannya ke disk. (Dengan `png_only` pada peta Probabilistik, keenam panel ada di `map_data['result_b50']['image']` hingga `map_data['result_a150']['image']`.)

### Pengaturan tambahan

| Opsi | Bawaan | Keterangan |
|---|---|---|
| `cfg.kolom`, `cfg.kolom_pembanding` | `None` (otomatis) | Memilih kolom nilai pada berkas utama atau berkas pembanding jika berkas memiliki beberapa kolom. Berlaku untuk Prakiraan, Analisis, Verifikasi, dan Bias. Probabilistik, Normal, dan HTH selalu membaca kolom yang tercantum pada tabel [Berkas yang perlu diunggah](#berkas-yang-perlu-diunggah) |
| `cfg.ask_upload` | `True` | Jika diatur ke `False`, program menggunakan berkas yang ditentukan melalui `cfg.file_prakiraan`, `cfg.file_analisis`, dan `cfg.file_hth`, tanpa membuka jendela unggah |
| `cfg.output_dir` | `None` | Folder yang sudah tersedia untuk menyimpan hasil Word dan CSV (`/content` di Colab, atau folder kerja di tempat lain) |
| `cfg.skip_logging` | `False` | Jika diatur ke `True`, program tidak mencatat penggunaan ke `execution_log.csv` (lihat di bawah) |

### Menjalankan di komputer sendiri

```bash
pip install git+https://github.com/nashathur/Create-Map-IDW.git
```

Di luar Colab, `execute()` membuka jendela untuk memilih berkas. Untuk menjalankannya melalui skrip, atur `cfg` agar menunjuk ke berkas yang akan digunakan:

```python
from Main import cfg, execute

cfg.ask_upload = False
cfg.file_prakiraan = 'pch_ensMean.2026.01_ver_2025.12.01.csv'
cfg.output_dir = '.'               # folder harus sudah ada
cfg.jenis_peta, cfg.tipe_peta, cfg.skala_peta = 'Prakiraan', ['Curah Hujan'], 'Bulanan'
cfg.wilayah = 'Papua Barat, Papua Barat Daya'
cfg.year, cfg.month, cfg.dasarian = 2026, 1, 1
cfg.year_ver, cfg.month_ver, cfg.dasarian_ver = 2025, 12, 1
cfg.hgt = True

map_data = execute('Prakiraan', 'Curah Hujan', 'Bulanan', 1)
map_data['image'].save('prakiraan_ch.png')
```

Peta dasar, templat, dan font (sekitar 330 MB, termasuk raster kedalaman laut) diunduh satu kali ke `~/.create_map_idw/static_data`. Atur `CREATE_MAP_IDW_CACHE_DIR` jika ingin menyimpannya di lokasi lain. Atur `GEMINI_API_KEY` jika ingin menggunakan kunci Gemini sendiri untuk membuat narasi.

### Pengembangan

```bash
pip install -e .[dev]
python -m pytest tests
```

Pengujian mencakup interpolasi (hasilnya sama persis dengan `RegularGridInterpolator` dari SciPy), cache, penanganan versi pustaka lama, nama berkas, label stasiun, serta narasi dan tabel Word dengan Gemini simulasi. Secara bawaan, setiap proses yang berhasil menambahkan satu baris ke `execution_log.csv` di repositori GitHub ini.

Dependensi: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, numba, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
