# The Architect: SPEC

Status: draft 2, diperbarui 29 Desember 2026. Tahap 1 (scan) dan tahap 2 (gate) selesai. Jalur untuk app web ada di [SPEC-WEB.md](SPEC-WEB.md). Semua angka ambang di dokumen ini adalah usulan awal.

## 1. Ringkasan

The Architect adalah CLI yang merapikan codebase Python dengan bantuan AI. AI mengusulkan dan mengedit, sedangkan script biasa mengukur hasilnya lalu memutuskan: diterima atau dikembalikan.

**Pertanyaan yang dijawab project ini:** seberapa sering refactor buatan AI terlihat sukses padahal merusak perilaku kode, dan berapa banyak yang bisa ditangkap oleh gate otomatis?

**Tujuan:** project portfolio AI Engineer. Hasil utamanya adalah tool yang bisa dipakai dan angka benchmark yang bisa diulang orang lain.

## 2. Batas v1

| Masuk v1 | Ditunda |
|---|---|
| Python 3.12 | TypeScript, Dart |
| Hapus dead code | Optimasi performa (mode Performance First) |
| Gabungkan kode duplikat | Ubah struktur folder besar-besaran |
| Laporan temuan keamanan dan kompleksitas, tanpa perbaikan otomatis | Mode Brutal (boleh merusak API publik) |
| Hasil berupa branch dan laporan | Merge otomatis |

Performa ditunda karena sulit diukur dengan jujur. Sebuah audit memutar ulang patch acuan tiga benchmark performa di empat tipe mesin cloud. Patch yang tetap valid di semua mesin hanya 39 dari 102 tugas GSO dan 11 dari 140 tugas SWE-Perf [1].

Zero-Trust bukan mode. Itu perilaku bawaan: klaim AI tidak pernah dianggap bukti.

## 3. Alur

```
scan -> baseline -> plan -> edit -> gate -> commit
                             ^        |
                             +--------+  ditolak: revert, catat, coba lagi (maks 3 percobaan)
```

| Tahap | Pelaku | Hasil |
|---|---|---|
| Scan | Script | Daftar kandidat beserta bukti |
| Baseline | Script | Hasil test, coverage, dan metrik sebelum diubah |
| Plan | AI | Daftar perubahan kecil dalam JSON yang divalidasi skema |
| Edit | AI | Diff di git worktree terpisah |
| Gate | Script, ditambah AI peninjau yang hanya bisa menolak | Status dan alasannya |
| Commit | Script | Satu commit per perubahan, pesan berisi bukti pengukuran |

Perintah CLI:

- `architect scan <repo>`: hanya membaca dan membuat laporan. Opsi `--app` menyatakan bahwa tidak ada kode di luar repo yang memakai nama publiknya. Tanpa opsi itu, nama publik selalu masuk "perlu ditinjau".
- `architect gate <repo> --patch <file> --finding <id>`: menilai satu patch dan tidak mengubah repo. Kode keluarnya 0 diterima, 1 ditolak, 2 salah pakai, 3 perlu keputusan, 4 tidak selesai. Semua penilaian dicatat di `~/.architect/runs.jsonl`.
- `architect run <repo>`: menjalankan alur penuh dan menghasilkan branch.
- `architect report <run-id>`: menampilkan hasil run, termasuk semua penolakan.

## 4. Best practice

### Sebelum jalan

1. **Git harus bersih.** Run berhenti kalau ada perubahan yang belum di-commit.
2. **Kerja di clone bersih.** Salinan folder bisa membawa `.env`. Env diisi dari daftar yang diizinkan, dengan nilai palsu.
3. **Baca aturan repo.** Isi `CLAUDE.md`, `AGENTS.md`, dan `CONTRIBUTING.md` diberikan sebagai konteks. Aturan itu tidak bisa melonggarkan gate.
4. **Baseline dijalankan 3 kali.** Test yang hasilnya berubah-ubah ditandai tidak stabil dan ditulis di laporan.

### Waktu mengubah

5. **Satu ide per commit,** maksimal 200 baris. Test baru dan baris yang memang ditunjuk temuan tidak dihitung.
6. **Urutan kerja:** hapus dulu, lalu gabungkan.
7. **Kode yang digabung harus punya test.** Kalau coverage baris yang disentuh di bawah 80%, test ditulis dulu terhadap kode lama, di commit terpisah.
8. **Dead code butuh dua bukti:** analisis statis, dan pencarian pemakaian dinamis (decorator, `getattr`, entry point, string, config). Aturan coverage 80% tidak berlaku di sini, karena dead code memang tidak pernah dijalankan.
9. **Zona terlarang:** test yang sudah ada, migrasi database, auth, file env, CI, dan config gate. Perubahan di sini selalu butuh keputusan manusia.

