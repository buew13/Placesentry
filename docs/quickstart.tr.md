# PlaceSentry — Türkçe

Roblox Studio'da oynanış testinden önce çakışan parçaları, kapanan geçişleri,
küçük arayüz düğmelerini, etkileşim istemlerini ve aşırı parça sayılarını
kontrol etmek için yerel, salt okunur bir araç.

## Hızlı başlangıç

Python 3.10 veya üzeri yeterli. Depoyu indir veya klonla:

```sh
git clone https://github.com/buew13/Placesentry.git
cd Placesentry
python placesentry.py examples/demo.rbxlx --config examples/config.json --lang tr
```

Kendi oyunun için Studio'da XML biçiminde bir kopya kaydet (.rbxlx veya .rbxmx).
Sonra dosya yolunu değiştir. HTML raporunu tarayıcıda açabilirsin:

```sh
python placesentry.py atolye.rbxlx --lang tr --html > rapor.html
```

Binary dosyalar (.rbxl/.rbxm) için yerel bir Lune çalıştırılabilir dosyasının
yolunu `--lune` ile ver. [Ayrıntılı ayarlar](configuration.md) bağlantısında
girdi sınırları ve desteklenen kurallar açıklanıyor.

## Sonuçlar ne anlama geliyor?

Bulgular statik inceleme adaylarıdır; kesin oyun hatası veya FPS ölçümü değil.
Nesne yollarını Studio'da bulup gerçekte hatalı olup olmadığını kontrol et.

`--lang tr` metin ve HTML raporunu Türkçeleştirir. JSON şeması, kural kimlikleri,
kanıt alanları ve dosya yolları aynı kalır; böylece CI otomasyonu bozulmaz.
CLI yardım ve hata mesajları şu anda İngilizcedir.

[English README](../README.md) · [Español](quickstart.es.md) · [Deutsch](quickstart.de.md)
