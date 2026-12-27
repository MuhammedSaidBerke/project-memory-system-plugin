# Kullanım rehberi: project-memory-system

Sürüm 4.2.0 için yazıldı. Bu dosyayı kendin okuyabilir ya da Claude'a verip soru sorabilirsin:

> Bu rehberi oku, sonra bana project-memory-system'i kendi projem için anlat ve kurulumda yardım et.

## Claude için: bu rehberi nasıl anlatmalısın

- Kullanıcının dilinde ve sade konuş. Bütün rehberi dökme; sorduğu kısmı anlat.
- Yeni başlayan birine önce üç şey sor: Proje ne? Yalnız sohbette mi, Claude Code'da da mı çalışıyor? Projede kod ya da git deposu var mı? Cevaplara göre "Hangi kurulum?" tablosundan birini öner.
- Bugün gereken komutlar üç tanedir: `kurulum`, `kapanış`, `devam`. Diğerlerini ihtiyaç doğunca anlat.
- Bu rehber özettir. Skill yüklüyse asıl kural onun `SKILL.md` ve `references/` dosyalarıdır; çelişirse onlar geçerlidir. Cevabı ikisinde de bulamıyorsan bilmediğini söyle.
- Bu rehberi okumak kurulum için izin değildir. Kullanıcı istemeden plugin kurma, dosya oluşturma.

## Ne işe yarar?

Claude yeni bir sohbette öncekini hatırlamaz. Bu plugin, projenin bilgisini düz metin dosyalarında tutar. Yeni oturum bu dosyaları okur ve kaldığı yerden devam eder.

| Dosya | İçinde ne var |
|---|---|
| `status.md` | Neredeyiz, yarım kalan iş, sıradaki adımlar |
| `decisions.md` | Kararlar ve nedenleri (`D-012` gibi numaralarla) |
| `tried.md` | Denenip olmayanlar (`X-004`), tekrar önerilmesin diye |
| `_index.md` | Ayrıntılı konu sayfalarının listesi |
| `archive/` | Geçmiş ve senin sözlerinle kanıtlar; her seferinde okunmaz, gerekince aranır |

**Uygun:** haftalarca süren, çok sohbete yayılan işler (yazılım, tez, araştırma, oyun).
**Gereksiz:** tek sohbette bitecek işler ve kısa sorular.

## Kurulum

Gerekenler: plugin kullanabilen bir Claude (claude.ai ya da Claude Code) ve Claude'un programı çalıştırdığı yerde Python 3.9 veya yenisi.

**claude.ai:** Customize > Plugins > Add > Add marketplace > Add from a repository yolundan `MuhammedSaidBerke/project-memory-system-plugin` adresini ekle, sonra `project-memory-system` plugin'ini kur. Menü adları zamanla değişebilir.

**Claude Code:**

```
claude plugin marketplace add MuhammedSaidBerke/project-memory-system-plugin
claude plugin install project-memory-system@project-memory-system
```

Plugin'i claude.ai hesabına kurduysan Claude Code'a oradan da gelebilir. Önce orada var mı bak; iki kez kurma.

### Hangi kurulum?

| Durumun | Seçim |
|---|---|
| Yalnız claude.ai'de çalışıyorum, kod yok | `store: project`. Hafıza claude.ai Projesinin belgelerinde durur; önce bir Proje aç |
| Kod var ya da Claude Code kullanıyorum | `store: git`. Hafıza bilgisayarındaki deponun `memory/` klasöründe durur |
| Aynı hafızayı hem sohbette hem Claude Code'da istiyorum | `store: git`. Sohbetin dosyalara ulaşması için Claude masaüstü uygulaması da gerekir |
| Aynı projede birden fazla Claude hesabım var | `store: git` ve `accounts: multi` |

Hafızanın yeri ve hesap sayısı 4.2.0'da sonradan bir komutla değişmiyor. Bu ikisini baştan düşünerek seç. Dil, onay listesi ve benzeri ayarlar sonra değişir.

### İlk gün

1. Projende `kurulum` yaz.
2. Soruları cevapla. Her sorunun hazır bir cevabı var; emin değilsen onu kabul et.
3. Claude sana Proje talimatlarına yapıştıracağın bir metin verirse yapıştır. Bunu senin yerine yapamaz.
4. Biraz çalış, `kapanış` yaz.
5. Yeni sohbet aç, `devam` yaz. Kaldığın yeri doğru söylüyorsa sistem çalışıyor.

İlk denemeyi önemli projende değil, küçük bir projede yap.

## Günlük kullanım

```
devam  →  çalış  →  (uzun işte: ara kayıt)  →  kapanış  →  yeni sohbet  →  devam
```

| Yaz | Ne zaman |
|---|---|
| `devam` | Her yeni oturumun başında |
| `ara kayıt` | Önemli bir karardan sonra ya da iş uzayınca; oturum sürer |
| `kapanış` | İş bitince ya da konu değişince; sonra yeni sohbete geç |
| `acil kayıt` | Kullanım hakkın bitmek üzereyken ya da oturum her an kapanabilecekken |
| `okuma modu` | Yalnız konuşmak istiyorsan; hiçbir şey yazılmaz |
| `rapor` | "Son zamanlarda ne oldu?" |
| `D-012 neydi` | Bir kararın nedeni ve geçmişi |
| `ayarlar` | Ayarları görmek ve değiştirmek |
| `bakım` | Arada bir; hafızanın durumunu raporlar, kendisi bir şey değiştirmez |