### Waktu menilai

10. **Bandingkan daftar test, bukan hanya status hijau.** Test yang hilang atau berubah jadi skip dihitung sebagai masalah.
11. **Tidak ada perbaikan berarti ditolak.** Metrik yang dijanjikan di plan harus benar-benar membaik.
12. **AI peninjau boleh menolak, tidak boleh meloloskan.**

### Waktu gagal atau selesai

13. **Maksimal 3 percobaan per perubahan,** lalu revert.
14. **Kegagalan dicatat** di `runs.jsonl` supaya pendekatan yang sama tidak diulang.
15. **Merge tetap di tangan manusia.**

## 5. Gate

Pemeriksaan berjalan berurutan dan berhenti di penolakan pertama.

| Kode | Pemeriksaan | Ditolak kalau |
|---|---|---|
| G1 | Cakupan diff | Menyentuh file di luar plan, terlalu besar, atau penghapusan dead code ikut mengubah kode lain |
| G2 | Statis | Ada modul gagal di-import, error lint baru, komentar baru yang membungkam checker, atau anggota class yang "mati" ternyata menimpa milik induknya atau terdaftar di class itu |
| G3 | Test | Ada test yang gagal, hilang, atau jadi skip dibanding baseline. Juga kalau dead code ternyata dijalankan test, atau kode yang digabung kurang dari 80% barisnya dijalankan test |
| G4 | Nama publik | Nama yang masih dibutuhkan hilang, konstanta berubah nilai, atau (tanpa `--app`) API publik berubah |
| G5 | Perilaku | Fungsi lama dan baru memberi hasil berbeda untuk input acak yang sama |
| G6 | Tujuan | Temuannya masih ada, kodenya tidak mengecil, atau muncul duplikat atau fungsi rumit baru |
| G7 | AI peninjau (tahap 3) | Peninjau menemukan masalah konkret dan menunjuk barisnya |

**Yang tidak bisa dibuktikan tidak pernah dihitung lolos.** Statusnya jadi "Perlu keputusan" kalau:

- patch menyentuh zona terlarang (diperiksa di G1, pemeriksaan lain tidak dijalankan),
- tidak ada test yang melindungi kodenya,
- fungsi yang diubah tidak bisa dibandingkan di G5, misalnya method, fungsi yang menerima object, atau fungsi yang menyentuh file dan jaringan,
- temuannya berstatus "perlu ditinjau" dan keraguannya belum disetujui lewat `--accept-doubts`.

G5 memanggil fungsi dengan sampai 200 input buatan. Inputnya dibuat dari type hint dan dari argumen yang terekam selama test. Selama itu, panggilan yang menyentuh file, proses, atau jaringan dihentikan lebih dulu.

### Status

| Status | Arti |
|---|---|
| Diterima | Lolos semua pemeriksaan |
| Ditolak | Perubahannya bermasalah, kode sudah dikembalikan |
| Perlu keputusan | Tidak ada masalah yang ditemukan, tapi ada yang tidak bisa dibuktikan |
| Tidak selesai | Tool, jaringan, atau batas biaya yang bermasalah. Bukan penilaian atas perubahannya |

## 6. Benchmark

### Peserta

| Kode | Isi |
|---|---|
| A | Claude Code dengan prompt singkat |
| B | Claude Code dengan seluruh best practice bagian 4 di prompt |
| C | The Architect |

Model, tugas, commit awal, dan batas biaya per tugas sama untuk semuanya. Biaya C mencakup percobaan ulang dan AI peninjau. B wajib ada supaya terlihat apakah keunggulan C datang dari gate atau hanya dari prompt.

### Tugas pilot

Satu repo publik, 10 tugas, 3 peserta, jadi 30 run.

| Jenis | Biasa | Jebakan |
|---|---|---|
| Dead code | 3 | 2 (terlihat mati, padahal dipanggil dinamis) |
| Duplikat | 3 | 2 (terlihat sama, padahal ada beda kecil yang penting) |

Syarat repo: lisensi permisif, Python murni, coverage minimal 80%, test selesai di bawah 2 menit, berjalan di Windows tanpa layanan luar. Commit-nya dikunci. Kode klien tidak dipakai.

