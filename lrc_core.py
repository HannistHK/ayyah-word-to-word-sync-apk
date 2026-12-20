"""Core logic (no GUI): call the aligner API, convert its JSON to a word-by-word Arabic .lrc."""
import json
import re
from pathlib import Path

import requests

API_URL = "https://qud-technologies-quranic-universal-aligner.hf.space/api/v1/align/audio"
RE_TAG = "Word-by-Word Synced Recitation"

SURAH_NAMES = [
    "Al-Fatihah", "Al-Baqarah", "Ali 'Imran", "An-Nisa", "Al-Ma'idah", "Al-An'am",
    "Al-A'raf", "Al-Anfal", "At-Tawbah", "Yunus", "Hud", "Yusuf", "Ar-Ra'd",
    "Ibrahim", "Al-Hijr", "An-Nahl", "Al-Isra", "Al-Kahf", "Maryam", "Taha",
    "Al-Anbiya", "Al-Hajj", "Al-Mu'minun", "An-Nur", "Al-Furqan", "Ash-Shu'ara",
    "An-Naml", "Al-Qasas", "Al-'Ankabut", "Ar-Rum", "Luqman", "As-Sajdah",
    "Al-Ahzab", "Saba", "Fatir", "Ya-Sin", "As-Saffat", "Sad", "Az-Zumar",
    "Ghafir", "Fussilat", "Ash-Shuraa", "Az-Zukhruf", "Ad-Dukhan", "Al-Jathiyah",
    "Al-Ahqaf", "Muhammad", "Al-Fath", "Al-Hujurat", "Qaf", "Adh-Dhariyat",
    "At-Tur", "An-Najm", "Al-Qamar", "Ar-Rahman", "Al-Waqi'ah", "Al-Hadid",
    "Al-Mujadila", "Al-Hashr", "Al-Mumtahanah", "As-Saf", "Al-Jumu'ah",
    "Al-Munafiqun", "At-Taghabun", "At-Talaq", "At-Tahrim", "Al-Mulk", "Al-Qalam",
    "Al-Haqqah", "Al-Ma'arij", "Nuh", "Al-Jinn", "Al-Muzzammil", "Al-Muddaththir",
    "Al-Qiyamah", "Al-Insan", "Al-Mursalat", "An-Naba", "An-Nazi'at", "'Abasa",
    "At-Takwir", "Al-Infitar", "Al-Mutaffifin", "Al-Inshiqaq", "Al-Buruj",
    "At-Tariq", "Al-A'la", "Al-Ghashiyah", "Al-Fajr", "Al-Balad", "Ash-Shams",
    "Al-Layl", "Ad-Duhaa", "Ash-Sharh", "At-Tin", "Al-'Alaq", "Al-Qadr",
    "Al-Bayyinah", "Az-Zalzalah", "Al-'Adiyat", "Al-Qari'ah", "At-Takathur",
    "Al-'Asr", "Al-Humazah", "Al-Fil", "Quraysh", "Al-Ma'un", "Al-Kawthar",
    "Al-Kafirun", "An-Nasr", "Al-Masad", "Al-Ikhlas", "Al-Falaq", "An-Nas",
]

_MARKS = re.compile(r"[\u0640\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")


def fmt_ts(t):
    cs = int(round(float(t) * 100))
    return f"{cs // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def parse_ref(ref):
    s, a, w = (int(x) for x in str(ref).split(":"))
    return s, a, w


def estimate_times(tokens, t0, t1):
    """No per-word times from the API: split the segment by letter count."""
    weights = [max(len(_MARKS.sub("", t)), 1) + 1 for t in tokens]
    total, acc, out = float(sum(weights)), 0.0, []
    for w in weights:
        a = t0 + (t1 - t0) * acc / total
        acc += w
        out.append((a, t0 + (t1 - t0) * acc / total))
    return out


