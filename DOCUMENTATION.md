# Documentation Data Scraper Job Digital

Dokumentasi ini menjelaskan struktur data hasil scraping dari platform **TikTok** dan **YouTube**. Data disimpan dalam format JSON.

## Daftar Isi
1. [Lokasi Data](#lokasi-data)
2. [Format Penamaan File](#format-penamaan-file)
3. [Struktur Data TikTok](#struktur-data-tiktok)
4. [Struktur Data YouTube](#struktur-data-youtube)
5. [Catatan untuk Data Analyst](#catatan-untuk-data-analyst)

---

## Lokasi Data

Semua data hasil scraping tersimpan dalam folder `output/`.
- **TikTok**: Biasanya terkumpul dalam satu file JSON per kategori/keyword di folder `output/data/` (tergantung konfigurasi, namun format file umumnya berisi List of Objects).
- **YouTube**: Tersimpan sebagai file JSON terpisah untuk setiap video di folder `output/DataYt new v6/` (atau folder output YouTube lainnya).

## Format Penamaan File

Format penamaan file umumnya mengikuti pola:
`[platform]_[kategori]_[keyword]_[id/timestamp].json`

Contoh:
- TikTok: `data_cloud_computing_Software_Engineer_17340.json`
- YouTube: `yt_coding_Content_Creator_0_9e212418.json`

---

## Struktur Data TikTok

File JSON TikTok berisi **List** dari objek video.

**Root Array**: `[...]`

### Objek Video

| Field | Tipe Data | Deskripsi | Contoh |
|-------|-----------|-----------|--------|
| `video_url` | String | URL lengkap video TikTok | `"https://www.tiktok.com/@user/video/123..."` |
| `scraped_at` | String | Timestamp pengambilan data | `"2026-02-04 14:31:45"` |
| `search_query` | String | Keyword pencarian yang digunakan | `"cloud computing Software Engineer"` |
| `caption` | String | Judul/Caption video | `"Day in life of software engineer..."` |
| `post_date` | String | Tanggal posting (raw text) | `"2024-01-01"` (bisa kosong) |
| `author` | Object | Informasi pembuat video | `{...}` |
| `metrics` | Object | Statistik video | `{...}` |
| `comments` | Array | Daftar komentar | `[...]` |

#### `author` Object
| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `username` | String | Username unik (handle) |
| `display_name` | String | Nama tampilan user |

#### `metrics` Object
| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `likes` | Integer | Jumlah like |
| `comments` | Integer | Jumlah komentar (total) |
| `shares` | Integer | Jumlah share |

#### `comments` Object (Array Item)
Setiap item dalam array `comments` merepresentasikan satu komentar utama.

| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `username` | String | Username pengomentar |
| `text` | String | Isi komentar |
| `likes` | Integer | Jumlah like komentar |
| `timestamp` | String | Waktu komentar (raw relative, misal: "2d ago") |
| `replies` | Array | **[Recursive]** Daftar balasan komentar. Memiliki struktur yang SAMA dengan objek komentar ini. |

---

## Struktur Data YouTube

File JSON YouTube berisi **Satu Objek** video per file.

**Root Object**: `{...}`

### Objek Video

| Field | Tipe Data | Deskripsi | Contoh |
|-------|-----------|-----------|--------|
| `video_url` | String | URL lengkap video YouTube | `"https://www.youtube.com/watch?v=..."` |
| `scraped_at` | String | Timestamp pengambilan data | `"2026-02-06 18:54:24"` |
| `search_query` | String | Keyword pencarian | `"coding Content Creator"` |
| `title` | String | Judul video | `"Tutorial Python Pemula"` |
| `caption` | String | Deskripsi video | `"Belajar python dari nol..."` |
| `author` | Object | Informasi channel | `{...}` |
| `metrics` | Object | Statistik video | `{...}` |
| `comments` | Array | Daftar komentar | `[...]` |

#### `author` Object
| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `username` | String | Handle channel (misal: `@WebDev`) |
| `display_name` | String | Nama channel |

#### `metrics` Object
| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `views` | Integer | Jumlah tayangan (views) |
| `likes` | Integer | Jumlah like video |
| *(Note)* | | *Field metrics mungkin kosong `{}` jika gagal diekstrak.* |

#### `comments` Object (Array Item)
Setiap item dalam array `comments` adalah komentar tingkat atas (Top Level Comment).

| Field | Tipe Data | Deskripsi |
|-------|-----------|-----------|
| `username` | String | Username pengomentar |
| `text` | String | Isi komentar |
| `likes` | Integer | Jumlah like komentar |
| `timestamp` | String | Waktu komentar (raw relative, misal: "1 year ago") |
| `replies` | Array | **[Recursive]** Daftar balasan (replies). Memiliki struktur yang sama. Array ini MUNGKIN TIDAK ADA jika tidak ada balasan atau tidak di-scrape. |

---

## Catatan untuk Data Analyst

1. **Handling Missing Data**:
   - Beberapa field mungkin berupa string kosong `""` atau objek kosong `{}` jika scraper gagal mengekstrak elemen tersebut (misalnya karena layout yang berbeda atau koneksi lambat).
   - Pastikan untuk melakukan pengecekan `null` atau `empty` sebelum memproses data.

2. **Tipe Data Numerik**:
   - Scraper berusaha mengonversi metric (likes, views) menjadi `Integer`. Namun dalam beberapa kasus edge case, data mentah string mungkin lolos. Disarankan membersihkan data non-numerik jika ditemukan.

3. **Struktur Komentar Bertingkat (Nested Comments)**:
   - Field `replies` bersifat rekursif. Analisis sentimen atau text mining sebaiknya menelusuri field ini (flatten) untuk mendapatkan konteks percakapan penuh.
   - Pada YouTube, `replies` mungkin tidak selalu ada di semua komentar utama.

4. **Duplikasi**:
   - Cek `video_url` untuk dedupikasi jika menggabungkan banyak file JSON, karena satu video mungkin muncul di hasil pencarian keyword yang berbeda.
