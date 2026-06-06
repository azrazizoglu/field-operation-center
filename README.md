# Field Operations Center — PC-MVRP-TW

Saha satış ekipleri için **Prize-Collecting Multi-Vehicle Routing Problem with Time
Windows (PC-MVRP-TW)** rota optimizasyon uygulaması. Streamlit + Google OR-Tools +
folium harita. (Hacettepe Endüstri Mühendisliği bitirme projesi.)

**Canlı demo:** _(Streamlit Cloud'a deploy edince linki buraya ekleyin)_

## Özellikler
- Prize-collecting çok-araçlı rota optimizasyonu, zaman pencereleri, durum-bağımlı servis süreleri
- Kapalı-döngü: SIGNED/WARM/REJECTED → canlı konumdan ("📍 ŞU AN BURADA") yeniden rota
- Saha / Yönetici modu, offline depo (adres veya koordinat), randevu yönetimi
- Yönetici: duyarlılık (sensitivity) ve ölçeklenebilirlik (scalability) analizleri

## Yerel çalıştırma
```bash
pip install -r requirements.txt
streamlit run mvrp.py
```
Uygulama varsayılan olarak yanındaki `cankaya_60_dataset.csv` (60 Çankaya işletmesi)
verisiyle çalışır; ekstra ayar gerekmez.

## Notlar
- Veri kaynağı varsayılan olarak yerel CSV'dir (`MVRP_LOCAL_CSV=1`); Google Sheets
  gerekmez.
- `field_state.json` (ekip/depo/rota kalıcılığı) çalışma anında oluşturulur;
  Streamlit Cloud'da geçicidir (yeniden başlatmada sıfırlanır).
