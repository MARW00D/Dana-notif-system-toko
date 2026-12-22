from dataclasses import dataclass
import re
from typing import Optional


# Kata kunci yang menandakan promo sampah / OTP / transaksi keluar / gagal (harus ditolak)
REJECT_KEYWORDS = (
    "promo",
    "diskon",
    "cashback",
    "voucher",
    "gratis",
    "menangkan",
    "hadiah",
    "klaim",
    "kupon",
    "undi",
    "borong",
    "serbu",
    "flash sale",
    "hemat hingga",
    "potongan",
    "dapatkan",
    "jangan lewatkan",
    "khusus buat kamu",
    "buruan",
    "berhasil membayar",
    "pembayaran ke ",
    "kamu mengirim",
    "kirim uang berhasil",
    "berhasil kirim",
    "telah dikirim ke",
    "transfer ke ",
    "tarik saldo",
    "tarik tunai",
    "pembelian berhasil",
    "bayar tagihan",
    "dibatalkan",
    "gagal",
    "kadaluarsa",
    "expired",
    "menunggu pembayaran",
    "kode otp",
    "jangan berikan",
)

# Kata kunci yang menandakan uang masuk di DANA (QRIS, transfer sesama DANA, maupun top up / transfer bank)
INCOMING_KEYWORDS = (
    # QRIS
    "pembayaran qris",
    "qris berhasil",
    "qris diterima",
    "transaksi qris",
    # Terima uang / transfer masuk
    "kamu menerima",
    "anda menerima",
    "menerima rp",
    "menerima pembayaran",
    "berhasil terima",
    "terima uang",
    "terima rp",
    "uang masuk",
    "dana masuk",
    "saldo masuk",
    "saldo bertambah",
    "telah diterima",
    "sudah diterima",
    "diterima dari",
    "berhasil diterima",
    "pembayaran masuk",
    "pembayaran diterima",
    "transfer masuk",
    "transferan",
    "diterima sebesar",
    "masuk ke saldo",
    "received rp",
    "payment received",
    # Top up / transfer dari bank ke DANA
    "berhasil top up",
    "top up saldo",
    "top up berhasil",
    "top up rp",
    "berhasil isi saldo",
    "isi saldo berhasil",
    "isi saldo rp",
)

# Regex nominal Rupiah:
# Mendukung: Rp15.000 | Rp 15.000 | Rp 15.000,00 | Rp15,000 | IDR 1.250.000 | Rp 500
AMOUNT_PATTERN = re.compile(
    r"(?:rp\.?|idr)\s*([0-9]{1,3}(?:[.,][0-9]{3})+|[0-9]+)(?:[.,]([0-9]{2}))?(?![0-9])",
    re.IGNORECASE,
)

# Regex pengirim opsional: "... dari BUDI SANTOSO ..." (berhenti sebelum tanda baca / emoji)
SENDER_PATTERN = re.compile(
    r"\bdari\s+([A-Za-z0-9@_\- ]{2,40}?)(?=\s+(?:sebesar|melalui|via|pada|dengan|ke|senilai|untuk|berhasil|rp\.?|idr)\b|[^A-Za-z0-9@_\- ]|$)",
    re.IGNORECASE,
)


@dataclass
class ParseResult:
    matched: bool
    amount: Optional[int] = None
    sender: Optional[str] = None
    reason: str = ""


def extract_amount(text: str) -> Optional[int]:
    """Ekstrak nominal Rupiah (integer) dari teks notifikasi DANA."""
    match = AMOUNT_PATTERN.search(text)
    if not match:
        return None

    raw_int = match.group(1)
    # Hapus pemisah ribuan (. atau ,)
    digits = re.sub(r"[.,]", "", raw_int)
    if not digits.isdigit():
        return None

    amount = int(digits)
    if amount <= 0 or amount > 999_999_999:
        return None
    return amount


def extract_sender(text: str) -> Optional[str]:
    """Ekstrak nama pengirim opsional dari teks notifikasi."""
    match = SENDER_PATTERN.search(text)
    if not match:
        return None
    sender = " ".join(match.group(1).strip().split())
    if not sender:
        return None
    # Abaikan kata generik yang bukan nama orang
    if sender.lower() in {"qris", "dana", "saldo", "saldo dana", "aplikasi dana"}:
        return None
    return sender