def api_words(seg, t0, t1):
    """Per-word [(key, start, end)] if the API response carries them, else None.
    Accepts [loc, start, end] lists or dicts; relative times are made absolute."""
    words = seg.get("words")
    if not words:
        return None
    out = []
    for item in words:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            loc, s, e = item[0], item[1], item[2]
        elif isinstance(item, dict):
            loc = item.get("location") or item.get("ref") or item.get("word")
            s = item.get("start", item.get("time_from"))
            e = item.get("end", item.get("time_to"))
        else:
            return None
        if loc is None or s is None or e is None:
            return None
        try:
            out.append((parse_ref(loc), float(s), float(e)))
        except (ValueError, TypeError):
            return None
    if t0 > 0.1 and max(e for _, _, e in out) <= (t1 - t0) + 0.05:
        out = [(k, s + t0, e + t0) for k, s, e in out]
    return out


def build_lrc(data, title=None, log=lambda m: None):
    segments = data["segments"] if isinstance(data, dict) else data
    blocks, span, estimated, merged = [], [], 0, 0

    for seg in segments:
        text = (seg.get("matched_text") or "").strip()
        if not text:
            log(f"Skipping segment {seg.get('segment')} (no text; error={seg.get('error')})")
            continue
        t0, t1 = float(seg["time_from"]), float(seg["time_to"])
        tokens = text.split()

        if seg.get("special_type") or not seg.get("ref_from"):
            blocks.append([([" ".join(tokens)], [(t0, t1)])])
            continue

        rf, rt = parse_ref(seg["ref_from"]), parse_ref(seg["ref_to"])
        span += [rf[:2], rt[:2]]
        aw = api_words(seg, t0, t1)
        if aw and len(aw) == len(tokens):
            keys, times = [k for k, _, _ in aw], [(s, e) for _, s, e in aw]
        else:
            if rf[:2] == rt[:2] and rt[2] - rf[2] + 1 == len(tokens):
                keys = [(rf[0], rf[1], w) for w in range(rf[2], rt[2] + 1)]
            else:
                keys = [(rf[0], rf[1], i + 1) for i in range(len(tokens))]
                if rf[:2] != rt[:2]:
                    merged += 1
            times = estimate_times(tokens, t0, t1)
            estimated += 1

        groups, cur_key, cur = [], None, None
        for tok, k, tm in zip(tokens, keys, times):
            if k[:2] != cur_key:
                cur_key, cur = k[:2], ([], [])
                groups.append(cur)
            cur[0].append(tok)
            cur[1].append(tm)
        blocks.append(groups)

    if not blocks:
        raise ValueError("No usable segments in the JSON.")

    if title is None:
        if span:
            (s1, a1), (s2, a2) = span[0], span[-1]
            n1 = SURAH_NAMES[s1 - 1]
            if s1 == s2:
                title = f"Surah {n1} ({s1}:{a1}{'' if a1 == a2 else '-' + str(a2)})"
            else:
                title = f"Surah {n1} ({s1}:{a1}) to Surah {SURAH_NAMES[s2 - 1]} ({s2}:{a2})"
        else:
            title = "Recitation"

    out = []
    for groups in blocks:
        for words, times in groups:
            out.append(f"[{fmt_ts(times[0][0])}] " + " ".join(
                f"<{fmt_ts(s)}> {w} <{fmt_ts(e)}>" for w, (s, e) in zip(words, times)))

    if estimated:
        log(f"NOTE: {estimated} segment(s) had no per-word times in the API response; "
            "word times were estimated inside each segment.")
    if merged:
        log(f"NOTE: {merged} segment(s) span more than one ayah and the API gave no word "
            "positions, so each was kept as one line.")
    return f"[ti: {title}]\n[re: {RE_TAG}]\n\n" + "\n".join(out) + "\n"


def call_aligner(audio_path, url=API_URL, token=None, log=lambda m: None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    log(f"Uploading {Path(audio_path).name} ... (long recitations can take several minutes)")
    with open(audio_path, "rb") as fh:
        r = requests.post(url, files={"audio": (Path(audio_path).name, fh)},
                          headers=headers, timeout=(30, 1800))
    if r.status_code >= 400:
        raise RuntimeError(f"API returned HTTP {r.status_code}: {r.text[:500]}")
    data = r.json()
    if isinstance(data, dict) and data.get("error") and not data.get("segments"):
        raise RuntimeError(f"API error: {data['error']}")
    if not (isinstance(data, list) or "segments" in data):
        raise RuntimeError(f"Unexpected API response: {str(data)[:500]}")
    return data


def save_json(data, path):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                          encoding="utf-8")


def save_lrc(text, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
