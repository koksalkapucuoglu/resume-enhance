# ResuStack × opencode kullanım rehberi (hesapsız ve hesaplı)

opencode ücretsiz, açık kaynak bir terminal ajanı. ResuStack'i iki şekilde
kullanabilirsiniz:

| | Hesapsız | Hesaplı |
|---|---|---|
| MCP adresi | `https://resustackapp.com/mcp/public` | `https://resustackapp.com/mcp` |
| Giriş | yok (`"oauth": false`) | OAuth: `opencode mcp auth resustack` |
| Tool'lar | `list_templates`, `preview_resume` | hepsi (kaydet, değiştir, adlandır, paylaş, sil) |
| Saklama | Sunucuda yalnız 60 dakikalık önizleme kopyası. JSON sizde kalır | CV'ler hesabınızda |

> Ekran görüntüleri gerçek çalıştırmalardan alındı (opencode 1.19.4, ücretsiz
> `opencode/big-pickle` modeli, 20 Aralık 2026). Hesapsız örnek canlı sunucuda
> çalıştı. Hesaplı örnek lokal sunucuda bir demo hesabıyla çalıştı.

## 1. Skill'leri kurun

```bash
npx skills add koksalkapucuoglu/resume-enhance -a opencode
```

Elle kurmak isterseniz repodaki `plugins/resustack/skills/*` klasörlerini
projenizde `.opencode/skills/` altına ya da global olarak
`~/.config/opencode/skills/` altına kopyalayın. opencode `.claude/skills/` ve
`.agents/skills/` klasörlerini de okur.

## 2. Hesapsız kullanım

`opencode.json` (proje klasöründe):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "resustack": {
      "type": "remote",
      "url": "https://resustackapp.com/mcp/public",
      "oauth": false
    }
  }
}
```

![Kurulum](img/oc-0-setup.png)

Örnek istek (ücretsiz modelle):

```bash
opencode run -m opencode/big-pickle "Use the resustack skill. Build a resume from notes.md and show it to me with ResuStack without an account: pick an ATS-safe design, give me the preview link and the PDF link, and save the JSON locally as the skill says."
```

![Hesapsız önizleme](img/oc-1-public.png)

Link bir sayfa açar. Burada başka tasarımları deneyebilir (kaydedilmez) ve
PDF indirebilirsiniz:

![Hesapsız önizleme sayfası](img/web-04-anon-devmono.png)

### Hesapsız akış nasıl işliyor

1. Ajan `list_templates` ile tasarımları alır.
2. Ajan `preview_resume {content, template}` ile CV'nin tüm JSON'unu gönderir.
3. Sunucu boyutu (en çok 100 KB) ve hız sınırlarını kontrol eder: IP başına
   saatte 30 önizleme, tüm site için saatte 600.
4. Sunucu yalnızca şunları saklar: içeriğin bir kopyası, tasarım ve IP
   adresinin anahtarlı özeti (hız sınırı için). Hesap yok, linkin kendisi de
   saklanmaz, sadece özeti.
5. Link 60 dakika geçerli. Süre dolunca kayıt silinir. PDF indirme IP başına
   saatte 30 ile sınırlı.
6. Skill, JSON'u sizin makinenizde `.resustack/drafts/` altına kaydettirir.
   Sonradan hesap açarsanız ajan bu dosyadan `create_resume` ile kalıcı CV
   oluşturur.

## 3. Hesaplı kullanım (OAuth)

`opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "resustack": {
      "type": "remote",
      "url": "https://resustackapp.com/mcp"
    }
  }
}
```

Sonra giriş yapın:

```bash
opencode mcp auth resustack
```

opencode kendini ResuStack'e kaydeder (Dynamic Client Registration) ve
tarayıcıda giriş + onay sayfasını açar:

![opencode OAuth](img/oc-0b-auth.png)
![OpenCode onay ekranı](img/oc-oauth-consent.jpg)

Örnek: listeleme, yeniden adlandırma (önce yerel geçmiş kopyası) ve 24 saatlik
paylaşım linki:

```bash
opencode run -m opencode/big-pickle "Use the resustack skill. List my ResuStack resumes. Rename resume 126 to 'Elif Yılmaz · Backend 2027 (Türkçe)' (save the local history copy first as the skill says), then create a 24-hour share link for it and give me the link."
```

![Hesaplı opencode](img/oc-2-auth.png)

Diğer örnekler (Claude Code rehberindekilerle aynı):
- *"Import ~/Downloads/cv.pdf into ResuStack and preview it"*: `resustack-import`
- *"Tailor resume 125 to this posting: …"*: `resustack-tailor`
- *"Make a Turkish version"*: `resustack-translate`

Bağlantıyı kesmek için `opencode mcp logout resustack` ya da ResuStack
**Profil → Connected apps → Disconnect**.

## Notlar

- opencode'un yeni (V2) sürümlerinde sunucular `"mcp": {"servers": {…}}`
  altına yazılıyor; alanlar aynı.
- OAuth desteklemeyen bir istemci için Profil sayfasından API token alıp
  `"headers": {"Authorization": "Bearer {env:RESUSTACK_TOKEN}"}` kullanın.
- Ücretsiz modeller zaman zaman değişir; `opencode models` ile güncel listeye bakın.
