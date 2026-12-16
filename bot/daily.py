"""Her sabah: takipçi kaydı, rakiplerin en iyileri, kendi performansın, fiyat alarmı, hatırlatıcı; Pazartesi haftalık rapor."""
import traceback

import extras
import insights
from common import load_state, now_tr, save_state, send
from scan import scan


def run(name, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:
        traceback.print_exc()
        send(f"⚠️ {name} hatası: {e}")


if __name__ == "__main__":
    st = load_state()
    send(f"☀️ Günaydın! {now_tr().strftime('%d.%m.%Y')} Rotalink bülteni:")
    comp = run("Rakip verisi", insights._fetch_competitors, st)
    comp = comp[0] if comp else {}
    run("Kayıt", insights.snapshot, st, comp)
    run("Rakip listesi", scan, st)
    run("Performans", insights.own_daily, st, 24, comp)
    if now_tr().weekday() == 0:
        run("Haftalık rapor", insights.weekly_report, st, comp)
    run("Fiyat alarmı", extras.price_changes)
    run("Hatırlatıcı", extras.reminders, st)
    save_state(st)
