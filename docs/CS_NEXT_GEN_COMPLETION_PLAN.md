# CS-NEXT-GEN — Peta Konsep & Penyelesaian

**Satu-satunya peta kerja aktif.** Branch: `main` · Acuan kode: HEAD saat peta diperbarui · APK belum dibuat.

## 1. Kenapa belum selesai

1. **Pengerjaan terpecah menjadi banyak spike dan perbaikan lokal.** Lulus compile/unit test sering dicatat, tetapi alur produk utuh belum dibuktikan.
2. **Integrasi inti ditunda.** Concat baru sampai eksperimen build ARM64 dan profil ringan; belum menjadi engine yang dipakai Studio. Pohon kode hanya menunjukkan `native/concat-lite` dan stub transkripsi, bukan integrasi penuh `concat-mobile`/Editor API.
3. **Fokus editing tersedot ke adapter Media3.** Media3 hanya preview terbatas/fallback; ia bukan pengganti engine editing Concat. Memperluasnya sebelum Concat terpasang membuat jalur ganda.
4. **Runtime agent belum diputuskan sampai implementasi.** Dokumen keputusan Rust menyatakan arsitektur disetujui tetapi implementasi belum dimulai. Penggantian Cybara dan lifecycle agent belum terbukti end-to-end.
5. **Bukti validasi tidak setara dengan kesiapan produk.** Android source/JVM CI terbaru yang tercatat PASS pada SHA `a14e72e`; itu bukan bukti instalasi, runtime, playback, editing atau export pada perangkat.
6. **Peta sebelumnya terlalu rinci dan mengarahkan pekerjaan ke pencatatan/validasi berulang.** Status dan langkah berikutnya tersebar di banyak dokumen. Ini memperlambat eksekusi dan membuat fokus integrasi mudah hilang.

## 2. Konsep produk yang tidak boleh berubah

CS-NEXT-GEN adalah **studio produksi konten umum** berbasis Android, bukan wizard kaku.

- **Workspace** menyimpan DNA, referensi, pengetahuan, aset, provenance, dan hasil.
- **Conversation** adalah ruang kerja utama pengguna dengan AI; Project bukan konsep UI terpisah.
- **AI/Agent Orchestrator milik CS** mengelola provider, tool/MCP, izin, biaya, job, cancel/retry, persistensi dan recovery. Cybara diganti; tidak boleh ada fallback berbayar diam-diam.
- **Research dan Content Learning adalah backend**, dipanggil sesuai kebutuhan Conversation; bukan halaman/destinasi terpisah. Analisis referensi harus multimodal.
- **Studio** adalah permukaan kerja visual yang terhubung ke Workspace/Conversation. Gunakan Concat sebagai subsistem editing Rust/native melalui adapter milik CS; jangan mengambil alih shell atau domain CS.
- Alur produksi fleksibel: brief → riset/pembelajaran → konsep → aset → produksi/editing → QC → export hanya bila relevan. Tidak memaksa script, narasi, subtitle, musik atau scene.
- UI native Android, mobile-first, ringkas dan profesional. Fondasi implementasi dari CS APK v2; desain layar CS-NEXT-GEN saat ini bukan acuan final.

## 3. Peta pekerjaan tunggal

| Urutan | Pekerjaan | Status faktual | Hasil yang wajib ada |
|---|---|---|---|
| **1 — SEGERA** | **Integrasi Concat ke Studio** | **PROSES — PRASYARAT SAJA**: validasi spike kini terpicu saat file integrasi berubah; JNA UniFFI ditambahkan. Native bridge/engine belum dimuat aplikasi; `concat-lite` masih stub | Pin upstream; build Rust ARM64; UniFFI/bridge; adapter CS untuk project/timeline/media; preview Surface; operasi edit; render/export native; pastikan `isFake == false`; ukur ukuran, memori, performa dan kompatibilitas Android 13. Media3 hanya fallback sementara. |
| 2 | Workspace + Conversation + UI CS v2 | **PARTIAL / BELUM DITERIMA** | Fondasi native CS v2 terpakai; satu Conversation persisten per Workspace; chat terbaca dan terhubung ke Studio; navigasi dan desain final konsisten. |
| 3 | Agent runtime pengganti Cybara | **PARTIAL / MIGRASI RUST BELUM DIMULAI** | Satu orchestrator CS; provider routing; MCP/tool allowlist; approval; job persisten; streaming; cancel/retry/recovery; tanpa silent paid fallback. |
| 4 | Research + Content Learning + media | **PARTIAL** — sebagian kontrak/backend dan 704 tes Python pernah PASS | Discovery dan analisis multimodal nyata; hasil, sumber, hak, dan provenance tersimpan serta dapat dipakai ulang dari Conversation. |
| 5 | Produksi end-to-end | **BELUM TERBUKTI** | Brief sampai aset, editing Concat, render, QC file nyata, export dan checksum berjalan sebagai satu alur; tahapan opsional sesuai deliverable. |
| 6 | Kesiapan perangkat dan rilis | **BLOCKED / BELUM DITERIMA** | Fresh install, setup runtime, provider, Conversation, editing, export, restart/recovery, UX, resource dan keamanan lulus pada Android ARM64 target. Baru setelah itu build APK final. |

## 4. Aturan eksekusi

- **Mulai dari Urutan 1 sekarang. Jangan mengulang audit menyeluruh atau menunda Concat.**
- Jangan membuat spike/prototipe kedua jika dapat langsung mengintegrasikan engine yang dipilih. Jika ada blocker, kerjakan adapter atau solusi teknis yang mengisolasi blocker sambil menjaga integrasi bergerak.
- Media3 tidak boleh berkembang menjadi editor tandingan; pertahankan hanya fallback yang diperlukan.
- Satu baris per pekerjaan. Perbarui status dan bukti pada baris yang sama setelah ada perubahan nyata; jangan membuat peta/daftar paralel.
- Status hanya **BELUM**, **PROSES**, **SEBAGIAN**, **LULUS**. LULUS memerlukan bukti fungsi dan validasi yang sesuai; compile saja tidak cukup.
- Catat commit, tautan CI, dan hasil perangkat langsung di baris terkait. Jangan menulis riwayat naratif panjang.
- Jangan build APK final sebelum Urutan 1–5 terintegrasi dan acceptance perangkat pada Urutan 6 terpenuhi.
- Dokumen audit lama hanya referensi teknis/historis; tidak menjadi antrean atau sumber status kedua. Jika bertentangan dengan peta ini atau Product Constitution, ikuti keputusan produk terbaru dan kode yang terbukti.

## 5. Checkpoint awal peta baru

- Repo: `vinzhy80/CS-NEXT-GEN`, branch `main`.
- HEAD saat pemeriksaan: `f81caecfa65d50ce47d8853b3ffc448c623289cc`.
- Android source validation: run [#52880342668](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52880342668) **SUCCESS** pada SHA `a14e72e070a46f50718546fa546631adb4061984`; hasil ini hanya compile + JVM unit test, bukan device acceptance.
- Concat: workflow eksperimen ARM64/profil ringan tersedia; belum ada adapter/editor Concat yang terintegrasi ke Studio.
- Perubahan awal integrasi: `cdf30d8` (trigger validasi mencakup script/profil/Android source), `55ef567` (runtime JNA UniFFI), dan `0dcde94` (satu build Concat aktif per branch agar build mahal tidak bertumpuk). Ini belum merupakan integrasi engine.
- Berikutnya: siapkan build pinned Concat + generate UniFFI bindings + native libraries ke source set CS, lalu buat CS-owned adapter yang menolak fake engine.