## En önemli tavsiyeler

1. **Kapanışı bağlam sıkışmadan yap.** Uzun oturumlarda Claude eski mesajları özetleyerek yer açar ("compact", "sohbet özetleniyor"). O andan sonra ilk konuşmaların ayrıntısı kaybolmuş olabilir. Bir iş parçası bitince beklemeden `kapanış` yaz. Claude Code'da `/context` doluluğu gösterir; kapanıştan önce elle `/compact` yapma.
2. **Sıkıştırma olduysa hemen `ara kayıt` yaz.** Çıkan listeyi her zamankinden dikkatli oku: erken konuşulan bir karar eksikse söyle, eklensin.
3. **Kullanım hakkının sonunu bekleme.** Kapanış hafızayı yeniden okur ve kaydı denetleyen ikinci bir ajan çalıştırır, yani o da kullanım harcar. Azaldığını görürsen erken kapat; çok azsa `acil kayıt` yaz.
4. **Bir sohbet, bir konu.** Her şeyi tek dev sohbette yapma. Kapatıp yeni sohbette devam etmek bu sistemin asıl kullanımıdır.
5. **Kararını açık söyle.** "Evet, PostgreSQL kullanalım" karardır. "Olabilir", "hmm tamam" belirsizdir ve karar değil, açık soru olarak kalabilir.
6. **Onay listesini oku.** Kapanışta neyin kaydedileceği gösterilir ve onayın beklenir. En az yeni `D-` ve `X-` satırlarına ve "dikkat" bölümüne bak. Yanlışsa "şu satır yanlış, doğrusu bu" de.
7. **Aynı anda tek oturum yazsın.** İki sohbette ya da sohbet ile Claude Code'da aynı anda kapanış yapma. Önce birini kapat.
8. **Hafıza dosyalarını elle düzenleme.** Değişikliği Claude'a söyle; kayıt programı bağlantıları ve numaraları da denetler.
9. **Olmayanı da söyle.** "Bunu denedik, şu yüzden olmadı" cümlesi en değerli kayıtlardandır. Bir sonraki oturum aynı yola girmez.
10. **Kapatmayı unuttuysan** eski sohbete dönüp orada `kapanış` yaz. Çoklu hesap kullanıyorsan ve o oturum devralındıysa eski sohbet artık yazamaz; yeni sohbetten devam et.

## Gizlilik ve yedek

- Hafıza senin sözlerini aynen saklar. Deposu **private** olsun.
- Şifre, API anahtarı ve kişisel veri yazma. Bir uyarı var ama yalnız bilinen anahtar biçimlerini yakalar.
- Git'te silinen metin geçmişte kalır.
- Plugin'in programları yazara hiçbir şey göndermez. Ağa yalnız kendi deponda `git fetch` için çıkar. Claude ise hafıza dosyalarını, üzerinde çalıştığı diğer dosyalar gibi okur.
- `store: git` kullanıyorsan private bir GitHub deposuna yedekle. Denetimler çok hatayı yakalar, hepsini değil.

## Sorun çıkarsa

| Gördüğün | Ne yap |
|---|---|
| Claude komutu tanımıyor | Plugin kurulu ve açık mı bak. Sonra "project-memory-system skill'ini kullan, devam" yaz |
| "Kaydedilmedi" / `NOT SAVED` | Hafıza bozulmadı, o kayıt yazılmadı. Claude nedenini okuyup düzeltsin ve yeniden denesin |
| `CRASHED` | Claude'dan altındaki `RESULT:` satırını göstermesini iste. Dosyaları elle düzeltmeye çalışma |
| "Salt okunur" / `read-only` | Yanında nedeni yazar: başka oturum açık olabilir ya da plugin eskidir. Oturumu kapat ya da plugin'i güncelle |
| Kilit başka oturumda | O oturum gerçekten bittiyse Claude'a devralmasını söyle; bitmediyse önce onu kapat |
| Bilgisayar bağlı değil (`store: git`, sohbet) | Masaüstü uygulamasını aç ve klasörü ekle |
| Python bulunamadı | Python 3.9 veya yenisini kur, yeni oturum aç |

Çözülmezse [Issues](https://github.com/MuhammedSaidBerke/project-memory-system-plugin/issues) sayfasında bir kayıt aç. Programın son satırlarını ekle, özel metinleri çıkar.

## Kısa sorular

**Claude'un kendi hafızasından farkı ne?** Claude'un genel hafızası seni tanımak içindir. Bu, tek bir projenin kaydıdır: dosyaları görürsün, her kararın kanıtı vardır ve onayın olmadan yeni karar yazılmaz.

**Çok kullanım harcar mı?** Bir miktar harcar. Her açılışta çekirdek dosyalar okunur, her kapanışta bir denetçi çalışır. Kısa işlerde bu yüzden değmez.

**Kararımı değiştirebilir miyim?** Evet, söylemen yeter. Yeni karar yeni numara alır, eskisi geçmişte kalır.

**Vazgeçersem ne olur?** Dosyalar düz metindir ve sende kalır. Plugin olmadan da okunur.

**Arkadaşıma gönderebilir miyim?** Dosyaları değil, deponun bağlantısını gönder. Ticari olmayan kullanım ücretsizdir; dağıtmak ve değiştirmek serbest değildir. Geçerli olan [lisans metnidir](LICENSE.md).
