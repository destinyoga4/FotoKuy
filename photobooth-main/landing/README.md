# FotoSkuy Landing Page

1. Salin `config.example.js` menjadi `config.js` lalu isi `SUPABASE_URL`, `ANON_KEY`, dan `SUPABASE_BUCKET`.
2. **Vercel / Netlify**: Import repo atau drag-and-drop folder `landing/` (set Root Directory ke `landing`, tanpa build command).
3. **GitHub Pages**: Push folder `landing/` ke branch/repo lalu aktifkan Pages pada folder `/landing` (atau root jika repo terpisah).
4. Pastikan URL deploy memakai **HTTPS** (wajib untuk Web Share API di HP) lalu masukkan domainnya ke `LANDING_BASE_URL` di `.env` aplikasi desktop.