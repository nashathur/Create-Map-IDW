# Create-Map-IDW

**Peta iklim BMKG siap terbit dari satu sel Colab.** Unggah file prakiraan atau analisis, pilih jenis peta, dan peta jadi langsung tersedia di atas template resmi BMKG, ditambah laporan Word (opsional) berisi narasi yang ditulis AI dan tabel per kabupaten.

Dibuat untuk Stasiun Klimatologi [BMKG](https://www.bmkg.go.id/) Papua Barat dan Papua Barat Daya. Peta dari file yang diunggah dapat dibuat untuk provinsi atau kabupaten mana pun di Indonesia; data normal 1991–2020 bawaan hanya mencakup Papua Barat dan Papua Barat Daya.

![Peta prakiraan curah hujan, Januari 2026](docs/images/prakiraan_ch.jpg)

## Contoh hasil

Semua gambar di bawah dibuat oleh paket ini dari file input BMKG asli, tanpa penyuntingan manual.

| | |
|---|---|
| ![Analisis Curah Hujan](docs/images/analisis_ch.jpg) **Analisis Curah Hujan**: curah hujan bulanan hasil pengamatan, 9 kelas dari *Rendah* hingga *Sangat Tinggi* | ![Analisis Sifat Hujan](docs/images/analisis_sh.jpg) **Analisis Sifat Hujan**: curah hujan dalam % terhadap normal, *Bawah Normal* / *Normal* / *Atas Normal* |
| ![Verifikasi](docs/images/verifikasi.jpg) **Verifikasi**: prakiraan dibandingkan pengamatan, dengan akurasi (PC), HSS, dan PSS tercetak di peta | ![SPI](docs/images/spi.jpg) **SPI**: Standardized Precipitation Index 1-bulanan dengan palet resmi 7 kelas BMKG |
| ![Normal](docs/images/normal.jpg) **Normal**: normal iklim 1991–2020 untuk bulan yang dipilih, tanpa perlu unggah file | ![HTH](docs/images/hth.jpg) **HTH**: Hari Tanpa Hujan berturut-turut per pos hujan |

![Probabilistik](docs/images/probabilistik.jpg)
**Probabilistik**: enam panel peluang (< 50, < 100, < 150, > 50, > 100, > 150 mm) dalam satu lembar.

## Fitur

- **Jenis peta**: Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias, HTH, dan SPI. Prakiraan, Analisis, Verifikasi, dan Probabilistik tersedia dalam skala *Bulanan* atau *Dasarian*; Normal dan SPI hanya bulanan.
- **Wilayah bebas**: sebutkan satu atau beberapa provinsi (`"Papua Barat, Papua Barat Daya"`) atau satu atau beberapa kabupaten (`"Kota Sorong, Sorong"`), tetapi tidak campuran keduanya; salah ketik dicocokkan secara otomatis (*fuzzy matching*). Peta diperbesar ke wilayah tersebut, setiap kabupaten diberi label, dan wilayah sekitarnya diberi warna abu-abu.
- **Tampilan resmi**: template BMKG, legenda, logo, tanggal versi, mata angin, skala, sumber data, dan nama stasiun Anda di bawah logo (`cfg.nama_stasiun`). Pengecualian: peta Bias berupa peta polos dengan *colour bar*, tanpa template dan tanpa laporan Word.
- **Latar kedalaman laut**: arsiran batimetri/elevasi opsional (`cfg.hgt`; selalu aktif untuk Bias).
- **Skor verifikasi**: Proportion Correct, Heidke Skill Score, dan Peirce Skill Score, pada 9 kelas kuantitatif atau 4 kelas kualitatif.
- **Laporan Word**: file `.docx` berisi peta, narasi berbahasa Indonesia yang ditulis Google Gemini (diperiksa agar menyebut setiap kabupaten dan kategori, dengan narasi template sebagai cadangan), serta tabel per provinsi berisi kelas dominan di setiap kabupaten; laporan HTH berisi daftar semua pos hujan. Laporan Probabilistik hanya berisi peta.
- **Ekspor CSV**: titik grid di dalam wilayah beserta nilai, provinsi, dan kabupatennya.
- **Cepat**: setelah jalan pertama, satu peta umumnya selesai dalam beberapa detik (basemap, grid, dan *clip mask* disimpan di cache).

## Mulai cepat (Google Colab)

1. Buka notebook baru di [colab.research.google.com](https://colab.research.google.com).
2. Tempel sel di bawah, ubah pengaturannya, lalu jalankan.
3. Saat diminta, unggah file input (lihat [File input](#file-input)).
4. Peta jadi tampil di output sel. Klik kanan untuk menyimpan, atau atur `cfg.create_word = True` untuk mendapatkan laporan `.docx` di panel file Colab (`/content`).

```python
from IPython.display import clear_output
try:
    from Main import cfg, execute
except ImportError:
    !pip install git+https://github.com/nashathur/Create-Map-IDW.git -q
    from Main import cfg, execute

# Peta yang dibuat
cfg.jenis_peta = 'Prakiraan'        # Prakiraan | Analisis | Verifikasi | Probabilistik | Normal | Bias | HTH
cfg.tipe_peta  = ['Curah Hujan']    # 'Curah Hujan' | 'Sifat Hujan' | 'SPI' (list: satu peta per item)
cfg.skala_peta = 'Bulanan'          # 'Bulanan' | 'Dasarian'
cfg.wilayah    = 'Papua Barat, Papua Barat Daya'   # provinsi, atau kabupaten, dipisah koma
cfg.nama_stasiun = 'Stasiun Klimatologi Papua Barat'

# Periode pada judul
cfg.year     = 2026
cfg.month    = 1                    # 1-12
cfg.dasarian = 1                    # 1-3 (khusus peta Dasarian)

# Tanggal versi / terbit (Prakiraan, Probabilistik, Verifikasi, tanggal update HTH)
cfg.year_ver     = 2025
cfg.month_ver    = 12
cfg.dasarian_ver = 1

# Opsi
cfg.hgt         = True              # latar kedalaman laut
cfg.png_only    = False             # peta mentah saja: tanpa template, tanpa Word
cfg.create_word = True              # laporan Word dengan narasi AI dan tabel
cfg.export_csv  = False             # CSV titik grid wilayah beserta nilainya
cfg.verif_mode  = 'kuantitatif'     # Verifikasi: 'kuantitatif' (9 kelas) | 'kualitatif' (4 kelas)

for tipe in cfg.tipe_peta:
    clear_output()
    map_data = execute(cfg.jenis_peta, tipe, cfg.skala_peta, cfg.month)
```

`execute()` mengembalikan sebuah dict; `map_data['image']` adalah peta jadi dalam bentuk gambar PIL, sehingga `map_data['image'].save('peta.png')` menyimpannya ke disk. (Dengan `png_only` pada peta Probabilistik, keenam panel ada di `map_data['result_b50']['image']` hingga `map_data['result_a150']['image']`.)

## File input

Unggah file CSV atau Excel (`.csv`, `.xls`, `.xlsx`). Kolom koordinat boleh bernama `LON`/`BUJUR`/`LONGITUDE` dan `LAT`/`LINTANG`/`LATITUDE`. Produk grid (seperti file BMKG 0,05° `NOGRID, LON, LAT, ...`) diinterpolasi ke grid halus lalu dipotong sesuai wilayah; peta HTH menampilkan setiap pos hujan sebagai titik.

| Peta | File yang diunggah | Kolom nilai |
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

Untuk Prakiraan, Analisis, Verifikasi, dan Bias, `cfg.kolom` memilih kolom nilai bila file berisi beberapa kolom (dan `cfg.kolom_pembanding` untuk kolom analisis pada Verifikasi/Bias). Probabilistik, Normal, dan HTH selalu membaca kolom yang tercantum di atas.

## Referensi pengaturan

| Opsi | Bawaan | Keterangan |
|---|---|---|
| `cfg.jenis_peta` | | Kategori peta (lihat tabel di atas) |
| `cfg.tipe_peta` | | List berisi `'Curah Hujan'`, `'Sifat Hujan'`, `'SPI'` |
| `cfg.skala_peta` | | `'Bulanan'` atau `'Dasarian'` (SPI selalu 1-bulanan) |
| `cfg.wilayah` | | Provinsi, atau kabupaten, dipisah koma |
| `cfg.nama_stasiun` | `'Stasiun Klimatologi Papua Barat'` | Baris di bawah logo BMKG (dicetak huruf kapital) |
| `cfg.year`, `cfg.month`, `cfg.dasarian` | | Periode pada judul |
| `cfg.year_ver`, `cfg.month_ver`, `cfg.dasarian_ver` | | Tanggal versi / update |
| `cfg.hgt` | `False` | Latar kedalaman laut |
| `cfg.png_only` | `False` | Peta mentah saja; juga mematikan `hgt` (kecuali Bias), template, dan Word |
| `cfg.create_word` | `False` | Laporan Word |
| `cfg.export_csv` | `False` | CSV titik grid wilayah beserta nilainya |
| `cfg.verif_mode` | `'kuantitatif'` | `'kuantitatif'` (9 kelas) atau `'kualitatif'` (4 kelas) |
| `cfg.kolom`, `cfg.kolom_pembanding` | `None` (otomatis) | Kolom nilai file utama / file pembanding |
| `cfg.ask_upload` | `True` | `False` memakai `cfg.file_prakiraan`, `cfg.file_analisis`, `cfg.file_hth` sebagaimana diisi, tanpa jendela unggah |
| `cfg.output_dir` | `None` | Folder yang sudah ada untuk output Word dan CSV (`/content` di Colab, selain itu folder kerja) |

## Menjalankan di komputer sendiri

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

## Yang baru

- **Peta SPI**: Standardized Precipitation Index 1-bulanan, dari file prakiraan atau analisis, dengan palet 7 kelas BMKG dan narasi laporan.
- **Nama stasiun di template**: `cfg.nama_stasiun` mencetak nama kantor Anda di bawah logo BMKG, dengan ukuran huruf yang menyesuaikan.
- **Render lebih cepat**: setiap peta digambar sekali, bukan empat kali; grid dan *clip mask* disimpan di cache; dan hanya bagian raster kedalaman laut yang terlihat yang digambar, sehingga peta berikutnya selesai dalam hitungan detik. Pengujian memastikan hasil interpolasi identik bit demi bit dengan metode sebelumnya.
- **Laporan Word lebih baik**: narasi dan tabel memakai satu definisi kelas yang sama; tabel pos hujan HTH menggabungkan sel provinsi dan kabupaten yang berulang; teks AI diperiksa agar menyebut setiap kabupaten dan kategori sebelum dipakai.
- **Bisa dijalankan di luar Colab**: `cfg.ask_upload`, `cfg.output_dir`, `cfg.kolom`, dan `cfg.kolom_pembanding`.
- **Perbaikan**: file HTH berpemisah `;`, batas wilayah SPI, dan judul HTH tidak lagi mengulang kata "Provinsi".

## Pengembangan

```bash
pip install -e .[dev]
python -m pytest tests
```

Pengujian mencakup interpolasi (identik bit demi bit dengan `RegularGridInterpolator` dari SciPy), cache, *fallback* untuk versi pustaka lama, nama file, label stasiun, serta narasi dan tabel Word dengan Gemini yang disimulasikan. Secara bawaan, setiap jalan yang berhasil menambahkan satu baris ke `execution_log.csv` di repositori GitHub ini (`cfg.skip_logging = True` untuk mematikannya).

Dependensi: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, numba, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
