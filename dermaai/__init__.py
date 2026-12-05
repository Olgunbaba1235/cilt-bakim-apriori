"""DermaAI: Trendyol güzellik ve kişisel bakım pazarı için B2B pazar istihbaratı.

Katmanlar (bağımlılık yalnız yukarıdan aşağıya akar):

    ui / api            → yalnız services'i çağırır
    services            → db, analytics, ml, reports, collectors'ı birleştirir
    analytics / ml      → pandas DataFrame alır, DataFrame/dict döner (db bilmez)
    viz / reports       → analiz çıktısını çizer/yazar
    processing          → ham kaydı normalize eder, kalite ölçer (db bilmez)
    collectors          → dış kaynaktan ham veri getirir (db bilmez)
    db                  → SQLAlchemy modelleri ve oturum
"""

__version__ = "0.3.0"
