"""Her saat: rakip verisi kaydı (alarm yok) + saati gelen paylaşımlar."""
import traceback

import insights
import queue_pub
import studio
from common import load_state, now_tr, save_state

if __name__ == "__main__":
    st = load_state()
    try:
        studio.import_outbox(st)
    except Exception:
        traceback.print_exc()
    try:
        queue_pub.publish_due(st)
    except Exception:
        traceback.print_exc()
    if 7 <= now_tr().hour <= 23:
        try:  # viral alarmı kullanıcı isteğiyle kapalı; sadece beğeni anlık görüntüsü kaydedilir (rapor/ivme için)
            import analysis
            analysis.record(st, insights._fetch_competitors(st)[0])
        except Exception:
            traceback.print_exc()
    try:
        import mailer
        n = mailer.send_batch(st)
        if n:
            print(f"{n} tanıtım maili gönderildi")
    except Exception as e:
        traceback.print_exc()
        from common import send
        send(f"⚠️ Tanıtım maili hatası: {e}")
    try:
        import ig_dm
        dm_n = ig_dm.check_inbox(st, quiet=True)
        if dm_n:
            print(f"{dm_n} Instagram DM işlendi")
    except Exception:
        traceback.print_exc()
    save_state(st)
