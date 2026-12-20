# ResuStack × Claude Code kullanım rehberi

Bu rehber Claude Code'a ResuStack plugin'ini kurmayı ve OAuth ile giriş yapmayı
anlatıyor. Ardından gerçek örneklerle CV oluşturma, değiştirme, önizleme ve
geçici paylaşım linki adımları geliyor.

> Ekran görüntüleri gerçek çalıştırmalardan alındı (20 Aralık 2026).
> Hesaplı akışlar lokal sunucuda (`localhost:8000`) bir demo hesabıyla
> çalıştırıldı; canlıda adresler `https://resustackapp.com/...` olur. Örnek
> kişiler (Elif Yılmaz, Mert Kaya) kurgudur.

## Nasıl çalışır (kısaca)

- **Yazma işini ajan yapar.** Claude Code; PDF okuma, bullet iyileştirme, ilana
  göre uyarlama ve çeviri işlerini plugin'deki **skill**'lerle kendi tarafında
  yapar.
- **ResuStack sunucusu AI çalıştırmaz.** Gelen JSON'u saklar, 14 tasarımdan
  biriyle çizer, PDF ve link üretir.
- **Geçmiş sunucuda tutulmaz.** Her `update_resume` / `delete_resume`
  öncesinde ajan mevcut hâli şu dosyaya kaydeder:
  `.resustack/history/<id>/<zaman>.json`. Geri alma bu dosyadan yapılır.

## 1. Kurulum

```
/plugin marketplace add koksalkapucuoglu/resume-enhance
/plugin install resustack@resustack
```

Terminalden aynısı:

```bash
claude plugin marketplace add koksalkapucuoglu/resume-enhance
```

```bash
claude plugin install resustack@resustack
```

Plugin iki şey getirir:
- 6 skill: `resustack`, `resustack-import`, `resustack-improve`,
  `resustack-tailor`, `resustack-translate`, `resustack-focus-areas`;
- `https://resustackapp.com/mcp` MCP sunucusu.

## 2. Giriş (OAuth)

Claude Code içinde `/mcp` yazın, `plugin:resustack:resustack` → **Authenticate**
seçin. Terminalden de yapılabilir: `claude mcp login plugin:resustack:resustack`.

![Kurulum ve giriş](img/cc-0-install.png)

Tarayıcıda ResuStack açılır. Hesabınızla (şifre veya Google) girin. Onay
ekranında uygulamanın adı ve dönülecek adres yazar. **Allow access** deyin.
Token kopyalamanız gerekmez.

![OAuth onay ekranı](img/cc-oauth-consent.jpg)

Bağlı uygulamaları istediğiniz an **Profil → Connected apps** ekranından
kesebilirsiniz.

![Bağlı uygulamalar](img/web-09-profile.jpg)

## 3. PDF'ten CV oluşturma

> Import elif-cv.pdf from this folder into ResuStack as a new resume titled
> 'Elif Yılmaz · Backend'. Use the ivy-serif design and give me a preview link.

Claude `resustack-import` skill'ini yükler ve PDF'i kendi okur. Sonra
`create_resume` ile CV'yi kaydeder, `preview_resume` ile 60 dakikalık önizleme
linki verir. İletişim bilgilerini harfi harfine kontrol eder; kaynakta olmayan
bir şey eklemez.

![PDF'ten içe aktarma](img/cc-1-import.png)

## 4. Değiştirme ve yeniden adlandırma

> Rewrite the bullets of both roles in resume 125 so they read like a strong
> backend resume. Do not invent numbers or facts… Also rename the resume to
> 'Elif Yılmaz · Backend 2027'.

Akış şöyle:
1. `get_resume` ile mevcut hâli alır.
2. Yerel geçmiş dosyasını yazar (`.resustack/history/125/…json`).
3. `update_resume` çağırır: içerik ve yeni isim birlikte gider.
4. Önce/sonra tablosu gösterir; sayı eklenecekse size soru bırakır.

Sadece isim değiştirmek için: *"rename resume 125 to …"*. Bu durumda
`update_resume` yalnız `title` ile çağrılır.

![İyileştirme ve yeniden adlandırma](img/cc-2-improve.png)

**Geri alma:** *"undo my last change to resume 125"*. Ajan
`.resustack/history/125/` klasöründeki dosyayı seçip `update_resume` ile geri
yazar.

## 5. Türkçe sürüm

> Make a Turkish version of resume 125 as a new resume, same design.

`resustack-translate` ile yeni bir CV oluşur (`language: tr`). Bölüm
başlıkları ve ay adları Türkçe basılır; isimler, teknolojiler ve linkler aynı
kalır.

![Türkçe sürüm](img/cc-3-translate.png)
![Türkçe sürümün önizlemesi](img/web-08-share-126-tr.png)

## 6. Tasarım değiştirme ve geçici paylaşım linki

> Switch resume 125 to the compact-ats design, then create a share link for it
> valid for 3 days, and list all my resumes.

Bu istek üç tool çağırır: `set_template`, `share_resume {hours: 72}` ve
`list_resumes`. Paylaşım linkini kimde varsa açabilir. Link süresi dolunca
(1 saat ile 7 gün arası) kendiliğinden kapanır. Hemen kapatmak için:
*"stop sharing resume 125"* (`unshare_resume`), ya da detay sayfasındaki
**Revoke all links**.

![Tasarım ve paylaşım](img/cc-4-share.png)
![Paylaşım linkinin açtığı sayfa](img/web-07-share-125.png)

## 7. PDF ve silme

- *"give me the PDF of resume 125"*: `render_pdf` tek kullanımlık, 10 dakikalık
  bir indirme linki verir.
- *"delete resume 124"*: ajan önce onayınızı alır, yerel kopyayı kaydeder, sonra
  `delete_resume` çağırır. Silme kalıcıdır.

## 8. Web paneli

resustackapp.com'da giriş yapınca yalnızca şunlar var: liste, önizleme,
tasarım seçimi (seçince hemen kaydedilir), PDF indirme, paylaşım linklerini
iptal etme ve silme. Metni değiştiren her şey ajanda yapılır.

![Panel](img/web-05-dashboard.jpg)
![Detay sayfası](img/web-06-detail.jpg)

## Sık kullanılan cümleler

| İstek | Çalışan |
|---|---|
| "show my resumes" | `list_resumes` |
| "preview resume 12" | `preview_resume` |
| "tailor resume 12 to this posting: …" | `resustack-tailor`: covered / partial / missing tablosu, skor, boşluk soruları, iş kopyası |
| "fill What I'm working on from this month" | `resustack-focus-areas` → `set_focus_areas` |
| "which designs are ATS-safe?" | `list_templates` |

## Sorun giderme

- **`! Needs authentication`**: `/mcp` → Authenticate.
- **Tool'lar görünmüyor**: `/plugin` ile plugin'in enabled olduğunu kontrol edin.
  Plugin'i başka bir sunucuya yönlendirmek için `RESUSTACK_MCP_URL` kullanın.
- **Hesapsız denemek**: `claude mcp add --transport http resustack-public https://resustackapp.com/mcp/public`
