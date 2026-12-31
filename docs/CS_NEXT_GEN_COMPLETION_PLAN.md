# CS-NEXT-GEN — Peta Pengerjaan Aktif

> **Peta ini adalah satu-satunya sumber status pekerjaan aktif.** Perubahan status harus mengikuti bukti pada `main`, bukan perkiraan.
>
> Produk: CS-NEXT-GEN · Branch kerja: `main` · Terakhir dirapikan: 2026-12-31 (Asia/Jakarta)
> **Status keseluruhan: IN PROGRESS — acceptance BLOCKED — APK belum boleh dibuat.**

## 1. Ringkasan status

| ID | Area | Prioritas | Status saat ini | Pekerjaan berikutnya |
|---|---|---:|---|---|
| T0 | Baseline, arsitektur, konsistensi repo | P0 | PARTIAL | Tutup konflik arsitektur/dokumentasi dan audit sisa repo. |
| T1 | Workspace + Conversation | P0 | SOURCE/CI VERIFIED · DEVICE OPEN | Uji persistensi, migrasi, pemulihan setelah restart, dan alur Android nyata. |
| T2 | Runtime + agent orchestration | P0 | PARTIAL | Verifikasi provider/tool nyata, cancel/retry/recovery, serta Debian/PRoot di perangkat. |
| T3 | Research + Content Learning multimodal | P1 | PYTHON CI PASS · END-TO-END OPEN | Uji kualitas provider nyata dan inspeksi media yang dipicu dari Conversation. |
| T4 | Studio + editing profesional | P1 | **SOURCE CI PASS · MEDIA3 ADAPTER PARTIAL** | Lanjutkan staging aset Studio terautentikasi dan uji preview/export nyata; Concat tetap wajib dengan risiko ukuran terbuka. |
| T5 | Perencanaan konten, produksi, media, aset | P1/P2 | PARTIAL | Buktikan alur brief sampai hasil ekspor dengan aset dan provenance yang terlacak. |
| T6 | Render, QC, export, UX, performa, rilis | P1/P2/P3 | BLOCKED | Integrasi render/QC/export nyata dan tutup seluruh acceptance gate sebelum APK. |

**Arti status**
- **DONE** — unit implementasi selesai dan tercatat pada commit.
- **PASS** — validasi yang relevan lulus pada commit yang disebut.
- **PARTIAL** — baru sebagian lingkup yang terimplementasi/tervalidasi.
- **IN PROGRESS** — sedang dikerjakan sekarang.
- **FAIL** — validasi terakhir gagal; belum boleh dianggap selesai.
- **BLOCKED** — tertahan oleh dependency atau kegagalan yang belum diselesaikan.
- **NOT VERIFIED** — belum ada bukti yang memadai.

DONE tidak otomatis berarti PASS. Source/compile pass juga tidak otomatis berarti integrasi atau penerimaan perangkat lulus.

## 2. Antrean tugas aktif — urutan dependency

