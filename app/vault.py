"""Kasa: yayımlanan ve saklanan her veri burada mühürlenir.

Anahtar kullanıcının seçtiği bir parola değildir; 260 bitlik rastgele bir değerdir. Şifreli dosya herkese açık olduğu için
saldırgan sınırsız deneme yapabilir, bu yüzden güvenlik deneme sınırına değil anahtarın rastgeleliğine dayanır.

Kuantum: dosyalarda yalnız simetrik şifreleme (AES-256) ve özet (SHA-512) var; Shor algoritmasının kırdığı RSA/ECC yok.
Grover araması anahtar gücünü en fazla yarıya indirir, bu yüzden anahtar 256 bitin üstünde: geriye yaklaşık 128 bit kalır.

Biçim: b"RR1" + 12 bayt nonce + AES-256-GCM( 4 bayt uzunluk + gzip(json) + sıfır dolgusu ). Ek doğrulama verisi: b"RR1|" + amaç.

  python3 -m app.vault new KULLANICI/DEPO   -> anahtar üretir, terminalde gösterir, GitHub'a gizli değer olarak yazar
"""
import gzip
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford: I, L, O, U yok; elle yazarken karışmaz
LENGTH, ROUNDS, BLOCK = 52, 210_000, 32_768
MAGIC, SALT = b"RR1", b"site/v1"


class Locked(Exception):
    """Anahtar yok, zayıf ya da dosyayı açmıyor."""


def normalize(text):
    s = "".join(c for c in (text or "").upper() if c.isalnum())
    return s.translate(str.maketrans("OIL", "011"))


def new_key():
    raw = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))
    return "-".join(raw[i:i + 4] for i in range(0, LENGTH, 4))


def master(text):
    s = normalize(text)
    if len(s) != LENGTH or any(c not in ALPHABET for c in s) or len(set(s)) < 10:
        raise Locked("SITE_KEY bu programın ürettiği biçimde değil; elle seçilmiş parola kabul edilmez")
    return hashlib.pbkdf2_hmac("sha512", s.encode(), SALT, ROUNDS, 32)


def subkey(root, purpose):
    """HKDF-SHA512. Panoyu açan anahtar durum yedeğini açmaz."""
    prk = hmac.new(b"\0" * 64, root, hashlib.sha512).digest()
    return hmac.new(prk, purpose.encode() + b"\1", hashlib.sha512).digest()[:32]


class Vault:
    def __init__(self, text):
        self.root = master(text)

    def _aes(self, purpose):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(subkey(self.root, purpose))

    def seal(self, obj, purpose, default=None):
        raw = gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=default, allow_nan=False).encode(), 6)
        body = len(raw).to_bytes(4, "big") + raw
        body += b"\0" * (-len(body) % BLOCK)  # dosya boyu içerik hakkında ipucu vermesin
        nonce = os.urandom(12)
        return MAGIC + nonce + self._aes(purpose).encrypt(nonce, body, MAGIC + b"|" + purpose.encode())

    def open(self, blob, purpose):
        from cryptography.exceptions import InvalidTag
        if blob[:3] != MAGIC or len(blob) < 31:
            raise Locked("tanınmayan dosya biçimi")
        try:
            body = self._aes(purpose).decrypt(blob[3:15], blob[15:], MAGIC + b"|" + purpose.encode())
        except InvalidTag:
            raise Locked("anahtar bu dosyayı açmıyor ya da dosya değiştirilmiş") from None
        return json.loads(gzip.decompress(body[4:4 + int.from_bytes(body[:4], "big")]))


def unlock(sealed, work):
    """Durum yedeğini geçici çalışma dizinine açar. Dosya var ama açılmıyorsa durur; yanlış anahtar geçmişi sıfırlayamaz."""
    box = Vault(os.environ.get("SITE_KEY", ""))
    if os.path.exists(sealed):
        with open(sealed, "rb") as f:
            state = box.open(f.read(), "state")
        with gzip.open(work, "wt", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)


def lock(work, site, sealed, ledger):
    """Tarama çıktısını mühürler. Tarayıcı süreci güvenilmez sayılır: eski tahminler değişmişse hiçbir şey yazılmaz."""
    box = Vault(os.environ.get("SITE_KEY", ""))
    with open(f"{work}/out/latest.json", encoding="utf-8") as a, open(f"{work}/out/history.json", encoding="utf-8") as b:
        pack = {"latest": json.load(a), "history": json.load(b)}
    with gzip.open(f"{work}/state/state.json.gz", "rt", encoding="utf-8") as f:
        state = json.load(f)
    book, old = state["book"][-2000:], None
    if os.path.exists(ledger):
        with open(ledger, "rb") as f:
            old = box.open(f.read(), "ledger")
        now = {(x["id"], x["from"]): x for x in state["book"]}
        for x in old:  # sonuçlanan kayıt aynen kalır; bekleyen kayda yalnız sonuç eklenebilir
            y = now.get((x["id"], x["from"]))
            if y is None or (y != x if x["y"] is not None else {k: v for k, v in y.items() if k not in ("y", "resolved")} != {k: v for k, v in x.items() if k != "y"}):
                raise Locked("tahmin defterindeki eski kayıtlar değişmiş")
    out = [(site, box.seal(pack, "site")), (sealed, box.seal(state, "state"))]
    if book != old:  # her mühür farklı görünür; içerik aynıysa dosyaya dokunma ki gereksiz commit oluşmasın
        out.append((ledger, box.seal(book, "ledger")))
    for path, data in out:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)


def main(argv):
    if argv[:1] in (["unlock"], ["lock"]):
        try:
            unlock(*argv[1:]) if argv[0] == "unlock" else lock(*argv[1:])
        except Exception as e:  # günlük herkese açık: yalnız kendi yazdığımız iletiler gösterilir
            print("durdu, hiçbir şey değiştirilmedi: " + (str(e) if isinstance(e, Locked) else type(e).__name__), file=sys.stderr)
            return 3
        print("tamam")
        return 0
    if len(argv) != 2 or argv[0] != "new" or argv[1].count("/") != 1:
        print(__doc__)
        return 2
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        print("Anahtar yalnız senin terminalinde gösterilir; bu komutu kendin çalıştır.", file=sys.stderr)
        return 2
    have = subprocess.run(["gh", "secret", "list", "--repo", argv[1]], capture_output=True, text=True)
    if have.returncode:
        print("Depoya ulaşılamadı: " + have.stderr.strip(), file=sys.stderr)
        return 1
    if any(line.split()[:1] == ["SITE_KEY"] for line in have.stdout.splitlines()):
        print("Bu depoda zaten bir anahtar var. Yenisi eskisinin yerine geçer ve birikmiş geçmiş açılamaz hâle gelir.")
        if input('Yine de değiştirmek için "değiştir" yaz: ').strip() != "değiştir":
            return 1
    key = new_key()
    print(f"\n  Şifren:\n\n      {key}\n\n  Parola yöneticine kaydet. Bir daha gösterilmez, kaybolursa kurtarılamaz.\n  Kimseyle, yapay zekâ sohbetleriyle de paylaşma.\n")
    input("  Kaydettiysen Enter'a bas: ")
    put = subprocess.run(["gh", "secret", "set", "SITE_KEY", "--repo", argv[1]], input=key, text=True)
    print("Şifre GitHub'a yazıldı." if put.returncode == 0 else "Şifre yazılamadı; komutu yeniden çalıştır.")
    return put.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
