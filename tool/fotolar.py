"""Kalori Cetveli: her yiyeceğe uygulamaya gömülü küçük fotoğraf (Codemagic derlemesinde çalışır).

Kaynak: Wikimedia Commons (yalnız özgür lisanslı resimler). Sıra:
  1) Türkçe Vikipedi maddesinin ana resmi (index.html'deki Y listesinin 6. alanı),
  2) bulunmazsa Commons'ta yiyeceğin adıyla resim araması.
Çıktı: assets/foto/<ad>.jpg (200x200, ~8 KB), assets/foto/fotolar.js (window.FOTO: dosya, yazar, lisans, kaynak),
       /tmp/kalori-cikti/fotolar-onizleme.png (hepsini tek sayfada görmek için).
Kullanım: python3 tool/fotolar.py  (kalori-cetveli klasöründen) [--en-az 120]
"""
import io, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request, html
from PIL import Image, ImageDraw, ImageFont

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(KOK, "assets")
FOTO = os.path.join(ASSETS, "foto")
CIKTI = os.environ.get("KALORI_CIKTI", "/tmp/kalori-cikti")
UA = "KaloriCetveli-build/1.0 (+https://arredgn-dev.github.io)"
BOYUT = 200

def yiyecekler():
    s = open(os.path.join(ASSETS, "index.html"), encoding="utf-8").read()
    m = re.search(r"const Y=(\[[\s\S]*?\n\]);", s)
    return json.loads(m.group(1))

# Kendiliğinden bulunan resmi yanlış ya da eksik olanlar için sırayla denenecek kaynaklar:
# ("en", "İngilizce Vikipedi maddesi") ya da ("ara", "Commons araması").
OZEL = {
    "Tam buğday ekmeği": [("en", "Whole wheat bread"), ("ara", "whole wheat bread slices")],
    "Yulaf ezmesi": [("en", "Rolled oats"), ("ara", "rolled oats bowl")],
    "Yeşil zeytin": [("ara", "green olives bowl"), ("ara", "green olives")],
    "Domates çorbası": [("en", "Tomato soup"), ("ara", "tomato soup bowl")],
    "Zeytinyağlı taze fasulye": [("ara", "zeytinyağlı taze fasulye"), ("en", "Fasolakia")],
    "İmam bayıldı": [("en", "İmam bayıldı"), ("ara", "imam bayildi")],
    "Kıymalı pide": [("en", "Pide"), ("ara", "kıymalı pide")],
    "Tavuk şiş": [("en", "Shish taouk"), ("ara", "chicken shish kebab")],
    "Hamsi tava": [("ara", "hamsi tava"), ("ara", "fried anchovies")],
    "Humus": [("en", "Hummus")],
    "Kısır": [("en", "Kısır"), ("ara", "kısır salad")],
    "Patlıcan salatası": [("en", "Eggplant salad"), ("ara", "patlıcan salatası")],
    "Dibek kahvesi": [("tr", "Türk kahvesi")],
    "Filtre kahve (sade)": [("en", "Drip coffee"), ("ara", "black coffee cup")],
    "Filtre kahve (sütlü)": [("en", "Drip coffee"), ("ara", "coffee with milk cup")],
    "Revani": [("en", "Revani"), ("ara", "revani cake")],
    "Menemen": [("en", "Menemen (food)"), ("ara", "menemen yemeği")],
    "Menemen (sucuklu)": [("en", "Menemen (food)"), ("ara", "menemen sucuk")],
    "Kivi": [("ara", "kiwi fruit halves"), ("ara", "kiwifruit cut")],
    "Nohut yemeği": [("ara", "nohut yemeği"), ("ara", "chickpea stew")],
    "Kola": [("en", "Cola"), ("ara", "glass of cola")],
    "Çikolata (sütlü)": [("ara", "milk chocolate pieces"), ("en", "Milk chocolate")],
    "Pasta (kremalı)": [("ara", "cream cake slice"), ("en", "Cream cake")],
    "Muz": [("en", "Banana")],
    "Armut": [("en", "Pear")],
    "İncir (taze)": [("ara", "fresh figs halved"), ("ara", "figs fruit plate")],
    "Ceviz": [("en", "Walnut"), ("ara", "walnuts shelled")],
    "Fındık": [("en", "Hazelnut"), ("ara", "hazelnuts")],
    "Badem": [("en", "Almond"), ("ara", "almonds")],
    "Antep fıstığı": [("en", "Pistachio"), ("ara", "pistachios")],
    "Bitki çayı (ıhlamur, adaçayı)": [("en", "Herbal tea"), ("ara", "herbal tea cup")],
    "Balık (ızgara levrek)": [("ara", "grilled sea bass"), ("ara", "grilled fish plate")],
    "Ispanak yemeği": [("ara", "ıspanak yemeği"), ("ara", "spinach dish")],
    "Tavuk göğsü (ızgara)": [("ara", "grilled chicken breast sliced"), ("ara", "tavuk ızgara"), ("ara", "grilled chicken plate")],
    "Gözleme (peynirli)": [("en", "Gözleme")],
    "Sebze çorbası": [("en", "Vegetable soup"), ("tr", "Sebze çorbası")],
    "Etli taze fasulye": [("tr", "Taze fasulye"), ("ara", "etli taze fasulye")],
    "Hünkar beğendi": [("tr", "Hünkâr beğendi"), ("en", "Hünkar beğendi")],
}