| Task ID | Status | Bukti terakhir | Langkah berikutnya |
|---|---|---|---|
| **T4.1** Studio timeline zoom/scroll + compile | **PASS — SOURCE CI** | [Android run #52875895778](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52875895778) pada commit perbaikan `a5e4fefa934243720074038abf5559daf983b1ab`: job `compile` sukses; langkah Kotlin compile + JVM unit tests selesai sukses. | Pertahankan bukti; device acceptance tetap terbuka. |
| **T4.2** Media3 adapter terbatas | **PARTIAL — PREVIEW PATH + SCOPED BRIDGE AUTH / ANDROID CI PENDING** | Rangkaian commit `0ad13f6`, `9679689`, `696af23`, `4bbc427`, `80f7852`, `a793937`, `a71e761`, `671d3fd`, `40c8bc3`, `c44cec1`, `9c03f7a`, `ccaecbe`, `3a8e226`, `1953d09`, `9aaf2d1`, `f7d3e63`, `ccae160`, `730524a`, `59c04ae`, `6e78df5`, `47ce8a1` membangun repository mapper dari composition/aset persisten, jalur Preview Media3 CompositionPlayer/PlayerView, endpoint bridge `/v1/studio/media/download` dengan query token yang dibatasi ke satu GET read-only route, fallback backend untuk fitur timeline yang tidak didukung, dan tes regresi. Python CI #52878320794 **PASS**; Android run #52878965639 **FAIL** pada fixture test JSON dan diperbaiki pada `47ce8a1592b5631d65c2881fa400ea34e06f78a8`. Run #52879767710 kemudian menemukan tiga test mapper gagal: `source_out_ms` null terbaca sebagai 0 dan salah dianggap trim tidak valid. Diperbaiki dengan pemeriksaan eksplisit `has/isNull` pada commit `403f5f95f75962483b6b67afcda226c0410ffcf9`; fixture null dan assertion diagnostic ditambahkan pada `a14e72e070a46f50718546fa546631adb4061984`. Android CI terbaru sedang berjalan. | Pastikan Android compile + JVM mapper tests lulus; setelah itu uji Media3 HTTP source, token, lifecycle, dan playback pada perangkat. Jangan menganggapnya renderer final atau editor Concat. |
| **T4.3** Pengurangan ukuran Concat | **SPIKE PASS / STRIPPED SIZE RISK OPEN** | [Run #52872367691](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872367691) berhasil. `libconcat_mobile.so`: 95,617,408 → 79,593,600 bytes setelah strip; ditambah `libc++_shared.so` 9,236,352 bytes, total native 88,829,952 bytes. Artefak ZIP 41,680,986 bytes. SHA-256 ZIP `3d9002a4d6b5e5e3e31ddc5e26d24dea6f20385dd99bff52aefaa88f6559ca13`; checksum file native lulus. | Spike ARM64 terbukti build dan strip; native pair 88.8 MB masih terlalu besar untuk base APK ringan. Review Concat diperbarui pada `docs/audit/CONCAT_ENGINE_ADOPTION_REVIEW.md`; target eksperimen selanjutnya adalah pemangkasan `concat-speech`/whisper dan `concat-vision`/ONNX dengan CI real export, atau pemuatan engine terpisah setelah jalur lisensi/hosting aman. |
| **T3.1** Kontrak payload referensi multimodal | PASS — PYTHON CI | [Python run #52872578037](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872578037), commit `7ac2893eb875da9a2cd21268395dc51e62c171a2`: 704 passed, 1 skipped. | Pertahankan sebagai milestone; lanjutkan uji kualitas semantik provider dan alur Android end-to-end. |

Antrean ini hanya memuat unit yang masih aktif atau menunggu bukti. Tugas yang selesai dipindahkan ke riwayat tugas selesai, bukan dihapus.

## 3. Rincian lingkup per area

### T0 — Baseline dan arsitektur (P0)
Audit kode, tes, workflow, dependency, dokumentasi, keamanan, dan konsistensi terhadap Product Constitution. Masih perlu audit menyeluruh, rekonsiliasi dokumen historis, serta verifikasi runtime Debian ARM64/PRoot dan perangkat.

### T1 — Workspace + Conversation (P0)
Workspace memiliki DNA dan Conversation persisten. Project bukan lapisan UI terpisah. Implementasi backend/unit dan sebagian validasi Android sudah ada. Migrasi/kompatibilitas data, isolasi Workspace, lampiran, navigasi, restart recovery, dan perilaku perangkat nyata belum seluruhnya diverifikasi.

### T2 — Runtime + agent orchestration (P0)
Integrasikan chat Android, eksekusi agent terbatasi, tool allowlist, job persisten, progress, cancellation, retry, recovery, provider routing, dan approval gate. Jalur inspeksi multimodal telah memiliki validasi Python; live provider, MCP server nyata, dan perilaku perangkat belum diverifikasi.

### T3 — Research + Content Learning (P1)
Research dan Content Learning adalah kemampuan backend, bukan halaman frontend. Pipeline inspeksi referensi dapat menangkap frame/audio, mengirim blok media ke provider yang mendukung, dan menolak secara fail-closed jika kapabilitas tidak terverifikasi. Kualitas analisis nyata, hak sumber, hasil pembelajaran reusable, dan integrasi Android masih terbuka.

### T4 — Studio + editing profesional (P1)
Studio tetap berada dalam konteks Workspace/Conversation. Import media terautentikasi, binding Conversation, riwayat chat bersama, operasi editing, pengaturan klip, rasio aspek, dan kontrol preview/render backend telah tersedia dalam berbagai tingkat implementasi. Timeline mendukung absolute clip drag, skala waktu bersama, zoom horizontal, dan scroll tersinkron. Media3 kini terhubung ke composition/aset persisten untuk subset preview yang didukung; fitur transisi, keyframe, transform, gain/fade, gaps/overlaps, overlays dan audio ducking tetap fallback ke backend. Android CI terbaru masih pending setelah perbaikan fixture. Ini bukan pengganti Concat atau editor final. Concat wajib menjadi subsistem editing yang diintegrasikan melalui adapter CS setelah kompatibilitas ARM64, ukuran, dependency, lisensi, dan performa dibuktikan. Multi-track compositing lengkap, masks, keyframes, efek lanjutan, color/image controls, monitor komposisi, render/QC/export, dan device acceptance masih belum selesai atau belum diverifikasi.

### T5 — Perencanaan, produksi, media, dan aset (P1/P2)
Brief interpretation, konsep, script/scene bila relevan, pencarian dan akuisisi media, metadata, provenance, asset library, produksi, retry, serta recovery. Modul dasar tersedia; alur produksi nyata dari brief sampai hasil ekspor dengan aset persisten dan hak sumber terverifikasi masih terbuka.

### T6 — QC, export, UX, performa, dan rilis (P1/P2/P3)
QC harus memeriksa file hasil nyata: stream, sinkronisasi, subtitle, dimensi, durasi, codec, dan integritas. Export harus menghasilkan artefak yang diverifikasi. UX, resource budget, instalasi dan runtime perangkat, serta Debian/PRoot harus divalidasi terpisah. **APK tetap dilarang sampai** `docs/audit/PRODUCT_ACCEPTANCE_GATE.md` berstatus ACCEPTED dengan bukti.

## 4. Aturan pembaruan langsung (wajib)

1. **Satu unit kecil selesai → perbarui peta saat itu juga, sebelum memulai unit berikutnya.** Berlaku untuk perubahan satu file, satu bug, satu test, satu integrasi, atau satu hasil validasi.
2. Update baris Task ID yang sama selama ruang lingkupnya sama. Jangan membuat task duplikat atau mengganti ID hanya karena ada commit baru.
3. Setiap catatan unit harus memuat: waktu, Task ID, status, commit SHA, file yang berubah, bukti tes/workflow/device, risiko tersisa, dan langkah berikutnya.
4. Jika implementasi selesai tetapi tes belum dijalankan, tandai DONE / VALIDATION PENDING — bukan PASS.
5. Jika tes gagal, tandai FAIL dan catat error aktual. Setelah perbaikan, simpan hasil gagal sebagai riwayat; ubah status aktif hanya setelah validasi ulang pada commit baru.
6. Jangan menulis ulang riwayat agar tampak berhasil. Workflow pending tetap pending; perangkat yang belum diuji tetap NOT VERIFIED.
7. Gunakan `main`, satu penulis untuk perubahan berurutan, commit kecil yang dapat dibatalkan, tanpa force-push. Jangan menjalankan penulisan file yang saling bertabrakan.
8. Setelah setiap unit, perbarui ringkasan status di bagian 1 bila status area berubah. Riwayat kronologis lengkap disimpan di [EXECUTION_HISTORY.md](audit/EXECUTION_HISTORY.md).
9. Jangan membuat APK sebelum acceptance gate lulus. Jangan menghentikan implementasi hanya karena peta sudah diperbarui.

### Format catatan setiap unit

```text
Waktu:
Task ID:
Perubahan/unit:
Status:
Commit:
File:
Validasi dan bukti:
Risiko/yang belum terverifikasi:
Langkah berikutnya:
```

## 5. Riwayat milestone terbaru

| Milestone | Hasil | Bukti |
|---|---|---|
| T3.1 — payload referensi multimodal | 704 passed, 1 skipped | [Python CI #52872578037](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872578037) |
| T1/T4 — Conversation-first Home + direct timeline drag | Android Kotlin/JVM CI pass untuk snapshot tersebut; bukan device acceptance | [Android CI #52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019) |
| T4.1 — Media3 1.4.1 + zoom/scroll | FAIL; error compile dicatat di antrean T4.1 | [Android CI #52874008963](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52874008963) |
| T4.3 — Concat strip experiment | Hasil belum dikonfirmasi pada checkpoint terakhir | [Concat run #52872367691](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872367691) |
| M0 — Peta dan arsip riwayat | Struktur peta sebelumnya dibuat; kini dirapikan menjadi ringkasan + antrean + aturan update atomik | Riwayat terdahulu ada di [EXECUTION_HISTORY.md](audit/EXECUTION_HISTORY.md) |

## 6. Checkpoint peta ini

- Waktu: 2026-12-31 (Asia/Jakarta)
- Perubahan: penyederhanaan struktur peta; pemisahan ringkasan, antrean aktif, rincian lingkup, aturan update langsung, dan milestone.
- Bukti: isi peta disusun dari status dan tautan workflow yang tercatat di dokumen sebelum pembaruan ini. Pembaruan dokumentasi ini bukan bukti bahwa task implementasi atau validasi telah lulus.
- Status: peta dirapikan; pekerjaan produk tetap IN PROGRESS dan acceptance BLOCKED.
- Langkah berikutnya: lanjutkan T4.1 dan catat setiap unit kecil langsung pada peta ini.


## 7. Catatan unit terbaru

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.1
Perubahan/unit: menambahkan import Modifier.width yang hilang pada StudioScreen.
Status: FIXED / VALIDATION PENDING.
Commit: a5e4fefa934243720074038abf5559daf983b1ab
File: android/app/src/main/java/com/contentstudio/app/ui/screens/studio/StudioScreen.kt
Validasi dan bukti: penyebab source-level teridentifikasi dari pemakaian Modifier.width pada baris 666 dan 694 tanpa import. CI baru belum dijalankan.
Risiko/yang belum terverifikasi: error unresolved it sebelumnya mungkin ikut hilang sebagai error turunan; harus dikonfirmasi oleh compiler.
Langkah berikutnya: jalankan Android source validation pada commit ini.
```


### Catatan unit — T4.3

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.3
Perubahan/unit: menyelesaikan pemeriksaan hasil build ARM64 Concat dan eksperimen strip.
Status: SPIKE PASS; SIZE RISK OPEN.
Commit sumber workflow: 96bc947e8a9c2a251972ef33f966edb637ed1f4d
File berubah: tidak ada perubahan source pada unit pemeriksaan ini.
Validasi dan bukti: workflow #52872367691 sukses; native lib 95,617,408 menjadi 79,593,600 bytes; checksum SHA-256 seluruh file native lulus; artefak 41,680,986 bytes.
Risiko/yang belum terverifikasi: ukuran library tetap besar; belum ada integrasi app, smoke test di perangkat Android, atau validasi lisensi/dependency end-to-end.
Langkah berikutnya: jangan bundel library ini ke APK sebelum ada strategi ukuran dan verifikasi runtime.
```


### Catatan unit — T4.1 validasi compile

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.1
Perubahan/unit: validasi ulang source Android setelah import Modifier.width ditambahkan.
Status: PASS — SOURCE CI.
Commit yang divalidasi: a5e4fefa934243720074038abf5559daf983b1ab.
File perubahan pada unit perbaikan: android/app/src/main/java/com/contentstudio/app/ui/screens/studio/StudioScreen.kt.
Validasi dan bukti: Android workflow #52875895778; job compile SUCCESS; langkah "Compile Kotlin and run JVM unit tests (no APK assembly)" SUCCESS.
Risiko/yang belum terverifikasi: belum ada uji perangkat fisik/emulator atau acceptance UI.
Langkah berikutnya: lanjutkan integrasi aset Media3.
```

### Catatan unit — T4.2 pemetaan komposisi persisten

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.2
Perubahan/unit: menambah adapter dari schema JSON composition + daftar aset Studio persisten ke Media3CompositionPlan, termasuk validasi jenis track/clip, asset ID, timing, dan URI lokal.
Status: IMPLEMENTED / VALIDATION PENDING; repository sekarang membaca composition + aset persisten dan menghasilkan Media3 plan. URL Media3 diarahkan ke endpoint bridge yang nyata `/v1/studio/media/download`; server mengizinkan query token hanya untuk GET read-only endpoint tersebut, bukan endpoint lain. Tombol Preview mencoba Media3 CompositionPlayer + PlayerView pada canvas, lalu fallback ke render backend bila komposisi di luar subset Media3.
Commit: 23e72f4493a12ec6a5ab8370130d4a60c446d7ee; fb332c73234c46021e4a79a13e9e33a1b25137a3; 8ebe9f6da4d038e80c8c266182210ca59f75606e; 4b82e99c593fb2f0b6987cd8cc1b70a5a6f21478; acbe33e45bd7905b7bc1141e547a6c7048154b04; 4e90287dacf4595a3dde3e2c0280efd9254863fb; d9c1b1c0bd6e7e748d2f2f9cc33532dd4353ab06.
File: android/app/src/main/java/com/contentstudio/app/runtime/media/Media3StudioCompositionMapper.kt; android/app/src/main/java/com/contentstudio/app/runtime/StudioRepository.kt; android/app/src/test/java/com/contentstudio/app/runtime/media/Media3TimelineMapperTest.kt.
Validasi dan bukti: tes mapping untuk video+audio, penolakan URL remote asing, penerimaan endpoint Studio loopback bertoken, dan penolakan track teks sudah ditambahkan. Run #52877150224 gagal pada nullable Uri.path dan diperbaiki pada commit `a7939374e8ecb04bd82ada596c954f63b392ceaa`; run #52877677657 queued saat checkpoint ini.
Risiko/yang belum terverifikasi: CompositionPlayer + PlayerView sudah dipasang di jalur Preview, tetapi belum terbukti di perangkat bahwa Media3 HTTP datasource dapat mengambil endpoint bertoken dan memutar seluruh media; perlu uji token exposure, refresh, route cleanup. Track gaps, overlaps, transitions, overlays, text/graphics dan fitur di luar subset tetap fallback ke backend. Media3 bukan renderer produksi universal.
Langkah berikutnya: pastikan CI lulus, lalu hubungkan mapper ke StudioScreen/CompositionPlayer/Transformer dengan fallback backend yang eksplisit.
```


### Catatan unit — T4.2 jalur preview Media3 pada Studio

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.2
Perubahan/unit: StudioRepository mengambil komposisi dan aset persisten, membuat URI unduh Studio yang memakai token bridge, lalu memetakan ke Media3CompositionPlan. Studio Preview mencoba CompositionPlayer + PlayerView pada canvas untuk subset timeline yang didukung; timeline yang tidak didukung tetap memakai backend render.
Status: IMPLEMENTED / CI PENDING.
Commit Android terbaru: 59c04ae1b88908883c1f8480ce7872c0408113c5; 730524add8de4d716390411115a09f07505b2393; 1498714d83075f40e6caa60d2024047823114f30; f7d3e6367959c766fc8add96e5f5a5214d794ec0; 1953d09c98856a357886c504501d6208595d1225; commit bridge/auth: a71e761e7983e8551f5142b49e1e23b1c999ddda; 671d3fdced1d4721cf42d0b5620cdbbc723c3cb3; 40c8bc374b89db0b52721e7660ced5fdfa832fe8; c44cec1d664e921fabc517054fa441cba80c1785; 9c03f7a04bf4c838d34417adc8b993d83acbebe6; ccaecbe8fcd1e382a70b49953ae16e0061a991d9; 3a8e2268521b6b6d2ee4baabc37a7d50c5702da6.
File: engine/bridge.py; tests/test_bridge.py; LinuxRuntimeManager.kt; StudioRepository.kt; Media3StudioCompositionMapper.kt; StudioScreen.kt; android/app/build.gradle.kts; Media3TimelineMapperTest.kt.
Validasi: #52877150224 dan #52877677657 menangkap dua error compile (nullable Uri.path dan parameter runtime belum dikirim); keduanya diperbaiki. Run Android #52878289741 berjalan setelah perbaikan parameter canvas dan URL helper. Python #52878320794 **SUCCESS** setelah koreksi fixture; seluruh Python unit tests lulus.
Risiko: playback nyata, lifecycle saat route/session berganti, dan performa device belum diuji. Mapper juga sudah disesuaikan dengan schema aktual `source_in_ms`/`source_out_ms`, menolak transisi, keyframe, transform, gain/fade, dan ducking yang belum didukung, serta menghormati track disabled; ini menjaga fallback backend agar tidak menghasilkan preview yang salah. Token query hanya diterima pada satu endpoint read-only; server tidak mencatat URL request. Export final tetap backend/Concat sesuai batas dukungan.
Langkah berikutnya: pastikan Android CI pass, uji playback pada perangkat, lalu lanjutkan adapter Concat ARM64 dan pruning native dependency.
```


### Catatan unit — T4.2 kontrak autentikasi media bridge

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.2
Perubahan/unit: ditemukan URL lama yang tidak cocok dengan endpoint unduh aset pada bridge. Jalur Media3 diganti ke /v1/studio/media/download?studio_id=...&asset_id=...; token query dibatasi hanya untuk GET endpoint read-only ini. Semua endpoint lain tetap wajib Authorization Bearer header. Log request bridge tidak merekam URL.
Status: IMPLEMENTED / VALIDATION PENDING.
Commit: a71e761e7983e8551f5142b49e1e23b1c999ddda; 671d3fdced1d4721cf42d0b5620cdbbc723c3cb3; 40c8bc374b89db0b52721e7660ced5fdfa832fe8; c44cec1d664e921fabc517054fa441cba80c1785; 9c03f7a04bf4c838d34417adc8b993d83acbebe6; ccaecbe8fcd1e382a70b49953ae16e0061a991d9.
File: engine/bridge.py; tests/test_bridge.py; LinuxRuntimeManager.kt; StudioRepository.kt; Media3StudioCompositionMapper.kt; Media3TimelineMapperTest.kt.
Validasi: tes Python baru memastikan query token sah hanya membuka endpoint Studio media, token salah ditolak, dan query token tidak dapat dipakai ke /v1/health. Python CI #52878081772 sedang berjalan. Android CI #52878158047 sedang berjalan.
Risiko: belum diuji langsung di perangkat Android/Media3 HTTP datasource.
Langkah berikutnya: periksa kedua CI; jika lulus, lanjutkan pengurangan ukuran Concat native dan adapter editor.
```


### Koreksi validasi — test fixture unduh media Studio

```text
Task ID: T4.2
Status: FIXED / REVALIDATION RUNNING.
Run gagal: Python #52878081772, hanya test_studio_media_download_accepts_query_token_only_on_scoped_read_route; fixture menyatakan size_bytes=11 sedangkan payload "studio-media" berukuran 12 byte.
Perbaikan: commit 3f326585e7a53f8339b1ee58e3d5e19ba2e7905e mengubah fixture menjadi 12 byte.
Validasi ulang: Python #52878320794.
Tidak ada perubahan pada perilaku produksi dari koreksi fixture.
```


### Hasil validasi — bridge media query token

```text
Task ID: T4.2
Run: Python validation #52878320794.
Status: PASS.
Evidence: source compile sukses; bridge JavaScript/media auth policy sukses; seluruh Python unit tests sukses, termasuk query token hanya untuk GET /v1/studio/media/download, penolakan token salah, dan penolakan pemakaian token query pada /v1/health.
Residual: Android Media3 compile dan playback perangkat belum dinyatakan lulus.
```


### Koreksi mapper Media3 — kesesuaian dengan schema editing aktual

```text
Task ID: T4.2
Perubahan: sumber trim memakai source_in_ms/source_out_ms dari engine.editing.py (bukan hanya nama field lama); track disabled dihormati; transisi, keyframe, transform non-default, gain/fade, rentang sumber yang tidak identik, dan ducking diarahkan ke backend fallback.
Tes: trim source_in_ms; fallback transisi; fallback transform; URI authenticated.
Status: IMPLEMENTED / VALIDATION PENDING.
Commit: f7d3e6367959c766fc8add96e5f5a5214d794ec0; ccae160f4b0fe129e1177834eda045e067364c23; 730524add8de4d716390411115a09f07505b2393; 59c04ae1b88908883c1f8480ce7872c0408113c5.
Risiko: CI run #52878802967; perangkat Android belum diuji.
```


### Catatan unit — T4.3 ukuran native Concat setelah strip

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.3
Perubahan/unit: merekonsiliasi bukti ukuran strip terbaru pada review Concat dan peta aktif.
Status: BASELINE SPIKE PASS / LIGHTWEIGHT TRIM EXPERIMENT RUNNING.
Run: #52872367691.
Bukti: libconcat_mobile.so 79,593,600 bytes; libc++_shared.so 9,236,352 bytes; total 88,829,952 bytes; ZIP 41,680,986 bytes; SHA256 3d9002a4d6b5e5e3e31ddc5e26d24dea6f20385dd99bff52aefaa88f6559ca13.
Commit review: 2f65e4402a1d69091dba511a88127fd11b918c70.
Risiko: native pair masih besar untuk base APK; whisper.cpp dan ONNX Runtime merupakan target pruning yang teridentifikasi dari dependency graph. Belum ada trimmed build atau device benchmark.
Eksperimen pinned CS-only profile dimulai pada commit `7947c855b899b34c046e5ba5a5f50f45162d6c6f`; workflow awal gagal sebelum job karena YAML anchor terpotong, diperbaiki pada `5fa0db1c98ac4f78a80ac7a8b5193a1d2b3bc83f`. Run #52881020525 sedang membangun profile yang mengeluarkan whisper.cpp lokal, mempertahankan API Transcriber kompatibel dan mendelegasikan transkripsi ke backend CS. Python validation #52880883355 PASS.
```


### Koreksi validasi — konstruksi fixture test Media3

```text
Task ID: T4.2
Run gagal: Android #52878965639.
Temuan: dua fixture JSON untuk tes fallback transisi/transform tidak seimbang tanda kurung sehingga Kotlin test source gagal dikompilasi.
Perbaikan: fixture dibangun bertahap (clip → track → composition) pada commit 47ce8a1592b5631d65c2881fa400ea34e06f78a8.
Status: FIXED / REVALIDATION PASS (#52880342668).
Validasi ulang: Android #52879433798.
Risiko: CI masih berjalan; playback fisik belum diverifikasi.
```


### Catatan unit — T4.2 fallback saat Media3 runtime gagal

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.2
Perubahan/unit: Preview Studio kini menangani kegagalan runtime Media3 (inisialisasi, prepare, atau pemutaran awal) dengan menutup runtime yang gagal lalu menjalankan backend preview. Runtime preview sebelumnya dilepas sebelum preview baru dimulai.
Status: IMPLEMENTED / ANDROID SOURCE VALIDATION PENDING.
Commit: a93e1c585fdc3d0b62e63af659da892db39e4c63.
File: android/app/src/main/java/com/contentstudio/app/ui/screens/studio/StudioScreen.kt.
Validasi dan bukti: perubahan telah dikomit ke main; Android source validation otomatis dipicu oleh push. Run spesifik dan hasil compile/JVM belum dikonfirmasi.
Risiko/yang belum terverifikasi: belum ada uji fisik Media3 playback, pergantian route/session, dan keberhasilan fallback backend pada perangkat. Exception yang terjadi setelah playback mulai masih perlu dipantau melalui Player.Listener.
Langkah berikutnya: verifikasi Android CI commit ini; lanjutkan penanganan lifecycle Player.Listener dan smoke test pada API 33/Snapdragon 870.
```


### Catatan unit — T4.3 perbaikan kegagalan unit test URI Media3

```text
Waktu: 2026-12-31 (Asia/Jakarta)
Task ID: T4.3
Temuan: 3 dari 193 JVM tests gagal pada Media3StudioCompositionMapper. Akar masalah: mapper memakai android.net.Uri, yang merupakan framework stub pada local JVM tests sehingga parsing gagal dan menyebabkan URI valid ditolak serta alasan fallback transisi tidak tercapai.
Perbaikan: ganti parsing ke java.net.URI dan validasi query dengan URLDecoder; tetap membatasi file/content URI serta endpoint HTTP loopback 127.0.0.1:18950, path persis, tanpa user-info/fragment, dan satu nilai non-kosong untuk studio_id, asset_id, access_token.
Status: FIX COMMITTED / CI PENDING.
Commit: 17a51f0bb0cf2c0de0455696efe0f3861ec81be7.
File: android/app/src/main/java/com/contentstudio/app/runtime/media/Media3StudioCompositionMapper.kt.
Validasi sebelumnya: Android compile berhasil mencapai task test; 193 tests berjalan, 3 gagal. Ketiganya terkait parser URI yang sama. Hasil setelah perbaikan belum tersedia.
Langkah berikutnya: verifikasi ulang 193 JVM tests, lalu lanjutkan coverage lifecycle/runtime dan integrasi editor.
```


### Koreksi validasi — null source_out_ms

```text
Task ID: T4.2
Run gagal: Android #52879767710; 193 JVM tests, 3 Media3 mapper tests failed.
Temuan: schema komposisi mengizinkan source_out_ms null. Android JSONObject.optLong pada nilai null dapat menghasilkan 0, sehingga clip valid salah ditolak sebelum evaluasi transisi/transform.
Perbaikan: source_out_ms kini dianggap tidak ditentukan bila key hilang atau JSON null; hanya angka non-null yang divalidasi terhadap source_in_ms + duration_ms. Test fixtures kini secara eksplisit mengirim JSON null dan assertion menampilkan alasan mapper bila gagal.
Commit: 403f5f95f75962483b6b67afcda226c0410ffcf9; a14e72e070a46f50718546fa546631adb4061984.
Status: FIXED / REVALIDATION PENDING.
```


### Hasil validasi — Media3 mapper + preview source

```text
Task ID: T4.2
Android run: #52880342668 — SUCCESS.
Evidence: Kotlin compile PASS; JVM unit tests 193/193 PASS, termasuk mapper persisted assets, source_out_ms null, token endpoint, transisi fallback dan transform fallback.
Python bridge run: #52878320794 — SUCCESS; scoped query-token route tests pass.
Status: SOURCE VALIDATION PASS.
Belum: physical-device playback, token exposure/refresh, lifecycle and performance.
```

### Unit T4.3 — eksperimen Concat mobile profile

```text
Task ID: T4.3
Perubahan: menambah scripts/prepare_concat_mobile_lite.py dan native/concat-lite/transcribe_stub.rs. Workflow Concat memodifikasi checkout upstream yang dipin, menjadikan whisper-rs optional, mengaktifkan stub kompatibel API untuk Android, dan memverifikasi dependency tree tidak menarik whisper-rs. Transkripsi lokal sengaja tidak dikompilasi; CS backend tetap pemilik transkripsi/Content Learning.
Status: EXPERIMENT RUNNING.
Workflow: #52881020525; commit workflow 5fa0db1c98ac4f78a80ac7a8b5193a1d2b3bc83f.
Python validation: #52880883355 PASS.
Risiko: belum ada bukti build Rust ARM64 atau pengurangan ukuran; fitur Transcriber lokal di Concat tidak tersedia pada profil CS mobile.
Langkah berikutnya: perbaiki patch compile errors bila ada, ukur .so hasil strip, dan jalankan export smoke test sebelum mengadopsi profil.
```
