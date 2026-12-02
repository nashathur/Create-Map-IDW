# Create-Map-IDW

**Peta iklim BMKG siap terbit dari Google Colab, tanpa perlu mahir pemrograman.** Unggah file prakiraan atau analisis, pilih jenis peta, dan peta jadi langsung tersedia di atas template resmi BMKG. Jika diinginkan, juga dibuatkan laporan Word berisi narasi yang ditulis AI dan tabel per kabupaten.

Dibuat untuk Stasiun Klimatologi [BMKG](https://www.bmkg.go.id/) Papua Barat dan Papua Barat Daya. Peta dari file yang diunggah dapat dibuat untuk provinsi atau kabupaten mana pun di Indonesia; data normal 1991–2020 bawaan hanya mencakup Papua Barat dan Papua Barat Daya.

![Peta prakiraan curah hujan, Januari 2026](docs/images/prakiraan_ch.jpg)

**Daftar isi:** [Contoh hasil](#contoh-hasil) · [Cara pakai](#cara-pakai-langkah-demi-langkah) · [Aturan menulis pengaturan](#aturan-menulis-pengaturan) · [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta) · [Penjelasan pengaturan](#penjelasan-setiap-pengaturan) · [File input](#file-input) · [Jika terjadi masalah](#jika-terjadi-masalah) · [Fitur](#fitur) · [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan)

## Contoh hasil

Semua gambar di bawah dibuat oleh paket ini dari file input BMKG asli, tanpa penyuntingan manual.

| | |
|---|---|
| ![Analisis Curah Hujan](docs/images/analisis_ch.jpg) **Analisis Curah Hujan**: curah hujan bulanan hasil pengamatan, 9 kelas dari *Rendah* hingga *Sangat Tinggi* | ![Analisis Sifat Hujan](docs/images/analisis_sh.jpg) **Analisis Sifat Hujan**: curah hujan dalam % terhadap normal, *Bawah Normal* / *Normal* / *Atas Normal* |
| ![Verifikasi](docs/images/verifikasi.jpg) **Verifikasi**: prakiraan dibandingkan pengamatan, dengan akurasi (PC), HSS, dan PSS tercetak di peta | ![SPI](docs/images/spi.jpg) **SPI**: Standardized Precipitation Index 1-bulanan dengan palet resmi 7 kelas BMKG |
| ![Normal](docs/images/normal.jpg) **Normal**: normal iklim 1991–2020 untuk bulan yang dipilih, tanpa perlu unggah file | ![HTH](docs/images/hth.jpg) **HTH**: Hari Tanpa Hujan berturut-turut per pos hujan |

![Probabilistik](docs/images/probabilistik.jpg)
**Probabilistik**: enam panel peluang (< 50, < 100, < 150, > 50, > 100, > 150 mm) dalam satu lembar.

## Cara pakai (langkah demi langkah)

Yang dibutuhkan hanya akun Google dan file data Anda. Tidak ada yang perlu dipasang di komputer.

### Langkah 1: Buka Google Colab

Buka [colab.research.google.com](https://colab.research.google.com), masuk dengan akun Google, lalu klik **New notebook** (Notebook baru).

Notebook terdiri dari kotak-kotak yang disebut **sel**. Untuk menjalankan sebuah sel, klik tombol ▶ di sebelah kirinya, atau klik di dalam sel lalu tekan **Ctrl + Enter**. Untuk menambah sel baru, klik **+ Code** (+ Kode) di bagian atas.

### Langkah 2: Pasang paket (sel pertama)

Salin baris di bawah ke sel pertama, lalu jalankan. Proses ini memakan waktu sekitar satu menit dan cukup dilakukan **sekali setiap kali Colab dibuka**.

```python
!pip install git+https://github.com/nashathur/Create-Map-IDW.git -q
```

### Langkah 3: Isi pengaturan dan jalankan (sel kedua)

Tambahkan sel baru, salin kode di bawah, ubah nilai-nilai di bagian atas sesuai peta yang ingin dibuat, lalu jalankan. Baca [Aturan menulis pengaturan](#aturan-menulis-pengaturan) jika ragu, atau salin dari [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta).

Contoh ini membuat **peta Prakiraan Curah Hujan bulan Januari 2026** untuk Papua Barat dan Papua Barat Daya:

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

### Langkah 4: Unggah file data

Setelah sel dijalankan, muncul tombol **Choose Files** (Pilih File) di bawah sel. Klik, lalu pilih file data Anda. File mana yang diminta bergantung pada jenis peta; lihat tabel [File input](#file-input).

- Peta **Verifikasi** dan **Bias** meminta dua file berurutan: pertama file **prakiraan**, lalu file **analisis**.
- Peta **Normal** tidak meminta file.

### Langkah 5: Ambil hasilnya

- **Peta** tampil di bawah sel. Klik kanan pada gambar, lalu pilih **Save image as** (Simpan gambar sebagai).
- **Laporan Word** (jika `cfg.create_word = True`) tersimpan di panel file Colab: klik ikon folder 📁 di sisi kiri, klik kanan file `.docx`, lalu pilih **Download**.

Jalan pertama memakan waktu beberapa menit karena paket mengunduh peta dasar, template, dan font (sekitar 330 MB). Peta berikutnya dalam sesi yang sama selesai dalam beberapa detik.

Untuk membuat peta lain, cukup ubah pengaturan di sel kedua lalu jalankan lagi; sel pertama tidak perlu dijalankan ulang.

## Aturan menulis pengaturan

Kode pengaturan di atas adalah Python, tetapi Anda hanya perlu mengubah nilai di sebelah kanan tanda `=`. Ikuti aturan berikut:

| Jenis nilai | Cara menulis | Contoh |
|---|---|---|
| Teks | diapit tanda kutip `'...'` | `cfg.skala_peta = 'Bulanan'` |
| Angka | tanpa tanda kutip | `cfg.month = 1` |
| Ya / tidak | `True` atau `False`, huruf depan kapital, tanpa kutip | `cfg.hgt = True` |
| Daftar | diapit kurung siku `[...]`, isi dipisah koma | `cfg.tipe_peta = ['Curah Hujan', 'Sifat Hujan']` |

- Tulisan setelah tanda `#` hanyalah catatan dan tidak dijalankan.
- Ejaan pilihan teks harus persis sama, termasuk huruf kapital: `'Curah Hujan'`, bukan `'curah hujan'`. Pengecualian: nama wilayah boleh sedikit salah ketik.
- Jangan menghapus tanda kutip, kurung siku, atau spasi di awal baris `clear_output()` dan `map_data = ...`.
- Mengisi lebih dari satu tipe, misalnya `['Curah Hujan', 'Sifat Hujan']`, membuat satu peta untuk setiap tipe, berurutan.

## Pengaturan siap pakai untuk setiap jenis peta

Ganti bagian **1. PETA YANG DIBUAT** pada sel kedua dengan baris yang sesuai di bawah. Bagian lain (wilayah, periode, tanggal versi, opsi) tetap diisi seperti biasa.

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

Untuk peta **Dasarian**, isi juga `cfg.dasarian` (1, 2, atau 3). Untuk **HTH**, tanggal "Update" di peta diambil dari `cfg.dasarian_ver`, `cfg.month_ver`, dan `cfg.year_ver`.

## Penjelasan setiap pengaturan

| Pengaturan | Artinya | Contoh |
|---|---|---|
| `cfg.jenis_peta` | Jenis peta | `'Prakiraan'` |
| `cfg.tipe_peta` | Besaran yang dipetakan, dalam kurung siku | `['Curah Hujan']` |
| `cfg.skala_peta` | Bulanan atau per sepuluh hari (Dasarian). Normal dan SPI selalu bulanan | `'Bulanan'` |
| `cfg.wilayah` | Satu atau beberapa provinsi, **atau** satu atau beberapa kabupaten/kota, dipisah koma. Jangan mencampur provinsi dan kabupaten | `'Papua Barat, Papua Barat Daya'`<br>`'Kota Sorong, Sorong'` |
| `cfg.nama_stasiun` | Nama kantor yang dicetak di bawah logo BMKG (otomatis huruf kapital) | `'Stasiun Klimatologi Papua Barat'` |
| `cfg.year`, `cfg.month`, `cfg.dasarian` | Tahun, bulan (1–12), dan dasarian (1–3) yang dipetakan; muncul di judul | `2026`, `1`, `1` |
| `cfg.year_ver`, `cfg.month_ver`, `cfg.dasarian_ver` | Tanggal versi atau terbit peta; muncul sebagai "Versi" (atau "Update" pada HTH) | `2025`, `12`, `1` |
| `cfg.hgt` | `True`: laut diwarnai sesuai kedalaman. `False`: laut polos | `True` |
| `cfg.create_word` | `True`: buat juga laporan Word | `True` |
| `cfg.export_csv` | `True`: simpan juga data titik grid wilayah dalam file CSV | `False` |
| `cfg.verif_mode` | Khusus Verifikasi: `'kuantitatif'` (9 kelas curah hujan) atau `'kualitatif'` (4 kelas) | `'kuantitatif'` |
| `cfg.png_only` | `True`: hanya peta mentah tanpa template, latar laut, dan laporan Word. Biasanya dibiarkan `False` | `False` |

## File input

File boleh berformat CSV atau Excel (`.csv`, `.xls`, `.xlsx`). Kolom koordinat boleh bernama `LON`/`BUJUR`/`LONGITUDE` dan `LAT`/`LINTANG`/`LATITUDE`. File grid (seperti file BMKG 0,05° dengan kolom `NOGRID, LON, LAT, ...`) diinterpolasi ke grid halus lalu dipotong sesuai wilayah; peta HTH menampilkan setiap pos hujan sebagai titik.

| Peta | File yang diunggah | Kolom nilai yang harus ada |
|---|---|---|
| Prakiraan Curah Hujan | prakiraan | `VAL` (bulanan) atau `CH` (dasarian) |
| Prakiraan Sifat Hujan | prakiraan | `VAL` (bulanan) atau `SH` (dasarian), dalam % terhadap normal |
| Analisis Curah Hujan | analisis | `CH` |
| Analisis Sifat Hujan | analisis | `SH%` |
| SPI (Prakiraan atau Analisis) | prakiraan atau analisis | `SPI` / `VALSPI` / `VAL_SPI` / `NILAI_SPI` |
| Probabilistik | prakiraan | `b50, b100, b150, a50, a100, a150` (%) |
| Verifikasi, Bias | prakiraan **dan** analisis, pada titik grid yang sama | prakiraan `CH` atau `VAL`; analisis `CH` (khusus curah hujan) |
| Normal | tidak ada (data normal 1991–2020 bawaan, Papua Barat dan Papua Barat Daya) | |
| HTH | daftar pos hujan | `INDEKS_HTH`, kode 0–6 (pemisah `;` atau `,`) |

## Jika terjadi masalah

| Pesan atau gejala | Penyebab | Yang perlu dilakukan |
|---|---|---|
| `ModuleNotFoundError: No module named 'Main'` | Paket belum terpasang, atau Colab baru dibuka ulang | Jalankan lagi sel pertama (Langkah 2) |
| `SyntaxError` atau `NameError` | Salah tulis pengaturan, misalnya tanda kutip hilang atau `true` ditulis huruf kecil | Periksa baris yang ditunjuk pesan dengan [Aturan menulis pengaturan](#aturan-menulis-pengaturan) |
| `Kolom 'VAL' atau 'CH' tidak ditemukan ...` (atau kolom lain) | File tidak memiliki kolom yang dibutuhkan peta tersebut, atau file yang diunggah salah | Pesan menampilkan kolom yang tersedia; bandingkan dengan tabel [File input](#file-input) |
| `None of the specified wilayah ... found` | Nama wilayah tidak dikenali | Periksa ejaan, pisahkan nama dengan koma, dan jangan mencampur provinsi dengan kabupaten |
| `Nilai bulan tidak valid` / `Nilai dasarian tidak valid` | Bulan di luar 1–12 atau dasarian di luar 1–3 | Perbaiki `cfg.month` atau `cfg.dasarian` |
| `Format file tidak didukung` | File bukan CSV atau Excel | Simpan ulang file sebagai `.csv` atau `.xlsx` |
| Jalan pertama lama | Paket sedang mengunduh peta dasar dan template (sekitar 330 MB) | Tunggu; jalan berikutnya jauh lebih cepat |
| Narasi laporan Word terasa kaku | Layanan AI Gemini sedang tidak tersedia, sehingga dipakai narasi template | Jalankan ulang nanti jika ingin narasi AI |

## Fitur

- **Jenis peta**: Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, HTH, dan SPI. Prakiraan, Analisis, Verifikasi, dan Probabilistik tersedia dalam skala *Bulanan* atau *Dasarian*; Normal dan SPI hanya bulanan.
- **Wilayah bebas**: satu atau beberapa provinsi, atau satu atau beberapa kabupaten; salah ketik dicocokkan secara otomatis. Peta diperbesar ke wilayah tersebut, setiap kabupaten diberi label, dan wilayah sekitarnya diberi warna abu-abu.
- **Tampilan resmi**: template BMKG, legenda, logo, tanggal versi, mata angin, skala, sumber data, dan nama stasiun Anda di bawah logo. Pengecualian: peta Bias berupa peta polos dengan *colour bar*, tanpa template dan tanpa laporan Word.
- **Latar kedalaman laut**: arsiran batimetri/elevasi opsional (selalu aktif untuk Bias).
- **Skor verifikasi**: Proportion Correct, Heidke Skill Score, dan Peirce Skill Score, pada 9 kelas kuantitatif atau 4 kelas kualitatif.
- **Laporan Word**: peta, narasi berbahasa Indonesia yang ditulis Google Gemini (diperiksa agar menyebut setiap kabupaten dan kategori, dengan narasi template sebagai cadangan), serta tabel per provinsi berisi kelas dominan di setiap kabupaten; laporan HTH berisi daftar semua pos hujan. Laporan Probabilistik hanya berisi peta.
- **Ekspor CSV**: titik grid di dalam wilayah beserta nilai, provinsi, dan kabupatennya.
- **Cepat**: setelah jalan pertama, satu peta umumnya selesai dalam beberapa detik.

### Yang baru

- **Peta SPI**: Standardized Precipitation Index 1-bulanan, dari file prakiraan atau analisis, dengan palet 7 kelas BMKG dan narasi laporan.
- **Nama stasiun di template**: `cfg.nama_stasiun` mencetak nama kantor Anda di bawah logo BMKG, dengan ukuran huruf yang menyesuaikan.
- **Render lebih cepat**: setiap peta digambar sekali, bukan empat kali; grid dan *clip mask* disimpan di cache; dan hanya bagian raster kedalaman laut yang terlihat yang digambar. Pengujian memastikan hasil interpolasi identik bit demi bit dengan metode sebelumnya.
- **Laporan Word lebih baik**: narasi dan tabel memakai satu definisi kelas yang sama; tabel pos hujan HTH menggabungkan sel provinsi dan kabupaten yang berulang; teks AI diperiksa agar menyebut setiap kabupaten dan kategori sebelum dipakai.
- **Bisa dijalankan di luar Colab**: lihat [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan).
- **Perbaikan**: file HTH berpemisah `;`, batas wilayah SPI, dan judul HTH tidak lagi mengulang kata "Provinsi".

## Untuk pengguna lanjutan

Bagian ini tidak diperlukan untuk pemakaian di Colab.

### Hasil `execute()`

`execute()` mengembalikan sebuah dict; `map_data['image']` adalah peta jadi dalam bentuk gambar PIL, sehingga `map_data['image'].save('peta.png')` menyimpannya ke disk. (Dengan `png_only` pada peta Probabilistik, keenam panel ada di `map_data['result_b50']['image']` hingga `map_data['result_a150']['image']`.)

### Pengaturan tambahan

| Opsi | Bawaan | Keterangan |
|---|---|---|
| `cfg.kolom`, `cfg.kolom_pembanding` | `None` (otomatis) | Memilih kolom nilai file utama / file pembanding bila file berisi beberapa kolom. Berlaku untuk Prakiraan, Analisis, Verifikasi, dan Bias; Probabilistik, Normal, dan HTH selalu membaca kolom pada tabel [File input](#file-input) |
| `cfg.ask_upload` | `True` | `False` memakai `cfg.file_prakiraan`, `cfg.file_analisis`, `cfg.file_hth` sebagaimana diisi, tanpa jendela unggah |
| `cfg.output_dir` | `None` | Folder yang sudah ada untuk output Word dan CSV (`/content` di Colab, selain itu folder kerja) |
| `cfg.skip_logging` | `False` | `True` mematikan pencatatan ke `execution_log.csv` (lihat di bawah) |

### Menjalankan di komputer sendiri

```bash
pip install git+https://github.com/nashathur/Create-Map-IDW.git
```

Di luar Colab, `execute()` membuka jendela pemilih file. Untuk menjalankannya lewat skrip, arahkan `cfg` ke file-filenya:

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

Basemap, template, dan font (sekitar 330 MB termasuk raster kedalaman laut) diunduh sekali ke `~/.create_map_idw/static_data`; atur `CREATE_MAP_IDW_CACHE_DIR` untuk menyimpannya di tempat lain. Atur `GEMINI_API_KEY` untuk memakai kunci Gemini Anda sendiri untuk narasi.

### Pengembangan

```bash
pip install -e .[dev]
python -m pytest tests
```

Pengujian mencakup interpolasi (identik bit demi bit dengan `RegularGridInterpolator` dari SciPy), cache, *fallback* untuk versi pustaka lama, nama file, label stasiun, serta narasi dan tabel Word dengan Gemini yang disimulasikan. Secara bawaan, setiap jalan yang berhasil menambahkan satu baris ke `execution_log.csv` di repositori GitHub ini.

Dependensi: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, numba, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