def get(url, tekrar=3):
    for i in range(tekrar):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:
            print("  hata:", e, url[:120]); time.sleep(2 + 3 * i)
    return None

def api(host, params):
    params = dict(params, format="json", formatversion="2")
    b = get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(params))
    return json.loads(b) if b else {}

def ad_dosya(ad):
    a = unicodedata.normalize("NFKD", ad.replace("ı", "i").replace("İ", "i")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", a).strip("-")

def madde_resimleri(basliklar, host="tr.wikipedia.org"):
    """Vikipedi madde başlığı -> özgür lisanslı ana resim dosya adı."""
    sonuc = {}
    for i in range(0, len(basliklar), 40):
        p = basliklar[i:i + 40]
        j = api(host, {"action": "query", "redirects": 1, "prop": "pageimages",
                                     "piprop": "name", "pilicense": "free", "titles": "|".join(p)})
        q = j.get("query", {})
        ad = {b: b for b in p}
        for lst in ("normalized", "redirects"):
            for n in q.get(lst, []):
                for k in ad:
                    if ad[k] == n["from"]:
                        ad[k] = n["to"]
        sayfa = {s["title"]: s.get("pageimage") for s in q.get("pages", [])}
        for b in p:
            if sayfa.get(ad[b]):
                sonuc[b] = "File:" + sayfa[ad[b]]
    return sonuc

def bilgi(dosyalar):
    """Commons dosyası -> küçük resim adresi, yazar, lisans, sayfa."""
    sonuc = {}
    for i in range(0, len(dosyalar), 40):
        p = dosyalar[i:i + 40]
        j = api("commons.wikimedia.org", {"action": "query", "prop": "imageinfo", "redirects": 1,
                                          "iiprop": "url|mime|extmetadata", "iiurlwidth": 320, "titles": "|".join(p)})
        q = j.get("query", {})
        ad = {b: b for b in p}
        for lst in ("normalized", "redirects"):
            for n in q.get(lst, []):
                for k in ad:
                    if ad[k] == n["from"]:
                        ad[k] = n["to"]
        sayfa = {s["title"]: s for s in q.get("pages", []) if s.get("imageinfo")}
        for b in p:
            s = sayfa.get(ad[b])
            if s:
                sonuc[b] = s["imageinfo"][0]
    return sonuc

def ara(sorgu):
    j = api("commons.wikimedia.org", {"action": "query", "generator": "search", "gsrnamespace": 6,
                                      "gsrsearch": f"filetype:bitmap {sorgu}", "gsrlimit": 5,
                                      "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 320})
    sayfalar = sorted(j.get("query", {}).get("pages", []), key=lambda s: s.get("index", 99))
    for s in sayfalar:
        ii = (s.get("imageinfo") or [{}])[0]
        if uygun(ii):
            return s["title"], ii
    return None, None

def temiz(t):
    return html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip()

OZGUR = re.compile(r"^(CC0|Public domain|PD|CC BY(-SA)? [0-9.]+|CC BY(-SA)?|GFDL|FAL)", re.I)

def uygun(ii):
    if not ii or ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
        return False
    lis = temiz(ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value"))
    return bool(OZGUR.match(lis)) and bool(ii.get("thumburl"))

def kaydet_resim(url, yol):
    b = get(url)
    if not b:
        return False
    try:
        im = Image.open(io.BytesIO(b)).convert("RGB")
    except Exception:
        return False
    w, h = im.size; k = min(w, h)
    im = im.crop(((w - k) // 2, (h - k) // 2, (w - k) // 2 + k, (h - k) // 2 + k)).resize((BOYUT, BOYUT), Image.LANCZOS)
    im.save(yol, "JPEG", quality=72, optimize=True, progressive=True)
    return True

def main():
    en_az = int(sys.argv[sys.argv.index("--en-az") + 1]) if "--en-az" in sys.argv else 0
    Y = yiyecekler()
    os.makedirs(FOTO, exist_ok=True); os.makedirs(CIKTI, exist_ok=True)
    basliklar = sorted({y[5] for y in Y if len(y) > 5 and y[5]} | {v for l in OZEL.values() for (t, v) in l if t == "tr"})
    madde = madde_resimleri(basliklar)
    print(f"Vikipedi maddesi resmi bulunan: {len(madde)}/{len(basliklar)}")
    ii = bilgi(sorted(set(madde.values())))
    manifest, eksik = {}, []
    en_basliklar = sorted({v for l in OZEL.values() for (t, v) in l if t == "en"})
    en_madde = madde_resimleri(en_basliklar, "en.wikipedia.org")
    en_ii = bilgi(sorted(set(en_madde.values())))
    for y in Y:
        ad = y[0]; dosya = None; info = None
        for tur, deger in OZEL.get(ad, []):
            if tur == "en":
                d = en_madde.get(deger)
                if d and uygun(en_ii.get(d)):
                    dosya, info = d, en_ii[d]
            elif tur == "tr":
                d = madde.get(deger)
                if d and uygun(ii.get(d)):
                    dosya, info = d, ii[d]
            else:
                dosya, info = ara(deger)
            if dosya:
                break
        d = madde.get(y[5]) if len(y) > 5 and not dosya and ad not in OZEL else None
        if d and uygun(ii.get(d)):
            dosya, info = d, ii[d]
        if not dosya:
            temiz_ad = re.sub(r"\(.*?\)", "", ad).strip()
            dosya, info = ara(f'"{temiz_ad}"')
            if not dosya:
                dosya, info = ara(temiz_ad + " yemek")
        if not dosya:
            eksik.append(ad); continue
        yol = os.path.join(FOTO, ad_dosya(ad) + ".jpg")
        if not kaydet_resim(info["thumburl"], yol):
            eksik.append(ad); continue
        em = info.get("extmetadata", {})
        manifest[ad] = {"d": "foto/" + os.path.basename(yol),
                        "y": temiz(em.get("Artist", {}).get("value"))[:80] or "Wikimedia Commons",
                        "l": temiz(em.get("LicenseShortName", {}).get("value")),
                        "u": info.get("descriptionurl", "")}
        time.sleep(0.1)
    with open(os.path.join(FOTO, "fotolar.js"), "w", encoding="utf-8") as f:
        f.write("window.FOTO=" + json.dumps(manifest, ensure_ascii=False) + ";\n")
    toplam = sum(os.path.getsize(os.path.join(FOTO, x)) for x in os.listdir(FOTO))
    print(f"Fotoğraf: {len(manifest)}/{len(Y)}  toplam {toplam // 1024} KB")
    print("Fotoğrafı olmayanlar (emoji görünür):", ", ".join(eksik) or "yok")
    onizleme(Y, manifest)
    if len(manifest) < en_az:
        print(f"HATA: {en_az} fotoğraftan az bulundu, derleme durduruldu."); sys.exit(1)

def onizleme(Y, manifest):
    s, sut = 150, 8
    satir = (len(Y) + sut - 1) // sut
    c = Image.new("RGB", (sut * s, satir * (s + 34)), "white")
    d = ImageDraw.Draw(c)
    font = ImageFont.load_default()
    for yol in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(yol, 13); break
        except Exception:
            pass
    for i, y in enumerate(Y):
        x0, y0 = (i % sut) * s, (i // sut) * (s + 34)
        m = manifest.get(y[0])
        if m:
            c.paste(Image.open(os.path.join(ASSETS, m["d"])).resize((s - 6, s - 6)), (x0 + 3, y0 + 3))
        else:
            d.rectangle([x0 + 3, y0 + 3, x0 + s - 3, y0 + s - 3], outline="red", width=3)
        d.text((x0 + 4, y0 + s + 2), f"{i + 1}. {y[0]}"[:22], fill="black", font=font)
    c.save(os.path.join(CIKTI, "fotolar-onizleme.png"))

if __name__ == "__main__":
    main()
