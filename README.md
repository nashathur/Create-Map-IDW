# Create-Map-IDW

**Buat peta iklim BMKG siap terbit melalui Google Colab, tanpa perlu mahir pemrograman.** Upload file prakiraan atau analisis, lalu pilih jenis peta. Peta akan dibuat menggunakan template resmi BMKG. Laporan Word juga bisa dibuat, lengkap dengan narasi AI dan tabel per kabupaten/kota.

Dibuat untuk Stasiun Klimatologi [BMKG](https://www.bmkg.go.id/) Papua Barat dan Papua Barat Daya. Peta bisa dibuat dari file untuk provinsi atau kabupaten/kota mana pun di Indonesia. Data normal bawaan periode 1991–2020 hanya mencakup Papua Barat dan Papua Barat Daya.

![Peta prakiraan curah hujan, Januari 2026](docs/images/prakiraan_ch.jpg)

**Daftar isi:** [Contoh hasil](#contoh-hasil) · [Cara pakai](#cara-pakai-langkah-demi-langkah) · [Aturan menulis pengaturan](#aturan-menulis-pengaturan) · [Pengaturan siap pakai](#pengaturan-siap-pakai-untuk-setiap-jenis-peta) · [Penjelasan pengaturan](#penjelasan-setiap-pengaturan) · [File yang perlu di-upload](#file-yang-perlu-di-upload) · [Jika terjadi masalah](#jika-terjadi-masalah) · [Fitur](#fitur) · [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan)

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

### Langkah 1: Buka Google Colab

Buka [colab.research.google.com](https://colab.research.google.com) dan login dengan akun Google. Lalu, klik **New notebook**.

Notebook terdiri atas kotak-kotak yang disebut **cell**. Untuk menjalankan cell, klik tombol ▶ di sebelah kiri cell. Cell juga bisa dijalankan dengan mengeklik bagian dalamnya, lalu menekan **Ctrl + Enter**. Untuk menambah cell, klik **+ Code** di bagian atas.

### Langkah 2: Install package (cell pertama)

Copy baris berikut ke cell pertama, lalu jalankan cell itu. Prosesnya perlu sekitar satu menit. Ulangi langkah ini setiap kali membuka Colab.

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

### Langkah 4: Upload file data

Setelah cell selesai dijalankan, tombol **Choose Files** akan muncul di bawahnya. Klik tombol itu, lalu pilih file data. File yang diminta bergantung pada jenis peta. Lihat tabel [File yang perlu di-upload](#file-yang-perlu-di-upload) untuk mengetahui file yang perlu disiapkan.

- Peta **Verifikasi** dan **Bias** meminta dua file secara berurutan: file **prakiraan** dulu, lalu file **analisis**.
- Peta **Normal** tidak perlu file.

### Langkah 5: Ambil hasilnya

- **Peta** akan tampil di bawah cell. Untuk menyimpannya, klik kanan gambar, lalu pilih **Save image as**.
- **Laporan Word** (jika `cfg.create_word = True`) tersimpan di panel file Colab. Klik ikon folder 📁 di sisi kiri, klik kanan file `.docx`, lalu pilih **Download**.

Pembuatan peta pertama perlu beberapa menit karena package men-download basemap, template, dan font (sekitar 330 MB). Peta berikutnya dalam sesi Colab yang sama selesai dalam beberapa detik.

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
- Tulis pilihan teks dengan ejaan dan huruf kapital yang tepat. Contohnya, gunakan `'Curah Hujan'`, bukan `'curah hujan'`. Nama wilayah boleh memiliki sedikit kesalahan ejaan.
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
| `cfg.wilayah` | Satu atau beberapa provinsi, **atau** satu atau beberapa kabupaten/kota. Pisahkan nama dengan koma. Jangan mencampur provinsi dengan kabupaten/kota | `'Papua Barat, Papua Barat Daya'`<br>`'Kota Sorong, Sorong'` |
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
| `None of the specified wilayah ... found` | Nama wilayah tidak dikenali | Periksa ejaan nama wilayah dan pisahkan setiap nama dengan koma. Jangan mencampur provinsi dengan kabupaten/kota |
| `Nilai bulan tidak valid` / `Nilai dasarian tidak valid` | Bulan di luar 1–12 atau Dasarian di luar 1–3 | Perbaiki nilai `cfg.month` atau `cfg.dasarian` |
| `Format file tidak didukung` | File bukan CSV atau Excel | Simpan ulang file dalam format `.csv` atau `.xlsx` |
| Pembuatan peta pertama berlangsung lama | Package sedang men-download basemap dan template (sekitar 330 MB) | Tunggu sampai proses selesai. Pembuatan peta berikutnya akan lebih cepat |
| Narasi laporan Word terasa kaku | Layanan AI Gemini mungkin sedang tidak tersedia sehingga program menggunakan narasi template | Jalankan kembali nanti jika ingin mencoba membuat narasi AI |

## Fitur

- **Jenis peta**: Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, HTH, dan SPI. Prakiraan, Analisis, Verifikasi, dan Probabilistik tersedia dalam skala *Bulanan* atau *Dasarian*. Normal dan SPI hanya tersedia bulanan.
- **Pilihan wilayah**: pilih satu atau beberapa provinsi, atau satu atau beberapa kabupaten/kota. Program bisa mencocokkan nama yang sedikit berbeda ejaannya. Peta akan berfokus pada wilayah pilihan, menampilkan nama setiap kabupaten/kota, dan memberi warna abu-abu pada wilayah sekitarnya.
- **Tampilan resmi**: peta menggunakan template BMKG dan menampilkan legenda, logo, tanggal versi, mata angin, skala, sumber data, serta nama stasiun di bawah logo. Peta Bias menjadi pengecualian: tampilannya polos dengan *colour bar*, tanpa template dan laporan Word.
- **Warna kedalaman laut**: tampilkan arsiran batimetri/elevasi jika diperlukan. Fitur ini selalu aktif untuk peta Bias.
- **Nilai verifikasi**: Proportion Correct, Heidke Skill Score, dan Peirce Skill Score. Verifikasi tersedia dengan 9 kelas kuantitatif atau 4 kelas kualitatif.
- **Laporan Word**: laporan memuat peta, narasi berbahasa Indonesia dari Google Gemini, serta tabel per provinsi yang menunjukkan kelas dominan di setiap kabupaten/kota. Program memeriksa agar narasi menyebut setiap kabupaten/kota dan kategorinya. Jika narasi AI tidak tersedia, program menggunakan narasi template. Laporan HTH memuat daftar semua pos hujan, sedangkan laporan Probabilistik hanya memuat peta.
- **Export CSV**: simpan titik grid di dalam wilayah beserta nilainya, provinsi, dan kabupaten/kota.
- **Proses cepat**: setelah peta pertama selesai, pembuatan satu peta biasanya hanya perlu beberapa detik.

### Yang baru

- **Interpolasi PCHIP**: semua peta raster menggunakan *PCHIP* (*Piecewise Cubic Hermite Interpolating Polynomial*), interpolasi kubik monoton yang halus dan tepat pada titik data tanpa melewati nilai grid di sekitarnya, sehingga curah hujan tidak menjadi negatif dan probabilitas tetap 0–100%; tidak ada pengaturan metode. Metode ini dipilih setelah diuji pada 20 file data nyata (prakiraan, SPI, probabilistik, normal), dengan kategori yang dibangun ulang paling akurat (sekitar 94,5%, dibandingkan 93,8% untuk bilinear dan 89,8% untuk IDW). Peta kategori dengan maksimal 10 nilai berbeda, seperti Verifikasi, menggunakan nilai grid terdekat.
- **Peta SPI**: Standardized Precipitation Index untuk 1 bulan, dari file prakiraan atau analisis. Peta menggunakan palet BMKG dengan 7 kelas dan dilengkapi narasi laporan.
- **Nama stasiun di template**: `cfg.nama_stasiun` mencetak nama kantor di bawah logo BMKG, dengan ukuran font yang menyesuaikan.
- **Pembuatan peta lebih cepat**: program menggambar setiap peta sekali, bukan empat kali. Grid dan *clip mask* disimpan di cache, dan program hanya menggambar bagian raster kedalaman laut yang terlihat.
- **Laporan Word ditingkatkan**: narasi dan tabel menggunakan definisi kelas yang sama. Tabel pos hujan HTH menggabungkan cell provinsi dan kabupaten yang berulang. Program memeriksa teks AI untuk memastikan setiap kabupaten dan kategori disebutkan sebelum teks digunakan.
- **Bisa dijalankan di luar Colab**: lihat [Untuk pengguna lanjutan](#untuk-pengguna-lanjutan).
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
| `cfg.output_dir` | `None` | Folder yang sudah tersedia untuk menyimpan hasil Word dan CSV (`/content` di Colab, atau folder kerja di tempat lain) |
| `cfg.skip_logging` | `False` | Jika diatur ke `True`, program tidak mencatat penggunaan ke `execution_log.csv` (lihat di bawah) |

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
cfg.wilayah = 'Papua Barat, Papua Barat Daya'
cfg.year, cfg.month, cfg.dasarian = 2026, 1, 1
cfg.year_ver, cfg.month_ver, cfg.dasarian_ver = 2025, 12, 1
cfg.hgt = True

map_data = execute('Prakiraan', 'Curah Hujan', 'Bulanan', 1)
map_data['image'].save('prakiraan_ch.png')
```

Basemap, template, dan font (sekitar 330 MB, termasuk raster kedalaman laut) di-download satu kali ke `~/.create_map_idw/static_data`. Atur `CREATE_MAP_IDW_CACHE_DIR` jika ingin menyimpannya di lokasi lain. Atur `GEMINI_API_KEY` jika ingin menggunakan API key Gemini sendiri untuk membuat narasi.

### Development

```bash
pip install -e .[dev]
python -m pytest tests
```

Test mencakup interpolasi PCHIP yang dibandingkan dengan PCHIP SciPy (`RegularGridInterpolator` dengan `method="pchip"`), pemeriksaan nilai dalam rentang nilai grid di sekitarnya dan nilai terdekat untuk peta kategori, cache, penanganan versi library lama, nama file, label stasiun, serta narasi dan tabel Word dengan Gemini mock. Secara default, setiap proses yang berhasil menambahkan satu baris ke `execution_log.csv` di repository GitHub ini.

Dependencies: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
