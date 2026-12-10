# VERIFICATION — ASTRAL AGE — Dawn of the Vesperglass Moth

Dokumentasi akhir fase 4, 10 Desember 2026. Angka dan hasil pemeriksaan mekanis di bawah berasal dari verifikasi yang sudah selesai sebelum sesi build3 berhenti karena upstream error, serta konfirmasi koordinator. Fase ini meninjau gambar secara langsung dan mencatat hasil tersebut; render, decode check, pengukuran, eksekusi `main.py`, dan regenerasi sheet tidak diulang.

## Artefak akhir dan angka terverifikasi

| Item | Hasil terverifikasi |
| --- | --- |
| Judul | ASTRAL AGE — Dawn of the Vesperglass Moth |
| `video.mp4`: durasi | 60.000000 dtk |
| `video.mp4`: dimensi | 1080 × 1920 |
| `video.mp4`: codec | H.264 + AAC stereo 44,1 kHz |
| `video.mp4`: ukuran | 31.397.891 byte (29,9 MiB) |
| `video.mp4`: SHA-256 | `c5eba4215b06bceb43289138c117298c38f435057196b731c65a34a01cf90051` |
| `keyframes.jpg`: format dan dimensi | JPEG, 1004 × 886 |
| `keyframes.jpg`: ukuran | 232.973 byte |
| `keyframes.jpg`: SHA-256 | `5ed96f7a8900c3919541e60a02681aefd9313604c704d9767fd6e79e4178c4bb` |
| Render penuh | 8 scene × 7,5 dtk; paintings `vesper-02`, termasuk perbaikan scene 0/2/6 |
| Waktu render penuh | Sekitar 13 menit; scene 4 paling lambat, 149,0 dtk wall |
| Peak RSS render | Gabungan sekitar 330 MiB per scene |
| Trial fase 1 | 72 frame, 0,3797 dtk/frame; estimasi 1440 frame: 546,8 dtk |

## Hasil pemeriksaan

| Pemeriksaan | Hasil yang sudah diperoleh |
| --- | --- |
| Decode video penuh | `ffmpeg -v error -xerror -threads 2 -i video.mp4 -f null -` selesai dengan exit 0. |
| `main.py`, run 1 | `python3 -P -s`, lingkungan bersih, cwd dan direktori output berbeda dari run 2; selesai dalam 0,0626 dtk, path output ter-print benar. |
| `main.py`, run 2 | `python3 -P -s`, lingkungan bersih, cwd dan direktori output berbeda dari run 1; selesai dalam 0,0540 dtk, path output ter-print benar. |
| Kesamaan output entrypoint | Kedua `entry.png` byte-identik dengan `keyframes.jpg`, dengan SHA-256 sheet yang tercantum di atas; ekstensi output tidak mengubah isi JPEG. |
| Regenerasi contact sheet | Koordinator mengulang `bash make_sheet.sh`; hasil byte-identik dengan `keyframes.jpg` pertama, dengan SHA-256 yang sama. |
| Produksi video | Render setiap scene melalui `render_video.py --render-scene --scene N`, lalu `--assemble`; hasil produksi menggunakan paintings `vesper-02`. |
| Tinjauan visual fase 4 | `keyframes.jpg` dan seluruh `still-0.png` sampai `still-7.png` dibuka sebagai gambar; penilaian langsung tercatat di bawah. |

Log render penuh berada di `/home/hatch/workspace/makefun/astral-age-sprint-v2-20261210/full-render.log`. Koordinator menjalankan render penuh dari kode Sol setelah sesi build2 mati SIGTERM; kode tidak diubah oleh koordinator. Estimasi trial merupakan hasil fase 1, sedangkan sekitar 13 menit merupakan waktu render penuh yang dilaporkan.

## Penilaian visual per still

Indeks berikut mengikuti nama file 0–7, yaitu panel pertama sampai kedelapan pada sheet. Penilaian ini berdasarkan gambar akhir yang dilihat langsung, dengan sheet sebagai pemeriksaan keterbacaan pada ukuran penyajian.

| Still | Penilaian langsung |
| --- | --- |
| `still-0.png` — pembukaan | Nacre membawa pecahan bintang di bawah siluet ngengat raksasa, dengan planet ungu dan judul yang jelas; skala makhluk, topeng, dan kontras cyan–magenta memberi pembukaan yang kuat. Sayap masih berupa bidang gelap yang luas, sehingga detail kaca belum terbaca pada beat ini meski garis tepinya terlihat. |
| `still-1.png` — SILENCE IN ORBIT | Potret dekat memperlihatkan topeng kaca bersegi, jahitan cyan–magenta, serta dua sarung tangan yang mengapit pecahan bintang; identitas Nacre dan pusat perhatian terbaca sangat jelas. Susunan tangan dan bahu yang hampir simetris membuat gesturnya terasa agak kaku. |
| `still-2.png` — cakram | Nacre tampak dari belakang di dalam cakram bercincin, dikelilingi busur magenta, garis cyan, dan kristal terapung; cincin serta kristalnya terbaca, tetapi interior masih gelap dan figur relatif kecil terhadap cakram. Ini panel paling lemah: permukaan cermin dan maksud sudut pandang dari atas belum segera jelas pada ukuran sheet. |
| `still-3.png` — WINGS IN THE DARK | Ngengat memenuhi bagian atas dengan panel kaca, pola belah ketupat, dan tubuh bercahaya yang jelas, sementara Nacre kecil di bawah memberi ukuran; ini salah satu panel terkuat untuk memperkenalkan companion. Detail Nacre dan bintang di tangannya menjadi sangat kecil pada sheet. |
| `still-4.png` — tongkat terangkat | Nacre mengangkat tongkat ke arah ngengat, dengan planet bercincin dan nebula magenta di belakang; garis tongkat dan arah lengan memberi variasi pose yang terbaca. Sayap kanan terpotong tepi gambar dan bagian bawah figur keluar bingkai, sehingga ruang komposisi terasa sempit. |
| `still-5.png` — A STAR REMEMBERS | Bintang di tangan Nacre kini berwarna hangat, sejalan dengan tubuh dan motif emas ngengat, sehingga perubahan menuju pemulihan terbaca kuat. Sayap bertumpuk dekat kepala dan bahu Nacre, membuat pemisahan kedua bentuk sedikit padat. |
| `still-6.png` — portal | Nacre membawa bintang hangat menuju celah diagonal teal, dengan ngengat di bagian atas dan kristal besar sebagai bingkai; kontur cyan figur serta garis cahaya membantu membaca hubungan keduanya. Massa teal portal masih mendominasi, sementara ngengat relatif kecil terhadap portal dan sebagian sayapnya tertutup kristal magenta kanan. |
| `still-7.png` — DAWN RETURNS | Nacre, bintang utuh, ngengat bermotif emas, dan planet membentuk penutup yang kuat; warna hangat mengikat figur dan companion dengan jelas. Komposisinya sangat dekat dengan pembukaan, sehingga memberi rasa kembali ke tempat awal sekaligus menyisakan sedikit pengulangan visual. |

