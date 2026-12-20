# Quran Aligner → LRC

Audio → Quranic Universal Aligner API → `<name>.json` + word-by-word Arabic `<name>.lrc`.

## Desktop
    pip install requests
    python quran_aligner_lrc.py

## Android APK (built in the cloud, no local Android SDK needed)
1. Create a new GitHub repo and push this whole folder (keep `.github/workflows/`).
2. Repo → Actions → "Build APK" → Run workflow (first build takes ~20–40 min).
3. Download the `QuranAlignerLRC-apk` artifact, unzip, install the .apk on your phone
   (allow "install unknown apps").

Or locally on Linux/WSL: `pip install buildozer "cython<3"` then `buildozer -v android debug`
(APK appears in `bin/`).

On the phone, files are saved to `Download/QuranAligner/` (falls back to app storage).