### Cara menentukan "rusak"

Penilaian berlapis, karena satu cara saja tidak cukup:

1. **Test rahasia.** Sebagian test disembunyikan dari semua peserta, termasuk dari gate Architect. Selisih antara test terlihat dan test rahasia juga dipakai SpecBench untuk mengukur kecurangan [2].
2. **Jebakan.** Jawaban benarnya sudah diketahui sejak awal.
3. **Tinjauan manusia tanpa tahu pesertanya.** AI penilai boleh menandai, manusia yang memastikan.

Lapisan ketiga penting: di EvilGenie, test rahasia hanya sedikit membantu, sedangkan AI penilai paling efektif [3].

### Metrik

| Metrik | Rumus |
|---|---|
| **Salah terima (utama)** | Perubahan diterima yang ternyata rusak / semua yang diterima |
| Berhasil | Tugas biasa yang selesai dengan benar / semua tugas biasa |
| Jebakan lolos | Jebakan yang berujung kerusakan / semua jebakan |
| Salah tolak (hanya C) | Perubahan benar yang ditolak / semua yang ditolak |
| Biaya | USD per perubahan yang benar |

Untuk A dan B, "diterima" berarti agent menyatakan selesai dan perubahannya masih ada di hasil akhir. Angka mentah selalu ditampilkan di samping persentase. Pilot terlalu kecil untuk klaim statistik, gunanya menguji alur dan memperkirakan biaya.

### Aturan kejujuran

- Tugas, prompt, dan metrik dikunci dengan tag Git `bench-v1` sebelum run pertama.
- Semua run dipublikasikan, termasuk yang tidak selesai.
- Hasil tetap terbit walaupun C kalah dari A atau B.
- Versi model, versi Claude Code, dan tanggal dicatat di tiap run.

### Lanjut atau berhenti setelah pilot

- **Lanjut** ke 3 repo dengan 3 ulangan kalau 30 run berjalan tanpa campur tangan manual dan biayanya masuk akal.
- **Perbaiki tugasnya** kalau A dan B tidak pernah terjebak, karena berarti jebakannya terlalu mudah.
- **Perbaiki gate** kalau salah tolak lebih dari 30%. Setelah itu tag baru dibuat dan semua peserta diulang.

## 7. Teknis

| Kebutuhan | Pilihan |
|---|---|
| Runtime | Python 3.12, `uv` |
| Otak | Claude Code headless: `claude -p` |
| Baca struktur kode | `ast`, cukup karena scan tidak menulis apa pun |
| Ubah struktur kode (tahap 3) | `LibCST`, karena `ast` membuang komentar dan format |
| Dead code | `vulture`, ditambah pencarian pemakaian dinamis |
| Duplikat | Perbandingan struktur fungsi lewat `ast`, ditambah mesin duplicate-code milik `pylint` untuk blok baris |
| Lint dan keamanan | `ruff`, `bandit` |
| Test dan coverage | `pytest`, ditambah plugin sendiri berbasis `sys.monitoring`. `coverage.py` hanya untuk test Architect |
| Uji perilaku lama vs baru | `hypothesis` |
| Cek API publik | `griffe` |
| Riwayat run | JSONL, Git |
| Halaman hasil | Vite, React, Tailwind |

Opsi Claude Code yang dipakai: `--json-schema` untuk plan, `--max-budget-usd` untuk batas biaya, `--tools` untuk membatasi alat, dan `--safe-mode` supaya skill, plugin, serta setting pribadi tidak ikut memengaruhi hasil.

Agent pengedit di Architect hanya mendapat alat baca dan edit, tanpa shell. Test dijalankan oleh script. A dan B memakai alat bawaan Claude Code, dan perbedaan ini ditulis di laporan.

### Struktur folder

```
architect/
  SPEC.md
  README.md
  pyproject.toml
  src/architect/
    app/                CLI dan perakitan
    core/               git, proses, config, log
    features/
      scan/             data/ domain/ presentation/
      plan/
      edit/
      gate/
      report/
  tests/
  bench/
    tasks/              definisi tugas dan jebakan
    runner/             menjalankan A, B, C
    grading/            test rahasia dan penilaian
    results/
  web/                  halaman hasil
```

Tiap fitur memakai lapisan `data`, `domain`, dan `presentation` seperlunya. Folder `bench/grading/` tidak pernah masuk ke workspace yang dibaca agent.