Judul `ASTRAL AGE` dan keempat micro-caption — `SILENCE IN ORBIT`, `WINGS IN THE DARK`, `A STAR REMEMBERS`, serta `DAWN RETURNS` — terbaca pada sheet. Tidak terlihat frame hitam, glitch, atau teks debug pada delapan still yang ditinjau; pernyataan visual ini berlaku untuk sampel gambar tersebut.

Identitas karakter konsisten sepanjang panel pertama sampai kedelapan: tudung, jahitan cyan, panel jubah magenta, pengikat belah ketupat, dan tongkat tetap dikenali, dengan topeng muncul pada sudut depan. Ngengat juga konsisten pada panel tempat ia tampil, melalui kontur sayap, tubuh memanjang, dan pola panel/belah ketupat setelah terungkap; ia tidak tampil pada still 1 dan 2, sedangkan pembukaan sengaja memperlihatkan siluet gelapnya.

## Perbandingan versi

Terhadap v1, perubahan yang dicatat untuk v2 adalah karakter yang lebih besar, companion Vesperglass Moth, empat micro-caption di luar judul, serta palet yang bergeser mengikuti beat. Pada sheet akhir, potret dekat Nacre, panel kaca ngengat, dan perubahan aksen dingin menuju emas terlihat jelas; perbandingan v1 ini mengikuti catatan perubahan proyek, karena artefak v1 tidak ditinjau ulang pada fase ini.

Untuk preview fase 1, gambar `_render/preview-0.png`, `_render/preview-2.png`, dan `_render/preview-6.png` juga dilihat, bersama paintings `vesper-02` terkait untuk memahami revisi. Perubahannya merupakan penyempurnaan cahaya dan material dalam staging yang sama:

- **Scene 0:** tepi membran siluet ngengat mendapat rim cyan agar terpisah dari nebula; pembukaan tetap sengaja gelap, dan perbedaannya halus pada ukuran sheet.
- **Scene 2:** material interior cakram membawa pantulan nebula dan pita warna, sementara rim cahaya Nacre membantu memisahkan figur dari permukaan; cincin dan kristal terbaca, tetapi pusat gelap serta skala figur masih membatasi hasilnya.
- **Scene 6:** tepian celah portal mendapat cahaya teal dan kontur terang Nacre memperjelas siluet; keterpisahan bentuk membaik, tetapi portal dan kristal kanan masih lebih dominan daripada ngengat.

## Yang tidak sempat diperbaiki

- Scene 2 tetap membutuhkan pemisahan nilai terang–gelap yang lebih kuat dan penegasan perspektif cakram; ukuran Nacre pada sheet belum membantu pembacaan adegan ini.
- Scene 6 masih membutuhkan keseimbangan luas portal, posisi kristal kanan, dan keterlihatan ngengat agar perhatian lebih mudah mengikuti karakter dan companion.
- Bidang sayap gelap pada pembukaan belum menawarkan detail material sebanyak panel pengungkapan ngengat; framing scene 4 juga masih memotong sayap dan bagian bawah figur.
- Beberapa gestur terlihat kaku atau simetris pada still, dan komposisi penutup mengulang pembukaan dengan cukup dekat.
- `README.md` masih memuat bahasa tahap produksi yang menyebut video penuh dan sheet akan dibuat pada fase berikutnya. Artefak akhirnya sudah selesai sebagaimana dicatat di sini; pembaruan README berada di luar pekerjaan dokumentasi akhir ini.

## Jejak sesi Sol

| Tahap | ID sesi lengkap |
| --- | --- |
| Riset | `ses_da059141affeSoYEZ3f4eHQ3dV` |
| Build1 | `ses_da0316654ffeKg5pcBvKlUHR2S` |
| Build2 | `ses_da005457cffeXG8ZAwkYdp3Kc6` |
| Build3 | `ses_d9fe8e6d9ffeNSZaf1vBi8ZvjR` |

Sesi build3 berhenti karena upstream error setelah verifikasi mekanis selesai dan sebelum `VERIFICATION.md` ditulis. Dokumen ini melengkapi catatan akhir berdasarkan hasil yang diserahkan koordinator dan tinjauan visual fase 4.