def parse_dana_notification(
    title: str,
    text: str,
    app_package: str = "",
    allowed_packages: Optional[set[str]] = None,
    strict_package: bool = False,
) -> ParseResult:
    """
    Validasi dan parse notifikasi DANA (Personal maupun DANA Bisnis).
    Mengembalikan ParseResult(matched, amount, sender, reason).
    """
    pkg = (app_package or "").strip().lower()
    if strict_package and allowed_packages and pkg and pkg not in allowed_packages:
        return ParseResult(matched=False, reason=f"package_ignored:{pkg}")

    combined = f"{title or ''} {text or ''}".strip()
    if not combined:
        return ParseResult(matched=False, reason="empty_notification")

    lowered = combined.lower()

    # 1. Tolak promo, OTP, atau transaksi keluar
    for bad in REJECT_KEYWORDS:
        if bad in lowered:
            return ParseResult(matched=False, reason=f"rejected_keyword:{bad}")

    # 2. Pastikan ada nominal Rupiah yang valid
    amount = extract_amount(combined)
    if amount is None:
        return ParseResult(matched=False, reason="no_amount_found")

    # 3. Pastikan ada indikasi pembayaran/uang masuk
    has_incoming = any(kw in lowered for kw in INCOMING_KEYWORDS)
    if not has_incoming:
        return ParseResult(matched=False, amount=amount, reason="no_incoming_keyword")

    sender = extract_sender(combined)
    return ParseResult(matched=True, amount=amount, sender=sender, reason="ok")


UNITS = [
    "",
    "satu",
    "dua",
    "tiga",
    "empat",
    "lima",
    "enam",
    "tujuh",
    "delapan",
    "sembilan",
]


def _under_thousand(n: int) -> list[str]:
    tokens: list[str] = []
    if n >= 100:
        hundreds = n // 100
        if hundreds == 1:
            tokens.append("seratus")
        else:
            tokens.extend([UNITS[hundreds], "ratus"])
        n %= 100

    if n >= 20:
        tens = n // 10
        tokens.extend([UNITS[tens], "puluh"])
        n %= 10
        if n > 0:
            tokens.append(UNITS[n])
    elif n >= 12:
        tokens.extend([UNITS[n - 10], "belas"])
    elif n == 11:
        tokens.append("sebelas")
    elif n == 10:
        tokens.append("sepuluh")
    elif n > 0:
        tokens.append(UNITS[n])

    return tokens


def terbilang_tokens(amount: int) -> list[str]:
    """
    Konversi nominal Rupiah (1 .. 999_999_999) menjadi urutan token audio soundbox.
    Contoh: 25000 -> ["dua", "puluh", "lima", "ribu"]
    """
    if amount <= 0:
        return ["nol"]
    if amount > 999_999_999:
        amount = 999_999_999

    tokens: list[str] = []

    millions = amount // 1_000_000
    rem = amount % 1_000_000
    if millions > 0:
        tokens.extend(_under_thousand(millions))
        tokens.append("juta")

    thousands = rem // 1_000
    rem %= 1_000
    if thousands > 0:
        if thousands == 1:
            tokens.append("seribu")
        else:
            tokens.extend(_under_thousand(thousands))
            tokens.append("ribu")

    if rem > 0:
        tokens.extend(_under_thousand(rem))

    return tokens


def build_speech_clips(amount: int) -> list[str]:
    """Susun daftar nama file klip audio lengkap untuk satu pengumuman QRIS."""
    clips = ["chime.wav", "intro.mp3"]
    for tok in terbilang_tokens(amount):
        clips.append(f"{tok}.mp3")
    clips.append("rupiah.mp3")
    return clips


def format_rupiah(amount: int) -> str:
    return f"Rp {amount:,}".replace(",", ".")


def terbilang_sentence(amount: int) -> str:
    words = " ".join(terbilang_tokens(amount))
    return f"Pembayaran QRIS masuk, {words} rupiah"