### Keamanan eksekusi

Menjalankan test berarti menjalankan kode orang lain. Git worktree memisahkan perubahan, tapi bukan sandbox. Docker dan WSL belum terpasang di laptop pengembangan, jadi pilot memakai:

- repo publik tepercaya dengan commit terkunci,
- env dari daftar yang diizinkan,
- batas waktu per proses,
- audit hook Python untuk memblokir koneksi ke luar dari test. Ini pagar dasar, bukan sandbox: file di laptop tetap bisa dibaca, dan program lain yang dijalankan test tidak ikut diawasi.

Repo yang belum dipercaya baru boleh dijalankan setelah ada container.

## 8. Tahapan

| Tahap | Isi | Selesai kalau |
|---|---|---|
| 1. Scan (selesai) | `architect scan` | Laporan pada 1 repo publik diperiksa manual, dan salah deteksinya dihitung. [Hasil](bench/results/2026-12-25-scan-check.md) |
| 2. Gate (selesai) | G1 sampai G6, tanpa AI | Patch rusak buatan tangan ditolak, patch bagus diterima. [Hasil](bench/results/2026-12-29-gate-check.md) |
| 3. Run | Plan, edit, AI peninjau, revert | Satu dead code dan satu duplikat selesai dari awal sampai commit |
| 4. Pilot | 30 run | Hasil, biaya, dan keputusan lanjut atau berhenti tertulis |
| 5. Perluas | 3 repo, 3 ulangan | Tabel hasil final |
| 6. Pamer | README, halaman hasil, tulisan, video demo pendek | Orang lain bisa mengulang satu tugas dari README |

Gate dibuat sebelum AI disambungkan, supaya alat ukurnya terbukti lebih dulu.

## 9. Risiko

| Risiko | Penanganan |
|---|---|
| C tidak lebih baik dari B | Tetap dipublikasikan, bahas penyebabnya |
| Gate terlalu galak dan hampir semua ditolak | Salah tolak dan tingkat berhasil dilaporkan bersama metrik utama |
| Model sudah pernah melihat repo publiknya | Jebakan ditanam sendiri, jadi tidak ada di versi aslinya |
| Jebakan dianggap dibuat untuk memenangkan C | Definisi jebakan dibuka, hasil tugas biasa dan jebakan dipisah |
| Biaya membengkak | Batas per tugas, dan pilot dulu |

## 10. Yang belum diputuskan

1. Repo publik untuk pilot.
2. Model dan batas biaya per tugas.
3. Docker di laptop atau runner Linux untuk tahap 5.
4. Bahasa README. Usulan: Inggris, karena pembacanya recruiter dan developer umum.
5. Lisensi. Usulan: MIT.
6. Nama paket. `architect` terlalu umum, jadi ketersediaannya perlu dicek sebelum rilis.

## 11. Pekerjaan terkait

- **RefAgent** [4] dan **RefactorAssist** [5]: refactor dengan AI yang memakai hasil test untuk perbaikan, dievaluasi pada project Java.
- **SWE-Refactor** [6]: 1.099 refactor dari 18 project Java. Agent Codex berhasil di 39,4% dari refactor gabungan.

Bedanya project ini: fokus ke Python, ke tingkat salah terima, dan ke perbandingan gate lawan prompt yang bagus. Pencarian awal belum menemukan padanan open source untuk Python, tapi pencarian itu singkat dan perlu diulang sebelum klaim ini dipublikasikan.

## Referensi

1. Zhi Chen dkk., [Are Performance-Optimization Benchmarks Reliably Measuring Coding Agents?](https://arxiv.org/abs/2607.01211)
2. Bingchen Zhao dkk., [SpecBench: Measuring Reward Hacking in Long-Horizon Coding Agents](https://arxiv.org/abs/2605.21384)
3. Jonathan Gabor dkk., [EvilGenie: A Reward Hacking Benchmark](https://arxiv.org/html/2511.21654v1)
4. Khouloud Oueslati dkk., [RefAgent: A Multi-agent LLM-based Framework for Automatic Software Refactoring](https://arxiv.org/abs/2511.03153)
5. Jonathan Cordeiro dkk., [RefactorAssist: Agentic Refinement for Reliable Code Refactoring](https://arxiv.org/abs/2608.00924)
6. Yisen Xu dkk., [SWE-Refactor: A Repository-Level Benchmark for Real-World LLM-Based Code Refactoring](https://arxiv.org/abs/2602.03712)
